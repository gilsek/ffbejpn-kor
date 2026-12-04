"""Exvius KR v0.2.0 -- 61-Banner Gacha Overhaul & Restructure Engine.

Transforms the pre-v0.2.0 79-banner JP `gacha_authored.json` + 155 ported GL
characters into the user-approved 61-banner layout (3 tabs preserved):
  - Tab 1 (`ffbe`):           18 banners (S1, S2 I/II, S3-S5, Anniv I/II,
                              Lineage, Esper/12W, Summer, Halloween/Winter,
                              Spring/LNY/Valentine, Orig I/II, GL Orig I/II, FP)
  - Tab 2 (`ff_series`):      22 banners (All Rare `99200000` + 21 FF titles)
  - Tab 3 (`collaborations`): 21 consolidated banners (0 micro 1-3u banners,
                              0 max_rarity < 5 rare banners)

Key invariants enforced:
  1. All 13 C/Python ticket-bound banner IDs + 99200000 + 99100014 preserved.
  2. NVA duplicates (rarity=7 whose base unit is already in the pool) removed
     across all banners including 99200000, EXCEPT when a banner has 0 Base-NV
     and >0 NVA (e.g. 99920030 SINoALICE), where NVAs are preserved.
  3. 100% playable family preservation: 1,211 rare families (1,056 JP + 155 GL)
     in 99200000 and in exactly one category banner, plus 26 FP families.
  4. Strict bucket rate normalization (make_jp_gacha_rates.py rules) with
     abs(sum(rate) - 1.0) < 1e-9 on every banner.
  5. Flagship-first `preview_units` (max 12; [] on 99100014 & 99200000):
     Cover/Headline Pin -> NV+ Base-NV -> Pure Base-NV -> NVA -> ★5,
     with balanced JP/GL interleaving on mixed banners.
  6. Collision-free stand-in art keys in `jp_banner_art.json` for all 59
     non-native banners (4 new FFBE banners 99100015..99100018 + 55 surviving).
  7. Emits `gacha_restructure_manifest.json` for the Banner Art worker.
"""

from __future__ import annotations

import collections
import copy
import json
import re
import struct
from pathlib import Path

# --------------------------------------------------------------------------- #
# Preserved ticket-bound & native banners (CRITICAL INVARIANT)
# --------------------------------------------------------------------------- #
TICKET_BOUND_BANNER_IDS = frozenset({
    "99210005",  # FFV
    "99210007",  # FFVII
    "99210008",  # FFVIII
    "99210009",  # FFIX
    "99210010",  # FFX
    "99210012",  # FFXII
    "99210013",  # FFXIII
    "99211003",  # FF Type-0
    "99211010",  # FFBE WOTV
    "99920006",  # DQMSL
    "99920024",  # Xenogears
    "99920030",  # SINoALICE
    "99920037",  # DQ Dai
})

BANNER_ALL = "99200000"
BANNER_FP = "99100014"
NATIVE_CPK_BANNERS = {
    BANNER_FP: ("gacha_top_banner_normal_1.png", "gacha_banner_normal.png"),
    BANNER_ALL: ("gacha_top_banner_rare2_1.png", "gacha_20170515_banner_rare.png"),
}

DEVICE_SEASON_ART_REL = "exvius/data/static/client/files/ko/season_art"

# --------------------------------------------------------------------------- #
# Tab 1 (FFBE): 18 banners in display order
# --------------------------------------------------------------------------- #
FFBE_BANNER_SPECS = [
    ("99100001", "1st 시즌 - 라피스 편"),
    ("99100002", "2nd 시즌 I - 팔라디아 전반"),
    ("99100015", "2nd 시즌 II - 팔라디아 후반"),
    ("99100003", "3rd 시즌 - 할로우 편"),
    ("99100004", "4th 시즌 - 리보니아 편"),
    ("99100005", "5th 시즌 - 카오스 편"),
    ("99100006", "주년 스토리 I - 재림의 제전"),
    ("99100007", "주년 스토리 II - 망국의 역습"),
    ("99100008", "마장의 계보"),
    ("99100009", "환수·십이무구"),
    ("99100010", "수영복·여름 스페셜"),
    ("99100011", "할로윈·겨울 스페셜"),
    ("99100016", "봄·설날·발렌타인 스페셜"),
    ("99100012", "오리지널 I - 왕국의 기사"),
    ("99100013", "오리지널 II - 이계의 강자"),
    ("99100017", "GL 오리지널 I - 프리커서 & 팬페스타"),
    ("99100018", "GL 오리지널 II - 이계의 결전"),
    ("99100014", "우정 포인트 소환"),
]

# --------------------------------------------------------------------------- #
# Tab 3 (Collaborations): 21 consolidated banners in display order
# --------------------------------------------------------------------------- #
COLLAB_CONSOLIDATION = [
    ("99920027", "FF 외전 콜라보 컬렉션", ["99920027", "99911011", "99920004", "99920021"]),
    ("99920029", "드래곤 퀘스트 XI S", ["99920029"]),
    ("99920006", "드래곤 퀘스트 몬스터즈 슈퍼 라이트", ["99920006"]),
    ("99920037", "드래곤 퀘스트 다이의 대모험", ["99920037"]),
    ("99920039", "드래곤 퀘스트 열전 로토의 문장", ["99920039"]),
    ("99920012", "성검전설 시리즈", ["99920011", "99920005", "99920012", "99920035", "99920049"]),
    ("99920008", "사가 시리즈", ["99920043", "99920044", "99920008", "99920045", "99920046", "99920002"]),
    ("99920033", "킹덤 하츠 시리즈", ["99920028", "99920033", "99920034"]),
    ("99920013", "브레이블리 시리즈", ["99920013", "99920015", "99920014"]),
    ("99920010", "니어: 오토마타", ["99920010"]),
    ("99920030", "시노앨리스", ["99920030"]),
    ("99920024", "제노기어스", ["99920024"]),
    ("99920022", "발키리 프로파일", ["99920022"]),
    ("99920048", "스타 오션 시리즈", ["99920048"]),
    ("99920038", "스퀘어에닉스 명작 RPG", ["99920038", "99920025", "99920036", "99920042", "99920001"]),
    ("99920032", "강철의 연금술사", ["99920032"]),
    ("99920051", "구루구루 & 파푸와군", ["99920051", "99920050"]),
    ("99920007", "몬스터 헌터 익스플로어", ["99920007"]),
    ("99920003", "브레이브 프론티어", ["99920003"]),
    ("99920023", "액션·어드벤처 콜라보", ["99920023"]),
    ("99920009", "아티스트 스페셜", ["99920009", "99920031"]),
]

# --------------------------------------------------------------------------- #
# JP unit reassignments across FFBE banners (by base unit_id)
# --------------------------------------------------------------------------- #
JP_UNIT_MOVES = {
    # 파멸의 환수 7인 + 카오스=비스마르크: 99100007 -> 99100009 (환수·십이무구)
    "100043007": "99100009",  # 레인 -파멸의 환수-
    "100043107": "99100009",  # 라스웰 -파멸의 환수-
    "100043207": "99100009",  # 피나 -파멸의 환수-
    "100043307": "99100009",  # 카오스=비스마르크
    "100043407": "99100009",  # 네일리카 -파멸의 환수-
    "100043507": "99100009",  # 샤를로트 -파멸의 환수-
    "100043607": "99100009",  # 마인 피나 -파멸의 환수-
    "100043707": "99100009",  # 류스 -파멸의 환수-
    # JP Summer unit stuck in Orig II -> 99100010 (수영복·여름 스페셜)
    "100026705": "99100010",  # 트로피컬 니콜
    # JP New Year kimono / dress-up / 무신참예 4인 / Valentine -> 99100016 (봄·설날·발렌타인 스페셜)
    "100021905": "99100016",  # 기모노 아야카
    "100024305": "99100016",  # 기모노 피나
    "100022005": "99100016",  # 드레스업 아이린
    "100022017": "99100016",  # 드레스업 아이린 (NVA, pruned)
    "100042307": "99100016",  # 드레스업 아야카
    "100039307": "99100016",  # 레인 -무신참예-
    "100039407": "99100016",  # 마인 피나 -무신참예-
    "100039507": "99100016",  # 포네 -무신참예-
    "100039607": "99100016",  # 레프티아 -무신참예-
    "100024105": "99100016",  # 스위트 니콜
    "100024205": "99100016",  # 스위트 루루카
    "100029205": "99100016",  # 복을 부르는 녹마도사 마리
    "100030505": "99100016",  # 지크하르트&이그니시오
    "100030605": "99100016",  # 사쿠라&아야카
    "401011707": "99100016",  # 백룡의 링 (JP import of LNY Ling)
    # JP-imported GL units -> reunite with their GL counterparts in 99100017 / 99100018
    "100014405": "99100017",  # 레벨타 (Reberta)
    "401012807": "99100017",  # 폭풍 추적자 에스더
    "401013207": "99100017",  # 빌크
    "401013307": "99100017",  # 팔라딘 실비
    "401013407": "99100017",  # 사무라이 치즈루
    "401008507": "99100018",  # 요시키리
    "401008607": "99100018",  # 스타라이트 엘레나
    "401008707": "99100018",  # 이바라
    "401011607": "99100018",  # 루이즈
    "401012607": "99100018",  # 스카이
    "401014307": "99100018",  # 불멸의 빛 엘레나
    "401014607": "99100018",  # 리히트
    "100028105": "99100018",  # 모르가나
    "100028905": "99100018",  # 엘레나
    # Cover-aligned NV+ 3D CG flagships -> match their banner art 100%
    "100046507": "99100001",  # 인과를 초월한 마인 피나 -> 1st 시즌 - 라피스 편
    "100046907": "99100002",  # 파라디아의 영웅 레겐 -> 2nd 시즌 I - 팔라디아 전반
    "401014207": "99100015",  # 다크나이트 딘 -> 2nd 시즌 II - 팔라디아 후반
    "100047007": "99100003",  # 인연을 엮는 빛 피나 -> 3rd 시즌 - 할로우 편
    "100045907": "99100009",  # 궁극의 힘 레인 -> 환수·십이무구
    "100043907": "99100012",  # 팔라딘 오브 그랑셸트 -> 오리지널 I - 왕국의 기사
    # Rebalance remaining JP Original NVs so both 99100012 and 99100013 have strong Base-NVs
    "100040007": "99100013",  # 얼티밋 레지나 -> 오리지널 II - 이계의 강자
    "100040507": "99100013",  # 룬도 마린 타입 -> 오리지널 II - 이계의 강자
}

