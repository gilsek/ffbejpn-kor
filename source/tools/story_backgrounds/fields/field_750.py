"""Area 750 camera travel and foreground from the two local 60 Hz recordings."""
from pathlib import Path

import cv2
import numpy as np


TARGETS = {"29750100.cpk:12"}


# Offsets in the two caverns are measured in the 404 px JP crop.
JP_FRAMES = {
    "750_fall_left": 98580,    # 1643.0
    "750_fall_pan": 101538,    # 1692.3, clear ground to the right of Charie
    "750_fall_floor": 102306,  # 1705.1, before Ryunan crosses the near fall
    "750_fall_right": 102450,  # 1707.5, after Ryunan leaves the upper path
    "750_empty": 183540,  # 3059.0, after the last sparkle, before fade
    "750_vines": 182652,  # 3044.2, below Ryunan
    "750_grass": 181842,  # 3030.7, below the four actors
    "750_tree": 182058,   # 3034.3, before they reach the crown
    "750_exit": 182268,   # 3037.8, farthest point of the south pan
}


def waterfall_cave(frames: dict[str, np.ndarray]) -> np.ndarray:
    """Use the two fixed views of 397500501, registered to the moving falls."""
    left = frames["750_fall_left"]
    right = frames["750_fall_right"].copy()
    if any(frames[k].shape != (720, 404, 3) for k in JP_FRAMES if k.startswith("750_fall_")):
        raise ValueError("Unexpected 750 waterfall frame dimensions")
    # Charie's ledge was empty 54 pixels farther right during the pan.
    right[245:345, 244:297] = frames["750_fall_pan"][245:345, 298:351]
    right[370:] = frames["750_fall_floor"][370:]
    # The pan crosses 146 px horizontally and 37 px vertically. Discard
    # video borders and the panel over the bottom left pool. Only the right
    # view is ever shown without a dialogue panel.
    out = cv2.copyMakeBorder(right[15:707, 2:-2], 52, 13, 148, 2, cv2.BORDER_REFLECT)
    out[:52, :400] = left[:52, :400]
    out[:445, :160] = left[:445, :160]
    out[445:, :160] = cv2.copyMakeBorder(left[365:445, :160], 0, 312, 0, 0, cv2.BORDER_REFLECT)[80:]
    out[:15] = out[15:30][::-1]
    out[:, :3] = out[:, 3:6][:, ::-1]
    return out


def cavern(frames: dict[str, np.ndarray]) -> np.ndarray:
    # Successive vertical offsets in the footage are exactly 0, 204, 273,
    # and 257 pixels. Stitch before rescaling so the trunk remains continuous.
    strips = (
        frames["750_empty"][25:422],
        frames["750_vines"][422:670],
        frames["750_grass"][466:690],
        frames["750_tree"][417:648],
        frames["750_exit"][391:718],
    )
    pixels = np.vstack(strips)
    if pixels.shape != (1427, 404, 3):
        raise ValueError("Unexpected 750 cavern frame dimensions")
    # Preserve the original world origin. The first 25 rows contain the clock.
    return cv2.copyMakeBorder(pixels[:, 2:-2], 64, 0, 2, 2, cv2.BORDER_REFLECT)


