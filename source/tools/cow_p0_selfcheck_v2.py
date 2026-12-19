#!/usr/bin/env python3
import json
import subprocess
import sys
from pathlib import Path

import numpy as np
from PIL import Image

ROOT = Path(__file__).resolve().parents[1]
BASE = ROOT / "build/out/cow_ref/p0_baseline"
COMPARE = ROOT / "tools/cow_p0_compare.py"
OUT = BASE / "p0_compare_v2_selfcheck.json"

SELF = [
    ("s2_entry", "s2_entry_1.png", "s2_entry_2.png", "p0_mask_screen2.json"),
    ("s2_level21", "s2_level21_1.png", "s2_level21_2.png", "p0_mask_screen2.json"),
    ("s2_scroll_bottom", "s2_scroll_bottom_1.png", "s2_scroll_bottom_2.png", "p0_mask_screen2.json"),
    ("s3_00", "s3_00_1.png", "s3_00_2.png", "p0_mask_screen3.json"),
    ("s3_01", "s3_01_1.png", "s3_01_2.png", "p0_mask_screen3.json"),
    ("s3_21", "s3_21_1.png", "s3_21_2.png", "p0_mask_screen3.json"),
    ("s3_99", "s3_99_1.png", "s3_99_2.png", "p0_mask_screen3.json"),
]

FAIL = [
    ("s2_reset_covered", "s2_level21_1.png", "s2_level21_reset_covered.png", "p0_mask_screen2.json"),
    ("s2_party_covered", "s2_level21_1.png", "s2_level21_party_covered.png", "p0_mask_screen2.json"),
    ("s3_wheel_covered", "s3_21_1.png", "s3_21_wheel_covered.png", "p0_mask_screen3.json"),
    ("s3_cancel_covered", "s3_21_1.png", "s3_21_cancel_covered.png", "p0_mask_screen3.json"),
]

FAILDIR = BASE / "fail_cases"
PATCH_RECT = [470, 196, 56, 50]


def make_small_cover():
    src = np.asarray(Image.open(BASE / "s2_entry_1.png").convert("RGB"))
    base = np.asarray(Image.open(BASE / "s2_entry_2.png").convert("RGB"))
    other = np.asarray(Image.open(BASE / "s3_00_2.png").convert("RGB"))
    x, y, w, h = PATCH_RECT
    out = src.copy()
    out[y:y + h, x:x + w] = other[y:y + h, x:x + w]
    p = FAILDIR / "s2_reset_small_covered.png"
    Image.fromarray(out).save(p)
    return p, base


def run(ref, new, mask):
    rep = Path(str(new) + ".v2.json")
    cp = subprocess.run([sys.executable, "-X", "utf8", str(COMPARE),
                         "--ref", str(ref), "--new", str(new),
                         "--mask", str(mask), "--report", str(rep), "--quiet"],
                        capture_output=True, text=True)
    doc = json.loads(rep.read_text(encoding="utf-8"))
    rep.unlink()
    doc["rc"] = cp.returncode
    return doc


def main():
    doc = {"thresholds": {"static_diff_level": 8, "static_component_max": 64,
                          "static_mae_max": 1.0, "static_same_min": 99.0,
                          "dynamic_mae_max": 3.0},
           "selfcheck": [], "failcases": [], "synthetic_small_cover": []}
    ok = 0
    for name, a, b, m in SELF:
        d = run(BASE / a, BASE / b, BASE / m)
        doc["selfcheck"].append({"case": name, "result": d["result"], "rc": d["rc"],
                                 "static": d["static"], "dynamic": d["dynamic"]})
        ok += 1 if d["result"] == "PASS" else 0
    for name, ref, img, m in FAIL:
        d = run(BASE / ref, FAILDIR / img, BASE / m)
        doc["failcases"].append({"case": name, "result": d["result"], "rc": d["rc"],
                                 "static": d["static"], "dynamic": d["dynamic"]})
    p, ref = make_small_cover()
    d = run(BASE / "s2_entry_2.png", p, BASE / "p0_mask_screen2.json")
    old_pass = d["static"]["same_pct"] >= 99.0 and d["static"]["mae"] <= 1.0
    doc["synthetic_small_cover"].append({
        "case": "s2_reset_small_covered", "rect": PATCH_RECT, "px": PATCH_RECT[2] * PATCH_RECT[3],
        "result": d["result"], "rc": d["rc"], "static": d["static"], "dynamic": d["dynamic"],
        "old_rules_pass": bool(old_pass)})
    doc["selfcheck_pass"] = ok
    doc["selfcheck_total"] = len(SELF)
    doc["failcase_all_failed"] = all(f["result"] == "FAIL" for f in doc["failcases"])
    doc["small_cover_failed_by_block_rule"] = (
        doc["synthetic_small_cover"][0]["result"] == "FAIL"
        and doc["synthetic_small_cover"][0]["old_rules_pass"])
    OUT.write_text(json.dumps(doc, indent=2) + "\n", encoding="utf-8")
    print(json.dumps({"selfcheck": [ok, len(SELF)],
                      "failcases": [f["result"] for f in doc["failcases"]],
                      "small_cover": [doc["synthetic_small_cover"][0]["result"],
                                      doc["synthetic_small_cover"][0]["old_rules_pass"]],
                      "out": str(OUT)}, ensure_ascii=False))
    return 0 if (ok == len(SELF) and doc["failcase_all_failed"]
                 and doc["small_cover_failed_by_block_rule"]) else 1


if __name__ == "__main__":
    sys.exit(main())
