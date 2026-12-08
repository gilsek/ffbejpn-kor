"""Comprehensive unit & integration tests for v0.2.1 Track 4 Engine Overlay features.

Covers:
  1. Vortex 5x5 = 25 native subtabs (960 areas, wire 11..55, contiguous 3sv5cRfH 1..N,
     excluded areas absent, GL art/banners preserved, cached 0xkoNP8U performance & idempotence).
  2. GL battle bundle loading, gl_remap reverse-lookup & ID rewriting, Wp39QX52.Ha9G5sCS
     normalization, and CoW Tier 1~5 dynamic scaling (Lv.15/35/60/80/99).
  3. CoW offline economy (x5 Xenostone, x6 Obnixus, Tier 4 +1 Fractal Orb, Tier 5 +2000 Volt
     & +2 High Celestite Orb, repeatable Tier 1..5 drops, Daily Coins), GL-906 (9000405 -> 1500000005),
     GL-1074 (10660804 -> Corundum Helm materials), Vengeful 963 & 991 unique-unit tracker,
     non-CoW EP/Raid milestones, GL Mission Challenge Evaluator, and 16 Permanent Shops
     (fixed_map / 851000004 collision safety, EX/Daily merge, Corundum materials, purchase flow).
  4. 5-tab Home Quest window (dispType 1..5, 8 Beginner cards incl. 6005 & 9001, 16 Character
     groups = 9 JP + 7 GL, 32 GL groups / 553 rows, '1턴' chain, cond 65, panel 9/9 bonus).
  5. Regression checks for nightly 63fde6be features (5-tab self-companion, Red Star Quartz
     851000004, Gil shop doors/keys, Chamber of Challenges 1x4bG2J8 & Brave drops, Colosseum).

Run:
    python -I -X utf8 build/test_v021_engine_overlay.py -v
"""
from __future__ import annotations

import copy
import json
import os
import pathlib
import site
import sys
import time
import unittest

sys.path.append(site.getusersitepackages())

REPO = pathlib.Path(__file__).resolve().parent.parent
OVERLAY_DIR = REPO / 'build' / 'engine_overlay'
UPSTREAM_SERVER = pathlib.Path(
    os.environ.get('EXVIUS_ENGINE_SERVER')
    or r'C:\Users\USER\Documents\Projects\ffbe_offline_modfix\upstream\source\server'
)
JP_ENGINE = REPO / 'build' / 'out' / 'jp_offline' / 'engine'
JP_MST = JP_ENGINE / 'static' / 'mst_decoded'

os.environ['MST_DIR'] = str(JP_MST)
os.environ['TEXT_DIR'] = str(JP_ENGINE / 'static' / 'text_decoded')
sys.path[:0] = [str(OVERLAY_DIR), str(UPSTREAM_SERVER)]

import battle_content as bc  # noqa: E402
import capture_server as cs  # noqa: E402
import data_paths as dp  # noqa: E402
import exvius_actions as ea  # noqa: E402
import exvius_colosseum as ec  # noqa: E402
import exvius_repeat as er  # noqa: E402
import exvius_shop_catalogue as sc  # noqa: E402
import ffbe_battle as fb  # noqa: E402
import ffbe_player as fp  # noqa: E402
import ffbe_state as fs  # noqa: E402
import jp_battle_source as jbs  # noqa: E402
import jp_compat  # noqa: E402
import jp_event_archive as jea  # noqa: E402
import jp_friends  # noqa: E402
import player_state as ps  # noqa: E402

dp.MST_DIR = str(JP_MST)
ps.MST_DIR = str(JP_MST)
fp.MST_DIR = str(JP_MST)
fp.DATA_ROOT = str(JP_ENGINE)

fs.State.player = ps.PlayerState(ps.default_state(), mode='live')
jp_compat.install(cs)


def _fresh_player(mode: str = 'live') -> ps.PlayerState:
    p = ps.PlayerState(ps.default_state(), mode=mode)
    fs.State.player = p
    fp.State.player = p
    return p


def _clear_req(mid: str, cleared: bool = True) -> str:
    return json.dumps({
        'jQsE54Iz': [{'qo3PECw6': str(mid)}],
        '09HRWXDf': [{'Wdi3MAs2': '0', 'S4U09svH': '0'}],
        '2urzfX6d': [{'69ieJGhD': '1:1001:1' if cleared else ''}],
    })


class TestVortex5x5ArchiveAndCache(unittest.TestCase):
    def test_01_910_areas_25_subtabs_wire_11_to_55_contiguous_order(self):
        doc = jea.document()
        self.assertEqual(doc['version'], 2)
        areas = doc['areas']
        self.assertEqual(len(areas), 910)
        self.assertEqual(len(jea.selected_area_ids()), 910)
        self.assertEqual(len(jea.gl_area_ids()), 112)
        self.assertEqual(sum(1 for a in areas.values() if a['source'] == 'JP'), 798)

        by_wire: dict[int, list[int]] = {}
        for sid, row in areas.items():
            w = int(jea.wire_for(sid))
            m = int(row['main'])
            s = int(row['sub'])
            self.assertIn(m, range(5))
            self.assertIn(s, range(5))
            self.assertEqual(w, 11 + 10 * m + s)
            self.assertTrue(11 <= w <= 55)
            by_wire.setdefault(w, []).append(jea.order_for(sid))

        expected_wires = {11 + 10 * m + s for m in range(5) for s in range(5)}
        self.assertEqual(set(by_wire.keys()), expected_wires)
        self.assertEqual(len(by_wire), 25)

        for w, orders in by_wire.items():
            self.assertGreaterEqual(len(orders), 18, f'wire {w} too small')
            self.assertLessEqual(len(orders), 73, f'wire {w} too large')
            self.assertEqual(sorted(orders), list(range(1, len(orders) + 1)),
                             f'wire {w} 3sv5cRfH not contiguous 1..N')

        # Verify curated intra-tab ordering & misclassification fixes
        # wire 44 (크로니클): FFBE 2부(7002) -> 3부(7004) -> 4부(7005) -> 외전(7003)
        self.assertEqual(
            [jea.order_for(a) for a in ('7002', '7004', '7005', '7003')],
            [1, 2, 3, 4],
        )
        # wire 43 (심기의 시련): FFBE 1부(3162) -> 5부(3299) contiguous at top
        self.assertEqual([jea.order_for(a) for a in ('3162', '3299')], [1, 2])
        # wire 33 (니어·제노·VP): strictly NieR(4) -> Xenogears(12) -> VP(4) = 20
        self.assertEqual(len(by_wire[33]), 20)
        self.assertEqual([jea.order_for(a) for a in ('757', '844', '9913', '9914')], [1, 2, 3, 4])
        # wire 34 (KH·스퀘어): includes Chrono Cross (4190..4193) and Star Ocean (781,782,4570)
        for aid in ('4190', '4191', '4193', '781', '782', '4570'):
            self.assertEqual(jea.wire_for(aid), '34')
        # wire 45 (캐릭터 배틀): JP 4502 fixed to DQ Roto (c1 드래곤 퀘스트)
        self.assertEqual(jea.wire_for('4502'), '45')
        self.assertEqual(areas['4502']['cluster_name'], '드래곤 퀘스트')
        self.assertIn('로토의 문장', areas['4502']['name'])
        # wire 24 (FF XI~XV): JP 6140 fixed to FF XII Raid
        self.assertEqual(jea.wire_for('6140'), '24')
        self.assertEqual(areas['6140']['cluster_name'], 'FF XII')
        self.assertIn('[FF XII]', areas['6140']['name'])

    def test_02_excluded_areas_absent_and_remapped_gl_areas_present(self):
        active = set(jea.selected_area_ids())
        excl = jea.excluded_area_ids()
        # Excluded JP generic DV (58), GL unbundled (9935, 1074), & 5 pure duplicate GL areas (1011,1012,1014,1015,1016)
        self.assertFalse(active & excl)
        for bad in ('9935', '1074', '911', '915', '9955', '920', '1011', '1012', '1014', '1015', '1016'):
            self.assertNotIn(bad, active)
            self.assertIn(bad, excl)
        # Shared GL dungeon 90009 removed as JP 743 dup; 90002..90005 split out to 9812..9815 (6 shared remain)
        self.assertNotIn('90009', jea.shared_gl_dungeons())
        for split_did in ('90002', '90003', '90004', '90005'):
            self.assertNotIn(split_did, jea.shared_gl_dungeons())
        self.assertEqual(len(jea.shared_gl_dungeons()), 6)
        # GL-906 is excluded as GL noise (note: JP 906 does not exist in active 955 either)
        self.assertIn('906', jea.document()['excluded']['gl_noise_areas'])
        self.assertNotIn('906', active)

        # Colliding GL areas served under remapped IDs without displacing JP originals
        self.assertIn('9530', active)
        self.assertIn('9531', active)
        self.assertEqual(jea.raw_area_id('9530'), '7100')
        self.assertEqual(jea.raw_area_id('9531'), '7101')
        self.assertIn('(GL)', jea.document()['areas']['9530']['name'])
        self.assertEqual(jea.wire_for('9530'), '54')  # 4-3 이계의 결전 = 11 + 40 + 3 = 54
        for remapped_id in [str(9800 + i) for i in range(12)]:
            self.assertIn(remapped_id, active)
            self.assertEqual(jea.document()['areas'][remapped_id]['source'], 'GL')

        # GL art mapped in jp_event_art.json for all 108 GL areas without overwriting JP 7100
        art = json.loads((OVERLAY_DIR / 'jp_event_art.json').read_text(encoding='utf-8'))
        by_area = art['by_area']
        by_dungeon = art.get('by_dungeon') or {}
        for orphan in ('1011', '1012', '1014', '1015', '1016'):
            self.assertNotIn(orphan, by_area, f'orphan GL area {orphan} still in jp_event_art.by_area')
            self.assertNotIn(orphan + '01', by_dungeon, f'orphan GL dungeon {orphan}01 still in jp_event_art.by_dungeon')
        for gl_aid in jea.gl_area_ids():
            self.assertIn(gl_aid, by_area, f'missing GL art for {gl_aid}')
            self.assertTrue(by_area[gl_aid].endswith('.png'))
        self.assertNotEqual(by_area.get('9530'), by_area.get('7100'))

    def test_03_gate_cache_fast_idempotent_and_wires_valid(self):
        _fresh_player()
        spec0 = {'0xkoNP8U': []}
        r1 = fp.serve_event_gate(spec0, '6H1R9WID')
        self.assertIsInstance(r1, dict)
        rows1 = r1.get('0xkoNP8U') or []
        self.assertGreater(len(rows1), 500)

        # Verify no excluded area appears and active areas have valid wire 11..55 & contiguous order
        excl = jea.excluded_area_ids()
        active = set(jea.selected_area_ids())
        for row in rows1:
            aid = str(row.get('uv60hgDW') or '')
            self.assertNotIn(aid, excl)
            self.assertNotEqual(str(row.get('U9iHsau3') or ''), '90009')
            if aid in active:
                w = str(row.get('qnUhs32P') or '')
                self.assertEqual(w, jea.wire_for(aid))
                self.assertEqual(str(row.get('3sv5cRfH') or ''), str(jea.order_for(aid)))

        # Mutate r1 list and ensure second call hits cache cleanly & quickly
        orig_len = len(rows1)
        r1['0xkoNP8U'].append({'uv60hgDW': 'TAMPER'})
        t0 = time.perf_counter()
        r2 = fp.serve_event_gate(spec0, '6H1R9WID')
        dt_ms = (time.perf_counter() - t0) * 1000.0
        self.assertEqual(len(r2['0xkoNP8U']), orig_len)
        self.assertLess(dt_ms, 200.0, f'cached 0xkoNP8U took {dt_ms:.1f}ms')

    def test_04_vortex_reorg_seal_migration_global_events_and_story_digest(self):
        import jp_seal_room as jsr

        doc = jea.document()
        areas = doc['areas']
        active = set(areas.keys())

        # 1. Seal room holds all 232 served chambers (incl. 49 migrated from old 4-2) with 0 overlap with Vortex
        self.assertEqual(len(jsr.SEAL_SERVED), 232)
        self.assertEqual(len(jsr.SEAL_TABS[3]['areas']), 88)  # 63 + 25 Equipment
        self.assertEqual(len(jsr.SEAL_TABS[4]['areas']), 89)  # 65 + 24 Enhancement (True Crown)
        self.assertFalse(active & set(jsr.SEAL_AREAS))

        mst_areas = ps._load_ndjson('F_AREA_MST.ndjson', 'uv60hgDW')
        mst_dungeons = ps._load_ndjson('F_DUNGEON_MST.ndjson', 'U9iHsau3')
        mst_missions = ps._load_ndjson('F_MISSION_MST.ndjson', 'qo3PECw6')
        for tab, spec in sorted(jsr.SEAL_TABS.items()):
            for entry in spec['areas']:
                aid = entry['area']
                self.assertEqual(
                    jsr._validate(mst_areas, mst_dungeons, mst_missions, entry),
                    '',
                    f'seal tab {tab} area {aid} failed _validate()',
                )
                self.assertIn(aid, jsr.SEAL_ART, f'missing SEAL_ART for {aid}')
                self.assertNotEqual(jsr.SEAL_ART[aid], jsr.ART)

        # 6220 raid stayed in Vortex (1-1 FF V~VII), NOT moved to Seal Room
        self.assertNotIn('6220', jsr.SEAL_AREAS)
        self.assertEqual(jea.wire_for('6220'), '22')

        # 2. 4-2 (wire 53) converted to '글로벌 이벤트' with 42 non-CoW GL standalone events (38 + split 9812..9815)
        st42 = next(s for s in doc['subtabs'] if s['coord'] == '4-2')
        self.assertEqual(st42['wire'], 53)
        self.assertEqual(st42['sub_label'], '글로벌 이벤트')
        self.assertEqual(st42['total'], 42)
        self.assertEqual(st42['jp_count'], 0)
        self.assertEqual(st42['gl_count'], 42)
        for sample_gl in ('9802', '1046', '9910', '992', '9811', '9812', '9813', '9814', '9815', '1062', '9800'):
            self.assertEqual(jea.wire_for(sample_gl), '53')
        csv_text = (REPO / 'translations' / 'ui-ko' / 'text_ko_extra.csv').read_text(encoding='utf-8')
        self.assertIn('GATE_TAB_NAME_5_SUB_TAB_3,글로벌 이벤트,', csv_text)

        # 3. Story Digest (650) moved to 0-0 order=1, banner fixed to bn_digest_1st, 65003 period row generated
        self.assertEqual(jea.wire_for('650'), '11')
        self.assertEqual(jea.order_for('650'), 1)
        art = json.loads((OVERLAY_DIR / 'jp_event_art.json').read_text(encoding='utf-8'))
        self.assertEqual(art['by_area'].get('650'), 'spd_20210430_bn_digest_1st.png')
        self.assertIn('650', jsr.PARADE_AREAS)
        jsr._state['parade_rows'] = None
        p650 = [r for r in jsr.parade_rows() if r.get('uv60hgDW') == '650' and r.get('U9iHsau3') == '65003']
        self.assertEqual(len(p650), 1)
        self.assertEqual(p650[0]['VjJQ51uG'], jsr.PARADE_WINDOW[0])
        self.assertEqual(p650[0]['m8ivD4NX'], jsr.PARADE_WINDOW[1])


