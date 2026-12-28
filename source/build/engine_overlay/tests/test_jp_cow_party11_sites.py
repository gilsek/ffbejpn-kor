import json
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
SITES = ROOT / 'build/static_patch/sites/jp_cow.json'
SRC = ROOT / 'build/static_patch/src/jp_cow.c'
RFM = ROOT / 'build/static_patch/src/jp_cow_rfm.inc'


def _sites():
    return {s['handler']: s for s in json.loads(SITES.read_text(encoding='utf-8')) if 'handler' in s}


def test_party11_passthrough_sites_present():
    sites = _sites()
    for name, symbol in (
        ('cow_equip_shared', '_ZN21UserUnitEquipInfoList6sharedEi'),
        ('cow_deck_shared', '_ZN17UserPartyDeckList6sharedEi'),
        ('cow_beast_shared', '_ZN21UserBeastDeckInfoList6sharedEi'),
        ('cow_equip_current', '_ZN21UserUnitEquipInfoList19getCurrentPartyTypeEv'),
        ('cow_deck_current', '_ZN17UserPartyDeckList19getCurrentPartyTypeEv'),
        ('cow_beast_current', '_ZN21UserBeastDeckInfoList19getCurrentPartyTypeEv'),
        ('cow_party_max_unit', '_ZN13UserPartyInfo18getMaxPartyUnitNumEv'),
        ('cow_party_unit_valid', '_ZN13UserPartyInfo7isValidEv'),
    ):
        assert name in sites, name
        assert sites[name]['symbol'] == symbol, (name, sites[name])
        assert sites[name]['kind'] == 'replace', name


def test_equip_current_requires_cow_temporary_instance():
    src = SRC.read_text(encoding='utf-8')
    body = src.split('int exvkr_h_cow_equip_current', 1)[1].split('\n}', 1)[0]
    assert '_ZN21UserUnitEquipInfoList17temporaryInstanceE' in body
    assert 'g_cow_slot11_equip' in body
    assert 'c->x[0] = 11;' in body


def test_unit_valid_accepts_all_six_orders():
    src = SRC.read_text(encoding='utf-8')
    body = src.split('int exvkr_h_cow_party_unit_valid', 1)[1].split('\n}', 1)[0]
    assert re.search(r'order\s*>=\s*0\s*&&\s*order\s*<\s*6', body), body
    assert 'kind != 11' in body


def test_max_unit_is_six_for_party11():
    src = SRC.read_text(encoding='utf-8')
    body = src.split('int exvkr_h_cow_party_max_unit', 1)[1].split('\n}', 1)[0]
    assert '== 11' in body and 'c->x[0] = 6;' in body


def test_seed_and_sync_only_touch_the_cow_deck():
    rfm = RFM.read_text(encoding='utf-8')
    for fn in ('cow_rfm_sync_deck16', 'cow_rfm_seed_party'):
        body = rfm.split('static void %s(void)' % fn, 1)[1].split('\n}\n', 1)[0]
        assert 'p_updl_get_obj(updl, COW_DECK_NO)' in body, fn
        assert 'g_cow_slot11' not in body, fn
    seed = rfm.split('static void cow_rfm_seed_party(void)', 1)[1].split('\n}\n', 1)[0]
    assert 'p_clear' not in seed
    assert 'p_bpil_get_order(deck, slot)' in seed
    assert 'strcmp(curid, uid)' in seed
    assert 'cow_rfm_beast_get_vt(beast_deck, slot) == bid' in seed


def test_beast_seed_uses_jp_argument_order_and_six_slot_parade_deck():
    rfm = RFM.read_text(encoding='utf-8')
    beast_at = rfm.split('static int cow_rfm_beast_at(int i)', 1)[1].split('\n}\n', 1)[0]
    # r7u43: display reads the deck-16 object through the same parade
    # vtable helper as seed/sync (no base-class symbols, no deck 8).
    assert 'cow_rfm_beast_deck_target(NULL)' in beast_at
    assert '_ZN17UserBeastDeckInfo10setBeastIdEii' not in rfm
    assert '_ZN17UserBeastDeckInfo10getBeastIdEi' not in rfm
    seed = rfm.split('static void cow_rfm_seed_party(void)', 1)[1].split('\n}\n', 1)[0]
    beast = seed.split('cow_rfm_beast_deck_target(&maxn)', 1)[1]
    assert 'cow_rfm_beast_set_vt(beast_deck, bid, slot)' in beast
    assert 'cow_rfm_beast_set_vt(beast_deck, slot, bid)' not in beast
    assert 'slot > 5' in beast
    assert 'slot > 4' not in beast


