"""추가 팩(revision 5) 산출물 검사기.

기준선 latest.json 은 그대로이고 새 팩 하나만 덧붙었는지, zip 내용이 ui_ko manifest 및
기존 index.txt 7줄과 맞는지 확인한다.

사용 예:
  python -I -X utf8 build/verify_extra_pack.py \
      --base D:/Release/ffbejpn-kor/data/latest.json \
      --new build/out/release/rev5/latest.json \
      --pack build/out/release/rev5/jpkr-data-013.zip \
      --ui-manifest translations/tutorial-ko/release/ui_ko/manifest.json
"""

import argparse
import re
import hashlib
import json
import sys
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
BASE_ZIP_DIRS = (ROOT / 'build/out/release/v0.1.0', ROOT / 'build/out/release')
EXPECTED_ENTRIES = 264
EXPECTED_PNG = 263
EXPECTED_INDEX_LINES = 270
EXPECTED_BASE_INDEX_LINES = 7
MB = 1024 * 1024


def sha256(path):
    digest = hashlib.sha256()
    with path.open('rb') as stream:
        for block in iter(lambda: stream.read(4 * MB), b''):
            digest.update(block)
    return digest.hexdigest()


def sha256_bytes(body):
    return hashlib.sha256(body).hexdigest()


def find_base_index(base_manifest, failures, base_zip=None):
    """기존 ui_ko/index.txt 7줄. 기준선 sha 와 같은 zip 우선, 없으면 ui_ko_index.txt."""
    if base_zip:
        candidates = [Path(base_zip)]
    else:
        candidates = []
        for pack in base_manifest.get('packs') or []:
            filename = str(pack.get('url', '')).rsplit('/', 1)[-1]
            for folder in BASE_ZIP_DIRS:
                target = folder / filename
                if target.is_file():
                    candidates.append(target)
    for target in candidates:
        try:
            with zipfile.ZipFile(target) as archive:
                if 'ui_ko/index.txt' not in archive.namelist():
                    continue
                if sha256(target) != next(
                        (p.get('sha256') for p in base_manifest.get('packs') or []
                         if str(p.get('url', '')).rsplit('/', 1)[-1] == target.name), None):
                    continue
                body = archive.read('ui_ko/index.txt')
        except (OSError, zipfile.BadZipFile) as exc:
            failures.append(f'기준선 zip 을 읽지 못했습니다: {target} ({exc})')
            continue
        lines = [line.strip() for line in body.decode('utf-8').splitlines() if line.strip()]
        if lines:
            return lines, f'zip: {target}'
    fallback = ROOT / 'build/out/release/ui_ko_index.txt'
    if fallback.is_file():
        lines = [line.strip() for line in fallback.read_text(encoding='utf-8').splitlines() if line.strip()]
        if lines:
            return lines, f'file: {fallback}'
    failures.append('기존 ui_ko/index.txt 7줄을 찾지 못했습니다')
    return None, None


