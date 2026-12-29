from __future__ import annotations

import argparse
from datetime import datetime, timedelta, timezone
import hashlib
import json
from pathlib import Path
import plistlib
import re
import struct
import sys
import zipfile

DEFAULT_LATEST = Path(r'D:\Release\ffbejpn-kor\data\latest.json')
DEFAULT_OUT = Path(r'D:\Release\ffbejpn-kor\data\altstore-source.json')

SOURCE_NAME = 'Exvius KR'
SOURCE_IDENTIFIER = 'com.exvius.jpkorean.source'
SOURCE_SUBTITLE = 'FFBE 오프라인 한국어판 공식 배포 소스'
SOURCE_DESCRIPTION = (
    '파이널 판타지 브레이브 엑스비어스(FFBE) 오프라인 한국어판(Exvius KR) iOS 배포 소스입니다. '
    '기존 앱 위에 덮어쓰기 업데이트 시 세이브 데이터가 유지됩니다.'
)
ICON_URL = 'https://raw.githubusercontent.com/gilsek/ffbejpn-kor/main/data/icon.png'
WEBSITE_URL = 'https://github.com/gilsek/ffbejpn-kor'
TINT_COLOR = '#1E6BFF'

APP_NAME = 'Exvius KR'
DEVELOPER_NAME = 'gilsek'
APP_SUBTITLE = 'FFBE 오프라인 한국어판'
APP_DESCRIPTION = (
    '파이널 판타지 브레이브 엑스비어스(FFBE) 오프라인 한국어판 iOS 버전입니다.\n\n'
    '• 기존 설치된 앱 위에 덮어쓰기 업데이트하면 세이브 데이터가 그대로 유지됩니다.\n'
    '• 게임 데이터팩은 최초 실행 시 앱 내부 업데이터에서 자동 다운로드됩니다.'
)
APP_CATEGORY = 'games'
MAX_VERSIONS = 5

KST = timezone(timedelta(hours=9))
SHA256_RE = re.compile(r'^[0-9a-f]{64}$')
VERSION_RE = re.compile(r'^\d+(\.\d+)*$')
EXCLUDED_ENTITLEMENTS = frozenset({
    'application-identifier',
    'team-identifier',
    'com.apple.developer.team-identifier',
})

MACHO_MAGICS = frozenset({
    b'\xcf\xfa\xed\xfe',
    b'\xce\xfa\xed\xfe',
    b'\xfe\xed\xfa\xcf',
    b'\xfe\xed\xfa\xce',
    b'\xca\xfe\xba\xbe',
    b'\xca\xfe\xba\xbf',
})
LC_CODE_SIGNATURE = 0x1D
CSMAGIC_EMBEDDED_SIGNATURE = 0xFADE0CC0
CSMAGIC_EMBEDDED_ENTITLEMENTS = 0xFADE7171


def _sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with path.open('rb') as f:
        while True:
            chunk = f.read(1024 * 1024)
            if not chunk:
                break
            h.update(chunk)
    return h.hexdigest().lower()


