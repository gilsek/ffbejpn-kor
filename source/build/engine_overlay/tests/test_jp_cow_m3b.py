"""r7u71 M3-B: CoW battle-result polish (940008) + Fortuna select scene
940009 (3 candidates -> 4 storage slots -> replace -> finalize grant)
+ tfa_resume / screen-1 pending_fortuna banner.

Ground truth:
- Official GL result screen: "< Echelon 1-1 >" subtitle, single
  "Echelon and Level Bonus: 1,000 pt(s)" line (Echelon 1 Lv.1 = 1000).
-jp_cow_ui tfa_fix grammar: ''=finalize+grant | 'k:i:c-f'=store |
  'k:i:c-f,k:i:c-idx-f'=replace | 'skip'=discard pending batch only.
  r7u72: skip keeps stored slots and queued batches (next queue entry is
  promoted immediately); finalize is refused while candidates/queue remain
  or no slot is stored; resume on a claimed batch returns ok=0.
- Clean blue buttons measured in JP common.cpk common.plist:
  button_middle_verylong1/2 284x80, button_middle_long1/2 192x80,
  button_middle1/2 112x80. Fortuna icons are loose PNGs in tfa_cow.cpk
  root (drawn via p_spr_img), never plist frames.
"""
from __future__ import annotations

import plistlib
import subprocess
import sys
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
OVERLAY = ROOT / 'build/engine_overlay'
STATIC_SRC = ROOT / 'build/static_patch/src'
COW_C = STATIC_SRC / 'jp_cow.c'
RFM = STATIC_SRC / 'jp_cow_rfm.inc'
EXVKR_H = STATIC_SRC / 'exvkr.h'
COW_MID = '98000018'  # season 9530 tier 1 (cow_season 1)
COW_AREA = '9530'

sys.path.insert(0, str(ROOT / 'build'))
sys.path.insert(0, str(ROOT / 'tools'))
sys.path.insert(0, str(OVERLAY))

import jp_cow_ui as ui


def _main_repo():
    common = subprocess.run(['git', '-C', str(ROOT), 'rev-parse', '--git-common-dir'],
                            capture_output=True, text=True, check=True).stdout.strip()
    import os
    return Path(common if os.path.isabs(common) else ROOT / common).resolve().parent


JP_BASE_APK = _main_repo() / 'build/out/jp_offline/orig/base.apk'
TFA_COW_CPK = ROOT / 'build/out/cow_ref/tfa_cow.cpk'


class _FakePlayer:
    def __init__(self):
        self.data = {}
        self.mode = 'live'
        self.dirty = False
        self.bag = {}
        self.lapis = 0

    def _can_credit(self, row):
        return int(row.get('kind', 0)) in (20, 23, 50)

    def _grant_items(self, items):
        out = []
        for r in items or []:
            k, i, c = int(r['kind']), int(r['id']), int(r['count'])
            if k == 50:
                self.lapis += c
            else:
                self.bag[(k, i)] = self.bag.get((k, i), 0) + c
            out.append({'kind': k, 'id': i, 'count': c})
        return out


def _win(p, seq):
    p.data['exvius_repeat'] = {'attempt': {'mid': COW_MID, 'sequence': seq,
                                           'status': 'completed', 'cleared': True}}
    r = ui.handle(p, 'cow_tfa_end:%s:100:1:1:5:10000:10:0:' % COW_MID)
    assert r['ok'] == 1, r
    return r


def _tuple_of(c):
    return '%d:%d:%d-%d' % (c['kind'], c['id'], c['count'], c['is_rare'])


def _expected_bag(slots_reply):
    bag, lapis = {}, 0
    for s in slots_reply:
        k, i = ui._normalize_fortuna_reward(s['kind'], s['id'])
        if k == 50:
            lapis += s['count']
        else:
            bag[(k, i)] = bag.get((k, i), 0) + s['count']
    return bag, lapis


# --------------------------------------------------------------- score ---

def test_step_bonus_echelon_1_1_official_1000():
    s = ui.compute_cow_score(1, 1)
    by = {i['key']: i for i in s['items']}
    assert by['step_level_bonus']['score'] == 1000
    assert s['total'] == 51000


# ----------------------------------------------------------------- E2E ---

