"""Package the private Wave 7 iOS build on macOS.

The base IPA is read-only. Produces an ad-hoc signed IPA by default and can
optionally create a temporary developer-signed build and install it once.
No signing identities, device identifiers or passwords are stored here.
"""
from __future__ import annotations

import argparse
import ast
import datetime
import hashlib
import json
import os
import plistlib
import re
import shutil
import subprocess
import sys
import tempfile
import zipfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
if str(HERE) not in sys.path:
    sys.path.insert(0, str(HERE))
from build_wave7 import build

# Stage 2 pin: record sha256 of the clean v0.3.1 (271) release IPA here after
# build/out/release_apk/v0.3.1/ExviusKR-v0.3.1.ipa exists. The v0.3.0 value was
# d5795586262ebc429d3b54ba118f92cc74cc029b63292b0f91949c1046fc71ee.
BASE_SHA = '83df12cfc196dc1f2d47150d9cb162824a9c3c592a180ecb830d5430ecd2818e'
BUNDLE = 'com.exvius.jpkorean.app'
VERSION = '271'
SHORT_VERSION = '0.3.1'
SYMBOLS = (
    'exvkr_offline_rm_reset', 'mincore', 'uiovr_uiko_reset', 'uiovr_art_reset',
    'w4_dispatch', 'w5_dispatch', 'w6_dispatch', 'w7_dispatch', 'mst_pool_manager',
)
SIGNABLE_SUFFIXES = ('.framework', '.appex', '.dylib', '.so')
PRIVACY_PATTERNS = (
    re.compile(r'/Users/'),
    re.compile(r'C:\\Users\\', re.IGNORECASE),
    re.compile(r'\.mobileprovision', re.IGNORECASE),
    re.compile(r'@(?:gmail|icloud|naver)\.', re.IGNORECASE),
)


def _redact(text, secrets=()) -> str:
    result = str(text)
    variants = set()
    for secret in secrets:
        if not secret:
            continue
        secret = str(secret)
        variants.add(secret)
        stripped = secret.replace('-', '')
        if stripped != secret:
            variants.add(stripped)
        if re.fullmatch(r'[0-9A-Fa-f]{24}', stripped):
            variants.add(f'{stripped[:8]}-{stripped[8:]}')
        if re.fullmatch(r'[0-9A-Fa-f]{32}', stripped):
            variants.add(f'{stripped[:8]}-{stripped[8:12]}-{stripped[12:16]}-{stripped[16:20]}-{stripped[20:]}')
    for secret in sorted(variants, key=len, reverse=True):
        result = re.sub(re.escape(secret), 'MASKED', result, flags=re.IGNORECASE)
    result = re.sub(r'\b[0-9a-fA-F]{40}\b', 'MASKED', result)
    result = re.sub(r'(?:Apple|iPhone)\s+(?:Development|Distribution):[^"\'\n]+',
                    'MASKED', result, flags=re.IGNORECASE)
    return result


def sha(path: Path) -> str:
    h = hashlib.sha256()
    with open(path, 'rb') as f:
        for chunk in iter(lambda: f.read(1 << 20), b''):
            h.update(chunk)
    return h.hexdigest()


def run(cmd, cwd=None, check=True, secrets=(), timeout=120):
    env = dict(os.environ)
    env['COPYFILE_DISABLE'] = '1'
    try:
        result = subprocess.run(cmd, capture_output=True, cwd=cwd, env=env, timeout=timeout)
    except subprocess.TimeoutExpired:
        raise RuntimeError(_redact(f'{cmd[0]} timed out after {timeout}s', secrets)) from None
    if check and result.returncode != 0:
        tail = (result.stderr + result.stdout).decode('utf-8', 'replace')[-2000:]
        raise RuntimeError(_redact(f'{cmd[0]} rc={result.returncode}: {tail}', secrets))
    return result


def clean_payload(base: Path) -> int:
    removed = 0
    for path in sorted(base.rglob('*'), key=lambda p: len(p.parts), reverse=True):
        name = path.name
        if not (name.startswith('._') or name in ('.DS_Store', '__MACOSX', '.pytest_cache', '__pycache__')):
            continue
        if path.is_symlink() or not path.is_dir():
            path.unlink()
        else:
            shutil.rmtree(path)
        removed += 1
    return removed


