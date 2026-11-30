"""JP 전투 응답에 포함된 몬스터 이름에 기존 한국어 번역을 적용하고 마스터 패치를 반영한다."""
import hashlib
import json
import os
import time
from pathlib import Path

GROUPS = ('bV34YIJQ', 'wbet57nF')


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


def _patch_one_dat(target, spec):
    if not target.is_file():
        return 'missing'
    try:
        if _sha256_file(target) == spec['sha256']:
            return 'ok'
        lines = target.read_bytes().decode('ascii').splitlines()
    except (OSError, UnicodeDecodeError) as exc:
        print('JP_KOREAN mst_ko_patch skip ' + target.name + ' err=' + repr(exc), flush=True)
        return 'mismatch'
    if len(lines) != spec['total_lines']:
        print('JP_KOREAN mst_ko_patch skip ' + target.name + ' line_count=' + str(len(lines)), flush=True)
        return 'mismatch'
    for idx_str, new_line in spec['lines'].items():
        lines[int(idx_str)] = new_line
    eol = spec['eol']
    data = (eol.join(lines) + eol).encode('ascii')
    got_sha = hashlib.sha256(data).hexdigest()
    if got_sha != spec['sha256']:
        print('JP_KOREAN mst_ko_patch skip ' + target.name + ' sha_mismatch=' + got_sha[:12], flush=True)
        return 'mismatch'
    try:
        _write_dat_atomic(target, data)
    except OSError as exc:
        print('JP_KOREAN mst_ko_patch write failed ' + target.name + ' err=' + repr(exc), flush=True)
        return 'mismatch'
    return 'patched'


def _unlink_index_files(native_files: Path, token: str):
    """Remove stale client .i index files across Android/iOS mst directories."""
    for idx_file in (
        native_files / (token + '.i'),
        native_files / 'ffbe' / 'mst' / (token + '.i'),
        native_files / 'ffbe' / 'mst_ko' / (token + '.i'),
    ):
        if idx_file.is_file():
            try:
                idx_file.unlink()
            except OSError:
                pass


def _files_sig(native_files: Path, files: dict) -> str:
    parts = []
    for name in sorted(files):
        for p in (native_files / name, native_files / 'ffbe' / 'mst' / name, native_files / 'ffbe' / 'mst_ko' / name):
            try:
                st = p.stat()
                parts.append(f'{st.st_size}:{st.st_mtime_ns}')
            except OSError:
                parts.append('0:0')
    return hashlib.sha256('|'.join(parts).encode('ascii')).hexdigest()[:16]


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
    stamp_ver = version + ':ios_mst_idx2'
    stamp = root / 'mst_ko_patch.stamp'
    repair_stamp = root / 'mst_ko_idx_repair.stamp'
    try:
        stamped = stamp.read_text(encoding='utf-8').strip()
    except (OSError, UnicodeDecodeError):
        stamped = ''
    try:
        repaired = repair_stamp.read_text(encoding='utf-8').strip()
    except (OSError, UnicodeDecodeError):
        repaired = ''
    need_idx_repair = (stamped == version + ':ios_mst') or (repaired != stamp_ver)
    full_stamp = stamp_ver + '|' + _files_sig(native_files, files)
    if not need_idx_repair and stamped == full_stamp:
        return

    applied = 0
    ios_applied = 0
    verified = 0
    saw_missing = False
    for bname, spec in files.items():
        target = native_files / bname
        ffbe_copy = native_files / 'ffbe' / 'mst_ko' / bname
        ios_mst_copy = native_files / 'ffbe' / 'mst' / bname
        bundled = Path(__file__).with_name(bname)
        status = _patch_one_dat(target, spec)
        if status in ('missing', 'mismatch') and ffbe_copy.is_file():
            ffbe_status = _patch_one_dat(ffbe_copy, spec)
            if ffbe_status in ('patched', 'ok'):
                _write_dat_atomic(target, ffbe_copy.read_bytes())
                status = 'patched'
        if status in ('missing', 'mismatch') and bundled.is_file():
            bundled_bytes = bundled.read_bytes()
            if hashlib.sha256(bundled_bytes).hexdigest() == spec['sha256']:
                _write_dat_atomic(target, bundled_bytes)
                _write_dat_atomic(ffbe_copy, bundled_bytes)
                status = 'patched'
                print('JP_KOREAN mst_ko_patch restored ' + bname, flush=True)
        token = bname.split('_', 1)[1].rsplit('.', 1)[0]
        if status == 'patched':
            applied += 1
        if ffbe_copy.is_file():
            _patch_one_dat(ffbe_copy, spec)
        elif bundled.is_file() and target.is_file():
            _write_dat_atomic(ffbe_copy, target.read_bytes())

        ios_status = 'none'
        ios_ok = True
        if ios_mst_copy.is_file():
            ios_status = _patch_one_dat(ios_mst_copy, spec)
            if ios_status in ('missing', 'mismatch') and target.is_file() and _sha256_file(target) == spec['sha256']:
                try:
                    _write_dat_atomic(ios_mst_copy, target.read_bytes())
                    ios_status = 'patched'
                except OSError:
                    ios_status = 'mismatch'
            if ios_status == 'patched':
                ios_applied += 1
            ios_ok = ios_status in ('ok', 'patched')
        if status == 'patched' or ios_status == 'patched' or need_idx_repair:
            _unlink_index_files(native_files, token)
        if (status in ('ok', 'patched') or (not target.exists() and ios_mst_copy.is_file())) and ios_ok:
            verified += 1
        elif status == 'missing':
            saw_missing = True

    if need_idx_repair:
        try:
            repair_stamp.write_text(stamp_ver, encoding='utf-8')
        except OSError:
            pass
    if verified == len(files) or (not saw_missing and applied == 0 and ios_applied == 0):
        try:
            stamp.write_text(stamp_ver + '|' + _files_sig(native_files, files), encoding='utf-8')
        except OSError:
            pass
    print(
        'JP_KOREAN mst_ko_patch applied=' + str(applied)
        + ' ios_applied=' + str(ios_applied)
        + '/' + str(len(files)) + ' version=' + version[:12],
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
