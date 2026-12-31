"""Camera limits, field lighting and timed effects in episode 823."""
from functools import lru_cache
from hashlib import sha256
from pathlib import Path

import cv2 as cv
import numpy as np

from story_backgrounds.field_layers import require

MAP = "29823100.cpk"
# The client limits the camera even with the lower dialogue panel open.
EXTRA_ROWS = {f"{MAP}:{i}": n for i, n in ((0, 7), (1, 4), (3, 3), (4, 3), (5, 3), (9, 4), (10, 3), (11, 4))}
TARGETS = set(EXTRA_ROWS) | {f"{MAP}:{i}" for i in (6, 7, 8)}
CAMERA_ONLY = {f"{MAP}:0", f"{MAP}:11"}


def event_height(slot, height):
    """All 19 event headers declare the entire map, including unused slots."""
    rows = EXTRA_ROWS.get(f"{MAP}:{slot}", 0)
    if rows:
        require(height == {0: 25, 1: 20, 3: 20, 4: 20, 5: 20, 9: 23, 10: 40, 11: 20}[slot],
                f"Unexpected 823 source height {slot}/{height}")
    return height + rows


@lru_cache(maxsize=6)
def _recording(section):
    name, digest = {
        2: ("jp_s2_Xrwfhe8PvBA.mp4", "d4ba64c3d0b5f095046a9ac0889b48a776a65e4308ee05ef4f7c0e163d01e4be"),
        3: ("jp_s3_iVpUMJdfnhU.mp4", "d0cedddee4a58ca48ada95c9f2e9971ec931d3157cd0d7bc08f79de3a0ce2454"),
        4: ("jp_s4_qT94nUonNbc.mp4", "a1a304dcc2ecaddd68b93721abb7a0caece55b00a893808a2ab1ac0b96a32db4"),
        5: ("jp_s5_P9upKnIVC3c.mp4", "4b7d4f11e0a554e99de298e8f43995f01fd134f269afb98f4d9da3fade4f9e1e"),
        7: ("jp_s7_EnW_-zWU_Lw.mp4", "6704872a3ddb31feeed4179ed46cf6281d7e97784437d9656746ac1ccf37fc4b"),
        8: ("jp_s8_otwwGcUUEIk.mp4", "10f62397be11fa7ed63b8a5a2a4ab59771abfc35615b2405f6f63d7647bde1dc"),
    }[section]
    video = Path(__file__).resolve().parents[3] / "build/out/story_reconstruct/823/videos" / name
    require(sha256(video.read_bytes()).hexdigest() == digest, "Unexpected 823 recording")
    return video


def _frames(first, count, step, section=3, height=310):
    cap = cv.VideoCapture(str(_recording(section)))
    try:
        require(cap.set(cv.CAP_PROP_POS_FRAMES, first), "Missing 823 training sequence")
        for i in range(count):
            if i:
                for _ in range(step - 1):
                    require(cap.grab(), "Incomplete 823 sequence")
            ok, raw = cap.read()
            require(ok and raw.shape[:2] == (480, 854), "Unexpected 823 frame")
            yield cv.cvtColor(raw[:height, 289:569], cv.COLOR_BGR2RGB)
    finally:
        cap.release()


def arena_dust():
    """JP 824.2–824.4. The ground plume precedes the white flash."""
    shots = _frames(24724, 5, 2, 7)
    floor = next(shots)[154:234, 68:212].astype(np.int16)
    # Tile offsets relative to frame 24724. Subtract on the same floor pixels
    # so the camera shake does not appear as a second moving tile grid.
    dy, dx = np.indices((80, 144))
    edge = np.minimum.reduce((dx, 143-dx, dy, 79-dy, np.full_like(dx, 5)))
    for shot, (x, y) in zip(shots, [(-1, 1), (-1, 1), (0, 0), (0, 2)], strict=True):
        rgb = shot[154+y:234+y, 68+x:212+x]
        delta = (rgb.astype(np.int16) - floor).mean(axis=2)
        light = cv.GaussianBlur(delta, (5, 5), 1.2)
        alpha = (np.clip((light - 5) * 6, 0, 225) * edge / 5).astype(np.uint8)
        # The blade and the robots are separate moving actors.
        alpha[np.ptp(rgb, axis=2) > 44] = 0
        for centre in ((18, 71), (112, 73)):
            cv.ellipse(alpha, centre, (17, 12), 0, 0, 360, 0, -1)
        yield np.dstack((rgb, alpha))