def strip_mobileprovision(app: Path) -> int:
    removed = 0
    for dirpath, dirnames, filenames in os.walk(app, followlinks=False):
        for name in filenames + dirnames:
            if name != 'embedded.mobileprovision':
                continue
            path = Path(dirpath) / name
            if path.is_symlink() or path.is_file():
                path.unlink()
                removed += 1
            elif path.is_dir():
                shutil.rmtree(path)
                removed += 1
    return removed


def xattr_cr(path: Path) -> None:
    run(['xattr', '-cr', str(path)])


def check_base_ipa(ipa: Path) -> None:
    if BASE_SHA is None:
        raise ValueError('271 base IPA hash pin not recorded yet; set BASE_SHA after clean v0.3.1 (271) IPA build')
    if sha(ipa) != BASE_SHA:
        raise ValueError('Expected the original 271 IPA')
    with zipfile.ZipFile(ipa) as archive:
        infos = [name for name in archive.namelist()
                 if name.endswith('.app/Info.plist') and name.count('/') == 2]
        if len(infos) != 1:
            raise ValueError('Unexpected IPA app layout')
        info = plistlib.loads(archive.read(infos[0]))
    if (info.get('CFBundleIdentifier') != BUNDLE or str(info.get('CFBundleVersion')) != VERSION
            or info.get('CFBundleShortVersionString') != SHORT_VERSION):
        raise ValueError('Unexpected base bundle or version')


def verify_dylib(app: Path) -> Path:
    dylib = app / 'Frameworks/libexvkr_ios.dylib'
    if not dylib.is_file():
        raise FileNotFoundError(dylib)
    result = subprocess.run(['nm', str(dylib)], capture_output=True, text=True)
    if result.returncode != 0:
        raise RuntimeError(f'nm rc={result.returncode}: {result.stderr[-500:]}')
    defined, undefined = set(), set()
    for line in result.stdout.splitlines():
        parts = line.split()
        if len(parts) < 2:
            continue
        kind, symbol = parts[-2], parts[-1]
        if kind == 'U':
            undefined.add(symbol)
        elif kind in 'TtDdSsBb':
            defined.add(symbol)
    missing = []
    for name in SYMBOLS:
        if name == 'mincore':
            if f'_{name}' not in undefined:
                missing.append(f'{name} (U)')
        elif f'_{name}' not in defined:
            missing.append(f'{name} (defined)')
    if missing:
        raise ValueError(f'Missing dylib symbols: {missing}')
    print('DYLIB_SHA', sha(dylib), flush=True)
    return dylib


def replace_dylib(app: Path, built_dylib: Path) -> None:
    target = app / 'Frameworks/libexvkr_ios.dylib'
    if target.is_symlink():
        target.unlink()
    shutil.copyfile(built_dylib, target)
    target.chmod(0o755)


def _collect_signables(app: Path) -> list[Path]:
    found = {}
    for dirpath, dirnames, filenames in os.walk(app, followlinks=False):
        base = Path(dirpath)
        for name in dirnames + filenames:
            path = base / name
            if path.is_symlink() or not path.exists():
                continue
            if path.suffix not in SIGNABLE_SUFFIXES:
                continue
            if path.suffix == '.appex':
                raise RuntimeError('App extensions (.appex) require dedicated entitlements')
            found[path] = None
    return sorted(found, key=lambda p: (-len(p.relative_to(app).parts), str(p)))


def package_ipa(payload_root: Path, output: Path, announce: bool = True) -> Path:
    output.parent.mkdir(parents=True, exist_ok=True)
    if output.exists():
        output.unlink()
    run(['zip', '-r', '-y', '-X', '-q', str(output), 'Payload'], cwd=str(payload_root))
    if announce:
        print('IPA', output, output.stat().st_size, sha(output), flush=True)
    return output


def _resolve_module(current_mod: str, is_pkg: bool, level: int, target: str | None) -> str | None:
    if level == 0:
        return target
    pkg_parts = current_mod.split('.') if is_pkg else current_mod.split('.')[:-1]
    up = level - 1
    if up >= len(pkg_parts):
        return None
    base = pkg_parts[:len(pkg_parts) - up]
    if target:
        return '.'.join([*base, *target.split('.')])
    return '.'.join(base)


