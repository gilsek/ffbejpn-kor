from __future__ import annotations

import base64
from datetime import datetime, timezone
import gzip
import hashlib
import hmac
import io
import json
import os
from pathlib import Path
import secrets
import threading
import urllib.error
import urllib.parse
import urllib.request

DEFAULT_SERVER_URL = 'https://ffbekr.gilsek.me'
USER_AGENT = 'ExviusKR/0.2.0'
KEY_ALPHABET = 'ABCDEFGHJKLMNPQRSTUVWXYZ23456789'
ENC_MAGIC = b'EXV1'
MAX_SYNC_UNCOMPRESSED_BYTES = 64 * 1024 * 1024
_CFG_IO_LOCK = threading.RLock()
_CFG_CACHE_LOCK = threading.Lock()
_CFG_CACHE: dict[str, tuple[int, int, dict]] = {}


def _now_iso() -> str:
    return datetime.now(timezone.utc).strftime('%Y-%m-%dT%H:%M:%SZ')


def normalize_sync_key(raw: str) -> str:
    cleaned = ''.join(ch for ch in str(raw or '').upper() if ch.isalnum() or ch == '-')
    return cleaned.strip('-')


def generate_sync_key() -> str:
    groups = [
        ''.join(secrets.choice(KEY_ALPHABET) for _ in range(4))
        for _ in range(3)
    ]
    return 'EXV-' + '-'.join(groups)


def _auth_headers(sync_key: str, pin: str) -> dict[str, str]:
    norm = normalize_sync_key(sync_key)
    if len(norm) < 6:
        raise ValueError('동기화 키가 너무 짧습니다.')
    if not pin or len(str(pin)) < 4:
        raise ValueError('PIN은 4자 이상이어야 합니다.')
    key_hash = hashlib.sha256(norm.encode('utf-8')).hexdigest()
    pin_hash = hashlib.pbkdf2_hmac(
        'sha256',
        str(pin).encode('utf-8'),
        b'exvius-pin:' + key_hash.encode('ascii'),
        50000,
        dklen=32,
    ).hex()
    return {
        'X-Sync-Key': key_hash,
        'X-Pin-Hash': pin_hash,
        'User-Agent': USER_AGENT,
    }


def sync_key_hash(state_dir: Path) -> str:
    """설정된 동기화 키의 SHA-256 해시만 반환한다(raw 키는 절대 반환하지 않음)."""
    norm = normalize_sync_key(str(load_config(state_dir).get('sync_key') or ''))
    if not norm:
        return ''
    return hashlib.sha256(norm.encode('utf-8')).hexdigest()


def _keystream(enc_key: bytes, nonce: bytes, length: int) -> bytes:
    out = bytearray()
    counter = 0
    while len(out) < length:
        block = hashlib.sha256(enc_key + nonce + counter.to_bytes(4, 'big')).digest()
        out.extend(block)
        counter += 1
    return bytes(out[:length])


def encrypt_blob(plaintext: bytes, pin: str) -> bytes:
    if not pin or len(str(pin)) < 4:
        raise ValueError('PIN은 4자 이상이어야 합니다.')
    salt = secrets.token_bytes(16)
    nonce = secrets.token_bytes(16)
    master = hashlib.pbkdf2_hmac('sha256', str(pin).encode('utf-8'), salt, 100000, dklen=64)
    enc_key, mac_key = master[:32], master[32:]
    stream = _keystream(enc_key, nonce, len(plaintext))
    cipher = bytes(a ^ b for a, b in zip(plaintext, stream))
    header = ENC_MAGIC + salt + nonce
    tag = hmac.new(mac_key, header + cipher, 'sha256').digest()
    return header + cipher + tag


