"""The Mysterious Forest Messenger, 29820100. All positions are world pixels."""
from hashlib import sha256
from io import BytesIO
from pathlib import Path

import cv2 as cv
import numpy as np
from PIL import Image

from story_backgrounds.field_layers import base_pixels, foreground, mb, native_frames, read_map, require


SOURCE = Path(__file__).resolve().parents[3] / "build/out/story_reconstruct/806"
RECORDING = SOURCE / "videos/jp_V7hTxfFaFS4.mp4"
# Matching camera and actor translations are applied after the common staging pass.
LIFT = {14: 184, 21: 218}
EXTRA_ROWS = {"29820100.cpk:7": 6, "29820100.cpk:15": 11, "29820100.cpk:16": 5}
# Horizontal camera limits can exceed the source plate by 1 or 2 px. These
# are the actual right and bottom edges (exclusive) and the exposed widths.
# The kitchen's wide black side borders are part of the original composition.
SIDES = {
    **dict.fromkeys((0, 1, 2, 3, 4, 8, 13, 18, 19), (869, 1329, 2, 1)),
    6: (890, 1386, 2, 0),
    10: (928, 1329, 0, 2),
    11: (869, 1385, 2, 1),
    12: (926, 1740, 2, 2),
    15: (1102, 1160, 2, 0),
    17: (869, 1444, 2, 1),
    20: (1655, 1329, 0, 1),
}
TARGETS = {f"29820100.cpk:{i}" for i in (5, 7, 9, *SIDES, *LIFT)} | EXTRA_ROWS.keys()


def event_height(slot, height):
    """The input CPK predates the extra rows. All 20 events share the full grid."""
    rows = EXTRA_ROWS.get(f"29820100.cpk:{slot}", 0)
    if rows:
        require(height == {7: 43, 15: 20, 16: 18}[slot], f"Unexpected source height {slot}/{height}")
    return height + rows


def _frames(times):
    """Read a short sequence of ordered JP frames with a single seek."""
    cap = cv.VideoCapture(str(RECORDING), cv.CAP_FFMPEG, [cv.CAP_PROP_N_THREADS, 1])
    try:
        require(cap.isOpened(), f"Missing 806 recording: {RECORDING}")
        fps = cap.get(cv.CAP_PROP_FPS)
        require(abs(fps - 59.94) < .01, "Unexpected 806 recording rate")
        indices = [round(t * fps) for t in times]
        require(cap.set(cv.CAP_PROP_POS_FRAMES, indices[0]), "Cannot seek 806 capture")
        cursor = indices[0]
        for index in indices:
            require(index >= cursor, "Expected increasing 806 capture times")
            for _ in range(cursor, index):
                require(cap.grab(), "Truncated 806 capture")
            ok, frame = cap.read()
            require(ok and frame[222:1748].shape == (1526, 886, 3), "Unexpected 806 capture")
            frame = cv.resize(frame[222:1748], (640, 1102), interpolation=cv.INTER_AREA)
            yield cv.cvtColor(frame, cv.COLOR_BGR2RGBA)
            cursor = index + 1
    finally:
        cap.release()


def _frame(seconds):
    """Portrait playfield excluding the recording's outer bars."""
    frame, = _frames([seconds])
    return frame


