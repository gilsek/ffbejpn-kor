# -*- coding: utf-8 -*-
"""v5 공용 도구 — v4_common 복사 + v5 경로.

  python -I -X utf8 pipeline/v5_common.py   # 자체 점검

v5의 핵심
  - 합성(마스크로 잘라 붙이기)을 하지 않는다. Nano Banana 생성본 전체를 원본 크기로
    줄여 최종본으로 쓴다.
  - 새 산출물은 work/v5, popup_ko_v5, sheets/pilot_v5*.png 에만 만든다.
  - 읽기 결과는 work/v4/read 를 복사해 쓴다(다시 읽지 않는다).
  - Nano Banana 상한은 24회(첫 생성 12 + 재생성 12).
"""
import base64
import io
import json
import os
import re
import shutil
import sys
import time
import urllib.error
import urllib.request
import winreg
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

HERE = Path(__file__).resolve().parent
if str(HERE) not in sys.path:
    sys.path.insert(0, str(HERE))
ROOT = HERE.parent
POPUP = ROOT / 'popup_dec'
WORK = ROOT / 'work'
BOXES_D = WORK / 'boxes'
V4 = WORK / 'v4'
SEED_READ_D = V4 / 'read'
SEED_TRANS_D = V4 / 'trans'
V5 = WORK / 'v5'
READ_D = V5 / 'read'
TRANS_D = V5 / 'trans'
NB_RAW_D = V5 / 'nb_raw'
CAND_D = V5 / 'cand'
CHECK_D = V5 / 'check'
OVKEY_D = V5 / 'overlay_ko'
META_D = V5 / 'meta'
CONFIRM_D = V5 / 'confirm'
KO_V5 = ROOT / 'popup_ko_v5'
SHEETS_D = ROOT / 'sheets'
USAGE_F = V5 / 'usage.json'
NB_COUNTER_F = V5 / 'nb_counter.json'
COST_F = V5 / 'cost.json'
NOTES_F = V5 / 'notes.md'
DICT_F = HERE.parents[2] / 'translations/chapter1-ko/Dict/gpt_dict.txt'
GATEWAY_ENV = Path.home() / 'litellm-gateway' / '.env'
FONT_F = Path('C:/Windows/Fonts/malgun.ttf')

NAMES = ['tuto1000_1', 'tuto6100_1', 'tutoLB1', 'tuto2100_1', 'tuto20000_1', 'tuto_clear_1st',
         'tuto10000_1', 'tuto38000_1', 'tuto5000_1', 'store_conducting', 'tutoCHAIN1',
         'tutorial_vwFFXV']
READ_MODEL = 'gemini-3.5-flash-lite'
NB_MODEL = 'gemini-nano-banana-2.1'
GW_URL = 'http://127.0.0.1:4000/v1/chat/completions'
GW_MODEL = 'ds-flash'
MAX_NB_CALLS = 24
BG = (58, 58, 64)
# 가나·한자만 잡는다. v4의 '豈-﫿' 범위는 한글 음절(AC00-D7AF)까지 포함하므로 쓰지 않는다.
JA_RE = re.compile('[ぁ-ゖァ-ヺー-ヾ㐀-䶿一-鿿'
                   '豈-﫿ｦ-ﾝ々-〇]')
GENAI = 'https://generativelanguage.googleapis.com/v1beta'


def log(*a):
    print(*a, flush=True)


def note(text):
    ensure_dirs()
    ts = time.strftime('%Y-%m-%d %H:%M:%S')
    with NOTES_F.open('a', encoding='utf-8') as f:
        f.write('- %s %s\n' % (ts, text))
    log('  [note] ' + text)


def ensure_dirs():
    for d in (V5, READ_D, TRANS_D, NB_RAW_D, CAND_D, CHECK_D, OVKEY_D, META_D, CONFIRM_D,
              KO_V5, SHEETS_D):
        d.mkdir(parents=True, exist_ok=True)


def copy_seed():
    """work/v4/read, work/v4/trans 를 work/v5 로 복사(없는 파일만)."""
    for src_d, dst_d in ((SEED_READ_D, READ_D), (SEED_TRANS_D, TRANS_D)):
        for p in sorted(src_d.glob('*.json')):
            dst = dst_d / p.name
            if not dst.exists():
                shutil.copy2(p, dst)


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


def merged_boxes(name):
    """boxes 좌표 + read 의 is_japanese/ja 를 합친 상자 목록(읽기 순서)."""
    coords = {b['id']: b for b in load_boxes(name)}
    reads = read_json(READ_D / (name + '.json'), []) or []
    out = []
    for r in reads:
        c = coords.get(r['id'])
        if not c:
            continue
        out.append({'id': c['id'], 'x': c['x'], 'y': c['y'], 'w': c['w'], 'h': c['h'],
                    'is_japanese': bool(r.get('is_japanese')), 'ja': r.get('ja', '')})
    return out


