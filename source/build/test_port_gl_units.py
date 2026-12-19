
from __future__ import annotations

import json
import os
import re
import shutil
import struct
import sys
import tempfile
import zipfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
sys.path.insert(0, str(Path(__file__).resolve().parent / "engine_overlay"))
import port_gl_units as P  # noqa: E402
import jp_korean  # noqa: E402

OUT = P.ROOT / "build" / "out" / "v020_gl_port"
DEC = (P._DEFAULT_MAIN / "build" / "out" / "jp_offline" / "engine" / "static"
       / "mst_decoded")
KO_MST = P._DEFAULT_MAIN / "build" / "out" / "ko_names" / "mst_ko"
KO_PATCH = P.ROOT / "build" / "engine_overlay" / "jp_mst_ko_patch.json"
AUDIT_PATH = P.ROOT / "build" / "out" / "audit" / "gl_port_deps_audit.json"

NEW_PREFIXES = set(P.PREFIX_REMAP.values())
OLD_PREFIXES = set(P.PREFIX_REMAP)
TRACKB_NEW_PREFIXES = {"4010208", "4010209", "4010210", "4010211",
                       "4010212", "4010213", "4010214"}
TABLES18 = [
    "F_LIMITBURST_LV_MST", "F_UNIT_SERIES_LV_ACQUIRE_MST",
    "F_SUBLIMATION_RECIPE_MST", "F_MEDAL_EXCHANGE_MST", "F_LIMITBURST_MST",
    "F_ABILITY_MST", "F_UNIT_EXPLAIN_MST", "F_UNIT_MST", "F_NV_EX_CLASS_UP_MST",
    "F_CHALLENGE_MST", "F_SACRIFICE_MST", "F_UNIT_CLASS_UP_MST",
    "F_VISION_CARD_LV_ACQUIRE_MST", "F_VISION_CARD_MST",
    "F_VISION_CARD_EXPLAIN_MST", "F_VISION_CARD_ABILITY_ACT_COND_MST",
    "F_GACHA_SELECT_UNIT_MST", "F_EQUIP_ITEM_MST",
]

_checks = 0
_failures: list[str] = []


def check(name, cond, detail=""):
    global _checks
    _checks += 1
    if cond:
        print(f"PASS  {name}", flush=True)
    else:
        print(f"FAIL  {name}  {detail}", flush=True)
        _failures.append(name)


def eq(name, actual, expected):
    check(name, actual == expected, f"(got {actual!r}, expected {expected!r})")


_cache: dict[Path, list] = {}
_jp_base_cache: dict[str, list] | None = None


def load_ndjson(path: Path) -> list:
    if path not in _cache:
        rows = []
        with open(path, encoding="utf-8") as fh:
            for line in fh:
                line = line.strip()
                if line:
                    rows.append(json.loads(line))
        _cache[path] = rows
    return _cache[path]


def out_rows(table):
    return load_ndjson(OUT / "static" / "mst_decoded" / (table + ".ndjson"))


def src_rows(table, gl=False):
    global _jp_base_cache
    if gl:
        return load_ndjson(DEC / (table + ".ndjson.global"))
    if _jp_base_cache is None:
        masters = P.Masters(DEC)
        tokens = P.token_manifest()
        _jp_base_cache, _ = P.load_jp_base_tables(
            P.PORT_TABLES, masters, KO_MST, KO_PATCH, tokens
        )
    if table in _jp_base_cache:
        return _jp_base_cache[table]
    return load_ndjson(DEC / (table + ".ndjson"))


def tokens_of(value):
    return P.NUM_RE.findall(str(value))


def has_old_prefix(row, table=None, jp_vc_ids=None):
    jp_vcs = jp_vc_ids or ()
    for col, v in row.items():
        if table in ("F_NV_EX_CLASS_UP_MST", "F_MEDAL_EXCHANGE_MST") and col in P._REWARD_COLS:
            for part in str(v).split(","):
                segs = part.split(":")
                if len(segs) >= 2 and segs[0].strip() == "27" and segs[1].strip() in jp_vcs:
                    continue
                for tok in tokens_of(part):
                    if (len(tok) in (7, 8, 9) and tok[:7] in OLD_PREFIXES) or (
                        len(tok) == 10 and tok[0] == "1" and tok[1:8] in OLD_PREFIXES
                    ):
                        return True
        else:
            for tok in tokens_of(v):
                if (len(tok) in (7, 8, 9) and tok[:7] in OLD_PREFIXES) or (
                    len(tok) == 10 and tok[0] == "1" and tok[1:8] in OLD_PREFIXES
                ):
                    return True
    return False


def has_new_prefix(row):
    for v in row.values():
        for tok in tokens_of(v):
            if len(tok) in (7, 8, 9) and tok[:7] in NEW_PREFIXES:
                return True
    return False


CPK_TOC_COLUMNS = ["DirName", "FileName", "FileSize", "ExtractSize",
                   "FileOffset", "ID", "UserString"]


def parse_cpk_tables(raw):
    data = bytearray(raw)
    P._cpk_unmask(data, 0)
    header = P.utf_table(data, 16)[0]
    toc_off = header["TocOffset"]
    P._cpk_unmask(data, toc_off)
    rows = P.utf_table(data, toc_off + 16)
    return header, rows, list(rows[0].keys())


def datapack_allows(name):
    return datapack_target(name) is not None


DATA_PREFIX = "exvius/data/"
UI_KO_PREFIX = "exvius/"
RES_PREFIX = ""


def datapack_target(name):
    if "\\" in name or name.startswith("/") or "../" in name:
        return None
    if name.startswith("static/"):
        return DATA_PREFIX + name
    if name == "metadata/registry.json":
        return DATA_PREFIX + "registry.json"
    if name.startswith("ui_ko/"):
        return UI_KO_PREFIX + name
    if name.startswith("res/mst/") or name.startswith("res/flat/"):
        base = name.rsplit("/", 1)[-1]
        return (RES_PREFIX + base) if base else None
    if name.startswith("ffbe/mst_ko/") or name.startswith("ffbe/flat_ko/"):
        try:
            slash = name.index("/", 5)
        except ValueError:
            return None
        if slash == name.rindex("/") and not name.endswith("/"):
            return name
    return None


def import_cricodecs():
    try:
        from cricodecs import cpk as cri_cpk  # noqa: F401
        return cri_cpk
    except Exception:
        pass
    for vendor in (P._DEFAULT_MAIN / "tools" / "vendor", P.ROOT / "tools" / "vendor"):
        if not vendor.is_dir():
            continue
        sys.path.insert(0, str(vendor))
        try:
            from cricodecs import cpk as cri_cpk  # noqa: F401
            return cri_cpk
        except Exception:
            continue
    return None


def jp_preserved(table):
    from collections import Counter

    def canon(r):
        return tuple(sorted((str(k), str(v)) for k, v in r.items()))

    src = Counter(canon(r) for r in src_rows(table))
    out = Counter(canon(r) for r in out_rows(table))
    for row, n in src.items():
        if out.get(row, 0) < n:
            return False, f"{table}: a JP-origin row changed or missing"
    return True, ""


