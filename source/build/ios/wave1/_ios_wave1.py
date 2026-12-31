"""Diagnostic-only counters. All absolute timestamps come from the native sink."""
from _thread import _local
from functools import wraps
from time import monotonic_ns

from _exv_cc import _wave1 as _sink

_state = _local()


def mark(event, a=0, b=0, c=0):
    _sink(event, int(a), int(b), int(c))


def now():
    return monotonic_ns() // 1000


def startup_state(path):
    """Match the already loaded save within a batch, without logging path or data."""
    import os
    trial = os.environ.get('EXVKR_W1_TRIAL')
    if not trial:
        return
    try:
        import hashlib
        digest = hashlib.sha256(trial.partition('-')[0].encode() + b'\0')
        size = 0
        with open(path, 'rb') as stream:
            for block in iter(lambda: stream.read(65536), b''):
                digest.update(block)
                size += len(block)
        raw = digest.digest()
        mark('trial_save', size, int.from_bytes(raw[:8], 'big', signed=True),
             int.from_bytes(raw[8:16], 'big', signed=True))
    except Exception:
        # Missing evidence invalidates the comparison, never a game launch.
        mark('trial_save_error')


def cow_package_missing():
    """Wave 2 only. A broken or ambiguous lookup must keep the original path."""
    try:
        from importlib.util import find_spec
        return find_spec('cryptography') is None
    except Exception:
        return False


def tables(event):
    """Aggregate table cache calls within one thread and one phase."""
    def wrap(fn):
        @wraps(fn)
        def measured(*args, **kwargs):
            outer = getattr(_state, 'tables', None)
            counters = _state.tables = [0, 0, 0]
            mark(event + '_begin')
            try:
                return fn(*args, **kwargs)
            finally:
                _state.tables = outer
                mark(event + '_end')
                mark('tables', *counters)
        return measured
    return wrap


def table(hit, started):
    stats = getattr(_state, 'tables', None)
    if stats is not None:
        stats[0] += 1
        stats[1] += int(hit)
        stats[2] += now() - started


def scan(fn):
    @wraps(fn)
    def measured(*args, **kwargs):
        outer = getattr(_state, 'files', None)
        counts = _state.files = [0, 0, 0]
        mark('scan_begin', kwargs.get('force_hash', False))
        try:
            result = fn(*args, **kwargs)
            mark('scan_result', result['scanned'], result['invalidated'], result.get('cached', False))
            return result
        finally:
            _state.files = outer
            mark('scan_end', *counts)
    return measured


def hashed(size, started):
    counts = getattr(_state, 'files', None)
    if counts is not None:
        counts[0] += 1
        counts[1] += size
        counts[2] += now() - started


def slow(line, started):
    elapsed = now() - started
    if elapsed >= 5000:
        mark('compat_slow', line, elapsed)