def forest_trail(world: np.ndarray, video: Path) -> np.ndarray:
    """Extend slot 1 below the JP cut, using unobstructed EN ground."""
    if world.shape[1:] != (640, 3) or len(world) < 1508:
        raise ValueError("Unexpected 750 forest registration")
    # (frame, world top, join Y, cross-fade radius, inverse opening fade).
    # The first two strips are below the party. The last three expose the
    # lower cliff only during the fade-in, with different recorded brightness.
    strips = (
        (36558, 730, 1645, 36, 1.0),   # 609.3
        (33774, 1185, 1854, 5, 1.0),   # 562.9
        (33684, 1381, 2170, 32, 1.0),  # 561.4
        (33654, 1448, 2468, 26, 1.24), # 560.9
        (33624, 1510, 2560, 13, 2.20), # 560.4
        (33612, 1537, 2630, 9, 3.40),  # 560.2
    )
    out = world.copy()
    # The top of the adjacent scene is exposed as Duke follows the shadow.
    out[:32] = out[32:64][::-1]
    out[:, :6] = out[:, 6:12][:, ::-1]
    out[:, -6:] = out[:, -12:-6][:, ::-1]
    cap = cv2.VideoCapture(str(video))
    try:
        if not cap.isOpened() or abs(cap.get(cv2.CAP_PROP_FPS) - 60) > 0.01:
            raise ValueError(f"Expected the 750 EN recording at 60 fps: {video}")
        for frame, top, join, radius, gain in strips:
            cap.set(cv2.CAP_PROP_POS_FRAMES, frame)
            ok, image = cap.read()
            if not ok or image.shape != (1080, 620, 3):
                raise ValueError(f"Missing 750 EN forest frame {frame}")
            ground = cv2.resize(image[:, 8:615], (640, 1139), interpolation=cv2.INTER_LANCZOS4)
            ground[:, :5] = ground[:, 5:10][:, ::-1]
            ground[:, -5:] = ground[:, -10:-5][:, ::-1]
            if gain != 1:
                ground = cv2.convertScaleAbs(ground, alpha=gain)
            old, new = join - 232, join - top
            ramp = np.linspace(0, 1, 2 * radius, dtype=np.float32)[:, None, None]
            overlap = (1 - ramp) * out[old-radius:old+radius] + ramp * ground[new-radius:new+radius]
            out = np.vstack((out[:old-radius], np.rint(overlap).astype(np.uint8), ground[new+radius:-4]))
    finally:
        cap.release()
    # One faint horizontal line from the EN player at world y=1771.
    y = 1771 - 232
    out[y] = cv2.addWeighted(out[y-2], 0.5, out[y+2], 0.5, 0)
    return cv2.copyMakeBorder(out, 0, 64, 0, 0, cv2.BORDER_REFLECT)


def make_canvas(mid: int, world: np.ndarray, pad: int) -> tuple[np.ndarray, tuple[int, int]]:
    """Keep the video registration while replacing captured player borders."""
    h, w = world.shape[:2]
    # The left fall starts west of the normal origin. Preserve both the
    # event coordinates and flow_750's independently registered objects.
    x, y = (165, 239) if mid == 6 else (pad, pad)
    rgb = cv2.cvtColor(world, cv2.COLOR_BGR2RGB)
    if mid not in (1, 6, 12):
        # The moving medians retain a grey player bar. Three stationary
        # views also have a horizontal seam below the old status bar fill.
        top = 44 if mid in (9, 10, 11) else 28
        rgb[:top] = rgb[top:2*top][::-1]
        if mid in (0, 2, 3):
            rgb[-24:] = rgb[-48:-24][::-1]
        rgb[:, :6] = rgb[:, 6:12][:, ::-1]
        rgb[:, -6:] = rgb[:, -12:-6][:, ::-1]
    canvas = np.zeros((y+h+pad, x+w+pad, 4), np.uint8)
    canvas[:, :, 3] = 255
    # Camera rounding at the north/west edges can expose up to three pixels.
    canvas[y-4:y+h+4, x-4:x+w+4, :3] = cv2.copyMakeBorder(rgb, 4, 4, 4, 4, cv2.BORDER_REFLECT)
    return canvas, (x, y)


def build(key: str, base: np.ndarray, put) -> None:
    """Place only the purple crown above the party. Keep the trunk behind it."""
    if key not in TARGETS:
        raise ValueError(f"Unexpected 750 field {key}")
    # Crop a 6 by 5 tile rectangle. The alpha mask follows the actual leaves,
    # not the enclosing rectangle, so the march remains visible on the path.
    x, y = 464, 1624
    crown = base[y:y+290, x:x+348].copy()
    if crown.shape != (290, 348, 4):
        raise ValueError("Incomplete 750 tree")
    edge = np.array([
        (34, 179), (34, 163), (49, 158), (55, 143), (77, 132), (75, 119),
        (87, 103), (106, 93), (130, 81), (137, 67), (163, 66), (181, 61),
        (201, 63), (223, 73), (230, 89), (250, 91), (277, 111), (285, 126),
        (297, 128), (300, 159), (312, 164), (318, 190), (307, 218),
        (302, 242), (300, 261), (275, 273), (230, 279), (205, 281),
        (188, 267), (144, 271), (123, 277), (87, 276), (78, 258),
        (48, 250), (37, 222), (33, 207), (40, 194),
    ], np.int32)
    mask = np.zeros((290, 348), np.uint8)
    cv2.fillPoly(mask, [edge], 255)
    crown[mask == 0] = 0
    for dy in range(0, 290, 58):
        for dx in range(0, 348, 58):
            cell = crown[dy:dy+58, dx:dx+58]
            if cell[:, :, 3].any():
                put(x+dx, y+dy, [cell], 3)
