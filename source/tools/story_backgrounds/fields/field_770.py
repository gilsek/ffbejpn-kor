"""음모의 대관식 — foreground scenery, lava river and the palace lanterns."""
import cv2 as cv
import numpy as np

from story_backgrounds.field_layers import foreground, native_frames


# World pixels on the stitched 29770100 map. Keep the gaps below the leaves
# open, especially where the party emerges at the fork in 401 and 602.
_FRONT = {
    # Only the back edge and bottles are in front of the staff. Stop
    # above the heads of the patrons standing on the near side.
    "29770100.cpk:0": [
        [(351, 568), (525, 568), (526, 566), (530, 564), (530, 551),
         (533, 551), (533, 564), (538, 567), (565, 568), (566, 564),
         (570, 564), (570, 568), (581, 568), (582, 558), (585, 558),
         (585, 566), (590, 568), (643, 568), (648, 564), (648, 550),
         (651, 550), (652, 564), (657, 568), (673, 568), (674, 562),
         (677, 562), (677, 568), (756, 568), (756, 508), (811, 508),
         (811, 585), (351, 585)],
        # The waitress serves both places from behind the dining table.
        [(648, 837), (805, 837), (805, 878), (648, 878)],
    ],
    "29770100.cpk:4": [
        [(351, 638), (531, 638), (531, 633), (535, 633), (535, 638),
         (577, 638), (581, 633), (581, 620), (585, 620), (585, 634),
         (591, 638), (643, 638), (648, 634), (648, 620), (651, 620),
         (652, 634), (657, 638), (672, 638), (672, 632), (677, 632),
         (677, 638), (756, 638), (756, 578), (811, 578), (811, 649),
         (351, 649)],
    ],
    "29770100.cpk:7": [
        [(348, 738), (353, 689), (376, 667), (391, 661), (392, 640),
         (406, 629), (426, 613), (450, 608), (462, 595), (505, 590),
         (538, 601), (552, 619), (565, 619), (596, 638), (612, 657),
         (615, 685), (628, 691), (635, 713), (624, 739), (619, 742),
         (623, 771), (616, 777), (625, 787), (609, 800), (579, 802),
         (560, 815), (522, 811), (515, 835), (488, 835), (485, 811),
         (467, 804), (461, 798), (458, 810), (450, 808), (414, 821),
         (400, 806), (382, 800), (376, 788), (361, 773), (352, 753)],
    ],
    "29770100.cpk:8": [
        # Soldiers enter behind these shingles in 402 (JP 1146.1 s) and
        # leave behind the same edge in 403 (EN 1391.75 s).
        [(1022, 579), (1007, 595), (1000, 599), (994, 606), (988, 611),
         (981, 627), (976, 633), (970, 638), (965, 639), (928, 676),
         (895, 714), (883, 723), (884, 735), (880, 750), (1022, 750)],
    ],
    "29770100.cpk:10": [
        # 503, after line 11. The crest passes under Ozetta's head. The
        # people standing to the left and right must still be visible.
        [(448, 768), (461, 762), (459, 747), (466, 728), (480, 721),
         (481, 704), (496, 686), (516, 677), (540, 676), (559, 687),
         (568, 696), (571, 714), (594, 733), (601, 746), (606, 790),
         (577, 798), (557, 806), (493, 805), (461, 797), (453, 791)],
        # 503, after line 16. The second tree covers the entire rider path.
        [(1085, 675), (1090, 642), (1116, 621), (1133, 618), (1140, 603),
         (1166, 589), (1175, 589), (1182, 581), (1207, 575), (1261, 580),
         (1279, 589), (1299, 605), (1319, 611), (1329, 626), (1341, 629),
         (1351, 652), (1367, 665), (1370, 681), (1365, 699), (1357, 708),
         (1342, 712), (1350, 732), (1333, 741), (1312, 738), (1306, 745),
         (1288, 742), (1277, 750), (1274, 732), (1252, 729), (1236, 734),
         (1237, 753), (1224, 753), (1214, 733), (1202, 734), (1193, 745),
         (1138, 741), (1124, 734), (1123, 716), (1101, 705), (1097, 691)],
    ],
    "29770100.cpk:11": [
        # 601 east exit. The last lit column is 871. Include the rock
        # below the crown but leave the northern grass lane unobstructed.
        [(711, 802), (723, 771), (737, 765), (758, 757), (768, 755),
         (761, 742), (779, 732), (777, 710), (795, 692), (802, 667),
         (812, 657), (836, 648), (871, 652), (871, 790), (862, 800),
         (855, 808), (739, 807)],
    ],
    "29770100.cpk:12": [
        # The messenger and Shera pass under the arch, behind the parapet.
        [(437, 232), (666, 232), (666, 392), (639, 392), (641, 374),
         (637, 366), (628, 360), (616, 358), (609, 348), (598, 344),
         (585, 341), (516, 341), (502, 344), (493, 348), (487, 358),
         (474, 360), (466, 366), (462, 375), (464, 392), (437, 392)],
    ],
}
_LAVA = "29770100.cpk:6"
_HALL = "29770100.cpk:13"
TARGETS = {*_FRONT, _LAVA, _HALL}


