"""Tier 1 대사집 기계 일괄 정리 스크립트.

기능:
  1. 확정 고유명사 9종 + 소수 오타 12종 일괄 통일 (단어 경계/원문 검증 포함)
  2. 스토리 message 선두의 중복 <name=...>/<invalid_touchwait> 태그 제거
  3. hyou_candidates.md 추출 (원문 ヒョウ 포함 행 중 본문 '효' 단독 표기 후보)
  4. tier1_report.md 생성 (치환 통계, 샘플, 베리아스/베리어스 빈도, 구조/일본어 잔존 상세)

사용법:
  python -I -X utf8 tools/fix_dialogue_tier1.py --dry-run
  python -I -X utf8 tools/fix_dialogue_tier1.py
"""
from __future__ import annotations

import argparse
import json
import re
import sys
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'tools/vendor'))
sys.path.insert(0, str(ROOT / 'tools'))
sys.path.insert(0, str(ROOT / 'build'))

import apply_ko_story as S  # noqa: E402
import audit_dialogue_ko as A  # noqa: E402

ARCH = Path('D:/Downloads/ffbejpdata/ffbejpdata')
OUT_DIR = ROOT / 'build/out/dialogue_audit'

# 1. 무조건 안전 치환 (긴 패턴 우선)
SAFE_REPLACES = [
    ('팜 왕국', '파름 왕국'),
    ('팔름', '파름'),
    ('샬로트', '샤를로트'),
    ('샬롯', '샤를로트'),
    ('아크스타', '악스타'),
    ('액스터', '악스타'),
    ('악스터', '악스타'),
    ('크리스털', '크리스탈'),
    ('파라데이아', '파라디아'),
    ('팔라디아', '파라디아'),
    ('조르다드', '졸다드'),
    ('졸다트', '졸다드'),
    ('오르데리온', '올데리온'),
    ('그란셸트', '그랑셸트'),
    ('피사리스', '파이사리스'),
    ('지그하르트', '지크하르트'),
    ('포르카', '폴카'),
    ('레이겐', '레겐'),
    ('다크 피나', '마인 피나'),
    ('카르미아', '칼미아'),
    ('타이버스', '타이바스'),
    ('반헬마', '반헬머'),
    ('아르도르', '알도르'),
    ('모글리', '모그리'),
]

RIDO_RE = re.compile(
    r'(?<![가-힣])리도(?=(?:은|는|이|가|을|를|의|에게|한테|도|만|야|아|랑|이랑|와|과|부터|까지|처럼|보다|씨|님|군|양)?(?:[\s,.!?…~"\'\)\]]|$))'
)
RIUS_RE = re.compile(r'(?<![가-힣])리우스')
ALDOR_RE = re.compile(r'(?<![가-힣])알돌(?![가-힣])')
HYOU_RE = re.compile(
    r'(?<![가-힣])효(?=(?:은|는|이|가|을|를|의|에게|한테|와|과|랑|야|아|님|씨)?(?:[\s,.!?…~"\'\)\]]|$))'
)
DUP_TAG_RE = re.compile(r'^(?:<invalid_touchwait>)?[\r\n \t\u3000]*<name(?:_npc)?=[^>]+>(?:<br>)?', re.IGNORECASE)
PAGE_RE = re.compile(r'<page>', re.IGNORECASE)


def load_story_jp_map() -> dict[tuple[str, str], str]:
    """CPK에서 (scene_stem, ffbe_id) -> 원문 body 맵을 만든다."""
    jp_map: dict[tuple[str, str], str] = {}
    story_stems = set()
    for d in (ROOT / 'translations/chapter1-ko/gt_output', ROOT / 'translations/story-gap-ko/gt_output'):
        for f in d.glob('*.json'):
            story_stems.add(f.stem.split('__', 1)[0].lower())
    for path in sorted(ARCH.glob('*.cpk')):
        stem = path.stem.lower()
        if stem not in story_stems:
            continue
        try:
            pkg, infos, _ = A.load_cpk_safe(path)
        except Exception:
            continue
        for info in infos:
            if not info.filename.endswith('_event_text.txt'):
                continue
            lines, _, _ = S.split_rows(pkg.file_bytes(info.toc_index))
            for line in lines:
                rid, sep, body = line.partition(',')
                if sep:
                    jp_map[(stem, rid.strip())] = body
    return jp_map


