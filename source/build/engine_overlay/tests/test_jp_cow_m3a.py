"""r7u65 M3-A: CoW tfa_end/tfa_fix/tfa_resume + battle result scene 940008.

Ground truth:
- Score spec: 8 items (quest flat 50000; 1-turn damage 30000 @ 2.5e9;
  weakness 1700/hit cap 10000; turns 10000 @<=10 then -1000/turn; chain
  100/cap 10000; final morale cap 10000 @ morale_max; gained 1pt cap 30000;
  step/level tier table + (level-1)*100) x challenge permyriad.
- MissionEndScene::updateEvent (0x19dcd50) disasm on pristine JP libgame:
  ldr w8,[x0,#0x544]; cmp w8,#1; b.ne ret; success tail-br vtable+0x6a8.
  Entry word 0xf81d0ff5, cmp word 0x7100051f.
- quest_ev_icon_{sss,ss,s,a,b,c} and _small_ variants exist in JP
  resources.cpk quest2.plist (measured sizes: big up to 130x78, small 26h).
"""
from __future__ import annotations

import plistlib
import random
import re
import struct
import subprocess
import sys
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
OVERLAY = ROOT / 'build/engine_overlay'
STATIC_SRC = ROOT / 'build/static_patch/src'
COW_C = STATIC_SRC / 'jp_cow.c'
RFM = STATIC_SRC / 'jp_cow_rfm.inc'
MORALE = STATIC_SRC / 'jp_morale.c'
EXVKR_H = STATIC_SRC / 'exvkr.h'
COW_JSON = ROOT / 'build/static_patch/sites/jp_cow.json'
JP_LIBGAME = ROOT / 'build/out/static_patch/gen/_jp_libgame.so'
COW_MID = '98000018'  # season 9530 tier 1 (cow_season 1), target level 15
NON_COW_MID = '71000101'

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


def _items_by_key(score):
    return {i['key']: i for i in score['items']}


# ---------------------------------------------------------------- score ---

