"""Run the same synthetic loader cases under libc++ on Windows and Apple Silicon."""
import os
from pathlib import Path
import subprocess
import sys
import tempfile

CASES = """ok post frames cache_hit open header version body trailer cache_disabled begin_boundary
apply_error legacy_error decode_error read_error multi_error nested_cancel nested_step exception
error hide destroy exit legacy_cancel rebuild free setter manager node tree changed_version scene current
generation response state invalid_leave wrong_manager same_version different_scene
reuse_done inactive_destroy nested_setter nested_rebuild nested_free rebuild_exit release_destroy
release_free manager_vt free_reuse legacy_exception legacy_rebuild post_rebuild""".split()


def flags(mode):
    if mode == 'sanitize':
        return ['-fsanitize=address,undefined', '-fno-omit-frame-pointer', '-fno-sanitize-recover=all']
    if mode == 'tsan':
        return ['-fsanitize=thread', '-fno-omit-frame-pointer']
    return []


def run(mode='plain'):
    source = Path(__file__).resolve().parent
    with tempfile.TemporaryDirectory() as temp:
        root = Path(temp)
        exe = root / ('test.exe' if os.name == 'nt' else 'test')
        common = ['-Wall', '-Wextra', '-Werror', '-O2', *flags(mode)]
        obj = root / 'w4.o'
        subprocess.run(['clang', *common, '-std=c11', '-DWAVE6=1', '-DWAVE5=1', '-DW4_ACCELERATE=1',
                        '-c', source / 'ios_wave4.c', '-o', obj], cwd=root, check=True)
        extra = ['-static'] if os.name == 'nt' else []
        subprocess.run(['clang', '--driver-mode=g++', '-std=c++17', '-stdlib=libc++', *common, *extra,
                        source / 'test_wave6_native.cpp', obj, '-o', exe], cwd=root, check=True)
        for case in CASES:
            result = subprocess.run([exe, case, root / 'fixture.i'], cwd=root, check=True,
                                    stdout=subprocess.PIPE, text=True, timeout=30)
            assert result.stdout.strip() == 'W6_NATIVE_OK ' + case
    print(f'W6_NATIVE_OK cases={len(CASES)} mode={mode}')


if __name__ == '__main__':
    run('sanitize' if '--sanitize' in sys.argv else 'tsan' if '--tsan' in sys.argv else 'plain')