def sword_pose():
    """The same raised sword is visible in 0803 at x+58 and in 0805 at x."""
    blade = _frame(2459.6)[391:607, 201:317, :3]
    # Recover the ground on both sides from the same clearing. The earlier
    # camera is 88 px higher and leaves the two occupied corners clear.
    ground = _frame(2492.5)[391:607, 201:317, :3]
    other = _frame(2191.5)[479:695, 201:317, :3]
    ground[94:, :39] = other[94:, :39]
    ground[140:, 74:] = other[140:, 74:]

    # Limit the difference to the silhouette, excluding moving mist and
    # grass. Only the light blade reaches above the feather on his hat.
    mask = (cv.absdiff(ground, blade).max(axis=2) > 25).astype(np.uint8)
    mask[:7] = mask[191:] = 0
    mask[:, :16] = mask[:, 88:] = 0
    mask[:66, :57] = mask[:66, 79:] = 0
    mask[:58] &= blade[:58, :, 2] > 82
    mask[99:166, 82:] = 0
    mask = cv.morphologyEx(mask, cv.MORPH_CLOSE, np.ones((3, 3), np.uint8))
    outlines, _ = cv.findContours(mask, cv.RETR_EXTERNAL, cv.CHAIN_APPROX_SIMPLE)
    require(outlines and 6000 < max(map(cv.contourArea, outlines)) < 6800, "Unexpected 806 sword outline")
    alpha = cv.drawContours(np.zeros_like(mask), [max(outlines, key=cv.contourArea)], -1, 255, -1)
    rgb = np.where(alpha[..., None] > 0, blade, 0)

    # Retain the boot but let the local grass show through the foot shadow.
    yy, xx = np.indices(alpha.shape)
    floor = (yy > 164) & (alpha > 0) & ~((xx >= 39) & (xx <= 58) & (yy <= 180))
    shade = 1 - (blade[floor].sum(axis=1) + 1) / (ground[floor].sum(axis=1) + 1)
    alpha[floor] = np.rint(255 * shade).clip(0, 255)
    rgb[floor] = 0
    return np.dstack((rgb, alpha))


def _water_spirit():
    # This monster sheet uses the same JP CPK wrapper as mapEffect1, unlike plain map chips.
    from qa_story_gate1 import CpkFile, ssbp_payload

    pack = CpkFile(mb.ebc.DEFAULT_JP_PACK / "monster2.cpk")
    entry, = (e for e in pack.entries if e.filename == "monster_anime_2080310.png")
    raw = ssbp_payload(pack, entry)
    require(sha256(raw).hexdigest() == "dfff0563b215b14cf83262c620f54fe4053210de37b0cdd0ef64e49564bd5c36",
            "Unexpected 806 Water Spirit sheet")
    image = Image.open(BytesIO(raw)).convert("RGBA")
    # monster_cgg_2080310 + monster_idle_cgs_2080310: rows 0,1,2,3 (25/24/24/24).
    # Keep the scene's 80% scale, including the outer pixels of the moving spray.
    frames = []
    for x, y in ((0, 0), (220, 0), (440, 0), (0, 180)):
        frame = np.array(image.crop((x+10, y+10, x+205, y+175)).resize((156, 132), Image.Resampling.LANCZOS))
        frame[:, :, 3] = np.rint(frame[:, :, 3] * .8)  # CGG opacity
        frames.append(frame)
    return frames


def _village_frames(sx, height=116):
    # Matched by temporal differences at JP 1323, 1842 and 2075.5 s.
    return native_frames("111020100.cpk", "mapchip_0004_501.png",
                         "99324d6b4c8a08c7abbe8fbe3cb94b57cf2037f4aa35f2e49f4ce4f37c170510",
                         [sx, 348-height, 116, height, 1, 4, 20])


def _kitchen_steam(plate):
    # The kitchen uses the full chimney sequence at 2/3 scale. The four shots
    # are unobstructed above the pot when Forelsket turns to face the door.
    cells = np.array([Image.fromarray(cell).resize((77, 154), Image.Resampling.LANCZOS)
                      for cell in _village_frames(0, 232)], dtype=np.float32)
    shots = np.array([_frame(t)[145:299, 338:415, :3]
                      for t in (2075.5, 2075.65, 2075.85, 2076.0)], dtype=np.float32)
    alpha = cells[:, :, :, 3:] / 255
    ink = cells[:, :, :, :3] * alpha
    wall = np.median((shots - ink) / (1 - alpha), axis=0)
    # Keep the masonry and lettering on the plate. Only remove the stationary
    # plume's brightness where the native sequence covers the wall.
    light = cv.GaussianBlur(plate[:, :, :3] - wall, (0, 0), 1.5)
    clean = np.maximum(plate[:, :, :3] - np.maximum(0, light) * np.minimum(1, 8 * alpha.max(0)), 0)
    frames = []
    for rgb in ink + (1 - alpha) * clean:
        frame = plate.copy()
        frame[:, :, :3] = np.rint(rgb)
        frames.append(frame)
    return frames