def _scope_exports(tree: ast.Module):
    names: set[str] = set()
    stars: set[tuple[int, str | None]] = set()

    def bind(target):
        if isinstance(target, ast.Name):
            names.add(target.id)
        elif isinstance(target, (ast.Tuple, ast.List)):
            for elt in target.elts:
                bind(elt)
        elif isinstance(target, ast.Starred):
            bind(target.value)

    def children(node):
        for child in ast.iter_child_nodes(node):
            if isinstance(child, ast.stmt):
                visit(child)
            elif isinstance(child, ast.ExceptHandler):
                if child.name:
                    names.add(child.name)
                children(child)
            elif not isinstance(child, ast.expr):
                children(child)

    def visit(stmt):
        if isinstance(stmt, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
            names.add(stmt.name)
            return
        if isinstance(stmt, ast.Assign):
            for target in stmt.targets:
                bind(target)
        elif isinstance(stmt, ast.AnnAssign):
            if stmt.value is not None:
                bind(stmt.target)
        elif isinstance(stmt, ast.AugAssign):
            bind(stmt.target)
        elif isinstance(stmt, ast.Import):
            for alias in stmt.names:
                names.add(alias.asname or alias.name.split('.')[0])
        elif isinstance(stmt, ast.ImportFrom):
            for alias in stmt.names:
                if alias.name == '*':
                    stars.add((stmt.level, stmt.module))
                else:
                    names.add(alias.asname or alias.name)
        elif isinstance(stmt, (ast.For, ast.AsyncFor)):
            bind(stmt.target)
        elif isinstance(stmt, (ast.With, ast.AsyncWith)):
            for item in stmt.items:
                if item.optional_vars is not None:
                    bind(item.optional_vars)
        children(stmt)

    for statement in tree.body:
        visit(statement)
    return names, stars


def _static_all(tree: ast.Module) -> set[str] | None:
    result = None
    for stmt in tree.body:
        value = None
        targets = ()
        if isinstance(stmt, ast.Assign):
            value = stmt.value
            targets = stmt.targets
        elif isinstance(stmt, ast.AnnAssign) and stmt.value is not None:
            value = stmt.value
            targets = (stmt.target,)
        if value is None or not any(isinstance(t, ast.Name) and t.id == '__all__' for t in targets):
            continue
        if not isinstance(value, (ast.List, ast.Tuple, ast.Set)):
            return None
        elts = value.elts
        if not all(isinstance(e, ast.Constant) and isinstance(e.value, str) for e in elts):
            return None
        result = {e.value for e in elts}
    top_level = {id(stmt) for stmt in tree.body}

    def targets_all(target):
        return isinstance(target, ast.Name) and target.id == '__all__'

    def mutated(node):
        for child in ast.iter_child_nodes(node):
            if isinstance(child, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef, ast.Lambda)):
                continue
            if isinstance(child, ast.Assign):
                if id(child) not in top_level and any(targets_all(t) for t in child.targets):
                    return True
            elif isinstance(child, ast.AnnAssign):
                if id(child) not in top_level and targets_all(child.target):
                    return True
            elif isinstance(child, ast.AugAssign):
                if targets_all(child.target):
                    return True
            elif isinstance(child, ast.Call):
                func = child.func
                if (isinstance(func, ast.Attribute)
                        and func.attr in ('append', 'extend', 'remove', 'pop')
                        and isinstance(func.value, ast.Name)
                        and func.value.id == '__all__'):
                    return True
            if mutated(child):
                return True
        return False

    if mutated(tree):
        return None
    return result


