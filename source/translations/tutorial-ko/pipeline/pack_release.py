# -*- coding: utf-8 -*-
import csv
import hashlib
import io
import json
import zipfile
from pathlib import Path

import numpy as np
from PIL import Image

ROOT = Path(__file__).resolve().parents[1]
SRC = ROOT / 'popup_ko_pro3'
ORIG = ROOT / 'popup_dec'
OUT = ROOT / 'release' / 'ui_ko'
ZIP = ROOT / 'release' / 'tutorial_popups_ko.zip'
SNAP, MIX_MAX, PSNR_MIN = 16, 1.0, 33.0


def png_bytes(im):
    b = io.BytesIO()
    im.save(b, 'PNG', optimize=True)
    return b.getvalue()


def psnr(a, b):
    m = ((a.astype(float) - b.astype(float)) ** 2).mean()
    return 10 * np.log10(255 ** 2 / max(m, 1e-9))


def main():
    OUT.mkdir(parents=True, exist_ok=True)
    cpk = {r['file']: r['cpk'] for r in csv.DictReader(open(ROOT / 'popup_manifest.csv', encoding='utf-8'))}
    man, tot_in, tot_out = {}, 0, 0
    for p in sorted(SRC.glob('*.png')):
        o = np.asarray(Image.open(ORIG / p.name).convert('RGBA')).astype(np.int16)
        k = np.asarray(Image.open(p).convert('RGBA')).astype(np.int16)
        d = np.abs(o[..., :3] - k[..., :3]).max(axis=2)
        mix = float(((d >= SNAP) & (d < 48)).mean())
        s = k.copy()
        if mix <= MIX_MAX:
            s[d < SNAP] = o[d < SNAP]
        s = s.astype(np.uint8)
        im = Image.fromarray(s, 'RGBA')
        q = im.quantize(256, method=Image.Quantize.FASTOCTREE, dither=Image.Dither.FLOYDSTEINBERG)
        ps = psnr(np.asarray(q.convert('RGBA')), s)
        if ps >= PSNR_MIN:
            data, fmt = png_bytes(q), 'P256'
        else:
            data, fmt = png_bytes(im), 'RGBA'
        chk = Image.open(io.BytesIO(data))
        assert chk.size == im.size, p.name
        (OUT / p.name).write_bytes(data)
        tot_in += p.stat().st_size
        tot_out += len(data)
        man[p.name] = {'sha256': hashlib.sha256(data).hexdigest(), 'size': len(data), 'format': fmt,
                       'psnr': round(ps, 1) if fmt == 'P256' else None, 'snap': mix <= MIX_MAX,
                       'cpk': cpk.get(p.name), 'source_sha256': hashlib.sha256(p.read_bytes()).hexdigest()}
    (OUT / 'manifest.json').write_text(json.dumps(man, ensure_ascii=False, indent=1), encoding='utf-8')
    with zipfile.ZipFile(ZIP, 'w') as z:
        for n in man:
            info = zipfile.ZipInfo('ui_ko/' + n, date_time=(2000, 1, 1, 0, 0, 0))
            info.compress_type = zipfile.ZIP_STORED
            z.writestr(info, (OUT / n).read_bytes())
    fm = {}
    for r in man.values():
        fm[r['format']] = fm.get(r['format'], 0) + 1
    print('%d장 %.1fMB → %.1fMB, 형식 %s, 되돌리기 %d장, zip %.1fMB'
          % (len(man), tot_in / 2 ** 20, tot_out / 2 ** 20, fm, sum(r['snap'] for r in man.values()),
             ZIP.stat().st_size / 2 ** 20))


if __name__ == '__main__':
    main()
