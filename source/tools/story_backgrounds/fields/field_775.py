"""Restore the machinery seen through the factory grate in 0307 and 0601."""
from hashlib import sha256
from pathlib import Path

import cv2 as cv
import numpy as np

from story_backgrounds.field_layers import require


TARGETS = {"29775100.cpk:2"}
_VIDEO = Path(__file__).resolve().parents[3] / "build/out/story_reconstruct/775/videos/jp_full_kwwSIxxOpVY.mp4"


def _grate_light():
    # Locked camera, JP 554.23..554.80 s. The crop is above the text and
    # left of every actor. The same four phases recur at 1021.23..1021.80.
    with _VIDEO.open("rb") as source:
        digest = sha256()
        for block in iter(lambda: source.read(1 << 20), b""):
            digest.update(block)
    require(digest.hexdigest() == "a402e663654c7424a0ae752ddaec04def2e7685fe20ce91d8f3cd2d8ac96ca62",
            "Unexpected JP 775 reference")
    cap = cv.VideoCapture(str(_VIDEO), cv.CAP_FFMPEG, [cv.CAP_PROP_N_THREADS, 1])
    try:
        require(cap.isOpened() and abs(cap.get(cv.CAP_PROP_FPS) - 30) < .01, "Expected 30 fps JP 775")
        require(cap.set(cv.CAP_PROP_POS_FRAMES, 16627), "Cannot seek JP 775")
        crops = []
        for _ in range(18):
            ok, frame = cap.read()
            require(ok and frame.shape == (720, 1280, 3), "Missing 775 factory frame")
            crops.append(cv.cvtColor(frame[296:450, 462:550], cv.COLOR_BGR2GRAY))
    finally:
        cap.release()

    # Five source frames per phase. Median the stable middle three and
    # register the 88x154 window at (278,693), scale 1.543 world px/px.
    phases = []
    for start in range(0, 16, 5):
        gray = np.median(crops[start:start+3], axis=0).astype(np.uint8)
        scaled = cv.resize(gray, (136, 238), interpolation=cv.INTER_LINEAR)
        phases.append(scaled[7:233, 12:124])
    return np.stack(phases).astype(np.float32)


def build(key, ground, put):
    require(key in TARGETS and ground.shape == (1624, 1160, 4), "Unexpected 775 factory")
    x, y = 290, 700
    light = _grate_light()
    h, w = light.shape[1:]
    patch = ground[y:y+h, x:x+w]
    # Preserve the sharp R18 mesh and its tint. Mask out compression noise,
    # the stationary metal bars and the edge of the walkway.
    alpha = np.clip((np.ptp(light, axis=0) - 12) * 9, 0, 255)
    edge = np.ones((h, w), np.uint8)
    edge[[0, -1], :] = edge[:, [0, -1]] = 0
    alpha = np.minimum(alpha, cv.distanceTransform(edge, cv.DIST_L2, 3) * 42).astype(np.uint8)
    frames = []
    for delta in light - light.mean(axis=0):
        frame = patch.copy()
        frame[:, :, :3] = np.clip(patch[:, :, :3] + delta[:, :, None], 0, 255)
        frame[:, :, 3] = alpha
        frame[alpha == 0] = 0
        frames.append(frame)
    put(x, y, frames, 1, 10)
