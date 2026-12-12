#pragma once

#include <stddef.h>
#include <stdint.h>

static inline int bs_next_mult(int mult) {
  if (mult == 1) return 2;
  if (mult == 2) return 4;
  return 1;
}

static inline int bs_speed_frame_name(int mult, int btn, char *out, size_t cap) {
  static const char prefix[] = "battle_com_speed_x";
  static const char middle[] = "_btn";
  static const char suffix[] = ".png";
  size_t i = 0;
  size_t j;
  char md;
  char bd;
  if (mult == 2) md = '2';
  else if (mult == 4) md = '4';
  else if (mult == 1) md = '1';
  else return 0;
  if (btn == 1) bd = '1';
  else if (btn == 2) bd = '2';
  else return 0;
  if (!out || cap < 29) return 0;
  for (j = 0; prefix[j]; j++) out[i++] = prefix[j];
  out[i++] = md;
  for (j = 0; middle[j]; j++) out[i++] = middle[j];
  out[i++] = bd;
  for (j = 0; suffix[j]; j++) out[i++] = suffix[j];
  out[i] = 0;
  return (int)i;
}

static inline int bs_speed_node_killswitch(int env_zero, int file_exists) {
  return (env_zero || file_exists) ? 1 : 0;
}

static inline int bs_tap_should_preempt(int flag548, int visible, int hit) {
  return (flag548 && visible && hit) ? 1 : 0;
}

static inline int bs_tap_should_preempt2(int flag548, int visible, int hit, int begun_rec,
                                         int dist_ok, int modal, int guard) {
  return (flag548 && visible && hit && begun_rec && dist_ok && !modal && !guard) ? 1 : 0;
}

static inline int bs_modal_blocked(int32_t cnt, int ptr_nonzero) {
  return (cnt > 0 || ptr_nonzero) ? 1 : 0;
}

static inline int bs_touch_dist_ok(float dx, float dy) {
  return (dx * dx + dy * dy <= 6400.0f) ? 1 : 0;
}

static inline int bs_touch_rec_match(uintptr_t rec_mgr, uintptr_t rec_ptr, int64_t rec_ns,
                                     uintptr_t mgr, uintptr_t ptr, int64_t now_ns) {
  if (!rec_ns) return 0;
  if (rec_mgr != mgr || rec_ptr != ptr) return 0;
  return (now_ns - rec_ns < 3000000000LL) ? 1 : 0;
}

static inline int bs_is_duplicate_tap(int64_t now_ns, int64_t last_ns) {
  if (!last_ns) return 0;
  return (now_ns - last_ns < 300000000LL) ? 1 : 0;
}

static inline void bs_sync_plan(int prev_vis, int prev_mask_en, int vis, int mask_en,
                                int *apply_vis, int *apply_mask) {
  *apply_vis = (vis != prev_vis);
  *apply_mask = (mask_en != prev_mask_en);
}

static inline int bs_pending_timed_out(int64_t now_ns, int64_t since_ns) {
  if (!since_ns) return 0;
  return (now_ns - since_ns > 3000000000LL) ? 1 : 0;
}
