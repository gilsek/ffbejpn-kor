from __future__ import annotations

import copy
import json
import os
import subprocess
import sys
import types
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]


def _project_main() -> Path:
    common = subprocess.run(
        ['git', '-C', str(ROOT), 'rev-parse', '--git-common-dir'],
        capture_output=True, text=True, check=True,
    ).stdout.strip()
    common_path = Path(common) if os.path.isabs(common) else ROOT / common
    return common_path.resolve().parent


def _static_dir(*parts: str) -> Path | None:
    candidates = [
        _project_main() / 'build' / 'out' / Path(*parts),
        ROOT / 'build' / 'out' / Path(*parts),
    ]
    for cand in candidates:
        if (cand / 'mst_decoded' / 'F_UNIT_MST.ndjson').is_file():
            return cand
    return None


JP_STATIC = _static_dir('jp_offline', 'engine', 'static')
REV26_STATIC = _static_dir('v020_gl_port', 'static')
UPSTREAM = _project_main() / 'inputs' / 'upstream' / 'source' / 'server'
OVERLAY = ROOT / 'build' / 'engine_overlay'

if JP_STATIC is not None:
    os.environ.setdefault('MST_DIR', str(JP_STATIC / 'mst_decoded'))
    os.environ.setdefault('TEXT_DIR', str(JP_STATIC / 'text_decoded'))
if str(UPSTREAM) not in sys.path:
    sys.path.insert(0, str(UPSTREAM))
if str(OVERLAY) not in sys.path:
    sys.path.insert(0, str(OVERLAY))

import jp_gacha  # noqa: E402
import player_state as ps  # noqa: E402

MISSING = '999999999999999'


class _StubGacha:
    def __init__(self):
        self.gacha_field_units = lambda banner: []
        self.all_banners = lambda: []
        self._gacha_detail_row = lambda *a, **k: {}
        self._gacha_cost_string = lambda *a, **k: ''
        self.gacha_secondary_detail_id = lambda banner: ''
        self.gacha_groups = lambda banners: {}


