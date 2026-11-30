"""Build a compact line-level delta patch from v0.1.0 release data packs to current ko_names/mst_ko.

Compares build/out/ko_names/mst_ko/*.dat against the baseline res/mst/*.dat entries stored in
build/out/release/v0.1.0/jpkr-data-*.zip (excluding files overridden by dev_overlay/mst_ko), emits
build/engine_overlay/jp_mst_ko_patch.json, and verifies round-trip SHA-256 identity per file.

usage: python -I -X utf8 build/make_jp_mst_ko_patch.py
"""
import hashlib
import json
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
MST_KO = ROOT / 'build/out/ko_names/mst_ko'
DEV_OVERLAY_MST = ROOT / 'build/out/release/dev_overlay/mst_ko'
PACK_DIR = ROOT / 'build/out/release/v0.1.0'
OUT = ROOT / 'build/engine_overlay/jp_mst_ko_patch.json'


def load_baseline_masters(targets):
    """Read baseline res/mst/*.dat byte payloads from the v0.1.0 release packs."""
    baseline = {}
    for zpath in sorted(PACK_DIR.glob('jpkr-data-*.zip')):
        with zipfile.ZipFile(zpath) as zf:
            for name in zf.namelist():
                if not (name.startswith('res/mst/') and name.endswith('.dat')):
                    continue
                bname = name.rsplit('/', 1)[-1]
                if bname in targets:
                    baseline[bname] = zf.read(name)
    return baseline


def apply_patch_bytes(base_bytes, spec):
    """Apply a single file spec onto baseline bytes and return the reconstructed bytes."""
    lines = base_bytes.decode('ascii').splitlines()
    if len(lines) != spec['total_lines']:
        raise ValueError(f"Line count mismatch: {len(lines)} != {spec['total_lines']}")
    for idx_str, new_line in spec['lines'].items():
        lines[int(idx_str)] = new_line
    eol = spec['eol']
    return (eol.join(lines) + eol).encode('ascii')


def main():
    """Generate build/engine_overlay/jp_mst_ko_patch.json and verify round-trip SHA-256."""
    dev_overrides = {p.name for p in DEV_OVERLAY_MST.glob('*.dat')} if DEV_OVERLAY_MST.is_dir() else set()
    targets = {
        p.name: p
        for p in sorted(MST_KO.glob('*.dat'))
        if p.name not in dev_overrides
    }
    baseline = load_baseline_masters(set(targets))
    missing = sorted(set(targets) - set(baseline))
    if missing:
        raise FileNotFoundError(f'Baseline master(s) missing from {PACK_DIR}: {missing}')

    files = {}
    total_changed_lines = 0
    for bname, path in sorted(targets.items()):
        new_bytes = path.read_bytes()
        base_bytes = baseline[bname]
        if hashlib.sha256(new_bytes).digest() == hashlib.sha256(base_bytes).digest():
            continue

        new_lines = new_bytes.decode('ascii').splitlines()
        base_lines = base_bytes.decode('ascii').splitlines()
        if len(new_lines) != len(base_lines):
            raise ValueError(f'{bname}: line count changed ({len(base_lines)} -> {len(new_lines)})')

        eol = '\r\n' if b'\r\n' in new_bytes else '\n'
        diffs = {
            str(i): nl
            for i, (ol, nl) in enumerate(zip(base_lines, new_lines))
            if ol != nl
        }
        expected_sha = hashlib.sha256(new_bytes).hexdigest()
        spec = {
            'sha256': expected_sha,
            'total_lines': len(new_lines),
            'eol': eol,
            'lines': diffs,
        }
        reconstructed = apply_patch_bytes(base_bytes, spec)
        got_sha = hashlib.sha256(reconstructed).hexdigest()
        assert got_sha == expected_sha, (bname, got_sha, expected_sha)

        files[bname] = spec
        total_changed_lines += len(diffs)
        print(f'  {bname:<25}: {len(diffs):4d} / {len(new_lines):5d} lines -> {expected_sha[:12]}')

    payload_bytes = json.dumps(files, ensure_ascii=True, sort_keys=True, separators=(',', ':')).encode('utf-8')
    version = hashlib.sha256(payload_bytes).hexdigest()
    doc = {'version': version, 'files': files}
    OUT.write_text(json.dumps(doc, ensure_ascii=True, separators=(',', ':')), encoding='utf-8')
    print(f'wrote {OUT} ({OUT.stat().st_size:,d} bytes, {len(files)} files, {total_changed_lines} lines, version={version[:12]})')


if __name__ == '__main__':
    main()
