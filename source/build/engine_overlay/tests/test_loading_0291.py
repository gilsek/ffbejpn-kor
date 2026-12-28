"""Android loading regressions with isolated caches and RC4 reward rules."""
import hashlib
import json
import os
from pathlib import Path
import sqlite3
import sys
import types
from unittest.mock import Mock

import pytest

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT / 'build/engine_overlay'))
import jp_fast_index as idx


@pytest.mark.parametrize('count', range(32))
def test_usc_reward_boundary_and_replay(count):
    from test_v028_rc4_worker_fixes import _fresh_player, jp_compat, fs
    previous = fs.State.player
    try:
        player = _fresh_player()
        units = [str(9000 + i) for i in range(count)]
        tiers = jp_compat._usc_tiers_for_mission('9630603')
        assert any(t['id'] == '963060303' and t['threshold'] == 12 for t in tiers)
        eligible = {t['id'] for t in tiers if t['threshold'] <= count}
        for _ in range(2):
            jp_compat.award_unit_series_challenges(player, '9630603', units + units)
            state = player.data['vengeful_clears']['9630603']
            assert sorted(state['units']) == units
            assert set(state['claimed']) == eligible
            assert len(state['claimed']) == len(eligible)
            claims = player.data.get('exvius_mission_1x4_claims', [])
            assert claims.count('9630603:recipe_1000000344') == int(count >= 12)
    finally:
        fs.State.player = previous


def test_sqlite_reader_restore_and_corruption(tmp_path):
    src = tmp_path / 'masters'
    src.mkdir()
    path = src / 'F_TEST.ndjson'
    path.write_bytes(b'{"id":1,"n":2}\n' * 18000)
    dest = tmp_path / 'cache.db'
    original = Mock(return_value={'restored': True}, _jp_index=False)
    ps = types.SimpleNamespace(MST_DIR=src, _TABLES={}, _load_ndjson=original)
    idx.install_sqlite_ndjson_hook(ps, dest)
    assert not dest.exists()
    assert idx.build_sqlite_index(src, dest)
    try:
        assert ps._load_ndjson(path.name, 'id') == {'1': {'id': 1, 'n': 2}}
        first = idx._reader.db
        assert len(ps._load_ndjson(path.name)['__rows__']) == 18000
        assert idx._reader.db is first
        assert ps._load_ndjson('F_ABILITY_MST.ndjson')['restored']
        with sqlite3.connect(dest) as db:
            db.execute("UPDATE masters SET payload=x'5b5d'")
        db.close()
        ps._TABLES.clear()
        assert ps._load_ndjson(path.name)['restored']
        path.write_text('{}\n', encoding='utf8')
        assert ps._load_ndjson(path.name)['restored']
    finally:
        idx._close_reader()


def test_fast_stamp_invalidations(tmp_path, monkeypatch):
    import jp_korean as ko
    module = tmp_path / 'jp_korean.py'
    module.write_bytes(Path(ko.__file__).read_bytes())
    monkeypatch.setattr(ko, '__file__', str(module))
    state = tmp_path / 'app/state/save.json'
    state.parent.mkdir(parents=True)
    server = types.SimpleNamespace(st=types.SimpleNamespace(STATE_FILE=state))
    dat = tmp_path / 'Ver1_fixture1.dat'
    dat.write_bytes(b'fixture\n')
    spec = dict(sha256=hashlib.sha256(dat.read_bytes()).hexdigest(), total_lines=1, eol='\n', lines={})
    patch = tmp_path / 'jp_mst_ko_patch.json'
    patch.write_text(json.dumps(dict(version='v', files={dat.name: spec})), encoding='utf8')
    verify = Mock(wraps=ko._patch_one_dat)
    monkeypatch.setattr(ko, '_patch_one_dat', verify)
    ko.apply_mst_ko_patch(server)
    verify.reset_mock()
    ko.apply_mst_ko_patch(server)
    verify.assert_not_called()
    for changed in (module, patch, dat):
        if changed == dat:
            dat.unlink()
        else:
            changed.write_bytes(changed.read_bytes() + b'\n')
        ko.apply_mst_ko_patch(server)
        assert verify.called
        verify.reset_mock()


def test_asset_stamp_same_size_restored_mtime(tmp_path, monkeypatch):
    import textwrap
    root = tmp_path / 'app'
    root.mkdir()
    src = tmp_path / 'jp_banner_art.json'
    dst = root / src.name
    monkeypatch.setitem(sys.modules, 'ffbe_config', types.SimpleNamespace(HERE=str(tmp_path)))
    text = (ROOT / 'build/jp_offline_build.py').read_text(encoding='utf8')
    sync = textwrap.dedent(text[text.index('    # Global banner art map'):text.index('    def _patch_raid_coin_mst')])
    src.write_bytes(b'aaa')
    exec(sync, dict(root=root))
    for changed in (src, dst):
        before = changed.stat()
        changed.write_bytes(b'bbb' if changed == src else b'xxx')
        os.utime(changed, ns=(before.st_atime_ns, before.st_mtime_ns))
        exec(sync, dict(root=root))
        assert dst.read_bytes() == b'bbb'
    before = dst.stat().st_mtime_ns
    exec(sync, dict(root=root))
    assert dst.stat().st_mtime_ns == before