def test_depart_starts_mission_without_native_rfm():
    rfm = RFM.read_text(encoding='utf-8')
    body = rfm.split('static void cow_rfm_touch_ended_gs', 1)[1].split('\n}\n', 1)[0]
    depart = body[body.index('COW_RFM_TAG_DEPART'):]
    assert 'p_change_party_type(1)' not in depart
    assert 'cow_rfm_start_mission(gs)' in depart
    start = rfm.split('static void cow_rfm_start_mission(void *gs)', 1)[1].split('\n}\n', 1)[0]
    assert 'p_change_party_type(COW_PARTY_TYPE)' in start
    assert 'g_cow_depart_started = 1' in start
    assert '0x271a' not in start
    assert 'p_change_scene_id' not in start
    assert '_ZN20ReadyForMissionScene16getSelectMissionEv' in start
    assert '_ZN11MissionUtil21setupMissionRuleParamEP10MissionMstiRiS2_' in start
    assert '_ZN20ReadyForMissionScene20pushRuleConfirmSceneEii' in start
    assert 'p_setup_rule(mst, COW_PARTY_TYPE, &rule, &param)' in start
    assert '_ZN20ReadyForMissionScene23changeMissionStartSceneEv' in start
    assert 'p_change_mission(rfm)' in start
    src = SRC.read_text(encoding='utf-8')
    restore = src.split('int exvkr_h_cow_battle_party_restore', 1)[1].split('\n}', 1)[0]
    assert 'p_change_party_type(1)' in restore
    assert 'g_cow_depart_started' in restore


def test_scene_party_type_is_eight():
    rfm = RFM.read_text(encoding='utf-8')
    assert '#define COW_PARTY_TYPE      8' in SRC.read_text(encoding='utf-8')
    assert '#define COW_DECK_NO       16' in rfm
    assert 'v[COW_RFM_VT_P(0x150)] = (void *)cow_rfm_ret_party;' in rfm
    assert 'v[COW_RFM_VT_S(0xa50)] = (void *)cow_rfm_ret_party;' in rfm
    assert 'COW_PARTY_TYPE;' in rfm


def test_dvr_on_change_deck_guard_site_removed():
    sites = _sites()
    assert 'cow_dvr_on_change_deck' not in sites
    src = SRC.read_text(encoding='utf-8')
    rfm = RFM.read_text(encoding='utf-8')
    assert 'exvkr_h_cow_dvr_on_change_deck' not in src
    assert 'cow_dvr_is_cow' not in src and 'cow_dvr_is_cow' not in rfm
    assert 'g_dvr_deck_skip_logged' not in src and 'g_dvr_deck_skip_logged' not in rfm


def test_screen4_pins_deck16_and_slot_params_follow_party8():
    rfm = RFM.read_text(encoding='utf-8')
    assert 'p_upso(obj, COW_DECK_NO,' in rfm
    assert 'p_rfm_vt_orig[COW_RFM_VT_P(0x78)])(obj, COW_DECK_NO)' in rfm
    slots = rfm.split('static void cow_rfm_slot_params(void)', 1)[1].split('\n}\n', 1)[0]
    assert 'p_set_party_type(pi, COW_PARTY_TYPE)' in slots
    assert 'p_set_deck_no(pi, COW_DECK_NO)' in slots
    src = SRC.read_text(encoding='utf-8')
    active = src.split('int exvkr_h_cow_active_deck', 1)[1].split('\n}', 1)[0]
    assert 'c->x[0] = COW_DECK_NO;' in active


def test_dvr_set_scrl_list_is_one_slot():
    rfm = RFM.read_text(encoding='utf-8')
    body = rfm.split('static int cow_dvr_set_scrl_list(void *gs)', 1)[1].split('\n}\n', 1)[0]
    assert 'for (i = 0; i < 17; ++i)' not in body
    assert 'setVisible' not in body
    assert body.count('p_add_obj(list, obj);') == 1
    assert 'p_upso(obj, COW_DECK_NO, 1, 0x24)' in body
    assert 'area + elem * 6 + 5' in body and 'area + elem * 6 + 0xcd' in body
    assert 'if (!obj) return 0;' in body
    assert 'elem=%d data=%d count=%d' in body
    assert 'return 1;' in body
    src = SRC.read_text(encoding='utf-8')
    hook = src.split('int exvkr_h_cow_dvr_scrl_list(exvkr_ctx *c)', 1)[1].split('\n}', 1)[0]
    assert 'if (!cow_dvr_set_scrl_list(self))' in hook
    assert 'return 0;' in hook


def test_depart_party_comes_from_screen4_not_fixed_five():
    ui = (ROOT / 'build/engine_overlay/jp_cow_ui.py').read_text(encoding='utf-8')
    body = ui.split('def _bp_cow(self, mission_id):', 1)[1].split('\n        _bp_cow._jp_cow_wrapped = True', 1)[0]
    assert 'in _cow_mission_ids()' in body
    assert 'party = _ensure_cow_party(self)' in body
    assert "out['active_deck'] = int(COW_PARADE_DECK_ID)" in body
    slots = ui.split('def _party_slots(player)', 1)[1].split('\ndef ', 1)[0]
    assert 'for i in range(6)' in slots
    assert "_ensure_cow_party(player)" in slots
    spg = ui.split('def _spg_cow(self, kind):', 1)[1].split('_spg_cow._jp_cow_deck16_wrapped = True', 1)[0]
    assert "if str(kind) == '8'" in spg
    assert "('GV7Ej6n0', drows)" in spg
    assert "('VE7KZ8CY', erows)" in spg
    assert "('qVX5Lab8', [brow])" in spg
