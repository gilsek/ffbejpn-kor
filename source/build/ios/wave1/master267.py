"""Four call-site probes in a disposable, exact iOS 270 Mach-O. No runtime code writes.

The module name is kept as master267 for backward compatibility with existing
267-era tooling; all offsets and hashes target the exact iOS 270 binary.
Stage 2 (271) pin: MAIN_SHA, CAVE, COMMON, DISPATCH, FREE_START and wave7_sites
INHERITED stub targets must be re-derived from the signed 271 binary and its
ios_static_patch/report.json because jp_minimap_chest adds 2 cave sites.
"""
import hashlib
from pathlib import Path
import re
import struct

MAIN_SHA = 'e5de06be28fb6ab074bcd7dfdef8d9ead3b347991104b0d7c888f64ab6a694b9'
BASE = 0x100000000
CAVE = 0x15F8000
CAVE_FILE = 0x1544000
COMMON = 0x15FB674
DISPATCH = 0x15FB7C4  # resolve_and_call, target of BL at 0x15fb718
FREE_START = 0x15FB7DC  # first byte after resolve_and_call
SLOTS = 0x15FC000  # unused, zero-filled space in the existing executable __EXVCAVE
STRIDE = 64
FIRST_ID = 0x4000
# (site RVA, original instruction, link to stub). The conditional branch must preserve LR.
SITES = ((0x2181E8, 0xD63F0100, True),    # blr x8: per-table virtual load
         (0x2181EC, 0x34000400, False),   # cbz w0, 0x21826c: original result
         (0x2185C0, 0x97FF05F3, True),    # bl 0x1d9d8c: decoded string -> parser
         (0x1D9E2C, 0x940001B0, True))    # bl 0x1da4ec: getline inside that parser


def branch(pc, target, link=False):
    delta = target - pc
    if delta % 4 or not -(1 << 27) <= delta < (1 << 27):
        raise ValueError('Invalid arm64 branch')
    return (0x94000000 if link else 0x14000000) | ((delta // 4) & 0x3ffffff)


def _stub(index):
    # The same 0x320-byte register context as 268's existing uiovr_mst_load.
    # hook_common restores x0-x29, NZCV, SIMD and FP state. Only the getline
    # replacement can return handled. All observers unconditionally fall through.
    start = SLOTS + index * STRIDE
    code = []
    if index == 3:
        # At 0x1d9e2c x19 is the parser, already dereferenced at 0x1d9db0.
        # Route other parser types straight to getline without a dispatch per row.
        # x16/x17 are scratch registers at this BL. ASLR preserves the page delta.
        pages = ((0x138E000 - (start & ~4095)) >> 12) & 0x1fffff
        code += [0xF9400270,  # ldr x16, [x19]
                 0x90000011 | ((pages & 3) << 29) | ((pages >> 2) << 5),  # adrp x17, parser vtable
                 0x91000231 | (0xE18 << 10), 0xEB11021F, 0x54000161]  # add; cmp; b.ne original
        start += 20
    code += [0xD10C83FF, 0xA90007E0, 0xF9007BFE, 0xD2800000 | ((FIRST_ID + index) << 5),
             branch(start + 16, COMMON, True), 0xF9407BFE]
    if index == 3:
        code += [0xF94087F0, 0x910C83FF, 0xB4000050, 0xD65F03C0,  # cbz x16, original; ret
                 branch(start + 40, 0x1DA4EC)]
    else:
        code.append(0x910C83FF)
        if index == 0:
            code.append(0xD61F0100)  # br x8, with LR still pointing to the original result check
        elif index == 1:
            code += [0x35000040, branch(start + 32, 0x21826C), branch(start + 36, 0x2181F0)]
        elif index == 2:
            code.append(branch(start + 28, 0x1D9D8C))
    return struct.pack('<%dI' % len(code), *code)


def check_image(raw):
    if hashlib.sha256(raw).hexdigest() != MAIN_SHA:
        raise ValueError('Expected unmodified 269 probe executable')
    if (struct.unpack_from('<I', raw, CAVE_FILE+0x3718)[0] != branch(0x15fb718, DISPATCH, True)
            or struct.unpack_from('<I', raw, CAVE_FILE+COMMON-CAVE)[0] != 0xa9010fe2
            or any(raw[CAVE_FILE+FREE_START-CAVE:CAVE_FILE+0x40000])):
        raise ValueError('Unexpected 271 common/dispatch layout')
    for site, word, _ in SITES:
        if struct.unpack_from('<I', raw, site)[0] != word:
            raise ValueError(f'Unexpected iOS 268 site {site:x}')
    start = CAVE_FILE + SLOTS - CAVE
    if raw[start:start + len(SITES) * STRIDE] != bytes(len(SITES) * STRIDE):
        raise ValueError('Probe slots already occupied')


def patched_image(raw, *, include_line=True):
    check_image(raw)
    out = bytearray(raw)
    for i, (site, word, link) in enumerate(SITES):
        if i == 3 and not include_line:
            continue  # Wave 5 handles this call, including the Wave 4 fallback.
        target = SLOTS + i * STRIDE
        stub = _stub(i)
        if len(stub) > STRIDE:
            raise ValueError('Oversized probe stub')
        offset = CAVE_FILE + target - CAVE
        out[offset:offset + len(stub)] = stub
        struct.pack_into('<I', out, site, branch(site, target, link))
    return bytes(out)


def table_names(path):
    """Resolve only simple 268 vtable name getters. Never emit arbitrary binary strings."""
    raw = Path(path).read_bytes()
    check_image(raw)
    result = {}
    # Default enabled getter (mov w0,1; ret) at +0x28. +0x30 points to the
    # master name getter, not its file identifier or any data from the table.
    for match in re.finditer(re.escape(struct.pack('<Q', BASE + 0x75A440)), raw):
        vtable = match.start() - 0x28
        if vtable % 8 or not 0x11FCE20 <= vtable < 0x1464C28:
            continue
        getter = struct.unpack_from('<Q', raw, vtable + 0x30)[0] - BASE
        if not 0x4000 <= getter < 0xF44628:
            continue
        adrp, add, ret = struct.unpack_from('<III', raw, getter)
        if (adrp & 0x9f00001f != 0x90000000 or add & 0xffc003ff != 0x91000000 or ret != 0xd65f03c0):
            continue
        pages = ((adrp >> 5) & 0x7ffff) * 4 + ((adrp >> 29) & 3)
        if pages & 0x100000:
            pages -= 0x200000
        pos = (getter & ~4095) + pages * 4096 + ((add >> 10) & 4095)
        if 0x10A1C30 <= pos < 0x1163970:
            name = raw[pos:pos + 96].split(b'\0', 1)[0]
            if re.fullmatch(rb'F_[A-Z0-9_]+', name):
                result[vtable] = name.decode('ascii')
    return result
