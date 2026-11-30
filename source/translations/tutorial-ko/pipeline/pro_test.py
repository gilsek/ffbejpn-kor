# -*- coding: utf-8 -*-
"""Nano Banana Pro(gemini-3-pro-image) 3장 시험. 사용자 승인(11-20) 3장 한정.

  python -I -X utf8 pipeline/pro_test.py

입력: popup_dec/<name>.png, work/v5/trans/<name>.json(v5 번역 그대로)
출력: work/pro/raw/<name>.png(모델 원본), popup_ko_pro/<name>.png(원본 크기·알파 복사)
이미 있는 raw는 다시 만들지 않는다(중복 과금 방지). 호출 상한 3회.
"""
import json
import sys
from pathlib import Path

from PIL import Image

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import v5_common as C  # noqa: E402

MODEL = 'gemini-3-pro-image'
NAMES = ['tutoLB1', 'tuto6100_1', 'tuto20000_1']
MAX_CALLS = 3
PRO = C.WORK / 'pro'
RAW = PRO / 'raw'
OUT = C.ROOT / 'popup_ko_pro'
COUNTER = PRO / 'counter.json'

PROMPT = """You are localizing a Japanese mobile game tutorial image into Korean.
Replace every piece of Japanese text in this image with Korean, matching the original typography as closely as possible. This is very important; follow every rule:
- Use the Korean given below for each Japanese line, exactly (you may only drop a trailing space).
- Keep each Korean line within the width the Japanese line occupied. Do not enlarge it.
- Match the original lettering for each line: same font feel (bold game-title font stays bold title lettering, plain body text stays plain), same character height, color, gradient, outline thickness, drop shadow, slant and rotation, and the same position and alignment.
- Small UI text inside screenshots (buttons, labels, unit names) must also become Korean in the same small style. If a Japanese line is not in the list, translate it to short natural Korean.
- Do not change anything that is not Japanese text: artwork, characters, screenshots, icons, numbers, English text, frames, layout and colors stay pixel-identical.
- Output the full image at the same aspect ratio.

Japanese -> Korean (approximate box x, y, w, h on a {w}x{h} image):
{rows}
"""


def rows_for(name):
    trans = C.read_json(C.TRANS_D / (name + '.json'), []) or []
    boxes = {b['id']: b for b in C.load_boxes(name)}
    out = []
    for t in trans:
        b = boxes.get(t['id'])
        pos = '%d, %d, %d, %d | ' % (b['x'], b['y'], b['w'], b['h']) if b else ''
        out.append('%s%s -> %s' % (pos, t['ja'], t['ko']))
    return out


def finalize(name):
    orig = Image.open(C.POPUP / (name + '.png'))
    orig.load()
    out = Image.open(RAW / (name + '.png')).convert('RGB').resize(orig.size, Image.LANCZOS).convert('RGBA')
    if orig.mode == 'RGBA' or 'transparency' in orig.info:
        out.putalpha(orig.convert('RGBA').getchannel('A'))
    out.save(OUT / (name + '.png'))


def main():
    RAW.mkdir(parents=True, exist_ok=True)
    OUT.mkdir(parents=True, exist_ok=True)
    st = C.read_json(COUNTER, {'count': 0, 'calls': []})
    for n in NAMES:
        if not (RAW / (n + '.png')).exists():
            if st['count'] >= MAX_CALLS:
                C.log('상한 %d회 도달 — %s 건너뜀' % (MAX_CALLS, n))
                continue
            im = Image.open(C.POPUP / (n + '.png'))
            prompt = PROMPT.format(w=im.width, h=im.height, rows='\n'.join(rows_for(n)))
            st['count'] += 1
            st['calls'].append({'name': n, 'model': MODEL})
            C.write_json(COUNTER, st)
            resp = C.gemini_call(MODEL, [C.img_part(C.POPUP / (n + '.png')), {'text': prompt}],
                                 n + ':pro', timeout=400, retries=0, stage='pro',
                                 extra_config={'responseModalities': ['TEXT', 'IMAGE']})
            (PRO / (n + '_resp_meta.json')).write_text(
                json.dumps(resp.get('usageMetadata'), ensure_ascii=False, indent=1), encoding='utf-8')
            (RAW / (n + '.png')).write_bytes(C.gemini_image_bytes(resp))
            C.log('pro %s ok %s' % (n, Image.open(RAW / (n + '.png')).size))
        finalize(n)


if __name__ == '__main__':
    main()