def upper_flash():
    """JP 826.03–826.13. The first spark is above the two later cuts."""
    for shot in _frames(24781, 4, 1, 7):
        rgb = shot[:75, 100:212]
        alpha = np.clip((rgb.min(axis=2).astype(np.int16) - 140) * 4, 0, 255).astype(np.uint8)
        # Exclude small, disconnected highlights on the departing robot.
        _, labels, stats, _ = cv.connectedComponentsWithStats((alpha > 0).astype(np.uint8))
        alpha[stats[labels, cv.CC_STAT_AREA] < 48] = 0
        yield np.dstack((rgb, alpha))


def arena_impact():
    """JP 824.60-825.13. Isolate the expanding wave from the cracked floor."""
    floor = next(_frames(24760, 1, 1, 7, 308)).astype(np.int16)
    for i, shot in enumerate(_frames(24738, 9, 2, 7, 308)):
        light = (shot.astype(np.int16) - floor).mean(axis=2)
        alpha = np.clip((light - 10) * 2.5, 0, 255).astype(np.uint8)
        if i >= 5:
            # The camera jolts a few pixels. Reject the edges of the armour.
            alpha[133:206, 111:163] = 0
        yield np.dstack((shot, alpha))


def axe_arc():
    """JP 390.03–390.13. The two incoming robots are separate actors."""
    for shot in _frames(11701, 4, 1, 7):
        rgb = shot[144:288, :100]
        red, green, blue = rgb.astype(np.int16).transpose(2, 0, 1)
        light = np.maximum(red - green - 30, np.minimum(green, blue) - 145)
        alpha = np.clip(light * 5, 0, 255).astype(np.uint8)
        # Reject the small robot without cutting a rectangular notch in the arc.
        cv.ellipse(alpha, (81, 103), (17, 9), 0, 0, 360, 0, -1)
        yield np.dstack((rgb, alpha))


def corridor_impact():
    """JP 862.60–862.87. Only the outer ring reaches the lower right here."""
    for shot in _frames(25878, 5, 2, 7):
        rgb = shot[90:308]
        red, green, blue = rgb.astype(np.int16).transpose(2, 0, 1)
        light = np.maximum(red - blue - 45, green - 140)
        alpha = np.clip(light * 4, 0, 255).astype(np.uint8)
        # Keep the continuous ring as it crosses PNK-2. Fixed cutouts also
        # erase the wave in the frames where it fully covers the robot.
        _, labels, stats, _ = cv.connectedComponentsWithStats((alpha > 15).astype(np.uint8))
        alpha[stats[labels, cv.CC_STAT_AREA] < 500] = 0
        alpha[labels == 0] = 0
        yield np.dstack((rgb, alpha))


def corridor_flashes():
    """Three short sparks at the left edge, then a diagonal streak."""
    for i, shot in enumerate(_frames(25825, 39, 1, 7)):
        if i not in (0, 1, 2, 20, 21, 22, 30, 31, 32, 35, 36, 37):
            continue
        rgb = shot[:76, :112]
        alpha = np.clip((rgb.min(axis=2).astype(np.int16) - 185) * 4, 0, 255)
        yield np.dstack((rgb, alpha.astype(np.uint8)))


def blade_contact():
    """JP 471.37-471.43: retain only the bright radial streak at contact."""
    for shot in _frames(14141, 3, 1, 5):
        rgb = shot[60:172, 56:168]
        alpha = np.clip((rgb.min(axis=2).astype(np.int16) - 190) * 5, 0, 255)
        yield np.dstack((rgb, alpha.astype(np.uint8)))


