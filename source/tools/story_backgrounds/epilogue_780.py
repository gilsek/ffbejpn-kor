"""Mount the two surviving fields in 780 without the exploration NPCs.

Only the linked story directors own the crowd. Keep all native tile layers
and props, including the common sheets, and leave the shared fields intact.
"""
import map_bin_compiler as mb
from story_backgrounds.native_711 import chip_ids, read_cpk


SOURCES = {
    18: ("550220100.cpk", 1, (40, 47), 15, 19, "용의 마을 광장"),
    19: ("550450100.cpk", 0, (35, 28), 462, 12, "렉사의 저택"),
}


def story_slot(sm, mid, ids):
    """Keep the native terrain, collision and decorations but no field events."""
    _, src, size, objects, events, _ = SOURCES[mid]
    if (sm["map_id"] != src or (sm["w"], sm["h"]) != size or len(sm["objs"]) != objects
            or sm["ev_cnt"] != events or not chip_ids(sm) <= ids.keys()):
        raise ValueError(f"Unexpected native layout for 7800807/{mid}")

    def layer(tiles):
        return [(ids.get(cid, cid), tile) for cid, tile in tiles]

    objs = [dict(o, chip_id=ids.get(o["chip_id"], o["chip_id"])) if o["has_img"] else o
            for o in sm["objs"]]
    return dict(sm, map_id=mid, name_id=120002 + 2 * mid, ev_cnt=0, ev_raw=b"",
                layers=[layer(t) for t in sm["layers"]], base_layer=layer(sm["base_layer"]), objs=objs)


def install_epilogue(doc, pngs, text):
    if [s["map_id"] for s in doc["submaps"]] != list(range(18)):
        raise ValueError("Expected the 18 existing 780 story maps")
    for mid, (file, index, *_rest, title) in SOURCES.items():
        raw = read_cpk(mb.ebc.DEFAULT_JP_PACK / file)
        native = mb.parse_map_bin(raw["map.bin"])
        if mb.compile_map_bin(native) != raw["map.bin"]:
            raise ValueError(f"Native map failed round trip: {file}")
        original = next(s for s in native["submaps"] if s["map_id"] == index)
        chips = dict(native["chips"])
        # Field chip IDs overlap the story atlas. Rebase only these new slots.
        ids = {cid: 20780 + (mid - 18) * 10 + i for i, cid in enumerate(sorted(chip_ids(original)))}
        if set(ids.values()) & dict(doc["chips"]).keys():
            raise ValueError("Epilogue chip collision")
        for cid, new_id in ids.items():
            name = f"c780_v{new_id}.png"
            doc["chips"].append((new_id, name))
            pngs[name] = raw[chips[cid]]
        slot = story_slot(original, mid, ids)
        doc["submaps"].append(slot)
        text += f"{slot['name_id']},{title}\r\n".encode()
    return text


def verify_epilogue(doc, members):
    """Compare mounted props, layers and sheets with the two original fields."""
    report = []
    files = dict(doc["chips"])
    if len(files) != len(doc["chips"]) or [s["map_id"] for s in doc["submaps"]] != list(range(20)):
        raise ValueError("Incomplete 780 story map or duplicate chip IDs")
    for mid, (file, index, *_rest, title) in SOURCES.items():
        raw = read_cpk(mb.ebc.DEFAULT_JP_PACK / file)
        native = mb.parse_map_bin(raw["map.bin"])
        original = next(s for s in native["submaps"] if s["map_id"] == index)
        slot = doc["submaps"][mid]
        chips = dict(native["chips"])
        ids = dict(zip(sorted(chip_ids(original)), sorted(chip_ids(slot)), strict=True))
        if slot != story_slot(original, mid, ids):
            raise ValueError(f"Field scenery or events changed on map {mid}")
        if any(raw[chips[cid]] != members[files[new]] for cid, new in ids.items()):
            raise ValueError(f"Field textures changed on map {mid}")
        if f"{slot['name_id']},{title}" not in members["map_text.txt"].decode().splitlines():
            raise ValueError(f"Missing field name on map {mid}")
        report.append(dict(map=mid, native=file, native_map=index, objects=len(slot["objs"]),
                           sheets=len(ids), excluded_exploration_events=original["ev_cnt"]))
    return report
