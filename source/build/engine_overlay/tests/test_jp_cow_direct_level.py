"""Direct CoW level selection (Lv 1..99) contract regressions.

Covers:
- unified official GL echelon boundaries 1-19 / 20-39 / 40-59 / 60-79 / 80-99
  through tier_for_level, TIER_RANGES, _tfa_tier_level_range, _COW_TIER_RANGES,
  ready_for_mission, depart and tfa_end_settle with no level clamping;
- award_cow_clear_rewards paying only up to the actually cleared boss_level
  (plus legacy save rewarded_level compatibility and cleared_tier rewards);
- legacy exvius_tfa.active entries without mission_id/season not leaking.
"""
from __future__ import annotations

import os
import sys
import types
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
OVERLAY = ROOT / 'build/engine_overlay'
ENGINE = Path(os.environ.get('EXVIUS_ENGINE_SERVER')
              or (ROOT.parent / 'ffbe_offline_modfix/upstream/source/server'))

if str(ENGINE) not in sys.path:
    sys.path.insert(0, str(ENGINE))
if str(OVERLAY) not in sys.path:
    sys.path.insert(0, str(OVERLAY))

import jp_battle_source as jbs  # noqa: E402
import jp_compat  # noqa: E402
import jp_cow_ui as cu  # noqa: E402

AREA = '9507'
SEASON = 13
MID = '98000018'
MID_T2 = '98000019'
MID_T3 = '98000020'
MID_T4 = '98000021'
MID_T5 = '98000022'
AID = '9530'
BOUNDARIES = ((1, 1), (19, 1), (20, 2), (39, 2), (40, 3), (59, 3),
              (60, 4), (79, 4), (80, 5), (99, 5))
RANGES = {1: (1, 19), 2: (20, 39), 3: (40, 59), 4: (60, 79), 5: (80, 99)}
TIER_RANGE_TEXT = {1: 'Lv.1-19', 2: 'Lv.20-39', 3: 'Lv.40-59',
                   4: 'Lv.60-79', 5: 'Lv.80-99'}


class _Player:
    def __init__(self, data=None):
        self.data = data if data is not None else {}
        self.mode = 'live'
        self.dirty = False

    def _can_credit(self, row):
        return int(row.get('kind', 0)) in (20, 23, 50)

    def _grant_items(self, items):
        out = []
        bag = self.data.setdefault('bag', {})
        for r in items or []:
            k, i, c = int(r['kind']), int(r['id']), int(r['count'])
            bag[(k, i)] = bag.get((k, i), 0) + c
            out.append({'kind': k, 'id': i, 'count': c})
        return out

    def grant_emblem(self, emb):
        self.data.setdefault('emblems', []).append(int(emb))
        return True


def _tier_mission(season, tier):
    return str(next(t for t in season['tiers'] if int(t['tier']) == int(tier))['served_mission_id'])


def _with_state_player(player, fn):
    mod = types.ModuleType('ffbe_state')
    mod.State = types.SimpleNamespace(player=player)
    prev = sys.modules.get('ffbe_state')
    sys.modules['ffbe_state'] = mod
    try:
        return fn()
    finally:
        if prev is None:
            sys.modules.pop('ffbe_state', None)
        else:
            sys.modules['ffbe_state'] = prev


def test_unified_boundaries_across_ui_battle_ready_depart_and_settle():
    assert cu.TIER_RANGES == TIER_RANGE_TEXT
    assert jbs._COW_TIER_RANGES == RANGES
    for tier in range(1, 6):
        assert cu._tfa_tier_level_range(tier) == RANGES[tier]
        lo, hi = RANGES[tier]
        assert cu.tier_for_level(lo) == tier and cu.tier_for_level(hi) == tier

    season = cu.season_for_area(AREA)
    assert season is not None and int(season['cow_season']) == SEASON
    for lv, tier in BOUNDARIES:
        mid = _tier_mission(season, tier)
        assert cu.tier_for_level(lv) == tier, (lv, tier)
        assert RANGES[tier][0] <= lv <= RANGES[tier][1], (lv, tier)

        p_ready = _Player()
        r = cu.ready_for_mission(p_ready, '%s:%d:0:0' % (AREA, lv))
        assert r['ok'] == 1 and r['level'] == lv and r['tier'] == tier, (lv, r)
        assert r['mission_id'] == int(mid), (lv, r)

        p_depart = _Player()
        d = cu.depart(p_depart, '%s:%d' % (AREA, lv))
        assert d['ok'] == 1 and d['level'] == lv, (lv, d)
        active = p_depart.data['exvius_tfa']['active']
        assert active['boss_level'] == lv, (lv, active)
        assert active['mission_id'] == mid, (lv, active)
        assert int(active['season']) == SEASON, (lv, active)
        assert int((p_depart.data.get('cow_levels') or {}).get(str(SEASON), 1)) == lv, (
            lv, p_depart.data)

        # resolve_cow_target_level honours the matching arm at the exact level.
        resolved = _with_state_player(p_depart, lambda: jbs.resolve_cow_target_level(
            {'minimum': RANGES[tier][0]}, orig_mid='71000101', new_mid=mid))
        assert resolved == lv, (lv, tier, resolved)

        p_settle = _Player({'cow_levels': {str(SEASON): lv}})
        st = cu.tfa_end_settle(
            p_settle, mid,
            {'mid': mid, 'sequence': 1, 'status': 'completed', 'cleared': True},
            None)
        assert st is not None and st['level'] == lv and st['tier'] == tier, (lv, st)


