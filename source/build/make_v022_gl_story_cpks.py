"""Exvius KR v0.2.2 -- GL Story Events CPK Localization, Asset Audit & Resource Map Builder.

Extracts all 126 original map+scene CPKs for the 9 GL story events (8 active v0.2.1
GL story events + GL-9935 Fundamental Forces: Orphan Arc) from GL release-2026.11.04.9,
audits all binary external asset references (`map.bin` / `*_event.bin` / `F_MISSION_MST`),
localizes every `*_event_text.txt`, `*_event_teller.txt`, `map_text.txt`, and `map_teller.txt`
into FFBE Korean (using official Gumi Korean from `_sg.txt` column 3 + handcrafted Korean
overrides in `translations/v022-story-ko/gl_story_events_ko.json`), patches CPKs in-place
via `tools/cpk_inplace.py` + `jp_story_patch.fix_cpk_toc_sort`, writes exact
`F_RESOURCE_MAP_MST` rows from `F_RESOURCE_MAP_MST.ndjson.global`, and executes a 100%
automated roundtrip verification across all 126 CPKs.

Usage:
  python -I -X utf8 build/make_v022_gl_story_cpks.py
"""

from __future__ import annotations

import argparse
import collections
import json
import re
import shutil
import sys
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DEFAULT_MAIN_ROOT = Path(r"C:\Users\USER\Documents\Projects\exvius-offline-ko")
DEFAULT_JP_PACK = Path(r"D:\Downloads\ffbejpdata\ffbejpdata")
DEFAULT_JP_MST = DEFAULT_MAIN_ROOT / "build" / "out" / "jp_offline" / "engine" / "static" / "mst_decoded"
DEFAULT_V021_DIR = Path(
    r"C:\Users\USER\.t3\worktrees\exvius-offline-ko\feat-v0.2.0-gl-port-57052c4c5975744a\build\out\v021_gl_events"
)
DEFAULT_KO_JSON = ROOT / "translations" / "v022-story-ko" / "gl_story_events_ko.json"
DEFAULT_OUT_DIR = ROOT / "build" / "out" / "v022_story_restore"

# Ensure cricodecs is importable from worktree or main repo vendor directory
for vendor_candidate in (ROOT / "tools" / "vendor", DEFAULT_MAIN_ROOT / "tools" / "vendor"):
    if vendor_candidate.is_dir():
        sys.path.insert(0, str(vendor_candidate))
sys.path.insert(0, str(ROOT / "tools"))
sys.path.insert(0, str(ROOT / "build"))
sys.path.insert(0, str(ROOT / "build" / "engine_overlay"))

from common_inputs import archive_root  # noqa: E402
from cricodecs import cpk  # noqa: E402
DEFAULT_RELEASE = archive_root('release-2026.11.04.9')
import apply_ko_story as AKS  # noqa: E402
import cpk_inplace  # noqa: E402
import jp_story_patch as JSP  # noqa: E402
from release_reader import Release  # noqa: E402

# 9 GL story events = 126 CPKs total (9 map CPKs + 117 scene CPKs)
EVENT_SPEC = (
    ("970->9802", "970", "Fundamental Forces Ch.1", 900010, 5),
    ("1007->9809", "1007", "Shinobi Arc", 900011, 17),
    ("1033", "1033", "Curse of the Tree Demon", 900012, 5),
    ("1048", "1048", "WOTV Collab", 900013, 3),
    ("1066", "1066", "Researcher Arc", 900014, 17),
    ("1095", "1095", "A Tough Egg to Crack", 900015, 19),
    ("1104->9810", "1104", "Dragon Arc", 900016, 17),
    ("9929", "9929", "Sworn to Slay a Demon", 900017, 17),
    ("9935", "9935", "Fundamental Forces: Orphan Arc", 900018, 17),
)

KO_COL = 3
VER_RE = re.compile(r"^Ver\d+_")
HANGUL_RE = re.compile(r"[\uac00-\ud7a3]")
JP_RE = re.compile(r"[\u3040-\u30ff\u4e00-\u9fff]")
ASCII_WORD_RE = re.compile(r"[A-Za-z]{2,}")
TAG_FULL_RE = re.compile(r"<[^>]+>")
TAG_STRUCT_RE = re.compile(r"<(?:name(?:_npc)?=[^>]+|page|keywait)>", re.IGNORECASE)
ASSET_EXT_RE = re.compile(
    rb"\.(?:png|PNG|acb|ACB|ssbp|bmb|cpk|mp4|jpg|jpeg)(?=[^A-Za-z0-9_.-]|$)"
)

ALLOWED_KO_ASCII_WORDS = frozenset({"FF", "TV", "day"})  # e.g. 'FF', 'TV', 'D-day'


def expected_cpk_list() -> list[tuple[str, str, int, str]]:
    """Return [(event_label, raw_area_id, base_num, cpk_name), ...] for all 126 CPKs."""
    out = []
    for lbl, raw_area, _title, base, cnt in EVENT_SPEC:
        out.append((lbl, raw_area, base, f"{base}.cpk"))
        for idx in range(1, cnt + 1):
            out.append((lbl, raw_area, base, f"{base}{idx:02d}.cpk"))
    assert len(out) == 126, f"Expected 126 CPKs, got {len(out)}"
    return out


