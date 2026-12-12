#include <dlfcn.h>
#include <errno.h>
#include <pthread.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/mman.h>
#include <time.h>
#include <unistd.h>

#include "exvkr.h"
#include "exvkr_sites.h"
#include "jp_label_marquee_logic.h"

static _Thread_local int tl_force_no_wrap;
static _Thread_local int tl_fixsize_single_line;
static _Thread_local int tl_synthetic_width;
static _Thread_local int tl_single_line_depth;
static _Thread_local int tl_in_init_string;
static _Thread_local int tl_in_change_string;

typedef float (*mq_f_fn)(void *);
typedef void (*mq_vf_fn)(void *, float);
typedef void *(*mq_p_fn)(void *);
typedef intptr_t (*mq_i_fn)(void *);
typedef int (*mq_count_fn)(void *);

static pthread_mutex_t mq_mu = PTHREAD_MUTEX_INITIALIZER;
static marquee_table mq_tbl;
static int mq_pos_logged;

static int mq_disabled_state;
static pthread_mutex_t mq_disabled_mu = PTHREAD_MUTEX_INITIALIZER;

static void mq_ensure_visit(void);

static void mq_mark_disabled(void) {
  pthread_mutex_lock(&mq_disabled_mu);
  mq_disabled_state = 1;
  pthread_mutex_unlock(&mq_disabled_mu);
}

static int64_t mq_now_ns(void) {
  struct timespec ts;
  if (clock_gettime(CLOCK_MONOTONIC, &ts) != 0) return 0;
  return (int64_t)ts.tv_sec * INT64_C(1000000000) + (int64_t)ts.tv_nsec;
}

static int mq_state_disabled(void) {
  const char *dir;
  char path[640];
  const char *env;
  int result;
  pthread_mutex_lock(&mq_disabled_mu);
  if (mq_disabled_state != 0) {
    result = mq_disabled_state > 0;
    pthread_mutex_unlock(&mq_disabled_mu);
    return result;
  }
  dir = exvkr_exvius_dir();
  if (!dir || !dir[0]) {
    pthread_mutex_unlock(&mq_disabled_mu);
    return 0;
  }
  mq_disabled_state = -1;
  env = getenv("EXVKR_MARQUEE");
  if (env && strcmp(env, "0") == 0) {
    mq_disabled_state = 1;
    pthread_mutex_unlock(&mq_disabled_mu);
    return 1;
  }
  snprintf(path, sizeof path, "%sdisable_marquee", dir);
  if (exvkr_file_exists(path)) mq_disabled_state = 1;
  result = mq_disabled_state > 0;
  pthread_mutex_unlock(&mq_disabled_mu);
  return result;
}

static int marquee_disabled(void) {
  if (mq_state_disabled()) return 1;
  mq_ensure_visit();
  return mq_state_disabled();
}

int exvkr_marquee_enabled(void) { return !marquee_disabled(); }

static void **mq_vt(void *obj) { return obj ? *(void ***)obj : NULL; }

static float mq_vcall_f(void *obj, size_t off) {
  void **vt = mq_vt(obj);
  mq_f_fn fn;
  if (!vt) return 0.0f;
  fn = (mq_f_fn)vt[off / sizeof(void *)];
  return fn ? fn(obj) : 0.0f;
}

static void *mq_vcall_p(void *obj, size_t off) {
  void **vt = mq_vt(obj);
  mq_p_fn fn;
  if (!vt) return NULL;
  fn = (mq_p_fn)vt[off / sizeof(void *)];
  return fn ? fn(obj) : NULL;
}

static void mq_vcall_vf(void *obj, size_t off, float v) {
  void **vt = mq_vt(obj);
  mq_vf_fn fn;
  if (!vt) return;
  fn = (mq_vf_fn)vt[off / sizeof(void *)];
  if (fn) fn(obj, v);
}

static int mq_count_lines(void *sll) {
  mq_count_fn fn;
#ifdef __APPLE__
  fn = (mq_count_fn)EXVKR_PTR(0x5d2df8);
#else
  fn = (mq_count_fn)EXVKR_PTR(0x14c5b30);
#endif
  return (sll && fn) ? fn(sll) : 2;
}

static const char *mq_sll_text(void *sll, size_t *len) {
  void *str_obj = mq_vcall_p(sll, 0x5b8);
  if (!str_obj) str_obj = (char *)sll + EXVKR_NODE_OFF(0x328);
  return exvkr_str_data(str_obj, len);
}

static int mq_sll_has_nl(void *sll) {
  size_t len = 0;
  const char *s = mq_sll_text(sll, &len);
  return marquee_has_nl_or_br(s, len);
}

static float mq_sll_width(void *sll) {
  return sll ? *(const float *)((const char *)sll + EXVKR_NODE_OFF(0x318)) : 0.0f;
}

static int mq_sll_auto_kaigyou(void *sll) {
  return sll ? *(const uint8_t *)((const char *)sll + EXVKR_NODE_OFF(0x300)) != 0 : 0;
}

static int mq_sll_has_action(void *sll) {
  return sll ? *(void *const *)((const char *)sll + EXVKR_NODE_OFF(0x2f8)) != NULL : 0;
}

static marquee_entry *mq_find_locked(const void *sll) {
  return marquee_table_find(&mq_tbl, sll);
}