def test_e2e_store_store_replace_finalize_no_double_grant():
    p = _FakePlayer()

    # win 1 -> store candidate 0 (slot 1)
    r = _win(p, 1)
    assert len(r['candidates']) == 3 and r['pending'] == 1
    first_slot = r['candidates'][0]
    r = ui.handle(p, 'cow_tfa_fix:%s:%s' % (COW_MID, _tuple_of(first_slot)))
    assert r['ok'] == 1 and r['slots_count'] == 1 and r['pending'] == 0, r

    # win 2 -> store again (slot 2)
    r = _win(p, 2)
    assert len(r['candidates']) == 3
    r = ui.handle(p, 'cow_tfa_fix:%s:%s' % (COW_MID, _tuple_of(r['candidates'][1])))
    assert r['ok'] == 1 and r['slots_count'] == 2, r

    # wins 3 and 4 -> slots full (4)
    for seq in (3, 4):
        r = _win(p, seq)
        r = ui.handle(p, 'cow_tfa_fix:%s:%s' % (COW_MID, _tuple_of(r['candidates'][0])))
        assert r['ok'] == 1 and r['slots_count'] == seq, r

    # win 5 -> replace slot 0 (full: plain store must be rejected first)
    r = _win(p, 5)
    bad = ui.handle(p, 'cow_tfa_fix:%s:%s' % (COW_MID, _tuple_of(r['candidates'][0])))
    assert bad['ok'] == 0 and 'full' in bad.get('error', ''), bad
    old = r['slots'][0]
    new_cand = r['candidates'][0]
    repl_choice = '%s,%d:%d:%d-0-%d' % (_tuple_of(new_cand),
                                        old['kind'], old['id'], old['count'], old['is_rare'])
    r = ui.handle(p, 'cow_tfa_fix:%s:%s' % (COW_MID, repl_choice))
    assert r['ok'] == 1 and r['slots_count'] == 4, r
    assert (r['slots'][0]['kind'], r['slots'][0]['id'], r['slots'][0]['count']) == \
        (new_cand['kind'], new_cand['id'], new_cand['count']), r
    want_bag, want_lapis = _expected_bag(r['slots'])

    # finalize -> real grant (bag == normalized slot rewards)
    r = ui.handle(p, 'cow_tfa_fix:%s:' % COW_MID)
    assert r['ok'] == 1 and r['claimed'] == 1 and r['granted'] == 4, r
    assert p.bag == want_bag and p.lapis == want_lapis, (p.bag, p.lapis, want_bag, want_lapis)

    # re-finalize: claimed short-circuit, zero re-grant
    r = ui.handle(p, 'cow_tfa_fix:%s:' % COW_MID)
    assert r['ok'] == 1 and r['claimed'] == 1
    assert p.bag == want_bag and p.lapis == want_lapis


def test_resume_and_top_pending_fortuna_lifecycle():
    p = _FakePlayer()
    _win(p, 1)

    top = ui.handle(p, 'cow_top:' + COW_AREA)
    assert top['ok'] == 1 and top['pending_fortuna'] == 1, top
    assert top['pending_mid'] == int(COW_MID)

    rr = ui.handle(p, 'cow_tfa_resume:' + COW_MID)
    assert rr['ok'] == 1 and rr['cand_count'] == 3 and rr['slots_count'] == 0, rr

    # store one slot, then leave with slots only (no pending candidates):
    # resume must still succeed (940009 hold state)
    cand = rr['candidates'][2]
    r = ui.handle(p, 'cow_tfa_fix:%s:%s' % (COW_MID, _tuple_of(cand)))
    assert r['ok'] == 1 and r['slots_count'] == 1 and r['pending'] == 0, r
    top = ui.handle(p, 'cow_top:' + COW_AREA)
    assert top['pending_fortuna'] == 1, top
    rr = ui.handle(p, 'cow_tfa_resume:' + COW_MID)
    assert rr['ok'] == 1 and rr['cand_count'] == 0 and rr['slots_count'] == 1, rr

    # finalize -> pending clears everywhere
    r = ui.handle(p, 'cow_tfa_fix:%s:' % COW_MID)
    assert r['claimed'] == 1
    top = ui.handle(p, 'cow_top:' + COW_AREA)
    assert top['pending_fortuna'] == 0, top
    rr = ui.handle(p, 'cow_tfa_resume:' + COW_MID)
    # r7u72: claimed batch -> resume must NOT re-enter 940009
    assert rr == {'ok': 0, 'reason': 'no_pending'}, rr


def test_payload_flat_fields_for_c_client():
    p = _FakePlayer()
    r = _win(p, 1)
    assert r['tier'] == 1 and r['level'] >= 1
    assert r['cand_count'] == 3 and r['slots_count'] == 0 and r['queue_count'] == 0
    for c in r['candidates']:
        assert c['name'] and c['icon_file'] == c['icon']
        assert c['rare'] == c['is_rare'] and c['count'] >= 1
        assert c['icon_file'] in ui._FORTUNA_ICON_FILES.values(), c
    r = ui.handle(p, 'cow_tfa_fix:%s:%s' % (COW_MID, _tuple_of(r['candidates'][0])))
    assert r['slots_count'] == 1 and r['slots'][0]['icon'] == r['slots'][0]['icon_file']


# ---------------------------------------------------------- C static -----

def _fn_body(src, name):
    i = src.index(name)
    j = src.index('\n}\n', i)
    return src[i:j]


def test_c_scene940009_static_contract():
    cow = COW_C.read_text(encoding='utf-8')
    rfm = RFM.read_text(encoding='utf-8')
    assert '#define COW_FORTUNA_SCENE_ID 940009' in cow
    assert 'cow_rfm_fortuna_create()' in _fn_body(cow, 'int exvkr_h_cow_create_scene')

    create = _fn_body(rfm, 'static void *cow_rfm_fortuna_create(void)')
    for slot, fn in (('0x558', 'cow_rfm_fortuna_init'), ('0x760', 'cow_rfm_fortuna_update'),
                     ('0x780', 'cow_rfm_fortuna_init_subheader'), ('0x798', 'cow_rfm_fortuna_back')):
        assert 'vt[COW_SLOT(%s)] = (void *)%s' % (slot, fn) in create, slot
    # r7u75: generic Back|subheader removed (no-op) so y=128..248 is recovered
    assert 'static void cow_rfm_fortuna_init_subheader(void *self) { (void)self; }' in rfm

    # result -> fortuna routing + hold/fix turn-off markers
    exit_fn = _fn_body(rfm, 'static void cow_rfm_result_exit')
    assert 'COW_FORTUNA_SCENE_ID' in exit_fn and 'cow_dvr_turn_off("tfa-res")' in exit_fn
    assert 'cow_fort_exit_to_top(self, "tfa-hold", 0)' in _fn_body(rfm, 'static void cow_rfm_fortuna_back')
    assert 'cow_dvr_turn_off(reason ? reason : "tfa-fix")' in _fn_body(rfm, 'static void cow_fort_exit_to_top')
    assert 'cow_tfa_fix:%d:%s' in _fn_body(rfm, 'static int cow_fort_send_fix')

    # screen-1 resume wiring
    assert 'cow_tfa_resume:%d' in cow
    assert '[미수령 보상]' in cow
    assert 'COW_TOP_TAG_PENDING_FORTUNA' in cow
    assert 'exvkr_cow_fmt_comma' in EXVKR_H.read_text(encoding='utf-8')


