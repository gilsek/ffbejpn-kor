// Enforce minimum reading wait when dialogue Auto-Play (MENUSETTING_MESSAGE_AUTO) is active.
// Prevents Korean story scenes whose <wait=N> tags were stripped or set to 0/1 frames from advancing instantaneously.
#include <stdint.h>
#include <string.h>

#include "exvkr.h"
#include "exvkr_sites.h"

#define AW_OFF_USER_CONFIG_SHARED   0x10ddb80  // not an anchor on Android (resolved via exvkr_sym)
#define AW_STATE_NORMAL             0
#define AW_STATE_WAIT               3
#define AW_STATE_END_WAIT           5
#define AW_STATE_END                6

#define AW_OFF_STATE                0x28
#define AW_OFF_WAIT                 0x2c
#define AW_OFF_INDEX                0x30
#define AW_OFF_TEXT                 0x38
#define AW_OFF_STRLIST              0x50
#define AW_OFF_TEXT_PRINTED         0x114
#define AW_OFF_END_WAIT             0x118
#define AW_OFF_MSG_SKIP             0x11c
#define AW_OFF_INVALID_TOUCHWAIT    0x124

#define AW_MIN_WAIT_FRAMES          75
#define AW_MAX_WAIT_FRAMES          180

typedef void *(*aw_config_shared_fn)(void);
typedef uint8_t (*aw_get_auto_mode_fn)(void *);

static aw_config_shared_fn p_config_shared;
static aw_get_auto_mode_fn p_get_auto_mode;
static int aw_state;  // 0 = unresolved, 1 = ready, -1 = missing

typedef struct {
  void *mgr;
  int32_t waited_frames;
  uint32_t peak_bytes;
} aw_slot;

static aw_slot aw_slots[4];
static unsigned aw_rr;

static aw_slot *aw_get_slot(void *mgr) {
  unsigned i;
  for (i = 0; i < 4; i++) {
    if (aw_slots[i].mgr == mgr) return &aw_slots[i];
  }
  aw_slot *s = &aw_slots[aw_rr++ & 3u];
  s->mgr = mgr;
  s->waited_frames = 0;
  s->peak_bytes = 0;
  return s;
}

static int aw_resolve(void) {
  if (aw_state) return aw_state > 0;
  aw_state = -1;
  p_config_shared = (aw_config_shared_fn)exvkr_sym("_ZN14UserConfigInfo6sharedEv");
  p_get_auto_mode = (aw_get_auto_mode_fn)exvkr_sym("_ZN14UserConfigInfo18getMessageAutoModeEv");
  if (!p_config_shared || !p_get_auto_mode) {
    EXVKR_LOG("AUTO_WAIT missing symbols (shared=%p get=%p), disabled", p_config_shared, p_get_auto_mode);
    return 0;
  }
  aw_state = 1;
  EXVKR_LOG("AUTO_WAIT hook ready (min=%d max=%d frames)", AW_MIN_WAIT_FRAMES, AW_MAX_WAIT_FRAMES);
  return 1;
}

static int32_t aw_calc_min_wait(uint32_t peak_bytes) {
  int32_t chars = (int32_t)(peak_bytes / 3u);
  int32_t w = 60 + chars * 2;
  if (w < AW_MIN_WAIT_FRAMES) w = AW_MIN_WAIT_FRAMES;
  if (w > AW_MAX_WAIT_FRAMES) w = AW_MAX_WAIT_FRAMES;
  return w;
}

static int aw_ascii_eq_ci(const char *a, size_t n, const char *lit) {
  size_t i = 0;
  while (lit[i]) {
    if (i >= n) return 0;
    char ca = a[i];
    if (ca >= 'A' && ca <= 'Z') ca = (char)(ca - 'A' + 'a');
    if (ca != lit[i]) return 0;
    i++;
  }
  return i == n;
}

static int aw_at_page_token(const char *mgr) {
  int32_t idx = *(const int32_t *)(mgr + AW_OFF_INDEX);
  if (idx < 0) return 0;
  const char *begin = *(const char *const *)(mgr + AW_OFF_STRLIST);
  const char *end = *(const char *const *)(mgr + AW_OFF_STRLIST + 8);
  if (!begin || !end || end < begin) return 0;
  uintptr_t total = (uintptr_t)(end - begin) / 24u;
  if ((uintptr_t)idx >= total) return 0;
  size_t n = 0;
  const char *tok = exvkr_str_data(begin + (size_t)idx * 24u, &n);
  return tok && aw_ascii_eq_ci(tok, n, "<page>");
}