static marquee_entry *mq_create_locked(void *sll, int synthetic) {
  return marquee_table_create(&mq_tbl, sll, synthetic);
}

static int mq_measure_bounds(void *sll, float *min_x, float *max_x, float *min_y, float *max_y,
                             float *actual_w) {
  void **vt = mq_vt(sll);
  mq_i_fn count_fn;
  mq_p_fn children_fn;
  mq_p_fn anchor_fn;
  mq_p_fn size_fn;
  mq_f_fn scale_x_fn;
  mq_f_fn scale_y_fn;
  mq_f_fn pos_x_fn;
  mq_f_fn pos_y_fn;
  intptr_t n;
  void *vec;
  void **begin;
  void **end;
  intptr_t span;
  uintptr_t action;
  float lo_x = 0.0f, hi_x = 0.0f, lo_y = 0.0f, hi_y = 0.0f;
  int found = 0;
  int64_t i;
  if (!vt || !sll) return 0;
  count_fn = (mq_i_fn)vt[0x250 / sizeof(void *)];
  children_fn = (mq_p_fn)vt[0x248 / sizeof(void *)];
  anchor_fn = (mq_p_fn)vt[0x150 / sizeof(void *)];
  size_fn = (mq_p_fn)vt[0x168 / sizeof(void *)];
  scale_x_fn = (mq_f_fn)vt[0x58 / sizeof(void *)];
  scale_y_fn = (mq_f_fn)vt[0x68 / sizeof(void *)];
  pos_x_fn = (mq_f_fn)vt[0xe0 / sizeof(void *)];
  pos_y_fn = (mq_f_fn)vt[0xf0 / sizeof(void *)];
  if (!count_fn || !children_fn || !anchor_fn || !size_fn || !scale_x_fn || !scale_y_fn || !pos_x_fn ||
      !pos_y_fn)
    return 0;
  n = count_fn(sll);
  vec = children_fn(sll);
  if (!vec || n <= 0 || n > 4096) return 0;
  begin = *(void ***)vec;
  end = *(void ***)(void *)((char *)vec + sizeof(void *));
  if (!begin || !end || end < begin) return 0;
  span = (intptr_t)(end - begin);
  if (span != n) n = span;
  action = (uintptr_t)sll + EXVKR_NODE_OFF(0x2f8);
  for (i = 0; i < n; i++) {
    void *child = begin[i];
    const float *ap;
    const float *sz;
    float sx, sy, px, py, left, right, bottom, top;
    if (!child || (uintptr_t)child == *(uintptr_t *)action) continue;
    ap = (const float *)anchor_fn(child);
    sz = (const float *)size_fn(child);
    if (!ap || !sz) continue;
    sx = scale_x_fn(child);
    sy = scale_y_fn(child);
    px = pos_x_fn(child);
    py = pos_y_fn(child);
    left = px - ap[0] * sz[0] * sx;
    right = left + sz[0] * sx;
    bottom = py - ap[1] * sz[1] * sy;
    top = bottom + sz[1] * sy;
    if (!found) {
      lo_x = hi_x = left;
      lo_x = left < hi_x ? left : hi_x;
      hi_x = right > hi_x ? right : hi_x;
      lo_y = bottom;
      hi_y = top;
      found = 1;
    } else {
      if (left < lo_x) lo_x = left;
      if (right > hi_x) hi_x = right;
      if (bottom < lo_y) lo_y = bottom;
      if (top > hi_y) hi_y = top;
    }
  }
  if (!found) return 0;
  if (min_x) *min_x = lo_x;
  if (max_x) *max_x = hi_x;
  if (min_y) *min_y = lo_y;
  if (max_y) *max_y = hi_y;
  if (actual_w) *actual_w = hi_x - lo_x;
  return 1;
}

static void mq_ensure_visit(void);

static void mq_evaluate(void *sll) {
  float box_w;
  float base_x;
  float min_x = 0.0f, max_x = 0.0f, min_y = 0.0f, max_y = 0.0f, actual_w = 0.0f;
  size_t tlen = 0;
  const char *text;
  uint64_t hash;
  int64_t now;
  marquee_entry *e;
  float prev_box_w;
  if (!sll) return;
  if (marquee_disabled()) return;
  if (tl_synthetic_width > 0 || tl_single_line_depth > 0) return;
  pthread_mutex_lock(&mq_mu);
  e = mq_find_locked(sll);
  if (!e || e->synthetic) {
    pthread_mutex_unlock(&mq_mu);
    return;
  }
  prev_box_w = e->prev_box_w;
  box_w = mq_sll_width(sll);
  if (box_w <= 0.0f) {
    e->prev_box_w = box_w;
    pthread_mutex_unlock(&mq_mu);
    return;
  }
  base_x = mq_vcall_f(sll, 0x538);
  if (marquee_is_excluded(exvkr_in_talk_script > 0, exvkr_in_gacha_subheader > 0,
                          mq_sll_has_action(sll)) ||
      marquee_disabled() || mq_sll_auto_kaigyou(sll) || mq_count_lines(sll) > 1 ||
      mq_sll_has_nl(sll)) {
    e->active = 0;
    e->prev_box_w = box_w;
    e->box_left = base_x;
    e->box_right = base_x + box_w;
    pthread_mutex_unlock(&mq_mu);
    return;
  }
  if (!mq_measure_bounds(sll, &min_x, &max_x, &min_y, &max_y, &actual_w)) {
    e->active = 0;
    e->prev_box_w = box_w;
    pthread_mutex_unlock(&mq_mu);
    return;
  }
  marquee_box_update(e, base_x, box_w, min_x, min_y, max_y);
  e->actual_w = actual_w;
  e->prev_box_w = box_w;
  if (actual_w <= box_w) {
    e->active = 0;
    pthread_mutex_unlock(&mq_mu);
    return;
  }
  text = mq_sll_text(sll, &tlen);
  hash = marquee_fnv1a64(text ? text : "", text ? tlen : 0);
  now = mq_now_ns();
  if (!marquee_keeps_t0(e->active, hash, e->text_hash, box_w, prev_box_w, e->t0_ns)) {
    e->t0_ns = now;
  }
  e->text_hash = hash;
  e->scroll_dist = (actual_w - box_w) + MARQUEE_MARGIN_PX;
  e->active = 1;
  pthread_mutex_unlock(&mq_mu);
}

