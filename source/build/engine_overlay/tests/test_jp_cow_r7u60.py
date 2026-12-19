"""r7u60: r7u59 blind-review fixes + official GL Korean terms + screen-4
RFM morale bar (940004).

Pinned facts:
- HIGH-1: skill threshold_pct uses morale_pct(threshold, max_morale)
  (clamp(val,0,max) * 200 / max, jp_morale_logic.h:49), not threshold/100.
- MEDIUM-1: morale-info scene is independent id 940007
  (COW_MORALE_SCENE_ID); the shared 940006 pending flag is gone.
- MEDIUM-2: tab buttons are created once per morale scene instance on
  COW_MOR_L_TAB_BTN; switches redraw only the content layer above them.
- Terms: official GL Korean uses the stage term for Echelon on screen 1
  (stage + level), screen 4 and 940005; screen 1 point title is the
  personal-achievement-points form; unknown-origin boss names use the
  measured prefix. (Bad terms are built from codepoints so this file
  stays clean under its own scan.)
- Tier 5 boss display name is the Form 2 true name
  (gl_battle_text_ko.json monsters_by_id[form2_sprite]; season 35 via
  its tier-split anime dict id); tiers 1-4 keep the Form 1 name, and
  dungeon_name (red banner source) is unchanged.
- RFM 940004 morale: official morale_bar_info_text.png plate art (no
  temporary text label), dynamic fill from exvkr_cow_morale_calc with
  an rfm60 log line, tag 940103 button preserved; morale layout -6px /
  mission cards +6px once per scene (native party slots untouched).
- mk_cow_apk pins gl_cow_rewards.json + gl_battle_text_ko.json into
  app.imy so jp_cow_ui reads the repo copies at runtime.
"""
import json
import os
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
RFM = ROOT / 'build/static_patch/src/jp_cow_rfm.inc'
COW = ROOT / 'build/static_patch/src/jp_cow.c'
MORALE = ROOT / 'build/static_patch/src/jp_morale.c'
LOGIC = ROOT / 'build/static_patch/src/jp_morale_logic.h'
OVERLAY = ROOT / 'build/engine_overlay'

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
if str(OVERLAY) not in sys.path:
    sys.path.insert(0, str(OVERLAY))

import player_state as ps  # noqa: E402
import jp_cow_ui as cu  # noqa: E402

# Bad terms assembled from codepoints so this file never contains them.
BAD_TERMS = [
    chr(0xACC4) + chr(0xCE35),                                            # former echelon term
    chr(0xACC4) + chr(0xC704),                                            # former rank term
    chr(0xC81C) + chr(0xB300),                                            # former corps term
    chr(0xC815) + chr(0xCCB4) + chr(0xBD88) + chr(0xBA85) + chr(0xC758),  # former unknown prefix
]
FLAG = 'g_cow_morale_detail' + '_pending'


def _make_player(levels=None):
    state = ps.default_state()
    party = state.setdefault('party', {})
    party['active_deck'] = 0
    special = party.setdefault('special', {})
    decks8 = [{'id': i, 'members': []} for i in range(17)]
    special['8'] = {'decks': decks8, 'active_deck': 0, 'beast_decks': {}}
    if levels:
        state['cow_levels'] = dict(levels)
    return ps.PlayerState(state, mode='live')


def _fn(src, name):
    import re
    for m in re.finditer(rf'static void {name}\(', src):
        tail = src[m.start():m.start() + 400]
        brace, semi = tail.find('{'), tail.find(';')
        if brace >= 0 and (semi < 0 or brace < semi):
            return src[m.start():].split('\n}\n', 1)[0]
    raise AssertionError(f'definition not found: {name}')


# ---------------------------------------------------------------- HIGH-1

def test_morale_pct_formula_matches_canonical_header():
    hdr = LOGIC.read_text(encoding='utf-8')
    assert 'static inline int morale_pct(int val, int max)' in hdr
    assert 'return v * 200 / max;' in hdr

    def morale_pct(val, mx):  # independent mirror of the header formula
        if mx <= 0:
            return 0
        return max(0, min(val, mx)) * 200 // mx

    assert morale_pct(2000, 4000) == 100
    assert morale_pct(2000, 20000) == 20
    assert morale_pct(1000, 4000) == 50
    assert morale_pct(0, 4000) == 0
    assert morale_pct(4000, 4000) == 200
    assert morale_pct(99999, 4000) == 200
    assert morale_pct(100, 0) == 0


def test_threshold_conversion_uses_max_morale_not_div100():
    src = MORALE.read_text(encoding='utf-8')
    assert 'out[stored].threshold_pct = morale_pct((int)defs[i].threshold, max_morale);' in src
    assert 'defs[i].threshold / 100' not in src
    assert 'morale_fill_skill_infos(const morale_action_def *defs, int cnt, int max_morale,' in src
    # all three call sites pass the mission max_morale
    assert src.count('(int)m->max_morale, wills, will_cap') == 2
    assert src.count('(int)m->max_morale, despairs,') == 1
    hdr = (ROOT / 'build/static_patch/src/exvkr.h').read_text(encoding='utf-8')
    assert '940007' in hdr and 'stored/100' not in hdr


