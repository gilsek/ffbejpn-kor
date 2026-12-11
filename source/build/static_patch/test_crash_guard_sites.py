import io
import json
import struct
import subprocess
import zipfile
from pathlib import Path

import pytest
from elftools.elf.elffile import ELFFile

ROOT = Path(__file__).resolve().parents[2]
SITES = ROOT / 'build/static_patch/sites'
SRC = ROOT / 'build/static_patch/src'
APK = ROOT / 'build/out/jp_offline/orig/split_config.arm64_v8a.apk'
IOS_MAP = ROOT / 'build/ios/ios_addr_map.json'
IOS_BIN_REL = 'build/ios_probe/ipa_extract/Payload/FF EXVIUS.app/FF EXVIUS'

SURVIVAL_DECK_PATCH = ('tower_lap_keep_deck', 0x1c432e8, 0x97d34806, 0xd503201f,
                       '_ZN12SurvivalUtil15removePartyDeckEv')
IOS_TEXT_OFF = 0x366974
IOS_TEXT_EXPECT = 0x97fe2e66

D1_GUARDS = {
    'crash_guard_scene_change_null': ('symbol', '_ZN9BaseScene11changeSceneEPS_bi', 'replace'),
    'crash_guard_party_active_deck': ('symbol', '_ZN15UnitPartyCommon18onChangeActiveDeckEi', 'replace'),
    'crash_guard_party_slot_count': ('offset', '0x16ab588', 'attach'),
    'crash_guard_convert_world_space': ('symbol',
                                        '_ZNK7cocos2d4Node19convertToWorldSpaceERKNS_4Vec2E', 'replace'),
    'crash_guard_area_map_mission': ('symbol', '_ZN20ReadyForMissionScene16isEnabledAreaMapEv', 'replace'),
    'crash_guard_party_get_count': ('symbol', '_ZN17BasePartyInfoList8getCountEv', 'replace'),
    'crash_guard_shop_exchange_currency_item': ('offset', '0x19273d8', 'replace'),
}


def _sites():
    out = []
    for path in sorted(SITES.glob('*.json')):
        for site in json.loads(path.read_text(encoding='utf-8')):
            if site.get('kind') == 'patch':
                continue
            out.append((path.name, site))
    return out


def _patch_sites():
    out = []
    for path in sorted(SITES.glob('*.json')):
        for site in json.loads(path.read_text(encoding='utf-8')):
            if site.get('kind') == 'patch':
                out.append((path.name, site))
    return out


def _handler_sources():
    text = {}
    for path in sorted(SRC.glob('*.c')):
        text[path.name] = path.read_text(encoding='utf-8')
    return text


def _libgame():
    if not APK.exists():
        pytest.skip(f'{APK} not present')
    with zipfile.ZipFile(APK) as z:
        return z.read('lib/arm64-v8a/libgame.so')


def _segments(data):
    elf = ELFFile(io.BytesIO(data))
    segs = []
    for seg in elf.iter_segments():
        if seg['p_type'] == 'PT_LOAD':
            segs.append((seg['p_vaddr'], seg['p_offset'], seg['p_filesz']))
    return elf, segs


def _read_word(data, segs, va):
    for vaddr, off, size in segs:
        if vaddr <= va < vaddr + size:
            return struct.unpack_from('<I', data, off + (va - vaddr))[0]
    raise AssertionError(f'{va:#x} is not inside a PT_LOAD')


def test_every_site_is_well_formed():
    seen = set()
    text = _handler_sources()
    for name, site in _sites():
        handler = site['handler']
        assert handler.isidentifier(), f'{name}: bad handler {handler!r}'
        assert handler not in seen, f'{name}: duplicate handler {handler}'
        seen.add(handler)
        assert site['kind'] in ('attach', 'replace'), f'{name} {handler}: bad kind'
        assert 'symbol' in site or 'offset' in site, f'{name} {handler}: no target'
        assert any(handler in body for body in text.values()), \
            f'{name} {handler}: handler name not used in src/*.c'
        if 'offset' in site:
            assert site.get('expect'), f'{name} {handler}: offset site without expect'


