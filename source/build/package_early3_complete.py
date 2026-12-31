#!/usr/bin/env python3
"""Final cumulative packaging & global 18-episode audit for Early Exploration Areas 711, 717, 719.

Chains directly onto Episode #15 (`build/out/story_reconstruct/755/deploy_bundle/`, 319 missions)
and packages Episodes #16 (Area 711), #17 (Area 717), and #18 (Area 719):
  - Area 711 (기억의 회랑): 1 custom map (29711900.cpk) + stock 711010100.cpk + 5 scenes (397110101..501)
  - Area 717 (제국의 그늘): 5 custom maps (29717100..500.cpk) + 5 scenes (397170101..501)
  - Area 719 (빛과 그림자의 제국): 5 custom maps (29719100..500.cpk) + 5 scenes (397190101..501)

Cumulative 18-episode totals:
  - 18 lost story episodes (796/866, 775, 878, 750, 770, 801, 765, 812, 823, 806, 780, 828, 791, 817, 755, 711, 717, 719)
  - 328 restored scenes + 26 custom maps = 354 CPKs
  - 334 restored missions in jp_rm_restored_manual.txt (319 prior + 15 new)

Outputs:
  - Final cumulative bundle: build/out/story_reconstruct/719/deploy_bundle/ (all 26 new CPKs + masters + manual + jp_compat.py + manifest)
  - Per-area Gate-1 bundles: build/out/story_reconstruct/711/deploy_bundle/ (6 CPKs) and 717/deploy_bundle/ (10 CPKs)

Usage:
  $env:PYTHONIOENCODING="utf-8"; python -I -X utf8 build/package_early3_complete.py --no-device
"""
from __future__ import annotations

import argparse
import hashlib
import io
import json
import re
import shutil
import sys
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
MAIN_ROOT = Path(r"C:\Users\USER\Documents\Projects\exvius-offline-ko")
JP_PACK = Path(r"D:\Downloads\ffbejpdata\ffbejpdata")

for _p in (
    ROOT / "tools",
    ROOT / "tools" / "vendor",
    MAIN_ROOT / "tools" / "vendor",
    ROOT / "build",
    ROOT / "build" / "engine_overlay",
):
    if _p.is_dir() and str(_p) not in sys.path:
        sys.path.insert(0, str(_p))

from cricodecs import cpk  # noqa: E402
import event_bin_compiler as ebc  # noqa: E402
import make_en_story_fill as F  # noqa: E402
import qa_story_gate1 as g1  # noqa: E402

RECONSTRUCT_ROOT = ROOT / "build" / "out" / "story_reconstruct"
BUNDLE_755_DIR = RECONSTRUCT_ROOT / "755" / "deploy_bundle"
CATALOG_PATH = RECONSTRUCT_ROOT / "master_17_episodes_catalog.json"

MISSION_TABLE = "F_MISSION_MST"
MISSION_ID_KEY = "qo3PECw6"
MISSION_AREA_KEY = "uv60hgDW"
MISSION_WAVES_KEY = "8xi6Xvyk"
MISSION_RES_KEY = "q4f9IdMs"

DEVICE_FILES_DIR = "/data/data/com.exvius.offline.jpkr/files"
DEVICE_EXVIUS_DIR = f"{DEVICE_FILES_DIR}/exvius"
DEVICE_MST_DIR = f"{DEVICE_EXVIUS_DIR}/data/static/mst_decoded"
DEVICE_JP_COMPAT_PATH = f"{DEVICE_FILES_DIR}/chaquopy/AssetFinder/app/jp_compat.py"

GLOBAL_VFX_CPKS = ("battleEffect1.cpk", "mapEffect1.cpk")

# Prior 15 episodes (15 custom maps + 313 scene CPKs = 328 CPKs; 319 missions)
PRIOR_EPISODES: tuple[tuple[str, str, str, str, int, int], ...] = (
    ("796/866", "297961", "29796100.cpk", "39796", 22, 40),
    ("775", "297751", "29775100.cpk", "39775", 21, 19),
    ("878", "298781", "29878100.cpk", "39878", 17, 17),
    ("750", "297501", "29750100.cpk", "39750", 22, 22),
    ("770", "297701", "29770100.cpk", "39770", 25, 21),
    ("801", "298101", "29810100.cpk", "39810", 20, 19),
    ("765", "297651", "29765100.cpk", "39765", 20, 18),
    ("812", "298121", "29812100.cpk", "39812", 22, 22),
    ("823", "298231", "29823100.cpk", "39823", 19, 19),
    ("806", "298201", "29820100.cpk", "39806", 20, 20),
    ("780", "297801", "29780100.cpk", "39780", 22, 20),
    ("828", "298281", "29828100.cpk", "39828", 18, 18),
    ("791", "297911", "29791100.cpk", "39791", 22, 22),
    ("817", "298171", "29817100.cpk", "39817", 19, 19),
    ("755", "297551", "29755100.cpk", "39755", 24, 23),
)

# New 3 Early Exploration episodes (11 custom maps + 15 scenes = 26 CPKs; 15 missions)
NEW_CUSTOM_MAPS: dict[str, tuple[str, Path]] = {
    "297119": ("29711900.cpk", RECONSTRUCT_ROOT / "711" / "29711900.cpk"),
    "297171": ("29717100.cpk", RECONSTRUCT_ROOT / "717" / "29717100.cpk"),
    "297172": ("29717200.cpk", RECONSTRUCT_ROOT / "717" / "29717200.cpk"),
    "297173": ("29717300.cpk", RECONSTRUCT_ROOT / "717" / "29717300.cpk"),
    "297174": ("29717400.cpk", RECONSTRUCT_ROOT / "717" / "29717400.cpk"),
    "297175": ("29717500.cpk", RECONSTRUCT_ROOT / "717" / "29717500.cpk"),
    "297191": ("29719100.cpk", RECONSTRUCT_ROOT / "719" / "29719100.cpk"),
    "297192": ("29719200.cpk", RECONSTRUCT_ROOT / "719" / "29719200.cpk"),
    "297193": ("29719300.cpk", RECONSTRUCT_ROOT / "719" / "29719300.cpk"),
    "297194": ("29719400.cpk", RECONSTRUCT_ROOT / "719" / "29719400.cpk"),
    "297195": ("29719500.cpk", RECONSTRUCT_ROOT / "719" / "29719500.cpk"),
}

STOCK_MAP_CPKS: dict[str, Path] = {
    "297111": JP_PACK / "711010100.cpk",
}

