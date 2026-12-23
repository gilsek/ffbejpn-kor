from __future__ import annotations

import atexit
import collections
import json
import os
import pathlib
import shutil
import site
import subprocess
import sys
import tempfile
import unittest
import zipfile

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
sys.path[:0] = [str(OVERLAY_DIR), str(UPSTREAM_SERVER), str(REPO / 'build')]

import battle_content as bc  # noqa: E402
import capture_server as cs  # noqa: E402
import data_paths as dp  # noqa: E402
import ffbe_state as fs  # noqa: E402
import make_jp_rm_noscene as mrns  # noqa: E402
import jp_battle_source as jbs  # noqa: E402
import jp_compat  # noqa: E402
import jp_event_archive as jea  # noqa: E402
import jp_story_scene as jss  # noqa: E402
import player_state as ps  # noqa: E402

dp.MST_DIR = str(JP_MST)
ps.MST_DIR = str(JP_MST)
fs.State.player = ps.PlayerState(ps.default_state(), mode='live')
jp_compat.install(cs)

SHORT_STORY_AREAS = {'879': 4, '3088': 0, '3164': 0, '3165': 3}
STUB_SCENE = jss.STUB_SCENE
RUNTIME_PACK = REPO / 'build' / 'out' / 'v021_hotfix_packs' / 'jpkr-gl-events-r2.zip'
SWEEP_TABLES = ('F_MISSION_MST.ndjson', 'F_RESOURCE_MST.ndjson', 'F_RESOURCE_MAP_MST.ndjson',
                'F_MAP_EVENT_MST.ndjson', 'F_MAP_EXT_RESOURCE_MST.ndjson', 'F_DUNGEON_MST.ndjson')


def _runtime_master_dir():
    if not RUNTIME_PACK.is_file() or not JP_MST.is_dir():
        return None
    target = pathlib.Path(tempfile.mkdtemp(prefix='exvius-r2-mst-'))
    with zipfile.ZipFile(RUNTIME_PACK) as archive:
        for name in archive.namelist():
            short = name.rsplit('/', 1)[-1]
            if name.startswith('static/mst_decoded/') and short in SWEEP_TABLES:
                (target / short).write_bytes(archive.read(name))
    for short in SWEEP_TABLES:
        if not (target / short).is_file() and (JP_MST / short).is_file():
            shutil.copy2(JP_MST / short, target / short)
    atexit.register(shutil.rmtree, target, True)
    return target


def _story_areas():
    return [a for a in jea.events() if a['main'] == 0 and a['sub'] == 0]


def _missions_by_area():
    out = collections.defaultdict(list)
    for row in ps._load_ndjson('F_MISSION_MST.ndjson')['__rows__']:
        out[str(row.get('uv60hgDW') or '')].append(row)
    return out


def _story_missions():
    rows = _missions_by_area()
    out = []
    for area in _story_areas():
        for row in rows.get(str(area['area']), []):
            out.append((str(area['area']), row))
    return out


def _wave_judge(mid):
    row = ps.mission_row(mid)
    if row is None:
        return 'missing-row'
    origin: dict = {}
    spec = bc.assemble(mid, authored=cs.State.replies, origin=origin)
    if spec is None:
        return 'no-bundle'
    rows = spec.get('an6TB4WS') or spec.get('1IfDqR4n')
    if not isinstance(rows, list) or not rows:
        return 'no-rows'
    if any(str(r.get('qo3PECw6')) != str(mid) for r in rows if isinstance(r, dict)):
        return 'foreign-rows'
    expected = cs.mission_wave_count(mid)
    combat = sum(str(r.get('gou39JeI')) == '2' for r in rows if isinstance(r, dict))
    if expected == 0 and combat > 0:
        return 'zero-wave-conflict'
    if spec.get('an6TB4WS') and expected is not None and combat < expected:
        return 'fewer-phases'
    return None