def verify_engine_imports(ipa: Path) -> int:
    sources = {}
    packages: set[str] = set()
    with zipfile.ZipFile(ipa) as archive:
        names = archive.namelist()
        present = set(names)
        for name in names:
            parts = [p for p in name.split('/') if p]
            if len(parts) < 4 or parts[0] != 'Payload' or not parts[1].endswith('.app'):
                continue
            if parts[2] != 'engine_app' or not parts[-1].endswith('.py'):
                continue
            rel = parts[3:]
            stem = rel[-1][:-3]
            if len(rel) == 1:
                module = stem
                is_package = False
            else:
                package = '/'.join(['Payload', parts[1], 'engine_app', *rel[:-1]])
                is_package = f'{package}/__init__.py' in present
                if stem == '__init__' and is_package:
                    module = '.'.join(rel[:-1])
                else:
                    module = '.'.join([*rel[:-1], stem])
            if is_package and stem == '__init__':
                packages.add(module)
            sources[module] = archive.read(name)
    if not sources:
        raise RuntimeError('No Python modules found in engine_app')
    trees = {}
    for module, source in sorted(sources.items()):
        try:
            trees[module] = ast.parse(source, filename=module + '.py')
        except SyntaxError as exc:
            raise RuntimeError(f'Invalid Python in engine_app: {module}.py: {exc}') from None
    exports = {}
    star_sources = {}
    static_all = {}
    for module, tree in trees.items():
        names, stars = _scope_exports(tree)
        exports[module] = names
        star_sources[module] = stars
        static_all[module] = _static_all(tree)
    submodules: dict[str, set[str]] = {}
    for module in trees:
        parts = module.split('.')
        for i in range(len(parts) - 1, 0, -1):
            parent = '.'.join(parts[:i])
            if parent in exports:
                submodules.setdefault(parent, set()).add(parts[i])
    missing = []
    for module in trees:
        for level, name in star_sources[module]:
            source = _resolve_module(module, module in packages, level, name)
            if level > 0 and (source is None or source not in exports):
                missing.append(f'{module}: import * from {"." * level}{name or ""}')
    changed = True
    while changed:
        changed = False
        star_exports = {}
        for module in trees:
            explicit = static_all[module]
            if explicit is not None:
                star_exports[module] = explicit & (exports[module] | submodules.get(module, set()))
            else:
                star_exports[module] = {n for n in exports[module] if not n.startswith('_')}
        for module in trees:
            target = exports[module]
            for level, name in star_sources[module]:
                source = _resolve_module(module, module in packages, level, name)
                if source in exports and not star_exports[source] <= target:
                    target.update(star_exports[source])
                    changed = True
    for parent, subs in submodules.items():
        exports[parent].update(subs)
    checked = 0
    for module, tree in trees.items():
        fallback_imports = set()
        for node in ast.walk(tree):
            if not isinstance(node, ast.Try):
                continue
            catches = False
            for handler in node.handlers:
                exc_type = handler.type
                if isinstance(exc_type, ast.Tuple):
                    exc_names = [e.id for e in exc_type.elts if isinstance(e, ast.Name)]
                elif isinstance(exc_type, ast.Name):
                    exc_names = [exc_type.id]
                else:
                    exc_names = []
                if any(n in ('ImportError', 'ModuleNotFoundError', 'Exception') for n in exc_names):
                    catches = True
            if not catches:
                continue
            absolute_targets = set()
            for child in ast.walk(node):
                if isinstance(child, ast.Import):
                    absolute_targets.update(alias.name.split('.')[0] for alias in child.names)
                elif isinstance(child, ast.ImportFrom) and child.level == 0 and child.module:
                    absolute_targets.add(child.module)
            if not absolute_targets:
                continue
            for child in ast.walk(node):
                if not isinstance(child, ast.ImportFrom) or child.level == 0:
                    continue
                targets = {child.module.split('.')[0]} if child.module else {
                    alias.name for alias in child.names if alias.name != '*'}
                if targets & absolute_targets:
                    fallback_imports.add(id(child))
        for node in ast.walk(tree):
            if not isinstance(node, ast.ImportFrom) or id(node) in fallback_imports:
                continue
            resolved = _resolve_module(module, module in packages, node.level, node.module)
            if resolved not in exports:
                if node.level > 0:
                    display = resolved or ('.' * node.level + (node.module or ''))
                    for alias in node.names:
                        if alias.name == '*':
                            missing.append(f'{module}:{node.lineno} import * from {display}')
                        else:
                            missing.append(f'{module}:{node.lineno} {display}.{alias.name}')
                continue
            for alias in node.names:
                if alias.name == '*':
                    continue
                checked += 1
                if alias.name not in exports[resolved]:
                    missing.append(f'{module}:{node.lineno} {resolved}.{alias.name}')
    if missing:
        raise RuntimeError(f'Missing local engine_app imports: {missing[:10]}')
    if checked == 0:
        raise RuntimeError('No local engine_app imports checked')
    print('ENGINE_IMPORTS_OK', len(exports), checked, flush=True)
    return checked


