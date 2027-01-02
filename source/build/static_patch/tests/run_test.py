#!/usr/bin/env python
import argparse
import os
import subprocess
import sys
import zipfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
SP = HERE.parent
ROOT = HERE.parents[2]
SRC = SP / 'src'
BUILD = ROOT / 'build/out/static_patch_test'
GEN = ROOT / 'build/out/static_patch_common/gen'
APK = ROOT / 'build/out/jp_offline/orig/split_config.arm64_v8a.apk'
TARGET = 'aarch64-linux-android21'
NDK = Path(os.environ.get('LOCALAPPDATA', str(Path.home() / 'AppData/Local'))) / \
    'Android/Sdk/ndk/28.2.13676358/toolchains/llvm/prebuilt/windows-x86_64/bin'
CLANGXX = NDK / 'clang++.exe'
DEFAULT_SERIAL = '127.0.0.1:16416'
REMOTE = '/data/local/tmp/exvkr_test'
EXE = 'exvkr_test'
LIBCXX_REMOTE_NAME = 'libc++_shared.so'


def run(cmd, **kw):
    print('$', ' '.join(str(c) for c in cmd)[:220], flush=True)
    return subprocess.run([str(c) for c in cmd], **kw)


def build():
    BUILD.mkdir(parents=True, exist_ok=True)
    if not (GEN / 'exvkr_icon_fallback.h').exists():
        sys.exit(f'error: {GEN / "exvkr_icon_fallback.h"} missing; run\n'
                 '  python -I -X utf8 build/static_patch/build_static_patch.py --only jp_offline '
                 '--out build/out/static_patch_common\nfirst.')

    objs = []
    for src, lang, extra in [
        (SP / 'src' / 'json.c', 'c', []),
        (SP / 'src' / 'common.c', 'c', []),
        (HERE / 'test_common.cpp', 'c++', ['-std=c++17']),
    ]:
        obj = BUILD / (src.stem + '.o')
        run([CLANGXX, f'--target={TARGET}', '-O1', '-g', '-Wall', '-Wextra', '-Werror',
             '-I', SRC, '-I', GEN, '-x', lang, '-c', src, '-o', obj, *extra], check=True)
        objs.append(obj)

    exe = BUILD / EXE
    run([CLANGXX, f'--target={TARGET}', '-o', exe, *objs], check=True)
    return exe


def extract_libcxx():
    dst = BUILD / LIBCXX_REMOTE_NAME
    with zipfile.ZipFile(APK) as z:
        data = z.read('lib/arm64-v8a/' + LIBCXX_REMOTE_NAME)
    dst.write_bytes(data)
    print(f'libc++_shared.so: {len(data)} bytes from {APK.name}')
    return dst


def adb(serial, *args, check=True):
    return run(['adb', '-s', serial, *args], check=check,
               stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True)


def _list_adb_devices():
    out = subprocess.run(['adb', 'devices'], stdout=subprocess.PIPE, text=True, check=True).stdout
    return [line.split('\t')[0] for line in out.splitlines()[1:] if '\tdevice' in line]


def pick_serial(wanted):
    devices = _list_adb_devices()
    if wanted in devices:
        return wanted
    if wanted == DEFAULT_SERIAL:
        subprocess.run(['adb', 'connect', DEFAULT_SERIAL],
                       stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, check=False)
        devices = _list_adb_devices()
        if wanted in devices:
            return wanted
    print(f'error: {wanted} not attached (devices: {devices})', file=sys.stderr)
    sys.exit(1)


def run_speed_node_test():
    src = HERE / 'test_jp_battle_speed_node.c'
    candidates = []
    for base in (os.environ.get('ProgramFiles', r'C:\Program Files'),
                 os.environ.get('ProgramFiles(x86)', r'C:\Program Files (x86)')):
        candidates += sorted(Path(base).glob(
            r'Microsoft Visual Studio/2022/*/VC/Auxiliary/Build/vcvars64.bat'))
    if candidates:
        exe = BUILD / 'test_jp_battle_speed_node.exe'
        obj = BUILD / 'test_jp_battle_speed_node.obj'
        cmd = (f'call "{candidates[0]}" >nul && cl /nologo /std:c11 /W4 /WX '
               f'/Fe:"{exe}" /Fo:"{obj}" "{src}"')
        print('$', cmd[:220], flush=True)
        r = subprocess.run(cmd, shell=True)
        obj.unlink(missing_ok=True)
        if r.returncode != 0:
            sys.exit(f'error: speed node test compile failed ({r.returncode})')
        r = run([exe], check=False)
        if r.returncode != 0:
            sys.exit(f'error: speed node test failed ({r.returncode})')
        return exe
    cc = NDK / 'clang.exe'
    exe = BUILD / 'test_jp_battle_speed_node'
    run([cc, f'--target={TARGET}', '-O1', '-Wall', '-Wextra', '-Werror',
         src, '-o', exe], check=True)
    print('note: vcvars64.bat not found; speed node test cross-compiled only', flush=True)
    return exe