def _award_doc():
    levels = {
        str(lv): {'rewards': [{'kind': 20, 'id': 20000 + lv, 'count': 1}], 'emblems': []}
        for lv in range(1, 100)
    }
    return {
        'currencies': {
            'xenostone_shard': '1900000001',
            'obnixus_volt': '1900000002',
            'fractal_orb': '1900000003',
            'high_celestite_orb': '1900000004',
            'ex_coin': '1900000005',
            'daily_coin': '1900000006',
            'obnixus_active_variants': [],
        },
        'offline_balance_rule': {
            'rule_a_one_time_milestones': {
                'xenostone_multiplier': 5,
                'obnixus_multiplier_12_active_variants': 6,
                'fractal_orb_tier4_lv80_first_clear_bonus': 1,
                'obnixus_volt_tier5_lv99_first_clear_bonus': 2000,
                'high_celestite_orb_tier5_lv99_first_clear_bonus': 2,
            },
            'rule_b_repeatable_clear_drops': {
                'cow_tier_1_to_5_xenostone': [10, 20, 30, 40, 50],
                'cow_tier_1_to_5_season_obnixus': [1, 2, 3, 4, 5],
                'cow_tier_5_bonus_volt_obnixus': 500,
                'cow_tier_1_to_5_ex_coins': [11, 12, 13, 14, 15],
                'cow_or_vengeful_clear_daily_coins': 5,
            },
        },
        'mission_to_cow': {
            MID: {
                'served_area_id': AID, 'raw_area_id': '7100', 'tier': 1,
                'target_level': 15, 'obnixus_id': '1234567890',
            },
            MID_T2: {
                'served_area_id': AID, 'raw_area_id': '7100', 'tier': 2,
                'target_level': 35, 'obnixus_id': '1234567890',
            },
            MID_T4: {
                'served_area_id': AID, 'raw_area_id': '7100', 'tier': 4,
                'target_level': 80, 'obnixus_id': '1234567890',
            },
            MID_T5: {
                'served_area_id': AID, 'raw_area_id': '7100', 'tier': 5,
                'target_level': 99, 'obnixus_id': '1234567890',
            },
        },
        'seasons': {
            AID: {
                'served_area_id': AID, 'raw_area_id': '7100',
                'cow_season': 1, 'levels': levels,
            },
        },
    }


def _award(player, doc, mid=MID):
    fake_ps = types.ModuleType('player_state')
    fake_ps.mission_row = lambda mid: None
    prev_ps = sys.modules.get('player_state')
    prev_cache = jp_compat._GL_COW_REWARDS_CACHE
    sys.modules['player_state'] = fake_ps
    jp_compat._GL_COW_REWARDS_CACHE = doc
    try:
        jp_compat.award_cow_clear_rewards(player, mid)
    finally:
        jp_compat._GL_COW_REWARDS_CACHE = prev_cache
        if prev_ps is None:
            sys.modules.pop('player_state', None)
        else:
            sys.modules['player_state'] = prev_ps


def _granted_levels(player):
    bag = player.data.get('bag') or {}
    return sorted(i - 20000 for (k, i) in bag if k == 20 and 20001 <= i <= 20099)


def _delta(after, before):
    return sorted(set(after) - set(before))


