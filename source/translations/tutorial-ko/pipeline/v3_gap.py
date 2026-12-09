# -*- coding: utf-8 -*-
import json
import sys
from pathlib import Path

import cv2
import numpy as np
from PIL import Image

HERE = Path(__file__).resolve().parent
if str(HERE) not in sys.path:
    sys.path.insert(0, str(HERE))
import v3_common as C  # noqa: E402

GROW = 10
SPACE_MIN = 8
MIN_LINE_H = 5
MIN_COLS = 6
MAX_GAP = 60
TEXT_THR = 40


def luma(rgb):
    r = rgb[..., 0].astype(np.float32)
    g = rgb[..., 1].astype(np.float32)
    b = rgb[..., 2].astype(np.float32)
    return 0.299 * r + 0.587 * g + 0.114 * b


def diff_map(rgb, ksize=31):
    L = np.clip(luma(rgb), 0, 255).astype(np.uint8)
    k = ksize if ksize % 2 == 1 else ksize + 1
    bg = cv2.medianBlur(L, k)
    return np.abs(L.astype(np.int16) - bg.astype(np.int16)).astype(np.uint8)


def region_threshold(dsub):
    try:
        t, _ = cv2.threshold(dsub, 0, 255, cv2.THRESH_BINARY + cv2.THRESH_OTSU)
    except cv2.error:
        t = 60
    return int(min(120.0, max(float(TEXT_THR), 0.9 * float(t))))


def text_mask(rgb, ksize=31, thr=None):
    d = diff_map(rgb, ksize)
    return d > (TEXT_THR if thr is None else thr)


def _median(v):
    return float(np.median(v)) if v else None


def detect_gaps(rgb, boxes, grow=GROW):
    diff = diff_map(rgb)
    H, W = diff.shape
    out = []
    for b in boxes:
        if not b.get('is_japanese'):
            continue
        bx0 = max(0, int(b['x']) - grow)
        bx1 = min(W, int(b['x']) + int(b['w']) + grow)
        by0 = max(0, int(b['y']) - grow)
        by1 = min(H, int(b['y']) + int(b['h']) + grow)
        if bx1 - bx0 < 8 or by1 - by0 < MIN_LINE_H:
            continue
        dsub = diff[by0:by1, bx0:bx1]
        thr_px = region_threshold(dsub)
        sub = dsub > thr_px
        rowc = sub.sum(axis=1)
        lines = []
        s = None
        for i, c in enumerate(rowc):
            if c >= 2:
                if s is None:
                    s = i
            elif s is not None:
                lines.append((s, i - 1))
                s = None
        if s is not None:
            lines.append((s, len(rowc) - 1))
        for r0, r1 in lines:
            if r0 <= 0 or r1 >= len(rowc) - 1:
                continue
            if r1 - r0 + 1 < MIN_LINE_H:
                continue
            band = sub[r0:r1 + 1]
            colc = band.sum(axis=0)
            cols = np.where(colc >= 1)[0]
            if len(cols) < MIN_COLS:
                continue
            lx0, lx1 = int(cols[0]), int(cols[-1])
            runs = []
            ss = None
            for x in range(lx0, lx1 + 1):
                if colc[x] < 1:
                    if ss is None:
                        ss = x
                elif ss is not None:
                    runs.append((ss, x - 1))
                    ss = None
            widths = [b2 - a2 + 1 for a2, b2 in runs]
            spaces = [w for w in widths if SPACE_MIN <= w <= MAX_GAP]
            letters = [w for w in widths if w < SPACE_MIN]
            if len(spaces) >= 3:
                space_w = _median(sorted(spaces)[:-1])
            elif len(spaces) == 2:
                space_w = float(min(spaces))
            elif len(spaces) == 1:
                space_w = float(spaces[0])
            else:
                space_w = max(10.0, (letters and _median(letters) or 4.0) * 2.5)
            letter_w = _median(letters) if letters else 4.0
            thr = max(14.0, 1.8 * space_w)
            for (a2, b2), w in zip(runs, widths):
                if w < thr or w > MAX_GAP:
                    continue
                out.append({
                    'box_id': b.get('id'),
                    'line_x0': bx0 + lx0, 'line_x1': bx0 + lx1,
                    'y0': by0 + r0, 'y1': by0 + r1,
                    'gap_x0': bx0 + a2, 'gap_x1': bx0 + b2,
                    'width': int(w), 'space_w': round(space_w, 1),
                    'letter_w': round(float(letter_w), 1), 'thr': round(thr, 1),
                })
    return out