int exvkr_auto_wait_proc(exvkr_ctx *c) {
  if (!aw_resolve()) return 0;
  char *mgr = (char *)(uintptr_t)c->x[0];
  if (!mgr) return 0;

  void *cfg = p_config_shared();
  int auto_on = cfg ? p_get_auto_mode(cfg) : 0;
  uint8_t invalid_touch = *(const uint8_t *)(mgr + AW_OFF_INVALID_TOUCHWAIT);

  aw_slot *slot = aw_get_slot(mgr);
  if (!auto_on && !invalid_touch) {
    slot->waited_frames = 0;
    slot->peak_bytes = 0;
    return 0;
  }

  int32_t prev_state = *(int32_t *)(mgr + AW_OFF_STATE);
  uint8_t prev_printed = *(uint8_t *)(mgr + AW_OFF_TEXT_PRINTED);
  uint8_t pre_skip = *(const uint8_t *)(mgr + AW_OFF_MSG_SKIP);
  size_t prev_len = 0;
  (void)exvkr_str_data(mgr + AW_OFF_TEXT, &prev_len);
  if (prev_len > slot->peak_bytes) slot->peak_bytes = (uint32_t)prev_len;

  int32_t min_wait = aw_calc_min_wait(slot->peak_bytes);
  if (pre_skip) slot->waited_frames = min_wait;

  // Pause before <page> clears the current page if not enough reading time elapsed.
  if (!pre_skip && prev_state == AW_STATE_NORMAL && (prev_printed || slot->peak_bytes > 0) &&
      slot->waited_frames < min_wait && slot->waited_frames < AW_MAX_WAIT_FRAMES &&
      aw_at_page_token(mgr)) {
    *(int32_t *)(mgr + AW_OFF_STATE) = AW_STATE_WAIT;
    *(int32_t *)(mgr + AW_OFF_WAIT) = min_wait - slot->waited_frames;
    c->x[0] = 0;
    return 1;
  }

  exvkr_call_orig(c, talk_script_depth_5);

  int32_t new_state = *(int32_t *)(mgr + AW_OFF_STATE);
  uint8_t new_printed = *(uint8_t *)(mgr + AW_OFF_TEXT_PRINTED);
  uint8_t msg_skip = *(uint8_t *)(mgr + AW_OFF_MSG_SKIP);
  size_t new_len = 0;
  (void)exvkr_str_data(mgr + AW_OFF_TEXT, &new_len);

  if (prev_state == AW_STATE_WAIT || prev_state == AW_STATE_END_WAIT) {
    if (msg_skip) {
      slot->waited_frames = min_wait;
    } else {
      slot->waited_frames += 1;
    }
  }

  if (new_len > prev_len || (!prev_printed && new_printed)) {
    slot->waited_frames = msg_skip ? min_wait : 0;
    if (new_len > slot->peak_bytes) slot->peak_bytes = (uint32_t)new_len;
    min_wait = aw_calc_min_wait(slot->peak_bytes);
  }

  // Pause at end-of-message before closing/advancing to the next line.
  if (!msg_skip && prev_state == AW_STATE_NORMAL &&
      (prev_printed || new_printed || slot->peak_bytes > 0) &&
      slot->waited_frames < min_wait) {
    int32_t need = min_wait - slot->waited_frames;
    if (new_state == AW_STATE_END) {
      *(int32_t *)(mgr + AW_OFF_STATE) = AW_STATE_WAIT;
      *(int32_t *)(mgr + AW_OFF_WAIT) = need;
      c->x[0] = 0;
      return 1;
    }
    if (new_state == AW_STATE_END_WAIT) {
      int32_t cur = *(int32_t *)(mgr + AW_OFF_END_WAIT);
      if (cur < need) *(int32_t *)(mgr + AW_OFF_END_WAIT) = need;
      c->x[0] = 0;
      return 1;
    }
  }

  if (new_state == AW_STATE_END || (prev_printed && !new_printed)) {
    slot->waited_frames = 0;
    slot->peak_bytes = 0;
  }

  return 1;
}