def build_release_index(release_dir: Path) -> dict[str, list[tuple[str, str, int, str]]]:
    """Index all files in release zips by Ver-stripped lowercase filename."""
    idx: dict[str, list[tuple[str, str, int, str]]] = collections.defaultdict(list)
    for zpath in sorted(release_dir.glob("*.zip")):
        with zipfile.ZipFile(zpath, "r") as zf:
            for info in zf.infolist():
                if info.is_dir():
                    continue
                fname = Path(info.filename).name
                stripped = VER_RE.sub("", fname)
                idx[stripped.lower()].append((zpath.name, info.filename, info.file_size, stripped))
    return idx


def read_release_asset(
    release_dir: Path,
    rel_idx: dict[str, list[tuple[str, str, int, str]]],
    filename: str,
) -> tuple[bytes, tuple[str, str, int, str]]:
    cands = rel_idx.get(filename.lower())
    if not cands:
        raise FileNotFoundError(f"Asset not found in GL release: {filename}")
    cands = sorted(cands, key=lambda c: (0 if "/common_lang/" in c[1] else 1, -c[2]))
    chosen = cands[0]
    with zipfile.ZipFile(release_dir / chosen[0], "r") as zf:
        return zf.read(chosen[1]), chosen


def parse_sg(blob: bytes) -> dict[str, list[str]]:
    out: dict[str, list[str]] = {}
    for line in blob.decode("utf-8-sig").splitlines():
        if not line:
            continue
        parts = line.split("^")
        out[parts[0]] = parts
    return out


def extract_bin_assets(blob: bytes) -> list[str]:
    """Extract asset filenames from FFBE map.bin / *_event.bin using 2-byte BE length prefixes."""
    found: set[str] = set()
    for match in ASSET_EXT_RE.finditer(blob):
        end = match.end()
        matched = None
        for length in range(5, min(120, end - 1)):
            pos = end - length
            if pos >= 2 and int.from_bytes(blob[pos - 2 : pos], "big") == length:
                cand = blob[pos:end]
                if all(0x20 <= ch <= 0x7E for ch in cand):
                    matched = cand.decode("ascii")
                    break
        if matched:
            found.add(matched)
        else:
            start = end
            while start > 0 and blob[start - 1 : start] in (
                b"ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789_./- !"
            ):
                start -= 1
            if end - start >= 5:
                found.add(blob[start:end].decode("ascii").strip())
    return sorted(found)


def sanitize_ko(text: str) -> str:
    """Replace ASCII comma with U+201A so FFBE's CSV row parser never splits Korean text."""
    return text.replace("\r", "").replace(",", AKS.COMMA)


def resolve_row(
    cpk_name: str,
    filename: str,
    rid: str,
    base_body: str,
    sg_parts: list[str] | None,
    ko_data: dict,
    stats: collections.Counter,
) -> tuple[str, str]:
    """Return (localized_body, source_tag) for a single base text/teller row."""
    en = sg_parts[1] if sg_parts and len(sg_parts) > 1 else ""
    ko_sg = sg_parts[KO_COL] if sg_parts and len(sg_parts) > KO_COL else ""
    ko_clean = TAG_FULL_RE.sub("", ko_sg).strip()
    en_clean = TAG_FULL_RE.sub("", en).strip()
    base_clean = TAG_FULL_RE.sub("", base_body).strip()

    # 1) map_teller.txt
    if filename == "map_teller.txt":
        mt_ov = ko_data.get("map_teller_overrides", {}).get(cpk_name, {})
        if rid in mt_ov:
            stats["map_teller_override"] += 1
            return sanitize_ko(mt_ov[rid]), "override"
        if HANGUL_RE.search(ko_clean):
            stats["map_teller_official_ko"] += 1
            return sanitize_ko(ko_sg), "official_ko"
        en_key = (en or base_body).strip()
        if en_key in ko_data["teller_en_to_ko"]:
            stats["map_teller_glossary"] += 1
            return sanitize_ko(ko_data["teller_en_to_ko"][en_key]), "glossary"
        if not (JP_RE.search(base_clean + ko_clean) or re.search(r"[A-Za-z]", base_clean + en_clean + ko_clean)):
            stats["map_teller_punct_empty"] += 1
            return sanitize_ko(ko_sg if ko_clean else base_body), "punct_empty"
        raise ValueError(f"Untranslated map_teller row: {cpk_name}:{rid} base={base_body!r} en={en!r} ko={ko_sg!r}")

    # 2) map_text.txt
    if filename == "map_text.txt":
        if HANGUL_RE.search(ko_clean):
            stats["map_text_official_ko"] += 1
            return sanitize_ko(ko_sg), "official_ko"
        mt_map = ko_data.get("map_text_ko", {}).get(cpk_name, {})
        if base_body in mt_map:
            stats["map_text_translated"] += 1
            return sanitize_ko(mt_map[base_body]), "translated"
        if en in mt_map:
            stats["map_text_translated"] += 1
            return sanitize_ko(mt_map[en]), "translated"
        if not base_clean and not en_clean and not ko_clean:
            stats["map_text_empty"] += 1
            return base_body, "empty"
        raise ValueError(f"Untranslated map_text row: {cpk_name}:{rid} base={base_body!r} en={en!r} ko={ko_sg!r}")

    # 3) *_event_teller.txt
    if filename.endswith("_event_teller.txt"):
        if HANGUL_RE.search(ko_clean):
            stats["event_teller_official_ko"] += 1
            return sanitize_ko(ko_sg), "official_ko"
        en_key = (en or base_body).strip()
        if en_key in ko_data["teller_en_to_ko"]:
            stats["event_teller_translated"] += 1
            return sanitize_ko(ko_data["teller_en_to_ko"][en_key]), "glossary"
        if not (JP_RE.search(base_clean + ko_clean) or re.search(r"[A-Za-z]", base_clean + en_clean + ko_clean)):
            stats["event_teller_punct_empty"] += 1
            return sanitize_ko(ko_sg if ko_clean else base_body), "punct_empty"
        raise ValueError(f"Untranslated event_teller row: {cpk_name}:{rid} base={base_body!r} en={en!r} ko={ko_sg!r}")

    # 4) *_event_text.txt
    if filename.endswith("_event_text.txt"):
        scene_ov = ko_data.get("scenes_ko", {}).get(cpk_name, {})
        if rid in scene_ov:
            val = sanitize_ko(scene_ov[rid])
            # Strict 1:1 tag check against original English body
            if collections.Counter(TAG_FULL_RE.findall(base_body)) != collections.Counter(TAG_FULL_RE.findall(val)):
                raise ValueError(
                    f"Tag mismatch in scenes_ko {cpk_name}:{rid}:\n"
                    f"  orig={collections.Counter(TAG_FULL_RE.findall(base_body))}\n"
                    f"  new ={collections.Counter(TAG_FULL_RE.findall(val))}"
                )
            stats["event_text_translated"] += 1
            return val, "translated"
        if HANGUL_RE.search(ko_clean):
            stats["event_text_official_ko"] += 1
            return sanitize_ko(ko_sg), "official_ko"
        if not (JP_RE.search(base_clean + ko_clean) or re.search(r"[A-Za-z]", base_clean + en_clean + ko_clean)):
            stats["event_text_punct_empty"] += 1
            return sanitize_ko(ko_sg if ko_clean else base_body), "punct_empty"
        raise ValueError(f"Untranslated event_text row: {cpk_name}:{rid} base={base_body!r} en={en!r} ko={ko_sg!r}")

    raise ValueError(f"Unexpected text filename: {cpk_name}:{filename}")


