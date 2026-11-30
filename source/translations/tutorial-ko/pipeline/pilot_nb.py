# -*- coding: utf-8 -*-
"""게임 안내 팝업 3장의 일본어 글자만 한국어로 바꾸는 파일럿.

  python -I translations/tutorial-ko/pipeline/pilot_nb.py

단계:
  1) 원문 읽기   overlay 그림 + 상자 → Gemini flash-lite → work/read/<name>.json
  2) 번역        일본어 상자만 LiteLLM ds-flash → work/trans/<name>.json
  3) 한글로 바꿔  Nano Banana 1회/장 → work/nb_raw/<name>.png (+ work/pilot_usage.json)
  4) 합성        마스크(상자+4px, 페더 2px) → popup_ko/<name>.png
  5) 비교 시트   sheets/pilot_nb21.png

popup_dec/ 원본은 읽기 전용. 출력은 work/·popup_ko/·sheets/ 안에만.
"""
import base64
import io
import json
import os
import re
import sys
import time
import urllib.error
import urllib.request
import winreg
from pathlib import Path

from PIL import Image, ImageFilter

HERE = Path(__file__).resolve().parent            # .../tutorial-ko/pipeline
ROOT = HERE.parent                               # .../tutorial-ko
POPUP = ROOT / 'popup_dec'
WORK = ROOT / 'work'
READ_D = WORK / 'read'
TRANS_D = WORK / 'trans'
NB_RAW_D = WORK / 'nb_raw'
BOXES_D = WORK / 'boxes'
OVERLAY_D = WORK / 'overlay'
KO_D = ROOT / 'popup_ko'
SHEETS_D = ROOT / 'sheets'
USAGE_F = WORK / 'pilot_usage.json'
DICT_F = HERE.parents[2] / 'translations/chapter1-ko/Dict/gpt_dict.txt'
GATEWAY_ENV = Path.home() / 'litellm-gateway' / '.env'

NAMES = ['tuto1000_1', 'tuto6100_1', 'tutoLB1']
READ_MODEL = 'gemini-3.1-flash-lite'
NB_MODEL = 'gemini-nano-banana-2.1'
GW_URL = 'http://127.0.0.1:4000/v1/chat/completions'
GW_MODEL = 'ds-flash'
GROW = 4          # 마스크 사방 확장 px
FEATHER = 2       # 경계 페더 px
SHEET_MAX_W = 2000

JA_RE = re.compile(r'[぀-ヿ㐀-䶿一-鿿豈-﫿]')


def log(*a):
    print(*a, flush=True)


# ---------------------------------------------------------------- keys / http
def gemini_key():
    k = os.environ.get('GEMINI_API_KEY', '').strip()
    if k:
        return k
    reg = winreg.OpenKey(winreg.HKEY_CURRENT_USER, 'Environment')
    try:
        v, _ = winreg.QueryValueEx(reg, 'GEMINI_API_KEY')
        k = (v or '').strip()
    except FileNotFoundError:
        k = ''
    finally:
        winreg.CloseKey(reg)
    if not k:
        raise SystemExit('GEMINI_API_KEY not found (env or HKCU\\Environment)')
    return k


def gateway_key():
    k = os.environ.get('LITELLM_MASTER_KEY', '').strip()
    if not k and GATEWAY_ENV.exists():
        for line in GATEWAY_ENV.read_text(encoding='utf-8-sig').splitlines():
            if line.strip().startswith('LITELLM_MASTER_KEY='):
                k = line.split('=', 1)[1].strip().strip('"\'')
    if not k:
        raise SystemExit('LITELLM_MASTER_KEY not found (env or ' + str(GATEWAY_ENV) + ')')
    return k


def http_json(url, body, headers, timeout=300, retries=1):
    """POST JSON. 재시도는 HTTP 5xx/429일 때만 `retries`회."""
    data = json.dumps(body, ensure_ascii=False).encode('utf-8')
    attempt = 0
    while True:
        req = urllib.request.Request(url, data, headers, method='POST')
        try:
            with urllib.request.urlopen(req, timeout=timeout) as r:
                return json.loads(r.read().decode('utf-8'))
        except urllib.error.HTTPError as e:
            if e.code in (429,) or 500 <= e.code < 600:
                if attempt < retries:
                    attempt += 1
                    time.sleep(2 * attempt)
                    continue
                txt = e.read().decode('utf-8', 'replace')[:400]
                raise SystemExit('HTTP %s: %s' % (e.code, txt)) from e
            txt = e.read().decode('utf-8', 'replace')[:400]
            raise SystemExit('HTTP %s: %s' % (e.code, txt)) from e
        except urllib.error.URLError as e:
            raise SystemExit('URLError: %s' % e.reason) from e


