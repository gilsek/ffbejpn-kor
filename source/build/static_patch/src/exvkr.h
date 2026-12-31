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
void exvkr_offline_rm_reset(void);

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
void *exvkr_cow_fn(const char *mangled);       // jp_cow_carve.c: carved English UI-part/data function by name
unsigned exvkr_cow_size(const char *what);     // jp_cow_carve.c: English object size ("boss_level_popup")
void *exvkr_cow_bind_res(void);                // jp_cow.c: bind files/tfa_cow.cpk to the current CriFileLoader
void exvkr_cow_group_bind(const char *group);  // jp_cow.c: JP CriUtils::groupBindCpkAsync
int exvkr_cow_area(void);                      // jp_cow.c: current tapped CoW area id
void *exvkr_cow_new_manage_difficulty(void);
void exvkr_cow_set_sel(int level, int gambit_bonus, int used_ex);
void exvkr_cow_get_sel(int *level, int *gambit_bonus, int *used_ex);   // jp_cow_carve.c: allocate+construct carved TfaManageDifficultyScene
int exvkr_cow_get_sel_ids(int32_t *out, int cap);                       // jp_cow.c: selected gambit option ids snapshot (clamped [0,16]/cap)
void exvkr_cow_set_sel_ids(const int *ids, int cnt);                    // jp_cow_rfm.inc: replace selected gambit ids (clamped [0,16])
int exvkr_cow_get_sel_area(void);                                       // jp_cow_rfm.inc: area that produced the current RAM gambit selection
int exvkr_cow_dvr_depart_gate(void);    // jp_cow_rfm.inc: side-effect-free gate check (-1 not CoW, 0 ok, 1..4 blocked)
int exvkr_cow_dvr_depart_ready(void);   // jp_cow_rfm.inc: departure commit (-1 not CoW, 0 ok, 1..4 blocked); r7u34: no deck0 restore here
void exvkr_cow_clear_result_latch(void); // jp_cow.c: r7u70 non-CoW battle start releases the screen-8 result latch
void exvkr_cow_fmt_comma(char *dst, unsigned long cap, long long v); // jp_cow.c: r7u71 thousands separators for score text (940008/940009)
int exvkr_cow_morale_calc(int mission_id, int area_id, int total_ex, int *cur, int *max);
// r7u65: read-only snapshot of the last CoW battle's result stats (jp_morale.c,
// captured in the BattleScene destructor before its reset). Returns 1 when a
// snapshot exists; outs are NULL-safe and zeroed when invalid.
int exvkr_cow_battle_stats_snapshot(int64_t *max_dmg_turn, int *weak_hits, int *max_chain, int *turns,
                                    int *final_morale, int *morale_gained, int *dead_count);
int exvkr_cow_another_result(int *season, int *tier, int *chance_time_clear);
int exvkr_cow_another_chance_defeated(void);
int exvkr_morale_active_mission_id(void);
// r7u59: read-only morale detail for the screen-4 DETAILS scene (940007).
// Fills the current mission's Player Will / Enemy Despair skills
// (threshold_pct is converted with morale_pct(threshold, max_morale) on
// the 0..200 morale scale; the stored threshold is a raw morale amount,
// not a percent), the distinct
// in-battle trigger rules (type 1 heal/MP, 2 buff/debuff, 3 ailment,
// 4 weakness hit, 5 KO; side 0 both, 1 enemy, 2 player) and start offsets.
// Pure data lookup in jp_morale.c — never touches the battle popup scene.
typedef struct {
  int skill_id;
  int threshold_pct;
  int cooldown;
  const char *name_ko;
  const char *desc_ko;
  const char *icon_file; // r7u63: tfa_cow.cpk root PNG (F_ICON_MST file), NULL if none
  uint8_t symbol_code;   // 0 = unset (-> pentagon), 1..6 = orig_idx + 1 (see morale_symbol_shape_from_code)
} exvkr_morale_skill_info;
_Static_assert(sizeof(exvkr_morale_skill_info) == 48, "exvkr_morale_skill_info size drift");
_Static_assert(offsetof(exvkr_morale_skill_info, symbol_code) == 40, "exvkr_morale_skill_info.symbol_code offset drift");
typedef struct {
  int type;
  int side;
  int value;
  int cond_first; // r7u64: first condition (buff) id of the rule, 0 = wildcard
  int cond_cnt;   // r7u64: condition count of the rule (0 = wildcard)
} exvkr_morale_trigger_info;
int exvkr_cow_morale_detail(int mission_id, int area_id, int total_ex, int *cur, int *max, int *init_offset,
                            int *ko_delta, exvkr_morale_skill_info *wills, int will_cap, int *will_cnt,
                            exvkr_morale_skill_info *despairs, int despair_cap, int *despair_cnt,
                            exvkr_morale_trigger_info *triggers, int trigger_cap, int *trigger_cnt);
// Calls the ORIGINAL (unhooked) code of a statically hooked libgame function from C: exvkr_orig_fn(handler).
// Use it like Frida's NativeFunction on the replaced pointer, e.g.
//   ((void (*)(void *, void *))exvkr_orig_fn(event_add_child))(self, child);
// (only for `replace` sites at a function entry; the orig trampoline = displaced instruction + branch back)
#define exvkr_orig_fn(handler) ((void *)(exvkr_base() + EXVKR_ORIG_##handler))

int exvkr_qol_btalk_active(void);
int exvkr_marquee_enabled(void);

#ifdef EXVKR_STORY_DEBUG
int exvkr_story_debug_active(void);
#endif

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
void exvkr_gacha_reset_view(void);
const char *exvkr_icon_fallback(const char *name);
int exvkr_battle_speed_mult(void);
int exvkr_battle_speed_touched(void);
void exvkr_battle_speed_set_mult(int mult);

void exvkr_note_missing_asset(const char *rel);
void exvkr_note_mst_load_fail(void);
void exvkr_snapshot_local_fail(char *out_missing, size_t cap, int *out_mst_fail, int consume);
