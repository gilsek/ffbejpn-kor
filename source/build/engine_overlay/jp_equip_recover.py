"""One-shot recovery of equipment slots the v0.2.3 data pack (rev17) emptied.

`jp_equip_grow._normalise` treats "no F_EQUIP_ITEM_MST row" as "item does not exist" and writes '0' into
every equipment slot it cannot resolve. rev18 puts the rows back, but a save written in between already
lost the slot value, and nothing in the save records what was there. The device still holds evidence:

  1. `state/backups/campaign-*.json` snapshots taken before the accident (newest first, all of them),
  2. the active account's own copy at `state/accounts/<id>/campaign.json`,
  3. the UnitEquip request log (`state/requests/*.json`, `pB3st6Tg`),
  4. the party register's wire loadout string (`93Y6evuT`), which the server never rewrites.

The module runs ONCE per save (flag `jp_equip_recovery.ran_at`), reads those sources newest-first,
applies only the safe subset (slot is still empty, id is in the hotfix band AND in the CURRENT master,
the unit still exists, per-id copy budget measured from the pre-accident snapshot), syncs the roster slot
with the two party faces that `party_load`/the deck seed read, keeps the inventory floor, and commits the
whole change only when the result re-reads correctly. Any surprise leaves the save untouched: boot is
never blocked.

The one shot is only spent on a master that can serve the whole hotfix band. A pack that is present but
incomplete (rev17: 187 of 586 band rows) rejects every candidate as an unknown id, so recording the flag
there would restore nothing and never try again -- the save would stay empty even after a good pack. In
that case the pass reports `masters_incomplete` and writes NOTHING. A scan cut short by the boot budget
keeps what it found and retries on later boots, at most `BOOT_ATTEMPTS_MAX` times.

Callers must only hand this module the save that is actually being loaded from the app's STATE_FILE
(`jp_equip_grow` owns that check): a normalisation pass for an account import or a preview must not
write the flag or a backup.
"""
from __future__ import annotations

import copy
import json
import os
import time
from collections import Counter
from datetime import datetime, timedelta, timezone

ACCIDENT_UTC = datetime(2026, 12, 9, 15, 45, 30, tzinfo=timezone.utc)
#: Request-log file names carry a LOCAL wall-clock stamp with one-second resolution. A device up to
#: 14 h ahead of UTC can name a pre-accident record with an "after accident" UTC-looking stamp, so the
#: cheap name filter keeps everything up to that margin and the record's own `ts` (which carries the
#: local offset) makes the final call.
ACCIDENT_MARGIN = timedelta(hours=14)
EQUIP_ID_MIN = 1_100_000_021
EQUIP_ID_MAX = 1_100_000_841
CUSTOM_OFFSET = 1_520_000_000
RECOVERY_KEY = 'jp_equip_recovery'
RECOVERY_VERSION = 3
#: `_normalise` parks a crafted item it cannot serve here instead of deleting it; recovery must not
#: resurrect a definition the engine already knows about.
CUSTOM_QUARANTINE_KEY = 'custom_quarantine'
CUSTOM_KEY = 'custom'
ORPHAN_EQUIP_KEY = 'jp_orphan_equipment'
MAX_RESTORED_CUSTOMS = 40
FIELDS = ('equipment', 'shift_equipment')
UNIT_EQUIP_WIRE = '93Y6evuT'
UNIT_EQUIP_REQUEST = 'pB3st6Tg'
UNIT_EQUIP_ROWS = 'Er92Kdhm'
REPORT_DIRNAME = 'recovery'
#: Deep-copied before the rewrite. Only these four blocks are mutated; the rest of the save (progress
#: sets, quests, beast data, ...) is shared read-only, which keeps the boot pass off the big structures.
CLONE_KEYS = ('roster', 'party', 'exvius_party_register', 'inventory', 'exvius_equip_grow')
BOOT_BUDGET_SECONDS = 3.0
MAX_REQUESTS_FILES = 4000
MAX_REQUESTS_RECORDS = 200
MAX_REQUESTS_BYTES = 48 * 1024 * 1024
MAX_REQUEST_FILE_BYTES = 8 * 1024 * 1024
MAX_BACKUP_FILES = 20
MAX_BACKUP_BYTES = 32 * 1024 * 1024
MAX_RESTORED = 60
MAX_SAVE_ENTRIES = 200
#: Rows the complete JP pack carries inside [EQUIP_ID_MIN, EQUIP_ID_MAX]: 586 of the 821 ids. rev17 carried
#: 187 with 3,902 rows in total (normal: 4,301), so the row count alone cannot tell a partial master from a
#: good one, and the band is exactly what this pass may write.
EQUIP_BAND_MIN_ROWS = 586
#: Boots allowed to run out of the time budget (or to hit a master that misses an in-band id) before the
#: pass records the outcome and stops retrying: otherwise a save whose evidence scan never fits pays the
#: budget on every single boot, forever.
BOOT_ATTEMPTS_MAX = 3

_STATE_FILE = None


def install(server=None) -> None:
    """Remember the state file the game serves, `jp_compat.install_dictionary` style."""
    global _STATE_FILE
    try:
        state_file = getattr(getattr(server, 'st', None), 'STATE_FILE', None)
    except Exception:  # noqa: BLE001 - a diagnostic module must never break install
        state_file = None
    if state_file:
        _STATE_FILE = str(state_file)


def _iso(dt: datetime | None) -> str:
    return dt.astimezone(timezone.utc).strftime('%Y-%m-%dT%H:%M:%SZ') if dt else ''


def _state_file() -> str:
    if _STATE_FILE:
        return str(_STATE_FILE)
    try:
        import ffbe_state  # noqa: PLC0415 - bound by the game main() before the save is loaded
        return str(getattr(ffbe_state, 'STATE_FILE', '') or '')
    except Exception:  # noqa: BLE001
        return ''


def is_active_state_file(path: str) -> bool:
    """True when `path` is the save the app is serving right now (STATE_FILE), not a copy or a preview."""
    if not path:
        return False
    target = _state_file()
    if not target:
        return False
    try:
        return os.path.normcase(os.path.abspath(path)) == os.path.normcase(os.path.abspath(target))
    except (OSError, ValueError):
        return False