def test_award_cow_clear_rewards_grants_only_cleared_level_range():
    doc = _award_doc()

    p = _Player({'cow_levels': {'1': 1}})
    _award(p, doc)
    assert _granted_levels(p) == [1]
    cow = p.data['v021_cow'][AID]
    assert cow['rewarded_level'] == 1 and cow['first_clear_tiers'] == [1], cow

    p = _Player({'cow_levels': {'1': 5}})
    _award(p, doc)
    assert _granted_levels(p) == [1, 2, 3, 4, 5]

    # Sequential clears: Lv.1 -> Lv.5 -> Lv.81 grants only the new ranges.
    p = _Player({'cow_levels': {'1': 1}})
    _award(p, doc)
    assert _granted_levels(p) == [1]
    p.data['cow_levels']['1'] = 5
    _award(p, doc)
    assert _granted_levels(p) == [1, 2, 3, 4, 5]
    p.data['cow_levels']['1'] = 81
    p.data['exvius_tfa'] = {'active': {
        'boss_level': 81, 'mission_id': MID_T5, 'season': 1}}
    _award(p, doc, MID_T5)
    assert _granted_levels(p) == list(range(1, 82))
    cow = p.data['v021_cow'][AID]
    assert cow['rewarded_level'] == 81, cow
    # Lv.81 => tier 5 (80-99), not the old fixed mission tier 1 / target 99.
    assert 5 in cow['first_clear_tiers'] and 1 in cow['first_clear_tiers'], cow
    bag = p.data['bag']
    assert bag[(20, 1900000001)] == 10 + 10 + 50, bag
    assert bag[(20, 1900000002)] == 2000 + 500, bag  # tier5 volt first bonus + repeat
    assert bag[(20, 1900000004)] == 2, bag  # tier5 celestite first bonus
    assert (20, 20082) not in bag and (20, 20099) not in bag, bag
    # A fresh Lv.81-only clear grants exactly Lv.1..81, never Lv.82..99.
    p_fresh = _Player({'cow_levels': {'1': 81}})
    _award(p_fresh, doc, MID_T5)
    assert _granted_levels(p_fresh) == list(range(1, 82))
    assert (20, 20082) not in p_fresh.data['bag'] and (20, 20099) not in p_fresh.data['bag']
    assert p_fresh.data['v021_cow'][AID]['rewarded_level'] == 81


def test_award_cow_clear_rewards_rejects_stale_out_of_tier_level():
    doc = _award_doc()
    p = _Player({'cow_levels': {'1': 99}})
    _award(p, doc)  # tier 1 mission MID (98000018), no active arm
    assert _granted_levels(p) == [1]
    cow = p.data['v021_cow'][AID]
    assert cow['rewarded_level'] == 1 and cow['first_clear_tiers'] == [1], cow
    bag = p.data['bag']
    assert (20, 1900000002) not in bag, bag  # no tier 5 volt
    assert (20, 1900000004) not in bag, bag  # no tier 5 celestite


def test_award_cow_clear_rewards_existing_save_rewarded_level():
    doc = _award_doc()
    p = _Player({
        'cow_levels': {'1': 10},
        'v021_cow': {AID: {'rewarded_level': 15, 'first_clear_tiers': [1]}},
    })
    _award(p, doc)
    cow = p.data['v021_cow'][AID]
    assert _granted_levels(p) == []
    assert cow['rewarded_level'] == 15 and cow['first_clear_tiers'] == [1], cow

    p.data['cow_levels']['1'] = 20
    p.data['exvius_tfa'] = {'active': {
        'boss_level': 20, 'mission_id': MID_T2, 'season': 1}}
    _award(p, doc, MID_T2)
    cow = p.data['v021_cow'][AID]
    assert _granted_levels(p) == list(range(16, 21))
    assert cow['rewarded_level'] == 20, cow
    # Lv.20 is tier 2 (20-39): first-clear tier 2 + tier 2 repeat drops.
    assert cow['first_clear_tiers'] == [1, 2], cow
    bag = p.data['bag']
    # Lv.1-15 rewards stay un-granted, but each clear still pays its own
    # repeatable tier drops (Lv.10 = tier 1, Lv.20 = tier 2).
    assert bag[(20, 1900000001)] == 10 + 20, bag
    assert bag[(20, 1900000005)] == 11 + 12, bag
    assert (20, 1900000003) not in bag, bag  # no tier 4 fractal bonus yet


def test_award_cow_clear_rewards_tier_boundaries_and_legacy_active_ignored():
    doc = _award_doc()
    # Legacy active without mission_id/season must not override cow_levels.
    p = _Player({
        'exvius_tfa': {'active': {'boss_level': 99}},
        'cow_levels': {'1': 20},
    })
    _award(p, doc, MID_T2)
    assert _granted_levels(p) == list(range(1, 21))
    cow = p.data['v021_cow'][AID]
    assert cow['rewarded_level'] == 20 and cow['first_clear_tiers'] == [2], cow

    p = _Player({'cow_levels': {'1': 60}})
    _award(p, doc, MID_T4)
    cow = p.data['v021_cow'][AID]
    assert cow['rewarded_level'] == 60 and cow['first_clear_tiers'] == [4], cow
    bag = p.data['bag']
    assert bag.get((20, 1900000003)) == 1, bag  # tier 4 fractal bonus
    assert bag.get((20, 1900000001)) == 40, bag  # tier 4 repeat xenostone

    p = _Player({'cow_levels': {'1': 80}})
    _award(p, doc, MID_T5)
    cow = p.data['v021_cow'][AID]
    assert cow['rewarded_level'] == 80 and cow['first_clear_tiers'] == [5], cow
    bag = p.data['bag']
    assert bag.get((20, 1900000004)) == 2, bag  # tier 5 celestite bonus
    assert bag.get((20, 1900000001)) == 50, bag  # tier 5 repeat xenostone