def _laundry():
    # The recording and the restored plate both end halfway across this chip.
    # Use the corresponding exposed ground at the moving edges, not the old
    # baked sheet. No actors enter this 58x116 window during the sampled cycle.
    frames = []
    for cell, t in zip(_village_frames(464), (1323.2, 1323.35, 1323.5, 1323.7), strict=True):
        edge = _frame(t)[222:338, 581:639].copy()
        opaque = cell[:, :58, 3] == 255
        edge[opaque] = cell[:, :58][opaque]
        frames.append(edge)
    return frames


def _clearing():
    # The source map has the clean, actor-free lower clearing, but the top 210 px
    # were overwritten by the spring. Recover the canopy above the frog from JP.
    doc, _, chips = read_map(SOURCE / "29820100.cpk")
    ground = base_pixels(doc["submaps"][7], chips)
    # The canopy continues below the dialogue box. Both fades expose the
    # full 1102px field (JP 319.75 and 439.46), including the shaded leaves.
    patch = ground[1116:2218, 230:870].copy()
    top = _frame(331.0)[:320]
    weight = np.clip((320 - np.arange(320, dtype=np.float32)) / 64, 0, 1)[:, None, None]
    patch[:320] = np.rint(weight * top + (1 - weight) * patch[:320])
    return patch


def _remove_fixed_light(ground, x, y, seconds, exclusions):
    """Subtract only the low-frequency colour excess over a dim phase of the same shot.

    Ignore sprites, UI and black margins when measuring light. Preserve the original
    texture and continue the edge samples into the adjoining pan with a soft falloff.
    """
    ref = _frame(seconds)[:690, :, :3]
    tile = ground[y:y+690, x:x+640, :3]
    weight = (tile.max(axis=2) > 3).astype(np.float32)
    for x0, y0, x1, y1 in exclusions:
        weight[y0:y1, x0:x1] = 0
    delta = (tile.astype(np.float32) - ref) * weight[:, :, None]
    # Work at 1/10 resolution so fine terrain and compression noise cancel.
    def smooth(a, sigma):
        small = cv.resize(a, (64, 69), interpolation=cv.INTER_AREA)
        return cv.resize(cv.GaussianBlur(small, (0, 0), sigma), (640, 690))

    # Inside a masked figure sample the surroundings at a larger radius.
    strength = smooth(weight, 1.6) + .1 * smooth(weight, 6)
    light = np.maximum((smooth(delta, 1.6) + .1 * smooth(delta, 6)) / strength[:, :, None], 0)
    left, right = x-232, min(100, ground.shape[1]-x-640)
    light = np.pad(light, ((0, 90), (left, right), (0, 0)), mode="edge")
    light[:, -right:] *= np.linspace(1, 0, right)[None, :, None]
    light[-90:] *= np.linspace(1, 0, 90)[:, None, None]
    art = ground[y:y+len(light), 232:232+light.shape[1]].copy()
    art[:, :, :3] = np.maximum(art[:, :, :3] - light.round(), 0)
    return art


def narration_backdrop():
    """The unlit field above the JP narration, before the street fades in."""
    panel = _frame(2681.0)[100:324, 256:384]
    require(panel.shape == (224, 128, 4) and panel[:, :, :3].max() <= 4
            and panel[:, :, 3].min() == 255, "Unexpected 806 narration field")
    return panel


def study_cushion():
    """The left cushion on the empty carpet, before the two sit down."""
    tile = _frame(36.9)[391:435, 236:300].copy()
    x, y, w, h = cv.boundingRect((tile[:, :, :3].min(axis=2) > 90).astype(np.uint8))
    require(tile.shape == (44, 64, 4) and tile[:, :, 3].min() == 255
            and 4 <= x <= 8 and 4 <= y <= 8 and 50 <= w <= 54 and 32 <= h <= 36,
            "Unexpected 806 study cushion")
    return tile


