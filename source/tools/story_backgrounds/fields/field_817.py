"""817 field motion, event-only effects and camera bounds for Orde and the lake."""
from functools import lru_cache
from hashlib import sha256
from pathlib import Path

import cv2 as cv
import numpy as np

from story_backgrounds.field_layers import base_pixels, native_frames, read_map, require

MAP = "29817100.cpk"
# The shoreline in the short flashback on 1 is still. Only the people move.
TARGETS = {f"{MAP}:{slot}" for slot in range(19) if slot != 1}
_HEIGHTS = {6: 23, 13: 27, 15: 30, 17: 24, 18: 23}
EXTRA_ROWS = {f"{MAP}:{slot}": 3 for slot in _HEIGHTS}


def event_height(slot, height):
    """The client clamps the camera to map height minus 568 even during dialogue."""
    if slot in _HEIGHTS:
        require(height == _HEIGHTS[slot], f"Unexpected 817 source height {slot}/{height}")
        return height + EXTRA_ROWS[f"{MAP}:{slot}"]
    return height


@lru_cache(maxsize=None)
def _recording(section):
    name, digest = {
        1: ("jp_s1_ykqpoJJcsJ0.mp4", "26e7a3183a5c95f03c2a1e6e5041f2d39e284a9aac9d1750275295132e4e7f47"),
        2: ("jp_s2_jk6Sx2sg4v4.mp4", "5f701fa2e641ffa5e0c7f70d649deaf82ec8c8c7865b77d05409061daf161a79"),
        3: ("jp_s3_krtnR0gdWnU.mp4", "a4155186b4419145720c4d3fed67282b4b7edcff17a10131cae7501927981179"),
        6: ("jp_s6_I4U7_qCidLg.mp4", "e0c15985e0c657a199410501055ed87cce66c241e3dffbbdeb310f81833a65d3"),
        7: ("jp_s7_Qy1VZA5he40.mp4", "f1095677a4b87277bc86fb6b95daa810265ebc3fe7a00b567d09aeaa2532558f"),
    }[section]
    path = Path(__file__).resolve().parents[3] / "build/out/story_reconstruct/817/videos" / name
    require(sha256(path.read_bytes()).hexdigest() == digest, f"Unexpected 817 section {section}")
    return path


def _frames(section, first, count, step):
    cap = cv.VideoCapture(str(_recording(section)))
    try:
        require(cap.set(cv.CAP_PROP_POS_FRAMES, first), f"Cannot seek 817 section {section}")
        for n in range(count):
            if n:
                for _ in range(step - 1):
                    require(cap.grab(), f"Truncated 817 section {section}")
            ok, frame = cap.read()
            require(ok and frame.shape[:2] == (480, 854), "Expected a JP portrait recording")
            yield cv.cvtColor(frame[:306, 289:569], cv.COLOR_BGR2RGB)
    finally:
        cap.release()


def ritual_flame():
    """JP s1, above Kihana's head before the camera moves down to the crowd."""
    base = next(_frames(1, 109 * 30, 1, 1))[86:142, 96:128].astype(np.float32)
    y, x = np.mgrid[:56, :32]
    edge = np.clip(np.minimum.reduce((x, 31 - x, y, 55 - y)) / 4, 0, 1)
    cells = []
    for frame in _frames(1, 110 * 30 + 7, 8, 7):
        # Only the colour gain above the dark forest is added to the event layer.
        diff = frame[86:142, 96:128].astype(np.float32) - base
        alpha = np.clip((diff / np.maximum(255 - base, 32)).max(2), .01, 1)
        rgba = np.empty((56, 32, 4), np.uint8)
        rgba[:, :, :3] = np.clip(base + diff / alpha[:, :, None], 0, 255).astype(np.uint8)
        rgba[:, :, 3] = (alpha * np.clip((diff.mean(2) - 9) / 18, 0, 1) * edge * 255).astype(np.uint8)
        rgba[rgba[:, :, 3] == 0] = 0
        cells.append(rgba)
    return np.concatenate(cells, axis=1)


def purse_glint():
    """JP s2, before Ichor reaches the purse. Isolate the white star from the grass."""
    cells = []
    y, x = np.mgrid[:24, :24]
    mask = np.clip((11 - np.hypot(x - 12, y - 12)) / 5, 0, 1)
    for shot in _frames(2, 457 * 30 + 10, 8, 7):
        blue = shot[144:168, 126:150, 2].astype(np.float32)
        rgba = np.full((24, 24, 4), 255, np.uint8)
        rgba[:, :, 3] = np.clip((blue - 132) * 2.3 * mask, 0, 242).astype(np.uint8)
        cells.append(rgba)
    return np.concatenate(cells, axis=1)


