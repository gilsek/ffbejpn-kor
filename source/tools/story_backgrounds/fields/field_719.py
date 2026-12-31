"""Loop the passing scenery behind the two trains' fixed window frames."""
from functools import lru_cache
from hashlib import file_digest
from pathlib import Path

import cv2 as cv
import numpy as np

from story_backgrounds.field_layers import require


_CABIN = "29719200.cpk:2"
_DINING = "29719300.cpk:0"
_PHASES = 30
_STEP = 20  # One 600-tick loop in the local 59.94 fps reference.

# Map origin of the registered 640x1136 view, loop start, unobscured sky,
# then the panes on either side of each horizontal window bar.
_WINDOWS = {
    _CABIN: ((678, 226), 153.675, 158.47, [
        [(279, 188), (476, 188), (489, 226), (264, 226)],
        [(260, 236), (492, 236), (515, 265), (515, 283),
         (503, 306), (251, 306), (238, 282), (238, 266)],
    ]),
    _DINING: ((232, 227), 256.989, 257.0, [
        [(216, 188), (357, 188), (369, 226), (204, 226)],
        [(201, 236), (372, 236), (396, 264), (395, 282),
         (384, 306), (192, 306), (178, 283), (178, 264)],
        [(577, 188), (639, 188), (639, 226), (564, 226)],
        [(560, 236), (639, 236), (639, 306), (550, 306),
         (537, 281), (537, 266)],
    ]),
}
TARGETS = set(_WINDOWS)


@lru_cache(maxsize=1)
def _reference():
    root = Path(__file__).resolve().parents[3]
    video = root / "build/out/story_reconstruct/719/videos/jp_full_t7RjeOkwd3Y.mp4"
    with video.open("rb") as stream:
        require(file_digest(stream, "sha256").hexdigest() ==
                "02cccb40d0ec9618468c3ec346510952dfe4be7150b8988a6d803b6d53327aba",
                "Expected the local 719 reference recording")
    return video


def _frames(start, sky_time):
    video = cv.VideoCapture(str(_reference()), cv.CAP_FFMPEG, [cv.CAP_PROP_N_THREADS, 1])

    def frame():
        ok, im = video.read()
        require(ok and im.shape[:2] == (1080, 1920), "Missing 719 train frame")
        return cv.resize(im[:, 656:1270], (640, 1136), interpolation=cv.INTER_AREA)

    try:
        rate = video.get(cv.CAP_PROP_FPS)
        require(abs(rate - 59.94) < .01, "Unexpected 719 reference clock")
        require(video.set(cv.CAP_PROP_POS_FRAMES, round(sky_time * rate)), "Missing clear 719 sky")
        sky = frame()[188:213].copy()
        require(sky[:14, 301:320, 0].mean() > 140, "Occluded 719 sky")
        require(video.set(cv.CAP_PROP_POS_FRAMES, round(start * rate)), "Missing 719 train sequence")
        weight = np.linspace(0., 1., 7, dtype=np.float32)[:, None, None]
        for i in range(_PHASES):
            if i:
                for _ in range(_STEP - 1):
                    require(video.grab(), "Truncated 719 train sequence")
            im = frame()
            # The JP dialogue panel covers the top strip. Keep passing tree
            # shadows there using the exposed sky directly below the panel.
            edge = cv.blur(im[207:212], (7, 5)).mean(axis=0, keepdims=True)
            cover = np.clip((154 - edge[:, :, :1]) / 76, 0., 1.)
            cap = sky * (1 - cover) + edge * cover
            im[188:206] = cap[:18]
            im[206:213] = (1 - weight) * cap[18:] + weight * im[206:213]
            yield im
    finally:
        video.release()


def _mask(shape, panes, props):
    mask = np.zeros(shape, np.uint8)
    cv.fillPoly(mask, [np.array(p, np.int32) for p in panes], 255)
    cv.fillPoly(mask, [np.array(p, np.int32) for p in props], 0)
    return np.minimum(cv.distanceTransform(mask, cv.DIST_L2, 5) * 122, 255).astype(np.uint8)


def _patch(im, alpha):
    part = cv.cvtColor(im, cv.COLOR_BGR2RGBA)
    part[:, :, 3] = alpha
    part[alpha == 0] = 0
    return part


def _entry_window(frames, ground, put):
    # The camera crosses this left-hand pane before it settles. The source
    # camera is already panning here, so use a clear strip from the same loop.
    panes = [
        [(0, 0), (77, 0), (92, 39), (0, 39)],
        [(0, 49), (95, 49), (118, 78), (118, 95), (106, 119), (0, 119)],
    ]
    props = [
        [(43, 119), (43, 113), (46, 111), (54, 111), (56, 113), (56, 119)],
        [(72, 119), (73, 110), (76, 105), (84, 105), (87, 111), (88, 119)],
    ]
    alpha = _mask((120, 119), panes, props)
    # Cover the blue placeholder all the way down to the sill, even
    # between the rim of the glass and the neck of the bottle.
    blue = cv.inRange(ground[520:533, 232:351, :3], (0, 70, 140), (105, 185, 255))
    alpha[107:120][blue > 0] = 255
    # Match the original vignette at the far left of the carriage.
    shade = np.linspace(.22, .71, 119, dtype=np.float32)[None, :, None]
    for polygon, left, right in zip(panes, (282, 265), (372, 354), strict=True):
        x, y, w, h = cv.boundingRect(np.array(polygon, np.int32))
        run = []
        for im in frames:
            strip = cv.resize(im[y:y+h, left:right], (w, h), interpolation=cv.INTER_LINEAR)
            strip = np.rint(strip * shade[:, x:x+w]).astype(np.uint8)
            run.append(_patch(strip, alpha[y:y+h, x:x+w]))
        put(232+x, 413+y, run, 1, _STEP)


def build(key, ground, put):
    require(key in TARGETS, f"Not a 719 train map: {key}")
    (ox, oy), start, sky_time, panes = _WINDOWS[key]
    # Keep the existing bottle and flowers in front of the moving landscape.
    if key == _CABIN:
        props = [
            [(293, 306), (293, 297), (297, 291), (297, 285),
             (302, 285), (302, 291), (306, 297), (306, 306)],
            [(363, 306), (367, 301), (356, 296), (357, 284), (368, 268), (375, 266),
             (394, 278), (396, 293), (388, 301), (390, 306)],
        ]
    else:
        props = [[(604, 306), (602, 284), (615, 277), (630, 282), (632, 306)]]
    alpha = _mask((335, 640), panes, props)
    if key == _CABIN:
        room = ground[oy+288:oy+307, ox+248:ox+507, :3]
        blue = cv.inRange(room, (0, 70, 154), (105, 185, 255))
        alpha[288:307, 248:507][blue > 0] = 255
    # Retain only the window band, never actors or dialogue.
    frames = [im[188:308].copy() for im in _frames(start, sky_time)]
    for polygon in panes:
        x, y, w, h = cv.boundingRect(np.array(polygon, np.int32))
        mask = alpha[y:y+h, x:x+w]
        run = [_patch(im[y-188:y-188+h, x:x+w], mask) for im in frames]
        put(ox+x, oy+y, run, 1, _STEP)
    if key == _CABIN:
        _entry_window(frames, ground, put)
