# -*- coding: utf-8 -*-
"""v4 5단계 — 자동 점검: 글자 간격 검사 + 다시 읽어 대조(엄격한 재생성 조건).

  python -I -X utf8 pipeline/v4_check.py [--names a,b]
  python -I -X utf8 pipeline/v4_check.py --selftest

v3와 다른 점
  - 다시 읽기도 상자 모음 그림 1장으로 한다(그림 입력 2장).
  - 비교 전 정규화: 공백·줄바꿈 제거, NFKC(전각/반각), 부호 변형 접기.
  - 재생성 후보는 (a) 가나/한자 잔존 또는 (b) 정규화 편집거리 2 이상일 때만.
  - 후보는 그 상자만 여유 6px로 잘라 단독으로 다시 읽고, 거기서도 (a)/(b)일 때만 최종 재생성.
출력: work/v4/check/<name>.json, work/v4/confirm/<name>.json
"""
import argparse
import json
import re
import sys
import unicodedata
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parent
if str(HERE) not in sys.path:
    sys.path.insert(0, str(HERE))
import v4_common as C  # noqa: E402
import v4_gap as G     # noqa: E402

REREAD_PROMPT = (
    'The first image is a translated game tutorial popup with numbered red boxes (Korean text). '
    'The second image is a stacked collection of cropped snippets: each snippet has a large number on a '
    'black strip at its left, which is the red box id it was cropped from. '
    'For every box id, transcribe ONLY the text that belongs to that box (the line inside the red box). '
    'Other lines may appear at the edges of the snippet — ignore them. '
    'Copy the characters exactly as seen (Korean), including spaces and punctuation. '
    'is_japanese = true if the visible text still contains any kana or kanji. '
    'Reply ONLY with a JSON array [{"id":1,"ja":"...","is_japanese":false}, ...] '
    'covering every box id exactly once, in ascending id order.'
)

CONFIRM_PROMPT = (
    'This crop shows one box of a translated game tutorial popup (Korean text). '
    'Transcribe ONLY the line inside the red box, exactly as seen, including spaces and punctuation. '
    'is_japanese = true if the visible text still contains any kana or kanji. '
    'Reply ONLY with a JSON array with one object: [{"id":%d,"ja":"...","is_japanese":false}].'
)

# 부호 변형은 뜻이 아니라 표기 차이이므로 비교에서만 접는다.
PUNCT_FOLD = str.maketrans({
    '・': '·', 'ㆍ': '·', '•': '·', '‧': '·',
    '！': '!', '？': '?', '、': ',', '。': '.', '：': ':', '；': ';',
    '（': '(', '）': ')', '［': '[', '］': ']', '｛': '{', '｝': '}',
    '～': '~', '〜': '~', '－': '-', '―': '-', '—': '-', '―': '-',
    '「': '"', '」': '"', '『': '"', '』': '"', '“': '"', '”': '"',
    '‘': "'", '’': "'", '…': '.', '⋯': '.', '·': '·',
})


def norm(s):
    s = unicodedata.normalize('NFKC', s or '')
    s = s.replace('…', '...').replace('⋯', '...')
    s = re.sub(r'[\s​‌‍﻿]+', '', s)
    return s.translate(PUNCT_FOLD)


def need_regen(expected, drawn):
    """(a) 가나/한자 잔존, (b) 정규화 편집거리 2 이상 — 둘 중 하나면 True."""
    if C.JA_RE.search(drawn or ''):
        return True, 'ja'
    if C.levenshtein(norm(expected), norm(drawn)) >= 2:
        return True, 'ed'
    return False, ''


def page_boxes(name):
    coords = {b['id']: b for b in C.load_boxes(name)}
    reads = C.read_json(C.READ_D / (name + '.json'), []) or []
    boxes = []
    for r in reads:
        c = coords.get(r['id'])
        if not c:
            continue
        boxes.append({'id': c['id'], 'x': c['x'], 'y': c['y'], 'w': c['w'], 'h': c['h'],
                      'is_japanese': bool(r.get('is_japanese'))})
    return boxes


