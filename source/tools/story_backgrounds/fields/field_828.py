"""Episode 828. Registration, recovered exhibits and original field objects."""

from functools import lru_cache
from hashlib import sha256
from io import BytesIO
from pathlib import Path

import cv2 as cv
import numpy as np
from PIL import Image

from story_backgrounds.field_layers import foreground, native_frames
from story_backgrounds.place_v028 import O, content_box, mb, read_map
from story_backgrounds.stock_windows import WINDOWS


MAP = "29828100.cpk"
# These maps were flattened with 232 px of unused space at the top. Their last
# camera centres would otherwise be clamped at map_height - 568. stage_828.json
# translates the camera AND the actors, including the common well detour.
LIFT = {8: 188, 9: 188, 11: 188, 12: 188, 13: 156, 14: 156}
# Groups are native object indices. The two overlapping smoke wisps on the
# right share one clock and must be composited together.
WORKS = {1: ((0,), (1,), (31,), (33,)),
         2: ((23,), (24,), (52,), (53,), (54, 64), (56,), (66,)),
         5: ((195,),)}
TARGETS = {f"{MAP}:{slot}" for slot in (0, 6, 7, 10, 18, *WORKS, *LIFT)}


@lru_cache(maxsize=1)
def _workshop():
    path = mb.ebc.DEFAULT_JP_PACK / "121010300.cpk"
    if sha256(path.read_bytes()).hexdigest() != "b80a3171e174ecf34fa2ed44e188d9fa559d07b9ddab42df681a33d89a500adc":
        raise ValueError("Unexpected workshop source")
    doc, raw, sheets = read_map(path)
    sheets[10000], = native_frames(
        "map_common.cpk", "map_obj_basic.png",
        "164b157a0f9295433580a45e5ec38f27c775b091a7977e595ccdc078d8beb86e",
        [0, 0, 986, 986, 0, 0, 0])
    names = {cid: (name, sha256(raw[name]).hexdigest()) for cid, name in doc["chips"]}
    return {s["map_id"]: s for s in doc["submaps"]}, sheets, names


