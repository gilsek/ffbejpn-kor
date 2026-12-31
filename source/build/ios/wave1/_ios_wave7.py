"""Shared Python shortcuts for the private staging copy."""
import hashlib
import json
import os
from pathlib import Path
import threading
from functools import lru_cache
import jp_fast_index as index


def forced():
    return os.getenv('EXVKR_FORCE_MST_VERIFY') == '1'


@lru_cache(maxsize=1)
def _cccrypt():
    import ctypes as c
    fn = c.CDLL('/usr/lib/libSystem.B.dylib').CCCrypt
    ptr, size = c.c_void_p, c.c_size_t
    fn.argtypes = [c.c_uint32] * 3 + [ptr, size, ptr, ptr, size, ptr, size, c.POINTER(size)]
    fn.restype = c.c_int32
    return fn


def common_crypto(key, iv):
    """Raw CBC. The original verifier owns strict PKCS#7 and JSON checks."""
    if not isinstance(key, bytes) or not isinstance(iv, bytes):
        raise TypeError('CBC key and IV must be bytes')
    try:
        import ctypes as c
        fn = _cccrypt()
    except (AttributeError, ImportError, OSError):
        return None

    def decrypt(data):
        if not isinstance(data, bytes):
            raise TypeError('CBC data must be bytes')
        if len(key) != 16 or len(iv) != 16 or not data or len(data) % 16:
            raise ValueError('invalid CBC lengths')
        out = c.create_string_buffer(len(data))
        moved = c.c_size_t()
        if fn(1, 0, 0, key, len(key), iv, data, len(data), out, len(data), c.byref(moved)) or moved.value != len(data):
            raise ValueError('CBC failed')
        return out.raw
    return decrypt


def table_decryptor(token, iv):
    if token not in ('jTGeKc87', 'Nny6xD90', '94diC1bt', 'Y9yix20c'):
        return None
    if not isinstance(iv, bytes) or len(iv) != 16:
        raise ValueError('CBC IV must be 16 bytes')
    try:
        from _exv_cc import _wave7_table_cbc
    except ImportError:
        return None

    def decrypt(data):
        if not isinstance(data, bytes):
            raise TypeError('CBC data must be bytes')
        return _wave7_table_cbc(token, iv, data)
    return decrypt


def _signature(root, names):
    if not names or names != sorted(set(names)) or any(
            not n.endswith('.dat') or '/' in n or '\\' in n or ':' in n for n in names):
        raise ValueError('invalid patch names')
    entries = []
    for name in names:
        # The native target is mandatory. 267 permits absent mirrors, whose
        # subsequent creation/removal must nevertheless invalidate the proof.
        entries.append(_required(root / name))
        entries.extend(index.file_sig(parent / name) for parent in (root/'ffbe/mst', root/'ffbe/mst_ko'))
    return index.digest(entries)


def _required(path):
    sig = index.file_sig(path)
    if len(sig) != 6 or sig[3] <= 0:
        raise ValueError('missing patch input')
    return sig


def stamp_data(patch, native, names, stamp):
    return dict(format=8, files=names, patch_meta_sig=_required(patch),
                files_stat_sig=_signature(native, names), stamp=stamp.read_text(encoding='utf8'),
                verifier=_required(Path(__file__).resolve().with_name('jp_korean.py')))


def stamp_hit(patch, root, files):
    if forced():
        return False
    try:
        patch, root = Path(patch).resolve(strict=True), Path(root).resolve(strict=True)
        doc = json.loads((root/'mst_ko_patch.fast.json').read_bytes())
        check = doc.pop('check')
        return (index.digest(doc) == check and
                doc == stamp_data(patch, root.parent, sorted(files), root/'mst_ko_patch.stamp'))
    except (ValueError, AttributeError, KeyError, TypeError, OSError, RuntimeError):
        return False


def write_stamp(patch, root, files, expected, before):
    try:
        patch, root = Path(patch).resolve(strict=True), Path(root).resolve(strict=True)
        doc = stamp_data(patch, root.parent, sorted(files), root/'mst_ko_patch.stamp')
        if doc['stamp'] != expected or before != doc['patch_meta_sig']:
            return
        doc['check'] = index.digest(doc)
        index.atomic(root/'mst_ko_patch.fast.json', index.compact(doc).encode())
    except (OSError, ValueError, TypeError, RuntimeError, AttributeError):
        pass


def install_fast_save_state(module):
    cls = module.PlayerState
    original = cls.save
    if getattr(original, '_jp_fast_save_wrapped', False):
        return
    lock, last = threading.RLock(), {}

    def save(player, path, force=False):
        if player.mode != 'live' and not force:
            return False
        with lock:
            p = None

            def snapshot():
                return index.compact(module._serialise(player._persist_view(force=force))).encode()

            try:
                p = Path(path).resolve()
                # Only clear before taking the snapshot. A writer racing any
                # later operation can set dirty without being overwritten.
                player.dirty = False
                raw = snapshot()
                digest = hashlib.blake2b(raw, digest_size=24).digest()
                changed = force or p not in last or last[p] != (digest, index.file_sig(p))
                if changed:
                    index.atomic(p, raw)
                    last[p] = (digest, index.file_sig(p))
                if snapshot() != raw:
                    player.dirty = True
                return changed
            except Exception:
                # Do not retry a failed fsync through the legacy writer.
                # Neither a broken path nor a concurrent mutation may escape.
                if p is not None:
                    last.pop(p, None)
                player.dirty = True
                return False
    save._jp_fast_save_wrapped = True
    cls.save = save


def install(server):
    import player_state
    import ffbe_state
    install_fast_save_state(player_state)
    if os.getenv('EXVKR_DEBUG_WARN_NEWER') != '1':
        ffbe_state.warn_if_source_is_newer = lambda *a, **kw: None
    try:
        path = Path(server.st.STATE_FILE).resolve().parent.parent / index.DEFAULT_DB_NAME
        index.install_sqlite_ndjson_hook(player_state, path)
    except (ImportError, AttributeError, TypeError, OSError):
        pass


def after_prewarm():
    try:
        import player_state
        index.start_after_prewarm(player_state.MST_DIR)
    except (ImportError, AttributeError, TypeError, OSError, ValueError, RuntimeError):
        pass


def catalog_sig(ps, source):
    root = Path(ps.MST_DIR)
    here = Path(source).resolve().parent
    return [7, *[index.file_sig(root / ('F_' + name + '_MST.ndjson'))
                 for name in ('MEDAL_EXCHANGE', 'TICKET', 'ITEM')],
            *[index.file_sig(here / file) for file in (
                'jp_shops.json', 'gl_permanent_shops.json', 'gacha_authored.json',
                'jp_gacha.py', 'jp_compat.py')]]


def valid_currency_ids(ids):
    return type(ids) is list and bool(ids) and all(
        type(i) is str and i.isascii() and i.isdigit() for i in ids)


def currency_cache(ps, source):
    try:
        path = Path(ps.MST_DIR).parent / 'jp_exchange_currency_ids.cache.json'
        sig = catalog_sig(ps, source)
        ids = index.load_json_cache(path, sig)
        if valid_currency_ids(ids):
            return path, sig, frozenset(ids)
        return path, sig, None
    except (OSError, ValueError, AttributeError, TypeError):
        return None, None, None
