"""JP 한국어 오프라인 데이터 팩 생성기 (GitHub 릴리스용 zip + latest.json).

영문 Exvius Offline 의 build_release_data.py 구조를 따른다. 입력은 JP 원본 리소스
(D:/Downloads/ffbejpdata/ffbejpdata) 위에 한국어 대체본(맵/스토리/마스터)을 같은 이름으로
덮은 최종 세트, 엔진 static, UI 그림, gamedata.xml 에서 만든 registry 다.

zip 엔트리 규칙(앱과의 약속, 바꾸지 말 것):
  res/mst/<이름>      마스터 .dat (게임이 lapis/resource/mst/... 로 요청)
  res/flat/<이름>     그 밖의 원본 리소스(cpk/acb/usm 등)
  static/<경로>       엔진 static 사본
  ui_ko/<경로>        한국어 UI 그림 대체
  metadata/registry.json

사용 예:
  python -I -X utf8 build/build_release_data_jp.py --min-app-version-code 194
"""

import argparse
from datetime import date
import hashlib
import json
import shutil
import sys
import xml.etree.ElementTree as ET
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SOURCE = Path('D:/Downloads/ffbejpdata/ffbejpdata')
KO_MAP = ROOT / 'build/out/ko_map/flat_ko'
KO_STORY = ROOT / 'build/out/ko_story/flat_ko'
KO_NAMES = ROOT / 'build/out/ko_names/mst_ko'
STATIC = ROOT / 'build/out/jp_offline/engine/static'
DEV_OVERLAY = ROOT / 'build/out/release/dev_overlay'
UI = ROOT / 'translations/ui-ko/sprites/campaign_ui'
GAMEDATA = STATIC / 'client/shared_prefs/gamedata.xml'

DEFAULT_ASSETS = 'https://github.com/gilsek/ffbejpn-kor/releases/download'
NONGAME = {'ffbejpdata_meta.sqlite', 'ffbejpdata_meta.xml', 'ffbejpdata_files.xml'}
TEXT_EXT = ('.json', '.ndjson', '.xml', '.csv', '.txt', '.py')
MB = 1024 * 1024
PACK_RESERVE = 4 * MB


def sha256(path):
    digest = hashlib.sha256()
    with path.open('rb') as stream:
        for block in iter(lambda: stream.read(4 * MB), b''):
            digest.update(block)
    return digest.hexdigest()


def sha256_bytes(body):
    return hashlib.sha256(body).hexdigest()


def is_text(name):
    return name.lower().endswith(TEXT_EXT)


def check_name(name, violations):
    """zip 엔트리 경로 규칙: '/', 상대 경로, '..'·절대경로·드라이브 문자 금지."""
    if name.startswith('/') or name.startswith('\\') or ':' in name:
        violations.append(name)
    if '\\' in name:
        violations.append(name)
    if any(part in ('', '.', '..') for part in name.split('/')):
        violations.append(name)


def iter_files(base):
    for path in sorted(base.rglob('*')):
        if path.is_file() and not path.is_symlink():
            yield path


def add_entry(entries, seen, duplicates, name, source, size, sig):
    check_name(name, [])
    if name in seen:
        duplicates.append(name)
        return
    seen.add(name)
    entries.append({'name': name, 'source': source, 'size': size, 'sig': sig})


def file_entry(path):
    info = path.stat()
    return info.st_size, f'f:{info.st_size}:{info.st_mtime_ns}'