def _jp_state_dir(state_file: str = '') -> str:
    """The JP app state folder, or '' when this is not one (tests, upstream default path).

    The account index / backup layout used to be the marker, but the app creates that layout lazily: a
    player who never opened the account panel or the cloud sidebar lost gear too, and requiring
    `accounts/index.json` or `backups/` skipped them silently. `campaign.json` is the save the server is
    loading and exists in every install that can have lost a slot. The upstream dev checkout keeps
    `state.json` next to `out/requests/` and has no `campaign.json`, so a test run or a desktop harness
    can neither touch nor be mistaken for a real app state folder.
    """
    path = str(state_file or _state_file() or '')
    if not path:
        return ''
    folder = os.path.dirname(os.path.abspath(path))
    if not folder:
        return ''
    if not os.path.isfile(os.path.join(folder, 'campaign.json')):
        return ''
    return folder


def _local_tz():
    """The device's current local offset; a wall-clock stamp without `+hhmm` is read in this zone."""
    try:
        return datetime.now().astimezone().tzinfo or timezone.utc
    except Exception:  # noqa: BLE001 - an exotic platform tz database must not break the pass
        return timezone.utc


def _read_json(path: str):
    try:
        with open(path, encoding='utf-8') as fh:
            return json.load(fh)
    except (OSError, ValueError):
        return None


def _mtime(path: str) -> datetime | None:
    try:
        return datetime.fromtimestamp(os.path.getmtime(path), tz=timezone.utc)
    except OSError:
        return None


def _is_custom_id(value) -> bool:
    """A crafted `equip grow` item id (never a row in `F_EQUIP_ITEM_MST`)."""
    text = str(value or '')
    return text.isascii() and text.isdigit() and int(text) >= CUSTOM_OFFSET


def _id_ok(iid, equips: dict, customs=None) -> bool:
    """Served right now: hotfix band in the master, or a crafted item the save owns.

    `customs` holds the crafted ids currently defined in `exvius_equip_grow.custom` (including the ones
    this pass just restored). A crafted id has no master row -- it is served from the definition -- so the
    band rule must not reject it.
    """
    text = str(iid or '')
    if not text.isdigit():
        return False
    if customs and text in customs:
        return True
    if not EQUIP_ID_MIN <= int(text) <= EQUIP_ID_MAX:
        return False
    return equips.get(text) is not None


def band_rows(equips) -> int:
    """Rows the served `F_EQUIP_ITEM_MST` carries inside the hotfix band."""
    total = 0
    for key in equips if isinstance(equips, dict) else ():
        text = str(key)
        if text.isdigit() and EQUIP_ID_MIN <= int(text) <= EQUIP_ID_MAX:
            total += 1
    return total


def master_incomplete(equips, band_min=None) -> bool:
    """True when the master cannot serve the band, so a recovery attempt would only be refused.

    Every candidate this module writes has to be served by the master that is loaded right now (§0.5 of
    the plan: an id without a row makes `load()` refuse the save). A master with part of the band (rev17)
    therefore rejects all evidence; spending the one-shot flag on it is worse than doing nothing.
    """
    if not isinstance(equips, dict) or not equips:
        return True
    need = int(EQUIP_BAND_MIN_ROWS if band_min is None else band_min)
    return band_rows(equips) < need


def _identity_uid(data) -> str:
    if not isinstance(data, dict):
        return ''
    ident = data.get('identity')
    return str((ident or {}).get('user_id') or '') if isinstance(ident, dict) else ''


def _shared_marker(snapshot, active) -> bool:
    """A stable identifier both saves agree on, for a snapshot written before `user_id` was recorded."""
    def field(data, *path):
        cur = data
        for step in path:
            if not isinstance(cur, dict):
                return ''
            cur = cur.get(step)
        return str(cur or '').strip()

    for path in (('identity', 'friend_id'), ('identity', 'handle_name'), ('meta', 'created_utc')):
        a, b = field(snapshot, *path), field(active, *path)
        if a and b and a == b:
            return True
    return False


def _same_account(snapshot, active) -> bool:
    """Never restore another account's gear.

    A save with an empty `identity.user_id` is not evidence on its own: one of the two sides must name
    the account and they must match. An older backup may predate the `user_id` field, so when exactly
    one side is unnamed we fall back to identifiers both saves carry (friend_id / handle_name /
    `meta.created_utc`). With no shared marker the snapshot is rejected -- a wrong-account restore
    costs the player a copy, a missed one costs nothing.
    """
    snap_uid, active_uid = _identity_uid(snapshot), _identity_uid(active)
    if snap_uid and active_uid:
        return snap_uid == active_uid
    return _shared_marker(snapshot, active)


def _parse_wire(text):
    """`93Y6evuT` wire string -> {unit: {'equipment': {slot: id}, 'shift_equipment': {slot: id}}}."""
    out: dict = {}
    for seg in str(text or '').split(';'):
        for entry in filter(None, seg.split(',')):
            uid, sep, raw = entry.partition(':')
            if not sep or not uid.isdigit() or not raw:
                continue
            for field, form in zip(FIELDS, raw.split('|')):
                for pair in filter(None, form.split('@')):
                    pos, sep2, item = pair.partition('-')
                    if not sep2 or not pos.isdigit() or not item.isdigit():
                        continue
                    out.setdefault(uid, {}).setdefault(field, {})[str(int(pos))] = item
    return out


def _iter_equipment(data):
    """Every (unit, field, slot, value) a save carries, roster first (the face `load()` reads)."""
    if not isinstance(data, dict):
        return
    for unit in data.get('roster') or []:
        if not isinstance(unit, dict):
            continue
        uid = str(unit.get('instance_id') or '')
        if not uid:
            continue
        for field in FIELDS:
            eq = unit.get(field)
            if isinstance(eq, dict):
                for slot, val in eq.items():
                    yield uid, field, str(slot), str(val)
    register = data.get('exvius_party_register')
    slots = (register or {}).get('slots') if isinstance(register, dict) else None
    for slot_rec in (slots or {}).values():
        loadouts = slot_rec.get('loadouts') if isinstance(slot_rec, dict) else None
        for uid, loadout in (loadouts or {}).items():
            if not isinstance(loadout, dict):
                continue
            for field in FIELDS:
                eq = loadout.get(field)
                if isinstance(eq, dict):
                    for slot, val in eq.items():
                        yield str(uid), field, str(slot), str(val)
    party_root = data.get('party')
    if not isinstance(party_root, dict):
        return
    parties = [party_root] + [sp for sp in (party_root.get('special') or {}).values() if isinstance(sp, dict)]
    for p_obj in parties:
        for d_map in (p_obj.get('deck_equips') or {}).values():
            if not isinstance(d_map, dict):
                continue
            for uid, loadout in d_map.items():
                if not isinstance(loadout, dict):
                    continue
                for field in FIELDS:
                    eq = loadout.get(field)
                    if isinstance(eq, dict):
                        for slot, val in eq.items():
                            yield str(uid), field, str(slot), str(val)