def arena_flashes():
    """Two separate hits at 826.97–827.07 and 827.17–827.27, centred on the blade."""
    for i, shot in enumerate(_frames(24809, 10, 1, 7)):
        if i in (3, 4, 5):
            continue
        rgb = shot[5:175, 114:276].copy()
        light = np.minimum(rgb[:, :, 1], rgb[:, :, 2]).astype(np.int16)
        alpha = np.clip((light - 105) * 2, 0, 255).astype(np.uint8)
        alpha[106:, :80] = alpha[106:, 95:] = 0
        yield np.dstack((rgb, alpha))


def impact_frames():
    """The plume at 503.5–504.7 s follows the climber once. Exclude horns and cliff."""
    empty = next(_frames(501 * 30, 1, 1))[:100, 108:168].astype(np.int16)
    for frame, height in zip(_frames(15105, 7, 6), (55, 68, 86, 100, 100, 99, 97), strict=True):
        rgb = frame[:100, 108:168]
        light = (rgb.astype(np.int16) - empty).mean(axis=2)
        alpha = np.clip((light - 13) * 3.5, 0, 255).astype(np.uint8)
        alpha[height:] = 0
        yield cv.resize(np.dstack((rgb, alpha)), (138, 230), interpolation=cv.INTER_LINEAR)


def landing_frames():
    """A second puff forms below the boots at JP 504.0, after the recoil."""
    # The expanding lower edge reaches row 197 on the final frame.
    region = np.s_[130:206, 78:198]
    clear = next(_frames(15168, 1, 1))[region].astype(np.int16)
    for frame in _frames(15120, 5, 6):
        rgb = frame[region]
        delta = (rgb.astype(np.int16) - clear).mean(axis=2)
        alpha = np.clip((delta - 9) * 4, 0, 245).astype(np.uint8)
        alpha[-6:] = (alpha[-6:] * np.linspace(1, 0, 6)[:, None]).astype(np.uint8)
        yield np.dstack((rgb, alpha))


def _sunlight(slot, put):
    # Fixed camera intervals. Smooth the luminance change only, excluding
    # actors and the animated stall. Never composite the source terrain.
    section, start, top = {1: (2, 562, 186), 6: (4, 620, 370),
                           7: (5, 65, 186), 8: (5, 482, 186)}[slot]
    samples = np.stack([f[:160, :172].mean(axis=2).astype(np.float32)
                        for f in _frames(start * 30, 7, 24, section)])
    mask = np.ones_like(samples[0])
    if slot == 1:
        mask[58:, 86:195] = 0
    elif slot == 6:
        mask[86:123, 70:112] = mask[107:, 132:189] = 0
    else:
        mask[24:, 92:190] = 0
    def smooth(a):
        return cv.GaussianBlur(a, (0, 0), 7)
    weight = smooth(mask)
    y, x = np.indices(mask.shape)
    ramp = np.clip(np.minimum(171-x, 159-y) / 32, 0, 1)
    ramp *= np.clip((y-38) / 16, 0, 1)
    phases = []
    for diff in samples - samples.min(axis=0):
        intensity = smooth(np.minimum(diff, 65) * mask) / np.maximum(weight, .32)
        alpha = np.clip((intensity - 3) * 1.35 * ramp, 0, 82).astype(np.uint8)
        rgba = np.empty((279, 393, 4), np.uint8)
        rgba[:, :, :3] = (255, 235, 175)
        rgba[:, :, 3] = cv.resize(alpha[38:], (393, 279))
        phases.append(rgba)
    loop = phases + phases[-2:0:-1]
    put(230, top + 87, loop, 1, 24)
    if slot == 6:
        # JP 90–95 s shows the same light farther down the road. The camera
        # centers at y=1315 there, versus y=938 after the ambush.
        put(230, top + 87 + (1315 - 938), loop, 1, 24)