def run_minimap_chest_test():
    BUILD.mkdir(parents=True, exist_ok=True)
    src = HERE / 'test_minimap_chest.c'
    candidates = []
    for base in (os.environ.get('ProgramFiles', r'C:\Program Files'),
                 os.environ.get('ProgramFiles(x86)', r'C:\Program Files (x86)')):
        candidates += sorted(Path(base).glob(
            r'Microsoft Visual Studio/2022/*/VC/Auxiliary/Build/vcvars64.bat'))
    if candidates:
        for label, extra in (('android', ''), ('apple', '/D__APPLE__ ')):
            exe = BUILD / f'test_minimap_chest_{label}.exe'
            obj = BUILD / f'test_minimap_chest_{label}.obj'
            cmd = (f'call "{candidates[0]}" >nul 2>nul && cl /nologo /utf-8 /std:c11 /W4 /WX {extra}'
                   f'/I "{SRC}" /I "{HERE / "mock_inc"}" '
                   f'/Fe:"{exe}" /Fo:"{obj}" "{src}"')
            print('$', cmd[:220], flush=True)
            r = subprocess.run(cmd, shell=True)
            obj.unlink(missing_ok=True)
            if r.returncode != 0:
                sys.exit(f'error: minimap chest test ({label}) compile failed ({r.returncode})')
            r = run([exe], check=False)
            if r.returncode != 0:
                sys.exit(f'error: minimap chest test ({label}) failed ({r.returncode})')
        return exe
    cc = NDK / 'clang.exe'
    exe = BUILD / 'test_minimap_chest'
    run([cc, f'--target={TARGET}', '-O1', '-Wall', '-Wextra', '-Werror',
         '-I', SRC, '-I', HERE / 'mock_inc', src, '-o', exe], check=True)
    print('note: vcvars64.bat not found; minimap chest test cross-compiled only', flush=True)
    return exe


def run_host_tests():
    BUILD.mkdir(parents=True, exist_ok=True)
    run_marquee_test()
    run_minimap_chest_test()
    run_speed_node_test()
    cc = NDK / 'clang.exe'
    exe = BUILD / 'test_crash_guards_shop_currency'
    run([cc, f'--target={TARGET}', '-O1', '-Wall', '-Wextra', '-Werror',
         '-Wno-macro-redefined', '-I', SRC, '-I', ROOT / 'build/out/static_patch/gen',
         HERE / 'test_crash_guards_shop_currency.c', '-o', exe], check=True)
    exe = BUILD / 'test_crash_guards_battle_bg'
    run([cc, f'--target={TARGET}', '-O1', '-Wall', '-Wextra', '-Werror',
         '-Wno-macro-redefined', '-I', SRC, '-I', ROOT / 'build/out/static_patch/gen',
         HERE / 'test_crash_guards_battle_bg.c', '-o', exe], check=True)
    exe = BUILD / 'test_crash_guards_uul_update_user_unit_info'
    run([cc, f'--target={TARGET}', '-O1', '-Wall', '-Wextra', '-Werror',
         '-Wno-macro-redefined', '-I', SRC, '-I', ROOT / 'build/out/static_patch/gen',
         HERE / 'test_crash_guards_uul_update_user_unit_info.c', '-o', exe], check=True)
    return exe


def run_marquee_test():
    BUILD.mkdir(parents=True, exist_ok=True)
    src = HERE / 'test_jp_label_marquee.c'
    candidates = []
    for base in (os.environ.get('ProgramFiles', r'C:\Program Files'),
                 os.environ.get('ProgramFiles(x86)', r'C:\Program Files (x86)')):
        candidates += sorted(Path(base).glob(
            r'Microsoft Visual Studio/2022/*/VC/Auxiliary/Build/vcvars64.bat'))
    if candidates:
        exe = BUILD / 'test_jp_label_marquee.exe'
        obj = BUILD / 'test_jp_label_marquee.obj'
        cmd = (f'call "{candidates[0]}" >nul && cl /nologo /std:c11 /W4 /WX '
               f'/Fe:"{exe}" /Fo:"{obj}" "{src}"')
        print('$', cmd[:220], flush=True)
        r = subprocess.run(cmd, shell=True)
        obj.unlink(missing_ok=True)
        if r.returncode != 0:
            sys.exit(f'error: marquee test compile failed ({r.returncode})')
        r = run([exe], check=False)
        if r.returncode != 0:
            sys.exit(f'error: marquee test failed ({r.returncode})')
        return exe
    cc = NDK / 'clang.exe'
    exe = BUILD / 'test_jp_label_marquee'
    run([cc, f'--target={TARGET}', '-O1', '-Wall', '-Wextra', '-Werror',
         src, '-o', exe], check=True)
    print('note: vcvars64.bat not found; marquee test cross-compiled only', flush=True)
    return exe


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--serial', default=DEFAULT_SERIAL)
    ap.add_argument('--host', action='store_true')
    ap.add_argument('--marquee', action='store_true')
    args = ap.parse_args()
    if args.marquee:
        run_marquee_test()
        return
    if args.host:
        run_host_tests()
        return
    run_host_tests()
    serial = pick_serial(args.serial)

    exe = build()
    libcxx = extract_libcxx()

    adb(serial, 'shell', f'mkdir -p {REMOTE}')
    adb(serial, 'push', exe, f'{REMOTE}/{EXE}')
    adb(serial, 'push', libcxx, f'{REMOTE}/{LIBCXX_REMOTE_NAME}')
    adb(serial, 'shell', f'chmod 755 {REMOTE}/{EXE}')

    r = adb(serial, 'shell', f'cd {REMOTE} && LD_LIBRARY_PATH={REMOTE} ./{EXE}', check=False)
    out = r.stdout or ''
    print(out)
    tail = out.strip().splitlines()[-3:]
    print('--- last lines ---')
    for line in tail:
        print(line)
    if 'RESULT:' not in out or '0 failed' not in out:
        print('TEST RESULT: FAIL (did not see "RESULT: N passed, 0 failed")')
        return 1
    print('TEST RESULT: PASS')
    return 0


if __name__ == '__main__':
    sys.exit(main())
