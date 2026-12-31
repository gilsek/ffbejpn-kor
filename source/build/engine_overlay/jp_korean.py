import base64
import hashlib
import json
import os
import re
import threading
import time
import urllib.parse
from pathlib import Path

_HANGUL_RE = re.compile(r'[\uac00-\ud7a3]')

GROUPS = ('bV34YIJQ', 'wbet57nF')
_INITIALIZE_REQUEST_ID = '75fYdNxq'
_MST_INDEX_LOCK = threading.Lock()

_DAT_IV = b'dZMjkk8gFDzKHlsx'
_DAT_KEYS = {
    'QH70YTbz': 'TBR67CKE',
    'SsidX62G': 'UW0D8ouL',
    'WbK40XqE': 'xMV0p4Ij',
    'c5T4PIyL': '6q3eIR9k',
    'b2VdS9Pv': '6wm49Yur',
    '1jVfJ6CB': '0WaTe2ZH',
    '35SAR4Ui': 'Zkw9dR0q',
    '7FGj2bCh': 'B2Ka3kft',
    '7zEc85n1': 'V4wZA7Hn',
    'v5aCt9ne': 'g7VmK5a9',
    'DQ71KBSd': 'uJTgZ67c',
    '1ks9q4Pj': 'X0FA6Ewh',
    'gd74jWQn': 'gY7NiJL8',
    'TK61DudV': '4sPQ8aXo',
    'w5JFGPh3': 'J2u0YBPr',
    'Y3H1q2XS': 'sJ57WxDK',
    'Da62x85q': 'zU6L4Gng',
    'i7STtbw8': 'o28ckLUb',
    '6ucn8IZ4': 'Nwj61fSm',
    '1CUX0Qwr': 'L3f8nko1',
    'E7YMdK3P': 'TERM4PD7',
    'GL9t6cMF': '8Dx2QUZS',
    'SuM2XA05': 'UyE6HP3h',
    '2qDEnLF9': '7FmTj0hp',
    '4b6NcpLo': 'wd1t3MPf',
    '1Bj4oy5Q': '9bEA2SYP',
}

_DUNGEON_MST_TOKEN = '1Bj4oy5Q'
_REMOVED_DUNGEON_IDS = frozenset(('90009', '101101', '101201', '101401', '101501', '101601'))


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


def _make_dat_decryptor(token):
    key_str = _DAT_KEYS.get(token)
    if not key_str:
        return None
    raw_key = key_str.encode('utf-8')[:16]
    key = raw_key + b'\x00' * (16 - len(raw_key))
    try:
        from cryptography.hazmat.primitives.ciphers import Cipher, algorithms, modes
    except ImportError:
        try:
            import _exv_cc
        except ImportError:
            return None
        if not hasattr(_exv_cc, 'aes128_cbc'):
            return None
        return lambda data, _cc=_exv_cc, _k=key: _cc.aes128_cbc(1, _k, _DAT_IV, data)
    cipher = Cipher(algorithms.AES(key), modes.CBC(_DAT_IV))
    return lambda data, _c=cipher: (lambda d: d.update(data) + d.finalize())(_c.decryptor())


def _decrypt_dat_line_with_cipher(line, cipher):
    if not line:
        return None
    try:
        data = base64.b64decode(line.strip(), validate=True)
        if len(data) < 16 or len(data) % 16 != 0:
            return None
        if callable(cipher):
            out = cipher(data)
        else:
            dec = cipher.decryptor()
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


def _decrypt_dat_line(line, token):
    if not line:
        return None
    decryptor = _make_dat_decryptor(token)
    if decryptor is None:
        return None
    return _decrypt_dat_line_with_cipher(line, decryptor)


