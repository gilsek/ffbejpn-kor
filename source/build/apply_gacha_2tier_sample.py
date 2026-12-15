#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Phase 1 샘플 2단 가챠 데이터 적용 스크립트 (idempotent).

build/engine_overlay/gacha_authored.json 에 샘플 3개 그룹(부모 99100001/99210007/
99920012, 자식 16개)을 추가하고, 특수 배너 99200000/99100014 에 special_slot 을
표시한다. 재실행해도 결과가 동일하다(기존 자식 배너는 제거 후 재생성).

자식 규칙:
  - cost, secondary_offer, ticket_group_id, tab_group, season, schedule 은 부모 상속
  - pool/banner_pool 의 ★3·★4 공용 유닛은 부모 그대로, NV·★5 는 지정 유닛만
    포함하되 부모 NV·★5 총 비중을 보존하도록 재정규화(_split_pool)
  - parent_id, tier=2, preview_units(=지정 NV·★5), detail_id=자식 id
  - art 는 부모 art 기본 상속. 부모 제목으로 기존 아트 선택기
    (make_jp_season_banners.build_art_selector)가 jp_gacha_art.json 에서
    공식 CPK 아트를 찾으면(기본값 폴백이 아니면) 그 아트를 우선 매핑
부모 배너에는 tier=1, has_children=true 를 표시한다.
"""
import copy
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
AUTHORED = ROOT / 'build/engine_overlay/gacha_authored.json'
ART_INDEX = ROOT / 'build/jp_gacha_art.json'

SPECIAL_IDS = ('99200000', '99100014')

SAMPLE_GROUPS = [
    ('99100001', [
        ('99500101', '1st 시즌 - 각성과 베리어스',
         [100046507, 100000315, 100007705, 100008005, 100008205]),
        ('99500102', '1st 시즌 - 졸다드·그랑셸트 기사단',
         [401016607, 100006105, 100013305, 100015805, 100009105]),
        ('99500103', '1st 시즌 - 라피스의 모험가들 I',
         [100005905, 401003505, 100006805, 100008605]),
        ('99500104', '1st 시즌 - 라피스의 모험가들 II',
         [401020607, 100005805, 100007505, 100010405]),
    ]),
    ('99210007', [
        ('99500701', 'FFVII - 별을 순회하는 여정 I',
         [207003407, 207003607, 207004107, 207003707, 207003507]),
        ('99500702', 'FFVII - 별을 순회하는 여정 II',
         [207003907, 207003807, 207004007, 207002407]),
        ('99500703', 'FFVII REMAKE - 아발란치 I',
         [207002007, 207002207, 207002307, 207003207, 207003107]),
        ('99500704', 'FFVII REMAKE - 유피·동료들',
         [207001507, 207002907, 207003007, 207001405, 207002505]),
        ('99500705', 'FFVII REMAKE - 신라 & 바레트',
         [207002105, 207001205, 207001305, 207001105]),
        ('99500706', 'FFVII: ADVENT CHILDREN',
         [207001605, 207001705, 207001805, 207000105, 207001005]),
        ('99500707', 'FFVII - 오리지널 클래식',
         [207000305, 207000405, 207000505, 207000605, 207000805]),
    ]),
    ('99920012', [
        ('99501201', '성검전설 2',
         [304000607, 304000707, 304000807, 304000105, 304000405]),
        ('99501202', '성검전설 3 - NV & 클래스 체인지',
         [312001007, 401012407, 312000705, 312000805, 312000905]),
        ('99501203', '성검전설 3 - 클래식',
         [312000105, 312000205, 312000305, 312000505, 312000605]),
        ('99501204', '성검전설 LoM',
         [342000107, 342000207, 342000307, 342000407]),
        ('99501205', '성검전설 VoM & 외전',
         [352000107, 352000207, 311000105]),
    ]),
]

CHILD_IDS = {cid for _, kids in SAMPLE_GROUPS for cid, _, _ in kids}
PARENT_IDS = {pid for pid, _ in SAMPLE_GROUPS}


def _is_core(row):
    return int(row.get('rarity') or 0) >= 5


def _split_pool(parent_rows, unit_set):
    """부모 풀을 [지정 NV·★5(재정규화)] + [★3·★4 공용(부모 그대로)] 로.

    자식 NV·★5 총 비중(parent_r7 + parent_r5)을 부모와 같게 맞춘다.
    r7·r5 둘 다 있으면 등급별로 parent_r7/len(child_r7), parent_r5/len(child_r5)로
    균등 분배하고, 한 등급만 있으면 parent_hi/len(child_hi)로 분배한다.
    ★3·★4는 부모 그대로라 전체 합은 부모 전체 합(1.0)과 일치한다.
    """
    parent_r7 = sum(float(r.get('rate') or 0) for r in parent_rows
                    if int(r.get('rarity') or 0) == 7)
    parent_r5 = sum(float(r.get('rate') or 0) for r in parent_rows
                    if int(r.get('rarity') or 0) == 5)
    parent_hi = parent_r7 + parent_r5
    core = [copy.deepcopy(r) for r in parent_rows
            if _is_core(r) and str(r.get('unit_id')) in unit_set]
    child_r7 = [r for r in core if int(r.get('rarity') or 0) == 7]
    child_r5 = [r for r in core if int(r.get('rarity') or 0) == 5]
    if child_r7 and child_r5 and parent_r7 > 0 and parent_r5 > 0:
        rate7 = parent_r7 / len(child_r7)
        rate5 = parent_r5 / len(child_r5)
        for r in child_r7:
            r['rate'] = rate7
        for r in child_r5:
            r['rate'] = rate5
    elif core and parent_hi > 0:
        rate = parent_hi / len(core)
        for r in core:
            r['rate'] = rate
    common = [copy.deepcopy(r) for r in parent_rows if not _is_core(r)]
    return core + common


def _official_art(parent, art_index):
    """부모 제목으로 기존 선택기가 공식 CPK 아트를 찾으면 그 art, 아니면 None."""
    if not art_index:
        return None
    try:
        sys.path.insert(0, str(ROOT / 'build'))
        import make_jp_season_banners as msb
        top, detail, used_default = msb.build_art_selector(art_index)(
            str(parent.get('name') or ''))
    except Exception:
        return None
    if used_default:
        return None
    art = copy.deepcopy(parent.get('art') or {})
    art['banner'] = top
    art['detail_banner'] = detail
    return art


def build_child(parent, cid, name, units, art_index):
    unit_set = {str(u) for u in units}
    child = copy.deepcopy(parent)
    child.pop('has_children', None)
    child.pop('special_slot', None)
    child['id'] = cid
    child['detail_id'] = cid
    child['name'] = name
    child['pool'] = _split_pool(parent.get('pool') or [], unit_set)
    if isinstance(parent.get('banner_pool'), list):
        child['banner_pool'] = _split_pool(parent['banner_pool'], unit_set)
    child['preview_units'] = [str(u) for u in units]
    child['parent_id'] = str(parent['id'])
    child['tier'] = 2
    official = _official_art(parent, art_index)
    if official is not None:
        child['art'] = official
    return child


def validate_group(parent, specs):
    parent_core = {str(r['unit_id']) for r in parent.get('pool') or [] if _is_core(r)}
    seen = []
    for cid, _name, units in specs:
        if not 3 <= len(units) <= 5:
            raise ValueError(f'{cid}: NV·★5 {len(units)}종 (3-5종 필요)')
        seen.extend(str(u) for u in units)
    if len(seen) != len(set(seen)):
        raise ValueError(f'부모 {parent["id"]}: 자식 간 유닛 중복')
    if set(seen) != parent_core:
        raise ValueError(
            f'부모 {parent["id"]}: NV·★5 분할 불일치 '
            f'누락={sorted(parent_core - set(seen))} 초과={sorted(set(seen) - parent_core)}')


def apply(data, art_index=None):
    banners = data['banners']
    # idempotent: 기존 자식(같은 id 또는 같은 부모의 tier=2) 제거
    banners[:] = [b for b in banners
                  if str(b.get('id')) not in CHILD_IDS
                  and not (str(b.get('parent_id') or '') in PARENT_IDS
                           and b.get('tier') == 2)]
    by_id = {str(b.get('id')): b for b in banners}
    for sid in SPECIAL_IDS:
        if sid not in by_id:
            raise ValueError(f'특수 배너 없음: {sid}')
        by_id[sid]['special_slot'] = True
    children = []
    for pid, specs in SAMPLE_GROUPS:
        parent = by_id.get(pid)
        if parent is None:
            raise ValueError(f'부모 배너 없음: {pid}')
        validate_group(parent, specs)
        parent.pop('parent_id', None)
        parent['tier'] = 1
        parent['has_children'] = True
        for cid, name, units in specs:
            children.append(build_child(parent, cid, name, units, art_index))
    banners.extend(children)
    return children


def main():
    data = json.loads(AUTHORED.read_text(encoding='utf-8'))
    art_index = None
    if ART_INDEX.is_file():
        art_index = json.loads(ART_INDEX.read_text(encoding='utf-8'))
    children = apply(data, art_index)
    # 기존 파일과 동일 포맷(indent=1, ensure_ascii=False, 끝 개행 없음)
    text = json.dumps(data, ensure_ascii=False, indent=1)
    AUTHORED.write_bytes(text.encode('utf-8'))
    print(f'done: banners={len(data["banners"])} children={len(children)}')
    for child in children:
        n_core = sum(1 for r in child['pool'] if _is_core(r))
        print(f'  {child["id"]} parent={child["parent_id"]} '
              f'core={n_core} pool={len(child["pool"])} art={child["art"].get("banner")}')


if __name__ == '__main__':
    main()

