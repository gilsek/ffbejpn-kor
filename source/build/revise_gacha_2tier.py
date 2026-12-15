#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""가챠 2단 분할표 2차 개정.

입력: build/gacha_2tier_splits.json (1차), build/engine_overlay/gacha_authored.json,
      build/engine_overlay/jp_unit_names_ko.json
출력: build/gacha_2tier_splits.json (덮어씀)

규칙 (사용자 피드백 2차):
1. 부모 전체 NV 0~1종 -> 분할하지 않고 direct_ids 로 이동.
2. 분할 부모 내부:
   - NV 0종(★5 전용) 자식은 부모당 최대 1개 "[클래식 ★5]" 통합 배너로 병합.
   - NV 1종 자식은 병합해 소멸 (NV 2종 이상 배너에 합류, 또는 NV1 자식끼리 합쳐 NV 2종+).
   - 부모 전체 NV 2~4종이면 모든 NV를 1개 핵심 배너에, 나머지 ★5를 1개 클래식 배너에 두는 2분할.
   - NV 1종 자식을 합칠 NV>=2 배너가 모두 NV 5종이면 NV 1종을 1개 이동해 4+2 로 재균형.
3. 각 자식에 rep_unit_id / rep_unit_name (첫 NV, 없으면 첫 ★5 - 기존 units 순서).
gacha_authored.json 은 수정하지 않는다.
실행: python -I -X utf8 build/revise_gacha_2tier.py
"""
import copy
import json
import sys
from collections import Counter
from pathlib import Path

BUILD = Path(__file__).resolve().parent
ROOT = BUILD.parent

MERGED_CLASSIC_NAMES = {
    '99100006': '주년 스토리 I · 클래식 ★5 통합',
    '99100011': '할로윈 클래식 ★5 통합',
    '99210007': 'FFVII · 클래식 ★5 통합',
}


def load(p):
    return json.loads((ROOT / p).read_text(encoding='utf-8'))


def main():
    splits = load('build/gacha_2tier_splits.json')
    authored = load('build/engine_overlay/gacha_authored.json')
    names = load('build/engine_overlay/jp_unit_names_ko.json')
    banners = {str(b['id']): b for b in authored['banners']}
    orig_parents = splits['parents']
    orig_direct = list(splits['direct_ids'])
    parent_ids = list(orig_parents) + orig_direct
    assert len(parent_ids) == 61 and len(set(parent_ids)) == 61, (len(parent_ids),)

    # 부모 풀 기준 rarity 맵 (61개 부모만)
    rar = {}
    core_by_parent = {}
    for pid in parent_ids:
        core = []
        for row in banners[pid]['pool']:
            rar.setdefault(row['unit_id'], int(row['rarity']))
            if int(row['rarity']) >= 5:
                core.append(row['unit_id'])
        core_by_parent[pid] = core

    def nv_count(units):
        return sum(1 for u in units if rar.get(u) == 7)

    # 규칙 1: 부모 전체 NV 0~1종 -> direct
    direct = list(orig_direct)
    moved = []
    parents = {}
    for pid, p in orig_parents.items():
        union = [u for c in p['children'] for u in c['units']]
        if nv_count(union) <= 1:
            direct.append(pid)
            moved.append((pid, p['parent_name'], nv_count(union), len(union)))
        else:
            parents[pid] = p
    print('direct 이동:', moved)
    print(f'direct {len(direct)}개, 분할 부모 {len(parents)}개')
    assert len(direct) == 18 and len(parents) == 43

    def finish(child):
        rep = next((u for u in child['units'] if rar.get(u) == 7), child['units'][0])
        child['rep_unit_id'] = rep
        child['rep_unit_name'] = names.get(rep, rep)
        return child

    new_parents = {}
    change_log = []
    for pid, p in parents.items():
        parent_name = p['parent_name']
        children = p['children']
        total_nv = nv_count([u for c in children for u in c['units']])
        out = []  # (원본 인덱스, child)
        if total_nv <= 4:
            nv_units = [u for c in children for u in c['units'] if rar.get(u) == 7]
            five_units = [u for c in children for u in c['units'] if rar.get(u) == 5]
            nv_id = next(c['id'] for c in children if nv_count(c['units']) > 0)
            classic_id = next((c['id'] for c in children if nv_count(c['units']) == 0),
                              next(c['id'] for c in children if c['id'] != nv_id))
            out.append((0, {'id': nv_id, 'name': f'{parent_name} · NV 핵심',
                            'units': nv_units}))
            if five_units:
                out.append((1, {'id': classic_id, 'name': f'{parent_name} · 클래식 ★5',
                                'units': five_units}))
            change_log.append(f'{pid} {parent_name}: NV {total_nv}종 2분할 '
                              f'(NV 핵심 {len(nv_units)}종 + 클래식 ★5 {len(five_units)}종)')
        else:
            indexed = list(enumerate(children))
            bases = {i: copy.deepcopy(c) for i, c in indexed if nv_count(c['units']) >= 2}
            nv1 = [(i, c) for i, c in indexed if nv_count(c['units']) == 1]
            nv0 = [(i, c) for i, c in indexed if nv_count(c['units']) == 0]
            if nv1:
                absorbable = [i for i, c in bases.items()
                              if nv_count(c['units']) + len(nv1) <= 5]
                if len(nv1) >= 2:
                    grp_units = [u for _, c in nv1 for u in c['units']]
                    bases[nv1[0][0]] = {'id': nv1[0][1]['id'],
                                        'name': f'{parent_name} · NV 컬렉션',
                                        'units': grp_units}
                    change_log.append(f'{pid}: NV1 자식 {len(nv1)}개 병합 '
                                      f'-> NV 컬렉션 (NV {nv_count(grp_units)}종)')
                elif absorbable:
                    i1, c1 = nv1[0]
                    prev = [i for i in absorbable if i < i1]
                    target = max(prev) if prev else min(absorbable)
                    bases[target]['units'].extend(c1['units'])
                    change_log.append(f'{pid}: NV1 자식 {c1["id"]}({c1["name"]}) -> '
                                      f'{bases[target]["id"]}에 합류')
                else:
                    # 합칠 배너가 모두 NV 5종: 가장 풍부한 배너에서 NV 1종 이동해 4+2 재균형
                    i1, c1 = nv1[0]
                    richest = max(bases, key=lambda i: nv_count(bases[i]['units']))
                    rich_units = bases[richest]['units']
                    move = next((u for u in rich_units
                                 if rar.get(u) == 7 and '피나' in names.get(u, '')
                                 and '2022' in names.get(u, '')), None)
                    if move is None:
                        move = [u for u in rich_units if rar.get(u) == 7][-1]
                    rich_units.remove(move)
                    promoted = copy.deepcopy(c1)
                    promoted['units'].append(move)
                    bases[i1] = promoted
                    change_log.append(f'{pid}: NV1 자식 {c1["id"]}에 {move}'
                                      f'({names.get(move)}) 이동해 4+2 재균형')
            for i, c in bases.items():
                out.append((i, c))
            if nv0:
                if len(nv0) == 1:
                    out.append((nv0[0][0], copy.deepcopy(nv0[0][1])))
                else:
                    merged = {'id': nv0[0][1]['id'],
                              'name': MERGED_CLASSIC_NAMES.get(
                                  pid, f'{parent_name} · 클래식 ★5 통합'),
                              'units': [u for _, c in nv0 for u in c['units']]}
                    out.append((nv0[0][0], merged))
                    change_log.append(f'{pid}: NV0 자식 {len(nv0)}개 -> {merged["name"]} '
                                      f'({merged["id"]}, {len(merged["units"])}종)')
        out.sort(key=lambda t: t[0])
        new_parents[pid] = {
            'parent_name': parent_name,
            'tab_group': p['tab_group'],
            'children': [finish(c) for _, c in out],
        }

    # 무결성 검증
    errors = []
    all_child_ids = []
    dist = Counter()
    total_children = 0
    total_core = 0
    for pid, p in new_parents.items():
        union = [u for c in p['children'] for u in c['units']]
        if set(union) != set(core_by_parent[pid]) or len(union) != len(set(union)):
            errors.append(f'{pid} 합집합 불일치 누락={sorted(set(core_by_parent[pid])-set(union))} '
                          f'초과={sorted(set(union)-set(core_by_parent[pid]))} 중복={len(union)-len(set(union))}')
        names_in = [c['name'] for c in p['children']]
        if len(names_in) != len(set(names_in)):
            errors.append(f'{pid} 자식 이름 중복')
        nv0c = 0
        for c in p['children']:
            n = nv_count(c['units'])
            dist[n] += 1
            total_children += 1
            total_core += len(c['units'])
            all_child_ids.append(c['id'])
            if n == 0:
                nv0c += 1
            if not (n == 0 or 2 <= n <= 5):
                errors.append(f'{pid} {c["id"]} NV {n}종 위반')
            if c.get('rep_unit_id') not in c['units'] or not c.get('rep_unit_name'):
                errors.append(f'{pid} {c["id"]} rep 누락')
        if nv0c > 1:
            errors.append(f'{pid} NV0 자식 {nv0c}개 > 1')
    if len(all_child_ids) != len(set(all_child_ids)):
        errors.append('자식 ID 중복')
    if errors:
        for e in errors:
            print('ERROR:', e)
        sys.exit(1)

    meta = {
        'total_parents': 61,
        'direct_count': len(direct),
        'split_parent_count': len(new_parents),
        'total_children': total_children,
        'total_split_core_units': total_core,
        'nv_distribution': {str(k): dist[k] for k in sorted(dist)},
        'note': ('Phase 2 step 2 revision. 부모 NV 0~1종은 direct, 분할 부모 NV0 자식은 '
                 '부모당 최대 1개 클래식 ★5로 병합, NV1 자식은 전원 병합(NV 2~5종 배너만 유지). '
                 'rep_unit은 각 자식 units 순서상 첫 NV(없으면 첫 ★5). '
                 'gacha_authored.json not modified.'),
    }
    result = {'_meta': meta, 'direct_ids': direct, 'parents': new_parents}
    text = json.dumps(result, ensure_ascii=False, indent=1) + '\n'
    (BUILD / 'gacha_2tier_splits.json').write_text(text, encoding='utf-8')
    print('\n'.join(change_log))
    print(f'\nOK: 자식 {total_children}개, 코어 {total_core}종, NV 분포 {dict(sorted(dist.items()))}')
    print(f'direct {len(direct)}개, 분할 부모 {len(new_parents)}개, 무결성 100% 통과')


if __name__ == '__main__':
    main()