static void mq_deactivate(void *sll) {
  marquee_entry *e;
  if (!sll) return;
  pthread_mutex_lock(&mq_mu);
  e = mq_find_locked(sll);
  if (e) e->active = 0;
  pthread_mutex_unlock(&mq_mu);
}

static void mq_remove(void *sll) {
  if (!sll) return;
  pthread_mutex_lock(&mq_mu);
  marquee_table_remove(&mq_tbl, sll);
  pthread_mutex_unlock(&mq_mu);
}

static int mq_ctx_has_nl(exvkr_ctx *c) {
  size_t len = 0;
  const char *s = exvkr_str_data((const void *)(uintptr_t)c->x[1], &len);
  return marquee_has_nl_or_br(s, len);
}

int exvkr_h_marquee_create(exvkr_ctx *c) {
  int32_t max_lines;
  float w;
  if (exvkr_in_talk_script > 0 || exvkr_in_gacha_subheader > 0 || marquee_disabled()) return 0;
#ifdef __APPLE__
  max_lines = *(const int32_t *)((uintptr_t)c->sp + 0x8);
#else
  max_lines = *(const int32_t *)((uintptr_t)c->sp + 0x10);
#endif
  w = c->q[2].s;
  if (max_lines == 1 && w > 0.0f && !mq_ctx_has_nl(c)) tl_force_no_wrap = 1;
  return 0;
}

static int mq_fixsize_attach(exvkr_ctx *c) {
  float w = c->q[2].s;
  float h = c->q[3].s;
  int font_size = (int32_t)c->x[5];
  if (exvkr_in_talk_script > 0 || exvkr_in_gacha_subheader > 0 || marquee_disabled()) return 0;
  if (marquee_fixsize_is_single(w, h, font_size, mq_ctx_has_nl(c))) {
    tl_force_no_wrap = 1;
    tl_fixsize_single_line = 1;
  }
  return 0;
}

int exvkr_h_marquee_fixsize1(exvkr_ctx *c) { return mq_fixsize_attach(c); }

int exvkr_h_marquee_fixsize2(exvkr_ctx *c) { return mq_fixsize_attach(c); }

int exvkr_h_marquee_revised_size(exvkr_ctx *c) {
  int consumed = tl_fixsize_single_line;
  void *sll;
  tl_fixsize_single_line = 0;
  if (consumed && exvkr_in_talk_script == 0 && exvkr_in_gacha_subheader == 0 &&
      !marquee_disabled()) {
    sll = (void *)(uintptr_t)c->x[0];
    if (sll && mq_count_lines(sll) <= 1 && !mq_sll_has_nl(sll)) return 1;
  }
  exvkr_call_orig(c, marquee_revised_size);
  return 1;
}

int exvkr_h_marquee_revised_lines(exvkr_ctx *c) {
  void *sll = (void *)(uintptr_t)c->x[0];
  int max_lines = (int32_t)c->x[3];
  if (exvkr_in_talk_script == 0 && exvkr_in_gacha_subheader == 0 && !marquee_disabled() &&
      max_lines == 1 && sll &&
      mq_sll_width(sll) > 0.0f && mq_count_lines(sll) <= 1 && !mq_sll_has_nl(sll))
    return 1;
  exvkr_call_orig(c, marquee_revised_lines);
  return 1;
}

int exvkr_h_marquee_revised_width(exvkr_ctx *c) {
  void *sll = (void *)(uintptr_t)c->x[0];
  if (exvkr_in_talk_script == 0 && exvkr_in_gacha_subheader == 0 && !marquee_disabled() && sll &&
      mq_sll_width(sll) > 0.0f &&
      !mq_sll_has_nl(sll))
    return 1;
  exvkr_call_orig(c, marquee_revised_width);
  return 1;
}

int exvkr_h_marquee_draw2(exvkr_ctx *c) {
  tl_synthetic_width++;
  exvkr_call_orig(c, marquee_draw2);
  tl_synthetic_width--;
  return 1;
}

