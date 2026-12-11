"""Equipment-slot recovery for the rev17 data pack accident (v0.2.3-hotfix2).

The unit tests build save dicts by hand: the recovery module owns its own parsing, so nothing here needs
the engine. The last class replays the accident end to end against the real masters kept under
`scratch/fix43` (normal vs rev17): rev17 empties the slots, the module rebuilds them from a pre-accident
backup, and the resulting save loads without a single coherence issue.
"""
from __future__ import annotations

import copy
import json
import os
import pathlib
import shutil
import sys
import tempfile
import time
import unittest
from datetime import datetime, timezone
from types import SimpleNamespace

REPO = pathlib.Path(__file__).resolve().parent.parent
OVERLAY_DIR = REPO / 'build' / 'engine_overlay'
UPSTREAM_SERVER = pathlib.Path(
    os.environ.get('EXVIUS_ENGINE_SERVER')
    or r'C:\Users\USER\Documents\Projects\ffbe_offline_modfix\upstream\source\server'
)
JP_ENGINE = REPO / 'build' / 'out' / 'jp_offline' / 'engine'
JP_MST = JP_ENGINE / 'static' / 'mst_decoded'
FIX43 = pathlib.Path(
    os.environ.get('EXVIUS_FIX43')
    or r'C:\Users\USER\Documents\Projects\exvius-offline-ko\scratch\fix43'
)
sys.path[:0] = [str(OVERLAY_DIR)]

import jp_equip_recover as rec  # noqa: E402

ACCIDENT = datetime(2026, 12, 9, 15, 45, 30, tzinfo=timezone.utc)
BEFORE = datetime(2026, 12, 8, 12, 0, 0, tzinfo=timezone.utc)
AFTER = datetime(2026, 12, 9, 20, 0, 0, tzinfo=timezone.utc)
GEAR = '1100000100'
GEAR2 = '1100000101'
LOW_ID = '1000000001'          # below the hotfix band
HIGH_ID = '1100000999'         # above the hotfix band
UID = '100000001'
UID2 = '100000002'
USER = '500000123'


def _equips(*ids) -> dict:
    return {str(i): {'J1YX9kmM': str(i)} for i in ids}


def _slots(**values) -> dict:
    row = {str(n): '0' for n in range(1, 7)}
    row.update({str(k).lstrip('s'): str(v) for k, v in values.items()})
    return row


def _unit(uid, equipment=None, shift=None) -> dict:
    return {'instance_id': uid, 'equipment': equipment or _slots(),
            'shift_equipment': shift or _slots()}


def _save(units, inventory=None, register=None, deck=None) -> dict:
    return {
        'version': 1,
        'identity': {'user_id': USER},
        'roster': units,
        'inventory': {'equipment': list(inventory or [])},
        'party': {'deck_equips': deck or {}},
        'exvius_party_register': {'slots': register or {}},
    }


class _StateDir:
    """A throwaway JP state folder shaped like the app's: `campaign.json` + the account layout."""

    def __init__(self, tmp, with_accounts=True):
        self.dir = pathlib.Path(tmp)
        (self.dir / 'backups').mkdir(parents=True, exist_ok=True)
        self.state_file = str(self.dir / 'campaign.json')
        self.state_file_path = self.dir / 'campaign.json'
        self.state_file_path.write_text(json.dumps(_save([])), encoding='utf-8')
        if with_accounts:
            (self.dir / 'accounts').mkdir(parents=True, exist_ok=True)
            (self.dir / 'accounts' / 'index.json').write_text(
                json.dumps({'active_id': 'acc_default', 'accounts': [{'id': 'acc_default'}]}),
                encoding='utf-8')

    def write(self, name: pathlib.Path, payload, when: datetime | None = None) -> pathlib.Path:
        name.parent.mkdir(parents=True, exist_ok=True)
        name.write_text(json.dumps(payload), encoding='utf-8')
        if when is not None:
            stamp = when.timestamp()
            os.utime(name, (stamp, stamp))
        return name

    def backup(self, payload, name='campaign-1.json', when=BEFORE) -> pathlib.Path:
        return self.write(self.dir / 'backups' / name, payload, when)

    def account_copy(self, payload, when=BEFORE, account='acc_default') -> pathlib.Path:
        return self.write(self.dir / 'accounts' / account / 'campaign.json', payload, when)

    def request(self, payload, name='20261209T120000_0001.json', when=BEFORE) -> pathlib.Path:
        return self.write(self.dir / 'requests' / name, payload, when)


def _equip_request(wire: str, ts: str = '2026-12-09T12:00:00+0900') -> dict:
    return {'ts': ts, 'reply': {'reply_key': 'pB3st6Tg'},
            'plaintext': json.dumps({'Er92Kdhm': [{'93Y6evuT': wire, 'xBi3L6yR': '1'}]})}


class _StepClock:
    """Hands out the given monotonic readings in order, then the last one forever.

    The boot budget is a wall-clock comparison inside the scan loop; a scripted clock is the only way to
    make "the scan was cut short after finding candidates" deterministic.
    """

    def __init__(self, *steps):
        self.steps = list(steps) or [0.0]

    def monotonic(self) -> float:
        return self.steps.pop(0) if len(self.steps) > 1 else self.steps[0]

    def time(self) -> float:
        return time.time()

    def time_ns(self) -> int:
        return time.time_ns()


