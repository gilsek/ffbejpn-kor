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
    'crash_guard_slb_brave_shift_update': ('symbol', '_ZN17BattleSlbFrameObj24updateBraveShiftBtnAnimeEb', 'replace'),
    'crash_guard_scene_change_null': ('symbol', '_ZN9BaseScene11changeSceneEPS_bi', 'replace'),
    'crash_guard_party_active_deck': ('symbol', '_ZN15UnitPartyCommon18onChangeActiveDeckEi', 'replace'),
    'crash_guard_party_slot_count': ('offset', '0x16ab588', 'attach'),
    'crash_guard_convert_world_space': ('symbol',
                                        '_ZNK7cocos2d4Node19convertToWorldSpaceERKNS_4Vec2E', 'replace'),
    'crash_guard_area_map_mission': ('symbol', '_ZN20ReadyForMissionScene16isEnabledAreaMapEv', 'replace'),
    'crash_guard_party_get_count': ('symbol', '_ZN17BasePartyInfoList8getCountEv', 'replace'),
    'crash_guard_shop_exchange_currency_item': ('offset', '0x19273d8', 'replace'),
    'crash_guard_battle_bg_sprite_tex': ('symbol',
                                        '_ZN12BattleBgUtil17setBattleBgSpriteEPN7cocos2d9Texture2DEiffiRKNS0_4Vec2E',
                                        'replace'),
    'crash_guard_ss_cell_add_texture': ('offset', '0x15c2634', 'attach'),
    'crash_guard_battle_bg_effect_tex': ('offset', '0x1434348', 'attach'),
    'crash_guard_battle_bg_set_tex': ('offset', '0x1446c20', 'attach'),
    'crash_guard_uul_update_user_unit_info': ('symbol',
                                             '_ZN10UnitUIList18updateUserUnitInfoEv', 'replace'),
    'crash_guard_home_update_mail_icon': ('symbol',
                                          '_ZN9HomeScene14updateMailIconEv', 'replace'),
    'crash_guard_map_update_treasure_chest_btn': ('symbol',
                                                  '_ZN14MapDrawManager22updateTreasureChestBtnEv', 'replace'),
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

    core_stems = json.loads((ROOT / 'build/ios/core_stems.json').read_text(encoding='utf-8'))
    assert 'jp_crash_guards' in core_stems
    for py_path in (ROOT / 'build/ios/patch_ios_binary.py', ROOT / 'build/ios/ios_offline_build.py'):
        py_text = py_path.read_text(encoding='utf-8')
        assert 'core_stems.json' in py_text
        assert '_load_core_stems' in py_text


