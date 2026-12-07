"""Unit tests for build/engine_overlay/jp_battle_source.py.

Verifies JP-index priority over Global wiki reconstructions (`event_encounters.json`)
and Global bindings (`event_battles.json`), preservation of `authored` (`responses.json`)
bundles, and fallback/guard behaviour.

Usage:
    python -I -X utf8 -m unittest build/engine_overlay/tests/test_jp_battle_source.py -v
"""
from __future__ import annotations

import json
import os
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
ENGINE = Path(os.environ.get('EXVIUS_ENGINE_SERVER')
              or (ROOT.parent / 'ffbe_offline_modfix/upstream/source/server'))
JP_MST = ROOT / 'build/out/jp_offline/engine/static/mst_decoded'

if not (ENGINE / 'battle_content.py').is_file():
    raise SystemExit('engine server source not found: ' + str(ENGINE))
if not (JP_MST / 'F_MISSION_MST.ndjson').is_file():
    raise SystemExit('JP mst_decoded not found: ' + str(JP_MST))

os.environ.setdefault('EXVIUS_MST_DIR', str(JP_MST))
sys.path.insert(0, str(ENGINE))
sys.path.insert(0, str(ROOT / 'build/engine_overlay'))

import battle_content as bc  # noqa: E402
import data_paths as dp  # noqa: E402
import jp_battle_source as jbs  # noqa: E402
import player_state as ps  # noqa: E402

# Ensure player_state reads JP F_MISSION_MST.ndjson even if data_paths was imported earlier.
dp.MST_DIR = str(JP_MST)
ps.MST_DIR = str(JP_MST)

jbs.install()


