"""Generate build/engine_overlay/jp_part_ai_fixes.json for JP battle AI & action-count fixes.

Fixes three classes of monster-part AI defects without mutating upstream TSVs:
  A) 4 original JP parts whose AiID is missing from JP F_AI_MST.ndjson.
  B) 276 ordered-slot (duplicate-slot) supplemented bosses that were assigned generic AI=1/5
     instead of JP 3-digit turn-table template AIs (104/109/112/116/134) + proper 4Y2DGP7m.
  C) 54 non-ordered supplemented parts with generic AI=1/5 (no turn_end) and 4Y2DGP7m >= 8
     (would spam 18-50 attacks per turn).

Usage:
    python -I -X utf8 build/make_jp_part_ai_fixes.py
"""
from __future__ import annotations

import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
UPSTREAM_SERVER = Path(r'C:\Users\USER\Documents\Projects\ffbe_offline_modfix\upstream\source\server')
JP_AI_MST = ROOT / 'build/out/jp_offline/engine/static/mst_decoded/F_AI_MST.ndjson'
SUPP_TSV = ROOT / 'build/out/ldplayer_logs/F_MONSTER_PARTS_MST_supplement.tsv'
OUT_FILE = ROOT / 'build/engine_overlay/jp_part_ai_fixes.json'

sys.path.insert(0, str(UPSTREAM_SERVER))
import battle_content as bc  # noqa: E402

ANNOUNCE_EFFECTS = frozenset({'0,0,0,0,0,1', '0,0,0,0,1,1', '0,0,0,0,0,0', '0,0,0,0,1,0'})
TURN_END_MIN_4Y = {'109': 18, '112': 18, '116': 20, '134': 50}
NON_TURN_END_AI = frozenset({'1', '5', '102', '103'})

MISSING_ORIG_AI_FIXES: dict[str, dict[str, str]] = {
    '204171001': {'8a6gAwN9': '116', '4Y2DGP7m': '20,20', 'reason': 'missing_jp_ai_4skill_seq'},
    '205361000': {'8a6gAwN9': '102', '4Y2DGP7m': '2,2', 'reason': 'missing_jp_ai_1skill'},
    '306181000': {'8a6gAwN9': '103', '4Y2DGP7m': '1,1', 'reason': 'missing_jp_ai_2skill'},
    '306251000': {'8a6gAwN9': '306251001', '4Y2DGP7m': '9,9', 'reason': 'missing_jp_ai_same_family'},
}


def load_jp_ai_ids() -> set[str]:
    ids: set[str] = set()
    with open(JP_AI_MST, encoding='utf-8') as fh:
        for line in fh:
            if line.strip():
                ids.add(str(json.loads(line)['8a6gAwN9']))
    return ids


def active_slots(sids: list[str], sk_by_id: dict[str, dict]) -> list[str]:
    sub_ids: set[str] = set()
    for sid in sids:
        eff = sk_by_id.get(sid, {}).get('Ha9G5sCS', '')
        if '&' in eff:
            sub_ids.update(re.findall(r'(\d+)&\d+', eff))
    end = len(sids)
    while end > 0 and sids[end - 1] in sub_ids:
        end -= 1
    return sids[:end]


def broken_pairs(act: list[str], stride: int, sk_by_id: dict[str, dict]) -> int:
    def is_ann(sid: str) -> bool:
        return sk_by_id.get(sid, {}).get('Ha9G5sCS', '') in ANNOUNCE_EFFECTS

    return sum(
        1 for i in range(1, len(act))
        if is_ann(act[i]) and not is_ann(act[i - 1]) and (i - 1) // stride != i // stride
    )


def choose_template(r: dict[str, str], sids: list[str], sk_by_id: dict[str, dict]) -> tuple[str, str, str]:
    act = active_slots(sids, sk_by_id)
    n = len(act)
    cur_4y = r.get('4Y2DGP7m') or '1,1'
    b3 = broken_pairs(act, 3, sk_by_id)
    b4 = broken_pairs(act, 4, sk_by_id)
    b5 = broken_pairs(act, 5, sk_by_id)
    b10 = broken_pairs(act, 10, sk_by_id)

    first_eff = sk_by_id.get(act[0], {}).get('Ha9G5sCS', '') if act else ''
    is_preemptive_3 = ('999' in first_eff) and n >= 6

    if b3 == 0 and b5 > 0:
        ai = '112' if is_preemptive_3 else '109'
        return ai, '18,18', f'stride3_clean_act{n}'

    if b5 == 0 and b3 > 0 and n <= 50:
        fy = '50,50' if cur_4y == '50,50' else '20,20'
        return '116', fy, f'stride5_clean_act{n}'

    if b3 > 0 and b5 > 0:
        if b10 == 0:
            return '134', '50,50', f'stride10_clean_act{n}'
        if n <= 50:
            fy = '50,50' if cur_4y == '50,50' else '20,20'
            return '116', fy, f'stride5_fallback_act{n}'

    # Both b3 == 0 and b5 == 0 (or no announcement pairs)
    if n > 50:
        return '134', '50,50', f'len_gt50_act{n}'
    if n > 15:
        fy = '50,50' if cur_4y == '50,50' else '20,20'
        return '116', fy, f'len_16_50_act{n}'
    if cur_4y == '18,18' or (n % 3 == 0 and n % 5 != 0):
        return '109', '18,18', f'len_le15_stride3_act{n}'
    fy = '50,50' if cur_4y == '50,50' else '20,20'
    return '116', fy, f'len_le15_stride5_act{n}'


