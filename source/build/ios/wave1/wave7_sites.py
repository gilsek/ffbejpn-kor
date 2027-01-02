"""Pinned, pre-signing changes. The Wave 4 parser call is superseded once."""
import re
import struct
from pathlib import Path

import master267 as m
import wave5_sites as w5
import wave6_sites as w6

FIRST = 0x4300
SLOTS = m.SLOTS + 0x2000
STRIDE = 96
STRTOK = (0x680168, 0x680288, 0x680390, 0x8f5744, 0x8f575c)
SITES = ((0x888cdc, 0xb944e268, None), (0x2185c0, 0x97ff05f3, 0x1d9d8c),
         (0xbf6e4, 0x94243ec2, 0x9cf1ec),
         *((pc, m.branch(pc, 0xf47520, True), 0xf47520) for pc in STRTOK),
         (0xd536b0, 0xb94d852a, None))
# Already instrumented by the signed 269 base. Validate both the entry
# and the displaced prologue so no second trampoline is installed.
# Stage 2 (271): re-derive these stub targets from 271 ios_static_patch report.json.
INHERITED = {0x888cc4: 0x15fb4e8, 0xcc1474: 0x15fb518, 0x889e3c: 0x15fb4c4}


def timing(platform):
    header = (Path(__file__).parent / 'shared/startup_timing.h').read_text(encoding='utf8')
    vals = dict(re.findall(r'#define (START_\w+)\s+([0-9.]+)', header))
    body = header.split('startup_' + platform + '[] = {')[1].split('};')[0]
    return [(int(pc, 16), int(reg), float(vals[name]))
            for pc, reg, name in re.findall(r'\{(0x\w+), (\d), (START_\w+)\}', body)]


def stub(i):
    site, word, dest = SITES[i]
    slot = SLOTS + i * STRIDE
    code = []

    def jump(target, link=False):
        code.append(m.branch(slot + 4 * len(code), target, link))

    if site == 0xd536b0:
        # Keep the entire Darwin leaf red zone untouched. The scratch
        # pair occupies [old_sp-144, old_sp-128), NZCV is unchanged.
        code.extend((0xd10243ff, 0xa90047f0, 0x91361130, 0x885ffe0a, 0x1100054a,
                     0x8811fe0a, 0x35ffffb1, 0xa94047f0, 0x910243ff))
        jump(site + 12)
    else:
        code.extend((0xd10c83ff, 0xa90007e0, 0xf9007bfe, 0xd2800000 | ((FIRST+i) << 5)))
        jump(m.COMMON, True)
        code.extend((0xf9407bfe, 0xf94087f0))
        if dest:
            code.extend((0x910c83ff, 0xb4000050, 0xd65f03c0))
            jump(dest)
        else:
            # Just after updateAnime. Zero replays the original decrement.
            # One resumes the original success/error test. Two yields.
            code.extend((0xb4000110, 0x37000090))
            for target in (0x888d20, 0x888d38, site + 4):
                code.extend((0xf94043f0, 0x910c83ff))
                if target == site + 4:
                    code.append(word)
                jump(target)
    if len(code) * 4 > STRIDE:
        raise ValueError('Wave 7 slot exceeded')
    return struct.pack(f'<{len(code)}I', *code)


CBC_TABLES = (0x120b410, 0x1353f30, 0x14235d0, 0x1438298)
# table vtable, tail target at +0xb8, first constructor
FACTORIES = {
    'ABILITY': (0x1361e40, 0x644bcc, 0x71efc0),
    'UNIT': (0x12414c8, 0x166bcc, 0x3b8250),
    'LIMITBURST': (0x12e43c0, 0x40c01c, 0x7edefc),
    'UNIT_SERIES_LV_ACQUIRE': (0x1339660, 0x5bf724, 0x3b3c8c),
    'ABILITY_EXPLAIN': (0x121b4c8, 0x9c76c, 0x414ff4),
    'SUMALLY_REWARD': (0x12a7958, 0x302028, 0x735588),
    'SEASON_EVENT_REWARD': (0x1306170, 0x49db90, 0x1e2f3c),
}


def getter_sites(raw):
    for table in CBC_TABLES:
        for slot in (7, 8):
            pc = struct.unpack_from('<Q', raw, table + 8*slot)[0] - m.BASE
            if pc & 3 or not 0x4000 <= pc <= 0xf44628 - 12:
                raise ValueError('268 getter address')
            page, add, ret = struct.unpack_from('<III', raw, pc)
            if (page & 0x9f00001f, add & 0xffc003ff, ret) != (0x90000000, 0x91000000, 0xd65f03c0):
                raise ValueError('268 getter must be ADRP x0, ADD x0/x0, RET')
            yield pc


def patched_image(raw):
    tuple(getter_sites(raw))
    image = bytearray(w6.patched_image(raw))
    sites = timing('ios267')
    if len(sites) != 13 or [pc for pc, _, _ in sites] != [a[0] for v in w5.LOGOS.values() for a in v]:
        raise ValueError('268 logo count or order')
    for pc, reg, seconds in sites:
        struct.pack_into('<I', image, pc, w5.fmov(seconds) | reg)
    for pc, target in INHERITED.items():
        if struct.unpack_from('<I', image, pc)[0] != m.branch(pc, target):
            raise ValueError('Missing 269 bridge')
    for pc, word in ((0x888cd8, m.branch(0x888cd8, 0x887ef4, True)),
                     (0x888d30, m.branch(0x888d30, 0x216f1c, True)), (0x888d38, 0x35ffff00),
                     (0xd536ac, 0xf0004209), (0xd536b4, 0x1100054a), (0xd536b8, 0xb90d852a),
                     (0xd536bc, 0xb9000808), (0xcc1638, 0x39c05c28),
                     (0xcc1670, m.branch(0xcc1670, 0xcc1474, True)),
                     (0xcc16d8, m.branch(0xcc16d8, 0xcc1474, True)),
                     (0xd4f638, 0xf946b260), (0x1da34c, 0xf9400d08),
                     (0xbf6dc, 0x910063e8), (0xbf6e0, 0x910003e0)):
        if struct.unpack_from('<I', image, pc)[0] != word:
            raise ValueError(f'268 ABI mismatch at {pc:x}')
    size = STRIDE * len(SITES)
    off = m.CAVE_FILE + SLOTS - m.CAVE
    if (w6.SLOTS + len(w6.SITES)*w6.STRIDE > SLOTS or SLOTS + size > m.CAVE + 0x40000
            or image[off:off+size] != bytes(size)):
        raise ValueError('Wave 7 slots unavailable')
    for i, (pc, word, dest) in enumerate(SITES):
        old = m.branch(pc, m.SLOTS + 2*m.STRIDE, True) if pc == 0x2185c0 else word
        if struct.unpack_from('<I', image, pc)[0] != old or struct.unpack_from('<I', raw, pc)[0] != word:
            raise ValueError(f'Unexpected 268 site {pc:x}')
        if dest and word != m.branch(pc, dest, True):
            raise ValueError('Invalid original BL')
        code = stub(i)
        pos = off + i*STRIDE
        image[pos:pos+len(code)] = code
        struct.pack_into('<I', image, pc, m.branch(pc, SLOTS+i*STRIDE, bool(dest)))
    return bytes(image)
