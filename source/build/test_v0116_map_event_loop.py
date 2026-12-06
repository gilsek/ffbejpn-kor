"""Regression tests for multi-scene F_MAP_EVENT_MST resource groups and playing_map_event reset.

Run: python -I -X utf8 build/test_v0116_map_event_loop.py
"""
from __future__ import annotations

import json
import os
import pathlib
import plistlib
import site
import sys
import tempfile
import unittest

sys.path.append(site.getusersitepackages())

REPO = pathlib.Path(__file__).resolve().parent.parent
OVERLAY_DIR = REPO / 'build' / 'engine_overlay'
UPSTREAM_SERVER = pathlib.Path(r'C:\Users\USER\Documents\Projects\ffbe_offline_modfix\upstream\source\server')
JP_ENGINE = REPO / 'build' / 'out' / 'jp_offline' / 'engine'
JP_MST = JP_ENGINE / 'static' / 'mst_decoded'

os.environ['MST_DIR'] = str(JP_MST)
os.environ['TEXT_DIR'] = str(JP_ENGINE / 'static' / 'text_decoded')
sys.path[:0] = [str(OVERLAY_DIR), str(UPSTREAM_SERVER), str(REPO / 'tools'), str(REPO / 'tools' / 'vendor')]

import capture_server as cs  # noqa: E402
import jp_accounts  # noqa: E402
import jp_compat  # noqa: E402
import player_state as ps  # noqa: E402

ps.MST_DIR = str(JP_MST)


def _by_progress(rows: list[dict]) -> dict[str, list[dict]]:
    grouped: dict[str, list[dict]] = {}
    for row in rows:
        grouped.setdefault(str(row['0G7J2vfD']), []).append(row)
    return grouped


