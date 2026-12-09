# -*- coding: utf-8 -*-
import json
import sys
from pathlib import Path

import cv2
import numpy as np
from PIL import Image, ImageDraw, ImageFilter, ImageFont

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
POPUP = ROOT / 'popup_dec'
WORK = ROOT / 'work'
BOXES_D = WORK / 'boxes'
READ_D = WORK / 'read'
NB_RAW_D = WORK / 'nb_raw'
MASK_D = WORK / 'mask_v2'
KO_V1_D = ROOT / 'popup_ko'
KO_V2_D = ROOT / 'popup_ko_v2'
SHEETS_D = ROOT / 'sheets'
FONT_F = Path('C:/Windows/Fonts/malgun.ttf')

NAMES = ['tuto1000_1', 'tuto6100_1', 'tutoLB1']

P = {
    'block_grow': 10,
    'block_close': 15,
    'overflow_near': 24,
    'overflow_diff': 40,
    'overflow_grow': 3,
    'final_close': 15,
    'feather': 6,
    'protect_embed': 0.60,
    'protect_inner': 0.50,
}
SHEET_MAX_W = 2400


def log(*a):
    print(*a, flush=True)


def _box_ranges(b, shape, grow=0):
    h, w = shape
    x0 = max(0, int(b['x']) - grow)
    y0 = max(0, int(b['y']) - grow)
    x1 = min(w, int(b['x']) + int(b['w']) + grow)
    y1 = min(h, int(b['y']) + int(b['h']) + grow)
    if x1 <= x0 or y1 <= y0:
        return None
    return y0, y1, x0, x1


def rect_mask(shape, b, grow=0):
    m = np.zeros(shape, np.uint8)
    r = _box_ranges(b, shape, grow)
    if r:
        m[r[0]:r[1], r[2]:r[3]] = 1
    return m


def dilate(m, k):
    if k <= 0:
        return m
    ker = np.ones((2 * k + 1, 2 * k + 1), np.uint8)
    return cv2.dilate(m.astype(np.uint8), ker)


def erode(m, k):
    if k <= 0:
        return m
    ker = np.ones((2 * k + 1, 2 * k + 1), np.uint8)
    return cv2.erode(m.astype(np.uint8), ker)


def close_bin(m, size):
    if size <= 1:
        return m.astype(np.uint8)
    ker = np.ones((size, size), np.uint8)
    return cv2.morphologyEx(m.astype(np.uint8), cv2.MORPH_CLOSE, ker)


def load_boxes(name):
    coords = {b['id']: b for b in json.loads((BOXES_D / (name + '.json')).read_text(encoding='utf-8'))}
    reads = json.loads((READ_D / (name + '.json')).read_text(encoding='utf-8'))
    out = []
    for r in reads:
        c = coords.get(r['id'])
        if not c:
            continue
        out.append({'id': c['id'], 'x': c['x'], 'y': c['y'], 'w': c['w'], 'h': c['h'],
                    'is_japanese': bool(r.get('is_japanese')), 'ja': r.get('ja', '')})
    return out


