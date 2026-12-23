from __future__ import annotations

from collections import deque
import hashlib
import io
import json
import os
from pathlib import Path
import platform as _platform
import re
import sys
import threading
import time
import traceback
import urllib.parse

import jp_account_sync

def _resolve_app_version() -> str:
    try:
        stamp = (Path(__file__).resolve().parent / 'exvkr_app_version.txt').read_text(encoding='utf-8').strip()
        if stamp:
            return stamp[:32]
    except OSError:
        pass
    try:
        build_py = Path(__file__).resolve().parents[1] / 'jp_offline_build.py'
        if build_py.is_file():
            m = re.search(
                r"RELEASE_VERSION_CODE\s*,\s*RELEASE_VERSION_NAME\s*=\s*\d+\s*,\s*'([^']+)'",
                build_py.read_text(encoding='utf-8', errors='ignore'),
            )
            if m:
                return m.group(1).strip()[:32]
    except OSError:
        pass
    return '0.2.2'


APP_VERSION = _resolve_app_version()
PENDING_FILENAME = 'exvkr_crash_pending.txt'
META_FILENAME = 'exvkr_crash_pending.meta'
MAX_PAYLOAD_BYTES = 16 * 1024
MAX_RETRIES = 3
MAX_AGE_SECONDS = 7 * 86400
COOLDOWN_SECONDS = 300.0
MAX_SESSION_REPORTS = 5
MAX_SESSION_LOAD_REPORTS = 4
STARTUP_DELAY_SECONDS = 3.0

_SAFE_REQ_ID_RE = re.compile(r'^[A-Za-z0-9_.-]{1,64}$')
_SAFE_NATIVE_VAL_RE = re.compile(r'^[A-Za-z0-9_+.-]{1,48}$')
_SAFE_SUBKIND_RE = re.compile(r'^[A-Za-z0-9_.-]{1,40}$')
_SAFE_TARGET_RE = re.compile(r'^[A-Za-z0-9_.:/@-]{1,120}$')
_SAFE_MID_RE = re.compile(r'^\d{1,12}$')
_SAFE_SLOT_RE = re.compile(r'^[A-Za-z0-9_-]{1,64}$')
_CORE_ASSET_EXTS = frozenset({'.cpk', '.dat', '.acb', '.awb', '.usm', '.bin'})
_IGNORED_ASSET_EXTS = frozenset({'.png', '.jpg', '.jpeg', '.webp'})
_UUID_RE = re.compile(r'[0-9A-Fa-f]{8}-[0-9A-Fa-f]{4}-[0-9A-Fa-f]{4}-[0-9A-Fa-f]{4}-[0-9A-Fa-f]{12}')
_LONG_HEX_RE = re.compile(r'[0-9A-Fa-f]{32,}')
_SECRET_KV_RE = re.compile(r'(?i)(?:user_?id|sync_?key|pin|token|auth(?:orization)?|secret|cookie)\s*[:=]\s*[^\s,&;]+')
_RESOURCE_ANCHORS = (
    '/lapis/resource/',
    '/ffbe/flat_ko/',
    '/ffbe/mst_ko/',
    '/ffbe/flat/',
    '/ffbe/mst/',
    '/ffbe/',
    '/exvius/ui_ko/',
    '/exvius/',
    '/actionsymbol/',
    '/files/',
    '/lapis/',
)

_LOCK = threading.Lock()
_RECENT_REQS: deque[str] = deque(maxlen=5)
_LAST_REPORT_TS: dict[str, float] = {}
_SESSION_REPORT_COUNT = 0
_LAST_LOAD_REPORT_TS: dict[str, float] = {}
_SESSION_LOAD_REPORT_COUNT = 0
_UPLOADER_STARTED = False
_TL = threading.local()
_DIAG_WINDOW_SECONDS = 60.0
_RECENT_ACTIONS: deque[tuple[float, str, str, int]] = deque(maxlen=6)
_RECENT_CDN_FAILS: deque[tuple[float, str, str, int]] = deque(maxlen=4)
_LAST_CDN: tuple[float, str, str, int] | None = None
_LOCK_WAITING: dict[int, float] = {}
_LOCK_WAIT_SAMPLES: deque[tuple[float, float]] = deque(maxlen=32)
_INFLIGHT_REQS: dict[int, tuple[float, str]] = {}
_LAST_OUTER_ERR: tuple[float, str] | None = None
_PREWARM_SEEN = False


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


