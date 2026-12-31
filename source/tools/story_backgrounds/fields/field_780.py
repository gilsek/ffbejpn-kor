"""Native details and foreground for Where Destinies Intersect (29780100)."""
import cv2 as cv
import numpy as np
from PIL import Image

from story_backgrounds.field_layers import foreground, native_frames

# The EN compositor cropped both sides of some 720p shots. SubTester also
# exposes the bottom of the picture before and after the dialogue panel.
# Each run is the usable rectangle (exclusive ends), then the missing widths
# on the left, right and bottom. Allow a pixel for filtering at the sides.
# The stitched forest has a corrupt last column below its repaired NE corner.
# The old HUD masks also left three faded columns at each side of two maps.
_EDGES = {
    1: [(446, 232, 1088, 1421, 0, 13, 51)],
    5: [(731, 232, 1375, 1817, 0, 0, 53)],
    11: [(227, 195, 865, 1566, 5, 2, 0)],
    12: [(232, 229, 857, 1357, 9, 8, 39)],
    14: [(232, 232, 912, 307, 11, 8, 0),
         (232, 307, 911, 1297, 11, 9, 47)],
    15: [(235, 229, 851, 305, 12, 14, 0),
         (232, 305, 854, 1297, 9, 11, 43)],
    17: [(235, 214, 851, 305, 12, 14, 0),
         (232, 305, 854, 1780, 9, 11, 0),
         (235, 1780, 851, 1793, 12, 14, 0)],
}
TARGETS = {f"29780100.cpk:{slot}" for slot in (7, 8, *_EDGES)}


def _extend_edges(slot, ground, put):
    # Continue the nearest run of pixels without shifting the camera or actors.
    for x, y, right, bottom, left_pad, right_pad, down in _EDGES[slot]:
        tile = ground[y:bottom, x:right]
        if left_pad:
            put(x - left_pad, y, [tile[:, :left_pad][:, ::-1]], 1)
        if right_pad:
            side = tile[:, -right_pad:][:, ::-1].copy()
            if slot == 11:
                # Preserve the plant that projects beyond the stone wall.
                side[ground[y:bottom, right:right+right_pad, :3].any(axis=2)] = 0
            put(right, y, [side], 1)
        if down:
            foot = tile[-down:][::-1]
            if slot == 12:
                # Only the first ten rows clear the flowers at the altar.
                foot = np.pad(foot[:10], ((0, down-10), (0, 0), (0, 0)), mode="edge")
            foot = np.pad(foot, ((0, 0), (left_pad, right_pad), (0, 0)), mode="symmetric")
            put(x - left_pad, bottom, [foot], 1)


# Trace the visible boundary of the canopy, in map pixels. Only cover the
# approaches actually crossed by actors. All masks use the underlying art.
_RIVER = [
    (458, 913), (472, 925), (478, 925), (490, 935), (507, 943), (515, 951),
    (530, 956), (541, 956), (551, 951), (559, 953), (570, 957), (585, 967),
    (598, 967), (609, 964), (616, 960), (616, 1600), (458, 1600),
]
_WEST = [
    (232, 468), (349, 468), (335, 488), (327, 520), (326, 537), (334, 559),
    (340, 574), (341, 583), (329, 608), (322, 628), (329, 639), (359, 645),
    (366, 655), (393, 657), (397, 661), (397, 679), (411, 690), (414, 714),
    (425, 733), (427, 751), (419, 777), (232, 777),
]
_NORTH_WEST = [
    (304, 493), (322, 510), (336, 530), (365, 546), (376, 555), (387, 580),
    (396, 602), (397, 614), (390, 631), (383, 650), (373, 667), (365, 673),
    (334, 681), (304, 697),
]
_NORTH_EAST = [
    (805, 640), (785, 640), (782, 649), (762, 665), (760, 676), (753, 688),
    (753, 700), (743, 712), (747, 728), (752, 748), (761, 759), (774, 783),
    (787, 816), (805, 816),
]
_EXIT_WEST = [
    (306, 229), (351, 229), (358, 242), (369, 263), (367, 285), (354, 303),
    (331, 315), (316, 326), (306, 340),
]
_EXIT_EAST = [
    (756, 229), (752, 242), (750, 255), (756, 266), (755, 280), (763, 301),
    (770, 318), (783, 342), (797, 342), (797, 229),
]