# ---------------------------------------------------------------- http
class HttpError(Exception):
    def __init__(self, code, body=''):
        super().__init__('HTTP %s: %s' % (code, body[:300]))
        self.code = code
        self.body = body


def _hdr():
    return {'Content-Type': 'application/json', 'x-goog-api-key': gemini_key()}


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


def http_get(url, headers, timeout=120):
    req = urllib.request.Request(url, headers=headers, method='GET')
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:
            return json.loads(r.read().decode('utf-8'))
    except urllib.error.HTTPError as e:
        raise HttpError(e.code, e.read().decode('utf-8', 'replace'))
    except urllib.error.URLError as e:
        raise HttpError(0, 'URLError: %s' % (e.reason,))


# ---------------------------------------------------------------- usage / cost
def usage_add(tag, meta, model='', stage='', batch=False, images=0):
    if not meta and not images:
        return
    bucket = read_json(USAGE_F, {}) or {}
    rec = {}
    if meta:
        rec = dict(meta)
    rec['_model'] = model
    rec['stage'] = stage or (tag.split(':')[-1] if ':' in tag else tag)
    rec['batch'] = bool(batch)
    if images:
        rec['images'] = images
    bucket.setdefault(tag, []).append(rec)
    write_json(USAGE_F, bucket)


RATES = {
    'gemini-3.5-flash-lite': {'in': 0.30, 'out': 2.50, 'in_b': 0.15, 'out_b': 1.25},
    'gemini-nano-banana-2.1': {'in': 1.50, 'out': 7.50, 'img': 0.0336,
                               'in_b': 0.75, 'out_b': 3.75, 'img_b': 0.0168},
}


def build_cost(pages=12):
    bucket = read_json(USAGE_F, {}) or {}
    stages, models = {}, {}
    total = 0.0
    other = {}
    for recs in bucket.values():
        for r in recs:
            m = r.get('_model') or r.get('model') or ''
            st = r.get('stage') or 'unknown'
            batch = bool(r.get('batch'))
            pt = int(r.get('promptTokenCount') or r.get('prompt_tokens') or 0)
            ot = int(r.get('candidatesTokenCount') or r.get('completion_tokens') or 0)
            im = int(r.get('images') or 0)
            if m in RATES:
                rate = RATES[m]
                usd = 0.0
                if pt:
                    usd += pt * (rate['in_b'] if batch else rate['in']) / 1e6
                if ot:
                    usd += ot * (rate['out_b'] if batch else rate['out']) / 1e6
                if im:
                    usd += im * (rate['img_b'] if batch else rate['img'])
            else:
                usd = 0.0
                other.setdefault(st, {'prompt_tokens': 0, 'output_tokens': 0})
                other[st]['prompt_tokens'] += pt
                other[st]['output_tokens'] += ot
            total += usd
            init = {'calls': 0, 'prompt_tokens': 0, 'output_tokens': 0,
                    'images': 0, 'usd': 0.0}

            def _bump(e):
                e['calls'] += 1
                e['prompt_tokens'] += pt
                e['output_tokens'] += ot
                e['images'] += im
                e['usd'] = round(e['usd'] + usd, 6)

            _bump(stages.setdefault(st, {}).setdefault(m or 'unknown', dict(init)))
            _bump(models.setdefault(m or 'unknown', dict(init)))
    per = round(total / pages, 6) if pages else 0
    out = {
        'rates_per_1m_tokens_usd': RATES,
        'stages': stages,
        'models': models,
        'total_usd': round(total, 6),
        'pages': pages,
        'per_page_usd': per,
        'estimate_264_usd': round(per * 264, 4),
        'other_models_tokens_excluded': other,
        'note': 'ds-flash 게이트웨이 번역은 단가 미제공이라 토큰만 기록하고 금액에서 제외',
    }
    write_json(COST_F, out)
    return out


# ---------------------------------------------------------------- gemini single
def img_part(im_or_path, mime='image/png'):
    if isinstance(im_or_path, (str, Path)):
        data = Path(im_or_path).read_bytes()
    else:
        buf = io.BytesIO()
        im_or_path.save(buf, format='PNG')
        data = buf.getvalue()
    return {'inlineData': {'mimeType': mime, 'data': base64.b64encode(data).decode()}}


