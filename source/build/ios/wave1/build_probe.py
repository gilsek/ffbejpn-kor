"""macOS only. Build a disposable, unsigned diagnostic .app from the approved IPA."""
import argparse
import hashlib
import json
import os
import plistlib
import shutil
import subprocess
import tempfile
from pathlib import Path

from instrument import prepare
from master267 import patched_image
from wave5_sites import patched_image as wave5_image
from wave6_sites import patched_image as wave6_image

# Stage 2 pin: sha256 of the clean v0.3.1 (271) release IPA (fill after build).
# The v0.3.0 value was d5795586262ebc429d3b54ba118f92cc74cc029b63292b0f91949c1046fc71ee.
SHA271 = '83df12cfc196dc1f2d47150d9cb162824a9c3c592a180ecb830d5430ecd2818e'
BUNDLE = 'com.exvius.jpkorean.app'
# iOS skips jp_fast_decode as android_only, and jp_fast_decode_rows.c clashes with Wave 7 mst_rows.c / mst_frames.c (8 mst_* symbols).
ANDROID_ONLY_C = frozenset({'jp_fast_decode_native.c', 'jp_fast_decode_rows.c'})


def check_translations(engine):
    # Lazy lookups are limited to immutable files from the verified release.
    for kind, count in [('names', 5171), ('skills', 17886)]:
        data = json.loads((engine / f'jp_monster_{kind}_ko.json').read_text(encoding='utf-8'))
        if not isinstance(data, dict) or len(data) != count:
            raise ValueError(f'Unexpected 271 {kind} catalogue')


