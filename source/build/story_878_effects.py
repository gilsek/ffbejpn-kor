"""Local effect strips from the second recording of episode 878."""
import hashlib
from functools import lru_cache
from pathlib import Path

import cv2
import numpy as np


@lru_cache(maxsize=1)
def _source():
    path = Path(__file__).resolve().parent / "out/story_reconstruct/878/videos/jp_full_GJcRGTKrptE.mp4"
    with path.open("rb") as stream:
        if hashlib.file_digest(stream, "sha256").hexdigest() != (
            "3b03a7cffdf50c306f2f8f3e5ca519c4e090031696cafad0fc9f0426d4fafde3"
        ):
            raise ValueError("Unexpected episode 878 recording")
    return path


def aura(first, box, size):
    """The actor is part of the effect. Fade only the surrounding floor into the map."""
    video = cv2.VideoCapture(str(_source()))
    frames = []
    x, y, w, h = box
    mask = np.full((size[1], size[0]), 255, np.uint8)
    mask[[0, -1], :] = mask[:, [0, -1]] = 0
    alpha = np.minimum(255, cv2.distanceTransform(mask, cv2.DIST_L2, 3) * 20)
    try:
        video.set(cv2.CAP_PROP_POS_FRAMES, first)
        for i in range(22):
            if not video.grab():
                raise ValueError("Incomplete episode 878 effect")
            if i % 3 == 0:
                ok, frame = video.retrieve()
                if not ok:
                    raise ValueError("Missing episode 878 effect frame")
                patch = cv2.resize(frame[y:y+h, x:x+w], size, interpolation=cv2.INTER_AREA)
                rgba = cv2.cvtColor(patch, cv2.COLOR_BGR2RGBA)
                rgba[:, :, 3] = alpha
                frames.append(rgba)
    finally:
        video.release()
    return np.hstack(frames)