def verify_adhoc_ipa(ipa: Path, target_app: Path) -> None:
    with zipfile.ZipFile(ipa) as archive:
        if archive.testzip() is not None:
            raise RuntimeError('Corrupt IPA zip entry')
        forbidden = []
        privacy = []
        for name in archive.namelist():
            parts = [p for p in name.split('/') if p]
            base = parts[-1] if parts else ''
            if (base == 'embedded.mobileprovision' or base.startswith('._')
                    or base == '.DS_Store' or '__MACOSX' in parts):
                forbidden.append(name)
            if any(pattern.search(name) for pattern in PRIVACY_PATTERNS):
                privacy.append(name)
            if base == 'Info.plist':
                raw = archive.read(name)
                texts = [raw.decode('utf-8', 'replace')]
                try:
                    texts.append(repr(plistlib.loads(raw)))
                except Exception:
                    pass
                if any(pattern.search(text) for pattern in PRIVACY_PATTERNS for text in texts):
                    privacy.append(name)
        if forbidden:
            raise RuntimeError(f'Forbidden entries in ad-hoc IPA: {forbidden[:5]}')
        if privacy:
            raise RuntimeError(f'Privacy data in ad-hoc IPA: {sorted(set(privacy))[:5]}')
    verify_engine_imports(ipa)
    for item in [target_app, *_collect_signables(target_app)]:
        dv = run(['codesign', '-dv', str(item)])
        dv_text = (dv.stderr + dv.stdout).decode('utf-8', 'replace')
        if 'Signature=adhoc' not in dv_text:
            raise RuntimeError('IPA app is not ad-hoc signed')
        if 'TeamIdentifier=not set' not in dv_text:
            raise RuntimeError('Ad-hoc IPA leaked a TeamIdentifier')
        ent = run(['codesign', '-d', '--entitlements', ':-', str(item)])
        ent_text = (ent.stderr + ent.stdout).decode('utf-8', 'replace')
        if 'get-task-allow' in ent_text:
            raise RuntimeError('Ad-hoc IPA carries get-task-allow')
    print('ADHOC_IPA_VERIFIED', flush=True)


def package_adhoc(app: Path, output: Path, work_parent: Path) -> Path:
    with tempfile.TemporaryDirectory(prefix='adhoc-', dir=work_parent) as tmp:
        payload = Path(tmp) / 'Payload'
        payload.mkdir(parents=True)
        target = payload / app.name
        shutil.copytree(app, target, symlinks=True)
        strip_mobileprovision(target)
        clean_payload(Path(tmp))
        xattr_cr(target)
        signables = _collect_signables(target)
        for item in signables:
            run(['codesign', '-f', '-s', '-', '--timestamp=none', str(item)])
        run(['codesign', '-f', '-s', '-', '--timestamp=none', str(target)])
        run(['codesign', '--verify', '--deep', '--strict', str(target)])
        print('ADHOC_DEEP_STRICT_OK', len(signables), flush=True)
        staged_ipa = Path(tmp) / 'adhoc.ipa'
        package_ipa(Path(tmp), staged_ipa, announce=False)
        verify_adhoc_ipa(staged_ipa, target)
        output.parent.mkdir(parents=True, exist_ok=True)
        tmp_out = None
        try:
            with tempfile.NamedTemporaryFile(
                    prefix='.tmp-', suffix='.ipa', dir=output.parent, delete=False) as handle:
                tmp_out = Path(handle.name)
            shutil.copyfile(staged_ipa, tmp_out)
            os.replace(tmp_out, output)
            tmp_out = None
        finally:
            if tmp_out is not None:
                try:
                    tmp_out.unlink()
                except FileNotFoundError:
                    pass
        print('IPA', output, output.stat().st_size, sha(output), flush=True)
        return output


