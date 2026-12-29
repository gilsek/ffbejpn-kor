from __future__ import annotations

import copy
import json
import os
import pathlib
import site
import sys
import tempfile
import time
import types
import unittest
from datetime import datetime, timezone

sys.path.append(site.getusersitepackages())

REPO = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO / 'build'))
from common_inputs import upstream_server  # noqa: E402

OVERLAY_DIR = REPO / 'build' / 'engine_overlay'
UPSTREAM_SERVER = upstream_server()
JP_ENGINE = REPO / 'build' / 'out' / 'jp_offline' / 'engine'
JP_MST = JP_ENGINE / 'static' / 'mst_decoded'

# `data_paths` reads these at import time; the module that imports it first wins the whole run, so bind
# the JP tree here exactly as `build.test_v021_engine_overlay` does (same values, same order safety).
os.environ['MST_DIR'] = str(JP_MST)
os.environ['TEXT_DIR'] = str(JP_ENGINE / 'static' / 'text_decoded')

sys.path[:0] = [str(OVERLAY_DIR), str(UPSTREAM_SERVER)]

import capture_server as cs  # noqa: E402
import exvius_actions as ea  # noqa: E402
import ffbe_pipeline as fpipe  # noqa: E402
import ffbe_player as fp  # noqa: E402
import jp_accounts  # noqa: E402
import jp_compat  # noqa: E402
import jp_equip_grow as eg  # noqa: E402
import jp_equip_recover as rec  # noqa: E402
import jp_equip_restore as jpe  # noqa: E402
import player_state as ps  # noqa: E402

ps.MST_DIR = str(JP_MST)
fp.MST_DIR = str(JP_MST)
fp.DATA_ROOT = str(JP_ENGINE)

BEFORE = datetime(2026, 12, 1, 12, 0, tzinfo=timezone.utc)
ACCIDENT = rec.ACCIDENT_UTC


def _fresh_player() -> ps.PlayerState:
    data = ps.default_state()
    equips = ps._load_ndjson('F_EQUIP_ITEM_MST.ndjson', 'J1YX9kmM')
    sample = next(iter(equips))
    data['inventory']['equipment'] = [{'item_id': int(sample), 'count': 2}]
    for unit in data['roster']:
        for slot, value in list((unit.get('equipment') or {}).items()):
            if str(value) == str(sample):
                unit['equipment'][slot] = '0'
    player = ps.PlayerState(data, mode='ephemeral')
    player.sample_equip_id = str(sample)
    player.sample_unit_id = str(data['roster'][0]['instance_id'])
    return player


_INITIALIZED = False


def _ensure_installed():
    global _INITIALIZED
    if not _INITIALIZED:
        fp.State.player = _fresh_player()
        jp_compat.install(cs)
        _INITIALIZED = True