class JpBattleSourceTests(unittest.TestCase):
    def setUp(self):
        jbs._jp_cache.clear()

    def test_global_wiki_reconstruction_not_intercepting_jp(self):
        cases = [
            ('7210101', {'405061000'}),   # 創造神の試練 (was AI=5)
            ('7820101', {'406141004'}),   # ジエ・リヴォース討伐・獄級 (was AI=1)
            ('8440101', {'506021004'}),   # 強敵：エンゲルス (was AI=1)
            ('7930101', {'304172000'}),   # 地獄の帝王エスターク討伐 (was AI=103)
        ]
        for mid, expected_ais in cases:
            with self.subTest(mission=mid):
                origin: dict = {}
                bundle = bc.assemble(mid, origin=origin)
                self.assertIsNotNone(bundle)
                self.assertEqual(origin.get('where'), 'index-jp')
                parts = bundle.get('bV34YIJQ') or []
                self.assertTrue(parts)
                part_ids = {str(p.get('xqartN26')) for p in parts}
                self.assertFalse(any(pid.startswith('1800000') for pid in part_ids),
                                 f'{mid} leaked synthetic Global wiki part: {part_ids}')
                ais = {str(p.get('8a6gAwN9')) for p in parts}
                self.assertEqual(ais, expected_ais)

    def test_dark_visions_uses_jp_original_not_wiki(self):
        origin: dict = {}
        bundle = bc.assemble('9250101', origin=origin)
        self.assertIsNotNone(bundle)
        self.assertEqual(origin.get('where'), 'index-jp')
        part_ids = {str(p.get('xqartN26')) for p in bundle.get('bV34YIJQ') or []}
        self.assertFalse(any(pid.startswith('1800000') for pid in part_ids))

    def test_event_battles_truncation_and_skillset_overrides_resolved(self):
        # 十二武具 진전: JP 2 phases (EventSource truncated to 1)
        origin: dict = {}
        b_sheratan = bc.assemble('8980102', origin=origin)
        self.assertEqual(origin.get('where'), 'index-jp')
        self.assertEqual(len(b_sheratan['an6TB4WS']), 2)

        # 裏十二武具: JP 5 phases (EventSource truncated to 1)
        origin = {}
        b_ura = bc.assemble('8980301', origin=origin)
        self.assertEqual(origin.get('where'), 'index-jp')
        self.assertEqual(len(b_ura['an6TB4WS']), 5)

        # 煉獄降臨 〜劫火の加護〜: native_battle_support dropped skill 222995
        origin = {}
        b_rengoku = bc.assemble('11000101', origin=origin)
        self.assertEqual(origin.get('where'), 'index-jp')
        sids = {str(s.get('6E5u1xrs')) for s in b_rengoku['Wp39QX52']}
        self.assertIn('222995', sids)
        self.assertEqual(len(b_rengoku['Wp39QX52']), 42)

        # 다크 비전즈 9600101: EventSource duplicated 1 combat wave to 2
        origin = {}
        b_dv = bc.assemble('9600101', origin=origin)
        self.assertEqual(origin.get('where'), 'index-jp')
        self.assertEqual(len(b_dv['an6TB4WS']), 1)

    def test_authored_area899_preserved(self):
        origin: dict = {}
        b_bahamut = bc.assemble('8960101', origin=origin)
        self.assertEqual(origin.get('where'), 'authored')
        self.assertIn('BJ6A0KTt', b_bahamut)
        self.assertIn('7KCkJd1E', b_bahamut)

        origin = {}
        b_gilg = bc.assemble('8991106', origin=origin)
        self.assertEqual(origin.get('where'), 'authored')
        self.assertEqual(str(b_gilg['bV34YIJQ'][0].get('8a6gAwN9')), '405051000')

    def test_cache_isolation_and_origin(self):
        origin1: dict = {}
        b1 = bc.assemble('8980102', origin=origin1)
        self.assertEqual(origin1.get('where'), 'index-jp')
        b1['bV34YIJQ'][0]['G4L0YIB2'] = 'MUTATED'

        origin2: dict = {}
        b2 = bc.assemble('8980102', origin=origin2)
        self.assertEqual(origin2.get('where'), 'index-jp')
        self.assertNotEqual(b2['bV34YIJQ'][0]['G4L0YIB2'], 'MUTATED')

    def test_gl_only_fallback_and_off_mode_and_field_guard(self):
        # GL-only mission in event_encounters.json falls back to upstream
        origin: dict = {}
        b_gl = bc.assemble('90000101', origin=origin)
        self.assertIsNotNone(b_gl)
        self.assertEqual(origin.get('where'), 'global-reconstruction')

        # mode='off' returns None for non-authored missions
        self.assertIsNone(bc.assemble('8980102', mode='off'))

        # field_mission_bundle returns {} on missing monster row (e.g. 7640101)
        res = bc.field_mission_bundle({'LhVz6aD2': []}, {'qo3PECw6': '7640101'})
        self.assertEqual(res, {})

    def test_jp_break_status_merged_and_safe(self):
        # Restored break missions emit non-zero e56NZY42, BJ6A0KTt, and 16-entry 7KCkJd1E
        for mid in ('31520101', '31520102', '31880101', '62430101', '51520101', '32280101'):
            with self.subTest(restored_break=mid):
                origin: dict = {}
                b = bc.assemble(mid, origin=origin)
                self.assertIsNotNone(b)
                self.assertEqual(origin.get('where'), 'index-jp')
                self.assertTrue(any(str(p.get('e56NZY42') or '0') != '0' for p in b['bV34YIJQ']))
                self.assertTrue(b.get('BJ6A0KTt'))
                ext_rows = b.get('7KCkJd1E') or []
                self.assertTrue(ext_rows)
                for ext in ext_rows:
                    self.assertEqual(len(ext['RHe5r72C'].split(',')), 16)
                    self.assertEqual(len(ext['EwZ40mt3'].split(',')), 16)
                    if str(ext.get('zW97Bico')) == '2':
                        self.assertNotEqual(str(ext.get('8HnQR9Wx')), '0')

        # Unparsed 5 parts stay safely disabled (e56NZY42 == '0', no break tables)
        for mid in ('31290101', '31600101'):
            with self.subTest(unparsed_break=mid):
                b = bc.assemble(mid)
                self.assertIsNotNone(b)
                self.assertTrue(all(str(p.get('e56NZY42') or '0') == '0' for p in b['bV34YIJQ']))
                self.assertNotIn('BJ6A0KTt', b)
                self.assertNotIn('7KCkJd1E', b)

    def test_part_ai_fixes_applied_and_no_spam(self):
        jp_ai_ids = set()
        with open(JP_MST / 'F_AI_MST.ndjson', encoding='utf-8') as fh:
            for line in fh:
                if line.strip():
                    jp_ai_ids.add(str(json.loads(line)['8a6gAwN9']))

        fixes_doc = json.loads((ROOT / 'build/engine_overlay/jp_part_ai_fixes.json').read_text(encoding='utf-8'))
        for pid, spec in fixes_doc['parts'].items():
            self.assertIn(spec['8a6gAwN9'], jp_ai_ids, f'{pid} has invalid AiID {spec["8a6gAwN9"]}')

        # Missing-AI JP missions now have valid JP F_AI_MST IDs
        for mid in ('7180105', '30190102'):
            with self.subTest(missing_ai_mission=mid):
                b = bc.assemble(mid)
                self.assertIsNotNone(b)
                for p in b['bV34YIJQ']:
                    self.assertIn(str(p.get('8a6gAwN9')), jp_ai_ids)

        # Ordered-slot supplemented bosses get template AI + proper 4Y2DGP7m
        b_daf = bc.assemble('9840102')
        p_daf = next(p for p in b_daf['bV34YIJQ'] if p['xqartN26'] == '303221001')
        self.assertEqual(p_daf['8a6gAwN9'], '112')
        self.assertEqual(p_daf['4Y2DGP7m'], '18,18')

        b_han = bc.assemble('45720101')
        p_han = next(p for p in b_han['bV34YIJQ'] if p['xqartN26'] == '306601000')
        self.assertEqual(p_han['8a6gAwN9'], '116')
        self.assertEqual(p_han['4Y2DGP7m'], '20,20')

        b_sat = bc.assemble('46820101')
        p_sat = next(p for p in b_sat['bV34YIJQ'] if p['xqartN26'] == '304541000')
        self.assertEqual(p_sat['8a6gAwN9'], '134')
        self.assertEqual(p_sat['4Y2DGP7m'], '50,50')

        # Non-ordered spam bug capped (201401000 ハウンド: 25,25 -> 1,1)
        b_hnd = bc.assemble('30320103')
        p_hnd = next(p for p in b_hnd['bV34YIJQ'] if p['xqartN26'] == '201401000')
        self.assertEqual(p_hnd['4Y2DGP7m'], '1,1')

    def test_cow_boss_hidden_immunities_and_non_cow_isolation(self):
        # CoW boss parts enforce Charm/Stop/Berserk >= 100 (Rcqa1Zt7[4..6]) while preserving 0..3
        # break resists, and union '1' (Death) + '2' (Gravity) into zPu2iUK8 while preserving '7' etc.
        sample = {
            '1IfDqR4n': [{'uv60hgDW': '9529'}],
            'bV34YIJQ': [
                {
                    'fh31sk7B': '100000000',
                    'Pn5w9dfh': '5000',
                    'T8xMDAZ4': '5000',
                    '9NBV1XCS': '1000',
                    '84FJM3PD': '1000',
                    'Rcqa1Zt7': '100,0,50,0,0,50,150',
                    'zPu2iUK8': '7',
                },
                {
                    'fh31sk7B': '100000000',
                    'Pn5w9dfh': '5000',
                    'T8xMDAZ4': '5000',
                    '9NBV1XCS': '1000',
                    '84FJM3PD': '1000',
                    'Rcqa1Zt7': '0,0,0,0,0,0,0',
                    'zPu2iUK8': '',
                },
                {
                    'fh31sk7B': '100000000',
                    'Pn5w9dfh': '5000',
                    'T8xMDAZ4': '5000',
                    '9NBV1XCS': '1000',
                    '84FJM3PD': '1000',
                    'Rcqa1Zt7': '0,100,0,100',
                    'zPu2iUK8': '2',
                },
            ],
        }
        scaled = jbs.apply_cow_tier_scaling(sample, {'minimum': 80}, orig_mid='95290105', new_mid='95290105')
        p0, p1, p2 = scaled['bV34YIJQ']
        self.assertEqual(p0['Rcqa1Zt7'], '100,0,50,0,100,100,150')
        self.assertEqual(p0['zPu2iUK8'], '1,2,7')
        self.assertEqual(p1['Rcqa1Zt7'], '0,0,0,0,100,100,100')
        self.assertEqual(p1['zPu2iUK8'], '1,2')
        self.assertEqual(p2['Rcqa1Zt7'], '0,100,0,100,100,100,100')
        self.assertEqual(p2['zPu2iUK8'], '1,2')

        # Real CoW S35 mission assembled end-to-end carries the enforced hidden immunities
        b_cow = bc.assemble('95290105')
        self.assertIsNotNone(b_cow)
        self.assertTrue(b_cow.get('bV34YIJQ'))
        for part in b_cow['bV34YIJQ']:
            rcq = [int(x) for x in str(part.get('Rcqa1Zt7') or '').split(',')]
            self.assertGreaterEqual(len(rcq), 7)
            self.assertGreaterEqual(rcq[4], 100)
            self.assertGreaterEqual(rcq[5], 100)
            self.assertGreaterEqual(rcq[6], 100)
            zpu_set = {tok.strip() for tok in str(part.get('zPu2iUK8') or '').split(',') if tok.strip()}
            self.assertTrue({'1', '2'}.issubset(zpu_set))

        # Non-CoW GL event mission (no clash_scale / not in CoW meta) must NOT be mutated
        non_cow = {
            '1IfDqR4n': [{'uv60hgDW': '9000'}],
            'bV34YIJQ': [{'fh31sk7B': '50000', 'Rcqa1Zt7': '0,0,0,0,0,0,0', 'zPu2iUK8': ''}],
        }
        untouched = jbs.apply_cow_tier_scaling(non_cow, None, orig_mid='90000101', new_mid='90000101')
        self.assertEqual(untouched['bV34YIJQ'][0]['Rcqa1Zt7'], '0,0,0,0,0,0,0')
        self.assertEqual(untouched['bV34YIJQ'][0]['zPu2iUK8'], '')


if __name__ == '__main__':
    unittest.main()