def test_fast_save_path_cache_and_fsync(tmp_path, monkeypatch):
    from test_v028_rc4_worker_fixes import _fresh_player
    player = _fresh_player()
    monkeypatch.chdir(tmp_path)
    path = tmp_path / 'save.json'
    sync = Mock(wraps=os.fsync)
    replace = Mock(wraps=os.replace)
    monkeypatch.setattr(os, 'fsync', sync)
    monkeypatch.setattr(os, 'replace', replace)
    assert player.save('save.json') is True
    player.dirty = True
    assert player.save(path) is True
    assert not player.dirty
    sync.assert_called_once()
    replace.assert_called_once()
    player.mode = 'frozen'
    player.dirty = True
    assert player.save(path) is False and player.dirty
    assert player.save(path, force=True) is True
    assert sync.call_count == replace.call_count == 2


@pytest.mark.parametrize('failure', ['replace', 'fsync'])
def test_fast_save_failure_preserves_slot(tmp_path, monkeypatch, failure):
    from test_v028_rc4_worker_fixes import _fresh_player
    player = _fresh_player()
    player.dirty = True
    path = tmp_path / 'save.json'
    path.write_bytes(b'original')
    monkeypatch.setattr(os, failure, Mock(side_effect=OSError('injected')))
    assert player.save(path) is False
    assert player.dirty and path.read_bytes() == b'original'
    assert not list(tmp_path.glob('*.tmp'))


def test_fast_save_serializes_snapshot_and_mutation(tmp_path, monkeypatch):
    from concurrent.futures import ThreadPoolExecutor
    from threading import Event
    from test_v028_rc4_worker_fixes import _fresh_player, cs
    player = _fresh_player()
    path = tmp_path / 'save.json'
    snapshot, started, release = Event(), Event(), Event()
    view = player._persist_view
    player.data['revision'] = 1

    def pause_first(force=False):
        result = view(force=force)
        if result['revision'] == 1:
            snapshot.set()
            assert release.wait(5)
        return result

    def update():
        started.set()
        with cs.STATE_LOCK:
            player.data['revision'] = 2
            player.dirty = True
            return player.save(path)

    monkeypatch.setattr(player, '_persist_view', pause_first)
    with ThreadPoolExecutor(2) as pool:
        first = pool.submit(player.save, path)
        try:
            assert snapshot.wait(5)
            if cs.STATE_LOCK.acquire(blocking=False):
                cs.STATE_LOCK.release()
                pytest.fail('snapshot outside state lock')
            second = pool.submit(update)
            assert started.wait(5)
        finally:
            release.set()
        assert first.result() is True and second.result() is True
    assert json.loads(path.read_bytes())['revision'] == 2
    assert not player.dirty


def test_release_warning_accepts_arguments(monkeypatch):
    from test_v028_rc4_worker_fixes import fs, jp_compat, cs
    monkeypatch.setenv('EXVKR_RELEASE', '1')
    monkeypatch.delenv('EXVKR_DEBUG_WARN_NEWER', raising=False)
    monkeypatch.setattr(fs, 'warn_if_source_is_newer', lambda: None)
    jp_compat.install_release_request_optimizations(cs)
    assert fs.warn_if_source_is_newer(1, k=2) is None


def _boot_fixture(tmp_path, monkeypatch, module):
    code = tmp_path / 'code' / Path(module.__file__).name
    code.parent.mkdir()
    code.write_bytes(Path(module.__file__).read_bytes())
    monkeypatch.setattr(module, '__file__', str(code))
    files = tmp_path / 'files'
    root = files / 'app'
    state = root / 'state/save.json'
    state.parent.mkdir(parents=True)
    return code, files, root, types.SimpleNamespace(st=types.SimpleNamespace(STATE_FILE=state))


def test_partial_mst_unkeyed_missing_empty_and_force(tmp_path, monkeypatch, capsys):
    import base64
    import jp_korean as ko
    code, files, root, server = _boot_fixture(tmp_path, monkeypatch, ko)
    spec = dict(sha256=hashlib.sha256(b'ok\n').hexdigest(), total_lines=1, lines={}, eol='\n')
    names = ['Ver%d_fixture1.dat' % i for i in range(43)]
    names[29] = 'Ver1543_Fvix6V0n.dat'
    extended = (base64.b64encode(b'x' * 16) + b'\r\n') * 2
    for i, name in enumerate(names[:-1]):
        (files / name).write_bytes(b'ok\n' if i < 29 else extended)
    code.with_name('jp_mst_ko_patch.json').write_text(json.dumps(dict(version='v', files=dict.fromkeys(names, spec))))
    code.with_name(names[29]).write_bytes(b'ok\n')
    verify = Mock(wraps=ko._patch_one_dat)
    monkeypatch.setattr(ko, '_patch_one_dat', verify)
    fast = root / 'mst_ko_patch.fast.json'
    stamp = root / 'mst_ko_patch.stamp'

    def run(hit):
        verify.reset_mock()
        ko.apply_mst_ko_patch(server)
        assert (verify.call_count == 0) == hit
        output = capsys.readouterr().out
        assert ('fast_stamp_hit' in output) == hit
        return output

    first = run(False)
    assert 'verified=29/42 (spec=43)' in first and 'extended_unkeyed=13 mismatch=0' in first
    assert first.count(names[29]) == 1 and 'restored' not in first
    assert (files / names[29]).read_bytes() == extended
    assert not (files / 'ffbe/mst_ko' / names[29]).exists()
    assert json.loads(fast.read_bytes())['stamp'] == stamp.read_text() != ''
    run(True)
    stamp.unlink()
    run(False)
    run(True)
    for base in (files, files / 'ffbe/mst', files / 'ffbe/mst_ko'):
        base.mkdir(exist_ok=True, parents=True)
        target = base / names[-1]
        target.write_bytes(b'ok\n')
        run(False)
        if base.name == 'mst_ko':
            assert (files / names[-1]).read_bytes() == b'ok\n'
        run(True)
        target.unlink()
        run(False)
    target = files / names[0]
    st = target.stat()
    target.write_bytes(b'xy\n')
    os.utime(target, ns=(st.st_atime_ns, st.st_mtime_ns))
    run(False)
    run(False)
    assert not fast.exists()
    target.write_bytes(b'ok\n')
    run(False)
    run(True)
    monkeypatch.setenv('EXVKR_FORCE_MST_VERIFY', '1')
    run(False)
    monkeypatch.delenv('EXVKR_FORCE_MST_VERIFY')
    stamp.write_text('v:ios_mst')
    run(False)
    run(True)
    target.write_bytes(b'')
    run(False)
    run(False)
    assert not fast.exists()


