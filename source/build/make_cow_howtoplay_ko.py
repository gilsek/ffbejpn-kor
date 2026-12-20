"""Korean mock pages for the EN CoW How-to-Play pictures (prep only, plan A step 3).

Source: EN originals extracted from Ver92_tuto.cpk, already on disk at
build/out/cow_ref/res/root/global_tfa_tuto{1000..5000}_*.png (640x755).
EN rows: 90015=tuto1000_1-4, 90016=tuto2000_1-2, 90017=tuto3000_1-2,
90018=tuto4000_1-6+tuto5000_1-4 (18 pages total, r7u26 follow-up).
PAGES covers all 18 pages (1000_1-4, 2000_1-2, 3000_1-2, 4000_1-6,
5000_1-4). Slant measured on the EN bodies (1000_1/4000_1/5000_1 crops,
stem-centroid regression median dx/dy 0.001/0.021/0.014, i.e. vertical
<=1.2deg; same conclusion as the 2026-12-12 screen4 plan for the first
4 pages), so no shear is applied -- matching the existing pages.
Method (same idea as the released 263 Korean tutorial popups): keep size,
background, screenshots and page number; repaint only the English text areas
and redraw the Korean text in the same white bold style.

Terms follow translations/gl-events-ko/unified_glossary.json and
translations/gl-units-ko/glossary_ko.json (Clash of Wills=이계의 결전,
Morale=사기, Morale gauge=사기 게이지, Echelon=단계) and the in-game Korean
labels already drawn in jp_cow_rfm.inc (난이도, 현재 보스 레벨, 스코어,
총 스코어 보너스, 적용). Headings 파티 편성 / 난이도 관리 are mock wording
(no existing in-game label was found for them).

Known mock limits: English labels inside the kept screenshots (Mission Info,
Difficulty, Scoring, Morale Gauge, challenge-option boxes) stay English.
Those screenshots are game UI captures; replacing them is a later step.

Term decisions for the 14 new pages (same glossary as above):
Vertex Abilities=버텍스 능력 (translated_ko.json "버텍스 능력 활성화!"),
Morale System banner=사기 시스템, Mania Mode=매니아 모드, Focus/Focus
Gem=집중/집중 젬, Chance Time=찬스 타임, clash orb=충돌 오브,
fortuna pass=포르투나 패스 (포르투나 is the existing 2000-page term).
English labels inside kept screenshots/icons stay English, same as the
first 4 pages.

Outputs:
  translations/ui-ko/sprites/cow_howtoplay/global_tfa_tuto*.png
                                          Korean mock pages (640x755, committed input, 18)
  build/out/cow_ref/howtoplay_ko/compare_*.png
                                          original | mock side by side (not committed)

usage: python -I build/make_cow_howtoplay_ko.py
"""
import argparse
import hashlib
import io
import sys
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw, ImageFilter, ImageFont

try:
    import cv2
except ImportError:
    cv2 = None

ROOT = Path(__file__).resolve().parents[1]
SRC = ROOT / 'build' / 'out' / 'cow_ref' / 'res' / 'root'
DEFAULT_CPK = ROOT / 'build' / 'out' / 'cow_ref' / 'tfa_cow.cpk.orig'
ORIG_SHA256 = '8ba3e42c56f2a18144028be189bc537ee293a4fe92cab30d129833c3677813b1'
OUT = ROOT / 'translations' / 'ui-ko' / 'sprites' / 'cow_howtoplay'
CMP_OUT = ROOT / 'build' / 'out' / 'cow_ref' / 'howtoplay_ko'
WHITE = (255, 255, 255)


def _find_font():
    for p in (
        r'C:\Windows\Fonts\NanumGothic-Bold.ttf',
        r'C:\Windows\Fonts\NanumGothicBold.ttf',
        r'C:\Windows\Fonts\NotoSansKR-VF.ttf',
        r'C:\Windows\Fonts\malgunbd.ttf',
    ):
        if Path(p).is_file():
            return Path(p)
    raise FileNotFoundError('No Korean bold font found in C:\\Windows\\Fonts')


FONT = _find_font()

NEEDED_NAMES = tuple(
    ['global_tfa_tuto1000_%d.png' % n for n in range(1, 5)]
    + ['global_tfa_tuto2000_%d.png' % n for n in range(1, 3)]
    + ['global_tfa_tuto3000_%d.png' % n for n in range(1, 3)]
    + ['global_tfa_tuto4000_%d.png' % n for n in range(1, 7)]
    + ['global_tfa_tuto5000_%d.png' % n for n in range(1, 5)])