def _lantern(put):
    # JP town, submap 16. The story crop starts four tiles in from the border.
    # Rebuild the wall behind the flame so the baked first phase never shines
    # through the other three. The shelf in front cuts across the bottom left.
    light = native_frames("550220100.cpk", "mapchip_0004_601.png",
                          "2640e5a8ca7b1d77d9df55fc23a93796e026ae979daf426ebca84c5286f445e7",
                          [0, 0, 174, 174, 1, 4, 10])
    wall, = native_frames("550220100.cpk", "mapchip_0173_002.png",
                          "34f32e87bb831c979afac5fa337b458943b7356735ea3de689612d4582c162f7",
                          [812, 290, 58, 174, 0, 0, 0])
    backdrop = Image.fromarray(np.tile(wall, (1, 3, 1)))
    frames = []
    for phase in light:
        frame = np.array(Image.alpha_composite(backdrop, Image.fromarray(phase)))
        frame[145:, :58] = 0
        frames.append(frame)
    put(638, 870, frames, 1, 10)


def _prism(ground, put, x, y, size, delay, *, mirror=False, baked=False, top=False):
    # mapchip_madam_102, JP mode 2: three unique phases, then back through
    # the middle phase. The field writer uses forward loops, so expand it.
    source = native_frames("550450100.cpk", "mapchip_madam_102.png",
                           "d481e74f3c19e0b889319816652889e1151d7269f01d1e28ef74ff37a5304e5e",
                           [0, 0 if top else 174, 174, 174, 2, 3, delay])
    frames = []
    for cell in source:
        image = Image.fromarray(cell[:, ::-1] if mirror else cell)
        frames.append(np.array(image.resize((size, size), Image.Resampling.BOX)))
    if baked:
        # The altar still has the dim phase on its pillars. Remove its
        # contribution from the translucent halo before replacing the light.
        base = ground[y:y+size, x:x+size, :3]
        cells = np.array(frames, np.float32)
        alpha = cells[:, :, :, 3:] / 255
        light = cells[:, :, :, :3] * alpha
        wall = np.clip((base - light[0]) / np.maximum(1 - alpha[0], 1/255), 0, 255)
        mask = np.max(alpha[:, :, :, 0], axis=0) > 0
        for frame, rgb in zip(frames, light + wall * (1 - alpha), strict=True):
            frame[mask, :3] = np.rint(rgb[mask]).astype(np.uint8)
            frame[mask, 3] = 255
    put(x, y, [*frames, frames[1]], 1, delay)