def test_android_mst_hit_no_dat_reads_and_one_byte_change(tmp_path, monkeypatch, capsys):
    import base64
    import jp_korean as ko
    code, files, root, server = _boot_fixture(tmp_path, monkeypatch, ko)
    proxy = Mock(wraps=os)
    proxy.name = 'posix'
    monkeypatch.setattr(ko, 'os', proxy)
    dat = files / 'Ver1543_Fvix6V0n.dat'
    raw = (base64.b64encode(b'x' * 32) + b'\n') * 2
    dat.write_bytes(raw)
    spec = dict(sha256='unused', total_lines=1, eol='\n', lines={})
    code.with_name('jp_mst_ko_patch.json').write_text(json.dumps(dict(version='v', files={dat.name: spec})))
    ko.apply_mst_ko_patch(server)
    assert 'skip_extended_unkeyed' in capsys.readouterr().out
    original = Path.open
    reads = []

    def track(path, *args, **kwargs):
        if path.suffix == '.dat':
            reads.append(path)
        return original(path, *args, **kwargs)

    monkeypatch.setattr(Path, 'open', track)
    ko.apply_mst_ko_patch(server)
    assert 'fast_stamp_hit' in capsys.readouterr().out and not reads
    st = dat.stat()
    dat.write_bytes(b'!' + raw[1:])
    os.utime(dat, ns=(st.st_atime_ns, st.st_mtime_ns + 1000000000))
    reads.clear()
    ko.apply_mst_ko_patch(server)
    assert 'skip_corrupt_extended' in capsys.readouterr().out and reads == [dat]
    assert not (root / 'mst_ko_patch.fast.json').exists()


@pytest.mark.parametrize('location', ['', 'ffbe/mst', 'ffbe/mst_ko'])
@pytest.mark.parametrize('case', ['short', 'sha', 'keyed', 'invalid', 'blank', 'truncated', 'padding', 'control'])
def test_mst_mismatch_never_stamped(tmp_path, monkeypatch, location, case):
    import base64
    import jp_korean as ko
    code, files, root, server = _boot_fixture(tmp_path, monkeypatch, ko)
    token = next(iter(ko._DAT_KEYS)) if case == 'keyed' else 'unkeyed1'
    dat = files / location / ('Ver1_' + token + '.dat')
    dat.parent.mkdir(exist_ok=True, parents=True)
    line = base64.b64encode(b'a' * 16)
    bad = {'short': b'one\n', 'sha': b'one\ntwo\n', 'keyed': (line + b'\n') * 3,
           'invalid': line + b'\n!bad\n' + line + b'\n',
           'blank': line + b'\n\n' + line + b'\n',
           'truncated': (line + b'\n') * 2 + base64.b64encode(b'a' * 15) + b'\n',
           'padding': (line + b'\n') * 2 + line[:-3] + b'R==\n',
           'control': (line + b'\n') * 2 + line + b'\v' + line + b'\n'}
    dat.write_bytes(bad[case])
    spec = dict(sha256=hashlib.sha256(b'good\nok\n').hexdigest(), total_lines=2, lines={}, eol='\n')
    code.with_name('jp_mst_ko_patch.json').write_text(json.dumps(dict(version='v', files={dat.name: spec})))
    check = Mock(return_value=False)
    monkeypatch.setattr(ko, '_verify_dat_lines', check)
    for _ in range(2):
        ko.apply_mst_ko_patch(server)
        assert not (root / 'mst_ko_patch.fast.json').exists()
        assert dat.read_bytes() == bad[case]
    if case == 'keyed':
        assert check.call_count == 2


@pytest.mark.parametrize('source', ['ffbe', 'bundled'])
def test_mst_repaired_primary_stamps_immediately(tmp_path, monkeypatch, capsys, source):
    import jp_korean as ko
    code, files, root, server = _boot_fixture(tmp_path, monkeypatch, ko)
    dat = files / 'Ver1_fixture1.dat'
    dat.write_bytes(b'bad\n')
    copy = files / 'ffbe/mst_ko' / dat.name
    copy.parent.mkdir(parents=True)
    (copy if source == 'ffbe' else code.with_name(dat.name)).write_bytes(b'ok\n')
    spec = dict(sha256=hashlib.sha256(b'ok\n').hexdigest(), total_lines=1, lines={}, eol='\n')
    code.with_name('jp_mst_ko_patch.json').write_text(json.dumps(dict(version='v', files={dat.name: spec})))
    ko.apply_mst_ko_patch(server)
    output = capsys.readouterr().out
    assert 'applied=1' in output and 'verified=1/1' in output and 'mismatch=0' in output
    assert dat.read_bytes() == copy.read_bytes() == b'ok\n'
    fast = json.loads((root / 'mst_ko_patch.fast.json').read_bytes())
    assert fast['stamp'] == (root / 'mst_ko_patch.stamp').read_text() != ''
    ko.apply_mst_ko_patch(server)
    assert 'fast_stamp_hit' in capsys.readouterr().out


