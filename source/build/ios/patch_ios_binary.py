#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Step 3: Generate iOS ARM64 trampoline cave, patch FF EXVIUS Mach-O, and insert
LC_LOAD_DYLIB (@executable_path/Frameworks/libexvkr_ios.dylib).

Outputs under build/out/ios_static_patch/:
  FF EXVIUS              patched Mach-O binary
  report.json            details of active sites, patches, cave size, skipped handlers
  gen/                   cave.S, cave.o, cave.elf, cave.bin, exvkr_sites.h,
                         exvkr_table.c, exvkr_ios_syms.h, exvkr_icon_fallback.h,
                         exvkr_rm_noscene.h
"""
import argparse
import hashlib
import json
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
CAVE_VA = 0x1011f1800
CAVE_FILE_OFF = 0x11f1800
CAVE_MAX_SIZE = 0x1011f4000 - CAVE_VA  # 0x2800 = 10,240 bytes inside __TEXT tail gap
SLOT_FN_VA = 0x1015f6a60               # inside __DATA zero-fill tail gap (0x1015f6a50..0x1015f8000)
SLOT_FN_OFF = SLOT_FN_VA - IBASE
CTX_SIZE = 0x320
DYLIB_PATH = '@executable_path/Frameworks/libexvkr_ios.dylib'

CORE_STEMS = (
    'jp_offline',
    'jp_ui_override',
    'jp_profile_hangul',
    'jp_hide_lump',
    'jp_encount',
    'jp_seal_guard',
    'jp_rm_noscene',
    'jp_raid_result_scroll',
)

ANDROID_ONLY_STEMS = frozenset()

IOS_EXTRA_PATCHES = (
    {
        'name': 'base64_trailing_whitespace_outlen_fix',
        'file': 'ios_only',
        'va': 0x100403fb4,
        'expect_words': [0x54000283],  # b.lo #0x100404004
        'new_words': [0x54000323],     # b.lo #0x100404018
    },
    {
        # Raise UserEquipItemMstList::EQUIP_ITEM_ID_USER_CUSTOM_OFFSET from 1,000,000,000 (0x3b9aca00)
        # to 1,520,000,000 (0x5a995c00) to match Android jp_offline.json (v0.2.0 GL custom equip IDs 1.5B..1.51B).
        'name': 'equip_custom_offset_rodata',
        'file': 'jp_offline.json',
        'va': 0x1010513a4,
        'expect_words': [0x3b9aca00],
        'new_words': [0x5a995c00],
    },
    {
        # UserEquipItemMstList::objectForKey(int) inline 0x3b9aca00 threshold (getObject tail-calls objectForKey).
        'name': 'equip_custom_offset_objectForKey',
        'file': 'jp_offline.json',
        'va': 0x1008ac7e4,
        'expect_words': [0x52994008, 0x72a77348],  # mov w8, #0xca00; movk w8, #0x3b9a, lsl #16
        'new_words': [0x528b8008, 0x72ab5328],     # mov w8, #0x5c00; movk w8, #0x5a99, lsl #16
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
    magic, _, _, _, ncmds, sizeofcmds, _, _ = struct.unpack_from('<IIIIIIII', raw, 0)
    if magic != 0xfeedfacf:
        raise ValueError(f'Not 64-bit Mach-O: {magic:#x}')
    segs = []
    min_sec_fileoff = None
    off = 32
    code_sig_off = None
    for _ in range(ncmds):
        cmd, cmdsize = struct.unpack_from('<II', raw, off)
        if cmd == 0x19:  # LC_SEGMENT_64
            segname = raw[off + 8:off + 24].rstrip(b'\x00').decode('latin-1')
            vmaddr, vmsize, fileoff, filesize, _, _, nsects, _ = struct.unpack_from('<QQQQIIII', raw, off + 24)
            segs.append((segname, vmaddr, vmaddr + filesize, fileoff))
            soff = off + 72
            for j in range(nsects):
                _, _, foff = struct.unpack_from('<QQI', raw, soff + 32)
                if foff and (min_sec_fileoff is None or foff < min_sec_fileoff):
                    min_sec_fileoff = foff
                soff += 80
        elif cmd == 0x1d:  # LC_CODE_SIGNATURE
            code_sig_off = (off, cmdsize)
        off += cmdsize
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
    """Assembly for the displaced instruction at `va`, valid inside cave, ending in branch to va+4."""
    insn = next(CS.disasm(struct.pack('<I', word), va))
    m, ops = insn.mnemonic, insn.operands
    nxt = f'site_{label}_next'
    out = [f'    // displaced @ {va:#x}: {m} {insn.op_str}']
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


def load_ios_targets(only_stems, addr_map, orig_raw, segs):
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
        for s in json.loads(path.read_text(encoding='utf-8')):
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

    # Several site files may hook the same function (e.g. jp_battle_speed and jp_morale both attach to
    # BattleManager::initialize / ~BattleScene); cave_source chains them into one stub. Byte patches must stay
    # disjoint from each other and from every hook site.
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
        for s in grp:
            body.append(f'    mov x0, #{s["id"]}')
            body.append('    bl hook_common')
        body.append('    ldr x30, [sp, #0xf0]')
        if primary['kind'] == 'replace':
            body.append(f"""    ldr x16, [sp, #0x108]
    add sp, sp, #{CTX_SIZE:#x}
    cbz x16, orig_{i}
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


def build_cave(sites):
    GEN.mkdir(parents=True, exist_ok=True)
    src = GEN / 'cave.S'
    defsyms, text = cave_source(sites)
    src.write_text(text, encoding='utf-8')
    obj, elf, binf = GEN / 'cave.o', GEN / 'cave.elf', GEN / 'cave.bin'
    run([NDK_BIN / 'clang.exe', '--target=aarch64-linux-android21', '-c', src, '-o', obj])
    run([NDK_BIN / 'ld.lld.exe', '-static', '--no-pie', '-e', '_start', f'-Ttext={CAVE_VA:#x}',
         *[f'--defsym={k}={v:#x}' for k, v in defsyms.items()], '-o', elf, obj])
    run([NDK_BIN / 'llvm-objcopy.exe', '-O', 'binary', '-j', '.text', elf, binf])
    blob = binf.read_bytes()
    if len(blob) > CAVE_MAX_SIZE:
        raise RuntimeError(f'cave.bin ({len(blob)} B) exceeds __TEXT tail gap ({CAVE_MAX_SIZE} B)')
    with open(elf, 'rb') as f:
        symtab = ELFFile(f).get_section_by_name('.symtab')
        addr = lambda n: symtab.get_symbol_by_name(n)[0]['st_value']
        primary = {}
        for s in sites:
            primary.setdefault(s['va'], s['id'])
        stubs = {s['id']: addr(f"stub_{primary[s['va']]}") for s in sites}
        origs = {s['id']: addr(f"orig_{primary[s['va']]}") for s in sites}
    return blob, stubs, origs


def gen_shim_sources(sites, skipped_sites, origs, addr_map):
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
        va_s = info.get('ios_va')
        if not va_s and isinstance(info.get('static_var'), dict):
            va_s = info['static_var'].get('ios_va')
        if not va_s or info.get('status') in ('skip_ios', 'android_only'):
            continue
        off = int(va_s, 16) - IBASE
        sym_lines.append(f'  {{{json.dumps(sym)}, {off:#x}u}},')
    sym_lines.append('};')
    (GEN / 'exvkr_ios_syms.h').write_text('\n'.join(sym_lines) + '\n', encoding='utf-8')


def run_datagen():
    for script in sorted((SP_DIR / 'datagen').glob('*.py')):
        run([sys.executable, '-I', '-X', 'utf8', script, ROOT, GEN])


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


def patch_macho(orig_raw, segs, sites, blob, stubs, patches, dylib_path):
    ncmds, sizeofcmds, min_sec_fileoff, code_sig_off, _ = parse_macho_segs(orig_raw)
    d = bytearray(orig_raw)
    if any(d[CAVE_FILE_OFF:CAVE_FILE_OFF + len(blob)]):
        raise RuntimeError('__TEXT tail gap is not zeroed!')
    d[CAVE_FILE_OFF:CAVE_FILE_OFF + len(blob)] = blob

    for s in sites:
        struct.pack_into('<I', d, s['file_off'], b_insn(s['va'], stubs[s['id']]))
    for p in patches:
        struct.pack_into(f'<{len(p["new_words"])}I', d, p['file_off'], *p['new_words'])

    insert_lc_load_dylib(d, ncmds, sizeofcmds, min_sec_fileoff, code_sig_off, dylib_path)
    return bytes(d)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--profile', choices=('core', 'full'), default='core')
    ap.add_argument('--only', help='comma-separated site stems (overrides --profile)')
    args = ap.parse_args()

    if args.only:
        only_stems = set(args.only.split(','))
    elif args.profile == 'core':
        only_stems = set(CORE_STEMS)
    else:
        only_stems = None

    OUT.mkdir(parents=True, exist_ok=True)
    addr_map = json.loads(ADDR_MAP_JSON.read_text(encoding='utf-8'))
    orig_raw = ORIG_IOS_BIN.read_bytes()
    _, _, _, _, segs = parse_macho_segs(orig_raw)

    active_sites, skipped_sites, patches = load_ios_targets(only_stems, addr_map, orig_raw, segs)
    for p in patches:
        got = list(struct.unpack_from(f'<{len(p["expect_words"])}I', orig_raw, p['file_off']))
        if got != p['expect_words']:
            raise RuntimeError(f"patch {p.get('name')}: {p['va']:#x} holds {[hex(w) for w in got]} != {[hex(w) for w in p['expect_words']]}")

    blob, stubs, origs = build_cave(active_sites)
    gen_shim_sources(active_sites, skipped_sites, origs, addr_map)
    run_datagen()
    patched = patch_macho(orig_raw, segs, active_sites, blob, stubs, patches, DYLIB_PATH)
    (OUT / 'FF EXVIUS').write_bytes(patched)

    report = {
        'profile': args.profile,
        'only': sorted(only_stems) if only_stems else 'ALL',
        'orig_sha256': sha256(orig_raw),
        'patched_sha256': sha256(patched),
        'cave': {
            'va': hex(CAVE_VA),
            'file_offset': hex(CAVE_FILE_OFF),
            'size': len(blob),
            'max': CAVE_MAX_SIZE,
            'headroom': CAVE_MAX_SIZE - len(blob),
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
    print(f"iOS static patch ({args.profile}): sites={len(active_sites)} (skipped={len(skipped_sites)}), "
          f"patches={len(patches)}, cave={len(blob)}/{CAVE_MAX_SIZE} B ({CAVE_MAX_SIZE - len(blob)} B free)")


if __name__ == '__main__':
    main()