def main():
    parser = argparse.ArgumentParser(description='추가 팩 산출물 검사')
    parser.add_argument('--base', type=Path, required=True)
    parser.add_argument('--new', type=Path, required=True)
    parser.add_argument('--pack', type=Path, required=True)
    parser.add_argument('--ui-manifest', type=Path, required=True)
    parser.add_argument('--app-update', action='store_true',
                        help='app/iosApp가 새 앱 버전으로 바뀌는 릴리스: 기준선과 같은지 대신 versionCode 증가·형식만 본다')
    parser.add_argument('--extra-file', action='append', default=[],
                        help='생성 때 준 --extra-file 과 같은 <zip 경로>=<파일>: 팩 안 사본의 sha256 을 대조한다')
    parser.add_argument('--base-zip', type=Path, default=None,
                        help='기존 ui_ko/index.txt 를 읽을 기준선 zip (기본: 기준선 sha 로 자동 탐색)')
    args = parser.parse_args()
    extra_files = {spec.partition("=")[0]: Path(spec.partition("=")[2]) for spec in args.extra_file}

    failures = []
    base = json.loads(args.base.read_text(encoding='utf-8'))
    new = json.loads(args.new.read_text(encoding='utf-8'))
    ui_manifest = json.loads(args.ui_manifest.read_text(encoding='utf-8'))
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

    # (d) zip 엔트리 수·경로·index.txt.
    base_lines, base_source = find_base_index(base, failures, args.base_zip)
    entries = {}
    if args.pack.is_file():
        try:
            with zipfile.ZipFile(args.pack) as archive:
                infos = archive.infolist()
                names = [info.filename for info in infos if not info.is_dir()]
                for info in infos:
                    if info.is_dir():
                        failures.append(f'(d) 디렉터리 엔트리가 있습니다: {info.filename}')
                if len(names) != EXPECTED_ENTRIES + len(extra_files):
                    failures.append(f'(d) 엔트리 수 {len(names)} != {EXPECTED_ENTRIES} + 추가 {len(extra_files)}')
                for name, path in extra_files.items():
                    if name not in names:
                        failures.append(f'(d) 추가 파일이 없습니다: {name}')
                    elif sha256_bytes(archive.read(name)) != sha256(path):
                        failures.append(f'(d) 추가 파일 sha256 불일치: {name}')
                outside = [name for name in names if not name.startswith('ui_ko/') and name not in extra_files]
                if outside:
                    failures.append(f'(d) ui_ko/ 밖 엔트리: {outside[:5]}')
                if len(set(names)) != len(names):
                    failures.append('(d) 중복 엔트리가 있습니다')
                if 'ui_ko/index.txt' not in names:
                    failures.append('(d) ui_ko/index.txt 가 없습니다')
                else:
                    body = archive.read('ui_ko/index.txt')
                    lines = [line.strip() for line in body.decode('utf-8').splitlines()]
                    if len(lines) != EXPECTED_INDEX_LINES:
                        failures.append(f'(d) index.txt 줄 수 {len(lines)} != {EXPECTED_INDEX_LINES}')
                    if any(not line for line in lines):
                        failures.append('(d) index.txt 에 빈 줄이 있습니다')
                    if len(set(lines)) != len(lines):
                        failures.append('(d) index.txt 에 중복 파일명이 있습니다')
                    if base_lines is not None:
                        if len(base_lines) != EXPECTED_BASE_INDEX_LINES:
                            failures.append(f'(d) 기존 index 줄 수 {len(base_lines)} != {EXPECTED_BASE_INDEX_LINES}')
                        if lines[:len(base_lines)] != base_lines:
                            failures.append('(d) index.txt 앞 7줄이 기존과 다릅니다')
                        if set(base_lines) & set(lines[len(base_lines):]):
                            failures.append('(d) 팝업 파일명이 기존 index 와 겹칩니다')
                for name in names:
                    if name == 'ui_ko/index.txt' or name in extra_files:
                        continue
                    entries[name] = sha256_bytes(archive.read(name))
        except (OSError, zipfile.BadZipFile) as exc:
            failures.append(f'(d) zip 을 열지 못했습니다: {exc}')

    # (e) PNG 263장의 sha256 이 ui_ko manifest 와 같은지.
    png_names = [name for name in entries if name.lower().endswith('.png')]
    if len(png_names) != EXPECTED_PNG:
        failures.append(f'(e) PNG 수 {len(png_names)} != {EXPECTED_PNG}')
    manifest_names = set(str(key) for key in ui_manifest)
    pack_names = set(Path(name).name for name in png_names)
    if manifest_names != pack_names:
        missing = sorted(manifest_names - pack_names)
        extra_names = sorted(pack_names - manifest_names)
        failures.append(f'(e) ui manifest 와 파일 목록 불일치 (없음 {missing[:5]}, 추가 {extra_names[:5]})')
    mismatch = []
    for name in sorted(set(entries) & manifest_names):
        row = ui_manifest.get(name) or {}
        if entries[name] != row.get('sha256'):
            mismatch.append(name)
    if mismatch:
        failures.append(f'(e) PNG sha256 불일치 {len(mismatch)}장: {mismatch[:5]}')

    # (f) revision·minAppVersionCode·app/iosApp.
    base_revision = base.get('revision')
    if new.get('revision') != (base_revision + 1 if isinstance(base_revision, int) else None):
        failures.append(f'(f) revision {new.get("revision")} != 기준선 {base_revision} + 1')
    if new.get('minAppVersionCode') != base.get('minAppVersionCode'):
        failures.append(f'(f) minAppVersionCode {new.get("minAppVersionCode")} != {base.get("minAppVersionCode")}')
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
        if new.get('files') != base.get('files', 0) + EXPECTED_ENTRIES:   # 추가 파일은 기존 파일을 덮어써 개수에 안 든다
            failures.append(f'files {new.get("files")} != 기준선 {base.get("files")} + {EXPECTED_ENTRIES}')
        if new.get('installedBytes') != base.get('installedBytes', 0) + extra.get('unpackedSize', 0):
            failures.append('installedBytes 가 기준선 + 새 팩 unpackedSize 와 다릅니다')
        if new.get('downloadBytes') != sum(pack.get('size', 0) for pack in new_packs):
            failures.append('downloadBytes 가 팩 size 합과 다릅니다')

    if failures:
        print('VERIFY FAILED')
        for failure in failures:
            print('  ' + failure)
        return 1
    print(f'기준선 index 출처: {base_source}')
    print(f'새 팩: {extra["id"]} {extra["url"].rsplit("/", 1)[-1]} '
          f'{extra["size"]} bytes, unpacked {extra["unpackedSize"]}, sha256 {extra["sha256"]}')
    print('VERIFY OK')
    return 0


if __name__ == '__main__':
    sys.exit(main())
