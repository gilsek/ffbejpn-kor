"""대사집(스토리·전투·맵) 100% 정밀 전수조사 진단 스크립트 (읽기 전용).

사용법:
  python -I -X utf8 tools/audit_dialogue_ko.py

산출물 (build/out/dialogue_audit/):
  - summary.md
  - issues_story.jsonl
  - issues_battle.jsonl
  - issues_map.jsonl
"""
from __future__ import annotations

import json
import re
import sys
from collections import Counter, defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'tools/vendor'))
sys.path.insert(0, str(ROOT / 'build'))

from cricodecs import cpk  # noqa: E402
import apply_ko_story as S  # noqa: E402

ARCH = Path('D:/Downloads/ffbejpdata/ffbejpdata')
OUT_DIR = ROOT / 'build/out/dialogue_audit'

# 일본어 말투 판별
JP_POLITE = re.compile(
    r'(?:です|(?<![覚済澄騙励悩冷醒])ます|ました|ません|でしょう|でしょうか|ください|下さい|ございます|いたします|致します|'
    r'おります|存じ|いらっしゃい|なさって|ませんか|ましょう)'
    r'(?:[。！？!?\s…・]*$|よ|ね|か|わ|の|が|けど|から|ので)'
)
JP_CASUAL_END = re.compile(
    r'(?:だよ|だね|だな|だろ|だろう|だぜ|だぞ|だわ|だもん|なんだ|なの|のか|のかよ|のよ|のね|'
    r'もん|じゃん|ぜ|ぞ|わよ|わね|かな|かも|ってば|てよ|てね|ちょうだい|くれ|しろ|するな|なよ|'
    r'よね|んだ|んだよ|んだね|んだって|てるよ|てるの|てるね|ないよ|ないの|ないね|ちゃう|ちゃった|'
    r'じゃんか|かい|だい|さあ|よな|ねっ|って|からさ|しなきゃ|だめだよ|いいよ|行くよ|やるよ|'
    r'ないから|するから|だから|の[。！？!?…]*$)[。！？!?\s…・]*$'
)

# 한국어 말투 판별
KO_POLITE = re.compile(
    r'(?:[요죠]|습니다|습니까|세요|셔요|시오|십쇼|십시오|시다니|시군요|시네요|군요|네요|거든요|잖아요|나요|까요|'
    r'을게요|ㄹ게요|을래요|ㄹ래요|할게요|할래요|에요|예요|이에요|데요|던데요|던가요|신가요|인가요|건가요|한가요|'
    r'볼게요|드릴게요|줄게요|주세요|주시겠어요|말아요|마세요|괜찮아요|고마워요|미안해요|죄송해요|'
    r'감사합니다|죄송합니다|부탁해요|부탁합니다|알겠어요|알겠습니다|모르겠어요|그렇군요|그렇네요|'
    r'맞아요|아니에요|아닌가요|있어요|없어요|돼요|안돼요|할까요|볼까요|갈까요|될까요)'
    r'[.!?~…\s"\'\)\]]*$'
)
KO_CASUAL = re.compile(
    r'(?:[어아지야냐니라네군걸래게께]|했어|됐어|갔어|왔어|봤어|줬어|쳤어|났어|겠어|있어|없어|'
    r'맞아|아니야|거야|잖아|거든|할게|할래|줄게|볼게|갈게|돼|해|봐|줘|와|가|자|마|말아|'
    r'그래|응|아니|뭐야|알았어|알겠어|몰라|미안해|고마워|부탁해|괜찮아|싫어|좋아|진짜야|'
    r'맞지|그렇지|그렇구나|그렇네|있구나|없구나|하구나|하는구나|인가|건가|한가|일까|할까|볼까|갈까|될까|'
    r'구나|더라|던데|는데|니까|테니까|라니까|다니까|냐고|다고|라고|자고|냐구|다구|라구)'
    r'[.!?~…\s"\'\)\]]*$'
)

