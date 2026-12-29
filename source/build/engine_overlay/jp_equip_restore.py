"""Manual "장비 복구": rebuild crafted (`equip grow`) items and the slots that wore them.

The v0.2.3 rev17 pack emptied equipment slots and hotfix2's `_normalise` deleted every custom
definition it could not resolve (base or ability row missing). Nothing in the save records what was
lost, but the device still holds the evidence, and the account panel offers a button that rebuilds:

  1. the definition -- first from a pre-accident backup / account copy (verbatim, byte for byte),
     then by replaying the equip-grow request log (`state/requests/*.json`). A start request names the
     base weapon (`jQsE54Iz.J1YX9kmM`), the mission-end request names the custom id the server issued,
     and each ability fix (`YEFfeo27`) names the gained ability, the replaced slot index and the
     finish / keep-before choice. Replaying them in log order reproduces the record the engine itself
     writes (`jp_equip_grow.tfa_start` -> `handle_fix` -> `_finish_run`);
  2. the slot that wore it -- with `jp_equip_recover`'s sources and safety rules, widened so a crafted
     id the save now defines counts as served (it never has a master row).

The account panel's 「장비 복구」 tab asks first (`preview`: the same evidence pass, no write and no
backup) and lists every definition and every empty slot it could rebuild; the player ticks what to keep
and the apply gets exactly those keys. A ticked slot always pulls in the definition it wears (enforced
here as well as in the page), a key whose grounds vanished is reported as skipped, and anything left
unticked simply reappears on the next preview.

Everything is applied to a clone and checked by the engine's own `state_coherence_issues`; the caller
backs up the save and commits only the verified result. The pass is idempotent: an existing definition
is never touched, a restored slot is no longer empty, and nothing is handed out twice -- there is no
one-shot flag, so the tab can be used again at any time.
"""
from __future__ import annotations

import hashlib
import json
import os
import time
from datetime import datetime, timezone

import jp_equip_grow as grow
import jp_equip_recover as rec

MISSION_NODE = 'jQsE54Iz'
END_NODE = '09HRWXDf'
FIX_NODE = 'YEFfeo27'

MAX_REQUEST_FILES = 8000
MAX_REQUEST_BYTES = 128 * 1024 * 1024
MAX_REQUEST_FILE_BYTES = 8 * 1024 * 1024
# The evidence pass walks thousands of captures on a cold device: reading them twice (preview, then the
# apply a moment later) is what made the apply run out of time. The preview's evidence is cached and the
# apply reuses it while the save is unchanged, so the budget below only ever covers one cold scan.
BUDGET_SECONDS = 10.0
REQUEST_HEAD_BYTES = 2048
DEFAULT_MAX_FLOOR = 10

FIELD_LABELS = {'equipment': '장비', 'shift_equipment': '전환 장비'}
NAME_FIELD = 'G4L0YIB2'
RECORD_KEYS = ('base_item_id', 'ex_learn', 'before_ex_learn')


def _now_iso() -> str:
    return datetime.now(timezone.utc).strftime('%Y-%m-%dT%H:%M:%SZ')


def _map_cid(cid) -> str:
    """Legacy crafted ids (1_000_000_000 band) were remapped to 1_520_000_000 by the engine."""
    text = str(cid or '')
    if grow._is_legacy_custom_id(text):
        mapped, _ = grow._remap_legacy_custom_id(text)
        return str(mapped)
    return text


def _record(base='', ex='', before='') -> dict:
    """Exactly the three fields `_finish_run`/`tfa_start` write, in the engine's key order."""
    return {'base_item_id': str(base or ''), 'ex_learn': str(ex or ''), 'before_ex_learn': str(before or '')}


def _plaintext(raw: bytes):
    try:
        obj = json.loads(raw)
    except ValueError:
        return None
    if not isinstance(obj, dict):
        return None
    text = obj.get('plaintext')
    if not isinstance(text, str) or not text:
        return None
    try:
        return json.JSONDecoder().raw_decode(text)[0]
    except ValueError:
        return None


