# -*- coding: utf-8 -*-
"""v5 4단계 — 후보 최종본 다시 읽기 + 대조(일본어 잔존·오자·비일본어 보존).

  python -I -X utf8 pipeline/v5_check.py [--names a,b]

v4와 다른 점
  - 대상은 popup_ko_v5 가 아니라 work/v5/cand/<name>_<tag>.png 이다.
  - 다시 읽기 요청에 비일본어 상자도 포함하고, 원본(work/v5/read 의 ja)과 대조해
    비일본어(숫자, HP, LIMIT, 영어)가 바뀌었는지 기록한다. 바뀐 상자는 단독으로 다시 읽어 확인한다.
  - 일본어 후보(가나/한자 잔존, 정규화 편집거리 2 이상)는 v4처럼 단독 확인한다.
출력: work/v5/check/<name>_<tag>.json, work/v5/confirm/<name>_<tag>.json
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
import v5_common as C  # noqa: E402
import v5_gap as G     # noqa: E402

REREAD_PROMPT = (
    'The first image is a translated game tutorial popup with numbered red boxes (Korean text). '
    'The second image is a stacked collection of cropped snippets: each snippet has a large number on a '
    'black strip at its left, which is the red box id it was cropped from. '
    'For every box id, transcribe ONLY the text that belongs to that box (the line inside the red box). '
    'Other lines may appear at the edges of the snippet — ignore them. '
    'Copy the characters exactly as seen, including spaces and punctuation. '
    'is_japanese = true if the visible text still contains any kana or kanji. '
    'Reply ONLY with a JSON array [{"id":1,"ja":"...","is_japanese":false}, ...] '
    'covering every box id exactly once, in ascending id order.'
)

CONFIRM_PROMPT = (
    'This crop shows one box of a translated game tutorial popup. '
    'Transcribe ONLY the line inside the red box, exactly as seen, including spaces and punctuation. '
    'is_japanese = true if the visible text still contains any kana or kanji. '
    'Reply ONLY with a JSON array with one object: [{"id":%d,"ja":"...","is_japanese":false}].'
)

PUNCT_FOLD = str.maketrans({
    '・': '·', 'ㆍ': '·', '•': '·', '‧': '·',
    '！': '!', '？': '?', '、': ',', '。': '.', '：': ':', '；': ';',
    '（': '(', '）': ')', '［': '[', '］': ']', '｛': '{', '｝': '}',
    '～': '~', '〜': '~', '－': '-', '―': '-', '—': '-',
    '「': '"', '」': '"', '『': '"', '』': '"', '“': '"', '”': '"',
    '‘': "'", '’': "'", '…': '.', '⋯': '.', '·': '·',
})


def norm(s):
    s = unicodedata.normalize('NFKC', s or '')
    s = s.replace('…', '...').replace('⋯', '...')
    s = re.sub(r'[\s​‌‍﻿]+', '', s)
    return s.translate(PUNCT_FOLD)


def need_regen(expected, drawn):
    if C.JA_RE.search(drawn or ''):
        return True, 'ja'
    if C.levenshtein(norm(expected), norm(drawn)) >= 2:
        return True, 'ed'
    return False, ''


def page_boxes(name):
    return C.merged_boxes(name)


def build_request(name, image_path):
    comp = C.over_bg(C.Image.open(image_path))
    boxes = page_boxes(name)
    ids = [b['id'] for b in boxes]
    ov = C.draw_boxes(comp, boxes)
    C.OVKEY_D.mkdir(parents=True, exist_ok=True)
    ov.save(C.OVKEY_D / (Path(image_path).stem + '.png'), format='PNG')
    crops = [C.crop_pad_xy(comp, b, 32, 10) for b in boxes]
    montage = C.build_montage(crops, ids)
    parts = [C.img_part(ov), C.img_part(montage),
             {'text': REREAD_PROMPT + '\nBox ids: ' + json.dumps(ids)}]
    req = {'contents': [{'role': 'user', 'parts': parts}],
           'generationConfig': {'thinkingConfig': {'thinkingLevel': 'low'}}}
    return req, boxes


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


def _reread_normal(name, image_path):
    req, _ = build_request(name, image_path)
    resp = C.gemini_call(C.READ_MODEL, req['contents'][0]['parts'], name + ':reread',
                         thinking=True, timeout=300, stage='reread')
    return _parse_drawn(C.gemini_text(resp))


def reread_all(items):
    """items: [(name, tag, path)] → {(name,tag): {id: {text,is_japanese}}}"""
    reqs, meta = [], {}
    for n, tag, path in items:
        req, boxes = build_request(n, path)
        key = n if tag == 'v0' else '%s_%s' % (n, tag)
        reqs.append((key, req))
        meta[key] = (n, tag, path)
    out = {}
    try:
        results, info = C.batch_run(C.READ_MODEL, reqs, 'v5 check reread', interval=60, max_wait=1800)
        C.note('check 재읽기 배치: %s %.0f초' % (info['name'], info['waited']))
        for key, (n, tag, path) in meta.items():
            r = results.get(key)
            resp = (r or {}).get('response') if r else None
            if not resp:
                C.log('  ! %s[%s] 재읽기 배치 응답 없음 → 일반 호출' % (n, tag))
                out[(n, tag)] = _reread_normal(n, path)
                continue
            C.usage_add(key + ':reread', resp.get('usageMetadata'), C.READ_MODEL,
                        stage='reread', batch=True)
            dm = _parse_drawn(C.gemini_text(resp))
            if not dm:
                C.log('  ! %s[%s] 재읽기 파싱 실패/빈 응답 → 일반 호출' % (n, tag))
                dm = _reread_normal(n, path)
            out[(n, tag)] = dm
    except (C.BatchTimeout, C.BatchFailed, C.HttpError) as e:
        C.log('  ! 재읽기 배치 실패/초과(%s) → 일반 호출' % e)
        C.note('check 재읽기 배치 실패/초과: %s → 일반 호출' % e)
        for n, tag, path in items:
            out[(n, tag)] = _reread_normal(n, path)
    return out


def confirm_all(cands):
    """cands: [(name, tag, path, bid, expected)] → {(name,tag,bid): {text,is_japanese,regen,reason}}"""
    reqs, meta, comps = [], {}, {}
    for n, tag, path, bid, exp in cands:
        ck = (n, tag)
        if ck not in comps:
            comps[ck] = C.over_bg(C.Image.open(path))
        b = {b2['id']: b2 for b2 in C.load_boxes(n)}.get(bid)
        if not b:
            continue
        crop = C.crop_pad(comps[ck], b, 6)
        key = '%s|%s|%d' % (n, tag, bid)
        reqs.append((key, {'contents': [{'role': 'user', 'parts': [
            C.img_part(crop), {'text': CONFIRM_PROMPT % bid}]}],
            'generationConfig': {'thinkingConfig': {'thinkingLevel': 'low'}}}))
        meta[key] = (n, tag, bid, exp)
    if not reqs:
        return {}
    C.note('단독 확인 배치 %d개 제출' % len(reqs))
    out = {}
    try:
        results, info = C.batch_run(C.READ_MODEL, reqs, 'v5 check confirm',
                                    interval=60, max_wait=1200)
    except (C.BatchTimeout, C.BatchFailed, C.HttpError) as e:
        C.log('  ! 단독 확인 배치 실패/초과(%s) — 후보를 재생성하지 않는다' % e)
        C.note('단독 확인 배치 실패/초과: %s — 재생성 안 함' % e)
        return {}
    for key, (n, tag, bid, exp) in meta.items():
        r = results.get(key)
        resp = (r or {}).get('response') if r else None
        if not resp:
            out[(n, tag, bid)] = {'text': '', 'is_japanese': False, 'regen': False,
                                  'reason': 'no-response'}
            continue
        C.usage_add('%s_%s:confirm%d' % (n, tag, bid), resp.get('usageMetadata'), C.READ_MODEL,
                    stage='confirm', batch=True)
        got = _parse_drawn(C.gemini_text(resp))
        d = got.get(bid) or {}
        text = str(d.get('text') or '')
        regen, why = need_regen(exp, text)
        out[(n, tag, bid)] = {'text': text, 'is_japanese': bool(d.get('is_japanese')),
                              'regen': bool(regen), 'reason': why}
    return out


def check_candidates(items):
    """items: [(name, tag, path)] → {(name,tag): check dict}"""
    drawn = reread_all(items)
    checks, cands = {}, []
    for n, tag, path in items:
        boxes = page_boxes(n)
        comp = C.over_bg(C.Image.open(path))
        gaps = G.detect_gaps(np.asarray(comp, dtype=np.uint8), boxes)
        trans = C.read_json(C.TRANS_D / (n + '.json'), []) or []
        dm = drawn.get((n, tag), {})
        recs, nonja = [], []
        for t in trans:
            g = dm.get(t['id'])
            dtext = g['text'] if g else ''
            ja_res = bool(C.JA_RE.search(dtext)) or bool(g and g.get('is_japanese'))
            recs.append({'id': t['id'], 'expected': t['ko'], 'drawn': dtext,
                         'ed_norm': C.levenshtein(norm(t['ko']), norm(dtext)),
                         'japanese_residue': ja_res,
                         'candidate': bool(ja_res or
                                           C.levenshtein(norm(t['ko']), norm(dtext)) >= 2),
                         'reason': 'ja' if ja_res else (
                             'ed' if C.levenshtein(norm(t['ko']), norm(dtext)) >= 2 else '')})
        for b in boxes:
            if b['is_japanese']:
                continue
            g = dm.get(b['id'])
            dtext = g['text'] if g else ''
            changed = bool(norm(b['ja']) != norm(dtext))
            nonja.append({'id': b['id'], 'expected': b['ja'], 'drawn': dtext,
                          'changed': changed, 'unreadable': not dtext})
        for r in recs:
            if r['candidate']:
                cands.append((n, tag, path, r['id'], r['expected']))
        for r in nonja:
            if r['changed']:
                cands.append((n, tag, path, r['id'], r['expected']))
        checks[(n, tag)] = {
            'name': n, 'tag': tag, 'image': str(path),
            'ja_boxes': sum(1 for b in boxes if b['is_japanese']),
            'gaps_found_at_final': len((C.read_json(C.META_D / ('%s_final_%s.json' % (n, tag)), {}) or {}).get('gaps_found', [])),
            'gaps_fixed_at_final': len((C.read_json(C.META_D / ('%s_final_%s.json' % (n, tag)), {}) or {}).get('gaps_fixed', [])),
            'gaps_remaining': gaps,
            'compare': recs,
            'candidates': [r['id'] for r in recs if r['candidate']],
            'unreadable_boxes': [r['id'] for r in recs if not r['drawn']],
            'japanese_residue': [r['id'] for r in recs if r['japanese_residue']],
            'nonja': nonja,
            'nonja_changed_initial': [r['id'] for r in nonja if r['changed']],
        }
    confirmed = confirm_all(cands) if cands else {}
    for n, tag, path in items:
        chk = checks[(n, tag)]
        conf = {}
        for (nn, tt, bid), v in confirmed.items():
            if nn == n and tt == tag:
                conf[bid] = v
        chk['confirmed'] = conf
        exp_j = {r['id']: r['expected'] for r in chk['compare']}
        exp_n = {r['id']: r['expected'] for r in chk['nonja']}
        regen_boxes = [bid for bid, v in conf.items() if bid in exp_j and v.get('regen')]
        nonja_changed = [bid for bid, v in conf.items()
                         if bid in exp_n and v.get('reason') != 'no-response'
                         and norm(exp_n[bid]) != norm(v.get('text') or '')]
        chk['regen_boxes'] = sorted(regen_boxes)
        chk['nonja_changed'] = sorted(nonja_changed)
        for r in chk['nonja']:
            if r['id'] in conf:
                r['confirmed'] = conf[r['id']]['text']
        C.write_json(C.CONFIRM_D / ('%s_%s.json' % (n, tag)), {
            str(k): v for k, v in conf.items()})
        C.write_json(C.CHECK_D / ('%s_%s.json' % (n, tag)), chk)
        C.log('  check %s[%s]: 후보 %d → 오자 %d, 비일본어 변경 %d, ja 잔존 %d, gaps %d'
              % (n, tag, len(chk['candidates']), len(chk['regen_boxes']),
                 len(chk['nonja_changed']), len(chk['japanese_residue']),
                 len(chk['gaps_remaining'])))
        C.note('check %s[%s]: 후보 %d 오자 %d 비일본어 %d ja_left %d'
               % (n, tag, len(chk['candidates']), len(chk['regen_boxes']),
                  len(chk['nonja_changed']), len(chk['japanese_residue'])))
        for r in chk['compare']:
            if r['candidate']:
                c = conf.get(r['id'], {})
                C.log('    ja id=%s ed=%d reason=%s confirm=%s exp=%r drawn=%r conf=%r'
                      % (r['id'], r['ed_norm'], r['reason'], c.get('reason'),
                         r['expected'][:40], r['drawn'][:40], c.get('text', '')[:40]))
        for r in chk['nonja']:
            if r['id'] in chk['nonja_changed']:
                c = conf.get(r['id'], {})
                C.log('    nonja id=%s exp=%r drawn=%r conf=%r'
                      % (r['id'], r['expected'][:40], r['drawn'][:40], c.get('text', '')[:40]))
    return checks


def needs_regen(chk):
    return bool(chk.get('regen_boxes') or chk.get('nonja_changed'))


def score(chk):
    return (len(chk.get('regen_boxes') or []) + len(chk.get('nonja_changed') or []),
            len(chk.get('japanese_residue') or []),
            len(chk.get('unreadable_boxes') or []))


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--names', default=','.join(C.NAMES))
    ap.add_argument('--tag', default='v0')
    a = ap.parse_args()
    C.ensure_dirs()
    items = []
    for n in [x.strip() for x in a.names.split(',') if x.strip()]:
        p = C.CAND_D / ('%s_%s.png' % (n, a.tag))
        if p.exists():
            items.append((n, a.tag, p))
    check_candidates(items)


if __name__ == '__main__':
    main()
