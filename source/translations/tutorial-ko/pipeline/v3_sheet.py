# -*- coding: utf-8 -*-
"""v3 7단계 — 비교 시트(원본 | v3 최종), 6줄.

  python -I -X utf8 pipeline/v3_sheet.py
출력: sheets/pilot_v3.png (폭 1400 초과 시 축소)
"""
import sys
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

HERE = Path(__file__).resolve().parent
if str(HERE) not in sys.path:
    sys.path.insert(0, str(HERE))
import v3_common as C  # noqa: E402

SHEET_MAX_W = 1400
FONT_F = Path('C:/Windows/Fonts/malgun.ttf')


def step_sheet():
    C.SHEETS_D.mkdir(parents=True, exist_ok=True)
    gap = 8
    font = ImageFont.truetype(str(FONT_F), 22)
    th = 32
    rows = []
    cells_w = None
    for name in C.NAMES:
        o = C.over_bg(Image.open(C.POPUP / (name + '.png')))
        k = C.over_bg(Image.open(C.KO_V3 / (name + '.png')))
        if k.size != o.size:
            k = k.resize(o.size, Image.LANCZOS)
        if cells_w is None:
            cells_w = o.width
        imgs = []
        for label, im in ((name + ' · 원본', o), ('v3 최종', k)):
            canvas = im.convert('RGB').copy()
            d = ImageDraw.Draw(canvas)
            tw = int(d.textlength(label, font=font))
            d.rectangle([6, 6, 6 + tw + 14, 6 + th], fill=(0, 0, 0))
            d.text((13, 10), label, fill=(255, 235, 120), font=font)
            imgs.append(canvas)
        row = Image.new('RGB', (cells_w * 2 + gap, max(i.height for i in imgs)), (32, 32, 32))
        row.paste(imgs[0], (0, 0))
        row.paste(imgs[1], (cells_w + gap, 0))
        rows.append(row)
    W = rows[0].width
    H = sum(r.height for r in rows) + gap * (len(rows) - 1)
    sheet = Image.new('RGB', (W, H), (24, 24, 24))
    y = 0
    for r in rows:
        sheet.paste(r, (0, y))
        y += r.height + gap
    if sheet.width > SHEET_MAX_W:
        s = SHEET_MAX_W / sheet.width
        sheet = sheet.resize((SHEET_MAX_W, max(1, int(round(sheet.height * s)))), Image.LANCZOS)
    out = C.SHEETS_D / 'pilot_v3.png'
    sheet.save(out, format='PNG')
    C.log('  sheet: %s %s' % (out, sheet.size))
    return out


if __name__ == '__main__':
    step_sheet()
