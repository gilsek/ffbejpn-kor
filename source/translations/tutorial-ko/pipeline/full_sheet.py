# -*- coding: utf-8 -*-
"""본 실행 비교 시트: (원본 | Pro) 2쌍씩 3줄 = 장당 6쌍. 사용: full_sheet.py <시작> <개수> <출력 접두>"""
import sys
from pathlib import Path
from PIL import Image, ImageDraw, ImageFont
HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import v5_common as C  # noqa: E402
import full_run as F  # noqa: E402
OUT = C.ROOT / 'popup_ko_pro3'
S, LB = 0.5, 22
W, H = int(640 * S), int(755 * S)
font = ImageFont.truetype(str(C.FONT_F), 16)


def sheet(names, path):
    rows = (len(names) + 1) // 2
    im = Image.new('RGB', (W * 4 + 30, rows * (H + LB) + 10), (40, 40, 46))
    d = ImageDraw.Draw(im)
    for k, n in enumerate(names):
        x0 = (k % 2) * (W * 2 + 20) + 5
        y0 = (k // 2) * (H + LB) + 5
        for j, (src, tag) in enumerate(((C.POPUP, '원본'), (OUT, 'Pro'))):
            p = Image.open(src / (n + '.png')).convert('RGBA')
            bg = Image.new('RGBA', p.size, (0, 0, 0, 255))
            p = Image.alpha_composite(bg, p).convert('RGB').resize((W, H), Image.LANCZOS)
            im.paste(p, (x0 + j * W, y0 + LB))
            d.text((x0 + j * W + 4, y0 + 2), '%s  %s' % (n, tag), font=font, fill=(230, 230, 230))
    im.save(path)


def main():
    start, cnt, pre = int(sys.argv[1]), int(sys.argv[2]), sys.argv[3]
    names = [n for n in F.all_names() if (OUT / (n + '.png')).exists()][start:start + cnt]
    for i in range(0, len(names), 6):
        p = C.SHEETS_D / ('%s_%d.png' % (pre, i // 6 + 1))
        sheet(names[i:i + 6], p)
        print(p)


if __name__ == '__main__':
    main()
