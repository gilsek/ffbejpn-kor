#!/usr/bin/env python
"""Build the libexvkr common unit tests with the NDK and run them on the tablet.

    python -I -X utf8 build/static_patch/tests/run_test.py

Compiles tests/test_common.cpp (C++) plus src/json.c and src/common.c (C, so clang++ is told -x c),
pushes the binary and the game's own libc++_shared.so (from build/out/jp_offline/orig/split_config.arm64_v8a.apk)
to /data/local/tmp/exvkr_test/, and runs it with LD_LIBRARY_PATH pointing there.

Output artefacts go to build/out/static_patch_test/. Nothing else on the device is touched (no app install,
no /data/local/tmp/ffbe).
"""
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
DEFAULT_SERIAL = 'adb-HA261BB2-spJg9u._adb-tls-connect._tcp'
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


def pick_serial(wanted):
    out = subprocess.run(['adb', 'devices'], stdout=subprocess.PIPE, text=True, check=True).stdout
    devices = [line.split('\t')[0] for line in out.splitlines()[1:] if '\tdevice' in line]
    if wanted in devices:
        return wanted
    if len(devices) == 1:
        print(f'note: serial {wanted} not attached; using {devices[0]}')
        return devices[0]
    sys.exit(f'error: {wanted} not attached (devices: {devices})')


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--serial', default=DEFAULT_SERIAL)
    args = ap.parse_args()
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
