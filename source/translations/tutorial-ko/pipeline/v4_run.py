# -*- coding: utf-8 -*-
"""v4 전체 실행 — 읽기(배치) → 번역 → 생성(배치) → 합성 → 점검(배치) → 단독확인(배치)
→ 재생성(배치) → 시트 → 비용 집계.

  python -I -X utf8 pipeline/v4_run.py [--names a,b] [--force-read]

- 이미 work/v4/nb_raw/<name>.png 가 있으면 다시 생성하지 않는다.
- 각 배치 단계는 30분을 넘으면 그 단계만 일반 호출로 바꾼다(notes.md에 기록).
"""
import argparse
import json
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
if str(HERE) not in sys.path:
    sys.path.insert(0, str(HERE))
import v4_common as C      # noqa: E402
import v4_gap as G         # noqa: E402
import v4_read as R        # noqa: E402
import v4_trans as T       # noqa: E402
import v4_nb as N          # noqa: E402
import v4_composite as P   # noqa: E402
import v4_check as K       # noqa: E402
import v4_sheet as S       # noqa: E402


def _corrections(chk):
    conf = chk.get('confirmed', {}) or {}
    exp = {r['id']: r['expected'] for r in chk.get('compare', [])}
    out = []
    for bid in chk.get('regen_boxes', []):
        c = conf.get(bid) or {}
        out.append({'id': bid, 'drawn': c.get('text', ''), 'ko': exp.get(bid, '')})
    return out


def _load_checks(names):
    """디스크의 check json 을 in-memory 형식(confirmed 키 int)으로 읽는다."""
    out = {}
    for n in names:
        chk = C.read_json(C.CHECK_D / (n + '.json'))
        if not chk:
            continue
        conf = {}
        for k, v in (chk.get('confirmed') or {}).items():
            try:
                conf[int(k)] = v
            except (TypeError, ValueError):
                continue
        chk['confirmed'] = conf
        out[n] = chk
    return out


def run(names, start='read'):
    C.ensure_dirs()
    C.note('===== v4 run 시작(%s): %d장' % (start, len(names)))
    st = G.selftest()
    C.log('gap selftest: %s' % ('OK' if st == 0 else 'FAIL'))
    C.note('gap selftest %s' % ('OK' if st == 0 else 'FAIL'))

    if start == 'read':
        R.read_all(names)
        R.read_suspicious(names)
    if start in ('read', 'trans'):
        for n in names:
            C.log('== trans', n)
            T.translate_page(n)
    if start in ('read', 'trans', 'nb'):
        N.gen_batch(names)
    if start in ('read', 'trans', 'nb', 'compose'):
        for n in names:
            C.log('== composite', n)
            P.compose(n)
    if start in ('read', 'trans', 'nb', 'compose', 'check'):
        checks = K.check_all(names)
    else:
        checks = _load_checks(names)

    def _severity(chk):
        conf = chk.get('confirmed', {}) or {}
        reg = chk.get('regen_boxes', []) or []
        nja = sum(1 for b in reg if (conf.get(b) or {}).get('reason') == 'ja')
        return (nja, len(reg))

    # 재생성 상한(4회)이 있으므로 일본어 잔존이 있는 장을 먼저 고른다.
    ordered = sorted(((n, chk) for n, chk in checks.items() if chk.get('regen_boxes')),
                     key=lambda kv: _severity(kv[1]), reverse=True)
    items = [(n, _corrections(chk)) for n, chk in ordered]
    done = N.regen_batch(items) if items else {}
    if done:
        for n in done:
            C.log('== recomposite', n)
            P.compose(n)
        rechecks = K.check_all(list(done))
        for n, chk in rechecks.items():
            chk['regenerated'] = True
            checks[n] = chk
            C.write_json(C.CHECK_D / (n + '.json'), chk)

    sheet = None
    if all((C.KO_V4 / (n + '.png')).exists() for n in C.NAMES):
        sheet = S.step_sheet()

    cost = C.build_cost(pages=len(C.NAMES))
    nb = C.nb_state()

    summary = {'names': names, 'nb_total': nb.get('count', 0), 'nb_cap': C.MAX_NB_CALLS,
               'sheet': str(sheet) if sheet else None,
               'cost_total_usd': cost['total_usd'],
               'per_page_usd': cost['per_page_usd'],
               'estimate_264_usd': cost['estimate_264_usd'], 'pages': {}}
    for n in names:
        chk = checks.get(n, {})
        summary['pages'][n] = {
            'ja_boxes': chk.get('ja_boxes'),
            'gaps_found': chk.get('gaps_found_at_compose'),
            'gaps_fixed': chk.get('gaps_fixed_at_compose'),
            'gaps_remaining': len(chk.get('gaps_remaining', []) or []),
            'regen_candidates': chk.get('candidates', []),
            'regen_confirmed': chk.get('regen_boxes', []),
            'regenerated': bool(chk.get('regenerated')),
            'japanese_residue': chk.get('japanese_residue', []),
            'unreadable': chk.get('unreadable_boxes', []),
        }
    C.write_json(C.V4 / 'summary.json', summary)
    C.note('===== v4 run 끝: NB %d회, 총 $%.4f' % (nb.get('count', 0), cost['total_usd']))
    C.log('SUMMARY ' + json.dumps(summary, ensure_ascii=False))
    return summary


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--names', default=','.join(C.NAMES))
    ap.add_argument('--start', default='read',
                    choices=['read', 'trans', 'nb', 'compose', 'check', 'regen'])
    a = ap.parse_args()
    names = [n.strip() for n in a.names.split(',') if n.strip()]
    run(names, a.start)


if __name__ == '__main__':
    main()