@pytest.mark.parametrize('failure', ['ios_mismatch', 'ios_write', 'ffbe_sync'])
def test_mst_final_failure_blocks_both_stamps(tmp_path, monkeypatch, capsys, failure):
    import jp_korean as ko
    code, files, root, server = _boot_fixture(tmp_path, monkeypatch, ko)
    dat = files / 'Ver1_fixture1.dat'
    spec = dict(sha256=hashlib.sha256(b'ok\n').hexdigest(), total_lines=1, lines={}, eol='\n')
    code.with_name('jp_mst_ko_patch.json').write_text(json.dumps(dict(version='v', files={dat.name: spec})))
    if failure == 'ffbe_sync':
        code.with_name(dat.name).write_bytes(b'ok\n')
    else:
        ios = files / 'ffbe/mst' / dat.name
        ios.parent.mkdir(parents=True)
        ios.write_bytes(b'bad\n')
    if failure != 'ios_mismatch':
        dat.write_bytes(b'ok\n')
        write = Mock(side_effect=OSError('sync failed'))
        monkeypatch.setattr(ko, '_write_dat_atomic', write)
    ko.apply_mst_ko_patch(server)
    if failure != 'ios_mismatch':
        write.assert_called_once()
    output = capsys.readouterr().out
    assert 'verified=0/1' in output and 'mismatch=1' in output
    assert not (root / 'mst_ko_patch.stamp').exists()
    assert not (root / 'mst_ko_patch.fast.json').exists()


def test_index_entry_disappears_during_scan(tmp_path, monkeypatch):
    from contextlib import nullcontext
    import jp_korean as ko
    idx_file = tmp_path / 'fixture1.i'
    idx_file.write_bytes(b'i')
    first = types.SimpleNamespace(name='first.i', is_file=lambda: True, stat=idx_file.stat)
    gone = types.SimpleNamespace(name='gone.i', is_file=lambda: True, stat=Mock(side_effect=FileNotFoundError))
    proxy = Mock(wraps=os)
    proxy.scandir = lambda _: nullcontext([first, gone])
    monkeypatch.setattr(ko, 'os', proxy)
    mtimes = ko._index_mtimes(tmp_path)
    assert mtimes is None and gone.stat.called
    assert ko._has_older_index_file(tmp_path, 'fixture1', 'Ver1_fixture1.dat', idx_file.stat().st_mtime_ns + 1, mtimes)


@pytest.mark.parametrize('when', ['patch', 'signature', 'deleted'])
def test_story_replacement_never_stamped(tmp_path, monkeypatch, when):
    import gzip
    import jp_story_patch as story
    code, files, root, server = _boot_fixture(tmp_path, monkeypatch, story)
    patch = code.with_name(story.PATCH_FILENAME)
    doc = dict(version='v', scenes={'123': {'1': 'a'}})
    patch.write_bytes(gzip.compress(json.dumps(doc).encode()))
    (files / '123.cpk').write_bytes(b'abc')
    fast = root / 'story_ko_patch.fast.json'
    fast.write_bytes(b'{"targets":["123.cpk"],"sig":"stale"}')
    original = story._story_sig
    opens = []
    real_open = os.open

    def track(path, *args, **kwargs):
        if path == patch:
            opens.append(path)
        return real_open(path, *args, **kwargs)

    def replace():
        other = patch.with_suffix('.new')
        other.write_bytes(gzip.compress(json.dumps(dict(doc, version='changed')).encode()))
        other.replace(patch)

    def signature(*args):
        if when == 'deleted' and (root / story.STAMP_NAME).exists():
            patch.unlink()
            raise FileNotFoundError(patch)
        sig = original(*args)
        if when == 'signature':
            replace()
        return sig

    def apply(*args):
        if when == 'patch':
            replace()
        return 'ok'

    monkeypatch.setattr(os, 'open', track)
    monkeypatch.setattr(story, '_story_sig', signature)
    monkeypatch.setattr(story, 'patch_cpk_file', apply)
    story.apply_story_ko_patch(server)
    if when == 'deleted':
        assert not patch.exists()
    assert opens == [patch]
    assert not fast.exists()
    assert not (root / story.STAMP_NAME).exists()

@pytest.mark.parametrize('error', [FileNotFoundError, IsADirectoryError, NotADirectoryError, PermissionError, OSError, None])
def test_story_invalid_input_before_resolving_paths(tmp_path, monkeypatch, error):
    import stat
    import jp_story_patch as story
    code, files, root, server = _boot_fixture(tmp_path, monkeypatch, story)
    code.with_name(story.PATCH_FILENAME).write_bytes(b'invalid')
    resolve = Mock(side_effect=AssertionError('resolved before input validation'))
    monkeypatch.setattr(story, '_resolve_paths', resolve)
    proxy = Mock(wraps=os)
    monkeypatch.setattr(story, 'os', proxy)
    proxy.O_RDONLY = os.O_RDONLY
    proxy.O_BINARY = getattr(os, 'O_BINARY', 0)
    proxy.O_NONBLOCK = getattr(os, 'O_NONBLOCK', 0)
    if error:
        proxy.open.side_effect = error
    else:
        proxy.fstat.return_value = types.SimpleNamespace(st_mode=stat.S_IFIFO)
    story.apply_story_ko_patch(server)
    proxy.open.assert_called_once()
    if error:
        proxy.close.assert_not_called()
    else:
        fd = proxy.fstat.call_args.args[0]
        proxy.close.assert_called_once_with(fd)
        with pytest.raises(OSError):
            os.fstat(fd)
    resolve.assert_not_called()


