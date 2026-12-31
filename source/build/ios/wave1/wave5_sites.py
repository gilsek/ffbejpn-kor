"""Build 268 only. Patch checked instructions before signing the private app."""
import struct

import master267 as m

DELAY, FADE_IN, FADE_OUT = 0xcddf0c, 0xcdfad8, 0xcdfbc8
# Instruction order, not action playback order. Alim/notes have a conditional
# fade-in. Middleware starts opaque and fades the *cover* out and then in.
LOGOS = {
    'sq_logo': ((0x4e90c4, DELAY, .5, .125), (0x4e90d0, FADE_IN, 1, .1875),
                (0x4e90dc, DELAY, 2, .625), (0x4e90e8, FADE_OUT, 1, .1875)),
    'alim_logo': ((0x4e9274, DELAY, 2, .625), (0x4e9280, FADE_OUT, 1, .1875),
                  (0x4e929c, FADE_IN, 1, .1875)),
    'middleware': ((0x4e9438, FADE_OUT, 1, .1875), (0x4e9444, DELAY, 2, .625),
                   (0x4e9450, FADE_IN, 1, .1875)),
    'notes': ((0x4e95b8, DELAY, 5, .875), (0x4e95c4, FADE_OUT, 1, .1875),
              (0x4e95e0, FADE_IN, 1, .1875)),
}


def decode_fmov(word):
    if word & ~(255 << 13) != 0x1e201000:
        raise ValueError('Expected FMOV S0,#imm')
    imm = (word >> 13) & 255
    exponent = (0x7c if imm & 64 else 0x80) | ((imm >> 4) & 3)
    raw = (imm >> 7) << 31 | exponent << 23 | (imm & 15) << 19
    return struct.unpack('<f', struct.pack('<I', raw))[0]


def fmov(value):
    for imm in range(256):
        word = 0x1e201000 | imm << 13
        if decode_fmov(word) == value:
            return word
    raise ValueError('Time has no exact FMOV S0 immediate')


def tune_logos(image):
    for entries in LOGOS.values():
        for site, factory, old, new in entries:
            if struct.unpack_from('<II', image, site) != (fmov(old), m.branch(site + 4, factory, True)):
                raise ValueError(f'Unexpected 268 logo instruction at {site:x}')
            struct.pack_into('<I', image, site, fmov(new))


FIRST_ID = 0x4100
SLOTS = m.SLOTS + 0x200
STRIDE = 64
LINE_FLAG = 0x15f6a68  # RW zero-fill, after the existing 8-byte dispatch slot
# Normal BL probes tail-branch to the original callee with the original LR.
# Inline probes replay the displaced, PC-independent instruction. No relocated
# function bodies or runtime writes. W5_LINE supersedes the Wave 4 getline stub.
SITES = (
    (0x4c3d24, 0x97f2f0e1, 'call', 0x1800a8),  # after DataMstManager registration
    (0x216fc4, 0xa9be4ff4, 'inline', None),
    (0x216f70, 0xa9be4ff4, 'inline', None),
    (0x1dcac, 0xb9000909, 'inline', None),  # before changing a table version
    (0x2183f0, 0x9411a441, 'replace', 0x6814f4),
    (0x1da4a8, 0x9435adcd, 'replace', 0xf45bdc),  # string::operator=(const string&)
    (0x1d9e2c, 0x940001b0, 'line', 0x1da4ec),
    (0x1d9e90, 0x97f8c3ed, 'call', 0xae44),
    (0x1d9e94, 0x39c05fe8, 'inline', None),
    (0x1d9eac, 0x94000090, 'call', 0x1da0ec),
    (0x1d9eb0, 0xaa0003f5, 'inline', None),
    (0x75a488, 0x9400009b, 'call', 0x75a6f4),
    (0x75a48c, 0x36000060, 'cache_result', 0x75a498),
    (0x75a584, 0xd63f0100, 'virtual', None),
    (0x75a588, 0xaa0003f6, 'inline', None),
    (0x75a5f0, 0x9400010c, 'call', 0x75aa20),
    (0x75a5f4, 0x52800016, 'inline', None),
    (0x218364, 0x94114d90, 'call', 0x66b9a4),
    (0x218368, 0x94076bfe, 'call', 0x3f3360),
    (0x21836c, 0x97ffa67d, 'call', 0x201d60),
    (0x218370, 0x97ffa681, 'call', 0x201d74),
    (0x218374, 0x97ffa685, 'call', 0x201d88),
    (0x21837c, 0x17ffa688, 'jump', 0x201d9c),
    (0x2182ac, 0x52800020, 'inline', None),
    (0xb06c, 0xd10183ff, 'inline', None),
    (0xb110, 0xd65f03c0, 'return', None),
    (0x6c7df4, 0xd10643ff, 'inline', None),
)
# Count only exits before the first checkAllResourceDownload. For conditional
# exits test the original flags/register first, and dispatch only the exit edge.
HOME = (
    (0x6c7e24, 0x360001a0, 'fallthrough', 0x6c7e58),
    (0x6c7e94, 0x17fff86f, 'jump', 0x6c6050),
    (0x6c7eb0, 0x54fffbc1, 'taken', 0x6c7e28),
    (0x6c7f28, 0x17e839d3, 'jump', 0xd6674),
    (0x6c8078, 0x17ffff6c, 'jump', 0x6c7e28),
    (0x6c82d4, 0x140004dc, 'jump', 0x6c9644),
    (0x6c83b4, 0x36ffd3a8, 'taken', 0x6c7e28),
    (0x6c83c0, 0x17fffe9a, 'jump', 0x6c7e28),
    (0x6c83d8, 0xb4ffd280, 'taken', 0x6c7e28),
    (0x6c83e4, 0x17fffe91, 'jump', 0x6c7e28),
    (0x6c83fc, 0xb4ffd160, 'taken', 0x6c7e28),
    (0x6c8408, 0x17fffe88, 'jump', 0x6c7e28),
    (0x6c89e0, 0x17fffd12, 'jump', 0x6c7e28),
    (0x6c89f8, 0x17fffd0c, 'jump', 0x6c7e28),
    (0x6c8a60, 0x17fffcf2, 'jump', 0x6c7e28),
    (0x6c8a74, 0x17fffced, 'jump', 0x6c7e28),
)
ALL = SITES + HOME + ((0x2183f4, 0x37000680, 'decode_result', 0x2184c4),)


