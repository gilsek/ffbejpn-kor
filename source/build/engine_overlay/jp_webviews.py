from __future__ import annotations

import contextlib
import copy
import re
import sys
import urllib.parse
from html import escape

_INSTALLED = False

PASSTHROUGH_SUFFIXES = (
    '/summons_list.php',
    '/arms_reward.php',
    '/howtoplay_bugukyouka.html',
    '/spChallenge.php',
)

PASSTHROUGH_PREFIXES = (
    '/exvius/',
    '/actionSymbol/',
)

ASSET_EXTENSIONS = (
    '.dat', '.cpk', '.png', '.jpg', '.jpeg', '.webp',
    '.mp3', '.ogg', '.acb', '.awb',
    '.json', '.csv', '.txt', '.bin', '.js', '.css',
)

FALLBACK_MARKERS = (
    '/lapis/content/',
    '/lapis/app/php/web/statics/',
    '/helpchild/',
    '/content/',
    '/noticetop/',
    '/archives/',
)

_STYLE = (
    '*{box-sizing:border-box}'
    'body{margin:0;padding:14px 12px 28px;background:#0c1b33;color:#e8effa;'
    'font-family:"Apple SD Gothic Neo","Malgun Gothic","Noto Sans KR",sans-serif;'
    'font-size:14px;line-height:1.58}'
    '.wrap{max-width:720px;margin:0 auto}'
    '.head{background:linear-gradient(180deg,#183660,#102544);'
    'border:1px solid #4d6f9e;border-radius:8px;padding:14px 16px;margin-bottom:14px}'
    '.badge{display:inline-block;padding:2px 8px;border-radius:4px;font-size:11px;'
    'font-weight:700;background:#264c7f;color:#ffe398;margin-bottom:6px}'
    'h1{margin:0;font-size:18px;color:#ffe398;letter-spacing:-0.2px}'
    '.sub{margin-top:4px;font-size:12px;color:#b8cbe6}'
    '.card{background:#132a4c;border:1px solid #2e4d7a;border-radius:8px;'
    'padding:13px 15px;margin-bottom:11px}'
    'h2{margin:0 0 8px;font-size:15px;color:#ffe398;border-bottom:1px solid #2b4873;padding-bottom:5px}'
    'p{margin:6px 0}'
    'ul{margin:6px 0 2px;padding-left:18px}'
    'li{margin:4px 0}'
    '.hl{color:#ffd875;font-weight:700}'
    '.note{background:#10223d;border-left:3px solid #ffe398;padding:9px 12px;'
    'border-radius:4px;font-size:13px;color:#cbd9ef;margin-top:8px}'
    'table{width:100%;border-collapse:collapse;margin-top:6px;font-size:13px}'
    'th,td{padding:7px 8px;border-bottom:1px solid #26426b;text-align:left}'
    'th{color:#ffe398;font-weight:700;background:#102340}'
    '.num{text-align:right;font-variant-numeric:tabular-nums}'
    '.path{font-family:monospace;font-size:12px;color:#8fb0dc;word-break:break-all}'
    '.pbar{width:100%;height:10px;background:#0c1b33;border:1px solid #355687;border-radius:99px;overflow:hidden;margin:8px 0}'
    '.pbar>div{height:100%;background:linear-gradient(90deg,#d9822b,#ffe398)}'
    '.btn-mp{display:inline-block;padding:7px 12px;border-radius:6px;background:linear-gradient(180deg,#d9822b,#a85a12);'
    'color:#fff;font-weight:700;font-size:13px;text-decoration:none;border:1px solid #ffd978;margin-top:8px}'
    '.btn-mp.armed{background:linear-gradient(180deg,#c93b2b,#8c2216);border-color:#ffb3a7}'
    '.flash-ok{background:#1b3b2f;border:1px solid #48b583;color:#d8ffe9;border-radius:6px;padding:8px 10px;margin-bottom:10px;font-size:13px;font-weight:700}'
    '.badge-ok{display:inline-block;padding:2px 7px;border-radius:4px;font-size:11px;font-weight:700;background:#236647;color:#d8ffe9}'
    '.badge-todo{display:inline-block;padding:2px 7px;border-radius:4px;font-size:11px;font-weight:700;background:#243e66;color:#b8cbe6}'
    '@media (min-width:600px){html{zoom:1.35}}@media (min-width:840px){html{zoom:1.6}}'
)


def _wrap(title, body_html):
    return (
        '<!doctype html><html lang="ko"><head>'
        '<meta charset="utf-8">'
        '<meta name="viewport" content="width=device-width,initial-scale=1">'
        '<title>' + escape(title) + '</title>'
        '<style>' + _STYLE + '</style>'
        '</head><body><div class="wrap">' + body_html + '</div></body></html>'
    )


def _head(badge, title, subtitle=''):
    sub = '<div class="sub">' + escape(subtitle) + '</div>' if subtitle else ''
    return (
        '<div class="head">'
        '<div class="badge">' + escape(badge) + '</div>'
        '<h1>' + escape(title) + '</h1>'
        + sub + '</div>'
    )


