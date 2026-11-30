"""Tier 2-2 전체 화자 말투·1인칭 전수 교정 및 8샤드 분할 스크립트.

사용법:
  python -I -X utf8 tools/fix_all_tier2.py           # 추출 -> ds-flash 교정 -> 8샤드 분할
  python -I -X utf8 tools/fix_all_tier2.py --apply   # rejects 취합 -> 기계검증 -> 원본 반영
"""
from __future__ import annotations

import argparse
import concurrent.futures
import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'tools/vendor'))
sys.path.insert(0, str(ROOT / 'tools'))
sys.path.insert(0, str(ROOT / 'build'))

import apply_ko_story as S  # noqa: E402
import audit_dialogue_ko as A  # noqa: E402
import fix_fina_tier2 as F  # noqa: E402

ARCH = Path('D:/Downloads/ffbejpdata/ffbejpdata')
OUT_DIR = ROOT / 'build/out/dialogue_audit'
SHARD_DIR = OUT_DIR / 'tier2_all_shards'
PAGE_RE = re.compile(r'<page>', re.IGNORECASE)

STRICT_I_POLITE = re.compile(
    r'(?:^|[\s,‚"\'(])(?:제가|저는|저도|저를|저한테|저에게|저의|전|'
    r'제(?=\s+(?:말|힘|몸|마음|이름|생각|탓|잘못|책임|기억|목숨|동료|가족|아버지|어머니|형|오빠|언니|누나|동생|스승|검|마법|손|눈|쪽|앞|뒤|옆|안|속)))'
    r'(?:[\s,‚.!?\'"\)]|$)'
)

CORRECT_SYS = """당신은 모바일 RPG 《파이널 판타지 브레이브 엑스비어스(FFBE)》 한국어 대사 교정자입니다.

[절대 원칙]
1. 원문 최우선: 입력의 speaker(화자)와 일본어 원문(jp)을 보고 말투를 결정하세요.
   - 원문이 명백한 경어(〜です, 〜ます, 〜ございます, 〜ください, 〜でしょうか 등)이면 캐릭터 성격에 맞는 자연스러운 한국어 존댓말(1인칭 '저/제', 해요체 또는 격식 있는 하십시오체; 니콜·브루스·네리네·라스웰 등 격식 화자는 격식 유지)로 교정하세요.
   - 원문이 반말/보통체(〜だ, 〜よ, 〜ね, 〜の, 〜もん, 〜ぜ, 〜ぞ, 〜じゃ 등)이면 캐릭터 성격에 맞는 자연스러운 반말(1인칭 '나/내', 해체/해라체; 사쿠라는 고풍스러운 반말)로 교정하세요.
2. 1인칭('나/내' vs '저/제')을 문장 어미(반말 vs 존댓말)와 반드시 일치시키세요.
3. 의미 누락·추가·과잉 의역 금지. 원문 의미를 정확히 보존하세요.
4. 구조 보존: '[PAGE]' 태그 개수와 위치, '\\n' 줄바꿈 감각을 유지하고, 확정 고유명사(샤를로트, 악스타, 크리스탈, 파름, 파라디아, 졸다드, 올데리온, 베리어스, 그랑셸트, 파이사리스, 지크하르트, 마인 피나, 모그리, 리드, 류스, 알도르, 폴카, 레겐, 칼미아, 타이바스, 반헬머)를 절대 바꾸지 마세요.
5. 이미 원문 말투와 일치하고 자연스러운 문장은 수정하지 말고 그대로 반환하세요.

출력 형식: 반드시 JSON 객체 하나로만 응답하세요.
{"items": [{"uid": "...", "ko": "교정된 한국어"}]}"""


def is_target(row: dict) -> bool:
    tags = row.get('issues', [])
    if 'over_polite' in tags or 'over_casual' in tags or 'fp_clash:na+polite' in tags:
        return True
    if 'fp_clash:jeo+casual' in tags and STRICT_I_POLITE.search(row.get('ko', '')):
        return True
    return False


def load_page_counts_for_scenes(scenes: set[str]) -> dict[tuple[str, str], int]:
    pages: dict[tuple[str, str], int] = {}
    for stem in sorted(scenes):
        cpk_path = ARCH / f'{stem}.cpk'
        if not cpk_path.exists():
            continue
        try:
            pkg, infos, _ = A.load_cpk_safe(cpk_path)
        except Exception:
            continue
        for info in infos:
            if not info.filename.endswith('_event_text.txt'):
                continue
            lines, _, _ = S.split_rows(pkg.file_bytes(info.toc_index))
            for line in lines:
                rid, sep, body = line.partition(',')
                if sep:
                    pages[(stem, rid.strip())] = len(PAGE_RE.findall(body))
    return pages


