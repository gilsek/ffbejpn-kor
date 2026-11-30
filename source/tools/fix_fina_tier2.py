"""Tier 2-1 피나(フィーナ / 피나) 전수 말투 교정 및 3시각 적대적 검증 스크립트.

파이프라인:
  1. extract : 스토리/전투 피나 대상 행 추출 -> fina_targets.jsonl
  2. correct : ds-flash(배치 20, 6워커)로 원문 기반 말투 교정 -> fina_ds_flash.jsonl
  3. verify  : anthropic/claude-haiku-4-5(배치 25, 4워커) 적대적 검증(시각 A) +
               기계 적대적 검사(시각 B/C) -> fina_verified.jsonl
  4. apply   : 원본 JSON 반영 (--apply 지정 시; REJECT > 30%이면 중단)

사용법:
  python -I -X utf8 tools/fix_fina_tier2.py
  python -I -X utf8 tools/fix_fina_tier2.py --apply
"""
from __future__ import annotations

import argparse
import concurrent.futures
import json
import os
import re
import subprocess
import sys
import time
import urllib.error
import urllib.request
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
GATEWAY = 'http://127.0.0.1:4000'
GATEWAY_ENV = Path.home() / 'litellm-gateway' / '.env'

TAG_RE = re.compile(r'<[^>]+>')
PAGE_RE = re.compile(r'<page>', re.IGNORECASE)
DUP_TAG_RE = re.compile(r'^(?:<invalid_touchwait>)?[\r\n \t\u3000]*<name(?:_npc)?=[^>]+>', re.IGNORECASE)

OLD_TERMS = [
    '팜 왕국', '팔름', '샬로트', '샬롯', '아크스타', '액스터', '악스터',
    '크리스털', '파라데이아', '팔라디아', '조르다드', '졸다트', '오르데리온',
    '그란셸트', '피사리스', '지그하르트', '포르카', '레이겐', '다크 피나',
    '카르미아', '타이버스', '반헬마', '아르도르', '모글리', '베리아스',
]
EXT_NO_B = re.compile(r'(샤를로트|악스타|파라디아|졸다드|알도르|그랑셸트|파이사리스|지크하르트|폴카|마인 피나|칼미아|타이바스|류스|반헬머|모그리|리드)(을|은|이|과|아|이랑|으로|이다|이야|이네|이지|이군|이라면|이라고|이라는|이나|이든|이잖아|이니까|이거든|이었|이겠|이였|이요|입니까|입니다)(?=[\s,.!?…~"\'\)\]]|$)')
EXT_WITH_B = re.compile(r'(올데리온|파름|크리스탈|레겐)(를|는|가|와|야|랑)(?=[\s,.!?…~"\'\)\]]|$)')


def gateway_alive() -> bool:
    try:
        with urllib.request.urlopen(GATEWAY + '/health/liveliness', timeout=3) as r:
            return r.status == 200
    except Exception:
        return False


def ensure_gateway():
    if gateway_alive():
        return
    flags = getattr(subprocess, 'CREATE_NO_WINDOW', 0)
    subprocess.Popen(
        ['ssh', '-N', '-L', '4000:127.0.0.1:4410', '-o', 'ExitOnForwardFailure=yes',
         '-o', 'ServerAliveInterval=30', '-o', 'ServerAliveCountMax=3', '-o', 'BatchMode=yes', 'macmini'],
        stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
        creationflags=flags,
    )
    for _ in range(20):
        time.sleep(0.5)
        if gateway_alive():
            return
    raise RuntimeError('LiteLLM gateway 127.0.0.1:4000 not reachable via ssh macmini')


def load_gateway_key() -> str:
    key = os.environ.get('LITELLM_MASTER_KEY', '').strip()
    if not key and GATEWAY_ENV.exists():
        for line in GATEWAY_ENV.read_text(encoding='utf-8-sig').splitlines():
            if line.strip().startswith('LITELLM_MASTER_KEY='):
                key = line.split('=', 1)[1].strip().strip('"\'')
    if not key:
        raise RuntimeError('LITELLM_MASTER_KEY not found')
    return key


def chat_json(key: str, model: str, system_prompt: str, user_prompt: str, retries: int = 3) -> dict:
    payload = {
        'model': model,
        'temperature': 0.1,
        'messages': [
            {'role': 'system', 'content': system_prompt},
            {'role': 'user', 'content': user_prompt},
        ],
    }
    data = json.dumps(payload).encode('utf-8')
    for attempt in range(retries):
        req = urllib.request.Request(
            GATEWAY + '/v1/chat/completions',
            data=data,
            method='POST',
            headers={
                'Content-Type': 'application/json',
                'Authorization': f'Bearer {key}',
            },
        )
        try:
            with urllib.request.urlopen(req, timeout=120) as resp:
                body = json.loads(resp.read().decode('utf-8'))
            content = body['choices'][0]['message']['content'].strip()
            # strip markdown code fences if present
            if content.startswith('```'):
                content = re.sub(r'^```(?:json)?\s*', '', content)
                content = re.sub(r'\s*```$', '', content)
            return json.loads(content)
        except Exception as e:
            if attempt == retries - 1:
                raise RuntimeError(f'LLM call failed ({model}): {e}')
            time.sleep(1.5 * (attempt + 1))
    return {}