def build_plan(source):
    """최종 엔트리 목록과 점검용 통계를 만든다."""
    errors = []
    duplicates = []
    violations = []
    overlaps = []
    replaced_missing = []
    replaced = {'map': 0, 'story': 0, 'master': 0}

    if not source.is_dir():
        raise SystemExit(f'원본 폴더가 없습니다: {source}')
    for folder in (KO_MAP, KO_STORY, KO_NAMES, STATIC, UI, GAMEDATA):
        if not folder.exists():
            raise SystemExit(f'입력이 없습니다: {folder}')

    originals = {}
    excluded_i = 0
    excluded_nongame = 0
    for path in source.iterdir():
        if not path.is_file():
            continue
        name = path.name
        if name.lower().endswith('.i'):
            excluded_i += 1
            continue
        if name in NONGAME or name.lower().endswith('.torrent'):
            excluded_nongame += 1
            continue
        originals[name] = path

    # 한국어 대체본. zip 안에서는 원본과 같은 이름/자리를 차지한다.
    overrides = {}
    sources = (
        ('map', KO_MAP, '.cpk', 'res/flat/'),
        ('story', KO_STORY, '.cpk', 'res/flat/'),
        ('master', KO_NAMES, '.dat', 'res/mst/'),
    )
    for category, folder, suffix, prefix in sources:
        for path in sorted(folder.iterdir()):
            if not path.is_file() or path.suffix.lower() != suffix:
                continue
            name = path.name
            if name not in originals:
                replaced_missing.append(str(path))
                continue
            if name in overrides and overrides[name][0] != category:
                # 지금은 겹침이 없지만, 생기면 수정 시각이 새 것을 쓰고 크게 알린다.
                old = overrides[name][1]
                newer = path if path.stat().st_mtime_ns > old.stat().st_mtime_ns else old
                keep = 'story' if newer == path else 'map'
                overlaps.append({'name': name, 'kept': keep,
                                 'mapMtime': old.stat().st_mtime, 'storyMtime': path.stat().st_mtime})
                if newer != path:
                    continue
            overrides[name] = (category, path)
            replaced[category] += 1

    # 개발판 기기(/data/local/tmp/ffbe/mst_ko, flat_ko)에만 있던 덮어쓰기·추가 파일(버전 올린 마스터, 대체 장면 등).
    # 기기에서 받아 둔 사본이 가장 우선이고, 원본에 없는 새 이름도 넣는다(없으면 게임이 그 파일을 찾다 멈춘다).
    for sub, suffix in (('mst_ko', '.dat'), ('flat_ko', '.cpk')):
        folder = DEV_OVERLAY / sub
        if not folder.is_dir():
            raise SystemExit(f'입력이 없습니다: {folder}')
        for path in sorted(folder.iterdir()):
            if path.is_file() and path.suffix.lower() == suffix:
                if path.name not in originals:
                    originals[path.name] = path
                overrides[path.name] = ('dev', path)
                replaced['dev'] = replaced.get('dev', 0) + 1

    entries = []
    seen = set()
    # 앱은 res/mst/... 와 res/flat/... 를 기기 files/ 한 폴더에 평면으로 푼다.
    # 그러므로 res/ 전체에서 basename 이 겹치면 서로 덮어써 오류다.
    res_names = {}
    collisions = []
    for name in sorted(originals):
        if name.lower().endswith('.dat'):
            entry_name, prefix = 'res/mst/' + name, 'res/mst/'
        else:
            entry_name, prefix = 'res/flat/' + name, 'res/flat/'
        if name in res_names:
            collisions.append(f'{name} ({res_names[name]} vs {entry_name})')
        else:
            res_names[name] = entry_name
        chosen = overrides.get(name)
        path = chosen[1] if chosen else originals[name]
        check_name(entry_name, violations)
        size, sig = file_entry(path)
        add_entry(entries, seen, duplicates, entry_name, path, size, sig)

    # 게임은 버전을 올린 마스터·대체 장면을 '새로 받을 파일'로 요청하고, jp_offline.js localize()는
    # 그것을 files/ffbe/{mst_ko,flat_ko}/ 에서 복사해 온다(개발판 /data/local/tmp/ffbe/ 와 같은 구조).
    # 그래서 같은 파일을 그 경로에도 둔다. 기존 팩 경계를 흔들지 않게 pack_plan 이 맨 뒤 별도 팩으로 뺀다.
    for sub, suffix in (('mst_ko', '.dat'), ('flat_ko', '.cpk')):
        for path in sorted((DEV_OVERLAY / sub).iterdir()):
            if path.is_file() and path.suffix.lower() == suffix:
                name = f'ffbe/{sub}/{path.name}'
                check_name(name, violations)
                size, sig = file_entry(path)
                add_entry(entries, seen, duplicates, name, path, size, sig)

    # 개발판은 /data/local/tmp/ffbe/art/<basename> 이 배너 그림을 이긴다(jp_offline.js ART_DEV_OVERRIDE). 같은 규칙.
    dev_art = {p.name: p for p in (DEV_OVERLAY / 'art').iterdir() if p.is_file()} if (DEV_OVERLAY / 'art').is_dir() else {}
    for path in iter_files(STATIC):
        if path.name.endswith('.global'):  # apply_jp_masters.py 가 남긴 영문 원본 백업, 엔진은 읽지 않음
            continue
        name = 'static/' + path.relative_to(STATIC).as_posix()
        if path.name in dev_art and path.suffix.lower() == '.png':
            path = dev_art[path.name]
        check_name(name, violations)
        size, sig = file_entry(path)
        add_entry(entries, seen, duplicates, name, path, size, sig)

    # jp_ui_override.js reads ui_ko/index.txt + the images it lists (same set as deploy_ko_ui_override.py);
    # generator scripts and manifest.json in that folder are not shipped.
    ui_manifest = json.loads((UI / 'manifest.json').read_text(encoding='utf-8'))
    ui_index = ROOT / 'build/out/release/ui_ko_index.txt'
    ui_index.write_text(''.join(n + '\n' for n in ui_manifest), encoding='utf-8')
    for name_ui, path in [('index.txt', ui_index)] + [(n, UI / n) for n in ui_manifest]:
        name = 'ui_ko/' + name_ui
        check_name(name, violations)
        size, sig = file_entry(path)
        add_entry(entries, seen, duplicates, name, path, size, sig)

    # registry: gamedata.xml 의 keyF_* 만 (영문 생성기와 같은 형식).
    root = ET.parse(GAMEDATA).getroot()
    registry = {}
    for row in root:
        name = row.get('name', '')
        if not name.startswith('keyF_'):
            continue
        if row.tag != 'string':
            raise SystemExit(f'gamedata.xml 에 예상 밖 항목: {row.tag} {name}')
        registry[name] = row.text or ''
    body = json.dumps(registry, sort_keys=True).encode()
    check_name('metadata/registry.json', violations)
    add_entry(entries, seen, duplicates, 'metadata/registry.json', body, len(body),
              'b:' + sha256_bytes(body))

    stats = {
        'sourceFiles': len(originals),
        'excludedIndex': excluded_i,
        'excludedNonGame': excluded_nongame,
        'replaced': replaced,
        'replacedMissing': replaced_missing,
        'overlaps': overlaps,
        'registryKeys': len(registry),
        'resourceNameCollisions': collisions,
    }
    return entries, stats, duplicates, violations, errors


def pack_plan(entries, limit):
    """static/metadata 먼저, 그 뒤 res. 영문처럼 팩 상한에서 4MiB 를 남긴다."""
    extra = sorted((row for row in entries if row['name'].startswith('ffbe/')), key=lambda row: row['name'])
    ordered = sorted((row for row in entries if not row['name'].startswith('ffbe/')),
                     key=lambda row: (not row['name'].startswith(('static/', 'metadata/')), row['name']))
    packs = []
    current = []
    raw = 0
    for row in ordered:
        if row['size'] > limit - PACK_RESERVE:
            raise SystemExit(f'단일 파일이 팩 크기를 넘습니다: {row["name"]} ({row["size"]} bytes)')
        if current and raw + row['size'] > limit - PACK_RESERVE:
            packs.append(current)
            current = []
            raw = 0
        current.append(row)
        raw += row['size']
    if current:
        packs.append(current)
    if extra:  # 별도 팩(기존 팩 sha 유지). 69MB 수준이라 분할하지 않는다.
        if sum(row['size'] for row in extra) > limit - PACK_RESERVE:
            raise SystemExit('ffbe/ 별도 팩이 팩 크기를 넘습니다')
        packs.append(extra)
    return packs