# 1인칭 충돌
KO_I_CASUAL = re.compile(r'(?:^|[\s,‚"\'(])(?:나|내|내가|나는|나도|나를|나한테|나에게|나의|난)(?:[\s,‚.!?\'"\)]|$)')
KO_I_POLITE = re.compile(
    r'(?:^|[\s,‚"\'(])(?:제가|저는|저도|저를|저한테|저에게|저의|'
    r'제(?=\s+(?:말|힘|몸|마음|이름|생각|탓|잘못|책임|기억|목숨|동료|가족|아버지|어머니|형|오빠|언니|누나|동생|스승|검|마법|손|눈|쪽|앞|뒤|옆|안|속)))'
    r'(?:[\s,‚.!?\'"\)]|$)'
)

JP_CHAR = re.compile(r'[\u3040-\u30fa\u30fd-\u30ff\u4e00-\u9fff]')
PAGE_RE = re.compile(r'<page>', re.IGNORECASE)
TAG_RE = re.compile(r'<[^>]+>')

DRIFT_TARGETS = {'フィーナ', 'ニコル', 'ブルース', 'ネリネ', 'レイン', 'ラスウェル', 'リド', 'サクラ', 'ジェイク'}

TERM_GROUPS = [
    ('샤를로트 계열', ('샤를로트', '샬로트')),
    ('악스타 계열', ('악스타', '아크스타', '악스터')),
    ('크리스탈 계열', ('크리스탈', '크리스털')),
    ('그랑셸트 계열', ('그랑셸트', '그란셸트')),
    ('파이사리스 계열', ('파이사리스', '피사리스')),
    ('지크하르트 계열', ('지크하르트', '지그하르트')),
    ('마인 피나 계열', ('마인 피나', '다크 피나')),
    ('모그리 계열', ('모그리', '모글리')),
    ('땅의 신전 계열', ('땅의 신전', '흙의 신전')),
]


def classify_jp(text: str) -> str:
    clean = TAG_RE.sub('', text).strip()
    if not clean:
        return 'empty'
    if JP_POLITE.search(clean):
        return 'polite'
    if JP_CASUAL_END.search(clean):
        return 'casual'
    return 'neutral'


def classify_ko(text: str) -> str:
    clean = text.replace('[PAGE]', ' ').replace('<br>', '\n').strip()
    if not clean:
        return 'empty'
    parts = [p.strip() for p in clean.split('\n') if p.strip()]
    last = parts[-1] if parts else clean
    stripped = re.sub(r'[.!?~…\s"\'\)\]]+$', '', last)
    if len(stripped) >= 3 and stripped.endswith(('니다', '니까')):
        ch = stripped[-3]
        if ch == '습' or ('\uac00' <= ch <= '\ud7a3' and (ord(ch) - 0xAC00) % 28 == 17):
            return 'polite'
    if KO_POLITE.search(last):
        return 'polite'
    if KO_CASUAL.search(last):
        return 'casual'
    return 'neutral'


def check_fp_clash(ko: str, ko_tone: str) -> str | None:
    if ko_tone == 'polite' and KO_I_CASUAL.search(ko):
        return 'na+polite'
    if ko_tone == 'casual' and KO_I_POLITE.search(ko):
        return 'jeo+casual'
    return None


def load_story_translations_all():
    """번역 JSON 전량을 출처·파일명 정보와 함께 로드한다 (빈 번역/일본어 잔존 포함)."""
    tr = {}
    sources = [
        ('chapter1-ko', ROOT / 'translations/chapter1-ko/gt_output'),
        ('story-gap-ko', ROOT / 'translations/story-gap-ko/gt_output'),
    ]
    for src_name, src_dir in sources:
        for f in sorted(src_dir.glob('*.json')):
            try:
                rows = json.loads(f.read_text(encoding='utf-8-sig'))
            except Exception:
                continue
            stem = f.stem.split('__', 1)[0].lower()
            d = tr.setdefault(stem, {})
            for r in rows:
                if isinstance(r, dict) and r.get('ffbe_id') is not None:
                    d[str(r['ffbe_id'])] = {
                        'ffbe_id': str(r['ffbe_id']),
                        'name': r.get('name', ''),
                        'message': r.get('message', ''),
                        'source': src_name,
                        'file': f.name,
                    }
    return tr