def lake_sphere():
    """JP s7, after the plume. Retain only moving light behind the tree canopy."""
    base = next(_frames(7, 481 * 30, 1, 1))[8:136, 75:203].astype(np.float32)
    y, x = np.mgrid[8:136, 75:203]
    # Cut off before the staff and the people. A static canopy has near-zero gain.
    edge = np.clip((66 - np.hypot(x - 138, y - 65)) / 10, 0, 1)
    edge *= np.clip((110 - y) / 13, 0, 1) * np.clip((y - 8) / 10, 0, 1)
    cells = []
    for shot in _frames(7, 485 * 30, 8, 5):
        diff = shot[8:136, 75:203].astype(np.float32) - base
        strength = np.clip((diff.max(2) - 10) / 24, 0, 1) * edge
        alpha = np.clip((diff / np.maximum(255 - base, 32)).max(2), .01, 1)
        rgba = np.empty((128, 128, 4), np.uint8)
        rgba[:, :, :3] = np.clip(base + diff / alpha[:, :, None], 0, 255).astype(np.uint8)
        rgba[:, :, 3] = (alpha * strength * 255).astype(np.uint8)
        rgba[rgba[:, :, 3] == 0] = 0
        cells.append(rgba)
    return np.concatenate(cells, axis=1)


def _rgba(color, alpha):
    frame = np.empty((*alpha.shape, 4), np.uint8)
    frame[:, :, :3] = color
    frame[:, :, 3] = np.clip(alpha, 0, 255).astype(np.uint8)
    return frame


@lru_cache(maxsize=2)
def _light(river):
    # Fixed views west of the actors. JP s2 83.8–88.3, s6 155.4–160.5.
    # Only low-frequency light changes are used, never pixels from the dialogue or the cast.
    if river:
        clip = _frames(6, 4662, 10, 17)
        width, bottom, tint = 90, 229, (164, 253, 188)
    else:
        clip = _frames(2, 2514, 10, 15)
        width, bottom, tint = 114, 171, (255, 244, 183)
    luma = np.stack([f[39:bottom, :width].mean(2, dtype=np.float32) for f in clip])
    y, x = np.indices(luma.shape[1:])
    edge = np.clip(np.minimum((width - 1 - x) / 34, (bottom - 40 - y) / 26), 0, 1)
    edge *= np.clip(y / 16, 0, 1) * np.clip(x / 7, 0, 1)
    phases = []
    for gain in luma - luma.min(0):
        # Retain the individual wave highlights along the dark riverbank.
        smooth = cv.GaussianBlur(gain, (0, 0), 2 if river else 6)
        intensity = np.maximum(smooth - 2, 0) * edge * (1.32 if river else 1.68)
        alpha = cv.resize(intensity, (round(width * 2.65), round((bottom - 39) * 2.42)))
        phases.append(_rgba(tint, np.minimum(alpha, 98)))
    return phases + phases[-2:0:-1]


@lru_cache(maxsize=1)
def _cloud():
    # Soft overlapping banks travelling diagonally across the water and boards.
    # Periodic phase keeps the shadows moving in one direction across the loop.
    y, x = np.mgrid[-1:1:304j, -1:1:352j]
    edge = np.clip((1 - x*x - y*y) * 2.2, 0, 1)
    angle = (x + .67*y + .10*np.sin(5*y - 2*x)) * np.pi
    phases = []
    for i in range(16):
        t = angle - 2*np.pi*i/16
        density = .49 + .48*np.cos(t) + .14*np.cos(2*t + 4*y) + .08*np.sin(3*t + 3*x)
        phases.append(_rgba((12, 20, 38), 108 * np.clip(density, 0, 1) * edge))
    return phases


def _fireflies(slot, put):
    # Glow travels along a short arc. It fades at each end before the next light appears.
    y, x = np.mgrid[:78, :178]
    lights = []
    for i in range(20):
        t = i / 20
        r2 = (x - 19 - 139*t)**2 + (y - 39 + 16*np.sin(2*np.pi*t))**2
        fade = min(1, 6*t, 6*(1-t))
        alpha = fade * (177*np.exp(-r2/24) + 85*np.exp(-r2/320))
        lights.append(_rgba((41, 245, 229), alpha))
    if slot == 0:
        positions = [(260, 342, 11), (618, 410, 13), (306, 519, 10), (363, 637, 12),
                     (683, 886, 13), (270, 1066, 11), (660, 1234, 10), (980, 1180, 14)]
    else:
        positions = [(255, 350, 12), (670, 394, 11), (326, 555, 13), (652, 775, 11)]
    for px, py, delay in positions:
        put(px, py, lights, 1, delay)
    if slot == 12:
        y, x = np.mgrid[:126, :316]
        fade = np.sin(np.pi*x/315)**2 * np.sin(np.pi*y/125)**2
        mist = []
        for i in range(16):
            dx = x - i * 316 / 16
            v = np.sin(2*np.pi * dx/316 + .6*np.sin(y/20))
            mist.append(_rgba((167, 151, 220), (24 + 20*v) * fade))
        put(586, 447, mist, 3, 21)


