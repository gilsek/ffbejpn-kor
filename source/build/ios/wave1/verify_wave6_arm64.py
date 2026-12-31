"""Disassemble and execute the actual private Wave 6 stubs, never the game."""
import os
from pathlib import Path
import platform
import struct
import subprocess
import sys
import tempfile

import master267 as m
import wave6_sites as w
from verify_wave6_native import flags


def disassemble():
    import capstone
    cs = capstone.Cs(capstone.CS_ARCH_ARM64, capstone.CS_MODE_ARM)
    cs.detail = True
    raw = Path(os.environ['W1_MACHO']).read_bytes()
    image = w.patched_image(raw)
    count = 0
    for slide in (0, 0x1000, 0x4000, 0x12340000, 0x7fff0000):
        base = m.BASE + slide
        for i, (pc, word, kind, target, alternate) in enumerate(w.SITES):
            start = w.SLOTS + i * w.STRIDE
            call, = cs.disasm(image[pc:pc+4], base + pc)
            assert call.mnemonic == ('bl' if w.link(kind) else 'b')
            assert call.operands[0].imm == base + start
            offset = m.CAVE_FILE + start - m.CAVE
            code = w.stub(i)
            assert image[offset:offset+len(code)] == code
            ins = list(cs.disasm(code, base + start))
            assert len(ins) * 4 == len(code)
            assert [x.mnemonic for x in ins[:6]] == ['sub', 'stp', 'str', 'mov', 'bl', 'ldr']
            assert ins[0].operands[-1].imm == 0x320 and ins[3].operands[-1].imm == w.FIRST_ID + i
            assert ins[4].operands[-1].imm == base + m.COMMON
            if kind in ('step', 'guard'):
                assert ins[6].op_str == 'x16, [sp, #0x108]'
                assert ins[7].mnemonic == 'cbz' and ins[7].operands[-1].imm == ins[-3].address
                for j in ([13, 16, 19] if kind == 'step' else [10, 13]):
                    assert ins[j-2].op_str == 'x16, [sp, #0x80]'
                    assert ins[j-1].mnemonic == 'add' and ins[j-1].operands[2].imm == 0x320
                    assert ins[j].mnemonic == 'b'
                if kind == 'step':
                    assert ins[8].mnemonic == 'tbnz' and ins[8].operands[-1].imm == ins[14].address
                    assert ins[9].op_str == 'w16, #1' and ins[10].op_str == 'w16, [x19, #0x4e0]'
                    assert ins[13].operands[0].imm == base + 0x888d20
                    assert ins[16].operands[0].imm == base + 0x888d38
                else:
                    assert ins[10].operands[0].imm == base + alternate
                assert ins[-1].operands[0].imm == base + target
            else:
                assert ins[6].mnemonic == 'add' and ins[6].operands[2].imm == 0x320
                if kind == 'inline':
                    assert bytes(ins[7].bytes) == struct.pack('<I', word)
                    assert ins[7].mnemonic in ('sub', 'stp', 'mov', 'ldrsb', 'ldr', 'add', 'str')
                    assert ins[8].operands[0].imm == base + pc + 4
                elif kind == 'ret':
                    assert ins[-1].mnemonic == 'ret'
                elif kind == 'virtual':
                    assert ins[-1].mnemonic == 'br' and ins[-1].op_str == 'x8'
                else:
                    assert ins[-1].mnemonic == 'b' and ins[-1].operands[0].imm == base + target
            count += len(ins)
    print(f'CAPSTONE_W6_OK sites={len(w.SITES)} slides=5 instructions={count}')


