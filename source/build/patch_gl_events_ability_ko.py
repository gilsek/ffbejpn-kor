"""Localize the last English v0.2.1 GL-event reward abilities (F_ABILITY_MST / F_ABILITY_EXPLAIN_MST).

`build/port_gl_events.py` localizes ability names/descriptions through
`translations/gl-events-ko/translated_ko.json` (`tables`, `by_en`, `by_category`). Eight
`v021_gl_events` reward abilities were still shipped in English, so this script registers the
reviewed Korean wording there in an idempotent, re-runnable way before the pack is rebuilt.

Usage:
  python -I -X utf8 build/patch_gl_events_ability_ko.py [--check]

`--check` reports pending drift and exits 1 without writing.
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
TRANSLATED_KO = ROOT / "translations" / "gl-events-ko" / "translated_ko.json"

# ability_id -> (Korean name, English name, Korean short description, English short description)
ABILITY_KO: dict[str, tuple[str, str, str, str]] = {
    "911769": ("장난감 기사", "Toy Knight", "3턴 동안 공격·방어 상승", "Boost ATK and DEF for three turns"),
    "911770": ("장난감 마도사", "Toy Mage", "3턴 동안 마력·정신 상승", "Boost MAG and SPR for three turns"),
    "911771": (
        "완벽한 선물",
        "Perfect Present",
        "3턴 동안 공격·방어·마력·정신 상승",
        "Boost ATK, DEF, MAG, and SPR for three turns",
    ),
    "916433": (
        "선조의 가호",
        "Ancestor's Protection",
        "전투 개시 시 및 부활 후, 드래곤계에게 받는 물리·마법 피해 15% 경감",
        "Reduce physical and magic damage dealt by dragons by 15% at the beginning of battle or after being revived",
    ),
    "917039": ("복수의 투지", "Vengeful Morale", "사기 게이지 회복", "Fill morale gauge"),
    "918379": (
        "버텍스 실드 I",
        "Vertex Shield I",
        "상세 내용은 상세 설명 참조",
        "Refer to long description for full details",
    ),
    "918380": (
        "버텍스 실드 II",
        "Vertex Shield II",
        "상세 내용은 상세 설명 참조",
        "Refer to long description for full details",
    ),
    "918381": (
        "버텍스 실드 III",
        "Vertex Shield III",
        "상세 내용은 상세 설명 참조",
        "Refer to long description for full details",
    ),
}


def _set(mapping: dict, key: str, value: str, label: str, changes: list[str]) -> None:
    if mapping.get(key) != value:
        changes.append(f"{label}: {mapping.get(key)!r} -> {value!r}")
        mapping[key] = value


def apply(doc: dict, *, dry_run: bool = False) -> list[str]:
    tables = doc.setdefault("tables", {})
    by_en = doc.setdefault("by_en", {})
    by_cat = doc.setdefault("by_category", {})
    abilities = by_cat.setdefault("abilities", {})
    abilities_desc = by_cat.setdefault("abilities_desc", {})

    name_tbl = tables.setdefault("F_ABILITY_MST", {})
    expl_tbl = tables.setdefault("F_ABILITY_EXPLAIN_MST", {})
    changes: list[str] = []

    for aid, (ko_name, en_name, ko_desc, en_desc) in sorted(ABILITY_KO.items()):
        target_name = {"G4L0YIB2": ko_name}
        if name_tbl.get(aid) != target_name:
            changes.append(f"tables.F_ABILITY_MST[{aid}]: {name_tbl.get(aid)!r} -> {target_name!r}")
            if not dry_run:
                row = dict(name_tbl.get(aid) or {})
                row.update(target_name)
                name_tbl[aid] = row
        target_desc = {"T7aEx3Mj": ko_desc}
        if expl_tbl.get(aid) != target_desc:
            changes.append(f"tables.F_ABILITY_EXPLAIN_MST[{aid}]: {expl_tbl.get(aid)!r} -> {target_desc!r}")
            if not dry_run:
                row = dict(expl_tbl.get(aid) or {})
                row.update(target_desc)
                expl_tbl[aid] = row
        _set(by_en, en_name, ko_name, f"by_en[{en_name!r}]", changes)
        _set(by_en, en_desc, ko_desc, f"by_en[{en_desc[:24]!r}...]", changes)
        _set(abilities, en_name, ko_name, f"by_category.abilities[{en_name!r}]", changes)
        _set(abilities_desc, en_desc, ko_desc, f"by_category.abilities_desc[{en_desc[:24]!r}...]", changes)
    return changes


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--check", action="store_true", help="report drift without writing")
    args = ap.parse_args(argv)

    doc = json.loads(TRANSLATED_KO.read_text(encoding="utf-8"))
    changes = apply(doc, dry_run=args.check)
    for line in changes:
        print(line)
    if not changes:
        print("translated_ko.json already up to date")
        return 0
    if args.check:
        print(f"drift detected: {len(changes)} change(s) pending")
        return 1
    TRANSLATED_KO.write_text(
        json.dumps(doc, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )
    print(f"wrote {TRANSLATED_KO.relative_to(ROOT)} ({len(changes)} change(s))")
    return 0


if __name__ == "__main__":
    sys.exit(main())
