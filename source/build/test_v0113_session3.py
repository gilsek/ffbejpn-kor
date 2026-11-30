"""Regression tests for v0.1.13 Session 3 fixes (units, equip-grow, gacha)."""
from __future__ import annotations

import copy
import json
import pathlib
import site
import sys
import types
import unittest

sys.path.append(site.getusersitepackages())

REPO = pathlib.Path(__file__).resolve().parent.parent
OVERLAY_DIR = REPO / 'build' / 'engine_overlay'
UPSTREAM_SERVER = pathlib.Path(r'C:\Users\USER\Documents\Projects\ffbe_offline_modfix\upstream\source\server')
JP_ENGINE = REPO / 'build' / 'out' / 'jp_offline' / 'engine'
JP_MST = JP_ENGINE / 'static' / 'mst_decoded'

sys.path[:0] = [str(OVERLAY_DIR), str(UPSTREAM_SERVER)]

import exvius_actions as ea  # noqa: E402
import exvius_actions_shops as eas  # noqa: E402
import ffbe_player as fp  # noqa: E402
import ffbe_state  # noqa: E402
import jp_equip_grow as eg  # noqa: E402
import jp_gacha  # noqa: E402
import jp_unit_fixes  # noqa: E402
import player_state as ps  # noqa: E402

ps.MST_DIR = str(JP_MST)
fp.MST_DIR = str(JP_MST)
fp.DATA_ROOT = str(JP_ENGINE)


def _fresh_player(mode: str = 'live') -> ps.PlayerState:
    data = ps.default_state()
    p = ps.PlayerState(data, mode=mode)
    ffbe_state.State.player = p
    return p


