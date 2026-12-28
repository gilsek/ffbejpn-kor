"""Optional W5 NDJSON cache. The game's post-read overlays always run."""
import hashlib
import json
import os
from pathlib import Path
import stat
import tempfile
import threading

DEFAULT_DB_NAME = 'jp_master_index.sqlite'
_building = set()
_lock = threading.Lock()
_db = {}
_logged_hits = set()
_reader = threading.local()
MIN_INDEX_BYTES = 256 * 1024


def _code_digest(value):
    # Fixed-width child digests preserve boundaries, including nested constants.
    import marshal
    from types import CodeType
    if isinstance(value, CodeType):
        fields = (value.co_code, value.co_names, value.co_varnames, value.co_freevars,
                  value.co_cellvars, value.co_consts, value.co_flags, value.co_argcount,
                  value.co_posonlyargcount, value.co_kwonlyargcount, value.co_name,
                  getattr(value, 'co_qualname', ''), getattr(value, 'co_exceptiontable', b''))
        return hashlib.sha256(b'C' + _code_digest(fields)).digest()
    if isinstance(value, (tuple, frozenset)):
        children = [_code_digest(item) for item in value]
        if isinstance(value, frozenset):
            return hashlib.sha256(b'F' + b''.join(sorted(children))).digest()
        return hashlib.sha256(b'T' + b''.join(children)).digest()
    return hashlib.sha256(b'V' + marshal.dumps(value, 2)).digest()


def module_code_digest(mod_file, mod_name=None, loader=None) -> bytes:
    path = Path(mod_file)
    try:
        return hashlib.sha256(path.read_bytes()).digest()
    except OSError:
        pass

    if loader is None and mod_name:
        import sys
        mod = sys.modules.get(mod_name)
        loader = getattr(getattr(mod, '__spec__', None), 'loader', None) or getattr(mod, '__loader__', None)
    if loader is not None:
        for method, arg in (('get_data', str(mod_file)), ('get_source', mod_name)):
            if arg is None:
                continue
            try:
                data = getattr(loader, method)(arg)
                if method == 'get_source' and isinstance(data, str):
                    data = data.encode('utf-8')
                if isinstance(data, (bytes, bytearray, memoryview)):
                    return hashlib.sha256(data).digest()
            except Exception:
                continue

    for archive in path.parents:
        if archive.suffix.lower() not in ('.imy', '.zip') or not archive.is_file():
            continue
        import zipfile, zlib
        try:
            with zipfile.ZipFile(archive) as z:
                return hashlib.sha256(z.read(path.relative_to(archive).as_posix())).digest()
        except (OSError, KeyError, RuntimeError, zipfile.BadZipFile, zipfile.LargeZipFile, zlib.error):
            continue
    if loader is not None and mod_name:
        from types import CodeType
        try:
            code = loader.get_code(mod_name)
            if isinstance(code, CodeType):
                return _code_digest(code)
        except Exception:
            pass
    raise FileNotFoundError(mod_file)


def file_sig(path):
    try:
        st = Path(path).lstat()
        if stat.S_ISREG(st.st_mode):
            return [str(path), st.st_dev, st.st_ino, st.st_size, st.st_mtime_ns, st.st_ctime_ns]
    except FileNotFoundError:
        return [str(path), None]
    except OSError:
        pass
    raise ValueError('unstable cache input')


def compact(value):
    return json.dumps(value, ensure_ascii=False, separators=(',', ':'), allow_nan=False)


def digest(value):
    return hashlib.blake2b(compact(value).encode(), digest_size=24).hexdigest()


def atomic(path, raw):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp = tempfile.mkstemp(dir=path.parent, prefix='.mst-')
    try:
        with os.fdopen(fd, 'wb') as stream:
            stream.write(raw)
            stream.flush()
            os.fsync(stream.fileno())
        os.replace(tmp, path)
    finally:
        try:
            os.unlink(tmp)
        except FileNotFoundError:
            pass


def save_json_cache(path, sig, data):
    try:
        atomic(path, compact([sig, data, digest([sig, data])]).encode())
        return True
    except (OSError, TypeError, ValueError):
        return False


def load_json_cache(path, expected_sig):
    try:
        sig, data, check = json.loads(Path(path).read_bytes())
        if sig == expected_sig and digest([sig, data]) == check:
            return data
    except (OSError, ValueError, TypeError, RecursionError):
        pass
    return None


def _source(path):
    with path.open(encoding='utf8') as f:
        for line in f:
            line = line.strip()
            if line:
                yield json.loads(line)


def _files(root):
    return [sig for p in sorted(root.resolve().glob('*.ndjson'))
            if p.name not in _RESTORED and not p.is_symlink() and len(sig := file_sig(p)) == 6 and sig[3] >= MIN_INDEX_BYTES]


def build_sqlite_index(mst_dir, sqlite_path):
    import sqlite3
    root, dest = Path(mst_dir).resolve(), Path(sqlite_path).resolve()
    before = _files(root)
    dest.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp = tempfile.mkstemp(dir=dest.parent, prefix='.index-')
    os.close(fd)
    try:
        db = sqlite3.connect(tmp)
        try:
            db.execute('CREATE TABLE masters (name TEXT PRIMARY KEY, sig TEXT, payload BLOB, check_sum BLOB)')
            for sig in before:
                p = Path(sig[0])
                try:
                    data = compact(list(_source(p))).encode()
                except (ValueError, RecursionError):
                    # Keep parse errors on the original streaming path.
                    continue
                db.execute('INSERT INTO masters VALUES(?,?,?,?)',
                           (p.name, compact(sig), data, hashlib.sha256(data).digest()))
            count = db.execute('SELECT COUNT(*) FROM masters').fetchone()[0]
            db.execute('PRAGMA user_version=7')
            db.commit()
        finally:
            db.close()
        if before != _files(root):
            return False
        os.replace(tmp, dest)
        print('JP_FAST_INDEX built tables=%d' % count, flush=True)
        return True
    finally:
        try:
            os.unlink(tmp)
        except FileNotFoundError:
            pass