# Registered on the 58px grid of the west path (EN 1734 and 1925.6, after the
# group vacates the bend). Each run is column, row, first JP cell, width, height.
# The gate flashback in the middle of the same shot index is a different map.
_LAND = (
    (6, 2, 25, 1, 1), (11, 2, 188, 1, 1), (6, 3, 42, 2, 2), (5, 4, 230, 1, 1),
    (4, 5, 108, 4, 3), (4, 8, 159, 3, 1), (7, 8, 188, 1, 1),
    (4, 9, 208, 4, 2), (8, 3, 170, 4, 2), (8, 5, 170, 2, 2), (10, 5, 208, 3, 2),
    (8, 7, 170, 2, 2), (10, 7, 170, 1, 1), (11, 7, 1, 2, 1), (10, 8, 17, 3, 3),
    (8, 9, 172, 2, 2), (6, 11, 172, 2, 1), (7, 12, 190, 1, 1), (8, 11, 170, 2, 1),
    (8, 12, 187, 2, 1), (10, 11, 112, 2, 1), (12, 11, 70, 1, 1),
    (10, 12, 187, 1, 1), (11, 12, 130, 1, 1), (12, 12, 63, 1, 1),
    (7, 13, 175, 3, 1), (8, 14, 193, 2, 1), (10, 13, 72, 2, 2),
    (7, 15, 79, 1, 1), (8, 15, 6, 2, 2),
)
_LEAVES = (
    (5, 0, 57, 1, 1), (7, 0, 99, 1, 1), (8, 0, 108, 2, 1),
    (4, 1, 83, 2, 1), (3, 2, 57, 1, 1), (4, 2, 100, 2, 1), (2, 3, 93, 1, 1),
    (0, 2, 118, 1, 2), (0, 4, 145, 1, 1), (1, 4, 57, 1, 1), (2, 4, 110, 1, 1), (0, 5, 59, 2, 2),
    (1, 7, 74, 1, 1), (2, 7, 15, 2, 4), (0, 8, 131, 1, 1), (0, 9, 112, 1, 1), (1, 9, 118, 1, 1),
    (1, 10, 146, 1, 1), (3, 11, 74, 1, 1), (1, 12, 112, 1, 1), (2, 12, 118, 1, 1),
    (4, 11, 15, 2, 4), (1, 13, 134, 2, 1), (2, 14, 146, 1, 1),
    (4, 15, 163, 1, 1), (5, 15, 74, 1, 1), (4, 16, 130, 1, 2), (6, 16, 42, 2, 1), (2, 16, 134, 1, 1),
    (5, 17, 128, 1, 1), (7, 17, 74, 1, 1), (8, 17, 13, 2, 1), (10, 17, 75, 1, 1), (11, 18, 134, 1, 1),
    (10, 16, 28, 2, 1), (10, 15, 11, 2, 1), (12, 15, 23, 1, 1),
)
_SHADOW = (
    (6, 1, 199, 1, 1), (7, 1, 133, 1, 1), (10, 1, 132, 1, 1), (11, 1, 199, 1, 1), (12, 1, 133, 1, 1),
    (7, 2, 198, 2, 1), (9, 2, 202, 2, 1), (12, 2, 198, 1, 1),
    (3, 3, 182, 1, 1), (4, 3, 132, 1, 1), (5, 3, 200, 1, 1), (4, 4, 203, 1, 1), (3, 5, 183, 1, 2),
)

_ATLAS = {
    "001": "b78b3e1422e7517c7f95fab3ddb02f76123debc8b3133437246476ad6d269b44",
    "003": "b92e37c9ecff514c7c64d6820195637e51b15ac6b4f9b65ba6f862f225be71cd",
    "004": "dde237a797e20edaaf2a9cc72371dce4e0e63e3901a05b1698f22ed1cd68e89f",
}


def _tiles(sheet, runs):
    atlas, = native_frames("845010100.cpk", f"mapchip_0003_{sheet}.png", _ATLAS[sheet],
                           [0, 0, 986, 986, 0, 0, 0])
    art = np.zeros((19 * 58, 13 * 58, 4), np.float32)
    # An unregistered shadow tile is unknown, distinct from transparent sky.
    if sheet == "003":
        art[:, :, 3] = -1
    for col, row, cell, cols, rows in runs:
        x, y = col * 58, row * 58
        u, v = cell % 17 * 58, cell // 17 * 58
        w, h = cols * 58, rows * 58
        art[y:y+h, x:x+w] = atlas[v:v+h, u:u+w]
    # Grid origin (198, 224), filmed rectangle (232, 232)..(912, 1297).
    return art[8:1073, 34:714]


def _blend(dst, src, support):
    # Fade only along the outside of matched runs, never at internal tile joins.
    mask = np.pad(support.astype(np.uint8), 1)
    distance = cv.distanceTransform(mask, cv.DIST_L2, 5)[1:-1, 1:-1]
    return dst + (src - dst) * np.minimum(distance / 6, 1)[:, :, None]


