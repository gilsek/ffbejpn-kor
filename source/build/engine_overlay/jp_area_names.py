import hashlib
import json
from pathlib import Path

TOKEN = 'Fvix6V0n'
KEY = 'pR2DHS6i'
DAT_NAME = 'Ver1543_%s.dat' % TOKEN
AREA_FIELD = 'uv60hgDW'
NAME_FIELD = 'G4L0YIB2'

AREA_NAMES = {
    '1000': '영웅의 탑 β NORMAL',
    '1001': '영웅의 탑 β HARD',
    '1002': '11월 영웅의 탑 NORMAL',
    '1003': '11월 영웅의 탑 HARD',
    '1004': '5주년 영웅의 탑 NORMAL',
    '1005': '5주년 영웅의 탑 HARD',
    '1006': '카도마츠의 탑 NORMAL',
    '1007': '카도마츠의 탑 HARD',
}

TOWER_ROW_ORDER = ('1000', '1001', '1004', '1005', '1002', '1003', '1006', '1007')


def reorder_tower_rows(entries):
    """entries: [(encoded_line, area_id)] -> ([line, ...], moved)"""
    slots = [i for i, (_line, area) in enumerate(entries) if area in TOWER_ROW_ORDER]
    lines = [line for line, _area in entries]
    if len(slots) != len(TOWER_ROW_ORDER):
        return lines, 0
    if sorted(entries[i][1] for i in slots) != sorted(TOWER_ROW_ORDER):
        return lines, 0
    ranked = sorted((entries[i] for i in slots), key=lambda e: TOWER_ROW_ORDER.index(e[1]))
    moved = 0
    for slot, (line, _area) in zip(slots, ranked):
        moved += line != lines[slot]
        lines[slot] = line
    return lines, moved


def _crypto():
    from ffbe_crypto import cbc_decrypt, cbc_encrypt, key16
    return cbc_decrypt, cbc_encrypt, key16


def _decode_line(line, key, cbc_decrypt):
    try:
        raw = cbc_decrypt(key, line)
    except Exception:                       # noqa: BLE001 - a foreign revision must not abort boot
        return None
    for _ in range(3):
        try:
            obj = json.loads(raw.decode('utf-8'))
        except (UnicodeDecodeError, ValueError):
            pad = raw[-1] if raw else 0
            if not 1 <= pad <= 16 or raw[-pad:] != bytes([pad]) * pad:
                return None
            raw = raw[:-pad]
            continue
        return obj if isinstance(obj, dict) else None
    return None


def _double_pad(line, key, cbc_decrypt):
    try:
        first = cbc_decrypt(key, line)
    except Exception:                       # noqa: BLE001
        return False
    pad = first[-1] if first else 0
    return 1 <= pad <= 16 and first[-pad:] == bytes([pad]) * pad


def patch_text(text, cbc_decrypt=None, cbc_encrypt=None, key16=None):
    if cbc_decrypt is None:
        cbc_decrypt, cbc_encrypt, key16 = _crypto()
    key = key16(KEY)
    lines = [line for line in text.splitlines() if line.strip()]
    double_pad = _double_pad(lines[0], key, cbc_decrypt) if lines else False
    changed = 0
    entries = []
    for line in lines:
        row = _decode_line(line, key, cbc_decrypt)
        area = str((row or {}).get(AREA_FIELD))
        want = AREA_NAMES.get(area)
        body = line
        if row is not None and want is not None and row.get(NAME_FIELD) != want:
            row[NAME_FIELD] = want
            body = cbc_encrypt(key, json.dumps(row, ensure_ascii=False, separators=(',', ':')).encode('utf-8'),
                               double_pad=double_pad)
            changed += 1
        entries.append((body, area if row is not None else ''))
    out, moved = reorder_tower_rows(entries)
    if not changed and not moved:
        return None, 0
    return '\n'.join(out) + '\n', changed


def _candidates(native_files):
    native_files = Path(native_files)
    return (native_files / 'ffbe' / 'mst_ko' / DAT_NAME,
            native_files / 'res' / 'mst' / DAT_NAME,
            native_files / 'ffbe' / 'mst' / DAT_NAME,
            native_files / DAT_NAME)


def carries_tower_patch(text, cbc_decrypt=None, cbc_encrypt=None, key16=None):
    if cbc_decrypt is None:
        cbc_decrypt, _cbc_encrypt, key16 = _crypto()
    key = key16(KEY)
    order = []
    names = {}
    for line in text.splitlines():
        if not line.strip():
            continue
        row = _decode_line(line, key, cbc_decrypt)
        if row is None:
            continue
        area = str(row.get(AREA_FIELD))
        if area in TOWER_ROW_ORDER:
            order.append(area)
            names[area] = row.get(NAME_FIELD)
    if tuple(order) != TOWER_ROW_ORDER:
        return False
    return all(names.get(area) == want for area, want in AREA_NAMES.items())


def _targets(native_files):
    native_files = Path(native_files)
    targets = [native_files / DAT_NAME,                        # native MST_ASYNC loader reads this
               native_files / 'ffbe' / 'mst_ko' / DAT_NAME]    # resource URL hook fallback
    ios_target = native_files / 'ffbe' / 'mst' / DAT_NAME
    if ios_target.is_file():
        targets.append(ios_target)
    return targets


def apply(native_files):
    native_files = Path(native_files)
    sources = [p for p in _candidates(native_files) if p.is_file()]
    if not sources:
        return 'missing'
    data = None
    for source in sources:
        try:
            text = source.read_bytes().decode('ascii')
        except (OSError, UnicodeDecodeError):
            continue
        if carries_tower_patch(text):
            data = text.encode('ascii')
            break
    if data is None:
        source = max(sources, key=lambda p: len(p.read_bytes().splitlines()))
        try:
            text, _changed = patch_text(source.read_bytes().decode('ascii'))
        except (OSError, UnicodeDecodeError):
            return 'missing'
        if text is None or not carries_tower_patch(text):
            print('JP area names: %s has no patchable tower rows' % DAT_NAME, flush=True)
            return 'unchanged'
        data = text.encode('ascii')

    from jp_korean import _unlink_index_files, _write_dat_atomic
    digest = hashlib.sha256(data).digest()
    wrote = []
    failed = []
    for target in _targets(native_files):
        try:
            if target.is_file() and hashlib.sha256(target.read_bytes()).digest() == digest:
                continue
        except OSError:
            pass
        try:
            _write_dat_atomic(target, data)
        except OSError as exc:
            failed.append(target)
            print('JP area names: write failed %s (%r)' % (target, exc), flush=True)
            continue
        wrote.append(target)
    if wrote:
        try:
            _unlink_index_files(native_files, TOKEN, DAT_NAME)
        except OSError:
            pass
        print('JP area names: %d tower names, gate order -> %s (%d lines)'
              % (len(AREA_NAMES), ', '.join(str(t) for t in wrote), len(data.splitlines())), flush=True)
    elif not failed:
        print('JP area names: %s already carries the tower names and gate order' % DAT_NAME, flush=True)
    if failed:
        return 'partial' if wrote else 'failed'
    return 'patched' if wrote else 'ok'


def apply_to_server(server):
    from jp_korean import _resolve_native_files
    native_files = _resolve_native_files(server)
    if native_files is None:
        return 'missing'
    return apply(native_files)
