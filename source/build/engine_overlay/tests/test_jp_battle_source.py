from __future__ import annotations

import copy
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

dp.MST_DIR = str(JP_MST)
ps.MST_DIR = str(JP_MST)

jbs.install()


class JpBattleSourceTests(unittest.TestCase):
    def setUp(self):
        jbs._jp_cache.clear()

    def test_global_wiki_reconstruction_not_intercepting_jp(self):
        cases = [
            ('7210101', {'405061000'}),
            ('7820101', {'406141004'}),
            ('8440101', {'506021004'}),
            ('7930101', {'304172000'}),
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
        origin: dict = {}
        b_sheratan = bc.assemble('8980102', origin=origin)
        self.assertEqual(origin.get('where'), 'index-jp')
        self.assertEqual(len(b_sheratan['an6TB4WS']), 2)

        origin = {}
        b_ura = bc.assemble('8980301', origin=origin)
        self.assertEqual(origin.get('where'), 'index-jp')
        self.assertEqual(len(b_ura['an6TB4WS']), 5)

        origin = {}
        b_rengoku = bc.assemble('11000101', origin=origin)
        self.assertEqual(origin.get('where'), 'index-jp')
        sids = {str(s.get('6E5u1xrs')) for s in b_rengoku['Wp39QX52']}
        self.assertIn('222995', sids)
        self.assertEqual(len(b_rengoku['Wp39QX52']), 42)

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
        origin: dict = {}
        b_gl = bc.assemble('90000101', origin=origin)
        self.assertIsNotNone(b_gl)
        self.assertEqual(origin.get('where'), 'global-reconstruction')

        self.assertIsNone(bc.assemble('8980102', mode='off'))

        res = bc.field_mission_bundle({'LhVz6aD2': []}, {'qo3PECw6': '7640101'})
        # 7640101 is repaired by jp_glance_castle when jp_compat.install() runs (for example
        # in an earlier test module of the same pytest process); without the repair the
        # derivation guard drops the broken bundle to {}.
        glance = sys.modules.get('jp_glance_castle')
        if glance is not None and getattr(glance, '_installed', False):
            self.assertEqual(str(res['1IfDqR4n'][0]['qo3PECw6']), '7640101')
            self.assertTrue(res.get('bV34YIJQ'))
        else:
            self.assertEqual(res, {})

    def test_jp_break_status_merged_and_safe(self):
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

        for mid in ('7180105', '30190102'):
            with self.subTest(missing_ai_mission=mid):
                b = bc.assemble(mid)
                self.assertIsNotNone(b)
                for p in b['bV34YIJQ']:
                    self.assertIn(str(p.get('8a6gAwN9')), jp_ai_ids)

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

        b_hnd = bc.assemble('30320103')
        p_hnd = next(p for p in b_hnd['bV34YIJQ'] if p['xqartN26'] == '201401000')
        self.assertEqual(p_hnd['4Y2DGP7m'], '1,1')

    def test_cow_boss_hidden_immunities_and_non_cow_isolation(self):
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

        non_cow = {
            '1IfDqR4n': [{'uv60hgDW': '9000'}],
            'bV34YIJQ': [{'fh31sk7B': '50000', 'Rcqa1Zt7': '0,0,0,0,0,0,0', 'zPu2iUK8': ''}],
        }
        untouched = jbs.apply_cow_tier_scaling(non_cow, None, orig_mid='90000101', new_mid='90000101')
        self.assertEqual(untouched['bV34YIJQ'][0]['Rcqa1Zt7'], '0,0,0,0,0,0,0')
        self.assertEqual(untouched['bV34YIJQ'][0]['zPu2iUK8'], '')

    def test_cow_boss_effect_rect_fix_s01_and_jp_isolation(self):
        # S01 Morgana (900000017/900000018), missions 98000018-98000022: full CGG bbox 248x248
        # @ raw 5:28:248:248 -> tight body-centered 136x144 => 7KYufEd5 "61:80:136:144".
        # Effective in-battle boss pos = (156,357) (raw event_encounters MxLFKZ13 "170,310"
        # is rewritten to "156,357" by jp_equip_grow._cow_pos_reply_pipeline):
        #   effectRect = (156 + 61 - 248/2, 357 + 80 - 248, 136, 144) = (93,189,136,144),
        #   center (161,261), proc=4 scatter y=189..333 (>= 175, never touches morale HUD y<=170).
        #   OverHeadPos w04FtZqB: rect_y 189 < 194 -> over_y = 196 - 189 = 7 => "0:7",
        #   getStateIconPoint().y = 189 + 7 = 196 >= 190.
        for mid in ('98000018', '98000019', '98000020', '98000021', '98000022'):
            with self.subTest(s01_mission=mid):
                bundle = bc.assemble(mid)
                self.assertIsNotNone(bundle)
                self.assertEqual(bc.assemble(mid)['wbet57nF'][0]['V9j8wJcC'],
                                 '900000017' if mid in ('98000018', '98000019', '98000020')
                                 else '900000018')
                parts = bundle.get('bV34YIJQ') or []
                self.assertTrue(parts)
                for part in parts:
                    self.assertEqual(part.get('7KYufEd5'), '61:80:136:144')
                    self.assertEqual(part.get('w04FtZqB'), '0:7')
                    tx, ty, tw, th = (int(v) for v in part['7KYufEd5'].split(':'))
                    raw_w = raw_h = 248
                    pos_x, pos_y = 156, 357
                    rect_x = pos_x + tx - raw_w // 2
                    rect_y = pos_y + ty - raw_h
                    self.assertEqual((rect_x, rect_y, tw, th), (93, 189, 136, 144))
                    self.assertEqual((rect_x + tw // 2, rect_y + th // 2), (161, 261))
                    # proc=4 scatter spans the rect: top >= 175, bottom 333 above HUD.
                    scatter_top = rect_y
                    scatter_bottom = rect_y + th
                    self.assertGreaterEqual(scatter_top, 175)
                    self.assertEqual((scatter_top, scatter_bottom), (189, 333))
                    self.assertLessEqual(rect_y + th // 2 + th // 2, 385)
                    over_x, over_y = (int(v) for v in part['w04FtZqB'].split(':'))
                    self.assertGreaterEqual(rect_y + over_y, 194)
                    self.assertGreaterEqual(rect_y + over_y, 190)
                    self.assertEqual(rect_y + over_y, 196)

        # Representative CoW bosses: tight 136x144 body rects + OverHeadPos lift (or untouched if safe).
        reps = (
            # mission, sprite, tight 7KYufEd5, w04FtZqB, raw_w, raw_h, rect_y
            # huge-body bosses (<180) get ty pushed down so effectRect.y >= 180 (floor 184).
            ('71010101', '900000025', '119:199:136:144', '0:12', 372, 372, 184),
            ('71010105', '900000026', '119:199:136:144', '0:12', 372, 372, 184),
            ('71020101', '900000031', '47:81:136:144', '0:14', 232, 256, 182),
            ('95020101', '900000054', '57:72:136:144', '0:12', 254, 245, 184),
            # raw_h 146 -> th 144, rect_y 223 already >= 194: OverHeadPos left untouched.
            ('95010101', '900000056', '26:12:136:144', '0:0', 193, 146, 223),
            ('95060101', '900000070', '58:74:136:144', '0:15', 250, 250, 181),
            ('95220101', '900000119', '-5:42:135:144', '0:15', 135, 218, 181),
        )
        for mid, sprite, want_rect, want_over, raw_w, raw_h, want_rect_y in reps:
            with self.subTest(cow_rep=mid, sprite=sprite):
                bundle = bc.assemble(mid)
                self.assertIsNotNone(bundle)
                self.assertEqual(bundle['wbet57nF'][0]['V9j8wJcC'], sprite)
                part = bundle['bV34YIJQ'][0]
                self.assertEqual(part.get('7KYufEd5'), want_rect)
                self.assertEqual(part.get('w04FtZqB'), want_over)
                tx, ty, tw, th = (int(v) for v in want_rect.split(':'))
                self.assertLessEqual(tw, 136)
                self.assertLessEqual(th, 144)
                rect_y = 357 + ty - raw_h
                self.assertEqual(rect_y, want_rect_y)
                _, over_y = (int(v) for v in want_over.split(':'))
                self.assertGreaterEqual(rect_y + over_y, 194)
                # No lowering: a boss already at/above 194 keeps its original OverHeadPos.
                if sprite == '900000056':
                    self.assertEqual(want_over, '0:0')
                    self.assertGreaterEqual(rect_y, 194)

        # Large CoW bosses (900000025 raw 372x372, 900000135 raw 256x472 at pos_y=357):
        # ty is shifted down so effectRect.y >= 180 and iconY = rect_y + over_y >= 194.
        for sprite, raw_spec, want_ty in (
            ('900000025', '1:28:372:372', 199),
            ('900000135', '2:1:256:472', 299),
        ):
            with self.subTest(large_boss=sprite):
                large = {
                    '1IfDqR4n': [{'uv60hgDW': '9529'}],
                    'wbet57nF': [{'xqartN26': '900011099', 'V9j8wJcC': sprite}],
                    'bV34YIJQ': [{'xqartN26': '900011099', 'fh31sk7B': '800000000',
                                  'w04FtZqB': '0:0', '7KYufEd5': '0:0:64:64'}],
                    'Bi6hVv34': [{'xqartN26': '900011099', 'MxLFKZ13': '156,357'}],
                }
                out = jbs.apply_cow_tier_scaling(large, {'minimum': 80},
                                                 orig_mid='95290101', new_mid='95290115')
                part = out['bV34YIJQ'][0]
                tx, ty, tw, th = (int(v) for v in part['7KYufEd5'].split(':'))
                raw_w, raw_h = (int(v) for v in raw_spec.split(':')[2:])
                self.assertEqual(ty, want_ty)
                rect_y = 357 + ty - raw_h
                self.assertGreaterEqual(rect_y, 180)
                _, over_y = (int(v) for v in part['w04FtZqB'].split(':'))
                self.assertGreaterEqual(rect_y + over_y, 194)
                self.assertEqual(rect_y + over_y, 196)
                self.assertLessEqual(rect_y + th, 385)

        # OverHeadPos preserves the existing over_x when lifting, and explicit safe positions are not lowered.
        sample = {
            '1IfDqR4n': [{'uv60hgDW': '9000'}],
            'wbet57nF': [{'xqartN26': '900011024', 'V9j8wJcC': '900000017'}],
            'bV34YIJQ': [{'xqartN26': '900011024', 'fh31sk7B': '100000',
                           'w04FtZqB': '3:0', '7KYufEd5': '27:0:128:162'}],
            'Bi6hVv34': [{'xqartN26': '900011024', 'MxLFKZ13': '170,310'}],
        }
        lifted = jbs.apply_cow_tier_scaling(sample, {'minimum': 80},
                                            orig_mid='71000101', new_mid='98000018')
        self.assertEqual(lifted['bV34YIJQ'][0]['7KYufEd5'], '61:80:136:144')
        self.assertEqual(lifted['bV34YIJQ'][0]['w04FtZqB'], '3:7')

        safe = copy.deepcopy(sample)
        safe['Bi6hVv34'][0]['MxLFKZ13'] = '156,420'  # rect_y = 420 + 80 - 248 = 252 >= 194
        safe_part = safe['bV34YIJQ'][0]
        safe_part['w04FtZqB'] = '3:10'
        safe_out = jbs.apply_cow_tier_scaling(safe, {'minimum': 80},
                                               orig_mid='71000101', new_mid='98000018')
        self.assertEqual(safe_out['bV34YIJQ'][0]['w04FtZqB'], '3:10')

        # Ordinary JP missions remain untouched (no CoW rect override, no OverHeadPos lift).
        for mid, want in (('8980102', '109:521:275:325'), ('30320101', '49:75:107:113'),
                          ('9250101', '71:261:284:320')):
            with self.subTest(jp_mission=mid):
                bundle = bc.assemble(mid)
                self.assertIsNotNone(bundle)
                self.assertEqual(bundle['bV34YIJQ'][0].get('7KYufEd5'), want)
        for mid, want_rect, want_over in (
            ('8980102', '109:521:275:325', '91:24'),
            ('30320101', '49:75:107:113', '0:0'),
            ('9250101', '71:261:284:320', '10:7'),
        ):
            with self.subTest(jp_overhead=mid):
                bundle = bc.assemble(mid)
                self.assertEqual(bundle['bV34YIJQ'][0].get('7KYufEd5'), want_rect)
                self.assertEqual(bundle['bV34YIJQ'][0].get('w04FtZqB'), want_over)

        # Non-CoW bundle passed through apply_cow_tier_scaling keeps its own rect/OverHeadPos even for a CoW sprite id.
        sample = {
            '1IfDqR4n': [{'uv60hgDW': '9000'}],
            'wbet57nF': [{'xqartN26': '900011024', 'V9j8wJcC': '900000017'}],
            'bV34YIJQ': [{'xqartN26': '900011024', 'fh31sk7B': '100000',
                           '7KYufEd5': '27:0:128:162', 'w04FtZqB': '3:10'}],
            'Bi6hVv34': [{'xqartN26': '900011024', 'MxLFKZ13': '170,310'}],
        }
        untouched = jbs.apply_cow_tier_scaling(sample, None, orig_mid='90000101', new_mid='90000101')
        self.assertEqual(untouched['bV34YIJQ'][0]['7KYufEd5'], '27:0:128:162')
        self.assertEqual(untouched['bV34YIJQ'][0]['w04FtZqB'], '3:10')

    def test_cow_s35_multiwave_bundle_synthesis_and_scaling(self):
        cases = (
            # mid, wave monster IDs, expected cNzS27x6 by monster ID, expected wave HP at tier start level
            ('95290103', ('900011403', '900011424'),
             {'900011403': '1', '900011424': '1'}, 279_840_000),
            ('95290104', ('900011404', '900011425'),
             {'900011404': '0', '900011425': '0'}, 636_000_000),
            ('95290105', ('900011405', '900011406', '900011407'),
             {'900011405': '1', '900011406': '0', '900011407': '1'}, 1_272_000_000),
        )
        for mid, monsters, c_nz, want_hp in cases:
            with self.subTest(mid=mid):
                bundle = bc.assemble(mid)
                self.assertIsNotNone(bundle)
                n = len(monsters)
                phases = bundle.get('an6TB4WS') or []
                spawns = bundle.get('Bi6hVv34') or []
                drops = bundle.get('y35YvQjZ') or []
                self.assertEqual(len(phases), n)
                self.assertEqual(len(spawns), n)
                self.assertEqual(len(drops), n)
                self.assertEqual([str(r.get('6v7y3QcJ')) for r in phases],
                                 [str(i) for i in range(1, n + 1)])
                self.assertTrue(all(str(r.get('gou39JeI')) == '2' for r in phases))
                groups = [str(r.get('2fY1IomW')) for r in phases]
                self.assertEqual(len(set(groups)), n)
                self.assertTrue(all(str(r.get('qo3PECw6')) == mid for r in phases))
                self.assertEqual([str(r.get('2fY1IomW')) for r in spawns], groups)
                self.assertEqual([str(r.get('xqartN26')) for r in spawns], list(monsters))
                self.assertTrue(all(str(r.get('MxLFKZ13')) == '170,310' for r in spawns))
                self.assertEqual([str(r.get('xqartN26')) for r in drops], list(monsters))
                self.assertEqual([str(r.get('6v7y3QcJ')) for r in drops],
                                 [str(i) for i in range(1, n + 1)])
                for ph in phases:
                    gid = str(ph.get('2fY1IomW'))
                    matched = [s for s in spawns if str(s.get('2fY1IomW')) == gid]
                    self.assertEqual(len(matched), 1)
                parts = bundle.get('bV34YIJQ') or []
                self.assertEqual([str(p.get('xqartN26')) for p in parts], list(monsters))
                self.assertEqual({str(p.get('xqartN26')): str(p.get('cNzS27x6'))
                                  for p in parts}, c_nz)
                for part in parts:
                    self.assertEqual(str(part.get('fh31sk7B')), str(want_hp))
                    self.assertEqual(part.get('7KYufEd5'), '62:299:136:144')
                    self.assertEqual(part.get('w04FtZqB'), '0:12')
                self.assertTrue(jbs._passes(bundle, mid))

    def test_preemptive_mission_whitelist_4k8t5dvh(self):
        # S01 served remap (98000018..22) is whitelisted; colliding JP Behemoth IDs (71000101..05) stay '0'.
        for mid in ('98000018', '98000019', '98000020', '98000021', '98000022'):
            with self.subTest(s01_preemptive=mid):
                b = bc.assemble(mid)
                self.assertIsNotNone(b)
                phases = b.get('an6TB4WS') or []
                self.assertTrue(phases)
                self.assertTrue(all(str(r.get('4K8t5dVh')) == '1' for r in phases))

        for mid in ('71000101', '71000102', '71000103', '71000104', '71000105'):
            with self.subTest(jp_behemoth_protected=mid):
                b = bc.assemble(mid)
                self.assertIsNotNone(b)
                phases = b.get('an6TB4WS') or []
                self.assertTrue(phases)
                self.assertTrue(all(str(r.get('4K8t5dVh')) == '0' for r in phases))

        # S04 and S08 are excluded across all tiers.
        for mid in ('71030101', '71030102', '71030103', '71030104', '71030105',
                    '95020101', '95020102', '95020103', '95020104', '95020105'):
            with self.subTest(excluded_cow=mid):
                b = bc.assemble(mid)
                self.assertIsNotNone(b)
                phases = b.get('an6TB4WS') or []
                self.assertTrue(phases)
                self.assertTrue(all(str(r.get('4K8t5dVh')) == '0' for r in phases))

        # Tier boundaries: S10 (T2-T5), S12 (T3-T5), S24 (T5 only); JP 9470101 protected, GL 9960101 preemptive.
        for mid, want in (
            ('95040101', '0'), ('95040102', '1'),
            ('95060102', '0'), ('95060103', '1'),
            ('95180104', '0'), ('95180105', '1'),
            ('9470101', '0'), ('9960101', '1'),
            ('8980102', '0'), ('9250101', '0'),
        ):
            with self.subTest(mission=mid, want=want):
                b = bc.assemble(mid)
                self.assertIsNotNone(b)
                phases = b.get('an6TB4WS') or []
                self.assertTrue(phases)
                self.assertTrue(all(str(r.get('4K8t5dVh')) == want for r in phases))

        # S35 T5 (95290105): all 3 synthesized combat waves must be preemptive.
        b_s35 = bc.assemble('95290105')
        self.assertIsNotNone(b_s35)
        phases_s35 = b_s35.get('an6TB4WS') or []
        self.assertEqual(len(phases_s35), 3)
        self.assertTrue(all(str(r.get('gou39JeI')) == '2' for r in phases_s35))
        self.assertTrue(all(str(r.get('4K8t5dVh')) == '1' for r in phases_s35))


if __name__ == '__main__':
    unittest.main()