def _arena(ground, put):
    # The pan to x=1126 crosses two incomplete rows and the right edge.
    # Preserve the 58-pixel floor grid and leave existing cells untouched.
    y, x = np.mgrid[350:1071, 232:1458]
    base = ground[350:1071, 232:1458]
    missing = (base[:, :, :3].max(axis=2) < 4) & ((x > 1170) | (y >= 1048))
    patch = ground[np.where(y >= 975, y-116, y), np.where(x >= 1170, x-348, x)].copy()
    patch[~missing] = 0
    put(1324, 350, [patch[:626, 1092:]], 1)
    put(1180, 976, [patch[626:, 948:]], 1)
    put(232, 1048, [patch[698:, :948]], 1)


# JP 561.73–563.80 s. Frames are at 30 Hz, the event clock at 60 Hz.
DUEL_FRAMES = (16852, 16854, 16856, 16862, 16876, 16878, 16879, 16881,
               16882, 16885, 16886, 16891, 16896, 16900, 16904, 16906)
RIDGE_FRAMES = (18284, 18288, 18290, 18295, 18300, 18306)  # last is exclusive


def _duel():
    # Combine clear parts of the two stances. Neither frame alone exposes
    # the snow under both fighters. Keep the transient slash and dust.
    clear = next(_frames(16620, 1, 1, 8))
    dodge = next(_frames(16870, 1, 1, 8))
    clear[:, :104] = dodge[:, :104]
    clear[:, 160:] = dodge[:, 160:]
    background = clear[48:272, 20:260].astype(np.int16)
    for i, shot in enumerate(_frames(DUEL_FRAMES[0], DUEL_FRAMES[-1] - DUEL_FRAMES[0] + 1, 1, 8),
                             DUEL_FRAMES[0]):
        if i not in DUEL_FRAMES:
            continue
        rgb = shot[48:272, 20:260]
        delta = np.max(np.abs(rgb.astype(np.int16) - background), axis=2)
        alpha = np.clip((delta - 19) * 10, 0, 255).astype(np.uint8)
        alpha = cv.morphologyEx(alpha, cv.MORPH_CLOSE, np.ones((5, 5), np.uint8))
        alpha = cv.medianBlur(alpha, 3)
        yield np.dstack((rgb, alpha))


def memory_atlas():
    """JP 594.0-596.3 s lights and two separate rows for the earlier duel."""
    atlas = np.zeros((3 * 456 + 2 * 224, 8 * 256, 4), np.uint8)
    atlas[:3 * 456] = 255
    for i, frame in enumerate(_frames(17820, 24, 3, section=8, height=480)):
        frame[120:282, 94:168] = 255
        frame[:, :2] = frame[:, -2:] = 255
        frame[frame[:, :, 1] < 202] = 255
        x, y = i % 8 * 256, i // 8 * 456
        atlas[y:y+456, x:x+256, :3] = cv.resize(frame, (256, 456))
    for i, frame in enumerate(_duel()):
        x, y = i % 8 * 240, 3 * 456 + i // 8 * 224
        atlas[y:y+224, x:x+240] = frame
    # The unused strip after the eight duel cells holds the sparks at the
    # bottom of the ridge shot. Exclude the dialogue border and the snow.
    for n, shot in enumerate(_frames(RIDGE_FRAMES[0], RIDGE_FRAMES[-1] - RIDGE_FRAMES[0], 1, 8),
                             RIDGE_FRAMES[0]):
        if n in RIDGE_FRAMES:
            y = 3 * 456 + RIDGE_FRAMES.index(n) * 42
            cell = atlas[y:y+42, 1920:2032]
            light = shot[265:307, 108:220].min(axis=2).astype(np.int16)
            cell[:, :, :3] = 255
            cell[:, :, 3] = np.clip((light - 148) * 3, 0, 255)
    return atlas


def _side_edges(ground, put, left, top, bottom):
    # The street and ridge mosaics span x=232..863 inside a 640-unit view.
    # Continue the adjacent pixels under the outer trim of the client.
    for y in range(top, bottom, 480):
        row = ground[y:min(y+480, bottom)]
        put(left, y, [np.repeat(row[:, 234:235], 234-left, axis=1)], 1)
        put(861, y, [np.repeat(row[:, 860:861], left+640-861, axis=1)], 1)


