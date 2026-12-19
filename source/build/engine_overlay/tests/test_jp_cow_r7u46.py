import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
SITES = ROOT / 'build/static_patch/sites/jp_cow.json'
SRC = ROOT / 'build/static_patch/src/jp_cow.c'
RFM = ROOT / 'build/static_patch/src/jp_cow_rfm.inc'
MD = ROOT / 'build/static_patch/src/jp_cow_md.inc'
EQG = ROOT / 'build/engine_overlay/jp_equip_grow.py'


def test_template_load_deck_site_and_handler():
    sites = {s['handler']: s for s in json.loads(SITES.read_text(encoding='utf-8')) if 'handler' in s}
    site = sites['cow_tpl_load_deck']
    assert site['offset'] == '0x16732c8'
    assert site['kind'] == 'attach'
    assert site['expect'] == '0xb9015680'
    src = SRC.read_text(encoding='utf-8')
    body = src.split('int exvkr_h_cow_tpl_load_deck(exvkr_ctx *c)', 1)[1].split('\n}\n', 1)[0]
    assert 'if (!cow_template_fingerprint()) return 0;' in body
    assert 'c->x[0] = COW_DECK_NO;' in body
    assert 'g_cow_tpl_load_pending = 1;' in body
    rfm = RFM.read_text(encoding='utf-8')
    prep = rfm.split('static void cow_rfm_prepare(void)', 1)[1].split('\n}\n', 1)[0]
    assert 'if (!tpl_loaded && cow_rfm_deck16_unit_count() > 0)' in prep
    assert 'if (!pre_synced && !tpl_loaded) cow_rfm_sync_deck16();' in prep
    seed = rfm.split('static void cow_rfm_seed_party(void)', 1)[1].split('\n}\n', 1)[0]
    assert '_ZN17BasePartyInfoList16removeAllObjectsEv' in seed
    assert 'if (g_cow_tpl_load_pending)' in seed


def test_party_load_restores_dv_active_deck_when_loading_deck16():
    eqg = EQG.read_text(encoding='utf-8')
    body = eqg.split('def party_load(spec, req):', 1)[1].split('\n    eae.party_save = party_save', 1)[0]
    assert "raw_kind == '8' and did_check == '16'" in body
    assert "cow_load_prev_active = p8['active_deck']" in body
    assert "p8['active_deck'] = cow_load_prev_active" in body
    assert 'if before_custom or vc_restored or cow_active_restored:' in body


def test_rfm_departure_sets_and_restores_party_info_type_5():
    rfm = RFM.read_text(encoding='utf-8')
    setter = rfm.split('static void cow_depart_party_info_set(void)', 1)[1].split('\n}\n', 1)[0]
    assert '_ZN17UserPartyInfoList16setPartyInfoTypeEi' in setter
    assert 'p_set_info_type(5);' in setter
    restore = rfm.split('static void cow_depart_party_info_restore(const char *why)', 1)[1].split('\n}\n', 1)[0]
    assert '_ZN17UserPartyInfoList15resetBattleTypeEv' in restore
    start = rfm.split('static void cow_rfm_start_mission(void *gs)', 1)[1].split('\n}\n', 1)[0]
    assert 'cow_depart_party_info_set();' in start
    turn_off = rfm.split('static void cow_dvr_turn_off(const char *why)', 1)[1].split('\n}\n', 1)[0]
    assert 'cow_depart_party_info_restore(why);' in turn_off
    cleanup = rfm.split('static void cow_cow_depart_cleanup(const char *why)', 1)[1].split('\n}\n', 1)[0]
    assert 'cow_depart_party_info_restore(why);' in cleanup


def test_equip_deck_hook_limits_rfm_depart_to_battle_callers():
    src = SRC.read_text(encoding='utf-8')
    eq = src.split('int exvkr_h_cow_dvr_equip_deck(exvkr_ctx *c)', 1)[1].split('\n}\n', 1)[0]
    assert 'lr != 0x19ddf10 && lr != 0x13e1608' in eq


def test_md_carved_odd_gambit_scroll_fix_present():
    md = MD.read_text(encoding='utf-8')
    fix = md.split('static void cow_md_fix_odd_gambit_scroll(void *self)', 1)[1].split('\n}\n', 1)[0]
    assert '(n & 1) == 0' in fix
    assert '((n + 1) / 2) * btn_h' in fix
    assert '_ZN9GameScene12setScrollBarEiifffffbb' in fix
    assert '_Bool, _Bool' in fix
    assert '!p_set_sb' in fix
    assert '_ZN9ScrlLayer7setClipEffff' in fix
    assert '_ZN9ScrlLayer11setScrlAreaEffff' in fix
    init = md.split('static void cow_md_initialize(void *self)', 1)[1].split('\n}\n', 1)[0]
    assert 'cow_md_fix_odd_gambit_scroll(self);' in init
