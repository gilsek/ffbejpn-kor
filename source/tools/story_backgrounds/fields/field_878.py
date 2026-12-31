"""Preserve integrated terrain and restore moving field details in episode 878."""
from functools import lru_cache
from hashlib import sha256
from pathlib import Path

import cv2 as cv
import numpy as np

from story_backgrounds.field_layers import foreground, require


MAP = "29878100.cpk"
TARGETS = {f"{MAP}:{i}" for i in (0, 1, 3, 7, 10, 13, 14, 18, 20, 21, 23)}
# The client clamps the centre at height - 568, even with the bottom panel open.
EXTRA_ROWS = {f"{MAP}:{i}": rows for i, rows in ((0, 5), (10, 3), (13, 4), (14, 5))}


@lru_cache(maxsize=1)
def _recording():
    path = Path(__file__).resolve().parents[3] / "build/out/story_reconstruct/878/videos/jp_full_yrKZLKCSN0Q.mp4"
    require(sha256(path.read_bytes()).hexdigest() ==
            "dce731d810635f6c4cfae63019d2142ed2a60c26d7493186ebae6df1d3320e8e", "Unexpected 878 recording")
    return path


def _loop(ground, put, first, ticks, count, boxes):
    """Register each frame separately. The factory camera keeps moving during the shot."""
    cap = cv.VideoCapture(str(_recording()))
    runs = [[] for _ in boxes]
    try:
        cap.set(cv.CAP_PROP_POS_FRAMES, first)
        for i in range(count):
            if i:
                for _ in range(ticks - 1):
                    require(cap.grab(), "Incomplete 878 sequence")
            ok, raw = cap.read()
            require(ok, "Missing 878 frame")
            frame = cv.resize(raw[36:], (640, 1099))
            score = cv.matchTemplate(ground[:, :, 0], frame[:630, :, 2], cv.TM_CCOEFF_NORMED)
            _, peak, _, (ox, oy) = cv.minMaxLoc(score)
            require(peak > .65, "878 camera registration failed")
            for run, (x, y, w, h) in zip(runs, boxes):
                patch = frame[y-oy:y-oy+h, x-ox:x-ox+w]
                require(patch.shape[:2] == (h, w), "Clipped 878 effect")
                rgba = cv.cvtColor(patch, cv.COLOR_BGR2RGBA)
                mask = np.full((h, w), 255, np.uint8)
                mask[[0, -1], :] = mask[:, [0, -1]] = 0
                rgba[:, :, 3] = np.minimum(cv.distanceTransform(mask, cv.DIST_L2, 3) * 38, 255)
                run.append(rgba)
    finally:
        cap.release()
    for (x, y, _, _), frames in zip(boxes, runs):
        put(x, y, frames, 1, ticks)


def _detail(ground, put, x, y, w, h):
    # Restrict local contrast to existing edges. Do not amplify flat shadows.
    patch = ground[y:y+h, x:x+w].copy()
    rgb = patch[:, :, :3]
    blur = cv.GaussianBlur(rgb, (5, 5), 1.1)
    strength = cv.absdiff(rgb, blur).max(axis=2).astype(np.int16)
    patch[:, :, 3] = np.minimum(patch[:, :, 3], np.clip(18 * strength - 50, 0, 208))
    patch[:, :, :3] = cv.addWeighted(rgb, 1.65, blur, -.65, 0)
    put(x, y, [patch], 1)


def build(key, ground, put):
    slot = int(key.split(":")[1])

    def front(x, y, w, h):
        a, b, block = foreground(ground, [(x, y), (x+w-1, y), (x+w-1, y+h-1), (x, y+h-1)])
        put(a, b, [block], 3)

    if slot == 0:
        _detail(ground, put, 384, 395, 768, 1030)
    elif slot == 1:
        _loop(ground, put, 5285, 5, 16, [(478, 311, 135, 212), (668, 345, 106, 178)])
    elif slot == 3:
        _loop(ground, put, 7670, 4, 12, [(245, 433, 96, 167), (749, 757, 113, 195)])
    elif slot == 7:
        # Occlude legs behind the tabletop. Servings belong to the individual events.
        front(354, 610, 510, 26)
    elif slot == 10:
        _detail(ground, put, 232, 232, 640, 670)
    elif slot == 13:
        _detail(ground, put, 232, 232, 613, 610)
        _loop(ground, put, 36540, 4, 12, [(399, 544, 112, 110)])
    elif slot == 14:
        # Retain the view through the mesh. Only the wire and rails occlude the patrol.
        block = ground[2229:2399, 295:621].copy()
        mesh = block[:, :, :3].max(axis=2) > 94
        mesh[:25] = mesh[-14:] = True
        mesh[:, 191:211] = mesh[:, -15:] = True
        block[~mesh] = 0
        put(295, 2229, [block], 3)
    elif slot == 18:
        _detail(ground, put, 232, 265, 640, 635)
    elif slot == 20:
        front(507, 742, 93, 58)
        front(230, 798, 586, 10)
    elif slot == 21:
        for x in (773, 831, 889, 947, 1005):
            front(x, 803, 17, 42)
        front(773, 811, 249, 12)
    elif slot == 23:
        for x in (395, 627):
            front(x, 737, 18, 78)
        front(396, 441, 17, 298)
