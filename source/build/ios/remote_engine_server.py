#!/usr/bin/env python3
# -*- coding: utf-8 -*-
import argparse
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import hmac
import ipaddress
import json
import os
from pathlib import Path
import shutil
import sys
import threading
import urllib.parse
import zipfile

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / 'build'))
from common_inputs import upstream_source  # noqa: E402
import jp_offline_build as JPB  # noqa: E402

RUNTIME_DIR = ROOT / 'build/out/ios_engine_runtime'
APP_DIR = RUNTIME_DIR / 'app'
WRITABLE_ROOT = RUNTIME_DIR / 'writable/exvius'
STATIC_DATA = ROOT / 'build/out/jp_offline/engine/static'
APP_IMY = ROOT / 'build/out/gl_offline/dec/assets/chaquopy/app.imy'
UPSTREAM_SRC = upstream_source()
FFBEJPDATA = Path('D:/Downloads/ffbejpdata/ffbejpdata')
LOG_FILE = ROOT / 'build/out/ios_static_patch/device_remote.log'

RESOURCE_DIRS = [
    ROOT / 'build/out/release/dev_overlay/mst_ko',
    ROOT / 'build/out/release/dev_overlay/flat_ko',
    ROOT / 'build/out/ko_names/mst_ko',
    ROOT / 'build/out/ko_ui',
    ROOT / 'build/out/ko_story/flat_ko',
    ROOT / 'build/out/ko_map/flat_ko',
    ROOT / 'build/out/jp_noscene_stub/mst',
    FFBEJPDATA,
]


def stage_engine_app():
    if APP_DIR.exists():
        shutil.rmtree(APP_DIR)
    APP_DIR.mkdir(parents=True, exist_ok=True)

    with zipfile.ZipFile(APP_IMY) as z:
        for info in z.infolist():
            if info.is_dir() or info.filename.endswith('.pyc'):
                continue
            dst = APP_DIR / info.filename
            dst.parent.mkdir(parents=True, exist_ok=True)
            dst.write_bytes(z.read(info.filename))

    for sub in ('server', 'exvius', 'memorial/android/src/main/python'):
        sdir = UPSTREAM_SRC / sub
        if not sdir.is_dir():
            continue
        for p in sdir.rglob('*'):
            if not p.is_file() or '__pycache__' in p.parts:
                continue
            rel = p.relative_to(sdir)
            if rel.suffix == '.pyc':
                continue
            if sub == 'exvius' and rel.suffix != '.py':
                continue
            dst = APP_DIR / rel
            dst.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(p, dst)

    overlay_dir = ROOT / 'build/engine_overlay'
    for p in sorted(overlay_dir.rglob('*')):
        if not p.is_file():
            continue
        rel = p.relative_to(overlay_dir)
        if '__pycache__' in rel.parts or rel.parts[0] == 'tests' or p.suffix == '.pyc':
            continue
        dst = APP_DIR / rel
        dst.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(p, dst)

    src = Path(JPB.ENGINE_SRC).read_text(encoding='utf-8')
    for anchor, repl, after in (
        ('    root = Path(writable_root)\n', JPB.JP_VERSIONS, False),
        ('    from local_game import LocalGame\n', JPB.JP_PRELOAD, False),
        ('    game = LocalGame(root)\n', JPB.JP_TUTORIAL, True),
    ):
        if src.count(anchor) != 1:
            raise RuntimeError(f'android_game.py anchor missing: {anchor!r}')
        src = src.replace(anchor, (anchor + repl) if after else (repl + anchor))
    (APP_DIR / 'android_game.py').write_text(src, encoding='utf-8')

    JPB.engine_data()


ALLOWED_BRIDGE_METHODS = {
    'title_action',
    'summon_archive',
    'event_archive',
    'shop_archive',
    'raid_action',
}
BRIDGE_METHOD_ALIASES = {
    'titleAction': 'title_action',
    'summonArchive': 'summon_archive',
    'eventArchive': 'event_archive',
    'shopArchive': 'shop_archive',
    'raidAction': 'raid_action',
}


def _resolve_bridge_method(method):
    if method in ALLOWED_BRIDGE_METHODS:
        return method
    mapped = BRIDGE_METHOD_ALIASES.get(method)
    if mapped in ALLOWED_BRIDGE_METHODS:
        return mapped
    return None


def dispatch_bridge_request(android_game, game, method, payload):
    """Return (status, body_text, content_type, log_line) for a bridge request."""
    resolved = _resolve_bridge_method(method)
    if resolved is None:
        body = json.dumps({'error': f'bridge method not allowed: {method}'})
        return 403, body, 'application/json; charset=utf-8', f'[BRIDGE_DENY] {method}'
    if not isinstance(payload, dict):
        body = json.dumps({'error': 'payload must be an object'})
        return 400, body, 'application/json; charset=utf-8', f'[BRIDGE_DENY] {method} bad payload'
    bargs = payload.get('args', [])
    if not isinstance(bargs, list):
        body = json.dumps({'error': 'args must be a list'})
        return 400, body, 'application/json; charset=utf-8', f'[BRIDGE_DENY] {method} bad args'
    fn = getattr(android_game, resolved, None)
    if fn is None:
        return 404, f'Unknown bridge method: {method}', 'text/plain', f'[BRIDGE_MISS] {method}'
    try:
        res = fn(game, *bargs)
        res_s = res if isinstance(res, str) else json.dumps(res)
    except Exception as exc:
        return (500, json.dumps({'error': 'bridge execution failed'}),
                'application/json; charset=utf-8', f'[BRIDGE_ERR] {resolved}: {exc!r}')
    return (200, res_s, 'application/json; charset=utf-8',
            f'[BRIDGE] {resolved}({bargs}) -> {len(res_s)}B')