static int mq_init_string_common(exvkr_ctx *c, int is_color_base) {
  int force;
  void *sll;
  marquee_entry *e;
  tl_in_init_string++;
  force = tl_force_no_wrap;
  tl_force_no_wrap = 0;
  if (force) c->x[6] = 0;
  if (is_color_base)
    exvkr_call_orig(c, marquee_init_color);
  else
    exvkr_call_orig(c, marquee_init_string);
  tl_in_init_string--;
  sll = (void *)(uintptr_t)c->x[0];
  if (sll && !marquee_disabled()) {
    pthread_mutex_lock(&mq_mu);
    e = mq_create_locked(sll, tl_synthetic_width > 0);
    (void)e;
    pthread_mutex_unlock(&mq_mu);
    mq_evaluate(sll);
  }
  return 1;
}

int exvkr_h_marquee_init_string(exvkr_ctx *c) { return mq_init_string_common(c, 0); }

int exvkr_h_marquee_init_color(exvkr_ctx *c) { return mq_init_string_common(c, 1); }

int exvkr_h_marquee_change_string(exvkr_ctx *c) {
  void *sll = marquee_ptr_arg((uintptr_t)c->x[0]);
  marquee_entry *e;
  int eligible = 0;
  tl_in_change_string++;
  exvkr_call_orig(c, marquee_change_string);
  tl_in_change_string--;
  if (!sll) return 1;
  pthread_mutex_lock(&mq_mu);
  e = mq_find_locked(sll);
  eligible = marquee_reevaluate_ok(tl_in_init_string > 0, e, e ? (int)e->synthetic : 0);
  pthread_mutex_unlock(&mq_mu);
  if (eligible) mq_evaluate(sll);
  return 1;
}

static void mq_log_pos(void *sll, float x, float y, float old_left) {
  marquee_entry snap;
  marquee_entry *e;
  int log_it = 0;
  float base_x;
  memset(&snap, 0, sizeof snap);
  pthread_mutex_lock(&mq_mu);
  e = mq_find_locked(sll);
  if (e && marquee_pos_log_allowed(e->active, e->pos_logs, mq_pos_logged)) {
    e->pos_logs++;
    mq_pos_logged++;
    snap = *e;
    log_it = 1;
  }
  pthread_mutex_unlock(&mq_mu);
  if (!log_it) return;
  base_x = mq_vcall_f(sll, 0x538);
  EXVKR_LOG("MARQUEE_POS sll=%p x=%.1f y=%.1f old_box_left=%.1f box_left=%.1f box_right=%.1f "
            "base_x=%.1f active=%d",
            sll, x, y, old_left, snap.box_left, snap.box_right, base_x, (int)snap.active);
}

int exvkr_h_marquee_set_position(exvkr_ctx *c) {
  void *sll = marquee_ptr_arg((uintptr_t)c->x[0]);
  float x = c->q[0].s;
  float y = c->q[1].s;
  marquee_entry *e;
  int evaluate = 0;
  float old_left = 0.0f;
  exvkr_call_orig(c, marquee_set_position);
  if (!sll) return 1;
  pthread_mutex_lock(&mq_mu);
  e = mq_find_locked(sll);
  if (e && !e->synthetic) {
    evaluate = marquee_setpos_should_eval(tl_in_init_string > 0 || tl_in_change_string > 0, 1, 0,
                                          e->pos_valid, e->pos_x, e->pos_y, x, y);
    old_left = e->box_left;
    e->pos_x = x;
    e->pos_y = y;
    e->pos_valid = 1;
  }
  pthread_mutex_unlock(&mq_mu);
  if (evaluate) {
    mq_evaluate(sll);
    mq_log_pos(sll, x, y, old_left);
  }
  return 1;
}

int exvkr_h_marquee_dtor(exvkr_ctx *c) {
  mq_remove((void *)(uintptr_t)c->x[0]);
  return 0;
}

int exvkr_h_marquee_slide_a(exvkr_ctx *c) {
  mq_deactivate((void *)(uintptr_t)c->x[0]);
  return 0;
}

int exvkr_h_marquee_slide_b(exvkr_ctx *c) {
  mq_deactivate((void *)(uintptr_t)c->x[0]);
  return 0;
}

int exvkr_h_marquee_single_line(exvkr_ctx *c) {
  float max_w = c->q[2].s;
  float cx = c->q[0].s;
  exvkr_ctx local;
  void *sll;
  float min_x = 0.0f, max_x = 0.0f, min_y = 0.0f, max_y = 0.0f, actual_w = 0.0f;
  uint64_t sa0;
  uint64_t sa1;
  if (exvkr_in_talk_script > 0 || exvkr_in_gacha_subheader > 0 || marquee_disabled() ||
      !(max_w > 0.0f) || mq_ctx_has_nl(c)) {
    exvkr_call_orig(c, marquee_single_line);
    return 1;
  }
  memset(&local, 0, sizeof local);
  local.x[0] = c->x[0];
  local.x[1] = c->x[1];
  local.x[2] = c->x[2];
  local.x[3] = c->x[3];
  local.x[4] = 5;
  local.x[5] = c->x[4];
  local.x[6] = c->x[5];
  local.x[7] = 0;
  local.q[0].s = c->q[0].s;
  local.q[1].s = c->q[1].s;
  local.q[2].s = 0.0f;
  local.q[3].s = 0.0f;
  local.sp = c->sp;
#ifdef __APPLE__
  sa0 = (uint64_t)(c->x[6] & 1u) << 32;
  sa1 = 0;
#else
  sa0 = 0;
  sa1 = c->x[6] & 1u;
#endif
  tl_single_line_depth++;
  tl_force_no_wrap = 0;
  tl_fixsize_single_line = 0;
  exvkr_call_orig_stack3(&local, exvkr_base() + EXVKR_ORIG_marquee_create, sa0, sa1, 0);
  tl_single_line_depth--;
  sll = (void *)(uintptr_t)local.x[0];
  c->x[0] = local.x[0];
  if (!sll) return 1;
  pthread_mutex_lock(&mq_mu);
  {
    marquee_entry *e = mq_find_locked(sll);
    if (e) e->synthetic = 0;
  }
  pthread_mutex_unlock(&mq_mu);
  if (marquee_singleline_should_evaluate(
          mq_measure_bounds(sll, &min_x, &max_x, &min_y, &max_y, &actual_w), actual_w, max_w)) {
    mq_vcall_vf(sll, 0x540, cx - max_w * 0.5f);
    mq_vcall_vf(sll, 0x590, max_w);
    mq_evaluate(sll);
  } else {
    pthread_mutex_lock(&mq_mu);
    {
      marquee_entry *e = mq_find_locked(sll);
      if (e) e->active = 0;
    }
    pthread_mutex_unlock(&mq_mu);
  }
  return 1;
}

