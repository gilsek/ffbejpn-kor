import json
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
SITES = ROOT / 'build/static_patch/sites/jp_cow.json'
RES_SITES = ROOT / 'build/static_patch/sites/jp_parade_res.json'
SRC = ROOT / 'build/static_patch/src/jp_cow.c'
RFM = ROOT / 'build/static_patch/src/jp_cow_rfm.inc'
MDC = ROOT / 'build/static_patch/src/jp_cow_md_c.inc'
RES = ROOT / 'build/static_patch/src/jp_parade_res.c'
API = ROOT / 'build/static_patch/src/exvkr.h'

REPLACE = (
    ('cow_dvr_parade_deck', '_ZN14UserActualInfo16getParadeDeckNumEv'),
    ('cow_dvr_deck_object', '_ZN17UserPartyDeckList9getObjectEi'),
    ('cow_dvr_link_info', '_ZN13PartyDeckUtil22setPartyDeckLinkedInfoEi'),
    ('cow_dvr_equip_deck', '_ZN21UserUnitEquipInfoList9setDeckNoEx'),
    ('cow_dvr_scrl_object', '_ZN14ScrlObjectList9getObjectEi'),
    ('cow_dvr_scrl_list', '_ZN22ParadePartyCommonScene11setScrlListEv'),
    ('cow_dvr_active_deck', '_ZN22ParadePartyCommonScene15getActiveDeckNoEv'),
)


def _sites(path=SITES):
    return {s['handler']: s for s in json.loads(path.read_text(encoding='utf-8')) if 'handler' in s}


def test_deck16_remap_sites_present():
    sites = _sites()
    for name, symbol in REPLACE:
        assert name in sites, name
        assert sites[name]['symbol'] == symbol, (name, sites[name])
        assert sites[name]['kind'] == 'replace', name


def test_global_hooks_delegate_when_inactive():
    src = SRC.read_text(encoding='utf-8')
    for name in ('exvkr_h_cow_dvr_parade_deck', 'exvkr_h_cow_dvr_deck_object', 'exvkr_h_cow_dvr_link_info',
                 'exvkr_h_cow_dvr_equip_deck', 'exvkr_h_cow_dvr_scrl_list', 'exvkr_h_cow_dvr_active_deck'):
        body = src.split('int %s(exvkr_ctx *c)' % name, 1)[1].split('\n}', 1)[0]
        assert re.search(r'if \(![^)]*\) return 0;', body) or re.search(r'if \(!c->x\[0\] \|\| ![^)]*\) return 0;', body), (name, body)
        assert 'g_cow_dvr_active' in body, name


def test_gate_requires_deck16_instance_and_units():
    rfm = RFM.read_text(encoding='utf-8')
    gate = rfm.split('static int cow_deck16_gate(void)', 1)[1].split('\n}\n', 1)[0]
    assert 'p_get_obj(list, COW_DECK_NO)' in gate
    assert 'p_at(list, COW_DECK_NO)' in gate
    assert 'if (!deck) return 1;' in gate
    assert 'if (!at) return 2;' in gate
    assert 'if (deck != at) return 3;' in gate
    assert 'if (p_count(deck) <= 0) return 4;' in gate


def test_entry_decides_by_scene_vptr():
    rfm = RFM.read_text(encoding='utf-8')
    body = rfm.split('static void cow_dvr_entry(void *gs)', 1)[1].split('\n}\n', 1)[0]
    assert 'if (!g_dvr_vt_ready || !gs || *(void **)gs != (void *)&g_dvr_vt[2])' in body
    assert 'cow_dvr_turn_off("dv entry")' in body
    assert 'g_cow_dvr_pending' not in body
    assert 'g_cow_dvr_active = (gate == 0);' in body
    assert 'g_cow_dvr_depart_block = (gate != 0);' in body
    assert 'cow_dvr_actual_deck_save();' in body
    assert 'dvr: gate=%d active=%d block=%d' in body
    assert 'p_dvr_vt_orig + 2' not in body
    enter = rfm.split('int exvkr_cow_dvr_enter(void *self)', 1)[1].split('\n}\n', 1)[0]
    assert 'g_cow_dvr_pending' not in enter
    assert 'g_cow_dvr_active = 1' not in enter
    assert 'p_change_scene_id(self, COW_DV_SCENE_ID);' in enter


