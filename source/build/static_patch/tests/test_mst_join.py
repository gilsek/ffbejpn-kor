"""Run the production loader against a synthetic libc++ map, without a device."""
from pathlib import Path
import os
import subprocess
import tempfile

HERE = Path(__file__).resolve().parent
SRC = HERE.parent / 'src'
source = (SRC / 'jp_ui_override_art.c').read_text(encoding='utf-8')


def span(start, end):
    i = source.index(start)
    return source[i:source.index(end, i)]


# Replace only the game calls. Keep classification, iteration, worker creation,
# whitelist dispatch, joins, failure selection and post-join loop verbatim.
loader = span('static int mst_load_all_parallel(', 'static void *mst_worker_fn(')
loader = loader.replace('((uint8_t (*)(void *))(base + 0x1da9df0))(loader)', 'original(loader)')
loader = loader[:loader.index('    uint64_t tp = mst_now_ns();')] + loader[loader.index('    ok = 1;'):]
assert '0x1da9df0' not in loader
parts = [span('static void *mst_tree_next(', 'static int mst_init_slot_tls('),
         span('static void mst_run_wl_items(', '/* JP 11.0.0 SpDungeonCondMstList'), loader]
if __name__ == '__main__':
    out = HERE.parents[1] / 'out'
    out.mkdir(exist_ok=True)
    with tempfile.TemporaryDirectory(dir=out) as tmp:
        tmp = Path(os.path.relpath(tmp))
        (tmp / 'loader.inc').write_text('\n'.join(parts), encoding='utf-8')
        # Fault injection: simulate a future cache failure after sort_original
        # has already constructed the sret. Leave the adapter's return intact.
        rows = (SRC / 'jp_fast_decode_rows.c').read_text(encoding='utf-8')
        call = 'int rc = mst_frames_sort(&ops, (void *)c->x[8], input, key, n);'
        assert rows.count(call) == 1
        rows = rows.replace(call, call + '\n    if (force_defer) rc = 0;')
        (tmp / 'rows.inc').write_text(rows, encoding='utf-8')
        exe = tmp / ('join.exe' if os.name == 'nt' else 'join')
        cmd = [os.environ.get('CC', 'clang'), '-O2', '-std=c11', '-I', tmp,
               HERE / 'test_mst_join.c', '-o', exe]
        if os.name == 'nt':
            obj = tmp / 'join.obj'
            cmd[-1] = obj
            cmd += ['--target=x86_64-pc-windows-msvc', '-D_CRT_SECURE_NO_WARNINGS', '-c']
            subprocess.run(cmd, check=True)
            cmd = ['link.exe', '/nologo', obj, 'kernel32.lib', 'libcmt.lib', 'libucrt.lib', 'libvcruntime.lib', f'/out:{exe}']
        else:
            cmd += ['-pthread']
        subprocess.run(cmd, check=True)
        subprocess.run([exe], check=True, timeout=30, env={**os.environ, 'EXVKR_MST_THREADS': '4'})