def _extract_thin_macho_entitlements(slice_data: bytes) -> list[dict]:
    if len(slice_data) < 28:
        return []
    head = slice_data[:4]
    if head == b'\xcf\xfa\xed\xfe':
        endian, hdr_size = '<', 32
    elif head == b'\xce\xfa\xed\xfe':
        endian, hdr_size = '<', 28
    elif head == b'\xfe\xed\xfa\xcf':
        endian, hdr_size = '>', 32
    elif head == b'\xfe\xed\xfa\xce':
        endian, hdr_size = '>', 28
    else:
        return []
    if len(slice_data) < hdr_size:
        return []

    ncmds = struct.unpack(endian + 'I', slice_data[16:20])[0]
    off = hdr_size
    out: list[dict] = []
    for _ in range(ncmds):
        if off + 8 > len(slice_data):
            break
        cmd, cmdsize = struct.unpack(endian + 'II', slice_data[off:off + 8])
        if cmdsize < 8 or off + cmdsize > len(slice_data):
            break
        if cmd == LC_CODE_SIGNATURE and cmdsize >= 16:
            dataoff, datasize = struct.unpack(endian + 'II', slice_data[off + 8:off + 16])
            if dataoff + datasize <= len(slice_data) and datasize >= 12:
                sig = slice_data[dataoff:dataoff + datasize]
                smagic, slen, scount = struct.unpack('>III', sig[:12])
                if smagic == CSMAGIC_EMBEDDED_SIGNATURE and slen <= len(sig):
                    for idx in range(scount):
                        idx_off = 12 + idx * 8
                        if idx_off + 8 > len(sig):
                            break
                        _btype, boff = struct.unpack('>II', sig[idx_off:idx_off + 8])
                        if boff + 8 > len(sig):
                            continue
                        bmagic, blen = struct.unpack('>II', sig[boff:boff + 8])
                        if bmagic == CSMAGIC_EMBEDDED_ENTITLEMENTS and blen > 8 and boff + blen <= len(sig):
                            parsed = plistlib.loads(sig[boff + 8:boff + blen])
                            if isinstance(parsed, dict):
                                out.append(parsed)
        off += cmdsize
    return out


def extract_macho_entitlements(data: bytes) -> list[dict]:
    if len(data) < 28:
        return []
    head = data[:4]
    if head in (b'\xca\xfe\xba\xbe', b'\xca\xfe\xba\xbf'):
        nfat = struct.unpack('>I', data[4:8])[0]
        if not (1 <= nfat <= 32):
            return []
        entry_size = 20 if head == b'\xca\xfe\xba\xbe' else 32
        if 8 + nfat * entry_size > len(data):
            return []
        out: list[dict] = []
        for i in range(nfat):
            eoff = 8 + i * entry_size
            if entry_size == 20:
                _, _, foff, fsize, _ = struct.unpack('>IIIII', data[eoff:eoff + 20])
            else:
                _, _, foff, fsize, _, _ = struct.unpack('>IIQQII', data[eoff:eoff + 32])
            if foff + fsize <= len(data):
                out.extend(_extract_thin_macho_entitlements(data[foff:foff + fsize]))
        return out
    return _extract_thin_macho_entitlements(data)


def inspect_ipa(ipa_path: Path) -> dict:
    if not ipa_path.is_file():
        raise FileNotFoundError(f'IPA not found: {ipa_path}')

    size = ipa_path.stat().st_size
    sha256 = _sha256_file(ipa_path)
    entitlement_keys: set[str] = set()

    with zipfile.ZipFile(ipa_path, 'r') as zf:
        app_plists = [
            n for n in zf.namelist()
            if re.fullmatch(r'Payload/[^/]+\.app/Info\.plist', n)
        ]
        if len(app_plists) != 1:
            raise ValueError(f'Expected 1 top-level .app/Info.plist in IPA, found {app_plists}')
        app_prefix = app_plists[0].rsplit('/', 1)[0] + '/'
        info = plistlib.loads(zf.read(app_plists[0]))
        if not isinstance(info, dict):
            raise ValueError('Info.plist did not parse to a dict')

        for zi in zf.infolist():
            if zi.is_dir() or zi.file_size < 28 or not zi.filename.startswith(app_prefix):
                continue
            with zf.open(zi, 'r') as f:
                magic = f.read(4)
            if magic not in MACHO_MAGICS:
                continue
            for ent_dict in extract_macho_entitlements(zf.read(zi.filename)):
                for key, val in ent_dict.items():
                    if key in EXCLUDED_ENTITLEMENTS:
                        continue
                    if isinstance(val, bool) and not val:
                        continue
                    entitlement_keys.add(str(key))

    privacy = {
        k: v
        for k, v in sorted(info.items())
        if k.endswith('UsageDescription') and isinstance(v, str) and v.strip()
    }

    return {
        'size': size,
        'sha256': sha256,
        'bundleIdentifier': str(info.get('CFBundleIdentifier') or '').strip(),
        'version': str(info.get('CFBundleShortVersionString') or '').strip(),
        'buildVersion': str(info.get('CFBundleVersion') or '').strip(),
        'marketingVersion': str(info.get('ExvAppVersion') or '').strip(),
        'minOSVersion': str(info.get('MinimumOSVersion') or '').strip(),
        'appPermissions': {
            'entitlements': sorted(entitlement_keys),
            'privacy': privacy,
        },
    }