@lru_cache(maxsize=1)
def _sheets():
    return native_frames("111020100.cpk", "mapchip_0004_501.png",
                         "99324d6b4c8a08c7abbe8fbe3cb94b57cf2037f4aa35f2e49f4ce4f37c170510",
                         [464, 232, 116, 116, 1, 4, 20])


def _laundry(slot, ground, put):
    # Pole and cord remain in the original map. Remove only the flattened sheet
    # from the backing patch, otherwise its old hem protrudes on the next frame.
    clothes = {5: [(868, 704, 0), (1011, 704, 2)], 16: [(492, 565, 1), (666, 477, 3)],
               17: [(607, 216, 1)]}
    for x, y, start in clothes[slot]:
        old = ground[y:y+116, x:x+116, :3].copy()
        mask = (old.min(2) > (118 if slot == 16 else 145)).astype(np.uint8)
        mask[:6] = mask[:, :4] = mask[:, 103:] = mask[108:] = 0
        mask[6:17, 80:] = 0
        mask = cv.dilate(mask, np.ones((5, 5), np.uint8))
        under = cv.inpaint(old, mask, 4, cv.INPAINT_TELEA)
        cells = []
        for i in range(4):
            native = _sheets()[(i + start) % 4]
            opacity = native[:, :, 3:4].astype(np.float32) / 255
            cloth = native[:, :, :3] * (.83 if slot == 16 else 1.)
            cell = np.empty_like(native)
            cell[:, :, :3] = np.rint(under * (1 - opacity) + cloth * opacity)
            cell[:, :, 3] = np.maximum(mask * 255, native[:, :, 3])
            # Do not paint the rope over its posts or above the original field.
            cell[:6, :, 3] = cell[:, :4, 3] = cell[:, 103:, 3] = 0
            if slot == 17:
                cell[:16, :, 3] = 0
            cells.append(cell)
        put(x, y, cells, 1, 20)


def _hull(ground):
    # JP s3 677.4 s. The restored field has a sharper copy of the same hull.
    # Select only its connected brown pixels. The loose board stays in the river.
    box = ground[350:458, 288:478].copy()
    require(sha256(box.tobytes()).hexdigest() ==
            "d341117a299d9c4ac4b5a47f8d4f0dbd7a78a8085c46c4dc78e30b171ffab69f",
            "Unexpected 817 flood map. Use the restored source before adding layers.")
    brown = (box[:, :, 0].astype(np.int16) + 12 > box[:, :, 2]).astype(np.uint8)
    kernel = np.ones((3, 3), np.uint8)
    _, labels = cv.connectedComponents(cv.morphologyEx(brown, cv.MORPH_CLOSE, kernel))
    mask = np.uint8(labels == labels[50, 60]) * 255
    return box, mask


def wreck():
    source = Path(__file__).resolve().parents[3] / "build/out/v028/repair51/candidate-final/cpks" / MAP
    doc, _, sheets = read_map(source)
    boat, mask = _hull(base_pixels(doc["submaps"][7], sheets))
    boat[:, :, 3] = cv.GaussianBlur(cv.dilate(mask, np.ones((3, 3), np.uint8)), (5, 5), .85)
    return boat