def _crop(sm, sheets, rect, moving):
    """Render just the affected JP pixels in the stock window's draw order."""
    x, y, r, b = rect
    image = Image.new("RGBA", (r-x, b-y))
    for z, layer in enumerate([sm["base_layer"], *sm["layers"]], -1):
        if layer:
            for ty in range(y//58, (b+57)//58):
                for tx in range(x//58, (r+57)//58):
                    cid, tile = layer[ty*sm["w"]+tx]
                    if cid not in sheets or tile < 0:
                        continue
                    sy, sx = divmod(tile, 17)
                    chip = sheets[cid][sy*58:sy*58+58, sx*58:sx*58+58]
                    image.alpha_composite(Image.fromarray(chip), (tx*58-x, ty*58-y))
        for i, obj in enumerate(sm["objs"]):
            if not obj["has_img"] or obj["z_layer"] != z:
                continue
            px, py, w, h = (obj[k] for k in ("px", "py", "pw", "ph"))
            if px >= r or py >= b or px+w <= x or py+h <= y:
                continue
            sx, sy = obj["sx"], obj["sy"]
            chip = moving.get(i, sheets[obj["chip_id"]][sy:sy+h, sx:sx+w])
            if obj["alpha_pct"] < 100:
                chip = chip.copy()
                chip[:, :, 3] = chip[:, :, 3].astype(np.float32) * (obj["alpha_pct"]/100)
            image.alpha_composite(Image.fromarray(chip), (px-x, py-y))
    return np.asarray(Image.alpha_composite(Image.new("RGBA", image.size, "black"), image))


def _works(slot, ground, put):
    maps, sheets, names = _workshop()
    window = WINDOWS[MAP][slot]
    sm = maps[window.native]
    if slot == 5:
        # The mine uses the workshop wall but moves the cart beside the
        # left rail. Its right wheel is visible at the edge in 0401/0405.
        cart = sm["objs"][125]
        x, y, w, h = (cart[k] for k in ("sx", "sy", "pw", "ph"))
        put(115, 482, [sheets[cart["chip_id"]][y:y+h, x:x+w]], 1)
    for group in WORKS[slot]:
        props = {i: sm["objs"][i] for i in group}
        x = min(o["px"] for o in props.values())
        y = min(o["py"] for o in props.values())
        r = max(o["px"]+o["pw"] for o in props.values())
        b = max(o["py"]+o["ph"] for o in props.values())
        (mode, count, delay), = {(o["b1"], o["b2"], o["b3"]) for o in props.values()}
        phases = {i: native_frames(window.cpk, *names[o["chip_id"]],
                                   [o["sx"], o["sy"], o["pw"], o["ph"], mode, count, delay])
                  for i, o in props.items()}
        frames = [_crop(sm, sheets, (x, y, r, b), {i: a[n] for i, a in phases.items()})
                  for n in range(count)]
        px, py = x-window.dx, y-window.dy
        if not np.array_equal(ground[py:py+b-y, px:px+r-x], frames[0]):
            raise ValueError(f"Workshop registration changed: {slot} {group}")
        if mode == 2:
            frames += frames[-2:0:-1]
        put(px, py, frames, 1, delay)


def work_props():
    """Native table states before and after line 4. Keep the map's 1:1 scale."""
    maps, sheets, names = _workshop()
    window = WINDOWS[MAP][1]
    sm = maps[window.native]

    def item(cid, x, y, size=58):
        art, = native_frames(window.cpk, *names[cid], [x, y, size, size, 0, 0, 0])
        return Image.fromarray(art)

    # Omit the L2 anvil. In 0107 the L1 stools are also absent.
    table = dict(sm, layers=sm["layers"][:2])
    floor = dict(sm, layers=sm["layers"][:1])
    base = Image.fromarray(_crop(table, sheets, (290, 1160, 580, 1392), {}))
    base.alpha_composite(item(20014, 754, 754), (25, 64))
    plan = item(20012, 754, 290, 116)
    atlas = Image.new("RGBA", (580, 580))
    atlas.paste(plan, (0, 0))  # 0607 uses this plan alone.
    atlas.paste(base, (0, 348))
    papers = base.copy()
    papers.alpha_composite(item(20014, 406, 464), (110, 21))
    papers.alpha_composite(item(20014, 754, 406), (170, 21))
    atlas.paste(papers, (290, 348))
    base.paste(Image.fromarray(_crop(floor, sheets, (290, 1334, 580, 1392), {})), (0, 174))
    atlas.paste(base, (0, 116))
    base.alpha_composite(plan, (150, 17))
    atlas.paste(base, (290, 116))
    return np.asarray(atlas)


def _lift(ground, put, dy):
    x, y, w, h = content_box(ground)
    if y < dy or y+h+dy > len(ground) or not np.all(ground[:, :, 3] == 255):
        raise ValueError("828 camera registration requires opaque, unused map margins")
    # Include the black strip immediately below the art to cover its old tail.
    put(x, y-dy, [ground[y:y+h+dy, x:x+w].copy()], 1)


def _exhibits(put):
    # The registered delivery retained the pictures before the empty-gallery
    # variant replaced them. Keep the current walls and frames outside the insets.
    raw = (O / "extra/828_sm00_exhibits.png").read_bytes()
    if sha256(raw).hexdigest() != "2c3b156c9bf0f0010047d7c5ae54af98344d0873ac481f4b27e5a7d9865c7489":
        raise ValueError("Unexpected 828 exhibition source")
    art = np.asarray(Image.open(BytesIO(raw)).convert("RGBA"))
    for x, y, right, bottom in ((242, 443, 303, 562), (646, 389, 801, 591),
                                (1237, 446, 1374, 564), (1718, 445, 1858, 563)):
        put(x, y, [art[y-237:bottom-237, x-242:right-242].copy()], 1)


def _harbour(ground, put):
    # JP s3 657.6..663.6s: registered repeat is 116 px at (232,274).
    # Keep the two hulls, stairs, ladder, pier and awning out of the water.
    waves = native_frames("113010500.cpk", "mapchip_0037_501.png",
                          "be1cdafbc91df174b4995c0d6b253b6f21db8280d42452e9bb7f89d394abf100",
                          [0, 696, 232, 232, 2, 4, 30])
    for y, b, width in ((232, 982, 232), (982, 1713, 58)):
        shore = ground[y:b, 232:232+width, :3].astype(np.int16)
        red, green, blue = shore.transpose(2, 0, 1)
        mask = (blue > green+14) & (green > red+16) & (blue > 70)
        phases = []
        for wave in waves:
            frame = wave[(np.arange(y, b)-274) % 116, :width].copy()
            frame[~mask] = 0
            phases.append(frame)
        put(232, y, phases, 1, 46)
    # The red-vested resident stands behind the top edge of the canopy.
    x, y, awning = foreground(ground, [(580, 423), (624, 428), (670, 423), (687, 424),
                                       (687, 454), (580, 454)])
    put(x, y, [awning], 3)


def _camp(ground, put):
    # JP s3 816.3..818.4s. Same wood pile and curling plume as the native
    # camp, but here an iron kettle hangs over the flames. Keep its silhouette.
    def sequence(layout):
        return native_frames("151010200.cpk", "mapchip_0097_501.png",
                             "7fa63e43fb3a4c24ca0486bd32a2ec22e837182b76d22235c7be6aa74e8266ce",
                             layout)

    # The registered still contains the phase-2 bend of the plume. Its smoke
    # is neutral all the way to the pot, without the yellow cast of open fire.
    smoke = sequence([0, 0, 116, 290, 1, 4, 12])
    base = ground[628:918, 1399:1515].astype(np.float32)
    coverage = [cv.GaussianBlur(f[:, :, 3].astype(np.float32), (13, 13), 2.2)[:, :, None]
                * (0.69/255) for f in smoke]
    clear = (base[:, :, :3] - 255*coverage[2]) / (1-coverage[2])
    phases = []
    for alpha in coverage:
        frame = base.copy()
        frame[:, :, :3] = clear*(1-alpha) + 255*alpha
        phases.append(np.clip(np.rint(frame), 0, 255).astype(np.uint8))
    put(1399, 628, phases, 1, 12)

    # The still averages the flame phases. Restore the native differences
    # below the pot only, retaining the original wood and stand.
    flames = sequence([0, 812, 174, 174, 1, 4, 12])
    base = ground[940:1022, 1373:1481]
    heat = []
    for art in flames:
        crop = art[71:153, 24:132]
        rgba = np.asarray(Image.alpha_composite(Image.fromarray(base), Image.fromarray(crop)))
        heat.append(cv.GaussianBlur(rgba[:, :, :3].astype(np.float32), (5, 5), 1.25))
    mean = np.mean(heat, axis=0)
    edge = np.zeros(base.shape[:2], np.float32)
    cv.fillPoly(edge, [np.array([(9, 14), (27, 14), (64, 14), (84, 9), (96, 24),
                                 (99, 49), (77, 65), (20, 64), (11, 51)])], 1)
    edge = cv.GaussianBlur(edge, (17, 17), 4)[:, :, None]
    phases = []
    for rgb in heat:
        frame = base.copy()
        frame[:, :, :3] = np.clip(np.rint(base[:, :, :3]+edge*(rgb-mean)), 0, 255)
        phases.append(frame)
    put(1373, 940, phases, 1, 12)


def _forest(ground, put):
    # JP s3 859.6..862.8 and 925.2s. Trace the overhanging crown and near
    # shrub. The gap on the left exposes Falma's head and back, not her feet.
    x, y, leaves = foreground(ground, [
        (640, 1800), (670, 1772), (697, 1758), (718, 1735), (738, 1723),
        (772, 1704), (770, 1673), (786, 1636), (971, 1635), (1019, 1654),
        (1034, 1673), (1028, 1690), (1036, 1704), (1017, 1718), (1022, 1734),
        (994, 1742), (974, 1741), (950, 1750), (926, 1744), (917, 1773),
        (920, 1803), (926, 1849), (700, 1851),
    ])
    put(x, y, [leaves], 3)


_VORTEX_OFFSETS = (3, 5, 7, 9, 11, 13, 15, 18, 20, 22, 24, 26, 28, 30)


def _vortex_frames():
    # JP s8 at 30 fps, frames 16685..16712. The text box has closed and the
    # fade has not started. Frame 16714 repeats 16685, one complete revolution.
    source = Path(__file__).resolve().parents[3] / "build/out/story_reconstruct/828/videos/jp_s8_kgR5GQ-e0h4.mp4"
    if sha256(source.read_bytes()).hexdigest() != "19b8064b22274bd46e1be7fff19f8057d0e1a55cacb1eddd75798c8b1afcdd5e":
        raise ValueError("Unexpected JP 828 wind source")
    cap = cv.VideoCapture(str(source), cv.CAP_FFMPEG, [cv.CAP_PROP_N_THREADS, 1])
    try:
        if not cap.isOpened() or abs(cap.get(cv.CAP_PROP_FPS)-30) > .01:
            raise ValueError("Missing JP 828 wind video or unexpected frame rate")
        cap.set(cv.CAP_PROP_POS_FRAMES, 16682)
        source_frames = []
        for _ in range(31):
            ok, frame = cap.read()
            if not ok:
                raise ValueError("Incomplete JP 828 wind sequence")
            source_frames.append(frame[:480, 289:569].copy())
    finally:
        cap.release()

    mask = np.zeros((480, 280), np.float32)
    cv.ellipse(mask, (138, 204), (23, 38), 0, 0, 360, 1, -1)
    alpha = np.minimum(1, cv.GaussianBlur(mask, (45, 45), 8)*1.5)[:, :, None]
    phases = []
    for i in _VORTEX_OFFSETS:
        frame = source_frames[i].copy()
        # The wind moves upwards. Recover the area behind the separate actor
        # from the same streaks lower in the image two frames earlier.
        old = source_frames[i-2]
        # Correlate the streaks across the region immediately below the sprite.
        sample = frame[238:317, 116:163]
        bank = old[336:477, 116:163]
        score = cv.matchTemplate(bank, sample, cv.TM_CCOEFF_NORMED)
        dy = 98 + cv.minMaxLoc(score)[3][1]
        a = alpha[138:268]
        frame[138:268] = np.rint((1-a)*frame[138:268] + a*old[138+dy:268+dy])
        phases.append(cv.cvtColor(cv.resize(frame, (640, 1136), interpolation=cv.INTER_LINEAR),
                                  cv.COLOR_BGR2RGBA))
    return phases


def build(key, ground, put):
    slot = int(key.split(":")[1])
    if slot in LIFT:
        _lift(ground, put, LIFT[slot])
    elif slot in WORKS:
        _works(slot, ground, put)
    elif slot == 0:
        _exhibits(put)
    elif slot == 6:
        # Nagflar stands behind the shop counter. Leave the customer in front.
        x, y, counter = foreground(ground, [(662, 764), (815, 764), (815, 797), (662, 797)])
        put(x, y, [counter], 3)
    elif slot == 7:
        _harbour(ground, put)
    elif slot == 10:
        _forest(ground, put)
        _camp(ground, put)
    elif slot == 18:
        # The 14 phases share one interval throughout the map. At 60 Hz,
        # 5 ticks minimizes the worst cycle error across the measured 80-tick
        # (lines 5 and 7) and 56-tick (line 6) scrolls.
        put(230, 193, _vortex_frames(), 1, 5)
    else:
        raise ValueError(f"Unsupported 828 field {key}")