class TestFfbeStoryEventSweep(unittest.TestCase):

    def test_01_all_ffbe_story_areas_resolve_their_missions(self):
        areas = _story_areas()
        self.assertEqual(len(areas), 51)
        rows = _missions_by_area()
        total = sum(len(rows.get(str(a['area']), [])) for a in areas)
        self.assertEqual(total, 3568)
        empty = [a['area'] for a in areas if not rows.get(str(a['area']))]
        self.assertEqual(empty, [])

    def test_02_listed_story_missions_never_serve_the_placeholder(self):
        runtime = _runtime_master_dir()
        if runtime is None:
            self.skipTest('runtime data pack not found: %s' % RUNTIME_PACK)
        listed = set(json.loads((OVERLAY_DIR / 'jp_rm_noscene.json').read_text(encoding='utf-8'))['missions'])
        saved_dirs = (ps.MST_DIR, dp.MST_DIR)
        saved_tables = dict(ps._TABLES)
        ps._TABLES.clear()
        ps.MST_DIR = dp.MST_DIR = str(runtime)
        jp_compat._MAP_EVENT_RES_CACHE = None
        jp_compat._MISSION_MULTI_RES_CACHE = None
        jss._missing_cache.clear()
        try:
            missing = []
            stubbed = []
            for area, row in _story_missions():
                mid = str(row['qo3PECw6'])
                if str(row.get('gQR24kST')) not in ('3', '5') or ps.mission_wave_count(mid) != 0:
                    continue
                if not jss._scene_ids(row):
                    continue
                served = bc.story_mission_resources(row)
                scenes = [r.get('pJ56sAEo') for r in served if str(r.get('dX0SkK3j')) == '300']
                if mid in listed:
                    if scenes:
                        stubbed.append((area, mid, scenes))
                elif not scenes:
                    missing.append((area, mid))
        finally:
            ps.MST_DIR, dp.MST_DIR = saved_dirs
            ps._TABLES.clear()
            ps._TABLES.update(saved_tables)
            jp_compat._MAP_EVENT_RES_CACHE = None
            jp_compat._MISSION_MULTI_RES_CACHE = None
            jss._missing_cache.clear()
        self.assertEqual(missing, [])
        self.assertEqual(stubbed, [])
        self.assertIn('30080101', listed)

    def test_03_area_3008_story_missions_skip_the_placeholder_row(self):
        runtime = _runtime_master_dir()
        if runtime is None:
            self.skipTest('runtime data pack not found: %s' % RUNTIME_PACK)
        saved_dirs = (ps.MST_DIR, dp.MST_DIR)
        saved_tables = dict(ps._TABLES)
        ps._TABLES.clear()
        ps.MST_DIR = dp.MST_DIR = str(runtime)
        jp_compat._MAP_EVENT_RES_CACHE = None
        jp_compat._MISSION_MULTI_RES_CACHE = None
        jss._missing_cache.clear()
        try:
            fixed = 0
            for row in _missions_by_area().get('3008', []):
                mid = str(row['qo3PECw6'])
                if str(row.get('gQR24kST')) not in ('3', '5') or ps.mission_wave_count(mid) != 0:
                    continue
                if not jss._scene_ids(row):
                    continue
                kinds = [str(r.get('dX0SkK3j')) for r in bc.story_mission_resources(row)]
                self.assertIn('200', kinds, mid)
                self.assertNotIn('300', kinds, mid)
                fixed += 1
        finally:
            ps.MST_DIR, dp.MST_DIR = saved_dirs
            ps._TABLES.clear()
            ps._TABLES.update(saved_tables)
            jp_compat._MAP_EVENT_RES_CACHE = None
            jp_compat._MISSION_MULTI_RES_CACHE = None
            jss._missing_cache.clear()
        self.assertEqual(fixed, 17)

    def test_04_resolvable_story_scenes_keep_the_original_file(self):
        row = ps.mission_row('7370101')
        served = bc.story_mission_resources(row)
        scenes = [r.get('pJ56sAEo') for r in served if str(r.get('dX0SkK3j')) == '300']
        self.assertEqual(scenes, ['737010101.cpk'])

    def test_05_battle_missions_keep_the_original_wave_judge(self):
        rows = _missions_by_area()
        sampled = 0
        failures = []
        for area in _story_areas():
            picks = [r for r in rows.get(str(area['area']), [])
                     if str(r.get('gQR24kST')) == '0' and (ps.mission_wave_count(str(r['qo3PECw6'])) or 0) > 0]
            if not picks:
                continue
            mid = str(picks[0]['qo3PECw6'])
            problem = _wave_judge(mid)
            sampled += 1
            if problem:
                failures.append((area['area'], mid, problem))
        self.assertEqual(failures, [])
        self.assertEqual(sampled, 49)

    def test_06_story_missions_are_not_rejected_by_the_local_battle_gate(self):
        rows = _missions_by_area()
        failures = []
        for area in _story_areas():
            picks = [r for r in rows.get(str(area['area']), [])
                     if str(r.get('gQR24kST')) in ('3', '5')]
            if not picks:
                continue
            row = picks[0]
            mid = str(row['qo3PECw6'])
            expected = cs.mission_wave_count(mid)
            if expected == 0:
                spec = {'1IfDqR4n': [row]}
                if bc.story_mission_phases(mid):
                    spec['an6TB4WS'] = bc.story_mission_phases(mid)
            else:
                spec = bc.assemble(mid, authored=cs.State.replies, origin={})
            if spec is None:
                failures.append((area['area'], mid, 'no-bundle'))
                continue
            mission_rows = spec.get('an6TB4WS') or spec.get('1IfDqR4n')
            if not isinstance(mission_rows, list) or not mission_rows:
                failures.append((area['area'], mid, 'no-rows'))
                continue
            combat = sum(str(r.get('gou39JeI')) == '2' for r in mission_rows)
            if expected == 0 and combat > 0:
                failures.append((area['area'], mid, 'zero-wave-conflict'))
            if spec.get('an6TB4WS') and expected is not None and combat < expected:
                failures.append((area['area'], mid, 'fewer-phases'))
        self.assertEqual(failures, [])

    def test_07_short_story_areas_are_listed_on_their_vortex_subtabs(self):
        doc = jea.document()['areas']
        listed = {row['area'] for row in jea.events()}
        by_wire = collections.defaultdict(list)
        for row in jea.events():
            by_wire[int(row['wire'])].append(row['area'])
        subtabs = {(s['main'], s['sub']): s['wire'] for s in jea.document().get('subtabs') or []}
        for area, sub in SHORT_STORY_AREAS.items():
            self.assertIn(area, doc)
            self.assertIn(area, listed)
            wire = int(jea.wire_for(area))
            self.assertIn(area, by_wire[wire])
            self.assertEqual(wire, subtabs[(0, sub)])
        self.assertEqual(str((ps._load_ndjson('F_AREA_MST.ndjson', 'uv60hgDW').get('879') or {}).get('juA0Z4m7')), '0')


