"""Tests for scripts/sync_altstore_source.py."""
from __future__ import annotations

import hashlib
import json
from pathlib import Path
import plistlib
import struct
import sys
import zipfile

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'scripts'))
import sync_altstore_source as mod  # noqa: E402


def _build_synthetic_macho_with_entitlements(entitlements: dict) -> bytes:
    ent_plist = plistlib.dumps(entitlements, fmt=plistlib.FMT_XML)
    ent_blob = struct.pack('>II', mod.CSMAGIC_EMBEDDED_ENTITLEMENTS, 8 + len(ent_plist)) + ent_plist
    # SuperBlob: magic (4), total_len (4), count=1 (4), index(type=5, off=20) (8)
    super_hdr_len = 12 + 8
    super_blob = (
        struct.pack('>IIII', mod.CSMAGIC_EMBEDDED_SIGNATURE, super_hdr_len + len(ent_blob), 1, 5)
        + struct.pack('>I', super_hdr_len)
        + ent_blob
    )
    # Thin 64-bit LE Mach-O header (32 bytes) + LC_CODE_SIGNATURE (16 bytes)
    dataoff = 64
    hdr = struct.pack('<IIIIIIII', 0xFEEDFACF, 0x0100000C, 0, 2, 1, 16, 0, 0)
    cmd = struct.pack('<IIII', mod.LC_CODE_SIGNATURE, 16, dataoff, len(super_blob))
    pad = b'\x00' * (dataoff - len(hdr) - len(cmd))
    return hdr + cmd + pad + super_blob


def _write_synthetic_ipa(
    path: Path,
    *,
    bundle_id: str = 'com.exvius.jpkorean.app',
    short_version: str = '0.2.1',
    build_version: str = '240',
    marketing_version: str = '0.2.1-hotfix5',
    min_os: str = '12.0',
    entitlements: dict | None = None,
    fat: bool = False,
) -> tuple[int, str]:
    info = {
        'CFBundleIdentifier': bundle_id,
        'CFBundleShortVersionString': short_version,
        'CFBundleVersion': build_version,
        'ExvAppVersion': marketing_version,
        'MinimumOSVersion': min_os,
        'CFBundleExecutable': 'FF EXVIUS',
        'NSLocationWhenInUseUsageDescription': 'Location reason',
        'NSUserTrackingUsageDescription': 'Tracking reason',
    }
    macho = _build_synthetic_macho_with_entitlements(
        entitlements
        if entitlements is not None
        else {
            'application-identifier': 'TEAM123.com.exvius.jpkorean.app',
            'team-identifier': 'TEAM123',
            'com.apple.developer.team-identifier': 'TEAM123',
            'get-task-allow': False,
        }
    )
    if fat:
        fat_off = 32
        fat_hdr = struct.pack('>II', 0xCAFEBABE, 1) + struct.pack('>IIIII', 0x0100000C, 0, fat_off, len(macho), 14)
        macho = fat_hdr + (b'\x00' * (fat_off - len(fat_hdr))) + macho

    with zipfile.ZipFile(path, 'w', compression=zipfile.ZIP_DEFLATED) as zf:
        zf.writestr('Payload/FF EXVIUS.app/Info.plist', plistlib.dumps(info))
        zf.writestr('Payload/FF EXVIUS.app/FF EXVIUS', macho)

    raw = path.read_bytes()
    return len(raw), hashlib.sha256(raw).hexdigest().lower()


def _write_latest(path: Path, *, version_name: str, version_code: int, size: int, sha256: str, url: str | None = None) -> None:
    payload = {
        'iosApp': {
            'version': version_name,
            'versionName': version_name,
            'versionCode': version_code,
            'url': url or f'https://github.com/gilsek/ffbejpn-kor/releases/download/v{version_name}/ExviusKR-v{version_name}.ipa',
            'size': size,
            'sha256': sha256,
        }
    }
    path.write_text(json.dumps(payload, indent=2), encoding='utf-8')


def test_macho_entitlements_filtering_and_fat_binary(tmp_path: Path):
    ipa = tmp_path / 'sample.ipa'
    _write_synthetic_ipa(
        ipa,
        entitlements={
            'application-identifier': 'ABC.com.exvius.jpkorean.app',
            'team-identifier': 'ABC',
            'com.apple.developer.team-identifier': 'ABC',
            'get-task-allow': False,
            'com.apple.developer.icloud-services': ['CloudKit'],
            'aps-environment': 'production',
        },
        fat=True,
    )
    info = mod.inspect_ipa(ipa)
    assert info['appPermissions']['entitlements'] == [
        'aps-environment',
        'com.apple.developer.icloud-services',
    ]
    assert info['appPermissions']['privacy'] == {
        'NSLocationWhenInUseUsageDescription': 'Location reason',
        'NSUserTrackingUsageDescription': 'Tracking reason',
    }


