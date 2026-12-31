#!/usr/bin/env python3
# -*- coding: utf-8 -*-
import argparse
import hashlib
import json
import os
import struct
import subprocess
import sys
from pathlib import Path

import capstone
from capstone import arm64_const as A64
from elftools.elf.elffile import ELFFile

ROOT = Path(__file__).resolve().parents[2]
SP_DIR = ROOT / 'build/static_patch'
SITES_DIR = SP_DIR / 'sites'
OUT = ROOT / 'build/out/ios_static_patch'
GEN = OUT / 'gen'
ADDR_MAP_JSON = ROOT / 'build/ios/ios_addr_map.json'
def _resolve_read_input(rel: str) -> Path:
    cand = ROOT / rel
    if cand.exists():
        return cand
    try:
        common = subprocess.check_output(
            ['git', 'rev-parse', '--git-common-dir'], cwd=ROOT, text=True, stderr=subprocess.DEVNULL
        ).strip()
        common_root = (ROOT / common).resolve().parent
        alt = common_root / rel
        if alt.exists():
            return alt
    except Exception:
        pass
    return cand


ORIG_IOS_BIN = _resolve_read_input('build/ios_probe/ipa_extract/Payload/FF EXVIUS.app/FF EXVIUS')
NDK_BIN = Path.home() / 'AppData/Local/Android/Sdk/ndk/28.2.13676358/toolchains/llvm/prebuilt/windows-x86_64/bin'

IBASE = 0x100000000
INLINE_CAVE_VA = 0x1011f1800
INLINE_CAVE_FILE_OFF = 0x11f1800
INLINE_CAVE_MAX_SIZE = 0x1011f4000 - INLINE_CAVE_VA
EXVCAVE_VA = 0x1015f8000
EXVCAVE_FILE_OFF = 0x1544000
EXVCAVE_SIZE = 0x40000
EXVCAVE_MAX_LIMIT = 0x6a08000
EXVCAVE_NSECTS = 1
SLOT_FN_VA = 0x1015f6a60
SLOT_FN_OFF = SLOT_FN_VA - IBASE
CTX_SIZE = 0x320
DYLIB_PATH = '@executable_path/Frameworks/libexvkr_ios.dylib'

if not (EXVCAVE_SIZE > 0 and EXVCAVE_SIZE % 0x4000 == 0 and EXVCAVE_SIZE <= EXVCAVE_MAX_LIMIT):
    raise RuntimeError(f'Invalid EXVCAVE_SIZE: {EXVCAVE_SIZE:#x}')

def _load_core_stems():
    stems_path = ROOT / 'build/ios/core_stems.json'
    try:
        data = json.loads(stems_path.read_text(encoding='utf-8'))
    except json.JSONDecodeError as e:
        raise ValueError(f'Invalid core_stems.json: {e}') from e
    except (FileNotFoundError, UnicodeDecodeError) as e:
        raise ValueError(f'Cannot read core_stems.json ({stems_path}): {e}') from e
    if not isinstance(data, list) or not data:
        raise ValueError(f'Invalid core_stems.json: expected a non-empty list, got {data!r}')
    if any(not isinstance(s, str) or not s.strip() or s != s.strip() for s in data):
        raise ValueError(f'Invalid core_stems.json: expected a list of non-empty strings without surrounding whitespace, got {data!r}')
    if len(set(data)) != len(data):
        raise ValueError(f'Invalid core_stems.json: duplicate stems in {data!r}')
    return tuple(data)


try:
    CORE_STEMS = _load_core_stems()
except ValueError as e:
    if __name__ == '__main__':
        print(f'ERROR: {e}', file=sys.stderr)
        sys.exit(1)
    raise

# jp_fast_decode has no iOS hook sites (Android-only Frida/native hook), so iOS skips its site JSON.
# Its C source stays in the shared build/static_patch/src/*.c compile unit for host/cross-compile
# portability (Android and Windows host tests build it together); with no registered iOS hooks it is
# never called at runtime on iOS.
ANDROID_ONLY_STEMS = frozenset({'jp_fast_decode'})

# StoryLab debug-only QoL hooks: excluded from release iOS builds by default.
STORYLAB_ONLY_HANDLERS = frozenset({'qol_rm_result_update', 'qol_encount_result_update'})

