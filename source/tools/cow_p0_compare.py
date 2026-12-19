#!/usr/bin/env python3
import argparse
import json
import sys
from pathlib import Path

import numpy as np
from PIL import Image

STATIC_MAE_MAX = 1.0
STATIC_SAME_MIN = 99.0
DYNAMIC_MAE_MAX = 3.0
STATIC_DIFF_LEVEL = 8
STATIC_COMPONENT_MAX = 64


def load_rgb(path):
    im = Image.open(path)
    if im.mode in ("RGBA", "LA", "P"):
        im = im.convert("RGBA")
        bg = Image.new("RGBA", im.size, (0, 0, 0, 255))
        im = Image.alpha_composite(bg, im).convert("RGB")
    else:
        im = im.convert("RGB")
    return np.asarray(im, dtype=np.int16)


def rect_mask(shape, rects):
    mask = np.zeros(shape[:2], dtype=bool)
    h, w = shape[:2]
    for r in rects:
        x, y, rw, rh = [int(v) for v in r]
        x0, y0 = max(0, x), max(0, y)
        x1, y1 = min(w, x + rw), min(h, y + rh)
        if x1 > x0 and y1 > y0:
            mask[y0:y1, x0:x1] = True
    return mask


def band_rects(mask, row_gap, col_gap, pad):
    rows = np.flatnonzero(mask.any(axis=1))
    rects = []
    if rows.size == 0:
        return rects
    bands = []
    start = prev = rows[0]
    for r in rows[1:]:
        if r - prev > row_gap:
            bands.append((start, prev))
            start = r
        prev = r
    bands.append((start, prev))
    for y0, y1 in bands:
        sub = mask[y0:y1 + 1]
        cols = np.flatnonzero(sub.any(axis=0))
        if cols.size == 0:
            continue
        cstart = cprev = cols[0]
        segs = []
        for c in cols[1:]:
            if c - cprev > col_gap:
                segs.append((cstart, cprev))
                cstart = c
            cprev = c
        segs.append((cstart, cprev))
        for x0, x1 in segs:
            rects.append([int(x0 - pad), int(y0 - pad),
                          int(x1 - x0 + 1 + 2 * pad), int(y1 - y0 + 1 + 2 * pad)])
    return rects


def merge_rects(rects):
    out = [list(r) for r in rects]
    changed = True
    while changed:
        changed = False
        res = []
        used = [False] * len(out)
        for i in range(len(out)):
            if used[i]:
                continue
            a = list(out[i])
            for j in range(i + 1, len(out)):
                if used[j]:
                    continue
                b = out[j]
                if a[0] < b[0] + b[2] and b[0] < a[0] + a[2] and \
                   a[1] < b[1] + b[3] and b[1] < a[1] + a[3]:
                    nx, ny = min(a[0], b[0]), min(a[1], b[1])
                    a = [nx, ny, max(a[0] + a[2], b[0] + b[2]) - nx,
                         max(a[1] + a[3], b[1] + b[3]) - ny]
                    used[j] = True
                    changed = True
            res.append(a)
        out = res
    return out


def region_metrics(a, b, mask):
    total = int(mask.sum())
    if total == 0:
        return None
    da = a[mask].astype(np.int32)
    db = b[mask].astype(np.int32)
    delta = np.abs(da - db)
    mae = float(delta.mean())
    pixel_max = delta.max(axis=1) if delta.ndim > 1 else delta
    same = float((pixel_max == 0).mean() * 100.0)
    return {"px": total, "mae": round(mae, 4), "same_pct": round(same, 4)}


def label_components(flags):
    try:
        import cv2
    except ImportError:
        cv2 = None
    if cv2 is not None:
        n, _, stats, _ = cv2.connectedComponentsWithStats(
            flags.astype(np.uint8), connectivity=8)
        areas = [int(stats[i, cv2.CC_STAT_AREA]) for i in range(1, n)]
        return areas
    h, w = flags.shape
    seen = np.zeros((h, w), dtype=bool)
    areas = []
    for y0, x0 in zip(*np.nonzero(flags)):
        if seen[y0, x0]:
            continue
        area = 0
        stack = [(int(y0), int(x0))]
        seen[y0, x0] = True
        while stack:
            y, x = stack.pop()
            area += 1
            for dy in (-1, 0, 1):
                ny = y + dy
                if ny < 0 or ny >= h:
                    continue
                for dx in (-1, 0, 1):
                    nx = x + dx
                    if nx < 0 or nx >= w or seen[ny, nx] or not flags[ny, nx]:
                        continue
                    seen[ny, nx] = True
                    stack.append((ny, nx))
        areas.append(area)
    return areas


def static_block_metrics(a, b, mask):
    inside = mask
    delta = np.abs(a - b).max(axis=2) > STATIC_DIFF_LEVEL
    flags = delta & inside
    areas = label_components(flags)
    largest = max(areas) if areas else 0
    return {"diff_px": int(flags.sum()), "components": len(areas),
            "max_component_px": int(largest)}



