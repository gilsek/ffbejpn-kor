"""Run the exact generated 267 Wave 5 branches on an arm64 Mac. No game executable."""
from pathlib import Path
import os
import platform
import struct
import subprocess
import sys
import tempfile

import master267 as m
import wave5_sites as w


def disassemble():
    """Independent host check. Capstone is not a build or runtime dependency."""
    import capstone
    cs = capstone.Cs(capstone.CS_ARCH_ARM64, capstone.CS_MODE_ARM)
    cs.detail = True
    code = w.stub(6)
    assert len(code) == w.STRIDE == 64
    slides = (0, 0x1000, 0x4000, 0x12340000, 0x7fff0000)
    for slide in slides:
        base = m.BASE + slide
        pc = base + w.SLOTS + 6 * w.STRIDE
        ins = list(cs.disasm(code, pc))
        assert [i.mnemonic for i in ins] == [
            'adr', 'ldar', 'cbz', 'sub', 'stp', 'str', 'mov', 'bl',
            'ldr', 'ldr', 'add', 'cbz', 'tbz', 'b', 'ret', 'b']
        assert ins[0].operands[1].imm == base + w.LINE_FLAG
        assert ins[0].reg_name(ins[0].operands[0].reg) == 'x16'
        assert ins[1].op_str == 'w16, [x16]' and ins[2].op_str.startswith('w16,')
        for i, target in ((2, pc + 60), (7, base + m.COMMON), (11, pc + 60),
                          (12, pc + 56), (13, base + 0x1d9e68), (15, base + 0x1da4ec)):
            assert ins[i].operands[-1].imm == target
        assert ins[3].operands[-1].imm == ins[10].operands[-1].imm == 0x320
        assert ins[6].operands[-1].imm == w.FIRST_ID + 6
        assert {i.reg_name(reg) for i in (*ins[:3], ins[-1])
                for reg in i.regs_access()[1]} == {'x16', 'w16'}
    print('CAPSTONE_W5_LINE_OK instructions=16 slots=1 slides=5 scratch=x16')