@pytest.mark.parametrize('suffix', ['.imy', '.zip'])
def test_module_digest_archive_and_exhausted_loader(tmp_path, suffix):
    import zipfile
    archive = tmp_path / ('app' + suffix)
    module = archive / 'pkg/mod.py'
    with zipfile.ZipFile(archive, 'w') as z:
        z.writestr('pkg/mod.py', b'archive')
    loader = types.SimpleNamespace(get_data=Mock(side_effect=OSError),
                                   get_source=lambda name: None, get_code=lambda name: None)
    assert idx.module_code_digest(module, 'pkg.mod', loader) == hashlib.sha256(b'archive').digest()
    with pytest.raises(FileNotFoundError):
        idx.module_code_digest(module.with_name('missing.py'), 'pkg.missing', loader)


@pytest.mark.parametrize('api', ['get_data', 'get_source', 'get_code'])
@pytest.mark.parametrize('kind', ['mst', 'story', 'raid'])
def test_chaquopy_stamp_loader(tmp_path, monkeypatch, capsys, kind, api):
    import gzip
    import textwrap
    import jp_korean as ko
    import jp_story_patch as story
    name = {'mst': 'jp_korean', 'story': 'jp_story_patch', 'raid': 'android_game'}[kind]
    code = tmp_path / 'app.imy' / (name + '.py')
    code.parent.mkdir()
    files = tmp_path / 'files'
    root = files / 'app'
    state = root / 'state/save.json'
    state.parent.mkdir(parents=True)
    server = types.SimpleNamespace(st=types.SimpleNamespace(STATE_FILE=state))
    loader = types.SimpleNamespace(get_data=Mock(side_effect=OSError), get_source=Mock(return_value=None))
    read = Mock()
    setattr(loader, api, read)
    if kind == 'raid':
        monkeypatch.delenv('MST_DIR', raising=False)
        text = (ROOT / 'build/jp_offline_build.py').read_text(encoding='utf8')
        ns = dict(__file__=str(code), __name__=name, __loader__=loader, root=root, _os=os,
                  Path=Path, json=json, _cfg=types.SimpleNamespace(HERE=str(code.parent)))
        for a, b in [('    def _jp_sync_stat(', '    def _jp_sync_one('),
                     ('    def _patch_raid_coin_mst(', '    try:\n        _patch_raid_coin_mst(')]:
            exec(textwrap.dedent(text[text.index(a):text.index(b)]), ns)
        row = dict(id='123', ndjson_line='{"tL6G9egd":"123"}', dat_line='abc')
        code.with_name('raid_coin_mst_patch.json').write_text(json.dumps(dict(rows=[row])))
        (files / 'Ver982_1CUX0Qwr.dat').write_bytes(b'abc\n')
        stamp = root / 'raid_coin_mst.stamp.json'
        run = lambda: ns['_patch_raid_coin_mst'](None, files)
    else:
        mod = ko if kind == 'mst' else story
        monkeypatch.setattr(mod, '__file__', str(code))
        monkeypatch.setattr(mod, '__spec__', types.SimpleNamespace(loader=loader))
        if kind == 'mst':
            dat = files / 'Ver1543_Fvix6V0n.dat'
            dat.write_bytes(b'eHh4eHh4eHh4eHh4eHh4eA==\n' * 2)
            spec = dict(sha256='unused', total_lines=1, eol='\n', lines={})
            code.with_name('jp_mst_ko_patch.json').write_text(json.dumps(dict(version='v', files={dat.name: spec})))
            stamp = root / 'mst_ko_patch.fast.json'
            run = lambda: ko.apply_mst_ko_patch(server)
        else:
            doc = dict(version='v', scenes={'123': {'1': 'a'}})
            code.with_name(story.PATCH_FILENAME).write_bytes(gzip.compress(json.dumps(doc).encode()))
            (files / '123.cpk').write_bytes(b'abc')
            verify = Mock(return_value='ok')
            monkeypatch.setattr(story, 'patch_cpk_file', verify)
            stamp = root / 'story_ko_patch.fast.json'
            run = lambda: story.apply_story_ko_patch(server)
    assert not code.exists()
    previous = None
    for version in (1, 2):
        source = f'value = "모듈{version}"'
        obj = compile(source, str(code), 'exec')
        read.return_value = {'get_data': source.encode(), 'get_source': source, 'get_code': obj}[api]
        expected = idx._code_digest(obj) if api == 'get_code' else hashlib.sha256(source.encode()).digest()
        assert idx.module_code_digest(code, name, loader) == expected
        for hit in (False, True):
            read.reset_mock()
            run()
            assert ('fast_stamp_hit' in capsys.readouterr().out) == hit
            read.assert_called_with(str(code) if api == 'get_data' else name)
            assert stamp.is_file()
            if kind == 'story':
                assert verify.call_count == version
            if hit:
                assert stamp.read_bytes() == previous
            else:
                assert stamp.read_bytes() != previous
                previous = stamp.read_bytes()
    if kind != 'raid':
        stamp.unlink()
        read.side_effect = ImportError('no module')
        run()
        tag = 'JP_KOREAN' if kind == 'mst' else 'JP_STORY_PATCH'
        assert tag + ' fast_stamp_write_err=FileNotFoundError' in capsys.readouterr().out
        assert not stamp.exists()