class MapEventLoopTest(unittest.TestCase):
    def test_1182003_splits_maps_and_scenes_by_progress(self):
        rows = jp_compat._map_event_resources('1182003')
        grouped = _by_progress(rows)
        self.assertEqual(sorted(grouped.keys()), ['0', '1', '2'])

        p0 = [r['pJ56sAEo'] for r in grouped['0']]
        p1 = [r['pJ56sAEo'] for r in grouped['1']]
        p2 = [r['pJ56sAEo'] for r in grouped['2']]

        self.assertIn('550310400.cpk', p0)
        self.assertIn('550310403.cpk', p0)
        self.assertNotIn('550310104.cpk', p0)
        self.assertIn('la108_event_army.acb', p0)
        self.assertIn('la307_dungeon_castle1.acb', p0)

        self.assertIn('550310100.cpk', p1)
        self.assertIn('550310104.cpk', p1)
        self.assertNotIn('550310403.cpk', p1)
        self.assertIn('la108_event_army.acb', p1)

        self.assertEqual(p2, p0)

    def test_roundtrip_events_1317003_and_1172001(self):
        g_1317003 = _by_progress(jp_compat._map_event_resources('1317003'))
        self.assertEqual(sorted(g_1317003.keys()), ['0', '1', '2', '3', '4'])
        expected_scenes = ['550710703.cpk', '550610404.cpk', '550210410.cpk', '550611404.cpk']
        expected_maps = ['550710700.cpk', '550610400.cpk', '550210400.cpk', '550611400.cpk']
        for idx, (sc, mp) in enumerate(zip(expected_scenes, expected_maps)):
            files = [r['pJ56sAEo'] for r in g_1317003[str(idx)]]
            self.assertIn(sc, files)
            self.assertIn(mp, files)
        self.assertEqual(
            [r['pJ56sAEo'] for r in g_1317003['4']],
            [r['pJ56sAEo'] for r in g_1317003['0']],
        )

        g_1172001 = _by_progress(jp_compat._map_event_resources('1172001'))
        self.assertEqual(sorted(g_1172001.keys()), ['0', '1', '2'])
        self.assertIn('550210601.cpk', [r['pJ56sAEo'] for r in g_1172001['0']])
        self.assertIn('550210600.cpk', [r['pJ56sAEo'] for r in g_1172001['0']])
        self.assertIn('550110205.cpk', [r['pJ56sAEo'] for r in g_1172001['1']])
        self.assertIn('550110200.cpk', [r['pJ56sAEo'] for r in g_1172001['1']])
        self.assertEqual(
            [r['pJ56sAEo'] for r in g_1172001['2']],
            [r['pJ56sAEo'] for r in g_1172001['0']],
        )

    def test_single_map_multi_scene_1277003(self):
        grouped = _by_progress(jp_compat._map_event_resources('1277003'))
        self.assertEqual(sorted(grouped.keys()), ['0', '1', '2'])
        self.assertIn('550513200.cpk', [r['pJ56sAEo'] for r in grouped['0']])
        self.assertIn('550513203.cpk', [r['pJ56sAEo'] for r in grouped['0']])
        self.assertIn('550513200.cpk', [r['pJ56sAEo'] for r in grouped['1']])
        self.assertIn('550513204.cpk', [r['pJ56sAEo'] for r in grouped['1']])

    def test_all_40_multi_scene_map_events(self):
        map_events = ps._load_ndjson('F_MAP_EVENT_MST.ndjson', '4SWuwc0M')
        resources = {
            **ps._load_ndjson('F_RESOURCE_MST.ndjson', '9ZCEWn0z'),
            **ps._load_ndjson('F_RESOURCE_MAP_MST.ndjson', 'Nnb20keZ'),
        }
        multi_ids = []
        for eid, row in map_events.items():
            if eid == '__rows__' or not isinstance(row, dict):
                continue
            rids = [x.strip() for x in str(row.get('q4f9IdMs') or '').split(',') if x.strip()]
            scenes = [resources[rid] for rid in rids if rid in resources and str(resources[rid].get('dX0SkK3j')) == '300']
            if len(scenes) < 2:
                continue
            multi_ids.append(eid)
            rows = jp_compat._map_event_resources(eid)
            grouped = _by_progress(rows)
            self.assertEqual(len(grouped), len(scenes) + 1, f'event {eid}')
            for idx, sc in enumerate(scenes):
                p_scenes = [r['pJ56sAEo'] for r in grouped[str(idx)] if r['dX0SkK3j'] == '300']
                self.assertEqual(p_scenes, [sc['pJ56sAEo']], f'event {eid} progress {idx}')
        self.assertEqual(len(multi_ids), 40)

    def test_single_scene_event_returns_empty(self):
        self.assertEqual(jp_compat._map_event_resources('1182001'), [])

    def test_reply_pipeline_wrapper_injects_1IfDqR4n(self):
        orig = cs.reply_pipeline
        try:
            cs.reply_pipeline = lambda spec, **kwargs: dict(spec)
            jp_compat.install_map_event_resources(None)
            wrapped = cs.reply_pipeline

            out = wrapped(
                {'1IfDqR4n': [], 'LhVz6aD2': []},
                reply_id='jnw49dUq',
                plaintext=json.dumps({'1zTjkp5B': [{'6uIYE15X': '1182003'}]}),
                mid=None,
            )
            self.assertTrue(len(out['1IfDqR4n']) >= 6)

            existing = [{'6uIYE15X': '999', '0G7J2vfD': '0', 'dX0SkK3j': '300', 'pJ56sAEo': 'keep.cpk'}]
            out_keep = wrapped(
                {'1IfDqR4n': existing},
                reply_id='jnw49dUq',
                mid='1182003',
            )
            self.assertEqual(out_keep['1IfDqR4n'], existing)

            out_other = wrapped({'1IfDqR4n': []}, reply_id='otherReq', mid='1182003')
            self.assertEqual(out_other['1IfDqR4n'], [])

            # Placeholder [mission] (no pJ56sAEo) in 1IfDqR4n on 1910800/11315101 is replaced
            out_placeholder = wrapped(
                {'1IfDqR4n': [{'qo3PECw6': '1910800', 'G4L0YIB2': 'x'}]},
                reply_id='jnw49dUq',
                mid='1910800',
            )
            self.assertIn('182010801.cpk', [r['pJ56sAEo'] for r in out_placeholder['1IfDqR4n']])

            # Story-only mission 51550101 upgrades existing 1IfDqR4n so reversed scenes are fixed
            out_story = wrapped(
                {'1IfDqR4n': [{'6uIYE15X': '51550101', '0G7J2vfD': '0', 'dX0SkK3j': '300', 'pJ56sAEo': '725010105.cpk'}]},
                reply_id='jnw49dUq',
                mid='51550101',
            )
            p0_scenes = [r['pJ56sAEo'] for r in _by_progress(out_story['1IfDqR4n'])['0'] if r['dX0SkK3j'] == '300']
            self.assertEqual(p0_scenes, ['725010101.cpk'])
        finally:
            cs.reply_pipeline = orig

    def test_cutscene_explorations_1910800_and_11315101(self):
        rows_191, is_story = jp_compat._mission_multi_scene_resources('1910800')
        self.assertFalse(is_story)
        all_191_files = [r['pJ56sAEo'] for r in rows_191]
        self.assertNotIn('182010700.cpk', all_191_files)
        g_191 = _by_progress(rows_191)
        self.assertEqual(sorted(g_191.keys()), ['0', '1', '2', '3', '4', '5'])
        expected_191 = [
            ('182010800.cpk', '182010801.cpk'),
            ('182010810.cpk', '182010802.cpk'),
            ('182010820.cpk', '182010803.cpk'),
            ('182010830.cpk', '182010804.cpk'),
            ('182010800.cpk', '182010805.cpk'),
        ]
        for idx, (mp, sc) in enumerate(expected_191):
            files = [r['pJ56sAEo'] for r in g_191[str(idx)]]
            self.assertEqual([r['pJ56sAEo'] for r in g_191[str(idx)] if r['dX0SkK3j'] == '200'], [mp])
            self.assertEqual([r['pJ56sAEo'] for r in g_191[str(idx)] if r['dX0SkK3j'] == '300'], [sc])
            self.assertIn(mp, files)
            self.assertIn(sc, files)
        self.assertEqual(
            [r['pJ56sAEo'] for r in g_191['5']],
            [r['pJ56sAEo'] for r in g_191['0']],
        )

        rows_113, _ = jp_compat._mission_multi_scene_resources('11315101')
        g_113 = _by_progress(rows_113)
        self.assertEqual(sorted(g_113.keys()), ['0', '1', '2'])
        self.assertIn('550330100.cpk', [r['pJ56sAEo'] for r in g_113['0']])
        self.assertIn('55033010101.cpk', [r['pJ56sAEo'] for r in g_113['0']])
        self.assertIn('131010900.cpk', [r['pJ56sAEo'] for r in g_113['1']])
        self.assertIn('55033010102.cpk', [r['pJ56sAEo'] for r in g_113['1']])
        self.assertEqual(
            [r['pJ56sAEo'] for r in g_113['2']],
            [r['pJ56sAEo'] for r in g_113['0']],
        )

    def test_story_event_multi_map_overrides_all_5_sets(self):
        cases = [
            (
                ('4030458', '7330808', '52900808'),
                [
                    ('111010200.cpk', '733080801.cpk'),
                    ('151010300.cpk', '733080802.cpk'),
                    ('131010900.cpk', '733080803.cpk'),
                    ('121020200.cpk', '733080804.cpk'),
                    ('122010100.cpk', '733080805.cpk'),
                ],
            ),
            (
                ('4030470', '7331006', '52901006'),
                [
                    ('111010200.cpk', '733100101.cpk'),
                    ('111010100.cpk', '733100102.cpk'),
                ],
            ),
            (
                ('7250101', '51550101'),
                [
                    ('142010300.cpk', '725010101.cpk'),
                    ('112010600.cpk', '725010102.cpk'),
                    ('121020200.cpk', '725010103.cpk'),
                    ('131020100.cpk', '725010104.cpk'),
                    ('142020200.cpk', '725010105.cpk'),
                ],
            ),
            (
                ('7460808', '52400808'),
                [
                    ('112010600.cpk', '746080801.cpk'),
                    ('111020200.cpk', '746080802.cpk'),
                ],
            ),
            (
                ('7600201', '52600201'),
                [
                    ('760010100.cpk', '760020101.cpk'),
                    ('151010500.cpk', '760020102.cpk'),
                ],
            ),
        ]
        for mids, expected in cases:
            for mid in mids:
                rows, is_story = jp_compat._mission_multi_scene_resources(mid)
                self.assertTrue(is_story, mid)
                g = _by_progress(rows)
                self.assertEqual(len(g), len(expected) + 1, mid)
                for idx, (mp, sc) in enumerate(expected):
                    self.assertEqual(
                        [r['pJ56sAEo'] for r in g[str(idx)] if r['dX0SkK3j'] == '200'],
                        [mp],
                        f'{mid} progress {idx} map',
                    )
                    self.assertEqual(
                        [r['pJ56sAEo'] for r in g[str(idx)] if r['dX0SkK3j'] == '300'],
                        [sc],
                        f'{mid} progress {idx} scene',
                    )

    def test_combat_ext_missions_and_free_roam_untouched(self):
        for mid, m0, s0, m1, s1 in [
            ('11520901', '550513200.cpk', '550513201.cpk', '550210500.cpk', '550210505.cpk'),
            ('11520902', '550513200.cpk', '550513202.cpk', '550520500.cpk', '550520507.cpk'),
            ('12310702', '551210700.cpk', '551210704.cpk', '551211400.cpk', '551211401.cpk'),
            ('12310703', '551210700.cpk', '551210705.cpk', '551211400.cpk', '551211402.cpk'),
        ]:
            rows, is_story = jp_compat._mission_multi_scene_resources(mid)
            self.assertFalse(is_story)
            g = _by_progress(rows)
            self.assertEqual(sorted(g.keys()), ['0', '1', '2'])
            self.assertIn(m0, [r['pJ56sAEo'] for r in g['0']])
            self.assertIn(s0, [r['pJ56sAEo'] for r in g['0']])
            self.assertIn(m1, [r['pJ56sAEo'] for r in g['1']])
            self.assertIn(s1, [r['pJ56sAEo'] for r in g['1']])

        # Free-roam explorations and mapless ext rows must NOT be restricted
        for mid in ('11720101', '1420303', '1910805'):
            self.assertEqual(jp_compat._mission_multi_scene_resources(mid), ([], False), mid)

    def test_dragon_king_8_zone_cyclic_resources(self):
        mids = ('1920101', '1920201', '1920301', '1920401', '1920501', '1920601', '1920701', '1920801')
        checked = 0
        for mid in mids:
            rows, is_story = jp_compat._mission_multi_scene_resources(mid)
            self.assertFalse(is_story, mid)
            g = _by_progress(rows)
            self.assertEqual(sorted(g.keys()), [str(i) for i in range(8)], mid)
            start = int(mid[4]) - 1
            for progress in range(8):
                zone = ((start + progress) % 8) + 1
                grp = g[str(progress)]
                maps = [r['pJ56sAEo'] for r in grp if r['dX0SkK3j'] == '200']
                scenes = [r['pJ56sAEo'] for r in grp if r['dX0SkK3j'] == '300']
                common = [r['pJ56sAEo'] for r in grp if r['dX0SkK3j'] not in ('200', '300')]
                self.assertEqual(maps, [f'183010{zone}00.cpk'], f'{mid} p={progress} map')
                expected_scenes = (
                    ['18301080101.cpk', '183030101.cpk'] if zone == 8 else [f'183010{zone}0101.cpk']
                )
                self.assertEqual(scenes, expected_scenes, f'{mid} p={progress} scenes')
                self.assertTrue(len(common) >= 10, f'{mid} p={progress} shared sounds missing')
                checked += 1
        self.assertEqual(checked, 64)

    def test_reversed_story_missions_and_gqr0_missions(self):
        for mid, expected_s0 in [('51550101', '725010101.cpk'), ('52900808', '733080801.cpk')]:
            rows, is_story = jp_compat._mission_multi_scene_resources(mid)
            self.assertTrue(is_story)
            g = _by_progress(rows)
            self.assertEqual(
                [r['pJ56sAEo'] for r in g['0'] if r['dX0SkK3j'] == '300'],
                [expected_s0],
            )

        for mid in ('6000504', '6001507', '6026001', '6029026', '6030001', '6031015', '6034012', '6056018'):
            rows, is_story = jp_compat._mission_multi_scene_resources(mid)
            self.assertFalse(is_story)
            self.assertTrue(len(rows) >= 4, mid)

    def test_clear_suspend_files_clears_playing_map_event_android_and_ios(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = pathlib.Path(tmp)
            state_dir = root / 'files' / 'exvius' / 'state'
            state_dir.mkdir(parents=True)

            # Android shared_prefs/gamedata.xml (SaveUtils::saveUserDefaults prefixes keys with "key")
            prefs_dir = root / 'shared_prefs'
            prefs_dir.mkdir(parents=True)
            xml_path = prefs_dir / 'gamedata.xml'
            xml_path.write_text(
                '<?xml version="1.0" encoding="utf-8"?>\n'
                '<map>\n'
                '    <string name="keyplaying_map_event">1182003</string>\n'
                '    <string name="playing_map_event">1182003</string>\n'
                '    <string name="other">keep</string>\n'
                '</map>\n',
                encoding='utf-8',
            )

            # iOS Library/Preferences/com.exvius.offline.jpkr.plist (binary plist)
            ios_prefs_dir = root / 'Library' / 'Preferences'
            ios_prefs_dir.mkdir(parents=True)
            plist_path = ios_prefs_dir / 'com.exvius.offline.jpkr.plist'
            plist_path.write_bytes(
                plistlib.dumps(
                    {
                        'keyplaying_map_event': '1182003',
                        'playing_map_event': '1182003',
                        'other': 'keep',
                    },
                    fmt=plistlib.FMT_BINARY,
                )
            )

            # Also a SuspendTown file
            suspend_town = state_dir.parent / 'SuspendTown'
            suspend_town.write_text('x', encoding='utf-8')

            removed = jp_accounts._clear_suspend_files(state_dir)
            self.assertEqual(removed, 5)
            self.assertFalse(suspend_town.exists())
            xml_after = xml_path.read_text(encoding='utf-8')
            self.assertIn('<string name="keyplaying_map_event"></string>', xml_after)
            self.assertIn('<string name="playing_map_event"></string>', xml_after)
            self.assertIn('<string name="other">keep</string>', xml_after)
            raw_plist = plist_path.read_bytes()
            self.assertTrue(raw_plist.startswith(b'bplist'))
            pdata = plistlib.loads(raw_plist)
            self.assertEqual(pdata['keyplaying_map_event'], '')
            self.assertEqual(pdata['playing_map_event'], '')
            self.assertEqual(pdata['other'], 'keep')

            # Second call is a no-op
            self.assertEqual(jp_accounts._clear_suspend_files(state_dir), 0)


if __name__ == '__main__':
    unittest.main(verbosity=2)