# (mission_id, area_id, scene_id, map_id, scene_path)
EARLY3_SCENES: tuple[tuple[str, str, str, str, Path], ...] = (
    ("7110101", "711", "397110101", "297119", RECONSTRUCT_ROOT / "711" / "cpks" / "397110101.cpk"),
    ("7110102", "711", "397110201", "297111", RECONSTRUCT_ROOT / "711" / "cpks" / "397110201.cpk"),
    ("7110103", "711", "397110301", "297111", RECONSTRUCT_ROOT / "711" / "cpks" / "397110301.cpk"),
    ("7110104", "711", "397110401", "297111", RECONSTRUCT_ROOT / "711" / "cpks" / "397110401.cpk"),
    ("7110105", "711", "397110501", "297111", RECONSTRUCT_ROOT / "711" / "cpks" / "397110501.cpk"),
    ("7170101", "717", "397170101", "297171", RECONSTRUCT_ROOT / "717" / "cpks" / "397170101.cpk"),
    ("7170102", "717", "397170201", "297172", RECONSTRUCT_ROOT / "717" / "cpks" / "397170201.cpk"),
    ("7170103", "717", "397170301", "297173", RECONSTRUCT_ROOT / "717" / "cpks" / "397170301.cpk"),
    ("7170104", "717", "397170401", "297174", RECONSTRUCT_ROOT / "717" / "cpks" / "397170401.cpk"),
    ("7170105", "717", "397170501", "297175", RECONSTRUCT_ROOT / "717" / "cpks" / "397170501.cpk"),
    ("7190101", "719", "397190101", "297191", RECONSTRUCT_ROOT / "719" / "397190101.cpk"),
    ("7190102", "719", "397190201", "297192", RECONSTRUCT_ROOT / "719" / "397190201.cpk"),
    ("7190103", "719", "397190301", "297193", RECONSTRUCT_ROOT / "719" / "397190301.cpk"),
    ("7190104", "719", "397190401", "297194", RECONSTRUCT_ROOT / "719" / "397190401.cpk"),
    ("7190105", "719", "397190501", "297195", RECONSTRUCT_ROOT / "719" / "397190501.cpk"),
)

REQUIRED_ENGINE_SCENE_MAP_OVERRIDES: dict[str, str] = {
    "397110101.cpk": "29711900.cpk",
}

EXPECTED_PRIOR_MANUAL_COUNT = 319
EXPECTED_NEW_MANUAL_COUNT = 15
EXPECTED_TOTAL_MANUAL_COUNT = 334
EXPECTED_EARLY3_TEXT_LINES = 111 + 123 + 180  # 414

_JP_CHAR_RE = re.compile(r"[\u3040-\u309f\u30a0-\u30ff\u4e00-\u9fff]")


def hashes_file(path: Path) -> tuple[str, str]:
    h_md5 = hashlib.md5()
    h_sha = hashlib.sha256()
    with path.open("rb") as fh:
        for chunk in iter(lambda: fh.read(1 << 20), b""):
            h_md5.update(chunk)
            h_sha.update(chunk)
    return h_md5.hexdigest(), h_sha.hexdigest()


def verify_cpk_cri_invariants(cpk_path: Path) -> dict[str, Any]:
    if not ebc.verify_cpk_toc_sorted(cpk_path):
        raise RuntimeError(f"CriWare Sorted=1 TOC check failed: {cpk_path}")
    obj = g1.cpk(cpk_path)
    if obj is None:
        raise RuntimeError(f"Failed to parse CPK with Gate1 reader: {cpk_path}")
    hdr = obj.header
    mode = hdr.get_int(0, "CpkMode")
    align = hdr.get_int(0, "Align")
    sorted_flag = hdr.get_int(0, "Sorted")
    if mode != 2 or align != 8 or sorted_flag != 1:
        raise RuntimeError(f"{cpk_path.name}: CpkMode={mode} Align={align} Sorted={sorted_flag}")
    toc_n = obj.toc.num_rows
    itoc_n = obj.itoc.num_rows if obj.itoc else -1
    tidxs = [obj.itoc.get_int(r, "TocIndex") for r in range(itoc_n)] if obj.itoc else []
    ids = [obj.itoc.get_int(r, "ID") for r in range(itoc_n)] if obj.itoc else []
    bijection = (
        itoc_n == toc_n
        and set(tidxs) == set(range(toc_n))
        and len(set(tidxs)) == toc_n
        and ids == sorted(ids)
        and len(set(ids)) == itoc_n
    )
    if not bijection:
        raise RuntimeError(f"{cpk_path.name}: TOC/ITOC bijection failed (toc={toc_n}, itoc={itoc_n})")

    crilayla_checked = 0
    raw_bytes = cpk_path.read_bytes()
    for e in obj.entries:
        if e.filename.lower().endswith((".ssbp", ".bmb")):
            crilayla_checked += 1
            if not raw_bytes[e.offset : e.offset + 8].startswith(b"CRILAYLA"):
                raise RuntimeError(f"{cpk_path.name}/{e.filename}: missing CRILAYLA header")

    return {
        "cpk_mode": mode,
        "align": align,
        "sorted": sorted_flag,
        "toc_rows": toc_n,
        "itoc_rows": itoc_n,
        "toc_itoc_bijection": True,
        "crilayla_assets_checked": crilayla_checked,
    }


def walk_event_commands(
    cmds: list[dict[str, Any]],
    bgms: set[str],
    bishamon: list[dict[str, Any]],
    ssbp: list[dict[str, Any]],
) -> None:
    for c in cmds:
        op = c.get("op")
        if op in ("bgm", "bgm_play", "play_bgm") and c.get("name"):
            bgms.add(str(c["name"]))
        elif op == "play_bishamon":
            bishamon.append({"group": str(c.get("group", "")), "name": str(c.get("name", ""))})
        elif op == "play_ssbp":
            ssbp.append({"ssbp_file": str(c.get("ssbp_file", "")), "anim": str(c.get("anim", ""))})
        for key in ("body", "then", "else", "cmds", "parallel"):
            sub = c.get(key)
            if isinstance(sub, list):
                walk_event_commands(sub, bgms, bishamon, ssbp)


def _load_ko_dialogue_corpus() -> dict[str, list[str]]:
    out: dict[str, list[str]] = {}
    base = ROOT / "translations" / "story-reconstruct"
    for area in ("711", "717", "719"):
        doc = json.loads((base / f"{area}_dialogues.json").read_text(encoding="utf-8"))
        scenes = doc.get("scenes") or []
        items = scenes.items() if isinstance(scenes, dict) else [(str(s["scene_id"]), s) for s in scenes]
        for sid, sdata in items:
            rows = sdata.get("dialogue") or sdata.get("dialogues") or []
            out[str(sid)] = [str(r.get("ko_text") or r.get("text_ko") or r.get("ko") or "") for r in rows]
    return out


def _normalize_event_text_body(raw_txt: str) -> str:
    body = re.sub(r"^<name[^>]*><br>", "", raw_txt)
    body = re.sub(r"<wait=\d+>$", "", body)
    return body.replace("<br>", "\n")


def _collect_prior_area_cpks() -> dict[str, list[Path]]:
    out: dict[str, list[Path]] = {}
    for label, _, _, _, _, _ in PRIOR_EPISODES:
        area = label.split("/", 1)[0]
        bdir = RECONSTRUCT_ROOT / area / "deploy_bundle"
        cpks = sorted((bdir / "cpks").glob("*.cpk")) if (bdir / "cpks").is_dir() else []
        if not cpks:
            cpks = sorted((RECONSTRUCT_ROOT / area).glob("*.cpk"))
        out[area] = cpks
    return out