def write_entry(archive, row):
    source = row['source']
    info = zipfile.ZipInfo(row['name'], date_time=(2000, 1, 1, 0, 0, 0))
    info.compress_type = zipfile.ZIP_DEFLATED if is_text(row['name']) else zipfile.ZIP_STORED
    info.external_attr = 0o100644 << 16
    with archive.open(info, 'w', force_zip64=True) as destination:
        if isinstance(source, Path):
            with source.open('rb') as stream:
                for block in iter(lambda: stream.read(MB), b''):
                    destination.write(block)
        else:
            destination.write(source)


def build_app_metadata(pkg_path, version, version_code, version_name, app_url, base, label, flag_pkg, flag_vc):
    if not pkg_path and not app_url:
        return None
    if not version_code:
        raise SystemExit(f'{flag_pkg} 에는 {flag_vc} 가 필요합니다.')
    entry = {'version': version, 'versionCode': version_code}
    if pkg_path:
        pkg = Path(pkg_path)
        if not pkg.is_file():
            raise SystemExit(f'{label} 가 없습니다: {pkg}')
        entry.update({
            'url': app_url or base + pkg.name,
            'size': pkg.stat().st_size,
            'sha256': sha256(pkg),
        })
    else:
        entry['url'] = app_url
    if version_name:
        entry['versionName'] = version_name
    return entry


def _normalize_base_url(base_url, tag):
    base = base_url or (DEFAULT_ASSETS + '/' + tag)
    return base if base.endswith('/') else base + '/'


def _attach_app_metadata(manifest, args, base):
    manifest.pop('app', None)
    manifest.pop('iosApp', None)
    app = build_app_metadata(args.app_apk, args.app_version, args.app_version_code,
                             args.app_version_name, args.app_url, base, 'APK', '--app-apk', '--app-version-code')
    if app:
        manifest['app'] = app
    ios_app = build_app_metadata(args.ios_ipa, args.ios_version, args.ios_version_code,
                                 args.ios_version_name, args.ios_url, base, 'IPA', '--ios-ipa/--ios-url', '--ios-version-code')
    if ios_app:
        manifest['iosApp'] = ios_app


UK_NAMES_MAX = 2048         # build/static_patch/src/jp_ui_override.c (expanded 1024 -> 2048 in v0.1.18-hotfix4 / 229)
UK_NAMES_LEGACY_MAX = 1024  # versionCode < 229 truncates ui_ko/index.txt at 1024 lines
UK_NAMES_2048_MIN_VC = 229
UK_NAME_MAX = 128           # jp_ui_override.c UK_NAME_MAX (includes NUL terminator -> len < 128)
REV5_MIN_BASE_INDEX_LINES = 270  # data-013 (rev5) carries 7 base + 263 tutorial popups
BASE_ZIP_DIRS = (
    ROOT / 'build/out/release/rev5_final',
    ROOT / 'build/out/release/v0.1.0',
    ROOT / 'build/out/release',
)


def _check_updater_destination(name, *, allow_ui_ko=True):
    """Verify zip entry matches Android DataPack.java and iOS ios_updater.m exv_zip_destination."""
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


def _min_expected_base_index_lines(base_manifest, override=None):
    if override is not None:
        return int(override)
    if int(base_manifest.get('revision') or 0) >= 5:
        return REV5_MIN_BASE_INDEX_LINES
    return 1


def _find_base_ui_index(base_manifest, base_zip=None, min_lines=1):
    """기준선의 최신 ui_ko/index.txt 를 찾는다. packs 를 뒤(최신)에서부터 순회해 기준선 sha 와
    일치하고 min_lines 이상인 zip 만 채택한다. --base-zip 도 기준선 manifest sha256 을 필수 대조한다."""
    packs = base_manifest.get('packs') or []
    pack_sha_by_name = {
        str(pack.get('url', '')).rsplit('/', 1)[-1]: pack.get('sha256')
        for pack in packs
    }
    if base_zip is not None:
        target = Path(base_zip)
        if not target.is_file():
            raise SystemExit(f'--base-zip 파일이 없습니다: {target}')
        expected_sha = pack_sha_by_name.get(target.name)
        if not expected_sha:
            raise SystemExit(f'--base-zip 파일명이 기준선 manifest 에 없습니다: {target.name}')
        if sha256(target) != expected_sha:
            raise SystemExit(f'--base-zip sha256 이 기준선 manifest 와 다릅니다: {target}')
        try:
            with zipfile.ZipFile(target) as archive:
                if 'ui_ko/index.txt' not in archive.namelist():
                    raise SystemExit(f'--base-zip 안에 ui_ko/index.txt 가 없습니다: {target}')
                body = archive.read('ui_ko/index.txt')
        except (OSError, zipfile.BadZipFile) as exc:
            raise SystemExit(f'--base-zip 을 열지 못했습니다: {target} ({exc})')
        lines = [line.strip() for line in body.decode('utf-8').splitlines() if line.strip()]
        if len(lines) < min_lines:
            raise SystemExit(
                f'--base-zip 의 ui_ko/index.txt 줄 수({len(lines)})가 최소 기준({min_lines}) 미만입니다: {target}'
            )
        return lines, f'zip: {target}'

    tried = set()
    stale_hits = []
    for pack in reversed(packs):
        filename = str(pack.get('url', '')).rsplit('/', 1)[-1]
        expected_sha = pack.get('sha256')
        if not filename.endswith('.zip') or not expected_sha:
            continue
        for folder in BASE_ZIP_DIRS:
            key = (str(folder), filename)
            if key in tried:
                continue
            tried.add(key)
            target = folder / filename
            if not target.is_file():
                continue
            try:
                with zipfile.ZipFile(target) as archive:
                    if 'ui_ko/index.txt' not in archive.namelist():
                        continue
                    if sha256(target) != expected_sha:
                        continue
                    body = archive.read('ui_ko/index.txt')
            except (OSError, zipfile.BadZipFile):
                continue
            lines = [line.strip() for line in body.decode('utf-8').splitlines() if line.strip()]
            if len(lines) < min_lines:
                stale_hits.append(f'{target.name}({len(lines)}줄)')
                continue
            return lines, f'zip: {target}'
    # 7줄짜리 초기 레거시 파일 폴백은 data-013 이전(revision <= 4) 기준선에만 허용한다.
    if int(base_manifest.get('revision') or 0) <= 4 and min_lines <= 7:
        fallback = ROOT / 'build/out/release/ui_ko_index.txt'
        if fallback.is_file():
            lines = [line.strip() for line in fallback.read_text(encoding='utf-8').splitlines() if line.strip()]
            if len(lines) >= min_lines:
                return lines, f'file: {fallback}'
    extra_hint = f' (구버전 index 발견: {", ".join(stale_hits)})' if stale_hits else ''
    raise SystemExit(
        f'기준선의 최신 ui_ko/index.txt(최소 {min_lines}줄)를 찾지 못했습니다{extra_hint}. '
        '최신 ui_ko/index.txt 가 든 기준선 팩(예: rev5_final/jpkr-data-013.zip)을 --base-zip 으로 지정하세요.'
    )


