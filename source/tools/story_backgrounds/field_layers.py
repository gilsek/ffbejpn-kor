"""Restore scene depth and native looping objects on flattened story maps.

Existing cells, walkability, events and chip textures are preserved. A scene
whose camera needs more height can explicitly append empty rows at the bottom.
Coordinates use the map's native pixels, independent of the Android viewport.
"""
from __future__ import annotations

from collections import defaultdict
from copy import deepcopy
from dataclasses import dataclass
from hashlib import sha256
from io import BytesIO
from functools import lru_cache
from importlib import import_module
import json
import re
from pathlib import Path
from typing import Callable

import cv2 as cv
import numpy as np
from PIL import Image

from story_backgrounds.place_v028 import mb, read_map, render


SIZE = mb.SHEET_PX
FIELDS = Path(__file__).with_name("fields")
FOREGROUNDS = json.loads((FIELDS / "foreground.json").read_bytes())


def require(ok, message):
    if not ok:
        raise ValueError(message)


@lru_cache(maxsize=4)
def _native_chip(pack_dir, source, chip, digest):
    require(Path(source).name == source and source.endswith(".cpk"), "Expected a local JP pack name")
    pack = mb._cpk.Cpk.load_bytes((pack_dir/source).read_bytes(), encoding="cp932")
    entry, = [f for f in pack.files if f.filename == chip]
    raw = pack.file_bytes(entry.toc_index)
    require(sha256(raw).hexdigest() == digest, f"Unexpected native chip {chip}")
    return np.asarray(Image.open(BytesIO(raw)).convert("RGBA"))


def native_frames(source, chip, digest, layout, pack_dir=None):
    """Read the original horizontal sequence. The caller applies its map-specific timing."""
    x, y, w, h, mode, count, delay = layout
    require(mode in (0, 1, 2) and w > 0 and h > 0, f"Invalid layout on {chip}")
    count = count if mode else 1
    require(1 <= count <= 32, f"Invalid frame count on {chip}")
    src = _native_chip(pack_dir or mb.ebc.DEFAULT_JP_PACK, source, chip, digest)
    require(0 <= x <= src.shape[1]-w*count and 0 <= y <= src.shape[0]-h, f"Clipped source on {chip}")
    return [src[y:y+h, x+i*w:x+(i+1)*w].copy() for i in range(count)]


def foreground(ground, points):
    """Copy existing terrain through an explicit occlusion mask without changing its colours."""
    poly = np.asarray(points, dtype=np.int32)
    require(poly.ndim == 2 and poly.shape[1] == 2 and len(poly) >= 3, "Invalid silhouette")
    x, y, w, h = cv.boundingRect(poly)
    require(x >= 0 and y >= 0 and x+w <= ground.shape[1] and y+h <= ground.shape[0],
            "Foreground outside map")
    require(cv.contourArea(poly) > 0, "Empty silhouette")
    part = ground[y:y+h, x:x+w].copy()
    mask = np.zeros((h, w), dtype=np.uint8)
    cv.fillPoly(mask, [poly-(np.array([x, y], dtype=np.int32))], 255)
    part[mask == 0] = 0
    require(np.any(part[:, :, 3]), "Blank foreground")
    return x, y, part