def _events(state_dir: str, ps, deadline: float):
    """Equip-grow requests in log order, reduced to `(kind, payload)`.

    Names carry a local wall-clock stamp (`YYYYmmddTHHMMSS_NNNN.json`) and sort chronologically, which
    is the order the engine saw them in. Every capture names its node in the first two kilobytes, so the
    cheap pre-filter reads only that much: a file naming no node this pass reads is skipped without
    reading (or parsing) the rest.
    """
    folder = os.path.join(state_dir, 'requests')
    try:
        names = sorted(name for name in os.listdir(folder) if name.endswith('.json'))
    except OSError:
        return [], False
    out = []
    read = 0
    truncated = False
    for name in names[:MAX_REQUEST_FILES]:
        if time.monotonic() > deadline:
            truncated = True
            break
        path = os.path.join(folder, name)
        try:
            size = os.path.getsize(path)
        except OSError:
            continue
        if size > MAX_REQUEST_FILE_BYTES:
            continue
        if read >= MAX_REQUEST_BYTES:
            truncated = True
            break
        read += size
        raw = _capture(path)
        if raw is None:
            continue
        payload = _plaintext(raw)
        if not isinstance(payload, dict):
            continue
        node = _first(payload.get(FIX_NODE))
        if isinstance(node, dict):
            out.append(('fix', node))
            continue
        node = _first(payload.get(MISSION_NODE))
        if not isinstance(node, dict):
            continue
        if payload.get(END_NODE) is not None:
            out.append(('end', str(node.get('J1YX9kmM') or '')))
            continue
        mid = str(node.get('qo3PECw6') or '')
        base = str(node.get('J1YX9kmM') or '')
        if base and _is_grow_mission(ps, mid):
            out.append(('start', (mid, base)))
    return out, truncated


# The endpoints this pass reads: equip grow (start/end/fix) and the unit-equip log the slot pass reads.
ENDPOINT_KEYS = tuple(node.encode('ascii')
                      for node in (MISSION_NODE, END_NODE, FIX_NODE, 'pB3st6Tg'))


def _capture(path: str):
    """The whole capture when its endpoint names a node this pass reads, else None.

    The node keys sit in the first two kilobytes (measured over the device log: 297–1298 bytes, the
    header and endpoint blocks come first), so a small read rules out the thousands of unrelated
    captures a full log holds before their plaintext is parsed.
    """
    try:
        with open(path, 'rb') as fh:
            head = fh.read(REQUEST_HEAD_BYTES)
            if not any(key in head for key in ENDPOINT_KEYS):
                return None
            return head + fh.read()
    except OSError:
        return None


def _fingerprint(data) -> str:
    """A stable digest of the save the evidence was collected for (`''` when it cannot be hashed)."""
    try:
        raw = json.dumps(data, sort_keys=True, ensure_ascii=False, default=str)
    except (TypeError, ValueError):
        return ''
    return hashlib.sha256(raw.encode('utf-8', 'ignore')).hexdigest()


# One entry per state folder: the last preview's evidence, reused by the apply that follows it.
_EVIDENCE_CACHE: dict = {}


def _cached_evidence(state_dir: str, fingerprint: str):
    entry = _EVIDENCE_CACHE.get(state_dir)
    if isinstance(entry, dict) and fingerprint and entry.get('fingerprint') == fingerprint:
        return entry
    return None


def _remember_evidence(state_dir: str, fingerprint: str, found: dict, events: list,
                       truncated: bool, slots: dict | None = None) -> dict:
    _EVIDENCE_CACHE.clear()
    entry = {'fingerprint': fingerprint, 'found': found, 'events': events,
             'truncated': bool(truncated), 'slots': dict(slots or {})}
    _EVIDENCE_CACHE[state_dir] = entry
    return entry


def _first(rows):
    if isinstance(rows, list):
        return rows[0] if rows and isinstance(rows[0], dict) else None
    return rows if isinstance(rows, dict) else None


def _is_grow_mission(ps, mission_id: str) -> bool:
    try:
        return bool(grow._is_equip_grow_mission(ps, mission_id))
    except Exception:  # noqa: BLE001 - a master without the area means "not this event"
        return False


