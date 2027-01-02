"""Full-read proofs for the pinned iOS 268 master scan, under _MST_INDEX_LOCK."""
from functools import cache
import hashlib
import json
import os
from pathlib import Path
import stat
import tempfile

import _ios_wave1 as _w1
import _ios_wave3 as _w3

FORMAT = 1
CACHE = '.mst_wave5_proofs.json'
STAMPS = '.mst_dat_stamps.json'
MANIFEST = 'exvius/data/installed.json'
_previous = {}  # Only a completed scan may publish process-local proofs.


def atomic_text(path, text):
    fd, tmp = tempfile.mkstemp(prefix='.w5-', dir=path.parent)
    try:
        with os.fdopen(fd, 'w', encoding='utf-8') as stream:
            stream.write(text)
        os.replace(tmp, path)
    finally:
        try:
            os.unlink(tmp)
        except FileNotFoundError:
            pass


def _identity(info):
    if (stat.S_ISREG(info.st_mode) and info.st_ino and info.st_ctime_ns
            and info.st_mtime_ns and info.st_size >= 0):
        return _w3._identity(info)
    return None


def identity(path):
    try:
        return _identity(path.lstat())
    except OSError:
        return None


def _read(path, *, digest_only=False):
    """Capture the descriptor actually read, including a final path check."""
    before = identity(path)
    with path.open('rb') as f:
        opened = _identity(os.fstat(f.fileno()))
        if digest_only:
            h, length = hashlib.sha256(), 0
            for chunk in iter(lambda: f.read(262144), b''):
                h.update(chunk)
                length += len(chunk)
            data = h.hexdigest()
        else:
            data = f.read()
            length = len(data)
        after = _identity(os.fstat(f.fileno()))
    proof = (before if before and before == opened == after == identity(path)
             and before[2] == length else None)
    return data, proof, length


def _checked(path):
    info = identity(path)
    if not info or info[2] > 4 * 1024 * 1024:
        raise ValueError('Invalid metadata')
    raw, checked, _ = _read(path)
    if checked != info:
        raise ValueError('Unstable metadata')
    return raw, checked


def _json(obj):
    return json.dumps(obj, sort_keys=True, separators=(',', ':'))


def _hash(data):
    return hashlib.sha256(data).hexdigest()


@cache
def _verifier():
    # Both modules are immutable inside the signed app. Hash their deployed
    # bytes once per process, including the injected jp_korean.py checks.
    helper = Path(__file__)
    return _hash(helper.with_name('jp_korean.py').read_bytes() + b'\0' + helper.read_bytes())


def generation(root):
    """Require both the native up-to-date verdict and stable on-disk evidence."""
    if not _w3._SUPPORTED:
        return None
    try:
        from _exv_cc import _wave5_current
        if not _wave5_current():
            return None
        manifest = root / MANIFEST
        for name in ('pending.json', 'install-progress.json'):
            try:
                (manifest.parent / name).lstat()
                return None
            except FileNotFoundError:
                pass
        raw, info = _checked(manifest)
        data = json.loads(raw)
        if (not isinstance(data, dict) or type(data.get('revision')) is not int
                or data['revision'] != 25 or not isinstance(data.get('packs'), list)
                or len(data['packs']) != 14):
            return None
        ids = set()
        for pack in data['packs']:
            if (not isinstance(pack, dict) or not isinstance(pack.get('id'), str) or not pack['id']
                    or not _valid_hash(pack.get('sha256')) or pack['id'] in ids):
                return None
            ids.add(pack['id'])
        directory = root.lstat()
        if not stat.S_ISDIR(directory.st_mode) or not directory.st_ino:
            return None
        return [271, data['revision'], directory.st_dev, directory.st_ino, *info, _hash(raw), _verifier()]
    except (ImportError, OSError, ValueError, TypeError, RecursionError):
        return None