def usage_add(bucket, name, meta):
    if not meta:
        return
    bucket.setdefault(name, []).append(meta)
    USAGE_F.write_text(json.dumps(bucket, ensure_ascii=False, indent=1), encoding='utf-8')


def img_part(path_or_im, fmt='PNG'):
    if isinstance(path_or_im, (str, Path)):
        data = Path(path_or_im).read_bytes()
    else:
        buf = io.BytesIO()
        path_or_im.save(buf, format=fmt)
        data = buf.getvalue()
    return {'inlineData': {'mimeType': 'image/png', 'data': base64.b64encode(data).decode()}}


def gemini_generate(model, parts, usage, tag, timeout=300):
    body = {'contents': [{'role': 'user', 'parts': parts}]}
    hdr = {'Content-Type': 'application/json', 'x-goog-api-key': gemini_key()}
    url = 'https://generativelanguage.googleapis.com/v1beta/models/%s:generateContent' % model
    resp = http_json(url, body, hdr, timeout=timeout, retries=1)
    usage_add(usage, tag, resp.get('usageMetadata'))
    return resp


def gemini_text(resp):
    cand = (resp.get('candidates') or [{}])[0]
    parts = (cand.get('content') or {}).get('parts') or []
    txt = ''.join(p.get('text', '') for p in parts if 'text' in p)
    return txt


def gemini_image_bytes(resp):
    cand = (resp.get('candidates') or [{}])[0]
    parts = (cand.get('content') or {}).get('parts') or []
    for p in parts:
        inl = p.get('inlineData')
        if inl and inl.get('data'):
            return base64.b64decode(inl['data'])
    raise SystemExit('Nano Banana 응답에 이미지 없음')


def parse_json_array(text):
    text = text.strip()
    m = re.search(r'\[.*\]', text, re.S)
    if not m:
        m = re.search(r'\{.*\}', text, re.S)
        if not m:
            raise SystemExit('JSON 배열 파싱 실패: %s' % text[:200])
        return [json.loads(m.group(0))]
    return json.loads(m.group(0))


# ---------------------------------------------------------------- 1) read
READ_PROMPT = (
    'You are given a screenshot of a game tutorial popup with numbered red boxes. '
    'For each box id, transcribe the text inside the box. '
    'Set is_japanese to true only if the box contains Japanese text (kana or kanji). '
    'If a box contains only English letters, digits, symbols, or icons, set is_japanese to false and ja to the visible text '
    '(for pure icons use an empty string). '
    'Reply ONLY with a JSON array of objects: [{"id":1,"ja":"...","is_japanese":true}, ...] '
    'covering every box id exactly once, in ascending id order.'
)


def step_read(name, usage):
    out_f = READ_D / (name + '.json')
    if out_f.exists():
        log('  read exists, skip')
        return json.loads(out_f.read_text(encoding='utf-8'))
    boxes = json.loads((BOXES_D / (name + '.json')).read_text(encoding='utf-8'))
    ids = [b['id'] for b in boxes]
    parts = [
        img_part(OVERLAY_D / (name + '.png')),
        {'text': READ_PROMPT + '\nBox ids: ' + json.dumps(ids)},
    ]
    resp = gemini_generate(READ_MODEL, parts, usage, name + ':read', timeout=180)
    arr = parse_json_array(gemini_text(resp))
    got = {}
    for it in arr:
        try:
            i = int(it.get('id'))
        except (TypeError, ValueError):
            continue
        got[i] = {
            'id': i,
            'ja': str(it.get('ja') or ''),
            'is_japanese': bool(it.get('is_japanese')),
        }
    # 상자 순서·전체 보장
    out = []
    for i in ids:
        if i in got:
            out.append(got[i])
        else:
            out.append({'id': i, 'ja': '', 'is_japanese': False})
    out_f.write_text(json.dumps(out, ensure_ascii=False, indent=1), encoding='utf-8')
    n_ja = sum(1 for x in out if x['is_japanese'])
    log('  read: %d boxes, %d japanese' % (len(out), n_ja))
    return out


# ---------------------------------------------------------------- 2) trans
def load_glossary(ja_texts):
    rel = {}
    if not DICT_F.exists():
        return rel
    for line in DICT_F.read_text(encoding='utf-8').splitlines():
        if not line.strip():
            continue
        parts = line.split('\t')
        if len(parts) < 2:
            continue
        ja, ko = parts[0].strip(), parts[1].strip()
        note = parts[2].strip() if len(parts) > 2 else ''
        if ja and any(ja in t for t in ja_texts):
            rel[ja] = {'ko': ko, 'note': note[:120]}
    return rel


