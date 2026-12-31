"""Run only new iOS 267 branch stubs on a synthetic macOS arm64 image."""
from pathlib import Path
import platform
import struct
import subprocess
import sys
import tempfile

import master267 as m


def assembly():
    # Assemble a host-only fixture with the original RVA distances. No original
    # executable, game code, dylib, save file or physical device is needed.
    parts = ['.text\n.p2align 12\n.globl _fixture_base\n_fixture_base:']

    def emit(rva, body):
        parts.append(f'.org _fixture_base+{rva:#x}, 0\n{body}')

    def words(data):
        return '\n'.join(f'.long 0x{x:08x}' for (x,) in struct.iter_unpack('<I', data))

    def site(i):
        pc, _, link = m.SITES[i]
        return f'.long {m.branch(pc, m.SLOTS + m.STRIDE * i, link):#x}'

    emit(0x1000, """
.globl _load_fixture
_load_fixture:
    stp x29, x30, [sp, #-0x20]!
    stp x19, x20, [sp, #0x10]
    mov x20, x1
    adrp x8, Lvirtual@PAGE
    add x8, x8, Lvirtual@PAGEOFF
    b Lbegin
Ldone:
    ldp x19, x20, [sp, #0x10]
    ldp x29, x30, [sp], #0x20
    ret
""")
    emit(0x1d5720, """
Lvirtual:
    stp x29, x30, [sp, #-0x10]!
    mov x0, x20
    b Lparse
""")
    emit(0x1d9d8c, """
    sub sp, sp, #0x1b0
    stp x29, x30, [sp, #0x1a0]
    stp x19, x20, [sp, #0x190]
    mov x19, x0
    mov x0, sp
    bl _new_input
Lnext:
    add x0, sp, #0x48
    add x1, sp, #0x30
    mov x2, #10
    b Lline
""")
    emit(0x1d9e2c, 'Lline:\n' + site(3) + """
    mov x1, x0
    mov x0, sp
    bl _check_input
    cbnz w0, Lnext
    mov x0, sp
    bl _delete_input
    ldp x19, x20, [sp, #0x190]
    ldp x29, x30, [sp, #0x1a0]
    add sp, sp, #0x1b0
    ret
""")
    emit(0x1da4ec, 'b _fallback')
    emit(0x2181e8, 'Lbegin:\n' + site(0) + '\n' + site(1) + '\nmov w0, #11\nb Ldone')
    emit(0x21826c, 'mov w0, #77\nb Ldone')
    emit(0x2185c0, 'Lparse:\n' + site(2) + '\nldp x29, x30, [sp], #0x10\nret')
    # Minimal substitute for the pinned game's context saver. Save the
    # arguments and live registers used by the new stubs and real C dispatcher.
    emit(m.COMMON, """
    stp x2, x3, [sp, #0x10]
    stp x8, x9, [sp, #0x40]
    str x19, [sp, #0x98]
    add x2, sp, #0x320
    str x2, [sp, #0x100]
    str x30, [sp, #0x108]
    mov x1, sp
    bl _fixture_dispatch
    ldr x30, [sp, #0x108]
    mov w0, w0
    str x0, [sp, #0x108]
    ldp x8, x9, [sp, #0x40]
    ldp x2, x3, [sp, #0x10]
    ldp x0, x1, [sp]
    ret
""")
    for i in range(len(m.SITES)):
        emit(m.SLOTS + i * m.STRIDE, words(m._stub(i)))
    return '\n'.join(parts) + '\n'


def run():
    if sys.platform != 'darwin' or platform.machine() != 'arm64':
        raise SystemExit('Requires an arm64 Mac with Xcode')
    source = Path(m.__file__).parent
    with tempfile.TemporaryDirectory() as d:
        p = Path(d)
        asm = p / 'fixture.S'
        asm.write_text(assembly())

        def call(*args):
            subprocess.run(args, cwd=p, check=True, timeout=45)

        call('xcrun', 'clang', '-arch', 'arm64', '-c', asm, '-o', 'sites.o')
        for mode in ('profile', 'fast'):
            call('xcrun', 'clang', '-Wall', '-Werror', '-O2', '-c', source / 'ios_wave4.c',
                 '-DW4_ACCELERATE=' + str(int(mode == 'fast')), '-o', 'hook.o')
            call('xcrun', 'clang++', '-Wall', '-Werror', '-O2', '-std=c++17', '-I', source,
                 source / 'test_wave4_arm64.cpp', source / 'ios_wave4_rows.cpp',
                 'hook.o', 'sites.o', '-o', 'fixture')
            call(p / 'fixture', mode)


if __name__ == '__main__':
    run()