def _load_latest_ios(latest_path: Path) -> dict:
    if not latest_path.is_file():
        raise FileNotFoundError(f'latest.json not found: {latest_path}')
    data = json.loads(latest_path.read_text(encoding='utf-8'))
    ios_app = data.get('iosApp')
    if not isinstance(ios_app, dict):
        raise ValueError('latest.json missing "iosApp" object')

    marketing = str(ios_app.get('versionName') or ios_app.get('version') or '').strip()
    version_code = str(ios_app.get('versionCode') or '').strip()
    url = str(ios_app.get('url') or '').strip()
    size = ios_app.get('size')
    sha256 = str(ios_app.get('sha256') or '').strip().lower()

    if not marketing:
        raise ValueError('latest.json iosApp missing version/versionName')
    if not version_code:
        raise ValueError('latest.json iosApp missing versionCode')
    if not url.startswith('https://'):
        raise ValueError(f'latest.json iosApp url must be https://, got {url!r}')
    if isinstance(size, bool) or not isinstance(size, int) or size <= 0:
        raise ValueError(f'latest.json iosApp size must be positive int, got {size!r}')
    if not SHA256_RE.fullmatch(sha256):
        raise ValueError(f'latest.json iosApp sha256 invalid: {sha256!r}')

    version = marketing.split('-')[0]
    if not VERSION_RE.fullmatch(version):
        raise ValueError(
            f'Derived version from {marketing!r} must match ^\\d+(\\.\\d+)*$, got {version!r}'
        )

    return {
        'version': version,
        'buildVersion': version_code,
        'marketingVersion': marketing,
        'downloadURL': url,
        'size': size,
        'sha256': sha256,
    }


def _cross_check_ipa_latest(ipa_info: dict, latest_ios: dict) -> list[str]:
    errors: list[str] = []
    if ipa_info['size'] != latest_ios['size']:
        errors.append(f"IPA size mismatch: ipa={ipa_info['size']} vs latest.json={latest_ios['size']}")
    if ipa_info['sha256'] != latest_ios['sha256']:
        errors.append(f"IPA sha256 mismatch: ipa={ipa_info['sha256']} vs latest.json={latest_ios['sha256']}")
    if ipa_info['buildVersion'] != latest_ios['buildVersion']:
        errors.append(
            f"CFBundleVersion mismatch: ipa={ipa_info['buildVersion']!r} vs latest.json={latest_ios['buildVersion']!r}"
        )
    if ipa_info['version'] != latest_ios['version']:
        errors.append(
            f"CFBundleShortVersionString mismatch: ipa={ipa_info['version']!r} vs latest.json={latest_ios['version']!r}"
        )
    if ipa_info['marketingVersion'] and ipa_info['marketingVersion'] != latest_ios['marketingVersion']:
        errors.append(
            f"ExvAppVersion mismatch: ipa={ipa_info['marketingVersion']!r} vs latest.json={latest_ios['marketingVersion']!r}"
        )
    return errors


def _valid_iso_date(val: str) -> bool:
    if not isinstance(val, str) or not val.strip():
        return False
    try:
        dt = datetime.fromisoformat(val)
    except ValueError:
        return False
    return dt.tzinfo is not None


MOJIBAKE_RE = re.compile(r'\ufffd|\?{4,}')


def _has_mojibake(text: object) -> bool:
    return isinstance(text, str) and bool(MOJIBAKE_RE.search(text))


def _contains_key_recursive(obj: object, forbidden_key: str) -> bool:
    if isinstance(obj, dict):
        if forbidden_key in obj:
            return True
        return any(_contains_key_recursive(v, forbidden_key) for v in obj.values())
    if isinstance(obj, list):
        return any(_contains_key_recursive(v, forbidden_key) for v in obj)
    return False


