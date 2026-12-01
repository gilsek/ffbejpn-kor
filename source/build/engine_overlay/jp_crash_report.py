"""Privacy-safe native + Python crash reporter for Exvius KR (opt-out, default ON).

Strict whitelist only: never reads or transmits campaign.json, exvkr.log, user_id,
sync_key, pin, or request/response bodies.
"""
from __future__ import annotations

from collections import deque
import hashlib
import json
import os
from pathlib import Path
import platform as _platform
import re
import sys
import threading
import time
import traceback

import jp_account_sync

APP_VERSION = '0.1.18-hotfix2'
PENDING_FILENAME = 'exvkr_crash_pending.txt'
META_FILENAME = 'exvkr_crash_pending.meta'
MAX_PAYLOAD_BYTES = 16 * 1024
MAX_RETRIES = 3
MAX_AGE_SECONDS = 7 * 86400
COOLDOWN_SECONDS = 300.0
MAX_SESSION_REPORTS = 5
STARTUP_DELAY_SECONDS = 3.0

_SAFE_REQ_ID_RE = re.compile(r'^[A-Za-z0-9_.-]{1,64}$')
_SAFE_NATIVE_VAL_RE = re.compile(r'^[A-Za-z0-9_+.-]{1,48}$')

_LOCK = threading.Lock()
_RECENT_REQS: deque[str] = deque(maxlen=5)
_LAST_REPORT_TS: dict[str, float] = {}
_SESSION_REPORT_COUNT = 0
_UPLOADER_STARTED = False


def _detect_platform() -> tuple[str, str]:
    if sys.platform == 'ios' or hasattr(sys, 'getandroidapilevel') is False and _platform.system() == 'Darwin':
        return 'ios', f'iOS {_platform.release()}'[:48]
    if hasattr(sys, 'getandroidapilevel'):
        try:
            api = sys.getandroidapilevel()
            return 'android', f'Android API {api}'[:48]
        except Exception:
            return 'android', 'Android'
    sys_name = _platform.system().lower() or 'unknown'
    if 'android' in sys_name:
        return 'android', _platform.release()[:48]
    return sys_name[:24], _platform.release()[:48]


def _state_dir_of(server) -> Path | None:
    st = getattr(server, 'st', None)
    state_file = getattr(st, 'STATE_FILE', None) if st is not None else None
    if not state_file:
        return None
    return Path(state_file).resolve().parent


def _candidate_dump_paths(state_dir: Path) -> list[Path]:
    return [
        state_dir.parent / PENDING_FILENAME,
        state_dir.parent.parent / PENDING_FILENAME,
        state_dir / PENDING_FILENAME,
    ]


def clear_pending(state_dir: Path | None) -> int:
    if state_dir is None:
        return 0
    removed = 0
    for p in _candidate_dump_paths(state_dir):
        for target in (p, p.with_name(META_FILENAME)):
            try:
                if target.is_file():
                    target.unlink()
                    removed += 1
            except OSError:
                pass
    return removed


def _find_pending_dump(state_dir: Path) -> Path | None:
    for p in _candidate_dump_paths(state_dir):
        try:
            if p.is_file():
                return p
        except OSError:
            pass
    return None


def record_request(req_id: str | None) -> None:
    if not req_id:
        return
    s = str(req_id).strip()
    if _SAFE_REQ_ID_RE.match(s):
        with _LOCK:
            _RECENT_REQS.append(s)


def _recent_requests_snapshot() -> list[str]:
    with _LOCK:
        return list(_RECENT_REQS)


def _compute_fingerprint(kind: str, app_version: str, tag: str, frames: list[str]) -> str:
    parts = [kind, app_version, tag] + list(frames[:3])
    raw = '|'.join(parts).encode('utf-8', errors='replace')
    return hashlib.sha256(raw).hexdigest()[:16]


