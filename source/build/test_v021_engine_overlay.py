from __future__ import annotations

import contextlib
import copy
import io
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
import jp_survival  # noqa: E402
import player_state as ps  # noqa: E402

dp.MST_DIR = str(JP_MST)
ps.MST_DIR = str(JP_MST)
fp.MST_DIR = str(JP_MST)
fp.DATA_ROOT = str(JP_ENGINE)

fs.State.player = ps.PlayerState(ps.default_state(), mode='live')
jp_compat.install(cs)


def setUpModule():
    jea._LOCKED_IDS_CACHE = frozenset({'910'})


def tearDownModule():
    jea._LOCKED_IDS_CACHE = None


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
    def test_01_907_areas_25_subtabs_wire_11_to_55_contiguous_order(self):
        doc = jea.document()
        self.assertEqual(doc['version'], 2)
        areas = doc['areas']
        self.assertEqual(len(areas), 907)
        self.assertEqual(len(jea.selected_area_ids()), 907)
        self.assertEqual(len(jea.gl_area_ids()), 112)
        self.assertEqual(sum(1 for a in areas.values() if a['source'] == 'JP'), 795)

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

        self.assertEqual(
            [jea.order_for(a) for a in ('7002', '7004', '7005', '7003')],
            [1, 2, 3, 4],
        )
        self.assertEqual([jea.order_for(a) for a in ('3162', '3299')], [1, 2])
        self.assertEqual(len(by_wire[33]), 20)
        self.assertEqual([jea.order_for(a) for a in ('757', '844', '9913', '9914')], [1, 2, 3, 4])
        for aid in ('4190', '4191', '4193', '781', '782', '4570'):
            self.assertEqual(jea.wire_for(aid), '34')
        self.assertEqual(jea.wire_for('4502'), '45')
        self.assertEqual(areas['4502']['cluster_name'], '드래곤 퀘스트')
        self.assertIn('로토의 문장', areas['4502']['name'])
        self.assertEqual(jea.wire_for('6140'), '24')
        self.assertEqual(areas['6140']['cluster_name'], 'FF XII')
        self.assertIn('[FF XII]', areas['6140']['name'])

    def test_02_excluded_areas_absent_and_remapped_gl_areas_present(self):
        active = set(jea.selected_area_ids())
        excl = jea.excluded_area_ids()
        self.assertFalse(active & excl)
        for bad in ('9935', '1074', '911', '915', '9955', '920', '1011', '1012', '1014', '1015', '1016'):
            self.assertNotIn(bad, active)
            self.assertIn(bad, excl)
        self.assertNotIn('90009', jea.shared_gl_dungeons())
        for split_did in ('90002', '90003', '90004', '90005'):
            self.assertNotIn(split_did, jea.shared_gl_dungeons())
        self.assertEqual(len(jea.shared_gl_dungeons()), 6)
        self.assertIn('906', jea.document()['excluded']['gl_noise_areas'])
        self.assertNotIn('906', active)

        self.assertIn('9530', active)
        self.assertIn('9531', active)
        self.assertEqual(jea.raw_area_id('9530'), '7100')
        self.assertEqual(jea.raw_area_id('9531'), '7101')
        self.assertIn('(GL)', jea.document()['areas']['9530']['name'])
        self.assertEqual(jea.wire_for('9530'), '54')
        for remapped_id in [str(9800 + i) for i in range(12)]:
            self.assertIn(remapped_id, active)
            self.assertEqual(jea.document()['areas'][remapped_id]['source'], 'GL')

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

        self.assertEqual(len(jsr.SEAL_SERVED), 232)
        self.assertEqual(len(jsr.SEAL_TABS[3]['areas']), 88)
        self.assertEqual(len(jsr.SEAL_TABS[4]['areas']), 89)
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

        self.assertNotIn('6220', jsr.SEAL_AREAS)
        self.assertEqual(jea.wire_for('6220'), '22')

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
        expected_levels = [1, 20, 40, 60, 80]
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
            for arr_key in ('an6TB4WS', 'y35YvQjZ', '1IfDqR4n'):
                for row in bundle.get(arr_key) or ():
                    self.assertEqual(str(row['qo3PECw6']), new_mid)
            self.assertTrue(bundle.get('an6TB4WS'))
            for phase in bundle['an6TB4WS']:
                self.assertEqual(phase.get('k6Y8ysMA'), '0', f'missing/bad k6Y8ysMA in {new_mid}')
                for req_k, req_v in jbs._MISSION_PHASE_DEFAULTS.items():
                    self.assertIn(req_k, phase, f'missing an6TB4WS key {req_k} in {new_mid}')
                    self.assertEqual(phase[req_k], req_v)
            for row in bundle.get('1IfDqR4n') or ():
                self.assertNotEqual(str(row.get('gQR24kST')), '50')
                self.assertNotEqual(str(row.get('CQN15Hgr')), '50')
            part0 = bundle['bV34YIJQ'][0]
            self.assertEqual(int(part0['7wV3QZ80']), exp_lv)
            hps.append(int(part0['fh31sk7B']))
            atks.append(int(part0['9NBV1XCS']))
            for sk in bundle.get('Wp39QX52') or ():
                h = sk.get('Ha9G5sCS')
                self.assertFalse(isinstance(h, list), f'list Ha9G5sCS in {new_mid}')
                if isinstance(h, str):
                    self.assertNotIn('[', h, f'unnormalized bracket in {new_mid}: {h}')

        self.assertTrue(all(hps[i] < hps[i + 1] for i in range(4)), f'HPs not ascending: {hps}')
        self.assertTrue(all(atks[i] < atks[i + 1] for i in range(4)), f'ATKs not ascending: {atks}')

    def test_02_non_colliding_cow_9529_apex_lv99_and_ha9g5scs_and_ai_remap(self):
        b_t1 = bc.assemble('95290101')
        _fresh_player().data.setdefault('cow_levels', {})['35'] = 99
        b_t5 = bc.assemble('95290105')
        self.assertIsNotNone(b_t1)
        self.assertIsNotNone(b_t5)
        self.assertEqual(int(b_t1['bV34YIJQ'][0]['7wV3QZ80']), 1)
        self.assertEqual(int(b_t1['bV34YIJQ'][0]['fh31sk7B']), 5_300_000)
        self.assertEqual(int(b_t5['bV34YIJQ'][0]['7wV3QZ80']), 99)
        self.assertEqual(len(b_t5['bV34YIJQ']), 3)
        self.assertEqual([int(p['fh31sk7B']) for p in b_t5['bV34YIJQ']], [2_544_000_000] * 3)
        self.assertEqual(int(b_t5['bV34YIJQ'][0]['Pn5w9dfh']), 750_000)
        self.assertEqual(int(b_t5['bV34YIJQ'][0]['T8xMDAZ4']), 750_000)

        self.assertEqual(jbs.normalize_ha9g5scs([2, 4, 7]), '2&4&7')
        self.assertEqual(jbs.normalize_ha9g5scs('500,100,[2, 4, 7],0,0,1,0'), '500,100,2&4&7,0,0,1,0')
        self.assertEqual(
            jbs.normalize_ha9g5scs("[0, 0, 0, 0, 100, '0%0%0'],0,1"),
            '0&0&0&0&100&0%0%0,0,1',
        )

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
        synth_lim = {'an6TB4WS': [{'qo3PECw6': '71000101', 'gou39JeI': '2', 'k6Y8ysMA': '10'}]}
        rw_lim = jbs.rewrite_gl_bundle(synth_lim, '98000018', custom_remap)
        self.assertEqual(rw_lim['an6TB4WS'][0]['k6Y8ysMA'], '10')
        self.assertEqual(rw_lim['an6TB4WS'][0]['wTMK0x5p'], '0:0:0:0')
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
                self.assertTrue(bundle.get('an6TB4WS'))
                for phase in bundle['an6TB4WS']:
                    self.assertEqual(phase.get('DYTx1Is3'), exp_bg, f'bad BG on {sm}: {phase.get("DYTx1Is3")}')
                    self.assertNotEqual(phase.get('DYTx1Is3'), '100022')
                    self.assertIn(exp_bg, bgs_mst)
                for mrow in bundle.get('1IfDqR4n') or ():
                    self.assertEqual(mrow.get('DYTx1Is3'), exp_bg)

                if season_no < 35:
                    self.assertTrue(f1 and f2 and f1 != f2)
                    exp_sp = f2 if int(t_obj.get('min_level') or jbs._COW_TIER_START_LEVELS[tier]) >= 51 else f1
                    self.assertTrue(bundle.get('wbet57nF'))
                    for mon in bundle['wbet57nF']:
                        self.assertEqual(
                            str(mon.get('V9j8wJcC')),
                            exp_sp,
                            f'S{season_no:02d} T{tier} ({sm}) sprite mismatch',
                        )
                checked += 1
        self.assertEqual(checked, 175)

        self.assertEqual(bc.assemble('71020101')['wbet57nF'][0]['V9j8wJcC'], '900000031')
        self.assertEqual(bc.assemble('71020102')['wbet57nF'][0]['V9j8wJcC'], '900000031')
        self.assertEqual(bc.assemble('71020103')['wbet57nF'][0]['V9j8wJcC'], '900000031')
        self.assertEqual(bc.assemble('95030102')['wbet57nF'][0]['V9j8wJcC'], '900000058')
        self.assertEqual(bc.assemble('95030103')['wbet57nF'][0]['V9j8wJcC'], '900000058')
        self.assertEqual([m['V9j8wJcC'] for m in bc.assemble('95290105')['wbet57nF']], ['900000133', '900000134', '900000135'])

        p = _fresh_player()
        p.data.setdefault('exvius_tfa', {})['active'] = {
            'boss_level': 50, 'mission_id': '98000020', 'season': 1}
        self.assertEqual(bc.assemble('98000020')['wbet57nF'][0]['V9j8wJcC'], '900000017')
        p.data['exvius_tfa']['active']['boss_level'] = 51
        self.assertEqual(bc.assemble('98000020')['wbet57nF'][0]['V9j8wJcC'], '900000018')
        _fresh_player()

        osta_stats = []
        for idx, sm in enumerate(('71010101', '71010102', '71010103', '71010104', '71010105')):
            b = bc.assemble(sm)
            part = b['bV34YIJQ'][0]
            self.assertEqual(int(part['7wV3QZ80']), (1, 20, 40, 60, 80)[idx])
            osta_stats.append(tuple(int(part[tok]) for tok in ('fh31sk7B', 'PC97pWQj', '9NBV1XCS', 'Pn5w9dfh', '84FJM3PD', 'T8xMDAZ4')))
        for stat_i, stat_name in enumerate(('HP', 'MP', 'ATK', 'DEF', 'MAG', 'SPR')):
            vals = [row[stat_i] for row in osta_stats]
            self.assertTrue(all(vals[i] < vals[i + 1] for i in range(4)), f'S02 Osta {stat_name} not strictly increasing: {vals}')
        self.assertEqual(osta_stats[-1], (1_300_000_000, 75_000, 1_200, 210_000, 1_200, 210_000))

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

        self.assertGreaterEqual(len(ported_mids), 681)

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

        bad_mons = []
        bad_skills = []
        raw_mst_hits = []
        for mid in sorted(ported_mids):
            origin: dict = {}
            bundle = bc.assemble(mid, origin=origin)
            self.assertIsNotNone(bundle, f'bundle missing for ported GL mission {mid}')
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

        for cow_mid, exp_boss in (('98000022', '모르가나의 잔영'), ('95110105', '아라크-2'), ('95130105', '헤이얼')):
            piped = cs.reply_pipeline(bc.assemble(cow_mid), 'jnw49dUq', None, cow_mid, f'jnw49dUq@{cow_mid}')
            self.assertEqual(piped['wbet57nF'][0]['G4L0YIB2'], exp_boss)
            self.assertEqual(piped['bV34YIJQ'][0]['G4L0YIB2'], exp_boss)

        self.assertEqual(raw_mst_hits, [], f'raw MST_MONSTER_* tokens remained: {raw_mst_hits[:10]}')
        self.assertEqual(bad_mons, [], f'non-Korean monster names remained: {bad_mons[:10]}')
        self.assertEqual(bad_skills, [], f'non-Korean skill names remained: {bad_skills[:10]}')

    def test_05_ha9g5scs_mst_token_delimiter_guard_keeps_parser_structure(self):

        def counts(value: str) -> tuple[int, int, int, int]:
            return tuple(value.count(ch) for ch in (',', '@', '&', ':'))

        token = 'MST_MONSTER_SKILL_NAME_163480'
        ko = '어서 와, 쿠포! 같이 놀자, 쿠포!'
        self.assertEqual(jbs._load_gl_battle_text_ko()['skills_by_id']['163480'], ko)

        self.assertEqual(jbs.sanitize_ha9_text(ko), '어서 와· 쿠포! 같이 놀자· 쿠포!')
        self.assertEqual(counts(jbs.sanitize_ha9_text(ko)), counts(''))

        bundle = {
            'wbet57nF': [],
            'bV34YIJQ': [],
            'Wp39QX52': [{'6E5u1xrs': '999999', 'G4L0YIB2': 'x', 'Ha9G5sCS': ''}],
        }
        skill = bundle['Wp39QX52'][0]

        single = f'3,50,{token}'
        skill['Ha9G5sCS'] = single
        ha9 = jbs.localize_gl_battle_bundle(bundle)['Wp39QX52'][0]['Ha9G5sCS']
        self.assertNotIn('MST_', ha9)
        self.assertEqual(counts(ha9), counts(single))
        self.assertEqual(len(ha9.split('@')), len(single.split('@')))
        self.assertEqual(len(ha9.split(',')), 3)
        self.assertEqual(ha9.split(',')[:2], ['3', '50'])
        self.assertEqual(ha9.split(',')[2], '어서 와· 쿠포! 같이 놀자· 쿠포!')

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

        skill['G4L0YIB2'] = token
        out = jbs.localize_gl_battle_bundle(bundle)['Wp39QX52'][0]
        self.assertEqual(out['G4L0YIB2'], ko)

    def test_06_cow_all_35_seasons_era_scaling_monotonic_and_non_cow_untouched(self):
        cow_doc = jp_compat._load_gl_cow_rewards()
        self.assertEqual(len(cow_doc['seasons']), 35)
        self.assertEqual(len(cow_doc['mission_to_cow']), 175)

        expected_levels = (1, 20, 40, 60, 99)
        expected_hp_t5 = {
            1: 2_649_153_234,
            3: 3_575_000_000,
            12: 5_100_000_000,
            24: 5_200_000_000,
            35: 2_544_000_000,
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
            self.assertEqual(jbs._cow_season_from_area(ra), sn, f'raw area {ra} mapped wrong')
            self.assertEqual(jbs._cow_season_from_area(sa), sn, f'served area {sa} mapped wrong')

            tiers = sorted(s_obj['tiers'], key=lambda x: int(x['tier']))
            self.assertEqual([int(t['tier']) for t in tiers], [1, 2, 3, 4, 5])
            _fresh_player().data.setdefault('cow_levels', {})[str(sn)] = 99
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

            for stat_i, stat_name in enumerate(('HP', 'DEF', 'SPR', 'ATK', 'MAG', 'MP')):
                vals = [row[stat_i] for row in per_tier]
                self.assertTrue(
                    all(vals[i] < vals[i + 1] for i in range(4)),
                    f'S{sn:02d} {stat_name} not strictly increasing: {vals}',
                )

            t5_hp, t5_def, t5_spr, t5_atk, t5_mag, _ = per_tier[4]
            self.assertEqual(t5_hp, expected_hp_t5[sn], f'S{sn:02d} T5 HP mismatch')
            exp_def_spr = 350_000 if sn <= 11 else (750_000 if (sn == 24 or sn >= 27) else 500_000)
            self.assertEqual(t5_def, exp_def_spr, f'S{sn:02d} T5 DEF mismatch')
            self.assertEqual(t5_spr, exp_def_spr, f'S{sn:02d} T5 SPR mismatch')
            exp_atk = {1: 1_598, 2: 1_600, 3: 1_700, 5: 2_500}.get(sn, 2_000)
            self.assertEqual(t5_atk, exp_atk, f'S{sn:02d} T5 ATK mismatch')
            self.assertEqual(t5_mag, exp_atk, f'S{sn:02d} T5 MAG mismatch')

        self.assertEqual(checked, 175)

        s29_expected = [
            ('95230101', 1, 5_300_000, 1_500, 20),
            ('95230102', 20, 137_800_000, 45_000, 400),
            ('95230103', 40, 466_400_000, 117_000, 780),
            ('95230104', 60, 1_060_000_000, 225_000, 1_100),
            ('95230105', 99, 5_300_000_000, 750_000, 2_000),
        ]
        p29 = _fresh_player()
        p29.data.setdefault('cow_levels', {})['29'] = 99
        for mid, exp_lv, exp_hp, exp_ds, exp_am in s29_expected:
            p0 = bc.assemble(mid)['bV34YIJQ'][0]
            self.assertEqual(int(p0['7wV3QZ80']), exp_lv)
            self.assertEqual(int(p0['fh31sk7B']), exp_hp)
            self.assertEqual(int(p0['Pn5w9dfh']), exp_ds)
            self.assertEqual(int(p0['T8xMDAZ4']), exp_ds)
            self.assertEqual(int(p0['9NBV1XCS']), exp_am)
            self.assertEqual(int(p0['84FJM3PD']), exp_am)

        p2 = _fresh_player()
        p2.data.setdefault('cow_levels', {})['2'] = 99
        p_s02 = bc.assemble('71010105')['bV34YIJQ'][0]
        self.assertEqual(int(p_s02['fh31sk7B']), 2_600_000_000)
        self.assertEqual(int(p_s02['9NBV1XCS']), 1_600)
        self.assertEqual(int(p_s02['Pn5w9dfh']), 350_000)
        p3 = _fresh_player()
        p3.data.setdefault('cow_levels', {})['3'] = 99
        p_s03 = bc.assemble('71020105')['bV34YIJQ'][0]
        self.assertEqual(int(p_s03['fh31sk7B']), 3_575_000_000)
        self.assertEqual(int(p_s03['9NBV1XCS']), 1_700)
        self.assertEqual(int(p_s03['Pn5w9dfh']), 350_000)
        p4 = _fresh_player()
        p4.data.setdefault('cow_levels', {})['4'] = 99
        p_s04 = bc.assemble('71030105')['bV34YIJQ'][0]
        self.assertEqual(int(p_s04['fh31sk7B']), 2_600_000_000)
        self.assertEqual(int(p_s04['Pn5w9dfh']), 350_000)

        p1 = _fresh_player()
        p1.data.setdefault('cow_levels', {})['1'] = 99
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
        self.assertEqual(int(scaled['bV34YIJQ'][0]['fh31sk7B']), 2_649_153_234)
        self.assertEqual(int(scaled['bV34YIJQ'][1]['fh31sk7B']), 264_915_323)
        self.assertEqual(int(scaled['bV34YIJQ'][0]['Pn5w9dfh']), 525_000)
        self.assertEqual(int(scaled['bV34YIJQ'][0]['T8xMDAZ4']), 175_000)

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
        p.data.setdefault('cow_levels', {})['1'] = 15
        jp_compat.award_cow_clear_rewards(p, '98000018')
        self.assertEqual(p.data['v021_cow']['9530']['rewarded_level'], 15)
        self.assertEqual(p.item_count(20, 1209001380), 300)
        self.assertEqual(p.item_count(20, 1209001163), 5)

        p.data['cow_levels']['1'] = 35
        jp_compat.award_cow_clear_rewards(p, '98000019')
        p.data['cow_levels']['1'] = 45
        jp_compat.award_cow_clear_rewards(p, '98000020')
        frac_before_t4 = p.item_count(20, 1209001428)
        p.data['cow_levels']['1'] = 70
        jp_compat.award_cow_clear_rewards(p, '98000021')
        self.assertGreaterEqual(p.item_count(20, 1209001428), frac_before_t4 + 1)

        volt_before_t5 = p.item_count(20, 1209002133)
        cel_before_t5 = p.item_count(20, 1209002019)
        p.data['cow_levels']['1'] = 99
        jp_compat.award_cow_clear_rewards(p, '98000022')
        self.assertEqual(p.item_count(20, 1209002133), volt_before_t5 + 2500)
        self.assertEqual(p.item_count(20, 1209002019), cel_before_t5 + 2)

        self.assertEqual(p.item_count(20, 1209001426), 5000 + 2400)
        self.assertEqual(p.item_count(20, 1209001427), 21000 + 4800)
        self.assertEqual(p.item_count(20, 1209001380), 4050)
        self.assertEqual(p.item_count(20, 1209001163), 25)

        xeno_before = p.item_count(20, 1209001426)
        ob_before = p.item_count(20, 1209001427)
        volt_before = p.item_count(20, 1209002133)
        cel_before = p.item_count(20, 1209002019)
        jp_compat.award_cow_clear_rewards(p, '98000022')
        self.assertEqual(p.item_count(20, 1209001426), xeno_before + 1000)
        self.assertEqual(p.item_count(20, 1209001427), ob_before + 2000)
        self.assertEqual(p.item_count(20, 1209002133), volt_before + 500)
        self.assertEqual(p.item_count(20, 1209002019), cel_before)

        cow_doc = jp_compat._load_gl_cow_rewards()
        m2c = cow_doc['mission_to_cow']
        self.assertEqual(len(m2c), 175)
        for raw_jp_mid in ('71000101', '71000102', '71000103', '71000104', '71000105'):
            self.assertNotIn(raw_jp_mid, m2c)
            p_jp = _fresh_player()
            self.assertEqual(jp_compat.award_cow_clear_rewards(p_jp, raw_jp_mid), [])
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
        g1 = jp_compat.award_special_first_clears(p, '9000405')
        self.assertEqual(len(g1), 1)
        self.assertEqual((g1[0]['kind'], g1[0]['id']), (22, 1500000005))
        self.assertEqual(p.item_count(22, 1500000005), 1)
        g2 = jp_compat.award_special_first_clears(p, '9000405')
        self.assertEqual(g2, [])
        self.assertEqual(p.item_count(22, 1500000005), 1)

        c1 = jp_compat.award_special_first_clears(p, '10660804')
        self.assertEqual(len(c1), 4)
        for mat_id in (1209001433, 1209001434, 1209001435, 1209001436):
            self.assertEqual(p.item_count(20, mat_id), 140)
        self.assertEqual(jp_compat.award_special_first_clears(p, '10660804'), [])

    def test_03_vengeful_963_and_991_unique_unit_tracker_idempotent(self):
        p = _fresh_player()
        u_batch1 = ['100000102', '100000202', '100000302', '100000403', '100000503']
        jp_compat.award_unit_series_challenges(p, '9630101', party_unit_ids=u_batch1)
        st = p.data['vengeful_clears']['9630101']
        self.assertEqual(len(st['units']), 5)
        self.assertIn('963010100', st['claimed'])
        self.assertEqual(p.item_count(20, 1209001163), 5)
        eq_count_1 = sum(int(e.get('count', 1)) for e in p.data['inventory']['equipment'] if str(e.get('item_id')) == '1100000264')
        self.assertEqual(eq_count_1, 1)

        jp_compat.award_unit_series_challenges(p, '9630101', party_unit_ids=u_batch1)
        eq_count_2 = sum(int(e.get('count', 1)) for e in p.data['inventory']['equipment'] if str(e.get('item_id')) == '1100000264')
        self.assertEqual(eq_count_2, 1)

        u_batch2 = ['201000103', '202000103', '203000103', '204000103', '205000103']
        jp_compat.award_unit_series_challenges(p, '9630101', party_unit_ids=u_batch2)
        st = p.data['vengeful_clears']['9630101']
        self.assertEqual(len(st['units']), 10)
        for tid in ('963010100', '963010101', '963010102', '963010103'):
            self.assertIn(tid, st['claimed'])

        jp_compat.award_unit_series_challenges(p, '9910101', party_unit_ids=u_batch1 + ['201000103'])
        st991 = p.data['vengeful_clears']['9910101']
        self.assertEqual(len(st991['units']), 6)
        self.assertIn('991010100', st991['claimed'])
        self.assertIn('991010101', st991['claimed'])
        self.assertEqual(p.item_count(20, 1209001066), 5000)

    def test_04_ep_milestones_accumulate_and_award_idempotently(self):
        p = _fresh_player()
        g1 = jp_compat.award_gl_ep_milestones(p, '10180101', area_override='1018')
        self.assertTrue(g1)
        st1 = p.data['v021_ep_progress']['9000034']
        pts1 = st1['points']
        claimed1 = len(st1['claimed'])
        self.assertGreater(pts1, 0)
        self.assertGreater(claimed1, 0)

        for _ in range(4):
            jp_compat.award_gl_ep_milestones(p, '10180101', area_override='1018')
        st5 = p.data['v021_ep_progress']['9000034']
        total_tiers = len(jp_compat._load_gl_event_milestones()['schedules']['9000034']['tiers'])
        self.assertEqual(len(st5['claimed']), total_tiers)
        g6 = jp_compat.award_gl_ep_milestones(p, '10180101', area_override='1018')
        self.assertEqual(g6, [])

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

    def test_05b_finish_action_type_mapping_and_idempotency(self):
        import exvius_challenges as ex_ch

        checks = fb.CONDITION_CHECKS
        for code in ('4', '15', '18', '23', '32', '63', '65', '67'):
            self.assertIn(code, checks, f'finish challenge code {code} missing')

        def _ctx(ko_log: str, group_present: bool = True) -> dict:
            return {'group_present': group_present, 'native_log': {'73CfbLEx': ko_log}}

        def _eval(code: str, ctx: dict, param: str):
            fn = checks.get(code)
            return fn(ctx, param)

        # JP 11.0.0 table [2,1,3,4,5]: special=1, magic=2, beasts=3, items=4, lb=5.
        # 환수 피니시 (32, 65): ActType=3 -> True, ActType=4/5 -> False
        self.assertTrue(_eval('32', _ctx('10@200:1@3:15'), '10:200:1'))
        self.assertFalse(_eval('32', _ctx('10@200:1@4:15'), '10:200:1'))
        self.assertFalse(_eval('32', _ctx('10@200:1@5:15'), '10:200:1'))
        self.assertTrue(_eval('65', _ctx('10@200:1@3:15'), '10:200:1:15'))
        self.assertFalse(_eval('65', _ctx('10@200:1@3:16'), '10:200:1:15'))
        self.assertFalse(_eval('65', _ctx('10@200:1@4:15'), '10:200:1:15'))

        # LB 피니시 (18, 67): ActType=5 -> True, ActType=3 -> False
        self.assertTrue(_eval('18', _ctx('10@200:1@5:9001'), '10:200:1'))
        self.assertFalse(_eval('18', _ctx('10@200:1@3:9001'), '10:200:1'))
        self.assertTrue(_eval('67', _ctx('10@200:1@5:9001'), '10:200:1:9001'))
        self.assertFalse(_eval('67', _ctx('10@200:1@5:9002'), '10:200:1:9001'))
        self.assertFalse(_eval('67', _ctx('10@200:1@3:9001'), '10:200:1:9001'))

        # 아이템 피니시 (4): ActType=4 -> True, ActType=3(LB) -> False
        self.assertTrue(_eval('4', _ctx('10@200:1@4:501'), '10:200:1'))
        self.assertFalse(_eval('4', _ctx('10@200:1@3:501'), '10:200:1'))

        # 어빌리티 (23, 63: ActType=1) · 마법 (15: ActType=2) 피니시
        self.assertTrue(_eval('23', _ctx('10@200:1@1:100'), '10:200:1'))
        self.assertFalse(_eval('23', _ctx('10@200:1@2:100'), '10:200:1'))
        self.assertTrue(_eval('63', _ctx('10@200:1@1:100'), '10:200:1:100'))
        self.assertFalse(_eval('63', _ctx('10@200:1@1:101'), '10:200:1:100'))
        self.assertTrue(_eval('15', _ctx('10@200:1@2:200'), '10:200:1'))
        self.assertFalse(_eval('15', _ctx('10@200:1@1:200'), '10:200:1'))

        # 오버킬/복수 킬로그 콤마 구분에서 환수 피니시 통과
        overkill_ctx = _ctx('10@200:1@1:100,10@200:1@3:15')
        self.assertTrue(_eval('32', overkill_ctx, '10:200:1'))
        self.assertTrue(_eval('65', overkill_ctx, '10:200:1:15'))

        # 엣지 케이스: group_present=False -> None, 잘못된 73CfbLEx -> None, 빈 73CfbLEx -> False
        self.assertIsNone(_eval('32', _ctx('10@200:1@3:15', group_present=False), '10:200:1'))
        self.assertIsNone(_eval('32', _ctx('malformed_entry'), '10:200:1'))
        self.assertFalse(_eval('32', _ctx(''), '10:200:1'))
        self.assertIsNone(_eval('32', _ctx('10@200:1@3:15'), '10:200'))

        # install_gl_challenge_evaluator() 중복 호출 idempotency
        finish_fn = ex_ch._finish
        check_21 = fb.CONDITION_CHECKS['21']
        self.assertTrue(getattr(finish_fn, '_jp_action_type_fixed', False))
        jp_compat.install_gl_challenge_evaluator()
        self.assertIs(ex_ch._finish, finish_fn)
        self.assertIs(fb.CONDITION_CHECKS['21'], check_21)

    def test_06_16_permanent_shops_no_collision_corundum_and_purchase(self):
        p = _fresh_player()
        details, products, offers = sc.catalogue()
        by_title = {d['6uvHX2JG']: d for d in details}

        rsq = by_title.get('레드 스타쿼츠 교환소')
        self.assertIsNotNone(rsq)
        self.assertEqual(rsq['3X1gLufw'], '1500016')
        self.assertEqual(rsq['fSxqkF10'], '49943')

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

        gl_doc = json.loads((OVERLAY_DIR / 'gl_permanent_shops.json').read_text(encoding='utf-8'))
        self.assertEqual(len(gl_doc['shops']), 18)
        all_dids = [d['3X1gLufw'] for d in details]
        self.assertEqual(len(all_dids), len(set(all_dids)), 'duplicate shop detail_id detected')
        for gshop in gl_doc['shops']:
            d = by_title.get(gshop['name'])
            self.assertIsNotNone(d, f"shop missing: {gshop['name']}")
            self.assertNotEqual(d['3X1gLufw'], '1500016', f"{gshop['name']} collided with Red Star Quartz!")
            self.assertNotEqual(d['fSxqkF10'], '0', f"{gshop['name']} has no banner ID")

        xeno_dids = {
            by_title[nm]['3X1gLufw']
            for nm in ('제노스톤 교환소: 일반 장비', '제노스톤 교환소: 상급 장비\u00b7아이템', '제노스톤 교환소: 되돌리기')
        }
        xeno_prods = [pr for pr in products if pr['3X1gLufw'] in xeno_dids]
        xeno_rewards = {pr['P4puB2ch'].split(':')[0] + ':' + pr['P4puB2ch'].split(':')[1]: pr for pr in xeno_prods}
        for mat_id in ('1209001433', '1209001434', '1209001435', '1209001436'):
            self.assertIn(f'20:{mat_id}', xeno_rewards)
        self.assertIn('22:1500000005', xeno_rewards)

        p.grant_item(20, 1209001426, 500)
        target_pid = xeno_rewards['20:1209001433']['jPV7Xc4N']
        out = sc.purchase({}, {'4mrD6JuA': [{'jPV7Xc4N': target_pid, 'Qy5EvcK1': '1'}]})
        self.assertIn('4owH1uT2', out)
        self.assertEqual(p.item_count(20, 1209001426), 400)
        self.assertEqual(p.item_count(20, 1209001433), 140)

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
            season_key = str(int(sinfo['cow_season']))
            for idx, t in enumerate(sorted(tiers, key=lambda x: int(x['tier']))):
                p.data.setdefault('cow_levels', {})[season_key] = (15, 35, 45, 70, 99)[idx]
                jp_compat.award_cow_clear_rewards(p, t['served_mission_id'])
        self.assertGreaterEqual(p.item_count(20, 1209001426), 173250)
        self.assertGreaterEqual(p.item_count(20, 1209001428), 35)
        self.assertGreaterEqual(p.item_count(20, 1209002019), 70)
        self.assertEqual(p.item_count(20, 1209002133), 87500)
        self.assertEqual(p.item_count(20, 1209001163), 875)
        self.assertEqual(p.item_count(20, 1209001380), 141750)
        for entry in audit.get('shops') or []:
            cur = str(entry.get('currency') or '')
            if not cur.startswith('20:'):
                continue
            cid = cur.split(':', 1)[1]
            if cid in ('1209001380', '1209001163'):
                continue
            need = int(entry.get('cost_limited_all') or 0)
            have = p.item_count(20, int(cid))
            self.assertGreaterEqual(have, need, f'{entry.get("name")} ({cid}): have {have} < limited cost {need}')

    def test_08_special_shop_smart_filtering_hides_zero_balance_gl_shops(self):
        p = _fresh_player()
        req_cat4 = {'hyKs6Sn9': [{'JV8AIH3n': '4'}]}

        out0 = sc.entry({}, req_cat4)
        titles0 = [d['6uvHX2JG'] for d in out0.get('F2rNo6qf') or []]
        self.assertEqual(len(titles0), 6, f'expected 6 core Category 4 shops, got {len(titles0)}: {titles0}')
        for core_kw in ('스타쿼츠', '레이드', '레드 스타쿼츠', 'VIP', 'EX 코인', '데일리 코인'):
            self.assertTrue(
                any(core_kw in t for t in titles0),
                f'core Category 4 shop matching {core_kw!r} missing from {titles0}',
            )
        self.assertFalse(any('오브닉서스' in t or '제노스톤' in t for t in titles0))

        p.grant_item(20, 1209001493, 1)
        out1 = sc.entry({}, req_cat4)
        titles1 = [d['6uvHX2JG'] for d in out1.get('F2rNo6qf') or []]
        self.assertEqual(len(titles1), 6, f'expected 6 Category 4 shops after Frost drop, got {len(titles1)}')
        self.assertFalse(any('오브닉서스' in t or '제노스톤' in t for t in titles1))

        p.grant_item(20, 1209001426, 1)
        out2 = sc.entry({}, req_cat4)
        titles2 = [d['6uvHX2JG'] for d in out2.get('F2rNo6qf') or []]
        self.assertEqual(len(titles2), 6, f'expected 6 Category 4 shops after Frost+Xenostone, got {len(titles2)}')
        self.assertFalse(any('오브닉서스' in t or '제노스톤' in t for t in titles2))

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

                p1 = _fresh_player()
                self.assertNotIn(pos_98[1], p1.switches.get('101', set()))
                p1.clear_mission('98000018')
                self.assertIn(pos_98[1], p1.switches.get('101', set()))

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

    def test_12_cow_shop_type7_zero_balance_and_category4_isolation(self):
        gl_doc = json.loads((OVERLAY_DIR / 'gl_permanent_shops.json').read_text(encoding='utf-8'))
        cow_shops = [s for s in gl_doc['shops'] if str(s['detail_id']).startswith('852000')]
        self.assertEqual(len(cow_shops), 16)
        self.assertTrue(all(int(s['category']) == 7 for s in cow_shops))
        self.assertTrue(all(int(s['category']) == 4 for s in gl_doc['shops'][:2]))

        p = _fresh_player()
        out7 = sc.entry({}, {'hyKs6Sn9': [{'JV8AIH3n': '7'}]})
        d7 = out7.get('F2rNo6qf') or []
        p7 = out7.get('TPrh6Ay3') or []
        sched_bids = {str(s.get('fSxqkF10') or '') for s in (out7.get('jBL5XNf6') or [])}
        self.assertEqual(len(d7), 16)
        self.assertTrue(all(str(d.get('fSxqkF10') or '') not in ('', '0') for d in d7))
        self.assertTrue(all(str(d.get('fSxqkF10') or '') in sched_bids for d in d7))
        self.assertEqual(len({str(d['fSxqkF10']) for d in d7}), 16)
        self.assertEqual(d7[0]['6uvHX2JG'], '제노스톤 교환소: 일반 장비')
        self.assertEqual(d7[1]['6uvHX2JG'], '제노스톤 교환소: 상급 장비\u00b7아이템')
        self.assertEqual(d7[2]['6uvHX2JG'], '제노스톤 교환소: 되돌리기')
        self.assertEqual(d7[0]['Z0EN6jSh'], '1')
        self.assertEqual(
            [d['6uvHX2JG'] for d in d7[3:]],
            [s['name'] for s in cow_shops if s['detail_id'] not in ('852000014', '852000015', '852000016')],
        )
        self.assertFalse(any(d['6uvHX2JG'] in ('EX 코인 상점', '데일리 코인 상점') for d in d7))

        out4 = sc.entry({}, {'hyKs6Sn9': [{'JV8AIH3n': '4'}]})
        self.assertEqual(len(out4.get('F2rNo6qf') or []), 6)
        out5 = sc.entry({}, {'hyKs6Sn9': [{'JV8AIH3n': '5'}]})
        d5 = out5.get('F2rNo6qf') or []
        self.assertFalse(any(d['JV8AIH3n'] == '7' for d in d5))
        cat_details, _, _ = sc.catalogue()
        cat5_all = [d for d in cat_details if d['JV8AIH3n'] == '5']
        self.assertGreater(len(cat5_all), len(d5))

        out_all = sc.entry({}, {'hyKs6Sn9': [{'JV8AIH3n': ''}]})
        all_dids = {d['3X1gLufw'] for d in (out_all.get('F2rNo6qf') or [])}
        self.assertFalse(any(d['3X1gLufw'] in all_dids for d in d7))

        xeno_prod = next(pr for pr in p7 if pr['3X1gLufw'] == d7[0]['3X1gLufw'] and int(pr['uYcL8IQ1']) > 0)
        xeno_pid = xeno_prod['jPV7Xc4N']
        refused = sc.purchase({}, {'4mrD6JuA': [{'jPV7Xc4N': xeno_pid, 'Qy5EvcK1': '1'}]})
        self.assertNotIn('4owH1uT2', refused)
        self.assertEqual(p.item_count(20, 1209001426), 0)
        self.assertEqual(p.data.get('exvius_shop_catalogue', {}).get('counts', {}), {})

        price = int(xeno_prod['e4mG8jTc'])
        p.grant_item(20, 1209001426, price * 2)
        bought_out = sc.purchase({}, {'4mrD6JuA': [{'jPV7Xc4N': xeno_pid, 'Qy5EvcK1': '1'}]})
        self.assertIn('4owH1uT2', bought_out)
        self.assertEqual(p.item_count(20, 1209001426), price)
        self.assertEqual(p.data['exvius_shop_catalogue']['counts'][xeno_pid], 1)

        limit = int(xeno_prod['uYcL8IQ1'])
        p.data['exvius_shop_catalogue']['counts'][xeno_pid] = limit + 5
        clamped = sc.entry({}, {'hyKs6Sn9': [{'JV8AIH3n': '7'}]})
        q_row = next(r for r in (clamped.get('qS62ewjH') or []) if str(r['jPV7Xc4N']) == xeno_pid)
        self.assertEqual(q_row['Q8GLK1pz'], str(limit))


class TestPotDoorExchangeQuantity(unittest.TestCase):
    POT_DOOR_IDS = {
        905000102, 905000103, 905000104,
        903001101, 903001102, 903001201, 903001202, 903001301, 903001302,
        903001401, 903001402, 903001501, 903001502, 903001601, 903001602,
    }

    @staticmethod
    def _product(products, item_id):
        return next(pr for pr in products if pr['P4puB2ch'].split(':')[:2] == ['10', str(item_id)])

    @staticmethod
    def _owned(p, item_id):
        return sum(1 for unit in p.data['roster'] if str(unit.get('master_id')) == str(item_id))

    def test_01_gil_door_and_raid_coin_pot_allow_999_in_one_purchase(self):
        p = _fresh_player()
        p.currencies['gil'] = 200_000 * 999
        p.grant_item(20, 106301500, 50 * 999)
        _, products, _ = sc.catalogue()
        door = self._product(products, 903001102)
        pot = self._product(products, 905000103)
        for product, price in ((door, 200_000), (pot, 50)):
            self.assertEqual(product['uYcL8IQ1'], '-1')
            self.assertEqual(product['e4mG8jTc'], str(price))
        out = sc.purchase({}, {'4mrD6JuA': [{'jPV7Xc4N': door['jPV7Xc4N'], 'Qy5EvcK1': '999'}]})
        self.assertIn('4owH1uT2', out)
        self.assertEqual(self._owned(p, 903001102), 999)
        self.assertEqual(p.currencies['gil'], 0)
        out = sc.purchase({}, {'4mrD6JuA': [{'jPV7Xc4N': pot['jPV7Xc4N'], 'Qy5EvcK1': '999'}]})
        self.assertIn('4owH1uT2', out)
        self.assertEqual(self._owned(p, 905000103), 999)
        self.assertEqual(p.item_count(20, 106301500), 0)

    def test_02_consumable_king_pot_stays_unlimited(self):
        p = _fresh_player()
        _, products, offers = sc.catalogue()
        king = next(pr for pr in products
                    if pr['P4puB2ch'].split(':')[:2] == ['10', '905000104']
                    and offers[pr['jPV7Xc4N']]['cost'] == (23, '300'))
        self.assertEqual(king['uYcL8IQ1'], '-1')
        self.assertEqual(offers[king['jPV7Xc4N']]['limit'], 2147483647)
        self.assertTrue(jp_compat._exchange_rewards_are_consumable(offers[king['jPV7Xc4N']]['rewards']))
        p.grant_item(23, 300, 200 * 11)
        out = sc.purchase({}, {'4mrD6JuA': [{'jPV7Xc4N': king['jPV7Xc4N'], 'Qy5EvcK1': '11'}]})
        self.assertIn('4owH1uT2', out)
        self.assertEqual(self._owned(p, 905000104), 11)
        self.assertEqual(p.item_count(23, 300), 0)

    def test_05_non_consumable_products_keep_their_original_limits(self):
        p = _fresh_player()
        _, products, offers = sc.catalogue()

        def product_of(reward):
            pr = next(pr for pr in products if pr['P4puB2ch'].split(':')[:2] == reward.split(':'))
            return pr, offers[pr['jPV7Xc4N']]

        # 5★ select ticket, CoW equipment, materia: all restore the pre-hotfix limit.
        for reward, limit in (('10:258000305', 1), ('21:1100000500', 1), ('22:1500000005', 1)):
            pr, offer = product_of(reward)
            self.assertEqual(offer['limit'], limit, reward)
            self.assertEqual(pr['uYcL8IQ1'], str(limit), reward)

        # Unlimited stock now follows the consumable judgement; restored products
        # carry exactly the original finite limit.
        for pr in products:
            offer = offers[pr['jPV7Xc4N']]
            if jp_compat._exchange_rewards_are_consumable(offer['rewards']):
                self.assertEqual(pr['uYcL8IQ1'], '-1', pr['P4puB2ch'])
            elif offer['limit'] != 2147483647:
                self.assertEqual(pr['uYcL8IQ1'], str(offer['limit']), pr['P4puB2ch'])

        select, offer = product_of('10:258000305')
        kind, currency = offer['cost']
        self.assertEqual(kind, 20)
        p.grant_item(20, int(currency), offer['price'] * 2)
        refused = sc.purchase({}, {'4mrD6JuA': [{'jPV7Xc4N': select['jPV7Xc4N'], 'Qy5EvcK1': '2'}]})
        self.assertNotIn('4owH1uT2', refused)
        self.assertEqual(self._owned(p, 258000305), 0)
        self.assertEqual(p.item_count(20, int(currency)), offer['price'] * 2)

    def test_06_event_and_trust_store_restore_non_consumable_limits(self):
        import exvius_actions_shops as sh
        rows = sh._table('F_MEDAL_EXCHANGE_MST', 'S21FT3L8')
        limited = {iid: r for iid, r in rows.items()
                   if isinstance(r, dict) and str(r.get('kR4n5DxP')) == '1'}
        self.assertTrue(limited)
        for iid, row in limited.items():
            self.assertFalse(jp_compat._exchange_reward_text_is_consumable(row.get('7iJpH5zZ')), iid)
        # Consumable rows (Trust Moogle, metal cactuar) keep unlimited stock.
        self.assertEqual(str(rows['1201'].get('kR4n5DxP')), '2')
        self.assertEqual(str(rows['70621'].get('kR4n5DxP')), '2')
        # Equipment rows keep type 1 and their original count.
        self.assertEqual(str(rows['1303'].get('kR4n5DxP')), '1')
        self.assertEqual(str(rows['1303'].get('x0NDnEC9')), '1')

        trust = sh._service_master('trust_exchange')
        self.assertEqual({iid: trust[iid].get('Hp54A9JM')
                          for iid in ('900001', '900002', '900003', '900004', '900006', '900007')},
                         {'900001': '-1', '900002': '120', '900003': '40',
                          '900004': '180', '900006': '30', '900007': '200'})

    def test_07_counts_past_a_restored_limit_report_zero_and_refuse(self):
        import exvius_actions_shops as sh
        p = _fresh_player()
        _, products, offers = sc.catalogue()

        select = next(pr for pr in products
                      if pr['P4puB2ch'].split(':')[:2] == ['10', '258000305'])
        offer = offers[select['jPV7Xc4N']]
        key = sc.receipt_key(select['jPV7Xc4N'], offer)
        p.data['exvius_shop_catalogue'] = {'counts': {key: offer['limit'] + 5}}
        out = sc.entry({}, {})
        row = next(r for r in out['qS62ewjH'] if r['jPV7Xc4N'] == select['jPV7Xc4N'])
        self.assertEqual(row['Q8GLK1pz'], str(offer['limit']))
        self.assertEqual(p.data['exvius_shop_catalogue']['counts'][key], offer['limit'] + 5)
        refused = sc.purchase({}, {'4mrD6JuA': [{'jPV7Xc4N': select['jPV7Xc4N'], 'Qy5EvcK1': '1'}]})
        self.assertNotIn('4owH1uT2', refused)
        self.assertEqual(self._owned(p, 258000305), 0)

        trust = sh._service_master('trust_exchange')
        limit = int(trust['900002']['Hp54A9JM'])
        p.data['exvius_exchange'] = {'counts': {'900002': limit + 7}}
        listed = sh.shop_exchange_list({}, {})
        trow = next(r for r in listed['ibt8aCI7'] if r['d9gKeu0T'] == '900002')
        self.assertEqual(trow['0zBQbX4N'], str(limit))

    def test_08_medal_counts_past_limit_report_zero_and_refuse(self):
        import exvius_actions_shops as sh
        p = _fresh_player()
        p.data['exvius_medal_exchange'] = {'counts': {'70614': 5, '70621': 9}}
        groups = p.groups()
        counts = {r['S21FT3L8']: r['ngQX7a3N'] for r in groups['R5kozET8']}
        self.assertEqual(counts['70614'], '1')
        self.assertEqual(counts['70621'], '9')
        store = next(str(r['Z20mNDvL']) for r in sh._rows('F_STORE_ITEM_MST')
                     if str(r.get('6uIYE15X')) == '70614' and str(r.get('YWF08vZS')) == '50')
        out = sh.medal_exchange({}, {'2d6RAkvh': [{'Z20mNDvL': store, 'L2gHC5ta': '70614:1'}]})
        self.assertEqual(p.data['exvius_medal_exchange']['counts']['70614'], 5)

    def test_03_static_patch_whitelist_covers_every_pot_and_door_product(self):
        source = (REPO / 'build' / 'static_patch' / 'src' / 'jp_qol.c').read_text(encoding='utf-8')
        block = source[source.index('int exvkr_h_qol_shop_buy_max'):]
        block = block[block.index('{', block.index('ids[]')):]
        block = block[:block.index('};')]
        ids = {int(token) for token in block.replace(',', ' ').split() if token.isdigit()}
        self.assertEqual(ids, self.POT_DOOR_IDS)

        sites = json.loads((REPO / 'build' / 'static_patch' / 'sites' / 'jp_qol.json').read_text(encoding='utf-8'))
        site = next(s for s in sites if s['handler'] == 'qol_shop_buy_max')
        self.assertEqual(site['symbol'], '_ZN16StoreCommonScene17getMaxPurchaseNumEiiii')
        self.assertEqual(site['kind'], 'replace')

        shop_ids = set()
        doc = json.loads((REPO / 'build' / 'jp_shops_source.json').read_text(encoding='utf-8'))
        for shop in doc['shops']:
            for product in shop['products']:
                kind, item_id = product['reward'].split(':')[:2]
                if kind == '10' and item_id.startswith(('903001', '9050001')):
                    shop_ids.add(int(item_id))
        self.assertTrue(shop_ids <= self.POT_DOOR_IDS, shop_ids - self.POT_DOOR_IDS)
        self.assertIn(903001102, shop_ids)
        self.assertIn(905000103, shop_ids)

        names = json.loads((REPO / 'build' / 'engine_overlay' / 'jp_shops.json').read_text(encoding='utf-8'))['names']
        for item_id in self.POT_DOOR_IDS:
            name = names.get('10:%d' % item_id) or ''
            self.assertTrue('도어' in name or '포트' in name, (item_id, name))

    def test_04_lapis_continue_keeps_multi_action_templates(self):
        source = (REPO / 'build' / 'static_patch' / 'src' / 'jp_qol.c').read_text(encoding='utf-8')
        block = source[source.index('int exvkr_h_qol_player_continue_revive'):]
        block = block[:block.index('\n}')]

        self.assertIn('_ZN10BattleUnit17repeatMultiActionEv', source)
        self.assertIn('_ZN10BattleUnit23getRepeatMultiActionCntEv', source)
        self.assertIn('p_bu_repeat_multi_action((void *)unit_p);', block)
        self.assertIn('p_bu_clear_multi_action((void *)unit_p);', block)
        self.assertNotIn('clearLastMultiAction', block)
        self.assertLess(block.index('exvkr_call_orig(c, qol_player_continue_revive);'),
                        block.index('p_bu_clear_multi_action((void *)unit_p);'))

        sites = json.loads((REPO / 'build' / 'static_patch' / 'sites' / 'jp_qol.json').read_text(encoding='utf-8'))
        site = next(s for s in sites if s['handler'] == 'qol_player_continue_revive')
        self.assertEqual(site['symbol'], '_ZN10PlayerUnit14continueReviveEv')
        self.assertEqual(site['kind'], 'replace')

        ios_map = json.loads((REPO / 'build' / 'ios' / 'ios_addr_map.json').read_text(encoding='utf-8'))['symbols']
        for sym in ('_ZN10BattleUnit17repeatMultiActionEv', '_ZN10BattleUnit23getRepeatMultiActionCntEv'):
            self.assertTrue(ios_map[sym]['status'] in ('verified', 'skip_ios'), sym)


class TestHomeQuest5TabWindow(unittest.TestCase):
    def test_01_all_5_tabs_beginner_8_and_character_16_groups(self):
        _fresh_player()
        out = fp.serve_sp_challenge({}, 'MTf2j9aK')
        schedules = {str(r[fp.SP_GROUP_ID]): r for r in out.get(fp.SP_CHALLENGE_SCHEDULE_TAG, [])}

        flags_seen = {(r[jp_compat.DISP_TYPE], r[jp_compat.RESET_TYPE], r[jp_compat.PERSISTENT]) for r in schedules.values()}
        for tab_name, expected in jp_compat.TAB_FLAGS.items():
            self.assertIn(expected, flags_seen, f'tab {tab_name} flags {expected} missing')

        beginner_gids = [gid for gid, r in schedules.items() if r[jp_compat.DISP_TYPE] == '3']
        self.assertEqual(
            set(beginner_gids),
            {'1001', '6005', '9001', '91001', '91002', '91003', '91004', '92001'},
        )

        char_gids = [gid for gid, r in schedules.items() if r[jp_compat.DISP_TYPE] == '5']
        expected_jp_char = {'5289', '5572', '6002', '6003', '6004', '6007', '6008', '6009', '6010'}
        expected_gl_char = {'99003', '99070', '99071', '99072', '99073', '99083', '99088'}
        self.assertEqual(set(char_gids), expected_jp_char | expected_gl_char)
        self.assertEqual(len(char_gids), 16)

        listed_qids = {str(r[fp.SP_CHALLENGE_ID]) for r in out.get(fp.SP_CHALLENGE_INFO_TAG, [])}
        sp_v021 = json.loads((REPO / 'build/out/v021_gl_events/quests_ko/sp_challenge_v021.json').read_text('utf-8'))
        for row in sp_v021['rows']:
            self.assertIn(str(row['V36ygRYs']), listed_qids)

    def test_02_korean_1turn_chain_cond65_and_panel_full_clear_bonus(self):
        p = _fresh_player()
        idx = fp._quest_index()
        self.assertEqual(idx['9908919'].get('chain'), ('all', 'turn'))
        self.assertEqual(idx['9908921'].get('chain'), ('element', 'turn'))

        self.assertEqual(fp.player_progress('557201', idx['557201']), 0)
        counters = p.data.setdefault('quest_progress', {}).setdefault('counters', {})
        for qid in ('557218', '557219', '557220', '557221', '557222'):
            counters[fp._progress_key('claimed', '5572', qid)] = 1
        self.assertEqual(fp.player_progress('557201', idx['557201']), 5)

        p.data.setdefault('progress', {}).setdefault('cleared_missions', []).append('98000018')
        meta_65_gl = {'family': 'spchallenge', 'schedule': '92002', 'cond': '65', 'param': '71000101', 'max': 1}
        self.assertEqual(fp.player_progress('test_gl65', meta_65_gl), 1)

        g_rows = fp.sp_challenge_tables()['groups']['91002']
        self.assertEqual(len(g_rows), 9)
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
        self.assertEqual(p.currencies['lapis_free'], lapis_before + last_lapis + 2500)
        self.assertEqual(p.progress_value(fp._progress_key('claimed_full', '91002', 'all')), 1)

        lapis_after = p.currencies['lapis_free']
        fp.claim_sp_challenge({}, fp.SP_CHALLENGE_CLAIM_REQUEST, claim_body)
        self.assertEqual(p.currencies['lapis_free'], lapis_after)


class TestNightly63fde6beRegressions(unittest.TestCase):
    def test_01_gil_shop_doors_seal_keys_and_colosseum_and_companion_and_1x4(self):
        p = _fresh_player()
        details, products, _ = sc.catalogue()
        gil_prods = {pr['P4puB2ch'].split(':')[0] + ':' + pr['P4puB2ch'].split(':')[1]
                     for pr in products if pr['3X1gLufw'] == '1500059'}
        self.assertIn('10:903001101', gil_prods)
        self.assertIn('20:500000001', gil_prods)

        rnd_mst = ps._load_ndjson('F_CLSM_ROUND_MST.ndjson', 'LiQ36UFf')
        self.assertNotIn('30501', rnd_mst)
        self.assertEqual(rnd_mst['30405']['1x4bG2J8'], '27:900020101:1:100:1')

        p.data.setdefault('exvius_repeat', {})['attempt'] = {
            'mid': '9000405', 'status': 'pending', 'cleared': False,
        }
        res_spec = {'09HRWXDf': [{'Wdi3MAs2': '0', 'S4U09svH': '0'}]}
        out = er.repeat_challenge_rewards(res_spec, '9000405', _clear_req('9000405', cleared=True))
        self.assertEqual(p.item_count(22, 1500000005), 1)
        self.assertIn('REB5tAL9', out['09HRWXDf'][0])

        self.assertTrue(hasattr(jp_friends, 'SELF_COMPANION_IDS') or hasattr(jp_friends, 'install'))


class TestEquipGrowMuguBugFixes(unittest.TestCase):

    def test_01_rainbow_whip_314001500_worn_ghost_locks_and_full_10f_loop(self):
        import tempfile
        import ffbe_pipeline as fpipe
        import jp_equip_grow as eg

        p = _fresh_player()
        while len(p.data['roster']) < 2:
            p.grant_unit('100000102')
        u0 = p.data['roster'][0]
        u1 = p.data['roster'][1]
        u0_id = str(u0['instance_id'])
        u1_id = str(u1['instance_id'])
        p.data['party']['active_deck'] = 0
        p.data['party']['decks'][0]['members'] = [{'member_type': 0, 'disp_order': 0, 'instance_id': u0_id}]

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

        ea.HANDLERS['RQ5BjDE0']({}, {'b7Ay4Ju8': [{'Na7YM2v4': whip, '2A6fYiEC': ''}]})
        start1 = ea.HANDLERS['BSq28mwY']({}, {'jQsE54Iz': [{'qo3PECw6': '7860101', 'J1YX9kmM': '0'}]})
        self.assertNotIn('bCf65yoK', start1)
        self.assertEqual(len(start1.get('uRZxw78i') or []), 1)
        cid = start1['uRZxw78i'][0]['XjLm3Y0r']
        self.assertEqual(start1['uRZxw78i'][0]['J1YX9kmM'], whip)
        self.assertEqual(start1['uRZxw78i'][0]['cEVau7d8'], '0')
        self.assertEqual(u1['equipment']['1'], '0')
        self.assertEqual(u1['shift_equipment']['1'], '0')
        self.assertEqual(p.special_party('11')['deck_equips']['0'][u0_id]['equipment']['1'], '0')
        self.assertEqual(p.special_party('11')['deck_equips']['0'][u0_id]['shift_equipment']['1'], '0')
        self.assertEqual(p.special_party('4')['deck_equips']['0'][u0_id]['equipment']['1'], '0')
        self.assertEqual(eg._worn_equip_counts(p).get(whip, 0), 0)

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

        ea.HANDLERS['pB3st6Tg']({}, {'Er92Kdhm': [{'xBi3L6yR': '1', 'r21y0YzS': '0', '93Y6evuT': f'{u0_id}:1-{cid}@2-0'}]})
        with tempfile.TemporaryDirectory() as tmp:
            save_path = pathlib.Path(tmp) / 'mugu_rainbow_whip.json'
            save_path.write_text(json.dumps(ps._serialise(p.data)), encoding='utf-8')
            reloaded = ps.PlayerState.load(str(save_path), mode='ephemeral')
            self.assertEqual(ps.state_coherence_issues(reloaded.data), [])
            self.assertEqual(reloaded.data['roster'][0]['equipment']['1'], cid)
            self.assertEqual(reloaded.data['exvius_equip_grow']['custom'][cid]['base_item_id'], whip)
            self.assertNotIn(cid, {r['J1YX9kmM'] for r in reloaded.groups()['MBPCGT84']})
            proj = jp_compat._project_reward_groups_to_reply(reloaded, [{'kind': 21, 'id': 301000200, 'count': 1}], {})
            self.assertNotIn(cid, {r['J1YX9kmM'] for r in proj.get('MBPCGT84', [])})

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
                self.assertEqual(len(equips), 4314)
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

                for cat_no in range(1, 17):
                    self.assertGreater(len(by_weapon_cat[cat_no]), 0, f'weapon category {cat_no} empty')
                self.assertGreater(len(gl_v20_weapons), 0)
                self.assertGreater(len(gl_v21_weapons), 0)

                samples = [by_weapon_cat[c][0] for c in range(1, 17)]
                for extra_id in ('314001500', '1100000815', '1100000047', gl_v20_weapons[0], gl_v21_weapons[0]):
                    if extra_id not in samples:
                        samples.append(extra_id)

                for weapon_id in samples:
                    p = _fresh_player()
                    p.grant_equipment(int(weapon_id), 1)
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
        for stype, idx in locked_positions:
            self.assertNotIn(int(idx), p.switches.get(str(stype), set()))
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

        proj = p.apply_to_reply(res, reply_id='BSq28mwY')
        self.assertIn('2Vpt4r6j', proj)
        proj_row4 = next(r for r in proj['2Vpt4r6j'] if str(r.get('og2GHy49')) == u0_id)
        self.assertNotIn(weapon, proj_row4['93Y6evuT'])


class TestDragonKingRealmAndBahamut(unittest.TestCase):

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
        reloaded.grant_beast(15, rarity=2, level=25)
        self.assertFalse(jp_compat._sync_bahamut_1star(reloaded))
        self.assertEqual((int(reloaded.beast_entry(15)['rarity']), int(reloaded.beast_entry(15)['level'])), (2, 25))

    def test_04_fix4_unified_37_field_treasures_across_all_8_entries(self):
        import exvius_field_treasures as ft
        from ffbe_config import SWITCH_TYPE_FIELD, SWITCH_BITS_FIELD
        p = _fresh_player()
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
            for z in range(1, 8):
                self.assertIn(f'1920{z}0101', tids)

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
        jp_compat._HARVEST_DATA = None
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
        p.grant_switch('103', 10)

        tvq_req = {'0jqUZuT1': [{'dIPkNn61': '10164002'}]}
        ea.HANDLERS['Tvq54dx6']({}, tvq_req)
        self.assertIn(ephem_positions[0][1], p.switches.get('103', set()))

        req_start = json.dumps({'1zTjkp5B': [{'6uIYE15X': '1920101'}], 'jQsE54Iz': [{'qo3PECw6': '1920101'}]})
        out_start = cs.reply_pipeline({}, reply_id='jnw49dUq', plaintext=req_start, mid='1920101', spec_key='jnw49dUq')
        for _, idx in ephem_positions:
            self.assertNotIn(idx, p.switches.get('103', set()))
        self.assertIn(10, p.switches.get('103', set()))
        row_103 = next((r for r in out_start.get('8J1R5PXG', []) if str(r.get(SWITCH_TYPE_FIELD)) == '103'), None)
        self.assertIsNotNone(row_103)
        for _, idx in ephem_positions:
            self.assertFalse(self._bit_is_on(row_103[SWITCH_BITS_FIELD], idx))
        self.assertTrue(self._bit_is_on(row_103[SWITCH_BITS_FIELD], 10))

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

        p.grant_switch(*ephem_positions[0])
        req_res = json.dumps({'1zTjkp5B': [{'6uIYE15X': '1920101'}], 'jQsE54Iz': [{'qo3PECw6': '1920101'}]})
        cs.reply_pipeline({}, reply_id='BSq28mwY', plaintext=req_res, mid='1920101', spec_key='BSq28mwY')
        cs.reply_pipeline({}, reply_id='jnw49dUq', plaintext=req_res, mid='1920101', spec_key='jnw49dUq')
        self.assertIn(ephem_positions[0][1], p.switches.get('103', set()))
        cs.reply_pipeline({}, reply_id='29JRaDbd', plaintext=req_res, mid='1920101', spec_key='29JRaDbd')
        self.assertNotIn(ephem_positions[0][1], p.switches.get('103', set()))

    def test_07b_dk_resume_mid_does_not_survive_unrelated_request(self):
        from ffbe_config import SWITCH_TYPE_FIELD, SWITCH_BITS_FIELD
        p = _fresh_player()
        ephem_positions = [ps.switch_position(s) for s in jp_compat._DRAGON_KING_EPHEMERAL_SWITCHES]
        self.assertEqual(len(ephem_positions), 7)
        for stype, idx in ephem_positions:
            p.grant_switch(stype, idx)
        p.grant_switch('103', 10)

        req_1920101 = json.dumps({'1zTjkp5B': [{'6uIYE15X': '1920101'}], 'jQsE54Iz': [{'qo3PECw6': '1920101'}]})
        cs.reply_pipeline({}, reply_id='BSq28mwY', plaintext=req_1920101, mid='1920101', spec_key='BSq28mwY')
        cs.reply_pipeline({}, reply_id='6n1z4Q9X', plaintext='{}', mid='', spec_key='6n1z4Q9X')
        out_fresh = cs.reply_pipeline({}, reply_id='jnw49dUq', plaintext=req_1920101, mid='1920101', spec_key='jnw49dUq')
        for _, idx in ephem_positions:
            self.assertNotIn(idx, p.switches.get('103', set()), f'stale dk_resume_mid kept switch idx {idx} ON')
        self.assertIn(10, p.switches.get('103', set()))
        row_103 = next((r for r in out_fresh.get('8J1R5PXG', []) if str(r.get(SWITCH_TYPE_FIELD)) == '103'), None)
        self.assertIsNotNone(row_103)
        for _, idx in ephem_positions:
            self.assertFalse(self._bit_is_on(row_103[SWITCH_BITS_FIELD], idx))
        self.assertTrue(self._bit_is_on(row_103[SWITCH_BITS_FIELD], 10))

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

        out_inc = ea.HANDLERS['j5JHKq6S']({}, {
            'jQsE54Iz': [{'qo3PECw6': '1920101'}],
            'nE7pV2wr': [{'jsvoa0I2': '0:106000100:5'}],
        })
        self.assertEqual(p.item_count(20, 106000100), 2)
        self.assertNotIn('nE7pV2wr', out_inc)

        out_new = ea.HANDLERS['j5JHKq6S']({}, {
            'jQsE54Iz': [{'qo3PECw6': '1920101'}],
            'nE7pV2wr': [{'jsvoa0I2': '0:106000100:2,1:106210100:1'}],
        })
        self.assertEqual(p.item_count(20, 106000100), 2)
        self.assertNotIn('nE7pV2wr', out_new)

        out_dup = ea.HANDLERS['j5JHKq6S']({}, {
            'jQsE54Iz': [{'qo3PECw6': '1920101'}],
            'nE7pV2wr': [{'jsvoa0I2': '0:106000100:1,0:106000100:0'}],
        })
        self.assertEqual(p.item_count(20, 106000100), 2)
        self.assertNotIn('nE7pV2wr', out_dup)

        p.set_carry_items([{'disp_order': 0, 'item_id': 106000100, 'count': 5}])
        out_over = ea.HANDLERS['j5JHKq6S']({}, {
            'jQsE54Iz': [{'qo3PECw6': '1920101'}],
            'nE7pV2wr': [{'jsvoa0I2': '0:106000100:0'}],
        })
        self.assertEqual(p.item_count(20, 106000100), 2)
        self.assertNotIn('nE7pV2wr', out_over)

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
        self.assertEqual(
            jbs.align_ha9g5scs_to_ops('[5, 50],-1,-1,-1,-1,-1,-1,-1,3,1', '92'),
            '5&50,-1,-1,-1,-1,-1,-1,-1,3,1',
        )
        self.assertEqual(
            jbs.align_ha9g5scs_to_ops('1:50,5:100,-1,-1,-1,-1,-1,-1,2,1', '93'),
            '1&50,5&100,-1,-1,-1,-1,-1,-1,2,1',
        )
        self.assertEqual(
            jbs.align_ha9g5scs_to_ops('3:30,-1,-1,-1,-1,-1,1,4,1@20000,0,100:0,800:0,5,100,1', '153@1024'),
            '3&30,-1,-1,-1,-1,-1,1,4,1@20000,0,100:0,800:0,5,100,1',
        )
        self.assertEqual(jbs.align_ha9g5scs_to_ops('', '0'), '0')
        self.assertEqual(jbs.align_ha9g5scs_to_ops('100', '1@2@3'), '100@0@0')
        self.assertEqual(jbs.align_ha9g5scs_to_ops('100@@200', '1@2@3'), '100@0@200')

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

            p1214 = _pair_by_progress(jp_compat._map_event_resources('1214001'))
            self.assertEqual(p1214['0'], [('200', '550420500.cpk'), ('300', '550420501.cpk')])
            self.assertEqual(p1214['1'], [('200', '550411100.cpk'), ('300', '550411006.cpk')])

            for rows in (jp_compat._map_event_resources('1940115'), jp_compat._mission_multi_scene_resources('6034012')[0]):
                p1940 = _pair_by_progress(rows)
                self.assertEqual(p1940['0'], [('200', '554140200.cpk'), ('300', '554141108.cpk')])
                self.assertEqual(p1940['1'], [('200', '554140100.cpk'), ('300', '554140109.cpk')])

            p6056 = _pair_by_progress(jp_compat._mission_multi_scene_resources('6056018')[0])
            self.assertEqual(p6056['0'], [('200', '555070600.cpk'), ('300', '555070601.cpk')])
            self.assertEqual(p6056['1'], [('200', '555070700.cpk'), ('300', '555070701.cpk')])
            self.assertEqual(p6056['2'], [('200', '555070500.cpk'), ('300', '555070801.cpk')])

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

        res_bad = ea.HANDLERS['DgG4Cy0F'](None, {'N7Bd3IuL': [{'fP8Nv0KZ': 'bad'}]})
        self.assertIsInstance(res_bad, dict)
        self.assertTrue(res_bad, 'DgG4Cy0F refusal must not return bare {}')
        self.assertIn('DW0rgk3C', res_bad)

        res_empty_pt = cs.reply_pipeline(None, reply_id='DgG4Cy0F', plaintext='', mid=None, spec_key='DgG4Cy0F')
        self.assertIsInstance(res_empty_pt, dict)
        self.assertTrue(res_empty_pt, 'DgG4Cy0F with empty plaintext must not return bare {}')
        self.assertIn('DW0rgk3C', res_empty_pt)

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


class TestSixRealmsExplorationFix(unittest.TestCase):

    MIDS = ('11720101', '11720201', '11720301', '11720401', '11720501', '11720601')
    TEMPLE_MIDS = ('11720701', '11720702', '11720703')
    BOSSES = {
        '11720101': '117201114',
        '11720201': '117202121',
        '11720301': '117203110',
        '11720401': '117204116',
        '11720501': '117205114',
        '11720601': '117206116',
    }
    POOL_RANGES = {
        '11720101': (101, 114),
        '11720201': (101, 121),
        '11720301': (101, 110),
        '11720401': (101, 116),
        '11720501': (101, 114),
        '11720601': (101, 116),
    }

    @staticmethod
    def _by_progress(rows):
        grouped = {}
        for r in rows:
            grouped.setdefault(str(r['0G7J2vfD']), []).append(r)
        return grouped

    @staticmethod
    def _files(rows, progress, dtype):
        return [r['pJ56sAEo'] for r in rows if str(r['0G7J2vfD']) == str(progress) and r['dX0SkK3j'] == dtype]

    def _expected_pool(self, mid):
        dun = mid[:6]
        lo, hi = self.POOL_RANGES[mid]
        return {f'{dun}{n}' for n in range(lo, hi)}

    def test_01_stage0_map_separation_across_all_six_missions(self):
        _fresh_player()
        stage0_maps = set()
        for idx, mid in enumerate(self.MIDS):
            rows, is_story = jp_compat._mission_multi_scene_resources(mid)
            self.assertFalse(is_story, mid)
            self.assertEqual(sorted(self._by_progress(rows).keys(), key=int), [str(i) for i in range(7)], mid)
            expected_map = f'550730{idx + 1}00.cpk'
            self.assertEqual(self._files(rows, 0, '200'), [expected_map], mid)
            stage0_maps.add(expected_map)
        self.assertEqual(len(stage0_maps), 6)
        req = json.dumps({'1zTjkp5B': [{'6uIYE15X': '11720301'}], 'jQsE54Iz': [{'qo3PECw6': '11720301'}]})
        out = cs.reply_pipeline(
            {'1IfDqR4n': [{'6uIYE15X': '11720301', '0G7J2vfD': '0', 'dX0SkK3j': '200', 'pJ56sAEo': 'bogus.cpk'}]},
            reply_id='jnw49dUq', plaintext=req, mid='11720301', spec_key='jnw49dUq',
        )
        self.assertEqual(self._files(out['1IfDqR4n'], 0, '200'), ['550730300.cpk'])
        self.assertNotIn('bogus.cpk', [r['pJ56sAEo'] for r in out['1IfDqR4n']])

    def test_02_torii_rotation_cycles_all_six_realms_from_any_start(self):
        _fresh_player()
        for idx, mid in enumerate(self.MIDS):
            rows, _ = jp_compat._mission_multi_scene_resources(mid)
            grouped = self._by_progress(rows)
            seen_maps = []
            for progress in range(6):
                pair_idx = (idx + progress) % 6
                self.assertEqual(self._files(rows, progress, '200'), [f'550730{pair_idx + 1}00.cpk'], f'{mid} progress {progress}')
                self.assertEqual(self._files(rows, progress, '300'), [f'550730{pair_idx + 1}0101.cpk'], f'{mid} progress {progress}')
                seen_maps.extend(self._files(rows, progress, '200'))
            self.assertEqual(sorted(seen_maps), [f'550730{i + 1}00.cpk' for i in range(6)], mid)
            stage0_sig = [(r['dX0SkK3j'], r['pJ56sAEo']) for r in grouped['0']]
            roundtrip_sig = [(r['dX0SkK3j'], r['pJ56sAEo']) for r in grouped['6']]
            self.assertEqual(roundtrip_sig, stage0_sig, f'{mid} roundtrip duplicates progress 0')

    def test_03_conditional_scene_replaces_general_only_while_effect_switch_off(self):
        p = _fresh_player()

        def grant(sid):
            pos = ps.switch_position(sid)
            self.assertIsNotNone(pos, sid)
            p.grant_switch(str(pos[0]), int(pos[1]))

        for idx, mid in enumerate(self.MIDS):
            rows, _ = jp_compat._mission_multi_scene_resources(mid)
            cond_progress = (6 - idx) % 6
            self.assertEqual(self._files(rows, cond_progress, '300'), ['55073010101.cpk'], mid)
            self.assertNotIn('550730101.cpk', [r['pJ56sAEo'] for r in rows], mid)
        grant('10313004')
        for idx, mid in enumerate(self.MIDS):
            rows, _ = jp_compat._mission_multi_scene_resources(mid)
            cond_progress = (6 - idx) % 6
            for progress in range(6):
                pair_idx = (idx + progress) % 6
                expected = '550730101.cpk' if pair_idx == 0 else f'550730{pair_idx + 1}0101.cpk'
                self.assertEqual(self._files(rows, progress, '300'), [expected], f'{mid} progress {progress}')
            self.assertNotIn('55073010101.cpk', [r['pJ56sAEo'] for r in rows if str(r['0G7J2vfD']) == str(cond_progress)], mid)
            cond_names = [r['pJ56sAEo'] for r in rows if str(r['0G7J2vfD']) == str(cond_progress)]
            self.assertIn('bg_Cold.acb', cond_names, mid)
            self.assertIn('bg_Snowstorm.acb', cond_names, mid)
        grant('10333001')
        for idx, mid in enumerate(self.MIDS):
            rows, _ = jp_compat._mission_multi_scene_resources(mid)
            self.assertNotIn('550730101.cpk', [r['pJ56sAEo'] for r in rows], mid)
            cond_progress = (6 - idx) % 6
            self.assertEqual(self._files(rows, cond_progress, '300'), ['55073010101.cpk'], mid)

    def test_04_ext_resource_dict_preserves_multiple_rows(self):
        _fresh_player()
        jp_compat._mission_multi_scene_resources('11720101')
        ext_by_mid = jp_compat._MISSION_MULTI_RES_CACHE[2]
        self.assertEqual(len(ext_by_mid['1121106']), 3)
        for mid in ('11720101', '11810702', '11810703', '1420202', '1910705'):
            self.assertEqual(len(ext_by_mid[mid]), 2, mid)
        self.assertEqual(str(ext_by_mid['11720101'][0].get('a3u6d1re')), '10313004')
        self.assertEqual(str(ext_by_mid['11720101'][1].get('a3u6d1re')), '0')
        raw_rows = ps._load_ndjson('F_MAP_EXT_RESOURCE_MST.ndjson').get('__rows__') or []
        expected_last = {}
        for raw in raw_rows:
            if isinstance(raw, dict) and str(raw.get('Lxj5u3WB')) == '1' and raw.get('6uIYE15X'):
                expected_last[str(raw['6uIYE15X'])] = raw
        for mid in ('1121106', '11810702', '11810703', '1420202', '1910705'):
            self.assertEqual(ext_by_mid[mid][-1].get('Y4PER0gB'), expected_last[mid].get('Y4PER0gB'), mid)
            self.assertEqual(ext_by_mid[mid][-1].get('a3u6d1re'), expected_last[mid].get('a3u6d1re'), mid)

    def test_05_temple_missions_single_group_own_scene(self):
        _fresh_player()
        expected_scenes = {
            '11720701': '550730701.cpk',
            '11720702': '550730702.cpk',
            '11720703': '550730703.cpk',
        }
        for mid in self.TEMPLE_MIDS:
            rows, is_story = jp_compat._mission_multi_scene_resources(mid)
            self.assertFalse(is_story, mid)
            self.assertEqual(sorted(self._by_progress(rows).keys()), ['0'], mid)
            self.assertEqual(self._files(rows, 0, '200'), ['550730700.cpk'], mid)
            self.assertEqual(self._files(rows, 0, '300'), [expected_scenes[mid]], mid)

    def test_06_pool_matches_own_dungeon_candidates_without_bosses(self):
        _fresh_player()
        all_bosses = set(self.BOSSES.values())
        for mid in self.MIDS:
            pool, why = jp_compat.exploration_pool(mid)
            self.assertEqual(why, 'six realms own dungeon pool', mid)
            self.assertEqual(set(pool), self._expected_pool(mid), mid)
            self.assertFalse(all_bosses & set(pool), mid)

    def test_07_encounters_present_and_confined_to_own_pool(self):
        _fresh_player()
        all_bosses = set(self.BOSSES.values())
        for mid in self.MIDS:
            bundle = bc.field_mission_bundle({}, cs.mission_row(mid))
            enc_rows = jp_compat.encount_rows(mid, bundle)
            self.assertTrue(enc_rows, mid)
            groups = {str(r['2fY1IomW']) for r in enc_rows}
            self.assertTrue(groups <= self._expected_pool(mid), mid)
            self.assertFalse(groups & all_bosses, mid)

    def test_08_bundle_slots_keep_all_six_realm_bosses(self):
        _fresh_player()
        all_bosses = set(self.BOSSES.values())
        for mid in self.MIDS:
            bundle = bc.field_mission_bundle({}, cs.mission_row(mid))
            slot_groups = {str(r['2fY1IomW']) for r in (bundle.get('Bi6hVv34') or []) if isinstance(r, dict) and r.get('2fY1IomW')}
            self.assertEqual(slot_groups & all_bosses, all_bosses, mid)

    def test_09_scenario_drops_fourteen_rows_with_empty_drop(self):
        _fresh_player()
        expected_keys = {'ja07xgLF', '2fY1IomW', 'Z0EN6jSh', 'xqartN26', '6Yc4RkdM', '9BetM2Ds', 'MZn8LC6H', 'g4voc2Aw', 'Vf5DGw07'}
        boss_slots = {
            '117201114': [('305461000', '1')],
            '117202121': [('305471000', '1')],
            '117203110': [('305481000', '1')],
            '117204116': [('305491000', '1')],
            '117205114': [('401121000', '1')],
            '117206116': [('305511000', '1'), ('305501000', '2')],
        }
        for rid in ('jnw49dUq', '29JRaDbd', 'BSq28mwY'):
            req = json.dumps({'jQsE54Iz': [{'qo3PECw6': '11720101'}]})
            spec = {'JR7jZci2': []} if rid in ('29JRaDbd', 'BSq28mwY') else {}
            out = cs.reply_pipeline(spec, reply_id=rid, plaintext=req, mid='11720101', spec_key=rid)
            jr = [r for r in (out.get('JR7jZci2') or []) if str(r.get('ja07xgLF', '')).startswith('11720')]
            self.assertEqual(len(jr), 14, rid)
            self.assertEqual(len({r['ja07xgLF'] for r in jr}), 12, rid)
            for r in jr:
                self.assertEqual(set(r.keys()), expected_keys, rid)
                self.assertEqual(r['9BetM2Ds'], '', rid)
                self.assertEqual(r['6Yc4RkdM'], '1', rid)
                self.assertIn((r['xqartN26'], r['Z0EN6jSh']), boss_slots[r['2fY1IomW']], rid)

    def test_09b_scenario_drop_row_order_parameter_and_117206116_slots(self):
        _fresh_player()
        self.assertEqual(jp_compat._scenario_drop_row('1', '2', '305511000', '')['Z0EN6jSh'], '1')
        self.assertEqual(jp_compat._scenario_drop_row('1', '2', '305501000', '', order='2')['Z0EN6jSh'], '2')
        self.assertEqual(jp_compat._scenario_drop_row('1', '2', '305501000', '', '2')['Z0EN6jSh'], '2')
        drops = jp_compat._six_realms_scenario_drops()
        self.assertEqual(len(drops), 14)
        for scen in ('11720601', '11720602'):
            got = sorted(
                (r['xqartN26'], r['Z0EN6jSh'])
                for r in drops
                if r['ja07xgLF'] == scen and r['2fY1IomW'] == '117206116'
            )
            self.assertEqual(got, [('305501000', '2'), ('305511000', '1')], scen)

    def test_10_scenario_drops_deduplicated_on_repeat(self):
        _fresh_player()
        req = json.dumps({'jQsE54Iz': [{'qo3PECw6': '11720201'}]})
        out1 = cs.reply_pipeline({'JR7jZci2': []}, reply_id='29JRaDbd', plaintext=req, mid='11720201', spec_key='29JRaDbd')
        jr1 = [r for r in (out1.get('JR7jZci2') or []) if str(r.get('ja07xgLF', '')).startswith('11720')]
        out2 = cs.reply_pipeline(
            {'JR7jZci2': list(out1.get('JR7jZci2') or [])},
            reply_id='29JRaDbd', plaintext=req, mid='11720201', spec_key='29JRaDbd',
        )
        jr2 = [r for r in (out2.get('JR7jZci2') or []) if str(r.get('ja07xgLF', '')).startswith('11720')]
        self.assertEqual(len(jr1), 14)
        self.assertEqual(len(jr2), 14)

    def test_11_dragon_king_no_regression(self):
        _fresh_player()
        rows, is_story = jp_compat._mission_multi_scene_resources('1920101')
        self.assertFalse(is_story)
        self.assertEqual(sorted(self._by_progress(rows).keys()), [str(i) for i in range(8)])
        pool, _ = jp_compat.exploration_pool('1920801')
        self.assertEqual(len(pool), 41)

    def test_12_snapshot_includes_six_realms_and_temple_only_new(self):
        _fresh_player()
        missions_jp = ps._load_ndjson('F_MISSION_MST.ndjson', 'qo3PECw6')
        with_rows = set()
        for mid, row in missions_jp.items():
            if mid == '__rows__' or not isinstance(row, dict):
                continue
            rows, _ = jp_compat._mission_multi_scene_resources(mid)
            if rows:
                with_rows.add(mid)
        self.assertGreaterEqual(len(with_rows), 123)
        for mid in self.MIDS + self.TEMPLE_MIDS:
            self.assertIn(mid, with_rows)
        for mid in ('11430501', '11430601', '12510702', '12511505'):
            rows, _ = jp_compat._mission_multi_scene_resources(mid)
            self.assertEqual(rows, [], mid)

    def test_13_zero_wave_pushed_switch_recorded_for_six_realms(self):
        p = _fresh_player()
        p.data['exvius_repeat'] = {'attempt': {'mid': '11720101', 'status': 'completed', 'cleared': True, 'normal_rewards_recorded': True}}
        req = json.dumps({'jQsE54Iz': [{'qo3PECw6': '11720101', 'dIPkNn61': '10336003'}]})
        buf = io.StringIO()
        with contextlib.redirect_stdout(buf):
            fb.record_pushed_switches(req)
        pos = ps.switch_position('10336003')
        self.assertIsNotNone(pos)
        self.assertIn(pos[1], p.switches.get(str(pos[0]), set()))

    def test_14_no_evidence_no_grant_for_six_realms_switches(self):
        p = _fresh_player()
        self.assertEqual(jp_compat.STORY_MAP_EVENT_SYNC_PAIRS, (('10313500', '10313002'), ('20530002', '10313004')))
        for sid in ('10336003', '10337003', '10338003', '10333005'):
            pos = ps.switch_position(sid)
            self.assertIsNotNone(pos, sid)
            self.assertNotIn(pos[1], p.switches.get(str(pos[0]), set()), sid)

    def test_15_missing_ext_rows_for_three_missions_remain_safe(self):
        _fresh_player()
        jp_compat._mission_multi_scene_resources('11720101')
        missions, dungeons, ext_by_mid = jp_compat._MISSION_MULTI_RES_CACHE
        for mid in ('11720301', '11720401', '11720501'):
            self.assertEqual(len(ext_by_mid.get(mid) or []), 1, mid)
        stripped = {k: list(v) for k, v in ext_by_mid.items()}
        for mid in ('11720301', '11720401', '11720501'):
            stripped[mid] = []
        old_cache = jp_compat._MISSION_MULTI_RES_CACHE
        try:
            jp_compat._MISSION_MULTI_RES_CACHE = (missions, dungeons, stripped)
            for idx, mid in enumerate(('11720301', '11720401', '11720501')):
                rows, is_story = jp_compat._mission_multi_scene_resources(mid)
                self.assertFalse(is_story, mid)
                self.assertTrue(rows, mid)
                self.assertEqual(self._files(rows, 0, '200'), [f'550730{idx + 3}00.cpk'], mid)
                self.assertEqual(self._files(rows, 0, '300')[0], f'550730{idx + 3}0101.cpk', mid)
        finally:
            jp_compat._MISSION_MULTI_RES_CACHE = old_cache


class TestFieldCharacterIdSync(unittest.TestCase):

    @staticmethod
    def _pipe(reply_id: str, req_obj: dict | None, mid: str | None = None, base_spec: dict | None = None) -> dict:
        spec = copy.deepcopy(base_spec) if base_spec is not None else {'LhVz6aD2': [{'9Tbns0eI': '100000001'}]}
        pt = json.dumps(req_obj) if req_obj is not None else ''
        return cs.reply_pipeline(spec, reply_id=reply_id, plaintext=pt, mid=mid, spec_key=reply_id)

    def test_01_town_in_and_out_character_ids_and_s1_reset(self):
        _fresh_player()
        shared_spec = {'LhVz6aD2': [{'9Tbns0eI': '100000001'}]}
        out_nat = cs.reply_pipeline(
            shared_spec, reply_id='8EYGrg76',
            plaintext=json.dumps({'JcxS6A8N': [{'Gh92V3Tx': '13102'}]}),
            mid=None, spec_key='8EYGrg76',
        )
        self.assertEqual(out_nat['LhVz6aD2'][0]['GBjEs49R'], '12')
        self.assertNotIn('GBjEs49R', shared_spec['LhVz6aD2'][0], 'must not mutate shared spec dict')

        for tid in ('12104', '13101', '13104', '14201', '14203', '14204'):
            out = self._pipe('8EYGrg76', {'JcxS6A8N': [{'Gh92V3Tx': tid}]})
            self.assertEqual(out['LhVz6aD2'][0]['GBjEs49R'], '18', f'Raegen town {tid}')

        for tid in ('21101', '21301', '25101'):
            out = self._pipe('8EYGrg76', {'JcxS6A8N': [{'Gh92V3Tx': tid}]})
            self.assertEqual(out['LhVz6aD2'][0]['GBjEs49R'], '33', f'S3 town {tid}')

        out_s4 = self._pipe('8EYGrg76', {'JcxS6A8N': [{'Gh92V3Tx': '40101'}]})
        self.assertEqual(out_s4['LhVz6aD2'][0]['GBjEs49R'], '50')

        out_s1 = self._pipe('8EYGrg76', {'JcxS6A8N': [{'Gh92V3Tx': '1101'}]})
        self.assertEqual(out_s1['LhVz6aD2'][0]['GBjEs49R'], '1')

        out_hub = self._pipe('8EYGrg76', {'JcxS6A8N': [{'Gh92V3Tx': '9031'}]})
        self.assertEqual(out_hub['LhVz6aD2'][0]['GBjEs49R'], '1')

        out_exit = self._pipe('sJcMPy04', {'JcxS6A8N': [{'Gh92V3Tx': '13102'}]})
        self.assertEqual(out_exit['LhVz6aD2'][0]['GBjEs49R'], '1')

    def test_02_mission_start_continue_and_resource_load(self):
        _fresh_player()
        cases = [
            ('11311506', '18'),
            ('11211706', '18'),
            ('11420806', '18'),
            ('11315101', '12'),
            ('11210105', '12'),
            ('12510701', '33'),
            ('30870101', '33'),
            ('7490101', '12'),
            ('63440101', '12'),
            ('7640101', '12'),
            ('21010104', '50'),
            ('32830101', '50'),
            ('30420101', '1'),
            ('1110104', '1'),
        ]
        for mid, expected in cases:
            out = self._pipe('29JRaDbd', {'jQsE54Iz': [{'qo3PECw6': mid}]}, mid=mid)
            self.assertEqual(out['LhVz6aD2'][0]['GBjEs49R'], expected, f'MissionStart {mid}')
            out_w = self._pipe('BSq28mwY', {'jQsE54Iz': [{'qo3PECw6': mid}]}, mid=mid)
            self.assertEqual(out_w['LhVz6aD2'][0]['GBjEs49R'], expected, f'WaveStart {mid}')
            out_c = self._pipe('LuCN4tU5', {'jQsE54Iz': [{'qo3PECw6': mid}]}, mid=mid)
            self.assertEqual(out_c['LhVz6aD2'][0]['GBjEs49R'], expected, f'MissionContinue {mid}')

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

    def test_01_paired_esper_chambers_symmetric_buffed_totals_and_valid_item_mst(self):
        import battle_content as bc

        jp_compat.install_dungeon_key_drops(None)
        item_mst = ps._load_ndjson('F_ITEM_MST.ndjson', 'tL6G9egd')

        paired = {
            '2111104': {
                '20:107003000': 20, '20:107003100': 20,
                '20:107001900': 15, '20:107002000': 15,
                '20:106210600': 60, '20:106210700': 60, '20:106210200': 40,
            },
            '2111105': {
                '20:107002900': 20, '20:107003300': 20,
                '20:107001800': 15, '20:107002500': 15,
                '20:106210500': 60, '20:106210900': 60, '20:106210200': 40,
            },
            '2111106': {
                '20:107003200': 20, '20:107002800': 20,
                '20:107002400': 15, '20:107001700': 15,
                '20:106210800': 60, '20:106210400': 60, '20:106210200': 40,
            },
            '2111107': {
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
            last_map = {
                f'{p[0]}:{p[1]}': int(p[2])
                for s in fb.st.LAST_DROPS[mid]
                for p in (s.split(':'),)
            }
            self.assertEqual(last_map, expected, f'{mid} LAST_DROPS mismatch')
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


class TestChronicleMedalAndChallengeRewards(unittest.TestCase):
    def _wave_clear_req(self, mid, wave_turns):
        csv = ','.join('%d:100%d:%d' % (wave, wave, turns) for wave, turns in wave_turns)
        return json.dumps({
            'jQsE54Iz': [{'qo3PECw6': str(mid)}],
            '09HRWXDf': [{'Wdi3MAs2': '0', 'S4U09svH': '0'}],
            '2urzfX6d': [{'69ieJGhD': csv}],
        })

    def _spec(self):
        return {'09HRWXDf': [{}]}

    def _rolled_rows(self, mid):
        jp_compat.install_dungeon_key_drops(None)
        bundle = bc.assemble(int(mid))
        self.assertIsNotNone(bundle, mid)
        rolled = fb.roll_drops(bundle, mid=mid, is_battle_bundle=True)
        return rolled['y35YvQjZ']

    def _token_totals(self, rows):
        totals = {}
        for row in rows:
            for tok in str(row.get('9BetM2Ds') or '').split(','):
                if not tok.strip():
                    continue
                parts = tok.strip().split(':')
                key = '%s:%s' % (parts[0], parts[1])
                totals[key] = totals.get(key, 0) + int(parts[2])
        return totals

    def _last_row_tokens(self, rows):
        result = {}
        for tok in str(rows[-1].get('9BetM2Ds') or '').split(','):
            if not tok.strip():
                continue
            parts = tok.strip().split(':')
            result['%s:%s' % (parts[0], parts[1])] = (int(parts[2]), parts[3] if len(parts) >= 4 else '')
        return result

    def _challenge_ids(self, mid):
        rows = jp_compat._chronicle_master_data()['challenges_by_mid'][str(mid)]
        return {str(r['id']) for r in rows}

    def test_ffxv_bundles_keep_brave_and_gain_medal(self):
        cases = (
            ('71500101', '235035700', 10, '260000260', 12),
            ('71500106', '235035700', 60, '260000260', 66),
            ('71500110', '235035700', 100, '260000260', 132),
            ('71500301', '235036000', 5, '260000260', 12),
        )
        for mid, medal_id, medal_count, brave_id, brave_total in cases:
            rows = self._rolled_rows(mid)
            totals = self._token_totals(rows)
            self.assertEqual(totals.get('20:%s' % brave_id), brave_total, mid)
            self.assertEqual(totals.get('20:%s' % medal_id), medal_count, mid)
            last = self._last_row_tokens(rows)
            self.assertEqual(last.get('20:%s' % medal_id), (medal_count, '100'), mid)
        rows = self._rolled_rows('71500210')
        totals = self._token_totals(rows)
        self.assertNotIn('20:235035800', totals)
        self.assertIn('260000260', str(rows[0].get('9BetM2Ds') or ''))
        last_brave = sum(
            int(tok.strip().split(':')[2])
            for tok in str(rows[-1].get('9BetM2Ds') or '').split(',')
            if tok.strip() and tok.strip().split(':')[1] == '260000260'
        )
        self.assertEqual(last_brave, 132)

    def test_other_series_chronicle_medal_shortfall(self):
        self.assertEqual(jp_compat._chronicle_medal_drop_table()['71100110'], '20:235037000:50:100')
        self.assertEqual(jp_compat._chronicle_medal_drop_table()['70700210'], '20:235037400:50:100')
        cases = (
            ('71100101', '235037000', 5, '260000300', 12),
            ('71100110', '235037000', 50, '260000300', 132),
            ('70700201', '235037400', 5, '260000010', 12),
            ('70700210', '235037400', 50, '260000010', 132),
        )
        for mid, medal_id, medal_count, brave_id, brave_total in cases:
            rows = self._rolled_rows(mid)
            totals = self._token_totals(rows)
            self.assertEqual(totals.get('20:%s' % medal_id), medal_count, mid)
            self.assertEqual(totals.get('20:%s' % brave_id), brave_total, mid)
            self.assertNotIn('20:235036900', totals, mid)
            mission_name = str(ps._load_ndjson('F_MISSION_MST.ndjson', 'qo3PECw6')[mid].get('G4L0YIB2') or '')
            self.assertIn('Lv%d' % int(mid[-2:]), mission_name, mid)

    def test_challenge_pays_medal_and_brave_once(self):
        p = _fresh_player()
        req = _clear_req('71500106', True)
        er.repeat_challenge_rewards(self._spec(), '71500106', req)
        self.assertEqual(p.item_count(20, 235035700), 100)
        self.assertEqual(p.item_count(20, 260000260), 1000)
        self.assertEqual(int(p.currencies.get('lapis_free', 0)), 100)
        attempt = p.data['exvius_repeat']['attempt']
        self.assertEqual(attempt.get('status'), 'completed')
        self.assertIs(attempt.get('cleared'), True)
        er.repeat_challenge_rewards(self._spec(), '71500106', req)
        self.assertEqual(p.item_count(20, 235035700), 100)
        self.assertEqual(p.item_count(20, 260000260), 1000)
        self.assertEqual(int(p.currencies.get('lapis_free', 0)), 100)

    def test_wave_two_condition(self):
        p = _fresh_player()
        req = self._wave_clear_req('71500206', [(1, 3), (2, 3)])
        er.repeat_challenge_rewards(self._spec(), '71500206', req)
        self.assertEqual(p.item_count(20, 235035800), 100)
        self.assertEqual(p.item_count(20, 260000260), 1000)
        p2 = _fresh_player()
        req2 = self._wave_clear_req('71500206', [(1, 3), (2, 6)])
        er.repeat_challenge_rewards(self._spec(), '71500206', req2)
        self.assertEqual(p2.item_count(20, 235035800), 0)
        self.assertEqual(p2.item_count(20, 260000260), 0)

    def test_legacy_save_backfill_idempotent(self):
        p = _fresh_player()
        cids = self._challenge_ids('71500106')
        p.data['progress']['cleared_challenges']['71500106'] = set(cids)
        p.data['progress']['paid_challenges']['71500106'] = set(cids)
        granted = jp_compat._backfill_chronicle_challenge_items(p)
        self.assertTrue(granted)
        self.assertEqual(p.item_count(20, 235035700), 100)
        self.assertEqual(p.item_count(20, 260000260), 1000)
        self.assertIn({'kind': 60, 'id': 903021540, 'count': 1}, granted)
        self.assertEqual(int(p.currencies.get('lapis_free', 0)), 0)
        ledger = p.data['jp_chronicle_claims_v1']['71500106']
        self.assertIn('20:235035700:0', ledger)
        self.assertIn('20:260000260:0', ledger)
        entries = p.data['exvius_repeat']['non_lapis_claims']['71500106']['715001062']['entries']
        self.assertIn('20:235035700:0', entries)
        granted2 = jp_compat._backfill_chronicle_challenge_items(p)
        self.assertEqual(granted2, [])
        self.assertEqual(p.item_count(20, 235035700), 100)
        self.assertEqual(p.item_count(20, 260000260), 1000)


    def test_ascension_stone_challenge_once(self):
        p = _fresh_player()
        req = _clear_req('71100103', True)
        er.repeat_challenge_rewards(self._spec(), '71100103', req)
        self.assertEqual(p.item_count(20, 235036900), 1)
        er.repeat_challenge_rewards(self._spec(), '71100103', req)
        self.assertEqual(p.item_count(20, 235036900), 1)
        rows = self._rolled_rows('71100103')
        totals = self._token_totals(rows)
        self.assertNotIn('20:235036900', totals)
        self.assertEqual(totals.get('20:235037000'), 15)

    def test_non_chronicle_no_regression(self):
        table = jp_compat._chronicle_medal_drop_table()
        mission_ids = jp_compat._chronicle_mission_ids()
        self.assertNotIn('2111104', table)
        self.assertNotIn('2111104', mission_ids)
        self.assertNotIn('9500101', table)
        self.assertNotIn('32990101', table)
        rows = self._rolled_rows('2111104')
        expected = {
            '20:107003000': 20, '20:107003100': 20,
            '20:107001900': 15, '20:107002000': 15,
            '20:106210600': 60, '20:106210700': 60, '20:106210200': 40,
        }
        self.assertEqual(self._token_totals(rows), expected)

    def test_frozen_player_untouched(self):
        p = _fresh_player(mode='frozen')
        cids = self._challenge_ids('71500106')
        p.data['progress']['cleared_challenges']['71500106'] = set(cids)
        p.data['progress']['paid_challenges']['71500106'] = set(cids)
        self.assertFalse(jp_compat._ensure_pending_attempt(p, '71500106', self._spec()))
        self.assertEqual(jp_compat._backfill_chronicle_challenge_items(p), [])
        self.assertEqual(jp_compat._note_chronicle_condition75_unjudgeable(p, '71500206', _clear_req('71500206', True)), 0)
        er.repeat_challenge_rewards(self._spec(), '71500106', _clear_req('71500106', True))
        self.assertEqual(p.item_count(20, 235035700), 0)
        self.assertEqual(p.item_count(20, 260000260), 0)
        attempt = (p.data.get('exvius_repeat') or {}).get('attempt') or {}
        self.assertEqual(attempt, {})
        self.assertFalse(p.data.get('jp_chronicle_claims_v1'))

    def test_pending_attempt_replaces_other_mission(self):
        p = _fresh_player()
        self.assertTrue(er.begin_attempt(p, '71500101'))
        attempt = p.data['exvius_repeat']['attempt']
        self.assertEqual(attempt.get('mid'), '71500101')
        self.assertEqual(attempt.get('status'), 'pending')
        self.assertEqual(int(attempt.get('sequence', 0)), 1)
        self.assertTrue(jp_compat._ensure_pending_attempt(p, '71500106', self._spec()))
        attempt = p.data['exvius_repeat']['attempt']
        self.assertEqual(attempt.get('mid'), '71500106')
        self.assertEqual(attempt.get('status'), 'pending')
        self.assertEqual(int(attempt.get('sequence', 0)), 2)
        self.assertFalse(jp_compat._ensure_pending_attempt(p, '71500106', self._spec()))
        self.assertEqual(int(p.data['exvius_repeat']['attempt'].get('sequence', 0)), 2)
        er.repeat_challenge_rewards(self._spec(), '71500106', _clear_req('71500106', True))
        self.assertEqual(p.item_count(20, 235035700), 100)
        attempt = p.data['exvius_repeat']['attempt']
        self.assertEqual(attempt.get('status'), 'completed')
        self.assertEqual(int(attempt.get('sequence', 0)), 2)
        self.assertFalse(jp_compat._ensure_pending_attempt(p, '71500106', self._spec()))
        attempt = p.data['exvius_repeat']['attempt']
        self.assertEqual(attempt.get('status'), 'completed')
        self.assertEqual(int(attempt.get('sequence', 0)), 2)

    def test_backfill_mails_when_not_creditable(self):
        p = _fresh_player()
        p.data['progress']['cleared_challenges']['71500106'] = {'715001062'}
        p.data['progress']['paid_challenges']['71500106'] = {'715001062'}
        p._can_credit = lambda row: False
        try:
            jp_compat._backfill_chronicle_challenge_items(p, '71500106')
        finally:
            p.__dict__.pop('_can_credit', None)
        self.assertEqual(p.item_count(20, 235035700), 0)
        self.assertEqual(len(p.mailbox), 1)
        parked = p.data.get('jp_orphan_rewards') or []
        self.assertTrue(any(
            int(e.get('kind', -1)) == 20 and int(e.get('id', -1)) == 235035700 and int(e.get('count', 0)) == 100
            for e in parked if isinstance(e, dict)
        ))
        ledger = p.data['jp_chronicle_claims_v1']['71500106']
        self.assertIn('20:235035700:0', ledger)
        entries = p.data['exvius_repeat']['non_lapis_claims']['71500106']['715001062']['entries']
        self.assertIn('20:235035700:0', entries)
        jp_compat._backfill_chronicle_challenge_items(p, '71500106')
        self.assertEqual(p.item_count(20, 235035700), 0)
        self.assertEqual(len(p.mailbox), 1)

    def test_condition75_unjudgeable_instrumented(self):
        p = _fresh_player()
        bad = self._wave_clear_req('71500206', [(1, 3)])
        buf = io.StringIO()
        with contextlib.redirect_stdout(buf):
            count = jp_compat._note_chronicle_condition75_unjudgeable(p, '71500206', bad)
        self.assertGreaterEqual(count, 1)
        self.assertIn('condition 75', buf.getvalue())
        logged = int(p.data['jp_chronicle_cond75_unjudgeable']['71500206'])
        self.assertGreaterEqual(logged, 1)
        good = self._wave_clear_req('71500206', [(1, 3), (2, 3)])
        buf2 = io.StringIO()
        with contextlib.redirect_stdout(buf2):
            count2 = jp_compat._note_chronicle_condition75_unjudgeable(p, '71500206', good)
        self.assertEqual(count2, 0)
        self.assertEqual(int(p.data['jp_chronicle_cond75_unjudgeable']['71500206']), logged)
        self.assertEqual(jp_compat._note_chronicle_condition75_unjudgeable(p, '2111104', bad), 0)

    def test_defeat_synthesizes_no_payment(self):
        p = _fresh_player()
        er.repeat_challenge_rewards(self._spec(), '71500106', _clear_req('71500106', False))
        self.assertEqual(p.item_count(20, 235035700), 0)
        self.assertEqual(p.item_count(20, 260000260), 0)
        self.assertEqual(int(p.currencies.get('lapis_free', 0)), 0)
        attempt = p.data['exvius_repeat']['attempt']
        self.assertEqual(attempt.get('status'), 'completed')
        self.assertIs(attempt.get('cleared'), False)


class TestV021GLFragmentTrialsAndShop(unittest.TestCase):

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
        self.assertEqual(len(ex_310), 68)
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

        owned_pool = by_did[did_owned]
        self.assertEqual(len(owned_pool), 568)
        shop_ex_310 = ex_310 & owned_pool
        self.assertEqual(len(shop_ex_310), 61)
        self.assertFalse(owned_pool & prism_310, '6* prisms leaked into fragment select shop')

        for iid in sorted(shop_ex_310):
            pid = pids_by_did_iid[(did_owned, iid)]
            nm = lbls[pid]['name']
            self.assertNotEqual(nm, iid, f'missing Korean label for 310* fragment {iid}')
            self.assertFalse(nm.isdigit(), f'numeric fallback label for {iid}: {nm!r}')

        gl_nva_310 = {'310000620', '310000630', '310000650', '310000660', '310000750'}
        self.assertEqual(shop_ex_310 & by_did[did_nva], gl_nva_310)
        self.assertEqual(shop_ex_310 & by_did[did_ffbe], shop_ex_310 - gl_nva_310)
        self.assertFalse(shop_ex_310 & by_did[did_collab], 'GL 401* fragments misclassified as Collab')

        p = _fresh_player()
        p.data['roster'].clear()
        p.grant_unit('401009907')
        p.grant_unit('401008407')
        p.grant_unit('401006806')
        out = sc.entry({}, {'hyKs6Sn9': [{'JV8AIH3n': '5'}]})
        owned_shown = {
            str(pr['P4puB2ch']).split(':')[1]
            for pr in (out.get('TPrh6Ay3') or [])
            if str(pr.get('3X1gLufw')) == did_owned
        }
        self.assertEqual(owned_shown, {'310000590', '310000750'})
        self.assertNotIn('310000350', owned_shown)

        p.grant_item(20, 106213510, 2)
        target_pid = pids_by_did_iid[(did_ffbe, '310000590')]
        buy_out = sc.purchase({}, {'4mrD6JuA': [{'jPV7Xc4N': target_pid, 'Qy5EvcK1': '1'}]})
        self.assertIn('4owH1uT2', buy_out)
        self.assertEqual(p.item_count(20, 106213510), 1)
        self.assertEqual(p.item_count(20, 310000590), 5)


class TestMasterCardShopAndSublimation(unittest.TestCase):
    def test_01_raid_coin_shop_sells_master_card_and_sublimation_consumes_it(self):
        p = _fresh_player()
        details, products, offers = sc.catalogue()
        raid = next(d for d in details if d['6uvHX2JG'] == '레이드 코인 교환소')
        self.assertEqual(raid['0GgK6ytT'], '20:106301500')
        card = next(
            pr for pr in products
            if pr['3X1gLufw'] == raid['3X1gLufw'] and pr['P4puB2ch'].startswith('20:240000100:')
        )
        offer = offers[card['jPV7Xc4N']]
        self.assertEqual(offer['price'], 100)
        self.assertEqual(offer['limit'], 2147483647)
        self.assertEqual(tuple(offer['cost']), (20, '106301500'))
        self.assertEqual(offer['rewards'], [{'kind': 20, 'id': 240000100, 'count': 1}])

        p.grant_item(20, 106301500, 10000)
        out = sc.purchase({}, {'4mrD6JuA': [{'jPV7Xc4N': card['jPV7Xc4N'], 'Qy5EvcK1': '1'}]})
        self.assertIn('4owH1uT2', out)
        self.assertEqual(p.item_count(20, 240000100), 1)
        self.assertEqual(p.item_count(20, 106301500), 9900)

        p.data['roster'].clear()
        unit = p.grant_unit('100046607')
        iid = str(unit['instance_id'])
        req = {'x3tm7qUF': [{'og2GHy49': iid}]}
        ea.HANDLERS['a54L9CKY']({}, req)
        self.assertEqual(p.item_count(20, 240000100), 0)
        self.assertTrue(p.data['exvius_sublimation']['slots'][iid])
        ea.HANDLERS['a54L9CKY']({}, req)
        self.assertEqual(p.item_count(20, 240000100), 0)

        p.currencies['lapis_free'] = 1000
        ea.HANDLERS['23fbcXt4']({}, {'w7J3XBtq': [{'og2GHy49': iid}]})
        self.assertFalse(p.data['exvius_sublimation']['slots'][iid])
        self.assertEqual(p.currencies['lapis_free'], 500)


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

        self.assertTrue(
            getattr(ps.PlayerState.set_player_emblem, '_jp_emblem_fix_wrapped', False),
            'install_emblem_setting_fix() wrapper is not installed on PlayerState.set_player_emblem',
        )

        valid_eid = int(ps.emblem_mst_ids()[0])
        self.assertIsNotNone(ps.emblem_mst(valid_eid))

        self.assertTrue(p.set_player_emblem(valid_eid))
        self.assertEqual(p.data['profile']['player_emblem_id'], valid_eid)
        self.assertTrue(p.dirty)
        self.assertEqual(p.data['profile']['owned_emblems'], [valid_eid])
        self.assertIn(str(valid_eid), [r['0w6XzofV'] for r in p.emblem_rows()])

        p.dirty = False
        self.assertTrue(p.set_player_emblem(valid_eid))
        self.assertFalse(p.dirty)

        second_eid = next(
            (int(i) for i in ps.emblem_mst_ids()[1:] if ps.emblem_mst(int(i)) is not None),
            valid_eid,
        )
        p.data['profile']['player_emblem_id'] = 'corrupt'
        self.assertTrue(p.set_player_emblem(second_eid))
        self.assertEqual(p.data['profile']['player_emblem_id'], second_eid)
        self.assertIn(str(second_eid), [r['0w6XzofV'] for r in p.emblem_rows()])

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

    def test_03_melfikya_all_equip_categories_and_tfa_start_accepts_armor_and_accessory(self):
        import jp_equip_grow as eg
        import jp_missing_handlers as jmh

        expected_csv = ','.join(str(c) for c in eg.ALL_CATEGORIES)
        jmh_csv = jmh._equip_grow_categories()
        self.assertEqual(jmh_csv, expected_csv)
        self.assertEqual(eg.CATEGORY_CSV, expected_csv)
        self.assertTrue({'50', '51', '52', '53', '60'} <= set(jmh_csv.split(',')))

        equips = eg._equip_table(ps)
        armor_id = next(
            eid for eid, row in equips.items()
            if str((row or {}).get('8DZGF4Nn') or '') in ('50', '51', '52', '53')
        )
        acc_id = next(
            eid for eid, row in equips.items()
            if str((row or {}).get('8DZGF4Nn') or '') == '60'
        )
        self.assertEqual(eg._event_info_record(ps, _fresh_player())['h3N2ZU5Q'], expected_csv)

        for equip_id in (armor_id, acc_id):
            p = _fresh_player()
            p.data['orbs']['equip_grow']['point'] = 10
            p.grant_equipment(int(equip_id), 1)
            start = ea.HANDLERS['BSq28mwY']({}, {'jQsE54Iz': [{'qo3PECw6': '7860101', 'J1YX9kmM': equip_id}]})
            self.assertNotIn('bCf65yoK', start)
            self.assertEqual(p.orb_view('equip_grow')[0], 9)
            rec = start['uRZxw78i'][0]
            self.assertEqual(rec['J1YX9kmM'], equip_id)
            self.assertEqual(rec['cEVau7d8'], '0')
            cid = rec['XjLm3Y0r']
            self.assertEqual(int(cid), eg.CUSTOM_OFFSET + 1)
            self.assertEqual(eg.eg_state(p)['custom'][cid]['base_item_id'], equip_id)
            self.assertEqual(
                [r for r in p.data['inventory']['equipment'] if str(r.get('item_id')) == equip_id],
                [],
            )

        p = _fresh_player()
        orbs_before = p.orb_view('equip_grow')[0]
        err = ea.HANDLERS['BSq28mwY']({}, {'jQsE54Iz': [{'qo3PECw6': '7860101', 'J1YX9kmM': '999999999'}]})
        self.assertIn('bCf65yoK', err)
        self.assertEqual(err['bCf65yoK'][0]['Wk1v6upb'], '선택한 장비를 사용할 수 없습니다.')
        self.assertEqual(p.orb_view('equip_grow')[0], orbs_before)

    def test_04_apply_emblem_setting_normalizes_placeholder_uid_through_pipeline(self):
        import ffbe_pipeline as pl

        self.assertTrue(getattr(fp.apply_emblem_setting, '_jp_emblem_apply_wrapped', False))
        self.assertTrue(getattr(pl.apply_emblem_setting, '_jp_emblem_apply_wrapped', False))
        emblem_step = next(s for s in pl.PIPELINE if s.key == 'apply_emblem_setting')
        self.assertTrue(getattr(emblem_step.call, '_jp_emblem_apply_wrapped', False))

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

        p_direct = _fresh_player()
        p_direct.data.setdefault('identity', {})['user_id'] = '587197206'
        p_direct.data.setdefault('profile', {})['owned_emblems'] = []
        p_direct.data['profile']['player_emblem_id'] = 0
        direct_out = fp.apply_emblem_setting(ld_payload, {})
        self.assertEqual(p_direct.data['profile']['player_emblem_id'], 10301)
        self.assertIn('10301', [r.get('0w6XzofV') for r in (direct_out or {}).get('3Ys8WPS6', [])])

        p = _fresh_player()
        p.data.setdefault('identity', {})['user_id'] = '587197206'
        p.data.setdefault('profile', {})['owned_emblems'] = []
        p.data['profile']['player_emblem_id'] = 0

        out = cs.reply_pipeline({}, reply_id='19YwqU2T', plaintext=ld_payload, mid=None, spec_key='19YwqU2T')
        self.assertEqual(p.data['profile']['player_emblem_id'], 10301)
        self.assertIn('10301', [r.get('0w6XzofV') for r in (out or {}).get('3Ys8WPS6', [])])
        self.assertEqual(((out or {}).get('3oU9Ktb7') or [{}])[0].get('n69quiCJ'), '10301')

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

        b_3299 = bc.assemble('32990101')
        self.assertIsNotNone(b_3299)
        rolled = fb.roll_drops(b_3299, mid='32990101', is_battle_bundle=True)
        drops_3299 = [r.get('9BetM2Ds', '') for r in rolled['y35YvQjZ']]
        self.assertIn('20:260000450:20:100', drops_3299[0])
        self.assertIn('20:360005400:20:100', drops_3299[0])
        self.assertIn('20:260000450:20', fb.st.LAST_DROPS['32990101'])
        self.assertIn('20:360005400:20', fb.st.LAST_DROPS['32990101'])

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


class TestHeroTowerSurvivalWaveAlignment(unittest.TestCase):

    B_VERSION_FLOORS = ('10000101', '10000102', '10000103', '10000104', '10000105')

    def test_01_b_version_floors_serve_original_phase_with_matching_wave_judge(self):
        _fresh_player()
        for mid in self.B_VERSION_FLOORS:
            self.assertEqual(ps.mission_wave_count(mid), 2, f'original master wave count {mid}')
            self.assertEqual(cs.mission_wave_count(mid), 1, f'served wave count {mid}')
            origin: dict = {}
            bundle = bc.assemble(mid, origin=origin)
            self.assertIsNotNone(bundle)
            self.assertEqual(origin.get('where'), 'index-jp')
            combat = [row for row in (bundle.get('an6TB4WS') or [])
                      if str(row.get('gou39JeI')) == '2']
            self.assertEqual(len(combat), 1, f'combat phases {mid}')
            self.assertTrue(all(str(row.get('qo3PECw6')) == mid for row in combat))
            self.assertGreaterEqual(cs.mission_wave_count(mid), len(combat))
            self.assertTrue(jbs._passes(bundle, mid))
            self.assertTrue(bundle.get('bV34YIJQ'))
            monster_ids = {str(row.get('xqartN26')) for row in bundle['bV34YIJQ']}
            self.assertTrue(monster_ids)
            self.assertTrue({str(row.get('xqartN26')) for row in bundle.get('wbet57nF') or []} >= monster_ids)

    def test_02_other_survival_areas_and_normal_missions_keep_declared_waves(self):
        _fresh_player()
        for mid, waves in (('10010101', 1), ('10020101', 1), ('10030101', 1),
                           ('10030301', 2), ('10040101', 1), ('10040301', 2),
                           ('10060101', 1), ('10070101', 1)):
            self.assertEqual(ps.mission_wave_count(mid), waves, mid)
            self.assertEqual(cs.mission_wave_count(mid), waves, mid)
        for mid in ('1110100', '1110101'):
            self.assertEqual(cs.mission_wave_count(mid), ps.mission_wave_count(mid), mid)
        self.assertEqual(jp_survival.aligned_wave_count('1110100', 2), 2)

    def test_03_b_version_second_assemble_is_stable(self):
        _fresh_player()
        first = bc.assemble('10000102', origin={})
        second = bc.assemble('10000102', origin={})
        self.assertIsNotNone(first)
        self.assertIsNotNone(second)
        self.assertEqual([row.get('6v7y3QcJ') for row in first['an6TB4WS']],
                         [row.get('6v7y3QcJ') for row in second['an6TB4WS']])
        self.assertEqual([row.get('qo3PECw6') for row in first['an6TB4WS']],
                         ['10000102'])

    def test_04_survival_event_rows_group_each_tower_under_one_event(self):
        _fresh_player()
        groups = jp_survival.payload('cH9DnW03')
        rows = groups[jp_survival.EVENT_TAG]
        areas = [str(row.get('uv60hgDW')) for row in rows]
        self.assertEqual(areas, ['1001', '1000', '1005', '1004', '1003', '1002', '1007', '1006'])
        by_event = {}
        for row in rows:
            by_event.setdefault(str(row.get('pvS5A4kE')), []).append(str(row.get('uv60hgDW')))
        self.assertEqual([tuple(members) for members in by_event.values()],
                         [('1001', '1000'), ('1005', '1004'), ('1003', '1002'), ('1007', '1006')])
        kind = {str(row.get('uv60hgDW')): str(row.get('Z0EN6jSh')) for row in rows}
        for members in by_event.values():
            self.assertEqual(kind[members[0]], '2')
            self.assertEqual(kind[members[1]], '1')


class TestHeroTowerFourTilesAndReturn(unittest.TestCase):

    def test_01_gate_list_serves_one_normal_tile_per_tower(self):
        served = set(jea.area_ids())
        towers = {'1000', '1001', '1002', '1003', '1004', '1005', '1006', '1007'}
        self.assertEqual(served & towers, {'1000', '1002', '1004', '1006'})
        self.assertEqual(len(jea.selected_area_ids()), 907)

    def test_02_each_tower_owns_exactly_two_areas_under_one_event(self):
        _fresh_player()
        rows = jp_survival.payload('cH9DnW03')[jp_survival.EVENT_TAG]
        self.assertEqual(len(rows), 8)
        self.assertEqual(len({str(row.get('pvS5A4kE')) for row in rows}), 4)
        for event, normal, hard in jp_survival.TOWERS:
            members = [str(row.get('uv60hgDW')) for row in rows if str(row.get('pvS5A4kE')) == event]
            self.assertEqual(members, [hard, normal])
        for area, want_kind, want_pair in (('1000', '1', '1'), ('1001', '2', '2')):
            event, pair, kind = jp_survival.area_event(area)
            self.assertEqual((event, pair, kind), (jp_survival.TOWERS[0][0], want_pair, want_kind))

    def test_03_per_area_state_is_independent(self):
        p = _fresh_player()
        jp_survival._enter_area('1000')
        p.data['exvius_survival'] = {'area': '1000', 'active': {'mission': '10000101', 'area': '1000'}}
        jp_survival._leave_area('1000')
        p.data['exvius_survival'] = {}
        jp_survival._enter_area('1001')
        self.assertNotIn('active', p.data['exvius_survival'])
        self.assertEqual(p.data['exvius_survival']['groups']['65cMLkuQ'][0]['pvS5A4kE'],
                         jp_survival.TOWERS[0][0])
        p.data['exvius_survival'] = {'area': '1001', 'mission': '10010101'}
        jp_survival._leave_area('1001')
        store = p.data[jp_survival.AREAS_KEY]
        self.assertEqual(store['1000']['active']['mission'], '10000101')
        self.assertEqual(store['1001']['mission'], '10010101')
        jp_survival._enter_area('1000')
        self.assertEqual(p.data['exvius_survival']['active']['mission'], '10000101')

    def test_04_break_rows_keep_the_pair_and_the_cleared_flag_per_area(self):
        p = _fresh_player()
        normal = jp_survival.break_row('1000')
        hard = jp_survival.break_row('1001')
        event = jp_survival.TOWERS[0][0]
        self.assertEqual((normal['pvS5A4kE'], normal['L9IAY8iW']), (event, '1'))
        self.assertEqual((hard['pvS5A4kE'], hard['L9IAY8iW']), (event, '2'))
        self.assertEqual((normal['IRca7hx9'], hard['IRca7hx9']), ('0', '0'))
        self.assertEqual((normal['hN57axnr'], hard['hN57axnr']), ('0', '0'))

        p.data['progress']['cleared_missions'] = list(jp_survival.area_missions('1000'))
        self.assertEqual(jp_survival.break_row('1000')['IRca7hx9'], '1')
        self.assertEqual(jp_survival.break_row('1001')['IRca7hx9'], '0')

        p.data[jp_survival.AREAS_KEY] = {'1001': {'area': '1001', 'active': {'mission': '10010101'}}}
        self.assertEqual(jp_survival.break_row('1001')['hN57axnr'], '10010101')
        self.assertEqual(jp_survival.break_row('1000')['hN57axnr'], '0')
        self.assertEqual(len(jp_survival.payload('cH9DnW03')[jp_survival.BREAK_TAG]), 8)

    def test_05_return_clears_a_stale_active_and_adopts_the_requested_area(self):
        p = _fresh_player()
        handler = ea._all_handlers().get('Ge2ZLDC1')
        self.assertIsNotNone(handler)
        p.data[jp_survival.AREAS_KEY] = {
            '1000': {'area': '1000', 'active': {'mission': '10000101', 'area': '1000'}},
        }
        p.data['exvius_survival'] = dict(p.data[jp_survival.AREAS_KEY]['1000'])
        out = handler({}, {'V3oXMq9f': [{'uv60hgDW': '1001'}]})
        resume = out['1Ke2wFgm'][0]
        self.assertEqual(str(resume.get('qo3PECw6')), '0')
        self.assertEqual(str(resume.get('LJas52VE')), '0')
        self.assertEqual(out[jp_survival.STATE_TAG],
                         [{jp_survival.STATE_TOKEN: jp_survival.state_block(p)}])
        self.assertEqual(str(out[jp_survival.USER_TAG][0]['pvS5A4kE']), jp_survival.TOWERS[0][0])
        store = p.data[jp_survival.AREAS_KEY]
        self.assertEqual(store['1000']['active']['mission'], '10000101')
        self.assertEqual(store['1001']['area'], '1001')
        self.assertIsNone(store['1001'].get('active'))

    def test_06_return_retires_the_stale_expedition_of_the_same_tower(self):
        p = _fresh_player()
        handler = ea._all_handlers().get('Ge2ZLDC1')
        p.data[jp_survival.AREAS_KEY] = {
            '1000': {'area': '1000', 'active': {'mission': '10000102', 'area': '1000'}},
        }
        p.data['exvius_survival'] = dict(p.data[jp_survival.AREAS_KEY]['1000'])
        out = handler({}, {'V3oXMq9f': [{'uv60hgDW': '1000'}]})
        self.assertEqual(str(out['1Ke2wFgm'][0]['qo3PECw6']), '0')
        self.assertIsNone(p.data[jp_survival.AREAS_KEY]['1000'].get('active'))

    def test_07_gate_tiles_carry_a_unique_banner_id_and_art_per_tower(self):
        _fresh_player()
        for reply_id in ('4kA1Ne05', '6H1R9WID'):
            rows = [r for r in fp.serve_event_gate({'0xkoNP8U': []}, reply_id)['0xkoNP8U']
                    if str(r.get('uv60hgDW')) in ('1000', '1002', '1004', '1006')]
            self.assertTrue(rows, reply_id)
            art = {str(r['uv60hgDW']): str(r.get('4yT7FUqj') or '') for r in rows}
            banner = {str(r['uv60hgDW']): str(r.get('fSxqkF10') or '') for r in rows}
            self.assertEqual(art, {'1000': 'spd_bn_top_hero.png',
                                   '1002': 'spd_bn_top_00004.png',
                                   '1004': 'spd_bn_top_hero5th.png',
                                   '1006': 'spd_bn_top_kadomatu.png'}, reply_id)
            self.assertEqual(banner, {'1000': '1120001', '1002': '1120011',
                                      '1004': '1120006', '1006': '1120016'}, reply_id)
            for row in rows:
                self.assertEqual(str(row.get('A5efbo71') or ''), str(row.get('4yT7FUqj') or ''))
                self.assertEqual(str(row.get('C8Qf5bs6') or ''), '0')

    def test_08_event_rows_carry_the_same_banner_per_tower(self):
        _fresh_player()
        for reply_id in ('4kA1Ne05', '6H1R9WID', 'lEHBdOEf', 'MTf2j9aK', 'Daud71Hn'):
            payload = jp_survival.payload(reply_id)
            self.assertNotIn(jp_survival.EVENT_TAG, payload, reply_id)
            self.assertIn(jp_survival.BREAK_TAG, payload, reply_id)
            self.assertEqual(len(payload[jp_survival.USER_TAG]), 4, reply_id)
        for reply_id in ('cH9DnW03', '3cuPF20R', 'p02YN1JA', 'yW35iC40'):
            rows = jp_survival.payload(reply_id)[jp_survival.EVENT_TAG]
            self.assertEqual(len(rows), 8)
            for row in rows:
                banner_id, art = jp_survival.tower_banner(row['uv60hgDW'])
                self.assertEqual(str(row['fSxqkF10']), banner_id)
                self.assertEqual(str(row['4yT7FUqj']), art)
            self.assertEqual(len({str(r['fSxqkF10']) for r in rows}), 4)
            self.assertEqual(len({str(r['4yT7FUqj']) for r in rows}), 4)
        self.assertNotIn(jp_survival.EVENT_TAG, jp_survival.payload('Ge2ZLDC1'))

    @staticmethod
    def _start(area, mission):
        out = ea.HANDLERS['67tFRKyo']({}, {'jQsE54Iz': [{'qo3PECw6': str(mission)}]})
        assert str(out['1Ke2wFgm'][0]['qo3PECw6']) == str(mission), out.get('1Ke2wFgm')
        return out

    @staticmethod
    def _end(mission):
        out = ea.HANDLERS['3cuPF20R']({}, {
            'jQsE54Iz': [{'qo3PECw6': str(mission)}],
            '2urzfX6d': [{'69ieJGhD': '1:1001:1'}],
            '09HRWXDf': [{'Wdi3MAs2': '0', 'S4U09svH': '0'}],
            '2w9Iyeaq': [{'3KJpzuC5': '1@0'}],
        })
        assert str(out['1Ke2wFgm'][0]['qo3PECw6']) == '0', out.get('1Ke2wFgm')
        return out

    def test_11_entry_alone_leaves_the_tower_out_of_challenge(self):
        p = _fresh_player()
        handler = ea.HANDLERS.get('cH9DnW03')
        self.assertIsNotNone(handler)
        out = handler(jp_survival.payload('cH9DnW03'),
                      {'V3oXMq9f': [{'uv60hgDW': '1002'}]})
        rows = out[jp_survival.BREAK_TAG]
        self.assertEqual(len(rows), 8)
        event, _pair, _kind = jp_survival.area_event('1002')
        row = next(r for r in rows
                   if str(r['pvS5A4kE']) == event and str(r['L9IAY8iW']) == '1')
        self.assertEqual(row['hN57axnr'], '0')
        self.assertEqual(p.data[jp_survival.AREAS_KEY]['1002']['mission'], '')
        self.assertEqual(out[jp_survival.STATE_TAG],
                         [{jp_survival.STATE_TOKEN: jp_survival.state_block(p)}])
        self.assertEqual(len(out[jp_survival.EVENT_TAG]), 2)
        self.assertEqual([str(r['uv60hgDW']) for r in out[jp_survival.EVENT_TAG]], ['1002', '1003'])
        self.assertTrue(all(str(r['hN57axnr']) == '0' for r in rows))

    def test_12_end_moves_the_cursor_floor_by_floor_until_the_lap_is_clear(self):
        p = _fresh_player()
        p.data['rank']['nrg'] = 9999
        floors = jp_survival.area_missions('1000')
        self.assertEqual(len(floors), 5)
        event = jp_survival.TOWERS[0][0]
        state = {}
        for index, mid in enumerate(floors):
            self._start('1000', mid)
            end = self._end(mid)
            row = next(r for r in end[jp_survival.BREAK_TAG]
                       if str(r['pvS5A4kE']) == event and str(r['L9IAY8iW']) == '1')
            expected = floors[index + 1] if index + 1 < len(floors) else ''
            self.assertEqual(row['hN57axnr'], expected or '0')
            state = p.data[jp_survival.AREAS_KEY]['1000']
            self.assertEqual(state['mission'], expected)
        self.assertEqual(state['lap'], '1')
        current = jp_survival.break_row('1000')
        self.assertEqual((current['hN57axnr'], current['IRca7hx9']), ('0', '1'))
        self.assertEqual(jp_survival.break_row('1001')['hN57axnr'], '0')

    def test_13_towers_and_difficulties_keep_independent_floor_cursors(self):
        p = _fresh_player()
        p.data['rank']['nrg'] = 9999
        for area in ('1000', '1002', '1001'):
            first = jp_survival.area_missions(area)[0]
            self._start(area, first)
            self._end(first)
        self.assertEqual(jp_survival.break_row('1000')['hN57axnr'], '10000102')
        self.assertEqual(jp_survival.break_row('1002')['hN57axnr'],
                         jp_survival.area_missions('1002')[1])
        self.assertEqual(jp_survival.break_row('1001')['hN57axnr'],
                         jp_survival.area_missions('1001')[1])
        self.assertEqual(jp_survival.break_row('1004')['hN57axnr'], '0')
        self.assertEqual(jp_survival.break_row('1005')['hN57axnr'], '0')

    def test_14_departure_party_is_kept_during_the_expedition_and_released_on_return(self):
        p = _fresh_player()
        live = jp_survival.state_block(p)
        packed = '1@0@0|111|222|3|||||'
        p.data[jp_survival.AREAS_KEY] = {
            '1000': {'area': '1000', 'mission': '10000102',
                     'groups': {jp_survival.STATE_TAG: [{jp_survival.STATE_TOKEN: packed}]}},
        }
        p.data['exvius_survival'] = dict(p.data[jp_survival.AREAS_KEY]['1000'])
        self.assertEqual(jp_survival.state_block(p, '1000'), packed)
        entry = ea.HANDLERS['cH9DnW03']({'NsC8t4Qr': []},
                                         {'V3oXMq9f': [{'uv60hgDW': '1000'}]})
        self.assertEqual(entry[jp_survival.STATE_TAG],
                         [{jp_survival.STATE_TOKEN: packed}])
        self._start('1000', '10000102')
        self.assertEqual(jp_survival.state_block(p, '1000'), packed)
        out = ea.HANDLERS['Ge2ZLDC1']({}, {'V3oXMq9f': [{'uv60hgDW': '1000'}]})
        self.assertEqual(out[jp_survival.STATE_TAG],
                         [{jp_survival.STATE_TOKEN: live}])
        state = p.data[jp_survival.AREAS_KEY]['1000']
        self.assertEqual(state['mission'], '')
        self.assertNotIn(jp_survival.STATE_TAG, state.get('groups') or {})
        self.assertEqual(jp_survival.break_row('1000')['hN57axnr'], '0')

    def test_09_banner_art_map_and_dims_cover_the_two_new_tiles(self):
        art = json.loads((OVERLAY_DIR / 'jp_banner_art.json').read_text(encoding='utf-8'))['art']
        dims = json.loads((OVERLAY_DIR / 'jp_art_dims.json').read_text(encoding='utf-8'))
        for name, size, image in (('spd_bn_top_hero5th.png', 61696, 'spd_bn_top_hero5th.png'),
                                  ('spd_bn_top_00004.png', 62319, 'spd_bn_top_hero_nov.png')):
            entry = art[name]
            self.assertEqual(entry['size'], size)
            self.assertEqual(entry['path'],
                             'exvius/data/static/client/files/ko/vortex_banner/' + image)
            self.assertEqual(dims['dims'][name]['w'], 640)
            self.assertEqual(dims['dims'][name]['h'], 240)
            self.assertEqual(dims['by_size'][str(size)]['name'], name)
            png = OVERLAY_DIR / 'banner_ko' / image
            self.assertEqual(png.read_bytes()[:8], b'\x89PNG\r\n\x1a\n')
        self.assertEqual(len({art['spd_bn_top_hero.png']['size'],
                              art['spd_bn_top_kadomatu.png']['size'],
                              art['spd_bn_top_hero5th.png']['size'],
                              art['spd_bn_top_00004.png']['size']}), 4)

    def test_10_area_master_patch_renames_the_eight_tower_areas(self):
        import jp_area_names
        source = REPO / 'build' / 'out' / 'v021_gl_events' / 'res' / 'mst' / 'Ver1543_Fvix6V0n.dat'
        if not source.is_file():
            self.skipTest('extended area master not built in this checkout')
        text, changed = jp_area_names.patch_text(source.read_text(encoding='ascii'))
        self.assertEqual(changed, 6)
        lines = [line for line in text.splitlines() if line.strip()]
        self.assertEqual(len(lines), len(source.read_text(encoding='ascii').splitlines()))
        cbc_decrypt, _cbc_encrypt, key16 = jp_area_names._crypto()
        seen = {}
        for line in lines:
            row = jp_area_names._decode_line(line, key16(jp_area_names.KEY), cbc_decrypt)
            if str(row.get('uv60hgDW')) in jp_area_names.AREA_NAMES:
                seen[str(row['uv60hgDW'])] = row['G4L0YIB2']
        self.assertEqual(seen, jp_area_names.AREA_NAMES)
        groups = json.loads((OVERLAY_DIR / 'jp_event_groups.json').read_text(encoding='utf-8'))['areas']
        for area, name in (('1000', '영웅의 탑 β NORMAL'), ('1002', '11월 영웅의 탑 NORMAL'),
                           ('1004', '5주년 영웅의 탑 NORMAL'), ('1006', '카도마츠의 탑 NORMAL')):
            self.assertEqual(groups[area]['name'], name)


class TestHeroTowerFullFlowReplay(unittest.TestCase):

    @staticmethod
    def _entry(area):
        return ea.HANDLERS['cH9DnW03'](jp_survival.payload('cH9DnW03'),
                                       {'V3oXMq9f': [{'uv60hgDW': str(area)}]})

    @staticmethod
    def _start(mission):
        out = ea.HANDLERS['67tFRKyo'](jp_survival.payload('67tFRKyo'),
                                      {'jQsE54Iz': [{'qo3PECw6': str(mission)}]})
        assert str(out['1Ke2wFgm'][0]['qo3PECw6']) == str(mission), out.get('1Ke2wFgm')
        return out

    @staticmethod
    def _end(mission):
        out = ea.HANDLERS['3cuPF20R'](jp_survival.payload('3cuPF20R'), {
            'jQsE54Iz': [{'qo3PECw6': str(mission)}],
            '2urzfX6d': [{'69ieJGhD': '1:1001:1'}],
            '09HRWXDf': [{'Wdi3MAs2': '0', 'S4U09svH': '0'}],
            '2w9Iyeaq': [{'3KJpzuC5': '1@0'}],
        })
        assert str(out['1Ke2wFgm'][0]['qo3PECw6']) == '0', out.get('1Ke2wFgm')
        return out

    @staticmethod
    def _return(area):
        return ea.HANDLERS['Ge2ZLDC1']({}, {'V3oXMq9f': [{'uv60hgDW': str(area)}]})

    @staticmethod
    def _rows(out, area):
        return [row for row in out[jp_survival.EVENT_TAG] if str(row['uv60hgDW']) == str(area)][0]

    def _assert_gate_lists_nothing(self):
        for reply_id in ('4kA1Ne05', '6H1R9WID', 'lEHBdOEf', 'MTf2j9aK', 'Daud71Hn'):
            payload = jp_survival.payload(reply_id)
            self.assertNotIn(jp_survival.EVENT_TAG, payload, reply_id)
            self.assertEqual(len(payload[jp_survival.BREAK_TAG]), 8, reply_id)

    def _assert_two_rows(self, out, normal, hard, banner_id, banner_art):
        rows = out[jp_survival.EVENT_TAG]
        self.assertEqual([str(row['uv60hgDW']) for row in rows], [normal, hard])
        self.assertEqual([str(row['Z0EN6jSh']) for row in rows], ['1', '2'])
        self.assertEqual([str(row['pAwU2R6W']) for row in rows], ['0', '0'])
        self.assertEqual([str(row['fSxqkF10']) for row in rows], [banner_id, banner_id])
        self.assertEqual([str(row['4yT7FUqj']) for row in rows], [banner_art, banner_art])
        event, pair, _kind = jp_survival.area_event(normal)
        self.assertEqual([(str(row['pvS5A4kE']), str(row['L9IAY8iW'])) for row in rows],
                         [(event, pair), (event, '2')])
        self.assertEqual([str(row['VjJQ51uG']) for row in rows], ['2020-01-01 00:00:00'] * 2)
        self.assertEqual([str(row['m8ivD4NX']) for row in rows], ['2099-12-31 23:59:59'] * 2)

    def test_01_full_flow_gate_tower_a_five_floors_tower_d_and_back(self):
        p = _fresh_player()
        p.data['rank']['nrg'] = 9999
        live = jp_survival.state_block(p)
        floors = jp_survival.area_missions('1000')
        self.assertEqual(len(floors), 5)
        d_floors = jp_survival.area_missions('1006')
        self.assertEqual(len(d_floors), 3)

        self._assert_gate_lists_nothing()

        entry = self._entry('1000')
        self._assert_two_rows(entry, '1000', '1001', '1120001', 'spd_bn_top_hero.png')
        self.assertEqual(len(entry[jp_survival.BREAK_TAG]), 8)
        self.assertEqual(len(entry[jp_survival.USER_TAG]), 4)
        self.assertEqual(len(entry[jp_survival.STATE_TAG]), 1)
        self.assertEqual(entry[jp_survival.STATE_TAG][0][jp_survival.STATE_TOKEN], live)
        self.assertEqual(jp_survival.break_row('1000')['hN57axnr'], '0')
        self.assertEqual(jp_survival.break_row('1000')['IRca7hx9'], '0')
        self.assertEqual(jp_survival.break_row('1001')['hN57axnr'], '0')
        store = p.data[jp_survival.AREAS_KEY]
        self.assertEqual(store['1000']['mission'], '')

        for index, mid in enumerate(floors):
            start = self._start(mid)
            self._assert_two_rows(start, '1000', '1001', '1120001', 'spd_bn_top_hero.png')
            self.assertEqual(start[jp_survival.STATE_TAG][0][jp_survival.STATE_TOKEN], live)
            self.assertEqual(jp_survival.break_row('1000')['hN57axnr'], mid)
            for other in ('1002', '1004', '1006'):
                self.assertEqual(jp_survival.break_row(other)['hN57axnr'], '0')
            self.assertEqual(len(start[jp_survival.BREAK_TAG]), 8)

            end = self._end(mid)
            self._assert_two_rows(end, '1000', '1001', '1120001', 'spd_bn_top_hero.png')
            self.assertEqual(len(end[jp_survival.BREAK_TAG]), 8)
            following = floors[index + 1] if index + 1 < len(floors) else ''
            broken = jp_survival.break_row('1000')
            self.assertEqual(broken['hN57axnr'], following or '0')
            self.assertEqual(broken['IRca7hx9'], '1' if index + 1 == len(floors) else '0')
            done = (p.data['progress'].get('cleared_challenges') or {}).get(mid) or ()
            self.assertEqual(len(end['TQ5AJd2K']), 1)
            self.assertEqual(str(end['TQ5AJd2K'][0]['qo3PECw6']), mid)
            self.assertEqual(str(end['TQ5AJd2K'][0]['qdhWF7z9']),
                             ','.join(sorted(str(i) for i in done)))
            self.assertEqual(str(end['TQ5AJd2K'][0]['wf5Toh4k']), '')
            self.assertEqual(end[jp_survival.STATE_TAG][0][jp_survival.STATE_TOKEN], live)
            self.assertEqual(p.data[jp_survival.AREAS_KEY]['1000']['mission'], following)

        self.assertEqual(p.data[jp_survival.AREAS_KEY]['1000']['lap'], '1')

        back = self._return('1000')
        self.assertNotIn(jp_survival.EVENT_TAG, back)
        self.assertEqual(back[jp_survival.STATE_TAG][0][jp_survival.STATE_TOKEN], live)
        self.assertEqual(jp_survival.break_row('1000')['hN57axnr'], '0')
        self.assertEqual(jp_survival.break_row('1000')['IRca7hx9'], '1')
        self.assertNotIn(jp_survival.STATE_TAG, p.data[jp_survival.AREAS_KEY]['1000']['groups'])

        self._assert_gate_lists_nothing()

        entry_d = self._entry('1006')
        self._assert_two_rows(entry_d, '1006', '1007', '1120016', 'spd_bn_top_kadomatu.png')
        self.assertEqual(entry_d[jp_survival.STATE_TAG][0][jp_survival.STATE_TOKEN], live)
        self.assertEqual(jp_survival.break_row('1006')['hN57axnr'], '0')
        self.assertEqual(jp_survival.break_row('1000')['hN57axnr'], '0')
        self.assertEqual(jp_survival.break_row('1002')['hN57axnr'], '0')

        start = self._start(d_floors[0])
        self._assert_two_rows(start, '1006', '1007', '1120016', 'spd_bn_top_kadomatu.png')
        self.assertEqual(start[jp_survival.STATE_TAG][0][jp_survival.STATE_TOKEN], live)
        end = self._end(d_floors[0])
        self._assert_two_rows(end, '1006', '1007', '1120016', 'spd_bn_top_kadomatu.png')
        self.assertEqual(jp_survival.break_row('1006')['hN57axnr'], d_floors[1])
        self.assertEqual(jp_survival.break_row('1006')['IRca7hx9'], '0')
        self.assertEqual(str(end['TQ5AJd2K'][0]['qo3PECw6']), d_floors[0])

        back_d = self._return('1006')
        self.assertNotIn(jp_survival.EVENT_TAG, back_d)
        self.assertEqual(jp_survival.break_row('1006')['hN57axnr'], '0')
        self.assertIsNone(p.data[jp_survival.AREAS_KEY]['1006'].get('active'))
        self.assertEqual(jp_survival.break_row('1000')['hN57axnr'], '0')
        self._assert_gate_lists_nothing()


class TestHeroTowerLapParty(unittest.TestCase):

    @staticmethod
    def _entry(area):
        return ea.HANDLERS['cH9DnW03'](jp_survival.payload('cH9DnW03'),
                                       {'V3oXMq9f': [{'uv60hgDW': str(area)}]})

    @staticmethod
    def _start(mission):
        return ea.HANDLERS['67tFRKyo'](jp_survival.payload('67tFRKyo'),
                                       {'jQsE54Iz': [{'qo3PECw6': str(mission)}]})

    @staticmethod
    def _end(mission, block=None):
        req = {
            'jQsE54Iz': [{'qo3PECw6': str(mission)}],
            '2urzfX6d': [{'69ieJGhD': '1:1001:1'}],
            '09HRWXDf': [{'Wdi3MAs2': '0', 'S4U09svH': '0'}],
            '2w9Iyeaq': [{'3KJpzuC5': block if block is not None else '1@0'}],
        }
        return ea.HANDLERS['3cuPF20R'](jp_survival.payload('3cuPF20R'), req)

    @staticmethod
    def _block(out):
        return out[jp_survival.STATE_TAG][0][jp_survival.STATE_TOKEN]

    @staticmethod
    def _deck(player, deck_id='0'):
        party = player.data['party']
        return next(d for d in party['decks'] if str(d.get('id')) == deck_id)

    def test_01_lap_completion_and_the_tower_screen_serve_no_party_state(self):
        p = _fresh_player()
        p.data['rank']['nrg'] = 9999
        live = jp_survival.state_block(p)
        floors = jp_survival.area_missions('1006')
        self.assertEqual(len(floors), 3)
        self.assertEqual(live, '')

        self.assertEqual(self._block(self._entry('1006')), live)
        for mid in floors:
            self.assertEqual(self._block(self._start(mid)), live)
            self.assertEqual(self._block(self._end(mid)), live)

        state = p.data[jp_survival.AREAS_KEY]['1006']
        self.assertEqual(state['lap'], '1')
        self.assertEqual(state['mission'], '')

        again = self._entry('1006')
        self.assertEqual(self._block(again), live)
        self.assertEqual(self._block(again), '')
        self.assertEqual(jp_survival.break_row('1006')['hN57axnr'], '0')
        self.assertEqual(jp_survival.break_row('1006')['IRca7hx9'], '1')

        self.assertEqual(self._block(self._start(floors[0])), live)
        self.assertEqual(self._block(self._end(floors[0])), live)

    def test_02_an_emptied_deck_never_feeds_the_served_state(self):
        p = _fresh_player()
        p.data['rank']['nrg'] = 9999
        floors = jp_survival.area_missions('1006')
        hurt = '1@0@0|90|9|0|||||@1|180|18|0|||||'
        deck = self._deck(p)
        members = list(deck['members'])

        self.assertEqual(jp_survival.state_block(p), '')
        deck['members'] = []
        self._entry('1006')
        self._start(floors[0])
        self.assertEqual(self._block(self._end(floors[0], hurt)), hurt)

        deck['members'] = members
        self.assertEqual(self._block(self._entry('1006')), hurt)
        self.assertEqual(self._block(self._start(floors[1])), hurt)
        self.assertEqual(self._block(self._end(floors[1], hurt)), hurt)

    def test_03_a_refused_end_serves_the_last_saved_floor_state(self):
        p = _fresh_player()
        p.data['rank']['nrg'] = 9999
        floors = jp_survival.area_missions('1006')
        hurt = '1@0@0|90|9|0|||||@1|180|18|0|||||'
        self.assertEqual(self._block(self._entry('1006')), '')
        self.assertEqual(self._block(self._start(floors[0])), '')
        self.assertEqual(self._block(self._end(floors[0], hurt)), hurt)
        self._start(floors[1])

        out = ea.HANDLERS['3cuPF20R'](jp_survival.payload('3cuPF20R'), {
            'jQsE54Iz': [{'qo3PECw6': str(floors[2])}],
            '2urzfX6d': [{'69ieJGhD': '1:1001:1'}],
            '09HRWXDf': [{'Wdi3MAs2': '0', 'S4U09svH': '0'}],
        })
        self.assertEqual(self._block(out), hurt)


class TestHeroTowerDeckRevert(unittest.TestCase):

    @staticmethod
    def _entry(area):
        return ea.HANDLERS['cH9DnW03'](jp_survival.payload('cH9DnW03'),
                                       {'V3oXMq9f': [{'uv60hgDW': str(area)}]})

    @staticmethod
    def _start(mission):
        return ea.HANDLERS['67tFRKyo'](jp_survival.payload('67tFRKyo'),
                                       {'jQsE54Iz': [{'qo3PECw6': str(mission)}]})

    @staticmethod
    def _end(mission):
        return ea.HANDLERS['3cuPF20R'](jp_survival.payload('3cuPF20R'), {
            'jQsE54Iz': [{'qo3PECw6': str(mission)}],
            '2urzfX6d': [{'69ieJGhD': '1:1001:1'}],
            '09HRWXDf': [{'Wdi3MAs2': '0', 'S4U09svH': '0'}],
            '2w9Iyeaq': [{'3KJpzuC5': '1@0'}],
        })

    @staticmethod
    def _deck(player, deck_id='0'):
        party = player.data['party']
        return next(d for d in party['decks'] if str(d.get('id')) == deck_id)

    @classmethod
    def _fill(cls, player, deck_id='0'):
        base = 1797000000000
        template = player.data['roster'][0]
        for i in range(5):
            row = copy.deepcopy(template)
            row['instance_id'] = str(base + i)
            player.data['roster'].append(row)
        deck = cls._deck(player, deck_id)
        deck['members'] = [{'member_type': 1 if i == 0 else 0, 'disp_order': i,
                            'instance_id': str(base + i)} for i in range(5)]
        return ','.join(f"{m['member_type']}:{m['disp_order']}:{m['instance_id']}"
                        for m in deck['members'])

    @staticmethod
    def _rows(out):
        return {str(r.get('r21y0YzS')): r for r in out[jp_survival.DECK_TAG]}

    def test_01_a_finished_lap_and_the_empty_upload_keep_the_served_deck(self):
        p = _fresh_player()
        p.data['rank']['nrg'] = 9999
        want = self._fill(p)
        floors = jp_survival.area_missions('1006')
        self.assertEqual(len(floors), 3)

        self._entry('1006')
        for mid in floors:
            self._start(mid)
            self._end(mid)
        self.assertEqual(p.data[jp_survival.AREAS_KEY]['1006']['lap'], '1')

        fp.apply_party_edit(json.dumps({
            'CN92arJK': [{'xBi3L6yR': '10'}],
            '5Eb0Rig6': [{'r21y0YzS': '0', 'G4L0YIB2': 'NORMAL', '2A6fYiEC': '',
                          'skoY8Hq5': '0'}],
        }))
        self.assertEqual(len(self._deck(p)['members']), 5)
        reply = p.apply_to_reply({'LhVz6aD2': [{}]}, 'TS5Dx9aZ')
        self.assertEqual(self._rows(reply)['0']['2A6fYiEC'], want)

        entry = self._entry('1006')
        self.assertEqual(self._rows(entry)['0']['2A6fYiEC'], want)
        served = p.apply_to_reply(entry, 'cH9DnW03')
        self.assertEqual(self._rows(served)['0']['2A6fYiEC'], want)
        self.assertNotIn('B71MekS8', served)
        self.assertEqual(self._rows(served)['1']['2A6fYiEC'],
                         self._rows(entry)['1']['2A6fYiEC'])

    def test_02_a_normal_party_edit_still_replaces_the_deck(self):
        p = _fresh_player()
        filled = self._fill(p)
        before = list(self._deck(p)['members'])
        body = json.dumps({
            'CN92arJK': [{'xBi3L6yR': '1'}],
            '5Eb0Rig6': [{'r21y0YzS': '1', 'G4L0YIB2': 'Party 2',
                          '2A6fYiEC': '1:0:1797000000001,0:1:1797000000002'}],
        })
        fp.apply_party_edit(body)
        deck1 = self._deck(p, '1')
        self.assertEqual([m['instance_id'] for m in deck1['members']],
                         ['1797000000001', '1797000000002'])
        self.assertEqual(deck1['name'], 'Party 2')
        self.assertEqual(self._deck(p)['members'], before)
        self.assertEqual(','.join(f"{m['member_type']}:{m['disp_order']}:{m['instance_id']}"
                                  for m in self._deck(p)['members']), filled)


class TestHeroTowerExpeditionScope(unittest.TestCase):

    @staticmethod
    def _entry(area):
        return ea.HANDLERS['cH9DnW03'](jp_survival.payload('cH9DnW03'),
                                       {'V3oXMq9f': [{'uv60hgDW': str(area)}]})

    @staticmethod
    def _start(mission):
        out = ea.HANDLERS['67tFRKyo']({}, {'jQsE54Iz': [{'qo3PECw6': str(mission)}]})
        assert str(out['1Ke2wFgm'][0]['qo3PECw6']) == str(mission), out.get('1Ke2wFgm')
        return out

    @staticmethod
    def _end(mission):
        out = ea.HANDLERS['3cuPF20R']({}, {
            'jQsE54Iz': [{'qo3PECw6': str(mission)}],
            '2urzfX6d': [{'69ieJGhD': '1:1001:1'}],
            '09HRWXDf': [{'Wdi3MAs2': '0', 'S4U09svH': '0'}],
            '2w9Iyeaq': [{'3KJpzuC5': '1@0'}],
        })
        assert str(out['1Ke2wFgm'][0]['qo3PECw6']) == '0', out.get('1Ke2wFgm')
        return out

    @staticmethod
    def _broken(out, area):
        event, pair, _kind = jp_survival.area_event(area)
        row = next(r for r in out[jp_survival.BREAK_TAG]
                   if str(r['pvS5A4kE']) == event and str(r['L9IAY8iW']) == pair)
        return str(row['hN57axnr'])

    def test_01_another_tower_progress_never_blocks_the_entered_tower(self):
        p = _fresh_player()
        p.data['rank']['nrg'] = 9999
        floors = jp_survival.area_missions('1000')
        d_floors = jp_survival.area_missions('1006')
        self._entry('1006')
        self._start(d_floors[0])
        self._end(d_floors[0])
        self.assertEqual(jp_survival.break_row('1006')['hN57axnr'], d_floors[1])

        entry = self._entry('1000')
        rows = entry[jp_survival.BREAK_TAG]
        self.assertEqual(len(rows), 8)
        self.assertEqual(self._broken(entry, '1006'), '0')
        self.assertEqual(self._broken(entry, '1007'), '0')
        self.assertEqual(self._broken(entry, '1000'), '0')

        start = self._start(floors[0])
        self.assertEqual(self._broken(start, '1000'), floors[0])
        rows = start[jp_survival.BREAK_TAG]
        self.assertEqual([r for r in rows if str(r['hN57axnr']) != '0'
                          and str(r['pvS5A4kE']) != jp_survival.TOWERS[0][0]], [])

    def test_02_end_and_the_next_entry_serve_the_same_cursor(self):
        p = _fresh_player()
        p.data['rank']['nrg'] = 9999
        floors = jp_survival.area_missions('1000')
        self._entry('1000')
        self._start(floors[0])
        end = self._end(floors[0])
        self.assertEqual(self._broken(end, '1000'), floors[1])
        entry = self._entry('1000')
        self.assertEqual(self._broken(entry, '1000'), floors[1])
        self.assertEqual(self._broken(end, '1000'), self._broken(entry, '1000'))

    def test_03_a_legacy_area_keeps_the_return_gate_and_never_claims_a_lap(self):
        p = _fresh_player()
        floors = jp_survival.area_missions('1006')
        p.data[jp_survival.AREAS_KEY] = {'1006': {
            'area': '1006',
            'settled': [{'sequence': 1, 'mission': floors[0]}],
            'last_end': {'mission': floors[0], 'sequence': 1},
        }}
        p.data['progress']['cleared_missions'] = [floors[0]]

        self._entry('1006')
        state = p.data[jp_survival.AREAS_KEY]['1006']
        self.assertEqual((state['mission'], state['lap']), (floors[1], '0'))
        self.assertEqual(str(state['cursor_sequence']), '1')
        row = jp_survival.break_row('1006')
        self.assertEqual(row['hN57axnr'], floors[1])
        self.assertEqual(row['IRca7hx9'], '0')

        p.data['progress']['cleared_missions'] = list(floors)
        self.assertEqual(jp_survival.break_row('1006')['IRca7hx9'], '1')

    def test_04_a_legacy_area_that_cleared_every_floor_returns_to_the_first_floor(self):
        p = _fresh_player()
        floors = jp_survival.area_missions('1000')
        p.data[jp_survival.AREAS_KEY] = {'1000': {
            'area': '1000',
            'settled': [{'sequence': i + 1, 'mission': mid} for i, mid in enumerate(floors)],
            'last_end': {'mission': floors[-1], 'sequence': len(floors)},
        }}
        p.data['progress']['cleared_missions'] = list(floors)

        self._entry('1000')
        state = p.data[jp_survival.AREAS_KEY]['1000']
        self.assertEqual((state['mission'], state['lap']), ('', '1'))
        row = jp_survival.break_row('1000')
        self.assertEqual((row['hN57axnr'], row['IRca7hx9']), ('0', '1'))

    def test_06_a_legacy_area_whose_cursor_stayed_on_a_cleared_floor_moves_on(self):
        p = _fresh_player()
        floors = jp_survival.area_missions('1000')
        p.data[jp_survival.AREAS_KEY] = {'1000': {
            'area': '1000',
            'mission': floors[0],
            'retired': floors[0],
            'settled': [{'sequence': n, 'mission': floors[0]} for n in (4, 5, 6, 9, 10)],
            'last_end': {'mission': floors[0], 'sequence': 10},
        }}
        p.data['progress']['cleared_missions'] = [floors[0]]
        entry = self._entry('1000')
        state = p.data[jp_survival.AREAS_KEY]['1000']
        self.assertEqual((state['mission'], state['lap']), (floors[1], '0'))
        self.assertEqual(str(state['cursor_sequence']), '10')
        self.assertEqual(self._broken(entry, '1000'), floors[1])

    def test_07_a_legacy_area_keeps_a_cursor_ahead_of_the_settled_ledger(self):
        p = _fresh_player()
        floors = jp_survival.area_missions('1000')
        p.data[jp_survival.AREAS_KEY] = {'1000': {
            'area': '1000',
            'mission': floors[2],
            'settled': [{'sequence': 1, 'mission': floors[0]}],
            'last_end': {'mission': floors[0], 'sequence': 1},
        }}
        self._entry('1000')
        state = p.data[jp_survival.AREAS_KEY]['1000']
        self.assertEqual(state['mission'], floors[2])
        self.assertEqual(str(state['cursor_sequence']), '1')

    def test_05_gate_rows_carry_no_expedition_and_only_an_open_sibling_blocks(self):
        p = _fresh_player()
        p.data['rank']['nrg'] = 9999
        floors = jp_survival.area_missions('1000')
        self._start(floors[0])
        for reply_id in ('4kA1Ne05', '6H1R9WID', 'lEHBdOEf', 'MTf2j9aK', 'Daud71Hn'):
            rows = jp_survival.payload(reply_id)[jp_survival.BREAK_TAG]
            self.assertEqual(len(rows), 8, reply_id)
            self.assertEqual([r for r in rows if str(r['hN57axnr']) != '0'], [], reply_id)

        open_sibling = self._entry('1001')
        self.assertEqual(self._broken(open_sibling, '1000'), floors[0])
        self.assertEqual(self._broken(open_sibling, '1001'), '0')

        self._end(floors[0])
        cleared = self._entry('1001')
        self.assertEqual(self._broken(cleared, '1000'), '0')
        self.assertEqual(self._broken(cleared, '1001'), '0')


class TestHeroTowerClientPatches(unittest.TestCase):

    def test_01_survival_tile_skip_branch_is_neutralised_on_both_platforms(self):
        sites = json.loads((REPO / 'build' / 'static_patch' / 'sites' / 'jp_survival.json')
                           .read_text(encoding='utf-8'))
        site = next(s for s in sites if s['name'] == 'gate_survival_tile_skip')
        self.assertEqual(int(site['offset'], 16), 0x1bdd920)
        self.assertEqual(site['expect'], ['0x3707f548'])
        self.assertEqual(site['words'], ['0xd503201f'])

        entry = {e['label']: e for e in json.loads(
            (REPO / 'build' / 'ios' / 'ios_addr_map.json').read_text(encoding='utf-8'))['in_func_offsets']}
        ios = entry['patch:jp_survival.json:gate_survival_tile_skip']
        self.assertEqual(ios['status'], 'verified')
        self.assertEqual(int(ios['ios_va'], 16), 0x1002c34c4)
        self.assertEqual(ios['ios_expect'], ['0x36000068'])
        self.assertEqual(ios['ios_word'], ['0x14000003'])

    def test_02_date_format_blocks_keep_their_byte_length_on_both_platforms(self):
        sites = json.loads((REPO / 'build' / 'static_patch' / 'sites' / 'jp_survival.json')
                           .read_text(encoding='utf-8'))
        entry = {e['label']: e for e in json.loads(
            (REPO / 'build' / 'ios' / 'ios_addr_map.json').read_text(encoding='utf-8'))['in_func_offsets']}
        for name, android_va, ios_va in (('date_weekday_kanji', 0x257e898, 0x1010a2fae),
                                         ('date_year_month_kanji', 0x257e97c, 0x1010e4c10)):
            site = next(s for s in sites if s['name'] == name)
            self.assertEqual(int(site['offset'], 16), android_va)
            self.assertEqual(len(site['expect']), len(site['words']))
            mapped = entry[f'patch:jp_survival.json:{name}']
            self.assertEqual(mapped['status'], 'verified')
            self.assertEqual(int(mapped['ios_va'], 16), ios_va)
            self.assertEqual(len(mapped['ios_expect']), len(mapped['ios_word']))
            self.assertEqual(len(site['expect']), len(mapped['ios_expect']))

    def test_03_market_rows_use_the_client_date_string_format(self):
        _fresh_player()
        row = jp_survival.event_row('1000')
        self.assertRegex(str(row['VjJQ51uG']), r'^\d{4}-\d{2}-\d{2} \d{2}:\d{2}:\d{2}$')
        self.assertRegex(str(row['m8ivD4NX']), r'^\d{4}-\d{2}-\d{2} \d{2}:\d{2}:\d{2}$')
        import datetime
        end = datetime.datetime.strptime(str(row['m8ivD4NX']), '%Y-%m-%d %H:%M:%S')
        self.assertEqual((end.year, end.month, end.day, end.weekday()), (2099, 12, 31, 3))

    def test_04_survival_tile_tap_always_uses_the_tapped_area_on_both_platforms(self):
        sites = json.loads((REPO / 'build' / 'static_patch' / 'sites' / 'jp_survival.json')
                           .read_text(encoding='utf-8'))
        site = next(s for s in sites if s['name'] == 'gate_survival_tap_area_always')
        self.assertEqual(int(site['offset'], 16), 0x1be07c0)
        self.assertEqual(site['expect'], ['0x9a800294'])
        self.assertEqual(site['words'], ['0xd503201f'])

        entry = {e['label']: e for e in json.loads(
            (REPO / 'build' / 'ios' / 'ios_addr_map.json').read_text(encoding='utf-8'))['in_func_offsets']}
        ios = entry['patch:jp_survival.json:gate_survival_tap_area_always']
        self.assertEqual(ios['status'], 'verified')
        self.assertEqual(int(ios['ios_va'], 16), 0x1002c5ef0)
        self.assertEqual(ios['ios_expect'], ['0x9a800294'])
        self.assertEqual(ios['ios_word'], ['0xd503201f'])

    def test_05_gate_rows_follow_the_season_order_not_the_area_id_order(self):
        import jp_area_names
        shuffled = [(f'L{i}', area) for i, area in
                    enumerate(('1000', '1001', '1002', '1003', '1004', '1005', '1006', '1007'))]
        lines, moved = jp_area_names.reorder_tower_rows(shuffled)
        self.assertEqual(moved, 4)
        self.assertEqual([line for line in lines], ['L0', 'L1', 'L4', 'L5', 'L2', 'L3', 'L6', 'L7'])
        kept, moved = jp_area_names.reorder_tower_rows(
            [('A', '704'), ('L0', '1000'), ('B', '705'), ('L1', '1001')])
        self.assertEqual((kept, moved), (['A', 'L0', 'B', 'L1'], 0))
        ordered, moved = jp_area_names.reorder_tower_rows(
            [('x', '1000'), ('x', '1001'), ('x', '1004'), ('x', '1005'),
             ('x', '1002'), ('x', '1003'), ('x', '1006'), ('x', '1007')])
        self.assertEqual(moved, 0)

    def test_06_area_master_carries_the_season_order(self):
        import jp_area_names
        source = REPO / 'build' / 'out' / 'v021_gl_events' / 'res' / 'mst' / 'Ver1543_Fvix6V0n.dat'
        if not source.is_file():
            self.skipTest('extended area master not built in this checkout')
        text, _changed = jp_area_names.patch_text(source.read_text(encoding='ascii'))
        self.assertIsNotNone(text)
        cbc_decrypt, _cbc_encrypt, key16 = jp_area_names._crypto()
        areas = [str((jp_area_names._decode_line(line, key16(jp_area_names.KEY), cbc_decrypt) or {})
                     .get(jp_area_names.AREA_FIELD))
                 for line in text.splitlines() if line.strip()]
        first = areas.index('1000')
        self.assertEqual(areas[first:first + 8], list(jp_area_names.TOWER_ROW_ORDER))


class TestTrustShopNameAndMasterCardRow(unittest.TestCase):

    def test_01_exchange_subheader_is_the_trust_shop_only(self):
        csv = (REPO / 'translations' / 'ui-ko' / 'text_ko_memorial.csv').read_text(encoding='utf-8-sig')
        rows = [line.split(',') for line in csv.splitlines()
                if line.startswith('ITEM_EXCHANGE_SUBHEADER,')]
        self.assertEqual(rows, [['ITEM_EXCHANGE_SUBHEADER', '트러스트 상점', '']])

    def test_02_raid_coin_reply_carries_the_master_card(self):
        out = sc.entry({}, {'hyKs6Sn9': [{'JV8AIH3n': '4'}]})
        products = out.get('TPrh6Ay3') or []
        cards = [row for row in products if str(row.get('P4puB2ch')) == '20:240000100:1']
        self.assertEqual(len(cards), 1)
        self.assertEqual(str(cards[0]['e4mG8jTc']), '100')
        self.assertEqual(str(cards[0]['uYcL8IQ1']), '-1')
        razors = [row for row in products if str(row.get('P4puB2ch')).startswith('10:902000505:')]
        self.assertEqual(len(razors), 1)
        self.assertEqual(str(razors[0]['e4mG8jTc']), '100')
        valid = json.loads((OVERLAY_DIR / 'jp_valid_ids.json').read_text(encoding='utf-8'))
        self.assertIn('240000100', valid['kinds']['20'])
        self.assertIn('902000505', valid['kinds']['10'])

    def test_03_trust_shop_and_native_exchange_no_longer_carry_it(self):
        trust = sc.entry({}, {'hyKs6Sn9': [{'JV8AIH3n': '3'}]})
        self.assertEqual(
            [row for row in trust.get('TPrh6Ay3') or [] if '240000100' in str(row.get('P4puB2ch'))],
            [],
        )
        data = json.loads((OVERLAY_DIR / 'content' / 'trust_exchange.json').read_text(encoding='utf-8'))
        self.assertEqual(len(data['rows']), 7)
        self.assertEqual(
            [row for row in data['rows'] if '240000100' in str(row.get('7iJpH5zZ'))],
            [],
        )


class TestHeroTowerReturnRules(unittest.TestCase):

    @staticmethod
    def _entry(area):
        return ea.HANDLERS['cH9DnW03'](jp_survival.payload('cH9DnW03'),
                                       {'V3oXMq9f': [{'uv60hgDW': str(area)}]})

    @staticmethod
    def _start(mission):
        return ea.HANDLERS['67tFRKyo'](jp_survival.payload('67tFRKyo'),
                                       {'jQsE54Iz': [{'qo3PECw6': str(mission)}]})

    @staticmethod
    def _end(mission, block=None):
        req = {
            'jQsE54Iz': [{'qo3PECw6': str(mission)}],
            '2urzfX6d': [{'69ieJGhD': '1:1001:1'}],
            '09HRWXDf': [{'Wdi3MAs2': '0', 'S4U09svH': '0'}],
        }
        if block is not None:
            req['2w9Iyeaq'] = [{'3KJpzuC5': block}]
        return ea.HANDLERS['3cuPF20R'](jp_survival.payload('3cuPF20R'), req)

    @staticmethod
    def _restart(mission):
        return ea.HANDLERS['p02YN1JA'](jp_survival.payload('p02YN1JA'),
                                       {'jQsE54Iz': [{'qo3PECw6': str(mission)}]})

    @staticmethod
    def _retire(mission):
        return ea.HANDLERS['yW35iC40'](jp_survival.payload('yW35iC40'),
                                       {'jQsE54Iz': [{'qo3PECw6': str(mission)}]})

    @staticmethod
    def _return(area):
        return ea.HANDLERS['Ge2ZLDC1']({}, {'V3oXMq9f': [{'uv60hgDW': str(area)}]})

    @staticmethod
    def _block(out):
        return out[jp_survival.STATE_TAG][0][jp_survival.STATE_TOKEN]

    @classmethod
    def _hp_mp(cls, block):
        return {int(unit.split('|')[0]): (int(unit.split('|')[1]), int(unit.split('|')[2]))
                for unit in block.split('@')[2:] if len(unit.split('|')) >= 3}

    def test_01_entry_alone_is_not_a_challenge(self):
        p = _fresh_player()
        self._entry('1006')
        self.assertEqual(jp_survival.break_row('1006')['hN57axnr'], '0')
        self.assertEqual(jp_survival.break_row('1007')['hN57axnr'], '0')
        self.assertEqual(p.data[jp_survival.AREAS_KEY]['1006']['mission'], '')
        self.assertIsNone(p.data[jp_survival.AREAS_KEY]['1006'].get('active'))

    def test_02_start_then_end_moves_to_the_next_floor(self):
        p = _fresh_player()
        p.data['rank']['nrg'] = 9999
        floors = jp_survival.area_missions('1006')
        self._entry('1006')
        self._start(floors[0])
        self.assertEqual(jp_survival.break_row('1006')['hN57axnr'], floors[0])
        self._end(floors[0])
        self.assertEqual(jp_survival.break_row('1006')['hN57axnr'], floors[1])
        self.assertEqual(p.data[jp_survival.AREAS_KEY]['1006']['mission'], floors[1])

    def test_03_return_releases_the_challenge_keeps_the_lap_and_full_heals(self):
        p = _fresh_player()
        p.data['rank']['nrg'] = 9999
        live = jp_survival.state_block(p)
        floors = jp_survival.area_missions('1006')
        self._entry('1006')
        for mid in floors:
            self._start(mid)
            self._end(mid)
        self.assertEqual(jp_survival.break_row('1006')['IRca7hx9'], '1')

        self._entry('1006')
        self._start(floors[0])
        hurt = '1@0@0|90|9|0|||||@1|180|18|0|||||'
        self.assertEqual(self._block(self._end(floors[0], hurt)), hurt)
        self._start(floors[1])
        self.assertEqual(jp_survival.break_row('1006')['hN57axnr'], floors[1])

        out = self._return('1006')
        self.assertEqual(self._block(out), live)
        self.assertEqual(jp_survival.break_row('1006')['hN57axnr'], '0')
        self.assertEqual(jp_survival.break_row('1006')['IRca7hx9'], '1')
        self.assertEqual(p.data[jp_survival.AREAS_KEY]['1006']['mission'], '')
        self.assertIsNone(p.data[jp_survival.AREAS_KEY]['1006'].get('active'))
        self.assertNotIn(jp_survival.STATE_TAG,
                         p.data[jp_survival.AREAS_KEY]['1006'].get('groups') or {})

        entry = self._entry('1006')
        self.assertEqual(self._block(entry), live)
        self.assertEqual(jp_survival.break_row('1006')['hN57axnr'], '0')
        self._start(floors[0])
        self.assertEqual(jp_survival.break_row('1006')['hN57axnr'], floors[0])
        self.assertEqual(self._block(self._start(floors[0])), live)

    def test_04_retire_keeps_the_floor_and_the_party_state(self):
        p = _fresh_player()
        p.data['rank']['nrg'] = 9999
        floors = jp_survival.area_missions('1006')
        self._entry('1006')
        self._start(floors[0])
        hurt = '1@0@0|90|9|0|||||@1|180|18|0|||||'
        self._end(floors[0], hurt)
        self._start(floors[1])
        self._retire(floors[1])

        state = p.data[jp_survival.AREAS_KEY]['1006']
        self.assertEqual(state['mission'], floors[1])
        self.assertIsNone(state.get('active'))
        self.assertEqual(jp_survival.break_row('1006')['hN57axnr'], floors[1])
        self.assertEqual(self._hp_mp(jp_survival.state_block(p, '1006')),
                         {0: (90, 9), 1: (180, 18)})
        self._start(floors[1])
        self.assertEqual(self._hp_mp(jp_survival.state_block(p, '1006')),
                         {0: (90, 9), 1: (180, 18)})

    def test_05_three_laps_raise_the_count_and_release_each_one(self):
        p = _fresh_player()
        p.data['rank']['nrg'] = 9999
        live = jp_survival.state_block(p)
        floors = jp_survival.area_missions('1006')
        self.assertEqual(len(floors), 3)
        for lap in (1, 2, 3):
            self._entry('1006')
            self.assertEqual(jp_survival.break_row('1006')['hN57axnr'], '0')
            self.assertEqual(jp_survival.break_row('1006')['IRca7hx9'], str(lap - 1))
            for index, mid in enumerate(floors):
                self._start(mid)
                hurt = '1@0@0|90|9|0|||||@1|180|18|0|||||'
                out = self._end(mid, hurt)
                if index + 1 < len(floors):
                    self.assertEqual(self._block(out), hurt)
                else:
                    self.assertEqual(self._block(out), live)
            self.assertEqual(jp_survival.break_row('1006')['hN57axnr'], '0')
            self.assertEqual(jp_survival.break_row('1006')['IRca7hx9'], str(lap))
            self.assertEqual(p.data[jp_survival.AREAS_KEY]['1006']['lap'], str(lap))
            self.assertNotIn(jp_survival.STATE_TAG,
                             p.data[jp_survival.AREAS_KEY]['1006'].get('groups') or {})

    def test_06_each_tower_keeps_its_own_progress(self):
        p = _fresh_player()
        p.data['rank']['nrg'] = 9999
        a_floors = jp_survival.area_missions('1000')
        d_floors = jp_survival.area_missions('1006')
        self._entry('1000')
        self._start(a_floors[0])
        self._end(a_floors[0])
        self.assertEqual(jp_survival.break_row('1000')['hN57axnr'], a_floors[1])

        self._entry('1006')
        self.assertEqual(jp_survival.break_row('1006')['hN57axnr'], '0')
        self._start(d_floors[0])
        self.assertEqual(jp_survival.break_row('1006')['hN57axnr'], d_floors[0])
        self.assertEqual(jp_survival.break_row('1000')['hN57axnr'], a_floors[1])
        self._end(d_floors[0])
        self.assertEqual(jp_survival.break_row('1006')['hN57axnr'], d_floors[1])
        self.assertEqual(jp_survival.break_row('1000')['hN57axnr'], a_floors[1])
        self.assertEqual(p.data[jp_survival.AREAS_KEY]['1000']['lap'], '0')
        self.assertEqual(p.data[jp_survival.AREAS_KEY]['1006']['lap'], '0')

    def test_07_restart_keeps_the_floor_and_the_battle_state(self):
        p = _fresh_player()
        p.data['rank']['nrg'] = 9999
        floors = jp_survival.area_missions('1006')
        self._entry('1006')
        self._start(floors[0])
        hurt = '1@0@0|90|9|0|||||@1|180|18|0|||||'
        self._end(floors[0], hurt)
        self._start(floors[1])
        out = self._restart(floors[1])
        self.assertEqual(jp_survival.break_row('1006')['hN57axnr'], floors[1])
        self.assertEqual(self._hp_mp(self._block(out)), {0: (90, 9), 1: (180, 18)})

    def test_08_an_explicit_return_state_is_never_revived(self):
        p = _fresh_player()
        floors = jp_survival.area_missions('1006')
        p.data[jp_survival.AREAS_KEY] = {'1006': {
            'area': '1006', 'rules': jp_survival.RULES_VERSION, 'mission': '', 'lap': '1',
            'cursor_sequence': '3',
            'settled': [{'sequence': i + 1, 'mission': mid} for i, mid in enumerate(floors)],
            'last_end': {'mission': floors[-1], 'sequence': 3},
        }}
        p.data['progress']['cleared_missions'] = list(floors)
        self._entry('1006')
        state = p.data[jp_survival.AREAS_KEY]['1006']
        self.assertEqual((state['mission'], state['lap']), ('', '1'))
        self.assertEqual(jp_survival.break_row('1006')['hN57axnr'], '0')
        self.assertEqual(jp_survival.break_row('1006')['IRca7hx9'], '1')


class TestHeroTowerStaleTowerRelease(unittest.TestCase):

    @staticmethod
    def _entry(area):
        return ea.HANDLERS['cH9DnW03'](jp_survival.payload('cH9DnW03'),
                                       {'V3oXMq9f': [{'uv60hgDW': str(area)}]})

    @staticmethod
    def _start(mission):
        return ea.HANDLERS['67tFRKyo'](jp_survival.payload('67tFRKyo'),
                                       {'jQsE54Iz': [{'qo3PECw6': str(mission)}]})

    @staticmethod
    def _tower(area='910', mission='9110101'):
        return {'area': str(area), 'dungeon': '91101', 'mission': str(mission), 'progress': 0,
                'sequence': 1,
                'active': {'mission': str(mission), 'dungeon': '91101', 'area': str(area),
                           'sequence': 1, 'seeds': '1', 'carry': []}}

    def test_01_a_leftover_eltira_run_no_longer_blocks_the_hero_tower(self):
        p = _fresh_player()
        p.data['rank']['nrg'] = 9999
        p.data['exvius_tower'] = self._tower()
        self._entry('1000')
        self.assertIsNone(p.data['exvius_tower']['active'])
        first = jp_survival.first_floor('1000')
        out = self._start(first)
        self.assertIn('1Ke2wFgm', out)
        self.assertEqual(str(out['1Ke2wFgm'][0]['qo3PECw6']), first)
        self.assertTrue(p.data['exvius_survival']['active'])

    def test_02_another_tower_run_is_never_released(self):
        p = _fresh_player()
        p.data['rank']['nrg'] = 9999
        p.data['exvius_tower'] = self._tower(area='908', mission='9080101')
        self._entry('1000')
        self.assertEqual(p.data['exvius_tower']['active']['mission'], '9080101')
        out = self._start(jp_survival.first_floor('1000'))
        self.assertFalse(isinstance(out, dict) and '1Ke2wFgm' in out)
        self.assertFalse(p.data.get('exvius_survival', {}).get('active'))

    def test_03_the_load_normaliser_releases_only_the_locked_area(self):
        stale = ps.default_state()
        stale['exvius_tower'] = self._tower()
        ps._normalise(stale)
        self.assertIsNone(stale['exvius_tower']['active'])

        other = ps.default_state()
        other['exvius_tower'] = self._tower(area='908', mission='9080101')
        ps._normalise(other)
        self.assertEqual(other['exvius_tower']['active']['mission'], '9080101')

    def test_04_the_login_time_pass_releases_the_locked_run(self):
        p = _fresh_player()
        p.data['exvius_tower'] = self._tower()
        fs.State.state_dirty = False
        jp_survival._release_live_tower_run(fs)
        self.assertIsNone(p.data['exvius_tower']['active'])
        self.assertTrue(fs.State.state_dirty)

    def test_05_a_legacy_cursor_already_past_the_last_end_is_not_advanced_twice(self):
        floors = jp_survival.area_missions('1000')
        stale = ps.default_state()
        stale[jp_survival.AREAS_KEY] = {'1000': {
            'area': '1000', 'rules': '1', 'mission': floors[1],
            'cursor_sequence': '24',
            'settled': [{'sequence': i + 1, 'mission': mid}
                        for i, mid in enumerate(floors[:5])],
            'last_end': {'mission': floors[0], 'sequence': 24},
        }}
        state = stale[jp_survival.AREAS_KEY]['1000']
        jp_survival._normalise_state(state, '1000')
        self.assertEqual(state['mission'], floors[1])
        self.assertEqual(state['rules'], jp_survival.RULES_VERSION)


class TestMastersMissingNeverDestroySave(unittest.TestCase):
    """A data pack that lost master rows must not cost the player equipment, rewards or records."""

    COW_EQUIP = '1100000500'
    COW_MATERIA = '1500000139'

    def setUp(self):
        self._orig_load = ps._load_ndjson

    def tearDown(self):
        ps._load_ndjson = self._orig_load

    def _load_with(self, equip_rows=None, materia_rows=None):
        base = self._orig_load

        def patched(name, key_token=None):
            rows = base(name, key_token)
            extra = {'F_EQUIP_ITEM_MST.ndjson': equip_rows,
                     'F_MATERIA_MST.ndjson': materia_rows}.get(name)
            if extra:
                rows = dict(rows)
                rows.update(extra)
            return rows
        return patched

    def _saved_state_with_gear(self):
        p = _fresh_player()
        unit = p.data['roster'][0]
        iid = str(unit['instance_id'])
        unit['equipment'] = {'1': self.COW_EQUIP}
        p.data['inventory'].setdefault('equipment', [])[:] = []   # legacy save: worn copies only
        p.data['exvius_party_register'] = {
            'slots': {'0': {'loadouts': {iid: {'equipment': {'1': self.COW_EQUIP}}}}}}
        p.data['party']['deck_equips'] = {'0': {iid: {'equipment': {'1': self.COW_EQUIP}}}}
        p.data['exvius_shop_catalogue'] = {'counts': {'960000001': 3}}
        p.dirty = True
        before = {r['J1YX9kmM']: int(r['Qy5EvcK1']) for r in p.equip_item_rows()}
        self.assertEqual(before.get(self.COW_EQUIP), 1)
        return copy.deepcopy(p.data), iid

    def test_01_missing_equip_master_quarantines_keeps_ownership_and_restores(self):
        import tempfile
        data, iid = self._saved_state_with_gear()

        ps._load_ndjson = self._load_with()                       # pack without the CoW row
        loaded = ps.PlayerState(ps._normalise(copy.deepcopy(data)))
        self.assertEqual(str(loaded.data['roster'][0]['equipment']['1']), '0')
        orphans = loaded.data.get('jp_orphan_equipment')
        self.assertEqual(len(orphans), 3, orphans)
        rows = {r['J1YX9kmM']: int(r['Qy5EvcK1']) for r in loaded.equip_item_rows()}
        self.assertEqual(rows.get(self.COW_EQUIP), 1, 'ownership must survive the quarantine')
        self.assertEqual(loaded.data['exvius_shop_catalogue']['counts'], {'960000001': 3})

        with tempfile.TemporaryDirectory() as tmp:
            path = os.path.join(tmp, 'state.json')
            self.assertTrue(loaded.save(path))
            ps._load_ndjson = self._load_with(equip_rows={self.COW_EQUIP: {'J1YX9kmM': self.COW_EQUIP}})
            reloaded = ps.PlayerState.load(path)

        self.assertEqual(str(reloaded.data['roster'][0]['equipment']['1']), self.COW_EQUIP)
        self.assertEqual(
            str(reloaded.data['exvius_party_register']['slots']['0']['loadouts'][iid]['equipment']['1']),
            self.COW_EQUIP)
        self.assertEqual(
            str(reloaded.data['party']['deck_equips']['0'][iid]['equipment']['1']), self.COW_EQUIP)
        self.assertNotIn('jp_orphan_equipment', reloaded.data)
        rows = {r['J1YX9kmM']: int(r['Qy5EvcK1']) for r in reloaded.equip_item_rows()}
        self.assertEqual(rows.get(self.COW_EQUIP), 1)
        self.assertEqual(reloaded.data['exvius_shop_catalogue']['counts'], {'960000001': 3})

    def test_02_uncreditable_reward_is_mailed_and_collectable_after_the_fix(self):
        p = _fresh_player()
        ps._load_ndjson = self._load_with()                       # materia row missing
        res = jp_compat._grant_v021_reward_list(
            p, [{'kind': 22, 'id': int(self.COW_MATERIA), 'count': 3}])
        self.assertEqual(res, [])
        self.assertEqual(p.item_count(22, int(self.COW_MATERIA)), 0)
        parked = p.data.get('jp_orphan_rewards')
        self.assertEqual(len(parked), 1, parked)
        mail = next(m for m in p.data['mailbox'] if str(m['mail_id']) == str(parked[0]['mail_id']))
        self.assertEqual(mail['items'], [{'item_type': 22, 'item_id': int(self.COW_MATERIA), 'count': 3}])
        self.assertEqual(int(mail['receive_type']), 0)

        ps._load_ndjson = self._load_with(
            materia_rows={self.COW_MATERIA: {'H5jBL0Vf': self.COW_MATERIA}})
        granted = p.receive_mail(parked[0]['mail_id'])
        self.assertEqual(granted, [{'kind': 22, 'id': int(self.COW_MATERIA), 'count': 3}])
        self.assertEqual(p.item_count(22, int(self.COW_MATERIA)), 3)

    def test_03_unknown_master_shop_reward_refuses_without_charging(self):
        p = _fresh_player()
        p.grant_item(20, 1209001426, 500)
        original = sc.catalogue
        sc.catalogue = lambda: ([], [], {
            'p1': {'detail': '99991', 'limit': 2147483647, 'monthly': 0,
                   'rewards': [{'kind': 26, 'id': 999999999, 'count': 1}],
                   'cost': (20, 1209001426), 'price': 100}})
        try:
            out = sc.purchase({}, {'4mrD6JuA': [{'jPV7Xc4N': 'p1', 'Qy5EvcK1': '1'}]})
        finally:
            sc.catalogue = original
        self.assertIsInstance(out, dict)
        self.assertNotIn('4owH1uT2', out, 'unknown-master product must not report a purchase')
        self.assertEqual(p.item_count(20, 1209001426), 500)
        self.assertFalse((p.data.get('exvius_shop_catalogue') or {}).get('counts'))


    def test_04_a_lost_position_keeps_the_quarantine_record(self):
        data, iid = self._saved_state_with_gear()
        ps._load_ndjson = self._load_with()                       # rev17: the row is gone
        loaded = ps.PlayerState(ps._normalise(copy.deepcopy(data)))
        self.assertEqual(len(loaded.data['jp_orphan_equipment']), 3)

        # The player rebuilt the roster: the saved index no longer names that unit and no face holds it.
        loaded.data['roster'] = [u for u in loaded.data['roster']
                                 if str(u.get('instance_id')) != iid]
        loaded.data['exvius_party_register'] = {'slots': {}}
        loaded.data['party']['deck_equips'] = {}
        ps._load_ndjson = self._load_with(equip_rows={self.COW_EQUIP: {'J1YX9kmM': self.COW_EQUIP}})
        again = ps.PlayerState(ps._normalise(copy.deepcopy(loaded.data)))
        self.assertEqual(len(again.data.get('jp_orphan_equipment') or []), 3,
                         'a record whose holder is gone must survive for a later boot')

    def test_05_a_party_loadout_only_copy_stays_owned(self):
        p = _fresh_player()
        unit = p.data['roster'][0]
        iid = str(unit['instance_id'])
        unit['equipment'] = {str(n): '0' for n in range(1, 7)}
        unit['shift_equipment'] = {str(n): '0' for n in range(1, 7)}
        p.data['inventory'].setdefault('equipment', [])[:] = []    # legacy save: no bag row either
        p.data['exvius_party_register'] = {
            'slots': {'0': {'loadouts': {iid: {'equipment': {'1': self.COW_EQUIP}}}}}}
        p.data['party']['deck_equips'] = {}
        data = copy.deepcopy(p.data)

        ps._load_ndjson = self._load_with()                       # rev17: the row is gone
        loaded = ps.PlayerState(ps._normalise(copy.deepcopy(data)))
        self.assertEqual(
            str(loaded.data['exvius_party_register']['slots']['0']['loadouts'][iid]['equipment']['1']),
            '0')
        rows = {r['J1YX9kmM']: int(r['Qy5EvcK1']) for r in loaded.equip_item_rows()}
        self.assertEqual(rows.get(self.COW_EQUIP), 1,
                         'a party-loadout-only copy needs the floor; the roster never carried it')

    def test_06_a_reordered_roster_does_not_give_the_copy_to_another_unit(self):
        data, iid = self._saved_state_with_gear()
        ps._load_ndjson = self._load_with()
        loaded = ps.PlayerState(ps._normalise(copy.deepcopy(data)))
        loaded.data['roster'].reverse()                           # index 0 is now another unit
        ps._load_ndjson = self._load_with(equip_rows={self.COW_EQUIP: {'J1YX9kmM': self.COW_EQUIP}})
        again = ps.PlayerState(ps._normalise(copy.deepcopy(loaded.data)))
        owner = next(u for u in again.data['roster'] if str(u.get('instance_id')) == iid)
        self.assertEqual(str(owner['equipment']['1']), self.COW_EQUIP)
        others = [u for u in again.data['roster'] if str(u.get('instance_id')) != iid]
        for other in others:
            self.assertNotEqual(str((other.get('equipment') or {}).get('1')), self.COW_EQUIP,
                                'a reorder must not hand the id to whoever sits at that index now')

    def test_07_restoring_a_quarantined_slot_cancels_the_floor_row(self):
        """M6: the floor row exists only while the copy is quarantined -- not after the slot is restored."""
        data, iid = self._saved_state_with_gear()                 # legacy save: worn copy, empty bag
        ps._load_ndjson = self._load_with()                       # rev17: the row is gone
        loaded = ps.PlayerState(ps._normalise(copy.deepcopy(data)))
        bag = {str(r['item_id']): int(r['count']) for r in loaded.data['inventory']['equipment']}
        self.assertEqual(bag.get(self.COW_EQUIP), 1, 'the floor keeps the quarantined copy owned')

        ps._load_ndjson = self._load_with(equip_rows={self.COW_EQUIP: {'J1YX9kmM': self.COW_EQUIP}})
        again = ps.PlayerState(ps._normalise(copy.deepcopy(loaded.data)))
        self.assertEqual(str(again.data['roster'][0]['equipment']['1']), self.COW_EQUIP)
        bag = {str(r['item_id']): int(r['count']) for r in again.data['inventory']['equipment']}
        self.assertNotIn(self.COW_EQUIP, bag, 'a worn copy must not stay in the bag as a ghost row')
        rows = {r['J1YX9kmM']: int(r['Qy5EvcK1']) for r in again.equip_item_rows()}
        self.assertEqual(rows.get(self.COW_EQUIP), 1)

    def test_08_an_existing_bag_quantity_survives_the_restore(self):
        """M6 second half: the count that was in the bag before the accident is not lowered."""
        data, iid = self._saved_state_with_gear()
        data['inventory']['equipment'] = [{'item_id': int(self.COW_EQUIP), 'count': 2}]
        ps._load_ndjson = self._load_with()                       # rev17
        loaded = ps.PlayerState(ps._normalise(copy.deepcopy(data)))
        bag = {str(r['item_id']): int(r['count']) for r in loaded.data['inventory']['equipment']}
        self.assertEqual(bag.get(self.COW_EQUIP), 2, 'the floor must never lower a real bag row')
        ps._load_ndjson = self._load_with(equip_rows={self.COW_EQUIP: {'J1YX9kmM': self.COW_EQUIP}})
        again = ps.PlayerState(ps._normalise(copy.deepcopy(loaded.data)))
        bag = {str(r['item_id']): int(r['count']) for r in again.data['inventory']['equipment']}
        self.assertEqual(bag.get(self.COW_EQUIP), 2, 'the two copies the player owned are still there')

    def test_09_a_claimed_orphan_reward_is_not_mailed_twice(self):
        """L5: the old dedupe only looked at a mail still in the inbox, so a claim + retry re-sent it."""
        p = _fresh_player()
        ps._load_ndjson = self._load_with()                       # materia row missing
        row = [{'kind': 22, 'id': int(self.COW_MATERIA), 'count': 3}]
        jp_compat._grant_v021_reward_list(p, row)
        parked = p.data.get('jp_orphan_rewards')
        self.assertEqual(len(parked), 1, parked)
        ps._load_ndjson = self._load_with(materia_rows={self.COW_MATERIA: {'H5jBL0Vf': self.COW_MATERIA}})
        self.assertEqual(p.receive_mail(parked[0]['mail_id']),
                         [{'kind': 22, 'id': int(self.COW_MATERIA), 'count': 3}])
        # The claim no longer spends the dedupe: drop the claimed mail as the mailbox purge would.
        p.data['mailbox'] = [m for m in p.data['mailbox'] if int(m.get('receive_type', 0) or 0) != 2]
        self.assertEqual(p.item_count(22, int(self.COW_MATERIA)), 3)

        ps._load_ndjson = self._load_with()                       # the pack is broken again
        jp_compat._grant_v021_reward_list(p, row)
        self.assertEqual(len(p.data['mailbox']), 0, 'the same reward must not be mailed a second time')
        self.assertEqual(p.item_count(22, int(self.COW_MATERIA)), 3)


class TestXenostoneCraftRecoveryAndShopRows(unittest.TestCase):
    @classmethod
    def _build_mst_overlay(cls, target_dir: pathlib.Path, band_equip_ids: list[str], with_recipes: bool = True) -> None:
        import shutil
        for src in JP_MST.glob('*.ndjson'):
            if src.name in ('F_EQUIP_ITEM_MST.ndjson', 'F_RECIPE_MST.ndjson'):
                continue
            dst = target_dir / src.name
            if dst.exists():
                dst.unlink()
            try:
                os.link(src, dst)
            except OSError:
                shutil.copy2(src, dst)

        eq_lines = (JP_MST / 'F_EQUIP_ITEM_MST.ndjson').read_text(encoding='utf-8').splitlines()
        eq_template = json.loads(eq_lines[0])
        existing_eq = {str(json.loads(line).get('J1YX9kmM') or '') for line in eq_lines if line.strip()}
        for eid in band_equip_ids:
            if eid in existing_eq:
                continue
            existing_eq.add(eid)
            row = dict(eq_template, J1YX9kmM=eid, **{'0HUPxDf1': eid})
            eq_lines.append(json.dumps(row, ensure_ascii=False, separators=(',', ':')))
        (target_dir / 'F_EQUIP_ITEM_MST.ndjson').write_text('\n'.join(eq_lines) + '\n', encoding='utf-8')

        if with_recipes:
            import jp_craft_recovery as jcr
            rec_lines = (JP_MST / 'F_RECIPE_MST.ndjson').read_text(encoding='utf-8').splitlines()
            rec_template = json.loads(rec_lines[0])
            next_rid = 990000000
            for root, family in jcr.BASE_FAMILY_IDS.items():
                prev = root
                for eid in sorted(family):
                    if eid == root:
                        continue
                    next_rid += 1
                    row = dict(
                        rec_template,
                        MpNE6gB5=str(next_rid),
                        gak9Gb3N='21',
                        **{'6uIYE15X': eid, 'HS7V6Ww1': f'21:{prev}:1'},
                    )
                    rec_lines.append(json.dumps(row, ensure_ascii=False, separators=(',', ':')))
                    prev = eid
            (target_dir / 'F_RECIPE_MST.ndjson').write_text('\n'.join(rec_lines) + '\n', encoding='utf-8')
        else:
            src_rec = JP_MST / 'F_RECIPE_MST.ndjson'
            dst_rec = target_dir / 'F_RECIPE_MST.ndjson'
            try:
                os.link(src_rec, dst_rec)
            except OSError:
                shutil.copy2(src_rec, dst_rec)

    @classmethod
    def setUpClass(cls):
        import tempfile
        import jp_craft_recovery as jcr
        import jp_equip_recover as jer
        cls._mst_tmpdir = tempfile.TemporaryDirectory()
        cls._synth_mst = pathlib.Path(cls._mst_tmpdir.name)
        eq_ids = sorted(set(jcr.REQUIRED_EQUIP_IDS).union(*jcr.BASE_FAMILY_IDS.values()))
        eq_set = set(eq_ids)
        for cand in range(jer.EQUIP_ID_MIN, jer.EQUIP_ID_MAX + 1):
            if len(eq_ids) >= jer.EQUIP_BAND_MIN_ROWS:
                break
            sid = str(cand)
            if sid not in eq_set:
                eq_set.add(sid)
                eq_ids.append(sid)
        cls._build_mst_overlay(cls._synth_mst, eq_ids, with_recipes=True)

    @classmethod
    def tearDownClass(cls):
        cls._mst_tmpdir.cleanup()

    def setUp(self):
        import tempfile
        self._old_ps_mst = ps.MST_DIR
        self._old_dp_mst = dp.MST_DIR
        self._old_fs_state = getattr(fs, 'STATE_FILE', None)
        self._old_dp_state = getattr(dp, 'STATE_FILE', None)
        self._tmpdir = tempfile.TemporaryDirectory()
        self._state_path = pathlib.Path(self._tmpdir.name) / 'state.json'
        fs.STATE_FILE = str(self._state_path)
        dp.STATE_FILE = str(self._state_path)
        self._switch_mst(self._synth_mst)

    def tearDown(self):
        self._switch_mst(pathlib.Path(self._old_ps_mst))
        dp.MST_DIR = self._old_dp_mst
        fs.STATE_FILE = self._old_fs_state
        dp.STATE_FILE = self._old_dp_state
        self._tmpdir.cleanup()

    def _switch_mst(self, mst_path: pathlib.Path):
        ps.MST_DIR = str(mst_path)
        dp.MST_DIR = str(mst_path)
        ps._TABLES.clear()
        sc.catalogue.cache_clear()
        sc.labels.cache_clear()

    def _player(self, mode: str = 'live', counts: dict | None = None) -> ps.PlayerState:
        p = _fresh_player(mode=mode)
        p.grant_item(20, 1209001426, 10000)
        if counts is not None:
            p.data['exvius_shop_catalogue'] = {'counts': dict(counts)}
        return p

    def _entry_req(self, cat: str = '4') -> dict:
        return {'hyKs6Sn9': [{'JV8AIH3n': cat}]}

    def _buy_req(self, pid: str, qty: int = 1) -> dict:
        return {'4mrD6JuA': [{'jPV7Xc4N': pid, 'Qy5EvcK1': str(qty)}]}

    def _q_map(self, out: dict) -> dict[str, int]:
        return {
            str(r['jPV7Xc4N']): int(r['Q8GLK1pz'])
            for r in (out.get('qS62ewjH') or [])
        }

    def test_01_shop_rows_233_and_korean_labels(self):
        details, products, offers = sc.catalogue()
        by_name = {d['6uvHX2JG']: d['3X1gLufw'] for d in details}
        expected_counts = (
            ('제노스톤 교환소: 일반 장비', 119),
            ('제노스톤 교환소: 상급 장비\u00b7아이템', 44),
            ('제노스톤 교환소: 되돌리기', 70),
        )
        all_xeno_pids = []
        for sname, exp_len in expected_counts:
            self.assertIn(sname, by_name)
            sprods = [p for p in products if p['3X1gLufw'] == by_name[sname]]
            self.assertEqual(len(sprods), exp_len, sname)
            all_xeno_pids.extend(str(p['jPV7Xc4N']) for p in sprods)
        self.assertEqual(len(all_xeno_pids), 233)
        self.assertEqual(len(set(all_xeno_pids)), 233)
        self.assertEqual(set(all_xeno_pids), {f'960015{i:03d}' for i in range(233)})
        labels = sc.labels()
        for i in range(233):
            pid = f'960015{i:03d}'
            self.assertIn(pid, offers)
            self.assertIn(pid, labels)
            nm = labels[pid]['name']
            self.assertFalse(nm.isdigit(), f'{pid} fell back to numeric id {nm}')
            self.assertNotRegex(nm, r'[\u3040-\u30ff]')

    def test_02_scenario_1_entry_lowers_saves_and_purchase_via_handlers(self):
        p = self._player(counts={'960015000': 1})
        handlers = ea._all_handlers()
        out = handlers['6nTcSp4R']({}, self._entry_req('7'))
        self.assertEqual(self._q_map(out)['960015000'], 0)
        self.assertEqual(p.data['exvius_shop_catalogue']['counts']['960015000'], 0)
        self.assertTrue(self._state_path.is_file())
        saved = json.loads(self._state_path.read_text(encoding='utf-8'))
        self.assertEqual(saved['exvius_shop_catalogue']['counts']['960015000'], 0)

        buy_out = handlers['W58vo4Hp']({}, self._buy_req('960015000', 1))
        self.assertIn('4owH1uT2', buy_out)
        self.assertEqual(p.data['exvius_shop_catalogue']['counts']['960015000'], 1)
        re_out = handlers['6nTcSp4R']({}, self._entry_req('7'))
        self.assertEqual(self._q_map(re_out)['960015000'], 1)
        self.assertEqual(p.data['exvius_shop_catalogue']['counts']['960015000'], 1)

    def test_03_scenario_2_owned_bag_roster_custom_and_run_no_double_count(self):
        p_bag = self._player(counts={'960015000': 1})
        p_bag.data.setdefault('inventory', {})['equipment'] = [{'item_id': 1100000507, 'count': 1}]
        out_bag = sc.entry({}, self._entry_req('7'))
        self.assertEqual(self._q_map(out_bag)['960015000'], 1)
        self.assertNotIn('4owH1uT2', sc.purchase({}, self._buy_req('960015000', 1)))

        p_ros = self._player(counts={'960015000': 1})
        u_ros = p_ros.grant_unit(100000102)
        u_ros['equipment'] = {'1': '1100000508'}
        out_ros = sc.entry({}, self._entry_req('7'))
        self.assertEqual(self._q_map(out_ros)['960015000'], 1)
        self.assertNotIn('4owH1uT2', sc.purchase({}, self._buy_req('960015000', 1)))

        p_cus = self._player(counts={'960015000': 1})
        p_cus.data['exvius_equip_grow'] = {'custom': {'1520000001': {'base_item_id': '1100000725'}}}
        out_cus = sc.entry({}, self._entry_req('7'))
        self.assertEqual(self._q_map(out_cus)['960015000'], 1)
        self.assertNotIn('4owH1uT2', sc.purchase({}, self._buy_req('960015000', 1)))

        p_run = self._player(counts={'960015051': 1, '960015052': 1})
        p_run.data['exvius_equip_grow'] = {
            'custom': {'1520000002': {'base_item_id': '1100000735', 'ex_learn': '', 'before_ex_learn': ''}},
            'run': {'custom_id': 1520000002, 'base_item_id': '1100000735', 'ex_learn': '', 'before_ex_learn': ''},
        }
        out_run = sc.entry({}, self._entry_req('7'))
        q_run = self._q_map(out_run)
        self.assertEqual(q_run['960015051'], 1)
        self.assertEqual(q_run['960015052'], 0)

    def test_04_scenarios_3_and_4_v023_over_limit_counts(self):
        p3 = self._player(counts={'960015000': 3})
        p3.data.setdefault('inventory', {})['equipment'] = [{'item_id': 1100000500, 'count': 1}]
        out3 = sc.entry({}, self._entry_req('7'))
        self.assertEqual(p3.data['exvius_shop_catalogue']['counts']['960015000'], 1)
        self.assertEqual(self._q_map(out3)['960015000'], 1)
        self.assertNotIn('4owH1uT2', sc.purchase({}, self._buy_req('960015000', 1)))

        p4 = self._player(counts={'960015000': 3})
        out4 = sc.entry({}, self._entry_req('7'))
        self.assertEqual(p4.data['exvius_shop_catalogue']['counts']['960015000'], 0)
        self.assertEqual(self._q_map(out4)['960015000'], 0)
        self.assertNotIn('4owH1uT2', sc.purchase({}, self._buy_req('960015000', 2)))
        self.assertEqual(p4.data['exvius_shop_catalogue']['counts']['960015000'], 0)
        self.assertIn('4owH1uT2', sc.purchase({}, self._buy_req('960015000', 1)))
        out4_re = sc.entry({}, self._entry_req('7'))
        self.assertEqual(p4.data['exvius_shop_catalogue']['counts']['960015000'], 1)
        self.assertEqual(self._q_map(out4_re)['960015000'], 1)

    def test_05_scenario_5_ring_two_row_allocation(self):
        p1 = self._player(counts={'960015051': 1, '960015052': 1})
        p1.data.setdefault('inventory', {})['equipment'] = [{'item_id': 1100000611, 'count': 1}]
        out1 = sc.entry({}, self._entry_req('7'))
        self.assertEqual(p1.data['exvius_shop_catalogue']['counts']['960015051'], 1)
        self.assertEqual(p1.data['exvius_shop_catalogue']['counts']['960015052'], 0)
        self.assertEqual(self._q_map(out1)['960015051'], 1)
        self.assertEqual(self._q_map(out1)['960015052'], 0)

        p2 = self._player(counts={'960015051': 1, '960015052': 1})
        out2 = sc.entry({}, self._entry_req('7'))
        self.assertEqual(self._q_map(out2)['960015051'], 0)
        self.assertEqual(self._q_map(out2)['960015052'], 0)
        self.assertIn('4owH1uT2', sc.purchase({}, self._buy_req('960015051', 1)))
        self.assertIn('4owH1uT2', sc.purchase({}, self._buy_req('960015052', 1)))
        self.assertEqual(p2.data['exvius_shop_catalogue']['counts']['960015051'], 1)
        self.assertEqual(p2.data['exvius_shop_catalogue']['counts']['960015052'], 1)

        p3 = self._player(counts={'960015051': 1, '960015052': 1})
        sc.entry({}, self._entry_req('7'))
        self.assertIn('4owH1uT2', sc.purchase({}, self._buy_req('960015051', 1)))
        out3 = sc.entry({}, self._entry_req('7'))
        self.assertEqual(p3.data['exvius_shop_catalogue']['counts']['960015051'], 1)
        self.assertEqual(p3.data['exvius_shop_catalogue']['counts']['960015052'], 0)
        self.assertEqual(self._q_map(out3)['960015051'], 1)
        self.assertEqual(self._q_map(out3)['960015052'], 0)

        p4 = self._player(counts={'960015051': 2, '960015052': 2})
        p4.data.setdefault('inventory', {})['equipment'] = [{'item_id': 1100000604, 'count': 2}]
        out4 = sc.entry({}, self._entry_req('7'))
        self.assertEqual(p4.data['exvius_shop_catalogue']['counts']['960015051'], 1)
        self.assertEqual(p4.data['exvius_shop_catalogue']['counts']['960015052'], 1)
        self.assertEqual(self._q_map(out4)['960015051'], 1)
        self.assertEqual(self._q_map(out4)['960015052'], 1)

    def test_06_scenario_6_upper_fragments(self):
        p_frag = self._player(counts={'960015115': 1, '960015150': 1})
        p_frag.grant_item(20, 1209002020, 1)
        p_frag.grant_item(20, 1209002087, 1)
        out_frag = sc.entry({}, self._entry_req('7'))
        self.assertEqual(self._q_map(out_frag)['960015115'], 1)
        self.assertEqual(self._q_map(out_frag)['960015150'], 1)

        p_eq = self._player(counts={'960015115': 1, '960015150': 1})
        p_eq.data.setdefault('inventory', {})['equipment'] = [{'item_id': 1100000816, 'count': 1}]
        p_eq.data['exvius_equip_grow'] = {'custom': {'1520000010': {'base_item_id': '1100000835'}}}
        out_eq = sc.entry({}, self._entry_req('7'))
        self.assertEqual(self._q_map(out_eq)['960015115'], 1)
        self.assertEqual(self._q_map(out_eq)['960015150'], 1)

        p_none = self._player(counts={'960015115': 1, '960015150': 1})
        out_none = sc.entry({}, self._entry_req('7'))
        self.assertEqual(p_none.data['exvius_shop_catalogue']['counts']['960015115'], 0)
        self.assertEqual(p_none.data['exvius_shop_catalogue']['counts']['960015150'], 0)
        self.assertEqual(self._q_map(out_none)['960015115'], 0)
        self.assertEqual(self._q_map(out_none)['960015150'], 0)

    def test_07_scenario_7_quarantined_equipment_only(self):
        p = self._player(counts={'960015000': 1})
        p.data['exvius_equip_grow'] = {
            'custom_quarantine': {
                '1520000099': {
                    'rec': {'base_item_id': '1100000725'},
                    'reason': 'invalid custom equip',
                    'at': 1,
                }
            }
        }
        out = sc.entry({}, self._entry_req('7'))
        self.assertEqual(p.data['exvius_shop_catalogue']['counts']['960015000'], 1)
        self.assertEqual(self._q_map(out)['960015000'], 1)

    def test_08_scenario_8_thin_master_noop(self):
        self._switch_mst(JP_MST)
        p = self._player(counts={'960015000': 1, '960015115': 1})
        sc.entry({}, self._entry_req('4'))
        self.assertEqual(p.data['exvius_shop_catalogue']['counts']['960015000'], 1)
        self.assertEqual(p.data['exvius_shop_catalogue']['counts']['960015115'], 1)
        self.assertFalse(self._state_path.exists())

    def test_09_scenario_9_frozen_cat5_cat7_and_nontarget(self):
        p_frz = self._player(mode='frozen', counts={'960015000': 1})
        sc.entry({}, self._entry_req('4'))
        self.assertEqual(p_frz.data['exvius_shop_catalogue']['counts']['960015000'], 1)
        self.assertFalse(self._state_path.exists())

        p_cat5 = self._player(counts={'960015000': 1})
        sc.entry({}, self._entry_req('5'))
        self.assertEqual(p_cat5.data['exvius_shop_catalogue']['counts']['960015000'], 1)

        p_cat7 = self._player(counts={'960015000': 1, '960015143': 1})
        sc.entry({}, self._entry_req('7'))
        self.assertEqual(p_cat7.data['exvius_shop_catalogue']['counts']['960015000'], 0)
        self.assertEqual(p_cat7.data['exvius_shop_catalogue']['counts']['960015143'], 1)

    def test_10_cow_type7_entry_calls_craft_recovery_once(self):
        import jp_craft_recovery as jcr

        orig_recover = jcr.recover_xenostone_counts
        calls = []

        def tracked(*args, **kwargs):
            calls.append(1)
            return orig_recover(*args, **kwargs)

        jcr.recover_xenostone_counts = tracked
        try:
            p = self._player(counts={'960015000': 1})
            out = sc.entry({}, self._entry_req('7'))
        finally:
            jcr.recover_xenostone_counts = orig_recover
        self.assertEqual(len(calls), 1)
        self.assertEqual(p.data['exvius_shop_catalogue']['counts']['960015000'], 0)
        self.assertEqual(self._q_map(out)['960015000'], 0)

    def test_11_thin_master_under_586_with_all_18_required_ids_noop(self):
        import tempfile
        import jp_craft_recovery as jcr
        with tempfile.TemporaryDirectory() as thin_dir:
            thin_path = pathlib.Path(thin_dir)
            self._build_mst_overlay(thin_path, sorted(set(jcr.REQUIRED_EQUIP_IDS)), with_recipes=False)
            self._switch_mst(thin_path)
            self.assertFalse(jcr.master_ready(ps))
            p = self._player(counts={'960015000': 1, '960015115': 1})
            sc.entry({}, self._entry_req('7'))
            self.assertEqual(p.data['exvius_shop_catalogue']['counts']['960015000'], 1)
            self.assertEqual(p.data['exvius_shop_catalogue']['counts']['960015115'], 1)
            self.assertFalse(self._state_path.exists())

    def test_12_recovery_exception_does_not_break_shop_entry(self):
        import jp_craft_recovery as jcr

        orig_recover = jcr.recover_xenostone_counts

        def boom(*args, **kwargs):
            raise ValueError('corrupt count')

        jcr.recover_xenostone_counts = boom
        try:
            p = self._player(counts={'960015000': 1})
            out = sc.entry({}, self._entry_req('7'))
        finally:
            jcr.recover_xenostone_counts = orig_recover
        self.assertEqual(len(out.get('F2rNo6qf') or []), 16)
        self.assertEqual(p.data['exvius_shop_catalogue']['counts']['960015000'], 1)


class TestStoryMapEventSwitchSync(unittest.TestCase):
    _T0 = 1_700_000_000

    def setUp(self):
        self._clock = [self._T0]
        self._old_clock = jp_compat._ROTATION_CLOCK
        jp_compat._ROTATION_CLOCK = lambda: self._clock[0]

    def tearDown(self):
        jp_compat._ROTATION_CLOCK = self._old_clock

    def _on(self, p, sid):
        pos = ps.switch_position(sid)
        self.assertIsNotNone(pos, sid)
        return pos[1] in p.switches.get(str(pos[0]), set())

    def _grant(self, p, sid):
        pos = ps.switch_position(sid)
        self.assertIsNotNone(pos, sid)
        p.grant_switch(str(pos[0]), int(pos[1]))

    def _pending(self, p):
        return p.data.get(jp_compat.STORY_MAP_EVENT_PENDING_KEY) or {}

    def test_01_first_boot_records_pending_without_grant(self):
        p = _fresh_player()
        p.data['progress'].setdefault('cleared_missions', []).append('11710505')
        self._grant(p, '10313500')
        self.assertFalse(self._on(p, '10313002'))
        self.assertEqual(jp_compat._sync_story_map_event_switches(p), [])
        self.assertFalse(self._on(p, '10313002'))
        entry = self._pending(p).get('10313002') or {}
        self.assertEqual(entry.get('count'), 1)
        self.assertGreater(int(entry.get('first_seen') or 0), 0)
        self.assertGreater(int(entry.get('last_seen') or 0), 0)
        self.assertTrue(p.dirty)

    def test_02_second_boot_grants_and_clears_pending(self):
        p = _fresh_player()
        self._grant(p, '10313500')
        self.assertEqual(jp_compat._sync_story_map_event_switches(p), [])
        self.assertFalse(self._on(p, '10313002'))
        self._clock[0] = self._T0 + jp_compat.STORY_MAP_EVENT_PENDING_MIN_AGE
        synced = jp_compat._sync_story_map_event_switches(p)
        self.assertEqual(synced, ['10313002'])
        self.assertTrue(self._on(p, '10313002'))
        self.assertNotIn('10313002', self._pending(p))
        self.assertEqual(jp_compat._sync_story_map_event_switches(p), [])
        self.assertTrue(self._on(p, '10313002'))

    def test_03_normal_grant_between_boots_clears_pending(self):
        p = _fresh_player()
        self._grant(p, '10313500')
        self.assertEqual(jp_compat._sync_story_map_event_switches(p), [])
        self.assertIn('10313002', self._pending(p))
        self._grant(p, '10313002')
        self.assertEqual(jp_compat._sync_story_map_event_switches(p), [])
        self.assertTrue(self._on(p, '10313002'))
        self.assertNotIn(jp_compat.STORY_MAP_EVENT_PENDING_KEY, p.data)

    def test_04_non_whitelisted_pair_never_granted(self):
        self.assertEqual(jp_compat.STORY_MAP_EVENT_SYNC_PAIRS, (('10313500', '10313002'), ('20530002', '10313004')))
        p = _fresh_player()
        self._grant(p, '10313500')
        self._grant(p, '10315400')
        jp_compat._sync_story_map_event_switches(p)
        self._clock[0] = self._T0 + jp_compat.STORY_MAP_EVENT_PENDING_MIN_AGE
        synced = jp_compat._sync_story_map_event_switches(p)
        self.assertEqual(synced, ['10313002'])
        self.assertTrue(self._on(p, '10313002'))
        self.assertFalse(self._on(p, '10315002'))
        self.assertNotIn('10315002', self._pending(p))
        jp_compat._sync_story_map_event_switches(p)
        self.assertFalse(self._on(p, '10315002'))

    def test_05_response_paths_do_not_sync(self):
        p = _fresh_player()
        self._grant(p, '10313500')
        ea.HANDLERS['j5JHKq6S']({}, {})
        cs.reply_pipeline({'ExQ7H1ok': []}, reply_id='6n1z4Q9X', plaintext='{}', mid='', spec_key='6n1z4Q9X')
        ea.HANDLERS['j5JHKq6S']({}, {})
        cs.reply_pipeline({'ExQ7H1ok': []}, reply_id='6n1z4Q9X', plaintext='{}', mid='', spec_key='6n1z4Q9X')
        self.assertFalse(self._on(p, '10313002'))
        self.assertNotIn('10313002', self._pending(p))

    def test_06_missing_switch_data_skips_without_exception(self):
        p = _fresh_player()
        self._grant(p, '10313500')
        original = ps.switch_position

        def broken(_sid):
            raise FileNotFoundError('F_SWITCH_MST.ndjson')

        ps.switch_position = broken
        try:
            self.assertEqual(jp_compat._sync_story_map_event_switches(p), [])
        finally:
            ps.switch_position = original
        self.assertFalse(self._on(p, '10313002'))
        self.assertNotIn('10313002', self._pending(p))

    def test_07_not_progressed_story_req_only_and_already_granted_unchanged(self):
        p = _fresh_player()
        self.assertEqual(jp_compat._sync_story_map_event_switches(p), [])
        self.assertFalse(self._on(p, '10313002'))
        self.assertNotIn(jp_compat.STORY_MAP_EVENT_PENDING_KEY, p.data)
        self._grant(p, '10312002')
        self.assertEqual(jp_compat._sync_story_map_event_switches(p), [])
        self.assertFalse(self._on(p, '10313002'))
        self.assertNotIn('10313002', self._pending(p))
        self._grant(p, '10313500')
        self._grant(p, '10313002')
        self.assertEqual(jp_compat._sync_story_map_event_switches(p), [])
        self.assertTrue(self._on(p, '10313002'))
        self.assertNotIn('10313002', self._pending(p))

    def test_08_whitelist_pairs_are_mission_clear_gated_and_never_locked(self):
        self.assertEqual(jp_compat.STORY_MAP_EVENT_SYNC_REQ_TYPES, {'10313500': '101', '20530002': '201'})
        for req, grant in jp_compat.STORY_MAP_EVENT_SYNC_PAIRS:
            req_pos = ps.switch_position(req)
            self.assertIsNotNone(req_pos, req)
            self.assertEqual(str(req_pos[0]), jp_compat.STORY_MAP_EVENT_SYNC_REQ_TYPES[req], req)
            self.assertIsNotNone(ps.switch_position(grant), grant)
            self.assertNotIn(grant, set(jp_compat.STORY_LOCKED))

    def test_09_under_24h_two_boots_do_not_grant_then_grants_at_24h(self):
        p = _fresh_player()
        self._grant(p, '10313500')
        self.assertEqual(jp_compat._sync_story_map_event_switches(p), [])
        self._clock[0] = self._T0 + jp_compat.STORY_MAP_EVENT_PENDING_MIN_AGE - 1
        self.assertEqual(jp_compat._sync_story_map_event_switches(p), [])
        self.assertFalse(self._on(p, '10313002'))
        entry = self._pending(p).get('10313002') or {}
        self.assertEqual(entry.get('first_seen'), self._T0)
        self.assertEqual(entry.get('last_seen'), self._clock[0])
        self.assertGreaterEqual(int(entry.get('count') or 0), 1)
        self._clock[0] = self._T0 + jp_compat.STORY_MAP_EVENT_PENDING_MIN_AGE
        self.assertEqual(jp_compat._sync_story_map_event_switches(p), ['10313002'])
        self.assertTrue(self._on(p, '10313002'))
        self.assertNotIn('10313002', self._pending(p))

    def test_10_abnormal_pending_values_reset_without_grant(self):
        cases = [
            {'count': 1, 'first_seen': str(self._T0 - 90000), 'last_seen': self._T0},
            {'count': 2, 'first_seen': -5, 'last_seen': self._T0},
            {'count': 2, 'last_seen': self._T0},
            {'count': '2', 'first_seen': self._T0 - 90000, 'last_seen': self._T0},
            {'count': 2, 'first_seen': self._T0 + 90000, 'last_seen': self._T0},
            'not-a-dict',
        ]
        for entry in cases:
            with self.subTest(entry=entry):
                self._clock[0] = self._T0
                p = _fresh_player()
                self._grant(p, '10313500')
                p.data[jp_compat.STORY_MAP_EVENT_PENDING_KEY] = {'10313002': entry}
                self.assertEqual(jp_compat._sync_story_map_event_switches(p), [])
                self.assertFalse(self._on(p, '10313002'))
                reset = self._pending(p).get('10313002') or {}
                self.assertEqual(reset.get('count'), 1)
                self.assertEqual(reset.get('first_seen'), self._T0)
                self.assertEqual(reset.get('last_seen'), self._T0)
                self._clock[0] = self._T0 + jp_compat.STORY_MAP_EVENT_PENDING_MIN_AGE
                self.assertEqual(jp_compat._sync_story_map_event_switches(p), ['10313002'])
                self.assertTrue(self._on(p, '10313002'))

    def test_11_pending_container_not_dict_resets_without_grant(self):
        p = _fresh_player()
        self._grant(p, '10313500')
        p.data[jp_compat.STORY_MAP_EVENT_PENDING_KEY] = 'broken'
        self.assertEqual(jp_compat._sync_story_map_event_switches(p), [])
        self.assertFalse(self._on(p, '10313002'))
        entry = self._pending(p).get('10313002') or {}
        self.assertEqual(entry.get('count'), 1)
        self.assertEqual(entry.get('first_seen'), self._T0)

    def test_12_install_story_switches_double_boot_saves_and_gates_on_age(self):
        p = _fresh_player()
        self._grant(p, '10313500')
        saves = []
        p.save = lambda path, force=False: saves.append((path, force))

        class _State:
            pass

        class _St:
            STATE_FILE = 'dummy-state.json'

        class _Server:
            pass

        _State.player = p
        _Server.State = _State
        _Server.st = _St()
        jp_compat.install_story_switches(_Server())
        self.assertFalse(self._on(p, '10313002'))
        self.assertIn('10313002', self._pending(p))
        self.assertEqual(saves, [('dummy-state.json', True)])
        self._clock[0] = self._T0 + 3600
        jp_compat.install_story_switches(_Server())
        self.assertFalse(self._on(p, '10313002'))
        self.assertEqual(self._pending(p)['10313002'].get('first_seen'), self._T0)
        self.assertEqual(len(saves), 2)
        self._clock[0] = self._T0 + jp_compat.STORY_MAP_EVENT_PENDING_MIN_AGE
        jp_compat.install_story_switches(_Server())
        self.assertTrue(self._on(p, '10313002'))
        self.assertNotIn('10313002', self._pending(p))
        self.assertEqual(len(saves), 3)

    def test_13_r01_evidence_mission_11710801_grants_immediately(self):
        p = _fresh_player()
        p.data['progress'].setdefault('cleared_missions', []).append('11710801')
        self._grant(p, '10313500')
        self.assertEqual(jp_compat._sync_story_map_event_switches(p), ['10313002'])
        self.assertTrue(self._on(p, '10313002'))
        self.assertNotIn('10313002', self._pending(p))

    def test_14_r02_evidence_mission_11710506_grants_immediately(self):
        p = _fresh_player()
        p.data['progress'].setdefault('cleared_missions', []).append('11710506')
        self._grant(p, '10313500')
        self.assertEqual(jp_compat._sync_story_map_event_switches(p), ['10313002'])
        self.assertTrue(self._on(p, '10313002'))
        self.assertNotIn('10313002', self._pending(p))

    def test_15_r03_r04_quest_evidence_grants_immediately(self):
        for state in ('1', '2'):
            with self.subTest(state=state):
                p = _fresh_player()
                p.data['exvius_map'] = {'quests': {'104400101': {'4kcAD9fW': state}}}
                self._grant(p, '10313500')
                self.assertEqual(jp_compat._sync_story_map_event_switches(p), ['10313002'])
                self.assertTrue(self._on(p, '10313002'))

    def test_16_r05_r06_town_evidence_grants_immediately(self):
        for town in ('17101', 17101):
            with self.subTest(town=town):
                p = _fresh_player()
                p.data['exvius_map'] = {'town': town}
                self._grant(p, '10313500')
                self.assertEqual(jp_compat._sync_story_map_event_switches(p), ['10313002'])
                self.assertTrue(self._on(p, '10313002'))

    def test_17_r07_r08_child_switch_evidence_grants_immediately(self):
        for child in ('10314001', '10314002'):
            with self.subTest(child=child):
                p = _fresh_player()
                self._grant(p, '10313500')
                self._grant(p, child)
                self.assertEqual(jp_compat._sync_story_map_event_switches(p), ['10313002'])
                self.assertTrue(self._on(p, '10313002'))

    def test_18_r09_r10_no_evidence_pending_then_expiry(self):
        p = _fresh_player()
        p.data['progress'].setdefault('cleared_missions', []).append('11710505')
        self._grant(p, '10313500')
        self.assertEqual(jp_compat._sync_story_map_event_switches(p), [])
        self.assertFalse(self._on(p, '10313002'))
        self.assertEqual((self._pending(p).get('10313002') or {}).get('count'), 1)
        self._clock[0] = self._T0 + jp_compat.STORY_MAP_EVENT_PENDING_MIN_AGE
        self.assertEqual(jp_compat._sync_story_map_event_switches(p), ['10313002'])
        self.assertTrue(self._on(p, '10313002'))
        self.assertNotIn('10313002', self._pending(p))

    def test_19_r11_existing_pending_promoted_by_evidence(self):
        p = _fresh_player()
        p.data['progress'].setdefault('cleared_missions', []).append('11710801')
        self._grant(p, '10313500')
        p.data[jp_compat.STORY_MAP_EVENT_PENDING_KEY] = {'10313002': {'count': 1, 'first_seen': self._T0 - 3600, 'last_seen': self._T0 - 3600}}
        self.assertEqual(jp_compat._sync_story_map_event_switches(p), ['10313002'])
        self.assertTrue(self._on(p, '10313002'))
        self.assertNotIn(jp_compat.STORY_MAP_EVENT_PENDING_KEY, p.data)

    def test_20_r12_normal_grant_clears_pending(self):
        p = _fresh_player()
        self._grant(p, '10313500')
        self.assertEqual(jp_compat._sync_story_map_event_switches(p), [])
        self.assertIn('10313002', self._pending(p))
        self._grant(p, '10313002')
        self.assertEqual(jp_compat._sync_story_map_event_switches(p), [])
        self.assertTrue(self._on(p, '10313002'))
        self.assertNotIn(jp_compat.STORY_MAP_EVENT_PENDING_KEY, p.data)

    def test_21_r13_r16_type201_pair_evidence_mission_grants(self):
        self.assertEqual(str(ps.switch_position('20530002')[0]), '201')
        p = _fresh_player()
        p.data['progress'].setdefault('cleared_missions', []).append('11720101')
        self._grant(p, '20530002')
        self.assertEqual(jp_compat._sync_story_map_event_switches(p), ['10313004'])
        self.assertTrue(self._on(p, '10313004'))
        self.assertNotIn('10313004', self._pending(p))

    def test_22_r14_child_switch_evidence_grants_10313004(self):
        p = _fresh_player()
        self._grant(p, '20530002')
        self._grant(p, '10333001')
        self.assertEqual(jp_compat._sync_story_map_event_switches(p), ['10313004'])
        self.assertTrue(self._on(p, '10313004'))

    def test_23_r15_10313004_no_evidence_pending_then_expiry(self):
        p = _fresh_player()
        self._grant(p, '20530002')
        self.assertEqual(jp_compat._sync_story_map_event_switches(p), [])
        self.assertFalse(self._on(p, '10313004'))
        self.assertEqual((self._pending(p).get('10313004') or {}).get('count'), 1)
        self._clock[0] = self._T0 + jp_compat.STORY_MAP_EVENT_PENDING_MIN_AGE
        self.assertEqual(jp_compat._sync_story_map_event_switches(p), ['10313004'])
        self.assertTrue(self._on(p, '10313004'))

    def test_24_r17_frozen_with_evidence_untouched(self):
        p = _fresh_player()
        p.data['progress'].setdefault('cleared_missions', []).append('11710801')
        self._grant(p, '10313500')
        p.mode = 'frozen'
        self.assertEqual(jp_compat._sync_story_map_event_switches(p), [])
        self.assertFalse(self._on(p, '10313002'))
        self.assertNotIn(jp_compat.STORY_MAP_EVENT_PENDING_KEY, p.data)

    def test_25_r18_contamination_falls_back_to_pending(self):
        cases = [
            {'exvius_map': 'broken'},
            {'exvius_map': {'quests': {'104400101': 'broken'}}},
            {'exvius_map': {'town': {'id': '17101'}}},
            {'exvius_map': {'town': ['17101']}},
        ]
        for overlay in cases:
            with self.subTest(overlay=overlay):
                p = _fresh_player()
                p.data.update(overlay)
                self._grant(p, '10313500')
                self.assertEqual(jp_compat._sync_story_map_event_switches(p), [])
                self.assertFalse(self._on(p, '10313002'))
                self.assertEqual((self._pending(p).get('10313002') or {}).get('count'), 1)

    def test_26_r19_count_zero_boundary_expires_same_call(self):
        p = _fresh_player()
        self._grant(p, '10313500')
        p.data[jp_compat.STORY_MAP_EVENT_PENDING_KEY] = {'10313002': {'count': 0, 'first_seen': self._T0 - 90000, 'last_seen': self._T0 - 90000}}
        self.assertEqual(jp_compat._sync_story_map_event_switches(p), ['10313002'])
        self.assertTrue(self._on(p, '10313002'))
        self.assertNotIn('10313002', self._pending(p))

    def test_27_r20_response_paths_do_not_sync_with_evidence(self):
        p = _fresh_player()
        p.data['progress'].setdefault('cleared_missions', []).append('11710801')
        self._grant(p, '10313500')
        ea.HANDLERS['j5JHKq6S']({}, {})
        cs.reply_pipeline({'ExQ7H1ok': []}, reply_id='6n1z4Q9X', plaintext='{}', mid='', spec_key='6n1z4Q9X')
        ea.HANDLERS['j5JHKq6S']({}, {})
        cs.reply_pipeline({'ExQ7H1ok': []}, reply_id='6n1z4Q9X', plaintext='{}', mid='', spec_key='6n1z4Q9X')
        self.assertFalse(self._on(p, '10313002'))
        self.assertNotIn('10313002', self._pending(p))

    def test_28_r21_install_with_evidence_saves_once(self):
        p = _fresh_player()
        p.data['progress'].setdefault('cleared_missions', []).append('11710801')
        self._grant(p, '10313500')
        saves = []
        p.save = lambda path, force=False: saves.append((path, force))

        class _State:
            pass

        class _St:
            STATE_FILE = 'dummy-state.json'

        class _Server:
            pass

        _State.player = p
        _Server.State = _State
        _Server.st = _St()
        jp_compat.install_story_switches(_Server())
        self.assertTrue(self._on(p, '10313002'))
        self.assertEqual(saves, [('dummy-state.json', True)])


class TestStorySubBoundarySwitches(unittest.TestCase):
    def _on(self, p, sid):
        pos = ps.switch_position(sid)
        self.assertIsNotNone(pos, sid)
        return pos[1] in p.switches.get(str(pos[0]), set())

    def _grant(self, p, sid):
        pos = ps.switch_position(sid)
        self.assertIsNotNone(pos, sid)
        p.grant_switch(str(pos[0]), int(pos[1]))

    def _player(self, cleared, granted=()):
        p = _fresh_player()
        p.data['progress']['cleared_missions'] = list(cleared)
        for sid in granted:
            self._grant(p, sid)
        return p

    def test_01_season2_boundary_grant_and_idempotent(self):
        p = self._player(['11810701', '11810702', '11810703'], ['10376001'])
        self.assertEqual(ps.switch_position('10376002'), ('100', 1216))
        self.assertEqual(jp_compat._sync_story_sub_boundary_switches(p), ['10376002'])
        self.assertTrue(self._on(p, '10376002'))
        self.assertTrue(p.dirty)
        p.dirty = False
        self.assertEqual(jp_compat._sync_story_sub_boundary_switches(p), [])
        self.assertFalse(p.dirty)
        jp_compat.backfill_cleared_mission_switches(p)  # settle mission-open grants
        p.dirty = False
        self.assertEqual(jp_compat.backfill_cleared_mission_switches(p), 0)
        self.assertFalse(p.dirty)

    def test_02_no_early_grant_partial_or_missing_req(self):
        p = self._player(['11810701', '11810702'], ['10376001'])
        self.assertEqual(jp_compat._sync_story_sub_boundary_switches(p), [])
        self.assertFalse(self._on(p, '10376002'))
        p2 = self._player(['11810701', '11810702', '11810703'])
        self.assertEqual(jp_compat._sync_story_sub_boundary_switches(p2), [])
        self.assertFalse(self._on(p2, '10376002'))
        p3 = self._player([])
        self.assertEqual(jp_compat._sync_story_sub_boundary_switches(p3), [])
        self.assertFalse(self._on(p3, '10376002'))

    def test_03_season4_part1_boundary(self):
        self.assertEqual(ps.switch_position('11354302'), ('100', 2106))
        p = self._player(['14024201', '14024202', '14024203'], ['11354301'])
        self.assertEqual(jp_compat._sync_story_sub_boundary_switches(p), ['11354302'])
        self.assertTrue(self._on(p, '11354302'))
        p2 = self._player(['14024201', '14024202'], ['11354301'])
        self.assertEqual(jp_compat._sync_story_sub_boundary_switches(p2), [])
        self.assertFalse(self._on(p2, '11354302'))

    def test_04_digest_jump_missions_alone_never_grant(self):
        p = self._player(['13910101', '13970101'], ['11354301', '11378201'])
        self.assertEqual(jp_compat._sync_story_sub_boundary_switches(p), [])
        self.assertFalse(self._on(p, '11354302'))
        self.assertFalse(self._on(p, '11378001'))

    def test_05_no_chain_runaway_to_next_dungeon(self):
        p = self._player(['11810701', '11810702', '11810703'], ['10376001'])
        self.assertEqual(jp_compat._sync_story_sub_boundary_switches(p), ['10376002'])
        self.assertTrue(self._on(p, '10376002'))
        self.assertFalse(self._on(p, '10377400'))
        p2 = self._player(['14024201', '14024202', '14024203'], ['11354301'])
        self.assertEqual(jp_compat._sync_story_sub_boundary_switches(p2), ['11354302'])
        self.assertFalse(self._on(p2, '11378001'))

    def test_06_all_rules_have_switch_positions_and_no_digest_anchors(self):
        rules = jp_compat.STORY_SUB_BOUNDARY_RULES
        self.assertEqual(len(rules), 69)
        by_grant = {}
        for req, grant, missions in rules:
            self.assertIsNotNone(ps.switch_position(req), req)
            self.assertIsNotNone(ps.switch_position(grant), grant)
            self.assertIsInstance(missions, tuple)
            self.assertGreaterEqual(len(missions), 1)
            self.assertTrue(all(isinstance(m, str) and m.isdigit() and len(m) >= 6 for m in missions))
            self.assertTrue(missions)
            self.assertNotIn('13910101', missions)
            self.assertNotIn('13970101', missions)
            by_grant[grant] = (req, tuple(missions))
        self.assertEqual(by_grant['10376002'], ('10376001', ('11810701', '11810702', '11810703')))
        self.assertEqual(by_grant['11354302'], ('11354301', ('14024201', '14024202', '14024203')))
        self.assertEqual(by_grant['11378001'], ('11378201', ('14026601', '14026602')))
        self.assertEqual(ps.switch_position('11378001'), ('100', 2163))

    def test_08_all_69_rules_fire_and_idempotent(self):
        rules = jp_compat.STORY_SUB_BOUNDARY_RULES
        self.assertEqual(len(rules), 69)
        for req, grant, missions in rules:
            self.assertIsInstance(missions, tuple)
            p = self._player(list(missions), [req])
            self.assertEqual(
                jp_compat._sync_story_sub_boundary_switches(p), [grant],
                f'rule {req}->{grant} did not fire')
            self.assertTrue(self._on(p, grant), f'grant {grant} bit not set')
            p.dirty = False
            self.assertEqual(
                jp_compat._sync_story_sub_boundary_switches(p), [],
                f'rule {req}->{grant} not idempotent')
            self.assertFalse(p.dirty)

    def test_09_no_req_mission_requires_own_or_any_grant_switch(self):
        import os
        import re
        master = os.path.join(
            os.path.dirname(os.path.abspath(__file__)),
            'out', 'jp_offline', 'engine', 'static', 'mst_decoded',
            'F_MISSION_MST.ndjson')
        if not os.path.exists(master):
            self.skipTest('F_MISSION_MST.ndjson not present')
        req_switches = {}
        with open(master, encoding='utf-8', errors='replace') as fh:
            for line in fh:
                line = line.strip()
                if not line:
                    continue
                row = json.loads(line)
                req_switches[str(row.get('qo3PECw6'))] = {
                    t for t in re.split(r'[^0-9A-Za-z]+', str(row.get('juA0Z4m7') or '')) if t}
        all_grants = {grant for _req, grant, _ms in jp_compat.STORY_SUB_BOUNDARY_RULES}
        for _req, grant, missions in jp_compat.STORY_SUB_BOUNDARY_RULES:
            self.assertIsInstance(missions, tuple)
            for mid in missions:
                self.assertIn(mid, req_switches, f'req mission {mid} missing from master')
                self.assertNotIn(
                    grant, req_switches[mid],
                    f'mission {mid} requires its own grant switch {grant} (deadlock)')
                self.assertTrue(
                    req_switches[mid].isdisjoint(all_grants),
                    f'mission {mid} requires a boundary grant switch '
                    f'{sorted(req_switches[mid] & all_grants)}')

    def test_07_backfill_and_serve_switches_grant_existing_save(self):
        p = self._player(['11810701', '11810702', '11810703'], ['10376001'])
        p.dirty = False
        self.assertGreaterEqual(jp_compat.backfill_cleared_mission_switches(p), 1)
        self.assertTrue(self._on(p, '10376002'))
        self.assertTrue(p.dirty)
        p.dirty = False
        self.assertEqual(jp_compat.backfill_cleared_mission_switches(p), 0)
        self.assertFalse(p.dirty)
        p2 = self._player(['14024201', '14024202', '14024203'], ['11354301'])
        self.assertIs(p2, fp.State.player)
        self.assertIs(p2, fs.State.player)
        self.assertIs(p2, cs.State.player)
        fp.serve_switches({'8J1R5PXG': []}, 'story-sub-boundary-test')
        self.assertTrue(self._on(p2, '11354302'))
        from ffbe_config import SWITCH_BITS_FIELD, SWITCH_TYPE_FIELD
        out = fp.serve_switches({'8J1R5PXG': []}, '75fYdNxq')
        rows = out.get('8J1R5PXG') or []
        pos100 = ps.switch_position('11354302')
        self.assertIsNotNone(pos100)
        row100 = next(
            (r for r in rows if str(r.get(SWITCH_TYPE_FIELD)) == str(pos100[0])), None)
        self.assertIsNotNone(row100)
        bits_hex = row100[SWITCH_BITS_FIELD]
        idx = int(pos100[1])
        self.assertTrue(
            (int(bits_hex[idx // 4], 16) >> (3 - (idx % 4))) & 1,
            '11354302 bit not set in served 100 container')

    def test_10_type101_req_rule_backfill_single_pass(self):
        p = self._player(
            ['1410801', '1410802', '1410803', '1410804', '1410805', '1410806', '1410807'])
        self.assertEqual(ps.switch_position('10087600'), ('101', 517))
        self.assertEqual(ps.switch_position('10087006'), ('100', 233))
        self.assertFalse(self._on(p, '10087600'))
        self.assertFalse(self._on(p, '10087006'))
        added = jp_compat.backfill_cleared_mission_switches(p)
        self.assertGreaterEqual(added, 2)
        self.assertTrue(self._on(p, '10087600'))
        self.assertTrue(self._on(p, '10087006'))
        self.assertTrue(p.dirty)

    def test_11_same_length_sw100_swap_invalidates_bsig(self):
        p = self._player(['11810701', '11810702', '11810703'], ['11354301'])
        self.assertEqual(ps.switch_position('11354301'), ('100', 2096))
        jp_compat.backfill_cleared_mission_switches(p)
        self.assertFalse(self._on(p, '10376002'))
        p.switches['100'].discard(2096)
        self._grant(p, '10376001')
        self.assertEqual(len(p.switches.get('100') or ()), 1)
        added = jp_compat.backfill_cleared_mission_switches(p)
        self.assertGreaterEqual(added, 1)
        self.assertTrue(self._on(p, '10376002'))

    def test_12_cleared_missions_set_supported(self):
        p = self._player(['11810701', '11810702', '11810703'], ['10376001'])
        p.data['progress']['cleared_missions'] = {
            '11810701', '11810702', '11810703'}
        added = jp_compat.backfill_cleared_mission_switches(p)
        self.assertGreaterEqual(added, 1)
        self.assertTrue(self._on(p, '10376002'))
        self.assertTrue(p.dirty)

    def test_13_frozenset_cleared_and_missing_switches_safe(self):
        p = self._player([], ['10376001'])
        p.data['progress']['cleared_missions'] = frozenset(
            {'11810701', '11810702', '11810703'})
        added = jp_compat.backfill_cleared_mission_switches(p)
        self.assertGreaterEqual(added, 1)
        self.assertTrue(self._on(p, '10376002'))

        p2 = self._player(['11810701', '11810702', '11810703'], ['10376001'])
        p2.data['progress']['switches'] = None
        jp_compat.backfill_cleared_mission_switches(p2)
        self.assertIsInstance(p2.data['progress']['switches'], dict)

        p3 = self._player(['11810701', '11810702', '11810703'], ['10376001'])
        p3.data['progress'].pop('switches', None)
        jp_compat.backfill_cleared_mission_switches(p3)
        self.assertIsInstance(p3.data['progress']['switches'], dict)


class TestStorySubChapter41Chain(unittest.TestCase):
    CH41_RULES = (
        # (missions, mission-clear switch, expected switches granted in one call)
        (('14030401', '14030402', '14030403'), '11416300', ('11416301',)),
        (('14030501', '14030502', '14030503'), '11417300', ('11417301', '11417001')),
        (('14030601', '14030602'), '11418200', ('11418201',)),
        (('14030701', '14030702', '14030703'), '11419300', ('11419301',)),
        (('14030801', '14030802', '14030803'), '11420300', ('11420301',)),
        (('14030901', '14030902', '14030903'), '11421300', ('11421301',)),
        (('14031001', '14031002', '14031003'), '11422300', ('11422301',)),
        (('14031101', '14031102', '14031103'), '11423300', ('11423301',)),
        (('14031201', '14031202'), '11424200', ('11424201', '11425001')),
        (('14031301', '14031302', '14031303'), '11426300', ('11426301',)),
        (('14031401', '14031402', '14031403'), '11427300', ('11427301',)),
        (('14031501',), '11428100', ('11428101',)),
        (('14031601', '14031602', '14031603'), '11429300', ('11429301',)),
        (('14031701', '14031702', '14031703'), '11430300', ('11430301',)),
        (('14031801',), '11431100', ('11431101',)),
        (('14031901', '14031902', '14031903'), '11432300', ('11432301', '11433001')),
    )

    def _on(self, p, sid):
        pos = ps.switch_position(sid)
        self.assertIsNotNone(pos, sid)
        return pos[1] in p.switches.get(str(pos[0]), set())

    def _grant(self, p, sid):
        pos = ps.switch_position(sid)
        self.assertIsNotNone(pos, sid)
        p.grant_switch(str(pos[0]), int(pos[1]))

    def _player(self, cleared, granted=()):
        p = _fresh_player()
        p.data['progress']['cleared_missions'] = list(cleared)
        for sid in granted:
            self._grant(p, sid)
        return p

    def test_01_stuck_140312_save_unblocks_in_one_call(self):
        p = self._player(['14031201', '14031202'], ['11424200'])
        self.assertFalse(self._on(p, '11424201'))
        self.assertFalse(self._on(p, '11425001'))
        self.assertEqual(
            jp_compat._sync_story_sub_boundary_switches(p),
            ['11424201', '11425001'])
        self.assertTrue(self._on(p, '11424201'))
        self.assertTrue(self._on(p, '11425001'))
        self.assertTrue(p.dirty)
        p.dirty = False
        self.assertEqual(jp_compat._sync_story_sub_boundary_switches(p), [])
        self.assertFalse(p.dirty)
        self.assertFalse(self._on(p, '11418201'))
        self.assertFalse(self._on(p, '11426301'))

    def test_02_backfill_unblocks_140312_even_without_clear_switch(self):
        p = _fresh_player()
        p.data['progress']['cleared_missions'] = ['14031201', '14031202']
        self.assertFalse(self._on(p, '11424200'))
        added = jp_compat.backfill_cleared_mission_switches(p)
        self.assertGreaterEqual(added, 4)
        self.assertTrue(self._on(p, '11424200'))
        self.assertTrue(self._on(p, '11424201'))
        self.assertTrue(self._on(p, '11425001'))
        self.assertTrue(p.dirty)
        self.assertEqual(jp_compat.backfill_cleared_mission_switches(p), 0)

    def test_03_140305_entrance_and_next_dungeon_chain(self):
        p = self._player(('14030401', '14030402', '14030403'), ['11416300'])
        self.assertEqual(jp_compat._sync_story_sub_boundary_switches(p), ['11416301'])
        self.assertTrue(self._on(p, '11416301'))
        p2 = self._player(('14030501', '14030502', '14030503'), ['11417300'])
        self.assertEqual(
            jp_compat._sync_story_sub_boundary_switches(p2),
            ['11417301', '11417001'])
        self.assertTrue(self._on(p2, '11417301'))
        self.assertTrue(self._on(p2, '11417001'))
        self.assertFalse(self._on(p2, '11418201'))

    def test_04_140319_to_next_chapter_chain(self):
        p = self._player(('14031901', '14031902', '14031903'), ['11432300'])
        self.assertEqual(
            jp_compat._sync_story_sub_boundary_switches(p),
            ['11432301', '11433001'])
        self.assertTrue(self._on(p, '11432301'))
        self.assertTrue(self._on(p, '11433001'))
        self.assertFalse(self._on(p, '11418201'))

    def test_05_all_16_transitions_fire_and_idempotent(self):
        self.assertEqual(len(jp_compat.STORY_SUB_CUTSCENE_RULES), 16)
        for missions, req, expected in self.CH41_RULES:
            p = self._player(missions, [req])
            self.assertEqual(
                jp_compat._sync_story_sub_boundary_switches(p), list(expected),
                f'{req} chain did not fire for {missions}')
            for sid in expected:
                self.assertTrue(self._on(p, sid), f'{sid} not set')
            p.dirty = False
            self.assertEqual(
                jp_compat._sync_story_sub_boundary_switches(p), [],
                f'{req} chain not idempotent')
            self.assertFalse(p.dirty)

    def test_06_no_early_grant_partial_missions_or_req_off(self):
        for missions, req, expected in self.CH41_RULES:
            for drop in range(len(missions)):
                partial = tuple(m for i, m in enumerate(missions) if i != drop)
                p = self._player(partial, [req])
                self.assertEqual(
                    jp_compat._sync_story_sub_boundary_switches(p), [],
                    f'partial {partial} granted for {req}')
                for sid in expected:
                    self.assertFalse(self._on(p, sid))
            p2 = self._player(missions)
            self.assertEqual(
                jp_compat._sync_story_sub_boundary_switches(p2), [],
                f'missing req {req} granted')
            for sid in expected:
                self.assertFalse(self._on(p2, sid))

    def test_07_ch41_rules_match_master_mst_and_no_deadlock(self):
        master = os.path.join(
            os.path.dirname(os.path.abspath(__file__)),
            'out', 'jp_offline', 'engine', 'static', 'mst_decoded')
        mission_path = os.path.join(master, 'F_MISSION_MST.ndjson')
        dungeon_path = os.path.join(master, 'F_DUNGEON_MST.ndjson')
        if not (os.path.exists(mission_path) and os.path.exists(dungeon_path)):
            self.skipTest('master ndjson not present')
        all_grants = {g for _r, g, _m in (
            jp_compat.STORY_SUB_CUTSCENE_RULES + jp_compat.STORY_SUB_BOUNDARY_RULES)}
        rule_reqs = {r for r, _g, _m in jp_compat.STORY_SUB_BOUNDARY_RULES}
        entry_switches = set()
        with open(dungeon_path, encoding='utf-8', errors='replace') as fh:
            for line in fh:
                line = line.strip()
                if not line:
                    continue
                row = json.loads(line)
                entry = str(row.get('juA0Z4m7') or '')
                if entry and entry != '0':
                    entry_switches.add(entry)
        missions = {}
        with open(mission_path, encoding='utf-8', errors='replace') as fh:
            for line in fh:
                line = line.strip()
                if not line:
                    continue
                row = json.loads(line)
                missions[str(row.get('qo3PECw6'))] = {
                    'dungeon': str(row.get('U9iHsau3') or ''),
                    'pre': str(row.get('juA0Z4m7') or ''),
                    'clear': str(row.get('dIPkNn61') or ''),
                }
        for req, grant, req_missions in jp_compat.STORY_SUB_CUTSCENE_RULES:
            self.assertIsNotNone(ps.switch_position(req), req)
            self.assertIsNotNone(ps.switch_position(grant), grant)
            self.assertNotIn(grant, all_grants - {grant})
            self.assertTrue(
                grant in entry_switches or grant in rule_reqs,
                f'grant {grant} neither next entry nor chain req')
            dungeons = set()
            for mid in req_missions:
                self.assertIn(mid, missions)
                for token in missions[mid]['pre'].split(','):
                    self.assertNotIn(
                        token.strip(), all_grants,
                        f'mission {mid} requires boundary grant {token}')
                dungeons.add(missions[mid]['dungeon'])
            self.assertEqual(len(dungeons), 1, f'{req_missions} not same dungeon')
            self.assertIn(
                req, {missions[m]['clear'] for m in req_missions},
                f'{req} is not a clear switch of its missions')
            self.assertEqual(
                missions[req_missions[-1]]['clear'], req,
                f'{req} is not the last mission clear switch')

    def test_08_backfill_cleared_missions_only_unblocks_140312_chain(self):
        p = _fresh_player()
        p.data['progress']['cleared_missions'] = [
            '14031201', '14031202']
        added = jp_compat.backfill_cleared_mission_switches(p)
        self.assertGreaterEqual(added, 4)
        self.assertTrue(self._on(p, '11424201'))
        self.assertTrue(self._on(p, '11425001'))
        p.dirty = False
        self.assertEqual(jp_compat.backfill_cleared_mission_switches(p), 0)
        self.assertFalse(p.dirty)


class TestPushedMissionEndSwitchGate(unittest.TestCase):
    def _on(self, p, sid):
        pos = ps.switch_position(sid)
        self.assertIsNotNone(pos, sid)
        return pos[1] in p.switches.get(str(pos[0]), set())

    def _attempt(self, p, mid, status='completed', cleared=True, rewards=True):
        att = {'mid': mid, 'status': status}
        if cleared is not None:
            att['cleared'] = cleared
        if rewards is not None:
            att['normal_rewards_recorded'] = rewards
        p.data['exvius_repeat'] = {'attempt': att}
        return att

    def _req(self, mid, switches, extra=None):
        payload = {'jQsE54Iz': [{'qo3PECw6': mid, 'dIPkNn61': switches}]}
        if extra:
            payload.update(extra)
        return json.dumps(payload)

    def _call(self, plaintext):
        buf = io.StringIO()
        with contextlib.redirect_stdout(buf):
            fb.record_pushed_switches(plaintext)
        return buf.getvalue()

    def test_01_p01_s2_battle_attempt_exit_row_recorded(self):
        p = _fresh_player()
        self._attempt(p, '11710505', status='completed', cleared=True, rewards=True)
        self._call(self._req('11710506', '10313002'))
        self.assertTrue(self._on(p, '10313002'))

    def test_02_p02_s3_pending_attempt_zero_wave_row_recorded(self):
        p = _fresh_player()
        self._attempt(p, '11710506', status='pending', cleared=None, rewards=None)
        self._call(self._req('11710506', '10313002'))
        self.assertTrue(self._on(p, '10313002'))

    def test_03_p03_s4_original_path_still_recorded_once(self):
        p = _fresh_player()
        self._attempt(p, '11710505', status='completed', cleared=True, rewards=True)
        out = self._call(self._req('11710505', '10313002'))
        self.assertTrue(self._on(p, '10313002'))
        self.assertEqual(out.count('client granted 10313002'), 1)

    def test_04_p04_s1_completed_zero_wave_row_recorded(self):
        p = _fresh_player()
        self._attempt(p, '11710506', status='completed', cleared=True, rewards=True)
        self._call(self._req('11710506', '10313002'))
        self.assertTrue(self._on(p, '10313002'))

    def test_05_p05_defeat_veto_blocks_supplement(self):
        p = _fresh_player()
        self._attempt(p, '11710505', status='completed', cleared=False, rewards=None)
        out = self._call(self._req('11710505', '10313002', {'2urzfX6d': [{'69ieJGhD': ''}]}))
        self.assertFalse(self._on(p, '10313002'))
        self.assertIn('dropped:', out)
        self.assertIn('ctx_cleared=False', out)
        self.assertEqual(out.count('dropped:'), 1)

    def test_06_p06_defeat_veto_beats_clear_history(self):
        p = _fresh_player()
        p.data['progress'].setdefault('cleared_missions', []).append('11710505')
        self._attempt(p, '11710505', status='completed', cleared=False, rewards=None)
        out = self._call(self._req('11710505', '10313002', {'2urzfX6d': [{'69ieJGhD': ''}]}))
        self.assertFalse(self._on(p, '10313002'))
        self.assertIn('dropped:', out)

    def test_07_p07_abandon_pending_battle_row_dropped(self):
        p = _fresh_player()
        self._attempt(p, '11710505', status='pending', cleared=None, rewards=None)
        out = self._call(self._req('11710505', '10313002'))
        self.assertFalse(self._on(p, '10313002'))
        self.assertEqual(out.count('dropped:'), 1)
        self.assertIn('qo3PECw6=11710505', out)

    def test_08_p08_integer_attempt_mid_normalized(self):
        p = _fresh_player()
        self._attempt(p, 11710505, status='completed', cleared=True, rewards=False)
        self._call(self._req('11710505', '10313002'))
        self.assertTrue(self._on(p, '10313002'))

    def test_09_p09_chest_switch_excluded_other_recorded(self):
        import exvius_field_treasures as eft
        chest_sid = str(list(eft.catalogue().values())[0]['switch'])
        self.assertNotEqual(chest_sid, '10313002')
        p = _fresh_player()
        self._attempt(p, '11710506', status='pending', cleared=None, rewards=None)
        self._call(self._req('11710506', chest_sid + ',10313002'))
        self.assertFalse(self._on(p, chest_sid))
        self.assertTrue(self._on(p, '10313002'))

    def test_10_p10_unregistered_switch_warns_without_exception(self):
        p = _fresh_player()
        self._attempt(p, '11710506', status='pending', cleared=None, rewards=None)
        out = self._call(self._req('11710506', '99999999,10313002'))
        self.assertTrue(self._on(p, '10313002'))
        self.assertIn('has no F_SWITCH_MST row', out)

    def test_11_p11_update_switch_info_unconditional_path_kept(self):
        p = _fresh_player()
        self._attempt(p, '11710505', status='pending', cleared=None, rewards=None)
        self._call(json.dumps({'0jqUZuT1': [{'dIPkNn61': '10313002'}]}))
        self.assertTrue(self._on(p, '10313002'))

    def test_12_p12_town_update_unconditional_path_kept(self):
        p = _fresh_player()
        self._attempt(p, '11710505', status='pending', cleared=None, rewards=None)
        self._call(json.dumps({'JcxS6A8N': [{'dIPkNn61': '10313002'}]}))
        self.assertTrue(self._on(p, '10313002'))

    def test_13_p13_frozen_player_records_nothing(self):
        p = _fresh_player(mode='frozen')
        self._attempt(p, '11710506', status='pending', cleared=None, rewards=None)
        self._call(self._req('11710506', '10313002'))
        self.assertFalse(self._on(p, '10313002'))

    def test_14_p14_non_dict_attempt_contamination_absorbed(self):
        p = _fresh_player()
        p.data['exvius_repeat'] = 'broken'
        self._call(self._req('11710506', '10313002'))
        self.assertTrue(self._on(p, '10313002'))

    def test_15_p15_empty_switch_field_no_record_no_drop_log(self):
        p = _fresh_player()
        self._attempt(p, '11710506', status='pending', cleared=None, rewards=None)
        out = self._call(self._req('11710506', ' , '))
        self.assertFalse(self._on(p, '10313002'))
        self.assertNotIn('dropped:', out)

    def test_16_p16_install_is_idempotent_and_binds_both_modules(self):
        import ffbe_pipeline as fpl
        jp_compat.install_pushed_switch_fix()
        jp_compat.install_pushed_switch_fix()
        self.assertIs(fb.record_pushed_switches, fpl.record_pushed_switches)
        self.assertTrue(getattr(fb.record_pushed_switches, '_jp_pushed_switch_wrapped', False))
        p = _fresh_player()
        self._attempt(p, '11710506', status='pending', cleared=None, rewards=None)
        out = self._call(self._req('11710506', '10313002'))
        self.assertTrue(self._on(p, '10313002'))
        self.assertEqual(out.count('client granted 10313002'), 1)

    def test_17_p17_pipeline_grant_then_record_flow(self):
        import ffbe_pipeline as fpl
        self.assertIs(fb.record_pushed_switches, fpl.record_pushed_switches)
        p = _fresh_player()
        p.data['exvius_repeat'] = {'attempt': {'mid': '11710505', 'status': 'pending'}}
        payload = json.loads(_clear_req('11710505', cleared=True))
        payload['jQsE54Iz'][0]['dIPkNn61'] = '10313002'
        spec = {'09HRWXDf': [{'Wdi3MAs2': '0', 'S4U09svH': '0'}]}
        buf = io.StringIO()
        with contextlib.redirect_stdout(buf):
            cs.reply_pipeline(spec, reply_id='6n1z4Q9X', plaintext=json.dumps(payload), mid='11710505', spec_key='6n1z4Q9X')
        self.assertTrue(self._on(p, '10313002'))

    def test_18_l3_catalogue_failure_aborts_supplement_without_exception(self):
        import exvius_field_treasures as eft
        original = eft.catalogue

        def broken():
            raise RuntimeError('catalogue unavailable')

        p = _fresh_player()
        self._attempt(p, '11710506', status='pending', cleared=None, rewards=None)
        eft.catalogue = broken
        try:
            out = self._call(self._req('11710506', '10313002'))
        finally:
            eft.catalogue = original
        self.assertFalse(self._on(p, '10313002'))
        self.assertIn('supplement aborted', out)

    def test_19_l3_dropped_switch_log_truncates_at_eight(self):
        p = _fresh_player()
        self._attempt(p, '11710505', status='pending', cleared=None, rewards=None)
        switches = ','.join('900000%02d' % i for i in range(1, 11))
        out = self._call(self._req('11710505', switches))
        self.assertIn('90000001', out)
        self.assertIn('(+2 more)', out)
        self.assertNotIn('90000010', out)
        self.assertEqual(out.count('dropped:'), 1)

    def test_20_l3_waves_none_battle_row_dropped(self):
        original = fb.mission_wave_count
        p = _fresh_player()
        self._attempt(p, '11710505', status='pending', cleared=None, rewards=None)
        fb.mission_wave_count = lambda mid: None
        try:
            out = self._call(self._req('11710505', '10313002'))
        finally:
            fb.mission_wave_count = original
        self.assertFalse(self._on(p, '10313002'))
        self.assertIn('waves=None', out)
        self.assertIn('dropped:', out)


class TestB2MaduinMoveMissionResourceLoad(unittest.TestCase):

    def test_01_resource_bundle_registered_for_9180101(self):
        spec = cs.State.replies.get('jnw49dUq@9180101')
        self.assertIsInstance(spec, dict)
        rows = spec.get('1IfDqR4n') or []
        self.assertEqual(len(rows), 1)
        self.assertEqual(str(rows[0].get('qo3PECw6')), '9180101')
        self.assertIn('LhVz6aD2', spec)

    def test_02_pipeline_serves_resource_load_for_9180101(self):
        _fresh_player()
        spec = cs.State.replies['jnw49dUq@9180101']
        req = json.dumps({'1zTjkp5B': [{'6uIYE15X': '9180101'}]})
        out = cs.reply_pipeline(spec, reply_id='jnw49dUq', plaintext=req, mid='9180101', spec_key='jnw49dUq@9180101')
        self.assertIsInstance(out, dict)
        rows = out.get('1IfDqR4n') or []
        self.assertTrue(rows)
        self.assertTrue(any(str(r.get('qo3PECw6')) == '9180101' for r in rows if isinstance(r, dict)))


class TestRankSwitches(unittest.TestCase):
    def _spec(self):
        return {'8J1R5PXG': [{'5opcUT9t': '101', 'juA0Z4m7': '0' * 30}]}

    def _bit_on(self, out, stype, index):
        for rows in out.values():
            if not isinstance(rows, list):
                continue
            for row in rows:
                if isinstance(row, dict) and str(row.get('5opcUT9t')) == str(stype):
                    container = str(row.get('juA0Z4m7') or '')
                    k, rem = divmod(index, 4)
                    if k >= len(container):
                        return False
                    return bool(int(container[k], 16) & (8 >> rem))
        return False

    def _on(self, p, sid):
        pos = ps.switch_position(sid)
        self.assertIsNotNone(pos, sid)
        return pos[1] in p.switches.get(str(pos[0]), set())

    def _ranked(self, level, mode='live'):
        p = _fresh_player(mode=mode)
        rank = p.data.get('rank')
        if not isinstance(rank, dict):
            p.data['rank'] = {'level': level}
        else:
            rank['level'] = level
        return p

    def test_01_rank107_empty_and_not_served(self):
        self.assertEqual(jp_compat.RANK_SWITCHES, (('10333000', 108),))
        self.assertEqual(ps.switch_position('10333000'), ('101', 2817))
        p = self._ranked(107)
        self.assertEqual(jp_compat._rank_switch_bits(p), {})
        out = fp.serve_switches(self._spec())
        self.assertIsInstance(out, dict)
        self.assertFalse(self._bit_on(out, '101', 2817))
        self.assertFalse(self._on(p, '10333000'))

    def test_02_rank108_bits_and_served(self):
        p = self._ranked(108)
        self.assertEqual(jp_compat._rank_switch_bits(p), {'101': {2817}})
        out = fp.serve_switches(self._spec())
        self.assertIsInstance(out, dict)
        self.assertTrue(self._bit_on(out, '101', 2817))
        self.assertTrue(self._on(p, '10333000'))

    def test_03_rank110_volatile_not_persisted(self):
        p = self._ranked(110)
        self.assertEqual(jp_compat._rank_switch_bits(p), {'101': {2817}})
        out = fp.serve_switches(self._spec())
        self.assertTrue(self._bit_on(out, '101', 2817))
        self.assertTrue(self._on(p, '10333000'))
        self.assertIn(('101', 2817), p._volatile_switches)
        persisted = p._persist_view()
        persisted_switches = persisted.get('progress', {}).get('switches', {})
        self.assertNotIn(2817, persisted_switches.get('101') or set())

    def test_04_abnormal_rank_and_frozen_safe(self):
        self.assertEqual(jp_compat._rank_switch_bits(None), {})

        def missing(p):
            del p.data['rank']

        def none_rank(p):
            p.data['rank'] = None

        def str_rank(p):
            p.data['rank'] = '108'

        def int_rank(p):
            p.data['rank'] = 108

        def no_level(p):
            p.data['rank'] = {'exp': 0}

        def none_level(p):
            p.data['rank']['level'] = None

        def abc_level(p):
            p.data['rank']['level'] = 'abc'

        def true_level(p):
            p.data['rank']['level'] = True

        def false_level(p):
            p.data['rank']['level'] = False

        def negative_level(p):
            p.data['rank']['level'] = -3

        def broken_data(p):
            p.data = 'broken'

        cases = [
            missing, none_rank, str_rank, int_rank, no_level, none_level,
            abc_level, true_level, false_level, negative_level, broken_data,
        ]
        for mutate in cases:
            with self.subTest(case=mutate.__name__):
                p = self._ranked(108)
                mutate(p)
                self.assertEqual(jp_compat._rank_switch_bits(p), {})

        frozen = self._ranked(108, mode='frozen')
        self.assertEqual(jp_compat._rank_switch_bits(frozen), {})
        out = fp.serve_switches(self._spec())
        self.assertIsInstance(out, dict)
        self.assertFalse(self._bit_on(out, '101', 2817))
        self.assertFalse(self._on(frozen, '10333000'))

    def test_05_switch_position_failure_safe(self):
        original = ps.switch_position

        def broken(_sid):
            raise RuntimeError('switch table unavailable')

        p = self._ranked(108)
        ps.switch_position = broken
        try:
            self.assertEqual(jp_compat._rank_switch_bits(p), {})
        finally:
            ps.switch_position = original

        ps.switch_position = lambda _sid: None
        try:
            self.assertEqual(jp_compat._rank_switch_bits(p), {})
        finally:
            ps.switch_position = original

        def selective(sid):
            if str(sid) == '10333000':
                raise RuntimeError('switch table unavailable')
            return original(sid)

        p2 = self._ranked(108)
        ps.switch_position = selective
        try:
            out = fp.serve_switches(self._spec())
        finally:
            ps.switch_position = original
        self.assertIsInstance(out, dict)
        self.assertFalse(self._bit_on(out, '101', 2817))

    def test_06_add_volatile_failure_does_not_break_response(self):
        p = self._ranked(108)

        def fail_volatile(_bits):
            raise RuntimeError('volatile injection unavailable')

        p.add_volatile_switches = fail_volatile
        buf = io.StringIO()
        with contextlib.redirect_stdout(buf):
            out = fp.serve_switches(self._spec())
        self.assertIsInstance(out, dict)
        self.assertFalse(self._on(p, '10333000'))

    def test_07_install_story_switches_both_paths_and_locked_guard(self):
        import ffbe_pipeline as fpl

        self.assertNotIn('10333000', set(jp_compat.STORY_LOCKED))
        locked_pos = ps.switch_position('10005001')
        self.assertIsNotNone(locked_pos)
        self.assertNotEqual(locked_pos, ('101', 2817))

        saved_fp = fp.serve_switches
        saved_pl = fpl.serve_switches
        try:
            p_fp = self._ranked(108)
            saves = []
            p_fp.save = lambda path, force=False: saves.append((path, force))

            class _State:
                pass

            class _St:
                STATE_FILE = 'dummy-state.json'

            class _Server:
                pass

            _State.player = p_fp
            _Server.State = _State
            _Server.st = _St()
            jp_compat.install_story_switches(_Server())
            self.assertIs(fp.serve_switches, fpl.serve_switches)
            out_fp = fp.serve_switches(self._spec())
            self.assertTrue(self._bit_on(out_fp, '101', 2817))
            self.assertTrue(self._on(p_fp, '10333000'))
            self.assertFalse(self._on(p_fp, '10005001'))

            p_pl = self._ranked(108)
            out_pl = fpl.serve_switches(self._spec())
            self.assertTrue(self._bit_on(out_pl, '101', 2817))
            self.assertTrue(self._on(p_pl, '10333000'))
            self.assertFalse(self._on(p_pl, '10005001'))
        finally:
            fp.serve_switches = saved_fp
            fpl.serve_switches = saved_pl


class TestDarkVisionsExchangeHybrid(unittest.TestCase):
    DM_CURRENCY = '235018200'
    ANCHOR = '900225'
    PLACEHOLDERS = frozenset((
        '900179', '900180', '900191', '900192', '900193', '900194', '900195', '900196',
        '900198', '900200', '900203', '900205', '900207', '900209', '900211', '900213',
        '900224'))
    COMPLETED = frozenset((
        '900157', '900164', '900169', '900170', '900177', '900178', '900190', '900197',
        '900199', '900201', '900204', '900206', '900208', '900210', '900212', '900214',
        '900225', '900237'))
    GUARDS = frozenset(('900122', '900104', '900113', '900160'))

    def setUp(self):
        import exvius_actions_shops as sh
        self.sh = sh

    def _schedules(self):
        _fresh_player()
        return self.sh.variable_store_check({}, {})['3VS1Bhmf']

    def _archived(self):
        _fresh_player()
        return [dict(r) for r in self.sh.archived_store_schedules()]

    def _merchants(self):
        found = {r['za2xsDj5']: r['suR36Jpm'].split(':', 1)[1] for r in self._archived()}
        fixed = next(r for r in self._schedules() if r['Z20mNDvL'] == '900122')
        found[fixed['za2xsDj5']] = fixed['suR36Jpm'].split(':', 1)[1]
        return found

    def _wrapped_ids(self, sid):
        return [str(r.get('6uIYE15X')) for r in self.sh._rows('F_STORE_ITEM_MST')
                if str(r.get('Z20mNDvL')) == sid and str(r.get('YWF08vZS')) == '50']

    def _native_ids(self, sid):
        orig = getattr(self.sh._rows, '_jp_dm_orig_rows', self.sh._rows)
        return [str(r.get('6uIYE15X')) for r in orig('F_STORE_ITEM_MST')
                if str(r.get('Z20mNDvL')) == sid and str(r.get('YWF08vZS')) == '50']

    def _medals(self):
        return self.sh._table('F_MEDAL_EXCHANGE_MST', 'S21FT3L8')

    def _is_mode1_dm(self, pid):
        row = self._medals().get(pid) or {}
        return (str(row.get('ak2dhKm3')) == self.DM_CURRENCY
                and str(row.get('kR4n5DxP')) == '1'
                and str(row.get('x0NDnEC9')) == '1')

    def _pick_native(self, sid, skip=()):
        for pid in self._native_ids(sid):
            if pid not in skip and self._is_mode1_dm(pid):
                return pid
        self.fail('no mode1 dark matter product in ' + sid)

    def _buy(self, p, store, pid):
        return self.sh.medal_exchange(
            {}, {'2d6RAkvh': [{'Z20mNDvL': store, 'L2gHC5ta': pid + ':1'}]})

    def _counts(self, p):
        return (p.data.get('exvius_medal_exchange') or {}).get('counts') or {}

    def _reward_owned(self, p, pid):
        kind, rid = str(self._medals()[pid].get('7iJpH5zZ') or '').split(':')[:2]
        if kind == '21':
            equipment = (p.data.get('inventory') or {}).get('equipment') or []
            return any(str(e.get('item_id')) == rid for e in equipment)
        if kind == '60':
            books = (p.data.get('exvius_craft') or {}).get('books') or {}
            return bool(books.get(rid))
        if kind == '10':
            return any(str(u.get('master_id')) == rid for u in p.data.get('roster') or [])
        return p.item_count(int(kind), int(rid)) > 0

    def _price(self, pid):
        return int(self._medals()[pid]['Qy5EvcK1'])

    def test_01_merchants_snapshot_no_regression(self):
        self.assertTrue(getattr(self.sh._rows, '_jp_dm_union', False))
        merchants = self._merchants()
        self.assertEqual(len(merchants), 136)
        dm = {sid for sid, curr in merchants.items() if curr == self.DM_CURRENCY}
        self.assertEqual(dm, set(self.COMPLETED))
        for sid in sorted(self.PLACEHOLDERS | self.GUARDS):
            self.assertNotIn(sid, merchants)
        self.assertEqual(self._archived(), self._archived())
        archived_bases = {r['Z20mNDvL'] for r in self._archived()}
        self.assertTrue(archived_bases.isdisjoint(self.PLACEHOLDERS))

    PLACEHOLDER_MAP = {
        '900191': '900164',
        '900192': '900169',
        '900193': '900170',
        '900194': '900177',
        '900195': '900178',
        '900196': '900197',
        '900198': '900199',
        '900200': '900201',
        '900203': '900204',
        '900205': '900206',
        '900207': '900208',
        '900209': '900210',
        '900211': '900212',
        '900213': '900214',
        '900179': '900225',
        '900180': '900225',
        '900224': '900225',
    }
    KING_MOG_BASES = ('900104', '900113', '900160')

    def test_02_schedule_placeholder_anchor_rows(self):
        rows = self._schedules()
        bases = [r['Z20mNDvL'] for r in rows]
        self.assertEqual(len(rows), 156)
        self.assertEqual(len(set(bases)), len(bases))
        dm_rows = [r for r in rows if r['Z20mNDvL'] in self.PLACEHOLDERS]
        self.assertEqual(len(dm_rows), 17)
        for row in dm_rows:
            self.assertEqual(row['za2xsDj5'], self.PLACEHOLDER_MAP[row['Z20mNDvL']])
            self.assertEqual(row['suR36Jpm'], '20:' + self.DM_CURRENCY)
            self.assertEqual(row['w7VR6ypY'], '0')
        fixed = next(r for r in rows if r['Z20mNDvL'] == '900122')
        self.assertEqual(fixed['za2xsDj5'], '900105')
        for sid in self.KING_MOG_BASES:
            km_row = next(r for r in rows if r['Z20mNDvL'] == sid)
            self.assertEqual(km_row['za2xsDj5'], '900231')
            self.assertEqual(km_row['suR36Jpm'], '20:235055400')

    def test_03_server_union_all_dark_matter_stores(self):
        universe = sorted(self.COMPLETED | self.PLACEHOLDERS, key=int)
        self.assertEqual(len(universe), 35)
        expected = None
        for sid in universe:
            ids = self._wrapped_ids(sid)
            self.assertEqual(len(ids), 216, sid)
            self.assertEqual(len(set(ids)), 216, sid)
            if expected is None:
                expected = set(ids)
            self.assertEqual(set(ids), expected, sid)
        self.assertEqual(set(self._wrapped_ids('900186')), set(self._native_ids('900186')))
        self.assertEqual(len(self._wrapped_ids('900186')), 55)
        self.assertEqual(set(self._wrapped_ids('900105')), set(self._native_ids('900105')))
        self.assertEqual(len(self._wrapped_ids('900105')), 15)
        for sid in sorted(self.GUARDS):
            self.assertEqual(self._wrapped_ids(sid), [], sid)

    def test_04_anchor_purchase_cross_season_mode1(self):
        p = _fresh_player()
        anchor_pid = self._pick_native(self.ANCHOR)
        other_pid = self._pick_native('900157', skip={anchor_pid})
        self.assertNotEqual(anchor_pid, other_pid)
        self.assertTrue(self._is_mode1_dm(anchor_pid))
        self.assertTrue(self._is_mode1_dm(other_pid))
        total = self._price(anchor_pid) + self._price(other_pid)
        p.grant_item(20, int(self.DM_CURRENCY), total)
        self._buy(p, self.ANCHOR, anchor_pid)
        self._buy(p, self.ANCHOR, other_pid)
        self.assertEqual(self._counts(p).get(anchor_pid), 1)
        self.assertEqual(self._counts(p).get(other_pid), 1)
        self.assertEqual(p.item_count(20, int(self.DM_CURRENCY)), 0)
        self.assertTrue(self._reward_owned(p, anchor_pid))
        self.assertTrue(self._reward_owned(p, other_pid))

    def test_05_placeholder_base_purchase_mode1(self):
        p = _fresh_player()
        pid = self._pick_native('900164')
        self.assertTrue(self._is_mode1_dm(pid))
        self.assertIn(pid, self._wrapped_ids('900179'))
        p.grant_item(20, int(self.DM_CURRENCY), self._price(pid))
        self._buy(p, '900179', pid)
        self.assertEqual(self._counts(p).get(pid), 1)
        self.assertEqual(p.item_count(20, int(self.DM_CURRENCY)), 0)
        self.assertTrue(self._reward_owned(p, pid))

    def test_06_limit_global_and_insufficient_funds_mode1(self):
        p = _fresh_player()
        pid = self._pick_native('900157')
        self.assertTrue(self._is_mode1_dm(pid))
        price = self._price(pid)
        p.grant_item(20, int(self.DM_CURRENCY), price * 2)
        self._buy(p, self.ANCHOR, pid)
        self.assertEqual(self._counts(p).get(pid), 1)
        self._buy(p, '900180', pid)
        self.assertEqual(self._counts(p).get(pid), 1)
        self.assertEqual(p.item_count(20, int(self.DM_CURRENCY)), price)
        broke = _fresh_player()
        pid2 = self._pick_native('900164', skip={pid})
        self.assertTrue(self._is_mode1_dm(pid2))
        self._buy(broke, self.ANCHOR, pid2)
        self.assertNotIn(pid2, self._counts(broke))
        self.assertEqual(broke.item_count(20, int(self.DM_CURRENCY)), 0)
        self.assertFalse(self._reward_owned(broke, pid2))

    def test_07_minister_aurora_no_regression(self):
        rows = self._schedules()
        fixed = next(r for r in rows if r['Z20mNDvL'] == '900122')
        self.assertEqual(fixed['za2xsDj5'], '900105')
        self.assertEqual(fixed['suR36Jpm'], '20:106300100')
        p = _fresh_player()
        pid = self._native_ids('900105')[0]
        row = self._medals()[pid]
        self.assertEqual(str(row.get('ak2dhKm3')), '106300100')
        p.grant_item(20, 106300100, self._price(pid))
        self._buy(p, '900105', pid)
        self.assertEqual(self._counts(p).get(pid), 1)
        self.assertEqual(p.item_count(20, 106300100), 0)

    def test_08_ff15_900186_no_regression_and_wrong_merchant(self):
        rows = self._schedules()
        own = next(r for r in rows if r['Z20mNDvL'] == '900186')
        self.assertEqual(own['za2xsDj5'], '900186')
        self.assertEqual(own['suR36Jpm'], '20:106312900')
        p = _fresh_player()
        pid = self._native_ids('900186')[0]
        row = self._medals()[pid]
        self.assertEqual(str(row.get('ak2dhKm3')), '106312900')
        price = self._price(pid)
        dm_pid = self._pick_native('900157')
        dm_price = self._price(dm_pid)
        p.grant_item(20, 106312900, price)
        p.grant_item(20, int(self.DM_CURRENCY), dm_price)
        self._buy(p, '900186', dm_pid)
        self.assertNotIn(dm_pid, self._counts(p))
        self.assertEqual(p.item_count(20, int(self.DM_CURRENCY)), dm_price)
        self._buy(p, '900186', pid)
        self.assertEqual(self._counts(p).get(pid), 1)
        self.assertEqual(p.item_count(20, 106312900), 0)

    def test_09_area_policy_unchanged(self):
        _fresh_player()
        generic = jp_compat._jp_generic_parade_area_set()
        self.assertEqual(len(generic), 62)
        self.assertTrue({'2512', '2008'} <= set(generic))
        effective = set(generic) - {'2512', '2008'}
        self.assertEqual(len(effective), 60)
        areas = set(jp_compat._jp_event_policy(None)['areas'])
        for sid in ('2512', '2008', '4000'):
            self.assertIn(sid, areas)
        self.assertTrue(effective.isdisjoint(areas))

    def test_10_king_mog_vw_dynamic_routing_and_fallbacks(self):
        # 1) Parade area 977 -> 900231 (20:235055400)
        p = _fresh_player()
        p.data['exvius_parade'] = {'area': '977'}
        rows = self.sh.variable_store_check({}, {})['3VS1Bhmf']
        bases = [r['Z20mNDvL'] for r in rows]
        self.assertEqual(len(bases), len(set(bases)))
        by_base = {r['Z20mNDvL']: r for r in rows}
        for base in self.KING_MOG_BASES:
            self.assertEqual(by_base[base]['za2xsDj5'], '900231')
            self.assertEqual(by_base[base]['suR36Jpm'], '20:235055400')
            self.assertTrue(by_base[base]['89YmCAzo'])

        # 2) Dynamic switch to 995 -> 900236 and 961 -> 900221
        for area_id, expected_sid, expected_curr in (
            ('995', '900236', '20:235061200'),
            ('961', '900221', '20:235048400'),
        ):
            p.data['exvius_parade'] = {'area': area_id}
            rows = self.sh.variable_store_check({}, {})['3VS1Bhmf']
            bases = [r['Z20mNDvL'] for r in rows]
            self.assertEqual(len(bases), len(set(bases)))
            by_base = {r['Z20mNDvL']: r for r in rows}
            for base in self.KING_MOG_BASES:
                self.assertEqual(by_base[base]['za2xsDj5'], expected_sid)
                self.assertEqual(by_base[base]['suR36Jpm'], expected_curr)

        # 3) No VW parade -> fallback to highest VW currency count in inventory (tie -> higher sid)
        p = _fresh_player()
        p.grant_item(20, 235052100, 50)  # 900228
        p.grant_item(20, 235048400, 20)  # 900221
        rows = self.sh.variable_store_check({}, {})['3VS1Bhmf']
        by_base = {r['Z20mNDvL']: r for r in rows}
        for base in self.KING_MOG_BASES:
            self.assertEqual(by_base[base]['za2xsDj5'], '900228')
            self.assertEqual(by_base[base]['suR36Jpm'], '20:235052100')

        # Tie-breaker: equal amount -> higher store ID
        p.grant_item(20, 235061200, 50)  # 900236 vs 900228
        rows = self.sh.variable_store_check({}, {})['3VS1Bhmf']
        by_base = {r['Z20mNDvL']: r for r in rows}
        for base in self.KING_MOG_BASES:
            self.assertEqual(by_base[base]['za2xsDj5'], '900236')

        # 4) No parade and no VW currency -> default 900231; safe on None/{} state
        p = _fresh_player()
        rows = self.sh.variable_store_check({}, {})['3VS1Bhmf']
        by_base = {r['Z20mNDvL']: r for r in rows}
        for base in self.KING_MOG_BASES:
            self.assertEqual(by_base[base]['za2xsDj5'], '900231')
            self.assertEqual(self._wrapped_ids(base), [])
        m_stub = {'900231': '235055400'}
        self.assertEqual(self.sh._resolve_king_mog_store(None, m_stub), '900231')
        self.assertEqual(self.sh._resolve_king_mog_store({}, m_stub), '900231')

        # 5) Login X07iYtp5 3VS1Bhmf also includes King Mog & DM placeholder rows without duplicate bases
        p = _fresh_player()
        p.data['exvius_parade'] = {'area': '977'}
        login_out = fp.serve_lapis_shop({'3VS1Bhmf': []}, 'X07iYtp5', '{}')
        login_rows = login_out['3VS1Bhmf']
        login_bases = [r['Z20mNDvL'] for r in login_rows]
        self.assertEqual(len(login_bases), len(set(login_bases)))
        login_by_base = {r['Z20mNDvL']: r for r in login_rows}
        for base in self.KING_MOG_BASES:
            self.assertEqual(login_by_base[base]['za2xsDj5'], '900231')

    def test_10b_king_mog_resolver_and_login_rows_tolerate_malformed_input(self):
        m_stub = {'900231': '235055400'}
        for bad_state in (None, {}, [], 'x', {'exvius_parade': None}, {'exvius_parade': 'x'},
                          {'inventory': None}, {'inventory': {'items': 'x'}},
                          {'inventory': {'items': [None, 'x', {'item_type': '20'}]}}):
            self.assertEqual(self.sh._resolve_king_mog_store(bad_state, m_stub), '900231')
        for bad_map in (None, [], 'x', 0):
            self.assertIsNone(self.sh._resolve_king_mog_store({}, bad_map))
        self.assertIsNone(self.sh._resolve_king_mog_store({}, {}))

        p = _fresh_player()
        p.data['exvius_parade'] = {'area': '977'}
        for bad in (None, 'x', 5, {'a': 1}, ['x', None, 3], [{'Z20mNDvL': '1', 'za2xsDj5': '9'}]):
            spec = {'3VS1Bhmf': bad, 'keep': 1}
            before = copy.deepcopy(spec)
            out = fp.serve_lapis_shop(spec, 'X07iYtp5', '{}')
            self.assertEqual(spec, before)
            self.assertEqual(out['keep'], 1)
            bases = [r['Z20mNDvL'] for r in out['3VS1Bhmf']]
            self.assertEqual(len(bases), len(set(bases)))
            for base in self.KING_MOG_BASES:
                self.assertIn(base, bases)
        out = fp.serve_lapis_shop({}, 'X07iYtp5', '{}')
        for base in self.KING_MOG_BASES:
            self.assertIn(base, [r['Z20mNDvL'] for r in out['3VS1Bhmf']])

    def test_11_dark_matter_placeholder_1to1_mapping_and_purchase(self):
        rows = self._schedules()
        by_base = {r['Z20mNDvL']: r for r in rows}
        expected_14 = {
            '900191': '900164', '900192': '900169', '900193': '900170',
            '900194': '900177', '900195': '900178', '900196': '900197',
            '900198': '900199', '900200': '900201', '900203': '900204',
            '900205': '900206', '900207': '900208', '900209': '900210',
            '900211': '900212', '900213': '900214',
        }
        for ph, tgt in expected_14.items():
            self.assertEqual(by_base[ph]['za2xsDj5'], tgt, ph)
            self.assertEqual(len(self._native_ids(tgt)), 12, tgt)
        for self_open in ('900157', '900190'):
            self.assertEqual(by_base[self_open]['za2xsDj5'], self_open)
        for abyss in ('900179', '900180', '900224', '900225'):
            self.assertEqual(by_base[abyss]['za2xsDj5'], '900225')

        # Purchase 1* weapon/recipe from 900164 and verify dark matter deduction
        p = _fresh_player()
        pid = self._pick_native('900164')
        price = self._price(pid)
        p.grant_item(20, int(self.DM_CURRENCY), price)
        self._buy(p, '900164', pid)
        self.assertEqual(self._counts(p).get(pid), 1)
        self.assertEqual(p.item_count(20, int(self.DM_CURRENCY)), 0)
        self.assertTrue(self._reward_owned(p, pid))

    def test_12_ff15_three_events_reclassified_from_ff16(self):
        doc = jea.document()
        areas = doc['areas']
        for aid in ('995', '4600', '6480'):
            row = areas[aid]
            self.assertEqual(row['main'], 1, aid)
            self.assertEqual(row['sub'], 3, aid)
            self.assertEqual(row['wire'], 24, aid)
            self.assertEqual(row['cluster_idx'], 4, aid)
            self.assertEqual(row['cluster_name'], 'FF XV', aid)
            self.assertTrue(row['name'].startswith('[FF XV]'), row['name'])
        ff16_ids = {aid for aid, row in areas.items() if row.get('cluster_name') == 'FF XVI'}
        self.assertEqual(ff16_ids, {'986', '4530', '6440'})
        st13 = next(s for s in doc['subtabs'] if s['coord'] == '1-3')
        st14 = next(s for s in doc['subtabs'] if s['coord'] == '1-4')
        self.assertEqual(st13['total'], 66)
        self.assertEqual(st13['jp_count'], 66)
        self.assertEqual(st14['total'], 38)
        self.assertEqual(st14['jp_count'], 36)
        orders_13 = sorted(r['order'] for r in areas.values() if r['main'] == 1 and r['sub'] == 3)
        orders_14 = sorted(r['order'] for r in areas.values() if r['main'] == 1 and r['sub'] == 4)
        self.assertEqual(orders_13, list(range(1, 67)))
        self.assertEqual(orders_14, list(range(1, 39)))
        g_orders = sorted(r['global_order'] for r in areas.values())
        self.assertEqual(g_orders, list(range(1, len(areas) + 1)))


class TestLegacyVisionCardIdRemap(unittest.TestCase):
    OLD = {'401011601': '401020801', '401011701': '401020901'}

    def setUp(self):
        real = ps.vision_card_mst
        new_ids = set(self.OLD.values())
        ps.vision_card_mst = lambda vc_id: {'aU3o2D4t': '5'} if str(vc_id) in new_ids else real(vc_id)
        self.addCleanup(setattr, ps, 'vision_card_mst', real)

    def _player_with_old_cards(self):
        p = _fresh_player()
        p.data['vision_cards'] = [
            {'user_vc_id': '9001', 'vc_id': '401011601', 'level': 1},
            {'user_vc_id': '9002', 'vc_id': 401011701, 'level': 3},
        ]
        return p

    def test_01_vision_card_rows_migrate_old_ids(self):
        p = self._player_with_old_cards()
        rows = p.vision_card_rows()
        self.assertEqual([r[ps.VISION_CARD_KEY] for r in rows], ['401020801', '401020901'])
        self.assertEqual([c['vc_id'] for c in p.data['vision_cards']], ['401020801', 401020901])
        self.assertTrue(p.dirty)

    def test_02_guard_remaps_before_default_downgrade(self):
        import types
        p = self._player_with_old_cards()
        jp_compat.install_jp_nv_vision_card_guard(types.SimpleNamespace(State=types.SimpleNamespace(player=p)))
        self.assertEqual([str(c['vc_id']) for c in p.data['vision_cards']], ['401020801', '401020901'])
        self.assertNotIn(ps.NV_DEFAULT_VISION_CARD, [str(c['vc_id']) for c in p.data['vision_cards']])

    def test_03_load_migrates_saved_old_ids(self):
        import tempfile
        p = self._player_with_old_cards()
        p.data['vision_cards'][1]['vc_id'] = '401011701'
        with tempfile.TemporaryDirectory() as td:
            path = os.path.join(td, 'state.json')
            with open(path, 'w', encoding='utf-8') as fh:
                json.dump(p.data, fh)
            loaded = ps.PlayerState.load(path)
        self.assertEqual([c['vc_id'] for c in loaded.data['vision_cards']], ['401020801', '401020901'])

    def test_04_reward_text_and_grant_remap(self):
        self.assertEqual(jp_compat.remap_legacy_vc_text('27:401011701:1'), '27:401020901:1')
        self.assertEqual(
            jp_compat.remap_legacy_vc_text('27:401011601:1:100:1,27:900020101:12:100:1,22:1500000277:1'),
            '27:401020801:1:100:1,27:900020101:12:100:1,22:1500000277:1',
        )
        self.assertEqual(jp_compat.remap_legacy_vc_text('20:401011701:1'), '20:401011701:1')
        p = _fresh_player()
        rows = [{'kind': 27, 'id': 401011701, 'count': 1}]
        self.assertEqual(p._grant_items(rows), rows)
        self.assertEqual([c['vc_id'] for c in p.data['vision_cards']], ['401020901'])
        self.assertTrue(p._can_credit({'kind': 27, 'id': '401011601', 'count': 1}))

    def test_05_overlay_data_has_no_old_ids(self):
        cards = json.loads((OVERLAY_DIR / 'nv_vision_cards.json').read_text(encoding='utf-8'))['units']
        used = {v['vision_card'] for v in cards.values()}
        valid = set(json.loads((OVERLAY_DIR / 'jp_valid_ids.json').read_text(encoding='utf-8'))['kinds']['27'])
        for old, new in self.OLD.items():
            self.assertNotIn(old, used)
            self.assertNotIn(old, valid)
            self.assertIn(new, valid)
        for uid in ('401016707', '401016717', '401016727', '401016737'):
            self.assertEqual(cards[uid]['vision_card'], '401020901')
        self.assertEqual(len(valid), 360)


if __name__ == '__main__':
    unittest.main()
