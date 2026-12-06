// "로컬 게임 데이터를 불러올 수 없습니다" 팝업에서 확인을 누르면 재시도 대신 타이틀로 돌아간다.
//
// 두 경로 모두 NoticeScene(알림 팝업)을 거친다.
//   * CRI 설치 실패: LoginScene::procStateMstDLE (0x1c39e94), DownloadScene::onDownloadError,
//     InitialDownloadScene::updateEvent 가 CriFileInstaller::procInstallErrorWithCheckRertry() 결과에 따라
//     알림 id -3997(-0xf9d, 재시도 가능) 또는 -3993(-0xf99, MST_LOAD_FAILED)으로 changeNoticeScene 한다.
//   * 연결 응답 실패: ConnectScene::updateEvent (0x1a0c254) 가 HttpConnector::isError 뒤 알림 id -3997로 띄운다.
//
// 팝업의 확인 버튼은 NoticeScene::touchEnded (0x1a1b0ac) -> GameScene::onNoticeOk(parent, id) (0x1a36390) 이다.
// 원래 onNoticeOk 는 -3997 이면 HttpConnector::retry / CriFileInstaller::retry 를 부르고(오프라인에서는 같은 실패
// 반복), -3993 이면 GameSceneFactory::createGameScene(4)=TitleScene 을 만들어 전환한다. 즉 -3993 경로는 이미
// 타이틀로 돌아간다. -3997 만 엔진이 쓰는 것과 똑같은 동작(createGameScene(4) + 전환)으로 바꾼다:
// GameScene::changeSceneWithSceneID(self, 4) 가 그 두 줄과 동일하다.
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#ifdef __APPLE__
#include <dispatch/dispatch.h>
#endif

#include "exvkr.h"
#include "exvkr_sites.h"

#define LF_NOTICE_RETRY    (-3997)  // 0xfffff063: CONNECT_ERROR / CRI 설치 재시도 팝업
#define LF_NOTICE_MST_FAIL (-3993)  // 0xfffff067: MST_LOAD_FAILED
#define LF_SCENE_TITLE     4        // GameSceneFactory case 4 = TitleScene (1=Startup, 2=Initialize, 3=Login)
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

// GameScene::onNoticeOk(int noticeId). 모든 씬의 알림 확인이 지나가는 공통 콜백이라 -3997/-3993 만 보고하고
// -3997 만 TitleScene(4)으로 전환하며 -3993 및 그 밖의 알림은 원본 처리 그대로 유지한다.
int exvkr_h_local_fail_notice_ok(exvkr_ctx *c) {
  static lf_change_scene_fn change_scene;
  static volatile int in_flight;
  static unsigned logged;
  void *self = (void *)(uintptr_t)c->x[0];
  int32_t notice = (int32_t)c->x[1];
  if (!self) return 0;
  if (notice == LF_NOTICE_MST_FAIL) {
    lf_report_notice(notice);
    return 0;  // 원본 -3993 (MST_LOAD_FAILED -> TitleScene) 경로 그대로 유지
  }
  if (notice != LF_NOTICE_RETRY) return 0;  // 그 밖의 알림은 원본(재시도/다른 처리) 그대로
  if (in_flight) return 1;                  // 전환 중 재진입: 두 번 전환하지 않는다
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
  return 1;  // 원본의 HttpConnector::retry / CriFileInstaller::retry 를 부르지 않는다
}
