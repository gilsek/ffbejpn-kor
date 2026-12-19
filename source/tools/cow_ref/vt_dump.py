import sys, bisect
from elftools.elf.elffile import ELFFile

path = sys.argv[1] if len(sys.argv) > 1 else "build/out/static_patch/libgame.so"
f = open(path, "rb")
elf = ELFFile(f)
dynsym = elf.get_section_by_name(".dynsym")

syms = []
for s in dynsym.iter_symbols():
    if s["st_value"]:
        syms.append((s["st_value"], s["st_size"], s.name))
syms.sort()
addrs = [s[0] for s in syms]


def name_of(v):
    i = bisect.bisect_right(addrs, v) - 1
    if i >= 0:
        a, sz, n = syms[i]
        if sz and a <= v < a + sz:
            return n
        if v - a < 0x400 and n:
            return "%s+0x%x" % (n, v - a)
    return "0x%x" % v


vt_sym = None
for s in dynsym.iter_symbols():
    if s.name == "_ZTV20ReadyForMissionScene":
        vt_sym = s
if not vt_sym:
    print("no vtable symbol")
    sys.exit(1)
base = vt_sym["st_value"]
size = vt_sym["st_size"]
n = size // 8
print("vt @0x%x size=0x%x entries=%d" % (base, size, n))

rel = {}
for sec in elf.iter_sections():
    if sec.header.sh_type in ("SHT_RELA", "SHT_REL"):
        for r in sec.iter_relocations():
            off = r["r_offset"]
            if base <= off < base + size:
                rel[off] = (r["r_info_sym"], r.entry.get("r_addend", 0))

data = None
for sec in elf.iter_sections():
    if sec.header.sh_addr <= base < sec.header.sh_addr + sec.header.sh_size:
        data = sec.data()
        dbase = sec.header.sh_addr
        break

groups = []
prev = None
for i in range(n):
    off = base + i * 8
    if off in rel:
        si, add = rel[off]
        if si:
            nm = dynsym.get_symbol(si).name or "?"
        else:
            nm = name_of(add)
        kind = "REL"
    else:
        v = int.from_bytes(data[off - dbase:off - dbase + 8], "little")
        nm = name_of(v) if v > 0x1000 else "0x%x" % v
        kind = "raw"
    print("[%3d] %-14s %s" % (i, kind, nm))