class TestStorySceneClientFiles(unittest.TestCase):

    def setUp(self):
        self.folder = pathlib.Path(tempfile.mkdtemp(prefix='exvius-scene-'))
        self.addCleanup(shutil.rmtree, self.folder, True)
        jss._missing_cache.clear()

    def tearDown(self):
        jss._missing_cache.clear()

    def test_01_scene_row_without_the_client_file_serves_the_placeholder(self):
        self.assertTrue(jss._missing_scene('7370101', (str(self.folder),)))

    def test_02_scene_row_with_the_client_file_keeps_the_original(self):
        (self.folder / '737010101.cpk').write_bytes(b'')
        self.assertFalse(jss._missing_scene('7370101', (str(self.folder),)))

    def test_03_unknown_client_folder_keeps_the_row_only_rule(self):
        self.assertFalse(jss._missing_scene('7370101', ()))


class TestRmNosceneList(unittest.TestCase):

    def test_01_rm_story_missions_without_a_client_scene_are_listed(self):
        missions = json.loads((OVERLAY_DIR / 'jp_rm_noscene.json').read_text(encoding='utf-8'))['missions']
        self.assertEqual(len(missions), 354)
        self.assertEqual(missions['30080101']['area'], '3008')
        self.assertEqual(missions['30200101']['area'], '3020')
        self.assertEqual(sum(1 for row in missions.values() if row['area'] == '3008'), 17)
        self.assertEqual(sum(1 for row in missions.values() if row['area'] == '3020'), 18)
        for area in ('861', '888', '883', '893'):
            self.assertEqual([mid for mid, row in missions.items() if row['area'] == area], [])

    def test_02_episode_and_gl_areas_are_not_rm_areas(self):
        areas = {str(area) for area in
                 json.loads((OVERLAY_DIR / 'jp_rm_areas.json').read_text(encoding='utf-8'))}
        self.assertEqual(len(areas), 58)
        for area in ('711', '717', '719', '9802', '700'):
            self.assertNotIn(area, areas)

    def test_03_the_committed_list_matches_the_generator(self):
        try:
            doc = mrns.collect()[0]
        except SystemExit as exc:
            self.skipTest(str(exc))
        text = json.dumps(doc, ensure_ascii=False, indent=1, sort_keys=True) + '\n'
        self.assertEqual((OVERLAY_DIR / 'jp_rm_noscene.json').read_text(encoding='utf-8'), text)

    def test_04_the_drift_gate_rejects_a_stale_list(self):
        folder = pathlib.Path(tempfile.mkdtemp(prefix='exvius-rmnoscene-'))
        self.addCleanup(shutil.rmtree, folder, True)
        stale = folder / 'jp_rm_noscene.json'
        stale.write_text('{"missions": {}}\n', encoding='utf-8')
        result = subprocess.run([sys.executable, '-I', '-X', 'utf8',
                                 str(REPO / 'build' / 'make_jp_rm_noscene.py'), '--check', str(stale)],
                                capture_output=True, text=True)
        self.assertEqual(result.returncode, 1)
        self.assertIn('stale', result.stderr)


