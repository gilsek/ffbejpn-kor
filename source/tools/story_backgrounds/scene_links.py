LINKS = {
    "397550603": ("397550604", 1, 7, 13, 23),
    "397650101": ("397650102", 1, 0, 31, 13),
    "397650803": ("397650804", 1, 6, 12, 12),
    "397700101": ("397700102", 1, 1, 10, 14),
    "397700603": ("397700604", 1, 0, 16, 21),
    "397700701": ("397700702", 1, 7, 14, 14),
    "397700702": ("397700703", 2, 0, 16, 24),
    "397960803": ("397960804", 1, 2, 6, 10),
    "397960804": ("397960805", 2, 0, 7, 13),
    "398100501": ("398100502", 1, 0, 9, 16),
}


def _exits(doc):
    return [(page["script"], i) for m in doc["maps"] for ev in m["events"] for page in ev["pages"]
            for i, c in enumerate(page["script"]) if c["op"] in ("end_scene", "change_scene")]


def check(stem, doc):
    if stem not in LINKS:
        return False
    _, progress, map_id, x, y = LINKS[stem]
    exits = _exits(doc)
    if len(exits) != 1 or exits[0][1] != len(exits[0][0]) - 1:
        raise ValueError(f"{stem}: expected one final exit")
    script = exits[0][0]
    last = script[-1]
    if (last["op"], *(last.get(k) for k in ("progress", "map_id", "x", "y"))) != (
            "change_scene", progress, map_id, x, y):
        raise ValueError(f"{stem}: wrong link to {LINKS[stem][0]}: {last}")
    fades = [i for i, c in enumerate(script) if c["op"] == "fade"]
    if not fades or script[fades[-1]]["mode"] != 1 or not any(c["op"] == "sync" for c in script[fades[-1]+1:-1]):
        raise ValueError(f"{stem}: exit before the fade completes")
    return True


def link(stem, doc):
    if stem in LINKS:
        exits = _exits(doc)
        if len(exits) == 1 and exits[0][0][-1]["op"] == "end_scene":
            _, progress, map_id, x, y = LINKS[stem]
            exits[0][0][-1] = dict(op="change_scene", progress=progress, map_id=map_id, x=x, y=y)
        check(stem, doc)
    return doc