def build_mask_v2(shape, boxes, diff_map):
    ja = [b for b in boxes if b['is_japanese']]
    other = [b for b in boxes if not b['is_japanese']]

    block = np.zeros(shape, np.uint8)
    ja_raw = np.zeros(shape, np.uint8)
    for b in ja:
        block = np.maximum(block, rect_mask(shape, b, P['block_grow']))
        ja_raw = np.maximum(ja_raw, rect_mask(shape, b, 0))
    block = close_bin(block, P['block_close'])

    near = dilate(ja_raw, P['overflow_near']) > 0
    cand = ((diff_map > P['overflow_diff']) & near).astype(np.uint8)
    joined = np.maximum(cand, (block > 0).astype(np.uint8))
    nlab, lab = cv2.connectedComponents(joined, connectivity=8)
    keep = np.zeros(nlab, bool)
    keep[np.unique(lab[block > 0])] = True
    keep[0] = False
    overflow = keep[lab] & (cand > 0)
    overflow = dilate(overflow.astype(np.uint8), P['overflow_grow']) > 0

    mask = (block > 0) | overflow
    n_block = int((block > 0).sum())
    n_over = int((mask.sum() - n_block))

    mask = close_bin(mask, P['final_close']) > 0

    exceptions = []
    protect = np.zeros(shape, bool)
    for b in other:
        ring = dilate(rect_mask(shape, b, 2), 2) > 0
        ring &= ~(rect_mask(shape, b, 0) > 0)
        ring_area = int(ring.sum())
        if ring_area == 0:
            continue
        ratio = float((ring & mask).sum()) / ring_area
        inner = rect_mask(shape, b, 0) > 0
        inner_cov = float((inner & mask).sum()) / max(1, int(inner.sum()))
        if ratio >= P['protect_embed'] or inner_cov >= P['protect_inner']:
            mask |= rect_mask(shape, b, P['block_grow']) > 0
            exceptions.append({'id': b.get('id'), 'ring': round(ratio, 3),
                               'inner_cov': round(inner_cov, 3),
                               'inner_px': int(inner.sum())})
            continue
        mask &= ~inner
        protect |= inner

    hard = mask
    alpha = np.where(hard, 255, 0).astype(np.uint8)
    if P['feather'] > 0:
        alpha = np.asarray(Image.fromarray(alpha, 'L').filter(
            ImageFilter.GaussianBlur(P['feather'])), dtype=np.uint8)
        core = erode(hard.astype(np.uint8), P['feather']) > 0
        alpha = np.where(core, 255, alpha).astype(np.uint8)

    info = {'n_ja': len(ja), 'n_other': len(other),
            'block_px': n_block, 'overflow_px': n_over,
            'solid_px': int(hard.sum()), 'total_px': int(shape[0] * shape[1]),
            'exceptions': exceptions, 'protect': protect}
    return alpha, hard, info


def composite_v2(orig, nb_rgba, alpha):
    a = (alpha.astype(np.float32) / 255.0)[..., None]
    o = np.asarray(orig.convert('RGBA'), dtype=np.float32)
    n = np.asarray(nb_rgba.convert('RGBA'), dtype=np.float32)
    blend = o * (1.0 - a) + n * a
    out_rgba = Image.fromarray(np.clip(blend + 0.5, 0, 255).astype(np.uint8), 'RGBA')

    if orig.mode == 'RGBA':
        return out_rgba, out_rgba

    pal = orig.getpalette() or []
    pal_img = Image.new('P', orig.size)
    pal_img.putpalette(pal + [0] * (768 - len(pal)) if len(pal) < 768 else pal[:768])
    q = out_rgba.convert('RGB').quantize(palette=pal_img, dither=Image.Dither.NONE)
    idx = np.asarray(orig, dtype=np.uint8).copy()
    qi = np.asarray(q, dtype=np.uint8)
    sel = alpha > 0
    idx[sel] = qi[sel]
    out = Image.fromarray(idx, 'P')
    out.putpalette(pal_img.getpalette())
    if 'transparency' in orig.info:
        out.info['transparency'] = orig.info['transparency']
    return out, out_rgba


def luma(rgb):
    r = rgb[..., 0].astype(np.float32)
    g = rgb[..., 1].astype(np.float32)
    b = rgb[..., 2].astype(np.float32)
    return 0.299 * r + 0.587 * g + 0.114 * b


def seam_metric(comp_rgb, hard, band=2):
    m = hard.astype(np.uint8)
    if m.sum() == 0:
        return None
    inner = (m > 0) & (erode(m, band) == 0)
    outer = (dilate(m, band) > 0) & (m == 0)
    if inner.sum() == 0 or outer.sum() == 0:
        return None
    L = luma(comp_rgb)
    mi = float(L[inner].mean())
    mo = float(L[outer].mean())
    return {'inner': round(mi, 2), 'outer': round(mo, 2),
            'abs_diff': round(abs(mi - mo), 3),
            'inner_px': int(inner.sum()), 'outer_px': int(outer.sum())}