def translate_image(name, items, usage):
    """items: [{id, ja, is_japanese}] → [{id, ja, ko}] (일본어 상자만)."""
    out_f = TRANS_D / (name + '.json')
    ja_items = [x for x in items if x['is_japanese'] and x['ja'].strip()]
    if not ja_items:
        out_f.write_text('[]', encoding='utf-8')
        log('  trans: 일본어 상자 없음')
        return []
    if out_f.exists():
        log('  trans exists, skip')
        return json.loads(out_f.read_text(encoding='utf-8'))

    gloss = load_glossary([x['ja'] for x in ja_items])
    src = {str(x['id']): x['ja'] for x in ja_items}
    prompt = (
        'You translate short Japanese strings from the game FINAL FANTASY BRAVE EXVIUS tutorial popups into Korean. '
        'Style: polite game guidance (~합니다 / ~하세요). '
        'Keep each Korean string at most 1.3 times the Japanese character length (so it fits the box). '
        'Use the glossary for proper nouns. '
        'Reply ONLY with JSON: {"<id>": "<korean>", ...} covering every given id.'
    )
    msg = (
        prompt
        + '\nGlossary (ja -> ko): ' + json.dumps(gloss, ensure_ascii=False)
        + '\nInput: ' + json.dumps(src, ensure_ascii=False)
    )
    body = {'model': GW_MODEL, 'messages': [{'role': 'user', 'content': msg}]}
    hdr = {'Content-Type': 'application/json', 'Authorization': 'Bearer ' + gateway_key()}
    try:
        resp = http_json(GW_URL, body, hdr, timeout=300, retries=0)
    except SystemExit as e:
        raise SystemExit('게이트웨이 번역 실패 — 중단: %s' % e)
    usage_add(usage, name + ':trans', {
        'prompt_tokens': resp.get('usage', {}).get('prompt_tokens'),
        'completion_tokens': resp.get('usage', {}).get('completion_tokens'),
        'total_tokens': resp.get('usage', {}).get('total_tokens'),
        'model': GW_MODEL,
    })
    content = (resp.get('choices') or [{}])[0].get('message', {}).get('content') or ''
    m = re.search(r'\{.*\}', content, re.S)
    if not m:
        raise SystemExit('번역 응답 JSON 없음: %s' % content[:200])
    res = json.loads(m.group(0))
    out = []
    for x in ja_items:
        ko = str(res.get(str(x['id']), '')).strip()
        if not ko:
            raise SystemExit('번역 누락 id=%s (%s)' % (x['id'], x['ja'][:30]))
        out.append({'id': x['id'], 'ja': x['ja'], 'ko': ko})
    out_f.write_text(json.dumps(out, ensure_ascii=False, indent=1), encoding='utf-8')
    over = [t for t in out if len(t['ko']) > 1.3 * len(t['ja']) + 0.5]
    log('  trans: %d strings%s' % (len(out), (', length over: ' + str([t['id'] for t in over])) if over else ''))
    return out


# ---------------------------------------------------------------- 3) nano banana
NB_PROMPT_TMPL = """Edit this game tutorial popup image: replace the Japanese text in each box below with the given Korean text.
For each location (x, y, w, h): replace the Japanese with the specified Korean, keeping the original font feel, weight, color, outline, shadow, size and alignment. Change NOTHING else — not the artwork, captions, icons, English, or numbers.

Boxes (x, y, w, h) | original Japanese | Korean:
{rows}
"""


def step_nb(name, trans, orig_path, usage):
    out_f = NB_RAW_D / (name + '.png')
    if out_f.exists():
        log('  nb_raw exists, skip')
        return
    if not trans:
        # 일본어 없으면 원본 그대로 복사 (호출 0)
        Image.open(orig_path).save(out_f, format='PNG')
        log('  nb: 일본어 없음 — 원본 복사')
        return
    boxes = {b['id']: b for b in json.loads((BOXES_D / (name + '.json')).read_text(encoding='utf-8'))}
    rows = []
    for t in trans:
        b = boxes.get(t['id'])
        if not b:
            continue
        rows.append('%d, %d, %d, %d | %s | %s' % (b['x'], b['y'], b['w'], b['h'], t['ja'], t['ko']))
    prompt = NB_PROMPT_TMPL.format(rows='\n'.join(rows))
    parts = [img_part(orig_path), {'text': prompt}]
    resp = gemini_generate(
        NB_MODEL,
        parts,
        usage,
        name + ':nb',
        timeout=300,
    )
    data = gemini_image_bytes(resp)
    out_f.write_bytes(data)
    log('  nb: ok (%d bytes)' % len(data))