def _max_floor(ps, mission_id: str, cache: dict) -> int:
    if mission_id not in cache:
        floor = DEFAULT_MAX_FLOOR
        try:
            loc = grow._locate_floor(ps, mission_id)
            if loc:
                floor = int(loc[2])
        except Exception:  # noqa: BLE001
            floor = DEFAULT_MAX_FLOOR
        cache[mission_id] = floor
    return cache[mission_id]


def replay(ps, events, known: dict, chains: dict | None = None) -> dict:
    """Rebuild the custom records the log proves the engine created.

    Mirrors `jp_equip_grow`: a fresh run writes `{base_item_id, '', ''}` and takes the cid the server
    issues (observed in the mission-end request); a pick in the `pick` phase rewrites `ex_learn`; the
    finish either keeps the final slots (and empties `before_ex_learn`) or, when no ability remains,
    deletes the record and returns the base item -- which is why a deleted record is NOT a loss and is
    not restored. `known` holds the definitions the save/backup already has (read-only context: a run
    may continue on an existing cid).

    `chains` (optional, filled in place) records how far each cid's replay chain actually reaches:
    `{'end': bool, 'fix': bool}`. A cid the server issued (end) AND that received a fix is a complete
    chain -- the engine itself performed it -- which is what the M2 account check needs below.
    """
    drafts: dict = {}
    floor_cache: dict = {}
    marks: dict = chains if isinstance(chains, dict) else {}
    run = None

    def lookup(cid: str):
        if cid in drafts:
            return drafts[cid]
        src = known.get(cid)
        return _record(src.get('base_item_id', ''), src.get('ex_learn', ''), src.get('before_ex_learn', '')) \
            if isinstance(src, dict) else None

    def ensure(cid: str, base: str, ex: str, before: str) -> dict:
        if cid not in drafts:
            drafts[cid] = _record(base, ex, before)
        return drafts[cid]

    for kind, payload in events:
        if kind == 'start':
            mid, base = payload
            if grow._is_custom_id(base):
                src = lookup(base)
                if src is None:
                    run = None            # a crafted base we cannot resolve: do not guess
                    continue
                run = {'cid': base, 'base': str(src.get('base_item_id') or ''),
                       'ex': str(src.get('ex_learn') or ''),
                       'before': str(src.get('before_ex_learn') or ''),
                       'phase': 'floor', 'next_floor': 1, 'max_floor': _max_floor(ps, mid, floor_cache)}
            else:
                run = {'cid': None, 'base': base, 'ex': '', 'before': '',
                       'phase': 'floor', 'next_floor': 1, 'max_floor': _max_floor(ps, mid, floor_cache)}
            continue

        if kind == 'end':
            cid = _map_cid(payload)
            if not cid:
                continue
            if run is not None and run.get('cid') is None:
                # The start request named the base but not the id; the server issued it here.
                run['cid'] = cid
                run['ex'] = str(ensure(cid, run['base'], '', '').get('ex_learn') or '')
                run['before'] = ''
            elif run is None or run.get('cid') != cid:
                src = lookup(cid)
                if src is None:
                    continue
                run = {'cid': cid, 'base': str(src.get('base_item_id') or ''),
                       'ex': str(src.get('ex_learn') or ''),
                       'before': str(src.get('before_ex_learn') or ''),
                       'phase': 'floor', 'next_floor': 1, 'max_floor': DEFAULT_MAX_FLOOR}
            if run is not None and run.get('cid') == cid:
                marks.setdefault(cid, {})['end'] = True
            run['phase'] = 'pick'
            run['next_floor'] = int(run.get('next_floor', 1)) + 1
            continue

        # fix
        node = payload
        raw_cid = str(node.get('J1YX9kmM') or '')
        cid = _map_cid(raw_cid.partition(':')[2] if ':' in raw_cid else raw_cid)
        if not cid or not grow._is_custom_id(cid):
            continue
        gain, remove, finish, keep_before = grow.parse_fix(node)
        if run is None or run.get('cid') != cid:
            if run is not None and run.get('cid') is None:
                run['cid'] = cid          # the end request was not logged; this fix names the run
                run['ex'] = str(ensure(cid, run['base'], '', '').get('ex_learn') or '')
                run['before'] = ''
                run['phase'] = 'pick'
            else:
                src = lookup(cid)
                if src is None:
                    continue
                run = {'cid': cid, 'base': str(src.get('base_item_id') or ''),
                       'ex': str(src.get('ex_learn') or ''),
                       'before': str(src.get('before_ex_learn') or ''),
                       'phase': 'pick', 'next_floor': 1, 'max_floor': DEFAULT_MAX_FLOOR}
                run['phase'] = 'pick'
        if run.get('cid') == cid:
            marks.setdefault(cid, {})['fix'] = True
        if run.get('phase') == 'pick':
            target = ensure(cid, run['base'], run['ex'], run['before'])
            slots = grow.parse_slots(target.get('ex_learn'))
            if gain:
                slots = grow.apply_pick(slots, gain, remove)
            formatted = grow.format_slots(slots)
            run['ex'] = formatted
            target['ex_learn'] = formatted
            run['phase'] = 'floor'
        if finish or int(run.get('next_floor', 1)) > int(run.get('max_floor', DEFAULT_MAX_FLOOR)):
            final = run['before'] if keep_before else run['ex']
            if not any(grow.parse_slots(final)):
                drafts.pop(cid, None)     # `_finish_run` deleted it and gave the base item back
            else:
                target = ensure(cid, run['base'], final, '')
                target['ex_learn'] = final
                target['before_ex_learn'] = ''
            run = None

    return {cid: rec for cid, rec in drafts.items() if cid not in known}