typedef void (*mq_visit_fn)(void *, void *, const float *, uint32_t);
typedef void (*mq_cc_void_fn)(void *);
typedef void (*mq_cc_init_fn)(void *, float);
typedef void (*mq_add_cmd_fn)(void *, void *);
typedef void *(*mq_dir_fn)(void);
typedef int (*mq_bool_fn)(void *);
typedef void (*mq_set_scissor_fn)(void *, float, float, float, float);
typedef void (*mq_gl_fn)(uint32_t);

typedef struct {
  float x;
  float y;
  float w;
  float h;
} mq_rect;

typedef struct {
  const void *const *vptr;
  uint32_t slot_idx;
  uint32_t is_after;
} mq_cmd_fn;

#define MQ_RING_PAIRS 512
#define MQ_CC_SIZE 0x50

typedef struct {
  mq_rect world_clip;
  mq_rect prev_rect;
  int saved_enabled;
  void *gl_view;
} mq_ring_slot;

static mq_ring_slot mq_ring[MQ_RING_PAIRS];
static uint8_t mq_ring_used[MQ_RING_PAIRS];
static uint32_t mq_ring_frame[MQ_RING_PAIRS];
static unsigned char mq_cc_before[MQ_RING_PAIRS][MQ_CC_SIZE] __attribute__((aligned(16)));
static unsigned char mq_cc_after[MQ_RING_PAIRS][MQ_CC_SIZE] __attribute__((aligned(16)));
static mq_visit_fn mq_orig_visit;
static int mq_visit_state;
static pthread_mutex_t mq_visit_mu = PTHREAD_MUTEX_INITIALIZER;
static mq_gl_fn mq_p_gl_enable;
static mq_gl_fn mq_p_gl_disable;

#ifdef __APPLE__
#define MQ_OFF_NODE_VISIT 0xceb20c
#define MQ_OFF_CC_C1 0xd44330
#define MQ_OFF_CC_INIT 0xd44360
#define MQ_OFF_CC_D1 0xd44368
#define MQ_OFF_ADD_COMMAND 0xd38ae8
#define MQ_OFF_DIRECTOR_GET_INSTANCE 0xcd8c8c
#define MQ_OFF_GL_GET_VISIBLE_RECT 0xd5e524
#define MQ_OFF_GL_GET_SCISSOR_RECT 0xd5e68c
#define MQ_OFF_GL_IS_SCISSOR_ENABLED 0xd5e66c
#define MQ_OFF_GL_SET_SCISSOR 0xd5e640
#define MQ_CC_SBO_OFF 0x18
#define MQ_CC_F_OFF 0x30
#define MQ_VISIT_SLOT_OFF 0x133dc60
#else
#define MQ_OFF_NODE_VISIT 0x2123740
#define MQ_OFF_CC_C1 0x21a907c
#define MQ_OFF_CC_INIT 0x21a90bc
#define MQ_OFF_CC_D1 0x21a90c4
#define MQ_OFF_ADD_COMMAND 0x21bf5f4
#define MQ_OFF_DIRECTOR_GET_INSTANCE 0x21766b0
#define MQ_OFF_GL_GET_VISIBLE_RECT 0x215a6a4
#define MQ_OFF_GL_GET_SCISSOR_RECT 0x215a878
#define MQ_OFF_GL_IS_SCISSOR_ENABLED 0x215a858
#define MQ_OFF_GL_SET_SCISSOR 0x215a824
#define MQ_CC_SBO_OFF 0x20
#define MQ_CC_F_OFF 0x40
#define MQ_VISIT_SLOT_OFF 0x2b92ca0
#endif

static void mq_cmd_exec(uint32_t slot_idx, uint32_t is_after);

