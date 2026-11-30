"""Checks relocate(): for real PC-relative instructions taken from libgame.so, the relocated code linked at the cave
address must reach the same targets (branch target, adrp page, adr/ldr literal address) and then continue at site+4.

usage: python -I -X utf8 build/static_patch/test_relocate.py
"""
import struct
import subprocess
import sys
import zipfile

import build_static_patch as bsp

WANT = ['adrp', 'adr', 'b', 'bl', 'b.eq', 'b.ne', 'cbz', 'cbnz', 'tbz', 'tbnz', 'ldr', 'ldrsw']


def find_samples(orig):
    found = {}
    start, end = 0x400000, 0x2600000
    for a in range(start, end, 4):
        insn = next(bsp.CS.disasm(orig[a:a + 4], a), None)
        if insn is None:
            continue
        m = insn.mnemonic
        if m in WANT and m not in found:
            if m in ('ldr', 'ldrsw') and '[' in insn.op_str:
                continue
            if m == 'ldr' and not insn.op_str.startswith(('x', 'w')):
                continue
            found[m] = insn.address
        if len(found) == len(WANT):
            break
    return found


def main():
    with zipfile.ZipFile(bsp.ORIG_SPLIT) as z:
        orig = z.read('lib/arm64-v8a/libgame.so')
    samples = find_samples(orig)
    sites = [dict(id=i + 1, va=va, handler=f't{i}', kind='attach') for i, va in enumerate(samples.values())]
    words = {s['id']: struct.unpack_from('<I', orig, s['va'])[0] for s in sites}
    blob, stubs, origs = bsp.build_cave(sites, words)
    fails = 0
    for s in sites:
        va = s['va']
        o = next(bsp.CS.disasm(orig[va:va + 4], va))
        start = origs[s['id']] - bsp.CAVE_VA
        code = list(bsp.CS.disasm(blob[start:start + 24], origs[s['id']]))
        want = o.operands[-1].imm if o.operands[-1].type == bsp.A64.ARM64_OP_IMM else None
        got = []
        for i in code[:4]:
            if i.mnemonic in ('adrp', 'adr') or i.mnemonic in ('b', 'bl') or i.mnemonic.startswith('b.') \
                    or i.mnemonic in ('cbz', 'cbnz', 'tbz', 'tbnz'):
                got.append(i.operands[-1].imm)
        text = '; '.join(f'{i.mnemonic} {i.op_str}' for i in code[:5])
        m = o.mnemonic
        if m in ('ldr', 'ldrsw', 'adr'):
            page = code[0].operands[1].imm
            lo = code[1].operands[1].mem.disp if m != 'adr' else code[1].operands[2].imm
            ok = page + lo == want
        elif m == 'adrp':
            ok = want in got
        else:
            ok = want in got
        ok = ok and (m == 'b' or (va + 4) in got)
        fails += not ok
        print(f"{'OK ' if ok else 'BAD'} {va:#x} {m} {o.op_str:28} -> {text}")
    print('samples', len(sites), 'fail', fails)
    if len(sites) < len(WANT):
        fails += 1
    sys.exit(1 if fails else 0)


if __name__ == '__main__':
    main()