def main() -> None:
    jp_ai_ids = load_jp_ai_ids()
    src = bc.IndexSource()
    ss_by_id = {
        r['A5x02C6a']: [x for x in (r.get('7qxLC5hP') or '').split(',') if x]
        for r in src.load('F_MONSTER_SKILL_SET_MST')
    }
    sk_by_id = {r['6E5u1xrs']: r for r in src.load('F_MONSTER_SKILL_MST')}

    lines = SUPP_TSV.read_text(encoding='utf-8').splitlines()
    fields = json.loads(lines[0][1:].strip())['fields']
    supp_rows = [dict(zip(fields, l.split('\t'))) for l in lines[1:] if l]

    fixes: dict[str, dict[str, str]] = {}
    counts = {'A_missing_orig': 0, 'B_ordered_template': 0, 'C_spam_cap': 0}

    # Category A: 4 original JP parts with missing AiID
    for pid, spec in MISSING_ORIG_AI_FIXES.items():
        fixes[pid] = dict(spec)
        counts['A_missing_orig'] += 1

    # Category B & C: supplemented parts with generic AI=1/5
    for r in supp_rows:
        pid = r['xqartN26']
        if pid in fixes or r.get('8a6gAwN9') not in ('1', '5'):
            continue
        sids = ss_by_id.get(r.get('A5x02C6a', ''), [])
        is_ordered = len(sids) > len(set(sids))
        if is_ordered:
            ai, fy, reason = choose_template(r, sids, sk_by_id)
            fixes[pid] = {
                '8a6gAwN9': ai,
                '4Y2DGP7m': fy,
                'monster': r.get('G4L0YIB2', ''),
                'reason': reason,
            }
            counts['B_ordered_template'] += 1
        else:
            cur_4y = r.get('4Y2DGP7m') or '1,1'
            lo = int(cur_4y.split(',')[0])
            if lo >= 8:
                n = len(sids)
                if n == 0:
                    ai, fy = '1', '1,1'
                elif n == 1:
                    ai, fy = '102', '1,1'
                elif n == 2:
                    ai, fy = '103', '2,2'
                else:
                    ai, fy = '5', '2,2'
                fixes[pid] = {
                    '8a6gAwN9': ai,
                    '4Y2DGP7m': fy,
                    'monster': r.get('G4L0YIB2', ''),
                    'reason': f'cap_non_ordered_spam_from_{cur_4y}_skills{n}',
                }
                counts['C_spam_cap'] += 1

    # Strict invariant checks
    for pid, spec in fixes.items():
        ai = spec['8a6gAwN9']
        fy = spec['4Y2DGP7m']
        assert ai in jp_ai_ids, f'{pid}: AiID {ai} missing from JP F_AI_MST'
        lo, hi = (int(x) for x in fy.split(','))
        assert 1 <= lo <= hi, f'{pid}: invalid 4Y2DGP7m {fy}'
        if ai in TURN_END_MIN_4Y:
            assert lo >= TURN_END_MIN_4Y[ai], f'{pid}: AI {ai} requires 4Y>={TURN_END_MIN_4Y[ai]}, got {fy}'
        if ai in NON_TURN_END_AI:
            assert hi <= 2, f'{pid}: non-turn_end AI {ai} must have 4Y<=2,2, got {fy}'

    doc = {
        '_provenance': {
            'what': 'Non-destructive AI & 4Y2DGP7m fixes for 4 missing-AI JP parts, 276 ordered-slot supplemented bosses, and 54 high-action spam parts.',
            'counts': counts,
        },
        'parts': dict(sorted(fixes.items())),
    }
    OUT_FILE.write_text(json.dumps(doc, ensure_ascii=False, indent=1) + '\n', encoding='utf-8')
    ai_dist: dict[str, int] = {}
    for v in fixes.values():
        ai_dist[v['8a6gAwN9']] = ai_dist.get(v['8a6gAwN9'], 0) + 1
    print(f'Wrote {OUT_FILE}: {len(fixes)} parts {counts} | AI dist={dict(sorted(ai_dist.items()))}')


if __name__ == '__main__':
    main()
