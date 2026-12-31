"""Mount the surviving 775 locations without touching their exploration maps.

Both story pairs use a single map archive. The six reconstructed areas keep their
original numbers and sheets. Only the actors in event.bin run in these slots.
"""
from __future__ import annotations

import hashlib
from pathlib import Path

import map_bin_compiler as mb
from story_backgrounds.native_711 import chip_ids, read_cpk

MAP = "29775100.cpk"
# Slot: source archive, submap ID, width, height, props, field events, label.
FIELDS = {
    6: ("550210100.cpk", 1, 21, 50, 132, 26, "폐허"),
    7: ("121010200.cpk", 39, 22, 50, 10, 1, "광산"),
    8: ("121020100.cpk", 19, 33, 32, 27, 5, "여관"),
    9: ("121020100.cpk", 5, 34, 54, 385, 15, "딜마기아"),
    10: ("121010400.cpk", 0, 30, 32, 163, 0, "장치의 가능성"),
}
# Preserve all local IDs, positions, script order and camera coordinates.
REMAP = {"397750101": {1: 6}, "397750102": {39: 7}, "397750202": {0: 10},
         "397750803": {19: 8, 5: 9}, "397750804": {1: 6}}
RESOURCES = {
    "7750101": ("502101,221102", "397750101,397750102,400301,400310"),
    "7750206": ("221104", "397750202,400206"),
    "7750808": ("222101,502101", "397750803,397750804,400106,400318,400201"),
}
# slot -> terminal command. A second scene starts at progress 1. The inn
# first moves to the city inside its own script, still at progress 0.
ROUTES = {
    "397750101": ((6, 10, 36), [(6, 7, ("change_scene", 1, 7, 8, 28))]),
    "397750102": ((7, 8, 28), [(7, 6, ("end_scene",))]),
    "397750803": ((8, 16, 21), [(8, 10, ("move_map", 9, 24, 35)), (9, 13, ("change_scene", 1, 6, 10, 36))]),
    "397750804": ((6, 10, 36), [(6, 5, ("end_scene",))]),
}


def capture_map(path: Path) -> Path:
    """Video subtraction uses the pre-restoration scenery, never the remastered table."""
    source = path.parent / "capture" / MAP
    if source.exists():
        if hashlib.sha256(source.read_bytes()).hexdigest() != "fe6215e5410d14bd1bc00c214aedaeacbfc72e7719c38fcb473e03d82747c135":
            raise ValueError("775 video reference has changed")
        return source
    return path


def mission_resources(mid, old):
    if mid not in RESOURCES:
        return old
    maps, rest = RESOURCES[mid]
    wanted = "297751," + rest
    if old not in (maps + "," + rest, wanted):
        raise ValueError(f"Unexpected resource order for {mid}: {old}")
    return wanted


def complete_overlook(field):
    """Restore the exposed floor in the story copy of 121010200/39 only."""
    if (field["map_id"], field["w"], field["h"]) != (7, 22, 50):
        raise ValueError("Unexpected 775 overlook geometry")
    layer = field["layers"][1]
    sheet, tile = layer[32*22+8]
    if sheet <= 0 or tile != 28 or layer[35*22+12] != (sheet, 256):
        raise ValueError("Unexpected 775 overlook tiles")
    # JP 85–88s and 123–125s. The stock map ends at 36*58, but the
    # (465,1644) camera shows x=145..784 and reaches y=2211 on a tall screen.
    # The last row continues the same grass edge below the recording.
    strips = [
        (7, 32, (63, 64)),
        (7, 33, (80, 81)),
        (3, 34, (29, 30)),
        (3, 35, (46, 47)),
        (2, 36, (28, 27, 28, 27, 28, 27, 28, 27, 28, 272, 273, 274)),
        (2, 37, (45, 44, 45, 187, 188, 189, 190, 191, 192, 187, 188, 189)),
        (2, 38, (28, 27, 28, 204, 205, 206, 207, 208, 209, 204, 205, 206)),
    ]
    updates = {}
    for x, y, tiles in strips:
        for offset, new in enumerate(tiles):
            col = x + offset
            idx = y*22 + col
            old = (sheet, 27 + (1-col % 2) + 17*(y % 2)) if y < 36 else (-1, -1)
            if layer[idx] != old:
                raise ValueError(f"Unexpected 775 overlook floor at {col},{y}")
            updates[idx] = (sheet, new)
    for idx, item in updates.items():
        layer[idx] = item