# --------------------------------------------------------------------------- #
# GL 155-unit classification (non-FFBE by title_id, FFBE by explicit prefix)
# --------------------------------------------------------------------------- #
GL_TITLE_BANNER = {
    # FF Series (6 GL units)
    "10004": "99210004",  # FFIV (4)
    "10012": "99210012",  # FFXII (1)
    "11010": "99211010",  # FFBE WOTV (1)
    # Consolidated Collaborations (31 GL units)
    "20003": "99920003",  # Brave Frontier (1)
    "20010": "99920010",  # NieR:Automata (4)
    "20012": "99920012",  # Seiken Densetsu series (1)
    "20018": "99920048",  # Star Ocean series (1)
    "20032": "99920032",  # Fullmetal Alchemist (1)
    "20021": "99920027",  # King's Knight -> FF 외전 콜라보 컬렉션 (4)
    "90002": "99920027",  # King's Knight (pre-remap title_id)
    "20042": "99920038",  # Parasite Eve -> 스퀘어에닉스 명작 RPG (1)
    "90010": "99920038",  # Parasite Eve (pre-remap title_id)
    "20023": "99920023",  # Lara Croft -> 액션·어드벤처 콜라보 (2)
    "90003": "99920023",  # Lara Croft (pre-remap)
    "90008": "99920023",  # Tomb Raider NV (pre-remap)
    "90004": "99920023",  # Just Cause 3 -> 액션·어드벤처 콜라보 (4)
    "90007": "99920023",  # Just Cause 4 (pre-remap)
    "90005": "99920023",  # Deus Ex -> 액션·어드벤처 콜라보 (4)
    "20009": "99920009",  # Ariana Grande -> 아티스트 스페셜 (3)
    "90001": "99920009",  # Ariana Grande (pre-remap)
    "20031": "99920009",  # Katy Perry -> 아티스트 스페셜 (3)
    "90006": "99920009",  # Katy Perry (pre-remap)
    "90009": "99920009",  # Addison Rae -> 아티스트 스페셜 (2)
}

# Explicit prefix routing for all 118 GL FFBE characters (post-remap prefixes)
GL_FFBE_PREFIX_BANNER = {
    # 99100001: 1st 시즌 - 라피스 편 (4)
    "4010166": "99100001",  # 제국의 방패 빌헬름 (GL)
    "4010206": "99100001",  # 다크나이트 딘 (GL)
    "4010035": "99100001",  # 탐험가 아이린 (GL)
    "4010033": "99100001",  # 파라오 아벨 (GL)
    # 99100015: 2nd 시즌 II - 팔라디아 후반 (2)
    "4010076": "99100015",  # 이성투사 제노 (GL)
    "4010156": "99100015",  # 효우&판테라 울티무스 (GL)
    # 99100008: 마장의 계보 (1)
    "4010157": "99100008",  # 고독한 전사 빙인의 베리어스 (GL)
    # 99100010: 수영복·여름 스페셜 (5)
    "4010053": "99100010",  # 알로하 라스웰 (GL)
    "4010054": "99100010",  # 바닷가의 니콜 (GL)
    "4010055": "99100010",  # 여름날의 루루카 (GL)
    "4010056": "99100010",  # 서퍼 스카하 (GL)
    "4010135": "99100010",  # 해변의 발파공 올리브 (GL)
    # 99100011: 할로윈·겨울 스페셜 (26)
    "3020007": "99100011",  # 백기사 노엘 (GL)
    "3020008": "99100011",  # 산타 로자리아 (GL)
    "4010002": "99100011",  # 악마 레인 (GL)
    "4010003": "99100011",  # 드라큘라 라스웰 (GL)
    "4010004": "99100011",  # 하얀 마녀 피나 (GL)
    "4010005": "99100011",  # 검은 고양이 리드 (GL)
    "4010020": "99100011",  # 사신 사쿠라 (GL)
    "4010021": "99100011",  # 마술사 니콜 (GL)
    "4010022": "99100011",  # 해적 제이크 (GL)
    "4010026": "99100011",  # 크리스틴 (GL)
    "4010027": "99100011",  # 크라일라 (GL)
    "4010028": "99100011",  # 세공사 캐리 (GL)
    "4010057": "99100011",  # 루카스 (GL)
    "4010059": "99100011",  # 릴리스 (GL)
    "4010060": "99100011",  # 루시우스 (GL)
    "4010061": "99100011",  # 펠릭스 (GL)
    "4010062": "99100011",  # 티아나 (GL)
    "4010072": "99100011",  # 카튼 (GL)
    "4010083": "99100011",  # 레빈슨 (GL)
    "4010101": "99100011",  # 이바라 (GL) - Halloween cover slice #1
    "4010102": "99100011",  # 엘드린 (GL) - Winter/Christmas cover slice #4
    "4010122": "99100011",  # 만월의 카튼 (GL)
    "4010125": "99100011",  # 변덕스러운 겨울 티아나 (GL)
    "4010137": "99100011",  # 우아한 유혹자 릴리스 (GL)
    "4010140": "99100011",  # 즐거운 캐럴 아야카 (GL)
    "4010202": "99100011",  # 가드레아 (GL)
    # 99100016: 봄·설날·발렌타인 스페셜 (18)
    "3020009": "99100016",  # 윤 (GL)
    "3020010": "99100016",  # 링 (GL)
    "3020011": "99100016",  # 큐피드 아르테미오스 (GL)
    "3020012": "99100016",  # 큐피드 루나 (GL)
    "4010037": "99100016",  # 옌 (GL)
    "4010038": "99100016",  # 챠우 (GL)
    "4010039": "99100016",  # 앙 (GL)
    "4010066": "99100016",  # 친 (GL)
    "4010067": "99100016",  # 바이 후 & 주 체 (GL)
    "4010088": "99100016",  # 현무와 청룡 (GL)
    "4010089": "99100016",  # 지크하르트&이그니시오 (GL)
    "4010090": "99100016",  # 사쿠라&아야카 (GL)
    "4010112": "99100016",  # 슈이 유 (GL)
    "4010127": "99100016",  # 신수 챠우 (GL)
    "4010141": "99100016",  # 설날 축제 클레오메 (GL)
    "4010155": "99100016",  # 명계의 수호자 챠우 (GL)
    "4010160": "99100016",  # 신궁 앙 (GL)
    "4010203": "99100016",  # 푸 황제 (GL)
    # 99100017: GL 오리지널 I - 프리커서 & 팬페스타 (41)
    "3020013": "99100017",  # 올리브 (GL)
    "3020014": "99100017",  # 프레이비아 (GL)
    "3020015": "99100017",  # 지안 (GL)
    "3020016": "99100017",  # 에이단 (GL)
    "4010006": "99100017",  # 예술가 리드 (GL)
    "4010007": "99100017",  # 검사 라스웰 (GL)
    "4010008": "99100017",  # 치어리더 피나 (GL)
    "4010009": "99100017",  # 작은 아씨 사쿠라 (GL)
    "4010010": "99100017",  # 카우보이 제이크 (GL)
    "4010017": "99100017",  # 리베르타 (GL)
    "4010018": "99100017",  # 자이러스 (GL)
    "4010034": "99100017",  # 여신 솔레이유 (GL)
    "4010044": "99100017",  # 서스 (GL)
    "4010045": "99100017",  # 마이라 (GL)
    "4010046": "99100017",  # 멜파지 (GL)
    "4010047": "99100017",  # 엘레스페리스 (GL)
    "4010048": "99100017",  # 베릴 (GL)
    "4010064": "99100017",  # 오로라 프레이비아 (GL)
    "4010068": "99100017",  # 에스더 (GL)
    "4010069": "99100017",  # 실비 (GL)
    "4010071": "99100017",  # 츠키코 (GL)
    "4010077": "99100017",  # 리베라 (GL)
    "4010079": "99100017",  # 의사 에이단 (GL)
    "4010080": "99100017",  # 첩보 요원 올리브 (GL)
    "4010081": "99100017",  # 전략가 지안 (GL)
    "4010082": "99100017",  # 정보 요원 자이러스 (GL)
    "4010104": "99100017",  # 노피 (GL)
    "4010105": "99100017",  # 이그니 (GL)
    "4010106": "99100017",  # 크레스닉 (GL)
    "4010107": "99100017",  # 불웍&마스코트 밴드 (GL)
    "4010108": "99100017",  # 칵티리아 (GL)
    "4010109": "99100017",  # 킹 베헤미 (GL)
    "4010129": "99100017",  # 리베르타&이그니토 (GL)
    "4010130": "99100017",  # 서리검 프레이비아 (GL)
    "4010136": "99100017",  # 무녀 츠키코 (GL)
    "4010150": "99100017",  # 한밤의 날개 멜파지 (GL)
    "4010152": "99100017",  # 블러드 댄서 엘레스페리스 (GL)
    "4010158": "99100017",  # 지난 겨울의 유령 베릴 (GL)
    "4010161": "99100017",  # 혈마도사 자이러스 (GL)
    "4010163": "99100017",  # 괴도 지안 (GL)
    "4010167": "99100017",  # 블레이드 브레이커 에스더 (GL)
    # 99100018: GL 오리지널 II - 이계의 결전 (21)
    "4010070": "99100018",  # 모르가나 (GL)
    "4010084": "99100018",  # 엘레나 (GL)
    "4010098": "99100018",  # 이타치 (GL)
    "4010099": "99100018",  # 성광의 엘레나 (GL)
    "4010100": "99100018",  # 요시키리 (GL)
    "4010113": "99100018",  # 멜리아 (GL)
    "4010119": "99100018",  # 스카이 (GL)
    "4010121": "99100018",  # 올리베라 (GL)
    "4010123": "99100018",  # 마에브 (GL)
    "4010131": "99100018",  # 해류를 일으키는 자 카이토 (GL)
    "4010148": "99100018",  # 불멸의 빛 엘레나 (GL)
    "4010149": "99100018",  # 리히트 (GL)
    "4010151": "99100018",  # 비술 학자 키르 (GL)
    "4010159": "99100018",  # 운명의 사슬 미레이 (GL)
    "4010162": "99100018",  # 날개 달린 장교 셀레스트 (GL)
    "4010164": "99100018",  # 펀더멘털 포스 (GL)
    "4010165": "99100018",  # 에이스네 (GL)
    "4010201": "99100018",  # 카이토 (GL)
    "4010204": "99100018",  # 천재 기공사 애비게일 (GL)
    "4010205": "99100018",  # 면역의 저주 멜리사 (GL)
    "4010207": "99100018",  # 유적 탐험가 노라 (GL)
}

