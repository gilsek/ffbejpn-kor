"""영문판 공용 UI 리소스 중 CoW 레이아웃 CSV가 참조하는 스프라이트를 build/out/cow_ref/ui/ 로 추출."""
import csv, glob, plistlib, sys, zipfile
from pathlib import Path
ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / 'build'))
import port_gl_units as p

OUT = ROOT / 'build/out/cow_ref/ui'
need = set()
for f in glob.glob(str(ROOT / 'build/out/cow_ref/res/layout/tfa/*.csv')):
    for r in csv.reader(open(f, encoding='utf8', errors='replace')):
        if len(r) > 6 and r[6].strip():
            need.add(r[6].strip())
found = {}
for zp in [p._GL_APK] + sorted(p._GL_RELEASE.glob('exvius-data-*.zip')):
    with zipfile.ZipFile(zp) as z:
        for inner in z.namelist():
            if not inner.endswith('.cpk') or not ('/resources/' in inner or inner.endswith('common.cpk')) or any(f'/{l}/' in inner for l in ('de','es','fr','id','th','zh','ko')):
                continue
            raw = z.read(inner)
            _, ms, _ = p.read_cpk(raw, lambda n, d: n.endswith('.plist') or n in need)
            bodies = {m['name']: m for m in ms if m.get('body') is not None}
            for name, m in bodies.items():
                data = p.crilayla_decompress(m['body'])
                if name.endswith('.plist'):
                    try:
                        frames = plistlib.loads(data).get('frames', {})
                    except Exception:
                        continue
                    hit = need & set(frames) - set(found)
                    png = name[:-6] + '.png'
                    if hit:
                        _, pm, _ = p.read_cpk(raw, lambda n, d, png=png, dd=m['dir']: n == png and d == dd)
                        pb = next((x for x in pm if x.get('body') is not None), None)
                        if pb is None:
                            continue
                        (OUT / 'atlas').mkdir(parents=True, exist_ok=True)
                        (OUT / 'atlas' / name).write_bytes(data)
                        (OUT / 'atlas' / png).write_bytes(p.crilayla_decompress(pb['body']))
                        for h in hit: found[h] = 'atlas/' + name
                elif name not in found:
                    (OUT / 'loose').mkdir(parents=True, exist_ok=True)
                    (OUT / 'loose' / name).write_bytes(data)
                    found[name] = 'loose/' + name
            print(zp.name, inner.split('/')[-1], len(found), flush=True)
            if need <= set(found):
                break
missing = sorted(need - set(found))
(OUT / 'index.txt').write_text('\n'.join(f'{k}\t{v}' for k, v in sorted(found.items())) + '\n#missing\n' + '\n'.join(missing), encoding='utf8')
print('found', len(found), 'missing', len(missing), missing)