def _reset_diagnostics() -> None:
    global _LAST_CDN, _LAST_OUTER_ERR, _PREWARM_SEEN
    with _LOCK:
        _RECENT_ACTIONS.clear()
        _RECENT_CDN_FAILS.clear()
        _LAST_CDN = None
        _LOCK_WAITING.clear()
        _LOCK_WAIT_SAMPLES.clear()
        _INFLIGHT_REQS.clear()
        _LAST_OUTER_ERR = None
        _PREWARM_SEEN = False


def _record_action(name: str, outcome: str, dur_ms: int) -> None:
    try:
        raw_name = str(name or '').strip()
        if raw_name and _SAFE_REQ_ID_RE.match(raw_name):
            safe_name = raw_name[:48]
        else:
            safe_name = (_sanitize_load_target(raw_name) or 'unknown')[:48]
        safe_outcome = re.sub(r'[^A-Za-z0-9_.:-]+', '', str(outcome or 'ok'))[:32] or 'ok'
        ms = max(0, int(dur_ms))
        entry = (time.monotonic(), safe_name, safe_outcome, ms)
        with _LOCK:
            _RECENT_ACTIONS.append(entry)
    except Exception:
        pass


def _record_cdn(raw_path: str, outcome: str, dur_ms: int, is_fail: bool = False) -> None:
    global _LAST_CDN
    try:
        safe_outcome = re.sub(r'[^A-Za-z0-9_.:-]+', '', str(outcome or '200'))[:32] or '200'
        ms = max(0, int(dur_ms))
        entry = (time.monotonic(), str(raw_path or '')[:240], safe_outcome, ms)
        with _LOCK:
            _LAST_CDN = entry
            if is_fail:
                _RECENT_CDN_FAILS.append(entry)
    except Exception:
        pass


def _record_lock_wait(dt_ms: float) -> None:
    try:
        if dt_ms < 1.0:
            return
        entry = (time.monotonic(), float(dt_ms))
        with _LOCK:
            _LOCK_WAIT_SAMPLES.append(entry)
    except Exception:
        pass


def _record_outer_exception(exc: BaseException) -> None:
    global _LAST_OUTER_ERR
    try:
        exc_type = re.sub(r'[^A-Za-z0-9_.-]+', '', type(exc).__name__)[:32] or 'Exception'
        where = 'unknown:0:unknown'
        frames = traceback.extract_tb(exc.__traceback__)
        if frames:
            fs = frames[-1]
            fname = re.sub(r'[^A-Za-z0-9_.-]+', '', os.path.basename(fs.filename or '?'))[:48] or 'unknown'
            func = re.sub(r'[^A-Za-z0-9_.-]+', '', fs.name or '?')[:40] or 'unknown'
            where = f'{fname}:{int(fs.lineno)}:{func}'
        val = f'{exc_type}@{where}'[:120]
        entry = (time.monotonic(), val)
        with _LOCK:
            _LAST_OUTER_ERR = entry
    except Exception:
        pass


def _mark_prewarm_seen() -> None:
    global _PREWARM_SEEN
    try:
        with _LOCK:
            _PREWARM_SEEN = True
    except Exception:
        pass


def _prewarm_status(server=None) -> str:
    try:
        for t in threading.enumerate():
            if t.name == 'jp-home-prewarm' and t.is_alive():
                return 'active'
    except Exception:
        pass
    with _LOCK:
        seen = _PREWARM_SEEN
    if seen and (server is None or getattr(server, '_jp_home_prewarm_installed', False)):
        return 'done'
    return 'idle'