# --------------------------------------------------------------------------- #
# Collision-free stand-in art keys (verified 0 clashes vs jp_banner_art &
# unit CPKs, AND exact byte-size + IHDR match in inputs/discord/.../gacha so
# make_jp_art_dims.py records all 9 stand-ins in jp_art_dims.json)
# --------------------------------------------------------------------------- #
NEW_BANNER_STANDINS = {
    "99100015": (
        "gacha_20250901_SP_pickup_11ren_top.png",
        "gacha_20250901_SP_pickup.png",
    ),
    "99100016": (
        "gacha_20250901_allNV_11ren_top.png",
        "gacha_20250901_SP_pickup_11ren_01.png",
    ),
    "99100017": (
        "gacha_20250916_allNV_BS_NVplus_11ren_top.png",
        "gacha_20250901_free.png",
    ),
    "99100018": (
        "gacha_20250916_coin_top.png",
        "gacha_20250916_reprintevent_NVticket.png",
    ),
}
# Replace 99210009_detail stand-in (90457B clashed with a PNG in unit32.cpk)
STANDIN_DETAIL_OVERRIDE = {
    "99210009": "gacha_20250916_reprintevent_ticket.png",
}

_DISCORD_GACHA_SUB = (
    "discord/_r_FFBraveExvius - FFBE-Japan - data_assets_dump [705109657517031591].json_Files/gacha"
)
_DISCORD_HASH_RE = re.compile(r"-[0-9a-fA-F]{16}(?=\.png$)")
_EMPTY_EXIF = b"MM\x00*\x00\x00\x00\x08\x00\x00\x00\x00\x00\x00"

# --------------------------------------------------------------------------- #
# Rate computation constants (mirrored from make_jp_gacha_rates.py)
# --------------------------------------------------------------------------- #
COMMON_RARITIES = (3, 4)
ORIG_LOW_BANNER_IDS = ("99100012", "99100013")
PURE_SELF_FFBE_IDS = frozenset({"99100001", "99100002", "99100015", "99100012", "99100013"})
PARENT_LOW_BANNER_MAP = {
    "99211012": "99210007",  # CCFF7 <- FFVII
    "99211004": "99210010",  # FFX-2 <- FFX
}
SELF_TIERS = {"low": 0.55, "mid": 0.30, "high": 0.15}
FRIEND_RARITY_WEIGHTS = {1: 0.50, 2: 0.50}
FILLER_BANNER_TIERS = {
    ("high", "low", "mid"): {"low": 0.25, "mid": 0.30, "high": 0.15},
    ("high", "mid"): {"mid": 0.30, "high": 0.15},
    ("low", "mid"): {"low": 0.30, "mid": 0.35},
    ("high", "low"): {"low": 0.25, "high": 0.25},
    ("high",): {"high": 0.30},
    ("mid",): {"mid": 0.35},
    ("low",): {"low": 0.40},
}

