"""Scene-local shaft scenery for the cliff jump and the descending lift.

The installed field maps also serve other stories. Their platform is parked
at the top boundary, so scrolling the camera beyond that boundary exposes
the wrong floor. Stage this shot inside the field, on the layer below NPCs.
"""
from functools import lru_cache
from io import BytesIO
from pathlib import Path

import cv2
import numpy as np
from PIL import Image


VIDEO = Path(__file__).resolve().parents[2] / "build/out/story_reconstruct/796/videos/jp_3_Eh-jIjWNl_I.mp4"
LEFT = {603: 348, 701: 1100}
# 4 strips across, two rows. 12 moving phases fit in two 1920x2016 atlases.
W, H = 160, 504
PHASES = 12
LIFT = (117, 278)
NAMES = tuple(f"shaft796_{i}" for i in range(8)) + ("shaft796_lower",)


def filenames(scene):
    return [f"lift{scene}{i}.png" for i in range(3)]


def _png(image):
    out = BytesIO()
    image.save(out, format="PNG")
    return out.getvalue()


def _views():
    source = cv2.VideoCapture(str(VIDEO))
    try:
        if not source.isOpened() or abs(source.get(cv2.CAP_PROP_FPS) - 60) > .01:
            raise ValueError(f"Expected the original 60 fps cliff recording: {VIDEO}")

        def view(t):
            frame = round(t * 60)
            source.set(cv2.CAP_PROP_POS_FRAMES, frame)
            ok, image = source.read()
            if not ok or image.shape != (720, 406, 3) or abs(source.get(cv2.CAP_PROP_POS_FRAMES) - frame - 1) > .5:
                raise ValueError(f"Missing cliff reference at {t} s")
            return cv2.cvtColor(cv2.resize(image, (640, 1136), interpolation=cv2.INTER_CUBIC), cv2.COLOR_BGR2RGB)

        # The ledge is empty after the leap. Use the bottom of the same
        # locked shot before the first panel opens. Drop the OS bar in both.
        top, bottom = view(904.3), view(873.3)
        ledge = np.vstack([top[36:713], bottom[713:], np.repeat(bottom[-1:], 36, axis=0)])
        # Only the rock above the rim and left of the shaft. Close the loop
        # over 24 rows, at the same vertical speed as the 30 fps reference.
        band = view(918.5)[36:300, :520].copy()
        weight = np.arange(24, dtype=np.uint16)[:, None, None]
        band[:24] = (band[:24] * weight + band[240:] * (24 - weight)) // 24
        return Image.fromarray(ledge), np.concatenate((band[:240], band[:240, 400:520][:, ::-1]), axis=1)
    finally:
        source.release()


def _floor(chip):
    sheet = Image.open(BytesIO(chip)).convert("RGBA")
    if sheet.size != (986, 986):
        raise ValueError("Expected the original mapchip_0213_001 lift sheet")
    floor = Image.new("RGBA", (640, 1425))
    x, y = LIFT
    floor.alpha_composite(sheet.crop((0, 261, 928, 986)), (x, y))
    shaft = sheet.crop((0, 0, 116, 174))
    for bottom in range(y + 406, 0, -174):
        floor.alpha_composite(shaft, (x + 406, bottom - 174))
    floor.alpha_composite(sheet.crop((116, 0, 174, 116)), (x + 435, y + 348))
    return floor


@lru_cache(maxsize=1)
def _art(chip):
    ledge, wall = _views()
    floor = _floor(chip)
    pages = [Image.new("RGB", (W * PHASES, H * 4)) for _ in range(2)]
    for index in range(PHASES):
        backdrop = Image.fromarray(wall[(np.arange(floor.height) + index * 20) % len(wall)])
        backdrop.paste(floor, mask=floor)
        if index == 0:
            lower = backdrop.crop((0, H * 2, 640, floor.height))
        for row, page in enumerate(pages):
            for col in range(4):
                tile = backdrop.crop((col * W, row * H, (col + 1) * W, (row + 1) * H))
                page.paste(tile, (index * W, col * H))
    return ledge, lower, tuple(map(_png, pages))


def install(spec, scene, chip):
    """Add only non-colliding scene objects. Preserve the original pose cell coordinates."""
    left = LEFT[scene]
    ledge, lower, pages = _art(chip)
    names = filenames(scene)
    pose, = spec["extra_files"].values()
    pose = Image.open(BytesIO(pose)).convert("RGBA")
    lh = 1136 + 174 - 2 * H if scene == 603 else lower.height
    atlas = Image.new("RGBA", (640, pose.height + lh + (ledge.height if scene == 603 else 0)))
    atlas.paste(pose)
    atlas.paste(lower.crop((0, 0, 640, lh)), (0, pose.height))
    if scene == 603:
        atlas.paste(ledge, (0, pose.height + lh))
    if max(atlas.size) > 2048 or pose.width > atlas.width:
        raise ValueError("Unexpected pose dimensions")
    spec["extra_files"] = dict(zip(names, [_png(atlas), *pages], strict=True))
    spec["extra_resources"] = [dict(id=30001 + i, name=n) for i, n in enumerate(names)]
    for i, name in enumerate(NAMES):
        row, col = divmod(i, 4)
        if i < 8:
            view = dict(image_id=30002 + row, image_y=col * H, pos=(left + col * W, row * H),
                        size=(W, H), anime_setting=1, anime_pattern=PHASES, anime_frame=4)
        else:
            view = dict(image_id=30001, image_y=pose.height, pos=(left, 2 * H), size=(640, lh))
        spec["actors"].append(dict(name=name, event_id=200020 + i, layer=1, scale=100,
                                   dir="down", visible=scene == 701, **view))
    if scene == 603:
        spec["actors"].append(dict(name="ledge", event_id=200029, image_id=30001,
                                   image_y=pose.height + lh, pos=(left, 0), size=ledge.size,
                                   layer=1, scale=100, dir="down", visible=True))
    return spec
