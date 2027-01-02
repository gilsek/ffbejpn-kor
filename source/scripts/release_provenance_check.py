#!/usr/bin/env python3
"""Release provenance gate: source build vs latest.json vs AltStore source vs git tag.

Stdlib only. Read-only against the release dir (git is only queried, never fetched/modified).
"""
from __future__ import annotations

import argparse
from collections import Counter
import copy
import hashlib
import json
import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

SHA256_RE = re.compile(r'^[0-9a-f]{64}$')
MOJIBAKE_RE = re.compile(r'\ufffd|\?{4,}')
DEFAULT_RELEASE_DIR = Path(r'D:\Release\ffbejpn-kor')
GACHA_DATA_SCRIPT_RE = re.compile(
    r'<script\b(?=[^>]*\bid\s*=\s*["\']gacha-data["\'])[^>]*>(.*?)</script\s*>',
    re.S | re.I,
)


def _parse_build_versions(text: str) -> tuple[int, str] | None:
    # Tuple assignment: RELEASE_VERSION_CODE, RELEASE_VERSION_NAME = 268, '0.2.9.1'
    m = re.search(
        r"^RELEASE_VERSION_CODE\s*,\s*RELEASE_VERSION_NAME\s*=\s*(\d+)\s*,\s*['\"]([^'\"]+)['\"]",
        text, re.M,
    )
    if m:
        return int(m.group(1)), m.group(2)
    code_m = re.search(r'^RELEASE_VERSION_CODE\s*=\s*(\d+)', text, re.M)
    name_m = re.search(r"^RELEASE_VERSION_NAME\s*=\s*['\"]([^'\"]+)['\"]", text, re.M)
    if code_m and name_m:
        return int(code_m.group(1)), name_m.group(1)
    return None


def _load_build_versions(path: Path, errors: list[str], label: str) -> tuple[int, str] | None:
    if not path.is_file():
        errors.append(f'{label}: file not found: {path}')
        return None
    parsed = _parse_build_versions(path.read_text(encoding='utf-8', errors='replace'))
    if parsed is None:
        errors.append(f'{label}: RELEASE_VERSION_CODE/RELEASE_VERSION_NAME not found in {path}')
    return parsed


def _has_mojibake(text: object) -> bool:
    return isinstance(text, str) and bool(MOJIBAKE_RE.search(text))


def _scan_mojibake(obj: object, path: str, errors: list[str]) -> None:
    if isinstance(obj, str):
        if _has_mojibake(obj):
            errors.append(f'{path}: contains broken UTF-8/mojibake (U+FFFD or ????)')
    elif isinstance(obj, dict):
        for k, v in obj.items():
            _scan_mojibake(v, f'{path}.{k}', errors)
    elif isinstance(obj, list):
        for i, v in enumerate(obj):
            _scan_mojibake(v, f'{path}[{i}]', errors)


def _is_pos_int(v: object) -> bool:
    return isinstance(v, int) and not isinstance(v, bool) and v > 0


def _check_app_entry(entry: object, label: str, code: int, name: str, errors: list[str]) -> None:
    if not isinstance(entry, dict):
        errors.append(f'latest.json {label} must be an object')
        return
    if entry.get('versionCode') != code:
        errors.append(f"latest.json {label}.versionCode={entry.get('versionCode')!r} != RELEASE_VERSION_CODE {code}")
    ver_name = entry.get('versionName') or entry.get('version')
    if ver_name != name:
        errors.append(f'latest.json {label}.versionName/version={ver_name!r} != RELEASE_VERSION_NAME {name!r}')
    if not _is_pos_int(entry.get('size')):
        errors.append(f"latest.json {label}.size must be a positive int, got {entry.get('size')!r}")
    sha = entry.get('sha256')
    if not isinstance(sha, str) or not SHA256_RE.fullmatch(sha):
        errors.append(f'latest.json {label}.sha256 must be 64 lowercase hex chars, got {sha!r}')
    url = entry.get('url')
    if not isinstance(url, str) or not url.startswith('https://'):
        errors.append(f'latest.json {label}.url must be https://, got {url!r}')
    elif f'/releases/download/v{name}/' not in url:
        errors.append(f'latest.json {label}.url does not contain /releases/download/v{name}/: {url!r}')


