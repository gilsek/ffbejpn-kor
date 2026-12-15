#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""가챠 2단 분할 최종 드랍 테이블 설계 (사용자 확정 기준, 범위 B 최종판).

입력: build/engine_overlay/gacha_authored.json, jp_unit_names_ko.json,
      build/out/nongacha_80_audit.json (Track C 범위 B 비가챠 80명 감사)
출력: build/gacha_2tier_splits.json, docs/plans/gacha-2tier-split-draft.md

확정 기준:
- 1단 배너 60개 = 직행 33개 (FFBE 6 + FF SERIES 10 + COLLAB 17) + 분할 부모 27개
  (FFBE 12 + FF SERIES 11 + COLLAB 4). 빈 배너 99210014(FF14, 소속 3명 전원 비가챠)는
  excluded_banners로 가챠에서 제외한다.
- FFBE 자식 NV 2-4종 (배너당 NV 3개 기준, NV 4개 이하 부모는 직행),
  FF SERIES/COLLAB 자식 NV 3-5종 (NV 8개 이상 부모만 분할, 7개 이하는 직행).
  NV 0-1종 자식 없음. ★5 전용 자식 없음.
- ★5는 같은 캐릭터·같은 작품·같은 계절/테마 자식에 배치:
  특수 부모(99100009·99100011·99100016·99210007·99920012)는 유닛별 명시 배치,
  그 외 부모는 ★5 이름의 마지막 토큰(캐릭터명)이 NV 이름에 등장하는 자식으로,
  나머지는 자식별 ★5 수가 균형 잡히도록 배분.
- NV 개별 확률: 부모에 ★5가 있으면 NV 합계 15%, NV 전용이면 45%를 자식 NV 수로 나눔.
- 비가챠 제외 (사용자 확정 범위 B): nongacha_80_audit.json의 80명(NV 38 + ★5 42)을
  전 배너에서 제외한다. 과거 99100009 비가챠 8명도 이 80명에 포함된다.
  상세는 docs/gacha-excluded-nongacha-units.md 참조.
- Track B 신규 GL 원본 7명 편입 (GL_ADDITIONS): 99100016에 1명(기존 자식 III),
  99100017·99100018에 각 1개씩 새 자식(99501107·99501209)을 추가한다.
  기존 자식 ID(995xxxxx)와 자식별 유닛 배치는 최대한 유지한다(GL 7명 추가 자식 제외).