def test_edit_scene_has_no_authorization_state():
    sites = _sites()
    site = sites['cow_dvr_edit_init']
    assert site['symbol'] == '_ZN20ParadePartyEditScene10initializeEv'
    assert site['kind'] == 'attach'
    assert site['expect'] == '0xf81e0ff3'
    src = SRC.read_text(encoding='utf-8')
    body = src.split('int exvkr_h_cow_dvr_edit_init(exvkr_ctx *c)', 1)[1].split('\n}', 1)[0]
    assert 'g_cow_dvr_pending' not in body
    assert 'dvr: 22010 init active=%d block=%d' in body
    assert 'g_cow_dvr_active = 0' not in body
    assert '0x420' not in body


def test_scroll_object_clamp_covers_bounds():
    src = SRC.read_text(encoding='utf-8')
    body = src.split('static void *cow_dvr_scrl_clamp(void *self, int idx)', 1)[1].split('\n}\n', 1)[0]
    assert 'if (count <= 0) return NULL;' in body
    assert 'if (idx < 0) idx = 0;' in body
    assert 'if (idx >= count) idx = count - 1;' in body
    hook = src.split('int exvkr_h_cow_dvr_scrl_object(exvkr_ctx *c)', 1)[1].split('\n}', 1)[0]
    assert 'cow_dvr_scrl_clamp(self, (int)(int32_t)c->x[1])' in hook
    assert 'return 1;' in hook


def test_r7u40_rfm_update_cap_and_scrl_gate():
    # r7u40: vt+0x8c0=17 must not become the 1-object traversal cap in
    # UnitPartyCommon::updateEvent (RFM clone only), and the existing
    # ScrlObjectList::getObject clamp must also cover the RFM clone so
    # modular deck results (16) used as list indices stay in bounds.
    sites = _sites()
    site = sites['cow_rfm_update_cap']
    assert site['kind'] == 'attach'
    assert site['offset'] == '0x16ab590'
    assert site['expect'] == '0xaa1303e0'
    src = SRC.read_text(encoding='utf-8')
    hook = src.split('int exvkr_h_cow_dvr_scrl_object(exvkr_ctx *c)', 1)[1].split('\n}', 1)[0]
    assert '(g_cow_dvr_active || g_cow_screen4_beast_active)' in hook
    cap = src.split('int exvkr_h_cow_rfm_update_cap(exvkr_ctx *c)', 1)[1].split('\n}', 1)[0]
    assert 'if (!g_cow_screen4_beast_active || g_cow_dvr_active || !gs) return 0;' in cap
    assert 'COW_RFM_LIST_OFF' in cap
    assert 'cow_scrl_count(list)' in cap
    assert 'if (count < 1) return 0;' in cap
    assert 'c->x[20] = (uint64_t)(uint32_t)count;' in cap


def test_actual_deck_restore_is_idempotent_and_released_on_off():
    rfm = RFM.read_text(encoding='utf-8')
    restore = rfm.split('static void cow_dvr_actual_deck_restore(void)', 1)[1].split('\n}\n', 1)[0]
    assert '*slot = g_dvr_actual_deck_value;' in restore
    assert 'g_dvr_actual_deck_saved = 0' not in restore
    release = rfm.split('static void cow_dvr_actual_deck_release(void)', 1)[1].split('\n}\n', 1)[0]
    assert 'g_dvr_actual_deck_saved = 0;' in release
    off = rfm.split('static void cow_dvr_turn_off(const char *why)', 1)[1].split('\n}\n', 1)[0]
    order = [off.index(x) for x in ('cow_dvr_actual_deck_restore();', 'g_cow_dvr_active = 0;',
                                    'removePartyDeckLinkedInfoEv', 'cow_dvr_link_deck(',
                                    'cow_dvr_actual_deck_release();')]
    assert order == sorted(order), order


def test_party_slot_buttons_store_deck16():
    sites = _sites()
    for name, off in (('cow_dvr_slot_load', '0x18836f4'), ('cow_dvr_slot_save', '0x1883828')):
        assert name in sites, name
        assert sites[name]['kind'] == 'attach', name
        assert sites[name]['offset'] == off, (name, sites[name])
        assert sites[name]['expect'] == '0xb9006688', name
    src = SRC.read_text(encoding='utf-8')
    body = src.split('static int cow_dvr_slot_deck(exvkr_ctx *c, const char *what)', 1)[1].split('\n}\n', 1)[0]
    assert 'if (!g_cow_dvr_active) return 0;' in body
    assert 'c->x[8] = COW_DECK_NO;' in body
    rfm = RFM.read_text(encoding='utf-8')
    list_body = rfm.split('static int cow_dvr_set_scrl_list(void *gs)', 1)[1].split('\n}\n', 1)[0]
    assert 'if (cnt <= 0) {' in list_body


