#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#ifdef __APPLE__
#include <dispatch/dispatch.h>
#endif

#include "exvkr.h"
#include "exvkr_sites.h"

#define LF_NOTICE_RETRY    (-3997)
#define LF_NOTICE_MST_FAIL (-3993)
#define LF_SCENE_TITLE     4
#define LF_CHANGE_SCENE_SYM "_ZN9GameScene22changeSceneWithSceneIDEi"
#define LF_MAX_REPORTS     4

typedef void (*lf_change_scene_fn)(void *, int32_t);

typedef struct {
  int32_t notice;
  int mst_fail;
  char missing[128];
} lf_seen_ent;

#ifdef __APPLE__
static void lf_ios_bridge_worker(void *ctx) {
  char *payload = (char *)ctx;
  if (!payload) return;
  if (exvkr_ios_py_is_active()) {
    const char *args[1] = {payload};
    char *r = exvkr_bridge("titleAction", "(Ljava/lang/String;)Ljava/lang/String;", 1, args);
    if (r) free(r);
  }
  free(payload);
}
#endif

static void lf_report_notice(int32_t notice) {
  static lf_seen_ent seen[LF_MAX_REPORTS];
  static int seen_n;
  char missing[128];
  char json_buf[320];
  int mst_fail = 0;
  const char *subkind;
  const char *target;
  int n;

  if (seen_n >= LF_MAX_REPORTS) return;
  exvkr_snapshot_local_fail(missing, sizeof missing, &mst_fail, 1);
  for (int i = 0; i < seen_n; i++) {
    if (seen[i].notice == notice && seen[i].mst_fail == mst_fail && strcmp(seen[i].missing, missing) == 0) {
      return;
    }
  }
  seen[seen_n].notice = notice;
  seen[seen_n].mst_fail = mst_fail;
  snprintf(seen[seen_n].missing, sizeof seen[seen_n].missing, "%s", missing);
  seen_n++;

  if (notice == LF_NOTICE_MST_FAIL) {
    subkind = "mst_load_fail";
    target = missing[0] ? missing : (mst_fail ? "mst_async_fail" : "notice_-3993");
  } else if (missing[0]) {
    subkind = "cri_missing";
    target = missing;
  } else if (mst_fail) {
    subkind = "mst_load_fail";
    target = "mst_async_fail";
  } else {
    subkind = "notice_retry";
    target = "notice_-3997";
  }

  n = snprintf(json_buf, sizeof json_buf,
               "{\"op\":\"report_local_error\",\"subkind\":\"%s\",\"target\":\"%s\",\"notice\":%d}",
               subkind, target, (int)notice);
  if (n <= 0 || (size_t)n >= sizeof json_buf) return;
#ifdef __APPLE__
  {
    char *copy = strdup(json_buf);
    if (copy) {
      dispatch_async_f(dispatch_get_global_queue(DISPATCH_QUEUE_PRIORITY_DEFAULT, 0), copy,
                       lf_ios_bridge_worker);
    }
  }
#else
  {
    const char *args[1] = {json_buf};
    char *r = exvkr_bridge("titleAction", "(Ljava/lang/String;)Ljava/lang/String;", 1, args);
    if (r) free(r);
  }
#endif
}

int exvkr_h_local_fail_notice_ok(exvkr_ctx *c) {
  static lf_change_scene_fn change_scene;
  static volatile int in_flight;
  static unsigned logged;
  void *self = (void *)(uintptr_t)c->x[0];
  int32_t notice = (int32_t)c->x[1];
  if (!self) return 0;
  if (notice == LF_NOTICE_MST_FAIL) {
    lf_report_notice(notice);
    return 0;
  }
  if (notice != LF_NOTICE_RETRY) return 0;
  if (in_flight) return 1;
  lf_report_notice(notice);
  if (!change_scene) change_scene = (lf_change_scene_fn)exvkr_sym(LF_CHANGE_SCENE_SYM);
  if (!change_scene) {
    EXVKR_LOG("LOCAL_FAIL_TO_TITLE missing %s (retry left to the original)", LF_CHANGE_SCENE_SYM);
    return 0;
  }
  in_flight = 1;
  change_scene(self, LF_SCENE_TITLE);
  in_flight = 0;
  if (exvkr_should_log(++logged)) {
    EXVKR_LOG("LOCAL_FAIL_TO_TITLE notice=%d -> TitleScene(%d)", (int)notice, LF_SCENE_TITLE);
  }
  return 1;
}