def localize_one_cpk(
    cpk_name: str,
    orig_bytes: bytes,
    ko_data: dict,
    stats: collections.Counter,
) -> tuple[bytes, dict[str, bytes]]:
    """Patch all base text/teller files inside one CPK in-place. Returns (new_bytes, expected_txt_map)."""
    pkg = cpk.Cpk.load_bytes(orig_bytes, encoding="utf-8")
    infos = list(pkg.file_infos())
    by_name = {info.filename: info for info in infos}

    replace: dict[str, bytes] = {}
    expected_txts: dict[str, bytes] = {}
    for info in infos:
        fn = info.filename
        if not fn.endswith(".txt") or fn.endswith("_sg.txt"):
            continue
        sg_info = by_name.get(fn[:-4] + "_sg.txt")
        if sg_info is None:
            raise ValueError(f"Missing _sg companion file for {cpk_name}:{fn}")
        orig_txt = pkg.file_bytes(info.toc_index)
        sg_map = parse_sg(pkg.file_bytes(sg_info.toc_index))
        lines, nl, bom = AKS.split_rows(orig_txt)
        out_lines: list[str] = []
        for line in lines:
            if not line.strip():
                out_lines.append(line)
                continue
            rid, sep, body = line.partition(",")
            if not sep:
                out_lines.append(line)
                continue
            new_body, _src = resolve_row(cpk_name, fn, rid, body, sg_map.get(rid), ko_data, stats)
            out_lines.append(f"{rid},{new_body}")
        new_txt = AKS.join_rows(out_lines, nl, bom)
        expected_txts[fn] = new_txt
        if new_txt != orig_txt:
            replace[info.full_path] = new_txt

    if not replace:
        return orig_bytes, expected_txts
    patched = cpk_inplace.patch(orig_bytes, replace, encoding="utf-8")
    return patched, expected_txts


def verify_cpk_toc_and_gtoc(cpk_path: Path) -> None:
    """Verify Sorted==1 TOC monotonic order and GTOC Fdata Child/SortFlink invariants."""
    with open(cpk_path, "rb") as fp:
        hdr = JSP._read_chunk_table(fp, 0, b"CPK ")
        toc_off = hdr.get_int(0, b"TocOffset") if hdr.has_col(b"TocOffset") else 0
        if toc_off <= 0:
            return
        toc = JSP._read_chunk_table(fp, toc_off, b"TOC ")
        n = toc.num_rows
        if hdr.has_col(b"Sorted") and hdr.get_int(0, b"Sorted") == 1 and n > 1:
            has_dir = toc.has_col(b"DirName")
            keys = []
            for i in range(n):
                dn = toc.get_str_bytes(i, b"DirName") if has_dir else b""
                fn = toc.get_str_bytes(i, b"FileName")
                path = (dn + b"/" + fn) if dn else fn
                keys.append(JSP._cri_upper_key(path))
            for i in range(n - 1):
                if keys[i] > keys[i + 1]:
                    raise AssertionError(f"{cpk_path.name}: TOC sort violation at row {i}: {keys[i]!r} > {keys[i + 1]!r}")
        gtoc_off = hdr.get_int(0, b"GtocOffset") if hdr.has_col(b"GtocOffset") else 0
        if gtoc_off > 0:
            gtoc = JSP._read_chunk_table(fp, gtoc_off, b"GTOC")
            if gtoc.has_col(b"Fdata"):
                fdata = bytearray(gtoc.get_data_bytes(0, b"Fdata"))
                fenc = fdata[:4] != b"@UTF"
                if fenc:
                    JSP._crypt(fdata)
                fd = JSP._UtfTable(0, fdata, fenc)
                node_of_row = {fd.get_int(k, b"Child"): k for k in range(1, fd.num_rows)}
                if sorted(node_of_row) != list(range(n)):
                    raise AssertionError(f"{cpk_path.name}: GTOC Fdata Child mismatch")
                for k in range(1, fd.num_rows):
                    if fd.get_int(k, b"SortFlink") != node_of_row[k - 1]:
                        raise AssertionError(f"{cpk_path.name}: GTOC Fdata SortFlink mismatch at {k}")