def decrypt_blob(blob: bytes, pin: str) -> bytes:
    if len(blob) < 4 + 16 + 16 + 32 or blob[:4] != ENC_MAGIC:
        raise ValueError('지원되지 않는 동기화 데이터 형식입니다.')
    salt = blob[4:20]
    nonce = blob[20:36]
    cipher = blob[36:-32]
    tag = blob[-32:]
    master = hashlib.pbkdf2_hmac('sha256', str(pin).encode('utf-8'), salt, 100000, dklen=64)
    enc_key, mac_key = master[:32], master[32:]
    expected = hmac.new(mac_key, blob[:-32], 'sha256').digest()
    if not hmac.compare_digest(tag, expected):
        raise ValueError('PIN이 일치하지 않거나 데이터가 손상되었습니다.')
    stream = _keystream(enc_key, nonce, len(cipher))
    return bytes(a ^ b for a, b in zip(cipher, stream))


def _config_path(state_dir: Path) -> Path:
    return state_dir / 'sync_config.json'


def load_config(state_dir: Path) -> dict:
    p = _config_path(state_dir)
    cache_key = str(p)
    if p.is_file():
        try:
            st = p.stat()
            sig = (st.st_mtime_ns, st.st_size)
            with _CFG_CACHE_LOCK:
                cached = _CFG_CACHE.get(cache_key)
                if cached and (cached[0], cached[1]) == sig:
                    return dict(cached[2])
        except OSError:
            pass
    cfg = {
        'server_url': DEFAULT_SERVER_URL,
        'sync_key': '',
        'pin': '',
        'device_name': '',
        'last_sync_at': '',
        'auto_sync': True,
        'crash_report': True,
        'last_pushed_sha256': '',
    }
    if p.is_file():
        try:
            st = p.stat()
            raw = json.loads(p.read_text(encoding='utf-8'))
            if isinstance(raw, dict):
                cfg.update(raw)
            if not cfg.get('server_url'):
                cfg['server_url'] = DEFAULT_SERVER_URL
            cfg['auto_sync'] = bool(cfg.get('auto_sync', True))
            cfg['crash_report'] = bool(cfg.get('crash_report', True))
            with _CFG_CACHE_LOCK:
                _CFG_CACHE[cache_key] = (st.st_mtime_ns, st.st_size, dict(cfg))
            return cfg
        except Exception:
            pass
    if not cfg.get('server_url'):
        cfg['server_url'] = DEFAULT_SERVER_URL
    cfg['auto_sync'] = bool(cfg.get('auto_sync', True))
    cfg['crash_report'] = bool(cfg.get('crash_report', True))
    return cfg


def save_config(state_dir: Path, cfg: dict) -> None:
    p = _config_path(state_dir)
    p.parent.mkdir(parents=True, exist_ok=True)
    with _CFG_IO_LOCK:
        tmp = p.with_name(f'.{p.name}.{os.getpid()}.{threading.get_ident()}.tmp')
        tmp.write_text(json.dumps(cfg, ensure_ascii=False, indent=2), encoding='utf-8')
        tmp.replace(p)
        with _CFG_CACHE_LOCK:
            _CFG_CACHE.pop(str(p), None)


def update_config(state_dir: Path, **fields) -> dict:
    with _CFG_IO_LOCK:
        cfg = load_config(state_dir)
        cfg.update(fields)
        save_config(state_dir, cfg)
        return cfg


def public_config(state_dir: Path) -> dict:
    cfg = load_config(state_dir)
    return {
        'configured': bool(cfg.get('sync_key') and cfg.get('pin')),
        'server_url': cfg.get('server_url') or DEFAULT_SERVER_URL,
        'sync_key': cfg.get('sync_key') or '',
        'device_name': cfg.get('device_name') or '',
        'last_sync_at': cfg.get('last_sync_at') or '',
        'auto_sync': bool(cfg.get('auto_sync', True)),
        'crash_report': bool(cfg.get('crash_report', True)),
    }


def set_auto_sync(state_dir: Path, enabled: bool) -> dict:
    cfg = load_config(state_dir)
    cfg['auto_sync'] = bool(enabled)
    save_config(state_dir, cfg)
    return {'ok': True, 'sync': public_config(state_dir)}


def set_crash_report(state_dir: Path, enabled: bool) -> dict:
    cfg = load_config(state_dir)
    cfg['crash_report'] = bool(enabled)
    save_config(state_dir, cfg)
    return {'ok': True, 'sync': public_config(state_dir)}