def _river(put):
    # JP part 2, 45.10/45.30/45.55/45.80 s: phases 2/3/0/1 of this
    # native tile. The recording advances every 15 ticks, not the 30
    # ticks used by the donor map. Both 303 and 501 use the same bank.
    tiles = native_frames(
        "111030100.cpk", "mapchip_0014_501.png",
        "5c7240ae382430a80264b904b4f4ad4384bf72afa650f47cb2a68fcf6970c27b",
        [0, 580, 232, 232, 1, 4, 30],
    )
    bank = np.array([
        (232, 650), (268, 653), (293, 662), (315, 687), (325, 706),
        (337, 739), (338, 755), (323, 783), (325, 843), (331, 865),
        (345, 880), (346, 933), (356, 966), (348, 983), (356, 1015),
        (342, 1038), (341, 1067), (328, 1090), (329, 1105), (350, 1152),
        (369, 1198), (373, 1225), (391, 1259), (393, 1292), (372, 1325),
        (371, 1350), (388, 1400), (396, 1419), (232, 1419),
    ], np.int32)
    x, y, w, h = cv.boundingRect(bank)
    mask = np.zeros((h, w), np.uint8)
    cv.fillPoly(mask, [bank - np.array([x, y], np.int32)], 255)
    # Soften only the bank boundary. The source is opaque at the left
    # screen edge, and the rock face above the lava stays on the base.
    alpha = np.minimum(cv.distanceTransform(mask, cv.DIST_L2, 3) * 51, 255).astype(np.uint8)
    iy, ix = np.ogrid[y:y+h, x:x+w]
    frames = [tile[(iy - 118) % 232, (ix - 174) % 232] for tile in tiles]
    for frame in frames:
        frame[:, :, 3] = alpha
        frame[mask == 0] = 0
    put(x, y, frames, 1, delay=15)