def _check_cpk_object_zero_alpha_cells(cpk_path: Path) -> tuple[int, list[str]]:
    from PIL import Image

    obj = g1.cpk(cpk_path)
    if obj is None:
        return 0, [f"{cpk_path.name}: unparseable CPK"]
    ev_e = next((e for e in obj.entries if e.filename.endswith("_event.bin")), None)
    if ev_e is None:
        return 0, []
    doc = ebc.decompile_event_bin(g1.entry_content(obj, ev_e))
    extra = {int(x["id"]): str(x["name"]) for x in doc.get("extra_resources") or []}
    checked = 0
    bad: list[str] = []
    for m in doc.get("maps") or []:
        for ev in m.get("events") or []:
            if int(ev.get("event_type", -1)) != 0:
                continue
            for pg in ev.get("pages") or []:
                if int(pg.get("disp", 0)) < 1 or "image_id" not in pg:
                    continue
                checked += 1
                eid = int(pg["image_id"])
                name = extra.get(eid)
                fe = obj.entry(name) if name else None
                if fe is None:
                    bad.append(f"{cpk_path.name} ev{ev['event_id']}: missing {name}")
                    continue
                if int(pg.get("dir", 0)) != 0:
                    bad.append(f"{cpk_path.name} ev{ev['event_id']}: dir={pg.get('dir')} != 0")
                im = Image.open(io.BytesIO(g1.entry_content(obj, fe))).convert("RGBA")
                x, y = int(pg.get("image_x", 0)), int(pg.get("image_y", 0))
                w, h = int(ev.get("width") or 0), int(ev.get("height") or 0)
                if x < 0 or y < 0 or w <= 0 or h <= 0 or x + w > im.width or y + h > im.height:
                    bad.append(f"{cpk_path.name} ev{ev['event_id']}: rect ({x},{y},{w},{h}) out of bounds {im.size}")
                elif sum(im.crop((x, y, x + w, y + h)).getchannel("A").histogram()[1:]) == 0:
                    bad.append(f"{cpk_path.name} ev{ev['event_id']}: zero alpha in {name} ({x},{y},{w},{h})")
    return checked, bad


