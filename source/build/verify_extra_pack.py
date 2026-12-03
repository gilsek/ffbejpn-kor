"""추가 증분 데이터 팩(rev5 data-013, rev6 data-014 등) 산출물 검사기.

기준선 latest.json 의 기존 packs 는 그대로이고 새 팩 하나만 덧붙었는지, zip 내용이
ui_ko manifest, 최신 기준선 index.txt, --extra-file, --extra-dir/--extra-dir-replace 와
모두 sha256 단위로 일치하는지 확인한다.

사용 예:
  python -I -X utf8 build/verify_extra_pack.py \
      --base D:/Release/ffbejpn-kor/data/latest.json \
      --new build/out/release/rev6/latest.json \
      --pack build/out/release/rev6/jpkr-data-014.zip \
      --ui-manifest build/out/release/rev6/data-014_ui_manifest.json \
      --extra-dir-replace static/client/files/ko/vortex_banner=translations/banners-ko/vortex_banner_ko \
      --app-update --allow-min-app-bump
"""

import argparse
import re
import hashlib
import json
import sys
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
BASE_ZIP_DIRS = (
    ROOT / 'build/out/release/rev5_final',
    ROOT / 'build/out/release/v0.1.0',
    ROOT / 'build/out/release',
)
UK_NAMES_MAX = 2048
UK_NAMES_LEGACY_MAX = 1024
UK_NAMES_2048_MIN_VC = 229
REV5_MIN_BASE_INDEX_LINES = 270
MB = 1024 * 1024


def check_updater_destination(name, *, allow_ui_ko=True):
    parts = name.split('/')
    if name == 'metadata/registry.json':
        return True
    if name.startswith('static/') and len(parts) >= 2:
        return True
    if name.startswith('ui_ko/') and len(parts) >= 2:
        return allow_ui_ko
    if name.startswith(('res/mst/', 'res/flat/')) and len(parts) == 3:
        return True
    if name.startswith(('ffbe/mst_ko/', 'ffbe/flat_ko/')) and len(parts) == 3:
        return True
    return False


def sha256(path):
    digest = hashlib.sha256()
    with path.open('rb') as stream:
        for block in iter(lambda: stream.read(4 * MB), b''):
            digest.update(block)
    return digest.hexdigest()


def sha256_bytes(body):
    return hashlib.sha256(body).hexdigest()


def find_base_index(base_manifest, failures, base_zip=None, min_lines=1):
    """기준선의 최신 ui_ko/index.txt. packs 를 뒤(최신)에서부터 순회해 기준선 sha 일치 + min_lines 이상만 채택."""
    packs = base_manifest.get('packs') or []
    pack_sha_by_name = {
        str(p.get('url', '')).rsplit('/', 1)[-1]: p.get('sha256')
        for p in packs
    }
    if base_zip:
        target = Path(base_zip)
        expected_sha = pack_sha_by_name.get(target.name)
        if not expected_sha:
            failures.append(f'--base-zip 파일명이 기준선 manifest 에 없습니다: {target.name}')
            return None, None
        candidates = [target]
    else:
        candidates = []
        seen = set()
        for pack in reversed(packs):
            filename = str(pack.get('url', '')).rsplit('/', 1)[-1]
            if not pack.get('sha256'):
                continue
            for folder in BASE_ZIP_DIRS:
                target = folder / filename
                key = str(target)
                if key not in seen and target.is_file():
                    seen.add(key)
                    candidates.append(target)
    stale_hits = []
    for target in candidates:
        expected_sha = pack_sha_by_name.get(target.name)
        if not expected_sha:
            continue
        try:
            with zipfile.ZipFile(target) as archive:
                if 'ui_ko/index.txt' not in archive.namelist():
                    continue
                if sha256(target) != expected_sha:
                    if base_zip:
                        failures.append(f'--base-zip sha256 이 기준선 manifest 와 다릅니다: {target}')
                    continue
                body = archive.read('ui_ko/index.txt')
        except (OSError, zipfile.BadZipFile) as exc:
            failures.append(f'기준선 zip 을 읽지 못했습니다: {target} ({exc})')
            continue
        lines = [line.strip() for line in body.decode('utf-8').splitlines() if line.strip()]
        if len(lines) < min_lines:
            stale_hits.append(f'{target.name}({len(lines)}줄)')
            continue
        return lines, f'zip: {target}'
    if int(base_manifest.get('revision') or 0) <= 4 and min_lines <= 7:
        fallback = ROOT / 'build/out/release/ui_ko_index.txt'
        if fallback.is_file():
            lines = [line.strip() for line in fallback.read_text(encoding='utf-8').splitlines() if line.strip()]
            if len(lines) >= min_lines:
                return lines, f'file: {fallback}'
    extra_hint = f' (구버전 index 발견: {", ".join(stale_hits)})' if stale_hits else ''
    failures.append(f'기준선의 최신 ui_ko/index.txt(최소 {min_lines}줄)를 찾지 못했습니다{extra_hint}')
    return None, None