def _safe_resource_candidate(base_dir, rel):
    if not rel or '\x00' in rel:
        return None
    norm = rel.replace('\\', '/')
    if norm.startswith('/') or ':' in norm:
        return None
    parts = Path(norm).parts
    if not parts or '..' in parts or '.' in parts:
        return None
    root = base_dir.resolve()
    cand = (base_dir / norm).resolve()
    if not cand.is_relative_to(root):
        return None
    return cand


def find_resource_file(rel_path):
    if (not rel_path or '\x00' in rel_path or '\\' in rel_path
            or ':' in rel_path or '..' in rel_path.split('/')):
        return None
    rel_clean = rel_path.lstrip('/')
    static_root = STATIC_DATA.resolve()
    for prefix in ('exvius/data/static/', 'static/'):
        if rel_clean.startswith(prefix):
            sub = rel_clean[len(prefix):]
            if sub and '..' not in Path(sub).parts:
                cand = (STATIC_DATA / sub).resolve()
                if cand.is_file() and cand.is_relative_to(static_root):
                    return cand
    base = Path(rel_clean).name
    for d in RESOURCE_DIRS:
        if not d.is_dir():
            continue
        cand1 = _safe_resource_candidate(d, base)
        if cand1 is not None and cand1.is_file():
            return cand1
        cand2 = _safe_resource_candidate(d, rel_clean)
        if cand2 is not None and cand2.is_file():
            return cand2
    return None


def is_loopback_host(host):
    if not host:
        return False
    h = host.strip().strip('[]')
    if h.lower() == 'localhost':
        return True
    try:
        return ipaddress.ip_address(h).is_loopback
    except ValueError:
        return False


def _host_header_name(host_header):
    if not host_header:
        return None
    raw = host_header.strip()
    if not raw or any(c in raw for c in '/\\@?# '):
        return None
    try:
        parsed = urllib.parse.urlsplit('//' + raw)
        _ = parsed.port
    except ValueError:
        return None
    if parsed.path or parsed.username is not None:
        return None
    return parsed.hostname


def is_allowed_host_header(host_header, bound_host):
    name = _host_header_name(host_header)
    if not name:
        return False
    if is_loopback_host(bound_host):
        return is_loopback_host(name)
    try:
        return ipaddress.ip_address(name) == ipaddress.ip_address(bound_host.strip().strip('[]'))
    except ValueError:
        return name.lower() == str(bound_host).strip().strip('[]').lower()


def check_bridge_token(headers, expected_token):
    if not expected_token:
        return True
    supplied = headers.get('X-Exv-Bridge-Token')
    if not supplied:
        auth = headers.get('Authorization') or ''
        if auth.startswith('Bearer '):
            supplied = auth[len('Bearer '):]
    if not supplied:
        return False
    return hmac.compare_digest(supplied.encode('utf-8'), expected_token.encode('utf-8'))


