#!/usr/bin/env python3
"""일본판 팩에 없는 던전/구역 배너 아이콘 이름 -> 대신 쓸 일본판 배너 이름 표(Frida용 JS)를 만든다.

왜: GateDungeonScene 던전 목록은 칸마다 IconMstList::getFileName(DungeonMst.iconId)로 배너를 읽는다.
F_ICON_MST의 spd_ 배너 1062개 중 766개는 기기 일판 spdungeon1..9.cpk TOC에 없다(영문판 추출본에만 있음).
그 이름은 getOrCreateSpriteBatchNode가 null을 돌려주고, jp_event_menu.js의 대비 처리가 common.png로 바꿔도
목록 전체가 빈 칸으로 그려진다(기기 2026-11-14, 711 기억의 회랑: JP_EVENT_ART_MISS "spd_bn_list_FFBE.png").

대체 규칙(2026-11-20, area 899 크래시 수정):
  * 같은 CPK: 대체 이름은 원본이 있어야 할 CPK(= 그 아이콘을 쓰는 area 의 다른 배너들이 들어 있는 CPK,
    area 배너 -> 던전 아이콘 -> area 아이콘 순으로 다수결)에 실제로 있는 이름만 쓴다.
    CPK 근거는 생성기가 읽는 TOC(banner_files.tsv)의 cpk 열뿐이다. 결론이 없으면 spdungeon1.cpk.
  * 같은 종류: 원본 이름에 bn_list 가 있으면 대체도 bn_list, bn_top 이면 bn_top.
  * 같은 area 우선: 위 두 조건을 만족하는 범위에서 그 area 의 배너(jp_event_art.json by_area)를 먼저 쓴다.
  * 남으면 같은 CPK의 중립 판(spd_bn_list_dummy.png / spd_bn_top_dummy.png). 그 CPK 에 중립 판이 없으면
    표에 넣지 않는다(엉뚱한 배너를 그리느니 대체하지 않는다).

출력: build/frida/jp_icon_fallback.js (globalThis.__jpIconFallback = {missing: replacement})
deploy_jp_frida.py가 jp_event_menu.js보다 먼저 붙인다.

usage: python -I -X utf8 build/make_jp_icon_fallback.py
"""
import csv
import json
from collections import Counter, defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
MST = ROOT / 'build/out/jp_offline/engine/static/mst_decoded'
TOC = ROOT / 'build/out/seal_room/banner_files.tsv'
ART = ROOT / 'build/engine_overlay/jp_event_art.json'
OUT = ROOT / 'build/frida/jp_icon_fallback.js'

DEFAULT_CPK = 'spdungeon1.cpk'  # 중립 판(spd_bn_*_dummy.png)이 있는 CPK


def rows(name):
    with open(MST / name, encoding='utf-8') as fh:
        return [json.loads(line) for line in fh if line.strip()]


def kind_of(name):
    """'list' / 'top' / None — 이름에 붙은 배너 종류."""
    if 'bn_list' in name:
        return 'list'
    if 'bn_top' in name:
        return 'top'
    return None


NEUTRAL = {'list': 'spd_bn_list_dummy.png', 'top': 'spd_bn_top_dummy.png', None: 'spd_bn_list_dummy.png'}
NEUTRAL_ANY = 'spd_bn_dummy.png'

# 일판 자체 데이터가 정해 주는 대체(위 규칙보다 우선). 2026-11-20 사용자 확인.
#   spd_bn_list_00011.png = 던전 89921 「挑戦の間」(area 899 降臨の間 맨 끝 칸, 아이콘 8992101). 일판의 다른
#   「挑戦の間」 던전 9곳(90201~93301)은 아이콘 2110118 = spd_bn_top_00004.png(spdungeon1.cpk)를 목록 칸에 그대로 쓴다.
#   종류가 bn_top 이지만 일판 원본이 같은 목록에서 쓰는 그림이고, 이름 교체가 IconMstList::getFileName 단계에서
#   일어나므로(jp_ui_override.c exvkr_h_uiovr_icon_name) 로드 경로 문제는 없다.
JP_SAME = {'spd_bn_list_00011.png': 'spd_bn_top_00004.png'}


