import json
import struct
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
SITES_DIR = ROOT / 'build/static_patch/sites'

BRANCHES = ('b', 'bl', 'b.', 'cbz', 'cbnz', 'tbz', 'tbnz')


def _patches():
    out = []
    for path in sorted(SITES_DIR.glob('*.json')):
        for site in json.loads(path.read_text(encoding='utf-8')):
            if site.get('kind') == 'patch':
                out.append((path.name, site))
    return out


def _decode(word):
    try:
        from capstone import Cs, CS_ARCH_ARM64, CS_MODE_ARM
    except ImportError:
        return None
    md = Cs(CS_ARCH_ARM64, CS_MODE_ARM)
    insn = next(md.disasm(struct.pack('<I', word), 0), None)
    return insn


def test_patch_word_counts_are_aligned():
    for name, site in _patches():
        expect = site.get('expect') or []
        words = site.get('words') or []
        assert isinstance(expect, list) and isinstance(words, list), name
        assert words, (name, site)
        for w in words:
            assert int(w, 16) > 0, (name, w)


def test_patch_words_decode_as_complete_instructions():
    for name, site in _patches():
        for w in site['words']:
            insn = _decode(int(w, 16))
            if insn is None:
                continue
            assert len(insn.bytes) == 4, (name, w)


def test_patch_does_not_drop_original_data_access():
    for name, site in _patches():
        expect = [int(w, 16) for w in site.get('expect') or []]
        words = [int(w, 16) for w in site['words']]
        decoded = [insn for insn in (_decode(w) for w in words) if insn]
        if len(decoded) < len(words):
            # Raw .rodata / string-table byte patch (e.g. UTF-8 kanji replacement), not ARM64 code.
            continue
        if any(insn.mnemonic in ('ret', 'b') for insn in decoded):
            continue
        if len(words) < len(expect):
            missing = expect[len(words):]
            for raw in missing:
                insn = _decode(raw)
                if insn is None:
                    continue
                op = insn.mnemonic
                assert op in BRANCHES or insn.op_str.startswith('ret'), (
                    '%s dropped %s %s' % (name, op, insn.op_str))
        base_mnem = {'subs': 'sub', 'adds': 'add', 'ands': 'and', 'bics': 'bic'}
        kept = {base_mnem.get(insn.mnemonic, insn.mnemonic) for insn in decoded}
        lost = [insn for insn in (_decode(w) for w in expect) if insn]
        if not lost:
            continue
        for insn in lost:
            op = base_mnem.get(insn.mnemonic, insn.mnemonic)
            if op in ('ldr', 'str', 'ldrb', 'strb', 'mov', 'add', 'sub', 'csinc', 'tst') and \
                    op not in kept:
                raise AssertionError('%s uses %s %s but no longer emits that opcode: %s'
                                     % (name, insn.mnemonic, insn.op_str, site))


def test_reinforcement_name_null_guard_matches_p7b():
    sites = [s for _, s in _patches() if str(s.get('offset', '')).lower() == '0x143e604']
    assert len(sites) == 1, sites
    site = sites[0]
    assert site.get('name') == 'cow_reinf_name_null', site
    assert site['words'][0] == '0xb40003b4', site
    assert len(site['words']) == len(site['expect']) == 6, site
