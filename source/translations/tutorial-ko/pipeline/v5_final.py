# -*- coding: utf-8 -*-
"""v5 3단계 — 생성본 전체를 원본 크기로 줄이고 글자 틈을 보정해 최종본을 만든다.

  python -I -X utf8 pipeline/v5_final.py [--names a,b]

v4와 다른 점: 마스크 합성을 하지 않는다. nb_raw 전체를 LANCZOS 로 원본 크기로 줄여 그대로
최종본으로 쓴다. 원본에 투명도가 있으면 알파 채널만 원본에서 가져온다(글자는 건드리지 않음).
원본 모드(P 등)에 맞춰 저장하되 팔레트 변환으로 색이 깨지면 RGBA 로 저장하고 기록한다.

입력: popup_dec/<name>.png, work/v5/nb_raw/<name>[_r1].png, work/v5/read
출력: work/v5/cand/<name>_<tag>.png, work/v5/meta/<name>_final_<tag>.json
"""
import argparse
import sys
from pathlib import Path

import numpy as np
from PIL import Image

HERE = Path(__file__).resolve().parent
if str(HERE) not in sys.path:
    sys.path.insert(0, str(HERE))
import v5_common as C  # noqa: E402
import v5_gap as G     # noqa: E402

PALETTE_MEAN_MAX = 8.0
PALETTE_P99_MAX = 48


def orig_alpha(orig):
    if orig.mode == 'RGBA':
        return orig.getchannel('A')
    if 'transparency' in orig.info:
        return orig.convert('RGBA').getchannel('A')
    return None


def palette_error(rgba, p_img):
    a = np.asarray(rgba.convert('RGB'), dtype=np.int16)
    b = np.asarray(p_img.convert('RGB'), dtype=np.int16)
    d = np.abs(a - b).max(axis=2)
    return {'mean': round(float(d.mean()), 3),
            'p99': int(np.percentile(d, 99)),
            'max': int(d.max()),
            'over16_pct': round(float((d > 16).mean() * 100), 2)}


def src_for(name, purpose):
    return C.NB_RAW_D / ((name + '_r1.png') if purpose == 'regen' else (name + '.png'))


def finalize(name, purpose='gen', tag='v0'):
    orig = Image.open(C.POPUP / (name + '.png'))
    orig.load()
    raw = Image.open(src_for(name, purpose)).convert('RGB')
    out = raw.resize(orig.size, Image.LANCZOS).convert('RGBA')

    alpha = orig_alpha(orig)
    if alpha is not None:
        out.putalpha(alpha)

    boxes = C.merged_boxes(name)
    gaps_found = G.detect_gaps(np.asarray(C.over_bg(out), dtype=np.uint8), boxes)
    fixed = []
    if gaps_found:
        out, fixed = G.fix_gaps(out, gaps_found)
    gaps_left = G.detect_gaps(np.asarray(C.over_bg(out), dtype=np.uint8), boxes)

    saved_mode = orig.mode
    perr = None
    out_f = C.CAND_D / ('%s_%s.png' % (name, tag))
    out_f.parent.mkdir(parents=True, exist_ok=True)
    if orig.mode == 'P':
        p_img = out.quantize(colors=256, method=Image.FASTOCTREE)
        perr = palette_error(out, p_img)
        if perr['mean'] <= PALETTE_MEAN_MAX and perr['p99'] <= PALETTE_P99_MAX:
            if alpha is not None and p_img.palette is not None:
                # P 모드는 팔레트별 알파를 transparency 바이트로 저장해야 투명도가 남는다.
                pal = p_img.getpalette('RGBA') or []
                if len(pal) >= 4:
                    p_img.info['transparency'] = bytes(pal[3::4])
            p_img.save(out_f, format='PNG')
            saved_mode = 'P'
        else:
            out.save(out_f, format='PNG')
            saved_mode = 'RGBA(fallback)'
    elif orig.mode == 'RGBA':
        out.save(out_f, format='PNG')
        saved_mode = 'RGBA'
    else:
        out.convert('RGB').save(out_f, format='PNG')
        saved_mode = 'RGB'

    rec = {'name': name, 'tag': tag, 'src': str(src_for(name, purpose)),
           'size': list(orig.size), 'orig_mode': orig.mode, 'saved_mode': saved_mode,
           'alpha_from_orig': alpha is not None, 'palette_error': perr,
           'gaps_found': gaps_found, 'gaps_fixed': fixed, 'gaps_remaining': gaps_left}
    C.write_json(C.META_D / ('%s_final_%s.json' % (name, tag)), rec)
    C.log('  final %s[%s]: %s gaps %d→%d남음 palette=%s'
          % (name, tag, saved_mode, len(gaps_found), len(gaps_left),
             'ok' if (perr is None or saved_mode == 'P') else 'fallback'))
    C.note('final %s[%s]: %s gaps found %d fixed %d remaining %d%s'
           % (name, tag, saved_mode, len(gaps_found), len(fixed), len(gaps_left),
              (' palette_mean=%.2f p99=%d' % (perr['mean'], perr['p99'])) if perr else ''))
    return {'path': out_f, 'meta': rec}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--names', default=','.join(C.NAMES))
    ap.add_argument('--purpose', default='gen', choices=['gen', 'regen'])
    a = ap.parse_args()
    C.ensure_dirs()
    for name in [n.strip() for n in a.names.split(',') if n.strip()]:
        C.log('==', name)
        finalize(name, a.purpose, 'v0' if a.purpose == 'gen' else 'v1')


if __name__ == '__main__':
    main()