def load_common_tellers():
    tellers = {}
    common = ARCH / 'map_common.cpk'
    pkg = cpk.Cpk.load_bytes(common.read_bytes(), encoding='cp932')
    for info in pkg.file_infos():
        if info.filename == 'common_teller.txt':
            lines, _, _ = S.split_rows(pkg.file_bytes(info.toc_index))
            for line in lines:
                sid, sep, nm = line.partition(',')
                if sep:
                    tellers[sid.strip()] = nm.strip()
    return tellers


def load_cpk_safe(path: Path):
    data = path.read_bytes()
    try:
        pkg = cpk.Cpk.load_bytes(data, encoding='cp932')
        infos = list(pkg.file_infos())
        _ = [i.full_path for i in infos]
        return pkg, infos, False
    except RuntimeError:
        s_data, _ = S.sanitize_names(data)
        pkg = cpk.Cpk.load_bytes(s_data, encoding='cp932')
        infos = list(pkg.file_infos())
        return pkg, infos, True


def audit_story(common_tellers: dict[str, str], tr: dict, ko_name_map: dict[str, str]):
    speaker_stats = defaultdict(Counter)
    fina_by_prefix = defaultdict(Counter)
    scene_tones = defaultdict(lambda: defaultdict(Counter))  # scene -> speaker -> Counter(polite/casual)
    term_counts = Counter()
    issues = []
    cpk_err = 0
    cpk_sanitized = 0
    matched = 0

    for path in sorted(ARCH.glob('*.cpk')):
        stem = path.stem.lower()
        if stem not in tr:
            continue
        rows = tr[stem]
        try:
            pkg, infos, sanitized = load_cpk_safe(path)
            if sanitized:
                cpk_sanitized += 1
        except Exception:
            cpk_err += 1
            continue

        tellers = dict(common_tellers)
        for info in infos:
            if info.filename.endswith('_event_teller.txt'):
                lines, _, _ = S.split_rows(pkg.file_bytes(info.toc_index))
                for line in lines:
                    sid, sep, nm = line.partition(',')
                    if sep:
                        tellers[sid.strip()] = nm.strip()

        for info in infos:
            if not info.filename.endswith('_event_text.txt'):
                continue
            lines, _, _ = S.split_rows(pkg.file_bytes(info.toc_index))
            for line in lines:
                rid, sep, body = line.partition(',')
                if not sep:
                    continue
                rid_s = rid.strip()
                r = rows.get(rid_s)
                if not r:
                    continue
                matched += 1

                m = S.NAME_TAG.match(body)
                sid = m.group(2).strip() if m else ''
                if sid:
                    if sid in tellers:
                        sp_jp = tellers[sid]
                        sp_src = 'common' if sid in common_tellers else 'event_teller'
                    else:
                        sp_jp = f'id:{sid}'
                        sp_src = 'unmapped_id'
                else:
                    sp_jp = '(none)'
                    sp_src = 'none'

                sp_ko = r.get('name') or ko_name_map.get(sp_jp, sp_jp)
                ko_msg = r.get('message', '')
                jp_clean = TAG_RE.sub('', S.NAME_TAG.sub('', body)).strip()

                jp_t = classify_jp(body)
                ko_t = classify_ko(ko_msg)

                st = speaker_stats[sp_jp]
                st['total'] += 1
                st[f'jp_{jp_t}'] += 1
                st[f'ko_{ko_t}'] += 1
                if sp_src == 'unmapped_id':
                    st['unmapped_id'] = 1

                row_issues = []
                if jp_t == 'casual' and ko_t == 'polite':
                    st['over_polite'] += 1
                    row_issues.append('over_polite')
                elif jp_t == 'polite' and ko_t == 'casual':
                    st['over_casual'] += 1
                    row_issues.append('over_casual')

                fp = check_fp_clash(ko_msg, ko_t)
                if fp:
                    st[f'fp_{fp}'] += 1
                    row_issues.append(f'fp_clash:{fp}')

                if JP_CHAR.search(ko_msg):
                    st['jp_left'] += 1
                    row_issues.append('jp_left')

                # 구조 검사
                if not ko_msg.strip():
                    st['empty'] += 1
                    row_issues.append('struct_err:empty')
                if ',' in ko_msg:
                    st['ascii_comma'] += 1
                    row_issues.append('struct_err:ascii_comma')
                jp_pages = len(PAGE_RE.findall(body))
                ko_pages = ko_msg.count('[PAGE]')
                if jp_pages != ko_pages:
                    st['page_mismatch'] += 1
                    row_issues.append(f'struct_err:page_mismatch(jp={jp_pages},ko={ko_pages})')

                # 용어 집계
                for _, words in TERM_GROUPS:
                    for w in words:
                        c = ko_msg.count(w)
                        if c:
                            term_counts[w] += c

                # 피나 시즌/챕터 분포
                if sp_jp == 'フィーナ':
                    prefix = stem[:2] if len(stem) >= 2 else stem
                    fst = fina_by_prefix[prefix]
                    fst['total'] += 1
                    fst[f'jp_{jp_t}'] += 1
                    fst[f'ko_{ko_t}'] += 1
                    if jp_t == 'casual' and ko_t == 'polite':
                        fst['over_polite'] += 1

                if ko_t in ('polite', 'casual') and sp_jp in DRIFT_TARGETS:
                    scene_tones[stem][sp_jp][ko_t] += 1

                if row_issues:
                    issues.append({
                        'scope': 'story',
                        'scene': stem,
                        'file': r['file'],
                        'source': r['source'],
                        'ffbe_id': rid_s,
                        'speaker_jp': sp_jp,
                        'speaker_ko': sp_ko,
                        'speaker_src': sp_src,
                        'jp_tone': jp_t,
                        'ko_tone': ko_t,
                        'issues': row_issues,
                        'jp': jp_clean,
                        'ko': ko_msg,
                    })

    # 장면 내 말투 혼재(speaker_drift)
    drifts = []
    for scene, sp_map in sorted(scene_tones.items()):
        for sp_jp, cnt in sp_map.items():
            if cnt['polite'] > 0 and cnt['casual'] > 0:
                drifts.append({
                    'scene': scene,
                    'speaker_jp': sp_jp,
                    'polite': cnt['polite'],
                    'casual': cnt['casual'],
                })

    return {
        'matched': matched,
        'cpk_err': cpk_err,
        'cpk_sanitized': cpk_sanitized,
        'speaker_stats': speaker_stats,
        'fina_by_prefix': fina_by_prefix,
        'drifts': drifts,
        'term_counts': term_counts,
        'issues': issues,
    }