# block tuple: (x, y, size, lines[, extra[, erase_y0, erase_y1]])
PAGES = {
    'global_tfa_tuto2000_1.png': dict(
        banner='이계의 결전', banner_no='2', heading='파티 편성', smooth=True,
        blocks=[
            (38, 198, 27, ['파티 편성 화면에서 이계의 결전에 출전할',
                            '서로 다른 유닛 6명을 선택할 수 있습니다.',
                            '',
                            '다가올 전투 정보(보스 정보, 사기 게이지 상세,',
                            '포르투나 보상과 확률, 챌린지 옵션 보너스를',
                            '이곳에서 확인할 수 있습니다.']),
        ]),
    'global_tfa_tuto2000_2.png': dict(
        banner='이계의 결전', banner_no='2', heading='파티 편성', smooth=True,
        blocks=[
            (38, 208, 27, ['참고: 초기 사기는 단계, 파티 구성 등',
                            '여러 요인에 따라 달라질 수 있습니다.']),
            (38, 368, 27, ['참고: 선택한 챌린지 옵션의 총 요구 EX 각성 수가',
                            '파티 전체 EX 각성 수를 넘으면 출전할 수 없습니다.'], 44),
        ]),
    'global_tfa_tuto3000_1.png': dict(
        banner='이계의 결전', banner_no='3', heading='난이도 관리', smooth=True,
        blocks=[
            (38, 194, 21, ['모든 플레이어가 이계의 결전을 즐길 수 있도록',
                            '난이도를 조절하는 새 시스템이 추가되었습니다!',
                            '이벤트는 개방할 수 있는 단계로 나뉘며,',
                            '각 단계마다 도전할 수 있는 레벨 범위가 다릅니다.*',
                            '원하는 적 레벨은 보스 레벨 버튼을 눌러 조정하세요.'], 2, 190, 340),
            (38, 480, 24, ['전투 결과는 이계의 결전 진행에 영향을 줍니다.',
                            '전투에 성공하면 받은 평가에 따라 보스 최대',
                            '레벨을 3에서 10레벨까지 올릴 수 있습니다!'], 4, 474, 578),
            (38, 582, 23, ['주의하세요. 단계가 올라갈수록 전투의',
                            '복잡도와 난이도도 함께 올라갑니다!'], 4, 578, 646),
            (38, 660, 21, ['*단계별 레벨 분포는 균등하지 않을 수 있습니다.'], 4, 650, 695),
        ]),
    'global_tfa_tuto3000_2.png': dict(
        banner='이계의 결전', banner_no='3', heading='난이도 관리', smooth=True,
        blocks=[
            (38, 208, 25, ['아래 챌린지 옵션을 이용하면 전투 난이도를',
                            '더 높일 수 있습니다.'], 24),
            (38, 296, 25, ['챌린지 옵션을 적용하면 최종 스코어에',
                            '보너스가 붙습니다.'], 18),
            (38, 372, 24, ['챌린지 옵션은 EX 각성 유닛이 1명 이상 있는',
                            '파티에서 이용할 수 있습니다. EX 각성 수가',
                            '많을수록 적용할 수 있는 옵션도 늘어납니다!'], 4, 366, 476),
        ]),
    'global_tfa_tuto1000_1.png': dict(
        banner='이계의 결전', banner_no='1', heading='이계의 결전에 오신 것을 환영합니다!',
        heading_size=26, heading_x=380, smooth=True, center_banner='이계의 결전',
        blocks=[
            (38, 196, 23, ['"이계의 결전"은 난이도 99단계의 어려운',
                            '보스전으로 구성된 이벤트이며, 여러',
                            '단계로 나뉩니다.'], 2, 192, 290),
            (38, 456, 21, ['플레이어는 가장 낮은 단계*에서 시작해',
                            '승리할 때마다 더 높은 레벨과 더 위험한',
                            '적의 형태를 개방합니다.'], 2, 454, 546),
            (38, 548, 21, ['이계의 결전 전투마다 충돌 오브 1개가',
                            '필요합니다. 오브는 1시간에 1개씩 회복되며',
                            '한 번에 최대 10개까지 보유할 수 있습니다.'], 2, 544, 636),
            (38, 642, 18, ['*이전 이벤트 성적이 우수하면 다음 이벤트에서',
                            '더 높은 레벨부터 시작할 수 있습니다.'], 2, 636, 692),
        ]),
    'global_tfa_tuto1000_2.png': dict(
        banner='이계의 결전', banner_no='1', heading='이계의 결전에 오신 것을 환영합니다!',
        heading_size=26, heading_x=380, smooth=True,
        blocks=[
            (38, 194, 22, ['이계의 결전 전투에 성공하면 다양한 보상을',
                            '받을 수 있습니다. 완료 보상, 포르투나 보상,',
                            '랭킹 보상이 포함됩니다.'], 2, 192, 282),
            (38, 408, 24, ['새 난이도 레벨을 클리어하면 지급되는 완료',
                            '보상은 보상 버튼을 눌러 미리 볼 수 있습니다.'], 4, 400, 475),
            (38, 610, 21, ['더 높은 레벨을 클리어하면 아래 레벨 보상도',
                            '자동으로 지급됩니다. 포르투나 패스 구매 시',
                            '보상을 더 받을 수 있습니다.'], 2, 608, 692),
        ]),
    'global_tfa_tuto1000_3.png': dict(
        banner='이계의 결전', banner_no='1', heading='이계의 결전에 오신 것을 환영합니다!',
        heading_size=26, heading_x=380, smooth=True,
        blocks=[
            (38, 195, 24, ['포르투나 보상은 추가 보상으로, 이계의',
                            '결전 이벤트가 끝나면 우편함으로 발송됩니다.']),
            (38, 410, 25, ['전투를 성공적으로 클리어하면 3종의 포르투나',
                            '보상 중 1개를 선택할 수 있습니다. 레벨이',
                            '높을수록 보상도 좋아집니다!']),
            (38, 520, 25, ['이벤트 기간 중 최대 3개의 포르투나 보상을',
                            '보유할 수 있으며, 새 보상을 얻으려면 기존',
                            '보상을 버릴지 선택할 수 있습니다.']),
            (38, 623, 25, ['포르투나 패스를 구매하면 포르투나 보상을',
                            '1개 더 선택해 보유할 수 있습니다.'], 2, 619, 692),
        ]),
    'global_tfa_tuto1000_4.png': dict(
        banner='이계의 결전', banner_no='1', heading='이계의 결전에 오신 것을 환영합니다!',
        heading_size=26, heading_x=380, smooth=True,
        blocks=[
            (38, 205, 25, ['승리하면 전투에서의 활약이 점수와 평가로',
                            '매겨집니다!']),
            (38, 285, 25, ['평가는 더 높은 레벨과 단계로 진출하는 데',
                            '쓰이며, 점수는 다른 플레이어와의 순위와',
                            '이벤트 종료 시 랭킹 보상을 결정합니다.'], 35),
            (38, 585, 25, ['자신의 점수를 확인하고 이름을 눌러 친구 및',
                            '다른 플레이어와 기록을 비교해 보세요.']),
        ]),
    'global_tfa_tuto4000_1.png': dict(
        banner='사기 시스템', banner_no=None,
        heading=['사기 게이지와', '사기 관련 능력'], heading_size=32, smooth=True,
        blocks=[
            (38, 195, 24, ['사기 게이지는 전투 중 플레이어와 보스의',
                            '행동에 반응합니다. 보스 턴이나 플레이어',
                            '턴에 게이지가 변하면 예정된 변화가',
                            '먼저 노란색으로 표시됩니다.'], 24, 192, 362),
            (38, 448, 25, ['플레이어 턴이 끝나면 사기 게이지가',
                            '이동합니다! 사기가 유리해지면 전투에서',
                            '여러 이점을 얻습니다. 적도 사기에 따라',
                            '이점을 얻으니 주의하세요!'], 60, 442, 650),
        ]),
    'global_tfa_tuto4000_2.png': dict(
        banner='사기 시스템', banner_no=None,
        heading=['사기 게이지와', '사기 관련 능력'], heading_size=32, smooth=True,
        blocks=[
            (38, 190, 21, ['사기 플레이어 행동도 사용할 수 있습니다.',
                            '전투에서 파티를 지원하는 보너스 행동입니다!'], 0, 188, 248),
            (38, 366, 22, ['사기 행동은 활성화 전에 여러 번 충전이',
                            '필요하며, 일정 조건에서 자동으로 충전됩니다.',
                            '예를 들어 적 턴 시작 전 플레이어 사기가',
                            '요구치 같거나 더 높아야 충전됩니다.'], 4, 360, 496),
            (38, 502, 22, ['아이콘 숫자는 사용까지 남은 충전 횟수입니다.',
                            '준비되면 버튼을 눌러 바로 사용할 수 있습니다.'], 4, 496, 578),
            (38, 582, 22, ['사기 행동은 플레이어가 직접 발동하므로 유닛',
                            '턴을 대신하지 않지만, 다시 쓰려면 충전해야',
                            '합니다. 현명하게 발동하세요!'], 4, 578, 692),
        ]),
    'global_tfa_tuto4000_3.png': dict(
        banner='사기 시스템', banner_no=None,
        heading=['사기 게이지와', '사기 관련 능력'], heading_size=32, smooth=True,
        blocks=[
            (38, 210, 25, ['적도 사기 행동을 사용합니다!'], 4, 204, 254),
            (38, 404, 23, ['사기 플레이어 행동과 마찬가지로 적 사기 행동이',
                            '충전되려면 적 턴 시작 전에 적의 사기가',
                            '요구치 같거나 더 높아야 합니다.'], 4, 396, 518),
            (38, 526, 23, ['하지만 사기 플레이어 행동과 달리 적 사기 행동은',
                            '적 턴 시작 전에 자동으로 발동합니다!',
                            '사기가 떨어지지 않게 유지하세요!'], 4, 518, 628),
        ]),
    'global_tfa_tuto4000_4.png': dict(
        banner='사기 시스템', banner_no=None,
        heading=['사기 게이지와', '사기 관련 능력'], heading_size=32, smooth=True,
        blocks=[
            (38, 200, 25, ['사기 게이지에 영향을 주는 방법은 두 가지가',
                            '있습니다:']),
            (38, 262, 24, ['전투에는 일정 조건을 충족하면 사기에 영향을',
                            '주는 상황이 있고, 사기 게이지에 직접 영향을',
                            '주는 능력도 있습니다.']),
            (38, 368, 23, ['사기에 영향을 주는 조건의 상세는 사기에 대한',
                            '영향 탭에서 확인할 수 있습니다.'], 0),
        ]),
    'global_tfa_tuto4000_5.png': dict(
        banner='사기 시스템', banner_no=None,
        heading=['사기 게이지와', '사기 관련 능력'], heading_size=32, smooth=True,
        blocks=[
            (38, 200, 25, ['사기에 대한 영향 중에는 전투에서 한 번만',
                            '발동하는 것도 있고, 한쪽에만 발동하는 것도',
                            '있습니다.']),
            (38, 308, 25, ['사기를 부여하는 능력도 있습니다! 사기의 오르내림을',
                            '조절할 수 있으면 팽팽한 전투의 흐름을 바꿀 수',
                            '있습니다!'], 25),
            (38, 425, 24, ['참고: 이전 페이지에 표시된 사기 수치값은 플레이어',
                            '사기의 100%로부터의 변화를 나타냅니다. 양수값은',
                            '사기 게이지가 플레이어에게 유리함을, 음수값은',
                            '적에게 유리함을 의미합니다.']),
        ]),
    'global_tfa_tuto4000_6.png': dict(
        banner='사기 시스템', banner_no=None,
        heading=['사기 게이지와', '사기 관련 능력'], heading_size=32, smooth=True,
        blocks=[
            (38, 192, 23, ['사기 게이지 도입과 함께 사기에 영향을 주는',
                            '다양한 유닛 능력이 등장합니다.'], 0, 188, 250),
            (38, 252, 21, ['어떤 능력은 사기에 영향을 주거나 사기 게이지의',
                            '영향을 받습니다. 영향을 받는 능력은 선택할 때',
                            '화려한 테두리로 구별할 수 있습니다.'], 0, 248, 342),
            (38, 434, 22, ['능력의 위력은 전투 중 사기 게이지 상태에 따라',
                            '강해지거나 약해질 수 있습니다!'], 2, 428, 506),
            (38, 514, 22, ['참고: 일부 능력은 사기 게이지 없는 전투에서 쓸 수',
                            '없고, 이계의 결전 밖에서는 사기 관련 효과가 없어',
                            '사용할 수 없습니다. 유닛이 사기에 주는 영향을',
                            '확인해 잠재력을 끝까지 활용하세요!'], 4, 506, 692),
        ]),
    'global_tfa_tuto5000_1.png': dict(
        banner='매니아 모드', banner_no='1', heading='매니아 모드', heading_x=380, smooth=True,
        blocks=[
            (38, 205, 24, ['매니아 모드는 사기 게이지가 일정 기준을',
                            '넘어서 이동하면 활성화되는 시스템입니다.']),
            (38, 386, 23, ['매니아 모드가 활성화된 다음 턴에 적이 반응하여',
                            '행동이 바뀔 수 있습니다.'], 4, 378, 466),
        ]),
    'global_tfa_tuto5000_2.png': dict(
        banner='매니아 모드', banner_no='2', heading='매니아 모드', heading_x=380, smooth=True,
        blocks=[
            (38, 194, 20, ['매니아 모드 중 일부 유닛은 집중 능력을 얻습니다.',
                            '집중 능력은 집중을 쌓아 주는 피해량을 높이거나',
                            '받는 피해를 줄이는 등의 효과를 내는 일시적',
                            '능력입니다.'], -4, 190, 300),
            (38, 428, 23, ['집중 능력의 강함과 효과는 유닛마다 다릅니다.'], 4, 420, 470),
            (38, 608, 23, ['집중을 충분히 모으면 집중 젬이 형성됩니다.'], 4, 600, 656),
        ]),
    'global_tfa_tuto5000_3.png': dict(
        banner='매니아 모드', banner_no='3', heading='매니아 모드', heading_x=380, smooth=True,
        blocks=[
            (38, 196, 22, ['일부 유닛은 집중 젬을 소비해 버텍스 능력을',
                            '사용합니다. 버텍스를 쓰면 매니아 모드가 끝나고',
                            '적은 원래 상태로 돌아갑니다. 젬을 더 소비하면',
                            '적을 더 약하게 만들 수 있습니다.'], -2, 192, 318),
            (38, 436, 22, ['집중 젬을 최대까지 소비하면 찬스 타임이',
                            '활성화됩니다.'], 2, 428, 502),
            (38, 624, 22, ['찬스 타임 중에 적을 쓰러뜨리면 점수 보너스를',
                            '받습니다.'], 2, 618, 692),
        ]),
    'global_tfa_tuto5000_4.png': dict(
        banner='버텍스 능력', banner_no=None, heading='버텍스 능력', heading_x=380, smooth=True,
        blocks=[
            (38, 198, 21, ['버텍스 능력은 매니아 모드 중인 사기 전투에서',
                            '사용할 수 있습니다.'], 2, 192, 266),
            (38, 390, 23, ['버텍스 능력은 저장된 집중 젬을 모두 소비하며,',
                            '효과는 소비한 젬 수에 따라 달라집니다.'], 4, 382, 476),
            (38, 488, 23, ['매니아 모드 중에는 버텍스 능력을 하나만 사용할 수',
                            '있으니, 능력을 신중히 선택하세요!'], 4, 478, 572),
        ]),
}


