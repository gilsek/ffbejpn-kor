import hashlib, json, sys
from pathlib import Path
ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'build'))
import ko_masters as K                                   # noqa: E402
from ffbe_crypto import cbc_decrypt, cbc_encrypt, key16  # noqa: E402

TABLE = 'F_EMBED_MESSAGE_MST'
KEYS = ['<color=255:255:0><param=point></color>を消費して<br><color=255:255:0><param=item_name></color>と交換します。<br>よろしいですか？',
        '<param=point>を<br><param=item_name>と交換しました。']
OLD = ['<color=255:255:0><param=point></color>을 소비하여<br><color=255:255:0><param=item_name></color>와 교환합니다.<br>괜찮으신가요？',
       '<param=point>을(를)<br><param=item_name>와(과) 교환했습니다.']

def main():
    tr = json.loads(K.CACHE.read_text(encoding='utf-8'))
    new_text = {k: tr[k] for k in KEYS}
    token, key = K.N.masters()[TABLE]
    src = next(K.MST_KO.glob(f'Ver*_{token}.dat'))
    k16 = key16(key)
    lines = src.read_text(encoding='ascii').splitlines()
    first = cbc_decrypt(k16, lines[0]); pad = first[-1]
    double = 1 <= pad <= 16 and first[-pad:] == bytes([pad]) * pad
    rows = K.N.D.decode(src.read_bytes(), key)[1]
    assert len(rows) == len(lines), (len(rows), len(lines))
    old_to_new = {old: new_text[k] for old, k in zip(OLD, KEYS)}
    changed = 0
    for i, row in enumerate(rows):
        new = dict(row)
        for f, v in row.items():
            if isinstance(v, str) and v in old_to_new:
                new[f] = old_to_new[v]
        if new != row:
            lines[i] = cbc_encrypt(k16, json.dumps(new, ensure_ascii=False, separators=(',', ':')).encode('utf-8'), double_pad=double)
            changed += 1
    assert changed >= 1, 'no row matched'
    out = ROOT / 'build/out/ko_fix' / src.name
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text('\n'.join(lines) + '\n', encoding='ascii')
    check = K.N.D.decode(out.read_bytes(), key)[1]
    assert len(check) == len(rows)
    diff = [i for i, (a, b) in enumerate(zip(rows, check)) if a != b]
    assert len(diff) == changed
    print(TABLE, out.name, 'rows changed', changed, 'sha256', hashlib.sha256(out.read_bytes()).hexdigest(), 'size', out.stat().st_size)

if __name__ == '__main__':
    main()