def audit_battle():
    manifest = ROOT / 'translations/battle-ko/manifest.json'
    src_map = {r['ffbe_id']: r['source'] for r in json.loads(manifest.read_text(encoding='utf-8'))['records']}
    speaker_stats = defaultdict(Counter)
    term_counts = Counter()
    issues = []
    total = 0

    for f in sorted((ROOT / 'translations/battle-ko/gt_output').glob('*.json')):
        rows = json.loads(f.read_text(encoding='utf-8-sig'))
        for r in rows:
            total += 1
            fid = r.get('ffbe_id', '')
            sp = r.get('name', '(none)') or '(none)'
            jp = src_map.get(fid, '')
            ko = r.get('message', '')

            jp_t = classify_jp(jp)
            ko_t = classify_ko(ko)

            st = speaker_stats[sp]
            st['total'] += 1
            st[f'jp_{jp_t}'] += 1
            st[f'ko_{ko_t}'] += 1

            row_issues = []
            if jp_t == 'casual' and ko_t == 'polite':
                st['over_polite'] += 1
                row_issues.append('over_polite')
            elif jp_t == 'polite' and ko_t == 'casual':
                st['over_casual'] += 1
                row_issues.append('over_casual')

            fp = check_fp_clash(ko, ko_t)
            if fp:
                st[f'fp_{fp}'] += 1
                row_issues.append(f'fp_clash:{fp}')

            if JP_CHAR.search(ko):
                st['jp_left'] += 1
                row_issues.append('jp_left')

            if not ko.strip():
                st['empty'] += 1
                row_issues.append('struct_err:empty')
            if ',' in ko:
                st['ascii_comma'] += 1
                row_issues.append('struct_err:ascii_comma')

            for _, words in TERM_GROUPS:
                for w in words:
                    c = ko.count(w)
                    if c:
                        term_counts[w] += c

            if row_issues:
                issues.append({
                    'scope': 'battle',
                    'file': f.name,
                    'ffbe_id': fid,
                    'speaker_ko': sp,
                    'jp_tone': jp_t,
                    'ko_tone': ko_t,
                    'issues': row_issues,
                    'jp': jp,
                    'ko': ko,
                })

    return {
        'total': total,
        'speaker_stats': speaker_stats,
        'term_counts': term_counts,
        'issues': issues,
    }


