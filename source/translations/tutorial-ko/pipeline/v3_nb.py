# -*- coding: utf-8 -*-
"""v3 3단계 — Nano Banana(gemini-nano-banana-2.1)로 한국어 글자를 그린다.

  python -I -X utf8 pipeline/v3_nb.py [--names a,b] [--force]

입력: popup_dec/<name>.png, work/boxes/<name>.json, work/v3/trans/<name>.json
출력: work/v3/nb_raw/<name>.png
호출 상한 12회(첫 생성 6 + 재생성 6): work/v3/nb_counter.json
"""
import argparse
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
if str(HERE) not in sys.path:
    sys.path.insert(0, str(HERE))
import v3_common as C  # noqa: E402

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


def nb_page(name, trans, corrections=None, purpose='gen'):
    """Nano Banana 1회 호출 → work/v3/nb_raw/<name>.png (덮어쓰기)."""
    boxes = {b['id']: b for b in C.load_boxes(name)}
    if not trans:
        C.Image.open(C.POPUP / (name + '.png')).save(C.NB_RAW_D / (name + '.png'), format='PNG')
        C.log('  nb: 일본어 없음 — 원본 복사')
        return C.NB_RAW_D / (name + '.png')
    prompt = NB_PROMPT_TMPL.format(rows='\n'.join(build_rows(trans, boxes)))
    if corrections:
        prompt = prompt + CORRECTION_TMPL.format(rows='\n'.join(correction_rows(corrections, boxes)))
    parts = [C.img_part(C.POPUP / (name + '.png')), {'text': prompt}]
    resp = C.nb_call(name, parts, name + ':nb', purpose=purpose, timeout=300)
    data = C.gemini_image_bytes(resp)
    (C.NB_RAW_D / (name + '.png')).write_bytes(data)
    C.log('  nb: ok (%d bytes)' % len(data))
    return C.NB_RAW_D / (name + '.png')


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--names', default=','.join(C.NAMES))
    ap.add_argument('--force', action='store_true')
    a = ap.parse_args()
    C.ensure_dirs()
    for name in [n.strip() for n in a.names.split(',') if n.strip()]:
        C.log('==', name)
        out = C.NB_RAW_D / (name + '.png')
        if out.exists() and not a.force:
            C.log('  nb_raw exists, skip')
            continue
        trans = C.read_json(C.TRANS_D / (name + '.json'), []) or []
        nb_page(name, trans)


if __name__ == '__main__':
    main()