def clip_metric(diff_map, hard, protect=None, near=None):
    m = hard.astype(np.uint8)
    if m.sum() == 0:
        return {'spots': 0, 'outside_px': 0, 'boundary_hit': 0.0}
    out = ((diff_map > P['overflow_diff']) & (m == 0))
    if protect is not None:
        out &= ~protect
    outside = out.astype(np.uint8)
    n = int(outside.sum())
    border = ((dilate(m, 1) > 0) & (m == 0))
    bn = int(border.sum())
    hit = float(((diff_map > P['overflow_diff']) & border).sum()) / bn if bn else 0.0
    if n == 0:
        return {'spots': 0, 'outside_px': 0, 'boundary_hit': round(100.0 * hit, 3),
                'near_text_spots': 0, 'cross_spots': 0}
    nlab, lab = cv2.connectedComponents(outside, connectivity=8)
    bl = lab[border]
    touch = np.unique(bl[bl > 0])
    dd = (diff_map > P['overflow_diff'])
    ins = dd & (m > 0)
    cross = (out & (dilate(ins.astype(np.uint8), 1) > 0)).astype(np.uint8)
    cross_spots = 0
    if cross.sum():
        hit_labels = np.unique(lab[cross > 0])
        cross_spots = int(len(hit_labels[hit_labels > 0]))
    near_spots = 0
    if near is not None:
        nl2, lab2 = cv2.connectedComponents((out & near).astype(np.uint8), connectivity=8)
        bl2 = lab2[border]
        near_spots = int(len(np.unique(bl2[bl2 > 0])))
    return {'spots': int(len(touch)), 'outside_px': n,
            'boundary_hit': round(100.0 * hit, 3),
            'near_text_spots': near_spots,
            'cross_spots': cross_spots}


def outside_match(out_rgba_img, orig, alpha):
    a = np.asarray(orig.convert('RGBA'), dtype=np.uint8)
    b = np.asarray(out_rgba_img.convert('RGBA'), dtype=np.uint8)
    sel = (alpha == 0)
    n = int(sel.sum())
    if n == 0:
        return {'checked': 0, 'mismatch': 0}
    mm = int((a[sel] != b[sel]).any(axis=1).sum())
    return {'checked': n, 'mismatch': mm}


def step_sheet(rows):
    SHEETS_D.mkdir(parents=True, exist_ok=True)
    gap = 8
    font = ImageFont.truetype(str(FONT_F), 22)
    th = 32
    cells_w = None
    sheet_rows = []
    for name, paths in rows:
        imgs = []
        for label, p in paths:
            im = Image.open(p).convert('RGB')
            if cells_w is None:
                cells_w = im.width
            if im.width != cells_w:
                im = im.resize((cells_w, int(im.height * cells_w / im.width)), Image.LANCZOS)
            canvas = im.copy()
            d = ImageDraw.Draw(canvas)
            tw = int(d.textlength(label, font=font))
            d.rectangle([6, 6, 6 + tw + 14, 6 + th], fill=(0, 0, 0))
            d.text((13, 10), label, fill=(255, 235, 120), font=font)
            imgs.append(canvas)
        hh = max(i.height for i in imgs)
        row = Image.new('RGB', (cells_w * len(imgs) + gap * (len(imgs) - 1), hh), (32, 32, 32))
        x = 0
        for im in imgs:
            row.paste(im, (x, 0))
            x += cells_w + gap
        sheet_rows.append(row)
    W = sheet_rows[0].width
    H = sum(r.height for r in sheet_rows) + gap * (len(sheet_rows) - 1)
    sheet = Image.new('RGB', (W, H), (24, 24, 24))
    y = 0
    for r in sheet_rows:
        sheet.paste(r, (0, y))
        y += r.height + gap
    if sheet.width > SHEET_MAX_W:
        s = SHEET_MAX_W / sheet.width
        sheet = sheet.resize((SHEET_MAX_W, max(1, int(round(sheet.height * s)))), Image.LANCZOS)
    out = SHEETS_D / 'pilot_nb21_v2.png'
    sheet.save(out, format='PNG')
    log('  sheet: %s %s' % (out, sheet.size))