def test_departure_is_blocked_when_gate_fails():
    res = RES.read_text(encoding='utf-8')
    body = res.split('int exvkr_h_parade_touch_mission_start(exvkr_ctx *c)', 1)[1].split('\n}', 1)[0]
    assert 'int dvr = exvkr_cow_dvr_depart_ready();' in body
    assert 'if (dvr <= 0) {' in body
    assert 'exvkr_cow_dvr_depart_ready' in API.read_text(encoding='utf-8')
    rfm = RFM.read_text(encoding='utf-8')
    ready = rfm.split('int exvkr_cow_dvr_depart_ready(void)', 1)[1].split('\n}\n', 1)[0]
    assert 'dvr: depart blocked gate=%d' in ready
    assert 'cow_dvr_actual_deck_restore();' in ready
    assert 'cow_dvr_link_deck(COW_DECK_NO);' in ready
    assert ready.index('if (g_cow_dvr_depart_block)') < ready.index(
        'if (!g_cow_dvr_active && !g_cow_screen4_beast_active) return -1;')
    start = rfm.split('static void cow_rfm_start_mission(void *gs)', 1)[1].split('\n}\n', 1)[0]
    assert start.index('exvkr_cow_dvr_depart_gate() > 0') < start.index('p_change_party_type(COW_PARTY_TYPE)')
    assert 'p_change_mission(rfm)' in start


def test_active_is_cleared_on_manage_scene_and_rfm_back():
    mdc = MDC.read_text(encoding='utf-8')
    assert 'cow_dvr_turn_off("md init");' in mdc
    rfm = RFM.read_text(encoding='utf-8')
    back = rfm.split('static void cow_rfm_back_scene_gs(void *gs)', 1)[1].split('\n}\n', 1)[0]
    assert 'cow_dvr_turn_off("rfm back");' in back
    dvr_back = rfm.split('static void cow_dvr_back_scene_gs(void *gs) {', 1)[1].split('\n}\n', 1)[0]
    assert 'if (!g_cow_dvr_active)' in dvr_back
    assert 'cow_dvr_turn_off("back");' in dvr_back


def test_dv_scene_uses_own_scene_id_940006():
    src = SRC.read_text(encoding='utf-8')
    assert '#define COW_DV_SCENE_ID     940006' in src
    rfm = RFM.read_text(encoding='utf-8')
    assert 'COW_DVR_SCENE_ID' not in rfm
    getid = rfm.split('static int cow_dvr_get_scene_id(void *self)', 1)[1].split('\n}\n', 1)[0]
    assert 'return COW_DV_SCENE_ID;' in getid
    prep = rfm.split('static int cow_dvr_vt_prepare(void)', 1)[1].split('\n}\n', 1)[0]
    assert 'g_dvr_vt[COW_DVR_VT_P(0x8d0)] = (void *)cow_dvr_get_scene_id;' in prep


def test_dv_create_replaces_primary_vptr_only():
    rfm = RFM.read_text(encoding='utf-8')
    create = rfm.split('static void *cow_dvr_create(void)', 1)[1].split('\n}\n', 1)[0]
    assert 'p_ctor = (cow_vf_fn)exvkr_sym("_ZN26ParadeReadyForMissionSceneC1Ev")' in create
    assert 'cow_dvr_znew(COW_DVR_SIZE)' in create
    assert 'p_ctor(obj);' in create
    assert '*(void **)obj = (void *)&g_dvr_vt[2];' in create
    assert '+ COW_DVR_SUB2_OFF) =' in create  # r7u34 MEDIUM-3: secondary vptrs redirected into the clone copy
    assert '+ COW_DVR_SUB3_OFF) =' in create
    assert '&g_dvr_vt[0xa08 / 8]' in create
    assert '#define COW_DVR_SUB2_OFF 0x548' in rfm
    assert '#define COW_DVR_SUB3_OFF 0x560' in rfm


