"""JP 전투 응답에 포함된 몬스터 이름에 기존 한국어 번역을 적용하고 마스터 패치를 반영한다."""
import base64
import hashlib
import json
import os
import re
import time
from pathlib import Path

_HANGUL_RE = re.compile(r'[\uac00-\ud7a3]')

GROUPS = ('bV34YIJQ', 'wbet57nF')

_DAT_IV = b'dZMjkk8gFDzKHlsx'
_DAT_KEYS = {
    'QH70YTbz': 'TBR67CKE',  # F_EMBED_MESSAGE_MST
    'SsidX62G': 'UW0D8ouL',  # F_UNIT_MST
    'WbK40XqE': 'xMV0p4Ij',  # F_PARTY_SKILL_MST
    'c5T4PIyL': '6q3eIR9k',  # F_LIMITBURST_MST
    'b2VdS9Pv': '6wm49Yur',  # F_EXPLORE_AREA_MST
    '1jVfJ6CB': '0WaTe2ZH',  # F_EXPLORE_TIME_MST
    '35SAR4Ui': 'Zkw9dR0q',  # F_UNIT_SUB_CATEGORY_GROUP_MST
    '7FGj2bCh': 'B2Ka3kft',  # F_ABILITY_EXPLAIN_MST
    '7zEc85n1': 'V4wZA7Hn',  # F_CLSM_ROUND_MST
    'v5aCt9ne': 'g7VmK5a9',  # F_SEASON_EVENT_GROUP_FRIEND_LV_MST
    'DQ71KBSd': 'uJTgZ67c',  # F_STATIC_PARTY_DECK_MST
    '1ks9q4Pj': 'X0FA6Ewh',  # F_SHOP_MST
    'gd74jWQn': 'gY7NiJL8',  # F_RB_SS_MST
    'TK61DudV': '4sPQ8aXo',  # F_ABILITY_MST
    'w5JFGPh3': 'J2u0YBPr',  # F_SACRIFICE_MST
    'Y3H1q2XS': 'sJ57WxDK',  # F_CHAIN_GROUP_MST
    'Da62x85q': 'zU6L4Gng',  # F_UNIT_EXPLAIN_MST
    'i7STtbw8': 'o28ckLUb',  # F_BATTLE_SCRIPT_MST
    '6ucn8IZ4': 'Nwj61fSm',  # F_CLSM_CAPTURE_MST
    '1CUX0Qwr': 'L3f8nko1',  # F_ITEM_MST
    'E7YMdK3P': 'TERM4PD7',  # F_ITEM_EXPLAIN_MST
    'GL9t6cMF': '8Dx2QUZS',  # F_CHALLENGE_MST
    'SuM2XA05': 'UyE6HP3h',  # F_EMBLEM_ITEM_MST
    '2qDEnLF9': '7FmTj0hp',  # F_MEDAL_EXCHANGE_MST
    '4b6NcpLo': 'wd1t3MPf',  # F_SP_CHALLENGE_MST
}


def localize_monsters(spec, names):
    if not isinstance(spec, dict):
        return spec
    result = dict(spec)
    for group in GROUPS:
        rows = spec.get(group)
        if not isinstance(rows, list):
            continue
        result[group] = [dict(row, G4L0YIB2=names[row['G4L0YIB2']])
                         if isinstance(row, dict) and row.get('G4L0YIB2') in names else row
                         for row in rows]
    return result


def localize_skills(spec, skills):
    """ID·원문이 일치하는 표시 이름과 정확히 일치한 효과 표시 문구를 바꾼다."""
    if not isinstance(spec,dict) or not isinstance(spec.get('Wp39QX52'),list):
        return spec
    result=dict(spec)
    def localized(row):
        if not isinstance(row,dict):return row
        entry=skills.get(str(row.get('6E5u1xrs')))
        src_val = entry.get('source') if isinstance(entry, dict) else None
        tr_val = entry.get('translation') if isinstance(entry, dict) else None
        if src_val is not None and tr_val is not None and row.get('G4L0YIB2')==src_val:
            result=dict(row,G4L0YIB2=tr_val)
            eff_src = entry.get('effect_source')
            eff_tr = entry.get('effect_translation')
            if eff_src is not None and eff_tr is not None and row.get('Ha9G5sCS')==eff_src:
                result['Ha9G5sCS']=eff_tr
            return result
        return row
    result['Wp39QX52']=[localized(row) for row in spec['Wp39QX52']]
    return result


