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
        jp_compat._mail_orphan_reward = lambda player, row: (mailed.append(dict(row)), True)[1]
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
        self.assertIn('if (err == ENOSYS || err == EPERM) return -1;', src)
        self.assertIn('return cg_range_readable(a, n);', src)
        self.assertIn('return cg_snap_readable(snap, addr, n);', src)
        self.assertIn('if (rc >= 0) return rc;', src)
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
        branch = src[pos:src.index('if (cg_node_on_enter_check_children(self, begin, end, &hits))', pos)]
        self.assertNotIn('*(uintptr_t *)', branch)
        self.assertIn('if (!CG_SNAP_READABLE(begin, (size_t)(end - begin)))', src)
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


    # ---- v0.2.9.1 (RC4) regression fixes ----
    def test_v0291_gacha_authored_ff_series_banner_art_matches_jp_banner_art(self):
        authored = json.loads((OVERLAY_DIR / 'gacha_authored.json').read_text(encoding='utf-8'))
        art = json.loads((OVERLAY_DIR / 'jp_banner_art.json').read_text(encoding='utf-8'))['art']
        self.assertEqual(len(authored['banners']), 157)
        matched = 0
        for banner in authored['banners']:
            bid = str(banner['id'])
            if bid in ('99100014', '99200000'):
                continue
            for field, suffix in (('banner', 'list'), ('detail_banner', 'detail')):
                fname = (banner.get('art') or {}).get(field)
                self.assertIn(fname, art, f'{bid}.{field} missing from jp_banner_art: {fname!r}')
                path = str(art[fname].get('path') or '')
                self.assertTrue(
                    path.endswith(f'/{bid}_{suffix}.png'),
                    f'{bid}.{field} misassigned: {fname!r} -> {path!r}')
                matched += 1
        self.assertEqual(matched, 310)
        by_id = {str(b['id']): b for b in authored['banners']}
        for bid in ('99210001', '99210002', '99210003', '99210004'):
            for field, suffix in (('banner', 'list'), ('detail_banner', 'detail')):
                fname = by_id[bid]['art'][field]
                self.assertTrue(str(art[fname]['path']).endswith(f'/{bid}_{suffix}.png'),
                                (bid, field, fname, art[fname]['path']))

    def test_empress_units_only_grant_once(self):
        p = _fresh_player()
        p.data['progress'] = {}
        p.data['vengeful_clears'] = {'9630603': {'units': ['100001'], 'claimed': []}}
        self.assertTrue(jp_compat._backfill_empress_recipe(p))
        self.assertTrue(p.data['exvius_craft']['books']['1000000344'])
        self.assertFalse(jp_compat._backfill_empress_recipe(p))
        self.assertEqual(p.data['exvius_mission_1x4_claims'].count('9630603:recipe_1000000344'), 1)
        self.assertEqual(p.data['vengeful_clears']['9630603']['claimed'], ['963060303'])

    def test_empress_integer_key_fallback(self):
        for source in ('vengeful_clears', 'cleared_challenges'):
            with self.subTest(source=source):
                p = _fresh_player()
                p.data['progress'] = {}
                if source == 'vengeful_clears':
                    p.data[source] = {9630603: {'units': ['100001'], 'claimed': []}}
                else:
                    p.data['progress'][source] = {'9630603': None, 9630603: ['963060303']}
                self.assertTrue(jp_compat._backfill_empress_recipe(p))
                self.assertTrue(p.data['exvius_craft']['books']['1000000344'])
                self.assertFalse(jp_compat._backfill_empress_recipe(p))

    def test_empress_empty_vengeful_state_is_not_clear(self):
        p = _fresh_player()
        p.data['progress'] = {'cleared_challenges': {'9630603': ['  ', None]}}
        p.data['vengeful_clears'] = {'9630603': {'units': [], 'claimed': []}}
        self.assertFalse(jp_compat._backfill_empress_recipe(p))
        self.assertFalse(p.data.get('exvius_craft', {}).get('books', {}).get('1000000344'))
        self.assertFalse(p.data['vengeful_clears']['9630603']['claimed'])

    def test_empress_challenge_tier_only_grants(self):
        p = _fresh_player()
        p.data['progress'] = {'cleared_challenges': {'9630603': ['963060303']}}
        self.assertTrue(jp_compat._backfill_empress_recipe(p))
        self.assertTrue(p.data['exvius_craft']['books']['1000000344'])
        self.assertFalse(jp_compat._backfill_empress_recipe(p))

    def test_empress_owned_book_is_not_clear(self):
        p = _fresh_player()
        p.data['progress'] = {}
        p.data['exvius_craft'] = {'books': {'1000000344': 1}}
        p.data.pop('exvius_mission_1x4_claims', None)
        self.assertFalse(jp_compat._backfill_empress_recipe(p))
        self.assertNotIn('exvius_mission_1x4_claims', p.data)
        self.assertNotIn('9630603', p.data.get('vengeful_clears', {}))

    def test_empress_9630703_claims_only_no_duplicate(self):
        for key in ('9630703', '9630703:0'):
            p = _fresh_player()
            p.data['progress'] = {}
            p.data['exvius_mission_1x4_claims'] = {key: True}
            self.assertFalse(jp_compat._backfill_empress_recipe(p))
            self.assertEqual(p.data['exvius_mission_1x4_claims'], [key])
            self.assertFalse(p.data.get('exvius_craft', {}).get('books', {}).get('1000000507'))

    def test_v0291_9630603_recipe_realtime_backfill_and_no_double_grant(self):
        import contextlib
        import io as _io
        p = _fresh_player()
        out = er.repeat_challenge_rewards({'09HRWXDf': [{}]}, '9630603', _clear_req('9630603'))
        self.assertIsInstance(out, dict)
        books = (p.data.get('exvius_craft') or {}).get('books') or {}
        self.assertTrue(books.get('1000000344'), 'first clear must grant 60:1000000344')
        self.assertIn('ZrDPm3j5', out)
        self.assertEqual(out['ZrDPm3j5'], p.recipe_book_rows())
        self.assertGreaterEqual(p.item_count(20, '1209001426'), 300)
        claims = p.data.get('exvius_mission_1x4_claims') or []
        self.assertIn('9630603:recipe_1000000344', [str(c) for c in claims])
        vc = (p.data.get('vengeful_clears') or {}).get('9630603') or {}
        self.assertIn('963060303', [str(x) for x in (vc.get('claimed') or [])])
        # A later 12-unit USC clear must not grant the same recipe again.
        party_ids = [str(9000 + i) for i in range(12)]
        buf = _io.StringIO()
        with contextlib.redirect_stdout(buf):
            granted = jp_compat.award_unit_series_challenges(
                p, '9630603', party_unit_ids=party_ids)
        self.assertFalse(
            any(int(r.get('kind', 0)) == 60 and str(r.get('id')) == '1000000344'
                for r in granted or []),
            f'9630603 recipe double-granted by USC: {granted}')
        self.assertEqual(claims.count('9630603:recipe_1000000344'), 1)

        # Backfill: one-shot, idempotent, marks USC tier claimed.
        p2 = _fresh_player()
        p2.data.setdefault('progress', {}).setdefault('cleared_missions', []).append('9630603')
        self.assertTrue(jp_compat._backfill_empress_recipe(p2))
        self.assertTrue((p2.data.get('exvius_craft') or {}).get('books', {}).get('1000000344'))
        self.assertIn('9630603:recipe_1000000344',
                      [str(c) for c in p2.data.get('exvius_mission_1x4_claims') or []])
        vc2 = (p2.data.get('vengeful_clears') or {}).get('9630603') or {}
        self.assertIn('963060303', [str(x) for x in (vc2.get('claimed') or [])])
        self.assertFalse(jp_compat._backfill_empress_recipe(p2))
        self.assertEqual(
            len([str(c) for c in p2.data.get('exvius_mission_1x4_claims') or []
                 if str(c) == '9630603:recipe_1000000344']), 1)
        granted2 = jp_compat.award_unit_series_challenges(
            p2, '9630603', party_unit_ids=party_ids)
        self.assertFalse(
            any(int(r.get('kind', 0)) == 60 and str(r.get('id')) == '1000000344'
                for r in granted2 or []),
            f'backfilled 9630603 recipe double-granted by USC: {granted2}')

        # Orphan/mail path: recorded once, never re-mailed, returns False.
        p3 = _fresh_player()
        p3.data.setdefault('progress', {}).setdefault('cleared_missions', []).append('9630603')
        mailed = []
        orig_mail = jp_compat._mail_orphan_reward
        jp_compat._mail_orphan_reward = lambda player, row: (mailed.append(dict(row)), True)[1]
        try:
            p3._can_credit = lambda row: False
            self.assertFalse(jp_compat._backfill_empress_recipe(p3))
            self.assertEqual(len(mailed), 1)
            self.assertFalse(jp_compat._backfill_empress_recipe(p3))
            self.assertEqual(len(mailed), 1)
            self.assertEqual(
                [str(c) for c in p3.data.get('exvius_mission_1x4_claims') or []
                 if str(c) == '9630603:recipe_1000000344'], ['9630603:recipe_1000000344'])
            self.assertTrue(p3.dirty)
        finally:
            jp_compat._mail_orphan_reward = orig_mail

    def test_v0291_bilka_gl_ex_class_up_chain_rollback_and_recipe_filter(self):
        import contextlib
        import io as _io
        import zipfile
        pack = ROOT.parent / 'packs' / 'jpkr-ko-master-r3.zip'
        self.assertTrue(pack.is_file(), f'master pack missing: {pack}')
        table_specs = (
            ('F_UNIT_MST.ndjson', '3HriTp6B', '3HriTp6B'),
            ('F_NV_EX_CLASS_UP_MST.ndjson', None, None),
            ('F_RECIPE_BOOK_MST.ndjson', 'staFu8U1', 'staFu8U1'),
            ('F_VISION_CARD_MST.ndjson', '5giCMUd2', '5giCMUd2'),
            ('F_IMPORTANT_ITEM_MST.ndjson', '2dfixko3', '2dfixko3'),
            ('F_ITEM_MST.ndjson', 'tL6G9egd', 'tL6G9egd'),
            ('F_EQUIP_ITEM_MST.ndjson', 'J1YX9kmM', 'J1YX9kmM'),
            ('F_MATERIA_MST.ndjson', 'H5jBL0Vf', 'H5jBL0Vf'),
        )
        keys = [(fname, key_token) for fname, _key, key_token in table_specs]
        saved = {k: ps._TABLES.get(k) for k in keys}
        present = {k: k in ps._TABLES for k in keys}
        with zipfile.ZipFile(pack) as zf:
            for fname, key_token, _key in table_specs:
                rows = [json.loads(line) for line in
                        zf.read('static/mst_decoded/' + fname).decode('utf-8').splitlines()
                        if line.strip()]
                if key_token:
                    ps._TABLES[(fname, key_token)] = {
                        str(r.get(key_token, '')): r for r in rows}
                else:
                    ps._TABLES[(fname, key_token)] = {'__rows__': rows}
        try:
            sh = sys.modules['exvius_actions_shops']

            def _ex_call(uid, costs, *, wrap_rows=None):
                req = json.dumps({'14vWb7kX': [{
                    'og2GHy49': str(uid), 'KCk8u0am': costs, 'Knra4I19': '0'}]})
                orig_rows = sh._rows
                if wrap_rows is not None:
                    sh._rows = wrap_rows
                buf = _io.StringIO()
                note_start = len(fs.NOTES)
                try:
                    with contextlib.redirect_stdout(buf):
                        out = cs.reply_pipeline(
                            {}, reply_id='k6NI9Tm1', plaintext=req,
                            mid=None, spec_key=None)
                finally:
                    sh._rows = orig_rows
                return out, buf.getvalue() + '\n'.join(str(n) for n in fs.NOTES[note_start:])

            # 1) Full EX0 -> EX1 -> EX2 -> EX3 chain on the shipped GL master.
            p = _fresh_player()
            p.add_currency('gil', 5000000)
            p.grant_item(20, 310000910, 1000)
            p.grant_item(20, 293000100, 100)
            unit = p.grant_unit('401021107')
            uid = str(unit['instance_id'])
            self.assertEqual(int(unit.get('nv_ex_level') or 0), 0)

            def vc_count(vid):
                return sum(1 for c in p.data.get('vision_cards') or []
                           if str(c.get('vc_id')) == str(vid))

            out1, log1 = _ex_call(
                uid, '20:310000910:50,20:293000100:1')
            self.assertEqual(int(unit.get('nv_ex_level')), 1)
            self.assertIn('14vWb7kX', out1)
            self.assertEqual(str(out1['14vWb7kX'][0]['og2GHy49']), uid)
            self.assertEqual(vc_count('401003401'), 1)
            self.assertEqual(vc_count('900020101'), 3)
            self.assertIn('unit_ex_class_up: skipped missing recipe_book 1000000326', log1)
            self.assertIn('unit_ex_class_up: skipped missing recipe_book 1000000327', log1)
            books = (p.data.get('exvius_craft') or {}).get('books') or {}
            self.assertFalse(books.get('1000000326'))
            self.assertFalse(books.get('1000000327'))
            self.assertEqual(p.item_count(20, '310000910'), 950)
            self.assertEqual(p.item_count(20, '293000100'), 99)
            self.assertEqual(int(p.currencies.get('gil')), 5000000 - 250000)

            out2, _log2 = _ex_call(
                uid, '20:310000910:100,20:293000100:2')
            self.assertEqual(int(unit.get('nv_ex_level')), 2)
            self.assertIn('14vWb7kX', out2)
            self.assertEqual(str(out2['14vWb7kX'][0]['og2GHy49']), uid)
            self.assertEqual(vc_count('401003401'), 1)
            self.assertEqual(vc_count('900020101'), 3)
            self.assertTrue(any(str(r.get('master_id')) == '906000103'
                                for r in p.data.get('roster') or []))
            self.assertGreaterEqual(p.item_count(23, '110260'), 1)

            out3, _log3 = _ex_call(
                uid, '20:310000910:200,20:293000100:2')
            self.assertEqual(int(unit.get('nv_ex_level')), 3)
            self.assertIn('14vWb7kX', out3)
            self.assertEqual(str(out3['14vWb7kX'][0]['og2GHy49']), uid)
            self.assertEqual(vc_count('401003401'), 2)
            self.assertEqual(vc_count('900020101'), 15)
            self.assertEqual(p.item_count(20, '310000910'), 650)
            self.assertEqual(p.item_count(20, '293000100'), 95)
            self.assertEqual(int(p.currencies.get('gil')), 5000000 - 1500000)

            # 2) Insufficient materials/gil: Refused rollback, unchanged unit node.
            p_broke = _fresh_player()
            u_broke = p_broke.grant_unit('401021107')
            out_ref, _ = _ex_call(
                str(u_broke['instance_id']),
                '20:310000910:50,20:293000100:1')
            self.assertEqual(int(u_broke.get('nv_ex_level') or 0), 0)
            self.assertIn('14vWb7kX', out_ref)
            self.assertEqual(str(out_ref['14vWb7kX'][0]['og2GHy49']),
                             str(u_broke['instance_id']))
            self.assertEqual(p_broke.item_count(20, '310000910'), 0)
            self.assertEqual(p_broke.item_count(20, '293000100'), 0)
            self.assertFalse(p_broke.data.get('vision_cards'))

            # 3) Existing non-60 reward missing from its master: Refused rollback.
            p_bad = _fresh_player()
            p_bad.add_currency('gil', 5000000)
            p_bad.grant_item(20, 310000910, 100)
            p_bad.grant_item(20, 293000100, 10)
            u_bad = p_bad.grant_unit('401021107')
            uid_bad = str(u_bad['instance_id'])
            orig_rows = sh._rows

            def bad_rows(name):
                rows = orig_rows(name)
                if name == 'F_NV_EX_CLASS_UP_MST':
                    out_rows = []
                    for r in rows:
                        if str(r.get('JPW8Vs40')) == '401021107' and str(r.get('f8vk4JrD')) == '1':
                            r = dict(r)
                            r['dX6cor8j'] = '27:999999999:1:100'
                        out_rows.append(r)
                    return out_rows
                return rows

            out_bad, _ = _ex_call(
                uid_bad, '20:310000910:50,20:293000100:1',
                wrap_rows=bad_rows)
            self.assertEqual(int(u_bad.get('nv_ex_level') or 0), 0)
            self.assertIn('14vWb7kX', out_bad)
            self.assertEqual(str(out_bad['14vWb7kX'][0]['og2GHy49']), uid_bad)
            self.assertEqual(p_bad.item_count(20, '310000910'), 100)
            self.assertEqual(p_bad.item_count(20, '293000100'), 10)
            self.assertEqual(int(p_bad.currencies.get('gil')), 5000000)
            self.assertFalse(p_bad.data.get('vision_cards'))

            # 4) Existing kind-60 recipe in F_RECIPE_BOOK_MST is granted normally.
            p_ok = _fresh_player()
            p_ok.add_currency('gil', 5000000)
            p_ok.grant_item(20, 310001240, 100)
            p_ok.grant_item(20, 293000100, 10)
            u_ok = p_ok.grant_unit('401016407')
            u_ok['nv_ex_level'] = 1
            out_ok, log_ok = _ex_call(
                str(u_ok['instance_id']),
                '20:310001240:100,20:293000100:2')
            self.assertEqual(int(u_ok.get('nv_ex_level')), 2)
            self.assertIn('14vWb7kX', out_ok)
            self.assertTrue((p_ok.data.get('exvius_craft') or {}).get('books', {}).get('1000000497'))
            self.assertNotIn('skipped missing recipe_book 1000000497', log_ok)
            self.assertEqual(p_ok.item_count(20, '310001240'), 0)
            self.assertEqual(p_ok.item_count(20, '293000100'), 8)
            self.assertEqual(int(p_ok.currencies.get('gil')), 5000000 - 500000)

            # 5) Medium 1 regression: missing recipe for a non-Bilka unit MUST be refused.
            p_other = _fresh_player()
            p_other.add_currency('gil', 5000000)
            p_other.grant_item(20, 310001240, 100)
            p_other.grant_item(20, 293000100, 10)
            u_other = p_other.grant_unit('401016407')
            u_other['nv_ex_level'] = 1
            orig_recipe_tbl = ps._TABLES[('F_RECIPE_BOOK_MST.ndjson', 'staFu8U1')]
            ps._TABLES[('F_RECIPE_BOOK_MST.ndjson', 'staFu8U1')] = {
                k: v for k, v in orig_recipe_tbl.items() if k != '1000000497'
            }
            try:
                out_other, log_other = _ex_call(
                    str(u_other['instance_id']),
                    '20:310001240:100,20:293000100:2')
                self.assertEqual(int(u_other.get('nv_ex_level') or 0), 1)
                self.assertIn('14vWb7kX', out_other)
                self.assertNotIn('skipped missing recipe_book 1000000497', log_other)
                self.assertEqual(p_other.item_count(20, '310001240'), 100)
                self.assertEqual(p_other.item_count(20, '293000100'), 10)
                self.assertEqual(int(p_other.currencies.get('gil')), 5000000)
            finally:
                ps._TABLES[('F_RECIPE_BOOK_MST.ndjson', 'staFu8U1')] = orig_recipe_tbl
        finally:
            for k in keys:
                if present[k]:
                    ps._TABLES[k] = saved[k]
                else:
                    ps._TABLES.pop(k, None)

    def test_v0291_review_regressions_9630603_mail_and_malformed_saves(self):
        # High 1: Pre-claimed 963060303 must still be recorded in cleared_challenges
        # once 12 unique units clear 9630603, without re-granting the recipe reward.
        p1 = _fresh_player()
        p1.data['vengeful_clears'] = {'9630603': {'units': [], 'claimed': ['963060303']}}
        units_12 = [f'10000{i:04d}' for i in range(12)]
        granted_1 = jp_compat.award_unit_series_challenges(p1, '9630603', units_12)
        cleared_1 = ((p1.data.get('progress') or {}).get('cleared_challenges') or {}).get('9630603') or set()
        self.assertIn('963060303', cleared_1)
        self.assertFalse(any(int(r.get('kind', 0)) == 60 and str(r.get('id')) == '1000000344'
                             for r in (granted_1 or [])))

        # High 2: _mail_orphan_reward failure must NOT mark claims or tier 963060303.
        p2 = _fresh_player()
        p2.data['progress'] = {'cleared_missions': ['9630603', '9630703']}
        orig_can_credit = p2._can_credit
        orig_deliver_mail = p2.deliver_mail
        p2._can_credit = lambda _row: False
        p2.deliver_mail = lambda *a, **kw: None
        try:
            self.assertFalse(jp_compat._backfill_empress_recipe(p2))
            self.assertNotIn('9630603:recipe_1000000344', p2.data.get('exvius_mission_1x4_claims') or [])
            self.assertNotIn('9630703:0', p2.data.get('exvius_mission_1x4_claims') or [])
            self.assertNotIn(
                '963060303',
                ((p2.data.get('vengeful_clears') or {}).get('9630603') or {}).get('claimed') or [])
            # Immediate clear path also stays fail-closed when mail fails.
            jp_compat._credit_mission_clear_1x4(p2, '9630603', {})
            self.assertNotIn('9630603:recipe_1000000344', p2.data.get('exvius_mission_1x4_claims') or [])
            self.assertNotIn(
                '963060303',
                ((p2.data.get('vengeful_clears') or {}).get('9630603') or {}).get('claimed') or [])
            # Once mail recovers, retry succeeds and records the claim.
            p2.deliver_mail = lambda *a, **kw: {'mail_id': 'm-retry-1'}
            jp_compat._backfill_empress_recipe(p2)
            self.assertIn('9630603:recipe_1000000344', p2.data.get('exvius_mission_1x4_claims') or [])
            self.assertIn('9630703:0', p2.data.get('exvius_mission_1x4_claims') or [])
            self.assertIn(
                '963060303',
                ((p2.data.get('vengeful_clears') or {}).get('9630603') or {}).get('claimed') or [])
        finally:
            p2._can_credit = orig_can_credit
            p2.deliver_mail = orig_deliver_mail

        # Medium 2: Malformed claims / vengeful_clears and already-owned book (int/str key).
        for bad_claims in (None, 'bad', {}):
            p3 = _fresh_player()
            p3.data['exvius_mission_1x4_claims'] = bad_claims
            p3.data['vengeful_clears'] = {'9630603': None}
            jp_compat._credit_mission_clear_1x4(p3, '9630603', {})
            self.assertIsInstance(p3.data.get('exvius_mission_1x4_claims'), list)
            granted_3 = jp_compat.award_unit_series_challenges(p3, '9630603', units_12)
            self.assertFalse(any(int(r.get('kind', 0)) == 60 and str(r.get('id')) == '1000000344'
                                 for r in (granted_3 or [])))

        for book_key in ('1000000344', 1000000344):
            p4 = _fresh_player()
            p4.data['exvius_craft'] = {'books': {book_key: True}}
            p4.data['vengeful_clears'] = {'9630603': {'units': [], 'claimed': []}}
            granted_4 = jp_compat.award_unit_series_challenges(p4, '9630603', units_12)
            self.assertFalse(any(int(r.get('kind', 0)) == 60 and str(r.get('id')) == '1000000344'
                                 for r in (granted_4 or [])))
            cleared_4 = ((p4.data.get('progress') or {}).get('cleared_challenges') or {}).get('9630603') or set()
            self.assertIn('963060303', cleared_4)


    def test_v0291_review_4_findings_regressions(self):
        import jp_compat
        from unittest import mock

        def _make_player():
            p = mock.MagicMock()
            p.mode = 'normal'
            p.dirty = False
            p.mailbox = []
            p.data = {
                'progress': {'cleared_missions': ['9630603', '9630703'], 'cleared_challenges': {}},
                'exvius_craft': {'books': {}},
                'exvius_mission_1x4_claims': [],
                'vengeful_clears': {},
            }
            p.granted_rows = []
            p._can_credit = lambda row: True

            def _grant(rows):
                res = []
                for r in rows:
                    if int(r.get('kind', 0)) == 60:
                        p.data['exvius_craft']['books'][str(r['id'])] = True
                    p.granted_rows.append(dict(r))
                    res.append(dict(r))
                return res

            p._grant_items = _grant
            p.deliver_mail = lambda *a, **kw: None
            return p

        # Finding 1 (High): 10->12 units on 9630603, recipe 344 cannot be credited and mail fails -> 963060303 NOT claimed.
        units_10 = [f'401000{i:02d}' for i in range(1, 11)]
        units_2 = ['40100011', '40100012']
        p1 = _make_player()
        p1.data['vengeful_clears'] = {
            '9630603': {'units': list(units_10), 'claimed': ['963060300', '963060301', '963060302']}
        }
        p1._can_credit = lambda row: not (int(row.get('kind', 0)) == 60 and str(row.get('id')) == '1000000344')
        jp_compat.award_unit_series_challenges(p1, '9630603', units_2)
        self.assertNotIn('963060303', p1.data['vengeful_clears']['9630603']['claimed'])
        self.assertNotIn('9630603:recipe_1000000344', p1.data['exvius_mission_1x4_claims'])
        # Eligible achievement is still recorded in progress.cleared_challenges.
        self.assertIn('963060303', p1.data['progress']['cleared_challenges'].get('9630603', set()))
        # Retry after credit recovery grants 344 and marks claimed.
        p1._can_credit = lambda row: True
        g1 = jp_compat.award_unit_series_challenges(p1, '9630603', [])
        self.assertTrue(any(int(r.get('kind', 0)) == 60 and str(r.get('id')) == '1000000344' for r in g1))
        self.assertIn('963060303', p1.data['vengeful_clears']['9630603']['claimed'])

        # Finding 2 (High): Dict-shaped claimed/units preserve truthy keys and do not re-grant rewards.
        p2 = _make_player()
        p2.data['vengeful_clears'] = {
            '9630603': {
                'units': dict.fromkeys(units_10 + units_2, True),
                'claimed': dict.fromkeys(['963060300', '963060301', '963060302', '963060303'], True),
            }
        }
        p2.data['exvius_craft']['books']['1000000344'] = True
        g2 = jp_compat.award_unit_series_challenges(p2, '9630603', units_2)
        self.assertEqual(len(p2.data['vengeful_clears']['9630603']['units']), 12)
        self.assertIn('963060303', p2.data['vengeful_clears']['9630603']['claimed'])
        self.assertFalse(any(int(r.get('kind', 0)) == 60 for r in g2))
        self.assertFalse(any(int(r.get('id', 0)) in (106211340, 235037300) for r in g2))

        # Finding 3 (Medium): Dict claims {'9630703:0': True} + owned book and unclaimed mail prevent re-grant.
        p3 = _make_player()
        p3.data['exvius_mission_1x4_claims'] = {'9630703:0': True}
        p3.data['exvius_craft']['books']['1000000507'] = True
        jp_compat._credit_mission_clear_1x4(p3, '9630703', {})
        self.assertFalse(any(int(r.get('kind', 0)) == 60 and str(r.get('id')) == '1000000507'
                             for r in p3.granted_rows))
        p3b = _make_player()
        p3b.mailbox = [{'mail_id': 'm1', 'receive_type': 0, 'items': [{'item_type': 60, 'item_id': 1000000344, 'count': 1}]}]
        jp_compat._backfill_empress_recipe(p3b)
        self.assertFalse(any(int(r.get('kind', 0)) == 60 and str(r.get('id')) == '1000000344'
                             for r in p3b.granted_rows))
        self.assertIn('9630603:recipe_1000000344', p3b.data['exvius_mission_1x4_claims'])
        self.assertIn('963060303', p3b.data['vengeful_clears']['9630603']['claimed'])

        # Finding 4 (Medium): Malformed jp_orphan_rewards row does not raise in backfill or 9630703 clear.
        p4 = _make_player()
        p4.data['jp_orphan_rewards'] = [{'kind': 'bad'}]
        p4._can_credit = lambda row: False
        self.assertFalse(jp_compat._backfill_empress_recipe(p4))
        jp_compat._credit_mission_clear_1x4(p4, '9630703', {})
        self.assertNotIn('9630703:0', p4.data['exvius_mission_1x4_claims'])

    def test_v0291_mail_schema_orphan_recovery_and_legacy_claims(self):
        """Regression tests for v0291_3fixes_review.json residual 4 findings (real deliver_mail schema)."""
        import player_state as ps

        def _make_real_player():
            p = ps.PlayerState.__new__(ps.PlayerState)
            p.mode = 'live'
            p.dirty = False
            p.data = {
                'progress': {'cleared_missions': ['9630603', '9630703']},
                'exvius_craft': {'books': {}},
                'exvius_mission_1x4_claims': [],
                'vengeful_clears': {'9630603': {'units': [], 'claimed': []}},
                'mailbox': [],
            }
            p._mutate = lambda: True
            p.granted_rows = []
            p._can_credit = lambda row: True

            def _grant(rows):
                p.granted_rows.extend(rows)
                return list(rows)

            p._grant_items = _grant
            return p

        # High 1: Corrupted jp_orphan_rewards mail_id pointing to another item or empty mail must re-mail.
        p1 = _make_real_player()
        other_mail = p1.deliver_mail('ticket', [(20, 106211340, 1)])
        empty_mail = p1.deliver_mail('empty', [])
        p1.data['jp_orphan_rewards'] = [
            {'kind': 60, 'id': 1000000344, 'count': 1, 'mail_id': other_mail['mail_id']},
            {'kind': 60, 'id': 1000000507, 'count': 1, 'mail_id': empty_mail['mail_id']},
        ]
        p1._can_credit = lambda row: False
        jp_compat._credit_mission_clear_1x4(p1, '9630603', {})
        jp_compat._credit_mission_clear_1x4(p1, '9630703', {})
        self.assertTrue(jp_compat._has_unclaimed_mail_reward(p1, 60, 1000000344))
        self.assertTrue(jp_compat._has_unclaimed_mail_reward(p1, 60, 1000000507))

        # Medium 1: Real deliver_mail (item_type/item_id/count) prevents duplicate grant in backfill and clear.
        p2 = _make_real_player()
        p2.deliver_mail('r344', [(60, 1000000344, 1)])
        p2.deliver_mail('r507', [(60, 1000000507, 1)])
        self.assertTrue(jp_compat._has_unclaimed_mail_reward(p2, 60, 1000000344))
        self.assertTrue(jp_compat._has_unclaimed_mail_reward(p2, 60, 1000000507))
        self.assertFalse(jp_compat._backfill_empress_recipe(p2))
        jp_compat._credit_mission_clear_1x4(p2, '9630603', {})
        jp_compat._credit_mission_clear_1x4(p2, '9630703', {})
        self.assertFalse(any(int(r.get('kind', 0)) == 60 for r in p2.granted_rows))

        # Medium 2: General reward mailing isolates malformed sent key ('²:1:1') without raising.
        p3 = _make_real_player()
        p3.data['jp_orphan_rewards_sent'] = {'\u00b2:1:1': 1}
        p3._can_credit = lambda row: False
        self.assertEqual(jp_compat._orphan_reward_row('\u00b2:1:1'), None)
        res = jp_compat._grant_v021_reward_list(p3, [{'kind': 20, 'id': 1209001163, 'count': 5}])
        self.assertEqual(res, [])

        # Medium 3: Legacy claims={'9630703': True} blocks 9630703 clear, and 963060303 restores 344 key in USC.
        p4 = _make_real_player()
        p4.data['exvius_mission_1x4_claims'] = {'9630703': True}
        jp_compat._credit_mission_clear_1x4(p4, '9630703', {})
        self.assertFalse(any(int(r.get('kind', 0)) == 60 for r in p4.granted_rows))
        p5 = _make_real_player()
        p5.data['vengeful_clears']['9630603'] = {'units': [str(100000 + i) for i in range(12)], 'claimed': ['963060303']}
        jp_compat.award_unit_series_challenges(p5, '9630603', party_unit_ids=[100001])
        self.assertIn('9630603:recipe_1000000344', p5.data['exvius_mission_1x4_claims'])

    def test_v0291_strict_mail_schema_recovery_and_usc_sync(self):
        """Regression tests for final High/Medium/Low findings in v0291_3fixes_review.json."""
        import player_state as ps

        def _make_real_player():
            p = ps.PlayerState.__new__(ps.PlayerState)
            p.mode = 'live'
            p.dirty = False
            p.data = {
                'progress': {'cleared_missions': ['9630603', '9630703']},
                'exvius_craft': {'books': {}},
                'exvius_mission_1x4_claims': [],
                'vengeful_clears': {'9630603': {'units': [], 'claimed': []}},
                'mailbox': [],
            }
            p._mutate = lambda: True
            p.granted_rows = []
            p._can_credit = lambda row: True

            def _grant(rows):
                p.granted_rows.extend(rows)
                return list(rows)

            p._grant_items = _grant
            return p

        # High: unreceivable mail shapes must NOT count as valid unclaimed reward mail.
        bad_mails = [
            [{'mail_id': '1', 'receive_type': 0, 'items': [{'kind': 60, 'id': 1000000344, 'count': 1}]}],
            [{'mail_id': '1', 'receive_type': 0, 'attachments': [{'item_type': 60, 'item_id': 1000000344, 'count': 1}]}],
            [{'receive_type': 0, 'items': [{'item_type': 60, 'item_id': 1000000344, 'count': 1}]}],
            [
                {'mail_id': '1', 'receive_type': 2, 'items': [{'item_type': 60, 'item_id': 1000000344, 'count': 1}]},
                {'mail_id': '1', 'receive_type': 0, 'items': [{'item_type': 60, 'item_id': 1000000344, 'count': 1}]},
            ],
            [{'mail_id': '1', 'receive_type': 0, 'items': [
                {'item_type': 60, 'item_id': 1000000344, 'count': 1},
                {'item_type': 20, 'item_id': 106211340, 'count': 'bad'},
            ]}],
        ]
        for mb in bad_mails:
            p = _make_real_player()
            p.data['mailbox'] = mb
            self.assertFalse(jp_compat._has_unclaimed_mail_reward(p, 60, 1000000344), mb)

        # Valid deliver_mail passes both _has_unclaimed_mail_reward and real receive_mail.
        pv = _make_real_player()
        pv.deliver_mail('r344', [(60, 1000000344, 1)])
        self.assertTrue(jp_compat._has_unclaimed_mail_reward(pv, 60, 1000000344))
        self.assertTrue(any('60:1000000344:1' in r.get('7iJpH5zZ', '') for r in pv.mail_rows()))
        received = pv.receive_mail(pv.mailbox[0]['mail_id'])
        self.assertTrue(received)
        self.assertFalse(jp_compat._has_unclaimed_mail_reward(pv, 60, 1000000344))

        # Medium: jp_orphan_rewards_sent must NOT block re-sending corrupted Empress recipe mail.
        for iid in (1000000344, 1000000507):
            p = _make_real_player()
            p._can_credit = lambda row: False
            self.assertTrue(jp_compat._mail_orphan_reward(p, {'kind': 60, 'id': iid, 'count': 1}))
            self.assertEqual(len(p.mailbox), 1)
            p.mailbox[0]['items'] = [{'item_type': 20, 'item_id': 106211340, 'count': 1}]
            self.assertTrue(jp_compat._mail_orphan_reward(p, {'kind': 60, 'id': iid, 'count': 1}))
            self.assertEqual(len(p.mailbox), 2)
            self.assertTrue(jp_compat._has_unclaimed_mail_reward(p, 60, iid))

        # Legacy bare-int sent key gets stamped with current time instead of staying immortal.
        pl = _make_real_player()
        pl.data['jp_orphan_rewards_sent'] = {'20:106211340:1': 1}
        pl._can_credit = lambda row: False
        jp_compat._prune_orphan_rewards_sent(pl, pl.data['jp_orphan_rewards_sent'], 1000.0)
        self.assertIsInstance(pl.data['jp_orphan_rewards_sent']['20:106211340:1'], dict)
        self.assertEqual(pl.data['jp_orphan_rewards_sent']['20:106211340:1']['at'], 1000.0)

        # Low: USC syncs 9630603:recipe_1000000344 when 963060303 is claimed even below 12 units.
        for count in (0, 11):
            pu = _make_real_player()
            pu.data['vengeful_clears']['9630603'] = {
                'units': [str(100000 + i) for i in range(count)],
                'claimed': ['963060303'],
            }
            jp_compat.award_unit_series_challenges(pu, '9630603', party_unit_ids=[])
            self.assertIn('9630603:recipe_1000000344', pu.data['exvius_mission_1x4_claims'])

    def test_v0291_mixed_mail_corrupt_sent_and_none_id_collision(self):
        """Regression tests for the final 3 findings (High 1, High 2, Medium) in v0291_3fixes_review.json."""
        import player_state as ps

        def _make_real_player():
            p = ps.PlayerState.__new__(ps.PlayerState)
            p.mode = 'live'
            p.dirty = False
            p.data = {
                'progress': {'cleared_missions': ['9630603', '9630703']},
                'exvius_craft': {'books': {}},
                'exvius_mission_1x4_claims': [],
                'vengeful_clears': {'9630603': {'units': [], 'claimed': []}},
                'mailbox': [],
            }
            p._mutate = lambda: True
            p.granted_rows = []

            def _grant(rows):
                p.granted_rows.extend(rows)
                return list(rows)

            p._grant_items = _grant
            return p

        # High 1: mixed attachment mail where a non-target row cannot be credited must return False.
        for bad_extra in ((20, 106211340, 0), (20, 106211340, -1), (999, 1, 1)):
            pm = _make_real_player()
            pm._can_credit = lambda row: row.get('kind') != 999 and row.get('count', 0) > 0
            mail = pm.deliver_mail('mix', [(60, 1000000344, 1), bad_extra])
            self.assertFalse(jp_compat._mail_contains_reward(mail, 60, 1000000344, player=pm), bad_extra)
            self.assertFalse(jp_compat._has_unclaimed_mail_reward(pm, 60, 1000000344), bad_extra)
            self.assertEqual(pm.receive_mail(mail['mail_id']), [])

        pm_ok = _make_real_player()
        pm_ok._can_credit = lambda row: row.get('count', 0) > 0
        mail_ok = pm_ok.deliver_mail('mix_ok', [(60, 1000000344, 1), (20, 106211340, 1)])
        self.assertTrue(jp_compat._mail_contains_reward(mail_ok, 60, 1000000344, player=pm_ok))
        self.assertTrue(jp_compat._has_unclaimed_mail_reward(pm_ok, 60, 1000000344))

        # High 2: corrupt legacy keys in jp_orphan_rewards_sent must be pruned without blocking new mail.
        for bad_key in ('junk', '\u00b2:1:1', ('9' * 5000) + ':1:1', '６０:１:１', '٦٠:١:١', 12345):
            psent = _make_real_player()
            psent._can_credit = lambda row: False
            psent.data['jp_orphan_rewards_sent'] = {bad_key: 1}
            ok = jp_compat._mail_orphan_reward(psent, {'kind': 60, 'id': 1000000344, 'count': 1})
            self.assertTrue(ok, bad_key)
            self.assertNotIn(bad_key, psent.data['jp_orphan_rewards_sent'])
            self.assertEqual(len(psent.mailbox), 1)
            self.assertIn('60:1000000344:1', psent.data['jp_orphan_rewards_sent'])

        pd = _make_real_player()
        pd._can_credit = lambda row: False
        pd.data['jp_orphan_rewards_sent'] = {
            '20:106211340:1': {'at': True, 'kind': 20, 'id': 106211340, 'count': 1},
            '20:106211340:2': {'at': float('nan'), 'kind': 20, 'id': 106211340, 'count': 2},
            '20:106211340:3': {'at': 1000.0, 'kind': True, 'id': 106211340, 'count': 3},
            '20:106211340:4': {'at': -(10**400), 'kind': 20, 'id': 106211340, 'count': 4},
            '20:106211340:5': {'at': 1000.0, 'kind': 20, 'id': 106211340, 'count': 1e400},
            '20:106211340:6': None,
            '20:106211340:7': False,
            '20:106211340:8': [],
            '20:106211340:9': 0,
        }
        jp_compat._prune_orphan_rewards_sent(pd, pd.data['jp_orphan_rewards_sent'], 1000.0)
        self.assertEqual(pd.data['jp_orphan_rewards_sent'], {})
        self.assertTrue(pd.dirty)

        # Medium: leading missing/None mail_id shadows trailing mail_id='None' in receive_mail().
        for shadow in ({}, {'mail_id': None, 'receive_type': 2}):
            pn = _make_real_player()
            pn.data['mailbox'] = [shadow]
            pn.deliver_mail('real', [(60, 1000000344, 1)], mail_id='None')
            self.assertIsNone(jp_compat._first_mail_by_id(pn, 'None'))
            self.assertFalse(jp_compat._has_unclaimed_mail_reward(pn, 60, 1000000344))

    def test_v0291_final_3fixes_dict_key_mismatch_nonascii_and_parked_overflow(self):
        """Regression tests for v0291_3fixes_review.json final 3 findings."""
        import player_state as ps

        def _make_real_player():
            p = ps.PlayerState.__new__(ps.PlayerState)
            p.mode = 'live'
            p.dirty = False
            p.data = {
                'progress': {'cleared_missions': ['9630603', '9630703']},
                'exvius_craft': {'books': {}},
                'exvius_mission_1x4_claims': [],
                'vengeful_clears': {'9630603': {'units': [], 'claimed': []}},
                'mailbox': [],
            }
            p._mutate = lambda: True
            p.granted_rows = []

            def _grant(rows):
                p.granted_rows.extend(rows)
                return list(rows)

            p._grant_items = _grant
            return p

        # High 1: dict history whose key disagrees with its body must be dropped so USC 25 is mailed.
        pm = _make_real_player()
        pm._can_credit = lambda row: False
        pm.data['jp_orphan_rewards_sent'] = {
            '20:106211340:25': {'at': 1000.0, 'kind': 999, 'id': 106211340, 'count': 25},
        }
        pm.dirty = False
        jp_compat._prune_orphan_rewards_sent(pm, pm.data['jp_orphan_rewards_sent'], 1000.0)
        self.assertEqual(pm.data['jp_orphan_rewards_sent'], {})
        self.assertTrue(pm.dirty)
        ok = jp_compat._mail_orphan_reward(pm, {'kind': 20, 'id': 106211340, 'count': 25})
        self.assertTrue(ok)
        self.assertEqual(len(pm.mailbox), 1)
        self.assertEqual(pm.mailbox[0]['items'][0]['count'], 25)

        # Invalid mail_id inside dict history must also be pruned.
        pmid = _make_real_player()
        pmid._can_credit = lambda row: False
        pmid.data['jp_orphan_rewards_sent'] = {
            '20:106211340:25': {'at': 1000.0, 'kind': 20, 'id': 106211340, 'count': 25, 'mail_id': '   '},
            '20:106211340:26': {'at': 1000.0, 'kind': 20, 'id': 106211340, 'count': 26, 'mail_id': False},
        }
        jp_compat._prune_orphan_rewards_sent(pmid, pmid.data['jp_orphan_rewards_sent'], 1000.0)
        self.assertEqual(pmid.data['jp_orphan_rewards_sent'], {})
        self.assertTrue(pmid.dirty)

        # Medium: non-ASCII / overlong keys with dict values must be pruned just like legacy int values.
        pb = _make_real_player()
        pb._can_credit = lambda row: False
        bad_keys = ['６０:１:１', '٦٠:١:١', '\u00b2:1:1', ('9' * 5000) + ':1:1']
        pb.data['jp_orphan_rewards_sent'] = {
            k: {'at': 1000.0, 'kind': 60, 'id': 1, 'count': 1} for k in bad_keys
        }
        pb.dirty = False
        jp_compat._prune_orphan_rewards_sent(pb, pb.data['jp_orphan_rewards_sent'], 1000.0)
        self.assertEqual(pb.data['jp_orphan_rewards_sent'], {})
        self.assertTrue(pb.dirty)

        # High 2: overflow float (1e400) inside jp_orphan_rewards must be skipped without blocking USC 25 mail.
        po = _make_real_player()
        po._can_credit = lambda row: False
        po.data['jp_orphan_rewards'] = [
            {'kind': 20, 'id': 106211340, 'count': 1e400, 'mail_id': '123'},
        ]
        ok_o = jp_compat._mail_orphan_reward(po, {'kind': 20, 'id': 106211340, 'count': 25})
        self.assertTrue(ok_o)
        self.assertEqual(len(po.mailbox), 1)
        self.assertEqual(po.mailbox[0]['items'][0]['count'], 25)
        self.assertIn('20:106211340:25', po.data['jp_orphan_rewards_sent'])


if __name__ == '__main__':
    unittest.main()
