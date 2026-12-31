"""Static libgame.so patch + native shim libexvkr.so (moves Frida hooks into the APK files so the app also runs
where Frida cannot hook, e.g. LDPlayer's houdini ARM->x86 translation).

Re-runnable. From the original JP 11.0.0 libgame.so (sha256 checked) it writes build/out/static_patch/:
  libgame.so, libexvkr.so, gen/ (cave.S, exvkr_sites.h, exvkr_table.c), report.json

Sources (one owner per file, so several people/workers can port hooks at once):
  sites/<script>.json   hook sites moved from build/frida/<script>.js
      [{"handler": "offline_refund_period", "symbol": "_ZN11CommonUtils14isRefundPeriodEv", "kind": "replace"},
       {"handler": "offline_gate_tap", "offset": "0x1be0594", "kind": "attach", "expect": "0x6b1a02ff"}, ...]
      handler: C function `int exvkr_h_<handler>(exvkr_ctx *c)`; unique across all files.
      symbol (libgame dynsym) or offset; expect = original instruction word (required for offset sites).
  src/*.c, src/*.S      the shim (src/exvkr.h is the API; one .c per ported script)
  datagen/*.py          `python datagen/x.py ROOT GEN` writes generated headers into gen/ (data shared with Frida)

Mechanism:
  * The PT_NOTE program header of .note.gnu.build-id becomes a new R+X PT_LOAD at VA 0x30c0000, holding the cave
    (appended to the end of the file). The RW PT_LOAD's memsz is extended to its page end for 8-byte slots.
  * Each site's instruction becomes `b stub`. The stub saves x0..x30, nzcv, fpsr, fpcr, q0..q31 into a 0x320-byte
    exvkr_ctx on the stack, resolves exvkr_dispatch once (dlopen/dlsym through libgame's own GOT), calls
    exvkr_dispatch(id, ctx), restores everything from ctx, then
      attach : runs the displaced instruction and continues at site+4 (Frida Interceptor.attach onEnter);
      replace: nonzero result -> returns to the caller with ctx's x0/q0 (Frida Interceptor.replace);
               zero -> runs the original function.
  * Every site also gets an "orig" trampoline (displaced instruction + branch back). The shim calls the original
    function through it with exvkr_call_orig(ctx, EXVKR_ORIG(handler)) — that is how onLeave hooks and
    Interceptor.replace wrappers that call the original are ported (replace kind + call_orig + post-processing).
  * PC-relative displaced instructions (adrp/adr/b/bl/b.cond/cbz/cbnz/tbz/tbnz/ldr literal) are relocated.
  * If the shim cannot be loaded, every site keeps its original behaviour.

usage:
  python -I -X utf8 build/static_patch/build_static_patch.py
  python -I -X utf8 build/static_patch/build_static_patch.py --apk IN OUT [--release-key]
        swap libgame.so and add libexvkr.so in IN, zipalign -P 16, sign (debug key, or the release keystore with
        the password only from EXVIUS_KR_KS_PASS)
"""
import argparse
import hashlib
import io
import json
import os
import re
import struct
import subprocess
import sys
import zipfile
from pathlib import Path

import capstone
from capstone import arm64_const as A64
from elftools.elf.elffile import ELFFile

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
OUT = ROOT / 'build/out/static_patch'
GEN = OUT / 'gen'
ONLY = None  # --only
STORYLAB = False  # build the jp_story_debug story-playback harness (debug-only, never in release APKs)
ORIG_SPLIT = ROOT / 'build/out/jp_offline/orig/split_config.arm64_v8a.apk'
LIBGAME_SHA256 = '54ef0fe9a5c160254654a741bd8a3791e83bac80f7ece8c806af589e8fa1184e'
NDK_BIN = Path.home() / 'AppData/Local/Android/Sdk/ndk/28.2.13676358/toolchains/llvm/prebuilt/windows-x86_64/bin'
BUILD_TOOLS = Path.home() / 'AppData/Local/Android/Sdk/build-tools/35.0.0'
DEBUG_KS = Path.home() / '.android/debug.keystore'
RELEASE_KS = Path('D:/Util/exvius-kr-release/exvius-kr-release.jks')
RELEASE_ALIAS = 'exvius-kr'

NOTE_OFFSET = 0x200
CAVE_VA = 0x30c0000
RW_END_OLD = 0x30b7f28
RW_END_NEW = 0x30b8000
SLOT_FN = 0x30b7f30
SLOT_FAIL = 0x30b7f38
GOT_DLOPEN = 0x2e11240
GOT_DLSYM = 0x2e29ce8
CTX_SIZE = 0x320

