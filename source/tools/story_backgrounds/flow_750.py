"""Replay the JP waterfall chip over the five still locations in area 750."""
from hashlib import sha256
from io import BytesIO
import json
import os
from pathlib import Path
import subprocess
from tempfile import TemporaryDirectory

from PIL import Image

from story_backgrounds.native_711 import read_cpk


MAP = "29750100.cpk"
SOURCE = "111010300.cpk"
CHIP = "mapchip_0027_501.png"
DIGEST = "eef04a7bfb26644126323fca7c98c611278b9b229af1140002fa15df6cfe9bd1"
VIDEO = "750/videos/jp_full_LTU_4hCw9tE.mp4"
VIDEO_HASH = "4a31d353d8d245fa540d3616fa7913e76e2b64dc2dce0b5c90cf08c4aeb0e34f"
SHEETS = {20170: "c750_flow_jp.png", 20171: "c750_flow_shade.png"}
# Register 4 consecutive phases (10 frames apart at 60 Hz) against the
# moving water, using the stationary ground to recover camera offsets.
# The two positions on map 6 are a single continuous walking scene.
VIEWS = {
    2: ("7500201", [(465, 232.44, 231.99)]),
    3: ("7500207", [(665, 232.48, 305.36), (685, 232.47, 766.75)]),
    4: ("7500401", [(1184, 232.46, 232.25)]),
    5: ("7500407", [(1509, 232.52, 232.20)]),
    6: ("7500501", [(1670, 164.57, 239.29), (1705, 396.77, 297.50)]),
}


def cell(width, sy, x, y, ground, edge=None, cut=(0, 0)):
    return dict(sx=464 if width == 58 else 232 if sy == 812 else 0,
                sy=sy, width=width, height=116 if sy == 812 else 232,
                x=x, y=y, ground=ground, edge=edge, cutX=cut[0], cutY=cut[1])


# A separate chip cancels the average light already present in the filmed
# backgrounds. Ground is measured luminance under the native translucent
# object. Three cells also need the outline of an occluding bank.
CELLS = {
    "narrow": cell(58, 232, 0, 0, 60),
    "narrow_end": cell(58, 464, 0, 232, 64),
    "rapids": cell(116, 812, 0, 464, 60),
    "stream": cell(116, 232, 116, 0, 45),
    "stones": cell(116, 464, 116, 232, 71),
    "spray": cell(116, 812, 116, 464, 83),
    "lake": cell(116, 464, 232, 0, 94),
    "cave": cell(116, 232, 348, 0, 21),
    "cave_end": cell(116, 464, 348, 232, 24),
    "cave_spray": cell(116, 812, 348, 464, 23),
    "rim": cell(58, 232, 464, 232, 53, "rim", (464, 696)),
    "bank": cell(116, 812, 464, 0, 55, "bank", (0, 696)),
    "path": cell(116, 812, 464, 116, 64, "path", (0, 812)),
}


def fall(name, x, y, *, flip=False, near=False, darken=True, height=None):
    c = CELLS[name]
    h = height or c["height"]
    args = dict(px=x, py=y, pw=c["width"], ph=h, hit=0, has_img=1, b5=int(flip), alpha_pct=100)
    if darken:
        yield dict(args, sx=c["x"], sy=c["y"], chip_id=20171, b1=0, b2=0, b3=0, z_layer=0)
    clipped = c["edge"] is not None
    yield dict(args, sx=c["cutX"] if clipped else c["sx"], sy=c["cutY"] if clipped else c["sy"],
               chip_id=20171 if clipped else 20170, b1=1, b2=4, b3=10, z_layer=3 if near else 1)


def objects(mid, *, revision=11):
    if mid == 2:
        yield from fall("rim", 697, 211)
        yield from fall("bank", 726, 443, flip=True)
        # The restoration removed the near column on the right-hand edge.
        for y in range(37, 1366, 232):
            yield from fall("narrow", 842, y, darken=False, near=True)
    elif mid == 3:
        for y in (223, 455):
            yield from fall("narrow", 262, y)
        yield from fall("narrow_end", 262, 687)
        yield from fall("rapids", 175, 833)
        yield from fall("path", 291, 833, flip=True)
    elif mid == 4:
        yield from fall("stream", 668, 124)
        yield from fall("stones", 668, 356)
        yield from fall("spray", 610, 531)
        yield from fall("spray", 726, 531, flip=True)
        if revision >= 12:
            # The right strip is the left edge of the wide falls, continuing
            # down to the rocks at y=763 in the filmed view.
            for y in (67, 299, 531):
                yield from fall("stream", 842, y, darken=False)
            yield from fall("stones", 842, 763, darken=False)
        else:
            for y in (181, 413):
                yield from fall("narrow", 845, y, darken=False)
            yield from fall("narrow_end", 845, 645, darken=False)
    elif mid == 5:
        for x, y in ((204, 124), (436, 182)):
            yield from fall("lake", x, y)
            yield from fall("spray", x-58, y+174)
            yield from fall("spray", x+58, y+174, flip=True)
    elif mid == 6:
        yield from fall("cave", 194, 248)
        yield from fall("cave_end", 194, 480)
        yield from fall("cave_spray", 136, 654)
        yield from fall("cave_spray", 252, 654, flip=True)
        # The near waterfall passes in front of Ryunan at 1708.5s. The
        # shadow stays below the actor rather than darkening the sprite.
        for y in range(248, 1408, 232):
            yield from fall("cave", 891, y, near=True)
    else:
        raise ValueError(f"No filmed waterfall on 750/{mid}")