def _sha256_file(path):
    digest = hashlib.sha256()
    with path.open('rb') as handle:
        for chunk in iter(lambda: handle.read(262144), b''):
            digest.update(chunk)
    return digest.hexdigest()


def _write_dat_atomic(target, data):
    target.parent.mkdir(parents=True, exist_ok=True)
    old_mtime = target.stat().st_mtime if target.is_file() else 0.0
    tmp = target.with_suffix('.dat.tmp')
    tmp.write_bytes(data)
    new_mtime = max(time.time(), old_mtime + 2.0)
    os.utime(tmp, (new_mtime, new_mtime))
    os.replace(tmp, target)


def _decrypt_dat_line(line, token):
    """Decrypt one AES-128-CBC master .dat line and return the parsed JSON dict, or None."""
    key_str = _DAT_KEYS.get(token)
    if not key_str or not line:
        return None
    try:
        from cryptography.hazmat.primitives.ciphers import Cipher, algorithms, modes
    except ImportError:
        return None
    try:
        data = base64.b64decode(line.strip(), validate=True)
        if len(data) < 16 or len(data) % 16 != 0:
            return None
        raw_key = key_str.encode('utf-8')[:16]
        key = raw_key + b'\x00' * (16 - len(raw_key))
        dec = Cipher(algorithms.AES(key), modes.CBC(_DAT_IV)).decryptor()
        out = dec.update(data) + dec.finalize()
        if not out or not 1 <= out[-1] <= 16 or out[-out[-1]:] != bytes([out[-1]]) * out[-1]:
            return None
        raw = out[:-out[-1]]
        for _ in range(3):
            try:
                obj = json.loads(raw.decode('utf-8'))
                if isinstance(obj, dict):
                    return obj
            except (UnicodeDecodeError, json.JSONDecodeError):
                pass
            pad = raw[-1] if raw else 0
            if not 1 <= pad <= 16 or raw[-pad:] != bytes([pad]) * pad:
                return None
            raw = raw[:-pad]
    except Exception:
        return None
    return None


def _verify_dat_line(line, token):
    """Decrypt one AES-128-CBC master .dat line and confirm it parses as a JSON object."""
    return _decrypt_dat_line(line, token) is not None


def _has_hangul(obj) -> bool:
    if isinstance(obj, str):
        return bool(_HANGUL_RE.search(obj))
    if isinstance(obj, dict):
        return any(_has_hangul(v) for v in obj.values())
    if isinstance(obj, list):
        return any(_has_hangul(v) for v in obj)
    return False