# ------------------------------------------------------- MEDIUM-1 / MEDIUM-2

def test_morale_scene_independent_940007_flag_gone():
    cow = COW.read_text(encoding='utf-8')
    rfm = RFM.read_text(encoding='utf-8')
    assert '#define COW_DV_SCENE_ID     940006' in cow
    assert '#define COW_MORALE_SCENE_ID 940007' in cow
    assert FLAG not in cow and FLAG not in rfm
    assert 'if (scene_id == COW_MORALE_SCENE_ID) {' in cow
    assert 'obj = cow_rfm_morale_create();' in cow
    # create dispatch order: morale id checked on its own branch, DV clone
    # branch untouched
    assert 'if (scene_id == COW_DV_SCENE_ID) {' in cow
    open_fn = _fn(rfm, 'cow_rfm_morale_open')
    assert 'p_change_scene_id(gs, COW_MORALE_SCENE_ID);' in open_fn
    assert FLAG not in open_fn


def test_tab_buttons_created_once_per_scene():
    rfm = RFM.read_text(encoding='utf-8')
    tabs = _fn(rfm, 'cow_rfm_morale_draw_tabs')
    assert 'g_mor_tab_btn_scene != self' in tabs
    assert 'g_mor_tab_btn_scene = self;' in tabs
    assert 'COW_MOR_L_TAB_BTN' in tabs
    assert 'cow_morale_tab_btn(self, COW_MOR_L_TAB_BTN' in tabs
    # switches clear/redraw only the content layer (above the buttons)
    assert 'cow_rfm_morale_clear_layer(COW_MOR_L_TAB);' in tabs
    assert 'cow_rfm_morale_clear_layer(COW_MOR_L_TAB_BTN)' not in tabs
    assert '#define COW_MOR_L_TAB_BTN 5' in rfm
    assert '#define COW_MOR_L_TAB  6' in rfm
    assert 'static void *g_mor_tab_btn_scene;' in rfm
    delete = _fn(rfm, 'cow_rfm_morale_delete')
    assert 'g_mor_tab_btn_scene = NULL;' in delete
    # r7u61 MEDIUM-2: scene latch only when BOTH tab buttons non-NULL
    assert 'if (g_mor59_tab_a && g_mor59_tab_b) g_mor_tab_btn_scene = self;' in tabs


# ------------------------------------------------------------------- terms

def test_no_former_terms_left_in_cow_sources():
    files = list((ROOT / 'build/static_patch/src').glob('jp_cow*'))
    files += [ROOT / 'build/static_patch/src/exvkr.h']
    files += list(OVERLAY.glob('jp_cow*.py'))
    files += [OVERLAY / 'gl_cow_rewards.json']
    files += list((OVERLAY / 'tests').glob('test_jp_cow*.py'))
    files += [ROOT / 'tools/cow_ref/mk_cow_apk.py']
    for f in files:
        text = f.read_text(encoding='utf-8', errors='ignore')
        for bad in BAD_TERMS:
            assert bad not in text, (f.name, bad)


def test_official_stage_and_point_terms_present():
    ui = (OVERLAY / 'jp_cow_ui.py').read_text(encoding='utf-8')
    assert "'TFA_BOSS_LEVEL': '단계 <param=boss_tier> 레벨 <param=boss_level>'" in ui
    assert '단계별로 획득 가능한 보상이 다릅니다.' in ui
    assert '여기에 표시된 드롭률은 단계를 클리어한 후' in ui
    rfm = RFM.read_text(encoding='utf-8')
    assert '"단계별로 획득 가능한 보상이 다릅니다.' in rfm
    assert '"단계 %d", echelon' in rfm
    assert '미션 정보<br>(단계 %s - Lv.%s)' in rfm
    cow = COW.read_text(encoding='utf-8')
    assert '"개인 달성 포인트"' in cow
    assert 'RAID_POINT_TITLE' in cow
    assert '개인 포인트' not in cow.replace('개인 달성 포인트', '')
    txt = (ROOT / 'build/static_patch/src/jp_cow_text.inc').read_text(encoding='utf-8')
    assert '"현재 단계"' in txt


def test_unknown_prefix_replaced_in_rewards_data():
    rewards = json.loads((OVERLAY / 'gl_cow_rewards.json').read_text(encoding='utf-8'))
    names = [s.get('name_ko', '') for s in rewards['seasons'].values()]
    assert any('미지의 만티코어' in n for n in names)
    former = BAD_TERMS[3]
    assert all(former not in n for n in names)


def test_top_boss_level_text_and_tier5_true_name():
    # season 13 (area 9507, manticore): tier 1 shows Form 1, tier 5 true name
    p1 = _make_player({'13': 20})
    top1 = cu.top(p1, '9507')
    assert top1['texts']['TFA_BOSS_LEVEL'] == '단계 2 레벨 20'
    assert top1['boss_name'] == '미지의 만티코어'
    assert '미지의 만티코어' in top1['dungeon_name']  # red banner source unchanged
    p5 = _make_player({'13': 99})
    top5 = cu.top(p5, '9507')
    assert top5['texts']['TFA_BOSS_LEVEL'] == '단계 5 레벨 99'
    assert top5['boss_name'] == '잔하스바라'
    assert '미지의 만티코어' in top5['dungeon_name']


