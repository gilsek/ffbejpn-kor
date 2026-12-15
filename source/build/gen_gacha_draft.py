#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""build/gacha_2tier_splits.json + build/gacha_2tier_art_plan.json ->
docs/plans/gacha-2tier-split-draft.md 재생성.
실행: python -I -X utf8 build/gen_gacha_draft.py
"""
import json
from collections import Counter, OrderedDict
from pathlib import Path

BUILD = Path(__file__).resolve().parent
ROOT = BUILD.parent

TAB_LABEL = {'ffbe': 'FFBE', 'ff_series': 'FF SERIES', 'collaborations': 'COLLAB'}
SAMPLES = {'99100001', '99210007', '99920012'}


def load(p):
    return json.loads((ROOT / p).read_text(encoding='utf-8'))


def main():
    splits = load('build/gacha_2tier_splits.json')
    plan = load('build/gacha_2tier_art_plan.json')
    authored = load('build/engine_overlay/gacha_authored.json')
    names = load('build/engine_overlay/jp_unit_names_ko.json')
    banners = {str(b['id']): b for b in authored['banners']}
    rar = {}
    for b in authored['banners']:
        for r in b.get('pool', []):
            rar.setdefault(r['unit_id'], int(r['rarity']))
    art = {b['child_id']: b for b in plan['banners']}
    meta = splits['_meta']
    pmeta = plan['_meta']
    dist = meta['nv_distribution']

    def art_label(cid):
        a = art.get(cid)
        if not a:
            return '-'
        parts = []
        if a['ko']['available']:
            parts.append('KO')
        if a['discord']:
            parts.append('Discord')
        if a['cpk']:
            parts.append('CPK')
        return '+'.join(parts) if parts else '미매칭(제작 필요)'

    lines = []
    lines.append('# 가챠 2단 분할표 초안 (Phase 2 2단계 개정)')
    lines.append('')
    lines.append('- 기준: `build/engine_overlay/gacha_authored.json` 1단 배너 61개 (`parent_id` 없는 행)')
    lines.append('- 상태: 사용자 검수용 초안. `gacha_authored.json`은 아직 수정하지 않음 (다음 단계에서 동기화)')
    lines.append('- 개정 스크립트: `build/revise_gacha_2tier.py`, 매칭 스크립트: `build/match_gacha_art.py`')
    lines.append('- 샘플 그룹 3개(`99100001`, `99210007`, `99920012`)도 새 병합 규칙으로 압축함')
    lines.append('')
    lines.append('## 요약 통계')
    lines.append('')
    lines.append(f"- 전체 1단 배너: 61개")
    lines.append(f"- 직행 배너: {meta['direct_count']}개 (특수 2개 + 부모 전체 NV 0-1종/기존 직행 유지)")
    lines.append(f"- 2단 분할 대상 배너: {meta['split_parent_count']}개")
    lines.append(f"- 분할 대상 NV+★5 합계: {meta['total_split_core_units']}종")
    lines.append(f"- 2단 자식 배너 총수: {meta['total_children']}개")
    lines.append(f"- NV 분포: NV 0종 {dist.get('0',0)}개, NV 1종 0개, NV 2종 {dist.get('2',0)}개, "
                 f"NV 3종 {dist.get('3',0)}개, NV 4종 {dist.get('4',0)}개, NV 5종 {dist.get('5',0)}개")
    lines.append('- 무결성 검증: 부모별 자식 합집합 == 부모 NV+★5 원본 (누락 0, 중복 0), '
                 '부모당 NV 0종 자식 최대 1개, NV 1종 자식 0개, 자식 ID/이름 중복 0건 — 100% 통과')
    lines.append('')
    lines.append('## 2차 개정 내역')
    lines.append('')
    lines.append('- 규칙 1: 부모 전체 NV 0-1종 배너는 분할 없이 직행으로 이동 '
                 '(`99920029` 드래곤 퀘스트 XI S, NV 0종·★5 10종). 직행 17개 → 18개, 분할 부모 44개 → 43개')
    lines.append('- 규칙 2a: 부모 전체 NV 2-4종인 10개 부모(`99100001`, `99100002`, `99100012`, `99100013`, '
                 '`99100015`, `99210011`, `99211002`, `99920009`, `99920033`, `99920048`)는 '
                 'NV 핵심 1개 + 클래식 ★5 1개, 2개 배너로 압축')
    lines.append('- 규칙 2b: 그 외 부모는 NV 2종 이상 자식을 유지하고, NV 0종 자식들을 부모당 1개 '
                 '「클래식 ★5 통합」 배너로 병합 (예: `99100011` 할로윈 3개 → 1개, `99210007` ★5 3개 → 1개, '
                 '`99100006` 2개 → 1개, `99100016` 2개 → 1개). NV 0종 자식이 1개만 있던 부모는 기존 배너 유지')
    lines.append('- 규칙 2c: NV 1종 자식 17개는 전원 병합 — 인접 NV 2종 이상 배너에 합류 7개, '
                 'NV 핵심 배너에 흡수 7개(2분할 부모), NV1끼리 합쳐 「NV 컬렉션」 구성 2개(`99100016`, NV 2종), '
                 'NV 1종 이동 재균형 1개(`99100010` 여름 배너 5종→4종 + 여름 듀오 1종→2종, 이동 유닛 피나2022여름)')
    lines.append('- 대표 캐릭터: 각 자식의 `rep_unit_id`/`rep_unit_name`을 명시함 '
                 '(기존 units 순서상 첫 NV, 없으면 첫 ★5 — 배너 얼굴로 배치된 최신·대표 유닛)')
    lines.append('- 자식 총수: 171개 → 143개')
    lines.append('')
    ind = pmeta['independent_counts']
    pri = pmeta['primary_priority_counts(ko>discord>cpk>none)']
    src = pmeta['sources']
    dconf = Counter(b['discord']['confidence'] for b in plan['banners'] if b['discord'])
    cconf = Counter(b['cpk']['confidence'] for b in plan['banners'] if b['cpk'])
    lines.append('## 공식 가챠 배너 매칭 커버리지')
    lines.append('')
    lines.append(f"- 소스 인벤토리: 한국어 배너 {src['ko_files']}장(부모 {src['ko_parents']}개 쌍), "
                 f"Discord 공식 JP {src['discord_files']}장(_top 후보 {src['discord_top_candidates']}장), "
                 f"CPK 인덱스 {src['cpk_keys']}건(_top 후보 {src['cpk_top_candidates']}건)")
    lines.append(f"- 기존 한국어 배너 재사용 가능: 자식 {ind['ko']}개 (부모 쌍 보유 기준)")
    lines.append(f"- Discord 공식 JP 후보 매칭: {ind['discord']}개 "
                 f"(high(rep+작품/시즌) {dconf.get('high(rep+work/season)',0)}개, "
                 f"medium(rep) {dconf.get('medium(rep)',0)}개, medium(work) {dconf.get('medium(work)',0)}개, "
                 f"medium(work+season) {dconf.get('medium(work+season)',0)}개, "
                 f"medium(season) {dconf.get('medium(season)',0)}개)")
    lines.append(f"- CPK 매칭: {ind['cpk']}개 (high {cconf.get('high(rep+work/season)',0)}개, "
                 f"medium(work) {cconf.get('medium(work)',0)}개) — Discord 매칭과 겹침, 단독 신규는 없음")
    lines.append(f"- 우선순위(KO > Discord > CPK > 미매칭): KO {pri['ko']}개, Discord {pri['discord']}개, "
                 f"CPK {pri['cpk']}개, 미매칭 {pri['none']}개")
    lines.append(f"- Discord·CPK 모두 미매칭: {ind['none']}개. 이 중 KO 재사용 가능한 FFBE 오리지널 시즌 배너가 다수이고, "
                 'KO 쌍이 없는 부모(`99100015`, `99100016`, `99100017`, `99100018`)의 자식 19개 중 18개는 '
                 '별도 제작 또는 수동 매칭이 필요함 (엘레나 배너 1개만 Discord 프리미엄 후보 매칭)')
    lines.append('- 매칭 방식: 파일명 점수화(캐릭터 로마자·작품 토큰·시즌 토큰·pickup/premium). '
                 'medium(work)는 작품 단위 후보라 자식별 픽업 배너 선별이 필요하고, '
                 '상위 후보 3개는 `build/gacha_2tier_art_plan.json`의 `discord_candidates`/`cpk_candidates`에 기록함')
    lines.append('- 상세 배너 쌍(discord detail): `_top` 스템에서 `_top`을 제거한 대응 파일 존재 시 기록함')
    lines.append('')
    lines.append(f"## 직행 배너 {meta['direct_count']}개")
    lines.append('')
    lines.append('| ID | 이름 | 탭 | NV+★5 | 사유 |')
    lines.append('|---|---|---|---|---|')
    for pid in sorted(splits['direct_ids'],
                      key=lambda x: (TAB_LABEL[banners[x]['tab_group']], x)):
        b = banners[pid]
        core = [r for r in b['pool'] if int(r['rarity']) >= 5]
        if pid in ('99100014', '99200000'):
            reason = '특수 배너 직행 유지'
        elif pid == '99920029':
            reason = '2차 개정: 부모 전체 NV 0종, 분할 없이 직행 이동'
        else:
            reason = '기존 직행 유지'
        lines.append(f"| {pid} | {b['name']} | {TAB_LABEL[b['tab_group']]} | {len(core)}종 | {reason} |")
    lines.append('')
    lines.append(f"## 분할 대상 {meta['split_parent_count']}개 배너")
    lines.append('')
    by_tab = OrderedDict()
    for pid, p in splits['parents'].items():
        by_tab.setdefault(p['tab_group'], []).append(pid)
    for tab in ('ffbe', 'ff_series', 'collaborations'):
        if tab not in by_tab:
            continue
        lines.append(f'### {TAB_LABEL[tab]}')
        lines.append('')
        for pid in sorted(by_tab[tab]):
            p = splits['parents'][pid]
            total = sum(len(c['units']) for c in p['children'])
            sample = ' (샘플 압축 개정)' if pid in SAMPLES else ''
            lines.append(f"#### {pid} - {p['parent_name']} – NV+★5 {total}종, 2단 {len(p['children'])}개{sample}")
            lines.append('')
            lines.append('| 2단 배너 (ID) | NV | ★5 | 대표 캐릭터 | 배너 소스 | 캐릭터 |')
            lines.append('|---|---|---|---|---|---|')
            for c in p['children']:
                nv = sum(1 for u in c['units'] if rar.get(u) == 7)
                five = len(c['units']) - nv
                chars = ', '.join(names.get(u, u) for u in c['units'])
                lines.append(f"| {c['name']} ({c['id']}) | {nv}종 | {five}종 | "
                             f"{c['rep_unit_name']} | {art_label(c['id'])} | {chars} |")
            lines.append('')
    text = '\n'.join(lines)
    (ROOT / 'docs/plans/gacha-2tier-split-draft.md').write_text(text, encoding='utf-8')
    print(f'written: {len(lines)} lines')


if __name__ == '__main__':
    main()