def _card(title, paragraphs_or_items):
    parts = ['<div class="card"><h2>' + escape(title) + '</h2>']
    for item in paragraphs_or_items:
        if isinstance(item, (list, tuple)):
            parts.append('<ul>' + ''.join('<li>' + x + '</li>' for x in item) + '</ul>')
        else:
            parts.append(item)
    parts.append('</div>')
    return ''.join(parts)


def _is_passthrough(clean_path):
    if clean_path.startswith(PASSTHROUGH_PREFIXES):
        return True
    if clean_path.endswith(PASSTHROUGH_SUFFIXES):
        return True
    lower = clean_path.lower()
    if lower.endswith(ASSET_EXTENSIONS):
        return True
    return False


def _player_lapis(player):
    if player is None or not hasattr(player, 'data') or not isinstance(player.data, dict):
        return 0, 0
    cur = player.data.get('currencies') or {}
    try:
        free = int(cur.get('lapis_free') or 0)
    except (TypeError, ValueError):
        free = 0
    try:
        paid = int(cur.get('lapis_paid') or 0)
    except (TypeError, ValueError):
        paid = 0
    return free, paid


def _player_parade_stats(player):
    if player is None or not hasattr(player, 'data') or not isinstance(player.data, dict):
        return 0, 0
    parade = player.data.get('exvius_parade')
    if not isinstance(parade, dict):
        return 0, 0
    total_score = 0
    clears = 0
    best_by_mission = parade.get('best_scores') or parade.get('scores') or {}
    if isinstance(best_by_mission, dict):
        for val in best_by_mission.values():
            try:
                total_score += int(val)
            except (TypeError, ValueError):
                pass
    cleared = parade.get('cleared') or parade.get('missions') or {}
    if isinstance(cleared, (dict, list, set, tuple)):
        clears = len(cleared)
    return total_score, clears


def _render_parade_top(player, query):
    total_score, clears = _player_parade_stats(player)
    body = _head('DARK VISIONS', '다크 비전즈 안내', '오프라인 에디션 스코어 & 플레이 가이드')
    body += _card('내 기록 요약', [
        '<table>'
        '<tr><th>항목</th><th class="num">수치</th></tr>'
        f'<tr><td>누적 기록 스코어</td><td class="num">{total_score:,} pt</td></tr>'
        f'<tr><td>기록된 클리어 스테이지</td><td class="num">{clears:,} 개</td></tr>'
        '</table>',
        '<div class="note">오프라인 에디션에서는 시즌 기간 제한 없이 언제든 스테이지에 도전하고 스코어를 갱신할 수 있습니다.</div>',
    ])
    body += _card('플레이 방법 핵심', [
        [
            '적의 약점 <span class="hl">속성</span>과 <span class="hl">공격 타입(물리/마법)</span>에 맞춰 전용 파티를 편성하세요.',
            '스테이지 클리어 시 <span class="hl">최대 대미지 · 클리어 턴 · 피격 대미지 · 전투불능 횟수 · 체인 수</span> 5개 항목으로 스코어가 산정됩니다.',
            '다크 비전즈 전용 파티는 최대 <span class="hl">16개 슬롯</span>까지 저장하여 스테이지별로 교체할 수 있습니다.',
        ],
    ])
    return _wrap('다크 비전즈 안내', body)


def _render_lapis_possessions(player, query):
    free, paid = _player_lapis(player)
    total = free + paid
    body = _head('LAPIS', '라피스 보유 내역', '현재 계정에 보유 중인 라피스 정보')
    body += _card('보유 현황', [
        '<table>'
        '<tr><th>구분</th><th class="num">수량</th></tr>'
        f'<tr><td>무료 라피스</td><td class="num">{free:,}</td></tr>'
        f'<tr><td>유료 라피스</td><td class="num">{paid:,}</td></tr>'
        f'<tr><th>합계</th><th class="num">{total:,}</th></tr>'
        '</table>',
        '<div class="note">오프라인 에디션에서는 유료 결제 기능이 비활성화되어 있으며, 게임 내 보상 및 이벤트로 라피스를 획득할 수 있습니다.</div>',
    ])
    return _wrap('라피스 보유 내역', body)