def study_seats(load_png):
    """Use the same complete 58 px cells on both sides of the storybook."""
    mother = load_png("3163010801.cpk", "npc200101111.png")
    daughter = load_png("429404204.cpk", "npc200101501.png")
    return mother.crop((0, 58, 58, 116)), daughter.crop((0, 0, 58, 58))


# The lights go out at JP 2894.7. One plain shade, followed by 35 samples
# of the original trail at 12 Hz. The atlas stays within a 2048 px texture.
STUDY_PHASES = 36
STUDY_SIZE = (216, 382)
STUDY_HZ = 12
RUG_INSET = 12  # Keep the sit/stand anchor at y=658. Cushions end at y=670.
DOOR_POS = (404, 901)
DOOR_SIZE = (199, 198)
PARTITION_POS = (753, 580)
PARTITION_SIZE = (58, 216)


def _wall(slot, pos, size, ground):
    """Use the actual C15 wall at the event's original map coordinates."""
    if ground is None:
        path = SOURCE.parents[1] / "v028/repair51/candidate-final/cpks/29820100.cpk"
        doc, _, chips = read_map(path)
        ground = base_pixels(doc["submaps"][slot], chips)
    x, y = pos
    w, h = size
    wall = ground[y:y+h, x:x+w].copy()
    require(wall.shape == (h, w, 4), f"Clipped 806 wall in submap {slot}")
    return wall


def dining_partition(ground=None):
    # JP 1881.75..1883.2: the chef crosses the barrel, disappears behind
    # the single dark tile and reappears on its dining-room side.
    return _wall(15, PARTITION_POS, PARTITION_SIZE, ground)


def study_door(ground=None):
    """Draw the sm00 wall strips between the actor and the night lighting.

    A map foreground stays bright above the 0807 night lighting. Both scenes
    therefore use the same C15 terrain at the same position in the event.
    """
    trim = _wall(0, DOOR_POS, DOOR_SIZE, ground)
    y = DOOR_POS[1]
    # JP 8.25..9.5 and 2893..2897: leave the floor between the two walls open.
    trim[945-y:1002-y] = 0
    return trim


def study_lamp(lit, floor):
    """Split the baked lamp into a floor and a glow that also falls on Mother."""
    # JP 2894.2..2894.7. Only the broad pool of light crosses the sprite.
    # Ignore codec noise and stop at the two wall strips flanking the floor.
    target = lit.astype(np.float32)
    diff = cv.GaussianBlur(target - floor[:, :, :3], (0, 0), 5)
    delta = np.rint(np.maximum(diff - 8, 0))
    delta[:1] = delta[58:] = 0
    base = np.maximum(target - delta, 0)
    # Solve source-over at the lowest opacity that reproduces the lit pixels.
    strength = ((target - base) / np.maximum(255 - base, 1)).max(axis=2, keepdims=True)
    alpha = np.ceil(255 * strength)
    colour = base + (target - base) * 255 / np.maximum(alpha, 1)
    glow = np.concatenate((np.rint(colour), alpha), axis=2).clip(0, 255).astype(np.uint8)
    glow[glow[:, :, 3] == 0] = 0
    return base.astype(np.uint8), glow


