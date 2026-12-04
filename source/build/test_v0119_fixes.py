"""Regression tests for v0.1.19 fixes:
1. Item World custom weapon wire filtering (MBPCGT84 vs uRZxw78i) & party_load preservation
2. Item World RARE vs UNIQUE draw weights
3. Exploration random encounters: disable enemy preemptive (4K8t5dVh='0') & per-(slot,parts) 9BetM2Ds drops
4. Battle steal rewards (Sp7fF6I9/Iyx9Bos7/E6kmo39Q/3ueDCf8Y + Syar71nw -> kWb1Q7NT) & repeat-end idempotence

Run: python -I -X utf8 build/test_v0119_fixes.py
"""
from __future__ import annotations

import copy
import json
import os
import pathlib
import random
import site
import sys
import unittest

sys.path.append(site.getusersitepackages())

REPO = pathlib.Path(__file__).resolve().parent.parent
OVERLAY_DIR = REPO / 'build' / 'engine_overlay'
UPSTREAM_SERVER = pathlib.Path(r'C:\Users\USER\Documents\Projects\ffbe_offline_modfix\upstream\source\server')
JP_ENGINE = REPO / 'build' / 'out' / 'jp_offline' / 'engine'
JP_MST = JP_ENGINE / 'static' / 'mst_decoded'

os.environ['MST_DIR'] = str(JP_MST)
os.environ['TEXT_DIR'] = str(JP_ENGINE / 'static' / 'text_decoded')
sys.path[:0] = [str(OVERLAY_DIR), str(UPSTREAM_SERVER)]

import battle_content as bc  # noqa: E402
import capture_server as cs  # noqa: E402
import exvius_repeat as er  # noqa: E402
import ffbe_battle as fb  # noqa: E402
import ffbe_pipeline as fpipe  # noqa: E402
import ffbe_player as fp  # noqa: E402
import ffbe_state as fs  # noqa: E402
import jp_compat  # noqa: E402
import jp_repeat_end  # noqa: E402
import player_state as ps  # noqa: E402

ps.MST_DIR = str(JP_MST)
fp.MST_DIR = str(JP_MST)
fp.DATA_ROOT = str(JP_ENGINE)
jp_compat.install(cs)


def _fresh_player(mode: str = 'live') -> ps.PlayerState:
    p = ps.PlayerState(ps.default_state(), mode=mode)
    fs.State.player = p
    return p


def _pick_known_ids() -> dict[int, int]:
    """Pick one real JP master id per item kind (20, 21, 22, 23)."""
    out = {}
    for kind, fname, key in (
        (20, 'F_ITEM_MST.ndjson', 'tL6G9egd'),
        (21, 'F_EQUIP_ITEM_MST.ndjson', 'J1YX9kmM'),
        (22, 'F_MATERIA_MST.ndjson', 'H5jBL0Vf'),
        (23, 'F_IMPORTANT_ITEM_MST.ndjson', '2dfixko3'),
    ):
        tbl = ps._load_ndjson(fname, key)
        for k in sorted(tbl):
            if str(k).isdigit() and int(k) > 0:
                out[kind] = int(k)
                break
    return out


class ExplorationEncountFixTests(unittest.TestCase):
    def test_01_encount_rows_no_preemptive_and_valid_per_slot_drops(self):
        # 1110104 = Earth Shrine Exploration (Y4VoF8yu=='2')
        mid = '1110104'
        mrow = ps.mission_row(mid)
        self.assertIsNotNone(mrow)
        self.assertEqual(str(mrow.get('Y4VoF8yu')), '2')

        # Build the real field mission bundle for 1110104.
        bundle = bc.field_mission_bundle({'1IfDqR4n': []}, mrow)
        rows = jp_compat.encount_rows(mid, bundle, rng=random.Random(20261202))
        self.assertGreater(len(rows), 0)

        # Every field in ENCOUNT_FIELDS (56) appears in order.
        seen_fields = []
        for r in rows:
            f = int(r['YzGa63QM'])
            if not seen_fields or seen_fields[-1] != f:
                seen_fields.append(f)
        self.assertEqual(tuple(seen_fields), jp_compat.ENCOUNT_FIELDS)

        # Build slot/parts ground truth from the bundle.
        valid_slots = {
            (str(r['2fY1IomW']), str(r.get('Z0EN6jSh') or '1'), str(r.get('xqartN26') or '0'))
            for r in bundle.get('Bi6hVv34', []) if isinstance(r, dict)
        }
        parts_drops = jp_compat._monster_parts_drops()

        by_fg = {}
        drop_rows = 0
        for r in rows:
            # Unconditional preemptive flag MUST be '0' on every row, consistent per (f, g).
            self.assertEqual(r['4K8t5dVh'], '0')
            self.assertEqual(r['14FMQseU'], '0')
            self.assertEqual(r['V2mCH5UR'], '')
            self.assertEqual(r['h4Sjf96p'], '0')
            fg = (r['YzGa63QM'], r['2fY1IomW'])
            by_fg.setdefault(fg, []).append(r)

            if '9BetM2Ds' in r:
                drop_rows += 1
                csv_val = r['9BetM2Ds']
                # Never emit empty 9BetM2Ds (SW-23 rule).
                self.assertTrue(csv_val.strip())
                # Coordinates match a real (group, dispOrder, monsterId) slot.
                self.assertIn((r['2fY1IomW'], r['Z0EN6jSh'], r['xqartN26']), valid_slots)
                # Every entry is 4-field cat:id:cnt:rate and comes from that monster/parts drop table.
                allowed = set(parts_drops.get((r['xqartN26'], r['6Yc4RkdM']), ()))
                for entry in csv_val.split(','):
                    parts = entry.split(':')
                    self.assertEqual(len(parts), 4)
                    self.assertTrue(all(p.isdigit() for p in parts))
                    self.assertIn(entry, allowed)

        self.assertGreater(drop_rows, 0)
        # Measure payload size for MEDIUM-1 sanity.
        payload_bytes = len(json.dumps(rows).encode('utf-8'))
        print(f'1110104 encount_rows: {len(rows)} rows across {len(by_fg)} (field,group) pairs, {payload_bytes} bytes', flush=True)
        self.assertLess(payload_bytes, 2 * 1024 * 1024)

    def test_02_encount_rows_empty_drop_group_omits_9BetM2Ds_safely(self):
        # Synthetic bundle where a group's monster has no entry in F_MONSTER_PARTS_MST drop map.
        mid = '1110104'
        pool, _ = jp_compat.exploration_pool(mid)
        self.assertTrue(pool)
        g0 = pool[0]
        fake_bundle = {
            'Bi6hVv34': [{'2fY1IomW': g0, 'Z0EN6jSh': '1', 'xqartN26': '999999999'}],
            'bV34YIJQ': [{'xqartN26': '999999999', '6Yc4RkdM': '1'}],
        }
        rows = jp_compat.encount_rows(mid, fake_bundle, rng=random.Random(1))
        self.assertEqual(len(rows), len(jp_compat.ENCOUNT_FIELDS))
        for r in rows:
            self.assertEqual(r['2fY1IomW'], g0)
            self.assertEqual(r['4K8t5dVh'], '0')
            self.assertNotIn('9BetM2Ds', r)