def main():
    if not OUT.is_dir():
        print(f"FATAL output dir missing: {OUT}  (run the full build first)")
        return 1
    summary = json.loads((OUT / "summary.json").read_text(encoding="utf-8"))
    audit = json.loads(AUDIT_PATH.read_text(encoding="utf-8"))
    target_prefixes = set(audit["target_prefixes"]) | set(P.PREFIX_REMAP)
    _trackb_only = set(P.PREFIX_REMAP) - set(audit["target_prefixes"])
    target_unit_ids = set(audit["target_unit_ids"]) | {
        str(r.get("3HriTp6B"))
        for r in src_rows("F_UNIT_MST", gl=True)
        if str(r.get("3HriTp6B"))[:7] in _trackb_only
    }
    expected_prefixes = {P.PREFIX_REMAP.get(p, p) for p in target_prefixes}

    print("=" * 72)
    print("1. summary / inventory")
    print("=" * 72)
    eq("summary.mode is full", summary["mode"], "full")
    eq("summary.prefix_count", summary["prefix_count"], 162)
    eq("summary.unit_id_count", summary["unit_id_count"], 441)
    eq("summary.prefix_remap", summary["prefix_remap"], P.PREFIX_REMAP)
    eq("summary.vision_card_count", summary["vision_card_count"], 108)
    eq("unit source files", summary["unit_source_files"], 7258)
    eq("unit32 unique members", summary["unit_cpk_members"], 7040)
    eq("visioncard members", summary["visioncard_cpk_members"], 540)
    eq("item_gl members", summary["item_cpk_members"], 410)
    eq("series_gl members", summary["series_cpk_members"], 3)
    eq("LB movie count", len(summary["lb_movies"]), 13)
    check("13 LB movies are Ver<1|2>_LBMovie<9-digit>_common",
          all(re.match(r"Ver\d+_LBMovie\d{9}_common\.cpk$", n)
              for n in summary["lb_movies"]))
    eq("re-encoded .dat count", len(summary["dat_files"]), len(P.PORT_TABLES))
    remap = summary["ability_remap"]
    eq("ability remap count matches", summary["ability_remap_count"], len(remap))
    new_vals = sorted(int(v) for v in remap.values())
    check("ability remap starts at 9900001", new_vals and new_vals[0] == 9900001,
          f"(min={new_vals[:1]})")
    check("ability remap ids contiguous",
          new_vals == list(range(new_vals[0], new_vals[0] + len(new_vals))))

    bad_art = []
    for rel, meta in summary["artifacts"].items():
        p = OUT / rel
        if not p.exists() or p.stat().st_size != meta["bytes"]:
            bad_art.append(rel)
        elif P.sha256_file(p) != meta["sha256"]:
            bad_art.append(rel + " (sha)")
    check("all artifact sizes+sha256 match", not bad_art, str(bad_art[:5]))

    print("=" * 72)
    print("2. F_UNIT_MST: 441 GL rows, (GL) suffix, JP preserved")
    print("=" * 72)
    unit_out = out_rows("F_UNIT_MST")
    unit_src = src_rows("F_UNIT_MST")
    eq("F_UNIT_MST rows == jp + 441", len(unit_out), len(unit_src) + 441)
    jp_unit_keys = {P.row_key("F_UNIT_MST", r) for r in unit_src}
    ported_units = [r for r in unit_out if P.row_key("F_UNIT_MST", r) not in jp_unit_keys]
    eq("ported unit rows", len(ported_units), 441)
    check("ported unit ids == audit target ids (post-remap)",
          {str(r.get("3HriTp6B")) for r in ported_units}
          == {P.remap_prefix_value(i) for i in target_unit_ids})
    check("all ported names end with ' (GL)'",
          all(str(r.get("G4L0YIB2", "")).endswith(" (GL)") for r in ported_units))
    eq("distinct ported prefixes", len({str(r.get("3HriTp6B"))[:7] for r in ported_units}), 162)
    check("ported unit prefixes == remapped target prefixes",
          {str(r.get("3HriTp6B"))[:7] for r in ported_units} == expected_prefixes)
    check("no old collision prefix residue in unit rows",
          not any(has_old_prefix(r) for r in ported_units))
    ok, detail = jp_preserved("F_UNIT_MST")
    check("F_UNIT_MST JP rows preserved byte-identical", ok, detail)

    print("=" * 72)
    print("3. prefix remap across 18 GL tables (GL rows only)")
    print("=" * 72)
    jp_vc_ids_set = {str(r.get("5giCMUd2")) for r in src_rows("F_VISION_CARD_MST")}
    tables_with_new = 0
    for table in TABLES18:
        ok, detail = jp_preserved(table)
        check(f"{table}: JP rows preserved", ok, detail)
        src = src_rows(table)
        jpk = {P.row_key(table, r) for r in src}
        ported = [r for r in out_rows(table) if P.row_key(table, r) not in jpk]
        check(f"{table}: 0 old-prefix residue in GL rows",
              not any(has_old_prefix(r, table=table, jp_vc_ids=jp_vc_ids_set) for r in ported))
        if any(has_new_prefix(r) for r in ported):
            tables_with_new += 1
    check("new prefixes applied in >=16 of 18 tables", tables_with_new >= 16,
          f"(only {tables_with_new})")
    for p in sorted(NEW_PREFIXES):
        check(f"new prefix {p} present in ported unit rows",
              any(str(r.get("3HriTp6B", "")).startswith(p) for r in ported_units))

    print("=" * 72)
    print("4. F_ABILITY_MST schema + PK collision remap")
    print("=" * 72)
    abl_out = out_rows("F_ABILITY_MST")
    abl_src = src_rows("F_ABILITY_MST")
    cols = list(abl_out[0].keys())
    check("ability column order == JP", cols == list(abl_src[0].keys()))
    for c in P.GL_ABILITY_ONLY_COLS:
        check(f"GL-only ability col {c} removed", c not in cols)
    check(f"JP extra ability col {P.JP_ABILITY_EXTRA_COL} injected",
          P.JP_ABILITY_EXTRA_COL in cols)
    ok, detail = jp_preserved("F_ABILITY_MST")
    check("F_ABILITY_MST JP rows preserved", ok, detail)
    jp_abl_keys = {P.row_key("F_ABILITY_MST", r) for r in abl_src}
    ported_abl = [r for r in abl_out if P.row_key("F_ABILITY_MST", r) not in jp_abl_keys]
    check("ported abilities all carry c8UAx3HX == '0'",
          all(str(r.get(P.JP_ABILITY_EXTRA_COL)) == "0" for r in ported_abl))
    check("ported abilities contain no GL-only columns",
          all(not any(c in r for c in P.GL_ABILITY_ONLY_COLS) for r in ported_abl))
    new_abl_ids = {str(r.get("Ga5V42LZ")) for r in ported_abl}
    check("every remapped new id is a ported row",
          set(remap.values()) <= new_abl_ids)
    old_abl_ids = set(remap.keys())
    for table in sorted(P.ABILITY_REF_TABLES):
        jpk = {P.row_key(table, r) for r in src_rows(table)}
        ported = [r for r in out_rows(table) if P.row_key(table, r) not in jpk]
        residue = any(
            old_abl_ids.intersection(tokens_of(v)) for r in ported for v in r.values())
        check(f"{table}: 0 old-ability-id residue in GL rows", not residue)
    for table in ("F_ABILITY_EXPLAIN_MST", "F_UNIT_SERIES_LV_ACQUIRE_MST",
                  "F_EQUIP_ITEM_MST", "F_SUBLIMATION_RECIPE_MST",
                  "F_LIMITBURST_MST", "F_MATERIA_MST"):
        referenced = any(
            set(tokens_of(v)) & new_abl_ids
            for r in out_rows(table) for v in r.values())
        check(f"{table}: references remapped ability ids", referenced)

    print("=" * 72)
    print("5. schema fixes: sub-category / game-title")
    print("=" * 72)
    sub_out = out_rows("F_UNIT_SUB_CATEGORY_MST")
    sub_src = src_rows("F_UNIT_SUB_CATEGORY_MST")
    eq("sub-category rows == jp + 10", len(sub_out), len(sub_src) + 10)
    sub_ids = {str(r.get("SVT5aU9n")) for r in sub_out}
    cw_ids = {f"900000{i:02d}" for i in range(1, 11)}
    check("all 10 CW sub-category rows present", cw_ids <= sub_ids,
          str(sorted(cw_ids - sub_ids)))
    check("CW rows have zF6QIY2r default", all(
        "zF6QIY2r" in r for r in sub_out if str(r.get("SVT5aU9n")) in cw_ids))
    gt_out = out_rows("F_GAME_TITLE_MST")
    gt_src = src_rows("F_GAME_TITLE_MST")
    jp_gt_ids = {str(r.get("taQ69cIx")) for r in gt_src}
    new_gt = {str(r.get("taQ69cIx")) for r in gt_out} - jp_gt_ids
    eq("exactly 3 new game titles", new_gt, {"90004", "90005", "90009"})
    eq("game-title rows == jp + 3", len(gt_out), len(gt_src) + 3)
    valid_titles = jp_gt_ids | new_gt
    ported_titles = {str(r.get("taQ69cIx")) for r in ported_units}
    check("ported units reference no unmapped GL title ids",
          not (ported_titles & set(P.GAME_TITLE_REMAP)))
    check("all ported unit title refs resolve", ported_titles <= valid_titles,
          str(sorted(ported_titles - valid_titles)))

    print("=" * 72)
    print("6. CPK: unit32 / visioncard_gl / LB movies")
    print("=" * 72)
    unit_cpk = (OUT / "flat" / "unit32.cpk").read_bytes()
    _, members, _ = P.read_cpk(unit_cpk)
    names = [m["name"] for m in members]
    eq("unit32 member count", len(members), 7040)
    eq("unit32 member names unique", len(set(names)), len(names))
    check("unit32 has no movie entries",
          not any("movie" in n.lower() for n in names))
    renamed = 0
    for p in sorted(NEW_PREFIXES):
        n = sum(1 for name in names
                if re.search(r"(?<!\d)" + p + r"\d{0,2}(?!\d)", name))
        renamed += n
        check(f"unit32 contains renamed files for {p}", n > 0)
    eq("unit32 renamed files total (14 prefixes)", renamed, 489)
    old_files = [name for name in names
                 if any(re.search(r"(?<!\d)" + o + r"\d{0,2}(?!\d)", name)
                        for o in OLD_PREFIXES)]
    check("unit32 has no old collision prefix filenames", not old_files, str(old_files[:5]))
    vc_cpk = (OUT / "flat" / "visioncard_gl.cpk").read_bytes()
    _, vc_members, _ = P.read_cpk(vc_cpk)
    vc_names = [m["name"] for m in vc_members]
    eq("visioncard_gl member count", len(vc_members), 540)
    missing_vc = [P.remap_prefix_value(vid) for vid in summary["vision_cards"]
                  if not any(P.remap_prefix_value(vid) in n for n in vc_names)]
    check("all 108 GL vision cards present in visioncard_gl.cpk (post-remap)",
          not missing_vc, str(missing_vc[:5]))
    old_vc_files = [name for name in vc_names
                    if any(re.search(r"(?<!\d)" + o + r"\d{0,2}(?!\d)", name)
                           for o in OLD_PREFIXES)]
    check("visioncard_gl has no old collision prefix filenames", not old_vc_files, str(old_vc_files[:5]))

    item_cpk = (OUT / "flat" / "item_gl.cpk").read_bytes()
    _, item_members, _ = P.read_cpk(item_cpk)
    item_names = {m["name"] for m in item_members}
    eq("item_gl member count", len(item_members), 410)
    series_cpk = (OUT / "flat" / "series_gl.cpk").read_bytes()
    _, series_members, _ = P.read_cpk(series_cpk)
    series_names = {m["name"] for m in series_members}
    eq("series_gl member count", len(series_members), 3)

    cri_cpk = import_cricodecs()
    check("cricodecs vendored extension available", cri_cpk is not None)
    for label, raw_bytes, cpk_members, expect_crilayla in (
            ("unit32.cpk", unit_cpk, members, True),
            ("visioncard_gl.cpk", vc_cpk, vc_members, True),
            ("item_gl.cpk", item_cpk, item_members, False),
            ("series_gl.cpk", series_cpk, series_members, False)):
        header, toc_rows, toc_cols = parse_cpk_tables(raw_bytes)
        check(f"{label}: header @UTF masked", raw_bytes[16:20] != b"@UTF")
        check(f"{label}: TOC @UTF masked", raw_bytes[2048 + 16:2048 + 20] != b"@UTF")
        eq(f"{label}: TocOffset", header["TocOffset"], 2048)
        eq(f"{label}: TocOffset 2048-aligned", header["TocOffset"] % 2048, 0)
        eq(f"{label}: ContentOffset 2048-aligned", header["ContentOffset"] % 2048, 0)
        eq(f"{label}: Version", header["Version"], 7)
        eq(f"{label}: CpkMode", header["CpkMode"], 1)
        eq(f"{label}: GtocOffset", header["GtocOffset"], 0)
        eq(f"{label}: Align", header["Align"], 2048)
        eq(f"{label}: Sorted", header["Sorted"], 1)
        eq(f"{label}: TOC columns", toc_cols, CPK_TOC_COLUMNS)
        upper_keys = [P._cri_toc_key(r.get("DirName", ""), r["FileName"])
                      for r in toc_rows]
        descending = [i for i in range(len(upper_keys) - 1)
                      if not upper_keys[i] < upper_keys[i + 1]]
        check(f"{label}: TOC strictly sorted by CRI uppercase key",
              not descending,
              str([(i, toc_rows[i]["FileName"], toc_rows[i + 1]["FileName"])
                   for i in descending[:3]]))
        eq(f"{label}: TOC IDs sequential", [r["ID"] for r in toc_rows],
           list(range(len(toc_rows))))
        check(f"{label}: every UserString empty",
              all(r["UserString"] == "" for r in toc_rows))
        check(f"{label}: every payload 2048-aligned",
              all((header["TocOffset"] + r["FileOffset"]) % 2048 == 0
                  for r in toc_rows))
        bad_extract = []
        for m in cpk_members:
            if m["body"][:8] == b"CRILAYLA":
                usize = struct.unpack_from("<I", m["body"], 8)[0]
                if m["extract_size"] != 0x100 + usize:
                    bad_extract.append(m["name"])
            elif m["extract_size"] != len(m["body"]):
                bad_extract.append(m["name"])
        check(f"{label}: ExtractSize matches stored body",
              not bad_extract, f"({len(bad_extract)} mismatches)")

        if cri_cpk is None:
            check(f"{label}: cricodecs member readback", False,
                  "cricodecs unavailable")
            continue
        pkg = cri_cpk.Cpk.load_bytes(raw_bytes)
        infos = pkg.file_infos()
        eq(f"{label}: cricodecs parsed member count", len(infos), len(toc_rows))
        if expect_crilayla:
            compressed = [i for i in infos if i.is_compressed]
            check(f"{label}: has >=5 CRILAYLA members", len(compressed) >= 5,
                  f"({len(compressed)})")
            bad_len = []
            for info in compressed[:5]:
                data = pkg.file_bytes(info.toc_index)
                if len(data) != info.extract_size:
                    bad_len.append((info.filename, len(data), info.extract_size))
            check(f"{label}: 5 CRILAYLA members decompress to ExtractSize",
                  not bad_len, str(bad_len[:3]))
        else:
            bad_png = []
            for info in infos:
                data = pkg.file_bytes(info.toc_index)
                if len(data) != info.extract_size or data[:8] != b"\x89PNG\r\n\x1a\n":
                    bad_png.append(info.filename)
            check(f"{label}: all icon members read back as valid PNGs via cricodecs",
                  not bad_png, str(bad_png[:5]))

    for movie in summary["lb_movies"]:
        p = OUT / "flat" / movie
        check(f"LB movie copied: {movie}", p.exists() and p.stat().st_size > 1_000_000)
    for bgm in summary.get("bgm_assets", []):
        p = OUT / "flat" / bgm
        check(f"BGM copied: {bgm}", p.exists() and p.stat().st_size > 1_000_000)

    print("=" * 72)
    print("6b. 100% GL icon & asset existence audit (ability/equip/materia/magic/LB/title/VC/unit)")
    print("=" * 72)
    ok, detail = jp_preserved("F_ICON_MST")
    check("F_ICON_MST: JP rows preserved byte-identical", ok, detail)
    icon_map = {str(r.get("0HUPxDf1")): str(r.get("qtkvrS60", ""))
                for r in out_rows("F_ICON_MST")}
    jp_icon_files = P.jp_existing_icon_files()
    all_item_files = jp_icon_files | item_names
    all_series_files = jp_icon_files | series_names

    elena_expected = {
        "912567": "global_ability_10076.png",
        "912580": "global_ability_10077.png",
        "912569": "global_ability_10075.png",
    }
    elena_bad = [
        (iid, icon_map.get(iid), fn)
        for iid, fn in elena_expected.items()
        if icon_map.get(iid) != fn or fn not in item_names
    ]
    check("Elena (GL) ability icons (912567/912580/912569) in F_ICON_MST + item_gl.cpk",
          not elena_bad, str(elena_bad))

    for tbl, pool, pool_label in (
        ("F_ABILITY_MST", all_item_files, "JP+item_gl"),
        ("F_EQUIP_ITEM_MST", all_item_files, "JP+item_gl"),
        ("F_MATERIA_MST", all_item_files, "JP+item_gl"),
        ("F_ITEM_MST", all_item_files, "JP+item_gl"),
        ("F_MAGIC_MST", all_item_files, "JP+item_gl"),
        ("F_LIMITBURST_MST", all_item_files, "JP+item_gl"),
        ("F_GAME_TITLE_MST", all_series_files, "JP+series_gl"),
    ):
        jp_tbl_k = {P.row_key(tbl, r) for r in src_rows(tbl)}
        ported_tbl = [r for r in out_rows(tbl) if P.row_key(tbl, r) not in jp_tbl_k]
        miss_mst = []
        miss_png = []
        for r in ported_tbl:
            iid = str(r.get("0HUPxDf1", "")).strip()
            if not iid or iid == "0":
                continue
            fn = icon_map.get(iid)
            if not fn:
                miss_mst.append((r.get(P.PORT_TABLES[tbl]), iid))
            elif fn not in pool:
                miss_png.append((r.get(P.PORT_TABLES[tbl]), iid, fn))
        check(f"{tbl}: 100% ported rows resolve in F_ICON_MST + {pool_label} (0 missing)",
              not miss_mst and not miss_png,
              f"miss_mst={miss_mst[:3]}, miss_png={miss_png[:3]}")

    jp_vc_k = {P.row_key("F_VISION_CARD_MST", r) for r in src_rows("F_VISION_CARD_MST")}
    vc_out_all = out_rows("F_VISION_CARD_MST")
    ported_vc_rows = [r for r in vc_out_all if P.row_key("F_VISION_CARD_MST", r) not in jp_vc_k]
    jp_vc_rows_out = [r for r in vc_out_all if P.row_key("F_VISION_CARD_MST", r) in jp_vc_k]
    eq("F_VISION_CARD_MST: exact 108 ported GL VCs (0 ghost rows)", len(ported_vc_rows), 108)
    check("F_VISION_CARD_MST: no ghost 401020301 row",
          all(str(r.get("5giCMUd2")) != "401020301" for r in vc_out_all))
    vce_out_by_id = {str(r.get("5giCMUd2")): r for r in out_rows("F_VISION_CARD_EXPLAIN_MST")}
    bad_gl_vc_names = [
        (r.get("5giCMUd2"), r.get("G4L0YIB2"), r.get("cnLF6Cz1"),
         vce_out_by_id.get(str(r.get("5giCMUd2")), {}).get("BGWpF0i2"),
         vce_out_by_id.get(str(r.get("5giCMUd2")), {}).get("ShTbN3q9"))
        for r in ported_vc_rows
        if not str(r.get("G4L0YIB2", "")).endswith(" [GL]")
        or str(r.get("cnLF6Cz1", "")) != str(r.get("G4L0YIB2", ""))
        or str(r.get("G4L0YIB2", "")).endswith("[GL] [GL]")
        or "(GL) [GL]" in str(r.get("G4L0YIB2", ""))
        or vce_out_by_id.get(str(r.get("5giCMUd2")), {}).get("BGWpF0i2") != r.get("G4L0YIB2")
        or vce_out_by_id.get(str(r.get("5giCMUd2")), {}).get("ShTbN3q9") != r.get("G4L0YIB2")
    ]
    check("F_VISION_CARD_MST + EXPLAIN: all 108 GL VCs have exact ' [GL]' suffix across G4L0YIB2/cnLF6Cz1/BGWpF0i2/ShTbN3q9",
          not bad_gl_vc_names, str(bad_gl_vc_names[:5]))
    check("F_VISION_CARD_MST: all 252 JP VCs untouched (no ' [GL]' suffix)",
          len(jp_vc_rows_out) == 252 and not any(str(r.get("G4L0YIB2", "")).endswith(" [GL]") for r in jp_vc_rows_out))
    ex_by_grp_lv = {(str(r.get("JPW8Vs40")), str(r.get("f8vk4JrD"))): str(r.get("dX6cor8j", ""))
                    for r in out_rows("F_NV_EX_CLASS_UP_MST")}
    check("F_NV_EX_CLASS_UP_MST: 401015607 EX+3 keeps JP VC 27:401008701 (no ghost 401020301)",
          "27:401008701:" in ex_by_grp_lv.get(("401015607", "3"), "")
          and "401020301" not in ex_by_grp_lv.get(("401015607", "3"), ""),
          ex_by_grp_lv.get(("401015607", "3"), ""))
    bad_moogle = [
        (u, ex_by_grp_lv.get((u, "2"), ""))
        for u in ("401020407", "401020507", "401020607", "401020707")
        if f":1{u}" not in ex_by_grp_lv.get((u, "2"), "")
    ]
    check("F_NV_EX_CLASS_UP_MST: 401020407..707 EX+2 STMR moogles remapped to 1401020407..707",
          not bad_moogle, str(bad_moogle))
    vc_name_set = set(vc_names)
    vc_tpls = (
        "vc_cgg_{aid}.csv", "vc_cgs_{aid}.csv",
        "vc_vignette_anime_{aid}.png", "vc_vignette_icon_s_{aid}.png",
        "vc_vignette_item_icon_{aid}.png",
    )
    miss_vc_files = [
        (str(r.get("5giCMUd2")), tpl.format(aid=str(r.get("efb6J8AZ"))))
        for r in ported_vc_rows
        for tpl in vc_tpls
        if tpl.format(aid=str(r.get("efb6J8AZ"))) not in vc_name_set
    ]
    check(f"F_VISION_CARD_MST: all {len(ported_vc_rows)} ported VCs have 5/5 art+icon files in visioncard_gl.cpk",
          not miss_vc_files, str(miss_vc_files[:5]))

    u32_name_set = set(names)
    unit_core_tpls = (
        "unit_icon_{uid}.png", "unit_ills_{uid}.png",
        "unit_anime_{uid}.png", "unit_cgg_{uid}.csv",
    )
    miss_unit_files = [
        (str(r.get("3HriTp6B")), tpl.format(uid=str(r.get("3HriTp6B"))))
        for r in ported_units
        for tpl in unit_core_tpls
        if tpl.format(uid=str(r.get("3HriTp6B"))) not in u32_name_set
    ]
    check(f"F_UNIT_MST: all {len(ported_units)} ported units have icon/ills/anime/cgg in unit32.cpk",
          not miss_unit_files, str(miss_unit_files[:5]))

    res_by_fn = {str(r.get("pJ56sAEo")): r for r in out_rows("F_RESOURCE_MST")}
    check("F_RESOURCE_MST registers item_gl.cpk in category 'item'",
          res_by_fn.get("item_gl.cpk", {}).get("3LHdc6Qa") == "item"
          and str(res_by_fn.get("item_gl.cpk", {}).get("9ZCEWn0z", "")).startswith("105"))
    check("F_RESOURCE_MST registers series_gl.cpk in category 'series'",
          res_by_fn.get("series_gl.cpk", {}).get("3LHdc6Qa") == "series"
          and str(res_by_fn.get("series_gl.cpk", {}).get("9ZCEWn0z", "")).startswith("124"))

    print("=" * 72)
    print(f"7. master .dat round-trip ({len(P.PORT_TABLES)} tables)")
    print("=" * 72)
    enc = summary["encode_report"]
    eq(f"{len(P.PORT_TABLES)} tables encoded",
       sum(1 for v in enc.values() if isinstance(v, dict)), len(P.PORT_TABLES))
    tokens = P.token_manifest()
    for table, meta in enc.items():
        if not isinstance(meta, dict):
            check(f"{table}: encoded .dat", False, str(meta))
            continue
        dat_path = OUT / "mst" / meta["file"]
        check(f"{table}: .dat exists/size",
              dat_path.exists() and dat_path.stat().st_size == meta["bytes"])
        token, key = tokens[table]
        decoded, _ = P.decode_dat(dat_path.read_bytes(), key)
        check(f"{table}: .dat round-trips exactly",
              decoded == out_rows(table),
              f"({len(decoded)} vs {len(out_rows(table))})")

    print("=" * 72)
    print("7b. 3 new tables FK integrity + KO localization completeness")
    print("=" * 72)
    job_out = out_rows("F_JOB_MST")
    job_by_id = {str(r.get("IWv3u1xX")): r.get("G4L0YIB2", "") for r in job_out}
    ported_job_refs = {
        str(r.get("IWv3u1xX", "")).strip()
        for r in ported_units
        if str(r.get("IWv3u1xX", "")).strip() not in ("", "0")
    }
    check("F_JOB_MST: all ported unit job FKs resolve",
          ported_job_refs <= set(job_by_id),
          str(sorted(ported_job_refs - set(job_by_id))[:5]))
    check("F_JOB_MST: synthesized 9079/9080 present in Korean",
          bool(re.search(r"[가-힣]", job_by_id.get("9079", "")))
          and bool(re.search(r"[가-힣]", job_by_id.get("9080", ""))),
          f"(9079={job_by_id.get('9079')!r}, 9080={job_by_id.get('9080')!r})")

    jp_eq_ids = {str(r.get("J1YX9kmM")) for r in src_rows("F_EQUIP_ITEM_MST")}
    ported_eq_ids = {str(r.get("J1YX9kmM")) for r in out_rows("F_EQUIP_ITEM_MST")} - jp_eq_ids
    eq_ex_ids = {str(r.get("J1YX9kmM")) for r in out_rows("F_EQUIP_ITEM_EXPLAIN_MST")}
    check("F_EQUIP_ITEM_EXPLAIN_MST: covers all 200 ported equips",
          len(ported_eq_ids) == 200 and ported_eq_ids <= eq_ex_ids,
          f"(ported={len(ported_eq_ids)}, missing={len(ported_eq_ids - eq_ex_ids)})")

    jp_mg_ids = {str(r.get("QV1HE7Wq")) for r in src_rows("F_MAGIC_MST")}
    ported_mg_ids = {str(r.get("QV1HE7Wq")) for r in out_rows("F_MAGIC_MST")} - jp_mg_ids
    mg_ex_ids = {str(r.get("QV1HE7Wq")) for r in out_rows("F_MAGIC_EXPLAIN_MST")}
    check("F_MAGIC_EXPLAIN_MST: covers all 27 ported magics",
          len(ported_mg_ids) == 27 and ported_mg_ids <= mg_ex_ids,
          f"(ported={len(ported_mg_ids)}, missing={len(ported_mg_ids - mg_ex_ids)})")

    jp_mat_ids = {str(r.get("H5jBL0Vf")) for r in src_rows("F_MATERIA_MST")}
    ported_mats = [r for r in out_rows("F_MATERIA_MST") if str(r.get("H5jBL0Vf")) not in jp_mat_ids]
    eq("F_MATERIA_MST: 112 ported materias", len(ported_mats), 112)
    untr_mats = [(r.get("H5jBL0Vf"), r.get("G4L0YIB2")) for r in ported_mats
                 if not re.search(r"[가-힣]", str(r.get("G4L0YIB2", "")))]
    check("F_MATERIA_MST: 112/112 ported materias localized to Korean", not untr_mats, str(untr_mats[:5]))

    ex2_ab_ids = {"917446", "917941", "917992", "918322", "918390", "918536", "918598", "918679", "918739"}
    ab_by_id = {str(r.get("Ga5V42LZ")): r.get("G4L0YIB2", "") for r in out_rows("F_ABILITY_MST")}
    untr_ex2_ab = [(aid, ab_by_id.get(aid)) for aid in sorted(ex2_ab_ids)
                   if not re.search(r"[가-힣]", str(ab_by_id.get(aid, "")))]
    check("F_ABILITY_MST: all 9 EX+2 linked abilities localized to Korean", not untr_ex2_ab, str(untr_ex2_ab))

    jp_unit_by_id = {str(r.get("3HriTp6B")): r.get("G4L0YIB2", "") for r in unit_out if P.row_key("F_UNIT_MST", r) in jp_unit_keys}
    jp_ko_count = sum(1 for name in jp_unit_by_id.values() if re.search(r"[가-힣]", name))
    check("F_UNIT_MST: JP base preserved in Korean (>2500 Hangul unit names)",
          jp_ko_count > 2500, f"(got {jp_ko_count})")

    jp_ex_keys = {P.row_key("F_NV_EX_CLASS_UP_MST", r) for r in src_rows("F_NV_EX_CLASS_UP_MST")}
    ported_ex = [r for r in out_rows("F_NV_EX_CLASS_UP_MST") if P.row_key("F_NV_EX_CLASS_UP_MST", r) not in jp_ex_keys]
    bad_ex_q = [r.get("q4mpoKz2") for r in ported_ex
                if any(ch in str(r.get("q4mpoKz2", "")) for ch in ('"', "\\", "\n", "\r"))
                or str(r.get("q4mpoKz2", "")).startswith("MST_")]
    check("F_NV_EX_CLASS_UP_MST: q4mpoKz2 normalized cleanly", len(ported_ex) >= 200 and not bad_ex_q,
          f"(rows={len(ported_ex)}, bad={bad_ex_q[:3]})")

    ko_specs = [
        ("F_UNIT_MST", ["G4L0YIB2"], 0.99),
        ("F_JOB_MST", ["G4L0YIB2"], 0.98),
        ("F_EQUIP_ITEM_MST", ["G4L0YIB2"], 1.00),
        ("F_EQUIP_ITEM_EXPLAIN_MST", ["T7aEx3Mj", "VC9F3eJn"], 1.00),
        ("F_MATERIA_MST", ["G4L0YIB2"], 1.00),
        ("F_VISION_CARD_MST", ["G4L0YIB2"], 0.98),
        ("F_VISION_CARD_EXPLAIN_MST", ["T7aEx3Mj", "VC9F3eJn", "fYhnz5N9", "J5QKLzW7", "BGWpF0i2", "ShTbN3q9"], 0.99),
        ("F_VISION_CARD_ABILITY_ACT_COND_MST", ["6uvHX2JG"], 1.00),
        ("F_MAGIC_MST", ["G4L0YIB2"], 1.00),
        ("F_MAGIC_EXPLAIN_MST", ["T7aEx3Mj"], 1.00),
        ("F_LIMITBURST_MST", ["G4L0YIB2", "6uvHX2JG"], 0.99),
        ("F_ABILITY_MST", ["G4L0YIB2"], 0.99),
        ("F_ABILITY_EXPLAIN_MST", ["T7aEx3Mj"], 1.00),
        ("F_SUBLIMATION_RECIPE_MST", ["oV3yjI6u", "47s39AqP"], 1.00),
        ("F_UNIT_EXPLAIN_MST", ["fYhnz5N9", "J5QKLzW7", "SAh4cnW2", "BGWpF0i2", "Q1d8m7yt", "ShTbN3q9"], 0.99),
        ("F_NV_EX_CLASS_UP_MST", ["q4mpoKz2"], 1.00),
        ("F_GAME_TITLE_MST", ["G4L0YIB2"], 1.00),
        ("F_UNIT_SUB_CATEGORY_MST", ["G4L0YIB2"], 1.00),
        ("F_ITEM_MST", ["G4L0YIB2"], 1.00),
        ("F_ITEM_EXPLAIN_MST", ["T7aEx3Mj", "VC9F3eJn"], 1.00),
        ("F_FIELD_EFFECT_MST", ["T7aEx3Mj", "VC9F3eJn"], 1.00),
        ("F_PROCESS_TYPE_MST", ["VC9F3eJn"], 1.00),
        ("F_PROCESS_PASSIVE_TYPE_MST", ["VC9F3eJn"], 1.00),
    ]
    hangul_re = re.compile(r"[가-힣]")
    for tbl, tcols, min_ratio in ko_specs:
        jpk = {P.row_key(tbl, r) for r in src_rows(tbl)}
        ported_t = [r for r in out_rows(tbl) if P.row_key(tbl, r) not in jpk]
        ne = sum(1 for r in ported_t for c in tcols if str(r.get(c, "")).strip())
        ko = sum(1 for r in ported_t for c in tcols
                 if str(r.get(c, "")).strip() and hangul_re.search(str(r.get(c, ""))))
        ratio = (ko / ne) if ne else 1.0
        check(f"{tbl}: Korean coverage >= {int(min_ratio*100)}% ({ko}/{ne} = {ratio*100:.2f}%)",
              ne > 0 and ratio >= min_ratio,
              f"(ko={ko}, ne={ne}, ratio={ratio:.4f})")

    lb_by_id = {str(r.get("PR2HIc71")): r for r in out_rows("F_LIMITBURST_MST")}
    ae_by_id = {str(r.get("Ga5V42LZ")): r.get("T7aEx3Mj", "") for r in out_rows("F_ABILITY_EXPLAIN_MST")}
    elena_lb = lb_by_id.get("401008407", {})
    check("Elena (401008407) LB '구제의 빛' name & description in Korean",
          elena_lb.get("G4L0YIB2") == "구제의 빛" and bool(hangul_re.search(elena_lb.get("6uvHX2JG", ""))),
          f"(name={elena_lb.get('G4L0YIB2')!r}, desc={elena_lb.get('6uvHX2JG')!r})")
    for aid, want_name in (
        ("912567", "블로섬 아츠"),
        ("912568", "오로라 아츠"),
        ("912569", "크리스탈의 검"),
        ("912570", "오로라 템페스트"),
        ("912598", "오로라 블로섬 아츠"),
    ):
        got_name = ab_by_id.get(aid, "")
        got_desc = ae_by_id.get(aid, "")
        check(f"Elena skill {aid} ({want_name}) name & desc in Korean",
              got_name == want_name and bool(hangul_re.search(got_desc)),
              f"(name={got_name!r}, desc={got_desc[:40]!r})")

    print("=" * 72)
    print("7c. v0.2.0 master audit tables + 155-unit TMR/STMR + 100% ability explain")
    print("=" * 72)
    eq_by_id = {str(r.get("J1YX9kmM")): r for r in out_rows("F_EQUIP_ITEM_MST")}
    eq_ex_by_id = {str(r.get("J1YX9kmM")): r for r in out_rows("F_EQUIP_ITEM_EXPLAIN_MST")}
    mat_by_id = {str(r.get("H5jBL0Vf")): r for r in out_rows("F_MATERIA_MST")}
    over_1520m = [eid for eid in eq_by_id if eid.isdigit() and int(eid) >= 1_520_000_000]
    check("F_EQUIP_ITEM_MST: all itemType=21 IDs < 1,520,000,000",
          not over_1520m, str(over_1520m[:5]))

    tmr_stmr_bad = []
    tmr_stmr_checked = 0
    for u in ported_units:
        uid = str(u.get("3HriTp6B"))
        for col in ("9mu4boy7", "C74EmZ1I"):
            raw_ref = str(u.get(col, "")).strip()
            if not raw_ref or raw_ref == "0":
                continue
            segs = raw_ref.split(":")
            kind, tid = segs[0], segs[1]
            tmr_stmr_checked += 1
            if kind == "21":
                eq_r = eq_by_id.get(tid)
                ex_r = eq_ex_by_id.get(tid)
                if not eq_r or not ex_r:
                    tmr_stmr_bad.append((uid, col, raw_ref, "missing_equip_or_explain"))
                    continue
                if int(tid) >= 1_520_000_000:
                    tmr_stmr_bad.append((uid, col, tid, "id>=1520000000"))
                iid = str(eq_r.get("0HUPxDf1", "")).strip()
                fn = icon_map.get(iid, "")
                if not fn or fn not in all_item_files:
                    tmr_stmr_bad.append((uid, col, tid, f"missing_icon:{iid}:{fn}"))
                if not hangul_re.search(str(eq_r.get("G4L0YIB2", ""))):
                    tmr_stmr_bad.append((uid, col, tid, f"non_ko_name:{eq_r.get('G4L0YIB2')}"))
                if not hangul_re.search(str(ex_r.get("T7aEx3Mj", ""))):
                    tmr_stmr_bad.append((uid, col, tid, f"non_ko_desc:{ex_r.get('T7aEx3Mj')}"))
            elif kind == "22":
                mat_r = mat_by_id.get(tid)
                if not mat_r:
                    tmr_stmr_bad.append((uid, col, raw_ref, "missing_materia"))
                    continue
                iid = str(mat_r.get("0HUPxDf1", "")).strip()
                fn = icon_map.get(iid, "")
                if not fn or fn not in all_item_files:
                    tmr_stmr_bad.append((uid, col, tid, f"missing_icon:{iid}:{fn}"))
                if not hangul_re.search(str(mat_r.get("G4L0YIB2", ""))):
                    tmr_stmr_bad.append((uid, col, tid, f"non_ko_name:{mat_r.get('G4L0YIB2')}"))
            else:
                tmr_stmr_bad.append((uid, col, raw_ref, f"unexpected_kind:{kind}"))
    check(f"162 GL chars (441 rows): 100% TMR/STMR resolvable + Korean + icons ({tmr_stmr_checked} refs)",
          tmr_stmr_checked >= 441 and not tmr_stmr_bad, str(tmr_stmr_bad[:5]))

    unit_by_uid = {str(r.get("3HriTp6B")): r for r in ported_units}
    for spot_uid, label in (("401013107", "Kaito"), ("401008407", "Elena")):
        u = unit_by_uid.get(spot_uid, {})
        tmr_s = str(u.get("9mu4boy7", "")).split(":")
        stmr_s = str(u.get("C74EmZ1I", "")).split(":")
        ok_tmr = (len(tmr_s) >= 2 and tmr_s[0] == "21" and tmr_s[1] in eq_by_id and tmr_s[1] in eq_ex_by_id
                  and int(tmr_s[1]) < 1_520_000_000 and bool(hangul_re.search(eq_by_id[tmr_s[1]]["G4L0YIB2"])))
        ok_stmr = (len(stmr_s) >= 2 and (
            (stmr_s[0] == "21" and stmr_s[1] in eq_by_id and stmr_s[1] in eq_ex_by_id
             and int(stmr_s[1]) < 1_520_000_000 and bool(hangul_re.search(eq_by_id[stmr_s[1]]["G4L0YIB2"])))
            or (stmr_s[0] == "22" and stmr_s[1] in mat_by_id
                and bool(hangul_re.search(mat_by_id[stmr_s[1]]["G4L0YIB2"])))
        ))
        check(f"{label} ({spot_uid}) TMR & STMR resolve in Korean with valid IDs",
              ok_tmr and ok_stmr, f"(TMR={u.get('9mu4boy7')}, STMR={u.get('C74EmZ1I')})")

    for tbl in ("F_ITEM_MST", "F_ITEM_EXPLAIN_MST", "F_VISION_CARD_EXP_PATTERN_MST",
                "F_VISION_CARD_GROW_MST", "F_FIELD_EFFECT_MST", "F_PROCESS_TYPE_MST",
                "F_PROCESS_PASSIVE_TYPE_MST", "F_OVER_DRIVE_MST"):
        ok, detail = jp_preserved(tbl)
        check(f"{tbl}: JP rows preserved byte-identical", ok, detail)

    jp_item_ids = {str(r.get("tL6G9egd")) for r in src_rows("F_ITEM_MST")}
    item_out = out_rows("F_ITEM_MST")
    item_by_id = {str(r.get("tL6G9egd")): r for r in item_out}
    ported_item_ids = set(item_by_id) - jp_item_ids
    eq("F_ITEM_MST: 133 GL items ported", len(ported_item_ids), 133)
    jp_item_ex_ids = {str(r.get("tL6G9egd")) for r in src_rows("F_ITEM_EXPLAIN_MST")}
    item_ex_by_id = {str(r.get("tL6G9egd")): r for r in out_rows("F_ITEM_EXPLAIN_MST")}
    ported_item_ex_ids = set(item_ex_by_id) - jp_item_ex_ids
    eq("F_ITEM_EXPLAIN_MST: 133 GL item explains ported", len(ported_item_ex_ids), 133)
    check("F_ITEM_EXPLAIN_MST: covers 100% of ported items", ported_item_ids <= set(item_ex_by_id))

    missing_item_fks = []
    for tbl, cols in (
        ("F_SACRIFICE_MST", ("tL6G9egd", "1swM3H4T", "q1PJQ3eE")),
        ("F_NV_EX_CLASS_UP_MST", ("KCk8u0am",)),
        ("F_UNIT_CLASS_UP_MST", ("KCk8u0am",)),
        ("F_SUBLIMATION_RECIPE_MST", ("HS7V6Ww1",)),
        ("F_UNIT_MST", ("Ew8e6BAc", "9mu4boy7", "C74EmZ1I")),
    ):
        jpk = {P.row_key(tbl, r) for r in src_rows(tbl)}
        for r in out_rows(tbl):
            if P.row_key(tbl, r) in jpk:
                continue
            for col in cols:
                val = str(r.get(col, "")).strip()
                if not val or val == "0":
                    continue
                if ":" in val:
                    for part in val.split(","):
                        segs = part.split(":")
                        if len(segs) >= 2 and segs[0] == "20" and segs[1] not in item_by_id:
                            missing_item_fks.append((tbl, col, segs[1]))
                elif val not in item_by_id:
                    missing_item_fks.append((tbl, col, val))
    check("F_ITEM_MST: 100% FK coverage across sacrifice/EX/class-up/sublimation/unit",
          not missing_item_fks, str(missing_item_fks[:5]))
    check("F_ITEM_MST spot checks (Kaito fragment / Elena prism / Azure Pearl)",
          item_by_id.get("310000900", {}).get("G4L0YIB2") == "해류를 일으키는 자 카이토의 조각"
          and item_by_id.get("310000400", {}).get("G4L0YIB2") == "엘레나의 휘원"
          and item_by_id.get("1209002041", {}).get("G4L0YIB2") == "푸른 구슬")

    vc_exp_out = out_rows("F_VISION_CARD_EXP_PATTERN_MST")
    vc_grow_out = out_rows("F_VISION_CARD_GROW_MST")
    eq("F_VISION_CARD_EXP_PATTERN_MST: +2 rows (pattern 1002)",
       len(vc_exp_out), len(src_rows("F_VISION_CARD_EXP_PATTERN_MST")) + 2)
    eq("F_VISION_CARD_GROW_MST: +2 rows (pattern 1002)",
       len(vc_grow_out), len(src_rows("F_VISION_CARD_GROW_MST")) + 2)
    vc_exp_pats = {str(r.get("0W7g6YXS")) for r in vc_exp_out}
    vc_grow_keys = {(str(r.get("aU3o2D4t")), str(r.get("uk6Wh8mw"))) for r in vc_grow_out}
    miss_vc_exp = [r.get("5giCMUd2") for r in ported_vc_rows if str(r.get("0W7g6YXS")) not in vc_exp_pats]
    miss_vc_grow = [r.get("5giCMUd2") for r in ported_vc_rows
                    if (str(r.get("aU3o2D4t")), str(r.get("uk6Wh8mw"))) not in vc_grow_keys]
    check("VC exp/grow tables cover 100% of ported VCs (incl. 401002801 pattern 1002)",
          "1002" in vc_exp_pats and ("2", "1002") in vc_grow_keys and not miss_vc_exp and not miss_vc_grow,
          f"(miss_exp={miss_vc_exp[:3]}, miss_grow={miss_vc_grow[:3]})")

    fe_out = out_rows("F_FIELD_EFFECT_MST")
    fe_by_id = {str(r.get("Kj4V1iGe")): r for r in fe_out}
    eq("F_FIELD_EFFECT_MST: +32 GL field effects", len(fe_out), len(src_rows("F_FIELD_EFFECT_MST")) + 32)
    miss_fe_refs = []
    for tbl in ("F_ABILITY_MST", "F_MAGIC_MST", "F_LIMITBURST_LV_MST", "F_LEADER_SKILL_MST"):
        jpk = {P.row_key(tbl, r) for r in src_rows(tbl)}
        for r in out_rows(tbl):
            if P.row_key(tbl, r) in jpk:
                continue
            for pt, ha in zip(str(r.get("2kq0BpnD", "")).split("@"), str(r.get("Ha9G5sCS", "")).split("@")):
                if pt.strip() == "160":
                    for tok in tokens_of(ha):
                        if len(tok) >= 6 and tok not in fe_by_id:
                            miss_fe_refs.append((tbl, r.get(P.PORT_TABLES[tbl]), tok))
    check("F_FIELD_EFFECT_MST: 100% process_type=160 field effect refs resolve",
          not miss_fe_refs, str(miss_fe_refs[:5]))

    pt_out = out_rows("F_PROCESS_TYPE_MST")
    ppt_out = out_rows("F_PROCESS_PASSIVE_TYPE_MST")
    eq("F_PROCESS_TYPE_MST: +23 GL active process types",
       len(pt_out), len(src_rows("F_PROCESS_TYPE_MST")) + 23)
    eq("F_PROCESS_PASSIVE_TYPE_MST: +6 GL passive process types",
       len(ppt_out), len(src_rows("F_PROCESS_PASSIVE_TYPE_MST")) + 6)
    all_pt_ids = {str(r.get("apws18uk")) for r in pt_out} | {str(r.get("NEG80AtH")) for r in ppt_out}
    miss_pts = set()
    for tbl in ("F_ABILITY_MST", "F_MAGIC_MST", "F_LIMITBURST_LV_MST", "F_LEADER_SKILL_MST"):
        jpk = {P.row_key(tbl, r) for r in src_rows(tbl)}
        for r in out_rows(tbl):
            if P.row_key(tbl, r) in jpk:
                continue
            for p in str(r.get("2kq0BpnD", "")).split("@"):
                p = p.strip()
                if p and p != "0" and p not in all_pt_ids:
                    miss_pts.add((tbl, p))
    check("F_PROCESS_TYPE_MST + F_PROCESS_PASSIVE_TYPE_MST: 100% 2kq0BpnD coverage",
          not miss_pts, str(sorted(miss_pts)[:5]))

    jp_pt_ids = {str(r.get("apws18uk")) for r in src_rows("F_PROCESS_TYPE_MST")}
    jp_ppt_ids = {str(r.get("NEG80AtH")) for r in src_rows("F_PROCESS_PASSIVE_TYPE_MST")}
    ported_pt_rows = [r for r in pt_out if str(r.get("apws18uk")) not in jp_pt_ids]
    ported_ppt_rows = [r for r in ppt_out if str(r.get("NEG80AtH")) not in jp_ppt_ids]

    jp_allowed_tags = {
        "br", "hr", "t", "/color", "font", "/font", "arg", "/arg",
        "hit", "var", "resist_badstate", "param", "tribe", "equip", "beast",
        "badstate", "get_elem", "atk_elem", "atk_type", "ability_name_link",
        "field_effect_link", "item", "calc", "get_param", "get_beast",
        "get_status", "equip_item", "skill_list", "rate_limit", "target",
        "status", "get_max", "get_min", "materia", "explain", "lb_cost",
        "get_badstate", "ability_name", "atk_badstate", "get_atk_elem",
        "buff_effect", "resist_elem", "ability",
    }
    jp_cond_lhs = {
        "param", "div_param", "cnt", "plus", "minus", "adr", "sid",
        "atk_elem", "atk_type", "cmd_type", "lb", "var", "target", "range",
    }
    jp_cond_ops = {"eq", "ne", "gt", "lt", "ge", "le"}
    tag_grammar_errs = []
    for tbl_label, prows, id_col in (
        ("F_PROCESS_TYPE_MST", ported_pt_rows, "apws18uk"),
        ("F_PROCESS_PASSIVE_TYPE_MST", ported_ppt_rows, "NEG80AtH"),
    ):
        for r in prows:
            pid = str(r.get(id_col))
            s = str(r.get("VC9F3eJn", ""))
            if "@@" in s:
                tag_grammar_errs.append((tbl_label, pid, "forbidden_@@"))
            stripped = re.sub(r"<[^<>]+>", "", s)
            if "<" in stripped or ">" in stripped:
                tag_grammar_errs.append((tbl_label, pid, "broken_angle_bracket"))
            if_stack = []
            color_depth = 0
            font_depth = 0
            arg_depth = 0
            for m in re.finditer(r"<([^<>]+)>", s):
                body = m.group(1)
                tok0 = body.split()[0]
                if tok0.startswith("color="):
                    if not re.match(r"^color=(default|\d+:\d+:\d+)$", tok0):
                        tag_grammar_errs.append((tbl_label, pid, f"bad_color:{tok0}"))
                    color_depth += 1
                    continue
                if tok0 == "/color":
                    color_depth -= 1
                    if color_depth < 0:
                        tag_grammar_errs.append((tbl_label, pid, "extra_/color"))
                    continue
                if tok0 == "font":
                    font_depth += 1
                    continue
                if tok0 == "/font":
                    font_depth -= 1
                    if font_depth < 0:
                        tag_grammar_errs.append((tbl_label, pid, "extra_/font"))
                    continue
                if tok0 == "arg":
                    arg_depth += 1
                    continue
                if tok0 == "/arg":
                    arg_depth -= 1
                    if arg_depth < 0:
                        tag_grammar_errs.append((tbl_label, pid, "extra_/arg"))
                    continue
                if re.match(r"^if\d*$", tok0):
                    if tok0 in if_stack:
                        tag_grammar_errs.append((tbl_label, pid, f"nested_same_if:{tok0}"))
                    if_stack.append(tok0)
                    cm = re.search(r"(?:^|\s)cond=([^\s>]+)", body)
                    if not cm:
                        tag_grammar_errs.append((tbl_label, pid, f"missing_cond:{body[:40]}"))
                        continue
                    c = cm.group(1)
                    parts = c.split("/")
                    lhs_head = parts[0].split(";")[0]
                    if lhs_head not in jp_cond_lhs:
                        tag_grammar_errs.append((tbl_label, pid, f"unknown_cond_lhs:{c[:40]}"))
                    if lhs_head in ("plus", "minus"):
                        if len(parts) != 3 or not (parts[1].isdigit() and parts[2].isdigit()):
                            tag_grammar_errs.append((tbl_label, pid, f"bad_plus_minus:{c[:40]}"))
                    else:
                        if len(parts) < 3 or parts[1] not in jp_cond_ops:
                            tag_grammar_errs.append((tbl_label, pid, f"bad_cond_op:{c[:40]}"))
                    if lhs_head == "div_param":
                        dparts = parts[0].split(";")
                        if len(dparts) != 4 or not dparts[1].isdigit() or dparts[2] not in ("&", ":") or not dparts[3].isdigit():
                            tag_grammar_errs.append((tbl_label, pid, f"bad_div_param:{parts[0]}"))
                    continue
                if re.match(r"^/if\d*$", tok0):
                    want_open = tok0[1:]
                    if not if_stack or if_stack[-1] != want_open:
                        tag_grammar_errs.append((tbl_label, pid, f"unmatched_{tok0}"))
                    else:
                        if_stack.pop()
                    continue
                if tok0 not in jp_allowed_tags:
                    tag_grammar_errs.append((tbl_label, pid, f"unknown_tag:{tok0}"))
            if if_stack or color_depth != 0 or font_depth != 0 or arg_depth != 0:
                tag_grammar_errs.append((tbl_label, pid, f"unbalanced(if={if_stack},c={color_depth},f={font_depth},a={arg_depth})"))
    check("F_PROCESS_TYPE_MST & F_PROCESS_PASSIVE_TYPE_MST: 100% JP 11.0.0 libgame.so tag grammar valid",
          not tag_grammar_errs, str(tag_grammar_errs[:8]))

    pt_by_id = {str(r.get("apws18uk")): str(r.get("VC9F3eJn", "")) for r in ported_pt_rows}
    check("F_PROCESS_TYPE_MST 1005/1012/1017 preserve <target>",
          all("<target>" in pt_by_id.get(pid, "") for pid in ("1005", "1012", "1017")),
          str({pid: "<target>" in pt_by_id.get(pid, "") for pid in ("1005", "1012", "1017")}))

    unit_ko_clean = {
        (str(r.get("G4L0YIB2", ""))[:-5] if str(r.get("G4L0YIB2", "")).endswith(" (GL)") else str(r.get("G4L0YIB2", "")))
        for r in unit_out
    }
    ported_items = [r for r in item_out if str(r.get("tL6G9egd")) in ported_item_ids]
    prism_items = [r for r in ported_items if str(r.get("G4L0YIB2", "")).endswith("의 휘원")]
    frag_items = [r for r in ported_items if str(r.get("G4L0YIB2", "")).endswith("의 조각")]
    bad_pf = [
        (r.get("tL6G9egd"), r.get("G4L0YIB2"))
        for r in prism_items + frag_items
        if str(r.get("G4L0YIB2", ""))[:-4] not in unit_ko_clean
    ]
    check(f"F_ITEM_MST: all {len(prism_items)} prisms & {len(frag_items)} fragments match F_UNIT_MST Korean names",
          len(prism_items) == 57 and len(frag_items) == 68 and not bad_pf,
          f"(prisms={len(prism_items)}, frags={len(frag_items)}, bad={bad_pf[:5]})")

    od_out = out_rows("F_OVER_DRIVE_MST")
    od_src = src_rows("F_OVER_DRIVE_MST")
    eq("F_OVER_DRIVE_MST: +2 GL rows (Wilhelm 401016607)", len(od_out), len(od_src) + 2)
    check("F_OVER_DRIVE_MST: JP column order preserved", list(od_out[0].keys()) == list(od_src[0].keys()))
    wilhelm_od = [r for r in od_out if str(r.get("woghJa61")) == "401016607"]
    check("F_OVER_DRIVE_MST: Wilhelm 401016607 has 2 rows with 8o5xdsY4=='0' and abilities 918680/918681",
          len(wilhelm_od) == 2
          and all(str(r.get("8o5xdsY4")) == "0" for r in wilhelm_od)
          and {str(r.get("Ga5V42LZ")) for r in wilhelm_od} == {"918680", "918681"},
          str(wilhelm_od))
    for od_aid in ("918680", "918681"):
        check(f"Overdrive ability {od_aid} present in Korean in F_ABILITY_MST + F_ABILITY_EXPLAIN_MST",
              bool(hangul_re.search(ab_by_id.get(od_aid, "")))
              and bool(hangul_re.search(ae_by_id.get(od_aid, ""))),
              f"(name={ab_by_id.get(od_aid)!r}, desc={ae_by_id.get(od_aid)!r})")

    ported_ab_ids = {str(r.get("Ga5V42LZ")) for r in ported_abl}
    miss_ae = sorted(ported_ab_ids - set(ae_by_id))
    empty_ae = [aid for aid in sorted(ported_ab_ids) if not str(ae_by_id.get(aid, "")).strip()]
    check("F_ABILITY_EXPLAIN_MST: 100% coverage & non-empty Korean for all ported abilities",
          not miss_ae and not empty_ae,
          f"(miss={miss_ae[:5]}, empty={empty_ae[:5]})")
    for synth_aid in ("911768", "911835"):
        check(f"Synthesized F_ABILITY_EXPLAIN_MST {synth_aid} localized to Korean",
              bool(hangul_re.search(ae_by_id.get(synth_aid, ""))),
              f"(desc={ae_by_id.get(synth_aid)!r})")

    print("=" * 72)
    print("8. overlays: gacha (v0.2.0 61-banner overhaul) / valid ids / nv cards / translation")
    print("=" * 72)
    base_gacha = json.loads((P._ENGINE_OVERLAY / "gacha_authored.json").read_text(encoding="utf-8"))
    gacha = json.loads((OUT / "overlay" / "gacha_authored.json").read_text(encoding="utf-8"))
    eq("gacha: 61 restructured banners", len(gacha["banners"]), 61)
    by_tab = {}
    for b in gacha["banners"]:
        by_tab.setdefault(b.get("tab_group"), []).append(str(b["id"]))
    eq("gacha: 18 ffbe banners", len(by_tab.get("ffbe", [])), 18)
    eq("gacha: 22 ff_series banners", len(by_tab.get("ff_series", [])), 22)
    eq("gacha: 21 collaborations banners", len(by_tab.get("collaborations", [])), 21)
    eq("gacha: 99100014 FP banner last in ffbe tab", by_tab["ffbe"][-1], "99100014")

    out_by = {str(b["id"]): b for b in gacha["banners"]}
    ticket_bound = {
        "99210005", "99210007", "99210008", "99210009", "99210010",
        "99210012", "99210013", "99211003", "99211010",
        "99920006", "99920024", "99920030", "99920037",
        "99200000", "99100014",
    }
    check("gacha: all 13 ticket-bound IDs + 99200000 + 99100014 preserved",
          ticket_bound <= set(out_by), str(sorted(ticket_bound - set(out_by))))

    ported_unit_ids = {str(r.get("3HriTp6B")) for r in ported_units}
    ported_rarity_by_uid = {
        str(r.get("3HriTp6B")): int(r.get("9fW0TePj") or 0)
        for r in ported_units
    }
    mst_by_uid_all = {str(r.get("3HriTp6B")): r for r in unit_out}
    fam_min_all = {}
    for uid_k, r in mst_by_uid_all.items():
        fam_k = str(r.get("woghJa61") or uid_k)
        rar_k = int(r.get("9fW0TePj") or 0)
        if rar_k > 0:
            fam_min_all[fam_k] = min(fam_min_all.get(fam_k, 99), rar_k)

    def _is_nva(uid_s):
        r = mst_by_uid_all.get(uid_s, {})
        if int(r.get("9fW0TePj") or 0) != 7:
            return False
        fam_k = str(r.get("woghJa61") or uid_s)
        return fam_k != uid_s or fam_min_all.get(fam_k, 7) < 7

    by_prefix = {}
    for r in ported_units:
        uid = str(r.get("3HriTp6B"))
        by_prefix.setdefault(uid[:7], []).append(uid)
    rep_ids = {
        min(ids, key=lambda u: (ported_rarity_by_uid.get(u, 99), u))
        for ids in by_prefix.values()
    }
    eq("gacha: one representative per GL character", len(rep_ids), 162)

    all_banner = out_by["99200000"]
    all_bp_ids = {str(p.get("unit_id")) for p in all_banner["banner_pool"]}
    eq("gacha: 99200000 has exact 1218 unique rare families (1056 JP + 162 GL)", len(all_bp_ids), 1218)
    check("gacha: all 162 GL base representatives in 99200000", rep_ids <= all_bp_ids)
    check("gacha: 99200000 contains 0 NVA duplicates", not any(_is_nva(u) for u in all_bp_ids))
    eq("gacha: 99100014 FP banner has 26 units", len(out_by["99100014"]["banner_pool"]), 26)

    cat_rare_uids = set()
    dup_cat_uids = []
    bad_rates = []
    bad_rarities = []
    micro_banners = []
    low_max_rar = []
    bad_nva_banners = []
    bad_previews = []
    for b in gacha["banners"]:
        bid = str(b["id"])
        pool = b.get("pool") or []
        bp = b.get("banner_pool") or []
        rsum = sum(float(p.get("rate") or 0.0) for p in pool)
        if abs(rsum - 1.0) >= 1e-6:
            bad_rates.append((bid, rsum))
        for p in pool:
            uid = str(p.get("unit_id"))
            want = int(mst_by_uid_all.get(uid, {}).get("9fW0TePj") or 0)
            if int(p.get("rarity") or 0) != want:
                bad_rarities.append((bid, uid, p.get("rarity"), want))
        pv = b.get("preview_units") or []
        if bid in ("99100014", "99200000"):
            if pv != []:
                bad_previews.append((bid, "expected empty preview"))
        else:
            bp_ids = {str(p["unit_id"]) for p in bp}
            if not (1 <= len(pv) <= 12) or not set(pv) <= bp_ids:
                bad_previews.append((bid, len(pv)))
            if len(bp) < 4:
                micro_banners.append((bid, len(bp)))
            if max(int(p["rarity"]) for p in bp) < 5:
                low_max_rar.append(bid)
            base_nv_cnt = sum(1 for p in bp if int(p["rarity"]) == 7 and not _is_nva(str(p["unit_id"])))
            nva_cnt = sum(1 for p in bp if _is_nva(str(p["unit_id"])))
            if nva_cnt > 0 and base_nv_cnt > 0:
                bad_nva_banners.append((bid, base_nv_cnt, nva_cnt))
            for p in bp:
                uid = str(p["unit_id"])
                if _is_nva(uid):
                    continue
                if uid in cat_rare_uids:
                    dup_cat_uids.append((bid, uid))
                cat_rare_uids.add(uid)

    check("gacha: all 61 banners have rate sum == 1.0 (<1e-6)", not bad_rates, str(bad_rates[:5]))
    check("gacha: all pool entries match F_UNIT_MST base rarity", not bad_rarities, str(bad_rarities[:5]))
    check("gacha: 0 micro banners (<4u)", not micro_banners, str(micro_banners))
    check("gacha: 0 rare banners with max_rarity < 5", not low_max_rar, str(low_max_rar))
    check("gacha: NVA removed on all banners with Base-NV (preserved on 0-Base-NV 99920030)",
          not bad_nva_banners and sum(1 for p in out_by["99920030"]["banner_pool"] if _is_nva(str(p["unit_id"]))) == 2,
          str(bad_nva_banners))
    check("gacha: 1218 rare families partition cleanly across category banners (0 dup, exact match to 99200000)",
          not dup_cat_uids and cat_rare_uids == all_bp_ids,
          f"(dups={dup_cat_uids[:3]}, diff={len(cat_rare_uids ^ all_bp_ids)})")
    check("gacha: all preview_units valid (<=12, in banner_pool, [] on FP/All)",
          not bad_previews, str(bad_previews[:5]))
    check("gacha: key GL NVs featured in mixed banner preview_units (2B/A2, Lara, Addison, Olive)",
          "401013807" in out_by["99920010"]["preview_units"]
          and "401013907" in out_by["99920010"]["preview_units"]
          and "401012007" in out_by["99920023"]["preview_units"]
          and "401014707" in out_by["99920009"]["preview_units"]
          and "401013507" in out_by["99100010"]["preview_units"])

    from collections import Counter as _Counter
    gl_all_entries = [p for p in all_banner["banner_pool"] if str(p["unit_id"]) in rep_ids]
    gl_rar_dist = dict(sorted(_Counter(int(p["rarity"]) for p in gl_all_entries).items()))
    eq("gacha: GL base rarity distribution {3:10, 4:26, 5:63, 7:63}",
       gl_rar_dist, {3: 10, 4: 26, 5: 63, 7: 63})

    season_ids = {str(p.get("unit_id")) for p in out_by["99100011"]["banner_pool"]}
    action_ids = {str(p.get("unit_id")) for p in out_by["99920023"]["banner_pool"]}
    artist_ids = {str(p.get("unit_id")) for p in out_by["99920009"]["banner_pool"]}
    jc_dx_ids = {
        min(ids, key=lambda u: (ported_rarity_by_uid.get(u, 99), u))
        for pref, ids in by_prefix.items()
        if any(str(r.get("taQ69cIx")) in ("90004", "90005")
               for r in ported_units if str(r.get("3HriTp6B"))[:7] == pref)
    }
    addison_ids = {
        min(ids, key=lambda u: (ported_rarity_by_uid.get(u, 99), u))
        for pref, ids in by_prefix.items()
        if any(str(r.get("taQ69cIx")) == "90009"
               for r in ported_units if str(r.get("3HriTp6B"))[:7] == pref)
    }
    eq("gacha: JC3+DeusEx count == 8 in 99920023", len(jc_dx_ids), 8)
    eq("gacha: Addison Rae count == 2 in 99920009", len(addison_ids), 2)
    check("gacha: JC3/DeusEx/Addison evicted from 99100011 and placed in collab banners",
          jc_dx_ids <= action_ids and addison_ids <= artist_ids
          and not ((jc_dx_ids | addison_ids) & season_ids))

    ba_out_path = OUT / "overlay" / "jp_banner_art.json"
    manifest_path = OUT / "gacha_restructure_manifest.json"
    check("overlay: jp_banner_art.json exists", ba_out_path.is_file())
    check("output: gacha_restructure_manifest.json exists", manifest_path.is_file())
    ba_out = json.loads(ba_out_path.read_text(encoding="utf-8"))["art"]
    season_art_map = {
        k: v for k, v in ba_out.items()
        if isinstance(v, dict) and str(v.get("path", "")).startswith("exvius/data/static/client/files/ko/season_art/")
    }
    eq("overlay: jp_banner_art has exact 118 season_art entries (59x2)", len(season_art_map), 118)
    u32_png_sizes = {m["extract_size"] for m in members if m["name"].lower().endswith(".png")}
    art_clashes = [
        (k, v.get("size"), v.get("path"))
        for k, v in season_art_map.items()
        if v.get("size") in u32_png_sizes
    ]
    check("overlay: 0 season_art size clashes with unit32.cpk PNGs", not art_clashes, str(art_clashes[:5]))
    art_mismatches = []
    for b in gacha["banners"]:
        bid = str(b["id"])
        if bid in ("99100014", "99200000"):
            continue
        lk = (b.get("art") or {}).get("banner")
        dk = (b.get("art") or {}).get("detail_banner")
        if ba_out.get(lk, {}).get("path") != f"exvius/data/static/client/files/ko/season_art/{bid}_list.png":
            art_mismatches.append((bid, "list", lk))
        if ba_out.get(dk, {}).get("path") != f"exvius/data/static/client/files/ko/season_art/{bid}_detail.png":
            art_mismatches.append((bid, "detail", dk))
    check("overlay: all 59 non-native banners map 1:1 to jp_banner_art season_art paths",
          not art_mismatches, str(art_mismatches[:5]))
    manifest_doc = json.loads(manifest_path.read_text(encoding="utf-8"))
    eq("manifest: total_banners == 61", manifest_doc.get("total_banners"), 61)
    eq("manifest: rare_families == 1218", manifest_doc.get("rare_families"), 1218)
    eq("manifest: season_art_entries == 118", manifest_doc.get("season_art_entries"), 118)

    base_names_path = P.ROOT / "build" / "engine_overlay" / "jp_unit_names_ko.json"
    if not base_names_path.exists():
        base_names_path = P._ENGINE_OVERLAY / "jp_unit_names_ko.json"
    base_names = json.loads(base_names_path.read_text(encoding="utf-8"))
    ported_ids = {str(r.get("3HriTp6B")) for r in ported_units}
    base_jp_names = {k: v for k, v in base_names.items() if k not in ported_ids}
    out_names_path = OUT / "overlay" / "jp_unit_names_ko.json"
    check("overlay: jp_unit_names_ko.json exists", out_names_path.is_file())
    out_names = json.loads(out_names_path.read_text(encoding="utf-8"))
    eq("overlay: jp_unit_names_ko.json count (3512 + 441)",
       len(out_names), len(base_jp_names) + len(ported_units))
    check("overlay: jp_unit_names_ko.json preserves all base JP names",
          all(out_names.get(k) == v for k, v in base_jp_names.items()))
    check("overlay: jp_unit_names_ko.json has all 441 GL (GL) names",
          all(out_names.get(str(r.get("3HriTp6B"))) == r.get("G4L0YIB2")
              and str(out_names.get(str(r.get("3HriTp6B")), "")).endswith(" (GL)")
              for r in ported_units))

    import types as _types
    import jp_gacha as _jg

    sample_banner = {
        "id": "99999999",
        "name": "GL 테스트 배너",
        "pool": [
            {"unit_id": "100005805", "rarity": 5, "rate": 0.25},
            {"unit_id": "401009907", "rarity": 7, "rate": 0.25},
            {"unit_id": "401004005", "rarity": 5, "rate": 0.25},
            {"unit_id": "401004203", "rarity": 3, "rate": 0.25},
        ],
    }
    mst_by_uid = {str(r.get("3HriTp6B")): r for r in unit_out}
    fake_fg = _types.ModuleType("ffbe_gacha")
    fake_fg.all_banners = lambda: [sample_banner]
    fake_ps = _types.ModuleType("player_state")
    fake_ps.expand_pool = lambda b: list(b["pool"])
    fake_ps._load_ndjson = lambda fn, key: mst_by_uid if fn == "F_UNIT_MST.ndjson" else {}
    fake_ps.MST_DIR = str(OUT / "static" / "mst_decoded")

    saved_mods = {k: sys.modules.get(k) for k in ("ffbe_gacha", "player_state")}
    saved_globals = (_jg._NAMES_KO, _jg._UNIT_SERIES, _jg._UNIT_NAMES_MST)
    try:
        sys.modules["ffbe_gacha"] = fake_fg
        sys.modules["player_state"] = fake_ps
        _jg._NAMES_KO = dict(out_names)
        _jg._UNIT_SERIES = None
        _jg._UNIT_NAMES_MST = None
        html_overlay = _jg.rates_page("99999999")
        check("rates_page (overlay): renders GL Korean names without numeric IDs",
              html_overlay is not None
              and "성광의 엘레나 (GL)" in html_overlay
              and "리코 로드리게즈 (GL)" in html_overlay
              and "아니카 스벤슨 (GL)" in html_overlay
              and "401009907" not in html_overlay
              and "401004005" not in html_overlay
              and "401004203" not in html_overlay)
        _jg._NAMES_KO = dict(base_names)
        _jg._UNIT_NAMES_MST = None
        html_fallback = _jg.rates_page("99999999")
        check("rates_page (MST fallback): renders GL Korean names without numeric IDs",
              html_fallback is not None
              and "성광의 엘레나 (GL)" in html_fallback
              and "리코 로드리게즈 (GL)" in html_fallback
              and "아니카 스벤슨 (GL)" in html_fallback
              and "401009907" not in html_fallback
              and "401004005" not in html_fallback
              and "401004203" not in html_fallback)
        check("rates_page (MST fallback): sorts by resolved Korean display name",
              html_fallback is not None
              and html_fallback.find("리코 로드리게즈 (GL)") < html_fallback.find("마리"))
    finally:
        for k, v in saved_mods.items():
            if v is None:
                sys.modules.pop(k, None)
            else:
                sys.modules[k] = v
        _jg._NAMES_KO, _jg._UNIT_SERIES, _jg._UNIT_NAMES_MST = saved_globals

    base_valid = json.loads((P._ENGINE_OVERLAY / "jp_valid_ids.json").read_text(encoding="utf-8"))
    valid = json.loads((OUT / "overlay" / "jp_valid_ids.json").read_text(encoding="utf-8"))
    remapped_vcs = {P.remap_prefix_value(v) for v in summary["vision_cards"]}
    # engine_overlay/jp_valid_ids.json already holds the v0.2.0 post-port state,
    # so assert superset/containment against JP-derived ported sets, not base deltas.
    check("valid: kind10/kind20/kind21/kind22/kind27 never shrink vs engine base",
          all(len(valid["kinds"][k]) >= len(base_valid["kinds"][k])
              for k in ("10", "20", "21", "22", "27")))
    check("valid: kind10 contains all 441 ported GL unit ids",
          ported_unit_ids <= {str(i) for i in valid["kinds"]["10"]})
    check("valid: kind20 contains all 133 ported GL items",
          ported_item_ids <= {str(i) for i in valid["kinds"]["20"]})
    check("valid: kind21 contains all 200 ported GL equips",
          ported_eq_ids <= {str(i) for i in valid["kinds"]["21"]})
    _ported_mat_ids = {str(r.get("H5jBL0Vf")) for r in ported_mats}
    check("valid: kind22 contains all 112 ported GL materias",
          _ported_mat_ids <= {str(i) for i in valid["kinds"]["22"]})
    check("valid: kind27 contains all 108 remapped GL VCs",
          remapped_vcs <= {str(i) for i in valid["kinds"]["27"]})
    check("valid: kind27 contains remapped GL VCs (401020101/401020201) and all 16 newly ported VCs",
          {"401020101", "401020201", "401007801", "401009501", "401011001", "401011101", "401020901"} <= set(valid["kinds"]["27"])
          and not ({"401008501", "401008601", "401020301"} & set(valid["kinds"]["27"])))
    check("valid: conflict units remapped (11)",
          len(valid["conflict_units"]) == 11
          and all(any(c.startswith(p) for p in NEW_PREFIXES)
                  for c in valid["conflict_units"]))
    check("valid: kind10 == all merged unit ids",
          {str(i) for i in valid["kinds"]["10"]}
          == {str(r.get("3HriTp6B")) for r in unit_out})

    nv_src = P._IOS_APP / "nv_vision_cards.json"
    if not nv_src.exists():
        nv_src = P._ENGINE_OVERLAY / "nv_vision_cards.json"
    base_nv = json.loads(nv_src.read_text(encoding="utf-8"))
    nv = json.loads((OUT / "overlay" / "nv_vision_cards.json").read_text(encoding="utf-8"))
    base_nv_units = base_nv.get("units", {})
    vc_out_by_id = {str(r.get("5giCMUd2")): r for r in vc_out_all}
    all_vc_ids = set(vc_out_by_id)
    check("nv: non-ported base entries preserved",
          all(nv["units"].get(uid) == info
              for uid, info in base_nv_units.items()
              if uid not in ported_unit_ids))
    ported_in_nv = {uid: info for uid, info in nv["units"].items() if uid in ported_unit_ids}
    non_nv_polluted = [
        uid for uid in ported_in_nv
        if ported_rarity_by_uid.get(uid) != 7
        or (str(mst_by_uid_all.get(uid, {}).get("JPW8Vs40") or "0") in ("", "0") and uid not in base_nv_units)
    ]
    check("nv: 0 non-NV ported units polluted (incl. ★7 Kaito/Godrea/Foo absent)",
          not non_nv_polluted
          and all(u not in nv["units"] for u in ("401020107", "401020207", "401020307")),
          str(non_nv_polluted[:5]))
    eq("nv: all 63 GL Base-NV chars + King Bradley NVA mapped (64 distinct prefixes)",
       len({uid[:7] for uid in ported_in_nv}), 64)
    check("nv: all ported VC links resolve in F_VISION_CARD_MST and match card_name verbatim",
          all(
              info["vision_card"] in all_vc_ids
              and info.get("card_name") == vc_out_by_id[info["vision_card"]].get("G4L0YIB2")
              and (info["vision_card"] in remapped_vcs) == str(info.get("card_name", "")).endswith(" [GL]")
              for info in ported_in_nv.values()
          ))
    canonical_nv_expected = {
        "401009907": "401000401",
        "401015107": "401007801",
        "401015607": "401008701",
        "401015907": "401009501",
        "401016407": "401011001",
        "401016507": "401011101",
        "401016707": "401020901",
        "401014807": "401006901",
        "401009127": "338000101",
        "401020407": "401005501", "401020417": "401005501",
        "401020507": "401005701", "401020517": "401005701",
        "401020607": "401006201", "401020617": "401006201",
        "401020707": "401006501", "401020717": "401006501",
        "401015507": "401020201", "401015517": "401020201",
        "401020807": "401002201", "401020817": "401002201",
        "401020907": "401002301", "401020917": "401002301",
        "401021007": "401002801", "401021017": "401002801",
        "401021107": "401003401", "401021117": "401003401",
        "401021207": "401003601", "401021217": "401003601",
        "401021307": "401003901", "401021317": "401003901",
        "401021407": "401006101", "401021417": "401006101",
    }
    bad_canonical_nv = [
        (uid, nv["units"].get(uid, {}).get("vision_card"), want)
        for uid, want in canonical_nv_expected.items()
        if nv["units"].get(uid, {}).get("vision_card") != want
    ]
    check("nv: canonical official VC mappings verified (Elena/Kir/Hyoh/Mirei/FF/Eithne/Esther/Chow/Bradley/remapped)",
          not bad_canonical_nv, str(bad_canonical_nv[:5]))

    tr = json.loads((OUT / "gl_ko_translation_source.json").read_text(encoding="utf-8"))
    check("translation: items present", tr["total_items"] > 0 and len(tr["items"]) == tr["total_items"])
    check("translation: unique strings consistent",
          tr["unique_strings"] == len(tr["strings"]))
    check("translation: includes unit/ability text",
          {it["table"] for it in tr["items"]} >= {"F_UNIT_MST", "F_ABILITY_MST"})

    print("=" * 72)
    print("9. incremental pack")
    print("=" * 72)
    zpath = OUT / "jpkr-gl-units-r1.zip"
    if "jpkr-gl-units-r1.zip" not in summary.get("artifacts", {}):
        print("SKIP  incremental zip checks (--no-zip build)", flush=True)
    else:
        check("incremental zip exists", zpath.exists())
        with zipfile.ZipFile(zpath) as z:
            check("zip CRC clean", z.testzip() is None)
            names = z.namelist()
            bad = [n for n in names
                   if n.startswith("/") or "\\" in n or ":" in n
                   or any(part in ("", ".", "..") for part in n.split("/"))]
            check("zip entry paths valid", not bad, str(bad[:5]))
            required = (
                ["res/flat/unit32.cpk", "res/flat/visioncard_gl.cpk",
                 "res/flat/item_gl.cpk", "res/flat/series_gl.cpk"]
                + ["res/flat/" + m for m in summary["lb_movies"]]
                + ["res/flat/" + m for m in summary.get("bgm_assets", [])]
            )
            missing = [r for r in required if r not in names]
            check("zip contains required entries", not missing, str(missing[:5]))
            n_tables = len(P.PORT_TABLES)
            eq(f"zip has {n_tables} dat masters",
               sum(1 for n in names if n.startswith("res/mst/")), n_tables)
            eq(f"zip has {n_tables} merged ndjson",
               sum(1 for n in names if n.startswith("static/mst_decoded/")), n_tables)
            eq("zip has 47 ui_ko/morale assets",
               sum(1 for n in names if n.startswith("ui_ko/morale/")), 47)
            zip_ui_ko_root = sorted(
                n[len("ui_ko/"):]
                for n in names
                if n.startswith("ui_ko/") and "/" not in n[len("ui_ko/"):]
            )
            expected_ticket_btns = [
                f"gacha_button_{kind}_{idx}.png"
                for kind in ("single", "multi")
                for idx in (1, 2)
            ]
            expected_ui_ko_root = sorted([
                "index.txt",
                "gacha_banner_normal.png",
                "gacha_20170515_banner_rare.png",
                *(f"unit_type_{r}.png" for r in (
                    "all", "matk", "mdef", "obstruct", "patk",
                    "pdef", "recovery", "sale", "support", "synthesis",
                )),
                *expected_ticket_btns,
            ])
            eq("zip has 16 ui_ko/*.png overrides + merged ui_ko/index.txt",
               zip_ui_ko_root, expected_ui_ko_root)

            base_data018 = P.ROOT / "build" / "out" / "release" / "rev10" / "jpkr-data-018.zip"
            if not base_data018.is_file():
                base_data018 = P._DEFAULT_MAIN / "build" / "out" / "release" / "rev10" / "jpkr-data-018.zip"
            check("baseline rev10 jpkr-data-018.zip exists for ui_ko/index.txt superset check",
                  base_data018.is_file(), str(base_data018))
            if base_data018.is_file() and "ui_ko/index.txt" in names:
                with zipfile.ZipFile(base_data018) as bz:
                    base_idx = [
                        ln.strip()
                        for ln in bz.read("ui_ko/index.txt").decode("utf-8").splitlines()
                        if ln.strip()
                    ]
                raw_zip_idx = z.read("ui_ko/index.txt")
                zip_idx_text = raw_zip_idx.decode("utf-8")
                zip_idx = [ln.strip() for ln in zip_idx_text.splitlines() if ln.strip()]
                eq("baseline rev10 ui_ko/index.txt line count == 1135", len(base_idx), 1135)
                eq("merged ui_ko/index.txt exact line count == 1186 (1135 + 47 morale + 4 ticket_btn)",
                   len(zip_idx), 1186)
                eq("merged ui_ko/index.txt has 0 duplicates", len(zip_idx), len(set(zip_idx)))
                check("merged ui_ko/index.txt uses LF and fits jp_ui_override.c limits (<=2048, <128B/line)",
                      b"\r" not in raw_zip_idx and zip_idx_text.endswith("\n")
                      and len(zip_idx) <= 2048
                      and all(0 < len(ln) < 128 and not ln.startswith("/") and "\\" not in ln for ln in zip_idx))
                missing_base = [ln for ln in base_idx if ln not in set(zip_idx)]
                check("merged ui_ko/index.txt is a 100% superset of rev10 jpkr-data-018.zip (1,135 lines)",
                      not missing_base, f"missing={missing_base[:5]}")
                zip_uiko_assets = [
                    n[len("ui_ko/"):] for n in names
                    if n.startswith("ui_ko/") and n != "ui_ko/index.txt"
                ]
                missing_assets = [a for a in zip_uiko_assets if a not in set(zip_idx)]
                check("merged ui_ko/index.txt registers all 63 ui_ko/ assets in zip (incl. 4 gacha_button_* + 47 morale/*)",
                      not missing_assets and set(expected_ticket_btns) <= set(zip_idx),
                      f"missing={missing_assets[:5]}")
                check("zip ui_ko/index.txt matches OUT/ui_ko/index.txt byte-for-byte",
                      raw_zip_idx == (OUT / "ui_ko" / "index.txt").read_bytes())
                check("zip gacha_banner_normal.png matches patched 640x392 (80,769 B, a5f91699...)",
                      z.read("ui_ko/gacha_banner_normal.png") == (OUT / "legacy_640x392" / "gacha_banner_normal.png").read_bytes()
                      and P.sha256_bytes(z.read("ui_ko/gacha_banner_normal.png")).startswith("a5f91699"))
                bad_tbtn = [
                    fn for fn in expected_ticket_btns
                    if z.read("ui_ko/" + fn) != (OUT / "ticket_btn_ko" / fn).read_bytes()
                ]
                check("zip gacha_button_{single,multi}_{1,2}.png match ticket_btn_ko 4 files",
                      not bad_tbtn, str(bad_tbtn))
            zip_season_art = sorted(
                n[len("static/client/files/ko/season_art/"):]
                for n in names
                if n.startswith("static/client/files/ko/season_art/")
            )
            eq("zip has 118 ko/season_art banner PNGs", len(zip_season_art), 118)
            expected_season_art = sorted(
                str(v["path"]).rsplit("/", 1)[-1] for v in season_art_map.values()
            )
            eq("zip ko/season_art matches jp_banner_art.json 1:1",
               zip_season_art, expected_season_art)
            want_total = 2 * n_tables + 10 + len(expected_ui_ko_root) + len(expected_season_art) + len(required)
            eq(f"zip has {want_total} total entries", len(names), want_total)

            forbidden = [n for n in names if not datapack_allows(n)]
            check("every zip entry accepted by DataPack.destination()",
                  not forbidden, str(forbidden[:5]))
            targets = {}
            for n in names:
                t = datapack_target(n)
                if t is not None:
                    targets.setdefault(t, []).append(n)
            dup_targets = {t: v for t, v in targets.items() if len(v) > 1}
            check("no duplicate DataPack.destination() target paths",
                  not dup_targets, str(list(dup_targets.items())[:3]))
            check("zip keeps overlay/summary out (engine bundle only)",
                  not any(n.startswith("overlay/") or n == "metadata/gl_port_summary.json"
                          for n in names))

            jp_res_ids = {str(r.get("9ZCEWn0z")) for r in src_rows("F_RESOURCE_MST")}
            new_res = [r for r in out_rows("F_RESOURCE_MST")
                       if str(r.get("9ZCEWn0z")) not in jp_res_ids]
            flat_files = {n[len("res/flat/"):] for n in names if n.startswith("res/flat/")}
            dangling = [str(r.get("pJ56sAEo")) for r in new_res
                        if str(r.get("pJ56sAEo")) not in flat_files]
            check("every new F_RESOURCE_MST file shipped in res/flat/", not dangling,
                  str(dangling[:5]))
            check("new F_RESOURCE_MST rows include BGM 9000543",
                  any(str(r.get("9ZCEWn0z")) == "9000543" for r in new_res))
            eq("F_RESOURCE_MST merge stats add up",
               summary["merge_stats"]["F_RESOURCE_MST"]["added"], len(new_res))

    print("=" * 72)
    print("10. jp_korean.py extended .dat integrity & stamp guards")
    print("=" * 72)
    patch_doc = json.loads(KO_PATCH.read_text(encoding="utf-8"))
    unit_spec = patch_doc["files"]["Ver1355_SsidX62G.dat"]
    ext_unit_dat = OUT / "mst" / "Ver1355_SsidX62G.dat"
    eq("jp_korean: valid extended .dat recognized as 'extended'",
       jp_korean._patch_one_dat(ext_unit_dat, unit_spec), "extended")
    item_spec = patch_doc["files"]["Ver982_1CUX0Qwr.dat"]
    ext_item_dat = OUT / "mst" / "Ver982_1CUX0Qwr.dat"
    eq("jp_korean: extended F_ITEM_MST Ver982_1CUX0Qwr.dat recognized as 'extended'",
       jp_korean._patch_one_dat(ext_item_dat, item_spec), "extended")

    with tempfile.TemporaryDirectory() as tmp:
        td = Path(tmp)
        corrupt = td / "Ver1355_SsidX62G.dat"
        corrupt.write_bytes(ext_unit_dat.read_bytes() + b"NOT_VALID_BASE64!!!\n")
        eq("jp_korean: corrupted extended .dat rejected as 'mismatch'",
           jp_korean._patch_one_dat(corrupt, unit_spec), "mismatch")

        trunc = td / "Ver1355_SsidX62G.dat"
        raw_lines = ext_unit_dat.read_bytes().splitlines()
        trunc.write_bytes(b"\n".join(raw_lines[:-1] + [raw_lines[-1][:20]]) + b"\n")
        eq("jp_korean: truncated tail line rejected as 'mismatch'",
           jp_korean._patch_one_dat(trunc, unit_spec), "mismatch")

        native_files = td / "files"
        state_dir = native_files / "exvius" / "state"
        ffbe_ko = native_files / "ffbe" / "mst_ko"
        ios_mst = native_files / "ffbe" / "mst"
        for d in (native_files, state_dir, ffbe_ko, ios_mst):
            d.mkdir(parents=True, exist_ok=True)

        class _DummySt:
            STATE_FILE = str(state_dir / "campaign.json")

        class _DummyServer:
            st = _DummySt()

        jp_korean.apply_mst_ko_patch(_DummyServer())
        stamp_file = native_files / "exvius" / "mst_ko_patch.stamp"
        check("jp_korean: stamp NOT written when present_count == 0",
              not stamp_file.exists())

        (native_files / "Ver1355_SsidX62G.dat").write_bytes(ext_unit_dat.read_bytes() + b"CORRUPT!!!\n")
        jp_korean.apply_mst_ko_patch(_DummyServer())
        check("jp_korean: stamp NOT written when verified < present_count (corrupt present file)",
              not stamp_file.exists())

        shutil.copyfile(ext_unit_dat, native_files / "Ver1355_SsidX62G.dat")
        jp_korean.apply_mst_ko_patch(_DummyServer())
        check("jp_korean: stamp written when verified == present_count (partial valid dir)",
              stamp_file.is_file())
        stamp_partial = stamp_file.read_text(encoding="utf-8").strip()

        for bname, spec in patch_doc["files"].items():
            ext_cand = OUT / "mst" / bname
            if ext_cand.is_file():
                shutil.copyfile(ext_cand, native_files / bname)
                shutil.copyfile(KO_MST / bname, ffbe_ko / bname)
                shutil.copyfile(KO_MST / bname, ios_mst / bname)
            else:
                shutil.copyfile(KO_MST / bname, native_files / bname)
                shutil.copyfile(KO_MST / bname, ffbe_ko / bname)
        stale_other_i = native_files / "ExtraNonSpecTok.i"
        stale_other_i.write_bytes(b"stale")
        stale_unit_i = native_files / "SsidX62G.i"
        stale_unit_i.write_bytes(b"stale")

        jp_korean.apply_mst_ko_patch(_DummyServer())
        check("jp_korean: stamp written and refreshed when remaining files arrive",
              stamp_file.is_file() and stamp_file.read_text(encoding="utf-8").strip() != stamp_partial)
        stamp_txt1 = stamp_file.read_text(encoding="utf-8").strip()
        check("jp_korean: stamp includes extended fingerprint",
              "Ver1355_SsidX62G.dat:" in stamp_txt1, stamp_txt1[:120])
        check("jp_korean: extended .dat synced to ffbe/mst_ko and ffbe/mst",
              jp_korean._sha256_file(ffbe_ko / "Ver1355_SsidX62G.dat")
              == jp_korean._sha256_file(native_files / "Ver1355_SsidX62G.dat")
              and jp_korean._sha256_file(ios_mst / "Ver1355_SsidX62G.dat")
              == jp_korean._sha256_file(native_files / "Ver1355_SsidX62G.dat"))
        check("jp_korean: modified table .i cleared while unrelated .i preserved",
              not stale_unit_i.exists() and stale_other_i.exists())

        orig_st = (native_files / "Ver1355_SsidX62G.dat").stat()
        unit_bytes = (native_files / "Ver1355_SsidX62G.dat").read_bytes()
        r2_bytes = unit_bytes + raw_lines[0] + b"\n"
        (native_files / "Ver1355_SsidX62G.dat").write_bytes(r2_bytes)
        os.utime(native_files / "Ver1355_SsidX62G.dat", ns=(orig_st.st_atime_ns, orig_st.st_mtime_ns))
        stale_unit_i.write_bytes(b"stale-unit-r2")
        stale_other_i.write_bytes(b"keep-other-r2")
        jp_korean.apply_mst_ko_patch(_DummyServer())
        stamp_txt2 = stamp_file.read_text(encoding="utf-8").strip()
        check("jp_korean: r1->r2 update invalidates stamp, resyncs & clears only modified .i",
              stamp_txt2 != stamp_txt1
              and not stale_unit_i.exists()
              and stale_other_i.exists()
              and jp_korean._sha256_file(ffbe_ko / "Ver1355_SsidX62G.dat")
              == jp_korean._sha256_file(native_files / "Ver1355_SsidX62G.dat"))

        stale_icon_i = native_files / "LM1APs6u.i"
        stale_icon_i.write_bytes(b"fresh-icon")
        jp_korean.apply_mst_ko_patch(_DummyServer())
        check("jp_korean: subsequent boot hits stamp cache and keeps fresh LM1APs6u.i",
              stale_icon_i.exists())

    print("=" * 72)
    print("11. Track B CoW 7 (4010208-4010214): names/stats/skills/LB/VC/morale")
    print("=" * 72)
    trackb_expected = {
        "4010116": ("4010208", "루이즈"),
        "4010117": ("4010209", "백룡의 링"),
        "4010128": ("4010210", "폭풍 추적자 에스더"),
        "4010132": ("4010211", "빌크"),
        "4010133": ("4010212", "팔라딘 실비"),
        "4010134": ("4010213", "사무라이 치즈루"),
        "4010144": ("4010214", "복수의 칼날 이바라"),
    }
    stat_cols = ["em5hx4FX", "L0MX7edB", "o7Ynu1XP", "6tyb58Kc", "Y9H6TWnv", "sa8Ewx3H"]
    gl_by_uid_tb = {str(r.get("3HriTp6B")): r for r in src_rows("F_UNIT_MST", gl=True)}
    jp_by_uid_tb = {str(r.get("3HriTp6B")): r for r in src_rows("F_UNIT_MST")}
    out_by_uid_tb = {str(r.get("3HriTp6B")): r for r in unit_out}
    lb_by_id_tb = {str(r.get("PR2HIc71")): r for r in out_rows("F_LIMITBURST_MST")}
    # Non-regression + Track B: for every remapped prefix, ported stats must
    # equal the GL original and differ from the JP reverse-imported row.
    for old_p, new_p in sorted(P.PREFIX_REMAP.items()):
        for gl_uid in sorted(u for u in gl_by_uid_tb if u.startswith(old_p)):
            new_uid = new_p + gl_uid[7:]
            row = out_by_uid_tb.get(new_uid)
            check(f"TrackB/remap {new_uid}: present (GL suffix, rarity kept)",
                  row is not None
                  and str(row.get("G4L0YIB2", "")).endswith(" (GL)")
                  and int(row.get("9fW0TePj") or 0) == int(gl_by_uid_tb[gl_uid].get("9fW0TePj") or 0),
                  f"(got {row.get('G4L0YIB2') if row else None!r})")
            if row is None:
                continue
            gl_row = gl_by_uid_tb.get(gl_uid, {})
            jp_row = jp_by_uid_tb.get(gl_uid, {})
            check(f"TrackB/remap {new_uid}: stats == GL original, != JP counterpart",
                  all(str(row.get(c)) == str(gl_row.get(c)) for c in stat_cols)
                  and any(str(row.get(c)) != str(jp_row.get(c)) for c in stat_cols),
                  f"(ported={[row.get(c) for c in stat_cols]}, gl={[gl_row.get(c) for c in stat_cols]})")
    for old_p, (new_p, ko_name) in sorted(trackb_expected.items()):
        for suf in ("07", "17"):
            uid = new_p + suf
            row = out_by_uid_tb.get(uid, {})
            check(f"TrackB {uid}: Korean name '{ko_name} (GL)' in MST + jp_unit_names_ko",
                  row.get("G4L0YIB2") == ko_name + " (GL)"
                  and out_names.get(uid) == ko_name + " (GL)",
                  f"(mst={row.get('G4L0YIB2')!r}, names={out_names.get(uid)!r})")
            check(f"TrackB {uid}: LB row present with non-empty name",
                  uid in lb_by_id_tb and bool(str(lb_by_id_tb[uid].get("G4L0YIB2", "")).strip()),
                  f"(lb={lb_by_id_tb.get(uid, {}).get('G4L0YIB2')!r})")
        # Skills: every ability referenced by this character's series rows resolves.
        fam_uids = [new_p + suf for suf in ("07", "17")]
        fam_keys = {str(out_by_uid_tb[u].get("woghJa61") or u) for u in fam_uids if u in out_by_uid_tb}
        ref_aids = set()
        for r in out_rows("F_UNIT_SERIES_LV_ACQUIRE_MST"):
            if str(r.get("woghJa61")) in fam_keys:
                ref_aids.update(t for t in tokens_of("".join(str(v) for v in r.values())) if t in ab_by_id)
        check(f"TrackB {new_p}: series skills resolve ({len(ref_aids)} abilities, explains 100%)",
              len(ref_aids) >= 10 and all(a in ae_by_id for a in ref_aids),
              f"(refs={len(ref_aids)})")
    trackb_vc_expected = {
        "401020807": "401002201", "401020907": "401002301",
        "401021007": "401002801", "401021107": "401003401",
        "401021207": "401003601", "401021307": "401003901",
        "401021407": "401006101",
    }
    check("TrackB: NV official VCs canonical for 07/17 forms and resolve in F_VISION_CARD_MST",
          all(nv["units"].get(uid, {}).get("vision_card") == vc
              and vc in all_vc_ids
              for uid, vc in trackb_vc_expected.items())
          and all(nv["units"].get(uid[:-2] + "17", {}).get("vision_card") == vc
                  for uid, vc in trackb_vc_expected.items()),
          str({u: nv["units"].get(u, {}).get("vision_card") for u in trackb_vc_expected}))
    check("TrackB: GL-only VCs under remapped prefixes ported as [GL] rows (401020801/401020901)",
          str(vc_out_by_id.get("401020801", {}).get("G4L0YIB2", "")).endswith(" [GL]")
          and str(vc_out_by_id.get("401020901", {}).get("G4L0YIB2", "")).endswith(" [GL]"))
    trackb_movies = {"Ver2_LBMovie401020807_common.cpk", "Ver1_LBMovie401021007_common.cpk",
                     "Ver1_LBMovie401021107_common.cpk", "Ver1_LBMovie401021207_common.cpk",
                     "Ver1_LBMovie401021407_common.cpk"}
    check("TrackB: renamed CG LB movies shipped under new ids",
          trackb_movies <= set(summary["lb_movies"])
          and all((OUT / "flat" / m).is_file() and (OUT / "flat" / m).stat().st_size > 1_000_000
                  for m in trackb_movies),
          str(sorted(trackb_movies - set(summary["lb_movies"]))))
    check("TrackB: morale UI assets present (47) in summary + out/ui_ko/morale",
          len(summary.get("morale_ui_assets", [])) == 47
          and all((OUT / "ui_ko" / "morale" / f).is_file() for f in summary["morale_ui_assets"]))
    _arrow_ok = True
    for _an in ("morale_arrow_up.png", "morale_arrow_down.png", "mb_arrow_red.png"):
        _ap = OUT / "ui_ko" / "morale" / _an
        if not _ap.is_file():
            _arrow_ok = False
            break
        with P.Image.open(_ap) as _im:
            if _im.size[0] <= 0 or _im.size[1] <= 0 or _im.convert("RGBA").getchannel(3).getbbox() is None:
                _arrow_ok = False
    _fnt20 = OUT / "ui_ko" / "morale" / "morale_num_20.fnt"
    check("TrackB: morale buff arrows non-empty PNGs + morale_num_20 page file matches",
          _arrow_ok and _fnt20.is_file()
          and 'file="morale_num_20.png"' in _fnt20.read_text(encoding="utf-8"))
    _proc_texts = [str(r.get("VC9F3eJn", "")) for tbl in ("F_PROCESS_TYPE_MST", "F_PROCESS_PASSIVE_TYPE_MST")
                   for r in out_rows(tbl)]
    check("TrackB: morale/process texts reference new ids, no old GL ids leak",
          any("401021407" in tx for tx in _proc_texts)
          and not any(old_p + suf in tx for tx in _proc_texts
                      for old_p in trackb_expected for suf in ("07", "17")))
    _ba = summary.get("banner_assignment", {})
    check("TrackB: reps in 99200000 + JP-mirrored category banners",
          all(uid in _ba.get("99200000", []) for uid in trackb_vc_expected)
          and "401020807" in _ba.get("99100018", [])
          and "401020907" in _ba.get("99100016", [])
          and all(u in _ba.get("99100017", []) for u in
                  ("401021007", "401021107", "401021207", "401021307"))
          and "401021407" in _ba.get("99100013", []))

    print("=" * 72)
    print(f"RESULT: {_checks - len(_failures)}/{_checks} checks passed")
    if _failures:
        print("FAILED: " + ", ".join(_failures))
        return 1
    print("ALL PASS")
    return 0