def _diagnostic_frames(server=None) -> list[str]:
    try:
        now = time.monotonic()
        with _LOCK:
            actions = list(_RECENT_ACTIONS)
            cdn_fails = list(_RECENT_CDN_FAILS)
            last_cdn = _LAST_CDN
            lock_waiting = list(_LOCK_WAITING.values())
            lock_samples = list(_LOCK_WAIT_SAMPLES)
            inflight = list(_INFLIGHT_REQS.values())
            outer_err = _LAST_OUTER_ERR

        out: list[str] = [f'prewarm={_prewarm_status(server)}']

        recent_max = max((ms for ts, ms in lock_samples if (now - ts) <= _DIAG_WINDOW_SECONDS), default=0.0)
        cur_max = max(((now - t0) * 1000.0 for t0 in lock_waiting), default=0.0)
        peak_ms = max(0, int(round(max(recent_max, cur_max))))
        if cur_max >= 1.0:
            out.append(f'lock_wait_ms={peak_ms}@cur:{max(0, int(round(cur_max)))}')
        else:
            out.append(f'lock_wait_ms={peak_ms}')

        if inflight:
            t0, label = max(inflight, key=lambda item: now - item[0])
            elapsed = max(0, int(round((now - t0) * 1000.0)))
            out.append(f'inflight={label[:96]}:{elapsed}ms')

        if actions:
            ts, name, outcome, ms = actions[-1]
            age_s = max(0.0, now - ts)
            out.append(f'last_act={name}:{outcome}:{ms}ms@{age_s:.1f}s')
            if len(actions) >= 2:
                seq_parts = [f'{n}:{o}:{m}ms' for _, n, o, m in actions[-5:]]
                while len('--'.join(seq_parts)) > 120 and len(seq_parts) > 1:
                    seq_parts.pop(0)
                out.append('act_seq=' + '--'.join(seq_parts))

        last_cdn_fail_item = None
        for item in reversed(cdn_fails):
            if (now - item[0]) <= _DIAG_WINDOW_SECONDS * 5:
                last_cdn_fail_item = item
                break
        if last_cdn_fail_item is not None:
            _, raw_p, outcome, ms = last_cdn_fail_item
            rel = (_sanitize_load_target(urllib.parse.unquote(raw_p).lstrip('/')) or 'root')[:96]
            out.append(f'cdn_fail={rel}@{outcome}:{ms}ms')

        if last_cdn is not None and last_cdn != last_cdn_fail_item:
            _, raw_p, outcome, ms = last_cdn
            rel = (_sanitize_load_target(urllib.parse.unquote(raw_p).lstrip('/')) or 'root')[:96]
            out.append(f'last_cdn={rel}@{outcome}:{ms}ms')

        if outer_err is not None and (now - outer_err[0]) <= _DIAG_WINDOW_SECONDS:
            out.append(f'outer_err={outer_err[1]}')

        return out
    except Exception:
        return []


def _recent_requests_snapshot() -> list[str]:
    with _LOCK:
        return list(_RECENT_REQS)


def _compute_fingerprint(kind: str, app_version: str, tag: str, frames: list[str]) -> str:
    parts = [kind, app_version, tag] + list(frames[:3])
    raw = '|'.join(parts).encode('utf-8', errors='replace')
    return hashlib.sha256(raw).hexdigest()[:16]


def _sync_target(state_dir) -> tuple[str, str]:
    if state_dir is None:
        return '', ''
    try:
        key_hash = jp_account_sync.sync_key_hash(Path(state_dir)) or ''
    except Exception:
        key_hash = ''
    slot_id = ''
    try:
        idx = json.loads((Path(state_dir) / 'accounts' / 'index.json').read_text(encoding='utf-8'))
        if isinstance(idx, dict):
            active = str(idx.get('active_id') or '')
            rows = idx.get('accounts')
            if active and isinstance(rows, list):
                for row in rows:
                    if isinstance(row, dict) and str(row.get('id') or '') == active:
                        cand = str(row.get('sync_slot_id') or row.get('id') or '').strip()
                        if _SAFE_SLOT_RE.match(cand):
                            slot_id = cand
                        break
    except Exception:
        slot_id = ''
    return key_hash, slot_id


def _inject_sync_target(payload: dict, state_dir) -> dict:
    key_hash, slot_id = _sync_target(state_dir)
    if key_hash:
        payload['sync_key_hash'] = key_hash
    if slot_id:
        payload['slot_id'] = slot_id
    return payload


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
    if len(encoded) <= MAX_PAYLOAD_BYTES:
        return encoded
    # sync_key_hash/slot_id가 잘리지 않도록 detail만 더 줄인다.
    slim = {}
    for k, v in detail.items():
        slim[k] = v[:2] if isinstance(v, list) else str(v)[:64]
    trimmed['detail'] = slim
    trimmed['summary'] = str(trimmed.get('summary') or '')[:80]
    encoded = json.dumps(trimmed, ensure_ascii=False, separators=(',', ':')).encode('utf-8')
    if len(encoded) <= MAX_PAYLOAD_BYTES:
        return encoded
    trimmed['detail'] = {}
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
            'fault': kv.get('fault', ''),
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
    if sys.platform == 'win32' and os.environ.get('EXVKR_ALLOW_WIN_CRASH_REPORT') != '1':
        return False, ''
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
    _inject_sync_target(payload, state_dir)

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
    _inject_sync_target(payload, state_dir)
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