def _valid_identities(keychain: Path) -> dict[str, str]:
    output = run(['security', 'find-identity', '-v', '-p', 'codesigning', str(keychain)]).stdout
    identities = {}
    for line in output.decode('utf-8', 'replace').splitlines():
        match = re.search(r'\b([0-9A-F]{40})\b\s+"([^"]+)"', line)
        if match and 'REVOKED' not in line:
            identities[match.group(1).upper()] = match.group(2)
    return identities


def _device_active(conn: dict) -> bool:
    if conn.get('pairingState') != 'paired':
        return False
    tunnel = conn.get('tunnelState')
    if tunnel in ('connected', 'available'):
        return True
    # Older devicectl output may omit tunnelState while transportType exists.
    return not tunnel and bool(conn.get('transportType'))


def _selected_device(device_name: str | None) -> tuple[str, str, str]:
    with tempfile.TemporaryDirectory() as tmp:
        path = Path(tmp) / 'devices.json'
        run(['xcrun', 'devicectl', 'list', 'devices', '--json-output', str(path)])
        devices = json.loads(path.read_bytes()).get('result', {}).get('devices', [])
    candidates = []
    for device in devices:
        conn = device.get('connectionProperties') or {}
        if not _device_active(conn):
            continue
        props = device.get('hardwareProperties') or {}
        dp = device.get('deviceProperties') or {}
        if props.get('platform') != 'iOS':
            continue
        if device_name and device_name not in (dp.get('name'), props.get('marketingName')):
            continue
        udid = props.get('udid')
        identifier = device.get('identifier')
        resolved_name = dp.get('name') or props.get('marketingName') or ''
        if udid and identifier:
            candidates.append((udid, identifier, resolved_name))
    if not candidates:
        raise RuntimeError('No matching connected test device')
    if len(candidates) > 1:
        raise RuntimeError('Multiple connected test devices match; specify --device-name')
    return candidates[0]


def _select_profile(profiles_dir: Path, identities: dict[str, str], hardware_udid: str):
    now = datetime.datetime.now(datetime.timezone.utc)
    candidates = []
    for profile in sorted(profiles_dir.glob('*.mobileprovision')):
        decoded = run(['security', 'cms', '-D', '-i', str(profile)], check=False)
        if decoded.returncode != 0:
            continue
        try:
            data = plistlib.loads(decoded.stdout)
        except Exception:
            continue
        expires = data.get('ExpirationDate')
        if expires is None:
            continue
        if expires.tzinfo is None:
            expires = expires.replace(tzinfo=datetime.timezone.utc)
        if expires <= now:
            continue
        entitlements = data.get('Entitlements') or {}
        app_id = str(entitlements.get('application-identifier') or '')
        team_prefix, sep, suffix = app_id.partition('.')
        if sep != '.' or not team_prefix:
            continue
        if suffix == BUNDLE:
            exact = True
        elif suffix == '*':
            exact = False
        else:
            continue
        if hardware_udid not in (data.get('ProvisionedDevices') or []):
            continue
        for certificate in (data.get('DeveloperCertificates') or []):
            digest = hashlib.sha1(certificate).hexdigest().upper()
            if digest in identities:
                team = (entitlements.get('com.apple.developer.team-identifier')
                        or (data.get('TeamIdentifier') or [None])[0])
                if not team or team != team_prefix:
                    continue
                concrete = dict(entitlements)
                concrete['application-identifier'] = f'{team_prefix}.{BUNDLE}'
                if concrete['application-identifier'] != f'{team_prefix}.{BUNDLE}':
                    raise RuntimeError('Provisioning profile application identifier mismatch')
                key = (0 if exact else 1, -expires.timestamp())
                candidates.append((key, profile, digest, concrete, team))
                break
    if not candidates:
        raise RuntimeError('No valid provisioning profile for the selected device')
    _, profile, digest, concrete, team = sorted(candidates, key=lambda c: c[0])[0]
    return profile, digest, concrete, team


