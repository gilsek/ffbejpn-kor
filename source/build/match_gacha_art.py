#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""2단 자식 배너 공식 가챠 배너 매칭 인벤토리.

소스 3곳:
1. translations/banners-ko/gacha_ko/  ({parent_id}_list/detail.png 한국어화)
2. inputs/discord/.../gacha/          (공식 JP 원본, 파일명-해시.png)
3. build/jp_gacha_art.json            (CPK 내장 *_top 키)

매칭: 대표 캐릭터 로마자 + 작품 토큰 + 시즌 토큰 파일명 점수화.
rep+work/season 이면 확정급(high), rep 단독 또는 work+season 픽업이면 후보(medium).
출력: build/gacha_2tier_art_plan.json
실행: python -I -X utf8 build/match_gacha_art.py
"""
import json
import re
from pathlib import Path

BUILD = Path(__file__).resolve().parent
ROOT = BUILD.parent

# 대표 캐릭터명 부분문자열 -> 파일명 로마자 토큰
ROMAJI = [
    ('피나', ['fina']), ('레겐', ['reagan', 'reagen']), ('엑스타', ['extar']),
    ('파이사리스', ['physalis']), ('클레오메', ['cleome']), ('레인', ['rain']),
    ('타이바스', ['taivas']), ('툴리엔', ['tullien']), ('칼', ['kale']),
    ('스네프링가', ['sphenx', 'sphen']), ('라스웰', ['lasswell']),
    ('데이지', ['daisy']), ('솔', ['sol']), ('로카', ['roka', 'loca']),
    ('류스', ['lucius']), ('니콜', ['nichol']), ('올리브', ['olive']),
    ('샤를로트', ['charlotte']), ('아야카', ['ayaka']), ('이바라', ['ibara']),
    ('골든 라이저', ['golden']), ('레지나', ['regina']), ('블라드', ['vlad']),
    ('챠우', ['chow']), ('링', ['ling']), ('에스더', ['esther']),
    ('프레이비아', ['fryevia']), ('노피', ['noppy']), ('치즈루', ['chizuru']),
    ('멜파지', ['melpazch']), ('자이러스', ['zyrus']), ('엘레나', ['elena']),
    ('스카이', ['sky']), ('리히트', ['licht']), ('올리베라', ['olivera']),
    ('펀더멘털', ['fundamental']), ('애디슨 레이', ['addison']),
    ('아리아나', ['ariana']), ('효우', ['hyoh']), ('네일리카', ['nelika']),
    ('프리오닐', ['firion']), ('마리아', ['maria']), ('파라메키아 황제', ['emperor']),
    ('어니언 나이트', ['onion']), ('루네스', ['luneth']), ('세실', ['cecil']),
    ('카인', ['kain']), ('리디아', ['rydia']), ('골베자', ['golbez']),
    ('파롬', ['palom']), ('버츠', ['bartz']), ('파리스', ['faris']),
    ('도르간', ['dorgan']), ('길가메시', ['gilgamesh']), ('티나', ['tina', 'terra']),
    ('에드가', ['edgar']), ('로크', ['locke']), ('클라우드', ['cloud']),
    ('에어리스', ['aerith']), ('바레트', ['barret']), ('스퀄', ['squall']),
    ('리노아', ['rinoa']), ('키스티스', ['quistis']), ('라그나', ['laguna']),
    ('지탄', ['zidane']), ('비비', ['vivi']), ('대거', ['dagger']),
    ('쿠쟈', ['kuja']), ('유우나', ['yuna']), ('틸다', ['tidus']),
    ('아론', ['auron']), ('루루', ['lulu']), ('젝트', ['jecht', 'jekt']),
    ('샨토토', ['shantotto']), ('반', ['vaan']), ('아셰', ['ashe']),
    ('가브라스', ['gabranth']), ('라이트닝', ['lightning']), ('스노우', ['snow']),
    ('바닐라', ['vanille']), ('오펀', ['orphan']), ('녹티스', ['noctis']),
    ('아덴', ['ardyn']), ('루나프레나', ['lunafreya']), ('글라디올러스', ['gladiolus']),
    ('프롬프토', ['prompto']), ('람자', ['ramza']), ('에이스', ['ace']),
    ('듀스', ['deuce']), ('쿠라사메', ['kurasame']), ('몬트', ['mont']),
    ('비네라', ['vinera']), ('제이단', ['jayden']), ('알베르트', ['albert']),
    ('란디', ['randi']), ('호크아이', ['hawkeye']), ('리스', ['riesz']),
    ('루리', ['ruri', 'looloo']), ('발', ['val']), ('페이', ['fei']),
    ('시탄', ['citan']), ('이드', ['id']), ('엘릭', ['elric']),
    ('브래들리', ['bradley']), ('스카', ['scar']), ('소라', ['sora']),
    ('제아노트', ['xehanort']), ('다이', ['dai']), ('크로코다인', ['crocodine']),
    ('라하르트', ['lahart']), ('아야 브레아', ['aya']), ('아루스', ['arus']),
    ('아란', ['alan']), ('클로드', ['claude']), ('레나', ['rena']),
    ('카이토', ['kaito']), ('요시키리', ['yoshikiri']), ('모르가나', ['morgana']),
    ('에이단', ['aidan']), ('마이라', ['myra']), ('베릴', ['beryl']),
    ('지안', ['gian']), ('크레스닉', ['kresnik']), ('이그니', ['igni']),
]

WORK_TOKENS = {
    '99210002': ['ff2'], '99210003': ['ff3'], '99210004': ['ff4'],
    '99210005': ['ff5'], '99210006': ['ff6'], '99210007': ['ff7'],
    '99210008': ['ff8'], '99210009': ['ff9'], '99210010': ['ff10'],
    '99210011': ['ff11'], '99210012': ['ff12'], '99210013': ['ff13'],
    '99210015': ['ff15'], '99211002': ['fft', 'tactics'],
    '99211003': ['ff0', 'type0', 'zero'], '99211010': ['wotv', 'warsofthevisions'],
    '99920008': ['saga', 'romancingsaga', 'rs3', 'imperialsaga'],
    '99920009': ['ariana', 'katy', 'popstar', 'artist'],
    '99920012': ['seiken', 'mana', 'lom', 'trialsof'],
    '99920024': ['xenogears', 'xeno', 'gears'],
    '99920032': ['fullmetal', 'fma', 'hagane', 'alchemist'],
    '99920033': ['kh3', 'kingdomhearts', 'kh'],
    '99920037': ['dai', 'dragonquest', 'dq'],
    '99920038': ['chrono', 'octopath', 'parasite'],
    '99920039': ['roto', 'dragonquest', 'dq'],
    '99920048': ['starocean', 'so2', 'so3'],
}
FF_ROMAN = {'ff1': ['ff1'], 'ffi': ['ff1'], 'ffii': ['ff2'], 'ffiii': ['ff3'],
            'ffiv': ['ff4'], 'ffv': ['ff5'], 'ffvi': ['ff6'], 'ffvii': ['ff7'],
            'ffviii': ['ff8'], 'ffix': ['ff9'], 'ffx': ['ff10'],
            'ffxi': ['ff11'], 'ffxii': ['ff12'], 'ffxiii': ['ff13'],
            'ff7r': ['ff7r', 'ff7'], 'ffbe': ['ffbe']}
SEASON = [('여름', ['summer']), ('할로윈', ['halloween']),
          ('크리스마스', ['christmas', 'xmas']), ('겨울', ['winter']),
          ('설날', ['newyear', 'lunar']), ('발렌타인', ['valentine']),
          ('봄', ['spring']), ('탕후루', ['tanghulu'])]
PENALTY = ['exchange', 'stepup', 'ticket', 'raid', 'mission', 'login',
           'daily', 'free', 'box', 'campaign', 'token']


def has_token(base, tok):
    if len(tok) <= 4:
        return re.search(r'(?<![a-z])' + re.escape(tok) + r'(?![a-z])', base) is not None
    return tok in base


def score(base, rep_toks, work_toks, season_toks):
    rep = any(has_token(base, t) for t in rep_toks)
    work = any(has_token(base, t) for t in work_toks)
    season = any(has_token(base, t) for t in season_toks)
    s = (100 if rep else 0) + (40 if work else 0) + (25 if season else 0)
    if 'pickup' in base:
        s += 15
    if 'premium' in base:
        s += 10
    if '11ren' in base:
        s += 5
    for p in PENALTY:
        if p in base:
            s -= 25
    # 목록용 _top 우선, _top_last 감점
    if '_top_last' in base:
        s -= 8
    elif '_top' in base:
        s += 5
    return s, rep, work, season


def match(cands, rep_toks, work_toks, season_toks):
    """cands: [(display_name, base_lower, top_stem)] -> accepted dict or None + top3"""
    scored = []
    for disp, base, stem in cands:
        s, rep, work, season = score(base, rep_toks, work_toks, season_toks)
        scored.append((s, rep, work, season, disp, stem))
    scored.sort(key=lambda t: (-t[0], t[5]))
    accepted = None
    s, rep, work, season, disp, stem = scored[0]
    base = disp.lower()
    distinctive = work and not (base.find('ffbe') >= 0 and 'pickup' in base and not season and not rep)
    if rep and s >= 110:
        conf = 'high(rep+work/season)' if (work or season) else 'medium(rep)'
        accepted = (disp, stem, s, conf)
    elif (not rep) and distinctive and 'pickup' in base and s >= 60:
        accepted = (disp, stem, s, 'medium(work)' if not season else 'medium(work+season)')
    elif (not rep) and season and 'pickup' in base and s >= 45:
        accepted = (disp, stem, s, 'medium(season)')
    top3 = [{'file': d, 'score': s, 'rep': r, 'work': w, 'season': se}
            for s, r, w, se, d, _ in scored[:3]]
    return accepted, top3


def main():
    splits = json.loads((BUILD / 'gacha_2tier_splits.json').read_text(encoding='utf-8'))
    authored = json.loads((BUILD / 'engine_overlay/gacha_authored.json').read_text(encoding='utf-8'))
    rar = {}
    for b in authored['banners']:
        for row in b.get('pool', []):
            rar.setdefault(row['unit_id'], int(row['rarity']))

    # 소스 1: KO
    ko_dir = ROOT / 'translations/banners-ko/gacha_ko'
    ko_files = {f.name for f in ko_dir.glob('*')} if ko_dir.exists() else set()
    ko_parents = sorted({n.split('_')[0] for n in ko_files if n.endswith('_list.png')})

    # 소스 2: Discord
    gacha_dirs = [p for p in (ROOT / 'inputs/discord').rglob('gacha') if p.is_dir()]
    discord_dir = sorted(gacha_dirs, key=lambda p: -len(str(p)))[0]
    discord_files = sorted(f.name for f in discord_dir.glob('*.png'))
    def disc_stem(fn):
        s = fn[:-4] if fn.endswith('.png') else fn
        return re.sub(r'-[0-9a-f]{16}$', '', s)

    disc_by_stem = {}
    discord_cands = []
    for fn in discord_files:
        stem = disc_stem(fn)
        disc_by_stem[stem] = fn
        if '_top' in stem:
            discord_cands.append((fn, stem.lower(), stem))

    def detail_of_top(stem, by_stem):
        cands = []
        if stem.endswith('_top_last'):
            cands.append(stem[:-9])
        if stem.endswith('_top'):
            cands.append(stem[:-4])
        for cand in cands:
            if cand in by_stem:
                return by_stem[cand]
        return None

    # 소스 3: CPK
    cpk = json.loads((BUILD / 'jp_gacha_art.json').read_text(encoding='utf-8'))
    cpk_keys = sorted(cpk)
    cpk_by_stem = {}
    for k in cpk_keys:
        cpk_by_stem[Path(k).stem] = k
    cpk_cands = [(k, k.lower(), Path(k).stem) for k in cpk_keys if '_top' in k]

    def cpk_detail(top):
        stem = Path(top).stem
        cands = []
        if stem.endswith('_top_last'):
            cands.append(stem[:-9])
        if stem.endswith('_top'):
            cands.append(stem[:-4])
        for cand in cands:
            if cand in cpk_by_stem:
                return cpk_by_stem[cand]
        return None

    banners_out = []
    counts = {'ko': 0, 'discord': 0, 'cpk': 0, 'discord_or_cpk': 0, 'none': 0}
    primary_counts = {'ko': 0, 'discord': 0, 'cpk': 0, 'none': 0}
    for pid, p in splits['parents'].items():
        list_f, detail_f = f'{pid}_list.png', f'{pid}_detail.png'
        ko_ok = list_f in ko_files and detail_f in ko_files
        work_base = list(WORK_TOKENS.get(pid, ['ffbe'] if p['tab_group'] == 'ffbe' else []))
        for c in p['children']:
            rep_name = c['rep_unit_name']
            rep_toks = []
            matched_kor = [kor for kor, _ in ROMAJI if kor in rep_name]
            # 더 긴 캐릭터명에 포함되는 부분문자열(리스⊂파이사리스 등) 제외
            matched_kor = [k for k in matched_kor
                           if not any(k != o and k in o for o in matched_kor)]
            for kor, toks in ROMAJI:
                if kor in matched_kor:
                    rep_toks += toks
            work_toks = list(work_base)
            for m in re.finditer(r'[A-Za-z][A-Za-z0-9]*', c['name'] + ' ' + p['parent_name']):
                t = m.group(0).lower()
                if t in FF_ROMAN:
                    work_toks += FF_ROMAN[t]
                elif len(t) >= 3 and t not in ('gl', 'nv', 'the', 'and'):
                    work_toks.append(t)
            if 'REMAKE' in c['name']:
                work_toks += ['ff7r', 'remake']
            if 'ADVENT' in c['name']:
                work_toks += ['adventchildren', 'ac']
            season_toks = []
            for kor, toks in SEASON:
                if kor in c['name'] or kor in p['parent_name']:
                    season_toks += toks
            d_acc, d_top3 = match(discord_cands, rep_toks, work_toks, season_toks)
            c_acc, c_top3 = match(cpk_cands, rep_toks, work_toks, season_toks)
            discord = None
            if d_acc:
                discord = {'top': d_acc[0], 'detail': detail_of_top(d_acc[1], disc_by_stem),
                           'score': d_acc[2], 'confidence': d_acc[3]}
            cpk_m = None
            if c_acc:
                cpk_m = {'top': c_acc[0], 'detail': cpk_detail(c_acc[0]),
                         'score': c_acc[2], 'confidence': c_acc[3]}
            if ko_ok:
                counts['ko'] += 1
            if discord:
                counts['discord'] += 1
            if cpk_m:
                counts['cpk'] += 1
            if discord or cpk_m:
                counts['discord_or_cpk'] += 1
            else:
                counts['none'] += 1
            if ko_ok:
                primary = 'ko'
            elif discord:
                primary = 'discord'
            elif cpk_m:
                primary = 'cpk'
            else:
                primary = 'none'
            primary_counts[primary] += 1
            nv = sum(1 for u in c['units'] if rar.get(u) == 7)
            banners_out.append({
                'parent_id': pid, 'tab_group': p['tab_group'],
                'child_id': c['id'], 'name': c['name'],
                'rep_unit_id': c['rep_unit_id'], 'rep_unit_name': rep_name,
                'rep_romaji': sorted(set(rep_toks)),
                'nv_count': nv, 'unit_count': len(c['units']),
                'ko': {'list': list_f if list_f in ko_files else None,
                       'detail': detail_f if detail_f in ko_files else None,
                       'available': ko_ok},
                'discord': discord, 'discord_candidates': d_top3,
                'cpk': cpk_m, 'cpk_candidates': c_top3,
                'primary_source': primary,
            })

    meta = {
        'total_children': len(banners_out),
        'sources': {
            'ko_files': len(ko_files), 'ko_parents': len(ko_parents),
            'discord_files': len(discord_files), 'discord_top_candidates': len(discord_cands),
            'cpk_keys': len(cpk_keys), 'cpk_top_candidates': len(cpk_cands),
        },
        'independent_counts': counts,
        'primary_priority_counts(ko>discord>cpk>none)': primary_counts,
        'note': ('KO는 부모 단위 쌍(list+detail) 보유 여부. Discord/CPK는 파일명 점수 '
                 '(대표 로마자 100 + 작품 40 + 시즌 25 + pickup/premium 가점 - 교환·스탭업 등 감점), '
                 'rep 매칭 110점 이상=high/medium(rep), 작품(ffbe 제외)+pickup 60점 이상=medium(work), '
                 '시즌+pickup 45점 이상=medium(season) 채택. '
                 'discord_candidates/cpk_candidates 상위 3개는 사람 검수용.'),
    }
    out = {'_meta': meta, 'banners': banners_out}
    (BUILD / 'gacha_2tier_art_plan.json').write_text(
        json.dumps(out, ensure_ascii=False, indent=1) + '\n', encoding='utf-8')
    print(json.dumps(meta, ensure_ascii=False, indent=1))
    print('\n--- 미매칭(discord+cpk 없음) ---')
    for b in banners_out:
        if not b['discord'] and not b['cpk']:
            print(b['parent_id'], b['child_id'], b['name'], '| rep:', b['rep_unit_name'], b['rep_romaji'])
    print('\n--- discord 채택 샘플 ---')
    shown = 0
    for b in banners_out:
        if b['discord'] and shown < 15:
            print(b['child_id'], b['name'], '->', b['discord']['top'], b['discord']['score'], b['discord']['confidence'])
            shown += 1


if __name__ == '__main__':
    main()
