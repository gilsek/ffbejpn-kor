"""Build 711's four story slots using the surviving JP pool, cave and town.

The falls and portal are different camera positions in the same cave. Keep
their event slots independent. Exploration events belong only to the original
map. Keep all tile layers, animation data, scenery and terrain attributes.
"""
from hashlib import sha256
import json
from pathlib import Path

import map_bin_compiler as mb

# Story index -> stock submap ID and object count. Anchors in make_711_cpks.py
# use these unpadded native coordinates, not the historical screenshot atlas.
SOURCES = ((8, 279), (7, 216), (7, 216), (38, 752))


def read_cpk(file):
    pack = mb._cpk.Cpk.load_bytes(file.read_bytes(), encoding="cp932")
    return {entry.filename: pack.file_bytes(entry.toc_index) for entry in pack.files}


def chip_ids(sm):
    ids = {cid for layer in [sm["base_layer"], *sm["layers"]] if layer
           for cid, tid in layer if tid >= 0}
    ids.update(o["chip_id"] for o in sm["objs"] if o["has_img"])
    return ids - {-1, 0, 10000}  # placeholders and map_common.cpk


def story_map(stock):
    stock_by_id = {s["map_id"]: s for s in stock["submaps"]}
    submaps = []
    for mid, (native_id, expected) in enumerate(SOURCES):
        src = stock_by_id[native_id]
        if len(src["objs"]) != expected or not all(src["layers"]):
            raise ValueError(f"Missing native scenery in map {native_id}")
        submaps.append(dict(src, map_id=mid, name_id=120002 + 2*mid, ev_cnt=0, ev_raw=b""))
    used = set().union(*(chip_ids(s) for s in submaps))
    if not used <= dict(stock["chips"]).keys():
        raise ValueError("Unresolved native tile sheet")
    # Keep original chip IDs. Cache keys must be unique across 18 episodes.
    chips = [(cid, f"c711_mc_{i:03d}.png") for i, cid in enumerate(sorted(used), 1)]
    return dict(stock, start_map=0, start_x=37, start_y=25, start_dir=2,
                chips=chips, submaps=submaps)


def build_native_711(target: Path, native: Path, report_path: Path):
    if target.resolve() == native.resolve() or target.name != "29711900.cpk":
        raise ValueError("Expected the story-only 711 destination")
    source = read_cpk(native)
    stock = mb.parse_map_bin(source["map.bin"])
    if mb.compile_map_bin(stock) != source["map.bin"]:
        raise ValueError("Cannot round-trip stock map")
    doc = story_map(stock)
    originals = dict(stock["chips"])
    pngs = {name: source[originals[cid]] for cid, name in doc["chips"]}
    tmp = target.with_suffix(".staged.cpk")
    template = mb._find_map_template_cpk(len(pngs) + 3, native.parent)
    mb.pack_map_cpk(tmp, mb.compile_map_bin(doc), pngs, template_cpk=template)
    files = read_cpk(tmp)
    if mb.parse_map_bin(files["map.bin"]) != doc or any(files[name] != pngs[name] for name in pngs):
        raise ValueError("Tile or object data changed during packing")
    tmp.replace(target)
    by_id = {s["map_id"]: s for s in stock["submaps"]}
    rows = [dict(map=mid, native_map=sid, objects=count, layers=4, offset=[0, 0],
                 attributes=[len(by_id[sid]["attr1"]), len(by_id[sid]["attr2"])],
                 excluded_exploration_events=by_id[sid]["ev_cnt"])
            for mid, (sid, count) in enumerate(SOURCES)]
    report = dict(native=native.name, source_sha256=sha256(native.read_bytes()).hexdigest(),
                  compiled=sha256(target.read_bytes()).hexdigest(), path=target.name,
                  native_sheets=len(pngs), template_cpk=template.name, maps=rows)
    report_path.write_text(json.dumps(report, indent=2) + "\n", "utf-8")
    print(f"{target.name}: all four stock views verified, {len(pngs)} original sheets")
    return report