def test_create_scene_serves_cow_dv_id_with_reason_log():
    src = SRC.read_text(encoding='utf-8')
    body = src.split('int exvkr_h_cow_create_scene(exvkr_ctx *c)', 1)[1].split(
        '\n  if (scene_id == COW_PARTY_SCENE_ID)', 1)[0]
    assert 'scene_id == COW_DV_SCENE_ID' in body
    assert 'obj = cow_dvr_create();' in body
    assert 'create_scene sceneId=%d reason=%s obj=%p' in body
    assert 'c->x[0] = (uint64_t)(uintptr_t)obj;' in body
    assert 'return 1;' in body


def test_scene_id_sites_registered():
    sites = _sites()
    update = sites['cow_dvr_update']
    assert update['kind'] == 'attach'
    assert update['offset'] == '0x187f364'
    assert update['expect'] == '0x97e2ffc3'
    skill = sites['cow_dvr_skill_return']
    assert skill['kind'] == 'attach'
    assert skill['offset'] == '0x18838c0'
    assert skill['expect'] == '0xaa1403e0'


def test_skill_button_returns_to_cow_dv_scene():
    src = SRC.read_text(encoding='utf-8')
    body = src.split('int exvkr_h_cow_dvr_skill_return(exvkr_ctx *c)', 1)[1].split('\n}', 1)[0]
    assert '*(void **)gs != (void *)&g_dvr_vt[2]' in body
    assert 'c->x[1] = COW_DV_SCENE_ID;' in body
    assert '22004' not in body
    assert '0x55f4' not in body


def test_r7u41_base_deck16_and_no_deck8_helpers():
    rfm = RFM.read_text(encoding='utf-8')
    assert 'static int cow_rfm_base_deck(void *self) { (void)self; return COW_DECK_NO; }' in rfm
    # r7u43: seed/sync/display share the deck-16 parade vtable helper;
    # the old PartyDeckUtil::getUserBeastDeckInfo(16) calls are gone.
    assert 'cow_rfm_beast_deck_target(NULL)' in rfm
    assert rfm.count('cow_rfm_beast_deck_target(&maxn)') == 2
    assert 'p_beast_deck(COW_DECK_NO)' not in rfm
    assert 'p_beast_deck(8)' not in rfm
    assert 'bdi = p_get(8);' not in rfm
    assert '*(int *)((uint8_t *)obj + 0x10 + 0x5a8) = COW_DECK_NO;' in rfm
    assert 'cow_dvr_actual_deck_save();' in rfm.split('static void *cow_rfm_create(void)', 1)[1]


def test_r7u41_pulse_sites_fingerprint_and_createbody_exclusion():
    sites = _sites()
    expect = {
        'cow_tpl_beast_enter': ('0x14e2cd8', '0xf81e0ff3'),
        'cow_tpl_beast_exit': ('0x14e2d10', '0xa9417bfd'),
        'cow_tpl_party_enter': ('0x14e2c94', '0xf81e0ff3'),
        'cow_tpl_party_exit_a': ('0x14e2cb4', '0xa9417bfd'),
        'cow_tpl_party_exit_b': ('0x14e2cc8', '0xa9417bfd'),
        'cow_selecting_save': ('0x19a656c', '0xf9449108'),
    }
    for name, (off, exp) in expect.items():
        assert name in sites, name
        assert sites[name]['kind'] == 'attach', name
        assert sites[name]['offset'] == off, (name, sites[name])
        assert sites[name]['expect'] == exp, (name, sites[name])
    src = SRC.read_text(encoding='utf-8')
    fp = src.split('static int cow_template_fingerprint(void)', 1)[1].split('\n}\n', 1)[0]
    assert 'if (!g_cow_slot_type_saved) return 0;' in fp
    assert '*(int *)((uint8_t *)pi + 0x60) != COW_PARTY_TYPE' in fp
    assert '*(int *)((uint8_t *)pi + 0x64) != COW_DECK_NO' in fp
    assert 'cow_rfm_deck16_object_exists()' in fp
    parade = src.split('int exvkr_h_cow_dvr_parade_deck(exvkr_ctx *c)', 1)[1].split('\n}', 1)[0]
    assert 'lr == 0x1e0f054' in parade
    assert parade.index('lr == 0x1e0f054') < parade.index('g_cow_dvr_active')
    assert 'g_cow_template_pulse_depth > 0' in parade
    assert 'g_cow_depart_started' in parade
    assert parade.count('g_cow_screen4_beast_active') == 1
    assert 'if (g_cow_screen4_beast_active && lr == COW_LR_IS_CUR_DECK_UNIT && (g_cow_dvr_active || cow_deck16_gate() == 0))' in parade
    assert parade.index('lr == 0x1e0f054') < parade.index('COW_LR_IS_CUR_DECK_UNIT')
    link = src.split('int exvkr_h_cow_dvr_link_info(exvkr_ctx *c)', 1)[1].split('\n}', 1)[0]
    assert 'int gate_dvr = g_cow_dvr_active != 0;' in link
    assert 'int gate_latch = g_cow_depart_started != 0;' in link
    assert 'if (!gate_dvr && !gate_latch) return 0;' in link


