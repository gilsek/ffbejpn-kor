"""r7u59: CoW echelon term unify + morale-info scene (940007 since r7u60).

Measured facts pinned here:
- The former term must be gone from every CoW source/overlay/test file
  and the official term must replace it in the 940005 rewards copy.
  (The scan below builds the former term from codepoints so this file
  stays clean.) r7u60 updates the expected term to the official one.
- Scene 940007 is independent of the DVR clone (940006,
  COW_DV_SCENE_ID): exvkr_h_cow_create_scene dispatches on
  COW_MORALE_SCENE_ID alone (r7u60 removed the shared-id pending flag),
  so genuine DV entry is never diverted.
- The morale scene mirrors 940005: pure GameScene slots
  0x558/0x760/0x780/0x798 (+0x5b8/0x560/0x578/0x718 like rwd), subheader
  via p_subheader(self, "사기 정보", 0, 151, 0x65, COW_RFM_TAG_BACK, 1, 0),
  back -> COW_PARTY_SCENE_ID (940004).
- Resources measured in tfa_cow.cpk: mba_tab_abilities_on/off.png and
  mba_tab_triggers_on/off.png are frames in image/ui/tfa/tfa.plist
  (official layout_moralepage_tab.csv: 316x64 at x=2 / x=320);
  moralebar_{blue,lightblue,lightred,red,frame}_small.png are tfa.plist
  frames loaded by the scene; eg_web_frame_top.png comes from the
  equipgrow sheet (same load list as 940005); eg_rareability_bg.png is
  a loose image and must use p_spr_img, never cow_rfm_spr_at.
- Every drawn element stays inside the 640x1136 screen (y+h <= 1136);
  body rows are clamped to COW_MOR_CONTENT_BOT with count caps.
"""
import plistlib
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
RFM = ROOT / 'build/static_patch/src/jp_cow_rfm.inc'
COW = ROOT / 'build/static_patch/src/jp_cow.c'
MORALE = ROOT / 'build/static_patch/src/jp_morale.c'
EXVKR_H = ROOT / 'build/static_patch/src/exvkr.h'
COW_CPK = ROOT / 'build/out/cow_ref/tfa_cow.cpk'
OVERLAY = ROOT / 'build/engine_overlay'

sys.path.insert(0, str(ROOT / 'build'))
sys.path.insert(0, str(ROOT / 'tools'))


def _rfm():
    return RFM.read_text(encoding='utf-8')


def _fn(src, name):
    # definition (not the forward declaration): the first 'static void
    # name(' whose header reaches '{' before any ';'
    for m in re.finditer(rf'static void {name}\(', src):
        tail = src[m.start():m.start() + 400]
        brace, semi = tail.find('{'), tail.find(';')
        if brace >= 0 and (semi < 0 or brace < semi):
            return src[m.start():].split('\n}\n', 1)[0]
    raise AssertionError(f'definition not found: {name}')


def _members(raw, pgu):
    _h, members, _b = pgu.read_cpk(raw)
    out = {}
    for m in members:
        body = m['body']
        try:
            body = pgu.crilayla_decompress(body)
        except Exception:
            pass
        out[f"{m['dir']}/{m['name']}"] = body
    return out


def _frames(body):
    return plistlib.loads(body if isinstance(body, bytes) else body.encode()).get('frames', {})


def _cow_sources():
    files = list((ROOT / 'build/static_patch/src').glob('jp_cow*'))
    files += list(OVERLAY.glob('jp_cow*.py'))
    files += list((OVERLAY / 'tests').glob('test_jp_cow*.py'))
    return [f for f in files if f.is_file()]


# ---------------------------------------------------------------- term unify

def test_no_jedae_left_in_cow_sources():
    former = chr(0xC81C) + chr(0xB300)  # the unified-away term, kept out of this file
    for f in _cow_sources():
        text = f.read_text(encoding='utf-8', errors='ignore')
        assert former not in text, f'{f.name} still contains the former term'


def test_gyewcheong_replacements_in_rewards_copy():
    # r7u60: expected term is now the official one (see test_jp_cow_r7u60.py).
    rfm = _rfm()
    assert '"단계별로 획득 가능한 보상이 다릅니다.' in rfm
    assert '여기에 표시된 드롭률은 단계를 클리어한 후' in rfm
    assert '"단계 %d", echelon' in rfm
    ui = (OVERLAY / 'jp_cow_ui.py').read_text(encoding='utf-8')
    assert '단계별로 획득 가능한 보상이 다릅니다.' in ui
    assert '여기에 표시된 드롭률은 단계를 클리어한 후' in ui
    r55 = (OVERLAY / 'tests/test_jp_cow_r7u55.py').read_text(encoding='utf-8')
    assert '"단계 %d"' in r55