def _check_packs(latest: dict, errors: list[str]) -> None:
    packs = latest.get('packs')
    if not isinstance(packs, list) or not packs:
        errors.append('latest.json packs must be a non-empty list')
        return
    ids: list[str] = []
    for i, pack in enumerate(packs):
        if not isinstance(pack, dict):
            errors.append(f'packs[{i}] must be an object')
            continue
        pid = pack.get('id')
        if not isinstance(pid, str) or not pid.strip():
            errors.append(f'packs[{i}].id must be a non-empty string')
        else:
            ids.append(pid)
        url = pack.get('url')
        if not isinstance(url, str) or not url.startswith('https://'):
            errors.append(f'packs[{i}].url must be https://, got {url!r}')
        if not _is_pos_int(pack.get('size')):
            errors.append(f"packs[{i}].size must be a positive int, got {pack.get('size')!r}")
        if not _is_pos_int(pack.get('unpackedSize')):
            errors.append(f"packs[{i}].unpackedSize must be a positive int, got {pack.get('unpackedSize')!r}")
        sha = pack.get('sha256')
        if not isinstance(sha, str) or not SHA256_RE.fullmatch(sha):
            errors.append(f'packs[{i}].sha256 must be 64 lowercase hex chars, got {sha!r}')
    if len(ids) != len(set(ids)):
        errors.append('latest.json packs[].id contains duplicates')
    id_set = set(ids)
    for i, pack in enumerate(packs):
        if not isinstance(pack, dict):
            continue
        overlaps = pack.get('overlaps', [])
        if overlaps is None:
            overlaps = []
        if not isinstance(overlaps, list):
            errors.append(f'packs[{i}].overlaps must be a list')
            continue
        for ov in overlaps:
            if ov not in id_set:
                errors.append(f'packs[{i}] ({pack.get("id")!r}).overlaps references unknown pack id {ov!r}')
            elif ov == pack.get('id'):
                errors.append(f'packs[{i}].overlaps contains self-reference {ov!r}')


def _format_ids(ids: list[str], limit: int = 20) -> str:
    shown = ', '.join(ids[:limit])
    if len(ids) > limit:
        shown += f', ... (+{len(ids) - limit} more)'
    return shown


def _collect_banner_ids(banners: object, label: str, errors: list[str]) -> set[str] | None:
    if not isinstance(banners, list) or not banners:
        errors.append(f'{label}: banners must be a non-empty list')
        return None
    ids: list[str] = []
    for i, banner in enumerate(banners):
        if not isinstance(banner, dict):
            errors.append(f'{label}: banners[{i}] must be an object')
            continue
        bid = banner.get('id')
        if not isinstance(bid, str) or not bid.strip():
            errors.append(f'{label}: banners[{i}].id must be a non-empty string')
        elif bid != bid.strip():
            errors.append(f'{label}: banners[{i}].id has leading/trailing whitespace: {bid!r}')
        else:
            ids.append(bid)
    counts = Counter(ids)
    dups = sorted(x for x, n in counts.items() if n > 1)
    if dups:
        errors.append(f'{label}: duplicate banner ids: {_format_ids(dups)}')
    return set(ids)


def _banner_map(banners: object) -> dict[str, dict]:
    if not isinstance(banners, list):
        return {}
    out: dict[str, dict] = {}
    for banner in banners:
        if isinstance(banner, dict) and isinstance(banner.get('id'), str):
            out[banner['id']] = banner
    return out


def _sha256_lf_bytes(data: bytes) -> str:
    return hashlib.sha256(data.replace(b'\r\n', b'\n')).hexdigest()


def _sha256_file(path: Path) -> str:
    return _sha256_lf_bytes(path.read_bytes())