def study_lighting(black):
    """Recover the unlit floor and only the light added to the stationary room."""
    shots = _frames([2900.5] + [2901.27 + i / STUDY_HZ for i in range(STUDY_PHASES - 1)])
    room = next(shots)
    # Four fixed areas retain 23.5..24.7% of the lit RGB values after the switch.
    # Undo this attenuation in the floor patch. The foreground shade will also
    # darken the moving actor in front of it and the remaining terrain.
    alpha = 194 / 255
    ink = np.asarray(black, dtype=np.float32) * alpha
    floor = room[714:774, 152:312].copy()  # world (382,944) around the lamp
    floor[:, :, :3] = np.rint((floor[:, :, :3] - ink) / (1 - alpha)).clip(0, 255)
    w, h = STUDY_SIZE
    layers = np.empty((STUDY_PHASES, h, w, 4), dtype=np.uint8)
    layers[:] = (*black, 194)
    # Centre a 648x1146 overlay on the 640x1136 viewport. Light occurs only
    # within y=259..768 of the 640x1102 recording. Keep unchanged areas flat.
    background = room[259:769, :, :3].astype(np.float32)
    for i, shot in enumerate(shots, 1):
        diff = np.maximum(shot[259:769, :, :3] - background, 0)
        diff[diff.max(axis=2) <= 12] = 0  # codec noise in the still reference
        # Solve source-over in premultiplied colour. With the same background
        # this adds exactly the measured RGB difference, without copying a rug,
        # wall or actor into the light. Only the light mask is downsampled.
        k = (diff / np.maximum(255 - background, 1)).max(axis=2, keepdims=True)
        layer = np.empty((510, 648, 4), dtype=np.float32)
        layer[:] = (*ink, alpha)
        layer[:, 4:-4, :3] += diff + k * (background - ink)
        layer[:, 4:-4, 3:] += k * (1 - alpha)
        cell = cv.resize(layer, (w, 170), interpolation=cv.INTER_AREA)
        cell[:, :, :3] /= cell[:, :, 3:]
        cell[:, :, 3] *= 255
        layers[i, 88:258] = np.rint(cell).clip(0, 255)
    require(layers[1:, :, :, 3].max() == 255, "Missing 806 fairy trail")
    return floor, layers


def _terrain_detail(plate):
    """Compensate display resampling only on the two measured forest plates."""
    # The underlying CPKs are sharp, but the matched 64px terrain details lose
    # 0.029/0.035 in the lossless device capture. Keep colour and alpha intact.
    out = plate.copy()
    luma = cv.cvtColor(plate, cv.COLOR_RGBA2GRAY).astype(np.float32)
    detail = luma - cv.GaussianBlur(luma, (0, 0), .95)
    delta = np.rint(.4 * detail).clip(-12, 12).astype(np.int16)
    delta[plate[:, :, 3] != 255] = 0
    out[:, :, :3] = (plate[:, :, :3].astype(np.int16) + delta[:, :, None]).clip(0, 255)
    return out


def _open_window(plate):
    # Both textures are sampled at fractional screen positions. A butt joint
    # exposes the old map as a one-pixel outline. Retain the same terrain along
    # the rim while leaving the moving part independent of sprite sort order.
    plate[2:-2, 2:-2] = 0


def _blend_shore(lake, ground, banks):
    """Fade the baked light correction to zero before it meets either bank."""
    # The foreground must retain its original terrain. A vertical alpha ramp
    # alone leaves a line along x=468 above the spirit in both spring scenes.
    mask = np.ones(lake.shape[:2], dtype=np.uint8)
    for x, y, art in banks:
        i, j = x - 232, y - 229
        # Only the top of the southern bank intersects the adjusted area.
        part = mask[j:j+len(art), i:i+art.shape[1]]
        part[art[:len(part), :, 3] != 0] = 0
    distance = cv.distanceTransform(mask, cv.DIST_L2, 5)
    t = np.clip((distance - 2) / 40, 0, 1)
    weight = (t*t * (3 - 2*t))[:, :, None]
    src = ground[229:229+len(lake), 232:232+lake.shape[1], :3]
    lake[:, :, :3] = np.rint((1 - weight)*src + weight*lake[:, :, :3])


def _fill_sides(slot, ground, put):
    right, bottom, left_pad, right_pad = SIDES[slot]
    # Repeat one original column past the joint to avoid fractional seams.
    if left_pad:
        x, y = 232, 232
        if slot == 12:
            # 0504 has an additional black bar baked into its two stitched
            # camera stops. The first intact columns are 241 and 236.
            put(230, y, [ground[y:339, 241:242].repeat(12, axis=1)], 1)
            x, y = 236, 339
        left = 232 - left_pad
        put(left, y, [ground[y:bottom, x:x+1].repeat(x-left+1, axis=1)], 1)
    if right_pad:
        put(right-1, 232, [ground[232:bottom, right-1:right].repeat(1+right_pad, axis=1)], 1)


