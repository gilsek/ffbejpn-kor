import ast
from pathlib import Path
import subprocess
import sys
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[3]
BUILD = ROOT / 'build'
sys.path.insert(0, str(BUILD))
import common_inputs as inputs  # noqa: E402


def test_server_override_is_the_directory(tmp_path, monkeypatch):
    tmp_path = tmp_path.resolve()
    server = tmp_path / 'inputs/upstream/source/server'
    server.mkdir(parents=True)
    override = tmp_path / 'custom'
    monkeypatch.setenv('EXVIUS_ENGINE_SERVER', str(override))
    assert inputs.upstream_server(root=tmp_path) == override
    monkeypatch.setenv('EXVIUS_ENGINE_SERVER', '')
    assert inputs.upstream_server(root=tmp_path) == server
    monkeypatch.setenv('EXVIUS_ENGINE_SERVER', '   ')
    assert inputs.upstream_server(root=tmp_path) == server


def test_isolated_checkout_without_git(tmp_path):
    tmp_path = tmp_path.resolve()
    root = tmp_path / 'checkout'
    lib = root / 'inputs/modfix_imported/libgame.so'
    lib.parent.mkdir(parents=True)
    lib.touch()
    with patch.object(subprocess, 'run', side_effect=subprocess.TimeoutExpired('git', 5)):
        assert inputs.modfix_imported('libgame.so', root=root) == lib
        assert inputs.upstream_source(root=str(root)) == root / 'inputs/upstream/source'
    root2 = tmp_path / 'checkout_unicode'
    root2.mkdir()
    with patch.object(subprocess, 'run', side_effect=UnicodeDecodeError('utf-8', b'\xff', 0, 1, 'bad')):
        assert inputs.repo_roots(root2) == (root2,)


def test_worktree_shares_main_inputs(tmp_path, monkeypatch):
    tmp_path = tmp_path.resolve()
    worktree, main = tmp_path / 'worktree', tmp_path / 'main'
    worktree.mkdir()
    server = main / 'inputs/upstream/source/server'
    server.mkdir(parents=True)
    result = subprocess.CompletedProcess([], 0, stdout='../main/.git\n')
    monkeypatch.delenv('EXVIUS_ENGINE_SERVER', raising=False)
    with patch.object(subprocess, 'run', return_value=result) as git:
        assert inputs.upstream_server(root=worktree) == server
        local = worktree / 'inputs/upstream/source/server'
        local.mkdir(parents=True)
        assert inputs.upstream_server(root=worktree) == local
        assert git.call_count == 1
        assert git.call_args.args[0] == ['git', '-C', str(worktree), 'rev-parse', '--git-common-dir']

    wt_abs = tmp_path / 'worktree_abs'
    wt_abs.mkdir()
    result_abs = subprocess.CompletedProcess([], 0, stdout=f"{(main / '.git').as_posix()}\n")
    with patch.object(subprocess, 'run', return_value=result_abs):
        assert inputs.upstream_server(root=wt_abs) == server


def test_real_git_worktree_shares_main_inputs(tmp_path, monkeypatch):
    tmp_path = tmp_path.resolve()
    main = tmp_path / 'repo'
    wt = tmp_path / 'wt'
    main.mkdir()
    monkeypatch.delenv('EXVIUS_ENGINE_SERVER', raising=False)
    subprocess.run(['git', 'init'], cwd=main, check=True, capture_output=True)
    subprocess.run(['git', 'config', 'user.email', 'test@example.com'], cwd=main, check=True, capture_output=True)
    subprocess.run(['git', 'config', 'user.name', 'Test'], cwd=main, check=True, capture_output=True)
    (main / 'README.md').write_text('init\n', encoding='utf-8')
    subprocess.run(['git', 'add', 'README.md'], cwd=main, check=True, capture_output=True)
    subprocess.run(['git', 'commit', '-m', 'init'], cwd=main, check=True, capture_output=True)
    subprocess.run(['git', 'worktree', 'add', str(wt), '-b', 'wt-branch'], cwd=main, check=True, capture_output=True)
    server = main / 'inputs/upstream/source/server'
    server.mkdir(parents=True)
    try:
        assert inputs.upstream_server(root=wt) == server
    finally:
        subprocess.run(['git', 'worktree', 'remove', '--force', str(wt)], cwd=main, capture_output=True)


def test_subpath_edge_cases(tmp_path, monkeypatch):
    tmp_path = tmp_path.resolve()
    monkeypatch.delenv('EXVIUS_ENGINE_SERVER', raising=False)
    monkeypatch.setenv('EXVIUS_MODFIX_ARCHIVE', str(tmp_path))
    assert inputs.upstream_source(Path('server'), root=tmp_path) == tmp_path / 'inputs/upstream/source/server'
    assert inputs.upstream_source('/server', root=tmp_path) == tmp_path / 'inputs/upstream/source/server'
    assert inputs.archive_root('\\apks\\x.apk') == tmp_path / 'apks/x.apk'
    monkeypatch.setenv('EXVIUS_MODFIX_ARCHIVE', '   ')
    assert inputs.archive_root() == Path(r'D:\Archive\ffbe_offline_modfix')


def test_archive_override_and_default(tmp_path, monkeypatch):
    tmp_path = tmp_path.resolve()
    monkeypatch.setenv('EXVIUS_MODFIX_ARCHIVE', str(tmp_path))
    assert inputs.archive_root('apks/x.apk') == tmp_path / 'apks/x.apk'
    monkeypatch.delenv('EXVIUS_MODFIX_ARCHIVE')
    assert inputs.archive_root() == Path(r'D:\Archive\ffbe_offline_modfix')


def test_real_build_inputs():
    import jp_offline_build
    from ios import remote_engine_server

    source = remote_engine_server.UPSTREAM_SRC
    engine = jp_offline_build.ENGINE_SRC
    assert source == inputs.upstream_source()
    assert (source / 'server/player_state.py').is_file()
    assert engine == source / 'memorial/android/src/main/python/android_game.py'
    # cow_carve runs generation at module scope. Inspect its literal without writing build outputs.
    tree = ast.parse((BUILD / 'static_patch/datagen/cow_carve.py').read_text(encoding='utf-8'))
    candidates = next(ast.literal_eval(n.value) for n in tree.body if isinstance(n, ast.Assign)
                      and getattr(n.targets[0], 'id', None) == 'EN_CANDIDATES')
    assert candidates[0] == 'inputs/modfix_imported/libgame.so'
    lib = inputs.modfix_imported('libgame.so')
    for path in (engine, lib):
        assert path.is_file()
        assert any(path.resolve().is_relative_to(root / 'inputs') for root in inputs.repo_roots())