def test_battle_bg_guards_match_android_and_ios():
    data = _libgame()
    elf, segs = _segments(data)
    dynsym = {s.name: s['st_value'] for s in elf.get_section_by_name('.dynsym').iter_symbols()
              if s['st_value'] and s['st_info']['type'] == 'STT_FUNC'}
    binary = _ios_binary()
    raw = binary.read_bytes() if binary.exists() else None
    c_text = (SRC / 'jp_crash_guards.c').read_text(encoding='utf-8')
    found = {site['handler']: site for _, site in _sites()}

    sprite = found['crash_guard_battle_bg_sprite_tex']
    assert sprite['kind'] == 'replace'
    assert sprite['symbol'] == '_ZN12BattleBgUtil17setBattleBgSpriteEPN7cocos2d9Texture2DEiffiRKNS0_4Vec2E'
    assert dynsym[sprite['symbol']] == 0x1446d6c
    assert _read_word(data, segs, 0x1446d6c) == 0xd101c3ff
    bl_word = _read_word(data, segs, 0x1446dc0)
    assert _plt_call_symbol(elf, data, _bl_target(bl_word, 0x1446dc0)) == \
        '_ZNK7cocos2d9Texture2D14getContentSizeEv'
    assert _read_word(data, segs, 0x1446dc4) == 0x2d420fe1

    add_tex = found['crash_guard_ss_cell_add_texture']
    assert add_tex['kind'] == 'attach'
    assert int(add_tex['offset'], 16) == 0x15c2634
    assert int(add_tex['expect'], 16) == 0xf90007f4
    assert _read_word(data, segs, 0x15c2608) == 0xaa0003f4
    assert _read_word(data, segs, 0x15c260c) == 0xb5000140
    assert _read_word(data, segs, 0x15c2634) == 0xf90007f4
    retain_bl = _read_word(data, segs, 0x15c2660)
    assert _plt_call_symbol(elf, data, _bl_target(retain_bl, 0x15c2660)) == '_ZN7cocos2d3Ref6retainEv'
    assert _read_word(data, segs, 0x15c2664) == 0xa9432274

    if raw is not None:
        assert struct.unpack_from('<I', raw, 0x23d7cc)[0] == 0xd101c3ff
        ios_bl = struct.unpack_from('<I', raw, 0x23d810)[0]
        assert _bl_target(ios_bl, 0x100000000 + 0x23d810) == 0x100d3d454
        assert struct.unpack_from('<I', raw, 0x7963b8)[0] == 0xaa0003f4
        assert struct.unpack_from('<I', raw, 0x7963bc)[0] == 0xb5000140
        assert struct.unpack_from('<I', raw, 0x7963e4)[0] == 0x91010260
        assert struct.unpack_from('<I', raw, 0x7963e8)[0] == 0xaa1403e1

    assert 'exvkr_h_crash_guard_battle_bg_sprite_tex' in c_text
    assert 'exvkr_h_crash_guard_ss_cell_add_texture' in c_text
    assert '_ZN7cocos2d9Texture2DC1Ev' in c_text
    assert 'c->x[20]' in c_text

    effect_tex = found['crash_guard_battle_bg_effect_tex']
    assert effect_tex['kind'] == 'attach'
    assert int(effect_tex['offset'], 16) == 0x1434348
    assert int(effect_tex['expect'], 16) == 0xb40004c9
    assert _read_word(data, segs, 0x1434288) == 0xaa0003f6
    assert _read_word(data, segs, 0x1434348) == 0xb40004c9
    assert _read_word(data, segs, 0x1434350) == 0xaa1603e0
    eff_bl = _read_word(data, segs, 0x1434354)
    assert _plt_call_symbol(elf, data, _bl_target(eff_bl, 0x1434354)) == \
        '_ZNK7cocos2d9Texture2D14getContentSizeEv'

    set_tex = found['crash_guard_battle_bg_set_tex']
    assert set_tex['kind'] == 'attach'
    assert int(set_tex['offset'], 16) == 0x1446c20
    assert int(set_tex['expect'], 16) == 0xaa0003f6
    assert dynsym['_ZN12BattleBgUtil11setBattleBgEiiffi'] == 0x1446bac
    assert _read_word(data, segs, 0x1446bac) == 0xd10203ff
    assert _bl_target(_read_word(data, segs, 0x1446c1c), 0x1446c1c) == 0x15a2794
    assert _read_word(data, segs, 0x1446c20) == 0xaa0003f6
    assert _read_word(data, segs, 0x1446c30) == 0xaa1603e0
    set_bl = _read_word(data, segs, 0x1446c34)
    assert _plt_call_symbol(elf, data, _bl_target(set_bl, 0x1446c34)) == \
        '_ZNK7cocos2d9Texture2D14getContentSizeEv'
    assert _read_word(data, segs, 0x1446c38) == 0x2d420fe1

    if raw is not None:
        assert struct.unpack_from('<I', raw, 0x1bdad0)[0] == 0xb40002e9
        assert struct.unpack_from('<I', raw, 0x1bdad8)[0] == 0xaa1603e0
        assert _bl_target(struct.unpack_from('<I', raw, 0x1bdadc)[0],
                          0x100000000 + 0x1bdadc) == 0x100d3d454
        assert struct.unpack_from('<I', raw, 0x23d6bc)[0] == 0xd10143ff
        assert struct.unpack_from('<I', raw, 0x23d72c)[0] == 0xaa0003f6
        assert _bl_target(struct.unpack_from('<I', raw, 0x23d748)[0],
                          0x100000000 + 0x23d748) == 0x10023d7cc
        assert struct.unpack_from('<I', raw, 0x23d770)[0] == 0xaa1603e0
        assert _bl_target(struct.unpack_from('<I', raw, 0x23d774)[0],
                          0x100000000 + 0x23d774) == 0x100d3d454
        assert struct.unpack_from('<I', raw, 0xd3d2a4)[0] == 0xd10103ff
        assert _bl_target(struct.unpack_from('<I', raw, 0xd3d2bc)[0],
                          0x100000000 + 0xd3d2bc) == 0x100d53694
        assert struct.unpack_from('<I', raw, 0xd3d2cc)[0] == 0xf802427f
        assert struct.unpack_from('<I', raw, 0xd3d2d0)[0] == 0xf803427f
        assert struct.unpack_from('<I', raw, 0xd3d2d4)[0] == 0xf802c27f
        assert _bl_target(struct.unpack_from('<I', raw, 0xd3d2d8)[0],
                          0x100000000 + 0xd3d2d8) == 0x100d3616c

    assert 'exvkr_h_crash_guard_battle_bg_effect_tex' in c_text
    assert 'exvkr_h_crash_guard_battle_bg_set_tex' in c_text
    assert 'c->x[22]' in c_text
    assert 'c->x[9]' in c_text
    assert 'battle_bg dummy texture unavailable' in c_text

    addr_map = json.loads(IOS_MAP.read_text(encoding='utf-8'))
    ctor = addr_map['symbols']['_ZN7cocos2d9Texture2DC1Ev']
    assert ctor['status'] == 'verified'
    assert ctor['ios_va'] == '0x100d3d2a4'
    assert ctor['ios_expect'] == '0xd10103ff'
    match_text = (ROOT / 'build/ios/match_static_patch.py').read_text(encoding='utf-8')
    assert "'_ZN7cocos2d9Texture2DC1Ev'" in match_text


