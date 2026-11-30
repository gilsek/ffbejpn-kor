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

#include "exvkr.h"
#include "exvkr_sites.h"

#define LF_NOTICE_RETRY (-3997)  // 0xfffff063: CONNECT_ERROR / CRI 설치 재시도 팝업 (MST_LOAD_FAILED 는 -3993)
#define LF_SCENE_TITLE  4        // GameSceneFactory case 4 = TitleScene (1=Startup, 2=Initialize, 3=Login)
#define LF_CHANGE_SCENE_SYM "_ZN9GameScene22changeSceneWithSceneIDEi"

typedef void (*lf_change_scene_fn)(void *, int32_t);

// GameScene::onNoticeOk(int noticeId). 모든 씬의 알림 확인이 지나가는 공통 콜백이라 -3997 만 골라 처리한다.
int exvkr_h_local_fail_notice_ok(exvkr_ctx *c) {
  static lf_change_scene_fn change_scene;
  static volatile int in_flight;
  static unsigned logged;
  void *self = (void *)(uintptr_t)c->x[0];
  int32_t notice = (int32_t)c->x[1];
  if (notice != LF_NOTICE_RETRY || !self) return 0;  // 그 밖의 알림은 원본(재시도/다른 처리) 그대로
  if (in_flight) return 1;                           // 전환 중 재진입: 두 번 전환하지 않는다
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