def close_inn_door(field):
    """JP 1692..1781s: the door behind Heltich stays closed after the pan."""
    if (field["map_id"], field["w"], field["h"]) != (9, 34, 54):
        raise ValueError("Unexpected 775 city geometry")
    floor = field["base_layer"]
    top = 30*34+24
    sheet, tile = floor[top-1]
    if (sheet <= 0 or tile != 80 or floor[top+33] != (sheet, 97)
            or floor[top] != (10000, 14) or floor[top+34] != (10000, 14)):
        raise ValueError("Unexpected 775 city doorway")
    floor[top], floor[top+34] = (sheet, 50), (sheet, 67)


def _native(*, restore_tiles):
    """Copy referenced images byte-for-byte, deduplicating only equal images."""
    files, chips, maps, by_digest = {}, [], [], {}
    for slot, (filename, idx, w, h, props, events, _) in FIELDS.items():
        pack = read_cpk(mb.ebc.DEFAULT_JP_PACK / filename)
        doc = mb.parse_map_bin(pack["map.bin"])
        if mb.compile_map_bin(doc) != pack["map.bin"]:
            raise ValueError(f"Failed native map round trip: {filename}")
        src = next(m for m in doc["submaps"] if m["map_id"] == idx)
        if (src["w"], src["h"], len(src["objs"]), src["ev_cnt"]) != (w, h, props, events):
            raise ValueError(f"Unexpected field layout: {filename}/{idx}")
        ids = {}
        for cid in sorted(chip_ids(src)):
            data = pack[dict(doc["chips"])[cid]]
            digest = hashlib.sha256(data).digest()
            if digest not in by_digest:
                new_id = 20700 + len(chips)
                name = f"c775_v{new_id}.png"
                by_digest[digest] = new_id
                chips.append((new_id, name))
                files[name] = data
            ids[cid] = by_digest[digest]

        def rebase(layer):
            return [(ids.get(chip, chip), tile) for chip, tile in layer]

        objects = [dict(o, chip_id=ids.get(o["chip_id"], o["chip_id"])) if o["has_img"] else o
                   for o in src["objs"]]
        maps.append(dict(src, map_id=slot, name_id=120002 + 2*slot, ev_cnt=0, ev_raw=b"",
                         base_layer=rebase(src["base_layer"]), layers=[rebase(t) for t in src["layers"]],
                         objs=objects))
        if restore_tiles and slot == 7:
            complete_overlook(maps[-1])
        if restore_tiles and slot == 9:
            close_inn_door(maps[-1])
    return maps, chips, files


def install(doc, pngs, text, *, restore_tiles=True):
    if [m["map_id"] for m in doc["submaps"]] != list(range(6)):
        raise ValueError("Expected the six original story maps of 775")
    maps, chips, files = _native(restore_tiles=restore_tiles)
    if set(files) & pngs.keys() or dict(chips).keys() & dict(doc["chips"]).keys():
        raise ValueError("775 native sheet collision")
    doc["submaps"].extend(maps)
    doc["chips"].extend(chips)
    pngs.update(files)
    for m in maps:
        text += f"{m['name_id']},{FIELDS[m['map_id']][-1]}\r\n".encode("utf-8")
    return text


