# -*- coding: utf-8 -*-
"""v4 1단계 — 일본어 원문 읽기(Batch API, 상자 모음 그림 1장).

  python -I -X utf8 pipeline/v4_read.py [--names a,b] [--force]

v3는 상자마다 잘라 낸 그림을 따로 붙여 요청 그림이 12~33장이었다(1회 1.4만~3.7만 토큰).
v4는 잘라 낸 상자를 번호 라벨과 함께 한 장으로 이어 붙여 요청 그림을 2장으로 줄인다.
  (1) 번호 덧그린 전체 그림  (2) 상자 모음 그림  (3) 텍스트
응답 [{id, ja, is_japanese}] → work/v4/read/<name>.json
상자 폭 대비 지나치게 긴 의심 상자는 그 상자만 잘라 한 배치로 다시 읽는다.
"""
import argparse
import json
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
if str(HERE) not in sys.path:
    sys.path.insert(0, str(HERE))
import v4_common as C  # noqa: E402

READ_PROMPT = (
    'The first image is a game tutorial popup screenshot with numbered red boxes. '
    'The second image is a stacked collection of cropped snippets: each snippet has a large number '
    'on a black strip at its left, and that number is the red box id the snippet was cropped from. '
    'For every box id, transcribe ONLY the characters visible inside that box snippet. '
    'Never take text from a neighbouring snippet; the snippet labelled N belongs to box N and nothing else. '
    'ja = the visible characters exactly as seen (copy them, do not translate). '
    'If a box has no characters (only an icon or artwork), use an empty string. '
    'is_japanese = true if the text contains at least one kana or kanji; katakana proper nouns count. '
    'Reply ONLY with a JSON array of objects [{"id":1,"ja":"...","is_japanese":true}, ...] '
    'covering every box id exactly once, in ascending id order.'
)

SINGLE_PROMPT = (
    'This crop shows one box of a game tutorial popup. '
    'Transcribe ONLY the characters visible inside it, exactly as seen; do not translate and do not guess. '
    'is_japanese = true if it contains at least one kana or kanji. '
    'Reply ONLY with a JSON array with one object: [{"id":%d,"ja":"...","is_japanese":true}].'
)


def overlay_for(name, orig, boxes):
    p = C.OVERLAY_D / (name + '.png')
    if p.exists():
        return C.Image.open(p).convert('RGB')
    p.parent.mkdir(parents=True, exist_ok=True)
    ov = C.draw_boxes(orig, boxes)
    ov.save(p, format='PNG')
    return ov


def build_request(name):
    boxes = C.load_boxes(name)
    if not boxes:
        raise SystemExit('%s: work/boxes/%s.json 없음' % (name, name))
    orig = C.over_bg(C.Image.open(C.POPUP / (name + '.png')))
    overlay = overlay_for(name, orig, boxes)
    ids = [b['id'] for b in boxes]
    crops = [C.crop_pad(orig, b, 4) for b in boxes]
    montage = C.build_montage(crops, ids)
    parts = [C.img_part(overlay), C.img_part(montage),
             {'text': READ_PROMPT + '\nBox ids: ' + json.dumps(ids)}]
    req = {'contents': [{'role': 'user', 'parts': parts}],
           'generationConfig': {'thinkingConfig': {'thinkingLevel': 'low'}}}
    return req, boxes, montage.size


def parse_items(text, ids):
    arr = C.parse_json_array(text)
    got = {}
    for it in arr:
        try:
            i = int(it.get('id'))
        except (TypeError, ValueError):
            continue
        got[i] = {'id': i, 'ja': str(it.get('ja') or '').strip(),
                  'is_japanese': bool(it.get('is_japanese'))}
    return [got.get(i, {'id': i, 'ja': '', 'is_japanese': False}) for i in ids]


def save_read(name, items, boxes, mont_size, susp=None):
    C.write_json(C.READ_D / (name + '.json'), items)
    C.write_json(C.META_D / (name + '_read.json'),
                 {'suspicious': susp or [], 'boxes': len(boxes),
                  'ja_boxes': sum(1 for x in items if x['is_japanese']),
                  'montage': list(mont_size), 'method': 'montage2'})
    n_ja = sum(1 for x in items if x['is_japanese'])
    C.note('read %s: %d boxes, %d japanese, montage %s'
           % (name, len(items), n_ja, 'x'.join(map(str, mont_size))))


def _read_normal(name):
    req, boxes, mont = build_request(name)
    resp = C.gemini_call(C.READ_MODEL, req['contents'][0]['parts'], name + ':read',
                         thinking=True, timeout=300, stage='read')
    items = parse_items(C.gemini_text(resp), [b['id'] for b in boxes])
    save_read(name, items, boxes, mont)
    return items