def check_gacha_page(gacha_authored: Path, gacha_html: Path, gacha_banners_dir: Path) -> list[str]:
    """Verify gacha-table.html and docs/banners exactly match authored gacha banner ids."""
    gacha_authored = Path(gacha_authored)
    gacha_html = Path(gacha_html)
    gacha_banners_dir = Path(gacha_banners_dir)
    errors: list[str] = []

    authored: object = None
    authored_sha256: str | None = None
    if not gacha_authored.is_file():
        errors.append(f'gacha_authored.json not found: {gacha_authored}')
    else:
        try:
            authored_sha256 = _sha256_file(gacha_authored)
            authored = json.loads(gacha_authored.read_text(encoding='utf-8'))
        except Exception as exc:  # noqa: BLE001
            errors.append(f'gacha_authored.json parse error: {exc}')
    expected_ids: set[str] | None = None
    authored_banners: dict[str, dict] = {}
    if isinstance(authored, dict):
        expected_ids = _collect_banner_ids(authored.get('banners'), 'gacha_authored.json', errors)
        authored_banners = _banner_map(authored.get('banners'))
    elif authored is not None:
        errors.append('gacha_authored.json root must be an object')

    html_ids: set[str] | None = None
    html_banners: dict[str, dict] = {}
    if not gacha_html.is_file():
        errors.append(f'gacha-table.html not found: {gacha_html}')
    else:
        html_text = gacha_html.read_text(encoding='utf-8', errors='replace')
        m = GACHA_DATA_SCRIPT_RE.search(html_text)
        if not m:
            errors.append('gacha-table.html: <script id="gacha-data"> JSON block not found')
        else:
            payload: object = None
            try:
                payload = json.loads(m.group(1))
            except Exception as exc:  # noqa: BLE001
                errors.append(f'gacha-table.html: gacha-data JSON parse error: {exc}')
            if isinstance(payload, dict):
                banners = payload.get('banners')
                html_ids = _collect_banner_ids(banners, 'gacha-table.html', errors)
                html_banners = _banner_map(banners)
                if 'banner_count' in payload:
                    bc = payload.get('banner_count')
                    if isinstance(bc, bool) or not isinstance(bc, int) or (
                        isinstance(banners, list) and bc != len(banners)
                    ) or not isinstance(banners, list):
                        errors.append(
                            f'gacha-table.html: banner_count={bc!r} '
                            f'!= len(banners) {len(banners) if isinstance(banners, list) else "n/a"}'
                        )
                elif isinstance(banners, list):
                    errors.append(
                        f"gacha-table.html: banner_count={payload.get('banner_count')!r} "
                        f'!= len(banners) {len(banners)}'
                    )
                if authored_sha256 is not None:
                    if 'authored_sha256' not in payload:
                        errors.append('gacha-table.html: missing authored_sha256 in gacha-data payload')
                    else:
                        declared = payload.get('authored_sha256')
                        if not isinstance(declared, str) or declared != authored_sha256:
                            errors.append(
                                'gacha-table.html: authored_sha256=' + repr(declared)
                                + f' != sha256(gacha_authored.json) {authored_sha256}'
                            )
            elif payload is not None:
                errors.append('gacha-table.html: gacha-data root must be an object')

    if expected_ids is not None and html_ids is not None and expected_ids != html_ids:
        missing = sorted(expected_ids - html_ids)
        stale = sorted(html_ids - expected_ids)
        if missing:
            errors.append(f'gacha-table.html: missing {len(missing)} authored banner id(s): {_format_ids(missing)}')
        if stale:
            errors.append(f'gacha-table.html: stale {len(stale)} banner id(s) not in authored: {_format_ids(stale)}')

    for bid in sorted(set(authored_banners) & set(html_banners)):
        ab = authored_banners[bid]
        hb = html_banners[bid]
        if 'name' in ab and 'name' in hb and ab.get('name') != hb.get('name'):
            errors.append(
                f'gacha-table.html: banner {bid} name={hb.get("name")!r} '
                f'!= authored name={ab.get("name")!r}'
            )

    if html_ids is not None:
        for bid in sorted(html_banners):
            pid = html_banners[bid].get('parent_id')
            if pid is not None:
                if pid not in html_ids:
                    errors.append(
                        f'gacha-table.html: banner {bid} parent_id={pid!r} references unknown banner id'
                    )
                elif pid == bid:
                    errors.append(f'gacha-table.html: banner {bid} parent_id self-reference')
                elif html_banners[pid].get('tier', 1) != 1:
                    errors.append(
                        f'gacha-table.html: banner {bid} parent_id={pid!r} references non-tier1 banner'
                    )

    if not gacha_banners_dir.is_dir():
        errors.append(f'gacha banners dir not found: {gacha_banners_dir}')
    else:
        webp_ids: set[str] = set()
        for p in sorted(gacha_banners_dir.glob('*.webp')):
            if p.stat().st_size == 0:
                errors.append(f'gacha banner webp is empty (0 bytes): {p.name}')
            webp_ids.add(p.stem)
        if expected_ids is not None and expected_ids != webp_ids:
            missing = sorted(expected_ids - webp_ids)
            stale = sorted(webp_ids - expected_ids)
            if missing:
                errors.append(f'gacha banners dir: missing {len(missing)} .webp file(s): {_format_ids(missing)}')
            if stale:
                errors.append(f'gacha banners dir: stale .webp file(s) not in authored: {_format_ids(stale)}')

    skills_js = gacha_html.parent / 'gacha-skills.js'
    if not skills_js.is_file():
        errors.append(f'gacha-skills.js not found: {skills_js}')
    elif skills_js.stat().st_size == 0:
        errors.append(f'gacha-skills.js is empty (0 bytes): {skills_js}')
    else:
        try:
            skills_text = skills_js.read_text(encoding='utf-8', errors='replace')
        except Exception as exc:  # noqa: BLE001
            errors.append(f'gacha-skills.js read error: {exc}')
        else:
            stripped = skills_text.strip()
            if not stripped:
                errors.append(f'gacha-skills.js is empty (whitespace only): {skills_js}')
            elif not stripped.startswith('window.GACHA_SKILLS='):
                errors.append(
                    f'gacha-skills.js does not start with window.GACHA_SKILLS=: {skills_js}'
                )

    return errors


def _run_git(release_dir: Path, *args: str) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        ['git', '-C', str(release_dir), *args],
        capture_output=True, text=True, encoding='utf-8', errors='replace', timeout=60,
    )