def audit_map():
    path = ROOT / 'translations/map-ko/map_text_ko.json'
    data = json.loads(path.read_text(encoding='utf-8'))
    stats = Counter()
    term_counts = Counter()
    issues = []

    for jp, ko in data.items():
        stats['total'] += 1
        jp_t = classify_jp(jp)
        ko_t = classify_ko(ko)
        stats[f'jp_{jp_t}'] += 1
        stats[f'ko_{ko_t}'] += 1

        row_issues = []
        if jp_t == 'casual' and ko_t == 'polite':
            stats['over_polite'] += 1
            row_issues.append('over_polite')
        elif jp_t == 'polite' and ko_t == 'casual':
            stats['over_casual'] += 1
            row_issues.append('over_casual')

        fp = check_fp_clash(ko, ko_t)
        if fp:
            stats[f'fp_{fp}'] += 1
            row_issues.append(f'fp_clash:{fp}')

        if JP_CHAR.search(ko):
            stats['jp_left'] += 1
            row_issues.append('jp_left')

        if not ko.strip():
            stats['empty'] += 1
            row_issues.append('struct_err:empty')
        if ',' in ko:
            stats['ascii_comma'] += 1
            row_issues.append('struct_err:ascii_comma')

        for _, words in TERM_GROUPS:
            for w in words:
                c = ko.count(w)
                if c:
                    term_counts[w] += c

        if row_issues:
            issues.append({
                'scope': 'map',
                'jp': jp,
                'ko': ko,
                'jp_tone': jp_t,
                'ko_tone': ko_t,
                'issues': row_issues,
            })

    return {
        'stats': stats,
        'term_counts': term_counts,
        'issues': issues,
    }


def write_jsonl(path: Path, rows: list[dict]):
    with path.open('w', encoding='utf-8') as f:
        for r in rows:
            f.write(json.dumps(r, ensure_ascii=False) + '\n')