def extract_targets() -> list[dict]:
    common_tellers = A.load_common_tellers()
    tr = A.load_story_translations_all()
    targets: list[dict] = []

    for path in sorted(ARCH.glob('*.cpk')):
        stem = path.stem.lower()
        if stem not in tr:
            continue
        rows = tr[stem]
        try:
            pkg, infos, _ = A.load_cpk_safe(path)
        except Exception:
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
                m = S.NAME_TAG.match(body)
                sid = m.group(2).strip() if m else ''
                sp_jp = tellers.get(sid, '')
                if sp_jp != 'フィーナ':
                    continue

                jp_clean = TAG_RE.sub('', S.NAME_TAG.sub('', body)).strip()
                ko_msg = r.get('message', '')
                jp_t = A.classify_jp(body)
                ko_t = A.classify_ko(ko_msg)
                fp = A.check_fp_clash(ko_msg, ko_t)

                need = False
                if ko_t == 'polite' and jp_t != 'polite':
                    need = True
                elif jp_t == 'polite' and ko_t == 'casual':
                    need = True
                elif fp is not None:
                    need = True

                if need:
                    targets.append({
                        'uid': f'story:{r["source"]}:{r["file"]}:{rid_s}',
                        'scope': 'story',
                        'source': r['source'],
                        'file': r['file'],
                        'scene': stem,
                        'ffbe_id': rid_s,
                        'jp_tone': jp_t,
                        'ko_tone': ko_t,
                        'fp_clash': fp,
                        'jp_pages': len(PAGE_RE.findall(body)),
                        'jp': jp_clean,
                        'ko': ko_msg,
                    })

    # 전투 피나
    manifest = ROOT / 'translations/battle-ko/manifest.json'
    src_map = {r['ffbe_id']: r['source'] for r in json.loads(manifest.read_text(encoding='utf-8'))['records']}
    for f in sorted((ROOT / 'translations/battle-ko/gt_output').glob('*.json')):
        for r in json.loads(f.read_text(encoding='utf-8-sig')):
            if r.get('name') != '피나':
                continue
            fid = str(r.get('ffbe_id', ''))
            jp_raw = src_map.get(fid, '')
            jp_clean = TAG_RE.sub('', jp_raw).strip()
            ko_msg = r.get('message', '')
            jp_t = A.classify_jp(jp_raw)
            ko_t = A.classify_ko(ko_msg)
            fp = A.check_fp_clash(ko_msg, ko_t)

            need = False
            if ko_t == 'polite' and jp_t != 'polite':
                need = True
            elif jp_t == 'polite' and ko_t == 'casual':
                need = True
            elif fp is not None:
                need = True

            if need:
                targets.append({
                    'uid': f'battle:{f.name}:{fid}',
                    'scope': 'battle',
                    'source': 'battle-ko',
                    'file': f.name,
                    'scene': 'battle',
                    'ffbe_id': fid,
                    'jp_tone': jp_t,
                    'ko_tone': ko_t,
                    'fp_clash': fp,
                    'jp_pages': 0,
                    'jp': jp_clean,
                    'ko': ko_msg,
                })

    return targets


CORRECT_SYS = """당신은 모바일 RPG 《파이널 판타지 브레이브 엑스비어스(FFBE)》 한국어 대사 교정자입니다.
화자는 '피나(フィーナ)'입니다.

[절대 원칙]
1. 원문 최우선: 일본어 원문이 반말/보통체(〜の, 〜もん, 〜だよ, 〜だね, 〜かな, 〜ね, 〜よ, 〜て 등 여성어 포함)이면 피나의 성격에 맞는 밝고 친근한 한국어 반말(1인칭 '나/내', 어미 '~어/~아/~지/~야/~거든/~잖아/~네/~구나/~할게/~할래')로 교정하세요.
2. 원문이 명백한 경어(〜です, 〜ます, 〜ございます, 〜ください, 〜でしょうか 등)인 경우에만 자연스러운 존댓말(1인칭 '저/제', 해요체)을 유지/교정하세요.
3. 1인칭('나/내' vs '저/제')을 문장 어미(반말 vs 존댓말)와 반드시 일치시키세요.
4. 의미 누락·추가·과잉 의역 금지. 원문 의미를 정확히 보존하세요.
5. 구조 보존: '[PAGE]' 태그 개수와 위치, '\\n' 줄바꿈 감각을 유지하고, 고유명사(샤를로트, 악스타, 크리스탈, 파름, 파라디아, 졸다드, 올데리온, 베리어스, 그랑셸트, 파이사리스, 지크하르트, 마인 피나, 모그리, 레인, 라스웰, 리드, 니콜, 사쿠라, 제이크)를 절대 바꾸지 마세요.
6. 이미 원문 말투와 일치하고 자연스러운 문장은 수정하지 말고 그대로 반환하세요.

출력 형식: 반드시 JSON 객체 하나로만 응답하세요.
{"items": [{"uid": "...", "ko": "교정된 한국어"}]}"""