def _sanitize_subkind(subkind: str) -> str:
    raw = re.sub(r'[^A-Za-z0-9_.-]+', '_', str(subkind or '').strip()).strip('._-')[:40]
    if raw and _SAFE_SUBKIND_RE.match(raw):
        return raw
    return 'unknown'


def _strip_fs_prefix(path_str: str) -> str:
    s = str(path_str or '').strip().replace('\\', '/')
    s = s.split('?', 1)[0].split('#', 1)[0]
    s = re.sub(r'^[A-Za-z][A-Za-z0-9+.-]*://[^/]*', '', s)
    s = re.sub(r'/+', '/', s)
    s_slash = '/' + s.lstrip('/')
    low = s_slash.lower()
    for anchor in _RESOURCE_ANCHORS:
        idx = low.rfind(anchor)
        if idx >= 0:
            s = s_slash[idx + len(anchor):]
            break
    else:
        if s.startswith('/'):
            s = s.rsplit('/', 1)[-1]
    if re.match(r'^[A-Za-z]:/', s):
        s = s.rsplit('/', 1)[-1]
    parts = [p for p in s.split('/') if p and p not in ('.', '..')]
    return '/'.join(parts)


def _sanitize_load_target(raw: str) -> str:
    s = str(raw or '').strip()
    if not s or s[0] in ('{', '['):
        return ''
    s = s.split('?', 1)[0].split('#', 1)[0]
    s = _SECRET_KV_RE.sub('', s)
    s = _UUID_RE.sub('', s)
    s = _LONG_HEX_RE.sub('', s)
    s = _strip_fs_prefix(s)
    if not s:
        return ''
    s = s.split()[0] if s.split() else ''
    s = re.sub(r'[^A-Za-z0-9_.:/@-]+', '', s).strip('/')[:120]
    if not s or not _SAFE_TARGET_RE.match(s):
        return ''
    return s


def _sanitize_frame(frame: str) -> str:
    s = str(frame or '').strip()
    if not s or s[0] in ('{', '['):
        return ''
    s = s.split('?', 1)[0].split('#', 1)[0]
    s = _SECRET_KV_RE.sub('', s)
    s = _UUID_RE.sub('', s)
    s = _LONG_HEX_RE.sub('', s)
    if '=' in s:
        k, v = s.split('=', 1)
        sk = re.sub(r'[^A-Za-z0-9_.-]+', '', k.strip())[:32]
        sv = _sanitize_load_target(v) if ('/' in v or '\\' in v or '://' in v) else re.sub(r'[^A-Za-z0-9_.:/@-]+', '', v.strip())[:120]
        if not sk or not sv:
            return ''
        return f'{sk}={sv}'[:160]
    if '/' in s or '\\' in s or '://' in s:
        return _sanitize_load_target(s)[:160]
    return re.sub(r'[^A-Za-z0-9_.:/@= -]+', '', s).strip()[:160]


def build_local_load_payload(
    subkind: str,
    target: str = '',
    extra_frames: list[str] | tuple[str, ...] | None = None,
    req_id: str | None = None,
    app_version: str = APP_VERSION,
    diag_frames: list[str] | tuple[str, ...] | None = None,
) -> dict:
    plat, os_ver = _detect_platform()
    ver = str(app_version)[:32]
    safe_subkind = _sanitize_subkind(subkind)
    safe_target = _sanitize_load_target(target)
    fp_raw = f'local_load|{ver}|{safe_subkind}|{safe_target}'.encode('utf-8', errors='replace')
    fingerprint = hashlib.sha256(fp_raw).hexdigest()[:16]
    exc_type = f'LocalLoad:{safe_subkind}'[:64]
    summary = f'LocalLoad:{safe_subkind} {safe_target}'.strip()[:160]

    frames: list[str] = []
    for raw_f in (extra_frames or ()):
        sf = _sanitize_frame(raw_f)
        if sf and sf not in frames and len(frames) < 10:
            frames.append(sf)
    if req_id and _SAFE_REQ_ID_RE.match(str(req_id).strip()) and len(frames) < 10:
        req_f = f'req={str(req_id).strip()}'
        if req_f not in frames:
            frames.append(req_f)
    for raw_f in (diag_frames or ()):
        sf = _sanitize_frame(raw_f)
        if sf and sf not in frames and len(frames) < 10:
            frames.append(sf)

    return {
        'kind': 'python',
        'app_version': ver,
        'platform': plat,
        'os_version': os_ver,
        'fingerprint': fingerprint,
        'summary': summary,
        'detail': {
            'exc_type': exc_type,
            'frames': frames[:10],
            'recent_reqs': _recent_requests_snapshot(),
        },
    }