class StealRewardsFixTests(unittest.TestCase):
    def setUp(self):
        self.player = _fresh_player('live')
        self.ids = _pick_known_ids()
        self.mid = '1110101'

    def _begin_attempt(self, mid: str | None = None):
        target = mid or self.mid
        er.begin_attempt(self.player, target)

    def _end_req(self, row_fields: dict, mid: str | None = None) -> str:
        target = mid or self.mid
        base_row = {'S4U09svH': '0', 'Wdi3MAs2': '0', 'xF9Sr1a6': ''}
        base_row.update(row_fields)
        return json.dumps({
            'jQsE54Iz': [{'qo3PECw6': target}],
            '09HRWXDf': [base_row],
        })

    def _base_spec(self, extra_row: dict | None = None) -> dict:
        row = {'kcb0tsM6': '0', '16LQuC5r': '0', 'wuUakq71': '0'}
        if extra_row:
            row.update(extra_row)
        return {'09HRWXDf': [row]}

    def test_01_steal_all_channels_and_gil_credit_once_and_echo_and_repeat_idempotent(self):
        i20, i21, i22, i23 = self.ids[20], self.ids[21], self.ids[22], self.ids[23]
        self._begin_attempt()

        before_gil = int(self.player.currencies.get('gil', 0))
        before_20 = self.player.item_count(20, i20)
        before_21 = {r['J1YX9kmM']: int(r['Qy5EvcK1']) for r in self.player.equip_item_rows()}.get(str(i21), 0)
        before_22 = self.player.item_count(22, i22)
        before_23 = self.player.item_count(23, i23)

        plaintext = self._end_req({
            'Sp7fF6I9': f'20:{i20}:3',
            'Iyx9Bos7': f'21:{i21}:1',
            'E6kmo39Q': f'22:{i22}:1',
            '3ueDCf8Y': f'23:{i23}:2',
            'Syar71nw': '1250',
        })
        spec = self._base_spec({'Sp7fF6I9': '20:999:9', 'kWb1Q7NT': '999'})
        out1 = fpipe.credit_mission_rewards(plaintext, spec)

        # State credited once across all 4 item kinds + gil.
        self.assertEqual(int(self.player.currencies.get('gil', 0)), before_gil + 1250)
        self.assertEqual(self.player.item_count(20, i20), before_20 + 3)
        self.assertEqual({r['J1YX9kmM']: int(r['Qy5EvcK1']) for r in self.player.equip_item_rows()}.get(str(i21), 0), before_21 + 1)
        self.assertEqual(self.player.item_count(22, i22), before_22 + 1)
        self.assertEqual(self.player.item_count(23, i23), before_23 + 2)

        # Reply carries exact credited steal tokens and triggers full player-group projection.
        r1 = out1['09HRWXDf'][0]
        self.assertEqual(r1.get('Sp7fF6I9'), f'20:{i20}:3')
        self.assertEqual(r1.get('Iyx9Bos7'), f'21:{i21}:1')
        self.assertEqual(r1.get('E6kmo39Q'), f'22:{i22}:1')
        self.assertEqual(r1.get('3ueDCf8Y'), f'23:{i23}:2')
        self.assertEqual(r1.get('kWb1Q7NT'), '1250')
        self.assertIn('B71MekS8', out1)

        # Projection immediately reflects the new stolen items and gil.
        proj = self.player.apply_to_reply(out1, reply_id='x5Unqg2d')
        self.assertIn('0dNXQa3R', proj)
        self.assertIn('MBPCGT84', proj)
        self.assertIn('3oU9Ktb7', proj)

        # Repeat MissionEnd with snapshot (mark attempt completed+cleared like MissionEnd pipeline does):
        # NO second credit, first-clear snapshot replayed.
        attempt = self.player.data['exvius_repeat']['attempt']
        attempt['status'] = 'completed'
        attempt['cleared'] = True
        out2 = fpipe.credit_mission_rewards(plaintext, self._base_spec())
        self.assertEqual(int(self.player.currencies.get('gil', 0)), before_gil + 1250)
        self.assertEqual(self.player.item_count(20, i20), before_20 + 3)
        self.assertEqual(out2['09HRWXDf'][0].get('Sp7fF6I9'), f'20:{i20}:3')
        self.assertEqual(out2['09HRWXDf'][0].get('kWb1Q7NT'), '1250')

        # Repeat MissionEnd WITHOUT snapshot (_zero_reply): all steal tokens zeroed/omitted.
        attempt.pop(jp_repeat_end.SNAPSHOT_KEY, None)
        out3 = fpipe.credit_mission_rewards(
            plaintext,
            self._base_spec({
                'Sp7fF6I9': f'20:{i20}:3',
                'Iyx9Bos7': f'21:{i21}:1',
                'E6kmo39Q': f'22:{i22}:1',
                '3ueDCf8Y': f'23:{i23}:2',
                'kWb1Q7NT': '1250',
            }),
        )
        r3 = out3['09HRWXDf'][0]
        self.assertEqual(r3.get('kWb1Q7NT'), '0')
        for tok in ('Sp7fF6I9', 'Iyx9Bos7', 'E6kmo39Q', '3ueDCf8Y'):
            self.assertNotIn(tok, r3)
        self.assertEqual(int(self.player.currencies.get('gil', 0)), before_gil + 1250)

    def test_02_steal_and_normal_drop_no_double_credit(self):
        i20 = self.ids[20]
        self._begin_attempt()
        before_20 = self.player.item_count(20, i20)

        plaintext = self._end_req({
            'xF9Sr1a6': f'20:{i20}:2',
            'Sp7fF6I9': f'20:{i20}:1',
        })
        spec = fpipe.mission_end_echo(self._base_spec(), plaintext)
        out = fpipe.credit_mission_rewards(plaintext, spec)

        # Total gained = 2 (drop) + 1 (steal) = 3, NOT 4.
        self.assertEqual(self.player.item_count(20, i20), before_20 + 3)
        self.assertEqual(out['09HRWXDf'][0].get('xF9Sr1a6'), f'20:{i20}:2')
        self.assertEqual(out['09HRWXDf'][0].get('Sp7fF6I9'), f'20:{i20}:1')

    def test_03_trust_boundary_validation_caps_and_echo_coherence(self):
        i20, i21 = self.ids[20], self.ids[21]
        self._begin_attempt()
        before_gil = int(self.player.currencies.get('gil', 0))
        before_20 = self.player.item_count(20, i20)
        before_21 = {r['J1YX9kmM']: int(r['Qy5EvcK1']) for r in self.player.equip_item_rows()}.get(str(i21), 0)

        # Mix: mismatched channel kind (21 in Sp7fF6I9), bogus unknown id (999999999),
        # valid item exceeding per-entry cap (5000 -> 999), gil exceeding cap (999999999 -> 9999999).
        plaintext = self._end_req({
            'Sp7fF6I9': f'21:{i21}:1,20:999999999:5,20:{i20}:5000',
            'Iyx9Bos7': '21:999999999:1',
            'Syar71nw': '999999999',
        })
        out = fpipe.credit_mission_rewards(plaintext, self._base_spec())
        r = out['09HRWXDf'][0]

        # Mismatched kind and unknown id rejected; valid kind-20 clamped to 999 (or capped by _can_credit).
        self.assertEqual({r_['J1YX9kmM']: int(r_['Qy5EvcK1']) for r_ in self.player.equip_item_rows()}.get(str(i21), 0), before_21)
        gained_20 = self.player.item_count(20, i20) - before_20
        self.assertGreater(gained_20, 0)
        self.assertLessEqual(gained_20, jp_compat._STEAL_ENTRY_COUNT_CAP)
        self.assertEqual(r.get('Sp7fF6I9'), f'20:{i20}:{gained_20}')
        # Rejected channel MUST be omitted (no empty CSV, no phantom item in result screen).
        self.assertNotIn('Iyx9Bos7', r)
        # Gil clamped to _STEAL_GIL_CAP and kWb1Q7NT matches actual delta.
        self.assertEqual(int(self.player.currencies.get('gil', 0)) - before_gil, jp_compat._STEAL_GIL_CAP)
        self.assertEqual(r.get('kWb1Q7NT'), str(jp_compat._STEAL_GIL_CAP))

    def test_05_steal_max_entries_non_ascii_negative_and_500m_gil_cap_coherence(self):
        i20 = self.ids[20]
        self._begin_attempt()
        # Non-ASCII Arabic digits, negative, float must all be rejected; 101 entries capped at 100.
        many = ','.join(f'20:{i20}:1' for _ in range(105))
        bad_and_many = f'20:١٢٣:1,20:{i20}:-5,20:{i20}:1.5,{many}'
        # Place player gil 200 below the 500M cap so add_currency clamps actual delta to 200.
        self.player.currencies['gil'] = 499_999_800
        before_20 = self.player.item_count(20, i20)

        out = fpipe.credit_mission_rewards(
            self._end_req({'Sp7fF6I9': bad_and_many, 'Syar71nw': '5000'}),
            self._base_spec(),
        )
        r = out['09HRWXDf'][0]
        # Exactly _STEAL_MAX_ENTRIES (100) entries processed (each count=1).
        self.assertEqual(self.player.item_count(20, i20), before_20 + jp_compat._STEAL_MAX_ENTRIES)
        self.assertEqual(len(r.get('Sp7fF6I9', '').split(',')), jp_compat._STEAL_MAX_ENTRIES)
        # Gil clamped by 500M cap -> actual delta 200, and kWb1Q7NT reports exact actual delta '200'.
        self.assertEqual(int(self.player.currencies['gil']), 500_000_000)
        self.assertEqual(r.get('kWb1Q7NT'), '200')

    def test_06_arena_party_load_omits_custom_from_mbpcgt84_and_includes_uRZxw78i(self):
        import jp_equip_grow as eg
        equip_id = str(self.ids[21])
        self.player.data['inventory'].setdefault('equipment', []).append({'item_id': int(equip_id), 'count': 2})
        st = eg.eg_state(self.player)
        cid = str(eg.CUSTOM_OFFSET + 1)
        st['custom'][cid] = {'base_item_id': equip_id, 'ex_learn': '24:100070'}
        self.player.data['roster'][0]['equipment']['1'] = cid
        self.player.data.setdefault('exvius_party_register', {})['last_load'] = {'party_type': '2'}

        proj = self.player.apply_to_reply({'0wV1vDmK': [{}]}, reply_id='Q7jV6pno')
        self.assertNotIn(cid, {r['J1YX9kmM'] for r in proj.get('MBPCGT84', [])})
        self.assertIn(cid, {r['XjLm3Y0r'] for r in proj.get('uRZxw78i', [])})

    def test_04_empty_exploration_steal_and_frozen_withheld_guards(self):
        i20 = self.ids[20]
        # 1110104 has 0 combat waves (empty_exploration=True in mission_end_echo).
        self._begin_attempt('1110104')
        before_20 = self.player.item_count(20, i20)
        plaintext = self._end_req({'Sp7fF6I9': f'20:{i20}:2', 'Syar71nw': '500'}, mid='1110104')
        spec = fpipe.mission_end_echo(self._base_spec({'Sp7fF6I9': '20:1:1'}), plaintext)
        # mission_end_echo clears template Sp7fF6I9 on empty_exploration, then _credit_mission_rewards writes credited steal.
        out = fpipe.credit_mission_rewards(plaintext, spec)
        self.assertEqual(self.player.item_count(20, i20), before_20 + 2)
        self.assertEqual(out['09HRWXDf'][0].get('Sp7fF6I9'), f'20:{i20}:2')
        self.assertEqual(out['09HRWXDf'][0].get('kWb1Q7NT'), '500')

        # Frozen player refuses steal credit.
        frozen = _fresh_player('frozen')
        before_f = frozen.item_count(20, i20)
        fpipe.credit_mission_rewards(self._end_req({'Sp7fF6I9': f'20:{i20}:1', 'Syar71nw': '100'}), self._base_spec())
        self.assertEqual(frozen.item_count(20, i20), before_f)

        # Unloaded attempt (withheld): claim_mission_rewards fails -> no steal credit.
        live2 = _fresh_player('live')
        before_l2 = live2.item_count(20, i20)
        fpipe.credit_mission_rewards(self._end_req({'Sp7fF6I9': f'20:{i20}:1', 'Syar71nw': '100'}), self._base_spec())
        self.assertEqual(live2.item_count(20, i20), before_l2)

    def test_07_shop_vision_card_and_unit_tuples_have_target_lv(self):
        import exvius_shop_catalogue as sc
        details, products, offers = sc.catalogue()
        self.assertTrue(products)
        vc_count = 0
        unit_count = 0
        seen_entries = set()
        for p in products:
            rew = str(p.get('P4puB2ch') or '')
            for entry in filter(None, rew.split(',')):
                seen_entries.add(entry)
                fields = [f.strip() for f in entry.split(':')]
                if fields[0] in ('10', '27'):
                    self.assertGreaterEqual(len(fields), 5, f'missing targetLv on {p["jPV7Xc4N"]}: {rew}')
                    self.assertEqual(fields[3], '100', f'bad rate on {p["jPV7Xc4N"]}: {rew}')
                    self.assertGreaterEqual(int(fields[4]), 1, f'targetLv < 1 on {p["jPV7Xc4N"]}: {rew}')
                    if fields[0] == '27':
                        vc_count += 1
                    else:
                        unit_count += 1
        self.assertGreater(vc_count, 0)
        self.assertGreater(unit_count, 0)
        self.assertIn('27:900020101:1:100:1', seen_entries)
        self.assertIn('10:900020401:10:100:60', seen_entries)
        # Corresponding offers must also parse cleanly with level >= 1
        for pid, offer in offers.items():
            for r in offer['rewards']:
                if r['kind'] in (10, 27):
                    self.assertGreaterEqual(int(r.get('level', 0)), 1, f'offer {pid} missing level')

    def test_08_multi_lb_bounds_repair_normalise_and_friends(self):
        import jp_multi_lb
        import jp_friends
        jp_multi_lb.install(None)
        # 100044707 is a 3-LB CSV NV unit (max_lb = 40 in F_UNIT_MST & F_LIMITBURST_LV_MST)
        self.assertEqual(jp_multi_lb.unit_lb_bounds('100044707'), (1, 40))
        self.assertEqual(jp_multi_lb.clamp_lb_level('100044707', 0), 1)
        self.assertEqual(jp_multi_lb.clamp_lb_level('100044707', -5), 1)
        self.assertEqual(jp_multi_lb.clamp_lb_level('100044707', 99), 40)
        self.assertEqual(jp_multi_lb.clamp_lb_level('100044707', 25), 25)

        # player_state._normalise hook must repair both lb_level=0 and lb_level>max_lb on reload
        p = _fresh_player('live')
        p.data['roster'].append({'instance_id': '990001', 'master_id': '100044707', 'level': 120, 'lb_level': 0})
        p.data['roster'].append({'instance_id': '990002', 'master_id': '100044707', 'level': 120, 'lb_level': 99})
        ps._normalise(p.data)
        by_iid = {str(u['instance_id']): u for u in p.data['roster']}
        self.assertEqual(by_iid['990001']['lb_level'], 1)
        self.assertEqual(by_iid['990002']['lb_level'], 40)

        # jp_friends._reinforce_row must clamp out-of-range lb_level
        row_zero = jp_friends._reinforce_row({'friend_id': '88001', 'master_id': '100044707', 'level': 120, 'lb_level': 0})
        row_high = jp_friends._reinforce_row({'friend_id': '88002', 'master_id': '100044707', 'level': 120, 'lb_level': 99})
        self.assertEqual(row_zero['a71oxzCH'], '1')
        self.assertEqual(row_high['a71oxzCH'], '40')

        # Exception safety: even if _repair raises, _normalise must never break save loading
        orig_repair = jp_multi_lb._repair
        try:
            def _boom(_data):
                raise RuntimeError('simulated master failure')
            jp_multi_lb._repair = _boom
            out = ps._normalise(p.data)
            self.assertIs(out, p.data)
        finally:
            jp_multi_lb._repair = orig_repair