def test_c_result_screen8_static_contract():
    rfm = RFM.read_text(encoding='utf-8')
    init = _fn_body(rfm, 'static void cow_rfm_result_init')
    spawn = _fn_body(rfm, 'static void cow_res_spawn_row')
    dmg_open = _fn_body(rfm, 'static void cow_res_dmg_open')
    assert '< 에셜론 %d-%d >' in init
    assert 'exvkr_cow_fmt_comma' in spawn
    assert init.count('단계 · 레벨 보너스') == 1
    assert '챌린지 보너스' in init and '찬스 타임 격파 보너스' in init
    assert '"TOTAL"' in spawn
    assert 'c_m3_total[3] = {138, 223, 255}' in rfm
    # r7u79: Overall Rating label right-aligned near grade icon + icon raised above divider
    assert '"종합 평가", g_res_bg_x + 108.0f, r->y + 8.0f, 240.0f, 28.0f, c_white, 6, 22, 1' in spawn
    assert 'int gy = (int)(r->y + 20.0f);' in spawn
    # r7u79: Damage Details modal pure-white header on g_res_l_modal_lbl + fullscreen mask >= 1385
    assert 'cow_label_fix(g_res_l_modal_lbl, "피해 상세"' in dmg_open
    assert '1385.0f' in dmg_open
    assert 'button_middle_mediumlong1.png' in init
    assert 'button_middle_growequipment' not in init
    assert 'eg_rareability_bg.png' not in init
    assert 'locationnamebg.png' in init and 'result_bg.png' in init
    assert 'quest_result_animation.ssbp' in init
    assert 'step_level_bonus' in init


def test_c_fortuna_icons_via_p_spr_img_not_plist():
    rfm = RFM.read_text(encoding='utf-8')
    draw_icon = _fn_body(rfm, 'static void cow_fort_draw_icon')
    assert 'p_spr_img(icon' in draw_icon
    assert 'sz, sz' in draw_icon
    slots_fn = _fn_body(rfm, 'static void cow_fort_draw_top_slots')
    assert '80.0f, 0)' in slots_fn
    stage = _fn_body(rfm, 'static void cow_fort_draw_stage_base')
    assert '64.0f, 2)' in stage
    # r7u96: frame centered in button_item1 inner box (17..90); count label sits inside the
    # lower icon frame right-aligned at cx+32, cy+72 (56x16, fs12), text column at cx+102/188px.
    assert 'cx + 18.0f, cy + 18.0f, 72.0f, 72.0f, 1)' in stage
    assert 'cow_dvr_lbl(g_fort_l_card_ui, qbuf, cx + 32.0f, cy + 72.0f, 56.0f, 16.0f, c_white, 6, 12, 4)' in stage
    assert 'cow_label_fix(g_fort_l_card_ui, name, cx + 102.0f, cy + 16.0f, 188.0f, 24.0f, c_white, 4, 16, 1)' in stage
    assert 'cow_label_multi(g_fort_l_card_ui, desc, cx + 102.0f, cy + 42.0f, 188.0f, 46.0f, c_white, 1, 14, 2)' in stage
    slots_fn_text = _fn_body(rfm, 'static void cow_fort_draw_top_slots')
    assert 'cow_label_fix(g_fort_l_slot_ui, qbuf, sx + 10.0f, sy + 100.0f, 100.0f, 18.0f, c_white, 5, 14, 1)' in slots_fn_text
    assert 'cy + 80.0f' not in stage
    assert 'item_frame_6.png' not in stage
    # r7u79: no duplicate Korean header over tfa_obtainable_frame.png, halo centered at (cx-80, cy-120)
    assert '"획득한 보상"' not in stage
    assert '(int)(g_fort_box_cx - 80.0f), (int)(g_fort_box_cy - 120.0f)' in stage
    # r7u79: confirm popup count label >=120px wide on g_fort_l_pop_lbl
    popup = _fn_body(rfm, 'static void cow_fort_popup_open')
    assert 'cow_label_fix(g_fort_l_pop_lbl, qbuf' in popup and '128.0f' in popup
    # r7u79: single-line footer vertically centered via cow_label_fix
    footer = _fn_body(rfm, 'static void cow_fort_draw_footer')
    assert 'cow_label_fix(g_fort_l_card_ui, msg' in footer
    sel_fn = _fn_body(rfm, 'static void cow_fort_enter_select')
    assert 'equipgrow_bg.bmb' in sel_fn and 'common_bg_x-3.png' in sel_fn
    load = _fn_body(rfm, 'static void cow_rfm_fortuna_load')
    for sheet in ('image/ui/common/common.plist', 'image/ui/item/item_frame.plist',
                  'image/ui/quest/quest2.plist', 'image/ui/item/item.plist',
                  'image/ui/tfa/tfa.plist', 'image/ui/equipgrow/equipgrow.plist'):
        assert sheet in load, sheet
    render = _fn_body(rfm, 'static void cow_fort_render_state(void *self) {')
    for label in ('"포기"', '"교체"', '"보상 최종 수령"', '"돌아가기"'):
        assert label in render, label
    for bracketed in ('"[보상 보관]"', '"[보상 교체]"', '"[후보 포기]"', '"[보상 수령]"', '"[선택]"'):
        assert bracketed not in rfm, bracketed
    touch = _fn_body(rfm, 'static void cow_rfm_fortuna_touch_ended')
    assert 'COW_FORT_TAG_CAND0' in touch and 'COW_FORT_TAG_CLAIM' in touch and 'COW_FORT_TAG_RETURN' in touch