def check_provenance(
    release_dir: Path,
    source_build: Path | None = None,
    latest_path: Path | None = None,
    altstore_path: Path | None = None,
    tag: str | None = None,
    gacha_authored: Path | None = None,
    gacha_html: Path | None = None,
    gacha_banners_dir: Path | None = None,
    skip_gacha: bool = False,
) -> list[str]:
    release_dir = Path(release_dir)
    source_build = Path(source_build) if source_build else release_dir / 'source' / 'build' / 'jp_offline_build.py'
    latest_path = Path(latest_path) if latest_path else release_dir / 'data' / 'latest.json'
    altstore_path = Path(altstore_path) if altstore_path else release_dir / 'data' / 'altstore-source.json'
    errors: list[str] = []

    gacha_authored = (
        Path(gacha_authored) if gacha_authored
        else release_dir / 'source' / 'build' / 'engine_overlay' / 'gacha_authored.json'
    )
    if not skip_gacha:
        gacha_html = Path(gacha_html) if gacha_html else release_dir / 'docs' / 'gacha-table.html'
        gacha_banners_dir = (
            Path(gacha_banners_dir) if gacha_banners_dir else release_dir / 'docs' / 'banners'
        )
        errors.extend(check_gacha_page(Path(gacha_authored), gacha_html, gacha_banners_dir))

    parsed = _load_build_versions(source_build, errors, 'source/build/jp_offline_build.py')
    if parsed is None:
        return errors
    code, name = parsed

    latest: dict | None = None
    if not latest_path.is_file():
        errors.append(f'latest.json not found: {latest_path}')
    else:
        try:
            latest = json.loads(latest_path.read_text(encoding='utf-8'))
        except Exception as exc:  # noqa: BLE001
            errors.append(f'latest.json parse error: {exc}')
    if not isinstance(latest, dict):
        if latest is not None:
            errors.append('latest.json root must be an object')
        return errors

    _scan_mojibake(latest, 'latest.json', errors)
    _check_app_entry(latest.get('app'), 'app', code, name, errors)
    _check_app_entry(latest.get('iosApp'), 'iosApp', code, name, errors)
    _check_packs(latest, errors)

    ios = latest.get('iosApp') if isinstance(latest.get('iosApp'), dict) else {}
    ios_name = str(ios.get('versionName') or ios.get('version') or '')
    ios_code = ios.get('versionCode')

    alt: dict | None = None
    if not altstore_path.is_file():
        errors.append(f'altstore-source.json not found: {altstore_path}')
    else:
        try:
            alt = json.loads(altstore_path.read_text(encoding='utf-8'))
        except Exception as exc:  # noqa: BLE001
            errors.append(f'altstore-source.json parse error: {exc}')

    if isinstance(alt, dict):
        for k in ('name', 'subtitle', 'description'):
            if _has_mojibake(alt.get(k)):
                errors.append(f'altstore-source.json top-level {k!r} contains broken UTF-8/mojibake (U+FFFD or ????)')
        apps = alt.get('apps')
        if not isinstance(apps, list) or not apps or not isinstance(apps[0], dict):
            errors.append('altstore-source.json apps must be a non-empty list')
        else:
            app0 = apps[0]
            versions = app0.get('versions')
            if not isinstance(versions, list) or not versions or not isinstance(versions[0], dict):
                errors.append('altstore-source.json apps[0].versions must be a non-empty list')
            else:
                expected = {
                    'buildVersion': str(ios_code) if ios_code is not None else None,
                    'marketingVersion': ios_name,
                    'version': ios_name.split('-')[0] if ios_name else None,
                    'downloadURL': ios.get('url'),
                    'size': ios.get('size'),
                    'sha256': ios.get('sha256'),
                }
                v0 = versions[0]
                for field, exp in expected.items():
                    if v0.get(field) != exp:
                        errors.append(f'altstore apps[0].versions[0].{field}={v0.get(field)!r} != latest.json iosApp {exp!r}')
                legacy = {
                    'version': v0.get('version'),
                    'versionDate': v0.get('date'),
                    'versionDescription': v0.get('localizedDescription'),
                    'downloadURL': v0.get('downloadURL'),
                    'size': v0.get('size'),
                }
                for lk, exp in legacy.items():
                    if app0.get(lk) != exp:
                        errors.append(f'altstore apps[0].{lk}={app0.get(lk)!r} != versions[0] ({exp!r})')
                for i, ver in enumerate(versions):
                    if isinstance(ver, dict) and _has_mojibake(ver.get('localizedDescription')):
                        errors.append(f'altstore versions[{i}].localizedDescription contains broken UTF-8/mojibake (U+FFFD or ????)')
            for mk in ('name', 'subtitle', 'localizedDescription', 'developerName'):
                if _has_mojibake(app0.get(mk)):
                    errors.append(f'altstore apps[0].{mk} contains broken UTF-8/mojibake (U+FFFD or ????)')
            if _has_mojibake(app0.get('versionDescription')):
                errors.append('altstore apps[0].versionDescription contains broken UTF-8/mojibake (U+FFFD or ????)')
        news = alt.get('news')
        if isinstance(news, list):
            for i, item in enumerate(news):
                if isinstance(item, dict):
                    for nk in ('title', 'caption'):
                        if _has_mojibake(item.get(nk)):
                            errors.append(f'altstore news[{i}].{nk} contains broken UTF-8/mojibake (U+FFFD or ????)')
    elif alt is not None:
        errors.append('altstore-source.json root must be an object')

    if tag:
        if tag != f'v{name}' or tag.startswith('-') or any(c.isspace() for c in tag) or '..' in tag:
            errors.append(f'tag {tag!r} does not match v{name}')
        vr = _run_git(release_dir, 'rev-parse', '--verify', f'refs/tags/{tag}^{{commit}}')
        if vr.returncode != 0:
            errors.append(
                f'git tag {tag!r} not found locally in {release_dir}; '
                f'run `git -C {release_dir} fetch --tags` first (read-only check, fetch is manual)'
            )
        else:
            commit_sha = vr.stdout.strip()
            show = _run_git(release_dir, 'show', f'{commit_sha}:source/build/jp_offline_build.py')
            if show.returncode != 0:
                errors.append(f'git show {commit_sha}:source/build/jp_offline_build.py failed: {(show.stderr or "").strip()[:200]}')
            else:
                tag_parsed = _parse_build_versions(show.stdout)
                if tag_parsed is None:
                    errors.append(f'tag {tag}: RELEASE_VERSION_CODE/RELEASE_VERSION_NAME not found in source/build/jp_offline_build.py')
                elif tag_parsed != (code, name):
                    errors.append(
                        f'tag {tag} provenance mismatch: tag has (code={tag_parsed[0]}, name={tag_parsed[1]!r}) '
                        f'!= current source (code={code}, name={name!r})'
                    )
            if not skip_gacha and gacha_authored.is_file():
                tag_gacha = _run_git(
                    release_dir, 'show',
                    f'{commit_sha}:source/build/engine_overlay/gacha_authored.json',
                )
                if tag_gacha.returncode != 0:
                    errors.append(
                        f'git show {commit_sha}:source/build/engine_overlay/gacha_authored.json failed: '
                        f'{(tag_gacha.stderr or "").strip()[:200]}'
                    )
                else:
                    tag_sha = _sha256_lf_bytes(tag_gacha.stdout.encode('utf-8'))
                    cur_sha = _sha256_file(gacha_authored)
                    if tag_sha != cur_sha:
                        errors.append(
                            f'tag {tag} gacha_authored.json mismatch: tag sha256={tag_sha} '
                            f'!= current {cur_sha}'
                        )
        for label in ('app', 'iosApp'):
            entry = latest.get(label) if isinstance(latest.get(label), dict) else {}
            url = str(entry.get('url') or '')
            if f'/releases/download/{tag}/' not in url:
                errors.append(f'latest.json {label}.url does not point to /releases/download/{tag}/: {url!r}')

    return errors