def _keychain_password() -> str:
    pass_file = os.environ.get('EXVKR_KEYCHAIN_PASS_FILE')
    if not pass_file:
        raise RuntimeError('EXVKR_KEYCHAIN_PASS_FILE is not set')
    path = Path(pass_file).expanduser()
    if not path.is_file():
        raise RuntimeError('EXVKR_KEYCHAIN_PASS_FILE does not exist')
    password = path.read_text(encoding='utf-8').rstrip('\r\n')
    if not password:
        raise RuntimeError('EXVKR_KEYCHAIN_PASS_FILE is empty')
    return password


def unlock_keychain(keychain: Path, password: str) -> None:
    import ctypes
    Security = ctypes.CDLL('/System/Library/Frameworks/Security.framework/Security')
    CoreFoundation = ctypes.CDLL(
        '/System/Library/Frameworks/CoreFoundation.framework/CoreFoundation')
    CoreFoundation.CFRelease.argtypes = [ctypes.c_void_p]
    CoreFoundation.CFRelease.restype = None
    Security.SecKeychainOpen.argtypes = [ctypes.c_char_p, ctypes.POINTER(ctypes.c_void_p)]
    Security.SecKeychainOpen.restype = ctypes.c_int32
    Security.SecKeychainUnlock.argtypes = [ctypes.c_void_p, ctypes.c_uint32, ctypes.c_void_p, ctypes.c_bool]
    Security.SecKeychainUnlock.restype = ctypes.c_int32
    Security.SecKeychainSetUserInteractionAllowed.argtypes = [ctypes.c_bool]
    Security.SecKeychainSetUserInteractionAllowed.restype = ctypes.c_int32
    ref = ctypes.c_void_p()
    rc = Security.SecKeychainOpen(str(keychain).encode('utf-8'), ctypes.byref(ref))
    if rc != 0 or not ref.value:
        raise RuntimeError(f'SecKeychainOpen failed rc={rc}')
    try:
        Security.SecKeychainSetUserInteractionAllowed(False)
        raw = password.encode('utf-8')
        buf = ctypes.create_string_buffer(raw, len(raw))
        try:
            rc = Security.SecKeychainUnlock(
                ref, len(raw), ctypes.cast(buf, ctypes.c_void_p), True)
        finally:
            ctypes.memset(buf, 0, len(raw))
        if rc != 0:
            raise RuntimeError(f'SecKeychainUnlock failed rc={rc}')
    finally:
        if ref.value:
            CoreFoundation.CFRelease(ref)


def dev_sign(app: Path, keychain: Path, device_name: str | None):
    password = _keychain_password()
    identities = _valid_identities(keychain)
    if not identities:
        raise RuntimeError('No valid code-signing identity')
    hardware_udid, identifier, resolved_device_name = _selected_device(device_name)
    profiles_dir = Path.home() / 'Library/Developer/Xcode/UserData/Provisioning Profiles'
    profile, certificate, entitlements, team = _select_profile(profiles_dir, identities, hardware_udid)
    secrets = (password, hardware_udid, identifier, resolved_device_name, device_name or '',
               team, identities.get(certificate, ''), certificate)
    clean_payload(app)
    strip_mobileprovision(app)
    xattr_cr(app)
    shutil.copyfile(profile, app / 'embedded.mobileprovision')
    with tempfile.TemporaryDirectory() as tmp:
        ent_path = Path(tmp) / 'entitlements.plist'
        ent_path.write_bytes(plistlib.dumps(entitlements))
        unlocked = False
        try:
            unlock_keychain(keychain, password)
            unlocked = True
            signables = _collect_signables(app)
            for item in signables:
                run(['codesign', '--keychain', str(keychain), '-f', '-s', certificate,
                     '--timestamp=none', str(item)], secrets=secrets)
            run(['codesign', '--keychain', str(keychain), '-f', '-s', certificate,
                 '--timestamp=none', '--entitlements', str(ent_path), str(app)], secrets=secrets)
        finally:
            if unlocked:
                run(['security', 'lock-keychain', str(keychain)], check=False)
    run(['codesign', '--verify', '--deep', '--strict', str(app)], secrets=secrets)
    print('DEV_DEEP_STRICT_OK', len(signables), flush=True)
    return hardware_udid, identifier, secrets


