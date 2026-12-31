"""Package the existing 7800108 cliff as a looping native map animation."""
from hashlib import sha256
from io import BytesIO

import numpy as np
from PIL import Image


MAP_ID = 3
CHIPS = (20182, 20183)
# EN 341..342.5: the cliff advances 50..51 pixels per frame in the
# 416-wide recording and repeats after 20 samples at 30 Hz. The registered
# plate has a matching pair of rows at 256 and 1756. Keep all samples opaque.
PHASES, TICKS = 20, 2
W, H = 25, 75
X, Y = 219, 207
LEFT, RIGHT, TOP = 235, 850, 256
COLUMNS, ROWS = 26, 16
PER_SHEET = 13


def objects():
    # Every successive band starts one frame later in the same doubled row.
    # 416 objects share two 986px sheets, including the wrap at frame 19.
    for col in range(COLUMNS):
        page, lane = divmod(col, PER_SHEET)
        for row in range(ROWS):
            yield dict(px=X+col*W, py=Y+row*H, pw=W, ph=H, sx=row*W, sy=lane*H,
                       chip_id=CHIPS[page], hit=0, has_img=1, b1=1, b2=PHASES,
                       b3=TICKS, z_layer=0, b5=0, alpha_pct=100)


def columns(plate):
    if plate.shape != (41*58, 19*58, 4):
        raise ValueError("Unexpected 780 cliff dimensions")
    for col in range(COLUMNS):
        x = X + col*W + np.arange(W)
        # The plate ends just inside both viewing edges. Mirror only those
        # margins. Source and destination coordinates are stored in placement.
        x = np.where(x < LEFT, 2*LEFT-1-x, np.where(x >= RIGHT, 2*RIGHT-1-x, x))
        area = plate[TOP:TOP+H*PHASES, x]
        if np.any(area[:, :, 3] != 255):
            raise ValueError("Transparent pixels on the 780 cliff")
        yield area.reshape(PHASES, H, W, 4)


def metadata(plate, objs):
    return dict(map=MAP_ID, source="780_sm03", generated=False,
                source_sha256=sha256(plate.tobytes()).hexdigest(),
                source_box=[LEFT, TOP, RIGHT, TOP+H*PHASES],
                target_box=[X, Y, X+COLUMNS*W, Y+ROWS*H], edge="mirror",
                chips=list(CHIPS), phases=PHASES, ticks=TICKS, rise=H, objects=objs)


def install(doc, pngs, plate):
    sm = doc["submaps"][MAP_ID]
    if sm["map_id"] != MAP_ID or sm["objs"] or any(sm["layers"]):
        raise ValueError("Expected the still 780 cliff")
    strips = iter(columns(plate))
    for cid in CHIPS:
        name = f"c780_fall_{cid}.png"
        if name in pngs or cid in dict(doc["chips"]):
            raise ValueError("780 cliff chip collision")
        atlas = np.zeros((986, 986, 4), dtype=np.uint8)
        for lane in range(PER_SHEET):
            frames = next(strips)
            for j in range(PHASES+ROWS-1):
                atlas[lane*H:(lane+1)*H, j*W:(j+1)*W] = frames[j % PHASES]
        buffer = BytesIO()
        Image.fromarray(atlas).save(buffer, format="PNG", compress_level=5)
        pngs[name] = buffer.getvalue()
        doc["chips"].append((cid, name))
    sm["objs"] = list(objects())
    return metadata(plate, sm["objs"])


def check(doc, sheets, plate, report):
    sm = doc["submaps"][MAP_ID]
    expected = list(objects())
    if (sm["map_id"] != MAP_ID or sm["objs"] != expected or report != metadata(plate, expected)
            or any(dict(doc["chips"]).get(cid) != f"c780_fall_{cid}.png" for cid in CHIPS)):
        raise ValueError("Incorrect 780 cliff animation")
    # Check every referenced cell, including the duplicate cells used at the seam.
    for col, frames in enumerate(columns(plate)):
        page, lane = divmod(col, PER_SHEET)
        sheet = sheets[CHIPS[page]]
        if sheet.shape != (986, 986, 4):
            raise ValueError("Incorrect 780 cliff sheet size")
        for j in range(PHASES+ROWS-1):
            cell = sheet[lane*H:(lane+1)*H, j*W:(j+1)*W]
            if not np.array_equal(cell, frames[j % PHASES]):
                raise ValueError(f"780 cliff phase mismatch at column {col}, cell {j}")
    return [len(expected), PHASES, TICKS, H]
