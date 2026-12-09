import argparse
import json
import re
import sys
import time
from datetime import datetime
from pathlib import Path

import cv2
import numpy as np
from PIL import Image

HERE = Path(__file__).resolve().parent
POPUP_DIR = HERE.parent / 'popup_dec'
PROJECT_ROOT = HERE.parents[2]
sys.path.insert(0, str(PROJECT_ROOT / 'tools'))
from ocr_text_mask import BG, detector            # noqa: E402  (yaml 차단 + TextDetector 설정)
from lama_erase import auto_mask                  # noqa: E402

SCALE = 2
PAD = 16
HUGE_FRAC = 0.30
GROW = 3


def detect(det, img):
    h, w = img.shape[:2]
    det.preprocess_op = det.get_preprocess(max(h, w))
    pre = det.preprocess_op(img)
    if pre is None:
        return []
    preds = det.infer(pre)[0]
    boxes, scores = det.postprocess_op(preds, (h, w))
    out = []
    if boxes is None or len(boxes) == 0:
        return out
    for b, s in zip(boxes, scores):
        b = det.order_points_clockwise(np.asarray(b, np.float32))
        b = det.clip_det_res(b, h, w)
        rw = int(np.linalg.norm(b[0] - b[1]))
        rh = int(np.linalg.norm(b[0] - b[3]))
        if rw <= 3 or rh <= 3:
            continue
        out.append((b, float(s)))
    return out


def composite(rgba):
    a = rgba[:, :, 3:4].astype(np.float32) / 255.0
    return (rgba[:, :, :3] * a + np.array(BG, np.float32) * (1 - a)).astype(np.uint8)


def quads_of(det, rgba):
    comp = composite(rgba)
    h, w = comp.shape[:2]
    big = cv2.resize(comp, (w * SCALE, h * SCALE), interpolation=cv2.INTER_CUBIC)
    big = cv2.copyMakeBorder(big, PAD, PAD, PAD, PAD, cv2.BORDER_CONSTANT, value=BG)
    res = []
    for q, s in detect(det, big):
        res.append(((q - PAD) / SCALE, s))
    return comp, res


def sort_lines(items):
    keyed = sorted(items, key=lambda b: (b['y'] + b['h'] / 2, b['x']))
    lines = []
    for b in keyed:
        c = b['y'] + b['h'] / 2
        best, best_d = None, None
        for ln in lines:
            d = abs(c - ln['c'])
            if d <= 0.5 * max(ln['h'], b['h']) and (best_d is None or d < best_d):
                best, best_d = ln, d
        if best is not None:
            best['items'].append(b)
        else:
            lines.append({'c': c, 'h': b['h'], 'items': [b]})
    out = []
    for ln in lines:
        out.extend(sorted(ln['items'], key=lambda b: b['x']))
    return out


def process(det, name, src, out_root):
    t0 = time.perf_counter()
    rgba = np.array(Image.open(src).convert('RGBA'))
    H, W = rgba.shape[:2]
    comp, quads = quads_of(det, rgba)

    kept, dropped = [], []
    for q, s in quads:
        xs, ys = q[:, 0], q[:, 1]
        x0 = int(np.clip(np.floor(xs.min()), 0, W - 1))
        x1 = int(np.clip(np.ceil(xs.max()) + 1, 1, W))
        y0 = int(np.clip(np.floor(ys.min()), 0, H - 1))
        y1 = int(np.clip(np.ceil(ys.max()) + 1, 1, H))
        bw, bh = x1 - x0, y1 - y0
        if bw <= 3 or bh <= 3:
            continue
        rec = {'x': x0, 'y': y0, 'w': bw, 'h': bh, 'score': round(s, 3)}
        if bw * bh >= HUGE_FRAC * W * H:
            rec['area_frac'] = round(bw * bh / (W * H), 3)
            dropped.append(rec)
            continue
        kept.append(rec)

    kept = sort_lines(kept)
    boxes = [{'id': i, 'x': b['x'], 'y': b['y'], 'w': b['w'], 'h': b['h'], 'score': b['score']}
             for i, b in enumerate(kept, 1)]

    bdir, mdir, odir = (out_root / d for d in ('boxes', 'masks', 'overlay'))
    for d in (bdir, mdir, odir):
        d.mkdir(parents=True, exist_ok=True)
    (bdir / f'{name}.json').write_text(
        json.dumps(boxes, ensure_ascii=False, indent=2), encoding='utf-8')

    region = np.zeros((H, W), np.uint8)
    for b in boxes:
        cv2.rectangle(region, (b['x'], b['y']), (b['x'] + b['w'] - 1, b['y'] + b['h'] - 1), 255, -1)
    strokes = auto_mask(rgba, grow=0, border=0)
    text = cv2.bitwise_and(strokes, region)
    ker = cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (2 * GROW + 1, 2 * GROW + 1))
    mask = cv2.bitwise_and(cv2.dilate(text, ker), region)
    Image.fromarray(mask).save(mdir / f'{name}.png')

    ov = comp.copy()
    for b in boxes:
        cv2.rectangle(ov, (b['x'], b['y']), (b['x'] + b['w'] - 1, b['y'] + b['h'] - 1), (255, 0, 0), 2)
        if b['h'] >= 16 and b['y'] + 14 <= H:
            org = (b['x'] + 2, b['y'] + 13)
        else:
            org = (b['x'] + 2, max(10, b['y'] - 3))
        cv2.putText(ov, str(b['id']), org, cv2.FONT_HERSHEY_SIMPLEX, 0.45, (255, 0, 0), 1, cv2.LINE_AA)
    Image.fromarray(ov).save(odir / f'{name}.png')

    return {'name': name, 'boxes': len(boxes), 'excluded': dropped,
            'sec': round(time.perf_counter() - t0, 1)}