def link(kind):
    return kind in ('call', 'replace', 'line', 'virtual')


def stub(index):
    site, word, kind, target = ALL[index]
    start = SLOTS + STRIDE * index
    code = []

    def jump(dst, bl=False):
        code.append(m.branch(start + 4 * len(code), dst, bl))

    if kind == 'line':
        # ADR uses the exact byte delta under ASLR, even across 4K/16K pages.
        # IP0 is scratch at this BL. No stack, LR, argument or NZCV changes.
        delta = LINE_FLAG - start
        if not -(1 << 20) <= delta < (1 << 20) or LINE_FLAG & 3:
            raise ValueError('Invalid 268 line flag address')
        code += [0x10000010 | ((delta & 3) << 29) | (((delta >> 2) & 0x7ffff) << 5),
                 0x88dffe10,  # ldar w16, [x16]
                 0x34000010]  # cbz w16, final b getline (filled below)

    if kind in ('taken', 'fallthrough'):
        bits = 14 if word & 0x7e000000 == 0x36000000 else 19
        mask = (1 << bits) - 1
        displacement = (word >> 5) & mask
        if displacement & (1 << (bits - 1)):
            displacement -= 1 << bits
        if site + 4 * displacement != target:
            raise ValueError('Changed HomeScene edge')
        local = (word & ~(mask << 5)) | (2 << 5)
        if kind == 'fallthrough':
            code.append(local ^ 0x01000000)  # invert TBZ only
            jump(target)
            target = site + 4
        else:
            code.append(local)
            jump(site + 4)
    code += [0xd10c83ff, 0xa90007e0, 0xf9007bfe, 0xd2800000 | ((FIRST_ID + index) << 5)]
    jump(m.COMMON, True)
    code.append(0xf9407bfe)
    if kind in ('replace', 'line'):
        code.append(0xf94087f0)  # x16 = dispatcher result at a BL site
    code.append(0x910c83ff)
    if kind == 'line':
        # 0 -> original, 1 -> private NUL-terminated slice in x21,
        # 2 -> Wave 4 copied line. The original JSON stack frame is untouched.
        code += [0xb4000090, 0x36000050]
        jump(0x1d9e68)
        code.append(0xd65f03c0)
        code[2] |= (len(code) - 2) << 5
        jump(target)
    elif kind == 'replace':
        code += [0xb4000050, 0xd65f03c0]
        jump(target)
    elif kind == 'inline':
        code.append(word)
        jump(site + 4)
    elif kind == 'virtual':
        code.append(0xd61f0100)  # br x8
    elif kind == 'return':
        code.append(0xd65f03c0)
    elif kind == 'cache_result':
        code.append(0x36000040)  # tbz w0,#0,+8
        jump(site + 4)
        jump(target)
    elif kind == 'decode_result':
        code.append(0x37000040)  # tbnz w0,#0,+8
        jump(site + 4)
        jump(target)
    else:
        jump(target)
    if len(code) * 4 > STRIDE:
        raise ValueError('Oversized 268 probe')
    return struct.pack(f'<{len(code)}I', *code)


def patched_image(raw):
    image = bytearray(m.patched_image(raw, include_line=False))
    tune_logos(image)
    first = m.CAVE_FILE + SLOTS - m.CAVE
    size = len(ALL) * STRIDE
    if SLOTS + size > m.CAVE + 0x40000 or image[first:first + size] != bytes(size):
        raise ValueError('Wave 5 slots unavailable')
    if struct.unpack_from('<I', image, 0x4c3d20)[0] != m.branch(0x4c3d20, 0x216fc4, True):
        raise ValueError('Missing 268 registration')
    for i, (pc, expected, kind, target) in enumerate(ALL):
        if struct.unpack_from('<I', image, pc)[0] != expected:
            raise ValueError(f'Unexpected 268 instruction {pc:x}')
        if kind in ('call', 'replace', 'line', 'jump') and m.branch(pc, target, link(kind)) != expected:
            raise ValueError(f'Unexpected 268 branch target {pc:x}')
        code = stub(i)
        offset = first + i * STRIDE
        image[offset:offset + len(code)] = code
        struct.pack_into('<I', image, pc, m.branch(pc, SLOTS + i * STRIDE, link(kind)))
    return bytes(image)
