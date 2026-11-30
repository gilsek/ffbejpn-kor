# -*- coding: utf-8 -*-
"""v3 전체 실행 — 읽기 → 번역 → 생성 → 합성(+틈 보정) → 점검 → 재생성 → 시트.

  python -I -X utf8 pipeline/v3_run.py [--names a,b] [--force-read]

Nano Banana 상한 12회. 자동 보정 후에도 남은 문제는 목록으로만 남긴다.
"""
import argparse
import json
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
if str(HERE) not in sys.path:
    sys.path.insert(0, str(HERE))
import v3_common as C      # noqa: E402
import v3_gap as G         # noqa: E402
import v3_read as R        # noqa: E402
import v3_trans as T       # noqa: E402
import v3_nb as N          # noqa: E402
import v3_composite as P   # noqa: E402
import v3_check as K       # noqa: E402
import v3_sheet as S       # noqa: E402


def run_page(name, force_read=False):
    C.log('== %s' % name)
    R.read_page(name, force=force_read)
    T.translate_page(name)
    if not (C.NB_RAW_D / (name + '.png')).exists():
        trans = C.read_json(C.TRANS_D / (name + '.json'), []) or []
        N.nb_page(name, trans, purpose='gen')
    P.compose(name)
    chk = K.check_page(name)

    regenerated = False
    if chk['regen_boxes']:
        corrections = []
        for r in chk['compare']:
            if r['regen']:
                corrections.append({'id': r['id'], 'drawn': r['drawn'], 'ko': r['expected']})
        try:
            trans = C.read_json(C.TRANS_D / (name + '.json'), []) or []
            N.nb_page(name, trans, corrections=corrections, purpose='regen')
            regenerated = True
        except C.BudgetExhausted as e:
            C.log('  ! 재생성 건너뜀: %s' % e)
        if regenerated:
            P.compose(name)
            chk = K.check_page(name)
    chk['regenerated'] = regenerated
    C.write_json(C.CHECK_D / (name + '.json'), chk)
    return chk


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--names', default=','.join(C.NAMES))
    ap.add_argument('--force-read', action='store_true')
    a = ap.parse_args()
    C.ensure_dirs()

    st = G.selftest()
    C.log('gap selftest: %s' % ('OK' if st == 0 else 'FAIL'))

    names = [n.strip() for n in a.names.split(',') if n.strip()]
    checks = {}
    for name in names:
        try:
            checks[name] = run_page(name, a.force_read)
        except (C.BudgetExhausted, SystemExit) as e:
            C.log('  !! %s 중단: %s' % (name, e))
            checks[name] = {'name': name, 'error': str(e)}
        except Exception as e:
            C.log('  !! %s 오류: %r' % (name, e))
            checks[name] = {'name': name, 'error': repr(e)}

    if all((C.KO_V3 / (n + '.png')).exists() for n in C.NAMES):
        S.step_sheet()

    nb = C.nb_state()
    C.log('NB_TOTAL %d' % nb.get('count', 0))
    summary = {}
    for n, c in checks.items():
        summary[n] = {k: c.get(k) for k in
                      ('ja_boxes', 'read_suspicious', 'gaps_found_at_compose',
                       'gaps_fixed_at_compose', 'mismatch_boxes', 'regen_boxes',
                       'japanese_residue', 'unreadable_boxes', 'regenerated', 'error')
                      if k in c}
        summary[n]['gaps_remaining'] = len(c.get('gaps_remaining', []))
    print('SUMMARY ' + json.dumps(summary, ensure_ascii=False))


if __name__ == '__main__':
    main()
