# -*- coding: utf-8 -*-
"""v5 전체 실행 — 번역(길이 재조정) → 생성(배치) → 최종(축소+틈보정) → 점검(배치)
→ 재생성(배치, 장당 1회) → 최종 선택 → 시트 → 비용.

  python -I -X utf8 pipeline/v5_run.py [--names a,b] [--force-check]

- 이미 있는 work/v5/nb_raw/<name>.png, <name>_r1.png 는 다시 만들지 않는다.
- 점검 json 이 있으면 재사용한다(--force-check 로 무시).
"""
import argparse
import json
import shutil
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
if str(HERE) not in sys.path:
    sys.path.insert(0, str(HERE))
import v5_common as C      # noqa: E402
import v5_trans as T       # noqa: E402
import v5_nb as N          # noqa: E402
import v5_final as P       # noqa: E402
import v5_check as K       # noqa: E402
import v5_sheet as S       # noqa: E402


def _corrections(name, chk):
    trans = {t['id']: t['ko'] for t in (C.read_json(C.TRANS_D / (name + '.json'), []) or [])}
    nonja = {b['id']: b['ja'] for b in C.merged_boxes(name) if not b['is_japanese']}
    conf = chk.get('confirmed', {}) or {}
    out = []
    for bid in chk.get('regen_boxes', []) or []:
        out.append({'id': bid, 'drawn': (conf.get(bid) or {}).get('text', ''),
                    'ko': trans.get(bid, ''), 'kind': 'ja'})
    for bid in chk.get('nonja_changed', []) or []:
        out.append({'id': bid, 'drawn': (conf.get(bid) or {}).get('text', ''),
                    'ko': nonja.get(bid, ''), 'kind': 'nonja'})
    return out


def _load_checks(items, force=False):
    out, missing = {}, []
    for n, tag, path in items:
        chk = None if force else C.read_json(C.CHECK_D / ('%s_%s.json' % (n, tag)))
        if chk:
            conf = {}
            for k, v in (chk.get('confirmed') or {}).items():
                try:
                    conf[int(k)] = v
                except (TypeError, ValueError):
                    continue
            chk['confirmed'] = conf
            out[(n, tag)] = chk
        else:
            missing.append((n, tag, path))
    if missing:
        out.update(K.check_candidates(missing))
    return out


def choose_and_copy(name, checks):
    p0 = C.CAND_D / (name + '_v0.png')
    p1 = C.CAND_D / (name + '_v1.png')
    ch0 = checks.get((name, 'v0'))
    ch1 = checks.get((name, 'v1')) if p1.exists() else None
    src, tag = p0, 'v0'
    if ch1 is not None and K.score(ch1) < K.score(ch0):
        src, tag = p1, 'v1'
    shutil.copy2(src, C.KO_V5 / (name + '.png'))
    C.log('  choose %s: %s (v0 %s / v1 %s)'
          % (name, tag, K.score(ch0), K.score(ch1) if ch1 else '-'))
    C.note('choose %s: %s v0=%s v1=%s'
           % (name, tag, K.score(ch0), K.score(ch1) if ch1 else None))
    return tag


def run(names, force_check=False):
    C.ensure_dirs()
    C.copy_seed()
    C.note('===== v5 run 시작: %d장' % len(names))

    T.translate_all(names)
    N.gen_batch(names)

    items0 = []
    for n in names:
        r = P.finalize(n, 'gen', 'v0')
        items0.append((n, 'v0', r['path']))
    checks = _load_checks(items0, force_check)

    ordered = sorted(((n, chk) for (n, tag), chk in checks.items() if tag == 'v0'
                      and K.needs_regen(chk)),
                     key=lambda kv: (len(kv[1].get('japanese_residue') or []),
                                     len(kv[1].get('regen_boxes') or [])
                                     + len(kv[1].get('nonja_changed') or [])),
                     reverse=True)
    items = [(n, _corrections(n, chk)) for n, chk in ordered]
    done = N.regen_batch(items) if items else {}

    if any((C.NB_RAW_D / (n + '_r1.png')).exists() for n in names):
        items1 = []
        for n in names:
            if (C.NB_RAW_D / (n + '_r1.png')).exists():
                r = P.finalize(n, 'regen', 'v1')
                items1.append((n, 'v1', r['path']))
        checks.update(_load_checks(items1, force_check))

    chosen = {}
    for n in names:
        chosen[n] = choose_and_copy(n, checks)

    sheet = None
    if all((C.KO_V5 / (n + '.png')).exists() for n in C.NAMES):
        sheet = S.step_sheet()

    cost = C.build_cost(pages=len(C.NAMES))
    nb = C.nb_state()
    summary = {'names': names, 'nb_total': nb.get('count', 0), 'nb_cap': C.MAX_NB_CALLS,
               'sheet': str(sheet) if sheet else None,
               'sheets': [str(C.SHEETS_D / 'pilot_v5_a.png'),
                          str(C.SHEETS_D / 'pilot_v5_b.png')],
               'cost_total_usd': cost['total_usd'],
               'per_page_usd': cost['per_page_usd'],
               'estimate_264_usd': cost['estimate_264_usd'], 'pages': {}}
    for n in names:
        tag = chosen[n]
        chk = checks.get((n, tag), {})
        retry = C.read_json(C.META_D / (n + '_trans_retry.json'), {}) or {}
        fmeta = C.read_json(C.META_D / ('%s_final_%s.json' % (n, tag)), {}) or {}
        summary['pages'][n] = {
            'chosen': tag,
            'ja_boxes': chk.get('ja_boxes'),
            'gaps_found': chk.get('gaps_found_at_final'),
            'gaps_fixed': chk.get('gaps_fixed_at_final'),
            'gaps_remaining': len(chk.get('gaps_remaining', []) or []),
            'japanese_residue': chk.get('japanese_residue', []),
            'typos_confirmed': chk.get('regen_boxes', []),
            'nonja_changed': chk.get('nonja_changed', []),
            'nonja_initial': chk.get('nonja_changed_initial', []),
            'regenerated': bool((n, 'v1') in checks and (C.NB_RAW_D / (n + '_r1.png')).exists()),
            'remaining_problems': sorted(set(chk.get('regen_boxes', []) or [])
                                         | set(chk.get('nonja_changed', []) or [])),
            'trans_over_before': len(retry.get('over_before', []) or []),
            'trans_remaining': len(retry.get('remaining', []) or []),
            'saved_mode': fmeta.get('saved_mode'),
            'palette_error': fmeta.get('palette_error'),
        }
    C.write_json(C.V5 / 'summary.json', summary)
    C.note('===== v5 run 끝: NB %d회, 총 $%.4f' % (nb.get('count', 0), cost['total_usd']))
    C.log('SUMMARY ' + json.dumps(summary, ensure_ascii=False))
    return summary


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--names', default=','.join(C.NAMES))
    ap.add_argument('--force-check', action='store_true')
    a = ap.parse_args()
    run([n.strip() for n in a.names.split(',') if n.strip()], a.force_check)


if __name__ == '__main__':
    main()
