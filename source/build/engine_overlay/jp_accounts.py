from __future__ import annotations

from datetime import datetime, timezone
import contextlib
import copy
import hashlib
import json
import os
from pathlib import Path
import plistlib
import re
import secrets
import shutil
import threading
import time

import jp_account_sync
import jp_account_ui

SIDECAR_FILES = ('jp_continue.json', 'jp_seal_room.json')
BUNDLE_FORMAT = 'exvius-kr-account-v1'
SAFE_ID_RE = re.compile(r'^[A-Za-z0-9_-]{1,64}$')
MAX_BACKUPS = 20
DEFAULT_PLACEHOLDER_UID = '100000001'


def _now_iso() -> str:
    return datetime.now(timezone.utc).strftime('%Y-%m-%dT%H:%M:%SZ')


def _state_dir(server) -> Path:
    return Path(server.st.STATE_FILE).resolve().parent


def _accounts_dir(state_dir: Path) -> Path:
    return state_dir / 'accounts'


def _index_path(state_dir: Path) -> Path:
    return _accounts_dir(state_dir) / 'index.json'


def _atomic_write_text(path: Path, text: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_name(path.name + '.tmp')
    tmp.write_text(text, encoding='utf-8')
    os.replace(tmp, path)


def _atomic_copy(src: Path, dst: Path) -> None:
    dst.parent.mkdir(parents=True, exist_ok=True)
    tmp = dst.with_name(dst.name + '.tmp')
    shutil.copyfile(src, tmp)
    os.replace(tmp, dst)


def _grant_jp_startup_switches(player) -> bool:
    from player_state import switch_position

    granted = False
    for sid in (10003001, 10000826):
        pos = switch_position(sid)
        if pos and player is not None and pos[1] not in player.switches.get(pos[0], set()):
            player.grant_switch(*pos)
            granted = True
    return granted


def _file_sha256(path: Path) -> str:
    h = hashlib.sha256()
    with path.open('rb') as fh:
        while True:
            chunk = fh.read(65536)
            if not chunk:
                break
            h.update(chunk)
    return h.hexdigest()


def _generate_user_id(used: set[str]) -> str:
    while True:
        uid = str(500_000_001 + secrets.randbelow(499_999_999))
        if uid not in used:
            used.add(uid)
            return uid


def _set_campaign_user_id(data: dict, user_id: str) -> None:
    ident = data.setdefault('identity', {})
    if isinstance(ident, dict):
        ident['user_id'] = user_id
        if 'friend_id' in ident and ident['friend_id']:
            ident['friend_id'] = user_id


def _collect_used_user_ids(state_dir: Path, idx: dict) -> set[str]:
    used: set[str] = set()
    for acc in idx.get('accounts') or []:
        slot_id = acc.get('id')
        if not slot_id:
            continue
        data = _read_json(_accounts_dir(state_dir) / slot_id / 'campaign.json')
        if isinstance(data, dict):
            uid = str((data.get('identity') or {}).get('user_id') or '').strip()
            if uid and uid != DEFAULT_PLACEHOLDER_UID:
                used.add(uid)
    return used


def _create_fresh_save_file(dst: Path, slot: int, user_id: str | None = None) -> dict:
    from player_state import PlayerState

    fresh = PlayerState.load('', slot=slot, mode='live')
    test_tickets = fresh.item_count(23, 180)
    if test_tickets and not fresh.spend_item(23, 180, test_tickets):
        raise RuntimeError('테스트 티켓 제거에 실패했습니다.')
    fresh.data['inventory']['items'] = [
        row for row in fresh.data['inventory']['items']
        if (row.get('item_type'), row.get('item_id')) != (23, 180)
    ]
    fresh.data.setdefault('meta', {})['offline_started'] = True
    if user_id:
        _set_campaign_user_id(fresh.data, user_id)
    _grant_jp_startup_switches(fresh)
    if not fresh.save(str(dst), force=True):
        raise OSError('새 세이브 파일을 저장할 수 없습니다.')
    return fresh.data


def _read_json(path: Path) -> dict | None:
    if not path.is_file():
        return None
    try:
        data = json.loads(path.read_text(encoding='utf-8'))
        return data if isinstance(data, dict) else None
    except Exception:
        return None


def summarize_save(data: dict | None, fallback_mtime: float | None = None) -> dict:
    if not isinstance(data, dict):
        return {
            'user_id': '',
            'handle_name': '알 수 없음',
            'rank': 1,
            'lapis': 0,
            'gil': 0,
            'unit_count': 0,
            'valid': False,
        }
    identity = data.get('identity') if isinstance(data.get('identity'), dict) else {}
    rank = data.get('rank') if isinstance(data.get('rank'), dict) else {}
    currencies = data.get('currencies') if isinstance(data.get('currencies'), dict) else {}
    roster = data.get('roster')
    if isinstance(roster, list):
        unit_count = len(roster)
    elif isinstance(roster, dict) and isinstance(roster.get('units'), list):
        unit_count = len(roster['units'])
    else:
        unit_count = 0
    lapis = int(currencies.get('lapis_free') or 0) + int(currencies.get('lapis_paid') or 0)
    return {
        'user_id': str(identity.get('user_id') or ''),
        'handle_name': str(identity.get('handle_name') or '이름 없음'),
        'rank': int(rank.get('level') or 1),
        'lapis': lapis,
        'gil': int(currencies.get('gil') or 0),
        'unit_count': unit_count,
        'valid': bool(identity or rank or currencies),
    }


SUSPEND_FILES = (
    'SuspendFieldMission',
    'SuspendFieldMissionBattle',
    'SuspendFieldMissionBattleReady',
    'SuspendWaveMission',
    'SuspendWaveMissionReady',
    'SuspendColosseum',
    'SuspendTown',
    'MissionRepeat',
)


_PLAYING_MAP_EVENT_RE = re.compile(
    r'(<string\s+name="(?:key)?playing_map_event"\s*>)([^<]+)(</string>)'
)


def _clear_playing_map_event(state_dir: Path) -> int:
    cleared = 0
    bases = (state_dir.parent.parent.parent, state_dir.parent.parent)
    for base in bases:
        prefs_xml = base / 'shared_prefs' / 'gamedata.xml'
        if prefs_xml.is_file():
            try:
                text = prefs_xml.read_text(encoding='utf-8')
                new_text, count = _PLAYING_MAP_EVENT_RE.subn(r'\1\3', text)
                if count and new_text != text:
                    _atomic_write_text(prefs_xml, new_text)
                    cleared += count
            except Exception as exc:
                print(f'JP accounts: failed to clear playing_map_event in {prefs_xml}: {exc!r}', flush=True)
        plist_path = base / 'Library' / 'Preferences' / 'com.exvius.offline.jpkr.plist'
        if plist_path.is_file():
            try:
                raw = plist_path.read_bytes()
                fmt = plistlib.FMT_BINARY if raw.startswith(b'bplist') else plistlib.FMT_XML
                data = plistlib.loads(raw)
                if isinstance(data, dict):
                    plist_changed = 0
                    for key in ('keyplaying_map_event', 'playing_map_event'):
                        if data.get(key):
                            data[key] = ''
                            plist_changed += 1
                    if plist_changed:
                        tmp = plist_path.with_name(plist_path.name + '.tmp')
                        tmp.write_bytes(plistlib.dumps(data, fmt=fmt))
                        os.replace(tmp, plist_path)
                        cleared += plist_changed
            except Exception as exc:
                print(f'JP accounts: failed to clear playing_map_event in {plist_path}: {exc!r}', flush=True)
    return cleared


def _clear_suspend_files(state_dir: Path) -> int:
    removed = 0
    for base in (state_dir.parent.parent, state_dir.parent):
        if not base.is_dir():
            continue
        for name in SUSPEND_FILES:
            p = base / name
            if p.is_file():
                try:
                    p.unlink()
                    removed += 1
                except OSError:
                    pass
    removed += _clear_playing_map_event(state_dir)
    return removed


LOCAL_FAIL_WINDOW_SECONDS = 600
LOCAL_FAIL_LIMIT = 2
LOCAL_FAIL_FILE = 'local_fail_counter.json'
LOCAL_FAIL_PENDING_FILE = 'local_fail_pending.json'
LOCAL_FAIL_PENDING_TTL_SECONDS = 1800


def _read_json_dict(path: Path) -> dict:
    try:
        data = json.loads(path.read_text(encoding='utf-8'))
    except Exception:
        return {}
    return data if isinstance(data, dict) else {}


def _active_slot(state_dir: Path) -> str:
    return str(_read_json_dict(_index_path(state_dir)).get('active_id') or '')


def _has_resume_state(state_dir: Path) -> bool:
    for base in (state_dir.parent.parent, state_dir.parent):
        if any((base / name).is_file() for name in SUSPEND_FILES):
            return True
    for base in (state_dir.parent.parent.parent, state_dir.parent.parent):
        prefs_xml = base / 'shared_prefs' / 'gamedata.xml'
        try:
            if prefs_xml.is_file():
                for m in _PLAYING_MAP_EVENT_RE.finditer(prefs_xml.read_text(encoding='utf-8')):
                    if m.group(2).strip():
                        return True
        except Exception:
            pass
    return False


def _schedule_resume_clear(state_dir: Path, slot: str, now: float) -> None:
    path = state_dir / LOCAL_FAIL_PENDING_FILE
    data = _read_json_dict(path)
    data[slot] = now
    _atomic_write_text(path, json.dumps(data))


def _drop_pending_slot(path: Path, data: dict, slot: str) -> None:
    data.pop(slot, None)
    if data:
        _atomic_write_text(path, json.dumps(data))
    else:
        try:
            path.unlink()
        except OSError:
            pass


def clear_pending_for_active(state_dir: Path, lock=None) -> None:
    with lock if lock is not None else contextlib.nullcontext():
        path = state_dir / LOCAL_FAIL_PENDING_FILE
        data = _read_json_dict(path)
        slot = _active_slot(state_dir)
        if slot in data:
            _drop_pending_slot(path, data, slot)


def apply_pending_resume_clear(server, now: float | None = None) -> int | None:
    state_dir = _state_dir(server)
    now = time.time() if now is None else now
    with server.STATE_LOCK:
        path = state_dir / LOCAL_FAIL_PENDING_FILE
        data = _read_json_dict(path)
        slot = _active_slot(state_dir)
        if slot not in data:
            return None
        stamp = data[slot]
        if isinstance(stamp, bool) or not isinstance(stamp, (int, float)) or not 0 <= now - stamp <= LOCAL_FAIL_PENDING_TTL_SECONDS:
            _drop_pending_slot(path, data, slot)
            return None
        removed = _clear_suspend_files(state_dir)
        data.pop(slot, None)
        if data:
            _atomic_write_text(path, json.dumps(data))
        else:
            try:
                path.unlink()
            except OSError:
                pass
        print(f'JP accounts: applied pending mission resume clear ({removed})', flush=True)
        return removed


def _note_local_fail(server, now: float | None = None, subkind: str = '') -> bool:
    state_dir = _state_dir(server)
    now = time.time() if now is None else now
    with server.STATE_LOCK:
        if not _has_resume_state(state_dir):
            return False
        key = f'{_active_slot(state_dir)}|{subkind}'
        path = state_dir / LOCAL_FAIL_FILE
        data = _read_json_dict(path)
        fresh = {}
        for k, stamps in data.items():
            if isinstance(stamps, list):
                kept = [t for t in stamps if isinstance(t, (int, float)) and 0 <= now - t < LOCAL_FAIL_WINDOW_SECONDS]
                if kept:
                    fresh[k] = kept
        stamps = fresh.get(key, []) + [now]
        reached = len(stamps) >= LOCAL_FAIL_LIMIT
        if reached:
            fresh.pop(key, None)
        else:
            fresh[key] = stamps
        try:
            if reached:
                _schedule_resume_clear(state_dir, _active_slot(state_dir), now)
                print(f'JP accounts: repeated -3997 in {LOCAL_FAIL_WINDOW_SECONDS}s, mission resume clear scheduled for next launch', flush=True)
            _atomic_write_text(path, json.dumps(fresh))
        except Exception as exc:
            print(f'JP accounts: local fail counter write failed: {exc!r}', flush=True)
        return reached


def _new_slot_id() -> str:
    return 'acc_' + secrets.token_hex(6)


def _save_index(state_dir: Path, idx: dict) -> None:
    _atomic_write_text(_index_path(state_dir), json.dumps(idx, ensure_ascii=False, indent=2))


def _copy_if_changed(src: Path, dst: Path) -> bool:
    if dst.is_file():
        try:
            if _file_sha256(src) == _file_sha256(dst):
                return False
        except OSError:
            pass
    _atomic_copy(src, dst)
    return True


def _copy_state_to_slot(state_dir: Path, slot_id: str) -> bool:
    slot_dir = _accounts_dir(state_dir) / slot_id
    slot_dir.mkdir(parents=True, exist_ok=True)
    changed = False
    main_save = state_dir / 'campaign.json'
    if main_save.is_file():
        changed |= _copy_if_changed(main_save, slot_dir / 'campaign.json')
    for name in SIDECAR_FILES:
        src = state_dir / name
        dst = slot_dir / name
        if src.is_file():
            changed |= _copy_if_changed(src, dst)
        elif dst.is_file():
            dst.unlink()
            changed = True
    return changed


def _copy_slot_to_state(state_dir: Path, slot_id: str) -> None:
    slot_dir = _accounts_dir(state_dir) / slot_id
    src_main = slot_dir / 'campaign.json'
    if not src_main.is_file():
        raise FileNotFoundError(f'계정 세이브 파일이 없습니다: {slot_id}')
    _atomic_copy(src_main, state_dir / 'campaign.json')
    for name in SIDECAR_FILES:
        src = slot_dir / name
        dst = state_dir / name
        if src.is_file():
            _atomic_copy(src, dst)
        elif dst.is_file():
            dst.unlink()


def _backup_save_file(state_dir: Path, src: Path) -> Path | None:
    if not src.is_file():
        return None
    backups = state_dir / 'backups'
    backups.mkdir(parents=True, exist_ok=True)
    existing = sorted(backups.glob('*.json'), key=lambda p: p.stat().st_mtime, reverse=True)
    if existing:
        try:
            if _file_sha256(existing[0]) == _file_sha256(src):
                return None
        except OSError:
            pass
    dst = backups / f'campaign-{time.time_ns()}.json'
    shutil.copyfile(src, dst)
    files = sorted(backups.glob('*.json'), key=lambda p: p.stat().st_mtime, reverse=True)
    for old in files[MAX_BACKUPS:]:
        try:
            old.unlink()
        except OSError:
            pass
    return dst


def _backup_current_save(state_dir: Path) -> Path | None:
    return _backup_save_file(state_dir, state_dir / 'campaign.json')


def ensure_initialized(server) -> dict:
    state_dir = _state_dir(server)
    idx_path = _index_path(state_dir)
    idx = _read_json(idx_path)
    if idx is None or not isinstance(idx.get('accounts'), list):
        idx = {'version': 1, 'active_id': '', 'accounts': []}

    main_save = state_dir / 'campaign.json'
    if not idx['accounts']:
        slot_id = 'acc_default'
        slot_dir = _accounts_dir(state_dir) / slot_id
        slot_dir.mkdir(parents=True, exist_ok=True)
        if main_save.is_file():
            _copy_state_to_slot(state_dir, slot_id)
            data = _read_json(main_save)
            summary = summarize_save(data)
            label = summary['handle_name'] if summary['handle_name'] != '이름 없음' else '기본 계정'
        else:
            _create_fresh_save_file(slot_dir / 'campaign.json', server.st.STATE_SLOT, user_id=_generate_user_id(set()))
            _atomic_copy(slot_dir / 'campaign.json', main_save)
            label = '기본 계정'
        now = _now_iso()
        idx['active_id'] = slot_id
        idx['accounts'] = [{
            'id': slot_id,
            'label': label,
            'created_at': now,
            'updated_at': now,
            'sync_slot_id': slot_id,
        }]
        _save_index(state_dir, idx)
    elif not idx.get('active_id') or not any(a['id'] == idx['active_id'] for a in idx['accounts']):
        idx['active_id'] = idx['accounts'][0]['id']
        _save_index(state_dir, idx)

    seen_uids: set[str] = set()
    for acc in idx['accounts']:
        slot_id = acc.get('id')
        if not slot_id:
            continue
        slot_save = _accounts_dir(state_dir) / slot_id / 'campaign.json'
        data = _read_json(slot_save)
        if not isinstance(data, dict):
            continue
        uid = str((data.get('identity') or {}).get('user_id') or '').strip()
        if not uid or uid == DEFAULT_PLACEHOLDER_UID or uid in seen_uids:
            new_uid = _generate_user_id(seen_uids)
            _set_campaign_user_id(data, new_uid)
            _atomic_write_text(slot_save, json.dumps(data, ensure_ascii=False, indent=1))
            if slot_id == idx['active_id']:
                if main_save.is_file():
                    main_data = _read_json(main_save)
                    if isinstance(main_data, dict):
                        _set_campaign_user_id(main_data, new_uid)
                        _atomic_write_text(main_save, json.dumps(main_data, ensure_ascii=False, indent=1))
                player = getattr(server.State, 'player', None)
                if player is not None and isinstance(getattr(player, 'data', None), dict):
                    _set_campaign_user_id(player.data, new_uid)
                    player.dirty = True
        else:
            seen_uids.add(uid)
    return idx


def sync_active_to_slot(server, *, raise_on_save_error: bool = False) -> dict:
    idx = ensure_initialized(server)
    state_dir = _state_dir(server)
    active_id = idx['active_id']
    player = getattr(server.State, 'player', None)
    main_save = state_dir / 'campaign.json'
    if player is not None and main_save.is_file():
        try:
            ok = player.save(str(main_save), force=False)
        except Exception as exc:
            print(f"JP accounts: WARNING sync save failed for {active_id} ({exc!r}); slot copy skipped", flush=True)
            player.dirty = True
            _state_obj = getattr(server, 'State', None)
            if _state_obj is not None:
                _state_obj.state_dirty = True
            if raise_on_save_error:
                raise
            return idx
        if ok is False:
            if getattr(player, 'mode', None) in ('ephemeral', 'frozen'):
                return idx
            print(f"JP accounts: WARNING sync save returned False for {active_id}; slot copy skipped", flush=True)
            player.dirty = True
            _state_obj = getattr(server, 'State', None)
            if _state_obj is not None:
                _state_obj.state_dirty = True
            if raise_on_save_error:
                raise OSError('sync save returned False')
            return idx
    if main_save.is_file():
        changed = _copy_state_to_slot(state_dir, active_id)
        if changed:
            now = _now_iso()
            for acc in idx['accounts']:
                if acc['id'] == active_id:
                    acc['updated_at'] = now
                    break
            _save_index(state_dir, idx)
    return idx


def on_new_game_created(server) -> None:
    global _LOGIN_STARTED
    _LOGIN_STARTED = False
    idx = ensure_initialized(server)
    state_dir = _state_dir(server)
    active_id = idx['active_id']
    player = getattr(server.State, 'player', None)
    if player is not None and isinstance(getattr(player, 'data', None), dict):
        uid = str((player.data.get('identity') or {}).get('user_id') or '').strip()
        if not uid or uid == DEFAULT_PLACEHOLDER_UID:
            used = _collect_used_user_ids(state_dir, idx)
            _set_campaign_user_id(player.data, _generate_user_id(used))
            try:
                ok = player.save(str(server.st.STATE_FILE), force=True)
            except Exception as exc:
                print(f"JP accounts: WARNING new-game save failed ({exc!r}); slot copy skipped", flush=True)
                player.dirty = True
                _state_obj = getattr(server, 'State', None)
                if _state_obj is not None:
                    _state_obj.state_dirty = True
                return
            if ok is False:
                print("JP accounts: WARNING new-game save returned False; slot copy skipped", flush=True)
                player.dirty = True
                _state_obj = getattr(server, 'State', None)
                if _state_obj is not None:
                    _state_obj.state_dirty = True
                return
    _copy_state_to_slot(state_dir, active_id)
    now = _now_iso()
    for acc in idx['accounts']:
        if acc['id'] == active_id:
            acc['updated_at'] = now
            break
    _save_index(state_dir, idx)


def _list_backups(state_dir: Path) -> list[dict]:
    backups_dir = state_dir / 'backups'
    if not backups_dir.is_dir():
        return []
    items = []
    files = sorted(backups_dir.glob('*.json'), key=lambda p: p.stat().st_mtime, reverse=True)
    for p in files[:50]:
        data = _read_json(p)
        summary = summarize_save(data)
        st = p.stat()
        items.append({
            'filename': p.name,
            'size_bytes': st.st_size,
            'mtime': datetime.fromtimestamp(st.st_mtime, tz=timezone.utc).strftime('%Y-%m-%dT%H:%M:%SZ'),
            **summary,
        })
    return items


def _build_list_response(server) -> dict:
    idx = sync_active_to_slot(server)
    state_dir = _state_dir(server)
    accounts_out = []
    for acc in idx['accounts']:
        slot_id = acc['id']
        save_path = _accounts_dir(state_dir) / slot_id / 'campaign.json'
        data = _read_json(save_path)
        summary = summarize_save(data)
        accounts_out.append({
            'id': slot_id,
            'label': acc.get('label') or summary['handle_name'],
            'created_at': acc.get('created_at') or '',
            'updated_at': acc.get('updated_at') or '',
            'sync_slot_id': acc.get('sync_slot_id') or slot_id,
            'active': slot_id == idx['active_id'],
            **summary,
        })
    return {
        'ok': True,
        'active_id': idx['active_id'],
        'accounts': accounts_out,
        'backups': _list_backups(state_dir),
        'sync': jp_account_sync.public_config(state_dir),
    }


def _find_account(idx: dict, slot_id: str) -> dict | None:
    for acc in idx['accounts']:
        if acc['id'] == slot_id:
            return acc
    return None


def _reload_server_player(server) -> bool:
    from player_state import PlayerState

    state_file = str(server.st.STATE_FILE)
    loaded = PlayerState.load(state_file, slot=server.st.STATE_SLOT, mode='live')
    _grant_jp_startup_switches(loaded)
    try:
        ok = loaded.save(state_file, force=True)
    except Exception as exc:
        print(f"JP accounts: WARNING reload save failed ({exc!r}); dirty kept for retry", flush=True)
        server.State.player = loaded
        loaded.dirty = True
        server.State.state_dirty = True
        return False
    server.State.player = loaded
    if ok is False:
        print("JP accounts: WARNING reload save returned False; dirty kept for retry", flush=True)
        loaded.dirty = True
        server.State.state_dirty = True
        return False
    server.State.state_dirty = False
    return True


def _equipment_fingerprint(data) -> str:
    """Cheap hash of what the equip restore may rewrite, to notice a save that moved mid-scan."""
    import jp_equip_recover

    if not isinstance(data, dict):
        return ''
    rows = ['%s:%s:%s:%s' % row for row in jp_equip_recover._iter_equipment(data)]
    eg = data.get('exvius_equip_grow')
    if isinstance(eg, dict):
        rows.append('custom:' + ','.join(sorted(str(cid) for cid in (eg.get('custom') or {}))))
        rows.append('seq:%s' % (eg.get('custom_seq') or 0,))
    return hashlib.sha256('\n'.join(rows).encode('utf-8')).hexdigest()


def _restore_memory_from_disk(player, main_save: Path) -> None:
    """After a failed save the file is the truth: put its copy back so memory and disk agree."""
    data = _read_json(main_save)
    if isinstance(data, dict):
        player.data.clear()
        player.data.update(data)
    player.dirty = False


def _validate_campaign_dict(data: object) -> dict:
    if not isinstance(data, dict):
        raise ValueError('올바른 JSON 객체가 아닙니다.')
    if 'identity' not in data or 'rank' not in data or 'currencies' not in data:
        raise ValueError('FFBE 세이브 필수 항목(identity/rank/currencies)이 없습니다.')
    return data


def _extract_bundle(raw_obj: object) -> tuple[dict, dict[str, dict], str]:
    if not isinstance(raw_obj, dict):
        raise ValueError('올바른 계정 JSON 파일이 아닙니다.')
    if raw_obj.get('format') == BUNDLE_FORMAT and isinstance(raw_obj.get('campaign'), dict):
        campaign = _validate_campaign_dict(raw_obj['campaign'])
        sidecars = {}
        raw_sidecars = raw_obj.get('sidecars')
        if isinstance(raw_sidecars, dict):
            for name in SIDECAR_FILES:
                if isinstance(raw_sidecars.get(name), dict):
                    sidecars[name] = raw_sidecars[name]
        label = str(raw_obj.get('label') or '').strip()
        return campaign, sidecars, label
    campaign = _validate_campaign_dict(raw_obj)
    return campaign, {}, ''


def _build_bundle_dict(state_dir: Path, acc: dict, include_exported_at: bool = True) -> dict:
    slot_dir = _accounts_dir(state_dir) / acc['id']
    campaign = _read_json(slot_dir / 'campaign.json')
    if not campaign:
        raise FileNotFoundError('계정 세이브를 읽을 수 없습니다.')
    sidecars = {}
    for name in SIDECAR_FILES:
        sc = _read_json(slot_dir / name)
        if sc is not None:
            sidecars[name] = sc
    bundle = {
        'format': BUNDLE_FORMAT,
        'label': acc.get('label') or '',
        'campaign': campaign,
        'sidecars': sidecars,
    }
    if include_exported_at:
        bundle['exported_at'] = _now_iso()
    return bundle


def _safe_filename(name: str) -> str:
    cleaned = re.sub(r'[^A-Za-z0-9가-힣_-]+', '_', str(name or 'account')).strip('_')
    return (cleaned or 'account')[:32]


def _handle_sync_action(server, op: str, payload: dict) -> str | None:
    if op == 'sync_configure':
        with server.STATE_LOCK:
            state_dir = _state_dir(server)
        out = jp_account_sync.configure(state_dir, payload)
        return json.dumps(out, ensure_ascii=False)

    if op == 'sync_pair_create':
        with server.STATE_LOCK:
            state_dir = _state_dir(server)
        out = jp_account_sync.create_pair_code(state_dir)
        return json.dumps(out, ensure_ascii=False)

    if op == 'sync_pair_claim':
        with server.STATE_LOCK:
            state_dir = _state_dir(server)
        out = jp_account_sync.claim_pair_code(state_dir, payload)
        return json.dumps(out, ensure_ascii=False)

    if op == 'sync_list_remote':
        with server.STATE_LOCK:
            state_dir = _state_dir(server)
        out = jp_account_sync.list_remote(state_dir)
        return json.dumps(out, ensure_ascii=False)

    if op == 'sync_push':
        with server.STATE_LOCK:
            state_dir = _state_dir(server)
            idx = sync_active_to_slot(server)
            active_id = idx['active_id']
            target = str(payload.get('id') or active_id)
            targets = idx['accounts'] if target == 'all' else [a for a in idx['accounts'] if a['id'] == target]
            if not targets:
                raise ValueError('업로드할 계정을 찾을 수 없습니다.')
            jobs = []
            for acc in targets:
                sync_slot_id = acc.get('sync_slot_id') or acc['id']
                if not SAFE_ID_RE.match(sync_slot_id):
                    sync_slot_id = acc['id']
                bundle = _build_bundle_dict(state_dir, acc, include_exported_at=False)
                summary = summarize_save(bundle['campaign'])
                meta = {
                    'label': acc['label'],
                    'user_id': summary['user_id'],
                    'handle_name': summary['handle_name'],
                    'rank': summary['rank'],
                    'lapis': summary['lapis'],
                    'unit_count': summary['unit_count'],
                }
                b_bytes = json.dumps(bundle, ensure_ascii=False).encode('utf-8')
                b_sha = hashlib.sha256(b_bytes).hexdigest()
                jobs.append((acc['id'], sync_slot_id, meta, b_bytes, b_sha))

        pushed = []
        updated_map = {}
        pushed_sha_by_acc = {}
        for acc_id, sync_slot_id, meta, b_bytes, b_sha in jobs:
            res = jp_account_sync.push_slot(state_dir, sync_slot_id, meta, b_bytes)
            slot_info = res.get('slot') if isinstance(res, dict) else None
            if isinstance(slot_info, dict) and slot_info.get('updated_at'):
                updated_map[acc_id] = str(slot_info['updated_at'])
            pushed_sha_by_acc[acc_id] = b_sha
            pushed.append(slot_info)

        with server.STATE_LOCK:
            idx = ensure_initialized(server)
            for acc in idx['accounts']:
                if acc['id'] in updated_map:
                    acc['updated_at'] = updated_map[acc['id']]
                    acc['synced_remote_at'] = updated_map[acc['id']]
            _save_index(state_dir, idx)
            active_id = idx['active_id']
            if active_id in pushed_sha_by_acc:
                jp_account_sync.update_config(state_dir, last_pushed_sha256=pushed_sha_by_acc[active_id])

        remote = jp_account_sync.list_remote(state_dir)
        return json.dumps({
            'ok': True,
            'pushed': pushed,
            'remote_slots': remote.get('slots', []),
            'sync': remote.get('sync'),
        }, ensure_ascii=False)

    if op == 'sync_pull':
        remote_slot_id = str(payload.get('slot_id') or '').strip()
        if not SAFE_ID_RE.match(remote_slot_id):
            raise ValueError('올바른 원격 슬롯 ID가 아닙니다.')
        with server.STATE_LOCK:
            state_dir = _state_dir(server)
            idx = sync_active_to_slot(server)
        meta, bundle_bytes = jp_account_sync.pull_slot(state_dir, remote_slot_id)
        raw_obj = json.loads(bundle_bytes.decode('utf-8'))
        campaign, sidecars, bundle_label = _extract_bundle(raw_obj)
        label = str(meta.get('label') or bundle_label or remote_slot_id).strip()[:40]

        with server.STATE_LOCK:
            idx = ensure_initialized(server)
            existing = next(
                (a for a in idx['accounts'] if (a.get('sync_slot_id') or a['id']) == remote_slot_id),
                None,
            )
            now = _now_iso()
            remote_ts = str(meta.get('updated_at') or '')
            restart_required = False
            if existing:
                slot_id = existing['id']
                slot_dir = _accounts_dir(state_dir) / slot_id
                if slot_id == idx['active_id']:
                    sync_active_to_slot(server)
                    _backup_current_save(state_dir)
                    restart_required = True
                    global _LOGIN_STARTED
                    _LOGIN_STARTED = False
                else:
                    _backup_save_file(state_dir, slot_dir / 'campaign.json')
                existing['label'] = label
                existing['updated_at'] = now
                if remote_ts:
                    existing['synced_remote_at'] = remote_ts
            else:
                slot_id = _new_slot_id()
                slot_dir = _accounts_dir(state_dir) / slot_id
                idx['accounts'].append({
                    'id': slot_id,
                    'label': label,
                    'created_at': now,
                    'updated_at': now,
                    'synced_remote_at': remote_ts,
                    'sync_slot_id': remote_slot_id,
                })

            slot_dir.mkdir(parents=True, exist_ok=True)
            _atomic_write_text(slot_dir / 'campaign.json', json.dumps(campaign, ensure_ascii=False))
            for name in SIDECAR_FILES:
                dst = slot_dir / name
                if name in sidecars:
                    _atomic_write_text(dst, json.dumps(sidecars[name], ensure_ascii=False))
                elif dst.is_file():
                    dst.unlink()
            _save_index(state_dir, idx)

            if restart_required:
                _copy_slot_to_state(state_dir, slot_id)
                _reload_server_player(server)
                _clear_suspend_files(state_dir)
                if existing is not None:
                    jp_account_sync.update_config(
                        state_dir,
                        last_pushed_sha256=_active_bundle_sha256(state_dir, existing),
                    )

            res = _build_list_response(server)
            res['pulled_id'] = slot_id
            res['restart_required'] = restart_required
            return json.dumps(res, ensure_ascii=False)

    if op == 'sync_delete_remote':
        remote_slot_id = str(payload.get('slot_id') or '').strip()
        if not SAFE_ID_RE.match(remote_slot_id):
            raise ValueError('올바른 원격 슬롯 ID가 아닙니다.')
        with server.STATE_LOCK:
            state_dir = _state_dir(server)
        jp_account_sync.delete_remote(state_dir, remote_slot_id)
        remote = jp_account_sync.list_remote(state_dir)
        return json.dumps({
            'ok': True,
            'remote_slots': remote.get('slots', []),
            'sync': remote.get('sync'),
        }, ensure_ascii=False)

    if op == 'sync_set_auto':
        with server.STATE_LOCK:
            state_dir = _state_dir(server)
        out = jp_account_sync.set_auto_sync(state_dir, bool(payload.get('enabled', True)))
        return json.dumps(out, ensure_ascii=False)

    if op == 'sync_set_crash_report':
        enabled = bool(payload.get('enabled', True))
        with server.STATE_LOCK:
            state_dir = _state_dir(server)
        out = jp_account_sync.set_crash_report(state_dir, enabled)
        if not enabled:
            try:
                import jp_crash_report
                jp_crash_report.clear_pending(state_dir)
            except Exception:
                pass
        return json.dumps(out, ensure_ascii=False)

    if op == 'sync_background_push':
        pushed = _run_auto_push_now(server, reason='background')
        return json.dumps({'ok': True, 'pushed': pushed}, ensure_ascii=False)

    return None


class _MergeConflict(Exception):
    pass


_MISSING = object()


def _merge_restored(live, snapshot, work):
    """3-way merge of `work` (scan result) over `live`, relative to `snapshot`.

    - work == snapshot: untouched by the restore -> keep live (preserves concurrent edits).
    - work != snapshot and live == snapshot: adopt deepcopy(work).
    - both changed differently: recurse for dicts, otherwise raise _MergeConflict.
    """
    if work is _MISSING and live is _MISSING:
        return _MISSING
    if work == snapshot:
        return live if live is _MISSING else copy.deepcopy(live)
    if live == snapshot:
        return _MISSING if work is _MISSING else copy.deepcopy(work)
    if work == live:
        return _MISSING if work is _MISSING else copy.deepcopy(work)
    if isinstance(live, dict) and isinstance(snapshot, dict) and isinstance(work, dict):
        merged = {}
        for key in set(live) | set(snapshot) | set(work):
            lv = live.get(key, _MISSING)
            sv = snapshot.get(key, _MISSING)
            wv = work.get(key, _MISSING)
            if wv != sv:
                if sv != lv and not (wv == lv):
                    if not (isinstance(lv, dict) and isinstance(sv, dict) and isinstance(wv, dict)):
                        raise _MergeConflict(key)
                value = _merge_restored(lv, sv, wv)
            else:
                value = lv
            if value is not _MISSING:
                merged[key] = value
        return merged
    raise _MergeConflict()


def _handle_equip_restore(server, op: str, payload: dict) -> str:
    """Manual "장비 복구" (preview / apply) with STATE_LOCK around the commit only.

    The evidence pass reads the master tables, the pre-accident backups and the request log; on a device
    with a full log that is seconds of I/O, so holding STATE_LOCK for it would stall every other save.
    The scan therefore works on a snapshot copy of the save (outside the lock) and the lock is taken only
    to apply, verify against the live save and write (M3).
    """
    global _LOGIN_STARTED

    import jp_equip_restore

    state_dir = _state_dir(server)
    main_save = state_dir / 'campaign.json'
    player = getattr(server.State, 'player', None)
    if player is None:
        raise ValueError('세이브가 아직 로드되지 않았습니다. 게임을 한 번 실행한 뒤 다시 시도해 주세요.')

    if op == 'equip_restore_preview':
        # Nothing is written -- no save change, no backup -- so it can be pressed any number of times;
        # the keys it returns are what `equip_restore` takes back.
        snapshot = dict(player.data) if isinstance(player.data, dict) else {}
        return json.dumps(jp_equip_restore.preview(snapshot, state_file=str(main_save)),
                          ensure_ascii=False)

    keys = payload.get('keys')
    selection = [str(key) for key in keys] if isinstance(keys, list) else None
    with server.STATE_LOCK:
        fingerprint = _equipment_fingerprint(player.data)
        # Deep snapshot: live nested dicts mutate in place during the scan, so a
        # shallow copy would lose the pre-scan baseline the 3-way merge needs.
        snapshot = copy.deepcopy(player.data) if isinstance(player.data, dict) else {}
    work, report = jp_equip_restore.restore(snapshot, state_file=str(main_save), selection=selection)
    if work is None:
        return json.dumps(report, ensure_ascii=False)
    with server.STATE_LOCK:
        if _equipment_fingerprint(player.data) != fingerprint:
            # The save moved while the scan was running: the built copy is stale, apply nothing.
            report['ok'] = False
            report['changed'] = False
            report['restart_required'] = False
            report['restored_customs'] = []
            report['restored_slots'] = []
            report['message'] = '복구하는 동안 세이브가 바뀌어 적용하지 않았습니다. 다시 시도해 주세요.'
            return json.dumps(report, ensure_ascii=False)
        # Merge the restore result onto the live save so non-equipment data changed
        # during the scan (currencies, rank, story, items, ...) is not overwritten.
        try:
            merged_data = _merge_restored(player.data, snapshot, work)
        except _MergeConflict:
            report['ok'] = False
            report['changed'] = False
            report['restart_required'] = False
            report['restored_customs'] = []
            report['restored_slots'] = []
            report['message'] = '복구하는 동안 세이브가 바뀌어 적용하지 않았습니다. 다시 시도해 주세요.'
            return json.dumps(report, ensure_ascii=False)
        idx = sync_active_to_slot(server, raise_on_save_error=True)
        _LOGIN_STARTED = False
        backup = _backup_current_save(state_dir)
        report['backup'] = backup.name if backup else ''
        player.data.clear()
        player.data.update(merged_data)
        player.dirty = True
        try:
            ok = player.save(str(main_save), force=True)
            if ok is False:
                raise OSError('save returned False')
        except Exception:
            _restore_memory_from_disk(player, main_save)
            raise
        reload_ok = _reload_server_player(server)
        if reload_ok:
            _copy_state_to_slot(state_dir, idx['active_id'])
        else:
            print("JP accounts: WARNING equip restore reload save failed; slot copy skipped, dirty kept for retry", flush=True)
        _clear_suspend_files(state_dir)
    return json.dumps(report, ensure_ascii=False)


def handle_action(game, raw_action: str) -> str:
    server = game.server
    try:
        payload = json.loads(raw_action)
        if not isinstance(payload, dict):
            raise ValueError('잘못된 요청 형식입니다.')
        op = str(payload.get('op') or '')
        if op == 'report_local_error':
            import jp_crash_report
            subkind = str(payload.get('subkind') or 'notice')[:40]
            target = str(payload.get('target') or '')[:160]
            notice = payload.get('notice')
            extra_frames = []
            if notice is not None:
                try:
                    notice = int(notice)
                    extra_frames.append(f'notice={notice}')
                except (TypeError, ValueError):
                    pass
                if notice == -3997:
                    try:
                        scheduled = _note_local_fail(server, subkind=str(subkind or ''))
                    except Exception as exc:
                        scheduled = False
                        print(f'JP accounts: local fail escape failed: {exc!r}', flush=True)
                    if scheduled:
                        extra_frames.append('auto_clear=scheduled')
            jp_crash_report.report_local_load_error(
                server,
                subkind,
                target=target,
                extra_frames=extra_frames or None,
            )
            return json.dumps({'ok': True}, ensure_ascii=False)
        sync_res = _handle_sync_action(server, op, payload)
        if sync_res is not None:
            return sync_res
        if op in ('equip_restore', 'equip_restore_preview'):
            return _handle_equip_restore(server, op, payload)
    except Exception as err:
        return json.dumps({'ok': False, 'error': str(err)}, ensure_ascii=False)

    with server.STATE_LOCK:
        try:
            state_dir = _state_dir(server)

            if op == 'get_ui':
                return json.dumps({'ok': True, 'html': jp_account_ui.render_html()}, ensure_ascii=False)

            if op == 'list':
                return json.dumps(_build_list_response(server), ensure_ascii=False)

            if op == 'create':
                idx = sync_active_to_slot(server)
                label = str(payload.get('label') or '').strip()[:40] or f'계정 {len(idx["accounts"]) + 1}'
                slot_id = _new_slot_id()
                slot_dir = _accounts_dir(state_dir) / slot_id
                slot_dir.mkdir(parents=True, exist_ok=True)
                uid = _generate_user_id(_collect_used_user_ids(state_dir, idx))
                _create_fresh_save_file(slot_dir / 'campaign.json', server.st.STATE_SLOT, user_id=uid)
                now = _now_iso()
                idx['accounts'].append({
                    'id': slot_id,
                    'label': label,
                    'created_at': now,
                    'updated_at': now,
                    'sync_slot_id': slot_id,
                })
                _save_index(state_dir, idx)
                res = _build_list_response(server)
                res['created_id'] = slot_id
                return json.dumps(res, ensure_ascii=False)

            if op == 'clone':
                idx = sync_active_to_slot(server)
                src_id = str(payload.get('id') or idx['active_id'])
                src_acc = _find_account(idx, src_id)
                if not src_acc:
                    raise ValueError('복제할 계정을 찾을 수 없습니다.')
                new_id = _new_slot_id()
                src_dir = _accounts_dir(state_dir) / src_id
                dst_dir = _accounts_dir(state_dir) / new_id
                dst_dir.mkdir(parents=True, exist_ok=True)
                _atomic_copy(src_dir / 'campaign.json', dst_dir / 'campaign.json')
                cloned_data = _read_json(dst_dir / 'campaign.json')
                if isinstance(cloned_data, dict):
                    _set_campaign_user_id(cloned_data, _generate_user_id(_collect_used_user_ids(state_dir, idx)))
                    _atomic_write_text(dst_dir / 'campaign.json', json.dumps(cloned_data, ensure_ascii=False, indent=1))
                for name in SIDECAR_FILES:
                    if (src_dir / name).is_file():
                        _atomic_copy(src_dir / name, dst_dir / name)
                label = str(payload.get('label') or '').strip()[:40] or (src_acc['label'] + ' (복사본)')[:40]
                now = _now_iso()
                idx['accounts'].append({
                    'id': new_id,
                    'label': label,
                    'created_at': now,
                    'updated_at': now,
                    'sync_slot_id': new_id,
                })
                _save_index(state_dir, idx)
                return json.dumps(_build_list_response(server), ensure_ascii=False)

            if op == 'rename':
                idx = ensure_initialized(server)
                slot_id = str(payload.get('id') or '')
                label = str(payload.get('label') or '').strip()[:40]
                if not label:
                    raise ValueError('새 이름을 입력해 주세요.')
                acc = _find_account(idx, slot_id)
                if not acc:
                    raise ValueError('계정을 찾을 수 없습니다.')
                acc['label'] = label
                acc['updated_at'] = _now_iso()
                _save_index(state_dir, idx)
                return json.dumps(_build_list_response(server), ensure_ascii=False)

            if op == 'switch':
                idx = sync_active_to_slot(server)
                backup_file = str(payload.get('backup_file') or '').strip()
                target_id = str(payload.get('id') or '').strip()

                if backup_file:
                    if '/' in backup_file or '\\' in backup_file or '..' in backup_file:
                        raise ValueError('잘못된 백업 파일명입니다.')
                    bp = state_dir / 'backups' / backup_file
                    data = _read_json(bp)
                    _validate_campaign_dict(data)
                    new_id = _new_slot_id()
                    slot_dir = _accounts_dir(state_dir) / new_id
                    slot_dir.mkdir(parents=True, exist_ok=True)
                    _atomic_copy(bp, slot_dir / 'campaign.json')
                    now = _now_iso()
                    summary = summarize_save(data)
                    label = f'백업 복원 ({summary["handle_name"]})'[:40]
                    idx['accounts'].append({
                        'id': new_id,
                        'label': label,
                        'created_at': now,
                        'updated_at': now,
                        'sync_slot_id': new_id,
                    })
                    target_id = new_id
                    _save_index(state_dir, idx)

                target_acc = _find_account(idx, target_id)
                if not target_acc:
                    raise ValueError('전환할 계정을 찾을 수 없습니다.')
                _backup_current_save(state_dir)
                _copy_slot_to_state(state_dir, target_id)
                idx['active_id'] = target_id
                _save_index(state_dir, idx)
                global _LOGIN_STARTED
                _LOGIN_STARTED = False
                _reload_server_player(server)
                _clear_suspend_files(state_dir)
                res = _build_list_response(server)
                res['restart_required'] = True
                res['switched_to'] = target_acc['label']
                return json.dumps(res, ensure_ascii=False)

            if op == 'delete':
                idx = ensure_initialized(server)
                backup_file = str(payload.get('backup_file') or '').strip()
                if backup_file:
                    if '/' in backup_file or '\\' in backup_file or '..' in backup_file:
                        raise ValueError('잘못된 백업 파일명입니다.')
                    bp = state_dir / 'backups' / backup_file
                    if bp.is_file():
                        bp.unlink()
                    return json.dumps(_build_list_response(server), ensure_ascii=False)

                slot_id = str(payload.get('id') or '').strip()
                if slot_id == idx['active_id']:
                    raise ValueError('현재 사용 중인 계정은 삭제할 수 없습니다.')
                acc = _find_account(idx, slot_id)
                if not acc:
                    raise ValueError('삭제할 계정을 찾을 수 없습니다.')
                slot_dir = _accounts_dir(state_dir) / slot_id
                if slot_dir.is_dir():
                    shutil.rmtree(slot_dir)
                idx['accounts'] = [a for a in idx['accounts'] if a['id'] != slot_id]
                _save_index(state_dir, idx)
                return json.dumps(_build_list_response(server), ensure_ascii=False)

            if op == 'export':
                idx = sync_active_to_slot(server)
                slot_id = str(payload.get('id') or idx['active_id'])
                acc = _find_account(idx, slot_id)
                if not acc:
                    raise ValueError('내보낼 계정을 찾을 수 없습니다.')
                bundle = _build_bundle_dict(state_dir, acc)
                ymd = datetime.now().strftime('%Y%m%d')
                filename = f'exvius_{_safe_filename(acc["label"])}_{ymd}.json'
                return json.dumps({
                    'ok': True,
                    'filename': filename,
                    'content': json.dumps(bundle, ensure_ascii=False, indent=2),
                }, ensure_ascii=False)

            if op == 'import':
                idx = ensure_initialized(server)
                content = str(payload.get('content') or '')
                raw_obj = json.loads(content)
                campaign, sidecars, bundle_label = _extract_bundle(raw_obj)
                used = _collect_used_user_ids(state_dir, idx)
                imp_uid = str((campaign.get('identity') or {}).get('user_id') or '').strip()
                if not imp_uid or imp_uid == DEFAULT_PLACEHOLDER_UID or imp_uid in used:
                    _set_campaign_user_id(campaign, _generate_user_id(used))
                summary = summarize_save(campaign)
                label = str(payload.get('label') or '').strip()[:40] or bundle_label or f'가져온 계정 ({summary["handle_name"]})'[:40]
                slot_id = _new_slot_id()
                slot_dir = _accounts_dir(state_dir) / slot_id
                slot_dir.mkdir(parents=True, exist_ok=True)
                _atomic_write_text(slot_dir / 'campaign.json', json.dumps(campaign, ensure_ascii=False))
                for name, sc in sidecars.items():
                    _atomic_write_text(slot_dir / name, json.dumps(sc, ensure_ascii=False))
                now = _now_iso()
                idx['accounts'].append({
                    'id': slot_id,
                    'label': label,
                    'created_at': now,
                    'updated_at': now,
                    'sync_slot_id': slot_id,
                })
                _save_index(state_dir, idx)
                res = _build_list_response(server)
                res['imported_id'] = slot_id
                return json.dumps(res, ensure_ascii=False)

            if op == 'clear_suspend':
                removed = _clear_suspend_files(state_dir)
                try:
                    _schedule_resume_clear(state_dir, _active_slot(state_dir), time.time())
                except Exception as exc:
                    print(f'JP accounts: pending resume clear schedule failed: {exc!r}', flush=True)
                return json.dumps({'ok': True, 'removed': removed, 'pending': True}, ensure_ascii=False)

            raise ValueError(f'알 수 없는 작업입니다: {op}')
        except Exception as err:
            return json.dumps({'ok': False, 'error': str(err)}, ensure_ascii=False)


_UNSET = object()
_AUTO_SYNC_LOCK = threading.Lock()
_AUTO_PUSH_INFLIGHT = threading.Lock()
_AUTO_PUSH_TIMER: threading.Timer | None = None
_STARTUP_PULL_THREAD: threading.Thread | None = None
_LAST_AUTO_PUSH_AT: float = 0.0
_LAST_GACHA_PULL: object = _UNSET
_LOGIN_STARTED: bool = False


def _snapshot_active_bundle(server) -> tuple[Path, str, dict, bytes, str] | None:
    with server.STATE_LOCK:
        state_dir = _state_dir(server)
        cfg = jp_account_sync.load_config(state_dir)
        if not cfg.get('auto_sync') or not cfg.get('sync_key') or not cfg.get('pin'):
            return None
        idx = sync_active_to_slot(server)
        active_id = idx['active_id']
        acc = _find_account(idx, active_id)
        if not acc:
            return None
        sync_slot_id = acc.get('sync_slot_id') or acc['id']
        if not SAFE_ID_RE.match(sync_slot_id):
            sync_slot_id = acc['id']
        bundle = _build_bundle_dict(state_dir, acc, include_exported_at=False)
        summary = summarize_save(bundle['campaign'])
        meta = {
            'label': acc['label'],
            'user_id': summary['user_id'],
            'handle_name': summary['handle_name'],
            'rank': summary['rank'],
            'lapis': summary['lapis'],
            'unit_count': summary['unit_count'],
        }
        bundle_bytes = json.dumps(bundle, ensure_ascii=False).encode('utf-8')
        sha = hashlib.sha256(bundle_bytes).hexdigest()
        if sha == cfg.get('last_pushed_sha256'):
            return None
        return state_dir, sync_slot_id, meta, bundle_bytes, sha


def _run_auto_push_now(server, reason: str = 'checkpoint') -> bool:
    global _LAST_AUTO_PUSH_AT
    if not _AUTO_PUSH_INFLIGHT.acquire(blocking=False):
        return False
    try:
        with server.STATE_LOCK:
            _sd = _state_dir(server)
            _cfg = jp_account_sync.load_config(_sd)
            has_prev_sha = bool(str(_cfg.get('last_pushed_sha256') or ''))
            _idx = ensure_initialized(server)
            _acc = _find_account(_idx, _idx['active_id'])
            synced_remote_at = str(_acc.get('synced_remote_at') or '') if _acc else ''
            fallback_updated = str(_acc.get('updated_at') or '') if _acc else ''
        snap = _snapshot_active_bundle(server)
        if snap is None:
            return False
        state_dir, sync_slot_id, meta, bundle_bytes, sha = snap
        try:
            remote = jp_account_sync.list_remote(state_dir, timeout=4)
        except Exception as err:
            print(f'JP accounts: auto-push skipped for {sync_slot_id} (remote check failed: {err})', flush=True)
            return False
        match = next(
            (s for s in remote.get('slots', []) if str(s.get('slot_id') or '') == sync_slot_id),
            None,
        )
        if match:
            remote_updated = str(match.get('updated_at') or '')
            remote_rank = int(match.get('rank') or 0)
            local_rank = int(meta.get('rank') or 0)
            if remote_rank > local_rank:
                print(f'JP accounts: auto-push skipped for {sync_slot_id} (remote rank ahead: {remote_rank} > {local_rank})', flush=True)
                return False
            ref_ts = synced_remote_at or (fallback_updated if has_prev_sha else '')
            if ref_ts and remote_updated and _parse_iso_ts(remote_updated) > _parse_iso_ts(ref_ts):
                print(f'JP accounts: auto-push skipped for {sync_slot_id} (remote is newer)', flush=True)
                return False
            if not ref_ts and remote_updated and fallback_updated and _parse_iso_ts(remote_updated) > _parse_iso_ts(fallback_updated):
                print(f'JP accounts: auto-push skipped for {sync_slot_id} (remote is newer)', flush=True)
                return False
        res = jp_account_sync.push_slot(state_dir, sync_slot_id, meta, bundle_bytes, timeout=10)
        slot_info = res.get('slot') if isinstance(res, dict) else None
        remote_updated = str(slot_info.get('updated_at') or '') if isinstance(slot_info, dict) else ''
        with server.STATE_LOCK:
            if remote_updated:
                idx = ensure_initialized(server)
                acc = _find_account(idx, idx['active_id'])
                if acc is not None:
                    acc['updated_at'] = remote_updated
                    acc['synced_remote_at'] = remote_updated
                    _save_index(state_dir, idx)
            jp_account_sync.update_config(state_dir, last_pushed_sha256=sha)
        with _AUTO_SYNC_LOCK:
            _LAST_AUTO_PUSH_AT = time.monotonic()
        print(f'JP accounts: auto-pushed {sync_slot_id} ({reason})', flush=True)
        return True
    except Exception as err:
        print(f'JP accounts: auto-push failed ({reason}): {err}', flush=True)
        return False
    finally:
        _AUTO_PUSH_INFLIGHT.release()


def schedule_auto_push(server, reason: str = 'checkpoint', immediate: bool = False) -> None:
    global _AUTO_PUSH_TIMER
    state_dir = _state_dir(server)
    cfg = jp_account_sync.load_config(state_dir)
    if not cfg.get('auto_sync') or not cfg.get('sync_key') or not cfg.get('pin'):
        return
    with _AUTO_SYNC_LOCK:
        now = time.monotonic()
        if not immediate and _LAST_AUTO_PUSH_AT and (now - _LAST_AUTO_PUSH_AT) < 60.0:
            return
        if _AUTO_PUSH_TIMER is not None:
            _AUTO_PUSH_TIMER.cancel()
            _AUTO_PUSH_TIMER = None
        delay = 2.0 if immediate else 10.0

        def _fire():
            global _AUTO_PUSH_TIMER
            with _AUTO_SYNC_LOCK:
                _AUTO_PUSH_TIMER = None
            _run_auto_push_now(server, reason=reason)

        timer = threading.Timer(delay, _fire)
        timer.daemon = True
        timer.start()
        _AUTO_PUSH_TIMER = timer


BATTLE_END_TOKENS = (
    'x5Unqg2d',
    'JiglLZx6',
    'v51PM7wj',
    'BQG1rm3y',
    '3cuPF20R',
    '4cACW7y3',
    'fBN47X2b',
    'fyp10Rrc',
    'WaPC2T6i',
    'os4k7C0b',
)


TITLE_INIT_REQIDS = frozenset({'75fYdNxq'})
TITLE_INIT_CLASSES = ('InitializeRequest',)

LOGIN_CHAIN_REQIDS = frozenset({
    'u7sHDCg4', 'X07iYtp5', '2eK5Vkr8', '4rjw5pnv',
    'AJhnI37s', 'Daud71Hn', 'vw9RP3i4', '4kA1Ne05', '6H1R9WID', 'lEHBdOEf',
})

LOGIN_CHAIN_CLASS_PREFIXES = (
    'LoginRequest', 'GetUserInfo', 'GetReinforcement',
    'RoutineHomeUpdate', 'LoginBonusRequest', 'RoutineEventUpdate',
    'RoutineWorldUpdate', 'GetHomeInfo', 'InformationRequest',
)


def _resolve_request_info(server, path: str) -> tuple[set[str], set[str]]:
    p = str(path or '').split('?', 1)[0]
    token = p.rsplit('/', 1)[-1]
    if token.endswith('.php'):
        token = token[:-4]
    req_ids: set[str] = {token} if token else set()
    classes: set[str] = set()
    by_token = getattr(getattr(server, 'State', None), 'by_token', None)
    if isinstance(by_token, dict) and token:
        for entry in by_token.get(token) or ():
            if isinstance(entry, dict):
                rid = str(entry.get('request_id') or '')
                cls = str(entry.get('class') or '')
                if rid:
                    req_ids.add(rid)
                if cls:
                    classes.add(cls)
    return req_ids, classes


def maybe_auto_push_for_request(server, path: str) -> None:
    global _LAST_GACHA_PULL, _LOGIN_STARTED
    try:
        p = str(path or '')
        req_ids, classes = _resolve_request_info(server, p)
        if (req_ids & TITLE_INIT_REQIDS) or any(c.startswith(TITLE_INIT_CLASSES) for c in classes):
            return
        if (req_ids & LOGIN_CHAIN_REQIDS) or any(c.startswith(LOGIN_CHAIN_CLASS_PREFIXES) for c in classes):
            _LOGIN_STARTED = True
            return
        if (req_ids & frozenset(BATTLE_END_TOKENS)) or any(c.endswith(('EndRequest', 'RetireRequest')) for c in classes):
            _LOGIN_STARTED = True
            schedule_auto_push(server, reason='battle_end', immediate=True)
            return
        player = getattr(server.State, 'player', None)
        if player is not None:
            last_pull = (player.data.get('gacha') or {}).get('last_pull')
            if _LAST_GACHA_PULL is _UNSET:
                _LAST_GACHA_PULL = last_pull
            elif last_pull and last_pull != _LAST_GACHA_PULL:
                _LAST_GACHA_PULL = last_pull
                schedule_auto_push(server, reason='gacha', immediate=True)
                return
        if 'gacha' in p.lower() or any('Gacha' in c for c in classes):
            schedule_auto_push(server, reason='gacha', immediate=True)
            return
        if _LOGIN_STARTED:
            schedule_auto_push(server, reason='save', immediate=False)
    except Exception as err:
        print(f'JP accounts: checkpoint check failed: {err}', flush=True)


def _parse_iso_ts(val: str) -> float:
    s = str(val or '').strip()
    if not s:
        return 0.0
    try:
        if s.endswith('Z'):
            s = s[:-1] + '+00:00'
        return datetime.fromisoformat(s).timestamp()
    except (ValueError, TypeError):
        return 0.0


def _local_effective_updated_at(state_dir: Path, acc: dict) -> str:
    local_updated = str(acc.get('updated_at') or '')
    save_path = state_dir / 'campaign.json'
    if save_path.is_file():
        try:
            mtime_iso = datetime.fromtimestamp(save_path.stat().st_mtime, tz=timezone.utc).strftime('%Y-%m-%dT%H:%M:%SZ')
            if _parse_iso_ts(mtime_iso) > _parse_iso_ts(local_updated):
                local_updated = mtime_iso
        except OSError:
            pass
    return local_updated


def _progress_tuple(campaign: dict | None) -> tuple[int, int, int, int]:
    if not isinstance(campaign, dict):
        return (0, 0, 0, 0)
    rank = campaign.get('rank') if isinstance(campaign.get('rank'), dict) else {}
    rank_level = int(rank.get('level') or 0)
    rank_exp = int(rank.get('exp') or 0)
    prog = campaign.get('progress') if isinstance(campaign.get('progress'), dict) else {}
    cleared = prog.get('cleared_missions')
    if cleared is None:
        cleared = campaign.get('cleared_missions') or campaign.get('missions')
    cleared_cnt = len(cleared) if isinstance(cleared, (list, dict, set)) else 0
    catchup = campaign.get('catchup') if isinstance(campaign.get('catchup'), dict) else {}
    jlb = campaign.get('jp_login_bonus') if isinstance(campaign.get('jp_login_bonus'), dict) else {}
    login_cnt = max(int(catchup.get('total_login_days') or 0), int(jlb.get('conn_seq') or 0))
    return (rank_level, rank_exp, cleared_cnt, login_cnt)


def _is_local_ahead(local_campaign: dict | None, remote_campaign: dict | None) -> bool:
    l_lvl, l_exp, l_clr, _ = _progress_tuple(local_campaign)
    r_lvl, r_exp, r_clr, _ = _progress_tuple(remote_campaign)
    if (l_lvl, l_exp) > (r_lvl, r_exp):
        return True
    if l_clr > r_clr:
        return True
    return False


def _active_bundle_sha256(state_dir: Path, acc: dict) -> str:
    live_campaign = _read_json(state_dir / 'campaign.json')
    if live_campaign is None:
        bundle = _build_bundle_dict(state_dir, acc, include_exported_at=False)
    else:
        sidecars = {}
        for name in SIDECAR_FILES:
            sc = _read_json(state_dir / name)
            if sc is not None:
                sidecars[name] = sc
        bundle = {
            'format': BUNDLE_FORMAT,
            'label': acc['label'],
            'campaign': live_campaign,
            'sidecars': sidecars,
        }
    return hashlib.sha256(json.dumps(bundle, ensure_ascii=False).encode('utf-8')).hexdigest()


def _auto_pull_on_startup_sync(
    server,
    list_timeout: int = 4,
    pull_timeout: int = 6,
    abort_if_logged_in: bool = False,
) -> bool:
    # auto_sync가 꺼져 있거나 이미 로그인했으면 pull도 마이그레이션도 실행하지 않는다.
    # pull 완료 후 같은 흐름에서 순차 마이그레이션해 campaign.json 읽기 레이스를 피한다.
    state_dir = _state_dir(server)
    cfg = jp_account_sync.load_config(state_dir)
    if not cfg.get('auto_sync', True):
        return False
    if abort_if_logged_in and _LOGIN_STARTED:
        return False
    result = _auto_pull_on_startup_sync_inner(server, list_timeout, pull_timeout, abort_if_logged_in)
    if not (abort_if_logged_in and _LOGIN_STARTED):
        maybe_migrate_legacy_plain_sync(server)
    return result


def _auto_pull_on_startup_sync_inner(
    server,
    list_timeout: int = 4,
    pull_timeout: int = 6,
    abort_if_logged_in: bool = False,
) -> bool:
    try:
        with server.STATE_LOCK:
            if abort_if_logged_in and _LOGIN_STARTED:
                print('JP accounts: auto-pull skipped before request (login already started)', flush=True)
                return False
            state_dir = _state_dir(server)
            cfg = jp_account_sync.load_config(state_dir)
            if not cfg.get('auto_sync') or not cfg.get('sync_key') or not cfg.get('pin'):
                return False
            idx = ensure_initialized(server)
            initial_active_id = idx['active_id']
            active_acc = _find_account(idx, initial_active_id)
            if not active_acc:
                return False
            sync_slot_id = active_acc.get('sync_slot_id') or active_acc['id']
            synced_updated = str(active_acc.get('synced_remote_at') or '')
            prev_pushed_sha = str(cfg.get('last_pushed_sha256') or '')
            has_unpushed = bool(prev_pushed_sha and _active_bundle_sha256(state_dir, active_acc) != prev_pushed_sha)

        remote = jp_account_sync.list_remote(state_dir, timeout=list_timeout)
        match = next(
            (s for s in remote.get('slots', []) if str(s.get('slot_id') or '') == sync_slot_id),
            None,
        )
        if not match:
            return False
        remote_updated = str(match.get('updated_at') or '')
        if not remote_updated or (synced_updated and _parse_iso_ts(remote_updated) <= _parse_iso_ts(synced_updated)):
            return False

        meta, bundle_bytes = jp_account_sync.pull_slot(state_dir, sync_slot_id, timeout=pull_timeout)
        raw_obj = json.loads(bundle_bytes.decode('utf-8'))
        campaign, sidecars, bundle_label = _extract_bundle(raw_obj)
        label = str(meta.get('label') or bundle_label or active_acc['label']).strip()[:40]

        with server.STATE_LOCK:
            if abort_if_logged_in and _LOGIN_STARTED:
                print(f'JP accounts: auto-pull skipped for {sync_slot_id} (login already started)', flush=True)
                return False
            idx = ensure_initialized(server)
            active_id = idx['active_id']
            acc = _find_account(idx, active_id)
            if not acc or active_id != initial_active_id or (acc.get('sync_slot_id') or acc['id']) != sync_slot_id:
                print(f'JP accounts: auto-pull skipped for {sync_slot_id} (active slot changed)', flush=True)
                return False
            slot_dir = _accounts_dir(state_dir) / active_id
            local_campaign = _read_json(state_dir / 'campaign.json') or _read_json(slot_dir / 'campaign.json')
            if _is_local_ahead(local_campaign, campaign):
                if prev_pushed_sha:
                    cur_cfg = jp_account_sync.load_config(state_dir)
                    cur_cfg['last_pushed_sha256'] = prev_pushed_sha
                    jp_account_sync.save_config(state_dir, cur_cfg)
                acc['synced_remote_at'] = remote_updated
                _save_index(state_dir, idx)
                print(f'JP accounts: auto-pull skipped for {sync_slot_id} (local progress ahead)', flush=True)
                return False
            if has_unpushed and not _is_local_ahead(campaign, local_campaign):
                print(f'JP accounts: auto-pull skipped for {sync_slot_id} (unpushed local changes)', flush=True)
                return False
            local_sidecars = {
                name: sc for name in SIDECAR_FILES
                for sc in (_read_json(slot_dir / name),) if sc is not None
            }
            if (
                local_campaign is not None
                and json.dumps(local_campaign, sort_keys=True, ensure_ascii=False)
                == json.dumps(campaign, sort_keys=True, ensure_ascii=False)
                and json.dumps(local_sidecars, sort_keys=True, ensure_ascii=False)
                == json.dumps(sidecars, sort_keys=True, ensure_ascii=False)
            ):
                acc['updated_at'] = remote_updated
                acc['synced_remote_at'] = remote_updated
                _save_index(state_dir, idx)
                return False
            _backup_current_save(state_dir)
            slot_dir.mkdir(parents=True, exist_ok=True)
            _atomic_write_text(slot_dir / 'campaign.json', json.dumps(campaign, ensure_ascii=False))
            for name in SIDECAR_FILES:
                dst = slot_dir / name
                if name in sidecars:
                    _atomic_write_text(dst, json.dumps(sidecars[name], ensure_ascii=False))
                elif dst.is_file():
                    dst.unlink()
            acc['label'] = label
            acc['updated_at'] = remote_updated
            acc['synced_remote_at'] = remote_updated
            _save_index(state_dir, idx)
            _copy_slot_to_state(state_dir, active_id)
            _reload_server_player(server)
            cur_cfg = jp_account_sync.load_config(state_dir)
            cur_cfg['last_pushed_sha256'] = _active_bundle_sha256(state_dir, acc)
            jp_account_sync.save_config(state_dir, cur_cfg)
        print(f'JP accounts: auto-pulled {sync_slot_id} ({remote_updated})', flush=True)
        return True
    except Exception as err:
        print(f'JP accounts: auto-pull skipped ({err})', flush=True)
        return False


def wait_for_startup_pull_if_login(server, path: str, timeout: float = 4.0) -> None:
    t = _STARTUP_PULL_THREAD
    if t is None or not t.is_alive():
        return
    req_ids, classes = _resolve_request_info(server, str(path or ''))
    if (req_ids & TITLE_INIT_REQIDS) or any(c.startswith(TITLE_INIT_CLASSES) for c in classes):
        return
    if (req_ids & LOGIN_CHAIN_REQIDS) or any(c.startswith(LOGIN_CHAIN_CLASS_PREFIXES) for c in classes):
        t.join(timeout=timeout)


def auto_pull_on_startup(server, background: bool = False) -> bool:
    global _STARTUP_PULL_THREAD
    if background:
        t = threading.Thread(
            target=_auto_pull_on_startup_sync,
            args=(server, 2, 4, True),
            name='jp-accounts-autopull',
            daemon=True,
        )
        _STARTUP_PULL_THREAD = t
        t.start()
        return True
    return _auto_pull_on_startup_sync(server)


def maybe_migrate_legacy_plain_sync(server) -> bool:
    """레거시 EXV1 원격 슬롯의 in-place 비암호화 평문화 1회 마이그레이션.

    원격 정본을 fetch_slot_raw로 그대로 가져와 평문화하므로 로컬 세이브가
    원격을 덮어쓸 경로가 없다. 원격이 없을 때만 실제 진행한 로컬 세이브를 올린다.
    모든 예외는 삼키고 False를 반환하며, 성공 때만 plain_migrated_v1 마커를 남긴다.
    """
    if not _AUTO_PUSH_INFLIGHT.acquire(blocking=False):
        return False
    try:
        state_dir = _state_dir(server)
        cfg = jp_account_sync.load_config(state_dir)
        if cfg.get('plain_migrated_v1'):
            return False
        if not cfg.get('auto_sync', True):
            return False
        if not cfg.get('sync_key') or not cfg.get('pin'):
            return False
        pin = str(cfg['pin'])
        with server.STATE_LOCK:
            idx = ensure_initialized(server)
            acc = _find_account(idx, idx['active_id'])
            if acc is None:
                return False
            sync_slot_id = acc.get('sync_slot_id') or acc['id']
            if not SAFE_ID_RE.match(str(sync_slot_id)):
                sync_slot_id = acc['id']
        sync_slot_id = str(sync_slot_id)

        fetched = jp_account_sync.fetch_slot_raw(state_dir, sync_slot_id, timeout=10)
        if fetched is not None:
            raw, remote_meta = fetched
            if not raw.startswith(jp_account_sync.ENC_MAGIC):
                jp_account_sync.update_config(state_dir, plain_migrated_v1=True)
                return True
            bundle_bytes = jp_account_sync._safe_gzip_decompress(
                jp_account_sync.decrypt_blob(raw, pin))
            meta = dict(remote_meta) if isinstance(remote_meta, dict) else {}
            if not str(meta.get('label') or '').strip():
                meta['label'] = '레거시 비암호화 세이브'
            meta['migration'] = 'legacy-plain-migration'
            jp_account_sync.push_slot(state_dir, sync_slot_id, meta, bundle_bytes, timeout=10)
            jp_account_sync.update_config(state_dir, plain_migrated_v1=True)
            print(f'JP accounts: [legacy-plain-migration] converted remote {sync_slot_id} to plain gzip', flush=True)
            return True

        # 원격 슬롯이 없을 때만 실제 플레이 진행이 있는 로컬 세이브를 1회 업로드한다.
        with server.STATE_LOCK:
            idx = ensure_initialized(server)
            acc = _find_account(idx, idx['active_id'])
            if acc is None:
                return False
            slot_path = _accounts_dir(state_dir) / acc['id'] / 'campaign.json'
            campaign = _read_json(slot_path) if slot_path.is_file() else None
            if not isinstance(campaign, dict):
                return False
            summary = summarize_save(campaign)
            prog = campaign.get('progress') if isinstance(campaign.get('progress'), dict) else {}
            cleared = prog.get('cleared_missions')
            cleared_cnt = len(cleared) if isinstance(cleared, (list, dict, set)) else 0
            if not (int(summary['rank'] or 0) >= 2 or cleared_cnt > 0):
                return False
            idx = sync_active_to_slot(server)
            acc = _find_account(idx, idx['active_id'])
            if acc is None:
                return False
            bundle = _build_bundle_dict(state_dir, acc, include_exported_at=False)
            summary = summarize_save(bundle['campaign'])
            local_label = str(acc.get('label') or '').strip() or '레거시 비암호화 세이브'
            meta = {
                'label': local_label,
                'user_id': summary['user_id'],
                'handle_name': summary['handle_name'],
                'rank': summary['rank'],
                'lapis': summary['lapis'],
                'unit_count': summary['unit_count'],
                'migration': 'legacy-plain-migration',
            }
            bundle_bytes = json.dumps(bundle, ensure_ascii=False).encode('utf-8')
            bundle_sha = hashlib.sha256(bundle_bytes).hexdigest()
        jp_account_sync.push_slot(state_dir, sync_slot_id, meta, bundle_bytes, timeout=10)
        jp_account_sync.update_config(state_dir, plain_migrated_v1=True, last_pushed_sha256=bundle_sha)
        print(f'JP accounts: [legacy-plain-migration] uploaded local {sync_slot_id} as plain gzip', flush=True)
        return True
    except Exception as err:
        print(f'JP accounts: legacy plain migration skipped ({err!r})', flush=True)
        return False
    finally:
        _AUTO_PUSH_INFLIGHT.release()