static void mq_fn_d1(void *self) { (void)self; }
static void mq_fn_d0(void *self) { free(self); }
static void *mq_fn_clone_new(void *self) {
  void *p = malloc(sizeof(mq_cmd_fn));
  if (p) memcpy(p, self, sizeof(mq_cmd_fn));
  return p;
}
static void *mq_fn_clone_into(void *self, void *dst) {
  memcpy(dst, self, sizeof(mq_cmd_fn));
  return dst;
}
static void mq_fn_destroy(void *self) { (void)self; }
static void mq_fn_destroy_dealloc(void *self) { free(self); }
static void mq_fn_call(void *self) {
  mq_cmd_fn *fn = (mq_cmd_fn *)self;
  mq_cmd_exec(fn->slot_idx, fn->is_after);
}

static void *const mq_cmd_fn_vptr[7] = {
    (void *)mq_fn_d1, (void *)mq_fn_d0, (void *)mq_fn_clone_new, (void *)mq_fn_clone_into,
    (void *)mq_fn_destroy, (void *)mq_fn_destroy_dealloc, (void *)mq_fn_call,
};

static void mq_cmd_exec(uint32_t slot_idx, uint32_t is_after) {
  mq_ring_slot *slot;
  void *gl_view;
  mq_rect clip;
  if (slot_idx >= MQ_RING_PAIRS) return;
  slot = &mq_ring[slot_idx];
  gl_view = slot->gl_view;
  if (!gl_view) return;
  if (!is_after) {
    mq_bool_fn is_enabled = (mq_bool_fn)EXVKR_PTR(MQ_OFF_GL_IS_SCISSOR_ENABLED);
    mq_set_scissor_fn set_scissor = (mq_set_scissor_fn)EXVKR_PTR(MQ_OFF_GL_SET_SCISSOR);
    slot->saved_enabled = (uint8_t)is_enabled(gl_view) ? 1 : 0;
    if (slot->saved_enabled) {
      exvkr_call_sret1((uintptr_t)EXVKR_PTR(MQ_OFF_GL_GET_SCISSOR_RECT), gl_view, &slot->prev_rect);
      {
        marquee_rect merged = marquee_rect_intersect(*(const marquee_rect *)&slot->prev_rect,
                                                     *(const marquee_rect *)&slot->world_clip);
        memcpy(&clip, &merged, sizeof clip);
      }
      set_scissor(gl_view, clip.x, clip.y, clip.w, clip.h);
    } else {
      mq_rect world = slot->world_clip;
      marquee_clamp_clip(&world.w, &world.h);
      if (!mq_p_gl_enable) return;
      mq_p_gl_enable(0xc11u);
      set_scissor(gl_view, world.x, world.y, world.w, world.h);
    }
  } else {
    mq_set_scissor_fn set_scissor = (mq_set_scissor_fn)EXVKR_PTR(MQ_OFF_GL_SET_SCISSOR);
    if (slot->saved_enabled) {
      set_scissor(gl_view, slot->prev_rect.x, slot->prev_rect.y, slot->prev_rect.w, slot->prev_rect.h);
    } else if (mq_p_gl_disable) {
      mq_p_gl_disable(0xc11u);
    }
  }
}