# --------------------------------------------------------------------------- #
# WYSIWYG cover-aligned preview_units pins for all 59 non-native banners
# (slot #0 = banner cover protagonist, left-to-right on split banners; max 12)
# --------------------------------------------------------------------------- #
PREVIEW_PINS = {
    # Tab 1: FFBE (17 non-native banners)
    "99100001": ["100046507", "401016607", "401020607", "100015805", "100000315", "100005905", "401003505"],
    "99100002": ["100046907", "100031607", "100031907", "100034307", "100010005", "100011705", "100011805"],
    "99100015": ["401014507", "401014207", "401015607", "100034407", "401007605", "100023205", "100023005", "100020005"],
    "99100003": ["100047007", "100025705", "100031507"],
    "99100004": ["100035907", "100045007", "100045107"],
    "99100005": ["100046607", "100047707", "100047507"],
    "99100006": ["100037807", "100038607", "100037907"],
    "99100007": ["100045207", "100046107", "100046007"],
    "99100008": ["100041207", "401015707", "100040607", "100041007", "100040707", "100040807"],
    "99100009": ["100045907", "100043007", "100043107", "100043207", "100043307", "100041507", "100042107"],
    "99100010": ["100035507", "401013507", "100040407", "100031707", "100037107", "100037207", "401005305", "401005405"],
    "99100011": [
        "401010107", "401013707", "401014007", "401010207",
        "401012207", "100039107", "401012507", "100039207",
        "401002005", "100033605", "401000205", "401000305",
    ],
    "99100016": [
        "100039407", "100039307", "401015507", "401011707",
        "401016007", "401014107", "100042307", "401011207",
        "100039507", "401012707", "100039607",
    ],
    "99100012": ["100043907", "100038507", "100038407", "100037707"],
    "99100013": ["401014407", "100040007", "100040507"],  # 복수의 칼날 이바라 (401014407)
    "99100017": [
        "401012807", "401016707", "401016107", "401013307",
        "401013007", "401012907", "401013607", "401016307",
        "401015807", "401015007", "401015207", "401013207",
    ],
    "99100018": [
        "401014307", "401014807", "401016407", "401016507",
        "401016207", "401014907", "401009907", "401010007",
        "401013107",
    ],
    # Tab 2: FF Series (21 non-native banners)
    "99210001": ["201000607", "201000807", "201000707"],  # 시작의 전사, 셰라, 마릴리스
    "99210002": ["202002607", "202002707", "202002807"],  # 프리오닐, 가이, 황제
    "99210003": ["203004407", "203004207", "203004607"],  # 적마도사 잉그스, 어니언 나이트 NV, 양파 검사
    "99210004": ["204003107", "204003507", "204003607", "204003707", "204003807"],  # 닌자 엣지, 세실, 카인, 골베자, 제로무스
    "99210005": ["205001607", "205001005", "205002307", "205002407"],  # 소환사 레나, 가라프, 버츠, 네오 엑스데스
    "99210006": ["206003607", "206003707", "206003807"],  # 티나, 세리스, 케프카
    "99210007": ["207003407", "207003907", "207003807", "207004107", "207003607"],  # 여정의 시작 클라우드, 클라우드&잭스, 세피로스, 에어리스, 티파
    "99211012": ["207002807", "207002607", "207003307", "207002707"],  # 제네시스, 잭스, 시스네, 안질
    "99210008": ["208002207", "208003007", "208002907", "208003107", "208003207"],  # 라그나, 카리스마 라그나, 스퀄, 리노아, 얼티미시아
    "99210009": ["209003207", "209003807", "209003907", "209004007", "209004107"],  # 쿠쟈, 지탄, 비비, 가넷, 영원의 어둠
    "99210010": ["210003207", "210002907", "210003507", "210003407"],  # 티다, 유우나, 아론, 브라스카의 궁극소환
    "99211004": ["249000407", "249000507", "249000607"],  # 가희 유우나, 버서커 류크, 다크 나이트 파인
    "99210011": ["211001607", "211001707", "211001507"],  # 샨토토, 라이온, 아프마우
    "99210012": ["212002707", "212003007", "212003107", "212002907"],  # 반, 바슈, 불멸하는 자, 아셰
    "99210013": ["213002007", "213002107", "213002207", "213001607"],  # 라이트닝, 스노우, 팡, 오펀
    "99210014": ["214000605", "214000707", "214000105"],  # 마녀 야슈톨라, 알피노, 야슈톨라
    "99210015": ["215003707", "215003907", "215003807"],  # 녹티스, 루나프레나, 아덴
    "99210016": ["216000107", "216000207", "216000307", "216000407"],  # 클라이브, 질, 시돌푸스, 베네딕타
    "99211002": ["253001807", "253001907", "253002007"],  # 람자, 올란두, 아그리아스
    "99211003": ["254002507", "254002307", "254002707"],  # 0반 트레이, 0반 에이스, 카토르
    "99211010": ["339001307", "339001207", "339001107", "339000907", "339001007", "401011407"],  # 몬트, 헬레나, 루시오, 슈텔, 알라야, 비네라 GL
    # Tab 3: Collaborations (21 consolidated banners)
    "99920027": ["257000205", "251000105", "255000304", "307000105", "401002905", "257000305"],  # 유우나 WOFF, 데시, 펜서 ★4, 레이잭, 레이잭 GL, 스퀄 WOFF
    "99920029": ["337000105", "337000205", "337000305", "337000405"],  # 일레븐, 베로니카, 세냐, 카뮈
    "99920006": ["306001407", "306001507", "306001005", "306000905", "306000105"],  # 강권의 공주와 사자왕, 조마, 킹 레오, 에스타크, 용왕
    "99920037": ["344001107", "344000107", "344001307", "344000307", "344000807", "344000507", "344000707"],  # 쌍룡문 다이, 용사 다이, 레오나, 마암, 아방, 바란, 해들러
    "99920039": ["346000507", "346000907", "346000807"],  # 용사 아란, 용사 아루스, 이마신
    "99920012": ["304000607", "304000707", "352000107", "352000207", "401012407", "342000307", "312001007"],  # 란디, 프림, 발, 카리나, ...
    "99920008": ["348000107", "349000107", "309000507", "350000107", "351000107"],  # 알베르트, 로크부케, 엘렌, 아셀스, 귀스타브 13세
    "99920033": ["340000107", "340000207", "340000307"],  # 소라, 리쿠, 카이리
    "99920013": ["313000205", "313000105", "313000404", "313000305"],  # 아니에스, 티즈, 이데아 ★4, 브라보 바니
    "99920010": ["401013807", "401013907", "310000105", "310000505", "401001205"],  # 2B NV GL, A2 NV GL, 2B, A2, A2 GL
    "99920030": ["336000117", "336000217"],  # 앨리스, 스노우화이트
    "99920024": ["331001007", "331001907", "331002007", "331001807", "331001307"],  # 이드, 페이, 시탄, 바르트, 엘리
    "99920022": ["330000105", "330000205", "330000305", "330000805", "330000605"],  # 레나스, 프레이, 아류제, 메르티나, 레저드
    "99920048": ["317000207", "317000307", "317000407"],  # 클로드, 레나, 프리시스
    "99920038": ["345000107", "401015307", "334000205", "334000105", "343000107", "347000107", "345000207", "345000307"],  # 세르주, 아야 브레아 GL, 올베릭, 프림로제, 신님, 아야 브레아, 키드, 야마네코
    "99920032": ["338001007", "338000607", "338001107", "338001207"],  # 에드워드, 엘릭 형제, 올리비에, 스카
    "99920051": ["354000107", "354000207", "353000107", "353000207"],  # 니케, 쿠쿠리, 파푸와군, 신타로
    "99920007": ["100000115", "100000414", "100000324", "100000513", "100000215"],  # 헌터 레인, 니콜 ★4, 피나 ★4, 리드 ★3, 라스웰
    "99920003": ["302000405", "302000605", "302000505"],  # 발가스, 엘자 GL, 막스웰
    "99920023": ["401012007", "401004905", "401004005", "332000105", "401003605", "401005005"],  # 라라 NV GL, 아담 젠슨 GL, 리코 GL, ...
    "99920009": ["401000104", "401006305", "401014707", "401002405", "401015407", "401007405", "401007305", "401007505"],  # 데인저러스 아리아나 ★4, 팝스타 케이티, 애디슨 레이 GL, 챠밍 키티 아리아나 GL, 쿨 무브 애디슨 GL, ...
}

MAX_PREVIEW_UNITS = 12


def _find_main_repo() -> Path:
    """Locate the main checkout root (resolves git worktree back to main repo)."""
    root = Path(__file__).resolve().parents[1]
    dotgit = root / ".git"
    if dotgit.is_file():
        try:
            txt = dotgit.read_text(encoding="utf-8").strip()
            if txt.startswith("gitdir:"):
                gdir = Path(txt.split(":", 1)[1].strip())
                if not gdir.is_absolute():
                    gdir = (root / gdir).resolve()
                if gdir.parent.name == "worktrees" and gdir.parent.parent.name == ".git":
                    return gdir.parents[2]
        except OSError:
            pass
    return root


def _find_inputs_dir() -> Path | None:
    """Locate inputs/ in repo root or main checkout when running from a git worktree."""
    root = Path(__file__).resolve().parents[1]
    cand = root / "inputs"
    if cand.is_dir():
        return cand
    alt = _find_main_repo() / "inputs"
    return alt if alt.is_dir() else None