def extract_targets() -> list[dict]:
    targets: list[dict] = []
    story_raw = []
    scenes = set()

    for line in (OUT_DIR / 'issues_story.jsonl').read_text(encoding='utf-8').splitlines():
        if not line.strip():
            continue
        r = json.loads(line)
        if is_target(r):
            story_raw.append(r)
            scenes.add(r['scene'])

    page_map = load_page_counts_for_scenes(scenes)
    for r in story_raw:
        uid = f"story:{r['source']}:{r['file']}:{r['ffbe_id']}"
        targets.append({
            'uid': uid,
            'scope': 'story',
            'source': r['source'],
            'file': r['file'],
            'scene': r['scene'],
            'ffbe_id': r['ffbe_id'],
            'speaker_jp': r.get('speaker_jp', ''),
            'speaker_ko': r.get('speaker_ko', ''),
            'jp_tone': r.get('jp_tone', ''),
            'ko_tone': r.get('ko_tone', ''),
            'issues': r.get('issues', []),
            'jp_pages': page_map.get((r['scene'], r['ffbe_id']), r['ko'].count('[PAGE]')),
            'jp': r['jp'],
            'ko': r['ko'],
        })

    for line in (OUT_DIR / 'issues_battle.jsonl').read_text(encoding='utf-8').splitlines():
        if not line.strip():
            continue
        r = json.loads(line)
        if is_target(r):
            uid = f"battle:{r['file']}:{r['ffbe_id']}"
            targets.append({
                'uid': uid,
                'scope': 'battle',
                'source': 'battle-ko',
                'file': r['file'],
                'scene': 'battle',
                'ffbe_id': r['ffbe_id'],
                'speaker_jp': '',
                'speaker_ko': r.get('speaker_ko', ''),
                'jp_tone': r.get('jp_tone', ''),
                'ko_tone': r.get('ko_tone', ''),
                'issues': r.get('issues', []),
                'jp_pages': 0,
                'jp': r['jp'],
                'ko': r['ko'],
            })

    map_idx = 0
    for line in (OUT_DIR / 'issues_map.jsonl').read_text(encoding='utf-8').splitlines():
        if not line.strip():
            continue
        r = json.loads(line)
        if is_target(r):
            uid = f"map:{map_idx}"
            map_idx += 1
            targets.append({
                'uid': uid,
                'scope': 'map',
                'source': 'map-ko',
                'file': 'map_text_ko.json',
                'scene': 'map',
                'ffbe_id': '',
                'speaker_jp': '',
                'speaker_ko': 'NPC',
                'jp_tone': r.get('jp_tone', ''),
                'ko_tone': r.get('ko_tone', ''),
                'issues': r.get('issues', []),
                'jp_pages': 0,
                'jp': r['jp'],
                'ko': r['ko'],
            })

    return targets


def run_correct(key: str, targets: list[dict], out_path: Path):
    done = F.load_jsonl_map(out_path)
    todo = [t for t in targets if t['uid'] not in done]
    print(f'[correct] total={len(targets)}, already_done={len(done)}, todo={len(todo)}')
    if not todo:
        return

    batches = [todo[i:i + 20] for i in range(0, len(todo), 20)]

    def worker(batch):
        user_payload = [
            {
                'uid': t['uid'],
                'speaker': t['speaker_ko'] or t['speaker_jp'],
                'speaker_jp': t['speaker_jp'],
                'jp': t['jp'],
                'ko': t['ko'],
                'issues': t['issues'],
            }
            for t in batch
        ]
        res = F.chat_json(key, 'ds-flash', CORRECT_SYS, json.dumps(user_payload, ensure_ascii=False))
        by_uid = {it['uid']: it['ko'] for it in res.get('items', []) if isinstance(it, dict) and 'uid' in it and 'ko' in it}
        out_items = []
        for t in batch:
            out_items.append({**t, 'after_flash': by_uid.get(t['uid'], t['ko'])})
        return out_items

    with concurrent.futures.ThreadPoolExecutor(max_workers=3) as ex:
        futs = [ex.submit(worker, b) for b in batches]
        for idx, fut in enumerate(concurrent.futures.as_completed(futs), 1):
            items = fut.result()
            F.append_jsonl(out_path, items)
            if idx % 15 == 0 or idx == len(batches):
                print(f'  [correct] {idx}/{len(batches)} batches done', flush=True)


