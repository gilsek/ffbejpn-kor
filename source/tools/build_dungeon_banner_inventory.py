#!/usr/bin/env python3
"""Build dungeon/event banner inventory, Tier 1/2/3 classification, and in-game Korean area name join."""

from __future__ import annotations

import hashlib
import json
import re
import sys
from collections import Counter, defaultdict
from pathlib import Path

from PIL import Image

for _stream in (sys.stdout, sys.stderr):
    if _stream is not None and hasattr(_stream, "reconfigure"):
        try:
            _stream.reconfigure(encoding="utf-8", errors="replace")
        except Exception:
            pass

ROOT = Path(__file__).resolve().parent.parent
EVENT_ART_PATH = ROOT / "build/engine_overlay/jp_event_art.json"
BANNER_ART_PATH = ROOT / "build/engine_overlay/jp_banner_art.json"
CPK_DUMP_DIR = ROOT / "build/out/vortex_season/cpk_dump"
AREA_MST_PATH = ROOT / "build/out/jp_offline/engine/static/mst_decoded/F_AREA_MST.ndjson"
NAMES_KO_DIR = ROOT / "translations/names-ko"
MASTERS_TRANSLATED_PATH = ROOT / "translations/masters-ko/translated.json"
OUT_PATH = ROOT / "translations/banners-ko/dungeon_inventory.json"

TIER2_RE = re.compile(
    r"(FF\d+|FFT|FFBE|DQ|KH|NIER|XG|VP|SO\d*|SOM|TOM|SD\d*|P5|FMA|COLLAB|CHRONO|XENO|OCTOPATH|BRAVELY|VALKYRIE)",
    re.IGNORECASE,
)


def classify_tier(name: str, cpk: str) -> str:
    if cpk == "spdungeon1.cpk" or name.startswith(("spd_bn_list_", "spd_bn_top_")):
        return "tier1"
    if TIER2_RE.search(name):
        return "tier2"
    return "tier3"


def load_area_mst() -> dict[str, str]:
    area_jp: dict[str, str] = {}
    with AREA_MST_PATH.open(encoding="utf-8") as f:
        for line in f:
            line = line.strip()
            if not line:
                continue
            row = json.loads(line)
            aid = str(row.get("uv60hgDW") or "")
            nm = str(row.get("G4L0YIB2") or "").strip()
            if aid and nm:
                area_jp[aid] = nm
    return area_jp


def load_ko_lookup() -> dict[str, tuple[str, str]]:
    """Return jp_text -> (ko_text, source_tag) in priority order."""
    ko_map: dict[str, tuple[str, str]] = {}
    for fname in ("names_pass1.json", "names_pass2.json", "names_pass3.json"):
        fp = NAMES_KO_DIR / fname
        if not fp.is_file():
            continue
        data = json.loads(fp.read_text(encoding="utf-8"))
        if isinstance(data, dict):
            for k, v in data.items():
                if isinstance(k, str) and isinstance(v, str) and v.strip():
                    ko_map[k] = (v.strip(), fname)

    if MASTERS_TRANSLATED_PATH.is_file():
        mdata = json.loads(MASTERS_TRANSLATED_PATH.read_text(encoding="utf-8"))
        if isinstance(mdata, dict):
            for k, v in mdata.items():
                if isinstance(k, str) and isinstance(v, str) and v.strip() and k not in ko_map:
                    ko_map[k] = (v.strip(), "masters-ko/translated.json")
    return ko_map