def verify_patched_cpk(
    cpk_name: str,
    orig_bytes: bytes,
    out_path: Path,
    expected_txts: dict[str, bytes],
    ko_data: dict,
) -> dict[str, int]:
    """100% automated roundtrip verification for a single patched CPK."""
    verify_cpk_toc_and_gtoc(out_path)
    out_bytes = out_path.read_bytes()
    p1 = cpk.Cpk.load_bytes(orig_bytes, encoding="utf-8")
    p2 = cpk.Cpk.load_bytes(out_bytes, encoding="utf-8")
    i1 = {info.full_path: info for info in p1.file_infos()}
    i2 = {info.full_path: info for info in p2.file_infos()}
    if set(i1) != set(i2):
        raise AssertionError(f"{cpk_name}: file list changed ({len(i1)} vs {len(i2)})")

    checked = collections.Counter()
    scene_overrides = ko_data.get("scenes_ko", {}).get(cpk_name, {})

    for full_path, a in i1.items():
        b = i2[full_path]
        da = p1.file_bytes(a.toc_index)
        db = p2.file_bytes(b.toc_index)
        fn = a.filename
        if not fn.endswith(".txt") or fn.endswith("_sg.txt"):
            if da != db:
                raise AssertionError(f"{cpk_name}:{full_path}: non-text bytes modified")
            checked["binary_files_identical"] += 1
            continue

        if db != expected_txts[fn]:
            raise AssertionError(f"{cpk_name}:{fn}: roundtrip bytes differ from expected")
        checked["txt_files_verified"] += 1

        sg_full = full_path[:-4] + "_sg.txt"
        sg_map = parse_sg(p1.file_bytes(i1[sg_full].toc_index)) if sg_full in i1 else {}

        la, _, _ = AKS.split_rows(da)
        lb, _, _ = AKS.split_rows(db)
        if len(la) != len(lb):
            raise AssertionError(f"{cpk_name}:{fn}: line count changed ({len(la)} -> {len(lb)})")
        for line_a, line_b in zip(la, lb):
            if not line_a.strip():
                if line_a != line_b:
                    raise AssertionError(f"{cpk_name}:{fn}: blank line modified")
                continue
            rid_a, sep_a, body_a = line_a.partition(",")
            rid_b, sep_b, body_b = line_b.partition(",")
            if not sep_a or not sep_b or rid_a != rid_b:
                raise AssertionError(f"{cpk_name}:{fn}: row id mismatch ({rid_a!r} vs {rid_b!r})")
            if "," in body_b:
                raise AssertionError(f"{cpk_name}:{fn}:{rid_b}: ASCII comma leaked into body: {body_b!r}")
            clean_b = TAG_FULL_RE.sub("", body_b)
            if JP_RE.search(clean_b):
                raise AssertionError(f"{cpk_name}:{fn}:{rid_b}: Japanese leftover: {body_b!r}")
            bad_ascii = [w for w in ASCII_WORD_RE.findall(clean_b) if w not in ALLOWED_KO_ASCII_WORDS]
            if bad_ascii:
                raise AssertionError(f"{cpk_name}:{fn}:{rid_b}: English/ASCII leftover {bad_ascii}: {body_b!r}")

            if fn.endswith("_event_text.txt"):
                if rid_b in scene_overrides:
                    # Strict 1:1 full tag match against original English row
                    if collections.Counter(TAG_FULL_RE.findall(body_a)) != collections.Counter(TAG_FULL_RE.findall(body_b)):
                        raise AssertionError(f"{cpk_name}:{fn}:{rid_b}: full tag mismatch")
                else:
                    # Exact 1:1 full tag match against official Gumi KO column 3
                    sg_parts = sg_map.get(rid_b, [])
                    ko_ref = sg_parts[KO_COL] if len(sg_parts) > KO_COL else body_a
                    if collections.Counter(TAG_FULL_RE.findall(ko_ref)) != collections.Counter(TAG_FULL_RE.findall(body_b)):
                        raise AssertionError(
                            f"{cpk_name}:{fn}:{rid_b}: official KO tag mismatch "
                            f"{TAG_FULL_RE.findall(ko_ref)} vs {TAG_FULL_RE.findall(body_b)}"
                        )
            checked["rows_verified"] += 1

    return dict(checked)


