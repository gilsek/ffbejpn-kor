"""군간의 지보 — recover the moving parts of the recorded 765 panoramas."""
from functools import lru_cache
from hashlib import sha256
from pathlib import Path

import cv2 as cv
import numpy as np

from story_backgrounds.field_layers import foreground, native_frames


TARGETS = {f"29765100.cpk:{n}" for n in (0, 1, 3, 4, 5, 7, 8, 9, 10, 11)}

# World origins of the JP cells, including those seen only during pans.
BRAZIERS = {
    3: ((291, 595), (755, 595), (233, 713), (814, 713), (291, 829), (755, 829)),
    7: tuple((x, y) for y in (412, 993) for x in (262, 378, 668, 784)),
}
TORCHES = {
    4: ((407, 286),),
    5: ((872, 426), (1680, 425), (2027, 425)),
    8: ((469, 444), (935, 444), (1400, 445), (237, 793), (701, 793), (1168, 793)),
    9: ((262, 232), (669, 232)),
    10: ((465, 163),),
}


@lru_cache(maxsize=1)
def _video():
    path = (Path(__file__).resolve().parents[3] /
            "build/out/story_reconstruct/765/videos/jp_hnxJAXRA0-k.mp4")
    digest = sha256()
    with path.open("rb") as src:
        for chunk in iter(lambda: src.read(1024 * 1024), b""):
            digest.update(chunk)
    if digest.hexdigest() != "cdf4d4f714274f19ac3c3fa411f50e85273df2289073dbb88e0fbe44df75144e":
        raise ValueError("Unexpected 765 JP recording")
    return path


def _recorded(start, count, delay, boxes):
    """Extract only unobstructed windows in the original 640-wide game view."""
    cap = cv.VideoCapture(str(_video()), cv.CAP_FFMPEG, [cv.CAP_PROP_N_THREADS, 1])
    runs = [[] for _ in boxes]
    try:
        fps = cap.get(cv.CAP_PROP_FPS)
        current = round(start * fps)
        if not cap.isOpened() or not cap.set(cv.CAP_PROP_POS_FRAMES, current):
            raise ValueError(f"Cannot seek 765 JP recording to {start}")
        for i in range(count):
            target = round((start + i * delay / 60) * fps)
            while current < target:
                if not cap.grab():
                    raise ValueError(f"Missing 765 JP frame {current}")
                current += 1
            ok, raw = cap.read()
            if not ok:
                raise ValueError(f"Missing 765 JP frame {current}")
            current += 1
            view = cv.resize(raw[18:1062, 657:1263], (640, 1103), interpolation=cv.INTER_CUBIC)
            for run, (x, y, right, bottom) in zip(runs, boxes):
                run.append(cv.cvtColor(view[y:bottom, x:right], cv.COLOR_BGR2RGBA))
    finally:
        cap.release()
    return runs


def _canopy(ground):
    # Below the JP dialogue border only the overlapping title pan survives.
    # Continue the matching crowns using the JP silhouettes, keeping the
    # recorded tree/grass colours instead of the differently lit chip RGB.
    lower = np.tile(ground[780:913, 232:608], (4, 2, 1))[:407, :640].copy()
    tree = ("131010900.cpk", "mapchip_0003_003.png",
            "a05feb533614174200cc6d697d45134b81de54bc32bf25c067c3745e468928b9")
    for x, y, layout in [(458, 1093, [58, 812, 174, 174, 0, 0, 0]),
                         (399, 918, [0, 580, 290, 232, 0, 0, 0])]:
        rows, cols = np.nonzero(native_frames(*tree, layout)[0][..., 3])
        # Translations of the four repeated trees, matched at the image edges.
        for dx, dy in [(369, 289), (136, 115), (545, 56), (-178, 0)]:
            u, v = cols + x - dx, rows + y - dy - 696
            keep = (0 <= u) & (u < 640) & (0 <= v) & (v < 407)
            lower[v[keep], u[keep]] = ground[rows[keep]+y, cols[keep]+x]
    return lower