def gemini_call(model, parts, tag, thinking=False, timeout=300, retries=1,
                stage='', extra_config=None):
    body = {'contents': [{'role': 'user', 'parts': parts}]}
    cfg = dict(extra_config or {})
    if thinking:
        cfg['thinkingConfig'] = {'thinkingLevel': 'low'}
    if cfg:
        body['generationConfig'] = cfg
    url = '%s/models/%s:generateContent' % (GENAI, model)
    attempt = 0
    while True:
        try:
            resp = http_post(url, body, _hdr(), timeout=timeout)
            break
        except HttpError as e:
            if e.code == 400 and 'generationConfig' in body:
                log('  ! generationConfig 400 — 빼고 재호출')
                body.pop('generationConfig', None)
                continue
            if e.code == 429 or (500 <= e.code < 600) or e.code == 0:
                if attempt < retries:
                    attempt += 1
                    time.sleep(2 * attempt)
                    continue
            raise
    usage_add(tag, resp.get('usageMetadata'), model=model, stage=stage)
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
    raise SystemExit('응답에 이미지 없음')


# ---------------------------------------------------------------- batch
class BatchTimeout(Exception):
    pass


class BatchFailed(Exception):
    pass


def batch_submit(model, reqs, display):
    body = {'batch': {'display_name': display,
                      'input_config': {'requests': {'requests': [
                          {'request': r, 'metadata': {'key': k}} for k, r in reqs]}}}}
    url = '%s/models/%s:batchGenerateContent' % (GENAI, model)
    return http_post(url, body, _hdr(), timeout=300)


def batch_status(name):
    return http_get('%s/%s' % (GENAI, name), _hdr())


def batch_state(st):
    return st.get('state') or (st.get('metadata') or {}).get('state') or ''


def batch_cancel(name):
    try:
        http_post('%s/%s:cancel' % (GENAI, name), {}, _hdr(), timeout=60)
        return True
    except Exception as e:
        log('  ! batch cancel 실패: %r' % (e,))
        return False


def batch_inline(st):
    r = st.get('response') or {}
    inl = r.get('inlinedResponses') if isinstance(r, dict) else None
    if isinstance(inl, dict):
        return inl.get('inlinedResponses') or []
    if isinstance(inl, list):
        return inl
    d = st.get('dest') or {}
    inl = d.get('inlinedResponses') if isinstance(d, dict) else None
    if isinstance(inl, dict):
        return inl.get('inlinedResponses') or []
    if isinstance(inl, list):
        return inl
    return []


def batch_run(model, reqs, display, interval=90, max_wait=1800, poll_log=None):
    t0 = time.time()
    cr = batch_submit(model, reqs, display)
    name = cr.get('name')
    log('  batch %s 제출: %s (%d건)' % (display, name, len(reqs)))
    note('batch 제출 %s %s %d건' % (display, name, len(reqs)))
    st = cr
    while True:
        time.sleep(interval)
        el = time.time() - t0
        st = batch_status(name)
        state = batch_state(st)
        done = st.get('done')
        log('  batch %s %.0fs state=%s' % (display, el, state))
        if poll_log is not None:
            poll_log.append({'elapsed': round(el, 1), 'state': state})
        if done or state in ('BATCH_STATE_SUCCEEDED', 'JOB_STATE_SUCCEEDED',
                             'BATCH_STATE_FAILED', 'JOB_STATE_FAILED',
                             'BATCH_STATE_CANCELLED', 'JOB_STATE_CANCELLED',
                             'BATCH_STATE_EXPIRED', 'JOB_STATE_EXPIRED'):
            break
        if el > max_wait:
            log('  ! batch %s %.0fs 초과 — 취소하고 일반 호출로 전환' % (display, el))
            note('batch %s %.0fs 초과 → 취소, 일반 호출 전환' % (display, el))
            batch_cancel(name)
            raise BatchTimeout('%s %.0fs' % (display, el))
    waited = round(time.time() - t0, 1)
    if state not in ('BATCH_STATE_SUCCEEDED', 'JOB_STATE_SUCCEEDED'):
        raise BatchFailed('%s state=%s' % (display, state))
    out = {}
    for i, item in enumerate(batch_inline(st)):
        key = (item.get('metadata') or {}).get('key') or reqs[i][0]
        if item.get('error'):
            out[key] = {'error': item['error']}
        else:
            out[key] = {'response': item.get('response') or {}}
    note('batch %s 완료 %.1f초 %d/%d' % (display, waited, len(out), len(reqs)))
    return out, {'batch': True, 'name': name, 'waited': waited, 'state': state}


# ---------------------------------------------------------------- NB budget
def nb_state():
    return read_json(NB_COUNTER_F, {'count': 0, 'calls': []}) or {'count': 0, 'calls': []}


class BudgetExhausted(Exception):
    pass


def nb_reserve(n, name, purpose):
    st = nb_state()
    if n <= 0:
        return 0
    if st.get('count', 0) + n > MAX_NB_CALLS:
        raise BudgetExhausted('Nano Banana 상한 %d회 초과 요청(%d+%d)'
                              % (MAX_NB_CALLS, st.get('count', 0), n))
    for _ in range(n):
        st['count'] = st.get('count', 0) + 1
        st.setdefault('calls', []).append({
            'n': st['count'], 'name': name, 'purpose': purpose,
            'ts': time.strftime('%Y-%m-%d %H:%M:%S')})
    write_json(NB_COUNTER_F, st)
    log('  NB 예약 %d회 → 합계 %d/%d (%s %s)'
        % (n, st['count'], MAX_NB_CALLS, name, purpose))
    return st['count']


