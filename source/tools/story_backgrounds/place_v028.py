"""Measure restored backgrounds in the existing event-coordinate space.

Only the source captures are used for registration. The delivered backgrounds
and their hashes are the inputs to the tile compiler. Nothing writes to them.
"""
import argparse
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from hashlib import sha256
from io import BytesIO
import json
from pathlib import Path
import re
import sys

import cv2
import numpy as np
from PIL import Image

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "tools"))
import map_bin_compiler as mb

P = ROOT / "build/out/story_reconstruct"
O = P / "_remaster/_direct_restoration/collection_v2/edge_v1/delivery"
OUT = ROOT / "build/out/v028"
cv2.setNumThreads(1)


def read_json(p):
    return json.loads(p.read_text(encoding="utf-8-sig"))


def read_map(p):
    pack = mb._cpk.Cpk.load_bytes(p.read_bytes(), encoding="cp932")
    items = {q.filename: pack.file_bytes(q.toc_index) for q in pack.files}
    doc = mb.parse_map_bin(items["map.bin"])
    sheets = {cid: np.asarray(Image.open(BytesIO(items[name])).convert("RGBA"))
              for cid, name in doc["chips"]}
    return doc, items, sheets


def render(sm, sheets):
    if sm["objs"] or any(sm["layers"]) or len(sm["base_layer"]) != sm["w"] * sm["h"]:
        raise ValueError("Expected a simple background map")
    n = mb.TILE_PX
    frame = np.zeros((n * sm["h"], n * sm["w"], 4), dtype=np.uint8)
    frame[:, :, 3] = 255
    for i, (cid, tid) in enumerate(sm["base_layer"]):
        if (cid, tid) == (-1, -1):
            continue
        y, x = divmod(i, sm["w"])
        sy, sx = divmod(tid, mb.SHEET_COLS)
        frame[y*n:y*n+n, x*n:x*n+n] = sheets[cid][sy*n:sy*n+n, sx*n:sx*n+n]
    return frame


def content_box(frame):
    mask = np.max(frame[:, :, :3], axis=2) > 0
    mask &= frame[:, :, 3] != 0
    return list(cv2.boundingRect(mask.astype(np.uint8)))


def measure(old, capture):
    detector = cv2.SIFT_create(nfeatures=2400, contrastThreshold=0.014)
    new_k, new_d = detector.detectAndCompute(cv2.cvtColor(capture, cv2.COLOR_RGB2GRAY), None)
    old_k, old_d = detector.detectAndCompute(cv2.cvtColor(old, cv2.COLOR_RGBA2GRAY), None)
    if old_d is None or new_d is None or min(len(old_d), len(new_d)) < 2:
        return {}
    pairs = cv2.BFMatcher().knnMatch(new_d, old_d, k=2)
    matches = [a for a, b in pairs if a.distance < 0.77 * b.distance]
    if len(matches) < 4:
        return {}
    src = np.float32([new_k[m.queryIdx].pt for m in matches])
    dst = np.float32([old_k[m.trainIdx].pt for m in matches])
    matrix, keep = cv2.estimateAffinePartial2D(src, dst, method=cv2.RANSAC,
                                               ransacReprojThreshold=3.5, maxIters=5000)
    if matrix is None:
        return {}
    ii = keep.ravel().astype(bool)
    scale = float(matrix[0, 0])
    full, valid = cv2.estimateAffine2D(src, dst, method=cv2.RANSAC,
                                      ransacReprojThreshold=3.5, maxIters=5000)
    return dict(matches=len(matches), good=int(ii.sum()), scale=round(scale, 5),
                affine=full.round(5).tolist() if full is not None else None,
                inliers=int(valid.sum()) if valid is not None else 0,
                skew=round(float(matrix[1, 0]), 5),
                offset=np.median(dst[ii] - src[ii] * scale, axis=0).round(1).tolist(),
                shift=np.rint(np.median(dst[ii] - src[ii], axis=0)).astype(int).tolist(),
                spread=np.rint(np.ptp(dst[ii], axis=0)).astype(int).tolist())


def inputs():
    scenes = read_json(O / "scenes.json")
    main = [s for s in scenes if s["kind"] == "main"]
    if len(main) != 206 or len({s["slug"] for s in main}) != len(main):
        raise ValueError("Expected the 206 unique backgrounds from edge_v1")
    grouped = {}
    for r in main:
        a, c, m = re.fullmatch(r"(\d{3})/(?:cpk(\d{8})_)?sm(\d{2})", r["key"]).groups()
        files = list((P / a).glob(f"{c or '2*'}.cpk"))
        if len(files) != 1 or int(m) in grouped.get(files[0], {}):
            raise ValueError(r["key"])
        grouped.setdefault(files[0], {})[int(m)] = r
    return grouped


def align(item):
    f, rows = item
    doc, _, sheets = read_map(f)
    results = []
    for sm in doc["submaps"]:
        idx = sm["map_id"]
        if idx not in rows:
            continue
        r = rows[idx]
        old = render(sm, sheets)
        cap = np.asarray(Image.open(O / r["capture"]).convert("RGB"))
        if list(cap.shape[1::-1]) != r["size"]:
            raise ValueError(r["slug"])
        if sha256((O / r["file"]).read_bytes()).hexdigest() != r["sha256"]:
            raise ValueError("Unexpected background hash " + r["slug"])
        results.append(dict(slug=r["slug"], map=f.name, sm=idx, size=r["size"],
                            canvas=list(old.shape[1::-1]), box=content_box(old),
                            **measure(old, cap)))
    if len(results) != len(rows):
        raise ValueError(f"Submap mismatch {f}")
    print(f"{f.name} {len(results)} backgrounds", flush=True)
    return results


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("--jobs", type=int, default=3)
    args = p.parse_args()
    with ThreadPoolExecutor(max_workers=args.jobs) as pool:
        result = [r for batch in pool.map(align, inputs().items()) for r in batch]
    OUT.mkdir(exist_ok=True, parents=True)
    (OUT / "alignment.json").write_text(json.dumps(result, ensure_ascii=False, indent=2), "utf-8")
    print("SIFT inlier counts", Counter(min(10, r.get("good", 0)) for r in result))
