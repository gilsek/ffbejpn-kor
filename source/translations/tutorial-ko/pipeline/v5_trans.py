# -*- coding: utf-8 -*-
"""v5 1단계 — v4 번역 재사용 + 일본어 원문 길이를 넘는 줄만 다시 줄여 번역.

  python -I -X utf8 pipeline/v5_trans.py [--names a,b] [--force]

규칙: 각 ko 의 길이(공백 포함 글자 수) <= ja 길이.
넘는 줄은 게이트웨이 ds-flash 로 최대 2회 다시 번역하고, 그래도 넘으면 그대로 쓴다.

입력: work/v5/read (v4 복사), work/v4/trans 에서 복사된 work/v5/trans
출력: work/v5/trans/<name>.json, work/v5/meta/<name>_trans_retry.json
"""
import argparse
import json
import re
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
if str(HERE) not in sys.path:
    sys.path.insert(0, str(HERE))
import v5_common as C  # noqa: E402

PROMPT = (
    'You shorten Korean translations of short Japanese strings from FINAL FANTASY BRAVE EXVIUS '
    'tutorial popup screens. Each Korean line must be at most max_chars characters INCLUDING spaces, '
    'because it must be no longer than the original Japanese line. Keep the meaning, the polite '
    'game-guidance tone (~합니다 / ~하세요) and the glossary spelling exactly. '
    'Prefer dropping particles, using shorter synonyms, or compact punctuation over losing meaning. '
    'Do not add line breaks. Use ASCII punctuation (, . ! ?). '
    'Reply ONLY with JSON: {"<id>": "<shortened korean>", ...} covering every given id.'
)

PROMPT_TAIL = (
    '\nGlossary (ja -> ko, with note): {gloss}'
    '\nInput: {src}'
)

MAX_ATTEMPTS = 2


def _gateway(msg, tag, stage):
    body = {'model': C.GW_MODEL, 'messages': [{'role': 'user', 'content': msg}]}
    hdr = {'Content-Type': 'application/json', 'Authorization': 'Bearer ' + C.gateway_key()}
    resp = C.http_post(C.GW_URL, body, hdr, timeout=300)
    u = resp.get('usage', {}) or {}
    C.usage_add(tag, {
        'prompt_tokens': u.get('prompt_tokens'), 'completion_tokens': u.get('completion_tokens'),
        'total_tokens': u.get('total_tokens'),
    }, model=C.GW_MODEL, stage=stage)
    content = (resp.get('choices') or [{}])[0].get('message', {}).get('content') or ''
    m = re.search(r'\{.*\}', content, re.S)
    if not m:
        raise SystemExit('번역 응답 JSON 없음: %s' % content[:200])
    return json.loads(m.group(0))


def shorten_page(name, entries, over_ids, gloss):
    """over_ids 의 ko 를 max_chars=len(ja) 에 맞게 최대 2회 다시 번역한다."""
    work = {e['id']: e for e in entries}
    attempts = []
    for attempt in range(1, MAX_ATTEMPTS + 1):
        todo = [i for i in over_ids if len(work[i]['ko']) > len(work[i]['ja'])]
        if not todo:
            break
        src = {str(i): {'ja': work[i]['ja'], 'current_ko': work[i]['ko'],
                        'max_chars': len(work[i]['ja'])} for i in todo}
        extra = ''
        if attempt > 1:
            extra = ('\nThe previous shortening was still too long. Shorten HARDER: the Korean must '
                     'not exceed max_chars even by one character. Drop optional words and particles.')
        msg = PROMPT + extra + PROMPT_TAIL.format(
            gloss=json.dumps(gloss, ensure_ascii=False), src=json.dumps(src, ensure_ascii=False))
        try:
            res = _gateway(msg, name + ':trans_short%d' % attempt, 'trans_short')
        except SystemExit as e:
            C.log('  ! %s 다시 줄이기 실패: %s' % (name, e))
            attempts.append({'attempt': attempt, 'error': str(e)})
            continue
        changed = []
        for i in todo:
            ko = str(res.get(str(i), '')).strip()
            if not ko or C.JA_RE.search(ko):
                continue
            if len(ko) < len(work[i]['ko']):
                work[i]['ko'] = ko
                changed.append({'id': i, 'ko': ko, 'len': len(ko), 'max': len(work[i]['ja'])})
        attempts.append({'attempt': attempt, 'changed': changed})
        C.log('  trans_short %s 시도%d: %d줄 갱신' % (name, attempt, len(changed)))
    remaining = [i for i in over_ids if len(work[i]['ko']) > len(work[i]['ja'])]
    return [work[e['id']] for e in entries], attempts, remaining


def translate_page(name, force=False):
    out_f = C.TRANS_D / (name + '.json')
    meta_f = C.META_D / (name + '_trans_retry.json')
    entries = C.read_json(out_f)
    if entries is None:
        raise SystemExit('%s: work/v5/trans 없음 — v5_common.copy_seed 먼저' % name)
    if meta_f.exists() and not force:
        C.log('  trans retry 이미 처리됨, skip')
        return C.read_json(out_f)
    over_ids = [e['id'] for e in entries if len(e['ko']) > len(e['ja'])]
    meta = {'name': name, 'over_before': [{'id': e['id'], 'ja_len': len(e['ja']),
                                           'ko_len': len(e['ko']), 'ko': e['ko']}
                                          for e in entries if e['id'] in over_ids]}
    if not over_ids:
        C.write_json(out_f, entries)
        C.write_json(meta_f, dict(meta, attempts=[], remaining=[]))
        C.log('  trans: 길이 초과 없음 (%d줄)' % len(entries))
        C.note('trans %s: 초과 0, 다시 번역 없음' % name)
        return entries
    gloss = C.load_glossary([e['ja'] for e in entries])
    entries, attempts, remaining = shorten_page(name, entries, over_ids, gloss)
    C.write_json(out_f, entries)
    meta['attempts'] = attempts
    meta['remaining'] = [{'id': i, 'ja_len': len(next(e for e in entries if e['id'] == i)['ja']),
                          'ko_len': len(next(e for e in entries if e['id'] == i)['ko']),
                          'ko': next(e for e in entries if e['id'] == i)['ko']}
                         for i in remaining]
    C.write_json(meta_f, meta)
    C.log('  trans: 초과 %d → 남은 %d %s' % (len(over_ids), len(remaining), remaining))
    C.note('trans %s: 초과 %d, 남은 %d' % (name, len(over_ids), len(remaining)))
    return entries


def translate_all(names):
    C.copy_seed()
    for n in names:
        C.log('== trans', n)
        translate_page(n)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--names', default=','.join(C.NAMES))
    ap.add_argument('--force', action='store_true')
    a = ap.parse_args()
    C.ensure_dirs()
    C.copy_seed()
    for name in [n.strip() for n in a.names.split(',') if n.strip()]:
        C.log('==', name)
        translate_page(name, a.force)


if __name__ == '__main__':
    main()
