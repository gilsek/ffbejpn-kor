"""Native four-cell map animation for the filmed waterfalls in 29780100."""
from hashlib import sha256, file_digest
from io import BytesIO
import json
import os
from pathlib import Path
import subprocess
from tempfile import TemporaryDirectory

import numpy as np
from PIL import Image


MAP = "29780100.cpk"
VIDEO = "780/videos/en_full_6GfycMy7TY4.mp4"
VIDEO_HASH = "daf88a30114cee5037f99da2401be2f1fc38b45294f3972c46a79ae5bceb10d9"
# Calibrated on fixed ground in the 424 x 720 crop (x=428). Each group of
# four samples spans one cycle. Stay below the SKIP and pause buttons.
VIEWS = {
    8: dict(start=786, offsets=[6, 11, 16, 21, 26, 31, 37, 43, 47, 52, 57, 62],
            left=255.2, top=226.1, inliers=302, missions=["7800307", "7800401"],
            windows=[[110, 0, 167, 48], [166, 0, 249, 81], [250, 0, 331, 124],
                     [330, 38, 361, 150], [360, 51, 400, 157]]),
    9: dict(start=1043, offsets=[5, 10, 15, 20, 25, 30, 35, 40, 45, 50, 55, 60],
            left=226.4, top=226.3, inliers=311, missions=["7800405"],
            windows=[[2, 51, 79, 142], [2, 141, 110, 203], [199, 0, 344, 47]]),
    10: dict(start=1072, offsets=[6, 11, 16, 21, 27, 32, 37, 42],
             left=226.2, top=226.3, inliers=703, missions=["7800408"],
             windows=[[173, 0, 254, 46], [144, 45, 289, 112], [328, 0, 368, 52],
                      [328, 51, 412, 84], [295, 83, 422, 152]]),
    # During the final pan the island moves down two source pixels per three
    # frames. Each sample is from a different phase, before the fade starts.
    16: dict(start=2262, offsets=[54, 57, 63, 66], pan_y=[0, 2, 6, 8],
             left=214.7, top=230.6, scale=1/1.553, inliers=368, missions=["7800801"],
             windows=[[6, 51, 38, 96], [38, 51, 85, 91], [85, 51, 126, 70],
                      [100, 0, 147, 55], [147, 0, 217, 27]]),
}
# sheet, submap, world x/y, width/height, source y. Four cells run horizontally.
STRIPS = (
    (0, 8, 421, 229, 232, 116, 0),
    (0, 8, 653, 229, 232, 232, 116),
    (0, 9, 232, 229, 174, 174, 348),
    (0, 9, 232, 403, 174, 174, 522),
    (0, 9, 516, 229, 232, 116, 696),
    (0, 10, 435, 229, 232, 174, 812),
    (1, 10, 667, 229, 232, 232, 0),
    (1, 16, 224, 230, 232, 174, 232),
    (1, 16, 456, 230, 116, 58, 406),
)


def objects(slot):
    return [(sheet, dict(px=x, py=y, pw=w, ph=h, sx=0, sy=sy, chip_id=20180+sheet,
                         hit=0, has_img=1, b1=1, b2=4, b3=10, z_layer=0, b5=0, alpha_pct=100))
            for sheet, mid, x, y, w, h, sy in STRIPS if mid == slot]


def samples(path, view):
    steps = view["offsets"]
    if len(steps) % 4 or steps != sorted(set(steps)):
        raise ValueError("Bad phase order")
    pan = view.get("pan_y", [0] * len(steps))
    if len(pan) != len(steps) or min(pan) < 0 or max(pan) > 512:
        raise ValueError("Invalid waterfall camera offsets")
    height = 208 + max(pan)
    raw = subprocess.check_output([
        "ffmpeg", "-nostdin", "-v", "error", "-ss", str(view["start"]), "-i", str(path),
        "-vf", f"crop=424:{height}:428:0", "-frames:v", str(steps[-1]+1),
        "-pix_fmt", "gray", "-f", "rawvideo", "-"])
    stride = 424 * height
    if len(raw) != stride * (steps[-1]+1):
        raise ValueError("Incomplete 780 source recording")
    return b"".join(raw[i*stride+424*y:i*stride+424*(y+208)] for i, y in zip(steps, pan))