def _discord_gacha_verified_dims(jp_gacha_art: dict) -> dict[str, tuple[int, int, int]]:
    """Map jp_gacha_art key -> (priority, w, h) for keys with exact or 26B-eXIf Discord PNGs."""
    inputs = _find_inputs_dir()
    if not inputs:
        return {}
    gdir = inputs / _DISCORD_GACHA_SUB
    if not gdir.is_dir():
        return {}
    by_norm: dict[str, list[tuple[int, Path]]] = collections.defaultdict(list)
    for p in gdir.glob("*.png"):
        try:
            fsz = p.stat().st_size
        except OSError:
            continue
        by_norm[_DISCORD_HASH_RE.sub("", p.name)].append((fsz, p))

    def _png_wh(path: Path) -> tuple[int, int] | None:
        try:
            head = path.read_bytes()[:24]
        except OSError:
            return None
        if len(head) < 24 or head[:8] != b"\x89PNG\r\n\x1a\n":
            return None
        w, h = struct.unpack(">II", head[16:24])
        return (w, h) if w > 0 and h > 0 else None

    def _empty_exif_len(path: Path) -> int:
        try:
            data = path.read_bytes()
        except OSError:
            return 0
        pos, total = 8, 0
        while pos + 8 <= len(data):
            ln, ctype = struct.unpack(">I4s", data[pos : pos + 8])
            if ctype == b"eXIf" and data[pos + 8 : pos + 8 + ln] == _EMPTY_EXIF:
                total += 12 + ln
            pos += 12 + ln
        return total

    verified: dict[str, tuple[int, int, int]] = {}
    for key, info in jp_gacha_art.items():
        sz = int(info.get("size") or 0)
        cands = by_norm.get(key)
        if not sz or not cands:
            continue
        for fsz, p in cands:
            if fsz == sz:
                wh = _png_wh(p)
                if wh:
                    verified[key] = (0, wh[0], wh[1])
                    break
        if key in verified:
            continue
        for fsz, p in cands:
            if fsz > sz and fsz - _empty_exif_len(p) == sz:
                wh = _png_wh(p)
                if wh:
                    verified[key] = (1, wh[0], wh[1])
                    break
    return verified


def tier(r: int) -> str:
    return "low" if r <= 4 else "mid" if r <= 6 else "high"


def classify_gl_banner(prefix: str, title: str, name: str = "") -> str:
    """Classify one ported GL character (post-remap 7-digit prefix) to its v0.2.0 banner."""
    if title in GL_TITLE_BANNER:
        return GL_TITLE_BANNER[title]
    if prefix in GL_FFBE_PREFIX_BANNER:
        return GL_FFBE_PREFIX_BANNER[prefix]
    raise KeyError(f"Unclassified GL unit: prefix={prefix!r} title={title!r} name={name!r}")


def _make_template_banner(template: dict, bid: str, name: str, tab_group: str) -> dict:
    b = copy.deepcopy(template)
    b["id"] = bid
    b["detail_id"] = bid
    b["name"] = name
    b["season"] = tab_group
    b["tab_group"] = tab_group
    b["banner_pool"] = []
    b["pool"] = []
    b["preview_units"] = []
    return b


def _compute_weighted_pool(
    banner: dict,
    orig_low: dict[str, int],
    parent_low_pools: dict[str, dict[str, int]],
) -> tuple[list[dict], str, dict[str, float]]:
    """Compute final draw pool using make_jp_gacha_rates.py bucket rules."""
    by_tier: dict[str, list[dict]] = collections.defaultdict(list)
    for p in banner["banner_pool"]:
        by_tier[tier(int(p["rarity"]))].append(p)

    bid = str(banner["id"])
    tg = banner.get("tab_group") or banner.get("season")
    is_friend = bid == BANNER_FP or str(banner.get("type")) == "friend"
    is_pure_self = (
        (tg == "ffbe" and bid in PURE_SELF_FFBE_IDS)
        or (tg == "ff_series" and "low" in by_tier)
    )

    rates: dict[str, float] = collections.defaultdict(float)
    rarity: dict[str, int] = {}

    if is_friend:
        by_rar: dict[int, list[dict]] = collections.defaultdict(list)
        for p in banner["banner_pool"]:
            by_rar[int(p["rarity"])].append(p)
        total_w = sum(FRIEND_RARITY_WEIGHTS[r] for r in by_rar)
        assert total_w > 0, (bid, "empty friend rarities")
        for r, items in by_rar.items():
            share = FRIEND_RARITY_WEIGHTS[r] / total_w
            for p in items:
                uid = str(p["unit_id"])
                rates[uid] += share / len(items)
                rarity[uid] = int(p["rarity"])
        mode = "friend"
    elif is_pure_self:
        total_w = sum(SELF_TIERS[t] for t in by_tier)
        assert total_w > 0, (bid, "empty pure self tiers")
        for t, items in by_tier.items():
            share = SELF_TIERS[t] / total_w
            for p in items:
                uid = str(p["unit_id"])
                rates[uid] += share / len(items)
                rarity[uid] = int(p["rarity"])
        mode = "self"
    else:
        tkey = tuple(sorted(by_tier))
        assert tkey in FILLER_BANNER_TIERS, (bid, banner.get("name"), f"unexpected tier set {tkey}")
        tier_w = FILLER_BANNER_TIERS[tkey]
        for t, items in by_tier.items():
            share = tier_w[t] / len(items)
            for p in items:
                uid = str(p["unit_id"])
                rates[uid] += share
                rarity[uid] = int(p["rarity"])
        filler = parent_low_pools.get(bid, orig_low)
        filler_share = 1.0 - sum(tier_w.values())
        assert filler_share > 0 and filler, (bid, filler_share, len(filler))
        for uid, r in filler.items():
            rates[uid] += filler_share / len(filler)
            rarity[uid] = r
        mode = "parent" if bid in parent_low_pools else "orig_low"

    pool = sorted(
        ({"unit_id": u, "rarity": rarity[u], "rate": rates[u]} for u in rates),
        key=lambda e: (-e["rarity"], e["unit_id"]),
    )
    total_rate = sum(e["rate"] for e in pool)
    assert abs(total_rate - 1.0) < 1e-9, (bid, total_rate)

    buckets = {"low": 0.0, "mid": 0.0, "high": 0.0}
    for e in pool:
        buckets[tier(int(e["rarity"]))] += e["rate"]
    buckets = {k: round(v, 6) for k, v in buckets.items()}
    return pool, mode, buckets


def _normalize_banner_pool_rates(bp: list[dict]) -> list[dict]:
    """Return sorted banner_pool entries with clean normalized internal rates."""
    if not bp:
        return []
    by_tier: dict[str, list[dict]] = collections.defaultdict(list)
    for p in bp:
        by_tier[tier(int(p["rarity"]))].append(p)
    w_map = {"low": 0.40, "mid": 0.30, "high": 0.30}
    total_w = sum(w_map[t] for t in by_tier)
    out = []
    for t, items in by_tier.items():
        per = (w_map[t] / total_w) / len(items)
        for p in items:
            out.append({"unit_id": str(p["unit_id"]), "rarity": int(p["rarity"]), "rate": per})
    out.sort(key=lambda e: (-e["rarity"], e["unit_id"]))
    return out


def _interleave_by_origin(uids: list[str], gl_uids: set[str]) -> list[str]:
    """Interleave JP and GL units when both exist so neither monopolizes preview slots."""
    jp = [u for u in uids if u not in gl_uids]
    gl = [u for u in uids if u in gl_uids]
    if not jp or not gl:
        return uids
    out: list[str] = []
    # Put GL first if GL is the newest headline, else interleave alternating
    i = j = 0
    while i < len(jp) or j < len(gl):
        if i < len(jp):
            out.append(jp[i])
            i += 1
        if j < len(gl):
            out.append(gl[j])
            j += 1
    return out


def _compute_preview_units(
    bid: str,
    bp: list[dict],
    nvplus_fams: set[str],
    nva_uids: set[str],
    gl_uids: set[str],
    mst_by_uid: dict[str, dict],
) -> list[str]:
    """Select up to 12 preview units: Pin -> NV+ Base-NV -> Pure Base-NV -> NVA -> ★5."""
    if bid in (BANNER_FP, BANNER_ALL):
        return []
    bp_by_id = {str(p["unit_id"]): int(p["rarity"]) for p in bp}
    if not bp_by_id:
        return []

    chosen: list[str] = []
    seen: set[str] = set()
    seen_fams: set[str] = set()

    def add_list(cands: list[str]) -> None:
        for u in cands:
            if len(chosen) >= MAX_PREVIEW_UNITS:
                return
            fam = str(mst_by_uid.get(u, {}).get("woghJa61") or u)
            if u in bp_by_id and u not in seen and fam not in seen_fams:
                seen.add(u)
                seen_fams.add(fam)
                chosen.append(u)

    # 1. Explicit Cover/Headline Pins
    add_list(PREVIEW_PINS.get(bid, []))

    # Partition remaining units by priority tier (newest unit_id first within each)
    nvplus_base = sorted(
        (u for u, r in bp_by_id.items() if r == 7 and u not in nva_uids and u in nvplus_fams and u not in seen),
        key=lambda u: int(u),
        reverse=True,
    )
    pure_base_nv = sorted(
        (u for u, r in bp_by_id.items() if r == 7 and u not in nva_uids and u not in nvplus_fams and u not in seen),
        key=lambda u: int(u),
        reverse=True,
    )
    nvas = sorted(
        (u for u, r in bp_by_id.items() if r == 7 and u in nva_uids and u not in seen),
        key=lambda u: int(u),
        reverse=True,
    )
    five_stars = sorted(
        (u for u, r in bp_by_id.items() if r in (5, 6) and u not in seen),
        key=lambda u: int(u),
        reverse=True,
    )

    add_list(_interleave_by_origin(nvplus_base, gl_uids))
    add_list(_interleave_by_origin(pure_base_nv, gl_uids))
    add_list(_interleave_by_origin(nvas, gl_uids))
    add_list(_interleave_by_origin(five_stars, gl_uids))

    # Defensive fallback (never hit on valid rare banners since max_rarity >= 5)
    if not chosen:
        fallback = sorted(bp_by_id, key=lambda u: (-bp_by_id[u], -int(u)))
        add_list(fallback)
    return chosen


