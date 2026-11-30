"""Patch empty F_SACRIFICE_MST fragment columns for event/free NV and NVA units.

Reads F_UNIT_MST.ndjson and F_NV_EX_CLASS_UP_MST.ndjson to resolve each family's
dedicated EX fragment item, fills empty `1swM3H4T` (Pure NV) / `q1PJQ3eE` (NVA) rows
in `F_SACRIFICE_MST.ndjson` and `build/out/ko_names/mst_ko/Ver510_w5JFGPh3.dat`, and
leaves every story protagonist family (empty TMR and sell=0) and already-populated
row untouched.

Usage: python -I -X utf8 build/patch_jp_sacrifice.py
"""
from __future__ import annotations

import json
import sys
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
MST_DIR = ROOT / 'build/out/jp_offline/engine/static/mst_decoded'
MST_KO_DIR = ROOT / 'build/out/ko_names/mst_ko'
RELEASE_PACK_011 = ROOT / 'build/out/release/v0.1.0/jpkr-data-011.zip'
JP_DATA_DIR = Path('D:/Downloads/ffbejpdata/ffbejpdata')
DAT_NAME = 'Ver510_w5JFGPh3.dat'
SAC_KEY = 'J2u0YBPr'
NV_TYPES = frozenset({'1', '2'})

sys.path.insert(0, str(ROOT / 'tools'))
sys.path.insert(0, str(ROOT / 'tools/upstream_ref'))
sys.path.insert(0, r'C:\Users\USER\Documents\Projects\ffbe_offline_modfix\upstream\source\server')
from ffbe_crypto import cbc_decrypt, cbc_encrypt, key16  # noqa: E402
import decode_client_data as D  # noqa: E402


def load_ex_fragments(mst_dir: Path = MST_DIR) -> dict[str, str]:
    """Map NV unitSeries (JPW8Vs40) -> fragment item ID (25xxxxxxx)."""
    ex_frag: dict[str, str] = {}
    for line in (mst_dir / 'F_NV_EX_CLASS_UP_MST.ndjson').read_text(encoding='utf-8').splitlines():
        if not line.strip():
            continue
        row = json.loads(line)
        nv_ser = str(row.get('JPW8Vs40') or '')
        if not nv_ser or nv_ser in ex_frag:
            continue
        for elem in str(row.get('KCk8u0am') or '').split(','):
            parts = elem.split(':')
            if len(parts) >= 3 and parts[0] == '20' and parts[1].startswith('25'):
                ex_frag[nv_ser] = parts[1]
                break
    return ex_frag


def compute_sacrifice_patches(mst_dir: Path = MST_DIR) -> dict[str, tuple[str, str]]:
    """Return {woghJa61: (target_col, items_csv)} for empty non-story NV/NVA rows."""
    ex_frag = load_ex_fragments(mst_dir)
    by_fam: dict[str, list[dict]] = {}
    for line in (mst_dir / 'F_UNIT_MST.ndjson').read_text(encoding='utf-8').splitlines():
        if not line.strip():
            continue
        u = json.loads(line)
        by_fam.setdefault(str(u.get('woghJa61') or ''), []).append(u)

    patches: dict[str, tuple[str, str]] = {}
    for fam, fam_units in by_fam.items():
        if any(str(u.get('9mu4boy7') or '') == '' and str(u.get('u18nfD7p') or '0') == '0' for u in fam_units):
            continue
        nva_nv = [u for u in fam_units if str(u.get('5Mgpv8hJ')) in NV_TYPES and str(u.get('k9GFaWm1')) == '1']
        pure_nv = [u for u in fam_units if str(u.get('5Mgpv8hJ')) in NV_TYPES and str(u.get('k9GFaWm1')) != '1']

        if nva_nv:
            frag = next(
                (ex_frag[str(u.get('JPW8Vs40') or u['3HriTp6B'])] for u in nva_nv
                 if str(u.get('JPW8Vs40') or u['3HriTp6B']) in ex_frag),
                None,
            )
            if frag:
                for u in fam_units:
                    uid = str(u['3HriTp6B'])
                    rar = str(u.get('9fW0TePj') or '')
                    is_nv = str(u.get('5Mgpv8hJ')) in NV_TYPES
                    if rar in ('5', '6'):
                        patches[uid] = ('q1PJQ3eE', f'20:{frag}:25,20:293000200:1')
                    elif rar == '7' and not is_nv:
                        patches[uid] = ('q1PJQ3eE', f'20:{frag}:50,20:293000200:2')
                    elif rar == '7' and is_nv:
                        patches[uid] = ('q1PJQ3eE', f'20:{frag}:50,20:293000200:4')

        for u in pure_nv:
            if str(u.get('9mu4boy7') or '') == '':
                continue
            uid = str(u['3HriTp6B'])
            nv_ser = str(u.get('JPW8Vs40') or uid)
            frag = ex_frag.get(nv_ser)
            if not frag:
                continue
            val = f'20:{frag}:50,20:293000100:1'
            for key in (str(u.get('woghJa61') or ''), uid):
                if key:
                    patches.setdefault(key, ('1swM3H4T', val))
    return patches