def validate_source(
    doc: dict,
    latest_ios: dict,
    ipa_info: dict | None = None,
) -> list[str]:
    errors: list[str] = []
    if not isinstance(doc, dict):
        return ['Root JSON must be an object']

    if _contains_key_recursive(doc, 'marketplaceID'):
        errors.append('Forbidden key "marketplaceID" present')
    if 'version' in doc:
        errors.append('Top-level "version" must be omitted for SideStore v1/v2 compatibility')

    for k in ('name', 'identifier', 'subtitle', 'description', 'iconURL', 'website', 'tintColor'):
        if not isinstance(doc.get(k), str) or not doc[k].strip():
            errors.append(f'Top-level {k!r} must be a non-empty string')
    for k in ('name', 'subtitle', 'description'):
        if _has_mojibake(doc.get(k)):
            errors.append(f'Top-level {k!r} contains broken UTF-8/mojibake (U+FFFD or ????)')

    apps = doc.get('apps')
    if not isinstance(apps, list) or not apps or not isinstance(apps[0], dict):
        errors.append('Top-level "apps" must be a non-empty list of objects')
        return errors

    app = apps[0]
    if _has_mojibake(app.get('versionDescription')):
        errors.append('apps[0].versionDescription contains broken UTF-8/mojibake (U+FFFD or ????)')
    for k in ('name', 'subtitle', 'localizedDescription', 'developerName'):
        if _has_mojibake(app.get(k)):
            errors.append(f'apps[0].{k} contains broken UTF-8/mojibake (U+FFFD or ????)')
    for k in ('name', 'bundleIdentifier', 'developerName', 'subtitle', 'localizedDescription', 'iconURL', 'tintColor', 'category'):
        if not isinstance(app.get(k), str) or not app[k].strip():
            errors.append(f'apps[0].{k} must be a non-empty string')

    bundle_id = app.get('bundleIdentifier')
    featured = doc.get('featuredApps')
    if not isinstance(featured, list) or bundle_id not in featured:
        errors.append('featuredApps must include apps[0].bundleIdentifier')

    versions = app.get('versions')
    if not isinstance(versions, list) or not (1 <= len(versions) <= MAX_VERSIONS):
        errors.append(f'apps[0].versions must have 1..{MAX_VERSIONS} entries')
        return errors

    for idx, ver in enumerate(versions):
        if not isinstance(ver, dict):
            errors.append(f'apps[0].versions[{idx}] must be an object')
            continue
        for k in ('version', 'buildVersion', 'marketingVersion', 'localizedDescription', 'minOSVersion'):
            if not isinstance(ver.get(k), str) or not ver[k].strip():
                errors.append(f'versions[{idx}].{k} must be a non-empty string')
        if _has_mojibake(ver.get('localizedDescription')):
            errors.append(f'versions[{idx}].localizedDescription contains broken UTF-8/mojibake (U+FFFD or ????)')
        if isinstance(ver.get('version'), str) and not VERSION_RE.fullmatch(ver['version']):
            errors.append(f'versions[{idx}].version must match ^\\d+(\\.\\d+)*$, got {ver["version"]!r}')
        if not _valid_iso_date(ver.get('date', '')):
            errors.append(f'versions[{idx}].date must be timezone-aware ISO 8601')
        if not isinstance(ver.get('downloadURL'), str) or not ver['downloadURL'].startswith('https://'):
            errors.append(f'versions[{idx}].downloadURL must be an https:// URL')
        sz = ver.get('size')
        if isinstance(sz, bool) or not isinstance(sz, int) or sz <= 0:
            errors.append(f'versions[{idx}].size must be a positive int')
        if not isinstance(ver.get('sha256'), str) or not SHA256_RE.fullmatch(ver['sha256']):
            errors.append(f'versions[{idx}].sha256 must be 64 lowercase hex chars')

    v0 = versions[0]
    if isinstance(v0, dict):
        for field in ('version', 'buildVersion', 'marketingVersion', 'downloadURL', 'size', 'sha256'):
            if v0.get(field) != latest_ios.get(field):
                errors.append(f'versions[0].{field}={v0.get(field)!r} != latest.json {latest_ios.get(field)!r}')

        legacy_map = {
            'version': v0.get('version'),
            'versionDate': v0.get('date'),
            'versionDescription': v0.get('localizedDescription'),
            'downloadURL': v0.get('downloadURL'),
            'size': v0.get('size'),
        }
        for lk, expected in legacy_map.items():
            if app.get(lk) != expected:
                errors.append(f'apps[0].{lk}={app.get(lk)!r} does not match versions[0] ({expected!r})')

    perms = app.get('appPermissions')
    if not isinstance(perms, dict):
        errors.append('apps[0].appPermissions must be an object')
    else:
        ents = perms.get('entitlements')
        priv = perms.get('privacy')
        if not isinstance(ents, list) or any(not isinstance(e, str) or e in EXCLUDED_ENTITLEMENTS for e in ents):
            errors.append('apps[0].appPermissions.entitlements must be a list of allowed entitlement strings')
        if not isinstance(priv, dict) or any(
            not isinstance(pk, str) or not pk.endswith('UsageDescription') or not isinstance(pv, str) or not pv.strip()
            for pk, pv in priv.items()
        ):
            errors.append('apps[0].appPermissions.privacy must map *UsageDescription keys to non-empty strings')

    news = doc.get('news')
    if not isinstance(news, list) or not news or not isinstance(news[0], dict):
        errors.append('Top-level "news" must contain at least 1 item')
    else:
        n0 = news[0]
        for nk in ('identifier', 'title', 'caption'):
            if not isinstance(n0.get(nk), str) or not n0[nk].strip():
                errors.append(f'news[0].{nk} must be a non-empty string')
        if not _valid_iso_date(n0.get('date', '')):
            errors.append('news[0].date must be timezone-aware ISO 8601')
        if n0.get('appID') != bundle_id:
            errors.append(f'news[0].appID={n0.get("appID")!r} != {bundle_id!r}')
        if n0.get('notify') is not False:
            errors.append(f'news[0].notify must be false, got {n0.get("notify")!r}')
    if isinstance(news, list):
        for nidx, nitem in enumerate(news):
            if isinstance(nitem, dict):
                for nk in ('title', 'caption'):
                    if _has_mojibake(nitem.get(nk)):
                        errors.append(f'news[{nidx}].{nk} contains broken UTF-8/mojibake (U+FFFD or ????)')

    if ipa_info is not None:
        errors.extend(_cross_check_ipa_latest(ipa_info, latest_ios))
        if bundle_id != ipa_info['bundleIdentifier']:
            errors.append(f"bundleIdentifier={bundle_id!r} != IPA {ipa_info['bundleIdentifier']!r}")
        if isinstance(v0, dict) and v0.get('minOSVersion') != ipa_info['minOSVersion']:
            errors.append(f"versions[0].minOSVersion={v0.get('minOSVersion')!r} != IPA {ipa_info['minOSVersion']!r}")
        if perms != ipa_info['appPermissions']:
            errors.append(f"appPermissions mismatch vs IPA: {perms!r} != {ipa_info['appPermissions']!r}")

    return errors


