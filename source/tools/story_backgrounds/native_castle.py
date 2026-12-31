"""Use original castle layers in the five registered 717/719 story slots."""
from dataclasses import dataclass
from hashlib import sha256

import map_bin_compiler as mb
from story_backgrounds.native_711 import chip_ids, read_cpk


@dataclass(frozen=True)
class View:
    native: int
    objects: int
    tiles: tuple[int, int]
    old_tiles: tuple[int, int]
    dx: int
    dy: int
    scale: float = 1.0

    def project(self, pos, *, actor=False):
        # Actor data in both script builders uses the upper left corner.
        # Only the 58px sprites on the last map need a scale adjustment.
        anchor = 54 if actor else 0
        return tuple(round((p + anchor) * self.scale + d) - anchor
                     for p, d in zip(pos, (self.dx, self.dy)))


SOURCE = "142010300.cpk"
# Translation from the previous padded captures into native world coordinates.
# Matched to the recording at 717 227..259, 265..269 and 719 272..280,
# 354..366, 516..530 seconds. Two scenes share the same throne room.
VIEWS = {
    "29717300.cpk": {
        0: View(0, 147, (33, 43), (17, 23), 464, 407),
        1: View(17, 33, (49, 45), (20, 27), 868, 919),
    },
    "29719300.cpk": {1: View(10, 11, (33, 41), (20, 29), 407, 91)},
    "29719400.cpk": {1: View(2, 157, (31, 42), (20, 31), 350, 716)},
    "29719500.cpk": {1: View(0, 147, (33, 43), (20, 31), 425, 298, 0.9677)},
}


def native_slot(src, slot, view):
    if (src["map_id"] != view.native or len(src["objs"]) != view.objects
            or (src["w"], src["h"]) != view.tiles or not all(src["layers"])):
        raise ValueError(f"Unexpected castle scenery on {view.native}")
    # Keep the slot's text ID. The exploration scripts contain unrelated triggers.
    return dict(src, map_id=slot["map_id"], name_id=slot["name_id"], ev_cnt=0, ev_raw=b"")


def install_views(filename, doc, pngs):
    views = VIEWS[filename]
    raw = read_cpk(mb.ebc.DEFAULT_JP_PACK / SOURCE)
    stock = mb.parse_map_bin(raw["map.bin"])
    if mb.compile_map_bin(stock) != raw["map.bin"]:
        raise ValueError("Castle source failed lossless round-trip")
    by_id = {s["map_id"]: s for s in stock["submaps"]}
    used, report = set(), []
    for i, slot in enumerate(doc["submaps"]):
        mid = slot["map_id"]
        if mid not in views:
            continue
        view = views[mid]
        if (slot["w"], slot["h"]) != view.old_tiles:
            raise ValueError(f"Unregistered layout {filename}/{mid}")
        new = native_slot(by_id[view.native], slot, view)
        doc["submaps"][i] = new
        used.update(chip_ids(new))
        report.append(dict(map=mid, native=SOURCE, native_map=view.native, objects=view.objects,
                           offset=[view.dx, view.dy], scale=view.scale, tiles=view.tiles,
                           old_tiles=view.old_tiles, excluded_exploration_events=by_id[view.native]["ev_cnt"],
                           map_bin_sha256=sha256(raw["map.bin"]).hexdigest()))
    if len(report) != len(views) or used.intersection(dict(doc["chips"])):
        raise ValueError("Missing castle view or overlapping mapchip IDs")
    if doc["start_map"] in views:
        doc["start_x"], doc["start_y"] = 16, 16  # 717 throne room
    originals = dict(stock["chips"])
    for i, cid in enumerate(sorted(used), 1):
        name = f"c{filename[2:6]}_jp_{i:03d}.png"
        doc["chips"].append((cid, name))
        pngs[name] = raw[originals[cid]]
    return report


def project_scene(filename, submaps, chunks):
    """Rebase the capture-era camera, actors, paths and map transfers together.

    The original pre-integration build still uses padded captures. Fail closed
    if just some slots have been replaced or the input layout is unknown.
    """
    views = VIEWS[filename]
    sizes = {mid: (w, h) for mid, w, h in submaps}
    if all(sizes.get(mid) == v.old_tiles for mid, v in views.items()):
        return
    if any(sizes.get(mid) != v.tiles for mid, v in views.items()):
        raise ValueError(f"Unexpected story submaps for {filename}")

    def rebase_step(step, view):
        if "camera" in step:
            cam = step["camera"]
            cam["to_pos"] = view.project(cam["to_pos"])
        if "to_pos" in step:
            step["to_pos"] = view.project(step["to_pos"], actor=True)
        for child in step.get("parallel", []):
            rebase_step(child, view)

    for i, ch in enumerate(chunks):
        mid = ch.get("target_map", ch.get("map_id"))
        if mid not in views:
            continue
        view = views[mid]
        if "start_pos" in ch:  # 719 scripts
            ch["start_pos"] = view.project(ch["start_pos"])
            tile = tuple(c // mb.TILE_PX for c in ch["start_pos"])
        else:  # 717 scripts keep a separate camera and start tile
            ch["camera"]["pos"] = view.project(ch["camera"]["pos"])
            center = tuple(c * mb.TILE_PX + mb.TILE_PX // 2 for c in ch["start_tile"])
            tile = tuple(c // mb.TILE_PX for c in view.project(center))
            ch["start_tile"] = tile
        if i:
            transfers = [s["raw_cmd"] for s in chunks[i - 1]["steps"]
                         if s.get("raw_cmd", {}).get("op") == "move_map"]
            if len(transfers) != 1 or transfers[0]["map_id"] != mid:
                raise ValueError(f"Missing entrance to {filename}/{mid}")
            transfers[0]["x"], transfers[0]["y"] = tile
        for actor in ch["actors"]:
            actor["pos"] = view.project(actor["pos"], actor=True)
        for step in ch["steps"]:
            rebase_step(step, view)