# ---------------- self-check ----------------

def _git_ok(cwd: Path, *args: str) -> None:
    r = subprocess.run(['git', '-C', str(cwd), *args], capture_output=True, text=True,
                       encoding='utf-8', errors='replace', timeout=60)
    if r.returncode != 0:
        raise RuntimeError(f'git {" ".join(args)} failed: {r.stderr}')


def _fixture_docs(code: int = 268, name: str = '0.2.9.1') -> tuple[dict, dict]:
    sha_a = 'a' * 64
    sha_i = 'b' * 64
    sha_p1 = 'c' * 64
    sha_p2 = 'd' * 64
    base_url = f'https://github.com/gilsek/ffbejpn-kor/releases/download/v{name}'
    latest = {
        'app': {'version': name, 'versionName': name, 'versionCode': code,
                'url': f'{base_url}/ExviusKR-v{name}.apk', 'size': 1000, 'sha256': sha_a},
        'iosApp': {'version': name, 'versionName': name, 'versionCode': code,
                   'url': f'{base_url}/ExviusKR-v{name}.ipa', 'size': 2000, 'sha256': sha_i},
        'packs': [
            {'id': 'pack-a', 'url': 'https://example.com/pack-a.zip', 'size': 10,
             'unpackedSize': 20, 'sha256': sha_p1, 'overlaps': ['pack-b']},
            {'id': 'pack-b', 'url': 'https://example.com/pack-b.zip', 'size': 10,
             'unpackedSize': 20, 'sha256': sha_p2, 'overlaps': []},
        ],
    }
    desc = '정상 한글 설명입니다.'
    alt = {
        'name': 'Exvius KR', 'subtitle': '오프라인 한국어판', 'description': '정상 설명',
        'apps': [{
            'name': 'Exvius KR', 'version': name.split('-')[0], 'versionDate': '2026-01-01T00:00:00+09:00',
            'versionDescription': desc, 'downloadURL': f'{base_url}/ExviusKR-v{name}.ipa', 'size': 2000,
            'versions': [{
                'version': name.split('-')[0], 'buildVersion': str(code), 'marketingVersion': name,
                'localizedDescription': desc, 'downloadURL': f'{base_url}/ExviusKR-v{name}.ipa',
                'size': 2000, 'sha256': sha_i, 'date': '2026-01-01T00:00:00+09:00',
            }],
        }],
        'news': [{'title': '업데이트', 'caption': '정상 캡션'}],
    }
    return latest, alt