class ItemStackAutoSellTests(unittest.TestCase):
    def _find_item(self, stack_str: str, sell_nonzero: bool) -> tuple[int, int]:
        tbl = ps._load_ndjson('F_ITEM_MST.ndjson', 'tL6G9egd')
        for iid, r in sorted(tbl.items()):
            if str(r.get('9J6uRe8f') or '') != stack_str:
                continue
            if jp_compat._is_exchange_or_currency_item(ps, iid):
                continue
            p = int(str(r.get('bz6RS3pI') or '0'))
            if sell_nonzero and p > 0:
                return int(iid), p
            if not sell_nonzero and p == 0 and not (106210200 <= int(iid) <= 106211000):
                return int(iid), 0
        raise AssertionError(f'No item found for stack={stack_str} sell_nonzero={sell_nonzero}')

    def test_01_grant_item_autosells_overflow_for_9999_and_99999_and_esper_ore(self):
        p = _fresh_player('live')
        p.currencies['gil'] = 1000

        # 1) 999 -> 9999 expanded stack with sell price > 0.
        id_9k, price_9k = self._find_item('999', True)
        p.grant_item(20, id_9k, 9995)
        self.assertEqual(p.item_count(20, id_9k), 9995)
        self.assertEqual(p.currencies['gil'], 1000)

        p.grant_item(20, id_9k, 14)  # 4 fit into 9999, 10 overflow -> auto-sold
        self.assertEqual(p.item_count(20, id_9k), 9999)
        self.assertEqual(p.currencies['gil'], 1000 + 10 * price_9k)

        # 2) Non-exchange 99999 stack with sell price > 0 (e.g. Gil Snapper / sellable item).
        id_99k, price_99k = self._find_item('99999', True)
        self.assertFalse(jp_compat._is_exchange_or_currency_item(ps, id_99k))
        gil_before = p.currencies['gil']
        p.grant_item(20, id_99k, 100005)  # 6 overflow
        self.assertEqual(p.item_count(20, id_99k), 99999)
        self.assertEqual(p.currencies['gil'], gil_before + 6 * price_99k)

        # Explicitly verify Gil Snapper (400000000, 99999 stack, 1000 gil) still auto-sells.
        gil_before = p.currencies['gil']
        p.grant_item(20, 400000000, 100003)  # 4 overflow * 1000 = +4000 gil
        self.assertEqual(p.item_count(20, 400000000), 99999)
        self.assertEqual(p.currencies['gil'], gil_before + 4000)

        # 3) Esper ore (106210200, bz6RS3pI=0 in master, 400 gil override, 999->9999 cap).
        gil_before = p.currencies['gil']
        p.grant_item(20, 106210200, 10009)  # 10 overflow * 400 = +4000 gil
        self.assertEqual(p.item_count(20, 106210200), 9999)
        self.assertEqual(p.currencies['gil'], gil_before + 4000)

        # 4) Unsellable (0 gil) item: preserved (not silently destroyed without compensation).
        id_zero, _ = self._find_item('999', False)
        gil_before = p.currencies['gil']
        p.grant_item(20, id_zero, 10050)
        self.assertEqual(p.item_count(20, id_zero), 10050)
        self.assertEqual(p.currencies['gil'], gil_before)

        # 5) Already-overflowed existing row (before > cap) receiving a small grant:
        # clamps to cap and credits (before + count - cap) * price.
        p2 = _fresh_player('live')
        p2.currencies['gil'] = 500
        p2.data['inventory']['items'].append({'item_type': 20, 'item_id': id_9k, 'count': 10020})
        p2.grant_item(20, id_9k, 5)
        self.assertEqual(p2.item_count(20, id_9k), 9999)
        self.assertEqual(p2.currencies['gil'], 500 + (10020 + 5 - 9999) * price_9k)

    def test_02_existing_overflow_save_auto_repaired_on_load_and_gil_capped(self):
        import tempfile
        id_99k, _price_99k = self._find_item('99999', True)
        id_zero, _ = self._find_item('999', False)
        raw = ps.default_state()
        raw['currencies']['gil'] = 499_999_900
        raw['inventory']['items'].append({'item_type': 20, 'item_id': id_99k, 'count': 250_000})
        raw['inventory']['items'].append({'item_type': 20, 'item_id': id_zero, 'count': 12_000})
        with tempfile.TemporaryDirectory() as td:
            save_path = os.path.join(td, 'player_state.json')
            with open(save_path, 'w', encoding='utf-8') as fh:
                json.dump(raw, fh)
            loaded = ps.PlayerState.load(save_path, mode='live')
        self.assertEqual(loaded.item_count(20, id_99k), 99999)
        self.assertEqual(loaded.item_count(20, id_zero), 12_000)
        self.assertEqual(loaded.currencies['gil'], 500_000_000)

    def test_03_frozen_mode_and_non_type20_untouched(self):
        id_9k, _ = self._find_item('999', True)
        frozen = _fresh_player('frozen')
        gil_before = frozen.currencies['gil']
        frozen.grant_item(20, id_9k, 20000)
        self.assertEqual(frozen.item_count(20, id_9k), 0)
        self.assertEqual(frozen.currencies['gil'], gil_before)

        # Type 23 (important item) is untouched by type-20 stack autosell.
        live = _fresh_player('live')
        live.grant_item(23, 300, 15000)
        self.assertEqual(live.item_count(23, 300), 15000)

    def test_04_exchange_and_summon_currencies_exempt_from_autosell_with_safety_cap(self):
        import tempfile
        p = _fresh_player('live')
        p.currencies['gil'] = 12345

        # 1) Real spendable exchange/summon/raid currencies must accumulate past 99,999 without auto-selling:
        #    - 106301500: common raid coin (jp_shops.json & COMMON_RAID_COIN_ID, 99999 stack, 10 gil)
        #    - 106300100: 聖石の欠片 (F_MEDAL_EXCHANGE_MST Moogle King currency, 99999 stack, 50 gil)
        #    - 106213510: 欠片セレクト交換チケット (Fragment Select Exchange currency, 99999 stack, 10000 gil)
        #    - 106212070: 復刻FFBE装備交換チケット (F_MEDAL_EXCHANGE_MST ticket, 99999 stack, 10000 gil)
        #    - 106213300: SP召喚チケット2020/9 (F_TICKET_MST type=20 summon ticket, 99999 stack, 10000 gil)
        #    - 106224700: SINoALICE collab ticket (jp_gacha.EXTRA_TICKETS type=20, 99999 stack, 10000 gil)
        #    - 235006500: バレンタインカカオ (F_MEDAL_EXCHANGE_MST currency, 99999 stack, 10 gil)
        #    - 106302400, 235017200: F_MEDAL_EXCHANGE_MST 999->9999-stack currencies (10/50 gil)
        currency_ids = (
            106301500,
            106300100,
            106213510,
            106212070,
            106213300,
            106224700,
            235006500,
            106302400,
            235017200,
        )
        for cid in currency_ids:
            self.assertTrue(jp_compat._is_exchange_or_currency_item(ps, cid), f'expected currency: {cid}')
            p.grant_item(20, cid, 250_000)
            self.assertEqual(p.item_count(20, cid), 250_000, f'currency {cid} was truncated')
        self.assertEqual(p.currencies['gil'], 12345)

        # 2) Reloading save (_normalise) must preserve all 250,000 stacks with 0 gil credited.
        with tempfile.TemporaryDirectory() as td:
            save_path = os.path.join(td, 'player_state.json')
            with open(save_path, 'w', encoding='utf-8') as fh:
                json.dump(p.data, fh)
            loaded = ps.PlayerState.load(save_path, mode='live')
        for cid in currency_ids:
            self.assertEqual(loaded.item_count(20, cid), 250_000, f'currency {cid} trimmed on load')
        self.assertEqual(loaded.currencies['gil'], 12345)

        # 3) Exact 100-slot ceiling (100 * slot_size): 9,999,900 for 99999-stack, 999,900 for 999->9999-stack,
        #    never crediting gil.
        p_cap = _fresh_player('live')
        p_cap.currencies['gil'] = 777
        p_cap.grant_item(20, 106301500, 10_500_000)
        self.assertEqual(p_cap.item_count(20, 106301500), 9_999_900)
        self.assertEqual(jp_compat._item_slot_count(p_cap.item_count(20, 106301500), 99_999), 100)
        p_cap.grant_item(20, 106302400, 1_500_000)
        self.assertEqual(p_cap.item_count(20, 106302400), 999_900)
        self.assertEqual(jp_compat._item_slot_count(p_cap.item_count(20, 106302400), 9_999), 100)
        p_cap.grant_item(20, 235017200, 1_500_000)
        self.assertEqual(p_cap.item_count(20, 235017200), 999_900)
        self.assertEqual(p_cap.currencies['gil'], 777)

        # Reload with over-cap currency stacks clamps to exact 100-slot ceiling without crediting gil.
        raw = ps.default_state()
        raw['currencies']['gil'] = 777
        raw['inventory']['items'].append({'item_type': 20, 'item_id': 106301500, 'count': 12_000_000})
        raw['inventory']['items'].append({'item_type': 20, 'item_id': 235017200, 'count': 2_000_000})
        norm = ps._normalise(raw)
        by_id = {int(it['item_id']): int(it['count']) for it in norm['inventory']['items'] if str(it.get('item_type')) == '20'}
        self.assertEqual(by_id[106301500], 9_999_900)
        self.assertEqual(by_id[235017200], 999_900)
        self.assertEqual(norm['currencies']['gil'], 777)

        # 4) Non-currency 1063* / 2350* materials (F_RECIPE_MST / F_UNIT_CLASS_UP_MST), obsolete 1062* tickets,
        #    esper ore (106210200), and Gil Snapper (400000000) must NOT be exempt and must auto-sell past 1 slot.
        non_currency_cases = (
            (106301900, 9999, 20),     # 音符 (F_RECIPE_MST material)
            (106302000, 9999, 50),     # 香水 (F_UNIT_CLASS_UP_MST material)
            (106302100, 9999, 50),     # 口紅 (F_UNIT_CLASS_UP_MST material)
            (106319300, 99999, 1000),  # シェラタンの遺恨 (F_RECIPE_MST material)
            (235000100, 9999, 200),    # 雪白の花 (999-stack material)
            (235035700, 99999, 200),   # イフリート討伐勲章 (F_RECIPE_MST 99999-stack material)
            (106211160, 99999, 10000), # unspendable obsolete 2018 collab ticket
            (106210200, 9999, 400),    # esper ore (400 gil override)
            (400000000, 99999, 1000),  # Mini Gil Snapper
        )
        p_mat = _fresh_player('live')
        p_mat.currencies['gil'] = 0
        expected_gil = 0
        for iid, cap, price in non_currency_cases:
            self.assertFalse(jp_compat._is_exchange_or_currency_item(ps, iid), f'unexpected currency: {iid}')
            p_mat.grant_item(20, iid, cap + 5)
            expected_gil += 5 * price
            self.assertEqual(p_mat.item_count(20, iid), cap, f'non-currency {iid} did not clamp to {cap}')
            self.assertEqual(p_mat.currencies['gil'], expected_gil)

    def test_05_bag_total_slot_safe_budget_6000_on_load_and_grant(self):
        # Pick 65 distinct 99999-stack active currencies from the JP master set.
        currencies_99k = sorted(
            int(cid) for cid in jp_compat._exchange_currency_master_ids(ps)
            if jp_compat._item_stack_cap_and_price(ps, cid)[0] == 99_999
        )
        self.assertGreaterEqual(len(currencies_99k), 65)

        # 1) On load (_normalise): 65 currencies x 100 slots (6,500 > 6,000) must clamp to <= 6,000 slots,
        #    preserving every currency fairly (>= 1 full slot) with 0 gil credited.
        raw = ps.default_state()
        raw['currencies']['gil'] = 555
        for cid in currencies_99k[:65]:
            raw['inventory']['items'].append({'item_type': 20, 'item_id': cid, 'count': 9_999_900})
        norm = ps._normalise(raw)
        items_after = norm['inventory']['items']
        total_slots = jp_compat._bag_total_slots(ps, items_after)
        self.assertEqual(total_slots, jp_compat._BAG_TOTAL_SLOT_SAFE_BUDGET)
        self.assertEqual(norm['currencies']['gil'], 555)
        for it in items_after:
            if str(it.get('item_type')) == '20':
                self.assertGreaterEqual(int(it['count']), 99_999)

        # 2) On runtime grant_item: bag at 5,995 slots + grant wanting 11 slots clamps incoming to 5 slots (total 6,000).
        p = _fresh_player('live')
        p.currencies['gil'] = 555
        for cid in currencies_99k[:59]:
            p.data['inventory']['items'].append({'item_type': 20, 'item_id': cid, 'count': 9_999_900})
        p.data['inventory']['items'].append({'item_type': 20, 'item_id': currencies_99k[59], 'count': 95 * 99_999})
        self.assertEqual(jp_compat._bag_total_slots(ps, p.data['inventory']['items']), 5995)

        cid_61 = currencies_99k[60]
        got = p.grant_item(20, cid_61, 1_000_000)
        self.assertEqual(got, 5 * 99_999)
        self.assertEqual(p.item_count(20, cid_61), 5 * 99_999)
        self.assertEqual(jp_compat._bag_total_slots(ps, p.data['inventory']['items']), 6000)

        # 3) At 6,000 slots, granting a new 62nd currency cannot push total past 6,000.
        cid_62 = currencies_99k[61]
        got2 = p.grant_item(20, cid_62, 500_000)
        self.assertEqual(got2, 0)
        self.assertEqual(p.item_count(20, cid_62), 0)
        self.assertEqual(jp_compat._bag_total_slots(ps, p.data['inventory']['items']), 6000)
        self.assertEqual(p.currencies['gil'], 555)

    def test_06_normalize_raid_coins_clamps_merged_overflow_and_dedupes(self):
        import tempfile
        # 1) Save load: common (8,000,000) + legacy (5,000,000) + DQXI legacy 106309500 (1,000,000) = 14,000,000
        #    -> must merge into ONE COMMON_RAID_COIN_ID row clamped at 9,999,900 (100 slots), 0 gil credited.
        raw = ps.default_state()
        raw['currencies']['gil'] = 888
        raw['inventory']['items'].extend([
            {'item_type': 20, 'item_id': jp_compat.COMMON_RAID_COIN_ID, 'count': 8_000_000},
            {'item_type': 20, 'item_id': 106301000, 'count': 5_000_000},
            {'item_type': 20, 'item_id': 106309500, 'count': 1_000_000},
        ])
        with tempfile.TemporaryDirectory() as td:
            save_path = os.path.join(td, 'player_state.json')
            with open(save_path, 'w', encoding='utf-8') as fh:
                json.dump(raw, fh)
            loaded = ps.PlayerState.load(save_path, mode='live')
        common_rows = [
            it for it in loaded.data['inventory']['items']
            if str(it.get('item_type')) == '20' and int(it.get('item_id')) == jp_compat.COMMON_RAID_COIN_ID
        ]
        self.assertEqual(len(common_rows), 1)
        self.assertEqual(int(common_rows[0]['count']), 9_999_900)
        self.assertEqual(loaded.item_count(20, 106301000), 0)
        self.assertEqual(loaded.item_count(20, 106309500), 0)
        self.assertEqual(loaded.currencies['gil'], 888)

        # 2) Duplicate COMMON_RAID_COIN_ID rows with 0 legacy coins must still deduplicate & clamp safely.
        p = _fresh_player('live')
        p.dirty = False
        p.data['inventory']['items'].extend([
            {'item_type': 20, 'item_id': jp_compat.COMMON_RAID_COIN_ID, 'count': 6_000_000},
            {'item_type': 20, 'item_id': jp_compat.COMMON_RAID_COIN_ID, 'count': 5_000_000},
        ])
        converted = jp_compat.normalize_raid_coins(p)
        self.assertEqual(converted, 0)
        self.assertTrue(p.dirty)
        common_rows2 = [
            it for it in p.data['inventory']['items']
            if str(it.get('item_type')) == '20' and int(it.get('item_id')) == jp_compat.COMMON_RAID_COIN_ID
        ]
        self.assertEqual(len(common_rows2), 1)
        self.assertEqual(int(common_rows2[0]['count']), 9_999_900)

    def test_07_duplicate_item_rows_dedupe_and_mst_dir_cache_consistency(self):
        import tempfile
        id_9k, price_9k = self._find_item('999', True)

        # 1) Duplicate item_rows in _normalise: summed into one row before cap/autosell.
        raw = ps.default_state()
        raw['currencies']['gil'] = 100
        raw['inventory']['items'].extend([
            {'item_type': 20, 'item_id': jp_compat.COMMON_RAID_COIN_ID, 'count': 6_000_000},
            {'item_type': 20, 'item_id': jp_compat.COMMON_RAID_COIN_ID, 'count': 6_000_000},
            {'item_type': 20, 'item_id': id_9k, 'count': 6000},
            {'item_type': 20, 'item_id': id_9k, 'count': 6000},
        ])
        norm = ps._normalise(raw)
        items_norm = norm['inventory']['items']
        raid_rows = [it for it in items_norm if str(it.get('item_type')) == '20' and int(it.get('item_id')) == jp_compat.COMMON_RAID_COIN_ID]
        mat_rows = [it for it in items_norm if str(it.get('item_type')) == '20' and int(it.get('item_id')) == id_9k]
        self.assertEqual(len(raid_rows), 1)
        self.assertEqual(int(raid_rows[0]['count']), 9_999_900)
        self.assertEqual(len(mat_rows), 1)
        self.assertEqual(int(mat_rows[0]['count']), 9999)
        self.assertEqual(norm['currencies']['gil'], 100 + (12000 - 9999) * price_9k)

        # 2) Duplicate item_rows during grant_item: merges duplicates first so before isn't undercounted.
        p = _fresh_player('live')
        p.currencies['gil'] = 200
        p.data['inventory']['items'].extend([
            {'item_type': 20, 'item_id': id_9k, 'count': 6000},
            {'item_type': 20, 'item_id': id_9k, 'count': 6000},
            {'item_type': 20, 'item_id': jp_compat.COMMON_RAID_COIN_ID, 'count': 5_000_000},
            {'item_type': 20, 'item_id': jp_compat.COMMON_RAID_COIN_ID, 'count': 5_000_000},
        ])
        p.grant_item(20, id_9k, 5)
        mat_rows2 = [it for it in p.data['inventory']['items'] if str(it.get('item_type')) == '20' and int(it.get('item_id')) == id_9k]
        self.assertEqual(len(mat_rows2), 1)
        self.assertEqual(int(mat_rows2[0]['count']), 9999)
        self.assertEqual(p.currencies['gil'], 200 + (12005 - 9999) * price_9k)

        p.grant_item(20, jp_compat.COMMON_RAID_COIN_ID, 100)
        raid_rows2 = [it for it in p.data['inventory']['items'] if str(it.get('item_type')) == '20' and int(it.get('item_id')) == jp_compat.COMMON_RAID_COIN_ID]
        self.assertEqual(len(raid_rows2), 1)
        self.assertEqual(int(raid_rows2[0]['count']), 9_999_900)

        # 3) Switching ps.MST_DIR without clearing ps._TABLES must reflect the new MST_DIR immediately
        #    (and refresh again when an NDJSON file's mtime/size changes).
        orig_mst_dir = ps.MST_DIR
        self.assertTrue(jp_compat._is_exchange_or_currency_item(ps, 235006500))
        try:
            with tempfile.TemporaryDirectory() as td:
                medal_p = pathlib.Path(td) / 'F_MEDAL_EXCHANGE_MST.ndjson'
                ticket_p = pathlib.Path(td) / 'F_TICKET_MST.ndjson'
                item_p = pathlib.Path(td) / 'F_ITEM_MST.ndjson'
                medal_p.write_text(json.dumps({'S21FT3L8': '1', 'ak2dhKm3': '987654321'}) + '\n', encoding='utf-8')
                ticket_p.write_text(json.dumps({'zJ1A6HXm': '1', '89EvGKHx': '20', 'tL6G9egd': '987654322'}) + '\n', encoding='utf-8')
                item_p.write_text(
                    json.dumps({'tL6G9egd': '987654321', '9J6uRe8f': '999', 'bz6RS3pI': '100'}) + '\n'
                    + json.dumps({'tL6G9egd': '987654323', '9J6uRe8f': '999', 'bz6RS3pI': '50'}) + '\n',
                    encoding='utf-8',
                )
                ps.MST_DIR = td
                # Stale ps._TABLES still holds JP_MST, yet direct streaming sees the temp dir cleanly.
                self.assertTrue(jp_compat._is_exchange_or_currency_item(ps, 987654321))
                self.assertTrue(jp_compat._is_exchange_or_currency_item(ps, 987654322))
                self.assertFalse(jp_compat._is_exchange_or_currency_item(ps, 987654323))
                self.assertFalse(jp_compat._is_exchange_or_currency_item(ps, 235006500))
                self.assertEqual(jp_compat._exchange_currency_max_cap(ps, 987654321), 999_900)
                self.assertEqual(jp_compat._item_stack_cap_and_price(ps, 987654323), (9999, 50))

                # Updating F_MEDAL_EXCHANGE_MST.ndjson in-place invalidates cache via (mtime_ns, size).
                medal_p.write_text(
                    json.dumps({'S21FT3L8': '1', 'ak2dhKm3': '987654321'}) + '\n'
                    + json.dumps({'S21FT3L8': '2', 'ak2dhKm3': '987654324'}) + '\n',
                    encoding='utf-8',
                )
                self.assertTrue(jp_compat._is_exchange_or_currency_item(ps, 987654324))
        finally:
            ps.MST_DIR = orig_mst_dir
        self.assertTrue(jp_compat._is_exchange_or_currency_item(ps, 235006500))
        self.assertFalse(jp_compat._is_exchange_or_currency_item(ps, 987654321))