_STATIC_PAGES = {
    '/howtoplay_dv.html': (
        '다크 비전즈 플레이 방법',
        'HOW TO PLAY',
        '다크 비전즈 플레이 방법',
        '다양한 보스에 맞서 하이 스코어를 노리는 랭킹형 배틀 이벤트',
        [
            ('기본 진행', [
                '<p>각 지역에는 속성이나 물리/마법 내성이 다른 보스가 등장합니다. 1~4스테이지를 돌파해 최종 보스 스테이지에 도전하세요.</p>',
                ['다크 비전즈 전용 파티는 최대 <span class="hl">16개</span>까지 미리 편성해 둘 수 있습니다.',
                 '동료 유닛은 대여할 수 없으며, 보유한 유닛으로만 파티를 구성합니다.'],
            ]),
            ('스코어 평가 5항목', [
                ['<span class="hl">최대 대미지</span>: 1턴에 입힌 합계 대미지 (체인·킬러·약점 속성 활용)',
                 '<span class="hl">클리어 턴 수</span>: 적은 턴으로 격파할수록 고득점',
                 '<span class="hl">피격 대미지</span>: 받은 대미지를 0에 가깝게 억제',
                 '<span class="hl">전투불능 횟수</span>: 0회 클리어 시 만점',
                 '<span class="hl">최대 체인 수</span>: 엘리멘탈 체인을 길게 연결할수록 가점'],
            ]),
        ],
    ),
    '/howtoplay_dva.html': (
        '다크 비전즈 어비스 플레이 방법',
        'HOW TO PLAY',
        '다크 비전즈 어비스 플레이 방법',
        '더 높은 난이도와 강화된 보스가 기다리는 어비스 모드',
        [
            ('어비스 특징', [
                ['일반 다크 비전즈보다 높은 스테이터스와 특수 기믹을 지닌 보스가 등장합니다.',
                 '적의 상태이상·속성 내성·선제 행동을 파악해 방어/해제/킬러를 꼼꼼히 준비하세요.',
                 '스테이지별 스코어 합산과 클리어 보상을 획득할 수 있습니다.'],
            ]),
        ],
    ),
    '/howtoplay_vw.html': (
        '비전즈 월드 플레이 방법',
        'HOW TO PLAY',
        '비전즈 월드 플레이 방법',
        '역대 시리즈 세계관을 무대로 스코어와 소재를 모으는 스페셜 이벤트',
        [
            ('진행 방법', [
                ['각 스테이지 보스를 격파해 스코어를 기록하고, 다음 스테이지를 해금하세요.',
                 '일부 스테이지에서는 이벤트 한정 장비 제작/강화 소재를 드롭합니다.',
                 '보스의 약점 속성과 종족(킬러)에 맞춘 전용 파티 편성이 핵심입니다.'],
            ]),
            ('스코어 공략 팁', [
                ['엘리멘탈 체인 + 피니셔 조합으로 1턴 최대 대미지를 극대화하세요.',
                 '속성 내성 버프·회피·도발 탱커로 피격 대미지와 전투불능을 줄이면 만점에 가까워집니다.'],
            ]),
        ],
    ),
    '/howtoplay_raid.html': (
        '레이드 이벤트 플레이 방법',
        'HOW TO PLAY',
        '레이드 이벤트 플레이 방법',
        '레이드 오브를 소비해 보스에게 도전하고 포인트를 모으는 이벤트',
        [
            ('기본 규칙', [
                ['전용 <span class="hl">레이드 오브</span>를 소비해 보스에 도전합니다.',
                 '입힌 대미지와 난이도에 따라 이벤트 포인트와 레이드 코인을 획득합니다.',
                 '보너스 대상 유닛을 편성하면 코인/포인트 획득량이 증가합니다.'],
            ]),
        ],
    ),
    '/howtoplay_storyevent.html': (
        '스토리 이벤트 플레이 방법',
        'HOW TO PLAY',
        '스토리 이벤트 플레이 방법',
        '유닛들의 외전 스토리를 감상하며 스테이지를 돌파하는 이벤트',
        [
            ('기본 규칙', [
                ['체력을 소비해 스토리 퀘스트를 순서대로 클리어합니다.',
                 '각 스테이지의 <span class="hl">미션 조건</span>을 달성하면 라피스 및 육성 소재를 얻을 수 있습니다.',
                 '후반부 고난도 익스트림/어빌리티 각성 소재 스테이지도 도전해 보세요.'],
            ]),
        ],
    ),
    '/howtoplay_series.html': (
        '시리즈 · 웨이브 이벤트 플레이 방법',
        'HOW TO PLAY',
        '시리즈 · 웨이브 이벤트 플레이 방법',
        '연속 웨이브 전투를 클리어해 이벤트 포인트를 획득하는 이벤트',
        [
            ('기본 규칙', [
                ['시리즈 보너스 유닛을 편성하면 드롭/포인트 보너스가 적용됩니다.',
                 '고난도 EX/보스 웨이브를 클리어할수록 많은 포인트를 얻을 수 있습니다.'],
            ]),
        ],
    ),
    '/howtoplay_rtog.html': (
        'Road to Glory 플레이 방법',
        'HOW TO PLAY',
        'Road to Glory 플레이 방법',
        '기믹 조건을 조합해 하이 스코어에 도전하는 상급자용 배틀',
        [
            ('기본 규칙', [
                ['스테이지에 적용할 <span class="hl">기믹(핸디캡)</span>을 선택할수록 클리어 포인트 배율이 올라갑니다.',
                 '파티 편성과 기믹 조합을 조율해 최고 등급과 보상을 노려보세요.'],
            ]),
        ],
    ),
    '/web/statics/break_top.php': (
        '영웅의 탑 플레이 방법',
        'HOW TO PLAY',
        '영웅의 탑(Break) 플레이 방법',
        '연속 계층을 돌파하는 챌린지 타워 콘텐츠',
        [
            ('진행 안내', [
                ['각 층의 적을 쓰러뜨리고 상층으로 올라가며 클리어 보상을 획득하세요.',
                 '층마다 요구되는 속성·종족·상태이상 대책에 맞춰 파티를 조정하세요.'],
            ]),
        ],
    ),
    '/web/statics/challenge_top.php': (
        '도전의 방 플레이 방법',
        'HOW TO PLAY',
        '도전의 방 플레이 방법',
        '강력한 보스와의 일전을 통해 특별 보상을 얻는 챌린지',
        [
            ('진행 안내', [
                ['보스 패턴과 내성을 확인하고 미션 조건에 맞춰 파티를 편성하세요.',
                 '오프라인 에디션에서도 자유롭게 재도전할 수 있습니다.'],
            ]),
        ],
    ),
    '/web/statics/tower_top.php': (
        '타워 이벤트 플레이 방법',
        'HOW TO PLAY',
        '타워 이벤트 플레이 방법',
        '탑을 오르며 다양한 적과 기믹을 공략하는 이벤트',
        [
            ('진행 안내', [
                ['각 층을 순서대로 클리어하여 보상과 칭호를 획득하세요.',
                 '파티 편성 제한이나 속성 조건이 있는 층은 전용 장비로 보완하세요.'],
            ]),
        ],
    ),
    '/web/statics/web_event_top.php': (
        '웹 이벤트 안내',
        'EVENT INFO',
        '웹 이벤트 안내',
        '오프라인 에디션 이벤트 안내 페이지',
        [
            ('안내', [
                ['<p>이 페이지는 온라인 웹 연동 이벤트 안내 화면입니다. 오프라인 에디션에서는 게임 내 차원의 틈새 및 홈 배너에서 주요 이벤트를 바로 플레이할 수 있습니다.</p>'],
            ]),
        ],
    ),
    '/web/statics/parade_unit_ranking.php': (
        '다크 비전즈 사용 유닛 랭킹',
        'DARK VISIONS',
        '인기 사용 유닛 랭킹 안내',
        '오프라인 에디션 안내',
        [
            ('오프라인 모드 안내', [
                ['<p>실시간 전체 유저 통계 집계는 오프라인 에디션에서 제공되지 않습니다.</p>',
                 '파티 편성 시 적의 약점 속성과 종족 킬러, 디버프/버프 역할을 균형 있게 배치해 보세요.'],
            ]),
        ],
    ),
    '/web/statics/bahamut_raid.php': (
        '레이드 보상 안내',
        'RAID',
        '레이드 개인 보상 · 랭킹 안내',
        '레이드 포인트 보상 정보',
        [
            ('안내', [
                ['<p>레이드 보스를 격파해 획득한 포인트에 따라 개인 보상이 지급됩니다.</p>',
                 '차원의 틈새 이벤트 메뉴에서 현재 누적 포인트와 다음 보상을 확인할 수 있습니다.'],
            ]),
        ],
    ),
    '/web/statics/rb_point_reward.php': (
        '레이드 보스 포인트 보상',
        'RAID',
        '레이드 보스 포인트 보상 안내',
        '오프라인 에디션 보상 안내',
        [
            ('안내', [
                ['<p>보스 격파 시 포인트가 누적되며, 목표 달성 시 보상이 우편함 또는 직접 지급됩니다.</p>'],
            ]),
        ],
    ),
    '/web/statics/wave_reward.php': (
        '웨이브 이벤트 보상 안내',
        'WAVE EVENT',
        '웨이브 이벤트 포인트 보상 안내',
        '오프라인 에디션 보상 안내',
        [
            ('안내', [
                ['<p>웨이브 스테이지를 클리어하면 이벤트 포인트가 누적되어 단계별 보상을 획득할 수 있습니다.</p>'],
            ]),
        ],
    ),
    '/web/statics/mokujin_rank.php': (
        '목인 대미지 랭킹',
        'TRAINING',
        '목인 대미지 랭킹 안내',
        '오프라인 에디션 안내',
        [
            ('안내', [
                ['<p>오프라인 에디션에서는 서버 집계 랭킹이 비활성화되어 있습니다. 목인 전투를 통해 자유롭게 파티 화력을 테스트해 보세요.</p>'],
            ]),
        ],
    ),
    '/web/statics/glory_high_score.php': (
        'Road to Glory 하이스코어',
        'ROAD TO GLORY',
        'Road to Glory 하이스코어 안내',
        '오프라인 에디션 안내',
        [
            ('안내', [
                ['<p>스테이지 클리어 시 기록된 개인 최고 점수는 게임 내 결과 화면에서 확인할 수 있습니다.</p>'],
            ]),
        ],
    ),
    '/web/statics/glory_rank_border.php': (
        'Road to Glory 랭크 보더',
        'ROAD TO GLORY',
        'Road to Glory 랭크 보더 안내',
        '오프라인 에디션 안내',
        [
            ('안내', [
                ['<p>오프라인 에디션에서는 실시간 유저 랭크 보더 집계가 제공되지 않습니다.</p>'],
            ]),
        ],
    ),
    '/help.php': (
        '도움말',
        'HELP',
        'FINAL FANTASY BRAVE EXVIUS 도움말',
        '오프라인 한국어 에디션 기본 가이드',
        [
            ('기본 시스템', [
                ['<span class="hl">홈 / 퀘스트</span>: 스토리, 차원의 틈새, 다크 비전즈, 강림의 방 등 모든 콘텐츠를 플레이할 수 있습니다.',
                 '<span class="hl">유닛 / 장비</span>: 유닛 각성(★5~NV), 트러스트 마스터, 비전 카드, 무구 강화를 지원합니다.',
                 '<span class="hl">소환</span>: 보유한 라피스와 티켓으로 다양한 소환 배너를 이용할 수 있습니다.',
                 '<span class="hl">저장 데이터</span>: 모든 진행 내역은 기기 내 로컬 저장소에 자동 저장됩니다.'],
            ]),
        ],
    ),
    '/helpchild/etc/2.php': (
        '데이터 인계 안내',
        'HELP',
        '데이터 인계 및 백업 안내',
        '오프라인 에디션 세이브 데이터 관리',
        [
            ('안내', [
                ['<p>오프라인 에디션에서는 외부 계정 연동 및 서버 인계 코드가 사용되지 않습니다.</p>',
                 '플레이 데이터는 기기 내부 저장소에 자동으로 저장됩니다.'],
            ]),
        ],
    ),
    '/helpchild/unit/25.php': (
        '유닛 스테이터스 안내',
        'HELP',
        '유닛 스테이터스 · 육성 가이드',
        '공격·마력·체력·정신·킬러 등 주요 능력치 설명',
        [
            ('주요 능력치', [
                ['<span class="hl">HP / MP</span>: 체력과 어빌리티 사용 자원',
                 '<span class="hl">공격 / 마력</span>: 물리 공격 및 마법 공격 위력에 영향',
                 '<span class="hl">방어 / 정신</span>: 물리·마법 피격 대미지 경감 및 회복량에 영향',
                 '<span class="hl">LB / 킬러 / 속성</span>: 리미트 버스트 강화, 특정 종족 대미지 증가, 속성 내성'],
            ]),
        ],
    ),
    '/content/credit/index.html': (
        '크레딧',
        'CREDITS',
        'FINAL FANTASY BRAVE EXVIUS',
        '오프라인 한국어 에디션',
        [
            ('정보', [
                ['<p>© SQUARE ENIX / Developed by Alim Co., Ltd.</p>',
                 '<p>본 빌드는 한국어 번역 및 오프라인 보존 구동 환경이 적용되어 있습니다.</p>'],
            ]),
        ],
    ),
    '/web/statics/campaign.php': (
        '시리얼 코드',
        'CAMPAIGN',
        '시리얼 코드 입력 안내',
        '오프라인 에디션 안내',
        [
            ('안내', [
                ['<p>오프라인 에디션에서는 온라인 시리얼 코드 인증 서버가 동작하지 않습니다.</p>'],
            ]),
        ],
    ),
    '/web/statics/sqex_mail_magazine.php': (
        '메일 매거진',
        'INFO',
        '메일 매거진 안내',
        '오프라인 에디션 안내',
        [
            ('안내', [
                ['<p>오프라인 에디션에서는 외부 웹 연동 기능이 비활성화되어 있습니다.</p>'],
            ]),
        ],
    ),
    '/web/statics/contactck.php': (
        '문의 ID 확인',
        'SUPPORT',
        '문의 ID 확인',
        '오프라인 에디션 안내',
        [
            ('안내', [
                ['<p>오프라인 에디션에서는 온라인 고객지원 서버에 연결되지 않습니다.</p>'],
            ]),
        ],
    ),
    '/web/statics/refund.php': (
        '환불 안내',
        'INFO',
        '환불 안내',
        '오프라인 에디션 안내',
        [
            ('안내', [
                ['<p>오프라인 에디션에는 유료 결제 및 환불 기능이 포함되어 있지 않습니다.</p>'],
            ]),
        ],
    ),
    '/web/statics/refund_contact.php': (
        '환불 문의 안내',
        'INFO',
        '환불 문의 안내',
        '오프라인 에디션 안내',
        [
            ('안내', [
                ['<p>오프라인 에디션에는 유료 결제 및 환불 기능이 포함되어 있지 않습니다.</p>'],
            ]),
        ],
    ),
    '/recommendation': (
        '추천 정보',
        'INFO',
        '추천 정보',
        '오프라인 에디션 안내',
        [
            ('안내', [
                ['<p>오프라인 에디션에서는 외부 스토어 추천 링크를 열지 않습니다.</p>'],
            ]),
        ],
    ),
    '/archives/1294': (
        '무구 강화 이벤트 안내',
        'NOTICE',
        '무구 강화 이벤트 (단철성 멜피키아)',
        '46시즌 7일 주기 자동 순환 · 보상 달성 시 다음 시즌 전환',
        [
            ('시즌 순환 및 보상 규칙', [
                ['총 <span class="hl">46개 시즌(70001 ~ 70047)</span>의 포인트 달성 보상(각 62단계)이 순환합니다.',
                 '각 시즌은 <span class="hl">7일 주기</span>로 진행되며, 기간이 지나거나 62단계 보상을 모두 획득하면 자동으로 다음 시즌으로 넘어갑니다.',
                 '원할 때는 무구 강화 메인 화면의 <span class="hl">[다음 시즌으로 넘어가기 (보상 리셋)]</span> 버튼으로 즉시 다음 시즌으로 전환할 수 있습니다.'],
            ]),
            ('플레이 안내', [
                ['전 카테고리의 무기를 제한 없이 강화할 수 있으며, 최대 3개의 어빌리티를 부여할 수 있습니다.',
                 '무구강화 오브는 최대 10개까지 보유하며 3분마다 1개씩 자동 회복됩니다.'],
            ]),
        ],
    ),
}