def fix_gaps(rgba_img, gaps):
    a = np.array(rgba_img.convert('RGBA'), dtype=np.uint8)
    H, W = a.shape[:2]
    done = []
    for g in gaps:
        x0, x1 = int(g['line_x0']), int(g['line_x1'])
        y0, y1 = int(g['y0']), int(g['y1'])
        gx0, gx1 = int(g['gap_x0']), int(g['gap_x1'])
        d = float(g['width']) - float(g['letter_w'])
        if d < 2:
            continue
        if x0 <= 0 or x1 >= W - 1 or y0 <= 0 or y1 >= H - 1:
            continue
        if not (x0 < gx0 <= gx1 < x1):
            continue
        dd = int(round(d))
        s = dd // 2
        t = dd - s
        band = a[y0:y1 + 1, x0:x1 + 1].copy()
        bw = band.shape[1]
        g0 = gx0 - x0
        g1 = gx1 - x0
        left_w = g0
        right_w = bw - (g1 + 1)
        if left_w <= 0 or right_w <= 0:
            continue
        if t > W - x1 - 1:
            continue
        new = band.copy()
        if s < left_w:
            new[:, s:s + left_w] = band[:, :left_w]
        else:
            new[:, s:s + left_w] = band[:, :left_w]
        if t < right_w:
            new[:, g1 + 1 - t:g1 + 1 - t + right_w] = band[:, g1 + 1:bw]
        else:
            new[:, g1 + 1 - t:g1 + 1 - t + right_w] = band[:, g1 + 1:bw]
        fillL = a[y0:y1 + 1, x0 - 1:x0]
        fillR = a[y0:y1 + 1, x1 + 1:x1 + 2]
        if s > 0:
            new[:, :s] = fillL
        if t > 0:
            new[:, bw - t:bw] = fillR
        a[y0:y1 + 1, x0:x1 + 1] = new
        done.append(dict(g, shift_left=s, shift_right=t, removed=dd))
    return Image.fromarray(a, 'RGBA'), done


def selftest():
    p = C.ROOT / 'popup_ko_v2' / 'tutoLB1.png'
    im = Image.open(p)
    rgb = np.asarray(C.over_bg(im), dtype=np.uint8)
    boxes = C.load_boxes('tutoLB1')
    b11 = [b for b in boxes if b.get('id') == 11]
    assert b11, 'tutoLB1 box 11 없음'
    boxes = [dict(b11[0], is_japanese=True)]
    gaps = detect_gaps(rgb, boxes)
    hit = [g for g in gaps if 20 <= g['width'] <= 34 and 130 <= g['gap_x0'] <= 165]
    res = {'image': str(p), 'gaps': gaps, 'hit': hit, 'ok': bool(hit)}
    C.write_json(C.V3 / 'gap_selftest.json', res)
    if not hit:
        C.log('SELFTEST FAIL gaps=%s' % json.dumps(gaps, ensure_ascii=False))
        return 1
    g = hit[0]
    C.log('SELFTEST OK width=%d at x=%d..%d (space_w=%.1f thr=%.1f) removed=%d'
          % (g['width'], g['gap_x0'], g['gap_x1'], g['space_w'], g['thr'],
             g['width'] - g['letter_w']))
    return 0


if __name__ == '__main__':
    raise SystemExit(selftest())
