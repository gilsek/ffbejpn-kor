#!/usr/bin/env python3
"""Audit all 284 Altema/Twitter vortex_banner hash PNGs for clutter, watermarks, badges, and alpha loss."""

from __future__ import annotations

import argparse
import json
import sys
from collections import Counter
from pathlib import Path

import numpy as np
from PIL import Image

for _stream in (sys.stdout, sys.stderr):
    if _stream is not None and hasattr(_stream, "reconfigure"):
        try:
            _stream.reconfigure(encoding="utf-8", errors="replace")
        except Exception:
            pass

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "tools"))
import banner_auto_pipeline as bap  # noqa: E402

EVENT_ART_PATH = ROOT / "build/engine_overlay/jp_event_art.json"
VB_DIR = ROOT / "build/out/jp_offline/engine/static/client/files/ko/vortex_banner"
AUDIT_PATH = ROOT / "translations/banners-ko/vortex_284_audit.json"
SUMMARY_PATH = ROOT / "translations/banners-ko/vortex_284_audit_summary.json"

CLUTTER_KINDS = ("copyright", "new_badge", "period_badge", "bottom_disclaimer", "other_clutter")


def _collect_284() -> list[dict]:
    doc = json.loads(EVENT_ART_PATH.read_text(encoding="utf-8"))
    art = doc["art"]
    by_area = doc["by_area"]
    seen: dict[str, dict] = {}
    for aid, fname in by_area.items():
        info = art.get(fname)
        if not (isinstance(info, dict) and info.get("path")):
            continue
        base = Path(info["path"]).name
        if base.startswith("name_"):
            continue
        if base not in seen:
            seen[base] = {"file": base, "standin_name": fname, "area_ids": []}
        seen[base]["area_ids"].append(aid)
    return [seen[k] for k in sorted(seen)]


def _pixel_stats(img_path: Path) -> dict:
    with Image.open(img_path) as im:
        rgba = np.array(im.convert("RGBA"))
    h, w, _ = rgba.shape
    alpha = rgba[..., 3]
    trans_pct = round(float(np.mean(alpha < 255) * 100.0), 2)
    outer_trans_pct = round(
        float(
            np.mean(
                np.concatenate([
                    alpha[:4, :].ravel(),
                    alpha[h - 4 :, :].ravel(),
                    alpha[:, :4].ravel(),
                    alpha[:, w - 4 :].ravel(),
                ])
                < 255
            )
            * 100.0
        ),
        2,
    )
    return {
        "size": [w, h],
        "transparent_pct": trans_pct,
        "outer_transparent_pct": outer_trans_pct,
        "opaque_outer_box": trans_pct < 1.0,
    }


def _audit_batch(batch_items: list[dict], model: str = "gemini-flash") -> dict[str, list[dict]]:
    parts: list[dict] = []
    meta_lines = []
    for idx, it in enumerate(batch_items, 1):
        parts.append(bap._b64_part(VB_DIR / it["file"]))
        meta_lines.append(f'{idx}. file="{it["file"]}"')

    prompt = f"""Inspect these {len(batch_items)} JP game banners (640x240px, images 1..{len(batch_items)}).
Do NOT translate anything. ONLY detect unwanted scraping clutter, watermarks, badges, or frame damage that should be removed to restore a clean original banner:

Categories (`kind`):
1. "copyright": e.g. "©SQUARE ENIX", "©..." watermarks (often bottom-right).
2. "new_badge": e.g. "NEW" badge (often top-left).
3. "period_badge": e.g. "本日最終日!", "本日HH:MMまで!", "開催中", "あとN日", date strings like "10/11 11:59まで".
4. "bottom_disclaimer": small fine-print notice at bottom like "※イベントで獲得した..." or "※...".
5. "other_clutter": UI buttons, arrows, clipped edges, screenshot artifacts, or extra overlays not part of banner art.

Metadata:
{chr(10).join(meta_lines)}

For EACH banner, return `clutter`: a list of detected items (empty list `[]` if completely clean).
Each item: {{"kind": "<one of 5>", "text": "<exact text or short desc>", "bbox": {{"x": 0.0, "y": 0.0, "w": 0.0, "h": 0.0}}}} (percentage 0..100 relative to that 640x240 banner).

Return JSON: {{"banners": [{{"file": "<file>", "clutter": [...]}}]}}"""

    parts.append({"type": "text", "text": prompt})
    res = bap._keyrouter_call(parts, model=model)
    return {b["file"]: b.get("clutter", []) for b in res.get("banners", [])}


