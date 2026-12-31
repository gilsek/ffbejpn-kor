"""Compile unscaled views of surviving terrain for previously flattened maps.

These scenes have local camera and actor coordinates shared across many event
files. Resolve world pixels from the native tile layers and decorations at
1:1 in that coordinate system. No exploration events or player sprites are
rendered. The compiler checks the packed pixels against these views.
"""
from dataclasses import dataclass
from hashlib import sha256

import map_bin_compiler as mb
import video_scene_tracker as tracker


@dataclass(frozen=True)
class Window:
    cpk: str
    native: int
    dx: int
    dy: int
    inliers: int
    # A surviving alternate state can be smaller than the room it belongs to.
    keep: tuple[int, int, int, int] | None = None


# Camera-world origin in native pixels, refined on 140px patches. The inlier
# count is registration evidence, not the number of objects in a native map.
WINDOWS = {
    "29755100.cpk": {0: Window("849010100.cpk", 8, -171, -8, 135)},
    "29780100.cpk": {
        # Re-render the room shared by 7800301 and 7800501. Older base maps
        # lost the lamps when decoding animated field decorations.
        7: Window("550220100.cpk", 16, -232, -232, 76),
        11: Window("845010100.cpk", 6, -53, 37, 158),
        # Native map 6 has an open gate. Preserve the closed gate here only.
        13: Window("845010100.cpk", 6, -53, 37, 155, (232, 232, 854, 440)),
    },
    "29828100.cpk": {
        1: Window("121010300.cpk", 11, -4, 377, 193),
        2: Window("121010300.cpk", 7, 522, 389, 27),
        5: Window("121010300.cpk", 37, 813, 156, 83),
    },
}


def compile_window(frame, window, native_bgr):
    """Use only the requested world rectangle. Map padding is opaque black."""
    h, w = frame.shape[:2]
    dx, dy = window.dx, window.dy
    x0, y0 = max(0, -dx), max(0, -dy)
    x1, y1 = min(w, native_bgr.shape[1] - dx), min(h, native_bgr.shape[0] - dy)
    if x0 >= x1 or y0 >= y1:
        raise ValueError("Stock map outside the requested view")
    keep = window.keep
    if keep:
        left, top, right, bottom = keep
        if not (x0 <= left < right <= x1 and y0 <= top < bottom <= y1):
            raise ValueError("Alternate state outside the registered map")
        alt = frame[top:bottom, left:right].copy()
    frame[:, :, :3] = 0
    frame[:, :, 3] = 255
    frame[y0:y1, x0:x1, :3] = native_bgr[y0+dy:y1+dy, x0+dx:x1+dx, ::-1]
    if keep:
        frame[top:bottom, left:right] = alt
    return [x0, y0, x1, y1]


def load_window(frame, name, mid):
    window = WINDOWS[name][mid]
    root = mb.ebc.DEFAULT_JP_PACK
    source = root / window.cpk
    world, meta = tracker.render_submap_reference(source, root / "map_common.cpk", window.native)
    rect = compile_window(frame, window, world)
    return dict(map=mid, native=window.cpk, native_map=window.native, objects=meta["prop_count"],
                source_sha256=sha256(source.read_bytes()).hexdigest(),
                rendered_sha256=sha256(world.tobytes()).hexdigest(),
                offset=[window.dx, window.dy], scale=1, inliers=window.inliers, written=rect,
                keep_original=window.keep, pixel_hash=sha256(frame.tobytes()).hexdigest())