def main() -> int:
    ea = json.loads(EVENT_ART_PATH.read_text(encoding="utf-8"))
    by_area: dict[str, str] = ea["by_area"]
    art_meta: dict[str, dict] = ea.get("art", {})

    area_jp_mst = load_area_mst()
    ko_lookup = load_ko_lookup()

    dump_map: dict[str, Path] = {}
    for p in CPK_DUMP_DIR.rglob("*.png"):
        dump_map.setdefault(p.name, p)

    area_ids_by_file: dict[str, list[str]] = defaultdict(list)
    for aid, fn in by_area.items():
        area_ids_by_file[fn].append(aid)

    banner_art_keys: set[str] = set()
    if BANNER_ART_PATH.is_file():
        ba = json.loads(BANNER_ART_PATH.read_text(encoding="utf-8"))
        if isinstance(ba, dict):
            banner_art_keys = set(ba.keys())

    items: dict[str, dict] = {}
    tier_counts: Counter[str] = Counter()
    size_counts: Counter[str] = Counter()
    sha_groups: dict[str, list[str]] = defaultdict(list)
    ext_size_groups: dict[int, list[str]] = defaultdict(list)
    missing: list[str] = []

    matched_jp = 0
    matched_ko = 0
    multi_conflict_count = 0
    tier1_matched_ko = 0
    unmatched_list: list[tuple[str, str, str | None]] = []
    tier1_conflicts: list[tuple[str, list[str], list[str]]] = []

    for fn in sorted(area_ids_by_file):
        src_p = dump_map.get(fn)
        if not src_p or not src_p.is_file():
            missing.append(fn)
            continue
        raw = src_p.read_bytes()
        sha = hashlib.sha256(raw).hexdigest()
        w, h = Image.open(src_p).size
        meta = art_meta.get(fn, {})
        cpk = meta.get("cpk", "")
        ext_sz = meta.get("size")
        tier = classify_tier(fn, cpk)

        aids = sorted(area_ids_by_file[fn])
        ja_counts: Counter[str] = Counter()
        ordered_jas: list[str] = []
        for aid in aids:
            jnm = area_jp_mst.get(aid)
            if jnm:
                ja_counts[jnm] += 1
                if jnm not in ordered_jas:
                    ordered_jas.append(jnm)

        area_ja = ja_counts.most_common(1)[0][0] if ja_counts else None
        area_ko = None
        ko_source = None
        ordered_kos: list[str] = []
        for jnm in ordered_jas:
            hit = ko_lookup.get(jnm)
            if hit:
                ktxt, ksrc = hit
                if ktxt not in ordered_kos:
                    ordered_kos.append(ktxt)
                if jnm == area_ja:
                    area_ko, ko_source = ktxt, ksrc
        if area_ko is None and ordered_kos:
            area_ko = ordered_kos[0]

        multi_conflict = len(ordered_jas) > 1
        if area_ja:
            matched_jp += 1
        if area_ko:
            matched_ko += 1
            if tier == "tier1":
                tier1_matched_ko += 1
        else:
            unmatched_list.append((fn, tier, area_ja))
        if multi_conflict:
            multi_conflict_count += 1
            if tier == "tier1":
                tier1_conflicts.append((fn, ordered_jas, ordered_kos))

        tier_counts[tier] += 1
        size_counts[f"{w}x{h}"] += 1
        sha_groups[sha].append(fn)
        if isinstance(ext_sz, int):
            ext_size_groups[ext_sz].append(fn)

        items[fn] = {
            "name": fn,
            "tier": tier,
            "cpk": cpk,
            "extract_size": ext_sz,
            "size": [w, h],
            "sha256": sha,
            "src_path": str(src_p.relative_to(ROOT)).replace("\\", "/"),
            "area_ids": aids,
            "area_ja": area_ja,
            "area_ko": area_ko,
            "ko_source": ko_source,
            "area_ja_all": ordered_jas,
            "area_ko_all": ordered_kos,
            "multi_name_conflict": multi_conflict,
        }

    dup_sha = {k: v for k, v in sha_groups.items() if len(v) > 1}
    dup_ext = {str(k): v for k, v in ext_size_groups.items() if len(v) > 1}
    overlap = sorted(set(items.keys()) & banner_art_keys)

    OUT_PATH.parent.mkdir(parents=True, exist_ok=True)
    doc = {
        "summary": {
            "total_unique": len(items),
            "missing_from_dump": len(missing),
            "tiers": dict(sorted(tier_counts.items())),
            "resolutions": dict(size_counts.most_common()),
            "duplicate_sha256_groups": len(dup_sha),
            "extract_size_collisions": len(dup_ext),
            "jp_banner_art_overlap": len(overlap),
            "matched_jp": matched_jp,
            "matched_ko": matched_ko,
            "unmatched_ko_count": len(unmatched_list),
            "multi_name_conflict_count": multi_conflict_count,
            "tier1_matched_ko": tier1_matched_ko,
            "tier1_total": tier_counts["tier1"],
        },
        "extract_size_collisions_detail": dup_ext,
        "items": items,
    }
    OUT_PATH.write_text(json.dumps(doc, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")

    print("=== Dungeon Banner Inventory & In-Game Name Join ===")
    print(f"Total unique: {len(items)} (missing={len(missing)})")
    print(f"Tiers: {dict(sorted(tier_counts.items()))}")
    print(f"Matched JP: {matched_jp}/{len(items)} | Matched KO: {matched_ko}/{len(items)} (unmatched={len(unmatched_list)})")
    print(f"Tier 1 KO matched: {tier1_matched_ko}/{tier_counts['tier1']}")
    print(f"Multi-area name conflicts: {multi_conflict_count} (Tier 1 conflicts: {len(tier1_conflicts)})")
    print(f"extract_size collisions: {len(dup_ext)} | jp_banner_art.json overlap: {len(overlap)}")

    print(f"\n=== Unmatched KO ({len(unmatched_list)}) ===")
    for fn, tr, ja in unmatched_list:
        print(f"  [{tr}] {fn:44s} | area_ja={ja!r}")

    if tier1_conflicts:
        print(f"\n=== Tier 1 Multi-Area Conflicts ({len(tier1_conflicts)}) ===")
        for fn, jas, kos in tier1_conflicts:
            print(f"  {fn:44s} | ja={jas} -> ko={kos}")

    print(f"\n=== Tier 1 Matching Table ({tier_counts['tier1']}) ===")
    for fn, it in items.items():
        if it["tier"] == "tier1":
            flag = " [MULTI]" if it["multi_name_conflict"] else ""
            print(f"  {fn:44s} | {it['area_ja']!r} -> {it['area_ko']!r}{flag}")

    print(f"\nSaved: {OUT_PATH}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
