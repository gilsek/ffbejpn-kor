# -*- coding: utf-8 -*-
"""나머지 팝업 전체 실행 (2026-11-20). 파일럿 12장(v5 NAMES)과 닫기 버튼(tuto_close_btn)은 제외.

  python -I -X utf8 pipeline/full_run.py --stage read    # 3.5 Flash-Lite 배치, 40장 단위
  python -I -X utf8 pipeline/full_run.py --stage trans   # ds-flash 번역(v4) → 길이 줄이기(v5)
  python -I -X utf8 pipeline/full_run.py --stage gen     # Pro 배치 30장 단위 + 이상 과금 감시
  python -I -X utf8 pipeline/full_run.py --stage gen --limit 30   # 첫 묶음만

생성 안전장치: 응답마다 이미지 출력 토큰이 정확히 1120이고 이미지가 1장이어야 한다.
어긋난 응답이 하나라도 나오면 그 묶음 결과를 저장한 뒤 즉시 멈춘다(배치 다중 이미지 과금 버그 대응).
모든 단계는 이미 있는 결과를 다시 만들지 않는다.
"""
import argparse
import base64
import json
import sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import v5_common as C5  # noqa: E402

ROOT = HERE.parent
SKIP = set(C5.NAMES) | {'tuto_close_btn'}
LOG = ROOT / 'work' / 'full_run_log.md'


def all_names():
    return sorted(p.stem for p in (ROOT / 'popup_dec').glob('*.png') if p.stem not in SKIP)


def log(msg):
    print(msg, flush=True)
    with open(LOG, 'a', encoding='utf-8') as f:
        f.write(msg + '\n')


def chunks(xs, n):
    for i in range(0, len(xs), n):
        yield xs[i:i + n]


def stage_read(names):
    import v4_common as C4
    import v4_read as R
    C4.ensure_dirs()
    for part in chunks([n for n in names if not (C4.READ_D / (n + '.json')).exists()], 40):
        log('read 묶음 %d장: %s ~ %s' % (len(part), part[0], part[-1]))
        R.read_all(part)
        R.read_suspicious(part)
    miss = [n for n in names if not (C4.READ_D / (n + '.json')).exists()]
    log('read 완료, 빠진 장 %d %s' % (len(miss), miss[:10]))


def stage_trans(names):
    import v4_trans as T4
    import v5_trans as T5

    def one(n):
        try:
            T4.translate_page(n)
            return n, None
        except BaseException as e:  # noqa: BLE001 (SystemExit 포함)
            return n, str(e)[:200]

    with ThreadPoolExecutor(4) as ex:
        errs = [(n, e) for n, e in ex.map(one, names) if e]
    for n, e in errs:
        log('! trans 실패 %s: %s' % (n, e))
    C5.copy_seed()
    errs2 = []
    for n in names:
        if not (C5.TRANS_D / (n + '.json')).exists():
            continue
        try:
            T5.translate_page(n)
        except BaseException as e:  # noqa: BLE001
            errs2.append(n)
            log('! shorten 실패 %s: %s' % (n, str(e)[:200]))
    done = sum(1 for n in names if (C5.TRANS_D / (n + '.json')).exists())
    log('trans 완료 %d/%d, 실패 %d+%d' % (done, len(names), len(errs), len(errs2)))


def image_parts(resp):
    cand = (resp.get('candidates') or [{}])[0]
    return [p for p in ((cand.get('content') or {}).get('parts') or []) if p.get('inlineData')]


def image_tokens(meta):
    return sum(d.get('tokenCount', 0) for d in (meta or {}).get('candidatesTokensDetails', [])
               if d.get('modality') == 'IMAGE')


def stage_gen(names, limit=None, retry=False):
    import pro_v3 as P
    P.RAW.mkdir(parents=True, exist_ok=True)
    P.OUT.mkdir(parents=True, exist_ok=True)
    todo = [n for n in names if not (P.RAW / (n + '.png')).exists()]
    empty = []
    ready = []
    for n in todo:
        tr = C5.read_json(C5.TRANS_D / (n + '.json'))
        if tr is None:
            continue
        if not tr:
            empty.append(n)
            continue
        ready.append(n)
    for n in empty:  # 일본어 없음 → 원본 그대로
        C5.Image.open(C5.POPUP / (n + '.png')).save(P.OUT / (n + '.png'))
        log('gen %s: 일본어 없음, 원본 복사' % n)
    if limit:
        ready = ready[:limit]
    total = 0.0
    landscape = []
    for part in chunks(ready, 30):
        reqs = [(n, P.request(n)) for n in part]
        log('gen 묶음 %d장 제출: %s ~ %s' % (len(part), part[0], part[-1]))
        results, info = C5.batch_run(P.MODEL, reqs, 'full gen', interval=60, max_wait=7200)
        bad = []
        for n in part:
            r = results.get(n) or {}
            resp = r.get('response')
            if not resp:
                log('! %s 응답 없음: %s' % (n, r.get('error')))
                continue
            meta = resp.get('usageMetadata') or {}
            imgs = image_parts(resp)
            it = image_tokens(meta)
            (P.PRO / (n + '_usage.json')).write_text(json.dumps(meta, indent=1), encoding='utf-8')
            if len(imgs) != 1 or it != 1120:
                bad.append((n, len(imgs), it))
            if imgs:
                data = base64.b64decode(imgs[0]['inlineData']['data'])
                im = C5.Image.open(__import__('io').BytesIO(data))
                if im.height <= im.width:  # 가로로 나오면 레이아웃을 새로 짠 것(2026-11-20, 5장) → 버리고 재요청
                    log('! %s 가로 출력 %s — 저장 안 함' % (n, im.size))
                    landscape.append(n)
                else:
                    (P.RAW / (n + '.png')).write_bytes(data)
                    P.finalize(n)
            txt = (meta.get('candidatesTokenCount', 0) - it) + meta.get('thoughtsTokenCount', 0)
            total += (meta.get('promptTokenCount', 0) * 2 + txt * 12 + it * 120) / 1e6 * 0.5
        log('gen 묶음 완료 %.0f초, 누적 추정 $%.2f(배치 50%% 가정)' % (info['waited'], total))
        if bad:
            log('!!! 이상 응답 %s — 중단' % bad)
            return
    if landscape and not retry:
        log('가로 출력 %d장 재요청: %s' % (len(landscape), landscape))
        stage_gen(landscape, retry=True)
    elif landscape:
        log('!!! 재요청 뒤에도 가로 출력: %s' % landscape)
    log('gen 완료. 누적 추정 $%.2f' % total)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--stage', required=True, choices=['read', 'trans', 'gen'])
    ap.add_argument('--limit', type=int)
    ap.add_argument('--names', help='쉼표로 구분한 대상(지정 시 이것만)')
    a = ap.parse_args()
    names = a.names.split(',') if a.names else all_names()
    log('== %s 시작 (%d장)' % (a.stage, len(names)))
    {'read': stage_read, 'trans': stage_trans}.get(a.stage, lambda ns: stage_gen(ns, a.limit))(names)


if __name__ == '__main__':
    main()
