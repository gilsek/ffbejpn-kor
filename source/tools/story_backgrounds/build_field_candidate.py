"""Rebuild only the episode maps with depth/animation repairs, keeping the source packs intact."""
from __future__ import annotations

import argparse
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "tools"))

from story_backgrounds.field_layers import build_map, recipes


def build(bases, dest, areas=()):
    # Earlier folders take precedence, as in the staging bundle.
    inputs = {}
    targets = recipes(areas)
    if not targets:
        raise ValueError("No matching field layers")
    for name in sorted(targets):
        src = next((p/name for p in bases if (p/name).is_file()), None)
        if src is None:
            raise FileNotFoundError(name)
        inputs[name] = src
    dest.mkdir(exist_ok=False, parents=True)
    result = {}
    for name, src in inputs.items():
        report = build_map(src, dest/"cpks"/name, targets[name])
        result[name] = report
        print(name, len(report["fields"]), "maps", len(report["chips"]), "chips", flush=True)
    (dest/"manifest.json").write_text(json.dumps(dict(maps=result), indent=2) + "\n", encoding="utf-8")
    return result


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--base", action="append", required=True, type=Path,
                     help="Input CPK folder (repeatable, first match wins)")
    cli.add_argument("--area", action="append", default=[], help="Only these episodes")
    cli.add_argument("--out", type=Path, required=True)
    args = cli.parse_args()
    build(args.base, args.out, args.area)


if __name__ == "__main__":
    main()
