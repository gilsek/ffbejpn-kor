"""End-to-end tests for build/engine_overlay/jp_friends.py and jp_friend_catalog.json.

Run: python -I -X utf8 build/test_jp_friends.py
"""
from __future__ import annotations

import json
import os
import pathlib
import site
import sys
import tempfile
import unittest

sys.path.append(site.getusersitepackages())

import yaml  # noqa: E402

REPO = pathlib.Path(__file__).resolve().parent.parent
OVERLAY_DIR = REPO / 'build' / 'engine_overlay'
UPSTREAM_SERVER = pathlib.Path(r'C:\Users\USER\Documents\Projects\ffbe_offline_modfix\upstream\source\server')
STAGE_SERVER = REPO / 'build' / 'out' / 'ios_stage' / 'engine_app'
SERVER_DIR = UPSTREAM_SERVER if UPSTREAM_SERVER.is_dir() else STAGE_SERVER
JP_ENGINE = REPO / 'build' / 'out' / 'jp_offline' / 'engine'
JP_MST = JP_ENGINE / 'static' / 'mst_decoded'

if not JP_MST.is_dir():
    print('SKIP: JP masters not found at ' + str(JP_MST))
    raise SystemExit(2)

_TMP_DATA_DIR = tempfile.TemporaryDirectory(prefix='test_jp_friends_')
os.environ['MST_DIR'] = str(JP_MST)
os.environ['FFBE_DATA'] = _TMP_DATA_DIR.name

sys.path[:0] = [str(OVERLAY_DIR), str(SERVER_DIR)]

import exvius_actions as ea  # noqa: E402
import exvius_actions_arena as arena  # noqa: E402
import exvius_actions_modes as modes  # noqa: E402
import ffbe_battle as fb  # noqa: E402
import ffbe_friends as ff  # noqa: E402
import ffbe_pipeline as fp_pipe  # noqa: E402
import ffbe_player as fp  # noqa: E402
import ffbe_state  # noqa: E402
import jp_equip_grow as jeg  # noqa: E402
import jp_friends as jf  # noqa: E402
import jp_mission as jm  # noqa: E402
import jp_unit_fixes as juf  # noqa: E402
import player_state as ps  # noqa: E402

ps.MST_DIR = str(JP_MST)
fp.MST_DIR = str(JP_MST)
fp.DATA_ROOT = str(JP_ENGINE)

juf.install(None)
jeg.install(None)
jf.install(None)
juf.install_brave_shift_persistence()
jm.install(str(pathlib.Path(_TMP_DATA_DIR.name) / 'state.json'))

EXPECTED_CATEGORY_COUNTS = [
    ('nvp', 144),
    ('ffbe12', 41),
    ('ffbe35', 51),
    ('ffbe_etc', 98),
    ('ff1_5', 54),
    ('ff6_7', 45),
    ('ff8_9', 30),
    ('ff10', 24),
    ('ff11_13', 32),
    ('ff14_t0', 38),
    ('collab', 106),
]


def _req(target: str = '', extra: dict | None = None) -> dict:
    node = {'m3Wghr1j': str(target)}
    if extra:
        node.update(extra)
    return {'I53AVzSo': [node]}