# ---------------------------------------------------------------- 4) composite
def merged_boxes(name, read_items):
    """boxes 좌표 + read의 is_japanese/ja → [{x,y,w,h,is_japanese}, ...]"""
    coords = {b['id']: b for b in json.loads((BOXES_D / (name + '.json')).read_text(encoding='utf-8'))}
    out = []
    for r in read_items:
        c = coords.get(r['id'])
        if not c:
            continue
        out.append({
            'x': c['x'], 'y': c['y'], 'w': c['w'], 'h': c['h'],
            'is_japanese': bool(r.get('is_japanese')),
            'ja': r.get('ja', ''),
        })
    return out


def build_mask(size, boxes_json):
    """is_japanese 상자 +GROW px → 0..255 마스크(L), 페더 FEATHER px."""
    from PIL import ImageDraw
    m = Image.new('L', size, 0)
    d = ImageDraw.Draw(m)
    for b in boxes_json:
        if not b.get('is_japanese'):
            continue
        x, y, w, h = b['x'], b['y'], b['w'], b['h']
        d.rectangle([x - GROW, y - GROW, x + w + GROW - 1, y + h + GROW - 1], fill=255)
    if FEATHER > 0:
        m = m.filter(ImageFilter.GaussianBlur(FEATHER))
    return m


def to_rgba(im):
    return im.convert('RGBA')


def rgba_to_mode(rgba, orig, solid_mask):
    """원본 모드로 되돌린다. 마스크 밖은 원본 픽셀을 그대로 유지."""
    if orig.mode == 'RGBA':
        return rgba
    if orig.mode == 'P':
        # 원본 P 복사 → 마스크 안만 새 색으로 교체(팔레트에 없으면 추가)
        out = orig.copy()
        pal = orig.getpalette() or []
        # 팔레트 색 목록
        colors = [tuple(pal[i:i + 3]) for i in range(0, len(pal), 3)] if pal else []
        rgba_px = rgba.load()
        out_px = out.load()
        sm = solid_mask.load()
        w, h = rgba.size
        # 마스크 안 픽셀만 처리
        add = {}
        for yy in range(h):
            for xx in range(w):
                if sm[xx, yy] < 128:
                    continue
                px = rgba_px[xx, yy]
                key = px[:3]
                if px[3] == 0:
                    # 투명: 원본 투명 인덱스 유지 or 0
                    continue
                if key in add:
                    out_px[xx, yy] = add[key]
                    continue
                if key in colors:
                    idx = colors.index(key)
                elif len(colors) < 256:
                    colors.append(key)
                    idx = len(colors) - 1
                    pal.extend(key)
                    add[key] = idx
                else:
                    # 팔레트 포화 → 가장 가까운 색
                    best, bd = 0, 1 << 30
                    for i, c in enumerate(colors):
                        d = sum((c[j] - key[j]) ** 2 for j in range(3))
                        if d < bd:
                            bd, best = d, i
                    idx = best
                out_px[xx, yy] = idx
                add.setdefault(key, idx)
        out.putpalette(pal + [0] * (768 - len(pal)) if len(pal) < 768 else pal[:768])
        # 투명 정보 유지
        if 'transparency' in orig.info:
            out.info['transparency'] = orig.info['transparency']
        return out
    # 그 외: RGBA로
    return rgba