def _west_path(ground, put):
    base = ground[232:1297, 232:912]
    original = base[:, :, :3].astype(np.float32)
    land = _tiles("001", _LAND)
    # Daylight JP soil -> the filmed dusk palette. Fit on aligned interior
    # samples, excluding the actor removal patch and both old corner repairs.
    tint = np.array([[.209, -.069, .081], [.085, .302, .105], [.110, .200, .222]], np.float32)
    soil = land[:, :, :3] @ tint + np.array([16.7, 17.6, 12.4], np.float32)
    out = _blend(original, soil, land[:, :, 3] > 235)

    # Preserve the local illumination on foliage and partially shaded ground.
    # Replace only the missing fine detail of the registered leaves and shadow.
    leaves = _tiles("004", _LEAVES)
    rgb = leaves[:, :, :3]
    opaque = (leaves[:, :, 3] > 238).astype(np.float32)
    weight = cv.GaussianBlur(opaque, (9, 9), 1.6)
    soft = cv.GaussianBlur(rgb * opaque[:, :, None], (9, 9), 1.6)
    detail = rgb - soft / np.maximum(weight[:, :, None], .001)
    out = _blend(out, original + detail, opaque)

    shadow = _tiles("003", _SHADOW)[:, :, 3]
    covered = (shadow >= 0).astype(np.float32)
    weight = cv.GaussianBlur(covered, (9, 9), 1.6)
    blurred = cv.GaussianBlur(shadow * covered, (9, 9), 1.6) / np.maximum(weight, .001)
    ratio = (255 - shadow) / (255 - blurred)
    out = _blend(out, original * ratio[:, :, None], covered)

    support = np.ones(base.shape[:2], np.uint8)
    support[:75, :175] = support[:75, -125:] = 0
    patch = base.copy()
    patch[:, :, :3] = np.clip(np.rint(_blend(original, out, support)), 0, 255).astype(np.uint8)
    # Trace the foreground on the restored terrain, before removing unchanged
    # pixels. The leaves on both sides of the entry must have the same detail.
    x, y, canopy = foreground(patch, [(u - 232, v - 232) for u, v in _WEST])
    # Pad from the restored path. Below the NE corner the right strip owns
    # column 911, so the two ground objects never compete for that column.
    restored = ground.copy()
    restored[232:1297, 232:912] = patch
    patch[75:, -1] = 0
    patch[np.all(patch == base, axis=2)] = 0
    put(232, 232, [patch], 1)
    put(232 + x, 232 + y, [canopy], 3)
    return restored


def build(key, ground, put):
    if key not in TARGETS:
        raise ValueError(f"Unexpected map {key}")
    slot = int(key.rsplit(":", 1)[1])
    if key == "29780100.cpk:7":
        _lantern(put)
    elif key == "29780100.cpk:8":
        x, y, art = foreground(ground, _RIVER)
        put(x, y, [art], 3)
    elif key == "29780100.cpk:11":
        # EN 1285..1288, before the dialogue panel hides the lower right
        # prism. Bright peaks every 20, 22 and 24 source frames at 30 fps.
        _prism(ground, put, 222, 804, 87, 10)
        _prism(ground, put, 785, 804, 87, 11, mirror=True)
        _prism(ground, put, 785, 1152, 87, 12, mirror=True)
        # EN 1360.8: the party passes under the lintel. Use the exact same
        # strip as _pack_gate in the two later scenes with a moving panel.
        x, y, art = foreground(ground, [(372, 157), (719, 157), (719, 254), (372, 254)])
        put(x, y, [art], 3)
    elif key == "29780100.cpk:12":
        # EN 1380..1383, 22 frames per cycle on all three smaller prisms.
        _prism(ground, put, 510, 292, 70, 11, baked=True, top=True)
        _prism(ground, put, 284, 748, 44, 11, baked=True)
        _prism(ground, put, 762, 748, 44, 11, mirror=True, baked=True)
    elif key == "29780100.cpk:14":
        ground = _west_path(ground, put)
    elif key == "29780100.cpk:15":
        for points in (_NORTH_WEST, _NORTH_EAST, _EXIT_WEST, _EXIT_EAST):
            x, y, art = foreground(ground, points)
            put(x, y, [art], 3)
    if slot in _EDGES:
        _extend_edges(slot, ground, put)