def font(size):
    return ImageFont.truetype(str(FONT), size)


def repaint(draw_img, box, iters=260):
    """Harmonic inpaint of box: border pixels fixed, interior relaxed to neighbour average (smooth gradient bg)."""
    x0, y0, x1, y1 = box
    arr = np.asarray(draw_img).astype(np.float32)
    crop = arr[y0:y1, x0:x1].copy()
    pad = 3
    src = arr[max(0, y0 - pad):y1 + pad, max(0, x0 - pad):x1 + pad].copy()
    inner = src[pad:src.shape[0] - pad, pad:src.shape[1] - pad]
    work = src.copy()
    work[pad:src.shape[0] - pad, pad:src.shape[1] - pad] = inner.mean(axis=(0, 1))
    fixed = np.ones(work.shape[:2], dtype=bool)
    fixed[pad:src.shape[0] - pad, pad:src.shape[1] - pad] = False
    for _ in range(iters):
        avg = (work[:-2, 1:-1] + work[2:, 1:-1] + work[1:-1, :-2] + work[1:-1, 2:]) * 0.25
        m = ~fixed[1:-1, 1:-1]
        work[1:-1, 1:-1][m] = avg[m]
    out = np.asarray(draw_img).copy()
    out[y0:y1, x0:x1] = work[pad:src.shape[0] - pad, pad:src.shape[1] - pad].astype(np.uint8)
    draw_img.paste(Image.fromarray(out), (0, 0))