def step_composite(name, read_items, usage=None):
    orig_p = POPUP / (name + '.png')
    nb_p = NB_RAW_D / (name + '.png')
    out_p = KO_D / (name + '.png')
    orig = Image.open(orig_p)
    orig.load()
    nb = Image.open(nb_p)
    nb_rgba = to_rgba(nb).resize(orig.size, Image.LANCZOS)
    boxes = merged_boxes(name, read_items)
    mask = build_mask(orig.size, boxes)
    orig_rgba = to_rgba(orig)
    out_rgba = orig_rgba.copy()
    out_rgba.paste(nb_rgba, (0, 0), mask)
    # 단단 마스크(페더 전) — P 모드 교체 영역용
    from PIL import ImageDraw
    solid = Image.new('L', orig.size, 0)
    d = ImageDraw.Draw(solid)
    for b in boxes:
        if not b.get('is_japanese'):
            continue
        d.rectangle([b['x'] - GROW, b['y'] - GROW,
                     b['x'] + b['w'] + GROW - 1, b['y'] + b['h'] + GROW - 1], fill=255)
    # 검증: feathered alpha==0인 픽셀이 원본과 동일해야 함
    mf = mask.load()
    oa = orig_rgba.load()
    na = out_rgba.load()
    w, h = orig.size
    checked = mismatch = 0
    for yy in range(h):
        for xx in range(w):
            if mf[xx, yy] == 0:
                checked += 1
                if oa[xx, yy] != na[xx, yy]:
                    mismatch += 1
    # 모드 맞춰 저장
    if orig.mode == 'RGBA':
        out_img = out_rgba
    elif orig.mode == 'P':
        # 마스크 밖은 원본 P 인덱스 그대로, 안만 교체
        out_img = rgba_to_mode(out_rgba, orig, solid)
    else:
        out_img = out_rgba.convert(orig.mode)
    KO_D.mkdir(parents=True, exist_ok=True)
    save_kw = {}
    if orig.mode == 'P' and 'transparency' in orig.info:
        save_kw['transparency'] = orig.info['transparency']
    out_img.save(out_p, format='PNG', **save_kw)
    # 저장 후 재검증 (모드 변환 포함)
    saved = Image.open(out_p)
    saved_rgba = to_rgba(saved)
    sa = saved_rgba.load()
    mismatch2 = 0
    checked2 = 0
    for yy in range(h):
        for xx in range(w):
            if mf[xx, yy] == 0:
                checked2 += 1
                if oa[xx, yy] != sa[xx, yy]:
                    mismatch2 += 1
    log('  composite: outside-mask checked=%d mismatch(pre)=%d mismatch(post)=%d mode=%s'
        % (checked, mismatch, mismatch2, orig.mode))
    return {'checked': checked2, 'mismatch': mismatch2, 'mode': orig.mode}


# ---------------------------------------------------------------- 5) sheet
def step_sheet(results):
    SHEETS_D.mkdir(parents=True, exist_ok=True)
    cols = []
    for name in NAMES:
        o = Image.open(POPUP / (name + '.png')).convert('RGB')
        n = Image.open(NB_RAW_D / (name + '.png')).convert('RGB')
        if n.size != o.size:
            n = n.resize(o.size, Image.LANCZOS)
        k = Image.open(KO_D / (name + '.png')).convert('RGB')
        if k.size != o.size:
            k = k.resize(o.size, Image.LANCZOS)
        gap = 8
        row = Image.new('RGB', (o.width * 3 + gap * 2, o.height), (32, 32, 32))
        row.paste(o, (0, 0))
        row.paste(n, (o.width + gap, 0))
        row.paste(k, (o.width * 2 + gap * 2, 0))
        cols.append(row)
    gapv = 8
    sheet = Image.new('RGB', (cols[0].width, sum(c.height for c in cols) + gapv * (len(cols) - 1)), (32, 32, 32))
    y = 0
    for c in cols:
        sheet.paste(c, (0, y))
        y += c.height + gapv
    if sheet.width > SHEET_MAX_W:
        r = SHEET_MAX_W / sheet.width
        sheet = sheet.resize((SHEET_MAX_W, max(1, int(sheet.height * r))), Image.LANCZOS)
    out = SHEETS_D / 'pilot_nb21.png'
    sheet.save(out, format='PNG')
    log('  sheet: %s %s' % (out, sheet.size))


# ---------------------------------------------------------------- main
def main():
    for d in (READ_D, TRANS_D, NB_RAW_D, KO_D, SHEETS_D):
        d.mkdir(parents=True, exist_ok=True)
    usage = {}
    if USAGE_F.exists():
        try:
            usage = json.loads(USAGE_F.read_text(encoding='utf-8'))
        except Exception:
            usage = {}
    USAGE_F.write_text(json.dumps(usage, ensure_ascii=False, indent=1), encoding='utf-8')

    report = []
    for name in NAMES:
        log('==', name)
        read_items = step_read(name, usage)
        n_ja = sum(1 for x in read_items if x['is_japanese'])
        trans = translate_image(name, read_items, usage)
        step_nb(name, trans, POPUP / (name + '.png'), usage)
        comp = step_composite(name, read_items, usage)
        report.append((name, len(read_items), n_ja, len(trans), comp))
    step_sheet(report)

    # usage 요약
    tok = {}
    for key, metas in usage.items():
        for m in metas:
            if not isinstance(m, dict):
                continue
            for f in ('promptTokenCount', 'candidatesTokenCount', 'totalTokenCount',
                      'prompt_tokens', 'completion_tokens', 'total_tokens'):
                if m.get(f) is not None:
                    tok[f] = tok.get(f, 0) + int(m[f])
    log('USAGE_SUM', json.dumps(tok, ensure_ascii=False))
    log('REPORT', json.dumps(report, ensure_ascii=False))


if __name__ == '__main__':
    main()