def _http_subkind(status, rid) -> str:
    return 'missing_battle' if (status == 404 and rid == 'jnw49dUq') else f'http_{status}'


def report_local_load_error(
    server,
    subkind: str,
    target: str = '',
    extra_frames: list[str] | tuple[str, ...] | None = None,
    req_id: str | None = None,
) -> bool:
    global _SESSION_LOAD_REPORT_COUNT
    state_dir = _state_dir_of(server)
    if state_dir is None:
        return False
    enabled, server_url = _is_enabled(state_dir)
    if not enabled:
        return False

    payload = build_local_load_payload(
        subkind,
        target=target,
        extra_frames=extra_frames,
        req_id=req_id,
        diag_frames=_diagnostic_frames(server),
    )
    _inject_sync_target(payload, state_dir)
    fp = payload['fingerprint']
    now = time.monotonic()

    with _LOCK:
        if _SESSION_LOAD_REPORT_COUNT >= MAX_SESSION_LOAD_REPORTS:
            return False
        last = _LAST_LOAD_REPORT_TS.get(fp)
        if last is not None and (now - last) < COOLDOWN_SECONDS:
            return False
        _LAST_LOAD_REPORT_TS[fp] = now
        _SESSION_LOAD_REPORT_COUNT += 1

    def _sender():
        try:
            _send_payload(server_url, payload, timeout=8)
        except Exception:
            pass

    t = threading.Thread(target=_sender, name='exvkr-local-load-report', daemon=True)
    t.start()
    return True


class _CaptureWriter:
    __slots__ = ('_inner', '_chunks', '_after_headers', '_total')

    def __init__(self, inner):
        self._inner = inner
        self._chunks: list[bytes] = []
        self._after_headers = False
        self._total = 0

    def write(self, data):
        if self._after_headers and data and self._total < 65536:
            b = bytes(data)
            self._chunks.append(b)
            self._total += len(b)
        return self._inner.write(data)

    def body_bytes(self) -> bytes:
        if self._chunks:
            return b''.join(self._chunks)
        if isinstance(self._inner, io.BytesIO):
            raw = self._inner.getvalue()
            sep = raw.find(b'\r\n\r\n')
            if sep >= 0:
                return raw[sep + 4:]
        return b''

    def __getattr__(self, name):
        return getattr(self._inner, name)


def _extract_action_symbol(path: str) -> str:
    clean_path = str(path or '').split('?', 1)[0]
    if '/actionSymbol/' not in clean_path:
        return ''
    tok = clean_path.rsplit('/', 1)[-1]
    if tok.endswith('.php'):
        tok = tok[:-4]
    return tok if _SAFE_REQ_ID_RE.match(tok) else ''


