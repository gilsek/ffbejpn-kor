
from __future__ import annotations

import gzip
import hashlib
import stat
import json
import os
import re
import struct
import time
from pathlib import Path

PATCH_FILENAME = 'jp_story_ko_patch.json.gz'
STAMP_NAME = 'story_ko_patch.stamp'
STAMP_TAG = 'v2'

TOC_SORT_TARGETS = (
    '3033010101', '3071010601', '3112010202', '3112010502',
    '3135010101', '3135010102', '3135010302', '3135010802',
    '3199010102', '402020301', '429404404', '5000010101',
    '5000010802', '5000400702', '550611702', '551310603',
    '551410101', '551411602', '551412203', '551412204',
    '551412205', '551510202', '551611802', '554010603',
    '554011202', '554011902', '554060405', '650022102',
    '733040101', '76401010101', '76401010201', '833070101',
)


class _UnsupportedCpkError(Exception):
    pass

COMMA = '‚'
NAME_TAG = re.compile(
    r'^((?:<invalid_touchwait>)?[\r\n \t\u3000]*<name(?:_npc)?=([^>]+)>(?:<br>)?)',
    re.IGNORECASE,
)
TAIL = re.compile(
    r'((?:<wait=\d+>|<keywait>|<invalid_touchwait>|<br>|\s)+)$',
    re.IGNORECASE,
)
PAGE_TAG_RE = re.compile(
    r'((?:<wait=\d+>|<keywait>)*)<page>(?:<br>)?',
    re.IGNORECASE,
)
PAGE_TOKEN_RE = re.compile(r'\[PAGE\]\n?')

_UTF_TYPES = {
    0: ('B', 1),
    1: ('b', 1),
    2: ('H', 2),
    3: ('h', 2),
    4: ('I', 4),
    5: ('i', 4),
    6: ('Q', 8),
    7: ('q', 8),
    8: ('f', 4),
    9: ('d', 8),
    10: ('I', 4),
    11: ('II', 8),
}


def _crypt(buf: bytearray) -> None:
    m = 0x655F
    for i in range(len(buf)):
        buf[i] ^= m & 0xFF
        m = (m * 0x4115) & 0xFFFFFFFF


