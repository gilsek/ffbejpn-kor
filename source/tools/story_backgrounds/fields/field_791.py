"""791 — original field chips, moving waterfall and foreground silhouettes."""

from pathlib import Path

import cv2 as cv
import numpy as np

from story_backgrounds.field_layers import foreground, native_frames


# Left, top, right and bottom exposed by the 640 x 1136 camera around the
# source crops. Only continue the narrow outer seams. The manor, cave floor
# and corridor cutouts have genuine black space in the recording.
_RIMS = {
    0: (4, 4, 4, 18), 1: (2, 1, 6, 21), 2: (3, 0, 5, 28),
    3: (4, 4, 4, 18), 4: (4, 4, 6, 27), 5: (2, 4, 6, 29),
    6: (3, 0, 6, 0), 8: (3, 0, 0, 0), 9: (4, 4, 4, 26),
    10: (4, 4, 4, 0), 11: (4, 4, 4, 26), 12: (2, 4, 6, 26),
    13: (2, 4, 6, 18), 15: (2, 0, 6, 30),
    16: (2, 4, 6, 28), 17: (2, 0, 6, 18), 18: (2, 0, 6, 31),
    20: (2, 0, 6, 16), 21: (0, 0, 6, 20),
}
TARGETS = {f"29791100.cpk:{slot}" for slot in {*_RIMS, 7, 14}}
# Keep the original camera and actor positions at the south ends of the
# flashback, gate, white corridor and canyon. Only the hidden panel needs
# extra map rows. The painted area and all existing tile indices stay put.
EXTRA_ROWS = {f"29791100.cpk:{slot}": rows for slot, rows in [(0, 40), (16, 1), (18, 1), (20, 3), (21, 23)]}
SLASH_BLACK = (548, 2192)
SLASH_RED = (548, 3352)
EN_VIDEO = Path(__file__).resolve().parents[3] / "build/out/story_reconstruct/791/videos/en_full_BWRDvsWKoew.mp4"


def event_height(slot, height):
    """Mirror the field extension in every event.bin built from the stock map."""
    return height + EXTRA_ROWS.get(f"29791100.cpk:{slot}", 0)


def _rim(ground, slot, put):
    x, y, w, h = cv.boundingRect(cv.inRange(ground[..., :3], (0, 0, 0), (3, 3, 3)) ^ 255)
    left, top, right, bottom = (min(a, b) for a, b in zip(
        _RIMS[slot], (x, y, ground.shape[1] - x - w, ground.shape[0] - y - h)))
    if not any((left, top, right, bottom)):
        return
    art = cv.copyMakeBorder(ground[y:y+h, x:x+w], top, bottom, left, right, cv.BORDER_REFLECT)
    # The north crops in 0506, 0603 and 0806 are narrower than the rest
    # of each map. In the hall the outer columns even repeat the floor
    # above the black gap (EN 1767.3). Continue each row from the inside.
    start = 0
    if slot in (12, 15, 20):
        end, west, east = (858, 241, 858) if slot == 20 else (332, 239, 860)
        start = end - y
        rows = art[:top+start]
        lw, rw = west - (x-left), (x+w+right) - east
        rows[:, :lw] = rows[:, lw:2*lw][:, ::-1]
        rows[:, -rw:] = rows[:, -2*rw:-rw][:, ::-1]
        put(x-left, y, [rows[top:, :lw]], 1)
        put(east, y, [rows[top:, -rw:]], 1)
    if left:
        put(x-left, y+start, [art[top+start:top+h, :left]], 1)
    if right:
        put(x+w, y+start, [art[top+start:top+h, left+w:]], 1)
    if top:
        put(x-left, y-top, [art[:top]], 1)
    if bottom:
        # The northbound ride occupies x=58..697 below the old map. The
        # southern dialogue camera only sees the sand to its east.
        start_x = max(x-left, 698) if slot == 21 else x-left
        if start_x < x+w+right:
            put(start_x, y+h, [art[top+h:, start_x-(x-left):]], 1)


def canteen_chip(y):
    """Use the same JP tableware in the two different canteen scenes."""
    return native_frames(
        "845010100.cpk", "mapchip_0004_101.png",
        "9c7c8d105895029eaea9384c6425bc97918f8f6f96762c11d9a4f35e6badedd1",
        [638, y, 58, 58, 0, 0, 0],
    )[0]