BUILTIN_PATCHES = (
    {
        'kind': 'patch',
        'name': 'equip_custom_offset_rodata',
        'file': 'build_static_patch.py',
        'va': 0x25fe698,
        'expect_words': [0x3b9aca00],
        'new_words': [0x5a995c00],
    },
    {
        'kind': 'patch',
        'name': 'equip_custom_offset_objectForKey',
        'file': 'build_static_patch.py',
        'va': 0x1d2f95c,
        'expect_words': [0x52994008, 0x72a77348],
        'new_words': [0x528b8008, 0x72ab5328],
    },
    {
        'kind': 'patch',
        'name': 'equip_custom_offset_getObject',
        'file': 'build_static_patch.py',
        'va': 0x1d2f9bc,
        'expect_words': [0x52994008, 0x72a77348],
        'new_words': [0x528b8008, 0x72ab5328],
    },
)

CS = capstone.Cs(capstone.CS_ARCH_ARM64, capstone.CS_MODE_ARM)
CS.detail = True


def run(cmd):
    print('$', ' '.join(str(c) for c in cmd)[:200], flush=True)
    subprocess.run([str(c) for c in cmd], check=True)


def sha256(data):
    return hashlib.sha256(data).hexdigest()


def load_sites(dynsym):
    """-> (hook sites, byte patches). A byte patch is
    {"kind": "patch", "name": ..., "offset": "0x..", "expect": ["0x..", ...], "words": ["0x..", ...]}"""
    sites, patches, seen = [], [dict(p) for p in BUILTIN_PATCHES], set()
    if ONLY is None or 'jp_fast_decode' in ONLY or 'jp_ui_override' in ONLY:
        # Both cocos2d::Ref constructors share this counter at 0x30aaa18.
        patches.append(dict(name='ref_id_atomic', file='build_static_patch.py',
                            va=0x218c9b4, expect_words=[0xb94a1948, 0x11000508, 0xb90a1948],
                            new_words=[b_insn(0x218c9b4, CAVE_VA), 0xd503201f, 0xd503201f]))
    for path in sorted((HERE / 'sites').glob('*.json')):
        if ONLY is not None and path.stem not in ONLY:
            continue
        if path.stem == 'jp_story_debug' and not STORYLAB:
            continue
        entries = json.loads(path.read_text(encoding='utf-8'))
        if not STORYLAB and path.stem == 'jp_qol':
            entries = [s for s in entries
                       if s.get('handler') not in ('qol_rm_result_update', 'qol_encount_result_update')]
        for s in entries:
            if s.get('kind') == 'patch':
                va = int(s['offset'], 16)
                exp, new = [int(w, 16) for w in s['expect']], [int(w, 16) for w in s['words']]
                if len(exp) != len(new) or not new or va % 4:
                    raise ValueError(f'{path.name} {s.get("name")}: patch needs equal-length expect/words')
                patches.append(dict(s, va=va, expect_words=exp, new_words=new, file=path.name))
                continue
            h = s['handler']
            if not h.isidentifier() or h in seen:
                raise ValueError(f'{path.name}: bad or duplicate handler {h!r}')
            seen.add(h)
            if s.get('kind') not in ('attach', 'replace'):
                raise ValueError(f'{path.name} {h}: kind must be attach or replace')
            if 'symbol' in s:
                if s['symbol'] not in dynsym:
                    raise ValueError(f'{path.name} {h}: symbol not in libgame dynsym: {s["symbol"]}')
                va = dynsym[s['symbol']]
            else:
                va = int(s['offset'], 16)
                if 'expect' not in s:
                    raise ValueError(f'{path.name} {h}: offset sites need "expect"')
            sites.append(dict(s, va=va, file=path.name, id=len(sites) + 1))
    patch_vas = [p['va'] + 4 * i for p in patches for i in range(len(p['new_words']))]
    if len(set(patch_vas)) != len(patch_vas):
        raise ValueError('two byte patches overlap')
    site_vas = {s['va'] for s in sites}
    for v in patch_vas:
        if v in site_vas:
            raise ValueError(f'byte patch at {v:#x} overlaps a hook site')
    return sites, patches