def restructure_gacha_and_art(
    base_gacha: dict,
    base_banner_art: dict,
    jp_gacha_art: dict,
    merged_units: list[dict],
    ported_unit_rows: list[dict],
    gl_banner_units: dict[str, set[str]],
    unit_names_ko: dict[str, str],
) -> tuple[dict, dict, dict]:
    """Build restructured 61-banner gacha_authored, updated jp_banner_art, and art manifest."""
    mst_by_uid = {str(r.get("3HriTp6B")): r for r in merged_units}
    fam_min_rar: dict[str, int] = {}
    nvplus_fams: set[str] = set()
    for uid, r in mst_by_uid.items():
        fam = str(r.get("woghJa61") or uid)
        rar = int(r.get("9fW0TePj") or 0)
        if rar > 0:
            fam_min_rar[fam] = min(fam_min_rar.get(fam, 99), rar)
        if str(r.get("5Mgpv8hJ") or "0") == "2":
            nvplus_fams.add(fam)

    def is_nva(uid: str) -> bool:
        r = mst_by_uid.get(uid)
        if not r:
            return False
        if int(r.get("9fW0TePj") or 0) != 7:
            return False
        fam = str(r.get("woghJa61") or uid)
        return fam != uid or fam_min_rar.get(fam, 7) < 7

    gl_uids = {str(r.get("3HriTp6B")) for r in ported_unit_rows}
    base_banners = base_gacha["banners"]
    assert len(base_banners) == 79, f"expected 79 base banners, got {len(base_banners)}"
    base_by_id = {str(b["id"]): b for b in base_banners}

    # ----------------------------------------------------------------------- #
    # Step 1: Collect JP pools into the 61 target banners
    # ----------------------------------------------------------------------- #
    new_banners_by_id: dict[str, dict] = {}
    template_ffbe = base_by_id["99100011"]

    # 1a. Initialize all 18 FFBE banners
    for bid, name in FFBE_BANNER_SPECS:
        if bid in base_by_id:
            b = copy.deepcopy(base_by_id[bid])
            b["name"] = name
            b["banner_pool"] = []
            b["pool"] = []
            b["preview_units"] = []
        else:
            b = _make_template_banner(template_ffbe, bid, name, "ffbe")
        new_banners_by_id[bid] = b

    # 1b. Route JP FFBE units (split 99100002 S2 cleanly into Part I & Part II; apply JP_UNIT_MOVES)
    s2_orig = base_by_id["99100002"]["banner_pool"]
    s2_non_nva = [p for p in s2_orig if not is_nva(str(p["unit_id"]))]
    s2_nva_removed = len(s2_orig) - len(s2_non_nva)
    s2_by_rar: dict[int, list[dict]] = collections.defaultdict(list)
    for p in s2_non_nva:
        s2_by_rar[int(p["rarity"])].append(p)
    for rar, items in s2_by_rar.items():
        items.sort(key=lambda p: str(p["unit_id"]))
        # Split each rarity cleanly in half (Part I gets ceiling so Part I/II are 58/57 incl. 2 GL units in Part II)
        split_idx = (len(items) + 1) // 2
        for p in items[:split_idx]:
            new_banners_by_id["99100002"]["banner_pool"].append(
                {"unit_id": str(p["unit_id"]), "rarity": int(p["rarity"])}
            )
        for p in items[split_idx:]:
            new_banners_by_id["99100015"]["banner_pool"].append(
                {"unit_id": str(p["unit_id"]), "rarity": int(p["rarity"])}
            )

    # All other base FFBE banners (except 99100002 already split)
    for orig_bid in (
        "99100001", "99100003", "99100004", "99100005", "99100006", "99100007",
        "99100008", "99100009", "99100010", "99100011", "99100012", "99100013", "99100014",
    ):
        for p in base_by_id[orig_bid]["banner_pool"]:
            uid = str(p["unit_id"])
            target_bid = JP_UNIT_MOVES.get(uid, orig_bid)
            new_banners_by_id[target_bid]["banner_pool"].append(
                {"unit_id": uid, "rarity": int(p["rarity"])}
            )

    # 1c. Copy all 22 FF Series banners in exact order
    ff_series_ids: list[str] = []
    for b in base_banners:
        if b.get("tab_group") == "ff_series":
            bid = str(b["id"])
            ff_series_ids.append(bid)
            nb = copy.deepcopy(b)
            nb["banner_pool"] = [
                {"unit_id": str(p["unit_id"]), "rarity": int(p["rarity"])}
                for p in (b.get("banner_pool") or b.get("pool") or [])
            ]
            nb["pool"] = []
            nb["preview_units"] = []
            new_banners_by_id[bid] = nb

    # 1d. Consolidate 43 Collaborations -> 21 Collaborations
    all_src_collabs = {str(b["id"]) for b in base_banners if b.get("tab_group") == "collaborations"}
    covered_collabs: set[str] = set()
    collab_ids: list[str] = []
    for target_bid, name, src_ids in COLLAB_CONSOLIDATION:
        assert target_bid in base_by_id, f"missing base collab banner {target_bid}"
        collab_ids.append(target_bid)
        nb = copy.deepcopy(base_by_id[target_bid])
        nb["name"] = name
        nb["banner_pool"] = []
        nb["pool"] = []
        nb["preview_units"] = []
        seen_c: set[str] = set()
        for sid in src_ids:
            assert sid in base_by_id, f"missing source collab banner {sid}"
            covered_collabs.add(sid)
            for p in base_by_id[sid]["banner_pool"]:
                uid = str(p["unit_id"])
                if uid not in seen_c:
                    seen_c.add(uid)
                    nb["banner_pool"].append({"unit_id": uid, "rarity": int(p["rarity"])})
        new_banners_by_id[target_bid] = nb
    assert covered_collabs == all_src_collabs, (
        f"collab partition mismatch: missing={all_src_collabs - covered_collabs}, "
        f"extra={covered_collabs - all_src_collabs}"
    )

    # ----------------------------------------------------------------------- #
    # Step 2: Inject all 155 GL base representative units into target banners
    # ----------------------------------------------------------------------- #
    for bid, uids in gl_banner_units.items():
        if bid == BANNER_ALL:
            continue  # 99200000 is rebuilt cleanly from all rare category banners below
        assert bid in new_banners_by_id, f"GL target banner not found: {bid}"
        bp = new_banners_by_id[bid]["banner_pool"]
        have = {str(p["unit_id"]) for p in bp}
        for uid in sorted(uids):
            if uid not in have:
                rar = int(mst_by_uid[uid]["9fW0TePj"])
                bp.append({"unit_id": uid, "rarity": rar})
                have.add(uid)

    # ----------------------------------------------------------------------- #
    # Step 3: NVA Duplicate Removal (with 0-Base-NV safety guard)
    # ----------------------------------------------------------------------- #
    ordered_ids = [bid for bid, _ in FFBE_BANNER_SPECS] + ff_series_ids + collab_ids
    assert len(ordered_ids) == 61, f"expected 61 banners, got {len(ordered_ids)}"

    nva_removed_total = s2_nva_removed
    nva_kept_banners: dict[str, list[str]] = {}
    all_nva_uids = {uid for uid in mst_by_uid if is_nva(uid)}

    # Category banners first (exclude 99200000 and 99100014)
    category_rare_uids: set[str] = set()
    category_rare_fams: dict[str, str] = {}
    for bid in ordered_ids:
        if bid in (BANNER_ALL, BANNER_FP):
            continue
        b = new_banners_by_id[bid]
        bp = b["banner_pool"]
        base_nvs = [p for p in bp if int(p["rarity"]) == 7 and not is_nva(str(p["unit_id"]))]
        nvas = [p for p in bp if is_nva(str(p["unit_id"]))]
        if len(base_nvs) == 0 and len(nvas) > 0:
            # Safety guard: preserve NVA units so this banner retains NV drops (e.g. SINoALICE)
            nva_kept_banners[bid] = [str(p["unit_id"]) for p in nvas]
            cleaned = bp
        else:
            cleaned = [p for p in bp if not is_nva(str(p["unit_id"]))]
            nva_removed_total += len(bp) - len(cleaned)
        b["banner_pool"] = _normalize_banner_pool_rates(cleaned)

        # Verify zero duplicate non-NVA base units across category banners
        for p in b["banner_pool"]:
            uid = str(p["unit_id"])
            if is_nva(uid):
                continue
            fam = str(mst_by_uid[uid].get("woghJa61") or uid)
            assert uid not in category_rare_uids, f"Duplicate rare unit {uid} in {bid}"
            assert fam not in category_rare_fams, (
                f"Duplicate family {fam} in {category_rare_fams[fam]} and {bid}"
            )
            category_rare_uids.add(uid)
            category_rare_fams[fam] = bid

    # Rebuild 99200000 (All Rare) cleanly from all non-NVA category rare units (exact 1,211)
    all_bp = [
        {"unit_id": uid, "rarity": int(mst_by_uid[uid]["9fW0TePj"])}
        for uid in sorted(category_rare_uids)
    ]
    new_banners_by_id[BANNER_ALL]["banner_pool"] = _normalize_banner_pool_rates(all_bp)
    # Normalize 99100014 FP banner_pool
    new_banners_by_id[BANNER_FP]["banner_pool"] = _normalize_banner_pool_rates(
        new_banners_by_id[BANNER_FP]["banner_pool"]
    )

    # ----------------------------------------------------------------------- #
    # Step 4: Recompute strict bucket rates & preview_units on all 61 banners
    # ----------------------------------------------------------------------- #
    orig_low: dict[str, int] = {}
    for oid in ORIG_LOW_BANNER_IDS:
        for p in new_banners_by_id[oid]["banner_pool"]:
            r = int(p["rarity"])
            if r in COMMON_RARITIES:
                orig_low[str(p["unit_id"])] = r
    assert len(orig_low) > 0, "empty orig_low pool"

    parent_low_pools: dict[str, dict[str, int]] = {}
    for child_id, parent_id in PARENT_LOW_BANNER_MAP.items():
        parent_low_pools[child_id] = {
            str(p["unit_id"]): int(p["rarity"])
            for p in new_banners_by_id[parent_id]["banner_pool"]
            if tier(int(p["rarity"])) == "low"
        }
        assert parent_low_pools[child_id], f"empty parent low pool on {parent_id}"

    # ----------------------------------------------------------------------- #
    # Step 5: Update stand-in art keys & jp_banner_art.json
    # ----------------------------------------------------------------------- #
    old_ba_art = base_banner_art.get("art") or {}
    preserved_non_season = {
        k: copy.deepcopy(v)
        for k, v in old_ba_art.items()
        if not (isinstance(v, dict) and str(v.get("path", "")).startswith(f"{DEVICE_SEASON_ART_REL}/"))
    }
    old_season_by_bid: dict[str, dict[str, tuple[str, dict]]] = collections.defaultdict(dict)
    for k, v in old_ba_art.items():
        if not isinstance(v, dict):
            continue
        m = re.search(r"season_art/(\d+)_(list|detail)\.png$", str(v.get("path", "")))
        if m:
            old_season_by_bid[m.group(1)][m.group(2)] = (k, copy.deepcopy(v))

    new_ba_art = dict(preserved_non_season)
    used_art_keys = set(new_ba_art) | {fn for pair in NATIVE_CPK_BANNERS.values() for fn in pair}
    used_art_sizes = {
        int(v["size"]) for v in new_ba_art.values() if isinstance(v, dict) and v.get("size")
    }
    # Reserve keys/sizes of surviving non-overridden banners so dynamic stand-in picks never collide
    reserved_keys = set(used_art_keys)
    reserved_sizes = set(used_art_sizes)
    for bid in ordered_ids:
        if bid in NATIVE_CPK_BANNERS or bid in NEW_BANNER_STANDINS:
            continue
        for kind in ("list", "detail"):
            if kind == "detail" and bid in STANDIN_DETAIL_OVERRIDE:
                continue
            pk, _ = old_season_by_bid[bid][kind]
            reserved_keys.add(pk)
            if pk in jp_gacha_art:
                reserved_sizes.add(int(jp_gacha_art[pk]["size"]))

    discord_verified = _discord_gacha_verified_dims(jp_gacha_art)
    gacha_sz_counts = collections.Counter(int(v["size"]) for v in jp_gacha_art.values())

    def pick_verified_standin(preferred: str, kind: str) -> str:
        """Prefer `preferred` if unique-size & Discord-verified; else pick best Discord-verified key."""
        def _dims_ok(w: int, h: int) -> bool:
            return (w, h) == (640, 320) if kind == "list" else (w == 626 and h in (184, 186))

        def _is_usable(k: str, require_discord: bool) -> bool:
            if k not in jp_gacha_art or k in reserved_keys:
                return False
            sz = int(jp_gacha_art[k]["size"])
            if sz in reserved_sizes:
                return False
            if require_discord:
                if gacha_sz_counts[sz] != 1 or k not in discord_verified:
                    return False
                _, w, h = discord_verified[k]
                return _dims_ok(w, h)
            return True

        if not discord_verified or _is_usable(preferred, require_discord=True):
            chosen = preferred
        else:
            cands = [
                (discord_verified[k][0], k)
                for k in sorted(discord_verified)
                if _is_usable(k, require_discord=True)
            ]
            cands.sort()
            chosen = cands[0][1] if cands else preferred
        reserved_keys.add(chosen)
        reserved_sizes.add(int(jp_gacha_art[chosen]["size"]))
        return chosen

    def register_standin(bid: str, kind: str, key: str, old_entry: dict | None = None) -> tuple[str, str]:
        assert key in jp_gacha_art, f"stand-in key {key} missing from jp_gacha_art.json"
        sz = int(jp_gacha_art[key]["size"])
        assert key not in used_art_keys, f"duplicate stand-in key {key} for {bid}_{kind}"
        assert sz not in used_art_sizes, f"duplicate stand-in size {sz} ({key}) for {bid}_{kind}"
        used_art_keys.add(key)
        used_art_sizes.add(sz)
        rel_path = f"{DEVICE_SEASON_ART_REL}/{bid}_{kind}.png"
        entry: dict[str, object] = {"path": rel_path, "size": sz}
        if old_entry and old_entry.get("global") and key == (old_entry.get("global")):
            entry["global"] = old_entry["global"]
        new_ba_art[key] = entry
        return key, rel_path

    final_banners: list[dict] = []
    manifest_banners: list[dict] = []
    total_banners = len(ordered_ids)
    gl_rep_count = len({u for bid, uids in gl_banner_units.items() if bid != BANNER_ALL for u in uids})
    is_full_mode = gl_rep_count >= 155

    for idx, bid in enumerate(ordered_ids):
        b = new_banners_by_id[bid]
        bp = b["banner_pool"]

        # Safety assertions per banner
        if bid != BANNER_FP:
            max_r = max(int(p["rarity"]) for p in bp)
            assert max_r >= 5, f"Rare banner {bid} ({b['name']}) has max_rarity={max_r} < 5"
            if is_full_mode:
                assert len(bp) >= 4, f"Banner {bid} ({b['name']}) has too few units: {len(bp)}"

        pool, rate_mode, rate_buckets = _compute_weighted_pool(b, orig_low, parent_low_pools)
        b["pool"] = pool
        b["preview_units"] = _compute_preview_units(bid, bp, nvplus_fams, all_nva_uids, gl_uids, mst_by_uid)
        if is_full_mode and bid not in (BANNER_FP, BANNER_ALL):
            assert bid in PREVIEW_PINS, f"Missing PREVIEW_PINS for {bid} ({b['name']})"
            pins = PREVIEW_PINS[bid]
            bp_ids = {str(p["unit_id"]) for p in bp}
            missing_pins = [u for u in pins if u not in bp_ids]
            assert not missing_pins, f"PREVIEW_PINS not in banner_pool for {bid}: {missing_pins}"
            assert b["preview_units"][:len(pins)] == pins, (
                f"preview_units order mismatch for {bid}: got {b['preview_units'][:len(pins)]}, want {pins}"
            )
        b.setdefault("schedule", {})["disp_order"] = total_banners - idx

        # Stand-in art mapping
        if bid in NATIVE_CPK_BANNERS:
            lk, dk = NATIVE_CPK_BANNERS[bid]
            ko_list = None
            ko_detail = None
        elif bid in NEW_BANNER_STANDINS:
            pref_lk, pref_dk = NEW_BANNER_STANDINS[bid]
            lk = pick_verified_standin(pref_lk, "list")
            dk = pick_verified_standin(pref_dk, "detail")
            _, ko_list = register_standin(bid, "list", lk)
            _, ko_detail = register_standin(bid, "detail", dk)
        else:
            prev_list_key, prev_list_entry = old_season_by_bid[bid]["list"]
            prev_det_key, prev_det_entry = old_season_by_bid[bid]["detail"]
            lk = prev_list_key
            dk = (
                pick_verified_standin(STANDIN_DETAIL_OVERRIDE[bid], "detail")
                if bid in STANDIN_DETAIL_OVERRIDE
                else prev_det_key
            )
            _, ko_list = register_standin(bid, "list", lk, prev_list_entry)
            _, ko_detail = register_standin(
                bid, "detail", dk, None if bid in STANDIN_DETAIL_OVERRIDE else prev_det_entry
            )

        b.setdefault("art", {})
        b["art"]["banner"] = lk
        b["art"]["detail_banner"] = dk

        rar_counts = dict(sorted(collections.Counter(int(p["rarity"]) for p in bp).items()))
        base_nv_cnt = sum(1 for p in bp if int(p["rarity"]) == 7 and not is_nva(str(p["unit_id"])))
        nva_cnt = sum(1 for p in bp if is_nva(str(p["unit_id"])))
        nvplus_cnt = sum(
            1 for p in bp
            if int(p["rarity"]) == 7 and not is_nva(str(p["unit_id"])) and str(p["unit_id"]) in nvplus_fams
        )
        gl_cnt = sum(1 for p in bp if str(p["unit_id"]) in gl_uids)

        final_banners.append(b)
        manifest_banners.append({
            "id": bid,
            "tab_group": b["tab_group"],
            "name": b["name"],
            "bp_count": len(bp),
            "pool_count": len(pool),
            "gl_count": gl_cnt,
            "rarity_counts": {str(k): v for k, v in rar_counts.items()},
            "base_nv_count": base_nv_cnt,
            "nva_count": nva_cnt,
            "nvplus_count": nvplus_cnt,
            "rate_mode": rate_mode,
            "rate_buckets": rate_buckets,
            "has_nv": (base_nv_cnt + nva_cnt) > 0,
            "preview_units": [
                {
                    "unit_id": u,
                    "name": unit_names_ko.get(u) or mst_by_uid.get(u, {}).get("G4L0YIB2", u),
                    "rarity": int(mst_by_uid.get(u, {}).get("9fW0TePj") or 0),
                    "is_nvplus": u in nvplus_fams,
                    "is_nva": is_nva(u),
                    "is_gl": u in gl_uids,
                }
                for u in b["preview_units"]
            ],
            "standin_list": lk,
            "standin_detail": dk,
            "ko_list_png": ko_list,
            "ko_detail_png": ko_detail,
        })

    # Final global invariants
    final_ids = {b["id"] for b in final_banners}
    assert TICKET_BOUND_BANNER_IDS <= final_ids, (
        f"missing ticket-bound banners: {sorted(TICKET_BOUND_BANNER_IDS - final_ids)}"
    )
    gl_rep_count = len({u for bid, uids in gl_banner_units.items() if bid != BANNER_ALL for u in uids})
    expected_rare = 1056 + gl_rep_count
    assert len(new_banners_by_id[BANNER_ALL]["banner_pool"]) == expected_rare, (
        f"expected {expected_rare} rare families in 99200000, got {len(new_banners_by_id[BANNER_ALL]['banner_pool'])}"
    )
    assert len(new_banners_by_id[BANNER_FP]["banner_pool"]) == 26, (
        f"expected 26 FP families in 99100014, got {len(new_banners_by_id[BANNER_FP]['banner_pool'])}"
    )

    gacha_out = copy.deepcopy(base_gacha)
    gacha_out["banners"] = final_banners

    banner_art_out = copy.deepcopy(base_banner_art)
    banner_art_out["art"] = new_ba_art

    by_tab = collections.Counter(b["tab_group"] for b in final_banners)
    retired_ids = sorted(set(base_by_id) - final_ids)
    added_ids = sorted(final_ids - set(base_by_id))

    manifest = {
        "version": "v0.2.0",
        "total_banners": len(final_banners),
        "by_tab_group": dict(by_tab),
        "rare_families": len(category_rare_fams),
        "fp_families": len(new_banners_by_id[BANNER_FP]["banner_pool"]),
        "orig_low_pool_count": len(orig_low),
        "nva_removed_category_count": nva_removed_total,
        "nva_preserved_zero_base_nv_banners": nva_kept_banners,
        "ticket_bound_ids_preserved": sorted(TICKET_BOUND_BANNER_IDS),
        "added_banner_ids": added_ids,
        "retired_banner_ids": retired_ids,
        "season_art_entries": sum(
            1 for v in new_ba_art.values()
            if isinstance(v, dict) and str(v.get("path", "")).startswith(f"{DEVICE_SEASON_ART_REL}/")
        ),
        "banners": manifest_banners,
    }
    return gacha_out, banner_art_out, manifest