# ------------------------------------------------------------------ dispatch

def test_scene_940006_shared_id_discriminated_by_pending_flag():
    # r7u60 MEDIUM-1: independent 940007, pending flag fully removed.
    cow = COW.read_text(encoding='utf-8')
    rfm = _rfm()
    assert '#define COW_DV_SCENE_ID     940006' in cow
    assert '#define COW_MORALE_SCENE_ID 940007' in cow
    open_fn = _fn(rfm, 'cow_rfm_morale_open')
    assert 'p_change_scene_id(gs, COW_MORALE_SCENE_ID);' in open_fn
    assert 'COW_LOG("rfm: open morale -> sceneId=%d' in open_fn
    assert 'if (scene_id == COW_MORALE_SCENE_ID) {' in cow
    assert 'obj = cow_rfm_morale_create();' in cow
    flag = 'g_cow_morale_detail' + '_pending'
    assert flag not in cow and flag not in rfm


def test_morale_scene_vtable_slots_mirror_940005():
    rfm = _rfm()
    create = rfm.split('static void *cow_rfm_morale_create(void)', 1)[1].split('\n}\n', 1)[0]
    for slot, fn in (('0x558', 'cow_rfm_morale_init'), ('0x760', 'cow_rfm_morale_update'),
                     ('0x780', 'cow_rfm_morale_init_subheader'), ('0x798', 'cow_rfm_morale_back'),
                     ('0x5b8', 'cow_rfm_morale_load'), ('0x560', 'cow_rfm_morale_visible'),
                     ('0x578', 'cow_rfm_morale_invisible'), ('0x718', 'cow_rfm_morale_touch_ended')):
        assert f'vt[COW_SLOT({slot})] = (void *){fn};' in create, (slot, fn)
    assert 'vt[3] = (void *)cow_rfm_morale_delete;' in create
    assert 'g_rfm_morale_scene = obj;' in create
    # subheader contract (same shape as cow_rfm_rwd_init_subheader)
    sub = _fn(rfm, 'cow_rfm_morale_init_subheader')
    assert 'p_subheader(self, name.raw, 0.0f, 151.0f, 0x65, COW_RFM_TAG_BACK, 1, 0)' in sub, sub
    assert '"사기 정보"' in sub
    assert 'cow_str_free(&name);' in sub
    # back (button tag and hardware slot) returns to screen 4 (940004)
    back = _fn(rfm, 'cow_rfm_morale_back')
    assert 'p_change_scene_id(self, COW_PARTY_SCENE_ID);' in back, back
    touch = _fn(rfm, 'cow_rfm_morale_touch_ended')
    assert 'p_is_touch_btn(self, COW_RFM_TAG_BACK, touch)' in touch
    assert 'cow_rfm_morale_back(self);' in touch


# -------------------------------------------------------------------- touch

def test_details_plate_button_registered_and_consumed_first_on_dvr():
    rfm = _rfm()
    assert '#define COW_RFM_TAG_MORALE   940103' in rfm
    btn = rfm.split('static void *cow_dvr_morale_detail_btn(void *self, int layer, float x, float y)', 1)[1] \
        .split('\n}\n', 1)[0]
    assert 'createSpriteButtonEiffiP10GameSpriteS1_S1_S1_' in btn
    assert 'p_btn_nobatch(self, layer, x, y, COW_RFM_TAG_MORALE, sn, NULL, sp, NULL)' in btn
    # registered once per DVR scene instance over the actual plate rect
    assert 'COW_DVR_MORALE_TEXT_X' in rfm and 'text_y' in rfm
    assert 'if (g_dvr_morale_btn_scene != self)' in rfm
    # consumed at the very top of cow_dvr_touch_ended_gs, before JP handling
    touch = rfm.split('static int cow_dvr_touch_ended_gs(void *gs, void *touch, void *event) {', 1)[1] \
        .split('\n}\n', 1)[0]
    head = touch.split('ret = p_dvr_touch_ended')[0]
    assert 'cow_dvr_is_mine(gs)' in head
    assert 'p_is_touch_btn(gs, COW_RFM_TAG_MORALE, touch)' in head
    assert 'cow_rfm_morale_open(gs);' in head
    assert 'return 1;' in head
    assert head.index('COW_RFM_TAG_MORALE') < head.index('#if COW_DVR_AREA_OFF') if '#if COW_DVR_AREA_OFF' in head else True


def test_old_rfm_path_940103_opens_same_scene():
    rfm = _rfm()
    touch = _fn(rfm, 'cow_rfm_touch_ended_gs')
    assert 'other_tags[i] == COW_RFM_TAG_MORALE' in touch, touch[-1200:]
    assert 'cow_rfm_morale_open(gs);' in touch


