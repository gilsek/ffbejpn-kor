import argparse
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw, ImageFont

ROOT = Path(__file__).resolve().parents[1]
SRC = ROOT / 'build/out/sprite_work/in'
FONT = 'C:/Windows/Fonts/NotoSansKR-VF.ttf'
LABELS = {'thenumberof_stage.png': '스테이지 수', 'thenumberof_area.png': '에어리어 수'}
TX0, TX1 = 39, 120
FIT_COLS = list(range(31, 39)) + list(range(120, 195))
TOP, BOTTOM = 5, 18
CX = 79


def clean_plate(a):
    out = a.copy()
    xs = np.array(FIT_COLS)
    for y in range(a.shape[0]):
        alpha = a[y, xs, 3]
        prem = a[y, xs, :3] * alpha[:, None] / 255.0
        fill_x = np.arange(TX0 - 1, TX1 + 1)
        al = np.polyval(np.polyfit(xs, alpha, 2), fill_x).clip(0, 255)
        for c in range(3):
            p = np.polyval(np.polyfit(xs, prem[:, c], 2), fill_x).clip(0, None)
            out[y, fill_x, c] = np.where(al > 0, (p * 255 / np.maximum(al, 1)).clip(0, 255), 0)
        out[y, fill_x, 3] = al
    return out


def row_colors(a):
    cols = []
    for y in range(TOP, BOTTOM + 1):
        row = a[y, TX0:TX1]
        m = row[:, 0] > 150
        cols.append(np.median(row[m][:, :3], axis=0) if m.any() else np.array([214, 160, 0]))
    return np.array(cols)


def draw(plate, text, colors, weight=900):
    h, w = plate.shape[:2]
    target = BOTTOM - TOP + 1
    size = 15
    while True:
        f = ImageFont.truetype(FONT, size)
        try:
            f.set_variation_by_axes([weight])
        except Exception:  # noqa: BLE001
            pass
        x0, y0, x1, y1 = f.getbbox(text)
        if y1 - y0 <= target or size <= 9:
            break
        size -= 1
    mask = Image.new('L', (w, h), 0)
    left = round(CX - (x1 - x0) / 2) - x0
    top = TOP + (target - (y1 - y0)) // 2 - y0
    ImageDraw.Draw(mask).text((left, top), text, font=f, fill=255)
    m = np.asarray(mask).astype(float) / 255
    ys = np.where(m.max(1) > 0)[0]
    col = np.zeros((h, 3))
    for y in range(h):
        t = 0 if len(ys) < 2 else (y - ys[0]) / max(1, ys[-1] - ys[0])
        i = min(len(colors) - 1, max(0, round(t * (len(colors) - 1))))
        col[y] = colors[i]
    out = plate.copy()
    pa = plate[..., 3:4] / 255.0
    ta = m[..., None]
    na = ta + pa * (1 - ta)
    rgb = (col[:, None, :] * ta + plate[..., :3] * pa * (1 - ta)) / np.maximum(na, 1e-6)
    out[..., :3] = rgb
    out[..., 3:4] = na * 255
    return out, size, (left + x0, left + x1)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--out', type=Path, default=ROOT / 'build/out/sprite_work/quest_counts')
    args = ap.parse_args()
    args.out.mkdir(parents=True, exist_ok=True)
    colors = row_colors(np.asarray(Image.open(SRC / 'thenumberof_stage.png').convert('RGBA')).astype(float))
    for name, ko in LABELS.items():
        a = np.asarray(Image.open(SRC / name).convert('RGBA')).astype(float)
        out, size, span = draw(clean_plate(a), ko, colors)
        Image.fromarray(out.round().clip(0, 255).astype(np.uint8), 'RGBA').save(args.out / name)
        print(name, ko, 'size', size, 'x', span)


if __name__ == '__main__':
    main()