class _UtfTable:

    def __init__(self, chunk_off: int, raw: bytearray, enc: bool) -> None:
        if raw[:4] != b'@UTF':
            raise ValueError('Not an @UTF table')
        self.chunk_off = chunk_off
        self.raw = raw
        self.enc = enc
        self.dirty = False

        self.rows_off = struct.unpack_from('>I', raw, 0x08)[0] + 8
        self.strings_off = struct.unpack_from('>I', raw, 0x0C)[0] + 8
        self.data_off = struct.unpack_from('>I', raw, 0x10)[0] + 8
        num_cols = struct.unpack_from('>H', raw, 0x18)[0]
        self.row_len = struct.unpack_from('>H', raw, 0x1A)[0]
        self.num_rows = struct.unpack_from('>I', raw, 0x1C)[0]

        self.const_cols: dict[bytes, tuple[int, str]] = {}
        self.row_cols: dict[bytes, tuple[int, str]] = {}
        self.zero_cols: set[bytes] = set()

        pos = 0x20
        row_off = 0
        for _ in range(num_cols):
            flags = raw[pos]
            name_off = struct.unpack_from('>I', raw, pos + 1)[0]
            pos += 5
            name = self._cstr(name_off)
            storage = flags & 0xF0
            ctype = flags & 0x0F
            fmt, sz = _UTF_TYPES[ctype]
            if storage == 0x10:
                self.zero_cols.add(name)
            elif storage == 0x30:
                self.const_cols[name] = (pos, fmt)
                pos += sz
            elif storage == 0x50:
                self.row_cols[name] = (row_off, fmt)
                row_off += sz
            else:
                raise ValueError(f'Unknown @UTF storage flags: {flags:#x}')

    def _cstr(self, str_off: int) -> bytes:
        start = self.strings_off + str_off
        end = self.raw.find(b'\x00', start)
        if end < 0:
            return bytes(self.raw[start:])
        return bytes(self.raw[start:end])

    def has_col(self, name: bytes) -> bool:
        return name in self.row_cols or name in self.const_cols or name in self.zero_cols

    def get_int(self, row_idx: int, name: bytes) -> int:
        if name in self.row_cols:
            col_off, fmt = self.row_cols[name]
            off = self.rows_off + row_idx * self.row_len + col_off
            return struct.unpack_from('>' + fmt, self.raw, off)[0]
        if name in self.const_cols:
            off, fmt = self.const_cols[name]
            return struct.unpack_from('>' + fmt, self.raw, off)[0]
        if name in self.zero_cols:
            return 0
        raise KeyError(name)

    def set_int(self, row_idx: int, name: bytes, val: int) -> None:
        if name in self.row_cols:
            col_off, fmt = self.row_cols[name]
            off = self.rows_off + row_idx * self.row_len + col_off
            struct.pack_into('>' + fmt, self.raw, off, val)
            self.dirty = True
            return
        if name in self.const_cols:
            off, fmt = self.const_cols[name]
            struct.pack_into('>' + fmt, self.raw, off, val)
            self.dirty = True
            return
        raise KeyError(name)

    def get_str_bytes(self, row_idx: int, name: bytes) -> bytes:
        soff = self.get_int(row_idx, name)
        return self._cstr(soff)

    def _data_slice(self, row_idx: int, name: bytes) -> tuple[int, int]:
        if name in self.row_cols:
            col_off, fmt = self.row_cols[name]
            off = self.rows_off + row_idx * self.row_len + col_off
        elif name in self.const_cols:
            off, fmt = self.const_cols[name]
        else:
            raise KeyError(name)
        if fmt != 'II':
            raise ValueError(f'Column {name!r} is not a data column ({fmt})')
        doff, dsz = struct.unpack_from('>II', self.raw, off)
        return self.data_off + doff, dsz

    def get_data_bytes(self, row_idx: int, name: bytes) -> bytes:
        start, dsz = self._data_slice(row_idx, name)
        return bytes(self.raw[start:start + dsz])

    def set_data_bytes_inplace(self, row_idx: int, name: bytes, new_bytes: bytes) -> None:
        start, dsz = self._data_slice(row_idx, name)
        if len(new_bytes) != dsz:
            raise ValueError(f'Data size mismatch for {name!r}: {len(new_bytes)} != {dsz}')
        self.raw[start:start + dsz] = new_bytes
        self.dirty = True

    def to_disk_bytes(self) -> bytes:
        out = bytearray(self.raw)
        if self.enc:
            _crypt(out)
        return bytes(out)


def _read_chunk_table(fp, chunk_off: int, expected_magic: bytes) -> _UtfTable:
    fp.seek(chunk_off)
    hdr = fp.read(16)
    if len(hdr) < 16 or hdr[:4] != expected_magic:
        raise ValueError(f'Bad CPK chunk at {chunk_off}: {hdr[:4]!r}')
    size = struct.unpack_from('<Q', hdr, 8)[0]
    raw = bytearray(fp.read(size))
    if len(raw) != size:
        raise ValueError(f'Truncated @UTF chunk at {chunk_off}')
    enc = raw[:4] != b'@UTF'
    if enc:
        _crypt(raw)
    return _UtfTable(chunk_off, raw, enc)


def _split_rows(data: bytes) -> tuple[list[str], str, bool]:
    try:
        text = data.decode('utf-8-sig')
    except UnicodeDecodeError:
        text = data.decode('cp932')
    nl = '\r\n' if '\r\n' in text else '\n'
    return text.split(nl), nl, data.startswith(b'\xef\xbb\xbf')


def _join_rows(lines: list[str], nl: str, bom: bool) -> bytes:
    b = nl.join(lines).encode('utf-8')
    return b'\xef\xbb\xbf' + b if bom else b


