"""제국의 그늘. Add field objects to the integrated maps, leaving the castle intact."""
from functools import lru_cache
from hashlib import sha256
from pathlib import Path

import cv2 as cv
import numpy as np

from story_backgrounds.field_layers import foreground, native_frames, require


# World bounds, phase origin in the repeating 232px tile and ticks per phase.
# The caldera and the bridge have different tempos in the recording.
_LAVA = {
    "29717100.cpk:0": [(232, 580, 937, 795, 115, 97, 15),
                       (232, 1080, 938, 1347, 115, 97, 15)],
    "29717100.cpk:2": [(665, 831, 753, 1209, 115, 98, 15)],
    "29717100.cpk:3": [(660, 870, 872, 1321, 184, 145, 15)],
    "29717100.cpk:4": [(232, 820, 872, 1321, 89, 125, 15)],
    "29717100.cpk:5": [(232, 232, 872, 845, 3, 212, 12),
                       (232, 960, 872, 1612, 0, 68, 12)],
    "29717400.cpk:1": [(232, 867, 292, 1321, 176, 230, 24),
                       (812, 867, 872, 1321, 19, 230, 24)],
    "29717400.cpk:2": [(291, 555, 844, 651, 60, 184, 24),
                       (232, 1030, 300, 1321, 60, 184, 24)],
}
_CHAMBERS = {"29717400.cpk:0", "29717500.cpk:1"}
_LAB = "29717200.cpk:0"
_BAR = "29717100.cpk:1"
_STORE = "29717500.cpk:0"
TARGETS = {*_LAVA, *_CHAMBERS, _LAB, _BAR, _STORE}


def _river(key, ground, put):
    tiles = native_frames(
        "111030100.cpk", "mapchip_0014_501.png",
        "5c7240ae382430a80264b904b4f4ad4384bf72afa650f47cb2a68fcf6970c27b",
        [0, 580, 232, 232, 1, 4, 30],
    )
    for x, y, right, bottom, ox, oy, ticks in _LAVA[key]:
        patch = ground[y:bottom, x:right]
        # Keep the recorded shoreline, black branches and rocks. Cover only
        # the inside of the river, retaining the local atmospheric tint.
        mask = cv.inRange(patch[:, :, :3], (164, 20, 0), (255, 255, 112))
        if key == "29717100.cpk:5" and y == 232:
            mask[:365, 140:492] = 0  # furnace and island
        mask = cv.morphologyEx(mask, cv.MORPH_OPEN, np.ones((5, 5), np.uint8))
        alpha = np.minimum(cv.distanceTransform(mask, cv.DIST_L2, 3) * 41, 212)
        iy, ix = np.ogrid[y:bottom, x:right]
        phases = [t[(iy - oy) % 232, (ix - ox) % 232] for t in tiles]
        mean = np.mean(phases, axis=0, dtype=np.float32)
        for phase in phases:
            delta = phase[:, :, :3] - mean[:, :, :3]
            phase[:, :, :3] = np.clip(patch[:, :, :3] + delta, 0, 255)
            phase[:, :, 3] = alpha
            phase[alpha == 0] = 0
        put(x, y, phases, 1, ticks)


@lru_cache(maxsize=1)
def _reference():
    path = Path(__file__).resolve().parents[3] / "build/out/story_reconstruct/717/videos/jp_full_3k8lOK2mzro.mp4"
    require(sha256(path.read_bytes()).hexdigest() ==
            "02b2231fc7da7d5aa3ce689256e1aa161aa0c06e1d462b7d3589ca28e9dcb46f",
            "Expected the local 717 reference recording")
    return path


def _sequence(put, start, ticks, count, origin, boxes):
    """Sample clean windows during locked camera holds, outside text and actor lanes."""
    video = cv.VideoCapture(str(_reference()))
    ox, oy = origin
    runs = [[] for _ in boxes]
    try:
        video.set(cv.CAP_PROP_POS_FRAMES, round(start * video.get(cv.CAP_PROP_FPS)))
        for i in range(count):
            if i:
                for _ in range(ticks - 1):
                    require(video.grab(), "Incomplete 717 sequence")
            ok, raw = video.read()
            require(ok, "Missing 717 recording frame")
            frame = cv.resize(raw[:, 645:1275], (640, 1097), interpolation=cv.INTER_AREA)
            for run, (x, y, w, h) in zip(runs, boxes):
                part = frame[y-oy:y-oy+h, x-ox:x-ox+w]
                require(part.shape[:2] == (h, w), "Clipped 717 recording window")
                require(not np.any(cv.inRange(part, (60, 0, 0), (150, 45, 45))),
                        "Dialogue panel inside 717 animation")
                rgba = cv.cvtColor(part, cv.COLOR_BGR2RGBA)
                mask = np.full((h, w), 255, np.uint8)
                mask[[0, -1], :] = mask[:, [0, -1]] = 0
                rgba[:, :, 3] = np.minimum(cv.distanceTransform(mask, cv.DIST_L2, 3) * 35, 255)
                run.append(rgba)
    finally:
        video.release()
    for (x, y, _, _), run in zip(boxes, runs):
        put(x, y, run, 1, ticks)


def _detail(ground, put, x, y, w, h):
    # Restore fine stone and metal edges without boosting the dark floor noise.
    part = ground[y:y+h, x:x+w].copy()
    rgb = part[:, :, :3]
    blur = cv.GaussianBlur(rgb, (5, 5), 1.15)
    edge = np.max(cv.absdiff(rgb, blur), axis=2)
    part[:, :, 3] = np.clip(edge.astype(np.int16) * 20 - 60, 0, 210)
    part[:, :, :3] = cv.addWeighted(rgb, 1.65, blur, -0.65, 0)
    put(x, y, [part], 1)


def build(key, ground, put):
    if key in _LAVA:
        _river(key, ground, put)
        if key == "29717100.cpk:5":
            # The northward pan stops before the dialogue opens.
            _sequence(put, 86.82, 12, 4, (233, 229),
                      [(233, 233, 87, 459), (377, 233, 66, 390),
                       (722, 233, 69, 986), (722, 1205, 69, 62)])
    elif key in _CHAMBERS:
        _detail(ground, put, 232, 455, 640, 810)
        _sequence(put, 275.34, 5, 4, (233, 392), [(532, 481, 91, 138)])
        _sequence(put, 277.0, 5, 5, (233, 392), [(710, 997, 129, 194)])
        _sequence(put, 277.0, 6, 20, (233, 392), [(474, 604, 165, 259)])
    elif key == _LAB:
        _detail(ground, put, 145, 85, 638, 493)
        # Ulrica passes behind both rails. Leave the opening between them clear.
        for top, bottom in [(1015, 1024), (1051, 1073)]:
            x, y, part = foreground(ground, [(352, top), (580, top), (580, bottom), (352, bottom)])
            put(x, y, [part], 3)
    elif key == _BAR:
        x, y, part = foreground(ground, [(232, 545), (412, 545), (412, 566), (232, 566)])
        put(x, y, [part], 3)
    elif key == _STORE:
        # The flattened store kept the paintings but lost the lamp between
        # them. The original room is padded with four 58px tiles per side.
        lamp = native_frames(
            "141020100.cpk", "mapchip_0004_601.png",
            "68c41606d1a63a57a5f05f1bb9b7dc2cbc2f97e770fd446ea2e2c0e3f4b1ed7c",
            [0, 0, 174, 174, 1, 4, 15],
        )
        put(1972 + 232, 2494 + 232, lamp, 1, 15)
