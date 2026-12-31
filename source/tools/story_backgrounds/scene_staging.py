from copy import deepcopy
import json
from pathlib import Path

TABLE = Path(__file__).with_name("scene_staging.json")
FIELDS = TABLE.with_name("fields")


def _unique(pairs):
    obj = {}
    for name, value in pairs:
        if name in obj:
            raise ValueError(f"Duplicate scene {name}")
        obj[name] = value
    return obj


def collect(table=TABLE, fields=FIELDS):
    """Append episode edits as a separate pass on the already staged directors."""
    out = json.loads(table.read_bytes(), object_pairs_hook=_unique) if table.is_file() else {}
    for path in sorted(fields.glob("stage_*.json")):
        area = path.stem.removeprefix("stage_")
        if not (area.isdecimal() and len(area) == 3):
            raise ValueError(f"Invalid episode {path.name}")
        prefix = "39" + ("810" if area == "801" else area)
        patch = json.loads(path.read_bytes(), object_pairs_hook=_unique)
        for sid, rows in patch.items():
            if not (sid.startswith(prefix) and sid.isdecimal() and len(sid) == 9 and isinstance(rows, list) and rows):
                raise ValueError(f"Wrong scene {sid} in {path.name}")
            current = out.setdefault(sid, [])
            if current:
                current.append(["pass"])
            current.extend(rows)
    return out


STAGING = collect()


def directors(doc):
    return [(m["map_id"], ev["event_id"], page["script"]) for m in doc["maps"]
            for ev in m["events"] for page in ev["pages"] if page["script"]]


def _actor(command, eid):
    return command.get("actor") == dict(type=1, id=eid)


def _script(doc, slot, runner):
    found = [s for m, e, s in directors(doc) if (m, e) == (slot, runner)]
    if len(found) != 1:
        raise ValueError(f"Missing director {slot}/{runner}")
    return found[0]


def _relocate(command, before, after):
    if [command["x"], command["y"]] != before:
        raise ValueError(f"Staging expects {before}, found {command}")
    command["x"], command["y"] = after


def _place(doc, slot, runner, eid, index, before, after):
    moves = [c for c in _script(doc, slot, runner) if c["op"] == "actor_move" and _actor(c, eid)]
    _relocate(moves[index], before, after)
    if index and [moves[index-1]["x"], moves[index-1]["y"]] == after:
        moves[index].update(speed=0, animate=0)


def _x_first(doc, slot, runner, eid, index, destination):
    """Turn into the open lane before the vertical leg (default is vertical first)."""
    moves = [c for c in _script(doc, slot, runner) if c["op"] == "actor_move" and _actor(c, eid)]
    move = moves[index]
    if ([move["x"], move["y"]] != destination or not move["speed"]
            or move["relative"] or move["axis_order"]):
        raise ValueError(f"Unexpected turn for {slot}/{eid} at {index}")
    move["axis_order"] = 1


def _camera(doc, slot, runner, index, before, after):
    _relocate([c for c in _script(doc, slot, runner) if c["op"] == "camera"][index], before, after)


def _before_line(doc, slot, tid, commands):
    spots = [(s, i) for m, _, s in directors(doc) if m == slot for i, c in enumerate(s)
             if c["op"] == "dialogue" and c["text_id"] == tid]
    if len(spots) != 1:
        raise ValueError(f"Missing line {slot}/{tid}")
    script, i = spots[0]
    script[i:i] = commands + [dict(op="sync")]


def _walk(doc, slot, tid, eid, target, speed):
    _before_line(doc, slot, tid, [dict(op="actor_move", actor=dict(type=1, id=eid), axis_order=0, relative=0,
                 x=target[0], y=target[1], speed=speed, animate=1, face_dir=1, reverse_anim=0)])


def _face(doc, slot, tid, faces):
    _before_line(doc, slot, tid, [dict(op="actor_dir", actor=dict(type=1, id=eid), dir=d) for eid, d in faces])


def _show(doc, slot, tid, states):
    _before_line(doc, slot, tid, [dict(op="actor_visible", actor=dict(type=1, id=eid), visible=v) for eid, v in states])


def _pan(doc, slot, tid, target, speed):
    _before_line(doc, slot, tid, [dict(op="camera", mode=0, x=target[0], y=target[1], param=0, speed=speed)])


def _event(doc, slot, eid):
    found = [ev for m in doc["maps"] if m["map_id"] == slot for ev in m["events"] if ev["event_id"] == eid]
    if len(found) != 1:
        raise ValueError(f"Missing actor {slot}/{eid}")
    return found[0]


def _wear(event, npc, size, pattern=4, frame=20):
    for page in event["pages"]:
        page.pop("image_id", None)
        page.update(npc_id=npc, image_x=0, image_y=0, anime_pattern=pattern, anime_frame=frame)
    event.update(event_type=1, width=size, height=size)


def _cast(doc, slot, eid, npc, size=58, *anime):
    _wear(_event(doc, slot, eid), npc, size, *anime)