class Session3RegressionTests(unittest.TestCase):
    def test_inspect_custom_state_preserves_when_equip_table_empty(self):
        data = ps.default_state()
        cid = str(eg.CUSTOM_OFFSET + 1)
        data['exvius_equip_grow'] = {
            'custom': {cid: {'base_item_id': '301000100', 'ex_learn': '101,0,0'}},
            'run': {'custom_id': int(cid), 'base_item_id': '301000100', 'phase': 'floor'},
        }
        orig_table = eg._equip_table
        try:
            eg._equip_table = lambda _ps: {}
            valid, bad, issues = eg._inspect_custom_state(ps, data)
        finally:
            eg._equip_table = orig_table
        self.assertEqual(bad, [])
        self.assertIn(cid, valid)
        self.assertEqual(issues, [])

    def test_credit_point_rewards_ignores_foreign_event_id(self):
        p = _fresh_player()
        st = eg.eg_state(p)
        st['points'] = 999999999
        active_sid, *_ = eg.ensure_season(ps, p)
        foreign_sid = '99999' if active_sid != '99999' else '99998'
        before_claimed = list(st.get('claimed_rewards') or [])
        claimed = eg.credit_point_rewards(ps, p, event_id=foreign_sid)
        self.assertEqual(claimed, [])
        self.assertEqual(st.get('claimed_rewards'), before_claimed)
        self.assertEqual(st.get('season_id'), active_sid)

    def test_finish_run_frozen_noop_and_live_scrubs_roster(self):
        cid = str(eg.CUSTOM_OFFSET + 7)
        frozen_p = _fresh_player(mode='frozen')
        frozen_p.data['exvius_equip_grow'] = {
            'custom': {cid: {'base_item_id': '301000100', 'ex_learn': '', 'before_ex_learn': ''}},
            'run': {'custom_id': int(cid), 'base_item_id': '301000100', 'ex_learn': '', 'before_ex_learn': ''},
        }
        self.assertFalse(eg._finish_run(frozen_p, keep_before=False))
        self.assertIn(cid, frozen_p.data['exvius_equip_grow']['custom'])

        live_p = _fresh_player(mode='live')
        live_p.data['roster'][0].setdefault('equipment', {})['0'] = cid
        live_p.data['exvius_party_register'] = {
            'slots': {'s1': {'loadouts': {'u1': {'equipment': {'0': cid}}}}},
        }
        live_p.data['exvius_equip_grow'] = {
            'custom': {cid: {'base_item_id': '301000100', 'ex_learn': '', 'before_ex_learn': ''}},
            'run': {'custom_id': int(cid), 'base_item_id': '301000100', 'ex_learn': '', 'before_ex_learn': ''},
        }
        deleted = eg._finish_run(live_p, keep_before=False)
        self.assertTrue(deleted)
        self.assertEqual(live_p.data['roster'][0]['equipment']['0'], '0')
        self.assertEqual(live_p.data['exvius_party_register']['slots']['s1']['loadouts']['u1']['equipment']['0'], '0')

    def test_craft_exe_rejects_active_run_custom_equip(self):
        eg.install()
        p = _fresh_player(mode='live')
        cid = str(eg.CUSTOM_OFFSET + 9)
        p.data['exvius_equip_grow'] = {
            'custom': {cid: {'base_item_id': '301000100', 'ex_learn': '101,0,0'}},
            'run': {'custom_id': int(cid), 'base_item_id': '301000100', 'ex_learn': '', 'before_ex_learn': '', 'phase': 'floor'},
        }
        req = {
            'ayrzi0H4': [{'MpNE6gB5': '1', 'XjLm3Y0r': cid, '3EhUu8Xm': 1}],
        }
        eg.eg_state(p)
        before = copy.deepcopy(p.data['exvius_equip_grow'])
        out = eas.craft_exe({'spec': 1}, req)
        self.assertEqual(p.data['exvius_equip_grow'], before)
        self.assertNotIn('0T5wP98d', out if isinstance(out, dict) else {})

    def test_over_level_reset_rolls_back_on_grant_failure(self):
        jp_unit_fixes.install(None)
        p = _fresh_player(mode='live')
        units_mst = ps._load_ndjson('F_UNIT_MST.ndjson', '3HriTp6B')
        nv_mid = next(
            mid for mid, row in units_mst.items()
            if str(row.get('5Mgpv8hJ') or '') in ('1', '2')
        )
        reset_mid = next(
            mid for mid in units_mst
            if jp_unit_fixes._over_level_kind([mid], ps.unit_mst) == 'reset'
        )
        base = p.data['roster'][0]
        base['master_id'] = nv_mid
        base['limit_ex_lv'] = 2
        base_id = str(base['instance_id'])
        mat = copy.deepcopy(base)
        mat['instance_id'] = '999001'
        mat['master_id'] = reset_mid
        p.data['roster'].append(mat)
        before_data = copy.deepcopy(p.data)
        p.dirty = False

        calls = {'n': 0}
        orig_grant = p.grant_unit

        def flaky_grant(mid, *args, **kwargs):
            calls['n'] += 1
            if calls['n'] == 2:
                return None
            return orig_grant(mid, *args, **kwargs)

        p.grant_unit = flaky_grant
        spec = {'ok': True}
        plaintext = json.dumps({
            'f08du6EW': [{
                'og2GHy49': base_id,
                'WbGYcN17': '999001',
            }],
        })
        out = fp.serve_unit_mix(spec, plaintext)
        self.assertEqual(out, spec)
        self.assertEqual(p.data, before_data)
        self.assertFalse(p.dirty)

    def test_gacha_offer_does_not_bypass_extra_ticket_banner_gate(self):
        import capture_server as cs
        import jp_compat
        jp_compat.install(cs)
        p = _fresh_player(mode='live')
        # Pick an EXTRA_TICKETS entry with a restricted banner allow-list.
        restricted_tid = next(
            tid for tid, row in jp_gacha.EXTRA_TICKETS.items()
            if row[3] is not None
        )
        allowed = jp_gacha.EXTRA_TICKETS[restricted_tid][3]
        bad_bid = 99999999
        while bad_bid in allowed:
            bad_bid += 1
        out = p.roll_gacha({'id': str(bad_bid)}, repeats=1, ticket_id=str(restricted_tid), offer={'kind': 'dummy'})
        self.assertIsNone(out)


if __name__ == '__main__':
    unittest.main()