def _roster_owners(data) -> dict:
    """Copies owned through the roster, per unit max(normal, shift) as `equip_item_rows` projects."""
    counts: dict = {}
    for unit in (data.get('roster') or []) if isinstance(data, dict) else []:
        if not isinstance(unit, dict):
            continue
        normal = Counter(str(v) for v in (unit.get('equipment') or {}).values() if str(v) not in ('', '0'))
        shifted = Counter(str(v) for v in (unit.get('shift_equipment') or {}).values() if str(v) not in ('', '0'))
        for iid, n in (normal | shifted).items():
            counts[iid] = counts.get(iid, 0) + int(n)
    return counts


def _bag_owners(data) -> dict:
    counts: dict = {}
    inventory = data.get('inventory') if isinstance(data, dict) else None
    bag = inventory.get('equipment') if isinstance(inventory, dict) else None
    for row in bag if isinstance(bag, list) else []:
        if isinstance(row, dict):
            iid = str(row.get('item_id') or '')
            if iid:
                counts[iid] = counts.get(iid, 0) + int(row.get('count') or 0)
        elif row is not None:
            counts[str(row)] = counts.get(str(row), 0) + 1
    return counts


def _holdings(data) -> dict:
    """How many copies of each id the save projects as owned: max(worn, bag), like `equip_item_rows`.

    Deliberately NOT worn+bag: the bag row usually lists the worn copies too, so adding them counts one
    copy twice and would let a second unit's slot be filled with a copy the player never owned.
    """
    worn = _roster_owners(data)
    bag = _bag_owners(data)
    return {iid: max(int(worn.get(iid, 0)), int(bag.get(iid, 0))) for iid in set(worn) | set(bag)}


def _name_stamp(name: str) -> datetime | None:
    """`YYYYmmddTHHMMSS_NNNN.json` -> the local wall-clock time it was written."""
    try:
        return datetime.strptime(str(name or '')[:15], '%Y%m%dT%H%M%S')
    except (TypeError, ValueError):
        return None


def _name_before_accident(name: str) -> bool:
    """Cheap pre-filter: a local stamp up to the +14 h margin, before any file is opened."""
    stamp = _name_stamp(name)
    if stamp is None:
        return False
    cutoff = (ACCIDENT_UTC + ACCIDENT_MARGIN).astimezone(_local_tz()).replace(tzinfo=None)
    return stamp <= cutoff


def _candidates(state_dir: str, data, equips: dict, deadline: float, customs=None):
    """Newest pre-accident evidence per (unit, field, slot); first source to speak for a slot wins.

    Returns `{'cands', 'sources', 'observed', 'truncated', 'blocked'}`. `truncated` says the boot budget
    cut the scan short (a later boot can still find more); `blocked` holds the in-band ids the sources name
    but the served master has no row for, which is a hole in the data pack rather than bad evidence.
    `customs` are the crafted item ids the save defines (restored by this pass included): a slot that wore
    one is a valid candidate even though the master never carries that id.
    """
    found = {'cands': {}, 'sources': [], 'observed': {}, 'truncated': False, 'blocked': set(),
             'foreign': 0}
    cands, sources, observed = found['cands'], found['sources'], found['observed']
    if not isinstance(data, dict):
        return found
    needed = {(uid, field, slot) for uid, field, slot, val in _iter_equipment(data)
              if val in ('', '0')}
    # M2: the request log is shared by every account this device ever served, so a unit id can belong
    # to someone else. Only a unit the roster holds right now can be repaired (the party register and
    # the decks are copies of roster units, never new ones), so any other id is not evidence here.
    roster_uids = {str(unit.get('instance_id') or '') for unit in (data.get('roster') or [])
                   if isinstance(unit, dict)}
    roster_uids.discard('')

    def see(snapshot):
        for iid, n in _holdings(snapshot).items():
            observed[iid] = max(observed.get(iid, 0), int(n))

    def add(uid, field, slot, iid, source):
        key = (str(uid or ''), str(field or ''), str(slot or ''))
        if not all(key) or key[1] not in FIELDS or key in cands:
            return False
        if key[0] not in roster_uids:
            # Another account's unit (a request log outlives an account switch): never a candidate.
            found['foreign'] += 1
            return False
        if not _id_ok(iid, equips, customs):
            text = str(iid or '')
            # An id inside the band the hotfix owns, with no master row: the pack is missing it. Remember it
            # so the caller can refuse to spend the one-shot flag on an incomplete master.
            if text.isdigit() and EQUIP_ID_MIN <= int(text) <= EQUIP_ID_MAX:
                found['blocked'].add(text)
            return False
        cands[key] = {'id': str(iid), 'source': source}
        return key in needed        # only a slot this run could fill is an adoption (L-1)

    def adopt_save(snapshot, label):
        taken = 0
        for uid, field, slot, val in _iter_equipment(snapshot):
            if val not in ('', '0') and add(uid, field, slot, val, label):
                taken += 1
        register = snapshot.get('exvius_party_register') if isinstance(snapshot, dict) else None
        for slot_rec in ((register or {}).get('slots') or {}).values():
            wire = slot_rec.get(UNIT_EQUIP_WIRE) if isinstance(slot_rec, dict) else None
            for uid, fields in _parse_wire(wire).items():
                for field, values in fields.items():
                    for slot, iid in values.items():
                        if iid not in ('', '0') and add(uid, field, slot, iid, label):
                            taken += 1
        return taken

    # 1. Every pre-accident backup, newest first, filling only the slots no newer source covered. One
    #    snapshot is rarely enough: the newest may predate the gear or belong to another deck.
    backups_dir = os.path.join(state_dir, 'backups')
    try:
        names = sorted(os.listdir(backups_dir), reverse=True)
    except OSError:
        names = []
    tried = 0
    read_bytes = 0
    for name in names:
        if not (needed - set(cands)):
            break
        if not (name.startswith('campaign-') and name.endswith('.json')):
            continue
        if tried >= MAX_BACKUP_FILES or read_bytes >= MAX_BACKUP_BYTES:
            break
        if time.monotonic() > deadline:
            found['truncated'] = True
            break
        path = os.path.join(backups_dir, name)
        when = _mtime(path)
        if when is None or when >= ACCIDENT_UTC:
            continue
        try:
            read_bytes += int(os.path.getsize(path))
        except OSError:
            continue
        tried += 1
        snapshot = _read_json(path)
        if not isinstance(snapshot, dict):
            sources.append({'kind': 'backup', 'file': name, 'mtime': _iso(when), 'adopted': 0,
                            'skipped': 'unreadable'})
            continue
        if not _same_account(snapshot, data):
            sources.append({'kind': 'backup', 'file': name, 'mtime': _iso(when), 'adopted': 0,
                            'skipped': 'account_mismatch'})
            continue
        see(snapshot)
        before_foreign = found['foreign']
        taken = adopt_save(snapshot, 'backup:' + name)
        entry = {'kind': 'backup', 'file': name, 'mtime': _iso(when), 'adopted': taken}
        if found['foreign'] > before_foreign:
            entry['foreign_units'] = found['foreign'] - before_foreign
        sources.append(entry)

    # 2. the active account's own copy, when it predates the accident.
    index = _read_json(os.path.join(state_dir, 'accounts', 'index.json'))
    active_id = str((index or {}).get('active_id') or '') if isinstance(index, dict) else ''
    if active_id:
        path = os.path.join(state_dir, 'accounts', active_id, 'campaign.json')
        when = _mtime(path)
        if os.path.isfile(path) and when is not None and when < ACCIDENT_UTC:
            snapshot = _read_json(path)
            taken = 0
            entry = {'kind': 'account', 'file': active_id, 'mtime': _iso(when), 'adopted': 0}
            before_foreign = found['foreign']
            if isinstance(snapshot, dict) and _same_account(snapshot, data):
                see(snapshot)
                taken = adopt_save(snapshot, 'account:' + active_id)
            elif isinstance(snapshot, dict):
                entry['skipped'] = 'account_mismatch'
            entry['adopted'] = taken
            if found['foreign'] > before_foreign:
                entry['foreign_units'] = found['foreign'] - before_foreign
            sources.append(entry)

    # 3. UnitEquip requests logged before the accident, newest first, under a byte/time budget.
    taken, truncated = _adopt_requests(os.path.join(state_dir, 'requests'), cands, add, needed, deadline)
    if truncated:
        found['truncated'] = True
    if taken is not None:
        entry = {'kind': 'requests', 'adopted': taken}
        if found['foreign']:
            entry['foreign_units'] = found['foreign']
        if truncated:
            entry['truncated'] = True
        sources.append(entry)

    # 4. the current save's party wire strings (the server never rewrites that field).
    register = data.get('exvius_party_register')
    taken = 0
    for slot_rec in ((register or {}).get('slots') or {}).values():
        wire = slot_rec.get(UNIT_EQUIP_WIRE) if isinstance(slot_rec, dict) else None
        for uid, fields in _parse_wire(wire).items():
            for field, values in fields.items():
                for slot, iid in values.items():
                    if iid not in ('', '0') and add(uid, field, slot, iid, 'party_register'):
                        taken += 1
    sources.append({'kind': 'party_register', 'adopted': taken})
    return found