def test_slb_frame_guard_matches_target_menu_on_both_platforms():
    android = _libgame()
    elf, segs = _segments(android)
    sym = '_ZN17BattleSlbFrameObj24updateBraveShiftBtnAnimeEb'
    addr = elf.get_section_by_name('.dynsym').get_symbol_by_name(sym)[0]['st_value']
    assert addr == 0x132cbd0
    assert _read_word(android, segs, addr) == 0xf81c0ff7
    assert _read_word(android, segs, addr + 0x18) == 0xf9404800
    assert _read_word(android, segs, 0x16006a4) == 0xf9434260
    for va, op, expected in ((0x16006ac, 0x94000000, '_ZN17BattleSlbFrameObj6updateEb'),
                             (0x132cbcc, 0x14000000, sym)):
        word = _read_word(android, segs, va)
        assert word & 0xfc000000 == op
        assert _plt_call_symbol(elf, android, _bl_target(word, va)) == expected
    binary = _ios_binary()
    if not binary.exists():
        pytest.skip(f'{binary} not present')
    ios = binary.read_bytes()
    entry = json.loads(IOS_MAP.read_text(encoding='utf-8'))['symbols'][sym]
    assert int(entry['ios_off'], 16) == 0x934b98
    assert struct.unpack_from('<III', ios, 0x91bcac) == (0xf9430e60, 0x52800021, 0x940063b8)
    assert struct.unpack_from('<II', ios, 0x934b94) == (0x14000001, 0xa9bb67fa)
    assert struct.unpack_from('<III', ios, 0x934bbc) == (0xf8490ec0, 0xf9400008, 0xf940b908)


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
    for handler in ('crash_guard_slb_brave_shift_update', 'rm_noscene_update',
                    'crash_guard_battle_bg_sprite_tex', 'crash_guard_ss_cell_add_texture',
                    'crash_guard_battle_bg_effect_tex', 'crash_guard_battle_bg_set_tex',
                    'crash_guard_parse_list_strtok_null',
                    'crash_guard_aimst_get_act_term_list_short'):
        assert any(s['handler'] == handler for s in sites), f'{handler} missing from iOS core sites'
    assert len(sites) >= 87
    _, cave_src = pib.cave_source(sites)
    assert 'stub_' in cave_src
    assert len(sites) * 44 + 256 < pib.EXVCAVE_SIZE
    assert len(sites) * 44 + 256 < pib.INLINE_CAVE_MAX_SIZE