def _load_base_pack_names(base_manifest):
    """로컬에 기준선 팩 zip 전체가 있으면 모든 엔트리 이름 집합을 반환하고, 일부라도 없으면 None."""
    packs = base_manifest.get('packs') or []
    all_names = set()
    for pack in packs:
        filename = str(pack.get('url', '')).rsplit('/', 1)[-1]
        expected_sha = pack.get('sha256')
        found = None
        for folder in BASE_ZIP_DIRS:
            cand = folder / filename
            if cand.is_file() and cand.stat().st_size == pack.get('size'):
                found = cand
                break
        if found is None or not expected_sha:
            return None
        try:
            with zipfile.ZipFile(found) as archive:
                all_names.update(archive.namelist())
        except (OSError, zipfile.BadZipFile):
            return None
    return all_names


def _load_extra_ui(ui_dir, auto_manifest_out=None):
    """--extra-ui-ko 폴더의 그림 목록을 로드한다. manifest.json 이 있으면 크기·sha256 을 검증하고,
    없으면 폴더 내 *.png 를 정렬 스캔해 manifest.json 사본을 auto_manifest_out 에 기록한다."""
    manifest_path = ui_dir / 'manifest.json'
    rows = []
    if manifest_path.is_file():
        ui_manifest = json.loads(manifest_path.read_text(encoding='utf-8'))
        if not isinstance(ui_manifest, dict):
            raise SystemExit(f'ui_ko manifest 형식이 다릅니다: {manifest_path}')
        for name in sorted(ui_manifest):
            if len(name.encode('utf-8')) >= UK_NAME_MAX or '/' in name or '\\' in name or any(c.isspace() for c in name):
                raise SystemExit(f'ui_ko 파일명이 규칙 위반입니다: {name!r}')
            info = ui_manifest[name] if isinstance(ui_manifest[name], dict) else {}
            path = ui_dir / name
            if not path.is_file():
                raise SystemExit(f'ui_ko 그림이 없습니다: {path}')
            size = path.stat().st_size
            digest = sha256(path)
            if info.get('size') is not None and size != info['size']:
                raise SystemExit(f'ui_ko 크기 불일치: {name} ({size} != {info["size"]})')
            if not info.get('sha256'):
                raise SystemExit(f'ui_ko manifest 에 sha256 이 없습니다: {name}')
            if digest != info['sha256']:
                raise SystemExit(f'ui_ko sha256 불일치: {name} ({digest} != {info["sha256"]})')
            rows.append({'name': name, 'path': path, 'size': size, 'sha256': digest})
        return rows, str(manifest_path)

    generated = {}
    for path in sorted(ui_dir.iterdir()):
        if not path.is_file() or path.suffix.lower() != '.png':
            continue
        name = path.name
        if len(name.encode('utf-8')) >= UK_NAME_MAX or any(c.isspace() for c in name):
            raise SystemExit(f'ui_ko 파일명이 규칙 위반입니다: {name!r}')
        size = path.stat().st_size
        digest = sha256(path)
        rows.append({'name': name, 'path': path, 'size': size, 'sha256': digest})
        generated[name] = {'size': size, 'sha256': digest}
    if not rows:
        raise SystemExit(f'ui_ko 폴더에 PNG 파일이 없습니다: {ui_dir}')
    written = None
    if auto_manifest_out is not None:
        auto_manifest_out.parent.mkdir(parents=True, exist_ok=True)
        auto_manifest_out.write_text(json.dumps(generated, indent=2, ensure_ascii=False) + '\n', encoding='utf-8')
        written = str(auto_manifest_out)
    return rows, written


def _collect_extra_dirs(specs, expect_existing, rows, seen_names, violations, base_names=None):
    """--extra-dir / --extra-dir-replace <zip_prefix>=<local_dir> 의 파일들을 rows 에 추가한다.
    업데이터 허용 경로 계약(DataPack.java / ios_updater.m)과 base 팩 존재 여부를 검증한다."""
    added = 0
    flag_name = '--extra-dir-replace' if expect_existing else '--extra-dir'
    for spec in specs or []:
        prefix, sep, raw_dir = spec.partition('=')
        prefix = prefix.strip().strip('/')
        folder = Path(raw_dir)
        if not sep or not prefix or not folder.is_dir():
            raise SystemExit(f'{flag_name} 인자는 <zip 경로>=<폴더> 형식이어야 합니다: {spec}')
        if prefix == 'ui_ko' or prefix.startswith('ui_ko/'):
            raise SystemExit(f'{flag_name} 에 ui_ko/ 를 직접 넣을 수 없습니다(--extra-ui-ko 를 사용하세요): {spec}')
        dir_files = [p for p in sorted(folder.rglob('*')) if p.is_file() and not p.is_symlink()]
        if not dir_files:
            raise SystemExit(f'{flag_name} 폴더에 파일이 없습니다: {folder}')
        missing_in_base = []
        present_in_base = []
        for path in dir_files:
            rel = path.relative_to(folder).as_posix()
            name = f'{prefix}/{rel}'
            if name in seen_names:
                raise SystemExit(f'{flag_name} 엔트리 이름이 겹칩니다: {name}')
            check_name(name, violations)
            if not _check_updater_destination(name, allow_ui_ko=False):
                raise SystemExit(f'{flag_name} 경로가 업데이터 허용 목록 밖입니다: {name}')
            if base_names is not None:
                if expect_existing and name not in base_names:
                    missing_in_base.append(name)
                elif not expect_existing and name in base_names:
                    present_in_base.append(name)
            size = path.stat().st_size
            rows.append({'name': name, 'source': path, 'size': size, 'sig': f'f:{size}:{sha256(path)}'})
            seen_names.add(name)
            added += 1
        if missing_in_base:
            raise SystemExit(
                f'--extra-dir-replace 대상 {len(missing_in_base)}개가 기준선 팩에 없습니다 '
                f'(신규 파일이면 --extra-dir 사용): {missing_in_base[:5]}'
            )
        if present_in_base:
            raise SystemExit(
                f'--extra-dir 대상 {len(present_in_base)}개가 이미 기준선 팩에 있습니다 '
                f'(덮어쓰기면 --extra-dir-replace 사용): {present_in_base[:5]}'
            )
    return added