def relocate(word, va, label):
    """Assembly for the displaced instruction at `va`, valid at any address, ending in a branch to va+4."""
    insn = next(CS.disasm(struct.pack('<I', word), va))
    m, ops = insn.mnemonic, insn.operands
    nxt = f'site_{label}_next'
    out = [f'    // displaced: {m} {insn.op_str}']
    reg = lambda op: insn.reg_name(op.reg)
    if m in ('b', 'bl'):
        out.append(f'    {m} {ops[0].imm:#x}_abs'.replace(f'{ops[0].imm:#x}_abs', f'A_{ops[0].imm:x}'))
        if m == 'bl':
            out.append(f'    b {nxt}')
        return out, {ops[0].imm}
    if m.startswith('b.') or m in ('cbz', 'cbnz', 'tbz', 'tbnz'):
        tgt = ops[-1].imm
        if m in ('cbz', 'cbnz'):
            head = f'{m} {reg(ops[0])}, '
        elif m in ('tbz', 'tbnz'):
            head = f'{m} {reg(ops[0])}, #{ops[1].imm}, '
        else:
            head = f'{m} '
        out += [f'    {head}{label}_taken', f'    b {nxt}', f'{label}_taken:', f'    b A_{tgt:x}']
        return out, {tgt}
    if m == 'adrp':
        out += [f'    adrp {reg(ops[0])}, A_{ops[1].imm:x}', f'    b {nxt}']
        return out, {ops[1].imm}
    if m == 'adr':
        r, t = reg(ops[0]), ops[1].imm
        out += [f'    adrp {r}, A_{t:x}', f'    add {r}, {r}, :lo12:A_{t:x}', f'    b {nxt}']
        return out, {t}
    if m in ('ldr', 'ldrsw') and ops[1].type == A64.ARM64_OP_IMM:
        r, t = reg(ops[0]), ops[1].imm
        if r[0] not in 'xw':
            raise ValueError(f'{va:#x}: FP literal load needs a scratch register: {m} {insn.op_str}')
        x = 'x' + r[1:]
        out += [f'    adrp {x}, A_{t:x}', f'    {m} {r}, [{x}, :lo12:A_{t:x}]', f'    b {nxt}']
        return out, {t}
    if m == 'prfm' and ops[1].type == A64.ARM64_OP_IMM:
        return out + ['    nop', f'    b {nxt}'], set()
    if m == 'ret':
        return out + [f'    .inst {word:#010x}'], set()
    if 'pc' in insn.op_str or m in ('br', 'blr', 'braa', 'retaa', 'eret'):
        raise ValueError(f'{va:#x}: cannot displace {m} {insn.op_str}')
    return out + [f'    .inst {word:#010x}', f'    b {nxt}'], set()


