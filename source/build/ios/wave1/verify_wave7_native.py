import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile

from verify_wave6_native import flags

HERE = Path(__file__).resolve().parent


def fixtures():
    schemas = json.loads((HERE/'wave7_schema_order.json').read_bytes())
    assert len(schemas) == 123
    for order in schemas.values():
        assert sorted(order) == list(range(len(order)))
        def row(n):
            return json.dumps({f'{i:08d}': f'{n}:{i}\n\t/"\\' for i in order})
        yield f'{len(order)} ' + row(0) + r'\n' + row(1)


def run(mode='plain'):
    # Pass two physical lines per table as one fixture, LF substituted in C.
    body = '\n'.join(s.replace(r'}\n{', '}\x1e{') for s in fixtures())+'\n'
    with tempfile.TemporaryDirectory() as temp:
        root = Path(temp)
        exe = root / ('probe.exe' if os.name == 'nt' else 'probe')
        extra = ['-static'] if os.name == 'nt' else []
        for platform in ('android', 'ios267'):
            unit = '#include "startup_timing.h"\nunsigned site(void) {return startup_' + platform + '[0].rva;}'
            subprocess.run(['clang', '-x', 'c', '-std=c11', '-fsyntax-only', '-Wunused-const-variable',
                            '-Werror', '-I', HERE/'shared', '-'], cwd=root, input=unit.encode(), check=True)
        subprocess.run(['clang', '-std=c11', '-Wall', '-Wextra', '-Werror', '-O2', '-pthread',
                        *extra, *flags(mode), *sorted((HERE/'shared').glob('*.c')),
                        HERE/'test_wave7_native.c', '-o', exe], cwd=root, check=True)
        subprocess.run([exe], input=body.encode(), cwd=root, timeout=120, check=True)


if __name__ == '__main__':
    run('sanitize' if '--sanitize' in sys.argv else 'tsan' if '--tsan' in sys.argv else 'plain')