def test_ready_for_mission_tier5_true_name_and_season35_split():
    p5 = _make_player({'13': 99})
    rfm5 = cu.ready_for_mission(p5, '9507:99:0:0')
    assert rfm5['boss_name'] == '잔하스바라'
    assert '미지의 만티코어' in rfm5['dungeon_name']
    p1 = _make_player({'13': 15})
    rfm1 = cu.ready_for_mission(p1, '9507:15:0:0')
    assert rfm1['boss_name'] == '미지의 만티코어'
    # season 35 has no form sprites: tier 5 resolves via anime dict 900000135
    p35 = _make_player({'35': 99})
    top35 = cu.top(p35, '9529')
    assert top35['boss_name'] == '해방된 코르-티라니스'
    # helper-level pins (BOSS_ANIME_SEASONS range parity)
    season = cu.season_for_area('9507')
    assert cu.boss_display_name(season, 5, '미지의 만티코어') == '잔하스바라'
    assert cu.boss_display_name(season, 4, '미지의 만티코어') == '미지의 만티코어'


# ------------------------------------------------------------- RFM morale

def test_rfm_morale_official_plate_dynamic_fill_and_log():
    rfm = RFM.read_text(encoding='utf-8')
    fn = _fn(rfm, 'cow_rfm_set_morale')
    assert '"MORALE GAUGE"' not in rfm
    assert 'cow_rfm_spr_at("morale_bar_info_text.png"' in fn
    assert 'exvkr_cow_morale_calc(mid, g_cow_area, ex, &cur, &max)' in fn
    assert 'enemy_w = bw * (1.0f - ratio);' in fn
    assert 'cow_dvr_morale_arrow_draw(layer, fy, cur, max)' in fn
    assert 'rfm60 morale mid=%d ex=%d ok=%d init_morale=%d max_morale=%d ratio=%.3f' in fn
    # DETAILS button connection preserved on both paths
    assert 'COW_RFM_TAG_MORALE);' in fn
    assert '#define COW_RFM_TAG_MORALE   940103' in rfm
    assert 'cow_rfm_morale_open(gs);' in rfm


def test_rfm60_layout_clearance_offsets():
    rfm = RFM.read_text(encoding='utf-8')
    assert '#define COW_RFM60_MORALE_DY (-6.0f)' in rfm
    assert '#define COW_RFM60_CARD_DY   (6.0f)' in rfm
    assert 'cow_rfm60_shift_morale_layout(self);' in _fn(rfm, 'cow_rfm_set_morale')
    assert 'cow_rfm60_shift_card_layout(self);' in _fn(rfm, 'cow_rfm_set_mission_info')
    # once-per-scene guards + reset
    assert 'g_rfm60_morale_shift_scene' in rfm and 'g_rfm60_card_shift_scene' in rfm
    reset = _fn(rfm, 'cow_rfm_reset_scene_cache')
    assert 'g_rfm60_morale_shift_scene = NULL;' in reset
    assert 'g_rfm60_card_shift_scene = NULL;' in reset
    # r7u61 MEDIUM-1: latch only on a full pass; absolute baseline+dy
    # set makes setLayout re-entry idempotent (no loss, no accumulation)
    shift_keys = _fn(rfm, 'cow_rfm60_shift_keys')
    assert 'if (shifted == nkeys) *done_scene = self;' in shift_keys
    assert '*done_scene == self) return' not in shift_keys
    assert '*base_y = p_lc_y(lc);' in rfm
    assert 'p.y = *base_y + dy;' in rfm
    assert 'p_lc_y(lc) + dy' not in rfm
    assert 'g_rfm60_base_scene' in rfm and 'COW_RFM60_MAX_KEYS' in rfm
    assert 'memset(g_rfm60_base_ok, 0, sizeof g_rfm60_base_ok);' in reset
    # depart button key is never shifted; native party/beast keys neither
    shift = rfm.split('cow_rfm60_shift_card_layout', 1)[1].split('\n}\n', 1)[0]
    assert 'tfa_party_depart_btn' not in shift
    assert 'tfa_party_start_beast' not in shift
    assert 'tfa_scoring_bg_bottom' in shift and 'tfa_boss_bg' in shift


def test_mk_cow_apk_pins_gl_texts_into_app_imy():
    mk = (ROOT / 'tools/cow_ref/mk_cow_apk.py').read_text(encoding='utf-8')
    assert "'gl_cow_rewards.json'" in mk
    assert "'gl_battle_text_ko.json'" in mk
    # both files exist next to jp_cow_ui.py where the runtime loads them
    assert (OVERLAY / 'gl_battle_text_ko.json').is_file()
    assert cu._gl_battle_monsters().get('900000073') == '잔하스바라'