def repaint_smooth(draw_img, box, iters=400):
    """Correct harmonic inpaint (repaint() above assigns through a boolean
    copy, so its relaxation is a no-op and it flat-fills). Used only for the
    14 new pages (spec['smooth']) so the first 4 pages stay byte-identical."""
    x0, y0, x1, y1 = box
    arr = np.asarray(draw_img).astype(np.float32)
    pad = 3
    src = arr[max(0, y0 - pad):y1 + pad, max(0, x0 - pad):x1 + pad].copy()
    inner = src[pad:src.shape[0] - pad, pad:src.shape[1] - pad]
    work = src.copy()
    work[pad:src.shape[0] - pad, pad:src.shape[1] - pad] = inner.mean(axis=(0, 1))
    fixed = np.ones(work.shape[:2], dtype=bool)
    fixed[pad:src.shape[0] - pad, pad:src.shape[1] - pad] = False
    m = ~fixed[1:-1, 1:-1]
    for _ in range(iters):
        avg = (work[:-2, 1:-1] + work[2:, 1:-1] + work[1:-1, :-2] + work[1:-1, 2:]) * 0.25
        sub = work[1:-1, 1:-1]
        sub[m] = avg[m]
    out = np.asarray(draw_img).copy()
    out[y0:y1, x0:x1] = work[pad:src.shape[0] - pad, pad:src.shape[1] - pad].astype(np.uint8)
    draw_img.paste(Image.fromarray(out), (0, 0))