_MORALE_POPUP_EXPECTED_SIZES = {
    "eg_web_frame_top.png": (640, 12),
    "battle_list_return_btn1.png": (178, 150),
    "tuto_help_icon1.png": (104, 104),
    "common_bg.png": (640, 413),
    "tfa_mission_frame_top.png": (640, 48),
    "tfa_plate_left.png": (72, 48),
    "tfa_plate_middle.png": (80, 48),
    "tfa_plate_right.png": (72, 48),
    "tfa_campaign_frame_center.png": (24, 24),
    "tfa_score_bonus_frame.png": (640, 40),
}

_MORALE_TAB_NAMES = (
    "mba_tab_abilities_on.png", "mba_tab_abilities_off.png",
    "mba_tab_triggers_on.png", "mba_tab_triggers_off.png",
)


def _assert_tab_text_stripped(body):
    with P.Image.open(P.io.BytesIO(body)) as im:
        rgba = im.convert("RGBA")
        assert rgba.size == (316, 64), rgba.size
        px = rgba.load()
        # Interior rectangle is a clean smooth gradient (no white English glyphs or dark outlines).
        max_step = 0
        max_bright = 0
        for y in range(23, 55):
            for x in range(14, 302):
                r, g, b, _a = px[x, y]
                max_bright = max(max_bright, min(r, g, b))
                if x > 14:
                    pr, pg, pb, _pa = px[x - 1, y]
                    max_step = max(max_step, abs(r - pr), abs(g - pg), abs(b - pb))
                if y > 23:
                    pr, pg, pb, _pa = px[x, y - 1]
                    max_step = max(max_step, abs(r - pr), abs(g - pg), abs(b - pb))
        assert max_bright < 170, f"bright baked text pixel remains (min-channel={max_bright})"
        assert max_step < 25, f"baked text edge remains (max pixel step={max_step})"