def nb_remaining():
    return MAX_NB_CALLS - nb_state().get('count', 0)


def nb_single(name, parts, tag, purpose='gen', timeout=300):
    return gemini_call(NB_MODEL, parts, tag, thinking=False, timeout=timeout, retries=0,
                       stage='nb_' + purpose,
                       extra_config={'responseModalities': ['TEXT', 'IMAGE']})


# ---------------------------------------------------------------- image helpers
def over_bg(im):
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
    x0 = max(0, int(box['x']) - pad_x)
    y0 = max(0, int(box['y']) - pad_y)
    x1 = min(im.width, int(box['x']) + int(box['w']) + pad_x)
    y1 = min(im.height, int(box['y']) + int(box['h']) + pad_y)
    return im.crop((x0, y0, x1, y1))


def draw_boxes(im, boxes):
    ov = im.copy()
    d = ImageDraw.Draw(ov)
    for b in boxes:
        x, y, w, h = int(b['x']), int(b['y']), int(b['w']), int(b['h'])
        d.rectangle([x, y, x + w - 1, y + h - 1], outline=(255, 0, 0), width=2)
        ty = y + 2 if h >= 16 and y + 14 <= im.height else max(0, y - 13)
        d.text((x + 2, ty), str(b['id']), fill=(255, 0, 0))
    return ov


def build_montage(crops, ids, max_w=1000):
    assert len(crops) == len(ids)
    items = []
    label_w = max(64, min(120, int(max(c.width for c in crops) * 0.12)))
    for c, i in zip(crops, ids):
        items.append((c, i))
    total_w = max(label_w + c.width for c, _ in items) + 8
    scale = 1.0
    if total_w > max_w:
        scale = (max_w - 8) / float(total_w - 8)

    def scaled(im):
        if scale >= 0.999:
            return im
        return im.resize((max(1, int(round(im.width * scale))),
                          max(1, int(round(im.height * scale)))), Image.LANCZOS)

    tiles = []
    for c, i in items:
        cc = scaled(c)
        lw = max(28, int(round(label_w * (scale if scale < 1 else 1)))) if scale < 1 else label_w
        h = max(cc.height, 28) + 6
        tile = Image.new('RGB', (lw + cc.width + 4, h), (16, 16, 20))
        d = ImageDraw.Draw(tile)
        d.rectangle([0, 0, lw - 1, h - 1], fill=(0, 0, 0))
        fs = max(14, min(56, int(h * 0.8)))
        try:
            font = ImageFont.truetype(str(FONT_F), fs)
        except Exception:
            font = ImageFont.load_default()
        txt = str(i)
        tw = d.textlength(txt, font=font)
        th = fs
        d.text((max(0, (lw - tw) / 2), max(0, (h - th) / 2 - 2)), txt, fill=(255, 255, 0), font=font)
        tile.paste(cc, (lw + 2, 2))
        tiles.append(tile)

    col_w = max(t.width for t in tiles) + 8
    total_h = sum(t.height for t in tiles) + 6 * len(tiles)
    cols = 1
    if total_h > 1400 and len(tiles) > 1:
        cols = 2
    if cols == 1:
        groups = [tiles]
    else:
        half = (len(tiles) + 1) // 2
        groups = [tiles[:half], tiles[half:]]
    heights = [sum(t.height + 6 for t in g) for g in groups]
    canvas = Image.new('RGB', (col_w * len(groups) + 8, max(heights) + 8), (30, 30, 34))
    for gi, g in enumerate(groups):
        y = 4
        for t in g:
            canvas.paste(t, (4 + gi * col_w, y))
            y += t.height + 6
    if canvas.width > max_w:
        s = max_w / float(canvas.width)
        canvas = canvas.resize((max_w, max(1, int(round(canvas.height * s)))), Image.LANCZOS)
    return canvas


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
        note_ = parts[2].strip() if len(parts) > 2 else ''
        if ja and any(ja in t for t in ja_texts):
            rel[ja] = {'ko': ko, 'note': note_[:120]}
    return rel


if __name__ == '__main__':
    ensure_dirs()
    copy_seed()
    log('dirs ok')
    log('read model', READ_MODEL, 'nb model', NB_MODEL)
    log('nb count', nb_state().get('count'), '/', MAX_NB_CALLS)
    log('usage tags', len(read_json(USAGE_F, {}) or {}))
    log('seed read/trans', len(list(READ_D.glob('*.json'))), len(list(TRANS_D.glob('*.json'))))