def test_sync_prepend_cap_same_build_and_no_ipa_mode(tmp_path: Path):
    latest = tmp_path / 'latest.json'
    out = tmp_path / 'altstore-source.json'

    # Generate 6 sequential builds (235..240) and verify cap at 5 with newest at index 0.
    for code in range(235, 241):
        ipa = tmp_path / f'app_{code}.ipa'
        vname = f'0.2.{code - 234}'
        sz, digest = _write_synthetic_ipa(ipa, short_version=vname, build_version=str(code), marketing_version=vname)
        _write_latest(latest, version_name=vname, version_code=code, size=sz, sha256=digest)
        rc = mod.main([
            '--latest', str(latest),
            '--out', str(out),
            '--ipa', str(ipa),
            '--description', f'notes {code}',
            '--date', f'2026-12-07T10:0{code - 235}:00+09:00',
        ])
        assert rc == 0

    doc = json.loads(out.read_text(encoding='utf-8'))
    assert 'marketplaceID' not in doc
    assert 'version' not in doc
    versions = doc['apps'][0]['versions']
    assert len(versions) == 5
    assert [v['buildVersion'] for v in versions] == ['240', '239', '238', '237', '236']
    assert doc['apps'][0]['version'] == versions[0]['version']
    assert doc['apps'][0]['versionDate'] == versions[0]['date']
    assert doc['apps'][0]['versionDescription'] == versions[0]['localizedDescription']
    assert doc['apps'][0]['downloadURL'] == versions[0]['downloadURL']
    assert doc['apps'][0]['size'] == versions[0]['size']
    assert doc['news'][0]['notify'] is False

    # Same build without --ipa and without --date preserves date and appPermissions.
    notes = tmp_path / 'notes.txt'
    notes.write_text('updated notes 240', encoding='utf-8')
    rc = mod.main([
        '--latest', str(latest),
        '--out', str(out),
        '--notes-file', str(notes),
    ])
    assert rc == 0
    doc2 = json.loads(out.read_text(encoding='utf-8'))
    assert doc2['apps'][0]['versions'][0]['date'] == '2026-12-07T10:05:00+09:00'
    assert doc2['apps'][0]['versions'][0]['localizedDescription'] == 'updated notes 240'
    assert doc2['apps'][0]['appPermissions'] == doc['apps'][0]['appPermissions']
    assert [v['buildVersion'] for v in doc2['apps'][0]['versions']] == ['240', '239', '238', '237', '236']


def test_check_rejects_forbidden_keys_and_mismatches(tmp_path: Path, capsys: pytest.CaptureFixture[str]):
    ipa = tmp_path / 'app.ipa'
    latest = tmp_path / 'latest.json'
    out = tmp_path / 'altstore-source.json'
    sz, digest = _write_synthetic_ipa(ipa)
    _write_latest(latest, version_name='0.2.1-hotfix5', version_code=240, size=sz, sha256=digest)

    assert mod.main([
        '--latest', str(latest),
        '--out', str(out),
        '--ipa', str(ipa),
        '--description', 'hotfix5 notes',
    ]) == 0
    assert mod.main(['--latest', str(latest), '--out', str(out), '--ipa', str(ipa), '--check']) == 0

    # 1) Inject marketplaceID -> must fail
    bad = json.loads(out.read_text(encoding='utf-8'))
    bad['apps'][0]['marketplaceID'] = 'evil'
    out.write_text(json.dumps(bad), encoding='utf-8')
    assert mod.main(['--latest', str(latest), '--out', str(out), '--check']) == 1
    assert 'marketplaceID' in capsys.readouterr().err

    # 2) Inject top-level version=2 -> must fail
    bad = json.loads(out.read_text(encoding='utf-8'))
    bad['apps'][0].pop('marketplaceID')
    bad['version'] = 2
    out.write_text(json.dumps(bad), encoding='utf-8')
    assert mod.main(['--latest', str(latest), '--out', str(out), '--check']) == 1
    assert 'Top-level "version"' in capsys.readouterr().err

    # 3) Mismatch latest.json sha256 -> must fail
    bad.pop('version')
    bad['apps'][0]['versions'][0]['sha256'] = '0' * 64
    out.write_text(json.dumps(bad), encoding='utf-8')
    assert mod.main(['--latest', str(latest), '--out', str(out), '--check']) == 1
    assert 'sha256' in capsys.readouterr().err