def main() -> None:
    """Regenerate restructured gacha_authored.json + manifest from built v0.2.0 outputs."""
    root = Path(__file__).resolve().parents[1]
    main_repo = _find_main_repo()
    out = root / "build" / "out" / "v020_gl_port"
    main_overlay = main_repo / "build" / "engine_overlay"

    base_gacha = json.loads((main_overlay / "gacha_authored.json").read_text(encoding="utf-8"))
    base_banner_art = json.loads((main_overlay / "jp_banner_art.json").read_text(encoding="utf-8"))
    jp_gacha_art = json.loads((root / "build" / "jp_gacha_art.json").read_text(encoding="utf-8"))

    merged_units = [
        json.loads(ln)
        for ln in (out / "static" / "mst_decoded" / "F_UNIT_MST.ndjson").read_text(encoding="utf-8").splitlines()
        if ln.strip()
    ]
    jp_mst_path = main_repo / "build" / "out" / "jp_offline" / "engine" / "static" / "mst_decoded" / "F_UNIT_MST.ndjson"
    jp_uids = {
        str(json.loads(ln)["3HriTp6B"])
        for ln in jp_mst_path.read_text(encoding="utf-8").splitlines()
        if ln.strip()
    }
    ported_unit_rows = [r for r in merged_units if str(r["3HriTp6B"]) not in jp_uids]
    unit_names_ko = json.loads((out / "overlay" / "jp_unit_names_ko.json").read_text(encoding="utf-8"))

    by_pref: dict[str, list[dict]] = collections.defaultdict(list)
    for r in ported_unit_rows:
        by_pref[str(r["3HriTp6B"])[:7]].append(r)

    gl_banner_units: dict[str, set[str]] = collections.defaultdict(set)
    for pref, rows in by_pref.items():
        rep = min(rows, key=lambda r: (int(r.get("9fW0TePj") or 99), str(r["3HriTp6B"])))
        bid = classify_gl_banner(pref, str(rep.get("taQ69cIx") or ""), str(rep.get("G4L0YIB2") or ""))
        uid = str(rep["3HriTp6B"])
        gl_banner_units[bid].add(uid)
        gl_banner_units[BANNER_ALL].add(uid)

    gacha_out, banner_art_out, manifest = restructure_gacha_and_art(
        base_gacha=base_gacha,
        base_banner_art=base_banner_art,
        jp_gacha_art=jp_gacha_art,
        merged_units=merged_units,
        ported_unit_rows=ported_unit_rows,
        gl_banner_units=gl_banner_units,
        unit_names_ko=unit_names_ko,
    )

    existing_ba_path = out / "overlay" / "jp_banner_art.json"
    if existing_ba_path.is_file():
        assert json.loads(existing_ba_path.read_text(encoding="utf-8")) == banner_art_out, (
            "jp_banner_art.json drift detected; rerun full build if stand-ins changed"
        )

    gacha_text = json.dumps(gacha_out, ensure_ascii=False, indent=1)
    (out / "overlay" / "gacha_authored.json").write_text(gacha_text, encoding="utf-8")
    (root / "build" / "engine_overlay" / "gacha_authored.json").write_text(gacha_text, encoding="utf-8")
    (out / "gacha_restructure_manifest.json").write_text(
        json.dumps(manifest, ensure_ascii=False, indent=1), encoding="utf-8"
    )
    print(
        f"PASS: regenerated {manifest['total_banners']} banners "
        f"({manifest['by_tab_group']}), rare_families={manifest['rare_families']}, "
        f"pinned_banners={len(PREVIEW_PINS)}/59, synced overlay & engine_overlay gacha_authored.json"
    )


if __name__ == "__main__":
    main()