def _driftwood(ground, put):
    # Fill the old hull from both sides of the waterline, so that the moving
    # event exposes neither a second boat nor a seam across the cliff shadow.
    _, mask = _hull(ground)
    patch = ground[320:503, 260:500].copy()
    area = np.zeros(patch.shape[:2], np.uint8)
    area[30:138, 28:218] = mask
    area = cv.dilate(area, np.ones((9, 9), np.uint8))
    patch[:, :, :3] = cv.inpaint(patch[:, :, :3], area, 8, cv.INPAINT_NS)
    patch[:, :, 3] = cv.GaussianBlur(area, (9, 9), 1.35)
    put(260, 320, [patch], 1)

    # Stable camera between the two cloud banks. The left and right timbers
    # have different rates (three phases in about 37 and 30 JP frames).
    frames = list(_frames(3, 19749, 32, 1))
    for x, y, w, h, indices, delay in [(74, 58, 40, 37, (3, 16, 29), 25),
                                        (185, 74, 48, 39, (8, 20, 30), 20)]:
        v, u = np.indices((h, w))
        dist = np.minimum(np.minimum(u, w-1-u), np.minimum(v, h-1-v))
        a = np.clip(dist * 36, 0, 255).astype(np.uint8)
        cells = [cv.resize(np.dstack((frames[n][y:y+h, x:x+w], a)), (round(2.276*w), round(2.276*h)))
                 for n in indices]
        put(round(231.5 + x*2.276), round(516.7 + y*2.276), cells, 1, delay)

    # In the upper pan the broken-off planks dip beneath the surface.
    for x, y, w, h in [(398, 435, 81, 52), (754, 350, 95, 56)]:
        img = ground[y:y+h, x:x+w]
        v, u = np.indices((h, w), dtype=np.float32)
        ramp = np.clip(np.minimum(np.minimum(u, w-1-u), np.minimum(v, h-1-v)) / 9, 0, 1)
        cells = []
        for dy in (0, 2, -1):
            part = cv.remap(img, u, v - dy*ramp, cv.INTER_LINEAR)
            part[:, :, 3] = np.uint8(255 * ramp)
            cells.append(part)
        put(x, y, cells, 1, 22)


def _water_shadow(put):
    # JP s3 651..662 s. The shadow rolls east, then the water remains
    # clear for several seconds. Sample brightness only, above the cast.
    samples = np.stack([f[40:142, 30:254].mean(2, dtype=np.float32)
                        for f in _frames(3, 19530, 23, 15)])
    clear = samples.max(0)
    light = cv.GaussianBlur(clear, (0, 0), 6)
    y, x = np.indices(light.shape)
    edge = np.clip(np.minimum(np.minimum(x, 223 - x), np.minimum(y, 101 - y)) / 17, 0, 1)
    phases = []
    for i, sample in enumerate(samples):
        shade = cv.GaussianBlur(clear - sample, (0, 0), 6)
        fade = min(1, i / 2, (len(samples) - 1 - i) / 2)
        alpha = np.clip((shade - 4) / np.maximum(light, 35), 0, .5) * edge * fade
        phases.append(_rgba((6, 11, 25), cv.resize(alpha * 255, (510, 232))))
    put(300, 608, phases, 3, 30)


def _margins(slot, ground, put):
    # The recovered 633 px portrait is just short of the 640 px client view.
    # Extend edge texture through the gutter without changing any native tile.
    end = {0: 1243, 2: 1039, 3: 865, 4: 1126, 6: 865, 7: 865, 8: 865,
           9: 865, 12: 865, 13: 865, 14: 865, 16: 865, 18: 865}.get(slot)
    if end is not None:
        put(end - 2, 232, [ground[232:, end-14:end-2][:, ::-1].copy()], 1)
    # The lowered views end just above the textbox. Cover the trim at its edge.
    bottom = {6: 1046, 7: 1620, 13: 1327, 15: 1452, 17: 1116, 18: 1047}.get(slot)
    if bottom:
        part = ground[bottom-67:bottom-3, 232:, :][::-1].copy()
        if end:
            part[:, end-234:end-222] = part[:, end-246:end-234][:, ::-1]
        put(232, bottom-3, [part], 1)


def build(key, ground, put):
    slot = int(key.split(":")[1])
    require(key in TARGETS, f"Unknown 817 field {key}")
    _margins(slot, ground, put)
    if slot in (0, 12):
        _fireflies(slot, put)
    elif slot in (2, 3, 4, 9, 10, 11, 13, 14, 15):
        x, y = {4: (283, 428), 10: (230, 465), 15: (230, 331)}.get(slot, (230, 320))
        put(x, y, _light(slot == 11), 1, 18 if slot == 11 else 22)
        if slot == 15:
            put(230, 570, _light(False), 1, 25)
    else:
        if slot in (5, 16, 17):
            _laundry(slot, ground, put)
        if slot == 7:
            _driftwood(ground, put)
            _water_shadow(put)
        banks = {
            5: [(427, 619), (694, 856)], 6: [(387, 675)],
            7: [(478, 1023), (670, 1144)], 8: [(361, 772)],
            16: [(357, 378), (582, 829)], 17: [(760, 399)], 18: [(382, 675)],
        }
        for i, (x, y) in enumerate(banks[slot]):
            put(x - 176, y - 152, _cloud(), 3, 18 + 3*i)