def cave_source(sites, words):
    save = '\n'.join(f'    stp x{i}, x{i + 1}, [sp, #{i * 8:#x}]' for i in range(2, 30, 2))
    load = '\n'.join(f'    ldp x{i}, x{i + 1}, [sp, #{i * 8:#x}]' for i in range(2, 30, 2))
    qsave = '\n'.join(f'    stp q{i}, q{i + 1}, [x2, #{i * 16:#x}]' for i in range(0, 32, 2))
    qload = '\n'.join(f'    ldp q{i}, q{i + 1}, [x2, #{i * 16:#x}]' for i in range(0, 32, 2))
    body, absolutes = [], set()
    defsyms = dict(SLOT_FN=SLOT_FN, SLOT_FAIL=SLOT_FAIL, GOT_DLOPEN=GOT_DLOPEN, GOT_DLSYM=GOT_DLSYM)
    groups, order = {}, []
    for s in sites:
        if s['va'] not in groups:
            groups[s['va']] = []
            order.append(s['va'])
        groups[s['va']].append(s)
    for va in order:
        kinds = {s['kind'] for s in groups[va]}
        if len(kinds) != 1:
            raise ValueError(f'{va:#x}: mixed hook kinds at one address: {sorted(kinds)}')
    for va in order:
        grp = groups[va]
        primary = grp[0]
        i = primary['id']
        disp, abss = relocate(words[i], va, f'L{i}')
        absolutes |= abss
        absolutes.add(va + 4)
        handlers = ', '.join(s['handler'] for s in grp)
        body.append(f"""// {i}: {handlers} ({primary['kind']}) {primary.get('symbol') or hex(va)}
stub_{i}:
    sub sp, sp, #{CTX_SIZE:#x}
    stp x0, x1, [sp]
    str x30, [sp, #0xf0]""")
        is_multi_replace = primary['kind'] == 'replace' and len(grp) > 1
        for idx, s in enumerate(grp):
            body.append(f'    mov x0, #{s["id"]}')
            body.append('    bl hook_common')
            if is_multi_replace and idx < len(grp) - 1:
                body.append('    ldr x16, [sp, #0x108]')
                body.append(f'    cbnz x16, ret_{i}')
                body.append('    ldr x16, [sp, #0x80]')
        body.append('    ldr x30, [sp, #0xf0]')
        if primary['kind'] == 'replace':
            body.append(f"""    ldr x16, [sp, #0x108]
    add sp, sp, #{CTX_SIZE:#x}
    cbz x16, orig_{i}
    ret""")
            if is_multi_replace:
                body.append(f"""ret_{i}:
    ldr x30, [sp, #0xf0]
    add sp, sp, #{CTX_SIZE:#x}
    ret""")
        else:
            body.append(f'    add sp, sp, #{CTX_SIZE:#x}')
        body.append(f'orig_{i}:')
        body += disp
        defsyms[f'site_L{i}_next'] = va + 4
    defsyms.update({f'A_{a:x}': a for a in absolutes})
    defsyms['REF_STORE_ID'] = 0x218c9c0
    return defsyms, f"""// generated by build_static_patch.py — do not edit
    .text
    .global _start
_start:
    // Ref::Ref + 0x24 branches here with x10 = counter page. ARMv8.0
    // relaxed increment, preserving LR, NZCV and the original live registers.
    add x10, x10, #0xa18
1:  ldxr w8, [x10]
    add w8, w8, #1
    stxr w9, w8, [x10]
    cbnz w9, 1b
    mov w9, #1
    sub x10, x10, #0xa18
    b REF_STORE_ID
{chr(10).join(body)}

// x0 = hook id, sp = ctx (x0, x1, x30 already stored), x30 = return into the stub
hook_common:
{save}
    mrs x2, nzcv
    str x2, [sp, #0xf8]
    add x2, sp, #{CTX_SIZE:#x}
    str x2, [sp, #0x100]
    mrs x2, fpsr
    str x2, [sp, #0x110]
    mrs x2, fpcr
    str x2, [sp, #0x118]
    add x2, sp, #0x120
{qsave}
    str x30, [sp, #0x108]
    mov x1, sp
    bl resolve_and_call
    ldr x30, [sp, #0x108]
    mov w0, w0
    str x0, [sp, #0x108]          // dispatch result (int, zero-extended) for replace stubs
    add x2, sp, #0x120
{qload}
    ldr x2, [sp, #0x118]
    msr fpcr, x2
    ldr x2, [sp, #0x110]
    msr fpsr, x2
    ldr x2, [sp, #0xf8]
    msr nzcv, x2
{load}
    ldp x0, x1, [sp]
    ret

// x0 = id, x1 = ctx -> w0 = exvkr_dispatch(id, ctx), or 0 when the shim is unavailable
resolve_and_call:
    stp x29, x30, [sp, #-32]!
    mov x29, sp
    stp x19, x20, [sp, #16]
    mov x19, x0
    mov x20, x1
    adrp x9, SLOT_FN
    ldr x9, [x9, :lo12:SLOT_FN]
    cbnz x9, 2f
    adrp x10, SLOT_FAIL
    ldr x10, [x10, :lo12:SLOT_FAIL]
    cbnz x10, 3f
    adr x0, libname
    mov w1, #2                    // RTLD_NOW
    adrp x16, GOT_DLOPEN
    ldr x16, [x16, :lo12:GOT_DLOPEN]
    blr x16
    cbz x0, 4f
    adr x1, symname
    adrp x16, GOT_DLSYM
    ldr x16, [x16, :lo12:GOT_DLSYM]
    blr x16
    cbz x0, 4f
    mov x9, x0
    adrp x10, SLOT_FN
    str x9, [x10, :lo12:SLOT_FN]
2:
    mov w0, w19
    mov x1, x20
    blr x9
    b 5f
4:
    adrp x10, SLOT_FAIL
    mov x11, #1
    str x11, [x10, :lo12:SLOT_FAIL]
3:
    mov w0, #0
5:
    ldp x19, x20, [sp, #16]
    ldp x29, x30, [sp], #32
    ret
libname:
    .asciz "libexvkr.so"
symname:
    .asciz "exvkr_dispatch"
    .balign 4
"""


def build_cave(sites, words):
    GEN.mkdir(parents=True, exist_ok=True)
    src = GEN / 'cave.S'
    defsyms, text = cave_source(sites, words)
    src.write_text(text, encoding='utf-8')
    obj, elf, binf = GEN / 'cave.o', GEN / 'cave.elf', GEN / 'cave.bin'
    run([NDK_BIN / 'clang.exe', '--target=aarch64-linux-android21', '-c', src, '-o', obj])
    run([NDK_BIN / 'ld.lld.exe', '-static', '--no-pie', '-e', '_start', f'-Ttext={CAVE_VA:#x}',
         *[f'--defsym={k}={v:#x}' for k, v in defsyms.items()], '-o', elf, obj])
    run([NDK_BIN / 'llvm-objcopy.exe', '-O', 'binary', '-j', '.text', elf, binf])
    with open(elf, 'rb') as f:
        symtab = ELFFile(f).get_section_by_name('.symtab')
        addr = lambda n: symtab.get_symbol_by_name(n)[0]['st_value']
        primary = {}
        for s in sites:
            primary.setdefault(s['va'], s['id'])
        stubs = {s['id']: addr(f"stub_{primary[s['va']]}") for s in sites}
        origs = {s['id']: addr(f"orig_{primary[s['va']]}") for s in sites}
    return binf.read_bytes(), stubs, origs