def install_once(app: Path, identifier: str, secrets=()) -> None:
    # devicectl "install app" only installs the bundle. It does not launch the
    # app (no --launch flag) and we never call `devicectl process launch`.
    # Exactly one invocation, no retry.
    cmd = ['xcrun', 'devicectl', 'device', 'install', 'app', '--device', identifier, str(app)]
    if 'launch' in cmd or '--launch' in cmd:
        raise RuntimeError('devicectl install must never launch the app')
    result = run(cmd, check=False, secrets=secrets, timeout=300)
    output = _redact((result.stdout + result.stderr).decode('utf-8', 'replace'), (*secrets, identifier))
    print('INSTALL_RC', result.returncode, output[-500:].replace('\n', ' | '), flush=True)
    if result.returncode:
        raise RuntimeError('Installing the developer build failed')


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('root', type=Path, help='Mac build root with stage/ and py_ios/')
    parser.add_argument('out', type=Path, help='Scratch output directory')
    parser.add_argument('--base-ipa', type=Path, default=os.environ.get('EXVKR_BASE_IPA') or None,
                        help='Original 271 IPA (default: EXVKR_BASE_IPA)')
    parser.add_argument('--output', type=Path, default=os.environ.get('EXVKR_OUTPUT_IPA') or None,
                        help='Ad-hoc IPA output path (default: EXVKR_OUTPUT_IPA)')
    parser.add_argument('--dev-sign', action='store_true', help='Also make a developer-signed build')
    parser.add_argument('--install', action='store_true', help='Install the developer build once')
    parser.add_argument('--device-name', help='Device name or marketing name used to select the connected test device')
    parser.add_argument('--keychain', type=Path,
                        default=Path.home() / 'Library/Keychains/login.keychain-db')
    args = parser.parse_args(argv)
    root = args.root.expanduser().resolve()
    out = args.out.expanduser().resolve()
    out.mkdir(parents=True, exist_ok=True)
    base_ipa = (args.base_ipa or (root / 'dist/ExviusKR-v0.3.1.ipa'))
    base_ipa = Path(base_ipa).expanduser().resolve()
    output = Path(args.output or (out / 'ExviusKR-v0.3.1-wave7-adhoc.ipa')).expanduser().resolve()

    if output == base_ipa:
        raise ValueError('Output IPA must not overwrite read-only base IPA')
    check_base_ipa(base_ipa)
    temp_dirs: set[Path] = set()
    try:
        app = build(root, out, ipa=base_ipa)
        probe_work = app.parent.parent.resolve()
        if probe_work.parent != out or not probe_work.name.startswith('probe-'):
            raise RuntimeError('Unexpected probe work directory')
        if (probe_work in (out, root, base_ipa, output)
                or output.is_relative_to(probe_work)):
            raise RuntimeError('Refusing to clean unsafe probe work directory')
        temp_dirs.add(probe_work)
        built_dylib = verify_dylib(app)
        with tempfile.TemporaryDirectory(prefix='stage-', dir=out) as tmp:
            work = Path(tmp)
            temp_dirs.add(work)
            staged_app_dir = work / 'app'
            staged_app_dir.mkdir()
            shutil.copytree(app, staged_app_dir / app.name, symlinks=True)
            target_app = staged_app_dir / app.name
            replace_dylib(target_app, built_dylib)
            package_adhoc(target_app, output, work)
            if args.dev_sign or args.install:
                dev_app = work / 'dev' / app.name
                shutil.copytree(target_app, dev_app, symlinks=True)
                replace_dylib(dev_app, built_dylib)
                _, identifier, secrets = dev_sign(dev_app, args.keychain.expanduser(), args.device_name)
                print('DEV_SIGNED', flush=True)
                if args.install:
                    install_once(dev_app, identifier, secrets=secrets)
        print('PACKAGE_DONE', output, flush=True)
    finally:
        for path in sorted(temp_dirs, key=lambda p: len(p.parts), reverse=True):
            if path.exists():
                shutil.rmtree(path)
            if path.exists():
                raise RuntimeError(f'Temporary path not cleaned: {path}')
        print('TEMP_CLEANUP_OK', flush=True)


if __name__ == '__main__':
    main()