def split_shards(flash_path: Path, n: int = 8):
    SHARD_DIR.mkdir(parents=True, exist_ok=True)
    rows = list(F.load_jsonl_map(flash_path).values())
    chunk = (len(rows) + n - 1) // n
    for k in range(n):
        part = rows[k * chunk:(k + 1) * chunk]
        (SHARD_DIR / f'shard_{k}.jsonl').write_text(
            '\n'.join(json.dumps(r, ensure_ascii=False) for r in part) + '\n',
            encoding='utf-8',
        )
        rp = SHARD_DIR / f'rejects_{k}.jsonl'
        if rp.exists():
            rp.unlink()
        print(f'  shard_{k}: {len(part)} rows')


def apply_all(verified: list[dict]) -> tuple[int, int]:
    by_file: dict[Path, dict[str, str]] = {}
    map_updates: dict[str, str] = {}
    changed_rows = 0

    for r in verified:
        if r['final_ko'] == r['ko']:
            continue
        changed_rows += 1
        if r['scope'] == 'story':
            p = ROOT / 'translations' / r['source'] / 'gt_output' / r['file']
            by_file.setdefault(p, {})[r['ffbe_id']] = r['final_ko']
        elif r['scope'] == 'battle':
            p = ROOT / 'translations/battle-ko/gt_output' / r['file']
            by_file.setdefault(p, {})[r['ffbe_id']] = r['final_ko']
        elif r['scope'] == 'map':
            map_updates[r['jp']] = r['final_ko']

    changed_files = 0
    for p, updates in sorted(by_file.items()):
        rows = json.loads(p.read_text(encoding='utf-8-sig'))
        chg = False
        for row in rows:
            fid = str(row.get('ffbe_id', ''))
            if fid in updates and row.get('message') != updates[fid]:
                row['message'] = updates[fid]
                chg = True
        if chg:
            p.write_text(json.dumps(rows, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
            changed_files += 1

    if map_updates:
        mp = ROOT / 'translations/map-ko/map_text_ko.json'
        mdata = json.loads(mp.read_text(encoding='utf-8'))
        m_chg = False
        for jp, ko in map_updates.items():
            if jp in mdata and mdata[jp] != ko:
                mdata[jp] = ko
                m_chg = True
        if m_chg:
            mp.write_text(json.dumps(mdata, ensure_ascii=False, indent=0, sort_keys=True), encoding='utf-8')
            changed_files += 1

    return changed_files, changed_rows


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--apply', action='store_true')
    args = ap.parse_args()

    OUT_DIR.mkdir(parents=True, exist_ok=True)
    targets_p = OUT_DIR / 'tier2_all_targets.jsonl'
    flash_p = OUT_DIR / 'tier2_all_ds_flash.jsonl'
    ver_p = OUT_DIR / 'tier2_all_verified.jsonl'

    if not args.apply:
        F.ensure_gateway()
        key = F.load_gateway_key()
        if targets_p.exists():
            targets = list(F.load_jsonl_map(targets_p).values())
            print(f'[extract] loaded {len(targets)} targets')
        else:
            targets = extract_targets()
            F.append_jsonl(targets_p, targets)
            print(f'[extract] extracted {len(targets)} targets')

        run_correct(key, targets, flash_p)
        split_shards(flash_p, 8)
    else:
        flash_rows = list(F.load_jsonl_map(flash_p).values())
        rejects = {}
        for k in range(8):
            rp = SHARD_DIR / f'rejects_{k}.jsonl'
            if rp.exists():
                for line in rp.read_text(encoding='utf-8').splitlines():
                    if line.strip():
                        obj = json.loads(line)
                        rejects[obj['uid']] = obj
        verified = []
        for r in flash_rows:
            uid = r['uid']
            if uid in rejects and rejects[uid].get('fix', '').strip():
                final_ko = rejects[uid]['fix']
                status = 'REJECT'
                reason = rejects[uid].get('reason', '')
            else:
                final_ko = r['after_flash']
                status = 'OK'
                reason = ''
            verified.append({**r, 'review_status': status, 'review_reason': reason, 'final_ko': final_ko})

        ver_p.write_text('\n'.join(json.dumps(r, ensure_ascii=False) for r in verified) + '\n', encoding='utf-8')
        mech = F.run_mechanical_checks(verified)
        print(f'[verify] total={len(verified)}, gemini_REJECT={len(rejects)} ({len(rejects)/len(verified)*100:.1f}%)')
        print(f'[mech] {mech["counts"]}')
        for b in mech['bad_rows'][:15]:
            print('  bad:', b)
        if mech['counts'].get('empty') or mech['counts'].get('page_mismatch') or mech['counts'].get('dup_tag'):
            print('ABORT: structural check failed!')
            sys.exit(3)
        n_files, n_rows = apply_all(verified)
        print(f'[apply] updated {n_rows} rows across {n_files} files')


if __name__ == '__main__':
    main()