def _extract_server_error_message(raw: bytes, code: int) -> str:
    msg = f'HTTP {code}'
    try:
        err_json = json.loads(raw.decode('utf-8'))
        if isinstance(err_json, dict) and err_json.get('error'):
            msg = str(err_json['error'])
    except Exception:
        pass
    return msg


def _http_request(
    url: str,
    method: str = 'GET',
    headers: dict[str, str] | None = None,
    body: bytes | None = None,
    timeout: int = 20,
) -> tuple[int, dict[str, str], bytes]:
    req_headers = {'User-Agent': USER_AGENT}
    if headers:
        req_headers.update(headers)

    try:
        import _exv_cc
    except ImportError:
        _exv_cc = None

    if _exv_cc is not None and hasattr(_exv_cc, 'http_request'):
        try:
            status, resp_headers, raw = _exv_cc.http_request(
                url, method, req_headers, body, float(timeout),
            )
        except OSError as e:
            raise RuntimeError(f'네트워크 연결 실패: {e}') from e
        status_code = int(status)
        raw_bytes = bytes(raw or b'')
        if status_code >= 400:
            msg = _extract_server_error_message(raw_bytes, status_code)
            raise RuntimeError(f'서버 오류 ({status_code}): {msg}')
        norm_headers = {str(k).lower(): str(v) for k, v in (resp_headers or {}).items()}
        return status_code, norm_headers, raw_bytes

    req = urllib.request.Request(url, data=body, headers=req_headers, method=method)
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            resp_headers = {k.lower(): v for k, v in resp.headers.items()}
            return resp.status, resp_headers, resp.read()
    except urllib.error.HTTPError as e:
        raw = e.read()
        msg = _extract_server_error_message(raw, e.code)
        raise RuntimeError(f'서버 오류 ({e.code}): {msg}') from e
    except urllib.error.URLError as e:
        raise RuntimeError(f'네트워크 연결 실패: {e.reason}') from e


def _base_url(cfg: dict) -> str:
    url = str(cfg.get('server_url') or DEFAULT_SERVER_URL).strip().rstrip('/')
    parsed = urllib.parse.urlparse(url)
    if parsed.scheme == 'https' and parsed.netloc:
        return url
    if parsed.scheme == 'http' and parsed.hostname in ('127.0.0.1', 'localhost', '::1'):
        return url
    raise ValueError('외부 동기화 서버는 https:// 주소만 사용할 수 있습니다.')


def configure(state_dir: Path, payload: dict) -> dict:
    mode = str(payload.get('mode') or 'connect')
    server_url = str(payload.get('server_url') or DEFAULT_SERVER_URL).strip().rstrip('/')
    pin = str(payload.get('pin') or '').strip()
    device_name = str(payload.get('device_name') or '').strip()[:64]
    sync_key = normalize_sync_key(str(payload.get('sync_key') or ''))

    if mode == 'disconnect':
        cfg = load_config(state_dir)
        cfg['sync_key'] = ''
        cfg['pin'] = ''
        save_config(state_dir, cfg)
        return {'ok': True, 'sync': public_config(state_dir)}

    if mode == 'register':
        if not sync_key:
            sync_key = generate_sync_key()
        headers = _auth_headers(sync_key, pin)
        base = _base_url({'server_url': server_url})
        _http_request(f'{base}/v1/sync/register', method='POST', headers=headers, body=b'')
    elif mode == 'connect':
        headers = _auth_headers(sync_key, pin)
        base = _base_url({'server_url': server_url})
        _http_request(f'{base}/v1/sync/slots', method='GET', headers=headers)
    else:
        raise ValueError('알 수 없는 동기화 설정 모드입니다.')

    prev = load_config(state_dir)
    cfg = {
        'server_url': server_url,
        'sync_key': sync_key,
        'pin': pin,
        'device_name': device_name,
        'last_sync_at': _now_iso(),
        'auto_sync': bool(prev.get('auto_sync', True)),
        'last_pushed_sha256': '',
    }
    save_config(state_dir, cfg)
    return {'ok': True, 'sync': public_config(state_dir)}