def test_uul_update_user_unit_info_guard_matches_android_and_ios():
    data = _libgame()
    elf, segs = _segments(data)
    dynsym = {s.name: s['st_value'] for s in elf.get_section_by_name('.dynsym').iter_symbols()
              if s['st_value'] and s['st_info']['type'] == 'STT_FUNC'}
    binary = _ios_binary()
    raw = binary.read_bytes() if binary.exists() else None
    c_text = (SRC / 'jp_crash_guards.c').read_text(encoding='utf-8')
    found = {site['handler']: site for _, site in _sites()}

    site = found['crash_guard_uul_update_user_unit_info']
    assert site['kind'] == 'replace'
    assert site['symbol'] == '_ZN10UnitUIList18updateUserUnitInfoEv'
    assert dynsym[site['symbol']] == 0x14d05cc
    assert _read_word(data, segs, 0x14d05cc) == 0xf81d0ff5
    assert _read_word(data, segs, 0x14d05e0) == 0xf9401808
    assert _read_word(data, segs, 0x14d05e8) == 0xf9409115
    assert _read_word(data, segs, 0x14d05ec) == 0xf9408513
    assert _read_word(data, segs, 0x14d0600) == 0xf9403908
    assert _read_word(data, segs, 0x14d060c) == 0xf9410d08
    assert dynsym['_ZN6UnitUI14updateUnitInfoEP12UnitInfoBase'] == 0x1474934
    assert _read_word(data, segs, 0x1474934) == 0xf9012401
    assert _read_word(data, segs, 0x1474940) == 0xf9412400

    if raw is not None:
        assert struct.unpack_from('<I', raw, 0x6da7d4)[0] == 0xb40003a0
        assert struct.unpack_from('<I', raw, 0x6da7e8)[0] == 0xf9401808
        assert struct.unpack_from('<I', raw, 0x6da7f0)[0] == 0xf9409115
        assert struct.unpack_from('<I', raw, 0x6da7f4)[0] == 0xf9408513
        assert struct.unpack_from('<I', raw, 0x6da804)[0] == 0xf9403908
        assert struct.unpack_from('<I', raw, 0x6da814)[0] == 0xf9410d08
        assert _bl_target(struct.unpack_from('<I', raw, 0x6da7f8)[0],
                          0x100000000 + 0x6da7f8) == 0x1005e8efc
        assert _bl_target(struct.unpack_from('<I', raw, 0x6da824)[0],
                          0x100000000 + 0x6da824) == 0x1005eb5b0
        assert _bl_target(struct.unpack_from('<I', raw, 0x6da830)[0],
                          0x100000000 + 0x6da830) == 0x1005356f4
        assert struct.unpack_from('<I', raw, 0x5356f4)[0] == 0xf9012401

    assert 'exvkr_h_crash_guard_uul_update_user_unit_info' in c_text
    assert 'ui + 0x248' in c_text
    assert 'vtbl + 0x218u' in c_text
    assert 'CG_VTBL_LO' in c_text
    assert 'CG_TEXT_LO' in c_text

    addr_map = json.loads(IOS_MAP.read_text(encoding='utf-8'))
    entry = addr_map['symbols']['_ZN10UnitUIList18updateUserUnitInfoEv']
    assert entry['status'] == 'verified'
    assert entry['ios_va'] == '0x1006da7d4'
    assert entry['ios_expect'] == '0xb40003a0'
    match_text = (ROOT / 'build/ios/match_static_patch.py').read_text(encoding='utf-8')
    assert "'_ZN10UnitUIList18updateUserUnitInfoEv'" in match_text