def assembly():
    blocks = {}
    sites = {row[0] for row in w.SITES}

    def emit(pc, body):
        if pc in blocks:
            assert blocks[pc] == body.strip(), hex(pc)
        blocks[pc] = body.strip()

    def words(data):
        return '\n'.join(f'.long {v:#x}' for v, in struct.iter_unpack('<I', data))

    emit(0x1000, '''
.globl _run_w6
_run_w6:
    sub sp, sp, #0x200
    stp x29, x30, [sp, #0x180]
    stp x19, x20, [sp, #0x190]
    stp x21, x22, [sp, #0x1a0]
    stp x27, x28, [sp, #0x1b0]
    mov x28, x1
    mov x27, sp
    adrp x14, _w6_base@PAGE
    add x14, x14, _w6_base@PAGEOFF
    add x14, x14, x0
    stp xzr, xzr, [sp, #0x18]
    ldp x0, x1, [x28]
    ldr x8, [x28, #0x40]
    ldp x19, x20, [x28, #0x98]
    mov x16, #0x167a
    mov x17, #0x177b
    mov x15, #0x5a5a
    dup v0.2d, x15
    mov w15, #0xa0000000
    msr nzcv, x15
    mov w15, #0
    adr x30, Ldone
    br x14
Ldone:
    stp x0, x1, [x28]
    stp x16, x17, [x28, #0x80]
    str x15, [x28, #0x78]
    str x19, [x28, #0x98]
    mrs x9, nzcv
    stp x30, x9, [x28, #0xf0]
    mov x9, sp
    str x9, [x28, #0x100]
    str x27, [x28, #0x108]
    str q0, [x28, #0x120]
    mov sp, x27
    ldp x29, x30, [sp, #0x180]
    ldp x19, x20, [sp, #0x190]
    ldp x21, x22, [sp, #0x1a0]
    ldp x27, x28, [sp, #0x1b0]
    add sp, sp, #0x200
    ret
.globl _fake_w6_virtual
_fake_w6_virtual:
    mov w15, #4
    ret
''')
    records = []
    for i, (pc, word, kind, normal, alternate) in enumerate(w.SITES):
        slot = w.SLOTS + w.STRIDE * i
        emit(pc, f'.long {m.branch(pc, slot, w.link(kind)):#x}')
        emit(slot, words(w.stub(i)))
        paths = 4 if kind == 'step' else 2 if kind == 'guard' else 1
        records.append(f'    {{{pc:#x}, {w.FIRST_ID+i:#x}, {paths}, {int(w.link(kind))}}},')
        if normal:
            emit(normal, 'mov w15, #1\n' + ('ret' if w.link(kind) else 'b Ldone'))
        if alternate:
            emit(alternate, 'mov w15, #3\nb Ldone')
        if kind not in ('ret', 'jump') and pc+4 not in sites:
            restore = {0xa9be4ff4: 32, 0xa9bf7bfd: 16, 0xd10543ff: 0x150, 0xd10343ff: 0xd0}.get(word)
            body = f'add sp, sp, #{restore}\n' if restore else ''
            if kind == 'step':
                body += 'cbnz w15, 1f\nmov w15, #2\n1:\n'
            emit(pc + 4, body + 'b Ldone')
    original = Path(os.environ['W1_MACHO']).read_bytes()
    m.check_image(original)
    offset = m.COMMON - m.CAVE + m.CAVE_FILE
    emit(m.COMMON, words(original[offset:offset + m.DISPATCH - m.COMMON]))
    emit(m.DISPATCH, 'b _dispatch_w6')
    out = ['.text\n.p2align 14\n.globl _w6_base\n_w6_base:']
    for pc, body in sorted(blocks.items()):
        out.append(f'.org _w6_base+{pc:#x}, 0\n{body}')
    header = ['static const struct { uintptr_t pc; int id, paths, link; } sites[] = {', *records, '};']
    return '\n'.join(out) + '\n', '\n'.join(header) + '\n'


def run(mode):
    if sys.platform != 'darwin' or platform.machine() != 'arm64':
        raise SystemExit('Apple Silicon host required')
    source = Path(__file__).resolve().parent
    with tempfile.TemporaryDirectory() as temp:
        root = Path(temp)
        code, header = assembly()
        (root / 'cases.inc').write_text(header, encoding='utf-8')
        (root / 'sites.S').write_text(code, encoding='utf-8')
        subprocess.run(['xcrun', 'clang', '-arch', 'arm64', '-c', 'sites.S', '-o', 'sites.o'],
                       cwd=root, check=True)
        subprocess.run(['xcrun', 'clang++', '-std=c++17', '-Wall', '-Werror', '-O2', *flags(mode),
                        '-arch', 'arm64', '-I', root, source / 'test_wave6_arm64.cpp', 'sites.o',
                        '-o', 'probe'], cwd=root, check=True)
        subprocess.run([root / 'probe'], cwd=root, check=True, timeout=30)


if __name__ == '__main__':
    if '--disassemble' in sys.argv:
        disassemble()
    else:
        run('sanitize' if '--sanitize' in sys.argv else 'tsan' if '--tsan' in sys.argv else 'plain')