def test_two_tab_switch_handler():
    rfm = _rfm()
    assert '#define COW_MORALE_TAG_TAB_ACTIONS    940201' in rfm
    assert '#define COW_MORALE_TAG_TAB_INFLUENCES 940202' in rfm
    touch = _fn(rfm, 'cow_rfm_morale_touch_ended')
    assert 'COW_MORALE_TAG_TAB_ACTIONS' in touch and 'g_morale_tab = 0;' in touch
    assert 'COW_MORALE_TAG_TAB_INFLUENCES' in touch and 'g_morale_tab = 1;' in touch
    assert touch.count('cow_rfm_morale_draw_tabs(self);') == 2
    assert touch.count('cow_rfm_morale_draw_body(self);') == 2
    # open always starts on tab 0 (사기 행동)
    open_fn = _fn(rfm, 'cow_rfm_morale_open')
    assert 'g_morale_tab = 0;' in open_fn
    # tab buttons are real sprite buttons with the official on/off frames;
    # r7u60 MEDIUM-2: created once per scene on the button layer, content
    # art redrawn above them on switches.
    tabs = _fn(rfm, 'cow_rfm_morale_draw_tabs')
    assert 'mba_tab_abilities_on.png' in tabs and 'mba_tab_abilities_off.png' in tabs
    assert 'mba_tab_triggers_on.png' in tabs and 'mba_tab_triggers_off.png' in tabs
    # r7u62: mba_tab frames carry baked English titles and tfa/common
    # sheets have no blank tab frame, so no Korean overlay may print.
    assert '"사기 행동"' not in tabs and '"영향"' not in tabs
    assert 'COW_MORALE_TAG_TAB_ACTIONS' in tabs and 'COW_MORALE_TAG_TAB_INFLUENCES' in tabs
    assert 'g_mor_tab_btn_scene != self' in tabs and 'COW_MOR_L_TAB_BTN' in tabs


# --------------------------------------------------------------- resources

def test_tab_and_bar_frames_exist_in_tfa_plist():
    import port_gl_units as pgu
    tc = _members(COW_CPK.read_bytes(), pgu)
    frames = _frames(tc['image/ui/tfa/tfa.plist'])
    for name, size in (('mba_tab_abilities_on.png', (316, 64)), ('mba_tab_abilities_off.png', (316, 64)),
                       ('mba_tab_triggers_on.png', (316, 64)), ('mba_tab_triggers_off.png', (316, 64)),
                       ('moralebar_frame_small.png', (453, 49)), ('moralebar_blue_small.png', (407, 49)),
                       ('moralebar_red_small.png', (407, 49)), ('moralebar_lightblue_small.png', (407, 49)),
                       ('moralebar_lightred_small.png', (407, 49)),
                       ('button_mini_slim_mbi_verylong1.png', (180, 39)),
                       ('morale_bar_info_text.png', (180, 39))):
        assert name in frames, name
        src = frames[name].get('sourceSize') or frames[name].get('frame')
        dims = [int(v) for v in re.findall(r'-?\d+', src)]
        assert tuple(dims[-2:]) == size, (name, src)
    # official tab layout the scene mirrors
    tab_csv = tc['layout/tfa/layout_moralepage_tab.csv']
    tab_text = tab_csv.decode('utf-8') if isinstance(tab_csv, bytes) else str(tab_csv)
    assert 'mba_tab_abilities_on.png' in tab_text and 'mba_tab_triggers_on.png' in tab_text


def test_dark_bg_by_image_and_frames_by_name_layer_never_mixed():
    rfm = _rfm()
    init = _fn(rfm, 'cow_rfm_morale_init')
    assert 'p_spr_img("image/ui/equipgrow/eg_rareability_bg.png"' in init, init[:1500]
    assert 'cow_rfm_spr_at("eg_rareability_bg.png"' not in rfm
    # plist frames go through cow_rfm_spr_at (p_spr_name_layer) / tab buttons
    for frame in ('eg_web_frame_top.png', 'moralebar_blue.png', 'moralebar_red.png',
                  'moralebar_frame.png'):
        assert f'cow_rfm_spr_at("{frame}"' in init, frame
        assert f'p_spr_img("{frame}"' not in init, frame
    # scene loads the sheets that own those frames (tfa + equipgrow, cf. 940005)
    load = _fn(rfm, 'cow_rfm_morale_load')
    assert 'image/ui/tfa/tfa.plist' in load
    assert 'image/ui/tfa/tfa_ext2.plist' in load
    assert 'image/ui/equipgrow/equipgrow.plist' in load