def test_every_site_target_matches_the_jp_libgame():
    data = _libgame()
    elf, segs = _segments(data)
    dynsym = {s.name: s['st_value'] for s in elf.get_section_by_name('.dynsym').iter_symbols()
              if s['st_value'] and s['st_info']['type'] == 'STT_FUNC'}
    for name, site in _sites():
        handler = site['handler']
        if 'symbol' in site:
            assert site['symbol'] in dynsym, f'{name} {handler}: {site["symbol"]} not in .dynsym'
        else:
            va = int(site['offset'], 16)
            assert _read_word(data, segs, va) == int(site['expect'], 16), \
                f'{name} {handler}: {va:#x} does not hold {site["expect"]}'


def test_patch_sites_match_jp_libgame():
    sites = _patch_sites()
    assert sites, 'no patch sites found in sites/*.json'
    if not APK.exists():
        pytest.skip(f'{APK} not present')
    data = _libgame()
    _elf, segs = _segments(data)
    for name, site in sites:
        va = int(site['offset'], 16)
        expect = site['expect']
        assert expect, f'{name} {site.get("name")}: patch site without expect'
        for i, word in enumerate(expect):
            got = _read_word(data, segs, va + 4 * i)
            assert got == int(word, 16), \
                f'{name} {site.get("name")}: {va + 4 * i:#x} holds {got:#x}, expected {word}'


def test_d1_crash_guards_are_sited():
    found = {site['handler']: site for _, site in _sites()}
    for handler, (kind, target, hook_kind) in D1_GUARDS.items():
        assert handler in found, f'{handler} missing from sites/*.json'
        site = found[handler]
        assert site['kind'] == hook_kind, f'{handler}: kind is {site["kind"]}'
        assert kind in site, f'{handler}: expected a {kind} site'
        if kind == 'symbol':
            assert site['symbol'] == target, f'{handler}: {site["symbol"]} != {target}'
        else:
            assert int(site['offset'], 16) == int(target, 16), f'{handler}: offset {site["offset"]}'


def test_d1_crash_guards_are_verified_on_ios():
    if not IOS_MAP.exists():
        pytest.skip(f'{IOS_MAP} not present')
    data = json.loads(IOS_MAP.read_text(encoding='utf-8'))
    symbols = data['symbols']
    offsets = {entry['label']: entry for entry in data['in_func_offsets']}
    for handler, (kind, target, _hook) in D1_GUARDS.items():
        if kind == 'symbol':
            assert target in symbols, f'{target} missing from ios_addr_map.json symbols'
            entry = symbols[target]
            assert entry['status'] == 'verified', f'{target}: status {entry["status"]}'
            assert entry.get('ios_va'), f'{target}: missing ios_va'
            assert entry.get('ios_expect'), f'{target}: missing ios_expect'
        else:
            label = f'site:jp_crash_guards.json:{handler}'
            assert label in offsets, f'{label} missing from ios_addr_map.json in_func_offsets'
            entry = offsets[label]
            assert entry['status'] == 'verified', f'{label}: status {entry["status"]}'
            assert entry.get('ios_va'), f'{label}: missing ios_va'
            assert entry.get('ios_expect'), f'{label}: missing ios_expect'
    for helper in (
        '_ZN14MissionMstList6sharedEv',
        '_ZN14MissionMstList13getMissionMstEi',
        '_ZN14ScrlObjectList8getCountEv',
        '_ZN14ScrlObjectList9getObjectEi',
    ):
        assert symbols.get(helper, {}).get('status') == 'verified'
        assert symbols[helper].get('ios_va')


