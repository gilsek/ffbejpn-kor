import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'build'))
from common_inputs import upstream_server  # noqa: E402

sys.path.insert(0, str(upstream_server()))
sys.path.insert(0, str(ROOT / 'tools/upstream_ref'))

from ffbe_crypto import cbc_decrypt, cbc_encrypt, key16   # noqa: E402
from decode_client_data import json_record                # noqa: E402

TOKEN, KEY = 'Fvix6V0n', 'pR2DHS6i'
TARGET = ROOT / ('build/out/ko_names/mst_ko/Ver1543_%s.dat' % TOKEN)
SWAPS = {'866': ('108529', '108515')}


def main():
    path = TARGET
    k16 = key16(KEY)
    original = [line for line in path.read_text(encoding='ascii').splitlines() if line.strip()]
    first = cbc_decrypt(k16, original[0])
    pad = first[-1]
    double_pad = 1 <= pad <= 16 and first[-pad:] == bytes([pad]) * pad
    fixed, changed, seen = [], [], set()
    for line in original:
        row = json_record(cbc_decrypt(k16, line))
        swap = SWAPS.get(str(row.get('uv60hgDW')))
        if not swap:
            fixed.append(line)
            continue
        seen.add(str(row['uv60hgDW']))
        ids = str(row.get('q4f9IdMs') or '').split(',')
        if swap[0] in ids:
            row['q4f9IdMs'] = ','.join(swap[1] if i == swap[0] else i for i in ids)
            new = cbc_encrypt(k16, json.dumps(row, ensure_ascii=False, separators=(',', ':')).encode('utf-8'),
                              double_pad=double_pad)
            if len(new) != len(line):
                raise SystemExit('row length changed for area %s' % row['uv60hgDW'])
            fixed.append(new)
            changed.append(str(row['uv60hgDW']))
        elif swap[1] in ids:
            fixed.append(line)
        else:
            raise SystemExit('area %s lists neither %s nor %s' % (row['uv60hgDW'], swap[0], swap[1]))
    if set(SWAPS) - seen:
        raise SystemExit('areas not found: %s' % sorted(set(SWAPS) - seen))
    if changed:
        bak = path.with_name(path.name + '.bak')
        if not bak.exists():
            bak.write_bytes(path.read_bytes())
        path.write_text('\n'.join(fixed) + '\n', encoding='ascii')
    for line in path.read_text(encoding='ascii').splitlines():
        row = json_record(cbc_decrypt(k16, line))
        if str(row.get('uv60hgDW')) in SWAPS:
            print('area', row['uv60hgDW'], 'packs', str(row.get('q4f9IdMs')).split(',')[0], 'maps', row.get('7DTnc2Lt'))
    print('patched' if changed else 'already patched', changed, 'rows', len(original))


if __name__ == '__main__':
    main()