def _meadow(ground, put):
    # The opening pan and 0107 share a map. The latter begins 273 px WEST
    # of the former, not at the similar tree and broad dirt patch in its centre.
    # Move the pan into its unused right margin to leave room for the west exit.
    pan = ground[232:1329, 232:2090]
    field = np.zeros((1219, 2131, 4), dtype=np.uint8)
    field[:1097, 273:] = pan
    field[:305, :273] = pan[:305, :273]
    view = field[116:, :640]
    # No actor, lettering, or dialogue border enters this source window.
    (west,), = _recorded(84.5, 1, 0, [(0, 0, 347, 696)])
    west[:, :2] = west[:, 2:3]
    # The distant ridge scrolls separately from the road. Register its 10 px
    # height difference in the narrow overlap before blending the two views.
    yy, xx = np.ogrid[:696, :347]
    blend = np.clip((347 - xx) / 74, 0, 1) * np.clip((yy - 110) / 78, 0, 1)
    offset = np.clip((xx - 273) / 74, 0, 1) * np.clip((416 - yy) / 60, 0, 1)
    sample = west[np.maximum(0, yy - np.rint(10 * offset).astype(int)), xx]
    target = view[:696, :347]
    target[:] = np.rint(target + (sample.astype(float) - target) * blend[..., None])
    lower = _canopy(ground)
    view[696:, :273] = lower[:, :273]
    view[981:, 273:] = lower[285:, 273:]
    put(143, 232, [field], 1)


def _relight(base, frames):
    # The panorama already contains the temporal average of each flame.
    # Solve for the wall behind it, then composite each original phase once.
    src = np.asarray(frames, dtype=np.float32)
    alpha = src[..., 3:] / 255
    light = src[..., :3] * alpha
    wall = (base[..., :3] - light.mean(axis=0)) / np.maximum(1 - alpha.mean(axis=0), .03)
    result = np.zeros_like(src, dtype=np.uint8)
    result[..., :3] = np.rint(light + (1 - alpha) * np.clip(wall, 0, 255)).astype(np.uint8)
    result[..., 3] = np.where(alpha[..., 0].max(axis=0) > 0, base[..., 3], 0)
    return result


def _corridor_detail(ground, put, torch_mask):
    """Recover fine masonry lost when 7650607 is scaled to the viewport."""
    # Correct the panorama once, before the three animated torches are relit.
    # Limit the shared RGB offset to avoid clipping or changing the stone hue.
    plate = ground.copy()
    luma = cv.cvtColor(ground, cv.COLOR_RGBA2GRAY).astype(np.float32)
    detail = luma - cv.GaussianBlur(luma, (0, 0), .62)
    delta = np.rint(.55 * detail).clip(-8, 8).astype(np.int16)
    rgb = plate[..., :3].astype(np.int16)
    delta = np.clip(delta, -rgb.min(axis=2), 255 - rgb.max(axis=2))
    delta[ground[..., 3] != 255] = 0
    plate[..., :3] = rgb + delta[..., None]
    # Static masonry and the four torch phases share a layer. The renderer
    # can draw the western static tile last, covering its flame during pans.
    corridor = plate[112:1098, 230:2282].copy()
    height, width = torch_mask.shape
    for x, y in TORCHES[5]:
        cell = corridor[y-112:y-112+height, x-230:x-230+width]
        cell[torch_mask] = 0
    put(230, 112, [corridor], 1)
    # The southern passage is narrower than the east-west corridor.
    put(230, 1098, [plate[1098:1916, 230:764]], 1)
    return plate


