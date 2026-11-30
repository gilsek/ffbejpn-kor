# -*- coding: utf-8 -*-
"""v4 3단계 — Nano Banana(gemini-nano-banana-2.1)로 한국어 글자를 그린다 (Batch API).

  python -I -X utf8 pipeline/v4_nb.py [--names a,b]

입력: popup_dec/<name>.png, work/boxes/<name>.json, work/v4/trans/<name>.json
출력: work/v4/nb_raw/<name>.png
상한 16회(첫 생성 12 + 재생성 4): work/v4/nb_counter.json
**이미 work/v4/nb_raw/<name>.png 가 있으면 절대 다시 생성하지 않는다.**
"""
import argparse
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
if str(HERE) not in sys.path:
    sys.path.insert(0, str(HERE))
import v4_common as C  # noqa: E402

NB_PROMPT_TMPL = """Edit this game tutorial popup image: replace the Japanese text in each box below with the given Korean text.
For each location (x, y, w, h): replace the Japanese with the specified Korean, keeping the original font feel, weight, color, outline, shadow, size and alignment. Change NOTHING else — not the artwork, captions, icons, English, or numbers.
Write each Korean string exactly as given, including spaces. Do not insert extra spaces to match the original Japanese character positions; keep natural Korean letter spacing and keep the line centered/aligned as the original.
Keep every Korean line inside its box horizontally: if the Korean would be wider than the box (w), reduce the font size just enough so the whole line fits inside the box, staying centered like the original.

Boxes (x, y, w, h) | original Japanese | Korean:
{rows}
"""

CORRECTION_TMPL = """
The previous attempt was wrong in the following lines. Redraw them so the visible Korean matches the target exactly (no missing, added or wrong characters, no leftover Japanese):
{rows}
"""


def build_rows(trans, boxes):
    rows = []
    for t in trans:
        b = boxes.get(t['id'])
        if not b:
            continue
        rows.append('%d, %d, %d, %d | %s | %s'
                    % (b['x'], b['y'], b['w'], b['h'], t['ja'], t['ko']))
    return rows


def correction_rows(corrections, boxes):
    rows = []
    for c in corrections:
        b = boxes.get(c['id'])
        if not b:
            continue
        drawn = (c.get('drawn') or '').strip() or '(빈칸)'
        rows.append('%d, %d, %d, %d | currently drawn as "%s" but must be exactly "%s"'
                    % (b['x'], b['y'], b['w'], b['h'], drawn, c['ko']))
    return rows


def build_parts(name, trans, corrections=None):
    boxes = {b['id']: b for b in C.load_boxes(name)}
    prompt = NB_PROMPT_TMPL.format(rows='\n'.join(build_rows(trans, boxes)))
    if corrections:
        prompt = prompt + CORRECTION_TMPL.format(rows='\n'.join(correction_rows(corrections, boxes)))
    return [C.img_part(C.POPUP / (name + '.png')), {'text': prompt}]


def nb_request(name, trans, corrections=None):
    return {'contents': [{'role': 'user', 'parts': build_parts(name, trans, corrections)}],
            'generationConfig': {'responseModalities': ['TEXT', 'IMAGE']}}


def nb_rollback(start_count):
    st = C.nb_state()
    st['count'] = start_count
    st['calls'] = [c for c in st.get('calls', []) if c.get('n', 0) <= start_count]
    C.write_json(C.NB_COUNTER_F, st)
    C.log('  NB 예약 되돌림 → %d/%d' % (st['count'], C.MAX_NB_CALLS))


def save_img(name, resp, tag, stage, batch, purpose):
    C.usage_add(tag, resp.get('usageMetadata'), C.NB_MODEL, stage=stage,
                batch=batch, images=1)
    data = C.gemini_image_bytes(resp)
    (C.NB_RAW_D / (name + '.png')).write_bytes(data)
    C.log('  nb %s: ok (%d bytes)' % (purpose, len(data)))
    C.note('nb %s %s 완료 %d bytes' % (purpose, name, len(data)))