def test_mail_and_treasure_chest_guards_match_android_and_ios():
    data = _libgame()
    elf, segs = _segments(data)
    dynsym = {s.name: s['st_value'] for s in elf.get_section_by_name('.dynsym').iter_symbols()
              if s['st_value'] and s['st_info']['type'] == 'STT_FUNC'}
    binary = _ios_binary()
    raw = binary.read_bytes() if binary.exists() else None
    c_text = (SRC / 'jp_crash_guards.c').read_text(encoding='utf-8')
    found = {site['handler']: site for _, site in _sites()}

    mail = found['crash_guard_home_update_mail_icon']
    assert mail['kind'] == 'replace'
    assert mail['symbol'] == '_ZN9HomeScene14updateMailIconEv'
    assert dynsym[mail['symbol']] == 0x1656504
    assert _read_word(data, segs, 0x1656504) == 0xf81e0ff3
    assert _read_word(data, segs, 0x165651c) == 0xf943a660  # ldr x0, [x19, #0x748]
    assert _read_word(data, segs, 0x1656544) == 0xf943aa60  # ldr x0, [x19, #0x750]
    assert _read_word(data, segs, 0x1656564) == 0xf943ae60  # ldr x0, [x19, #0x758]
    assert dynsym['_ZN12SpriteButton12setIsVisibleEb'] == 0x158a4e4
    assert _read_word(data, segs, 0x158a500) == 0xf941b280  # ldr x0, [x20, #0x360]
    assert _read_word(data, segs, 0x158a514) == 0xf941ba80  # ldr x0, [x20, #0x370]
    assert dynsym['_ZN12SpriteButton11setIsEnableEb'] == 0x158ac58
    assert _read_word(data, segs, 0x158ac88) == 0xf941c260  # ldr x0, [x19, #0x380]

    chest = found['crash_guard_map_update_treasure_chest_btn']
    assert chest['kind'] == 'replace'
    assert chest['symbol'] == '_ZN14MapDrawManager22updateTreasureChestBtnEv'
    assert dynsym[chest['symbol']] == 0x1581e04
    assert _read_word(data, segs, 0x1581e04) == 0xa9be4ff4
    assert _read_word(data, segs, 0x1581e2c) == 0xf9534260  # ldr x0, [x19, #0x2680]
    assert _read_word(data, segs, 0x1581e38) == 0xf952e660  # ldr x0, [x19, #0x25c8]
    assert _read_word(data, segs, 0x1581e58) == 0xf952ea60  # ldr x0, [x19, #0x25d0]

    if raw is not None:
        assert struct.unpack_from('<I', raw, 0x6d4110)[0] == 0xa9be4ff4
        assert struct.unpack_from('<I', raw, 0x6d4128)[0] == 0xf9437260  # ldr x0, [x19, #0x6e0]
        assert struct.unpack_from('<I', raw, 0x6d4150)[0] == 0xf9437660  # ldr x0, [x19, #0x6e8]
        assert struct.unpack_from('<I', raw, 0x6d4170)[0] == 0xf9437a60  # ldr x0, [x19, #0x6f0]
        assert struct.unpack_from('<I', raw, 0x0e8898)[0] == 0xf9418680  # ldr x0, [x20, #0x308]
        assert struct.unpack_from('<I', raw, 0x0e88ac)[0] == 0xf9418e80  # ldr x0, [x20, #0x318]
        assert struct.unpack_from('<I', raw, 0x0e8cc8)[0] == 0xf9419680  # ldr x0, [x20, #0x328]
        assert struct.unpack_from('<I', raw, 0x7c2f3c)[0] == 0xa9be4ff4
        assert struct.unpack_from('<I', raw, 0x7c2f64)[0] == 0xf9534260  # ldr x0, [x19, #0x2680]
        assert struct.unpack_from('<I', raw, 0x7c2f70)[0] == 0xf952e660  # ldr x0, [x19, #0x25c8]
        assert struct.unpack_from('<I', raw, 0x7c2f90)[0] == 0xf952ea60  # ldr x0, [x19, #0x25d0]

    for tok in ('cg_sprite_btn_ok', '0x308u', '0x318u', '0x328u', '0x360u', '0x370u', '0x380u',
                'EXVKR_SCENE_OFF(0x748u)', 'EXVKR_SCENE_OFF(0x750u)', 'EXVKR_SCENE_OFF(0x758u)',
                '0x25c8u', '0x25d0u', '0x2680u'):
        assert tok in c_text, f'missing {tok} in jp_crash_guards.c'

    addr_map = json.loads(IOS_MAP.read_text(encoding='utf-8'))
    for sym, va in (
        ('_ZN9HomeScene14updateMailIconEv', '0x1006d4110'),
        ('_ZN14MapDrawManager22updateTreasureChestBtnEv', '0x1007c2f3c'),
    ):
        entry = addr_map['symbols'][sym]
        assert entry['status'] == 'verified'
        assert entry['ios_va'] == va
        assert entry['ios_expect'] == '0xa9be4ff4'