class Sheets:
    """Pack a horizontal run of phases into one row. Larger windows split at fixed world coordinates."""

    def __init__(self, doc, name):
        self.doc = doc
        self.name = name.removesuffix(".cpk")
        self.tiles = {}
        self.shelves = []
        self.used = {n for n, _ in doc["chips"]}
        self.names = set(dict(doc["chips"]).values())
        self.reuse = {}

    def _reserve(self, width, height):
        require(0 < width <= SIZE and 0 < height <= SIZE, "Bad chip size")
        candidates = [(h-height, SIZE-x-width, row) for row, (_, x, _, h) in enumerate(self.shelves)
                      if h >= height and x+width <= SIZE]
        if candidates:
            i = min(candidates)[-1]
            cid, x, y, h = self.shelves[i]
            self.shelves[i][1] += width
            return cid, x, y
        used = defaultdict(int)
        for cid, x, y, h in self.shelves:
            used[cid] = max(used[cid], y+h)
        available = [(SIZE-y-height, cid, y) for cid, y in used.items() if y+height <= SIZE]
        if available:
            _, cid, y = min(available)
        else:
            cid = next(c for c in range(20200, 30000) if c not in self.used)
            name = f"f{self.name}_{len(self.tiles):02}.png"
            require(name not in self.names, "Field sheet collision")
            self.used.add(cid)
            self.names.add(name)
            self.doc["chips"].append((cid, name))
            self.tiles[cid] = np.zeros((SIZE, SIZE, 4), dtype=np.uint8)
            y = 0
        self.shelves.append([cid, width, y, height])
        return cid, 0, y

    def paste(self, strip):
        h, w = strip.shape[:2]
        key = (w, h, sha256(strip.tobytes()).digest())
        if key not in self.reuse:
            cid, x, y = self._reserve(w, h)
            self.tiles[cid][y:y+h, x:x+w] = strip
            self.reuse[key] = (cid, x, y)
        return self.reuse[key]

    def objects(self, px, py, frames, layer, delay=0):
        n = len(frames)
        require(0 < n <= 32 and 0 <= layer <= 3, "Unsupported field object")
        require((1 <= delay <= 120) if n > 1 else delay == 0, "Invalid animation interval")
        require(len({a.shape for a in frames}) == 1, "Unequal phases")
        h, w, channels = frames[0].shape
        require(channels == 4 and h > 0 and w > 0 and all(a.dtype == np.uint8 for a in frames),
                "Expected nonempty RGBA images")
        if n > 1:
            require(len({sha256(a.tobytes()).digest() for a in frames}) > 1, "Frozen animation")
        for y in range(0, h, SIZE):
            for x in range(0, w, SIZE//n):
                fragments = [a[y:y+SIZE, x:x+SIZE//n] for a in frames]
                if not any(np.any(z[:, :, 3]) for z in fragments):
                    continue
                ph, pw = fragments[0].shape[:2]
                chip, sx, sy = self.paste(np.concatenate(fragments, axis=1))
                yield dict(px=px+x, py=py+y, pw=pw, ph=ph, hit=0, has_img=1, chip_id=chip, sx=sx, sy=sy,
                           b1=int(n > 1), b2=n if n > 1 else 0, b3=delay, z_layer=layer, b5=0, alpha_pct=100)

    def encode(self):
        names = dict(self.doc["chips"])
        for cid, sheet in self.tiles.items():
            data = BytesIO()
            Image.fromarray(sheet).save(data, format="PNG", compress_level=6)
            yield names[cid], data.getvalue()


def base_pixels(sm, sheets):
    """Read just the underlying ground. Previous overlays remain in the map, in their old order."""
    return render(dict(sm, objs=[], layers=[]), sheets)


@dataclass(frozen=True)
class TallerField:
    build: Callable | None
    rows: int

    def __call__(self, key, ground, put):
        self.build(key, ground, put)


def append_rows(sm, rows):
    """A blank suffix never shifts existing tile indices or implicit collision cells."""
    require(type(rows) is int and rows > 0, "Invalid extra rows")
    require(not any(sm["layers"]), "Cannot extend a layered grid")
    cells = rows * sm["w"]
    sm["h"] += rows
    sm["base_layer"].extend([(-1, -1)] * cells)
    sm["hit_grid"] += bytes(cells)
    if sm["attr_grid"]:
        sm["attr_grid"] += bytes(cells)


def check_foreground(ground, block, key, x, y):
    """A foreground copies terrain, or is an individually reviewed object missing from that terrain."""
    h, w = block.shape[:2]
    sample = ground[y:y+h, x:x+w]
    mask = block[:, :, 3] != 0
    if sample.shape == block.shape and np.array_equal(sample[mask], block[mask]):
        return
    matches = [row for row in FOREGROUNDS.get(key, []) if [x, y, w, h] in row["boxes"]]
    require(len(matches) == 1 and matches[0]["pixels"] == sha256(block.tobytes()).hexdigest(),
            f"Foreground recoloured terrain or unknown prop {key} ({x}, {y}, {w}, {h})")


def check_extension(original, result, before, after, new_ids, targets, name=None):
    """Require a reversible, non-colliding extension of the old maps and validate every new texture window."""
    source = deepcopy(result)
    require(len(original["submaps"]) == len(result["submaps"]), "Changed map count")
    source["chips"] = [p for p in source["chips"] if p[0] not in new_ids]
    active = set()
    for base, final in zip(original["submaps"], source["submaps"], strict=True):
        old_size = len(base["objs"])
        added = final["objs"][old_size:]
        slot = base["map_id"]
        spec = targets.get(slot) if isinstance(targets, dict) else None
        camera_only = isinstance(spec, TallerField) and spec.build is None
        require(bool(added) == (slot in targets and not camera_only), f"Unexpected layer coverage on {slot}")
        if isinstance(spec, TallerField):
            cells = spec.rows * base["w"]
            require(final["h"] == base["h"] + spec.rows and final["w"] == base["w"], "Wrong canvas extent")
            require(final["base_layer"][-cells:] == [(-1, -1)] * cells, "Nonempty appended tile")
            for grid in ("hit_grid", "attr_grid"):
                if base[grid]:
                    require(final[grid][-cells:] == bytes(cells), f"Nonempty appended {grid}")
                    final[grid] = final[grid][:-cells]
            del final["base_layer"][-cells:]
        ground = None
        for obj in added:
            cid = obj["chip_id"]
            active.add(cid)
            require(not obj["hit"] and obj["has_img"] and cid in new_ids, f"Unsafe field object {slot}")
            x, y, w, h = (obj[k] for k in ("px", "py", "pw", "ph"))
            sx, sy = obj["sx"], obj["sy"]
            phases = obj["b2"] or 1
            require(0 <= x <= final["w"]*58-w and 0 <= y <= final["h"]*58-h, f"Clipped world object {slot}")
            require(0 <= sx <= SIZE-w*phases and 0 <= sy <= SIZE-h, "Clipped frame in sheet")
            require(after[cid].shape == (SIZE, SIZE, 4), "Unexpected atlas")
            block = after[cid][sy:sy+h, sx:sx+w*phases]
            require(np.any(block[:, :, 3]), "Invisible object")
            if obj["z_layer"] == 3 and phases == 1:
                if ground is None:
                    ground = base_pixels(base, before)
                check_foreground(ground, block, f"{name}:{slot}", x, y)
        del final["objs"][old_size:]
        if isinstance(spec, TallerField):
            final["h"] = base["h"]
    require(active == new_ids, "Unused overlay atlas")
    require(mb.compile_map_bin(source) == mb.compile_map_bin(original), "Changed original map fields")
    for cid in before:
        require(np.array_equal(before[cid], after[cid]), f"Original chip {cid} changed")


def recipes(areas=()):
    """Bind an authored overlay to exactly one packaged story map and one slot."""
    result = defaultdict(dict)
    for path in sorted(FIELDS.glob("field_*.py")):
        area = path.stem.removeprefix("field_")
        require(re.fullmatch(r"\d{3}", area), f"Invalid episode {path.stem}")
        if areas and area not in areas:
            continue
        prefix = "29" + {"801": "810", "806": "820"}.get(area, area)
        fields = import_module("story_backgrounds.fields." + path.stem)
        require(fields.TARGETS, f"Missing targets in {path.name}")
        rows = getattr(fields, "EXTRA_ROWS", {})
        camera_only = getattr(fields, "CAMERA_ONLY", set())
        require(camera_only <= rows.keys(), f"Missing camera extension in {path.name}")
        require(rows.keys() <= set(fields.TARGETS), f"Unowned extension in {path.name}")
        for key in sorted(fields.TARGETS):
            name, slot = key.split(":")
            require(re.fullmatch(prefix + r"\d00\.cpk", name) and str(int(slot)) == slot,
                    f"Wrong map owner {path.name}: {key}")
            require(int(slot) not in result[name], f"Duplicate overlay {key}")
            build = None if key in camera_only else fields.build
            result[name][int(slot)] = TallerField(build, rows[key]) if key in rows else build
    return dict(result)


def extend(original, before, name, slots):
    """Give each recipe the unmodified ground, including when its destination is taller."""
    doc = deepcopy(original)
    sheets = Sheets(doc, name)
    maps = {m["map_id"]: m for m in doc["submaps"]}
    require(len(maps) == len(doc["submaps"]) and slots and slots.keys() <= maps.keys(), f"Unknown slot in {name}")
    details = {}
    for slot, build in sorted(slots.items()):
        key = f"{name}:{slot}"
        sm = maps[slot]
        base = base_pixels(sm, before)
        base.setflags(write=False)
        if isinstance(build, TallerField):
            append_rows(sm, build.rows)
            if build.build is None:
                # A static set needs room to pan, without adding a dummy sprite.
                details[key] = []
                continue
        applied = []

        def put(x, y, frames, layer, delay=0):
            frames = list(frames)
            require(all(isinstance(a, (int, np.integer)) for a in (x, y, layer, delay)), f"Noninteger offset {key}")
            x, y, layer, delay = map(int, (x, y, layer, delay))
            require(frames and 0 <= x <= base.shape[1]-frames[0].shape[1] and
                    0 <= y <= sm["h"]*58-frames[0].shape[0], f"Outside map bounds {key} at {x},{y}")
            new = list(sheets.objects(x, y, frames, layer, delay))
            require(new, f"Invisible overlay {key} at {x},{y}")
            sm["objs"].extend(new)
            applied.append(dict(x=x, y=y, width=frames[0].shape[1], height=frames[0].shape[0], phases=len(frames),
                                layer=layer, delay=delay, parts=len(new),
                                pixels=sha256(b"".join(im.tobytes() for im in frames)).hexdigest()))

        build(key, base, put)
        require(applied, f"No visual objects placed in {key}")
        details[key] = applied
    return doc, sheets, details


def build_map(src, dest, slots, template=None):
    """Pack into a fresh path, then verify decoded chips and every old and new field."""
    require(src.name == dest.name and not dest.exists(), f"Expected a fresh destination for {src.name}")
    original, old_items, before = read_map(src)
    doc, sheets, details = extend(original, before, src.name, slots)
    added = dict(sheets.encode())
    require(not old_items.keys() & added.keys(), "Resource name collision")
    payload = {n: data for n, data in old_items.items() if n not in {"map.bin", "map_teller.txt", "map_text.txt"}}
    mb.pack_map_cpk(dest, mb.compile_map_bin(doc), {**payload, **added}, map_text=old_items["map_text.txt"],
                    map_teller=old_items["map_teller.txt"], template_cpk=template)
    result, files, after = read_map(dest)
    require(all(files[k] == raw for k, raw in old_items.items() if k != "map.bin"), "Source resource changed")
    require(set(files) == set(old_items) | set(added), "Unexpected packed resources")
    require(mb.compile_map_bin(result) == mb.compile_map_bin(doc), "Map did not round trip")
    for cid, atlas in sheets.tiles.items():
        require(np.array_equal(after[cid], atlas), f"Overlay chip {cid} failed decoding")
    check_extension(original, result, before, after, set(sheets.tiles), slots, src.name)
    return dict(baseline=sha256(src.read_bytes()).hexdigest(), output=sha256(dest.read_bytes()).hexdigest(),
                chips={name: sha256(data).hexdigest() for name, data in added.items()}, fields=details,
                extra_rows={str(i): spec.rows for i, spec in slots.items() if isinstance(spec, TallerField)})