def _iter_customs(snapshot):
    """`(cid, rec)` for every crafted item a save (or a backup) defines."""
    eg = snapshot.get('exvius_equip_grow') if isinstance(snapshot, dict) else None
    customs = eg.get(CUSTOM_KEY) if isinstance(eg, dict) else None
    for cid, rec in (customs or {}).items() if isinstance(customs, dict) else ():
        yield str(cid), rec


def _default_custom_ok(equips: dict):
    """The live-master rule without the engine: the base item must be served right now."""
    def ok(cid_s, rec):
        if not _is_custom_id(cid_s):
            return False, 'not_a_custom_id'
        if not isinstance(rec, dict):
            return False, 'not_an_object'
        base_id = str(rec.get('base_item_id') or '')
        if not base_id or equips.get(base_id) is None:
            return False, 'base_missing:%s' % (base_id or '?')
        return True, ''
    return ok


def _collect_customs(state_dir: str, data, equips: dict, custom_ok, deadline: float):
    """Crafted-item definitions the save lost, rebuilt from pre-accident evidence.

    Hotfix2 deleted every definition it could not resolve (`_normalise` popped it) and emptied the slots
    that wore it. A backup/account copy taken before the accident still carries `exvius_equip_grow.custom`,
    so the base item and the chosen abilities come back verbatim. A record the live masters cannot serve
    yet is parked in `custom_quarantine` (the engine's own revive path) instead of being dropped.

    Returns `{'customs': {cid: {'rec', 'source'}}, 'rejected': {cid: {...}}, 'sources': [...],
    'truncated': bool}`.
    """
    found = {'customs': {}, 'rejected': {}, 'sources': [], 'truncated': False}
    customs = found['customs']
    known = {cid for cid, _rec in _iter_customs(data)}
    eg = data.get('exvius_equip_grow') if isinstance(data, dict) else None
    quarantine = eg.get(CUSTOM_QUARANTINE_KEY) if isinstance(eg, dict) else None
    if isinstance(quarantine, dict):
        known.update(str(cid) for cid in quarantine)

    def consider(cid, rec, source):
        cid = str(cid or '')
        if not cid or cid in known:
            return 0
        known.add(cid)
        ok, reason = custom_ok(cid, rec)
        if not ok:
            found['rejected'][cid] = {'rec': rec, 'reason': reason, 'source': source}
            return 0
        customs[cid] = {'rec': rec, 'source': source}
        return 1

    def adopt(snapshot, label):
        return sum(consider(cid, rec, label) for cid, rec in _iter_customs(snapshot))

    backups_dir = os.path.join(state_dir, 'backups')
    try:
        names = sorted(os.listdir(backups_dir), reverse=True)
    except OSError:
        names = []
    tried = read_bytes = 0
    for name in names:
        if len(customs) >= MAX_RESTORED_CUSTOMS:
            break
        if not (name.startswith('campaign-') and name.endswith('.json')):
            continue
        if tried >= MAX_BACKUP_FILES or read_bytes >= MAX_BACKUP_BYTES:
            break
        if time.monotonic() > deadline:
            found['truncated'] = True
            break
        path = os.path.join(backups_dir, name)
        when = _mtime(path)
        if when is None or when >= ACCIDENT_UTC:
            continue
        try:
            read_bytes += int(os.path.getsize(path))
        except OSError:
            continue
        tried += 1
        snapshot = _read_json(path)
        if not isinstance(snapshot, dict) or not _same_account(snapshot, data):
            continue
        taken = adopt(snapshot, 'backup:' + name)
        if taken:
            found['sources'].append({'kind': 'backup', 'file': name, 'mtime': _iso(when), 'customs': taken})

    index = _read_json(os.path.join(state_dir, 'accounts', 'index.json'))
    active_id = str((index or {}).get('active_id') or '') if isinstance(index, dict) else ''
    if active_id:
        path = os.path.join(state_dir, 'accounts', active_id, 'campaign.json')
        when = _mtime(path)
        if os.path.isfile(path) and when is not None and when < ACCIDENT_UTC:
            snapshot = _read_json(path)
            if isinstance(snapshot, dict) and _same_account(snapshot, data):
                taken = adopt(snapshot, 'account:' + active_id)
                if taken:
                    found['sources'].append({'kind': 'account', 'file': active_id, 'mtime': _iso(when),
                                             'customs': taken})
    return found