def _unit_name(ps, work, uid: str) -> str:
    for unit in work.get('roster') or []:
        if not isinstance(unit, dict) or str(unit.get('instance_id') or '') != uid:
            continue
        mid = str(unit.get('master_id') or unit.get('unit_id') or '')
        try:
            row = ps.unit_mst(mid) if mid else {}
        except Exception:  # noqa: BLE001
            row = {}
        return str((row or {}).get(NAME_FIELD) or mid or uid)
    return uid


def _item_name(equips: dict, iid: str) -> str:
    row = equips.get(str(iid)) if isinstance(equips, dict) else None
    return str((row or {}).get(NAME_FIELD) or iid)


def _ability_names(ps, text: str) -> list:
    table = None
    names = []
    for ability in grow.parse_slots(text):
        if not ability:
            continue
        if table is None:
            try:
                table = grow._ability_table(ps) or {}
            except Exception:  # noqa: BLE001
                table = {}
        row = table.get(str(ability)) or {}
        names.append(str(row.get(NAME_FIELD) or ability))
    return names


def _undefined_customs(work) -> list:
    defined = {str(cid) for cid in (work.get('exvius_equip_grow') or {}).get('custom', {})} \
        if isinstance(work.get('exvius_equip_grow'), dict) else set()
    out = []
    for uid, field, slot, value in rec._iter_equipment(work):
        if grow._is_custom_id(value) and str(value) not in defined:
            out.append({'unit': uid, 'field': field, 'slot': slot, 'id': str(value)})
    return out


def _undefined_rows(ps, work) -> list:
    return [dict(row, unit_name=_unit_name(ps, work, row['unit']),
                 field_label=FIELD_LABELS.get(row['field'], row['field']))
            for row in _undefined_customs(work)]


def _custom_key(cid) -> str:
    return 'custom:%s' % (cid,)


def _slot_key(unit, field, slot) -> str:
    return 'slot:%s:%s:%s' % (unit, field, slot)


def _selection_keys(selection):
    """`None` means "everything the preview offered"; a list holds the keys the player ticked."""
    if selection is None:
        return None
    keys = set()
    for raw in selection or []:
        text = str(raw or '').strip()
        if text:
            keys.add(text)
    return keys


SKIP_REASONS = {
    'unit_missing': '캐릭터를 찾을 수 없습니다.',
    'no_field': '이 캐릭터에는 해당 장비 칸이 없습니다.',
    'slot_filled': '이미 다른 장비가 장착되어 있습니다.',
    'quantity_cap': '보유 수량 기록이 없어 중복 지급을 피하려고 건너뛰었습니다.',
    'run_cap': '한 번에 복구할 수 있는 개수를 넘었습니다.',
}
BUDGET_SKIP_REASON = '기록 확인 시간이 부족했습니다. 「기록에서 찾기」를 다시 눌러 주세요.'
STALE_SKIP_REASON = '이미 복구되었거나 기기 기록에서 찾을 수 없습니다.'