def audit_all_18_episodes(
    res_by_id: dict[str, dict[str, Any]],
    res_by_fn: dict[str, str],
) -> tuple[dict[str, dict[str, Any]], set[str], list[dict[str, Any]], list[dict[str, Any]], dict[str, Any]]:
    custom_cri: dict[str, dict[str, Any]] = {}
    map_submaps: dict[str, list[tuple[int, int, int]]] = {}

    for mid, (cpk_name, cpath) in NEW_CUSTOM_MAPS.items():
        if not cpath.is_file():
            raise FileNotFoundError(f"Missing custom map CPK {mid}: {cpath}")
        custom_cri[cpk_name] = verify_cpk_cri_invariants(cpath)
        map_submaps[mid] = list(ebc.load_submaps_from_map_cpk(cpath))

    for mid, cpath in STOCK_MAP_CPKS.items():
        if not cpath.is_file():
            raise FileNotFoundError(f"Missing stock map CPK {mid}: {cpath}")
        if not ebc.verify_cpk_toc_sorted(cpath):
            raise RuntimeError(f"CriWare Sorted=1 TOC check failed: {cpath}")
        map_submaps[mid] = list(ebc.load_submaps_from_map_cpk(cpath))

    ko_corpus = _load_ko_dialogue_corpus()
    total_ko_verified = 0
    scene_reports: dict[str, dict[str, Any]] = {}
    all_bgm_acbs: set[str] = set()
    all_bishamon: list[dict[str, Any]] = []
    all_ssbp: list[dict[str, Any]] = []

    for mission_id, area_id, stem, want_map, cpk_path in EARLY3_SCENES:
        if not cpk_path.is_file():
            raise FileNotFoundError(f"Missing scene CPK: {cpk_path}")
        cri_info = verify_cpk_cri_invariants(cpk_path)

        pack = cpk.Cpk.load_bytes(cpk_path.read_bytes(), encoding="utf-8")
        files = {e.filename: pack.file_bytes(e.toc_index) for e in pack.file_infos()}
        bin_name = f"{stem}_event.bin"
        text_name = f"{stem}_event_text.txt"
        teller_name = f"{stem}_event_teller.txt"
        for req in (bin_name, text_name, teller_name):
            if req not in files:
                raise RuntimeError(f"{cpk_path.name}: missing required file {req}")

        raw_bin = files[bin_name]
        doc = ebc.decompile_event_bin(raw_bin)
        if ebc.compile_event_bin(doc) != raw_bin:
            raise RuntimeError(f"{cpk_path.name}: decompile/compile roundtrip mismatch")

        submaps = [(m["map_id"], m["width"], m["height"]) for m in doc["maps"]]
        if submaps != map_submaps[want_map]:
            raise RuntimeError(f"{cpk_path.name}: submaps {submaps} != base map {want_map} {map_submaps[want_map]}")

        raw_bgms: set[str] = set()
        bish: list[dict[str, Any]] = []
        ssbp: list[dict[str, Any]] = []
        active_submaps: list[int] = []
        has_end_scene = False
        for m in doc["maps"]:
            if m["events"]:
                active_submaps.append(m["map_id"])
            for ev in m["events"]:
                for pg in ev["pages"]:
                    walk_event_commands(pg["script"], raw_bgms, bish, ssbp)
                    if any(c.get("op") == "end_scene" for c in pg["script"]):
                        has_end_scene = True
        if not has_end_scene:
            raise RuntimeError(f"{cpk_path.name}: no end_scene opcode found")

        bgm_ids: list[str] = []
        bgm_acbs: list[str] = []
        for raw_b in sorted(raw_bgms):
            if raw_b in res_by_id:
                bid = raw_b
                acb = str(res_by_id[bid].get(F.FILE_KEY) or "")
            elif raw_b in res_by_fn:
                bid = res_by_fn[raw_b]
                acb = raw_b
            else:
                raise RuntimeError(f"{cpk_path.name}: BGM {raw_b!r} not found in F_RESOURCE_MAP_MST")
            if not acb:
                raise RuntimeError(f"{cpk_path.name}: BGM ID {bid} has empty filename")
            bgm_ids.append(bid)
            bgm_acbs.append(acb)
            all_bgm_acbs.add(acb)

        text_lines = [ln for ln in files[text_name].decode("utf-8").splitlines() if ln]
        teller_lines = [ln for ln in files[teller_name].decode("utf-8").splitlines() if ln]
        jp_hits = 0
        for fname, lines in ((text_name, text_lines), (teller_name, teller_lines)):
            for ln in lines:
                if ln.count(",") != 1:
                    raise RuntimeError(f"{cpk_path.name}/{fname}: unsafe ASCII comma in {ln!r}")
                if _JP_CHAR_RE.search(ln):
                    jp_hits += 1
        if jp_hits > 0:
            raise RuntimeError(f"{cpk_path.name}: {jp_hits} line(s) contain leftover JP chars")

        expected_ko = ko_corpus.get(stem, [])
        if len(text_lines) != len(expected_ko):
            raise RuntimeError(f"{cpk_path.name}: text rows {len(text_lines)} != corpus {len(expected_ko)}")
        for idx_l, (ln, want_ko) in enumerate(zip(text_lines, expected_ko)):
            _, raw_txt = ln.split(",", 1)
            got_body = _normalize_event_text_body(raw_txt)
            want_body = want_ko.replace(",", "")
            if got_body != want_body:
                raise RuntimeError(f"{cpk_path.name} line {idx_l}: KO text mismatch {got_body!r} != {want_body!r}")
            total_ko_verified += 1

        trans_flags, trans_checked = g1._check_scene_transitions(doc)
        if trans_flags:
            raise RuntimeError(f"{cpk_path.name}: transition flags detected: {trans_flags}")

        for item in bish:
            all_bishamon.append({"scene_id": stem, **item})
        for item in ssbp:
            all_ssbp.append({"scene_id": stem, **item})

        md5_hex, sha_hex = hashes_file(cpk_path)
        map_cpk_name = NEW_CUSTOM_MAPS[want_map][0] if want_map in NEW_CUSTOM_MAPS else STOCK_MAP_CPKS[want_map].name
        scene_reports[stem] = {
            "area_id": area_id,
            "mission_id": mission_id,
            "cpk": cpk_path.name,
            "size": cpk_path.stat().st_size,
            "md5": md5_hex,
            "sha256": sha_hex,
            "cri": cri_info,
            "base_map_id": want_map,
            "base_map_cpk": map_cpk_name,
            "active_submaps": active_submaps,
            "total_submaps": len(submaps),
            "bgm_ids": sorted(set(bgm_ids)),
            "bgms": sorted(set(bgm_acbs)),
            "bishamon": bish,
            "ssbp": ssbp,
            "text_rows": len(text_lines),
            "teller_rows": len(teller_lines),
            "ko_verified_rows": len(text_lines),
            "jp_char_lines": jp_hits,
            "transition_ops_checked": trans_checked,
            "transition_flags": len(trans_flags),
            "inner_files": sorted(files),
        }

    if total_ko_verified != EXPECTED_EARLY3_TEXT_LINES:
        raise RuntimeError(f"Expected {EXPECTED_EARLY3_TEXT_LINES} KO lines, verified {total_ko_verified}")

    # Global VFX & BGM verification
    vfx_contents: dict[str, set[str]] = {}
    for pat, key in (("battleEffect*.cpk", "battleEffect"), ("mapEffect*.cpk", "mapEffect")):
        s: set[str] = set()
        for vp in sorted(JP_PACK.glob(pat)):
            pk = cpk.Cpk.load_bytes(vp.read_bytes(), encoding="cp932")
            s |= {e.filename.lower() for e in pk.file_infos()}
        vfx_contents[key] = s

    for item in all_bishamon:
        bmb = item["name"].lower()
        if bmb not in vfx_contents["battleEffect"]:
            raise RuntimeError(f"Bishamon asset {bmb} missing from battleEffect*.cpk")
    for item in all_ssbp:
        sfile = item["ssbp_file"].lower()
        if sfile not in vfx_contents["mapEffect"]:
            raise RuntimeError(f"SSBP asset {sfile} missing from mapEffect*.cpk")
    for bgm_fn in sorted(all_bgm_acbs):
        if not (JP_PACK / bgm_fn).is_file():
            raise RuntimeError(f"BGM file {bgm_fn} missing from {JP_PACK}")

    # Global 18-episode CCTextureCache collision + zero-alpha cell audit across ALL 354 CPKs
    seen_early3: dict[str, dict[str, list[str]]] = {}
    all_18_episodes: dict[str, dict[str, list[str]]] = {}
    png_count_early3 = 0
    zero_alpha_checked_18ep = 0
    zero_alpha_violations_18ep: list[str] = []

    new_cpk_entries = [
        (area_hint, p)
        for area_hint, p in (
            [(mid[2:5], p) for mid, (_cn, p) in NEW_CUSTOM_MAPS.items()]
            + [(area_id, p) for _, area_id, _, _, p in EARLY3_SCENES]
        )
    ]
    for area_hint, p in new_cpk_entries:
        obj = g1.cpk(p)
        assert obj is not None
        for e in obj.entries:
            low = e.filename.lower()
            if not low.endswith(".png"):
                continue
            png_count_early3 += 1
            h = hashlib.sha256(g1.entry_content(obj, e)).hexdigest()
            seen_early3.setdefault(low, {}).setdefault(h, []).append(p.name)
            all_18_episodes.setdefault(low, {}).setdefault(h, []).append(f"{area_hint}/{p.name}")
        if p.stem.startswith("39"):
            cnt, bad = _check_cpk_object_zero_alpha_cells(p)
            zero_alpha_checked_18ep += cnt
            zero_alpha_violations_18ep.extend(bad)

    internal_collisions = {
        k: {h: sorted(set(v)) for h, v in hashes.items()}
        for k, hashes in seen_early3.items()
        if len(hashes) > 1
    }
    if internal_collisions:
        raise RuntimeError(f"Early3 CCTextureCache internal collision(s): {internal_collisions}")

    prior_map = _collect_prior_area_cpks()
    prior_png_names: dict[str, list[str]] = {}
    for area_k, plist in prior_map.items():
        for p in plist:
            obj = g1.cpk(p)
            if obj is None:
                continue
            for e in obj.entries:
                low = e.filename.lower()
                if not low.endswith(".png"):
                    continue
                h = hashlib.sha256(g1.entry_content(obj, e)).hexdigest()
                prior_png_names.setdefault(low, []).append(p.name)
                all_18_episodes.setdefault(low, {}).setdefault(h, []).append(f"{area_k}/{p.name}")
            if p.stem.startswith("39"):
                cnt, bad = _check_cpk_object_zero_alpha_cells(p)
                zero_alpha_checked_18ep += cnt
                zero_alpha_violations_18ep.extend(bad)

    cross_name_overlaps = sorted(set(seen_early3) & set(prior_png_names))
    hash_distinct_18ep_collisions = {
        k: {h: sorted(set(v)) for h, v in hashes.items()}
        for k, hashes in all_18_episodes.items()
        if len(hashes) > 1
    }
    if cross_name_overlaps:
        raise RuntimeError(f"Filename collision between Early3 and prior 15 episodes: {cross_name_overlaps}")
    if hash_distinct_18ep_collisions:
        raise RuntimeError(f"18-episode CCTextureCache hash collision(s): {hash_distinct_18ep_collisions}")
    if zero_alpha_violations_18ep:
        raise RuntimeError(f"18-episode zero-alpha object cell violation(s): {zero_alpha_violations_18ep[:10]}")

    prior_cpk_total = sum(len(v) for v in prior_map.values())
    total_cpks_18ep = prior_cpk_total + len(new_cpk_entries)
    if total_cpks_18ep != 354:
        raise RuntimeError(f"Expected 354 total CPKs across 18 episodes, got {total_cpks_18ep}")

    tex_audit = {
        "pngs_scanned_early3": png_count_early3,
        "unique_png_keys_early3": len(seen_early3),
        "eighteen_episode_unique_png_keys": len(all_18_episodes),
        "eighteen_episode_total_cpks_scanned": total_cpks_18ep,
        "eighteen_episode_custom_maps": 26,
        "eighteen_episode_scene_cpks": 328,
        "global_collision_count": 0,
        "cross_area_filename_collisions": len(cross_name_overlaps),
        "prior_areas_cpks_scanned": {k: len(v) for k, v in prior_map.items()},
        "prior_areas_unique_png_keys": len(prior_png_names),
        "eighteen_episode_object_cells_checked": zero_alpha_checked_18ep,
        "eighteen_episode_zero_alpha_cells": len(zero_alpha_violations_18ep),
        "custom_maps_cri": custom_cri,
        "ko_lines_verified": total_ko_verified,
    }
    return scene_reports, all_bgm_acbs, all_bishamon, all_ssbp, tex_audit


