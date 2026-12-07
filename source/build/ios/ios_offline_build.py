#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Step 3: Stage patched FF EXVIUS.app, compile libexvkr_ios.dylib on macmini,
resign with paid dev identity, and install/launch on iPhone 15 Pro.
"""
import argparse
import hashlib
import ipaddress
import json
import plistlib
from pathlib import Path
import shutil
import subprocess
import sys
import urllib.parse

ROOT = Path(__file__).resolve().parents[2]


def _resolve_read_input(rel: str) -> Path:
    cand = ROOT / rel
    if cand.exists():
        return cand
    try:
        common = subprocess.check_output(
            ['git', 'rev-parse', '--git-common-dir'], cwd=ROOT, text=True, stderr=subprocess.DEVNULL
        ).strip()
        common_root = (ROOT / common).resolve().parent
        alt = common_root / rel
        if alt.exists():
            print(f'[WARN] worktree fallback to common repo: {rel} -> {alt}', flush=True)
            return alt
    except Exception:
        pass
    return cand


ORIG_APP = _resolve_read_input('build/ios_probe/ipa_extract/Payload/FF EXVIUS.app')
SP_SRC = ROOT / 'build/static_patch/src'
SP_SITES = ROOT / 'build/static_patch/sites'
IOS_PATCH_OUT = ROOT / 'build/out/ios_static_patch'
STAGE_DIR = ROOT / 'build/out/ios_stage'
ACB48K_DIR = ROOT / 'build/out/ios_acb48k'
STATIC_ASSETS_DIR = ROOT / 'build/out/ios_static_assets'
ENGINE_STATIC_DIR = ROOT / 'build/out/jp_offline/engine/static'
IOS_RUNTIME_M = ROOT / 'build/ios/dylib/ios_runtime.m'
IOS_UPDATER_M = ROOT / 'build/ios/dylib/ios_updater.m'
IOS_PYTHON_M = ROOT / 'build/ios/dylib/ios_python_engine.m'
IOS_ACCOUNT_M = ROOT / 'build/ios/dylib/ios_account_manager.m'
FFBEJPDATA = Path('D:/Downloads/ffbejpdata/ffbejpdata')


_ENGINE_SKIP_PREFIXES = (
    'test_', 'build_', 'fill_', 'import_', 'prepare_', 'recover_', 'restore_', 'verify_'
)
_ENGINE_SKIP_NAMES = frozenset({
    'ffbe_certs.py',
    'finalize_distribution.py',
    'friend_menu.json',
    'reconstruct_event_battles.py',
})
_EXV_CC_HOOK = """

# Added by ios_offline_build.py for in-process iOS CommonCrypto AES-128
try:
    import _exv_cc as _IOS_EXV_CC
except ImportError:
    _IOS_EXV_CC = None
if _IOS_EXV_CC is not None and not _HAVE_LIB:
    def _raw_cbc(decrypt: bool, key: bytes, data: bytes, iv: bytes = IV) -> bytes:
        return _IOS_EXV_CC.aes128_cbc(1 if decrypt else 0, key, iv, data)

    def aes_ecb_decrypt(key: bytes, data: bytes) -> bytes:
        return _IOS_EXV_CC.aes128_ecb_decrypt(key, data)

    _HAVE_LIB = True