def _verify_dat_line(line, token):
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
    if not lines or not token:
        return False
    idxs = {0, len(lines) - 1}
    if len(lines) > 2:
        idxs.add(len(lines) // 2)
    for idx in sample_indices:
        if 0 <= idx < len(lines):
            idxs.add(idx)
    return all(_verify_dat_line(lines[i], token) for i in sorted(idxs))


def _valid_unkeyed_lines(lines):
    # Check the complete ASCII envelope, including canonical padding bits.
    # Without a key this does not authenticate or decrypt the contents.
    try:
        for line in lines:
            block = base64.b64decode(line, validate=True)
            if not block or len(block) % 16 or base64.b64encode(block).decode('ascii') != line:
                return False
    except ValueError:
        return False
    return bool(lines)


def _patch_one_dat(target, spec):
    if not target.is_file():
        return 'missing'
    try:
        raw = target.read_bytes()
    except OSError as exc:
        print('JP_KOREAN mst_ko_patch skip ' + target.name + ' err=' + repr(exc), flush=True)
        return 'io_error'
    if hashlib.sha256(raw).hexdigest() == spec['sha256']:
        return 'ok'
    try:
        lines = raw.decode('ascii').splitlines()
    except UnicodeDecodeError as exc:
        print('JP_KOREAN mst_ko_patch skip ' + target.name + ' err=' + repr(exc), flush=True)
        return 'mismatch'
    token = _extract_token(target.name)
    if len(lines) > spec['total_lines']:
        if token and token not in _DAT_KEYS:
            # splitlines also accepts ASCII controls that are not DAT delimiters.
            if (raw.endswith(b'\n') and not re.search(rb'[\x0b\x0c\x1c-\x1e]|\r(?!\n)', raw)
                    and _valid_unkeyed_lines(lines)):
                print('JP_KOREAN mst_ko_patch skip_extended_unkeyed ' + target.name + ' line_count=' + str(len(lines)), flush=True)
                return 'extended_unkeyed'
        elif _verify_dat_lines(lines, token):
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
        return 'io_error'
    return 'patched'


_MST_INDEX_DIRS = (
    (),
    ('res', 'mst'),
    ('ffbe', 'mst'),
    ('ffbe', 'mst_ko'),
    ('ffbe', 'flat'),
)

_MST_DAT_SCAN_DIRS = (
    ('', ()),
    ('res/mst', ('res', 'mst')),
    ('ffbe/mst', ('ffbe', 'mst')),
    ('ffbe/mst_ko', ('ffbe', 'mst_ko')),
)

_KNOWN_MODIFIED_MST_TOKENS = frozenset((
    '0EvyjKh8', '0vf1STU2', '1Bj4oy5Q', '1CUX0Qwr', '1jVfJ6CB', '1ks9q4Pj', '1r6jb9wB',
    'bMKn67IS',
    '24Eka6wL', '27pGMZDm', '2p79TmkL', '2qDEnLF9', '35SAR4Ui', '4b6NcpLo', '4vVe2hpL',
    '60FtuAhp', '65fHqgnT', '6J8jwSDW', '6ucn8IZ4', '7FGj2bCh', '7s4egUBN', '7zEc85n1',
    '8i9R2qUY', '8qbVQUx5', '8TtR1ezF', '91D3CfxA', '94diC1bt', '9uqRjwS6', '9Zdr5ap0',
    'Af46DrVW', 'B7LnP2TH', 'B9K8ULHc',
    'DQ71KBSd', 'Da62x85q', 'E7YMdK3P', 'Eb5ewi87', 'F2mQ87Wt', 'F4iU3HVM', 'Fvix6V0n',
    'G9K8kLXz', 'GL9t6cMF', 'HfRPdg65', 'JQ1c6DCd', 'LM1APs6u', 'M9K0SJgR', 'NCPTw2p0', 'Nny6xD90', 'P3raZX89',
    'PCm9K3no', 'QH70YTbz', 'RU2MH9o5', 'S67QEJsz', 'Snj41EiQ', 'SsidX62G', 'SuM2XA05',
    'Svq1K0rh', 'T46RpNZH', 'TK61DudV', 'WbK40XqE', 'Y3H1q2XS', 'Y9yix20c', 'YW9MUm2H',
    'ZQqB38Ns', 'b2VdS9Pv', 'bqR4p8SN', 'c5T4PIyL', 'cf29diuR', 'gd74jWQn', 'hJRV5oB0', 'i7STtbw8',
    'jTGeKc87', 'jqv20D3o', 'kMnY10ry', 'psuJ5VE2', 'qRb73JSY', 'sT9k7wLE', 'sd1a2bPL',
    'utBeD01i', 'v5aCt9ne', 'vdeSoq61', 'w5JFGPh3', 'y8G2PKDk', 'yu5rvEI3',
))

_LAST_MST_SCAN_SIG: dict[str, tuple] = {}


def _index_candidate_names(token: str, bname: str = '') -> list:
    candidates = []
    if token:
        candidates.append(token + '.i')
    if bname:
        stem = bname.rsplit('.', 1)[0]
        for extra in (stem + '.i', bname + '.i'):
            if extra and extra not in candidates:
                candidates.append(extra)
    return candidates


def _unlink_index_files(native_files: Path, token: str, bname: str = '') -> tuple[int, int]:
    candidates = _index_candidate_names(token, bname)
    if not candidates:
        return (0, 0)
    removed = 0
    failed = 0
    for parts in _MST_INDEX_DIRS:
        folder = native_files.joinpath(*parts) if parts else native_files
        if not folder.is_dir():
            continue
        for cname in candidates:
            idx_file = folder / cname
            try:
                if idx_file.is_file():
                    idx_file.unlink()
                    removed += 1
            except FileNotFoundError:
                pass
            except OSError:
                failed += 1
    return (removed, failed)


def _fastdecode_cache_dirs(native_files: Path) -> list:
    # FastDecode.java writes <getCacheDir()>/fastdecode_v1/<basename>_<hash>_<len>_<mtime>_<khash>.txt
    # (and .tmp while writing). On Android getCacheDir() is a sibling of getFilesDir()
    # (/data/data/<pkg>/cache vs /data/data/<pkg>/files), i.e. native_files.parent/'cache'.
    candidates = (
        native_files.parent / 'cache' / 'fastdecode_v1',
        native_files / 'cache' / 'fastdecode_v1',
        native_files / 'fastdecode_v1',
    )
    out = []
    seen = set()
    for folder in candidates:
        try:
            key = str(folder.resolve())
        except OSError:
            key = str(folder)
        if key not in seen:
            seen.add(key)
            out.append(folder)
    return out


def _unlink_fastdecode_cache(native_files: Path, bname: str) -> tuple[int, int]:
    if not bname:
        return (0, 0)
    prefix = bname + '_'
    removed = 0
    failed = 0
    for folder in _fastdecode_cache_dirs(native_files):
        if not folder.is_dir():
            continue
        try:
            entries = list(os.scandir(folder))
        except OSError:
            failed += 1
            continue
        for entry in entries:
            ename = entry.name
            if not ename.startswith(prefix):
                continue
            if not (ename.endswith('.txt') or ename.endswith('.tmp')):
                continue
            try:
                if entry.is_file():
                    Path(entry.path).unlink()
                    removed += 1
            except FileNotFoundError:
                pass
            except OSError:
                failed += 1
    return (removed, failed)


def _remove_stale_mst_duplicates(native_files: Path, bname: str) -> tuple[int, int]:
    # Drop an ffbe/mst duplicate only when the root install exists, differs,
    # and is at least as new as the duplicate (jp_offline_loading.c prefers
    # flat_root when root st_mtime >= ffbe/mst mtime). A strictly newer
    # ffbe/mst copy is the file the engine will load, so keep it.
    if not bname:
        return (0, 0)
    root_copy = native_files / bname
    ffbe_copy = native_files / 'ffbe' / 'mst' / bname
    try:
        if not root_copy.is_file() or not ffbe_copy.is_file():
            return (0, 0)
        if root_copy.resolve() == ffbe_copy.resolve():
            return (0, 0)
        root_st = root_copy.stat()
        ffbe_st = ffbe_copy.stat()
        if root_st.st_mtime_ns < ffbe_st.st_mtime_ns:
            return (0, 0)
        if _dat_sha256(root_copy) == _dat_sha256(ffbe_copy):
            return (0, 0)
        ffbe_copy.unlink()
        return (1, 0)
    except FileNotFoundError:
        return (0, 0)
    except OSError:
        return (0, 1)


def _dat_sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open('rb') as fh:
        for chunk in iter(lambda: fh.read(65536), b''):
            digest.update(chunk)
    return digest.hexdigest()


def _dat_fingerprint(path: Path, st=None) -> str:
    if st is None:
        st = path.stat()
    return f'{st.st_size}:{_dat_sha256(path)}'


def _parse_prev_stamp(val):
    if isinstance(val, dict):
        try:
            size = int(val['size'])
            mtime_ns = int(val['mtime_ns']) if val.get('mtime_ns') is not None else None
            sha256 = str(val['sha256'])
            if len(sha256) == 64 and all(c in '0123456789abcdef' for c in sha256):
                return (size, mtime_ns, sha256)
        except (KeyError, TypeError, ValueError):
            return None
        return None
    elif isinstance(val, str) and ':' in val:
        size_s, sha256 = val.split(':', 1)
        if size_s.isascii() and size_s.isdigit() and len(sha256) == 64 and \
                all(c in '0123456789abcdef' for c in sha256):
            return (int(size_s), None, sha256)
    return None


def _mst_dirs_quick_sig(native_files: Path) -> tuple:
    dir_sigs = []
    for parts in _MST_INDEX_DIRS:
        folder = native_files.joinpath(*parts) if parts else native_files
        try:
            st = folder.stat()
            dir_sigs.append((parts, st.st_mtime_ns))
        except OSError:
            dir_sigs.append((parts, None))
    dat_sigs = []
    for rel_prefix, parts in _MST_DAT_SCAN_DIRS:
        folder = native_files.joinpath(*parts) if parts else native_files
        if not folder.is_dir():
            continue
        try:
            entries = list(os.scandir(folder))
        except OSError:
            continue
        for entry in entries:
            bname = entry.name
            if not (bname.startswith('Ver') and bname.endswith('.dat')):
                continue
            try:
                if not entry.is_file():
                    continue
                st = entry.stat()
                rel_key = f'{rel_prefix}/{bname}' if rel_prefix else bname
                dat_sigs.append((rel_key, st.st_size, st.st_mtime_ns))
            except OSError:
                continue
    dat_sigs.sort()
    return (tuple(dir_sigs), tuple(dat_sigs))


def _index_mtimes(native_files):
    oldest = {}
    for parts in _MST_INDEX_DIRS:
        try:
            scanner = os.scandir(native_files.joinpath(*parts))
        except FileNotFoundError:
            continue
        except OSError:
            return None
        try:
            with scanner as entries:
                for entry in entries:
                    if entry.name.endswith('.i') and entry.is_file():
                        mtime = entry.stat().st_mtime_ns
                        oldest[entry.name] = min(oldest.get(entry.name, mtime), mtime)
        except OSError:
            return None
    return oldest


def _has_older_index_file(native_files: Path, token: str, bname: str, dat_mtime_ns: int, mtimes=None) -> bool:
    candidates = _index_candidate_names(token, bname)
    if mtimes is not None:
        return any(mtimes.get(name, dat_mtime_ns) < dat_mtime_ns for name in candidates)
    if not candidates:
        return False
    for parts in _MST_INDEX_DIRS:
        folder = native_files.joinpath(*parts) if parts else native_files
        if not folder.is_dir():
            continue
        for cname in candidates:
            idx_file = folder / cname
            try:
                if idx_file.is_file() and dat_mtime_ns > idx_file.stat().st_mtime_ns:
                    return True
            except OSError:
                continue
    return False


def invalidate_stale_mst_indexes(native_files: Path, *, force_hash: bool = False) -> dict:
    with _MST_INDEX_LOCK:
        return _invalidate_stale_mst_indexes_locked(Path(native_files), force_hash=force_hash)


def _invalidate_stale_mst_indexes_locked(native_files: Path, *, force_hash: bool = False) -> dict:
    stamp_path = native_files / '.mst_dat_stamps.json'
    nf_key = str(native_files.resolve())
    if not force_hash and not _KNOWN_MODIFIED_MST_TOKENS and stamp_path.is_file() and nf_key in _LAST_MST_SCAN_SIG:
        if _mst_dirs_quick_sig(native_files) == _LAST_MST_SCAN_SIG[nf_key]:
            return {
                'scanned': 0,
                'invalidated': 0,
                'unlinked': 0,
                'first_run': False,
                'cached': True,
            }

    first_run = False
    prev_stamps = {}
    if stamp_path.is_file():
        try:
            loaded = json.loads(stamp_path.read_text(encoding='utf-8'))
            if isinstance(loaded, dict):
                prev_stamps = loaded
            else:
                first_run = True
        except (OSError, UnicodeDecodeError, json.JSONDecodeError):
            first_run = True
    else:
        first_run = True

    cur_stamps = {}
    to_invalidate = {}
    index_mtimes = _index_mtimes(native_files)
    scanned = 0

    for rel_prefix, parts in _MST_DAT_SCAN_DIRS:
        folder = native_files.joinpath(*parts) if parts else native_files
        if not folder.is_dir():
            continue
        try:
            entries = list(os.scandir(folder))
        except OSError:
            continue
        for entry in entries:
            bname = entry.name
            if not (bname.startswith('Ver') and bname.endswith('.dat')):
                continue
            token = _extract_token(bname)
            if not token:
                continue
            try:
                if not entry.is_file():
                    continue
                st = entry.stat()
                size = st.st_size
                mtime_ns = st.st_mtime_ns
                older_idx = _has_older_index_file(native_files, token, bname, mtime_ns, index_mtimes)
                rel_key = f'{rel_prefix}/{bname}' if rel_prefix else bname
                prior = prev_stamps.get(rel_key)
                prev = _parse_prev_stamp(prior)
                # Known masters used to be hashed twice on every launch. On
                # POSIX a restored mtime cannot hide a write from ctime.
                identity = [st.st_dev, st.st_ino, st.st_ctime_ns]
                unchanged = (os.name == 'posix' and st.st_ino and st.st_ctime_ns
                             and isinstance(prior, dict) and prior.get('identity') == identity)
                if (
                    not first_run
                    and not force_hash
                    and prev is not None
                    and prev[0] == size
                    and prev[1] == mtime_ns
                    and not older_idx
                    and (unchanged or token not in _KNOWN_MODIFIED_MST_TOKENS)
                ):
                    sha256 = prev[2]
                    content_changed = False
                else:
                    sha256 = _dat_sha256(Path(entry.path))
                    content_changed = (prev is None) or (prev[0] != size) or (prev[2] != sha256)
            except OSError:
                continue
            scanned += 1
            cur_stamps[rel_key] = {'size': size, 'mtime_ns': mtime_ns, 'sha256': sha256,
                                   'identity': identity}
            if first_run:
                if older_idx or token in _KNOWN_MODIFIED_MST_TOKENS:
                    to_invalidate[token] = bname
            elif content_changed or older_idx:
                to_invalidate[token] = bname

    # Timestamp-only shifts leave content hashes intact, yet the loader's
    # choice between root and ffbe/mst duplicate can flip (including mtime
    # reversal from zip extraction and equal-timestamp tie transitions).
    for root_key in list(cur_stamps):
        if '/' in root_key:
            continue
        bname = root_key
        dup_key = 'ffbe/mst/' + bname
        if dup_key not in cur_stamps:
            continue
        p_root = _parse_prev_stamp(prev_stamps.get(root_key))
        p_dup = _parse_prev_stamp(prev_stamps.get(dup_key))
        if (p_root is None or p_dup is None
                or p_root[1] is None or p_dup[1] is None):
            continue
        token = _extract_token(bname)
        if not token:
            continue
        prev_dup_wins = p_dup[1] > p_root[1]
        cur_dup_wins = cur_stamps[dup_key]['mtime_ns'] > cur_stamps[root_key]['mtime_ns']
        if prev_dup_wins != cur_dup_wins:
            to_invalidate[token] = bname

    for old_key in set(prev_stamps) - set(cur_stamps):
        old_bname = old_key.rsplit('/', 1)[-1]
        old_token = _extract_token(old_bname)
        if old_token and old_token not in to_invalidate:
            to_invalidate[old_token] = old_bname

    unlinked = 0
    fastdecode_unlinked = 0
    duplicates_unlinked = 0
    failed_tokens = set()
    removed_dup_keys = set()
    for token, bname in to_invalidate.items():
        rem, fail = _unlink_index_files(native_files, token, bname)
        unlinked += rem
        if fail:
            failed_tokens.add(token)
        fd_rem, fd_fail = _unlink_fastdecode_cache(native_files, bname)
        fastdecode_unlinked += fd_rem
        if fd_fail:
            failed_tokens.add(token)
        dup_rem, dup_fail = _remove_stale_mst_duplicates(native_files, bname)
        duplicates_unlinked += dup_rem
        if dup_fail:
            failed_tokens.add(token)
        elif dup_rem:
            removed_dup_keys.add('ffbe/mst/' + bname)

    next_stamps = dict(cur_stamps)
    if failed_tokens:
        for rel_key in list(next_stamps):
            if _extract_token(rel_key.rsplit('/', 1)[-1]) in failed_tokens:
                if rel_key in prev_stamps:
                    next_stamps[rel_key] = prev_stamps[rel_key]
                else:
                    next_stamps.pop(rel_key, None)
        for old_key in set(prev_stamps) - set(cur_stamps):
            if _extract_token(old_key.rsplit('/', 1)[-1]) in failed_tokens:
                next_stamps[old_key] = prev_stamps[old_key]
    for dup_key in removed_dup_keys:
        _tok = _extract_token(dup_key.rsplit('/', 1)[-1])
        if _tok in failed_tokens:
            if dup_key in cur_stamps:
                next_stamps.setdefault(dup_key, cur_stamps[dup_key])
            continue
        next_stamps.pop(dup_key, None)

    if first_run or next_stamps != prev_stamps:
        try:
            native_files.mkdir(parents=True, exist_ok=True)
            tmp_path = stamp_path.with_suffix('.json.tmp')
            tmp_path.write_text(
                json.dumps(next_stamps, sort_keys=True, separators=(',', ':')),
                encoding='utf-8',
            )
            os.replace(tmp_path, stamp_path)
        except OSError as exc:
            print('JP_KOREAN mst_index_check stamp write failed err=' + repr(exc), flush=True)

    if failed_tokens or _KNOWN_MODIFIED_MST_TOKENS:
        _LAST_MST_SCAN_SIG.pop(nf_key, None)
    else:
        _LAST_MST_SCAN_SIG[nf_key] = _mst_dirs_quick_sig(native_files)

    if first_run or unlinked or fastdecode_unlinked or duplicates_unlinked or to_invalidate:
        print(
            'JP_KOREAN mst_index_check scanned=' + str(scanned)
            + ' invalidated=' + str(len(to_invalidate))
            + ' unlinked=' + str(unlinked)
            + ' fastdecode_unlinked=' + str(fastdecode_unlinked)
            + ' duplicates_unlinked=' + str(duplicates_unlinked)
            + ' first_run=' + str(first_run),
            flush=True,
        )
    return {
        'scanned': scanned,
        'invalidated': len(to_invalidate),
        'unlinked': unlinked,
        'fastdecode_unlinked': fastdecode_unlinked,
        'duplicates_unlinked': duplicates_unlinked,
        'first_run': first_run,
    }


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
    raw = path.read_bytes()
    line_count = len(raw.splitlines())
    sha16 = hashlib.sha256(raw).hexdigest()[:16]
    return f'{path.name}:{line_count}:{len(raw)}:{sha16}'


def _fast_patch_stamp_sig(native_files, files, patch_bytes):
    # A change to verification logic or the patch spec requires full validation.
    from jp_fast_index import module_code_digest
    digest = hashlib.sha256(module_code_digest(__file__, __name__, getattr(globals().get('__spec__'), 'loader', None) or globals().get('__loader__')))
    digest.update(patch_bytes)
    for name in sorted(files):
        for base in (native_files, native_files / 'ffbe/mst', native_files / 'ffbe/mst_ko'):
            path = base / name
            try:
                st = path.stat()
            except FileNotFoundError:
                digest.update(b'missing|')
                continue
            if not st.st_size:
                return None
            digest.update(f'{st.st_dev}:{st.st_ino}:{st.st_size}:{st.st_mtime_ns}:{st.st_ctime_ns}|'.encode())
            if os.name == 'nt':  # Windows ctime is creation time.
                digest.update(_sha256_file(path).encode())
    return digest.hexdigest()


def apply_mst_ko_patch(server):
    st = getattr(server, 'st', None)
    state_file = getattr(st, 'STATE_FILE', None)
    if not state_file:
        return
    patch_path = Path(__file__).with_name('jp_mst_ko_patch.json')
    if not patch_path.is_file():
        return
    patch_bytes = patch_path.read_bytes()
    patch = json.loads(patch_bytes)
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
    fast_stamp = root / 'mst_ko_patch.fast.json'
    if stamped.startswith(stamp_ver + '|') and os.environ.get('EXVKR_FORCE_MST_VERIFY') != '1':
        try:
            previous = json.loads(fast_stamp.read_bytes())
            if (isinstance(previous, dict) and previous.get('version') == version
                    and previous.get('stamp') == stamped):
                sig = _fast_patch_stamp_sig(native_files, files, patch_bytes)
                if sig and previous.get('sig') == sig:
                    print('JP_KOREAN mst_ko_patch fast_stamp_hit', flush=True)
                    return
        except (OSError, ValueError, TypeError):
            pass

    # Invalidate a previous hit even if a forced check fails transiently.
    try:
        fast_stamp.unlink()
    except FileNotFoundError:
        pass
    except OSError:
        pass
    io_failed = False
    had_mismatch = False
    accepted = ('ok', 'patched', 'extended', 'ko_superset', 'extended_unkeyed')

    def check(path, spec):
        nonlocal io_failed
        status = _patch_one_dat(path, spec)
        if status == 'io_error':
            io_failed = True
            return 'mismatch'
        return status

    applied = 0
    ios_applied = 0
    verified = 0
    unkeyed = 0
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
        status = check(target, spec)
        if status == 'patched':
            file_modified = True
        ffbe_status = check(ffbe_copy, spec) if ffbe_copy.is_file() else 'missing'
        if ffbe_status == 'patched':
            file_modified = True
        if status in ('missing', 'mismatch') and ffbe_status != 'missing':
            if ffbe_status in ('patched', 'ok', 'extended', 'ko_superset'):
                try:
                    _write_dat_atomic(target, ffbe_copy.read_bytes())
                    file_modified = True
                    status = ffbe_status if ffbe_status in ('extended', 'ko_superset') else 'patched'
                except OSError as exc:
                    io_failed = True
                    print('JP_KOREAN mst_ko_patch copy_from_ffbe failed ' + bname + ' err=' + repr(exc), flush=True)
                    sync_ok = False
        if status in ('missing', 'mismatch') and ffbe_status != 'extended_unkeyed' and bundled.is_file():
            try:
                bundled_bytes = bundled.read_bytes()
                if hashlib.sha256(bundled_bytes).hexdigest() == spec['sha256']:
                    _write_dat_atomic(target, bundled_bytes)
                    _write_dat_atomic(ffbe_copy, bundled_bytes)
                    ffbe_status = 'patched'
                    file_modified = True
                    status = 'patched'
                    print('JP_KOREAN mst_ko_patch restored ' + bname, flush=True)
            except OSError as exc:
                io_failed = True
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
                    io_failed = True
                    print('JP_KOREAN mst_ko_patch sync_ffbe failed ' + bname + ' err=' + repr(exc), flush=True)
                    sync_ok = False
        elif ffbe_copy.is_file():
            sync_ok = sync_ok and ffbe_status in accepted
        elif status != 'extended_unkeyed' and bundled.is_file() and target.is_file():
            try:
                _write_dat_atomic(ffbe_copy, target.read_bytes())
                file_modified = True
            except OSError:
                io_failed = True
                sync_ok = False
        if status in ('extended', 'ko_superset') and target.is_file():
            try:
                ext_fps.append(_extended_fingerprint(target))
            except OSError:
                io_failed = True
                sync_ok = False

        ios_status = 'none'
        ios_ok = True
        if ios_mst_copy.is_file():
            ios_status = check(ios_mst_copy, spec)
            if ios_status == 'patched':
                file_modified = True
            if status == 'extended' and target.is_file():
                try:
                    if _sha256_file(ios_mst_copy) != _sha256_file(target):
                        _write_dat_atomic(ios_mst_copy, target.read_bytes())
                        file_modified = True
                    ios_status = 'extended'
                except OSError as exc:
                    io_failed = True
                    print('JP_KOREAN mst_ko_patch sync_ios failed ' + bname + ' err=' + repr(exc), flush=True)
                    ios_status = 'mismatch'
            elif ios_status in ('missing', 'mismatch') and status in ('ok', 'patched', 'ko_superset') and target.is_file():
                try:
                    _write_dat_atomic(ios_mst_copy, target.read_bytes())
                    file_modified = True
                    ios_status = 'ko_superset' if status == 'ko_superset' else 'patched'
                except OSError:
                    io_failed = True
                    ios_status = 'mismatch'
            if ios_status == 'patched':
                ios_applied += 1
            ios_ok = ios_status in accepted
        if file_modified:
            changed_files.append(bname)
        if file_modified or need_idx_repair:
            _unlink_index_files(native_files, token, bname)
        is_present = target.is_file() or ffbe_copy.is_file() or ios_mst_copy.is_file()
        if is_present:
            present_count += 1
        file_ok = (
            is_present
            and (status in accepted or status == 'missing')
            and (ffbe_status in accepted or ffbe_status == 'missing')
            and ios_ok
            and sync_ok
        )
        if file_ok:
            if 'extended_unkeyed' in (status, ffbe_status, ios_status):
                unkeyed += 1
            else:
                verified += 1
        elif is_present:
            had_mismatch = True

    if not io_failed and not had_mismatch and present_count > 0 and (verified + unkeyed) == present_count:
        ext_sig = ','.join(ext_fps)
        new_stamp = stamp_ver + '|' + _files_sig(native_files, files) + ('|' + ext_sig if ext_sig else '')
        try:
            stamp.write_text(new_stamp, encoding='utf-8')
            stamped = new_stamp
            from jp_fast_index import atomic
            sig = _fast_patch_stamp_sig(native_files, files, patch_bytes)
            if sig:
                atomic(fast_stamp, json.dumps({'version': version, 'stamp': stamped, 'sig': sig}).encode())
        except (ImportError, OSError) as exc:
            print('JP_KOREAN fast_stamp_write_err=' + repr(exc), flush=True)
    print(
        'JP_KOREAN mst_ko_patch applied=' + str(applied)
        + ' ios_applied=' + str(ios_applied)
        + ' changed=' + str(len(changed_files))
        + ' verified=' + str(verified)
        + '/' + str(present_count) + ' (spec=' + str(len(files)) + ') extended=' + str(len(ext_fps))
        + ' extended_unkeyed=' + str(unkeyed) + ' mismatch=' + str(int(had_mismatch))
        + ' version=' + version[:12],
        flush=True,
    )


_INSTALLED = False


def prune_removed_dungeons(native_files: Path, *, removed_ids=_REMOVED_DUNGEON_IDS) -> dict:
    with _MST_INDEX_LOCK:
        return _prune_removed_dungeons_locked(Path(native_files), removed_ids=removed_ids)


def _prune_removed_dungeons_locked(native_files: Path, *, removed_ids=_REMOVED_DUNGEON_IDS) -> dict:
    removed_set = frozenset(str(x) for x in removed_ids if str(x))
    if not removed_set:
        return {'scanned': 0, 'modified': 0, 'removed_rows': 0, 'unlinked': 0, 'cached': True}
    removed_list = sorted(removed_set)
    stamp_path = native_files / '.mst_dungeon_prune.json'
    prev_files = {}
    if stamp_path.is_file():
        try:
            loaded = json.loads(stamp_path.read_text(encoding='utf-8'))
            if isinstance(loaded, dict) and loaded.get('removed') == removed_list and isinstance(loaded.get('files'), dict):
                prev_files = loaded['files']
        except (OSError, UnicodeDecodeError, json.JSONDecodeError):
            prev_files = {}

    found = []
    for rel_prefix, parts in _MST_DAT_SCAN_DIRS:
        folder = native_files.joinpath(*parts) if parts else native_files
        if not folder.is_dir():
            continue
        try:
            entries = list(os.scandir(folder))
        except OSError:
            continue
        for entry in entries:
            bname = entry.name
            if not (bname.startswith('Ver') and bname.endswith('_' + _DUNGEON_MST_TOKEN + '.dat')):
                continue
            try:
                if not entry.is_file():
                    continue
                st = entry.stat()
            except OSError:
                continue
            rel_key = f'{rel_prefix}/{bname}' if rel_prefix else bname
            found.append((rel_key, Path(entry.path), bname, st.st_size, st.st_mtime_ns))

    if not found:
        return {'scanned': 0, 'modified': 0, 'removed_rows': 0, 'unlinked': 0, 'cached': False}

    need_work = []
    cur_files = {}
    for rel_key, target, bname, size, mtime_ns in found:
        prev = prev_files.get(rel_key)
        if (
            isinstance(prev, dict)
            and prev.get('size') == size
            and prev.get('mtime_ns') == mtime_ns
        ):
            cur_files[rel_key] = {'size': size, 'mtime_ns': mtime_ns}
        else:
            need_work.append((rel_key, target, bname, size, mtime_ns))

    if not need_work:
        return {'scanned': len(found), 'modified': 0, 'removed_rows': 0, 'unlinked': 0, 'cached': True}

    cipher = _make_dat_decryptor(_DUNGEON_MST_TOKEN)
    if cipher is None:
        return {'scanned': len(found), 'modified': 0, 'removed_rows': 0, 'unlinked': 0, 'cached': False}

    modified = 0
    removed_rows = 0
    unlinked = 0
    write_failed = False
    for rel_key, target, bname, size, mtime_ns in need_work:
        try:
            raw = target.read_bytes()
            lines = raw.decode('ascii').splitlines()
        except (OSError, UnicodeDecodeError) as exc:
            print('JP_KOREAN dungeon_prune skip ' + rel_key + ' err=' + repr(exc), flush=True)
            write_failed = True
            continue
        eol = '\r\n' if b'\r\n' in raw else '\n'
        had_trailing_eol = raw.endswith((b'\n', b'\r'))
        kept = []
        dropped = 0
        for line in lines:
            obj = _decrypt_dat_line_with_cipher(line, cipher)
            if obj is not None and str(obj.get('U9iHsau3') or '') in removed_set:
                dropped += 1
                continue
            kept.append(line)
        if dropped > 0:
            payload = (eol.join(kept) + (eol if (kept and had_trailing_eol) else '')).encode('ascii')
            try:
                _write_dat_atomic(target, payload)
                rem, _fail = _unlink_index_files(native_files, _DUNGEON_MST_TOKEN, bname)
                unlinked += rem
                new_st = target.stat()
                cur_files[rel_key] = {'size': new_st.st_size, 'mtime_ns': new_st.st_mtime_ns}
                modified += 1
                removed_rows += dropped
            except OSError as exc:
                print('JP_KOREAN dungeon_prune write failed ' + rel_key + ' err=' + repr(exc), flush=True)
                write_failed = True
        else:
            cur_files[rel_key] = {'size': size, 'mtime_ns': mtime_ns}

    if modified > 0:
        _LAST_MST_SCAN_SIG.pop(str(native_files.resolve()), None)
        print(
            'JP_KOREAN dungeon_prune modified=' + str(modified)
            + ' removed_rows=' + str(removed_rows)
            + ' unlinked=' + str(unlinked),
            flush=True,
        )

    if not write_failed and cur_files:
        try:
            native_files.mkdir(parents=True, exist_ok=True)
            tmp_path = stamp_path.with_suffix('.json.tmp')
            tmp_path.write_text(
                json.dumps({'removed': removed_list, 'files': cur_files}, sort_keys=True, separators=(',', ':')),
                encoding='utf-8',
            )
            os.replace(tmp_path, stamp_path)
        except OSError as exc:
            print('JP_KOREAN dungeon_prune stamp write failed err=' + repr(exc), flush=True)

    return {
        'scanned': len(found),
        'modified': modified,
        'removed_rows': removed_rows,
        'unlinked': unlinked,
        'cached': False,
    }


def _resolve_native_files(server):
    st = getattr(server, 'st', None)
    state_file = getattr(st, 'STATE_FILE', None)
    if not state_file:
        return None
    return Path(state_file).resolve().parent.parent.parent


def _mst_safe_base(rel):
    """Return the safe basename for an mst/*.dat request, or None if unsafe/irrelevant."""
    if not isinstance(rel, str) or not rel or not rel.endswith('.dat'):
        return None
    if '\x00' in rel or '\\' in rel or ':' in rel:
        return None
    rel = rel.lstrip('/')
    if rel.startswith('lapis/resource/'):
        rel = rel[len('lapis/resource/'):]
    parts = rel.split('/')
    if len(parts) != 2 or parts[0] != 'mst':
        return None
    if any(part in ('', '.', '..') for part in parts):
        return None
    base = parts[1]
    if base in ('.', '..') or '/' in base:
        return None
    return base


def _mst_token(base):
    m = re.fullmatch(r'Ver\d+_(.+)\.dat', base)
    return m.group(1) if m else None


def _mst_token_hits(directory, token):
    try:
        names = os.listdir(directory)
    except OSError:
        return []
    pat = re.compile(r'Ver(\d+)_' + re.escape(token) + r'\.dat')
    hits = []
    for name in names:
        m = pat.fullmatch(name)
        if m:
            full_path = os.path.join(directory, name)
            if os.path.isfile(full_path):
                hits.append((int(m.group(1)), full_path))
    hits.sort()
    return hits


_MST_FB_LOGGED = set()


def _mst_fb_log(rel, hit):
    key = str(rel or '')
    if key in _MST_FB_LOGGED:
        return
    _MST_FB_LOGGED.add(key)
    try:
        size = os.path.getsize(hit) if hit else 0
    except Exception:
        size = 0
    print('EXVKR_MST_FB %s rel=%s file=%s size=%d' % (
        'hit' if hit else 'miss', key, hit or '-', size), flush=True)


def _mst_lookup_fallback(roots, rel):
    hit = _mst_lookup_fallback_inner(roots, rel)
    _mst_fb_log(rel, hit)
    return hit


def _mst_lookup_fallback_inner(roots, rel):
    """Find an mst/*.dat under iOS/Android resource dirs when <root>/mst misses."""
    if isinstance(roots, (str, os.PathLike)):
        primary_cdn_root, fallback_roots = '', [roots]
    elif (
        isinstance(roots, tuple)
        and len(roots) == 2
        and isinstance(roots[0], (str, os.PathLike))
        and not isinstance(roots[1], (str, bytes, os.PathLike))
    ):
        primary_cdn_root, fallback_roots = roots
    else:
        primary_cdn_root, fallback_roots = '', roots or ()
    primary_cdn_root = str(primary_cdn_root or '')
    roots = [os.fspath(root) for root in (fallback_roots or ()) if root and os.fspath(root) != '.']
    if not primary_cdn_root and not roots:
        return None
    base = _mst_safe_base(rel)
    if base is None:
        return None
    token = _mst_token(base)
    if primary_cdn_root:
        primary = os.path.join(primary_cdn_root, 'mst')
        if os.path.isfile(os.path.join(primary, base)):
            return None
    # Collect candidates across every root, then pick the max by
    # (ver_num, priority, -root_idx, -dir_idx). Priorities:
    # ffbe/mst_ko(5) > res/mst(4) > ffbe/mst(3) > root/mst and
    # primary_cdn_root/mst token fallback(2) > root itself(1).
    candidates = []

    def collect(directory, priority, root_idx, dir_idx):
        if not directory or not os.path.isdir(directory):
            return
        exact = os.path.join(directory, base)
        if os.path.isfile(exact):
            if token:
                vm = re.match(r'Ver(\d+)_', base)
                ver_num = int(vm.group(1)) if vm else -1
            else:
                ver_num = -1
            candidates.append((ver_num, priority, -root_idx, -dir_idx, exact))
        if token:
            for ver_num, full_path in _mst_token_hits(directory, token):
                candidates.append(
                    (ver_num, priority, -root_idx, -dir_idx, full_path))

    if primary_cdn_root and token:
        collect(os.path.join(primary_cdn_root, 'mst'), 2, -1, 0)
    primary_norm = os.path.realpath(primary_cdn_root) if primary_cdn_root else ''
    for root_idx, root in enumerate(roots):
        entries = [
            (os.path.join(root, 'ffbe', 'mst_ko'), 5, 0),
            (os.path.join(root, 'res', 'mst'), 4, 1),
            (os.path.join(root, 'ffbe', 'mst'), 3, 2),
        ]
        if not primary_norm or os.path.realpath(root) != primary_norm:
            entries.append((os.path.join(root, 'mst'), 2, 3))
        entries.append((root, 1, 4))
        for directory, priority, dir_idx in entries:
            collect(directory, priority, root_idx, dir_idx)
    if not candidates:
        return None
    return max(candidates, key=lambda c: c[:4])[4]


def _wrap_mst_cdn_fetch(handler_cls, root_getter):
    orig = getattr(handler_cls, '_cdn_fetch', None)
    if not callable(orig) or getattr(orig, '_jp_mst_fallback', False):
        return False

    def _mst_fallback_cdn_fetch(self):
        hit = None
        try:
            raw_path = str(getattr(self, 'path', '') or '').split('?', 1)[0]
            rel = urllib.parse.unquote(raw_path.lstrip('/'))
            if rel and rel.endswith('.dat'):
                hit = _mst_lookup_fallback(root_getter(), rel)
        except Exception:
            hit = None
        if hit is None:
            return orig(self)
        try:
            with open(hit, 'rb') as fh:
                data = fh.read()
        except Exception:
            return orig(self)
        try:
            self.send_response(200)
            self.send_header('Content-Type', 'application/octet-stream')
            self.send_header('Content-Length', str(len(data)))
            self.send_header('Connection', 'close')
            self.end_headers()
            if getattr(self, 'command', 'GET') != 'HEAD':
                self.wfile.write(data)
            self.close_connection = True
            print('CDN  %s %s -> 200 %d B (mst fallback %s)' % (
                getattr(self, 'command', 'GET'), getattr(self, 'path', ''),
                len(data), hit), flush=True)
        except Exception:
            pass
        return None

    _mst_fallback_cdn_fetch._jp_mst_fallback = True
    handler_cls._cdn_fetch = _mst_fallback_cdn_fetch
    return True


def install_mst_cdn_fallback(server=None):
    try:
        import capture_server as _cs
    except Exception:
        return False
    handler_cls = getattr(_cs, 'Handler', None)
    if handler_cls is None:
        return False
    native_files = _resolve_native_files(server) if server is not None else None

    def _root_getter():
        primary_cdn_root = str(getattr(getattr(_cs, 'State', None), 'cdn_root', '') or '')
        fallback_roots = []
        for raw_root in (primary_cdn_root, str(native_files) if native_files is not None else ''):
            if not raw_root or raw_root == '.':
                continue
            real_root = os.path.realpath(raw_root)
            if real_root and real_root != '.' and real_root not in fallback_roots:
                fallback_roots.append(real_root)
        return (primary_cdn_root, tuple(fallback_roots))

    return _wrap_mst_cdn_fetch(handler_cls, _root_getter)


_MONSTER_TABLES = {}
_MONSTER_LOCK = threading.Lock()


def _monster_table(kind):
    with _MONSTER_LOCK:
        if kind not in _MONSTER_TABLES:
            try:
                path = Path(__file__).with_name('jp_monster_' + kind + '_ko.json')
                _MONSTER_TABLES[kind] = json.loads(path.read_bytes())
            except (OSError, ValueError) as exc:
                print('JP_KOREAN monster table skipped ' + repr(exc), flush=True)
                return {}
        return _MONSTER_TABLES[kind]


def install(server):
    global _INSTALLED
    if _INSTALLED:
        return
    apply_mst_ko_patch(server)
    try:
        import jp_area_names
        jp_area_names.apply_to_server(server)
    except Exception as exc:                # noqa: BLE001
        print('JP area names skipped (%r)' % (exc,), flush=True)
    native_files = _resolve_native_files(server)
    try:
        if not install_mst_cdn_fallback(server):
            print('JP korean: WARNING install_mst_cdn_fallback returned False', flush=True)
    except Exception as exc:                # noqa: BLE001
        print('JP mst cdn fallback skipped (%r)' % (exc,), flush=True)
    if native_files is not None:
        prune_removed_dungeons(native_files)
        invalidate_stale_mst_indexes(native_files)
    try:
        import jp_story_patch
    except ImportError:
        from . import jp_story_patch
    jp_story_patch.apply_story_ko_patch(server)
    original = server.reply_pipeline
    def reply(*args, **kwargs):
        reply_id = kwargs.get('reply_id')
        if reply_id is None and len(args) > 1:
            reply_id = args[1]
        if reply_id == _INITIALIZE_REQUEST_ID:
            nf = native_files or _resolve_native_files(server)
            if nf is not None:
                try:
                    started = time.monotonic()
                    prune_removed_dungeons(nf)
                    invalidate_stale_mst_indexes(nf)
                    print('LOGIN_STEP 75fYdNxq mst_index_check %.1fms' %
                          ((time.monotonic() - started) * 1000), flush=True)
                except Exception as exc:
                    print('JP_KOREAN mst_index_check init failed err=' + repr(exc), flush=True)
        out = original(*args, **kwargs)
        if not isinstance(out, dict) or reply_id in (
                '75fYdNxq', 'X07iYtp5', '2eK5Vkr8', '4rjw5pnv', 'AJhnI37s', 'Daud71Hn', '4kA1Ne05'):
            return out
        if any(out.get(group) for group in GROUPS):
            out = localize_monsters(out, _monster_table('names'))
        if out.get('Wp39QX52'):
            out = localize_skills(out, _monster_table('skills'))
        return out
    server.reply_pipeline = reply
    _INSTALLED = True
