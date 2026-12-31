"""Checked arm64 continuations for the private 268 Wave 6 image only."""
import struct

import master267 as m
import wave5_sites as w5

FIRST_ID = 0x4200
SLOTS = m.SLOTS + 0x1000
STRIDE = 96
# (site, original word, kind, normal destination, guarded destination)
# 0x889e3c already goes through uiovr_login_next. The two manager lifecycle
# probes and the version setter also already exist in Wave 5.
SITES = (
    (0x888d34, 0x97e63d0e, 'step', 0x21816c, 0x888d20),
    (0xe089c, 0x940bc86c, 'guard', 0x3d2a4c, 0xe0880),  # includes UIHeader at e08a8
    (0xe0798, 0x94168dfe, 'guard', 0x683f90, 0xe088c),  # resume LoginScene update
    (0x889cd0, 0xa9be4ff4, 'inline', None, None),
    (0x888064, 0xa9be4ff4, 'inline', None, None),
    (0x887b50, 0xa9be4ff4, 'inline', None, None),
    (0x66b9d4, 0x97fff916, 'guard', 0x669e2c, 0x66bb24),
    (0x3f338c, 0x97fffbca, 'guard', 0x3f22b4, 0x3f34dc),
    # Each marker advances the diagnosis only after the preceding test passed.
    (0x75a7e8, 0x52800014, 'inline', None, None),  # !exists
    (0x75a750, 0x39c07fe8, 'inline', None, None),  # exists -> open
    (0x75a830, 0xf9400288, 'inline', None, None),  # opened -> header
    (0x75a870, 0x9100a3e1, 'inline', None, None),  # header -> version
    (0x75a880, 0xf9400288, 'inline', None, None),  # version -> body
    (0x75a898, 0xb90027ff, 'inline', None, None),  # body -> end marker
    (0x75a908, 0x52800034, 'inline', None, None),  # hit
    (0x75a914, 0x97f5c7fa, 'call', 0x4cc8fc, None),
    (0x75a918, 0x52800014, 'inline', None, None),  # invalid index removal result
    (0x75ac0c, 0x39c07fe8, 'inline', None, None),  # after stream close, before path destructor
    (0x4a07fc, 0x17ffffde, 'jump', 0x4a0774, None),
    (0x79bd2c, 0xa9bf7bfd, 'inline', None, None),
    (0x127f4c, 0x17ffffcb, 'jump', 0x127e78, None),
    (0x91fa78, 0x17ffffdf, 'jump', 0x91f9f4, None),
    (0x45f104, 0xa9bf7bfd, 'inline', None, None),
    (0x4a07e4, 0xd65f03c0, 'ret', None, None),
    (0x79bd4c, 0xd65f03c0, 'ret', None, None),
    (0x127f1c, 0xd65f03c0, 'ret', None, None),
    (0x91fa60, 0xd65f03c0, 'ret', None, None),
    (0x45f13c, 0xd65f03c0, 'ret', None, None),
    (0x1a740, 0xd63f0100, 'virtual', None, None),  # scene +0x560 (show)
    (0x1ad78, 0xd63f0100, 'virtual', None, None),  # scene +0x578 (hide)
    (0x45f4b4, 0x17f1e162, 'jump', 0xd7a3c, None),
    (0x6c63c0, 0xd10543ff, 'inline', None, None),
    (0x6c6930, 0xd65f03c0, 'ret', None, None),
    (0x6c7318, 0xd10343ff, 'inline', None, None),
    (0x6c7624, 0xd65f03c0, 'ret', None, None),
)


def link(kind):
    return kind in ('step', 'guard', 'call', 'virtual')


def stub(index):
    site, word, kind, normal, alternate = SITES[index]
    start = SLOTS + index * STRIDE
    code = [0xd10c83ff, 0xa90007e0, 0xf9007bfe, 0xd2800000 | ((FIRST_ID + index) << 5)]

    def branch(target, bl=False):
        code.append(m.branch(start + len(code) * 4, target, bl))

    def restore():
        # Even IP0 and NZCV are preserved at the non-call continuations.
        code.extend((0xf94043f0, 0x910c83ff))  # ldr x16,[sp,#0x80]; add sp,sp,#0x320

    branch(m.COMMON, True)
    code.append(0xf9407bfe)  # original LR
    if kind in ('step', 'guard'):
        code.append(0xf94087f0)  # x16 = handler result, register snapshot already restored
        test = len(code)
        code.append(0xb4000010)  # cbz x16,original
        if kind == 'step':
            # 1: terminal, x0 contains exact success/failure. 2: pending.
            code.append(0x370000d0)  # tbnz w16,#0,terminal (+24)
            code.extend((0x52800030, 0xb904e270))  # mov w16,1; str w16,[x19,#0x4e0]
            restore()
            branch(alternate)
            restore()
            branch(site + 4)
        else:
            restore()
            branch(alternate)
        code[test] |= (len(code) - test) << 5
        restore()
        branch(normal)
    else:
        code.append(0x910c83ff)
        if kind == 'inline':
            code.append(word)
            branch(site + 4)
        elif kind == 'virtual':
            code.append(0xd61f0100)  # br x8 with original BLR return address
        elif kind == 'ret':
            code.append(word)
        else:
            branch(normal)
    if len(code) * 4 > STRIDE:
        raise ValueError('Oversized Wave 6 stub')
    return struct.pack(f'<{len(code)}I', *code)


def patched_image(raw):
    image = bytearray(w5.patched_image(raw))
    offset = m.CAVE_FILE + SLOTS - m.CAVE
    size = STRIDE * len(SITES)
    if (w5.SLOTS + len(w5.ALL) * w5.STRIDE > SLOTS or SLOTS + size > m.CAVE + 0x40000
            or image[offset:offset + size] != bytes(size)):
        raise ValueError('Missing private Wave 6 slots')
    for i, (pc, word, kind, normal, alternate) in enumerate(SITES):
        if struct.unpack_from('<I', image, pc)[0] != word:
            raise ValueError(f'Unexpected 268 site {pc:x}')
        if normal and m.branch(pc, normal, link(kind)) != word:
            raise ValueError(f'Unexpected 268 call {pc:x}')
        if pc in (0x66b9d4, 0x3f338c):
            clear = pc - (8 if pc == 0x66b9d4 else 4)
            if (struct.unpack_from('<II', image, clear - 4) != (0xf9400288, 0xf9000688)
                    or struct.unpack_from('<I', image, pc + 4)[0] != 0xb4000000 | ((alternate-pc-4)//4 << 5)):
                raise ValueError('Missing original clear/empty edge')
        code = stub(i)
        pos = offset + i * STRIDE
        image[pos:pos + len(code)] = code
        struct.pack_into('<I', image, pc, m.branch(pc, SLOTS + i * STRIDE, link(kind)))
    return bytes(image)
