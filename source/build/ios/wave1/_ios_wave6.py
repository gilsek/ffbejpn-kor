"""267 only. Never forward player values, paths, file identifiers or row text."""
from _thread import _local
from functools import wraps

from _exv_cc import _wave6_mission, _wave6_request
import _ios_wave1 as _w1

_state = _local()


def request(fn):
    @wraps(fn)
    def measured(*args, **kwargs):
        outer = getattr(_state, 'pipeline', None)
        selected = _wave6_request() in (7, 8, 9)
        stats = _state.pipeline = [None, {}] if selected else None
        try:
            return fn(*args, **kwargs)
        finally:
            _state.pipeline = outer
            if stats is not None:
                for index, values in sorted(stats[1].items()):
                    _w1.mark('w6_wrap', index, *values)
    return measured


def returned():
    """Called once when the inner ffbe_pipeline is leaving, after Wave 5 marks."""
    stats = getattr(_state, 'pipeline', None)
    if stats is not None:
        stats[0] = _w1.now()


def wrapper(index):
    # Installed on the pinned reply wrappers only. Each unwind consumes
    # exactly the interval since its inner callee returned, including early
    # returns and exceptions. No profiler, tracing hook or per-step I/O.
    def decorate(fn):
        @wraps(fn)
        def measured(*args, **kwargs):
            stats = getattr(_state, 'pipeline', None)
            if stats is None:
                return fn(*args, **kwargs)
            try:
                return fn(*args, **kwargs)
            finally:
                if stats[0] is not None:
                    end = _w1.now()
                    row = stats[1].setdefault(index, [0, 0])
                    row[0] += 1
                    row[1] += end - stats[0]
                    stats[0] = end
        return measured
    return decorate


def deletion(totals, reason, token, result):
    removed, failed = result
    scope = reason + (100 if isinstance(token, str) and token and _wave6_mission(token) else 0)
    row = totals.setdefault(scope, [0, 0, 0])
    row[0] += 1
    row[1] += removed
    row[2] += failed


def deletions(totals):
    for scope, (calls, removed, failed) in sorted(totals.items()):
        _w1.mark('w6_unlink', scope, calls, removed)
        if failed:
            _w1.mark('w6_unlink_error', scope, failed)


def failure(report, copy, reason, count=-1):
    if report is not None:
        report[copy] = (reason, count)


def mismatch(index, expected, registered, report, primary, ios_ok, sync_ok):
    # Prefer the ultimately failing copy, not an early miss later repaired.
    slot = 2 if not ios_ok else 1 if not sync_ok else 0
    why, actual = report.get(slot, (8, -1))
    if slot == 0 and primary == 'missing':
        why = 1
    _w1.mark('w6_patch', index, actual, expected)
    _w1.mark('w6_reason', index, registered, 100 * slot + why)
