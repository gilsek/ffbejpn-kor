#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Step 3: Remote offline game engine HTTP server for iOS testing.

Stages the pure-Python upstream offline engine + build/engine_overlay + JP engine hooks
(reusing JP_VERSIONS / JP_PRELOAD / JP_TUTORIAL from build/jp_offline_build.py) and
exposes:
  POST /__log                 device native log collector (writes stdout & device_remote.log)
  POST /__bridge/<method>     ExvURLProtocol / C shim bridge to android_game.<method>(game, *args)
  GET/POST /lapis/resource/*  local Korean overlay & ffbejpdata CDN file server (with engine fallback)
  *                           all other game HTTP calls -> android_game.request(...)
"""
import argparse
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
import os
from pathlib import Path
import shutil
import sys
import threading
import urllib.parse
import zipfile

ROOT = Path(__file__).resolve().parents[2]
RUNTIME_DIR = ROOT / 'build/out/ios_engine_runtime'
APP_DIR = RUNTIME_DIR / 'app'
WRITABLE_ROOT = RUNTIME_DIR / 'writable/exvius'
STATIC_DATA = ROOT / 'build/out/jp_offline/engine/static'
APP_IMY = ROOT / 'build/out/gl_offline/dec/assets/chaquopy/app.imy'
UPSTREAM_SRC = ROOT.parent / 'ffbe_offline_modfix/upstream/source'
FFBEJPDATA = Path('D:/Downloads/ffbejpdata/ffbejpdata')
LOG_FILE = ROOT / 'build/out/ios_static_patch/device_remote.log'

# Resource search roots (highest priority first)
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

sys.path.insert(0, str(ROOT / 'build'))
import jp_offline_build as JPB  # noqa: E402


def stage_engine_app():
    if APP_DIR.exists():
        shutil.rmtree(APP_DIR)
    APP_DIR.mkdir(parents=True, exist_ok=True)

    # 1) Non-.pyc JSON / YAML / data assets from app.imy
    with zipfile.ZipFile(APP_IMY) as z:
        for info in z.infolist():
            if info.is_dir() or info.filename.endswith('.pyc'):
                continue
            dst = APP_DIR / info.filename
            dst.parent.mkdir(parents=True, exist_ok=True)
            dst.write_bytes(z.read(info.filename))

    # 2) Pure-Python modules from upstream source trees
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
            # Avoid pulling build/harness scripts from exvius/ if not needed; only .py modules
            if sub == 'exvius' and rel.suffix != '.py':
                continue
            dst = APP_DIR / rel
            dst.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(p, dst)

    # 3) Repo engine overlay (build/engine_overlay/) overrides everything else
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

    # 4) Patch android_game.py using jp_offline_build.py's exact JP hooks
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

    # Ensure JP version registry (gamedata.xml) exists inside STATIC_DATA
    JPB.engine_data()


def find_resource_file(rel_path):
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
        cand1 = d / base
        if cand1.is_file():
            return cand1
        cand2 = d / rel_clean
        if cand2.is_file():
            return cand2
    return None


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--host', default='127.0.0.1')
    ap.add_argument('--port', type=int, default=18080)
    args = ap.parse_args()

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
                try:
                    payload = json.loads(body.decode('utf-8')) if body else {}
                    bargs = payload.get('args', [])
                    fn = getattr(android_game, method, None)
                    if fn is None:
                        self._send(404, f'Unknown bridge method: {method}', {'Content-Type': 'text/plain'})
                        return
                    res = fn(game, *bargs)
                    res_s = res if isinstance(res, str) else json.dumps(res)
                    write_log(f'[BRIDGE] {method}({bargs}) -> {len(res_s)}B')
                    self._send(200, res_s.encode('utf-8'), {'Content-Type': 'application/json; charset=utf-8'})
                except Exception as exc:
                    write_log(f'[BRIDGE_ERR] {method}: {exc!r}')
                    self._send(500, repr(exc), {'Content-Type': 'text/plain'})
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