def assembly():
    blocks = {}

    def emit(pc, body):
        if pc in blocks:
            raise ValueError(hex(pc))
        blocks[pc] = body.strip()

    def words(data):
        return '\n'.join(f'.long {v:#x}' for v, in struct.iter_unpack('<I', data))

    emit(0x1000, '''
.globl _run_site
_run_site:
    sub sp, sp, #0x400
    stp x29, x30, [sp, #0x1c0]
    stp x19, x20, [sp, #0x1d0]
    stp x21, x22, [sp, #0x1e0]
    stp x27, x28, [sp, #0x1f0]
    str x25, [sp, #0x200]
    mov x27, x0
    mov x28, x1
    mov x2, sp
    bl _make_frame
    adrp x17, _fixture_base@PAGE
    add x17, x17, _fixture_base@PAGEOFF
    add x17, x17, x27
    ldp x0, x1, [x28]
    ldp x2, x3, [x28, #0x10]
    ldp x8, x9, [x28, #0x40]
    ldp x19, x20, [x28, #0x98]
    ldp x21, x22, [x28, #0xa8]
    ldr x25, [x28, #0xc8]
    ldr x15, [x28, #0xf8]
    msr nzcv, x15
    adr x30, Ldone
    br x17
Ldone:
    str x0, [x28]
    str x21, [x28, #0xa8]
    str x22, [x28, #0xb0]
    str x25, [x28, #0xc8]
    mov x0, x27
    mov x1, x28
    mov x2, sp
    bl _finish_frame
    ldp x29, x30, [sp, #0x1c0]
    ldp x19, x20, [sp, #0x1d0]
    ldp x21, x22, [sp, #0x1e0]
    ldp x27, x28, [sp, #0x1f0]
    ldr x25, [sp, #0x200]
    add sp, sp, #0x400
    ret
.globl _fake_virtual
_fake_virtual:
    mov w0, #213
    ret
''')
    for i, (pc, _, kind, _) in enumerate(w.ALL):
        emit(pc, f'.long {m.branch(pc, w.SLOTS + i * w.STRIDE, w.link(kind)):#x}')
        emit(w.SLOTS + i * w.STRIDE, words(w.stub(i)))

    for pc, add in ((0xb070, 0x60), (0x216fc8, 0x20), (0x216f74, 0x20), (0x6c7df8, 0x190)):
        emit(pc, f'add sp, sp, #{add:#x}\nb Ldone')
    for pc in (0x4c3d28, 0x1dcb0, 0x1da4ac, 0x1d9e30, 0x1d9e98, 0x1d9eb4, 0x75a58c, 0x75a5f8,
               0x2182b0, 0x201d9c, 0x6c7e28, 0x6c7e58, 0x6c6050, 0xd6674, 0x6c9644):
        emit(pc, 'b Ldone')
    for pc, _, kind, _ in w.HOME:
        if kind == 'taken':
            emit(pc + 4, 'b Ldone')
    for pc in (0x1800a8, 0x75a6f4, 0x75aa20, 0x66b9a4, 0x3f3360, 0x201d60, 0x201d74, 0x201d88):
        emit(pc, 'ret')
    emit(0x218378, 'nop')  # the synthetic caller has no post-process frame
    for pc, code in ((0x1d9e68, 77), (0x2183f8, 41), (0x2184c4, 42),
                     (0x75a490, 51), (0x75a498, 52)):
        emit(pc, f'mov w0, #{code}\nb Ldone')
    emit(0xae44, 'mov w0, #15\nret')
    emit(0x1da0ec, 'mov w0, #17\nret')
    for pc, name in ((0x6814f4, 'original_decode'), (0xf45bdc, 'original_copy'), (0x4cd004, 'decode_row')):
        emit(pc, 'b _' + name)
    # Record the unhandled edge before the synthetic getline can clobber IP0,
    # NZCV or LR. x28 holds the caller's register array in this fixture only.
    emit(0x1da4ec, '''
    mrs x16, nzcv
    stp x30, x16, [x28, #0x100]
    str x2, [x28, #0x10]
    b _original_line''')
    # A dedicated, empty 16 KiB page models the RW tail of the main image.
    # No instruction, relocation or executable probe shares this mock page.
    emit(w.LINE_FLAG & ~0x3fff, '.globl _fixture_data_page\n_fixture_data_page:\n.space 0x4000')

    # Use the pinned context saver itself, including SIMD/NZCV and result
    # handling. Only the following dispatcher tail is a synthetic host thunk.
    original = Path(os.environ['W1_MACHO']).read_bytes()
    m.check_image(original)
    offset = m.COMMON - m.CAVE + m.CAVE_FILE
    emit(m.COMMON, words(original[offset:offset + m.DISPATCH - m.COMMON]))
    emit(m.DISPATCH, 'b _fixture_dispatch')
    # Execute every logo immediate with the adjacent call replaced by RET.
    labels = []
    for group in w.LOGOS.values():
        for pc, _, _, value in group:
            labels.append(f'    bl Llogo{pc:x}\n    str s0, [x19, #{len(labels)*4}]')
            emit(pc, f'Llogo{pc:x}:\n.long {w.fmov(value):#x}\nret')
    emit(0x2000, '.globl _read_logos\n_read_logos:\n    stp x19, x30, [sp, #-16]!\n    mov x19, x0\n' +
         '\n'.join(labels) + '\n    ldp x19, x30, [sp], #16\n    ret')
    result = ['.text\n.p2align 14\n.globl _fixture_base\n_fixture_base:']
    for pc, body in sorted(blocks.items()):
        result.append(f'.org _fixture_base+{pc:#x}, 0\n{body}')
    return '\n'.join(result) + '\n'


def run(sanitize=False, tsan=False, wave6=False):
    if sys.platform != 'darwin' or platform.machine() != 'arm64':
        raise SystemExit('Requires an arm64 Mac with Xcode')
    source = Path(m.__file__).parent
    with tempfile.TemporaryDirectory() as temp:
        p = Path(temp)
        (p / 'sites.S').write_text(assembly(), encoding='utf-8')
        flags = ['-arch', 'arm64', '-Wall', '-Werror', '-O2']
        if wave6:
            flags.append('-DWAVE6=1')
        if sanitize:
            flags += ['-fsanitize=address,undefined', '-fno-omit-frame-pointer', '-fno-sanitize-recover=all']
        elif tsan:
            flags += ['-fsanitize=thread', '-fno-omit-frame-pointer']

        def call(*args):
            subprocess.run(args, check=True, cwd=p, timeout=90)
        call('xcrun', 'clang', '-arch', 'arm64', '-c', 'sites.S', '-o', 'sites.o')
        call('xcrun', 'clang', *flags, '-DWAVE5=1', '-DW4_ACCELERATE=1', '-c',
             source / 'ios_wave4.c', '-o', 'w4.o')
        call('xcrun', 'clang++', *flags, '-std=c++17', '-fobjc-arc', '-framework', 'Foundation',
             source / 'test_wave5_arm64.mm', source / 'ios_wave4_rows.cpp',
             'sites.o', 'w4.o', '-o', 'probe')
        call(p / 'probe')


if __name__ == '__main__':
    if '--disassemble' in sys.argv[1:]:
        disassemble()
    else:
        run('--sanitize' in sys.argv[1:], '--tsan' in sys.argv[1:], '--wave6' in sys.argv[1:])