@unittest.skipIf(JP_STATIC is None or REV26_STATIC is None, 'JP/rev26 master data not available')
class JpGachaUnitFilterTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls._saved = {
            'MST_DIR': ps.MST_DIR,
            'TEXT_DIR': getattr(ps, 'TEXT_DIR', None),
            'expand_pool': ps.expand_pool,
            'only_named': ps._only_named,
            'roll_gacha': ps.PlayerState.roll_gacha,
            'imp_rows': ps.PlayerState.important_item_rows,
            'cur_groups': ps.PlayerState.currency_groups,
            'ticket_by_id': getattr(ps, 'ticket_by_id', None),
            'ticket_group_items': getattr(ps, 'ticket_group_items', None),
        }
        cls._jp_static = JP_STATIC
        cls._rev26_static = REV26_STATIC
        cls._set_master(JP_STATIC)
        jp_gacha.install(_StubGacha())
        cls._banners = json.loads(
            (OVERLAY / 'gacha_authored.json').read_text(encoding='utf-8')
        )['banners']
        cls._set_master(JP_STATIC)

    @classmethod
    def tearDownClass(cls):
        ps.MST_DIR = cls._saved['MST_DIR']
        if cls._saved['TEXT_DIR'] is not None:
            ps.TEXT_DIR = cls._saved['TEXT_DIR']
        ps.expand_pool = cls._saved['expand_pool']
        ps._only_named = cls._saved['only_named']
        ps.PlayerState.roll_gacha = cls._saved['roll_gacha']
        ps.PlayerState.important_item_rows = cls._saved['imp_rows']
        ps.PlayerState.currency_groups = cls._saved['cur_groups']
        if cls._saved['ticket_by_id'] is not None:
            ps.ticket_by_id = cls._saved['ticket_by_id']
        if cls._saved['ticket_group_items'] is not None:
            ps.ticket_group_items = cls._saved['ticket_group_items']
        ps._TABLES.clear()
        ps._UNIT_ROOTS = None
        ps._UNIT_NAMES = None

    @classmethod
    def _set_master(cls, static_dir: Path):
        cls._current_static = static_dir
        ps.MST_DIR = str(static_dir / 'mst_decoded')
        ps.TEXT_DIR = str(static_dir / 'text_decoded')
        ps._TABLES.clear()
        ps._UNIT_ROOTS = None
        ps._UNIT_NAMES = None

    def setUp(self):
        self._set_master(JP_STATIC)
        self.rows = self._master_rows()
        self.valid_ids = [str(r['3HriTp6B']) for r in self.rows]
        self.valid_id = self.valid_ids[0]
        self.rarity = str(self.rows[0].get('9fW0TePj') or '2')

    def _master_rows(self):
        path = Path(ps.MST_DIR) / 'F_UNIT_MST.ndjson'
        return [json.loads(line) for line in path.read_text(encoding='utf-8').splitlines() if line.strip()]

    def _player(self, lapis=1000):
        player = ps.PlayerState(ps.default_state(), mode='live')
        player.data['currencies']['lapis_free'] = lapis
        return player

    def _pool_entry(self, uid, rarity=None, rate=1.0):
        return {'unit_id': str(uid), 'rarity': int(rarity or self.rarity), 'rate': rate}

    def _banner(self, pool, **extra):
        data = {
            'id': '900001',
            'pool': pool,
            'cost': {'kind': 'free', 'amount': 0, 'draws': 1},
            'draws': 1,
        }
        data.update(extra)
        return data

    # (a) expand_pool -------------------------------------------------------------
    def test_a_expand_pool_list_removes_missing_and_keeps_non_unit(self):
        non_unit = {'kind': 20, 'id': 1, 'count': 1}
        banner = self._banner([
            self._pool_entry(self.valid_id),
            self._pool_entry(MISSING, rate=0.5),
            non_unit,
        ])
        original = copy.deepcopy(banner)
        rows = ps.expand_pool(banner)
        ids = [str(r['unit_id']) for r in rows if isinstance(r, dict) and 'unit_id' in r]
        self.assertEqual(ids, [self.valid_id])
        self.assertIn(non_unit, rows)
        self.assertEqual(banner, original)

    def test_a_expand_pool_tiers_featured_filter_and_empty_tier_drop(self):
        banner = self._banner({'tiers': [
            {'rarity': int(self.rarity), 'rate': 0.5,
             'units': [self.valid_id, MISSING],
             'featured': [MISSING + '1']},
            {'rarity': 7, 'rate': 0.5, 'units': [MISSING], 'featured': [MISSING]},
        ]})
        original = copy.deepcopy(banner)
        rows = ps.expand_pool(banner)
        ids = [str(r['unit_id']) for r in rows]
        self.assertIn(self.valid_id, ids)
        self.assertFalse(any(u.startswith('999999') for u in ids))
        self.assertTrue(all('unit_id' in r for r in rows))
        self.assertEqual(banner, original)

    def test_a_expand_pool_featured_valid_survives_and_missing_featured_removed(self):
        banner = self._banner({'tiers': [
            {'rarity': 7, 'rate': 1.0, 'units': [], 'featured': [self.valid_id, MISSING]},
        ]})
        rows = ps.expand_pool(banner)
        ids = [str(r['unit_id']) for r in rows]
        self.assertIn(self.valid_id, ids)
        self.assertNotIn(MISSING, ids)
        self.assertFalse(any(u.startswith('999999') for u in ids))
        self.assertIsNotNone(ps.unit_mst(self.valid_id))

    # (b) all-missing banner ------------------------------------------------------
    def test_b_roll_gacha_all_units_missing_returns_none_without_charge(self):
        player = self._player(lapis=500)
        roster_before = copy.deepcopy(player.data['roster'])
        banner = self._banner(
            [self._pool_entry(MISSING)],
            cost={'kind': 'lapis', 'amount': 100, 'draws': 1},
        )
        result = player.roll_gacha(banner)
        self.assertIsNone(result)
        self.assertEqual(player.data['currencies']['lapis_free'], 500)
        self.assertEqual(player.data['roster'], roster_before)

    # (c) guarantee / slots / rewards / offer ------------------------------------
    def test_c_guarantee_partial_missing_removed(self):
        clean, _ = jp_gacha._sanitize_banner_for_roll(ps, self._banner([], **{
            'guarantee': {
                'any_of': [MISSING, self.valid_id],
                'unit_id': self.valid_id,
                'pool': [self._pool_entry(MISSING), self._pool_entry(self.valid_id)],
                'rarity': int(self.rarity),
                'count': 1,
            },
        }))
        self.assertEqual(clean['guarantee'].get('any_of'), [self.valid_id])
        self.assertEqual(clean['guarantee'].get('unit_id'), self.valid_id)
        self.assertEqual(clean['guarantee'].get('pool'), [self._pool_entry(self.valid_id)])
        self.assertEqual(clean['guarantee'].get('rarity'), int(self.rarity))

    def test_c_guarantee_exhausted_fails_closed_without_charge(self):
        cases = [
            {'unit_id': MISSING},
            {'any_of': [MISSING]},
            {'pool': [self._pool_entry(MISSING)], 'rarity': int(self.rarity), 'count': 1},
            {'unit_id': MISSING, 'rarity': int(self.rarity)},
        ]
        for guarantee in cases:
            with self.subTest(guarantee=guarantee):
                player = self._player(lapis=500)
                roster_before = copy.deepcopy(player.data['roster'])
                banner = self._banner(
                    [self._pool_entry(self.valid_id)],
                    cost={'kind': 'lapis', 'amount': 100, 'draws': 1},
                    guarantee=guarantee,
                )
                self.assertIsNone(jp_gacha._sanitize_banner_for_roll(ps, banner))
                self.assertIsNone(player.roll_gacha(banner))
                self.assertEqual(player.data['currencies']['lapis_free'], 500)
                self.assertEqual(player.data['roster'], roster_before)

    def test_c_guarantee_slots_missing_pool_refuses_precharge(self):
        player = self._player(lapis=500)
        roster_before = copy.deepcopy(player.data['roster'])
        banner = self._banner(
            [self._pool_entry(self.valid_id)],
            cost={'kind': 'lapis', 'amount': 100, 'draws': 2},
            draws=2,
            guarantee_slots=[{'count': 1, 'pool': [self._pool_entry(MISSING)]}],
        )
        res = player.roll_gacha(banner)
        self.assertIsNone(res)
        self.assertEqual(player.data['currencies']['lapis_free'], 500)
        self.assertEqual(player.data['roster'], roster_before)

    def test_c_reward_pool_kind10_missing_refuses_precharge(self):
        player = self._player(lapis=500)
        roster_before = copy.deepcopy(player.data['roster'])
        banner = self._banner(
            [self._pool_entry(self.valid_id)],
            cost={'kind': 'lapis', 'amount': 100, 'draws': 1},
            reward_pool=[{'kind': 10, 'id': MISSING, 'count': 1, 'rate': 1.0}],
        )
        self.assertIsNone(jp_gacha._sanitize_banner_for_roll(ps, banner))
        res = player.roll_gacha(banner)
        self.assertIsNone(res)
        self.assertEqual(player.data['currencies']['lapis_free'], 500)
        self.assertEqual(player.data['roster'], roster_before)

    def test_c_reward_pool_kind10_valid_kept_and_missing_dropped(self):
        clean, _ = jp_gacha._sanitize_banner_for_roll(ps, self._banner([], **{
            'reward_pool': [
                {'kind': 10, 'id': MISSING, 'count': 1, 'rate': 1.0},
                {'kind': 10, 'id': self.valid_id, 'count': 1, 'rate': 1.0},
            ],
        }))
        self.assertEqual(
            [r['id'] for r in clean['reward_pool']], [self.valid_id]
        )
        player = self._player()
        res = player.roll_gacha(self._banner(
            [self._pool_entry(MISSING)],
            reward_pool=[{'kind': 10, 'id': MISSING, 'count': 1, 'rate': 0.5},
                         {'kind': 10, 'id': self.valid_id, 'count': 1, 'rate': 0.5}],
            draws=1,
            cost={'kind': 'lapis', 'amount': 50, 'draws': 1},
        ))
        self.assertIsNotNone(res)
        self.assertEqual([a['unit_id'] for a in res['awards']], [self.valid_id])

    def test_c_bonus_rewards_milestone_bonus_choice_missing_removed(self):
        clean, _ = jp_gacha._sanitize_banner_for_roll(ps, self._banner([], **{
            'bonus_rewards': [
                {'kind': 10, 'id': MISSING, 'count': 1},
                {'kind': 10, 'id': self.valid_id, 'count': 1},
            ],
            'milestone_bonus': {'every': 1, 'rewards': [
                {'kind': 10, 'id': MISSING, 'count': 1},
                {'kind': 10, 'id': self.valid_id, 'count': 2},
            ]},
            'bonus_choice': [
                {'rate': 1, 'rewards': [{'kind': 10, 'id': MISSING, 'count': 1}]},
            ],
        }))
        self.assertEqual(clean['bonus_rewards'], [{'kind': 10, 'id': self.valid_id, 'count': 1}])
        self.assertEqual(clean['milestone_bonus']['rewards'],
                         [{'kind': 10, 'id': self.valid_id, 'count': 2}])
        self.assertEqual(clean['bonus_choice'], [])

        player = self._player()
        roster_before = len(player.data['roster'])
        res = player.roll_gacha(self._banner(
            [self._pool_entry(self.valid_id)],
            bonus_rewards=[{'kind': 10, 'id': MISSING, 'count': 1}],
        ))
        self.assertIsNotNone(res)
        self.assertEqual(len(player.data['roster']), roster_before + 1)

    def test_c_offer_missing_bonus_removed_and_partial_guarantee_sanitized(self):
        player = self._player()
        banner = self._banner([self._pool_entry(self.valid_id)])
        offer = {
            'cost': {'kind': 'free', 'amount': 0, 'draws': 1},
            'draws': 1,
            'guarantee': {'any_of': [MISSING, self.valid_id], 'unit_id': self.valid_id,
                          'pool': [self._pool_entry(MISSING), self._pool_entry(self.valid_id)]},
            'bonus_rewards': [{'kind': 10, 'id': MISSING, 'count': 1}],
        }
        offer_before = copy.deepcopy(offer)
        banner_before = copy.deepcopy(banner)
        res = player.roll_gacha(banner, offer=offer)
        self.assertIsNotNone(res)
        self.assertEqual([a['unit_id'] for a in res['awards']], [self.valid_id])
        self.assertEqual(offer, offer_before)
        self.assertEqual(banner, banner_before)

        bad_offer = {
            'cost': {'kind': 'free', 'amount': 0, 'draws': 1},
            'draws': 1,
            'guarantee': {'any_of': [MISSING], 'unit_id': MISSING, 'pool': [self._pool_entry(MISSING)]},
        }
        self.assertIsNone(jp_gacha._sanitize_banner_for_roll(ps, banner, bad_offer))
        self.assertIsNone(player.roll_gacha(banner, offer=bad_offer))

    def test_c_steps_guarantee_and_pool_sanitized(self):
        clean, _ = jp_gacha._sanitize_banner_for_roll(ps, self._banner([], **{
            'steps': [{
                'pool': [self._pool_entry(self.valid_id), self._pool_entry(MISSING)],
                'guarantee': {'any_of': [MISSING, self.valid_id], 'unit_id': self.valid_id,
                              'pool': [self._pool_entry(MISSING), self._pool_entry(self.valid_id)]},
                'guarantee_slots': [{'count': 1, 'pool': [
                    self._pool_entry(MISSING), self._pool_entry(self.valid_id)]}],
                'bonus_rewards': [{'kind': 10, 'id': MISSING, 'count': 1}],
            }],
        }))
        step = clean['steps'][0]
        self.assertEqual(step['pool'], [self._pool_entry(self.valid_id)])
        self.assertEqual(step['guarantee']['any_of'], [self.valid_id])
        self.assertEqual(step['guarantee'].get('unit_id'), self.valid_id)
        self.assertEqual(step['guarantee']['pool'], [self._pool_entry(self.valid_id)])
        self.assertEqual(step['guarantee_slots'], [{'count': 1, 'pool': [self._pool_entry(self.valid_id)]}])
        self.assertEqual(step['bonus_rewards'], [])

    # (d) non-mutating ------------------------------------------------------------
    def test_d_original_banner_not_mutated_and_master_update_applies(self):
        player = self._player()
        banner = self._banner([self._pool_entry(MISSING)])
        original = copy.deepcopy(banner)
        self.assertIsNone(player.roll_gacha(banner))
        self.assertEqual(banner, original)

        # Simulate a later master update adding the unit. The original banner
        # dict still holds the id and must start working (no permanent filter).
        template = copy.deepcopy(self.rows[0])
        template['3HriTp6B'] = MISSING
        original_unit_mst = ps.unit_mst

        def updated_unit_mst(uid):
            if str(uid) == MISSING:
                return template
            return original_unit_mst(uid)

        ps.unit_mst = updated_unit_mst
        try:
            res = player.roll_gacha(banner)
        finally:
            ps.unit_mst = original_unit_mst
        self.assertIsNotNone(res)
        self.assertTrue(res['awards'])
        self.assertEqual(banner, original)

    def test_d_expand_pool_does_not_mutate_input(self):
        banner = self._banner({'tiers': [
            {'rarity': int(self.rarity), 'rate': 1.0,
             'units': [self.valid_id, MISSING], 'featured': [self.valid_id, MISSING]},
        ]})
        original = copy.deepcopy(banner)
        ps.expand_pool(banner)
        self.assertEqual(banner, original)

    # (e) all 157 authored banners under JP and rev26 masters ---------------------
    def _count_removed(self, pool):
        if isinstance(pool, list):
            return sum(
                1 for e in pool
                if isinstance(e, dict) and 'unit_id' in e
                and not jp_gacha._valid_unit(ps, e.get('unit_id'))
            )
        if isinstance(pool, dict):
            removed = 0
            for tier in pool.get('tiers') or []:
                if not isinstance(tier, dict):
                    continue
                for key in ('units', 'featured'):
                    removed += sum(
                        1 for u in tier.get(key) or []
                        if not jp_gacha._valid_unit(ps, u)
                    )
            return removed
        return 0

    def test_e_all_157_banners_expand_cleanly_jp_and_rev26(self):
        self.assertEqual(len(self._banners), 157)
        stats = {}
        for label, static_dir in (('jp', JP_STATIC), ('rev26', REV26_STATIC)):
            self._set_master(static_dir)
            self.assertEqual(len(self._master_rows()), 3512 if label == 'jp' else 3953)
            exceptions = 0
            empties = 0
            removed = 0
            for banner in self._banners:
                removed += self._count_removed(banner.get('pool'))
                try:
                    rows = ps.expand_pool(banner)
                except Exception:
                    exceptions += 1
                    continue
                if not rows:
                    empties += 1
            stats[label] = {'exceptions': exceptions, 'empties': empties, 'removed': removed}
        self.assertEqual(stats['jp']['exceptions'], 0)
        self.assertEqual(stats['jp']['empties'], 0)
        self.assertEqual(stats['rev26']['exceptions'], 0)
        self.assertEqual(stats['rev26']['empties'], 0)
        self.assertEqual(stats['rev26']['removed'], 0)

    # (f) adversarial review regressions -----------------------------------------
    def test_f_ticket_10_pull_refuses_precharge_when_no_bonus_candidate(self):
        player = self._player()
        player.grant_item(23, 160, 20)
        before_tickets = player.item_count(23, 160)
        banner = self._banner(
            [self._pool_entry(self.valid_id, rarity=0)],
            id='910001',
            ticket_group_id=None,
        )
        banner.pop('cost', None)
        banner['draws'] = 1
        roster_before = copy.deepcopy(player.data['roster'])
        res = player.roll_gacha(banner, repeats=10, ticket_id=10)
        self.assertIsNone(res)
        self.assertEqual(player.item_count(23, 160), before_tickets)
        self.assertEqual(player.data['roster'], roster_before)

    def test_f_rarity_tier_without_units_survives_empty_or_missing_featured(self):
        tier_variants = [
            {'rarity': int(self.rarity), 'rate': 1.0, 'featured': []},
            {'rarity': int(self.rarity), 'rate': 1.0, 'featured': [MISSING]},
        ]
        for tier in tier_variants:
            with self.subTest(tier=tier):
                banner = self._banner({'tiers': [dict(tier)]})
                clean, _ = jp_gacha._sanitize_banner_for_roll(ps, banner)
                self.assertIsNotNone(clean)
                self.assertEqual(len(clean['pool']['tiers']), 1)
                self.assertNotIn('featured', clean['pool']['tiers'][0])
                self.assertTrue(ps.expand_pool(banner))
                player = self._player()
                res = player.roll_gacha(banner)
                self.assertIsNotNone(res)
                self.assertTrue(res['awards'])
                self.assertTrue(all(ps.unit_mst(str(a['unit_id'])) is not None
                                    for a in res['awards']))

    def test_f_invalid_secondary_offer_dropped_without_blocking_banner(self):
        banner = self._banner(
            [self._pool_entry(self.valid_id)],
            secondary_offer={
                'cost': {'kind': 'free', 'amount': 0, 'draws': 11},
                'reward_pool': [{'kind': 10, 'id': MISSING, 'count': 1, 'rate': 1.0}],
            },
        )
        clean, _ = jp_gacha._sanitize_banner_for_roll(ps, banner)
        self.assertIsNotNone(clean)
        self.assertNotIn('secondary_offer', clean)
        player = self._player()
        res = player.roll_gacha(banner)
        self.assertIsNotNone(res)
        self.assertEqual([a['unit_id'] for a in res['awards']], [self.valid_id])

    def test_f_invalid_inactive_step_does_not_block_and_active_step_refuses_precharge(self):
        bad_step = {'reward_pool': [{'kind': 10, 'id': MISSING, 'count': 1, 'rate': 1.0}]}
        banner = self._banner(
            [self._pool_entry(self.valid_id)],
            id='910002',
            cost={'kind': 'lapis', 'amount': 100, 'draws': 1},
            draws=1,
            steps=[{'pool': [self._pool_entry(self.valid_id)]}, bad_step],
        )
        clean, _ = jp_gacha._sanitize_banner_for_roll(ps, banner)
        self.assertIsNotNone(clean)
        self.assertEqual(len(clean['steps']), 2)
        player = self._player(lapis=500)
        first = player.roll_gacha(banner)
        self.assertIsNotNone(first)
        self.assertEqual(player.data['currencies']['lapis_free'], 400)
        roster_after_first = copy.deepcopy(player.data['roster'])
        second = player.roll_gacha(banner)
        self.assertIsNone(second)
        self.assertEqual(player.data['currencies']['lapis_free'], 400)
        self.assertEqual(player.data['roster'], roster_after_first)

    def test_f_ticket_pull_ignores_unused_invalid_steps(self):
        banner = self._banner(
            [self._pool_entry(self.valid_id, rarity=6)],
            id='910003',
            steps=[{'reward_pool': [{'kind': 10, 'id': MISSING, 'count': 1, 'rate': 1.0}]}],
        )
        banner.pop('cost', None)
        player = self._player()
        player.grant_item(23, 160, 5)
        res = player.roll_gacha(banner, repeats=1, ticket_id=10)
        self.assertIsNotNone(res)
        self.assertTrue(res['awards'])
        self.assertEqual({a['unit_id'] for a in res['awards']}, {self.valid_id})

    def test_f_whitespace_unit_id_is_rejected_like_upstream(self):
        spaced = f' {self.valid_id} '
        self.assertFalse(jp_gacha._valid_unit(ps, spaced))
        player = self._player(lapis=500)
        banner = self._banner(
            [self._pool_entry(spaced)],
            cost={'kind': 'lapis', 'amount': 100, 'draws': 1},
        )
        self.assertIsNone(jp_gacha._sanitize_banner_for_roll(ps, banner))
        self.assertIsNone(player.roll_gacha(banner))
        self.assertEqual(player.data['currencies']['lapis_free'], 500)

    def test_f_top_level_pool_and_guarantee_slots_emptied_refuse_precharge(self):
        player = self._player(lapis=500)
        roster_before = copy.deepcopy(player.data['roster'])
        tier_banner = self._banner(
            {'tiers': [{'rarity': int(self.rarity), 'rate': 1.0, 'units': [MISSING]}]},
            cost={'kind': 'lapis', 'amount': 100, 'draws': 1},
        )
        self.assertIsNone(jp_gacha._sanitize_banner_for_roll(ps, tier_banner))
        self.assertIsNone(player.roll_gacha(tier_banner))
        self.assertEqual(player.data['currencies']['lapis_free'], 500)
        self.assertEqual(player.data['roster'], roster_before)

        slot_banner = self._banner(
            [self._pool_entry(self.valid_id)],
            cost={'kind': 'lapis', 'amount': 100, 'draws': 2},
            draws=2,
            guarantee_slots=[{'count': 1, 'pool': [self._pool_entry(MISSING)]}],
        )
        self.assertIsNone(jp_gacha._sanitize_banner_for_roll(ps, slot_banner))
        self.assertIsNone(player.roll_gacha(slot_banner))
        self.assertEqual(player.data['currencies']['lapis_free'], 500)
        self.assertEqual(player.data['roster'], roster_before)

    # (g) second adversarial review regressions ----------------------------------
    def test_g_explicit_units_emptied_uses_featured_not_rarity_roots(self):
        banner = self._banner({'tiers': [
            {'rarity': int(self.rarity), 'rate': 1.0,
             'units': [MISSING], 'featured': [self.valid_id]},
        ]})
        clean, _ = jp_gacha._sanitize_banner_for_roll(ps, banner)
        self.assertIsNotNone(clean)
        tiers = clean['pool']['tiers']
        self.assertEqual(len(tiers), 1)
        self.assertEqual(tiers[0]['units'], [self.valid_id])
        rows = ps.expand_pool(clean)
        ids = [str(r['unit_id']) for r in rows]
        self.assertEqual(ids, [self.valid_id])
        self.assertNotIn(MISSING, ids)

        empty_banner = self._banner({'tiers': [
            {'rarity': int(self.rarity), 'rate': 1.0,
             'units': [MISSING], 'featured': [MISSING]},
        ]})
        self.assertIsNone(jp_gacha._sanitize_banner_for_roll(ps, empty_banner))

        rarity_banner = self._banner({'tiers': [
            {'rarity': int(self.rarity), 'rate': 1.0,
             'units': None, 'featured': [MISSING]},
        ]})
        clean_rarity, _ = jp_gacha._sanitize_banner_for_roll(ps, rarity_banner)
        self.assertIsNotNone(clean_rarity)
        self.assertEqual(len(clean_rarity['pool']['tiers']), 1)
        self.assertNotIn('featured', clean_rarity['pool']['tiers'][0])
        rows = ps.expand_pool(clean_rarity)
        self.assertGreater(len(rows), 1)
        self.assertTrue(all(ps.unit_mst(str(r['unit_id'])) is not None for r in rows))

    def test_g_guarantee_exhausted_each_axis_returns_invalid_sentinel(self):
        cases = [
            {'unit_id': MISSING},
            {'any_of': [MISSING]},
            {'pool': [self._pool_entry(MISSING)], 'rarity': int(self.rarity)},
        ]
        for guarantee in cases:
            with self.subTest(guarantee=guarantee):
                self.assertIs(jp_gacha._sanitize_guarantee(ps, guarantee),
                              jp_gacha._INVALID_SPEC)
                player = self._player(lapis=500)
                roster_before = copy.deepcopy(player.data['roster'])
                banner = self._banner(
                    [self._pool_entry(self.valid_id)],
                    cost={'kind': 'lapis', 'amount': 100, 'draws': 1},
                    guarantee=dict(guarantee, count=1),
                )
                self.assertIsNone(player.roll_gacha(banner))
                self.assertEqual(player.data['currencies']['lapis_free'], 500)
                self.assertEqual(player.data['roster'], roster_before)

    def test_g_ten_pull_bonus_refusal_is_atomic_without_roll_or_charge(self):
        player = self._player()
        player.grant_item(23, 160, 20)
        banner = self._banner(
            [self._pool_entry(self.valid_id, rarity=0)],
            id='910004',
            steps=[{'pool': [self._pool_entry(self.valid_id)]}],
        )
        banner.pop('cost', None)
        orig_pattern = jp_gacha._nvplus_pattern
        captured = []

        def capture(res, ps_mod, used_banner):
            captured.append(used_banner)
            return orig_pattern(res, ps_mod, used_banner)

        before_tickets = player.item_count(23, 160)
        roster_before = copy.deepcopy(player.data['roster'])
        jp_gacha._nvplus_pattern = capture
        try:
            res = player.roll_gacha(banner, repeats=10, ticket_id=10)
        finally:
            jp_gacha._nvplus_pattern = orig_pattern
        self.assertIsNone(res)
        self.assertEqual(captured, [])
        self.assertEqual(player.item_count(23, 160), before_tickets)
        self.assertEqual(player.data['roster'], roster_before)

    def test_g_reachable_step_validation_for_stepup_repeats_and_no_pool_fallback(self):
        bad_reward = {'reward_pool': [{'kind': 10, 'id': MISSING, 'count': 1, 'rate': 1.0}]}
        banner = self._banner(
            [self._pool_entry(self.valid_id)],
            id='910005',
            cost={'kind': 'lapis', 'amount': 100, 'draws': 1},
            draws=1,
            steps=[{'pool': [self._pool_entry(self.valid_id)]}, bad_reward],
        )
        clean, _ = jp_gacha._sanitize_banner_for_roll(ps, banner)
        self.assertIsNotNone(clean)
        self.assertEqual(clean['steps'][1], {'pool': [], 'reward_pool': []})

        player = self._player(lapis=500)
        first = player.roll_gacha(banner, repeats=5)
        self.assertIsNotNone(first)
        self.assertEqual(player.data['currencies']['lapis_free'], 400)
        self.assertEqual(player.gacha_step(banner), 1)
        roster_before = copy.deepcopy(player.data['roster'])
        second = player.roll_gacha(banner, repeats=5)
        self.assertIsNone(second)
        self.assertEqual(player.data['currencies']['lapis_free'], 400)
        self.assertEqual(player.data['roster'], roster_before)

        # Reaching the invalid step via a corrupted index fails closed pre-charge.
        corrupt = self._player(lapis=500)
        corrupt.data['gacha'].setdefault('step', {})['910005'] = 9
        self.assertIsNone(corrupt.roll_gacha(banner, repeats=2))
        self.assertEqual(corrupt.data['currencies']['lapis_free'], 500)

        # gacha_step raising in the guard falls back to the first step, which is validated.
        raising = self._player(lapis=500)
        orig_step = raising.gacha_step
        calls = []

        def flaky_step(b):
            calls.append(1)
            if len(calls) == 1:
                raise RuntimeError('boom')
            return orig_step(b)

        raising.gacha_step = flaky_step
        try:
            res = raising.roll_gacha(banner)
        finally:
            raising.gacha_step = orig_step
        self.assertIsNotNone(res)
        self.assertEqual(raising.data['currencies']['lapis_free'], 400)

        bad_first = self._banner(
            [self._pool_entry(self.valid_id)],
            id='910006',
            cost={'kind': 'lapis', 'amount': 100, 'draws': 1},
            steps=[{'guarantee': {'unit_id': MISSING}}, {'pool': [self._pool_entry(self.valid_id)]}],
        )
        raising2 = self._player(lapis=500)
        raising2.gacha_step = lambda b: (_ for _ in ()).throw(RuntimeError('boom'))
        self.assertIsNone(raising2.roll_gacha(bad_first))
        self.assertEqual(raising2.data['currencies']['lapis_free'], 500)

    def test_g_tuple_rewards_and_none_id_with_valid_unit_id(self):
        rewards = (
            {'kind': 10, 'id': None, 'unit_id': self.valid_id, 'count': 1},
            {'kind': 10, 'id': None, 'unit_id': MISSING, 'count': 1},
            {'kind': 20, 'id': 123, 'count': 1},
        )
        # _grant_items paths require a real unit id and never fall back to unit_id.
        cleaned = jp_gacha._sanitize_rewards_list(ps, rewards)
        self.assertIsInstance(cleaned, list)
        self.assertEqual(cleaned, [{'kind': 20, 'id': 123, 'count': 1}])
        # reward_pool path keeps the upstream unit_id fallback.
        cleaned_fallback = jp_gacha._sanitize_rewards_list(
            ps, rewards, allow_unit_id_fallback=True)
        self.assertEqual(cleaned_fallback, [
            {'kind': 10, 'id': None, 'unit_id': self.valid_id, 'count': 1},
            {'kind': 20, 'id': 123, 'count': 1},
        ])

        banner = self._banner(
            [self._pool_entry(self.valid_id)],
            cost={'kind': 'lapis', 'amount': 50, 'draws': 1},
            bonus_rewards=(
                {'kind': 10, 'id': None, 'unit_id': self.valid_id, 'count': 1},
                {'kind': 10, 'id': MISSING, 'count': 1},
            ),
            reward_pool=(
                {'kind': 10, 'id': self.valid_id, 'count': 1, 'rate': 1.0},
                {'kind': 10, 'id': MISSING, 'count': 1, 'rate': 1.0},
            ),
        )
        clean, _ = jp_gacha._sanitize_banner_for_roll(ps, banner)
        self.assertIsNotNone(clean)
        self.assertTrue(clean['reward_pool'], clean)
        self.assertTrue(all(str(r.get('id')) == self.valid_id for r in clean['reward_pool']))
        self.assertEqual(clean['bonus_rewards'], [])

        roll_banner = self._banner(
            [self._pool_entry(self.valid_id)],
            cost={'kind': 'lapis', 'amount': 50, 'draws': 1},
            bonus_rewards=(
                {'kind': 10, 'id': int(self.valid_id), 'count': 1},
                {'kind': 10, 'id': MISSING, 'count': 1},
            ),
            reward_pool=(
                {'kind': 10, 'id': self.valid_id, 'count': 1, 'rate': 1.0},
                {'kind': 10, 'id': MISSING, 'count': 1, 'rate': 1.0},
            ),
        )
        player = self._player(lapis=500)
        res = player.roll_gacha(roll_banner)
        self.assertIsNotNone(res)
        self.assertEqual(len(res['awards']), 2)
        self.assertTrue(all(a['unit_id'] == self.valid_id for a in res['awards']))
        self.assertEqual(player.data['currencies']['lapis_free'], 450)


    # (h) third adversarial review regressions -----------------------------------
    def test_h_reward_pool_direct_unit_id_without_kind10_filtered(self):
        cases = [
            [{'unit_id': MISSING}],
            [{'kind': 20, 'unit_id': MISSING, 'count': 1}],
            [{'kind': None, 'unit_id': MISSING, 'rate': 1.0}],
        ]
        for rewards in cases:
            with self.subTest(rewards=rewards):
                cleaned = jp_gacha._sanitize_rewards_list(
                    ps, rewards, allow_unit_id_fallback=True)
                self.assertEqual(cleaned, [])
                player = self._player(lapis=500)
                roster_before = copy.deepcopy(player.data['roster'])
                banner = self._banner(
                    [self._pool_entry(self.valid_id)],
                    cost={'kind': 'lapis', 'amount': 100, 'draws': 1},
                    reward_pool=rewards,
                )
                self.assertIsNone(jp_gacha._sanitize_banner_for_roll(ps, banner))
                self.assertIsNone(player.roll_gacha(banner))
                self.assertEqual(player.data['currencies']['lapis_free'], 500)
                self.assertEqual(player.data['roster'], roster_before)

        cleaned = jp_gacha._sanitize_rewards_list(ps, [
            {'kind': 10, 'id': '', 'unit_id': self.valid_id, 'count': 1},
            {'kind': 10, 'id': '', 'unit_id': MISSING, 'count': 1},
            {'unit_id': self.valid_id},
            {'kind': 20, 'unit_id': self.valid_id},
        ], allow_unit_id_fallback=True)
        self.assertEqual(cleaned, [
            {'kind': 10, 'id': '', 'unit_id': self.valid_id, 'count': 1},
            {'unit_id': self.valid_id},
            {'kind': 20, 'unit_id': self.valid_id},
        ])

    def test_h_featured_only_tier_without_rarity_dropped_as_empty(self):
        self.assertFalse(jp_gacha._pool_spec_has_units({'tiers': [{}]}))
        self.assertFalse(jp_gacha._pool_spec_has_units({'tiers': [{'featured': []}]}))
        self.assertFalse(jp_gacha._pool_spec_has_units({'tiers': []}))
        self.assertTrue(jp_gacha._pool_spec_has_units({'tiers': [{'featured': [MISSING]}]}))
        self.assertTrue(jp_gacha._pool_spec_has_units({'tiers': [{'rarity': 7}]}))

        pool = {'tiers': [{'featured': [MISSING], 'rate': 1.0}]}
        cleaned = jp_gacha._sanitize_pool_spec(ps, pool)
        self.assertEqual(cleaned['tiers'], [])
        self.assertFalse(jp_gacha._pool_spec_has_units(cleaned))

        player = self._player(lapis=500)
        roster_before = copy.deepcopy(player.data['roster'])
        banner = self._banner(
            pool,
            cost={'kind': 'lapis', 'amount': 100, 'draws': 1},
        )
        self.assertIsNone(jp_gacha._sanitize_banner_for_roll(ps, banner))
        self.assertIsNone(player.roll_gacha(banner))
        self.assertEqual(player.data['currencies']['lapis_free'], 500)
        self.assertEqual(player.data['roster'], roster_before)

    def test_h_offer_steps_metadata_does_not_block_banner_roll(self):
        banner = self._banner(
            [self._pool_entry(self.valid_id)],
            id='910007',
            cost={'kind': 'lapis', 'amount': 100, 'draws': 1},
            steps=[
                {'pool': [self._pool_entry(self.valid_id)]},
                {'pool': [self._pool_entry(self.valid_id)]},
            ],
        )
        offer = {
            'cost': {'kind': 'free', 'amount': 0, 'draws': 1},
            'draws': 1,
            'steps': [{'guarantee': {'unit_id': MISSING}}],
        }
        player = self._player(lapis=500)
        orig_step = player.gacha_step
        player.gacha_step = lambda b: 1
        try:
            res = player.roll_gacha(banner, offer=offer)
        finally:
            player.gacha_step = orig_step
        self.assertIsNotNone(res)
        self.assertTrue(res['awards'])
        self.assertEqual([a['unit_id'] for a in res['awards']], [self.valid_id])
        self.assertEqual(player.data['currencies']['lapis_free'], 500)

        bool_player = self._player(lapis=500)
        bool_player.gacha_step = lambda b: True
        self.assertIsNone(bool_player.roll_gacha(banner))
        self.assertEqual(bool_player.data['currencies']['lapis_free'], 500)

    def test_h_guarantee_slots_invalid_unit_refused_and_ticket_10_bonus_works(self):
        cases = [
            [{'count': 1, 'unit_id': MISSING}],
            [{'count': 1, 'any_of': [MISSING]}],
            [{'count': 1, 'unit_id': MISSING, 'rarity': int(self.rarity)}],
        ]
        for slots in cases:
            with self.subTest(slots=slots):
                player = self._player(lapis=500)
                roster_before = copy.deepcopy(player.data['roster'])
                banner = self._banner(
                    [self._pool_entry(self.valid_id)],
                    cost={'kind': 'lapis', 'amount': 100, 'draws': 2},
                    draws=2,
                    guarantee_slots=slots,
                )
                self.assertIsNone(jp_gacha._sanitize_banner_for_roll(ps, banner))
                self.assertIsNone(player.roll_gacha(banner))
                self.assertEqual(player.data['currencies']['lapis_free'], 500)
                self.assertEqual(player.data['roster'], roster_before)

        clean, _ = jp_gacha._sanitize_banner_for_roll(ps, self._banner([], **{
            'guarantee_slots': [{
                'count': 1,
                'unit_id': self.valid_id,
                'any_of': [MISSING, self.valid_id],
                'pool': [self._pool_entry(MISSING), self._pool_entry(self.valid_id)],
            }],
        }))
        slot = clean['guarantee_slots'][0]
        self.assertEqual(slot['unit_id'], self.valid_id)
        self.assertEqual(slot['any_of'], [self.valid_id])
        self.assertEqual(slot['pool'], [self._pool_entry(self.valid_id)])

        player = self._player()
        player.grant_item(23, 160, 20)
        before_tickets = player.item_count(23, 160)
        banner = self._banner(
            [self._pool_entry(self.valid_id, rarity=6)],
            id='910008',
        )
        banner.pop('cost', None)
        res = player.roll_gacha(banner, repeats=10, ticket_id=10)
        self.assertIsNotNone(res)
        self.assertEqual(len(res['awards']), 2)
        self.assertEqual(res['count'], 2)
        self.assertTrue(all(a['unit_id'] == self.valid_id for a in res['awards']))
        self.assertLess(player.item_count(23, 160), before_tickets)
        self.assertEqual(player.data['gacha']['last_pull'], res)

    # (i) fourth adversarial review regressions ----------------------------------
    def test_i_direct_tiers_spec_sanitized_without_typeerror(self):
        spec = {'tiers': [{'rarity': 5, 'featured': [MISSING]}]}
        rows = ps.expand_pool(spec)
        self.assertIsInstance(rows, list)
        cleaned = jp_gacha._sanitize_pool_spec(ps, spec)
        self.assertNotIn('featured', cleaned['tiers'][0])
        self.assertEqual(spec['tiers'][0]['featured'], [MISSING])

    def test_i_rewards_list_preserves_nullable_non_unit_ids(self):
        rewards = [
            {'kind': 20, 'id': 'item1', 'unit_id': None},
            {'kind': 20, 'id': 'item2', 'unit_id': ''},
            {'kind': 10, 'id': MISSING, 'unit_id': None},
        ]
        cleaned = jp_gacha._sanitize_rewards_list(ps, rewards)
        self.assertEqual(cleaned, rewards[:2])

    def test_i_bonus_choice_drops_empty_choices_keeps_valid(self):
        clean, _ = jp_gacha._sanitize_banner_for_roll(ps, self._banner([], **{
            'bonus_choice': [
                {'rate': 1, 'rewards': [{'kind': 10, 'id': MISSING, 'count': 1}]},
                {'rate': 2, 'rewards': [{'kind': 20, 'id': 'item1', 'unit_id': None}]},
                {'rate': 3, 'rewards': [{'kind': 10, 'id': self.valid_id, 'count': 1}]},
            ],
        }))
        self.assertEqual([c['rate'] for c in clean['bonus_choice']], [2, 3])
        self.assertEqual(clean['bonus_choice'][0]['rewards'],
                         [{'kind': 20, 'id': 'item1', 'unit_id': None}])
        self.assertEqual(clean['bonus_choice'][1]['rewards'],
                         [{'kind': 10, 'id': self.valid_id, 'count': 1}])

    def test_i_ticket_10_refuses_precharge_on_empty_pool_or_no_candidate(self):
        banner = self._banner(
            [self._pool_entry(self.valid_id, rarity=6)],
            id='910009',
        )
        banner.pop('cost', None)

        # expand_pool returns empty -> no charge, no roll.
        player = self._player()
        player.grant_item(23, 160, 20)
        before_tickets = player.item_count(23, 160)
        roster_before = copy.deepcopy(player.data['roster'])
        saved_expand = ps.expand_pool
        ps.expand_pool = lambda b: []
        try:
            res = player.roll_gacha(banner, repeats=10, ticket_id=10)
        finally:
            ps.expand_pool = saved_expand
        self.assertIsNone(res)
        self.assertEqual(player.item_count(23, 160), before_tickets)
        self.assertEqual(player.data['roster'], roster_before)

        # Only rarity-0 units -> no bonus candidate with rarity >= bonus_rar.
        player2 = self._player()
        player2.grant_item(23, 160, 20)
        before_tickets2 = player2.item_count(23, 160)
        roster_before2 = copy.deepcopy(player2.data['roster'])
        zero_banner = self._banner(
            [self._pool_entry(self.valid_id, rarity=0)],
            id='910010',
        )
        zero_banner.pop('cost', None)
        res2 = player2.roll_gacha(zero_banner, repeats=10, ticket_id=10)
        self.assertIsNone(res2)
        self.assertEqual(player2.item_count(23, 160), before_tickets2)
        self.assertEqual(player2.data['roster'], roster_before2)

    # (j) fifth adversarial review regressions -----------------------------------
    def test_j_empty_guarantee_slot_dropped_not_restored(self):
        clean, _ = jp_gacha._sanitize_banner_for_roll(ps, self._banner([], **{
            'guarantee_slots': [
                {'count': 1},
                {'count': 1, 'pool': [self._pool_entry(self.valid_id)]},
            ],
        }))
        self.assertEqual(clean['guarantee_slots'],
                         [{'count': 1, 'pool': [self._pool_entry(self.valid_id)]}])

    def test_j_step_explicit_pool_emptied_gets_invalid_marker(self):
        banner = self._banner(
            [self._pool_entry(self.valid_id)],
            id='910011',
            cost={'kind': 'lapis', 'amount': 100, 'draws': 1},
            steps=[{'pool': [self._pool_entry(MISSING)]}],
        )
        clean, _ = jp_gacha._sanitize_banner_for_roll(ps, banner)
        self.assertIsNotNone(clean)
        self.assertEqual(clean['steps'], [{'pool': [], 'reward_pool': []}])
        player = self._player(lapis=500)
        roster_before = copy.deepcopy(player.data['roster'])
        self.assertIsNone(player.roll_gacha(banner))
        self.assertEqual(player.data['currencies']['lapis_free'], 500)
        self.assertEqual(player.data['roster'], roster_before)

    def test_j_explicit_units_tier_drops_empty_featured(self):
        pool = {'tiers': [{'rarity': int(self.rarity), 'rate': 1.0,
                           'units': [self.valid_id], 'featured': [MISSING]}]}
        cleaned = jp_gacha._sanitize_pool_spec(ps, pool)
        self.assertEqual(cleaned['tiers'][0]['units'], [self.valid_id])
        self.assertNotIn('featured', cleaned['tiers'][0])
        clean, _ = jp_gacha._sanitize_banner_for_roll(ps, self._banner(pool))
        self.assertIsNotNone(clean)
        self.assertNotIn('featured', clean['pool']['tiers'][0])

    def test_j_bonus_choice_emptied_key_kept_and_no_banner_fallback(self):
        clean, _ = jp_gacha._sanitize_banner_for_roll(ps, self._banner([], **{
            'bonus_choice': [
                {'rate': 1, 'rewards': [{'kind': 10, 'id': MISSING, 'count': 1}]},
            ],
        }))
        self.assertIsNotNone(clean)
        self.assertIn('bonus_choice', clean)
        self.assertEqual(clean['bonus_choice'], [])

        banner = self._banner(
            [self._pool_entry(self.valid_id)],
            cost={'kind': 'free', 'amount': 0, 'draws': 1},
            draws=1,
            bonus_choice=[
                {'rate': 1, 'rewards': [{'kind': 10, 'id': self.valid_id, 'count': 1}]},
            ],
            steps=[{
                'bonus_choice': [
                    {'rate': 1, 'rewards': [{'kind': 10, 'id': MISSING, 'count': 1}]},
                ],
            }],
        )
        clean_banner, _ = jp_gacha._sanitize_banner_for_roll(ps, banner)
        self.assertIsNotNone(clean_banner)
        self.assertEqual(clean_banner['steps'][0]['bonus_choice'], [])
        self.assertEqual(
            clean_banner['steps'][0].get('bonus_choice',
                                         clean_banner.get('bonus_choice', [])),
            [],
        )
        player = self._player()
        res = player.roll_gacha(banner)
        self.assertIsNotNone(res)
        self.assertEqual(len(res['awards']), 1)
        self.assertEqual([a['unit_id'] for a in res['awards']], [self.valid_id])

    def test_j_kind_parsing_and_grant_items_unit_id_fallback_blocked(self):
        for kind in ('010', ' 10 ', 10.0):
            with self.subTest(kind=kind):
                self.assertTrue(jp_gacha._is_unit_kind(kind))
        for kind in (True, False, None, '', 'abc', 20, 9.9):
            with self.subTest(kind=kind):
                self.assertFalse(jp_gacha._is_unit_kind(kind))

        # _grant_items path: missing id must NOT fall back to a valid unit_id.
        clean, _ = jp_gacha._sanitize_banner_for_roll(ps, self._banner([], **{
            'bonus_rewards': [
                {'kind': 10, 'id': None, 'unit_id': self.valid_id, 'count': 1},
            ],
            'bonus_choice': [{
                'rate': 1,
                'rewards': [{'kind': 10, 'id': None, 'unit_id': self.valid_id, 'count': 1}],
            }],
            'milestone_bonus': {'every': 1, 'rewards': [
                {'kind': 10, 'id': None, 'unit_id': self.valid_id, 'count': 1},
            ]},
        }))
        self.assertIsNotNone(clean)
        self.assertEqual(clean['bonus_rewards'], [])
        self.assertEqual(clean['bonus_choice'], [])
        self.assertEqual(clean['milestone_bonus']['rewards'], [])

        # '010'/10.0 kinds resolve through int() like upstream.
        clean2, _ = jp_gacha._sanitize_banner_for_roll(ps, self._banner([], **{
            'bonus_rewards': [
                {'kind': '010', 'id': self.valid_id, 'count': 1},
                {'kind': 10.0, 'id': MISSING, 'count': 1},
            ],
        }))
        self.assertIsNotNone(clean2)
        self.assertEqual(clean2['bonus_rewards'],
                         [{'kind': '010', 'id': self.valid_id, 'count': 1}])

        player = self._player()
        roster_before = len(player.data['roster'])
        res = player.roll_gacha(self._banner(
            [self._pool_entry(self.valid_id)],
            bonus_rewards=[{'kind': 10, 'id': None, 'unit_id': self.valid_id, 'count': 1}],
        ))
        self.assertIsNotNone(res)
        self.assertEqual(len(player.data['roster']), roster_before + 1)


if __name__ == '__main__':
    unittest.main()
