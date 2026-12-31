"""Disassemble the integrated image and run host-only ARM64 continuations."""
import os
from pathlib import Path
import re
import struct
import subprocess
import sys
import tempfile

import master267 as m
import wave7_sites as w
import verify_wave6_arm64 as v6
from verify_wave6_native import flags

HERE = Path(__file__).resolve().parent


def inspect():
    raw = Path(os.environ['W1_MACHO']).read_bytes()
    image = w.patched_image(raw)
    groups = [(i, site, w.SLOTS+i*w.STRIDE, w.stub(i), dest)
              for i, (site, _, dest) in enumerate(w.SITES)]
    for site, slot in w.INHERITED.items():
        pos = m.CAVE_FILE+slot-m.CAVE
        groups.append((None, site, slot, image[pos:pos+(36 if site == 0x889e3c else 48)], None))
    for _, pc, slot, code, dest in groups:
        assert struct.unpack_from('<I', image, pc)[0] == m.branch(pc, slot, bool(dest))
        at = m.CAVE_FILE + slot - m.CAVE
        assert image[at:at+len(code)] == code
    return image, groups


def verify_contracts(cs, raw):
    def body(pc, end):
        ins = list(cs.disasm(raw[pc:end], pc))
        assert len(ins)*4 == end-pc and ins[-1].mnemonic == 'ret'
        return ins

    def calls(ins):
        assert not any(x.mnemonic in ('b', 'br', 'blr') for x in ins)
        return [x.operands[0].imm for x in ins if x.mnemonic == 'bl']

    names = m.table_names(os.environ['W1_MACHO'])
    for name, (vt, factory, ctor) in w.FACTORIES.items():
        assert names[vt] == 'F_' + name + '_MST'
        thunk = struct.unpack_from('<Q', raw, vt+0xb8)[0] - m.BASE
        branch, = cs.disasm(raw[thunk:thunk+4], thunk)
        assert branch.mnemonic == 'b' and branch.operands[0].imm == factory
        seq = body(factory, factory + (0x44 if name == 'UNIT' else 0x2c))
        assert calls(seq) == [0xf45f6c, ctor] and 0xd537e8 not in calls(seq)
        assert seq[5].op_str == 'x19, x0' and seq[-4].op_str == 'x0, x19'
        if ctor != 0x3b8250:
            alternate = ctor == 0x3b3c8c
            assert calls(body(ctor, ctor+(36 if alternate else 32))) == [0x3b8274 if alternate else 0x3b8250]
        print(f'RETAINED {name} vt={vt:x} thunk={thunk:x} factory={factory:x} ctor={ctor:x}')
    assert calls(body(0x3b8274,0x3b82a4)) == calls(body(0x3b8250,0x3b8274)) == [0x1d9d5c]
    assert calls(body(0x1d9d5c,0x1d9d80)) == [0xd53694]
    ref = body(0xd53694,0xd536c8)
    assert not any('sp' in x.op_str for x in ref)
    assert ref[3].op_str == 'w8, #1' and ref[10].op_str == 'w8, [x0, #8]'
    assert [x.mnemonic for x in cs.disasm(raw[0xd536c8:0xd536d4],0xd536c8)] == ['stp','stp','add']
    for pc in w.getter_sites(raw):
        assert [x.mnemonic for x in body(pc,pc+12)] == ['adrp','add','ret']

    caller = list(cs.disasm(raw[0xbf6dc:0xbf6e8],0xbf6dc))
    assert [x.op_str for x in caller] == ['x8, sp, #0x18','x0, sp','#0x9cf1ec']
    sort = body(0x9cf1ec,0x9cf45c)
    assert [x.op_str for x in sort[8:11]] == ['x20, x0','x19, x8','w8, [x0, #0x17]']
    assert sort[14].op_str == 'q0, [x19]' and sort[16].op_str == 'x8, [x19, #0x10]'
    assert sort[27].op_str == '#0x6800cc'
    for start,end,sites in ((0x6800cc,0x6803c8,w.STRTOK[:3]), (0x8f5628,0x8f57e4,w.STRTOK[3:])):
        fn = body(start,end)
        assert tuple(x.address for x in fn if x.mnemonic in ('bl','b') and
                     x.operands[0].imm == 0xf47520) == sites
        assert not any(x.mnemonic == 'blr' and sites[0] < x.address < sites[-1] for x in fn)
        for i,pc in enumerate(sites):
            prev = [x for x in fn if x.address < pc and x.op_str.startswith('x0,')][-1]
            assert prev.op_str == (('x0, x9, x21, lt' if start==0x6800cc else 'x0, x22') if not i else 'x0, #0')
    branch = list(cs.disasm(raw[0x680398:0x68039c],0x680398))[0]
    assert branch.mnemonic == 'cbnz' and branch.operands[-1].imm == 0x6802a0
    off = m.CAVE_FILE + 0x15f9404 - m.CAVE
    trampoline = list(cs.disasm(raw[off:off+48],0x15f9404))
    assert trampoline[-2].op_str == 'x1, x0' and trampoline[-1].op_str == '#0x680170'
    print('W7_ABI_OK retained=7 autorelease=0 getters=8 ref_sp=0 sort=x0/x8 strtok=3+2')