def create_pair_code(state_dir: Path) -> dict:
    cfg = load_config(state_dir)
    if not cfg.get('sync_key') or not cfg.get('pin'):
        raise ValueError('먼저 동기화를 연결해 주세요.')
    headers = _auth_headers(cfg['sync_key'], cfg['pin'])
    headers['Content-Type'] = 'application/json'
    base = _base_url(cfg)
    encrypted = encrypt_blob(cfg['sync_key'].encode('utf-8'), cfg['pin'])
    enc_b64 = base64.b64encode(encrypted).decode('ascii')
    body = json.dumps({'encrypted_key': enc_b64}).encode('utf-8')
    _, _, raw = _http_request(f'{base}/v1/sync/pair', method='POST', headers=headers, body=body)
    data = json.loads(raw.decode('utf-8'))
    return {
        'ok': True,
        'code': str(data['code']),
        'expires_at': str(data['expires_at']),
        'ttl_seconds': int(data.get('ttl_seconds', 600)),
    }


def claim_pair_code(state_dir: Path, payload: dict) -> dict:
    server_url = str(payload.get('server_url') or DEFAULT_SERVER_URL).strip().rstrip('/')
    code = ''.join(ch for ch in str(payload.get('code') or '') if ch.isdigit())
    pin = str(payload.get('pin') or '').strip()
    device_name = str(payload.get('device_name') or '').strip()[:64]
    if len(code) != 6:
        raise ValueError('6자리 숫자 연결 코드를 입력해 주세요.')
    if len(pin) < 4:
        raise ValueError('PIN은 4자 이상이어야 합니다.')
    base = _base_url({'server_url': server_url})
    _, _, raw = _http_request(
        f'{base}/v1/sync/pair/claim',
        method='POST',
        headers={'Content-Type': 'application/json'},
        body=json.dumps({'code': code}).encode('utf-8'),
    )
    data = json.loads(raw.decode('utf-8'))
    enc_b64 = str(data.get('encrypted_key') or '')
    if not enc_b64:
        raise RuntimeError('서버에서 연결 데이터를 받지 못했습니다.')
    sync_key = normalize_sync_key(decrypt_blob(base64.b64decode(enc_b64), pin).decode('utf-8'))
    headers = _auth_headers(sync_key, pin)
    _http_request(f'{base}/v1/sync/slots', method='GET', headers=headers)
    prev = load_config(state_dir)
    cfg = {
        'server_url': server_url,
        'sync_key': sync_key,
        'pin': pin,
        'device_name': device_name,
        'last_sync_at': _now_iso(),
        'auto_sync': bool(prev.get('auto_sync', True)),
        'last_pushed_sha256': '',
    }
    save_config(state_dir, cfg)
    try:
        _http_request(f'{base}/v1/sync/pair/{code}', method='DELETE', headers=headers)
    except Exception:
        pass
    return {'ok': True, 'sync': public_config(state_dir)}


def list_remote(state_dir: Path, timeout: int = 20) -> dict:
    cfg = load_config(state_dir)
    if not cfg.get('sync_key') or not cfg.get('pin'):
        raise ValueError('먼저 동기화 키와 PIN을 설정해 주세요.')
    headers = _auth_headers(cfg['sync_key'], cfg['pin'])
    base = _base_url(cfg)
    _, _, raw = _http_request(f'{base}/v1/sync/slots', method='GET', headers=headers, timeout=timeout)
    data = json.loads(raw.decode('utf-8'))
    return {'ok': True, 'slots': data.get('slots', []), 'sync': public_config(state_dir)}


