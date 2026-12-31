"""Private 267 runtime. Derived master data is immutable for the life of a loaded table."""
from _thread import _local
from functools import wraps

import _ios_wave1 as _w1

_state = _local()
_indexes = {}


def _index(kind, rows, build):
    # Keep a strong reference, so a clear/reload of player_state._TABLES cannot
    # alias a recycled object id. Publish only fully built, read-only values.
    previous = _indexes.get(kind)
    if previous is None or previous[0] is not rows or previous[1] != len(rows):
        try:
            value = build(rows)
        except (KeyError, TypeError, ValueError, OverflowError, AttributeError):
            value = None  # malformed table: preserve original per-query errors
        previous = rows, len(rows), value
        _indexes[kind] = previous
    return previous[2]


def experience(rows, pattern, key, level, need):
    def build(source):
        index = {}
        for row in source:
            pid = str(row.get(key, ''))
            try:
                amount = int(row.get(need, 0))
                number = int(row.get(level, 0))
            except (TypeError, ValueError):
                continue
            index.setdefault(pid, {})[number] = amount  # last valid row wins
        return index

    result = _index(('exp', key, level, need), rows, build)
    return None if result is None else result.get(pattern, {}).copy()


def awakening(rows, group, level):
    def build(source):
        changes = {}
        for row in source:
            name = row['JPW8Vs40']
            if type(name) is not str:
                continue  # original compares the raw column with a string
            number = int(row['f8vk4JrD'])
            if number <= 0:
                continue
            if number > 64:
                return None  # bound memory for unexpected modded tables
            bonus = str(row.get('3X2V5mxS') or '').split(',')
            if len(bonus) == 6 and all(v.isdigit() for v in bonus):
                at = changes.setdefault(name, {}).setdefault(number, [0] * 6)
                for i, v in enumerate(bonus):
                    at[i] += int(v)  # all duplicates contribute
        result = {}
        for name, delta in changes.items():
            levels = [(0,) * 6]
            for number in range(1, max(delta) + 1):
                levels.append(tuple(a + b for a, b in zip(levels[-1], delta.get(number, levels[0]))))
            result[name] = levels
        return result

    result = _index('nv', rows, build)
    if result is None:
        return None
    levels = result.get(group)
    return list(levels[min(level, len(levels) - 1)]) if levels else [0] * 6


def request(fn):
    """Count the entire local request, including code outside reply_pipeline."""
    @wraps(fn)
    def measured(*args, **kwargs):
        outer = getattr(_state, 'counters', None)
        stats = _state.counters = [0] * 6
        try:
            return fn(*args, **kwargs)
        finally:
            _state.counters = outer
            _w1.mark('w5_groups', *stats[:3])
            _w1.mark('w5_save', *stats[3:])
    return measured


def count(index, amount=1):
    counters = getattr(_state, 'counters', None)
    if counters is not None:
        counters[index] += amount
    elif index in (0, 1, 3, 4, 5):
        # Background work has no request number.
        _w1.mark('w5_outside', index, amount)


def groups(fn):
    @wraps(fn)
    def measured(*args, **kwargs):
        count(0)
        start = _w1.now()
        try:
            return fn(*args, **kwargs)
        finally:
            count(2, _w1.now() - start)
    return measured


def pipeline(samples, complete):
    # Only pinned static Step keys. No request payloads, ids or user text.
    _w1.mark('w5_pipeline', len(samples), sum(t for t, _, _ in samples), complete)
    for elapsed, i, key in sorted(samples, reverse=True)[:8]:
        _w1.mark('w5_step_' + key, i, elapsed)