def _make_news_caption(description: str) -> str:
    for line in description.splitlines():
        clean = line.strip().lstrip('-•* ').strip()
        if clean:
            return clean if len(clean) <= 140 else clean[:137] + '...'
    return '최신 버전 업데이트가 배포되었습니다.'


def sync_source(
    latest_path: Path,
    out_path: Path,
    ipa_path: Path | None = None,
    description: str | None = None,
    notes_file: Path | None = None,
    date_str: str | None = None,
) -> dict:
    latest_ios = _load_latest_ios(latest_path)

    existing_doc: dict | None = None
    existing_app: dict | None = None
    existing_versions: list[dict] = []
    if out_path.is_file():
        existing_doc = json.loads(out_path.read_text(encoding='utf-8'))
        apps = existing_doc.get('apps') if isinstance(existing_doc, dict) else None
        if isinstance(apps, list) and apps and isinstance(apps[0], dict):
            existing_app = apps[0]
            if isinstance(existing_app.get('versions'), list):
                existing_versions = [v for v in existing_app['versions'] if isinstance(v, dict)]

    ipa_info: dict | None = None
    if ipa_path is not None:
        ipa_info = inspect_ipa(ipa_path)
        cross_errs = _cross_check_ipa_latest(ipa_info, latest_ios)
        if cross_errs:
            raise ValueError('; '.join(cross_errs))
        bundle_id = ipa_info['bundleIdentifier']
        version = ipa_info['version']
        build_version = ipa_info['buildVersion']
        marketing_version = ipa_info['marketingVersion'] or latest_ios['marketingVersion']
        min_os_version = ipa_info['minOSVersion']
        app_permissions = ipa_info['appPermissions']
    else:
        if existing_app is None or not existing_versions:
            raise ValueError('Existing --out not found/incomplete and --ipa not provided')
        existing_top_build = str(existing_versions[0].get('buildVersion') or '').strip()
        if existing_top_build != latest_ios['buildVersion']:
            raise ValueError(
                f"New build detected (buildVersion {existing_top_build!r} -> {latest_ios['buildVersion']!r}); "
                '--ipa is required to inspect appPermissions/minOSVersion for a new build'
            )
        bundle_id = str(existing_app.get('bundleIdentifier') or '').strip()
        app_permissions = existing_app.get('appPermissions')
        min_os_version = str(existing_versions[0].get('minOSVersion') or '').strip()
        if not bundle_id or not isinstance(app_permissions, dict) or not min_os_version:
            raise ValueError('Existing --out missing bundleIdentifier/appPermissions/minOSVersion; pass --ipa')
        version = latest_ios['version']
        build_version = latest_ios['buildVersion']
        marketing_version = latest_ios['marketingVersion']

    if not VERSION_RE.fullmatch(version):
        raise ValueError(f'version must match ^\\d+(\\.\\d+)*$, got {version!r}')

    existing_same_build = next(
        (v for v in existing_versions if v.get('buildVersion') == build_version),
        None,
    )

    if date_str is not None:
        if not _valid_iso_date(date_str):
            raise ValueError(f'--date must be timezone-aware ISO 8601 (e.g. 2026-12-07T22:00:00+09:00), got {date_str!r}')
        resolved_date = date_str
    elif existing_same_build and _valid_iso_date(str(existing_same_build.get('date') or '')):
        resolved_date = existing_same_build['date']
    else:
        resolved_date = datetime.now(KST).strftime('%Y-%m-%dT%H:%M:%S+09:00')

    if description is not None and notes_file is not None:
        raise ValueError('Pass at most one of --description or --notes-file')
    if notes_file is not None:
        if not notes_file.is_file():
            raise FileNotFoundError(f'Notes file not found: {notes_file}')
        resolved_desc = notes_file.read_text(encoding='utf-8').strip()
    elif description is not None:
        resolved_desc = description.strip()
    elif existing_same_build and str(existing_same_build.get('localizedDescription') or '').strip():
        resolved_desc = str(existing_same_build['localizedDescription']).strip()
    else:
        resolved_desc = (
            f'Exvius KR v{marketing_version} 업데이트 (빌드 {build_version}). '
            '기존 설치된 앱 위에 덮어쓰기 설치 시 세이브 데이터가 유지됩니다.'
        )
    if not resolved_desc:
        raise ValueError('Resolved version description cannot be empty')

    new_version = {
        'version': version,
        'buildVersion': build_version,
        'marketingVersion': marketing_version,
        'date': resolved_date,
        'localizedDescription': resolved_desc,
        'downloadURL': latest_ios['downloadURL'],
        'size': latest_ios['size'],
        'sha256': latest_ios['sha256'],
        'minOSVersion': min_os_version,
    }
    merged_versions = [new_version] + [
        v for v in existing_versions if v.get('buildVersion') != build_version
    ]
    merged_versions = merged_versions[:MAX_VERSIONS]

    app_entry = {
        'name': APP_NAME,
        'bundleIdentifier': bundle_id,
        'developerName': DEVELOPER_NAME,
        'subtitle': APP_SUBTITLE,
        'localizedDescription': APP_DESCRIPTION,
        'iconURL': ICON_URL,
        'tintColor': TINT_COLOR,
        'category': APP_CATEGORY,
        'version': version,
        'versionDate': resolved_date,
        'versionDescription': resolved_desc,
        'downloadURL': latest_ios['downloadURL'],
        'size': latest_ios['size'],
        'versions': merged_versions,
        'appPermissions': app_permissions,
    }

    news_entry = {
        'identifier': f'release-{marketing_version}-b{build_version}',
        'title': f'Exvius KR v{marketing_version} 업데이트',
        'caption': _make_news_caption(resolved_desc),
        'date': resolved_date,
        'tintColor': TINT_COLOR,
        'appID': bundle_id,
        'notify': False,
    }

    doc = {
        'name': SOURCE_NAME,
        'identifier': SOURCE_IDENTIFIER,
        'subtitle': SOURCE_SUBTITLE,
        'description': SOURCE_DESCRIPTION,
        'iconURL': ICON_URL,
        'website': WEBSITE_URL,
        'tintColor': TINT_COLOR,
        'featuredApps': [bundle_id],
        'apps': [app_entry],
        'news': [news_entry],
    }

    errors = validate_source(doc, latest_ios, ipa_info=ipa_info)
    if errors:
        raise ValueError('Generated source failed validation: ' + '; '.join(errors))

    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text(json.dumps(doc, indent=2, ensure_ascii=False) + '\n', encoding='utf-8')
    return doc