VERIFY_SYS = """당신은 FFBE 한국어 대사 적대적 검수관입니다. 화자는 '피나(フィーナ)'입니다.
입력으로 [uid, jp, before, after]가 주어집니다. 일본어 원문(jp)과 교정본(after)을 냉정하게 대조하여 아래 결함이 하나라도 있으면 REJECT하고 직접 고친 fix를 내세요.

[검수 기준]
1. 원문이 일본어 반말/보통체인데 after가 존댓말(~요/~습니다/~세요/~네요/~군요)이면 REJECT.
2. 원문이 일본어 명백한 경어(です/ます/ください 등)인데 after가 반말이면 REJECT.
3. 1인칭과 어미가 충돌하면 REJECT (예: 반말인데 '저/제', 존댓말인데 '나/내').
4. 원문 의미 누락·왜곡·부자연스러운 한국어 번역이면 REJECT.
5. '[PAGE]' 개수가 before/원문과 달라졌거나 고유명사를 훼손했으면 REJECT.

문제가 전혀 없으면 status를 "OK"로, 결함이 있으면 "REJECT"와 수정문 "fix"를 반환하세요.
반드시 JSON 객체 하나로만 응답하세요:
{"items": [{"uid": "...", "status": "OK"|"REJECT", "reason": "짧은 사유(OK면 빈문자)", "fix": "REJECT일 때만 수정문"}]}"""


def load_jsonl_map(path: Path) -> dict[str, dict]:
    res = {}
    if path.exists():
        for line in path.read_text(encoding='utf-8').splitlines():
            if line.strip():
                obj = json.loads(line)
                res[obj['uid']] = obj
    return res


def append_jsonl(path: Path, items: list[dict]):
    with path.open('a', encoding='utf-8') as f:
        for it in items:
            f.write(json.dumps(it, ensure_ascii=False) + '\n')


def run_correct(key: str, targets: list[dict], out_path: Path):
    done = load_jsonl_map(out_path)
    todo = [t for t in targets if t['uid'] not in done]
    print(f'[correct] total={len(targets)}, already_done={len(done)}, todo={len(todo)}')
    if not todo:
        return

    batches = [todo[i:i + 20] for i in range(0, len(todo), 20)]

    def worker(batch):
        user_payload = [
            {'uid': t['uid'], 'jp': t['jp'], 'ko': t['ko'], 'jp_tone_hint': t['jp_tone']}
            for t in batch
        ]
        res = chat_json(key, 'ds-flash', CORRECT_SYS, json.dumps(user_payload, ensure_ascii=False))
        by_uid = {it['uid']: it['ko'] for it in res.get('items', []) if isinstance(it, dict) and 'uid' in it and 'ko' in it}
        out_items = []
        for t in batch:
            new_ko = by_uid.get(t['uid'], t['ko'])
            out_items.append({**t, 'after_flash': new_ko})
        return out_items

    with concurrent.futures.ThreadPoolExecutor(max_workers=6) as ex:
        futs = [ex.submit(worker, b) for b in batches]
        for idx, fut in enumerate(concurrent.futures.as_completed(futs), 1):
            items = fut.result()
            append_jsonl(out_path, items)
            if idx % 10 == 0 or idx == len(batches):
                print(f'  [correct] {idx}/{len(batches)} batches done', flush=True)


