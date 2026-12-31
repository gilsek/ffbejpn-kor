#!/usr/bin/env python3
"""Compile Area 750 Stages 9–10 from the full EN recording and the surviving ruins map."""
from __future__ import annotations

import argparse
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import make_750_part1_cpks as p1
import make_750_part2_cpks as p2

RUINS = p1.JP_PACK / "550210100.cpk"
CAST = {"duke": p1.NPC_DUKE, "mystea": p1.NPC_MYSTEA, "olif": p1.NPC_OLIF, "charie": p1.NPC_CHARIE}
POSES = {
    "duke": (p2.DUKE_POSE_PNG, "npc100008401.png"),
    "mystea": (p2.MYST_POSE_PNG, "npc100008501.png"),
    "olif": (p2.OLIF_POSE_PNG, "npc100008601.png"),
    "charie": (p2.CHAR_POSE_PNG, "npc100008702.png"),
}


def _scene(scene, submaps, camera, bgm, positions, combat=None, *, ready_positions=None):
    """The recording uses the same four weapon/chant poses as Stages 6 and 8."""
    if scene["map_cpk"] != RUINS.name or set(positions) != set(CAST):
        raise ValueError("Unexpected scene map or cast")
    spec = {
        "submaps": submaps,
        "map_id": scene["submap"],
        "start_tile": tuple(v // 58 for v in camera),
        "camera": {"pos": camera},
        "bgm": bgm,
        "fade_in": {"rgb": (0, 0, 0), "speed": 5, "layer": 3, "hold": 10},
        "fade_out": {"rgb": (0, 0, 0), "speed": 3, "layer": 3, "hold": 24},
        "letterbox": True,
        "tellers": p1._tellers(scene),
        "actors": [],
        "extra_resources": [],
        "extra_files": {},
    }
    source = p1.vst._load_plain_cpk_files(p1.JP_PACK / "402110301.cpk") if combat else {}
    for i, (name, npc) in enumerate(CAST.items(), 1):
        x, y, facing = positions[name]
        spec["actors"].append(p1._npc(name, 200000 + i, npc, (x, y), facing, visible=combat != "start"))
        if not combat:
            continue
        filename, original = POSES[name]
        spec["extra_resources"].append({"id": 30000 + i, "name": filename})
        spec["extra_files"][filename] = source[original]
        # Duke's spear cell is twice as tall. Its feet have a different anchor.
        if ready_positions:
            x, y = ready_positions[name]
        if name == "duke":
            y -= 87
        spec["actors"].append(p2._obj(
            name + "_ready", 200004 + i, 30000 + i, (x, y),
            size=(58, 116 if name == "duke" else 58),
            image_x=58 if name == "duke" and facing == "up" else 0,
            image_y=58 if name == "charie" else 0, visible=combat == "start",
        ))
    return spec


def _stance(names, ready):
    steps = []
    for name in names:
        before, after = name, name + "_ready"
        if not ready:
            before, after = after, before
        steps.extend(({"hide": before, "sync": False}, {"show": after, "sync": False}))
    return steps


def _line(scene):
    dm = p1._dmap(scene)
    return lambda number: p1._say(dm, str(210000 + number))


def _face(name, direction):
    return {"dir": name, "facing": direction}


def _walk(name, x, y, speed, *, sync=True, turn=True):
    return {"move": name, "to_pos": (x, y), "speed": speed, "sync": sync, "face_dir": turn}


def _silence(name):
    return {"emote": name, "kind": "silence", "frames": 112}


def monster_eradication(scene, submaps):
    # 6114.2–6151.2. The party enters from below and readies weapons after the last line.
    landing = {"duke": (464, 580), "mystea": (377, 754), "olif": (348, 638), "charie": (493, 725)}
    spec = _scene(scene, submaps, (464, 776), "la303_dungeon_cave1.acb",
                  {n: (x, y + 377, "up") for n, (x, y) in landing.items()}, "end",
                  ready_positions={**landing, "charie": (493, 696)})
    say = _line(scene)
    spec["steps"] = [
        {"parallel": [_walk(n, x, y, 20) for n, (x, y) in landing.items()]},
        {"wait": 32}, _face("duke", "down"), _face("olif", "down"), _face("mystea", "right"),
        say(1), say(2), _face("mystea", "up"), say(3), say(4),
        _walk("charie", 493, 696, 10), say(5),
        _face("duke", "up"), say(6), _face("olif", "up"), say(7),
        *_stance(CAST, True), {"wait": 72},
    ]
    return spec


def another_threat(scene, submaps):
    # 7207.6–7256.4. Olif stays behind while the others move left to inspect the ruins.
    spec = _scene(scene, submaps, (986, 834), "la306_dungeon_sewer1.acb", {
        "duke": (870, 638, "down"), "mystea": (986, 580, "left"),
        "olif": (1102, 638, "right"), "charie": (957, 696, "down"),
    })
    say = _line(scene)
    spec["steps"] = [
        _face("duke", "left"), _face("mystea", "right"), _face("olif", "up"), _face("charie", "up"),
        {"wait": 44}, _face("duke", "right"), _face("mystea", "up"),
        _face("olif", "left"), _face("charie", "left"),
        {"wait": 35}, _face("duke", "left"), _face("mystea", "left"), {"wait": 38},
        {"emote": "olif", "kind": "silence", "frames": 110, "sync": False},
        {"parallel": [_walk("duke", 754, 638, 10), _walk("mystea", 870, 580, 10),
                      _walk("charie", 841, 696, 10)]},
        _face("duke", "right"), _face("mystea", "right"), _face("charie", "right"),
        say(1), say(2), say(3), say(4),
        _face("mystea", "left"), _face("charie", "left"), say(5), say(6),
        _face("charie", "right"), _face("mystea", "right"), say(7),
        _walk("olif", 986, 638, 10), say(8),
        _face("mystea", "left"), _face("charie", "left"), say(9),
        _face("duke", "left"), {"wait": 24},
        _walk("duke", 580, 638, 20, sync=False), _walk("mystea", 696, 580, 20, sync=False),
        _walk("charie", 667, 696, 20, sync=False), _walk("olif", 812, 638, 20, sync=False),
        {"wait": 44},
    ]
    return spec


def legacy_of_the_great_war(scene, submaps):
    # 7380.6–7431.3. The monster is still visible after the vertical strike.
    spec = _scene(scene, submaps, (609, 1733), "la102_event_gathering.acb", {
        "duke": (551, 1537, "down"), "mystea": (464, 1624, "up"),
        "olif": (615, 1688, "up"), "charie": (522, 1751, "up"),
    }, "start")
    spec["actors"].append(p1._npc("monster", 200009, 900101100, (557, 1394), "down", anime_setting=1))
    say = _line(scene)
    spec["steps"] = [
        p2._bmb("75001", 7501, "atk_slash6_vertical_purple.bmb", 609, 1450),
        {"wait": 116}, {"hide": "monster"}, {"wait": 46}, *_stance(CAST, False),
        {"wait": 64}, _silence("duke"), say(1),
        _walk("olif", 615, 1630, 20), say(2), say(3),
        _face("mystea", "right"), say(4), _face("olif", "left"), say(5),
        # Duke asks for an explanation as he steps forward, before Olif pauses.
        {"bgm_fadeout": 80}, _walk("duke", 551, 1566, 10, sync=False), say(6), {"sync": True},
        _silence("olif"), {"bgm": "la104_event_wrongness.acb", "fade": 0}, say(7),
        _walk("charie", 522, 1711, 20), say(8), _face("olif", "down"), say(9),
        _face("mystea", "up"), say(10), say(11), _face("olif", "up"), say(12), say(13),
        _walk("charie", 522, 1682, 10), say(14), _face("mystea", "right"), say(15),
        _face("olif", "left"), say(16), say(17), {"wait": 26},
    ]
    return spec


def protecting_the_village(scene, submaps):
    # 8831.6–8902.1. Duke steps backwards without turning, then faces the party.
    spec = _scene(scene, submaps, (492, 614), "la308_dungeon_way1.acb", {
        "duke": (435, 435, "up"), "mystea": (348, 522, "up"),
        "olif": (522, 580, "up"), "charie": (435, 609, "up"),
    }, "start")
    say = _line(scene)
    spec["steps"] = [
        {"wait": 130}, *_stance(["duke"], False), _walk("duke", 435, 464, 7, turn=False),
        say(1), *_stance(["mystea"], False), say(2),
        *_stance(["olif", "charie"], False), say(3), _walk("charie", 435, 551, 14),
        _face("charie", "right"), {"wait": 22}, _face("charie", "left"), say(4),
        _face("mystea", "right"), say(5), _face("duke", "down"), _face("charie", "up"), say(6),
        _walk("olif", 522, 551, 10), say(7), say(8), say(9), say(10),
        _face("mystea", "up"), say(11),
        {"emote": "charie", "kind": "note", "frames": 80, "sync": False}, say(12),
        _walk("olif", 522, 464, 8, sync=False), say(13), {"sync": True},
        _face("olif", "left"), {"wait": 24}, _face("olif", "down"), say(14),
        _face("duke", "right"), say(15), _face("olif", "left"),
        {"emote": "olif", "kind": "sweat", "frames": 73}, say(16),
        _face("mystea", "right"), say(17), _face("duke", "down"), _face("olif", "down"),
        say(18), say(19), {"wait": 38},
    ]
    return spec


BUILDERS = {
    "397500901": (monster_eradication, 0, 7),
    "397500902": (another_threat, 7, 9),
    "397501001": (legacy_of_the_great_war, 1, 17),
    "397501002": (protecting_the_village, 3, 19),
}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out-dir", type=Path, default=p1.OUT_DIR)
    args = parser.parse_args()
    args.out_dir.mkdir(parents=True, exist_ok=True)
    scenes = p1.load_en_supplement()
    submaps = p1.ebc.load_submaps_from_map_cpk(RUINS)
    for key, (builder, slot, count) in BUILDERS.items():
        spec = builder(scenes[key], submaps)
        files = list(spec["extra_files"])
        template = p2.TEMPLATE_7FILE if files else p1.TEMPLATE_3FILE
        path = p1.ebc.build_scene_cpk(key, spec, args.out_dir / f"{key}.cpk", template_cpk=template)
        report = p1.verify_cpk_roundtrip(path, key, files, submaps, [slot])
        if report["text_rows"] != count:
            raise RuntimeError(f"{key} dialogue mismatch {report['text_rows']} != {count}")
        print(f"PASS {key} {count} lines, submap {slot}, {report['transition_flags']} transition issues")


if __name__ == "__main__":
    main()