class GlEquipCustomOffsetTests(unittest.TestCase):
    GL_KAITO_TMR = '1100000602'
    GL_ELENA_TMR = '1100000171'
    GL_MIN_EQUIP = '1100000022'
    GL_MAX_EQUIP = '1100000838'

    def _with_gl_equips(self):
        """Inject synthetic GL F_EQUIP_ITEM_MST rows into ps table cache and return a restore callback."""
        tbl = ps._load_ndjson('F_EQUIP_ITEM_MST.ndjson', 'J1YX9kmM')
        sample_row = next(iter(tbl.values()))
        added = []
        for gid in (self.GL_MIN_EQUIP, self.GL_ELENA_TMR, self.GL_KAITO_TMR, self.GL_MAX_EQUIP):
            if gid not in tbl:
                row = dict(sample_row)
                row['J1YX9kmM'] = gid
                tbl[gid] = row
                added.append(gid)

        def _restore():
            for gid in added:
                tbl.pop(gid, None)

        return _restore

    def test_01_custom_offset_is_gl9_1520m_and_gl_equip_not_treated_as_custom(self):
        import jp_equip_grow as eg
        import jp_login_bonus as jlb

        self.assertEqual(eg.CUSTOM_OFFSET, 1_520_000_000)
        for gid in (self.GL_MIN_EQUIP, self.GL_ELENA_TMR, self.GL_KAITO_TMR, self.GL_MAX_EQUIP):
            self.assertFalse(eg._is_custom_id(gid), f'GL equip {gid} must not be custom')
            self.assertFalse(eg._is_legacy_custom_id(gid), f'GL equip {gid} must not be legacy custom')
        self.assertTrue(eg._is_custom_id(1_520_000_000))
        self.assertTrue(eg._is_custom_id('1520000001'))
        self.assertFalse(eg._is_custom_id('1000000001'))
        self.assertTrue(eg._is_legacy_custom_id('1000000001'))

        restore = self._with_gl_equips()
        try:
            p = _fresh_player('live')
            p.grant_equipment(int(self.GL_KAITO_TMR), 1)
            p.grant_equipment(int(self.GL_ELENA_TMR), 1)
            st = eg.eg_state(p)
            cid = str(eg.CUSTOM_OFFSET + 1)
            st['custom'][cid] = {'base_item_id': self.GL_KAITO_TMR, 'ex_learn': '24:100070'}
            p.data['roster'][0]['equipment']['1'] = cid

            grp = p.groups()
            wire_ids = {r['J1YX9kmM'] for r in grp.get('MBPCGT84', [])}
            self.assertIn(self.GL_KAITO_TMR, wire_ids)
            self.assertIn(self.GL_ELENA_TMR, wire_ids)
            self.assertNotIn(cid, wire_ids)
            self.assertIn(cid, {r['XjLm3Y0r'] for r in grp.get('uRZxw78i', [])})

            lb_grp = jlb._credit_groups(p, {21})
            lb_wire_ids = {r['J1YX9kmM'] for r in lb_grp.get('MBPCGT84', [])}
            self.assertIn(self.GL_KAITO_TMR, lb_wire_ids)
            self.assertIn(self.GL_ELENA_TMR, lb_wire_ids)
            self.assertNotIn(cid, lb_wire_ids)
        finally:
            restore()

    def test_02_gl_equipment_can_be_enhanced_in_item_world_receiving_1520m_custom_id(self):
        import exvius_actions as ea
        import jp_equip_grow as eg

        restore = self._with_gl_equips()
        try:
            p = _fresh_player('live')
            p.grant_equipment(int(self.GL_KAITO_TMR), 1)
            p.grant_equipment(int(self.GL_ELENA_TMR), 1)

            res = ea.HANDLERS['BSq28mwY'](
                {},
                {'jQsE54Iz': [{'qo3PECw6': '7860101', 'J1YX9kmM': self.GL_KAITO_TMR}]},
            )
            self.assertNotIn('bCf65yoK', res, f'Item World refused GL equip: {res.get("bCf65yoK")}')
            st = eg.eg_state(p)
            run = st.get('run')
            self.assertIsInstance(run, dict)
            new_cid = int(run['custom_id'])
            self.assertGreaterEqual(new_cid, 1_520_000_001)
            self.assertEqual(str(run['base_item_id']), self.GL_KAITO_TMR)
            self.assertIn(str(new_cid), st['custom'])
            self.assertEqual(st['custom'][str(new_cid)]['base_item_id'], self.GL_KAITO_TMR)
            self.assertIn(str(new_cid), {r['XjLm3Y0r'] for r in res.get('uRZxw78i', [])})
            wire_ids = {r['J1YX9kmM'] for r in res.get('MBPCGT84', [])}
            self.assertIn(self.GL_ELENA_TMR, wire_ids)
            self.assertNotIn(str(new_cid), wire_ids)
        finally:
            restore()

    def test_03_legacy_custom_equip_migration_comprehensive_and_idempotent(self):
        import jp_equip_grow as eg

        restore = self._with_gl_equips()
        try:
            base_jp_id = str(_pick_known_ids()[21])
            legacy_cid_s = '1000000001'
            migrated_cid_s = '1520000001'
            legacy_cid_i = 1_000_000_001
            migrated_cid_i = 1_520_000_001

            raw = ps.default_state()
            uid = str(raw['roster'][0]['instance_id'])
            raw['exvius_equip_grow'] = {
                'selected': legacy_cid_s,
                'custom_seq': 0,
                'custom': {
                    legacy_cid_s: {
                        'base_item_id': base_jp_id,
                        'ex_learn': '24:100070',
                        'before_ex_learn': '',
                    }
                },
                'run': {
                    'dungeon_id': '78601',
                    'next_floor': 2,
                    'max_floor': 10,
                    'phase': 'floor',
                    'custom_id': legacy_cid_i,
                    'base_item_id': base_jp_id,
                    'ex_learn': '24:100070',
                    'before_ex_learn': '',
                },
                'points': 150,
                'potions_granted': True,
                'claimed_rewards': [],
            }
            raw['roster'][0]['equipment'] = {'1': legacy_cid_s, '2': self.GL_KAITO_TMR}
            raw['roster'][0]['shift_equipment'] = {'1': legacy_cid_s, '2': self.GL_ELENA_TMR}
            raw['party']['deck_equips'] = {
                '0': {
                    uid: {
                        'equipment': {'1': legacy_cid_s, '2': self.GL_MIN_EQUIP},
                        'shift_equipment': {'1': legacy_cid_s, '2': self.GL_MAX_EQUIP},
                    }
                }
            }
            raw['party'].setdefault('special', {})['4'] = {
                'decks': copy.deepcopy(raw['party']['decks']),
                'active_deck': 0,
                'deck_equips': {
                    '0': {uid: {'equipment': {'1': legacy_cid_s, '2': self.GL_KAITO_TMR}}}
                },
            }
            raw['exvius_party_register'] = {
                'slots': {
                    '1:0': {
                        '93Y6evuT': f'{uid}:1-{legacy_cid_s}@2-{self.GL_KAITO_TMR}|1-{legacy_cid_s}@2-{self.GL_ELENA_TMR}',
                        'Na7YM2v4': legacy_cid_s,
                        'loadouts': {
                            uid: {
                                'equipment': {'1': legacy_cid_s, '2': self.GL_KAITO_TMR},
                                'shift_equipment': {'1': legacy_cid_s, '2': self.GL_ELENA_TMR},
                            }
                        },
                    }
                }
            }
            raw['inventory']['equipment'] = [
                {'item_id': legacy_cid_i, 'count': 1},
                {'item_id': int(self.GL_MIN_EQUIP), 'count': 1},
                {'item_id': int(self.GL_ELENA_TMR), 'count': 1},
                {'item_id': int(self.GL_KAITO_TMR), 'count': 1},
                {'item_id': int(self.GL_MAX_EQUIP), 'count': 1},
            ]
            raw['equip_items'] = [
                {'item_id': legacy_cid_i, 'count': 1},
                {'item_id': int(self.GL_KAITO_TMR), 'count': 1},
            ]
            raw['inventory_favourites'] = {
                'K8pR0Fvb': {legacy_cid_s: '1', self.GL_KAITO_TMR: '2'},
            }
            raw['favourites'] = {
                'equipment': {legacy_cid_s: '1', self.GL_ELENA_TMR: '1'},
            }

            norm = ps._normalise(raw)

            # 1) exvius_equip_grow migrated cleanly + custom_seq bumped
            eg_out = norm['exvius_equip_grow']
            self.assertNotIn(legacy_cid_s, eg_out['custom'])
            self.assertIn(migrated_cid_s, eg_out['custom'])
            self.assertEqual(eg_out['custom'][migrated_cid_s]['base_item_id'], base_jp_id)
            self.assertEqual(eg_out['run']['custom_id'], migrated_cid_i)
            self.assertIsInstance(eg_out['run']['custom_id'], int)
            self.assertEqual(eg_out['selected'], migrated_cid_s)
            self.assertGreaterEqual(eg_out['custom_seq'], 1)

            # 2) Unit equip slots across roster, party, special party, party_register (both loadouts & 93Y6evuT)
            self.assertEqual(norm['roster'][0]['equipment'], {'1': migrated_cid_s, '2': self.GL_KAITO_TMR})
            self.assertEqual(norm['roster'][0]['shift_equipment'], {'1': migrated_cid_s, '2': self.GL_ELENA_TMR})
            self.assertEqual(
                norm['party']['deck_equips']['0'][uid]['equipment'],
                {'1': migrated_cid_s, '2': self.GL_MIN_EQUIP},
            )
            self.assertEqual(
                norm['party']['deck_equips']['0'][uid]['shift_equipment'],
                {'1': migrated_cid_s, '2': self.GL_MAX_EQUIP},
            )
            self.assertEqual(
                norm['party']['special']['4']['deck_equips']['0'][uid]['equipment'],
                {'1': migrated_cid_s, '2': self.GL_KAITO_TMR},
            )
            slot_rec = norm['exvius_party_register']['slots']['1:0']
            self.assertEqual(
                slot_rec['93Y6evuT'],
                f'{uid}:1-{migrated_cid_s}@2-{self.GL_KAITO_TMR}|1-{migrated_cid_s}@2-{self.GL_ELENA_TMR}',
            )
            self.assertEqual(slot_rec['Na7YM2v4'], migrated_cid_s)
            self.assertEqual(
                slot_rec['loadouts'][uid]['equipment'],
                {'1': migrated_cid_s, '2': self.GL_KAITO_TMR},
            )

            # 3) inventory/equip_items & favourites migrated without touching GL equipment
            inv_ids = [r['item_id'] for r in norm['inventory']['equipment']]
            self.assertEqual(
                inv_ids,
                [
                    migrated_cid_i,
                    int(self.GL_MIN_EQUIP),
                    int(self.GL_ELENA_TMR),
                    int(self.GL_KAITO_TMR),
                    int(self.GL_MAX_EQUIP),
                ],
            )
            self.assertEqual(
                [r['item_id'] for r in norm['equip_items']],
                [migrated_cid_i, int(self.GL_KAITO_TMR)],
            )
            self.assertEqual(
                norm['inventory_favourites']['K8pR0Fvb'],
                {migrated_cid_s: '1', self.GL_KAITO_TMR: '2'},
            )
            self.assertEqual(
                norm['favourites']['equipment'],
                {migrated_cid_s: '1', self.GL_ELENA_TMR: '1'},
            )
            self.assertEqual(ps.state_coherence_issues(norm), [])

            # 4) Strict idempotence on repeated migration / _normalise
            snapshot = copy.deepcopy(norm)
            self.assertEqual(eg.migrate_legacy_custom_ids(norm), 0)
            ps._normalise(norm)
            self.assertEqual(norm, snapshot)
        finally:
            restore()

    def test_04_legacy_migration_collision_remap_dict_merge_bare_bag_and_frozen_install(self):
        import jp_equip_grow as eg

        base_jp_id = str(_pick_known_ids()[21])
        raw = ps.default_state()
        uid = str(raw['roster'][0]['instance_id'])
        # Existing 1520000001 & 1520000005 collide with legacy 1000000001 (+520M = 1520000001).
        # Next free ID must be >= max(existing >= CUSTOM_OFFSET) + 1 = 1520000006.
        raw['exvius_equip_grow'] = {
            'selected': '1000000001',
            'custom_seq': 5,
            'custom': {
                '1520000001': {'base_item_id': base_jp_id, 'ex_learn': '24:100090', 'before_ex_learn': ''},
                '1520000005': {'base_item_id': base_jp_id, 'ex_learn': '24:100080', 'before_ex_learn': ''},
                '1000000001': {'base_item_id': base_jp_id, 'ex_learn': '24:100070', 'before_ex_learn': ''},
            },
            'run': {
                'dungeon_id': '78601',
                'next_floor': 2,
                'max_floor': 10,
                'phase': 'floor',
                'custom_id': 1_000_000_001,
                'base_item_id': base_jp_id,
                'ex_learn': '24:100070',
                'before_ex_learn': '',
            },
            'points': 0,
            'potions_granted': True,
            'claimed_rewards': [],
        }
        raw['roster'][0]['equipment'] = {'1': '1000000001', '2': '1520000001'}
        raw['exvius_party_register'] = {
            'slots': {
                '1:0': {
                    '93Y6evuT': f'{uid}:1-1000000001@2-1520000001',
                    'Na7YM2v4': '1000000001',
                    'loadouts': {uid: {'equipment': {'1': '1000000001'}}},
                }
            }
        }
        # inventory.equipment with dict rows AND bare int/str elements.
        raw['inventory']['equipment'] = [
            {'item_id': 1_000_000_001, 'count': 1},
            1_000_000_001,
            '1000000002',
        ]
        # equip_items dict with mixed int/str keys and colliding quantities.
        raw['equip_items'] = {1_000_000_002: 2, 1_520_000_002: 3, 1_100_000_602: 1}
        raw['inventory_favourites'] = {'K8pR0Fvb': {'1000000001': '1', '1520000001': '1'}}

        changed = eg.migrate_legacy_custom_ids(raw)
        self.assertGreater(changed, 0)

        eg_out = raw['exvius_equip_grow']
        self.assertNotIn('1000000001', eg_out['custom'])
        self.assertEqual(eg_out['custom']['1520000001']['ex_learn'], '24:100090')
        self.assertEqual(eg_out['custom']['1520000005']['ex_learn'], '24:100080')
        self.assertEqual(eg_out['custom']['1520000006']['ex_learn'], '24:100070')
        self.assertEqual(eg_out['custom_seq'], 6)
        self.assertEqual(eg_out['selected'], '1520000006')
        self.assertEqual(eg_out['run']['custom_id'], 1_520_000_006)
        self.assertEqual(raw['roster'][0]['equipment'], {'1': '1520000006', '2': '1520000001'})
        slot = raw['exvius_party_register']['slots']['1:0']
        self.assertEqual(slot['93Y6evuT'], f'{uid}:1-1520000006@2-1520000001')
        self.assertEqual(slot['Na7YM2v4'], '1520000006')
        self.assertEqual(slot['loadouts'][uid]['equipment'], {'1': '1520000006'})
        self.assertEqual(
            raw['inventory']['equipment'],
            [{'item_id': 1_520_000_006, 'count': 1}, 1_520_000_006, '1520000002'],
        )
        self.assertEqual(
            raw['equip_items'],
            {'1520000002': 5, '1100000602': 1},
        )
        self.assertEqual(
            raw['inventory_favourites']['K8pR0Fvb'],
            {'1520000006': '1', '1520000001': '1'},
        )
        # Bool values in _remap_id_keyed_dict must not be added as ints.
        bool_fav = {1_000_000_001: True, '1520000001': True}
        eg._remap_id_keyed_dict(bool_fav)
        self.assertIs(bool_fav['1520000001'], True)

        # install() must migrate an already-loaded frozen player in memory without setting dirty=True.
        frozen_raw = ps.default_state()
        frozen_raw['exvius_equip_grow'] = {
            'selected': '',
            'custom_seq': 1,
            'custom': {
                '1000000001': {'base_item_id': base_jp_id, 'ex_learn': '24:100070', 'before_ex_learn': ''},
            },
            'run': None,
            'points': 0,
            'potions_granted': True,
            'claimed_rewards': [],
        }
        frozen_player = ps.PlayerState(frozen_raw, mode='frozen')
        frozen_player.dirty = False
        fs.State.player = frozen_player
        eg.install(cs)
        self.assertFalse(frozen_player.dirty)
        self.assertNotIn('1000000001', frozen_player.data['exvius_equip_grow']['custom'])
        self.assertIn('1520000001', frozen_player.data['exvius_equip_grow']['custom'])
        grp = frozen_player.groups()
        self.assertEqual({r['XjLm3Y0r'] for r in grp.get('uRZxw78i', [])}, {'1520000001'})

    def test_05_inspect_custom_state_gl_base_guard_unloaded_vs_loaded(self):
        import jp_equip_grow as eg

        # Verify JP master table currently has no GL equipment loaded.
        equips = eg._equip_table(ps)
        self.assertFalse(any(eg._is_gl_equip_id(k) for k in equips))

        # 1) Before GL data pack is loaded: GL-range base_item_id is preserved; non-GL unknown is still rejected.
        raw_unloaded = ps.default_state()
        raw_unloaded['exvius_equip_grow'] = {
            'selected': '',
            'custom_seq': 2,
            'custom': {
                '1520000001': {'base_item_id': self.GL_KAITO_TMR, 'ex_learn': '24:100070', 'before_ex_learn': ''},
                '1520000002': {'base_item_id': '999999999', 'ex_learn': '24:100070', 'before_ex_learn': ''},
            },
            'run': None,
            'points': 0,
            'potions_granted': True,
            'claimed_rewards': [],
        }
        raw_unloaded['roster'][0]['equipment'] = {'1': '1520000001', '2': '1520000002'}

        valid_u, bad_u, issues_u = eg._inspect_custom_state(ps, raw_unloaded)
        self.assertIn('1520000001', valid_u)
        self.assertNotIn('1520000001', bad_u)
        self.assertIn('1520000002', bad_u)
        self.assertTrue(any('999999999' in m for m in issues_u))

        norm_u = ps._normalise(copy.deepcopy(raw_unloaded))
        self.assertIn('1520000001', norm_u['exvius_equip_grow']['custom'])
        self.assertNotIn('1520000002', norm_u['exvius_equip_grow']['custom'])
        self.assertEqual(norm_u['roster'][0]['equipment']['1'], '1520000001')
        self.assertEqual(norm_u['roster'][0]['equipment']['2'], '0')

        # 2) Once GL equipment IS loaded in equips: valid GL base passes, missing GL-range base is rejected.
        restore = self._with_gl_equips()
        try:
            raw_loaded = ps.default_state()
            raw_loaded['exvius_equip_grow'] = {
                'selected': '',
                'custom_seq': 2,
                'custom': {
                    '1520000001': {'base_item_id': self.GL_KAITO_TMR, 'ex_learn': '24:100070', 'before_ex_learn': ''},
                    '1520000002': {'base_item_id': '1199999999', 'ex_learn': '24:100070', 'before_ex_learn': ''},
                },
                'run': None,
                'points': 0,
                'potions_granted': True,
                'claimed_rewards': [],
            }
            valid_l, bad_l, issues_l = eg._inspect_custom_state(ps, raw_loaded)
            self.assertIn('1520000001', valid_l)
            self.assertNotIn('1520000001', bad_l)
            self.assertIn('1520000002', bad_l)
            self.assertTrue(any('1199999999' in m for m in issues_l))

            norm_l = ps._normalise(copy.deepcopy(raw_loaded))
            self.assertIn('1520000001', norm_l['exvius_equip_grow']['custom'])
            self.assertNotIn('1520000002', norm_l['exvius_equip_grow']['custom'])
        finally:
            restore()