def _build_static_html(spec):
    title, badge, heading, sub, cards = spec
    parts = [_head(badge, heading, sub)]
    for card_title, items in cards:
        parts.append(_card(card_title, items))
    return _wrap(title, ''.join(parts))


_MP_KO_NAMES = {
    '10:902000405': '자보텐 엠페러',
    '10:906000104': '슈퍼 트러스트 모그리',
    '10:906000105': '슈퍼 트러스트 모그리 (ALL)',
    '20:235037700': '마스터 크라운',
    '23:110': '체력 회복약 50',
    '23:120': '체력 회복약 100',
}


def _format_mp_reward(reward_spec):
    if not reward_spec:
        return '-'
    parts = []
    for entry in str(reward_spec).split(','):
        bits = entry.strip().split(':')
        if len(bits) < 3 or not (bits[0].isdigit() and bits[1].isdigit() and bits[2].isdigit()):
            continue
        kind, iid, cnt = int(bits[0]), int(bits[1]), int(bits[2])
        if kind == 50:
            parts.append(f'라피스 ×{cnt:,}')
        elif kind == 30:
            parts.append(f'{cnt:,} 길')
        else:
            key = f'{kind}:{iid}'
            label = _MP_KO_NAMES.get(key)
            if not label:
                try:
                    import jp_equip_grow as jeg
                    import player_state as ps
                    label = jeg.reward_label(ps, kind, iid)
                except Exception:
                    label = None
            if not label or label == key:
                label = f'보상 ({key})'
            parts.append(f'{label} ×{cnt:,}')
    return ', '.join(parts) if parts else str(reward_spec)


