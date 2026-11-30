# -*- coding: utf-8 -*-
"""v3 5단계 — 자동 점검: 글자 간격 검사 + 다시 읽어 대조.

  python -I -X utf8 pipeline/v3_check.py [--names a,b]
  python -I -X utf8 pipeline/v3_check.py --selftest

출력: work/v3/check/<name>.json
"""
import argparse
import json
import re
import sys
from pathlib import Path

import numpy as np
from PIL import Image

HERE = Path(__file__).resolve().parent
if str(HERE) not in sys.path:
    sys.path.insert(0, str(HERE))
import v3_common as C  # noqa: E402
import v3_gap as G     # noqa: E402

REREAD_PROMPT = (
    'The first image is a translated game tutorial popup with numbered red boxes (Korean text). '
    'After it, for each box id the text "box id=N" is followed immediately by a cropped image around exactly that box. '
    'Transcribe ONLY the text that belongs to that box (the line inside the red box); other lines may appear at the edges '
    'of the crop — ignore them. '
    'Copy the characters exactly as seen (Korean), including spaces and punctuation. '
    'is_japanese = true if the visible text still contains any kana or kanji. '
    'Reply ONLY with a JSON array [{"id":1,"ja":"...","is_japanese":false}, ...] '
    'covering every box id exactly once, in ascending id order.'
)


def strip_space(s):
    return re.sub(r'\s+', '', s or '')


# 전각/반각 부호 차이는 뜻이 아니라 표기 차이이므로 재생성 판단에서만 접는다.
PUNCT_FOLD = str.maketrans({'！': '!', '？': '?', '、': ',', '。': '.', '：': ':',
                            '；': ';', '（': '(', '）': ')', '～': '~'})


def fold(s):
    return strip_space(s).translate(PUNCT_FOLD)


def read_composite(name):
    comp = C.over_bg(Image.open(C.KO_V3 / (name + '.png')))
    boxes = C.load_boxes(name)
    ids = [b['id'] for b in boxes]
    ov = C.draw_boxes(comp, boxes)
    C.OVKO_D.mkdir(parents=True, exist_ok=True)
    ov.save(C.OVKO_D / (name + '.png'), format='PNG')
    parts = [C.img_part(ov), {'text': REREAD_PROMPT + '\nBox ids: ' + json.dumps(ids)}]
    for b in boxes:
        parts.append({'text': 'box id=%d' % b['id']})
        parts.append(C.img_part(C.crop_pad_xy(comp, b, 32, 10)))
    resp = C.gemini_call(C.READ_MODEL, parts, name + ':reread', thinking=True, timeout=300)
    arr = C.parse_json_array(C.gemini_text(resp))
    got = {}
    for it in arr:
        try:
            i = int(it.get('id'))
        except (TypeError, ValueError):
            continue
        got[i] = {'id': i, 'text': str(it.get('ja') or '').strip(),
                  'is_japanese': bool(it.get('is_japanese'))}
    return got, ids


def check_page(name):
    trans = C.read_json(C.TRANS_D / (name + '.json'), []) or []
    coords = {b['id']: b for b in C.load_boxes(name)}
    reads = {r['id']: r for r in (C.read_json(C.READ_D / (name + '.json'), []) or [])}
    boxes = []
    for i, r in reads.items():
        c = coords.get(i)
        if not c:
            continue
        boxes.append({'id': i, 'x': c['x'], 'y': c['y'], 'w': c['w'], 'h': c['h'],
                      'is_japanese': bool(r.get('is_japanese'))})

    comp = C.over_bg(Image.open(C.KO_V3 / (name + '.png')))
    rgb = np.asarray(comp, dtype=np.uint8)
    gaps = G.detect_gaps(rgb, boxes)

    got, ids = read_composite(name)
    recs = []
    unreadable = []
    for t in trans:
        exp = t['ko']
        g = got.get(t['id'])
        drawn = g['text'] if g else ''
        if not drawn:
            unreadable.append(t['id'])
        ed = C.levenshtein(strip_space(exp), strip_space(drawn))
        ed_fold = C.levenshtein(fold(exp), fold(drawn))
        sp_exp = len(exp) - len(strip_space(exp))
        sp_dr = len(drawn) - len(strip_space(drawn))
        ja_res = bool(C.JA_RE.search(drawn))
        regen = bool(drawn) and (ed_fold >= 2 or ja_res)
        recs.append({'id': t['id'], 'expected': exp, 'drawn': drawn,
                     'ed': ed, 'ed_fold': ed_fold,
                     'space_expected': sp_exp, 'space_drawn': sp_dr,
                     'space_mismatch': sp_exp != sp_dr,
                     'japanese_residue': ja_res, 'regen': regen})

    compose_meta = C.read_json(C.META_D / (name + '_compose.json'), {}) or {}
    out = {
        'name': name,
        'ja_boxes': sum(1 for b in boxes if b['is_japanese']),
        'read_suspicious': len((C.read_json(C.META_D / (name + '_read.json'), {}) or {}).get('suspicious', [])),
        'gaps_found_at_compose': len(compose_meta.get('gaps_found', [])),
        'gaps_fixed_at_compose': len(compose_meta.get('gaps_fixed', [])),
        'gaps_remaining': gaps,
        'compare': recs,
        'unreadable_boxes': unreadable,
        'mismatch_boxes': [r['id'] for r in recs if r['ed'] > 0],
        'regen_boxes': [r['id'] for r in recs if r['regen']],
        'japanese_residue': [r['id'] for r in recs if r['japanese_residue']],
    }
    C.write_json(C.CHECK_D / (name + '.json'), out)
    C.log('  check: gaps %d, mismatch %d, regen %d, ja_left %d, unreadable %d'
          % (len(gaps), len(out['mismatch_boxes']), len(out['regen_boxes']),
             len(out['japanese_residue']), len(unreadable)))
    for r in recs:
        if r['regen'] or r['ed'] > 0:
            C.log('    id=%s ed=%d ja=%s exp=%r drawn=%r'
                  % (r['id'], r['ed'], r['japanese_residue'], r['expected'][:40], r['drawn'][:40]))
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--names', default=','.join(C.NAMES))
    ap.add_argument('--selftest', action='store_true')
    a = ap.parse_args()
    if a.selftest:
        raise SystemExit(G.selftest())
    C.ensure_dirs()
    for name in [n.strip() for n in a.names.split(',') if n.strip()]:
        C.log('==', name)
        check_page(name)


if __name__ == '__main__':
    main()