def authorize_bridge_request(headers, bound_host, expected_token):
    if headers.get('Origin') is not None:
        return 403, 'cross-origin bridge requests are not allowed'
    if not is_allowed_host_header(headers.get('Host'), bound_host):
        return 403, 'invalid Host header'
    if not check_bridge_token(headers, expected_token):
        return 401, 'invalid bridge token'
    return None


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument('--host', default='127.0.0.1')
    ap.add_argument('--port', type=int, default=18080)
    ap.add_argument('--allow-non-loopback', action='store_true',
                    help='allow binding the engine to a non-loopback address')
    ap.add_argument('--bridge-token', default=os.environ.get('EXV_BRIDGE_TOKEN') or None,
                    help='required shared token for bridge requests (mandatory for non-loopback)')
    args = ap.parse_args(argv)

    try:
        host_ip = ipaddress.ip_address(args.host.strip().strip('[]'))
    except ValueError:
        host_ip = None
    if host_ip is not None and host_ip.is_unspecified:
        raise SystemExit(
            f'refusing wildcard bind {args.host!r}; pass an explicit interface IP')

    if not is_loopback_host(args.host):
        if not args.allow_non_loopback:
            raise SystemExit(
                f'refusing to bind non-loopback host {args.host!r} without --allow-non-loopback')
        if not args.bridge_token:
            raise SystemExit(
                'refusing non-loopback bind without --bridge-token or EXV_BRIDGE_TOKEN')

    stage_engine_app()
    WRITABLE_ROOT.mkdir(parents=True, exist_ok=True)
    LOG_FILE.parent.mkdir(parents=True, exist_ok=True)
    LOG_FILE.write_text('', encoding='utf-8')

    sys.path.insert(0, str(APP_DIR))
    os.environ['FFBE_DATA'] = str(WRITABLE_ROOT.resolve())
    import android_game  # noqa: E402

    print(f'[engine] starting LocalGame static={STATIC_DATA} writable={WRITABLE_ROOT}', flush=True)
    game = android_game.start(str(WRITABLE_ROOT), str(STATIC_DATA))
    print('[engine] LocalGame ready!', flush=True)

    log_lock = threading.Lock()
    req_count = [0]

    def write_log(line):
        with log_lock:
            print(line, flush=True)
            with LOG_FILE.open('a', encoding='utf-8') as f:
                f.write(line + '\n')

    class Handler(BaseHTTPRequestHandler):
        protocol_version = 'HTTP/1.1'

        def log_message(self, fmt, *a):
            pass

        def _read_body(self):
            n = int(self.headers.get('Content-Length') or 0)
            return self.rfile.read(n) if n > 0 else b''

        def _send(self, status, body, headers=None):
            if isinstance(body, str):
                body = body.encode('utf-8')
            self.send_response(status)
            sent_ct = False
            if headers:
                for k, v in headers.items():
                    kl = k.lower()
                    if kl in ('content-length', 'transfer-encoding', 'connection'):
                        continue
                    if kl == 'content-type':
                        sent_ct = True
                    self.send_header(k, str(v))
            if not sent_ct:
                self.send_header('Content-Type', 'application/octet-stream')
            self.send_header('Content-Length', str(len(body)))
            self.send_header('Connection', 'close')
            self.end_headers()
            if self.command != 'HEAD':
                self.wfile.write(body)

        def _handle(self):
            body = self._read_body()
            parsed = urllib.parse.urlsplit(self.path)
            path_only = parsed.path

            if path_only == '/__log' and self.command == 'POST':
                msg = body.decode('utf-8', errors='replace').rstrip()
                write_log(f'[DEVLOG] {msg}')
                self._send(200, b'ok', {'Content-Type': 'text/plain'})
                return

            if path_only == '/__health':
                self._send(200, b'ok', {'Content-Type': 'text/plain'})
                return

            if path_only.startswith('/__bridge/') and self.command == 'POST':
                method = path_only[len('/__bridge/'):]
                denied = authorize_bridge_request(
                    self.headers, args.host, args.bridge_token)
                if denied is not None:
                    status, msg = denied
                    write_log(f'[BRIDGE_AUTH_DENY] {method}: {msg}')
                    self._send(status, json.dumps({'error': msg}).encode('utf-8'),
                               {'Content-Type': 'application/json; charset=utf-8'})
                    return
                try:
                    payload = json.loads(body.decode('utf-8')) if body else {}
                except Exception as exc:
                    write_log(f'[BRIDGE_ERR] {method}: {exc!r}')
                    self._send(400, json.dumps({'error': 'invalid json'}).encode('utf-8'),
                               {'Content-Type': 'application/json; charset=utf-8'})
                    return
                status, text, ctype, log_line = dispatch_bridge_request(
                    android_game, game, method, payload)
                write_log(log_line)
                self._send(status, text.encode('utf-8'), {'Content-Type': ctype})
                return

            if path_only.startswith('/lapis/resource/'):
                rel = urllib.parse.unquote(path_only[len('/lapis/resource/'):])
                hit = find_resource_file(rel)
                if hit is not None:
                    data = hit.read_bytes()
                    if hit.suffix == '.dat' and b'\r\n' in data:
                        data = data.replace(b'\r\n', b'\n')
                    req_count[0] += 1
                    if req_count[0] <= 20 or 'Ver' in hit.name or 'cpk' in hit.name:
                        write_log(f'[RES] {self.command} {rel} -> {hit.name} ({len(data)} B)')
                    self._send(200, data, {'Content-Type': 'application/octet-stream'})
                    return
                write_log(f'[RES_MISS] {self.command} {rel}')

            hdrs = {k: v for k, v in self.headers.items()}
            orig_url = self.headers.get('X-Exv-Orig-URL')
            if orig_url:
                u = urllib.parse.urlsplit(orig_url)
                if u.netloc:
                    hdrs['Host'] = u.netloc
            try:
                resp = android_game.request(game, self.command, self.path, body, json.dumps(hdrs))
                req_count[0] += 1
                write_log(f'[API #{req_count[0]}] {self.command} {path_only} ({len(body)}B in) -> {resp.status} ({len(resp.body)}B out)')
                self._send(resp.status, resp.body, resp.headers)
            except Exception as exc:
                write_log(f'[API_ERR] {self.command} {self.path}: {exc!r}')
                self._send(500, repr(exc), {'Content-Type': 'text/plain'})

        def do_GET(self):
            self._handle()

        def do_HEAD(self):
            self._handle()

        def do_POST(self):
            self._handle()

    srv = ThreadingHTTPServer((args.host, args.port), Handler)
    print(f'[engine] listening on http://{args.host}:{args.port}', flush=True)
    srv.serve_forever()


if __name__ == '__main__':
    main()
