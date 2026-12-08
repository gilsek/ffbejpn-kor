"""Ghidra raw dump -> readable: name func_0x callees (PLT + dynsym), inline C strings for DAT_ refs.
usage: python -I postproc.py <gl_libgame.so> <raw_dir> <out_dir>
Ghidra image base is 0x100000 above ELF vaddr."""
import sys, re, subprocess
from pathlib import Path
from elftools.elf.elffile import ELFFile

so, raw, out = sys.argv[1], Path(sys.argv[2]), Path(sys.argv[3])
BASE = 0x100000
e = ELFFile(open(so, 'rb')); d = open(so, 'rb').read()
ds = e.get_section_by_name('.dynsym')
names = {}
for s in ds.iter_symbols():
    if s['st_value'] and s.name:
        names.setdefault(s['st_value'], s.name)
rp = e.get_section_by_name('.rela.plt'); plt = e.get_section_by_name('.plt')
for i, r in enumerate(rp.iter_relocations()):
    names.setdefault(plt['sh_addr'] + 0x20 + 16 * i, ds.get_symbol(r['r_info_sym']).name)
segs = [(s['p_vaddr'], s['p_filesz'], s['p_offset']) for s in e.iter_segments() if s['p_type'] == 'PT_LOAD']

def cstr(v):
    for va, sz, off in segs:
        if va <= v < va + sz:
            b = d[v - va + off:v - va + off + 200].split(b'\0')[0]
            if len(b) >= 2 and all(32 <= c < 127 or c >= 0x80 for c in b):
                try: return b.decode('utf-8')
                except UnicodeDecodeError: return None
    return None

# demangle all names once with c++filt if available (llvm/binutils); fall back to mangled
mangled = sorted({n for n in names.values() if n.startswith('_Z')})
dem = {}
try:
    p = subprocess.run(['C:/Users/USER/AppData/Local/Android/Sdk/ndk/28.2.13676358/toolchains/llvm/prebuilt/windows-x86_64/bin/llvm-cxxfilt.exe'], input='\n'.join(mangled), capture_output=True, text=True, timeout=300)
    for a, b in zip(mangled, p.stdout.splitlines()): dem[a] = b
except Exception:
    pass

def short(n):
    s = dem.get(n, n)
    return re.sub(r'\(.*', '', s) if s != n else n

out.mkdir(parents=True, exist_ok=True)
fre = re.compile(r'func_0x([0-9a-f]{8})')
dre = re.compile(r'(?:DAT|PTR|UNK|s)_([0-9a-f]{8})\b')
callre = re.compile(r'\b(_Z\w+)')
for f in sorted(raw.glob('*.c')):
    t = f.read_text(encoding='utf-8')
    t = fre.sub(lambda m: short(names.get(int(m.group(1), 16) - BASE, m.group(0))), t)
    def ds_(m):
        s = cstr(int(m.group(1), 16) - BASE)
        return f'{m.group(0)}/*"{s}"*/' if s else m.group(0)
    t = dre.sub(ds_, t)
    t = callre.sub(lambda m: short(m.group(1)), t)
    t = t.replace('std::__ndk1::basic_string<char, std::__ndk1::char_traits<char>, std::__ndk1::allocator<char>>', 'std::string')
    t = t.replace('std::__ndk1::', 'std::')
    (out / f.name).write_text(t, encoding='utf-8')
print('files', len(list(out.glob('*.c'))), 'demangled', len(dem))