static void exvkr_sll_visit(void *sll, void *renderer, const float *parent_transform, uint32_t flags) {
  marquee_entry snap;
  marquee_entry *live;
  int found = 0;
  void **vt;
  mq_bool_fn is_visible_fn;
  if (!mq_orig_visit) return;
  memset(&snap, 0, sizeof snap);
  pthread_mutex_lock(&mq_mu);
  live = mq_find_locked(sll);
  if (live) {
    snap = *live;
    found = 1;
  }
  pthread_mutex_unlock(&mq_mu);
  vt = mq_vt(sll);
  is_visible_fn = vt ? (mq_bool_fn)vt[0x178 / sizeof(void *)] : NULL;
  if (!found || !is_visible_fn || !(uint8_t)is_visible_fn(sll)) {
    mq_orig_visit(sll, renderer, parent_transform, flags);
    return;
  }
  if (!snap.active) {
    if (snap.shifted) {
      pthread_mutex_lock(&mq_mu);
      live = mq_find_locked(sll);
      if (live) live->shifted = 0;
      pthread_mutex_unlock(&mq_mu);
      mq_orig_visit(sll, renderer, parent_transform, flags | 1u);
    } else {
      mq_orig_visit(sll, renderer, parent_transform, flags);
    }
    return;
  }
  {
    mq_p_fn ntp_fn = vt ? (mq_p_fn)vt[0x3e8 / sizeof(void *)] : NULL;
    const float *node_to_parent;
    float world[16];
    float corner_x[4];
    float corner_y[4];
    float lo_x = 0.0f, hi_x = 0.0f, lo_y = 0.0f, hi_y = 0.0f;
    mq_rect world_clip;
    mq_rect viewport;
    void *director;
    void *gl_view;
    uint32_t frame;
    int slot_idx = -1;
    int i;
    float dx;
    float elapsed;
    float shifted[16];
    if (!ntp_fn || !parent_transform) {
      mq_orig_visit(sll, renderer, parent_transform, flags | (snap.shifted ? 1u : 0u));
      if (snap.shifted) {
        pthread_mutex_lock(&mq_mu);
        live = mq_find_locked(sll);
        if (live) live->shifted = 0;
        pthread_mutex_unlock(&mq_mu);
      }
      return;
    }
    node_to_parent = (const float *)ntp_fn(sll);
    if (!node_to_parent) {
      mq_orig_visit(sll, renderer, parent_transform, flags | (snap.shifted ? 1u : 0u));
      if (snap.shifted) {
        pthread_mutex_lock(&mq_mu);
        live = mq_find_locked(sll);
        if (live) live->shifted = 0;
        pthread_mutex_unlock(&mq_mu);
      }
      return;
    }
    marquee_mat4_mul(parent_transform, node_to_parent, world);
    corner_x[0] = snap.box_left;
    corner_y[0] = snap.box_bottom;
    corner_x[1] = snap.box_right;
    corner_y[1] = snap.box_bottom;
    corner_x[2] = snap.box_left;
    corner_y[2] = snap.box_top;
    corner_x[3] = snap.box_right;
    corner_y[3] = snap.box_top;
    for (i = 0; i < 4; i++) {
      float wx = world[0] * corner_x[i] + world[4] * corner_y[i] + world[12];
      float wy = world[1] * corner_x[i] + world[5] * corner_y[i] + world[13];
      if (i == 0) {
        lo_x = hi_x = wx;
        lo_y = hi_y = wy;
      } else {
        if (wx < lo_x) lo_x = wx;
        if (wx > hi_x) hi_x = wx;
        if (wy < lo_y) lo_y = wy;
        if (wy > hi_y) hi_y = wy;
      }
    }
    world_clip.x = lo_x;
    world_clip.y = lo_y;
    world_clip.w = hi_x - lo_x;
    world_clip.h = hi_y - lo_y;
    director = ((mq_dir_fn)EXVKR_PTR(MQ_OFF_DIRECTOR_GET_INSTANCE))();
    if (!director) {
      mq_orig_visit(sll, renderer, parent_transform, flags | (snap.shifted ? 1u : 0u));
      if (snap.shifted) {
        pthread_mutex_lock(&mq_mu);
        live = mq_find_locked(sll);
        if (live) live->shifted = 0;
        pthread_mutex_unlock(&mq_mu);
      }
      return;
    }
    gl_view = *(void **)((char *)director + 0x110);
    frame = *(const uint32_t *)((const char *)director + 0x154);
    if (gl_view) {
      exvkr_call_sret1((uintptr_t)EXVKR_PTR(MQ_OFF_GL_GET_VISIBLE_RECT), gl_view, &viewport);
      if (world_clip.x + world_clip.w <= viewport.x || world_clip.x >= viewport.x + viewport.w ||
          world_clip.y + world_clip.h <= viewport.y || world_clip.y >= viewport.y + viewport.h) {
        mq_orig_visit(sll, renderer, parent_transform, flags | (snap.shifted ? 1u : 0u));
        if (snap.shifted) {
          pthread_mutex_lock(&mq_mu);
          live = mq_find_locked(sll);
          if (live) live->shifted = 0;
          pthread_mutex_unlock(&mq_mu);
        }
        return;
      }
    }
    slot_idx = marquee_ring_pick(mq_ring_used, mq_ring_frame, MQ_RING_PAIRS, frame);
    if (slot_idx < 0) {
      mq_orig_visit(sll, renderer, parent_transform, flags | (snap.shifted ? 1u : 0u));
      if (snap.shifted) {
        pthread_mutex_lock(&mq_mu);
        live = mq_find_locked(sll);
        if (live) live->shifted = 0;
        pthread_mutex_unlock(&mq_mu);
      }
      return;
    }
    elapsed = (float)((mq_now_ns() - snap.t0_ns) / 1000000) * 0.001f;
    dx = snap.align_fix_dx + marquee_dx_at(elapsed, snap.scroll_dist);
    memcpy(shifted, parent_transform, sizeof shifted);
    shifted[12] += world[0] * dx;
    shifted[13] += world[1] * dx;
    pthread_mutex_lock(&mq_mu);
    live = mq_find_locked(sll);
    if (live) live->shifted = 1;
    pthread_mutex_unlock(&mq_mu);
    {
      mq_ring_slot *slot = &mq_ring[slot_idx];
      mq_cc_void_fn cc_c1 = (mq_cc_void_fn)EXVKR_PTR(MQ_OFF_CC_C1);
      mq_cc_void_fn cc_d1 = (mq_cc_void_fn)EXVKR_PTR(MQ_OFF_CC_D1);
      mq_cc_init_fn cc_init = (mq_cc_init_fn)EXVKR_PTR(MQ_OFF_CC_INIT);
      mq_add_cmd_fn add_cmd = (mq_add_cmd_fn)EXVKR_PTR(MQ_OFF_ADD_COMMAND);
      mq_f_fn z_fn = vt ? (mq_f_fn)vt[0x48 / sizeof(void *)] : NULL;
      float gz = z_fn ? z_fn(sll) : 0.0f;
      unsigned char *cmds[2];
      int half;
      cmds[0] = mq_cc_before[slot_idx];
      cmds[1] = mq_cc_after[slot_idx];
      for (half = 0; half < 2; half++) {
        mq_cmd_fn payload;
        unsigned char *cmd = cmds[half];
        unsigned char *sbo;
        if (mq_ring_used[slot_idx]) cc_d1(cmd);
        cc_c1(cmd);
        cc_init(cmd, gz);
        payload.vptr = (const void *const *)mq_cmd_fn_vptr;
        payload.slot_idx = (uint32_t)slot_idx;
        payload.is_after = (uint32_t)half;
        sbo = cmd + MQ_CC_SBO_OFF;
        memcpy(sbo, &payload, sizeof payload);
        *(void **)(cmd + MQ_CC_F_OFF) = sbo;
      }
      slot->world_clip = world_clip;
      slot->gl_view = gl_view;
      slot->saved_enabled = 0;
      mq_ring_used[slot_idx] = 1;
      mq_ring_frame[slot_idx] = frame;
      add_cmd(renderer, cmds[0]);
      mq_orig_visit(sll, renderer, shifted, flags | 1u);
      add_cmd(renderer, cmds[1]);
    }
  }
}