def _adopt_requests(folder: str, cands: dict, add, needed: set, deadline: float):
    """Adopt `pB3st6Tg` payloads logged before the accident; `(None, False)` when there is nothing to read.

    The log has no retention cap, so the newest files are almost all post-accident. Filtering by the
    file's own local stamp FIRST (before any size/record budget) is what puts the pre-accident records in
    reach at all; the record's `ts` is the final judge so the +14 h name margin never lets a later
    record in. The second value is True only when the boot budget cut the scan short (the record/byte
    caps are the deliberate budget and mean the log was read as far as this pass allows).
    """
    try:
        entries = os.listdir(folder)
    except OSError:
        return None, False
    names = [name for name in entries if name.endswith('.json') and _name_before_accident(name)]
    if not names:
        return None, False
    names.sort(reverse=True)                       # `YYYYmmddTHHMMSS` sorts chronologically
    read_bytes = 0
    records = 0
    taken = 0
    for name in names[:MAX_REQUESTS_FILES]:
        if not (needed - set(cands)):              # every empty slot is covered: stop reading
            break
        if records >= MAX_REQUESTS_RECORDS or read_bytes >= MAX_REQUESTS_BYTES:
            break
        if time.monotonic() > deadline:
            return taken, True
        path = os.path.join(folder, name)
        try:
            size = os.path.getsize(path)
        except OSError:
            continue
        if size > MAX_REQUEST_FILE_BYTES:          # one oversized capture must not eat the whole budget
            continue
        try:
            with open(path, 'rb') as fh:
                raw = fh.read()
        except OSError:
            continue
        read_bytes += len(raw)
        if UNIT_EQUIP_REQUEST.encode('ascii') not in raw:      # cheap filter before any JSON work
            continue
        try:
            rec = json.loads(raw)
        except ValueError:
            continue
        if not isinstance(rec, dict):
            continue
        stamp = _request_time(rec.get('ts'), name)
        if stamp is None or stamp >= ACCIDENT_UTC:
            continue
        records += 1
        plaintext = rec.get('plaintext')
        if not isinstance(plaintext, str) or not plaintext:
            continue
        try:
            payload = json.JSONDecoder().raw_decode(plaintext)[0]
        except ValueError:
            continue
        rows = payload.get(UNIT_EQUIP_ROWS) if isinstance(payload, dict) else None
        for row in rows if isinstance(rows, list) else []:
            wire = row.get(UNIT_EQUIP_WIRE) if isinstance(row, dict) else None
            for uid, fields in _parse_wire(wire).items():
                for field, values in fields.items():
                    for slot, iid in values.items():
                        if iid not in ('', '0') and add(uid, field, slot, iid, 'request:' + name):
                            taken += 1
    return taken, False


def _request_time(text, name: str) -> datetime | None:
    """`ts` carries a local offset; fall back to the local-time stamp in the record's file name."""
    raw = str(text or '').strip()
    for fmt in ('%Y-%m-%dT%H:%M:%S%z', '%Y-%m-%d %H:%M:%S%z'):
        try:
            return datetime.strptime(raw, fmt)
        except ValueError:
            continue
    local = _local_tz()
    for fmt in ('%Y-%m-%dT%H:%M:%S', '%Y-%m-%d %H:%M:%S'):
        try:
            return datetime.strptime(raw, fmt).replace(tzinfo=local)
        except ValueError:
            continue
    stamp = _name_stamp(name)
    return stamp.replace(tzinfo=local) if stamp else None


def _clone(data):
    """Copy only the blocks this pass may rewrite; everything else is shared read-only."""
    work = dict(data)
    for key in CLONE_KEYS:
        if key in data:
            work[key] = copy.deepcopy(data[key])
    return work


def _sync_faces(data, uid: str, field: str, slot: str, iid: str) -> list:
    """Fill the same empty slot in the two party faces `party_load`/the deck seed read."""
    filled = []
    register = data.get('exvius_party_register')
    slots = (register or {}).get('slots') if isinstance(register, dict) else None
    for slot_key, slot_rec in (slots or {}).items():
        loadouts = slot_rec.get('loadouts') if isinstance(slot_rec, dict) else None
        loadout = (loadouts or {}).get(uid)
        eq = loadout.get(field) if isinstance(loadout, dict) else None
        if isinstance(eq, dict) and str(eq.get(slot) or '0') in ('', '0'):
            eq[slot] = iid
            filled.append('register:%s' % (slot_key,))
    party_root = data.get('party')
    if not isinstance(party_root, dict):
        return filled
    parties = [(party_root, 'party')] + [
        (sp, 'party:%s' % key) for key, sp in (party_root.get('special') or {}).items() if isinstance(sp, dict)]
    for p_obj, label in parties:
        for deck_key, d_map in (p_obj.get('deck_equips') or {}).items():
            loadout = d_map.get(uid) if isinstance(d_map, dict) else None
            eq = loadout.get(field) if isinstance(loadout, dict) else None
            if isinstance(eq, dict) and str(eq.get(slot) or '0') in ('', '0'):
                eq[slot] = iid
                filled.append('%s:%s' % (label, deck_key))
    return filled


