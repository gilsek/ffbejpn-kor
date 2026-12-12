#pragma once
#include <math.h>
#include <stddef.h>
#include <stdint.h>
#include <stdlib.h>
#include <string.h>

#define MARQUEE_SPEED_PX 40.0f
#define MARQUEE_DELAY_SEC 2.0f
#define MARQUEE_RETURN_SEC 0.1f
#define MARQUEE_MARGIN_PX 6.0f
#define MARQUEE_EASE_RATE 1.5f
#define MARQUEE_POS_LOG_PER_LABEL 3
#define MARQUEE_POS_LOG_MAX 128

static inline float marquee_ease_in_out(float t, float rate) {
  double x = t < 0.0f ? 0.0 : (t > 1.0f ? 1.0 : (double)t);
  double p = (double)rate;
  if (x < 0.5) return (float)(0.5 * pow(2.0 * x, p));
  return (float)(1.0 - 0.5 * pow(2.0 * (1.0 - x), p));
}

static inline float marquee_dx_at(float elapsed_sec, float scroll_dist) {
  float dur;
  float cycle;
  float t;
  if (!(scroll_dist > 0.0f) || !(elapsed_sec >= 0.0f)) return 0.0f;
  dur = scroll_dist / MARQUEE_SPEED_PX;
  cycle = MARQUEE_DELAY_SEC + dur + MARQUEE_DELAY_SEC + MARQUEE_RETURN_SEC;
  t = fmodf(elapsed_sec, cycle);
  if (t < MARQUEE_DELAY_SEC) return 0.0f;
  t -= MARQUEE_DELAY_SEC;
  if (t < dur) return -scroll_dist * marquee_ease_in_out(t / dur, MARQUEE_EASE_RATE);
  t -= dur;
  if (t < MARQUEE_DELAY_SEC) return -scroll_dist;
  t -= MARQUEE_DELAY_SEC;
  return -scroll_dist * (1.0f - t / MARQUEE_RETURN_SEC);
}

static inline int marquee_has_nl_or_br(const char *s, size_t len) {
  size_t i;
  if (!s) return 0;
  for (i = 0; i < len; i++) {
    char ch = s[i];
    if (ch == '\n') return 1;
    if (ch == '<' && i + 2 < len) {
      char a = s[i + 1];
      char b = s[i + 2];
      if ((a == 'b' || a == 'B') && (b == 'r' || b == 'R')) return 1;
    }
  }
  return 0;
}

static inline int marquee_fixsize_is_single(float w, float h, int font_size, int has_nl_or_br) {
  return w > 0.0f && h > 0.0f && font_size > 0 && h <= (float)font_size * 1.5f && !has_nl_or_br;
}

static inline uint64_t marquee_fnv1a64(const char *s, size_t len) {
  uint64_t h = UINT64_C(1469598103934665603);
  size_t i;
  for (i = 0; i < len; i++) {
    h ^= (unsigned char)s[i];
    h *= UINT64_C(1099511628211);
  }
  return h;
}

typedef struct {
  float x;
  float y;
  float w;
  float h;
} marquee_rect;

static inline void marquee_mat4_mul(const float *a, const float *b, float *out) {
  int i;
  int k;
  for (i = 0; i < 16; i++) {
    float sum = 0.0f;
    for (k = 0; k < 4; k++) sum += a[k * 4 + (i & 3)] * b[i - (i & 3) + k];
    out[i] = sum;
  }
}

static inline marquee_rect marquee_rect_intersect(marquee_rect a, marquee_rect b) {
  marquee_rect r;
  float x2;
  float y2;
  r.x = a.x > b.x ? a.x : b.x;
  r.y = a.y > b.y ? a.y : b.y;
  x2 = a.x + a.w < b.x + b.w ? a.x + a.w : b.x + b.w;
  y2 = a.y + a.h < b.y + b.h ? a.y + a.h : b.y + b.h;
  r.w = x2 - r.x;
  r.h = y2 - r.y;
  if (!(r.w > 0.0f) || !(r.h > 0.0f)) {
    r.x = 0.0f;
    r.y = 0.0f;
    r.w = 0.0f;
    r.h = 0.0f;
  }
  return r;
}

static inline void marquee_clamp_clip(float *w, float *h) {
  if (w && h && (!(*w > 0.0f) || !(*h > 0.0f))) {
    *w = 0.0f;
    *h = 0.0f;
  }
}

static inline void *marquee_ptr_arg(uintptr_t v) { return (void *)v; }

static inline int marquee_reevaluate_ok(int in_init_string, const void *entry, int synthetic) {
  return !in_init_string && entry != NULL && !synthetic;
}

static inline int marquee_gl_available(const void *gl_enable, const void *gl_disable) {
  return gl_enable != NULL && gl_disable != NULL;
}

static inline int marquee_singleline_should_evaluate(int measured_ok, float actual_w, float max_w) {
  return measured_ok && actual_w > max_w;
}

static inline int marquee_is_excluded(int in_talk, int in_gacha_subheader, int has_action_sprite) {
  return in_talk || in_gacha_subheader || has_action_sprite;
}

static inline int marquee_ring_pick(const uint8_t *used, const uint32_t *last_used, size_t n,
                                    uint32_t frame) {
  size_t i;
  for (i = 0; i < n; i++) {
    if (!used[i] || (uint32_t)(frame - last_used[i]) >= 2u) return (int)i;
  }
  return -1;
}