def test_r7u73_server_unlock_flags():
    """r7u73: cow_best_level first-record sets level_unlocked +
    echelon_unlocked; re-clearing the same (or a lower) best level
    clears both flags in the cow_tfa_end payload."""
    p = _FakePlayer()
    r = _win(p, 1)
    assert r.get('level_unlocked') == 1, r
    assert r.get('echelon_unlocked') == 1, r
    r = _win(p, 2)
    assert r.get('level_unlocked') == 0, r
    assert r.get('echelon_unlocked') == 0, r


def test_r7u73_c_official_art_and_ssbp_static():
    rfm = RFM.read_text(encoding='utf-8')
    # screen 8 unlock SSBP: play in cow_res_show_unlock + removeAnime cleanup via cow_res_ssbp_clear_all
    unlock = _fn_body(rfm, 'static void cow_res_show_unlock')
    assert 'tfa_result_animation.ssbp' in unlock
    assert 'tfa_results_levelechelon_unlocked/anime' in unlock
    assert 'tfa_results_level_unlocked/anime' in unlock
    assert '"echelon_unlocked"' in unlock
    play = _fn_body(rfm, 'static void *cow_ssbp_play')
    assert 'SS5PlayerList6sharedEv' in play or 'cow_ssbp_resolve' in play
    assert 'p_is_exist(loader, ssbp)' in play
    resolve = _fn_body(rfm, 'static void cow_ssbp_resolve')
    assert '_ZN2ss6Player7setLoopEi' in resolve
    assert 'removeAnimeEPN2ss6PlayerE' in resolve
    assert 'cow_ssbp_remove(g_res_unlock_ssbp)' in _fn_body(rfm, 'static void cow_res_ssbp_clear_all')
    for fn in ('static void cow_rfm_result_exit', 'static void cow_rfm_result_delete'):
        body = _fn_body(rfm, fn)
        assert 'cow_res_ssbp_clear_all()' in body, fn
    # screen 9 official frames (layout_tfa_obtained_reward_info.csv +
    # equipgrow select_area/select_footer measured coordinates)
    for art in ('tfa_obtainable_frame.png', 'item_slot_set.png', 'eg_ability_new.png',
                'eg_textbg.png', 'treasurebox_open.png', 'eg_rareability_frame.png'):
        assert art in rfm, art
    assert '"미획득"' in _fn_body(rfm, 'static void cow_fort_draw_top_slots')
    # screen 9 SSBP: halo + rare + acquire FX, tracked and released on redraw/exit/delete
    assert 'equipgrow_halo_yellow/anime' in rfm
    assert 'tfa_newreward_obtained/anime' in rfm
    assert 'tfa_ability_rare/anime' in rfm
    assert 'tfa_reward_new/anime' in rfm and 'tfa_flash/anime' in rfm
    assert 'g_fort_ssbp_perm[COW_FORT_SSBP_PERM_MAX]' in rfm
    assert 'cow_fort_ssbp_clear_perm()' in _fn_body(rfm, 'static void cow_fort_draw_stage_base')
    assert 'cow_fort_ssbp_clear_all()' in _fn_body(rfm, 'static void cow_fort_exit_to_top')
    assert 'cow_fort_ssbp_clear_all()' in _fn_body(rfm, 'static void cow_rfm_fortuna_delete')


def _cpk_members(raw):
    import port_gl_units as pgu
    _h, mem, _b = pgu.read_cpk(raw)
    out = {}
    for m in mem:
        body = m['body']
        try:
            body = pgu.crilayla_decompress(body)
        except Exception:
            pass
        out[f"{m['dir']}/{m['name']}"] = body
    return out


def test_assets_exist_in_jp_cpks():
    if not JP_BASE_APK.is_file():
        import pytest
        pytest.skip('JP base apk not present: %s' % JP_BASE_APK)
    with zipfile.ZipFile(JP_BASE_APK) as z:
        com = _cpk_members(z.read('assets/cpk/common.cpk'))
        res = _cpk_members(z.read('assets/cpk/resources.cpk'))
    com_frames = plistlib.loads(com['image/ui/common/common.plist'])['frames']
    for fn in ('button_middle_verylong1.png', 'button_middle_verylong2.png',
               'button_middle_long1.png', 'button_middle_long2.png',
               'button_middle1.png', 'button_middle2.png'):
        assert fn in com_frames, fn
    item_frames = plistlib.loads(res['image/ui/item/item_frame.plist'])['frames']
    assert 'item_frame_6.png' in item_frames
    # r7u73: official 940009 frames in the measured JP atlases
    assert 'image/ui/equipgrow/eg_bg.png' in res  # loose PNG, p_spr_img
    eg_frames = plistlib.loads(res['image/ui/equipgrow/equipgrow.plist'])['frames']
    for fn in ('eg_ability_new.png', 'eg_textbg.png', 'eg_ability_bg.png',
               'eg_rareability_frame.png', 'eg_uniqueability_frame.png'):
        assert fn in eg_frames, fn
    item_slot_frames = plistlib.loads(res['image/ui/item/item.plist'])['frames']
    assert 'item_slot_set.png' in item_slot_frames
    q_frames = plistlib.loads(res['image/ui/quest/quest2.plist'])['frames']
    assert 'result_raredrop.png' in q_frames

    if not TFA_COW_CPK.is_file():
        import pytest
        pytest.skip('packed tfa_cow.cpk not present: %s' % TFA_COW_CPK)
    tfa = _cpk_members(TFA_COW_CPK.read_bytes())
    tfa_frames = plistlib.loads(tfa['image/ui/tfa/tfa.plist'])['frames']
    for fn in ('tfa_obtainable_frame.png', 'tfa_bonus_reward_frame.png'):
        assert fn in tfa_frames, fn
    for fn in sorted(set(ui._FORTUNA_ICON_FILES.values())):
        assert ('/' + fn) in tfa or fn in tfa, fn