def test_story_fast_stamp_all_inputs_and_errors(tmp_path, monkeypatch, capsys):
    import gzip
    import jp_story_patch as story
    code, files, root, server = _boot_fixture(tmp_path, monkeypatch, story)
    patch = code.with_name(story.PATCH_FILENAME)
    doc = dict(version='v', scenes={'123': {'1': 'a'}, '456': {'1': 'b'}})
    patch.write_bytes(gzip.compress(json.dumps(doc).encode()))
    scene = files / '123.cpk'
    scene.write_bytes(b'abc')
    toc = files / (story.TOC_SORT_TARGETS[0] + '.cpk')
    toc.write_bytes(b'toc')
    stamp = root / story.STAMP_NAME
    stamp.write_text('v:' + story.STAMP_TAG)
    verify = Mock(return_value='ok')
    unpack = Mock(wraps=gzip.decompress)
    monkeypatch.setattr(story, 'patch_cpk_file', verify)
    monkeypatch.setattr(story, 'fix_cpk_toc_sort', Mock(return_value='ok'))
    monkeypatch.setattr(gzip, 'decompress', unpack)

    def run(hit):
        unpack.reset_mock()
        verify.reset_mock()
        story.apply_story_ko_patch(server)
        assert unpack.call_count == int(not hit)
        assert verify.called != hit
        assert ('JP_STORY_PATCH fast_stamp_hit' in capsys.readouterr().out) == hit

    run(False)
    run(True)
    for path in (scene, toc):
        st = path.stat()
        path.write_bytes(b'xyz')
        os.utime(path, ns=(st.st_atime_ns, st.st_mtime_ns))
        run(False)
        run(True)
    for path in (code, stamp):
        path.write_bytes(path.read_bytes() + b'\n')
        run(False)
    patch.write_bytes(gzip.compress((json.dumps(doc) + ' ').encode()))
    run(False)
    (root / 'data').mkdir()
    (root / 'data/installed.json').write_text('{"revision":2}')
    run(False)
    extra = files / 'ffbe/flat_ko/456.cpk'
    extra.parent.mkdir(parents=True)
    extra.write_bytes(b'new')
    run(False)
    assert verify.call_count == 2
    run(True)
    extra.unlink()
    run(False)
    (root / 'story_ko_patch.fast.json').write_text('{"targets":["../x"],"sig":"bad"}')
    verify.side_effect = OSError('injected')
    run(False)
    run(False)
    verify.side_effect = None
    run(False)
    run(True)


def test_raid_stamp_all_candidates(tmp_path, monkeypatch, capsys):
    import textwrap
    root = tmp_path / 'app'
    nd = root / 'data/static/mst_decoded/F_ITEM_MST.ndjson'
    nd.parent.mkdir(parents=True)
    dat = tmp_path / 'Ver982_1CUX0Qwr.dat'
    patch = tmp_path / 'raid_coin_mst_patch.json'
    row = dict(id='123', ndjson_line='{"tL6G9egd":"123"}', dat_line='abc')
    patch.write_text(json.dumps(dict(rows=[row])))
    nd.write_text(row['ndjson_line'] + '\n')
    dat.write_bytes(b'abc\n')
    monkeypatch.delenv('MST_DIR', raising=False)
    text = (ROOT / 'build/jp_offline_build.py').read_text(encoding='utf8')
    code = tmp_path / 'android_game.py'
    code.write_text('# initial')
    ns = dict(__file__=str(code), root=root, _os=os, Path=Path, json=json, _cfg=types.SimpleNamespace(HERE=str(tmp_path)))
    for a, b in [('    def _jp_sync_stat(', '    def _jp_sync_one('),
                 ('    def _patch_raid_coin_mst(', '    try:\n        _patch_raid_coin_mst(')]:
        exec(textwrap.dedent(text[text.index(a):text.index(b)]), ns)

    def run(hit):
        ns['_patch_raid_coin_mst'](None, tmp_path)
        assert ('JP_RAID_COIN_MST fast_stamp_hit' in capsys.readouterr().out) == hit

    run(False)
    run(True)
    stamp = root / 'raid_coin_mst.stamp.json'
    before = json.loads(stamp.read_bytes())
    code.write_text('# updated')
    run(False)
    after = json.loads(stamp.read_bytes())
    assert after[0] == 'raid_coin_mst_v2' and before[1] != after[1] == hashlib.sha256(code.read_bytes()).hexdigest()
    run(True)
    for path in (nd, dat, patch):
        path.write_bytes(path.read_bytes() + b'\n')
        run(False)
        run(True)
    other = root / 'res/mst' / dat.name
    other.parent.mkdir(parents=True)
    other.write_bytes(b'zzz\n')
    run(False)
    assert other.read_bytes() == b'zzz\nabc\n'
    run(True)
    other.unlink()
    run(False)