def run_asset_audit(
    release_dir: Path,
    rel_idx: dict[str, list[tuple[str, str, int, str]]],
    jp_pack: Path,
    v021_dir: Path,
    jp_mst: Path,
    cpk_bytes_map: dict[str, bytes],
    extra_out_dir: Path,
) -> tuple[dict, list[str]]:
    """Audit all external binary/mission asset references across 126 CPKs.

    Returns (audit_report_dict, extra_bgm_resource_ids_to_add).
    """
    # 1. Index JP pack (top-level + common/effect/town CPKs)
    jp_top = {p.name.lower(): p.name for p in jp_pack.iterdir() if p.is_file()}
    jp_inner: dict[str, list[str]] = collections.defaultdict(list)
    for p in sorted(jp_pack.glob("*.cpk")):
        low = p.name.lower()
        if any(k in low for k in ("mapeffect", "map_common", "effectresource", "town1", "common.cpk", "battleeffect")):
            if p.stat().st_size > 150_000_000:
                continue
            try:
                pkg = cpk.Cpk.load_bytes(p.read_bytes(), encoding="cp932")
                for fi in pkg.file_infos():
                    jp_inner[fi.filename.lower()].append(p.name)
            except Exception:
                pass

    # 2. Index v0.2.1 pack (jpkr-gl-events-r1.zip)
    v021_top: dict[str, str] = {}
    v021_inner: dict[str, list[str]] = collections.defaultdict(list)
    v021_zip = v021_dir / "jpkr-gl-events-r1.zip"
    if v021_zip.is_file():
        with zipfile.ZipFile(v021_zip, "r") as zf:
            for info in zf.infolist():
                if info.is_dir():
                    continue
                bn = Path(info.filename).name
                v021_top[bn.lower()] = info.filename
                if bn.lower().endswith(".cpk") and info.file_size < 50_000_000:
                    try:
                        pkg = cpk.Cpk.load_bytes(zf.read(info.filename), encoding="utf-8")
                        for fi in pkg.file_infos():
                            v021_inner[fi.filename.lower()].append(bn)
                    except Exception:
                        pass

    # 3. Index key GL common CPKs where missing PNGs/textures live
    gl_common_inner: dict[str, list[tuple[str, str]]] = collections.defaultdict(list)
    gl_special_cpks = [
        ("exvius-data-010.zip", "native/en/sd/town/Ver97_town1.cpk"),
        ("exvius-data-006.zip", "native/common_lang/sd/mapEffect/Ver10_mapEffect_sg_common.cpk"),
    ]
    gl_special_cache: dict[tuple[str, str], cpk.Cpk] = {}
    for zname, member in gl_special_cpks:
        zpath = release_dir / zname
        if not zpath.is_file():
            continue
        with zipfile.ZipFile(zpath, "r") as zf:
            if member in zf.namelist():
                pkg = cpk.Cpk.load_bytes(zf.read(member), encoding="utf-8")
                gl_special_cache[(zname, member)] = pkg
                for fi in pkg.file_infos():
                    gl_common_inner[fi.filename.lower()].append((zname, member))

    # 4. Scan map.bin and *_event.bin across all 126 CPKs
    map_own: dict[int, set[str]] = {}
    for _lbl, _raw, _title, base, _cnt in EVENT_SPEC:
        pkg = cpk.Cpk.load_bytes(cpk_bytes_map[f"{base}.cpk"], encoding="utf-8")
        map_own[base] = {fi.filename.lower() for fi in pkg.file_infos()}

    ext_refs: dict[str, set[str]] = collections.defaultdict(set)
    orig_case: dict[str, str] = {}
    for _lbl, _raw, base, cname in expected_cpk_list():
        pkg = cpk.Cpk.load_bytes(cpk_bytes_map[cname], encoding="utf-8")
        own = {fi.filename.lower() for fi in pkg.file_infos()}
        stem = cname[:-4]
        for fi in pkg.file_infos():
            if fi.filename in ("map.bin", f"{stem}_event.bin"):
                for asset in extract_bin_assets(pkg.file_bytes(fi.toc_index)):
                    al = asset.lower()
                    if al in own or al in map_own[base]:
                        continue
                    ext_refs[al].add(cname)
                    orig_case.setdefault(al, asset)

    # 5. Classify all external bin references
    bin_entries: list[dict] = []
    missing_eventname_pngs: list[str] = []
    for al in sorted(ext_refs):
        name = orig_case[al]
        ext = Path(name).suffix.lower()
        in_jp_top = al in jp_top
        jp_containers = sorted(set(jp_inner.get(al, [])))
        in_jp = in_jp_top or bool(jp_containers)
        in_v021 = (al in v021_top) or (al in v021_inner)
        gl_top_hits = rel_idx.get(al, [])
        gl_inner_hits = gl_common_inner.get(al, [])
        in_gl = bool(gl_top_hits or gl_inner_hits)

        status = "ok_jp" if in_jp else ("ok_v021" if in_v021 else ("gl_only" if in_gl else "missing_everywhere"))
        if status == "gl_only" and ext == ".png":
            missing_eventname_pngs.append(name)

        bin_entries.append({
            "asset": name,
            "type": ext.lstrip("."),
            "in_jp_pack": in_jp,
            "jp_source": ([jp_top[al]] if in_jp_top else []) + jp_containers,
            "in_v021_pack": in_v021,
            "v021_source": ([v021_top[al]] if al in v021_top else []) + sorted(set(v021_inner.get(al, []))),
            "in_gl_release": in_gl,
            "gl_source": [f"{z}:{m}" for z, m, _, _ in gl_top_hits[:2]] + [f"{z}:{m}" for z, m in gl_inner_hits[:2]],
            "referenced_by": sorted(ext_refs[al]),
            "ref_count": len(ext_refs[al]),
            "status": status,
        })

    # 6. Transitive texture audit for GL-exclusive BMB textures inside mapEffect_sg_common.cpk
    sg_key = ("exvius-data-006.zip", "native/common_lang/sd/mapEffect/Ver10_mapEffect_sg_common.cpk")
    transitive_gl_only_textures: list[dict] = []
    if sg_key in gl_special_cache:
        sg_pkg = gl_special_cache[sg_key]
        # Map referenced BMBs that also exist in mapEffect_sg_common.cpk to their PNG texture dependencies
        referenced_sg_bmbs = [
            fi for fi in sg_pkg.file_infos()
            if fi.filename.lower().endswith(".bmb") and fi.filename.lower() in ext_refs
        ]
        # BMB binaries store PNG texture stems without the .png extension (e.g. '20tex_heart_retro', 'txt_Rawr1')
        sg_png_stems = {
            fi.filename[:-4].lower(): fi.filename.lower()
            for fi in sg_pkg.file_infos()
            if fi.filename.lower().endswith(".png")
        }
        bmb_tex_refs: dict[str, set[str]] = collections.defaultdict(set)
        for fi in referenced_sg_bmbs:
            bdata = sg_pkg.file_bytes(fi.toc_index)
            for m in re.finditer(rb"[A-Za-z0-9_!.-]{4,}", bdata):
                tok = m.group(0).decode("ascii").lower()
                if tok.endswith(".png"):
                    tok = tok[:-4]
                if tok in sg_png_stems:
                    bmb_tex_refs[sg_png_stems[tok]].add(fi.filename)
        for fi in sg_pkg.file_infos():
            fl = fi.filename.lower()
            if fl.endswith(".png") and fl not in jp_inner and fl not in jp_top:
                if fl in bmb_tex_refs or fl == "globaleventname_1005.png":
                    transitive_gl_only_textures.append({
                        "asset": fi.filename,
                        "in_jp_pack": False,
                        "in_v021_pack": fl in v021_inner or fl in v021_top,
                        "in_gl_release": True,
                        "gl_source": f"{sg_key[0]}:{sg_key[1]}",
                        "used_by_bmbs": sorted(bmb_tex_refs.get(fl, [])),
                        "status": "gl_only_transitive_texture",
                    })

    # 7. Audit mission-level F_MISSION_MST.q4f9IdMs resources across all 9 areas
    gl_rm = {
        r["Nnb20keZ"]: r
        for r in (
            json.loads(line)
            for line in (jp_mst / "F_RESOURCE_MAP_MST.ndjson.global").read_text(encoding="utf-8").splitlines()
            if line.strip()
        )
    }
    v021_rm = {
        r["Nnb20keZ"]: r
        for r in (
            json.loads(line)
            for line in (v021_dir / "static" / "mst_decoded" / "F_RESOURCE_MAP_MST.ndjson").read_text(encoding="utf-8").splitlines()
            if line.strip()
        )
    }
    rel = Release(release_dir)
    try:
        gl_missions = rel.table("F_MISSION_MST")
    finally:
        rel.close()

    raw_areas = {raw for _lbl, raw, _t, _b, _c in EVENT_SPEC}
    mission_rids_by_rid: dict[str, set[str]] = collections.defaultdict(set)
    for row in gl_missions:
        aid = str(row.get("uv60hgDW", ""))
        if aid in raw_areas:
            for rid in str(row.get("q4f9IdMs", "")).split(","):
                rid = rid.strip()
                if rid:
                    mission_rids_by_rid[rid].add(aid)

    mission_non_cpk_audit: list[dict] = []
    extra_bgm_rids: list[str] = []
    copied_extras: list[dict] = []
    extra_out_dir.mkdir(parents=True, exist_ok=True)

    for rid in sorted(mission_rids_by_rid, key=int):
        rm_row = gl_rm.get(rid)
        if rm_row is None:
            continue
        fname = rm_row["pJ56sAEo"]
        if fname.lower().startswith("90001") and fname.lower().endswith(".cpk"):
            continue
        fl = fname.lower()
        in_jp = fl in jp_top
        in_v021 = fl in v021_top
        in_v021_rm = rid in v021_rm
        in_gl = fl in rel_idx
        status = "ok_jp" if (in_jp and in_v021_rm) else ("ok_v021" if (in_v021 and in_v021_rm) else "gl_only")
        mission_non_cpk_audit.append({
            "resource_id": rid,
            "kind": rm_row["dX0SkK3j"],
            "asset": fname,
            "areas": sorted(mission_rids_by_rid[rid], key=int),
            "in_jp_pack": in_jp,
            "in_v021_pack": in_v021,
            "in_v021_resource_map": in_v021_rm,
            "in_gl_release": in_gl,
            "status": status,
        })
        if status == "gl_only" and in_gl:
            raw_bytes, chosen = read_release_asset(release_dir, rel_idx, fname)
            dest = extra_out_dir / fname
            dest.write_bytes(raw_bytes)
            extra_bgm_rids.append(rid)
            copied_extras.append({
                "file": str(dest.relative_to(ROOT)).replace("\\", "/"),
                "source": f"{chosen[0]}:{chosen[1]}",
                "size_bytes": len(raw_bytes),
                "reason": f"Mission BGM rid={rid} required by area {sorted(mission_rids_by_rid[rid])}, absent from JP & v0.2.1",
            })

    # 8. Copy GL-only mapEffect_sg_common.cpk & extract the 10 GL-only eventname PNGs into gl_extra/
    if transitive_gl_only_textures:
        raw_bytes, chosen = read_release_asset(release_dir, rel_idx, "mapEffect_sg_common.cpk")
        dest = extra_out_dir / "mapEffect_sg_common.cpk"
        dest.write_bytes(raw_bytes)
        copied_extras.append({
            "file": str(dest.relative_to(ROOT)).replace("\\", "/"),
            "source": f"{chosen[0]}:{chosen[1]}",
            "size_bytes": len(raw_bytes),
            "reason": "GL-only map effect textures (20tex_heart_retro.png, txt_Rawr1..5.png, globaleventname_1005.png) absent from JP effectResource/mapEffect CPKs",
        })

    if missing_eventname_pngs:
        town1_key = ("exvius-data-010.zip", "native/en/sd/town/Ver97_town1.cpk")
        if town1_key in gl_special_cache:
            t1_pkg = gl_special_cache[town1_key]
            t1_by_low = {fi.filename.lower(): fi for fi in t1_pkg.file_infos()}
            png_dir = extra_out_dir / "eventname_pngs"
            png_dir.mkdir(parents=True, exist_ok=True)
            for pname in sorted(missing_eventname_pngs):
                fi = t1_by_low.get(pname.lower())
                if fi is not None:
                    data = t1_pkg.file_bytes(fi.toc_index)
                    dest = png_dir / fi.filename
                    dest.write_bytes(data)
                    copied_extras.append({
                        "file": str(dest.relative_to(ROOT)).replace("\\", "/"),
                        "source": f"{town1_key[0]}:{town1_key[1]}::{fi.filename}",
                        "size_bytes": len(data),
                        "reason": "GL-only story title banner PNG referenced by *_event.bin, absent from JP town1.cpk",
                    })

    summary_counts = {
        "total_external_bin_refs": len(bin_entries),
        "by_type": dict(collections.Counter(e["type"] for e in bin_entries)),
        "by_status": dict(collections.Counter(e["status"] for e in bin_entries)),
        "transitive_gl_only_textures": len(transitive_gl_only_textures),
        "mission_non_cpk_refs": len(mission_non_cpk_audit),
        "mission_gl_only_bgms": len(extra_bgm_rids),
        "copied_extra_files": len(copied_extras),
    }

    report = {
        "summary": summary_counts,
        "copied_gl_extras": copied_extras,
        "gl_only_bin_refs": [e for e in bin_entries if e["status"] != "ok_jp"],
        "transitive_gl_only_textures": transitive_gl_only_textures,
        "mission_non_cpk_resources": mission_non_cpk_audit,
        "all_external_bin_refs": bin_entries,
    }
    return report, extra_bgm_rids