def build_extra(args):
    """기준선 manifest 를 그대로 두고 새 증분 팩 하나만 덧붙인다(원본 폴더/기존 팩 생성 경로를 타지 않는다)."""
    base_path = args.base_manifest
    if not base_path.is_file():
        raise SystemExit(f'기준선 manifest 가 없습니다: {base_path}')
    if not args.extra_ui_ko and not args.extra_file and not args.extra_dir and not args.extra_dir_replace:
        raise SystemExit('--base-manifest 모드에는 --extra-ui-ko, --extra-file, --extra-dir 중 하나 이상이 필요합니다.')
    if args.extra_ui_ko and not args.extra_ui_ko.is_dir():
        raise SystemExit(f'ui_ko 폴더가 없습니다: {args.extra_ui_ko}')

    base_manifest = json.loads(base_path.read_text(encoding='utf-8'))
    base_packs = base_manifest.get('packs') or []
    if not base_packs:
        raise SystemExit(f'기준선 manifest 에 packs 가 없습니다: {base_path}')

    pack_id = args.extra_pack_id
    pack_name = f'jpkr-{pack_id}.zip'
    for pack in base_packs:
        if pack.get('id') == pack_id:
            raise SystemExit(f'기준선에 같은 팩 id 가 이미 있습니다: {pack_id}')
        if str(pack.get('url', '')).rsplit('/', 1)[-1] == pack_name:
            raise SystemExit(f'기준선에 같은 팩 파일명이 이미 있습니다: {pack_name}')

    output = args.output
    output.mkdir(parents=True, exist_ok=True)

    base_names = _load_base_pack_names(base_manifest)
    if base_names is None and (args.extra_dir or args.extra_dir_replace or args.extra_file):
        print('Note: local base zips incomplete; skipping base-pack presence check for extra files/dirs', flush=True)

    violations = []
    rows = []
    seen_names = set()
    index_source = None
    index_lines = []
    index_names = []
    popups = []
    ui_manifest_used = None
    replaced = 0

    if args.extra_ui_ko:
        min_base_lines = _min_expected_base_index_lines(base_manifest, args.expected_base_index_lines)
        index_lines, index_source = _find_base_ui_index(base_manifest, args.base_zip, min_lines=min_base_lines)
        auto_man = output / f'{pack_id}_ui_manifest.json'
        popups, ui_manifest_used = _load_extra_ui(args.extra_ui_ko, auto_manifest_out=auto_man)
        if args.expected_ui_count is not None and len(popups) != args.expected_ui_count:
            raise SystemExit(f'ui_ko 그림 수가 예상과 다릅니다: {len(popups)} != {args.expected_ui_count}')
        popup_names = [row['name'] for row in popups]
        if len(set(index_lines)) != len(index_lines):
            raise SystemExit('기존 ui_ko/index.txt 에 중복된 파일명이 있습니다.')
        overlap = sorted(set(index_lines) & set(popup_names))
        if overlap:
            raise SystemExit(f'신규 ui_ko 파일명이 기존 index 와 겹칩니다: {overlap[:10]}')
        index_names = index_lines + popup_names
        if len(index_names) > UK_NAMES_MAX:
            raise SystemExit(f'index.txt 줄 수가 네이티브 상한 UK_NAMES_MAX({UK_NAMES_MAX})를 초과합니다: {len(index_names)}')

        index_body = ''.join(name + '\n' for name in index_names).encode('utf-8')
        rows.append({'name': 'ui_ko/index.txt', 'source': index_body, 'size': len(index_body),
                     'sig': 'b:' + sha256_bytes(index_body)})
        seen_names.add('ui_ko/index.txt')
        for row in popups:
            name = 'ui_ko/' + row['name']
            check_name(name, violations)
            rows.append({'name': name, 'source': row['path'], 'size': row['size'],
                         'sig': f'f:{row["size"]}:{row["sha256"]}'})
            seen_names.add(name)

    # 기존 팩의 파일을 고친 판으로 덮어쓰는 추가 파일(예: res/mst/Ver12_QH70YTbz.dat).
    for spec in args.extra_file or []:
        name, _, path = spec.partition('=')
        path = Path(path)
        if not name or not path.is_file():
            raise SystemExit(f'--extra-file 은 <zip 경로>=<파일> 형식이어야 합니다: {spec}')
        if name in seen_names:
            raise SystemExit(f'--extra-file 이름이 겹칩니다: {name}')
        if name.startswith('ui_ko/'):
            raise SystemExit(f'--extra-file 에 ui_ko/ 를 직접 넣을 수 없습니다(--extra-ui-ko 사용): {name}')
        check_name(name, violations)
        if not _check_updater_destination(name, allow_ui_ko=False):
            raise SystemExit(f'--extra-file 경로가 업데이터 허용 목록 밖입니다: {name}')
        if base_names is not None and name not in base_names:
            raise SystemExit(f'--extra-file 대상이 기준선 팩에 없습니다: {name}')
        size = path.stat().st_size
        rows.append({'name': name, 'source': path, 'size': size, 'sig': f'f:{size}:{sha256(path)}'})
        seen_names.add(name)
        replaced += 1

    # 신규 디렉터리 추가 (--extra-dir) 및 기존 팩 파일 덮어쓰기 디렉터리 (--extra-dir-replace).
    extra_dir_new = _collect_extra_dirs(args.extra_dir, False, rows, seen_names, violations, base_names=base_names)
    extra_dir_rep = _collect_extra_dirs(args.extra_dir_replace, True, rows, seen_names, violations, base_names=base_names)
    replaced += extra_dir_rep

    if violations:
        raise SystemExit(f'zip 엔트리 경로 규칙 위반: {sorted(set(violations))}')

    min_vc = args.min_app_version_code
    if min_vc is None:
        min_vc = base_manifest.get('minAppVersionCode')
    if len(index_names) > UK_NAMES_LEGACY_MAX and int(min_vc or 0) < UK_NAMES_2048_MIN_VC:
        raise SystemExit(
            f'ui_ko/index.txt 가 {len(index_names)}줄(> {UK_NAMES_LEGACY_MAX})이므로 '
            f'--min-app-version-code 는 최소 {UK_NAMES_2048_MIN_VC} 이상이어야 합니다 (현재 {min_vc}).'
        )

    target = output / pack_name
    with zipfile.ZipFile(target, 'w', allowZip64=True) as archive:
        for row in rows:
            write_entry(archive, row)
    size = target.stat().st_size
    unpacked = sum(row['size'] for row in rows)
    digest = sha256(target)

    base_url = _normalize_base_url(args.base_url, args.tag)
    new_pack = {'id': pack_id, 'url': base_url + pack_name,
                'size': size, 'unpackedSize': unpacked, 'sha256': digest}

    problems = []
    try:
        with zipfile.ZipFile(target) as archive:
            infos = archive.infolist()
    except (OSError, zipfile.BadZipFile) as exc:
        infos = []
        problems.append(f'{pack_name}: 열기 실패 {exc}')
    if infos:
        if len(infos) != len(rows):
            problems.append(f'{pack_name}: 엔트리 {len(infos)} != {len(rows)}')
        expanded = sum(info.file_size for info in infos)
        if expanded != unpacked:
            problems.append(f'{pack_name}: unpackedSize {expanded} != {unpacked}')

    revision = args.revision
    version_date = args.version_date or date.today().strftime('%Y.%m.%d')
    version = f'{version_date}.{revision}'
    packs = [dict(pack) for pack in base_packs] + [new_pack]
    manifest = {'schema': 1, 'revision': revision, 'version': version,
                'minAppVersionCode': min_vc, 'packs': packs}
    manifest['downloadBytes'] = sum(pack.get('size', 0) for pack in packs)
    manifest['installedBytes'] = base_manifest.get('installedBytes', 0) + unpacked
    manifest['files'] = base_manifest.get('files', 0) + len(rows) - replaced   # 덮어쓰는 파일은 개수에서 뺀다

    # 주지 않은 쪽은 기준선 항목을 그대로 둔다.
    if args.app_apk or args.app_url:
        app = build_app_metadata(args.app_apk, args.app_version, args.app_version_code,
                                 args.app_version_name, args.app_url, base_url, 'APK',
                                 '--app-apk', '--app-version-code')
        if app:
            manifest['app'] = app
    elif 'app' in base_manifest:
        manifest['app'] = base_manifest['app']
    if args.ios_ipa or args.ios_url:
        ios_app = build_app_metadata(args.ios_ipa, args.ios_version, args.ios_version_code,
                                     args.ios_version_name, args.ios_url, base_url, 'IPA',
                                     '--ios-ipa/--ios-url', '--ios-version-code')
        if ios_app:
            manifest['iosApp'] = ios_app
    elif 'iosApp' in base_manifest:
        manifest['iosApp'] = base_manifest['iosApp']

    check = {
        'ok': not problems,
        'mode': 'extra-pack',
        'baseManifest': str(base_path),
        'baseRevision': base_manifest.get('revision'),
        'revision': revision,
        'version': version,
        'minAppVersionCode': min_vc,
        'packs': len(packs),
        'newPack': {'id': pack_id, 'name': pack_name, 'entries': len(rows), 'size': size,
                    'unpackedSize': unpacked, 'sha256': digest},
        'uiIndex': {'source': index_source, 'existingLines': len(index_lines),
                    'addedFiles': len(popups), 'lines': len(index_names),
                    'manifest': ui_manifest_used},
        'extraDirs': {'added': extra_dir_new, 'replaced': extra_dir_rep},
        'downloadBytes': manifest['downloadBytes'],
        'installedBytes': manifest['installedBytes'],
        'files': manifest['files'],
        'errors': problems,
    }
    (output / 'latest.json').write_text(json.dumps(manifest, indent=2) + '\n', encoding='utf-8')
    (output / 'check.json').write_text(json.dumps(check, indent=2) + '\n', encoding='utf-8')

    print(f'Extra pack {pack_name}: {size / 1e6:.1f} MB, expanded {unpacked / 1e6:.1f} MB, '
          f'{len(rows)} entries (index {len(index_names)} lines, ui_ko +{len(popups)}, '
          f'extra_dir +{extra_dir_new}/replace {extra_dir_rep})', flush=True)
    if index_source:
        print(f'Base index source: {index_source} ({len(index_lines)} lines)', flush=True)
    print(f'revision {base_manifest.get("revision")} -> {revision}, packs {len(base_packs)} -> {len(packs)}, '
          f'minAppVersionCode {min_vc}, sha256 {digest}', flush=True)
    if problems:
        print('CHECK FAILED', flush=True)
        for problem in problems:
            print('  ' + str(problem), flush=True)
        return 1
    print('CHECK OK', flush=True)
    return 0


