# -*- coding: utf-8 -*-
"""v3 파이프라인 공용 도구 — Gemini 호출·키·사용량·Nano Banana 카운터·그림 도우미.

  python -I -X utf8 translations/tutorial-ko/pipeline/v3_common.py   # 자체 점검

- GEMINI_API_KEY: 환경 변수 → winreg HKCU\\Environment. 키는 어디에도 출력하지 않는다.
- usage: work/v3/usage.json (tag → [usageMetadata, ...])
- Nano Banana 호출 상한 12회: work/v3/nb_counter.json (시도 1회마다 +1, 재시도 포함)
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

from PIL import Image, ImageDraw

HERE = Path(__file__).resolve().parent
if str(HERE) not in sys.path:
    sys.path.insert(0, str(HERE))
ROOT = HERE.parent
POPUP = ROOT / 'popup_dec'
WORK = ROOT / 'work'
BOXES_D = WORK / 'boxes'
OVERLAY_D = WORK / 'overlay'
V3 = WORK / 'v3'
READ_D = V3 / 'read'
TRANS_D = V3 / 'trans'
NB_RAW_D = V3 / 'nb_raw'
MASK_D = V3 / 'mask'
CHECK_D = V3 / 'check'
OVKO_D = V3 / 'overlay_ko'
META_D = V3 / 'meta'
KO_V3 = ROOT / 'popup_ko_v3'
SHEETS_D = ROOT / 'sheets'
USAGE_F = V3 / 'usage.json'
NB_COUNTER_F = V3 / 'nb_counter.json'
DICT_F = HERE.parents[2] / 'translations/chapter1-ko/Dict/gpt_dict.txt'
GATEWAY_ENV = Path.home() / 'litellm-gateway' / '.env'

NAMES = ['tuto1000_1', 'tuto6100_1', 'tutoLB1', 'tuto2100_1', 'tuto20000_1', 'tuto_clear_1st']
READ_MODEL = 'gemini-3.5-flash-lite'
NB_MODEL = 'gemini-nano-banana-2.1'
GW_URL = 'http://127.0.0.1:4000/v1/chat/completions'
GW_MODEL = 'ds-flash'
MAX_NB_CALLS = 12
BG = (58, 58, 64)
JA_RE = re.compile(r'[぀-ヿ㐀-䶿一-鿿豈-﫿]')


def log(*a):
    print(*a, flush=True)


def ensure_dirs():
    for d in (V3, READ_D, TRANS_D, NB_RAW_D, MASK_D, CHECK_D, OVKO_D, META_D, KO_V3, SHEETS_D):
        d.mkdir(parents=True, exist_ok=True)


# ---------------------------------------------------------------- keys
def gemini_key():
    k = os.environ.get('GEMINI_API_KEY', '').strip()
    if k:
        return k
    try:
        reg = winreg.OpenKey(winreg.HKEY_CURRENT_USER, 'Environment')
        try:
            v, _ = winreg.QueryValueEx(reg, 'GEMINI_API_KEY')
            k = (v or '').strip()
        finally:
            winreg.CloseKey(reg)
    except FileNotFoundError:
        k = ''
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
        raise SystemExit('LITELLM_MASTER_KEY not found (env or %s)' % GATEWAY_ENV)
    return k


# ---------------------------------------------------------------- json files
def read_json(path, default=None):
    p = Path(path)
    if not p.exists():
        return default
    try:
        return json.loads(p.read_text(encoding='utf-8'))
    except Exception as e:
        log('  ! json 읽기 실패 %s: %s' % (p, e))
        return default


def write_json(path, obj):
    p = Path(path)
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(json.dumps(obj, ensure_ascii=False, indent=1), encoding='utf-8')


def load_boxes(name):
    return read_json(BOXES_D / (name + '.json'), [])


# ---------------------------------------------------------------- http
class HttpError(Exception):
    def __init__(self, code, body=''):
        super().__init__('HTTP %s: %s' % (code, body[:300]))
        self.code = code
        self.body = body


def http_post(url, body, headers, timeout=300):
    data = json.dumps(body, ensure_ascii=False).encode('utf-8')
    req = urllib.request.Request(url, data, headers, method='POST')
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:
            return json.loads(r.read().decode('utf-8'))
    except urllib.error.HTTPError as e:
        raise HttpError(e.code, e.read().decode('utf-8', 'replace'))
    except urllib.error.URLError as e:
        raise HttpError(0, 'URLError: %s' % (e.reason,))


# ---------------------------------------------------------------- usage
def usage_add(tag, meta, model=''):
    if not meta:
        return
    bucket = read_json(USAGE_F, {}) or {}
    if model:
        meta = dict(meta)
        meta['_model'] = model
    bucket.setdefault(tag, []).append(meta)
    write_json(USAGE_F, bucket)


# ---------------------------------------------------------------- gemini
def img_part(im_or_path):
    if isinstance(im_or_path, (str, Path)):
        data = Path(im_or_path).read_bytes()
    else:
        buf = io.BytesIO()
        im_or_path.save(buf, format='PNG')
        data = buf.getvalue()
    return {'inlineData': {'mimeType': 'image/png', 'data': base64.b64encode(data).decode()}}


def gemini_call(model, parts, tag, thinking=False, timeout=300, retries=1):
    """Gemini generateContent. thinking=True면 thinkingLevel low, 400이면 빼고 1회 재시도."""
    body = {'contents': [{'role': 'user', 'parts': parts}]}
    if thinking:
        body['generationConfig'] = {'thinkingConfig': {'thinkingLevel': 'low'}}
    hdr = {'Content-Type': 'application/json', 'x-goog-api-key': gemini_key()}
    url = 'https://generativelanguage.googleapis.com/v1beta/models/%s:generateContent' % model
    attempt = 0
    while True:
        try:
            resp = http_post(url, body, hdr, timeout=timeout)
            break
        except HttpError as e:
            if e.code == 400 and 'generationConfig' in body:
                log('  ! thinkingConfig 400 — 빼고 재호출')
                body.pop('generationConfig', None)
                continue
            if e.code == 429 or (500 <= e.code < 600) or e.code == 0:
                if attempt < retries:
                    attempt += 1
                    time.sleep(2 * attempt)
                    continue
            raise
    usage_add(tag, resp.get('usageMetadata'), model=model)
    return resp


def gemini_text(resp):
    cand = (resp.get('candidates') or [{}])[0]
    parts = (cand.get('content') or {}).get('parts') or []
    return ''.join(p.get('text', '') for p in parts if 'text' in p)


def gemini_image_bytes(resp):
    cand = (resp.get('candidates') or [{}])[0]
    parts = (cand.get('content') or {}).get('parts') or []
    for p in parts:
        inl = p.get('inlineData')
        if inl and inl.get('data'):
            return base64.b64decode(inl['data'])
    raise SystemExit('Nano Banana 응답에 이미지 없음')


# ---------------------------------------------------------------- NB budget
def nb_state():
    return read_json(NB_COUNTER_F, {'count': 0, 'calls': []}) or {'count': 0, 'calls': []}


class BudgetExhausted(Exception):
    pass


def nb_call(name, parts, tag, purpose='gen', timeout=300):
    """Nano Banana 1회. 모든 시도(재시도 포함)가 상한에 포함된다."""
    st = nb_state()
    if st.get('count', 0) >= MAX_NB_CALLS:
        raise BudgetExhausted('Nano Banana 상한 %d회 소진' % MAX_NB_CALLS)
    last = None
    for attempt in (0, 1):
        st = nb_state()
        if st.get('count', 0) >= MAX_NB_CALLS:
            raise BudgetExhausted('Nano Banana 상한 %d회 소진' % MAX_NB_CALLS)
        st['count'] = st.get('count', 0) + 1
        st.setdefault('calls', []).append({
            'n': st['count'], 'name': name, 'purpose': purpose,
            'ts': time.strftime('%Y-%m-%d %H:%M:%S'),
        })
        write_json(NB_COUNTER_F, st)
        log('  NB call %d/%d (%s %s)' % (st['count'], MAX_NB_CALLS, name, purpose))
        try:
            return gemini_call(NB_MODEL, parts, tag, thinking=False, timeout=timeout, retries=0)
        except HttpError as e:
            last = e
            if (e.code == 429 or 500 <= e.code < 600 or e.code == 0) and attempt == 0:
                time.sleep(3)
                continue
            raise
    raise last


# ---------------------------------------------------------------- image helpers
def over_bg(im):
    """RGBA/P 투명부를 BG로 깔아 RGB로 만든다."""
    rgba = im.convert('RGBA')
    bg = Image.new('RGBA', rgba.size, BG + (255,))
    return Image.alpha_composite(bg, rgba).convert('RGB')


def crop_pad(im, box, pad=4):
    x0 = max(0, int(box['x']) - pad)
    y0 = max(0, int(box['y']) - pad)
    x1 = min(im.width, int(box['x']) + int(box['w']) + pad)
    y1 = min(im.height, int(box['y']) + int(box['h']) + pad)
    return im.crop((x0, y0, x1, y1))


def crop_pad_xy(im, box, pad_x, pad_y):
    """가로로 넓게 — 번역문이 상자 폭을 넘는 경우까지 담는다."""
    x0 = max(0, int(box['x']) - pad_x)
    y0 = max(0, int(box['y']) - pad_y)
    x1 = min(im.width, int(box['x']) + int(box['w']) + pad_x)
    y1 = min(im.height, int(box['y']) + int(box['h']) + pad_y)
    return im.crop((x0, y0, x1, y1))


def draw_boxes(im, boxes):
    """RGB 이미지에 빨간 상자+번호를 덧그린다."""
    ov = im.copy()
    d = ImageDraw.Draw(ov)
    for b in boxes:
        x, y, w, h = int(b['x']), int(b['y']), int(b['w']), int(b['h'])
        d.rectangle([x, y, x + w - 1, y + h - 1], outline=(255, 0, 0), width=2)
        ty = y + 2 if h >= 16 and y + 14 <= im.height else max(0, y - 13)
        d.text((x + 2, ty), str(b['id']), fill=(255, 0, 0))
    return ov


def parse_json_array(text):
    text = (text or '').strip()
    m = re.search(r'\[.*\]', text, re.S)
    if not m:
        m = re.search(r'\{.*\}', text, re.S)
        if not m:
            raise SystemExit('JSON 파싱 실패: %s' % text[:200])
        try:
            obj = json.loads(m.group(0))
        except Exception:
            raise SystemExit('JSON 파싱 실패: %s' % text[:200])
        return obj if isinstance(obj, list) else [obj]
    try:
        return json.loads(m.group(0))
    except Exception:
        raise SystemExit('JSON 파싱 실패: %s' % text[:200])


def levenshtein(a, b):
    if a == b:
        return 0
    la, lb = len(a), len(b)
    if la == 0:
        return lb
    if lb == 0:
        return la
    prev = list(range(lb + 1))
    for i, ca in enumerate(a, 1):
        cur = [i]
        for j, cb in enumerate(b, 1):
            cur.append(min(prev[j] + 1, cur[j - 1] + 1, prev[j - 1] + (ca != cb)))
        prev = cur
    return prev[-1]


# ---------------------------------------------------------------- glossary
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


if __name__ == '__main__':
    ensure_dirs()
    log('dirs ok')
    log('read model', READ_MODEL, 'nb model', NB_MODEL)
    log('nb count', nb_state().get('count'))
    log('usage tags', len(read_json(USAGE_F, {}) or {}))