def build_resource_map_add(
    jp_mst: Path,
    v021_dir: Path,
    cpk_names: list[str],
    extra_rids: list[str],
    out_path: Path,
) -> dict[str, int]:
    """Write exact F_RESOURCE_MAP_MST rows from F_RESOURCE_MAP_MST.ndjson.global."""
    global_lines = [
        line for line in (jp_mst / "F_RESOURCE_MAP_MST.ndjson.global").read_text(encoding="utf-8").splitlines()
        if line.strip()
    ]
    jp_ids = {
        json.loads(line)["Nnb20keZ"]
        for line in (jp_mst / "F_RESOURCE_MAP_MST.ndjson").read_text(encoding="utf-8").splitlines()
        if line.strip()
    }
    v021_ids = {
        json.loads(line)["Nnb20keZ"]
        for line in (v021_dir / "static" / "mst_decoded" / "F_RESOURCE_MAP_MST.ndjson").read_text(encoding="utf-8").splitlines()
        if line.strip()
    }

    cpk_set = set(cpk_names)
    extra_rid_set = set(extra_rids)
    selected: dict[str, str] = {}
    found_cpks: set[str] = set()

    for line in global_lines:
        row = json.loads(line)
        rid = str(row["Nnb20keZ"])
        fname = str(row.get("pJ56sAEo", ""))
        if fname in cpk_set:
            if fname in found_cpks:
                raise AssertionError(f"Duplicate F_RESOURCE_MAP_MST row for {fname}")
            found_cpks.add(fname)
            selected[rid] = line
        elif rid in extra_rid_set:
            selected[rid] = line

    missing_cpks = sorted(cpk_set - found_cpks)
    if missing_cpks:
        raise AssertionError(f"Missing F_RESOURCE_MAP_MST.ndjson.global rows for: {missing_cpks}")
    missing_extra = sorted(extra_rid_set - set(selected))
    if missing_extra:
        raise AssertionError(f"Missing F_RESOURCE_MAP_MST.ndjson.global rows for extra rids: {missing_extra}")

    # Assert zero collisions with JP and v0.2.1 F_RESOURCE_MAP_MST
    jp_col = sorted(set(selected) & jp_ids)
    v021_col = sorted(set(selected) & v021_ids)
    if jp_col or v021_col:
        raise AssertionError(f"F_RESOURCE_MAP_MST PK collision: jp={jp_col[:5]} v021={v021_col[:5]}")

    ordered_ids = sorted(selected, key=int)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text("".join(selected[rid] + "\n" for rid in ordered_ids), encoding="utf-8")

    return {
        "total_rows": len(ordered_ids),
        "cpk_rows": len(found_cpks),
        "extra_bgm_rows": len(extra_rid_set),
        "jp_collisions": 0,
        "v021_collisions": 0,
    }


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--release", type=Path, default=DEFAULT_RELEASE)
    ap.add_argument("--jp-pack", type=Path, default=DEFAULT_JP_PACK)
    ap.add_argument("--jp-mst", type=Path, default=DEFAULT_JP_MST)
    ap.add_argument("--v021-dir", type=Path, default=DEFAULT_V021_DIR)
    ap.add_argument("--ko-json", type=Path, default=DEFAULT_KO_JSON)
    ap.add_argument("--out", type=Path, default=DEFAULT_OUT_DIR)
    args = ap.parse_args()

    sys.stdout.reconfigure(encoding="utf-8")
    ko_data = json.loads(args.ko_json.read_text(encoding="utf-8"))
    targets = expected_cpk_list()

    print(f"[1/5] Indexing GL release zips: {args.release}")
    rel_idx = build_release_index(args.release)

    gl_cpk_dir = args.out / "gl_cpk"
    gl_cpk_dir.mkdir(parents=True, exist_ok=True)
    gl_extra_dir = args.out / "gl_extra"
    if gl_extra_dir.exists():
        shutil.rmtree(gl_extra_dir)

    print(f"[2/5] Extracting & localizing all {len(targets)} GL story CPKs...")
    orig_bytes_map: dict[str, bytes] = {}
    expected_txt_map: dict[str, dict[str, bytes]] = {}
    per_event_stats: dict[str, collections.Counter] = collections.defaultdict(collections.Counter)
    total_stats: collections.Counter = collections.Counter()
    toc_sorted_cpks: list[str] = []

    for lbl, _raw, _base, cname in targets:
        orig_bytes, _chosen = read_release_asset(args.release, rel_idx, cname)
        orig_bytes_map[cname] = orig_bytes
        ev_stats: collections.Counter = collections.Counter()
        new_bytes, exp_txts = localize_one_cpk(cname, orig_bytes, ko_data, ev_stats)
        out_path = gl_cpk_dir / cname
        out_path.write_bytes(new_bytes)
        sort_res = JSP.fix_cpk_toc_sort(out_path)
        if sort_res == "sorted":
            toc_sorted_cpks.append(cname)
        expected_txt_map[cname] = exp_txts
        per_event_stats[lbl].update(ev_stats)
        per_event_stats[lbl]["cpks"] += 1
        total_stats.update(ev_stats)

    print(f"[3/5] Running 100% roundtrip verification across {len(targets)} CPKs...")
    verify_totals: collections.Counter = collections.Counter()
    for _lbl, _raw, _base, cname in targets:
        res = verify_patched_cpk(cname, orig_bytes_map[cname], gl_cpk_dir / cname, expected_txt_map[cname], ko_data)
        verify_totals.update(res)
    print(
        f"  ROUNDTRIP OK: cpks={len(targets)}, txt_files={verify_totals['txt_files_verified']}, "
        f"rows={verify_totals['rows_verified']}, binary_files_identical={verify_totals['binary_files_identical']}, "
        f"toc_resorted={len(toc_sorted_cpks)}"
    )

    print("[4/5] Auditing external bin/BGM/texture assets against JP pack, v0.2.1 pack & GL release...")
    audit_report, extra_bgm_rids = run_asset_audit(
        args.release, rel_idx, args.jp_pack, args.v021_dir, args.jp_mst, orig_bytes_map, gl_extra_dir
    )
    audit_path = args.out / "gl_extra_assets_audit.json"
    audit_path.write_text(json.dumps(audit_report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(f"  AUDIT WRITTEN: {audit_path} -> {audit_report['summary']}")

    print("[5/5] Writing gl_resource_map_add.ndjson from F_RESOURCE_MAP_MST.ndjson.global...")
    rm_path = args.out / "gl_resource_map_add.ndjson"
    rm_stats = build_resource_map_add(
        args.jp_mst, args.v021_dir, [c for _, _, _, c in targets], extra_bgm_rids, rm_path
    )
    print(f"  RESOURCE MAP WRITTEN: {rm_path} -> {rm_stats}")

    print("\n=== PER-EVENT LOCALIZATION STATS ===")
    for lbl, _raw, title, _base, _cnt in EVENT_SPEC:
        s = per_event_stats[lbl]
        print(
            f"  {lbl:10s} ({title:30s}): cpks={s['cpks']:2d} | "
            f"text(off={s['event_text_official_ko']}, tr={s['event_text_translated']}, punct={s['event_text_punct_empty']}) | "
            f"teller(off={s['event_teller_official_ko']}, tr={s['event_teller_translated']}, punct={s['event_teller_punct_empty']}) | "
            f"map_text(off={s['map_text_official_ko']}, tr={s['map_text_translated']}, empty={s['map_text_empty']}) | "
            f"map_teller(off={s['map_teller_official_ko']}, ov={s['map_teller_override']}, punct={s['map_teller_punct_empty']})"
        )
    print(f"\nTOTALS: {dict(sorted(total_stats.items()))}")
    print("ALL CHECKS PASSED.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