"""


def _find_yaml_pkg() -> Path:
    import site
    try:
        import yaml
        p = Path(yaml.__file__).parent
        if (p / '__init__.py').is_file():
            return p
    except ImportError:
        pass
    for base in [*site.getsitepackages(), site.getusersitepackages()]:
        cand = Path(base) / 'yaml'
        if (cand / '__init__.py').is_file():
            return cand
    raise RuntimeError('PyYAML package not found in Python environment')


def stage_engine_app(dst_dir: Path) -> None:
    import importlib.util
    spec = importlib.util.spec_from_file_location(
        'remote_engine_server', ROOT / 'build/ios/remote_engine_server.py'
    )
    if spec is None or spec.loader is None:
        raise RuntimeError('Unable to load build/ios/remote_engine_server.py')
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    mod.stage_engine_app()
    src_app = Path(mod.APP_DIR)

    if dst_dir.exists():
        shutil.rmtree(dst_dir)
    dst_dir.mkdir(parents=True)

    for item in sorted(src_app.iterdir()):
        name = item.name
        if name == '__pycache__' or name.endswith('.pyc'):
            continue
        if name in _ENGINE_SKIP_NAMES or name.startswith(_ENGINE_SKIP_PREFIXES):
            continue
        target = dst_dir / name
        if item.is_dir():
            shutil.copytree(
                item, target,
                ignore=shutil.ignore_patterns('__pycache__', '*.pyc'),
            )
        else:
            shutil.copy2(item, target)

    yaml_src = _find_yaml_pkg()
    yaml_dst = dst_dir / 'yaml'
    yaml_dst.mkdir(parents=True, exist_ok=True)
    for pyf in yaml_src.glob('*.py'):
        shutil.copy2(pyf, yaml_dst / pyf.name)

    crypto_path = dst_dir / 'ffbe_crypto.py'
    if not crypto_path.is_file():
        raise RuntimeError(f'Missing {crypto_path} in staged engine_app')
    crypto_txt = crypto_path.read_text(encoding='utf-8')
    if '_IOS_EXV_CC' not in crypto_txt:
        crypto_path.write_text(crypto_txt + _EXV_CC_HOOK, encoding='utf-8')
    (dst_dir / 'exvkr_app_version.txt').write_text(JPB.RELEASE_VERSION_NAME, encoding='utf-8')

KO_CPK_DIRS = (
    _resolve_read_input('build/out/release/dev_overlay/flat_ko'),
    _resolve_read_input('build/out/ko_story/flat_ko'),
    _resolve_read_input('build/out/ko_map/flat_ko'),
)
IOS_CPK_KO_NAMES = (
    '111010100.cpk',
    '111010102.cpk',
    '111010105.cpk',
    '111010200.cpk',
    '111010203.cpk',
    'map_common.cpk',
    'town1.cpk',
)
IOS_CPK_STUB_NAMES = (
    'area1.cpk',
    'battleBg1.cpk',
    'battleEffect1.cpk',
    'battleEffect_map1.cpk',
    'campaign_ui.cpk',
    'effectResource1_kc5D4s3g.cpk',
    'gachaeffect1.cpk',
    'item1.cpk',
    'mapEffect1.cpk',
    'monster1.cpk',
    'monster2.cpk',
    'movie1.cpk',
    'npc1.cpk',
    'series1.cpk',
    'tuto.cpk',
    'uieffect1.cpk',
    'unit1.cpk',
)

KO_UI_FONT = ROOT / 'build/out/ko_font/ko_ui_font.ttf'
KO_GAME_FONT = ROOT / 'build/out/ko_font/ko_game_font.ttf'
KO_UI_DIR = ROOT / 'build/out/ko_ui'
UI_KO_SRC = ROOT / 'translations/ui-ko/sprites/campaign_ui'
OVERLAY_DIR = ROOT / 'build/engine_overlay'

CERT_HASH = '2CBDE777D2C5FD2C4FBB77910D1B6F7E2CA5C0D5'
TEAM_ID = 'SB6F43LW8T'
PROFILE_PATH = '/Users/gilsek/Library/Developer/Xcode/UserData/Provisioning Profiles/33255fd5-b4f3-4c6b-a9ed-7520a3fee0b9.mobileprovision'
DEFAULT_UDID = '00008130-001904D93642001C'
DEFAULT_ENGINE_URL = 'http://127.0.0.1:18080'
DEFAULT_BUNDLE_ID = 'com.exvius.jpkorean.app'


def _validate_engine_url(engine_url: str, allow_lan_engine: bool = False) -> None:
    parsed = urllib.parse.urlparse(engine_url)
    host = (parsed.hostname or '').strip()
    if not host:
        raise ValueError(f'Invalid ExvEngineURL (missing host): {engine_url!r}')
    if allow_lan_engine:
        return
    try:
        ip = ipaddress.ip_address(host)
    except ValueError:
        return
    if not ip.is_loopback and (ip.is_private or ip.is_link_local):
        raise ValueError(
            f'Refusing to embed private/LAN IP in Info.plist ExvEngineURL: {engine_url!r}. '
            'Use http://127.0.0.1:18080 (default) or pass --allow-lan-engine explicitly.'
        )

CORE_STEMS = (
    'jp_offline',
    'jp_ui_override',
    'jp_profile_hangul',
    'jp_hide_lump',
    'jp_encount',
    'jp_seal_guard',
    'jp_rm_noscene',
    'jp_raid_result_scroll',
)

sys.path.insert(0, str(ROOT / 'build'))
import jp_offline_build as JPB  # noqa: E402


def run(cmd, **kw):
    print('$', ' '.join(str(c) for c in cmd)[:220], flush=True)
    subprocess.run([str(c) for c in cmd], check=True, **kw)


def select_shim_sources(only_stems):
    stems = {p.stem for p in SP_SITES.glob('*.json')}
    def owner(p):
        return next((t for t in stems if p.stem == t or p.stem.startswith(t + '_')), None)

    srcs = sorted(SP_SRC.glob('*.c')) + sorted(SP_SRC.glob('*.S'))
    if only_stems is not None:
        srcs = [f for f in srcs if owner(f) is None or owner(f) in only_stems]
    hdrs = sorted(SP_SRC.glob('*.h'))
    return srcs, hdrs


def build_stage(profile, engine_url, bundle_id, manifest_url=None, assets_prefix=None, allow_lan_engine=False):
    _validate_engine_url(engine_url, allow_lan_engine=allow_lan_engine)
    if STAGE_DIR.exists():
        shutil.rmtree(STAGE_DIR)
    STAGE_DIR.mkdir(parents=True)

    # 1) Patched executable
    patched_bin = IOS_PATCH_OUT / 'FF EXVIUS'
    if not patched_bin.is_file():
        raise FileNotFoundError(patched_bin)
    shutil.copy2(patched_bin, STAGE_DIR / 'FF EXVIUS')

    # 2) Info.plist (version synced with jp_offline_build.py)
    with (ORIG_APP / 'Info.plist').open('rb') as f:
        plist = plistlib.load(f)
    plist['CFBundleIdentifier'] = bundle_id
    plist['CFBundleDisplayName'] = 'Exvius KR'
    plist['CFBundleName'] = 'Exvius KR'
    plist['CFBundleVersion'] = str(JPB.RELEASE_VERSION_CODE)
    plist['CFBundleShortVersionString'] = JPB.RELEASE_VERSION_NAME.split('-')[0]
    plist['ExvAppVersion'] = JPB.RELEASE_VERSION_NAME
    plist['NSAppTransportSecurity'] = {'NSAllowsArbitraryLoads': True}
    plist['ExvEngineURL'] = engine_url
    if manifest_url:
        plist['ExvManifestURL'] = manifest_url
    if assets_prefix:
        plist['ExvAssetsPrefix'] = assets_prefix if assets_prefix.endswith('/') else assets_prefix + '/'
    plist['UIFileSharingEnabled'] = True
    plist['LSSupportsOpeningDocumentsInPlace'] = True
    # Remove any appex / push entitlement leftovers not valid under wildcard profile
    with (STAGE_DIR / 'Info.plist').open('wb') as f:
        plistlib.dump(plist, f, fmt=plistlib.FMT_XML)

    # 3) GoogleService-Info.plist
    with (ORIG_APP / 'GoogleService-Info.plist').open('rb') as f:
        gs = plistlib.load(f)
    gs['BUNDLE_ID'] = bundle_id
    with (STAGE_DIR / 'GoogleService-Info.plist').open('wb') as f:
        plistlib.dump(gs, f, fmt=plistlib.FMT_XML)

    # 4) Korean fonts
    fonts_dir = STAGE_DIR / 'fonts'
    fonts_dir.mkdir()
    if KO_UI_FONT.is_file():
        shutil.copy2(KO_UI_FONT, fonts_dir / 'TT_RodinCattleya-B.ttf')
    if KO_GAME_FONT.is_file():
        shutil.copy2(KO_GAME_FONT, fonts_dir / 'FOT-SkipStd-E.otf')

    # 5) Korean UI CPKs
    cpk_dir = STAGE_DIR / 'cpk'
    cpk_dir.mkdir()
    for name in ('common.cpk', 'resources.cpk', 'layout.cpk', 'spritestudio.cpk'):
        src = KO_UI_DIR / name
        if src.is_file():
            shutil.copy2(src, cpk_dir / name)

    # 6) exvius_seed (ui_ko + static JSON maps needed at runtime)
    seed_dir = STAGE_DIR / 'exvius_seed'
    ui_ko_dst = seed_dir / 'ui_ko'
    ui_ko_dst.mkdir(parents=True)
    man_path = UI_KO_SRC / 'manifest.json'
    if man_path.is_file():
        man = json.loads(man_path.read_text(encoding='utf-8'))
        for name, meta in man.items():
            src_img = UI_KO_SRC / name
            data = src_img.read_bytes()
            if hashlib.sha256(data).hexdigest() != meta['sha256']:
                raise RuntimeError(f'ui_ko sha256 mismatch: {name}')
            (ui_ko_dst / name).write_bytes(data)
        (ui_ko_dst / 'index.txt').write_text(''.join(n + '\n' for n in man), encoding='utf-8')
    for jname in ('jp_banner_art.json', 'jp_art_dims.json', 'jp_rm_areas.json', 'area_resource_cpk.json'):
        jp = OVERLAY_DIR / jname
        if jp.is_file():
            shutil.copy2(jp, seed_dir / jname)

    # 7) Dylib C / ObjC / ASM sources
    src_dst = STAGE_DIR / 'src'
    gen_dst = src_dst / 'gen'
    gen_dst.mkdir(parents=True)
    only_stems = set(CORE_STEMS) if profile == 'core' else None
    srcs, hdrs = select_shim_sources(only_stems)
    for f in [*srcs, *hdrs, IOS_RUNTIME_M, IOS_UPDATER_M, IOS_PYTHON_M, IOS_ACCOUNT_M]:
        shutil.copy2(f, src_dst / f.name)
    shutil.copy2(IOS_PATCH_OUT / 'gen/exvkr_table.c', src_dst / 'exvkr_table.c')
    for hf in (IOS_PATCH_OUT / 'gen').glob('*.h'):
        shutil.copy2(hf, gen_dst / hf.name)
    stage_engine_app(STAGE_DIR / 'engine_app')


def build_acb48k():
    if ACB48K_DIR.exists():
        shutil.rmtree(ACB48K_DIR)
    count = 0
    for sub in ('ios/bgm', 'ios/se'):
        dst_sub = ACB48K_DIR / sub
        dst_sub.mkdir(parents=True, exist_ok=True)
        for orig_acb in sorted((ORIG_APP / sub).glob('*.acb')):
            cdn_acb = FFBEJPDATA / orig_acb.name
            if cdn_acb.is_file():
                shutil.copy2(cdn_acb, dst_sub / orig_acb.name)
                count += 1
            elif sub == 'ios/bgm':
                raise FileNotFoundError(f'Missing 48kHz BGM ACB: {cdn_acb}')
    if count < 16:
        raise RuntimeError(f'Expected at least 16 48kHz ACBs, staged only {count}')
    print(f'Staged {count} 48000 Hz BGM/SE ACBs in {ACB48K_DIR}', flush=True)


def _resolve_ios_static_inputs():
    banner_bytes = (OVERLAY_DIR / 'jp_banner_art.json').read_bytes()
    banner_map = json.loads(banner_bytes.decode('utf-8'))
    art = banner_map.get('art', {})
    banner_paths = sorted(set(v['path'] for v in art.values() if isinstance(v, dict) and v.get('path')))
    static_root = ENGINE_STATIC_DIR.resolve()
    banner_files = []
    for rel in banner_paths:
        if not rel.startswith('exvius/data/static/'):
            raise ValueError(f'Unexpected jp_banner_art.json path: {rel}')
        sub = rel[len('exvius/data/static/'):]
        src = (ENGINE_STATIC_DIR / sub).resolve()
        if not src.is_relative_to(static_root) or not src.is_file():
            raise FileNotFoundError(f'Missing banner art asset: {src}')
        banner_files.append((sub, src))

    cpk_files = []
    for name in IOS_CPK_KO_NAMES:
        src = next((d / name for d in KO_CPK_DIRS if (d / name).is_file()), None)
        if src is None:
            raise FileNotFoundError(f'Missing Korean CPK override for ios/cpk/{name}')
        cpk_files.append((name, src))
    return banner_bytes, banner_files, cpk_files


def _compute_static_assets_hash(banner_bytes, banner_files, cpk_files) -> str:
    h = hashlib.sha256()
    h.update(b'jp_banner_art.json\0')
    h.update(banner_bytes)
    for sub, src in banner_files:
        h.update(b'\0banner:')
        h.update(sub.encode('utf-8'))
        h.update(b'\0')
        h.update(hashlib.sha256(src.read_bytes()).digest())
    for name, src in cpk_files:
        h.update(b'\0cpk:')
        h.update(name.encode('utf-8'))
        h.update(b'\0')
        h.update(hashlib.sha256(src.read_bytes()).digest())
    return h.hexdigest()[:12]


def build_ios_static_assets(banner_files=None, cpk_files=None):
    """Stage the jp_banner_art.json PNGs and 7 Korean ios/cpk overrides for macmini caching."""
    if banner_files is None or cpk_files is None:
        _, banner_files, cpk_files = _resolve_ios_static_inputs()
    if STATIC_ASSETS_DIR.exists():
        shutil.rmtree(STATIC_ASSETS_DIR)
    exvius_data_dir = STATIC_ASSETS_DIR / 'exvius_data'
    ios_cpk_ko_dir = STATIC_ASSETS_DIR / 'ios_cpk_ko'
    exvius_data_dir.mkdir(parents=True)
    ios_cpk_ko_dir.mkdir(parents=True)

    for sub, src in banner_files:
        dst = exvius_data_dir / 'data/static' / sub
        dst.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(src, dst)

    for name, src in cpk_files:
        shutil.copy2(src, ios_cpk_ko_dir / name)

    print(f'Staged {len(banner_files)} banner art files + {len(cpk_files)} Korean CPKs in {STATIC_ASSETS_DIR}',
          flush=True)


def stream_dir_to_mac(local_dir, remote_dir):
    cmd = f'rm -rf {remote_dir} && mkdir -p {remote_dir} && tar -xf - -C {remote_dir}'
    print(f'$ tar -C "{local_dir}" | ssh macmini "{cmd}"', flush=True)
    p_tar = subprocess.Popen(['tar', '-cf', '-', '-C', str(local_dir), '.'], stdout=subprocess.PIPE)
    p_ssh = subprocess.Popen(['ssh', 'macmini', cmd], stdin=p_tar.stdout)
    p_tar.stdout.close()
    rc_ssh = p_ssh.wait()
    rc_tar = p_tar.wait()
    if rc_tar != 0 or rc_ssh != 0:
        raise RuntimeError(f'Transfer failed: tar={rc_tar} ssh={rc_ssh}')


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--profile', choices=('core', 'full'), default='full')
    ap.add_argument('--udid', default=DEFAULT_UDID)
    ap.add_argument('--engine-url', default=DEFAULT_ENGINE_URL)
    ap.add_argument('--allow-lan-engine', action='store_true',
                    help='allow private/LAN IP addresses (192.168.*, 10.*, 172.16-31.*) in Info.plist ExvEngineURL')
    ap.add_argument('--manifest-url', default=None, help='override ExvManifestURL in Info.plist')
    ap.add_argument('--assets-prefix', default=None, help='override ExvAssetsPrefix in Info.plist')
    ap.add_argument('--bundle-id', default=DEFAULT_BUNDLE_ID)
    ap.add_argument('--sync-orig', action='store_true', help='force re-upload of unmodified FF EXVIUS.app')
    ap.add_argument('--package-ipa', action='store_true',
                    help='build ad-hoc signed .ipa on macmini and copy to build/out/release_apk/v<ver>/')
    ap.add_argument('--no-install', action='store_true')
    ap.add_argument('--no-launch', action='store_true')
    args = ap.parse_args()

    _validate_engine_url(args.engine_url, allow_lan_engine=args.allow_lan_engine)

    # Step A: Patch iOS Mach-O locally
    run([sys.executable, '-I', ROOT / 'build/ios/patch_ios_binary.py', '--profile', args.profile])

    # Step B: Prepare local staging folder
    build_stage(args.profile, args.engine_url, args.bundle_id, args.manifest_url, args.assets_prefix,
                allow_lan_engine=args.allow_lan_engine)

    # Step C: Ensure unmodified FF EXVIUS.app and 48kHz BGM/SE ACBs are synced to macmini once
    chk = subprocess.run(['ssh', 'macmini', 'test -f ~/ffbe_ios_build/orig_app/.synced_v1'], check=False)
    if args.sync_orig or chk.returncode != 0:
        stream_dir_to_mac(ORIG_APP, '~/ffbe_ios_build/orig_app')
        run(['ssh', 'macmini', 'touch ~/ffbe_ios_build/orig_app/.synced_v1'])

    chk_acb = subprocess.run(['ssh', 'macmini', 'test -f ~/ffbe_ios_build/acb48k/.synced_v1'], check=False)
    if args.sync_orig or chk_acb.returncode != 0:
        build_acb48k()
        stream_dir_to_mac(ACB48K_DIR, '~/ffbe_ios_build/acb48k')
        run(['ssh', 'macmini', 'touch ~/ffbe_ios_build/acb48k/.synced_v1'])

    banner_bytes, banner_files, cpk_files = _resolve_ios_static_inputs()
    static_hash = _compute_static_assets_hash(banner_bytes, banner_files, cpk_files)
    static_stamp = f'.synced_{static_hash}'
    chk_static = subprocess.run(['ssh', 'macmini', f'test -f ~/ffbe_ios_build/static_assets/{static_stamp}'], check=False)
    if args.sync_orig or chk_static.returncode != 0:
        build_ios_static_assets(banner_files, cpk_files)
        stream_dir_to_mac(STATIC_ASSETS_DIR, '~/ffbe_ios_build/static_assets')
        run(['ssh', 'macmini', f'touch ~/ffbe_ios_build/static_assets/{static_stamp}'])

    # Step D: Stream lightweight stage dir to macmini
    stream_dir_to_mac(STAGE_DIR, '~/ffbe_ios_build/stage')

    # Step E: Remote assemble, compile dylib, codesign, install, launch
    entitlements_xml = f'''<?xml version="1.0" encoding="UTF-8"?>
<!DOCTYPE plist PUBLIC "-//Apple//DTD PLIST 1.0//EN" "http://www.apple.com/DTDs/PropertyList-1.0.dtd">
<plist version="1.0">
<dict>
    <key>application-identifier</key>
    <string>{TEAM_ID}.{args.bundle_id}</string>
    <key>com.apple.developer.team-identifier</key>
    <string>{TEAM_ID}</string>
    <key>get-task-allow</key>
    <true/>
    <key>keychain-access-groups</key>
    <array>
        <string>{TEAM_ID}.*</string>
    </array>
</dict>
</plist>'''

    sign_lines = [
        '#!/usr/bin/env bash',
        'set -euo pipefail',
        'WORK=~/ffbe_ios_build',
        'APP="$WORK/Payload/FF EXVIUS.app"',
        'if [ -f "$HOME/.ffbe_keychain_pass" ]; then security unlock-keychain -p "$(cat "$HOME/.ffbe_keychain_pass")" "$HOME/Library/Keychains/login.keychain-db"; fi',
        f'find "$APP/Frameworks" -maxdepth 1 -name "*.dylib" -print0 | xargs -0 -I{{}} codesign -f -s {CERT_HASH} "{{}}"',
        f'find "$APP/Frameworks" -maxdepth 1 -name "*.framework" -print0 | xargs -0 -I{{}} codesign -f -s {CERT_HASH} "{{}}"',
        f'codesign -f -s {CERT_HASH} --entitlements "$WORK/entitlements.plist" "$APP"',
        'codesign -vvv --strict "$APP"',
        'echo "CODESIGN_OK"',
        f'xcrun devicectl device install app --device {args.udid} "$APP"',
    ]
    if not args.no_launch:
        sign_lines.append(f'xcrun devicectl device process launch --device {args.udid} {args.bundle_id}')
    sign_script_text = '\n'.join(sign_lines)

    stub_names = ' '.join(IOS_CPK_STUB_NAMES)
    ipa_name = f'ExviusKR-v{JPB.RELEASE_VERSION_NAME}.ipa'
    package_block = ''
    if args.package_ipa:
        package_block = f'''
echo "==> Ad-hoc signing and packaging {ipa_name}..."
rm -f "$APP/embedded.mobileprovision"
find "$APP/Frameworks" -maxdepth 1 -name "*.dylib" -print0 | xargs -0 -P 4 -I{{}} codesign -f -s - "{{}}"
find "$APP/Frameworks" -maxdepth 1 -name "*.framework" -print0 | xargs -0 -P 4 -I{{}} codesign -f -s - "{{}}"
codesign -f -s - "$APP"
codesign -vvv --strict "$APP"
(cd "$WORK" && rm -rf "$WORK/dist" && mkdir -p "$WORK/dist" && zip -qr -y "$WORK/dist/{ipa_name}" Payload)
ls -lh "$WORK/dist/{ipa_name}"
'''
    deploy_block = '''
if ! bash "$WORK/sign_and_launch.sh"; then
    echo "SIGN_OR_DEPLOY_FAILED: if keychain is locked in SSH, run in macmini terminal: bash ~/ffbe_ios_build/sign_and_launch.sh" >&2
    exit 1
fi
'''
    if args.no_install:
        deploy_block = '''
echo "SKIP_INSTALL (--no-install): run bash ~/ffbe_ios_build/sign_and_launch.sh on macmini to install to device"
'''

    remote_script = f'''set -euo pipefail
WORK=~/ffbe_ios_build
APP="$WORK/Payload/FF EXVIUS.app"
STAGE="$WORK/stage"

rm -rf "$WORK/Payload"
mkdir -p "$WORK/Payload"
ditto "$WORK/orig_app" "$APP"
rm -f "$APP/.synced_v1"
rm -rf "$APP/_CodeSignature" "$APP/PlugIns" "$APP/embedded.mobileprovision"

cp "$STAGE/FF EXVIUS" "$APP/FF EXVIUS"
chmod +x "$APP/FF EXVIUS"
cp "$STAGE/Info.plist" "$APP/Info.plist"
cp "$STAGE/GoogleService-Info.plist" "$APP/GoogleService-Info.plist"
cp "$WORK/acb48k/ios/bgm/"*.acb "$APP/ios/bgm/"
cp "$WORK/acb48k/ios/se/"*.acb "$APP/ios/se/"
for stub in {stub_names}; do
    rm -f "$APP/ios/cpk/$stub"
done
cp "$WORK/static_assets/ios_cpk_ko/"*.cpk "$APP/ios/cpk/"

for f in "$STAGE/fonts/"*; do
    [ -e "$f" ] && cp "$f" "$APP/$(basename "$f")"
done
for f in "$STAGE/cpk/"*; do
    [ -e "$f" ] && cp "$f" "$APP/cpk/$(basename "$f")"
done
rm -rf "$APP/exvius_seed"
cp -R "$STAGE/exvius_seed" "$APP/exvius_seed"
rm -rf "$APP/exvius_seed/data"
cp -R "$WORK/static_assets/exvius_data/data" "$APP/exvius_seed/data"

XCFW="$WORK/py_ios/Python.xcframework"
PY_BUNDLE="$WORK/py_bundle"
if [ ! -f "$PY_BUNDLE/.built_v1" ]; then
    echo "==> Building cached iOS CPython 3.12 bundle..."
    rm -rf "$PY_BUNDLE"
    mkdir -p "$PY_BUNDLE/Frameworks" "$PY_BUNDLE/python/lib"
    cp -R "$XCFW/ios-arm64/Python.framework" "$PY_BUNDLE/Frameworks/Python.framework"
    rm -rf "$PY_BUNDLE/Frameworks/Python.framework/Headers" "$PY_BUNDLE/Frameworks/Python.framework/_CodeSignature"
    rsync -a --delete "$XCFW/lib/" "$PY_BUNDLE/python/lib/" --exclude 'libpython*.dylib' --exclude '__pycache__' --exclude '*.pyc'
    rsync -a "$XCFW/ios-arm64/lib-arm64/" "$PY_BUNDLE/python/lib/" --exclude 'libpython*.dylib' --exclude '__pycache__' --exclude '*.pyc'
    for d in test idlelib tkinter turtledemo ensurepip lib2to3 venv pydoc_data ctypes/test; do
        rm -rf "$PY_BUNDLE/python/lib/python3.12/$d"
    done
    for pat in "_test*" "_ctypes_test*" "_xxtestfuzz*" "xxlimited*" "xxsubtype*"; do
        rm -f "$PY_BUNDLE/python/lib/python3.12/lib-dynload/"$pat
    done
    BUNDLE_ID="com.exvius.jpkorean.app"
    for SO in "$PY_BUNDLE/python/lib/python3.12/lib-dynload/"*.so; do
        [ -e "$SO" ] || continue
        EXT=$(basename "$SO")
        MOD=${{EXT%%.*}}
        FW="$PY_BUNDLE/Frameworks/$MOD.framework"
        mkdir -p "$FW"
        cp "$XCFW/build/iOS-dylib-Info-template.plist" "$FW/Info.plist"
        plutil -replace CFBundleExecutable -string "$MOD" "$FW/Info.plist"
        plutil -replace CFBundleIdentifier -string "$BUNDLE_ID.${{MOD//_/-}}" "$FW/Info.plist"
        mv "$SO" "$FW/$MOD"
        chmod +x "$FW/$MOD"
        echo "Frameworks/$MOD.framework/$MOD" > "${{SO%.so}}.fwork"
        echo "python/lib/python3.12/lib-dynload/${{EXT%.so}}.fwork" > "$FW/$MOD.origin"
    done
    touch "$PY_BUNDLE/.built_v1"
fi

rm -rf "$APP/python" "$APP/engine_app"
cp -R "$PY_BUNDLE/python" "$APP/python"
cp -R "$STAGE/engine_app" "$APP/engine_app"

mkdir -p "$APP/Frameworks"
for fw in "$PY_BUNDLE/Frameworks/"*.framework; do
    [ -e "$fw" ] || continue
    fwb=$(basename "$fw")
    rm -rf "$APP/Frameworks/$fwb"
    cp -R "$fw" "$APP/Frameworks/$fwb"
done

xcrun -sdk iphoneos clang -arch arm64 -dynamiclib -fobjc-arc -O2 -Wall -Werror -fvisibility=hidden \\
    -miphoneos-version-min=13.0 -I "$STAGE/src" -I "$STAGE/src/gen" \\
    -I "$XCFW/ios-arm64/include/python3.12" -F "$XCFW/ios-arm64" \\
    -framework Foundation -framework UIKit -framework WebKit -framework CoreGraphics -framework QuartzCore -framework Python -lz \\
    -Wl,-rpath,@executable_path/Frameworks -Wl,-rpath,@loader_path \\
    -install_name @executable_path/Frameworks/libexvkr_ios.dylib \\
    "$STAGE/src/"*.c "$STAGE/src/"*.S "$STAGE/src/"*.m \\
    -o "$APP/Frameworks/libexvkr_ios.dylib"

echo "--- otool -L libexvkr_ios.dylib ---"
otool -L "$APP/Frameworks/libexvkr_ios.dylib"

echo "--- otool -L FF EXVIUS (tail) ---"
otool -L "$APP/FF EXVIUS" | tail -n 5
{package_block}
cp "{PROFILE_PATH}" "$APP/embedded.mobileprovision"
cat <<'EOF' > "$WORK/entitlements.plist"
{entitlements_xml}
EOF
cat <<'EOF' > "$WORK/sign_and_launch.sh"
{sign_script_text}
EOF
chmod +x "$WORK/sign_and_launch.sh"
{deploy_block}
'''
    subprocess.run(['ssh', 'macmini', 'bash -s'], input=remote_script.encode('utf-8'), check=True)
    if args.package_ipa:
        local_ipa = ROOT / f'build/out/release_apk/v{JPB.RELEASE_VERSION_NAME}/{ipa_name}'
        local_ipa.parent.mkdir(parents=True, exist_ok=True)
        tmp_ipa = local_ipa.with_suffix('.ipa.tmp')
        with tmp_ipa.open('wb') as fh:
            subprocess.run(
                ['ssh', 'macmini', f'cat "$HOME/ffbe_ios_build/dist/{ipa_name}"'],
                stdout=fh, check=True,
            )
        tmp_ipa.replace(local_ipa)
        digest = hashlib.sha256()
        with local_ipa.open('rb') as fh:
            for chunk in iter(lambda: fh.read(1 << 20), b''):
                digest.update(chunk)
        print(f'Packaged IPA: {local_ipa} ({local_ipa.stat().st_size:,} bytes, sha256={digest.hexdigest()})',
              flush=True)
    print('iOS build complete!')


if __name__ == '__main__':
    main()