def _update_latest_keep_packs(output, args, base):
    latest_path = output / 'latest.json'
    if not latest_path.is_file():
        raise SystemExit(f'--keep-packs: 기존 latest.json 이 없습니다: {latest_path}')
    manifest = json.loads(latest_path.read_text(encoding='utf-8'))
    for pack in manifest.get('packs') or []:
        target = output / pack['url'].rsplit('/', 1)[-1]
        if not target.is_file():
            raise SystemExit(f'--keep-packs: 팩 파일이 없습니다: {target}')
        if target.stat().st_size != pack['size']:
            raise SystemExit(f'--keep-packs: 팩 크기 불일치: {target}')
    manifest['revision'] = args.revision
    manifest['version'] = f'2026.11.17.{args.revision}'
    manifest['minAppVersionCode'] = args.min_app_version_code
    _attach_app_metadata(manifest, args, base)
    latest_path.write_text(json.dumps(manifest, indent=2) + '\n', encoding='utf-8')
    print(f'Updated {latest_path} metadata only (kept {len(manifest.get("packs") or [])} packs)', flush=True)
    return 0


def build(args):
    if args.base_manifest:
        # 기준선 고정 + 추가 팩 모드: 원본 폴더·기존 팩 생성 경로를 타지 않는다.
        return build_extra(args)
    if args.min_app_version_code is None:
        raise SystemExit('--min-app-version-code 가 필요합니다 (--base-manifest 모드에서는 생략 가능).')
    output = args.output
    base = _normalize_base_url(args.base_url, args.tag)
    if args.keep_packs:
        return _update_latest_keep_packs(output, args, base)

    required = 15 * 1024 ** 3
    anchor = output
    while not anchor.exists() and anchor != anchor.parent:
        anchor = anchor.parent
    free = shutil.disk_usage(str(anchor)).free
    if free < required:
        raise SystemExit(f'디스크 여유 부족: {free / 1e9:.1f} GB < 15 GB. 출력을 만들지 않았습니다: {output}')
    output.mkdir(parents=True, exist_ok=True)

    entries, stats, duplicates, violations, errors = build_plan(args.source)
    # 계획 단계에서 확정된 오류는 15GB 를 쓰기 전에 멈춘다. check.json 은 남긴다.
    plan_problems = (stats['resourceNameCollisions'] + stats['replacedMissing']
                     + sorted(set(duplicates)) + sorted(set(violations)))
    if plan_problems:
        check = {'ok': False, 'stage': 'plan', 'replaced': stats['replaced'],
                 'resourceNameCollisions': stats['resourceNameCollisions'],
                 'replacedMissing': stats['replacedMissing'],
                 'duplicateEntries': sorted(set(duplicates)),
                 'pathViolations': sorted(set(violations))}
        (output / 'check.json').write_text(json.dumps(check, indent=2) + '\n', encoding='utf-8')
        print('CHECK FAILED (plan): 팩을 만들지 않았습니다.', flush=True)
        for problem in plan_problems:
            print('  ' + str(problem), flush=True)
        return 1
    limit = args.pack_mib * MB
    packs = pack_plan(entries, limit)

    reuse = {}
    state_path = output / 'reuse_state.json'
    if args.reuse and state_path.is_file():
        for row in json.loads(state_path.read_text(encoding='utf-8')).get('packs', []):
            reuse[row['name']] = row

    manifest = {'schema': 1, 'revision': args.revision, 'version': f'2026.11.17.{args.revision}',
                'minAppVersionCode': args.min_app_version_code, 'packs': []}
    check_packs = []
    new_state = []
    total_entries = 0

    for number, rows in enumerate(packs, 1):
        name = f'jpkr-data-{number:03d}.zip'
        target = output / name
        raw = sum(row['size'] for row in rows)
        sigs = [row['sig'] for row in rows]
        saved = reuse.get(name)
        if (saved and target.is_file() and saved.get('raw') == raw and saved.get('sigs') == sigs
                and (sha := sha256(target)) == saved.get('sha256')):
            print(f'Reused {name}: {target.stat().st_size / 1e6:.1f} MB', flush=True)
        else:
            with zipfile.ZipFile(target, 'w', allowZip64=True) as archive:
                for row in rows:
                    write_entry(archive, row)
            sha = sha256(target)
            print(f'Finished {name}: {target.stat().st_size / 1e6:.1f} MB, '
                  f'expanded {raw / 1e6:.1f} MB, {len(rows)} entries', flush=True)
        size = target.stat().st_size
        if size >= 2 * 1024 ** 3:
            errors.append(f'Pack exceeds 2 GiB: {name} ({size} bytes)')
        manifest['packs'].append({'id': 'data-' + str(number).zfill(3), 'url': base + name,
                                  'size': size, 'unpackedSize': raw, 'sha256': sha})
        check_packs.append({'name': name, 'entries': len(rows), 'size': size,
                            'unpackedSize': raw, 'sha256': sha})
        new_state.append({'name': name, 'raw': raw, 'sigs': sigs, 'sha256': sha})
        total_entries += len(rows)

    manifest['downloadBytes'] = sum(p['size'] for p in manifest['packs'])
    manifest['installedBytes'] = sum(p['unpackedSize'] for p in manifest['packs'])
    manifest['files'] = total_entries

    _attach_app_metadata(manifest, args, base)

    # 자동 점검: 다시 열어 엔트리 수·unpackedSize·sha256 을 매니페스트와 대조.
    mismatches = []
    for pack, meta in zip(manifest['packs'], check_packs):
        target = output / pack['url'].rsplit('/', 1)[-1]
        try:
            with zipfile.ZipFile(target) as archive:
                infos = archive.infolist()
        except (OSError, zipfile.BadZipFile) as exc:
            mismatches.append(f'{meta["name"]}: 열기 실패 {exc}')
            continue
        if len(infos) != meta['entries']:
            mismatches.append(f'{meta["name"]}: 엔트리 {len(infos)} != {meta["entries"]}')
        expanded = sum(i.file_size for i in infos)
        if expanded != meta['unpackedSize']:
            mismatches.append(f'{meta["name"]}: unpackedSize {expanded} != {meta["unpackedSize"]}')
        if sha256(target) != meta['sha256']:
            mismatches.append(f'{meta["name"]}: sha256 불일치')
    errors.extend(mismatches)

    total_bytes = manifest['installedBytes']
    collisions = stats['resourceNameCollisions']
    check = {
        'ok': not (errors or duplicates or violations or stats['replacedMissing'] or collisions),
        'totalEntries': total_entries,
        'totalBytes': total_bytes,
        'packs': check_packs,
        'replaced': stats['replaced'],
        'replacedTotal': sum(stats['replaced'].values()),
        'replacedMissing': stats['replacedMissing'],
        'overlaps': stats['overlaps'],
        'sourceFiles': stats['sourceFiles'],
        'excluded': {'index': stats['excludedIndex'], 'nonGame': stats['excludedNonGame']},
        'duplicateEntries': sorted(set(duplicates)),
        'pathViolations': sorted(set(violations)),
        'resourceNameCollisions': collisions,
        'registryKeys': stats['registryKeys'],
        'manifestMismatches': mismatches,
        'errors': errors,
    }

    (output / 'latest.json').write_text(json.dumps(manifest, indent=2) + '\n', encoding='utf-8')
    (output / 'check.json').write_text(json.dumps(check, indent=2) + '\n', encoding='utf-8')
    if args.reuse:
        state_path.write_text(json.dumps({'packs': new_state}, indent=1) + '\n', encoding='utf-8')

    print(f'Complete: {total_entries} entries, {len(manifest["packs"])} packs, '
          f'{total_bytes / 1e9:.2f} GB installed, {manifest["downloadBytes"] / 1e9:.2f} GB download',
          flush=True)
    print(f'Korean replacements: map {stats["replaced"]["map"]}, '
          f'story {stats["replaced"]["story"]}, master {stats["replaced"]["master"]} '
          f'(total {sum(stats["replaced"].values())})', flush=True)
    print(f'Excluded: .i {stats["excludedIndex"]}, non-game {stats["excludedNonGame"]}; '
          f'duplicates {len(check["duplicateEntries"])}; path violations {len(check["pathViolations"])}; '
          f'res name collisions {len(collisions)}',
          flush=True)
    if stats['overlaps']:
        print(f'Overlap between ko_map and ko_story resolved by mtime: {stats["overlaps"]}', flush=True)
    if check['ok']:
        print('CHECK OK', flush=True)
    else:
        print('CHECK FAILED', flush=True)
        for problem in errors + check['duplicateEntries'] + check['pathViolations'] + stats['replacedMissing'] + collisions:
            print('  ' + str(problem), flush=True)
    return 0 if check['ok'] else 1


