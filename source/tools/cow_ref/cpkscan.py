import sys,zipfile,re,json
sys.path.insert(0, sys.argv[1]+'/build')
import port_gl_units as p
rel=p._GL_RELEASE; out={}
pat=re.compile(r'tfa|morale|gambit|ngage|ngauge|moralebar|mb_',re.I)
for zn in sorted(rel.glob('exvius-data-*.zip')):
    with zipfile.ZipFile(zn) as z:
        for n in z.namelist():
            if not n.endswith('.cpk'): continue
            try:
                seen=[]
                p.read_cpk(z.read(n), want=lambda a,b: seen.append((b,a)) and False)
            except Exception as ex:
                continue
            hits=[b+'/'+a for b,a in seen]
            hits=[h for h in hits if pat.search(h)]
            if hits: out[zn.name+'!'+n]=hits
json.dump(out,open(sys.argv[2],'w'),indent=1)
for k,v in out.items(): print(len(v),k)