def shade(chip):
    encoder = Path(__file__).with_name("WaterfallShade.cs")
    cmd = ("$ErrorActionPreference='Stop'; Add-Type -Path $env:FFBE_SHADE -ReferencedAssemblies "
           "System.Drawing,System.Web.Extensions; "
           "[WaterfallShade]::Build([Console]::In.ReadToEnd(),$env:FFBE_IN,$env:FFBE_OUT)")
    with TemporaryDirectory() as tmp:
        source = Path(tmp) / CHIP
        dest = Path(tmp) / SHEETS[20171]
        source.write_bytes(chip)
        subprocess.run(["powershell.exe", "-NoProfile", "-NonInteractive", "-Command", cmd],
                       input=json.dumps(list(CELLS.values())).encode("ascii"), check=True,
                       env=dict(os.environ, FFBE_SHADE=str(encoder.resolve()),
                                FFBE_IN=str(source), FFBE_OUT=str(dest)))
        return dest.read_bytes()


# The captured 640 px band contains letterbox pixels on both sides and
# a bright sliver of old water at x=863. Mirror only the neighbouring
# terrain underneath the moving objects. No still or atlas is repainted.
# Each tuple is (world x, source world x, width).
MARGINS = ((232, 240, 8), (863, 854, 9))


def margins(sm):
    if sm["map_id"] not in (2, 3, 4, 5):
        return
    if sm["w"] != 20 or sm["h"] != (42 if sm["map_id"] == 3 else 28):
        raise ValueError("Unexpected 750 margin geometry")
    for x, source, width in MARGINS:
        col, offset = divmod(source, 58)
        for row in range(4, sm["h"]-4):
            chip, tile = sm["base_layer"][row*sm["w"]+col]
            if chip < 0 or chip in SHEETS or not 0 <= tile < 17*17 or offset+width > 58:
                raise ValueError("Missing terrain under 750 margin")
            sy, sx = divmod(tile, 17)
            yield dict(px=x, py=row*58, pw=width, ph=58, hit=0, has_img=1,
                       chip_id=chip, sx=sx*58+offset, sy=sy*58, b1=0, b2=0,
                       b3=0, b5=1, alpha_pct=100, z_layer=0)


def placement(sm, revision):
    if revision >= 12:
        yield from margins(sm)
    yield from objects(sm["map_id"], revision=revision)


def metadata(files, maps, revision):
    return dict(source=SOURCE, chip=CHIP, video=VIDEO, video_sha256=VIDEO_HASH, generated=False,
                encoder=sha256(Path(__file__).with_name("WaterfallShade.cs").read_bytes()).hexdigest(),
                sheets={name: sha256(files[name]).hexdigest() for name in SHEETS.values()},
                cells=CELLS, maps=[dict(map=mid, mission=m, views=list(map(list, views)),
                                       objects=list(placement(maps[mid], revision)))
                                   for mid, (m, views) in VIEWS.items()])


def install(doc, pngs, pack_dir, *, revision=11):
    maps = {sm["map_id"]: sm for sm in doc["submaps"]}
    if not VIEWS.keys() <= maps.keys() or any(maps[m]["objs"] or any(maps[m]["layers"]) for m in VIEWS):
        raise ValueError("Expected five still 750 maps")
    if SHEETS.keys() & dict(doc["chips"]).keys() or set(SHEETS.values()) & pngs.keys():
        raise ValueError("750 water chip collision")
    chip = read_cpk(pack_dir / SOURCE)[CHIP]
    if sha256(chip).hexdigest() != DIGEST:
        raise ValueError("Unexpected 750 water chip")
    pngs[SHEETS[20170]] = chip
    pngs[SHEETS[20171]] = shade(chip)
    doc["chips"].extend(SHEETS.items())
    for mid in VIEWS:
        maps[mid]["objs"] = list(placement(maps[mid], revision))
    return metadata(pngs, maps, revision)


def check(doc, files, report, *, revision=11):
    maps = {sm["map_id"]: sm for sm in doc["submaps"]}
    chips = dict(doc["chips"])
    if (not SHEETS.items() <= set(doc["chips"]) or sha256(files[SHEETS[20170]]).hexdigest() != DIGEST
            or not VIEWS.keys() <= maps.keys() or report != metadata(files, maps, revision)):
        raise ValueError("750 water chip or registration mismatch")
    images = {k: Image.open(BytesIO(files[name])).convert("RGBA") for k, name in SHEETS.items()}
    counts = {}
    for mid in VIEWS:
        sm = maps[mid]
        if sm["objs"] != list(placement(sm, revision)) or any(sm["layers"]):
            raise ValueError(f"750 water placement mismatch on {mid}")
        count = 0
        for o in sm["objs"]:
            x, y, w, h = (o[k] for k in ("sx", "sy", "pw", "ph"))
            frames = o["b2"] or 1
            if (not 0 <= o["px"] <= sm["w"]*58-w or not 0 <= o["py"] <= sm["h"]*58-h
                    or x+frames*w > 986 or y+h > 986):
                raise ValueError("750 water bounds")
            if o["chip_id"] not in images:
                images[o["chip_id"]] = Image.open(BytesIO(files[chips[o["chip_id"]]])).convert("RGBA")
            sheet = images[o["chip_id"]]
            cells = [sheet.crop((x+w*k, y, x+w*(k+1), y+h)) for k in range(frames)]
            if any(not c.getbbox() for c in cells) or len({c.tobytes() for c in cells}) != frames:
                raise ValueError("750 water frame missing")
            count += int(frames == 4)
        counts[mid] = count
    return counts
