"""튜토리얼 팝업 그림(640x755)에서 글자 줄 상자와 글자 획 마스크를 뽑는다 (2026-11-18).

tools/ocr_text_mask.py의 PP-OCRv4 검출기(yaml 가짜 모듈 차단, det만 사용)와
tools/lama_erase.py의 auto_mask(획 마스크)를 재사용한다. 인식(recognition)은 쓰지 않는다 —
글자 판독은 다음 단계에서 Gemini가 한다.

  python -I translations/tutorial-ko/pipeline/ocr_boxes.py --names a,b,c --out translations/tutorial-ko/work
  python -I translations/tutorial-ko/pipeline/ocr_boxes.py --all --out translations/tutorial-ko/work

출력 (--out 아래):
  boxes/<name>.json  [{"id","x","y","w","h","score"}, ...]  위→아래, 왼→오 순 번호
  masks/<name>.png   원본 크기 L모드, 흰색=글자 획(상자 안만), 3px 팽창
  overlay/<name>.png 원본 위에 빨간 상자+번호 (다음 단계 Gemini에 보낼 그림)
  ocr_notes.md       실행 기록(장별 상자 수, 제외한 오검출)

검출은 2배 확대 후 좌표를 되돌린다(작은 UI 글자 보존). 그림 면적 30% 이상인 상자는
오검출로 제외하고 ocr_notes.md에 남긴다.
"""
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

HERE = Path(__file__).resolve().parent            # translations/tutorial-ko/pipeline
POPUP_DIR = HERE.parent / 'popup_dec'             # 입력 (수정 금지)
PROJECT_ROOT = HERE.parents[2]                    # exvius-offline-ko
sys.path.insert(0, str(PROJECT_ROOT / 'tools'))
from ocr_text_mask import BG, detector            # noqa: E402  (yaml 차단 + TextDetector 설정)
from lama_erase import auto_mask                  # noqa: E402

SCALE = 2                                          # 작은 글자용 2배 확대 후 좌표 복원
PAD = 16                                           # 가장자리 글자용 여백
HUGE_FRAC = 0.30                                   # 그림 면적 30% 이상 상자는 오검출로 제외
GROW = 3                                           # 획 마스크 팽창 px


def detect(det, img):
    """rapidocr TextDetector.__call__와 같지만 elapse 대신 스코어를 남긴다."""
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
    """투명부를 BG색으로 깔고 RGB 배열로 만든다 (검출·오버레이 공용)."""
    a = rgba[:, :, 3:4].astype(np.float32) / 255.0
    return (rgba[:, :, :3] * a + np.array(BG, np.float32) * (1 - a)).astype(np.uint8)


def quads_of(det, rgba):
    """2배 확대 + pad 후 검출, 좌표를 원본 크기로 되돌린 [(quad, score), ...]."""
    comp = composite(rgba)
    h, w = comp.shape[:2]
    big = cv2.resize(comp, (w * SCALE, h * SCALE), interpolation=cv2.INTER_CUBIC)
    big = cv2.copyMakeBorder(big, PAD, PAD, PAD, PAD, cv2.BORDER_CONSTANT, value=BG)
    res = []
    for q, s in detect(det, big):
        res.append(((q - PAD) / SCALE, s))
    return comp, res


def sort_lines(items):
    """위→아래, 같은 줄은 왼→오.

    상자 '중심 y'로 정렬한 뒤 중심이 기준 중심의 0.5*max(높이) 안에 드는 상자를 같은 줄로 묶는다.
    - 기준(첫 상자)을 고정해 한 상자가 여러 줄을 잇는 연쇄 합병을 막는다(연쇄 합병은 y 역전의 원인).
    - 겹침 기준 대신 중심 기준이므로, 높이가 큰 상자(40px) 옆의 짧은 글자 줄(560~565)이
      그 큰 상자에 끌려 묶이지 않는다(tuto10000_1의 39px 역전).
    줄은 중심 오름차순(생성 순서)으로, 줄 안은 x 오름차순으로 번호를 매긴다.
    """
    keyed = sorted(items, key=lambda b: (b['y'] + b['h'] / 2, b['x']))
    lines = []
    for b in keyed:
        c = b['y'] + b['h'] / 2
        best, best_d = None, None
        for ln in lines:                   # 가장 가까운 줄 하나에만 가입(먼 줄로 새는 것 방지)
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
    """한 장 처리 → (통계 dict). 실패하면 'error' 키를 남긴다."""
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
        if bw * bh >= HUGE_FRAC * W * H:         # 그림 전체 30% 이상 → 오검출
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

    # 획 마스크: 원본 크기, 상자 안만, 3px 팽창
    region = np.zeros((H, W), np.uint8)
    for b in boxes:
        cv2.rectangle(region, (b['x'], b['y']), (b['x'] + b['w'] - 1, b['y'] + b['h'] - 1), 255, -1)
    strokes = auto_mask(rgba, grow=0, border=0)
    text = cv2.bitwise_and(strokes, region)
    ker = cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (2 * GROW + 1, 2 * GROW + 1))
    mask = cv2.bitwise_and(cv2.dilate(text, ker), region)
    Image.fromarray(mask).save(mdir / f'{name}.png')

    # 오버레이: 빨간 상자 + 번호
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
    """없는 이름은 같은 group의 첫 페이지로 바꾼다."""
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
        except Exception as e:                      # 한 장 실패가 전체를 멈추지 않게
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