def gen_batch(names):
    """nb_raw 가 없는 장만 한 배치로 생성한다."""
    todo = [n for n in names if not (C.NB_RAW_D / (n + '.png')).exists()]
    if not todo:
        C.log('  nb: 모두 캐시 있음(재생성 금지)')
        return
    reqs = []
    for n in todo:
        trans = C.read_json(C.TRANS_D / (n + '.json'), []) or []
        if not trans:
            C.Image.open(C.POPUP / (n + '.png')).save(C.NB_RAW_D / (n + '.png'), format='PNG')
            C.log('  nb %s: 일본어 없음 — 원본 복사' % n)
            continue
        reqs.append((n, nb_request(n, trans)))
    if not reqs:
        return
    start = C.nb_state().get('count', 0)
    C.nb_reserve(len(reqs), ','.join(n for n, _ in reqs), 'gen')
    try:
        results, info = C.batch_run(C.NB_MODEL, reqs, 'v4 nb gen', interval=90, max_wait=1800)
    except (C.BatchTimeout, C.BatchFailed, C.HttpError) as e:
        C.log('  ! nb 생성 배치 실패/초과(%s) → 일반 호출' % e)
        C.note('nb 생성 배치 실패/초과: %s → 일반 호출' % e)
        nb_rollback(start)
        for n, req in reqs:
            C.nb_reserve(1, n, 'gen')
            resp = C.nb_single(n, req['contents'][0]['parts'], n + ':nb', purpose='gen')
            save_img(n, resp, n + ':nb', 'nb_gen', False, 'gen')
        return
    for n, req in reqs:
        r = results.get(n)
        resp = (r or {}).get('response') if r else None
        if not resp or 'error' in (r or {}):
            C.log('  ! %s 배치 생성 실패 → 일반 호출' % n)
            try:
                C.nb_reserve(1, n, 'gen')
                resp = C.nb_single(n, req['contents'][0]['parts'], n + ':nb', purpose='gen')
                save_img(n, resp, n + ':nb', 'nb_gen', False, 'gen')
            except C.BudgetExhausted as e:
                C.log('  ! %s 일반 호출 불가: %s' % (n, e))
            continue
        try:
            save_img(n, resp, n + ':nb', 'nb_gen', True, 'gen')
        except SystemExit as e:
            C.log('  ! %s 이미지 없음: %s' % (n, e))
    C.note('nb 생성 배치: %s %.0f초' % (info['name'], info['waited']))


def regen_used():
    st = C.nb_state()
    return sum(1 for c in st.get('calls', []) if c.get('purpose') == 'regen')


def regen_batch(items):
    """items: [(name, corrections)]. 재생성은 전체 4회까지."""
    cap = max(0, 4 - regen_used())
    if cap <= 0:
        C.log('  ! 재생성 상한 4회 소진 — 건너뜀')
        C.note('재생성 상한 소진 — 건너뜀')
        return {}
    picked = []
    for n, corr in items:
        if len(picked) >= cap or C.nb_remaining() <= 0:
            break
        trans = C.read_json(C.TRANS_D / (n + '.json'), []) or []
        if not trans:
            continue
        picked.append((n, corr))
    if not picked:
        return {}
    reqs = [(n, nb_request(n, C.read_json(C.TRANS_D / (n + '.json'), []) or [], corr))
            for n, corr in picked]
    start = C.nb_state().get('count', 0)
    C.nb_reserve(len(reqs), ','.join(n for n, _ in picked), 'regen')
    done = {}
    try:
        results, info = C.batch_run(C.NB_MODEL, reqs, 'v4 nb regen', interval=90, max_wait=1800)
    except (C.BatchTimeout, C.BatchFailed, C.HttpError) as e:
        C.log('  ! nb 재생성 배치 실패/초과(%s) → 일반 호출' % e)
        C.note('nb 재생성 배치 실패/초과: %s → 일반 호출' % e)
        nb_rollback(start)
        for n, req in reqs:
            try:
                C.nb_reserve(1, n, 'regen')
                resp = C.nb_single(n, req['contents'][0]['parts'], n + ':nb_regen',
                                   purpose='regen')
                save_img(n, resp, n + ':nb_regen', 'nb_regen', False, 'regen')
                done[n] = True
            except C.BudgetExhausted as e:
                C.log('  ! %s 재생성 불가: %s' % (n, e))
        return done
    for n, req in reqs:
        r = results.get(n)
        resp = (r or {}).get('response') if r else None
        if not resp:
            C.log('  ! %s 배치 재생성 실패' % n)
            continue
        try:
            save_img(n, resp, n + ':nb_regen', 'nb_regen', True, 'regen')
            done[n] = True
        except SystemExit as e:
            C.log('  ! %s 재생성 이미지 없음: %s' % (n, e))
    C.note('nb 재생성 배치: %s %.0f초 %d건' % (info['name'], info['waited'], len(done)))
    return done


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--names', default=','.join(C.NAMES))
    a = ap.parse_args()
    C.ensure_dirs()
    gen_batch([n.strip() for n in a.names.split(',') if n.strip()])


if __name__ == '__main__':
    main()
