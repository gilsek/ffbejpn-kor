# -*- coding: utf-8 -*-
"""v4 4단계 — composite_v2.py와 같은 마스크 규칙으로 합성 + 글자 틈 자동 보정.

  python -I -X utf8 pipeline/v4_composite.py [--names a,b]

입력: popup_dec/<name>.png, work/v4/nb_raw/<name>.png, work/v4/read/<name>.json, work/boxes
출력: popup_ko_v4/<name>.png, work/v4/mask/<name>.png, work/v4/meta/<name>_compose.json
"""
import argparse
import sys
from pathlib import Path

import numpy as np
from PIL import Image

HERE = Path(__file__).resolve().parent
if str(HERE) not in sys.path:
    sys.path.insert(0, str(HERE))
import v4_common as C  # noqa: E402
import v4_gap as G     # noqa: E402
import composite_v2 as c2  # noqa: E402


def merged_boxes(name):
    coords = {b['id']: b for b in C.load_boxes(name)}
    reads = C.read_json(C.READ_D / (name + '.json'), []) or []
    out = []
    for r in reads:
        c = coords.get(r['id'])
        if not c:
            continue
        out.append({'id': c['id'], 'x': c['x'], 'y': c['y'], 'w': c['w'], 'h': c['h'],
                    'is_japanese': bool(r.get('is_japanese')), 'ja': r.get('ja', '')})
    return out


def compose(name, apply_fix=True):
    orig = Image.open(C.POPUP / (name + '.png'))
    orig.load()
    nb_raw = Image.open(C.NB_RAW_D / (name + '.png'))
    nb_rgba = C.over_bg(nb_raw).resize(orig.size, Image.LANCZOS)
    boxes = merged_boxes(name)
    shape = (orig.height, orig.width)

    o_rgb = np.asarray(orig.convert('RGB'), dtype=np.int16)
    n_rgb = np.asarray(nb_rgba, dtype=np.int16)
    diff_map = np.abs(o_rgb - n_rgb).max(axis=2).astype(np.uint8)

    alpha, hard, info = c2.build_mask_v2(shape, boxes, diff_map)
    out_img, out_rgba = c2.composite_v2(orig, nb_rgba, alpha)

    gaps_found = G.detect_gaps(np.asarray(C.over_bg(out_rgba), dtype=np.uint8), boxes)
    fixed = []
    if apply_fix and gaps_found:
        fixed_nb, fixed = G.fix_gaps(nb_rgba, gaps_found)
        if fixed:
            out_img, out_rgba = c2.composite_v2(orig, fixed_nb, alpha)
    gaps_left = G.detect_gaps(np.asarray(C.over_bg(out_rgba), dtype=np.uint8), boxes)

    C.MASK_D.mkdir(parents=True, exist_ok=True)
    Image.fromarray(alpha, 'L').save(C.MASK_D / (name + '.png'), format='PNG')
    save_kw = {}
    if orig.mode == 'P' and 'transparency' in orig.info:
        save_kw['transparency'] = orig.info['transparency']
    C.KO_V4.mkdir(parents=True, exist_ok=True)
    out_img.save(C.KO_V4 / (name + '.png'), format='PNG', **save_kw)

    rec = {'name': name, 'size': list(orig.size), 'mode': orig.mode,
           'mask_percent': round(100.0 * info['solid_px'] / info['total_px'], 2),
           'n_ja': info['n_ja'], 'n_other': info['n_other'],
           'gaps_found': gaps_found, 'gaps_fixed': fixed, 'gaps_remaining': gaps_left}
    C.write_json(C.META_D / (name + '_compose.json'), rec)
    C.log('  composite: mask %.2f%% gaps found %d fixed %d remaining %d'
          % (rec['mask_percent'], len(gaps_found), len(fixed), len(gaps_left)))
    C.note('composite %s: gaps found %d fixed %d remaining %d'
           % (name, len(gaps_found), len(fixed), len(gaps_left)))
    return rec


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--names', default=','.join(C.NAMES))
    a = ap.parse_args()
    C.ensure_dirs()
    for name in [n.strip() for n in a.names.split(',') if n.strip()]:
        C.log('==', name)
        compose(name)


if __name__ == '__main__':
    main()