def test_legacy_active_without_ownership_never_leaks_to_other_missions():
    season = cu.season_for_area(AREA)
    t1_mid = _tier_mission(season, 1)
    t2_mid = _tier_mission(season, 2)

    # No ownership fields at all: ignored for every mission.
    p = _Player({'exvius_tfa': {'active': {'boss_level': 99}}})
    assert _with_state_player(p, lambda: jbs.resolve_cow_target_level(
        {'minimum': 1}, orig_mid='71000101', new_mid=t1_mid)) == 1
    assert _with_state_player(p, lambda: jbs.resolve_cow_target_level(
        {'minimum': 20}, orig_mid='71000101', new_mid=t2_mid)) == 20

    # Same legacy arm plus persisted season selection: only the valid
    # range-checked cow_levels value is used (Lv.7 is in tier 1 range only).
    p.data['cow_levels'] = {str(SEASON): 7}
    assert _with_state_player(p, lambda: jbs.resolve_cow_target_level(
        {'minimum': 1}, orig_mid='71000101', new_mid=t1_mid)) == 7
    assert _with_state_player(p, lambda: jbs.resolve_cow_target_level(
        {'minimum': 20}, orig_mid='71000101', new_mid=t2_mid)) == 20

    # Armed for another mission/season cannot leak either.
    p.data['exvius_tfa'] = {'active': {
        'boss_level': 99, 'mission_id': _tier_mission(season, 5), 'season': SEASON}}
    assert _with_state_player(p, lambda: jbs.resolve_cow_target_level(
        {'minimum': 1}, orig_mid='71000101', new_mid=t1_mid)) == 7

    # Matching ownership at an exact boundary level is honoured.
    p.data['exvius_tfa'] = {'active': {
        'boss_level': 20, 'mission_id': t2_mid, 'season': SEASON}}
    assert _with_state_player(p, lambda: jbs.resolve_cow_target_level(
        {'minimum': 20}, orig_mid='71000101', new_mid=t2_mid)) == 20


def test_resolve_cow_target_level_rejects_out_of_tier_owned_boss_level():
    t3_mid = MID_T3  # 98000020, tier 3 (40-59)
    p = _Player({
        'exvius_tfa': {'active': {
            'mission_id': t3_mid, 'season': 1, 'boss_level': 99}},
        'cow_levels': {'1': 51},
    })
    # Owned but out-of-tier active boss_level=99 is rejected; valid in-tier
    # cow_levels selection (51) wins.
    assert _with_state_player(p, lambda: jbs.resolve_cow_target_level(
        {'minimum': 40}, orig_mid='71000103', new_mid=t3_mid)) == 51
    # Out-of-tier cow_levels residue also rejected -> tier 3 start level 40.
    p.data['cow_levels'] = {'1': 99}
    assert _with_state_player(p, lambda: jbs.resolve_cow_target_level(
        {'minimum': 40}, orig_mid='71000103', new_mid=t3_mid)) == 40
    # No persisted selection at all -> tier 3 start level 40.
    p.data.pop('cow_levels', None)
    assert _with_state_player(p, lambda: jbs.resolve_cow_target_level(
        {'minimum': 40}, orig_mid='71000103', new_mid=t3_mid)) == 40


def test_cow_served_area_ids_match_jp_chronicle_exclusion():
    import json
    doc = json.loads((OVERLAY / 'gl_cow_rewards.json').read_text(encoding='utf-8'))
    served = {
        str(v['served_area_id'])
        for v in (doc.get('mission_to_cow') or {}).values()
        if isinstance(v, dict) and v.get('served_area_id') is not None
    }
    expected = {str(a) for a in range(7102, 7105)} | {
        str(a) for a in range(9500, 9532)}
    assert len(served) == 35
    assert served == expected
    assert '7100' not in served and '7101' not in served
    src = (ROOT / 'build/static_patch/src/jp_cow.c').read_text(encoding='utf-8')
    assert 'static int cow_is_area(int a) { return (a >= 7102 && a <= 7104) || (a >= 9500 && a <= 9531); }' in src
