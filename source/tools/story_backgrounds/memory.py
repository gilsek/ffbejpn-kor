"""Manage the lifetime of the native 719 flashback effect in rebuilt scenes."""
from typing import Any


def memory_effect(script: list[dict[str, Any]]) -> None:
    """Use the neighbouring 719 effect for video-confirmed memory shots.

    A recording establishes the shots, not original command timestamps.
    Start behind the opening fade and stop after the closing fade, before the
    next map takes over. A screen transition by itself is not a memory cue.
    """
    fades = [i for i, c in enumerate(script) if c["op"] == "fade"]
    moves = [i for i, c in enumerate(script) if c["op"] == "move_map"]
    if (len(fades) < 2 or len(moves) != 1 or moves[0] <= fades[-1]
            or script[fades[0]]["mode"] != 0 or script[fades[-1]]["mode"] != 1):
        raise ValueError("A memory chunk requires an opening fade, a closing fade and a map change")
    script.insert(moves[0], {"op": "stop_ssbp", "effect_id": 1222})
    script.insert(fades[0], {
        "op": "play_ssbp", "effect_id": 1222, "ssbp_file": "map_effect.ssbp",
        "project": "map_effect", "anim": "memories_shadow/anime",
        "x": 320, "y": 568, "layer": 7, "loop": 1, "flag": 2,
    })
