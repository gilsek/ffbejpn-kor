"""Idempotent corrections for build/engine_overlay/gl_battle_text_ko.json.

The GL/CoW battle bundle localizer (jp_battle_source.localize_gl_battle_bundle) reads this
table to translate monster names, skill cast names and raw `MST_*` tokens found inside
`wbet57nF` / `bV34YIJQ` / `Wp39QX52`. Keep late review fixes here so the table can be
re-patched without hand-editing the 215 KB single-line JSON.

Usage:
  python -I -X utf8 build/patch_gl_battle_text_ko.py [--check]

`--check` only reports drift (exit code 1 when the file is out of date).
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
TABLE_PATH = ROOT / "build" / "engine_overlay" / "gl_battle_text_ko.json"

# skill_id -> (Korean name, English source name kept in skills_by_name)
SKILL_RENAMES: dict[str, tuple[str, str]] = {
    # v0.2.1-hotfix2 review: "Spirit Burn" is 영혼 연소 in FFBE-KO, not 영혼의 불꽃.
    "900182": ("영혼 연소", "Spirit Burn"),
}


def apply(doc: dict, *, dry_run: bool = False) -> list[str]:
    changes: list[str] = []
    by_id = doc.get("skills_by_id") or {}
    by_name = doc.get("skills_by_name") or {}
    for sid, (ko, en) in sorted(SKILL_RENAMES.items()):
        old_id = by_id.get(sid)
        if old_id != ko:
            changes.append(f"skills_by_id[{sid}]: {old_id!r} -> {ko!r}")
            if not dry_run:
                by_id[sid] = ko
        old_name = by_name.get(en)
        if old_name != ko:
            changes.append(f"skills_by_name[{en!r}]: {old_name!r} -> {ko!r}")
            if not dry_run:
                by_name[en] = ko
        # Drop stale reverse keys that would resurrect the old wording.
        for key, val in list(by_name.items()):
            if val == old_id and key != en and old_id != ko:
                changes.append(f"skills_by_name[{key!r}] dropped (stale {old_id!r})")
                if not dry_run:
                    by_name.pop(key, None)
    return changes


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--check", action="store_true", help="report drift without writing")
    args = ap.parse_args(argv)

    doc = json.loads(TABLE_PATH.read_text(encoding="utf-8"))
    changes = apply(doc, dry_run=args.check)
    for line in changes:
        print(line)
    if not changes:
        print("gl_battle_text_ko.json already up to date")
        return 0
    if args.check:
        print(f"drift detected: {len(changes)} change(s) pending")
        return 1
    TABLE_PATH.write_text(
        json.dumps(doc, ensure_ascii=False, separators=(",", ":")) + "\n",
        encoding="utf-8",
    )
    print(f"wrote {TABLE_PATH.relative_to(ROOT)} ({len(changes)} change(s))")
    return 0


if __name__ == "__main__":
    sys.exit(main())