def _lights(slot, ground, put):
    if slot in BRAZIERS:
        frames = native_frames("112011200.cpk", "mapchip_0027_501.png",
                               "eef04a7bfb26644126323fca7c98c611278b9b229af1140002fa15df6cfe9bd1",
                               [0, 812, 58, 116, 1, 4, 10])
        for x, y in BRAZIERS[slot]:
            put(x, y, list(_relight(ground[y:y+116, x:x+58], frames)), 1, 10)
    if slot in TORCHES:
        frames = native_frames("550450100.cpk", "mapchip_0002_501.png",
                               "bdd2a2bff9a15a91608e490e6bd47c5eddc869b82c78af01d40ed102043795e2",
                               [0, 0, 174, 174, 1, 4, 12])
        if slot == 5:
            ground = _corridor_detail(ground, put, np.any(np.asarray(frames)[..., 3], axis=0))
        for x, y in TORCHES[slot]:
            phases = _relight(ground[y:y+174, x:x+174], frames)
            # Respect the parapets, the close pillar and the recorded field edges.
            if slot == 8 and y == 793:
                phases[:, :863-y] = 0
            if slot == 8 and x == 1400:
                phases[:, :, 1479-x:] = 0
            if slot == 9 and x == 262:
                phases[:, 348-y:, 354-x:] = 0
            if slot == 10:
                phases[:, :237-y] = 0
            put(x, y, list(phases), 1, 12)


def _bridge(ground, put):
    # Only the left sapling crosses the three departing actors at 708.8–709.7 s.
    x, y, art = foreground(ground, [
        (366, 811), (368, 790), (347, 789), (326, 771), (352, 779), (365, 783),
        (362, 759), (345, 760), (323, 752), (343, 750), (362, 756), (361, 746),
        (357, 741), (344, 737), (332, 724), (350, 730), (362, 744), (367, 763),
        (370, 740), (367, 724), (354, 718), (346, 692), (358, 711), (363, 705),
        (366, 721), (374, 727), (378, 698), (375, 692), (366, 691), (357, 677),
        (375, 688), (378, 691), (377, 674), (366, 656), (376, 663), (381, 684),
        (382, 701), (388, 691), (409, 683), (398, 702), (383, 708), (378, 728),
        (390, 721), (412, 717), (395, 729), (378, 731), (377, 757), (397, 744),
        (415, 738), (405, 752), (379, 760), (384, 780), (392, 770), (418, 755),
        (405, 774), (386, 784), (387, 797), (405, 793), (421, 792), (410, 800),
        (390, 799), (390, 812), (383, 816), (374, 815),
    ])
    put(x, y, [art], 3)

    # A two-second cloud cycle is visible through the gap under the upper limb.
    sky, = _recorded(681.6, 24, 5, [(375, 270, 531, 346)])
    patch = ground[502:578, 607:763, :3]
    mask = (patch.min(axis=2) > 110) & (patch[..., 2] > patch[..., 0])
    for frame in sky:
        frame[~mask] = 0
    put(607, 502, sky, 1, 5)


def _altar(slot, put):
    # The stitch offset changes inside both half-torches. Use the two visible
    # halves directly, including their own glow, instead of doubling the rims.
    start, y = (1344.63, 231) if slot == 10 else (1394.1, 243)
    top = 158 if slot == 10 else 58
    boxes = [(0, top, 58, top + 174), (582, top, 640, top + 174)]
    for (x, _, _, _), frames in zip(boxes, _recorded(start, 4, 12, boxes)):
        put(232 + x, y + top, frames, 1, 12)
    if slot == 10:
        # All three parts change on the same 20-tick boundary. The opaque
        # centre also covers the old one-frame 159x173 pose in the event CPK.
        boxes = [(220, 62, 420, 267), (0, 322, 55, 619), (585, 322, 640, 619)]
        for (x, top, _, _), frames in zip(boxes, _recorded(1344.59, 4, 20, boxes)):
            put(232 + x, y + top, frames, 3 if x == 220 else 1, 20)


def build(key, ground, put):
    if key not in TARGETS:
        raise ValueError(f"Unknown 765 field {key}")
    slot = int(key.split(":")[1])
    if slot == 0:
        _meadow(ground, put)
    elif slot == 1:
        _bridge(ground, put)
    if slot in BRAZIERS or slot in TORCHES:
        _lights(slot, ground, put)
    if slot in (10, 11):
        _altar(slot, put)