def gen_shim_sources(sites, origs):
    h = ['// generated by build_static_patch.py — do not edit', '#pragma once']
    t = ['// generated by build_static_patch.py — do not edit', '#include "exvkr.h"', '#include "exvkr_sites.h"']
    for s in sites:
        h.append(f"#define EXVKR_ID_{s['handler']} {s['id']}")
        h.append(f"#define EXVKR_ORIG_{s['handler']} {origs[s['id']]:#x}")
        h.append(f"#define EXVKR_SITE_{s['handler']} {s['va']:#x}")
        t.append(f"int exvkr_h_{s['handler']}(exvkr_ctx *c);")
    h.append(f'#define EXVKR_SITE_COUNT {len(sites)}')
    t.append('const exvkr_handler exvkr_table[EXVKR_SITE_COUNT + 1] = {')
    t.append('  0,')
    t += [f"  exvkr_h_{s['handler']}," for s in sites]
    t.append('};')
    (GEN / 'exvkr_sites.h').write_text('\n'.join(h) + '\n', encoding='utf-8')
    (GEN / 'exvkr_table.c').write_text('\n'.join(t) + '\n', encoding='utf-8')


def run_datagen():
    """datagen/*.py ROOT GEN: generated C headers (data tables shared with the Frida scripts)."""
    import sys
    for script in sorted((HERE / 'datagen').glob('*.py')):
        run([sys.executable, '-I', '-X', 'utf8', script, ROOT, GEN])


def require_cow_carve():
    hdr = GEN / 'exvkr_cow_carve.h'
    text = hdr.read_text(encoding='utf-8') if hdr.is_file() else ''
    if '#define EXVKR_COW_CARVE 1' not in text:
        raise SystemExit(f'{hdr}: EXVKR_COW_CARVE is not 1 - datagen/cow_carve.py needs the English 9.0.0 and '
                         'JP 11.0.0 libgame.so (EXVKR_EN_LIBGAME / EXVKR_JP_LIBGAME or the standard paths)')


def build_shim():
    out = OUT / 'libexvkr.so'
    srcs = sorted((HERE / 'src').glob('*.c')) + sorted((HERE / 'src').glob('*.S'))
    if not STORYLAB:  # the story-playback harness never ships
        srcs = [s for s in srcs if s.stem != 'jp_story_debug']
    if ONLY is not None:  # shared sources (no sites/<stem>.json) + the selected scripts' src/<stem>.c, src/<stem>_*.c
        stems = {p.stem for p in (HERE / 'sites').glob('*.json')}
        owner = lambda f: next((t for t in stems if f.stem == t or f.stem.startswith(t + '_')), None)
        srcs = [f for f in srcs if owner(f) is None or owner(f) in ONLY]
    srcs.append(GEN / 'exvkr_table.c')
    cc = [NDK_BIN / 'clang.exe', '--target=aarch64-linux-android21', '-fPIC', '-O2', '-Wall', '-Werror',
          '-fvisibility=hidden', '-I', HERE / 'src', '-I', GEN]
    if STORYLAB:
        cc.append('-DEXVKR_STORY_DEBUG=1')
    # Run C cleanup handlers on unwinding through the row callbacks.
    rows = HERE / 'src' / 'jp_fast_decode_rows.c'
    if rows in srcs:
        obj = GEN / 'jp_fast_decode_rows.o'
        run([*cc, '-fexceptions', '-c', rows, '-o', obj])
        srcs[srcs.index(rows)] = obj
    run([*cc, '-shared', '-Wl,-z,max-page-size=16384', '-Wl,--build-id=sha1',
         '-Wl,-soname,libexvkr.so', '-Wl,--no-undefined', *srcs, '-llog', '-ldl', '-lm', '-o', out])
    check_shim(out)
    return out


def check_shim(shim):
    """Every handler named by sites/*.json must be defined in the shim: a missing one leaves an unresolved
    exvkr_* symbol that -shared accepts but dlopen(RTLD_NOW) rejects at runtime, silently voiding the patch."""
    text = subprocess.run([NDK_BIN / 'llvm-readelf.exe', '--dyn-syms', '-W', str(shim)],
                          capture_output=True, text=True, encoding='utf-8').stdout
    und = sorted({ln.split()[-1] for ln in text.splitlines() if ' UND ' in ln and ln.split()[-1].startswith('exvkr_')})
    if und:
        raise SystemExit(f'{shim}: unresolved symbols {" ".join(und)} - a sites/*.json handler has no '
                         'int exvkr_h_<handler>(exvkr_ctx *c) definition in src/')