def test_new_build_without_ipa_is_rejected(tmp_path: Path, capsys: pytest.CaptureFixture[str]):
    ipa = tmp_path / 'app239.ipa'
    latest = tmp_path / 'latest.json'
    out = tmp_path / 'altstore-source.json'
    sz, digest = _write_synthetic_ipa(
        ipa, short_version='0.2.1', build_version='239', marketing_version='0.2.1-hotfix4'
    )
    _write_latest(latest, version_name='0.2.1-hotfix4', version_code=239, size=sz, sha256=digest)
    assert mod.main(['--latest', str(latest), '--out', str(out), '--ipa', str(ipa)]) == 0

    # Bump buildVersion in latest.json to 240 and omit --ipa -> must fail instead of reusing old permissions.
    _write_latest(latest, version_name='0.2.1-hotfix5', version_code=240, size=sz + 1, sha256='a' * 64)
    assert mod.main(['--latest', str(latest), '--out', str(out), '--description', 'new build']) == 1
    err = capsys.readouterr().err
    assert '--ipa' in err
    assert '239' in err and '240' in err


def test_version_format_validation(tmp_path: Path, capsys: pytest.CaptureFixture[str]):
    ipa = tmp_path / 'app.ipa'
    latest = tmp_path / 'latest.json'
    out = tmp_path / 'altstore-source.json'
    sz, digest = _write_synthetic_ipa(
        ipa, short_version='v0.2.1', build_version='240', marketing_version='v0.2.1-hotfix5'
    )
    _write_latest(latest, version_name='v0.2.1-hotfix5', version_code=240, size=sz, sha256=digest)
    assert mod.main(['--latest', str(latest), '--out', str(out), '--ipa', str(ipa)]) == 1
    assert 'version' in capsys.readouterr().err.lower()

    # Valid sync followed by invalid versions[0].version in out -> --check must reject
    sz2, digest2 = _write_synthetic_ipa(
        ipa, short_version='0.2.1', build_version='240', marketing_version='0.2.1-hotfix5'
    )
    _write_latest(latest, version_name='0.2.1-hotfix5', version_code=240, size=sz2, sha256=digest2)
    assert mod.main(['--latest', str(latest), '--out', str(out), '--ipa', str(ipa)]) == 0

    bad = json.loads(out.read_text(encoding='utf-8'))
    bad['apps'][0]['versions'][0]['version'] = '0.2.1b'
    out.write_text(json.dumps(bad), encoding='utf-8')
    assert mod.main(['--latest', str(latest), '--out', str(out), '--check']) == 1
    assert 'versions[0].version' in capsys.readouterr().err


def test_real_release_artifacts_consistency():
    latest = Path(r'D:\Release\ffbejpn-kor\data\latest.json')
    out = Path(r'D:\Release\ffbejpn-kor\data\altstore-source.json')
    icon = Path(r'D:\Release\ffbejpn-kor\data\icon.png')
    if not (latest.is_file() and out.is_file() and icon.is_file()):
        pytest.skip('Release repo artifacts not present in environment')

    latest_data = json.loads(latest.read_text(encoding='utf-8'))
    ios_app = latest_data.get('iosApp') or {}
    version_name = str(ios_app.get('versionName') or ios_app.get('version') or '').strip()
    if not version_name:
        pytest.skip('latest.json missing iosApp.versionName')
    ipa = ROOT / 'build' / 'out' / 'release_apk' / f'v{version_name}' / f'ExviusKR-v{version_name}.ipa'
    if not ipa.is_file():
        pytest.skip(f'IPA artifact not present in environment: {ipa}')

    raw_icon = icon.read_bytes()
    assert raw_icon[:8] == b'\x89PNG\r\n\x1a\n'
    assert b'CgBI' not in raw_icon[:64]
    w, h = struct.unpack('>II', raw_icon[16:24])
    assert w == h and w >= 152

    errors = mod.check_source(latest, out, ipa_path=ipa)
    assert errors == []

    ipa_info = mod.inspect_ipa(ipa)
    doc = json.loads(out.read_text(encoding='utf-8'))
    assert doc['apps'][0]['appPermissions'] == ipa_info['appPermissions']
