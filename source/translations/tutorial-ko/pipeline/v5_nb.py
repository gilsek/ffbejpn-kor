# -*- coding: utf-8 -*-
"""v5 2단계 — Nano Banana(gemini-nano-banana-2.1)로 그림 전체를 다시 그린다 (Batch API).

  python -I -X utf8 pipeline/v5_nb.py [--names a,b]

v4와 다른 점
  - 상자에 잘라 붙이지 않는다. 모델이 돌려준 그림 전체를 원본 크기로 줄여 최종본으로 쓴다.
  - 지시문이 엄격하다: 주어진 한국어를 그대로, 일본어 줄보다 길지 않게, 기울기·회전·색·외곽선·
    그림자·굵기를 바꾸지 말고, 일본어가 있던 자리에 같은 각도로 놓는다.
  - 상자 좌표는 참고용으로만 준다.

입력: popup_dec/<name>.png, work/v5/trans/<name>.json, work/boxes
출력: work/v5/nb_raw/<name>.png, 재생성은 work/v5/nb_raw/<name>_r1.png
상한 24회(첫 생성 12 + 재생성 12): work/v5/nb_counter.json
**이미 있는 nb_raw 는 절대 다시 만들지 않는다.**
"""
import argparse
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
if str(HERE) not in sys.path:
    sys.path.insert(0, str(HERE))
import v5_common as C  # noqa: E402

NB_PROMPT_TMPL = """Translate only the Japanese text in this image into Korean using the given pairs. This is very important; do not violate any rule:
- Use the given Korean string for each Japanese text exactly, including spaces.
- Keep each Korean line no longer than the original Japanese line.
- Do NOT change font style, weight, character height, color, outline, shadow, gradient, slant or rotation of the text. Each Korean line must sit exactly where the Japanese was, with the same angle and alignment.
- Do not change anything else: artwork, characters, screenshots, icons, numbers, English, layout, colors.
- If there is Japanese text not in the list (e.g., unit names), translate it to natural Korean in the same style.

Pairs — approximate box (x, y, w, h) | Japanese → Korean:
{rows}
"""

CORRECTION_TMPL = """
The previous attempt was wrong at the following places. Fix ONLY these; keep everything else identical:
{rows}
"""


def build_rows(trans, boxes):
    rows = []
    for t in trans:
        b = boxes.get(t['id'])
        if not b:
            continue
        rows.append('%d, %d, %d, %d | %s → %s'
                    % (b['x'], b['y'], b['w'], b['h'], t['ja'], t['ko']))
    return rows


def correction_rows(corrections, boxes):
    rows = []
    for c in corrections:
        b = boxes.get(c['id'])
        if not b:
            continue
        if c.get('kind') == 'nonja':
            rows.append('%d, %d, %d, %d | the non-Japanese element "%s" was changed; restore it exactly '
                        'to "%s" and do not translate or restyle it'
                        % (b['x'], b['y'], b['w'], b['h'], c.get('drawn') or '(blank)', c.get('ko') or ''))
            continue
        drawn = (c.get('drawn') or '').strip() or '(blank)'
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


def out_path(name, purpose):
    return C.NB_RAW_D / ((name + '_r1.png') if purpose == 'regen' else (name + '.png'))


def save_img(name, resp, tag, stage, batch, purpose):
    C.usage_add(tag, resp.get('usageMetadata'), C.NB_MODEL, stage=stage,
                batch=batch, images=1)
    data = C.gemini_image_bytes(resp)
    out_path(name, purpose).write_bytes(data)
    C.log('  nb %s %s: ok (%d bytes)' % (purpose, name, len(data)))
    C.note('nb %s %s 완료 %d bytes' % (purpose, name, len(data)))


def gen_batch(names):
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
        results, info = C.batch_run(C.NB_MODEL, reqs, 'v5 nb gen', interval=90, max_wait=1800)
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
    """items: [(name, corrections)]. 재생성은 장당 1회(_r1 캐시), 전체 12회까지."""
    cap = max(0, min(12, C.nb_remaining()))
    if cap <= 0:
        C.log('  ! 재생성 상한 소진 — 건너뜀')
        C.note('재생성 상한 소진 — 건너뜀')
        return {}
    picked = []
    for n, corr in items:
        if len(picked) >= cap or C.nb_remaining() <= 0:
            break
        if (C.NB_RAW_D / (n + '_r1.png')).exists():
            C.log('  nb regen %s: 캐시 있음 — 다시 만들지 않음' % n)
            picked.append((n, corr))
            continue
        trans = C.read_json(C.TRANS_D / (n + '.json'), []) or []
        if not trans:
            continue
        picked.append((n, corr))
    if not picked:
        return {}
    reqs = [(n, nb_request(n, C.read_json(C.TRANS_D / (n + '.json'), []) or [], corr))
            for n, corr in picked if not (C.NB_RAW_D / (n + '_r1.png')).exists()]
    done = {n: True for n, _ in picked if (C.NB_RAW_D / (n + '_r1.png')).exists()}
    if not reqs:
        return done
    start = C.nb_state().get('count', 0)
    C.nb_reserve(len(reqs), ','.join(n for n, _ in picked), 'regen')
    try:
        results, info = C.batch_run(C.NB_MODEL, reqs, 'v5 nb regen', interval=90, max_wait=1800)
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
