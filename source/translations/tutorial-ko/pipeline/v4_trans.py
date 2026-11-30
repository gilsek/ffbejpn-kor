# -*- coding: utf-8 -*-
"""v4 2단계 — 일본어 상자 번역 (게이트웨이 ds-flash + 용어집). v3와 동일 규칙.

  python -I -X utf8 pipeline/v4_trans.py [--names a,b] [--force]

입력: work/v4/read/<name>.json
출력: work/v4/trans/<name>.json  [{"id","ja","ko"}, ...] (일본어 상자만)
"""
import argparse
import json
import re
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
if str(HERE) not in sys.path:
    sys.path.insert(0, str(HERE))
import v4_common as C  # noqa: E402

PROMPT = (
    'You translate short Japanese strings from the FINAL FANTASY BRAVE EXVIUS tutorial popup screens into Korean. '
    'Style: polite game guidance (~합니다 / ~하세요) for sentences; for short labels and proper nouns keep them concise. '
    'Use the glossary for proper nouns and unit names; when a glossary entry matches, use its Korean spelling exactly. '
    'Each input id comes with max_chars: keep the Korean string within that many characters INCLUDING spaces, '
    'because the line must fit the original box width. Prefer concise wording over literal length. '
    'Keep the quotation marks (「」) and ellipsis (…) as given. Do not add line breaks. '
    'Use ASCII punctuation (, . ! ?) instead of fullwidth Japanese comma/period/exclamation/question marks. '
    'Natural Korean word spacing: single spaces between words, no extra spaces inside a word. '
    'Reply ONLY with JSON: {"<id>": "<korean>", ...} covering every given id.'
)


def max_chars(box):
    if not box or int(box.get('h', 0)) <= 0:
        return 12
    return max(4, int(int(box['w']) / (int(box['h']) * 0.75)))


def translate_page(name, force=False):
    out_f = C.TRANS_D / (name + '.json')
    if out_f.exists() and not force:
        C.log('  trans exists, skip')
        return C.read_json(out_f)
    items = C.read_json(C.READ_D / (name + '.json'))
    if items is None:
        raise SystemExit('%s: read 결과 없음 — v4_read.py 먼저' % name)
    ja_items = [x for x in items if x.get('is_japanese') and (x.get('ja') or '').strip()]
    if not ja_items:
        C.write_json(out_f, [])
        C.log('  trans: 일본어 상자 없음')
        return []
    gloss = C.load_glossary([x['ja'] for x in ja_items])
    coords = {b['id']: b for b in C.load_boxes(name)}
    src = {str(x['id']): {'ja': x['ja'], 'max_chars': max_chars(coords.get(x['id']))}
           for x in ja_items}
    msg = (PROMPT
           + '\nGlossary (ja -> ko, with note): ' + json.dumps(gloss, ensure_ascii=False)
           + '\nInput: ' + json.dumps(src, ensure_ascii=False))
    body = {'model': C.GW_MODEL, 'messages': [{'role': 'user', 'content': msg}]}
    hdr = {'Content-Type': 'application/json', 'Authorization': 'Bearer ' + C.gateway_key()}
    resp = C.http_post(C.GW_URL, body, hdr, timeout=300)
    u = resp.get('usage', {}) or {}
    C.usage_add(name + ':trans', {
        'prompt_tokens': u.get('prompt_tokens'), 'completion_tokens': u.get('completion_tokens'),
        'total_tokens': u.get('total_tokens'),
    }, model=C.GW_MODEL, stage='trans')
    content = (resp.get('choices') or [{}])[0].get('message', {}).get('content') or ''
    m = re.search(r'\{.*\}', content, re.S)
    if not m:
        raise SystemExit('번역 응답 JSON 없음: %s' % content[:200])
    res = json.loads(m.group(0))
    out = []
    missing = []
    for x in ja_items:
        ko = str(res.get(str(x['id']), '')).strip()
        if not ko:
            missing.append(x['id'])
            continue
        out.append({'id': x['id'], 'ja': x['ja'], 'ko': ko})
    if missing:
        raise SystemExit('%s: 번역 누락 id=%s' % (name, missing))
    C.write_json(out_f, out)
    over = [t['id'] for t in out if len(t['ko']) > max_chars(coords.get(t['id']))]
    ja_left = [t['id'] for t in out if C.JA_RE.search(t['ko'])]
    C.log('  trans: %d strings%s%s' % (len(out),
          (', 길이 초과 ' + str(over)) if over else '',
          (', 일본어 잔존 ' + str(ja_left)) if ja_left else ''))
    C.note('trans %s: %d strings%s%s' % (name, len(out),
           ' over=%s' % over if over else '', ' ja_left=%s' % ja_left if ja_left else ''))
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--names', default=','.join(C.NAMES))
    ap.add_argument('--force', action='store_true')
    a = ap.parse_args()
    C.ensure_dirs()
    for name in [n.strip() for n in a.names.split(',') if n.strip()]:
        C.log('==', name)
        translate_page(name, a.force)


if __name__ == '__main__':
    main()