def b_insn(src, dst):
    off = dst - src
    assert off % 4 == 0 and -(1 << 27) <= off < (1 << 27), hex(off)
    return 0x14000000 | ((off >> 2) & 0x3ffffff)


def patch_libgame(orig, sites, blob, stubs, patches=()):
    d = bytearray(orig)
    phoff, (phentsize, phnum) = struct.unpack_from('<Q', d, 0x20)[0], struct.unpack_from('<HH', d, 0x36)
    rw = note = None
    for i in range(phnum):
        o = phoff + i * phentsize
        p_type, p_flags, p_offset, p_vaddr, _, p_filesz, p_memsz = struct.unpack_from('<IIQQQQQ', d, o)
        if p_type == 1 and p_flags == 6:
            rw = (o, p_vaddr, p_memsz)
        if p_type == 4 and p_offset == NOTE_OFFSET:
            note = o
    assert rw and rw[1] + rw[2] == RW_END_OLD, 'unexpected RW PT_LOAD'
    assert note is not None, 'build-id PT_NOTE not found'
    struct.pack_into('<Q', d, rw[0] + 40, RW_END_NEW - rw[1])
    file_off = (len(d) + 0xffff) & ~0xffff
    assert file_off % 0x10000 == CAVE_VA % 0x10000
    struct.pack_into('<IIQQQQQQ', d, note, 1, 5, file_off, CAVE_VA, CAVE_VA, len(blob), len(blob), 0x1000)
    d += b'\0' * (file_off - len(d)) + blob
    for s in sites:
        struct.pack_into('<I', d, s['va'], b_insn(s['va'], stubs[s['id']]))
    for p in patches:
        struct.pack_into(f'<{len(p["new_words"])}I', d, p['va'], *p['new_words'])
    return bytes(d), file_off


BUNDLE = 'lib/arm64-v8a/libexviustest.js.so'


def release_bundle():
    """deploy_jp_frida.build_bundle(release=True) without the scripts in ported.txt (full builds only)."""
    if ONLY:
        raise SystemExit('--apk with a release APK needs a full build (no --only): the embedded Frida bundle '
                         'drops every ported script')
    sys.path.insert(0, str(ROOT / 'build'))
    os.environ['EXVIUS_STATIC_PATCH'] = '1'
    import deploy_jp_frida
    data = deploy_jp_frida.build_bundle(release=True).encode('utf-8')
    print('Frida bundle', deploy_jp_frida.bundle_names(release=True), len(data), 'bytes')
    return data


def load_orig(libgame=None):
    """The JP 11.0.0 original libgame.so (sha256 checked)."""
    if libgame:
        orig = Path(libgame).read_bytes()
    else:
        with zipfile.ZipFile(ORIG_SPLIT) as z:
            orig = z.read('lib/arm64-v8a/libgame.so')
    if sha256(orig) != LIBGAME_SHA256:
        raise SystemExit(f'libgame.so sha256 {sha256(orig)} is not the JP 11.0.0 original')
    return orig


# Built-in StoryLab leak patterns for release repositories, where src/jp_story_debug.c is
# excluded (C-2) and cannot be read. 'story_debug' covers the representative symbols of the
# debug harness (exvkr_story_debug_active, exvkr_h_story_debug_*, STORY_DEBUG_*); the longer
# names are listed explicitly so a future rename cannot silently slip past this guard.
STORYLAB_FORBIDDEN_PATTERNS = ('story_debug', 'storylab', 'qol_battle_result_tick',
                              'g_rm_result_timer', 'g_encount_result_timer')


def _shim_symbol_names(shim):
    """Symbol names of a compiled shim .so, via llvm-readelf (fallback llvm-nm)."""
    shim = Path(shim)
    for tool, args in ((NDK_BIN / 'llvm-readelf.exe', ['--dyn-syms', '--syms', '-W']),
                       (NDK_BIN / 'llvm-nm.exe', ['-C', '--defined-only'])):
        if not tool.is_file():
            continue
        r = subprocess.run([str(tool), *args, str(shim)], capture_output=True, text=True,
                           encoding='utf-8', errors='replace')
        if r.returncode != 0:
            continue
        names = set()
        for ln in r.stdout.splitlines():
            parts = ln.split()
            if not parts:
                continue
            name = parts[-1].split('@')[0]
            if re.fullmatch(r'[A-Za-z_.$][\w.$]*', name):
                names.add(name)
        if names:
            return names
    raise RuntimeError(f'cannot read symbol table of {shim} (llvm-readelf/llvm-nm unavailable or failed)')


