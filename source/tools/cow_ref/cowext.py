import sys,zipfile,re,json
from pathlib import Path
sys.path.insert(0, sys.argv[1]+'/build')
import port_gl_units as p
out=Path(sys.argv[2]); rel=p._GL_RELEASE
jobs={('exvius-data-006.zip','native/common_lang/sd/resources/Ver273_resources_common.cpk'):lambda n,d:'tfa' in d,
      ('exvius-data-010.zip','native/en/sd/resources/Ver202_resources.cpk'):lambda n,d:'tfa' in d,
      ('exvius-data-006.zip','native/common_lang/sd/resources/Ver101_resources_common_pretutorial.cpk'):lambda n,d:re.search('morale|ngauge|total_score_bonus',n),
      ('exvius-data-010.zip','native/en/sd/tuto/Ver92_tuto.cpk'):lambda n,d:'tfa' in n}
for (zn,inner),w in jobs.items():
    with zipfile.ZipFile(rel/zn) as z: raw=z.read(inner)
    _,ms,_=p.read_cpk(raw,w)
    for m in ms:
        if m.get('body') is None: continue
        f=out/(m['dir'] or 'root')/m['name']; f.parent.mkdir(parents=True,exist_ok=True)
        f.write_bytes(p.crilayla_decompress(m['body']))
        print(f.relative_to(out), len(m['body']))