def pose_cutout(frame, x, y, contour):
    """Keep the original 402px recording's pixels inside a traced outline."""
    cell = frame[y:y + 58, x:x + 58]
    mask = np.zeros((58, 58), np.uint8)
    cv.fillPoly(mask, [np.asarray(contour, np.int32) - (x, y)], 255, lineType=cv.LINE_AA)
    art = np.dstack((cell[..., ::-1], mask))
    art[mask == 0] = 0
    return art


def _waterfall(ground, put, slot):
    # The cliff already contains the blue night-time waterfall. Apply only
    # the changing opacity of the JP cascade, preserving the original mean
    # exposure and its feathered lower edge. EN 14–17 s changes every 6/30 s.
    frames = native_frames(
        "112011200.cpk", "mapchip_0027_501.png",
        "eef04a7bfb26644126323fca7c98c611278b9b229af1140002fa15df6cfe9bd1",
        [464, 348, 58, 348, 1, 4, 20],
    )
    # Before the slash the water begins below an overhang and runs out
    # higher on the snow. Keep the lip and the soldiers' path untouched.
    x, y, height = (496, 262, 232) if slot == 0 else (406, 232, 348)
    base = ground[y:y + height, x:x + 58]
    alpha = np.stack([frame[..., 3] for frame in frames]).astype(np.float32)
    changes = (alpha - alpha.mean(axis=0)) * 0.5
    art = []
    for delta in changes:
        if slot == 0:
            delta = cv.resize(delta, (58, height), interpolation=cv.INTER_AREA)
            delta[:8] *= np.linspace(0, 1, 8, dtype=np.float32)[:, None]
        frame = base.copy()
        frame[..., :3] = np.clip(np.rint(base[..., :3] + delta[..., None]), 0, 255)
        art.append(frame)
    put(x, y, art, 1, delay=12)


def _field_frames(*times, height=448):
    cap = cv.VideoCapture(str(EN_VIDEO), cv.CAP_FFMPEG, [cv.CAP_PROP_N_THREADS, 1])
    try:
        frames = []
        for t in times:
            cap.set(cv.CAP_PROP_POS_FRAMES, round(t * cap.get(cv.CAP_PROP_FPS)))
            ok, image = cap.read()
            if not ok or image.shape[:2] != (720, 1280):
                raise ValueError(f"Missing 791 field frame at {t}s in {EN_VIDEO}")
            frames.append(cv.cvtColor(image[1:1+height, 439:841], cv.COLOR_BGR2RGB))
        return frames
    finally:
        cap.release()


def _summit(ground, put):
    """Fit the full EN east-then-north pan inside the existing 24-tile map."""
    # The first and last EN viewports start at (230, 228) and (815, -23).
    # Use the unused west and south margins, moving both the field and its
    # cast by (-64, 23). Keep the source pixels, including the black cliff.
    base = cv.copyMakeBorder(ground[:1346, 232:], 23, 18, 2, 64, cv.BORDER_REFLECT)
    base[:, -64:] = (0, 0, 0, 255)
    # EN 1075.6: the original frame extends past the north and east edges.
    # Continue adjacent shadow and dark water through the two controls.
    shot, = _field_frames(1075.6)
    shadow = np.pad(shot[61:106, 1:52], ((30, 0), (0, 51), (0, 0)), mode="symmetric")
    y, x = np.ogrid[:75, :102]
    weight = (np.clip((102-x)/10, 0, 1) * np.clip((75-y)/16, 0, 1))[..., None]
    window = shot[:75, :102]
    window[:] = np.rint(window * (1-weight) + shadow * weight)
    water = np.pad(shot[2:32, 321:349], ((0, 36), (0, 35), (0, 0)), mode="symmetric")
    y, x = np.ogrid[:66, :63]
    weight = (np.clip((x-2)/10, 0, 1) * np.clip((66-y)/9, 0, 1))[..., None]
    window = shot[:66, -63:]
    window[:] = np.rint(window * (1-weight) + water * weight)
    shot[:2] = shot[3:1:-1]
    shot[:, -1] = shot[:, -2]
    edge = cv.resize(shot, (640, 713), interpolation=cv.INTER_CUBIC)
    y, x = np.ogrid[:713, :640]
    view = base[:713, 585:1225, :3]
    depth = cv.distanceTransform((view.max(axis=2) > 3).astype(np.uint8), cv.DIST_L2, 5)
    north = np.clip((105-y)/16, 0, 1) * np.clip((x+1.4*y-36)/40, 0, 1)
    north *= np.maximum(np.clip((46-y)/23, 0, 1), np.clip(1-depth/14, 0, 1))
    east = np.clip((x-547)/30, 0, 1) * np.clip((307-y)/30, 0, 1)
    alpha = np.maximum(north, east)[..., None]
    view[:] = np.rint(view * (1-alpha) + edge * alpha)
    base[:, -1] = base[:, -2]
    put(166, 0, [base], 1)