def _render_monthly_pass(player, query='', switched=False):
    import time
    now_ts = int(time.time())
    today_ymd = time.strftime('%Y%m%d', time.localtime(now_ts))

    mp = {'start_ts': now_ts, 'end_ts': now_ts + 30 * 86400, 'continues': 1}
    try:
        import jp_home_features as jhf
        if player is not None:
            got_mp = jhf.ensure_monthly_pass(player, now=now_ts)
            if isinstance(got_mp, dict):
                mp = got_mp
    except Exception:
        pass

    def _sint(v, default=0):
        try:
            return int(v)
        except (TypeError, ValueError):
            return default

    cur_cid = 2002 if _sint(mp.get('continues'), 1) >= 3 else 2001
    cur_day = 0
    paid_today = False
    if player is not None and isinstance(getattr(player, 'data', None), dict):
        lb = player.data.get('jp_login_bonus') or {}
        if isinstance(lb, dict):
            paid_today = str(lb.get('mp_paid_day') or '') == today_ymd
            for s in lb.get('sp_slots') or []:
                if isinstance(s, dict) and _sint(s.get('slot'), -1) == 3:
                    cur_cid = _sint(s.get('id'), cur_cid) or cur_cid
                    cur_day = _sint(s.get('day'), 0)
                    break

    days_list = []
    try:
        import jp_login_bonus as jlb
        days_list = (jlb._sp_pool().get('campaigns') or {}).get(cur_cid) or []
    except Exception:
        pass
    max_days = len(days_list) or 30
    pct = min(100, int(round((cur_day / max_days) * 100))) if max_days else 0
    end_ts = _sint(mp.get('end_ts'), now_ts + 30 * 86400) or (now_ts + 30 * 86400)
    rem = max(0, end_ts - now_ts)
    rem_d, rem_h = rem // 86400, (rem % 86400) // 3600
    end_txt = time.strftime('%Y-%m-%d %H:%M', time.localtime(end_ts))
    pass_name = '먼슬리 패스 (연속 특전 #2002)' if cur_cid == 2002 else '먼슬리 패스 (기본 #2001)'
    today_badge = '<span class="badge-ok">오늘 수령 완료</span>' if paid_today else '<span class="badge-todo">오늘 수령 대기</span>'

    flash = (
        '<div class="flash-ok">먼슬리 패스가 초기화되어 다음 30일 패스로 전환되었습니다! (다음 접속 시 1일차부터 지급)</div>'
        if switched else ''
    )

    body = _head('MONTHLY PASS', '먼슬리 패스 현황 및 혜택', f'{pass_name} · 연속 {int(mp.get("continues") or 1)}회차')
    body += flash
    body += _card('진행 상황', [
        f'<p><b>진행도</b>: <span class="hl">{cur_day} / {max_days}일</span> ({pct}%) &nbsp; {today_badge}</p>'
        f'<div class="pbar"><div style="width:{pct}%"></div></div>'
        f'<p><b>남은 기간</b>: {rem_d}일 {rem_h}시간 ({escape(end_txt)}까지 · 재접속 시 1일차씩 진행)</p>'
        '<a class="btn-mp" href="/lapis/content/monthly_pass.html?reset_mp=1" '
        'onclick="if(!this.dataset.armed){this.dataset.armed=1;this.className=\'btn-mp armed\';'
        'this.textContent=\'한 번 더 눌러 패스 초기화 확정\';return false;}">'
        '패스 초기화 / 다음 패스 전환</a>',
    ])
    body += _card('먼슬리 패스 혜택 (메리트)', [
        [
            '<span class="hl">전용 로그인 보너스</span>: 접속(재접속)할 때마다 30일 전용 패스 보상을 1일차씩 자동 지급하며, 30일 완료 시 자동 리셋됩니다.',
            '<span class="hl">30일 완주 자동 리셋</span>: 30일차 보상을 모두 수령하면 자동으로 다음 패스(1일차)와 새 30일 기한으로 갱신됩니다.',
            '<span class="hl">오프라인 무료 상시 적용</span>: 별도 결제 없이 활성 상태가 유지됩니다.',
        ],
    ])

    rows_html = []
    for idx, spec in enumerate(days_list, 1):
        done = idx <= cur_day
        badge = '<span class="badge-ok">수령 완료</span>' if done else '<span class="badge-todo">예정</span>'
        rows_html.append(
            f'<tr><td>{idx}일차</td><td>{escape(_format_mp_reward(spec))}</td><td style="text-align:center;white-space:nowrap">{badge}</td></tr>'
        )
    if rows_html:
        body += _card(f'30일 보상 목록 ({pass_name})', [
            '<table><tr><th>일차</th><th>보상 내용</th><th style="text-align:center">상태</th></tr>'
            + ''.join(rows_html) + '</table>',
        ])
    return _wrap('먼슬리 패스', body)