class TestEquipRecoverySources(unittest.TestCase):
    """Priority, safety rules and one-shot behaviour of `jp_equip_recover.run`."""

    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.state = _StateDir(self._tmp.name)

    def tearDown(self):
        rec._STATE_FILE = None
        self._tmp.cleanup()

    def _clock(self, *steps):
        real = rec.time
        self.addCleanup(setattr, rec, 'time', real)
        rec.time = _StepClock(*steps)

    def _run(self, data, equips, **kw):
        # `band_min=0`: these toy masters carry two rows, not a pack's 586 band rows. The real band rule is
        # exercised against `scratch/fix43` in TestRev17AccidentReplay.
        kw.setdefault('band_min', 0)
        return rec.run(data, equips, set(), state_file=self.state.state_file, **kw)


    def test_01_backup_outranks_the_request_log_and_the_wire_string(self):
        data = _save([_unit(UID)])
        self.state.backup(_save([_unit(UID, _slots(s1=GEAR))]))
        self.state.request(_equip_request('%s:1-%s' % (UID, GEAR2)))
        data['exvius_party_register'] = {'slots': {'0': {'93Y6evuT': '%s:1-%s' % (UID, LOW_ID)}}}
        self.assertEqual(self._run(data, _equips(GEAR, GEAR2, LOW_ID)), 1)
        self.assertEqual(data['roster'][0]['equipment']['1'], GEAR)
        sources = [s['kind'] for s in data['jp_equip_recovery']['sources']]
        self.assertEqual(sources[0], 'backup')

    def test_02_only_an_empty_slot_is_filled(self):
        data = _save([_unit(UID, _slots(s1=GEAR2, s2='0'))])
        self.state.backup(_save([_unit(UID, _slots(s1=GEAR, s2=GEAR))]))
        self.assertEqual(self._run(data, _equips(GEAR, GEAR2)), 1)
        eq = data['roster'][0]['equipment']
        self.assertEqual(eq['1'], GEAR2, 'a slot the player filled after the accident must stay')
        self.assertEqual(eq['2'], GEAR)
        reasons = [s['reason'] for s in data['jp_equip_recovery']['skipped']]
        self.assertIn('slot_filled', reasons)

    def test_03_a_master_without_the_row_does_not_spend_the_one_shot(self):
        data = _save([_unit(UID)])
        self.state.backup(_save([_unit(UID, _slots(s1=LOW_ID, s2=HIGH_ID, s3=GEAR2))]))
        # The out-of-band ids are refused by the band rule. GEAR2 is inside the band but the master served
        # right now has no row for it: that is a hole in the data pack (H-1), not bad evidence, so the pass
        # must not record the one-shot flag.
        self.assertEqual(self._run(data, _equips(LOW_ID, HIGH_ID)), 0)
        eq = data['roster'][0]['equipment']
        self.assertEqual([eq[k] for k in ('1', '2', '3')], ['0', '0', '0'])
        block = data['jp_equip_recovery']
        self.assertNotIn('ran_at', block, 'an incomplete master must not spend the one shot')
        self.assertEqual(block['reason'], 'masters_incomplete')
        self.assertEqual(block['attempts'], 1)


    def test_04_empty_master_table_is_a_noop_without_the_flag(self):
        data = _save([_unit(UID)])
        self.state.backup(_save([_unit(UID, _slots(s1=GEAR))]))
        self.assertEqual(self._run(data, {}), 0)
        self.assertNotIn('jp_equip_recovery', data, 'a half-built pack must be retried next boot')
        self.assertEqual(data['roster'][0]['equipment']['1'], '0')

    def test_05_quantity_cap_uses_the_pre_accident_holdings(self):
        # Two units wore the copy in one pre-accident snapshot and the bag held one spare, so the player
        # owned two. A third unit's slot seen in the request log would be a third copy: refused.
        data = _save([_unit(UID), _unit(UID2), _unit('100000003')])
        backup = _save([_unit(UID, _slots(s1=GEAR)), _unit(UID2, _slots(s1=GEAR)),
                        _unit('100000003')],
                       inventory=[{'item_id': int(GEAR), 'count': 1}])
        self.assertEqual(rec._holdings(backup).get(GEAR), 2)
        self.state.backup(backup)
        self.state.request(_equip_request('%s:1-%s' % ('100000003', GEAR)))
        self.assertEqual(self._run(data, _equips(GEAR)), 2)
        got = [u['equipment']['1'] for u in data['roster']]
        self.assertEqual(got.count(GEAR), 2)
        self.assertIn('quantity_cap', [s['reason'] for s in data['jp_equip_recovery']['skipped']])

    def test_05b_the_same_copy_seen_in_two_snapshots_is_restored_once(self):
        data = _save([_unit(UID), _unit(UID2)])
        self.state.backup(_save([_unit(UID, _slots(s1=GEAR)), _unit(UID2)],
                                inventory=[{'item_id': int(GEAR), 'count': 1}]))
        self.state.backup(_save([_unit(UID), _unit(UID2, _slots(s1=GEAR))],
                                inventory=[{'item_id': int(GEAR), 'count': 1}]),
                          name='campaign-2.json', when=AFTER - (AFTER - BEFORE) / 2)
        self.assertEqual(self._run(data, _equips(GEAR)), 1,
                         'the player moved one copy between the two snapshots, they never owned two')
        self.assertEqual([u['equipment']['1'] for u in data['roster']].count(GEAR), 1)
        self.assertIn('quantity_cap', [s['reason'] for s in data['jp_equip_recovery']['skipped']])

    def test_06_three_faces_and_the_inventory_floor_are_synced(self):
        register = {'0': {'loadouts': {UID: {'equipment': _slots(s1='0')}}}}
        deck = {'0': {UID: {'equipment': _slots(s1='0')}}}
        data = _save([_unit(UID)], register=register, deck=deck)
        self.state.backup(_save([_unit(UID, _slots(s1=GEAR))]))
        self.assertEqual(self._run(data, _equips(GEAR)), 1)
        self.assertEqual(data['roster'][0]['equipment']['1'], GEAR)
        self.assertEqual(data['exvius_party_register']['slots']['0']['loadouts'][UID]['equipment']['1'], GEAR)
        self.assertEqual(data['party']['deck_equips']['0'][UID]['equipment']['1'], GEAR)
        bag = {str(r['item_id']): int(r['count']) for r in data['inventory']['equipment']}
        self.assertEqual(bag.get(GEAR), 1, 'a legacy save needs the floor row or party_load strips it again')

    def test_07_runs_once_per_save(self):
        data = _save([_unit(UID)])
        self.state.backup(_save([_unit(UID, _slots(s1=GEAR))]))
        self.assertEqual(self._run(data, _equips(GEAR)), 1)
        ran_at = data['jp_equip_recovery']['ran_at']
        data['roster'][0]['equipment']['2'] = '0'
        self.state.backup(_save([_unit(UID, _slots(s2=GEAR2))]), name='campaign-2.json')
        self.assertEqual(self._run(data, _equips(GEAR, GEAR2)), 0)
        self.assertEqual(data['jp_equip_recovery']['ran_at'], ran_at)
        self.assertEqual(data['roster'][0]['equipment']['2'], '0')

    def test_08_unknown_master_never_lands_in_a_slot(self):
        data = _save([_unit(UID)])
        self.state.backup(_save([_unit(UID, _slots(s1=GEAR, s2=GEAR2))]))
        self._run(data, _equips(GEAR))
        self.assertEqual(data['roster'][0]['equipment']['1'], GEAR, 'the served id is still recovered')
        self.assertEqual(data['roster'][0]['equipment']['2'], '0')
        self.assertNotIn('ran_at', data['jp_equip_recovery'],
                         'the id the master lacks keeps a later boot trying')
        for _uid, _field, _slot, value in rec._iter_equipment(data):
            self.assertIn(value, ('', '0', GEAR), 'no id outside the served master may be written')


    def test_09_request_log_is_time_and_byte_filtered(self):
        data = _save([_unit(UID)])
        self.state.request(_equip_request('%s:1-%s' % (UID, GEAR2), ts='2026-12-10T09:00:00+0900'),
                           name='20261209T203000_0001.json')          # after the accident
        self.state.request({'ts': '2026-12-09T12:00:00+0900', 'plaintext': '{"Er92Kdhm": []}'},
                           name='20261209T130000_0001.json')          # no pB3st6Tg marker
        self.state.request(_equip_request('%s:1-%s' % (UID, GEAR)),
                           name='20261209T140000_0001.json')
        self.assertEqual(self._run(data, _equips(GEAR, GEAR2)), 1)
        self.assertEqual(data['roster'][0]['equipment']['1'], GEAR)
        self.assertTrue(data['jp_equip_recovery']['restored'][0]['source'].startswith('request:'))

    def test_10_account_copy_only_counts_before_the_accident(self):
        data = _save([_unit(UID)])
        self.state.account_copy(_save([_unit(UID, _slots(s1=GEAR2))]), when=AFTER)
        self.assertEqual(self._run(data, _equips(GEAR, GEAR2)), 0)
        self.assertEqual(data['roster'][0]['equipment']['1'], '0')

        data = _save([_unit(UID)])
        self.state.account_copy(_save([_unit(UID, _slots(s1=GEAR2))]), when=BEFORE)
        self.assertEqual(self._run(data, _equips(GEAR, GEAR2)), 1)
        self.assertEqual(data['roster'][0]['equipment']['1'], GEAR2)

    def test_11_another_account_identity_is_ignored(self):
        other = _save([_unit(UID, _slots(s1=GEAR))])
        other['identity']['user_id'] = '599999999'
        data = _save([_unit(UID)])
        self.state.backup(other)
        self.assertEqual(self._run(data, _equips(GEAR)), 0)
        self.assertEqual(data['roster'][0]['equipment']['1'], '0')

    def test_12_party_wire_string_is_the_last_resort(self):
        data = _save([_unit(UID)])
        data['exvius_party_register'] = {
            'slots': {'0': {'93Y6evuT': '%s:1-%s@2-0|1-%s' % (UID, GEAR, GEAR2)}}}
        self.assertEqual(self._run(data, _equips(GEAR, GEAR2)), 2)
        eq = data['roster'][0]['equipment']
        self.assertEqual((eq['1'], eq['2']), (GEAR, '0'))
        self.assertEqual(data['roster'][0]['shift_equipment']['1'], GEAR2)
        self.assertEqual(data['exvius_party_register']['slots']['0']['93Y6evuT'],
                         '%s:1-%s@2-0|1-%s' % (UID, GEAR, GEAR2),
                         'the client owns that field; the server must not rewrite it')

    def test_13_a_failure_leaves_the_save_exactly_as_it_was(self):
        data = _save([_unit(UID)])
        before = copy.deepcopy(data)
        self.state.backup(_save([_unit(UID, _slots(s1=GEAR))]))
        import jp_equip_grow

        original = getattr(jp_equip_grow, 'ensure_equipment_floor')
        jp_equip_grow.ensure_equipment_floor = lambda *a, **kw: (_ for _ in ()).throw(RuntimeError('boom'))
        try:
            self.assertEqual(self._run(data, _equips(GEAR)), 0)
        finally:
            jp_equip_grow.ensure_equipment_floor = original
        self.assertEqual(data, before, 'a half-applied recovery must never reach the player')

    def test_14_report_and_pre_recovery_backup_are_written(self):
        data = _save([_unit(UID)])
        self.state.write(pathlib.Path(self.state.state_file), _save([_unit(UID)]), when=BEFORE)
        self.state.backup(_save([_unit(UID, _slots(s1=GEAR))]))
        self.assertEqual(self._run(data, _equips(GEAR)), 1)
        reports = list((self.state.dir / 'recovery').glob('equip-recovery-*.json'))
        self.assertEqual(len(reports), 1)
        report = json.loads(reports[0].read_text(encoding='utf-8'))
        self.assertEqual(report['restored'][0]['id'], GEAR)
        self.assertEqual(report['restored'][0]['unit'], UID)
        self.assertTrue(any(n.name.startswith('campaign-') and n.name != 'campaign-1.json'
                            for n in (self.state.dir / 'backups').glob('*.json')))
        self.assertIn('backup', report)

    def test_15_another_accounts_unit_is_never_a_candidate(self):
        # M2: a request log / backup can name a unit this save does not hold (it belonged to another
        # account served on the same device). That is reported, never adopted and then "skipped".
        data = _save([_unit(UID)])
        self.state.backup(_save([_unit(UID, _slots(s1=GEAR)), _unit(UID2, _slots(s1=GEAR2))]))
        self.assertEqual(self._run(data, _equips(GEAR, GEAR2)), 1)
        reasons = [s['reason'] for s in data['jp_equip_recovery']['skipped']]
        self.assertNotIn('unit_missing', reasons)
        self.assertTrue([s for s in data['jp_equip_recovery']['sources']
                         if s.get('kind') == 'backup' and s.get('foreign_units')])
        self.assertEqual(data['roster'][0]['equipment']['1'], GEAR)

    def test_16_a_state_folder_with_only_campaign_json_still_recovers(self):
        # H1: the account panel/backup layout is created lazily; a player who never opened it still lost
        # gear. `campaign.json` next to the save is the real marker.
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        bare = _StateDir(tmp.name, with_accounts=False)
        self.assertFalse((bare.dir / 'accounts' / 'index.json').exists())
        data = _save([_unit(UID)])
        bare.backup(_save([_unit(UID, _slots(s1=GEAR))]))
        self.assertEqual(rec.run(data, _equips(GEAR), set(), state_file=bare.state_file, band_min=0), 1)
        self.assertEqual(data['roster'][0]['equipment']['1'], GEAR)
        self.assertNotIn('no_state_dir', [s['reason'] for s in data['jp_equip_recovery']['skipped']])

    def test_17_a_non_app_state_folder_is_left_alone(self):
        # H1 negative: the upstream/dev layout (`state.json` in `out/`, requests in `out/requests/`) must
        # never be mistaken for the JP app folder.
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        folder = pathlib.Path(tmp.name)
        (folder / 'requests').mkdir()
        stray = folder / 'state.json'
        stray.write_text(json.dumps(_save([_unit(UID)])), encoding='utf-8')
        (folder / 'backups').mkdir()
        (folder / 'backups' / 'campaign-1.json').write_text(
            json.dumps(_save([_unit(UID, _slots(s1=GEAR))])), encoding='utf-8')
        data = _save([_unit(UID)])
        self.assertEqual(rec.run(data, _equips(GEAR), set(), state_file=str(stray), band_min=0), 0)
        self.assertNotIn('jp_equip_recovery', data)
        self.assertEqual(data['roster'][0]['equipment']['1'], '0')

    def test_18_the_request_scan_reaches_past_hundreds_of_post_accident_files(self):
        # H2: the log has no retention cap, so cutting to the newest N files first only ever saw
        # post-accident records. The file-name stamp filter must run BEFORE any count budget.
        data = _save([_unit(UID)])
        self.state.request(_equip_request('%s:1-%s' % (UID, GEAR), ts='2026-12-09T12:00:00+0900'),
                           name='20261209T120000_0001.json')          # pre-accident
        for n in range(500):
            self.state.request(_equip_request('%s:1-%s' % (UID, GEAR2),
                                              ts='2026-12-10T09:%02d:%02d+0900' % (n // 60, n % 60)),
                               name='20261210T09%02d%02d_0001.json' % (n // 60, n % 60),
                               when=AFTER)
        self.assertEqual(self._run(data, _equips(GEAR, GEAR2)), 1)
        self.assertEqual(data['roster'][0]['equipment']['1'], GEAR)
        self.assertTrue(data['jp_equip_recovery']['restored'][0]['source'].startswith('request:'))

    def test_19_an_older_backup_fills_a_slot_the_newest_lacks(self):
        # M1: the newest pre-accident snapshot is not necessarily the one that held the gear.
        data = _save([_unit(UID)])
        self.state.backup(_save([_unit(UID, _slots(s2=GEAR))]), name='campaign-1.json', when=BEFORE)
        newer = BEFORE + (AFTER - BEFORE) / 2
        self.state.backup(_save([_unit(UID, _slots(s1=GEAR2))]), name='campaign-2.json', when=newer)
        self.assertEqual(self._run(data, _equips(GEAR, GEAR2)), 2)
        eq = data['roster'][0]['equipment']
        self.assertEqual((eq['1'], eq['2']), (GEAR2, GEAR))
        adopted = [s for s in data['jp_equip_recovery']['sources'] if s['kind'] == 'backup']
        self.assertEqual([s['file'] for s in adopted], ['campaign-2.json', 'campaign-1.json'])

    def test_20_an_accident_boundary_local_stamp_is_decided_by_ts(self):
        # L4: `+09:00` local 00:45 on 12-10 is 15:45Z on 12-09, i.e. 30 s BEFORE the accident. The
        # file-name filter (local, +14 h margin) lets it through; `ts` has the final word.
        data = _save([_unit(UID)])
        self.state.request(_equip_request('%s:1-%s' % (UID, GEAR), ts='2026-12-10T00:45:00+0900'),
                           name='20261210T004500_0001.json')
        self.state.request(_equip_request('%s:2-%s' % (UID, GEAR2), ts='2026-12-10T00:46:00+0900'),
                           name='20261210T004600_0001.json')
        self.assertEqual(self._run(data, _equips(GEAR, GEAR2)), 1)
        eq = data['roster'][0]['equipment']
        self.assertEqual((eq['1'], eq['2']), (GEAR, '0'))

    def test_21_an_unnamed_snapshot_needs_a_shared_identifier(self):
        # M7: `identity.user_id` empty on one side is not enough. Without a shared marker the snapshot is
        # rejected; `meta.created_utc` (written by every engine version) lets a genuine old backup in.
        anonymous = _save([_unit(UID, _slots(s1=GEAR))])
        anonymous['identity'] = {}
        data = _save([_unit(UID)])
        self.state.backup(anonymous)
        self.assertEqual(self._run(data, _equips(GEAR)), 0)
        self.assertEqual(data['roster'][0]['equipment']['1'], '0')
        self.assertEqual(data['jp_equip_recovery']['sources'][0].get('skipped'), 'account_mismatch')

        created = '2026-09-01T00:00:00Z'
        named = _save([_unit(UID, _slots(s1=GEAR))])
        named['identity'] = {}
        named['meta'] = {'created_utc': created}
        data = _save([_unit(UID)])
        data['meta'] = {'created_utc': created}
        self.state.backup(named, name='campaign-9.json')
        self.assertEqual(self._run(data, _equips(GEAR)), 1)
        self.assertEqual(data['roster'][0]['equipment']['1'], GEAR)

    def test_22_a_unit_without_a_shift_face_keeps_it_absent(self):
        # L2: never create `shift_equipment` on a pre-shift unit; the value is simply skipped.
        unit = {'instance_id': UID, 'equipment': _slots()}
        data = _save([unit])
        snap = _save([{'instance_id': UID, 'equipment': _slots(),
                       'shift_equipment': _slots(s1=GEAR)}])
        self.state.backup(snap)
        self.assertEqual(self._run(data, _equips(GEAR)), 0)
        self.assertNotIn('shift_equipment', data['roster'][0])
        self.assertIn('no_field', [s['reason'] for s in data['jp_equip_recovery']['skipped']])

    def test_23_a_filled_slot_is_not_reported_as_adopted(self):
        # L-1: `adopted` used to count every slot a source mentioned, including slots this run could not
        # fill (the player had already put something there), which made the report claim work it never did.
        data = _save([_unit(UID, _slots(s1=GEAR))])
        self.state.backup(_save([_unit(UID, _slots(s1=GEAR2, s2=GEAR2))]))
        self.assertEqual(self._run(data, _equips(GEAR, GEAR2)), 1)
        backup = [s for s in data['jp_equip_recovery']['sources'] if s['kind'] == 'backup'][0]
        self.assertEqual(backup['adopted'], 1, 'only the empty slot the backup filled counts')
        self.assertEqual(data['roster'][0]['equipment']['1'], GEAR)
        self.assertEqual(data['roster'][0]['equipment']['2'], GEAR2)

    def test_24_a_zeroed_party_face_follows_the_intact_roster_value(self):
        # L-3: `party_load` prefers the loadout face, so a face still saying '0' resurrects the empty slot
        # even though the roster kept the item. Copy the value already worn -- never the backup candidate.
        register = {'0': {'loadouts': {UID: {'equipment': _slots()}}}}
        deck = {'0': {UID: {'equipment': _slots()}}}
        data = _save([_unit(UID, _slots(s1=GEAR))], register=register, deck=deck)
        self.state.backup(_save([_unit(UID, _slots(s1=GEAR2))]))
        self.assertEqual(self._run(data, _equips(GEAR, GEAR2)), 0)
        self.assertEqual(data['roster'][0]['equipment']['1'], GEAR)
        loadout = data['exvius_party_register']['slots']['0']['loadouts'][UID]['equipment']
        self.assertEqual(loadout['1'], GEAR, 'the loadout face must not keep the emptied slot')
        self.assertEqual(data['party']['deck_equips']['0'][UID]['equipment']['1'], GEAR)
        self.assertIn('slot_filled', [s['reason'] for s in data['jp_equip_recovery']['skipped']])

    def test_25_a_spent_budget_still_applies_the_candidates_it_found(self):
        # M-1: throwing the found candidates away left the save empty AND retried 3 s every boot.
        data = _save([_unit(UID)])
        self.state.backup(_save([_unit(UID, _slots(s1=GEAR))]))
        self.state.request(_equip_request('%s:2-%s' % (UID, GEAR2)))
        self._clock(0.0, 0.0, 1e9)          # deadline on the 3rd reading: the log scan is cut short
        self.assertEqual(self._run(data, _equips(GEAR, GEAR2)), 1)
        eq = data['roster'][0]['equipment']
        self.assertEqual((eq['1'], eq['2']), (GEAR, '0'))
        block = data['jp_equip_recovery']
        self.assertNotIn('ran_at', block, 'an unfinished scan is retried on a later boot')
        self.assertEqual((block['attempts'], block['reason']), (1, 'time_budget_exhausted'))

    def test_26_a_scan_that_never_fits_stops_after_three_boots(self):
        data = _save([_unit(UID)])
        self.state.backup(_save([_unit(UID, _slots(s1=GEAR))]))
        self.state.request(_equip_request('%s:2-%s' % (UID, GEAR2)))
        for _ in range(3):
            self._clock(0.0, 0.0, 1e9)
            self._run(data, _equips(GEAR, GEAR2))
        block = data['jp_equip_recovery']
        self.assertEqual(block['attempts'], 3)
        self.assertEqual(block['reason'], 'time_budget_exhausted')
        self.assertIn('ran_at', block, 'after the cap the pass must stop costing boot time')
        self._clock(0.0, 0.0, 1e9)
        self.assertEqual(self._run(data, _equips(GEAR, GEAR2)), 0)



class _RewardPlayer:
    """The slice of `PlayerState` `_mail_orphan_reward` touches."""

    def __init__(self):
        self.data: dict = {}
        self.mailbox: list = []
        self.creditable = False
        self.mailed = 0
        self.dirty = False

    def _can_credit(self, row) -> bool:
        return bool(self.creditable)

    def deliver_mail(self, title, attachments, message=''):
        self.mailed += 1
        mail = {'mail_id': str(self.mailed), 'receive_type': 0}
        self.mailbox.append(mail)
        return mail


class TestOrphanRewardDedupe(unittest.TestCase):
    """M-2: a parked reward key must expire after a week and must not outlive the pack fix."""

    def setUp(self):
        import jp_compat
        self.compat = jp_compat
        self.key = '22:1234:1'
        self.row = {'kind': 22, 'id': 1234, 'count': 1}

    def test_01_a_claimed_reward_is_blocked_only_within_the_week(self):
        p = _RewardPlayer()
        self.compat._mail_orphan_reward(p, self.row)
        self.assertEqual(p.mailed, 1)
        p.mailbox[0]['receive_type'] = 2                      # the player claimed it
        self.compat._mail_orphan_reward(p, self.row)          # a retry of the same award
        self.assertEqual(p.mailed, 1, 'the key still dedupes a retry inside the window')
        sent = p.data['jp_orphan_rewards_sent']
        sent[self.key]['at'] -= self.compat.ORPHAN_REWARD_TTL_SECONDS
        self.compat._mail_orphan_reward(p, self.row)
        self.assertEqual(p.mailed, 2, 'a week later the same payload is a new reward, not a retry')

    def test_02_a_pack_that_can_credit_again_releases_the_key(self):
        p = _RewardPlayer()
        self.compat._mail_orphan_reward(p, self.row)
        sent = p.data['jp_orphan_rewards_sent']
        self.assertIn(self.key, sent)
        p.creditable = True
        self.compat._prune_orphan_rewards_sent(p, sent, time.time())
        self.assertNotIn(self.key, sent, 'a reward the masters credit needs no parked key')
        p.mailbox[0]['receive_type'] = 2
        p.creditable = False
        self.compat._mail_orphan_reward(p, self.row)
        self.assertEqual(p.mailed, 2)

    def test_03_a_key_written_by_the_old_build_still_dedupes(self):
        p = _RewardPlayer()
        p.data['jp_orphan_rewards_sent'] = {self.key: 1}      # bare count, no timestamp
        self.compat._mail_orphan_reward(p, self.row)
        self.assertEqual(p.mailed, 0, 'legacy keys keep deduping; their clock starts now')


def _load_master(path: pathlib.Path) -> dict:
    rows = {}
    with path.open(encoding='utf-8') as fh:
        for line in fh:
            line = line.strip()
            if not line:
                continue
            try:
                row = json.loads(line)
            except ValueError:
                continue
            key = row.get('J1YX9kmM')
            if key is not None:
                rows[str(key)] = row
    return rows


class TestRev17AccidentReplay(unittest.TestCase):
    """rev17 empties the slots -> the hotfix recovers them -> the save loads and stays fixed."""

    @classmethod
    def setUpClass(cls):
        cls.normal = FIX43 / 'mst_normal' / 'F_EQUIP_ITEM_MST.ndjson'
        cls.rev17 = FIX43 / 'mst_rev17' / 'F_EQUIP_ITEM_MST.ndjson'
        if not (cls.normal.is_file() and cls.rev17.is_file()):
            raise unittest.SkipTest('scratch/fix43 masters not available')
        cls._env_before = {k: os.environ.get(k) for k in ('MST_DIR', 'TEXT_DIR')}
        os.environ.setdefault('MST_DIR', str(JP_MST))
        os.environ.setdefault('TEXT_DIR', str(JP_ENGINE / 'static' / 'text_decoded'))
        if str(UPSTREAM_SERVER) not in sys.path:
            sys.path.append(str(UPSTREAM_SERVER))
        import player_state as ps
        import jp_equip_grow as grow
        cls.ps = ps
        cls.grow = grow
        # M2: `install_preload` patches the engine and this class swaps masters. Snapshot everything the
        # module-level test runner shares so the next module sees the engine it imported.
        cls._orig = {
            'mst_dir': getattr(ps, 'MST_DIR', None),
            'tables': dict(getattr(ps, '_TABLES', {})),
            'normalise': ps._normalise,
            'coherence': ps.state_coherence_issues,
            'equip_rows': ps.PlayerState.equip_item_rows,
            'upgrade': ps._upgrade,
            'load': ps.PlayerState.load,
            'table_sig': grow._EQUIP_TABLE_SIG,
            'installed': getattr(grow.install_preload, '_installed', None),
        }
        grow.install_preload()

    @classmethod
    def tearDownClass(cls):
        orig, ps, grow = cls._orig, cls.ps, cls.grow
        ps.MST_DIR = orig['mst_dir']
        ps._TABLES.clear()
        ps._TABLES.update(orig['tables'])
        ps._normalise = orig['normalise']
        ps.state_coherence_issues = orig['coherence']
        ps.PlayerState.equip_item_rows = orig['equip_rows']
        ps._upgrade = orig['upgrade']
        ps.PlayerState.load = orig['load']
        grow._EQUIP_TABLE_SIG = orig['table_sig']
        if orig['installed'] is None:
            try:
                del grow.install_preload._installed
            except AttributeError:
                pass
        else:
            grow.install_preload._installed = orig['installed']
        for key, value in cls._env_before.items():
            if value is None:
                os.environ.pop(key, None)
            else:
                os.environ[key] = value
        rec._STATE_FILE = None

    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.state = _StateDir(self._tmp.name)

    def tearDown(self):
        rec._STATE_FILE = None
        self._tmp.cleanup()

    def test_01_rev17_zeroes_then_recovery_restores_and_the_save_loads(self):
        before = _load_master(self.normal)
        after = _load_master(self.rev17)
        lost = sorted(int(k) for k in before if k not in after and rec.EQUIP_ID_MIN <= int(k) <= rec.EQUIP_ID_MAX)
        self.assertGreaterEqual(len(lost), 3, 'rev17 must still be missing rows the normal pack carries')
        worn = [str(i) for i in lost[:3]]

        self.ps.MST_DIR = str(self.rev17.parent)
        self.ps._TABLES.pop(('F_EQUIP_ITEM_MST.ndjson', 'J1YX9kmM'), None)
        data = self.ps._normalise(self.ps.default_state())
        uid = str(data['roster'][0]['instance_id'])
        data['exvius_party_register'] = {
            'slots': {'0': {'loadouts': {uid: {'equipment': {'1': worn[0], '2': worn[1], '3': worn[2]}}}}}}
        data['party']['deck_equips'] = {'0': {uid: {'equipment': {'1': worn[0], '2': worn[1], '3': worn[2]}}}}
        damaged = json.loads(json.dumps(data))
        eq = damaged['roster'][0]['equipment']
        eq['1'], eq['2'], eq['3'] = worn
        # The released v0.2.3 build emptied the slot silently: no `jp_orphan_equipment` record survives.
        self.state.backup(damaged, when=BEFORE)
        zeroed = json.loads(json.dumps(damaged))
        zeroed['roster'][0].setdefault('shift_equipment', {})
        for field in ('equipment', 'shift_equipment'):
            for slot in ('1', '2', '3'):
                if slot in zeroed['roster'][0][field]:
                    zeroed['roster'][0][field][slot] = '0'
        zeroed.pop('jp_orphan_equipment', None)
        zeroed.pop('jp_equip_recovery', None)
        zeroed['inventory']['equipment'] = []
        path = self.state.write(pathlib.Path(self.state.state_file), zeroed)
        self.assertEqual(zeroed['roster'][0]['equipment']['1'], '0')

        self.ps.MST_DIR = str(self.normal.parent)
        self.ps._TABLES.pop(('F_EQUIP_ITEM_MST.ndjson', 'J1YX9kmM'), None)
        rec.install(SimpleNamespace(st=SimpleNamespace(STATE_FILE=str(path))))
        loaded = self.ps.PlayerState.load(str(path))
        eq = loaded.data['roster'][0]['equipment']
        self.assertEqual([eq['1'], eq['2'], eq['3']], worn)
        self.assertEqual(loaded.data['exvius_party_register']['slots']['0']['loadouts'][uid]['equipment']['1'],
                         worn[0])
        self.assertEqual(loaded.data['party']['deck_equips']['0'][uid]['equipment']['1'], worn[0])
        bag = {str(r['item_id']): int(r['count']) for r in loaded.data['inventory']['equipment']}
        for iid in worn:
            self.assertEqual(bag.get(iid), 1)
        flag = loaded.data['jp_equip_recovery']
        self.assertEqual(len(flag['restored']), 3)
        self.assertTrue(list((self.state.dir / 'recovery').glob('equip-recovery-*.json')))
        self.ps.state_coherence_issues(loaded.data)  # must not raise on the recovered save
        self.assertEqual(rec.run(loaded.data, before, set(), state_file=str(path)), 0,
                         'the save is marked: a second boot must not touch it again')

    def test_02_a_non_active_save_never_runs_the_recovery(self):
        """M3: an account import / preview copy is normalised too, and must not spend the one shot."""
        before = _load_master(self.normal)
        gear = str(next(int(k) for k in before if rec.EQUIP_ID_MIN <= int(k) <= rec.EQUIP_ID_MAX))
        self.ps.MST_DIR = str(self.normal.parent)
        self.ps._TABLES.pop(('F_EQUIP_ITEM_MST.ndjson', 'J1YX9kmM'), None)
        base = self.ps._normalise(self.ps.default_state())
        slots = base['roster'][0]['equipment']
        empty_slot = next(s for s, v in slots.items() if str(v) in ('', '0'))
        intact = json.loads(json.dumps(base))
        intact['roster'][0]['equipment'][empty_slot] = gear
        self.state.backup(intact, when=BEFORE)

        active = self.state.write(pathlib.Path(self.state.state_file), json.loads(json.dumps(base)))
        copy = self.state.dir / 'accounts' / 'acc_imported' / 'campaign.json'
        self.state.write(copy, json.loads(json.dumps(base)))
        rec.install(SimpleNamespace(st=SimpleNamespace(STATE_FILE=str(active))))

        imported = self.ps.PlayerState.load(str(copy))
        self.assertNotIn('jp_equip_recovery', imported.data,
                         'a copy loaded outside STATE_FILE must not be marked as repaired')
        self.assertEqual(imported.data['roster'][0]['equipment'][empty_slot], '0')
        self.assertEqual(list((self.state.dir / 'recovery').glob('*.json')), [],
                         'no report and no backup for a non-active load')

        loaded = self.ps.PlayerState.load(str(active))
        self.assertIn('jp_equip_recovery', loaded.data, 'the active save still gets its one pass')
        self.assertEqual(loaded.data['roster'][0]['equipment'][empty_slot], gear)

    def test_03_a_partial_master_leaves_the_one_shot_for_a_good_pack(self):
        """H-1: rev17 rejects every candidate as an unknown id. The pass must not spend its only chance."""
        normal, rev17 = _load_master(self.normal), _load_master(self.rev17)
        self.assertEqual((len(normal), rec.band_rows(normal)), (4301, 586))
        self.assertEqual((len(rev17), rec.band_rows(rev17)), (3902, 187))
        lost = [str(k) for k in normal
                if k not in rev17 and rec.EQUIP_ID_MIN <= int(k) <= rec.EQUIP_ID_MAX][:3]
        self.assertEqual(len(lost), 3)
        self.state.backup(_save([_unit(UID, _slots(s1=lost[0], s2=lost[1], s3=lost[2]))]), when=BEFORE)
        data = _save([_unit(UID)])
        path = self.state.write(pathlib.Path(self.state.state_file), data)

        self.assertEqual(rec.run(data, rev17, set(), state_file=str(path)), 0)
        self.assertNotIn('jp_equip_recovery', data, 'rev17 must not mark the save as recovered')
        self.assertEqual([data['roster'][0]['equipment'][s] for s in ('1', '2', '3')], ['0', '0', '0'])

        self.assertEqual(rec.run(data, normal, set(), state_file=str(path)), 3,
                         'the same save recovers once the good pack is served')
        eq = data['roster'][0]['equipment']
        self.assertEqual([eq['1'], eq['2'], eq['3']], lost)
        self.assertIn('jp_equip_recovery', data)


if __name__ == '__main__':
    unittest.main()
