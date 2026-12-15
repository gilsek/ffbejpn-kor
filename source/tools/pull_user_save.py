#!/usr/bin/env python3
"""R2 비암호화 세이브를 campaign.json 등으로 푸는 개발자용 유틸."""
from __future__ import annotations
import argparse, gzip, io, json, os, re, shutil, subprocess, sys, tempfile
from pathlib import Path
ROOT, WORKER = Path(__file__).resolve().parent, Path(__file__).resolve().parent / 'sync_worker'
NPX = shutil.which("npx.cmd") or shutil.which("npx") or "npx"
MAX_UNCOMPRESSED = 64 * 1024 * 1024
HEX64_RE, SLOT_RE = re.compile(r'^[0-9a-f]{64}$'), re.compile(r'^[A-Za-z0-9_-]{1,64}$')
SIDECAR_RE = re.compile(r'^[A-Za-z0-9._-]{1,64}$')
RESERVED_STEMS = {'CON', 'PRN', 'AUX', 'NUL'} | {f'COM{i}' for i in range(1, 10)} | {f'LPT{i}' for i in range(1, 10)}
def _valid_sidecar_name(name):
    name = str(name)
    if not SIDECAR_RE.match(name) or '..' in name or name.endswith('.') or name.startswith('.') or name.lower() in {'bundle.json', 'campaign.json', 'bundle.bin'}: return False
    stem = name.split('.', 1)[0]
    return bool(stem) and stem.upper() not in RESERVED_STEMS
def _decompress(raw):
    if raw[:2] != b'\x1f\x8b':
        if len(raw) > MAX_UNCOMPRESSED: raise ValueError('압축 해제 크기가 64MB를 초과해 거부합니다.')
        return raw
    out = bytearray()
    with gzip.GzipFile(fileobj=io.BytesIO(raw)) as f:
        while chunk := f.read(64 * 1024):
            out.extend(chunk)
            if len(out) > MAX_UNCOMPRESSED: raise SystemExit('압축 해제 크기가 64MB를 초과해 거부합니다.')
    return bytes(out)
def _load_env():  # .env 값 절대 출력 금지, wrangler subprocess 상속용
    for p in (WORKER / '.env', ROOT.parent / '.env', Path.cwd() / '.env'):
        if p.is_file():
            for line in p.read_text(encoding='utf-8', errors='ignore').splitlines():
                if '=' in line and not line.strip().startswith('#'):
                    k, v = line.split('=', 1); os.environ.setdefault(k.strip(), v.strip().strip('"\'' ))
            return
def _toml(text, key):
    m = re.search(rf'^{re.escape(key)}\s*=\s*"([^"]+)"', text, re.M); return m.group(1) if m else ''
def _run(cmd):
    r = subprocess.run(cmd, cwd=WORKER, text=True, capture_output=True)
    if r.returncode: raise SystemExit((r.stderr or r.stdout or 'wrangler 실행 실패').strip())
    return r.stdout
def _d1(db, sql):
    d = json.loads(_run([NPX, 'wrangler', 'd1', 'execute', db, '--remote', '--json', '--command', sql]))
    return (d[0].get('results') or []) if isinstance(d, list) and d else (d.get('results') or []) if isinstance(d, dict) else []
def _dump(obj, path): path.write_text(json.dumps(obj, ensure_ascii=False, indent=2), encoding='utf-8')
def _save(raw, out):
    out.mkdir(parents=True, exist_ok=True)
    try: obj = json.loads(raw.decode('utf-8'))
    except Exception: (out / 'bundle.json').write_bytes(raw); print(f'JSON 아님, 원본 저장: {out / "bundle.json"}'); return
    _dump(obj, out / 'bundle.json')
    if isinstance(obj, dict) and isinstance(obj.get('campaign'), dict):
        _dump(obj['campaign'], out / 'campaign.json')
        for name, val in (obj.get('sidecars') or {}).items() if isinstance(obj.get('sidecars'), dict) else ():
            if _valid_sidecar_name(name): _dump(val, out / str(name))
    elif isinstance(obj, dict): _dump(obj, out / 'campaign.json')
    print(f'저장 완료: {out}')
def main(argv=None):
    p = argparse.ArgumentParser(description='sync_key_hash로 R2 세이브를 내려받아 campaign.json으로 풉니다.')
    p.add_argument('sync_key_hash', help='64자리 hex 동기화 키 해시'); p.add_argument('slot_id', nargs='?', help='슬롯 ID(미지정 시 조회)')
    p.add_argument('--out', default='pulled_save', help='출력 디렉터리(기본 pulled_save)'); a = p.parse_args(argv)
    h = a.sync_key_hash.strip().lower()
    if not HEX64_RE.match(h): p.error('sync_key_hash는 64자리 hex여야 합니다.')
    if a.slot_id and not SLOT_RE.match(a.slot_id): p.error('slot_id가 올바르지 않습니다.')
    _load_env(); toml = (WORKER / 'wrangler.toml').read_text(encoding='utf-8')
    bucket, db = _toml(toml, 'bucket_name'), _toml(toml, 'database_name')
    if not bucket or not db: raise SystemExit('wrangler.toml에 bucket_name/database_name이 없습니다.')
    where = f"sync_key_hash = '{h}'" + (f" AND slot_id = '{a.slot_id}'" if a.slot_id else '')
    rows = _d1(db, f'SELECT slot_id, r2_key FROM sync_slots WHERE {where} ORDER BY updated_at DESC')
    if not rows: raise SystemExit('해당 슬롯을 찾지 못했습니다.')
    for r in rows:
        if not SLOT_RE.match(str(r.get('slot_id') or '')): raise SystemExit('D1 slot_id 검증 실패로 중단합니다.')
    if len(rows) > 1:
        print('슬롯이 여러 개입니다. slot_id를 지정해 다시 실행하세요:'); [print(f"  {r.get('slot_id')}") for r in rows]; return 2
    slot, r2_key = str(rows[0].get('slot_id') or ''), str(rows[0].get('r2_key') or '')
    if r2_key != f'sync/{h}/{slot}.bin': raise SystemExit('r2_key 검증 실패로 중단합니다.')
    with tempfile.TemporaryDirectory() as td:
        tmp = Path(td) / 'save.bin'; _run([NPX, 'wrangler', 'r2', 'object', 'get', f'{bucket}/{r2_key}', '--remote', '--file', str(tmp)]); raw = tmp.read_bytes()
    out = Path(a.out)
    if raw.startswith(b'EXV1'):
        out.mkdir(parents=True, exist_ok=True); (out / 'bundle.bin').write_bytes(raw)
        print('구 암호화 백업(EXV1)입니다. PIN 없으면 복호화 불가합니다. 원본을 bundle.bin으로 저장했습니다.'); return 0
    _save(_decompress(raw), out); return 0
if __name__ == '__main__': sys.exit(main())