def verify(doc, pack, *, restore_tiles=None):
    if [m["map_id"] for m in doc["submaps"]] != list(range(11)) or doc["start_map"] not in range(6):
        raise ValueError("Missing or invalid story maps in 775")
    # Old snapshots may be used as input. The release verifier explicitly
    # selects its expected revision and compares the whole packed map below.
    if restore_tiles is None:
        restore_tiles = doc["submaps"][7]["layers"][1][36*22+2] != (-1, -1)
    maps, chips, files = _native(restore_tiles=restore_tiles)
    if doc["chips"][-len(chips):] != chips or len(dict(doc["chips"])) != len(doc["chips"]):
        raise ValueError("Invalid 775 native mapchip assignments")
    if any(pack.get(name) != raw for name, raw in files.items()):
        raise ValueError("Changed native 775 texture")
    expected = dict(doc, submaps=doc["submaps"][:6] + maps)
    if mb.compile_map_bin(expected) != pack["map.bin"]:
        raise ValueError("775 native layers, props or event data changed")
    for m in maps:
        line = f"{m['name_id']},{FIELDS[m['map_id']][-1]}".encode()
        if pack["map_text.txt"].splitlines().count(line) != 1:
            raise ValueError(f"Incorrect map name {m['map_id']}")
    report = {"slots": list(FIELDS), "sheets": len(files), "props": sum(len(m["objs"]) for m in maps)}
    if restore_tiles:
        from io import BytesIO
        from PIL import Image
        field = next(m for m in maps if m["map_id"] == 7)
        floor = field["layers"][1]
        cid = floor[36*22+2][0]
        with Image.open(BytesIO(files[dict(chips)[cid]])) as atlas:
            if atlas.size != (986, 986):
                raise ValueError("Incorrect 775 overlook sheet")
            alpha = atlas.convert("RGBA").getchannel("A")
            for row in range(30, 39):
                for col in range(2, 14):
                    chip, tile = floor[row*22+col]
                    u, v = tile % 17 * 58, tile // 17 * 58
                    if chip != cid or alpha.crop((u, v, u+58, v+58)).getextrema() != (255, 255):
                        raise ValueError(f"Exposed sky in 775 overlook at {col},{row}")
        report["overlook_floor"] = [2, 30, 14, 39]
        report["city_door"] = [24, 30, 24, 31]
    return report


def ensure_map(path: Path):
    """Extend a previously built six-slot story map. Never rewrite a shared field."""
    if path.name != MAP or path.parent.name != "775":
        raise ValueError("Expected the isolated 775 story archive")
    raw = read_cpk(path)
    doc = mb.parse_map_bin(raw["map.bin"])
    if len(doc["submaps"]) == 11:
        return verify(doc, raw)
    pngs = {name: raw[name] for _, name in doc["chips"]}
    if set(raw) != set(pngs) | {"map.bin", "map_text.txt", "map_teller.txt"}:
        raise ValueError("Unrecognized files in 775 base map")
    text = install(doc, pngs, raw["map_text.txt"])
    temp = path.with_suffix(".linked.cpk")
    mb.pack_map_cpk(temp, mb.compile_map_bin(doc), pngs, map_text=text, map_teller=raw["map_teller.txt"])
    result = read_cpk(temp)
    if result["map.bin"] != mb.compile_map_bin(doc) or any(result[n] != b for n, b in pngs.items()):
        raise ValueError("775 map failed round trip")
    report = verify(mb.parse_map_bin(result["map.bin"]), result)
    temp.replace(path)
    return report


def _directors(doc):
    pairs = [(m["map_id"], ev, pg) for m in doc["maps"] for ev in m["events"]
             for pg in ev["pages"] if pg["script"]]
    result = {}
    for slot, ev, pg in pairs:
        if (slot in result or ev["event_id"] != 200000 or pg.get("switches")
                or pg["start_term"] != mb.ebc.START_TERM_AUTO):
            raise ValueError(f"Unexpected director at 775 slot {slot}")
        result[slot] = pg["script"]
    return result


