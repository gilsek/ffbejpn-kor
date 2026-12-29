#!/usr/bin/env python3
"""Release provenance gate: source build vs latest.json vs AltStore source vs git tag.

Stdlib only. Read-only against the release dir (git is only queried, never fetched/modified).
"""
from __future__ import annotations

import argparse
import copy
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
) -> list[str]:
    release_dir = Path(release_dir)
    source_build = Path(source_build) if source_build else release_dir / 'source' / 'build' / 'jp_offline_build.py'
    latest_path = Path(latest_path) if latest_path else release_dir / 'data' / 'latest.json'
    altstore_path = Path(altstore_path) if altstore_path else release_dir / 'data' / 'altstore-source.json'
    errors: list[str] = []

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


def _write_fixture(root: Path, code: int, name: str, latest: dict, alt: dict, tag: str | None,
                   tag_code: int | None = None, prefix_comment: bool = False) -> None:
    (root / 'source' / 'build').mkdir(parents=True, exist_ok=True)
    (root / 'data').mkdir(parents=True, exist_ok=True)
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


def run_self_check() -> list[str]:
    failures: list[str] = []
    cases: list[tuple[str, bool, int, dict, dict, str | None, int | None, bool]] = []

    def add(label: str, expect_pass: bool, mutate=None, tag_code: int | None = None, tag: str | None = 'v0.2.9.1', prefix_comment: bool = False):
        latest, alt = _fixture_docs()
        if mutate:
            mutate(latest, alt)
        cases.append((label, expect_pass, 268, latest, alt, tag, tag_code, prefix_comment))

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

    with tempfile.TemporaryDirectory() as tmp:
        for label, expect_pass, code, latest, alt, tag, tag_code, prefix_comment in cases:
            root = Path(tmp) / label
            try:
                _write_fixture(root, code, '0.2.9.1', copy.deepcopy(latest), copy.deepcopy(alt), tag, tag_code, prefix_comment=prefix_comment)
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
