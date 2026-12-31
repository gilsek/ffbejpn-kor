"""812. Campfire and canal cycles, foreground foliage and the edges of camera pans."""
from functools import lru_cache
from hashlib import file_digest
from pathlib import Path

import cv2 as cv
import numpy as np

from story_backgrounds.field_layers import foreground, require

TARGETS = {f"29812100.cpk:{slot}" for slot in (0, 2, 3, 5, 6, 7)}


@lru_cache(maxsize=1)
def _movie():
    path = Path(__file__).resolve().parents[3] / "build/out/story_reconstruct/812/videos/jp_supp_NPVLuzUaYOw.mp4"
    with path.open("rb") as fp:
        require(file_digest(fp, "sha256").hexdigest() ==
                "bb9c800e72e4936556a415bea42af31065f126ce57345004c976d8ca37330829",
                "Unexpected 812 JP source")
    return path


def _frames(first, count, step, rect, feather):
    x, y, w, h = rect
    yy, xx = np.indices((h, w))
    d = np.minimum(np.minimum(xx, w-1-xx), np.minimum(yy, h-1-yy))
    alpha = (np.minimum(255, d * 255 // feather).astype(np.uint8) if feather
             else np.full((h, w), 255, np.uint8))
    cap = cv.VideoCapture(str(_movie()))
    try:
        require(cap.isOpened() and cap.get(cv.CAP_PROP_FPS) == 30 and cap.set(cv.CAP_PROP_POS_FRAMES, first),
                "Missing 30 Hz recording")
        for i in range(count):
            if i:
                for _ in range(step - 1):
                    require(cap.grab(), "Truncated recording")
            ok, frame = cap.read()
            require(ok and frame.shape == (720, 1280, 3) and
                    abs(cap.get(cv.CAP_PROP_POS_FRAMES) - first - i * step - 1) < .5, "Wrong 812 source frame")
            view = cv.resize(frame[44:716, 436:824], (640, 1108), interpolation=cv.INTER_CUBIC)
            yield np.dstack((cv.cvtColor(view[y:y+h, x:x+w], cv.COLOR_BGR2RGB), alpha))
    finally:
        cap.release()


def _still(frame, rect):
    # The first subtitle pixel is at y=710 in the 640-wide reference.
    require(rect[1] + rect[3] <= 704, "812 still intersects dialogue")
    image, = _frames(frame, 1, 1, rect, 0)
    return image


def build(key, ground, put):
    if key == "29812100.cpk:0":
        require(ground.shape == (1624, 1160, 4), "Unexpected campsite dimensions")
        # JP 225.0–228.0 s. Both smoke and flame recur after 90 video frames.
        # Keep them on the same clock. The first helmet begins below y=369.
        rect = (120, 106, 150, 256)
        put(232 + rect[0], 232 + rect[1], _frames(6750, 30, 3, rect, 15), 1, 6)
    elif key == "29812100.cpk:2":
        # The opening tilt starts in darkness. Recover the arches from
        # 836.30 s, before the moving maid enters this part of the crop.
        arches = _still(25089, (0, 0, 640, 100))
        arches[:, :, :3] = cv.convertScaleAbs(arches[:, :, :3], alpha=1.65)
        put(232, 136, [arches], 1)
    elif key == "29812100.cpk:3":
        # JP 4126 s: registered left edge x=435. The repaired ground ends
        # at x=1064, ten pixels short of the view at camera x=755.
        require(not ground[280:980, 1065:1075, :3].any(), "Recheck the right wall")
        put(1065, 279, [_still(123780, (630, 0, 10, 704))], 1)
    elif key == "29812100.cpk:5":
        require(ground.shape == (1914, 1160, 4), "Unexpected canal dimensions")
        # JP 1513.7–1525.7 s. Crossing shadow repeats after 360 frames.
        # Crop strictly inside the water. Avoid the bridge, banks and crowd.
        rect = (177, 218, 288, 176)
        put(232 + rect[0], 231 + rect[1], _frames(45411, 30, 12, rect, 9), 1, 24)
    elif key == "29812100.cpk:6":
        # JP 2436.47 s. Use the adjacent empty tread at the same height
        # to remove the single walking actor before the chase starts.
        stair = _still(73094, (0, 0, 640, 166))
        stair[32:147, 340:414] = stair[32:147, 228:302]
        put(232, 70, [stair], 1)
        # JP 2441.0–2441.6 s. Only the right-hand branches pass in front
        # of Canon. The round bush to the left stays behind her cap.
        x, y, leaves = foreground(ground, [
            (871, 415), (857, 427), (856, 452), (865, 460), (843, 460),
            (837, 476), (845, 482), (835, 493), (830, 508), (836, 514),
            (830, 526), (834, 533), (828, 545), (837, 562), (871, 573),
        ])
        put(x, y, [leaves], 3)
    elif key == "29812100.cpk:7":
        # JP 3331.50 s, after Fina jumps. The original camera reaches
        # y=-78. Fit the upper landing above the untouched lower columns,
        # so the game camera can stay inside the map at y=568.
        gate = _still(99945, (0, 0, 640, 314))
        put(232, 0, [cv.resize(gate, (640, 236), interpolation=cv.INTER_AREA)], 1)
    else:
        raise ValueError(f"Unexpected 812 field {key}")