def check_route(stem, doc):
    start, routes = ROUTES[stem]
    if (doc["start_map"], doc["start_x"], doc["start_y"]) != start:
        raise ValueError(f"{stem} has the wrong starting map or tile")
    scripts = _directors(doc)
    if set(scripts) != {slot for slot, _, _ in routes}:
        raise ValueError(f"{stem} missing or unexpected director")
    expected_line = 210001
    for slot, count, terminal in routes:
        commands = scripts[slot]
        lines = [c["text_id"] for c in commands if c["op"] == "dialogue"]
        if lines != list(range(expected_line, expected_line + count)):
            raise ValueError(f"{stem}/{slot} missing or repeated lines")
        expected_line += count
        ends = [c for c in commands if c["op"] in ("move_map", "change_scene", "end_scene")]
        if len(ends) != 1 or ends[0] != commands[-1]:
            raise ValueError(f"{stem}/{slot} early or missing transition")
        last = ends[0]
        actual = (last["op"],) + tuple(last[k] for k in ("progress", "map_id", "x", "y") if k in last)
        if actual != terminal:
            raise ValueError(f"{stem}/{slot} wrong transition {actual}")
        fades = [i for i, c in enumerate(commands) if c["op"] == "fade"]
        if not fades or commands[fades[-1]]["mode"] != 1 or not any(
                c["op"] == "sync" for c in commands[fades[-1]+1:-1]):
            raise ValueError(f"{stem}/{slot} exit before fade completes")
    return f"{stem}: {expected_line-210001} lines, exit {routes[-1][2]}"


def airships(script):
    """Replay only the sky track from 121010200/39 (JP 73–125s), behind the ridgeline."""
    fades = [i for i, c in enumerate(script) if c["op"] == "fade"]
    if (len(fades) != 2 or [script[i]["mode"] for i in fades] != [0, 1]
            or script[-1]["op"] != "end_scene"
            or any(c["op"] in ("play_ssbp", "stop_ssbp") for c in script)):
        raise ValueError("Unexpected 775 mountaintop sequence")
    script.insert(-1, dict(op="stop_ssbp", effect_id=1004))
    script.insert(fades[0], dict(op="play_ssbp", effect_id=1004, ssbp_file="ev_tunnel_sky.ssbp",
                                 project="ev_tunnel_sky", anim="sky_airship/anime",
                                 x=0, y=0, layer=0, loop=1, flag=2))


def link(stem, spec, submaps):
    """Move only the affected directors to the story slots, keeping the existing event IDs."""
    if "maps" in spec:
        doc = spec
    else:
        _, texts, tellers, doc = mb.ebc.compile_scene_spec(spec)
        doc.update(event_text=texts, event_teller=tellers, extra_files=spec.get("extra_files", {}))
    remap = REMAP[stem]
    active = {m["map_id"]: m for m in doc["maps"] if m["events"]}
    if active.keys() != remap.keys():
        raise ValueError(f"Unexpected active maps in {stem}")
    doc["start_map"] = remap[doc["start_map"]]
    doc["maps"] = [dict(map_id=i, width=w, height=h, events=[]) for i, w, h in submaps]
    by_id = {m["map_id"]: m for m in doc["maps"]}
    for index, source in active.items():
        dest = by_id[remap[index]]
        if (source["width"], source["height"]) != (dest["width"], dest["height"]):
            raise ValueError(f"Unexpected native map size in {stem}")
        dest["events"] = source["events"]
    for slot, commands in _directors(doc).items():
        if stem == "397750102" and slot == 7:
            airships(commands)
        for cmd in commands:
            if cmd["op"] == "move_map":
                cmd["map_id"] = remap[cmd["map_id"]]
        if stem in ROUTES:
            terminal = next(t for i, _, t in ROUTES[stem][1] if i == slot)
            if terminal[0] == "change_scene":
                if commands[-1]["op"] != "end_scene":
                    raise ValueError(f"Unexpected exit in {stem}")
                _, progress, target, x, y = terminal
                commands[-1] = dict(op="change_scene", progress=progress, map_id=target, x=x, y=y)
    if stem in ROUTES:
        check_route(stem, doc)
    return doc