class TestBattleSourceGLAndCoWScaling(unittest.TestCase):
    def setUp(self):
        jbs._jp_cache.clear()
        _fresh_player()

    def test_01_remapped_cow_7100_loads_rewrites_ids_and_scales_tiers(self):
        # GL CoW Season 1 (raw 71000101..71000105 -> served 98000018..98000022)
        expected_levels = [15, 35, 60, 80, 99]
        hps = []
        atks = []
        for idx, (new_mid, exp_lv) in enumerate(zip(
            ('98000018', '98000019', '98000020', '98000021', '98000022'),
            expected_levels,
        )):
            origin: dict = {}
            bundle = bc.assemble(new_mid, origin=origin)
            self.assertIsNotNone(bundle, f'bundle missing for {new_mid}')
            self.assertEqual(origin.get('where'), 'global-reconstruction')
            # qo3PECw6 rewritten across all 3 arrays before _passes()
            for arr_key in ('an6TB4WS', 'y35YvQjZ', '1IfDqR4n'):
                for row in bundle.get(arr_key) or ():
                    self.assertEqual(str(row['qo3PECw6']), new_mid)
            # Every an6TB4WS phase row must initialize all MissionPhaseMst fields (esp. k6Y8ysMA='0')
            self.assertTrue(bundle.get('an6TB4WS'))
            for phase in bundle['an6TB4WS']:
                self.assertEqual(phase.get('k6Y8ysMA'), '0', f'missing/bad k6Y8ysMA in {new_mid}')
                for req_k, req_v in jbs._MISSION_PHASE_DEFAULTS.items():
                    self.assertIn(req_k, phase, f'missing an6TB4WS key {req_k} in {new_mid}')
                    self.assertEqual(phase[req_k], req_v)
            # CoW subType/costType normalized 50 -> 0
            for row in bundle.get('1IfDqR4n') or ():
                self.assertNotEqual(str(row.get('gQR24kST')), '50')
                self.assertNotEqual(str(row.get('CQN15Hgr')), '50')
            part0 = bundle['bV34YIJQ'][0]
            self.assertEqual(int(part0['7wV3QZ80']), exp_lv)
            hps.append(int(part0['fh31sk7B']))
            atks.append(int(part0['9NBV1XCS']))
            # Ha9G5sCS normalized (no remaining '[' brackets)
            for sk in bundle.get('Wp39QX52') or ():
                h = sk.get('Ha9G5sCS')
                self.assertFalse(isinstance(h, list), f'list Ha9G5sCS in {new_mid}')
                if isinstance(h, str):
                    self.assertNotIn('[', h, f'unnormalized bracket in {new_mid}: {h}')

        # Strictly increasing progression across Tier 1 -> Tier 5
        self.assertTrue(all(hps[i] < hps[i + 1] for i in range(4)), f'HPs not ascending: {hps}')
        self.assertTrue(all(atks[i] < atks[i + 1] for i in range(4)), f'ATKs not ascending: {atks}')

    def test_02_non_colliding_cow_9529_apex_lv99_and_ha9g5scs_and_ai_remap(self):
        # CoW S35 (95290101..95290105): T1 Lv.15 single body -> T5 Lv.99 3-body multi-boss (0.55x per body)
        b_t1 = bc.assemble('95290101')
        b_t5 = bc.assemble('95290105')
        self.assertIsNotNone(b_t1)
        self.assertIsNotNone(b_t5)
        self.assertEqual(int(b_t1['bV34YIJQ'][0]['7wV3QZ80']), 15)
        self.assertEqual(int(b_t1['bV34YIJQ'][0]['fh31sk7B']), 79_500_000)
        self.assertEqual(int(b_t5['bV34YIJQ'][0]['7wV3QZ80']), 99)
        self.assertEqual(len(b_t5['bV34YIJQ']), 3)
        self.assertEqual([int(p['fh31sk7B']) for p in b_t5['bV34YIJQ']], [2_915_000_000] * 3)
        self.assertEqual(int(b_t5['bV34YIJQ'][0]['Pn5w9dfh']), 750_000)
        self.assertEqual(int(b_t5['bV34YIJQ'][0]['T8xMDAZ4']), 750_000)

        # Direct unit tests for Ha9G5sCS normalization + gl_remap ID rewriting
        self.assertEqual(jbs.normalize_ha9g5scs([2, 4, 7]), '2&4&7')
        self.assertEqual(jbs.normalize_ha9g5scs('500,100,[2, 4, 7],0,0,1,0'), '500,100,2&4&7,0,0,1,0')
        self.assertEqual(
            jbs.normalize_ha9g5scs("[0, 0, 0, 0, 100, '0%0%0'],0,1"),
            '0&0&0&0&100&0%0%0,0,1',
        )

        # Verify colliding AI IDs (106, 109, 325141004, 508001000) and drop/monster remapping
        synth = {
            'an6TB4WS': [{'qo3PECw6': '71000101', 'gou39JeI': '2'}],
            'y35YvQjZ': [{'qo3PECw6': '71000101', '9BetM2Ds': '20:111:1:100,21:222:1:100'}],
            '1IfDqR4n': [{'qo3PECw6': '71000101', 'uv60hgDW': '7100', 'gQR24kST': '50', 'CQN15Hgr': '50'}],
            'bV34YIJQ': [{'xqartN26': '555', '8a6gAwN9': '109', '6Yc4RkdM': '1', 'A5x02C6a': '777'}],
            'Wp39QX52': [{'6E5u1xrs': '888', 'Ha9G5sCS': [1, 3, 5]}],
        }
        custom_remap = {
            'area_orig_to_new': {'7100': '9530'},
            'dungeon_orig_to_new': {},
            'ai_orig_to_new': {'109': '2070000002'},
            'monster_orig_to_new': {'555': '999555'},
            'monster_part_orig_to_new': {},
            'skill_set_orig_to_new': {},
            'skill_orig_to_new': {'888': '999888'},
            'ability_orig_to_new': {},
            'reward_by_kind': {20: {'111': '999111'}, 21: {'222': '999222'}},
        }
        rw = jbs.rewrite_gl_bundle(synth, '98000018', custom_remap)
        self.assertEqual(rw['an6TB4WS'][0]['qo3PECw6'], '98000018')
        self.assertEqual(rw['an6TB4WS'][0]['k6Y8ysMA'], '0')
        for req_k, req_v in jbs._MISSION_PHASE_DEFAULTS.items():
            self.assertEqual(rw['an6TB4WS'][0].get(req_k), req_v)
        # Explicit non-zero turn limit must be preserved (setdefault semantics)
        synth_lim = {'an6TB4WS': [{'qo3PECw6': '71000101', 'gou39JeI': '2', 'k6Y8ysMA': '10'}]}
        rw_lim = jbs.rewrite_gl_bundle(synth_lim, '98000018', custom_remap)
        self.assertEqual(rw_lim['an6TB4WS'][0]['k6Y8ysMA'], '10')
        self.assertEqual(rw_lim['an6TB4WS'][0]['wTMK0x5p'], '0:0:0:0')
        # Reconstructed non-CoW event_encounters mission (e.g. Vengeful 9630101) also populated
        b_veng = bc.assemble('9630101')
        self.assertIsNotNone(b_veng)
        for phase in b_veng['an6TB4WS']:
            self.assertEqual(phase.get('k6Y8ysMA'), '0')
            for req_k in jbs._MISSION_PHASE_DEFAULTS:
                self.assertIn(req_k, phase)
        self.assertEqual(rw['1IfDqR4n'][0]['uv60hgDW'], '9530')
        self.assertEqual(rw['1IfDqR4n'][0]['gQR24kST'], '0')
        self.assertEqual(rw['1IfDqR4n'][0]['CQN15Hgr'], '0')
        self.assertEqual(rw['y35YvQjZ'][0]['9BetM2Ds'], '20:999111:1:100,21:999222:1:100')
        self.assertEqual(rw['bV34YIJQ'][0]['8a6gAwN9'], '2070000002')
        self.assertEqual(rw['bV34YIJQ'][0]['xqartN26'], '999555')
        self.assertEqual(rw['Wp39QX52'][0]['6E5u1xrs'], '999888')
        self.assertEqual(rw['Wp39QX52'][0]['Ha9G5sCS'], '1&3&5')

    def test_03_cow_all_175_progressive_bgs_form2_sprites_and_s02_osta_scaling(self):
        cow_doc = jp_compat._load_gl_cow_rewards()
        self.assertEqual(len(cow_doc['seasons']), 35)
        self.assertEqual(len(cow_doc['mission_to_cow']), 175)

        bgs_mst = {
            str(r['DYTx1Is3'])
            for r in (
                json.loads(line)
                for line in (
                    REPO / 'build' / 'out' / 'v021_gl_events' / 'static' / 'mst_decoded' / 'F_BATTLE_BG_MST.ndjson'
                ).read_text(encoding='utf-8').splitlines()
                if line.strip()
            )
        }

        checked = 0
        for sa, s_obj in sorted(cow_doc['seasons'].items(), key=lambda kv: int(kv[1]['cow_season'])):
            raw_aid = str(s_obj['raw_area_id'])
            season_no = int(s_obj['cow_season'])
            f1 = s_obj.get('form1_sprite')
            f2 = s_obj.get('form2_sprite')
            for t_obj in sorted(s_obj['tiers'], key=lambda x: int(x['tier'])):
                tier = int(t_obj['tier'])
                sm = str(t_obj['served_mission_id'])
                exp_bg = str(1000059 + tier) if raw_aid == '9500' else str(1000051 + tier)
                bundle = bc.assemble(sm)
                self.assertIsNotNone(bundle, f'CoW bundle missing for S{season_no:02d} T{tier} ({sm})')
                # Progressive CoW battle BG (never Earth Shrine 100022)
                self.assertTrue(bundle.get('an6TB4WS'))
                for phase in bundle['an6TB4WS']:
                    self.assertEqual(phase.get('DYTx1Is3'), exp_bg, f'bad BG on {sm}: {phase.get("DYTx1Is3")}')
                    self.assertNotEqual(phase.get('DYTx1Is3'), '100022')
                    self.assertIn(exp_bg, bgs_mst)
                for mrow in bundle.get('1IfDqR4n') or ():
                    self.assertEqual(mrow.get('DYTx1Is3'), exp_bg)

                # Lv < 51 (T1..T2) -> form1_sprite; Lv >= 51 (T3..T5) -> form2_sprite (S01..S34)
                if season_no < 35:
                    self.assertTrue(f1 and f2 and f1 != f2)
                    exp_sp = f2 if int(t_obj['target_level']) >= 51 else f1
                    self.assertTrue(bundle.get('wbet57nF'))
                    for mon in bundle['wbet57nF']:
                        self.assertEqual(
                            str(mon.get('V9j8wJcC')),
                            exp_sp,
                            f'S{season_no:02d} T{tier} ({sm}) sprite mismatch',
                        )
                checked += 1
        self.assertEqual(checked, 175)

        # Spot-check S03 Kyros (T1~T2 restored to Form 1 900000031, T3~T5 Form 2 900000032)
        self.assertEqual(bc.assemble('71020101')['wbet57nF'][0]['V9j8wJcC'], '900000031')
        self.assertEqual(bc.assemble('71020102')['wbet57nF'][0]['V9j8wJcC'], '900000031')
        self.assertEqual(bc.assemble('71020103')['wbet57nF'][0]['V9j8wJcC'], '900000032')
        # Spot-check S09 Aldhibah (T1~T2 900000058, T3~T5 Evo 900000059)
        self.assertEqual(bc.assemble('95030102')['wbet57nF'][0]['V9j8wJcC'], '900000058')
        self.assertEqual(bc.assemble('95030103')['wbet57nF'][0]['V9j8wJcC'], '900000059')
        # Spot-check S35 Deity preserves native multi-boss sprites
        self.assertEqual([m['V9j8wJcC'] for m in bc.assemble('95290105')['wbet57nF']], ['900000133', '900000134', '900000135'])

        # Explicit player boss_level override boundary: 50 -> Form 1, 51 -> Form 2
        p = _fresh_player()
        p.data.setdefault('exvius_tfa', {}).setdefault('active', {})['boss_level'] = 50
        self.assertEqual(bc.assemble('98000022')['wbet57nF'][0]['V9j8wJcC'], '900000017')
        p.data['exvius_tfa']['active']['boss_level'] = 51
        self.assertEqual(bc.assemble('98000018')['wbet57nF'][0]['V9j8wJcC'], '900000018')
        _fresh_player()

        # S02 Osta (71010101..71010105) reference==1 stat scaling fix: strictly ascending T1..T5 up to Lv.99
        osta_stats = []
        for idx, sm in enumerate(('71010101', '71010102', '71010103', '71010104', '71010105')):
            b = bc.assemble(sm)
            part = b['bV34YIJQ'][0]
            self.assertEqual(int(part['7wV3QZ80']), (15, 35, 60, 80, 99)[idx])
            osta_stats.append(tuple(int(part[tok]) for tok in ('fh31sk7B', 'PC97pWQj', '9NBV1XCS', 'Pn5w9dfh', '84FJM3PD', 'T8xMDAZ4')))
        for stat_i, stat_name in enumerate(('HP', 'MP', 'ATK', 'DEF', 'MAG', 'SPR')):
            vals = [row[stat_i] for row in osta_stats]
            self.assertTrue(all(vals[i] < vals[i + 1] for i in range(4)), f'S02 Osta {stat_name} not strictly increasing: {vals}')
        self.assertEqual(osta_stats[-1], (2_600_000_000, 100_000, 1_600, 350_000, 1_600, 350_000))

    def test_04_gl_and_cow_battle_text_korean_localization(self):
        import re

        hangul_re = re.compile(r'[\uac00-\ud7a3]')
        jp_re = re.compile(r'[\u3041-\u3096\u30a1-\u30fa\u4e00-\u9fff]')
        mst_re = re.compile(r'MST_MONSTER[A-Z0-9_]*')

        cow_doc = jp_compat._load_gl_cow_rewards()
        remap = jbs._load_gl_remap()
        gl_areas = set(jea.gl_area_ids())
        shared_dungs = set(jea.shared_gl_dungeons())
        v021_mis_path = REPO / 'build' / 'out' / 'v021_gl_events' / 'static' / 'mst_decoded' / 'F_MISSION_MST.ndjson'

        ported_mids = (
            set(cow_doc['mission_to_cow'].keys())
            | set((remap.get('mission_new_to_orig') or {}).keys())
            | set(remap.get('ported_gl_missions') or ())
        )
        for line in v021_mis_path.read_text(encoding='utf-8').splitlines():
            if not line.strip():
                continue
            r = json.loads(line)
            if str(r.get('uv60hgDW') or '') in gl_areas or str(r.get('U9iHsau3') or '') in shared_dungs:
                ported_mids.add(str(r['qo3PECw6']))

        self.assertGreaterEqual(len(ported_mids), 690)

        # Spot-check user-reported CoW battles (S01 Morgana, S15 Giorgione, S16 Crumblier, S17 ARach-2, S19 Hei'er, S35 Deity)
        b_s01 = bc.assemble('98000022')
        self.assertEqual(b_s01['wbet57nF'][0]['G4L0YIB2'], '모르가나의 잔영')
        self.assertEqual(b_s01['bV34YIJQ'][0]['G4L0YIB2'], '모르가나의 잔영')
        s01_sk = {str(s['6E5u1xrs']): s['G4L0YIB2'] for s in b_s01['Wp39QX52']}
        self.assertEqual(s01_sk['901026'], '진 전지 V')
        self.assertEqual(s01_sk['900974'], '모르가나의 잔영, 파멸의 일격 준비!')

        b_s15 = bc.assemble('95090105')
        s15_901594 = next(s for s in b_s15['Wp39QX52'] if str(s['6E5u1xrs']) == '901594')
        self.assertEqual(s15_901594['G4L0YIB2'], '카파의 섹시 포즈')
        self.assertNotIn('MST_MONSTER_SKILL_NAME_901594', str(s15_901594.get('Ha9G5sCS') or ''))
        self.assertIn('카파의 섹시 포즈', str(s15_901594.get('Ha9G5sCS') or ''))

        b_s16 = bc.assemble('95100105')
        s16_901623 = next(s for s in b_s16['Wp39QX52'] if str(s['6E5u1xrs']) == '901623')
        self.assertEqual(s16_901623['G4L0YIB2'], '다크 예속')
        self.assertEqual(s16_901623.get('Ha9G5sCS'), '3,100,다크 예속')

        b_s17 = bc.assemble('95110105')
        self.assertEqual(b_s17['wbet57nF'][0]['G4L0YIB2'], '아라크-2')
        self.assertEqual(b_s17['bV34YIJQ'][0]['G4L0YIB2'], '아라크-2')

        b_s19 = bc.assemble('95130105')
        self.assertEqual(b_s19['wbet57nF'][0]['G4L0YIB2'], '헤이얼')
        self.assertEqual(b_s19['bV34YIJQ'][0]['G4L0YIB2'], '헤이얼')
        s19_sk = {str(s['6E5u1xrs']): s['G4L0YIB2'] for s in b_s19['Wp39QX52']}
        self.assertEqual(s19_sk['901744'], '작열 폭발')

        b_s35 = bc.assemble('95290105')
        self.assertEqual(
            [m['G4L0YIB2'] for m in b_s35['wbet57nF']],
            ['격노한 카그-드레카스', '오만한 칼-이그니시스', '해방된 코르-티라니스'],
        )

        # Exhaustive sweep across ALL 35 CoW seasons (175) & ALL ported GL missions (692):
        # 0 raw MST_MONSTER_* tokens, 0 non-Korean monster names, 0 non-Korean skill names (excluding bare digits '1'..'3')
        bad_mons = []
        bad_skills = []
        raw_mst_hits = []
        for mid in sorted(ported_mids):
            origin: dict = {}
            bundle = bc.assemble(mid, origin=origin)
            self.assertIsNotNone(bundle, f'bundle missing for ported GL mission {mid}')
            # When running against base JP_MST (without v021 F_MISSION_MST), JP-derived bundles get
            # jp_monster_names_ko/jp_monster_skills_ko via cs.reply_pipeline on live replies.
            served = (
                cs.reply_pipeline(bundle, 'jnw49dUq', None, mid, f'jnw49dUq@{mid}')
                if origin.get('where') == 'index-jp'
                else bundle
            )
            for grp in ('wbet57nF', 'bV34YIJQ'):
                for row in served.get(grp) or ():
                    if not isinstance(row, dict):
                        continue
                    nm = str(row.get('G4L0YIB2') or '')
                    if not nm:
                        continue
                    if mst_re.search(nm):
                        raw_mst_hits.append((mid, grp, row.get('xqartN26'), nm))
                    if not hangul_re.search(nm) or jp_re.search(nm):
                        bad_mons.append((mid, grp, row.get('xqartN26'), nm))
            for sk in served.get('Wp39QX52') or ():
                if not isinstance(sk, dict):
                    continue
                sid = str(sk.get('6E5u1xrs') or '')
                nm = str(sk.get('G4L0YIB2') or '')
                ha9 = str(sk.get('Ha9G5sCS') or '')
                if mst_re.search(nm) or mst_re.search(ha9):
                    raw_mst_hits.append((mid, 'Wp39QX52', sid, nm, ha9))
                if nm and not nm.isdigit() and (not hangul_re.search(nm) or jp_re.search(nm)):
                    bad_skills.append((mid, sid, nm))

        # Verify full cs.reply_pipeline preserves Korean CoW boss/skill names without overwriting
        for cow_mid, exp_boss in (('98000022', '모르가나의 잔영'), ('95110105', '아라크-2'), ('95130105', '헤이얼')):
            piped = cs.reply_pipeline(bc.assemble(cow_mid), 'jnw49dUq', None, cow_mid, f'jnw49dUq@{cow_mid}')
            self.assertEqual(piped['wbet57nF'][0]['G4L0YIB2'], exp_boss)
            self.assertEqual(piped['bV34YIJQ'][0]['G4L0YIB2'], exp_boss)

        self.assertEqual(raw_mst_hits, [], f'raw MST_MONSTER_* tokens remained: {raw_mst_hits[:10]}')
        self.assertEqual(bad_mons, [], f'non-Korean monster names remained: {bad_mons[:10]}')
        self.assertEqual(bad_skills, [], f'non-Korean skill names remained: {bad_skills[:10]}')

    def test_05_ha9g5scs_mst_token_delimiter_guard_keeps_parser_structure(self):
        """Korean text substituted into `Wp39QX52.Ha9G5sCS` must never change its parser shape.

        The native `BattleUnit::procCommand` / `callSkillFromSkill` split a Ha9G5sCS blob on
        '@' (one segment per entry of `2kq0BpnD`), ',' (fields) and '&' (killer pairs), so a
        monster skill name containing those characters (e.g. 163480 `어서 와, 쿠포! 같이 놀자,
        쿠포!`) could shift field counts and walk the parameter vector out of bounds.
        """

        def counts(value: str) -> tuple[int, int, int, int]:
            return tuple(value.count(ch) for ch in (',', '@', '&', ':'))

        token = 'MST_MONSTER_SKILL_NAME_163480'
        ko = '어서 와, 쿠포! 같이 놀자, 쿠포!'
        self.assertEqual(jbs._load_gl_battle_text_ko()['skills_by_id']['163480'], ko)

        # 1. The sanitizer folds every parser delimiter while keeping the text readable.
        self.assertEqual(jbs.sanitize_ha9_text(ko), '어서 와· 쿠포! 같이 놀자· 쿠포!')
        self.assertEqual(counts(jbs.sanitize_ha9_text(ko)), counts(''))

        bundle = {
            'wbet57nF': [],
            'bV34YIJQ': [],
            'Wp39QX52': [{'6E5u1xrs': '999999', 'G4L0YIB2': 'x', 'Ha9G5sCS': ''}],
        }
        skill = bundle['Wp39QX52'][0]

        # 2. Single '@' segment: exactly 3 comma fields before and after substitution.
        single = f'3,50,{token}'
        skill['Ha9G5sCS'] = single
        ha9 = jbs.localize_gl_battle_bundle(bundle)['Wp39QX52'][0]['Ha9G5sCS']
        self.assertNotIn('MST_', ha9)
        self.assertEqual(counts(ha9), counts(single))
        self.assertEqual(len(ha9.split('@')), len(single.split('@')))
        self.assertEqual(len(ha9.split(',')), 3)
        self.assertEqual(ha9.split(',')[:2], ['3', '50'])
        self.assertEqual(ha9.split(',')[2], '어서 와· 쿠포! 같이 놀자· 쿠포!')

        # 3. Multi-parameter blob: '@' segment count and per-segment field counts stay identical.
        multi = f'0@{token}@{token},1,2'
        skill['Ha9G5sCS'] = multi
        ha9_multi = jbs.localize_gl_battle_bundle(bundle)['Wp39QX52'][0]['Ha9G5sCS']
        self.assertNotIn('MST_', ha9_multi)
        self.assertEqual(counts(ha9_multi), counts(multi))
        self.assertEqual(len(ha9_multi.split('@')), len(multi.split('@')))
        self.assertEqual(
            [len(seg.split(',')) for seg in ha9_multi.split('@')],
            [len(seg.split(',')) for seg in multi.split('@')],
        )

        # 4. Plain display fields (G4L0YIB2) keep the original punctuation.
        skill['G4L0YIB2'] = token
        out = jbs.localize_gl_battle_bundle(bundle)['Wp39QX52'][0]
        self.assertEqual(out['G4L0YIB2'], ko)

    def test_06_cow_all_35_seasons_era_scaling_monotonic_and_non_cow_untouched(self):
        """Verify CoW S01~S35 Stage 1~5 (175 missions) era scaling, exact S29/S02/S03/S35 numbers,
        asymmetric DEF:SPR & helper-part guards, and zero leakage onto non-CoW GL events."""
        cow_doc = jp_compat._load_gl_cow_rewards()
        self.assertEqual(len(cow_doc['seasons']), 35)
        self.assertEqual(len(cow_doc['mission_to_cow']), 175)

        expected_levels = (15, 35, 60, 80, 99)
        expected_hp_t5 = {
            1: 2_649_153_234,
            3: 3_575_000_000,
            12: 5_100_000_000,
            24: 5_200_000_000,
            35: 2_915_000_000,  # 3 equal bodies x 2.915B = 8.745B total
        }
        for sn in range(2, 12):
            expected_hp_t5.setdefault(sn, 2_600_000_000)
        for sn in (*range(13, 24), 25, 26):
            expected_hp_t5.setdefault(sn, 3_380_000_000)
        for sn in range(27, 35):
            expected_hp_t5.setdefault(sn, 5_300_000_000)

        checked = 0
        for sa, s_obj in sorted(cow_doc['seasons'].items(), key=lambda kv: int(kv[1]['cow_season'])):
            sn = int(s_obj['cow_season'])
            ra = str(s_obj['raw_area_id'])
            # Canonical season mapping guard (never exvius_fortuna's broken 7103 -> S34)
            self.assertEqual(jbs._cow_season_from_area(ra), sn, f'raw area {ra} mapped wrong')
            self.assertEqual(jbs._cow_season_from_area(sa), sn, f'served area {sa} mapped wrong')

            tiers = sorted(s_obj['tiers'], key=lambda x: int(x['tier']))
            self.assertEqual([int(t['tier']) for t in tiers], [1, 2, 3, 4, 5])
            per_tier = []
            for idx, t_obj in enumerate(tiers):
                sm = str(t_obj['served_mission_id'])
                b = bc.assemble(sm)
                self.assertIsNotNone(b, f'missing bundle for S{sn:02d} T{idx + 1} ({sm})')
                parts = b['bV34YIJQ']
                self.assertTrue(parts)
                p0 = parts[0]
                self.assertEqual(int(p0['7wV3QZ80']), expected_levels[idx])
                per_tier.append((
                    int(p0['fh31sk7B']),
                    int(p0['Pn5w9dfh']),
                    int(p0['T8xMDAZ4']),
                    int(p0['9NBV1XCS']),
                    int(p0['84FJM3PD']),
                    int(p0['PC97pWQj']),
                ))
                checked += 1

            # Strictly monotonic T1 < T2 < T3 < T4 < T5 across HP, DEF, SPR, ATK, MAG, MP
            for stat_i, stat_name in enumerate(('HP', 'DEF', 'SPR', 'ATK', 'MAG', 'MP')):
                vals = [row[stat_i] for row in per_tier]
                self.assertTrue(
                    all(vals[i] < vals[i + 1] for i in range(4)),
                    f'S{sn:02d} {stat_name} not strictly increasing: {vals}',
                )

            # Exact Stage 5 (Lv.99) target verification per era
            t5_hp, t5_def, t5_spr, t5_atk, t5_mag, _ = per_tier[4]
            self.assertEqual(t5_hp, expected_hp_t5[sn], f'S{sn:02d} T5 HP mismatch')
            exp_def_spr = 350_000 if sn <= 11 else (750_000 if (sn == 24 or sn >= 27) else 500_000)
            self.assertEqual(t5_def, exp_def_spr, f'S{sn:02d} T5 DEF mismatch')
            self.assertEqual(t5_spr, exp_def_spr, f'S{sn:02d} T5 SPR mismatch')
            exp_atk = {1: 1_598, 2: 1_600, 3: 1_700, 5: 2_500}.get(sn, 2_000)
            self.assertEqual(t5_atk, exp_atk, f'S{sn:02d} T5 ATK mismatch')
            self.assertEqual(t5_mag, exp_atk, f'S{sn:02d} T5 MAG mismatch')

        self.assertEqual(checked, 175)

        # Spot-check S29 Lynx XO-5 (95230101..95230105) exact Stage 1~5 numbers
        s29_expected = [
            ('95230101', 15, 79_500_000, 30_000, 300),
            ('95230102', 35, 318_000_000, 90_000, 700),
            ('95230103', 60, 1_060_000_000, 225_000, 1_100),
            ('95230104', 80, 2_650_000_000, 450_000, 1_500),
            ('95230105', 99, 5_300_000_000, 750_000, 2_000),
        ]
        for mid, exp_lv, exp_hp, exp_ds, exp_am in s29_expected:
            p0 = bc.assemble(mid)['bV34YIJQ'][0]
            self.assertEqual(int(p0['7wV3QZ80']), exp_lv)
            self.assertEqual(int(p0['fh31sk7B']), exp_hp)
            self.assertEqual(int(p0['Pn5w9dfh']), exp_ds)
            self.assertEqual(int(p0['T8xMDAZ4']), exp_ds)
            self.assertEqual(int(p0['9NBV1XCS']), exp_am)
            self.assertEqual(int(p0['84FJM3PD']), exp_am)

        # Spot-check S02 Osta (71010105) & S03 Kyros (71020105) placeholder fixes
        p_s02 = bc.assemble('71010105')['bV34YIJQ'][0]
        self.assertEqual(int(p_s02['fh31sk7B']), 2_600_000_000)
        self.assertEqual(int(p_s02['9NBV1XCS']), 1_600)
        self.assertEqual(int(p_s02['Pn5w9dfh']), 350_000)
        p_s03 = bc.assemble('71020105')['bV34YIJQ'][0]
        self.assertEqual(int(p_s03['fh31sk7B']), 3_575_000_000)
        self.assertEqual(int(p_s03['9NBV1XCS']), 1_700)
        self.assertEqual(int(p_s03['Pn5w9dfh']), 350_000)
        # Spot-check S04 Morturrim (71030105) is S04 (2.6B / 350k), NOT S34 (5.3B / 750k)
        p_s04 = bc.assemble('71030105')['bV34YIJQ'][0]
        self.assertEqual(int(p_s04['fh31sk7B']), 2_600_000_000)
        self.assertEqual(int(p_s04['Pn5w9dfh']), 350_000)

        # Asymmetric DEF:SPR ratio preservation + main-boss-with-minor-helper non-halving guard
        synth = {
            '1IfDqR4n': [{'uv60hgDW': '7100'}],
            'bV34YIJQ': [
                {'7wV3QZ80': '99', 'fh31sk7B': '800000000', 'Pn5w9dfh': '30000', 'T8xMDAZ4': '10000',
                 '9NBV1XCS': '2000', '84FJM3PD': '2000', 'PC97pWQj': '100000'},
                {'7wV3QZ80': '99', 'fh31sk7B': '80000000', 'Pn5w9dfh': '10000', 'T8xMDAZ4': '10000',
                 '9NBV1XCS': '1000', '84FJM3PD': '1000', 'PC97pWQj': '10000'},
            ],
        }
        scaled = jbs.apply_cow_tier_scaling(synth, {'minimum': 80}, orig_mid='71000105', new_mid='98000022')
        self.assertEqual(int(scaled['bV34YIJQ'][0]['fh31sk7B']), 2_649_153_234)  # NOT halved by minor helper
        self.assertEqual(int(scaled['bV34YIJQ'][1]['fh31sk7B']), 264_915_323)    # proportional 10% helper
        self.assertEqual(int(scaled['bV34YIJQ'][0]['Pn5w9dfh']), 525_000)        # 3:1 ratio around 350,000
        self.assertEqual(int(scaled['bV34YIJQ'][0]['T8xMDAZ4']), 175_000)

        # Non-CoW GL events must remain 100% untouched (exact raw event_encounters stats preserved)
        rm = jbs._load_gl_remap()
        for non_cow_mid in ('9630101', '9910101', '10180101', '98000006', '98000010'):
            orig_mid = rm['mission_new_to_orig'].get(non_cow_mid, non_cow_mid)
            raw_entry = jbs._raw_event_encounter_entry(bc, orig_mid)
            self.assertIsNotNone(raw_entry, f'missing raw encounter for non-CoW GL mission {non_cow_mid}')
            assembled = bc.assemble(non_cow_mid)
            self.assertIsNotNone(assembled)
            raw_parts = raw_entry['bundle']['bV34YIJQ']
            asm_parts = assembled['bV34YIJQ']
            self.assertEqual(len(asm_parts), len(raw_parts))
            for rp, ap in zip(raw_parts, asm_parts):
                for tok in ('7wV3QZ80', 'fh31sk7B', 'Pn5w9dfh', 'T8xMDAZ4', '9NBV1XCS', '84FJM3PD', 'PC97pWQj'):
                    self.assertEqual(str(ap.get(tok)), str(rp.get(tok)),
                                     f'non-CoW GL {non_cow_mid} {tok} unexpectedly modified')