class TestLockedEpisodeAreas(unittest.TestCase):

    def test_01_locked_list_includes_every_served_unrestored_rm_area(self):
        from collections import Counter

        doc = jea.document()
        rows = {row['area']: row for row in doc['locked']}
        self.assertEqual(len(rows), len(doc['locked']))
        original = {'711': 10, '717': 5, '719': 5, '910': 50,
                    '1000': 5, '1004': 3, '1002': 5, '1006': 3}
        missions = json.loads((OVERLAY_DIR / 'jp_rm_noscene.json').read_text(encoding='utf-8'))['missions']
        restored = {'750', '775', '780'}
        remaining = Counter(r['area'] for r in missions.values() if r['area'] not in restored)
        self.assertEqual(set(remaining) - set(doc['areas']), {'866'})
        del remaining['866']  # Duplicate of 796, no separately served banner.
        self.assertEqual(len(remaining), 14)
        self.assertEqual(sum(remaining.values()), 273)
        self.assertTrue(restored.isdisjoint(rows))
        self.assertEqual({area: row['missions'] for area, row in rows.items()}, {**original, **remaining})
        for area in remaining:
            self.assertEqual(rows[area]['flow'], 'rm')
            self.assertEqual(rows[area]['name'], doc['areas'][area]['name'])
        for area in ('910', '1000', '1004', '1002', '1006'):
            self.assertEqual(rows[area]['flow'], 'tower')
        for area in ('711', '717', '719'):
            self.assertEqual(rows[area]['flow'], 'explore')
        self.assertEqual(jea.locked_area_ids(), frozenset(rows))
        self.assertNotIn('retired_unplayable', doc)
        for area in rows:
            self.assertIn(area, doc['areas'])

    def test_02_gate_rows_keep_the_locked_areas(self):
        order = ('711', '717', '719', '910', '1000', '1001', '1004', '1005',
                 '1002', '1003', '1006', '1007', '784', '737')

        def inner(spec, reply_id=None):
            return {'0xkoNP8U': [
                {'uv60hgDW': area, 'U9iHsau3': area + '01', 'qo3PECw6': area + '0101',
                 'qnUhs32P': '14', 'oY0vAuE9': '99'}
                for area in order
            ]}

        out = jp_compat._jp_gate_tab_rows(inner, order)({}, '6H1R9WID')
        self.assertEqual([row['uv60hgDW'] for row in out['0xkoNP8U']], list(order))

    def test_03_other_episode_areas_keep_their_rows(self):
        listed = {row['area'] for row in jea.events()}
        for area in ('711', '717', '719', '910'):
            self.assertIn(area, listed)
        for area in ('784', '741', '914'):
            self.assertIn(area, listed)
            self.assertEqual(jea.wire_for(area), '14')
        self.assertEqual(jea.order_for('784'), 8)
        self.assertEqual(jea.order_for('741'), 4)
        self.assertEqual(jea.order_for('914'), 65)

    def test_05_the_hero_towers_stay_in_the_gate_and_the_survival_lists(self):
        import jp_survival

        order = ('1000', '1001', '1004', '1005', '1002', '1003', '1006', '1007', '784')

        def inner(spec, reply_id=None):
            return {'0xkoNP8U': [
                {'uv60hgDW': area, 'U9iHsau3': area + '01', 'qo3PECw6': area + '0101',
                 'qnUhs32P': '14', 'oY0vAuE9': '99'}
                for area in order
            ]}

        out = jp_compat._jp_gate_tab_rows(inner, order)({}, '6H1R9WID')
        self.assertEqual([row['uv60hgDW'] for row in out['0xkoNP8U']], list(order))
        self.assertEqual(jp_survival.tower_areas(),
                         ('1001', '1000', '1005', '1004', '1003', '1002', '1007', '1006'))
        self.assertEqual([row['Z0EN6jSh'] for row in jp_survival.tower_rows('1000')], ['1', '2'])
        self.assertEqual([row['Z0EN6jSh'] for row in jp_survival.tower_rows('1001')], ['1', '2'])
        self.assertEqual(len(jp_survival.tower_order()), 8)
        self.assertEqual(len(jp_survival.user_rows()), 4)
        for area in ('1000', '1001', '1002', '1003', '1004', '1005', '1006', '1007'):
            self.assertTrue(jp_survival.tower_locked(area), area)
        self.assertFalse(jp_survival.tower_locked('784'))
        self.assertTrue(jp_survival.area_locked('711'))
        self.assertFalse(jp_survival.area_locked('784'))

    def test_06_the_static_patch_sites_match_the_locked_list(self):
        import subprocess
        import tempfile

        import jp_survival

        sites = json.loads((REPO / 'build/static_patch/sites/jp_gate_lock.json').read_text(encoding='utf-8'))
        hooks = {s['handler']: s for s in sites}
        self.assertEqual(set(hooks), {'gate_lock_force_check', 'gate_lock_is_open_move_area'})
        self.assertEqual(hooks['gate_lock_force_check']['offset'], '0x1be0570')
        self.assertEqual(hooks['gate_lock_force_check']['expect'], '0x36000100')
        self.assertEqual(hooks['gate_lock_force_check']['kind'], 'attach')
        self.assertEqual(hooks['gate_lock_is_open_move_area']['symbol'],
                         '_ZN8GateUtil14isOpenMoveAreaEP7AreaMst')
        self.assertEqual(hooks['gate_lock_is_open_move_area']['kind'], 'replace')

        folder = pathlib.Path(tempfile.mkdtemp(prefix='exvius-gatelock-'))
        self.addCleanup(shutil.rmtree, folder, True)
        subprocess.run([sys.executable, '-I', '-X', 'utf8',
                        str(REPO / 'build/static_patch/datagen/gate_lock_areas.py'),
                        str(REPO), str(folder)], check=True)
        header = (folder / 'exvkr_gate_lock_areas.h').read_text(encoding='utf-8')
        wanted = {int(area) for area in jea.locked_area_ids()}
        wanted |= {int(hard) for _event, normal, hard in jp_survival.TOWERS if int(normal) in wanted}
        wanted = sorted(wanted)
        self.assertIn('{%s}' % ', '.join(str(a) for a in wanted), header)
        self.assertIn('#define EXVKR_GATE_LOCK_AREAS_N %d' % len(wanted), header)

    def test_07_the_locked_banners_replace_the_served_files(self):
        import subprocess

        result = subprocess.run([sys.executable, '-I', '-X', 'utf8',
                                 str(REPO / 'build/make_locked_banners.py'), '--check'],
                                capture_output=True, text=True)
        self.assertEqual(result.returncode, 0, result.stderr)
        banner = json.loads((OVERLAY_DIR / 'jp_banner_art.json').read_text(encoding='utf-8'))['art']
        from PIL import Image
        for area in jea.locked_area_ids():
            key = json.loads((OVERLAY_DIR / 'jp_event_art.json').read_text(encoding='utf-8'))['by_area'][area]
            rel = banner[key].get('path')
            self.assertTrue(rel, area)
            png = OVERLAY_DIR / 'banner_ko' / rel.rsplit('/', 1)[-1]
            self.assertTrue(png.is_file(), png)
            with Image.open(png) as image:
                self.assertEqual(image.size, (640, 240), key)

    def test_08_each_locked_area_serves_its_locked_banner_file(self):
        from PIL import Image

        by_area = json.loads((OVERLAY_DIR / 'jp_event_art.json').read_text(encoding='utf-8'))['by_area']
        banner = json.loads((OVERLAY_DIR / 'jp_banner_art.json').read_text(encoding='utf-8'))['art']
        ui_ko = {path.name for path in (OVERLAY_DIR / 'banner_ko_ui').glob('*.png')}
        served = {}
        for area in jea.locked_area_ids():
            row, _changed = jp_compat._jp_gate_fix_art(
                {'uv60hgDW': area, '4yT7FUqj': '0', 'A5efbo71': '0'}, True)
            name = row['4yT7FUqj']
            self.assertEqual(name, by_area[area], area)
            if name in ui_ko:
                png = OVERLAY_DIR / 'banner_ko_ui' / name
            else:
                rel = banner[name].get('path')
                self.assertTrue(rel, name)
                png = OVERLAY_DIR / 'banner_ko' / rel.rsplit('/', 1)[-1]
            self.assertTrue(png.is_file(), png)
            with Image.open(png) as image:
                self.assertEqual(image.size, (640, 240), name)
            served[area] = png
        self.assertEqual(len(set(served.values())), len(jea.locked_area_ids()))
        self.assertEqual({path.parent.name for path in served.values()}, {'banner_ko', 'banner_ko_ui'})
        self.assertEqual(ui_ko, {path.name for path in served.values() if path.parent.name == 'banner_ko_ui'})

    def test_04_the_noscene_flow_patch_is_gone(self):
        for rel in ('build/engine_overlay/jp_noscene_flow.json',
                    'build/make_jp_noscene_flow.py',
                    'build/static_patch/datagen/noscene_flow.py',
                    'build/static_patch/src/jp_noscene_flow.c',
                    'build/static_patch/sites/jp_noscene_flow.json'):
            self.assertFalse((REPO / rel).exists(), rel)
        source = (REPO / 'build' / 'build_release_apk.py').read_text(encoding='utf-8')
        self.assertNotIn('noscene_flow', source)
        self.assertNotIn('NOSCENE_FLOW', source)


if __name__ == '__main__':
    unittest.main()