def build(root, out, wave2=False, fast_startup=False, wave3=False, wave3b=False, wave4=None, wave5=False,
          wave6=False, wave7=False, ipa=None):
    root = Path(root)
    out = Path(out)
    if wave7:
        if fast_startup or wave4 is not None:
            raise ValueError('Use --wave7 alone to preserve all four logo sequences')
        wave6 = True
        wave5 = True
        wave4 = 'fast'
    else:
        wave5 = wave5 or wave6
        if wave5:
            if fast_startup or wave4 is not None:
                raise ValueError('Use --wave5 alone to preserve all four logo sequences')
            wave4 = 'fast'
    ipa = Path(ipa) if ipa else (root / 'dist/ExviusKR-v0.3.1.ipa')
    if SHA271 is None:
        raise ValueError('271 base IPA hash pin not recorded yet; set SHA271 after clean v0.3.1 (271) IPA build')
    with ipa.open('rb') as f:
        sha = hashlib.file_digest(f, 'sha256').hexdigest()
    if sha != SHA271:
        raise ValueError('Expected the original 271 IPA')
    out.mkdir(parents=True, exist_ok=True)
    work = Path(tempfile.mkdtemp(prefix='probe-', dir=out))
    try:
        print('work', work.name, flush=True)
        src = work / 'src'
        shutil.copytree(root / 'stage/src', src)
        subprocess.run(['ditto', '-x', '-k', ipa, work], check=True)
        app, = (work / 'Payload').glob('*.app')
        info = plistlib.loads((app / 'Info.plist').read_bytes())
        if info['CFBundleIdentifier'] != BUNDLE or str(info['CFBundleVersion']) != '271' or info['CFBundleShortVersionString'] != '0.3.1':
            raise ValueError('Unexpected bundle or version')
        if wave3b or wave4 is not None:
            check_translations(app / 'engine_app')
        extra = []
        # Xcode's 27.2 libc++ supports iOS 15 or later. Restrict only these
        # private C++ diagnostics and advertise the same floor in the bundle.
        minimum = '15.0' if wave4 is not None else '13.0'
        deployment = f'-miphoneos-version-min={minimum}'
        if wave4 is not None:
            if wave4 not in ('profile', 'fast') or info['CFBundleExecutable'] != 'FF EXVIUS':
                raise ValueError('Unexpected 271 master probe')
            main = app / info['CFBundleExecutable']
            if wave7:
                from wave7_sites import patched_image as wave7_image
                image = wave7_image(main.read_bytes())
            else:
                image = (wave6_image if wave6 else wave5_image if wave5 else patched_image)(main.read_bytes())
        if wave7:
            from wave7_instrument import prepare as prepare_fn
        else:
            prepare_fn = prepare
        prepare_fn(src, app / 'engine_app', wave2=wave2, fast_startup=fast_startup,
                   wave3=wave3, wave3b=wave3b, wave4=wave4 is not None, wave5=wave5, wave6=wave6)
        if wave4 is not None:
            obj = work / 'ios_wave4_rows.o'
            subprocess.run([
                'xcrun', '-sdk', 'iphoneos', 'clang++', '-arch', 'arm64', '-std=c++17',
                deployment, '-O2', '-Wall', '-Werror', '-fvisibility=hidden',
                '-c', src / 'ios_wave4_rows.cpp', '-o', obj,
            ], cwd=work, check=True)
            extra = [f'-DW4_ACCELERATE={int(wave4 == "fast")}', obj, '-lc++']
        if wave5:
            native = work / 'ios_wave5.o'
            subprocess.run([
                'xcrun', '-sdk', 'iphoneos', 'clang++', '-arch', 'arm64', '-std=c++17',
                deployment, '-fobjc-arc', '-O2', '-Wall', '-Werror', '-fvisibility=hidden',
                *(['-DWAVE6=1'] if wave6 else []),
                *(['-DWAVE7=1'] if wave7 else []), '-c', src / 'ios_wave5.mm', '-o', native,
            ], cwd=work, check=True)
            extra.extend(['-DWAVE5=1', native])
        if wave6:
            split = work / 'ios_wave6.o'
            if wave7:
                wave6_cmd = [
                    'xcrun', '-sdk', 'iphoneos', 'clang++', '-arch', 'arm64', '-std=c++17',
                    deployment, '-O2', '-Wall', '-Werror', '-fvisibility=hidden',
                    '-DWAVE6=1', '-DWAVE7=1', '-x', 'objective-c++', '-fobjc-arc',
                    '-c', src / 'ios_wave6.cpp', '-o', split,
                ]
            else:
                wave6_cmd = [
                    'xcrun', '-sdk', 'iphoneos', 'clang++', '-arch', 'arm64', '-std=c++17',
                    deployment, '-O2', '-Wall', '-Werror', '-fvisibility=hidden',
                    '-DWAVE6=1', '-c', src / 'ios_wave6.cpp', '-o', split,
                ]
            subprocess.run(wave6_cmd, cwd=work, check=True)
            extra.extend(['-DWAVE6=1', split])
        if wave7:
            extra.append('-DWAVE7=1')
        xcf = Path(os.environ.get('EXVKR_PY_IOS') or (root / 'py_ios')) / 'Python.xcframework/ios-arm64'
        dylib = app / 'Frameworks/libexvkr_ios.dylib'
        frameworks = ('Foundation', 'UIKit', 'WebKit', 'CoreGraphics', 'QuartzCore', 'Python')
        subprocess.run([
            'xcrun', '-sdk', 'iphoneos', 'clang', '-arch', 'arm64', '-dynamiclib',
            '-fobjc-arc', '-O2', '-Wall', '-Werror', '-fvisibility=hidden',
            deployment, '-I', src, '-I', src / 'gen',
            '-I', xcf / 'include/python3.12', '-F', xcf,
            *(x for f in frameworks for x in ('-framework', f)), '-lz',
            '-Wl,-rpath,@executable_path/Frameworks', '-Wl,-rpath,@loader_path',
            '-install_name', '@executable_path/Frameworks/libexvkr_ios.dylib',
            *(p for ext in ('*.c', '*.S', '*.m') for p in sorted(src.glob(ext)) if p.name not in ANDROID_ONLY_C),
            *extra, '-o', dylib,
        ], cwd=work, check=True)
        if wave4 is not None:
            main.write_bytes(image)
            info['MinimumOSVersion'] = minimum
            (app / 'Info.plist').write_bytes(plistlib.dumps(info, fmt=plistlib.FMT_BINARY, sort_keys=False))
        return app
    except BaseException:
        shutil.rmtree(work, ignore_errors=True)
        raise


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('root', type=Path, help='Mac build root with stage and py_ios (or EXVKR_PY_IOS)')
    parser.add_argument('out', type=Path, help='Existing scratch directory')
    parser.add_argument('--ipa', type=Path, default=os.environ.get('EXVKR_BASE_IPA') or None,
                        help='Original 271 IPA (default: EXVKR_BASE_IPA or root/dist/ExviusKR-v0.3.1.ipa)')
    parser.add_argument('--wave2', action='store_true', help='Skip the failed CoW pass only when cryptography is absent')
    parser.add_argument('--fast-startup', action='store_true',
                        help='Include Wave 2 and shorten only the four pre-title StartupScene actions')
    parser.add_argument('--wave3', action='store_true',
                        help='Include Wave 2 and reuse unchanged master digests within one process')
    parser.add_argument('--wave3b', action='store_true',
                        help='Include Wave 3A, verify no-op inventory checks and defer bundled translations')
    group = parser.add_mutually_exclusive_group()
    group.add_argument('--wave4-profile', action='store_const', const='profile', dest='wave4',
                       help='Include Wave 3B and observe 268 master loads without changing their behavior')
    group.add_argument('--wave4', action='store_const', const='fast', dest='wave4',
                       help='Include profiling, shorten the normal wait and batch ability line reads')
    group.add_argument('--wave5', action='store_true',
                       help='Preserve logo actions, verify disk proofs and prefetch common master data')
    group.add_argument('--wave6', action='store_true',
                       help='Include Wave 5 and return to Cocos between main-thread master batches')
    group.add_argument('--wave7', action='store_true',
                       help='Include Wave 6 and apply the Wave 7 loader, parser and cache changes')
    args = parser.parse_args()
    print(build(args.root.resolve(), args.out.resolve(), wave2=args.wave2,
                fast_startup=args.fast_startup, wave3=args.wave3, wave3b=args.wave3b, wave4=args.wave4,
                wave5=args.wave5, wave6=args.wave6, wave7=args.wave7, ipa=args.ipa))