def load_base_pack_names(base_manifest):
    packs = base_manifest.get('packs') or []
    all_names = set()
    for pack in packs:
        filename = str(pack.get('url', '')).rsplit('/', 1)[-1]
        if not pack.get('sha256'):
            return None
        found = None
        for folder in BASE_ZIP_DIRS:
            cand = folder / filename
            if cand.is_file() and cand.stat().st_size == pack.get('size'):
                found = cand
                break
        if found is None:
            return None
        try:
            with zipfile.ZipFile(found) as archive:
                all_names.update(archive.namelist())
        except (OSError, zipfile.BadZipFile):
            return None
    return all_names


def expand_extra_dirs(specs, failures, expect_existing=False, base_names=None):
    """<zip_prefix>=<local_dir> 목록을 {zip_entry_name: local_path} 맵으로 전개한다."""
    out = {}
    flag_name = '--extra-dir-replace' if expect_existing else '--extra-dir'
    for spec in specs or []:
        prefix, sep, raw_dir = spec.partition('=')
        prefix = prefix.strip().strip('/')
        folder = Path(raw_dir)
        if not sep or not prefix or not folder.is_dir():
            failures.append(f'{flag_name} 인자 형식 오류 또는 폴더 없음: {spec}')
            continue
        if prefix == 'ui_ko' or prefix.startswith('ui_ko/'):
            failures.append(f'{flag_name} 에 ui_ko/ 를 직접 넣을 수 없습니다: {spec}')
            continue
        for path in sorted(folder.rglob('*')):
            if path.is_file() and not path.is_symlink():
                rel = path.relative_to(folder).as_posix()
                name = f'{prefix}/{rel}'
                if not check_updater_destination(name, allow_ui_ko=False):
                    failures.append(f'{flag_name} 경로가 업데이터 허용 목록 밖입니다: {name}')
                elif base_names is not None:
                    if expect_existing and name not in base_names:
                        failures.append(f'--extra-dir-replace 대상이 기준선 팩에 없습니다: {name}')
                    elif not expect_existing and name in base_names:
                        failures.append(f'--extra-dir 대상이 이미 기준선 팩에 있습니다: {name}')
                if name in out:
                    failures.append(f'추가 디렉터리 엔트리 중복: {name}')
                else:
                    out[name] = path
    return out


