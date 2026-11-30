"""Patch slot expansion cost (F_SHOP_MST IDs 10..15) from 100 to 10 Lapis.

Updates both:
  - build/out/ko_names/mst_ko/Ver41_1ks9q4Pj.dat (PKCS#7 padded AES-CBC)
  - build/out/jp_offline/engine/static/mst_decoded/F_SHOP_MST.ndjson
and verifies decryption round-trip + PKCS#7 padding.

Usage:
    python -I -X utf8 build/patch_jp_slot_cost.py
"""
import hashlib
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'build/out/ios_engine_runtime/app'))
import decode_client_data as D  # noqa: E402
import ffbe_crypto as C  # noqa: E402

DAT_PATH = ROOT / 'build/out/ko_names/mst_ko/Ver41_1ks9q4Pj.dat'
NDJSON_PATH = ROOT / 'build/out/jp_offline/engine/static/mst_decoded/F_SHOP_MST.ndjson'
MST_KEY = 'X0FA6Ewh'
TARGET_IDS = frozenset({'10', '11', '12', '13', '14', '15'})
NEW_COST = '10'


def main():
    raw = DAT_PATH.read_bytes()
    eol = '\r\n' if b'\r\n' in raw else '\n'
    lines = raw.decode('ascii').splitlines()
    recs = D.decode(raw, MST_KEY, localized=False)[1]
    key = C.key16(MST_KEY)

    patched_indices = []
    for idx, rec in enumerate(recs):
        if rec.get('gdR2tJI9') not in TARGET_IDS:
            continue
        rec['8f7mxN3j'] = NEW_COST
        payload = json.dumps(rec, ensure_ascii=False, separators=(',', ':')).encode('utf-8')
        pad_len = 16 - (len(payload) % 16)
        enc = C.cbc_encrypt(key, payload + bytes([pad_len]) * pad_len)
        new_line = enc.decode('ascii') if isinstance(enc, bytes) else enc
        if lines[idx] != new_line:
            lines[idx] = new_line
            patched_indices.append(idx)

    new_raw = (eol.join(lines) + eol).encode('ascii')
    if new_raw != raw:
        DAT_PATH.write_bytes(new_raw)

    verify_lines = DAT_PATH.read_bytes().decode('ascii').splitlines()
    found_dat = set()
    for idx, rec in enumerate(recs):
        if rec.get('gdR2tJI9') in TARGET_IDS:
            dec = C.cbc_decrypt(key, verify_lines[idx])
            pad = dec[-1]
            assert 1 <= pad <= 16 and dec[-pad:] == bytes([pad]) * pad, f'bad PKCS#7 pad on row {idx}'
            parsed = json.loads(dec[:-pad].decode('utf-8'))
            assert parsed['8f7mxN3j'] == NEW_COST, f'unexpected cost on {parsed["gdR2tJI9"]}'
            found_dat.add(parsed['gdR2tJI9'])
    assert found_dat == TARGET_IDS, f'missing target ids in dat: {TARGET_IDS - found_dat}'

    nd_lines = NDJSON_PATH.read_text(encoding='utf-8').splitlines()
    new_nd = []
    found_nd = set()
    for line in nd_lines:
        if not line.strip():
            continue
        obj = json.loads(line)
        if obj.get('gdR2tJI9') in TARGET_IDS:
            obj['8f7mxN3j'] = NEW_COST
            found_nd.add(obj['gdR2tJI9'])
        new_nd.append(json.dumps(obj, ensure_ascii=False, separators=(',', ':')))
    assert found_nd == TARGET_IDS, f'missing target ids in ndjson: {TARGET_IDS - found_nd}'
    NDJSON_PATH.write_text('\n'.join(new_nd) + '\n', encoding='utf-8')

    print(
        f'patch_jp_slot_cost: dat_changed={len(patched_indices)} '
        f'targets={sorted(TARGET_IDS)} cost={NEW_COST} '
        f'sha256={hashlib.sha256(DAT_PATH.read_bytes()).hexdigest()[:12]}'
    )


if __name__ == '__main__':
    main()