class IndexFiles:
    """One directory listing. Re-stat actual candidates and fall back on uncertainty."""
    def __init__(self, root, dirs, candidates, original):
        self.root, self.candidates, self.original = root, candidates, original
        self.dirs = []
        self.valid = True
        try:
            for parts in dirs:
                path = root.joinpath(*parts)
                before = self._version(path)
                names = set()
                if before:
                    with os.scandir(path) as entries:
                        for entry in entries:
                            if entry.name.casefold().endswith('.i'):
                                names.add(entry.name.casefold())
                if before != self._version(path):
                    self.valid = False
                self.dirs.append((path, before, names))
        except OSError:
            self.valid = False

    @staticmethod
    def _version(path):
        try:
            s = path.stat()
        except FileNotFoundError:
            return None
        return s.st_dev, s.st_ino, s.st_mtime_ns, s.st_ctime_ns

    def older(self, token, name, when):
        if self.valid:
            try:
                candidates = self.candidates(token, name)
                for path, initial, names in self.dirs:
                    if initial != self._version(path):
                        self.valid = False
                        break
                    for candidate in candidates:
                        if candidate.casefold() in names:
                            info = (path / candidate).stat()
                            if stat.S_ISREG(info.st_mode) and when > info.st_mtime_ns:
                                return True
                else:
                    return False
            except OSError:
                self.valid = False
        return self.original(self.root, token, name, when)


def _valid_hash(value):
    return type(value) is str and len(value) == 64 and all(c in '0123456789abcdef' for c in value)


def _matches(stamp, proof):
    return (type(proof) is list and len(proof) == 6 and all(type(n) is int for n in proof[:5])
            and _valid_hash(proof[-1]) and type(stamp) is dict
            and type(stamp.get('size')) is int and type(stamp.get('mtime_ns')) is int
            and (stamp.get('size'), stamp.get('mtime_ns'), stamp.get('sha256')) == (proof[2], proof[3], proof[5]))


class Store:
    def __init__(self, root, bypass=False):
        self.root = root
        self.generation = generation(root)
        self.proofs = {}
        self.patch = {}
        self.stamp_id = None
        self.code = 0  # bypass
        if self.generation is None or bypass:
            return
        try:
            raw, _ = _checked(root / CACHE)
            cache = json.loads(raw)
            if type(cache) is not dict or cache.pop('checksum', None) != _hash(_json(cache).encode()):
                raise ValueError('Broken cache')
            stamps, stamp_id = _checked(root / STAMPS)
            if (type(cache.get('format')) is not int or cache['format'] != FORMAT
                    or cache['generation'] != self.generation or cache['stamps'] != _hash(stamps)):
                raise ValueError('Stale generation')
            index = json.loads(stamps)
            files, patch = cache['files'], cache['patch']
            if type(index) is not dict or type(files) is not dict or type(patch) is not dict:
                raise ValueError('Invalid proof set')
            for key, value in files.items():
                if not _matches(index.get(key), value):
                    raise ValueError('Unverified index')
            for key, entry in patch.items():
                if (key not in files or type(entry) is not list or len(entry) != 2
                        or not _valid_hash(entry[0]) or entry[1] not in ('ok', 'extended', 'ko_superset')):
                    raise ValueError('Invalid patch proof')
            self.proofs, self.patch, self.stamp_id, self.code = files, patch, stamp_id, 1
        except (OSError, KeyError, TypeError, ValueError, RecursionError) as exc:
            # A missing/corrupt cache in a writable install must be rebuilt
            # from full reads. An inaccessible store uses 268's offline path.
            if isinstance(exc, PermissionError) or not os.access(root, os.W_OK):
                self.generation = None
                return
            self.code = 2  # missing, malformed or changed

    def lookup(self, key, path, info):
        value = self.proofs.get(key)
        if (value and info and list(info) == value[:5] and info == identity(path)
                and self.stamp_id == identity(self.root / STAMPS)):
            return value[-1]
        return None

    def write(self, proofs, patch, expected):
        if not self.generation or self.generation != generation(self.root):
            return False
        raw, stamp_id = _checked(self.root / STAMPS)
        disk = json.loads(raw)
        if type(disk) is not dict or disk != expected:
            return False
        files = {k: v for k, v in proofs.items() if _matches(disk.get(k), v)}
        patch = {k: p for k, p in patch.items() if k in files}
        if self.stamp_id == stamp_id and (self.proofs, self.patch) == (files, patch):
            return True
        payload = dict(format=FORMAT, generation=self.generation, stamps=_hash(raw),
                       files=files, patch=patch)
        payload['checksum'] = _hash(_json(payload).encode())
        atomic_text(self.root / CACHE, _json(payload))
        return True