def read_all(names, force=False):
    """캐시 없는 장을 한 배치로 읽는다. 30분 초과/실패한 장은 일반 호출로."""
    todo = [n for n in names if force or not (C.READ_D / (n + '.json')).exists()]
    if not todo:
        C.log('  read: 모두 캐시 있음')
        return
    reqs, meta = [], {}
    for n in todo:
        req, boxes, mont = build_request(n)
        reqs.append((n, req))
        meta[n] = (boxes, mont)
    try:
        results, info = C.batch_run(C.READ_MODEL, reqs, 'v4 read', interval=60, max_wait=1800)
        C.note('read 배치: %s %.0f초' % (info['name'], info['waited']))
        for n in todo:
            boxes, mont = meta[n]
            r = results.get(n)
            resp = (r or {}).get('response') if r else None
            if not resp:
                C.log('  ! %s 배치 응답 없음 → 일반 호출' % n)
                _read_normal(n)
                continue
            C.usage_add(n + ':read', resp.get('usageMetadata'), C.READ_MODEL,
                        stage='read', batch=True)
            try:
                items = parse_items(C.gemini_text(resp), [b['id'] for b in boxes])
            except SystemExit as e:
                C.log('  ! %s 응답 파싱 실패(%s) → 일반 호출' % (n, e))
                _read_normal(n)
                continue
            if not any(it['ja'] for it in items):
                C.log('  ! %s 응답이 전부 빈칸 → 일반 호출' % n)
                _read_normal(n)
                continue
            save_read(n, items, boxes, mont)
    except (C.BatchTimeout, C.BatchFailed, C.HttpError) as e:
        C.log('  ! read 배치 실패/초과(%s) → 일반 호출' % e)
        C.note('read 배치 실패/초과: %s → 일반 호출' % e)
        for n in todo:
            _read_normal(n)


def read_suspicious(names):
    """의심 상자를 한 배치로 다시 읽어 반영한다.

    의심 = (1) 폭 대비 지나치게 긴 ja  (2) ja 가 빈칸 — 상자 모음 그림에서 작은 글자를
    놓칠 수 있어 단독으로 다시 읽는다. 단독 읽기에서도 빈칸이면 그대로 둔다.
    """
    reqs, meta = [], {}
    page_susp = {}
    for n in names:
        items = C.read_json(C.READ_D / (n + '.json'), []) or []
        boxes = {b['id']: b for b in C.load_boxes(n)}
        orig = C.over_bg(C.Image.open(C.POPUP / (n + '.png')))
        prev = C.read_json(C.META_D / (n + '_read.json'), {}) or {}
        tried = set(prev.get('empty_checked') or [])
        susp = []
        for it in items:
            b = boxes.get(it['id'])
            if not b or b['h'] <= 0:
                continue
            ja = (it.get('ja') or '').strip()
            if not ja:
                if it['id'] in tried:          # 이미 단독 읽기로도 빈칸이던 상자
                    continue
                susp.append({'id': it['id'], 'ja': '', 'reason': 'empty',
                             'w': b['w'], 'h': b['h']})
                continue
            fit = b['w'] / (b['h'] * 0.6)
            if len(ja) > 2.0 * fit:
                susp.append({'id': it['id'], 'ja': ja, 'len': len(ja),
                             'fit': round(fit, 1), 'w': b['w'], 'h': b['h'],
                             'reason': 'long'})
        page_susp[n] = susp
        if not susp:
            continue
        m = dict(prev)
        m.update({'suspicious': susp, 'boxes': len(boxes),
                  'ja_boxes': sum(1 for x in items if x['is_japanese'])})
        C.write_json(C.META_D / (n + '_read.json'), m)
        for s in susp:
            key = '%s|%d' % (n, s['id'])
            parts = [C.img_part(C.crop_pad(orig, boxes[s['id']], 4)),
                     {'text': SINGLE_PROMPT % s['id']}]
            reqs.append((key, {'contents': [{'role': 'user', 'parts': parts}],
                               'generationConfig': {'thinkingConfig': {'thinkingLevel': 'low'}}}))
            meta[key] = (n, s['id'])
    if not reqs:
        return
    C.note('read 의심 상자 %d개 재확인 배치 제출' % len(reqs))
    try:
        results, info = C.batch_run(C.READ_MODEL, reqs, 'v4 read suspicious',
                                    interval=60, max_wait=1200)
    except (C.BatchTimeout, C.BatchFailed, C.HttpError) as e:
        C.log('  ! 의심 재확인 배치 실패(%s) — 건너뜀' % e)
        C.note('read 의심 재확인 배치 실패: %s — 건너뜀' % e)
        return
    for key, (n, bid) in meta.items():
        r = results.get(key)
        resp = (r or {}).get('response') if r else None
        if not resp:
            continue
        C.usage_add(n + ':read_fix%d' % bid, resp.get('usageMetadata'), C.READ_MODEL,
                    stage='read', batch=True)
        try:
            arr = C.parse_json_array(C.gemini_text(resp))
        except SystemExit:
            arr = []
        newja = None
        for it2 in arr:
            try:
                if int(it2.get('id')) != bid:
                    continue
            except (TypeError, ValueError):
                continue
            newja = str(it2.get('ja') or '').strip()
        if newja is None:
            continue
        items = C.read_json(C.READ_D / (n + '.json'), []) or []
        items = [({'id': it['id'], 'ja': newja,
                   'is_japanese': bool(C.JA_RE.search(newja))} if it['id'] == bid else it)
                 for it in items]
        C.write_json(C.READ_D / (n + '.json'), items)
        C.log('  read fix %s id=%d → %r' % (n, bid, newja[:40]))
    # 단독 읽기로도 빈칸인 상자는 이후 실행에서 다시 시도하지 않는다.
    for n, susp in page_susp.items():
        ids = {s['id'] for s in susp if s.get('reason') == 'empty'}
        if not ids:
            continue
        m = C.read_json(C.META_D / (n + '_read.json'), {}) or {}
        m['empty_checked'] = sorted(set(m.get('empty_checked') or []) | ids)
        C.write_json(C.META_D / (n + '_read.json'), m)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--names', default=','.join(C.NAMES))
    ap.add_argument('--force', action='store_true')
    a = ap.parse_args()
    C.ensure_dirs()
    names = [n.strip() for n in a.names.split(',') if n.strip()]
    read_all(names, a.force)
    read_suspicious(names)


if __name__ == '__main__':
    main()