def build_request(name):
    comp = C.over_bg(C.Image.open(C.KO_V4 / (name + '.png')))
    boxes = page_boxes(name)
    ids = [b['id'] for b in boxes]
    ov = C.draw_boxes(comp, boxes)
    C.OVKO_D.mkdir(parents=True, exist_ok=True)
    ov.save(C.OVKO_D / (name + '.png'), format='PNG')
    crops = [C.crop_pad_xy(comp, b, 32, 10) for b in boxes]
    montage = C.build_montage(crops, ids)
    parts = [C.img_part(ov), C.img_part(montage),
             {'text': REREAD_PROMPT + '\nBox ids: ' + json.dumps(ids)}]
    req = {'contents': [{'role': 'user', 'parts': parts}],
           'generationConfig': {'thinkingConfig': {'thinkingLevel': 'low'}}}
    return req, boxes, montage.size


def _reread_normal(name):
    req, boxes, mont = build_request(name)
    resp = C.gemini_call(C.READ_MODEL, req['contents'][0]['parts'], name + ':reread',
                         thinking=True, timeout=300, stage='reread')
    return _parse_drawn(C.gemini_text(resp))


def _parse_drawn(text):
    got = {}
    try:
        arr = C.parse_json_array(text)
    except SystemExit:
        return got
    for it in arr:
        try:
            i = int(it.get('id'))
        except (TypeError, ValueError):
            continue
        got[i] = {'text': str(it.get('ja') or '').strip(),
                  'is_japanese': bool(it.get('is_japanese'))}
    return got


def reread_all(names):
    """다시 읽기를 한 배치로. 반환: {name: {id: {text,is_japanese}}}"""
    reqs, meta = [], {}
    for n in names:
        req, boxes, mont = build_request(n)
        reqs.append((n, req))
        meta[n] = boxes
    out = {}
    try:
        results, info = C.batch_run(C.READ_MODEL, reqs, 'v4 check reread', interval=60, max_wait=1800)
        C.note('check 재읽기 배치: %s %.0f초' % (info['name'], info['waited']))
        for n, req in reqs:
            r = results.get(n)
            resp = (r or {}).get('response') if r else None
            if not resp:
                C.log('  ! %s 재읽기 배치 응답 없음 → 일반 호출' % n)
                out[n] = _reread_normal(n)
                continue
            C.usage_add(n + ':reread', resp.get('usageMetadata'), C.READ_MODEL,
                        stage='reread', batch=True)
            dm = _parse_drawn(C.gemini_text(resp))
            if not dm:
                C.log('  ! %s 재읽기 파싱 실패/빈 응답 → 일반 호출' % n)
                dm = _reread_normal(n)
            out[n] = dm
    except (C.BatchTimeout, C.BatchFailed, C.HttpError) as e:
        C.log('  ! 재읽기 배치 실패/초과(%s) → 일반 호출' % e)
        C.note('check 재읽기 배치 실패/초과: %s → 일반 호출' % e)
        for n in names:
            out[n] = _reread_normal(n)
    return out


def confirm_all(cands):
    """cands: [(name, id, expected, drawn)]. 후보 상자만 여유 6px로 단독 재읽기(배치).

    반환: {(name,id): {'text','is_japanese','regen','reason'}}"""
    reqs, meta = [], {}
    comps = {}
    for n, bid, exp, drawn in cands:
        if n not in comps:
            comps[n] = C.over_bg(C.Image.open(C.KO_V4 / (n + '.png')))
        b = {b2['id']: b2 for b2 in C.load_boxes(n)}.get(bid)
        if not b:
            continue
        crop = C.crop_pad(comps[n], b, 6)
        key = '%s|%d' % (n, bid)
        reqs.append((key, {'contents': [{'role': 'user', 'parts': [
            C.img_part(crop), {'text': CONFIRM_PROMPT % bid}]}],
            'generationConfig': {'thinkingConfig': {'thinkingLevel': 'low'}}}))
        meta[key] = (n, bid, exp)
    if not reqs:
        return {}
    C.note('단독 확인 배치 %d개 제출' % len(reqs))
    out = {}
    try:
        results, info = C.batch_run(C.READ_MODEL, reqs, 'v4 check confirm',
                                    interval=60, max_wait=1200)
    except (C.BatchTimeout, C.BatchFailed, C.HttpError) as e:
        C.log('  ! 단독 확인 배치 실패/초과(%s) — 후보를 재생성하지 않는다' % e)
        C.note('단독 확인 배치 실패/초과: %s — 재생성 안 함' % e)
        return {}
    for key, (n, bid, exp) in meta.items():
        r = results.get(key)
        resp = (r or {}).get('response') if r else None
        if not resp:
            out[(n, bid)] = {'text': '', 'is_japanese': False, 'regen': False,
                             'reason': 'no-response'}
            continue
        C.usage_add(n + ':confirm%d' % bid, resp.get('usageMetadata'), C.READ_MODEL,
                    stage='confirm', batch=True)
        got = _parse_drawn(C.gemini_text(resp))
        d = got.get(bid) or {}
        text = str(d.get('text') or '')
        ja = bool(d.get('is_japanese')) or bool(C.JA_RE.search(text))
        regen, why = need_regen(exp, text)
        out[(n, bid)] = {'text': text, 'is_japanese': ja,
                         'regen': bool(regen), 'reason': why}
    return out