def _lanterns(ground, put):
    # Both lamps and the light leaking around the pillars change together
    # every 0.20 s in JP part 2 (1300.09..1304.09 and 1400.06..1404.04).
    tiles = native_frames(
        "111020100.cpk", "mapchip_0004_601.png",
        "2640e5a8ca7b1d77d9df55fc23a93796e026ae979daf426ebca84c5286f445e7",
        [0, 0, 174, 174, 1, 4, 16],
    )
    light = np.asarray(tiles, dtype=np.float32)
    light[..., 3] /= 255
    light[..., :3] *= light[..., 3:]
    # Average the dither in the halo in premultiplied space. Keep the
    # metalwork and flames at native resolution.
    for frame in light:
        halo = cv.blur(frame, (5, 5))
        halo[69:125, 76:98] = frame[69:125, 76:98]
        frame[:] = halo

    # The stitched plate already contains the illuminated wall. Unmix the
    # mean exposure once so the original four phases do not add a second glow.
    mean = light.mean(axis=0)
    for x, y, h in (
        (188, 251, 174), (730, 251, 174),
        (291, 690, 174), (639, 690, 174),
        # JP 1290.45..1292.85, before the dialogue panel comes in.
        # The sill cuts off the two lowest glows at y=1269.
        (232, 1189, 80), (697, 1189, 80),
    ):
        base = ground[y:y+h, x:x+174, :3]
        wall = (base - mean[:h, :, :3]) / np.maximum(1 - mean[:h, :, 3:], 1e-6)
        phases = light[:, :h]
        colors = phases[..., :3] + np.clip(wall, 0, 255) * (1 - phases[..., 3:])
        frames = np.zeros_like(phases, dtype=np.uint8)
        frames[..., :3] = colors.round().astype(np.uint8)
        frames[..., 3] = 255
        if y != 251:
            # Only the halo is visible on either side of each pillar.
            frames[:, :, 57:117] = 0
        left, right = max(0, 232-x), min(174, 872-x)
        put(x+left, y, list(frames[:, :, left:right]), 1, delay=12)


def _stone(x, y, height=58):
    return native_frames(
        "142020200.cpk", "mapchip_0090_002.png",
        "832cb035732ad355206356d745854d617223a676b99ed39c94808ac9cff99580",
        [x, y, 58, height, 0, 0, 0],
    )[0]


def _garden_chip(x, y, width, height):
    return native_frames(
        "142020200.cpk", "mapchip_0090_003.png",
        "b7a7182e66d98e59d6b9b4fc8a0f89b2ebb90ee4ab56c05cc0171fdad46a6b6b",
        [x, y, width, height, 0, 0, 0],
    )[0]