def _upper_road(put):
    # JP 134.73: the road is empty above row 298. The mosaic starts at
    # y=232 and has gaps across both roofs. Keep the sun on its own layer.
    shot = next(_frames(4042, 1, 1, section=4))
    road = cv.resize(shot[:298, 1:279], (636, 681))
    road = cv.copyMakeBorder(road, 0, 0, 2, 2, cv.BORDER_REPLICATE)
    alpha = np.clip((680 - np.arange(681)) * 4, 0, 255).astype(np.uint8)
    rgba = np.dstack((road, np.broadcast_to(alpha[:, None], road.shape[:2])))
    # Three strips fit the existing chip shelves and the 48-file map template.
    for y in range(0, 681, 227):
        put(228, 136 + y, [rgba[y:y+227]], 1)


def _sky(ground, put):
    # The two top tiles include dark rectangular seams above the clouds.
    # Match the clear sky to the middle tile without touching the moon.
    shot = next(_frames(2940, 1, 1, section=8))
    sky = cv.resize(shot[:74, 1:279], (632, 168)).astype(np.int16)
    sky += ground[280, 550, :3].astype(np.int16) - np.median(
        sky[40:80, 270:360], axis=(0, 1)).astype(np.int16)
    sky = cv.copyMakeBorder(np.clip(sky, 0, 255).astype(np.uint8), 0, 0, 4, 4, cv.BORDER_REPLICATE)
    alpha = np.minimum((167 - np.arange(168)) * 10, 255).astype(np.uint8)
    put(230, 227, [np.dstack((sky, np.broadcast_to(alpha[:, None], sky.shape[:2])))], 1)


def _camp(put):
    # At 110 s he is still on the right. The bottom of the original map ends
    # at y=2042, just above the raised panel when the camera reaches camp.
    before = next(_frames(3300, 1, 1, section=8))
    ledge = cv.resize(before, (640, 709))[523:703, 1:459]
    fade = np.minimum(np.indices(ledge.shape[:2])[0] * 3.6, 255).astype(np.uint8)
    put(231, 1909, [np.dstack((ledge, fade))], 1)
    # JP 113.8 s: the actor has walked left, exposing the missing lower-right
    # ledge. The camera is locked at (229,1386) until the return pan.
    shot = next(_frames(3414, 1, 1, section=8))
    patch = cv.resize(shot, (640, 709))[470:703, 431:639]
    y, x = np.indices(patch.shape[:2])
    alpha = np.minimum(np.minimum(x * 11, y * 5), 255).astype(np.uint8)
    put(661, 1856, [np.dstack((patch, alpha))], 1)
    # The edge of the flame flickers independently of the tripod at 110-111.2 s.
    fire = [cv.cvtColor(cv.resize(f[207:235, 266:278], (27, 64)), cv.COLOR_RGB2RGBA)
            for f in _frames(3300, 18, 2, section=8)]
    put(837, 1859, fire, 1, 2)


def _edges(slot, shots, put):
    # In the 640-wide client the panel exposes world y=216..892. The old
    # mosaic covers only 232..885. Exclude JP panel trim at source row 308.
    clean = np.median(shots[:, :308, 1:279], axis=0).astype(np.uint8)
    if slot == 5:
        # At 508.50 the climber is mid-screen. He crosses the top edge later.
        clean[:40] = shots[0, :40, 1:279]
    still = cv.resize(clean, (644, 708))
    for start, stop, reverse in [(22, 79, True), (667, 708, False)]:
        strip = still[start:stop]
        ramp = np.indices(strip.shape[:2])[0]
        if reverse:
            ramp = ramp[::-1]
        alpha = np.minimum(ramp * 9, 255).astype(np.uint8)
        put(226, 186 + start, [np.dstack((strip, alpha))], 1)
    for x in (0, 624):
        strip = still[46:699, x:x+20]
        ramp = np.indices(strip.shape[:2])[1]
        alpha = np.minimum((ramp if x else ramp[:, ::-1]) * 24, 255).astype(np.uint8)
        put(226 + x, 232, [np.dstack((strip, alpha))], 1)
    if slot == 3:
        # Moving lava crosses the old upper-right tile seam at (776, 278).
        y, x = np.indices((100, 138))
        alpha = np.clip(np.minimum(x, 99-y) * 14, 0, 255).astype(np.uint8)
        lava = [np.dstack((cv.resize(f[:308, 1:279], (644, 708))[18:118, 506:], alpha))
                for f in shots]
        put(732, 204, lava, 1, 2)