def run_audit(batch_size: int = 4, model: str = "gemini-flash") -> None:
    items = _collect_284()
    audit: dict[str, dict] = json.loads(AUDIT_PATH.read_text(encoding="utf-8")) if AUDIT_PATH.is_file() else {}
    pending = [it for it in items if it["file"] not in audit or "clutter" not in audit[it["file"]]]
    print(f"[AUDIT 284] total={len(items)}, cached={len(items) - len(pending)}, pending={len(pending)} (batch_size={batch_size})")

    for i in range(0, len(pending), batch_size):
        chunk = pending[i : i + batch_size]
        try:
            res = _audit_batch(chunk, model=model)
        except Exception as exc:
            print(f"[AUDIT fallback 2x] {[x['file'] for x in chunk]}: {type(exc).__name__}: {str(exc)[:160]}")
            res = {}
            for sub_i in range(0, len(chunk), 2):
                res.update(_audit_batch(chunk[sub_i : sub_i + 2], model=model))

        for it in chunk:
            fn = it["file"]
            if fn not in res:
                res.update(_audit_batch([it], model=model))
            pstats = _pixel_stats(VB_DIR / fn)
            audit[fn] = {
                "file": fn,
                "standin_name": it["standin_name"],
                "area_ids": it["area_ids"],
                **pstats,
                "clutter": res.get(fn, []),
            }
        bap._atomic_write_json(AUDIT_PATH, audit)
        print(f"[AUDIT 284] {min(i + batch_size, len(pending))}/{len(pending)} done (cached={len(audit)}/{len(items)})")

    # Build summary
    kind_counts: Counter[str] = Counter()
    examples: dict[str, list[dict]] = {k: [] for k in CLUTTER_KINDS}
    examples["opaque_outer_box"] = []
    clean_count = 0
    opaque_box_count = 0

    for it in items:
        row = audit[it["file"]]
        clutter = row.get("clutter", [])
        kinds_in_row = {c.get("kind") for c in clutter if c.get("kind") in CLUTTER_KINDS}
        for k in kinds_in_row:
            kind_counts[k] += 1
            if len(examples[k]) < 5:
                texts = [c.get("text", "") for c in clutter if c.get("kind") == k]
                examples[k].append({"file": it["file"], "texts": texts})
        if row.get("opaque_outer_box"):
            opaque_box_count += 1
            if len(examples["opaque_outer_box"]) < 5:
                examples["opaque_outer_box"].append({"file": it["file"], "transparent_pct": row["transparent_pct"]})
        if not kinds_in_row and not row.get("opaque_outer_box"):
            clean_count += 1

    summary = {
        "total_banners": len(items),
        "completely_clean": clean_count,
        "has_any_issue": len(items) - clean_count,
        "opaque_outer_box": opaque_box_count,
        "clutter_counts": {k: kind_counts[k] for k in CLUTTER_KINDS},
        "examples": examples,
    }
    bap._atomic_write_json(SUMMARY_PATH, summary)
    print("\n=== VORTEX 284 AUDIT SUMMARY ===")
    print(json.dumps(summary, ensure_ascii=False, indent=2))


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--batch-size", type=int, default=4)
    ap.add_argument("--model", default="gemini-flash")
    args = ap.parse_args()
    run_audit(batch_size=args.batch_size, model=args.model)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
