"""Exercise the instrumented Objective-C++ adapter using the 267 host map."""
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
from verify_wave6_native import flags
from wave7_instrument import HERE, native


def run(mode):
    with tempfile.TemporaryDirectory() as temp:
        root = Path(temp)
        def call(*args):
            subprocess.run(args, check=True, cwd=root, timeout=100)
        for name in ('test_wave7_adapter.mm', 'test_wave6_native.cpp'):
            shutil.copyfile(HERE/name, root/name)
        fixture = root/'test_wave6_native.cpp'
        fixture.write_text(fixture.read_text(encoding='utf8').rsplit('}',1)[0] + '    return 0;\n}\n', encoding='utf8')
        (root/'ios_wave6.cpp').write_text(native((HERE/'ios_wave6.cpp').read_text(encoding='utf8')), encoding='utf8')
        common = ['-O2', '-Wall', '-Werror', *flags(mode), '-I', HERE, '-I', HERE/'shared']
        call('clang', *common, '-std=c11', '-DWAVE6=1', '-DWAVE5=1', '-DW4_ACCELERATE=1',
             '-c', HERE/'ios_wave4.c', *sorted((HERE/'shared').glob('*.c')))
        call('clang++', *common, '-std=c++17', '-fobjc-arc', '-framework', 'Foundation',
             'test_wave7_adapter.mm', *root.glob('*.o'), '-o', 'adapter')
        call(root/'adapter', root/'stream')
        call(root/'adapter', root/'stream', 'login')


if __name__ == '__main__':
    run('sanitize' if '--sanitize' in sys.argv else 'tsan' if '--tsan' in sys.argv else 'plain')