def test_index_oldest_copy_and_forced_hash(tmp_path, monkeypatch):
    import jp_korean as ko
    path = tmp_path / 'Ver66_NCPTw2p0.dat'
    path.write_bytes(b'master')
    # Windows DirEntry.stat reports zero inode. Simulate a POSIX
    # directory entry with the full file ID and a stable ctime.
    proxy = Mock(wraps=os)
    proxy.name = 'posix'
    scan = os.scandir

    class Entries(list):
        def __enter__(self):
            return self

        def __exit__(self, *args):
            pass

    def entries(folder):
        with scan(folder) as it:
            return Entries(types.SimpleNamespace(name=e.name, path=e.path, is_file=e.is_file,
                                                 stat=Path(e.path).stat) for e in it)

    proxy.scandir = entries
    monkeypatch.setattr(ko, 'os', proxy)
    ko.invalidate_stale_mst_indexes(tmp_path)
    h = Mock(wraps=ko._dat_sha256)
    monkeypatch.setattr(ko, '_dat_sha256', h)
    ko.invalidate_stale_mst_indexes(tmp_path)
    h.assert_not_called()
    ko.invalidate_stale_mst_indexes(tmp_path, force_hash=True)
    assert h.called
    idx1 = tmp_path / 'NCPTw2p0.i'
    idx2 = tmp_path / 'ffbe/flat/NCPTw2p0.i'
    idx2.parent.mkdir(parents=True)
    for f in (idx1, idx2):
        f.write_bytes(b'index')
    os.utime(idx2, (1, 1))
    assert ko.invalidate_stale_mst_indexes(tmp_path)['unlinked'] == 2


@pytest.mark.parametrize('method', ['_unit_rows', 'battle_party'])
def test_multi_lb_first_projection_and_load(monkeypatch, method):
    import jp_multi_lb as lb

    class Player:
        def __init__(self):
            self.data = {'roster': [dict(master_id='1', lb_level=99, instance_id=1)]}
            self.dirty = False

        def _unit_rows(self):
            return self.data['roster'][0]['lb_level']

        battle_party = _unit_rows

    player = Player()
    rows = Mock(return_value={'__rows__': [{'lb': '4', '7wV3QZ80': '8'}, {'lb': '5', '7wV3QZ80': '7'}]})
    ps = types.SimpleNamespace(PlayerState=Player, _normalise=lambda data: data, _load_ndjson=rows,
                               unit_mst=lambda mid: {'lb': '4,5'}, LB_KEY='lb', limit_burst=lambda mid: None)
    monkeypatch.setitem(sys.modules, 'player_state', ps)
    monkeypatch.setattr(lb, '_installed', False)
    monkeypatch.setattr(lb, '_lb_max_cache', None)
    lb.install(None)
    rows.assert_not_called()
    assert getattr(player, method)() == 7 and player.dirty
    assert ps._normalise(Player().data)['roster'][0]['lb_level'] == 7
    lb._lb_max_cache = None
    restored = Player()
    restored.data = player.data
    assert restored._unit_rows() == 7 and not restored.dirty
    assert rows.call_count == 1


def test_gl_backfill_before_switch_projection(monkeypatch):
    import jp_compat as compat
    player = types.SimpleNamespace()
    state = types.SimpleNamespace(player=player, state_dirty=False)
    calls = []
    fp = types.SimpleNamespace(State=state, serve_switches=lambda spec, rid: calls.append('serve'))
    pl = types.SimpleNamespace(serve_switches=fp.serve_switches)
    for name, mod in [('ffbe_player', fp), ('ffbe_pipeline', pl), ('ffbe_state', types.SimpleNamespace(State=state)),
                      ('ffbe_config', types.SimpleNamespace(RESULT_TAG='result')),
                      ('exvius_repeat', types.SimpleNamespace(repeat_challenge_rewards=lambda *args: {}))]:
        monkeypatch.setitem(sys.modules, name, mod)
    monkeypatch.setattr(compat, 'install_gl_challenge_evaluator', lambda: None)
    monkeypatch.setattr(compat, 'backfill_cleared_mission_switches', lambda p: calls.append('switch') or 1)
    monkeypatch.setattr(compat, '_backfill_chronicle_challenge_items', lambda p: calls.append('items'))
    compat.install_v021_gl_events(None)
    assert not calls
    for module in (fp, pl):
        module.serve_switches({}, '75fYdNxq')
    assert state.state_dirty and calls == ['switch', 'items', 'serve'] * 2


def test_chronicle_precheck_preserves_eligible_rewards(monkeypatch):
    import jp_compat as compat
    player = types.SimpleNamespace(cleared_challenges={'1': ['2']}, data={}, _can_credit=lambda r: True,
                                   _grant_items=lambda rows: rows)
    tables = {'F_MISSION_MST.ndjson': {'1': {'U9iHsau3': 'd'}}, 'F_DUNGEON_MST.ndjson': {'d': {}}}
    ps = types.SimpleNamespace(MST_DIR='fixture', _load_ndjson=lambda name, key: tables[name])
    monkeypatch.setitem(sys.modules, 'player_state', ps)
    monkeypatch.setitem(sys.modules, 'exvius_repeat', types.SimpleNamespace(
        parse_rewards=lambda s: [{'kind': 20, 'id': 123, 'count': 1}]))
    data = Mock(return_value={'mission_ids': {'1'}, 'challenges_by_mid': {'1': [{'id': '2', 'rewards': '20:123:1'}]}})
    monkeypatch.setattr(compat, '_chronicle_master_data', data)
    assert not compat._backfill_chronicle_challenge_items(player)
    data.assert_not_called()
    tables['F_DUNGEON_MST.ndjson']['d']['4TMf2Kjy'] = '20:23503001:1'
    assert len(compat._backfill_chronicle_challenge_items(player)) == 1
    assert not compat._backfill_chronicle_challenge_items(player)


def test_initialize_no_map_lookup_and_collision(monkeypatch):
    import jp_compat as compat
    load = Mock(return_value=({'1920101': {'q4f9IdMs': '45'}}, {}))
    monkeypatch.setattr(compat, '_load_resource_lookup', load)
    assert not compat._is_map_event_request('{"LhVz6aD2":[{}]}')
    assert not compat._is_map_event_request('{}', '1920101')
    load.assert_not_called()
    assert compat._is_map_event_request('{"XTz8dp5A":[{"Nnb20keZ":"45"}]}', '1920101')