def disassemble():
    import capstone as c
    cs = c.Cs(c.CS_ARCH_ARM64, c.CS_MODE_ARM)
    cs.detail = True
    image, groups = inspect()
    verify_contracts(cs, Path(os.environ['W1_MACHO']).read_bytes())
    inherited = [(pc, w.w5.SLOTS + i*w.w5.STRIDE, w.w5.stub(i), w.w5.link(kind))
                 for i, (pc, _, kind, _) in enumerate(w.w5.ALL)]
    inherited += [(pc, w.w6.SLOTS+i*w.w6.STRIDE, w.w6.stub(i), w.w6.link(kind))
                  for i, (pc, _, kind, _, _) in enumerate(w.w6.SITES)]
    inherited += [(pc, m.SLOTS+i*m.STRIDE, m._stub(i), link)
                  for i, (pc, _, link) in enumerate(m.SITES[:2])]
    total = 0
    for slide in (0, 0x1000, 0x4000, 0x12340000, 0x7fff0000):
        base = m.BASE + slide
        for pc, slot, code, link in inherited + [(pc, slot, code, bool(dest)) for _,pc,slot,code,dest in groups]:
            call, = cs.disasm(image[pc:pc+4],base+pc)
            assert call.mnemonic == ('bl' if link else 'b') and call.operands[0].imm == base+slot
            ins = list(cs.disasm(code,base+slot))
            off = m.CAVE_FILE + slot - m.CAVE
            assert len(ins)*4 == len(code) and image[off:off+len(code)] == code
            total += len(ins)
        for i, pc, slot, code, dest in groups:
            ins = list(cs.disasm(code,base+slot))
            if pc == 0xd536b0:
                assert [v.mnemonic for v in ins] == ['sub','stp','add','ldaxr','add','stlxr','cbnz','ldp','add','b']
                assert ins[0].op_str == ins[-2].op_str == 'sp, sp, #0x90'
                assert ins[1].op_str == ins[-3].op_str == 'x16, x17, [sp]'
                assert ins[2].op_str == 'x16, x9, #0xd84'
                assert ins[3].op_str == 'w10, [x16]' and ins[5].op_str == 'w17, w10, [x16]'
                assert ins[6].operands[-1].imm == ins[3].address
                assert ins[-1].operands[0].imm == base+0xd536bc
                continue
            assert ins[4].operands[0].imm == base+m.COMMON
            assert ins[0].operands[-1].imm == 0x320
            if i is None:
                assert ins[-1].operands[0].imm == base+pc+4
                continue
            assert ins[3].operands[-1].imm == w.FIRST+i and ins[6].op_str == 'x16, [sp, #0x108]'
            if dest:
                assert ins[-1].operands[0].imm == base+dest
                assert ins[8].operands[-1].imm == ins[-1].address
            else:
                assert ins[7].operands[-1].imm == ins[15].address
                assert ins[8].operands[-1].imm == ins[12].address
                assert [p.operands[0].imm-base for p in ins if p.mnemonic=='b'] == [0x888d20,0x888d38,0x888ce0]
        for pc, reg, seconds in w.timing('ios267'):
            inst, = cs.disasm(image[pc:pc+4], base+pc)
            assert inst.mnemonic == 'fmov' and inst.operands[1].fp == seconds
    print(f'CAPSTONE_W7_OK sites={len(groups)+len(inherited)} slides=5 fmov=13 instructions={total}')


def assembly():
    image, groups = inspect()
    # Reuse the synthetic host register setup and 267 context saver.
    old, _ = v6.assembly()
    fragments = re.split(r'\.org _w6_base\+(0x[0-9a-f]+), 0\n',old)
    blocks = {int(k,16):body.strip() for k,body in zip(fragments[1::2],fragments[2::2])
              if int(k,16) in (0x1000,m.COMMON,m.DISPATCH)}
    blocks[0x1000] = blocks[0x1000].replace('br x14','ldr x9, [x28, #72]\n    br x14').replace(
        'Ldone:', 'Ldone:\n    str x10, [x28, #80]\n    str x8, [x28, #64]')
    def words(code):
        return '\n'.join(f'.long {v:#x}' for v, in struct.iter_unpack('<I',code))
    data = []
    for i,site,slot,code,dest in groups:
        blocks[site] = words(image[site:site+4])
        blocks[slot] = words(code)
        ident = (0x13c if site==0x889e3c else 0x13e if site==0xcc1474 else 0x13d) if i is None else w.FIRST+i
        data.append(f'{{{site:#x}, {ident}, {int(bool(dest))}}},')
        if dest:
            blocks[dest] = 'mov w15,#1\nret'
            blocks[site+4] = 'b Ldone'
        elif site == 0xd536b0:
            blocks[site+12] = 'b Ldone'
        elif site == 0x888cdc:
            for k, target in enumerate((0x888ce0,0x888d38,0x888d20)):
                blocks[target] = f'mov w15,#{k+1}\nb Ldone'
        else:
            size = {0x889e3c:0x1d0, 0x888cc4:0x60, 0xcc1474:0x40}[site]
            blocks[site+4] = f'add sp,sp,#{size}\nmov w15,#1\nb Ldone'
    code = [fragments[0]]+[f'.org _w6_base+{pc:#x}, 0\n{body}' for pc,body in sorted(blocks.items())]
    return '\n'.join(code)+'\n', '\n'.join(data)


def run(mode):
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp)
        code, header = assembly()
        (root/'sites.S').write_text(code, encoding='utf8')
        (root/'sites.inc').write_text(header, encoding='utf8')
        subprocess.run(['clang++','-std=c++17','-O2','-Wall','-Werror',*flags(mode),
                        '-I',root,HERE/'test_wave7_arm64.cpp','sites.S','-o','probe'],cwd=root,check=True)
        subprocess.run([root/'probe'],cwd=root,check=True,timeout=90)


if __name__ == '__main__':
    if '--disassemble' in sys.argv:
        disassemble()
    else:
        run('sanitize' if '--sanitize' in sys.argv else 'tsan' if '--tsan' in sys.argv else 'plain')
