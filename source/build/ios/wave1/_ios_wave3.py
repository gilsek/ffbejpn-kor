"""Reuse verified master digests between consecutive scans under _MST_INDEX_LOCK."""
import stat
import sys

# Windows ctime is a creation time. Only use the Apple change timestamp.
_SUPPORTED = sys.platform in ('darwin', 'ios')
_previous = {}


def _identity(info):
    return (info.st_dev, info.st_ino, info.st_size, info.st_mtime_ns, info.st_ctime_ns)


def _unchanged(path, identity):
    try:
        current = path.lstat()
        return stat.S_ISREG(current.st_mode) and _identity(current) == identity
    except OSError:
        return False


class DigestScan:
    def __init__(self, root, bypass):
        global _previous
        self.enabled = _SUPPORTED and not bypass
        self.root = root
        self.old = _previous if self.enabled else {}
        # An interrupted scan must not leave any reusable state behind.
        _previous = {}
        self.new = {}
        self.hits = self.saved_bytes = 0

    def digest(self, path, info, previous, older_index, read):
        if (not self.enabled or older_index or not previous or not info.st_ino
                or not info.st_ctime_ns or not stat.S_ISREG(info.st_mode)
                or previous[:2] != (info.st_size, info.st_mtime_ns)):
            return read(path)

        key = self.root, path
        identity = _identity(info)
        saved = self.old.get(key)
        if saved == (identity, previous[2]) and _unchanged(path, identity):
            self.new[key] = saved
            self.hits += 1
            self.saved_bytes += info.st_size
            return saved[1]

        digest = read(path)
        if digest == previous[2] and _unchanged(path, identity):
            self.new[key] = (identity, digest)
        return digest

    def finish(self, invalidated):
        global _previous
        if not invalidated:
            _previous = self.new