def render_webview(clean_path, query='', player=None):
    norm = re.sub(r'/+', '/', clean_path or '/')
    if _is_passthrough(norm):
        return None

    if norm.endswith('/lapis/content/monthly_pass.html') or norm == '/lapis/content/monthly_pass.html':
        return _render_monthly_pass(player, query)

    for suffix, spec in _STATIC_PAGES.items():
        if norm == suffix or norm.endswith(suffix):
            return _build_static_html(spec)

    if norm.endswith('/web/statics/parade_top.php') or norm == '/web/statics/parade_top.php':
        return _render_parade_top(player, query)

    if norm.endswith('/web/statics/lapis_possessions.php') or norm == '/web/statics/lapis_possessions.php':
        return _render_lapis_possessions(player, query)

    if 'colosseum_event' in norm and norm.endswith('.html'):
        return _build_static_html((
            '콜로세움 이벤트 플레이 방법',
            'HOW TO PLAY',
            '기간 한정 콜로세움 플레이 방법',
            '전용 랭크 배틀을 통해 포인트를 모으는 이벤트',
            [('기본 규칙', [
                ['콜로세움 전용 도전 횟수를 사용해 라이벌과 대전하고 포인트를 획득하세요.'],
            ])],
        ))

    if norm.endswith('/noticetop/index.html') or norm.endswith('/news') or '/archives/' in norm:
        return _build_static_html((
            '공지사항',
            'NOTICE',
            '공지사항',
            'FINAL FANTASY BRAVE EXVIUS 오프라인 한국어 에디션',
            [
                ('운영 안내', [
                    ['홈 상단의 <span class="hl">먼슬리 패스</span>, <span class="hl">다크 비전즈</span>, <span class="hl">다크 비전즈 어비스</span>가 상시 개방되어 있습니다.',
                     '차원의 틈새 이벤트 탭에서 스토리 · 레이드 · 시리즈 · 무구 강화 · 탐색 이벤트를 자유롭게 플레이할 수 있습니다.',
                     '미션 보상과 일일 로그인 보너스는 우편함 또는 즉시 수령으로 제공됩니다.'],
                ]),
            ],
        ))

    if '/content/userpolicysin/' in norm or '/content/userpolicy/' in norm:
        return _build_static_html((
            '이용약관',
            'POLICY',
            '이용약관',
            '오프라인 한국어 에디션 안내',
            [('안내', [
                ['<p>본 클라이언트는 오프라인 환경에서 동작하는 로컬 보존용 빌드입니다.</p>',
                 '<p>계정 생성, 유료 결제, 외부 데이터 전송은 이루어지지 않으며 모든 세이브 데이터는 사용자 기기에만 저장됩니다.</p>'],
            ])],
        ))

    if '/content/policytop/' in norm:
        return _build_static_html((
            '이용약관 · 정책',
            'POLICY',
            '이용약관 및 정책 안내',
            '오프라인 한국어 에디션',
            [('안내', [
                ['<p>본 빌드는 오프라인 구동 환경으로, 네트워크 약관 동의나 외부 서버 통신 없이 모든 기능을 이용할 수 있습니다.</p>'],
            ])],
        ))

    if '/content/regalsin/' in norm:
        return _build_static_html((
            '특정상거래법 표시',
            'LEGAL',
            '특정상거래법 관련 표시',
            '오프라인 에디션 안내',
            [('안내', [
                ['<p>오프라인 에디션에서는 유료 상품 판매 및 전자상거래가 제공되지 않습니다.</p>'],
            ])],
        ))

    if '/content/settlementsin/' in norm:
        return _build_static_html((
            '자금결제법 표시',
            'LEGAL',
            '자금결제법 관련 표시',
            '오프라인 에디션 안내',
            [('안내', [
                ['<p>오프라인 에디션에서는 선불식 지급수단(유료 라피스 판매)이 제공되지 않습니다.</p>'],
            ])],
        ))

    if '/content/contact/' in norm:
        return _build_static_html((
            '문의 · 계정 안내',
            'SUPPORT',
            '문의 및 계정 삭제 안내',
            '오프라인 에디션 안내',
            [('안내', [
                ['<p>오프라인 에디션에서는 온라인 고객지원 및 서버 계정 삭제 요청이 사용되지 않습니다.</p>',
                 '초기화가 필요한 경우 기기의 앱 데이터 삭제로 로컬 세이브를 초기화할 수 있습니다.'],
            ])],
        ))

    if any(m in norm for m in FALLBACK_MARKERS) and (
        norm.endswith('.html') or norm.endswith('.php') or norm.endswith('/')
    ):
        return _build_static_html((
            '안내 페이지',
            'INFO',
            '게임 내 안내',
            '오프라인 에디션 로컬 페이지',
            [('안내', [
                ['<p>오프라인 환경에서 요청된 안내 페이지입니다.</p>',
                 f'<div class="path">요청 경로: {escape(norm)}</div>'],
            ])],
        ))

    return None