def test_parse_list_strtok_null_guard_matches_android_and_ios():
    data = _libgame()
    elf, segs = _segments(data)
    binary = _ios_binary()
    raw = binary.read_bytes() if binary.exists() else None
    c_text = (SRC / 'jp_crash_guards.c').read_text(encoding='utf-8')
    found = {site['handler']: site for _, site in _sites()}

    site = found['crash_guard_parse_list_strtok_null']
    assert site['kind'] == 'replace'
    assert int(site['offset'], 16) == 0x159a314
    assert int(site['expect'], 16) == 0xaa0003e1

    assert _plt_call_symbol(elf, data, _bl_target(_read_word(data, segs, 0x159a310), 0x159a310)) == 'strtok'
    assert _read_word(data, segs, 0x159a314) == 0xaa0003e1
    assert _read_word(data, segs, 0x159a388) == 0xb4000400  # cbz x0, #0x159a408
    assert _read_word(data, segs, 0x159a408) == 0x394083e8  # ldrb w8, [sp, #0x20]

    if raw is not None:
        assert _bl_target(struct.unpack_from('<I', raw, 0x680168)[0], 0x100000000 + 0x680168) == 0x100f47520
        assert struct.unpack_from('<I', raw, 0x68016c)[0] == 0xaa0003e1
        assert struct.unpack_from('<I', raw, 0x68028c)[0] == 0xb4000880  # cbz x0, #0x10068039c
        assert struct.unpack_from('<I', raw, 0x68039c)[0] == 0x39c0dfe8  # ldrsb w8, [sp, #0x37]

    assert 'exvkr_h_crash_guard_parse_list_strtok_null' in c_text
    assert '0x0159a408ULL' in c_text
    assert '0x0068039cULL' in c_text

    addr_map = json.loads(IOS_MAP.read_text(encoding='utf-8'))
    entry = {x['label']: x for x in addr_map['in_func_offsets']}[
        'site:jp_crash_guards.json:crash_guard_parse_list_strtok_null'
    ]
    assert entry['status'] == 'verified'
    assert entry['ios_va'] == '0x10068016c'
    assert entry['ios_expect'] == '0xaa0003e1'