def _fixture_banner(bid: str) -> dict:
    return {'id': bid, 'name': f'배너 {bid}'}


def _gacha_html(ids: list[str], banner_count: object = None,
                script_attrs: str = 'id="gacha-data" type="application/json"',
                authored_sha256: str | None = None,
                banners: list | None = None) -> str:
    payload = {
        'banner_count': len(ids) if banner_count is None else banner_count,
        'banners': banners if banners is not None else [_fixture_banner(bid) for bid in ids],
    }
    if authored_sha256 is not None:
        payload['authored_sha256'] = authored_sha256
    return (
        '<!doctype html><html><body><table id="gacha-table"></table>'
        f'<script {script_attrs}>{json.dumps(payload, ensure_ascii=False)}</script>'
        '</body></html>\n'
    )


def _write_gacha_fixture(root: Path, ids: list[str] | None = None) -> None:
    ids = list(ids if ids is not None else ['99100001', '99100002'])
    overlay = root / 'source' / 'build' / 'engine_overlay'
    overlay.mkdir(parents=True, exist_ok=True)
    authored_path = overlay / 'gacha_authored.json'
    authored_path.write_text(
        json.dumps({'banners': [_fixture_banner(bid) for bid in ids]}, ensure_ascii=False), encoding='utf-8',
    )
    docs = root / 'docs'
    banners = docs / 'banners'
    banners.mkdir(parents=True, exist_ok=True)
    (docs / 'gacha-table.html').write_text(
        _gacha_html(ids, authored_sha256=_sha256_file(authored_path)), encoding='utf-8',
    )
    (docs / 'gacha-skills.js').write_text('window.GACHA_SKILLS={};\n', encoding='utf-8')
    for bid in ids:
        (banners / f'{bid}.webp').write_bytes(b'RIFF-fixture-webp')


def _write_fixture(root: Path, code: int, name: str, latest: dict, alt: dict, tag: str | None,
                   tag_code: int | None = None, prefix_comment: bool = False,
                   gacha_mutate=None, post_tag_mutate=None) -> None:
    (root / 'source' / 'build').mkdir(parents=True, exist_ok=True)
    (root / 'data').mkdir(parents=True, exist_ok=True)
    _write_gacha_fixture(root)
    if gacha_mutate:
        gacha_mutate(root)
    build = root / 'source' / 'build' / 'jp_offline_build.py'

    def write_build(c: int) -> None:
        prefix = "# RELEASE_VERSION_CODE, RELEASE_VERSION_NAME = 1, '0.0.1'\n" if prefix_comment else ''
        build.write_text(prefix + f"RELEASE_VERSION_CODE, RELEASE_VERSION_NAME = {c}, '{name}'\n", encoding='utf-8')

    _git_ok(root, 'init', '-q')
    _git_ok(root, 'config', 'user.email', 'selfcheck@example.com')
    _git_ok(root, 'config', 'user.name', 'self-check')
    if tag and tag_code is not None and tag_code != code:
        write_build(tag_code)
        _git_ok(root, 'add', '-A')
        _git_ok(root, 'commit', '-q', '-m', 'old')
        _git_ok(root, 'tag', tag)
    write_build(code)
    (root / 'data' / 'latest.json').write_text(json.dumps(latest, ensure_ascii=False), encoding='utf-8')
    (root / 'data' / 'altstore-source.json').write_text(json.dumps(alt, ensure_ascii=False), encoding='utf-8')
    _git_ok(root, 'add', '-A')
    _git_ok(root, 'commit', '-q', '-m', 'release')
    if tag and (tag_code is None or tag_code == code):
        _git_ok(root, 'tag', tag)
    if post_tag_mutate:
        post_tag_mutate(root)