# ------------------------------------------------- r7u72 regressions ---

def test_r7u72_legacy_active_repair_and_end_cleanup():
    """Fix 1 (CRITICAL): legacy exvius_tfa['active'] dicts without the
    'mission' key crash upstream tfa_retire (KeyError: 'mission'); repair
    before the handler runs, and drop the stale arm when the CoW battle
    ends so a later retire/fix never reads it."""
    import jp_equip_grow

    # legacy dict -> mission synthesized from mission_id, marked dirty
    p = _FakePlayer()
    p.data['exvius_tfa'] = {'active': {'mission_id': COW_MID, 'boss_level': 15, 'season': 1}}
    jp_equip_grow._fix_legacy_tfa_active(p)
    active = p.data['exvius_tfa']['active']
    assert active['mission'] == COW_MID and p.dirty, active

    # already-armed dict untouched; non-dict junk cleared to None
    p2 = _FakePlayer()
    armed = {'mission': COW_MID, 'boss_level': 15}
    p2.data['exvius_tfa'] = {'active': armed}
    jp_equip_grow._fix_legacy_tfa_active(p2)
    assert p2.data['exvius_tfa']['active'] is armed and not p2.dirty
    p3 = _FakePlayer()
    p3.data['exvius_tfa'] = {'active': 42}
    jp_equip_grow._fix_legacy_tfa_active(p3)
    assert p3.data['exvius_tfa']['active'] is None and p3.dirty

    # battle-end cleanup: stale active arm dropped once the CoW mission ends
    p4 = _FakePlayer()
    p4.data['exvius_repeat'] = {'attempt': {'mid': COW_MID, 'sequence': 1,
                                            'status': 'completed', 'cleared': True,
                                            'v021_gl_paid': True}}
    p4.data['exvius_tfa'] = {'active': {'mission': COW_MID, 'boss_level': 15}}
    before = {'mid': COW_MID, 'status': 'pending'}
    orig_clear = jp_equip_grow._cow_clear_mission
    jp_equip_grow._cow_clear_mission = lambda mid: True
    try:
        assert jp_equip_grow.cow_mission_end_credit(p4, {}, before) == {}
    finally:
        jp_equip_grow._cow_clear_mission = orig_clear
    assert p4.data['exvius_tfa']['active'] is None and p4.dirty

    # a different mission's active arm is left alone
    p5 = _FakePlayer()
    p5.data['exvius_repeat'] = {'attempt': {'mid': COW_MID, 'sequence': 1,
                                            'status': 'completed', 'cleared': True,
                                            'v021_gl_paid': True}}
    other = {'mission': '98000019', 'boss_level': 15}
    p5.data['exvius_tfa'] = {'active': other}
    jp_equip_grow._cow_clear_mission = lambda mid: True
    try:
        jp_equip_grow.cow_mission_end_credit(p5, {}, before)
    finally:
        jp_equip_grow._cow_clear_mission = orig_clear
    assert p5.data['exvius_tfa']['active'] is other


def test_r7u72_skip_keeps_slots_and_promotes_queue():
    """Fix 2 (HIGH): skip discards ONLY the current candidate batch.
    Stored slots survive, the queued batch is promoted immediately, and
    only an empty candidates+queue+slots state becomes claimed (terminal)."""
    p = _FakePlayer()
    _win(p, 1)          # batch 1 pending on top
    r = _win(p, 2)      # batch 2 -> queue; payload still shows batch 1
    st = p.data['cow_tfa']['1']
    assert len(st['queue']) == 1 and r['queue_count'] == 1, r

    # store one candidate of batch 1 -> batch 2 promoted from the queue
    r = ui.handle(p, 'cow_tfa_fix:%s:%s' % (COW_MID, _tuple_of(r['candidates'][0])))
    assert r['ok'] == 1 and r['slots_count'] == 1 and r['pending'] == 1, r
    assert r['queue_count'] == 0 and r['cand_count'] == 3, r

    # skip the promoted batch: the stored slot survives, not claimed yet
    r = ui.handle(p, 'cow_tfa_fix:%s:skip' % COW_MID)
    assert r['ok'] == 1 and r.get('skipped') == 1, r
    assert r['slots_count'] == 1 and r['cand_count'] == 0 and not r['claimed'], r
    assert len(ui._tfa_parse_slots(st['slots'])) == 1

    # finalize now that everything is stored
    r = ui.handle(p, 'cow_tfa_fix:%s:' % COW_MID)
    assert r['ok'] == 1 and r['claimed'] == 1 and r['granted'] == 1, r

    # terminal skip: empty queue+slots -> claimed, stray finalize no-ops
    p2 = _FakePlayer()
    _win(p2, 1)
    r = ui.handle(p2, 'cow_tfa_fix:%s:skip' % COW_MID)
    assert r['ok'] == 1 and r.get('skipped') == 1 and r['claimed'] == 1, r
    st2 = p2.data['cow_tfa']['1']
    assert st2['candidates'] == '' and st2['slot_granted'] == []
    r = ui.handle(p2, 'cow_tfa_fix:%s:' % COW_MID)
    assert r['ok'] == 1 and r['claimed'] == 1 and r['granted'] == 0, r
    assert p2.bag == {} and p2.lapis == 0


