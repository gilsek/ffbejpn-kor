# -*- coding: utf-8 -*-
"""Nano Banana Pro 2차 시험(3장, Batch API). 1차 판독(work/pro/style_diff.md) 반영.

  python -I -X utf8 pipeline/pro_v2.py

1차와 다른 점
  - 입력을 검정 배경에 합쳐 RGB로 보낸다(투명 여백이 흰색으로 바뀌던 문제).
  - 최종본에서 원본 알파가 255 미만인 픽셀(여백·하단 그림자)은 원본 그대로 되돌린다.
  - 줄마다 글자 높이(px)와 색(원본 픽셀에서 계산)을 지시문에 넣는다.
  - 굵게 만들기·드롭섀도 추가·캡처 흐림·캡처 속 숫자/라벨 삭제를 명시적으로 금지한다.
  - imageSize 2K(1K와 같은 가격), Batch API(실패 시 일반 호출로 넘어가지 않고 멈춘다).

출력: work/pro2/raw/<name>.png, popup_ko_pro2/<name>.png. 이미 있는 raw는 다시 만들지 않는다.
"""
import json
import sys
from pathlib import Path

import numpy as np
from PIL import Image

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import v5_common as C  # noqa: E402

MODEL = 'gemini-3-pro-image'
NAMES = ['tutoLB1', 'tuto6100_1', 'tuto20000_1']
PRO = C.WORK / 'pro2'
RAW = PRO / 'raw'
OUT = C.ROOT / 'popup_ko_pro2'

PROMPT = """This is a tutorial screen from a Japanese mobile game. Edit it so that every Japanese text becomes Korean. Treat this as a careful retouch of the existing image, not a redraw. This is very important; follow every rule exactly:

TEXT
- Use the Korean given below for each Japanese line, exactly, including spaces, digits and brackets like 「」.
- Each Korean line must have the SAME character height (given in px for this {w}x{h} image) as the Japanese line, and must not be wider than the Japanese line.
- Keep the SAME stroke thickness as the original glyphs. Do NOT make the text bolder or larger.
- Keep the SAME color listed for each line (cyan stays cyan, white stays white, yellow stays yellow). Do not change which words are highlighted.
- Keep the original thin dark outline/glow around the letters. Do NOT add drop shadows.
- Keep the same number of lines in each text block, the same alignment, slant and rotation.
- Small Japanese UI text inside screenshots must also become Korean, same small size and color. Japanese not in the list: translate to short natural Korean.

EVERYTHING ELSE MUST STAY IDENTICAL
- Screenshots, characters, icons, frames, background and black margins must stay exactly as they are: same sharpness, same poses, nothing removed or added.
- Keep every number, percent, symbol and English word exactly (e.g. "80%", "MS", "+0%", "pt", "1 / 2").

Lines — box (x, y, w, h) | char height | color | Japanese -> Korean:
{rows}
"""


def color_name(rgb):
    r, g, b = rgb
    if min(r, g, b) > 195 and max(r, g, b) - min(r, g, b) < 45:
        return 'white'
    if b > 180 and g > 170 and r < 175:
        return 'cyan'
    if r > 190 and g > 160 and b < 130:
        return 'yellow'
    if r > 180 and g < 120 and b < 120:
        return 'red'
    return 'rgb(%d,%d,%d)' % (r, g, b)


def line_color(arr, b):
    c = arr[b['y']:b['y'] + b['h'], b['x']:b['x'] + b['w']].reshape(-1, 3).astype(np.int32)
    br = c[c.mean(axis=1) > 150]
    if len(br) < 20:
        return 'same as original'
    cy = ((br[:, 2] > 180) & (br[:, 0] < 175)).mean()
    ye = ((br[:, 0] > 190) & (br[:, 1] > 160) & (br[:, 2] < 130)).mean()
    if ye >= 0.3:
        return 'yellow'
    if cy >= 0.35:
        return 'cyan (same highlighted words as original)'
    if cy >= 0.15:
        return 'white, with cyan glow/highlight as in original'
    return 'white'


def flat_rgb(name):
    o = Image.open(C.POPUP / (name + '.png')).convert('RGBA')
    bg = Image.new('RGBA', o.size, (0, 0, 0, 255))
    return Image.alpha_composite(bg, o).convert('RGB')


def rows_for(name, arr):
    trans = C.read_json(C.TRANS_D / (name + '.json'), []) or []
    boxes = {b['id']: b for b in C.load_boxes(name)}
    out = []
    for t in trans:
        b = boxes.get(t['id'])
        if b:
            out.append('%d, %d, %d, %d | %dpx | %s | %s -> %s'
                       % (b['x'], b['y'], b['w'], b['h'], max(8, int(b['h'] * 0.8)),
                          line_color(arr, b), t['ja'], t['ko']))
        else:
            out.append('? | ? | same as original | %s -> %s' % (t['ja'], t['ko']))
    return out


def request(name):
    im = flat_rgb(name)
    prompt = PROMPT.format(w=im.width, h=im.height, rows='\n'.join(rows_for(name, np.asarray(im))))
    (PRO / (name + '_prompt.txt')).write_text(prompt, encoding='utf-8')
    return {'contents': [{'role': 'user', 'parts': [C.img_part(im), {'text': prompt}]}],
            'generationConfig': {'responseModalities': ['TEXT', 'IMAGE'],
                                 'imageConfig': {'imageSize': '2K'}}}


def finalize(name):
    orig = Image.open(C.POPUP / (name + '.png')).convert('RGBA')
    gen = Image.open(RAW / (name + '.png')).convert('RGB').resize(orig.size, Image.LANCZOS).convert('RGBA')
    o = np.asarray(orig).copy()
    g = np.asarray(gen).copy()
    keep = o[..., 3] < 255
    g[keep] = o[keep]
    g[..., 3] = o[..., 3]
    Image.fromarray(g, 'RGBA').save(OUT / (name + '.png'))


def main():
    RAW.mkdir(parents=True, exist_ok=True)
    OUT.mkdir(parents=True, exist_ok=True)
    todo = [n for n in NAMES if not (RAW / (n + '.png')).exists()]
    if todo:
        reqs = [(n, request(n)) for n in todo]
        if '--dry' in sys.argv:
            print('dry run: prompts written to', PRO)
            return
        results, info = C.batch_run(MODEL, reqs, 'pro2', interval=60, max_wait=3600)
        (PRO / 'batch_info.json').write_text(json.dumps(info, ensure_ascii=False, indent=1), encoding='utf-8')
        for n in todo:
            r = results.get(n) or {}
            resp = r.get('response')
            if not resp:
                C.log('! %s 실패: %s' % (n, r.get('error')))
                continue
            C.usage_add(n + ':pro2', resp.get('usageMetadata'), MODEL, stage='pro2', batch=True, images=1)
            (PRO / (n + '_usage.json')).write_text(json.dumps(resp.get('usageMetadata'), indent=1), encoding='utf-8')
            (RAW / (n + '.png')).write_bytes(C.gemini_image_bytes(resp))
            C.log('pro2 %s ok %s' % (n, Image.open(RAW / (n + '.png')).size))
    for n in NAMES:
        if (RAW / (n + '.png')).exists():
            finalize(n)


if __name__ == '__main__':
    main()