def _parse_custom_seq(eg):
    if not isinstance(eg, dict):
        return 0
    raw = eg.get('custom_seq')
    if isinstance(raw, bool):
        return 0
    try:
        val = int(raw or 0)
    except (TypeError, ValueError, OverflowError):
        return 0
    return max(0, val)


def _plan(data, state_file: str = '', deadline: float | None = None):
    """Collect the evidence once, writing nothing: the definitions and slots this device still proves.

    The preview and the apply both run through here, so the list the player ticks is re-computed from the
    same evidence a moment later -- and a key whose grounds disappeared is reported, not forced.
    """
    report = {
        'ok': True,
        'preview': False,
        'restored_customs': [],
        'restored_slots': [],
        'pending': [],
        'undefined': [],
        'skipped': [],
        'sources': [],
        'changed': False,
        'restart_required': False,
        'truncated': False,
        'evidence': 'scan',
        'message': '',
        'at': _now_iso(),
    }
    if not isinstance(data, dict):
        report['ok'] = False
        report['message'] = '세이브를 읽을 수 없습니다.'
        return None, report

    import player_state as ps  # noqa: PLC0415 - bound by the game main()

    state_dir = rec._jp_state_dir(state_file or rec._state_file())
    if not state_dir:
        report['ok'] = False
        report['message'] = '앱 상태 폴더를 찾을 수 없습니다.'
        return None, report
    equips = grow._equip_table(ps)
    if not equips:
        report['ok'] = False
        report['message'] = '장비 마스터를 읽을 수 없습니다(데이터팩 불완전). 나중에 다시 시도해 주세요.'
        return None, report

    when = time.monotonic()
    deadline = deadline or (when + BUDGET_SECONDS)

    # The apply a moment later asks the same question of the same save: reuse the evidence the preview
    # already collected instead of walking the whole request log a second time. A different save (the
    # engine wrote one, the account switched) or a scan the budget cut short is scanned afresh.
    fingerprint = _fingerprint(data)
    cached = _cached_evidence(state_dir, fingerprint)
    report['evidence'] = 'cache' if cached is not None else 'scan'

    work = rec._clone(data)
    eg = work.get('exvius_equip_grow')
    if not isinstance(eg, dict):
        eg = work['exvius_equip_grow'] = {}
    customs = eg.get('custom')
    if not isinstance(customs, dict):
        customs = eg['custom'] = {}
    known = {str(cid): rec_d for cid, rec_d in customs.items() if isinstance(rec_d, dict)}
    quarantine = eg.get(rec.CUSTOM_QUARANTINE_KEY)
    if isinstance(quarantine, dict):
        for cid, entry in quarantine.items():
            body = entry.get('rec') if isinstance(entry, dict) else entry
            if isinstance(body, dict):
                known.setdefault(_map_cid(cid), body)

    # 1. Pre-accident backups / the active account copy: the engine's own records, verbatim.
    # 2. The request log, replayed in order (a backup record, when there is one, wins).
    if cached is not None:
        found = cached['found']
        events, truncated = cached['events'], bool(cached['truncated'])
    else:
        found = rec._collect_customs(state_dir, data, equips, grow._custom_validator(ps, equips),
                                     deadline)
        events, truncated = _events(state_dir, ps, deadline)
    truncated = bool(truncated or found.get('truncated'))
    report['truncated'] = truncated
    report['sources'].extend(found['sources'])
    merged: dict = {}
    for cid, item in (found.get('customs') or {}).items():
        cid = _map_cid(cid)
        body = item.get('rec')
        if not isinstance(body, dict) or cid in known or cid in merged:
            continue
        merged[cid] = {'rec': body, 'source': str(item.get('source') or '')}
    for cid, item in (found.get('rejected') or {}).items():
        if _map_cid(cid) in known:
            continue
        report['pending'].append({'key': _custom_key(_map_cid(cid)), 'cid': _map_cid(cid),
                                  'reason': str(item.get('reason') or ''),
                                  'source': str(item.get('source') or '')})

    if truncated:
        report['pending'].append({'key': '', 'cid': '',
                                  'reason': '요청 기록을 모두 읽지 못했습니다(시간 제한). 다시 눌러 주세요.',
                                  'source': 'requests'})
    chains: dict = {}
    if events:
        for cid, body in replay(ps, events, known, chains).items():
            merged.setdefault(cid, {'rec': body, 'source': 'requests'})

    # 3. A definition parked in quarantine by an earlier build comes back once the masters serve it.
    if isinstance(quarantine, dict):
        for cid, entry in list(quarantine.items()):
            cid = _map_cid(cid)
            body = entry.get('rec') if isinstance(entry, dict) else entry
            if not isinstance(body, dict) or cid in customs:
                continue
            merged.setdefault(cid, {'rec': body, 'source': 'quarantine'})

    # 4. Only what the live masters accept is offered.
    usable: dict = {}
    cache: dict = {}
    for cid, item in merged.items():
        body = item['rec']
        state, reason = grow._custom_state_of(ps, cid, body, equips, cache)
        if state != 'valid':
            report['pending'].append({'key': _custom_key(cid), 'cid': cid, 'reason': reason,
                                      'source': item['source']})
            continue
        record = _record(body.get('base_item_id', ''), body.get('ex_learn', ''),
                         body.get('before_ex_learn', ''))
        usable[cid] = {'rec': record, 'source': item['source'],
                       'base_name': _item_name(equips, record['base_item_id']),
                       'abilities': _ability_names(ps, record['ex_learn'])}

    # 5. Slots: `jp_equip_recover`'s evidence and safety rules, with crafted ids allowed.
    offered_cids = set(known) | set(usable)
    needed = {(uid, field, slot) for uid, field, slot, value in rec._iter_equipment(work)
              if value in ('', '0')}
    cands: dict = {}
    observed: dict = {}
    slot_cache: dict = {}
    if needed:
        slot_key = ','.join(sorted(offered_cids))
        found_slots = (cached or {}).get('slots', {}).get(slot_key) if cached is not None else None
        if found_slots is None:
            found_slots = rec._candidates(state_dir, work, equips, deadline, customs=offered_cids)
            slot_cache[slot_key] = found_slots
        if found_slots.get('truncated'):
            report['truncated'] = truncated = True
        cands = {key: cand for key, cand in found_slots['cands'].items() if key in needed}
        observed = dict(found_slots.get('observed') or {})

    # 6. M2: the request log outlives an account switch and carries no account id, so a definition is a
    #    candidate only when this save proves it is ours: a definition or quarantine record, a slot id
    #    (roster/register/deck), the slot evidence this save's own backups justify, a number inside the
    #    range `custom_seq` proves this save issued, or an intact replay chain (the server issued the cid
    #    and the engine then applied a fix to it) whose base and abilities the live masters accept.
    #    Anything else may be the other account's craft -- shown as a hold, never restored.
    linked = set(known) | {str(value) for _uid, _field, _slot, value in rec._iter_equipment(work)
                           if grow._is_custom_id(value)}
    linked |= {str(cand['id']) for cand in cands.values()}
    issued_seq = _parse_custom_seq(eg)

    def _issued_here(cid) -> bool:
        try:
            return 0 <= int(cid) - grow.CUSTOM_OFFSET <= issued_seq
        except (TypeError, ValueError):
            return False

    def _proven_here(cid) -> bool:
        """The replay itself is the proof: the server issued this cid and a fix was applied to it.

        `usable` already means the live masters accept the base and every ability, so an intact chain
        cannot describe another account's craft -- that account's log would have to share this save's
        base item and ability rows, and its own save would not be missing them.
        """
        mark = chains.get(str(cid)) or {}
        return bool(mark.get('end') and mark.get('fix'))

    for cid in [cid for cid, item in usable.items() if item['source'] == 'requests']:
        if cid in linked or _issued_here(cid) or _proven_here(cid):
            continue
        usable.pop(cid, None)
        report['pending'].append({
            'key': _custom_key(cid), 'cid': cid, 'source': 'requests',
            'reason': '다른 계정의 기록일 수 있어 보류했습니다(이 세이브에 이 개체를 쓰는 장비 칸 기록이 없습니다).'})

    if cached is None and not truncated and fingerprint:
        # Only a complete scan is worth keeping: a budget-cut pass would make the apply reuse a list
        # that is missing exactly the entries the player ticked.
        _remember_evidence(state_dir, fingerprint, found, events, truncated, slot_cache)

    plan = {
        'report': report, 'work': work, 'eg': eg, 'customs': customs, 'known': known,
        'quarantine': quarantine, 'usable': usable, 'cands': cands, 'observed': observed,
        'equips': equips, 'ps': ps, 'data': data,
    }
    report['undefined'] = _undefined_rows(ps, work)
    return plan, report