static char mq_gl_err[192];

static void mq_note_dlerror(void) {
  const char *err = dlerror();
  if (err) snprintf(mq_gl_err, sizeof mq_gl_err, "%s", err);
}

static void mq_resolve_gl(void) {
  void *handle = NULL;
  mq_p_gl_enable = (mq_gl_fn)dlsym(RTLD_DEFAULT, "glEnable");
  mq_p_gl_disable = (mq_gl_fn)dlsym(RTLD_DEFAULT, "glDisable");
  if (!mq_p_gl_enable || !mq_p_gl_disable) mq_note_dlerror();
#ifndef __APPLE__
  if (!marquee_gl_available((const void *)mq_p_gl_enable, (const void *)mq_p_gl_disable)) {
    handle = dlopen("libgame.so", RTLD_NOW | RTLD_NOLOAD);
    if (handle) {
      if (!mq_p_gl_enable) mq_p_gl_enable = (mq_gl_fn)dlsym(handle, "glEnable");
      if (!mq_p_gl_disable) mq_p_gl_disable = (mq_gl_fn)dlsym(handle, "glDisable");
      dlclose(handle);
    }
    if (!mq_p_gl_enable || !mq_p_gl_disable) mq_note_dlerror();
    handle = NULL;
  }
#endif
  if (!marquee_gl_available((const void *)mq_p_gl_enable, (const void *)mq_p_gl_disable)) {
#ifdef __APPLE__
    handle = dlopen("/System/Library/Frameworks/OpenGLES.framework/OpenGLES",
                    RTLD_NOW | RTLD_NOLOAD);
    if (!handle)
      handle = dlopen("/System/Library/Frameworks/OpenGLES.framework/OpenGLES", RTLD_NOW);
#else
    handle = dlopen("libGLESv2.so", RTLD_NOW | RTLD_NOLOAD);
    if (!handle) handle = dlopen("libGLESv2.so", RTLD_NOW);
#endif
    if (handle) {
      if (!mq_p_gl_enable) mq_p_gl_enable = (mq_gl_fn)dlsym(handle, "glEnable");
      if (!mq_p_gl_disable) mq_p_gl_disable = (mq_gl_fn)dlsym(handle, "glDisable");
    }
    if (!marquee_gl_available((const void *)mq_p_gl_enable, (const void *)mq_p_gl_disable))
      mq_note_dlerror();
  }
  if (marquee_gl_available((const void *)mq_p_gl_enable, (const void *)mq_p_gl_disable))
    EXVKR_LOG("MARQUEE_GL ok enable=%p disable=%p", (const void *)mq_p_gl_enable,
              (const void *)mq_p_gl_disable);
  else
    EXVKR_LOG("MARQUEE_GL fail enable=%p disable=%p dlerror=%s", (const void *)mq_p_gl_enable,
              (const void *)mq_p_gl_disable, mq_gl_err[0] ? mq_gl_err : "none");
}

static void mq_ensure_visit(void) {
  void **slot_ptr;
  uintptr_t slot_addr;
  uintptr_t page_addr;
  long page_size;
  int restore_prot;
  pthread_mutex_lock(&mq_visit_mu);
  if (mq_visit_state != 0) {
    pthread_mutex_unlock(&mq_visit_mu);
    return;
  }
  mq_visit_state = -1;
  mq_resolve_gl();
  if (!marquee_gl_available((const void *)mq_p_gl_enable, (const void *)mq_p_gl_disable)) {
    mq_mark_disabled();
    pthread_mutex_unlock(&mq_visit_mu);
    return;
  }
#ifdef __APPLE__
  restore_prot = PROT_READ | PROT_WRITE;
#else
  restore_prot = PROT_READ;
#endif
  slot_addr = exvkr_base() + MQ_VISIT_SLOT_OFF;
  slot_ptr = (void **)slot_addr;
  mq_orig_visit = (mq_visit_fn)*slot_ptr;
  page_size = sysconf(_SC_PAGESIZE);
  if (page_size <= 0) page_size = 4096;
  page_addr = slot_addr & ~(uintptr_t)(page_size - 1);
  if (mprotect((void *)page_addr, (size_t)page_size, PROT_READ | PROT_WRITE) == 0) {
    *slot_ptr = (void *)exvkr_sll_visit;
    mprotect((void *)page_addr, (size_t)page_size, restore_prot);
    mq_visit_state = 1;
    EXVKR_LOG("MARQUEE_HOOK ok slot=%p orig=%p", (void *)slot_addr, (void *)mq_orig_visit);
  } else {
    EXVKR_LOG("MARQUEE_HOOK fail mprotect errno=%d slot=%p", errno, (void *)slot_addr);
    mq_mark_disabled();
    mq_visit_state = -1;
  }
  pthread_mutex_unlock(&mq_visit_mu);
}
