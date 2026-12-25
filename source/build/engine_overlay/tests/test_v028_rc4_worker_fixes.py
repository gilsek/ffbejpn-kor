from __future__ import annotations

import importlib
import json
import os
import pathlib
import sys
import types
import unittest

ROOT = pathlib.Path(__file__).resolve().parents[3]
OVERLAY_DIR = ROOT / 'build' / 'engine_overlay'
UPSTREAM_SERVER = pathlib.Path(
    os.environ.get('EXVIUS_ENGINE_SERVER')
    or r'C:\Users\USER\Documents\Projects\ffbe_offline_modfix\upstream\source\server'
)
JP_ENGINE = ROOT / 'build' / 'out' / 'jp_offline' / 'engine'
JP_MST = JP_ENGINE / 'static' / 'mst_decoded'

os.environ['MST_DIR'] = str(JP_MST)
os.environ['TEXT_DIR'] = str(JP_ENGINE / 'static' / 'text_decoded')
if str(OVERLAY_DIR) not in sys.path:
    sys.path.insert(0, str(OVERLAY_DIR))
if str(UPSTREAM_SERVER) not in sys.path:
    sys.path.insert(0, str(UPSTREAM_SERVER))

import battle_content as bc  # noqa: E402
import capture_server as cs  # noqa: E402
import data_paths as dp  # noqa: E402
import exvius_repeat as er  # noqa: E402
import exvius_shop_catalogue as sc  # noqa: E402
import ffbe_battle as fb  # noqa: E402
import ffbe_player as fp  # noqa: E402
import ffbe_state as fs  # noqa: E402
import jp_compat  # noqa: E402
import jp_login_bonus as jlb  # noqa: E402
import player_state as ps  # noqa: E402
import ffbe_config as fc  # noqa: E402

dp.MST_DIR = str(JP_MST)
ps.MST_DIR = str(JP_MST)
fp.MST_DIR = str(JP_MST)
fp.DATA_ROOT = str(JP_ENGINE)
fc.CHALLENGE_MST = str(JP_MST / 'F_CHALLENGE_MST.ndjson')
fs.State.player = ps.PlayerState(ps.default_state(), mode='live')
jp_compat.install(cs)


def _fresh_player():
    p = ps.PlayerState(ps.default_state(), mode='live')
    fs.State.player = p
    fp.State.player = p
    return p


def _clear_req(mid, cleared=True):
    return json.dumps({
        'jQsE54Iz': [{'qo3PECw6': str(mid)}],
        '09HRWXDf': [{'Wdi3MAs2': '0', 'S4U09svH': '0'}],
        '2urzfX6d': [{'69ieJGhD': '1:1001:1' if cleared else ''}],
    })