def test_d1_guards_are_enabled_on_apple_with_ios_offsets():
    text = (SRC / 'jp_crash_guards.c').read_text(encoding='utf-8')
    for handler in D1_GUARDS:
        assert f'int exvkr_h_{handler}(exvkr_ctx *c)' in text
        stub = f'int exvkr_h_{handler}(exvkr_ctx *c) {{ (void)c; return 0; }}'
        assert stub not in text
    assert 'EXVKR_SCENE_OFF(0x578)' in text
    assert 'EXVKR_SCENE_OFF(0x5b0)' in text
    assert 'EXVKR_PTR(0x15eda18)' in text


def _plt_call_symbol(elf, data, stub_va):
    plt = elf.get_section_by_name('.plt')
    base = plt['sh_offset'] + (stub_va - plt['sh_addr'])
    adrp, ldr = struct.unpack_from('<II', data, base)
    assert (adrp & 0x9f000000) == 0x90000000, hex(adrp)
    imm = ((((adrp >> 5) & 0x7ffff) << 2) | ((adrp >> 29) & 3)) << 12
    page = (stub_va & ~0xfff) + imm
    assert (ldr & 0xffc00000) == 0xf9400000, hex(ldr)
    got = page + ((ldr >> 10) & 0xfff) * 8
    dynsym = elf.get_section_by_name('.dynsym')
    for rel in elf.get_section_by_name('.rela.plt').iter_relocations():
        if rel['r_offset'] == got:
            return dynsym.get_symbol(rel['r_info_sym']).name
    return None


def _bl_target(word, va):
    imm = word & 0x3ffffff
    if imm & 0x2000000:
        imm -= 1 << 26
    return va + imm * 4


def _ios_binary():
    cand = ROOT / IOS_BIN_REL
    if cand.exists():
        return cand
    try:
        common = subprocess.check_output(['git', 'rev-parse', '--git-common-dir'], cwd=ROOT,
                                         text=True, stderr=subprocess.DEVNULL).strip()
        alt = (ROOT / common).resolve().parent / IOS_BIN_REL
        if alt.exists():
            return alt
    except Exception:
        pass
    return cand


def test_tower_lap_deck_patch_targets_the_jp_libgame():
    name, va, expect, new, symbol = SURVIVAL_DECK_PATCH
    site = None
    for s in json.loads((SITES / 'jp_survival.json').read_text(encoding='utf-8')):
        if s.get('kind') == 'patch' and s.get('name') == name:
            site = s
    assert site is not None, f'{name} missing from jp_survival.json'
    assert int(site['offset'], 16) == va
    assert [int(w, 16) for w in site['expect']] == [expect]
    assert [int(w, 16) for w in site['words']] == [new]
    data = _libgame()
    elf, segs = _segments(data)
    assert _read_word(data, segs, va) == expect
    dynsym = {s.name: s['st_value'] for s in elf.get_section_by_name('.dynsym').iter_symbols()
              if s['st_value'] and s['st_info']['type'] == 'STT_FUNC'}
    assert _plt_call_symbol(elf, data, _bl_target(expect, va)) == symbol
    assert (new & 0xfc000000) != 0x94000000


def test_tower_lap_deck_patch_is_verified_on_ios():
    label = 'patch:jp_survival.json:tower_lap_keep_deck'
    data = json.loads(IOS_MAP.read_text(encoding='utf-8'))
    entry = {x['label']: x for x in data['in_func_offsets']}.get(label)
    assert entry is not None, f'{label} missing from ios_addr_map.json'
    assert entry['status'] == 'verified'
    assert int(entry['ios_va'], 16) == 0x100000000 + IOS_TEXT_OFF
    assert int(entry['ios_expect'], 16) == IOS_TEXT_EXPECT
    binary = _ios_binary()
    if not binary.exists():
        pytest.skip(f'{binary} not present')
    raw = binary.read_bytes()
    off = IOS_TEXT_OFF
    assert struct.unpack_from('<I', raw, off)[0] == IOS_TEXT_EXPECT
    assert _bl_target(IOS_TEXT_EXPECT, 0x100000000 + off) == 0x1002f230c
    assert struct.unpack_from('<I', raw, off - 4)[0] == 0x39166268


