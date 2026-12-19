import hashlib
import os
import subprocess
import sys
import zipfile
from pathlib import Path

import pytest

HERE = Path(__file__).resolve().parent
SP = HERE.parent
ROOT = SP.parents[1]
CARVE = SP / 'datagen' / 'cow_carve.py'
EN_SHA = 'a127654037f2f28a70cce7c64ff0a9d291770ea904cdf5bcba59a7af9a6937e4'
JP_SHA = '54ef0fe9a5c160254654a741bd8a3791e83bac80f7ece8c806af589e8fa1184e'
EN_REL = ('build/out/gl_offline/dec/lib/arm64-v8a/libgame.so', 'build/out/audit/gl/libgame.so')
JP_REL = ('build/out/jp_offline/orig/split_config.arm64_v8a.apk', 'build/out/login_msg/libgame.so')
HOME_EN = 'Documents/Projects/ffbe_offline_modfix/artifacts/libgame.so'
GEN_FILES = ('exvkr_cow_carve.h', 'cow_carve.bin', 'cow_carve.stamp')


def _roots():
    yield ROOT
    try:
        out = subprocess.run(['git', '-C', str(ROOT), 'rev-parse', '--git-common-dir'], capture_output=True,
                             text=True, check=True).stdout.strip()
        main = Path(out).resolve().parent if os.path.isabs(out) else (ROOT / out).resolve().parent
        if main != ROOT.resolve():
            yield main
    except (OSError, subprocess.CalledProcessError):
        pass


def _sha(p):
    if p.suffix == '.apk':
        with zipfile.ZipFile(p) as z:
            return hashlib.sha256(z.read('lib/arm64-v8a/libgame.so')).hexdigest()
    return hashlib.sha256(p.read_bytes()).hexdigest()


def _find(env, rels, sha, home=None):
    paths = [Path(os.environ[env])] if os.environ.get(env) else []
    paths += [d / rel for d in _roots() for rel in rels]
    if home:
        paths.append(Path.home() / home)
    for p in paths:
        if p.is_file() and _sha(p) == sha:
            return p
    return None


def _run(gen, root, extra_env):
    env = dict(os.environ)
    env.pop('EXVKR_EN_LIBGAME', None)
    env.pop('EXVKR_JP_LIBGAME', None)
    env.update(extra_env)
    env['PYTHONIOENCODING'] = 'utf-8'
    return subprocess.run([sys.executable, '-I', '-X', 'utf8', str(CARVE), str(root), str(gen)],
                          capture_output=True, text=True, encoding='utf-8', errors='replace', env=env)


def _scratch(tmp_path):
    gen = tmp_path / 'gen'
    gen.mkdir()
    for name in GEN_FILES:
        (gen / name).write_bytes(b'stale')
    root = tmp_path / 'root'
    root.mkdir()
    env = {'USERPROFILE': str(tmp_path), 'HOME': str(tmp_path)}
    return gen, root, env


def test_missing_inputs_fail_and_clear_cache(tmp_path):
    gen, root, env = _scratch(tmp_path)
    r = _run(gen, root, env)
    assert r.returncode != 0
    lines = [line for line in (r.stdout + r.stderr).strip().splitlines() if line.strip()]
    assert len(lines) == 1, lines
    assert 'English 9.0.0 libgame.so not found' in lines[0]
    assert 'sha256' in lines[0]
    assert not [n for n in GEN_FILES if (gen / n).exists()]


def test_missing_explicit_env_path_fails(tmp_path):
    gen, root, env = _scratch(tmp_path)
    env['EXVKR_EN_LIBGAME'] = str(tmp_path / 'nope.so')
    r = _run(gen, root, env)
    assert r.returncode != 0
    assert 'nope.so missing' in (r.stdout + r.stderr)
    assert not [n for n in GEN_FILES if (gen / n).exists()]


EN = _find('EXVKR_EN_LIBGAME', EN_REL, EN_SHA, HOME_EN)
JP = _find('EXVKR_JP_LIBGAME', JP_REL, JP_SHA)


@pytest.mark.skipif(EN is None or JP is None, reason='English 9.0.0 / JP 11.0.0 libgame.so not available here')
def test_real_inputs_rebuild_disabled_cache(tmp_path):
    gen = tmp_path / 'gen'
    gen.mkdir()
    (gen / 'exvkr_cow_carve.h').write_text('#pragma once\n#define EXVKR_COW_CARVE 0\n', encoding='utf-8')
    (gen / 'cow_carve.stamp').write_text('stale')
    env = {'EXVKR_EN_LIBGAME': str(EN), 'EXVKR_JP_LIBGAME': str(JP),
           'USERPROFILE': str(tmp_path), 'HOME': str(tmp_path)}
    r = _run(gen, ROOT, env)
    assert r.returncode == 0, r.stdout + r.stderr
    hdr = (gen / 'exvkr_cow_carve.h').read_text(encoding='utf-8')
    assert '#define EXVKR_COW_CARVE 1' in hdr
    stamp = (gen / 'cow_carve.stamp').read_text(encoding='utf-8')
    assert len(stamp) == 64
    again = _run(gen, ROOT, env)
    assert again.returncode == 0
    assert 'up to date' in again.stdout