def test_r7u72_finalize_blocks_pending_and_no_slots():
    """Fix 3 (HIGH): a stray [보상 수령] must never grant while rewards are
    unselected — server refuses with pending_candidates/no_slots (state
    untouched) and the C touch handler blocks the tap the same way."""
    p = _FakePlayer()
    r = _win(p, 1)  # 3 candidates pending, no slots stored
    st = p.data['cow_tfa']['1']
    before = (st['candidates'], st['pending'], st.get('claimed'), st.get('slots'))
    r = ui.handle(p, 'cow_tfa_fix:%s:' % COW_MID)
    assert r == {'ok': 0, 'reason': 'pending_candidates'}, r
    assert (st['candidates'], st['pending'], st.get('claimed'), st.get('slots')) == before

    # a queued batch behind stored slots also blocks finalize
    r = _win(p, 2)
    r = ui.handle(p, 'cow_tfa_fix:%s:%s' % (COW_MID, _tuple_of(r['candidates'][0])))
    assert r['ok'] == 1 and r['slots_count'] == 1 and r['pending'] == 1, r
    r = ui.handle(p, 'cow_tfa_fix:%s:' % COW_MID)
    assert r == {'ok': 0, 'reason': 'pending_candidates'}, r

    # everything stored but zero slots -> no_slots (e.g. after manual wipe)
    st['candidates'] = ''
    st['pending'] = False
    st['queue'] = []
    st['slots'] = ''
    r = ui.handle(p, 'cow_tfa_fix:%s:' % COW_MID)
    assert r == {'ok': 0, 'reason': 'no_slots'}, r
    assert not st.get('claimed')

    # client side: CLAIM is blocked unless candidates and queue are empty and >=1 slot is stored
    rfm = RFM.read_text(encoding='utf-8')
    claim_fn = _fn_body(rfm, 'static void cow_fort_apply_claim')
    assert 'cow_fort_arr_len("candidates") > 0 || cow_fort_arr_len("slots") <= 0' in claim_fn
    assert 'exvkr_json_get(g_cow_tfa_result, "queue_count")' in claim_fn


def test_r7u72_resume_no_pending_server_and_client():
    """Fix 4 (LOW): resume on a claimed batch returns ok=0/no_pending and
    the C screen-1 handler only switches to 940009 on ok==1 && claimed==0."""
    p = _FakePlayer()
    _win(p, 1)
    st = p.data['cow_tfa']['1']
    st['slots'] = ui._tfa_pack_slots([(50, 1, 150, 0)])
    st['candidates'] = ''
    st['pending'] = False
    st['queue'] = []
    r = ui.handle(p, 'cow_tfa_fix:%s:' % COW_MID)
    assert r['ok'] == 1 and r['claimed'] == 1, r

    rr = ui.handle(p, 'cow_tfa_resume:' + COW_MID)
    assert rr == {'ok': 0, 'reason': 'no_pending'}, rr

    cow = COW_C.read_text(encoding='utf-8')
    resume = _fn_body(cow, 'static void cow_top_resume_fortuna(void *self) {')
    assert 'exvkr_json_num(exvkr_json_get(j, "claimed"), 0) != 0' in resume


def test_r7u72_banner_y_static():
    """r7u80: the screen-1 [미수령 보상] button sits on layers getLayerId(4)/getLayerId(5)
    above the reward panel/slots at y=1018 (1018+80=1098 <= 1136 safe area),
    cow_m3_run_action uses p_node_run_action without blind vtable 0x3a8 dispatch,
    and cow_res_skip_anim stops Node actions + resets scale on r->bmp."""
    cow = COW_C.read_text(encoding='utf-8')
    rfm = RFM.read_text(encoding='utf-8')
    banner = _fn_body(cow, 'static void cow_set_layout_pending_fortuna(void *self)')
    assert 'p_get_layer_id(self, 4)' in banner
    assert 'p_get_layer_id(self, 5)' in banner
    assert 'float by = 1018.0f;' in banner
    assert 'if (by > 1018.0f) by = 1018.0f;' in banner
    assert 'p_top_btn_nobatch(self, layer_btn,' in banner
    assert 'cow_label_fix(layer_lbl,' in banner

    run_act = _fn_body(rfm, 'static void cow_m3_run_action(void *node, void *act)')
    assert '0x3a8' not in run_act
    assert 'p_node_run_action' in run_act

    skip_fn = _fn_body(rfm, 'static void cow_res_skip_anim(void *self)')
    assert 'p_node_stop_actions(r->bmp)' in skip_fn
    assert 'cow_rfm_scale(r->bmp, 1.0f)' in skip_fn