def main(argv=None):
    ap = argparse.ArgumentParser(prog="cow_p0_compare")
    ap.add_argument("--ref")
    ap.add_argument("--new")
    ap.add_argument("--mask")
    ap.add_argument("--mask-out")
    ap.add_argument("--report")
    ap.add_argument("--emit-mask", action="store_true")
    ap.add_argument("--exclude", default=None,
                    help="JSON list of rects excluded from both regions")
    ap.add_argument("--row-gap", type=int, default=2)
    ap.add_argument("--col-gap", type=int, default=6)
    ap.add_argument("--pad", type=int, default=4)
    ap.add_argument("--min-px", type=int, default=6)
    ap.add_argument("--quiet", action="store_true")
    args = ap.parse_args(argv)

    if not args.ref or not args.new:
        ap.error("--ref and --new are required")

    a = load_rgb(args.ref)
    b = load_rgb(args.new)
    if a.shape != b.shape:
        print("FAIL size mismatch %s vs %s" % (a.shape, b.shape))
        return 2

    if args.emit_mask:
        delta = np.abs(a - b).max(axis=2) if a.ndim == 3 else np.abs(a - b)
        mask = delta > 0
        rects = band_rects(mask, args.row_gap, args.col_gap, args.pad)
        rects = [r for r in rects if r[2] * r[3] >= args.min_px]
        rects = merge_rects(rects)
        rects.sort(key=lambda r: (r[1], r[0]))
        exclude = json.loads(args.exclude) if args.exclude else []
        doc = {"image_size": [int(a.shape[1]), int(a.shape[0])],
               "exclude": exclude, "dynamic": rects}
        out = args.mask_out or args.mask
        if not out:
            json.dump(doc, sys.stdout, indent=2)
            return 0
        Path(out).write_text(json.dumps(doc, indent=2) + "\n", encoding="utf-8")
        if not args.quiet:
            print("mask %s dynamic_rects=%d excluded=%d" % (out, len(rects), len(exclude)))
        return 0

    if not args.mask:
        ap.error("--mask is required for comparison")
    doc = json.loads(Path(args.mask).read_text(encoding="utf-8"))
    exclude = doc.get("exclude", [])
    dynamic = doc.get("dynamic", [])
    ex_mask = rect_mask(a.shape, exclude)
    dyn_mask = rect_mask(a.shape, dynamic) & ~ex_mask
    stat_mask = ~(ex_mask | dyn_mask)

    dyn = region_metrics(a, b, dyn_mask)
    stat = region_metrics(a, b, stat_mask)
    block = static_block_metrics(a, b, stat_mask) if stat is not None else None

    checks = []
    if stat is not None:
        checks.append(("static_mae", stat["mae"] <= STATIC_MAE_MAX,
                       "%s <= %.1f" % (stat["mae"], STATIC_MAE_MAX)))
        checks.append(("static_same", stat["same_pct"] >= STATIC_SAME_MIN,
                       "%s%% >= %.1f%%" % (stat["same_pct"], STATIC_SAME_MIN)))
    if block is not None:
        checks.append(("static_block", block["max_component_px"] <= STATIC_COMPONENT_MAX,
                       "max_component_px %d <= %d (diff=%d level>%d)"
                       % (block["max_component_px"], STATIC_COMPONENT_MAX,
                          block["diff_px"], STATIC_DIFF_LEVEL)))
    if dyn is not None:
        checks.append(("dynamic_mae", dyn["mae"] <= DYNAMIC_MAE_MAX,
                       "%s <= %.1f" % (dyn["mae"], DYNAMIC_MAE_MAX)))
    ok = all(c[1] for c in checks) and bool(checks)

    report = {"ref": args.ref, "new": args.new, "mask": args.mask,
              "image_size": [int(a.shape[1]), int(a.shape[0])],
              "static": stat, "dynamic": dyn, "static_block": block, "checks": [
                  {"name": n, "ok": v, "detail": d} for n, v, d in checks],
              "result": "PASS" if ok else "FAIL"}
    if report["static"] is not None and block is not None:
        report["static"].update(block)
    if args.report:
        Path(args.report).write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    if not args.quiet:
        print("%s %s vs %s" % (report["result"], Path(args.ref).name, Path(args.new).name))
        if stat:
            print("  static  px=%d mae=%.4f same=%.4f%%" % (stat["px"], stat["mae"], stat["same_pct"]))
        if block:
            print("  block   diff=%d comps=%d max_px=%d" %
                  (block["diff_px"], block["components"], block["max_component_px"]))
        if dyn:
            print("  dynamic px=%d mae=%.4f same=%.4f%%" % (dyn["px"], dyn["mae"], dyn["same_pct"]))
        for n, v, d in checks:
            print("  %-12s %s (%s)" % (n, "ok" if v else "NG", d))
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