def _clamp_json_payload(payload: dict) -> bytes:
    encoded = json.dumps(payload, ensure_ascii=False, separators=(',', ':')).encode('utf-8')
    if len(encoded) <= MAX_PAYLOAD_BYTES:
        return encoded
    trimmed = dict(payload)
    detail = dict(trimmed.get('detail') or {})
    if isinstance(detail.get('frames'), list):
        detail['frames'] = detail['frames'][:6]
    if isinstance(detail.get('recent_reqs'), list):
        detail['recent_reqs'] = detail['recent_reqs'][-3:]
    trimmed['detail'] = detail
    encoded = json.dumps(trimmed, ensure_ascii=False, separators=(',', ':')).encode('utf-8')
    return encoded[:MAX_PAYLOAD_BYTES]


def _parse_native_dump(text: str) -> dict | None:
    kv: dict[str, str] = {}
    frames: list[str] = []
    for raw_line in text.splitlines()[:64]:
        line = raw_line.strip()
        if '=' not in line:
            continue
        k, v = line.split('=', 1)
        k = k.strip()
        v = v.strip()
        if not _SAFE_NATIVE_VAL_RE.match(v):
            continue
        if k.startswith('f') and k[1:].isdigit():
            frames.append(v)
        elif k in ('sig', 'si_code', 'fault', 'pc', 'lr', 'sp', 'fp'):
            kv[k] = v
    if 'sig' not in kv or 'pc' not in kv:
        return None
    return {'kv': kv, 'frames': frames[:20]}


def build_native_payload(dump_text: str, app_version: str = APP_VERSION) -> dict | None:
    parsed = _parse_native_dump(dump_text)
    if parsed is None:
        return None
    kv = parsed['kv']
    frames = parsed['frames']
    plat, os_ver = _detect_platform()
    sig = kv.get('sig', 'SIGUNK')
    pc = kv.get('pc', 'other+0x0')
    lr = kv.get('lr', 'other+0x0')
    fp_frames = [pc, lr] + frames[:2]
    fingerprint = _compute_fingerprint('native', app_version, sig, fp_frames)
    summary = f'{sig} {pc}'[:160]
    return {
        'kind': 'native',
        'app_version': str(app_version)[:32],
        'platform': plat,
        'os_version': os_ver,
        'fingerprint': fingerprint,
        'summary': summary,
        'detail': {
            'sig': sig,
            'si_code': kv.get('si_code', '0'),
            'pc': pc,
            'lr': lr,
            'frames': frames,
        },
    }


def build_python_payload(
    exc: BaseException,
    req_id: str | None = None,
    app_version: str = APP_VERSION,
) -> dict:
    plat, os_ver = _detect_platform()
    exc_type = type(exc).__name__[:64]
    tb_frames: list[str] = []
    tb = exc.__traceback__
    for frame_summary in traceback.extract_tb(tb)[-10:]:
        fname = os.path.basename(frame_summary.filename or '?')[:64]
        func = (frame_summary.name or '?')[:64]
        tb_frames.append(f'{fname}:{int(frame_summary.lineno)} in {func}')
    top_frame = tb_frames[-1] if tb_frames else 'unknown:0'
    fingerprint = _compute_fingerprint('python', app_version, exc_type, [top_frame])
    req_part = f' [{req_id}]' if req_id and _SAFE_REQ_ID_RE.match(str(req_id)) else ''
    summary = f'{exc_type}{req_part} {top_frame}'[:160]
    return {
        'kind': 'python',
        'app_version': str(app_version)[:32],
        'platform': plat,
        'os_version': os_ver,
        'fingerprint': fingerprint,
        'summary': summary,
        'detail': {
            'exc_type': exc_type,
            'frames': tb_frames,
            'recent_reqs': _recent_requests_snapshot(),
        },
    }


def _send_payload(server_url: str, payload: dict, timeout: int = 10) -> bool:
    url = server_url.rstrip('/') + '/v1/crash-report'
    body = _clamp_json_payload(payload)
    try:
        status, _, _ = jp_account_sync._http_request(
            url,
            method='POST',
            headers={'Content-Type': 'application/json'},
            body=body,
            timeout=timeout,
        )
        return 200 <= int(status) < 300
    except Exception:
        return False


def _is_enabled(state_dir: Path | None) -> tuple[bool, str]:
    if state_dir is None:
        return True, jp_account_sync.DEFAULT_SERVER_URL
    cfg = jp_account_sync.load_config(state_dir)
    enabled = bool(cfg.get('crash_report', True))
    server_url = str(cfg.get('server_url') or jp_account_sync.DEFAULT_SERVER_URL)
    return enabled, server_url