def _apply(data, cands: dict, equips: dict, caps: dict, customs=None):
    """Apply the candidates to a copy of the writable blocks.

    Returns `(work, restored, skipped, synced)`. `synced` holds the slots this run only repaired on the
    party faces (the roster value was intact but a loadout/deck face still said '0').
    """
    from jp_equip_grow import ensure_equipment_floor  # noqa: PLC0415 - shared floor rule

    work = _clone(data)
    roster = {str(unit.get('instance_id') or ''): unit
              for unit in (work.get('roster') or []) if isinstance(unit, dict)}
    left = {iid: int(n) for iid, n in caps.items()}
    restored, skipped, synced = [], [], []
    for (uid, field, slot), cand in cands.items():
        iid = cand['id']
        unit = roster.get(uid)
        if unit is None:
            skipped.append({'unit': uid, 'field': field, 'slot': slot, 'id': iid,
                            'source': cand['source'], 'reason': 'unit_missing'})
            continue
        eq = unit.get(field)
        if not isinstance(eq, dict):
            # Never invent a face the unit does not have (`shift_equipment` on a pre-shift unit).
            skipped.append({'unit': uid, 'field': field, 'slot': slot, 'id': iid,
                            'source': cand['source'], 'reason': 'no_field'})
            continue
        current = str(eq.get(slot) or '')
        if current not in ('', '0'):
            # L-3: the roster slot is intact, but `party_load` prefers the loadout face, so a face that
            # still says '0' brings the empty slot back at the next party load. Copy the value the player
            # ALREADY has -- never the candidate, which would change what is worn. The wire string stays
            # client-owned (plan §2.3); only the server-side loadout/deck faces are written.
            if _id_ok(current, equips, customs):
                synced.append({'unit': uid, 'field': field, 'slot': slot, 'id': current,
                               'faces': _sync_faces(work, uid, field, slot, current)})
            skipped.append({'unit': uid, 'field': field, 'slot': slot, 'id': iid,
                            'source': cand['source'], 'reason': 'slot_filled'})
            continue
        # L-2 (deliberate): a candidate that needs a copy the pre-accident snapshot never shows as owned
        # is dropped (`quantity_cap`), not restored. Under-paying one replaceable slot is recoverable by
        # the player; over-paying hands out a duplicate, which this hotfix must never do.
        if left.get(iid, 0) <= 0:
            skipped.append({'unit': uid, 'field': field, 'slot': slot, 'id': iid,
                            'source': cand['source'], 'reason': 'quantity_cap'})
            continue
        if len(restored) >= MAX_RESTORED:
            skipped.append({'unit': uid, 'field': field, 'slot': slot, 'id': iid,
                            'source': cand['source'], 'reason': 'run_cap'})
            continue
        eq[slot] = iid
        left[iid] -= 1
        restored.append({'unit': uid, 'field': field, 'slot': slot, 'id': iid,
                         'source': cand['source'], 'faces': _sync_faces(work, uid, field, slot, iid)})
    if not restored:
        return work, [], skipped, synced
    # A crafted item is not a bag item: the inventory floor only exists for master equipment.
    ensure_equipment_floor(work, {iid: n for iid, n in Counter(rec['id'] for rec in restored).items()
                                  if not (customs and iid in customs)})
    return work, restored, skipped, synced


def _verify(work, restored, equips: dict, caps: dict, customs=None) -> list:
    """Re-read every slot this run wrote; any mismatch rejects the whole change."""
    problems = []
    if not isinstance(work, dict):
        return ['not_a_save']
    roster = {str(unit.get('instance_id') or ''): unit
              for unit in (work.get('roster') or []) if isinstance(unit, dict)}
    for rec in restored:
        iid = rec['id']
        if not _id_ok(iid, equips, customs):
            problems.append('master_missing:%s' % (iid,))
        unit = roster.get(rec['unit'])
        if not isinstance(unit, dict) or rec['field'] not in unit:
            problems.append('field_created:%s/%s' % (rec['unit'], rec['field']))
            continue
        eq = unit.get(rec['field'])
        if not isinstance(eq, dict) or str(eq.get(rec['slot']) or '') != iid:
            problems.append('slot_not_written:%s/%s[%s]' % (rec['unit'], rec['field'], rec['slot']))
    for iid, n in Counter(rec['id'] for rec in restored).items():
        if int(n) > int(caps.get(iid, 0)):
            problems.append('quantity_cap:%s' % (iid,))
    bag = _bag_owners(work)
    for iid, n in Counter(rec['id'] for rec in restored).items():
        if customs and iid in customs:
            continue                  # crafted items are served from their definition, not the bag
        if int(bag.get(iid, 0)) < int(n):
            problems.append('floor_missing:%s' % (iid,))
    problems.extend(_custom_share_problems(work, customs, [rec['id'] for rec in restored]))
    return problems


def _custom_share_problems(work, customs, ids=None) -> list:
    """M1: one crafted object is one object -- no more than one roster unit may wear it.

    The roster is the owner count (`_roster_owners` takes one unit's normal/shift faces as one copy);
    the party register and the decks are copies of the same unit, so counting them would duplicate.
    """
    if not customs:
        return []
    worn = _roster_owners(work)
    out = []
    for iid in (customs if ids is None else ids):
        iid = str(iid)
        if iid not in customs:
            continue
        if int(worn.get(iid, 0)) > 1:
            out.append('custom_shared:%s' % (iid,))
    return out


def _backup_pre_recovery(state_dir: str, state_file: str = '') -> str:
    """Keep the pre-recovery save as an ordinary account backup so the sidebar restore can roll back."""
    state_file = state_file or _state_file()
    if not state_file or not os.path.isfile(state_file):
        return ''
    backups = os.path.join(state_dir, 'backups')
    try:
        os.makedirs(backups, exist_ok=True)
        dst = os.path.join(backups, 'campaign-%d.json' % time.time_ns())
        with open(state_file, 'rb') as src, open(dst, 'wb') as out:
            while True:
                chunk = src.read(65536)
                if not chunk:
                    break
                out.write(chunk)
        return dst
    except OSError as exc:
        print('state: equip recovery backup skipped (%r)' % (exc,), flush=True)
        return ''


def _write_report(state_dir: str, now: datetime, report: dict) -> str:
    folder = os.path.join(state_dir, REPORT_DIRNAME)
    try:
        os.makedirs(folder, exist_ok=True)
        path = os.path.join(folder, 'equip-recovery-%s.json' % now.strftime('%Y%m%dT%H%M%SZ'))
        tmp = path + '.tmp'
        with open(tmp, 'w', encoding='utf-8') as fh:
            json.dump(report, fh, ensure_ascii=False, indent=1)
        os.replace(tmp, path)
        return path
    except OSError as exc:
        print('state: equip recovery report skipped (%r)' % (exc,), flush=True)
        return ''