def upsert_ndjson_rows(
    src_path: Path,
    out_path: Path,
    key_field: str,
    updates: dict[str, dict[str, str]],
    inserts: list[dict[str, str]] | None = None,
) -> dict[str, Any]:
    raw_lines = [ln for ln in src_path.read_text(encoding="utf-8").splitlines() if ln.strip()]
    out_lines: list[str] = []
    diffs: dict[str, dict[str, tuple[str, str]]] = {}
    seen_keys: set[str] = set()

    for line in raw_lines:
        rec = json.loads(line)
        key = str(rec.get(key_field, ""))
        seen_keys.add(key)
        if key in updates:
            row_diff: dict[str, tuple[str, str]] = {}
            for field, new_val in updates[key].items():
                old_val = str(rec.get(field, ""))
                rec[field] = new_val
                row_diff[field] = (old_val, new_val)
            diffs[key] = row_diff
            out_lines.append(json.dumps(rec, ensure_ascii=False, separators=(",", ":")))
        else:
            out_lines.append(line)

    inserted_keys: list[str] = []
    for row in inserts or []:
        key = str(row.get(key_field, ""))
        if key in seen_keys:
            # Update in-place if already present
            idx = next(i for i, ln in enumerate(out_lines) if str(json.loads(ln).get(key_field, "")) == key)
            rec = json.loads(out_lines[idx])
            rec.update(row)
            out_lines[idx] = json.dumps(rec, ensure_ascii=False, separators=(",", ":"))
        else:
            seen_keys.add(key)
            inserted_keys.append(key)
            out_lines.append(json.dumps(row, ensure_ascii=False, separators=(",", ":")))

    missing = sorted(set(updates) - set(diffs))
    if missing:
        raise RuntimeError(f"Keys not found in {src_path}: {missing}")

    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_bytes(("\n".join(out_lines) + "\n").encode("utf-8"))

    out_bytes = out_path.read_bytes()
    if b"\r" in out_bytes:
        raise RuntimeError(f"CRLF detected in {out_path}")
    verify_rows = [json.loads(ln) for ln in out_bytes.decode("utf-8").splitlines() if ln.strip()]
    if len(verify_rows) != len(raw_lines) + len(inserted_keys):
        raise RuntimeError(f"Row count mismatch in {out_path}")
    by_key = {str(r.get(key_field, "")): r for r in verify_rows}
    for k, fields in updates.items():
        for f, want in fields.items():
            if str(by_key[k].get(f, "")) != want:
                raise RuntimeError(f"Verify failed in {out_path} for {k}.{f}")
    for row in inserts or []:
        k = str(row[key_field])
        for f, want in row.items():
            if str(by_key[k].get(f, "")) != want:
                raise RuntimeError(f"Verify failed in {out_path} for inserted {k}.{f}")

    md5_hex, sha_hex = hashes_file(out_path)
    return {
        "base": str(src_path),
        "out": str(out_path),
        "rows": len(verify_rows),
        "size": len(out_bytes),
        "md5": md5_hex,
        "sha256": sha_hex,
        "updated_count": len(diffs),
        "inserted_count": len(inserted_keys),
        "diffs": diffs,
    }


def upsert_encrypted_dat_rows(
    src_dat: Path,
    out_dat: Path,
    table_name: str,
    key_field: str,
    updates: dict[str, dict[str, str]],
    inserts: list[dict[str, str]] | None = None,
) -> dict[str, Any]:
    _token, key = F.NC.masters()[table_name]
    k16 = F.key16(key)
    original = [ln for ln in src_dat.read_bytes().decode("ascii").splitlines() if ln.strip()]
    first = F.cbc_decrypt(k16, original[0])
    pad = first[-1]
    double_pad = 1 <= pad <= 16 and first[-pad:] == bytes([pad]) * pad

    out_lines: list[str] = []
    diffs: dict[str, dict[str, tuple[str, str]]] = {}
    seen_ids: dict[str, int] = {}
    for idx, line in enumerate(original):
        rec = F.json_record(F.cbc_decrypt(k16, line))
        rid = str(rec.get(key_field, ""))
        seen_ids[rid] = idx
        if rid in updates:
            row_diff: dict[str, tuple[str, str]] = {}
            for field, new_val in updates[rid].items():
                old_val = str(rec.get(field, ""))
                rec[field] = new_val
                row_diff[field] = (old_val, new_val)
            diffs[rid] = row_diff
            new_json = json.dumps(rec, ensure_ascii=False, separators=(",", ":")).encode("utf-8")
            out_lines.append(F.cbc_encrypt(k16, new_json, double_pad=double_pad))
        else:
            out_lines.append(line)

    inserted_ids: list[str] = []
    for row in inserts or []:
        rid = str(row[key_field])
        new_json = json.dumps(row, ensure_ascii=False, separators=(",", ":")).encode("utf-8")
        enc_line = F.cbc_encrypt(k16, new_json, double_pad=double_pad)
        if rid in seen_ids:
            out_lines[seen_ids[rid]] = enc_line
        else:
            seen_ids[rid] = len(out_lines)
            inserted_ids.append(rid)
            out_lines.append(enc_line)

    missing = sorted(set(updates) - set(diffs))
    if missing:
        raise RuntimeError(f"Keys not found in {src_dat}: {missing}")

    out_dat.parent.mkdir(parents=True, exist_ok=True)
    out_dat.write_bytes(("\n".join(out_lines) + "\n").encode("ascii"))

    out_bytes = out_dat.read_bytes()
    if b"\r" in out_bytes:
        raise RuntimeError(f"CRLF detected in {out_dat}")
    _mode, decoded = F.decode_master(out_bytes, key)
    if len(decoded) != len(original) + len(inserted_ids):
        raise RuntimeError(f"Row count mismatch in {out_dat}")
    by_id = {str(r.get(key_field, "")): r for r in decoded}
    for rid, fields in updates.items():
        for field, want in fields.items():
            if str(by_id[rid].get(field, "")) != want:
                raise RuntimeError(f"Verify failed in {out_dat} for {rid}.{field}")
    for row in inserts or []:
        rid = str(row[key_field])
        for field, want in row.items():
            if str(by_id[rid].get(field, "")) != want:
                raise RuntimeError(f"Verify failed in {out_dat} for inserted {rid}.{field}")

    md5_hex, sha_hex = hashes_file(out_dat)
    return {
        "base": str(src_dat),
        "out": str(out_dat),
        "rows": len(decoded),
        "double_pad": double_pad,
        "size": len(out_bytes),
        "md5": md5_hex,
        "sha256": sha_hex,
        "updated_count": len(diffs),
        "inserted_count": len(inserted_ids),
        "diffs": diffs,
    }


def read_manual_ids(path: Path) -> tuple[bool, list[str]]:
    if not path.is_file():
        return False, []
    has_all = False
    ids: list[str] = []
    seen: set[str] = set()
    for raw in path.read_text(encoding="utf-8-sig").splitlines():
        ln = raw.split("#", 1)[0].strip()
        if not ln:
            continue
        if ln.upper() == "ALL":
            has_all = True
        elif ln.isascii() and ln.isdigit():
            val = str(int(ln))
            if val not in seen:
                seen.add(val)
                ids.append(val)
    return has_all, ids