def check_storylab_symbols(dynsym=None, shim=None, shim_syms=None):
    """StoryLab guard, in two parts.

    1. STORYLAB=True source check: every exvkr_sym("_Z...") literal in jp_story_debug.c must
       resolve in libgame .dynsym. The harness resolves its targets by mangled name at runtime;
       a typo (e.g. a missing 'E' in a thunk signature) fails silently as
       STORY_DEBUG_MISSING_SYMBOLS. Catch that at build time instead. When jp_story_debug.c is
       absent (release repository, C-2 excluded) this part is skipped instead of raising
       FileNotFoundError.
    2. Always-on leak check: when shim symbol names are available (a built shim .so, or
       shim_syms in tests), no symbol may match STORYLAB_FORBIDDEN_PATTERNS. The debug harness
       must never ship in a release shim, so leakage must be exactly zero to PASS.
    """
    checked = 0
    src_path = HERE / 'src/jp_story_debug.c'
    if dynsym is not None and src_path.is_file():
        src = src_path.read_text(encoding='utf-8')
        missing = []
        for m in re.finditer(r'exvkr_sym\s*\(', src):
            depth, i = 1, m.end()
            while i < len(src) and depth:
                if src[i] == '(':
                    depth += 1
                elif src[i] == ')':
                    depth -= 1
                i += 1
            arg = src[m.end():i]
            name = ''.join(re.findall(r'"((?:[^"\\]|\\.)*)"', arg))
            if not name.startswith('_Z') or name == '_Znwm':  # operator new is resolved via dlsym(RTLD_DEFAULT) first
                continue
            checked += 1
            if name not in dynsym:
                missing.append(name)
        if missing:
            raise RuntimeError('jp_story_debug.c exvkr_sym() symbols missing from libgame .dynsym: ' + ', '.join(missing))
        print(f'Storylab symbol guard: {checked} exvkr_sym() names present in .dynsym')
    elif dynsym is not None:
        print(f'Storylab symbol guard: {src_path} absent (release repository); '
              'source symbol check skipped, leak check below still applies')
    if shim_syms is None and shim is not None:
        shim_syms = _shim_symbol_names(shim)
    if shim_syms is not None:
        names = {str(s) for s in shim_syms}
        leaked = sorted(s for s in names
                        if any(p in s.lower() for p in STORYLAB_FORBIDDEN_PATTERNS))
        if leaked:
            raise RuntimeError('StoryLab symbols leaked into shim: ' + ', '.join(leaked))
        print(f'StoryLab leak guard: 0 leaked symbols ({len(names)} shim symbols checked)')
    return checked


def build_patch(orig):
    """Build the patched libgame.so and the libexvkr.so shim from the JP original -> (libgame, shim, report)."""
    elf = ELFFile(io.BytesIO(orig))
    dynsym = {s.name: s['st_value'] for s in elf.get_section_by_name('.dynsym').iter_symbols()
              if s['st_value'] and s['st_info']['type'] == 'STT_FUNC'}
    if STORYLAB:
        check_storylab_symbols(dynsym)
    sites, patches = load_sites(dynsym)
    for p in patches:
        got = list(struct.unpack_from(f'<{len(p["expect_words"])}I', orig, p['va']))
        if got != p['expect_words']:
            raise SystemExit(f"patch {p.get('name')}: {p['va']:#x} holds {[hex(w) for w in got]}")
    words = {}
    for s in sites:
        w = struct.unpack_from('<I', orig, s['va'])[0]
        if 'expect' in s and w != int(s['expect'], 16):
            raise SystemExit(f"{s['handler']}: {s['va']:#x} holds {w:#010x}, expected {s['expect']}")
        words[s['id']] = w
    blob, stubs, origs = build_cave(sites, words)
    gen_shim_sources(sites, origs)
    run_datagen()
    shim_path = build_shim()
    shim = shim_path.read_bytes()
    if not STORYLAB:  # release builds: the debug harness must not leak into the shipped shim
        check_storylab_symbols(shim=shim_path)
    require_cow_carve()
    patched, file_off = patch_libgame(orig, sites, blob, stubs, patches)
    report = dict(libgame_orig=LIBGAME_SHA256, libgame_patched=sha256(patched), libexvkr=sha256(shim),
                  cave=dict(va=hex(CAVE_VA), file_offset=hex(file_off), size=len(blob)),
                  sites=[dict(id=s['id'], handler=s['handler'], kind=s['kind'], file=s['file'], va=hex(s['va']),
                              stub=hex(stubs[s['id']]), orig=hex(origs[s['id']]),
                              displaced=next(CS.disasm(struct.pack('<I', words[s['id']]), s['va'])).mnemonic)
                         for s in sites],
                  patches=[dict(name=p.get('name'), file=p['file'], va=hex(p['va']), words=len(p['new_words']))
                           for p in patches])
    return patched, shim, report