def build(key, ground, put):
    # JP 485.4–486.93 s and 494.5–496.03 s are clear of the runner.
    # At 508.5–510.03 s the climber is already above the low bank of mist.
    slot = int(key.split(":")[1])
    if slot == 8:
        # JP 458: the lower path is clear. Remove the pair of boots baked
        # into the mosaic while both combatants are still above the pillars.
        still = cv.resize(next(_frames(13740, 1, 1, 5))[:308], (640, 704))
        patch = still[436:516, 242:374]
        y, x = np.indices(patch.shape[:2])
        alpha = np.clip(np.minimum.reduce((x, 131-x, y, 79-y)) * 15, 0, 255).astype(np.uint8)
        put(472, 622, [np.dstack((patch, alpha))], 1)
    if slot == 6:
        _side_edges(ground, put, 228, 736, 1785)
        _upper_road(put)
    if slot in (1, 6, 7, 8):
        _sunlight(slot, put)
        if slot != 1:
            return
    if slot == 1:
        # The street plate covers y=232..886. Extend only the narrow margins
        # visible above the shop roof and beneath the road in the wide pan.
        strip = ground[232:887, 232:1751]
        put(232, 213, [np.repeat(strip[:1], 19, axis=0)], 1)
        put(232, 887, [np.repeat(strip[-1:], 12, axis=0)], 1)
        put(228, 232, [np.repeat(strip[:, :1], 4, axis=1)], 1)
        put(1751, 232, [np.repeat(strip[:, -1:], 5, axis=1)], 1)
        return
    if slot == 9:
        _arena(ground, put)
        return
    if slot == 10:
        _side_edges(ground, put, 230, 356, 2043)
        _sky(ground, put)
        _camp(put)
        return
    if slot == 4:
        # The recovered snow bed is grey even after fade-in. Lift only the
        # bright snow behind the runner, leaving trees and sprite contrast intact.
        snow = ground[232:885, 234:866, :3].astype(np.float32)
        alpha = np.clip((snow.min(axis=2) - 92) * 4.6, 0, 238).astype(np.uint8)
        put(234, 232, [np.dstack((np.full_like(snow, 255, dtype=np.uint8), alpha))], 1)
    first, top, bottom = {3: (14562, 20, 305), 4: (14835, 20, 305), 5: (15255, 216, 305)}[slot]
    source = np.stack(list(_frames(first, 24, 2)))
    _edges(slot, source, put)
    if slot == 4:
        # JP 492.17-492.40: only the snowy fir tips occlude his feet on entry.
        tree = ground[635:841, 714:864].copy()
        green = tree[:, :, 1].astype(np.int16) - tree[:, :, 0]
        tree[green < 12] = 0
        put(714, 635, [tree], 3)
    shots = source[:, top:bottom, 3:277].astype(np.float32)
    # Keep the transient light only. No terrain, actors or panel pixels in the loops.
    low = np.percentile(shots, 10, axis=0)
    frames = []
    for shot in shots:
        delta = shot - low
        if slot == 3:
            # Mask the moving lava behind the ridge. Preserve red haze and gold sparks.
            light = np.where(low[:, :, 0] < 118, delta[:, :, 0] - 7, 0)
            colour = np.where((delta[:, :, 1] > 24)[:, :, None], [255, 182, 66], [242, 62, 12])
        else:
            light = delta.mean(axis=2) - (13 if slot == 4 else 6)
            colour = np.full_like(shot, 255)
        alpha = np.clip(light * 1.25, 0, 205).astype(np.uint8)
        rgba = np.dstack((colour, alpha)).astype(np.uint8)
        frames.append(cv.resize(rgba, (632, round((bottom - top) * 2.3))))
    put(234, 184 + round(top * 2.3), frames, 3, 2)