def run_self_check() -> list[str]:
    failures: list[str] = []
    cases: list[tuple] = []

    def add(label: str, expect_pass: bool, mutate=None, tag_code: int | None = None, tag: str | None = 'v0.2.9.1', prefix_comment: bool = False, gacha_mutate=None, post_tag_mutate=None):
        latest, alt = _fixture_docs()
        if mutate:
            mutate(latest, alt)
        cases.append((label, expect_pass, 268, latest, alt, tag, tag_code, prefix_comment, gacha_mutate, post_tag_mutate))

    add('normal-matching-tag', True)
    add('source-version-mismatch', False,
        lambda l, a: l['iosApp'].update(versionCode=999, versionName='0.0.0'))
    add('altstore-size-mismatch', False,
        lambda l, a: a['apps'][0]['versions'][0].update(size=9999))
    add('altstore-url-mismatch', False,
        lambda l, a: a['apps'][0]['versions'][0].update(downloadURL='https://example.com/wrong.ipa'))
    add('altstore-version-mismatch', False,
        lambda l, a: a['apps'][0]['versions'][0].update(marketingVersion='1.0.0'))
    add('mojibake-ufffd', False,
        lambda l, a: a['apps'][0]['versions'][0].update(localizedDescription='깨짐\ufffd텍스트'))
    add('mojibake-questionmarks', False,
        lambda l, a: l.update() or a['news'][0].update(title='????'))
    add('packs-overlap-unknown', False,
        lambda l, a: l['packs'][0].update(overlaps=['no-such-pack']))
    add('packs-overlap-self', False,
        lambda l, a: l['packs'][0].update(overlaps=['pack-a']))
    add('tag-old-commit-267vs268', False, tag_code=267)
    add('commented-tuple-header-not-parsed', True, prefix_comment=True)
    def _url_prefix(l, a):
        for e in (l['app'], l['iosApp']):
            e['url'] = e['url'].replace('/releases/download/v0.2.9.1/', '/releases/download/v0.2.9.10/')
        a['apps'][0]['downloadURL'] = l['iosApp']['url']
        a['apps'][0]['versions'][0]['downloadURL'] = l['iosApp']['url']
    add('url-version-prefix-mismatch', False, _url_prefix)
    add('mojibake-apps0-localizedDescription', False,
        lambda l, a: a['apps'][0].update(localizedDescription='broken\ufffdtext'))

    def _gacha_html_rewrite(root: Path, *, ids=None, count=None, attrs=None,
                            banners=None, authored_sha256='auto'):
        docs = root / 'docs'
        cur_ids = ids if ids is not None else ['99100001', '99100002']
        if authored_sha256 == 'auto':
            authored_path = root / 'source' / 'build' / 'engine_overlay' / 'gacha_authored.json'
            authored_sha256 = _sha256_file(authored_path) if authored_path.is_file() else None
        (docs / 'gacha-table.html').write_text(
            _gacha_html(cur_ids, banner_count=count,
                        script_attrs=attrs or 'id="gacha-data" type="application/json"',
                        authored_sha256=authored_sha256, banners=banners),
            encoding='utf-8',
        )

    def _gacha_consistent_rewrite(root: Path, *, name: str | None = None, parent_id=None):
        overlay = root / 'source' / 'build' / 'engine_overlay'
        authored_path = overlay / 'gacha_authored.json'
        authored = json.loads(authored_path.read_text(encoding='utf-8'))
        for b in authored['banners']:
            if name is not None:
                b['name'] = name
        if parent_id is not None:
            authored['banners'][0]['parent_id'] = parent_id
        authored_path.write_text(json.dumps(authored, ensure_ascii=False), encoding='utf-8')
        html_banners = copy.deepcopy(authored['banners'])
        _gacha_html_rewrite(root, ids=[b['id'] for b in authored['banners']], banners=html_banners)

    def _skills_write(root: Path, text: str):
        (root / 'docs' / 'gacha-skills.js').write_text(text, encoding='utf-8')

    add('gacha-normal-match', True)
    add('gacha-script-attrs-reordered', True,
        gacha_mutate=lambda r: _gacha_html_rewrite(
            r, attrs='type="application/json" data-x="1" id="gacha-data"'))
    add('gacha-html-missing-banner', False,
        gacha_mutate=lambda r: _gacha_html_rewrite(r, ids=['99100001'], count=1))
    add('gacha-html-stale-banner', False,
        gacha_mutate=lambda r: _gacha_html_rewrite(r, ids=['99100001', '99100002', '99210014'], count=3))
    add('gacha-html-banner-count-mismatch', False,
        gacha_mutate=lambda r: _gacha_html_rewrite(r, ids=['99100001', '99100002'], count=1))
    add('gacha-html-missing-script-block', False,
        gacha_mutate=lambda r: (r / 'docs' / 'gacha-table.html').write_text('<html></html>', encoding='utf-8'))
    add('gacha-html-missing-file', False,
        gacha_mutate=lambda r: (r / 'docs' / 'gacha-table.html').unlink())
    add('gacha-webp-missing', False,
        gacha_mutate=lambda r: (r / 'docs' / 'banners' / '99100002.webp').unlink())
    add('gacha-webp-stale', False,
        gacha_mutate=lambda r: (r / 'docs' / 'banners' / '99210014.webp').write_bytes(b'RIFF-stale'))
    add('gacha-webp-zero-bytes', False,
        gacha_mutate=lambda r: (r / 'docs' / 'banners' / '99100001.webp').write_bytes(b''))
    add('gacha-skills-js-missing', False,
        gacha_mutate=lambda r: (r / 'docs' / 'gacha-skills.js').unlink())
    add('gacha-skills-js-empty', False,
        gacha_mutate=lambda r: (r / 'docs' / 'gacha-skills.js').write_bytes(b''))
    add('gacha-authored-duplicate-id', False,
        gacha_mutate=lambda r: (r / 'source' / 'build' / 'engine_overlay' / 'gacha_authored.json').write_text(
            json.dumps({'banners': [{'id': '99100001'}, {'id': '99100001'}]}), encoding='utf-8'))
    add('gacha-authored-sha256-mismatch', False,
        gacha_mutate=lambda r: _gacha_html_rewrite(r, authored_sha256='0' * 64))
    add('gacha-authored-sha256-missing', False,
        gacha_mutate=lambda r: _gacha_html_rewrite(r, authored_sha256=None))
    add('gacha-skills-js-whitespace-only', False,
        gacha_mutate=lambda r: _skills_write(r, '  \n\t\n'))
    add('gacha-skills-js-missing-prefix', False,
        gacha_mutate=lambda r: _skills_write(r, '// no global assignment\nconst x = {};\n'))
    add('gacha-banner-count-bool-true', False,
        gacha_mutate=lambda r: _gacha_html_rewrite(r, count=True))
    add('gacha-parent-id-unknown', False,
        gacha_mutate=lambda r: _gacha_consistent_rewrite(r, parent_id='99999999'))
    add('gacha-parent-id-self', False,
        gacha_mutate=lambda r: _gacha_consistent_rewrite(r, parent_id='99100001'))
    add('gacha-parent-id-non-tier1', False,
        gacha_mutate=lambda r: _gacha_html_rewrite(r, banners=[
            {'id': '99100001', 'name': '배너 99100001', 'tier': 2},
            {'id': '99100002', 'name': '배너 99100002', 'parent_id': '99100001'},
        ]))
    add('gacha-parent-id-valid', True,
        gacha_mutate=lambda r: _gacha_consistent_rewrite(r, parent_id='99100002'))
    add('gacha-html-name-mismatch', False,
        gacha_mutate=lambda r: _gacha_html_rewrite(
            r, banners=[{'id': '99100001', 'name': '다른 이름'}, {'id': '99100002', 'name': '배너 99100002'}]))
    add('gacha-banner-id-whitespace', False,
        gacha_mutate=lambda r: _gacha_html_rewrite(
            r, ids=[' 99100001', '99100002'],
            banners=[{'id': ' 99100001', 'name': '배너 99100001'}, {'id': '99100002', 'name': '배너 99100002'}]))
    add('gacha-tag-commit-mismatch', False,
        post_tag_mutate=lambda r: _gacha_consistent_rewrite(r, name='태그 이후 변경'))

    with tempfile.TemporaryDirectory() as tmp:
        for label, expect_pass, code, latest, alt, tag, tag_code, prefix_comment, gacha_mutate, post_tag_mutate in cases:
            root = Path(tmp) / label
            try:
                _write_fixture(root, code, '0.2.9.1', copy.deepcopy(latest), copy.deepcopy(alt), tag, tag_code,
                               prefix_comment=prefix_comment, gacha_mutate=gacha_mutate,
                               post_tag_mutate=post_tag_mutate)
                errs = check_provenance(root, tag=tag)
            except Exception as exc:  # noqa: BLE001
                failures.append(f'{label}: exception {exc}')
                continue
            ok = (errs == []) if expect_pass else (errs != [])
            print(f"[{'OK' if ok else 'FAIL'}] self-check {label}: errors={errs if not ok or errs else '[]'}")
            if not ok:
                failures.append(f'{label}: expected_pass={expect_pass} but errors={errs}')
    return failures


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description='Release provenance check (read-only)')
    parser.add_argument('--release-dir', default=str(DEFAULT_RELEASE_DIR))
    parser.add_argument('--source-build', default=None)
    parser.add_argument('--latest', default=None)
    parser.add_argument('--altstore', default=None)
    parser.add_argument('--tag', default=None)
    parser.add_argument('--gacha-authored', default=None)
    parser.add_argument('--gacha-html', default=None)
    parser.add_argument('--gacha-banners-dir', default=None)
    parser.add_argument('--skip-gacha', action='store_true')
    parser.add_argument('--self-check', action='store_true')
    args = parser.parse_args(argv)

    if args.self_check:
        failures = run_self_check()
        if failures:
            print('[FAIL] release_provenance_check self-check failed:')
            for f in failures:
                print(f'  - {f}')
            return 1
        print('[OK] release_provenance_check self-check passed')
        return 0

    errors = check_provenance(
        Path(args.release_dir),
        source_build=Path(args.source_build) if args.source_build else None,
        latest_path=Path(args.latest) if args.latest else None,
        altstore_path=Path(args.altstore) if args.altstore else None,
        tag=args.tag,
        gacha_authored=Path(args.gacha_authored) if args.gacha_authored else None,
        gacha_html=Path(args.gacha_html) if args.gacha_html else None,
        gacha_banners_dir=Path(args.gacha_banners_dir) if args.gacha_banners_dir else None,
        skip_gacha=args.skip_gacha,
    )
    if errors:
        print('[FAIL] release provenance check failed:')
        for e in errors:
            print(f'  - {e}')
        return 1
    print('[OK] release provenance check passed')
    return 0


if __name__ == '__main__':
    sys.exit(main())
