// libexvkr.so API for hook handlers (see build_static_patch.py for the cave side).
//
// A handler is `int exvkr_h_<name>(exvkr_ctx *c)`, registered in sites/<script>.json.
//   attach : return value ignored; change c->x[n] / c->q[n] like Frida's this.context (onEnter).
//   replace: return 1 = return to the caller with c->x[0] (and c->q[0..3]); 0 = run the original.
//            onLeave / wrap hooks: exvkr_call_orig(c, name) runs the original with the arguments in c and
//            stores its return values back into c->x[0..1] / c->q[0..3]; post-process, then return 1.
// Only register arguments are passed to the original (x0..x8, q0..q7); stack arguments are not supported.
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

// Hook-cache invalidation (implemented in jp_ui_override.c / jp_ui_override_art.c). The iOS updater
// calls these right after a data-pack install, before the engine is (re)started, so the next run reloads
// ui_ko images and banner art from the freshly installed files instead of stale in-process caches.
void uiovr_uiko_reset(void);
void uiovr_art_reset(void);

typedef struct {
  uint64_t x[31];        // +0x000 x0..x30 (x30 = lr at the site)
  uint64_t nzcv;         // +0x0f8
  uint64_t sp;           // +0x100 sp at the site
  uint64_t result;       // +0x108 cave-internal
  uint64_t fpsr, fpcr;   // +0x110
  union { __uint128_t v; double d; float s; } q[32];  // +0x120 q0..q31 (d/s = low lanes)
} exvkr_ctx;
_Static_assert(sizeof(exvkr_ctx) == 0x320, "ctx layout must match cave.S");

typedef int (*exvkr_handler)(exvkr_ctx *c);

#define EXVKR_TAG "EXVKR_STATIC"
#ifdef __APPLE__
#define EXVKR_LOG(...) exvkr_ios_log(__VA_ARGS__)
#define EXVKR_NODE_SHIFT  (-0x48)
#define EXVKR_SCENE_SHIFT (-0x68)
#define EXVKR_BMGR_SHIFT  (-0x48)   // BattleManager::initialize field shift (scene +0x308 -> +0x2c0)
#else
#define EXVKR_LOG(...) __android_log_print(ANDROID_LOG_INFO, EXVKR_TAG, __VA_ARGS__)
#define EXVKR_NODE_SHIFT  0
#define EXVKR_SCENE_SHIFT 0
#define EXVKR_BMGR_SHIFT  0
#endif
#define EXVKR_NODE_OFF(off)  ((off) + EXVKR_NODE_SHIFT)
#define EXVKR_SCENE_OFF(off) ((off) + EXVKR_SCENE_SHIFT)
#define EXVKR_BMGR_OFF(off)  ((off) + EXVKR_BMGR_SHIFT)

uintptr_t exvkr_base(void);              // libgame.so load address
const char *exvkr_files_dir(void);       // "/data/data/<pkg>/files/"
int exvkr_should_log(unsigned n);        // 1..5, then powers of two
void jp_crash_dump_init(void);           // install native crash dumper once
#define EXVKR_PTR(off) ((void *)(exvkr_base() + (off)))
#define EXVKR_FN(type, off) ((type)(exvkr_base() + (off)))

void exvkr_call_orig_abs(exvkr_ctx *c, uintptr_t fn);   // call_orig.S
#define exvkr_call_orig(c, handler) exvkr_call_orig_abs((c), exvkr_base() + EXVKR_ORIG_##handler)

