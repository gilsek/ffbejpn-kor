# -*- coding: utf-8 -*-
"""v5 6단계 — 비교 시트(원본 | v4 | v5), 6장씩 a·b 두 장.

  python -I -X utf8 pipeline/v5_sheet.py

출력: sheets/pilot_v5.png, sheets/pilot_v5_a.png(1~6), sheets/pilot_v5_b.png(7~12).
폭이 1400px을 넘으면 축소한다.
"""
import sys
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

HERE = Path(__file__).resolve().parent
if str(HERE) not in sys.path:
    sys.path.insert(0, str(HERE))
import v5_common as C  # noqa: E402

SHEET_MAX_W = 1400
CELL_W = 440
KO_V4 = C.ROOT / 'popup_ko_v4'


def _cell(im, label, font, th=30):
    im = C.over_bg(im)
    if im.width != CELL_W:
        im = im.resize((CELL_W, max(1, int(round(im.height * CELL_W / im.width)))), Image.LANCZOS)
    canvas = im.convert('RGB').copy()
    d = ImageDraw.Draw(canvas)
    tw = int(d.textlength(label, font=font))
    d.rectangle([6, 6, 6 + tw + 14, 6 + th], fill=(0, 0, 0))
    d.text((13, 9), label, fill=(255, 235, 120), font=font)
    return canvas


def render(names, out_path):
    gap = 8
    font = ImageFont.truetype(str(C.FONT_F), 21)
    rows = []
    for name in names:
        o = Image.open(C.POPUP / (name + '.png'))
        k4 = Image.open(KO_V4 / (name + '.png'))
        k5 = Image.open(C.KO_V5 / (name + '.png'))
        cells = [_cell(o, name + ' · 원본', font),
                 _cell(k4, 'v4', font),
                 _cell(k5, 'v5', font)]
        h = max(c.height for c in cells)
        row = Image.new('RGB', (CELL_W * 3 + gap * 2, h), (32, 32, 32))
        for i, c in enumerate(cells):
            row.paste(c, (i * (CELL_W + gap), 0))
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
    out_path.parent.mkdir(parents=True, exist_ok=True)
    sheet.save(out_path, format='PNG')
    C.log('  sheet: %s %s' % (out_path, sheet.size))
    return out_path


def step_sheet():
    names = [n for n in C.NAMES
             if (C.KO_V5 / (n + '.png')).exists() and (KO_V4 / (n + '.png')).exists()]
    if not names:
        C.log('  ! 시트: 최종본 없음')
        return None
    out = render(names, C.SHEETS_D / 'pilot_v5.png')
    render(names[:6], C.SHEETS_D / 'pilot_v5_a.png')
    render(names[6:], C.SHEETS_D / 'pilot_v5_b.png')
    C.note('시트 %s (%d장)' % (out, len(names)))
    return out


if __name__ == '__main__':
    step_sheet()