def test_shop_exchange_currency_guard_matches_android_and_ios():
    cases = [
        ('crash_guard_shop_exchange_currency_item', 0x19273d8, 0x1927504, 0x19273b4, 0x54000a88, 0xf9432268,
         0x6fe058, 0x6fe11c, 0x6fe04c, 0x54000682, 0xf942ea68, '0x1927504u', '0x6fe11cu'),
        ('crash_guard_shop_exchange_currency_layout', 0x19267b8, 0x19268e4, 0x1926794, 0x54000a88, 0xaa1503e0,
         0x6fd6e4, 0x6fd7a8, 0x6fd6d8, 0x54000682, 0xaa1503e0, '0x19268e4u', '0x6fd7a8u'),
    ]
    data = _libgame()
    elf, segs = _segments(data)
    binary = _ios_binary()
    raw = binary.read_bytes() if binary.exists() else None
    c_text = (SRC / 'jp_crash_guards.c').read_text(encoding='utf-8')

    for handler, and_off, and_safe, and_br_off, and_br_word, and_safe_word, \
            ios_off, ios_safe, ios_br_off, ios_br_word, ios_safe_word, \
            c_and_macro, c_ios_macro in cases:
        site = next((s for _, s in _sites() if s['handler'] == handler), None)
        assert site is not None
        assert site['kind'] == 'replace'
        assert int(site['offset'], 16) == and_off
        assert int(site['expect'], 16) == 0xf9400008

        assert _read_word(data, segs, and_off) == 0xf9400008
        bl_word = _read_word(data, segs, and_off - 4)
        assert _plt_call_symbol(elf, data, _bl_target(bl_word, and_off - 4)) == '_ZN9GameUtils10getItemMstEii'
        assert _read_word(data, segs, and_br_off) == and_br_word
        assert _read_word(data, segs, and_safe) == and_safe_word

        if raw is not None:
            assert struct.unpack_from('<I', raw, ios_off)[0] == 0xf9400008
            ios_bl = struct.unpack_from('<I', raw, ios_off - 4)[0]
            assert _bl_target(ios_bl, 0x100000000 + ios_off - 4) == 0x1000ebe30
            assert struct.unpack_from('<I', raw, ios_br_off)[0] == ios_br_word
            assert struct.unpack_from('<I', raw, ios_safe)[0] == ios_safe_word

        assert c_and_macro in c_text
        assert c_ios_macro in c_text

    for py_path in (ROOT / 'build/ios/patch_ios_binary.py', ROOT / 'build/ios/ios_offline_build.py'):
        py_text = py_path.read_text(encoding='utf-8')
        assert "'jp_crash_guards'" in py_text


def test_ios_core_profile_cave_fits():
    import sys
    ios_dir = str(ROOT / 'build/ios')
    if ios_dir not in sys.path:
        sys.path.insert(0, ios_dir)
    import patch_ios_binary as pib

    binary = _ios_binary()
    if not binary.exists():
        pytest.skip(f'{binary} not present')
    raw = bytearray(binary.read_bytes())
    _, _, _, _, segs = pib.parse_macho_segs(raw)
    addr_map = json.loads((ROOT / 'build/ios/ios_addr_map.json').read_text(encoding='utf-8'))
    sites, patches, skipped = pib.load_ios_targets(pib.CORE_STEMS, addr_map, raw, segs)
    assert any(s['handler'] == 'crash_guard_shop_exchange_currency_item' for s in sites)
    assert any(s['handler'] == 'crash_guard_shop_exchange_currency_layout' for s in sites)
    assert len(sites) >= 87
    _, cave_src = pib.cave_source(sites)
    assert 'stub_' in cave_src
    assert len(sites) * 44 + 256 < pib.CAVE_MAX_SIZE