def verify_cumulative_18_episodes(
    res_ndjson: Path,
    res_dat: Path,
    mis_ndjson: Path,
    mis_dat: Path,
    manual_ids: list[str],
    early3_mids: list[str],
) -> dict[str, Any]:
    res_rows = [json.loads(ln) for ln in res_ndjson.read_text(encoding="utf-8").splitlines() if ln.strip()]
    res_by_id = {str(r[F.ID_KEY]): r for r in res_rows}
    if len(res_by_id) != len(res_rows):
        raise RuntimeError("Duplicate IDs in F_RESOURCE_MAP_MST.ndjson")

    for area_label, map_rid, map_cpk, prefix, want_cnt, _ in PRIOR_EPISODES:
        if res_by_id.get(map_rid, {}).get(F.FILE_KEY) != map_cpk:
            raise RuntimeError(f"Cumulative check failed ({area_label}): {map_rid} -> {map_cpk} missing!")
        scenes = sorted(
            k for k, r in res_by_id.items()
            if k.startswith(prefix) and r.get(F.FILE_KEY) == f"{k}.cpk"
        )
        if len(scenes) != want_cnt:
            raise RuntimeError(f"Expected {want_cnt} {prefix}xxxx entries for {area_label}, got {len(scenes)}")

    for map_rid, (map_cpk, _) in NEW_CUSTOM_MAPS.items():
        if res_by_id.get(map_rid, {}).get(F.FILE_KEY) != map_cpk:
            raise RuntimeError(f"New custom map {map_rid} -> {map_cpk} missing in F_RESOURCE_MAP_MST")
    for _, _, sid, _, _ in EARLY3_SCENES:
        if res_by_id.get(sid, {}).get(F.FILE_KEY) != f"{sid}.cpk":
            raise RuntimeError(f"New scene {sid} -> {sid}.cpk missing in F_RESOURCE_MAP_MST")

    _tok_r, key_r = F.NC.masters()[F.RESOURCE_TABLE]
    _, dec_r = F.decode_master(res_dat.read_bytes(), key_r)
    if dec_r != res_rows:
        raise RuntimeError("Ver766_B7LnP2TH.dat != F_RESOURCE_MAP_MST.ndjson")

    mis_rows = [json.loads(ln) for ln in mis_ndjson.read_text(encoding="utf-8").splitlines() if ln.strip()]
    mis_by_id = {str(r[MISSION_ID_KEY]): r for r in mis_rows}
    if len(mis_by_id) != len(mis_rows):
        raise RuntimeError("Duplicate IDs in F_MISSION_MST.ndjson")
    _tok_m, key_m = F.NC.masters()[MISSION_TABLE]
    _, dec_m = F.decode_master(mis_dat.read_bytes(), key_m)
    if dec_m != mis_rows:
        raise RuntimeError("Ver2029_24Eka6wL.dat != F_MISSION_MST.ndjson")

    for mid, want_prefix in (
        ("7960608", "504101"),
        ("7550101", "297551"),
        ("7110101", "297119"),
        ("7110102", "297111"),
        ("7110105", "297111"),
        ("7170101", "297171"),
        ("7170105", "297175"),
        ("7190101", "297191"),
        ("7190105", "297195"),
    ):
        q_str = str(mis_by_id[mid].get(MISSION_RES_KEY) or "")
        if want_prefix not in q_str.split(","):
            raise RuntimeError(f"Mission {mid} missing map {want_prefix}: {q_str}")

    if len(manual_ids) != len(set(manual_ids)):
        raise RuntimeError("Duplicate IDs in jp_rm_restored_manual.txt")
    if len(manual_ids) != EXPECTED_TOTAL_MANUAL_COUNT:
        raise RuntimeError(f"Expected {EXPECTED_TOTAL_MANUAL_COUNT} manual IDs, got {len(manual_ids)}")
    for mid in early3_mids:
        if mid not in manual_ids:
            raise RuntimeError(f"Missing Early3 mission {mid} in jp_rm_restored_manual.txt")
    missing_from_mis = [x for x in manual_ids if x not in mis_by_id]
    if missing_from_mis:
        raise RuntimeError(f"Manual IDs missing from F_MISSION_MST: {missing_from_mis}")

    return {
        "total_episodes": 18,
        "total_custom_maps": 26,
        "total_restored_scenes": 328,
        "total_cpks": 354,
        "prior_manual_mission_count": EXPECTED_PRIOR_MANUAL_COUNT,
        "added_early3_mission_count": len(early3_mids),
        "total_manual_mission_count": len(manual_ids),
        "duplicate_count": 0,
        "dat_ndjson_exact_parity": True,
    }