typedef struct {
  void *sll;
  uint64_t generation;
  uint64_t text_hash;
  int64_t t0_ns;
  float box_left;
  float box_right;
  float box_bottom;
  float box_top;
  float actual_w;
  float align_fix_dx;
  float scroll_dist;
  float prev_box_w;
  float pos_x;
  float pos_y;
  uint8_t state;
  uint8_t active;
  uint8_t shifted;
  uint8_t synthetic;
  uint8_t pos_valid;
  uint8_t pos_logs;
} marquee_entry;

static inline void marquee_box_update(marquee_entry *e, float base_x, float box_w, float min_x,
                                      float min_y, float max_y) {
  e->box_left = base_x;
  e->box_right = base_x + box_w;
  e->box_bottom = min_y - 4.0f;
  e->box_top = max_y + 4.0f;
  e->align_fix_dx = base_x - min_x;
}

static inline int marquee_keeps_t0(int active, uint64_t hash, uint64_t prev_hash, float box_w,
                                   float prev_box_w, int64_t t0_ns) {
  return active && hash == prev_hash && box_w == prev_box_w && t0_ns != 0;
}

static inline int marquee_position_moved(int pos_valid, float last_x, float last_y, float x,
                                         float y) {
  return !pos_valid || last_x != x || last_y != y;
}

static inline int marquee_setpos_should_eval(int internal_depth, int has_entry, int synthetic,
                                             int pos_valid, float last_x, float last_y, float x,
                                             float y) {
  return internal_depth == 0 && has_entry && !synthetic &&
         marquee_position_moved(pos_valid, last_x, last_y, x, y);
}

static inline int marquee_pos_log_allowed(int active, int label_logs, int global_logs) {
  return active && label_logs < MARQUEE_POS_LOG_PER_LABEL && global_logs < MARQUEE_POS_LOG_MAX;
}

static inline int marquee_item_name_keeps_original(int marquee_enabled, int in_talk_script) {
  return marquee_enabled && in_talk_script <= 0;
}

enum { MARQUEE_EMPTY = 0, MARQUEE_USED = 1, MARQUEE_TOMB = 2 };

typedef struct {
  marquee_entry *slots;
  size_t cap;
  size_t live;
  size_t tomb;
  uint64_t generation;
} marquee_table;

static inline size_t marquee_hash_ptr(const void *p) {
  uintptr_t v = (uintptr_t)p >> 4;
  v *= (uintptr_t)UINT64_C(0x9e3779b97f4a7c15);
  return (size_t)(v >> 16);
}

static inline marquee_entry *marquee_table_find(const marquee_table *t, const void *key) {
  size_t at;
  size_t probe;
  if (!t || !t->slots || !t->cap || !key) return NULL;
  at = marquee_hash_ptr(key) % t->cap;
  for (probe = 0; probe < t->cap; probe++) {
    const marquee_entry *e = &t->slots[(at + probe) % t->cap];
    if (e->state == MARQUEE_EMPTY) return NULL;
    if (e->state == MARQUEE_USED && e->sll == key) return (marquee_entry *)e;
  }
  return NULL;
}

static inline int marquee_table_grow(marquee_table *t) {
  size_t ncap = 1024;
  if (t->cap) ncap = (t->live + 1) * 100 <= t->cap * 50 ? t->cap : t->cap * 2;
  marquee_entry *nt = (marquee_entry *)calloc(ncap, sizeof *nt);
  size_t i;
  if (!nt) return 0;
  for (i = 0; i < t->cap; i++) {
    marquee_entry *e = &t->slots[i];
    size_t at;
    if (e->state != MARQUEE_USED) continue;
    at = marquee_hash_ptr(e->sll) % ncap;
    while (nt[at].state == MARQUEE_USED) at = (at + 1) % ncap;
    nt[at] = *e;
  }
  free(t->slots);
  t->slots = nt;
  t->cap = ncap;
  t->tomb = 0;
  return 1;
}

static inline marquee_entry *marquee_table_create(marquee_table *t, void *key, int synthetic) {
  marquee_entry *e = marquee_table_find(t, key);
  size_t at;
  size_t probe;
  if (e) return e;
  if (!t->cap || (t->live + t->tomb + 1) * 100 > t->cap * 65) {
    if (!marquee_table_grow(t)) return NULL;
  }
  at = marquee_hash_ptr(key) % t->cap;
  for (probe = 0; probe < t->cap; probe++) {
    e = &t->slots[(at + probe) % t->cap];
    if (e->state == MARQUEE_TOMB) {
      memset(e, 0, sizeof *e);
      e->sll = key;
      e->state = MARQUEE_USED;
      e->synthetic = synthetic ? 1 : 0;
      e->generation = ++t->generation;
      t->live++;
      t->tomb--;
      return e;
    }
    if (e->state == MARQUEE_EMPTY) {
      memset(e, 0, sizeof *e);
      e->sll = key;
      e->state = MARQUEE_USED;
      e->synthetic = synthetic ? 1 : 0;
      e->generation = ++t->generation;
      t->live++;
      return e;
    }
  }
  return NULL;
}

static inline int marquee_table_remove(marquee_table *t, void *key) {
  marquee_entry *e = marquee_table_find(t, key);
  if (!e) return 0;
  e->state = MARQUEE_TOMB;
  e->active = 0;
  t->live--;
  t->tomb++;
  return 1;
}