def install(doc, pngs, source, *, coast=False):
    path = source / VIDEO
    with path.open("rb") as f:
        if file_digest(f, "sha256").hexdigest() != VIDEO_HASH:
            raise ValueError("Different 780 source recording; re-register water")
    selected = {mid: view for mid, view in VIEWS.items() if coast or mid != 16}
    views = {s["map_id"]: s for s in doc["submaps"] if s["map_id"] in selected}
    if views.keys() != selected.keys() or any(s["objs"] or any(s["layers"]) for s in views.values()):
        raise ValueError("Expected still waterfall maps")
    result = dict(source=VIDEO, sha256=VIDEO_HASH, crop=[428, 0, 424, 208], fps=30,
                  animation=[1, 4, 10], generated=False, sheets=[], maps=[])
    encoder = Path(__file__).with_name("WaterfallAtlas.cs")
    result["encoder"] = sha256(encoder.read_bytes()).hexdigest()
    cmd = ("$ErrorActionPreference='Stop'; Add-Type -Path $env:FFBE_WATER -ReferencedAssemblies "
           "System.Drawing,System.Web.Extensions; "
           "[WaterfallAtlas]::Pack([Console]::In.ReadToEnd(),$env:FFBE_SHEET)")
    with TemporaryDirectory() as tmp:
        for mid, view in selected.items():
            payload = samples(path, view)
            (Path(tmp) / str(mid)).write_bytes(payload)
            strips = [s for _, s in objects(mid)]
            views[mid]["objs"] = strips
            result["maps"].append(dict(map=mid, **view, sample_hash=sha256(payload).hexdigest(),
                                       objects=strips))
        for sheet in (0, 1):
            cid, name = 20180+sheet, f"c780_flow_{sheet}.png"
            if cid in dict(doc["chips"]) or name in pngs:
                raise ValueError("Waterfall chip collision")
            out = Path(tmp) / name
            job = [dict(view, samples=str(Path(tmp) / str(mid)),
                        strips=[s for n, s in objects(mid) if sheet == n])
                   for mid, view in selected.items()]
            subprocess.run(["powershell.exe", "-NoProfile", "-NonInteractive", "-Command", cmd],
                           input=json.dumps(job).encode("ascii"), check=True,
                           env=dict(os.environ, FFBE_WATER=str(encoder.resolve()), FFBE_SHEET=str(out)))
            pngs[name] = out.read_bytes()
            doc["chips"].append((cid, name))
            result["sheets"].append(dict(id=cid, name=name, sha256=sha256(pngs[name]).hexdigest()))
    check(doc, pngs, result, coast=coast)
    return result


def check(doc, files, report, *, coast=False):
    if (report["source"] != VIDEO or report["sha256"] != VIDEO_HASH or
            [m["map"] for m in report["maps"]] != [n for n in VIEWS if coast or n != 16] or
            [s["id"] for s in report["sheets"]] != [20180, 20181]):
        raise ValueError("Unexpected waterfall registration")
    images = {}
    for s in report["sheets"]:
        data = files[s["name"]]
        if sha256(data).hexdigest() != s["sha256"] or dict(doc["chips"])[s["id"]] != s["name"]:
            raise ValueError("Waterfall atlas mismatch")
        images[s["id"]] = np.asarray(Image.open(BytesIO(data)).convert("RGBA"))
    regions = {}
    for info in report["maps"]:
        mid = info["map"]
        sm = next(m for m in doc["submaps"] if m["map_id"] == mid)
        strips = [obj for _, obj in objects(mid)]
        if (sm["objs"] != strips or info["objects"] != strips or
                any(info[k] != v for k, v in VIEWS[mid].items())):
            raise ValueError(f"Waterfall layer drift on {mid}")
        count = 0
        for obj in strips:
            h, w, sy = obj["ph"], obj["pw"], obj["sy"]
            cells = images[obj["chip_id"]][sy:sy+h, :4*w].reshape(h, 4, w, 4)
            if len({sha256(c.tobytes()).digest() for c in cells.transpose(1, 0, 2, 3)}) != 4:
                raise ValueError("Missing animation phase")
            y, x = np.where(cells[:, :, :, 3].max(axis=1) > 0)
            scale = VIEWS[mid].get("scale", 428/640)
            u = np.floor((x + obj["px"] - info["left"]) * scale)
            v = np.floor((y + obj["py"] - info["top"]) * scale)
            ok = np.zeros(len(u), bool)
            for l, t, r, b in VIEWS[mid]["windows"]:
                ok |= (u >= l) & (v >= t) & (u+1 < r) & (v+1 < b)
            if not ok.all() or np.any((v < 50) & ((u < 100) | (u >= 370))):
                raise ValueError("Movement extends outside filmed water")
            count += len(u)
        regions[mid] = count
    return regions