class TestJpFriends(unittest.TestCase):
    def setUp(self):
        ffbe_state.State.player = ps.PlayerState(ps.default_state(), mode='live')
        cat_file = pathlib.Path(os.environ['FFBE_DATA']) / 'friend_cat.txt'
        if cat_file.exists():
            cat_file.unlink()
        menu_file = pathlib.Path(os.environ['FFBE_DATA']) / 'friend_menu.json'
        if menu_file.exists():
            menu_file.unlink()

    def test_01_catalog_integrity(self):
        cat_path = OVERLAY_DIR / 'jp_friend_catalog.json'
        raw = json.loads(cat_path.read_text(encoding='utf-8'))
        units = raw['units']
        self.assertEqual(len(units), 507)
        self.assertEqual(sum(1 for u in units if u['nv_type'] == 2), 144)
        self.assertEqual(sum(1 for u in units if u['nv_type'] == 1), 363)

        got_cats = [(c['id'], c['count']) for c in raw['category_order']]
        self.assertEqual(got_cats, EXPECTED_CATEGORY_COUNTS)

        for u in units:
            self.assertIn(u['level'], (120, 130))
            self.assertEqual(u['nv_ex_level'], 3)
            self.assertTrue(u['display_name'])
            self.assertEqual(len(u['equipment']), 6)
            self.assertEqual(len(u['abilities']), 4)
            vc = str(u['vision_card'])
            self.assertTrue(vc and not vc.startswith('9'), f"bad VC {vc} on {u['friend_id']}")
            self.assertGreater(int(u['esper']), 0)
            self.assertEqual(u['esper_rarity'], 3)
            self.assertEqual(u['esper_level'], 60)

    def test_02_friends_yaml_empty(self):
        data = yaml.safe_load((OVERLAY_DIR / 'friends.yaml').read_text(encoding='utf-8'))
        self.assertEqual(data.get('friends'), [])

    def test_03_handlers_and_pipeline_installed(self):
        for tag in ('iAs67PhJ', 'j0A5vQd8', 'a2d6omAy', 'u7Id4bMg', 'AJhnI37s', 'ZSq2y7EX',
                    '7kG0JAvE', '1oE3Fwn4', '3siZRSU4', 'kx13SLUY', '1nbWRV9w'):
            self.assertIs(ea.HANDLERS[tag], jf._HANDLERS[tag])
            self.assertIs(arena.HANDLERS[tag], jf._HANDLERS[tag])
        self.assertIs(ff.serve_friends, jf.serve_friends)
        self.assertIs(fp_pipe.serve_friends, jf.serve_friends)

    def test_04_fresh_state_and_stale_id_pruning(self):
        self.assertEqual(jf._state(), {'relations': {}})
        stale_ids = [str(900000000 + i) for i in range(1, 21)]
        rels = {fid: {'type': 1, 'favorite': 1} for fid in stale_ids}
        rels['401014627'] = {'type': 1, 'favorite': 1}
        rels['401014527'] = {'type': 2, 'favorite': 0}  # pending non-type-1 should also be dropped
        ffbe_state.State.player.data['exvius_friends'] = {'relations': rels}

        cleaned = jf._state()
        self.assertEqual(cleaned, {'relations': {'401014627': {'type': 1, 'favorite': 1}}})

    def test_05_boot_replies_seed_and_menu(self):
        boot_tag = next(iter(ff.BOOT_REPLIES))
        out = jf.serve_friends({'56gJBnVh': [{'old': 1}], 'hZR64mDe': [{'x': 1}], '9Qt5cI0n': [{'y': 1}]},
                               reply_id=boot_tag)
        self.assertEqual(out['56gJBnVh'], [])
        self.assertEqual(out['hZR64mDe'], [])
        self.assertEqual(out['9Qt5cI0n'], [])

        menu_path = pathlib.Path(os.environ['FFBE_DATA']) / 'friend_menu.json'
        self.assertTrue(menu_path.is_file())
        menu = json.loads(menu_path.read_text(encoding='utf-8'))
        self.assertEqual(menu['selected'], 'nvp')
        self.assertEqual(menu['selected_label'], 'NV+ 전체')
        self.assertEqual([(g['id'], g['count']) for g in menu['groups']], EXPECTED_CATEGORY_COUNTS)

        # Accepted friend appears in BOOT_REPLIES
        ea.HANDLERS['j0A5vQd8']({}, _req('401014627'))
        out2 = jf.serve_friends({}, reply_id=boot_tag)
        self.assertEqual([r['m3Wghr1j'] for r in out2['56gJBnVh']], ['401014627'])
        self.assertTrue(out2.get('Txkgy80q'))

    def test_06_suggest_and_category_switch(self):
        out_nvp = ea.HANDLERS['iAs67PhJ']({}, {})
        self.assertEqual(len(out_nvp['f6yGgCj2']), 144)

        cat_file = pathlib.Path(os.environ['FFBE_DATA']) / 'friend_cat.txt'
        cat_file.write_text('ff10\n', encoding='utf-8')
        out_ff10 = ea.HANDLERS['iAs67PhJ']({}, {})
        self.assertEqual(len(out_ff10['f6yGgCj2']), 24)

        menu = json.loads((pathlib.Path(os.environ['FFBE_DATA']) / 'friend_menu.json').read_text(encoding='utf-8'))
        self.assertEqual(menu['selected'], 'ff10')
        self.assertEqual(menu['selected_label'], 'FF 10')

        cat_file.write_text('ff6_7', encoding='utf-8')
        out_ff67 = ea.HANDLERS['iAs67PhJ']({}, {})
        self.assertEqual(len(out_ff67['f6yGgCj2']), 45)

    def test_07_instant_accept_wire_format_and_counts_preserved(self):
        player = ffbe_state.State.player
        player.data.setdefault('counts', {})['friend'] = 2

        out = ea.HANDLERS['j0A5vQd8']({}, _req('401014627'))
        self.assertEqual(player.data['exvius_friends']['relations'], {'401014627': {'type': 1, 'favorite': 0}})
        self.assertEqual(player.data['counts']['friend'], 2)  # Shop FriendCntAdd count must not be overwritten

        self.assertEqual(len(out['2vuhy0Ex']), 1)
        self.assertEqual(out['2vuhy0Ex'][0]['m3Wghr1j'], '401014627')
        self.assertEqual(out['2vuhy0Ex'][0]['K3BV17gk'], '1')
        self.assertEqual([r['m3Wghr1j'] for r in out['56gJBnVh']], ['401014627'])
        self.assertEqual(len(out['f6yGgCj2']), 143)
        self.assertEqual(out['I53AVzSo'][0]['0NVFk2fD'], '')

        menu = json.loads((pathlib.Path(os.environ['FFBE_DATA']) / 'friend_menu.json').read_text(encoding='utf-8'))
        nvp_entry = next(g for g in menu['groups'] if g['id'] == 'nvp')
        self.assertEqual(nvp_entry['count'], 143)

        # Verify _reinforce_row wire fields on pzf5se6V
        self.assertEqual(len(out['pzf5se6V']), 1)
        rrow = out['pzf5se6V'][0]
        self.assertEqual(rrow['f8vk4JrD'], '3')
        for tok in ps.STAT_TOKENS:
            parts = rrow[tok].split('-')
            self.assertEqual(len(parts), 5, f'{tok}={rrow[tok]}')
            vals = [int(x) for x in parts]
            self.assertGreater(vals[0], 0)
            self.assertGreater(vals[1], 0)
            self.assertGreater(vals[2], 0)
            self.assertGreater(vals[3], 0)
            self.assertEqual(vals[4], 0)

        self.assertTrue(rrow['nQ1iAGf3'].startswith('0-'))
        vc_key = rrow['nQ1iAGf3'].split('-', 1)[1]
        self.assertNotIn('-', vc_key)
        vc_rows = {v['gXb32xzQ']: v for v in out['9iW4xAFL']}
        self.assertIn(vc_key, vc_rows)
        self.assertEqual(vc_rows[vc_key]['Y58ENcB4'], '1')
        self.assertGreaterEqual(int(vc_rows[vc_key]['7wV3QZ80']), 1)

        # Tabs 2..5 immediate propagation on friend_request (9Tp2fiyB + 2MKHk9cg)
        self.assertEqual(
            [(r['Y58ENcB4'], r['m3Wghr1j']) for r in out['9Tp2fiyB']],
            [('2', '401014627'), ('3', '401014627'), ('4', '401014627'), ('5', '401014627')],
        )
        self.assertEqual(
            {(v['Y58ENcB4'], v['gXb32xzQ']) for v in out['2MKHk9cg']},
            {('2', vc_key), ('3', vc_key), ('4', vc_key), ('5', vc_key)},
        )

        esper_parts = [int(x) for x in rrow['XZ4Kh7Ic'].split(',')]
        self.assertEqual(len(esper_parts), 9)
        self.assertEqual(esper_parts[1], 3)
        self.assertEqual(esper_parts[2], 60)
        self.assertTrue(any(v > 0 for v in esper_parts[3:]))

        # Brave Shift unit 401014627 must include dual-form equipment and abilities separated by '|'
        self.assertIn('|', rrow['93Y6evuT'])
        eq_norm, eq_bs = rrow['93Y6evuT'].split('|')
        self.assertEqual(len(eq_norm.split('@')), 6)
        self.assertEqual(len(eq_bs.split('@')), 6)
        self.assertIn('|', rrow['80NUYFMJ'])
        ab_norm, ab_bs = rrow['80NUYFMJ'].split('|')
        self.assertEqual(len(ab_norm.split('@')), 4)
        self.assertEqual(len(ab_bs.split('@')), 4)

    def test_08_native_capacity_and_shop_expansion(self):
        player = ffbe_state.State.player
        rank = int(player.data['rank']['level'])
        lv = ps.team_level_mst(rank)
        base = int(lv['Q7Lwvb9q'])
        ext = int(lv['f14WH76D'])
        player.data.setdefault('counts', {})['friend'] = 0

        self.assertEqual(jf._capacity(), base)
        cat = jf._load_catalog()['units']
        fids = [str(u['friend_id']) for u in cat]
        self.assertGreaterEqual(len(fids), base + 10)

        for fid in fids[:base]:
            ea.HANDLERS['j0A5vQd8']({}, _req(fid))
        self.assertEqual(len(jf._state()['relations']), base)

        # Reached rank capacity: next request is refused
        ea.HANDLERS['j0A5vQd8']({}, _req(fids[base]))
        self.assertEqual(len(jf._state()['relations']), base)

        # Shop FriendCntAdd (+5) allows 5 more and leaves counts['friend'] == 5
        player.data['counts']['friend'] = 5
        self.assertEqual(jf._capacity(), base + 5)
        for fid in fids[base:base + 5]:
            ea.HANDLERS['j0A5vQd8']({}, _req(fid))
        self.assertEqual(len(jf._state()['relations']), base + 5)
        self.assertEqual(player.data['counts']['friend'], 5)

        ea.HANDLERS['j0A5vQd8']({}, _req(fids[base + 5]))
        self.assertEqual(len(jf._state()['relations']), base + 5)

        # Upper cap clamped to base + ext
        player.data['counts']['friend'] = ext + 50
        self.assertEqual(jf._capacity(), base + ext)

    def test_09_delete_favorite_search_detail_list_reinforcements(self):
        player = ffbe_state.State.player
        player.data.setdefault('counts', {})['friend'] = 3
        target = '401014627'

        ea.HANDLERS['j0A5vQd8']({}, _req(target))

        # Search
        s_ok = ea.HANDLERS['3siZRSU4']({}, _req(target))
        self.assertEqual(len(s_ok['2K05IxtX']), 1)
        self.assertEqual(s_ok['2K05IxtX'][0]['K3BV17gk'], '4')
        s_miss = ea.HANDLERS['3siZRSU4']({}, _req('999999999'))
        self.assertEqual(s_miss['2K05IxtX'], [])

        # Favorite toggle
        fav_on = ea.HANDLERS['1oE3Fwn4']({}, _req(target, {'8zE6w9RP': '1'}))
        self.assertEqual(fav_on['2vuhy0Ex'][0]['8zE6w9RP'], '1')
        self.assertEqual(jf._state()['relations'][target]['favorite'], 1)
        fav_off = ea.HANDLERS['1oE3Fwn4']({}, _req(target, {'8zE6w9RP': '0'}))
        self.assertEqual(fav_off['2vuhy0Ex'][0]['8zE6w9RP'], '0')

        # Detail category 1 (accepted) & category 5 (suggest candidate)
        det1 = ea.HANDLERS['7kG0JAvE']({}, _req(target, {'K3BV17gk': '1'}))
        self.assertEqual(det1['2vuhy0Ex'][0]['K3BV17gk'], '1')
        det5 = ea.HANDLERS['7kG0JAvE']({}, _req('401014527', {'K3BV17gk': '5'}))
        self.assertEqual(det5['2vuhy0Ex'][0]['K3BV17gk'], '5')

        # FriendList & GetReinforcementInfo
        fl = ea.HANDLERS['u7Id4bMg']({}, {})
        self.assertEqual([r['m3Wghr1j'] for r in fl['56gJBnVh']], [target])
        self.assertEqual(fl['hZR64mDe'], [])
        self.assertEqual(fl['9Qt5cI0n'], [])
        self.assertTrue(fl.get('Txkgy80q'))

        ri = ea.HANDLERS['AJhnI37s']({'9Tp2fiyB': [{'stale': 1}], '2MKHk9cg': [{'stale': 1}]}, {})
        self.assertEqual([(r['Y58ENcB4'], r['m3Wghr1j']) for r in ri['pzf5se6V']], [('1', target)])
        self.assertEqual(
            [(r['Y58ENcB4'], r['m3Wghr1j']) for r in ri['9Tp2fiyB']],
            [('2', target), ('3', target), ('4', target), ('5', target)],
        )
        self.assertEqual([r['m3Wghr1j'] for r in ri['56gJBnVh']], [target])
        self.assertEqual({v['Y58ENcB4'] for v in ri['9iW4xAFL']}, {'1'})
        self.assertEqual({v['Y58ENcB4'] for v in ri['2MKHk9cg']}, {'2', '3', '4', '5'})

        ri_tab1 = ea.HANDLERS['AJhnI37s'](
            {'9Tp2fiyB': [{'stale': 1}], '2MKHk9cg': [{'stale': 1}]},
            {'I53AVzSo': [{'Y58ENcB4': '1'}]},
        )
        self.assertNotIn('9Tp2fiyB', ri_tab1)
        self.assertNotIn('2MKHk9cg', ri_tab1)
        self.assertEqual([(r['Y58ENcB4'], r['m3Wghr1j']) for r in ri_tab1['pzf5se6V']], [('1', target)])

        # Delete restores unit to suggest pool & menu count while preserving counts['friend']
        d = ea.HANDLERS['a2d6omAy']({}, _req(target))
        self.assertEqual(d['I53AVzSo'][0]['0NVFk2fD'], target)
        self.assertEqual(d['56gJBnVh'], [])
        self.assertEqual(d['pzf5se6V'], [])
        self.assertNotIn('9Tp2fiyB', d)
        self.assertNotIn('2MKHk9cg', d)
        self.assertEqual(len(d['f6yGgCj2']), 144)
        self.assertIn(target, [r['m3Wghr1j'] for r in d['f6yGgCj2']])
        self.assertEqual(player.data['counts']['friend'], 3)

        menu = json.loads((pathlib.Path(os.environ['FFBE_DATA']) / 'friend_menu.json').read_text(encoding='utf-8'))
        nvp_entry = next(g for g in menu['groups'] if g['id'] == 'nvp')
        self.assertEqual(nvp_entry['count'], 144)

    def test_10_friend_level_info_block(self):
        # Threshold progression from F_SEASON_EVENT_GROUP_FRIEND_LV_MST (Ver39_v5aCt9ne.dat)
        expected_thresholds = [
            (0, '1'), (1, '1'), (2, '2'), (4, '3'), (6, '4'), (8, '5'),
            (10, '6'), (15, '7'), (20, '8'), (25, '9'), (30, '10'), (35, '10'),
        ]
        for cnt, expected_lv in expected_thresholds:
            fake_state = {'relations': {str(i): {'type': 1, 'favorite': 0} for i in range(cnt)}}
            row = jf._friend_lv_row(fake_state)
            self.assertEqual(row['7oi9fet2'], expected_lv, f'cnt={cnt}')
            self.assertEqual(row['Ey50pR6I'], str(cnt))
            self.assertEqual(row['AH3JW1Ds'], str(cnt))

        def _assert_flv(reply: dict, expected_lv: str, expected_cnt: str):
            rows = reply.get('UaPBS5H0')
            self.assertIsInstance(rows, list)
            self.assertEqual(len(rows), 1)
            self.assertEqual(rows[0]['7oi9fet2'], expected_lv)
            self.assertEqual(rows[0]['Ey50pR6I'], expected_cnt)
            self.assertEqual(rows[0]['AH3JW1Ds'], expected_cnt)

        # Fresh player (0 friends) must still receive Friend Lv 1 (never 0) across all endpoints
        boot_tag = next(iter(ff.BOOT_REPLIES))
        _assert_flv(jf.serve_friends({}, reply_id=boot_tag), '1', '0')
        _assert_flv(ea.HANDLERS['u7Id4bMg']({}, {}), '1', '0')
        _assert_flv(ea.HANDLERS['iAs67PhJ']({}, {}), '1', '0')
        _assert_flv(ea.HANDLERS['AJhnI37s']({}, {}), '1', '0')

        # Adding 2 friends raises count 0 -> 1 -> 2 and Friend Lv 1 -> 2
        f1 = ea.HANDLERS['j0A5vQd8']({}, _req('401014627'))
        _assert_flv(f1, '1', '1')
        f2 = ea.HANDLERS['j0A5vQd8']({}, _req('401014527'))
        _assert_flv(f2, '2', '2')
        _assert_flv(ea.HANDLERS['u7Id4bMg']({}, {}), '2', '2')

        # Deleting 1 friend lowers count 2 -> 1 and Friend Lv 2 -> 1
        d1 = ea.HANDLERS['a2d6omAy']({}, _req('401014527'))
        _assert_flv(d1, '1', '1')
        _assert_flv(jf.serve_friends({}, reply_id=boot_tag), '1', '1')

    def _setup_self_companion_roster(self):
        """Seed player with NV/NV+ units, espers, vision cards, custom weapons, and sublimation data."""
        player = ffbe_state.State.player
        player.data['identity']['handle_name'] = 'Tester'
        player.data['rank']['level'] = 123
        player.data['profile']['player_emblem_id'] = 10201

        # Grant two real espers (1=Siren, 2=Ifrit) with distinct boards
        player.grant_beast(1, rarity=3, level=60, board='7ffffffffffffff8', link_deck=0)
        player.grant_beast(2, rarity=3, level=50, board='a000000000000001')

        # Story Party 1 esper slots must remain isolated from party_type '7'
        player.data['beast_decks']['0'] = [1, 0, 0, 0, 0]

        # Grant 5 real units (using valid catalog master IDs)
        mids = ['401014627', '401014527', '401014427', '401014327', '401014227']
        units = []
        for idx, mid in enumerate(mids):
            u = player.grant_unit(mid, instance_id=str(800000100 + idx))
            u['level'] = 130 if idx == 0 else 120
            u['nv_ex_level'] = 3
            u['limit_ex_lv'] = 10 if idx == 0 else idx
            u['lb_level'] = 40
            u['lb_exp'] = 1234
            u['stat_pots'] = [500, 100, 65, 65, 65, 65]
            u['stat_doors'] = [250, 50, 32, 32, 32, 32]
            u['exbonus_stats'] = [100, 20, 30, 10, 40, 15]
            u['affinity_points'] = ['1000', '1000']
            units.append(u)

        # Grant two real Vision Cards
        vc_table = ps._load_ndjson('F_VISION_CARD_MST.ndjson', '5giCMUd2')
        vc_ids = [vid for vid in sorted(vc_table) if not vid.startswith('9')][:2]
        player.data['vision_cards'] = [
            {'user_vc_id': '770001', 'vc_id': vc_ids[0], 'level': 10, 'exp': 50, 'total_exp': 500},
            {'user_vc_id': '770002', 'vc_id': vc_ids[1], 'level': 7, 'exp': 0, 'total_exp': 300},
        ]

        # Seed Item World custom weapons
        player.data['exvius_equip_grow'] = {
            'selected': '',
            'custom_seq': 2,
            'custom': {
                '1520000001': {
                    'base_item_id': '302000100',
                    'ex_learn': '24:100090,24:108302,24:450800',
                    'before_ex_learn': '',
                },
                '1520000002': {
                    'base_item_id': '301001700',
                    'ex_learn': '24:100125',
                    'before_ex_learn': '',
                },
            },
            'run': None,
            'points': 0,
            'potions_granted': False,
            'claimed_rewards': [],
        }

        # Seed sublimation skills (1 ability + 1 magic) and slot bitmask on unit 0
        magic_id = next(iter(ps._load_ndjson('F_MAGIC_MST.ndjson', 'QV1HE7Wq')))
        player.data['exvius_sublimation'] = {
            'skills': {
                units[0]['instance_id']: {'910001': '910002', magic_id: '920002'},
            },
            'slots': {
                units[0]['instance_id']: 3,
            },
        }
        return player, units, vc_ids, magic_id

    def test_11_party_type_7_bugs_empty_clear_espers_projection_scrub(self):
        player, units, _vc_ids, _magic_id = self._setup_self_companion_roster()

        # Bug D (scrub): stale unedited special['7'] whose members/espers diverged from story is wiped
        player.data['party'].setdefault('special', {})['7'] = {
            'decks': [{'id': 0, 'name': 'Party 1', 'members': [
                {'member_type': 1, 'disp_order': 0, 'instance_id': units[0]['instance_id']},
            ]}],
            'active_deck': 0,
            'beast_decks': {'0': [1, 2, 0, 0, 0]},
        }
        self.assertEqual(jf.self_companion_entries(player), [])
        grp_before = player.groups()
        self.assertEqual(player.data['party']['special']['7']['decks'][0]['members'], [])
        self.assertEqual(player.data['party']['special']['7']['beast_decks'], {})
        # REbh19u0 emits 5 slots (not 6) for party_type '7'
        rebh = next(r for r in grp_before['REbh19u0'] if r['r21y0YzS'] == '0')
        self.assertEqual(rebh['XZ4Kh7Ic'], '0:0,1:0,2:0,3:0,4:0')

        # Ensure special_party('8') still projects 6 esper slots (unaffected by party_type '7' fix)
        player.special_party('8')
        grp_with_8 = player.groups()
        qvx = next(r for r in grp_with_8['qVX5Lab8'] if r['r21y0YzS'] == '0')
        self.assertEqual(len(qvx['XZ4Kh7Ic'].split(',')), 6)

        # Bug B & C: 5-slot esper edit in party_type '7' saves to special['7'] WITHOUT touching story Party 1
        story_beasts_before = list(player.data['beast_decks']['0'])
        fp.apply_party_edit(json.dumps({
            'CN92arJK': [{'xBi3L6yR': '7', 'r21y0YzS': '0'}],
            '5Eb0Rig6': [{
                'r21y0YzS': '0',
                'G4L0YIB2': 'Party 1',
                '2A6fYiEC': f"1:0:{units[0]['instance_id']},0:2:{units[2]['instance_id']}",
                'w1JG7i9j': f"{units[0]['instance_id']}:1,{units[2]['instance_id']}:0",
            }],
            '49rQB3fP': [{'r21y0YzS': '0', 'XZ4Kh7Ic': '0:2,1:0,2:1,3:0,4:0'}],
        }))
        sp7 = player.special_party('7')
        self.assertTrue(sp7.get('user_edited'))
        self.assertEqual(sp7['beast_decks']['0'], [2, 0, 1, 0, 0])
        self.assertEqual(player.data['beast_decks']['0'], story_beasts_before)  # Story Party 1 UNTOUCHED!
        grp_after = player.groups()
        rebh_after = next(r for r in grp_after['REbh19u0'] if r['r21y0YzS'] == '0')
        self.assertEqual(rebh_after['XZ4Kh7Ic'], '0:2,1:0,2:1,3:0,4:0')

        # Bug A: Clearing all 5 companion slots (empty 2A6fYiEC) succeeds cleanly
        fp.apply_party_edit(json.dumps({
            'CN92arJK': [{'xBi3L6yR': '7', 'r21y0YzS': '0'}],
            '5Eb0Rig6': [{'r21y0YzS': '0', 'G4L0YIB2': 'Party 1', '2A6fYiEC': '', 'w1JG7i9j': ''}],
            '49rQB3fP': [{'r21y0YzS': '0', 'XZ4Kh7Ic': '0:0,1:0,2:0,3:0,4:0'}],
        }))
        self.assertEqual(sp7['decks'][0]['members'], [])
        self.assertEqual(sp7['beast_decks']['0'], [0, 0, 0, 0, 0])
        self.assertTrue(sp7.get('user_edited'))
        self.assertEqual(player.data['beast_decks']['0'], story_beasts_before)  # Still untouched
        self.assertEqual(jf.self_companion_entries(player), [])

        # Bug D (unit_equip): equipping a unit in party_type '7' sets user_edited = True
        sp7['user_edited'] = False
        player.grant_equipment(302000100, 2)
        ea.HANDLERS['pB3st6Tg']({}, {
            'Er92Kdhm': [{
                'xBi3L6yR': '7',
                'r21y0YzS': '0',
                '93Y6evuT': f"{units[0]['instance_id']}:1-302000100@2-0@3-0@4-0@5-0@6-0",
            }],
        })
        self.assertTrue(sp7.get('user_edited'))

    def test_12_self_companion_serialization_custom_weapon_esper_vc_bs_trust(self):
        player, units, vc_ids, magic_id = self._setup_self_companion_roster()
        sp7 = player.special_party('7')
        sp7['user_edited'] = True
        sp7['decks'][0]['members'] = [
            {'member_type': 1, 'disp_order': 0, 'instance_id': units[0]['instance_id']},
            {'member_type': 0, 'disp_order': 3, 'instance_id': units[3]['instance_id']},
        ]
        sp7['decks'][0]['brave_shift'] = {units[0]['instance_id']: 1}
        sp7['beast_decks']['0'] = [2, 0, 0, 1, 0]
        sp7['deck_equips'] = {
            '0': {
                units[0]['instance_id']: {
                    'equipment': {'1': '1520000001', '2': '0', '3': '404000200', '4': '0', '5': '0', '6': '0'},
                    'materia': ['504201440', '0', '0', '0'],
                    'vision_card': f'0-770001-{vc_ids[0]}',
                    'shift_equipment': {'1': '1520000002', '2': '1520000001', '3': '0', '4': '0', '5': '0', '6': '0'},
                    'shift_materia': ['0', '504201440', '0', '0'],
                    'shift_vision_card': f'770002-{vc_ids[1]}',
                },
            },
        }

        entries = jf.self_companion_entries(player)
        self.assertEqual([e['friend_id'] for e in entries], ['999990001', '999990004'])
        self.assertEqual([e['tab'] for e in entries], ['1', '4'])
        self.assertEqual([e['instance_id'] for e in entries], ['9999900011', '9999900041'])

        e0 = entries[0]
        row = e0['row']
        # 9Tbns0eI must be the last key (commit token)
        self.assertEqual(list(row.keys())[-1], '9Tbns0eI')
        self.assertEqual(row['9Tbns0eI'], '999990001')
        self.assertEqual(row['m3Wghr1j'], '999990001')
        self.assertEqual(row['og2GHy49'], '9999900011')
        self.assertEqual(row['Y58ENcB4'], '1')
        self.assertEqual(row['9qh17ZUf'], 'Tester [슬롯1]')
        self.assertEqual(row['L8d0fqpT'], '123')
        self.assertEqual(row['n69quiCJ'], '10201')
        self.assertEqual(row['10fNKueF'], '130')
        self.assertEqual(row['f8vk4JrD'], '3')
        self.assertEqual(row['P8S2IV7C'], '10')
        self.assertEqual(row['a71oxzCH'], '40')
        self.assertEqual(row['EXf5G3Mk'], '1234')
        self.assertEqual(row['f17L8wuX'], '1000')
        self.assertEqual(row['o6m7L38B'], '1000')
        self.assertEqual(row['T9Apq5fS'], '3')
        self.assertIn('2:910001:910002', row['7prvxi90'])
        self.assertIn(f'1:{magic_id}:920002', row['7prvxi90'])
        self.assertEqual(row['w1JG7i9j'], '9999900011:1')

        # 5-component stats include base, pots, doors, EX, exbonus
        hp_parts = [int(x) for x in row[ps.STAT_TOKENS[0]].split('-')]
        self.assertEqual(len(hp_parts), 5)
        self.assertGreater(hp_parts[0], 0)
        self.assertEqual(hp_parts[1], 500)
        self.assertEqual(hp_parts[2], 250)
        self.assertEqual(hp_parts[4], 100)

        # Dual-form equipment & materia
        self.assertIn('|', row['93Y6evuT'])
        self.assertIn('1-1520000001', row['93Y6evuT'].split('|')[0])
        self.assertIn('1-1520000002', row['93Y6evuT'].split('|')[1])
        self.assertIn('|', row['80NUYFMJ'])

        # Item World custom weapon abilities (deduplicated across normal & shift)
        self.assertEqual(
            row['7yPoWe4Z'],
            '1520000001:302000100:24@100090:24@108302:24@450800,1520000002:301001700:24@100125',
        )

        # Esper & Esper Board (no i5pd8xr3)
        esper_parts = [int(x) for x in row['XZ4Kh7Ic'].split(',')]
        self.assertEqual(len(esper_parts), 9)
        self.assertEqual(esper_parts[:3], [2, 3, 50])
        self.assertEqual(row['Th31onuv'], 'a000000000000001')
        self.assertNotIn('i5pd8xr3', row)

        # Dual-form Vision Cards with synthetic keys 999990001_0 and 999990001_1
        self.assertEqual(row['5giCMUd2'], vc_ids[0])
        self.assertEqual(row['nQ1iAGf3'], '0-999990001_0|0-999990001_1')
        vc_map = {v['gXb32xzQ']: v for v in e0['vc_rows']}
        self.assertEqual(set(vc_map), {'999990001_0', '999990001_1'})
        self.assertEqual(vc_map['999990001_0']['5giCMUd2'], vc_ids[0])
        self.assertEqual(vc_map['999990001_0']['7wV3QZ80'], '10')
        self.assertEqual(vc_map['999990001_0']['Y58ENcB4'], '1')
        self.assertEqual(vc_map['999990001_1']['5giCMUd2'], vc_ids[1])
        self.assertEqual(vc_map['999990001_1']['7wV3QZ80'], '7')
        self.assertEqual(vc_map['999990001_1']['Y58ENcB4'], '1')

        # Self-companions never pollute relations or load_friends()
        self.assertEqual(jf._state()['relations'], {})
        self.assertEqual(jf.load_friends(), [])

    def test_13_five_tab_routing_zsq_guards_and_helper_validation(self):
        player, units, _vc_ids, _magic_id = self._setup_self_companion_roster()
        # Accept 1 AI catalog friend
        ai_fid = '401014627'
        ea.HANDLERS['j0A5vQd8']({}, _req(ai_fid))

        # Populate companion slots 0 (Tab 1), 1 (Tab 2), and 4 (Tab 5); leave Tabs 3 & 4 empty
        sp7 = player.special_party('7')
        sp7['user_edited'] = True
        sp7['decks'][0]['members'] = [
            {'member_type': 1, 'disp_order': 0, 'instance_id': units[0]['instance_id']},
            {'member_type': 0, 'disp_order': 1, 'instance_id': units[1]['instance_id']},
            {'member_type': 0, 'disp_order': 4, 'instance_id': units[4]['instance_id']},
        ]
        sp7['deck_equips'] = {
            '0': {
                units[0]['instance_id']: {'vision_card': '0-770001'},
                units[1]['instance_id']: {'vision_card': '0-770002'},
            },
        }

        ai_vc_key = jf._vc_info_row(jf._load_catalog()['by_id'][ai_fid])['gXb32xzQ']

        # Single-tab requests 1..5: self-companion (if assigned) FIRST, then accepted AI friend, matching Y58ENcB4;
        # no 9Tp2fiyB / 2MKHk9cg, and 9iW4xAFL carries tab-matched VC rows without loss.
        expected_by_tab = {
            '1': (['999990001', ai_fid], {('1', '999990001_0'), ('1', ai_vc_key)}),
            '2': (['999990002', ai_fid], {('2', '999990002_0'), ('2', ai_vc_key)}),
            '3': ([ai_fid], {('3', ai_vc_key)}),
            '4': ([ai_fid], {('4', ai_vc_key)}),
            '5': (['999990005', ai_fid], {('5', ai_vc_key)}),
        }
        for tab, (exp_ids, exp_vcs) in expected_by_tab.items():
            rt = ea.HANDLERS['AJhnI37s'](
                {'9Tp2fiyB': [{'stale': 1}], '2MKHk9cg': [{'stale': 1}]},
                {'I53AVzSo': [{'Y58ENcB4': tab}]},
            )
            self.assertEqual([r['m3Wghr1j'] for r in rt['pzf5se6V']], exp_ids, f'tab={tab}')
            self.assertTrue(all(r['Y58ENcB4'] == tab for r in rt['pzf5se6V']), f'tab={tab}')
            self.assertNotIn('9Tp2fiyB', rt, f'tab={tab}')
            self.assertNotIn('2MKHk9cg', rt, f'tab={tab}')
            self.assertEqual([r['m3Wghr1j'] for r in rt['56gJBnVh']], [ai_fid])  # 56gJBnVh has AI friends ONLY
            self.assertEqual({(v['Y58ENcB4'], v['gXb32xzQ']) for v in rt['9iW4xAFL']}, exp_vcs, f'tab={tab}')

        # Full load (Y58ENcB4 == '-1' or missing):
        # Tab 1 in pzf5se6V + 9iW4xAFL; Tabs 2..5 in 9Tp2fiyB + 2MKHk9cg (with lossless per-tab VC rows).
        expected_extra_rows = [
            ('2', '999990002'), ('2', ai_fid),
            ('3', ai_fid),
            ('4', ai_fid),
            ('5', '999990005'), ('5', ai_fid),
        ]
        expected_extra_vcs = {
            ('2', '999990002_0'), ('2', ai_vc_key),
            ('3', ai_vc_key),
            ('4', ai_vc_key),
            ('5', ai_vc_key),
        }
        for req_full in ({'I53AVzSo': [{'Y58ENcB4': '-1'}]}, {}):
            rf = ea.HANDLERS['AJhnI37s']({}, req_full)
            self.assertEqual([(r['Y58ENcB4'], r['m3Wghr1j']) for r in rf['pzf5se6V']], [('1', '999990001'), ('1', ai_fid)])
            self.assertEqual([(r['Y58ENcB4'], r['m3Wghr1j']) for r in rf['9Tp2fiyB']], expected_extra_rows)
            self.assertEqual(
                {(v['Y58ENcB4'], v['gXb32xzQ']) for v in rf['9iW4xAFL']},
                {('1', '999990001_0'), ('1', ai_vc_key)},
            )
            self.assertEqual({(v['Y58ENcB4'], v['gXb32xzQ']) for v in rf['2MKHk9cg']}, expected_extra_vcs)
            self.assertEqual([r['m3Wghr1j'] for r in rf['56gJBnVh']], [ai_fid])
            # Friend Lv counts ONLY accepted AI friends (1), not self-companions
            self.assertEqual(rf['UaPBS5H0'][0]['Ey50pR6I'], '1')

        # ZSq2y7EX (ReinforcementSettingRequest) returns all 5 tabs + VCs + LhVz6aD2
        rz = ea.HANDLERS['ZSq2y7EX']({}, {})
        self.assertIn('LhVz6aD2', rz)
        self.assertEqual([(r['Y58ENcB4'], r['m3Wghr1j']) for r in rz['pzf5se6V']], [('1', '999990001'), ('1', ai_fid)])
        self.assertEqual([(r['Y58ENcB4'], r['m3Wghr1j']) for r in rz['9Tp2fiyB']], expected_extra_rows)
        self.assertEqual({(v['Y58ENcB4'], v['gXb32xzQ']) for v in rz['2MKHk9cg']}, expected_extra_vcs)

        # Accepting a 2nd AI friend immediately updates Tab 1 AND Tabs 2..5 (rows + lossless VCs)
        ai_fid2 = '401014527'
        ai_vc_key2 = jf._vc_info_row(jf._load_catalog()['by_id'][ai_fid2])['gXb32xzQ']
        req2 = ea.HANDLERS['j0A5vQd8']({}, _req(ai_fid2))
        self.assertEqual(
            [(r['Y58ENcB4'], r['m3Wghr1j']) for r in req2['pzf5se6V']],
            [('1', '999990001'), ('1', ai_fid), ('1', ai_fid2)],
        )
        self.assertEqual(
            [(r['Y58ENcB4'], r['m3Wghr1j']) for r in req2['9Tp2fiyB']],
            [
                ('2', '999990002'), ('2', ai_fid), ('2', ai_fid2),
                ('3', ai_fid), ('3', ai_fid2),
                ('4', ai_fid), ('4', ai_fid2),
                ('5', '999990005'), ('5', ai_fid), ('5', ai_fid2),
            ],
        )
        self.assertEqual(
            {(v['Y58ENcB4'], v['gXb32xzQ']) for v in req2['9iW4xAFL']},
            {('1', '999990001_0'), ('1', ai_vc_key), ('1', ai_vc_key2)},
        )
        self.assertEqual(
            {(v['Y58ENcB4'], v['gXb32xzQ']) for v in req2['2MKHk9cg']},
            expected_extra_vcs | {('2', ai_vc_key2), ('3', ai_vc_key2), ('4', ai_vc_key2), ('5', ai_vc_key2)},
        )
        # Deleting 2nd friend immediately restores all 5 tabs + VCs to 1-friend state
        del2 = ea.HANDLERS['a2d6omAy']({}, _req(ai_fid2))
        self.assertEqual([(r['Y58ENcB4'], r['m3Wghr1j']) for r in del2['pzf5se6V']], [('1', '999990001'), ('1', ai_fid)])
        self.assertEqual([(r['Y58ENcB4'], r['m3Wghr1j']) for r in del2['9Tp2fiyB']], expected_extra_rows)
        self.assertEqual({(v['Y58ENcB4'], v['gXb32xzQ']) for v in del2['2MKHk9cg']}, expected_extra_vcs)

        # Guards: detail returns row + VC, favorite & delete return harmless state without touching relations
        det = ea.HANDLERS['7kG0JAvE']({}, _req('999990001', {'K3BV17gk': '1'}))
        self.assertEqual(len(det['2vuhy0Ex']), 1)
        self.assertEqual(det['2vuhy0Ex'][0]['m3Wghr1j'], '999990001')
        self.assertEqual(list(det['2vuhy0Ex'][0].keys())[-1], '9Tbns0eI')
        self.assertEqual({v['gXb32xzQ'] for v in det['E6F15aW2']}, {'999990001_0'})

        fav = ea.HANDLERS['1oE3Fwn4']({}, _req('999990001', {'8zE6w9RP': '1'}))
        self.assertEqual(fav['2vuhy0Ex'][0]['m3Wghr1j'], '999990001')
        self.assertNotIn('999990001', jf._state()['relations'])

        dele = ea.HANDLERS['a2d6omAy']({}, _req('999990001'))
        self.assertEqual(dele['I53AVzSo'][0]['0NVFk2fD'], '')
        self.assertEqual([r['m3Wghr1j'] for r in dele['56gJBnVh']], [ai_fid])
        self.assertEqual(jf._state()['relations'], {ai_fid: {'type': 1, 'favorite': 0}})

        # exvius_actions_modes._helper() validates synthetic self-companions without touching load_friends()
        self.assertEqual([f['friend_id'] for f in jf.load_friends()], [ai_fid])
        self.assertEqual(
            modes._helper({'dUX7Pt5i': '999990002', 'qLke7K8f': units[1]['master_id']}),
            '999990002',
        )
        with self.assertRaises(modes._Refused):
            modes._helper({'dUX7Pt5i': '999990002', 'qLke7K8f': '100000102'})  # wrong master_id
        with self.assertRaises(modes._Refused):
            modes._helper({'dUX7Pt5i': '999990003', 'qLke7K8f': units[2]['master_id']})  # unassigned slot
        # Normal catalog friend still works
        self.assertEqual(modes._helper({'dUX7Pt5i': ai_fid, 'qLke7K8f': ai_fid}), ai_fid)

    def test_14_mission_start_to_end_companion_qLke7K8f_and_challenges(self):
        player, units, _vc_ids, _magic_id = self._setup_self_companion_roster()
        # Active story party has 2 units (Lasswell + Rain)
        self.assertEqual(len(player.data['party']['decks'][0]['members']), 2)

        # Assign self-companion unit[0] to slot 0
        sp7 = player.special_party('7')
        sp7['user_edited'] = True
        sp7['decks'][0]['members'] = [
            {'member_type': 1, 'disp_order': 0, 'instance_id': units[0]['instance_id']},
        ]
        comp_mid = units[0]['master_id']

        # Find a real category tag on comp_mid and on starter units for conditions 170..173
        comp_cats = [c for c in str((ps.unit_mst(comp_mid) or {}).get('GPUkhv72') or '').split(',') if c.isdigit()]
        self.assertTrue(comp_cats)
        starter_cat_sets = [
            {c for c in str((ps.unit_mst(u['master_id']) or {}).get('GPUkhv72') or '').split(',') if c.isdigit()}
            for u in player.data['roster'][:2]
        ]
        shared_starter_cat = next(iter(starter_cat_sets[0] & starter_cat_sets[1]))

        # 1) MissionStart (29JRaDbd) sends dUX7Pt5i + qLke7K8f
        ea.HANDLERS['29JRaDbd']({}, {
            'jQsE54Iz': [{'qo3PECw6': '1110101', 'dUX7Pt5i': '999990001', 'qLke7K8f': comp_mid}],
        })
        self.assertEqual(jm._state['helper_id'], '999990001')
        self.assertEqual(jm._state['helper_master'], comp_mid)

        # 2) MissionEnd omits qLke7K8f (JP 11.0.0 client behavior): only dUX7Pt5i is sent
        end_body = json.dumps({
            'jQsE54Iz': [{'qo3PECw6': '1110101', 'dUX7Pt5i': '999990001'}],
            '2urzfX6d': [{'69ieJGhD': '1:1001:1'}],
        })
        ctx = fb.mission_result_from(end_body)
        self.assertEqual(ctx.get('helper_master'), comp_mid)
        self.assertEqual(ctx['party_size'], 3)  # 2 story units + 1 companion

        # Challenge 35: party size <= N (3 units total -> <=3 True, <=2 False)
        self.assertTrue(fb.CONDITION_CHECKS['35'](ctx, '3'))
        self.assertFalse(fb.CONDITION_CHECKS['35'](ctx, '2'))

        # Challenge 36: bring unit X (satisfied by self-companion!)
        self.assertTrue(fb.CONDITION_CHECKS['36'](ctx, comp_mid))
        self.assertFalse(fb.CONDITION_CHECKS['36'](ctx, '207000317'))

        # Challenge 170 (all incl. companion in category) vs 171 (party excl. companion in category)
        # & 172 (N party units excl. companion in category) & 173 (all incl. companion in any listed category)
        self.assertTrue(fb.CONDITION_CHECKS['171'](ctx, shared_starter_cat))
        self.assertTrue(fb.CONDITION_CHECKS['172'](ctx, f'2:{shared_starter_cat}'))
        self.assertTrue(fb.CONDITION_CHECKS['173'](ctx, f'{shared_starter_cat}:{comp_cats[0]}'))
        if shared_starter_cat not in comp_cats:
            self.assertFalse(fb.CONDITION_CHECKS['170'](ctx, shared_starter_cat))

        # 3) Fallback resolution when MissionStart state was reset (e.g., resumed battle)
        jm._state.update(mission=None, helper_id=None, helper_master=None)
        ctx_fallback = fb.mission_result_from(end_body)
        self.assertEqual(ctx_fallback.get('helper_master'), comp_mid)
        self.assertEqual(ctx_fallback['party_size'], 3)

        # 4) Departing without companion (no dUX7Pt5i / w40YsHIz) does NOT inject stale helper
        ea.HANDLERS['BSq28mwY']({}, {'jQsE54Iz': [{'qo3PECw6': '1110101'}]})
        end_no_helper = json.dumps({
            'jQsE54Iz': [{'qo3PECw6': '1110101'}],
            '2urzfX6d': [{'69ieJGhD': '1:1001:1'}],
        })
        ctx_solo = fb.mission_result_from(end_no_helper)
        self.assertIsNone(ctx_solo.get('helper_master'))
        self.assertEqual(ctx_solo['party_size'], 2)
        self.assertTrue(fb.CONDITION_CHECKS['35'](ctx_solo, '2'))
        self.assertFalse(fb.CONDITION_CHECKS['36'](ctx_solo, comp_mid))

    def test_15_self_companion_edge_cases_non_nv_shift_only_vc_partial_deck_and_empty_helper_mid(self):
        player, units, vc_ids, _magic_id = self._setup_self_companion_roster()

        # (a) Non-NV 3*~7* unit without Brave Shift (Rain 100000102)
        non_nv = player.grant_unit('100000102', instance_id='800000201')
        non_nv['level'] = 40
        non_nv['nv_ex_level'] = 0
        non_nv['limit_ex_lv'] = 0
        non_nv['equipment'] = {'1': '301001700', '2': '0', '3': '404000200', '4': '0', '5': '0', '6': '0'}
        non_nv['materia'] = ['504201440', '0', '0', '0']
        non_nv['vision_card'] = ''
        non_nv['skin_id'] = '100000102'

        # (b) NV unit with shift-only Vision Card (no normal VC, only shift_vision_card)
        shift_only_unit = units[1]
        shift_only_unit['equipment'] = {'1': '302000100', '2': '0', '3': '0', '4': '0', '5': '0', '6': '0'}
        shift_only_unit['materia'] = ['504201440', '0', '0', '0']

        # (c) Unit with partial deck0_equips (only vision_card overridden -> equipment/materia/skin inherit from unit)
        #     plus another unit explicitly unequipped in deck0_equips -> stays empty.
        partial_unit = units[0]
        partial_unit['equipment'] = {'1': '301001700', '2': '0', '3': '0', '4': '0', '5': '0', '6': '0'}
        partial_unit['materia'] = ['504201440', '0', '0', '0']
        partial_unit['skin_id'] = '401014627'

        unequipped_unit = units[2]
        unequipped_unit['equipment'] = {'1': '301001700', '2': '0', '3': '0', '4': '0', '5': '0', '6': '0'}
        unequipped_unit['vision_card'] = f'0-770001-{vc_ids[0]}'

        sp7 = player.special_party('7')
        sp7['user_edited'] = True
        sp7['decks'][0]['members'] = [
            {'member_type': 1, 'disp_order': 0, 'instance_id': partial_unit['instance_id']},
            {'member_type': 0, 'disp_order': 1, 'instance_id': non_nv['instance_id']},
            {'member_type': 0, 'disp_order': 2, 'instance_id': shift_only_unit['instance_id']},
            {'member_type': 0, 'disp_order': 3, 'instance_id': unequipped_unit['instance_id']},
        ]
        sp7['deck_equips'] = {
            '0': {
                partial_unit['instance_id']: {'vision_card': f'0-770001-{vc_ids[0]}'},
                shift_only_unit['instance_id']: {'vision_card': '', 'shift_vision_card': f'0-770002-{vc_ids[1]}'},
                unequipped_unit['instance_id']: {
                    'equipment': {'1': '0', '2': '0', '3': '0', '4': '0', '5': '0', '6': '0'},
                    'vision_card': '',
                },
            },
        }

        entries = {e['friend_id']: e for e in jf.self_companion_entries(player)}
        self.assertEqual(set(entries), {'999990001', '999990002', '999990003', '999990004'})

        # Verify partial deck_equips merge (slot 0 -> 999990001)
        r_partial = entries['999990001']['row']
        self.assertIn('1-301001700', r_partial['93Y6evuT'])
        self.assertIn('1-504201440', r_partial['80NUYFMJ'])
        self.assertEqual(r_partial['2c8nqLrM'], '401014627')
        self.assertEqual(r_partial['nQ1iAGf3'], '0-999990001_0')
        self.assertNotIn('|', r_partial['93Y6evuT'])

        # Verify intentional unequip in deck_equips (slot 3 -> 999990004) stays empty
        r_un = entries['999990004']['row']
        self.assertEqual(r_un['93Y6evuT'], '1-0@2-0@3-0@4-0@5-0@6-0')
        self.assertNotIn('nQ1iAGf3', r_un)
        self.assertEqual(entries['999990004']['vc_rows'], [])

        # Verify (a) non-NV 3*~7* unit without Brave Shift (slot 1 -> 999990002)
        r_non_nv = entries['999990002']['row']
        self.assertEqual(r_non_nv[ps.UNIT_KEY], '100000102')
        self.assertEqual(r_non_nv['f8vk4JrD'], '0')
        self.assertEqual(r_non_nv['P8S2IV7C'], '0')
        self.assertNotIn('|', r_non_nv['93Y6evuT'])
        self.assertNotIn('|', r_non_nv['80NUYFMJ'])
        self.assertIn('1-301001700', r_non_nv['93Y6evuT'])
        self.assertIn('3-404000200', r_non_nv['93Y6evuT'])
        self.assertNotIn('nQ1iAGf3', r_non_nv)
        self.assertEqual(entries['999990002']['vc_rows'], [])

        # Verify (b) shift-only Vision Card (slot 2 -> 999990003)
        r_shift_vc = entries['999990003']['row']
        self.assertEqual(r_shift_vc['5giCMUd2'], vc_ids[1])
        self.assertEqual(r_shift_vc['nQ1iAGf3'], '0-0|0-999990003_1')
        self.assertIn('|', r_shift_vc['93Y6evuT'])
        self.assertIn('1-302000100', r_shift_vc['93Y6evuT'].split('|')[0])
        self.assertEqual([v['gXb32xzQ'] for v in entries['999990003']['vc_rows']], ['999990003_1'])

        # Verify (c) _helper called with dUX7Pt5i='999990001' and empty/missing qLke7K8f
        self.assertEqual(modes._helper({'dUX7Pt5i': '999990001'}), '999990001')
        self.assertEqual(modes._helper({'dUX7Pt5i': '999990001', 'qLke7K8f': ''}), '999990001')
        # Non-empty mismatched qLke7K8f must still be refused
        with self.assertRaises(modes._Refused):
            modes._helper({'dUX7Pt5i': '999990001', 'qLke7K8f': '100000102'})


if __name__ == '__main__':
    try:
        res = unittest.main(verbosity=2, exit=False)
        raise SystemExit(0 if res.result.wasSuccessful() else 1)
    finally:
        _TMP_DATA_DIR.cleanup()
