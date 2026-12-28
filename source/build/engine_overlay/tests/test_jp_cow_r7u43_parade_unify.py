from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
SRC = ROOT / 'build/static_patch/src/jp_cow.c'
RFM = ROOT / 'build/static_patch/src/jp_cow_rfm.inc'
TABLE = ROOT / 'build/out/cow_ref/r7/r7u43_slot_access_table.md'


def _rfm():
    return RFM.read_text(encoding='utf-8')


def _src():
    return SRC.read_text(encoding='utf-8')


def test_beast_helper_uses_parade_vtable_slots():
    rfm = _rfm()
    helper = rfm.split('static void *cow_rfm_beast_deck_target', 1)[1].split('\n}\n', 1)[0]
    assert '_ZN21UserBeastDeckInfoList19getObjectWithDeckNoEi' in helper
    assert 'count <= COW_DECK_NO' in helper
    get_vt = rfm.split('static int cow_rfm_beast_get_vt', 1)[1].split('\n}\n', 1)[0]
    assert 'vt[0x20 / 8]' in get_vt
    set_vt = rfm.split('static void cow_rfm_beast_set_vt', 1)[1].split('\n}\n', 1)[0]
    assert 'vt[0x18 / 8]' in set_vt
    deck_no = rfm.split('static int cow_rfm_beast_deck_no', 1)[1].split('\n}\n', 1)[0]
    assert 'vt[0x50 / 8]' in deck_no
    # no fallback to decks 0-15 when the deck-16 object is missing
    assert 'no deck 0-15 fallback' in helper


def test_touch_and_equip_flags_use_parade_get_unit_ui():
    rfm = _rfm()
    for fn in ('cow_rfm_touch_party6', 'cow_rfm_equip_flags'):
        body = rfm.split('static int %s' % fn if fn.endswith('6') else 'static void %s' % fn, 1)[1].split('\n}\n', 1)[0]
        parade = body.index('_ZN22ParadeUnitPartyScrlObj9getUnitUiEi')
        base = body.find('_ZN16UnitPartyScrlObj9getUnitUiEi')
        assert parade >= 0, fn
        assert base == -1 or parade < base, fn


def test_touch_party6_handles_all_6_units_and_beasts():
    rfm = _rfm()
    body = rfm.split('static int cow_rfm_touch_party6', 1)[1].split('\n}\n', 1)[0]
    assert 'for (i = 0; i < 6; i++)' in body
    assert '_ZN22ParadeUnitPartyScrlObj10getBeastUiEi' in body
    assert '_ZN18ParadePartyBeastUI11getTouchTagEv' in body
    assert 'rfm: touch unit slot=%d' in body
    assert 'rfm: touch beast slot=%d' in body


def test_scrl_tag_formula_is_parade():
    rfm = _rfm()
    body = rfm.split('static void cow_rfm_set_scrl_list', 1)[1].split('\n}\n', 1)[0]
    assert 'int base = *(int *)(g + COW_RFM_AREA_OFF);' in body
    assert 'COW_DECK_NO * 6' not in body
    assert 'base + 5' in body
    assert 'base + 0xcd' in body
    assert 'COW_DECK_NO * 5' not in body


def test_party_name_label_uses_parade_getter_symbol():
    rfm = _rfm()
    body = rfm.split('static void cow_rfm_hide_party_name', 1)[1].split('\n}\n', 1)[0]
    assert '_ZNK22ParadeUnitPartyScrlObj17getPartyNameLabelEv' in body
    assert 'hide party name skipped label NULL' in body


def test_battle_name_gate_opens_for_rfm_departure():
    src = _src()
    active = src.split('static int cow_cow_party_active(void)', 1)[1].split('\n}\n', 1)[0]
    assert 'g_cow_depart_started || g_cow_depart_type_pending' in active
    assert 'cow_cow_mission_band_active()' in active
    band = src.split('static int cow_cow_mission_band_active(void)', 1)[1].split('\n}\n', 1)[0]
    assert 'return cow_mid_in_band(live);' in band
    assert 'mid >= 98000000 && mid <= 98009999' in src
    assert 'int live = cow_battle_state_mid_raw();' in band
    raw = src.split('static int cow_battle_state_mid_raw(void) {', 1)[1].split('\n}', 1)[0]
    assert '_ZN11BattleState6sharedEv' in raw
    # DVR slot11 check stays in place
    assert 'cow_slot11_is_current("temporaryInstance", g_cow_slot11_deck)' in active


def test_linked_beast_chain_instrumentation_present():
    src = _src()
    link = src.split('int exvkr_h_cow_dvr_link_info(exvkr_ctx *c)', 1)[1].split('\n}\n', 1)[0]
    assert 'linkedBeast setPartyDeckLinkedInfo orig=%d forced=%d lr=0x%lx' in link
    assert 'c->x[0] = COW_DECK_NO;' in link
    rfm = _rfm()
    assert 's0: depart beast16 linkDeck=%d beasts=' in rfm
    assert 's0: battle_name pos=5 beasts=' in src


def test_cow_log_writes_file_with_rotation():
    src = _src()
    assert 'cow_s0.log' in src
    assert 'COW_S0_LOG_CAP (256 * 1024)' in src
    assert '"%s.1"' in src  # backup generation name built from the log path
    assert 'exvkr_exvius_dir()' in src
    assert '#define COW_LOG(...) cow_log_line(__VA_ARGS__)' in src


def test_slot_access_table_covers_all_sites():
    table = TABLE.read_text(encoding='utf-8')
    for needle in ('cow_rfm_seed_party', 'cow_rfm_sync_deck16', 'cow_rfm_beast_at',
                   'cow_rfm_touch_unit6', 'cow_rfm_equip_flags', 'cow_rfm_hide_party_name',
                   'cow_rfm_set_scrl_list', 'exvkr_h_cow_battle_name_skip', '0x1d282fc', '0x1878b28'):
        assert needle in table, needle