def push_slot(state_dir: Path, slot_id: str, meta: dict, bundle_bytes: bytes, timeout: int = 20) -> dict:
    cfg = load_config(state_dir)
    if not cfg.get('sync_key') or not cfg.get('pin'):
        raise ValueError('먼저 동기화 키와 PIN을 설정해 주세요.')
    bundle_sha = hashlib.sha256(bundle_bytes).hexdigest()
    headers = _auth_headers(cfg['sync_key'], cfg['pin'])
    base = _base_url(cfg)
    compressed = gzip.compress(bundle_bytes, compresslevel=6)
    meta_out = dict(meta)
    if cfg.get('device_name'):
        meta_out['device_name'] = cfg['device_name']
    meta_b64 = base64.b64encode(json.dumps(meta_out, ensure_ascii=False).encode('utf-8')).decode('ascii')
    headers['Content-Type'] = 'application/octet-stream'
    headers['X-Slot-Meta'] = meta_b64
    _, _, raw = _http_request(
        f'{base}/v1/sync/slots/{slot_id}',
        method='PUT',
        headers=headers,
        body=compressed,
        timeout=timeout,
    )
    update_config(state_dir, last_sync_at=_now_iso())
    res = json.loads(raw.decode('utf-8'))
    return {'ok': True, 'slot': res.get('slot'), 'bundle_sha256': bundle_sha, 'sync': public_config(state_dir)}


def _safe_gzip_decompress(compressed: bytes) -> bytes:
    with gzip.GzipFile(fileobj=io.BytesIO(compressed)) as gz:
        out = gz.read(MAX_SYNC_UNCOMPRESSED_BYTES + 1)
    if len(out) > MAX_SYNC_UNCOMPRESSED_BYTES:
        raise ValueError('동기화 데이터가 최대 허용 크기를 초과했습니다.')
    return out


def fetch_slot_raw(state_dir: Path, slot_id: str, timeout: int = 20) -> tuple[bytes, dict] | None:
    cfg = load_config(state_dir)
    if not cfg.get('sync_key') or not cfg.get('pin'):
        raise ValueError('먼저 동기화 키와 PIN을 설정해 주세요.')
    headers = _auth_headers(cfg['sync_key'], cfg['pin'])
    base = _base_url(cfg)
    try:
        _, resp_headers, raw = _http_request(
            f'{base}/v1/sync/slots/{slot_id}',
            method='GET',
            headers=headers,
            timeout=timeout,
        )
    except RuntimeError as exc:
        # _http_request는 HTTP 오류를 RuntimeError('서버 오류 (404): ...')로 변환한다.
        if '(404)' in str(exc):
            return None
        raise
    meta = {}
    meta_b64 = resp_headers.get('x-slot-meta')
    if meta_b64:
        try:
            meta = json.loads(base64.b64decode(meta_b64).decode('utf-8'))
        except Exception:
            pass
    return raw, meta if isinstance(meta, dict) else {}


def pull_slot(state_dir: Path, slot_id: str, timeout: int = 20) -> tuple[dict, bytes]:
    fetched = fetch_slot_raw(state_dir, slot_id, timeout=timeout)
    if fetched is None:
        raise RuntimeError(f'서버 오류 (404): 슬롯을 찾을 수 없습니다: {slot_id}')
    raw, meta = fetched
    cfg = load_config(state_dir)
    if raw.startswith(ENC_MAGIC):
        bundle_bytes = _safe_gzip_decompress(decrypt_blob(raw, cfg['pin']))
    elif raw.startswith(b'\x1f\x8b'):
        bundle_bytes = _safe_gzip_decompress(raw)
    else:
        if len(raw) > MAX_SYNC_UNCOMPRESSED_BYTES:
            raise ValueError('동기화 데이터가 최대 허용 크기를 초과했습니다.')
        bundle_bytes = raw
    update_config(state_dir, last_sync_at=_now_iso())
    return meta, bundle_bytes


def delete_remote(state_dir: Path, slot_id: str, timeout: int = 20) -> dict:
    cfg = load_config(state_dir)
    if not cfg.get('sync_key') or not cfg.get('pin'):
        raise ValueError('먼저 동기화 키와 PIN을 설정해 주세요.')
    headers = _auth_headers(cfg['sync_key'], cfg['pin'])
    base = _base_url(cfg)
    _http_request(f'{base}/v1/sync/slots/{slot_id}', method='DELETE', headers=headers, timeout=timeout)
    return {'ok': True, 'deleted': slot_id}
