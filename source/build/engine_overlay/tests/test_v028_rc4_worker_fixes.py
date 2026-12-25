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
            self.assertIn('20:235055100', str(rolled['y35YvQjZ'][0].get('9BetM2Ds') or ''),
                          part_id)
            self.assertNotIn('20:260000260', str(rolled['y35YvQjZ'][0].get('9BetM2Ds') or ''))
            again = fb.roll_drops(bundle, mid='900000001', is_battle_bundle=True)
            tok = str(again['y35YvQjZ'][0].get('9BetM2Ds') or '')
            self.assertEqual(tok.count('20:235055100'), 1, 'drop override duplicated')

    def test_p2_11_fragment_select_ticket_weekly_supply(self):
        jlb._WEEKLY_CACHE = None
        rows = jlb._weekly().get(7) or []
        self.assertIn({'kind': 20, 'id': 106213510, 'count': 5}, rows)
        # Gil-shop product selling the ticket itself (20:106213510:1).
        _details, products, offers = sc.catalogue()
        self.assertTrue(
            any(str(p.get('P4puB2ch') or '').startswith('20:106213510:1')
                and str(p.get('jPV7Xc4N')) in offers for p in products),
            'fragment-select ticket shop product missing from catalogue')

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

    # ---- Phase 2-C additions ----
    def _vc_master(self):
        rows = ps._load_ndjson('F_VISION_CARD_MST.ndjson', '5giCMUd2')
        vid = sorted(rows.keys())[0]
        return vid, rows[vid]

    def _vc_cards(self, vid, cap, n_dup, base_level=None, dup_prefix='2'):
        base_level = cap if base_level is None else base_level
        shield = [{'_cap': cap}] if False else None
        cards = [{'user_vc_id': '1001', 'vc_id': vid, 'level': base_level,
                  'exp': 0, 'total_exp': 0}]
        for i in range(n_dup):
            cards.append({'user_vc_id': '%s%03d' % (dup_prefix, i + 1),
                          'vc_id': vid, 'level': 1, 'exp': 0, 'total_exp': 0})
        return cards

    def test_p0_3_new_special_party_8_decks_1_to_15_empty(self):
        # Direct wrapper check against an upstream-style inner that
        # deepcopies every main deck on first create (player_state:4764).
        import copy as _copy

        class _Fake:
            pass

        fake = _Fake()
        fake.data = {'party': {'decks': [
            {'id': i, 'name': 'P%d' % i,
             'members': [{'member_type': 0, 'instance_id': str(i)}]}
            for i in range(5)], 'active_deck': 0, 'special': {}}}
        fake.dirty = False

        def _inner(self, kind):
            special = self.data['party'].setdefault('special', {})
            if kind not in special:
                special[kind] = {
                    'decks': _copy.deepcopy(self.data['party']['decks']),
                    'active_deck': self.data['party']['active_deck']}
            return special[kind]

        wrapped = jp_compat._jp_pad_parade_decks(_inner)
        party = wrapped(fake, '8')
        by_id = {str(d.get('id')): d for d in party['decks']}
        self.assertEqual(by_id['0']['members'],
                         [{'member_type': 0, 'instance_id': '0'}])
        for i in range(1, 16):
            self.assertEqual(by_id[str(i)]['members'], [],
                             'new special deck %d must not clone main party' % i)
        # Integration: the live chain (jp_unit_fixes replaces the upstream
        # creator with empty decks) must likewise never clone into 1..15.
        p = _fresh_player()
        p.data['party'].setdefault('special', {}).pop('8', None)
        party = p.special_party('8')
        for d in party['decks']:
            if str(d.get('id')) != '0':
                self.assertEqual(d.get('members'), [],
                                 'new special deck %s must not clone main party' % d.get('id'))

    def test_p2_11_vc_auto_synth_stops_at_max(self):
        import exvius_actions_shops as sh
        p = _fresh_player()
        vid, master = self._vc_master()
        cap = int(master.get('aU3o2D4t') or 10)
        _c, _l, _e, _t, pattern = sh._card_progress(
            {'user_vc_id': '1001', 'vc_id': vid, 'level': 1, 'exp': 0,
             'total_exp': 0}, master)
        self.assertGreaterEqual(cap, 2)
        near_exp = pattern[cap] - 1
        base_total = sum(pattern[l] for l in range(2, cap)) + near_exp
        cards = [{'user_vc_id': '1001', 'vc_id': vid, 'level': cap - 1,
                  'exp': near_exp, 'total_exp': base_total}]
        for i in range(3):
            cards.append({'user_vc_id': '2%03d' % (i + 1), 'vc_id': vid,
                          'level': 1, 'exp': 0, 'total_exp': 0})
        p.data['vision_cards'] = cards
        res = jp_compat._auto_compact_vision_cards(p)
        self.assertEqual(res['synthesized'], 1, res)
        self.assertEqual(cards[0]['level'], cap)
        remaining = {str(c['user_vc_id']) for c in p.data['vision_cards']}
        self.assertIn('2002', remaining, 'synthesis must stop at Lv.MAX, not over-consume')

    def test_p2_11_vc_compact_10_to_1_and_9_kept(self):
        p = _fresh_player()
        vid, master = self._vc_master()
        cap = int(master.get('aU3o2D4t') or 10)
        for n_dup, want_metal, want_left in ((9, 0, 9), (10, 1, 0), (11, 1, 1)):
            gil0 = int((p.currencies or {}).get('gil', 0) or 0)
            p.data['vision_cards'] = self._vc_cards(vid, cap, n_dup)
            res = jp_compat._auto_compact_vision_cards(p)
            self.assertEqual(res['metal_cards'], want_metal, (n_dup, res))
            self.assertEqual(res['gil'], want_metal * 100000, (n_dup, res))
            self.assertEqual(int(p.currencies.get('gil', 0)) - gil0,
                             want_metal * 100000, (n_dup, res))
            left = [c for c in p.data['vision_cards']
                    if str(c.get('vc_id')) == vid
                    and str(c.get('user_vc_id')) != '1001']
            self.assertEqual(len(left), want_left, (n_dup, res))
            self.assertTrue(any(str(c.get('user_vc_id')) == '1001'
                                for c in p.data['vision_cards']), 'keeper must survive')

    def test_p2_11_vc_protected_and_dup_uid_abort(self):
        p = _fresh_player()
        vid, master = self._vc_master()
        cap = int(master.get('aU3o2D4t') or 10)
        cards = self._vc_cards(vid, cap, 10)
        p.data['vision_cards'] = cards
        by_uid = {c['user_vc_id']: c for c in cards}
        # roster equip / shift equip
        unit = (p.data.get('roster') or [{}])[0] if p.data.get('roster') else None
        if unit is None:
            u = p.grant_unit(sorted(ps._load_ndjson('F_UNIT_MST.ndjson', '3HriTp6B').keys())[0])
            unit = u
        unit['vision_card'] = '0-2001'
        unit['shift_vision_card'] = '0-2002'
        # CoW special deck_equips + favourite equip preset + home decorate
        sp8 = p.data['party'].setdefault('special', {}).setdefault(
            '8', {'decks': [], 'deck_equips': {'16': {'vc': '0-2003'}}})
        sp8.setdefault('deck_equips', {})['16'] = {'vc': '0-2003'}
        p.data['favourite_equips'] = {'preset1': {'vision_card': '2004'}}
        (p.data.get('profile') or {}).setdefault('decorate_home_vc_id', '2005')
        p.data['profile']['decorate_home_vc_id'] = '2005'
        by_uid['2006']['favourite'] = 1
        by_uid['2007']['level'] = 2
        cards.append({'user_vc_id': '3001', 'vc_id': '900020101',
                      'level': 1, 'exp': 0, 'total_exp': 0})
        res = jp_compat._auto_compact_vision_cards(p)
        # only 2008/2009/2010 are free duplicates (<10) -> no compression
        self.assertEqual(res['compressed'], 0, res)
        surviving = {str(c['user_vc_id']) for c in p.data['vision_cards']}
        for uid in ('1001', '2001', '2002', '2003', '2004', '2005', '2006',
                    '2007', '3001'):
            self.assertIn(uid, surviving, uid)
        # duplicate user_vc_id invariant -> abort with zero changes
        before = [dict(c) for c in p.data['vision_cards']]
        p.data['vision_cards'].append(dict(p.data['vision_cards'][0]))
        res2 = jp_compat._auto_compact_vision_cards(p)
        self.assertEqual(res2['consumed'], 0, res2)
        p.data['vision_cards'] = before[:]

    def test_p2_11_unit_exchange_triggers_vc_compact_and_2xi(self):
        p = _fresh_player()
        vid, master = self._vc_master()
        cap = int(master.get('aU3o2D4t') or 10)
        p.data['vision_cards'] = self._vc_cards(vid, cap, 10)
        mat_id = None
        for mid, row in ps._load_ndjson('F_UNIT_MST.ndjson', '3HriTp6B').items():
            roles = set(str(row.get('27GkYdEu') or '').split(','))
            if str(row.get('2odVXyT8')) == '1' and '9' in roles:
                mat_id = mid
                break
        self.assertIsNotNone(mat_id, 'no material unit master found')
        u = p.grant_unit(mat_id)
        # deployed units cannot be converted: strip it from every deck
        for _party in [p.data.get('party') or {}] + list(
                ((p.data.get('party') or {}).get('special') or {}).values()):
            for _deck in _party.get('decks') or []:
                _deck['members'] = [m for m in _deck.get('members') or []
                                     if str(m.get('instance_id')) != str(u['instance_id'])]
        req = json.dumps({'g6sVon0N': [{'og2GHy49': str(u['instance_id'])}]})
        out = fp.serve_unit_exchange({}, '3ekgi8bh', req)
        self.assertIsInstance(out, dict)
        self.assertIn('2Xi0wuGA', out)
        self.assertTrue(any(str(r.get('5giCMUd2')) == '900020101'
                            for r in out['2Xi0wuGA'] or []),
                        'metal card must be projected in 2Xi0wuGA after exchange')

    def test_p1_7_empress_recipe_backfill_idempotent(self):
        self.assertEqual(jp_compat._mission_1x4_raw('9630703'), '60:1000000507:1')
        p = _fresh_player()
        prog = p.data.setdefault('progress', {})
        prog.setdefault('cleared_missions', []).append('9630703')
        self.assertTrue(jp_compat._backfill_empress_recipe(p))
        self.assertTrue((p.data.get('exvius_craft') or {}).get('books', {}).get('1000000507'))
        self.assertFalse(jp_compat._backfill_empress_recipe(p))
        claims = [c for c in p.data.get('exvius_mission_1x4_claims') or []
                  if str(c).startswith('9630703')]
        self.assertEqual(len(claims), 1)

    def test_p2_10_extra_raid_milestones_jp_valid_rewards(self):
        _missions, dungeons = jp_compat._jp_extra_raid_index()
        seen = set()
        fallback = 0
        for ev in dungeons.values():
            if id(ev) in seen:
                continue
            seen.add(id(ev))
            for m in ev.get('personal_milestones') or []:
                if not str(m.get('id') or '').startswith('jp-extra-'):
                    continue
                fallback += 1
                for r in m.get('rewards') or []:
                    self.assertTrue(jp_compat._jp_raid_has_reward(r), (ev.get('event_id'), r))
        self.assertGreater(fallback, 0, 'JP-only raid fallback milestones missing')


    # ---- Phase 3 adversarial additions ----
    def test_phase3_vc_protected_composite_slots_and_int_decorate(self):
        p = _fresh_player()
        vid, master = self._vc_master()
        cap = int(master.get('aU3o2D4t') or 10)
        cards = self._vc_cards(vid, cap, 10)  # base 1001 at cap, dups 2001..2010
        p.data['vision_cards'] = cards
        unit = (p.data.get('roster') or [{}])[0]
        unit['vision_card'] = '0-2001@1-2002,2003'
        unit['shift_vision_card'] = '0-2004@1- 2005 '
        p.data.setdefault('profile', {})['decorate_home_vc_id'] = 2006  # int form
        protected = jp_compat._vc_protected_uids(p, cards)
        for uid in ('2001', '2002', '2003', '2004', '2005', '2006'):
            self.assertIn(uid, protected)
        res = jp_compat._auto_compact_vision_cards(p)
        # 2001-2006 protected, only 2007-2010 (4) compressible material < 10.
        self.assertEqual(res['metal_cards'], 0, res)
        self.assertEqual(len(p.data['vision_cards']), 11)

    def test_phase3_cleanup_preserves_edited_dv_deck_and_skips_none_iid(self):
        import jp_cow_ui
        p = _fresh_player()
        base = [{'instance_id': 'u1', 'disp_order': 0, 'member_type': 0},
                {'instance_id': 'u2', 'disp_order': 1, 'member_type': 1}]
        p.data['party']['decks'][0] = {'id': 0, 'name': '', 'members': [dict(m) for m in base]}
        p.data['party']['active_deck'] = 0
        parade = {'decks': [
            {'id': 1, 'name': '', 'members': [dict(base[0]), dict(base[1], disp_order=5)]},
            {'id': 2, 'name': '', 'members': [dict(m) for m in base]},
            {'id': 3, 'name': '', 'members': [{'instance_id': None, 'disp_order': 0, 'member_type': 0}]},
        ]}
        p.data['party'].setdefault('special', {})['8'] = parade
        jp_cow_ui._cleanup_parade_dup_decks(p, parade)
        self.assertEqual(len(parade['decks'][0]['members']), 2, 'edited DV deck must survive')
        self.assertEqual(parade['decks'][1]['members'], [], 'exact clone must be cleared')
        self.assertEqual(len(parade['decks'][2]['members']), 1, 'None iid deck must be skipped')

    def test_phase3_backfill_mail_claim_no_duplicate_and_exact_match(self):
        mailed = []
        orig_mail = jp_compat._mail_orphan_reward
        jp_compat._mail_orphan_reward = lambda player, row: mailed.append(dict(row))
        try:
            p = _fresh_player()
            p.data.setdefault('progress', {}).setdefault('cleared_missions', []).append('9630703')
            p.data['exvius_mission_1x4_claims'] = None  # must not crash
            p._can_credit = lambda row: False
            self.assertFalse(jp_compat._backfill_empress_recipe(p))
            self.assertEqual(len(mailed), 1)
            self.assertFalse(jp_compat._backfill_empress_recipe(p))
            self.assertEqual(len(mailed), 1, 'mail orphan must be claim-recorded, not re-mailed')
            self.assertEqual(p.data['exvius_mission_1x4_claims'], ['9630703:0'])
            self.assertTrue(p.dirty)
            # '96307030' must not falsely count as a 9630703 claim.
            p2 = _fresh_player()
            p2.data.setdefault('progress', {}).setdefault('cleared_missions', []).append('9630703')
            p2.data['exvius_mission_1x4_claims'] = ['96307030']
            self.assertTrue(jp_compat._backfill_empress_recipe(p2))
            self.assertTrue((p2.data.get('exvius_craft') or {}).get('books', {}).get('1000000507'))
        finally:
            jp_compat._mail_orphan_reward = orig_mail

    def test_phase3_auto_compact_rollback_and_large_fast(self):
        import copy as _copy
        import time as _time
        p = _fresh_player()
        vid, master = self._vc_master()
        cap = int(master.get('aU3o2D4t') or 10)
        p.data['vision_cards'] = self._vc_cards(vid, cap, 10)
        p.data['quest_progress'] = {'counters': {'x': 1}}
        p.dirty = False
        gil0 = int((p.currencies or {}).get('gil', 0) or 0)
        before_cards = _copy.deepcopy(p.data['vision_cards'])
        def _boom(*a, **k):
            raise RuntimeError('gil boom')
        p.add_currency = _boom
        res = jp_compat._auto_compact_vision_cards(p)
        self.assertEqual(res['consumed'], 0, res)
        self.assertEqual(p.data['vision_cards'], before_cards)
        self.assertEqual(p.data['quest_progress'], {'counters': {'x': 1}})
        self.assertFalse(p.dirty)
        self.assertEqual(int(p.currencies.get('gil', 0) or 0), gil0)
        # Large input must complete in a single-pass fashion.
        p2 = _fresh_player()
        cards = [{'user_vc_id': '1001', 'vc_id': vid, 'level': cap, 'exp': 0, 'total_exp': 0}]
        cards += [{'user_vc_id': str(200000 + i), 'vc_id': vid, 'level': 1, 'exp': 0, 'total_exp': 0}
                  for i in range(2999)]
        p2.data['vision_cards'] = cards
        t0 = _time.perf_counter()
        res2 = jp_compat._auto_compact_vision_cards(p2)
        elapsed = _time.perf_counter() - t0
        self.assertLess(elapsed, 1.0, '3000-card compact took %.3fs' % elapsed)
        self.assertEqual(res2['metal_cards'], 299, res2)


    def test_phase3_cleanup_save_state_error_rollback(self):
        import copy as _copy2
        import jp_cow_ui
        p = _fresh_player()
        base = [{'instance_id': 'u1', 'disp_order': 0, 'member_type': 0},
                {'instance_id': 'u2', 'disp_order': 1, 'member_type': 1}]
        p.data['party']['decks'][0] = {'id': 0, 'name': '', 'members': [dict(m) for m in base]}
        p.data['party']['active_deck'] = 0
        parade = {'decks': [
            {'id': 1, 'name': '', 'members': [dict(base[0]), dict(base[1], disp_order=5)]},
            {'id': 2, 'name': '', 'members': [dict(m) for m in base]},
        ]}
        p.data['party'].setdefault('special', {})['8'] = parade
        before_members = _copy2.deepcopy(parade['decks'][1]['members'])

        class _St:
            def save_state(self):
                raise RuntimeError('save boom')

        class _Srv:
            st = _St()

        orig_server = jp_cow_ui._SERVER_REF
        jp_cow_ui._SERVER_REF = _Srv()
        try:
            with self.assertRaises(RuntimeError):
                jp_cow_ui._persist_player(p, raise_on_error=True)
            p.dirty = False
            jp_cow_ui._cleanup_parade_dup_decks(p, parade)
        finally:
            jp_cow_ui._SERVER_REF = orig_server
        self.assertEqual(parade['decks'][1]['members'], before_members,
                         'members must be restored on save_state error')
        self.assertEqual(len(parade['decks'][0]['members']), 2)
        self.assertNotIn('parade_dup_cleaned_v1', parade)
        self.assertFalse(p.dirty, 'dirty must be restored on save_state error')

    def test_phase3_vc_quest_progress_missing_none_rollback_and_12000_perf(self):
        import time as _time2
        vid, master = self._vc_master()
        cap = int(master.get('aU3o2D4t') or 10)

        def _boom(*a, **k):
            raise RuntimeError('gil boom')

        for mode in ('missing', 'none'):
            p = _fresh_player()
            p.data['vision_cards'] = self._vc_cards(vid, cap, 10)
            if mode == 'missing':
                p.data.pop('quest_progress', None)
            else:
                p.data['quest_progress'] = None
            p.dirty = False
            p.add_currency = _boom
            res = jp_compat._auto_compact_vision_cards(p)
            self.assertEqual(res['consumed'], 0, (mode, res))
            if mode == 'missing':
                self.assertNotIn('quest_progress', p.data)
            else:
                self.assertIn('quest_progress', p.data)
                self.assertIsNone(p.data['quest_progress'])
            self.assertFalse(p.dirty, mode)
        # 12,000-card perf: O(N) metal id issuance must stay under 0.5s.
        p2 = _fresh_player()
        cards = [{'user_vc_id': '1001', 'vc_id': vid, 'level': cap, 'exp': 0, 'total_exp': 0}]
        cards += [{'user_vc_id': str(200000 + i), 'vc_id': vid, 'level': 1, 'exp': 0, 'total_exp': 0}
                  for i in range(11999)]
        p2.data['vision_cards'] = cards
        t0 = _time2.perf_counter()
        res2 = jp_compat._auto_compact_vision_cards(p2)
        elapsed = _time2.perf_counter() - t0
        self.assertLess(elapsed, 0.5, '12000-card compact took %.3fs' % elapsed)
        self.assertEqual(res2['metal_cards'], 1199, res2)


    def test_phase3_cleanup_real_save_permission_error_false_rollback(self):
        # Real ffbe_state.save_state() + real PlayerState.save(): a write
        # failure (PermissionError opening the .tmp file) is swallowed by
        # save() into a False return and discarded by save_state().
        # _persist_player(raise_on_error=True) must still detect it and
        # _cleanup_parade_dup_decks must roll back members/flag/dirty.
        import copy as _copy3
        import tempfile as _tempfile
        import jp_cow_ui
        p = _fresh_player()
        base = [{'instance_id': 'u1', 'disp_order': 0, 'member_type': 0},
                {'instance_id': 'u2', 'disp_order': 1, 'member_type': 1}]
        p.data['party']['decks'][0] = {'id': 0, 'name': '', 'members': [dict(m) for m in base]}
        p.data['party']['active_deck'] = 0
        parade = {'decks': [
            {'id': 1, 'name': '', 'members': [dict(base[0]), dict(base[1], disp_order=5)]},
            {'id': 2, 'name': '', 'members': [dict(m) for m in base]},
        ]}
        p.data['party'].setdefault('special', {})['8'] = parade
        before_members = _copy3.deepcopy(parade['decks'][1]['members'])

        class _Srv:
            st = fs  # real ffbe_state module: real save_state()

        orig_server = jp_cow_ui._SERVER_REF
        orig_state_file = fs.STATE_FILE
        orig_persist = fs.STATE_PERSIST
        orig_state_dirty = fs.State.state_dirty
        jp_cow_ui._SERVER_REF = _Srv()
        try:
            with _tempfile.TemporaryDirectory() as _td:
                _state_path = os.path.join(_td, 'state.json')
                # A directory at "<state>.tmp" makes PlayerState.save()'s
                # open(tmp, 'w') fail (PermissionError on Windows) -> False.
                os.makedirs(_state_path + '.tmp')
                fs.STATE_FILE = _state_path
                fs.STATE_PERSIST = True
                fs.State.player = p
                fs.State.state_dirty = False
                p.dirty = False
                # Direct persist must surface the swallowed False.
                with self.assertRaises(OSError):
                    jp_cow_ui._persist_player(p, raise_on_error=True)
                self.assertNotIn('save', vars(p),
                                 'player.save wrapper must be restored')
                # Cleanup persist failure must roll everything back.
                p.dirty = False
                jp_cow_ui._cleanup_parade_dup_decks(p, parade)
                self.assertEqual(parade['decks'][1]['members'], before_members,
                                 'members must be restored when save() returns False')
                self.assertEqual(len(parade['decks'][0]['members']), 2)
                self.assertNotIn('parade_dup_cleaned_v1', parade)
                self.assertFalse(p.dirty, 'dirty must be restored when save() returns False')
        finally:
            jp_cow_ui._SERVER_REF = orig_server
            fs.STATE_FILE = orig_state_file
            fs.STATE_PERSIST = orig_persist
            fs.State.state_dirty = orig_state_dirty

    def _vc_two_ids(self):
        rows = ps._load_ndjson('F_VISION_CARD_MST.ndjson', '5giCMUd2')
        ids = sorted(rows.keys())
        first = ids[0]
        second = next(i for i in ids[1:] if int(rows[i].get('aU3o2D4t') or 10) >= 2) if len(ids) > 1 else first
        return first, rows[first], second, rows[second]

    def _sacrifice_cards(self):
        vid1, m1, vid2, m2 = self._vc_two_ids()
        cap1 = int(m1.get('aU3o2D4t') or 10)
        cap2 = int(m2.get('aU3o2D4t') or 10)
        cards = self._vc_cards(vid1, cap1, 10)
        cards.append({'user_vc_id': '3001', 'vc_id': vid2, 'level': 1,
                      'exp': 0, 'total_exp': 0})
        cards.append({'user_vc_id': '3002', 'vc_id': vid2, 'level': 1,
                      'exp': 0, 'total_exp': 0})
        return vid1, vid2, cap1, cap2, cards

    def _assert_sacrifice_compact_reply(self, reply_id, tag, master_id, exe):
        import contextlib
        import io as _io
        p = _fresh_player()
        vid1, vid2, cap1, cap2, cards = self._sacrifice_cards()
        p.data['vision_cards'] = cards
        gil0 = int((p.currencies or {}).get('gil', 0) or 0)
        u = p.grant_unit(master_id)
        uid = str(u['instance_id'])
        req = json.dumps({tag: [{'og2GHy49': uid, 'ijEey5f7': str(exe)}]})
        buf = _io.StringIO()
        orig_persist = fs.STATE_PERSIST
        fs.STATE_PERSIST = False
        try:
            with contextlib.redirect_stdout(buf):
                out = cs.reply_pipeline({}, reply_id=reply_id, plaintext=req,
                                        mid=None, spec_key=None)
        finally:
            fs.STATE_PERSIST = orig_persist
        self.assertIsInstance(out, dict)
        self.assertNotIn(uid, {str(x.get('instance_id')) for x in p.data.get('roster') or []})
        self.assertIn('2Xi0wuGA', out, 'compact must project 2Xi0wuGA')
        rows = out['2Xi0wuGA'] or []
        self.assertTrue(any(str(r.get('5giCMUd2')) == '900020101' for r in rows),
                        '10:1 compression must yield a metal card')
        base2 = next((r for r in rows if str(r.get('gXb32xzQ')) == '3001'), None)
        self.assertIsNotNone(base2)
        self.assertGreater(int(base2.get('7wV3QZ80') or 1), 1,
                           'duplicate must auto-synthesize into the base')
        self.assertIn('3oU9Ktb7', out, 'gil/user info must sync in the sacrifice reply')
        self.assertEqual(int(out['3oU9Ktb7'][0].get('7UR4J2SE')), gil0 + 100000)
        self.assertTrue(p.dirty)
        log = buf.getvalue()
        self.assertIn('EXVKR_VC_COMPACT', log)
        self.assertIn('reply_id=%s' % reply_id, log)
        self.assertIn('fused=', log)
        self.assertIn('compacted=10', log)
        self.assertIn('metals=1', log)
        self.assertIn('gil=100000', log)
        return out

    def test_p2_11_sacrifice_triggers_vc_compact_and_2xi(self):
        self._assert_sacrifice_compact_reply('7tWdn9zH', '6kvFj2Kw', '100000106', 0)

    def test_p2_11_nv_sacrifice_triggers_vc_compact_and_2xi(self):
        self._assert_sacrifice_compact_reply('x94MnujU', '4Ncra9DF', '100000327', 1)

    def test_p2_11_sacrifice_refused_or_empty_does_not_compact(self):
        import contextlib
        import io as _io
        for reply_id, tag, master_id, exe in (
                ('7tWdn9zH', '6kvFj2Kw', '100000106', 0),
                ('x94MnujU', '4Ncra9DF', '100000327', 1)):
            p = _fresh_player()
            vid1, _m1, _vid2, _m2, cards = self._sacrifice_cards()
            p.data['vision_cards'] = cards
            before_cards = json.dumps(p.data['vision_cards'], sort_keys=True)
            gil0 = int((p.currencies or {}).get('gil', 0) or 0)
            u = p.grant_unit(master_id)
            u['favourite'] = 1
            req = json.dumps({tag: [{'og2GHy49': str(u['instance_id']), 'ijEey5f7': str(exe)}]})
            buf = _io.StringIO()
            orig_persist = fs.STATE_PERSIST
            fs.STATE_PERSIST = False
            try:
                with contextlib.redirect_stdout(buf):
                    out = cs.reply_pipeline({}, reply_id=reply_id, plaintext=req,
                                            mid=None, spec_key=None)
                    empty = cs.reply_pipeline({}, reply_id=reply_id, plaintext='{}',
                                              mid=None, spec_key=None)
            finally:
                fs.STATE_PERSIST = orig_persist
            self.assertIsInstance(out, dict)
            self.assertIsInstance(empty, dict)
            self.assertNotIn('2Xi0wuGA', out)
            self.assertNotIn('2Xi0wuGA', empty)
            self.assertNotIn('3oU9Ktb7', out)
            self.assertEqual(json.dumps(p.data['vision_cards'], sort_keys=True), before_cards)
            self.assertEqual(int((p.currencies or {}).get('gil', 0) or 0), gil0)
            self.assertNotIn('EXVKR_VC_COMPACT', buf.getvalue())
            self.assertIsNotNone(p.roster_row(str(u['instance_id'])))

    def test_p2_11_compact_log_pipe_error_preserves_2xi_and_gil(self):
        import contextlib
        import io as _io

        class _BrokenOnCompact:
            def __init__(self):
                self.inner = _io.StringIO()
                self.attempted = False

            def write(self, text):
                if 'EXVKR_VC_COMPACT' in text:
                    self.attempted = True
                    raise BrokenPipeError('stdout pipe closed')
                return self.inner.write(text)

            def flush(self):
                return self.inner.flush()

        orig_persist = fs.STATE_PERSIST
        fs.STATE_PERSIST = False
        try:
            for reply_id, tag, master_id, exe in (
                    ('7tWdn9zH', '6kvFj2Kw', '100000106', 0),
                    ('x94MnujU', '4Ncra9DF', '100000327', 1)):
                p = _fresh_player()
                _vid1, _vid2, _cap1, _cap2, cards = self._sacrifice_cards()
                p.data['vision_cards'] = cards
                gil0 = int((p.currencies or {}).get('gil', 0) or 0)
                u = p.grant_unit(master_id)
                req = json.dumps({tag: [{'og2GHy49': str(u['instance_id']),
                                         'ijEey5f7': str(exe)}]})
                stream = _BrokenOnCompact()
                with contextlib.redirect_stdout(stream):
                    out = cs.reply_pipeline({}, reply_id=reply_id, plaintext=req,
                                            mid=None, spec_key=None)
                self.assertTrue(stream.attempted, reply_id)
                self.assertIsInstance(out, dict)
                self.assertIn('2Xi0wuGA', out, reply_id)
                self.assertTrue(any(str(r.get('5giCMUd2')) == '900020101'
                                    for r in out['2Xi0wuGA'] or []), reply_id)
                self.assertIn('3oU9Ktb7', out, reply_id)
                self.assertEqual(int(out['3oU9Ktb7'][0].get('7UR4J2SE')), gil0 + 100000)
                self.assertTrue(p.dirty, reply_id)

            p = _fresh_player()
            vid, master = self._vc_master()
            cap = int(master.get('aU3o2D4t') or 10)
            p.data['vision_cards'] = self._vc_cards(vid, cap, 10)
            mat_id = None
            for mid, row in ps._load_ndjson('F_UNIT_MST.ndjson', '3HriTp6B').items():
                roles = set(str(row.get('27GkYdEu') or '').split(','))
                if str(row.get('2odVXyT8')) == '1' and '9' in roles:
                    mat_id = mid
                    break
            self.assertIsNotNone(mat_id, 'no material unit master found')
            u = p.grant_unit(mat_id)
            gil0 = int((p.currencies or {}).get('gil', 0) or 0)
            req = json.dumps({'g6sVon0N': [{'og2GHy49': str(u['instance_id'])}]})
            stream = _BrokenOnCompact()
            with contextlib.redirect_stdout(stream):
                out = cs.reply_pipeline({}, reply_id='3ekgi8bh', plaintext=req,
                                        mid=None, spec_key=None)
            self.assertTrue(stream.attempted, '3ekgi8bh compact log was not attempted')
            self.assertIsInstance(out, dict)
            self.assertIn('2Xi0wuGA', out, '3ekgi8bh must project 2Xi0wuGA')
            self.assertTrue(any(str(r.get('5giCMUd2')) == '900020101'
                                for r in out['2Xi0wuGA'] or []))
            self.assertIn('3oU9Ktb7', out, '3ekgi8bh must project 3oU9Ktb7')
            self.assertEqual(int(out['3oU9Ktb7'][0].get('7UR4J2SE')), gil0 + 100000)
            self.assertTrue(p.dirty, '3ekgi8bh must mark player dirty')
        finally:
            fs.STATE_PERSIST = orig_persist


    # ---- v0.2.9 final fixes: P0-2 map event collision & P2-11 VC mix ----
    def test_v029_map_event_140313_not_dragon_king_exploration(self):
        import contextlib
        import io as _io
        req = json.dumps({
            '1zTjkp5B': [{'6uIYE15X': '1920101', '89EvGKHx': '2'}],
            'XTz8dp5A': [{'Nnb20keZ': str(x)} for x in ('654120301', '400301', '400310', '541203')],
        })
        buf = _io.StringIO()
        with contextlib.redirect_stdout(buf):
            out = cs.reply_pipeline({}, reply_id='jnw49dUq', plaintext=req,
                                    mid='1920101', spec_key='jnw49dUq@1920101')
        self.assertIsInstance(out, dict)
        rows = out.get('1IfDqR4n') or []
        cpks = {str(r.get('pJ56sAEo') or '') for r in rows if isinstance(r, dict)}
        self.assertIn('554120300.cpk', cpks)
        self.assertIn('554120301.cpk', cpks)
        self.assertIn('la301_dungeon_temple1.acb', cpks)
        self.assertIn('la310_dungeon_bog1.acb', cpks)
        self.assertFalse(any(c.startswith('183010') for c in cpks), cpks)
        self.assertNotIn('JR7jZci2', out)
        self.assertNotIn('6v0LPiRe', out)
        self.assertNotIn('vM21k0do', out)

    def test_v029_dragon_king_exploration_1920101_still_served(self):
        import contextlib
        import io as _io
        rids = [str(x) for x in range(283101, 283109)] + [f'38310{i}001' for i in range(1, 9)]
        req = json.dumps({
            '1zTjkp5B': [{'6uIYE15X': '1920101', '89EvGKHx': '0'}],
            'XTz8dp5A': [{'Nnb20keZ': rid} for rid in rids],
        })
        buf = _io.StringIO()
        with contextlib.redirect_stdout(buf):
            out = cs.reply_pipeline({}, reply_id='jnw49dUq', plaintext=req,
                                    mid='1920101', spec_key='jnw49dUq@1920101')
        self.assertIsInstance(out, dict)
        cpks = {str(r.get('pJ56sAEo') or '') for r in out.get('1IfDqR4n') or []
                if isinstance(r, dict)}
        self.assertIn('183010100.cpk', cpks)
        self.assertIn('183010800.cpk', cpks)

    def test_v029_vision_card_mix_reply_has_no_2xi0wuga(self):
        import contextlib
        import io as _io
        p = _fresh_player()
        p.currencies['gil'] = 1000000
        vid, _master = self._vc_master()
        p.data['vision_cards'] = [
            {'user_vc_id': '1001', 'vc_id': vid, 'level': 1, 'exp': 0, 'total_exp': 0},
            {'user_vc_id': '2001', 'vc_id': vid, 'level': 1, 'exp': 0, 'total_exp': 0},
        ]
        req = json.dumps({'oh5yce1m': [{'gXb32xzQ': '1001', 'iUeA3z71': '2001'}]})
        buf = _io.StringIO()
        with contextlib.redirect_stdout(buf):
            out = cs.reply_pipeline({}, reply_id='5J14x3Qz', plaintext=req,
                                    mid=None, spec_key=None)
        self.assertIsInstance(out, dict)
        self.assertNotIn('2Xi0wuGA', out)
        self.assertIn('4hPYneL3', out)
        self.assertIn('oh5yce1m', out)
        self.assertEqual([str(r.get('gXb32xzQ')) for r in out['4hPYneL3']],
                         ['1001'])


    # ---- v0.2.9 final2 fixes: deterministic multi-scene order, request guards, 2Xi normalize ----
    def test_v029_final2_multi_scene_progress_order_seed_independent(self):
        import subprocess
        tests_dir = pathlib.Path(__file__).resolve().parent
        script = (
            "import io, json, contextlib, sys\n"
            f"sys.path.insert(0, {str(tests_dir)!r})\n"
            "with contextlib.redirect_stdout(io.StringIO()):\n"
            "    import test_v028_rc4_worker_fixes as t\n"
            "    res = {}\n"
            "    for eid in ('2000147', '1182003'):\n"
            "        me, _resources = t.jp_compat._load_resource_lookup()\n"
            "        row = me[eid]\n"
            "        rids = [x.strip() for x in str(row.get('q4f9IdMs') or '').split(',') if x.strip()]\n"
            "        direct = t.jp_compat._map_event_resources(eid, request_rids=rids)\n"
            "        baseline = t.jp_compat._map_event_resources(eid)\n"
            "        req = json.dumps({'1zTjkp5B': [{'6uIYE15X': eid}],\n"
            "                          'XTz8dp5A': [{'Nnb20keZ': r} for r in rids]})\n"
            "        out = t.cs.reply_pipeline({}, reply_id='jnw49dUq', plaintext=req,\n"
            "                                  mid=eid, spec_key='jnw49dUq@' + eid)\n"
            "        res[eid] = {'direct': direct, 'baseline': baseline,\n"
            "                    'pipe': out.get('1IfDqR4n')}\n"
            "print(json.dumps(res, sort_keys=True, ensure_ascii=False))\n"
        )
        runs = []
        for seed in ('1', '2', '3'):
            env = dict(os.environ)
            env['PYTHONHASHSEED'] = seed
            proc = subprocess.run(
                [sys.executable, '-B', '-c', script],
                capture_output=True, text=True, env=env, timeout=180,
            )
            self.assertEqual(proc.returncode, 0, (seed, proc.stdout[-2000:], proc.stderr[-2000:]))
            lines = [ln for ln in proc.stdout.splitlines() if ln.startswith('{')]
            self.assertTrue(lines, (seed, proc.stdout[-2000:]))
            runs.append(json.loads(lines[-1]))
        for run in runs[1:]:
            self.assertEqual(run, runs[0], 'multi-scene progress order changed with PYTHONHASHSEED')
        ev2000147 = runs[0]['2000147']
        self.assertEqual(ev2000147['direct'], ev2000147['baseline'])
        self.assertEqual(ev2000147['direct'], ev2000147['pipe'])
        by_prog = {}
        for row in ev2000147['direct']:
            by_prog.setdefault(str(row.get('0G7J2vfD')), []).append(str(row.get('pJ56sAEo') or ''))
        self.assertIn('555070601.cpk', by_prog['0'])
        self.assertIn('555070701.cpk', by_prog['1'])
        self.assertIn('555070801.cpk', by_prog['2'])
        self.assertEqual(by_prog['0'], by_prog['3'])
        ev1182003 = runs[0]['1182003']
        self.assertEqual(ev1182003['direct'], ev1182003['baseline'])
        self.assertEqual(ev1182003['direct'], ev1182003['pipe'])

    def test_v029_final2_parse_jnw_request_abnormal_types_no_exception(self):
        bad_payloads = (
            123, 0, True, False, None, 'abc', '', {'a': 1}, [1, None],
            [None, {'Nnb20keZ': '42'}, 3], [{'Nnb20keZ': None}],
        )
        for bad in bad_payloads:
            for key in ('XTz8dp5A', '1zTjkp5B', 'jQsE54Iz'):
                payload = {
                    '1zTjkp5B': [{'6uIYE15X': '1920101', '89EvGKHx': '0'}],
                    'jQsE54Iz': [{'qo3PECw6': '1920101'}],
                    'XTz8dp5A': [{'Nnb20keZ': '654120301'}],
                }
                payload[key] = bad
                req = json.dumps(payload)
                try:
                    mid, rids, flag = jp_compat._parse_jnw_request(req)
                except Exception as exc:  # noqa: BLE001
                    self.fail(f'{key}={bad!r} raised {type(exc).__name__}: {exc}')
                self.assertIsInstance(mid, str)
                self.assertIsInstance(rids, list)
                self.assertIsInstance(flag, str)
        # Leading whitespace must not lose parsed request identity/order.
        req = '   \n\t' + json.dumps({
            '1zTjkp5B': [{'6uIYE15X': '2000147', '89EvGKHx': '2'}],
            'XTz8dp5A': [{'Nnb20keZ': 'b'}, {'Nnb20keZ': 'a'}, 7,
                         {'Nnb20keZ': 'b'}, {'Nnb20keZ': 'c'}],
        })
        mid, rids, flag = jp_compat._parse_jnw_request(req)
        self.assertEqual(mid, '2000147')
        self.assertEqual(rids, ['b', 'a', 'c'])
        self.assertEqual(flag, '2')
        # Also no exception through the reply pipeline for malformed arrays.
        import contextlib
        import io as _io
        for payload in (
            {'1zTjkp5B': [{'6uIYE15X': '1920101'}], 'XTz8dp5A': 123},
            {'1zTjkp5B': [{'6uIYE15X': '1920101'}], 'XTz8dp5A': True},
            {'1zTjkp5B': [{'6uIYE15X': '1920101'}], 'XTz8dp5A': [1, None]},
        ):
            with contextlib.redirect_stdout(_io.StringIO()):
                out = cs.reply_pipeline({}, reply_id='jnw49dUq',
                                        plaintext=json.dumps(payload),
                                        mid='1920101', spec_key='jnw49dUq@1920101')
            self.assertIsInstance(out, dict)

    def test_v029_final2_partial_2xi0wuga_normalized_to_full_owned_list(self):
        import contextlib
        import io as _io
        p = _fresh_player()
        vid, _master = self._vc_master()
        owned = [
            {'user_vc_id': '1001', 'vc_id': vid, 'level': 1, 'exp': 0, 'total_exp': 0},
            {'user_vc_id': '2001', 'vc_id': vid, 'level': 1, 'exp': 0, 'total_exp': 0},
        ]
        p.data['vision_cards'] = [dict(c) for c in owned]
        full_rows = p.vision_card_rows()
        self.assertEqual(len(full_rows), 2)
        partial_rows = [dict(full_rows[0])]
        mix_calls = {'5J14x3Qz'}

        def _fake_inner(spec, *args, **kwargs):
            rid = kwargs.get('reply_id')
            out = {'2Xi0wuGA': [dict(r) for r in partial_rows],
                   '4hPYneL3': [dict(r) for r in partial_rows]}
            if rid in mix_calls:
                out['oh5yce1m'] = [{'gXb32xzQ': '1001'}]
            return out

        orig_cs = cs.reply_pipeline
        import ffbe_pipeline as _pl_mod
        _had_pl_pipeline = hasattr(_pl_mod, 'reply_pipeline')
        orig_pl = getattr(_pl_mod, 'reply_pipeline', None)
        buf = _io.StringIO()
        try:
            cs.reply_pipeline = _fake_inner
            with contextlib.redirect_stdout(buf):
                jp_compat.install_vision_card_live_sync(None)
            for reply_id in ('jnw49dUq', '3ekgi8bh'):
                out = cs.reply_pipeline({}, reply_id=reply_id, plaintext='{}',
                                        mid=None, spec_key=None)
                self.assertIsInstance(out, dict)
                self.assertEqual(out.get('2Xi0wuGA'), full_rows, reply_id)
                self.assertEqual([str(r.get('gXb32xzQ')) for r in out['2Xi0wuGA']],
                                 ['1001', '2001'])
            # Non-empty mix reply must not carry a mode-0 2Xi0wuGA list.
            mix_out = cs.reply_pipeline({}, reply_id='5J14x3Qz', plaintext='{}',
                                        mid=None, spec_key=None)
            self.assertIn('oh5yce1m', mix_out)
            self.assertNotIn('2Xi0wuGA', mix_out)
            # Empty owned list normalizes to [] instead of retaining partial data.
            p.data['vision_cards'] = []
            empty_out = cs.reply_pipeline({}, reply_id='jnw49dUq', plaintext='{}',
                                          mid=None, spec_key=None)
            self.assertEqual(empty_out.get('2Xi0wuGA'), [])
            # Missing player must not raise and must fail closed by
            # dropping the unverified partial 2Xi0wuGA.
            fp.State.player = None
            try:
                no_player_out = cs.reply_pipeline({}, reply_id='jnw49dUq', plaintext='{}',
                                                  mid=None, spec_key=None)
                self.assertIsInstance(no_player_out, dict)
                self.assertNotIn('2Xi0wuGA', no_player_out)
            finally:
                fp.State.player = p
            # vision_card_rows() raising must also fail closed.
            orig_rows_fn = p.vision_card_rows

            def _raising_rows():
                raise RuntimeError('vision_card_rows failure')

            p.vision_card_rows = _raising_rows
            try:
                exc_out = cs.reply_pipeline({}, reply_id='jnw49dUq', plaintext='{}',
                                            mid=None, spec_key=None)
                self.assertIsInstance(exc_out, dict)
                self.assertNotIn('2Xi0wuGA', exc_out)
            finally:
                p.vision_card_rows = orig_rows_fn
            # Non-list vision_card_rows() return must also fail closed.
            p.vision_card_rows = lambda: {'not': 'a-list'}
            try:
                bad_type_out = cs.reply_pipeline({}, reply_id='jnw49dUq', plaintext='{}',
                                                 mid=None, spec_key=None)
                self.assertIsInstance(bad_type_out, dict)
                self.assertNotIn('2Xi0wuGA', bad_type_out)
            finally:
                p.vision_card_rows = orig_rows_fn
        finally:
            cs.reply_pipeline = orig_cs
            if _had_pl_pipeline:
                _pl_mod.reply_pipeline = orig_pl
            else:
                delattr(_pl_mod, 'reply_pipeline')


    def test_v029_final2_removed_recheck_fails_closed(self):
        import contextlib
        import io as _io
        p = _fresh_player()
        vid, _master = self._vc_master()
        owned = [
            {'user_vc_id': '1001', 'vc_id': vid, 'level': 1, 'exp': 0, 'total_exp': 0},
            {'user_vc_id': '2001', 'vc_id': vid, 'level': 1, 'exp': 0, 'total_exp': 0},
            {'user_vc_id': '3001', 'vc_id': vid, 'level': 1, 'exp': 0, 'total_exp': 0},
        ]

        def _fake_inner(spec, *args, **kwargs):
            cards = p.data.get('vision_cards') or []
            p.data['vision_cards'] = [dict(c) for c in cards[:-1]]
            return {'keepKey': 'ok', '2Xi0wuGA': [{'gXb32xzQ': '1001'}]}

        orig_cs = cs.reply_pipeline
        import ffbe_pipeline as _pl_mod
        _had_pl_pipeline = hasattr(_pl_mod, 'reply_pipeline')
        orig_pl = getattr(_pl_mod, 'reply_pipeline', None)
        orig_rows_fn = p.vision_card_rows
        buf = _io.StringIO()
        try:
            cs.reply_pipeline = _fake_inner
            with contextlib.redirect_stdout(buf):
                jp_compat.install_vision_card_live_sync(None)

            def _reset_cards():
                p.data['vision_cards'] = [dict(c) for c in owned]

            # Normal removed path: re-read returns the remaining two cards.
            _reset_cards()
            out = cs.reply_pipeline({}, reply_id='jnw49dUq', plaintext='{}',
                                    mid=None, spec_key=None)
            self.assertEqual(out.get('keepKey'), 'ok')
            self.assertEqual([str(r.get('gXb32xzQ')) for r in out['2Xi0wuGA']],
                             ['1001', '2001'])

            # Exception on the removed-path re-read must fail closed.
            _reset_cards()

            def _raising_rows():
                raise RuntimeError('vision_card_rows failure')

            p.vision_card_rows = _raising_rows
            try:
                exc_out = cs.reply_pipeline({}, reply_id='jnw49dUq', plaintext='{}',
                                            mid=None, spec_key=None)
            finally:
                p.vision_card_rows = orig_rows_fn
            self.assertIsInstance(exc_out, dict)
            self.assertEqual(exc_out.get('keepKey'), 'ok')
            self.assertNotIn('2Xi0wuGA', exc_out)

            # Non-list returns (dict / None) on the removed-path re-read.
            for bad in ({'not': 'a-list'}, None):
                _reset_cards()
                p.vision_card_rows = lambda bad=bad: bad
                try:
                    bad_out = cs.reply_pipeline({}, reply_id='jnw49dUq', plaintext='{}',
                                                mid=None, spec_key=None)
                finally:
                    p.vision_card_rows = orig_rows_fn
                self.assertIsInstance(bad_out, dict)
                self.assertEqual(bad_out.get('keepKey'), 'ok')
                self.assertNotIn('2Xi0wuGA', bad_out)
        finally:
            p.vision_card_rows = orig_rows_fn
            cs.reply_pipeline = orig_cs
            if _had_pl_pipeline:
                _pl_mod.reply_pipeline = orig_pl
            else:
                delattr(_pl_mod, 'reply_pipeline')


    def test_v029_known_mst_same_size_mtime_change_purges_index_cache_and_stale_dupe(self):
        import contextlib
        import io as _io
        import tempfile
        import jp_korean
        bname = 'Ver66_NCPTw2p0.dat'
        token = 'NCPTw2p0'
        size = 241650
        with tempfile.TemporaryDirectory() as td:
            root = pathlib.Path(td)
            files = root / 'files'
            files.mkdir()
            dat = files / bname
            dat.write_bytes(b'A' * size)
            fixed_ns = 1_700_000_000_000_000_000
            os.utime(dat, ns=(fixed_ns, fixed_ns))
            jp_korean.invalidate_stale_mst_indexes(files)
            idx = files / (bname + '.i')
            idx2 = files / (token + '.i')
            idx.write_text('idx', encoding='utf-8')
            idx2.write_text('idx2', encoding='utf-8')
            cache_dir = root / 'cache' / 'fastdecode_v1'
            cache_dir.mkdir(parents=True)
            cache_file = cache_dir / (
                bname + '_1a2b3c4d_' + str(size) + '_' + str(fixed_ns // 1000000) + '_deadbeef.txt')
            cache_tmp = cache_dir / (cache_file.name + '.1.tmp')
            cache_file.write_text('stale', encoding='utf-8')
            cache_tmp.write_text('stale', encoding='utf-8')
            ffbe_mst = files / 'ffbe' / 'mst'
            ffbe_mst.mkdir(parents=True)
            stale_dupe = ffbe_mst / bname
            stale_dupe.write_bytes(b'B' * size)
            # Stale duplicate: not newer than the root copy (root wins ties).
            os.utime(stale_dupe, ns=(fixed_ns, fixed_ns))
            # Same size + same mtime replacement (known modified token must still hash).
            dat.write_bytes(b'C' * size)
            os.utime(dat, ns=(fixed_ns, fixed_ns))
            buf = _io.StringIO()
            with contextlib.redirect_stdout(buf):
                res = jp_korean.invalidate_stale_mst_indexes(files)
            self.assertGreaterEqual(res.get('invalidated', 0), 1)
            self.assertFalse(idx.exists())
            self.assertFalse(idx2.exists())
            self.assertFalse(cache_file.exists())
            self.assertFalse(cache_tmp.exists())
            self.assertFalse(stale_dupe.exists())
            self.assertTrue(dat.is_file())


    # ---- v0.2.9 polish fixes (audit revise 6 findings) ----
    def _mst_stamp_case(self, duplicate_mtime_delta_ns=0):
        import contextlib
        import io as _io
        import tempfile
        import jp_korean
        td = tempfile.TemporaryDirectory()
        self.addCleanup(td.cleanup)
        root = pathlib.Path(td.name)
        files = root / 'files'
        files.mkdir()
        bname = 'Ver66_NCPTw2p0.dat'
        size = 1024
        dat = files / bname
        fixed_ns = 1_700_000_000_000_000_000
        dat.write_bytes(b'A' * size)
        os.utime(dat, ns=(fixed_ns, fixed_ns))
        with contextlib.redirect_stdout(_io.StringIO()):
            jp_korean.invalidate_stale_mst_indexes(files)
        ffbe_mst = files / 'ffbe' / 'mst'
        ffbe_mst.mkdir(parents=True)
        dupe = ffbe_mst / bname
        dupe.write_bytes(b'B' * size)
        os.utime(dupe, ns=(fixed_ns + duplicate_mtime_delta_ns,
                           fixed_ns + duplicate_mtime_delta_ns))
        dat.write_bytes(b'C' * size)
        os.utime(dat, ns=(fixed_ns, fixed_ns))
        return files, dat, dupe, jp_korean

    def test_v029_mst_newest_ffbe_duplicate_preserved(self):
        import contextlib
        import io as _io
        files, dat, dupe, jp_korean = self._mst_stamp_case(10_000_000_000)
        with contextlib.redirect_stdout(_io.StringIO()):
            res = jp_korean.invalidate_stale_mst_indexes(files)
        self.assertGreaterEqual(res.get('invalidated', 0), 1)
        self.assertEqual(res.get('duplicates_unlinked', 0), 0)
        self.assertTrue(dupe.is_file(), 'strictly newer ffbe/mst copy must be preserved')
        self.assertTrue(dat.is_file())

    def test_v029_mst_older_and_equal_ffbe_duplicates_removed(self):
        import contextlib
        import io as _io
        for delta in (-10_000_000_000, 0):
            files, dat, dupe, jp_korean = self._mst_stamp_case(delta)
            with contextlib.redirect_stdout(_io.StringIO()):
                res = jp_korean.invalidate_stale_mst_indexes(files)
            self.assertEqual(res.get('duplicates_unlinked', 0), 1, delta)
            self.assertFalse(dupe.exists(), delta)
            self.assertTrue(dat.is_file(), delta)

    def test_v029_mst_duplicate_unlink_failure_is_retried(self):
        import contextlib
        import io as _io
        files, dat, dupe, jp_korean = self._mst_stamp_case(-10_000_000_000)
        orig_unlink = pathlib.Path.unlink
        state = {'failed': False}

        def _maybe_fail(self, *args, **kwargs):
            if (not state['failed'] and self.name == dupe.name
                    and self.parent.name == 'mst'):
                state['failed'] = True
                raise OSError('simulated busy duplicate')
            return orig_unlink(self, *args, **kwargs)

        pathlib.Path.unlink = _maybe_fail
        try:
            with contextlib.redirect_stdout(_io.StringIO()):
                res1 = jp_korean.invalidate_stale_mst_indexes(files)
        finally:
            pathlib.Path.unlink = orig_unlink
        self.assertTrue(state['failed'])
        self.assertEqual(res1.get('duplicates_unlinked', 0), 0)
        self.assertTrue(dupe.is_file())
        with contextlib.redirect_stdout(_io.StringIO()):
            res2 = jp_korean.invalidate_stale_mst_indexes(files)
        self.assertEqual(res2.get('duplicates_unlinked', 0), 1)
        self.assertFalse(dupe.exists())

    def test_v029_mst_stamp_stores_full_sha256_and_recomputes_legacy_sha16(self):
        import contextlib
        import hashlib
        import io as _io
        import tempfile
        import jp_korean
        with tempfile.TemporaryDirectory() as td:
            files = pathlib.Path(td) / 'files'
            files.mkdir()
            bname = 'Ver66_ZzZzZzZz.dat'
            size = 512
            dat = files / bname
            dat.write_bytes(b'Q' * size)
            fixed_ns = 1_700_000_000_000_000_000
            os.utime(dat, ns=(fixed_ns, fixed_ns))
            legacy = {bname: {'size': size, 'mtime_ns': fixed_ns,
                              'sha16': '0123456789abcdef'}}
            (files / '.mst_dat_stamps.json').write_text(
                json.dumps(legacy), encoding='utf-8')
            with contextlib.redirect_stdout(_io.StringIO()):
                res = jp_korean.invalidate_stale_mst_indexes(files)
            self.assertGreaterEqual(res.get('invalidated', 0), 1)
            stamps = json.loads((files / '.mst_dat_stamps.json').read_text(encoding='utf-8'))
            ent = stamps[bname]
            self.assertNotIn('sha16', ent)
            want = hashlib.sha256(dat.read_bytes()).hexdigest()
            self.assertEqual(ent.get('sha256'), want)
            self.assertEqual(len(ent.get('sha256')), 64)
            self.assertEqual(jp_korean._dat_sha256(dat), want)

    def _crash_guard_source(self):
        return (ROOT / 'build' / 'static_patch' / 'src' / 'jp_crash_guards.c').read_text(
            encoding='utf-8')

    def test_v029_crash_guard_mapless_fail_closed_and_merged_vma_model(self):
        src = self._crash_guard_source()
        self.assertIn('#define CG_VMA_SNAP_CAP 256', src)
        self.assertIn('if (s->n > 0 && l <= s->hi[s->n - 1])', src)
        self.assertIn('static int cg_snap_readable(', src)
        self.assertIn('return cg_range_readable(addr, n);', src)
        self.assertIn('return cg_maps_readable(a, a + n);', src)
        # maps unreadable / truncated snapshot must never fall back to mincore-only.
        self.assertNotIn('? cg_mem_ok((const void *)(ptr)', src)
        self.assertIn('if (ferror(f)) s->truncated = 1;', src)
        self.assertIn('if (!f) return 0;', src)
        self.assertIn('return cg_range_readable(first, end - first);', src)
        # Python model of the merged readable intervals verifies multi-VMA crossing.
        intervals = [(0x10000, 0x11000), (0x11000, 0x12000)]
        merged = []
        for lo, hi in intervals:
            if merged and lo <= merged[-1][1]:
                merged[-1] = (merged[-1][0], max(merged[-1][1], hi))
            else:
                merged.append((lo, hi))
        a, end = 0x10ff8, 0x10ff8 + 16
        self.assertTrue(any(a >= lo and end <= hi for lo, hi in merged))

    def test_v029_crash_guard_oversized_list_stops_without_child_deref(self):
        src = self._crash_guard_source()
        marker = 'if (n > 4096) {'
        pos = src.index(marker)
        branch = src[pos:src.index('if (!CG_SNAP_READABLE(begin, (size_t)(end - begin)))', pos)]
        self.assertIn('c->x[0] = 0;', branch)
        self.assertIn('return 1;', branch)
        self.assertNotIn('end - sizeof(uintptr_t)', branch)
        self.assertNotIn('return 0;', branch)

    def _mst_root_only(self, t0=1_700_000_000_000_000_000, size=1024):
        import contextlib
        import io as _io
        import tempfile
        import jp_korean
        td = tempfile.TemporaryDirectory()
        self.addCleanup(td.cleanup)
        files = pathlib.Path(td.name) / 'files'
        files.mkdir()
        bname = 'Ver66_NCPTw2p0.dat'
        dat = files / bname
        dat.write_bytes(b'A' * size)
        os.utime(dat, ns=(t0, t0))
        with contextlib.redirect_stdout(_io.StringIO()):
            jp_korean.invalidate_stale_mst_indexes(files)
        return files, dat, bname, jp_korean

    def _mst_run(self, jp_korean, files, **kw):
        import contextlib
        import io as _io
        with contextlib.redirect_stdout(_io.StringIO()):
            return jp_korean.invalidate_stale_mst_indexes(files, **kw)

    def test_v029_mst_mtime_only_reversal_both_directions_and_tie(self):
        t0 = 1_700_000_000_000_000_000
        size = 1024
        # dup newer (1700000010) -> root newer (1700000020): invalidate & unlink dup
        files, dat, bname, jp = self._mst_root_only(t0, size)
        dup = files / 'ffbe' / 'mst' / bname
        dup.parent.mkdir(parents=True)
        dup.write_bytes(b'B' * size)
        os.utime(dup, ns=(t0 + 10_000_000_000, t0 + 10_000_000_000))
        dat.write_bytes(b'C' * size)
        os.utime(dat, ns=(t0, t0))
        res = self._mst_run(jp, files)
        self.assertEqual(res['duplicates_unlinked'], 0)
        self.assertTrue(dup.is_file())
        os.utime(dat, ns=(t0 + 20_000_000_000, t0 + 20_000_000_000))
        res = self._mst_run(jp, files)
        self.assertGreaterEqual(res['invalidated'], 1)
        self.assertEqual(res['duplicates_unlinked'], 1)
        self.assertFalse(dup.exists())

        # root newer -> dup newer (same content so dup survives): invalidate
        files, dat, bname, jp = self._mst_root_only(t0 + 20_000_000_000, size)
        dup = files / 'ffbe' / 'mst' / bname
        dup.parent.mkdir(parents=True)
        dup.write_bytes(b'A' * size)
        os.utime(dup, ns=(t0, t0))
        self._mst_run(jp, files)
        os.utime(dat, ns=(t0 - 1_000_000_000, t0 - 1_000_000_000))
        res = self._mst_run(jp, files)
        self.assertGreaterEqual(res['invalidated'], 1)
        self.assertEqual(res['duplicates_unlinked'], 0)
        self.assertTrue(dup.is_file())

        # tie (root wins) -> dup +500ms newer (dup wins): invalidate, preserve
        files, dat, bname, jp = self._mst_root_only(t0, size)
        dup = files / 'ffbe' / 'mst' / bname
        dup.parent.mkdir(parents=True)
        dup.write_bytes(b'A' * size)
        os.utime(dup, ns=(t0, t0))
        self._mst_run(jp, files)
        os.utime(dup, ns=(t0 + 500_000_000, t0 + 500_000_000))
        res = self._mst_run(jp, files)
        self.assertGreaterEqual(res['invalidated'], 1)
        self.assertEqual(res['duplicates_unlinked'], 0)
        self.assertTrue(dup.is_file())

        # dup newer -> tie (root wins): invalidate & unlink differing dup
        files, dat, bname, jp = self._mst_root_only(t0, size)
        dup = files / 'ffbe' / 'mst' / bname
        dup.parent.mkdir(parents=True)
        dup.write_bytes(b'B' * size)
        os.utime(dup, ns=(t0 + 10_000_000_000, t0 + 10_000_000_000))
        self._mst_run(jp, files)
        os.utime(dup, ns=(t0, t0))
        res = self._mst_run(jp, files)
        self.assertGreaterEqual(res['invalidated'], 1)
        self.assertEqual(res['duplicates_unlinked'], 1)
        self.assertFalse(dup.exists())

    def test_v029_mst_delete_success_next_scan_not_reinvalidated(self):
        t0 = 1_700_000_000_000_000_000
        size = 1024
        files, dat, bname, jp = self._mst_root_only(t0, size)
        dup = files / 'ffbe' / 'mst' / bname
        dup.parent.mkdir(parents=True)
        dup.write_bytes(b'B' * size)
        os.utime(dup, ns=(t0 - 10_000_000_000, t0 - 10_000_000_000))
        dat.write_bytes(b'C' * size)
        os.utime(dat, ns=(t0, t0))
        res1 = self._mst_run(jp, files)
        self.assertEqual(res1['duplicates_unlinked'], 1)
        self.assertFalse(dup.exists())
        res2 = self._mst_run(jp, files, force_hash=True)
        self.assertEqual(res2['invalidated'], 0)
        self.assertEqual(res2['duplicates_unlinked'], 0)
        res3 = self._mst_run(jp, files)
        self.assertEqual(res3['invalidated'], 0)

    def test_v029_mst_new_duplicate_delete_with_index_fail_retries_next_scan(self):
        import tempfile
        from unittest import mock
        import pathlib as _pl
        import jp_korean
        t0 = 1_700_000_000_000_000_000
        size = 1024
        bname = 'Ver66_NCPTw2p0.dat'
        token = 'NCPTw2p0'
        td = tempfile.TemporaryDirectory()
        self.addCleanup(td.cleanup)
        root = _pl.Path(td.name)
        files = root / 'files'
        files.mkdir()
        dat = files / bname
        dat.write_bytes(b'A' * size)
        os.utime(dat, ns=(t0, t0))
        self._mst_run(jp_korean, files)
        # Duplicate appears only after the initial stamp (no ffbe/mst key in prev_stamps).
        dup = files / 'ffbe' / 'mst' / bname
        dup.parent.mkdir(parents=True)
        dup.write_bytes(b'B' * size)
        os.utime(dup, ns=(t0 - 10_000_000_000, t0 - 10_000_000_000))
        idx = files / (token + '.i')
        idx.write_bytes(b'idx')
        cache_dir = root / 'cache' / 'fastdecode_v1'
        cache_dir.mkdir(parents=True)
        cache_file = cache_dir / (bname + '_deadbeef_1024_1_0.txt')
        cache_file.write_text('stale', encoding='utf-8')
        # Root content change triggers invalidation; duplicate is stale and deleted.
        dat.write_bytes(b'C' * size)
        os.utime(dat, ns=(t0, t0))
        orig_unlink = pathlib.Path.unlink
        state = {'fail': True}

        def flaky_unlink(self_path, *a, **kw):
            name = _pl.Path(self_path).name
            if state['fail'] and name in (token + '.i', cache_file.name):
                raise PermissionError('in-use')
            return orig_unlink(self_path, *a, **kw)

        with mock.patch.object(pathlib.Path, 'unlink', flaky_unlink):
            res1 = self._mst_run(jp_korean, files)
        self.assertGreaterEqual(res1['invalidated'], 1)
        self.assertEqual(res1['duplicates_unlinked'], 1)
        self.assertFalse(dup.exists())
        self.assertTrue(idx.is_file())
        self.assertTrue(cache_file.is_file())
        state['fail'] = False
        res2 = self._mst_run(jp_korean, files)
        self.assertGreaterEqual(res2['invalidated'], 1)
        self.assertFalse(idx.exists())
        self.assertFalse(cache_file.exists())
        res3 = self._mst_run(jp_korean, files)
        self.assertEqual(res3['invalidated'], 0)
        self.assertEqual(res3['duplicates_unlinked'], 0)

    def test_v029_mst_partial_delete_failure_retries_next_scan(self):
        import tempfile
        from unittest import mock
        import jp_korean
        t0 = 1_700_000_000_000_000_000
        size = 1024
        for bname in ('Ver66_NCPTw2p0.dat', 'Ver6_bMKn67IS.dat'):
            token = bname.rsplit('_', 1)[-1].split('.', 1)[0]
            with self.subTest(token=token):
                td = tempfile.TemporaryDirectory()
                self.addCleanup(td.cleanup)
                files = pathlib.Path(td.name) / 'files'
                files.mkdir()
                dat = files / bname
                dat.write_bytes(b'A' * size)
                os.utime(dat, ns=(t0, t0))
                dup = files / 'ffbe' / 'mst' / bname
                dup.parent.mkdir(parents=True)
                dup.write_bytes(b'B' * size)
                os.utime(dup, ns=(t0 + 500_000_000, t0 + 500_000_000))
                self._mst_run(jp_korean, files)
                idx = files / (token + '.i')
                idx.write_bytes(b'idx')
                os.utime(idx, ns=(t0 + 1_000_000_000, t0 + 1_000_000_000))
                os.utime(dat, ns=(t0 + 500_000_100, t0 + 500_000_100))
                orig_unlink = pathlib.Path.unlink
                state = {'fail': True}

                def flaky_unlink(self_path, *a, **kw):
                    if state['fail'] and pathlib.Path(self_path).name == token + '.i':
                        state['fail'] = False
                        raise PermissionError('in-use')
                    return orig_unlink(self_path, *a, **kw)

                with mock.patch.object(pathlib.Path, 'unlink', flaky_unlink):
                    res1 = self._mst_run(jp_korean, files)
                self.assertGreaterEqual(res1['invalidated'], 1)
                self.assertEqual(res1['duplicates_unlinked'], 1)
                self.assertFalse(dup.exists())
                self.assertTrue(idx.is_file())
                res2 = self._mst_run(jp_korean, files)
                self.assertGreaterEqual(res2['invalidated'], 1)
                self.assertFalse(idx.exists())
                res3 = self._mst_run(jp_korean, files)
                self.assertEqual(res3['invalidated'], 0)

    def test_v029_mst_c_loader_nanosecond_mtime_compare_synced(self):
        import hashlib
        root = ROOT
        rels = ('build/static_patch/src/jp_offline_loading.c',
                'build/out/ios_stage/src/jp_offline_loading.c')
        hashes = {hashlib.sha256((root / rel).read_bytes()).hexdigest() for rel in rels}
        self.assertEqual(len(hashes), 1, rels)
        src = (root / rels[0]).read_text(encoding='utf-8')
        self.assertIn('static int cmp_mtime_ns(const struct stat *a, const struct stat *b)', src)
        self.assertIn('a->st_mtim.tv_nsec != b->st_mtim.tv_nsec', src)
        self.assertIn('a->st_mtimespec.tv_nsec != b->st_mtimespec.tv_nsec', src)
        self.assertIn('cmp_mtime_ns(&fs, &cs) >= 0', src)
        self.assertNotIn('fs.st_mtime >= cs.st_mtime', src)

    def test_v029_ios_generated_headers_update_and_sources_synced(self):
        root = ROOT
        for rel in ('build/out/ios_static_patch/gen/exvkr_sites.h',
                    'build/out/ios_stage/src/gen/exvkr_sites.h'):
            text = (root / rel).read_text(encoding='utf-8')
            self.assertNotIn('kind 27 branch (15000)', text, rel)
            self.assertIn('kind 27 branch (6000)', text, rel)
        report = (root / 'build/out/ios_static_patch/report.json').read_text(encoding='utf-8')
        self.assertNotIn('kind 27 branch (15000)', report)
        import hashlib
        for rels in (
            ('build/engine_overlay/jp_korean.py',
             'build/out/ios_stage/engine_app/jp_korean.py',
             'build/out/ios_engine_runtime/app/jp_korean.py'),
            ('build/static_patch/src/jp_crash_guards.c',
             'build/out/ios_stage/src/jp_crash_guards.c'),
        ):
            hashes = {hashlib.sha256((root / rel).read_bytes()).hexdigest() for rel in rels}
            self.assertEqual(len(hashes), 1, rels)


if __name__ == '__main__':
    unittest.main()