def test_morale_tab_sprites_have_no_baked_english_text():
    assets = P.extract_morale_ui_assets()
    for name in _MORALE_TAB_NAMES:
        body = assets.get(name)
        assert body, f"missing morale tab asset {name}"
        _assert_tab_text_stripped(body)
        for root in (OUT / "ui_ko" / "morale",
                     P.ROOT / "build" / "engine_overlay" / "morale_ko"):
            p = root / name
            assert p.is_file(), f"missing generated tab file {p}"
            on_disk = p.read_bytes()
            assert on_disk == body, f"{p} is not synced with extracted tab PNG"
            _assert_tab_text_stripped(on_disk)


def test_morale_popup_gl_assets():
    assets = P.extract_morale_ui_assets()
    assert len(assets) == 47, f"expected 47 morale UI assets, got {len(assets)}"
    for name, size in _MORALE_POPUP_EXPECTED_SIZES.items():
        body = assets.get(name)
        assert body, f"missing morale popup asset {name}"
        assert body[:8] == b"\x89PNG\r\n\x1a\n", f"{name} is not a PNG"
        with P.Image.open(P.io.BytesIO(body)) as im:
            assert im.size == size, f"{name}: got {im.size}, expected {size}"
    for root in (OUT / "ui_ko" / "morale",
                 P.ROOT / "build" / "engine_overlay" / "morale_ko"):
        for name in _MORALE_POPUP_EXPECTED_SIZES:
            p = root / name
            assert p.is_file(), f"missing generated file {p}"
            data = p.read_bytes()
            assert data[:8] == b"\x89PNG\r\n\x1a\n" and len(data) > 0, f"invalid PNG {p}"


if __name__ == "__main__":
    sys.exit(main())