def compare_page(name, drawn_map):
    trans = C.read_json(C.TRANS_D / (name + '.json'), []) or []
    recs = []
    for t in trans:
        exp = t['ko']
        g = drawn_map.get(t['id'])
        drawn = g['text'] if g else ''
        ja_res = bool(C.JA_RE.search(drawn)) or bool(g and g.get('is_japanese'))
        ed = C.levenshtein(norm(exp), norm(drawn))
        cand, why = need_regen(exp, drawn)
        recs.append({'id': t['id'], 'expected': exp, 'drawn': drawn,
                     'ed_norm': ed, 'japanese_residue': ja_res,
                     'candidate': bool(cand), 'reason': why})
    return recs


def check_all(names, confirm=True):
    names = [n for n in names if (C.KO_V4 / (n + '.png')).exists()]
    if not names:
        return {}
    drawn = reread_all(names)
    checks = {}
    cands = []
    for n in names:
        boxes = page_boxes(n)
        comp = C.over_bg(C.Image.open(C.KO_V4 / (n + '.png')))
        gaps = G.detect_gaps(np.asarray(comp, dtype=np.uint8), boxes)
        recs = compare_page(n, drawn.get(n, {}))
        for r in recs:
            if r['candidate']:
                cands.append((n, r['id'], r['expected'], r['drawn']))
        compose_meta = C.read_json(C.META_D / (n + '_compose.json'), {}) or {}
        checks[n] = {
            'name': n,
            'ja_boxes': sum(1 for b in boxes if b['is_japanese']),
            'read_suspicious': len((C.read_json(C.META_D / (n + '_read.json'), {}) or {}).get('suspicious', [])),
            'gaps_found_at_compose': len(compose_meta.get('gaps_found', [])),
            'gaps_fixed_at_compose': len(compose_meta.get('gaps_fixed', [])),
            'gaps_remaining': gaps,
            'compare': recs,
            'candidates': [r['id'] for r in recs if r['candidate']],
            'unreadable_boxes': [r['id'] for r in recs if not r['drawn']],
            'japanese_residue': [r['id'] for r in recs if r['japanese_residue']],
        }
    confirmed = confirm_all(cands) if (confirm and cands) else {}
    for n in names:
        chk = checks[n]
        conf = {bid: v for (nn, bid), v in confirmed.items() if nn == n}
        chk['confirmed'] = conf
        chk['regen_boxes'] = [bid for bid, v in conf.items() if v.get('regen')]
        C.write_json(C.CONFIRM_D / (n + '.json'), conf)
        C.write_json(C.CHECK_D / (n + '.json'), chk)
        C.log('  check %s: gaps %d, 후보 %d → 단독 재생성 %d, ja_left %d'
              % (n, len(chk['gaps_remaining']), len(chk['candidates']),
                 len(chk['regen_boxes']), len(chk['japanese_residue'])))
        C.note('check %s: gaps %d 후보 %d 재생성 %d'
               % (n, len(chk['gaps_remaining']), len(chk['candidates']),
                  len(chk['regen_boxes'])))
        for r in chk['compare']:
            if r['candidate']:
                c = conf.get(r['id'], {})
                C.log('    id=%s ed=%d reason=%s confirm=%s exp=%r drawn=%r conf=%r'
                      % (r['id'], r['ed_norm'], r['reason'], c.get('reason'),
                         r['expected'][:40], r['drawn'][:40], c.get('text', '')[:40]))
    return checks


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--names', default=','.join(C.NAMES))
    ap.add_argument('--selftest', action='store_true')
    a = ap.parse_args()
    if a.selftest:
        raise SystemExit(G.selftest())
    C.ensure_dirs()
    check_all([n.strip() for n in a.names.split(',') if n.strip()])


if __name__ == '__main__':
    main()