def erase_clean_bg(draw_img, orig_arr, boxes):
    """Replace text boxes with interpolated clean background rows to avoid border seams."""
    h, w = orig_arr.shape[:2]
    clean_ys = []
    for y in range(184, 702):
        row = orig_arr[y, 32:608, :3]
        if row[:, 0].max() <= 2 and row[:, 2].max() <= 105 and row[168:408, 2].min() >= 25:
            clean_ys.append(y)
    if not clean_ys:
        for b in boxes:
            repaint_smooth(draw_img, b)
        return
    cy = np.array(clean_ys, dtype=np.float32)
    crows = orig_arr[clean_ys, :, :3].astype(np.float32)
    # Merge adjacent/overlapping boxes so top/bottom feathering never leaves a seam over EN text.
    merged = []
    for bx in sorted(boxes, key=lambda b: (b[1], b[3])):
        x0, y0, x1, y1 = max(0, bx[0]), max(0, bx[1]), min(w, bx[2]), min(h, bx[3])
        if merged and y0 <= merged[-1][3] + 6 and x0 <= merged[-1][2] and x1 >= merged[-1][0]:
            px0, py0, px1, py1 = merged[-1]
            merged[-1] = (min(px0, x0), min(py0, y0), max(px1, x1), max(py1, y1))
        else:
            merged.append((x0, y0, x1, y1))
    out = np.asarray(draw_img).copy().astype(np.float32)
    for x0, y0, x1, y1 in merged:
        ys = np.arange(y0, y1, dtype=np.float32)
        hi = np.searchsorted(cy, ys)
        bg = np.empty((y1 - y0, x1 - x0, 3), dtype=np.float32)
        for i, idx in enumerate(hi):
            if idx == 0:
                bg[i] = crows[0, x0:x1]
            elif idx >= len(cy):
                bg[i] = crows[-1, x0:x1]
            else:
                t = (ys[i] - cy[idx - 1]) / max(1.0, cy[idx] - cy[idx - 1])
                bg[i] = crows[idx - 1, x0:x1] * (1.0 - t) + crows[idx, x0:x1] * t
        wx = np.ones(x1 - x0, dtype=np.float32)
        fx = min(14, (x1 - x0) // 4)
        if fx > 0:
            wx[:fx] = np.linspace(0.0, 1.0, fx)
            wx[-fx:] = np.linspace(1.0, 0.0, fx)
        wy = np.ones(y1 - y0, dtype=np.float32)
        fy = min(3, (y1 - y0) // 6)
        if fy > 0:
            wy[:fy] = np.linspace(0.0, 1.0, fy)
            wy[-fy:] = np.linspace(1.0, 0.0, fy)
        m = (wy[:, None] * wx[None, :])[:, :, None]
        out[y0:y1, x0:x1, :3] = bg * m + out[y0:y1, x0:x1, :3] * (1.0 - m)
    draw_img.paste(Image.fromarray(np.clip(out, 0, 255).astype(np.uint8), 'RGBA'), (0, 0))


def text(draw, xy, s, fnt, anchor='la', fill=WHITE):
    x, y = xy
    draw.text((x + 2, y + 2), s, font=fnt, fill=(0, 0, 0), anchor=anchor)
    draw.text((x, y), s, font=fnt, fill=fill, anchor=anchor)


_HEADER_TMPL_CACHE = {}
_CPK_TUTO_CACHE = {}


def _load_cpk_tutos(cpk_path=None):
    p = Path(cpk_path) if cpk_path else DEFAULT_CPK
    key = str(p.resolve())
    if key in _CPK_TUTO_CACHE:
        return _CPK_TUTO_CACHE[key]
    raw = p.read_bytes()
    sha = hashlib.sha256(raw).hexdigest()
    if sha != ORIG_SHA256:
        raise RuntimeError(
            f'CPK SHA-256 mismatch for {p}: got {sha}, expected {ORIG_SHA256}'
        )
    build_dir = str(ROOT / 'build')
    if build_dir not in sys.path:
        sys.path.insert(0, build_dir)
    import port_gl_units as pgu
    _, members, _ = pgu.read_cpk(raw)
    data = {m['name']: m['body'] for m in members
            if m['name'].startswith('global_tfa_tuto') and m['name'].endswith('.png')}
    _CPK_TUTO_CACHE[key] = data
    return data


def _load_source_image(name, src_dir=None, cpk_path=None):
    sd = Path(src_dir) if src_dir is not None else SRC
    cand = sd / name
    if cand.is_file():
        return Image.open(cand).convert('RGBA')
    cpk = Path(cpk_path) if cpk_path is not None else DEFAULT_CPK
    if cpk.is_file():
        tutos = _load_cpk_tutos(cpk)
        if name in tutos:
            return Image.open(io.BytesIO(tutos[name])).convert('RGBA')
    raise FileNotFoundError(f'Source page {name} not found in {sd} or {cpk}')


def _get_clean_header_template(src_dir=None, cpk_path=None):
    """Build clean 640x96 header bar (y=80..176) from tuto5000_1 (no EN under moogle glove)."""
    sd = Path(src_dir) if src_dir is not None else SRC
    cpk = Path(cpk_path) if cpk_path is not None else DEFAULT_CPK
    key = (str(sd), str(cpk))
    if key in _HEADER_TMPL_CACHE:
        return _HEADER_TMPL_CACHE[key].copy()
    src_im = _load_source_image('global_tfa_tuto5000_1.png', sd, cpk)
    strip = np.asarray(src_im)[80:176, :, :].copy().astype(np.float32)
    ref_x = 212
    clean_band = strip[6:24, :, :3].mean(axis=0)
    ref_col = np.maximum(clean_band[ref_x], 1.0)
    ratio = clean_band / ref_col
    kernel = np.ones(11, dtype=np.float32) / 11.0
    for c in range(3):
        ratio[:, c] = np.convolve(np.pad(ratio[:, c], 5, mode='edge'), kernel, mode='valid')
    vert_col = np.median(strip[26:69, 204:216, :3], axis=1)
    rebuilt = np.clip(vert_col[:, None, :] * ratio[None, 216:428, :], 0, 255)
    tx0, tx1 = 216, 428
    blend = np.ones(tx1 - tx0, dtype=np.float32)
    f = 6
    blend[:f] = np.linspace(0.0, 1.0, f)
    blend[-f:] = np.linspace(1.0, 0.0, f)
    orig_patch = strip[26:69, tx0:tx1, :3]
    strip[26:69, tx0:tx1, :3] = rebuilt * blend[None, :, None] + orig_patch * (1.0 - blend[None, :, None])
    tmpl = Image.fromarray(np.clip(strip, 0, 255).astype(np.uint8), 'RGBA')
    _HEADER_TMPL_CACHE[key] = tmpl
    return tmpl.copy()


def _replace_1000_1_center_banner(img, label):
    """Replace 'Clash of Wills' inside the stained-glass center banner on 1000_1."""
    arr = np.asarray(img.convert('RGBA')).copy()
    x0, y0, x1, y1 = 158, 344, 482, 392
    sub = arr[y0:y1, x0:x1, :3]
    lum = sub.mean(axis=2)
    sat = sub.max(axis=2).astype(np.int32) - sub.min(axis=2).astype(np.int32)
    bright_txt = (lum > 152) & (sat < 68)
    yy, xx = np.mgrid[0:(y1 - y0), 0:(x1 - x0)]
    in_text_row = (yy >= 4) & (yy <= 42) & (xx >= 5) & (xx <= (x1 - x0 - 6))
    bright_txt &= in_text_row
    if cv2 is not None:
        mask = cv2.dilate((bright_txt.astype(np.uint8) * 255), np.ones((5, 5), np.uint8), iterations=1)
        near = cv2.dilate((bright_txt.astype(np.uint8) * 255), np.ones((9, 9), np.uint8), iterations=1) > 0
        dark_sh = near & (lum < 65) & in_text_row
        mask = np.where(dark_sh, 255, mask).astype(np.uint8)
        rgb_patch = arr[y0:y1, x0:x1, :3].copy()
        fixed = cv2.inpaint(rgb_patch, mask, 5, cv2.INPAINT_TELEA)
        blur = cv2.GaussianBlur(fixed, (5, 5), 0)
        soft_m = (cv2.GaussianBlur(mask.astype(np.float32) / 255.0, (5, 5), 0))[..., None]
        blended = fixed.astype(np.float32) * (1.0 - 0.35 * soft_m) + blur.astype(np.float32) * (0.35 * soft_m)
        arr[y0:y1, x0:x1, :3] = np.clip(blended, 0, 255).astype(np.uint8)
        out = Image.fromarray(arr, 'RGBA')
    else:
        out = img.copy()
        repaint_smooth(out, (x0 + 6, y0 + 6, x1 - 6, y1 - 6), iters=500)

    ss = 4
    tw, th = (x1 - x0) * ss, (y1 - y0) * ss
    fnt = ImageFont.truetype(str(FONT), 36 * ss)
    fill_mask = Image.new('L', (tw, th), 0)
    ol_mask = Image.new('L', (tw, th), 0)
    df = ImageDraw.Draw(fill_mask)
    do = ImageDraw.Draw(ol_mask)
    cx, cy = tw / 2.0, 23.0 * ss
    chars = list(label)
    spacing = 8 * ss
    widths = [df.textlength(ch, font=fnt) for ch in chars]
    total_w = sum(widths) + spacing * (len(chars) - 1)
    px = cx - total_w / 2.0
    for ch, cw in zip(chars, widths):
        df.text((px + cw / 2.0, cy), ch, font=fnt, fill=255, anchor='mm')
        do.text((px + cw / 2.0, cy), ch, font=fnt, fill=255, anchor='mm',
                stroke_width=int(1.8 * ss), stroke_fill=255)
        px += cw + spacing

    layer = Image.new('RGBA', (tw, th), (0, 0, 0, 0))
    glow_mask = ol_mask.filter(ImageFilter.GaussianBlur(radius=4.5 * ss))
    glow_layer = Image.new('RGBA', (tw, th), (70, 170, 255, 215))
    glow_layer.putalpha(glow_mask.point(lambda p: int(min(255, p * 1.15))))
    layer.alpha_composite(glow_layer)
    sh_layer = Image.new('RGBA', (tw, th), (6, 18, 42, 200))
    sh_mask = ol_mask.filter(ImageFilter.GaussianBlur(radius=1.8 * ss))
    sh_layer.putalpha(sh_mask)
    layer.alpha_composite(sh_layer, (int(1.5 * ss), int(2.0 * ss)))
    ol_layer = Image.new('RGBA', (tw, th), (24, 58, 108, 220))
    ol_layer.putalpha(ol_mask)
    layer.alpha_composite(ol_layer)
    fm = np.asarray(fill_mask)
    ys, _ = np.where(fm > 12)
    fill_rgba = np.zeros((th, tw, 4), dtype=np.uint8)
    if len(ys):
        gy0, gy1 = int(ys.min()), int(ys.max())
        grad_y = np.linspace(0.0, 1.0, max(1, gy1 - gy0 + 1))
        for ci, (c0, c1) in enumerate(((255, 218), (255, 228), (255, 245))):
            fill_rgba[gy0:gy1 + 1, :, ci] = np.clip(c0 + (c1 - c0) * grad_y, 0, 255).astype(np.uint8)[:, None]
        fill_rgba[:, :, 3] = fm
    layer.alpha_composite(Image.fromarray(fill_rgba, 'RGBA'))
    layer = layer.resize((x1 - x0, y1 - y0), Image.Resampling.LANCZOS)
    out.alpha_composite(layer, (x0, y0))
    return out


def make_page(name, spec, src_dir=None, cpk_path=None):
    img = _load_source_image(name, src_dir, cpk_path)
    assert img.size == (640, 755), (name, img.size)
    orig_arr = np.asarray(img).copy()
    ImageDraw.Draw(img).rectangle([208, 6, 432, 38], fill=(0, 16, 25, 255))
    img.paste(_get_clean_header_template(src_dir, cpk_path), (0, 80))
    boxes = []
    for blk in spec['blocks']:
        x, y, size, lines = blk[:4]
        extra = blk[4] if len(blk) > 4 else 8
        lh = int(size * 1.42)
        if len(blk) >= 7:
            by0, by1 = blk[5], blk[6]
        else:
            by0, by1 = y - 6, y + lh * len(lines) + extra
        boxes.append((x - 6, by0, 624, by1))
    if spec.get('smooth'):
        erase_clean_bg(img, orig_arr, boxes)
    else:
        for b in boxes:
            repaint(img, b)
    if spec.get('center_banner'):
        img = _replace_1000_1_center_banner(img, spec['center_banner'])
    d = ImageDraw.Draw(img)
    f_banner = font(21)
    bw = d.textlength(spec['banner'], font=f_banner)
    if spec.get('banner_no'):
        gap, r = 8, 11
        total_w = bw + gap + 2 * r
        start_x = 320 - total_w / 2
        text(d, (start_x + bw / 2, 22), spec['banner'], f_banner, anchor='mm')
        cx, cy = start_x + bw + gap + r, 22
        d.ellipse([cx - r, cy - r, cx + r, cy + r], outline=WHITE, width=2)
        text(d, (cx, cy + 1), spec['banner_no'], font(17), anchor='mm')
    else:
        text(d, (320, 22), spec['banner'], f_banner, anchor='mm')
    heading = spec['heading']
    hsize = spec.get('heading_size', 42)
    hlines = heading if isinstance(heading, (list, tuple)) else [heading]
    hlh = int(hsize * 1.24)
    hx = spec.get('heading_x', 380)
    for i, hline in enumerate(hlines):
        hy = 126 + (i - (len(hlines) - 1) / 2) * hlh
        text(d, (hx, hy), hline, font(hsize), anchor='mm')
    for blk in spec['blocks']:
        x, y, size, lines = blk[:4]
        f = font(size)
        lh = int(size * 1.42)
        for i, line in enumerate(lines):
            assert d.textlength(line, font=f) <= 590, (name, line)
            if line:
                text(d, (x, y + i * lh), line, f)
    return img


def main():
    sys.stdout.reconfigure(encoding='utf-8')
    parser = argparse.ArgumentParser()
    parser.add_argument('--src', type=Path, default=SRC)
    parser.add_argument('--out', type=Path, default=OUT)
    parser.add_argument('--cmp-out', type=Path, default=CMP_OUT)
    parser.add_argument('--cpk', type=Path, default=DEFAULT_CPK)
    args = parser.parse_args()
    args.out.mkdir(parents=True, exist_ok=True)
    args.cmp_out.mkdir(parents=True, exist_ok=True)
    for name, spec in sorted(PAGES.items()):
        mock = make_page(name, spec, args.src, args.cpk)
        mock.save(args.out / name)
        orig = _load_source_image(name, args.src, args.cpk)
        cmp_img = Image.new('RGBA', (1280, 755), (0, 0, 0, 255))
        cmp_img.paste(orig, (0, 0))
        cmp_img.paste(mock, (640, 0))
        cmp_img.save(args.cmp_out / ('compare_' + name))
        print(name, mock.size, '->', args.out / name)
    print('done:', args.out)


if __name__ == '__main__':
    main()