def main():
    parser = argparse.ArgumentParser(description='JP 한국어 오프라인 데이터 팩 생성')
    parser.add_argument('--output', type=Path, default=ROOT / 'build/out/release/v0.1.0')
    parser.add_argument('--source', type=Path, default=SOURCE)
    parser.add_argument('--tag', default='v0.1.0')
    parser.add_argument('--base-url', default=None,
                        help='URL 접두 (기본 https://github.com/gilsek/ffbejpn-kor/releases/download/<tag>/)')
    parser.add_argument('--revision', type=int, default=1)
    parser.add_argument('--min-app-version-code', type=int, default=None,
                        help='--base-manifest 모드에서는 생략하면 기준선 값을 유지한다')
    parser.add_argument('--base-manifest', type=Path, default=None,
                        help='기준선 latest.json. 주면 그 packs 를 그대로 두고 새 팩 하나만 덧붙인다')
    parser.add_argument('--base-zip', type=Path, default=None,
                        help='--base-manifest 모드에서 기존 ui_ko/index.txt 를 읽을 기준선 zip (기본: 최신 팩 자동 탐색)')
    parser.add_argument('--expected-base-index-lines', type=int, default=None,
                        help='--base-manifest 모드에서 기존 ui_ko/index.txt 최소 줄 수 (기본: rev>=5면 270)')
    parser.add_argument('--extra-ui-ko', type=Path, default=None,
                        help='--base-manifest 모드에서 넣을 ui_ko 그림 폴더 (manifest.json 있으면 검증, 없으면 PNG 스캔)')
    parser.add_argument('--expected-ui-count', type=int, default=None,
                        help='--extra-ui-ko 에 기대하는 PNG 장수 (지정 시 불일치하면 중단)')
    parser.add_argument('--extra-file', action='append', default=None,
                        help='--base-manifest 모드에서 새 팩에 같이 넣을 파일 <zip 경로>=<파일> (기존 파일을 덮어쓸 때)')
    parser.add_argument('--extra-dir', action='append', default=None,
                        help='--base-manifest 모드에서 새 팩에 신규로 통째로 넣을 폴더 <zip 접두>=<로컬 폴더>')
    parser.add_argument('--extra-dir-replace', action='append', default=None,
                        help='--base-manifest 모드에서 기존 팩 파일을 덮어쓸 폴더 <zip 접두>=<로컬 폴더> (files 개수 불변)')
    parser.add_argument('--version-date', default=None,
                        help='--base-manifest 모드 version 날짜 접두 YYYY.MM.DD (기본: 오늘 날짜)')
    parser.add_argument('--extra-pack-id', default='data-014',
                        help='--base-manifest 모드에서 붙일 팩 id (파일명은 jpkr-<id>.zip)')
    parser.add_argument('--pack-mib', type=int, default=1400)
    parser.add_argument('--reuse', action='store_true',
                        help='reuse_state.json 과 내용 서명이 같은 팩은 다시 압축하지 않는다')
    parser.add_argument('--keep-packs', action='store_true',
                        help='기존 latest.json 의 packs 목록·통계를 그대로 유지하고 app/iosApp 메타데이터만 갱신한다')
    parser.add_argument('--app-apk', default=None)
    parser.add_argument('--app-version', default='0.1.0')
    parser.add_argument('--app-version-name', default=None)
    parser.add_argument('--app-version-code', type=int, default=None)
    parser.add_argument('--app-url', default=None)
    parser.add_argument('--ios-ipa', default=None)
    parser.add_argument('--ios-version', default='0.1.0')
    parser.add_argument('--ios-version-name', default=None)
    parser.add_argument('--ios-version-code', type=int, default=None)
    parser.add_argument('--ios-url', default=None)
    args = parser.parse_args()
    try:
        return build(args)
    except (SystemExit, KeyboardInterrupt):
        raise


if __name__ == '__main__':
    sys.exit(main())