def test_score_items_boundaries_and_grades():
    s = ui.compute_cow_score(1, 1)
    by = _items_by_key(s)
    assert [i['key'] for i in s['items']] == [
        'quest_clear', 'max_damage_turn', 'weakness_hits', 'turns', 'max_chain',
        'final_morale', 'morale_gained', 'step_level_bonus']
    assert by['quest_clear']['score'] == 50000 and by['quest_clear']['grade'] == 'SSS'
    assert by['max_damage_turn']['score'] == 0 and by['max_damage_turn']['grade'] == 'C'
    assert by['turns']['score'] == 0 and by['turns']['grade'] == 'C'  # r7u66: turns=0 = unmeasured, never max
    # r7u71: official GL Echelon 1-1 step/level bonus is 1,000pt (was 0)
    assert by['step_level_bonus']['score'] == 1000 and by['step_level_bonus']['max'] == 1000
    assert s['total'] == 51000 and s['grade'] == 'B'

    s = ui.compute_cow_score(1, 1, max_dmg_turn=2_500_000_000, weak_hits=6, max_chain=100,
                             turns=10, final_morale=20000, morale_gained=30000)
    by = _items_by_key(s)
    assert by['max_damage_turn']['score'] == 30000
    assert by['weakness_hits']['score'] == 10000  # 6*1700=10200 capped
    assert by['max_chain']['score'] == 10000
    assert by['final_morale']['score'] == 10000
    assert by['morale_gained']['score'] == 30000
    assert s['subtotal'] == 151000 and s['total'] == 151000 and s['grade'] == 'SSS'
    assert all(i['grade'] == 'SSS' for i in s['items'])

    # caps and floors
    s = ui.compute_cow_score(5, 99, max_dmg_turn=9_999_999_999, weak_hits=99, max_chain=999,
                             turns=25, final_morale=999999, morale_gained=999999)
    by = _items_by_key(s)
    assert by['max_damage_turn']['score'] == 30000
    assert by['weakness_hits']['score'] == 10000
    assert by['max_chain']['score'] == 10000
    assert by['turns']['score'] == 0  # 10000 - 15*1000 < 0 -> floor
    assert by['final_morale']['score'] == 10000
    assert by['morale_gained']['score'] == 30000
    assert by['step_level_bonus']['score'] == 21000 + 98 * 100 == 30800
    assert s['total'] == 170800 and s['grade'] == 'SSS'  # turns floored at 0 in this case

    # per-item grade fractions
    s = ui.compute_cow_score(1, 1, max_dmg_turn=2_500_000_000 // 2, weak_hits=3, turns=11)
    by = _items_by_key(s)
    assert by['max_damage_turn']['score'] == 15000 and by['max_damage_turn']['grade'] == 'A'  # 0.50
    assert by['weakness_hits']['score'] == 5100 and by['weakness_hits']['grade'] == 'A'  # 0.51
    assert by['turns']['score'] == 9000 and by['turns']['grade'] == 'SSS'  # 0.90

    # challenge multiplier applies to the total only
    s1 = ui.compute_cow_score(2, 21, turns=10)
    s2 = ui.compute_cow_score(2, 21, turns=10, score_bonus_permyriad=1500)
    assert s2['subtotal'] == s1['subtotal']
    assert s2['total'] == s1['total'] * 3 // 2
    assert _items_by_key(s2)['quest_clear']['score'] == 50000

    # step table per tier at tier-min level: 1000/6000/11000/16000/21000 + (lv-1)*100
    for tier, lv, want in ((1, 1, 1000), (2, 21, 8000), (3, 41, 15000), (4, 61, 22000), (5, 81, 29000)):
        got = _items_by_key(ui.compute_cow_score(tier, lv))['step_level_bonus']['score']
        assert got == want, (tier, lv, got, want)


# ----------------------------------------------------------------- draw ---

def test_draw_fortuna_three_distinct_and_rare_flags():
    rng = random.Random(7)
    for tier in (1, 2, 3, 4, 5):
        drawn = ui.draw_fortuna(tier, 1000, rng.randrange)
        assert len(drawn) == 3, drawn
        rewards = [c['reward'] for c in drawn]
        assert len(set(rewards)) == 3, ('duplicates', rewards)
        policy = {(int(r['reward'].split(':')[0]), int(r['reward'].split(':')[1])): r
                  for r in ui._fortuna_policy()['tiers'][str(tier)]}
        for c in drawn:
            row = policy[(c['kind'], c['id'])]
            assert c['is_rare'] == (1 if row.get('rare') else 0), c
            assert c['count'] == c['base_count']
            assert c['icon_file'] == ui._fortuna_icon_file(c['kind'], c['id']), c
            assert c['name'] == ui._fortuna_name(c['kind'], c['id'])
    # drop permyriad scales counts
    drawn = ui.draw_fortuna(1, 2000, random.Random(1).randrange)
    assert all(c['count'] == max(1, c['base_count'] * 2) for c in drawn), drawn
    # degenerate randbelow -> first rows only, still distinct
    drawn = ui.draw_fortuna(1, 1000, lambda total: 0)
    assert len({c['reward'] for c in drawn}) == 3


# ------------------------------------------------------------- tfa_end ---

_STATS = 'cow_tfa_end:%s:2500000000:6:50:8:15000:12345:1:' % COW_MID


def test_tfa_end_idempotent_and_best_updates():
    p = _FakePlayer()
    p.data['exvius_repeat'] = {'attempt': {'mid': COW_MID, 'sequence': 3, 'status': 'completed', 'cleared': True}}
    r1 = ui.handle(p, _STATS)
    assert r1['ok'] == 1 and r1['mid'] == int(COW_MID), r1
    assert r1['season'] == 1 and r1['tier'] == 1, r1
    assert len(r1['candidates']) == 3 and r1['pending'] == 1
    assert len(r1['score_items']) == 8
    st = p.data['cow_tfa']['1']
    assert st['settlements'] == ['%s:3' % COW_MID], st
    assert r1['best_score'] == r1['score_total'] > 0
    assert r1['is_new_best'] == 1
    assert p.data['cow_best_level']['1'] == r1['level'] == st['level']
    assert r1['level_unlocked'] == 1

    # second call with different stats: same candidates, score not recomputed
    r2 = ui.handle(p, 'cow_tfa_end:%s:1:0:0:99:0:0:0:' % COW_MID)
    assert [c['reward'] for c in r2['candidates']] == [c['reward'] for c in r1['candidates']]
    assert r2['score_total'] == r1['score_total'] and r2['best_score'] == r1['best_score']
    assert p.data['cow_tfa']['1']['settlements'] == ['%s:3' % COW_MID]

    # resume returns the pending batch
    rr = ui.handle(p, 'cow_tfa_resume:' + COW_MID)
    assert rr['ok'] == 1 and len(rr['candidates']) == 3


def test_tfa_end_rejects_non_cow_and_settle_skips_defeat():
    p = _FakePlayer()
    assert ui.handle(p, 'cow_tfa_end:%s:1:1:1:1:1:1:0:' % NON_COW_MID)['ok'] == 0
    assert 'cow_tfa' not in p.data
    assert ui.tfa_end_settle(p, NON_COW_MID, {'sequence': 1}, {}) is None

    import jp_equip_grow
    # defeat (cleared=False) and non-CoW clear never settle via mission_end_credit
    for mid, cleared in ((COW_MID, False), (NON_COW_MID, True)):
        q = _FakePlayer()
        attempt = {'mid': mid, 'status': 'pending'}
        q.data['exvius_repeat'] = {'attempt': attempt}
        before = dict(attempt)
        attempt.update(status='completed', cleared=cleared)
        out = {'09HRWXDf': [{}]}
        res = jp_equip_grow.cow_mission_end_credit(q, out, before)
        assert res is out
        assert 'cow_tfa' not in q.data, (mid, cleared)


# ------------------------------------------------------- r7u66 regressions ---

def _win_attempt(p, seq):
    p.data['exvius_repeat'] = {'attempt': {'mid': COW_MID, 'sequence': seq,
                                           'status': 'completed', 'cleared': True}}
    return p.data['exvius_repeat']['attempt']


def _expected_total(level, dmg, weak, chain, turns, morale, gained):
    return ui.compute_cow_score(1, level, max_dmg_turn=dmg, weak_hits=weak, max_chain=chain,
                                turns=turns, final_morale=morale, morale_gained=gained)['total']


def test_r7u66_repeat_wins_scored_while_pending_unclaimed():
    p = _FakePlayer()
    # win 1: credit (stats=None) draws candidates, bridge scores it
    att = _win_attempt(p, 1)
    st = ui.tfa_end_settle(p, COW_MID, att, None)
    assert st['pending'] and len(ui._tfa_parse_slots(st['candidates'])) == 3
    assert st['last_result_key'] == '%s:1' % COW_MID and st['last_stats_applied'] is False
    assert st['best_score'] == 0
    cand1 = st['candidates']
    r1 = ui.handle(p, 'cow_tfa_end:%s:100:1:10:5:10000:100:0:' % COW_MID)
    assert r1['ok'] == 1, r1
    lvl = st['level']
    assert r1['score_total'] == _expected_total(lvl, 100, 1, 10, 5, 10000, 100)
    assert st['best_score'] == r1['score_total'] and st['last_stats_applied'] is True

    # win 2 while batch 1 is still unpicked: candidates queue, score still lands
    att = _win_attempt(p, 2)
    ui.tfa_end_settle(p, COW_MID, att, None)
    assert st['candidates'] == cand1 and len(st['queue']) == 1
    assert st['last_result_key'] == '%s:2' % COW_MID and st['last_stats_applied'] is False
    r2 = ui.handle(p, 'cow_tfa_end:%s:200:2:20:4:12000:30000:0:' % COW_MID)
    assert r2['ok'] == 1, r2
    assert r2['score_total'] == _expected_total(lvl, 200, 2, 20, 4, 12000, 30000)
    assert r2['score_total'] > r1['score_total']
    assert st['best_score'] == r2['score_total'] and r2['is_new_best'] == 1
    want_cand1 = [ui._tfa_enrich_slot(s)['reward'] for s in ui._tfa_parse_slots(cand1)]
    assert [c['reward'] for c in r2['candidates']] == want_cand1

    # win 3: same story, queue grows, best only moves when the score does
    _win_attempt(p, 3)
    ui.tfa_end_settle(p, COW_MID, p.data['exvius_repeat']['attempt'], None)
    assert len(st['queue']) == 2
    r3 = ui.handle(p, 'cow_tfa_end:%s:50:0:0:25:0:0:2:' % COW_MID)
    assert r3['ok'] == 1, r3
    assert r3['score_total'] == _expected_total(lvl, 50, 0, 0, 25, 0, 0)
    assert st['best_score'] == r2['score_total'] and r3['is_new_best'] == 0
    assert st['candidates'] == cand1  # batch 1 still pending on top

    # bridge re-call for the same key: idempotent, no rescore/redraw
    r3b = ui.handle(p, 'cow_tfa_end:%s:999999:9:9:1:20000:30000:0:' % COW_MID)
    assert r3b['score_total'] == r3['score_total'] and len(st['queue']) == 2
    assert st['settlements'] == ['%s:%d' % (COW_MID, i) for i in (1, 2, 3)]


def test_r7u66_tfa_end_rejects_not_cleared():
    stats = 'cow_tfa_end:%s:100:1:1:5:10000:10:0:' % COW_MID
    variants = [
        {},                                                   # no attempt
        {'mid': COW_MID, 'sequence': 1, 'status': 'pending'},  # in battle
        {'mid': COW_MID, 'sequence': 1, 'status': 'completed', 'cleared': False},  # defeat
        {'mid': COW_MID, 'sequence': 1, 'status': 'completed'},                  # cleared missing
        {'mid': COW_MID, 'sequence': 1, 'status': 'retired', 'cleared': True},    # retire
        {'mid': NON_COW_MID, 'sequence': 1, 'status': 'completed', 'cleared': True},
    ]
    for att in variants:
        p = _FakePlayer()
        if att:
            p.data['exvius_repeat'] = {'attempt': att}
        r = ui.handle(p, stats)
        assert r['ok'] == 0 and r.get('reason') == 'not_cleared', (att, r)
        assert 'cow_tfa' not in p.data, att

    # forged bridge after a real win: rejected, settled state untouched
    p = _FakePlayer()
    _win_attempt(p, 1)
    assert ui.handle(p, stats)['ok'] == 1
    st = p.data['cow_tfa']['1']
    before = (st['best_score'], st['pending'], list(st.get('queue') or []), st['candidates'])
    p.data['exvius_repeat']['attempt'] = {'mid': COW_MID, 'sequence': 9, 'status': 'pending'}
    r = ui.handle(p, stats)
    assert r == {'ok': 0, 'reason': 'not_cleared'}, r
    assert (st['best_score'], st['pending'], list(st.get('queue') or []), st['candidates']) == before


def test_r7u66_turns_zero_scores_zero():
    for turns in (0, -3):
        by = _items_by_key(ui.compute_cow_score(1, 1, turns=turns))
        assert by['turns']['score'] == 0 and by['turns']['grade'] == 'C', turns
    assert _items_by_key(ui.compute_cow_score(1, 1, turns=1))['turns']['score'] == 10000


def test_r7u66_tfa_fix_partial_failure_retry_no_duplicate():
    import jp_compat
    p = _FakePlayer()
    _win_attempt(p, 1)
    assert ui.handle(p, 'cow_tfa_end:%s:100:1:1:5:10000:10:0:' % COW_MID)['ok'] == 1
    st = p.data['cow_tfa']['1']
    st['slots'] = ui._tfa_pack_slots([(50, 1, 150, 0), (20, 293000200, 2, 0)])
    st.pop('slot_granted', None)
    # r7u72: finalize now requires the whole batch stored — drop the
    # unselected candidates/queue so the gate passes and the grant path runs
    st['candidates'] = ''
    st['pending'] = False
    st['queue'] = []

    orig = jp_compat._grant_v021_reward_list
    failed = {'done': False}

    def flaky(player_, rows):
        if rows and rows[0]['kind'] == 20 and not failed['done']:
            failed['done'] = True
            return []
        return orig(player_, rows)

    jp_compat._grant_v021_reward_list = flaky
    try:
        r1 = ui.handle(p, 'cow_tfa_fix:%s:' % COW_MID)
        assert r1['ok'] == 0 and p.lapis == 150 and p.bag == {}, (r1, p.lapis, p.bag)
        assert st['slot_granted'] == [True, False] and not st.get('claimed')
        r2 = ui.handle(p, 'cow_tfa_fix:%s:' % COW_MID)
    finally:
        jp_compat._grant_v021_reward_list = orig
    assert r2['ok'] == 1 and r2['claimed'] == 1, r2
    assert p.lapis == 150, p.lapis  # slot 0 not re-granted on retry
    assert p.bag == {(20, 293000200): 2}, p.bag


def test_r7u66_gambit_split_and_stash_consumed():
    tbl = ui._gambit_tables()['mst']
    split = [(gid, int(r.get('b9ee82af') or 0), int(r.get('eda4d200') or 0))
             for gid, r in tbl.items()
             if int(r.get('b9ee82af') or 0) != int(r.get('eda4d200') or 0)]
    assert split, 'need a gambit whose challenge/drop pct differ'
    gid, score_pct, drop_pct = split[0]
    want_score_pm, want_drop_pm = 1000 + 10 * score_pct, 1000 + 10 * drop_pct

    # explicit gambit ids: challenge/drop permyriads computed separately,
    # and the depart stash is consumed by the completed settle
    p = _FakePlayer()
    p.data['cow_tfa_gambit_bonus'] = {'1': 77}
    _win_attempt(p, 1)
    r = ui.handle(p, 'cow_tfa_end:%s:100:1:1:5:10000:10:0:%s' % (COW_MID, gid))
    assert r['ok'] == 1, r
    st = p.data['cow_tfa']['1']
    assert st['score']['score_bonus_permyriad'] == want_score_pm, st['score']
    assert st['drop_bonus_permyriad'] == want_drop_pm, st
    assert '1' not in p.data['cow_tfa_gambit_bonus']

    # no ids: stash fallback applies (summed pct to score only, drop stays 1000), still consumed
    q = _FakePlayer()
    q.data['cow_tfa_gambit_bonus'] = {'1': 25}
    _win_attempt(q, 1)
    r = ui.handle(q, 'cow_tfa_end:%s:100:1:1:5:10000:10:0:' % COW_MID)
    assert r['ok'] == 1, r
    st = q.data['cow_tfa']['1']
    assert st['score']['score_bonus_permyriad'] == 1250
    assert st['drop_bonus_permyriad'] == 1000
    assert '1' not in q.data['cow_tfa_gambit_bonus']


def test_r7u66_client_latch_snapshot_button_frames():
    cow = COW_C.read_text(encoding='utf-8')
    rfm = RFM.read_text(encoding='utf-8')
    handler = _fn_body(cow, 'int exvkr_h_cow_mission_end_update')
    assert '[COW_M3] stats snapshot invalid' in handler
    assert 'if (!exvkr_cow_battle_stats_snapshot' in handler
    assert 'turns < 1' in handler
    assert 'g_cow_snap_turns < 1' in MORALE.read_text(encoding='utf-8')
    assert 'g_cow_tfa_end_self = NULL' in _fn_body(rfm, 'static void cow_rfm_result_exit')
    assert 'g_cow_tfa_end_self = NULL' in _fn_body(rfm, 'static void cow_dvr_turn_off')
    assert 'g_cow_tfa_end_self = NULL' in _fn_body(rfm, 'static void cow_rfm_start_mission')
    # r7u67: the latch is also released on depart cleanup and scene delete
    assert 'g_cow_tfa_end_self = NULL' in _fn_body(rfm, 'static void cow_cow_depart_cleanup')
    assert 'g_cow_tfa_end_self = NULL' in _fn_body(rfm, 'static void cow_rfm_result_delete')
    init = _fn_body(rfm, 'static void cow_rfm_result_init')
    # M3 1:1: clean common.plist mediumlong/mini_long blue buttons (never growequipment)
    assert 'button_middle_mediumlong1.png' in init
    assert 'button_middle_mediumlong2.png' in init
    assert 'button_middle_growequipment' not in init
    assert 'mission_result_btn_next_offset' in init
    btn_lbls = _fn_body(rfm, 'static void cow_res_draw_button_labels')
    assert '"다음"' in btn_lbls and '"피해 상세"' in btn_lbls


def test_r7u67_tfa_end_credit_fallback_after_attempt_lost():
    # credit approved the clear, then exvius_repeat was emptied (attempt
    # lost): cow_tfa_end must still settle under the credit key.
    p = _FakePlayer()
    att = _win_attempt(p, 7)
    st = ui.tfa_end_settle(p, COW_MID, att, None)
    assert st['credit_key'] == '%s:7' % COW_MID and st['pending']
    cand = st['candidates']
    p.data['exvius_repeat'] = {}
    r = ui.handle(p, 'cow_tfa_end:%s:100:1:10:5:10000:100:0:' % COW_MID)
    assert r['ok'] == 1, r
    assert r['score_total'] == _expected_total(st['level'], 100, 1, 10, 5, 10000, 100)
    # same settlement key: no second Fortuna draw, stats applied once
    assert st['settlement_key'] == '%s:7' % COW_MID
    assert st['settlements'] == ['%s:7' % COW_MID] and st['candidates'] == cand
    assert st['last_stats_applied'] is True

    # a credit key approved for a different mid stays rejected
    q = _FakePlayer()
    q.data['cow_tfa'] = {'1': {'credit_key': '98000019:3', 'last_result_key': '98000019:3'}}
    r2 = ui.handle(q, 'cow_tfa_end:%s:100:1:10:5:10000:100:0:' % COW_MID)
    assert r2 == {'ok': 0, 'reason': 'not_cleared'}, r2


def test_r7u67_sequence_zero_keeps_own_key():
    assert ui._tfa_settlement_key(COW_MID, {'sequence': 0}) == '%s:0' % COW_MID
    assert ui._tfa_settlement_key(COW_MID, {'sequence': 1}) == '%s:1' % COW_MID
    assert ui._tfa_settlement_key(COW_MID, {'attempt_id': 0}) == '%s:0' % COW_MID
    assert ui._tfa_settlement_key(COW_MID, {}) == COW_MID
    assert ui._tfa_settlement_key(COW_MID, {'sequence': ''}) == COW_MID

    p = _FakePlayer()
    _win_attempt(p, 0)
    assert ui.handle(p, 'cow_tfa_end:%s:100:1:10:5:10000:100:0:' % COW_MID)['ok'] == 1
    st = p.data['cow_tfa']['1']
    assert st['settlements'] == ['%s:0' % COW_MID]
    _win_attempt(p, 1)
    assert ui.handle(p, 'cow_tfa_end:%s:200:2:20:4:12000:200:0:' % COW_MID)['ok'] == 1
    assert st['settlements'] == ['%s:0' % COW_MID, '%s:1' % COW_MID]


# -------------------------------------------------------------- tfa_fix ---

def _seeded_player():
    p = _FakePlayer()
    p.data['exvius_repeat'] = {'attempt': {'mid': COW_MID, 'sequence': 1, 'status': 'completed', 'cleared': True}}
    ui.handle(p, 'cow_tfa_end:%s:100:1:1:5:10000:10:0:' % COW_MID)
    st = p.data['cow_tfa']['1']
    st['candidates'] = ui._tfa_pack_slots([(50, 1, 150, 0), (23, 110160, 1, 0), (20, 293000200, 2, 0)])
    st['pending'] = True
    st['slots'] = ''
    st['last_choice'] = ''
    return p, st


def test_tfa_fix_grants_normalized_and_blocks_duplicates():
    p, st = _seeded_player()
    # pick the GL NV EX ticket candidate, then finalize with ''
    r = ui.handle(p, 'cow_tfa_fix:%s:23:110160:1-0' % COW_MID)
    assert r['ok'] == 1 and r['pending'] == 0, r
    assert [(s['kind'], s['id'], s['count']) for s in r['slots']] == [(23, 110160, 1)]
    # duplicate pick (same choice, no pending) is a no-op
    r2 = ui.handle(p, 'cow_tfa_fix:%s:23:110160:1-0' % COW_MID)
    assert r2['ok'] == 1 and len(r2['slots']) == 1
    # finalize: GL 110160 must land as JP important 160, never the GL id
    r3 = ui.handle(p, 'cow_tfa_fix:%s:' % COW_MID)
    assert r3['ok'] == 1 and r3['claimed'] == 1, r3
    assert p.bag == {(23, 160): 1}, p.bag
    assert p.lapis == 0
    # duplicate finalize: claimed guard, zero re-grant
    r4 = ui.handle(p, 'cow_tfa_fix:%s:' % COW_MID)
    assert r4['ok'] == 1 and r4['claimed'] == 1
    assert p.bag == {(23, 160): 1}

    # lapis candidate grants currency, not a bag row
    p2, _st2 = _seeded_player()
    assert ui.handle(p2, 'cow_tfa_fix:%s:50:1:150-0' % COW_MID)['ok'] == 1
    assert ui.handle(p2, 'cow_tfa_fix:%s:' % COW_MID)['claimed'] == 1
    assert p2.lapis == 150 and p2.bag == {}, (p2.lapis, p2.bag)

    # non-candidate pick rejected; skip discards without granting
    p3, _ = _seeded_player()
    assert ui.handle(p3, 'cow_tfa_fix:%s:23:999999:1-0' % COW_MID)['ok'] == 0
    r = ui.handle(p3, 'cow_tfa_fix:%s:skip' % COW_MID)
    assert r['ok'] == 1 and r.get('skipped') == 1 and r['pending'] == 0
    # r7u72: skip with empty queue+slots is terminal (claimed); a stray
    # finalize short-circuits on the claimed guard and never grants
    r5 = ui.handle(p3, 'cow_tfa_fix:%s:' % COW_MID)
    assert r5['ok'] == 1 and r5['claimed'] == 1, r5
    assert p3.bag == {} and p3.lapis == 0


def test_gl_to_jp_normalization_table():
    assert ui._normalize_fortuna_reward(23, 110160) == (23, 160)
    assert ui._normalize_fortuna_reward(23, 110170) == (23, 170)
    assert ui._normalize_fortuna_reward(23, 110180) == (23, 180)
    assert ui._normalize_fortuna_reward(50, 1) == (50, 1)
    assert ui._normalize_fortuna_reward(20, 293000100) == (20, 293000100)
    assert ui._normalize_fortuna_reward(23, 50) == (23, 50)


# ------------------------------------------------------- disasm + sites ---

def _word_at(off):
    raw = JP_LIBGAME.read_bytes()
    return struct.unpack_from('<I', raw, off)[0]


def test_mission_end_site_expect_bytes_measured():
    assert JP_LIBGAME.is_file(), JP_LIBGAME
    # entry: str x21,[sp,#-0x30]!
    assert _word_at(0x19dcd50) == 0xF81D0FF5
    # ldr w8,[x0,#0x544]
    assert _word_at(0x19dcd60) == 0xB9454408
    # cmp w8,#1
    assert _word_at(0x19dcd64) == 0x7100051F
    # b.ne +0x40 -> 0x19dcdb0 ret path
    assert _word_at(0x19dcd68) == 0x54000241
    import json
    sites = json.loads(COW_JSON.read_text(encoding='utf-8'))
    hit = [s for s in sites if s.get('handler') == 'cow_mission_end_update']
    assert len(hit) == 1, hit
    assert hit[0]['kind'] == 'attach' and hit[0]['offset'] == '0x19dcd50'
    assert hit[0]['expect'] == '0xf81d0ff5'
    assert '0x544' in hit[0]['note']


def _fn_body(src, name):
    i = src.index(name)
    j = src.index('\n}\n', i)
    return src[i:j]


def test_client_result_scene_guards_and_slots():
    cow = COW_C.read_text(encoding='utf-8')
    rfm = RFM.read_text(encoding='utf-8')
    handler = _fn_body(cow, 'int exvkr_h_cow_mission_end_update')
    # triple-isolation guard, verbatim pieces
    assert 'state != 1' in handler and '0x544' in handler
    assert 'g_cow_end_pending == 2' in handler
    assert 'g_cow_result_pending_mid == mid' in handler  # r7u69 result latch guard
    assert 'g_cow_dvr_active || g_cow_depart_started' in handler
    assert 'mid < 98000000 || mid > 98009999' in _fn_body(cow, 'cow_tfa_battle_mid')
    assert 'exvkr_cow_battle_stats_snapshot' in handler
    assert 'cow_tfa_end:%d:' in handler
    assert 'COW_RESULT_SCENE_ID' in handler
    # native transition blocked by zeroing the verified completion state
    assert "+ 0x544) = 0" in handler
    # create dispatch for 940008
    assert '#define COW_RESULT_SCENE_ID 940008' in cow
    assert 'cow_rfm_result_create()' in cow
    # vtable 4-slot pattern (same offsets as 940005/940007)
    create = _fn_body(rfm, 'static void *cow_rfm_result_create')
    for slot, fn in (('0x558', 'cow_rfm_result_init'), ('0x760', 'cow_rfm_result_update'),
                     ('0x780', 'cow_rfm_result_init_subheader'), ('0x798', 'cow_rfm_result_back'),
                     ('0x5b8', 'cow_rfm_result_load'), ('0x560', 'cow_rfm_result_visible'),
                     ('0x578', 'cow_rfm_result_invisible'), ('0x718', 'cow_rfm_result_touch_ended')):
        assert f'vt[COW_SLOT({slot})] = (void *){fn};' in create, (slot, fn)
    # r7u75: no-op subheader (official RESULTS uses locationnamebg.png) + M3-A exit wiring
    assert 'static void cow_rfm_result_init_subheader(void *self) { (void)self; }' in rfm
    exitfn = _fn_body(rfm, 'static void cow_rfm_result_exit')
    assert 'cow_dvr_turn_off("tfa-res")' in exitfn
    assert 'p_change_scene_id(self, COW_SCENE_ID)' in exitfn
    init = _fn_body(rfm, 'static void cow_rfm_result_init')
    assert 'res-1:1 open-anim mid=%d total=%d grade=%s' in init
    assert 'locationnamebg.png' in init and 'result_bg.png' in init
    assert 'eg_rareability_bg.png' not in init
    assert 'quest_ev_icon_small_' in rfm and 'quest_ev_icon_%s.png' in rfm
    # every positive layout float literal (ignoring -5000.0f button parking) stays inside 640x1136
    for body in (init, _fn_body(rfm, 'static void cow_rfm_result_load')):
        for lit in re.findall(r'(?<!-)(\d+\.\d+)f', body):
            assert float(lit) <= 1136.0, lit


def test_morale_stats_hooks_and_accessor():
    mor = MORALE.read_text(encoding='utf-8')
    dec = _fn_body(mor, 'int exvkr_h_morale_dec_hp')
    # damage+chain sampled BEFORE the absorb branch, weakness AFTER it
    assert dec.index('g_cow_stat_turn_dmg += dmg') < dec.index('morale_elem_abs_get')
    assert dec.index('g_cow_stat_max_chain') < dec.index('morale_elem_abs_get')
    assert dec.index('g_cow_stat_weak_hits++') > dec.index('morale_elem_abs_get')
    assert '_ZNK10BattleUnit11getChainCntEv' in mor
    dtor = _fn_body(mor, 'int exvkr_h_morale_scene_dtor')
    assert dtor.index('g_cow_snap_valid = 1') < dtor.index('g_morale_active = 0')
    assert 'g_cow_snap_final_morale = g_morale_pending' in dtor
    assert 'p_bmgr_turn_cnt' in dtor  # turns backup
    assert '_ZN13BattleManager10getTurnCntEv' in mor
    accessor = _fn_body(mor, 'int exvkr_cow_battle_stats_snapshot')
    assert 'g_cow_snap_valid ?' in accessor
    init = _fn_body(mor, 'int exvkr_h_morale_battle_init')
    assert 'g_cow_stat_morale_gained = 0' in init and 'g_cow_snap_valid = 0' in init
    turn = _fn_body(mor, 'int exvkr_h_morale_init_turn')
    assert 'g_cow_stat_turns++' in turn
    dead = _fn_body(mor, 'int exvkr_h_morale_init_dead')
    assert 'g_cow_stat_dead_count++' in dead
    assert 'morale_stat_note_gain(delta);' in mor
    assert 'g_cow_stat_morale_gained = morale_stat_gain_add(g_cow_stat_morale_gained, delta);' in mor
    assert 'exvkr_cow_battle_stats_snapshot' in EXVKR_H.read_text(encoding='utf-8')


def test_grade_icons_exist_in_jp_quest2():
    import port_gl_units as pgu

    def members(raw):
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

    with zipfile.ZipFile(JP_BASE_APK) as z:
        res = members(z.read('assets/cpk/resources.cpk'))
    frames = plistlib.loads(res['image/ui/quest/quest2.plist'])['frames']
    for g in ('sss', 'ss', 's', 'a', 'b', 'c'):
        assert f'quest_ev_icon_{g}.png' in frames, g
        assert f'quest_ev_icon_small_{g}.png' in frames, g
    # client load list includes quest2 (grade icons) + equipgrow (line/frame_top)
    load = _fn_body(RFM.read_text(encoding='utf-8'), 'static void cow_rfm_result_load')
    assert 'image/ui/quest/quest2.plist' in load
    assert 'image/ui/equipgrow/equipgrow.plist' in load
    # r7u71: the [다음] button frames are the clean common.plist verylong
    # buttons (284x80, measured in JP common.cpk). The r7u66 claim that
    # button_middle1/2 exist in no JP plist only scanned resources.cpk;
    # they (and the verylong pair) live in common.cpk's common.plist.
    assert 'image/ui/common/common.plist' in load
    with zipfile.ZipFile(JP_BASE_APK) as z:
        com = members(z.read('assets/cpk/common.cpk'))
    com_frames = plistlib.loads(com['image/ui/common/common.plist'])['frames']
    for fn, rect in (('button_middle_verylong1.png', '{284,80}'),
                     ('button_middle_verylong2.png', '{284,80}'),
                     ('button_middle_long1.png', '{192,80}'),
                     ('button_middle1.png', '{112,80}')):
        assert fn in com_frames, fn
        assert rect in str(com_frames[fn].get('textureRect') or com_frames[fn].get('frame')), fn
    # equipgrow growequipment frames still exist upstream but are banned
    # from the result scene (baked 10-orb gauge on the bottom half)
    eg_frames = plistlib.loads(res['image/ui/equipgrow/equipgrow.plist'])['frames']
    assert 'button_middle_growequipment1.png' in eg_frames


# ------------------------------------------------- selected-level scaling ---
# r7u68: cow_depart selection must reach the battle scaler. Before the fix
# only cow_levels was stored, so resolve_cow_target_level always fell back
# to the tier representative level (T1 = Lv.15) regardless of the UI pick.

def _fake_state_player(player):
    import types
    mod = types.ModuleType('ffbe_state')
    mod.State = types.SimpleNamespace(player=player)
    prev = sys.modules.get('ffbe_state')
    sys.modules['ffbe_state'] = mod
    return prev


def _restore_state_player(prev):
    if prev is None:
        sys.modules.pop('ffbe_state', None)
    else:
        sys.modules['ffbe_state'] = prev


def _cow_sample_bundle():
    return {'bV34YIJQ': [{
        'fh31sk7B': '815124072', 'PC97pWQj': '1000',
        '9NBV1XCS': '100', 'Pn5w9dfh': '100',
        '84FJM3PD': '100', 'T8xMDAZ4': '100',
    }]}


def test_depart_lv1_arms_boss_level_and_scales_below_tier1_default():
    import jp_battle_source as jbs
    p = _FakePlayer()
    assert ui.depart(p, '9530:1')['ok'] == 1
    active = p.data['exvius_tfa']['active']
    assert active['boss_level'] == 1, active
    assert active['mission_id'] == '98000018', active
    assert active['season'] == 1, active
    prev = _fake_state_player(p)
    try:
        assert jbs.resolve_cow_target_level(
            {'minimum': 1}, orig_mid='71000101', new_mid='98000018') == 1
        part = jbs.apply_cow_tier_scaling(
            _cow_sample_bundle(), {'minimum': 1},
            orig_mid='71000101', new_mid='98000018')['bV34YIJQ'][0]
        assert part['7wV3QZ80'] == '1'
        assert int(part['Pn5w9dfh']) < 2000, part
        assert int(part['T8xMDAZ4']) < 2000, part
        assert int(part['fh31sk7B']) < 5_000_000, part
        # Tier-1 start-level fallback (Lv.1) stays intact when nothing is armed.
        p.data.pop('exvius_tfa', None)
        p.data.pop('cow_levels', None)
        assert jbs.resolve_cow_target_level(
            {'minimum': 1}, orig_mid='71000101', new_mid='98000018') == 1
        base = jbs.apply_cow_tier_scaling(
            _cow_sample_bundle(), {'minimum': 1},
            orig_mid='71000101', new_mid='98000018')['bV34YIJQ'][0]
        assert base['7wV3QZ80'] == '1', base
        assert base['Pn5w9dfh'] == '700' and base['T8xMDAZ4'] == '700', base
        assert int(base['fh31sk7B']) == 800_000, base
    finally:
        _restore_state_player(prev)


def test_cow_levels_fallback_is_tier_range_checked():
    import jp_battle_source as jbs
    p = _FakePlayer()
    prev = _fake_state_player(p)
    try:
        # In-range persisted selection is honoured when boss_level is absent.
        p.data['cow_levels'] = {'1': 7}
        assert jbs.resolve_cow_target_level(
            {'minimum': 1}, orig_mid='71000101', new_mid='98000018') == 7
        # Out-of-range residue (lv=99 left for a T1 mission) is ignored.
        p.data['cow_levels'] = {'1': 99}
        assert jbs.resolve_cow_target_level(
            {'minimum': 1}, orig_mid='71000101', new_mid='98000018') == 1
        # Armed boss_level for another mission/season is ignored, then the
        # range-checked cow_levels fallback applies.
        p.data['cow_levels'] = {'1': 3}
        p.data['exvius_tfa'] = {'active': {
            'boss_level': 99, 'mission_id': '98000022', 'season': 1}}
        assert jbs.resolve_cow_target_level(
            {'minimum': 1}, orig_mid='71000101', new_mid='98000018') == 3
        p.data['cow_levels'] = {'1': 99}
        assert jbs.resolve_cow_target_level(
            {'minimum': 1}, orig_mid='71000101', new_mid='98000018') == 1
    finally:
        _restore_state_player(prev)


def test_non_cow_battle_unaffected_by_cow_selection():
    import jp_battle_source as jbs
    p = _FakePlayer()
    p.data['cow_levels'] = {'1': 1}
    p.data['exvius_tfa'] = {'active': {
        'boss_level': 1, 'mission_id': '98000018', 'season': 1}}
    prev = _fake_state_player(p)
    try:
        assert jbs.resolve_cow_target_level(
            None, orig_mid='90000101', new_mid='90000101') is None
        bundle = _cow_sample_bundle()
        out = jbs.apply_cow_tier_scaling(
            bundle, None, orig_mid='90000101', new_mid='90000101')
        assert out is bundle
        assert out['bV34YIJQ'][0]['fh31sk7B'] == '815124072'
    finally:
        _restore_state_player(prev)


# ---------------------------------------------------------- r7u69 regressions ---
# (2) Device replica (emulator-5558 campaign.json, CoW Lv.1 clear
# mid=98000018): jp_compat's wrapper inside orig_credit already set
# v021_gl_paid=True before cow_mission_end_credit ran, so the old
# `not v021_gl_paid` conjunct skipped every real clear (pending=0) and
# tfa_end_settle never ran (no cow_tfa in the device save).

def _credit_spy():
    import jp_compat
    calls = []
    orig = jp_compat.process_v021_mission_clear

    def spy(player, mid, out, *a, **k):
        calls.append(str(mid))
        return out

    jp_compat.process_v021_mission_clear = spy
    return jp_compat, calls, orig


def test_r7u69_credit_already_paid_still_settles():
    import jp_equip_grow
    jp_compat, calls, orig = _credit_spy()
    try:
        p = _FakePlayer()
        attempt = {'mid': COW_MID, 'sequence': 235, 'status': 'completed',
                   'cleared': True, 'normal_rewards_recorded': True,
                   'v021_gl_paid': True}
        p.data['exvius_repeat'] = {'attempt': attempt}
        before = {'mid': COW_MID, 'sequence': 235, 'status': 'pending'}
        out = {'09HRWXDf': [{}]}
        res = jp_equip_grow.cow_mission_end_credit(p, out, before)
        assert res is out
        assert calls == [], calls  # level rewards already awarded upstream
        st = (p.data.get('cow_tfa') or {}).get('1') or {}
        assert st.get('pending') and st.get('settlements') == ['%s:235' % COW_MID], st

        # JP duplicate End (before already completed): settle idempotent
        cand = st['candidates']
        before2 = dict(attempt)
        res2 = jp_equip_grow.cow_mission_end_credit(p, {'09HRWXDf': [{}]}, before2)
        assert calls == []
        assert st['settlements'] == ['%s:235' % COW_MID] and st['candidates'] == cand
    finally:
        jp_compat.process_v021_mission_clear = orig


def test_r7u69_credit_unpaid_awards_and_settles_once():
    import jp_equip_grow
    jp_compat, calls, orig = _credit_spy()
    try:
        p = _FakePlayer()
        attempt = {'mid': COW_MID, 'sequence': 9, 'status': 'pending'}
        p.data['exvius_repeat'] = {'attempt': attempt}
        before = dict(attempt)
        attempt.update(status='completed', cleared=True, normal_rewards_recorded=True)
        jp_equip_grow.cow_mission_end_credit(p, {'09HRWXDf': [{}]}, before)
        assert calls == [COW_MID], calls
        assert attempt.get('v021_gl_paid') is True
        assert (p.data.get('cow_tfa') or {}).get('1', {}).get('pending')
    finally:
        jp_compat.process_v021_mission_clear = orig


def test_r7u69_credit_rejects_defeat_retire_missing_and_no_attempt():
    import jp_equip_grow
    cases = [
        {'mid': COW_MID, 'sequence': 1, 'status': 'completed', 'cleared': False,
         'normal_rewards_recorded': True},   # defeat
        {'mid': COW_MID, 'sequence': 1, 'status': 'retired', 'cleared': True,
         'normal_rewards_recorded': True},   # retire
        {'mid': COW_MID, 'sequence': 1, 'status': 'completed',
         'normal_rewards_recorded': True},   # cleared missing
        {'mid': COW_MID, 'sequence': 1, 'status': 'pending'},  # never completed
        {},                                    # no attempt
    ]
    for after in cases:
        p = _FakePlayer()
        p.data['exvius_repeat'] = {'attempt': dict(after)}
        before = {'mid': COW_MID, 'sequence': 1, 'status': 'pending'}
        jp_equip_grow.cow_mission_end_credit(p, {'09HRWXDf': [{}]}, before)
        assert 'cow_tfa' not in p.data, after


def test_r7u69_top_points_from_season_best_score():
    seasons = ui._doc().get('seasons') or {}
    s1 = next(s for s in seasons.values() if int(s.get('cow_season') or 0) == 1)
    area1 = str(s1.get('served_area_id') or '')
    s2 = next((s for s in seasons.values() if int(s.get('cow_season') or 0) == 2), None)
    p = _FakePlayer()
    assert ui.top(p, area1)['points'] == 0
    p.data['cow_tfa'] = {'1': {'best_score': 123456}}
    assert ui.top(p, area1)['points'] == 123456
    if s2 is not None:
        area2 = str(s2.get('served_area_id') or '')
        assert ui.top(p, area2)['points'] == 0  # other season untouched


def test_r7u69_result_latch_sites():
    cow = COW_C.read_text(encoding='utf-8')
    rfm = RFM.read_text(encoding='utf-8')
    assert 'static int g_cow_result_pending_mid = 0;' in cow
    cleanup = _fn_body(rfm, 'static void cow_cow_depart_cleanup')
    # r7u70: battle-end still keeps the latch, other exits release it
    assert 'strcmp(why, "battle-end") != 0' in cleanup
    assert 'g_cow_result_pending_mid = 0' in cleanup
    assert 'g_cow_depart_started = 0' in cleanup          # party restore stays
    handler = _fn_body(cow, 'int exvkr_h_cow_mission_end_update')
    assert 'g_cow_result_pending_mid == mid' in handler
    assert '[COW_M3] mission_end_update mid=%d state=%d end_pending=%d snap_ok=%d' in handler
    assert 'g_cow_result_log_seen' in handler
    assert 'g_cow_result_pending_mid = 0' in handler  # consumed on transition
    start = _fn_body(rfm, 'static void cow_rfm_start_mission')
    assert 'g_cow_result_pending_mid = pmid' in start
    assert 'g_cow_end_pending = 0' in start
    assert 'g_cow_result_pending_mid = 0' in _fn_body(rfm, 'static void cow_rfm_result_exit')
    assert 'g_cow_result_pending_mid = 0' in _fn_body(rfm, 'static void cow_rfm_result_delete')
    assert 'g_cow_result_pending_mid = 0' in _fn_body(cow, 'int exvkr_h_cow_battle_lose')
    # 940000 entry clear lives deep in exvkr_h_cow_create_scene (past the
    # naive _fn_body cut), so pin its marker text instead.
    assert 'entering screen 1 (940000) releases the latch' in cow


# ---------------------------------------------------------------- r7u70 ---

def test_r7u70_top_points_bad_types_fall_back_to_zero():
    seasons = ui._doc().get('seasons') or {}
    s1 = next(s for s in seasons.values() if int(s.get('cow_season') or 0) == 1)
    area1 = str(s1.get('served_area_id') or '')
    for bad_tfa, bad_state in [
        ('bad', None),
        ({'1': 'bad'}, None),
        ({'1': {'best_score': 'abc'}}, None),
        ({'1': {'best_score': '12.5'}}, None),
        ({'1': {'best_score': None}}, None),
        ({'1': {'best_score': [1]}}, None),
    ]:
        p = _FakePlayer()
        p.data['cow_tfa'] = bad_tfa
        assert ui.top(p, area1)['points'] == 0, bad_tfa
    p = _FakePlayer()
    p.data['cow_tfa'] = {'1': {'best_score': '777'}}
    assert ui.top(p, area1)['points'] == 777


def test_r7u70_credit_foreign_non_cow_before_blocks_settle():
    import jp_equip_grow
    jp_compat, calls, orig = _credit_spy()
    try:
        p = _FakePlayer()
        attempt = {'mid': COW_MID, 'sequence': 235, 'status': 'completed',
                   'cleared': True, 'normal_rewards_recorded': True,
                   'v021_gl_paid': True}
        p.data['exvius_repeat'] = {'attempt': attempt}
        # before was a different non-CoW mission: the stale completed
        # CoW attempt must not re-fire tfa_end_settle via the
        # normal_rewards_recorded shortcut.
        before = {'mid': NON_COW_MID, 'status': 'pending'}
        jp_equip_grow.cow_mission_end_credit(p, {'09HRWXDf': [{}]}, before)
        assert 'cow_tfa' not in p.data
        assert calls == []
        # control: no foreign before still settles (duplicate-End path)
        jp_equip_grow.cow_mission_end_credit(p, {'09HRWXDf': [{}]}, {})
        assert (p.data.get('cow_tfa') or {}).get('1', {}).get('pending')
    finally:
        jp_compat.process_v021_mission_clear = orig


def test_r7u70_result_latch_isolation_sites():
    cow = COW_C.read_text(encoding='utf-8')
    rfm = RFM.read_text(encoding='utf-8')
    morale = MORALE.read_text(encoding='utf-8')
    # battle_lose releases the latch BEFORE the DVR-gated mission lookup
    lose = _fn_body(cow, 'int exvkr_h_cow_battle_lose')
    assert lose.index('g_cow_result_pending_mid = 0') < lose.index('mid = cow_battle_mission_id();')
    assert 'g_cow_end_pending = 2' in lose.split('mid = cow_battle_mission_id();')[0]
    # exported latch clear + header declaration
    assert 'void exvkr_cow_clear_result_latch(void)' in _fn_body(cow, 'void exvkr_cow_clear_result_latch(void)')
    assert 'void exvkr_cow_clear_result_latch(void);' in EXVKR_H.read_text(encoding='utf-8')
    # non-CoW battle init releases the latch in jp_morale.c
    init = _fn_body(morale, 'int exvkr_h_morale_battle_init')
    assert 'mid < 98000000 || mid > 98009999' in init
    assert 'exvkr_cow_clear_result_latch()' in init
    assert init.index('exvkr_cow_clear_result_latch()') > init.index('g_mission_id = mid')
    # mission_end_update: live non-CoW mid clears latch and keeps native flow
    handler = _fn_body(cow, 'int exvkr_h_cow_mission_end_update')
    assert 'live_mid > 0 && (live_mid < 98000000 || live_mid > 98009999)' in handler
    assert 'cow_battle_state_mid_raw()' in handler
    # turn_off / depart_cleanup release on non-battle-end exits only
    for fn in ('static void cow_dvr_turn_off', 'static void cow_cow_depart_cleanup'):
        body = _fn_body(rfm, fn)
        assert 'strcmp(why, "battle-end") != 0' in body, fn
        assert 'g_cow_result_pending_mid = 0' in body, fn
    # DVR depart_ready re-arms unconditionally (no == 0 fill-only guard)
    depart = _fn_body(rfm, 'int exvkr_cow_dvr_depart_ready')
    assert 'if (g_cow_result_pending_mid == 0)' not in depart
    assert 'g_cow_result_pending_mid = pmid' in depart
    assert 'g_cow_result_log_seen = 0' in depart


