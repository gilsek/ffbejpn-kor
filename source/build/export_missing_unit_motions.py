"""Extract & render FFBE unit motion animations directly from local CPKs.

Decodes JP CPK payloads using the exact in-place CryptUtil transform from
``libgame.so`` (0x0147ddbc, applied whenever CPK TOC ``UserString`` is
non-empty), decompresses CRILAYLA payloads, parses ``unit_cgg_<uid>.csv`` and
``unit_<motion>_cgs_<uid>.csv`` matching ``EdgeAnimeCgg::read`` /
``EdgeAnimeCgs::read`` / ``EdgeAnimeCggPart::getSprite`` /
``EdgeAnime::setCggSprite``, and exports Animated WebP (and/or GIF) motions.

Usage:
  python -I -X utf8 build/export_missing_unit_motions.py --audit-only
  python -I -X utf8 build/export_missing_unit_motions.py ^
      --uids 401008507,401016707,401016717,401020407,401013607,401014607 ^
      --out-dir build/out/v020_gl_port/motion_proto ^
      --formats webp_lossless,webp_lossy,gif --verify-sheet
"""
from __future__ import annotations

import argparse
from concurrent.futures import ProcessPoolExecutor, as_completed
import io
import json
import os
from pathlib import Path
import re
import struct
import subprocess
import sys
import time
import zipfile

import numpy as np
from PIL import Image, ImageDraw, ImageFont

ROOT = Path(__file__).resolve().parents[1]
TOOLS_DIR = ROOT / 'tools'
if str(TOOLS_DIR) not in sys.path:
    sys.path.insert(0, str(TOOLS_DIR))
from inspect_cpk import utf_table  # noqa: E402

# Mapping from docs/gacha-table.html MOTIONS tab key -> FFBE CPK CGS prefix.
MOTION_MAP: list[tuple[str, str]] = [
    ('1idle', 'idle'),
    ('standby', 'standby'),
    ('2move', 'move'),
    ('3atk', 'atk'),
    ('magicatk', 'magic_atk'),
    ('limitatk', 'limit_atk'),
    ('win', 'win'),
]

DEFAULT_GL_CPK = ROOT / 'build/out/v020_gl_port/flat/unit32.cpk'
DEFAULT_GACHA_HTML = ROOT / 'docs/gacha-table.html'


def _find_main_repo_root() -> Path:
    """Resolve main checkout root when running inside a git worktree."""
    try:
        common = subprocess.check_output(
            ['git', 'rev-parse', '--git-common-dir'],
            cwd=ROOT,
            text=True,
            stderr=subprocess.DEVNULL,
        ).strip()
        return (ROOT / common).resolve().parent
    except Exception:
        return ROOT


def _default_jp_zip_dir() -> Path:
    for base in (ROOT, _find_main_repo_root()):
        cand = base / 'build/out/release/v0.1.0'
        if cand.is_dir() and (cand / 'jpkr-data-010.zip').is_file():
            return cand
    return ROOT / 'build/out/release/v0.1.0'


# ---------------------------------------------------------------------------
# CRI CPK reader + JP CryptUtil decryptor + CRILAYLA decompressor
# ---------------------------------------------------------------------------

def _unmask_cpk_utf(buf: bytearray, off: int) -> None:
    size = struct.unpack_from('<Q', buf, off + 8)[0]
    if buf[off + 16:off + 20] == b'@UTF':
        return
    m, t = 0x655F, 0x4115
    for i in range(off + 16, off + 16 + size):
        buf[i] ^= m & 0xFF
        m = (m * t) & 0xFFFF


def _crilayla_decompress(src: bytes) -> bytes:
    if src[:8] != b'CRILAYLA':
        return src
    usize, csize = struct.unpack_from('<II', src, 8)
    out = bytearray(0x100 + usize)
    out[:0x100] = src[0x10 + csize:0x10 + csize + 0x100]
    pos = 0x10 + csize - 1
    pool = 0
    left = 0
    done = 0
    end = 0x100 + usize - 1

    def bits(count: int) -> int:
        nonlocal pos, pool, left
        value = 0
        got = 0
        while got < count:
            if left == 0:
                pool = src[pos]
                left = 8
                pos -= 1
            take = min(left, count - got)
            value = (value << take) | ((pool >> (left - take)) & ((1 << take) - 1))
            left -= take
            got += take
        return value

    while done < usize:
        if bits(1):
            ref = end - done + bits(13) + 3
            length = 3
            for level in (2, 3, 5):
                val = bits(level)
                length += val
                if val != (1 << level) - 1:
                    break
            else:
                while True:
                    val = bits(8)
                    length += val
                    if val != 0xFF:
                        break
            for _ in range(length):
                out[end - done] = out[ref]
                ref -= 1
                done += 1
        else:
            out[end - done] = bits(8)
            done += 1
    return bytes(out)