def resolve_names(raw, missing_log):
    names = []
    for n in raw:
        if (POPUP_DIR / f'{n}.png').exists():
            names.append(n)
            continue
        prefix = re.sub(r'_\d+$', '', n)
        cands = sorted(p.stem for p in POPUP_DIR.glob(f'{prefix}*.png'))
        if cands:
            missing_log.append(f'{n} → {cands[0]} (같은 group 첫 페이지)')
            names.append(cands[0])
        else:
            missing_log.append(f'{n} → 없음 (건너뜀)')
    return names


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--names', help='콤마 구분 이름(확장자 제외)')
    ap.add_argument('--all', action='store_true', help='popup_dec의 모든 PNG')
    ap.add_argument('--out', type=Path, default=HERE.parent / 'work', help='출력 폴더')
    a = ap.parse_args()

    if a.all:
        raw = sorted(p.stem for p in POPUP_DIR.glob('*.png'))
    elif a.names:
        raw = [n.strip() for n in a.names.split(',') if n.strip()]
    else:
        ap.error('--names 또는 --all 중 하나')
    if not raw:
        ap.error('입력 이미지가 없다')

    missing_log = []
    names = resolve_names(raw, missing_log)
    a.out.mkdir(parents=True, exist_ok=True)

    t_all = time.perf_counter()
    det = detector()
    stats = []
    for n in names:
        try:
            st = process(det, n, POPUP_DIR / f'{n}.png', a.out)
        except Exception as e:
            st = {'name': n, 'boxes': 0, 'excluded': [], 'sec': 0.0, 'error': repr(e)}
        stats.append(st)
        err = f" ERROR={st['error']}" if 'error' in st else ''
        print(f"{st['name']}: boxes={st['boxes']} excluded={len(st['excluded'])} "
              f"t={st['sec']}s{err}", flush=True)

    total = round(time.perf_counter() - t_all, 1)
    lines = [f"## ocr_boxes {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}",
             f"- 검출: PP-OCRv4 det만, {SCALE}x 확대, pad {PAD}, 큰 상자 제외 임계 {HUGE_FRAC:.0%}, "
             f"획 마스크 {GROW}px 팽창",
             f"- 총 {len(names)}장, 소요 {total}s"]
    if missing_log:
        lines.append('- 이름 치환: ' + '; '.join(missing_log))
    lines.append('')
    lines.append('| 파일 | 상자 | 제외 | 시간(s) |')
    lines.append('|---|---|---|---|')
    for st in stats:
        lines.append(f"| {st['name']} | {st['boxes']} | {len(st['excluded'])} | {st['sec']} |")
    exc = [(st['name'], d) for st in stats for d in st['excluded']]
    if exc:
        lines.append('')
        lines.append('### 제외한 오검출(면적 30% 이상)')
        for nm, d in exc:
            lines.append(f"- {nm}: x={d['x']} y={d['y']} w={d['w']} h={d['h']} "
                         f"score={d['score']} 면적 {d['area_frac']:.0%}")
    errs = [f"- {st['name']}: {st['error']}" for st in stats if 'error' in st]
    if errs:
        lines.append('')
        lines.append('### 오류')
        lines.extend(errs)
    notes = a.out / 'ocr_notes.md'
    with notes.open('a', encoding='utf-8') as f:
        f.write('\n'.join(lines) + '\n\n')
    print(f'총 {total}s, notes → {notes}', flush=True)


if __name__ == '__main__':
    main()