IOS_EXTRA_PATCHES = (
    {
        'name': 'base64_trailing_whitespace_outlen_fix',
        'file': 'ios_only',
        'va': 0x100403fb4,
        'expect_words': [0x54000283],
        'new_words': [0x54000323],
    },
    {
        'name': 'equip_custom_offset_rodata',
        'file': 'jp_offline.json',
        'va': 0x1010513a4,
        'expect_words': [0x3b9aca00],
        'new_words': [0x5a995c00],
    },
    {
        'name': 'equip_custom_offset_objectForKey',
        'file': 'jp_offline.json',
        'va': 0x1008ac7e4,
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


def parse_macho_segs(raw):
    if len(raw) < 32:
        raise ValueError(f'Truncated Mach-O header: {len(raw)} bytes')
    try:
        magic, _, _, _, ncmds, sizeofcmds, _, _ = struct.unpack_from('<IIIIIIII', raw, 0)
    except struct.error as e:
        raise ValueError(f'Truncated Mach-O header: {e}') from e
    if magic != 0xfeedfacf:
        raise ValueError(f'Not 64-bit Mach-O: {magic:#x}')
    if 32 + sizeofcmds > len(raw):
        raise ValueError(f'Truncated Mach-O load commands: sizeofcmds={sizeofcmds} vs file length {len(raw)}')
    segs = []
    min_sec_fileoff = None
    off = 32
    code_sig_off = None
    for _ in range(ncmds):
        if off + 8 > len(raw):
            raise ValueError(f'Truncated Mach-O load command at offset {off}')
        cmd, cmdsize = struct.unpack_from('<II', raw, off)
        if cmdsize < 8 or cmdsize % 8 or off + cmdsize > 32 + sizeofcmds or off + cmdsize > len(raw):
            raise ValueError(f'Truncated Mach-O load command at offset {off}: cmdsize={cmdsize}')
        if cmd == 0x19:
            if cmdsize < 72:
                raise ValueError(f'Truncated LC_SEGMENT_64 at offset {off}: cmdsize={cmdsize}')
            segname = raw[off + 8:off + 24].rstrip(b'\x00').decode('latin-1')
            vmaddr, vmsize, fileoff, filesize, _, _, nsects, _ = struct.unpack_from('<QQQQIIII', raw, off + 24)
            if cmdsize < 72 + 80 * nsects:
                raise ValueError(f'Truncated LC_SEGMENT_64({segname}) sections at offset {off}: cmdsize={cmdsize}, nsects={nsects}')
            segs.append((segname, vmaddr, vmaddr + filesize, fileoff))
            soff = off + 72
            for j in range(nsects):
                _, _, foff = struct.unpack_from('<QQI', raw, soff + 32)
                if foff and (min_sec_fileoff is None or foff < min_sec_fileoff):
                    min_sec_fileoff = foff
                soff += 80
        elif cmd == 0x1d:
            code_sig_off = (off, cmdsize)
        off += cmdsize
    if off != 32 + sizeofcmds:
        raise ValueError(f'Mach-O load commands end at offset {off}, expected {32 + sizeofcmds} (32 + sizeofcmds)')
    return ncmds, sizeofcmds, min_sec_fileoff, code_sig_off, segs


def va_to_off(segs, va):
    for _, s, e, foff in segs:
        if s <= va < e:
            return foff + (va - s)
    return None


def b_insn(src_va, dst_va):
    off = dst_va - src_va
    if off % 4 != 0 or not (-(1 << 27) <= off < (1 << 27)):
        raise ValueError(f'branch out of range: {src_va:#x} -> {dst_va:#x} ({off:#x})')
    return 0x14000000 | ((off >> 2) & 0x3ffffff)


def relocate(word, va, label):
    insn = next(CS.disasm(struct.pack('<I', word), va), None)
    if insn is None:
        raise ValueError(f'{va:#x}: undecodable instruction word {word:#010x}')
    m, ops = insn.mnemonic, insn.operands
    nxt = f'site_{label}_next'
    out = []
    reg = lambda op: insn.reg_name(op.reg)
    if m in ('b', 'bl'):
        tgt = ops[0].imm
        out.append(f'    {m} A_{tgt:x}')
        if m == 'bl':
            out.append(f'    b {nxt}')
        return out, {tgt}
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
            raise ValueError(f'{va:#x}: FP literal load needs scratch register: {m} {insn.op_str}')
        if r in ('xzr', 'wzr', 'sp', 'wsp'):
            raise ValueError(f'{va:#x}: zero/stack register literal load has no scratch register: {m} {insn.op_str}')
        if m == 'ldr' and r.startswith('x') and t % 8:
            raise ValueError(f'{va:#x}: 64-bit ldr literal target {t:#x} is not 8-byte aligned: {m} {insn.op_str}')
        x = 'x' + r[1:]
        out += [f'    adrp {x}, A_{t:x}', f'    {m} {r}, [{x}, :lo12:A_{t:x}]', f'    b {nxt}']
        return out, {t}
    if m == 'prfm' and ops and ops[-1].type == A64.ARM64_OP_IMM:
        return out + ['    nop', f'    b {nxt}'], set()
    if m == 'ret':
        return out + [f'    .inst {word:#010x}'], set()
    if 'pc' in insn.op_str or m in ('br', 'blr', 'braa', 'brab', 'braaz', 'brabz', 'blraa', 'blrab', 'blraaz', 'blrabz', 'retaa', 'retab', 'eret', 'eretaa', 'eretab'):
        raise ValueError(f'{va:#x}: cannot displace {m} {insn.op_str}')
    pc_rel = _is_pc_rel_word(word, va)
    if pc_rel:
        raise ValueError(f'{va:#x}: unsupported PC-relative instruction {pc_rel}')
    return out + [f'    .inst {word:#010x}', f'    b {nxt}'], set()


def _is_pc_rel_word(word, va):
    ins = next(CS.disasm(struct.pack('<I', word), va), None)
    if ins is None:
        return None
    m, ops = ins.mnemonic, ins.operands
    if (
        m in ('b', 'bl', 'cbz', 'cbnz', 'tbz', 'tbnz', 'adr', 'adrp')
        or m.startswith(('b.', 'bc.'))
        or (m in ('ldr', 'ldrsw') and len(ops) >= 2 and ops[1].type == A64.ARM64_OP_IMM)
        or (m == 'prfm' and len(ops) >= 1 and ops[-1].type == A64.ARM64_OP_IMM)
    ):
        return f'{m} {ins.op_str}'
    return None


def load_ios_targets(only_stems, addr_map, orig_raw, segs, include_storylab=False):
    sym_map = addr_map['symbols']
    off_map = {x['label']: x for x in addr_map['in_func_offsets']}

    active_sites, skipped_sites, patches, seen = [], [], [], set()
    for path in sorted(SITES_DIR.glob('*.json')):
        if only_stems is not None and path.stem not in only_stems:
            continue
        if path.stem in ANDROID_ONLY_STEMS:
            for s in json.loads(path.read_text(encoding='utf-8')):
                name = s.get('handler') or s.get('name') or path.stem
                skipped_sites.append(dict(handler=name, file=path.name, reason='android_only'))
            continue
        entries = json.loads(path.read_text(encoding='utf-8'))
        if not include_storylab:
            for s in entries:
                if s.get('handler') in STORYLAB_ONLY_HANDLERS:
                    skipped_sites.append(dict(handler=s['handler'], file=path.name,
                                              reason='storylab_only'))
            entries = [s for s in entries if s.get('handler') not in STORYLAB_ONLY_HANDLERS]
        for s in entries:
            if s.get('kind') == 'patch':
                lbl = f'patch:{path.name}:{s["name"]}'
                ov = off_map.get(lbl)
                if ov and ov.get('status') in ('skip_ios', 'android_only'):
                    skipped_sites.append(dict(handler=s['name'], file=path.name, reason=ov.get('reason', ov['status'])))
                    continue
                if not ov or not ov.get('ios_va'):
                    raise RuntimeError(f'Missing iOS address for patch {lbl}')
                iva = int(ov['ios_va'], 16)
                exp_spec = ov.get('ios_expect')
                if isinstance(exp_spec, list):
                    exp = [int(w, 16) for w in exp_spec]
                elif exp_spec:
                    exp = [int(exp_spec, 16)]
                else:
                    exp = [int(w, 16) for w in s['expect']]
                word_spec = ov.get('ios_word')
                if isinstance(word_spec, list):
                    new_words = [int(w, 16) for w in word_spec]
                elif word_spec:
                    new_words = [int(word_spec, 16)]
                else:
                    new_words = [int(w, 16) for w in s['words']]
                    for idx, nw in enumerate(new_words):
                        pc_rel = _is_pc_rel_word(nw, iva + 4 * idx)
                        if pc_rel:
                            raise ValueError(
                                f'{lbl}: missing ios_word for PC-relative Android instruction {nw:#010x} ({pc_rel}) at {iva + 4 * idx:#x}'
                            )
                if len(exp) != len(new_words):
                    raise RuntimeError(f'{lbl}: expect/word length mismatch ({len(exp)} vs {len(new_words)})')
                patches.append(dict(s, va=iva, file_off=va_to_off(segs, iva),
                                    expect_words=exp, new_words=new_words, file=path.name))
                continue

            h = s['handler']
            if not h.isidentifier() or h in seen:
                raise ValueError(f'{path.name}: bad or duplicate handler {h!r}')
            seen.add(h)
            if 'symbol' in s:
                sym = s['symbol']
                sv = sym_map.get(sym, {})
                status = sv.get('status')
                if status in ('skip_ios', 'android_only') or not sv.get('ios_va'):
                    skipped_sites.append(dict(handler=h, file=path.name, reason=sv.get('reason', status)))
                    continue
                iva = int(sv['ios_va'], 16)
                exp_spec = s.get('ios_expect') or sv.get('ios_expect')
                if not emit_authorized(status, sv) and not s.get('ios_expect'):
                    raise RuntimeError(
                        f'{h}: {sym} is {status} on iOS and the site has no ios_expect; refusing to patch an unverified address'
                    )
                exp_word = int(exp_spec, 16) if exp_spec else None
            else:
                lbl = f'site:{path.name}:{h}'
                ov = off_map.get(lbl)
                if ov and ov.get('status') in ('skip_ios', 'android_only'):
                    skipped_sites.append(dict(handler=h, file=path.name, reason=ov.get('reason', ov['status'])))
                    continue
                if not ov or not ov.get('ios_va'):
                    raise RuntimeError(f'Missing iOS address for offset site {lbl}')
                iva = int(ov['ios_va'], 16)
                exp_word = int(ov['ios_expect'], 16) if ov.get('ios_expect') else None

            foff = va_to_off(segs, iva)
            if foff is None:
                raise RuntimeError(f'{h}: iOS VA {iva:#x} not in any mapped Mach-O file segment')
            actual = struct.unpack_from('<I', orig_raw, foff)[0]
            if exp_word is not None and actual != exp_word:
                raise RuntimeError(f'{h}: {iva:#x} holds {actual:#010x}, expected {exp_word:#010x}')
            active_sites.append(dict(
                s, id=len(active_sites) + 1, va=iva, file_off=foff, word=actual, file=path.name
            ))

    for ep in IOS_EXTRA_PATCHES:
        patches.append(dict(ep, file_off=va_to_off(segs, ep['va'])))

    patch_vas = [p['va'] + 4 * i for p in patches for i in range(len(p['new_words']))]
    if len(set(patch_vas)) != len(patch_vas):
        raise ValueError('Duplicate byte patch VA detected!')
    site_vas = {s['va'] for s in active_sites}
    for v in patch_vas:
        if v in site_vas:
            raise ValueError(f'Byte patch at {v:#x} overlaps a hook site!')
    return active_sites, skipped_sites, patches


def cave_source(sites):
    save = '\n'.join(f'    stp x{i}, x{i + 1}, [sp, #{i * 8:#x}]' for i in range(2, 30, 2))
    load = '\n'.join(f'    ldp x{i}, x{i + 1}, [sp, #{i * 8:#x}]' for i in range(2, 30, 2))
    qsave = '\n'.join(f'    stp q{i}, q{i + 1}, [x2, #{i * 16:#x}]' for i in range(0, 32, 2))
    qload = '\n'.join(f'    ldp q{i}, q{i + 1}, [x2, #{i * 16:#x}]' for i in range(0, 32, 2))
    body, absolutes = [], set()
    defsyms = dict(SLOT_FN=SLOT_FN_VA)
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
        disp, abss = relocate(primary['word'], va, f'L{i}')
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
    return defsyms, f"""// generated by patch_ios_binary.py — do not edit
    .text
    .global _start
_start:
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
    str x0, [sp, #0x108]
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

// x0 = id, x1 = ctx -> tail-call exvkr_dispatch if constructor populated SLOT_FN
resolve_and_call:
    adrp x9, SLOT_FN
    ldr x9, [x9, :lo12:SLOT_FN]
    cbz x9, 1f
    br x9
1:
    mov w0, #0
    ret
"""


def build_cave(sites, cave_va, cave_max_size):
    GEN.mkdir(parents=True, exist_ok=True)
    src = GEN / 'cave.S'
    defsyms, text = cave_source(sites)
    src.write_text(text, encoding='utf-8')
    obj, elf, binf = GEN / 'cave.o', GEN / 'cave.elf', GEN / 'cave.bin'
    run([NDK_BIN / 'clang.exe', '--target=aarch64-linux-android21', '-c', src, '-o', obj])
    run([NDK_BIN / 'ld.lld.exe', '-static', '--no-pie', '-e', '_start', f'-Ttext={cave_va:#x}',
         *[f'--defsym={k}={v:#x}' for k, v in defsyms.items()], '-o', elf, obj])
    run([NDK_BIN / 'llvm-objcopy.exe', '-O', 'binary', '-j', '.text', elf, binf])
    blob = binf.read_bytes()
    if len(blob) > cave_max_size:
        raise RuntimeError(f'cave.bin ({len(blob)} B) exceeds cave capacity ({cave_max_size} B)')
    with open(elf, 'rb') as f:
        symtab = ELFFile(f).get_section_by_name('.symtab')
        addr = lambda n: symtab.get_symbol_by_name(n)[0]['st_value']
        primary = {}
        for s in sites:
            primary.setdefault(s['va'], s['id'])
        stubs = {s['id']: addr(f"stub_{primary[s['va']]}") for s in sites}
        origs = {s['id']: addr(f"orig_{primary[s['va']]}") for s in sites}
    return blob, stubs, origs


EMIT_STATUSES = frozenset(('verified', 'high'))


def emit_authorized(status, info):
    return status in EMIT_STATUSES or info.get('release_emit_opt_in') is True


def gen_shim_sources(sites, skipped_sites, origs, addr_map, allow_unverified=False):
    suppressed = []
    emitted = 0
    h = [
        '// generated by patch_ios_binary.py — do not edit',
        '#pragma once',
        f'#define EXVKR_IOS_SLOT_FN_OFF {SLOT_FN_OFF:#x}',
    ]
    t = ['// generated by patch_ios_binary.py — do not edit', '#include "exvkr.h"', '#include "exvkr_sites.h"']
    for s in sites:
        h.append(f"#define EXVKR_ID_{s['handler']} {s['id']}")
        h.append(f"#define EXVKR_ORIG_{s['handler']} {origs[s['id']] - IBASE:#x}")
        h.append(f"#define EXVKR_SITE_{s['handler']} {s['va'] - IBASE:#x}")
        t.append(f"int exvkr_h_{s['handler']}(exvkr_ctx *c);")
    for s in skipped_sites:
        h.append(f"#define EXVKR_ORIG_{s['handler']} 0 /* skipped on iOS: {s.get('reason', '')} */")
        h.append(f"#define EXVKR_SITE_{s['handler']} 0")
    h.append(f'#define EXVKR_SITE_COUNT {len(sites)}')
    t.append('const exvkr_handler exvkr_table[EXVKR_SITE_COUNT + 1] = {')
    t.append('  0,')
    t += [f"  exvkr_h_{s['handler']}," for s in sites]
    t.append('};')
    (GEN / 'exvkr_sites.h').write_text('\n'.join(h) + '\n', encoding='utf-8')
    (GEN / 'exvkr_table.c').write_text('\n'.join(t) + '\n', encoding='utf-8')

    sym_lines = [
        '// generated by patch_ios_binary.py — do not edit',
        '#pragma once',
        '#include <stdint.h>',
        'typedef struct { const char *name; uint32_t off; } exvkr_ios_sym_ent;',
        'static const exvkr_ios_sym_ent EXVKR_IOS_SYMS[] = {',
    ]
    for sym, info in sorted(addr_map['symbols'].items()):
        status = info.get('status')
        if status in ('skip_ios', 'android_only'):
            continue
        va_s = info.get('ios_va')
        if not va_s and isinstance(info.get('static_var'), dict):
            sv = info['static_var']
            if sv.get('status') in EMIT_STATUSES:
                va_s = sv.get('ios_va')
        if not va_s:
            continue
        if not emit_authorized(status, info) and not allow_unverified:
            suppressed.append({'name': sym, 'status': status, 'ios_va': va_s})
            continue
        off = int(va_s, 16) - IBASE
        sym_lines.append(f'  {{{json.dumps(sym)}, {off:#x}u}},')
        emitted += 1
    for name, info in sorted(addr_map.get('c_helpers', {}).items()):
        va_s = info.get('ios_va')
        if not va_s:
            continue
        off = int(va_s, 16) - IBASE
        sym_lines.append(f'  {{{json.dumps("_exvkr:cri:" + name)}, {off:#x}u}},')
    sym_lines.append('};')
    (GEN / 'exvkr_ios_syms.h').write_text('\n'.join(sym_lines) + '\n', encoding='utf-8')
    return suppressed, emitted


def run_datagen():
    for script in sorted((SP_DIR / 'datagen').glob('*.py')):
        run([sys.executable, '-I', '-X', 'utf8', script, ROOT, GEN])


def parse_macho_details(raw):
    if len(raw) < 32:
        raise ValueError(f'Truncated Mach-O header: {len(raw)} bytes')
    try:
        magic, _, _, _, ncmds, sizeofcmds, _, _ = struct.unpack_from('<IIIIIIII', raw, 0)
    except struct.error as e:
        raise ValueError(f'Truncated Mach-O header: {e}') from e
    if magic != 0xfeedfacf:
        raise ValueError(f'Not 64-bit Mach-O: {magic:#x}')
    if 32 + sizeofcmds > len(raw):
        raise ValueError(f'Truncated Mach-O load commands: sizeofcmds={sizeofcmds} vs file length {len(raw)}')
    segs = []
    offsets = []
    code_sig = None
    off = 32
    for _ in range(ncmds):
        if off + 8 > len(raw):
            raise ValueError(f'Truncated Mach-O load command at offset {off}')
        cmd, cmdsize = struct.unpack_from('<II', raw, off)
        if cmdsize < 8 or cmdsize % 8 or off + cmdsize > 32 + sizeofcmds or off + cmdsize > len(raw):
            raise ValueError(f'Truncated Mach-O load command at offset {off}: cmdsize={cmdsize}')
        if cmd == 0x19:
            if cmdsize < 72:
                raise ValueError(f'Truncated LC_SEGMENT_64 at offset {off}: cmdsize={cmdsize}')
            segname = raw[off + 8:off + 24].split(b'\x00', 1)[0].decode('latin-1')
            vmaddr, vmsize, fileoff, filesize, maxprot, initprot, nsects, flags = struct.unpack_from('<QQQQIIII', raw, off + 24)
            if cmdsize < 72 + 80 * nsects:
                raise ValueError(f'Truncated LC_SEGMENT_64({segname}) sections at offset {off}: cmdsize={cmdsize}, nsects={nsects}')
            sects = []
            soff = off + 72
            for _ in range(nsects):
                sname = raw[soff:soff + 16].split(b'\x00', 1)[0].decode('latin-1')
                sseg = raw[soff + 16:soff + 32].split(b'\x00', 1)[0].decode('latin-1')
                saddr, ssize, foff, align, reloff, nreloc, sflags = struct.unpack_from('<QQIIIII', raw, soff + 32)
                sects.append((sname, sseg, saddr, ssize, foff, align, sflags))
                soff += 80
            segs.append((off, segname, vmaddr, vmsize, fileoff, filesize, maxprot, initprot, nsects, flags, sects))
            if segname == '__LINKEDIT':
                offsets.append(('__LINKEDIT.fileoff', fileoff))
        elif cmd in (0x22, 0x80000022):
            if cmdsize < 48:
                raise ValueError(f'Truncated LC_DYLD_INFO at offset {off}: cmdsize={cmdsize}')
            for idx, name in enumerate(('rebase_off', 'bind_off', 'weak_bind_off', 'lazy_bind_off', 'export_off')):
                val = struct.unpack_from('<I', raw, off + 8 + idx * 8)[0]
                if val > 0:
                    offsets.append((f'LC_DYLD_INFO.{name}', val))
        elif cmd == 0x2:
            if cmdsize < 24:
                raise ValueError(f'Truncated LC_SYMTAB at offset {off}: cmdsize={cmdsize}')
            symoff, _, stroff, _ = struct.unpack_from('<IIII', raw, off + 8)
            if symoff > 0:
                offsets.append(('LC_SYMTAB.symoff', symoff))
            if stroff > 0:
                offsets.append(('LC_SYMTAB.stroff', stroff))
        elif cmd == 0xb:
            if cmdsize < 80:
                raise ValueError(f'Truncated LC_DYSYMTAB at offset {off}: cmdsize={cmdsize}')
            for idx, name in enumerate(('tocoff', 'modtaboff', 'extrefsymoff', 'indirectsymoff', 'extreloff', 'locreloff')):
                val = struct.unpack_from('<I', raw, off + 32 + idx * 8)[0]
                if val > 0:
                    offsets.append((f'LC_DYSYMTAB.{name}', val))
        elif cmd in (0x1d, 0x1e, 0x26, 0x29, 0x2b, 0x2e, 0x80000033, 0x80000034):
            if cmdsize < 16:
                raise ValueError(f'Truncated Mach-O data command at offset {off}: cmdsize={cmdsize}')
            dataoff, datasize = struct.unpack_from('<II', raw, off + 8)
            if cmd == 0x1d:
                code_sig = (dataoff, datasize)
            if dataoff > 0:
                offsets.append((f'LC_{cmd:#x}.dataoff', dataoff))
        off += cmdsize
    if off != 32 + sizeofcmds:
        raise ValueError(f'Mach-O load commands end at offset {off}, expected {32 + sizeofcmds} (32 + sizeofcmds)')
    return ncmds, sizeofcmds, segs, code_sig, offsets


def insert_exvcave_segment(buf, blob, exvcave_size, nsects=EXVCAVE_NSECTS):
    if nsects not in (0, 1):
        raise ValueError(f'Invalid __EXVCAVE nsects: {nsects}')
    if exvcave_size <= 0 or exvcave_size % 0x4000 != 0 or exvcave_size > EXVCAVE_MAX_LIMIT:
        raise ValueError(f'Invalid EXVCAVE_SIZE: {exvcave_size:#x}')
    if len(blob) > exvcave_size:
        raise RuntimeError(f'cave.bin ({len(blob)} B) exceeds EXVCAVE_SIZE ({exvcave_size} B)')

    ncmds, sizeofcmds, min_sec_fileoff, _, _ = parse_macho_segs(buf)
    seg_cmd_size = 72 + (80 if nsects == 1 else 0)
    hdr_end = 32 + sizeofcmds
    if min_sec_fileoff is None or hdr_end + seg_cmd_size > min_sec_fileoff:
        raise RuntimeError(f'Not enough header gap for __EXVCAVE ({min_sec_fileoff} vs {hdr_end + seg_cmd_size})')
    if any(buf[hdr_end:hdr_end + seg_cmd_size]):
        raise RuntimeError('Header gap for __EXVCAVE contains non-zero bytes!')

    linkedit_cmd_off = None
    data_seg = None
    linkedit_seg = None
    off = 32
    for _ in range(ncmds):
        cmd, cmdsize = struct.unpack_from('<II', buf, off)
        if cmd == 0x19:
            segname = buf[off + 8:off + 24].split(b'\x00', 1)[0].decode('latin-1')
            vmaddr, vmsize, fileoff, filesize = struct.unpack_from('<QQQQ', buf, off + 24)
            if segname == '__DATA':
                data_seg = (vmaddr, vmsize, fileoff, filesize)
            elif segname == '__LINKEDIT':
                linkedit_cmd_off = off
                linkedit_seg = (vmaddr, vmsize, fileoff, filesize)
                struct.pack_into('<Q', buf, off + 24, vmaddr + exvcave_size)
                struct.pack_into('<Q', buf, off + 40, fileoff + exvcave_size)
        elif cmd in (0x22, 0x80000022):
            for idx in range(5):
                fld_off = off + 8 + idx * 8
                val = struct.unpack_from('<I', buf, fld_off)[0]
                if val > 0:
                    struct.pack_into('<I', buf, fld_off, val + exvcave_size)
        elif cmd == 0x2:
            for fld_off in (off + 8, off + 16):
                val = struct.unpack_from('<I', buf, fld_off)[0]
                if val > 0:
                    struct.pack_into('<I', buf, fld_off, val + exvcave_size)
        elif cmd == 0xb:
            for idx in range(6):
                fld_off = off + 32 + idx * 8
                val = struct.unpack_from('<I', buf, fld_off)[0]
                if val > 0:
                    struct.pack_into('<I', buf, fld_off, val + exvcave_size)
        elif cmd in (0x1d, 0x1e, 0x26, 0x29, 0x2b, 0x2e, 0x80000033, 0x80000034):
            fld_off = off + 8
            val = struct.unpack_from('<I', buf, fld_off)[0]
            if val > 0:
                struct.pack_into('<I', buf, fld_off, val + exvcave_size)
        off += cmdsize

    if linkedit_cmd_off is None or data_seg is None or linkedit_seg is None:
        raise RuntimeError('Missing __DATA or __LINKEDIT segment in Mach-O')
    if data_seg[0] + data_seg[1] != EXVCAVE_VA or data_seg[2] + data_seg[3] != EXVCAVE_FILE_OFF:
        raise RuntimeError(f'Unexpected __DATA end: vm={data_seg[0] + data_seg[1]:#x}, file={data_seg[2] + data_seg[3]:#x}')
    if linkedit_seg[0] != EXVCAVE_VA or linkedit_seg[2] != EXVCAVE_FILE_OFF:
        raise RuntimeError(f'Unexpected __LINKEDIT start: vm={linkedit_seg[0]:#x}, file={linkedit_seg[2]:#x}')

    seg_cmd = struct.pack(
        '<II16sQQQQIIII',
        0x19,
        seg_cmd_size,
        b'__EXVCAVE'.ljust(16, b'\x00'),
        EXVCAVE_VA,
        exvcave_size,
        EXVCAVE_FILE_OFF,
        exvcave_size,
        5,
        5,
        nsects,
        0,
    )
    if nsects == 1:
        seg_cmd += struct.pack(
            '<16s16sQQIIIIIIII',
            b'__cave'.ljust(16, b'\x00'),
            b'__EXVCAVE'.ljust(16, b'\x00'),
            EXVCAVE_VA,
            exvcave_size,
            EXVCAVE_FILE_OFF,
            2,
            0,
            0,
            0x80000400,
            0,
            0,
            0,
        )

    tail_cmds = bytes(buf[linkedit_cmd_off:hdr_end])
    buf[linkedit_cmd_off:linkedit_cmd_off + seg_cmd_size] = seg_cmd
    buf[linkedit_cmd_off + seg_cmd_size:hdr_end + seg_cmd_size] = tail_cmds
    struct.pack_into('<II', buf, 16, ncmds + 1, sizeofcmds + seg_cmd_size)
    buf[EXVCAVE_FILE_OFF:EXVCAVE_FILE_OFF] = blob.ljust(exvcave_size, b'\x00')


def verify_patched_macho(buf, orig_ncmds, cave_mode, exvcave_size, nsects):
    ncmds, _, segs, code_sig, offsets = parse_macho_details(buf)
    expected_ncmds = orig_ncmds + (2 if cave_mode == 'segment' else 1)
    if ncmds != expected_ncmds:
        raise RuntimeError(f'ncmds mismatch: {ncmds} != {expected_ncmds}')
    if code_sig is None or code_sig[0] + code_sig[1] != len(buf):
        raise RuntimeError(f'LC_CODE_SIGNATURE mismatch: {code_sig} vs len={len(buf)}')
    seg_names = [s[1] for s in segs]
    if seg_names.count('__LINKEDIT') != 1:
        raise RuntimeError(f'Expected exactly one __LINKEDIT segment, got {seg_names.count("__LINKEDIT")}: {seg_names}')
    for seg in segs:
        for sec in seg[10]:
            if sec[1] != seg[1]:
                raise RuntimeError(f'Section {sec[0]} segname mismatch: {sec[1]!r} != {seg[1]!r}')
    lnk_entry = next((s for s in segs if s[1] == '__LINKEDIT'), None)
    if lnk_entry is None or lnk_entry[3] < lnk_entry[5] or lnk_entry[3] != (lnk_entry[5] + 0x3fff) & ~0x3fff or lnk_entry[4] + lnk_entry[5] != len(buf):
        raise RuntimeError(f'Unexpected __LINKEDIT size: {lnk_entry} vs len={len(buf)}')
    if cave_mode == 'inline':
        if '__EXVCAVE' in seg_names:
            raise RuntimeError(f'Unexpected __EXVCAVE in inline mode: {seg_names}')
        return
    if seg_names != ['__PAGEZERO', '__TEXT', '__DATA', '__EXVCAVE', '__LINKEDIT']:
        raise RuntimeError(f'Unexpected segment order: {seg_names}')
    if any(buf[INLINE_CAVE_FILE_OFF:INLINE_CAVE_FILE_OFF + INLINE_CAVE_MAX_SIZE]):
        raise RuntimeError('INLINE_CAVE_FILE_OFF must stay zeroed in segment mode')
    exv = segs[3]
    if (exv[2], exv[3], exv[4], exv[5], exv[6], exv[7], exv[8]) != (
        EXVCAVE_VA, exvcave_size, EXVCAVE_FILE_OFF, exvcave_size, 5, 5, nsects
    ):
        raise RuntimeError(f'Unexpected __EXVCAVE attributes: {exv}')
    if nsects == 1:
        if len(exv[10]) != 1:
            raise RuntimeError(f'Unexpected __cave section count: {len(exv[10])}')
        sec = exv[10][0]
        if sec != ('__cave', '__EXVCAVE', EXVCAVE_VA, exvcave_size, EXVCAVE_FILE_OFF, 2, 0x80000400):
            raise RuntimeError(f'Unexpected __cave section: {sec}')
    lnk = segs[4]
    if lnk[2] != EXVCAVE_VA + exvcave_size or lnk[4] != EXVCAVE_FILE_OFF + exvcave_size:
        raise RuntimeError(f'Unexpected __LINKEDIT location: {lnk}')
    min_off = EXVCAVE_FILE_OFF + exvcave_size
    for name, off_val in offsets:
        if not (min_off <= off_val < len(buf)):
            raise RuntimeError(f'Offset out of shifted __LINKEDIT range: {name}={off_val:#x}')


def insert_lc_load_dylib(buf, ncmds, sizeofcmds, min_sec_fileoff, code_sig_off, dylib_path):
    raw_name = dylib_path.encode('utf-8') + b'\x00'
    cmdsize = (24 + len(raw_name) + 7) & ~7
    cmd_bytes = struct.pack('<IIIIII', 0xC, cmdsize, 24, 2, 0x10000, 0x10000) + raw_name
    cmd_bytes = cmd_bytes.ljust(cmdsize, b'\x00')

    hdr_end = 32 + sizeofcmds
    if hdr_end + cmdsize > min_sec_fileoff:
        raise RuntimeError(f'Not enough header gap ({min_sec_fileoff - hdr_end} < {cmdsize})')
    if any(buf[hdr_end:hdr_end + cmdsize]):
        raise RuntimeError('Header gap contains non-zero bytes!')

    if code_sig_off and code_sig_off[0] + code_sig_off[1] == hdr_end:
        sig_off, sig_sz = code_sig_off
        sig_bytes = bytes(buf[sig_off:hdr_end])
        buf[sig_off:sig_off + cmdsize] = cmd_bytes
        buf[sig_off + cmdsize:sig_off + cmdsize + sig_sz] = sig_bytes
    else:
        buf[hdr_end:hdr_end + cmdsize] = cmd_bytes

    struct.pack_into('<II', buf, 16, ncmds + 1, sizeofcmds + cmdsize)


def patch_macho(orig_raw, segs, sites, blob, stubs, patches, dylib_path, cave_mode='segment', exvcave_size=EXVCAVE_SIZE, nsects=EXVCAVE_NSECTS):
    orig_ncmds, _, _, _, orig_segs = parse_macho_segs(orig_raw)
    if any(name == '__EXVCAVE' for name, _, _, _ in orig_segs):
        raise RuntimeError('Input binary already contains __EXVCAVE segment!')
    if any(orig_raw[INLINE_CAVE_FILE_OFF:INLINE_CAVE_FILE_OFF + INLINE_CAVE_MAX_SIZE]):
        raise RuntimeError('__TEXT tail gap in input binary is not zeroed!')

    d = bytearray(orig_raw)
    if cave_mode == 'inline':
        d[INLINE_CAVE_FILE_OFF:INLINE_CAVE_FILE_OFF + len(blob)] = blob
    elif cave_mode == 'segment':
        insert_exvcave_segment(d, blob, exvcave_size, nsects=nsects)
    else:
        raise ValueError(f'Unsupported cave_mode: {cave_mode!r}')

    ncmds, sizeofcmds, min_sec_fileoff, code_sig_off, _ = parse_macho_segs(d)
    for s in sites:
        struct.pack_into('<I', d, s['file_off'], b_insn(s['va'], stubs[s['id']]))
    for p in patches:
        struct.pack_into(f'<{len(p["new_words"])}I', d, p['file_off'], *p['new_words'])

    insert_lc_load_dylib(d, ncmds, sizeofcmds, min_sec_fileoff, code_sig_off, dylib_path)
    verify_patched_macho(d, orig_ncmds, cave_mode, exvcave_size, nsects)
    return bytes(d)


def _main_impl():
    ap = argparse.ArgumentParser()
    ap.add_argument('--profile', choices=('core', 'full'), default='core')
    ap.add_argument('--cave-mode', choices=('inline', 'segment'), default='segment')
    ap.add_argument('--only', help='comma-separated site stems (overrides --profile)')
    ap.add_argument('--emit-unverified', action='store_true',
                    help='also emit symbols with status low/medium/missing (unsafe)')
    ap.add_argument('--include-storylab', action='store_true',
                    help='include StoryLab debug-only jp_qol hooks (default: excluded)')
    args = ap.parse_args()
    include_storylab = args.include_storylab or (
        os.environ.get('EXVKR_INCLUDE_STORYLAB') or ''
    ).strip().lower() in ('1', 'true', 'yes')

    if args.only:
        only_stems = set(args.only.split(','))
    elif args.profile == 'core':
        only_stems = set(CORE_STEMS)
    else:
        only_stems = None

    if args.cave_mode == 'segment':
        cave_va = EXVCAVE_VA
        cave_file_off = EXVCAVE_FILE_OFF
        cave_max_size = EXVCAVE_SIZE
        cave_seg = '__EXVCAVE'
        exvcave_meta = {
            'vmaddr': hex(EXVCAVE_VA),
            'file_offset': hex(EXVCAVE_FILE_OFF),
            'size': EXVCAVE_SIZE,
            'nsects': EXVCAVE_NSECTS,
        }
    else:
        cave_va = INLINE_CAVE_VA
        cave_file_off = INLINE_CAVE_FILE_OFF
        cave_max_size = INLINE_CAVE_MAX_SIZE
        cave_seg = '__TEXT'
        exvcave_meta = None

    OUT.mkdir(parents=True, exist_ok=True)
    addr_map = json.loads(ADDR_MAP_JSON.read_text(encoding='utf-8'))
    orig_raw = ORIG_IOS_BIN.read_bytes()
    _, _, _, _, segs = parse_macho_segs(orig_raw)

    active_sites, skipped_sites, patches = load_ios_targets(only_stems, addr_map, orig_raw, segs,
                                                           include_storylab=include_storylab)
    if args.cave_mode == 'inline':
        active_stems = {Path(s['file']).stem for s in active_sites}
        if 'jp_label_marquee' in active_stems:
            raise ValueError('jp_label_marquee is not supported in inline cave mode; use --cave-mode segment')
    for p in patches:
        got = list(struct.unpack_from(f'<{len(p["expect_words"])}I', orig_raw, p['file_off']))
        if got != p['expect_words']:
            raise RuntimeError(f"patch {p.get('name')}: {p['va']:#x} holds {[hex(w) for w in got]} != {[hex(w) for w in p['expect_words']]}")

    blob, stubs, origs = build_cave(active_sites, cave_va, cave_max_size)
    suppressed, emitted = gen_shim_sources(active_sites, skipped_sites, origs, addr_map, args.emit_unverified)
    run_datagen()
    patched = patch_macho(orig_raw, segs, active_sites, blob, stubs, patches, DYLIB_PATH,
                          cave_mode=args.cave_mode, exvcave_size=EXVCAVE_SIZE, nsects=EXVCAVE_NSECTS)
    (OUT / 'FF EXVIUS').write_bytes(patched)

    report = {
        'profile': args.profile,
        'cave_mode': args.cave_mode,
        'only': sorted(only_stems) if only_stems else 'ALL',
        'orig_sha256': sha256(orig_raw),
        'patched_sha256': sha256(patched),
        'exvcave': exvcave_meta,
        'cave': {
            'mode': args.cave_mode,
            'segment': cave_seg,
            'va': hex(cave_va),
            'file_offset': hex(cave_file_off),
            'size': len(blob),
            'max': cave_max_size,
            'headroom': cave_max_size - len(blob),
        },
        'slot_fn_va': hex(SLOT_FN_VA),
        'dylib': DYLIB_PATH,
        'sites': [
            {
                'id': s['id'],
                'handler': s['handler'],
                'kind': s['kind'],
                'file': s['file'],
                'va': hex(s['va']),
                'stub': hex(stubs[s['id']]),
                'orig': hex(origs[s['id']]),
                'displaced': next(CS.disasm(struct.pack('<I', s['word']), s['va'])).mnemonic,
            }
            for s in active_sites
        ],
        'skipped': skipped_sites,
        'symbols_emitted': emitted,
        'symbols_suppressed_unverified': suppressed,
        'patches': [
            {
                'name': p.get('name'),
                'file': p['file'],
                'va': hex(p['va']),
                'words': [hex(w) for w in p['new_words']],
            }
            for p in patches
        ],
    }
    (OUT / 'report.json').write_text(json.dumps(report, indent=2, ensure_ascii=False), encoding='utf-8')
    print(f"iOS static patch ({args.profile}, {args.cave_mode}): sites={len(active_sites)} (skipped={len(skipped_sites)}), "
          f"patches={len(patches)}, cave={len(blob)}/{cave_max_size} B ({cave_max_size - len(blob)} B free), "
          f"syms_emitted={emitted}, syms_suppressed={len(suppressed)}")


def main():
    try:
        _main_impl()
    except (ValueError, RuntimeError, FileNotFoundError, UnicodeDecodeError, json.JSONDecodeError, subprocess.CalledProcessError, OSError) as e:
        print(f'ERROR: {e}', file=sys.stderr)
        sys.exit(1)


if __name__ == '__main__':
    main()