def main():
    cpk_of = defaultdict(set)
    with open(TOC, encoding='utf-8') as fh:
        for r in csv.DictReader(fh, delimiter='\t'):
            cpk_of[r['file']].add(r['cpk'])
    shipped = set(cpk_of)  # 이름 -> TOC(cpk 열)에 있는 CPK 집합
    by_cpk = defaultdict(set)
    for name, cpks in cpk_of.items():
        for c in cpks:
            by_cpk[c].add(name)

    art = json.loads(ART.read_text(encoding='utf-8'))
    by_area = art.get('by_area') or {}
    neutral = art.get('neutral') or 'spd_bn_list_dummy.png'
    assert neutral in shipped, neutral

    icons = {r['0HUPxDf1']: r['qtkvrS60'] for r in rows('F_ICON_MST.ndjson')}

    # 아이콘 id -> area, area -> 그 area 의 배너들이 실제로 들어 있는 CPK 투표
    icon_areas = {}
    area_votes = defaultdict(Counter)
    for name in ('F_DUNGEON_MST.ndjson', 'F_AREA_MST.ndjson'):
        for r in rows(name):
            icon, area = str(r.get('0HUPxDf1') or ''), str(r.get('uv60hgDW') or '')
            if icon and area:
                icon_areas.setdefault(icon, []).append(area)
                n = icons.get(icon)
                if n in shipped:
                    for c in cpk_of[n]:
                        area_votes[area][c] += 1
    for area, banner in by_area.items():
        if banner in shipped:
            for c in cpk_of[banner]:
                area_votes[area][c] += 1

    def expected_cpk(areas):
        votes = Counter()
        for a in areas:
            votes.update(area_votes.get(a, {}))
        return votes.most_common(1)[0][0] if votes else DEFAULT_CPK

    def neutral_in(cpk, kind):
        for n in (NEUTRAL[kind], NEUTRAL_ANY):
            if n in by_cpk.get(cpk, ()):
                return n
        return None

    table, stats = {}, Counter()
    skipped = Counter()
    for icon, name in sorted(icons.items(), key=lambda kv: int(kv[0]) if kv[0].isdigit() else 0):
        if not name.startswith('spd_') or name in shipped or name in table:
            continue
        if name in JP_SAME and JP_SAME[name] in shipped:
            table[name] = JP_SAME[name]
            stats['jp_same'] += 1
            continue
        areas = icon_areas.get(icon, [])
        cpk = expected_cpk(areas)
        kind = kind_of(name)
        pool = by_cpk.get(cpk, set())
        pick = next((by_area[a] for a in areas
                     if by_area.get(a) in pool and (kind is None or kind_of(by_area[a]) == kind)), None)
        if pick:
            table[name] = pick
            stats['area'] += 1
            continue
        sub = neutral_in(cpk, kind)
        if sub:
            table[name] = sub
            stats['neutral'] += 1
        else:
            skipped[cpk] += 1
    OUT.write_text(
        '// generated by build/make_jp_icon_fallback.py -- do not edit\n'
        '// JP-absent spd_ banner icon -> JP-shipped banner of the same CPK (same kind, same area first,\n'
        '// then the neutral plate of that CPK). No cross-CPK / cross-kind entries.\n'
        'globalThis.__jpIconFallback = ' + json.dumps(table, ensure_ascii=False, indent=0) + ';\n',
        encoding='utf-8')
    print('written %s: %d names (area banner %d, neutral %d, skipped no-neutral %d)'
          % (OUT.name, len(table), stats['area'], stats['neutral'], sum(skipped.values())))
    if skipped:
        print('  skipped by cpk:', dict(sorted(skipped.items())))
    for k in ('spd_bn_list_00011.png', 'spd_bn_list_FFBE.png', 'spd_bn_list_FFV.png'):
        print('  ', k, '->', table.get(k))


if __name__ == '__main__':
    main()
