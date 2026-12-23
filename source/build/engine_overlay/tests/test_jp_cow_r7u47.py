import json
import os
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
RFM = ROOT / 'build/static_patch/src/jp_cow_rfm.inc'
EQG = ROOT / 'build/engine_overlay/jp_equip_grow.py'
UI = ROOT / 'build/engine_overlay/jp_cow_ui.py'

ENGINE = Path(os.environ.get('EXVIUS_ENGINE_SERVER')
              or (ROOT.parent / 'ffbe_offline_modfix/upstream/source/server'))


def _static_dir():
    for cand in (
        os.environ.get('EXVIUS_ENGINE_STATIC'),
        ROOT / 'build/out/jp_offline/engine/static',
    ):
        if cand and (Path(cand) / 'mst_decoded/F_UNIT_MST.ndjson').is_file():
            return Path(cand)
    common = subprocess.run(['git', '-C', str(ROOT), 'rev-parse', '--git-common-dir'],
                            capture_output=True, text=True, check=True).stdout.strip()
    main = Path(common if os.path.isabs(common) else ROOT / common).resolve().parent
    return main / 'build/out/jp_offline/engine/static'


STATIC = _static_dir()
os.environ['MST_DIR'] = str(STATIC / 'mst_decoded')
os.environ['TEXT_DIR'] = str(STATIC / 'text_decoded')
if str(ENGINE) not in sys.path:
    sys.path.insert(0, str(ENGINE))
if str(ROOT / 'build/engine_overlay') not in sys.path:
    sys.path.insert(0, str(ROOT / 'build/engine_overlay'))

import player_state as ps
import jp_cow_ui as cu


def _make_player():
    state = ps.default_state()
    party = state.setdefault('party', {})
    party['active_deck'] = 0
    special = party.setdefault('special', {})
    decks8 = [{'id': i, 'name': f'DV{i}', 'members': []} for i in range(17)]
    decks8[16]['name'] = '슬롯1'
    special['8'] = {
        'decks': decks8,
        'active_deck': 0,
        'beast_decks': {'0': [0, 1, 0, 0, 0, 0], '16': [1, 7, 4, 0, 0, 0]},
    }
    return ps.PlayerState(state, mode='live')


def test_rename_party_updates_only_deck16_persists_and_preserves_dv():
    player = _make_player()
    saved = []

    class DummySt:
        def save_state(self):
            saved.append(True)

    class DummySrv:
        st = DummySt()

    prev = cu._SERVER_REF
    cu.set_server(DummySrv())
    try:
        p8 = player.data['party']['special']['8']
        dv_before = json.dumps(p8['decks'][:16], sort_keys=True)
        beasts_before = json.dumps(p8['beast_decks'], sort_keys=True)

        res = cu.handle(player, 'cow_name:이계 결전 파티')
        assert res == {'ok': 1, 'name': '이계 결전 파티'}
        assert p8['decks'][16]['name'] == '이계 결전 파티'
        assert len(saved) >= 1
        assert json.dumps(p8['decks'][:16], sort_keys=True) == dv_before
        assert json.dumps(p8['beast_decks'], sort_keys=True) == beasts_before
        assert p8['active_deck'] == 0

        bad = cu.handle(player, 'cow_name:   \n')
        assert bad['ok'] == 0
        assert p8['decks'][16]['name'] == '이계 결전 파티'
    finally:
        cu.set_server(prev)


def test_projected_rewards_returns_level_and_obnixus_rows_readonly():
    player = _make_player()
    p8_before = json.dumps(player.data['party']['special']['8'], sort_keys=True)
    res = cu.handle(player, 'cow_rewards:9503:1')
    assert res['ok'] == 1
    assert res['season'] == 9
    assert res['level'] == 1
    assert len(res['items']) >= 2
    assert any(it.get('clear_drop') == 1 for it in res['items'])
    assert any(it.get('level') == 1 and not it.get('clear_drop') for it in res['items'])
    assert json.dumps(player.data['party']['special']['8'], sort_keys=True) == p8_before


def test_boss_weak_elements_parses_negative_resists():
    prev = cu._ENCOUNTERS_CACHE
    cu._ENCOUNTERS_CACHE = {
        '95030101': {'bundle': {'bV34YIJQ': [{'hn42BL3Q': '-20,85,85,85,85,-10,85,-10,0'}]}},
        '71000105': {'bundle': {'bV34YIJQ': [{'hn42BL3Q': '30,30,30,30,30,30,30,30,0'}]}},
    }
    try:
        assert cu._boss_weak_elements('95030101', '95030101') == [1, 6, 8]
        assert cu._boss_weak_elements('71000105', '98000022') == [1, 7]
    finally:
        cu._ENCOUNTERS_CACHE = prev


def test_rfm_beast_lines_hides_jp_5slot_and_uses_layer1_parade_106_25_step():
    rfm = RFM.read_text(encoding='utf-8')
    hide = rfm.split('static void cow_rfm_hide_jp_smn_lines(void *gs)', 1)[1].split('\n}\n', 1)[0]
    assert 'COW_RFM_JP_SMN_OFF' in hide
    lines = rfm.split('static void cow_rfm_beast_lines(void *gs)', 1)[1].split('\n}\n', 1)[0]
    assert 'cow_rfm_hide_jp_smn_lines(gs);' in lines
    assert '106.25f' in lines
    assert 'p_get_layer_id(gs, 1)' in lines