def _wrap_handler_class(handler_cls, server) -> None:
    orig_handle = getattr(handler_cls, '_handle', None)
    if callable(orig_handle) and not getattr(orig_handle, '_jp_crash_wrapped', False):
        def _guarded_handle(self, *args, **kwargs):
            _TL.last_mid = None
            _TL.last_reply_id = None
            t0 = time.monotonic()
            raw_path = str(getattr(self, 'path', '') or '').split('?', 1)[0]
            is_action = '/actionSymbol/' in raw_path
            token = _extract_action_symbol(raw_path)
            if token:
                record_request(token)

            captured = {'status': None}
            had_sr = 'send_response' in self.__dict__
            prev_sr = self.__dict__.get('send_response')
            bound_sr = getattr(self, 'send_response', None)

            had_eh = 'end_headers' in self.__dict__
            prev_eh = self.__dict__.get('end_headers')
            bound_eh = getattr(self, 'end_headers', None)

            had_wf = 'wfile' in self.__dict__
            prev_wf = self.__dict__.get('wfile')
            cur_wf = getattr(self, 'wfile', None)
            writer = _CaptureWriter(cur_wf) if cur_wf is not None else None

            def _cap_sr(code, *a, **kw):
                try:
                    captured['status'] = int(code)
                except (TypeError, ValueError):
                    pass
                return bound_sr(code, *a, **kw)

            def _cap_eh(*a, **kw):
                res = bound_eh(*a, **kw)
                if writer is not None:
                    writer._after_headers = True
                return res

            if callable(bound_sr):
                self.send_response = _cap_sr
            if callable(bound_eh):
                self.end_headers = _cap_eh
            if writer is not None:
                self.wfile = writer

            try:
                res = orig_handle(self, *args, **kwargs)
            except Exception as exc:
                try:
                    dur_ms = int(round((time.monotonic() - t0) * 1000.0))
                    rid = getattr(_TL, 'last_reply_id', None) or token or _sanitize_load_target(raw_path.lstrip('/')) or 'unknown'
                    _record_action(rid, f'exc:{type(exc).__name__[:24]}', dur_ms)
                    _TL.inner_recorded = True
                    _TL.inner_reported_exc = exc
                    report_python_exception(server, exc, req_id=token or None)
                except Exception:
                    pass
                raise
            finally:
                if had_sr:
                    self.send_response = prev_sr
                else:
                    self.__dict__.pop('send_response', None)
                if had_eh:
                    self.end_headers = prev_eh
                else:
                    self.__dict__.pop('end_headers', None)
                if had_wf:
                    self.wfile = prev_wf
                else:
                    self.__dict__.pop('wfile', None)

            try:
                dur_ms = int(round((time.monotonic() - t0) * 1000.0))
                status = captured['status']
                rid = getattr(_TL, 'last_reply_id', None)
                act_name = rid or token or _sanitize_load_target(raw_path.lstrip('/')) or 'unknown'
                mid = getattr(_TL, 'last_mid', None)
                safe_mid = str(mid) if (mid is not None and _SAFE_MID_RE.match(str(mid))) else ''
                target = f'{token}@{safe_mid}' if (token and safe_mid) else (token or _sanitize_load_target(raw_path.lstrip('/')))
                base_frames = []
                if status is not None:
                    base_frames.append(f'status={status}')
                if token:
                    base_frames.append(f'action={token}')
                if safe_mid:
                    base_frames.append(f'mid={safe_mid}')

                outcome = str(status if status is not None else 200)
                if status is not None and status >= 400:
                    _record_action(act_name, outcome, dur_ms)
                    _TL.inner_recorded = True
                    subkind = _http_subkind(status, rid)
                    report_local_load_error(
                        server,
                        subkind,
                        target=target,
                        extra_frames=base_frames,
                        req_id=token or None,
                    )
                elif is_action and writer is not None:
                    body = writer.body_bytes()
                    if not body:
                        outcome = 'empty_reply'
                        _record_action(act_name, outcome, dur_ms)
                        _TL.inner_recorded = True
                        report_local_load_error(
                            server,
                            'empty_reply',
                            target=target,
                            extra_frames=base_frames,
                            req_id=token or None,
                        )
                    else:
                        try:
                            env = json.loads(body.decode('utf-8', errors='replace'))
                        except Exception:
                            env = None
                        is_empty_cipher = False
                        if isinstance(env, dict) and 't7n6cVWf' in env:
                            blk = env.get('t7n6cVWf')
                            cipher = None
                            if isinstance(blk, dict):
                                cipher = blk.get('qrVcDe48')
                            elif isinstance(blk, list) and blk and isinstance(blk[0], dict):
                                cipher = blk[0].get('qrVcDe48')
                            if not cipher:
                                is_empty_cipher = True
                        if is_empty_cipher:
                            outcome = 'empty_cipher'
                        _record_action(act_name, outcome, dur_ms)
                        _TL.inner_recorded = True
                        if is_empty_cipher:
                            report_local_load_error(
                                server,
                                'empty_cipher',
                                target=target,
                                extra_frames=base_frames,
                                req_id=token or None,
                            )
                else:
                    _record_action(act_name, outcome, dur_ms)
                    _TL.inner_recorded = True
            except Exception:
                pass
            return res

        _guarded_handle._jp_crash_wrapped = True
        handler_cls._handle = _guarded_handle

    orig_cdn = getattr(handler_cls, '_cdn_fetch', None)
    if callable(orig_cdn) and not getattr(orig_cdn, '_jp_crash_wrapped', False):
        def _guarded_cdn_fetch(self, *args, **kwargs):
            t0 = time.monotonic()
            raw_path = str(getattr(self, 'path', '') or '').split('?', 1)[0]
            captured = {'status': None}
            had_sr = 'send_response' in self.__dict__
            prev_sr = self.__dict__.get('send_response')
            bound_sr = getattr(self, 'send_response', None)

            def _cap_sr(code, *a, **kw):
                try:
                    captured['status'] = int(code)
                except (TypeError, ValueError):
                    pass
                return bound_sr(code, *a, **kw)

            if callable(bound_sr):
                self.send_response = _cap_sr

            try:
                res = orig_cdn(self, *args, **kwargs)
            except Exception as exc:
                try:
                    dur_ms = int(round((time.monotonic() - t0) * 1000.0))
                    _record_cdn(raw_path, f'exc:{type(exc).__name__[:24]}', dur_ms, is_fail=True)
                    _TL.inner_recorded = True
                    _TL.inner_reported_exc = exc
                    report_python_exception(server, exc, req_id=None)
                except Exception:
                    pass
                raise
            finally:
                if had_sr:
                    self.send_response = prev_sr
                else:
                    self.__dict__.pop('send_response', None)

            try:
                dur_ms = int(round((time.monotonic() - t0) * 1000.0))
                status = captured['status']
                outcome = str(status if status is not None else 200)
                _record_cdn(raw_path, outcome, dur_ms, is_fail=(status is not None and status >= 400))
                _TL.inner_recorded = True
                if status == 404:
                    unquoted = urllib.parse.unquote(raw_path)
                    ext = os.path.splitext(unquoted)[1].lower()
                    if ext in _CORE_ASSET_EXTS and ext not in _IGNORED_ASSET_EXTS:
                        rel_sanitized = _sanitize_load_target(unquoted.lstrip('/'))
                        if rel_sanitized:
                            report_local_load_error(
                                server,
                                'asset_404',
                                target=rel_sanitized,
                                extra_frames=['status=404', f'ext={ext}'],
                            )
            except Exception:
                pass
            return res

        _guarded_cdn_fetch._jp_crash_wrapped = True
        handler_cls._cdn_fetch = _guarded_cdn_fetch