def _upload_pending_once(state_dir: Path) -> None:
    enabled, server_url = _is_enabled(state_dir)
    if not enabled:
        clear_pending(state_dir)
        return
    dump_path = _find_pending_dump(state_dir)
    if dump_path is None:
        return
    meta_path = dump_path.with_name(META_FILENAME)
    now = time.time()
    meta = {'attempts': 0, 'first_try_at': now}
    try:
        if meta_path.is_file():
            loaded = json.loads(meta_path.read_text(encoding='utf-8'))
            if isinstance(loaded, dict):
                meta['attempts'] = int(loaded.get('attempts') or 0)
                meta['first_try_at'] = float(loaded.get('first_try_at') or now)
    except Exception:
        pass

    if meta['attempts'] >= MAX_RETRIES or (now - meta['first_try_at']) > MAX_AGE_SECONDS:
        clear_pending(state_dir)
        return

    try:
        raw_text = dump_path.read_text(encoding='utf-8', errors='replace')[:8192]
    except OSError:
        return

    payload = build_native_payload(raw_text)
    if payload is None:
        clear_pending(state_dir)
        return

    if _send_payload(server_url, payload, timeout=10):
        clear_pending(state_dir)
        return

    meta['attempts'] += 1
    if meta['attempts'] >= MAX_RETRIES:
        clear_pending(state_dir)
        return
    try:
        meta_path.write_text(json.dumps(meta), encoding='utf-8')
    except OSError:
        pass


def start_background_uploader(server, delay_seconds: float = STARTUP_DELAY_SECONDS) -> None:
    global _UPLOADER_STARTED
    state_dir = _state_dir_of(server)
    if state_dir is None:
        return
    with _LOCK:
        if _UPLOADER_STARTED:
            return
        _UPLOADER_STARTED = True

    def _worker():
        if delay_seconds > 0:
            time.sleep(delay_seconds)
        try:
            _upload_pending_once(state_dir)
        except Exception:
            pass

    t = threading.Thread(target=_worker, name='exvkr-crash-uploader', daemon=True)
    t.start()


def report_python_exception(server, exc: BaseException, req_id: str | None = None) -> bool:
    global _SESSION_REPORT_COUNT
    state_dir = _state_dir_of(server)
    enabled, server_url = _is_enabled(state_dir)
    if not enabled:
        return False

    payload = build_python_payload(exc, req_id=req_id)
    fp = payload['fingerprint']
    now = time.monotonic()

    with _LOCK:
        if _SESSION_REPORT_COUNT >= MAX_SESSION_REPORTS:
            return False
        last = _LAST_REPORT_TS.get(fp)
        if last is not None and (now - last) < COOLDOWN_SECONDS:
            return False
        _LAST_REPORT_TS[fp] = now
        _SESSION_REPORT_COUNT += 1

    def _sender():
        try:
            _send_payload(server_url, payload, timeout=8)
        except Exception:
            pass

    t = threading.Thread(target=_sender, name='exvkr-py-crash', daemon=True)
    t.start()
    return True


def install(server) -> None:
    try:
        import capture_server as cs
    except Exception:
        cs = None
    try:
        import ffbe_pipeline as pl
    except Exception:
        pl = None

    if cs is not None and callable(getattr(cs, 'reply_pipeline', None)):
        orig = cs.reply_pipeline
        if not getattr(orig, '_jp_crash_wrapped', False):
            def _guarded_pipeline(spec, *args, **kwargs):
                reply_id = kwargs.get('reply_id')
                if reply_id is None and args:
                    reply_id = args[0]
                record_request(reply_id)
                try:
                    return orig(spec, *args, **kwargs)
                except Exception as exc:
                    try:
                        report_python_exception(server, exc, req_id=reply_id)
                    except Exception:
                        pass
                    raise

            _guarded_pipeline._jp_crash_wrapped = True
            cs.reply_pipeline = _guarded_pipeline
            if pl is not None and hasattr(pl, 'reply_pipeline'):
                pl.reply_pipeline = _guarded_pipeline

    start_background_uploader(server)
    print('JP compat: crash reporter installed (default ON, opt-out)', flush=True)