def test_rfm_power_empty_weakness_and_party_name_editbox_wired():
    rfm = RFM.read_text(encoding='utf-8')
    info = rfm.split('static void cow_rfm_set_party_info(void *self)', 1)[1].split('\n}\n', 1)[0]
    assert 'cow_rfm_calc_party_power(self)' in info
    assert 'p_lc_y(plate) - 24.0f' in info
    assert 'g_rfm_power_lbl = cow_label_fix(8,' in info
    assert 'COW_RFM_TAG_PARTY_NAME' in info
    assert 'g_rfm_party_name_lbl =' in info
    assert 'cow_rfm_init_editbox(self, name_lc);' in info
    hide = rfm.split('static void cow_rfm_hide_strip_extras(void *gs)', 1)[1].split('\n}\n', 1)[0]
    assert 'COW_RFM_PS_EMPTY_OFF' in hide
    assert 'COW_RFM_PS_ICON_OFF' in hide
    ed = rfm.split('static void cow_rfm_on_edit_end_gs(', 1)[1].split('\n}\n', 1)[0]
    assert '_ZN22ParadeUnitPartyScrlObj15changePartyName' in ed
    assert 'cow_name:%s' in ed
    mi = rfm.split('static void cow_rfm_set_mission_info(void *self)', 1)[1].split('\n}\n', 1)[0]
    assert '_ZN9GameUtils14getElementIcon' in mi
    assert 'weak_elements' in mi
    assert 'cow_label_fix(3, "없음"' not in mi


def test_rfm_rewards_subscene_and_jnw49dUq_boss_position():
    rfm = RFM.read_text(encoding='utf-8')
    # Must NOT use sret-breaking Touch::getLocation()
    assert '_ZNK7cocos2d5Touch11getLocationEv' not in rfm
    ropen = rfm.split('static void cow_rfm_reward_open(void *gs)', 1)[1].split('\n}\n', 1)[0]
    assert 'COW_REWARDS_SCENE_ID' in ropen
    assert 'p_change_scene_id(gs, COW_REWARDS_SCENE_ID)' in ropen
    rback = rfm.split('static void cow_rfm_rwd_back(void *self)', 1)[1].split('\n}\n', 1)[0]
    assert 'p_change_scene_id(self, COW_PARTY_SCENE_ID)' in rback
    rload = rfm.split('static void cow_rfm_rwd_load(void *self)', 1)[1].split('\n}\n', 1)[0]
    assert 'layout/tfa/layout_tfa_availablebonusreward' in rload
    rcreate = rfm.split('static void *cow_rfm_rwd_create(void)', 1)[1].split('\n}\n', 1)[0]
    # All 3 pure virtual slots of _ZTV9GameScene MUST be overridden (0x558, 0x760, 0x798)
    assert 'vt[COW_SLOT(0x558)] = (void *)cow_rfm_rwd_init;' in rcreate
    assert 'vt[COW_SLOT(0x760)] = (void *)cow_rfm_rwd_update;' in rcreate
    assert 'vt[COW_SLOT(0x798)] = (void *)cow_rfm_rwd_back;' in rcreate
    mi = rfm.split('static void cow_rfm_set_mission_info(void *self)', 1)[1].split('\n}\n', 1)[0]
    assert 'cow_str_make(&empty_key, "")' in mi
    assert 'ay + 26.5f' in mi
    assert 'ay + 23.0f' in mi
    eqg = EQG.read_text(encoding='utf-8')
    rp = eqg.split('def _cow_pos_reply_pipeline(', 1)[1].split('\n        _cow_pos_reply_pipeline._cow_pos_wrapped', 1)[0]
    assert "'jnw49dUq'" in rp
    assert '_cow_mission_ids()' in rp
    assert "'170,310'" in rp
    assert "'156,357'" in rp


def test_cow_cgg_anchor_normalization_idempotent():
    import sys
    tools_dir = str(ROOT / 'tools' / 'cow_ref')
    if tools_dir not in sys.path:
        sys.path.insert(0, tools_dir)
    import fix_cow_cgg_anchors as fca

    sample_58 = '0,2,-41,-195,0,0,100,0,56,88,184,184,0,-31,-48,0,0,100,0,16,576,176,40,0,\r\n'
    fixed, ch1 = fca.normalize_cgg_text('900000058', sample_58)
    assert ch1 is True
    assert fixed.startswith('0,2,-95,-177,0,0,100,0,56,88,184,184,0,-85,-30,')
    # Idempotent on second run
    fixed2, ch2 = fca.normalize_cgg_text('900000058', fixed)
    assert ch2 is False
    assert fixed2 == fixed

    sample_129 = '0,1,-64,-130,0,0,100,0,0,0,192,160,0,\n'
    f129, c129 = fca.normalize_cgg_text('900000129', sample_129)
    assert c129 is True and f129.startswith('0,1,-91,-130,')

    # Thalassa Screen 4 off_x adjusted from -45 -> -18 to avoid double-shift
    import jp_cow_ui
    assert jp_cow_ui.BOSS_ANIME_SEASONS['9527'][0][3] == -18