class _StateDir:
    """A minimal JP app state folder: campaign.json + backups/ (+ accounts/ when asked)."""

    def __init__(self, root: str, data: dict):
        self.dir = pathlib.Path(root)
        (self.dir / 'backups').mkdir(parents=True, exist_ok=True)
        self.state_file = self.dir / 'campaign.json'
        self.write_save(data)

    def write_save(self, data: dict) -> None:
        self.state_file.write_text(json.dumps(ps._serialise(data)), encoding='utf-8')

    def backup(self, data: dict, name: str = 'campaign-1.json', when: datetime = BEFORE) -> pathlib.Path:
        path = self.dir / 'backups' / name
        path.write_text(json.dumps(ps._serialise(data)), encoding='utf-8')
        stamp = when.timestamp()
        os.utime(path, (stamp, stamp))
        return path

    def request(self, payload: dict, index: int) -> pathlib.Path:
        folder = self.dir / 'requests'
        folder.mkdir(parents=True, exist_ok=True)
        name = '20261205T%02d%02d%02d_%04d.json' % (20, index // 60 % 60, index % 60, index)
        path = folder / name
        path.write_text(json.dumps({'ts': '2026-12-05T20:00:00+0900',
                                    'plaintext': json.dumps(payload)}), encoding='utf-8')
        return path


def _run_engine_flow(player) -> tuple[str, list[dict]]:
    """Drive a real equip-grow run through the engine handlers and log what the client sends.

    Three floors fill the three ability slots; the fourth pick replaces slot index 1, so the replay
    has to honour the remove index (not just append). The log is what a real device stores.
    """
    weapon = player.sample_equip_id
    log: list[dict] = []
    mid = '7860101'
    op = {'qo3PECw6': mid, 'J1YX9kmM': weapon}
    ea.HANDLERS['BSq28mwY']({}, {'jQsE54Iz': [op]})
    log.append({'jQsE54Iz': [dict(op)]})
    cid = None
    for floor in range(1, 5):
        mid = str(7860100 + floor)
        if floor > 1:
            op = {'qo3PECw6': mid, 'J1YX9kmM': cid}
            ea.HANDLERS['BSq28mwY']({}, {'jQsE54Iz': [dict(op)]})
            log.append({'jQsE54Iz': [dict(op)]})
        end_plain = json.dumps({
            'jQsE54Iz': [{'qo3PECw6': mid, 'J1YX9kmM': cid or weapon}],
            '09HRWXDf': [{'f6M1cJgk': '', 'Wdi3MAs2': '50', 'S4U09svH': '0'}],
        })
        out = fpipe.reply_pipeline({'09HRWXDf': [{}]}, reply_id='x5Unqg2d', plaintext=end_plain,
                                   mid=mid, spec_key='x5Unqg2d')  # noqa: F841 - drives the engine
        cid = str(eg.eg_state(player)['run']['custom_id'])
        log.append({'jQsE54Iz': [{'qo3PECw6': mid, 'J1YX9kmM': cid}], '09HRWXDf': [{}]})
        # The offered list the engine will validate against -- read from the run, not from the reply.
        offered = eg.eg_state(player)['run']['candidates'].split(',')
        pick = int(offered[0].split(':')[-1])
        slots = eg.parse_slots(eg.eg_state(player)['run']['ex_learn'])
        if floor == 4:
            gained = '24:%d,24:%d:1' % (pick, slots[1])          # replace slot index 1
        else:
            gained = '24:%d' % (pick,)
        ea.HANDLERS['k8ew94DN']({}, {'YEFfeo27': [{
            'J1YX9kmM': '21:' + cid, '1Zsh27mS': gained,
            '6tSP4s8J': '0', 'a1bk2rmo': '1'}]})
        log.append({'YEFfeo27': [{'J1YX9kmM': '21:' + cid, '1Zsh27mS': gained,
                                  '6tSP4s8J': '0', 'a1bk2rmo': '1'}]})
        after = eg.parse_slots(eg.eg_state(player)['custom'][cid]['ex_learn'])
        self_ok = pick in after
        assert self_ok, 'the engine refused the pick the client sent'
    fin = {'J1YX9kmM': '21:' + cid, '6tSP4s8J': '1', 'a1bk2rmo': '1'}
    ea.HANDLERS['k8ew94DN']({}, {'YEFfeo27': [dict(fin)]})
    log.append({'YEFfeo27': [dict(fin)]})
    return cid, log


class RestoreTests(unittest.TestCase):
    def setUp(self):
        _ensure_installed()
        self.player = _fresh_player()
        fp.State.player = self.player
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)

    def _state(self, data: dict | None = None) -> _StateDir:
        return _StateDir(self._tmp.name, data if data is not None else self.player.data)

    def test_01_request_replay_reproduces_the_engine_record(self):
        cid, log = _run_engine_flow(self.player)
        expected = copy.deepcopy(eg.eg_state(self.player)['custom'][cid])
        self.assertEqual(list(expected), list(jpe.RECORD_KEYS))
        self.assertTrue(expected['ex_learn'])

        # hotfix2 deleted the definition: simulate that state (slots already '0', seq kept).
        data = copy.deepcopy(self.player.data)
        data['exvius_equip_grow']['custom'].pop(cid)
        state = self._state(data)
        for index, payload in enumerate(log):
            state.request(payload, index)

        work, report = jpe.restore(data, state_file=str(state.state_file))
        self.assertTrue(report['ok'], report)
        self.assertTrue(report['changed'], report)
        restored = work['exvius_equip_grow']['custom'][cid]
        self.assertEqual(restored, expected)
        self.assertEqual(list(restored), list(expected))       # same key order => same bytes
        self.assertEqual([c['cid'] for c in report['restored_customs']], [cid])
        self.assertEqual(report['restored_customs'][0]['base_id'], expected['base_item_id'])
        self.assertEqual(len(report['restored_customs'][0]['abilities']), 3)
        # The engine's coherence check accepts the rebuilt save.
        self.assertEqual(ps.state_coherence_issues(work), [])

    def test_02_backup_record_wins_over_the_replay(self):
        cid, log = _run_engine_flow(self.player)
        data = copy.deepcopy(self.player.data)
        snapshot = copy.deepcopy(data)            # taken before the deletion
        data['exvius_equip_grow']['custom'].pop(cid)
        state = self._state(data)
        state.backup(snapshot)
        for index, payload in enumerate(log):
            state.request(payload, index)

        work, report = jpe.restore(data, state_file=str(state.state_file))
        self.assertTrue(report['changed'], report)
        self.assertEqual(work['exvius_equip_grow']['custom'][cid],
                         snapshot['exvius_equip_grow']['custom'][cid])
        self.assertTrue(report['restored_customs'][0]['source'].startswith('backup:'))

    def test_03_existing_definition_is_never_touched(self):
        cid, log = _run_engine_flow(self.player)
        data = copy.deepcopy(self.player.data)
        data['exvius_equip_grow']['custom'][cid]['ex_learn'] = '24:100050'
        state = self._state(data)
        for index, payload in enumerate(log):
            state.request(payload, index)
        work, report = jpe.restore(data, state_file=str(state.state_file))
        self.assertFalse(report['changed'], report)
        self.assertIsNone(work)
        self.assertEqual(data['exvius_equip_grow']['custom'][cid]['ex_learn'], '24:100050')

    def test_04_pressing_twice_restores_nothing_new(self):
        cid, log = _run_engine_flow(self.player)
        data = copy.deepcopy(self.player.data)
        data['exvius_equip_grow']['custom'].pop(cid)
        state = self._state(data)
        for index, payload in enumerate(log):
            state.request(payload, index)

        work, report = jpe.restore(data, state_file=str(state.state_file))
        self.assertTrue(report['changed'], report)
        state.write_save(work)
        work2, report2 = jpe.restore(work, state_file=str(state.state_file))
        self.assertFalse(report2['changed'], report2)
        self.assertIsNone(work2)
        self.assertEqual(report2['restored_customs'], [])
        self.assertEqual(report2['restored_slots'], [])
        self.assertEqual(list(work['exvius_equip_grow']['custom']).count(cid), 1)

    def _band_fixture(self):
        """A save that lost one band slot and one crafted slot; the pre-accident backup names both.

        The bundled master has no rev17 band rows, so the band the recovery module owns is narrowed to
        one real row for this test (`_id_ok` reads these module constants).
        """
        equips = ps._load_ndjson('F_EQUIP_ITEM_MST.ndjson', 'J1YX9kmM')
        band = next(str(k) for k in sorted(equips, key=int) if str(k).isdigit())
        original_min, original_max = rec.EQUIP_ID_MIN, rec.EQUIP_ID_MAX
        rec.EQUIP_ID_MIN = rec.EQUIP_ID_MAX = int(band)
        self.addCleanup(setattr, rec, 'EQUIP_ID_MIN', original_min)
        self.addCleanup(setattr, rec, 'EQUIP_ID_MAX', original_max)
        cid = str(eg.CUSTOM_OFFSET + 7)
        custom_rec = {'base_item_id': band, 'ex_learn': '24:100050', 'before_ex_learn': ''}
        eg_state = {'custom': {cid: dict(custom_rec)}, 'custom_seq': 7, 'selected': '', 'run': None,
                    'points': 0, 'potions_granted': True, 'claimed_rewards': [],
                    'season_idx': 0, 'season_id': '', 'season_start_ts': 0, 'season_end_ts': 0}
        snapshot = copy.deepcopy(self.player.data)
        uid = str(snapshot['roster'][0]['instance_id'])
        snapshot['roster'][0].setdefault('equipment', {})
        snapshot['roster'][0]['equipment']['1'] = band
        snapshot['roster'][0]['equipment']['2'] = cid
        snapshot['exvius_equip_grow'] = copy.deepcopy(eg_state)

        data = copy.deepcopy(self.player.data)
        data['roster'][0].setdefault('equipment', {})
        data['roster'][0]['equipment']['1'] = '0'
        data['roster'][0]['equipment']['2'] = '0'
        lost = copy.deepcopy(eg_state)
        lost['custom'] = {}
        lost['custom_seq'] = 6
        data['exvius_equip_grow'] = lost
        state = self._state(data)
        state.backup(snapshot)
        return data, snapshot, state, uid, band, cid, custom_rec

    def test_05_slots_restore_for_band_and_crafted_ids(self):
        data, _snapshot, state, uid, band, cid, custom_rec = self._band_fixture()
        work, report = jpe.restore(data, state_file=str(state.state_file))
        self.assertTrue(report['changed'], report)
        self.assertEqual(work['exvius_equip_grow']['custom'][cid], custom_rec)
        self.assertEqual(work['exvius_equip_grow']['custom_seq'], 7)
        restored = {(s['unit'], s['field'], s['slot']): s['item_id'] for s in report['restored_slots']}
        self.assertEqual(restored.get((uid, 'equipment', '1')), band)
        self.assertEqual(restored.get((uid, 'equipment', '2')), cid)
        self.assertEqual(work['roster'][0]['equipment']['1'], band)
        self.assertEqual(work['roster'][0]['equipment']['2'], cid)
        self.assertEqual(ps.state_coherence_issues(work), [])
        # A crafted item is not a bag item: no phantom inventory row for it.
        self.assertEqual(rec._bag_owners(work).get(cid), None)

    def test_06_missing_master_base_is_reported_not_restored(self):
        data = copy.deepcopy(self.player.data)
        cid = str(eg.CUSTOM_OFFSET + 3)
        state = self._state(data)
        state.request({'jQsE54Iz': [{'qo3PECw6': '7860101', 'J1YX9kmM': '999999999'}]}, 0)
        state.request({'jQsE54Iz': [{'qo3PECw6': '7860101', 'J1YX9kmM': cid}],
                       '09HRWXDf': [{}]}, 1)
        state.request({'YEFfeo27': [{'J1YX9kmM': '21:' + cid, '1Zsh27mS': '24:100050',
                                     '6tSP4s8J': '0', 'a1bk2rmo': '1'}]}, 2)
        work, report = jpe.restore(data, state_file=str(state.state_file))
        self.assertFalse(report['changed'], report)
        self.assertIsNone(work)
        reasons = [p['reason'] for p in report['pending'] if p['cid'] == cid]
        self.assertTrue(reasons and '999999999' in reasons[0], report['pending'])

    def test_07_verification_failure_leaves_the_save_untouched(self):
        data, _snapshot, state, *_rest = self._band_fixture()
        before = copy.deepcopy(data)
        original = jpe.rec._verify
        jpe.rec._verify = lambda *a, **k: ['forced_failure']
        self.addCleanup(setattr, jpe.rec, '_verify', original)
        work, report = jpe.restore(data, state_file=str(state.state_file))
        self.assertFalse(report['ok'], report)
        self.assertIsNone(work)
        self.assertEqual(report['restored_customs'], [])
        self.assertEqual(report['restored_slots'], [])
        self.assertIn('forced_failure', report['problems'])
        self.assertEqual(data, before)

    def test_08_account_panel_op_returns_the_result_json(self):
        cid, log = _run_engine_flow(self.player)
        data = copy.deepcopy(self.player.data)
        data['exvius_equip_grow']['custom'].pop(cid)
        state = self._state(data)
        for index, payload in enumerate(log):
            state.request(payload, index)
        (state.dir / 'accounts').mkdir(parents=True, exist_ok=True)
        (state.dir / 'accounts' / 'index.json').write_text(
            json.dumps({'version': 1, 'active_id': 'acc_default',
                        'accounts': [{'id': 'acc_default', 'label': 'test'}]}), encoding='utf-8')

        loaded = ps.PlayerState.load(str(state.state_file), mode='ephemeral')

        class _St:
            STATE_FILE = str(state.state_file)
            STATE_SLOT = 0
            State = types.SimpleNamespace(player=loaded, state_dirty=False)

            def save_state(self):  # the engine's periodic writer
                return True

        srv = types.SimpleNamespace(st=_St, State=_St.State,
                                    STATE_LOCK=__import__('threading').RLock())
        self.addCleanup(setattr, fp.State, 'player', fp.State.player)
        fp.State.player = loaded
        out = json.loads(jp_accounts.handle_action(types.SimpleNamespace(server=srv),
                                                   json.dumps({'op': 'equip_restore'})))
        self.assertTrue(out.get('ok'), out)
        self.assertTrue(out.get('changed'), out)
        self.assertTrue(out.get('restart_required'), out)
        for key in ('restored_customs', 'restored_slots', 'pending', 'undefined', 'message', 'backup'):
            self.assertIn(key, out)
        self.assertEqual([c['cid'] for c in out['restored_customs']], [cid])
        self.assertTrue(out['backup'])
        self.assertTrue(list((state.dir / 'backups').glob('campaign-*.json')))
        saved = json.loads(state.state_file.read_text(encoding='utf-8'))
        self.assertIn(cid, saved['exvius_equip_grow']['custom'])

    def test_09_ui_has_the_button_and_the_op(self):
        html = __import__('jp_account_ui').render_html()
        self.assertIn('장비 복구', html)
        self.assertIn("op: 'equip_restore'", html)
        self.assertIn('다시 실행', html)

    def test_10_preview_changes_nothing_and_makes_no_backup(self):
        data, _snapshot, state, uid, band, cid, custom_rec = self._band_fixture()
        before = copy.deepcopy(data)
        backups_before = sorted(p.name for p in (state.dir / 'backups').iterdir())

        report = jpe.preview(data, state_file=str(state.state_file))
        self.assertTrue(report['ok'], report)
        self.assertTrue(report['preview'])
        self.assertFalse(report['changed'])
        self.assertEqual(data, before)
        self.assertEqual(sorted(p.name for p in (state.dir / 'backups').iterdir()), backups_before)
        keys = {item['key'] for item in report['restored_customs']} | \
               {item['key'] for item in report['restored_slots']}
        self.assertEqual(keys, {'custom:%s' % cid, 'slot:%s:equipment:1' % uid, 'slot:%s:equipment:2' % uid})
        # A slot that points at a crafted id with no record anywhere is reported, never offered.
        dangling = copy.deepcopy(data)
        ghost = str(eg.CUSTOM_OFFSET + 999)
        dangling['roster'][0]['equipment']['2'] = ghost
        state.write_save(dangling)
        report2 = jpe.preview(dangling, state_file=str(state.state_file))
        self.assertIn(ghost, [row.get('id') for row in report2['undefined']])

    def test_11_partial_selection_restores_only_the_ticked_items(self):
        data, _snapshot, state, uid, band, cid, _custom_rec = self._band_fixture()
        report = jpe.preview(data, state_file=str(state.state_file))
        self.assertTrue(report['restored_customs'] and report['restored_slots'], report)

        work, out = jpe.restore(data, state_file=str(state.state_file),
                                selection=['slot:%s:equipment:1' % uid])
        self.assertTrue(out['ok'], out)
        self.assertTrue(out['changed'], out)
        self.assertEqual(out['restored_customs'], [])
        self.assertEqual([s['key'] for s in out['restored_slots']], ['slot:%s:equipment:1' % uid])
        self.assertNotIn(cid, work['exvius_equip_grow']['custom'])
        self.assertEqual(work['roster'][0]['equipment']['1'], band)
        self.assertEqual(work['roster'][0]['equipment']['2'], '0')
        self.assertEqual(ps.state_coherence_issues(work), [])

    def test_12_ticking_a_slot_pulls_in_the_definition_it_wears(self):
        data, _snapshot, state, uid, band, cid, custom_rec = self._band_fixture()
        work, out = jpe.restore(data, state_file=str(state.state_file),
                                selection=['slot:%s:equipment:2' % uid])
        self.assertTrue(out['changed'], out)
        self.assertEqual([c['key'] for c in out['restored_customs']], ['custom:%s' % cid])
        self.assertEqual(work['exvius_equip_grow']['custom'][cid], custom_rec)
        self.assertEqual(work['roster'][0]['equipment']['2'], cid)
        self.assertEqual(work['roster'][0]['equipment']['1'], '0')

    def test_13_stale_key_is_skipped_and_comes_back_next_preview(self):
        data, _snapshot, state, uid, band, cid, _custom_rec = self._band_fixture()
        stale = 'slot:%s:equipment:9' % uid
        work, out = jpe.restore(data, state_file=str(state.state_file),
                                selection=['slot:%s:equipment:1' % uid, stale])
        self.assertTrue(out['changed'], out)
        self.assertEqual(out['restored_customs'], [])
        self.assertEqual([k['key'] for k in out['skipped']], [stale])
        state.write_save(work)

        # Untouched items are offered again; the applied one is not.
        again = jpe.preview(work, state_file=str(state.state_file))
        keys = {item['key'] for item in again['restored_customs']} | \
               {item['key'] for item in again['restored_slots']}
        self.assertEqual(keys, {'custom:%s' % cid, 'slot:%s:equipment:2' % uid})
        again_work, again_out = jpe.restore(work, state_file=str(state.state_file),
                                            selection=['slot:%s:equipment:1' % uid])
        self.assertFalse(again_out['changed'], again_out)
        self.assertIsNone(again_work)

    def test_14_empty_selection_applies_nothing(self):
        data, _snapshot, state, *_rest = self._band_fixture()
        work, out = jpe.restore(data, state_file=str(state.state_file), selection=[])
        self.assertFalse(out['changed'], out)
        self.assertIsNone(work)
        self.assertEqual(out['restored_customs'], [])
        self.assertEqual(out['restored_slots'], [])

    def test_15_ui_offers_a_tab_and_checkboxes(self):
        html = __import__('jp_account_ui').render_html()
        self.assertIn('data-tab="equip"', html)
        self.assertIn("op: 'equip_restore_preview'", html)
        self.assertIn('class="equip-item"', html)
        self.assertIn('선택한 것 복구', html)
        self.assertIn('전체 선택', html)
        self.assertIn('data-custom=', html)


    def test_16_crafted_item_is_only_handed_to_one_unit(self):
        """M1: the same crafted id in two empty slots buys one restore, not two."""
        equips = ps._load_ndjson('F_EQUIP_ITEM_MST.ndjson', 'J1YX9kmM')
        band = next(str(k) for k in sorted(equips, key=int) if str(k).isdigit())
        cid = str(eg.CUSTOM_OFFSET + 11)
        custom_rec = {'base_item_id': band, 'ex_learn': '24:100050', 'before_ex_learn': ''}
        snapshot = copy.deepcopy(self.player.data)
        self.assertGreaterEqual(len(snapshot['roster']), 2)
        for unit in snapshot['roster'][:2]:
            unit.setdefault('equipment', {})['2'] = cid
        snapshot['exvius_equip_grow'] = {'custom': {cid: dict(custom_rec)}, 'custom_seq': 11,
                                         'selected': '', 'run': None}
        data = copy.deepcopy(self.player.data)
        for unit in data['roster'][:2]:
            unit.setdefault('equipment', {})['2'] = '0'
        data['exvius_equip_grow'] = {'custom': {}, 'custom_seq': 10, 'selected': '', 'run': None}
        state = self._state(data)
        state.backup(snapshot)

        work, report = jpe.restore(data, state_file=str(state.state_file))
        self.assertTrue(report['ok'], report)
        self.assertTrue(report['changed'], report)
        worn = [row for row in report['restored_slots'] if row['item_id'] == cid]
        self.assertEqual(len(worn), 1, report['restored_slots'])
        self.assertEqual(rec._roster_owners(work).get(cid), 1)
        self.assertTrue([k for k in report['skipped'] if k.get('reason')], report['skipped'])

        # A second press must not hand the same object to the unit that is still empty.
        state.write_save(work)
        again, report2 = jpe.restore(work, state_file=str(state.state_file))
        self.assertIsNone(again, report2)
        self.assertFalse(report2['changed'], report2)
        self.assertEqual(rec._roster_owners(work).get(cid), 1)

        # The boot pass shares the same budget rule and the same invariant.
        self.assertEqual(max(0, 1 - int(rec._roster_owners(work).get(cid, 0))), 0)
        dup = copy.deepcopy(work)
        dup['roster'][1].setdefault('equipment', {})['2'] = cid
        self.assertEqual(rec._custom_share_problems(dup, {cid}, [cid]), ['custom_shared:%s' % cid])

    def test_17_evidence_from_another_account_is_not_used(self):
        """M2: the request log outlives an account switch; foreign units are refused.

        A definition whose replay chain is intact (the server issued the cid, then a fix was applied to
        it) and whose base/abilities the live masters accept is this save's own craft even when
        `custom_seq` is smaller -- that is the hotfix3 case (`custom:1520000002`). The unit id, which
        the log cannot attribute, is still refused.
        """
        equips = ps._load_ndjson('F_EQUIP_ITEM_MST.ndjson', 'J1YX9kmM')
        band = next(str(k) for k in sorted(equips, key=int) if str(k).isdigit())
        foreign = '999999'
        data = copy.deepcopy(self.player.data)
        state = self._state(data)
        state.request({'ts': '2026-12-05T20:00:00+0900', 'reply': {'reply_key': 'pB3st6Tg'},
                       'plaintext': json.dumps({'Er92Kdhm': [
                           {'93Y6evuT': '%s:1-%s' % (foreign, band), 'xBi3L6yR': '1'}]})}, 0)
        cid = str(eg.CUSTOM_OFFSET + 40)
        state.request({'jQsE54Iz': [{'qo3PECw6': '7860101', 'J1YX9kmM': band}]}, 1)
        state.request({'jQsE54Iz': [{'qo3PECw6': '7860101', 'J1YX9kmM': cid}],
                       '09HRWXDf': [{}]}, 2)
        state.request({'YEFfeo27': [{'J1YX9kmM': '21:' + cid, '1Zsh27mS': '24:100050',
                                     '6tSP4s8J': '0', 'a1bk2rmo': '1'}]}, 3)

        report = jpe.preview(data, state_file=str(state.state_file))
        self.assertTrue(report['ok'], report)
        self.assertEqual([row for row in report['restored_slots'] if row['unit'] == foreign], [])
        self.assertNotIn(foreign, [row['unit'] for row in report['restored_slots']])
        self.assertIn(cid, [row['cid'] for row in report['restored_customs']])

    def test_18_custom_slot_shows_the_base_item_name(self):
        """L7: a crafted id has no master row; the base item's name is what the player recognises."""
        data, _snapshot, state, _uid, band, cid, _custom_rec = self._band_fixture()
        equips = ps._load_ndjson('F_EQUIP_ITEM_MST.ndjson', 'J1YX9kmM')
        base_name = jpe._item_name(equips, band)
        report = jpe.preview(data, state_file=str(state.state_file))
        row = next(slot for slot in report['restored_slots'] if slot['item_id'] == cid)
        self.assertTrue(base_name and base_name != band)
        self.assertEqual(row['item_name'], base_name)

    def test_19_preview_verification_failure_has_its_own_message(self):
        """L10: a preview that fails verification must not claim the save was left unwritten."""
        data, _snapshot, state, *_rest = self._band_fixture()
        original = rec._verify
        rec._verify = lambda *a, **k: ['forced_failure']
        self.addCleanup(setattr, rec, '_verify', original)
        report = jpe.preview(data, state_file=str(state.state_file))
        self.assertFalse(report['ok'], report)
        self.assertIn('미리보기', report['message'])
        self.assertNotIn('세이브를 변경하지 않았습니다', report['message'])
        work, out = jpe.restore(data, state_file=str(state.state_file))
        self.assertIsNone(work)
        self.assertFalse(out['ok'], out)
        self.assertIn('세이브를 변경하지 않았습니다', out['message'])

    def test_20_quarantine_is_restored_unless_the_master_calls_it_bad(self):
        """L5: an incomplete pack ('unloaded') is not a reason to keep a definition parked."""
        cid = str(eg.CUSTOM_OFFSET + 21)
        body = {'base_item_id': '301000200', 'ex_learn': '24:100050', 'before_ex_learn': ''}

        def _save_with_quarantine():
            data = copy.deepcopy(self.player.data)
            data['exvius_equip_grow'] = {
                'custom': {}, 'custom_seq': 21,
                'custom_quarantine': {cid: {'rec': dict(body), 'reason': 'x', 'at': 1}}}
            return data

        original = eg._custom_state_of
        self.addCleanup(setattr, eg, '_custom_state_of', original)
        eg._custom_state_of = lambda *a, **k: ('unloaded', 'base row missing')
        data = _save_with_quarantine()
        self.assertEqual(eg._restore_quarantined_customs(ps, data), 1)
        self.assertIn(cid, data['exvius_equip_grow']['custom'])

        eg._custom_state_of = lambda *a, **k: ('bad', 'unknown ability')
        bad = _save_with_quarantine()
        self.assertEqual(eg._restore_quarantined_customs(ps, bad), 0)
        self.assertNotIn(cid, bad['exvius_equip_grow']['custom'])

    def _panel_server(self, state):
        loaded = ps.PlayerState.load(str(state.state_file), mode='ephemeral')
        (state.dir / 'accounts').mkdir(parents=True, exist_ok=True)
        (state.dir / 'accounts' / 'index.json').write_text(
            json.dumps({'version': 1, 'active_id': 'acc_default',
                        'accounts': [{'id': 'acc_default', 'label': 'test'}]}), encoding='utf-8')

        class _St:
            STATE_FILE = str(state.state_file)
            STATE_SLOT = 0
            State = types.SimpleNamespace(player=loaded, state_dirty=False)

            def save_state(self):
                return True

        srv = types.SimpleNamespace(st=_St, State=_St.State,
                                    STATE_LOCK=__import__('threading').RLock())
        self.addCleanup(setattr, fp.State, 'player', fp.State.player)
        fp.State.player = loaded
        return srv, loaded

    def test_21_failed_commit_puts_the_disk_copy_back(self):
        """L8: a failed save must not leave memory holding a save the disk never received."""
        cid, log = _run_engine_flow(self.player)
        data = copy.deepcopy(self.player.data)
        data['exvius_equip_grow']['custom'].pop(cid)
        state = self._state(data)
        for index, payload in enumerate(log[:3]):
            state.request(payload, index)
        srv, loaded = self._panel_server(state)

        original = ps.PlayerState.save

        def flaky(self_, path, force=False):
            if force:
                raise OSError('disk full')
            return original(self_, path, force=force)

        ps.PlayerState.save = flaky
        self.addCleanup(setattr, ps.PlayerState, 'save', original)
        jp_accounts._LOGIN_STARTED = True

        out = json.loads(jp_accounts.handle_action(types.SimpleNamespace(server=srv),
                                                   json.dumps({'op': 'equip_restore'})))
        self.assertFalse(out.get('ok'), out)
        self.assertIn('disk full', out.get('error', ''))
        self.assertFalse(jp_accounts._LOGIN_STARTED)
        self.assertNotIn(cid, loaded.data['exvius_equip_grow']['custom'])
        on_disk = json.loads(state.state_file.read_text(encoding='utf-8'))
        self.assertNotIn(cid, on_disk['exvius_equip_grow']['custom'])

    def test_22_preview_scan_does_not_hold_the_state_lock(self):
        """M3: the evidence scan runs on a snapshot; only the apply path takes STATE_LOCK."""
        data, _snapshot, state, *_rest = self._band_fixture()
        srv, _loaded = self._panel_server(state)

        class _ExplodingLock:
            def __enter__(self):
                raise AssertionError('STATE_LOCK taken during the evidence scan')

            def __exit__(self, *exc):
                return False

        srv.STATE_LOCK = _ExplodingLock()
        out = json.loads(jp_accounts.handle_action(
            types.SimpleNamespace(server=srv), json.dumps({'op': 'equip_restore_preview'})))
        self.assertTrue(out.get('ok'), out)
        self.assertTrue(out['restored_customs'] or out['restored_slots'], out)

    # --- hotfix4: the definition only the request log still proves, the reused scan, the budget ------


    def _log_only_fixture(self):
        """A craft whose definition left no trace in the save at all (the device's hotfix3 case).

        The save never carried it (`custom` empty, `custom_seq` smaller than the cid), so the only
        evidence is the request log: start on a base item, the end request that issued the cid, and the
        fix that picked the ability.
        """
        equips = ps._load_ndjson('F_EQUIP_ITEM_MST.ndjson', 'J1YX9kmM')
        band = next(str(k) for k in sorted(equips, key=int) if str(k).isdigit())
        data = copy.deepcopy(self.player.data)
        data['exvius_equip_grow'] = {'custom': {}, 'custom_seq': 1, 'selected': '', 'run': None}
        state = self._state(data)
        cid = str(eg.CUSTOM_OFFSET + 2)
        state.request({'jQsE54Iz': [{'qo3PECw6': '7860101', 'J1YX9kmM': band}]}, 0)
        state.request({'jQsE54Iz': [{'qo3PECw6': '7860101', 'J1YX9kmM': cid}],
                       '09HRWXDf': [{}]}, 1)
        state.request({'YEFfeo27': [{'J1YX9kmM': '21:' + cid, '1Zsh27mS': '24:100050',
                                     '6tSP4s8J': '0', 'a1bk2rmo': '1'}]}, 2)
        return data, state, cid, band

    def test_23_log_only_definition_is_previewed_and_restored(self):
        data, state, cid, band = self._log_only_fixture()
        report = jpe.preview(data, state_file=str(state.state_file))
        self.assertTrue(report['ok'], report)
        self.assertIn(cid, [row['cid'] for row in report['restored_customs']])
        self.assertEqual([row for row in report['pending'] if row.get('cid') == cid], [])

        work, out = jpe.restore(data, state_file=str(state.state_file),
                                selection=['custom:%s' % cid])
        self.assertTrue(out['ok'], out)
        self.assertTrue(out['changed'], out)
        self.assertEqual(work['exvius_equip_grow']['custom'][cid],
                         {'base_item_id': band, 'ex_learn': '24:100050', 'before_ex_learn': ''})
        self.assertEqual(work['exvius_equip_grow']['custom_seq'], int(cid) - eg.CUSTOM_OFFSET)
        self.assertEqual(ps.state_coherence_issues(work), [])

    def test_24_apply_reuses_the_preview_scan(self):
        """hotfix4: the apply must not walk the 2,770-capture log again -- the preview's list is reused."""
        data, state, cid, _band = self._log_only_fixture()
        calls = {'events': 0, 'customs': 0, 'cands': 0}
        originals = {'events': jpe._events, 'customs': jpe.rec._collect_customs,
                     'cands': jpe.rec._candidates}

        def counted(name):
            def wrapper(*args, **kwargs):
                calls[name] += 1
                return originals[name](*args, **kwargs)
            return wrapper

        jpe._events = counted('events')
        jpe.rec._collect_customs = counted('customs')
        jpe.rec._candidates = counted('cands')
        self.addCleanup(setattr, jpe, '_events', originals['events'])
        self.addCleanup(setattr, jpe.rec, '_collect_customs', originals['customs'])
        self.addCleanup(setattr, jpe.rec, '_candidates', originals['cands'])

        report = jpe.preview(data, state_file=str(state.state_file))
        self.assertEqual(report['evidence'], 'scan', report)
        self.assertEqual(calls, {'events': 1, 'customs': 1, 'cands': 1}, calls)

        work, out = jpe.restore(data, state_file=str(state.state_file),
                                selection=['custom:%s' % cid])
        self.assertTrue(out['changed'], out)
        self.assertEqual(out['evidence'], 'cache', out)
        self.assertEqual(calls, {'events': 1, 'customs': 1, 'cands': 1}, calls)

        # A save that moved on is scanned afresh, never served from the stale list.
        state.write_save(work)
        again = jpe.preview(work, state_file=str(state.state_file))
        self.assertEqual(again['evidence'], 'scan', again)
        self.assertEqual(calls['events'], 2, calls)

    def test_25_cut_budget_has_its_own_skip_reason(self):
        data, _snapshot, state, uid, _band, _cid, _rec = self._band_fixture()
        past = time.monotonic() - 1.0
        report = jpe.preview(data, state_file=str(state.state_file), deadline=past)
        self.assertTrue(report['truncated'], report)
        self.assertIn('시간 제한', ' '.join(row.get('reason', '') for row in report['pending']))

        _work, out = jpe.restore(data, state_file=str(state.state_file), deadline=past,
                                 selection=['slot:%s:equipment:1' % uid])
        self.assertFalse(out['changed'], out)
        self.assertTrue(out['skipped'], out)
        self.assertEqual(out['skipped'][0]['reason'], jpe.BUDGET_SKIP_REASON)
        self.assertIn('기록 확인 시간이 부족', out['skipped'][0]['reason'])
        self.assertNotEqual(out['skipped'][0]['reason'], jpe.STALE_SKIP_REASON)

    def test_26_incomplete_chain_is_still_held(self):
        """M2 stays: without the server-issued cid (no end request) the record is only a replay draft."""
        equips = ps._load_ndjson('F_EQUIP_ITEM_MST.ndjson', 'J1YX9kmM')
        band = next(str(k) for k in sorted(equips, key=int) if str(k).isdigit())
        data = copy.deepcopy(self.player.data)
        data['exvius_equip_grow'] = {'custom': {}, 'custom_seq': 1, 'selected': '', 'run': None}
        state = self._state(data)
        cid = str(eg.CUSTOM_OFFSET + 33)
        state.request({'jQsE54Iz': [{'qo3PECw6': '7860101', 'J1YX9kmM': band}]}, 0)
        state.request({'YEFfeo27': [{'J1YX9kmM': '21:' + cid, '1Zsh27mS': '24:100050',
                                     '6tSP4s8J': '0', 'a1bk2rmo': '1'}]}, 1)
        report = jpe.preview(data, state_file=str(state.state_file))
        self.assertNotIn(cid, [row['cid'] for row in report['restored_customs']])
        held = [row for row in report['pending'] if row.get('cid') == cid]
        self.assertTrue(held, report['pending'])
        self.assertIn('다른 계정', held[0]['reason'])

    def test_27_ui_renders_the_failed_apply_result(self):
        html = __import__('jp_account_ui').render_html()
        start = html.index('async function equipRestoreApply')
        block = html[start:start + 1200]
        self.assertIn('if (!res.ok) {', block)
        self.assertLess(block.index('renderEquipResult(res);'), block.index('throw new Error'))


if __name__ == '__main__':
    unittest.main()