class MstKoPatchIndexFixTests(unittest.TestCase):
    """Verify surgical .i invalidation, CRLF/LF & updated-pack acceptance, and fast stamp caching."""

    @staticmethod
    def _main_root() -> pathlib.Path:
        import subprocess
        common = subprocess.check_output(
            ['git', 'rev-parse', '--git-common-dir'], cwd=str(REPO), text=True
        ).strip()
        p = pathlib.Path(common)
        if not p.is_absolute():
            p = (REPO / p).resolve()
        return p.parent

    @staticmethod
    def _make_aes_line(token: str, obj: dict) -> str:
        import base64
        from cryptography.hazmat.primitives.ciphers import Cipher, algorithms, modes
        import jp_korean
        raw_key = jp_korean._DAT_KEYS[token].encode('utf-8')[:16]
        key = raw_key + b'\x00' * (16 - len(raw_key))
        data = json.dumps(obj, ensure_ascii=False, separators=(',', ':')).encode('utf-8')
        pad = 16 - (len(data) % 16)
        enc = Cipher(algorithms.AES(key), modes.CBC(jp_korean._DAT_IV)).encryptor()
        return base64.b64encode(enc.update(data + bytes([pad]) * pad) + enc.finalize()).decode('ascii')

    def _populate_20_files(self, native_files: pathlib.Path, patch_doc: dict, overrides: dict[str, bytes]):
        main_root = self._main_root()
        ko_dir = main_root / 'build' / 'out' / 'ko_names' / 'mst_ko'
        for bname, spec in patch_doc['files'].items():
            if bname in overrides:
                (native_files / bname).write_bytes(overrides[bname])
            else:
                raw = (ko_dir / bname).read_bytes()
                lines = raw.decode('ascii').splitlines()
                for idx_s, nl in spec['lines'].items():
                    lines[int(idx_s)] = nl
                eol = spec['eol']
                (native_files / bname).write_bytes((eol.join(lines) + eol).encode('ascii'))

    def test_01_unpatched_jp_ver797_patched_and_only_its_index_unlinked(self):
        import hashlib
        import io
        import tempfile
        import types
        import zipfile
        from contextlib import redirect_stdout
        import jp_korean

        patch_doc = json.loads((OVERLAY_DIR / 'jp_mst_ko_patch.json').read_text(encoding='utf-8'))
        spec797 = patch_doc['files']['Ver797_i7STtbw8.dat']
        main_root = self._main_root()
        with zipfile.ZipFile(main_root / 'build/out/release/v0.1.0/jpkr-data-011.zip') as zf:
            unpatched_797 = zf.read('res/mst/Ver797_i7STtbw8.dat')
        self.assertNotEqual(hashlib.sha256(unpatched_797).hexdigest(), spec797['sha256'])

        with tempfile.TemporaryDirectory() as tmp:
            native_files = pathlib.Path(tmp) / 'files'
            state_dir = native_files / 'exvius' / 'state'
            state_dir.mkdir(parents=True)
            self._populate_20_files(native_files, patch_doc, {'Ver797_i7STtbw8.dat': unpatched_797})

            idx_797 = native_files / 'i7STtbw8.i'
            idx_797_stem = native_files / 'Ver797_i7STtbw8.i'
            idx_unit = native_files / 'SsidX62G.i'
            idx_other = native_files / 'LM1APs6u.i'
            for p in (idx_797, idx_797_stem, idx_unit, idx_other):
                p.write_bytes(b'idx-data')

            srv = types.SimpleNamespace(st=types.SimpleNamespace(STATE_FILE=str(state_dir / 'campaign.json')))
            buf = io.StringIO()
            with redirect_stdout(buf):
                jp_korean.apply_mst_ko_patch(srv)

            self.assertEqual(
                hashlib.sha256((native_files / 'Ver797_i7STtbw8.dat').read_bytes()).hexdigest(),
                spec797['sha256'],
            )
            self.assertFalse(idx_797.exists())
            self.assertFalse(idx_797_stem.exists())
            self.assertTrue(idx_unit.exists(), 'unrelated SsidX62G.i must NOT be deleted')
            self.assertTrue(idx_other.exists(), 'unrelated LM1APs6u.i must NOT be deleted')
            self.assertIn('applied=1', buf.getvalue())
            self.assertIn(f"verified={len(patch_doc['files'])}/{len(patch_doc['files'])}", buf.getvalue())
            stamp = native_files / 'exvius' / 'mst_ko_patch.stamp'
            self.assertTrue(stamp.is_file())

    def test_02_lf_and_updated_ver797_plus_extended_unit_preserves_all_indexes_and_fast_stamps(self):
        import hashlib
        import io
        import tempfile
        import time
        import types
        from contextlib import redirect_stdout
        import jp_korean

        patch_doc = json.loads((OVERLAY_DIR / 'jp_mst_ko_patch.json').read_text(encoding='utf-8'))
        spec797 = patch_doc['files']['Ver797_i7STtbw8.dat']
        main_root = self._main_root()
        ko_797 = (main_root / 'build/out/ko_names/mst_ko/Ver797_i7STtbw8.dat').read_bytes()
        ext_unit = (REPO / 'build/out/v020_gl_port/mst/Ver1355_SsidX62G.dat').read_bytes()

        # 2a) LF-reencoded Ver797_i7STtbw8.dat (content identical to spec, LF instead of CRLF)
        lf_797 = b'\n'.join(ko_797.splitlines()) + b'\n'
        self.assertNotEqual(hashlib.sha256(lf_797).hexdigest(), spec797['sha256'])

        # 2b) Same-line-count updated data-pack Ver797_i7STtbw8.dat (valid AES+JSON with extra translated line, LF)
        upd_lines = ko_797.decode('ascii').splitlines()
        upd_lines[908] = self._make_aes_line('i7STtbw8', {'V2mCH5UR': '1220150301', 'c1GnEF38': 'updated-ko-pack'})
        updated_797 = ('\n'.join(upd_lines) + '\n').encode('ascii')

        for label, ver797_bytes, expect_ext in (
            ('lf_exact', lf_797, 1),
            ('updated_pack', updated_797, 2),
        ):
            with self.subTest(case=label), tempfile.TemporaryDirectory() as tmp:
                native_files = pathlib.Path(tmp) / 'files'
                state_dir = native_files / 'exvius' / 'state'
                state_dir.mkdir(parents=True)
                self._populate_20_files(
                    native_files,
                    patch_doc,
                    {
                        'Ver797_i7STtbw8.dat': ver797_bytes,
                        'Ver1355_SsidX62G.dat': ext_unit,
                    },
                )
                idx_files = [
                    native_files / 'i7STtbw8.i',
                    native_files / 'SsidX62G.i',
                    native_files / 'TK61DudV.i',
                    native_files / 'LM1APs6u.i',
                ]
                for p in idx_files:
                    p.write_bytes(b'valid-idx')

                srv = types.SimpleNamespace(st=types.SimpleNamespace(STATE_FILE=str(state_dir / 'campaign.json')))
                buf1 = io.StringIO()
                with redirect_stdout(buf1):
                    jp_korean.apply_mst_ko_patch(srv)

                out1 = buf1.getvalue()
                self.assertIn('applied=0', out1)
                self.assertIn('changed=0', out1)
                self.assertIn(f"verified={len(patch_doc['files'])}/{len(patch_doc['files'])}", out1)
                self.assertIn(f'extended={expect_ext}', out1)
                for p in idx_files:
                    self.assertTrue(p.exists(), f'{p.name} must NOT be deleted when changed=0')
                # Ver797 bytes must not be overwritten.
                self.assertEqual((native_files / 'Ver797_i7STtbw8.dat').read_bytes(), ver797_bytes)
                stamp = native_files / 'exvius' / 'mst_ko_patch.stamp'
                self.assertTrue(stamp.is_file())

                # 2nd call hits fast stamp return (prints nothing and stays fast)
                buf2 = io.StringIO()
                t0 = time.perf_counter()
                with redirect_stdout(buf2):
                    jp_korean.apply_mst_ko_patch(srv)
                elapsed_ms = (time.perf_counter() - t0) * 1000.0
                self.assertEqual(buf2.getvalue(), '', '2nd boot must hit fast stamp cache')
                self.assertLess(elapsed_ms, 200.0)
                for p in idx_files:
                    self.assertTrue(p.exists())

        # Corrupted same-line-count file MUST still be rejected as 'mismatch'
        with tempfile.TemporaryDirectory() as tmp:
            bad = pathlib.Path(tmp) / 'Ver797_i7STtbw8.dat'
            bad.write_bytes(b'NOT_AES_BASE64\n' * spec797['total_lines'])
            self.assertEqual(jp_korean._patch_one_dat(bad, spec797), 'mismatch')

    def test_03_external_pack_update_refreshes_stamp_and_preserves_indexes_when_unmodified(self):
        import io
        import tempfile
        import types
        from contextlib import redirect_stdout
        import jp_korean

        patch_doc = json.loads((OVERLAY_DIR / 'jp_mst_ko_patch.json').read_text(encoding='utf-8'))
        ext_unit = (REPO / 'build/out/v020_gl_port/mst/Ver1355_SsidX62G.dat').read_bytes()

        with tempfile.TemporaryDirectory() as tmp:
            native_files = pathlib.Path(tmp) / 'files'
            state_dir = native_files / 'exvius' / 'state'
            state_dir.mkdir(parents=True)
            self._populate_20_files(native_files, patch_doc, {'Ver1355_SsidX62G.dat': ext_unit})

            idx_unit = native_files / 'SsidX62G.i'
            idx_other = native_files / 'TK61DudV.i'
            idx_unit.write_bytes(b'fresh-unit-idx')
            idx_other.write_bytes(b'fresh-other-idx')

            srv = types.SimpleNamespace(st=types.SimpleNamespace(STATE_FILE=str(state_dir / 'campaign.json')))
            jp_korean.apply_mst_ko_patch(srv)
            stamp = native_files / 'exvius' / 'mst_ko_patch.stamp'
            stamp1 = stamp.read_text(encoding='utf-8').strip()
            self.assertTrue(idx_unit.exists() and idx_other.exists())

            # External pack replaces Ver1355_SsidX62G.dat (adds 1 valid AES row -> _files_sig changes)
            first_line = ext_unit.splitlines()[0]
            (native_files / 'Ver1355_SsidX62G.dat').write_bytes(ext_unit + first_line + b'\n')

            buf = io.StringIO()
            with redirect_stdout(buf):
                jp_korean.apply_mst_ko_patch(srv)
            out = buf.getvalue()
            self.assertIn('applied=0', out)
            self.assertIn('changed=0', out)
            self.assertIn(f"verified={len(patch_doc['files'])}/{len(patch_doc['files'])}", out)
            stamp2 = stamp.read_text(encoding='utf-8').strip()
            self.assertNotEqual(stamp2, stamp1)
            self.assertTrue(idx_unit.exists(), 'valid SsidX62G.i must stay when apply_mst_ko_patch made 0 writes')
            self.assertTrue(idx_other.exists(), 'valid TK61DudV.i must stay when apply_mst_ko_patch made 0 writes')

            # Subsequent call hits the refreshed stamp immediately
            buf2 = io.StringIO()
            with redirect_stdout(buf2):
                jp_korean.apply_mst_ko_patch(srv)
            self.assertEqual(buf2.getvalue(), '')

    def test_04_non_korean_same_line_count_mismatch_recovers_and_files_sig_head_tail(self):
        import hashlib
        import io
        import tempfile
        import types
        from contextlib import redirect_stdout
        import jp_korean

        patch_doc = json.loads((OVERLAY_DIR / 'jp_mst_ko_patch.json').read_text(encoding='utf-8'))
        spec797 = patch_doc['files']['Ver797_i7STtbw8.dat']
        main_root = self._main_root()
        ko_797 = (main_root / 'build/out/ko_names/mst_ko/Ver797_i7STtbw8.dat').read_bytes()
        ko_lines = ko_797.decode('ascii').splitlines()

        # (a) Same-line-count NON-Korean valid AES+JSON .dat (all lines valid JSON without Hangul)
        non_ko_line = self._make_aes_line('i7STtbw8', {'V2mCH5UR': '1000000001', 'c1GnEF38': 'English only text'})
        non_ko_797 = ('\n'.join([non_ko_line] * spec797['total_lines']) + '\n').encode('ascii')

        with tempfile.TemporaryDirectory() as tmp:
            native_files = pathlib.Path(tmp) / 'files'
            state_dir = native_files / 'exvius' / 'state'
            ffbe_mst_ko = native_files / 'ffbe' / 'mst_ko'
            state_dir.mkdir(parents=True)
            ffbe_mst_ko.mkdir(parents=True)

            self._populate_20_files(native_files, patch_doc, {'Ver797_i7STtbw8.dat': non_ko_797})
            # Valid Korean backup in ffbe/mst_ko
            (ffbe_mst_ko / 'Ver797_i7STtbw8.dat').write_bytes(ko_797)

            # Direct _patch_one_dat must return 'mismatch', NOT 'extended' or 'ko_superset'
            self.assertEqual(jp_korean._patch_one_dat(native_files / 'Ver797_i7STtbw8.dat', spec797), 'mismatch')

            srv = types.SimpleNamespace(st=types.SimpleNamespace(STATE_FILE=str(state_dir / 'campaign.json')))
            buf = io.StringIO()
            with redirect_stdout(buf):
                jp_korean.apply_mst_ko_patch(srv)

            # Recovered from ffbe_copy and ffbe_copy remained untouched
            self.assertEqual(
                hashlib.sha256((native_files / 'Ver797_i7STtbw8.dat').read_bytes()).hexdigest(),
                spec797['sha256'],
            )
            self.assertEqual(
                hashlib.sha256((ffbe_mst_ko / 'Ver797_i7STtbw8.dat').read_bytes()).hexdigest(),
                spec797['sha256'],
            )
            self.assertIn('applied=1', buf.getvalue())
            self.assertIn(f"verified={len(patch_doc['files'])}/{len(patch_doc['files'])}", buf.getvalue())

        # (b) Same-line-count Korean superset (including re-translated Hangul at spec['lines'] indices)
        sup_lines = list(ko_lines)
        first_spec_idx = sorted(int(k) for k in spec797['lines'])[0]
        sup_lines[first_spec_idx] = self._make_aes_line('i7STtbw8', {'V2mCH5UR': '1000000001', 'c1GnEF38': '재번역된 한국어 대사'})
        sup_lines[908] = self._make_aes_line('i7STtbw8', {'V2mCH5UR': '1220150301', 'c1GnEF38': '추가 번역'})
        sup_797 = ('\n'.join(sup_lines) + '\n').encode('ascii')

        with tempfile.TemporaryDirectory() as tmp:
            native_files = pathlib.Path(tmp) / 'files'
            state_dir = native_files / 'exvius' / 'state'
            ffbe_mst_ko = native_files / 'ffbe' / 'mst_ko'
            state_dir.mkdir(parents=True)
            ffbe_mst_ko.mkdir(parents=True)

            self._populate_20_files(native_files, patch_doc, {'Ver797_i7STtbw8.dat': sup_797})
            (ffbe_mst_ko / 'Ver797_i7STtbw8.dat').write_bytes(ko_797)
            idx_797 = native_files / 'i7STtbw8.i'
            idx_797.write_bytes(b'valid-idx')

            self.assertEqual(jp_korean._patch_one_dat(native_files / 'Ver797_i7STtbw8.dat', spec797), 'ko_superset')

            srv = types.SimpleNamespace(st=types.SimpleNamespace(STATE_FILE=str(state_dir / 'campaign.json')))
            buf = io.StringIO()
            with redirect_stdout(buf):
                jp_korean.apply_mst_ko_patch(srv)

            out = buf.getvalue()
            self.assertIn('applied=0', out)
            self.assertIn('changed=0', out)
            self.assertIn(f"verified={len(patch_doc['files'])}/{len(patch_doc['files'])}", out)
            self.assertTrue(idx_797.exists(), '0 .i files should be deleted for ko_superset')
            self.assertTrue((native_files / 'exvius' / 'mst_ko_patch.stamp').is_file())
            # Existing valid ffbe_copy must NOT be clobbered by same-line-count ko_superset
            self.assertEqual((ffbe_mst_ko / 'Ver797_i7STtbw8.dat').read_bytes(), ko_797)

        # (c) Same-size + same-mtime content modification invalidates _files_sig via 4KB head/tail hash
        with tempfile.TemporaryDirectory() as tmp:
            native_files = pathlib.Path(tmp) / 'files'
            native_files.mkdir(parents=True)
            self._populate_20_files(native_files, patch_doc, {})
            target = native_files / 'Ver797_i7STtbw8.dat'
            orig_bytes = target.read_bytes()
            st_before = target.stat()
            sig_before = jp_korean._files_sig(native_files, patch_doc['files'])

            # Flip 1 byte in head 4KB while preserving exact size and mtime_ns
            mutated_head = bytearray(orig_bytes)
            mutated_head[10] ^= 0x01
            target.write_bytes(bytes(mutated_head))
            os.utime(target, ns=(st_before.st_atime_ns, st_before.st_mtime_ns))
            st_head = target.stat()
            self.assertEqual(st_head.st_size, st_before.st_size)
            self.assertEqual(st_head.st_mtime_ns, st_before.st_mtime_ns)
            sig_head = jp_korean._files_sig(native_files, patch_doc['files'])
            self.assertNotEqual(sig_head, sig_before)

            # Flip 1 byte in tail 4KB while preserving exact size and mtime_ns
            mutated_tail = bytearray(orig_bytes)
            mutated_tail[-10] ^= 0x01
            target.write_bytes(bytes(mutated_tail))
            os.utime(target, ns=(st_before.st_atime_ns, st_before.st_mtime_ns))
            st_tail = target.stat()
            self.assertEqual(st_tail.st_size, st_before.st_size)
            self.assertEqual(st_tail.st_mtime_ns, st_before.st_mtime_ns)
            sig_tail = jp_korean._files_sig(native_files, patch_doc['files'])
            self.assertNotEqual(sig_tail, sig_before)
            self.assertNotEqual(sig_tail, sig_head)


if __name__ == '__main__':
    res = unittest.main(verbosity=2, exit=False)
    if not res.result.wasSuccessful():
        sys.exit(1)
    print('ALL V0.1.19 FIX TESTS PASSED')