def check_source(latest_path: Path, out_path: Path, ipa_path: Path | None = None) -> list[str]:
    if not out_path.is_file():
        return [f'altstore-source.json not found: {out_path}']
    try:
        latest_ios = _load_latest_ios(latest_path)
    except Exception as e:
        return [f'Invalid latest.json: {e}']
    try:
        doc = json.loads(out_path.read_text(encoding='utf-8'))
    except Exception as e:
        return [f'Invalid JSON in {out_path}: {e}']
    ipa_info = None
    if ipa_path is not None:
        try:
            ipa_info = inspect_ipa(ipa_path)
        except Exception as e:
            return [f'Invalid IPA {ipa_path}: {e}']
    return validate_source(doc, latest_ios, ipa_info=ipa_info)


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description='Generate or validate AltStore / SideStore source JSON')
    ap.add_argument('--latest', type=Path, default=DEFAULT_LATEST, help='Path to latest.json')
    ap.add_argument('--out', type=Path, default=DEFAULT_OUT, help='Path to altstore-source.json')
    ap.add_argument('--ipa', type=Path, default=None, help='Optional IPA path for Info.plist/Mach-O inspection')
    ap.add_argument('--description', type=str, default=None, help='Release notes summary for this version')
    ap.add_argument('--notes-file', type=Path, default=None, help='UTF-8 text file with release notes summary')
    ap.add_argument('--date', type=str, default=None, help='ISO 8601 date (YYYY-MM-DDTHH:MM:SS+09:00)')
    ap.add_argument('--check', action='store_true', help='Validate --out against --latest (and --ipa) without writing')
    args = ap.parse_args(argv)

    if args.check:
        errors = check_source(args.latest, args.out, ipa_path=args.ipa)
        if errors:
            for err in errors:
                print(f'[FAIL] {err}', file=sys.stderr)
            return 1
        print(f'[OK] {args.out} matches {args.latest}' + (f' and {args.ipa}' if args.ipa else ''))
        return 0

    try:
        doc = sync_source(
            latest_path=args.latest,
            out_path=args.out,
            ipa_path=args.ipa,
            description=args.description,
            notes_file=args.notes_file,
            date_str=args.date,
        )
    except Exception as e:
        print(f'[ERROR] {e}', file=sys.stderr)
        return 1

    v0 = doc['apps'][0]['versions'][0]
    print(
        f"[SYNCED] {args.out} -> {v0['marketingVersion']} "
        f"(version={v0['version']}, build={v0['buildVersion']}, size={v0['size']})"
    )
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