class TestCoWEconomyVengefulMilestonesAndShops(unittest.TestCase):
    def test_01_cow_tier_1_to_5_multipliers_bonuses_and_repeatable_drops(self):
        p = _fresh_player()
        # Clear Season 1 (Morgana: raw 7100 -> served 9530, Obnixus Dark 1209001427) Tier 1..5
        # Verify exact x5 Xenostone, x6 Obnixus, Tier 4 +1 Fractal Orb, Tier 5 +2000 Volt & +2 High Celestite Orb
        # plus repeatable drops (100/200/400/700/1000 Xeno, 200/400/800/1400/2000 Ob, +500 Volt on T5, EX Coins, Daily Coins)
        jp_compat.award_cow_clear_rewards(p, '98000018')  # Tier 1 (Lv.15)
        self.assertEqual(p.data['v021_cow']['9530']['rewarded_level'], 15)
        self.assertEqual(p.item_count(20, 1209001380), 300)  # EX Coin T1
        self.assertEqual(p.item_count(20, 1209001163), 5)    # Daily Coin +5

        jp_compat.award_cow_clear_rewards(p, '98000019')  # Tier 2 (Lv.35)
        jp_compat.award_cow_clear_rewards(p, '98000020')  # Tier 3 (Lv.60)
        frac_before_t4 = p.item_count(20, 1209001428)
        jp_compat.award_cow_clear_rewards(p, '98000021')  # Tier 4 (Lv.80) -> +1 Fractal Orb first clear
        self.assertGreaterEqual(p.item_count(20, 1209001428), frac_before_t4 + 1)

        volt_before_t5 = p.item_count(20, 1209002133)
        cel_before_t5 = p.item_count(20, 1209002019)
        jp_compat.award_cow_clear_rewards(p, '98000022')  # Tier 5 (Lv.99) -> +2000 Volt +500 rep, +2 High Celestite
        self.assertEqual(p.item_count(20, 1209002133), volt_before_t5 + 2500)
        self.assertEqual(p.item_count(20, 1209002019), cel_before_t5 + 2)

        # Total Season 1 Xenostone: base 1000 * 5 = 5000 + repeatable (100+200+400+700+1000=2400) = 7400
        self.assertEqual(p.item_count(20, 1209001426), 5000 + 2400)
        # Total Season 1 Obnixus Dark (1209001427): base 3500 * 6 = 21000 + repeatable (200+400+800+1400+2000=4800) = 25800
        self.assertEqual(p.item_count(20, 1209001427), 21000 + 4800)
        # Total EX Coins across T1..T5: 300+500+750+1000+1500 = 4050
        self.assertEqual(p.item_count(20, 1209001380), 4050)
        # Total Daily Coins across 5 CoW clears: 5 * 5 = 25
        self.assertEqual(p.item_count(20, 1209001163), 25)

        # Second Tier 5 clear must NOT re-grant one-time milestones/bonuses, ONLY repeatable drops!
        xeno_before = p.item_count(20, 1209001426)
        ob_before = p.item_count(20, 1209001427)
        volt_before = p.item_count(20, 1209002133)
        cel_before = p.item_count(20, 1209002019)
        jp_compat.award_cow_clear_rewards(p, '98000022')
        self.assertEqual(p.item_count(20, 1209001426), xeno_before + 1000)
        self.assertEqual(p.item_count(20, 1209001427), ob_before + 2000)
        self.assertEqual(p.item_count(20, 1209002133), volt_before + 500)
        self.assertEqual(p.item_count(20, 1209002019), cel_before)  # no second High Celestite bonus

        # Mission-to-CoW collision & area guard verification:
        # 1. Exactly 175 served CoW missions (35 seasons x 5 tiers), zero overlap with JP area 7100.
        cow_doc = jp_compat._load_gl_cow_rewards()
        m2c = cow_doc['mission_to_cow']
        self.assertEqual(len(m2c), 175)
        for raw_jp_mid in ('71000101', '71000102', '71000103', '71000104', '71000105'):
            self.assertNotIn(raw_jp_mid, m2c)
            p_jp = _fresh_player()
            self.assertEqual(jp_compat.award_cow_clear_rewards(p_jp, raw_jp_mid), [])
        # 2. Every mid in mission_to_cow exists in merged v0.2.1 F_MISSION_MST with matching served_area_id (!= '7100')
        v021_mis_path = REPO / 'build' / 'out' / 'v021_gl_events' / 'static' / 'mst_decoded' / 'F_MISSION_MST.ndjson'
        self.assertTrue(v021_mis_path.is_file(), f'missing merged F_MISSION_MST: {v021_mis_path}')
        v021_mis = {
            str(r['qo3PECw6']): r
            for line in v021_mis_path.read_text(encoding='utf-8').splitlines()
            if line.strip()
            for r in (json.loads(line),)
        }
        for mid_k, info_v in m2c.items():
            self.assertIn(mid_k, v021_mis, f'CoW mission {mid_k} missing from merged F_MISSION_MST')
            actual_area = str(v021_mis[mid_k].get('uv60hgDW') or '')
            self.assertNotEqual(actual_area, '7100', f'CoW mission {mid_k} collides with JP area 7100')
            self.assertEqual(
                actual_area,
                str(info_v['served_area_id']),
                f'CoW mission {mid_k} area mismatch: {actual_area} != {info_v["served_area_id"]}',
            )

    def test_02_gl906_and_gl1074_special_first_clears_idempotent(self):
        p = _fresh_player()
        # GL-906 transferred reward: mission 9000405 grants materia 1500000005 once
        g1 = jp_compat.award_special_first_clears(p, '9000405')
        self.assertEqual(len(g1), 1)
        self.assertEqual((g1[0]['kind'], g1[0]['id']), (22, 1500000005))
        self.assertEqual(p.item_count(22, 1500000005), 1)
        # Second clear must not grant again
        g2 = jp_compat.award_special_first_clears(p, '9000405')
        self.assertEqual(g2, [])
        self.assertEqual(p.item_count(22, 1500000005), 1)

        # GL-1074 Corundum Helm materials fallback on GL-1066 final mission (10660804)
        c1 = jp_compat.award_special_first_clears(p, '10660804')
        self.assertEqual(len(c1), 4)
        for mat_id in (1209001433, 1209001434, 1209001435, 1209001436):
            self.assertEqual(p.item_count(20, mat_id), 140)
        self.assertEqual(jp_compat.award_special_first_clears(p, '10660804'), [])

    def test_03_vengeful_963_and_991_unique_unit_tracker_idempotent(self):
        p = _fresh_player()
        # Clear 9630101 with 5 distinct units -> reaches threshold 5 (reward 21:1100000264:1)
        u_batch1 = ['100000102', '100000202', '100000302', '100000403', '100000503']
        jp_compat.award_unit_series_challenges(p, '9630101', party_unit_ids=u_batch1)
        st = p.data['vengeful_clears']['9630101']
        self.assertEqual(len(st['units']), 5)
        self.assertIn('963010100', st['claimed'])
        self.assertEqual(p.item_count(20, 1209001163), 5)  # +5 Daily Coins on 963 clear
        eq_count_1 = sum(int(e.get('count', 1)) for e in p.data['inventory']['equipment'] if str(e.get('item_id')) == '1100000264')
        self.assertEqual(eq_count_1, 1)

        # Re-clear with same 5 units -> no duplicate tier grant
        jp_compat.award_unit_series_challenges(p, '9630101', party_unit_ids=u_batch1)
        eq_count_2 = sum(int(e.get('count', 1)) for e in p.data['inventory']['equipment'] if str(e.get('item_id')) == '1100000264')
        self.assertEqual(eq_count_2, 1)

        # Clear with 5 MORE distinct units -> total 10 -> reaches 6, 8, 10 tiers!
        u_batch2 = ['201000103', '202000103', '203000103', '204000103', '205000103']
        jp_compat.award_unit_series_challenges(p, '9630101', party_unit_ids=u_batch2)
        st = p.data['vengeful_clears']['9630101']
        self.assertEqual(len(st['units']), 10)
        for tid in ('963010100', '963010101', '963010102', '963010103'):
            self.assertIn(tid, st['claimed'])

        # Area 991 (9910101) unique-unit cumulative tracking
        jp_compat.award_unit_series_challenges(p, '9910101', party_unit_ids=u_batch1 + ['201000103'])
        st991 = p.data['vengeful_clears']['9910101']
        self.assertEqual(len(st991['units']), 6)
        self.assertIn('991010100', st991['claimed'])
        self.assertIn('991010101', st991['claimed'])
        self.assertEqual(p.item_count(20, 1209001066), 5000)

    def test_04_ep_milestones_accumulate_and_award_idempotently(self):
        p = _fresh_player()
        # Area 1018 (Training with Elena, schedule 9000034)
        g1 = jp_compat.award_gl_ep_milestones(p, '10180101', area_override='1018')
        self.assertTrue(g1)
        st1 = p.data['v021_ep_progress']['9000034']
        pts1 = st1['points']
        claimed1 = len(st1['claimed'])
        self.assertGreater(pts1, 0)
        self.assertGreater(claimed1, 0)

        # 5 clears reach max_points and claim all tiers; 6th clear grants nothing more
        for _ in range(4):
            jp_compat.award_gl_ep_milestones(p, '10180101', area_override='1018')
        st5 = p.data['v021_ep_progress']['9000034']
        total_tiers = len(jp_compat._load_gl_event_milestones()['schedules']['9000034']['tiers'])
        self.assertEqual(len(st5['claimed']), total_tiers)
        g6 = jp_compat.award_gl_ep_milestones(p, '10180101', area_override='1018')
        self.assertEqual(g6, [])

        # Orphaned schedule mapped to active GL area 1019 (9000045 -> Seraph Staff 21:1100000452)
        for _ in range(5):
            jp_compat.award_gl_ep_milestones(p, '10190101', area_override='1019')
        has_seraph = any(str(e.get('item_id')) == '1100000452' for e in p.data['inventory']['equipment'])
        self.assertTrue(has_seraph)

    def test_05_gl_mission_challenge_evaluator_codes(self):
        checks = fb.CONDITION_CHECKS
        for code in ('0', '2', '4', '20', '21', '23', '63', '67', '76', '77', '122', '132',
                     '170', '171', '172', '173', '1000', '1001', '1002', '1003'):
            self.assertIn(code, checks, f'GL challenge code {code} missing')
        ctx = {
            'group_present': True,
            'native_log': {'Pqi5r1TZ': '9001:2', 's2rX7g0o': '100:1', 'qr5PoZ1W': '1:3'},
            'dead_count': 0,
            'battle_turns': {'1001': 4},
            'achievements': {'MAX_CHAIN_TURN': 25, 'MAX_ELEMENT_CHAIN_TURN': 15},
            'elapsed_seconds': 45,
        }
        self.assertTrue(checks['21'](ctx, '9001,33:0'))
        self.assertFalse(checks['21'](ctx, '9999,33:0'))
        self.assertTrue(checks['77'](ctx, '1001:5'))
        self.assertFalse(checks['77'](ctx, '1001:3'))
        self.assertTrue(checks['122'](ctx, '20'))
        self.assertTrue(checks['132'](ctx, '10'))
        self.assertTrue(checks['1000'](ctx, '60'))
        self.assertFalse(checks['1000'](ctx, '30'))

    def test_06_16_permanent_shops_no_collision_corundum_and_purchase(self):
        p = _fresh_player()
        details, products, offers = sc.catalogue()
        by_title = {d['6uvHX2JG']: d for d in details}

        # Red Star Quartz (851000004 -> 1500016 / 49943) MUST remain intact and uncollided
        rsq = by_title.get('레드 스타쿼츠 교환소')
        self.assertIsNotNone(rsq)
        self.assertEqual(rsq['3X1gLufw'], '1500016')
        self.assertEqual(rsq['fSxqkF10'], '49943')

        # EX Coin (1500316/80256) & Daily Coin (1500318/80258) merged cleanly with correct currencies
        ex_shop = by_title.get('EX 코인 상점')
        daily_shop = by_title.get('데일리 코인 상점')
        self.assertIsNotNone(ex_shop)
        self.assertIsNotNone(daily_shop)
        self.assertEqual(ex_shop['3X1gLufw'], '1500316')
        self.assertEqual(ex_shop['0GgK6ytT'], '20:1209001380')
        self.assertEqual(daily_shop['3X1gLufw'], '1500318')
        self.assertEqual(daily_shop['0GgK6ytT'], '20:1209001163')
        daily_prods = [pr for pr in products if pr['3X1gLufw'] == '1500318']
        self.assertGreaterEqual(len(daily_prods), 9)

        # All 16 permanent shops present with unique 3X1gLufw and valid BannerMst fSxqkF10 != '0'
        gl_doc = json.loads((OVERLAY_DIR / 'gl_permanent_shops.json').read_text(encoding='utf-8'))
        self.assertEqual(len(gl_doc['shops']), 16)
        all_dids = [d['3X1gLufw'] for d in details]
        self.assertEqual(len(all_dids), len(set(all_dids)), 'duplicate shop detail_id detected')
        for gshop in gl_doc['shops']:
            d = by_title.get(gshop['name'])
            self.assertIsNotNone(d, f"shop missing: {gshop['name']}")
            self.assertNotEqual(d['3X1gLufw'], '1500016', f"{gshop['name']} collided with Red Star Quartz!")
            self.assertNotEqual(d['fSxqkF10'], '0', f"{gshop['name']} has no banner ID")

        # Corundum Helm materials 1209001433..1209001436 stocked in Xenostone Shard Exchange
        xeno_shop = by_title['제노스톤 파편 교환소']
        xeno_prods = [pr for pr in products if pr['3X1gLufw'] == xeno_shop['3X1gLufw']]
        xeno_rewards = {pr['P4puB2ch'].split(':')[0] + ':' + pr['P4puB2ch'].split(':')[1]: pr for pr in xeno_prods}
        for mat_id in ('1209001433', '1209001434', '1209001435', '1209001436'):
            self.assertIn(f'20:{mat_id}', xeno_rewards)
        self.assertIn('22:1500000005', xeno_rewards)

        # Purchase a Corundum material pack from Xenostone Shard Exchange cleanly
        p.grant_item(20, 1209001426, 500)
        target_pid = xeno_rewards['20:1209001433']['jPV7Xc4N']
        out = sc.purchase({}, {'4mrD6JuA': [{'jPV7Xc4N': target_pid, 'Qy5EvcK1': '1'}]})
        self.assertIn('4owH1uT2', out)
        self.assertEqual(p.item_count(20, 1209001426), 400)
        self.assertEqual(p.item_count(20, 1209001433), 140)

        # Autosell exemption check for all CoW currencies & Corundum materials
        for cid in ('1209001426', '1209001427', '1209002133', '1209001428', '1209002019',
                    '1209001380', '1209001163', '1209001433'):
            self.assertTrue(jp_compat._is_exchange_or_currency_item(ps, cid), f'{cid} not autosell-exempt')

    def test_07_cow_35_seasons_equilibrium_meets_shop_audit(self):
        p = _fresh_player()
        cow_cfg = jp_compat._load_gl_cow_rewards()
        audit = json.loads((REPO / 'build' / 'out' / 'v021_gl_events' / 'shop_balance_audit.json').read_text(encoding='utf-8'))
        seasons = cow_cfg['seasons']
        self.assertEqual(len(seasons), 35)
        for aid, sinfo in seasons.items():
            tiers = sinfo.get('tiers') or []
            self.assertEqual(len(tiers), 5, f'CoW area {aid} must have 5 tiers')
            for t in tiers:
                jp_compat.award_cow_clear_rewards(p, t['served_mission_id'])
        # Verify 1-clear across 35 seasons covers audited shop limited costs:
        # Xenostone Shard (1209001426): 173,250 limited cost covered 100%+
        self.assertGreaterEqual(p.item_count(20, 1209001426), 173250)
        # Fractal Orb (1209001428): 35 * 1 bonus + native season milestones >= 35
        self.assertGreaterEqual(p.item_count(20, 1209001428), 35)
        # High Celestite Orb (1209002019): 35 * 2 bonus + native season milestones >= 70
        self.assertGreaterEqual(p.item_count(20, 1209002019), 70)
        # Obnixus Volt (1209002133): 35 * (2000 first + 500 repeatable) = 87,500 >= 57,050
        self.assertEqual(p.item_count(20, 1209002133), 87500)
        # Daily Coin (1209001163): 35 * 5 tiers * 5 = 875
        self.assertEqual(p.item_count(20, 1209001163), 875)
        # EX Coin (1209001380): 35 * (300+500+750+1000+1500) = 141,750
        self.assertEqual(p.item_count(20, 1209001380), 141750)
        # Every Obnixus & Xenostone shop limited cost covered 100%+ by 1-clear across 35 seasons
        for entry in audit.get('shops') or []:
            cur = str(entry.get('currency') or '')
            if not cur.startswith('20:'):
                continue
            cid = cur.split(':', 1)[1]
            if cid in ('1209001380', '1209001163'):
                continue  # EX Coin / Daily Coin are cross-mode farmable currencies
            need = int(entry.get('cost_limited_all') or 0)
            have = p.item_count(20, int(cid))
            self.assertGreaterEqual(have, need, f'{entry.get("name")} ({cid}): have {have} < limited cost {need}')

    def test_08_special_shop_smart_filtering_hides_zero_balance_gl_shops(self):
        p = _fresh_player()
        req_cat4 = {'hyKs6Sn9': [{'JV8AIH3n': '4'}]}

        # With 0 Obnixus/Xenostone currencies, Category 4 returns ONLY the 6 core pinned shops
        out0 = sc.entry({}, req_cat4)
        titles0 = [d['6uvHX2JG'] for d in out0.get('F2rNo6qf') or []]
        self.assertEqual(len(titles0), 6, f'expected 6 core Category 4 shops, got {len(titles0)}: {titles0}')
        for core_kw in ('스타쿼츠', '레이드', '레드 스타쿼츠', 'VIP', 'EX 코인', '데일리 코인'):
            self.assertTrue(
                any(core_kw in t for t in titles0),
                f'core Category 4 shop matching {core_kw!r} missing from {titles0}',
            )
        self.assertFalse(any('오브닉서스' in t or '제노스톤' in t for t in titles0))

        # Grant 1 Obnixus Drop (Frost) 20:1209001493 -> ONLY that matching exchange shop becomes visible
        p.grant_item(20, 1209001493, 1)
        out1 = sc.entry({}, req_cat4)
        titles1 = [d['6uvHX2JG'] for d in out1.get('F2rNo6qf') or []]
        self.assertEqual(len(titles1), 7, f'expected 7 Category 4 shops after Frost drop, got {titles1}')
        self.assertIn('오브닉서스 드롭 (서리) 교환소', titles1)
        self.assertEqual([t for t in titles1 if '오브닉서스' in t or '제노스톤' in t], ['오브닉서스 드롭 (서리) 교환소'])

        # Grant 1 Xenostone Shard 20:1209001426 -> ONLY Frost + Xenostone appear alongside the 6 core shops
        p.grant_item(20, 1209001426, 1)
        out2 = sc.entry({}, req_cat4)
        titles2 = [d['6uvHX2JG'] for d in out2.get('F2rNo6qf') or []]
        self.assertEqual(len(titles2), 8, f'expected 8 Category 4 shops after Frost+Xenostone, got {titles2}')
        self.assertEqual(
            set(t for t in titles2 if '오브닉서스' in t or '제노스톤' in t),
            {'오브닉서스 드롭 (서리) 교환소', '제노스톤 파편 교환소'},
        )

    def test_09_gl_units_ex_awakening_ex1_ex2_ex3_end_to_end(self):
        import shutil
        import tempfile
        import exvius_actions_shops as eas

        v020_mst = REPO / 'build' / 'out' / 'v020_gl_port' / 'static' / 'mst_decoded'
        v021_mst = REPO / 'build' / 'out' / 'v021_gl_events' / 'static' / 'mst_decoded'
        self.assertTrue(v020_mst.is_dir(), f'missing v0.2.0 mst_decoded: {v020_mst}')
        self.assertTrue(v021_mst.is_dir(), f'missing v0.2.1 mst_decoded: {v021_mst}')

        old_mst_dir = ps.MST_DIR
        old_tables = dict(ps._TABLES)
        with tempfile.TemporaryDirectory() as tmpdir:
            tmp = pathlib.Path(tmpdir)
            for src_dir in (JP_MST, v020_mst, v021_mst):
                for fp_nd in src_dir.glob('*.ndjson'):
                    dst = tmp / fp_nd.name
                    if dst.exists():
                        dst.unlink()
                    try:
                        os.link(fp_nd, dst)
                    except OSError:
                        shutil.copy2(fp_nd, dst)
            try:
                ps.MST_DIR = str(tmp)
                ps._TABLES.clear()
                p = _fresh_player()
                p.currencies['gil'] = 99_999_999

                nv_ex_rows = ps._load_ndjson('F_NV_EX_CLASS_UP_MST.ndjson')['__rows__']
                step_by_gl = {(str(r['JPW8Vs40']), int(r['f8vk4JrD'])): r for r in nv_ex_rows}

                # Richt, Eithne (both forms), 2B, A2, Fundamental Forces, Esther, Melia, Nora: EX+0 -> EX+1 -> EX+2 -> EX+3
                target_units = (
                    ('401014907', 'Richt'),
                    ('401016507', 'Eithne'),
                    ('401016527', 'Eithne BS'),
                    ('401013807', '2B'),
                    ('401013907', 'A2'),
                    ('401016407', 'Fundamental Forces'),
                    ('401016707', '블레이드 브레이커 에스더'),
                    ('401011307', '멜리아'),
                    ('401020707', '유적 탐험가 노라'),
                )
                for uid, label in target_units:
                    master = ps.unit_mst(uid)
                    self.assertIsNotNone(master, f'{label} ({uid}) missing from F_UNIT_MST')
                    group = str(master.get('JPW8Vs40') or '0')
                    self.assertNotEqual(group, '0', f'{label} ({uid}) has no EX group')
                    unit = p.grant_unit(int(uid))
                    self.assertEqual(int(unit.get('nv_ex_level') or 0), 0)

                    for target_lv in (1, 2, 3):
                        step = step_by_gl.get((group, target_lv))
                        self.assertIsNotNone(step, f'{label} ({uid}) missing EX+{target_lv} step')
                        cost_csv = str(step.get('KCk8u0am') or '')
                        for part in filter(None, cost_csv.split(',')):
                            k_s, id_s, cnt_s = part.strip().split(':')[:3]
                            p.grant_item(int(k_s), int(id_s), int(cnt_s))
                        req = {
                            '14vWb7kX': [{
                                'og2GHy49': str(unit['instance_id']),
                                'KCk8u0am': cost_csv,
                                'Knra4I19': '0',
                            }]
                        }
                        out = eas.unit_ex_class_up({}, req)
                        self.assertIn('14vWb7kX', out, f'{label} EX+{target_lv} missing response')
                        self.assertEqual(
                            int(unit.get('nv_ex_level') or 0),
                            target_lv,
                            f'{label} ({uid}) failed to reach EX+{target_lv}',
                        )
            finally:
                ps.MST_DIR = old_mst_dir
                ps._TABLES.clear()
                ps._TABLES.update(old_tables)

    def test_10_cow_clear_switch_fresh_and_retroactive_backfill(self):
        import shutil
        import tempfile

        v020_mst = REPO / 'build' / 'out' / 'v020_gl_port' / 'static' / 'mst_decoded'
        v021_mst = REPO / 'build' / 'out' / 'v021_gl_events' / 'static' / 'mst_decoded'
        old_mst_dir = ps.MST_DIR
        old_tables = dict(ps._TABLES)
        with tempfile.TemporaryDirectory() as tmpdir:
            tmp = pathlib.Path(tmpdir)
            for src_dir in (JP_MST, v020_mst, v021_mst):
                for fp_nd in src_dir.glob('*.ndjson'):
                    dst = tmp / fp_nd.name
                    if dst.exists():
                        dst.unlink()
                    try:
                        os.link(fp_nd, dst)
                    except OSError:
                        shutil.copy2(fp_nd, dst)
            try:
                ps.MST_DIR = str(tmp)
                ps._TABLES.clear()

                sw_98 = ps.mission_open_switch('98000018')
                sw_71 = ps.mission_open_switch('71030101')
                self.assertIsNotNone(sw_98)
                self.assertIsNotNone(sw_71)
                pos_98 = ps.switch_position(sw_98)
                pos_71 = ps.switch_position(sw_71)
                self.assertIsNotNone(pos_98)
                self.assertIsNotNone(pos_71)
                self.assertEqual(pos_98[0], '101')
                self.assertEqual(pos_71[0], '101')

                # 1. Fresh CoW mission clear turns ON its type-101 clear switch bit
                p1 = _fresh_player()
                self.assertNotIn(pos_98[1], p1.switches.get('101', set()))
                p1.clear_mission('98000018')
                self.assertIn(pos_98[1], p1.switches.get('101', set()))

                # 2. Retroactive backfill from cleared_missions (without prior switch bits) via serve_switches
                from ffbe_config import SWITCH_TYPE_FIELD, SWITCH_BITS_FIELD
                p2 = _fresh_player()
                p2.data['progress']['cleared_missions'] = ['98000018', '71030101']
                p2.switches['101'] = set()
                out = fp.serve_switches({'8J1R5PXG': []}, '75fYdNxq')
                self.assertIn(pos_98[1], p2.switches.get('101', set()))
                self.assertIn(pos_71[1], p2.switches.get('101', set()))
                rows = out.get('8J1R5PXG') or []
                row_101 = next((r for r in rows if str(r.get(SWITCH_TYPE_FIELD)) == '101'), None)
                self.assertIsNotNone(row_101)
                # Verify both switch bits are set to 1 in the served MSB-first hex container
                bits_hex = row_101[SWITCH_BITS_FIELD]
                for bit_idx in (pos_98[1], pos_71[1]):
                    nibble = int(bits_hex[bit_idx // 4], 16)
                    self.assertTrue(
                        (nibble >> (3 - (bit_idx % 4))) & 1,
                        f'bit {bit_idx} not set in served container',
                    )
            finally:
                ps.MST_DIR = old_mst_dir
                ps._TABLES.clear()
                ps._TABLES.update(old_tables)

    def test_11_gl_brave_insignias_gil_shop_unlimited_and_purchasable(self):
        p = _fresh_player()
        p.currencies['gil'] = 100_000
        _, products, _ = sc.catalogue()
        labels = sc.labels()
        gil_by_rew = {
            ':'.join(pr['P4puB2ch'].split(':')[:2]): pr
            for pr in products if pr['3X1gLufw'] == '1500059'
        }
        for iid, expected_ko in (
            ('1209001274', '초월한 영웅들의 브레이브'),
            ('1209001294', '연합군의 브레이브'),
        ):
            key = f'20:{iid}'
            self.assertIn(key, gil_by_rew, f'{key} missing from Gil Shop')
            pr = gil_by_rew[key]
            self.assertEqual(pr['e4mG8jTc'], '5000')
            self.assertEqual(pr['uYcL8IQ1'], '-1')
            self.assertEqual(labels[pr['jPV7Xc4N']]['name'], expected_ko)
            before = p.item_count(20, int(iid))
            out = sc.purchase({}, {'4mrD6JuA': [{'jPV7Xc4N': pr['jPV7Xc4N'], 'Qy5EvcK1': '3'}]})
            self.assertIn('4owH1uT2', out)
            self.assertEqual(p.item_count(20, int(iid)), before + 3)
        self.assertEqual(p.currencies['gil'], 100_000 - 5000 * 6)


class TestHomeQuest5TabWindow(unittest.TestCase):
    def test_01_all_5_tabs_beginner_8_and_character_16_groups(self):
        _fresh_player()
        out = fp.serve_sp_challenge({}, 'MTf2j9aK')
        schedules = {str(r[fp.SP_GROUP_ID]): r for r in out.get(fp.SP_CHALLENGE_SCHEDULE_TAG, [])}

        # Verify all 5 dispType/resetType/persistent tab combos exist
        # Tab 0 Regular: (0, 1, 0), Tab 1 Event: (0, 0, 1), Tab 2 Beginner: (3, 0, 0),
        # Tab 3 Permanent: (0, 0, 0), Tab 4 Character: (5, 0, 0)
        flags_seen = {(r[jp_compat.DISP_TYPE], r[jp_compat.RESET_TYPE], r[jp_compat.PERSISTENT]) for r in schedules.values()}
        for tab_name, expected in jp_compat.TAB_FLAGS.items():
            self.assertIn(expected, flags_seen, f'tab {tab_name} flags {expected} missing')

        # Beginner tab (dispType='3'): exact 8 cards including 6005 and 9001
        beginner_gids = [gid for gid, r in schedules.items() if r[jp_compat.DISP_TYPE] == '3']
        self.assertEqual(
            set(beginner_gids),
            {'1001', '6005', '9001', '91001', '91002', '91003', '91004', '92001'},
        )

        # Character tab (dispType='5'): exact 16 groups (9 JP + 7 GL)
        char_gids = [gid for gid, r in schedules.items() if r[jp_compat.DISP_TYPE] == '5']
        expected_jp_char = {'5289', '5572', '6002', '6003', '6004', '6007', '6008', '6009', '6010'}
        expected_gl_char = {'99003', '99070', '99071', '99072', '99073', '99083', '99088'}
        self.assertEqual(set(char_gids), expected_jp_char | expected_gl_char)
        self.assertEqual(len(char_gids), 16)

        # All 32 GL groups / 553 rows present in info rows
        listed_qids = {str(r[fp.SP_CHALLENGE_ID]) for r in out.get(fp.SP_CHALLENGE_INFO_TAG, [])}
        sp_v021 = json.loads((REPO / 'build/out/v021_gl_events/quests_ko/sp_challenge_v021.json').read_text('utf-8'))
        for row in sp_v021['rows']:
            self.assertIn(str(row['V36ygRYs']), listed_qids)

    def test_02_korean_1turn_chain_cond65_and_panel_full_clear_bonus(self):
        p = _fresh_player()
        idx = fp._quest_index()
        # Korean '1턴' chain quests scored as 'turn'
        self.assertEqual(idx['9908919'].get('chain'), ('all', 'turn'))
        self.assertEqual(idx['9908921'].get('chain'), ('element', 'turn'))

        # Condition 65 (group clear count): clearing 5 quests in group 5572 satisfies 557201 (65:55720:5572, max 5)
        self.assertEqual(fp.player_progress('557201', idx['557201']), 0)
        counters = p.data.setdefault('quest_progress', {}).setdefault('counters', {})
        for qid in ('557218', '557219', '557220', '557221', '557222'):
            counters[fp._progress_key('claimed', '5572', qid)] = 1
        self.assertEqual(fp.player_progress('557201', idx['557201']), 5)

        # Condition 65 (GL mission target honoring gl_remap: clearing 71000101 satisfies 98000018 and vice versa)
        p.data.setdefault('progress', {}).setdefault('cleared_missions', []).append('98000018')
        meta_65_gl = {'family': 'spchallenge', 'schedule': '92002', 'cond': '65', 'param': '71000101', 'max': 1}
        self.assertEqual(fp.player_progress('test_gl65', meta_65_gl), 1)

        # Panel 9/9 full-clear completion bonus on Rookie Panel II (91002 -> full_clear_reward 50:1:2500 Lapis)
        g_rows = fp.sp_challenge_tables()['groups']['91002']
        self.assertEqual(len(g_rows), 9)
        # Mark first 8 as already claimed, and 9th as progress-complete ready to claim
        for r in g_rows[:-1]:
            qid = str(r['V36ygRYs'])
            counters[fp._progress_key('claimed', '91002', qid)] = 1
        last_qid = str(g_rows[-1]['V36ygRYs'])
        last_mx = int(idx[last_qid]['max'])
        counters[fp._progress_key('spchallenge', '91002', last_qid)] = last_mx

        lapis_before = p.currencies['lapis_free']
        last_rew = fp._quest_reward(last_qid)
        last_lapis = sum(int(r['count']) for r in last_rew if int(r['kind']) == 50)
        claim_body = json.dumps({
            fp.SP_CHALLENGE_CLAIM_GROUP: [{
                fp.SP_SCHEDULE_ID: fp.sp_schedule_id('91002'),
                fp.SP_GROUP_ID: '91002',
                fp.SP_CHALLENGE_ID: last_qid,
            }]
        })
        out = fp.claim_sp_challenge({}, fp.SP_CHALLENGE_CLAIM_REQUEST, claim_body)
        self.assertIn('J3pAG0I5', out)
        # Must include both the 9th quest's lapis (if any) AND the 2500 full-clear panel bonus
        self.assertEqual(p.currencies['lapis_free'], lapis_before + last_lapis + 2500)
        self.assertEqual(p.progress_value(fp._progress_key('claimed_full', '91002', 'all')), 1)

        # Re-claiming must NOT re-grant the 2500 full-clear bonus
        lapis_after = p.currencies['lapis_free']
        fp.claim_sp_challenge({}, fp.SP_CHALLENGE_CLAIM_REQUEST, claim_body)
        self.assertEqual(p.currencies['lapis_free'], lapis_after)


class TestNightly63fde6beRegressions(unittest.TestCase):
    def test_01_gil_shop_doors_seal_keys_and_colosseum_and_companion_and_1x4(self):
        p = _fresh_player()
        # 1. Gil shop (1500059) still contains Door units & Seal Room keys
        details, products, _ = sc.catalogue()
        gil_prods = {pr['P4puB2ch'].split(':')[0] + ':' + pr['P4puB2ch'].split(':')[1]
                     for pr in products if pr['3X1gLufw'] == '1500059'}
        self.assertIn('10:903001101', gil_prods)
        self.assertIn('20:500000001', gil_prods)

        # 2. Colosseum Grade 3 JP masters intact & Arena orb bypass works
        rnd_mst = ps._load_ndjson('F_CLSM_ROUND_MST.ndjson', 'LiQ36UFf')
        self.assertNotIn('30501', rnd_mst)
        self.assertEqual(rnd_mst['30405']['1x4bG2J8'], '27:900020101:1:100:1')

        # 3. Chamber of Challenges 1x4bG2J8 + v0.2.1 mission end pipeline coexists cleanly
        p.data.setdefault('exvius_repeat', {})['attempt'] = {
            'mid': '9000405', 'status': 'pending', 'cleared': False,
        }
        res_spec = {'09HRWXDf': [{'Wdi3MAs2': '0', 'S4U09svH': '0'}]}
        out = er.repeat_challenge_rewards(res_spec, '9000405', _clear_req('9000405', cleared=True))
        self.assertEqual(p.item_count(22, 1500000005), 1)
        self.assertIn('REB5tAL9', out['09HRWXDf'][0])

        # 4. 5-tab Self-Companion constants (999990001..999990005) intact in jp_friends
        self.assertTrue(hasattr(jp_friends, 'SELF_COMPANION_IDS') or hasattr(jp_friends, 'install'))


class TestEquipGrowMuguBugFixes(unittest.TestCase):
    """End-to-end Item World (무구강화) regression tests for Rainbow Whip & JP/v0.2.0/v0.2.1 weapons."""

    def test_01_rainbow_whip_314001500_worn_ghost_locks_and_full_10f_loop(self):
        import tempfile
        import ffbe_pipeline as fpipe
        import jp_equip_grow as eg

        p = _fresh_player()
        # Ensure at least 2 units: u0 in active story deck 0, u1 off-party.
        while len(p.data['roster']) < 2:
            p.grant_unit('100000102')
        u0 = p.data['roster'][0]
        u1 = p.data['roster'][1]
        u0_id = str(u0['instance_id'])
        u1_id = str(u1['instance_id'])
        p.data['party']['active_deck'] = 0
        p.data['party']['decks'][0]['members'] = [{'member_type': 0, 'disp_order': 0, 'instance_id': u0_id}]

        # Player owns 1 copy of Rainbow Whip (한여름의 채찍, 314001500) referenced in ALL ghost/special locations:
        #   - off-party roster unit u1 (base + Brave Shift form), hidden as {} from client by per-deck projection
        #   - special party '11' (CoW/DV 6-unit party, skipped by libgame removeUnitEquipFromAllPartyTypeWithRequest)
        #   - special party '4' (Item World party deck_equips)
        whip = '314001500'
        p.grant_equipment(int(whip), 1)
        u1.setdefault('equipment', {})['1'] = whip
        u1.setdefault('shift_equipment', {})['1'] = whip
        p.special_party('11').setdefault('deck_equips', {}).setdefault('0', {})[u0_id] = {
            'equipment': {'1': whip, '2': '0', '3': '0', '4': '0', '5': '0', '6': '0'},
            'shift_equipment': {'1': whip, '2': '0', '3': '0', '4': '0', '5': '0', '6': '0'},
        }
        p.special_party('4').setdefault('deck_equips', {}).setdefault('0', {})[u0_id] = {
            'equipment': {'1': whip, '2': '0', '3': '0', '4': '0', '5': '0', '6': '0'},
        }

        # Select via RQ5BjDE0 and start Floor 1 with op J1YX9kmM='0' (tests '0' fallback to st['selected']).
        ea.HANDLERS['RQ5BjDE0']({}, {'b7Ay4Ju8': [{'Na7YM2v4': whip, '2A6fYiEC': ''}]})
        start1 = ea.HANDLERS['BSq28mwY']({}, {'jQsE54Iz': [{'qo3PECw6': '7860101', 'J1YX9kmM': '0'}]})
        self.assertNotIn('bCf65yoK', start1)
        self.assertEqual(len(start1.get('uRZxw78i') or []), 1)
        cid = start1['uRZxw78i'][0]['XjLm3Y0r']
        self.assertEqual(start1['uRZxw78i'][0]['J1YX9kmM'], whip)
        self.assertEqual(start1['uRZxw78i'][0]['cEVau7d8'], '0')
        # All worn ghost references stripped cleanly, and plain stock decremented 1 -> 0.
        self.assertEqual(u1['equipment']['1'], '0')
        self.assertEqual(u1['shift_equipment']['1'], '0')
        self.assertEqual(p.special_party('11')['deck_equips']['0'][u0_id]['equipment']['1'], '0')
        self.assertEqual(p.special_party('11')['deck_equips']['0'][u0_id]['shift_equipment']['1'], '0')
        self.assertEqual(p.special_party('4')['deck_equips']['0'][u0_id]['equipment']['1'], '0')
        self.assertEqual(eg._worn_equip_counts(p).get(whip, 0), 0)

        # Complete all 10 floors (1F..10F): battle end -> ability lottery -> pick/replace -> auto-finish.
        for floor in range(1, 11):
            mid = str(7860100 + floor)
            if floor > 1:
                st_out = ea.HANDLERS['BSq28mwY']({}, {'jQsE54Iz': [{'qo3PECw6': mid}]})
                self.assertNotIn('bCf65yoK', st_out)
            end_out = fpipe.credit_mission_rewards(
                json.dumps({'jQsE54Iz': [{'qo3PECw6': mid}], '09HRWXDf': [{'f6M1cJgk': '5001:1'}]}),
                {'09HRWXDf': [{}]},
            )
            cands = end_out['5yLD4dYI'][0]['UJz5QED2'].split(',')
            self.assertEqual(len(cands), 3)
            if floor == 10:
                self.assertTrue(any(int(c.split(':')[0]) in (eg.RARE, eg.UNIQUE) for c in cands))
            pick_aid = cands[0].split(':')[-1]
            cur_slots = eg.parse_slots(eg.eg_state(p)['run']['ex_learn'])
            ability_arg = f'24:{pick_aid},24:{cur_slots[2]}:2' if all(cur_slots) else f'24:{pick_aid}'
            fix_out = ea.HANDLERS['k8ew94DN']({}, {'YEFfeo27': [{'1Zsh27mS': ability_arg, '6tSP4s8J': '0', 'a1bk2rmo': '1'}]})

        self.assertIsNone(eg.eg_state(p)['run'])
        self.assertEqual(fix_out['uRZxw78i'][0]['cEVau7d8'], '1')
        final_slots = eg.parse_slots(eg.eg_state(p)['custom'][cid]['ex_learn'])
        self.assertEqual(len([a for a in final_slots if a > 0]), 3)

        # Save & reload forged custom Rainbow Whip and verify coherence + equip + wire MBPCGT84 non-pollution.
        ea.HANDLERS['pB3st6Tg']({}, {'Er92Kdhm': [{'xBi3L6yR': '1', 'r21y0YzS': '0', '93Y6evuT': f'{u0_id}:1-{cid}@2-0'}]})
        with tempfile.TemporaryDirectory() as tmp:
            save_path = pathlib.Path(tmp) / 'mugu_rainbow_whip.json'
            save_path.write_text(json.dumps(ps._serialise(p.data)), encoding='utf-8')
            reloaded = ps.PlayerState.load(str(save_path), mode='ephemeral')
            self.assertEqual(ps.state_coherence_issues(reloaded.data), [])
            self.assertEqual(reloaded.data['roster'][0]['equipment']['1'], cid)
            self.assertEqual(reloaded.data['exvius_equip_grow']['custom'][cid]['base_item_id'], whip)
            self.assertNotIn(cid, {r['J1YX9kmM'] for r in reloaded.groups()['MBPCGT84']})
            # jp_compat reward projection must also never leak custom IDs into wire MBPCGT84.
            proj = jp_compat._project_reward_groups_to_reply(reloaded, [{'kind': 21, 'id': 301000200, 'count': 1}], {})
            self.assertNotIn(cid, {r['J1YX9kmM'] for r in proj.get('MBPCGT84', [])})

        # Re-enhancing an existing custom weapon also strips stale special['11'] worn references.
        p.special_party('11').setdefault('deck_equips', {}).setdefault('0', {})[u0_id] = {
            'equipment': {'1': cid, '2': '0', '3': '0', '4': '0', '5': '0', '6': '0'},
        }
        p.data['orbs']['equip_grow']['point'] = 10
        re_start = ea.HANDLERS['BSq28mwY']({}, {'jQsE54Iz': [{'qo3PECw6': '7860101', 'J1YX9kmM': cid}]})
        self.assertNotIn('bCf65yoK', re_start)
        self.assertEqual(p.special_party('11')['deck_equips']['0'][u0_id]['equipment']['1'], '0')

    def test_02_multi_copy_preserves_active_member_and_refuses_unowned_in_korean(self):
        import jp_equip_grow as eg

        p = _fresh_player()
        while len(p.data['roster']) < 2:
            p.grant_unit('100000102')
        u0 = p.data['roster'][0]
        u1 = p.data['roster'][1]
        u0_id = str(u0['instance_id'])
        p.data['party']['active_deck'] = 0
        p.data['party']['decks'][0]['members'] = [{'member_type': 0, 'disp_order': 0, 'instance_id': u0_id}]

        # 2 copies owned: u0 (active member) wears 1, u1 (off-party ghost) wears 1.
        # Taking 1 copy into Item World strips u1's ghost copy and keeps u0's active copy intact.
        whip = '314001500'
        p.grant_equipment(int(whip), 2)
        u0.setdefault('equipment', {})['1'] = whip
        u1.setdefault('equipment', {})['1'] = whip
        res = ea.HANDLERS['BSq28mwY']({}, {'jQsE54Iz': [{'qo3PECw6': '7860101', 'J1YX9kmM': whip}]})
        self.assertNotIn('bCf65yoK', res)
        self.assertEqual(u0['equipment']['1'], whip)
        self.assertEqual(u1['equipment']['1'], '0')
        rem = next(r['count'] for r in p.data['inventory']['equipment'] if str(r['item_id']) == whip)
        self.assertEqual(rem, 1)

        # Unowned valid weapon and bogus equipment ID still refuse cleanly in Korean without spending orbs.
        p2 = _fresh_player()
        orbs_before = p2.orb_view('equip_grow')[0]
        for bad_id in ('314001500', '999999999', '0'):
            err = ea.HANDLERS['BSq28mwY']({}, {'jQsE54Iz': [{'qo3PECw6': '7860101', 'J1YX9kmM': bad_id}]})
            self.assertIn('bCf65yoK', err)
            self.assertEqual(err['bCf65yoK'][0]['Wk1v6upb'], '선택한 장비를 사용할 수 없습니다.')
            self.assertEqual(p2.orb_view('equip_grow')[0], orbs_before)

    def test_03_all_v021_weapons_audit_and_gl_v020_v021_categories_1_to_16(self):
        import shutil
        import tempfile
        import ffbe_pipeline as fpipe
        import jp_equip_grow as eg

        v21_mst = REPO / 'build' / 'out' / 'v021_gl_events' / 'static' / 'mst_decoded'
        v20_mst = REPO / 'build' / 'out' / 'v020_gl_port' / 'static' / 'mst_decoded'
        self.assertTrue((v21_mst / 'F_EQUIP_ITEM_MST.ndjson').is_file())
        self.assertTrue((v20_mst / 'F_EQUIP_ITEM_MST.ndjson').is_file())

        jp_ids = {
            json.loads(line)['J1YX9kmM']
            for line in (JP_MST / 'F_EQUIP_ITEM_MST.ndjson').read_text(encoding='utf-8').splitlines()
            if line.strip()
        }
        v20_ids = {
            json.loads(line)['J1YX9kmM']
            for line in (v20_mst / 'F_EQUIP_ITEM_MST.ndjson').read_text(encoding='utf-8').splitlines()
            if line.strip()
        }

        old_mst_dir = ps.MST_DIR
        with tempfile.TemporaryDirectory() as tmpdir:
            tmp = pathlib.Path(tmpdir)
            for src_dir in (JP_MST, v20_mst, v21_mst):
                for fp_nd in src_dir.glob('*.ndjson'):
                    dst = tmp / fp_nd.name
                    if dst.exists():
                        dst.unlink()
                    try:
                        os.link(fp_nd, dst)
                    except OSError:
                        shutil.copy2(fp_nd, dst)
            try:
                ps.MST_DIR = str(tmp)
                equips = eg._equip_table(ps)
                self.assertEqual(len(equips), 4301)
                all_cats = {str(c) for c in eg.ALL_CATEGORIES}

                by_weapon_cat: dict[int, list[str]] = {c: [] for c in range(1, 17)}
                gl_v20_weapons: list[str] = []
                gl_v21_weapons: list[str] = []
                for eid, row in equips.items():
                    self.assertTrue(eid.isascii() and eid.isdigit(), f'non-digit equip id: {eid}')
                    eid_int = int(eid)
                    self.assertLess(eid_int, eg.CUSTOM_OFFSET, f'equip {eid} collides with CUSTOM_OFFSET')
                    self.assertFalse(
                        eg.LEGACY_CUSTOM_MIN <= eid_int < eg.LEGACY_CUSTOM_MAX,
                        f'equip {eid} overlaps legacy custom range',
                    )
                    cat = str(row.get('8DZGF4Nn') or '')
                    self.assertIn(cat, all_cats, f'equip {eid} category {cat!r} missing from ALL_CATEGORIES')
                    if cat.isdigit() and 1 <= int(cat) <= 16:
                        by_weapon_cat[int(cat)].append(eid)
                        if eid not in jp_ids:
                            if eid in v20_ids:
                                gl_v20_weapons.append(eid)
                            else:
                                gl_v21_weapons.append(eid)

                # Verify every weapon category 1..16 is populated and both v0.2.0 & v0.2.1 GL weapons exist.
                for cat_no in range(1, 17):
                    self.assertGreater(len(by_weapon_cat[cat_no]), 0, f'weapon category {cat_no} empty')
                self.assertGreater(len(gl_v20_weapons), 0)
                self.assertGreater(len(gl_v21_weapons), 0)

                # End-to-end Mugu test across all 16 weapon categories + Rainbow Whip + v0.2.0 GL STMR + v0.2.1 GL Event weapons.
                samples = [by_weapon_cat[c][0] for c in range(1, 17)]
                for extra_id in ('314001500', '1100000815', '1100000047', gl_v20_weapons[0], gl_v21_weapons[0]):
                    if extra_id not in samples:
                        samples.append(extra_id)

                for weapon_id in samples:
                    p = _fresh_player()
                    p.grant_equipment(int(weapon_id), 1)
                    # Also equip it on roster[0] so auto-unequip path is exercised on every sample!
                    p.data['roster'][0].setdefault('equipment', {})['1'] = weapon_id
                    start_out = ea.HANDLERS['BSq28mwY']({}, {'jQsE54Iz': [{'qo3PECw6': '7860101', 'J1YX9kmM': weapon_id}]})
                    self.assertNotIn('bCf65yoK', start_out, f'weapon {weapon_id} refused on Mugu start: {start_out.get("bCf65yoK")}')
                    cid = start_out['uRZxw78i'][0]['XjLm3Y0r']
                    self.assertGreaterEqual(int(cid), eg.CUSTOM_OFFSET)
                    end_out = fpipe.credit_mission_rewards(
                        json.dumps({'jQsE54Iz': [{'qo3PECw6': '7860101'}], '09HRWXDf': [{}]}),
                        {'09HRWXDf': [{}]},
                    )
                    pick_aid = end_out['5yLD4dYI'][0]['UJz5QED2'].split(',')[0].split(':')[-1]
                    fix_out = ea.HANDLERS['k8ew94DN']({}, {'YEFfeo27': [{'1Zsh27mS': f'24:{pick_aid}', '6tSP4s8J': '1', 'a1bk2rmo': '1'}]})
                    self.assertEqual(fix_out['uRZxw78i'][0]['cEVau7d8'], '1')
                    self.assertEqual(eg.eg_state(p)['custom'][cid]['base_item_id'], weapon_id)
                    self.assertEqual(ps.state_coherence_issues(p.data), [])
            finally:
                ps.MST_DIR = old_mst_dir
                eg._equip_table(ps)


class TestV021ConcurrencyAndMuguSyncPolish(unittest.TestCase):
    def test_01_serve_switches_20_thread_concurrent_stress_no_race(self):
        import threading

        p = _fresh_player()
        locked_positions = {
            ps.switch_position(sid)
            for sid in jp_compat.STORY_LOCKED
            if ps.switch_position(sid) is not None
        }
        for stype, idx in locked_positions:
            p.switches.setdefault(str(stype), set()).discard(int(idx))

        n_threads = 20
        iters = 30
        barrier = threading.Barrier(n_threads + 1)
        errors: list[BaseException] = []
        err_lock = threading.Lock()

        def worker():
            try:
                barrier.wait(timeout=5.0)
                for _ in range(iters):
                    out = fp.serve_switches({'8J1R5PXG': []}, 'x5Unqg2d')
                    if not isinstance(out, dict):
                        raise AssertionError(f'unexpected serve_switches result: {out!r}')
            except BaseException as exc:
                with err_lock:
                    errors.append(exc)

        def direct_granter():
            try:
                barrier.wait(timeout=5.0)
                for k in range(iters):
                    p.grant_switch('101', 90000 + k)
            except BaseException as exc:
                with err_lock:
                    errors.append(exc)

        threads = [threading.Thread(target=worker) for _ in range(n_threads)]
        threads.append(threading.Thread(target=direct_granter))
        for t in threads:
            t.start()
        for t in threads:
            t.join(timeout=15.0)
            self.assertFalse(t.is_alive(), 'serve_switches stress thread deadlocked')

        self.assertEqual(errors, [], f'concurrent serve_switches raised: {errors[:3]}')
        # Locked Vortex story switches must remain un-granted by serve_switches.
        for stype, idx in locked_positions:
            self.assertNotIn(int(idx), p.switches.get(str(stype), set()))
        # Non-serve_switches thread grants must all be captured accurately.
        for k in range(iters):
            self.assertIn(90000 + k, p.switches.get('101', set()))

    def test_02_tfa_start_atomic_orb_order_preserves_worn_gear_and_refunds_on_failure(self):
        p = _fresh_player()
        u0 = p.data['roster'][0]
        u0_id = str(u0['instance_id'])
        weapon = '314001500'
        p.grant_equipment(int(weapon), 1)
        u0.setdefault('equipment', {})['1'] = weapon
        p.special_party('4').setdefault('deck_equips', {}).setdefault('0', {})[u0_id] = {
            'equipment': {'1': weapon, '2': '0', '3': '0', '4': '0', '5': '0', '6': '0'},
        }

        # Simulate orb spend failure after orb_view passes: worn gear & inventory must remain untouched.
        orig_spend = p.spend_orbs
        p.spend_orbs = lambda family, count=1, now=None: False
        try:
            err = ea.HANDLERS['BSq28mwY']({}, {'jQsE54Iz': [{'qo3PECw6': '7860101', 'J1YX9kmM': weapon}]})
        finally:
            p.spend_orbs = orig_spend
        self.assertIn('bCf65yoK', err)
        self.assertEqual(err['bCf65yoK'][0]['Wk1v6upb'], '무구강화 오브가 부족합니다.')
        self.assertEqual(u0['equipment']['1'], weapon)
        self.assertEqual(p.special_party('4')['deck_equips']['0'][u0_id]['equipment']['1'], weapon)
        rem = next(r['count'] for r in p.data['inventory']['equipment'] if str(r['item_id']) == weapon)
        self.assertEqual(rem, 1)

        # Unowned valid weapon: spend_orbs runs then _take_base_equip fails -> orb point & anchor refunded cleanly.
        p2 = _fresh_player()
        p2.data['orbs']['equip_grow'] = {'point': 7, 'anchor_utc': '2026-12-01T00:00:00Z'}
        snap_before = copy.deepcopy(p2.data['orbs']['equip_grow'])
        p2.dirty = False
        err2 = ea.HANDLERS['BSq28mwY']({}, {'jQsE54Iz': [{'qo3PECw6': '7860101', 'J1YX9kmM': weapon}]})
        self.assertIn('bCf65yoK', err2)
        self.assertEqual(err2['bCf65yoK'][0]['Wk1v6upb'], '선택한 장비를 사용할 수 없습니다.')
        self.assertEqual(p2.data['orbs']['equip_grow'], snap_before)
        self.assertFalse(p2.dirty)

    def test_03_tfa_start_emits_refreshed_2Vpt4r6j_on_active_deck_strip(self):
        p = _fresh_player()
        u0 = p.data['roster'][0]
        u0_id = str(u0['instance_id'])
        weapon = '314001500'
        p.grant_equipment(int(weapon), 1)
        p.data['party']['active_deck'] = 0
        p.data['party']['decks'][0]['members'] = [{'member_type': 0, 'disp_order': 0, 'instance_id': u0_id}]
        u0.setdefault('equipment', {})['1'] = weapon
        sp4 = p.special_party('4')
        sp4['decks'][0]['members'] = [{'member_type': 0, 'disp_order': 0, 'instance_id': u0_id}]
        sp4.setdefault('deck_equips', {}).setdefault('0', {})[u0_id] = {
            'equipment': {'1': weapon, '2': '0', '3': '0', '4': '0', '5': '0', '6': '0'},
        }

        res = ea.HANDLERS['BSq28mwY']({}, {'jQsE54Iz': [{'qo3PECw6': '7860101', 'J1YX9kmM': weapon}]})
        self.assertNotIn('bCf65yoK', res)
        self.assertIn('2Vpt4r6j', res)
        self.assertIn('TJ9eL80N', res)
        row4 = next(r for r in res['2Vpt4r6j'] if str(r.get('og2GHy49')) == u0_id)
        self.assertNotIn(weapon, row4['93Y6evuT'])
        self.assertIn('1-0', row4['93Y6evuT'])
        row1 = next(r for r in res['TJ9eL80N'] if str(r.get('og2GHy49')) == u0_id)
        self.assertNotIn(weapon, row1['93Y6evuT'])
        self.assertIn('1-0', row1['93Y6evuT'])

        # Full reply projection via apply_to_reply also preserves the refreshed 2Vpt4r6j node.
        proj = p.apply_to_reply(res, reply_id='BSq28mwY')
        self.assertIn('2Vpt4r6j', proj)
        proj_row4 = next(r for r in proj['2Vpt4r6j'] if str(r.get('og2GHy49')) == u0_id)
        self.assertNotIn(weapon, proj_row4['93Y6evuT'])


class TestDragonKingRealmAndBahamut(unittest.TestCase):
    """End-to-end verification of all 7 Realm of the Dragon King (1920101..1920801) & Bahamut fixes."""

    MIDS = ('1920101', '1920201', '1920301', '1920401', '1920501', '1920601', '1920701', '1920801')

    def test_01_fix1_cyclic_8_zone_1IfDqR4n_across_all_64_mappings(self):
        _fresh_player()
        for mid in self.MIDS:
            rows, is_story = jp_compat._mission_multi_scene_resources(mid)
            self.assertFalse(is_story)
            by_prog = {}
            for r in rows:
                by_prog.setdefault(str(r['0G7J2vfD']), []).append(r)
            self.assertEqual(sorted(by_prog.keys()), [str(i) for i in range(8)])
            start = int(mid[4]) - 1
            for prog in range(8):
                zone = ((start + prog) % 8) + 1
                grp = by_prog[str(prog)]
                self.assertEqual([r['pJ56sAEo'] for r in grp if r['dX0SkK3j'] == '200'], [f'183010{zone}00.cpk'])
                exp_sc = ['18301080101.cpk', '183030101.cpk'] if zone == 8 else [f'183010{zone}0101.cpk']
                self.assertEqual([r['pJ56sAEo'] for r in grp if r['dX0SkK3j'] == '300'], exp_sc)
                self.assertTrue(any(r['dX0SkK3j'] == '400' for r in grp))

        # Pipeline integration: jnw49dUq receives cyclic 1IfDqR4n
        req = json.dumps({'1zTjkp5B': [{'6uIYE15X': '1920301'}], 'jQsE54Iz': [{'qo3PECw6': '1920301'}]})
        out = cs.reply_pipeline({'1IfDqR4n': [{'qo3PECw6': '1920301'}]}, reply_id='jnw49dUq', plaintext=req, mid='1920301', spec_key='jnw49dUq')
        p0_maps = [r['pJ56sAEo'] for r in out['1IfDqR4n'] if r['0G7J2vfD'] == '0' and r['dX0SkK3j'] == '200']
        p5_scenes = [r['pJ56sAEo'] for r in out['1IfDqR4n'] if r['0G7J2vfD'] == '5' and r['dX0SkK3j'] == '300']
        self.assertEqual(p0_maps, ['183010300.cpk'])
        self.assertEqual(p5_scenes, ['18301080101.cpk', '183030101.cpk'])

    def test_02_fix2_shadow_bahamut_jr7jzci2_and_immediate_carry_sync(self):
        p = _fresh_player()
        expected_keys = {'ja07xgLF', '2fY1IomW', 'Z0EN6jSh', 'xqartN26', '6Yc4RkdM', '9BetM2Ds', 'MZn8LC6H', 'g4voc2Aw', 'Vf5DGw07'}
        for rid in ('jnw49dUq', '29JRaDbd', 'BSq28mwY'):
            req = json.dumps({'jQsE54Iz': [{'qo3PECw6': '1920101'}]})
            spec = {'JR7jZci2': [{'ja07xgLF': '1110401', '2fY1IomW': '111040414'}]} if rid == '29JRaDbd' else ({'JR7jZci2': []} if rid == 'BSq28mwY' else {})
            out = cs.reply_pipeline(spec, reply_id=rid, plaintext=req, mid='1920101', spec_key=rid)
            jr = out.get('JR7jZci2') or []
            sb = {r['ja07xgLF']: r for r in jr if str(r.get('ja07xgLF', '')).startswith('1920')}
            self.assertEqual(set(sb.keys()), {f'1920{i}01' for i in range(1, 8)}, rid)
            # Cross-zone lookup: entering from 1920101 and fighting Zone 2 Shadow Bahamut (scenarioBattleId=1920201 / group 192080139)
            z2_row = sb['1920201']
            self.assertEqual(z2_row['2fY1IomW'], '192080139')
            self.assertEqual(z2_row['9BetM2Ds'], '20:106210100:1:100')
            for i in range(1, 8):
                row = sb[f'1920{i}01']
                self.assertEqual(set(row.keys()), expected_keys)
                self.assertEqual(row['2fY1IomW'], str(192080137 + i))
                self.assertEqual(row['xqartN26'], '407031005')
                self.assertEqual(row['Z0EN6jSh'], '1')
                self.assertEqual(row['6Yc4RkdM'], '1')
                self.assertEqual(row['9BetM2Ds'], '20:106210100:1:100')
                self.assertEqual((row['MZn8LC6H'], row['g4voc2Aw'], row['Vf5DGw07']), ('', '', ''))

        # Crediting Rat Tail (106210100) on MissionEnd immediately syncs carry_items + 0dNXQa3R/nE7pV2wr
        self.assertEqual(p.item_count(20, 106210100), 0)
        p.data['exvius_repeat'] = {'attempt': {'mid': '1920101', 'status': 'pending', 'cleared': False}}
        end_req = json.dumps({
            'jQsE54Iz': [{'qo3PECw6': '1920101'}],
            '09HRWXDf': [{'Wdi3MAs2': '100', 'S4U09svH': '100', 'xF9Sr1a6': '20:106210100:1'}],
        })
        end_out = cs.reply_pipeline({'09HRWXDf': [{}], '8J1R5PXG': []}, reply_id='JiglLZx6', plaintext=end_req, mid='1920101', spec_key='JiglLZx6')
        self.assertEqual(p.item_count(20, 106210100), 1)
        self.assertIn('0dNXQa3R', end_out)
        self.assertIn('nE7pV2wr', end_out)
        carry_csv = end_out['nE7pV2wr'][0]['jsvoa0I2']
        self.assertIn('106210100:1', carry_csv)

        # Consuming Tent (106000100) & Rat Tail (106210100) via j5JHKq6S syncs inventory & carry_items immediately
        p.grant_item(20, 106000100, 2)
        p.set_carry_items([
            {'disp_order': 0, 'item_id': 106210100, 'count': 1},
            {'disp_order': 1, 'item_id': 106000100, 'count': 1},
        ])
        upd_req = {
            'jQsE54Iz': [{'qo3PECw6': '1920101'}],
            'nE7pV2wr': [{'jsvoa0I2': '0:106210100:0,1:106000100:0'}],
        }
        upd_out = ea.HANDLERS['j5JHKq6S']({}, upd_req)
        self.assertEqual(p.item_count(20, 106210100), 0)
        self.assertEqual(p.item_count(20, 106000100), 1)
        self.assertIn('0dNXQa3R', upd_out)
        self.assertIn('nE7pV2wr', upd_out)
        self.assertNotIn('106210100', upd_out['nE7pV2wr'][0]['jsvoa0I2'])

    @staticmethod
    def _bit_is_on(hex_str: str, idx: int) -> bool:
        k, rem = divmod(idx, 4)
        return k < len(hex_str) and bool(int(hex_str[k], 16) & (8 >> rem))

    def test_03_fix3_bahamut_1star_grant_switch_sync_and_save_repair(self):
        import tempfile
        from ffbe_config import SWITCH_TYPE_FIELD, SWITCH_BITS_FIELD
        # Path A: client pushes 82015101 (type 822, idx 2) on MissionEnd from entry zone 1920101
        p1 = _fresh_player()
        self.assertFalse(p1.owns_beast(15))
        p1.data['exvius_repeat'] = {'attempt': {'mid': '1920101', 'status': 'pending', 'cleared': False}}
        req_push = json.dumps({
            'jQsE54Iz': [{'qo3PECw6': '1920101', 'dIPkNn61': '82015101'}],
            '09HRWXDf': [{'Wdi3MAs2': '0', 'S4U09svH': '0'}],
        })
        out1 = cs.reply_pipeline({'09HRWXDf': [{}], '8J1R5PXG': []}, reply_id='JiglLZx6', plaintext=req_push, mid='1920101', spec_key='JiglLZx6')
        self.assertTrue(p1.owns_beast(15))
        b1 = p1.beast_entry(15)
        self.assertEqual((int(b1['rarity']), int(b1['level'])), (1, 1))
        pos_820 = ps.switch_position('82015100')
        self.assertIn(pos_820[1], p1.switches.get(pos_820[0], set()))
        self.assertIn('gP9TW2Bf', out1)
        self.assertTrue(any(str(r.get('Iwfx42Wo')) == '15' for r in out1['gP9TW2Bf']))
        sw_820 = next((r for r in out1.get('8J1R5PXG', []) if str(r.get(SWITCH_TYPE_FIELD)) == '820'), None)
        self.assertIsNotNone(sw_820)
        self.assertTrue(self._bit_is_on(sw_820[SWITCH_BITS_FIELD], pos_820[1]))

        # Path B (negative guard): exiting 1920801 via normal map exit (10171100) WITHOUT defeating
        # 1★ Bahamut (82015101 OFF) must NOT prematurely grant Bahamut 1★!
        p2 = _fresh_player()
        p2.data['exvius_repeat'] = {'attempt': {'mid': '1920801', 'status': 'pending', 'cleared': False}}
        req_1920801 = json.dumps({
            'jQsE54Iz': [{'qo3PECw6': '1920801'}],
            '09HRWXDf': [{'Wdi3MAs2': '0', 'S4U09svH': '0'}],
        })
        out2 = cs.reply_pipeline({'09HRWXDf': [{}], '8J1R5PXG': []}, reply_id='JiglLZx6', plaintext=req_1920801, mid='1920801', spec_key='JiglLZx6')
        self.assertFalse(p2.owns_beast(15))
        self.assertNotIn(pos_820[1], p2.switches.get(pos_820[0], set()))
        self.assertFalse(any(str(r.get('Iwfx42Wo')) == '15' for r in (out2.get('gP9TW2Bf') or [])))

        # Path C: Save-load self-repair + no downgrade of 2★ Bahamut
        p3 = _fresh_player()
        pos_822 = ps.switch_position('82015101')
        p3.grant_switch(*pos_822)
        self.assertFalse(p3.owns_beast(15))
        with tempfile.TemporaryDirectory() as td:
            sp = pathlib.Path(td) / 'state.json'
            sp.write_text(json.dumps(ps._serialise(p3.data)), encoding='utf-8')
            reloaded = ps.PlayerState.load(str(sp), mode='live')
        self.assertTrue(reloaded.owns_beast(15))
        self.assertIn(pos_820[1], reloaded.switches.get(pos_820[0], set()))
        # Already-owned 2★ Bahamut must never be downgraded
        reloaded.grant_beast(15, rarity=2, level=25)
        self.assertFalse(jp_compat._sync_bahamut_1star(reloaded))
        self.assertEqual((int(reloaded.beast_entry(15)['rarity']), int(reloaded.beast_entry(15)['level'])), (2, 25))

    def test_04_fix4_unified_37_field_treasures_across_all_8_entries(self):
        import exvius_field_treasures as ft
        from ffbe_config import SWITCH_TYPE_FIELD, SWITCH_BITS_FIELD
        p = _fresh_player()
        # All 37 DK chests minus the 2 GL-only recipe chests (192040106/192070106) pruned by jp_valid_ids = 35 JP-valid chests
        fix = jp_compat._exploration_fix()['mission_treasures']
        all_37 = {tid for m in self.MIDS for tid in fix.get(m, ())}
        self.assertEqual(len(all_37), 37)
        expected_valid = all_37 & set(ft.catalogue())
        self.assertEqual(len(expected_valid), 35)
        for mid in self.MIDS:
            req = json.dumps({'1zTjkp5B': [{'6uIYE15X': mid}], 'jQsE54Iz': [{'qo3PECw6': mid}]})
            out = cs.reply_pipeline({}, reply_id='jnw49dUq', plaintext=req, mid=mid, spec_key='jnw49dUq')
            tids = {str(r['4tNM5fGC']) for r in (out.get('pDFgB3i0') or [])}
            self.assertEqual(tids, expected_valid, f'{mid} expected unified Dragon King chests')
            # Must span all 7 outer zones (not truncated to entry zone's 5 chests)
            for z in range(1, 8):
                self.assertIn(f'1920{z}0101', tids)

        # Opening a zone-3 chest (192030101, switch 40166001) must remain opened when entering from 1920101 or 1920801
        p.data.setdefault('exvius_field_treasures', []).append('192030101')
        sw_pos = ps.switch_position('40166001')
        for entry_mid in ('1920101', '1920201', '1920801'):
            req = json.dumps({'1zTjkp5B': [{'6uIYE15X': entry_mid}], 'jQsE54Iz': [{'qo3PECw6': entry_mid}]})
            out = cs.reply_pipeline({}, reply_id='jnw49dUq', plaintext=req, mid=entry_mid, spec_key='jnw49dUq')
            sw_row = next((r for r in out.get('8J1R5PXG', []) if str(r.get(SWITCH_TYPE_FIELD)) == sw_pos[0]), None)
            self.assertIsNotNone(sw_row, entry_mid)
            self.assertTrue(self._bit_is_on(sw_row[SWITCH_BITS_FIELD], sw_pos[1]), f'chest bit missing on {entry_mid}')

    def test_05_fix5_21_harvest_points_19301_to_19321_served(self):
        _fresh_player()
        jp_compat._HARVEST_DATA = None  # force fresh read from disk
        hp_doc = jp_compat._harvest_catalogue()
        dk_ids = {int(e['id']) for e in hp_doc.get('points', []) if 19301 <= int(e['id']) <= 19321}
        self.assertEqual(dk_ids, set(range(19301, 19322)))
        for mid in self.MIDS:
            req = json.dumps({'1zTjkp5B': [{'6uIYE15X': mid}], 'jQsE54Iz': [{'qo3PECw6': mid}]})
            out = cs.reply_pipeline({}, reply_id='jnw49dUq', plaintext=req, mid=mid, spec_key='jnw49dUq')
            hv = out.get('vM21k0do') or []
            served_ids = {int(r['N3hB0CwE']) for r in hv}
            self.assertEqual(served_ids, set(range(19301, 19322)), f'{mid} harvest points mismatch')
            for r in hv:
                self.assertTrue(str(r.get('1Fa7rL5R') or '').startswith('20:'))

    def test_06_fix6_rare_monsters_included_in_all_8_encounter_pools(self):
        expected_rares = {f'1920801{n}' for n in range(45, 51)}
        excluded_scen = {'192080101', '192080133', '192080151', *(f'1920801{n}' for n in range(38, 45))}
        ref_pool, _ = jp_compat.exploration_pool('1920801')
        self.assertEqual(len(ref_pool), 41)
        self.assertTrue(expected_rares <= set(ref_pool))
        self.assertFalse(excluded_scen & set(ref_pool))
        for mid in self.MIDS:
            pool, _ = jp_compat.exploration_pool(mid)
            self.assertEqual(pool, ref_pool, f'{mid} encounter pool diverges from 1920801')

    def test_07_fix7_ephemeral_shadow_bahamut_flags_reset_between_runs(self):
        from ffbe_config import SWITCH_TYPE_FIELD, SWITCH_BITS_FIELD
        p = _fresh_player()
        ephem_positions = [ps.switch_position(s) for s in jp_compat._DRAGON_KING_EPHEMERAL_SWITCHES]
        self.assertEqual(len(ephem_positions), 7)
        for stype, idx in ephem_positions:
            self.assertEqual(stype, '103')
            p.grant_switch(stype, idx)
        # Keep an unrelated type-103 switch ON to verify we never wipe unrelated progress
        p.grant_switch('103', 10)

        # Mid-run Tvq54dx6 must NOT clear ephemeral boss flags (Shadow Bahamut stays defeated in current run)
        tvq_req = {'0jqUZuT1': [{'dIPkNn61': '10164002'}]}
        ea.HANDLERS['Tvq54dx6']({}, tvq_req)
        self.assertIn(ephem_positions[0][1], p.switches.get('103', set()))

        # Fresh jnw49dUq entry clears all 7 ephemeral flags and emits type-103 container with them OFF
        req_start = json.dumps({'1zTjkp5B': [{'6uIYE15X': '1920101'}], 'jQsE54Iz': [{'qo3PECw6': '1920101'}]})
        out_start = cs.reply_pipeline({}, reply_id='jnw49dUq', plaintext=req_start, mid='1920101', spec_key='jnw49dUq')
        for _, idx in ephem_positions:
            self.assertNotIn(idx, p.switches.get('103', set()))
        self.assertIn(10, p.switches.get('103', set()))
        row_103 = next((r for r in out_start.get('8J1R5PXG', []) if str(r.get(SWITCH_TYPE_FIELD)) == '103'), None)
        self.assertIsNotNone(row_103)
        for _, idx in ephem_positions:
            self.assertFalse(self._bit_is_on(row_103[SWITCH_BITS_FIELD], idx))
        # Unrelated bit 10 still ON in wire container
        self.assertTrue(self._bit_is_on(row_103[SWITCH_BITS_FIELD], 10))

        # MissionEnd exit of Dragon King also clears newly pushed ephemeral flags
        p.data['exvius_repeat'] = {'attempt': {'mid': '1920201', 'status': 'pending', 'cleared': False}}
        req_end = json.dumps({
            'jQsE54Iz': [{'qo3PECw6': '1920201', 'dIPkNn61': '10164002,10165003'}],
            '09HRWXDf': [{'Wdi3MAs2': '0', 'S4U09svH': '0'}],
        })
        out_end = cs.reply_pipeline({'09HRWXDf': [{}], '8J1R5PXG': []}, reply_id='JiglLZx6', plaintext=req_end, mid='1920201', spec_key='JiglLZx6')
        for _, idx in ephem_positions:
            self.assertNotIn(idx, p.switches.get('103', set()))
        self.assertIn(10, p.switches.get('103', set()))
        end_103 = next((r for r in out_end.get('8J1R5PXG', []) if str(r.get(SWITCH_TYPE_FIELD)) == '103'), None)
        self.assertIsNotNone(end_103)
        for _, idx in ephem_positions:
            self.assertFalse(self._bit_is_on(end_103[SWITCH_BITS_FIELD], idx))

        # Mid-exploration resume (BSq28mwY -> jnw49dUq) preserves in-run Shadow Bahamut flags
        p.grant_switch(*ephem_positions[0])
        req_res = json.dumps({'1zTjkp5B': [{'6uIYE15X': '1920101'}], 'jQsE54Iz': [{'qo3PECw6': '1920101'}]})
        cs.reply_pipeline({}, reply_id='BSq28mwY', plaintext=req_res, mid='1920101', spec_key='BSq28mwY')
        cs.reply_pipeline({}, reply_id='jnw49dUq', plaintext=req_res, mid='1920101', spec_key='jnw49dUq')
        self.assertIn(ephem_positions[0][1], p.switches.get('103', set()))
        # Subsequent fresh 29JRaDbd clears them again
        cs.reply_pipeline({}, reply_id='29JRaDbd', plaintext=req_res, mid='1920101', spec_key='29JRaDbd')
        self.assertNotIn(ephem_positions[0][1], p.switches.get('103', set()))

    def test_07b_dk_resume_mid_does_not_survive_unrelated_request(self):
        from ffbe_config import SWITCH_TYPE_FIELD, SWITCH_BITS_FIELD
        p = _fresh_player()
        ephem_positions = [ps.switch_position(s) for s in jp_compat._DRAGON_KING_EPHEMERAL_SWITCHES]
        self.assertEqual(len(ephem_positions), 7)
        for stype, idx in ephem_positions:
            p.grant_switch(stype, idx)
        p.grant_switch('103', 10)  # unrelated switch must stay ON

        req_1920101 = json.dumps({'1zTjkp5B': [{'6uIYE15X': '1920101'}], 'jQsE54Iz': [{'qo3PECw6': '1920101'}]})
        # 1) BSq28mwY arms dk_resume_mid for 1920101
        cs.reply_pipeline({}, reply_id='BSq28mwY', plaintext=req_1920101, mid='1920101', spec_key='BSq28mwY')
        # 2) Player backs out / hits an unrelated request (e.g. Home/Shop/WorldMap) without sending jnw49dUq or 09HRWXDf
        cs.reply_pipeline({}, reply_id='6n1z4Q9X', plaintext='{}', mid='', spec_key='6n1z4Q9X')
        # 3) Later fresh jnw49dUq(1920101) MUST NOT see stale dk_resume_mid -> all 7 type-103 switches reset to 0
        out_fresh = cs.reply_pipeline({}, reply_id='jnw49dUq', plaintext=req_1920101, mid='1920101', spec_key='jnw49dUq')
        for _, idx in ephem_positions:
            self.assertNotIn(idx, p.switches.get('103', set()), f'stale dk_resume_mid kept switch idx {idx} ON')
        self.assertIn(10, p.switches.get('103', set()))
        row_103 = next((r for r in out_fresh.get('8J1R5PXG', []) if str(r.get(SWITCH_TYPE_FIELD)) == '103'), None)
        self.assertIsNotNone(row_103)
        for _, idx in ephem_positions:
            self.assertFalse(self._bit_is_on(row_103[SWITCH_BITS_FIELD], idx))
        self.assertTrue(self._bit_is_on(row_103[SWITCH_BITS_FIELD], 10))

        # 4) Verify immediate BSq28mwY(1920101) -> jnw49dUq(1920101) STILL preserves in-run flags
        for stype, idx in ephem_positions:
            p.grant_switch(stype, idx)
        cs.reply_pipeline({}, reply_id='BSq28mwY', plaintext=req_1920101, mid='1920101', spec_key='BSq28mwY')
        cs.reply_pipeline({}, reply_id='jnw49dUq', plaintext=req_1920101, mid='1920101', spec_key='jnw49dUq')
        for _, idx in ephem_positions:
            self.assertIn(idx, p.switches.get('103', set()))

    def test_08_mis_upd_carry_sync_defensive_guards_and_rm_parade_skip(self):
        p = _fresh_player()
        p.grant_item(20, 106000100, 2)
        p.set_carry_items([{'disp_order': 0, 'item_id': 106000100, 'count': 2}])

        # 1. Reject after > before (attempted count inflation)
        out_inc = ea.HANDLERS['j5JHKq6S']({}, {
            'jQsE54Iz': [{'qo3PECw6': '1920101'}],
            'nE7pV2wr': [{'jsvoa0I2': '0:106000100:5'}],
        })
        self.assertEqual(p.item_count(20, 106000100), 2)
        self.assertNotIn('nE7pV2wr', out_inc)

        # 2. Reject new item not in before carry_items
        out_new = ea.HANDLERS['j5JHKq6S']({}, {
            'jQsE54Iz': [{'qo3PECw6': '1920101'}],
            'nE7pV2wr': [{'jsvoa0I2': '0:106000100:2,1:106210100:1'}],
        })
        self.assertEqual(p.item_count(20, 106000100), 2)
        self.assertNotIn('nE7pV2wr', out_new)

        # 3. Reject duplicate disp_order
        out_dup = ea.HANDLERS['j5JHKq6S']({}, {
            'jQsE54Iz': [{'qo3PECw6': '1920101'}],
            'nE7pV2wr': [{'jsvoa0I2': '0:106000100:1,0:106000100:0'}],
        })
        self.assertEqual(p.item_count(20, 106000100), 2)
        self.assertNotIn('nE7pV2wr', out_dup)

        # 4. Reject debit exceeding owned inventory
        p.set_carry_items([{'disp_order': 0, 'item_id': 106000100, 'count': 5}])
        out_over = ea.HANDLERS['j5JHKq6S']({}, {
            'jQsE54Iz': [{'qo3PECw6': '1920101'}],
            'nE7pV2wr': [{'jsvoa0I2': '0:106000100:0'}],
        })
        self.assertEqual(p.item_count(20, 106000100), 2)
        self.assertNotIn('nE7pV2wr', out_over)

        # 5. Skip when RM or Parade snapshot-based carry mode is active
        p.set_carry_items([{'disp_order': 0, 'item_id': 106000100, 'count': 2}])
        p.data['exvius_rm'] = {'run': True}
        out_rm = ea.HANDLERS['j5JHKq6S']({}, {
            'jQsE54Iz': [{'qo3PECw6': '1920101'}],
            'nE7pV2wr': [{'jsvoa0I2': '0:106000100:1'}],
        })
        self.assertEqual(p.item_count(20, 106000100), 2)
        self.assertNotIn('nE7pV2wr', out_rm)

        p.data.pop('exvius_rm', None)
        p.data['exvius_parade'] = {'active': {'mission': '12345'}}
        out_par = ea.HANDLERS['j5JHKq6S']({}, {
            'jQsE54Iz': [{'qo3PECw6': '1920101'}],
            'nE7pV2wr': [{'jsvoa0I2': '0:106000100:1'}],
        })
        self.assertEqual(p.item_count(20, 106000100), 2)
        self.assertNotIn('nE7pV2wr', out_par)

    def test_09_cow_fix3c_ha9g5scs_killer_format_and_at_padding(self):
        # 1. Bracket killer syntax -> JP `&` syntax (matching native JP F_ABILITY_MST: '4&125,...')
        self.assertEqual(
            jbs.align_ha9g5scs_to_ops('[5, 50],-1,-1,-1,-1,-1,-1,-1,3,1', '92'),
            '5&50,-1,-1,-1,-1,-1,-1,-1,3,1',
        )
        # 2. Colon killer syntax on op 92/93/153/154 -> JP `&` syntax (without touching non-killer ops like 1024)
        self.assertEqual(
            jbs.align_ha9g5scs_to_ops('1:50,5:100,-1,-1,-1,-1,-1,-1,2,1', '93'),
            '1&50,5&100,-1,-1,-1,-1,-1,-1,2,1',
        )
        self.assertEqual(
            jbs.align_ha9g5scs_to_ops('3:30,-1,-1,-1,-1,-1,1,4,1@20000,0,100:0,800:0,5,100,1', '153@1024'),
            '3&30,-1,-1,-1,-1,-1,1,4,1@20000,0,100:0,800:0,5,100,1',
        )
        # 3. S28 901977/901978 (`2kq0BpnD='0'`, `Ha9G5sCS=''`) padded so C++ split(Ha9G5sCS,'@').size() >= len(ops)
        self.assertEqual(jbs.align_ha9g5scs_to_ops('', '0'), '0')
        self.assertEqual(jbs.align_ha9g5scs_to_ops('100', '1@2@3'), '100@0@0')
        self.assertEqual(jbs.align_ha9g5scs_to_ops('100@@200', '1@2@3'), '100@0@200')

        # 4. rewrite_gl_bundle fixes S28 901977/901978 & killer rows end-to-end
        sample_bundle = {
            'an6TB4WS': [{'qo3PECw6': '95220105', 'gou39JeI': '2'}],
            'Wp39QX52': [
                {'6E5u1xrs': '901977', '2kq0BpnD': '0', 'Ha9G5sCS': ''},
                {'6E5u1xrs': '901978', '2kq0BpnD': '0', 'Ha9G5sCS': ''},
                {'6E5u1xrs': '901200', '2kq0BpnD': '92@93', 'Ha9G5sCS': '[5, 50],-1,-1,-1,-1,-1,-1,-1,3,1@1:50,-1,-1,-1,-1,-1,-1,-1,3,1'},
            ],
        }
        rewritten = jbs.rewrite_gl_bundle(sample_bundle, '95220105')
        by_id = {r['6E5u1xrs']: r for r in rewritten['Wp39QX52']}
        self.assertEqual(by_id['901977']['Ha9G5sCS'], '0')
        self.assertEqual(by_id['901978']['Ha9G5sCS'], '0')
        self.assertEqual(
            by_id['901200']['Ha9G5sCS'],
            '5&50,-1,-1,-1,-1,-1,-1,-1,3,1@1&50,-1,-1,-1,-1,-1,-1,-1,3,1',
        )

    def test_10_multi_scene_surgical_overrides_no_unintended_mission_changes(self):
        # Verify DCInside #118162 fix: 1214001 (114215), 1940115 (6034012), 6056018, ALL 1,984 F_MAP_EVENT_MST rows,
        # AND ALL multi-scene F_MISSION_MST rows (0 unintended changes vs 1b8176f8 baseline).
        old_mst = ps.MST_DIR
        old_cache = (jp_compat._MAP_EVENT_RES_CACHE, jp_compat._MISSION_MULTI_RES_CACHE)
        new_override_keys = ('550411006.cpk', '554141108.cpk', '555070801.cpk')
        try:
            ps.MST_DIR = str(JP_MST)
            jp_compat._MAP_EVENT_RES_CACHE = None
            jp_compat._MISSION_MULTI_RES_CACHE = None

            def _pair_by_progress(rows):
                out = {}
                for r in rows:
                    if r.get('dX0SkK3j') in ('200', '300'):
                        out.setdefault(str(r['0G7J2vfD']), []).append((r['dX0SkK3j'], r['pJ56sAEo']))
                return out

            # 1214001 (Season 2 에너지 추출 시설): progress 1 must pair 550411006.cpk with 550411100.cpk (not drop it!)
            p1214 = _pair_by_progress(jp_compat._map_event_resources('1214001'))
            self.assertEqual(p1214['0'], [('200', '550420500.cpk'), ('300', '550420501.cpk')])
            self.assertEqual(p1214['1'], [('200', '550411100.cpk'), ('300', '550411006.cpk')])

            # 1940115 & mission 6034012 (Season 4 격랑의 해안): progress 0 must pair 554141108.cpk with 554140200.cpk
            for rows in (jp_compat._map_event_resources('1940115'), jp_compat._mission_multi_scene_resources('6034012')[0]):
                p1940 = _pair_by_progress(rows)
                self.assertEqual(p1940['0'], [('200', '554140200.cpk'), ('300', '554141108.cpk')])
                self.assertEqual(p1940['1'], [('200', '554140100.cpk'), ('300', '554140109.cpk')])

            # 6056018 (Season 5 라스트배틀2): progress 2 must pair 555070801.cpk with explicit override 555070500.cpk
            p6056 = _pair_by_progress(jp_compat._mission_multi_scene_resources('6056018')[0])
            self.assertEqual(p6056['0'], [('200', '555070600.cpk'), ('300', '555070601.cpk')])
            self.assertEqual(p6056['1'], [('200', '555070700.cpk'), ('300', '555070701.cpk')])
            self.assertEqual(p6056['2'], [('200', '555070500.cpk'), ('300', '555070801.cpk')])

            # Full scan of all 1,984 F_MAP_EVENT_MST rows + all multi-scene F_MISSION_MST rows vs 1b8176f8 baseline
            def _snapshot_all(missions_dict):
                jp_compat._MAP_EVENT_RES_CACHE = None
                jp_compat._MISSION_MULTI_RES_CACHE = None
                map_events, resources = jp_compat._load_resource_lookup()
                me_snap = {}
                multi_events = 0
                for eid, row in map_events.items():
                    if eid == '__rows__' or not isinstance(row, dict):
                        continue
                    rows = jp_compat._map_event_resources(eid)
                    me_snap[eid] = rows
                    maps, scenes, _ = jp_compat._resolve_assets(str(row.get('q4f9IdMs') or '').split(','), resources)
                    if len(scenes) >= 2:
                        multi_events += 1
                mi_snap = {}
                for mid, row in missions_dict.items():
                    if mid == '__rows__' or not isinstance(row, dict):
                        continue
                    rows, is_story = jp_compat._mission_multi_scene_resources(mid)
                    if rows:
                        mi_snap[mid] = (rows, is_story)
                return me_snap, multi_events, mi_snap

            missions_jp = ps._load_ndjson('F_MISSION_MST.ndjson', 'qo3PECw6')
            cur_me, multi_cnt, cur_mi = _snapshot_all(missions_jp)
            self.assertEqual(len(cur_me), 1984)
            self.assertEqual(multi_cnt, 40)
            self.assertGreaterEqual(len(cur_mi), 114)

            # Verify 0 dropped maps across all 40 multi-scene F_MAP_EVENT_MST rows
            map_events, resources = jp_compat._load_resource_lookup()
            for eid, row in map_events.items():
                if eid == '__rows__' or not isinstance(row, dict):
                    continue
                maps, scenes, _ = jp_compat._resolve_assets(str(row.get('q4f9IdMs') or '').split(','), resources)
                if len(scenes) < 2:
                    continue
                used = {r['pJ56sAEo'] for r in cur_me[eid] if r.get('dX0SkK3j') == '200'}
                for m in maps:
                    self.assertIn(m['pJ56sAEo'], used, f'F_MAP_EVENT_MST {eid} dropped map {m["pJ56sAEo"]}')

            # Compare against 1b8176f8 baseline (without the 3 surgical overrides)
            saved = {k: jp_compat._SCENE_MAP_OVERRIDES.pop(k) for k in new_override_keys}
            try:
                base_me, _, base_mi = _snapshot_all(missions_jp)
            finally:
                jp_compat._SCENE_MAP_OVERRIDES.update(saved)

            changed_me = {eid for eid in cur_me if cur_me[eid] != base_me[eid]}
            changed_mi = {mid for mid in cur_mi if cur_mi[mid] != base_mi.get(mid)}
            self.assertEqual(changed_me, {'1214001', '1940115'})
            self.assertEqual(changed_mi, {'6034012', '6056018'})
        finally:
            ps.MST_DIR = old_mst
            jp_compat._MAP_EVENT_RES_CACHE, jp_compat._MISSION_MULTI_RES_CACHE = old_cache

    def test_11_rb_matching_dgg4cy0f_never_returns_none_and_clears_stale_active(self):
        import jp_arena
        import exvius_actions_arena as eaa
        import exvius_arena as ar

        p = _fresh_player()
        jp_arena.install()

        # 1. Invalid target with spec=None (as capture_server sends for DgG4Cy0F / mn5cHaJ0) must NOT return None or bare {}
        res_bad = ea.HANDLERS['DgG4Cy0F'](None, {'N7Bd3IuL': [{'fP8Nv0KZ': 'bad'}]})
        self.assertIsInstance(res_bad, dict)
        self.assertTrue(res_bad, 'DgG4Cy0F refusal must not return bare {}')
        self.assertIn('DW0rgk3C', res_bad)

        # 1b. Empty plaintext ("") with spec=None through reply_pipeline must NEVER return None or bare {}
        res_empty_pt = cs.reply_pipeline(None, reply_id='DgG4Cy0F', plaintext='', mid=None, spec_key='DgG4Cy0F')
        self.assertIsInstance(res_empty_pt, dict)
        self.assertTrue(res_empty_pt, 'DgG4Cy0F with empty plaintext must not return bare {}')
        self.assertIn('DW0rgk3C', res_empty_pt)

        # 2. Stale active Arena battle with a different target must be cleared so matching a new rival succeeds cleanly
        entry_out = ea.HANDLERS['f8kXGWy0']({}, {})
        self.assertIn('Tr9m32i1', entry_out)
        model = ar._model()
        cands = list((model.get('candidates') or {}).keys())
        self.assertGreaterEqual(len(cands), 2)
        model['active'] = {'target': cands[0], 'rival': '1:100000102:100000102:1:100-0:10-0:10-0:10-0:10-0:10-0:1:::::0:0:1', 'summary': {'fP8Nv0KZ': cands[0]}, 'initiative': '1'}
        ar._save(model)

        req_match = {
            'yT12twnc': [{'S3rek7hC': model['season_id'], 'o8RDmSI9': model['season_id']}],
            'N7Bd3IuL': [{'fP8Nv0KZ': cands[1]}],
        }
        res_ok = ea.HANDLERS['DgG4Cy0F'](None, req_match)
        self.assertIsInstance(res_ok, dict)
        self.assertIn('DW0rgk3C', res_ok)
        self.assertEqual(res_ok['DW0rgk3C'][0]['uC8E0opI'], '1')
        self.assertEqual(res_ok['N7Bd3IuL'][0]['fP8Nv0KZ'], cands[1])


class TestFieldCharacterIdSync(unittest.TestCase):
    """Verify `LhVz6aD2.GBjEs49R` synchronization across all seasons, towns, explorations, and CPK sprites."""

    @staticmethod
    def _pipe(reply_id: str, req_obj: dict | None, mid: str | None = None, base_spec: dict | None = None) -> dict:
        spec = copy.deepcopy(base_spec) if base_spec is not None else {'LhVz6aD2': [{'9Tbns0eI': '100000001'}]}
        pt = json.dumps(req_obj) if req_obj is not None else ''
        return cs.reply_pipeline(spec, reply_id=reply_id, plaintext=pt, mid=mid, spec_key=reply_id)

    def test_01_town_in_and_out_character_ids_and_s1_reset(self):
        _fresh_player()
        # Naturia (13102) -> Lasswell 2nd ('12')
        shared_spec = {'LhVz6aD2': [{'9Tbns0eI': '100000001'}]}
        out_nat = cs.reply_pipeline(
            shared_spec, reply_id='8EYGrg76',
            plaintext=json.dumps({'JcxS6A8N': [{'Gh92V3Tx': '13102'}]}),
            mid=None, spec_key='8EYGrg76',
        )
        self.assertEqual(out_nat['LhVz6aD2'][0]['GBjEs49R'], '12')
        self.assertNotIn('GBjEs49R', shared_spec['LhVz6aD2'][0], 'must not mutate shared spec dict')

        # All 6 Raegen 2nd towns -> '18'
        for tid in ('12104', '13101', '13104', '14201', '14203', '14204'):
            out = self._pipe('8EYGrg76', {'JcxS6A8N': [{'Gh92V3Tx': tid}]})
            self.assertEqual(out['LhVz6aD2'][0]['GBjEs49R'], '18', f'Raegen town {tid}')

        # Season 3 towns -> 3rd Fina ('33')
        for tid in ('21101', '21301', '25101'):
            out = self._pipe('8EYGrg76', {'JcxS6A8N': [{'Gh92V3Tx': tid}]})
            self.assertEqual(out['LhVz6aD2'][0]['GBjEs49R'], '33', f'S3 town {tid}')

        # Season 4 town -> 4th Rain ('50')
        out_s4 = self._pipe('8EYGrg76', {'JcxS6A8N': [{'Gh92V3Tx': '40101'}]})
        self.assertEqual(out_s4['LhVz6aD2'][0]['GBjEs49R'], '50')

        # Entering S1 town right after S2 MUST explicitly reset GBjEs49R to '1'
        out_s1 = self._pipe('8EYGrg76', {'JcxS6A8N': [{'Gh92V3Tx': '1101'}]})
        self.assertEqual(out_s1['LhVz6aD2'][0]['GBjEs49R'], '1')

        # Vortex town ('9031' HUB) -> '1'
        out_hub = self._pipe('8EYGrg76', {'JcxS6A8N': [{'Gh92V3Tx': '9031'}]})
        self.assertEqual(out_hub['LhVz6aD2'][0]['GBjEs49R'], '1')

        # TownOutRequest ('sJcMPy04') -> explicit reset to '1'
        out_exit = self._pipe('sJcMPy04', {'JcxS6A8N': [{'Gh92V3Tx': '13102'}]})
        self.assertEqual(out_exit['LhVz6aD2'][0]['GBjEs49R'], '1')

    def test_02_mission_start_continue_and_resource_load(self):
        _fresh_player()
        cases = [
            ('11311506', '18'),  # S2 Raegen exploration (エネルギー変換施設・探索)
            ('11211706', '18'),  # S2 Raegen exploration (ジオールバリア発生施設・探索)
            ('11420806', '18'),  # S2 Raegen exploration (ルーンフェリア城・探索)
            ('11315101', '12'),  # S2 Leviathan (水神の座)
            ('11210105', '12'),  # S2 Lasswell exploration
            ('12510701', '33'),  # S3 exploration
            ('30870101', '33'),  # Vortex Lunatic Pandora exploration (3rd Fina)
            ('7490101', '12'),   # Vortex exploration (Lasswell 2nd)
            ('63440101', '12'),  # Vortex exploration (Lasswell 2nd)
            ('7640101', '12'),   # Glance Castle exploration (Lasswell 2nd)
            ('21010104', '50'),  # S4 Sealed Tower 4F (4th Rain)
            ('32830101', '50'),  # S5 Water Pavilion exploration (4th Rain)
            ('30420101', '1'),   # Vortex Siren's Tower (hides non-Rain -> Rain '1')
            ('1110104', '1'),    # S1 Earth Shrine exploration reset -> '1'
        ]
        for mid, expected in cases:
            out = self._pipe('29JRaDbd', {'jQsE54Iz': [{'qo3PECw6': mid}]}, mid=mid)
            self.assertEqual(out['LhVz6aD2'][0]['GBjEs49R'], expected, f'MissionStart {mid}')
            out_w = self._pipe('BSq28mwY', {'jQsE54Iz': [{'qo3PECw6': mid}]}, mid=mid)
            self.assertEqual(out_w['LhVz6aD2'][0]['GBjEs49R'], expected, f'WaveStart {mid}')
            out_c = self._pipe('LuCN4tU5', {'jQsE54Iz': [{'qo3PECw6': mid}]}, mid=mid)
            self.assertEqual(out_c['LhVz6aD2'][0]['GBjEs49R'], expected, f'MissionContinue {mid}')

        # ResourceLoad (jnw49dUq): sets GBjEs49R for known town/mission, untouched for unknown/empty loc
        out_rt = self._pipe('jnw49dUq', {'1zTjkp5B': [{'6uIYE15X': '13102'}]})
        self.assertEqual(out_rt['LhVz6aD2'][0]['GBjEs49R'], '12')
        out_rm = self._pipe('jnw49dUq', {'1zTjkp5B': [{'6uIYE15X': '11311506'}]})
        self.assertEqual(out_rm['LhVz6aD2'][0]['GBjEs49R'], '18')
        out_runk = self._pipe('jnw49dUq', {'1zTjkp5B': [{'6uIYE15X': '99999999'}]})
        self.assertNotIn('GBjEs49R', out_runk['LhVz6aD2'][0])

    def test_03_all_emitted_character_ids_exist_in_master_and_map_common_cpk(self):
        char_mst = ps._load_ndjson('F_CHARACTER_MST.ndjson', 'GBjEs49R')
        town_mst = ps._load_ndjson('F_TOWN_MST.ndjson', 'Gh92V3Tx')
        mission_mst = ps._load_ndjson('F_MISSION_MST.ndjson', 'qo3PECw6')

        emitted: set[str] = {'1'}
        emitted.update(jp_compat._WORLD_DEFAULT_CHARACTER_ID.values())
        emitted.update(jp_compat._TOWN_CHARACTER_ID_OVERRIDES.values())
        emitted.update(jp_compat._MISSION_CHARACTER_ID_OVERRIDES.values())
        for tid in town_mst:
            emitted.add(jp_compat.field_character_id_for_town(tid))
        for mid in mission_mst:
            emitted.add(jp_compat.field_character_id_for_mission(mid))

        self.assertEqual(emitted, {'1', '12', '18', '33', '50'})
        for cid in sorted(emitted):
            self.assertIn(cid, char_mst, f'GBjEs49R={cid!r} missing from F_CHARACTER_MST')

        # Verify map_character<id>.png exists inside map_common.cpk (shipped in data-001..011)
        mc_path = pathlib.Path('D:/Downloads/ffbejpdata/ffbejpdata/map_common.cpk')
        if mc_path.is_file():
            import struct
            sys.path.insert(0, str(REPO / 'tools'))
            from inspect_cpk import utf_table
            buf = bytearray(mc_path.read_bytes())
            for off_fn in (lambda: 0,):
                off = off_fn()
                sz = struct.unpack_from('<Q', buf, off + 8)[0]
                if buf[off + 16:off + 20] != b'@UTF':
                    m, t = 0x655f, 0x4115
                    for i in range(off + 16, off + 16 + sz):
                        buf[i] ^= m & 0xff
                        m = (m * t) & 0xffff
            hdr = utf_table(buf, 16)[0]
            toc = hdr['TocOffset']
            sz = struct.unpack_from('<Q', buf, toc + 8)[0]
            if buf[toc + 16:toc + 20] != b'@UTF':
                m, t = 0x655f, 0x4115
                for i in range(toc + 16, toc + 16 + sz):
                    buf[i] ^= m & 0xff
                    m = (m * t) & 0xffff
            cpk_files = {r['FileName'] for r in utf_table(buf, toc + 16)}
            for cid in sorted(emitted):
                self.assertIn(f'map_character{cid}.png', cpk_files,
                              f'map_character{cid}.png missing from map_common.cpk')


class TestV021Hotfix3EsperChamberDrops(unittest.TestCase):
    """v0.2.1-hotfix3 (#118166): verify buffed Esper chamber (마석의 방 2111101~2111107) drops."""

    def test_01_paired_esper_chambers_symmetric_buffed_totals_and_valid_item_mst(self):
        import battle_content as bc

        jp_compat.install_dungeon_key_drops(None)
        item_mst = ps._load_ndjson('F_ITEM_MST.ndjson', 'tL6G9egd')

        paired = {
            '2111104': {  # 백·흑
                '20:107003000': 20, '20:107003100': 20,
                '20:107001900': 15, '20:107002000': 15,
                '20:106210600': 60, '20:106210700': 60, '20:106210200': 40,
            },
            '2111105': {  # 녹·등
                '20:107002900': 20, '20:107003300': 20,
                '20:107001800': 15, '20:107002500': 15,
                '20:106210500': 60, '20:106210900': 60, '20:106210200': 40,
            },
            '2111106': {  # 황·청
                '20:107003200': 20, '20:107002800': 20,
                '20:107002400': 15, '20:107001700': 15,
                '20:106210800': 60, '20:106210400': 60, '20:106210200': 40,
            },
            '2111107': {  # 적·자
                '20:107002700': 20, '20:107003400': 20,
                '20:107001600': 15, '20:107002600': 15,
                '20:106210300': 60, '20:106211000': 60, '20:106210200': 40,
            },
        }
        seen_colored = set()
        for mid, expected in paired.items():
            bundle = bc.assemble(int(mid))
            rolled = fb.roll_drops(bundle, mid=mid, is_battle_bundle=True)
            rows = rolled['y35YvQjZ']
            totals = {}
            for row in rows:
                wave_keys = set()
                for tok in str(row.get('9BetM2Ds') or '').split(','):
                    if not tok.strip():
                        continue
                    ps_tok = tok.strip().split(':')
                    self.assertEqual(len(ps_tok), 4, f'{mid} token must have 4 fields: {tok!r}')
                    self.assertEqual(ps_tok[3], '100', f'{mid} expected guaranteed 100% rate: {tok!r}')
                    key = f'{ps_tok[0]}:{ps_tok[1]}'
                    self.assertNotIn(key, wave_keys, f'{mid} duplicate item {key} in single wave')
                    wave_keys.add(key)
                    self.assertIn(ps_tok[1], item_mst, f'{mid} item {ps_tok[1]} missing from F_ITEM_MST')
                    totals[key] = totals.get(key, 0) + int(ps_tok[2])
                    if ps_tok[1] != '106210200':
                        seen_colored.add(ps_tok[1])
            self.assertEqual(totals, expected, f'{mid} total drops mismatch')
            # Verify LAST_DROPS aggregation matches exact totals
            last_map = {
                f'{p[0]}:{p[1]}': int(p[2])
                for s in fb.st.LAST_DROPS[mid]
                for p in (s.split(':'),)
            }
            self.assertEqual(last_map, expected, f'{mid} LAST_DROPS mismatch')
        # All 8 supercites + 8 megacites + 8 colored esper ores = 24 unique colored items covered!
        self.assertEqual(len(seen_colored), 24)

    def test_02_lower_esper_chambers_2111101_to_2111103_buffed(self):
        import battle_content as bc

        jp_compat.install_dungeon_key_drops(None)
        item_mst = ps._load_ndjson('F_ITEM_MST.ndjson', 'tL6G9egd')

        checks = {
            '2111101': {'20:107000100': 15, '20:107000200': 10, '20:106210200': 5},
            '2111102': {
                '20:107000200': 15, '20:106210200': 10,
                **{f'20:{iid}': 5 for iid in jp_compat._ALL_8_MAGICITE_IDS},
            },
            '2111103': {
                '20:106210200': 20,
                **{f'20:{iid}': 3 for iid in jp_compat._ALL_8_MAGICITE_IDS},
                **{f'20:{iid}': 5 for iid in jp_compat._ALL_8_MEGACITE_IDS},
            },
        }
        for mid, expected in checks.items():
            bundle = bc.assemble(int(mid))
            rolled = fb.roll_drops(bundle, mid=mid, is_battle_bundle=True)
            totals = {}
            for row in rolled['y35YvQjZ']:
                wave_keys = set()
                for tok in str(row.get('9BetM2Ds') or '').split(','):
                    if not tok.strip():
                        continue
                    ps_tok = tok.strip().split(':')
                    self.assertEqual(len(ps_tok), 4)
                    key = f'{ps_tok[0]}:{ps_tok[1]}'
                    self.assertNotIn(key, wave_keys, f'{mid} duplicate {key} in single wave')
                    wave_keys.add(key)
                    self.assertIn(ps_tok[1], item_mst, f'{mid} item {ps_tok[1]} missing from F_ITEM_MST')
                    totals[key] = totals.get(key, 0) + int(ps_tok[2])
            self.assertEqual(totals, expected, f'{mid} totals mismatch')


class TestV021GLFragmentTrialsAndShop(unittest.TestCase):
    """Verify GL 310* NV/NVA fragment trial drops, fragment select exchange shop, and 6* prism exclusion."""

    def setUp(self):
        import shutil
        import tempfile
        self._old_mst_dir = ps.MST_DIR
        self._old_tables = dict(ps._TABLES)
        self._tmpdir = tempfile.TemporaryDirectory()
        tmp = pathlib.Path(self._tmpdir.name)
        v020_mst = REPO / 'build' / 'out' / 'v020_gl_port' / 'static' / 'mst_decoded'
        self.assertTrue(v020_mst.is_dir(), f'missing v0.2.0 mst_decoded: {v020_mst}')
        for src_dir in (JP_MST, v020_mst):
            for fp_nd in src_dir.glob('*.ndjson'):
                dst = tmp / fp_nd.name
                if dst.exists():
                    dst.unlink()
                try:
                    os.link(fp_nd, dst)
                except OSError:
                    shutil.copy2(fp_nd, dst)
        ps.MST_DIR = str(tmp)
        ps._TABLES.clear()
        jp_compat._FRAGMENT_TRIAL_MAP_CACHE.clear()
        sc.catalogue.cache_clear()
        sc.labels.cache_clear()

    def tearDown(self):
        ps.MST_DIR = self._old_mst_dir
        ps._TABLES.clear()
        ps._TABLES.update(self._old_tables)
        jp_compat._FRAGMENT_TRIAL_MAP_CACHE.clear()
        sc.catalogue.cache_clear()
        sc.labels.cache_clear()
        self._tmpdir.cleanup()

    def test_01_gl_fragment_trial_drops_and_no_6star_prism_mismapping(self):
        jp_compat.install_dungeon_key_drops(None)
        p = _fresh_player()
        # GL NV (401009907 -> 310000590, 401016707 -> 310001260),
        # GL NVA (401008407 -> 310000750),
        # GL 6* (401006806 Esther 6* -> prism 310000350 MUST NOT map!),
        # JP NV (100000117 -> 250026500).
        units = [
            p.grant_unit('401009907'),
            p.grant_unit('401016707'),
            p.grant_unit('401008407'),
            p.grant_unit('401006806'),
            p.grant_unit('100000117'),
        ]
        p.data['party']['active_deck'] = 0
        p.data['party']['decks'][0]['members'] = [
            {'member_type': 0, 'disp_order': i, 'instance_id': str(u['instance_id'])}
            for i, u in enumerate(units)
        ]

        for mid, expected_cnt in (('9500101', 5), ('32680101', 10)):
            drop_str = jp_compat._fragment_trial_drop(mid, p)
            parsed = {
                ps_tok[1]: int(ps_tok[2])
                for tok in drop_str.split(',')
                if tok.strip()
                for ps_tok in (tok.strip().split(':'),)
            }
            self.assertEqual(
                parsed,
                {
                    '310000590': expected_cnt,
                    '310001260': expected_cnt,
                    '310000750': expected_cnt,
                    '250026500': expected_cnt,
                },
                f'{mid} unexpected fragment trial drops: {drop_str!r}',
            )
            self.assertNotIn('310000350', parsed, '6* prism leaked into fragment trial drop')
            self.assertNotIn('106213510', parsed, 'unexpected ticket fallback when NV/NVA units exist')

            bundle = bc.assemble(mid)
            self.assertIsNotNone(bundle)
            rolled = fb.roll_drops(bundle, mid=mid, is_battle_bundle=True)
            last_map = {
                tok.split(':')[1]: int(tok.split(':')[2])
                for tok in fb.st.LAST_DROPS[mid]
            }
            self.assertEqual(last_map, parsed)

        # Party containing ONLY GL 6* (401006806) must NOT drop prism 310000350; falls back to 1 ticket
        p_only_6 = _fresh_player()
        u6 = p_only_6.grant_unit('401006806')
        p_only_6.data['party']['active_deck'] = 0
        p_only_6.data['party']['decks'][0]['members'] = [
            {'member_type': 0, 'disp_order': 0, 'instance_id': str(u6['instance_id'])}
        ]
        self.assertEqual(jp_compat._fragment_trial_drop('9500101', p_only_6), '20:106213510:1:100')

    def test_02_gl_fragment_select_shop_labels_categories_and_owned_filter(self):
        ex_rows = ps._load_ndjson('F_NV_EX_CLASS_UP_MST.ndjson')['__rows__']
        cu_rows = ps._load_ndjson('F_UNIT_CLASS_UP_MST.ndjson')['__rows__']
        ex_310 = set()
        ex_250 = set()
        for r in ex_rows:
            for part in str(r.get('KCk8u0am') or '').split(','):
                ps_tok = part.strip().split(':')
                if len(ps_tok) == 3 and ps_tok[0] == '20':
                    if ps_tok[1].startswith('310'):
                        ex_310.add(ps_tok[1])
                    elif ps_tok[1].startswith('250'):
                        ex_250.add(ps_tok[1])
        cu_310 = set()
        for r in cu_rows:
            for part in str(r.get('KCk8u0am') or '').split(','):
                ps_tok = part.strip().split(':')
                if len(ps_tok) == 3 and ps_tok[0] == '20' and ps_tok[1].startswith('310'):
                    cu_310.add(ps_tok[1])
        prism_310 = cu_310 - ex_310
        self.assertEqual(len(ex_250), 507)
        self.assertEqual(len(ex_310), 61)
        self.assertEqual(len(prism_310), 57)

        details, products, _ = sc.catalogue()
        lbls = sc.labels()
        did_by_title = {
            str(d.get('6uvHX2JG') or ''): str(d.get('3X1gLufw') or '')
            for d in details
            if str(d.get('0GgK6ytT') or '') == '20:106213510'
        }
        did_owned = did_by_title['보유 유닛']
        did_nva = did_by_title['★7→NV 각성']
        did_ffbe = did_by_title['FFBE 오리지널']
        did_collab = did_by_title['콜라보']
        frag_dids = set(did_by_title.values())

        by_did: dict[str, set[str]] = {}
        pids_by_did_iid: dict[tuple[str, str], str] = {}
        for pr in products:
            did = str(pr['3X1gLufw'])
            if did not in frag_dids:
                continue
            iid = str(pr['P4puB2ch']).split(':')[1]
            by_did.setdefault(did, set()).add(iid)
            pids_by_did_iid[(did, iid)] = str(pr['jPV7Xc4N'])

        # Owned-pool (all fragments) must have exact 507 + 61 = 568 fragments and 0 prisms
        owned_pool = by_did[did_owned]
        self.assertEqual(len(owned_pool), 568)
        self.assertTrue(ex_310.issubset(owned_pool))
        self.assertFalse(owned_pool & prism_310, '6* prisms leaked into fragment select shop')

        # All 61 GL 310* fragments must have Korean names in labels() (0 numeric fallback)
        for iid in sorted(ex_310):
            pid = pids_by_did_iid[(did_owned, iid)]
            nm = lbls[pid]['name']
            self.assertNotEqual(nm, iid, f'missing Korean label for 310* fragment {iid}')
            self.assertFalse(nm.isdigit(), f'numeric fallback label for {iid}: {nm!r}')

        # Category split: 5 GL NVA in ★7→NV 각성, remaining 56 GL NV (401*) in FFBE 오리지널, 0 in 콜라보
        gl_nva_310 = {'310000620', '310000630', '310000650', '310000660', '310000750'}
        self.assertEqual(ex_310 & by_did[did_nva], gl_nva_310)
        self.assertEqual(ex_310 & by_did[did_ffbe], ex_310 - gl_nva_310)
        self.assertFalse(ex_310 & by_did[did_collab], 'GL 401* fragments misclassified as Collab')

        # Dynamic owned-unit filter (보유 유닛) via sc.entry() & purchase flow
        p = _fresh_player()
        p.data['roster'].clear()
        p.grant_unit('401009907')  # GL NV -> 310000590
        p.grant_unit('401008407')  # GL NVA -> 310000750
        p.grant_unit('401006806')  # GL 6* -> prism 310000350 must NOT match
        out = sc.entry({}, {'hyKs6Sn9': [{'JV8AIH3n': '5'}]})
        owned_shown = {
            str(pr['P4puB2ch']).split(':')[1]
            for pr in (out.get('TPrh6Ay3') or [])
            if str(pr.get('3X1gLufw')) == did_owned
        }
        self.assertEqual(owned_shown, {'310000590', '310000750'})
        self.assertNotIn('310000350', owned_shown)

        # Purchase 5x GL 310000590 using 1 Fragment Select Ticket (20:106213510)
        p.grant_item(20, 106213510, 2)
        target_pid = pids_by_did_iid[(did_ffbe, '310000590')]
        buy_out = sc.purchase({}, {'4mrD6JuA': [{'jPV7Xc4N': target_pid, 'Qy5EvcK1': '1'}]})
        self.assertIn('4owH1uT2', buy_out)
        self.assertEqual(p.item_count(20, 106213510), 1)
        self.assertEqual(p.item_count(20, 310000590), 5)


class TestV021RegressionFixes(unittest.TestCase):
    def test_01_parse_sp_reward_string_handles_malformed_and_valid_tokens(self):
        for bad_tok in ('20:100:0:50', 'bad:token:x', '20:bad'):
            self.assertEqual(jp_compat._parse_sp_reward_string(bad_tok), [])
        expected = [{'kind': 10, 'id': 100000102, 'count': 1}]
        self.assertEqual(jp_compat._parse_sp_reward_string('10:100000102:1:100'), expected)
        self.assertEqual(
            jp_compat._parse_sp_reward_string('20:100:0:50,bad:token:x,10:100000102:1:100,20:bad'),
            expected,
        )

    def test_02_set_player_emblem_allows_valid_mst_when_owned_emblems_empty(self):
        p = _fresh_player()
        p.data.setdefault('profile', {})['owned_emblems'] = []
        p.data['profile']['player_emblem_id'] = 0
        p.dirty = False

        # `jp_compat.install(cs)` must have routed the piece handler through the guarded setter.
        self.assertTrue(
            getattr(ps.PlayerState.set_player_emblem, '_jp_emblem_fix_wrapped', False),
            'install_emblem_setting_fix() wrapper is not installed on PlayerState.set_player_emblem',
        )

        valid_eid = int(ps.emblem_mst_ids()[0])
        self.assertIsNotNone(ps.emblem_mst(valid_eid))

        self.assertTrue(p.set_player_emblem(valid_eid))
        self.assertEqual(p.data['profile']['player_emblem_id'], valid_eid)
        self.assertTrue(p.dirty)
        # The `3Ys8WPS6` projection must advertise the now-selected emblem despite owned_emblems=[].
        self.assertEqual(p.data['profile']['owned_emblems'], [valid_eid])
        self.assertIn(str(valid_eid), [r['0w6XzofV'] for r in p.emblem_rows()])

        p.dirty = False
        self.assertTrue(p.set_player_emblem(valid_eid))
        self.assertFalse(p.dirty)

        # A corrupt stored display id must not raise; a valid selection still repairs and records it.
        second_eid = next(
            (int(i) for i in ps.emblem_mst_ids()[1:] if ps.emblem_mst(int(i)) is not None),
            valid_eid,
        )
        p.data['profile']['player_emblem_id'] = 'corrupt'
        self.assertTrue(p.set_player_emblem(second_eid))
        self.assertEqual(p.data['profile']['player_emblem_id'], second_eid)
        self.assertIn(str(second_eid), [r['0w6XzofV'] for r in p.emblem_rows()])

        # Selection and ownership survive a save/load round trip through the same data dict.
        reloaded_data = json.loads(json.dumps(p.data))
        p_round = ps.PlayerState(reloaded_data, mode='live')
        self.assertEqual(p_round.data['profile']['player_emblem_id'], second_eid)
        self.assertIn(str(second_eid), [r['0w6XzofV'] for r in p_round.emblem_rows()])
        self.assertEqual(p_round.owned_emblem_ids(), p.owned_emblem_ids())

        self.assertTrue(p.set_player_emblem(0))
        self.assertEqual(p.data['profile']['player_emblem_id'], 0)
        self.assertTrue(p.dirty)

        p.dirty = False
        self.assertFalse(p.set_player_emblem(999999999))
        self.assertEqual(p.data['profile']['player_emblem_id'], 0)
        self.assertFalse(p.dirty)

        # Corrupt owned_emblems with non-int garbage must preserve valid existing IDs without loss.
        third_eid = next(
            int(i) for i in ps.emblem_mst_ids()
            if int(i) not in (10201, 10202) and ps.emblem_mst(int(i)) is not None
        )
        p.data['profile']['owned_emblems'] = [10201, 10202, 'garbage']
        p.data['profile']['player_emblem_id'] = 0
        p.dirty = False
        self.assertTrue(p.set_player_emblem(third_eid))
        self.assertTrue(p.dirty)
        self.assertEqual(p.data['profile']['player_emblem_id'], third_eid)
        self.assertEqual(p.data['profile']['owned_emblems'], [10201, 10202, third_eid])
        self.assertIn(str(third_eid), [r['0w6XzofV'] for r in p.emblem_rows()])

    def test_03_melfikya_weapon_only_categories_and_tfa_start_rejects_non_weapons(self):
        import jp_equip_grow as eg
        import jp_missing_handlers as jmh

        expected_csv = ','.join(str(c) for c in range(1, 17))
        jmh_csv = jmh._equip_grow_categories()
        self.assertEqual(jmh_csv, expected_csv)
        self.assertEqual(eg.WEAPON_CATEGORY_CSV, expected_csv)
        non_weapon_cats = {'30', '31', '40', '41', '50', '51', '52', '53', '60'}
        self.assertFalse(set(jmh_csv.split(',')) & non_weapon_cats)
        self.assertFalse(set(eg.WEAPON_CATEGORY_CSV.split(',')) & non_weapon_cats)

        p = _fresh_player()
        self.assertEqual(eg._event_info_record(ps, p)['h3N2ZU5Q'], expected_csv)

        equips = eg._equip_table(ps)
        armor_id = next(
            eid for eid, row in equips.items()
            if str((row or {}).get('8DZGF4Nn') or '') in ('50', '51', '52', '53')
        )
        acc_id = next(
            eid for eid, row in equips.items()
            if str((row or {}).get('8DZGF4Nn') or '') == '60'
        )
        orbs_before = p.orb_view('equip_grow')[0]
        for non_weapon_id in (armor_id, acc_id):
            p.grant_equipment(int(non_weapon_id), 1)
            err = ea.HANDLERS['BSq28mwY']({}, {'jQsE54Iz': [{'qo3PECw6': '7860101', 'J1YX9kmM': non_weapon_id}]})
            self.assertIn('bCf65yoK', err)
            self.assertEqual(err['bCf65yoK'][0]['Wk1v6upb'], '선택한 장비를 사용할 수 없습니다.')
            self.assertEqual(p.orb_view('equip_grow')[0], orbs_before)

    def test_04_apply_emblem_setting_normalizes_placeholder_uid_through_pipeline(self):
        import ffbe_pipeline as pl

        self.assertTrue(getattr(fp.apply_emblem_setting, '_jp_emblem_apply_wrapped', False))
        self.assertTrue(getattr(pl.apply_emblem_setting, '_jp_emblem_apply_wrapped', False))
        emblem_step = next(s for s in pl.PIPELINE if s.key == 'apply_emblem_setting')
        self.assertTrue(getattr(emblem_step.call, '_jp_emblem_apply_wrapped', False))

        # Re-invoking install_emblem_setting_fix() must be strictly idempotent.
        fp_before, pl_before, step_before = fp.apply_emblem_setting, pl.apply_emblem_setting, emblem_step.call
        jp_compat.install_emblem_setting_fix()
        self.assertIs(fp.apply_emblem_setting, fp_before)
        self.assertIs(pl.apply_emblem_setting, pl_before)
        self.assertIs(emblem_step.call, step_before)

        ld_payload = json.dumps(
            {
                'LhVz6aD2': [{'9Tbns0eI': '100000001', 'm3Wghr1j': '587197206'}],
                '3Ys8WPS6': [{'9Tbns0eI': '100000001', '0w6XzofV': '10301'}],
            },
            separators=(',', ':'),
        )

        # Direct ffbe_player.apply_emblem_setting call also normalizes placeholder '100000001'.
        p_direct = _fresh_player()
        p_direct.data.setdefault('identity', {})['user_id'] = '587197206'
        p_direct.data.setdefault('profile', {})['owned_emblems'] = []
        p_direct.data['profile']['player_emblem_id'] = 0
        direct_out = fp.apply_emblem_setting(ld_payload, {})
        self.assertEqual(p_direct.data['profile']['player_emblem_id'], 10301)
        self.assertIn('10301', [r.get('0w6XzofV') for r in (direct_out or {}).get('3Ys8WPS6', [])])

        # Full production pipeline execution for 19YwqU2T.
        p = _fresh_player()
        p.data.setdefault('identity', {})['user_id'] = '587197206'
        p.data.setdefault('profile', {})['owned_emblems'] = []
        p.data['profile']['player_emblem_id'] = 0

        out = cs.reply_pipeline({}, reply_id='19YwqU2T', plaintext=ld_payload, mid=None, spec_key='19YwqU2T')
        self.assertEqual(p.data['profile']['player_emblem_id'], 10301)
        self.assertIn('10301', [r.get('0w6XzofV') for r in (out or {}).get('3Ys8WPS6', [])])
        self.assertEqual(((out or {}).get('3oU9Ktb7') or [{}])[0].get('n69quiCJ'), '10301')

        # Foreign user id matching neither placeholder '100000001' nor LhVz6aD2 header uid must stay refused.
        foreign_payload = json.dumps(
            {
                'LhVz6aD2': [{'9Tbns0eI': '100000001', 'm3Wghr1j': '587197206'}],
                '3Ys8WPS6': [{'9Tbns0eI': '999999999', '0w6XzofV': '10201'}],
            },
            separators=(',', ':'),
        )
        refused_out = cs.reply_pipeline({}, reply_id='19YwqU2T', plaintext=foreign_payload, mid=None, spec_key='19YwqU2T')
        self.assertEqual(p.data['profile']['player_emblem_id'], 10301)
        refused_ids = [r.get('0w6XzofV') for r in (refused_out or {}).get('3Ys8WPS6', [])]
        self.assertIn('10301', refused_ids)
        self.assertNotIn('10201', refused_ids)

        # Header-matched user id (non-placeholder) is also normalized to state identity.user_id.
        hdr_match_payload = json.dumps(
            {
                'LhVz6aD2': [{'9Tbns0eI': '777777777', 'm3Wghr1j': '587197206'}],
                '3Ys8WPS6': [{'9Tbns0eI': '777777777', '0w6XzofV': '10201'}],
            },
            separators=(',', ':'),
        )
        hdr_out = cs.reply_pipeline({}, reply_id='19YwqU2T', plaintext=hdr_match_payload, mid=None, spec_key='19YwqU2T')
        self.assertEqual(p.data['profile']['player_emblem_id'], 10201)
        self.assertIn('10201', [r.get('0w6XzofV') for r in (hdr_out or {}).get('3Ys8WPS6', [])])


class TestIssue118157SplitRaidsAndBlueOrb(unittest.TestCase):
    """Verify #118157: Challenge Raid split (9812..9815) and Rain&Lasswell Blue Orb (360005400) drops/shop."""

    def test_01_split_challenge_raids_9812_to_9815_overlay_and_shared_cleanup(self):
        self.assertEqual(
            jea.shared_gl_dungeons(),
            frozenset(('90013', '90016', '90035', '900001', '900101', '900102')),
        )
        art = json.loads((OVERLAY_DIR / 'jp_event_art.json').read_text(encoding='utf-8'))['by_area']
        for aid, banner in (
            ('9812', 'event_902.png'),
            ('9813', 'event_903.png'),
            ('9814', 'event_904.png'),
            ('9815', 'event_905.png'),
        ):
            self.assertIn(aid, jea.gl_area_ids())
            self.assertEqual(jea.wire_for(aid), '53')
            self.assertEqual(art.get(aid), banner)

        for jp_aid in ('902', '903', '904', '905'):
            self.assertEqual(jea.wire_for(jp_aid), '52')
            self.assertFalse(jea.is_gl_area(jp_aid))

    def test_02_blue_orb_360005400_drops_and_gil_shop(self):
        jp_compat.install_dungeon_key_drops(None)
        p = _fresh_player()

        # 32990101 preserves FFBE 5th Brave (260000450) alongside Rain&Lasswell Blue Orb (360005400)
        b_3299 = bc.assemble('32990101')
        self.assertIsNotNone(b_3299)
        rolled = fb.roll_drops(b_3299, mid='32990101', is_battle_bundle=True)
        drops_3299 = [r.get('9BetM2Ds', '') for r in rolled['y35YvQjZ']]
        self.assertIn('20:260000450:20:100', drops_3299[0])
        self.assertIn('20:360005400:20:100', drops_3299[0])
        self.assertIn('20:260000450:20', fb.st.LAST_DROPS['32990101'])
        self.assertIn('20:360005400:20', fb.st.LAST_DROPS['32990101'])

        # 6 exploration missions carry _SPECIAL_ENHANCE_DROPS entries + JR7jZci2 scenario boss drops
        exp_mids = ('15999902', '21010101', '21010102', '21010103', '21010104', '21010202')
        for mid in exp_mids:
            self.assertEqual(jp_compat._SPECIAL_ENHANCE_DROPS.get(mid), '20:360005400:20:100')
            syn = {'y35YvQjZ': [{'qo3PECw6': mid, '6v7y3QcJ': '1', '9BetM2Ds': ''}]}
            r_syn = fb.roll_drops(syn, mid=mid, is_battle_bundle=True)
            self.assertEqual(r_syn['y35YvQjZ'][0]['9BetM2Ds'], '20:360005400:20:100')
            out_s = cs.reply_pipeline(
                {'JR7jZci2': []},
                reply_id='29JRaDbd',
                plaintext=json.dumps({'jQsE54Iz': [{'qo3PECw6': mid}]}),
                mid=mid,
                spec_key='29JRaDbd',
            )
            jr = out_s.get('JR7jZci2') or []
            self.assertTrue(any(r.get('9BetM2Ds') == '20:360005400:20:100' for r in jr), f'missing JR7jZci2 for {mid}')

        # Gil shop (1500059) stocks 20:360005400:50 unlimited and grants 50 Blue Orbs per purchase
        p.currencies['gil'] = 500_000
        _, products, _ = sc.catalogue()
        labels = sc.labels()
        gil_prods = {
            ':'.join(pr['P4puB2ch'].split(':')[:2]): pr
            for pr in products if pr['3X1gLufw'] == '1500059'
        }
        self.assertIn('20:360005400', gil_prods)
        orb_pr = gil_prods['20:360005400']
        self.assertEqual(orb_pr['P4puB2ch'], '20:360005400:50')
        self.assertEqual(orb_pr['uYcL8IQ1'], '-1')
        self.assertEqual(labels[orb_pr['jPV7Xc4N']]['name'], '레인&라스웰의 푸른 구슬 x50')
        before = p.item_count(20, 360005400)
        buy_out = sc.purchase({}, {'4mrD6JuA': [{'jPV7Xc4N': orb_pr['jPV7Xc4N'], 'Qy5EvcK1': '1'}]})
        self.assertIn('4owH1uT2', buy_out)
        self.assertEqual(p.item_count(20, 360005400), before + 50)


if __name__ == '__main__':
    unittest.main()