def test_prewarm_request_lock_and_index_order(monkeypatch, tmp_path, capsys):
    import threading
    import time
    import jp_compat as compat
    started, release, ready = threading.Event(), threading.Event(), threading.Event()
    calls = []

    def pause():
        started.set()
        assert release.wait(5)

    def slow(ctx):
        time.sleep(.04)
        return ctx.spec

    step = types.SimpleNamespace(key='slow', call=slow)
    monkeypatch.setitem(sys.modules, 'ffbe_pipeline', types.SimpleNamespace(PIPELINE=[step]))
    monkeypatch.setitem(sys.modules, 'ffbe_player', types.SimpleNamespace(_quest_index=lambda: None))
    monkeypatch.setitem(sys.modules, 'player_state', types.SimpleNamespace(MST_DIR=tmp_path))
    monkeypatch.setitem(sys.modules, 'jp_seal_room', types.SimpleNamespace(
        build_rows=lambda: calls.append('seal'), parade_rows=lambda: calls.append('parade')))
    monkeypatch.setattr(compat, '_jp_parade_area_set', pause)
    monkeypatch.setattr(compat, '_jp_extra_raid_index', lambda: None)
    monkeypatch.setattr(compat, '_jp_event_art_map', lambda: None)
    monkeypatch.setattr(idx, 'start_after_prewarm', lambda path: (calls.append(path), ready.set()))
    server = types.SimpleNamespace(STATE_LOCK=threading.Lock(), reply_pipeline=lambda spec, rid:
                                   step.call(types.SimpleNamespace(reply_id=rid, spec=spec)))
    compat.install_home_prewarm(server)
    try:
        assert server.reply_pipeline(1, '75fYdNxq') == 1
        assert started.wait(5)
        assert server.STATE_LOCK.acquire(blocking=False)
        try:
            assert server.reply_pipeline(2, 'Daud71Hn') == 2
        finally:
            server.STATE_LOCK.release()
        assert not calls
    finally:
        release.set()
    assert ready.wait(5)
    server.reply_pipeline(3, 'Daud71Hn')
    assert calls == [tmp_path]
    assert capsys.readouterr().out.count('LOGIN_STEP Daud71Hn slow') == 1


def test_sqlite_alias_restore_and_first_hit(tmp_path, monkeypatch, capsys):
    src = tmp_path / 'mst'
    src.mkdir()
    monkeypatch.setattr(idx, 'MIN_INDEX_BYTES', 1)
    original = Mock(return_value={'original': True}, _jp_index=False)
    fp = types.SimpleNamespace(_load_mst_rows=original)
    ps = types.SimpleNamespace(_TABLES={}, MST_DIR=src, _load_ndjson=original)
    monkeypatch.setitem(sys.modules, 'ffbe_player', fp)
    path = src / 'F_MISSION_MST.ndjson'
    path.write_bytes(b'{"id":"1"}\n{"id":"1","x":"last"}\n')
    for name in idx._RESTORED:
        (src / name).write_bytes(b'{"id":"0"}\n')
    dest = tmp_path / 'test.db'
    idx.install_sqlite_ndjson_hook(ps, dest)
    assert idx.build_sqlite_index(src, dest)
    try:
        assert len(fp._load_mst_rows(path.name)['__rows__']) == 2
        assert ps._load_ndjson(path.name, 'id')['1']['x'] == 'last'
        for name in idx._RESTORED:
            assert fp._load_mst_rows(name)['original']
        log = capsys.readouterr().out
        assert 'JP_FAST_INDEX built tables=1' in log and log.count('JP_FAST_INDEX hit') == 1
    finally:
        idx._close_reader()


def test_code_digest_frozen_constants(tmp_path):
    code = compile('def f(): return 1', 'virtual.py', 'exec')
    def digest(items):
        nested = code.co_consts[0].replace(co_consts=((frozenset(items),),))
        loader = types.SimpleNamespace(get_code=lambda _: code.replace(co_consts=(nested,)))
        return idx.module_code_digest(tmp_path / 'virtual.py', 'virtual', loader)
    assert digest([1, 9, 17]) == digest([17, 9, 1]) != digest([1, 9, 18])


def test_module_digest_spec_only(tmp_path, monkeypatch):
    import sys
    loader = types.SimpleNamespace(get_data=lambda _: b'raw')
    mod = types.SimpleNamespace(__spec__=types.SimpleNamespace(loader=loader))
    monkeypatch.setitem(sys.modules, 'virtual', mod)
    assert idx.module_code_digest(tmp_path / 'virtual.py', 'virtual') == hashlib.sha256(b'raw').digest()


def test_module_digest_corrupt_archive(tmp_path, monkeypatch):
    import zipfile
    import zlib
    archive = tmp_path / 'app.imy'
    with zipfile.ZipFile(archive, 'w') as z:
        z.writestr('mod.py', b'raw')
    path = archive / 'mod.py'
    loader = types.SimpleNamespace(get_code=Mock(return_value=compile('pass', 'mod.py', 'exec')))
    assert idx.module_code_digest(path, 'mod', loader) == hashlib.sha256(b'raw').digest()
    loader.get_code.assert_not_called()
    monkeypatch.setattr(zipfile.ZipFile, 'read', Mock(side_effect=zlib.error))
    with pytest.raises(FileNotFoundError):
        idx.module_code_digest(path)