def _paving(put):
    # 142020200:46, columns 11..21 and rows 14..29 immediately below the
    # portcullis. Use the unlit lamps instead of the night map's flare.
    walk = native_frames(
        "142020200.cpk", "mapchip_0081_001.png",
        "bc40a24fbed225a51963e30d74735cabed1ca530714bcaed13c741e22d1ea27b",
        [0, 0, 986, 986, 0, 0, 0],
    )[0]
    road = _garden_chip(0, 0, 986, 986)

    def strip(sheet, indices):
        return np.hstack([sheet[i//17*58:(i//17+1)*58, i%17*58:(i%17+1)*58] for i in indices])

    sides = {
        15: ((52, 35, 20), (17, 35, 52)),
        16: ((152, 17, 20), (17, 20, 150)),
        17: ((19, 17, 20), (17, 20, 19)),
        18: ((0, 161, 20), (17, 160, 3)),
        19: ((161, 35, 20), (17, 35, 160)),
    }
    rows = []
    for y in range(14, 30):
        left, right = sides.get(y, ((35, 35, 20), (17, 35, 35)))
        middle = [260, 261, 261, 261, 262]
        if y not in (17, 18):
            start = 1 if y < 17 or 23 <= y < 27 else 2
            tile = (100, 117, 134, 151)[(y - (15 if y < 17 else 21)) % 4]
            middle[start:start+2] = [tile, tile+1]
        rows.append(np.hstack([strip(walk, left), strip(road, middle), strip(walk, right)]))
    floor = np.vstack(rows)
    # Daylight offsets measured on exposed paving between the guards in
    # JP part 2 at 1259.15 s. The opening pan spans 664 px on this plate.
    floor = cv.add(floor, (5, 10, 5, 0))
    floor[:, 174:464] = cv.add(floor[:, 174:464], (4, 3, 1, 0))
    panel = cv.resize(floor, (664, 928), interpolation=cv.INTER_NEAREST)[:904, 12:652]
    put(232, 978, [panel], 1)

    # The water behind each lamp is the inner 58 px of the two native
    # 232 px objects at (464,928) and (1218,928). The sill covers row 18.
    water = native_frames(
        "142020200.cpk", "mapchip_0003_502.png",
        "e09df40c01426d8dc716b0d0505431f6d2dedbdb337a24f267140a773ccee5b7",
        [0, 348, 232, 232, 1, 4, 12],
    )
    for x, offset, edge in ((232, 174, 12), (824, 0, 0)):
        frames = [cv.resize(f[:116, offset:offset+58], (60, 116), interpolation=cv.INTER_NEAREST)
                  [:, edge:edge+48] for f in water]
        put(x, 1094, frames, 1, delay=12)


def _statues(put):
    # JP part 2, 1261.0 and 1445.0 s. The lower right of the source
    # rectangle belongs to a roof. Use only the three actual statue cells.
    knight = np.zeros((174, 116, 4), dtype=np.uint8)
    knight[:58, :58] = _stone(348, 522)
    knight[:58, 58:] = _stone(406, 522)
    knight[58:, :58] = _stone(348, 580, 116)
    put(344, 921, [knight], 1)
    put(645, 921, [cv.flip(knight, 1)], 1)


def _flowerbeds(put):
    # Same beds as 142020200:46, rows 21-29 of the second tile layer.
    # Only the central 640 pixels were captured for this vertical pan.
    def place(x, y, image, layer=1):
        put(max(232, x), y, [image[:1882-y, max(0, 232-x):872-x]], layer)

    def bed(x, y, rows):
        def stone(index):
            if index is None:
                return np.zeros((58, 58, 4), dtype=np.uint8)
            return _stone(index % 17 * 58, index // 17 * 58)

        place(x, y, np.vstack([np.hstack([stone(i) for i in row]) for row in rows]))

    bed(221, 920, [(141,), (158,), (175,)])
    bed(825, 920, [(139,), (156,), (173,)])
    lamp = _stone(522, 348, 232)
    place(222, 1036, lamp)
    place(824, 1036, lamp)
    bed(224, 1384, [(140, 141), (174, 175)])
    bed(762, 1384, [(139, 140), (173, 174)])
    bed(224, 1616, [(None, 139, 141), (140, 25, 158), (7, 8, 158)] + [(158, 156, 158)] * 2)
    bed(704, 1616, [(139, 141, None), (156, 24, 140), (156, 7, 8)] + [(156, 158, 156)] * 2)

    def shrub(x, y, width, height):
        art = _garden_chip(x, y, width, height)
        # The stock map is at night. Each opaque leaf colour has a unique
        # green value. Daytime RGB medians from the two trees and hedge tops
        # in JP part 2 at 1259.15 s preserve the original chip and its alpha.
        green = art[:, :, 1].copy()
        for g, rgb in (
            (13, (3, 11, 2)), (18, (6, 19, 7)), (21, (12, 27, 12)),
            (25, (19, 45, 15)), (29, (22, 56, 16)), (33, (30, 60, 28)),
            (36, (36, 72, 23)), (42, (49, 92, 28)), (46, (69, 112, 42)),
            (52, (104, 141, 70)),
        ):
            art[(green == g) & (art[:, :, 3] == 255), :3] = rgb
        return art

    tree = shrub(870, 696, 116, 174)
    hedge = shrub(812, 812, 58, 58)
    for x in (133, 854):
        place(x, 862, tree)
    for x in (161, 823):
        place(x, 1268, tree)  # Side guards stand in front.
        place(x+29, 1674, hedge)
        place(x, 1703, tree)
    for x in (282, 704):
        place(x+29, 1616, hedge)
        place(x+29, 1819, hedge)
        # The lower pair hides part of the worker and the guard behind it.
        place(x, 1645, tree, 3)


def build(key, ground, put):
    if key == "29770100.cpk:0":
        # The night tavern has two stools at the counter. Restore the
        # open space where Riley steps towards Jake from the adjacent plank.
        put(587, 664, [ground[664:706, 529:575]], 1)
    if key == _LAVA:
        _river(put)
        return
    if key == _HALL:
        _lanterns(ground, put)
        return
    if key == "29770100.cpk:12":
        _paving(put)
        _statues(put)
        _flowerbeds(put)
    for points in _FRONT[key]:
        x, y, art = foreground(ground, points)
        put(x, y, [art], 3)