def run_verify(key: str, flash_map: dict[str, dict], out_path: Path):
    done = load_jsonl_map(out_path)
    todo = [v for k, v in flash_map.items() if k not in done]
    print(f'[verify-haiku] total={len(flash_map)}, already_done={len(done)}, todo={len(todo)}')
    if not todo:
        return

    batches = [todo[i:i + 25] for i in range(0, len(todo), 25)]

    def worker(batch):
        user_payload = [
            {'uid': t['uid'], 'jp': t['jp'], 'before': t['ko'], 'after': t['after_flash']}
            for t in batch
        ]
        res = chat_json(key, 'anthropic/claude-haiku-4-5', VERIFY_SYS, json.dumps(user_payload, ensure_ascii=False))
        by_uid = {it['uid']: it for it in res.get('items', []) if isinstance(it, dict) and 'uid' in it}
        out_items = []
        for t in batch:
            v = by_uid.get(t['uid'], {})
            status = v.get('status', 'OK')
            fix = v.get('fix', '')
            final_ko = fix if (status == 'REJECT' and fix.strip()) else t['after_flash']
            out_items.append({
                **t,
                'haiku_status': status,
                'haiku_reason': v.get('reason', ''),
                'haiku_fix': fix,
                'final_ko': final_ko,
            })
        return out_items

    with concurrent.futures.ThreadPoolExecutor(max_workers=4) as ex:
        futs = [ex.submit(worker, b) for b in batches]
        for idx, fut in enumerate(concurrent.futures.as_completed(futs), 1):
            items = fut.result()
            append_jsonl(out_path, items)
            if idx % 10 == 0 or idx == len(batches):
                print(f'  [verify-haiku] {idx}/{len(batches)} batches done', flush=True)


def run_mechanical_checks(verified: list[dict]) -> dict:
    issues = Counter()
    bad_rows = []
    for r in verified:
        ko = r['final_ko']
        row_bad = []
        if not ko.strip():
            issues['empty'] += 1
            row_bad.append('empty')
        if r['scope'] == 'story' and ko.count('[PAGE]') != r['jp_pages']:
            issues['page_mismatch'] += 1
            row_bad.append(f"page({r['jp_pages']}!={ko.count('[PAGE]')})")
        if DUP_TAG_RE.match(ko):
            issues['dup_tag'] += 1
            row_bad.append('dup_tag')
        if A.JP_CHAR.search(ko):
            issues['jp_left'] += 1
            row_bad.append('jp_left')
        for w in OLD_TERMS:
            if w in ko:
                issues[f'old_term:{w}'] += 1
                row_bad.append(f'old_term:{w}')
        if EXT_NO_B.search(ko) or EXT_WITH_B.search(ko):
            issues['josa_clash'] += 1
            row_bad.append('josa_clash')
        ko_t = A.classify_ko(ko)
        fp = A.check_fp_clash(ko, ko_t)
        if fp:
            issues[f'fp:{fp}'] += 1
            row_bad.append(f'fp:{fp}')
        if row_bad:
            bad_rows.append((r['uid'], row_bad, ko[:60]))
    return {'counts': dict(issues), 'bad_rows': bad_rows}


def apply_verified(verified: list[dict]) -> int:
    by_file: dict[Path, dict[str, str]] = {}
    for r in verified:
        if r['final_ko'] == r['ko']:
            continue
        if r['scope'] == 'story':
            p = ROOT / 'translations' / r['source'] / 'gt_output' / r['file']
        else:
            p = ROOT / 'translations/battle-ko/gt_output' / r['file']
        by_file.setdefault(p, {})[r['ffbe_id']] = r['final_ko']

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
    return changed_files


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--apply', action='store_true')
    args = ap.parse_args()

    OUT_DIR.mkdir(parents=True, exist_ok=True)
    ensure_gateway()
    key = load_gateway_key()

    targets_p = OUT_DIR / 'fina_targets.jsonl'
    if targets_p.exists():
        targets = list(load_jsonl_map(targets_p).values())
        print(f'[extract] loaded {len(targets)} targets from {targets_p.name}')
    else:
        targets = extract_targets()
        append_jsonl(targets_p, targets)
        print(f'[extract] extracted {len(targets)} targets')

    flash_p = OUT_DIR / 'fina_ds_flash.jsonl'
    run_correct(key, targets, flash_p)
    flash_map = load_jsonl_map(flash_p)

    ver_p = OUT_DIR / 'fina_verified.jsonl'
    run_verify(key, flash_map, ver_p)
    verified = list(load_jsonl_map(ver_p).values())

    reject_cnt = sum(1 for r in verified if r.get('haiku_status') == 'REJECT')
    reject_rate = (reject_cnt / len(verified) * 100) if verified else 0.0
    mech = run_mechanical_checks(verified)

    print(f'[summary] verified={len(verified)}, haiku_REJECT={reject_cnt} ({reject_rate:.1f}%)')
    print(f'[mech-checks] {mech["counts"]}')
    for b in mech['bad_rows'][:10]:
        print('  bad:', b)

    if reject_rate > 30.0:
        print('ABORT: Haiku REJECT rate > 30% — review before applying!')
        sys.exit(2)

    if args.apply:
        if mech['counts'].get('empty') or mech['counts'].get('page_mismatch') or mech['counts'].get('dup_tag'):
            print('ABORT: structural check failed in mech-checks!')
            sys.exit(3)
        n_files = apply_verified(verified)
        print(f'[apply] updated {n_files} files')


if __name__ == '__main__':
    main()