def patch_apk_unsigned(src_apk, dst_apk, libgame=None, shim=None):
    """Rewrite src_apk into dst_apk without signing: patched libgame.so, added libexvkr.so, shrunk Frida bundle.
    libgame/shim default to a fresh build from the JP original. Returns the sha256 of the bytes actually put in
    ({"libgame": ..., "libexvkr": ...}) so callers can check the signed result."""
    if libgame is None or shim is None:
        libgame, shim, _ = build_patch(load_orig())
    dst_apk.parent.mkdir(parents=True, exist_ok=True)
    with zipfile.ZipFile(src_apk) as zin, zipfile.ZipFile(dst_apk, 'w') as zout:
        if 'lib/arm64-v8a/libgame.so' not in zin.namelist():
            raise ValueError(f'{src_apk} has no lib/arm64-v8a/libgame.so')
        for info in zin.infolist():
            if info.filename.startswith('META-INF/') or info.filename == 'stamp-cert-sha256':
                continue
            if info.filename in ('lib/arm64-v8a/libgame.so', 'lib/arm64-v8a/libexvkr.so', BUNDLE):
                continue
            zout.writestr(info, zin.read(info.filename))
        files = [('lib/arm64-v8a/libgame.so', libgame), ('lib/arm64-v8a/libexvkr.so', shim)]
        if BUNDLE in zin.namelist():
            files.append((BUNDLE, release_bundle()))
        for name, data in files:
            zout.writestr(zipfile.ZipInfo(name), data, compress_type=zipfile.ZIP_STORED)
    return dict(libgame=sha256(libgame), libexvkr=sha256(shim))


def put_into_apk(src_apk, dst_apk, libgame, shim, release_key):
    unsigned = OUT / (dst_apk.stem + '.unsigned.apk')
    aligned = OUT / (dst_apk.stem + '.aligned.apk')
    patch_apk_unsigned(src_apk, unsigned, libgame, shim)
    run([BUILD_TOOLS / 'zipalign.exe', '-f', '-P', '16', '4', unsigned, aligned])
    if release_key:
        if not os.environ.get('EXVIUS_KR_KS_PASS'):
            raise SystemExit('EXVIUS_KR_KS_PASS is not set')
        sign = ['--ks', RELEASE_KS, '--ks-key-alias', RELEASE_ALIAS, '--ks-pass', 'env:EXVIUS_KR_KS_PASS']
    else:
        sign = ['--ks', DEBUG_KS, '--ks-pass', 'pass:android', '--key-pass', 'pass:android']
    dst_apk.parent.mkdir(parents=True, exist_ok=True)
    subprocess.run([str(BUILD_TOOLS / 'apksigner.bat'), 'sign', *map(str, sign), '--out', str(dst_apk), str(aligned)],
                   check=True)
    unsigned.unlink()
    aligned.unlink()
    print('APK', dst_apk, 'release key' if release_key else 'debug key')


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('--libgame', type=Path, help='original libgame.so (default: from the original arm64 split)')
    ap.add_argument('--apk', nargs=2, type=Path, metavar=('IN', 'OUT'))
    ap.add_argument('--release-key', action='store_true')
    ap.add_argument('--only', help='comma-separated sites/<stem>.json stems to build (others and their src/ skipped)')
    ap.add_argument('--out', type=Path, help='output folder (default build/out/static_patch); use your own when '
                                             'several people build at once')
    a = ap.parse_args()
    global OUT, GEN, ONLY
    if a.out:
        OUT = a.out.resolve()
        GEN = OUT / 'gen'
    if a.only:
        ONLY = set(a.only.split(','))
    OUT.mkdir(parents=True, exist_ok=True)
    orig = load_orig(a.libgame)
    patched, shim, report = build_patch(orig)
    (OUT / 'libgame.so').write_bytes(patched)
    (OUT / 'report.json').write_text(json.dumps(report, indent=2, ensure_ascii=False), encoding='utf-8')
    print(f"sites {len(report['sites'])}, patches {len(report['patches'])}, cave {report['cave']['size']} bytes at "
          f"{CAVE_VA:#x} (file {report['cave']['file_offset']}), "
          f"libgame {report['libgame_patched'][:16]}, shim {report['libexvkr'][:16]}")
    if a.apk:
        put_into_apk(a.apk[0], a.apk[1], patched, shim, a.release_key)


if __name__ == '__main__':
    main()
