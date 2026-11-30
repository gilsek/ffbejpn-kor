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
import ffbe_friends as ff  # noqa: E402
import ffbe_pipeline as fp_pipe  # noqa: E402
import ffbe_player as fp  # noqa: E402
import ffbe_state  # noqa: E402
import jp_friends as jf  # noqa: E402
import player_state as ps  # noqa: E402

ps.MST_DIR = str(JP_MST)
fp.MST_DIR = str(JP_MST)
fp.DATA_ROOT = str(JP_ENGINE)

jf.install(None)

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
        for tag in ('iAs67PhJ', 'j0A5vQd8', 'a2d6omAy', 'u7Id4bMg', 'AJhnI37s',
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
        self.assertGreaterEqual(int(vc_rows[vc_key]['7wV3QZ80']), 1)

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

        ri = ea.HANDLERS['AJhnI37s']({'9Tp2fiyB': [{'stale': 1}]}, {})
        self.assertNotIn('9Tp2fiyB', ri)
        self.assertEqual([r['m3Wghr1j'] for r in ri['pzf5se6V']], [target])
        self.assertEqual([r['m3Wghr1j'] for r in ri['56gJBnVh']], [target])
        self.assertTrue(ri.get('9iW4xAFL'))

        # Delete restores unit to suggest pool & menu count while preserving counts['friend']
        d = ea.HANDLERS['a2d6omAy']({}, _req(target))
        self.assertEqual(d['I53AVzSo'][0]['0NVFk2fD'], target)
        self.assertEqual(d['56gJBnVh'], [])
        self.assertEqual(d['pzf5se6V'], [])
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


if __name__ == '__main__':
    try:
        res = unittest.main(verbosity=2, exit=False)
        raise SystemExit(0 if res.result.wasSuccessful() else 1)
    finally:
        _TMP_DATA_DIR.cleanup()