def _spec_sample_indices(spec_lines: dict) -> tuple:
    if not spec_lines:
        return ()
    idxs = sorted(int(k) for k in spec_lines)
    return tuple(sorted({idxs[0], idxs[len(idxs) // 2], idxs[-1]}))


def _verify_ko_superset(lines, token: str, spec_lines: dict, sample_indices: tuple) -> bool:
    """Confirm sampled spec['lines'] indices either match spec or decrypt to Hangul JSON."""
    if not sample_indices:
        return False
    for idx in sample_indices:
        if not (0 <= idx < len(lines)):
            return False
        if lines[idx] == spec_lines.get(str(idx)):
            continue
        obj = _decrypt_dat_line(lines[idx], token)
        if obj is None or not _has_hangul(obj):
            return False
    return True


def _extract_token(bname: str) -> str:
    parts = bname.split('_', 1)
    return parts[1].rsplit('.', 1)[0] if len(parts) == 2 else ''


def _verify_dat_lines(lines, token, sample_indices=()):
    """Verify head, middle, tail (and optional sample indices) decrypt to valid JSON dicts."""
    if not lines or not token:
        return False
    idxs = {0, len(lines) - 1}
    if len(lines) > 2:
        idxs.add(len(lines) // 2)
    for idx in sample_indices:
        if 0 <= idx < len(lines):
            idxs.add(idx)
    return all(_verify_dat_line(lines[i], token) for i in sorted(idxs))


def _patch_one_dat(target, spec):
    if not target.is_file():
        return 'missing'
    try:
        raw = target.read_bytes()
    except OSError as exc:
        print('JP_KOREAN mst_ko_patch skip ' + target.name + ' err=' + repr(exc), flush=True)
        return 'mismatch'
    if hashlib.sha256(raw).hexdigest() == spec['sha256']:
        return 'ok'
    try:
        lines = raw.decode('ascii').splitlines()
    except UnicodeDecodeError as exc:
        print('JP_KOREAN mst_ko_patch skip ' + target.name + ' err=' + repr(exc), flush=True)
        return 'mismatch'
    token = _extract_token(target.name)
    if len(lines) > spec['total_lines']:
        if _verify_dat_lines(lines, token):
            print('JP_KOREAN mst_ko_patch skip_extended ' + target.name + ' line_count=' + str(len(lines)), flush=True)
            return 'extended'
        print('JP_KOREAN mst_ko_patch skip_corrupt_extended ' + target.name + ' line_count=' + str(len(lines)), flush=True)
        return 'mismatch'
    if len(lines) != spec['total_lines']:
        print('JP_KOREAN mst_ko_patch skip ' + target.name + ' line_count=' + str(len(lines)), flush=True)
        return 'mismatch'
    eol = spec['eol']
    norm_data = (eol.join(lines) + eol).encode('ascii')
    if hashlib.sha256(norm_data).hexdigest() == spec['sha256']:
        return 'ok'
    patched_lines = list(lines)
    for idx_str, new_line in spec['lines'].items():
        patched_lines[int(idx_str)] = new_line
    data = (eol.join(patched_lines) + eol).encode('ascii')
    got_sha = hashlib.sha256(data).hexdigest()
    if got_sha != spec['sha256']:
        spec_lines = spec.get('lines') or {}
        sample = _spec_sample_indices(spec_lines)
        if _verify_dat_lines(lines, token, sample) and _verify_ko_superset(lines, token, spec_lines, sample):
            print('JP_KOREAN mst_ko_patch skip_updated ' + target.name + ' sha=' + hashlib.sha256(raw).hexdigest()[:12], flush=True)
            return 'ko_superset'
        print('JP_KOREAN mst_ko_patch skip ' + target.name + ' sha_mismatch=' + got_sha[:12], flush=True)
        return 'mismatch'
    try:
        _write_dat_atomic(target, data)
    except OSError as exc:
        print('JP_KOREAN mst_ko_patch write failed ' + target.name + ' err=' + repr(exc), flush=True)
        return 'mismatch'
    return 'patched'


def _unlink_index_files(native_files: Path, token: str, bname: str = ''):
    """Remove stale client .i index files for one master table across Android/iOS mst directories."""
    candidates = [token + '.i']
    if bname:
        stem = bname.rsplit('.', 1)[0]
        for extra in (stem + '.i', bname + '.i'):
            if extra not in candidates:
                candidates.append(extra)
    for folder in (
        native_files,
        native_files / 'ffbe' / 'mst',
        native_files / 'ffbe' / 'mst_ko',
    ):
        for cname in candidates:
            idx_file = folder / cname
            if idx_file.is_file():
                try:
                    idx_file.unlink()
                except OSError:
                    pass


def _files_sig(native_files: Path, files: dict) -> str:
    digest = hashlib.sha256()
    for name in sorted(files):
        for idx, p in enumerate((native_files / name, native_files / 'ffbe' / 'mst' / name, native_files / 'ffbe' / 'mst_ko' / name)):
            try:
                st = p.stat()
                digest.update(f'{st.st_size}:{st.st_mtime_ns}|'.encode('ascii'))
                if idx == 0 and st.st_size > 0:
                    with p.open('rb') as fh:
                        digest.update(fh.read(4096))
                        if st.st_size > 4096:
                            fh.seek(max(0, st.st_size - 4096))
                            digest.update(fh.read(4096))
                    digest.update(b'|')
            except OSError:
                digest.update(b'0:0|')
    return digest.hexdigest()[:16]


def _extended_fingerprint(path: Path) -> str:
    """Return 'name:lines:size:sha16' fingerprint for an extended .dat file."""
    raw = path.read_bytes()
    line_count = len(raw.splitlines())
    sha16 = hashlib.sha256(raw).hexdigest()[:16]
    return f'{path.name}:{line_count}:{len(raw)}:{sha16}'


def apply_mst_ko_patch(server):
    """Apply unit/master Korean line patch in place inside files/ on first launch."""
    st = getattr(server, 'st', None)
    state_file = getattr(st, 'STATE_FILE', None)
    if not state_file:
        return
    patch_path = Path(__file__).with_name('jp_mst_ko_patch.json')
    if not patch_path.is_file():
        return
    patch = json.loads(patch_path.read_text(encoding='utf-8'))
    version = str(patch.get('version') or '')
    files = patch.get('files') or {}
    if not version or not files:
        return
    root = Path(state_file).resolve().parent.parent
    native_files = root.parent
    stamp_ver = version + ':ios_mst_idx3'
    stamp = root / 'mst_ko_patch.stamp'
    try:
        stamped = stamp.read_text(encoding='utf-8').strip()
    except (OSError, UnicodeDecodeError):
        stamped = ''
    need_idx_repair = (stamped == version + ':ios_mst')
    cur_sig = _files_sig(native_files, files)
    stamp_prefix = stamp_ver + '|' + cur_sig
    if not need_idx_repair and (stamped == stamp_prefix or stamped.startswith(stamp_prefix + '|')):
        return

    applied = 0
    ios_applied = 0
    verified = 0
    present_count = 0
    changed_files = []
    ext_fps = []
    for bname, spec in sorted(files.items()):
        target = native_files / bname
        ffbe_copy = native_files / 'ffbe' / 'mst_ko' / bname
        ios_mst_copy = native_files / 'ffbe' / 'mst' / bname
        bundled = Path(__file__).with_name(bname)
        sync_ok = True
        file_modified = False
        status = _patch_one_dat(target, spec)
        if status == 'patched':
            file_modified = True
        if status in ('missing', 'mismatch') and ffbe_copy.is_file():
            ffbe_status = _patch_one_dat(ffbe_copy, spec)
            if ffbe_status == 'patched':
                file_modified = True
            if ffbe_status in ('patched', 'ok', 'extended', 'ko_superset'):
                try:
                    _write_dat_atomic(target, ffbe_copy.read_bytes())
                    file_modified = True
                    status = ffbe_status if ffbe_status in ('extended', 'ko_superset') else 'patched'
                except OSError as exc:
                    print('JP_KOREAN mst_ko_patch copy_from_ffbe failed ' + bname + ' err=' + repr(exc), flush=True)
                    sync_ok = False
        if status in ('missing', 'mismatch') and bundled.is_file():
            try:
                bundled_bytes = bundled.read_bytes()
                if hashlib.sha256(bundled_bytes).hexdigest() == spec['sha256']:
                    _write_dat_atomic(target, bundled_bytes)
                    _write_dat_atomic(ffbe_copy, bundled_bytes)
                    file_modified = True
                    status = 'patched'
                    print('JP_KOREAN mst_ko_patch restored ' + bname, flush=True)
            except OSError as exc:
                print('JP_KOREAN mst_ko_patch restore failed ' + bname + ' err=' + repr(exc), flush=True)
                sync_ok = False
        token = _extract_token(bname)
        if status == 'patched':
            applied += 1
        if status == 'extended':
            if ffbe_copy.is_file() and target.is_file():
                try:
                    if _sha256_file(ffbe_copy) != _sha256_file(target):
                        _write_dat_atomic(ffbe_copy, target.read_bytes())
                        file_modified = True
                except OSError as exc:
                    print('JP_KOREAN mst_ko_patch sync_ffbe failed ' + bname + ' err=' + repr(exc), flush=True)
                    sync_ok = False
        elif ffbe_copy.is_file():
            ffbe_res = _patch_one_dat(ffbe_copy, spec)
            if ffbe_res == 'patched':
                file_modified = True
            if ffbe_res not in ('ok', 'patched', 'extended', 'ko_superset'):
                sync_ok = False
        elif bundled.is_file() and target.is_file():
            try:
                _write_dat_atomic(ffbe_copy, target.read_bytes())
                file_modified = True
            except OSError:
                sync_ok = False
        if status in ('extended', 'ko_superset') and target.is_file():
            try:
                ext_fps.append(_extended_fingerprint(target))
            except OSError:
                sync_ok = False

        ios_status = 'none'
        ios_ok = True
        if ios_mst_copy.is_file():
            ios_status = _patch_one_dat(ios_mst_copy, spec)
            if ios_status == 'patched':
                file_modified = True
            if status == 'extended' and target.is_file():
                try:
                    if _sha256_file(ios_mst_copy) != _sha256_file(target):
                        _write_dat_atomic(ios_mst_copy, target.read_bytes())
                        file_modified = True
                    ios_status = 'extended'
                except OSError as exc:
                    print('JP_KOREAN mst_ko_patch sync_ios failed ' + bname + ' err=' + repr(exc), flush=True)
                    ios_status = 'mismatch'
            elif ios_status in ('missing', 'mismatch') and status in ('ok', 'patched', 'ko_superset') and target.is_file():
                try:
                    _write_dat_atomic(ios_mst_copy, target.read_bytes())
                    file_modified = True
                    ios_status = 'ko_superset' if status == 'ko_superset' else 'patched'
                except OSError:
                    ios_status = 'mismatch'
            if ios_status == 'patched':
                ios_applied += 1
            ios_ok = ios_status in ('ok', 'patched', 'extended', 'ko_superset')
        if file_modified:
            changed_files.append(bname)
        if file_modified or need_idx_repair:
            _unlink_index_files(native_files, token, bname)
        is_present = target.is_file() or ffbe_copy.is_file() or ios_mst_copy.is_file()
        if is_present:
            present_count += 1
        if is_present and (status in ('ok', 'patched', 'extended', 'ko_superset') or (not target.exists() and ios_mst_copy.is_file())) and ios_ok and sync_ok:
            verified += 1

    all_present_verified = present_count > 0 and verified == present_count
    if all_present_verified:
        ext_sig = ','.join(ext_fps)
        new_stamp = stamp_ver + '|' + _files_sig(native_files, files) + ('|' + ext_sig if ext_sig else '')
        try:
            stamp.write_text(new_stamp, encoding='utf-8')
        except OSError:
            pass
    print(
        'JP_KOREAN mst_ko_patch applied=' + str(applied)
        + ' ios_applied=' + str(ios_applied)
        + ' changed=' + str(len(changed_files))
        + ' verified=' + str(verified)
        + '/' + str(present_count) + ' (spec=' + str(len(files)) + ') extended=' + str(len(ext_fps))
        + ' version=' + version[:12],
        flush=True,
    )


_INSTALLED = False


def install(server):
    global _INSTALLED
    if _INSTALLED:
        return
    apply_mst_ko_patch(server)
    try:
        import jp_story_patch
    except ImportError:
        from . import jp_story_patch
    jp_story_patch.apply_story_ko_patch(server)
    names = json.loads(Path(__file__).with_name('jp_monster_names_ko.json').read_text(encoding='utf-8'))
    skills = json.loads(Path(__file__).with_name('jp_monster_skills_ko.json').read_text(encoding='utf-8'))
    # capture_server는 함수를 직접 import하므로 실제 호출자의 바인딩을 감싼다.
    original = server.reply_pipeline
    def reply(*args, **kwargs):
        return localize_skills(localize_monsters(original(*args, **kwargs), names),skills)
    server.reply_pipeline = reply
    _INSTALLED = True
    print('JP_KOREAN monster-name pairs=' + str(len(names)), flush=True)
    print('JP_KOREAN monster-skill ids=' + str(len(skills)), flush=True)