def _build(plan, selection, preview=False):
    """Apply only the ticked keys (all of them when `selection` is None) to the clone and verify."""
    report = plan['report']
    eg = plan['eg']
    customs = plan['customs']
    equips = plan['equips']
    ps = plan['ps']
    usable = plan['usable']
    cands = plan['cands']
    quarantine = plan['quarantine']
    skipped = report['skipped']

    sel = _selection_keys(selection)
    chosen = [cid for cid in usable if sel is None or _custom_key(cid) in sel]
    picked_keys = [(uid, field, slot) for (uid, field, slot) in cands
                   if sel is None or _slot_key(uid, field, slot) in sel]
    if sel is not None:
        # A ticked slot forces the definition it wears: a slot cannot come back pointing at nothing.
        for key in picked_keys:
            cid = str(cands[key]['id'])
            if cid in usable and cid not in chosen:
                chosen.append(cid)
        valid_keys = {_custom_key(cid) for cid in usable} | {_slot_key(*key) for key in cands}
        for key in sorted(sel - valid_keys):
            skipped.append({'key': key,
                            'reason': BUDGET_SKIP_REASON if report.get('truncated')
                            else STALE_SKIP_REASON})

    for cid in chosen:
        item = usable[cid]
        customs[cid] = dict(item['rec'])
        report['restored_customs'].append({
            'key': _custom_key(cid),
            'cid': cid,
            'base_id': str(item['rec']['base_item_id']),
            'base_name': item['base_name'],
            'abilities': list(item['abilities']),
            'source': item['source'],
        })
    if report['restored_customs']:
        if isinstance(quarantine, dict):
            for entry in report['restored_customs']:
                quarantine.pop(entry['cid'], None)
                quarantine.pop(str(entry['cid']), None)
            if not quarantine:
                eg.pop(rec.CUSTOM_QUARANTINE_KEY, None)
        seq = _parse_custom_seq(eg)
        for cid in customs:
            try:
                seq = max(seq, int(cid) - grow.CUSTOM_OFFSET)
            except (TypeError, ValueError):
                continue
        eg['custom_seq'] = seq

    custom_ids = {str(cid) for cid in customs}
    picked: dict = {}
    for key in picked_keys:
        cand = cands[key]
        iid = str(cand['id'])
        if not rec._id_ok(iid, equips, custom_ids):
            skipped.append({'key': _slot_key(*key), 'id': iid,
                            'reason': '이 칸이 쓰던 강화 장비의 정의를 복구할 수 없어 건너뛰었습니다.'})
            continue
        picked[key] = cand

    work = plan['work']
    restored_slots: list = []
    if picked:
        holdings = rec._holdings(plan['data'])
        worn = rec._roster_owners(plan['data'])
        caps: dict = {}
        for iid in {cand['id'] for cand in picked.values()}:
            if iid in custom_ids:
                # M1: a crafted object cannot be worn twice. The budget is what the current save still
                # leaves over (roster units only: the register and the decks are copies of them).
                caps[iid] = max(0, 1 - int(worn.get(iid, 0)))
            else:
                caps[iid] = max(1, int(plan['observed'].get(iid, 0)), int(holdings.get(iid, 0)))
        work, restored_slots, apply_skipped, _synced = rec._apply(
            work, picked, equips, caps, customs=custom_ids)
        for row in apply_skipped:
            skipped.append({'key': _slot_key(row['unit'], row['field'], row['slot']),
                            'id': str(row['id']),
                            'reason': SKIP_REASONS.get(row['reason'], row['reason'])})

    # Verify: every written slot re-reads, and the engine's own coherence check gains no issue.
    before_issues = list(ps.state_coherence_issues(plan['data']) or [])
    problems = rec._verify(work, restored_slots, equips, _caps_of(restored_slots), customs=custom_ids) \
        if restored_slots else []
    # M1 invariant: a crafted id this run handed out may not end up on two roster units.
    problems = list(problems) + rec._custom_share_problems(
        work, custom_ids, [entry['cid'] for entry in report['restored_customs']])
    after_issues = list(ps.state_coherence_issues(work) or [])
    new_issues = [issue for issue in after_issues if issue not in before_issues]
    if problems or new_issues:
        report['ok'] = False
        report['message'] = ('미리보기 검증에 실패해 복구 목록을 만들지 못했습니다. 나중에 다시 시도해 주세요.'
                             if preview else '검증에 실패해 세이브를 변경하지 않았습니다.')
        report['problems'] = (problems or []) + new_issues
        report['restored_customs'] = []
        report['restored_slots'] = []
        return None, report

    for entry in restored_slots:
        is_custom = str(entry['id']) in custom_ids
        name = _item_name(equips, entry['id'])
        if is_custom:
            # L7: a crafted id has no master row, so the base item's name is what the player knows.
            body = customs.get(str(entry['id']))
            if isinstance(body, dict):
                name = _item_name(equips, str(body.get('base_item_id') or ''))
        report['restored_slots'].append({
            'key': _slot_key(entry['unit'], entry['field'], entry['slot']),
            'unit': str(entry['unit']),
            'unit_name': _unit_name(ps, work, str(entry['unit'])),
            'field': str(entry['field']),
            'field_label': FIELD_LABELS.get(str(entry['field']), str(entry['field'])),
            'slot': str(entry['slot']),
            'item_id': str(entry['id']),
            'item_name': name,
            'custom': is_custom,
            'source': str(entry.get('source') or ''),
        })

    report['undefined'] = _undefined_rows(ps, work)
    report['changed'] = bool(report['restored_customs'] or report['restored_slots'])
    report['restart_required'] = report['changed']
    if report['changed']:
        report['message'] = '복구를 적용했습니다. 게임에 반영하려면 앱을 다시 실행해 주세요.'
    elif skipped:
        report['message'] = '선택한 항목을 복구하지 못했습니다(이미 복구되었거나 기기 기록에 근거가 없습니다).'
    else:
        report['message'] = '복구할 장비를 찾지 못했습니다(이미 복구되었거나 기기 기록에 근거가 없습니다).'
    return (work if report['changed'] else None), report