// Like exvkr_call_orig_abs, but also passes ONE 8-byte stack argument (the caller's [sp] slot). Used for the
// BattleUnit::procCommand family where the 9th argument (p9 std::string*) lives at [sp] and the register-only
// wrapper above would leave it clobbered. The wrapper keeps sp 16-byte aligned (sub sp, sp, #16; str arg0, [sp]).
void exvkr_call_orig_stack1(exvkr_ctx *c, uintptr_t fn, uint64_t stack_arg0);
#define exvkr_call_orig_stack1_m(c, handler, arg0) \
  exvkr_call_orig_stack1((c), exvkr_base() + EXVKR_ORIG_##handler, (arg0))

// ---- common.c --------------------------------------------------------------------------------------------
#include <stddef.h>

// libgame.so export by mangled name (dlsym on libgame), NULL if missing. Cached per name is the caller's job.
void *exvkr_sym(const char *mangled);
// Calls the ORIGINAL (unhooked) code of a statically hooked libgame function from C: exvkr_orig_fn(handler).
// Use it like Frida's NativeFunction on the replaced pointer, e.g.
//   ((void (*)(void *, void *))exvkr_orig_fn(event_add_child))(self, child);
// (only for `replace` sites at a function entry; the orig trampoline = displaced instruction + branch back)
#define exvkr_orig_fn(handler) ((void *)(exvkr_base() + EXVKR_ORIG_##handler))

int exvkr_qol_btalk_active(void);

// Paths. Dev app (com.exvius.jpkorean.app) uses /data/local/tmp/ffbe/, release uses <files>/ffbe/ — the same
// rewrite deploy_jp_frida.py does for the Frida bundle.
int exvkr_is_dev(void);
const char *exvkr_ffbe_dir(void);       // "/data/local/tmp/ffbe/" or "<files>/ffbe/"   (Frida LOCAL / FLAT)
const char *exvkr_ui_ko_dir(void);      // "/data/local/tmp/ffbe/ui_ko/" or "<files>/exvius/ui_ko/"
const char *exvkr_exvius_dir(void);     // "<files>/exvius/" (both builds)

// Whole file into a malloc'd, NUL-terminated buffer (free() it). NULL on error; *len optional.
char *exvkr_read_file(const char *path, size_t *len);
int exvkr_file_exists(const char *path);

// libc++ std::string (NDK, 24 bytes: short = byte0 size<<1, data at +1; long = cap|1, size, data pointer).
const char *exvkr_str_data(const void *s, size_t *len);    // read
void exvkr_str_assign(void *s, const char *v);               // assign through the game's libc++ (reallocates)
void exvkr_str_init(void *s, const char *v);                 // construct into uninitialised 24 bytes
void exvkr_str_destroy(void *s);                             // free a long buffer (after exvkr_str_init)

// JNI bridge: com.exvius.local.LocalGameBridge static method returning String, through cocos2d::JniHelper
// (same as the Frida scripts' bridge()). args are UTF-8 Java String arguments; signature must match.
// Returns a malloc'd UTF-8 string (free() it) or NULL (exception cleared and logged).
char *exvkr_bridge(const char *method, const char *signature, int nargs, const char *const *args);
void exvkr_open_account_manager(void);

// Minimal JSON (parse once, read many). Arrays and objects keep insertion order.
typedef struct exvkr_json exvkr_json;
exvkr_json *exvkr_json_parse(const char *text);              // NULL on syntax error
void exvkr_json_free(exvkr_json *j);
enum { EXVKR_JNULL, EXVKR_JBOOL, EXVKR_JNUM, EXVKR_JSTR, EXVKR_JARR, EXVKR_JOBJ };
int exvkr_json_type(const exvkr_json *j);                    // -1 for NULL
const exvkr_json *exvkr_json_get(const exvkr_json *obj, const char *key);   // NULL if not an object / missing
const exvkr_json *exvkr_json_at(const exvkr_json *arr, int i);             // arrays and objects (i-th value)
const char *exvkr_json_key_at(const exvkr_json *obj, int i);               // i-th key of an object
int exvkr_json_len(const exvkr_json *j);                     // array/object length, else 0
double exvkr_json_num(const exvkr_json *j, double dflt);     // number, or bool as 0/1
const char *exvkr_json_str(const exvkr_json *j, const char *dflt);

// Shared state between ported scripts (was globalThis.* in Frida).
extern volatile int exvkr_in_gacha_subheader;                // jp_summon_menu sets, jp_talk_wrap reads
const char *exvkr_icon_fallback(const char *name);           // jp_icon_fallback table, NULL if absent
int exvkr_battle_speed_mult(void);                           // jp_battle_speed current speed (1/2/4)
void exvkr_battle_speed_set_mult(int mult);                  // jp_battle_speed setter (1/2/4)

// Lockless local-load failure diagnostics (written on CRI/MST threads, read on GL thread in jp_local_fail.c).
void exvkr_note_missing_asset(const char *rel);
void exvkr_note_mst_load_fail(void);
void exvkr_snapshot_local_fail(char *out_missing, size_t cap, int *out_mst_fail, int consume);