def run(data, equips: dict, valid_cids=None, *, state_file: str = '', now=None,
        band_min=None, custom_ok=None) -> int:
    """Recover empty slots and lost crafted items once per save; never raises.

    Returns the number of restored slots. `band_min` is the band-coverage floor the master must reach
    (`EQUIP_BAND_MIN_ROWS` by default); the unit tests set it to 0 for their two-row toy masters.
    `custom_ok(cid, rec) -> (ok, reason)` is the engine's live-master rule for a crafted item; without it a
    conservative rule (base item served right now) is used.
    """
    try:
        return _run(data, equips, valid_cids, state_file=state_file, now=now, band_min=band_min,
                    custom_ok=custom_ok)
    except Exception as exc:  # noqa: BLE001 - a recovery attempt must never block the boot
        print('state: equip recovery aborted (%r)' % (exc,), flush=True)
        return 0


def _record(data, block: dict) -> None:
    data[RECOVERY_KEY] = block


def _apply_customs(work: dict, found: dict, now_ts: int) -> tuple[list, bool]:
    """Write the crafted definitions a pass rebuilt; park what the masters cannot serve yet.

    Returns `(restored, parked)`. `parked` is True when a rejected definition was moved into
    `exvius_equip_grow.custom_quarantine`, which the engine revives on a later boot once the base/ability
    master carries it again -- a definition is never dropped.
    """
    customs_new = found.get('customs') or {}
    rejected = found.get('rejected') or {}
    if not customs_new and not rejected:
        return [], False
    eg = work.get('exvius_equip_grow')
    if not isinstance(eg, dict):
        eg = work['exvius_equip_grow'] = {}
    customs = eg.get(CUSTOM_KEY)
    if not isinstance(customs, dict):
        customs = eg[CUSTOM_KEY] = {}
    restored = []
    for cid, item in customs_new.items():
        rec = copy.deepcopy(item.get('rec'))
        if not isinstance(rec, dict):
            continue
        customs[cid] = rec
        restored.append({'custom': cid, 'base': str(rec.get('base_item_id') or ''),
                         'abilities': str(rec.get('ex_learn') or ''), 'source': item.get('source')})
    parked = False
    if rejected:
        quarantine = eg.get(CUSTOM_QUARANTINE_KEY)
        if not isinstance(quarantine, dict):
            quarantine = eg[CUSTOM_QUARANTINE_KEY] = {}
        for cid, item in rejected.items():
            if cid in customs or cid in quarantine:
                continue
            rec = copy.deepcopy(item.get('rec'))
            if not isinstance(rec, dict):
                continue
            quarantine[cid] = {'rec': rec, 'reason': str(item.get('reason') or ''), 'at': now_ts,
                               'source': str(item.get('source') or '')}
            parked = True
            print('state: custom equip %s kept in quarantine (%s) -- not deleted'
                  % (cid, item.get('reason')), flush=True)
    return restored, parked


def _has_custom_evidence(data) -> bool:
    """Cheap: does this save show that a crafted item ever existed?

    Without any trace (no `custom_seq`, no definition, no crafted id in a slot or in `jp_orphan_equipment`)
    there is nothing to look for, so the pass must not pay a backup scan (and must not spend a budget).
    """
    if not isinstance(data, dict):
        return False
    eg = data.get('exvius_equip_grow')
    if isinstance(eg, dict):
        if eg.get(CUSTOM_KEY) or eg.get(CUSTOM_QUARANTINE_KEY):
            return True
        if isinstance(eg.get('run'), dict):
            return True
        try:
            if int(eg.get('custom_seq') or 0) > 0:
                return True
        except (TypeError, ValueError):
            pass
    for _uid, _field, _slot, val in _iter_equipment(data):
        if _is_custom_id(val):
            return True
    for rec in data.get(ORPHAN_EQUIP_KEY) or []:
        if isinstance(rec, dict) and _is_custom_id(rec.get('id')):
            return True
    return False