def test_r7u74_blind_audit_fixes_static():
    """M3 1:1 button/layer/SSBP safety invariants (supersedes r7u74)."""
    rfm = RFM.read_text(encoding='utf-8')

    # 1. cow_m3_create_btn always passes non-NULL pressed sprite `sp` to p_btn_nobatch
    btn_fn = _fn_body(rfm, 'static void *cow_m3_create_btn(')
    assert 'p_btn_nobatch(self, layer, x, y, tag, sn, NULL, sp, NULL)' in btn_fn
    assert 'if (!sn || !sp)' in btn_fn

    # 2. g_fort_btn_cand[3] tracked, created once, and cleared on delete
    assert 'static void *g_fort_btn_cand[3];' in rfm
    create_btns = _fn_body(rfm, 'static void cow_fort_create_buttons(')
    assert 'g_fort_btn_cand[i] = cow_m3_create_btn(' in create_btns
    assert 'g_fort_btn_cand[i] = NULL' in _fn_body(rfm, 'static void cow_rfm_fortuna_delete(')

    # 3. screen-8 unlock SSBP plays on g_res_l_fx (above score rows & buttons)
    unlock = _fn_body(rfm, 'static void cow_res_show_unlock(')
    assert '"tfa_results_levelechelon_unlocked/anime", g_res_l_fx' in unlock
    assert '"tfa_results_level_unlocked/anime", g_res_l_fx' in unlock

    # 4. SSBP loops never pass -1 (loop=0 infinite, loop=1 play-once)
    assert ', -1));' not in rfm


def test_r7u75_screen8_and_screen9_1to1_rebuild_static():
    """M3 1:1 Screen 8 (animated count-up + stamp) & Screen 9 (Phase 0 intro + Phase 1)."""
    rfm = RFM.read_text(encoding='utf-8')

    # Screen 8: no-op subheader, quest.plist loaded, locationnamebg + result_bg + count-up animation
    assert 'static void cow_rfm_result_init_subheader(void *self) { (void)self; }' in rfm
    res_load = _fn_body(rfm, 'static void cow_rfm_result_load(')
    assert 'image/ui/quest/quest.plist' in res_load
    res_init = _fn_body(rfm, 'static void cow_rfm_result_init(')
    assert 'cow_rfm_spr_at("locationnamebg.png", g_res_l_hdr' in res_init
    assert 'cow_rfm_spr_at("result_bg.png", g_res_l_panel_bg' in res_init
    assert 'COW_RES_ANIM_SLIDE_IN' in res_init
    res_upd = _fn_body(rfm, 'static void cow_rfm_result_update(')
    assert 'COW_RES_ANIM_ROWS' in res_upd and 'cow_res_finish_row(' in res_upd

    # Screen 9: Phase 0 treasurebox shrink animation intact + Phase 1 official CSV layouts
    intro = _fn_body(rfm, 'static void cow_fort_enter_intro(void *self) {')
    assert 'rb_board_treasurebox.png' in intro
    assert 'cow_rfm_scale(g_fort_intro_box, 3.0f)' in intro
    assert 'p_cc_seq(eo1, st2, hd' in intro
    fort_upd = _fn_body(rfm, 'static void cow_rfm_fortuna_update(')
    assert 'COW_FORT_PHASE_INTRO' in fort_upd and 'cow_fort_finish_intro(' in fort_upd


def test_r7u76_cold_resume_resolve_and_rare_badge_static():
    """Cold resume resolves button fns in cow_m3_btn_show & fortuna_init."""
    rfm = RFM.read_text(encoding='utf-8')

    btn_show = _fn_body(rfm, 'static void cow_m3_btn_show(')
    assert 'cow_dvr_top_resolve_fns();' in btn_show

    fort_init = _fn_body(rfm, 'static void cow_rfm_fortuna_init(')
    assert 'cow_dvr_top_resolve_fns();' in fort_init


def test_fortuna_desc_covers_all_policy_items_and_fallback():
    policy = ui._fortuna_policy()
    seen = set()
    for tier in ('1', '2', '3', '4', '5'):
        rows = (policy.get('tiers') or {}).get(tier) or []
        assert rows, tier
        for row in rows:
            k, i, c = (int(x) for x in str(row['reward']).split(':')[:3])
            rare = 1 if row.get('rare') else 0
            slot = ui._tfa_enrich_slot((k, i, c, rare))
            desc = slot.get('desc')
            assert isinstance(desc, str) and desc.strip(), (tier, row, slot)
            lines = desc.splitlines()
            assert 1 <= len(lines) <= 2, (row, desc)
            assert any('\uac00' <= ch <= '\ud7a3' for ch in desc), (row, desc)
            seen.add((k, i))
        for cand in ui.draw_fortuna(int(tier)):
            assert cand.get('desc') == ui._fortuna_desc(cand['kind'], cand['id'])
    assert len(seen) == 12
    # Unknown item falls back cleanly (never empty)
    assert ui._fortuna_desc(20, 999999999).strip()
    assert ui._fortuna_desc(23, 999999999).strip()


