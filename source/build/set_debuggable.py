import argparse, shutil, struct, sys, zipfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import jp_offline_build as B  # noqa: E402

DEBUGGABLE = 0x0101000f


def flip(m, value):
    m = bytearray(m)
    pos, resmap, hits = 8, [], 0
    while pos < len(m):
        typ, _, size = struct.unpack_from('<HHI', m, pos)
        if typ == 0x0180:
            resmap = list(struct.unpack_from('<%dI' % ((size - 8) // 4), m, pos + 8))
        elif typ == 0x0102:
            astart, asize, acount = struct.unpack_from('<HHH', m, pos + 24)
            for k in range(acount):
                a = pos + 16 + astart + k * asize
                name = struct.unpack_from('<I', m, a + 4)[0]
                if name < len(resmap) and resmap[name] == DEBUGGABLE:
                    assert m[a + 15] == 0x12, 'boolean 아님'
                    struct.pack_into('<I', m, a + 16, 0xFFFFFFFF if value else 0)
                    hits += 1
        pos += size
    assert hits == 1, hits
    return bytes(m)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--source', type=Path, required=True)
    ap.add_argument('--out', type=Path, required=True)
    ap.add_argument('--value', choices=['true', 'false'], required=True)
    a = ap.parse_args()
    assert a.source.resolve() != a.out.resolve()
    a.out.mkdir(parents=True, exist_ok=True)
    unsigned = a.out / 'base-unsigned.apk'
    with zipfile.ZipFile(a.source / 'base.apk') as z, zipfile.ZipFile(unsigned, 'w') as w:
        for i in z.infolist():
            if i.filename.startswith('META-INF/') and i.filename.rsplit('.', 1)[-1].upper() in ('MF', 'SF', 'RSA', 'DSA', 'EC'):
                continue
            data = z.read(i.filename)
            w.writestr(i, flip(data, a.value == 'true') if i.filename == 'AndroidManifest.xml' else data)
    B.align_sign(unsigned, a.out / 'base.apk')
    same = 0
    with zipfile.ZipFile(a.source / 'base.apk') as old, zipfile.ZipFile(a.out / 'base.apk') as new:
        for n in old.namelist():
            if n == 'AndroidManifest.xml' or n.startswith('META-INF/'):
                continue
            assert old.read(n) == new.read(n), n
            same += 1
    for p in a.source.glob('split_*.apk'):
        shutil.copyfile(p, a.out / p.name)
    print('PASS: debuggable =', a.value, '| base 같은 항목', same, '| split', len(list(a.out.glob('split_*.apk'))))


if __name__ == '__main__':
    main()
