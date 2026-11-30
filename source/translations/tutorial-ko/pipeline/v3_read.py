# -*- coding: utf-8 -*-
"""v3 1단계 — 팝업 6장의 일본어 원문 읽기.

  python -I -X utf8 pipeline/v3_read.py [--names a,b] [--force]

- 모델 gemini-3.5-flash-lite, thinkingLevel low(400이면 빼고 재호출).
- 한 요청에 (1) 번호 덧그린 전체 그림(work/overlay), (2) 상자마다 'box id=N' 텍스트 바로 뒤에
  그 상자를 사방 4px 여유로 잘라 낸 그림을 순서대로 넣는다(상자 번호 오짝짓기 방지).
- 응답 [{id, ja, is_japanese}] → work/v3/read/<name>.json
- 의심(상자 폭 대비 지나치게 긴 ja) 상자는 그 상자 그림 하나만 보내 다시 읽는다.
"""
import argparse
import json
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
if str(HERE) not in sys.path:
    sys.path.insert(0, str(HERE))
import v3_common as C  # noqa: E402

READ_PROMPT = (
    'The first image is a game tutorial popup screenshot with numbered red boxes. '
    'After it, for each box id you are given the text "box id=N" followed immediately by a cropped image '
    'showing exactly that box (with 4px margin). '
    'Transcribe ONLY the text visible inside each crop. Never take text from a neighbouring box; '
    'the crop that follows a marker belongs to that marker and nothing else. '
    'ja = the visible characters exactly as seen (copy them, do not translate). '
    'If a box has no characters (only an icon or artwork), use an empty string. '
    'is_japanese = true if the text contains at least one kana or kanji; katakana proper nouns count. '
    'Reply ONLY with a JSON array of objects [{"id":1,"ja":"...","is_japanese":true}, ...] '
    'covering every box id exactly once, in ascending id order.'
)

SINGLE_PROMPT = (
    'This crop shows one box of a game tutorial popup. '
    'Transcribe ONLY the characters visible inside it, exactly as seen; do not translate and do not guess. '
    'is_japanese = true if it contains at least one kana or kanji. '
    'Reply ONLY with a JSON array with one object: [{"id":%d,"ja":"...","is_japanese":true}].'
)


def read_page(name, force=False):
    out_f = C.READ_D / (name + '.json')
    if out_f.exists() and not force:
        C.log('  read exists, skip')
        return C.read_json(out_f)
    boxes = C.load_boxes(name)
    if not boxes:
        raise SystemExit('%s: work/boxes/%s.json 없음' % (name, name))
    orig = C.over_bg(C.Image.open(C.POPUP / (name + '.png')))
    overlay = C.Image.open(C.OVERLAY_D / (name + '.png')).convert('RGB')
    ids = [b['id'] for b in boxes]
    parts = [C.img_part(overlay),
             {'text': READ_PROMPT + '\nBox ids: ' + json.dumps(ids)}]
    for b in boxes:
        parts.append({'text': 'box id=%d' % b['id']})
        parts.append(C.img_part(C.crop_pad(orig, b, 4)))
    resp = C.gemini_call(C.READ_MODEL, parts, name + ':read', thinking=True, timeout=300)
    arr = C.parse_json_array(C.gemini_text(resp))
    got = {}
    for it in arr:
        try:
            i = int(it.get('id'))
        except (TypeError, ValueError):
            continue
        got[i] = {'id': i, 'ja': str(it.get('ja') or '').strip(),
                  'is_japanese': bool(it.get('is_japanese'))}
    items = [got.get(i, {'id': i, 'ja': '', 'is_japanese': False}) for i in ids]

    # ---- 의심 상자: 상자 폭 대비 너무 긴 ja → 그 상자만 다시 읽기
    box_by_id = {b['id']: b for b in boxes}
    suspicious = []
    for it in items:
        b = box_by_id.get(it['id'])
        if not b or b['h'] <= 0:
            continue
        fit = b['w'] / (b['h'] * 0.6)          # 들어갈 글자 수 추정
        if it['ja'] and len(it['ja']) > 2.0 * fit:
            suspicious.append({'id': it['id'], 'len': len(it['ja']), 'fit': round(fit, 1),
                               'w': b['w'], 'h': b['h'], 'ja': it['ja']})
    for s in suspicious:
        b = box_by_id[s['id']]
        parts2 = [C.img_part(C.crop_pad(orig, b, 4)), {'text': SINGLE_PROMPT % s['id']}]
        resp2 = C.gemini_call(C.READ_MODEL, parts2, name + ':read_fix%d' % s['id'],
                              thinking=True, timeout=180)
        try:
            arr2 = C.parse_json_array(C.gemini_text(resp2))
        except SystemExit:
            arr2 = []
        for it2 in arr2:
            try:
                if int(it2.get('id')) != s['id']:
                    continue
            except (TypeError, ValueError):
                continue
            items = [{'id': it['id'],
                      'ja': str(it2.get('ja') or '').strip(),
                      'is_japanese': bool(it2.get('is_japanese'))}
                     if it['id'] == s['id'] else it for it in items]
            s['re_read'] = str(it2.get('ja') or '').strip()
    if suspicious:
        C.log('  read: suspicious re-read %d %s' % (len(suspicious), [s['id'] for s in suspicious]))
    n_ja = sum(1 for x in items if x['is_japanese'])
    C.write_json(out_f, items)
    C.write_json(C.META_D / (name + '_read.json'), {'suspicious': suspicious,
                                                    'boxes': len(boxes), 'ja_boxes': n_ja})
    C.log('  read: %d boxes, %d japanese' % (len(items), n_ja))
    return items


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--names', default=','.join(C.NAMES))
    ap.add_argument('--force', action='store_true')
    a = ap.parse_args()
    C.ensure_dirs()
    names = [n.strip() for n in a.names.split(',') if n.strip()]
    for name in names:
        C.log('==', name)
        read_page(name, a.force)


if __name__ == '__main__':
    main()