def preview(data, *, state_file: str = '', deadline: float | None = None) -> dict:
    """The evidence pass, reported and thrown away: no save write and no backup.

    The entries carry the same `key` the apply call takes back, so the panel can offer one checkbox per
    item and hand exactly those keys to `restore`.
    """
    plan, report = _plan(data, state_file, deadline)
    if plan is None:
        return report
    _work, report = _build(plan, None, preview=True)
    report['preview'] = True
    report['changed'] = False
    report['restart_required'] = False
    total = len(report['restored_customs']) + len(report['restored_slots'])
    if report['ok'] and total:
        report['message'] = '되돌릴 수 있는 항목 %d개를 찾았습니다. 복구할 항목을 선택해 주세요.' % (total,)
    return report


def restore(data, *, state_file: str = '', deadline: float | None = None,
            selection=None) -> tuple[dict | None, dict]:
    """Build the restored save (or None when there is nothing to write) and its report.

    `selection` is the list of keys the panel offered (`preview`); None keeps the old "restore
    everything the evidence supports" behaviour.
    """
    plan, report = _plan(data, state_file, deadline)
    if plan is None:
        return None, report
    return _build(plan, selection)


def _caps_of(restored_slots) -> dict:
    """The copy budget `_verify` must see: the count this run wrote, per id."""
    caps: dict = {}
    for entry in restored_slots:
        iid = str(entry['id'])
        caps[iid] = caps.get(iid, 0) + 1
    return caps