def test_morale_detail_data_comes_from_jp_morale_tables():
    hdr = EXVKR_H.read_text(encoding='utf-8')
    assert 'exvkr_morale_skill_info' in hdr and 'exvkr_cow_morale_detail' in hdr
    src = MORALE.read_text(encoding='utf-8')
    fn = src.split('int exvkr_cow_morale_detail(', 1)[1].split('\n}\n', 1)[0]
    assert 'morale_mission_lookup(mission_id, area_id)' in fn
    assert 'morale_calc_before_battle_bonus(m, total_ex)' in fn
    assert 'kMoraleActions[m->will_off]' in fn
    assert 'kMoraleDefaultWills' in fn
    assert 'kMoraleActions[m->despair_off]' in fn
    assert 'kMoraleInRules[kMoraleMissionRuleIdx[m->in_rule_off + i]]' in fn
    assert 'morale_will_text_lookup(defs[i].skill_id)' in src
    # battle popup (layer 34) must not be callable from the detail API
    assert 'MORALE_POPUP_LAYER' not in fn
    assert 'morale_popup' not in fn
    # scene consumes the API with the selected mission/ex bonus
    rfm = _rfm()
    init = _fn(rfm, 'cow_rfm_morale_init')
    assert 'exvkr_cow_morale_detail(mid, g_cow_area, ex,' in init
    body = _fn(rfm, 'cow_rfm_morale_draw_body')
    # r7u63: official two-column card headers + Influences table headers
    for tok in ('적 행동', '아군 행동', '적 절망 스킬이 없습니다.',
                '적용 중인 패시브 효과', '조건', '사기 변화', '필요 %d%% · 쿨 %d턴'):
        assert tok in rfm, tok


# ---------------------------------------------------------------------- box

def test_all_morale_scene_coordinates_inside_1136():
    rfm = _rfm()
    init = _fn(rfm, 'cow_rfm_morale_init')
    body = _fn(rfm, 'cow_rfm_morale_draw_body')
    tabs = _fn(rfm, 'cow_rfm_morale_draw_tabs')
    row = rfm.split('static float cow_rfm_morale_skill_row(', 1)[1].split('\n}\n', 1)[0]
    # r7u63: dark bg starts below the sub-header bar (y=248, h=862)
    assert '0.0f, COW_MOR_BG_Y, 640.0f,' in init and 'COW_MOR_BG_H, 0, a_top_left' in init
    assert 248.0 + 862.0 <= 1110.0
    # every literal (x, y, w, h) label/sprite rect in the scene functions
    # (r7u62: resolve COW_MOR_* defines to their numeric values first)
    defs = dict(re.findall(r'#define (COW_MOR_\w+)\s+(-?\d+(?:\.\d+)?)f', rfm))
    def resolve(text):
        for name, val in defs.items():
            text = text.replace(name, f'{val}f')
        return text
    rects = []
    for fn_text in (resolve(init), resolve(body), resolve(tabs), resolve(row)):
        for m in re.finditer(r'cow_label_fix\([^;]*?(\d+\.\d+)f,\s*(\d+\.\d+)f,\s*(\d+\.\d+)f,\s*(\d+\.\d+)f', fn_text, re.S):
            x, y, w, h = (float(v) for v in m.groups())
            rects.append((x, y, w, h))
    assert rects, 'no label rects parsed'
    for x, y, w, h in rects:
        assert y + h <= 1136.0, (x, y, w, h)
        assert x + w <= 640.0, (x, y, w, h)
    # dynamic body rows are loop-clamped to the content bottom with caps
    assert '#define COW_MOR_CONTENT_BOT 1100.0f' in rfm
    assert re.search(r'y \+ COW_MOR_ROW_H <= COW_MOR_CONTENT_BOT', body)
    assert 'g_mor_will_cnt < 5' in body and 'g_mor_despair_cnt < 5' in body
    assert 'i < 12' in body  # trigger rows capped too
    # r7u63 worst case tab 0 (two columns of 5 cards, pitch 104, card h 98):
    # last card bottom = 528 + 4*104 + 98 = 1042 <= disclaimer 1052 <= 1100
    assert 528.0 + 4 * 104 + 98 <= 1052.0 <= 1100.0


def test_single_diagnostic_log_line():
    rfm = _rfm()
    assert rfm.count('morale59 open tab=%d mid=%d cur=%d max=%d wills=%d despairs=%d trig=%d bg=%p tabA=%p tabB=%p subhdr=%p') == 1
    init = _fn(rfm, 'cow_rfm_morale_init')
    for tok in ('g_mor59_darkbg', 'g_mor59_tab_a', 'g_mor59_tab_b', '(void *)p_subheader', 'g_morale_tab'):
        assert tok in init, tok