def _write_bundle(
    bundle_dir: Path,
    *,
    area_ids: list[int],
    cpk_sources: list[tuple[str, Path]],
    shared_artifacts: dict[str, Path],
    extra_manifest: dict[str, Any],
) -> None:
    cpks_dir = bundle_dir / "cpks"
    deps_dir = bundle_dir / "deps"
    cpks_dir.mkdir(parents=True, exist_ok=True)
    deps_dir.mkdir(parents=True, exist_ok=True)

    # Clear stale CPKs in cpks_dir so per-area Gate 1 has 0 extra CPKs
    want_names = {name for name, _ in cpk_sources}
    for old_p in cpks_dir.glob("*.cpk"):
        if old_p.name not in want_names:
            old_p.unlink()

    staged_cpks: list[dict[str, Any]] = []
    for cpk_name, src in cpk_sources:
        dst = cpks_dir / cpk_name
        shutil.copy2(src, dst)
        md5_hex, sha_hex = hashes_file(dst)
        staged_cpks.append({
            "name": cpk_name,
            "size": dst.stat().st_size,
            "md5": md5_hex,
            "sha256": sha_hex,
            "target_device_path": f"{DEVICE_FILES_DIR}/{cpk_name}",
        })

    synced_files = [{"local_rel_path": f"cpks/{c['name']}", "type": "cpk", **c} for c in staged_cpks]
    art_meta: dict[str, tuple[str, str]] = {
        "Ver766_B7LnP2TH.dat": ("master_dat", f"{DEVICE_FILES_DIR}/Ver766_B7LnP2TH.dat"),
        "F_RESOURCE_MAP_MST.ndjson": ("master_ndjson", f"{DEVICE_MST_DIR}/F_RESOURCE_MAP_MST.ndjson"),
        "Ver2029_24Eka6wL.dat": ("master_dat", f"{DEVICE_FILES_DIR}/Ver2029_24Eka6wL.dat"),
        "F_MISSION_MST.ndjson": ("master_ndjson", f"{DEVICE_MST_DIR}/F_MISSION_MST.ndjson"),
        "jp_rm_restored_manual.txt": ("manual_list", f"{DEVICE_EXVIUS_DIR}/jp_rm_restored_manual.txt"),
        "jp_compat.py": ("engine_overlay", DEVICE_JP_COMPAT_PATH),
    }
    for fname, src_p in shared_artifacts.items():
        dst_p = bundle_dir / fname
        if src_p.resolve() != dst_p.resolve():
            shutil.copy2(src_p, dst_p)
        md5_hex, sha_hex = hashes_file(dst_p)
        ftype, dev_path = art_meta[fname]
        synced_files.append({
            "local_rel_path": fname,
            "name": fname,
            "type": ftype,
            "size": dst_p.stat().st_size,
            "md5": md5_hex,
            "sha256": sha_hex,
            "target_device_path": dev_path,
        })

    manifest = {
        "area_ids": area_ids,
        "cumulative_areas_included": [
            796, 866, 775, 878, 750, 770, 801, 765, 812, 823, 806, 780, 828, 791, 817, 755, 711, 717, 719,
        ],
        "total_synced_files_count": len(synced_files),
        "synced_files": synced_files,
        "reconstructed_cpks_count": len(staged_cpks),
        "reconstructed_cpks": staged_cpks,
        **extra_manifest,
    }
    (bundle_dir / "deploy_manifest.json").write_bytes(
        (json.dumps(manifest, ensure_ascii=False, indent=2) + "\n").encode("utf-8")
    )


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--no-device", action="store_true", help="Offline bundle (skip ADB device audit)")
    args = ap.parse_args()

    # 1. Load cumulative base masters from Episode #15 (755/deploy_bundle/)
    base_res_dat = BUNDLE_755_DIR / "Ver766_B7LnP2TH.dat"
    base_res_ndjson = BUNDLE_755_DIR / "F_RESOURCE_MAP_MST.ndjson"
    base_mis_dat = BUNDLE_755_DIR / "Ver2029_24Eka6wL.dat"
    base_mis_ndjson = BUNDLE_755_DIR / "F_MISSION_MST.ndjson"
    base_manual_txt = BUNDLE_755_DIR / "jp_rm_restored_manual.txt"
    for p in (base_res_dat, base_res_ndjson, base_mis_dat, base_mis_ndjson, base_manual_txt):
        if not p.is_file():
            raise FileNotFoundError(f"Missing Episode #15 base artifact: {p}")

    res_rows = [json.loads(ln) for ln in base_res_ndjson.read_text(encoding="utf-8").splitlines() if ln.strip()]
    res_by_id = {str(r[F.ID_KEY]): r for r in res_rows}
    res_by_fn = {str(r.get(F.FILE_KEY) or ""): str(r[F.ID_KEY]) for r in res_rows}
    mis_rows = [json.loads(ln) for ln in base_mis_ndjson.read_text(encoding="utf-8").splitlines() if ln.strip()]
    mis_by_id = {str(r[MISSION_ID_KEY]): r for r in mis_rows}

    # Hard guard: ensure every new custom map rid in NEW_CUSTOM_MAPS does not collide with
    # base (755) F_RESOURCE_MAP_MST or any non-Early3 mission in base (755) F_MISSION_MST.
    early3_mids_by_area: dict[str, set[str]] = {}
    for m_id, a_id, _, _, _ in EARLY3_SCENES:
        early3_mids_by_area.setdefault(a_id, set()).add(m_id)
    map_area_by_rid = {map_id: a_id for _, a_id, _, map_id, _ in EARLY3_SCENES}
    for custom_rid in NEW_CUSTOM_MAPS:
        if custom_rid in res_by_id:
            raise RuntimeError(f"Custom map rid {custom_rid} collides with base (755) F_RESOURCE_MAP_MST")
        allowed_mids = early3_mids_by_area.get(map_area_by_rid.get(custom_rid, ""), set())
        bad_mis = [
            str(r.get(MISSION_ID_KEY) or "")
            for r in mis_rows
            if custom_rid in [x.strip() for x in str(r.get(MISSION_RES_KEY) or "").split(",") if x.strip()]
            and str(r.get(MISSION_ID_KEY) or "") not in allowed_mids
        ]
        if bad_mis:
            raise RuntimeError(
                f"Custom map rid {custom_rid} collides with base (755) F_MISSION_MST mission(s): {bad_mis}"
            )

    # 2. Audit all 26 new CPKs + global 18-episode 354-CPK integrity
    scene_reports, all_bgms, all_bishamon, all_ssbp, tex_audit = audit_all_18_episodes(res_by_id, res_by_fn)

    bgm_res_ids: dict[str, str] = {}
    for bgm_fn in sorted(all_bgms):
        rid = res_by_fn.get(bgm_fn)
        if not rid:
            raise RuntimeError(f"BGM {bgm_fn} missing from F_RESOURCE_MAP_MST")
        bgm_res_ids[bgm_fn] = rid

    # 3. Prepare F_RESOURCE_MAP_MST inserts (11 custom maps + 15 scenes = 26 rows)
    res_inserts: list[dict[str, str]] = []
    for map_id, (cpk_name, _) in NEW_CUSTOM_MAPS.items():
        res_inserts.append({
            F.ID_KEY: map_id,
            "dX0SkK3j": "200",
            "3LHdc6Qa": "map/51",
            "drE35YcF": "map",
            F.FILE_KEY: cpk_name,
            "6uvHX2JG": "",
        })
    for _, _, sid, _, _ in EARLY3_SCENES:
        res_inserts.append({
            F.ID_KEY: sid,
            "dX0SkK3j": "300",
            "3LHdc6Qa": "event/SPR4",
            "drE35YcF": "event",
            F.FILE_KEY: f"{sid}.cpk",
            "6uvHX2JG": "",
        })

    # 4. Prepare F_MISSION_MST q4f9IdMs updates for all 15 missions (711/717/719)
    #    - 7110101: [297119, 397110101, ...bgms...]
    #    - 7110102..105: [297111, 397110k01, ...bgms...]
    #    - 7170101..105: rewrite to clean 1:1 primary floor [29717k, 397170k01, ...bgms...]
    #    - 7190101..105: [29719k, 397190k01, ...bgms...]
    #    Auto-enrich every .acb BGM used by the scene into q4f9IdMs.
    mission_updates: dict[str, dict[str, str]] = {}
    early3_mids: list[str] = []
    for mid, _area_id, sid, map_id, _ in EARLY3_SCENES:
        early3_mids.append(mid)
        mrow = mis_by_id[mid]
        raw_qids = [x.strip() for x in str(mrow.get(MISSION_RES_KEY) or "").split(",") if x.strip()]
        existing_bgms = [
            x for x in raw_qids
            if x in res_by_id and str(res_by_id[x].get("dX0SkK3j")) not in ("200", "300")
        ]
        scene_bgm_ids = [bgm_res_ids[bfn] for bfn in scene_reports[sid]["bgms"]]
        merged_qids = [map_id, sid]
        for bid in existing_bgms + scene_bgm_ids:
            if bid not in merged_qids:
                merged_qids.append(bid)
        new_q = ",".join(merged_qids)
        if new_q != str(mrow.get(MISSION_RES_KEY) or ""):
            mission_updates[mid] = {MISSION_RES_KEY: new_q}

    # 5. Verify jp_compat.py overlay updates
    jp_compat_src = ROOT / "build" / "engine_overlay" / "jp_compat.py"
    live_jp = g1._live_jp_compat()
    live_ovr = getattr(live_jp, "_SCENE_MAP_OVERRIDES", {}) if live_jp is not None else {}
    ovr_missing = {k: v for k, v in REQUIRED_ENGINE_SCENE_MAP_OVERRIDES.items() if live_ovr.get(k) != v}
    if ovr_missing:
        raise RuntimeError(f"jp_compat.py missing _SCENE_MAP_OVERRIDES: {ovr_missing}")

    # 6. Write final cumulative bundle under 719/deploy_bundle/
    final_bundle = RECONSTRUCT_ROOT / "719" / "deploy_bundle"
    final_bundle.mkdir(parents=True, exist_ok=True)

    res_dat_rep = upsert_encrypted_dat_rows(
        base_res_dat, final_bundle / "Ver766_B7LnP2TH.dat", F.RESOURCE_TABLE, F.ID_KEY, {}, res_inserts
    )
    res_ndjson_rep = upsert_ndjson_rows(
        base_res_ndjson, final_bundle / "F_RESOURCE_MAP_MST.ndjson", F.ID_KEY, {}, res_inserts
    )
    mis_ndjson_rep = upsert_ndjson_rows(
        base_mis_ndjson, final_bundle / "F_MISSION_MST.ndjson", MISSION_ID_KEY, mission_updates
    )
    mis_dat_rep = upsert_encrypted_dat_rows(
        base_mis_dat, final_bundle / "Ver2029_24Eka6wL.dat", MISSION_TABLE, MISSION_ID_KEY, mission_updates
    )

    has_all, existing_ids_list = read_manual_ids(base_manual_txt)
    if len(existing_ids_list) != EXPECTED_PRIOR_MANUAL_COUNT:
        raise RuntimeError(f"Expected {EXPECTED_PRIOR_MANUAL_COUNT} prior manual IDs, got {len(existing_ids_list)}")
    existing_ids = set(existing_ids_list)
    overlap = sorted(existing_ids & set(early3_mids), key=int)
    if overlap:
        raise RuntimeError(f"Overlap in manual IDs: {overlap}")
    merged_ids = sorted(existing_ids | set(early3_mids), key=int)
    manual_lines = (["ALL"] if has_all else []) + merged_ids
    manual_path = final_bundle / "jp_rm_restored_manual.txt"
    manual_path.write_bytes(("\n".join(manual_lines) + "\n").encode("utf-8"))

    cum_verify = verify_cumulative_18_episodes(
        final_bundle / "F_RESOURCE_MAP_MST.ndjson",
        final_bundle / "Ver766_B7LnP2TH.dat",
        final_bundle / "F_MISSION_MST.ndjson",
        final_bundle / "Ver2029_24Eka6wL.dat",
        merged_ids,
        early3_mids,
    )

    shutil.copy2(jp_compat_src, final_bundle / "jp_compat.py")
    shared_artifacts = {
        "Ver766_B7LnP2TH.dat": final_bundle / "Ver766_B7LnP2TH.dat",
        "F_RESOURCE_MAP_MST.ndjson": final_bundle / "F_RESOURCE_MAP_MST.ndjson",
        "Ver2029_24Eka6wL.dat": final_bundle / "Ver2029_24Eka6wL.dat",
        "F_MISSION_MST.ndjson": final_bundle / "F_MISSION_MST.ndjson",
        "jp_rm_restored_manual.txt": manual_path,
        "jp_compat.py": final_bundle / "jp_compat.py",
    }

    dep_files = sorted(
        {p.name for p in STOCK_MAP_CPKS.values()} | set(GLOBAL_VFX_CPKS) | set(all_bgms)
    )
    device_audit = {
        "device": None,
        "skipped": True,
        "checked_count": 0,
        "present_count": None,
        "missing_on_device": [],
        "staged_deps": [],
        "required_dependencies": dep_files,
    }

    cpks_711 = [("29711900.cpk", NEW_CUSTOM_MAPS["297119"][1])] + [
        (f"{sid}.cpk", p) for _, aid, sid, _, p in EARLY3_SCENES if aid == "711"
    ]
    cpks_717 = [(NEW_CUSTOM_MAPS[f"29717{k}"][0], NEW_CUSTOM_MAPS[f"29717{k}"][1]) for k in range(1, 6)] + [
        (f"{sid}.cpk", p) for _, aid, sid, _, p in EARLY3_SCENES if aid == "717"
    ]
    cpks_719 = [(NEW_CUSTOM_MAPS[f"29719{k}"][0], NEW_CUSTOM_MAPS[f"29719{k}"][1]) for k in range(1, 6)] + [
        (f"{sid}.cpk", p) for _, aid, sid, _, p in EARLY3_SCENES if aid == "719"
    ]
    all_26_cpks = cpks_711 + cpks_717 + cpks_719

    common_manifest_extra = {
        "texture_cache_audit": tex_audit,
        "cumulative_verification": cum_verify,
        "scenes_audit": scene_reports,
        "bgm_resource_ids": bgm_res_ids,
        "vfx_audit": {
            "bishamon": all_bishamon,
            "ssbp": all_ssbp,
            "global_cpks_verified": list(GLOBAL_VFX_CPKS),
        },
        "device_audit": device_audit,
        "engine_overlay_requirements": {
            "required_scene_map_overrides": REQUIRED_ENGINE_SCENE_MAP_OVERRIDES,
            "y4v2_override_hook": "jp_compat._mission_multi_scene_resources handles Y4VoF8yu=='2' & gQR24kST=='0' _SCENE_MAP_OVERRIDES",
        },
        "masters": {
            "Ver766_B7LnP2TH.dat": res_dat_rep,
            "F_RESOURCE_MAP_MST.ndjson": res_ndjson_rep,
            "Ver2029_24Eka6wL.dat": mis_dat_rep,
            "F_MISSION_MST.ndjson": mis_ndjson_rep,
        },
    }

    # Final cumulative bundle (719/deploy_bundle/ holds all 26 new CPKs + final cumulative masters)
    _write_bundle(
        final_bundle,
        area_ids=[711, 717, 719],
        cpk_sources=all_26_cpks,
        shared_artifacts=shared_artifacts,
        extra_manifest={
            "area_title_ko": "기억의 회랑 · 제국의 그늘 · 빛과 그림자의 제국 (초기 탐색형 완결)",
            **common_manifest_extra,
        },
    )
    # Per-area bundles (711 & 717) for clean per-area Gate-1 verification
    _write_bundle(
        RECONSTRUCT_ROOT / "711" / "deploy_bundle",
        area_ids=[711],
        cpk_sources=cpks_711,
        shared_artifacts=shared_artifacts,
        extra_manifest={"area_title_ko": "기억의 회랑", **common_manifest_extra},
    )
    _write_bundle(
        RECONSTRUCT_ROOT / "717" / "deploy_bundle",
        area_ids=[717],
        cpk_sources=cpks_717,
        shared_artifacts=shared_artifacts,
        extra_manifest={"area_title_ko": "제국의 그늘", **common_manifest_extra},
    )

    print(
        f"PASS: Packaged all 18 episodes! "
        f"(26 custom maps + 328 scenes = {tex_audit['eighteen_episode_total_cpks_scanned']} CPKs, "
        f"{cum_verify['total_manual_mission_count']} missions, "
        f"{tex_audit['eighteen_episode_unique_png_keys']} PNG keys, 0 collisions, "
        f"{tex_audit['eighteen_episode_object_cells_checked']} obj cells / 0 zero-alpha)"
    )
    print(f"Final cumulative bundle -> {final_bundle}")


if __name__ == "__main__":
    main()