def _read_baseline_dat() -> bytes:
    if RELEASE_PACK_011.is_file():
        with zipfile.ZipFile(RELEASE_PACK_011) as zf:
            return zf.read(f'res/mst/{DAT_NAME}')
    jp_dat = JP_DATA_DIR / DAT_NAME
    if jp_dat.is_file():
        return jp_dat.read_bytes()
    raise FileNotFoundError(f'Missing baseline {DAT_NAME} in {RELEASE_PACK_011} and {JP_DATA_DIR}')


def main() -> None:
    patches = compute_sacrifice_patches(MST_DIR)
    ndjson_path = MST_DIR / 'F_SACRIFICE_MST.ndjson'

    base_bytes = _read_baseline_dat()
    eol = '\r\n' if b'\r\n' in base_bytes else '\n'
    base_lines = base_bytes.decode('ascii').splitlines()
    k16 = key16(SAC_KEY)
    first_dec = cbc_decrypt(k16, base_lines[0])
    pad = first_dec[-1]
    double_pad = 1 <= pad <= 16 and first_dec[-pad:] == bytes([pad]) * pad

    out_dat_lines: list[str] = []
    out_ndjson_rows: list[dict] = []
    patched_keys: list[str] = []

    for line in base_lines:
        row = D.json_record(cbc_decrypt(k16, line))
        key = str(row.get('woghJa61') or '')
        patch = patches.get(key)
        if patch and not row.get('1swM3H4T') and not row.get('q1PJQ3eE'):
            col, val = patch
            row = {**row, col: val}
            patched_keys.append(f'{key}:{col}')
            out_dat_lines.append(
                cbc_encrypt(
                    k16,
                    json.dumps(row, ensure_ascii=False, separators=(',', ':')).encode('utf-8'),
                    double_pad=double_pad,
                )
            )
        else:
            out_dat_lines.append(line)
        out_ndjson_rows.append(row)

    with open(ndjson_path, 'w', encoding='utf-8', newline='\n') as fh:
        for row in out_ndjson_rows:
            fh.write(json.dumps(row, ensure_ascii=False, separators=(',', ':')) + '\n')

    MST_KO_DIR.mkdir(parents=True, exist_ok=True)
    dat_out = MST_KO_DIR / DAT_NAME
    dat_out.write_bytes((eol.join(out_dat_lines) + eol).encode('ascii'))

    # Verify encrypted dat decrypts identically to ndjson_rows
    recheck_rows = [D.json_record(cbc_decrypt(k16, l)) for l in dat_out.read_text(encoding='ascii').splitlines()]
    assert recheck_rows == out_ndjson_rows, 'Decrypted .dat does not match .ndjson!'
    print(f'Patched {len(patched_keys)} rows in {ndjson_path.name} and {dat_out.name} (total={len(out_ndjson_rows)})')


if __name__ == '__main__':
    main()
