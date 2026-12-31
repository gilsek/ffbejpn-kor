"""Read-only shortcuts for the pinned 267 startup. No saved responses or player state."""
from _thread import _local
from functools import lru_cache, wraps
import json
from pathlib import Path
import stat

import _ios_wave1 as _w1
import _ios_wave3 as _w3

_state = _local()


def before_read(path):
    if _w3._SUPPORTED:
        try:
            info = path.lstat()
            if stat.S_ISREG(info.st_mode) and info.st_ino and info.st_ctime_ns:
                return _w3._identity(info)
        except OSError:
            pass
    return None


def remember_exact(verified, path, before, size, digest):
    """Called only on the original full-file SHA match, before any patching."""
    if before and size == before[2] and _w3._unchanged(path, before):
        verified[path] = before, digest


def seed_scan(scan, verified):
    # Single hand-off inside the existing index lock. DigestScan still checks
    # the previous on-disk digest, older indexes and a fresh per-path lstat.
    if verified and scan.enabled:
        for path, proof in verified.items():
            scan.old[scan.root, path] = proof
        _w1.mark('patch_verified', len(verified), sum(proof[0][2] for proof in verified.values()))


def catalogue(fn):
    """Memoize only the two static lookup functions during a private, read-only pass."""
    @wraps(fn)
    def lookup(ps):
        trial = getattr(_state, 'trial', None)
        if trial is None or trial[0] is not ps:
            return fn(ps)
        cache = trial[1]
        if fn in cache:
            trial[2] += 1
        else:
            cache[fn] = fn(ps)
        return cache[fn]
    return lookup


def _still_current(fn, ps, old):
    # The original functions check all six file signatures before returning
    # their cached objects. Item metadata returns a fresh pair of references.
    new = fn(ps)
    if isinstance(old, tuple):
        return len(new) == len(old) and all(a is b for a, b in zip(old, new))
    return new is old


def check_inventory(ps, data, needs_scan, trim):
    """Only certify a no-op. Actual merges, sales, budget clamps and errors run in 267."""
    inv = data.get('inventory') if type(data) is dict else None
    items = inv.get('items') if type(inv) is dict else None
    currencies = data.get('currencies', {}) if type(data) is dict else None
    if (type(items) is not list or type(currencies) is not dict
            or getattr(_state, 'trial', None) is not None or not needs_scan(items)):
        return trim(ps, data)

    # 267 only edits the list, each row's count and currencies.gil. Keep
    # every writable object private. Never replace the player's collections.
    trial = [ps, {}, 0]
    accepted = False
    try:
        copy = [row.copy() if isinstance(row, dict) else row for row in items]
        probe = {'inventory': {'items': copy}, 'currencies': currencies.copy()}
        _state.trial = trial
        try:
            result = trim(ps, probe)
        finally:
            del _state.trial
        accepted = (result == (0, 0) and copy == items and probe['currencies'] == currencies
                    and all(_still_current(fn, ps, old) for fn, old in trial[1].items()))
    except Exception:
        # Preserve the original error handling and dirty flag path.
        pass
    _w1.mark('inventory_probe', len(trial[1]), trial[2], accepted)
    return (0, 0) if accepted else trim(ps, data)


class _Translations:
    """Only get, membership and indexing are used by both pinned reply wrappers."""
    def __init__(self, path):
        self.path = path
        self.data = None

    def _load(self):
        if self.data is None:
            start = _w1.now()
            self.data = json.loads(self.path.read_text(encoding='utf-8'))
            _w1.mark('translation_load', self.path.name == 'jp_monster_skills_ko.json',
                     len(self.data), _w1.now() - start)
        return self.data

    def get(self, key):
        return self._load().get(key)

    def __contains__(self, key):
        return key in self._load()

    def __getitem__(self, key):
        return self._load()[key]


@lru_cache(maxsize=2)
def _bundled(path):
    return _Translations(path)


def translations(source, kind):
    path = Path(source).with_name(f'jp_monster_{kind}_ko.json')
    # Only the two immutable files validated in the original IPA may be lazy.
    # An external engine overlay must still read its own copy at installation.
    if path.parent == Path(__file__).parent and path.parent.name == 'engine_app':
        return _bundled(path)
    return json.loads(path.read_text(encoding='utf-8'))