def decrypt_jp_cpk_payload(data: bytes, filename: str) -> bytes:
    """Exact port of libgame.so @ 0x0147ddbc (CryptUtil with MASK=0xFF)."""
    n = len(data)
    half = n >> 1
    if half == 0:
        return data
    stride = half + (n & 1)
    base = filename.rsplit('/', 1)[-1].rsplit('\\', 1)[-1]
    h = 0
    for ch in base.encode('utf-8'):
        h = ((h << 5) - h + ch) & 0xFFFFFFFF
    hbytes = np.array([(h >> (8 * j)) & 0xFF for j in range(4)], dtype=np.uint8)
    idx = np.arange(half, dtype=np.uint64)
    k = ((hbytes[idx & 3].astype(np.uint64) + idx + (idx // 255)) & 0xFF).astype(np.uint8)

    arr = np.frombuffer(data, dtype=np.uint8).copy()
    first = arr[:half].copy()
    second = arr[stride:stride + half].copy()
    arr[:half] = second ^ k
    arr[stride:stride + half] = first ^ k ^ np.uint8(0xFF)
    return arr.tobytes()


def _parse_cpk_toc_bytes(raw_cpk: bytes) -> tuple[int, list[dict]]:
    hdr_buf = bytearray(raw_cpk[:4096])
    _unmask_cpk_utf(hdr_buf, 0)
    hdr = utf_table(hdr_buf, 16)[0]
    toc_off = hdr['TocOffset']
    toc_size = hdr['TocSize']
    base_off = min(toc_off, hdr['ContentOffset'])
    toc_buf = bytearray(raw_cpk[toc_off:toc_off + toc_size])
    _unmask_cpk_utf(toc_buf, 0)
    rows = utf_table(toc_buf, 16)
    return base_off, rows


def _parse_cpk_toc_file(cpk_path: Path) -> tuple[int, list[dict]]:
    with cpk_path.open('rb') as fh:
        hdr_buf = bytearray(fh.read(4096))
        _unmask_cpk_utf(hdr_buf, 0)
        hdr = utf_table(hdr_buf, 16)[0]
        toc_off = hdr['TocOffset']
        toc_size = hdr['TocSize']
        base_off = min(toc_off, hdr['ContentOffset'])
        fh.seek(toc_off)
        toc_buf = bytearray(fh.read(toc_size))
        _unmask_cpk_utf(toc_buf, 0)
        rows = utf_table(toc_buf, 16)
    return base_off, rows


def extract_cpk_files(source: Path | bytes, wanted: set[str]) -> dict[str, bytes]:
    """Extract, decrypt (if UserString non-empty), and decompress wanted CPK members."""
    if not wanted:
        return {}
    found: dict[str, bytes] = {}
    if isinstance(source, Path):
        base_off, rows = _parse_cpk_toc_file(source)
        with source.open('rb') as fh:
            for r in rows:
                fn = r['FileName']
                if fn not in wanted:
                    continue
                fh.seek(base_off + r['FileOffset'])
                raw = fh.read(r['FileSize'])
                if r.get('UserString'):
                    raw = decrypt_jp_cpk_payload(raw, fn)
                found[fn] = _crilayla_decompress(raw)
                if len(found) == len(wanted):
                    break
    else:
        base_off, rows = _parse_cpk_toc_bytes(source)
        for r in rows:
            fn = r['FileName']
            if fn not in wanted:
                continue
            s = base_off + r['FileOffset']
            raw = source[s:s + r['FileSize']]
            if r.get('UserString'):
                raw = decrypt_jp_cpk_payload(raw, fn)
            found[fn] = _crilayla_decompress(raw)
            if len(found) == len(wanted):
                break
    return found


def build_cpk_unit_index(gl_cpk: Path, jp_zip_dir: Path) -> dict[str, dict]:
    """Scan GL unit32.cpk and JP unit1..31.cpk inside jpkr-data-010/011.zip.

    Returns ``{uid: {'source': ('file', path) | ('zip', zip_path, member), 'files': set[str]}}``.
    GL unit32.cpk takes precedence if a UID ever appears in both.
    """
    uid_index: dict[str, dict] = {}
    pat = re.compile(r'^unit_(?:anime|cgg|.+_cgs)_(\d+)\.(?:png|csv)$')

    def _record(src_spec: tuple, filenames: list[str], overwrite: bool = False) -> None:
        per_uid: dict[str, set[str]] = {}
        for fn in filenames:
            m = pat.match(fn)
            if m:
                per_uid.setdefault(m.group(1), set()).add(fn)
        for uid, fns in per_uid.items():
            if overwrite or uid not in uid_index:
                uid_index[uid] = {'source': src_spec, 'files': fns}

    for zname in ('jpkr-data-010.zip', 'jpkr-data-011.zip'):
        zp = jp_zip_dir / zname
        if not zp.is_file():
            continue
        with zipfile.ZipFile(zp) as zf:
            for member in sorted(zf.namelist()):
                if member.endswith('.cpk') and 'unit' in member.lower():
                    _, rows = _parse_cpk_toc_bytes(zf.read(member))
                    _record(('zip', str(zp), member), [r['FileName'] for r in rows], overwrite=False)

    if gl_cpk.is_file():
        _, rows = _parse_cpk_toc_file(gl_cpk)
        _record(('file', str(gl_cpk)), [r['FileName'] for r in rows], overwrite=True)

    return uid_index


# ---------------------------------------------------------------------------
# Exact libgame.so EdgeAnime CGG / CGS parser & RGBA compositor
# ---------------------------------------------------------------------------

def parse_cgg(csv_bytes: bytes) -> list[list[dict]]:
    """Parse unit_cgg_<uid>.csv matching EdgeAnimeCgg::read (0x015c45ec)."""
    groups: list[list[dict]] = []
    text = csv_bytes.decode('utf-8', errors='replace')
    for ln in text.splitlines():
        ln = ln.strip()
        if not ln:
            continue
        toks = [t for t in ln.split(',') if t != '']
        if len(toks) < 2:
            groups.append([])
            continue
        anchor = int(toks[0])
        part_count = int(toks[1])
        parts: list[dict] = []
        for i in range(part_count):
            b = 2 + i * 11
            if b + 10 >= len(toks):
                break
            parts.append({
                'anchor': anchor,
                'pos_x': float(toks[b]),
                'pos_y': float(toks[b + 1]),
                'flip': int(toks[b + 2]),       # 1=FlipX, 2=FlipY, 3=FlipX+FlipY
                'blend': int(toks[b + 3]),      # 0=normal alpha, 1=GL_ONE,GL_ONE additive
                'opacity': int(toks[b + 4]),    # 0..100
                'rotate': int(toks[b + 5]),     # degrees; Cocos2d setRotation(-rotate) -> CCW
                'img_x': int(round(float(toks[b + 6]))),
                'img_y': int(round(float(toks[b + 7]))),
                'img_w': int(round(float(toks[b + 8]))),
                'img_h': int(round(float(toks[b + 9]))),
                'page': int(toks[b + 10]),
            })
        groups.append(parts)
    return groups


def parse_cgs(csv_bytes: bytes) -> list[tuple[int, float, float, int]]:
    """Parse unit_<motion>_cgs_<uid>.csv matching EdgeAnimeCgs::read (0x015c4ec4).

    Returns list of ``(cgg_index, offset_x, offset_y, delay_60fps)``.
    """
    frames: list[tuple[int, float, float, int]] = []
    text = csv_bytes.decode('utf-8', errors='replace')
    for ln in text.splitlines():
        ln = ln.strip()
        if not ln:
            continue
        toks = [t for t in ln.split(',') if t != '']
        if len(toks) < 4:
            continue
        frames.append((int(toks[0]), float(toks[1]), float(toks[2]), int(toks[3])))
    return frames


def _transform_part(sheet_rgba: Image.Image, part: dict) -> Image.Image:
    """Crop, flip (in local texture UV space), then rotate CCW (Cocos2d -rotate)."""
    x0, y0, w, h = part['img_x'], part['img_y'], part['img_w'], part['img_h']
    crop = sheet_rgba.crop((x0, y0, x0 + w, y0 + h))
    flip = part['flip']
    if flip & 1:
        crop = crop.transpose(Image.FLIP_LEFT_RIGHT)
    if flip & 2:
        crop = crop.transpose(Image.FLIP_TOP_BOTTOM)
    rot = part['rotate'] % 360
    if rot == 90:
        crop = crop.transpose(Image.ROTATE_90)
    elif rot == 180:
        crop = crop.transpose(Image.ROTATE_180)
    elif rot == 270:
        crop = crop.transpose(Image.ROTATE_270)
    elif rot != 0:
        crop = crop.rotate(rot, resample=Image.NEAREST, expand=True)
    return crop


def _composite_group_into_canvas(
    canvas: np.ndarray,
    origin_x: int,
    origin_y: int,
    sheet_rgba: Image.Image,
    parts: list[dict],
    frame_ox: float,
    frame_oy: float,
    part_cache: dict[tuple, np.ndarray],
) -> None:
    """Composite one CGG group onto a float32 straight-RGBA canvas (H, W, 4).

    Matches EdgeAnime::setCggSprite (0x015c7498):
      - Iterates parts in REVERSE order (N-1 down to 0) so part 0 is frontmost.
      - blend == 0: standard Porter-Duff source-over.
      - blend == 1: OpenGL GL_ONE, GL_ONE additive blending converted cleanly
        for transparent RGBA output so dark/black backgrounds become fully
        transparent (alpha=0) and luminous glow renders cleanly over both dark
        and light web backgrounds.
    """
    ch, cw = canvas.shape[:2]
    for part in reversed(parts):
        opacity = part['opacity']
        if opacity <= 0 or part['img_w'] <= 0 or part['img_h'] <= 0 or part['page'] != 0:
            continue
        cache_key = (
            part['img_x'], part['img_y'], part['img_w'], part['img_h'],
            part['flip'], part['rotate'] % 360,
        )
        arr = part_cache.get(cache_key)
        if arr is None:
            arr = np.asarray(_transform_part(sheet_rgba, part), dtype=np.float32) / 255.0
            part_cache[cache_key] = arr

        ph, pw = arr.shape[:2]
        px = int(round(part['pos_x'] + frame_ox)) - origin_x
        py = int(round(part['pos_y'] + frame_oy)) - origin_y

        # Clip to canvas bounds
        sx0 = max(0, -px)
        sy0 = max(0, -py)
        dx0 = max(0, px)
        dy0 = max(0, py)
        dx1 = min(cw, px + pw)
        dy1 = min(ch, py + ph)
        if dx1 <= dx0 or dy1 <= dy0:
            continue
        sx1 = sx0 + (dx1 - dx0)
        sy1 = sy0 + (dy1 - dy0)

        src = arr[sy0:sy1, sx0:sx1]
        # Exact libgame.so opacity scaling: int(opacity * 255.0 / 100.0) / 255.0
        op_scale = int(opacity * 255.0 / 100.0) / 255.0
        if op_scale <= 0.0:
            continue
        src_rgb = src[..., :3]
        src_a = src[..., 3:4] * op_scale

        dst = canvas[dy0:dy1, dx0:dx1]
        dst_rgb = dst[..., :3]
        dst_a = dst[..., 3:4]

        if part['blend'] == 1:
            # Premultiplied additive: GL_ONE, GL_ONE
            add_rgb = src_rgb * src_a
            out_premul = np.clip(dst_rgb * dst_a + add_rgb, 0.0, 1.0)
            lum_a = np.max(add_rgb, axis=-1, keepdims=True)
            out_a = np.clip(dst_a + lum_a * (1.0 - dst_a), 0.0, 1.0)
            # Ensure out_a >= max(out_premul) so unpremultiplied RGB stays in [0, 1]
            # and out_rgb * out_a == out_premul exactly.
            out_a = np.maximum(out_a, np.max(out_premul, axis=-1, keepdims=True))
            out_rgb = np.where(out_a > 1e-6, out_premul / np.maximum(out_a, 1e-6), 0.0)
            dst[..., :3] = out_rgb
            dst[..., 3:4] = out_a
        else:
            # Standard Porter-Duff src-over
            inv_a = 1.0 - src_a
            out_a = src_a + dst_a * inv_a
            out_premul = src_rgb * src_a + dst_rgb * dst_a * inv_a
            out_rgb = np.where(out_a > 1e-6, out_premul / np.maximum(out_a, 1e-6), 0.0)
            dst[..., :3] = out_rgb
            dst[..., 3:4] = out_a


def render_motion_frames(
    sheet_rgba: Image.Image,
    cgg_groups: list[list[dict]],
    cgs_frames: list[tuple[int, float, float, int]],
    part_cache: dict[tuple, np.ndarray] | None = None,
) -> tuple[list[Image.Image], list[int]]:
    """Render all frames of a motion onto a shared tight-cropped canvas.

    Returns ``(frames_rgba, delays_60fps)``. All frames share the exact same
    canvas size and origin so the character never jitters between frames.
    """
    if part_cache is None:
        part_cache = {}
    if not cgs_frames:
        return [], []

    # 1. Compute conservative union bounding box across all frames in this motion
    min_x, min_y = 10**9, 10**9
    max_x, max_y = -10**9, -10**9
    for cgg_idx, fox, foy, _ in cgs_frames:
        if cgg_idx < 0 or cgg_idx >= len(cgg_groups):
            continue
        for p in cgg_groups[cgg_idx]:
            if p['opacity'] <= 0 or p['img_w'] <= 0 or p['img_h'] <= 0 or p['page'] != 0:
                continue
            r = p['rotate'] % 180
            pw, ph = (p['img_h'], p['img_w']) if r == 90 else (p['img_w'], p['img_h'])
            x0 = int(round(p['pos_x'] + fox))
            y0 = int(round(p['pos_y'] + foy))
            if x0 < min_x:
                min_x = x0
            if y0 < min_y:
                min_y = y0
            if x0 + pw > max_x:
                max_x = x0 + pw
            if y0 + ph > max_y:
                max_y = y0 + ph

    if min_x >= max_x or min_y >= max_y:
        return [Image.new('RGBA', (1, 1), (0, 0, 0, 0))], [max(1, cgs_frames[0][3])]

    cw = max_x - min_x
    ch = max_y - min_y

    # 2. Composite each frame (caching identical (cgg_idx, fox, foy) frames)
    rendered_arrays: list[np.ndarray] = []
    delays: list[int] = []
    frame_cache: dict[tuple[int, int, int], np.ndarray] = {}

    for cgg_idx, fox, foy, delay in cgs_frames:
        fkey = (cgg_idx, int(round(fox)), int(round(foy)))
        u8 = frame_cache.get(fkey)
        if u8 is None:
            canvas = np.zeros((ch, cw, 4), dtype=np.float32)
            if 0 <= cgg_idx < len(cgg_groups):
                _composite_group_into_canvas(
                    canvas, min_x, min_y, sheet_rgba, cgg_groups[cgg_idx],
                    fox, foy, part_cache,
                )
            u8 = np.clip(np.round(canvas * 255.0), 0, 255).astype(np.uint8)
            frame_cache[fkey] = u8
        rendered_arrays.append(u8)
        delays.append(max(1, delay))

    # 3. Tight-crop all frames uniformly to the union of non-transparent pixels
    union_alpha = np.zeros((ch, cw), dtype=np.uint8)
    for arr in rendered_arrays:
        np.maximum(union_alpha, arr[..., 3], out=union_alpha)
    ys, xs = np.where(union_alpha > 0)
    if len(ys) == 0:
        return [Image.new('RGBA', (1, 1), (0, 0, 0, 0))], [delays[0]]
    tx0, tx1 = int(xs.min()), int(xs.max()) + 1
    ty0, ty1 = int(ys.min()), int(ys.max()) + 1

    frames = [Image.fromarray(arr[ty0:ty1, tx0:tx1], 'RGBA') for arr in rendered_arrays]
    return frames, delays


# ---------------------------------------------------------------------------
# Encoders: Animated WebP (lossless / lossy) and Animated GIF
# ---------------------------------------------------------------------------

def save_animated_webp(
    frames: list[Image.Image],
    delays_60fps: list[int],
    out_path: Path,
    lossless: bool = True,
    quality: int = 80,
    method: int = 4,
) -> int:
    """Save RGBA frames as Animated WebP (8-bit alpha, exact 60fps timing)."""
    out_path.parent.mkdir(parents=True, exist_ok=True)
    durations = [max(16, int(round(d * 1000.0 / 60.0))) for d in delays_60fps]
    if len(frames) == 1:
        frames[0].save(
            out_path,
            format='WEBP',
            lossless=lossless,
            quality=quality,
            method=method,
        )
    else:
        frames[0].save(
            out_path,
            format='WEBP',
            save_all=True,
            append_images=frames[1:],
            duration=durations,
            loop=0,
            background=(0, 0, 0, 0),
            lossless=lossless,
            quality=quality,
            method=method,
            minimize_size=True,
            allow_mixed=False,
        )
    return out_path.stat().st_size


def _rgba_to_gif_frame(im: Image.Image, alpha_threshold: int = 48) -> Image.Image:
    """Quantize one RGBA frame to 255 colors + index 255 transparency for GIF."""
    arr = np.asarray(im)
    alpha = arr[..., 3]
    opaque_mask = alpha >= alpha_threshold
    # Quantize RGB using Pillow FASTOCTREE on opaque pixels (premultiplied-clean)
    rgb = Image.fromarray(arr[..., :3], 'RGB')
    pal_im = rgb.quantize(colors=255, method=Image.Quantize.FASTOCTREE, dither=Image.Dither.NONE)
    pal_arr = np.asarray(pal_im).copy()
    pal_arr[~opaque_mask] = 255
    out = Image.fromarray(pal_arr, mode='P')
    palette = pal_im.getpalette() or [0] * 768
    palette = palette[:255 * 3] + [0, 0, 0]
    out.putpalette(palette)
    out.info['transparency'] = 255
    return out


def save_animated_gif(
    frames: list[Image.Image],
    delays_60fps: list[int],
    out_path: Path,
) -> int:
    """Save RGBA frames as Animated GIF (binary alpha, 10ms centisecond timing)."""
    out_path.parent.mkdir(parents=True, exist_ok=True)
    durations = [max(20, int(round(d * 100.0 / 60.0)) * 10) for d in delays_60fps]
    p_frames = [_rgba_to_gif_frame(f) for f in frames]
    if len(p_frames) == 1:
        p_frames[0].save(out_path, format='GIF', transparency=255, optimize=True)
    else:
        p_frames[0].save(
            out_path,
            format='GIF',
            save_all=True,
            append_images=p_frames[1:],
            duration=durations,
            loop=0,
            disposal=2,
            transparency=255,
            optimize=True,
        )
    return out_path.stat().st_size


# ---------------------------------------------------------------------------
# Batch worker (grouped by CPK source to avoid re-reading large zips)
# ---------------------------------------------------------------------------

def _process_cpk_batch(task: dict) -> dict:
    """Worker function: extract and render all requested UIDs from one CPK."""
    src_spec = task['source']
    uids: list[str] = task['uids']
    uid_files: dict[str, list[str]] = task['uid_files']
    out_dir = Path(task['out_dir'])
    formats: list[str] = task['formats']
    webp_method: int = task['webp_method']
    webp_lossy_q: int = task['webp_lossy_q']

    wanted: set[str] = set()
    for uid in uids:
        avail = set(uid_files[uid])
        wanted.add(f'unit_anime_{uid}.png')
        wanted.add(f'unit_cgg_{uid}.csv')
        for _, cgs_key in MOTION_MAP:
            fn = f'unit_{cgs_key}_cgs_{uid}.csv'
            if fn in avail:
                wanted.add(fn)

    if src_spec[0] == 'file':
        extracted = extract_cpk_files(Path(src_spec[1]), wanted)
    else:
        _, zp, member = src_spec
        with zipfile.ZipFile(zp) as zf:
            raw_cpk = zf.read(member)
        extracted = extract_cpk_files(raw_cpk, wanted)

    stats: dict[str, dict] = {}
    for uid in uids:
        t0 = time.perf_counter()
        png_raw = extracted.get(f'unit_anime_{uid}.png')
        cgg_raw = extracted.get(f'unit_cgg_{uid}.csv')
        if not png_raw or not cgg_raw:
            stats[uid] = {'error': 'missing png or cgg'}
            continue
        with Image.open(io.BytesIO(png_raw)) as im:
            sheet_rgba = im.convert('RGBA')
        cgg_groups = parse_cgg(cgg_raw)
        part_cache: dict[tuple, np.ndarray] = {}
        motion_info: dict[str, dict] = {}

        for tab_key, cgs_key in MOTION_MAP:
            cgs_raw = extracted.get(f'unit_{cgs_key}_cgs_{uid}.csv')
            if not cgs_raw:
                continue
            cgs_frames = parse_cgs(cgs_raw)
            frames, delays = render_motion_frames(sheet_rgba, cgg_groups, cgs_frames, part_cache)
            if not frames:
                continue
            sizes: dict[str, int] = {}
            for fmt in formats:
                sub = out_dir / fmt if len(formats) > 1 else out_dir
                if fmt == 'webp_lossless':
                    p = sub / f'{uid}_{tab_key}.webp'
                    sizes[fmt] = save_animated_webp(frames, delays, p, lossless=True, quality=80, method=webp_method)
                elif fmt == 'webp_lossy':
                    p = sub / f'{uid}_{tab_key}.webp'
                    sizes[fmt] = save_animated_webp(frames, delays, p, lossless=False, quality=webp_lossy_q, method=webp_method)
                elif fmt == 'gif':
                    p = sub / f'{uid}_{tab_key}.gif'
                    sizes[fmt] = save_animated_gif(frames, delays, p)
            motion_info[tab_key] = {
                'frames': len(frames),
                'size_wh': list(frames[0].size),
                'bytes': sizes,
            }

        stats[uid] = {
            'elapsed_s': round(time.perf_counter() - t0, 3),
            'motions': motion_info,
        }
    return stats


# ---------------------------------------------------------------------------
# Visual verification contact sheet generator (dark bg + light bg)
# ---------------------------------------------------------------------------

def _pick_representative_frame(im: Image.Image) -> Image.Image:
    """Pick the most visually active frame (middle/peak non-transparent pixel count)."""
    n = getattr(im, 'n_frames', 1)
    if n <= 1:
        return im.convert('RGBA')
    best_i = 0
    best_score = -1
    # Sample up to 16 frames across the animation
    step = max(1, n // 16)
    for i in range(0, n, step):
        im.seek(i)
        rgba = im.convert('RGBA')
        a = np.asarray(rgba)[..., 3]
        score = int((a > 20).sum())
        if score > best_score:
            best_score = score
            best_i = i
    im.seek(best_i)
    return im.convert('RGBA')


def _load_qa_font(size: int = 12) -> ImageFont.ImageFont:
    for cand in (
        Path(r'C:\Windows\Fonts\malgun.ttf'),
        Path(r'C:\Windows\Fonts\gulim.ttc'),
    ):
        if cand.is_file():
            try:
                return ImageFont.truetype(str(cand), size=size)
            except OSError:
                pass
    return ImageFont.load_default()


def generate_verification_sheets(
    uids: list[str],
    webp_dir: Path,
    out_dir: Path,
    unit_names: dict[str, str] | None = None,
) -> list[Path]:
    """Generate dark-bg and light-bg QA contact sheets for human/visual inspection.

    Sheet 1 (``verify_sheet_dark_vs_light.png``): All UIDs × (1idle, standby, 3atk, magicatk, limitatk, win)
    on BOTH dark (#0b101b, matching gacha-table.html) and light (#f0f3f8) backgrounds
    to prove zero black-box artifacts on additive aura/glow layers.
    Sheet 2 (``verify_sheet_filmstrip.png``): Multi-frame progression of ``1idle`` and
    ``limitatk`` on dark backgrounds at 2x zoom.
    """
    unit_names = unit_names or {}
    font_sm = _load_qa_font(11)
    font_md = _load_qa_font(13)
    out_paths: list[Path] = []
    cols = ['1idle', 'standby', '3atk', 'magicatk', 'limitatk', 'win']
    cell_w, cell_h = 190, 170
    label_w = 185
    hdr_h = 32
    pad = 8

    # Sheet 1: Dark vs Light split per unit (2 rows per unit: dark + light)
    W = label_w + len(cols) * cell_w + pad * 2
    H = hdr_h + len(uids) * (cell_h * 2 + pad) + pad
    sheet1 = Image.new('RGBA', (W, H), (11, 16, 27, 255))
    dr1 = ImageDraw.Draw(sheet1)

    for ci, m in enumerate(cols):
        dr1.text((label_w + ci * cell_w + 10, 8), m, fill=(255, 224, 102, 255), font=font_md)

    for ui, uid in enumerate(uids):
        y_top = hdr_h + ui * (cell_h * 2 + pad)
        uname = unit_names.get(uid, uid)
        dr1.text((10, y_top + 12), f'{uid}', fill=(160, 210, 255, 255), font=font_md)
        dr1.text((10, y_top + 32), f'{uname[:20]}', fill=(230, 235, 245, 255), font=font_sm)
        dr1.text((10, y_top + 54), 'DARK (#0b101b)', fill=(130, 150, 180, 255), font=font_sm)
        dr1.text((10, y_top + cell_h + 12), 'LIGHT (#eef2f8)', fill=(180, 200, 220, 255), font=font_sm)

        for ci, m in enumerate(cols):
            p = webp_dir / f'{uid}_{m}.webp'
            x0 = label_w + ci * cell_w
            dr1.rectangle([x0 + 2, y_top + 2, x0 + cell_w - 2, y_top + cell_h - 2], fill=(11, 16, 27, 255), outline=(36, 50, 74, 255))
            dr1.rectangle([x0 + 2, y_top + cell_h + 2, x0 + cell_w - 2, y_top + cell_h * 2 - 2], fill=(238, 242, 248, 255), outline=(180, 190, 205, 255))
            if not p.is_file():
                dr1.text((x0 + 60, y_top + 70), 'N/A', fill=(120, 120, 130, 255), font=font_sm)
                continue
            with Image.open(p) as im:
                n_frames = getattr(im, 'n_frames', 1)
                frame = _pick_representative_frame(im) if m in ('3atk', 'limitatk', 'magicatk') else im.convert('RGBA')
            fw, fh = frame.size
            max_w, max_h = cell_w - 16, cell_h - 24
            if fw * 2 <= max_w and fh * 2 <= max_h:
                disp = frame.resize((fw * 2, fh * 2), Image.NEAREST)
            elif fw <= max_w and fh <= max_h:
                disp = frame
            else:
                scale = min(max_w / fw, max_h / fh)
                disp = frame.resize((max(1, int(fw * scale)), max(1, int(fh * scale))), Image.LANCZOS)

            ox = x0 + (cell_w - disp.width) // 2
            oy_d = y_top + (cell_h - 14 - disp.height) // 2 + 14
            oy_l = y_top + cell_h + (cell_h - disp.height) // 2
            sheet1.alpha_composite(disp, (ox, oy_d))
            sheet1.alpha_composite(disp, (ox, oy_l))
            dr1.text((x0 + 6, y_top + 4), f'{fw}x{fh} {n_frames}f {p.stat().st_size//1024}KB', fill=(150, 175, 210, 255), font=font_sm)

    p1 = out_dir / 'verify_sheet_dark_vs_light.png'
    sheet1.save(p1)
    out_paths.append(p1)

    # Sheet 2: Multi-frame filmstrip of 1idle (all frames up to 6) + limitatk (6 keyframes) on dark bg
    film_cols = 6
    fcw, fch = 160, 145
    W2 = label_w + film_cols * fcw + pad * 2
    H2 = hdr_h + len(uids) * 2 * (fch + 4) + pad
    sheet2 = Image.new('RGBA', (W2, H2), (14, 20, 34, 255))
    dr2 = ImageDraw.Draw(sheet2)
    dr2.text((10, 8), 'FILMSTRIP CHECK (1idle frames & limitatk 6 keyframes)', fill=(255, 224, 102, 255), font=font_md)

    row_i = 0
    for uid in uids:
        uname = unit_names.get(uid, uid)
        for m in ('1idle', 'limitatk'):
            y0 = hdr_h + row_i * (fch + 4)
            row_i += 1
            p = webp_dir / f'{uid}_{m}.webp'
            dr2.text((10, y0 + 12), f'{uid}', fill=(160, 210, 255, 255), font=font_md)
            dr2.text((10, y0 + 30), f'{uname[:20]}', fill=(230, 235, 245, 255), font=font_sm)
            dr2.text((10, y0 + 48), f'{m}', fill=(255, 210, 100, 255), font=font_md)
            if not p.is_file():
                continue
            with Image.open(p) as im:
                n = getattr(im, 'n_frames', 1)
                idxs = list(range(min(n, film_cols))) if n <= film_cols else [int(round(i * (n - 1) / (film_cols - 1))) for i in range(film_cols)]
                dr2.text((10, y0 + 68), f'{n}f / {im.size[0]}x{im.size[1]}', fill=(150, 175, 210, 255), font=font_sm)
                for ci, fi in enumerate(idxs):
                    im.seek(fi)
                    fr = im.convert('RGBA')
                    x0 = label_w + ci * fcw
                    dr2.rectangle([x0 + 2, y0 + 2, x0 + fcw - 2, y0 + fch - 2], fill=(11, 16, 27, 255), outline=(40, 56, 82, 255))
                    fw, fh = fr.size
                    mw, mh = fcw - 12, fch - 22
                    if fw * 2 <= mw and fh * 2 <= mh:
                        disp = fr.resize((fw * 2, fh * 2), Image.NEAREST)
                    elif fw <= mw and fh <= mh:
                        disp = fr
                    else:
                        sc = min(mw / fw, mh / fh)
                        disp = fr.resize((max(1, int(fw * sc)), max(1, int(fh * sc))), Image.LANCZOS)
                    sheet2.alpha_composite(disp, (x0 + (fcw - disp.width) // 2, y0 + 16 + (fch - 18 - disp.height) // 2))
                    dr2.text((x0 + 6, y0 + 4), f'f{fi} ({im.info.get("duration", 0)}ms)', fill=(140, 165, 200, 255), font=font_sm)

    p2 = out_dir / 'verify_sheet_filmstrip.png'
    sheet2.save(p2)
    out_paths.append(p2)
    return out_paths


# ---------------------------------------------------------------------------
# Missing-form discovery (against gacha-table.html + optional manifest)
# ---------------------------------------------------------------------------

def load_gacha_form_uids(html_path: Path) -> tuple[set[str], set[str], dict[str, str], set[str], dict[str, str]]:
    """Return (base_uids, bs_uids, gif_remap, no_gif, unit_names) from gacha-table.html."""
    html = html_path.read_text(encoding='utf-8')
    m = re.search(r'<script id="gacha-data"[^>]*>(.*?)</script>', html, re.S)
    if not m:
        raise RuntimeError(f'gacha-data JSON not found in {html_path}')
    data = json.loads(m.group(1))
    units = data['units']
    base_uids = set(units.keys())
    bs_uids: set[str] = set()
    names: dict[str, str] = {}
    for uid, u in units.items():
        names[uid] = str(u[0])
        ext = u[11] or {}
        bs = ext.get('bs')
        if bs and bs.get('id'):
            bs_id = str(bs['id'])
            bs_uids.add(bs_id)
            names[bs_id] = f'{u[0]} ({"SLB" if bs.get("slb") else "BS"})'
        mx = ext.get('max')
        if mx and mx.get('id'):
            mx_id = str(mx['id'])
            bs_uids.add(mx_id)
            names[mx_id] = f'{u[0]} (MAX)'
            mbs = mx.get('bs')
            if mbs and mbs.get('id'):
                mbs_id = str(mbs['id'])
                bs_uids.add(mbs_id)
                names[mbs_id] = f'{u[0]} ({"NVA-SLB" if mbs.get("slb") else "NVA-BS"})'
    return base_uids, bs_uids, data.get('gif_remap', {}), set(data.get('no_gif', [])), names


def main() -> None:
    ap = argparse.ArgumentParser(description='Export FFBE unit motion animations from local CPKs')
    ap.add_argument('--gl-cpk', type=Path, default=DEFAULT_GL_CPK)
    ap.add_argument('--jp-zip-dir', type=Path, default=_default_jp_zip_dir())
    ap.add_argument('--gacha-html', type=Path, default=DEFAULT_GACHA_HTML)
    ap.add_argument('--uids', default='', help='Comma-separated unit form UIDs to export')
    ap.add_argument('--uids-file', type=Path, default=None, help='JSON or newline text file of UIDs')
    ap.add_argument('--out-dir', type=Path, default=ROOT / 'build/out/v020_gl_port/motion_proto')
    ap.add_argument('--formats', default='webp_lossless', help='Comma-separated: webp_lossless,webp_lossy,gif')
    ap.add_argument('--webp-method', type=int, default=4, help='WebP compression method 0..6 (default 4)')
    ap.add_argument('--webp-lossy-q', type=int, default=90, help='WebP lossy quality (default 90)')
    ap.add_argument('--workers', type=int, default=min(12, os.cpu_count() or 4))
    ap.add_argument('--chunk-size', type=int, default=24, help='Max UIDs per worker task for balanced parallelism')
    ap.add_argument('--summary-out', type=Path, default=None, help='Path for benchmark_summary.json (default: <out-dir>/benchmark_summary.json)')
    ap.add_argument('--verify-sheet', action='store_true', help='Generate dark/light + filmstrip QA PNGs')
    ap.add_argument('--audit-only', action='store_true', help='Only check CPK index coverage')
    args = ap.parse_args()

    t_start = time.perf_counter()
    print(f'[index] GL CPK: {args.gl_cpk}')
    print(f'[index] JP ZIP dir: {args.jp_zip_dir}')
    uid_index = build_cpk_unit_index(args.gl_cpk, args.jp_zip_dir)
    print(f'[index] Indexed {len(uid_index)} unit forms across all CPKs in {time.perf_counter() - t_start:.2f}s')

    unit_names: dict[str, str] = {}
    if args.gacha_html.is_file():
        _, _, _, _, unit_names = load_gacha_form_uids(args.gacha_html)

    target_uids: list[str] = []
    if args.uids:
        target_uids = [u.strip() for u in args.uids.split(',') if u.strip()]
    elif args.uids_file and args.uids_file.is_file():
        txt = args.uids_file.read_text(encoding='utf-8').strip()
        if txt.startswith('[') or txt.startswith('{'):
            obj = json.loads(txt)
            target_uids = obj if isinstance(obj, list) else obj.get('missing_uids', [])
        else:
            target_uids = [ln.strip() for ln in txt.splitlines() if ln.strip()]
    else:
        raise SystemExit('Specify --uids or --uids-file')

    missing_in_cpk = [u for u in target_uids if u not in uid_index]
    print(f'[check] Target UIDs: {len(target_uids)}, found in CPK: {len(target_uids) - len(missing_in_cpk)}, missing: {len(missing_in_cpk)}')
    if missing_in_cpk:
        print(f'[check] MISSING: {missing_in_cpk[:20]}')
    if args.audit_only:
        return

    formats = [f.strip() for f in args.formats.split(',') if f.strip()]
    args.out_dir.mkdir(parents=True, exist_ok=True)

    # Group UIDs by source CPK so each CPK zip member is read only once
    batches: dict[tuple, list[str]] = {}
    for uid in target_uids:
        if uid in uid_index:
            batches.setdefault(uid_index[uid]['source'], []).append(uid)

    chunk_size = max(1, args.chunk_size)
    tasks = []
    for src_spec, buids in sorted(batches.items()):
        for i in range(0, len(buids), chunk_size):
            sub_uids = buids[i:i + chunk_size]
            tasks.append({
                'source': src_spec,
                'uids': sub_uids,
                'uid_files': {u: sorted(uid_index[u]['files']) for u in sub_uids},
                'out_dir': str(args.out_dir),
                'formats': formats,
                'webp_method': args.webp_method,
                'webp_lossy_q': args.webp_lossy_q,
            })

    t_render = time.perf_counter()
    all_stats: dict[str, dict] = {}
    workers = max(1, min(args.workers, len(tasks)))
    if workers == 1:
        for t in tasks:
            all_stats.update(_process_cpk_batch(t))
    else:
        with ProcessPoolExecutor(max_workers=workers) as ex:
            futs = [ex.submit(_process_cpk_batch, t) for t in tasks]
            for fut in as_completed(futs):
                all_stats.update(fut.result())

    elapsed = time.perf_counter() - t_render
    print(f'[render] Exported {len(all_stats)} forms in {elapsed:.2f}s (workers={workers})')

    # Summarize per-format totals and averages
    fmt_totals = {f: 0 for f in formats}
    fmt_counts = {f: 0 for f in formats}
    for uid in target_uids:
        st = all_stats.get(uid, {})
        for m, minfo in st.get('motions', {}).items():
            for f, b in minfo.get('bytes', {}).items():
                fmt_totals[f] += b
                fmt_counts[f] += 1

    summary = {
        'uids': target_uids,
        'elapsed_s': round(elapsed, 3),
        'workers': workers,
        'formats': {},
        'per_unit': all_stats,
    }
    print('\n=== BENCHMARK SUMMARY ===')
    for f in formats:
        cnt = fmt_counts[f]
        tot = fmt_totals[f]
        avg = tot / cnt if cnt else 0
        # Estimate for 519 forms (3,566 motions: 519*6 + 452 win = 3,566; or 519*7 = 3,633 upper bound)
        est_3566_mb = avg * 3566 / (1024 * 1024)
        est_3633_mb = avg * 3633 / (1024 * 1024)
        summary['formats'][f] = {
            'files': cnt,
            'total_bytes': tot,
            'avg_bytes': round(avg, 1),
            'est_3566_mb': round(est_3566_mb, 2),
            'est_3633_mb': round(est_3633_mb, 2),
        }
        print(
            f'  {f:14s}: {cnt:3d} files, total={tot/1024/1024:.2f} MB, '
            f'avg={avg/1024:.1f} KB/file -> est 519 forms: {est_3566_mb:.1f} MB (3,566 files) / {est_3633_mb:.1f} MB (3,633 files)'
        )

    summary_path = args.summary_out if args.summary_out is not None else (args.out_dir / 'benchmark_summary.json')
    summary_path.parent.mkdir(parents=True, exist_ok=True)
    summary_path.write_text(json.dumps(summary, ensure_ascii=False, indent=2), encoding='utf-8')
    print(f'[out] Saved summary: {summary_path}')

    if args.verify_sheet:
        primary_fmt = 'webp_lossless' if 'webp_lossless' in formats else formats[0]
        webp_dir = args.out_dir / primary_fmt if len(formats) > 1 else args.out_dir
        sheets = generate_verification_sheets(target_uids, webp_dir, args.out_dir, unit_names)
        for sp in sheets:
            print(f'[qa] Verification sheet: {sp}')


if __name__ == '__main__':
    main()
