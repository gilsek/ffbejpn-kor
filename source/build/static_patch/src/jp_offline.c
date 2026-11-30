// Hooks moved from build/frida/jp_offline.js (sites/jp_offline.json).
#include <fcntl.h>
#include <stdio.h>
#include <sys/stat.h>
#include <unistd.h>

#include "exvkr.h"
#include "exvkr_sites.h"

#ifdef __APPLE__
#define OFF_RMEVENTINFO_SHARED 0x005acac
#define OFFLINE_PATH_MAX 512
#else
#define OFF_RMEVENTINFO_SHARED 0x1d13db8
#define OFFLINE_PATH_MAX 256
#endif

// CommonUtils::isRefundPeriod — end-service date gate (2026-02-08 JST). Always 1 = normal title flow.
// Runs the original first (exercises exvkr_call_orig) and logs what it would have returned.
int exvkr_h_offline_refund_period(exvkr_ctx *c) {
  static unsigned hits;
  exvkr_call_orig(c, offline_refund_period);
  unsigned orig = (unsigned)(c->x[0] & 0xff);
  c->x[0] = 1;
  if (exvkr_should_log(++hits)) EXVKR_LOG("HOOK_HIT isRefundPeriod orig=%u -> 1 n=%u", orig, hits);
  return 1;
}

// GateScene::touchEnded 0x1be0594 `cmp w23,w26` — Rm (map-type event) area switch.
// w23 = touched tile areaId, w26 = RmEventInfo::getAreaId (iOS: w21 touched, w0 current).
static int rm_list_loaded, rm_list_n;
static int rm_list[512];

static int rm_listed(int area) {
  if (!rm_list_loaded) {
    rm_list_loaded = 1;
    char path[OFFLINE_PATH_MAX];
    snprintf(path, sizeof path, "%sexvius/jp_rm_areas.json", exvkr_files_dir());
    static char buf[8192];
    int fd = open(path, O_RDONLY), n = -1;
    if (fd >= 0) { n = (int)read(fd, buf, sizeof buf - 1); close(fd); }
    rm_list[rm_list_n++] = 725; rm_list[rm_list_n++] = 729;
    if (n > 0) {
      buf[n] = 0;
      for (char *p = buf; *p && rm_list_n < 512;) {
        if (*p >= '0' && *p <= '9') { int v = 0; while (*p >= '0' && *p <= '9') v = v * 10 + (*p++ - '0'); rm_list[rm_list_n++] = v; }
        else p++;
      }
      EXVKR_LOG("RM_AREA list n=%d", rm_list_n);
    } else { rm_list[rm_list_n++] = 5040; EXVKR_LOG("RM_AREA list missing, fallback 5040"); }
  }
  for (int i = 0; i < rm_list_n; i++) if (rm_list[i] == area) return 1;
  return 0;
}

static void write_rm_area(int area) {
  char path[OFFLINE_PATH_MAX];
  snprintf(path, sizeof path, "%sexvius/jp_rm_area.txt", exvkr_files_dir());
  unlink(path);
  int fd = open(path, O_WRONLY | O_CREAT | O_TRUNC, 0644);
  if (fd < 0) { EXVKR_LOG("RM_AREA write open failed %s", path); return; }
  char text[16]; int n = snprintf(text, sizeof text, "%d\n", area);
  fchmod(fd, 0644);
  if (write(fd, text, (size_t)n) != n) EXVKR_LOG("RM_AREA write failed");
  close(fd);
}

int exvkr_h_offline_gate_tap(exvkr_ctx *c) {
  static unsigned switches;
#ifdef __APPLE__
  int touched = (int32_t)c->x[21], current = (int32_t)c->x[0];
#else
  int touched = (int32_t)c->x[23], current = (int32_t)c->x[26];
#endif
  EXVKR_LOG("HOOK_HIT GATE_TAP area=%d rmCurrent=%d", touched, current);
  if (!rm_listed(touched)) return 0;
  if (touched == current) { write_rm_area(touched); return 0; }
  char *info = EXVKR_FN(char *(*)(void), OFF_RMEVENTINFO_SHARED)();
  if (!info) return 0;
  *(int32_t *)(info + 8) = touched;          // RmEventInfo+8 = areaId (getAreaId reads it)
#ifdef __APPLE__
  c->x[0] = (uint32_t)touched;               // w0 == w21 -> RmEntryScene branch
#else
  c->x[26] = (uint32_t)touched;              // w26 == w23 -> RmEntryScene branch
#endif
  write_rm_area(touched);
  if (exvkr_should_log(++switches)) EXVKR_LOG("RM_AREA_SWITCH %d -> %d n=%u", current, touched, switches);
  return 0;
}

// SealAreaListScene::touchEnded 0x19a1440 `cmp w0,w21` (jp_offline.js:531-549) — the seal-room copy of the
// gate switch: 0x19a143c `ldr w0,[x8,#0x88]` = touched tile areaId, w21 = RmEventInfo::getAreaId.
int exvkr_h_offline_seal_tap(exvkr_ctx *c) {
  int touched = (int32_t)c->x[0], current = (int32_t)c->x[21];
  EXVKR_LOG("HOOK_HIT SEAL_TAP area=%d rmCurrent=%d", touched, current);
  if (!rm_listed(touched)) return 0;
  if (touched == current) { write_rm_area(touched); return 0; }
  char *info = EXVKR_FN(char *(*)(void), OFF_RMEVENTINFO_SHARED)();
  if (!info) return 0;
  *(int32_t *)(info + 8) = touched;
  c->x[21] = (uint32_t)touched;              // w21 == w0 -> RmEntryScene branch
  write_rm_area(touched);
  EXVKR_LOG("SEAL_RM_AREA_SWITCH %d -> %d", current, touched);
  return 0;
}
