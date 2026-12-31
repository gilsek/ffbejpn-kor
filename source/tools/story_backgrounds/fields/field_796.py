"""Restore the south end of the forest trail revealed after line 14 in 397960601."""
from pathlib import Path

import cv2
import numpy as np


TARGETS = {"29796100.cpk:6"}
VIDEO = Path(__file__).resolve().parents[3] / "build/out/story_reconstruct/796/videos/jp_3_Eh-jIjWNl_I.mp4"


def _trail():
    # The camera and forest are stationary, but the actors have moved apart
    # between 499.25 s and 501.00 s. Each rectangle has clean ground in shot 2.
    movie = cv2.VideoCapture(str(VIDEO))
    try:
        if not movie.isOpened() or abs(movie.get(cv2.CAP_PROP_FPS) - 60) > .01:
            raise ValueError(f"Expected the 60 fps JP forest recording: {VIDEO}")
        views = []
        for frame in (29955, 30060):
            movie.set(cv2.CAP_PROP_POS_FRAMES, frame)
            ok, image = movie.read()
            if not ok or image.shape != (720, 406, 3) or abs(movie.get(cv2.CAP_PROP_POS_FRAMES) - frame - 1) > .5:
                raise ValueError(f"Missing forest exit frame {frame}")
            views.append(cv2.resize(image, (640, 1136), interpolation=cv2.INTER_CUBIC))
    finally:
        movie.release()
    early, late = views
    for x, y, right, bottom in ((178, 430, 283, 590), (369, 873, 479, 1028)):
        early[y:bottom, x:right] = late[y:bottom, x:right]
    return cv2.cvtColor(early, cv2.COLOR_BGR2RGBA)


def build(key, ground, put):
    if key not in TARGETS or ground.shape != (2262, 1972, 4):
        raise ValueError(f"Unexpected 796 forest field {key} {ground.shape}")
    # The old left trail ends at world y=1366, before the two exits.
    # The last pan exposes y=522..1657. Register the unobstructed lower
    # view at the overlap with the original trees, leaving the right trail intact.
    x, y, top = 232, 533, 285
    tail = _trail()[top:].copy()
    overlap = ground[y + top:y + top + 40, x:x + tail.shape[1]]
    mix = np.arange(40, dtype=np.uint16)[:, None, None]
    tail[:40] = (overlap * (40 - mix) + tail[:40] * mix + 20) // 40
    put(x, y + top, [tail], 1)