def _ko_body(msg: str, page_tags) -> str:
    msg = msg.replace('\r', '').replace(',', COMMA)
    if isinstance(page_tags, list):
        it = iter(page_tags)
        msg = PAGE_TOKEN_RE.sub(lambda _m: next(it, '<page><br>'), msg)
        return msg.replace('\n', '<br>')
    page = page_tags or '<page><br>'
    return msg.replace('[PAGE]\n', page).replace('[PAGE]', page).replace('\n', '<br>')


def _apply_row_updates(orig_bytes: bytes, row_updates: dict[str, str]) -> bytes:
    lines, nl, bom = _split_rows(orig_bytes)
    out: list[str] = []
    changed = False
    for line in lines:
        rid, sep, body = line.partition(',')
        new_msg = row_updates.get(rid.strip()) if sep else None
        if new_msg is None:
            out.append(line)
            continue
        m = NAME_TAG.match(body)
        prefix = m.group(1) if m else ''
        page_matches = list(PAGE_TAG_RE.finditer(body))
        last_page_end = page_matches[-1].end() if page_matches else 0
        t = TAIL.search(body, last_page_end)
        page_tags = [
            (pm.group(1) or '') + '<page><br>'
            for pm in page_matches
        ] or ('<keywait><page><br>' if '<keywait><page>' in body.lower() else '<page><br>')
        new_line = rid + ',' + prefix + _ko_body(new_msg, page_tags) + (t.group(1) if t else '')
        if new_line != line:
            changed = True
        out.append(new_line)
    if not changed:
        return orig_bytes
    return _join_rows(out, nl, bom)