def _western_cliff(ground, put):
    """Restore the west end of the 0808 pan. The repeated dunes match two different camera positions."""
    west, pan = _field_frames(1900.1, 1924.8)

    # A 97 px horizontal pan reveals the sand behind Ryuka and the upper
    # right corner behind the pause button. Skip is excluded by the mask.
    west[230:366, 155:258] = pan[230:366, 58:161]
    west[:142, 314:393] = pan[:142, 217:296]
    rgb = cv.resize(west[3:445, 2:368], (582, 702), interpolation=cv.INTER_CUBIC)

    def mask(points):
        inside = np.zeros(rgb.shape[:2], np.uint8)
        cv.fillPoly(inside, [np.asarray(points, np.int32)], 255)
        return np.minimum(1, cv.distanceTransform(inside, cv.DIST_L2, 5) / 22)

    # Reuse the higher-resolution shadow and ripples where their crests
    # align in the existing map. Keep the stones and cliff from the footage.
    for x, y, outline in [
        (522, 227, [(0, 239), (157, 239), (185, 284), (169, 421), (234, 542), (206, 687), (0, 687)]),
        (580, 168, [(423, 120), (534, 91), (581, 104), (581, 700), (365, 700),
                    (419, 532), (343, 527), (388, 411), (367, 355), (405, 306)]),
    ]:
        weight = mask(outline)[..., None]
        rgb[:] = np.rint(rgb * (1 - weight) + ground[y:y+702, x:x+582, :3] * weight)
    alpha = mask([(0, 100), (149, 100), (149, 0), (580, 0), (567, 154),
                  (530, 253), (525, 349), (491, 467), (473, 700), (0, 700)])
    put(232, 462, [np.dstack((rgb, np.rint(alpha * 255).astype(np.uint8)))], 1)


def _northern_cliff(put):
    """EN 2052..2058. Preserve the 557-pixel pan across the repeating dunes."""
    last, mid, first = _field_frames(2058.2, 2054.0, 2052.1, height=696)
    # The camera has moved 185 px by the middle shot. The rider's starting
    # area is then empty, including the tuft of shadow under Est's feet.
    y, x = np.ogrid[:180, :191]
    weight = np.clip(np.minimum(np.minimum(y, 179-y), np.minimum(x, 190-x))/10, 0, 1)[..., None]
    rider = first[211:391, 120:311]
    rider[:] = np.rint(rider * (1-weight) + mid[396:576, 120:311] * weight)

    # Continue only the adjacent rock under the two recording controls.
    y, x = np.ogrid[:68, :106]
    weight = (np.clip((68-y)/10, 0, 1) * np.clip((106-x)/10, 0, 1))[..., None]
    west = np.pad(last[61:95, :106], ((34, 0), (0, 0), (0, 0)), mode="symmetric")
    last[:68, :106] = np.rint(last[:68, :106] * (1-weight) + west * weight)
    y, x = np.ogrid[:68, :63]
    weight = (np.clip((68-y)/10, 0, 1) * np.clip(x/10, 0, 1))[..., None]
    east = np.pad(last[61:95, -63:], ((34, 0), (0, 0), (0, 0)), mode="symmetric")
    last[:68, -63:] = np.rint(last[:68, -63:] * (1-weight) + east * weight)

    # Overlap below the controls in the first shot. The outer two columns
    # and the last 18 rows of the viewport fall in the recording's border.
    weight = np.linspace(0, 1, 28)[:, None, None]
    first[100:128] = np.rint(last[657:685] * (1-weight) + first[100:128] * weight)
    rgb = np.vstack((last[:657], first[100:]))
    # The source viewport already contains valid sand through its last row.
    # Reflect only the two side columns. Reflecting the bottom repeats a dune
    # band and creates a visible horizontal seam in the appended map.
    rgb = cv.copyMakeBorder(rgb[:, 2:-2], 0, 0, 2, 2, cv.BORDER_REFLECT)
    art = cv.cvtColor(cv.resize(rgb, (640, 2023), interpolation=cv.INTER_CUBIC), cv.COLOR_RGB2RGBA)
    put(58, 1604, [art], 1)

    # Trace the path under the rock arch. The head passes behind its centre
    # first and the lower corners occlude the last edges of Est's saddle.
    x, y, chip = foreground(art, [
        (226, 287), (430, 287), (430, 456), (392, 446), (364, 423),
        (352, 441), (341, 491), (330, 502), (320, 478), (303, 469),
        (291, 475), (280, 502), (270, 519), (249, 524), (226, 544),
    ])
    put(58+x, 1604+y, [chip], 3)


