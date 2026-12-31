"""Foreground bars and the two-state cell door in the 775 cutscenes.

The captured map already contains a closed door. Use the original game's
transparent bars in front of the prisoner, then expose the matching cell
floor underneath the exiting actors. No repainting or new sprite sheets.
"""
import hashlib

from story_backgrounds.linked_775 import capture_map
from story_backgrounds.native_711 import read_cpk

BARS = "bars_775.png"
FLOOR = "floor_775.png"
BARS_SHA = "02039b933592e7da35fa51e3102ff1371934ee26670bd7f5e366d4a20425ba3e"
FLOOR_SHA = "2540c47e80522267d571d53a28bb1aa706f85a3594f7890c8900251dd311a018"


def sheets(jp, location=None):
    bars = read_cpk(jp / "111020200.cpk")["mapchip_0009_001.png"]
    if hashlib.sha256(bars).hexdigest() != BARS_SHA:
        raise ValueError("Unexpected 775 prison grille source")
    result = {BARS: bars}
    if location is not None:
        floor = read_cpk(capture_map(location))["mapchip_7750_003.png"]
        if hashlib.sha256(floor).hexdigest() != FLOOR_SHA:
            raise ValueError("Unexpected 775 cell floor source")
        result[FLOOR] = floor
    return result


def _panel(name, eid, image, x, y, u, v, height=174, *, layer=2):
    return dict(name=name, event_id=eid, image_id=image, pos=(x, y), size=(58, height),
                image_x=u, image_y=v, scale=100, layer=layer,
                dir="down", visible=layer != 1)


def right_cell(*, revision=10):
    if revision < 10:
        y, height = (511, 174) if revision < 9 else (516, 58)
        return [_panel("right_bars_1", 200003, 30005, 1146, y, 754, 0, height, layer=3),
                _panel("right_bars_2", 200004, 30005, 1204, y, 754, 0, height, layer=3)]
    # The filmed vertical bars jump sideways below Ulrica's feet. Keep a
    # continuous grille above her and cover the baked bars with the cell floor.
    bars = [_panel("right_bars_1", 200003, 30005, 1148, 513, 754, 0, layer=3),
            _panel("right_bars_2", 200004, 30005, 1206, 513, 754, 0, layer=3),
            _panel("right_bars_3", 200008, 30005, 1090, 513, 754, 0, layer=3)]
    floor = [dict(_panel(f"cell_floor_{i}", 200009+i, 30006, 1090, y, 232, 928, 58, layer=1),
                  size=(174, 58), visible=True) for i, y in enumerate((520, 574, 624))]
    return bars + floor


def closed_cell():
    # 7750407 uses the same left cell as 7750601, one bay farther west.
    # Leave the baked door closed and put only the bars in front of Heltich.
    return [_panel(f"fixed_bars_{i}", 200003+i, 30001, x, 530, 754, 19, 131, layer=3)
            for i, x in enumerate((347, 405, 463))]


def left_cell(*, legacy=False):
    # The raised door leaves a 58x116 opening at (637,569). The source tiles
    # at (290,928) and (348,928) are unobstructed floor from this very cell.
    # On the actor layer the frame sorts by depth as Heltich walks through.
    # Keep the captured horizontal rails, including the half in the left wall.
    # Heltich is wholly inside y=530..661 until he reaches the doorway.
    top = 0 if legacy else 19
    height = 174 if legacy else 131
    return [_panel("bars_1", 200003, 30001, 463, 511+top, 754, top, height),
            _panel("bars_2", 200004, 30001, 521, 511+top, 754, top, height),
            _panel("jamb_l", 200005, 30001, 579, 511+top, 870, top, 174-top),
            _panel("lintel", 200006, 30001, 637, 511+top, 696, 116+top, 58-top),
            _panel("jamb_r", 200007, 30001, 695, 511+top, 928, top, 174-top),
            _panel("opening_top", 200008, 30002, 637, 569, 290, 928, 58, layer=1),
            _panel("opening_bottom", 200009, 30002, 637, 627, 348, 928, 58, layer=1),
            _panel("closed_door", 200010, 30001, 637, 569, 638, 174, 116)]