def apply_safe_replaces(text: str, counts: Counter) -> str:
    for old, new in SAFE_REPLACES:
        c = text.count(old)
        if c:
            text = text.replace(old, new)
            counts[f'{old}→{new}'] += c
    return text


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--dry-run', action='store_true')
    args = ap.parse_args()

    OUT_DIR.mkdir(parents=True, exist_ok=True)
    jp_story_map = load_story_jp_map()
    battle_manifest = ROOT / 'translations/battle-ko/manifest.json'
    jp_battle_map = {
        r['ffbe_id']: r['source']
        for r in json.loads(battle_manifest.read_text(encoding='utf-8'))['records']
    }

    counts = Counter()
    verias_counts = Counter()
    rido_samples = []
    tag_samples = []
    tag_empty_warnings = []
    hyou_candidates = []
    struct_details = {'empty': [], 'page_mismatch': [], 'jp_left': []}
    files_changed = 0

    def process_text(text: str, jp_src: str, loc: str) -> str:
        text = apply_safe_replaces(text, counts)
        if 'リド' in jp_src:
            def _rep_rido(m):
                counts['리도→리드'] += 1
                return '리드'
            new_t = RIDO_RE.sub(_rep_rido, text)
            if new_t != text and len(rido_samples) < 15:
                rido_samples.append((loc, jp_src, text, new_t))
            text = new_t
        if 'リュース' in jp_src:
            new_t, n = RIUS_RE.subn('류스', text)
            if n:
                counts['리우스→류스'] += n
                text = new_t
        if 'アルドール' in jp_src:
            new_t, n = ALDOR_RE.subn('알도르', text)
            if n:
                counts['알돌→알도르'] += n
                text = new_t
        if 'ヒョウ' in jp_src and HYOU_RE.search(text):
            hyou_candidates.append((loc, jp_src, text))
        verias_counts['베리아스'] += text.count('베리아스')
        verias_counts['베리어스'] += text.count('베리어스')
        return text

    # 1. 스토리 (chapter1-ko, story-gap-ko)
    for src_name, src_dir in (
        ('chapter1-ko', ROOT / 'translations/chapter1-ko/gt_output'),
        ('story-gap-ko', ROOT / 'translations/story-gap-ko/gt_output'),
    ):
        for f in sorted(src_dir.glob('*.json')):
            raw = f.read_text(encoding='utf-8-sig')
            rows = json.loads(raw)
            stem = f.stem.split('__', 1)[0].lower()
            changed = False
            for r in rows:
                if not isinstance(r, dict):
                    continue
                fid = str(r.get('ffbe_id', ''))
                jp_raw = jp_story_map.get((stem, fid), '')
                jp_clean = re.sub(r'<[^>]+>', '', S.NAME_TAG.sub('', jp_raw)).strip()
                loc = f'{src_name}/{f.name}:{fid}'

                # name 필드
                if r.get('name'):
                    nm = r['name']
                    new_nm = apply_safe_replaces(nm, counts)
                    if new_nm == '리도':
                        new_nm = '리드'
                        counts['리도→리드(name)'] += 1
                    if new_nm == '리우스':
                        new_nm = '류스'
                        counts['리우스→류스(name)'] += 1
                    if new_nm == '효' and 'ヒョウ' in jp_raw:
                        new_nm = '효우'
                        counts['효→효우(name)'] += 1
                    if new_nm != nm:
                        r['name'] = new_nm
                        changed = True

                # message 필드
                msg = r.get('message', '')
                new_msg = msg
                # 중복 태그 제거
                m_tag = DUP_TAG_RE.match(new_msg)
                if m_tag:
                    stripped = DUP_TAG_RE.sub('', new_msg, count=1).lstrip()
                    if stripped:
                        counts['dup_tag_removed'] += 1
                        if len(tag_samples) < 10:
                            tag_samples.append((loc, new_msg, stripped))
                        new_msg = stripped
                    else:
                        tag_empty_warnings.append((loc, new_msg))

                new_msg = process_text(new_msg, jp_clean, loc)
                if new_msg != msg:
                    r['message'] = new_msg
                    changed = True

                # 구조/일본어 잔존 기록 (원본 CPK에 존재하는 행 기준)
                if (stem, fid) in jp_story_map:
                    if not new_msg.strip():
                        struct_details['empty'].append((loc, jp_clean, new_msg))
                    jp_pages = len(PAGE_RE.findall(jp_raw))
                    ko_pages = new_msg.count('[PAGE]')
                    if jp_pages != ko_pages:
                        struct_details['page_mismatch'].append((loc, jp_pages, ko_pages, jp_clean, new_msg))
                    if A.JP_CHAR.search(new_msg):
                        struct_details['jp_left'].append((loc, jp_clean, new_msg))

            if changed:
                files_changed += 1
                if not args.dry_run:
                    f.write_text(json.dumps(rows, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')

    # 2. 전투 (battle-ko)
    for f in sorted((ROOT / 'translations/battle-ko/gt_output').glob('*.json')):
        rows = json.loads(f.read_text(encoding='utf-8-sig'))
        changed = False
        for r in rows:
            if not isinstance(r, dict):
                continue
            fid = str(r.get('ffbe_id', ''))
            jp_src = jp_battle_map.get(fid, '')
            loc = f'battle-ko/{f.name}:{fid}'

            if r.get('name'):
                nm = r['name']
                new_nm = apply_safe_replaces(nm, counts)
                if new_nm == '리도':
                    new_nm = '리드'
                    counts['리도→리드(name)'] += 1
                if new_nm == '리우스':
                    new_nm = '류스'
                    counts['리우스→류스(name)'] += 1
                if new_nm == '효' and 'ヒョウ' in jp_src:
                    new_nm = '효우'
                    counts['효→효우(name)'] += 1
                if new_nm != nm:
                    r['name'] = new_nm
                    changed = True

            msg = r.get('message', '')
            new_msg = process_text(msg, jp_src, loc)
            if new_msg != msg:
                r['message'] = new_msg
                changed = True

        if changed:
            files_changed += 1
            if not args.dry_run:
                f.write_text(json.dumps(rows, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')

    # 3. 맵 (map-ko/map_text_ko.json)
    map_path = ROOT / 'translations/map-ko/map_text_ko.json'
    map_data = json.loads(map_path.read_text(encoding='utf-8'))
    map_changed = False
    for jp_src, ko in list(map_data.items()):
        new_ko = process_text(ko, jp_src, 'map_text_ko')
        if new_ko != ko:
            map_data[jp_src] = new_ko
            map_changed = True
    if map_changed:
        files_changed += 1
        if not args.dry_run:
            map_path.write_text(json.dumps(map_data, ensure_ascii=False, indent=0, sort_keys=True), encoding='utf-8')

    # 리포트 작성
    rep = [f"# Tier 1 기계 정리 리포트 ({'DRY-RUN' if args.dry_run else 'APPLIED'})\n"]
    rep.append(f'- 변경 파일 수: {files_changed}')
    rep.append(f'- `베리아스` vs `베리어스` 빈도(참고): 베리아스={verias_counts["베리아스"]}, 베리어스={verias_counts["베리어스"]}\n')
    rep.append('## 항목별 치환 건수\n')
    for k, v in counts.most_common():
        rep.append(f'- {k}: {v}건')

    rep.append('\n## `리도→리드` 치환 샘플 (최대 15건)\n')
    for loc, jp, old, new in rido_samples:
        rep.append(f'- `{loc}` | JP: `{jp}` | `{old}` → `{new}`')

    rep.append('\n## 중복 태그 제거 샘플 (최대 10건)\n')
    for loc, old, new in tag_samples:
        rep.append(f'- `{loc}` | `{old}` → `{new}`')
    if tag_empty_warnings:
        rep.append('\n### 중복 태그 제거 시 빈 문자열 경고')
        for loc, old in tag_empty_warnings:
            rep.append(f'- `{loc}`: `{old}`')

    rep.append(f'\n## 남은 구조/일본어 잔존 상세 (스토리)\n')
    rep.append(f'### 빈 번역 ({len(struct_details["empty"])}건)')
    for loc, jp, ko in struct_details['empty']:
        rep.append(f'- `{loc}` JP: `{jp}`')
    rep.append(f'\n### [PAGE] 불일치 ({len(struct_details["page_mismatch"])}건)')
    for loc, jpp, kop, jp, ko in struct_details['page_mismatch']:
        rep.append(f'- `{loc}` (JP={jpp}, KO={kop}) | JP: `{jp[:60]}` | KO: `{ko[:60]}`')
    rep.append(f'\n### 일본어 잔존 ({len(struct_details["jp_left"])}건)')
    for loc, jp, ko in struct_details['jp_left']:
        rep.append(f'- `{loc}` JP: `{jp}` | KO: `{ko}`')

    (OUT_DIR / 'tier1_report.md').write_text('\n'.join(rep) + '\n', encoding='utf-8')

    hyou_lines = [f'# ヒョウ → 효우 후보 ({len(hyou_candidates)}건)\n']
    for loc, jp, ko in hyou_candidates:
        hyou_lines.append(f'- `{loc}` | JP: `{jp}` | KO: `{ko}`')
    (OUT_DIR / 'hyou_candidates.md').write_text('\n'.join(hyou_lines) + '\n', encoding='utf-8')

    print(f"mode={'DRY-RUN' if args.dry_run else 'APPLIED'}, files_changed={files_changed}")
    print('counts:', dict(counts))
    print('verias:', dict(verias_counts))
    print('hyou_candidates:', len(hyou_candidates))


if __name__ == '__main__':
    main()