def build(key, ground, put):
    slot = int(key.split(":")[1])
    if slot in SIDES:
        _fill_sides(slot, ground, put)
    if slot == 0:
        # The camera starts 204 px above the final study framing. The CPK
        # has only black padding there. Blend at the first intact wall beam.
        wall = _frame(6.35)[:230].copy()
        weight = np.arange(24, dtype=np.float32)[:, None, None] / 23
        wall[-24:] = np.rint((1 - weight) * wall[-24:] + weight * ground[232:256, 230:870])
        put(230, 26, [wall], 1)
        # Between the two seated characters. Both carpet covers fully enclose this crop.
        put(522, 671, [_frame(65.5)[442:482, 292:348]], 1)
    elif slot == 4:
        # JP 136.85..138.8: the left edge hides part of the cape first,
        # then the canopy hides the hat and finally the feet.
        x, y, side = foreground(ground, [
            (463, 385), (483, 403), (510, 411), (518, 416), (517, 421),
            (533, 429), (532, 453), (538, 456), (536, 464), (547, 476),
            (544, 489), (541, 498), (533, 508), (527, 525), (516, 548),
            (513, 570), (463, 570),
        ])
        put(x, y, [side], 3)
        x, y, top = foreground(ground, [
            (491, 232), (618, 232), (618, 281), (599, 298), (587, 303),
            (569, 303), (562, 300), (529, 299), (518, 289), (500, 284), (491, 276),
        ])
        put(x, y, [top], 3)
    elif slot == 5:
        # Fill the 2/1-pixel gaps at the sides of the 640px viewport. Use the
        # same corrected leaves in front of the actor to avoid a visible seam.
        ground = ground.copy()
        night = _terrain_detail(ground[232:1329, 232:869])
        night = cv.copyMakeBorder(night, 0, 0, 2, 1, cv.BORDER_REPLICATE)
        ground[232:1329, 230:870] = night
        put(230, 232, [night], 1)
        # JP 145.2..146.3: the road runs behind the diagonal bank.
        x, y, edge = foreground(ground, [
            (519, 962), (525, 909), (538, 899), (549, 885), (557, 882),
            (568, 862), (590, 858), (616, 831), (639, 826), (639, 1012), (527, 1012),
        ])
        put(x, y, [edge], 3)
    elif slot == 6:
        # 0307 lines 42..54 pan to x=580, ten pixels beyond the last tree.
        # JP view origins (259,287) and (259,461). Join on world row 933,
        # before the dialogue border at local y=706 in both shots.
        upper = _frame(1004.8)[:646, 631:640]
        lower = _frame(1048.3)[472:704, 631:640]
        strip = np.concatenate((upper, lower))
        put(890, 269, [cv.copyMakeBorder(strip, 18, 18, 0, 1, cv.BORDER_REPLICATE)], 1)
    elif slot == 7:
        # The pre-dialogue pan in 0206 exposes the original shaded exit down to
        # y=1086+568. Move the whole 0201 clearing with its camera and actors.
        put(230, 1696, [_clearing()], 1)
        lake = _remove_fixed_light(ground, 239, 229, 532.0,
                                   [(225, 186, 399, 370), (210, 418, 390, 618)])
        bank = foreground(ground, [
            (468, 268), (635, 268), (635, 409), (620, 424), (606, 431), (581, 432),
            (545, 441), (514, 439), (495, 430), (475, 420), (468, 421),
        ])
        leaves = foreground(ground, [
            (439, 875), (470, 880), (494, 877), (506, 895), (515, 897), (512, 926),
            (520, 950), (531, 966), (548, 969), (567, 966), (584, 974), (610, 977),
            (631, 968), (642, 948), (656, 936), (663, 932), (665, 948), (680, 935),
            (682, 1108), (439, 1108),
        ])
        lake[:225, :, 3] = np.linspace(0, 255, 225)[:, None]
        lake[595:, :, 3] = np.linspace(255, 0, len(lake)-595)[:, None]
        _blend_shore(lake, ground, (bank, leaves))
        # Compose the idle frames on the same water as the surrounding lake.
        window = lake[451-229:583-229, 472-232:628-232]
        water = Image.fromarray(window.copy())
        idle = [np.asarray(Image.alpha_composite(water, Image.fromarray(frame))) for frame in _water_spirit()]
        _open_window(window)
        put(232, 229, [lake], 1)
        # Four poses in 1.33 s, twice the period of the village map animations.
        put(472, 451, idle, 1, delay=40)
        for x, y, art in (bank, leaves):
            put(x, y, [art], 3)
    elif slot == 9:
        woods = _remove_fixed_light(ground, 320, 229, 1141.0,
                                    [(211, 369, 313, 505), (316, 390, 418, 561)])
        # A single continuous layer for the entire pan, including both stops.
        plate = ground[229:1462, 230:1576].copy()
        plate[:len(woods), 2:2+woods.shape[1]] = woods
        put(230, 229, [_terrain_detail(plate)], 1)
    elif slot == 10:
        # Follow the moving cloth to the very edge when the camera reaches x=610.
        cloth = [cv.copyMakeBorder(f, 0, 0, 0, 2, cv.BORDER_REPLICATE) for f in _laundry()]
        put(870, 451, cloth, 1, delay=20)
    elif slot == 11:
        # JP 1628.0..1629.0: the knife and the chef emerge from behind the left tree.
        x, y, leaves = foreground(ground, [
            (338, 260), (480, 260), (480, 288), (459, 298), (454, 310),
            (468, 314), (476, 323), (495, 333), (500, 350), (515, 363),
            (518, 381), (509, 398), (513, 405), (492, 415), (483, 429),
            (461, 444), (338, 444),
        ])
        put(x, y, [leaves], 3)
    elif slot == 15:
        # Match both visits to the same table, including the food in the current plate.
        x, y, table = foreground(ground, [(354, 517), (630, 517), (630, 664), (354, 664)])
        put(x, y, [table], 3)
    elif slot == 16:
        # JP 1984.1 and 2076.3 have different view origins (-88 and +80).
        # Translate the entire room down two tiles, including the black upper border.
        dy = 116
        y, x = np.nonzero(ground[:, :, :3].max(axis=2))
        require(y.max() + dy < len(ground), "No lower margin in the kitchen")
        plate = ground[:, x.min():x.max()+1]
        room = np.roll(plate, dy, axis=0)[:y.max()+dy+1]
        x0, y0 = 569-x.min(), 225+dy
        pot = room[y0:y0+154, x0:x0+77]
        put(569, y0, _kitchen_steam(pot), 1, delay=20)
        _open_window(pot)
        put(x.min(), 0, [room], 1)
    elif slot in LIFT:
        # Short maps clamp the camera at mapHeight - 568. Reuse the existing
        # black padding above the plate and clear its old lower edge in the same layer.
        dy = LIFT[slot]
        y, x = np.nonzero(ground[:, :, :3].max(axis=2))
        require(y.min() >= dy, f"No upper margin for {key}")
        plate = ground[:, x.min():x.max()+1]
        lifted = np.roll(plate, -dy, axis=0)
        if slot == 14:
            x0, y0 = 695-x.min(), 213-dy
            flue = lifted[y0:y0+116, x0:x0+116]
            background = Image.fromarray(flue.copy())
            smoke = [np.asarray(Image.alpha_composite(background, Image.fromarray(cell)))
                     for cell in _village_frames(0)]
            _open_window(flue)
            put(695, y0, smoke, 1, delay=20)
        plate = cv.copyMakeBorder(lifted[y.min()-dy:y.max()+1], 0, 0, 2, 1, cv.BORDER_REPLICATE)
        put(x.min()-2, y.min()-dy, [plate], 1)
    elif slot not in SIDES:
        raise ValueError(f"Unknown 806 field: {key}")
