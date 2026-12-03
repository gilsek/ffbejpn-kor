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
        cid = '1000000001'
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

        # 2) 99999 stack with sell price > 0.
        id_99k, price_99k = self._find_item('99999', True)
        gil_before = p.currencies['gil']
        p.grant_item(20, id_99k, 100005)  # 6 overflow
        self.assertEqual(p.item_count(20, id_99k), 99999)
        self.assertEqual(p.currencies['gil'], gil_before + 6 * price_99k)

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


if __name__ == '__main__':
    res = unittest.main(verbosity=2, exit=False)
    if not res.result.wasSuccessful():
        sys.exit(1)
    print('ALL V0.1.19 FIX TESTS PASSED')