def build_summary(story_res: dict, battle_res: dict, map_res: dict) -> str:
    lines = ['# 대사집 전수조사 진단 리포트\n']

    # 1. 총괄
    s_issues = Counter()
    for it in story_res['issues']:
        for tag in it['issues']:
            s_issues[tag.split(':')[0]] += 1
    b_issues = Counter()
    for it in battle_res['issues']:
        for tag in it['issues']:
            b_issues[tag.split(':')[0]] += 1
    m_issues = Counter()
    for it in map_res['issues']:
        for tag in it['issues']:
            m_issues[tag.split(':')[0]] += 1

    lines.append('## 1. 전체 요약\n')
    lines.append(f"- **스토리 대사**: 매칭 {story_res['matched']:,}행 (CPK 오류 {story_res['cpk_err']}건, CP932 이름보정 {story_res['cpk_sanitized']}개)")
    lines.append(f"  - 결함 행 {len(story_res['issues']):,}건: {dict(s_issues)}")
    lines.append(f"  - 주요 캐릭터 동일 장면 내 말투 혼재(speaker_drift): {len(story_res['drifts']):,}건")
    lines.append(f"- **전투 대사**: 총 {battle_res['total']:,}행")
    lines.append(f"  - 결함 행 {len(battle_res['issues']):,}건: {dict(b_issues)}")
    lines.append(f"- **맵 NPC 대사**: 총 {map_res['stats']['total']:,}행")
    lines.append(f"  - 결함 행 {len(map_res['issues']):,}건: {dict(m_issues)}\n")

    # 2. 스토리 화자별 Top 30
    lines.append('## 2. 스토리 화자별 말투 현황 (Top 30)\n')
    lines.append('| 화자(JP) | 총행 | JP존대 | JP반말 | KO존대 | KO반말 | 과잉존댓말 | 과잉반말 | 1인칭충돌 | 일본어잔존 | 페이지불일치 |')
    lines.append('|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|')
    for sp, st in sorted(story_res['speaker_stats'].items(), key=lambda x: -x[1]['total'])[:30]:
        fp_cnt = st['fp_na+polite'] + st['fp_jeo+casual']
        note = ' (미매핑ID)' if st['unmapped_id'] else ''
        lines.append(
            f"| {sp}{note} | {st['total']} | {st['jp_polite']} | {st['jp_casual']} | "
            f"{st['ko_polite']} | {st['ko_casual']} | {st['over_polite']} | {st['over_casual']} | "
            f"{fp_cnt} | {st['jp_left']} | {st['page_mismatch']} |"
        )
    lines.append('')

    # 3. 피나 시즌/챕터별(장면 ID 앞 2자리) 분포
    lines.append('## 3. 피나(フィーナ) 장면 접두사별 과잉 존댓말 분포\n')
    lines.append('| 장면 접두사 | 총행 | JP존대 | JP반말 | KO존대 | KO반말 | 과잉존댓말 |')
    lines.append('|---|---:|---:|---:|---:|---:|---:|')
    for pref, st in sorted(story_res['fina_by_prefix'].items(), key=lambda x: -x[1]['total']):
        lines.append(
            f"| `{pref}*` | {st['total']} | {st['jp_polite']} | {st['jp_casual']} | "
            f"{st['ko_polite']} | {st['ko_casual']} | {st['over_polite']} |"
        )
    lines.append('')

    # 4. 피나 동일 장면 내 말투 혼재 Top 20
    fina_drifts = [d for d in story_res['drifts'] if d['speaker_jp'] == 'フィーナ']
    lines.append(f"## 4. 피나(フィーナ) 동일 장면 내 말투 혼재 (총 {len(fina_drifts)}장면, 상위 20개)\n")
    lines.append('| 장면 ID | KO존대 | KO반말 |')
    lines.append('|---|---:|---:|')
    for d in sorted(fina_drifts, key=lambda x: (-min(x['polite'], x['casual']), -(x['polite'] + x['casual'])))[:20]:
        lines.append(f"| `{d['scene']}` | {d['polite']} | {d['casual']} |")
    lines.append('')

    # 5. 전투 화자별 Top 30
    lines.append('## 5. 전투 대사 화자별 말투 현황 (Top 30)\n')
    lines.append('| 화자(KO) | 총행 | JP존대 | JP반말 | KO존대 | KO반말 | 과잉존댓말 | 과잉반말 | 1인칭충돌 |')
    lines.append('|---|---:|---:|---:|---:|---:|---:|---:|---:|')
    for sp, st in sorted(battle_res['speaker_stats'].items(), key=lambda x: -x[1]['total'])[:30]:
        fp_cnt = st['fp_na+polite'] + st['fp_jeo+casual']
        lines.append(
            f"| {sp} | {st['total']} | {st['jp_polite']} | {st['jp_casual']} | "
            f"{st['ko_polite']} | {st['ko_casual']} | {st['over_polite']} | {st['over_casual']} | {fp_cnt} |"
        )
    lines.append('')

    # 6. 고유명사·용어 흔들림
    lines.append('## 6. 주요 고유명사·용어 표기 흔들림\n')
    lines.append('| 계열 | 스토리 | 전투 | 맵 |')
    lines.append('|---|---|---|---|')
    for label, words in TERM_GROUPS:
        s_str = ', '.join(f'{w}:{story_res["term_counts"][w]}' for w in words if story_res['term_counts'][w])
        b_str = ', '.join(f'{w}:{battle_res["term_counts"][w]}' for w in words if battle_res['term_counts'][w])
        m_str = ', '.join(f'{w}:{map_res["term_counts"][w]}' for w in words if map_res['term_counts'][w])
        lines.append(f'| {label} | {s_str or "-"} | {b_str or "-"} | {m_str or "-"} |')
    lines.append('')

    # 7. 대표 샘플
    lines.append('## 7. 대표 결함 샘플\n')
    lines.append('### 피나 과잉 존댓말 (스토리, 최대 10건)')
    cnt = 0
    for it in story_res['issues']:
        if it['speaker_jp'] == 'フィーナ' and 'over_polite' in it['issues']:
            lines.append(f"- `[{it['scene']}:{it['ffbe_id']}]` JP: `{it['jp']}` → KO: `{it['ko']}`")
            cnt += 1
            if cnt >= 10:
                break

    lines.append('\n### 니콜 과잉 반말 (스토리, 최대 10건)')
    cnt = 0
    for it in story_res['issues']:
        if it['speaker_jp'] == 'ニコル' and 'over_casual' in it['issues']:
            lines.append(f"- `[{it['scene']}:{it['ffbe_id']}]` JP: `{it['jp']}` → KO: `{it['ko']}`")
            cnt += 1
            if cnt >= 10:
                break

    lines.append('\n### 일본어 잔존 (스토리/전투/맵)')
    for it in story_res['issues']:
        if 'jp_left' in it['issues']:
            lines.append(f"- [story] `[{it['scene']}:{it['ffbe_id']}]` `{it['ko']}`")
    for it in battle_res['issues']:
        if 'jp_left' in it['issues']:
            lines.append(f"- [battle] `[{it['file']}:{it['ffbe_id']}]` `{it['ko']}`")
    for it in map_res['issues']:
        if 'jp_left' in it['issues']:
            lines.append(f"- [map] `{it['jp']}` → `{it['ko']}`")

    return '\n'.join(lines) + '\n'


def main():
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    common_tellers = load_common_tellers()
    tr = load_story_translations_all()
    ko_name_map = S.load_names()

    story_res = audit_story(common_tellers, tr, ko_name_map)
    battle_res = audit_battle()
    map_res = audit_map()

    write_jsonl(OUT_DIR / 'issues_story.jsonl', story_res['issues'])
    write_jsonl(OUT_DIR / 'issues_battle.jsonl', battle_res['issues'])
    write_jsonl(OUT_DIR / 'issues_map.jsonl', map_res['issues'])

    summary = build_summary(story_res, battle_res, map_res)
    (OUT_DIR / 'summary.md').write_text(summary, encoding='utf-8')

    print(f"STORY: matched={story_res['matched']}, cpk_err={story_res['cpk_err']}, "
          f"sanitized={story_res['cpk_sanitized']}, issues={len(story_res['issues'])}, drifts={len(story_res['drifts'])}")
    print(f"BATTLE: total={battle_res['total']}, issues={len(battle_res['issues'])}")
    print(f"MAP: total={map_res['stats']['total']}, issues={len(map_res['issues'])}")
    print(f"Wrote {OUT_DIR}")


if __name__ == '__main__':
    main()