class PatchProofs(dict):
    """A successful patch verdict may be reused only with its full input digest."""
    def __init__(self, root, indexes):
        super().__init__()
        self.store = Store(root)
        self.indexes = indexes
        self.statuses = {}
        self.hits = 0

    def lookup(self, target, spec, token):
        before = identity(target)
        if not before or self.indexes.older(token, target.name, before[3]):
            return None
        key = target.relative_to(self.store.root).as_posix()
        entry = self.store.patch.get(key)
        if not entry or entry[0] != _hash(_json(spec).encode()):
            return None
        digest = self.store.lookup(key, target, before)
        if not digest or (entry[1] == 'ok' and digest != spec['sha256']):
            return None
        self.hits += 1
        self[target] = before, digest
        self.statuses[target] = entry
        return entry[1]

    def remember(self, path, info, digest, spec, result):
        if info and info == identity(path):
            self[path] = info, digest
            self.statuses[path] = [_hash(_json(spec).encode()), result]


def patch_read(target):
    raw, info, _ = _read(target)
    return raw, info, _hash(raw)


class DigestScan:
    """Only a complete SHA-256 read or a checked prior proof may populate new."""
    def __init__(self, root, bypass, seeds, indexes):
        global _previous
        old, _previous = _previous, {}  # Drop even on an interrupted scan.
        self.store = Store(root, bypass)
        self.indexes = indexes
        self.enabled = _w3._SUPPORTED and not bypass
        manifest = root / MANIFEST
        # Isolate install/repair transitions even while the native gate is off.
        self.scope = (root, tuple(self.store.generation) if self.store.generation else
                      (identity(manifest), identity(manifest.with_name('pending.json')),
                       identity(manifest.with_name('install-progress.json'))))
        self.old = old.get(self.scope, {}) if self.enabled else {}
        self.seeds = seeds if isinstance(seeds, PatchProofs) else None
        if self.seeds is not None and self.seeds.store.generation != self.store.generation:
            self.seeds = None
        self.hits = self.saved_bytes = self.from_disk = 0
        self.new, self.patch = {}, {}
        self.failed = False

    def digest(self, path, key, info, previous, older, read):
        current = _identity(info)
        if current and current != identity(path):
            # DirEntry.stat follows symbolic links and can refer to a replaced
            # inode. Preserve the original full read without registering it.
            return read(path)
        result = None
        seed = self.seeds.get(path) if self.seeds is not None else None
        if self.enabled and current and not older and previous and previous[:2] == current[2:4]:
            if self.store.generation and seed == (current, previous[2]) and identity(path) == current:
                result = seed[1]
            elif self.store.lookup(key, path, current) == previous[2]:
                result = previous[2]
                self.from_disk += 1
                if key in self.store.patch:
                    self.patch[key] = self.store.patch[key]
            elif self.old.get(key) == (current, previous[2]) and identity(path) == current:
                result = previous[2]
        if result is not None:
            self.hits += 1
            self.saved_bytes += current[2]
        else:
            if not _w3._SUPPORTED or not current:
                return read(path)
            start = _w1.now()
            result, checked, length = _read(path, digest_only=True)
            _w1.hashed(length, start)
            if checked != current:
                self.failed = True
                return read(path)
        # A first or forced scan must read every byte, but can still carry a
        # matching patch verdict forward once that independent read succeeds.
        if seed == (current, result):
            self.patch[key] = self.seeds.statuses[path]
        self.new[key] = [*current, result]
        return result

    def finish(self, stamps, failed):
        global _previous
        saved = False
        if not failed and not self.failed:
            try:
                saved = self.store.write(self.new, self.patch, stamps)
            except (OSError, TypeError, ValueError, RecursionError):
                pass
            if not saved and _w3._SUPPORTED:
                _previous = {self.scope: {k: (tuple(v[:5]), v[5]) for k, v in self.new.items()
                                          if _matches(stamps.get(k), v)}}
        _w1.mark('w5_proofs', self.store.code, self.from_disk, saved)


def stamp_reason(stamped, version, signature, repair, exists):
    if repair:
        return 'old_repair'
    if not stamped:
        return 'format' if exists else 'absent'
    parts = stamped.split('|', 2)
    if len(parts) < 2 or len(parts[1]) != 16 or any(c not in '0123456789abcdef' for c in parts[1]):
        return 'format'
    if parts[0] != version:
        return 'version'
    return 'signature' if parts[1] != signature else 'hit'