def test_tfa_payload_screen8_fields_and_challenge_bonus():
    p = _FakePlayer()
    p.data['exvius_repeat'] = {'attempt': {'mid': COW_MID, 'sequence': 1,
                                           'status': 'completed', 'cleared': True}}
    r = ui.handle(p, 'cow_tfa_end:%s:123456:3:42:7:15000:8000:1:' % COW_MID)
    assert r['ok'] == 1
    items_sum = sum(i['score'] for i in r['score_items'])
    step_score = next(i['score'] for i in r['score_items'] if i['key'] == 'step_level_bonus')
    assert r['step_level_bonus'] == step_score == 1000
    assert r['challenge_bonus'] == max(0, r['score_total'] - items_sum) == 0
    assert r['chance_time_bonus'] == 0
    assert r['stats'] == {
        'max_dmg_turn': 123456, 'weak_hits': 3, 'max_chain': 42, 'turns': 7,
        'final_morale': 15000, 'morale_gained': 8000, 'dead_count': 1,
    }
    assert all(c.get('desc') for c in r['candidates'])

    # Gambit score bonus -> positive challenge_bonus
    p2 = _FakePlayer()
    p2.data['cow_tfa_gambit_bonus'] = {'1': 50}
    p2.data['exvius_repeat'] = {'attempt': {'mid': COW_MID, 'sequence': 2,
                                            'status': 'completed', 'cleared': True}}
    r2 = ui.handle(p2, 'cow_tfa_end:%s:100000:2:20:5:10000:5000:0:' % COW_MID)
    assert r2['ok'] == 1
    items_sum2 = sum(i['score'] for i in r2['score_items'])
    assert r2['challenge_bonus'] == r2['score_total'] - items_sum2 > 0
    assert r2['chance_time_bonus'] == 0
    assert r2['step_level_bonus'] == 1000
    # Store -> slots carry desc, resume carries desc + screen8 fields
    rf = ui.handle(p2, 'cow_tfa_fix:%s:%s' % (COW_MID, _tuple_of(r2['candidates'][0])))
    assert rf['ok'] == 1 and rf['slots'][0]['desc']
    rr = ui.handle(p2, 'cow_tfa_resume:' + COW_MID)
    assert rr['ok'] == 1 and rr['slots'][0]['desc'] and rr['challenge_bonus'] == r2['challenge_bonus']


def test_tfa_cow_cpk_contains_screen8_layout_csvs():
    if not TFA_COW_CPK.is_file():
        import pytest
        pytest.skip('packed tfa_cow.cpk not present: %s' % TFA_COW_CPK)
    tfa = _cpk_members(TFA_COW_CPK.read_bytes())
    assert len(tfa) == 384, len(tfa)
    for name in ('layout_mission_result_main_tfa.csv', 'layout_mission_result_unlock_tfa.csv'):
        key = 'layout/mission/' + name
        assert key in tfa, key
        src = ROOT / 'tools/cow_ref/extra_layouts/layout/mission' / name
        assert tfa[key] == src.read_bytes(), name


def test_r7u82_top_reflects_stored_and_claimed_fortuna_slots():
    """Screen 1 (940000) top() returns all 4 open slots, stored Fortuna slots
    with icon_file/count/is_rare, reward_claimed flag after finalize, and
    resets slots only when a new post-claim victory starts."""
    p = _FakePlayer()

    # Fresh state: 4 open slots, 0 stored, empty label = '미획득'
    top0 = ui.handle(p, 'cow_top:' + COW_AREA)
    assert top0['ok'] == 1
    assert top0['reward_slots_max'] == 4 and top0['reward_slots_user'] == 4
    assert top0['slots'] == [] and top0['slots_count'] == 0 and top0['reward_claimed'] == 0
    assert top0['texts']['TFA_GET_REWARD_OBTAINED_REWARD_EMPTY'] == '미획득'

    # Store 2 rewards across 2 wins -> top() immediately mirrors both slots
    stored = []
    for seq in (1, 2):
        r = _win(p, seq)
        pick = r['candidates'][0]
        rf = ui.handle(p, 'cow_tfa_fix:%s:%s' % (COW_MID, _tuple_of(pick)))
        assert rf['ok'] == 1 and rf['slots_count'] == seq
        stored.append(pick)
        top_cur = ui.handle(p, 'cow_top:' + COW_AREA)
        assert top_cur['pending_fortuna'] == 1
        assert top_cur['reward_claimed'] == 0
        assert top_cur['slots_count'] == seq and len(top_cur['slots']) == seq
        for idx, want in enumerate(stored):
            got = top_cur['slots'][idx]
            assert (got['kind'], got['id'], got['count'], got['is_rare']) == (
                want['kind'], want['id'], want['count'], want['is_rare'])
            assert got['icon_file'] == want['icon_file'] and got['icon'] == got['icon_file']
            assert got['name'] == want['name']

    # Finalize claim -> slots stay visible on Screen 1 with reward_claimed=1 (GL 1:1)
    want_bag, want_lapis = _expected_bag(stored)
    rc = ui.handle(p, 'cow_tfa_fix:%s:' % COW_MID)
    assert rc['ok'] == 1 and rc['claimed'] == 1 and rc['granted'] == 2
    assert p.bag == want_bag and p.lapis == want_lapis
    top_claimed = ui.handle(p, 'cow_top:' + COW_AREA)
    assert top_claimed['pending_fortuna'] == 0
    assert top_claimed['reward_claimed'] == 1
    assert top_claimed['slots_count'] == 2 and len(top_claimed['slots']) == 2

    # Next clear after claim starts a fresh batch -> top() slots clear
    _win(p, 3)
    top_next = ui.handle(p, 'cow_top:' + COW_AREA)
    assert top_next['pending_fortuna'] == 1 and top_next['reward_claimed'] == 0
    assert top_next['slots_count'] == 0 and top_next['slots'] == []

    # C static contract: cow_set_layout_reward renders g_top['slots'] with icon,
    # count (>1), rare frame (item_frame_5), claimed stamp (mail_receipt), and empty label.
    cow = COW_C.read_text(encoding='utf-8')
    rew = _fn_body(cow, 'static void cow_set_layout_reward(void *self) {')
    assert 'exvkr_json_get(g_top, "slots")' in rew
    assert 'cow_top_int("reward_claimed", 0)' in rew
    assert 'p_spr_img(icon, layer3' in rew
    assert 'item_frame_5.png' in rew and 'item_frame_6.png' in rew
    assert 'mail_receipt.png' in rew
    assert 'exvkr_cow_fmt_comma' in rew and 'cow_label_fix_z(layer3' in rew