def _open(path):
    import sqlite3
    return sqlite3.connect(path.resolve().as_uri() + '?mode=ro', uri=True, timeout=0.03)


def ensure_sqlite_index_background(mst_dir, sqlite_path=None):
    root = Path(mst_dir).resolve()
    dest = Path(sqlite_path).resolve() if sqlite_path else root.parent / DEFAULT_DB_NAME
    with _lock:
        if dest in _building:
            return False
        _building.add(dest)

    def worker():
        try:
            if dest.is_file():
                try:
                    db = _open(dest)
                    try:
                        if (db.execute('PRAGMA user_version').fetchone() == (7,) and
                                [v[0] for v in db.execute('SELECT sig FROM masters ORDER BY sig')] ==
                                sorted(compact(sig) for sig in _files(root))):
                            return
                    finally:
                        db.close()
                except Exception:
                    pass
            if root.is_dir():
                if not build_sqlite_index(root, dest):
                    print('JP_FAST_INDEX skipped changed inputs', flush=True)
        except Exception as exc:
            print('JP_FAST_INDEX unavailable %s' % type(exc).__name__, flush=True)
        finally:
            with _lock:
                _building.discard(dest)
    try:
        threading.Thread(target=worker, name='mst-index', daemon=True).start()
        return True
    except RuntimeError:
        with _lock:
            _building.discard(dest)
        return False


# The packaged Android player_state is bytecode. Keep its restored_master
# merge (including description overrides) on the original path.
_RESTORED = frozenset({
    'F_UNIT_EX_BONUS_MST.ndjson', 'F_UNIT_SERIES_NV_PIECE_MST.ndjson',
    'F_SUBLIMATION_RECIPE_MST.ndjson', 'F_ABILITY_MST.ndjson',
    'F_ABILITY_EXPLAIN_MST.ndjson', 'F_UNIT_SERIES_LV_ACQUIRE_MST.ndjson',
    'F_UNIT_SERIES_POWER_UP_POINT_MST.ndjson',
})


def install_sqlite_ndjson_hook(target_module=None, sqlite_path=None):
    if target_module is None:
        import player_state as target_module
    root = Path(target_module.MST_DIR).resolve()
    _db[root] = Path(sqlite_path).resolve() if sqlite_path else root.parent / DEFAULT_DB_NAME
    original = target_module._load_ndjson
    if getattr(original, '_jp_index', False):
        return True

    def load(fname, key_token=None):
        cache = target_module._TABLES
        key = (fname, key_token)
        if key in cache or fname in _RESTORED:
            return original(fname, key_token)
        source = rows(Path(target_module.MST_DIR) / fname)
        if not isinstance(source, list):
            return original(fname, key_token)
        if key_token:
            result = {str(row.get(key_token, '')): row for row in source}
        else:
            result = {'__rows__': source} if source else {}
        return cache.setdefault(key, result)

    load._jp_index = True
    target_module._load_ndjson = load
    # ffbe_player binds this alias before the overlay is installed.
    import sys
    fp = sys.modules.get('ffbe_player')
    if fp is not None and getattr(fp, '_load_mst_rows', None) is original:
        fp._load_mst_rows = load
    return True


def start_after_prewarm(mst_dir):
    root = Path(mst_dir).resolve()
    dest = _db.get(root)
    return dest is not None and ensure_sqlite_index_background(root, dest)


def _close_reader():
    db = getattr(_reader, 'db', None)
    if db is not None:
        _reader.db = None
        db.close()


def _connection(path):
    sig = file_sig(path)
    if getattr(_reader, 'db', None) is not None and _reader.sig == sig:
        return _reader.db
    _close_reader()
    if len(sig) != 6:
        return None
    db = _open(path)
    try:
        if file_sig(path) != sig or db.execute('PRAGMA user_version').fetchone() != (7,):
            db.close()
            return None
    except Exception:
        db.close()
        raise
    _reader.sig, _reader.db = sig, db
    return db


def rows(path):
    p = Path(path)
    try:
        if p.stat().st_size < MIN_INDEX_BYTES:
            return _source(p)
        p = p.resolve(strict=True)
        dest = _db.get(p.parent)
        if dest is not None:
            sig = file_sig(p)
            db = _connection(dest)
            if db is not None:
                result = db.execute('SELECT payload,check_sum FROM masters WHERE name=? AND sig=?',
                                    (p.name, compact(sig))).fetchone()
                if result and hashlib.sha256(result[0]).digest() == result[1]:
                    parsed = json.loads(result[0])
                    if type(parsed) is list and file_sig(p) == sig:
                        if dest not in _logged_hits:
                            with _lock:
                                if dest not in _logged_hits:
                                    _logged_hits.add(dest)
                                    print('JP_FAST_INDEX hit ' + p.name, flush=True)
                        return parsed
    except Exception:
        _close_reader()
    return _source(p)