def build(key, ground, put):
    def front(*points):
        x, y, art = foreground(ground, points)
        put(x, y, [art], 3)

    slot = int(key.split(":")[1])
    if slot in _RIMS:
        _rim(ground, slot, put)
    if slot in (0, 1):
        _waterfall(ground, put, slot)
    if slot == 0:
        # The slash is a hard cut, with no terrain beneath either colour.
        for (cx, cy), red in [(SLASH_BLACK, 0), (SLASH_RED, 255)]:
            panel = np.full((1136, 640, 4), (red, 0, 0, 255), np.uint8)
            put(cx-320, cy-568, [panel], 1)
    elif key == "29791100.cpk:2":
        # Both arrivals start behind the lip and emerge feet first.
        # Leave room above it for the two pairs of eyes at EN 91..95.
        front((463, 437), (638, 437), (638, 553),
              (578, 550), (522, 550), (463, 553))
    elif key == "29791100.cpk:4":
        # EN 831 s. Cover just the seated soldiers' feet with the table
        # edges. The 0201 cup ends at x=579 and the lower plate starts at y=1174.
        front((580, 570), (641, 570), (641, 602), (580, 602))
        front((543, 1150), (603, 1150), (603, 1172), (543, 1172))
    elif key == "29791100.cpk:6":
        # EN 1117.0..1117.6: the commander crosses behind the desktop
        # and lamp before rounding the right corner into the aisle.
        front((506, 451), (660, 451), (660, 407), (606, 376),
              (610, 369), (672, 404), (672, 451), (712, 451),
              (719, 463), (719, 506), (506, 506))
    elif key == "29791100.cpk:7":
        # Upper landing and the left-hand stair return. Leave the walkways
        # above the top rails unobscured, including the gaps by the finials.
        front((596, 667), (609, 653), (622, 667), (622, 675),
              (828, 675), (828, 667), (842, 653), (856, 667),
              (856, 757), (596, 757))
        front((292, 1139), (521, 1139), (521, 1131), (536, 1117),
              (549, 1131), (549, 1222), (292, 1222))
        # The maid crosses behind two ivy-covered columns on her way out.
        front((816, 1177), (823, 1159), (841, 1152), (858, 1168),
              (870, 1175), (870, 1340), (814, 1340))
        front((873, 1227), (888, 1210), (904, 1212), (915, 1231),
              (928, 1234), (928, 1368), (873, 1368))
        front((788, 1368), (802, 1350), (815, 1368), (815, 1371),
              (1217, 1371), (1217, 1368), (1231, 1350), (1244, 1368),
              (1244, 1462), (788, 1462))
    elif key == "29791100.cpk:8":
        # The eastward pan in 0306 exposes a three-pixel notch at x=879.
        put(879, 338, [ground[338:442, 876:879][:, ::-1].copy()], 1)
    elif key == "29791100.cpk:9":
        # EN 638..640: the cliff and the black mouth hide both arrivals.
        front((473, 228), (655, 228), (655, 516),
              (603, 514), (549, 513), (473, 516))
    elif key == "29791100.cpk:10":
        # The child enters from below the near rock lip (EN 783.3 s).
        # Mask the space below it until her feet have crossed the edge.
        front((520, 1035), (554, 1043), (581, 1049), (602, 1057),
              (630, 1073), (630, 1155), (520, 1155))
    elif key == "29791100.cpk:14":
        _summit(ground, put)
    elif key == "29791100.cpk:21":
        _western_cliff(ground, put)
        _northern_cliff(put)