class _TimedLock:
    __slots__ = ('_lock', '_jp_crash_wrapped')

    def __init__(self, lock):
        self._lock = lock
        self._jp_crash_wrapped = True

    def acquire(self, *args, **kwargs):
        tid = threading.get_ident()
        t0 = time.monotonic()
        try:
            with _LOCK:
                _LOCK_WAITING[tid] = t0
        except Exception:
            pass
        try:
            ok = self._lock.acquire(*args, **kwargs)
        finally:
            try:
                with _LOCK:
                    _LOCK_WAITING.pop(tid, None)
            except Exception:
                pass
        if ok:
            _record_lock_wait((time.monotonic() - t0) * 1000.0)
        return ok

    def release(self):
        return self._lock.release()

    def __enter__(self):
        tid = threading.get_ident()
        t0 = time.monotonic()
        try:
            with _LOCK:
                _LOCK_WAITING[tid] = t0
        except Exception:
            pass
        try:
            self._lock.__enter__()
        finally:
            try:
                with _LOCK:
                    _LOCK_WAITING.pop(tid, None)
            except Exception:
                pass
        _record_lock_wait((time.monotonic() - t0) * 1000.0)
        return self

    def __exit__(self, *args):
        return self._lock.__exit__(*args)

    def __getattr__(self, name):
        return getattr(self._lock, name)


def _wrap_state_lock(server, cs=None) -> None:
    wrapped_map: dict[int, _TimedLock] = {}
    for mod in (server, cs):
        if mod is None:
            continue
        lock = getattr(mod, 'STATE_LOCK', None)
        if lock is None or getattr(lock, '_jp_crash_wrapped', False):
            continue
        if not (hasattr(lock, '__enter__') or hasattr(lock, 'acquire')):
            continue
        key = id(lock)
        wrapped = wrapped_map.get(key)
        if wrapped is None:
            wrapped = _TimedLock(lock)
            wrapped_map[key] = wrapped
        setattr(mod, 'STATE_LOCK', wrapped)