def _add(doc, slot, runner, source, eid, start, npc=None, direction=None, size=58):
    events = next(m["events"] for m in doc["maps"] if m["map_id"] == slot)
    if any(ev["event_id"] == eid for ev in events):
        raise ValueError(f"Actor {slot}/{eid} already exists")
    event = deepcopy(_event(doc, slot, source))
    event["event_id"] = eid
    if npc:
        _wear(event, npc, size)
    events.append(event)
    script = _script(doc, slot, runner)
    first = next(c for c in script if c["op"] == "actor_move" and _actor(c, source))
    shift = start[0]-first["x"], start[1]-first["y"]
    event.update(disp_x=start[0], disp_y=start[1])
    result, moved, shown = [], False, False
    for command in script:
        result.append(command)
        if not _actor(command, source) or command["op"] not in ("actor_move", "actor_dir", "actor_visible"):
            continue
        copy = deepcopy(command)
        copy["actor"]["id"] = eid
        if copy["op"] == "actor_move":
            if direction is not None and moved:
                continue
            if not copy["relative"]:
                copy["x"] += shift[0]
                copy["y"] += shift[1]
            moved = True
        elif direction is not None and copy["op"] == "actor_dir":
            copy["dir"] = direction
        elif direction is not None:
            if shown:
                continue
            shown = True
        result.append(copy)
    script[:] = result


def _keep(doc, slot, runner, eid, op, keep, total):
    script = _script(doc, slot, runner)
    found = [i for i, c in enumerate(script) if c["op"] == op and _actor(c, eid)]
    if len(found) != total:
        raise ValueError(f"Staging expects {total} {op}, found {len(found)} for {slot}/{eid}")
    for i in reversed(found[keep:]):
        del script[i]


def _stop(doc, slot, runner, eid, keep, total):
    _keep(doc, slot, runner, eid, "actor_move", keep, total)


def _seen(doc, slot, runner, eid, first, total):
    _keep(doc, slot, runner, eid, "actor_visible", 1, total)
    next(c for c in _script(doc, slot, runner) if c["op"] == "actor_visible" and _actor(c, eid))["visible"] = first


def _fixed(doc, slot, runner, eid):
    script = _script(doc, slot, runner)
    script[:] = [c for c in script if not (c["op"] == "actor_dir" and _actor(c, eid))]
    for c in script:
        if c["op"] == "actor_move" and _actor(c, eid):
            c["face_dir"] = 0


def _stride(doc, slot, runner, eid, index):
    [c for c in _script(doc, slot, runner) if c["op"] == "actor_move" and _actor(c, eid)][index].update(
        animate=1, face_dir=1)


def _ride(doc, slot, runner, pose, index, eid, npc, size, direction):
    script = _script(doc, slot, runner)
    moves = [i for i, c in enumerate(script) if c["op"] == "actor_move" and _actor(c, pose)]
    at, before = moves[index], script[moves[index-1]]
    end = next(i for i in range(at, len(script)) if script[i]["op"] == "sync")
    event = deepcopy(_event(doc, slot, pose))
    event.update(event_id=eid, disp_x=before["x"], disp_y=before["y"])
    _wear(event, npc, size)
    next(m["events"] for m in doc["maps"] if m["map_id"] == slot).append(event)
    rider, figure = dict(type=1, id=eid), dict(type=1, id=pose)
    walk = dict(script[at], actor=rider, animate=1, face_dir=1)
    script[end+1:end+1] = [dict(op="actor_move", actor=figure, axis_order=0, relative=0, x=walk["x"], y=walk["y"],
                                speed=0, animate=0, face_dir=0, reverse_anim=0),
                           dict(op="actor_visible", actor=rider, visible=0),
                           dict(op="actor_visible", actor=figure, visible=1), dict(op="sync")]
    script[at] = walk
    shown = max(i for i, c in enumerate(script[:at]) if c["op"] == "actor_visible" and _actor(c, pose))
    script[shown:shown+1] = [dict(walk, x=before["x"], y=before["y"], speed=0, animate=0, face_dir=0),
                             dict(op="actor_dir", actor=rider, dir=direction), dict(script[shown], actor=rider)]


def _lead(doc, slot, runner, tid, eid, moves):
    script = _script(doc, slot, runner)
    line = next(i for i, c in enumerate(script) if c["op"] == "dialogue" and c["text_id"] == tid)
    found = [i for i, c in enumerate(script) if i > line and c["op"] == "actor_move" and _actor(c, eid)]
    start, end = line + 2, found[moves-1] + 1
    if script[line+1]["op"] != "sync" or any(c["op"] == "dialogue" for c in script[start:end]):
        raise ValueError(f"No opening move after {slot}/{tid}")
    script[line:end] = script[start:end] + script[line:start]


EDITS = dict(cast=_cast, add=_add, stop=_stop, seen=_seen, fixed=_fixed, stride=_stride, ride=_ride,
             place=_place, x_first=_x_first, camera=_camera, pan=_pan, walk=_walk, face=_face, show=_show, lead=_lead)


def apply(stem, doc):
    passes = [[]]
    for row in STAGING.get(stem, []):
        if row[0] == "pass":
            passes.append([])
        elif row[0] not in EDITS:
            raise ValueError(f"Unknown scene edit {stem}: {row[0]}")
        else:
            passes[-1].append(row)
    for rows in passes:
        for kind in EDITS:
            for row in rows:
                if row[0] == kind:
                    EDITS[kind](doc, *row[1:])
    return doc