gacha_authored.json 은 수정하지 않는다.
실행: python -I -X utf8 build/build_gacha_2tier_splits.py
"""
import json
import re
import sys
from collections import Counter
from pathlib import Path

BUILD = Path(__file__).resolve().parent
ROOT = BUILD.parent

DIRECT_IDS = [
    # FFBE 6
    '99100001', '99100002', '99100015', '99100012', '99100013', '99100014',
    # FF SERIES 10 (99210014 FF14는 전원 비가챠라 제외 배너로 이동)
    '99200000', '99210001', '99210002', '99210003', '99211012', '99211004',
    '99210011', '99210016', '99211002', '99211003',
    # COLLAB 17 (전체 21개 중 분할 4개 제외)
    '99920003', '99920006', '99920007', '99920008', '99920009', '99920010',
    '99920013', '99920022', '99920023', '99920027', '99920029', '99920030',
    '99920032', '99920033', '99920038', '99920048', '99920051',
]

# 일반 부모: 풀 순서(출시 순서)대로 NV를 크기대로 자른다.
# 범위 B 재편(2026-12-13): 기존 자식 배치를 유지하되 비가챠 80명 제외분을 해당 자식 크기에서
# 빼고, GL_ADDITIONS는 마지막에 새 자식으로 붙인다. 99210008만 아래 MANUAL_NV로 이동
# (자식 III이 NV 2종으로 떨어져, 자식 I의 마지막 유닛 1명을 III로 옮겨 [3,3,3]으로 맞춘다).
GENERIC_NV_SIZES = {
    '99100003': [3, 3, 3],
    '99100004': [4, 2, 3, 3, 3, 3, 3, 3],
    '99100005': [3, 3, 3, 2],
    '99100008': [2, 3, 3, 3],
    '99100010': [3, 3],
    '99100017': [4, 3, 2, 3, 3, 3, 4],
    '99100018': [3, 3, 3, 2, 3, 3, 3, 3, 2],
    '99210004': [5, 4],
    '99210005': [5, 3],
    '99210006': [4, 4, 3],
    '99210009': [4, 4, 3],
    '99210010': [5, 5, 4],
    '99210012': [5, 3],
    '99210013': [3, 3, 3],
    '99210015': [4, 3, 3],
    '99211010': [5, 5],
    '99920037': [4, 4, 4],
    '99920024': [5, 5],
    '99920039': [4, 4],
}

# 수동 테마 부모: (자식명, NV 유닛ID 목록) — 테마·계절·작품이 섞이지 않게 분리.
MANUAL_NV = {
    '99100006': [
        ('주년 스토리 I - 재림의 제전 I (듀오)', ['100032707', '100032807']),
        ('주년 스토리 I - 재림의 제전 II (듀오)', ['100033007', '100033107']),
        ('주년 스토리 I - 제왕의 재림', ['100037807', '100037907', '100038607']),
    ],
    '99100007': [
        ('제왕의 재림 I', ['100038007', '100038107', '100038207']),
        ('제왕의 재림 II - 사쿠라·소피', ['100038307', '100043807']),
        ('망국의 역습 I', ['100045207', '100045307', '100045407']),
        ('망국의 역습 II - 아샬·KOG', ['100045507', '100045607']),
        ('궁극의 소환', ['100045707', '100045807', '100046007', '100046107']),
    ],
    '99100009': [
        ('파멸의 환수 I', ['100043007', '100043107', '100043207', '100043607']),
        ('파멸의 환수 II', ['100043307', '100043407']),
        ('파멸의 환수 III', ['100043707', '100045907', '100042907']),
        ('십이무구 I - 투신 타이바스', ['100042407', '100042807', '100042507']),
        ('십이무구 II - 허마 로카 & 환수', ['100042707', '100042607', '100034707', '100035807']),
    ],
    '99100011': [
        ('크리스마스·겨울 스페셜', ['100039107', '100039207', '401014007', '401012507']),
        ('할로윈 스페셜 I - 이바라·엘드린', ['401010107', '401010207']),
        ('할로윈 스페셜 II - 우아한 유혹자 릴리스', ['401012207', '401013707']),
    ],
    '99100016': [
        ('무신참예 스페셜', ['100039307', '100039407', '100039507', '100039607']),
        ('설날·춘절 스페셜 I', ['401012707', '401014107', '401015507', '401016007']),
        ('설날·봄 컬렉션 II - 슈이 유·백룡의 링·드레스업 아야카',
         ['401011207', '401011707', '100042307', '401020907']),
    ],
    '99210007': [
        ('FFVII REMAKE - 아발란치',
         ['207002007', '207002207', '207002307', '207003207', '207003107']),
        ('FFVII REMAKE 인터미션·Rebirth - 유피와 동료들',
         ['207001507', '207002907', '207003507']),
        ('FFVII - 별을 순회하는 여정',
         ['207003407', '207003607', '207004107', '207003707']),
        ('FFVII 오리지널·AC - 전설의 영웅들',
         ['207003907', '207003807', '207004007', '207002407']),
    ],
    # 범위 B: 자식 II·III가 각각 1명씩 빠져 III이 NV 2종이 되므로, 기존 배치를 유지한 채
    # 자식 I의 마지막 유닛(마녀의 기사 스퀄) 1명만 III로 옮겨 [3,3,3]으로 맞춘다.
    '99210008': [
        ('FFVIII I - 리노아&안젤로', ['208002107', '208002207', '208002307']),
        ('FFVIII II - SeeD의 정예 스퀄', ['208002607', '208002707', '208002907']),
        ('FFVIII III - 꾸밈없는 카리스마 라그나', ['208003007', '208003107', '208002507']),
    ],
    '99920012': [
        ('성검전설 2', ['304000607', '304000707', '304000807']),
        ('성검전설 레전드 오브 마나', ['342000107', '342000207', '342000307', '342000407']),
        ('성검전설 3·VoM', ['312001007', '401012407', '352000107', '352000207']),
    ],
}

# 비가챠 제외 (범위 B 확정): build/out/nongacha_80_audit.json의 80명(NV 38 + ★5 42)을
# 전 배너에서 제외한다. 과거 99100009 비가챠 8명(십이무구 강림·배포 4 + DV 어비스·교환 4)도
# 이 80명에 포함된다. 목록 상세: docs/gacha-excluded-nongacha-units.md
AUDIT_PATH = BUILD / 'out' / 'nongacha_80_audit.json'


def _load_nongacha80():
    audit = json.loads(AUDIT_PATH.read_text(encoding='utf-8'))
    ids = frozenset(str(u['unit_id']) for u in audit['units'])
    assert len(ids) == 80, len(ids)
    return ids


NONGACHA80 = _load_nongacha80()

# 빈 배너 제외: 99210014 FF14는 소속 3명 전원 비가챠라 가챠 1단에서 제외한다.
EXCLUDED_BANNERS = ['99210014']

# Track B 신규 GL 원본 7명 편입 (부모ID: [(유닛ID, 한국어 표시명) ...], 풀 순서 뒤에 붙인다).
# 표시명은 docs/plans/2026-12-13-gacha-2tier-structure.md Track B 표 기준.
# 99100016은 기존 자식 III(백룡의 링 그룹)에 합류하고, 99100017·99100018은 새 자식이 생긴다.
GL_ADDITIONS = {
    '99100016': [('401020907', '백룡의 링 (GL)')],
    '99100017': [
        ('401021007', '폭풍 추적자 에스더 (GL)'),
        ('401021107', '빌크 (GL)'),
        ('401021207', '팔라딘 실비 (GL)'),
        ('401021307', '사무라이 치즈루 (GL)'),
    ],
    '99100018': [
        ('401020807', '루이즈 (GL)'),
        ('401021407', '복수의 칼날 이바라 (GL)'),
    ],
}


def core_ids(banner):
    """배너 풀에서 비가챠 80명을 뺀 NV·★5 코어 (순서 유지, GL 편입분은 별도)."""
    nv = [str(r['unit_id']) for r in banner['pool']
          if int(r['rarity']) == 7 and str(r['unit_id']) not in NONGACHA80]
    five = [str(r['unit_id']) for r in banner['pool']
            if int(r['rarity']) == 5 and str(r['unit_id']) not in NONGACHA80]
    return nv, five


def excluded_for(banner):
    """이 배너에서 비가챠로 제외되는 유닛ID (풀 순서)."""
    return [str(r['unit_id']) for r in banner['pool']
            if int(r['rarity']) >= 5 and str(r['unit_id']) in NONGACHA80]

# ★5 명시 배치 (자식 인덱스 -> 유닛ID): 계절·작품·캐릭터가 맞는 자식으로 고정.
EXPLICIT_FIVE = {
    '99100009': {
        0: ['100029905'],   # 암룡의 공주 마인 피나 -> 파멸의 환수 I
        1: ['100030005'],   # 치유의 신 리드 -> 파멸의 환수 II
        4: ['100025905', '100030105'],   # 오성투사 니콜·봉황 제이크 -> 십이무구 II
    },
    '99100011': {
        0: ['100017005', '100022705', '100028605', '100028805', '302000705', '401002605'],
        1: ['401000205', '401000305', '401002005', '401006005', '401006105', '401006205'],
        2: ['100033605', '100033705', '401002705', '401005705', '401005905',
            '401007205', '401008305', '401020205'],
    },
    '99100016': {
        0: ['100029205'],
        1: ['401003805', '401003905', '401006605', '401006705', '401008805',
            '401020305', '302000905'],
        2: ['100021905', '100022005', '100024105', '100024205', '100024305',
            '100030505', '100030605', '401008905', '401009005'],
    },
    '99210007': {
        0: ['207002105', '207001205', '207001405', '207002505'],
        3: ['207001605', '207001705', '207000105', '207001005',
            '207000805', '207001105'],
    },
    '99920012': {
        0: ['304000105', '304000405'],
        2: ['312000105', '312000205', '312000305', '312000505',
            '312000605', '312000705', '312000805', '312000905'],
    },
}

# 사용자 확정 제목·대표 유닛 덮어씀: (부모ID, 자식인덱스0부터) -> (자식명, 대표 NV 유닛ID)
TITLE_REP_OVERRIDE = {
    '99210008': {
        1: ('FFVIII II - SeeD의 정예 스퀄', '208002907'),
    },
    '99210009': {
        0: ('FFIX I - 결의의 대거 & 쿠쟈', '209003107'),
        2: ('FFIX III - 비비 & 가넷', '209003907'),
    },
    '99210010': {
        1: ('FFX II - 요염한 흑마도사 루루', '210003007'),
        2: ('FFX III - 블리츠의 에이스 티다', '210003207'),
    },
}

SPLIT_ORDER = [
    '99100003', '99100004', '99100005', '99100006', '99100007', '99100008',
    '99100009', '99100010', '99100011', '99100016', '99100017', '99100018',
    '99210004', '99210005', '99210006', '99210007', '99210008', '99210009',
    '99210010', '99210012', '99210013', '99210015', '99211010',
    '99920037', '99920012', '99920024', '99920039',
]
TAB_LABEL = {'ffbe': 'FFBE', 'ff_series': 'FF SERIES', 'collaborations': 'COLLAB'}
ROMAN = ['I', 'II', 'III', 'IV', 'V', 'VI', 'VII', 'VIII', 'IX', 'X', 'XI', 'XII']


def load(p):
    return json.loads((ROOT / p).read_text(encoding='utf-8'))


def tokens(name):
    name = re.sub(r'\([^)]*\)\s*$', '', name).strip()
    return [t for t in re.split(r'[\s·&＆]+', name) if t]


def char_keys(name):
    toks = tokens(name)
    if not toks:
        return []
    return [t for t in re.split(r'[\s·&＆]+', toks[-1]) if t]


def nv_rate_each(parent_has_five, nv_count):
    total = 15.0 if parent_has_five else 45.0
    return round(total / nv_count, 4) if nv_count else 0.0


def build_children(pid, banner, names):
    pool = banner['pool']
    nv_all, five_all = core_ids(banner)
    nv_all = nv_all + [uid for uid, _ in GL_ADDITIONS.get(pid, [])]
    if pid in MANUAL_NV:
        groups = [(name, list(ids)) for name, ids in MANUAL_NV[pid]]
    else:
        sizes = GENERIC_NV_SIZES[pid]
        assert sum(sizes) == len(nv_all), (pid, sizes, len(nv_all))
        groups, pos = [], 0
        for i, sz in enumerate(sizes):
            chunk = nv_all[pos:pos + sz]
            pos += sz
            rep = re.sub(r'\([^)]*\)\s*$', '', names.get(chunk[0], chunk[0])).strip()
            groups.append((f"{banner['name']} {ROMAN[i]} - {rep}", chunk))
    # 자식별 NV 토큰 집합 (캐릭터명 매칭용)
    child_tokens = []
    for _, ids in groups:
        s = set()
        for u in ids:
            s.update(tokens(names.get(u, '')))
        child_tokens.append(s)
    five_by_child = [[] for _ in groups]
    assigned = set()
    for idx, ids in EXPLICIT_FIVE.get(pid, {}).items():
        for u in ids:
            assert u in five_all and u not in assigned, (pid, u)
            five_by_child[idx].append(u)
            assigned.add(u)
    for u in five_all:
        if u in assigned:
            continue
        keys = set(char_keys(names.get(u, '')))
        hit = next((i for i, ts in enumerate(child_tokens) if keys & ts), None)
        if hit is None:
            hit = min(range(len(groups)),
                      key=lambda i: (len(five_by_child[i]), i))
        five_by_child[hit].append(u)
        assigned.add(u)
    pool_pos = {str(r['unit_id']): i for i, r in enumerate(pool)}
    children = []
    for ci, ((name, nv_ids), fives) in enumerate(zip(groups, five_by_child)):
        fives = sorted(fives, key=lambda u: pool_pos[u])
        rep = nv_ids[0]
        ov = TITLE_REP_OVERRIDE.get(pid, {}).get(ci)
        if ov:
            name, rep = ov
            assert rep in nv_ids, (pid, ci, rep)
        children.append({
            'name': name,
            'units': list(nv_ids) + fives,
            'nv_units': list(nv_ids),
            'five_units': fives,
            'rep_unit_id': rep,
            'rep_unit_name': names.get(rep, rep),
        })
    return children, nv_all, five_all


def validate(parents, direct_ids, banners, names):
    errors = []
    if len(direct_ids) != 33 or len(set(direct_ids)) != 33:
        errors.append(f'direct {len(direct_ids)}개 (33개여야 함)')
    if len(parents) != 27:
        errors.append(f'분할 부모 {len(parents)}개 (27개여야 함)')
    if set(direct_ids) & set(parents):
        errors.append('직행과 분할 부모 겹침')
    if set(EXCLUDED_BANNERS) & (set(direct_ids) | set(parents)):
        errors.append('제외 배너가 직행/분할에 포함됨')
    if set(direct_ids) | set(parents) | set(EXCLUDED_BANNERS) != set(banners):
        errors.append('직행+분할+제외 합집합이 1단 배너 전체와 불일치')
    if len(set(direct_ids) | set(parents)) != 60:
        errors.append(f'직행+분할 합집합 {len(set(direct_ids) | set(parents))}개 (60개여야 함)')
    for pid, adds in GL_ADDITIONS.items():
        for uid, _ in adds:
            if uid in NONGACHA80:
                errors.append(f'GL 편입분 {uid}가 비가챠 80명에 포함됨')
            if pid not in parents:
                errors.append(f'GL 편입 부모 {pid}가 분할 부모에 없음')
    tab_direct = Counter(banners[p]['tab_group'] for p in direct_ids)
    tab_split = Counter(banners[p]['tab_group'] for p in parents)
    if tab_direct != {'ffbe': 6, 'ff_series': 10, 'collaborations': 17}:
        errors.append(f'직행 탭 분포 {dict(tab_direct)}')
    if tab_split != {'ffbe': 12, 'ff_series': 11, 'collaborations': 4}:
        errors.append(f'분할 탭 분포 {dict(tab_split)}')
    all_child_ids = []
    for pid, p in parents.items():
        banner = banners[pid]
        core = {str(r['unit_id']) for r in banner['pool'] if int(r['rarity']) >= 5}
        excluded = core & set(NONGACHA80)
        additions = {uid for uid, _ in GL_ADDITIONS.get(pid, [])}
        if additions & core:
            errors.append(f'{pid} GL 편입분이 원본 풀에 이미 있음: {sorted(additions & core)}')
        expected = (core - excluded) | additions
        union = [u for c in p['children'] for u in c['units']]
        if set(union) != expected:
            errors.append(f'{pid} 합집합 불일치 누락={sorted(expected - set(union))} '
                          f'초과={sorted(set(union) - expected)}')
        if len(union) != len(set(union)):
            errors.append(f'{pid} 유닛 중복 {len(union) - len(set(union))}건')
        cnames = [c['name'] for c in p['children']]
        if len(cnames) != len(set(cnames)):
            errors.append(f'{pid} 자식명 중복')
        lo, hi = (2, 4) if banner['tab_group'] == 'ffbe' else (3, 5)
        for c in p['children']:
            all_child_ids.append(c['id'])
            if not (str(c['id']).startswith('995') and len(str(c['id'])) == 8):
                errors.append(f'{c["id"]} ID 형식 위반')
            if not (lo <= c['nv_count'] <= hi):
                errors.append(f'{pid} {c["id"]} NV {c["nv_count"]}종 범위 위반')
            if c['nv_count'] == 0:
                errors.append(f'{pid} {c["id"]} NV 0종 자식 존재')
            if '티타' in c['name']:
                errors.append(f'{c["id"]} 자식명 오타 티타 발견')
            for u in c['units']:
                if '티타' in names.get(u, ''):
                    errors.append(f'{pid} 유닛명 오타 티타 발견: {names.get(u)}')
    if len(all_child_ids) != len(set(all_child_ids)):
        errors.append('자식 ID 중복')
    return errors


def fmt_rate(parent_has_five, nv_count):
    if not nv_count:
        return '-'
    return f"{nv_rate_each(parent_has_five, nv_count):.2f}%"


def esc(text):
    return text.replace('|', '\\|')


def core_lists(banner, names, pid=None):
    """표시용 NV·★5 목록: 비가챠 80명 제외 + GL 편입분 포함."""
    nv_ids, five_ids = core_ids(banner)
    nv_ids = nv_ids + [uid for uid, _ in GL_ADDITIONS.get(pid, [])]
    nv = [names.get(u, u) for u in nv_ids]
    five = [names.get(u, u) for u in five_ids]
    return nv, five


def write_md(path, parents, direct_ids, banners, names, meta):
    dist = meta['nv_distribution']
    lines = []
    lines.append('# 가챠 2단 분할 최종 설계 (드랍 테이블 확정)')
    lines.append('')
    lines.append('- 기준: `build/engine_overlay/gacha_authored.json` 1단 배너 61개 중 '
                 '빈 배너 1개(FF14)를 제외한 60개. '
                 '이 문서는 드랍 테이블 확정본이며 배너 이미지 매칭과 별개이다.')
    lines.append('- 재생성: `python -I -X utf8 build/build_gacha_2tier_splits.py`')
    lines.append(f"- 직행 {meta['direct_count']}개 + 분할 부모 {meta['split_parent_count']}개 "
                 f"= 1단 {meta['total_parents']}개, 2단 자식 총 {meta['total_children']}개")
    lines.append(f"- 탭별 자식 수: FFBE {meta['children_by_tab']['ffbe']}개, "
                 f"FF SERIES {meta['children_by_tab']['ff_series']}개, "
                 f"COLLAB {meta['children_by_tab']['collaborations']}개")
    lines.append('- NV 분포: ' + ', '.join(f"NV {k}종 {dist[k]}개" for k in sorted(dist, key=int)))
    lines.append('- NV 0종·1종 자식 0개. ★5 전용 배너 없음.')
    lines.append('- NV 개별 확률: 부모에 ★5가 있으면 NV 합계 15%, NV 전용이면 45%를 '
                 '자식 NV 수로 나눈 값 (소수 둘째 자리 반올림 표기).')
    lines.append('- 무결성: 27개 부모 전체에서 자식 유닛 합집합 = 부모 NV+★5 원본에서 '
                 '비가챠 80명을 빼고 Track B GL 편입분을 더한 값 (누락 0, 중복 0), '
                 '자식 ID·부모 내 자식명 중복 0건 — 스크립트 검증 통과.')
    lines.append('- 비가챠 제외 80명: `build/out/nongacha_80_audit.json`의 80명(NV 38명 + '
                 '★5 42명)을 전 배너에서 제외하고 정식 가챠만 유지한다 (범위 B 확정). '
                 '과거 `99100009` 비가챠 8명도 이 80명에 포함된다. '
                 '상세는 `docs/gacha-excluded-nongacha-units.md` 참조.')
    lines.append('- 빈 배너 제외: `99210014`(FF14)는 소속 3명 전원이 비가챠라 '
                 '`excluded_banners`로 가챠 1단에서 제외한다.')
    lines.append('- Track B 신규 GL 원본 7명 편입: `401020907` 백룡의 링은 `99100016` '
                 '기존 자식 III에, 나머지 6명은 `99100017`·`99100018`의 새 자식에 배치한다. '
                 '기존 자식 ID와 배치는 유지한다.')
    lines.append('')
    lines.append(f"## 직행 배너 {meta['direct_count']}개")
    lines.append('')
    lines.append('| ID | 배너명 | 탭 | NV 수 (개별 확률) | ★5 수 | NV 캐릭터 전체 | ★5 캐릭터 전체 |')
    lines.append('|---|---|---|---|---|---|---|')
    tab_order = {'ffbe': 0, 'ff_series': 1, 'collaborations': 2}
    for pid in sorted(direct_ids, key=lambda p: (tab_order[banners[p]['tab_group']], p)):
        b = banners[pid]
        nv, five = core_lists(b, names, pid)
        rate = fmt_rate(bool(five), len(nv))
        nv_txt = esc(', '.join(nv)) if nv else '-'
        five_txt = esc(', '.join(five)) if five else '-'
        if pid == '99200000':
            nv_txt = f"전체 {len(nv)}종 — 아래 목록 참조"
            five_txt = f"전체 {len(five)}종 — 아래 목록 참조"
        lines.append(f"| {pid} | {esc(b['name'])} | {TAB_LABEL[b['tab_group']]} | "
                     f"{len(nv)}종 ({rate}) | {len(five)}종 | {nv_txt} | {five_txt} |")
    lines.append('')
    big = banners['99200000']
    nv_big, five_big = core_lists(big, names, '99200000')
    lines.append('### 99200000 전체 레어 소환 - 전체 목록')
    lines.append('')
    lines.append(f"- NV {len(nv_big)}종: " + ', '.join(nv_big))
    lines.append(f"- ★5 {len(five_big)}종: " + ', '.join(five_big))
    lines.append('')
    lines.append(f"## 분할 부모 {meta['split_parent_count']}개")
    lines.append('')
    for tab in ('ffbe', 'ff_series', 'collaborations'):
        pids = [p for p in SPLIT_ORDER if banners[p]['tab_group'] == tab]
        lines.append(f"### {TAB_LABEL[tab]} ({len(pids)}개 부모)")
        lines.append('')
        for pid in pids:
            b = banners[pid]
            nv_all, five_all = core_lists(b, names, pid)
            kids = parents[pid]['children']
            lines.append(f"#### {pid} - {esc(b['name'])} "
                         f"(NV {len(nv_all)}종, ★5 {len(five_all)}종 → 자식 {len(kids)}개)")
            lines.append('')
            lines.append('| 자식 배너명 | ID | NV 수 (개별 확률) | ★5 수 | NV 캐릭터 전체 | ★5 캐릭터 전체 |')
            lines.append('|---|---|---|---|---|---|')
            for c in kids:
                nv_names = ', '.join(names.get(u, u) for u in c['_nv'])
                five_names = ', '.join(names.get(u, u) for u in c['_five'])
                lines.append(f"| {esc(c['name'])} | {c['id']} | {c['nv_count']}종 "
                             f"({fmt_rate(bool(five_all), c['nv_count'])}) | "
                             f"{len(c['_five'])}종 | {esc(nv_names)} | "
                             f"{esc(five_names) if five_names else '-'} |")
            excluded = excluded_for(b)
            notes = []
            if excluded:
                ex_names = ', '.join(f"{names.get(u, u)}(`{u}`)" for u in excluded)
                notes.append(f"- 비가챠 제외 {len(excluded)}명 (정식 가챠 아님, 자식에 미포함): "
                             f"{esc(ex_names)}")
            additions = GL_ADDITIONS.get(pid, [])
            if additions:
                ad_names = ', '.join(f"{nm}(`{uid}`)" for uid, nm in additions)
                notes.append(f"- Track B 신규 GL 편입 {len(additions)}명: {esc(ad_names)}")
            if notes:
                lines.append('')
                lines.extend(notes)
            lines.append('')
    text = '\n'.join(lines)
    assert '~' not in text, '반각 물결표 금지'
    path.write_text(text, encoding='utf-8')


def main():
    authored = load('build/engine_overlay/gacha_authored.json')
    names = load('build/engine_overlay/jp_unit_names_ko.json')
    for adds in GL_ADDITIONS.values():
        for uid, nm in adds:
            if uid in names:
                assert names[uid] == nm, (uid, names[uid], nm)
            else:
                names[uid] = nm
    banners = {}
    for b in authored['banners']:
        if b.get('tier') == 2:
            continue
        banners[str(b['id'])] = b
    assert len(banners) == 61, len(banners)
    for pid in DIRECT_IDS + SPLIT_ORDER:
        assert pid in banners, pid
    parents = {}
    md_parents = {}
    dist = Counter()
    by_tab = Counter()
    total_core = 0
    for seq, pid in enumerate(SPLIT_ORDER, start=1):
        banner = banners[pid]
        built, nv_all, five_all = build_children(pid, banner, names)
        total_core += len(nv_all) + len(five_all)
        has_five = bool(five_all)
        json_children, md_children = [], []
        for ci, c in enumerate(built, start=1):
            rate = nv_rate_each(has_five, len(c['nv_units']))
            json_children.append({
                'id': f'995{seq:03d}{ci:02d}',
                'name': c['name'],
                'units': c['units'],
                'nv_count': len(c['nv_units']),
                'five_star_count': len(c['five_units']),
                'nv_rate_each_percent': rate,
                'rep_unit_id': c['rep_unit_id'],
                'rep_unit_name': c['rep_unit_name'],
            })
            md_children.append({
                'id': f'995{seq:03d}{ci:02d}',
                'name': c['name'],
                'nv_count': len(c['nv_units']),
                '_nv': c['nv_units'],
                '_five': c['five_units'],
            })
            dist[len(c['nv_units'])] += 1
            by_tab[banner['tab_group']] += 1
        parents[pid] = {
            'parent_name': banner['name'],
            'tab_group': banner['tab_group'],
            'children': json_children,
        }
        ex = excluded_for(banner)
        if ex:
            parents[pid]['excluded_units'] = ex
        adds = [uid for uid, _ in GL_ADDITIONS.get(pid, [])]
        if adds:
            parents[pid]['gl_added_units'] = adds
        md_parents[pid] = {'children': md_children}
    errors = validate(parents, DIRECT_IDS, banners, names)
    if errors:
        for e in errors:
            print('ERROR:', e)
        sys.exit(1)
    meta = {
        'total_parents': 60,
        'direct_count': len(DIRECT_IDS),
        'split_parent_count': len(parents),
        'excluded_banners': list(EXCLUDED_BANNERS),
        'total_children': sum(dist.values()),
        'total_split_core_units': total_core,
        'nv_distribution': {str(k): dist[k] for k in sorted(dist)},
        'children_by_tab': {k: by_tab[k] for k in
                            ('ffbe', 'ff_series', 'collaborations')},
        'note': ('최종 확정 설계(범위 B). 직행 33개 + 분할 부모 27개 = 1단 60개 '
                 '(빈 배너 99210014 FF14 제외). FFBE 자식 NV 2-4종, '
                 'FF SERIES·COLLAB 자식 NV 3-5종, NV 0-1종 자식 없음. ★5는 같은 '
                 '캐릭터·작품·계절/테마 자식에 배치. nv_rate_each_percent는 부모 혼성 시 '
                 'NV 합계 15%, NV 전용 시 45%를 자식 NV 수로 나눈 값. '
                 '비가챠 80명(nongacha_80_audit.json)은 전 배너에서 제외한다 '
                 '(과거 99100009 비가챠 8명 포함). Track B 신규 GL 원본 7명은 '
                 'GL_ADDITIONS로 편입한다. '
                 'gacha_authored.json not modified.'),
        'nongacha80_count': len(NONGACHA80),
        'gl_additions_by_parent': {k: [uid for uid, _ in v]
                                   for k, v in GL_ADDITIONS.items()},
        'excluded_units_by_parent': {
            pid: excluded_for(banners[pid]) for pid in parents
            if excluded_for(banners[pid])},
    }
    result = {'_meta': meta, 'direct_ids': list(DIRECT_IDS), 'parents': parents}
    text = json.dumps(result, ensure_ascii=False, indent=1) + '\n'
    (BUILD / 'gacha_2tier_splits.json').write_text(text, encoding='utf-8')
    write_md(ROOT / 'docs/plans/gacha-2tier-split-draft.md',
             md_parents, DIRECT_IDS, banners, names, meta)
    print(f"OK: 직행 {meta['direct_count']}개, 분할 부모 {meta['split_parent_count']}개, "
          f"자식 {meta['total_children']}개, 코어 {total_core}종, "
          f"NV 분포 {meta['nv_distribution']}, 탭별 자식 {meta['children_by_tab']}")
    print('무결성 검증 100% 통과')


if __name__ == '__main__':
    main()