def _call_outer_request(srv, raw_path: str, fn):
    tid = threading.get_ident()
    t0 = time.monotonic()
    clean_path = str(raw_path or '').split('?', 1)[0]
    depth = getattr(_TL, 'outer_depth', 0)
    if depth == 0:
        _TL.inner_recorded = False
        tok = _extract_action_symbol(clean_path)
        label = tok or _sanitize_load_target(clean_path.lstrip('/')) or 'req'
        try:
            with _LOCK:
                _INFLIGHT_REQS[tid] = (t0, label[:48])
        except Exception:
            pass
    _TL.outer_depth = depth + 1
    try:
        return fn()
    except Exception as exc:
        try:
            if getattr(_TL, 'last_outer_exc', None) is not exc:
                _TL.last_outer_exc = exc
                dur_ms = int(round((time.monotonic() - t0) * 1000.0))
                _record_outer_exception(exc)
                tok = _extract_action_symbol(clean_path)
                if not getattr(_TL, 'inner_recorded', False):
                    exc_outcome = f'exc:{type(exc).__name__[:24]}'
                    if '/actionSymbol/' in clean_path:
                        _record_action(tok or 'unknown', exc_outcome, dur_ms)
                    else:
                        _record_cdn(clean_path, exc_outcome, dur_ms, is_fail=True)
                    _TL.inner_recorded = True
                if getattr(_TL, 'inner_reported_exc', None) is not exc:
                    report_python_exception(srv, exc, req_id=tok or None)
        except Exception:
            pass
        raise
    finally:
        _TL.outer_depth = depth
        if depth == 0:
            try:
                with _LOCK:
                    _INFLIGHT_REQS.pop(tid, None)
            except Exception:
                pass


def _wrap_outer_requests(server) -> None:
    try:
        import local_game as lg
    except Exception:
        lg = None
    lg_cls = getattr(lg, 'LocalGame', None) if lg is not None else None
    orig_lg_req = getattr(lg_cls, 'request', None) if lg_cls is not None else None
    if callable(orig_lg_req) and not getattr(orig_lg_req, '_jp_crash_wrapped', False):
        def _guarded_lg_request(self, method, path, body=b'', headers=None):
            srv = getattr(self, 'server', None) or server
            return _call_outer_request(
                srv,
                str(path or ''),
                lambda: orig_lg_req(self, method, path, body=body, headers=headers),
            )

        _guarded_lg_request._jp_crash_wrapped = True
        lg_cls.request = _guarded_lg_request

    ag = sys.modules.get('android_game')
    orig_ag_req = getattr(ag, 'request', None) if ag is not None else None
    if callable(orig_ag_req) and not getattr(orig_ag_req, '_jp_crash_wrapped', False):
        def _guarded_ag_request(game, method, path, body, headers):
            srv = getattr(game, 'server', None) or server
            return _call_outer_request(
                srv,
                str(path or ''),
                lambda: orig_ag_req(game, method, path, body, headers),
            )

        _guarded_ag_request._jp_crash_wrapped = True
        ag.request = _guarded_ag_request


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
                if reply_id and _SAFE_REQ_ID_RE.match(str(reply_id).strip()):
                    rid = str(reply_id).strip()
                    _TL.last_reply_id = rid
                    if rid == 'AJhnI37s':
                        _mark_prewarm_seen()
                try:
                    return orig(spec, *args, **kwargs)
                except Exception as exc:
                    try:
                        _TL.inner_reported_exc = exc
                        report_python_exception(server, exc, req_id=reply_id)
                    except Exception:
                        pass
                    raise

            _guarded_pipeline._jp_crash_wrapped = True
            cs.reply_pipeline = _guarded_pipeline
            if pl is not None and hasattr(pl, 'reply_pipeline'):
                pl.reply_pipeline = _guarded_pipeline

    for mod in (server, cs):
        orig_mid = getattr(mod, 'mission_id_from', None) if mod is not None else None
        if callable(orig_mid) and not getattr(orig_mid, '_jp_crash_wrapped', False):
            def _guarded_mid(plaintext, _orig=orig_mid):
                res = _orig(plaintext)
                if res is not None and _SAFE_MID_RE.match(str(res)):
                    _TL.last_mid = str(res)
                return res

            _guarded_mid._jp_crash_wrapped = True
            setattr(mod, 'mission_id_from', _guarded_mid)

    seen_handlers: list[type] = []
    for mod in (server, cs):
        h = getattr(mod, 'Handler', None) if mod is not None else None
        if h is not None and h not in seen_handlers:
            seen_handlers.append(h)
    for handler_cls in seen_handlers:
        _wrap_handler_class(handler_cls, server)
    _wrap_state_lock(server, cs)
    _wrap_outer_requests(server)

    start_background_uploader(server)
    print('JP compat: crash reporter installed (default ON, opt-out)', flush=True)