def patch_cpk_file(cpk_path: Path, row_updates: dict[str, str]) -> str:
    if not row_updates:
        return 'ok'
    with open(cpk_path, 'r+b') as fp:
        hdr = _read_chunk_table(fp, 0, b'CPK ')
        toc_off = hdr.get_int(0, b'TocOffset')
        content_off = hdr.get_int(0, b'ContentOffset') if hdr.has_col(b'ContentOffset') else toc_off
        if content_off == 0:
            content_off = toc_off
        align = (hdr.get_int(0, b'Align') if hdr.has_col(b'Align') else 2048) or 2048
        toc = _read_chunk_table(fp, toc_off, b'TOC ')

        target_row = -1
        for r in range(toc.num_rows):
            if toc.get_str_bytes(r, b'FileName').endswith(b'_event_text.txt'):
                target_row = r
                break
        if target_row < 0:
            return 'ok'

        file_off = toc.get_int(target_row, b'FileOffset')
        file_size = toc.get_int(target_row, b'FileSize')
        ext_size = toc.get_int(target_row, b'ExtractSize')

        fp.seek(toc_off + file_off)
        orig_bytes = fp.read(file_size)
        if len(orig_bytes) != file_size:
            raise ValueError(f'Truncated entry in {cpk_path}')
        if ext_size != file_size or orig_bytes[:8] == b'CRILAYLA':
            raise _UnsupportedCpkError(f'Compressed entry not supported in {cpk_path}')

        new_bytes = _apply_row_updates(orig_bytes, row_updates)
        if new_bytes == orig_bytes:
            return 'ok'

        fp.seek(0, os.SEEK_END)
        eof = fp.tell()
        pos = ((eof + align - 1) // align) * align
        if pos > eof:
            fp.write(b'\x00' * (pos - eof))
        fp.write(new_bytes)
        end_pos = pos + len(new_bytes)
        pad_end = ((end_pos + align - 1) // align) * align
        if pad_end > end_pos:
            fp.write(b'\x00' * (pad_end - end_pos))

        toc.set_int(target_row, b'FileOffset', pos - toc_off)
        toc.set_int(target_row, b'FileSize', len(new_bytes))
        toc.set_int(target_row, b'ExtractSize', len(new_bytes))

        if hdr.has_col(b'ContentSize'):
            hdr.set_int(0, b'ContentSize', pad_end - content_off)
        for crc_col in (b'EnableFileCrc', b'EnableTocCrc'):
            if crc_col in hdr.row_cols or crc_col in hdr.const_cols:
                hdr.set_int(0, crc_col, 0)

        if toc.dirty:
            fp.seek(toc.chunk_off + 16)
            fp.write(toc.to_disk_bytes())
        if hdr.dirty:
            fp.seek(hdr.chunk_off + 16)
            fp.write(hdr.to_disk_bytes())
        fp.flush()
    return 'patched'


def _cri_upper_key(raw_bytes: bytes) -> bytes:
    return bytes(((b - 32 if 0x61 <= b <= 0x7A else b) ^ 0x80) for b in raw_bytes) + b'\x80'


def fix_cpk_toc_sort(cpk_path: Path) -> str:
    with open(cpk_path, 'r+b') as fp:
        hdr = _read_chunk_table(fp, 0, b'CPK ')
        if not hdr.has_col(b'Sorted') or hdr.get_int(0, b'Sorted') != 1:
            return 'ok'
        toc_off = hdr.get_int(0, b'TocOffset') if hdr.has_col(b'TocOffset') else 0
        if toc_off <= 0:
            return 'ok'
        toc = _read_chunk_table(fp, toc_off, b'TOC ')
        n = toc.num_rows
        if n <= 1:
            return 'ok'

        has_dir = toc.has_col(b'DirName')
        keys = []
        for i in range(n):
            dn = toc.get_str_bytes(i, b'DirName') if has_dir else b''
            fn = toc.get_str_bytes(i, b'FileName')
            path = (dn + b'/' + fn) if dn else fn
            keys.append(_cri_upper_key(path))

        gtoc = None
        if not all(keys[i] <= keys[i + 1] for i in range(n - 1)):
            order = sorted(range(n), key=lambda i: (keys[i], i))
            new_of_old = {old: new for new, old in enumerate(order)}
            reordered = b''.join(
                bytes(toc.raw[toc.rows_off + old * toc.row_len:toc.rows_off + (old + 1) * toc.row_len])
                for old in order
            )
            toc.raw[toc.rows_off:toc.rows_off + n * toc.row_len] = reordered
            toc.dirty = True

            gtoc_off = hdr.get_int(0, b'GtocOffset') if hdr.has_col(b'GtocOffset') else 0
            if gtoc_off > 0:
                gtoc = _read_chunk_table(fp, gtoc_off, b'GTOC')
                if gtoc.has_col(b'Fdata'):
                    fdata = bytearray(gtoc.get_data_bytes(0, b'Fdata'))
                    fenc = fdata[:4] != b'@UTF'
                    if fenc:
                        _crypt(fdata)
                    fd = _UtfTable(0, fdata, fenc)
                    for k in range(1, fd.num_rows):
                        old_child = fd.get_int(k, b'Child')
                        if old_child in new_of_old:
                            fd.set_int(k, b'Child', new_of_old[old_child])
                    node_of_row = {fd.get_int(k, b'Child'): k for k in range(1, fd.num_rows)}
                    for k in range(1, fd.num_rows):
                        if (k - 1) in node_of_row:
                            fd.set_int(k, b'SortFlink', node_of_row[k - 1])
                    gtoc.set_data_bytes_inplace(0, b'Fdata', fd.to_disk_bytes())

        itoc = None
        itoc_off = hdr.get_int(0, b'ItocOffset') if hdr.has_col(b'ItocOffset') else 0
        if itoc_off > 0:
            itoc = _read_chunk_table(fp, itoc_off, b'ITOC')
            if toc.has_col(b'ID') and itoc.has_col(b'ID') and itoc.has_col(b'TocIndex'):
                id_to_toc = {toc.get_int(r, b'ID'): r for r in range(n)}
                for k in range(itoc.num_rows):
                    iid = itoc.get_int(k, b'ID')
                    new_idx = id_to_toc.get(iid)
                    if new_idx is not None and itoc.get_int(k, b'TocIndex') != new_idx:
                        itoc.set_int(k, b'TocIndex', new_idx)

        if not toc.dirty and (itoc is None or not itoc.dirty):
            return 'ok'

        if toc.dirty:
            fp.seek(toc.chunk_off + 16)
            fp.write(toc.to_disk_bytes())
        if gtoc is not None and gtoc.dirty:
            fp.seek(gtoc.chunk_off + 16)
            fp.write(gtoc.to_disk_bytes())
        if itoc is not None and itoc.dirty:
            fp.seek(itoc.chunk_off + 16)
            fp.write(itoc.to_disk_bytes())
        fp.flush()
    return 'sorted'


def _resolve_paths(server) -> tuple[Path | None, Path | None]:
    if server is not None:
        st = getattr(server, 'st', None)
        st_state = getattr(st, 'STATE_FILE', None)
        if st_state:
            root = Path(st_state).resolve().parent.parent
            return root, root.parent
        state_file = getattr(server, 'state_file', None)
        if state_file:
            root = Path(state_file).parent
            nf_env = os.environ.get('EXVIUS_NATIVE_FILES_DIR')
            native_files = Path(nf_env) if nf_env else (root / 'files')
            return root, native_files
    return None, None


def _data_revision_tag(root: Path) -> str:
    installed = root / 'data' / 'installed.json'
    if not installed.is_file():
        return ''
    try:
        doc = json.loads(installed.read_text(encoding='utf-8'))
        rev = doc.get('revision')
        return str(rev) if rev is not None else ''
    except Exception:
        return ''


def _story_meta(st):
    return st.st_mode, st.st_size, st.st_mtime_ns, st.st_ctime_ns, st.st_dev, st.st_ino


def _story_sig(patch_path, stamp, native_files, revision, targets, raw_gz=None):
    from jp_fast_index import module_code_digest
    digest = hashlib.sha256(module_code_digest(__file__, __name__, getattr(globals().get('__spec__'), 'loader', None) or globals().get('__loader__')))
    digest.update(json.dumps([revision, targets], separators=(',', ':')).encode())
    digest.update(hashlib.sha256(stamp.read_bytes()).digest())
    for path in (patch_path, *(native_files / name for name in targets)):
        st = path.stat()
        digest.update((':'.join(map(str, _story_meta(st))) + '|').encode())
        if stat.S_ISREG(st.st_mode):
            if not st.st_size:
                raise ValueError('empty story input')
            if os.name == 'nt':
                if path == patch_path and raw_gz is not None:
                    digest.update(hashlib.sha256(raw_gz).digest())
                    continue
                sha = hashlib.sha256()
                with path.open('rb') as stream:
                    for chunk in iter(lambda: stream.read(1024 * 1024), b''):
                        sha.update(chunk)
                digest.update(sha.digest())
        elif not stat.S_ISDIR(st.st_mode):
            raise ValueError('unsupported story input')
    return digest.hexdigest()


def apply_story_ko_patch(server) -> None:
    patch_path = Path(__file__).resolve().with_name(PATCH_FILENAME)

    t0 = time.monotonic()
    flags = os.O_RDONLY | getattr(os, 'O_NONBLOCK', 0) | getattr(os, 'O_BINARY', 0)
    try:
        fd = os.open(patch_path, flags)
    except OSError:
        return
    try:
        st = os.fstat(fd)
        if not stat.S_ISREG(st.st_mode):
            return
        _pf_ctx = os.fdopen(fd, 'rb')
        fd = None  # The file object now owns the descriptor.
    except OSError:
        return
    finally:
        if fd is not None:
            try:
                os.close(fd)
            except OSError:
                pass
    with _pf_ctx as _pf:
        patch_before = _story_meta(st)
        root, native_files = _resolve_paths(server)
        if root is None or native_files is None:
            return
        stamp = root / STAMP_NAME
        rev_tag = _data_revision_tag(root)
        fast_stamp = root / 'story_ko_patch.fast.json'
        raw_gz = _pf.read() if os.name == 'nt' else None
        try:
            previous = json.loads(fast_stamp.read_bytes())
            targets = previous['targets']
            if (isinstance(targets, list) and targets and
                    all(isinstance(name, str) and not Path(name).anchor and '..' not in Path(name).parts
                        for name in targets) and
                    previous['sig'] == _story_sig(patch_path, stamp, native_files, rev_tag, targets, raw_gz)
                    and _story_meta(patch_path.stat()) == patch_before):
                print('JP_STORY_PATCH fast_stamp_hit', flush=True)
                return
        except (OSError, ValueError, KeyError, TypeError, RecursionError):
            pass
        if raw_gz is None:
            raw_gz = _pf.read()
    try:
        fast_stamp.unlink()
    except OSError:
        pass
    data = json.loads(gzip.decompress(raw_gz).decode('utf-8'))

    version = str(data.get('version') or '')
    scenes: dict[str, dict[str, str]] = data.get('scenes') or {}
    if not scenes:
        return

    stamp_ver = f'{version}:{STAMP_TAG}:{rev_tag}' if rev_tag else f'{version}:{STAMP_TAG}'
    # The legacy stamp alone cannot validate a replaced or newly added CPK.
    search_dirs = [
        native_files / 'ffbe' / 'flat',
        native_files / 'ffbe' / 'flat_ko',
        native_files,
    ]
    existing_dirs = [d for d in search_dirs if d.is_dir()]
    # Directory metadata detects newly installed scenes and optional trees.
    # Also watch ffbe when flat/flat_ko has not yet been created.
    targets = {d.relative_to(native_files).as_posix() for d in existing_dirs}
    if (native_files / 'ffbe').is_dir():
        targets.add('ffbe')

    patched = 0
    ok = 0
    skipped = 0
    missing = 0
    err = 0

    for stem, row_updates in scenes.items():
        fname = f'{stem}.cpk'
        found_any = False
        for d in existing_dirs:
            cpk_path = d / fname
            if not cpk_path.is_file():
                continue
            targets.add(cpk_path.relative_to(native_files).as_posix())
            found_any = True
            try:
                res = patch_cpk_file(cpk_path, row_updates)
                if res == 'patched':
                    patched += 1
                else:
                    ok += 1
            except _UnsupportedCpkError as exc:
                skipped += 1
                print(f'JP_STORY_PATCH skip stem={stem} path={cpk_path}: {exc}', flush=True)
            except Exception as exc:
                err += 1
                print(f'JP_STORY_PATCH err stem={stem} path={cpk_path}: {exc}', flush=True)
        if not found_any:
            missing += 1

    toc_sorted = 0
    for stem in TOC_SORT_TARGETS:
        fname = f'{stem}.cpk'
        for d in existing_dirs:
            cpk_path = d / fname
            if not cpk_path.is_file():
                continue
            targets.add(cpk_path.relative_to(native_files).as_posix())
            try:
                if fix_cpk_toc_sort(cpk_path) == 'sorted':
                    toc_sorted += 1
            except Exception as exc:
                err += 1
                print(f'JP_STORY_PATCH toc_sort err stem={stem} path={cpk_path}: {exc}', flush=True)

    if err == 0 and (patched + ok + toc_sorted) > 0:
        stamp_written = False
        try:
            from jp_fast_index import atomic
            if _story_meta(patch_path.stat()) == patch_before:
                atomic(stamp, stamp_ver.encode())
                stamp_written = True
                targets = sorted(targets)
                sig = _story_sig(patch_path, stamp, native_files, rev_tag, targets, raw_gz)
                if _story_meta(patch_path.stat()) == patch_before:
                    atomic(fast_stamp, json.dumps({'targets': targets, 'sig': sig}).encode())
                    stamp_written = False
        except (ImportError, OSError, ValueError) as exc:
            print('JP_STORY_PATCH fast_stamp_write_err=' + repr(exc), flush=True)
        finally:
            if stamp_written:
                try:
                    stamp.unlink()
                except OSError:
                    pass

    elapsed = time.monotonic() - t0
    print(
        f'JP_STORY_PATCH patched={patched} ok={ok} toc_sorted={toc_sorted} skipped={skipped} missing={missing} err={err} '
        f'elapsed={elapsed:.2f}s version={version[:12]}',
        flush=True,
    )