def _run(data, equips: dict, valid_cids, *, state_file: str = '', now=None, band_min=None,
         custom_ok=None) -> int:
    if not isinstance(data, dict):
        return 0
    flag = data.get(RECOVERY_KEY)
    flag = flag if isinstance(flag, dict) else {}
    slots_done = bool(flag.get('ran_at'))
    custom_done = bool(flag.get('custom_ran_at'))
    if slots_done and custom_done:
        return 0
    attempts = int(flag.get('attempts') or 0)
    custom_attempts = int(flag.get('custom_attempts') or 0)
    timeout = time.monotonic() + BOOT_BUDGET_SECONDS
    now = now or datetime.now(timezone.utc)
    state_file = state_file or _state_file()
    if not equips:
        print('state: equip recovery skipped -- no F_EQUIP_ITEM_MST rows (pack incomplete)', flush=True)
        return 0
    if state_file and not os.path.isfile(state_file):
        # A fresh account: the save is still being created, there is nothing to repair and no evidence.
        return 0
    state_dir = _jp_state_dir(state_file)
    report = {'version': RECOVERY_VERSION, 'accident': _iso(ACCIDENT_UTC), 'ran_at': _iso(now),
              'restored': [], 'custom_restored': [], 'skipped': [], 'sources': [],
              'state_dir': state_dir, 'state_file': state_file}
    if not state_dir:
        print('state: equip recovery skipped -- not an app state folder (no campaign.json next to %s)'
              % (state_file or '<STATE_FILE unset>',), flush=True)
        report['skipped'].append({'reason': 'no_state_dir', 'state_file': state_file})
        return 0
    empty = [key for key in _iter_equipment(data) if key[3] in ('', '0')]

    # H-1: a master that carries only part of the band (rev17: 187 of 586 rows) rejects every candidate as
    # an unknown id. Recording the flag there would restore nothing and never try again, even after a good
    # pack arrives -- the one recovery chance would be spent on a broken pack. Report it and write nothing.
    # The check is a row count over the served table, so a boot on such a pack costs nothing extra.
    if master_incomplete(equips, band_min):
        need = int(EQUIP_BAND_MIN_ROWS if band_min is None else band_min)
        detail = '%d/%d band rows' % (band_rows(equips), need)
        print('state: equip recovery skipped -- equipment master incomplete (%s); a good pack retries'
              % (detail,), flush=True)
        report['skipped'].append({'reason': 'masters_incomplete', 'detail': detail})
        if empty:
            report['report'] = _write_report(state_dir, now, report)
        return 0

    # Everything is applied to a clone: a failed pass must not touch the save (custom definitions included).
    work = _clone(data)
    sources: list = []
    restored_customs: list = []
    parked_customs = False
    custom_truncated = False
    custom_scan = not custom_done and _has_custom_evidence(data)
    if custom_scan:
        found_customs = _collect_customs(state_dir, data, equips,
                                         custom_ok or _default_custom_ok(equips), timeout)
        custom_truncated = bool(found_customs['truncated'])
        sources.extend(found_customs['sources'])
        restored_customs, parked_customs = _apply_customs(work, found_customs, int(time.time()))
        for rec in restored_customs:
            print('state: recovered custom equip %s (base %s, abilities %r) from %s'
                  % (rec['custom'], rec['base'], rec['abilities'], rec['source']), flush=True)
    customs = {cid for cid, _rec in _iter_customs(work)}

    cands: dict = {}
    caps: dict = {}
    restored: list = []
    skipped: list = []
    synced: list = []
    truncated = False
    blocked: list = []
    notes: list = []
    # A hotfix2-flagged save already had its slot pass; it still needs the slots that wore a crafted item
    # this run just brought back, and the backup/request evidence names them.
    if empty and (not slots_done or restored_customs):
        holdings = _holdings(data)
        found = _candidates(state_dir, work, equips, timeout, customs=customs)
        cands = found['cands']
        sources.extend(found['sources'])
        truncated = bool(found['truncated'])
        blocked = sorted(found['blocked'])
        if blocked:
            # An in-band id the (row-complete) master does not ship: the band is 821 ids and the good pack
            # carries 586, so evidence from another data revision can name one the pack never has. The
            # candidates that ARE served still get applied; only the flag is withheld so a pack that gains
            # the row is retried -- with the attempt counter as the stop (M-1), because otherwise every boot
            # would pay the scan for an id that will never exist.
            print('state: equip recovery partial -- master lacks in-band %s'
                  % (', '.join(blocked[:8]),), flush=True)
            notes.append({'reason': 'masters_incomplete', 'detail': 'master lacks ' + ','.join(blocked[:8])})
        for iid in {cand['id'] for cand in cands.values()}:
            if iid in customs:
                # M1: a crafted object cannot be worn twice. The budget is what is left after the
                # copies the current save already wears (roster units only, never its copies).
                caps[iid] = max(0, 1 - int(_roster_owners(work).get(iid, 0)))
            else:
                caps[iid] = max(1, int(found['observed'].get(iid, 0)), int(holdings.get(iid, 0)))
        # M-1: a spent budget must not throw away candidates already found. One slot restored now is one
        # slot the player gets back; the scan may simply have more to add on a later boot.
        if cands:
            work, restored, skipped, synced = _apply(work, cands, equips, caps, customs=customs)
    report['sources'] = sources
    report['skipped'] = notes + skipped
    if synced:
        report['synced'] = synced
        for rec in synced:
            if rec['faces']:
                print('state: re-synced equipment %s for unit %s %s[%s] on %s'
                      % (rec['id'], rec['unit'], rec['field'], rec['slot'], ', '.join(rec['faces'])),
                      flush=True)
    problems = _verify(work, restored, equips, caps, customs=customs) if restored else []
    if problems:
        print('state: equip recovery rejected (%s) -- save left untouched' % (', '.join(problems),),
              flush=True)
        report['skipped'] = skipped + [{'reason': 'validation_failed', 'detail': problems}]
        report['report'] = _write_report(state_dir, now, report)
        return 0

    block = {'version': RECOVERY_VERSION, 'restored': restored[:MAX_SAVE_ENTRIES],
             'custom_restored': restored_customs[:MAX_SAVE_ENTRIES],
             'skipped': skipped[:MAX_SAVE_ENTRIES], 'sources': sources}
    if not custom_done:
        if not custom_scan:
            # No crafted item ever existed here: nothing to scan, mark the phase and move on.
            block['custom_ran_at'] = _iso(now)
            block['custom_attempts'] = custom_attempts
        elif custom_truncated:
            custom_attempts += 1
            block['custom_attempts'] = custom_attempts
            if custom_attempts >= BOOT_ATTEMPTS_MAX:
                block['custom_ran_at'] = _iso(now)
                print('state: custom equip recovery stopped retrying -- time budget (%d boot(s))'
                      % (custom_attempts,), flush=True)
            else:
                print('state: custom equip recovery partial -- time budget (attempt %d/%d), a later boot '
                      'continues' % (custom_attempts, BOOT_ATTEMPTS_MAX), flush=True)
        else:
            block['custom_ran_at'] = _iso(now)
            block['custom_attempts'] = custom_attempts
    else:
        block['custom_ran_at'] = flag.get('custom_ran_at')
        if flag.get('custom_attempts') is not None:
            block['custom_attempts'] = flag['custom_attempts']

    if slots_done:
        block['ran_at'] = flag.get('ran_at')
        block['attempts'] = attempts
    elif not empty or (not truncated and not blocked):
        block['ran_at'] = _iso(now)
        block['attempts'] = attempts
    else:
        # M-1: something kept the pass from finishing (the evidence scan ran out of the boot budget, or the
        # master lacks an in-band id). Keep what was applied, count the attempt, and let a later boot
        # continue -- but only BOOT_ATTEMPTS_MAX times, so a save that can never finish stops paying 3 s
        # on every start instead of deferring forever.
        attempts += 1
        block['attempts'] = attempts
        block['reason'] = 'time_budget_exhausted' if truncated else 'masters_incomplete'
        if attempts >= BOOT_ATTEMPTS_MAX:
            block['ran_at'] = _iso(now)
            print('state: equip recovery stopped retrying -- %s (%d boot(s))'
                  % (block['reason'], attempts), flush=True)
        else:
            print('state: equip recovery partial -- %s (attempt %d/%d), a later boot continues'
                  % (block['reason'], attempts, BOOT_ATTEMPTS_MAX), flush=True)

    if restored:
        for rec in restored:
            print('state: recovered equipment %s for unit %s %s[%s] from %s'
                  % (rec['id'], rec['unit'], rec['field'], rec['slot'], rec['source']), flush=True)
    if restored or restored_customs or parked_customs:
        report['backup'] = _backup_pre_recovery(state_dir, state_file)
    report['restored'] = restored
    report['custom_restored'] = restored_customs

    if restored or synced or restored_customs or parked_customs:
        work[RECOVERY_KEY] = block
        data.clear()
        data.update(work)
    else:
        _record(data, block)
    if valid_cids is not None and restored_customs:
        # The engine's caller uses this set for the orphan-equipment pass and the coherence check: a crafted
        # item this pass brought back must be a known id there, or its slot would be emptied again.
        valid_cids.update(rec['custom'] for rec in restored_customs)

    if report['restored'] or report['skipped'] or synced or restored_customs or parked_customs:
        report['report'] = _write_report(state_dir, now, report)
    if report['restored']:
        print('state: equip recovery restored %d slot(s)' % (len(report['restored']),), flush=True)
    return len(report['restored'])