def test_r7u41_selecting_save_and_turn_off_fallback():
    src = SRC.read_text(encoding='utf-8')
    h = src.split('int exvkr_h_cow_selecting_save(exvkr_ctx *c)', 1)[1].split('\n}', 1)[0]
    assert 'c->x[19]' in h
    assert '&g_rfm_vt[59]' in h
    assert 'cow_selecting_save(' in h
    rfm = RFM.read_text(encoding='utf-8')
    for frag in ('+ 0x8', '+ 0xc', 'TRIPWIRE already16', 'g_cow_selecting_saved'):
        assert frag in rfm, frag
    off = rfm.split('static void cow_dvr_turn_off(const char *why)', 1)[1].split('\n}\n', 1)[0]
    assert off.index('g_cow_depart_started = 0;') < off.index(
        'if (!g_cow_dvr_active && !g_dvr_actual_deck_saved && !was_depart) return;')
    assert 'cow_rfm_slot_params_restore();' in off
    assert 'cow_selecting_restore(why);' in off
    cleanup = rfm.split('static void cow_cow_depart_cleanup(const char *why)', 1)[1].split(
        '\n}\n', 1)[0]
    assert 'cow_dvr_link_deck(g_dvr_actual_deck_value)' in cleanup
    assert 'cow_dvr_actual_deck_release();' in cleanup
    assert 'cow_cow_depart_cleanup("rfm-create-reentry")' in rfm


def test_r7u41_slot_params_save_restore_three_fields():
    rfm = RFM.read_text(encoding='utf-8')
    save = rfm.split('static void cow_rfm_slot_params(void)', 1)[1].split('\n}\n', 1)[0]
    assert 'g_cow_slot_party_type_orig = *(int *)((uint8_t *)pi + 0x60);' in save
    assert 'g_cow_slot_deck_no_orig = *(int *)((uint8_t *)pi + 0x64);' in save
    restore = rfm.split('static void cow_rfm_slot_params_restore(void)', 1)[1].split(
        '\n}\n', 1)[0]
    assert 'p_set_party_type' in restore
    assert 'p_set_deck_no' in restore
    assert 'restore_deck' in restore


def test_r7u41_depart_fallthrough_cleanup_and_rule_cancel_keeps_nodes():
    rfm = RFM.read_text(encoding='utf-8')
    start = rfm.split('static void cow_rfm_start_mission(void *gs)', 1)[1].split(
        '\n}\n', 1)[0]
    rule_return = start.index('p_push_rule(rfm, rule, param);')
    latch = start.index('g_cow_depart_started = 1;')
    assert rule_return < latch
    assert start.index('cow_rfm_s0_dump_layers(gs, "pre-depart")') > latch
    assert 'cow_rfm_depart_clear_nodes(gs);' in start
    assert 'cow_selecting_restore("depart-fallthrough")' in start
    assert 'cow_rfm_s0_dump_layers(gs, "post-depart")' in start
    assert 'g_cow_depart_type_pending = 1;' in start
    # invisible wrapper wipe is latch-gated (MEDIUM-4)
    wrap = rfm.split('static void cow_rfm_on_invisible(void *obj)', 1)[1].split(
        '\n}\n', 1)[0]
    assert 'g_cow_depart_started' in wrap
    assert 'v[COW_RFM_VT_P(0x28)] = (void *)cow_rfm_on_invisible;' in rfm


def test_update_event_index_logged_once_without_code_change():
    src = SRC.read_text(encoding='utf-8')
    body = src.split('int exvkr_h_cow_dvr_update(exvkr_ctx *c)', 1)[1].split('\n}', 1)[0]
    assert 'static int n;' in body
    assert 'if (n || !g_cow_dvr_active || !gs) return 0;' in body
    assert 'dvr: update idx=%d deck=%d' in body
    assert 'return 0;' in body