def _install_on_handlers(server=None):
    fp = sys.modules.get('ffbe_player')
    srv_mod = server if (server is not None and hasattr(server, 'STATE_LOCK')) else sys.modules.get('capture_server')

    candidates = []
    if server is not None and hasattr(server, 'Handler'):
        candidates.append(server.Handler)
    for mod in list(sys.modules.values()):
        handler = getattr(mod, 'Handler', None)
        if handler is not None and handler not in candidates:
            candidates.append(handler)

    patched = 0
    for handler_cls in candidates:
        if not hasattr(handler_cls, '_cdn_fetch') or getattr(handler_cls, '_jp_webviews_patched', False):
            continue
        original = handler_cls._cdn_fetch

        def fetch(self, _orig=original, _srv=srv_mod, _fp=fp):
            parts = urllib.parse.urlsplit(self.path)
            clean = urllib.parse.unquote(parts.path)
            if _is_passthrough(re.sub(r'/+', '/', clean)):
                return _orig(self)

            lock = getattr(_srv, 'STATE_LOCK', None)
            player = getattr(getattr(_fp, 'State', None), 'player', None) if _fp is not None else None
            norm_clean = re.sub(r'/+', '/', clean or '/')
            qs = urllib.parse.parse_qs(parts.query)
            reset_mp = (
                (norm_clean.endswith('/lapis/content/monthly_pass.html') or norm_clean == '/lapis/content/monthly_pass.html')
                and (qs.get('reset_mp') or [''])[0] == '1'
                and getattr(self, 'command', 'GET') != 'HEAD'
            )
            with (lock if lock is not None else contextlib.nullcontext()):
                if player is None and _srv is not None:
                    player = getattr(getattr(_srv, 'State', None), 'player', None)
                try:
                    if reset_mp and player is not None:
                        switched = False
                        before_data = copy.deepcopy(player.data) if isinstance(getattr(player, 'data', None), dict) else None
                        before_dirty = getattr(player, 'dirty', False)
                        try:
                            import jp_login_bonus as jlb
                            jlb.reset_monthly_pass_progress(player)
                            if _srv is not None and hasattr(_srv, 'st') and hasattr(_srv.st, 'save_state'):
                                _srv.st.save_state()
                            switched = True
                        except Exception as exc:  # noqa: BLE001 - failed reset must not show success
                            if before_data is not None:
                                player.data.clear()
                                player.data.update(before_data)
                            if hasattr(player, 'dirty'):
                                player.dirty = before_dirty
                            print(f'JP webviews: monthly pass reset failed ({exc!r})', flush=True)
                        html = _render_monthly_pass(player, parts.query, switched=switched)
                    else:
                        html = render_webview(clean, parts.query, player=player)
                except Exception as exc:  # noqa: BLE001
                    print(f'JP webviews: render error for {clean!r} ({exc!r})', flush=True)
                    html = _wrap('오류', '<p>페이지를 표시하는 중 오류가 발생했습니다.</p>')

            if html is None:
                return _orig(self)

            if getattr(self, 'command', 'GET') == 'POST':
                try:
                    length = int(self.headers.get('Content-Length') or 0)
                except (TypeError, ValueError):
                    length = 0
                if length > 0:
                    try:
                        self.rfile.read(min(length, 65536))
                    except Exception:  # noqa: BLE001
                        pass

            data = html.encode('utf-8')
            self.send_response(200)
            self.send_header('Content-Type', 'text/html; charset=utf-8')
            self.send_header('Cache-Control', 'no-store')
            self.send_header('Content-Length', str(len(data)))
            self.end_headers()
            if getattr(self, 'command', 'GET') != 'HEAD':
                self.wfile.write(data)
            return

        handler_cls._cdn_fetch = fetch
        handler_cls._jp_webviews_patched = True
        patched += 1
    return patched


def install(server=None):
    global _INSTALLED
    patched = _install_on_handlers(server)
    _INSTALLED = True
    print('JP webviews: Korean WebView pages installed on %d handler(s)' % patched, flush=True)