def test_aimst_get_act_term_list_short_guard_matches_android_and_ios():
    data = _libgame()
    elf, segs = _segments(data)
    dynsym = {s.name: s['st_value'] for s in elf.get_section_by_name('.dynsym').iter_symbols()
              if s['st_value'] and s['st_info']['type'] == 'STT_FUNC'}
    binary = _ios_binary()
    raw = binary.read_bytes() if binary.exists() else None
    c_text = (SRC / 'jp_crash_guards.c').read_text(encoding='utf-8')
    found = {site['handler']: site for _, site in _sites()}

    site = found['crash_guard_aimst_get_act_term_list_short']
    assert site['kind'] == 'replace'
    assert int(site['offset'], 16) == 0x1c628e8
    assert int(site['expect'], 16) == 0xf94027e1

    assert dynsym['_ZN5AIMst14getActTermListEv'] == 0x1c627e0
    assert _plt_call_symbol(elf, data, _bl_target(_read_word(data, segs, 0x1c628b4), 0x1c628b4)) == '_ZN6AITermC1Ev'
    assert _plt_call_symbol(elf, data, _bl_target(_read_word(data, segs, 0x1d8e128), 0x1d8e128)) == \
        '_ZN7cocos2d3Ref11autoreleaseEv'
    assert _plt_call_symbol(elf, data, _bl_target(_read_word(data, segs, 0x1c628d4), 0x1c628d4)) == \
        '_ZN11CommonUtils9parseListERKNSt6__ndk112basic_stringIcNS0_11char_traitsIcEENS0_9allocatorIcEEEES8_'
    assert _read_word(data, segs, 0x1c628e8) == 0xf94027e1  # ldr x1, [sp, #0x48]
    assert _read_word(data, segs, 0x1c62914) == 0x91006101  # add x1, x8, #0x18
    assert _read_word(data, segs, 0x1c62948) == 0xf94027f5  # ldr x21, [sp, #0x48]
    assert _read_word(data, segs, 0x1c6294c) == 0xb4fffa15  # cbz x21, #0x1c6288c
    assert _read_word(data, segs, 0x1c6288c) == 0xa94623f5  # ldp x21, x8, [sp, #0x60]

    if raw is not None:
        assert struct.unpack_from('<I', raw, 0x19e0cc)[0] == 0xd10343ff  # sub sp, sp, #0xd0
        assert _bl_target(struct.unpack_from('<I', raw, 0x19e16c)[0], 0x10019e16c) == 0x10074a98c
        assert _bl_target(struct.unpack_from('<I', raw, 0x74a93c)[0], 0x10074a93c) == 0x100d537e8
        assert _bl_target(struct.unpack_from('<I', raw, 0x19e18c)[0], 0x10019e18c) == 0x1006800cc
        assert struct.unpack_from('<I', raw, 0x19e1a0)[0] == 0xf9402be8  # ldr x8, [sp, #0x50]
        assert struct.unpack_from('<I', raw, 0x19e1ec)[0] == 0x39c0bd09  # ldrsb w9, [x8, #0x2f]
        assert struct.unpack_from('<I', raw, 0x19e23c)[0] == 0xf9001ff8  # str x24, [sp, #0x38]
        assert _bl_target(struct.unpack_from('<I', raw, 0x19e244)[0], 0x10019e244) == 0x100005e68
        assert struct.unpack_from('<I', raw, 0x19e248)[0] == 0x910006f7  # add x23, x23, #1

    for tok in ('exvkr_h_crash_guard_aimst_get_act_term_list_short',
                '0x50u', '0x48u', '0x0019e23cULL', '0x0019e248ULL',
                '0x01c62948ULL', '0x01c6288cULL', '0x30u'):
        assert tok in c_text, f'missing {tok} in jp_crash_guards.c'

    addr_map = json.loads(IOS_MAP.read_text(encoding='utf-8'))
    entry = {x['label']: x for x in addr_map['in_func_offsets']}[
        'site:jp_crash_guards.json:crash_guard_aimst_get_act_term_list_short'
    ]
    assert entry['status'] == 'verified'
    assert entry['ios_va'] == '0x10019e1a0'
    assert entry['ios_expect'] == '0xf9402be8'