def main():
    MASK_D.mkdir(parents=True, exist_ok=True)
    KO_V2_D.mkdir(parents=True, exist_ok=True)

    metrics = {}
    sheet_rows = []
    for name in NAMES:
        log('==', name)
        orig = Image.open(POPUP / (name + '.png'))
        orig.load()
        nb_raw = Image.open(NB_RAW_D / (name + '.png'))
        nb_rgba = nb_raw.convert('RGB').resize(orig.size, Image.LANCZOS)
        boxes = load_boxes(name)
        shape = (orig.height, orig.width)

        o_rgb = np.asarray(orig.convert('RGB'), dtype=np.int16)
        n_rgb = np.asarray(nb_rgba, dtype=np.int16)
        diff_map = np.abs(o_rgb - n_rgb).max(axis=2).astype(np.uint8)

        ja_raw = np.zeros(shape, np.uint8)
        for b in boxes:
            if b['is_japanese']:
                ja_raw = np.maximum(ja_raw, rect_mask(shape, b, 0))
        near = dilate(ja_raw, P['overflow_near']) > 0

        alpha, hard, info = build_mask_v2(shape, boxes, diff_map)
        Image.fromarray(alpha, 'L').save(MASK_D / (name + '.png'), format='PNG')

        out_img, out_rgba = composite_v2(orig, nb_rgba, alpha)
        save_kw = {}
        if orig.mode == 'P' and 'transparency' in orig.info:
            save_kw['transparency'] = orig.info['transparency']
        out_img.save(KO_V2_D / (name + '.png'), format='PNG', **save_kw)

        saved = Image.open(KO_V2_D / (name + '.png'))
        saved.load()
        same_size = saved.size == orig.size and saved.mode == orig.mode
        comp_rgb = np.asarray(saved.convert('RGB'), dtype=np.uint8)
        om = outside_match(saved, orig, alpha)

        v1 = Image.open(KO_V1_D / (name + '.png'))
        v1.load()
        v1_hard = np.zeros(shape, np.uint8)
        for b in boxes:
            if b['is_japanese']:
                v1_hard = np.maximum(v1_hard, rect_mask(shape, b, 4))
        v1_hard = v1_hard > 0
        v1_rgb = np.asarray(v1.convert('RGB'), dtype=np.uint8)

        rec = {
            'size': list(orig.size), 'mode': orig.mode, 'same_size_mode': same_size,
            'mask_percent': round(100.0 * info['solid_px'] / info['total_px'], 2),
            'feather_percent': round(100.0 * float((alpha > 0).sum()) / info['total_px'], 2),
            'block_percent': round(100.0 * info['block_px'] / info['total_px'], 2),
            'overflow_percent': round(100.0 * info['overflow_px'] / info['total_px'], 2),
            'n_ja': info['n_ja'], 'n_other': info['n_other'],
            'protect_exceptions': info['exceptions'],
            'seam_v1': seam_metric(v1_rgb, v1_hard),
            'seam_v2': seam_metric(comp_rgb, hard),
            'seam_v2_nb': seam_metric(np.asarray(nb_rgba, dtype=np.uint8), hard),
            'seam_v1_nb': seam_metric(np.asarray(nb_rgba, dtype=np.uint8), v1_hard),
            'clip_v1': clip_metric(diff_map, v1_hard, info['protect'], near),
            'clip_v2': clip_metric(diff_map, hard, info['protect'], near),
            'outside_match': om,
            'v1_mask_percent': round(100.0 * float(v1_hard.sum()) / info['total_px'], 2),
        }
        metrics[name] = rec
        log('  mask %.2f%% (block %.2f / overflow %.2f) feather %.2f%% v1 %.2f%%'
            % (rec['mask_percent'], rec['block_percent'], rec['overflow_percent'],
               rec['feather_percent'], rec['v1_mask_percent']))
        log('  seam v1 %s v2 %s' % (rec['seam_v1'] and rec['seam_v1']['abs_diff'],
                                    rec['seam_v2'] and rec['seam_v2']['abs_diff']))
        log('  clip v1 %s v2 %s' % (rec['clip_v1'], rec['clip_v2']))
        log('  outside checked=%d mismatch=%d  exceptions=%d'
            % (om['checked'], om['mismatch'], len(info['exceptions'])))

        sheet_rows.append((name, [
            ('원본', str(POPUP / (name + '.png'))),
            ('nb_raw(축소)', str(NB_RAW_D / (name + '.png'))),
            ('v1 합성', str(KO_V1_D / (name + '.png'))),
            ('v2 합성', str(KO_V2_D / (name + '.png'))),
        ]))

    (MASK_D / 'metrics_v2.json').write_text(
        json.dumps(metrics, ensure_ascii=False, indent=1), encoding='utf-8')
    step_sheet(sheet_rows)
    log('METRICS_FILE %s' % (MASK_D / 'metrics_v2.json'))
    print('SUMMARY', json.dumps({
        n: {'mask%': metrics[n]['mask_percent'],
            'seam_v1': (metrics[n]['seam_v1'] or {}).get('abs_diff'),
            'seam_v2': (metrics[n]['seam_v2'] or {}).get('abs_diff'),
            'clip_v1': metrics[n]['clip_v1']['spots'],
            'clip_v2': metrics[n]['clip_v2']['spots'],
            'exc': len(metrics[n]['protect_exceptions']),
            'outside_mm': metrics[n]['outside_match']['mismatch']} for n in NAMES},
        ensure_ascii=False))


if __name__ == '__main__':
    main()
