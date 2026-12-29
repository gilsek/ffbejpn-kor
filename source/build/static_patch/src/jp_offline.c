#include <fcntl.h>
#include <limits.h>
#include <stdio.h>
#include <stdlib.h>
#include <sys/stat.h>
#include <unistd.h>
#include <pthread.h>

#include "exvkr.h"
#include "exvkr_sites.h"

#ifdef __APPLE__
// RmEventInfo::shared (the 0x05acac singleton is TowerEventInfo).
#define OFF_RMEVENTINFO_SHARED 0x047f64c
#define OFFLINE_PATH_MAX 512
#else
#define OFF_RMEVENTINFO_SHARED 0x1d13db8
#define OFFLINE_PATH_MAX 256
#endif

int exvkr_h_offline_refund_period(exvkr_ctx *c) {
  static unsigned hits;
  exvkr_call_orig(c, offline_refund_period);
  unsigned orig = (unsigned)(c->x[0] & 0xff);
  c->x[0] = 1;
  if (exvkr_should_log(++hits)) EXVKR_LOG("HOOK_HIT isRefundPeriod orig=%u -> 1 n=%u", orig, hits);
  return 1;
}

static int rm_list_loaded, rm_list_n;
#define RM_LIST_MAX 512
static int rm_list[RM_LIST_MAX];
static pthread_mutex_t g_rm_lock = PTHREAD_MUTEX_INITIALIZER;

static int rm_listed(int area) {
  int found = 0;
  pthread_mutex_lock(&g_rm_lock);
  if (!rm_list_loaded) {
    rm_list_loaded = 1;
    rm_list_n = 0;
    char path[OFFLINE_PATH_MAX];
    snprintf(path, sizeof path, "%sexvius/jp_rm_areas.json", exvkr_files_dir());
    static char buf[8192];
    int fd = open(path, O_RDONLY), n = -1;
    if (fd >= 0) { n = (int)read(fd, buf, sizeof buf - 1); close(fd); }
    if (rm_list_n < RM_LIST_MAX) rm_list[rm_list_n++] = 725;
    if (rm_list_n < RM_LIST_MAX) rm_list[rm_list_n++] = 729;
    if (n > 0) {
      buf[n] = 0;
      for (char *p = buf; *p && rm_list_n < RM_LIST_MAX;) {
        if (*p >= '0' && *p <= '9') {
          int v = 0, overflow = 0;
          while (*p >= '0' && *p <= '9') {
            int d = *p++ - '0';
            if (overflow) continue;
            if (v > (INT_MAX - d) / 10) overflow = 1;
            else v = v * 10 + d;
          }
          if (!overflow && rm_list_n < RM_LIST_MAX) rm_list[rm_list_n++] = v;
        } else p++;
      }
      EXVKR_LOG("RM_AREA list n=%d", rm_list_n);
    } else if (rm_list_n < RM_LIST_MAX) {
      rm_list[rm_list_n++] = 5040;
      EXVKR_LOG("RM_AREA list missing, fallback 5040");
    }
  }
  for (int i = 0; i < rm_list_n; i++) if (rm_list[i] == area) { found = 1; break; }
  pthread_mutex_unlock(&g_rm_lock);
  return found;
}

void exvkr_offline_rm_reset(void) {
  pthread_mutex_lock(&g_rm_lock);
  rm_list_loaded = 0;
  rm_list_n = 0;
  pthread_mutex_unlock(&g_rm_lock);
}

static int write_rm_area(int area) {
  char path[OFFLINE_PATH_MAX], tmp[OFFLINE_PATH_MAX + 16], text[16];
  int n = snprintf(path, sizeof path, "%sexvius/jp_rm_area.txt", exvkr_files_dir());
  if (n < 0 || (size_t)n >= sizeof path) return 0;
  snprintf(tmp, sizeof tmp, "%s.XXXXXX", path);
  int fd = mkstemp(tmp);
  if (fd < 0) { EXVKR_LOG("RM_AREA create failed"); return 0; }
  n = snprintf(text, sizeof text, "%d\n", area);
  int ok = write(fd, text, (size_t)n) == n;
  if (close(fd) != 0 || !ok || rename(tmp, path) != 0) {
    unlink(tmp);
    EXVKR_LOG("RM_AREA publish failed");
    return 0;
  }
  return 1;
}

int exvkr_h_offline_gate_tap(exvkr_ctx *c) {
  static unsigned switches;
#ifdef __APPLE__
  int touched = (int32_t)c->x[0], current = (int32_t)c->x[21];
#else
  int touched = (int32_t)c->x[23], current = (int32_t)c->x[26];
#endif
  EXVKR_LOG("HOOK_HIT GATE_TAP area=%d rmCurrent=%d", touched, current);
  if (!rm_listed(touched)) return 0;
  if (touched == current) { write_rm_area(touched); return 0; }
  char *info = EXVKR_FN(char *(*)(void), OFF_RMEVENTINFO_SHARED)();
  if (!info || !write_rm_area(touched)) return 0;
  *(int32_t *)(info + 8) = touched;
#ifdef __APPLE__
  c->x[21] = (uint32_t)touched;
#else
  c->x[26] = (uint32_t)touched;
#endif
  if (exvkr_should_log(++switches)) EXVKR_LOG("RM_AREA_SWITCH %d -> %d n=%u", current, touched, switches);
  return 0;
}

int exvkr_h_offline_seal_tap(exvkr_ctx *c) {
  int touched = (int32_t)c->x[0], current = (int32_t)c->x[21];
  EXVKR_LOG("HOOK_HIT SEAL_TAP area=%d rmCurrent=%d", touched, current);
  if (!rm_listed(touched)) return 0;
  if (touched == current) { write_rm_area(touched); return 0; }
  char *info = EXVKR_FN(char *(*)(void), OFF_RMEVENTINFO_SHARED)();
  if (!info || !write_rm_area(touched)) return 0;
  *(int32_t *)(info + 8) = touched;
  c->x[21] = (uint32_t)touched;
  EXVKR_LOG("SEAL_RM_AREA_SWITCH %d -> %d", current, touched);
  return 0;
}