class TestV028Rc4WorkerFixes(unittest.TestCase):
    def test_p1_6_dv_turn_score_free_turns(self):
        # Both runtime copies of the upstream engine stay byte-identical to
        # upstream; the free-turn scoring lives in the jp_parade_rewards overlay.
        import jp_parade_rewards
        jp_parade_rewards.install(cs)
        eam = importlib.import_module('exvius_actions_modes')
        self.assertTrue(getattr(eam._parade, '_jp_parade_rewards_wrapped', False))
        import event_archive
        orig_events = event_archive.events
        event_archive.events = lambda: []
        try:
            class _P:
                data = {'identity': {'user_id': '1'}}

            def archive_for(stage, turns):
                row = {'qo3PECw6': '1', 'U9iHsau3': '0', 'Z0EN6jSh': str(stage),
                       'uv60hgDW': '0', 'e3RBi8EF': '0'}
                return eam._parade_archive(_P(), row, {'turns': turns})

            for stage in range(1, 6):
                free_turns = max(3, 5 if stage >= 4 else 3)
                for turns in range(1, 8):
                    out = archive_for(stage, turns)
                    parts = [part.split(':') for part in out['wF5Ac6ey'].split(',')]
                    # 1) turn score points (part 4)
                    self.assertEqual(
                        int(parts[3][2]),
                        max(0, 10000 - max(0, turns - free_turns) * 1000),
                        f'stage={stage} turns={turns}')
                    # 2) raw displayed/stored turns preserved exactly
                    self.assertEqual(int(parts[3][3]), turns,
                                     f'stage={stage} turns={turns}')
                    # 3) total 7HSK9eBV == new base + sum of all part points
                    self.assertEqual(
                        int(out['7HSK9eBV']),
                        int(out['qf9S3TLg']) + sum(int(part[2]) for part in parts),
                        f'stage={stage} turns={turns}')

            # 3b) invalid turns (None / unparsable): turn-score recalculation
            # is skipped, so the original wF5Ac6ey (incl. its turn-points
            # field) is preserved and never overwritten with 10000 points.
            _wrapper = eam._parade_archive
            _orig_archive = None
            for _cell in (_wrapper.__closure__ or ()):
                _c = _cell.cell_contents
                if callable(_c) and _c is not _wrapper:
                    _orig_archive = _c
                    break
            self.assertIsNotNone(_orig_archive, 'orig _parade_archive not found in wrapper closure')
            for bad_turns in (None, 'bad'):
                row = {'qo3PECw6': '1', 'U9iHsau3': '0', 'Z0EN6jSh': '1',
                       'uv60hgDW': '0', 'e3RBi8EF': '0'}
                # Upstream orig_archive raises on int('bad'); the wrapper
                # sanitizes invalid turns to orig's default (1) for the orig
                # call, so the baseline original out is orig(turns=1).
                _baseline_turns = 1 if bad_turns == 'bad' else bad_turns
                orig_out = _orig_archive(_P(), dict(row), {'turns': _baseline_turns})
                out = archive_for(1, bad_turns)
                self.assertEqual(
                    out['wF5Ac6ey'], orig_out['wF5Ac6ey'],
                    f'turns={bad_turns!r}: invalid turns must preserve original wF5Ac6ey '
                    f"(got turn part {out['wF5Ac6ey'].split(',')[3]!r}, "
                    f"orig {orig_out['wF5Ac6ey'].split(',')[3]!r})")

            # 4) persisted last_archive/bests carry the corrected turn part.
            player = _fresh_player()
            missions = [m for m in eam._missions('parade')
                        if str(m.get('uv60hgDW')) == '2512']
            self.assertTrue(missions)
            last_mission = missions[-1]
            last_stage = int(last_mission.get('Z0EN6jSh') or 0)
            mid = str(last_mission['qo3PECw6'])
            eam.parade_entry({}, {'V3oXMq9f': [{'uv60hgDW': '2512'}]})
            f = player.data['exvius_parade']
            f['active'] = {'mission': mid, 'sequence': 1, 'carry': [],
                           'operation': {}, 'helper': ''}
            orig_mrf = fb.mission_result_from
            fb.mission_result_from = lambda _pt: {'turns': 6, 'achievements': {}}
            try:
                eam._parade_complete(f, mid, {'jQsE54Iz': [{'qo3PECw6': mid}]})
            finally:
                fb.mission_result_from = orig_mrf
            for saved in (player.data['exvius_parade']['last_archive'],
                          player.data['exvius_parade']['bests'][mid]):
                part4 = saved['wF5Ac6ey'].split(',')[3].split(':')
                free_turns = max(3, 5 if last_stage >= 4 else 3)
                self.assertEqual(int(part4[2]),
                                 max(0, 10000 - max(0, 6 - free_turns) * 1000))
                self.assertEqual(int(part4[3]), 6)
                parts = [part.split(':') for part in saved['wF5Ac6ey'].split(',')]
                self.assertEqual(int(saved['7HSK9eBV']),
                                 int(saved['qf9S3TLg']) + sum(int(x[2]) for x in parts))
        finally:
            event_archive.events = orig_events

    def test_p1_6_cow_migrate_does_not_overwrite_emptied_deck16_equips(self):
        import jp_cow_ui
        p = _fresh_player()
        special = p.data['party'].setdefault('special', {})
        special['8'] = {
            'decks': [{'id': 16, 'name': 'CoW', 'members': [{'member_type': 0}]}],
            'deck_equips': {'16': {}},
        }
        special['11'] = {
            'decks': [{'id': 0, 'name': '', 'members': [{'member_type': 0}]}],
            'deck_equips': {'0': {'slot1': 'old-equip'}},
        }
        jp_cow_ui._migrate_cow_party(p)
        self.assertEqual(special['8']['deck_equips']['16'], {})

    def test_p0_3_parade_padding_does_not_duplicate_party_members(self):
        p = _fresh_player()
        units = list(ps._load_ndjson('F_UNIT_MST.ndjson', '3HriTp6B').keys())[:2]
        u0 = p.grant_unit(units[0])
        member = {'member_type': 0, 'disp_order': 0, 'instance_id': str(u0['instance_id'])}
        decks = p.data['party']['decks']
        for d in decks:
            d['members'] = []
        decks[0]['members'] = [member]
        party = p.special_party('8')
        home = [d for d in party['decks'] if str(d.get('id')) == '0'][0]
        # Force the CoW deck-16 layout after special creation, then re-run pad.
        party['decks'] = [home, {'id': 16, 'name': 'CoW', 'members': [dict(member)]}]
        party = p.special_party('8')
        ids = [str(d.get('id')) for d in party['decks']]
        self.assertEqual(len(ids), 17)
        dup = [d for d in party['decks']
               if str(d.get('id')) not in ('0', '16') and d.get('members')]
        self.assertEqual(dup, [], 'padded decks must stay empty instead of duplicating main party units')

    def test_p1_7_empress_challenge_recipes_and_reply_projection(self):
        p = _fresh_player()
        mids = list(ps._load_ndjson('F_UNIT_MST.ndjson', '3HriTp6B').keys())
        members = []
        for idx, mid in enumerate(mids[:12]):
            u = p.grant_unit(mid)
            members.append({'member_type': 0, 'disp_order': idx,
                            'instance_id': str(u['instance_id'])})
        p.data['party']['decks'][0]['members'] = members
        p.data['party']['active_deck'] = 0
        out = er.repeat_challenge_rewards({'09HRWXDf': [{}]}, '9630603', _clear_req('9630603'))
        self.assertIsInstance(out, dict)
        self.assertTrue((p.data.get('exvius_craft') or {}).get('books', {}).get('1000000344'),
                        '9630603 12-unit recipe 60:1000000344 not granted')
        self.assertIn('ZrDPm3j5', out, 'recipe book reply projection missing')
        self.assertEqual(out['ZrDPm3j5'], p.recipe_book_rows())

        p2 = _fresh_player()
        out2 = er.repeat_challenge_rewards({'09HRWXDf': [{}]}, '9630703', _clear_req('9630703'))
        self.assertIsInstance(out2, dict)
        self.assertTrue((p2.data.get('exvius_craft') or {}).get('books', {}).get('1000000507'),
                        '9630703 1x4bG2J8 recipe 60:1000000507 not granted')
        self.assertIn('ZrDPm3j5', out2)

    def test_p2_10_maniple_part_drop_override_roll_drops(self):
        jp_compat.install_dungeon_key_drops(None)
        for part_id in ('406121000', '406121001', '406121002', '406121003'):
            bundle = {
                'bV34YIJQ': [{'xqartN26': part_id, '6Yc4RkdM': '1'}],
                'y35YvQjZ': [{'qo3PECw6': '900000001', '6v7y3QcJ': '1', '9BetM2Ds': ''}],
            }
            rolled = fb.roll_drops(bundle, mid='900000001', is_battle_bundle=True)
            self.assertIn('20:260000260', str(rolled['y35YvQjZ'][0].get('9BetM2Ds') or ''),
                          part_id)
            again = fb.roll_drops(bundle, mid='900000001', is_battle_bundle=True)
            tok = str(again['y35YvQjZ'][0].get('9BetM2Ds') or '')
            self.assertEqual(tok.count('20:260000260'), 1, 'drop override duplicated')

    def test_p2_11_fragment_select_ticket_weekly_supply(self):
        jlb._WEEKLY_CACHE = None
        rows = jlb._weekly().get(7) or []
        self.assertIn({'kind': 20, 'id': 106213510, 'count': 1}, rows)

    def test_p2_12_shop_entry_stable_order_and_no_shared_mutation(self):
        p = _fresh_player()
        req = {'hyKs6Sn9': [{'JV8AIH3n': '4'}]}
        a = sc.entry({}, req)
        b = sc.entry({}, req)
        ta = [(d.get('3X1gLufw'), d.get('Z0EN6jSh')) for d in a.get('F2rNo6qf') or []]
        tb = [(d.get('3X1gLufw'), d.get('Z0EN6jSh')) for d in b.get('F2rNo6qf') or []]
        self.assertEqual(ta, tb)
        self.assertEqual([x[1] for x in ta], [str(i + 1) for i in range(len(ta))])

    def test_p2_9_welcome_trial_ex_fragment_drops(self):
        jp_compat.install_dungeon_key_drops(None)
        expected = ['20:105009100:5:100', '20:105009200:5:100',
                    '20:105009300:5:100', '20:105009400:5:100',
                    '20:105009500:5:100', '20:105009600:5:100',
                    '20:105009700:5:100', '20:105009800:5:100']
        for mid in ('9120103', '9120203', '9120403', '9120503', '9120603'):
            for existing in ('', '20:123456700:1:100'):
                bundle = {
                    'bV34YIJQ': [{'xqartN26': '1', '6Yc4RkdM': '1'}],
                    'y35YvQjZ': [{'qo3PECw6': mid, '6v7y3QcJ': '1',
                                  '9BetM2Ds': existing}],
                }
                rolled = fb.roll_drops(bundle, mid=mid, is_battle_bundle=True)
                tok = str(rolled['y35YvQjZ'][0].get('9BetM2Ds') or '')
                for frag_tok in expected:
                    self.assertEqual(tok.count(frag_tok), 1, (mid, existing, frag_tok, tok))
                again = fb.roll_drops(rolled, mid=mid, is_battle_bundle=True)
                tok2 = str(again['y35YvQjZ'][0].get('9BetM2Ds') or '')
                for frag_tok in expected:
                    self.assertEqual(tok2.count(frag_tok), 1, (mid, existing, frag_tok, tok2))


if __name__ == '__main__':
    unittest.main()