def main():
    parser = argparse.ArgumentParser(description='추가 증분 팩 산출물 검사')
    parser.add_argument('--base', type=Path, required=True)
    parser.add_argument('--new', type=Path, required=True)
    parser.add_argument('--pack', type=Path, required=True)
    parser.add_argument('--ui-manifest', type=Path, default=None,
                        help='ui_ko PNG manifest.json (ui_ko 항목을 포함하는 팩이면 필수)')
    parser.add_argument('--app-update', action='store_true',
                        help='app/iosApp가 새 앱 버전으로 바뀌는 릴리스: 기준선과 같은지 대신 versionCode 증가·형식만 본다')
    parser.add_argument('--allow-min-app-bump', action='store_true',
                        help='minAppVersionCode 상향을 허용한다 (index.txt > 1024줄일 때 필수)')
    parser.add_argument('--extra-file', action='append', default=[],
                        help='생성 때 준 --extra-file 과 같은 <zip 경로>=<파일>: 팩 안 사본의 sha256 을 대조한다')
    parser.add_argument('--extra-dir', action='append', default=[],
                        help='생성 때 준 --extra-dir 와 같은 <zip 접두>=<로컬 폴더> (신규 파일)')
    parser.add_argument('--extra-dir-replace', action='append', default=[],
                        help='생성 때 준 --extra-dir-replace 와 같은 <zip 접두>=<로컬 폴더> (기존 파일 덮어쓰기)')
    parser.add_argument('--base-zip', type=Path, default=None,
                        help='기존 ui_ko/index.txt 를 읽을 기준선 zip (기본: 최신 팩 sha 로 자동 탐색)')
    parser.add_argument('--expected-base-index-lines', type=int, default=None,
                        help='기존 ui_ko/index.txt 최소 줄 수 (기본: rev>=5면 270)')
    args = parser.parse_args()

    failures = []
    base = json.loads(args.base.read_text(encoding='utf-8'))
    new = json.loads(args.new.read_text(encoding='utf-8'))
    ui_manifest = json.loads(args.ui_manifest.read_text(encoding='utf-8')) if args.ui_manifest else {}
    base_names = load_base_pack_names(base)
    extra_files = {}
    for spec in args.extra_file:
        k, sep, v = spec.partition('=')
        if not sep or not k or not Path(v).is_file():
            failures.append(f'--extra-file 형식 오류 또는 파일 없음: {spec}')
        elif not check_updater_destination(k, allow_ui_ko=False):
            failures.append(f'--extra-file 경로가 업데이터 허용 목록 밖입니다: {k}')
        elif base_names is not None and k not in base_names:
            failures.append(f'--extra-file 대상이 기준선 팩에 없습니다: {k}')
        else:
            extra_files[k] = Path(v)
    extra_dir_new = expand_extra_dirs(args.extra_dir, failures, expect_existing=False, base_names=base_names)
    extra_dir_rep = expand_extra_dirs(args.extra_dir_replace, failures, expect_existing=True, base_names=base_names)
    all_extra_map = {}
    for mapping in (extra_files, extra_dir_new, extra_dir_rep):
        for k, v in mapping.items():
            if k in all_extra_map:
                failures.append(f'추가 파일/디렉터리 경로 중복: {k}')
            all_extra_map[k] = v

    base_packs = base.get('packs') or []
    new_packs = new.get('packs') or []

    # (a) 기준선 packs 가 완전히 그대로인지.
    if new_packs[:len(base_packs)] != base_packs:
        failures.append('(a) 기준선 packs 가 그대로 유지되지 않았습니다')

    # (b) 팩이 정확히 하나만 늘었는지.
    if len(new_packs) != len(base_packs) + 1:
        failures.append(f'(b) 팩 수 불일치: {len(new_packs)} != {len(base_packs)} + 1')

    extra = new_packs[-1] if new_packs else None
    if not extra:
        failures.append('(b) 새 팩 항목이 없습니다')

    # (c) zip 파일 크기·sha256.
    if extra:
        if not args.pack.is_file():
            failures.append(f'(c) 팩 파일이 없습니다: {args.pack}')
        else:
            size = args.pack.stat().st_size
            digest = sha256(args.pack)
            if size != extra.get('size'):
                failures.append(f'(c) size {size} != {extra.get("size")}')
            if digest != extra.get('sha256'):
                failures.append(f'(c) sha256 {digest} != {extra.get("sha256")}')
            if args.pack.name != str(extra.get('url', '')).rsplit('/', 1)[-1]:
                failures.append(f'(c) url 파일명이 팩 이름과 다릅니다: {extra.get("url")}')

    # (d) zip 엔트리 수·경로·index.txt·추가 파일/디렉터리 sha256.
    has_ui_ko = bool(ui_manifest)
    base_lines, base_source = (None, None)
    if has_ui_ko:
        min_base_lines = (int(args.expected_base_index_lines) if args.expected_base_index_lines is not None
                          else (REV5_MIN_BASE_INDEX_LINES if int(base.get('revision') or 0) >= 5 else 1))
        base_lines, base_source = find_base_index(base, failures, args.base_zip, min_lines=min_base_lines)
    expected_ui_entries = (len(ui_manifest) + 1) if has_ui_ko else 0  # PNGs + ui_ko/index.txt
    expected_total_entries = expected_ui_entries + len(all_extra_map)
    expected_new_files_delta = expected_ui_entries + len(extra_dir_new)

    ui_entries = {}  # bare filename -> sha256
    index_lines_count = 0
    if args.pack.is_file():
        try:
            with zipfile.ZipFile(args.pack) as archive:
                infos = archive.infolist()
                names = [info.filename for info in infos if not info.is_dir()]
                for info in infos:
                    if info.is_dir():
                        failures.append(f'(d) 디렉터리 엔트리가 있습니다: {info.filename}')
                bad_dest = [n for n in names if not check_updater_destination(n, allow_ui_ko=True)]
                if bad_dest:
                    failures.append(f'(d) 업데이터 허용 경로 밖 엔트리: {bad_dest[:5]}')
                if len(names) != expected_total_entries:
                    failures.append(
                        f'(d) 엔트리 수 {len(names)} != 예상 {expected_total_entries} '
                        f'(ui_ko {expected_ui_entries} + 추가 {len(all_extra_map)})'
                    )
                for name, path in all_extra_map.items():
                    if name not in names:
                        failures.append(f'(d) 추가 파일이 없습니다: {name}')
                    elif sha256_bytes(archive.read(name)) != sha256(path):
                        failures.append(f'(d) 추가 파일 sha256 불일치: {name}')
                outside = [name for name in names if not name.startswith('ui_ko/') and name not in all_extra_map]
                if outside:
                    failures.append(f'(d) 허용 목록 밖 엔트리: {outside[:5]}')
                if len(set(names)) != len(names):
                    failures.append('(d) 중복 엔트리가 있습니다')

                if 'ui_ko/index.txt' in names:
                    body = archive.read('ui_ko/index.txt')
                    lines = [line.strip() for line in body.decode('utf-8').splitlines()]
                    index_lines_count = len(lines)
                    if any(not line for line in lines):
                        failures.append('(d) index.txt 에 빈 줄이 있습니다')
                    if len(set(lines)) != len(lines):
                        failures.append('(d) index.txt 에 중복 파일명이 있습니다')
                    if len(lines) > UK_NAMES_MAX:
                        failures.append(f'(d) index.txt 줄 수 {len(lines)} > UK_NAMES_MAX({UK_NAMES_MAX})')
                    if has_ui_ko and base_lines is not None:
                        expected_idx = len(base_lines) + len(ui_manifest)
                        if len(lines) != expected_idx:
                            failures.append(f'(d) index.txt 줄 수 {len(lines)} != 기준선 {len(base_lines)} + 신규 {len(ui_manifest)}')
                        if lines[:len(base_lines)] != base_lines:
                            failures.append(f'(d) index.txt 앞 {len(base_lines)}줄이 기존과 다릅니다')
                        added_lines = lines[len(base_lines):]
                        if set(base_lines) & set(added_lines):
                            failures.append('(d) 신규 파일명이 기존 index 와 겹칩니다')
                        if set(added_lines) != set(str(k) for k in ui_manifest):
                            failures.append('(d) index.txt 신규 구간이 ui_manifest 키와 다릅니다')
                elif has_ui_ko:
                    failures.append('(d) ui_ko/index.txt 가 없습니다')

                if has_ui_ko:
                    for name in names:
                        if name == 'ui_ko/index.txt' or name in all_extra_map:
                            continue
                        if name.startswith('ui_ko/'):
                            bare = name[len('ui_ko/'):]
                            ui_entries[bare] = sha256_bytes(archive.read(name))
        except (OSError, zipfile.BadZipFile) as exc:
            failures.append(f'(d) zip 을 열지 못했습니다: {exc}')

    # (e) ui_ko PNG 전수 sha256 대조 (ui_ko/ 접두사 제거 후 정확히 매칭).
    if has_ui_ko:
        manifest_names = set(str(key) for key in ui_manifest)
        pack_names = set(ui_entries.keys())
        if manifest_names != pack_names:
            missing = sorted(manifest_names - pack_names)
            extra_names = sorted(pack_names - manifest_names)
            failures.append(f'(e) ui manifest 와 파일 목록 불일치 (없음 {missing[:5]}, 추가 {extra_names[:5]})')
        mismatch = []
        for bare in sorted(manifest_names & pack_names):
            row = ui_manifest.get(bare) or {}
            if ui_entries[bare] != row.get('sha256'):
                mismatch.append(bare)
        if mismatch:
            failures.append(f'(e) PNG sha256 불일치 {len(mismatch)}장: {mismatch[:5]}')

    # (f) revision·minAppVersionCode·app/iosApp.
    base_revision = base.get('revision')
    if new.get('revision') != (base_revision + 1 if isinstance(base_revision, int) else None):
        failures.append(f'(f) revision {new.get("revision")} != 기준선 {base_revision} + 1')
    base_min_vc = int(base.get('minAppVersionCode') or 0)
    new_min_vc = int(new.get('minAppVersionCode') or 0)
    if args.allow_min_app_bump:
        if new_min_vc < base_min_vc:
            failures.append(f'(f) minAppVersionCode {new_min_vc} < 기준선 {base_min_vc}')
    elif new_min_vc != base_min_vc:
        failures.append(f'(f) minAppVersionCode {new_min_vc} != {base_min_vc} (의도된 상향이면 --allow-min-app-bump)')
    if index_lines_count > UK_NAMES_LEGACY_MAX and new_min_vc < UK_NAMES_2048_MIN_VC:
        failures.append(
            f'(f) index.txt 가 {index_lines_count}줄(> {UK_NAMES_LEGACY_MAX})인데 '
            f'minAppVersionCode({new_min_vc}) < {UK_NAMES_2048_MIN_VC}'
        )
    for key in ('app', 'iosApp'):
        if not args.app_update:
            if new.get(key) != base.get(key):
                failures.append(f'(f) {key} 항목이 기준선과 다릅니다 (앱도 올리는 릴리스면 --app-update)')
            continue
        row, old_row = new.get(key) or {}, base.get(key) or {}
        if int(row.get('versionCode', 0)) <= int(old_row.get('versionCode', 0)):
            failures.append(f'(f) {key} versionCode {row.get("versionCode")} 가 기준선 {old_row.get("versionCode")} 보다 크지 않습니다')
        if not str(row.get('url', '')).startswith('https://github.com/gilsek/ffbejpn-kor/releases/download/'):
            failures.append(f'(f) {key} url 이 릴리스 주소가 아닙니다')
        if not re.fullmatch(r'[0-9a-f]{64}', str(row.get('sha256', ''))) or not int(row.get('size', 0)) > 0:
            failures.append(f'(f) {key} sha256/size 형식이 잘못됐습니다')
    if not re.fullmatch(r'\d{4}\.\d{2}\.\d{2}\.' + str(new.get('revision')), str(new.get('version', ''))):
        failures.append(f'(f) version 형식이 다릅니다: {new.get("version")}')

    # 파생 값 일관성.
    if extra:
        if new.get('files') != base.get('files', 0) + expected_new_files_delta:
            failures.append(f'files {new.get("files")} != 기준선 {base.get("files")} + {expected_new_files_delta}')
        if new.get('installedBytes') != base.get('installedBytes', 0) + extra.get('unpackedSize', 0):
            failures.append('installedBytes 가 기준선 + 새 팩 unpackedSize 와 다릅니다')
        if new.get('downloadBytes') != sum(pack.get('size', 0) for pack in new_packs):
            failures.append('downloadBytes 가 팩 size 합과 다릅니다')

    if failures:
        print('VERIFY FAILED')
        for failure in failures:
            print('  ' + failure)
        return 1
    if base_source:
        print(f'기준선 index 출처: {base_source} ({len(base_lines)} lines -> {index_lines_count} lines)')
    print(f'새 팩: {extra["id"]} {extra["url"].rsplit("/", 1)[-1]} '
          f'{extra["size"]} bytes, unpacked {extra["unpackedSize"]}, sha256 {extra["sha256"]}')
    print('VERIFY OK')
    return 0


if __name__ == '__main__':
    sys.exit(main())
