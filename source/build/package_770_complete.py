#!/usr/bin/env python3
"""Package and cross-audit Area 770 ("음모의 대관식") Stages 1-8 (25-scene) + custom map deployment bundle.

Cross-audits all 25 reconstructed scene CPKs (397700101.cpk..397700802.cpk), custom base map
29770100.cpk, and surviving standard base maps (142010300.cpk, 142020200.cpk) against
F_MISSION_MST, F_RESOURCE_MAP_MST, global VFX CPKs, BGM ACBs, master_17_episodes_catalog.json,
CRI TOC/ITOC bijection, and CCTextureCache global uniqueness across all 5 episodes
(796 + 775 + 878 + 750 + 770), then stages a CUMULATIVE deployment bundle (preserving Area 796/866 +
Area 775 + Area 878 + Area 750 + adding Area 770) under:
  build/out/story_reconstruct/770/deploy_bundle/

Outputs:
  - deploy_bundle/cpks/                     (26 CPKs: 29770100.cpk + 25 397700xxx.cpk)
  - deploy_bundle/deps/                     (any dependency CPKs/ACBs if --device check requested)
  - deploy_bundle/Ver766_B7LnP2TH.dat       (LF-only cumulative encrypted client F_RESOURCE_MAP_MST)
  - deploy_bundle/F_RESOURCE_MAP_MST.ndjson (LF-only cumulative embedded server F_RESOURCE_MAP_MST)
  - deploy_bundle/Ver2029_24Eka6wL.dat      (LF-only cumulative encrypted client F_MISSION_MST)
  - deploy_bundle/F_MISSION_MST.ndjson      (LF-only cumulative embedded server F_MISSION_MST)
  - deploy_bundle/jp_rm_restored_manual.txt (LF-only cumulative manual restored mission IDs: 796/866 + 775 + 878 + 750 + 770)
  - deploy_bundle/deploy_manifest.json

Usage:
  PYTHONIOENCODING=utf-8 python -I -X utf8 build/package_770_complete.py --no-device --qa-patched --events-json build/out/story_reconstruct/770/events_30fps.json
"""
from __future__ import annotations

import argparse
import hashlib
import io
import json
import re
import shutil
import subprocess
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
from story_backgrounds import scene_links  # noqa: E402
import make_en_story_fill as F  # noqa: E402
import qa_story_gate1 as g1  # noqa: E402

OUT_DIR = ROOT / "build" / "out" / "story_reconstruct" / "770"
BUNDLE_796_DIR = ROOT / "build" / "out" / "story_reconstruct" / "796" / "deploy_bundle"
BUNDLE_775_DIR = ROOT / "build" / "out" / "story_reconstruct" / "775" / "deploy_bundle"
BUNDLE_878_DIR = ROOT / "build" / "out" / "story_reconstruct" / "878" / "deploy_bundle"
BUNDLE_750_DIR = ROOT / "build" / "out" / "story_reconstruct" / "750" / "deploy_bundle"
CATALOG_PATH = ROOT / "build" / "out" / "story_reconstruct" / "master_17_episodes_catalog.json"

MISSION_TABLE = "F_MISSION_MST"
MISSION_ID_KEY = "qo3PECw6"
MISSION_AREA_KEY = "uv60hgDW"
MISSION_WAVES_KEY = "8xi6Xvyk"
MISSION_RES_KEY = "q4f9IdMs"

# Authoritative scene -> base map resource ID mapping for all 25 scenes (Stages 1-8) of Area 770
SCENE_BASE_MAP: dict[str, str] = {
    "397700101": "297701",
    "397700102": "297701",
    "397700103": "242103",
    "397700201": "242202",  # CRITICAL OVERRIDE: 7700201 uses 142020200.cpk sm39 (NOT 242103)
    "397700202": "297701",
    "397700203": "297701",
    "397700301": "297701",
    "397700302": "297701",
    "397700303": "297701",
    "397700401": "297701",
    "397700402": "297701",
    "397700403": "297701",
    "397700501": "297701",
    "397700502": "297701",
    "397700503": "297701",
    "397700601": "297701",
    "397700602": "297701",
    "397700603": "297701",
    "397700604": "242103",
    "397700701": "242103",
    "397700702": "297701",
    "397700703": "242103",
    "397700704": "242103",
    "397700801": "297701",
    "397700802": "297701",
}

BASE_MAP_CPK_NAMES: dict[str, str] = {
    "297701": "29770100.cpk",
    "242103": "142010300.cpk",
    "242202": "142020200.cpk",
}

GLOBAL_VFX_CPKS = ("battleEffect1.cpk", "mapEffect1.cpk")
AREA_MAP_CPKS = ("area_ex10_fIuT6wD8.cpk",)

DEVICE_FILES_DIR = "/data/data/com.exvius.offline.jpkr/files"
DEVICE_EXVIUS_DIR = f"{DEVICE_FILES_DIR}/exvius"
DEVICE_MST_DIR = f"{DEVICE_EXVIUS_DIR}/data/static/mst_decoded"

# Expected cumulative invariants from Area 796/866, 775, 878, 750, and 770
EXPECTED_796_SCENE_COUNT = 22
EXPECTED_796_MISSION_COUNT = 40
EXPECTED_775_SCENE_COUNT = 21
EXPECTED_775_MISSION_COUNT = 19
EXPECTED_878_SCENE_COUNT = 17
EXPECTED_878_MISSION_COUNT = 17
EXPECTED_750_SCENE_COUNT = 22
EXPECTED_750_MISSION_COUNT = 22
EXPECTED_770_SCENE_COUNT = 25
EXPECTED_770_MISSION_COUNT = 21

# Area 770 video geometry:
# - JP (24 scenes): 1280x720, portrait_crop_x=[432, 848], dialogue_border_y=463
# - EN (1 scene: 397700403): 1280x720, portrait_crop_x=[440, 840], dialogue_border_y=452
JP_PORTRAIT_CROP_X = (432, 848)
EN_PORTRAIT_CROP_X = (440, 840)
JP_STATUS_BAR_H = 14
JP_DIALOGUE_BORDER_Y = 463
EN_DIALOGUE_BORDER_Y = 452
JP_BG_MASK_Y0 = 18

# 7700701 has [242103, 297701, 242103] across [397700701, 397700702, 397700703];
# jp_compat._build_progress_resources needs _SCENE_MAP_OVERRIDES for 397700702.cpk -> 29770100.cpk.
REQUIRED_ENGINE_SCENE_MAP_OVERRIDES = {
    "397700702.cpk": "29770100.cpk",
}

_JP_CHAR_RE = re.compile(r"[\u3040-\u309f\u30a0-\u30ff\u4e00-\u9fff]")


def hashes_file(path: Path) -> tuple[str, str]:
    h_md5 = hashlib.md5()
    h_sha = hashlib.sha256()
    with path.open("rb") as fh:
        for chunk in iter(lambda: fh.read(1 << 20), b""):
            h_md5.update(chunk)
            h_sha.update(chunk)
    return h_md5.hexdigest(), h_sha.hexdigest()


def resolve_first(cli_val: Path | None, candidates: list[Path], label: str) -> Path:
    for c in ([cli_val] if cli_val is not None else []) + candidates:
        if c is not None and c.is_file():
            return c
    raise FileNotFoundError(f"Could not find {label}; checked: {[str(c) for c in candidates]}")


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
    return {
        "cpk_mode": mode,
        "align": align,
        "sorted": sorted_flag,
        "toc_rows": toc_n,
        "itoc_rows": itoc_n,
        "toc_itoc_bijection": True,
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


def _collect_prior_area_cpks() -> dict[str, list[Path]]:
    out: dict[str, list[Path]] = {}
    for area, bdir in (
        ("796", BUNDLE_796_DIR),
        ("775", BUNDLE_775_DIR),
        ("878", BUNDLE_878_DIR),
        ("750", BUNDLE_750_DIR),
    ):
        cpks = sorted((bdir / "cpks").glob("*.cpk")) if (bdir / "cpks").is_dir() else []
        if not cpks:
            cpks = sorted((ROOT / "build" / "out" / "story_reconstruct" / area).glob("*.cpk"))
        out[area] = cpks
    return out


def audit_scenes_and_custom_map(
    reconstruct_dir: Path,
    jp_pack: Path,
    res_by_id: dict[str, dict[str, Any]],
    res_by_fn: dict[str, str],
) -> tuple[dict[str, dict[str, Any]], set[str], list[dict[str, Any]], list[dict[str, Any]], dict[str, Any]]:
    custom_map = reconstruct_dir / "29770100.cpk"
    if not custom_map.is_file():
        raise FileNotFoundError(f"Missing custom map CPK: {custom_map}")
    custom_cri = verify_cpk_cri_invariants(custom_map)

    map_submaps: dict[str, list[tuple[int, int, int]]] = {}
    for map_id, cpk_name in BASE_MAP_CPK_NAMES.items():
        cpath = (reconstruct_dir / cpk_name) if map_id == "297701" else (jp_pack / cpk_name)
        if not cpath.is_file():
            raise FileNotFoundError(f"Missing base map CPK for {map_id}: {cpath}")
        if not ebc.verify_cpk_toc_sorted(cpath):
            raise RuntimeError(f"CriWare Sorted=1 TOC check failed: {cpath}")
        map_submaps[map_id] = list(ebc.load_submaps_from_map_cpk(cpath))

    scene_reports: dict[str, dict[str, Any]] = {}
    all_bgm_acbs: set[str] = set()
    all_bishamon: list[dict[str, Any]] = []
    all_ssbp: list[dict[str, Any]] = []
    scene_paths: list[Path] = []

    for stem, want_map in sorted(SCENE_BASE_MAP.items()):
        cpk_path = reconstruct_dir / f"{stem}.cpk"
        if not cpk_path.is_file():
            raise FileNotFoundError(f"Missing scene CPK: {cpk_path}")
        cri_info = verify_cpk_cri_invariants(cpk_path)
        scene_paths.append(cpk_path)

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
            raise RuntimeError(
                f"{cpk_path.name}: submaps {submaps} != base map {want_map} {map_submaps[want_map]}"
            )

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
        if not (scene_links.check(stem, doc) or has_end_scene):
            raise RuntimeError(f"{cpk_path.name}: no end_scene opcode found in director script")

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
            raise RuntimeError(f"{cpk_path.name}: {jp_hits} line(s) contain leftover JP characters")

        trans_flags, trans_checked = g1._check_scene_transitions(doc)
        if trans_flags:
            raise RuntimeError(f"{cpk_path.name}: transition flags detected: {trans_flags}")

        for item in bish:
            all_bishamon.append({"scene_id": stem, **item})
        for item in ssbp:
            all_ssbp.append({"scene_id": stem, **item})

        md5_hex, sha_hex = hashes_file(cpk_path)
        scene_reports[stem] = {
            "cpk": cpk_path.name,
            "size": cpk_path.stat().st_size,
            "md5": md5_hex,
            "sha256": sha_hex,
            "cri": cri_info,
            "base_map_id": want_map,
            "base_map_cpk": BASE_MAP_CPK_NAMES[want_map],
            "active_submaps": active_submaps,
            "total_submaps": len(submaps),
            "bgm_ids": sorted(set(bgm_ids)),
            "bgms": sorted(set(bgm_acbs)),
            "bishamon": bish,
            "ssbp": ssbp,
            "text_rows": len(text_lines),
            "teller_rows": len(teller_lines),
            "jp_char_lines": jp_hits,
            "transition_ops_checked": trans_checked,
            "transition_flags": len(trans_flags),
            "inner_files": sorted(files),
        }

    # Global VFX CPKs & BGM ACB verification
    vfx_contents: dict[str, set[str]] = {}
    for pat, key in (("battleEffect*.cpk", "battleEffect"), ("mapEffect*.cpk", "mapEffect")):
        s: set[str] = set()
        for vp in sorted(jp_pack.glob(pat)):
            pk = cpk.Cpk.load_bytes(vp.read_bytes(), encoding="cp932")
            s |= {e.filename.lower() for e in pk.file_infos()}
        vfx_contents[key] = s

    for item in all_bishamon:
        bmb = item["name"].lower()
        if bmb not in vfx_contents["battleEffect"]:
            raise RuntimeError(f"Bishamon asset {bmb} not found in battleEffect*.cpk")
    for item in all_ssbp:
        sfile = item["ssbp_file"].lower()
        if sfile not in vfx_contents["mapEffect"]:
            raise RuntimeError(f"SSBP asset {sfile} not found in mapEffect*.cpk")
    for bgm_fn in sorted(all_bgm_acbs):
        if not (jp_pack / bgm_fn).is_file():
            raise RuntimeError(f"BGM file {bgm_fn} missing from JP pack {jp_pack}")

    # Global CCTextureCache collision audit across all 26 Area 770 CPKs + ALL 4 prior episodes (796 + 775 + 878 + 750)
    seen_770: dict[str, dict[str, list[str]]] = {}
    png_count_770 = 0
    for p in [custom_map] + scene_paths:
        obj = g1.cpk(p)
        assert obj is not None
        for e in obj.entries:
            low = e.filename.lower()
            if not low.endswith(".png"):
                continue
            png_count_770 += 1
            h = hashlib.sha256(g1.entry_content(obj, e)).hexdigest()
            seen_770.setdefault(low, {}).setdefault(h, []).append(p.name)

    internal_collisions = {
        k: {h: sorted(set(v)) for h, v in hashes.items()}
        for k, hashes in seen_770.items()
        if len(hashes) > 1
    }
    if internal_collisions:
        raise RuntimeError(f"Area 770 CCTextureCache internal collision(s): {internal_collisions}")

    prior_map = _collect_prior_area_cpks()
    prior_png_names: dict[str, list[str]] = {}
    for _area_k, plist in prior_map.items():
        for p in plist:
            obj = g1.cpk(p)
            if obj is None:
                continue
            for e in obj.entries:
                low = e.filename.lower()
                if not low.endswith(".png"):
                    continue
                prior_png_names.setdefault(low, []).append(p.name)

    cross_name_overlaps = sorted(set(seen_770) & set(prior_png_names))
    if cross_name_overlaps:
        raise RuntimeError(
            f"Filename collision between Area 770 and Area 796/775/878/750 textures: {cross_name_overlaps}"
        )

    tex_audit = {
        "pngs_scanned_770": png_count_770,
        "unique_png_keys_770": len(seen_770),
        "global_collision_count": len(internal_collisions) + len(cross_name_overlaps),
        "collisions": internal_collisions,
        "prior_areas_cpks_scanned": {k: len(v) for k, v in prior_map.items()},
        "prior_areas_unique_png_keys": len(prior_png_names),
        "cross_area_filename_collisions": len(cross_name_overlaps),
        "cross_area_overlaps": cross_name_overlaps,
        "custom_map_cri": custom_cri,
    }
    return scene_reports, all_bgm_acbs, all_bishamon, all_ssbp, tex_audit


def update_ndjson_rows(
    src_path: Path,
    out_path: Path,
    key_field: str,
    updates: dict[str, dict[str, str]],
) -> dict[str, Any]:
    raw_lines = [ln for ln in src_path.read_text(encoding="utf-8").splitlines() if ln.strip()]
    out_lines: list[str] = []
    diffs: dict[str, dict[str, tuple[str, str]]] = {}

    for line in raw_lines:
        rec = json.loads(line)
        key = str(rec.get(key_field, ""))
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

    missing = sorted(set(updates) - set(diffs))
    if missing:
        raise RuntimeError(f"Keys not found in {src_path}: {missing}")

    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_bytes(("\n".join(out_lines) + "\n").encode("utf-8"))

    out_bytes = out_path.read_bytes()
    if b"\r" in out_bytes:
        raise RuntimeError(f"CRLF detected in {out_path}")
    verify_rows = [json.loads(ln) for ln in out_bytes.decode("utf-8").splitlines() if ln.strip()]
    if len(verify_rows) != len(raw_lines):
        raise RuntimeError(f"Row count mismatch in {out_path}: {len(verify_rows)} != {len(raw_lines)}")
    by_key = {str(r.get(key_field, "")): r for r in verify_rows}
    for k, fields in updates.items():
        for f, want in fields.items():
            if str(by_key[k].get(f, "")) != want:
                raise RuntimeError(f"Verify failed in {out_path} for {k}.{f}")

    md5_hex, sha_hex = hashes_file(out_path)
    return {
        "base": str(src_path),
        "out": str(out_path),
        "rows": len(verify_rows),
        "size": len(out_bytes),
        "md5": md5_hex,
        "sha256": sha_hex,
        "updated_count": len(diffs),
        "diffs": diffs,
    }


def update_encrypted_dat_rows(
    src_dat: Path,
    out_dat: Path,
    table_name: str,
    key_field: str,
    updates: dict[str, dict[str, str]],
) -> dict[str, Any]:
    _token, key = F.NC.masters()[table_name]
    k16 = F.key16(key)
    original = [ln for ln in src_dat.read_bytes().decode("ascii").splitlines() if ln.strip()]
    first = F.cbc_decrypt(k16, original[0])
    pad = first[-1]
    double_pad = 1 <= pad <= 16 and first[-pad:] == bytes([pad]) * pad

    out_lines: list[str] = []
    diffs: dict[str, dict[str, tuple[str, str]]] = {}
    for line in original:
        rec = F.json_record(F.cbc_decrypt(k16, line))
        rid = str(rec.get(key_field, ""))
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

    missing = sorted(set(updates) - set(diffs))
    if missing:
        raise RuntimeError(f"Keys not found in {src_dat}: {missing}")

    out_dat.parent.mkdir(parents=True, exist_ok=True)
    out_dat.write_bytes(("\n".join(out_lines) + "\n").encode("ascii"))

    out_bytes = out_dat.read_bytes()
    if b"\r" in out_bytes:
        raise RuntimeError(f"CRLF detected in {out_dat}")
    _mode, decoded = F.decode_master(out_bytes, key)
    if len(decoded) != len(original):
        raise RuntimeError(f"Row count mismatch in {out_dat}: {len(decoded)} != {len(original)}")
    by_id = {str(r.get(key_field, "")): r for r in decoded}
    for rid, fields in updates.items():
        for field, want in fields.items():
            got = str(by_id[rid].get(field, ""))
            if got != want:
                raise RuntimeError(f"Verify failed in {out_dat} for {rid}.{field}: got {got!r}, want {want!r}")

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
        "diffs": diffs,
    }


def load_catalog_770_story_missions(catalog_path: Path) -> list[str]:
    doc = json.loads(catalog_path.read_text(encoding="utf-8"))
    ep770 = [e for e in doc["episodes"] if str(e.get("area_id")) == "770"]
    if len(ep770) != 1:
        raise RuntimeError(f"Expected 1 Area 770 entry in {catalog_path}, found {len(ep770)}")
    mids: list[str] = []
    for m in ep770[0]["story_missions"]:
        mid = str(m["mission_id"])
        sids = [str(s) for s in m.get("scene_ids") or []]
        if not sids or any(s not in SCENE_BASE_MAP for s in sids):
            raise RuntimeError(f"Unexpected Area 770 mission scenes in catalog: {mid} ({sids})")
        mids.append(mid)
    if len(mids) != len(set(mids)) or len(mids) != EXPECTED_770_MISSION_COUNT:
        raise RuntimeError(f"Area 770 mission count mismatch: {mids}")
    return sorted(mids, key=int)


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


def verify_cumulative_preservation(
    res_ndjson: Path,
    res_dat: Path,
    mis_ndjson: Path,
    mis_dat: Path,
    manual_ids: list[str],
    expected_770_mids: list[str],
) -> dict[str, Any]:
    res_rows = [json.loads(ln) for ln in res_ndjson.read_text(encoding="utf-8").splitlines() if ln.strip()]
    res_by_id = {str(r[F.ID_KEY]): r for r in res_rows}
    if len(res_by_id) != len(res_rows):
        raise RuntimeError("Duplicate IDs in F_RESOURCE_MAP_MST.ndjson")

    # Verify Area 796/866 preserved
    if res_by_id.get("297961", {}).get(F.FILE_KEY) != "29796100.cpk":
        raise RuntimeError("Cumulative check failed: 297961 -> 29796100.cpk missing!")
    preserved_796_scenes = sorted(
        k for k, r in res_by_id.items()
        if k.startswith("39796") and r.get(F.FILE_KEY) == f"{k}.cpk"
    )
    if len(preserved_796_scenes) != EXPECTED_796_SCENE_COUNT:
        raise RuntimeError(f"Expected {EXPECTED_796_SCENE_COUNT} preserved 39796xxxx entries, got {len(preserved_796_scenes)}")

    # Verify Area 775 preserved
    if res_by_id.get("297751", {}).get(F.FILE_KEY) != "29775100.cpk":
        raise RuntimeError("Cumulative check failed: 297751 -> 29775100.cpk missing!")
    preserved_775_scenes = sorted(
        k for k, r in res_by_id.items()
        if k.startswith("39775") and r.get(F.FILE_KEY) == f"{k}.cpk"
    )
    if len(preserved_775_scenes) != EXPECTED_775_SCENE_COUNT:
        raise RuntimeError(f"Expected {EXPECTED_775_SCENE_COUNT} preserved 39775xxxx entries, got {len(preserved_775_scenes)}")

    # Verify Area 878 preserved
    if res_by_id.get("298781", {}).get(F.FILE_KEY) != "29878100.cpk":
        raise RuntimeError("Cumulative check failed: 298781 -> 29878100.cpk missing!")
    preserved_878_scenes = sorted(
        k for k, r in res_by_id.items()
        if k.startswith("39878") and r.get(F.FILE_KEY) == f"{k}.cpk"
    )
    if len(preserved_878_scenes) != EXPECTED_878_SCENE_COUNT:
        raise RuntimeError(f"Expected {EXPECTED_878_SCENE_COUNT} preserved 39878xxxx entries, got {len(preserved_878_scenes)}")

    # Verify Area 750 Stages 1-8 preserved
    if res_by_id.get("297501", {}).get(F.FILE_KEY) != "29750100.cpk":
        raise RuntimeError("Cumulative check failed: 297501 -> 29750100.cpk missing!")
    preserved_750_scenes = sorted(
        k for k, r in res_by_id.items()
        if k.startswith("39750") and r.get(F.FILE_KEY) == f"{k}.cpk"
    )
    if len(preserved_750_scenes) != EXPECTED_750_SCENE_COUNT:
        raise RuntimeError(f"Expected {EXPECTED_750_SCENE_COUNT} preserved 39750xxxx entries, got {len(preserved_750_scenes)}")

    # Verify Area 770 added
    if res_by_id.get("297701", {}).get(F.FILE_KEY) != "29770100.cpk":
        raise RuntimeError("Cumulative check failed: 297701 -> 29770100.cpk missing!")
    added_770_scenes = sorted(
        k for k, r in res_by_id.items()
        if k.startswith("39770") and r.get(F.FILE_KEY) == f"{k}.cpk"
    )
    if added_770_scenes != sorted(SCENE_BASE_MAP):
        raise RuntimeError(f"Area 770 resource entries mismatch: {added_770_scenes} != {sorted(SCENE_BASE_MAP)}")

    # Verify exact .dat <-> .ndjson parity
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

    # Verify Area 796/866 mission map replacements still intact
    for mid, want_prefix in (("7960608", "504101"), ("8660608", "504101"), ("7960701", "294064"), ("8660701", "294064")):
        q_str = str(mis_by_id[mid].get(MISSION_RES_KEY) or "")
        if want_prefix not in q_str.split(","):
            raise RuntimeError(f"Preserved Area 796/866 mission {mid} lost base map {want_prefix}: {q_str}")

    # Verify CRITICAL OVERRIDE: 7700201 -> 242202 (not 242103)
    q7700201 = str(mis_by_id["7700201"].get(MISSION_RES_KEY) or "").split(",")
    if "242202" not in q7700201 or "242103" in q7700201:
        raise RuntimeError(f"Mission 7700201 override verification failed: {q7700201}")

    # Verify manual IDs: 0 duplicates, 40 (796/866) + 19 (775) + 17 (878) + 22 (750) + 21 (770) = 119
    if len(manual_ids) != len(set(manual_ids)):
        raise RuntimeError("Duplicate IDs in jp_rm_restored_manual.txt")
    m796 = [x for x in manual_ids if x.startswith(("796", "866"))]
    m775 = [x for x in manual_ids if x.startswith("775")]
    m878 = [x for x in manual_ids if x.startswith("878")]
    m750 = [x for x in manual_ids if x.startswith("750")]
    m770 = [x for x in manual_ids if x.startswith("770")]
    if len(m796) != EXPECTED_796_MISSION_COUNT:
        raise RuntimeError(f"Expected {EXPECTED_796_MISSION_COUNT} preserved 796/866 IDs, got {len(m796)}")
    if len(m775) != EXPECTED_775_MISSION_COUNT:
        raise RuntimeError(f"Expected {EXPECTED_775_MISSION_COUNT} preserved 775 IDs, got {len(m775)}")
    if len(m878) != EXPECTED_878_MISSION_COUNT:
        raise RuntimeError(f"Expected {EXPECTED_878_MISSION_COUNT} preserved 878 IDs, got {len(m878)}")
    if len(m750) != EXPECTED_750_MISSION_COUNT:
        raise RuntimeError(f"Expected {EXPECTED_750_MISSION_COUNT} preserved 750 IDs, got {len(m750)}")
    if sorted(m770, key=int) != sorted(expected_770_mids, key=int):
        raise RuntimeError(f"770 IDs mismatch in manual file: {m770} != {expected_770_mids}")
    missing_from_mis = [x for x in manual_ids if x not in mis_by_id]
    if missing_from_mis:
        raise RuntimeError(f"Manual IDs missing from F_MISSION_MST: {missing_from_mis}")

    return {
        "preserved_796_resource_map_id": "297961 -> 29796100.cpk",
        "preserved_796_scene_count": len(preserved_796_scenes),
        "preserved_796_manual_mission_count": len(m796),
        "preserved_775_resource_map_id": "297751 -> 29775100.cpk",
        "preserved_775_scene_count": len(preserved_775_scenes),
        "preserved_775_manual_mission_count": len(m775),
        "preserved_878_resource_map_id": "298781 -> 29878100.cpk",
        "preserved_878_scene_count": len(preserved_878_scenes),
        "preserved_878_manual_mission_count": len(m878),
        "preserved_750_resource_map_id": "297501 -> 29750100.cpk",
        "preserved_750_scene_count": len(preserved_750_scenes),
        "preserved_750_manual_mission_count": len(m750),
        "added_770_resource_map_id": "297701 -> 29770100.cpk",
        "added_770_scene_count": len(added_770_scenes),
        "added_770_manual_mission_count": len(m770),
        "override_7700201_base_map": "242103 -> 242202",
        "total_manual_mission_count": len(manual_ids),
        "duplicate_count": 0,
        "dat_ndjson_exact_parity": True,
    }


def check_device_files_readonly(device: str, filenames: list[str]) -> dict[str, bool]:
    if not device:
        return {}
    if device == "emulator-5554":
        raise RuntimeError("STRICT GUARD: refusing to touch emulator-5554")
    parts = " ".join(filenames)
    cmd = (
        f"su -c 'cd {DEVICE_FILES_DIR} && "
        f"for f in {parts}; do if [ -f \"$f\" ]; then echo \"OK $f\"; else echo \"MISS $f\"; fi; done'"
    )
    proc = subprocess.run(
        ["adb", "-s", device, "shell", cmd],
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        check=True,
    )
    present: dict[str, bool] = {}
    for ln in proc.stdout.splitlines():
        ln = ln.strip()
        if ln.startswith("OK "):
            present[ln[3:].strip()] = True
        elif ln.startswith("MISS "):
            present[ln[5:].strip()] = False
    return present


# ---------------------------------------------------------------------------
# In-memory QA patches for Area 770 (1280x720 portrait crop + _chunk_map + OOW filter)
# ---------------------------------------------------------------------------

def _patch_qa_for_area770(reconstruct_dir: Path) -> dict[str, Any]:
    """Apply in-memory patches to qa_story_episode & qa_full_timeline for Area 770."""
    import cv2
    import numpy as np
    import qa_full_timeline as ft
    import qa_story_episode as q

    state: dict[str, Any] = {"border_y": JP_DIALOGUE_BORDER_Y}

    # 1. Chunk-map lookup by map_id (fixes 397700201 / 142020200.cpk sm39 sparse map list)
    def _chunk_map_by_id(self: Any, idx: int) -> dict[str, Any]:
        for m in self.maps:
            if int(m.get("map_id", -1)) == int(idx):
                return m
        return self.maps[idx]

    q.Simulator._chunk_map = _chunk_map_by_id  # type: ignore[method-assign]

    orig_mc_get = q.MapCache.get

    def _safe_mc_get(self: Any, cpk_path: Path, submap_id: int) -> tuple[Any, dict[str, Any]]:
        try:
            return orig_mc_get(self, cpk_path, submap_id)
        except ValueError:
            submaps = list(ebc.load_submaps_from_map_cpk(cpk_path))
            if 0 <= int(submap_id) < len(submaps):
                real_id = submaps[int(submap_id)][0]
                return orig_mc_get(self, cpk_path, real_id)
            raise

    q.MapCache.get = _safe_mc_get  # type: ignore[method-assign]

    # 2. Area 770 base geometry (updated per-scene for JP border_y=463 vs EN 397700403 border_y=452)
    q.STATUS_BAR_H = JP_STATUS_BAR_H
    q.BG_MASK_Y0 = JP_BG_MASK_Y0
    q.BG_MASK_Y1 = JP_DIALOGUE_BORDER_Y - 4
    q.DIALOGUE_BOX = (16, JP_DIALOGUE_BORDER_Y, 390, 710)
    q.DIALOGUE_TEXT_ROI = (20, JP_DIALOGUE_BORDER_Y + 28, 386, 668)

    # 3. VideoIndex.read_frame: apply portrait_crop_x ([432, 848] JP or [440, 840] EN) -> 406x720
    crops = ft.load_video_crops(reconstruct_dir)
    orig_read = q.VideoIndex.read_frame

    def _cropped_read_frame(self: Any, path: str, t_sec: float) -> Any:
        fr = orig_read(self, path, t_sec)
        if fr is None:
            return None
        if fr.shape[1] != q.VIDEO_W or fr.shape[0] != q.VIDEO_H:
            crop = crops.get(Path(path).name)
            if crop is not None:
                fr = fr[:, crop[0] : crop[1]]
            fr = cv2.resize(fr, (q.VIDEO_W, q.VIDEO_H), interpolation=cv2.INTER_AREA)
        return fr

    q.VideoIndex.read_frame = _cropped_read_frame  # type: ignore[method-assign]

    # 4. Patch qa_full_timeline UI mask & 4fps sequential extractor for per-scene dialogue_border_y
    def _a770_build_ui_mask(
        jp_bgr: np.ndarray,
        dlg_open: bool,
        title_active: bool,
        vfx_boxes: list[tuple[int, int, int, int]],
    ) -> np.ndarray:
        by1 = int(state["border_y"]) - 4
        mask = np.full((q.VIDEO_H, q.VIDEO_W), 255, np.uint8)
        mask[: q.STATUS_BAR_H + 4, :] = 0
        mask[:, :6] = 0
        mask[:, q.VIDEO_W - 6 :] = 0

        y_bot_lim = by1 if dlg_open else 694
        mask[y_bot_lim:, :] = 0

        row_mean = jp_bgr[:, 20:386].mean(axis=(1, 2))
        for y in range(q.STATUS_BAR_H + 4, 110):
            if row_mean[y] < 4.5:
                mask[y, :] = 0
            else:
                break
        for y in range(y_bot_lim - 1, max(380, y_bot_lim - 95), -1):
            if row_mean[y] < 4.5:
                mask[y, :] = 0
            else:
                break

        mask[q.STATUS_BAR_H : ft.HUD_PAUSE_Y1, ft.HUD_PAUSE_X0 : q.VIDEO_W] = 0
        if title_active:
            mask[190:by1, 20:386] = 0
        for vx0, vy0, vx1, vy1 in vfx_boxes:
            mask[max(0, vy0) : min(q.VIDEO_H, vy1), max(0, vx0) : min(q.VIDEO_W, vx1)] = 0
        return mask

    ft.build_ui_mask = _a770_build_ui_mask  # type: ignore[assignment]

    def _a770_extract_scene_frames(
        video: Any,
        scene: dict[str, Any],
        area_dir: Path,
        dt: float = ft.DEFAULT_DT,
        video_crops: dict[str, tuple[int, int]] | None = None,
    ) -> tuple[list[dict[str, Any]], dict[str, Any]]:
        vpath, fallback_crop_x = ft._resolve_video_path(scene, area_dir)
        crop_x = fallback_crop_x
        if crop_x is None and video_crops:
            crop_x = video_crops.get(vpath.name)
        border_y = int(scene.get("dialogue_border_y") or JP_DIALOGUE_BORDER_Y)
        bg_y1 = border_y - 4

        cap = video.cap(str(vpath))
        fps = float(cap.get(cv2.CAP_PROP_FPS) or 60.0)
        total_n = int(cap.get(cv2.CAP_PROP_FRAME_COUNT))
        t0 = float(scene["start_sec"])
        t1 = float(scene["end_sec"])

        ts = np.arange(t0, t1 + 1e-6, dt)
        target_indices = [max(0, min(total_n - 1, int(round(float(t) * fps)))) for t in ts]
        if not target_indices:
            return [], {"video_file": str(vpath), "fps": fps}

        f_start = target_indices[0]
        f_end = target_indices[-1]
        cap.set(cv2.CAP_PROP_POS_FRAMES, f_start)

        frames_out: list[dict[str, Any]] = []
        cur_f = f_start
        ptr = 0
        last_frame: np.ndarray | None = None

        def _append_sample(t_cur: float, fr_bgr: np.ndarray, idx_val: int) -> None:
            play = fr_bgr[q.STATUS_BAR_H : bg_y1, 10:396]
            gray = cv2.cvtColor(fr_bgr, cv2.COLOR_BGR2GRAY)
            luma = float(gray[q.STATUS_BAR_H : bg_y1, 10:396].mean())
            bgr_mean = [float(play[:, :, c].mean()) for c in range(3)]
            dlg_roi = fr_bgr[border_y + 8 : 695, 30:376]
            dlg_blue = float(((dlg_roi[:, :, 0].astype(np.int16) - dlg_roi[:, :, 2].astype(np.int16)) > 25).mean())
            frames_out.append({
                "idx": idx_val,
                "t": round(t_cur, 3),
                "frame": fr_bgr.copy(),
                "gray": gray,
                "luma": luma,
                "bgr_mean": bgr_mean,
                "dlg_box_open": dlg_blue > 0.25,
                "dlg_blue_frac": dlg_blue,
            })

        while cur_f <= f_end and ptr < len(target_indices):
            ok, raw_fr = cap.read()
            if not ok:
                break
            fh, fw = raw_fr.shape[:2]
            if ft._valid_landscape_crop(crop_x, fw, fh):
                fr = cv2.resize(raw_fr[:, crop_x[0] : crop_x[1]], (q.VIDEO_W, q.VIDEO_H), interpolation=cv2.INTER_AREA)
            elif fw != q.VIDEO_W or fh != q.VIDEO_H:
                fr = cv2.resize(raw_fr, (q.VIDEO_W, q.VIDEO_H), interpolation=cv2.INTER_AREA)
            else:
                fr = raw_fr
            last_frame = fr
            while ptr < len(target_indices) and target_indices[ptr] <= cur_f:
                _append_sample(float(ts[ptr]), fr, ptr)
                ptr += 1
            cur_f += 1

        while ptr < len(target_indices) and last_frame is not None:
            _append_sample(float(ts[ptr]), last_frame, ptr)
            ptr += 1

        vis_lumas = [s["luma"] for s in frames_out if 18.0 <= s["luma"] <= 220.0]
        med_luma = float(np.median(vis_lumas)) if vis_lumas else 60.0
        meta = {
            "video_file": str(vpath),
            "fallback_en": Path(vpath).name.startswith("en_"),
            "fps": fps,
            "sample_count": len(frames_out),
            "median_luma": round(med_luma, 2),
        }
        return frames_out, meta

    ft.extract_scene_frames = _a770_extract_scene_frames  # type: ignore[assignment]

    orig_emote = ft.measure_emote_bubble

    def _a770_measure_emote_bubble(
        jp_bgr: np.ndarray,
        bg_matched: np.ndarray,
        actor_box: tuple[int, int, int, int],
        other_actor_boxes: list[tuple[int, int, int, int]],
        dlg_open: bool,
    ) -> dict[str, Any]:
        by1 = int(state["border_y"]) - 4
        res = orig_emote(jp_bgr, bg_matched, actor_box, other_actor_boxes, dlg_open)
        if dlg_open and res.get("roi") and res["roi"][3] > by1:
            x0, y0, x1, _y1 = res["roi"]
            if y0 >= by1 - 16:
                return {"new_white": 0, "cc_area": 0, "roi": [x0, y0, x1, by1]}
        return res

    ft.measure_emote_bubble = _a770_measure_emote_bubble  # type: ignore[assignment]
    return state


def _set_scene_geometry(state: dict[str, Any], sc: dict[str, Any]) -> None:
    import qa_story_episode as q

    border_y = int(sc.get("dialogue_border_y") or JP_DIALOGUE_BORDER_Y)
    state["border_y"] = border_y
    q.STATUS_BAR_H = JP_STATUS_BAR_H
    q.BG_MASK_Y0 = JP_BG_MASK_Y0
    q.BG_MASK_Y1 = border_y - 4
    q.DIALOGUE_BOX = (16, border_y, 390, 710)
    q.DIALOGUE_TEXT_ROI = (20, border_y + 28, 386, 668)


def filter_events_30fps_in_window(
    events_path: Path,
    scenes: dict[str, dict[str, Any]],
) -> tuple[dict[str, dict[str, list[dict[str, Any]]]], dict[str, Any]]:
    """Filter events_30fps.json in-memory to strict in-window bounds (t_start >= scene.start_sec and t_end <= scene.end_sec)."""
    import qa_full_timeline as ft

    raw_by_scene, _src = ft.load_events_30fps(events_path.parent, events_path)
    if not raw_by_scene:
        return {}, {"source_events_json": str(events_path), "total_raw": 0, "filtered_oow": 0, "kept_in_window": 0}

    filtered_by_scene: dict[str, dict[str, list[dict[str, Any]]]] = {}
    by_category: dict[str, dict[str, int]] = {}
    by_scene_stats: dict[str, dict[str, int]] = {}
    total_raw = 0
    total_oow = 0
    total_kept = 0

    for sid, cats in sorted(raw_by_scene.items()):
        sc = scenes.get(sid)
        if not sc or sc.get("start_sec") is None or sc.get("end_sec") is None:
            continue
        w0 = float(sc["start_sec"])
        w1 = float(sc["end_sec"])
        kept_cats: dict[str, list[dict[str, Any]]] = {}
        sc_raw = 0
        sc_oow = 0
        sc_kept = 0
        for key, ev_list in cats.items():
            cat_stat = by_category.setdefault(key, {"raw": 0, "oow_filtered": 0, "in_window": 0})
            kept_list: list[dict[str, Any]] = []
            for ev in ev_list:
                t_s = float(ev.get("t_start", ev.get("t_s", 0.0)))
                t_e = float(ev.get("t_end", t_s))
                sc_raw += 1
                total_raw += 1
                cat_stat["raw"] += 1
                if t_s >= w0 and t_e <= w1:
                    kept_list.append(ev)
                    sc_kept += 1
                    total_kept += 1
                    cat_stat["in_window"] += 1
                else:
                    sc_oow += 1
                    total_oow += 1
                    cat_stat["oow_filtered"] += 1
            if kept_list:
                kept_cats[key] = kept_list
        filtered_by_scene[sid] = kept_cats
        by_scene_stats[sid] = {"raw": sc_raw, "oow_filtered": sc_oow, "in_window": sc_kept}

    meta = {
        "source_events_json": str(events_path),
        "filter_rule": "t_start >= scene.start_sec and t_end <= scene.end_sec",
        "total_raw": total_raw,
        "filtered_oow": total_oow,
        "kept_in_window": total_kept,
        "by_category": by_category,
        "by_scene": by_scene_stats,
    }
    return filtered_by_scene, meta


# ---------------------------------------------------------------------------
# Gate 1 / Gate 2 / Gate 3 Runners
# ---------------------------------------------------------------------------

def run_patched_gate1(
    reconstruct_dir: Path,
    bundle_dir: Path,
    jp_pack: Path,
    scene_reports: dict[str, dict[str, Any]],
    story_mids: list[str],
) -> dict[str, Any]:
    """Run full Gate-1-equivalent checks natively on Area 770 without modifying tools/qa_story_gate1.py."""
    from PIL import Image

    # Check live jp_compat._SCENE_MAP_OVERRIDES and apply in-memory override for 7700701 (397700702.cpk -> 29770100.cpk)
    live_jp = g1._live_jp_compat()
    missing_engine_overrides: dict[str, str] = {}
    for s_cpk, m_cpk in REQUIRED_ENGINE_SCENE_MAP_OVERRIDES.items():
        if g1._SCENE_MAP_OVERRIDES.get(s_cpk) != m_cpk:
            g1._SCENE_MAP_OVERRIDES[s_cpk] = m_cpk
        if live_jp is not None and hasattr(live_jp, "_SCENE_MAP_OVERRIDES"):
            if live_jp._SCENE_MAP_OVERRIDES.get(s_cpk) != m_cpk:
                missing_engine_overrides[s_cpk] = m_cpk
                live_jp._SCENE_MAP_OVERRIDES[s_cpk] = m_cpk

    rep = g1.Report(770, reconstruct_dir)
    episode_cpks = [reconstruct_dir / "29770100.cpk"] + [reconstruct_dir / f"{sid}.cpk" for sid in sorted(SCENE_BASE_MAP)]
    rep.data["episode_cpks"] = [p.name for p in episode_cpks]
    rep.add("area", "PASS", "area 770", f"{len(episode_cpks)} episode CPKs (Stages 1-8) in {reconstruct_dir}")
    if missing_engine_overrides:
        rep.add(
            "compat.area770_overrides",
            "WARN",
            "_SCENE_MAP_OVERRIDES",
            f"Applied in-memory for 7700701; build/engine_overlay/jp_compat.py needs {missing_engine_overrides} before device deploy",
        )
    else:
        rep.add("compat.area770_overrides", "PASS", "_SCENE_MAP_OVERRIDES", "all Area 770 overrides present in jp_compat")

    g1.gate_cpks(rep, reconstruct_dir, episode_cpks)

    mis_ndjson = bundle_dir / "F_MISSION_MST.ndjson"
    res_ndjson = bundle_dir / "F_RESOURCE_MAP_MST.ndjson"
    mis_dat = bundle_dir / "Ver2029_24Eka6wL.dat"
    res_dat = bundle_dir / "Ver766_B7LnP2TH.dat"
    manual_path = bundle_dir / "jp_rm_restored_manual.txt"

    mis_rows = [json.loads(ln) for ln in mis_ndjson.read_text(encoding="utf-8").splitlines() if ln.strip()]
    missions = {str(r[MISSION_ID_KEY]): r for r in mis_rows}
    res_rows = [json.loads(ln) for ln in res_ndjson.read_text(encoding="utf-8").splitlines() if ln.strip()]
    resources = {str(r[F.ID_KEY]): r for r in res_rows}

    for dat_p, nd_p, tbl in ((mis_dat, mis_ndjson, "F_MISSION_MST"), (res_dat, res_ndjson, "F_RESOURCE_MAP_MST")):
        raw = dat_p.read_bytes()
        if b"\r" in raw or not raw.endswith(b"\n"):
            rep.add("master.lf", "FAIL", dat_p.name, "not LF-only")
        else:
            lf_cnt = raw.count(b"\n")
            rep.add("master.lf", "PASS", dat_p.name, f"LF-only ({lf_cnt} records, 0 CR)")
        records, double = g1._decode_master_dat(raw, g1.MASTER_KEYS[tbl])
        nd_records = [ln.encode("utf-8").rstrip(b" \t\r\n") for ln in nd_p.read_text(encoding="utf-8").splitlines() if ln.strip()]
        if records == nd_records:
            rep.add("master.parity", "PASS", f"{dat_p.name} <-> {nd_p.name}", f"exact parity ({len(records)} rows, double_pad={double})")
        else:
            rep.add("master.parity", "FAIL", f"{dat_p.name} <-> {nd_p.name}", "record mismatch")

    _, manual_ids = read_manual_ids(manual_path)
    missing_mids = [m for m in manual_ids if m not in missions]
    uncovered_770 = sorted(set(story_mids) - set(manual_ids))
    if missing_mids or uncovered_770 or len(manual_ids) != 119:
        rep.add(
            "master.manual",
            "FAIL",
            manual_path.name,
            f"count={len(manual_ids)} missing={missing_mids} uncovered_770={uncovered_770}",
        )
    else:
        rep.add(
            "master.manual",
            "PASS",
            manual_path.name,
            "119 cumulative IDs (40 796/866 + 19 775 + 17 878 + 22 750 + 21 770), 0 missing, 0 duplicates",
        )

    # Verify critical 7700201 -> 242202 override explicitly
    q7700201 = str(missions["7700201"].get(MISSION_RES_KEY) or "").split(",")
    if "242202" in q7700201 and "242103" not in q7700201:
        rep.add("mission.override_7700201", "PASS", "7700201", "base_map_id=242202 (142020200.cpk sm39)")
    else:
        rep.add("mission.override_7700201", "FAIL", "7700201", f"unexpected q4f9IdMs={q7700201}")

    # Mission progress-group simulation + submap signature & resolution
    for mid in story_mids:
        mrow = missions[mid]
        ids = [rid.strip() for rid in str(mrow.get(MISSION_RES_KEY) or "").split(",") if rid.strip()]
        _maps, scenes, _common = g1._resolve_assets(ids, resources)
        groups = g1._mission_groups(mid, mrow, resources)
        by_prog: dict[str, list[dict]] = {}
        for r in groups:
            by_prog.setdefault(str(r.get("0G7J2vfD")), []).append(r)
        prog_ids = sorted(int(p) for p in by_prog)
        fails: list[str] = []
        for p in prog_ids:
            rows = by_prog[str(p)]
            pm = [r for r in rows if str(r.get("dX0SkK3j")) == "200"]
            ps = [r for r in rows if str(r.get("dX0SkK3j")) == "300"]
            if len(pm) != 1 or len(ps) != 1:
                fails.append(f"p{p}: maps={len(pm)} scenes={len(ps)}")
                continue
            bname = Path(str(pm[0]["pJ56sAEo"])).name
            sname = Path(str(ps[0]["pJ56sAEo"])).name
            bpath = g1._find_cpk(bname, reconstruct_dir, jp_pack)
            spath = reconstruct_dir / sname
            if bpath is None or not spath.is_file():
                fails.append(f"p{p}: missing {bname} or {sname}")
                continue
            mdoc = g1._map_info(bpath)
            s_obj = g1.cpk(spath)
            ev_e = next(e for e in s_obj.entries if e.filename.endswith("_event.bin"))
            s_info = g1._scene_info(ev_e, s_obj, spath.stem)
            doc = s_info["event_doc"]
            have = g1._map_ids(mdoc)
            need = {int(doc["start_map"])}
            for m in doc.get("maps") or []:
                for ev in m.get("events") or []:
                    for pg in ev.get("pages") or []:
                        for c in pg.get("script") or []:
                            if c.get("op") == "move_map":
                                need.add(int(c["map_id"]))
            if not need <= have:
                fails.append(f"p{p}: missing submaps {sorted(need - have)} in {bname}")
            # Also confirm exact submap signature match between compiled scene and resolved base map
            ev_sig = [(m["map_id"], m["width"], m["height"]) for m in doc["maps"]]
            map_sig = list(ebc.load_submaps_from_map_cpk(bpath))
            if ev_sig != map_sig:
                fails.append(f"p{p}: submap signature mismatch between {sname} and {bname}")
        if fails:
            rep.add("mission.resources", "FAIL", mid, "; ".join(fails))
        else:
            rep.add("mission.resources", "PASS", mid, f"{len(scenes)} scene(s), {len(prog_ids)} progress group(s) resolved")

    # Per-scene deep checks (object images, JP chars, VFX/BGM)
    for stem in sorted(SCENE_BASE_MAP):
        spath = reconstruct_dir / f"{stem}.cpk"
        s_obj = g1.cpk(spath)
        ev_e = next(e for e in s_obj.entries if e.filename.endswith("_event.bin"))
        doc = g1._scene_info(ev_e, s_obj, stem)["event_doc"]
        extra = {int(x["id"]): str(x["name"]) for x in doc.get("extra_resources") or []}

        img_bad: list[str] = []
        img_cnt = 0
        for m in doc.get("maps") or []:
            for ev in m.get("events") or []:
                if int(ev.get("event_type", -1)) != 0:
                    continue
                for pg in ev.get("pages") or []:
                    if int(pg.get("disp", 0)) < 1 or "image_id" not in pg:
                        continue
                    img_cnt += 1
                    eid = int(pg["image_id"])
                    name = extra.get(eid)
                    fe = s_obj.entry(name) if name else None
                    if fe is None:
                        img_bad.append(f"ev{ev['event_id']}: missing {name}")
                        continue
                    if int(pg.get("dir", 0)) != 0:
                        img_bad.append(f"ev{ev['event_id']}: dir!=0")
                    im = Image.open(io.BytesIO(g1.entry_content(s_obj, fe))).convert("RGBA")
                    x, y = int(pg.get("image_x", 0)), int(pg.get("image_y", 0))
                    w, h = int(ev.get("width") or 0), int(ev.get("height") or 0)
                    if x < 0 or y < 0 or w <= 0 or h <= 0 or x + w > im.width or y + h > im.height:
                        img_bad.append(f"ev{ev['event_id']}: rect out of bounds")
                    elif sum(im.crop((x, y, x + w, y + h)).getchannel("A").histogram()[1:]) == 0:
                        img_bad.append(f"ev{ev['event_id']}: zero alpha")
        if img_bad:
            rep.add("event.object_images", "FAIL", stem, "; ".join(img_bad))
        else:
            rep.add("event.object_images", "PASS", stem, f"{img_cnt} EVENT_TYPE_OBJECT cells verified")

        srep = scene_reports[stem]
        if srep["jp_char_lines"] > 0:
            rep.add("text.jp_chars", "FAIL", stem, f"{srep['jp_char_lines']} JP char lines")
        else:
            rep.add("text.jp_chars", "PASS", stem, f"0 JP chars ({srep['text_rows']} text, {srep['teller_rows']} teller)")
        rep.add(
            "event.vfx_bgm",
            "PASS",
            stem,
            f"bgms={len(srep['bgms'])} bishamon={len(srep['bishamon'])} ssbp={len(srep['ssbp'])}",
        )

    out_path = reconstruct_dir / "qa_report" / "gate1_770_report.json"
    out_path.parent.mkdir(parents=True, exist_ok=True)
    result = rep.finish()
    result["missing_engine_scene_map_overrides"] = missing_engine_overrides
    out_path.write_text(json.dumps(result, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    s = result["summary"]
    print(f"PATCHED GATE1 area=770 verdict={result['verdict']} PASS={s['PASS']} WARN={s['WARN']} FAIL={s['FAIL']} SKIP={s['SKIP']} -> {out_path}")
    if s["FAIL"] > 0:
        raise RuntimeError(f"Gate 1 failed with {s['FAIL']} FAIL(s)! See {out_path}")
    return result


def run_patched_gate2(
    reconstruct_dir: Path,
    jp_pack: Path,
    state: dict[str, Any],
) -> dict[str, Any]:
    """Run Gate 2 across all 25 Area 770 scenes with in-memory chunk_map & per-video portrait crop patches."""
    import qa_story_episode as q

    out_dir = reconstruct_dir / "qa_report"
    out_dir.mkdir(parents=True, exist_ok=True)
    video = q.VideoIndex(reconstruct_dir)
    scene_ids = sorted(SCENE_BASE_MAP.keys())
    resolver = q.BaseMapResolver(reconstruct_dir, jp_pack, area=770)
    map_cache = q.MapCache(jp_pack)
    sprite_cache = q.SpriteCache(jp_pack)
    dialogue_anchors = q.load_dialogue_json_anchors(770)

    results = []
    for i, sid in enumerate(scene_ids, 1):
        sc = dict(video.scenes[sid])
        _set_scene_geometry(state, sc)
        rec = q.qa_scene(sc, reconstruct_dir, resolver, map_cache, sprite_cache, video, dialogue_anchors=dialogue_anchors)
        rec["_video_file"] = sc["video_file"]
        rec["video_source"] = Path(sc["video_file"]).name
        results.append(rec)
        print(f"  [Gate2 {i:2d}/{len(scene_ids)}] {sid} -> {rec['status']} (beats={len(rec['beats'])}, map={rec.get('base_map', {}).get('cpk')} sm={rec.get('base_map', {}).get('submap')}, vid={rec['video_source']})")

    def _scene_row(r: dict[str, Any]) -> dict[str, Any]:
        row = {k: v for k, v in r.items() if not k.startswith("_")}
        row["beats"] = [{k: v for k, v in b.items() if not k.startswith("_")} for b in r.get("beats", [])]
        return row

    beat_total = sum(len(r.get("beats") or []) for r in results)
    beat_status = [b["status"] for r in results for b in r.get("beats") or []]
    summary = {
        "scenes": len(results),
        "beats": beat_total,
        "scenes_pass": sum(1 for r in results if r["status"] == "PASS"),
        "scenes_warn": sum(1 for r in results if r["status"] == "WARN"),
        "scenes_fail": sum(1 for r in results if r["status"] == "FAIL"),
        "beats_pass": beat_status.count("PASS"),
        "beats_warn": beat_status.count("WARN"),
        "beats_fail": beat_status.count("FAIL"),
        "warn_scenes": [r["scene_id"] for r in results if r["status"] == "WARN"],
        "fail_scenes": [r["scene_id"] for r in results if r["status"] == "FAIL"],
    }
    report = {
        "gate": "gate2_patched",
        "area_id": 770,
        "video_sources": sorted({r["video_source"] for r in results}),
        "jp_geometry": {
            "raw_resolution": "1280x720",
            "jp_portrait_crop_x": list(JP_PORTRAIT_CROP_X),
            "en_portrait_crop_x": list(EN_PORTRAIT_CROP_X),
            "status_bar_h": JP_STATUS_BAR_H,
            "jp_dialogue_border_y": JP_DIALOGUE_BORDER_Y,
            "en_dialogue_border_y": EN_DIALOGUE_BORDER_Y,
            "bg_mask_y0": JP_BG_MASK_Y0,
        },
        "summary": summary,
        "scenes": [_scene_row(r) for r in results],
    }
    rep_path = out_dir / "gate2_770_patched_report.json"
    rep_path.write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")

    print(f"PATCHED GATE2 summary: {json.dumps(summary, ensure_ascii=False)}")
    return {"report": report, "results": results, "video": video}


def build_area_770_polish_proof_sheet(
    gate2_results: list[dict[str, Any]],
    video: Any,
    ft_by_scene: dict[str, dict[str, Any]],
    out_path: Path,
) -> dict[str, Any]:
    """Render a 25-scene contact sheet [JP/EN Reference | 60fps Compiled SIM] at mid-dialogue beat."""
    import cv2
    import numpy as np

    tw, th = 220, 390
    pad = 10
    hdr_h = 46
    card_w = pad * 3 + tw * 2
    card_h = hdr_h + pad * 2 + th
    cols = 2
    rows = (len(gate2_results) + cols - 1) // cols
    title_h = 64
    canvas_w = pad + cols * (card_w + pad)
    canvas_h = title_h + pad + rows * (card_h + pad)
    canvas = np.full((canvas_h, canvas_w, 3), 24, dtype=np.uint8)

    cv2.putText(
        canvas,
        f"Area 770 Full-Episode Proof Sheet (All {len(gate2_results)} Scenes St1-8: JP/EN Video vs 60fps Compiled SIM)",
        (14, 28),
        cv2.FONT_HERSHEY_SIMPLEX,
        0.55,
        (255, 255, 255),
        2,
        cv2.LINE_AA,
    )
    cv2.putText(
        canvas,
        "Left: JP [432,848] / EN(403) [440,840] Reference   Right: Cleanroom 60fps event.bin SIM   Badge: G2/G3 Status",
        (14, 50),
        cv2.FONT_HERSHEY_SIMPLEX,
        0.40,
        (180, 210, 240),
        1,
        cv2.LINE_AA,
    )

    status_col = {"PASS": (70, 210, 90), "WARN": (30, 185, 245), "FAIL": (60, 60, 245)}

    for idx, r in enumerate(gate2_results):
        sid = r["scene_id"]
        row_i = idx // cols
        col_i = idx % cols
        x0 = pad + col_i * (card_w + pad)
        y0 = title_h + pad + row_i * (card_h + pad)

        beats = r.get("beats") or []
        mid_beat = next((b for b in beats if b.get("kind") == "mid"), beats[len(beats) // 2] if beats else None)
        g2_st = r.get("status", "FAIL")
        g3_rec = ft_by_scene.get(sid, {})
        g3_st = g3_rec.get("status", "?")
        bcol = status_col.get(g3_st if g3_st in status_col else g2_st, (160, 160, 160))

        cv2.rectangle(canvas, (x0, y0), (x0 + card_w, y0 + card_h), (38, 38, 42), -1)
        cv2.rectangle(canvas, (x0, y0), (x0 + card_w, y0 + card_h), bcol, 2)
        cv2.rectangle(canvas, (x0 + 2, y0 + 2), (x0 + card_w - 2, y0 + hdr_h), (52, 52, 58), -1)

        base_cpk = (r.get("base_map") or {}).get("cpk", "?")
        submap = (r.get("base_map") or {}).get("submap", "?")
        vtag = "EN" if r.get("video_source", "").startswith("en_") else "JP"
        cv2.putText(
            canvas,
            f"{idx+1:02d}. {sid} (St{r.get('stage')}) | map={base_cpk} sm={submap}",
            (x0 + 8, y0 + 19),
            cv2.FONT_HERSHEY_SIMPLEX,
            0.41,
            (255, 255, 255),
            1,
            cv2.LINE_AA,
        )
        t_sec = mid_beat.get("video_sec", 0.0) if mid_beat else 0.0
        sim_sec = mid_beat.get("sim_sec", 0.0) if mid_beat else 0.0
        ncc = mid_beat.get("bg_ncc") if mid_beat else None
        ncc_str = f"ncc={ncc:.2f}" if isinstance(ncc, (int, float)) else "ncc=?"
        cv2.putText(
            canvas,
            f"{vtag} t={t_sec:.2f}s | SIM t={sim_sec:.2f}s | {ncc_str} | G2:{g2_st} G3:{g3_st}",
            (x0 + 8, y0 + 38),
            cv2.FONT_HERSHEY_SIMPLEX,
            0.37,
            (205, 225, 255),
            1,
            cv2.LINE_AA,
        )

        fy = y0 + hdr_h + pad
        jx = x0 + pad
        sx = x0 + pad * 2 + tw

        if mid_beat is not None and "_sim_frame" in mid_beat:
            jp_fr = video.read_frame(r["_video_file"], float(mid_beat["video_sec"]))
            sim_fr = mid_beat["_sim_frame"]
            jp_thumb = cv2.resize(jp_fr, (tw, th), interpolation=cv2.INTER_AREA) if jp_fr is not None else np.zeros((th, tw, 3), np.uint8)
            sim_thumb = cv2.resize(sim_fr, (tw, th), interpolation=cv2.INTER_AREA)
        else:
            jp_thumb = np.zeros((th, tw, 3), np.uint8)
            sim_thumb = np.zeros((th, tw, 3), np.uint8)

        canvas[fy : fy + th, jx : jx + tw] = jp_thumb
        canvas[fy : fy + th, sx : sx + tw] = sim_thumb
        cv2.rectangle(canvas, (jx, fy), (jx + tw, fy + th), (95, 95, 95), 1)
        cv2.rectangle(canvas, (sx, fy), (sx + tw, fy + th), (95, 95, 95), 1)
        cv2.putText(canvas, vtag, (jx + 5, fy + 16), cv2.FONT_HERSHEY_SIMPLEX, 0.45, (0, 255, 255), 1, cv2.LINE_AA)
        cv2.putText(canvas, "SIM", (sx + 5, fy + 16), cv2.FONT_HERSHEY_SIMPLEX, 0.45, (0, 255, 255), 1, cv2.LINE_AA)

    out_path.parent.mkdir(parents=True, exist_ok=True)
    cv2.imwrite(str(out_path), canvas)
    return {"path": str(out_path), "shape": [int(canvas_h), int(canvas_w)], "scenes": len(gate2_results)}


def _render_high_crops_page(
    qa_ft_dir: Path,
    highs: list[dict[str, Any]],
    total_highs: int,
    out_path: Path,
    page_label: str = "",
) -> dict[str, Any]:
    import cv2
    import numpy as np

    tw, th = 220, 390
    pad = 10
    hdr_h = 56
    card_w = pad * 3 + tw * 2
    card_h = hdr_h + pad * 2 + th
    cols = 2
    rows = (len(highs) + cols - 1) // cols
    title_h = 56
    canvas_w = pad + cols * (card_w + pad)
    canvas_h = title_h + pad + rows * (card_h + pad)
    canvas = np.full((canvas_h, canvas_w, 3), 24, dtype=np.uint8)

    title = f"Area 770 Residual HIGH Discrepancy Crops ({len(highs)}/{total_highs} items{page_label})"
    cv2.putText(canvas, title, (14, 34), cv2.FONT_HERSHEY_SIMPLEX, 0.60, (90, 90, 255), 2, cv2.LINE_AA)

    for idx, disc in enumerate(highs):
        row_i = idx // cols
        col_i = idx % cols
        x0 = pad + col_i * (card_w + pad)
        y0 = title_h + pad + row_i * (card_h + pad)
        cv2.rectangle(canvas, (x0, y0), (x0 + card_w, y0 + card_h), (38, 38, 42), -1)
        cv2.rectangle(canvas, (x0, y0), (x0 + card_w, y0 + card_h), (60, 60, 245), 2)
        cv2.rectangle(canvas, (x0 + 2, y0 + 2), (x0 + card_w - 2, y0 + hdr_h), (52, 52, 58), -1)

        l1 = f"{idx+1:02d}. {disc['scene_id']} | {disc['type']} | {disc.get('dlg_tag','')}"
        l2 = f"t={disc['t_start']:.2f}..{disc['t_end']:.2f}s (worst {disc['t_worst']:.2f}s)"
        l3 = str(disc.get("detail", ""))[:64]
        cv2.putText(canvas, l1[:62], (x0 + 6, y0 + 16), cv2.FONT_HERSHEY_SIMPLEX, 0.38, (255, 255, 255), 1, cv2.LINE_AA)
        cv2.putText(canvas, l2[:62], (x0 + 6, y0 + 33), cv2.FONT_HERSHEY_SIMPLEX, 0.36, (205, 225, 255), 1, cv2.LINE_AA)
        cv2.putText(canvas, l3, (x0 + 6, y0 + 49), cv2.FONT_HERSHEY_SIMPLEX, 0.34, (220, 220, 220), 1, cv2.LINE_AA)

        crop_rel = disc.get("crop_file")
        crop_p = (qa_ft_dir / crop_rel) if crop_rel else None
        fy = y0 + hdr_h + pad
        if crop_p is not None and crop_p.is_file():
            pair = cv2.imread(str(crop_p))
            if pair is not None:
                pw = pair.shape[1] // 2
                jp_thumb = cv2.resize(pair[:, :pw], (tw, th), interpolation=cv2.INTER_AREA)
                sim_thumb = cv2.resize(pair[:, pw:], (tw, th), interpolation=cv2.INTER_AREA)
                canvas[fy : fy + th, x0 + pad : x0 + pad + tw] = jp_thumb
                canvas[fy : fy + th, x0 + pad * 2 + tw : x0 + pad * 2 + tw * 2] = sim_thumb

    out_path.parent.mkdir(parents=True, exist_ok=True)
    cv2.imwrite(str(out_path), canvas)
    return {"path": str(out_path), "count": len(highs), "shape": [int(canvas_h), int(canvas_w)]}


def build_high_crops_sheet(
    qa_ft_dir: Path,
    discrepancies: list[dict[str, Any]],
    out_path: Path,
) -> dict[str, Any]:
    """Assemble residual HIGH severity crops into high_crops_sheet.png (capped at top 48 if >48)."""
    import cv2
    import numpy as np

    highs = [d for d in discrepancies if d.get("severity") == "HIGH"]
    if not highs:
        canvas = np.full((120, 900, 3), 24, dtype=np.uint8)
        cv2.putText(canvas, "Area 770 Gate3: ZERO HIGH DISCREPANCIES", (20, 70), cv2.FONT_HERSHEY_SIMPLEX, 0.8, (80, 230, 100), 2)
        out_path.parent.mkdir(parents=True, exist_ok=True)
        cv2.imwrite(str(out_path), canvas)
        return {"path": str(out_path), "count": 0}

    cap = 48
    primary = _render_high_crops_page(
        qa_ft_dir,
        highs[:cap],
        len(highs),
        out_path,
        page_label=(" - Top 48" if len(highs) > cap else ""),
    )
    return {"path": str(out_path), "count": len(highs), "rendered": min(len(highs), cap), "primary": primary}


def run_patched_qa_suite(
    reconstruct_dir: Path,
    bundle_dir: Path,
    jp_pack: Path,
    scene_reports: dict[str, dict[str, Any]],
    story_mids: list[str],
    events_json: Path | None,
) -> None:
    import qa_full_timeline as ft
    import qa_story_episode as q

    state = _patch_qa_for_area770(reconstruct_dir)

    # 1. Patched Gate 1
    run_patched_gate1(reconstruct_dir, bundle_dir, jp_pack, scene_reports, story_mids)

    # 2. Patched Gate 2 (all 25 scenes)
    g2 = run_patched_gate2(reconstruct_dir, jp_pack, state)

    # 3. Patched Gate 3 (all 25 scenes + strict in-window filtered events_30fps.json)
    qa_ft_dir = reconstruct_dir / "qa_full_timeline"
    qa_ft_dir.mkdir(parents=True, exist_ok=True)
    crops_dir = qa_ft_dir / "crops"
    crops_dir.mkdir(parents=True, exist_ok=True)

    video = q.VideoIndex(reconstruct_dir)
    events_path = events_json if events_json is not None else (reconstruct_dir / "events_30fps.json")
    events_by_scene, events_filter_meta = filter_events_30fps_in_window(events_path, video.scenes)
    print(
        f"IN-WINDOW FILTER events_30fps: total_raw={events_filter_meta['total_raw']}, "
        f"filtered_oow={events_filter_meta['filtered_oow']}, kept_in_window={events_filter_meta['kept_in_window']}"
    )

    resolver = q.BaseMapResolver(reconstruct_dir, jp_pack, area=770)
    map_cache = q.MapCache(jp_pack)
    sprite_cache = q.SpriteCache(jp_pack)
    dialogue_anchors = q.load_dialogue_json_anchors(770)
    video_crops = ft.load_video_crops(reconstruct_dir)

    by_scene: dict[str, dict[str, Any]] = {}
    scene_ids = sorted(SCENE_BASE_MAP.keys())
    for i, sid in enumerate(scene_ids, 1):
        sc = dict(video.scenes[sid])
        _set_scene_geometry(state, sc)
        rep, _strips = ft.audit_scene_full_timeline(
            scene=sc,
            area_dir=reconstruct_dir,
            resolver=resolver,
            map_cache=map_cache,
            sprite_cache=sprite_cache,
            video=video,
            dialogue_anchors=dialogue_anchors,
            crops_dir=crops_dir,
            dt=ft.DEFAULT_DT,
            debug=False,
            events_30fps=events_by_scene.get(sid),
            video_crops=video_crops,
        )
        rep["video_source"] = Path(sc["video_file"]).name
        by_scene[sid] = rep
        tl = rep.get("timeline") or {}
        print(
            f"  [Gate3 {i:2d}/{len(scene_ids)}] {sid} -> {rep['status']} "
            f"samples={tl.get('samples_checked', 0)}/{tl.get('samples_total', 0)} "
            f"flags={len(rep.get('discrepancies') or [])} {rep.get('counts_by_type') or {}}"
        )
        for err in rep.get("errors") or []:
            print(f"    ! {err}")

    ordered_scenes = [by_scene[sid] for sid in scene_ids]
    all_discs: list[dict[str, Any]] = []
    for s in ordered_scenes:
        all_discs.extend(s.get("discrepancies") or [])
    all_discs.sort(key=lambda d: (-ft.SEVERITY_RANK.get(d["severity"], 0), -d["priority_score"], d["scene_id"], d["t_start"]))

    by_type: dict[str, int] = {}
    by_sev = {"HIGH": 0, "MEDIUM": 0, "LOW": 0}
    for d in all_discs:
        by_type[d["type"]] = by_type.get(d["type"], 0) + 1
        by_sev[d["severity"]] = by_sev.get(d["severity"], 0) + 1

    patched_ft = {
        "tool": "build/package_770_complete.py --qa-patched",
        "area_id": 770,
        "video_sources": sorted({r["video_source"] for r in ordered_scenes}),
        "events_30fps_filter": events_filter_meta,
        "summary": {
            "scenes_audited": len(ordered_scenes),
            "scenes_pass": sum(1 for r in ordered_scenes if r["status"] == "PASS"),
            "scenes_warn": sum(1 for r in ordered_scenes if r["status"] == "WARN"),
            "scenes_fail": sum(1 for r in ordered_scenes if r["status"] == "FAIL"),
            "total_samples": sum(int((r.get("timeline") or {}).get("samples_total") or 0) for r in ordered_scenes),
            "total_samples_checked": sum(int((r.get("timeline") or {}).get("samples_checked") or 0) for r in ordered_scenes),
            "total_discrepancies": len(all_discs),
            "by_severity": by_sev,
            "by_type": by_type,
        },
        "ranked_discrepancies": all_discs,
        "scenes": ordered_scenes,
    }
    patched_ft_path = qa_ft_dir / "full_timeline_patched_report.json"
    patched_ft_path.write_text(json.dumps(patched_ft, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(f"PATCHED GATE3 summary: {json.dumps(patched_ft['summary'], ensure_ascii=False)}")

    # 4. Build polish_proof_sheet.png (all 25 scenes) + high_crops_sheet.png (top 48 HIGH crops)
    proof_info = build_area_770_polish_proof_sheet(
        g2["results"], g2["video"], by_scene, qa_ft_dir / "polish_proof_sheet.png"
    )
    high_info = build_high_crops_sheet(qa_ft_dir, all_discs, qa_ft_dir / "high_crops_sheet.png")
    print(f"Wrote {proof_info['path']} ({proof_info['shape']}, {proof_info['scenes']} scenes)")
    print(f"Wrote {high_info['path']} (count={high_info['count']})")


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--reconstruct-dir", type=Path, default=OUT_DIR)
    ap.add_argument("--jp-pack", type=Path, default=JP_PACK)
    ap.add_argument("--base-resource-dat", type=Path, default=None)
    ap.add_argument("--base-resource-ndjson", type=Path, default=None)
    ap.add_argument("--base-mission-dat", type=Path, default=None)
    ap.add_argument("--base-mission-ndjson", type=Path, default=None)
    ap.add_argument("--base-manual-txt", type=Path, default=None)
    ap.add_argument("--device", type=str, default="", help="Optional ADB serial for read-only audit (empty = skipped)")
    ap.add_argument("--no-device", action="store_true", help="Skip read-only ADB device audit")
    ap.add_argument("--bundle-dir", type=Path, default=None)
    ap.add_argument("--events-json", type=Path, default=None, help="Optional path to events_30fps.json")
    ap.add_argument(
        "--qa-patched",
        action="store_true",
        help="Run in-memory patched Gate 1/2/3 checks across all 25 scenes and generate polish_proof_sheet.png + high_crops_sheet.png",
    )
    args = ap.parse_args()

    reconstruct_dir: Path = args.reconstruct_dir
    bundle_dir: Path = args.bundle_dir or (reconstruct_dir / "deploy_bundle")
    device = "" if args.no_device else args.device

    # 1. Resolve CUMULATIVE base master files (default: Area 750 deploy_bundle/)
    base_res_dat = resolve_first(
        args.base_resource_dat,
        [BUNDLE_750_DIR / "Ver766_B7LnP2TH.dat"],
        "cumulative base Ver766_B7LnP2TH.dat from 750/deploy_bundle",
    )
    base_res_ndjson = resolve_first(
        args.base_resource_ndjson,
        [BUNDLE_750_DIR / "F_RESOURCE_MAP_MST.ndjson"],
        "cumulative base F_RESOURCE_MAP_MST.ndjson from 750/deploy_bundle",
    )
    base_mis_dat = resolve_first(
        args.base_mission_dat,
        [BUNDLE_750_DIR / "Ver2029_24Eka6wL.dat"],
        "cumulative base Ver2029_24Eka6wL.dat from 750/deploy_bundle",
    )
    base_mis_ndjson = resolve_first(
        args.base_mission_ndjson,
        [BUNDLE_750_DIR / "F_MISSION_MST.ndjson"],
        "cumulative base F_MISSION_MST.ndjson from 750/deploy_bundle",
    )
    base_manual_txt = resolve_first(
        args.base_manual_txt,
        [BUNDLE_750_DIR / "jp_rm_restored_manual.txt"],
        "cumulative base jp_rm_restored_manual.txt from 750/deploy_bundle",
    )

    res_rows = [json.loads(ln) for ln in base_res_ndjson.read_text(encoding="utf-8").splitlines() if ln.strip()]
    res_by_id = {str(r[F.ID_KEY]): r for r in res_rows}
    res_by_fn = {str(r.get(F.FILE_KEY) or ""): str(r[F.ID_KEY]) for r in res_rows}
    mis_rows = [json.loads(ln) for ln in base_mis_ndjson.read_text(encoding="utf-8").splitlines() if ln.strip()]

    # 2. Cross-audit all 25 scenes + 29770100.cpk + global VFX/BGM + CRI + CCTextureCache (incl. 796/775/878/750 check)
    scene_reports, all_bgms, all_bishamon, all_ssbp, tex_audit = audit_scenes_and_custom_map(
        reconstruct_dir, args.jp_pack, res_by_id, res_by_fn
    )

    # 3. Cross-audit F_MISSION_MST (Area 770 story missions vs catalog & all 25 scenes)
    catalog_mids = load_catalog_770_story_missions(CATALOG_PATH)

    bgm_res_ids: dict[str, str] = {}
    for bgm_fn in sorted(all_bgms):
        rid = res_by_fn.get(bgm_fn)
        if not rid:
            raise RuntimeError(f"BGM {bgm_fn} not found in F_RESOURCE_MAP_MST")
        bgm_res_ids[bgm_fn] = rid

    area_770_story = [
        m
        for m in mis_rows
        if str(m.get(MISSION_AREA_KEY)) == "770"
        and str(m.get(MISSION_WAVES_KEY)) == "0"
        and any(x.strip() in SCENE_BASE_MAP for x in str(m.get(MISSION_RES_KEY) or "").split(","))
    ]
    story_mids = sorted([str(m[MISSION_ID_KEY]) for m in area_770_story], key=int)
    if story_mids != catalog_mids:
        raise RuntimeError(f"Area 770 story missions {story_mids} != catalog {catalog_mids}")

    mission_updates: dict[str, dict[str, str]] = {}
    covered_scenes: set[str] = set()
    for m in area_770_story:
        mid = str(m[MISSION_ID_KEY])
        qids = [x.strip() for x in str(m.get(MISSION_RES_KEY) or "").split(",") if x.strip()]
        new_qids = list(qids)
        scene_ids_in_m = [x for x in new_qids if x in SCENE_BASE_MAP]
        want_maps_for_m = [scene_reports[sid]["base_map_id"] for sid in scene_ids_in_m]

        # CRITICAL OVERRIDE for 7700201 (397700201): 242103 -> 242202 (142020200.cpk sm39)
        if mid == "7700201":
            new_qids = ["242202" if x == "242103" else x for x in new_qids]

        # Remove stale map IDs not used by any compiled scene in this mission (e.g., unused 242103 in 7700101)
        if set(want_maps_for_m) == {"297701"}:
            new_qids = [x for x in new_qids if x not in ("242103", "242202")]

        for sid in scene_ids_in_m:
            covered_scenes.add(sid)
            rep = scene_reports[sid]
            want_map = rep["base_map_id"]
            if want_map not in new_qids:
                new_qids.insert(0, want_map)
            for bfn in rep["bgms"]:
                bid = bgm_res_ids[bfn]
                if bid not in new_qids:
                    new_qids.append(bid)
        if new_qids != qids:
            mission_updates[mid] = {MISSION_RES_KEY: ",".join(new_qids)}

    if covered_scenes != set(SCENE_BASE_MAP):
        raise RuntimeError(f"Scene coverage mismatch: {sorted(set(SCENE_BASE_MAP) - covered_scenes)}")

    # 4. Prepare F_RESOURCE_MAP_MST updates for Area 770 (297701 + 25 scenes = 26 rows)
    resource_updates: dict[str, dict[str, str]] = {"297701": {F.FILE_KEY: "29770100.cpk"}}
    for sid in sorted(SCENE_BASE_MAP):
        resource_updates[sid] = {F.FILE_KEY: f"{sid}.cpk"}

    # 5. Stage deploy_bundle/
    cpks_dir = bundle_dir / "cpks"
    deps_dir = bundle_dir / "deps"
    cpks_dir.mkdir(parents=True, exist_ok=True)
    deps_dir.mkdir(parents=True, exist_ok=True)

    staged_cpks: list[dict[str, Any]] = []
    for cpk_name in ["29770100.cpk"] + [f"{sid}.cpk" for sid in sorted(SCENE_BASE_MAP)]:
        src = reconstruct_dir / cpk_name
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

    # Write CUMULATIVE updated masters (all LF-only)
    res_dat_rep = update_encrypted_dat_rows(
        base_res_dat, bundle_dir / "Ver766_B7LnP2TH.dat", F.RESOURCE_TABLE, F.ID_KEY, resource_updates
    )
    res_ndjson_rep = update_ndjson_rows(
        base_res_ndjson, bundle_dir / "F_RESOURCE_MAP_MST.ndjson", F.ID_KEY, resource_updates
    )
    mis_ndjson_rep = update_ndjson_rows(
        base_mis_ndjson, bundle_dir / "F_MISSION_MST.ndjson", MISSION_ID_KEY, mission_updates
    )
    mis_dat_rep = update_encrypted_dat_rows(
        base_mis_dat, bundle_dir / "Ver2029_24Eka6wL.dat", MISSION_TABLE, MISSION_ID_KEY, mission_updates
    )

    # 6. Build CUMULATIVE jp_rm_restored_manual.txt (preserve 796/866 + 775 + 878 + 750 + add Area 770)
    has_all, existing_ids_list = read_manual_ids(base_manual_txt)
    existing_ids = set(existing_ids_list)
    overlap = sorted(existing_ids & set(story_mids), key=int)
    if overlap:
        raise RuntimeError(f"Unexpected overlap between existing manual IDs and 770 IDs: {overlap}")
    merged_ids = sorted(existing_ids | set(story_mids), key=int)
    manual_lines = (["ALL"] if has_all else []) + merged_ids
    manual_path = bundle_dir / "jp_rm_restored_manual.txt"
    manual_path.write_bytes(("\n".join(manual_lines) + "\n").encode("utf-8"))
    manual_md5, manual_sha = hashes_file(manual_path)

    # 7. Verify cumulative preservation & zero duplicates/conflicts
    cum_verify = verify_cumulative_preservation(
        bundle_dir / "F_RESOURCE_MAP_MST.ndjson",
        bundle_dir / "Ver766_B7LnP2TH.dat",
        bundle_dir / "F_MISSION_MST.ndjson",
        bundle_dir / "Ver2029_24Eka6wL.dat",
        merged_ids,
        story_mids,
    )

    # 8. Optional read-only device dependency audit (skipped unless --device explicitly set)
    dep_base_maps = [fn for mid, fn in BASE_MAP_CPK_NAMES.items() if mid != "297701"]
    dep_files = sorted(set(dep_base_maps) | set(GLOBAL_VFX_CPKS) | set(AREA_MAP_CPKS) | set(all_bgms))
    device_presence = check_device_files_readonly(device, dep_files) if device else {}
    missing_on_device = [fn for fn in dep_files if device and not device_presence.get(fn, False)]
    staged_deps: list[dict[str, Any]] = []
    for fn in missing_on_device:
        src = args.jp_pack / fn
        if not src.is_file():
            raise FileNotFoundError(f"Missing dependency {fn} in JP pack {args.jp_pack}")
        dst = deps_dir / fn
        shutil.copy2(src, dst)
        d_md5, d_sha = hashes_file(dst)
        staged_deps.append({
            "name": fn,
            "size": dst.stat().st_size,
            "md5": d_md5,
            "sha256": d_sha,
            "target_device_path": f"{DEVICE_FILES_DIR}/{fn}",
        })

    if device:
        device_audit = {
            "device": device,
            "skipped": False,
            "checked_count": len(dep_files),
            "present_count": sum(1 for v in device_presence.values() if v),
            "missing_on_device": missing_on_device,
            "staged_deps": staged_deps,
        }
    else:
        device_audit = {
            "device": None,
            "skipped": True,
            "checked_count": 0,
            "present_count": None,
            "missing_on_device": [],
            "staged_deps": [],
            "required_dependencies": dep_files,
        }

    # 9. Check area_resource_cpk.json & jp_compat._SCENE_MAP_OVERRIDES
    arc_path = ROOT / "build" / "engine_overlay" / "area_resource_cpk.json"
    arc_doc = json.loads(arc_path.read_text(encoding="utf-8"))
    area_cpk_check = {
        "770": arc_doc.get("areas", {}).get("770"),
        "update_needed": False,
        "note": "Area 770 map CPK already wired in area_resource_cpk.json; mission scenes/maps use F_MISSION_MST + F_RESOURCE_MAP_MST.",
    }
    engine_ovr_missing = {
        k: v
        for k, v in REQUIRED_ENGINE_SCENE_MAP_OVERRIDES.items()
        if g1._SCENE_MAP_OVERRIDES.get(k) != v
    }

    # 10. Write deploy_manifest.json (total 31 synced files = 26 CPKs + 5 cumulative metadata files)
    custom_md5, custom_sha = hashes_file(reconstruct_dir / "29770100.cpk")
    synced_files = [
        {"local_rel_path": f"cpks/{c['name']}", "type": "cpk", **c}
        for c in staged_cpks
    ] + [
        {
            "local_rel_path": "Ver766_B7LnP2TH.dat",
            "name": "Ver766_B7LnP2TH.dat",
            "type": "master_dat",
            "size": res_dat_rep["size"],
            "md5": res_dat_rep["md5"],
            "sha256": res_dat_rep["sha256"],
            "target_device_path": f"{DEVICE_FILES_DIR}/Ver766_B7LnP2TH.dat",
        },
        {
            "local_rel_path": "F_RESOURCE_MAP_MST.ndjson",
            "name": "F_RESOURCE_MAP_MST.ndjson",
            "type": "master_ndjson",
            "size": res_ndjson_rep["size"],
            "md5": res_ndjson_rep["md5"],
            "sha256": res_ndjson_rep["sha256"],
            "target_device_path": f"{DEVICE_MST_DIR}/F_RESOURCE_MAP_MST.ndjson",
        },
        {
            "local_rel_path": "Ver2029_24Eka6wL.dat",
            "name": "Ver2029_24Eka6wL.dat",
            "type": "master_dat",
            "size": mis_dat_rep["size"],
            "md5": mis_dat_rep["md5"],
            "sha256": mis_dat_rep["sha256"],
            "target_device_path": f"{DEVICE_FILES_DIR}/Ver2029_24Eka6wL.dat",
        },
        {
            "local_rel_path": "F_MISSION_MST.ndjson",
            "name": "F_MISSION_MST.ndjson",
            "type": "master_ndjson",
            "size": mis_ndjson_rep["size"],
            "md5": mis_ndjson_rep["md5"],
            "sha256": mis_ndjson_rep["sha256"],
            "target_device_path": f"{DEVICE_MST_DIR}/F_MISSION_MST.ndjson",
        },
        {
            "local_rel_path": "jp_rm_restored_manual.txt",
            "name": "jp_rm_restored_manual.txt",
            "type": "manual_list",
            "size": manual_path.stat().st_size,
            "md5": manual_md5,
            "sha256": manual_sha,
            "target_device_path": f"{DEVICE_EXVIUS_DIR}/jp_rm_restored_manual.txt",
        },
    ]

    manifest = {
        "area_ids": [770],
        "stages_included": [1, 2, 3, 4, 5, 6, 7, 8],
        "cumulative_areas_included": [796, 866, 775, 878, 750, 770],
        "area_title_ko": "음모의 대관식",
        "total_synced_files_count": len(synced_files),
        "synced_files": synced_files,
        "reconstructed_cpks_count": len(staged_cpks),
        "reconstructed_cpks": staged_cpks,
        "custom_map_cpk": {
            "name": "29770100.cpk",
            "size": (reconstruct_dir / "29770100.cpk").stat().st_size,
            "md5": custom_md5,
            "sha256": custom_sha,
            **tex_audit["custom_map_cri"],
        },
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
            "missing_in_current_repo_overlay": engine_ovr_missing,
        },
        "masters": {
            "Ver766_B7LnP2TH.dat": {
                **res_dat_rep,
                "target_device_path": f"{DEVICE_FILES_DIR}/Ver766_B7LnP2TH.dat",
            },
            "F_RESOURCE_MAP_MST.ndjson": {
                **res_ndjson_rep,
                "target_device_path": f"{DEVICE_MST_DIR}/F_RESOURCE_MAP_MST.ndjson",
            },
            "Ver2029_24Eka6wL.dat": {
                **mis_dat_rep,
                "target_device_path": f"{DEVICE_FILES_DIR}/Ver2029_24Eka6wL.dat",
            },
            "F_MISSION_MST.ndjson": {
                **mis_ndjson_rep,
                "target_device_path": f"{DEVICE_MST_DIR}/F_MISSION_MST.ndjson",
            },
            "jp_rm_restored_manual.txt": {
                "base": str(base_manual_txt),
                "out": str(manual_path),
                "size": manual_path.stat().st_size,
                "md5": manual_md5,
                "sha256": manual_sha,
                "existing_796_775_878_750_entries_count": len(existing_ids),
                "added_770_entries_count": len(story_mids),
                "total_ids": len(merged_ids),
                "has_all": has_all,
                "ids": merged_ids,
                "target_device_path": f"{DEVICE_EXVIUS_DIR}/jp_rm_restored_manual.txt",
            },
        },
        "area_resource_cpk_check": area_cpk_check,
    }
    manifest_text = json.dumps(manifest, ensure_ascii=False, indent=2) + "\n"
    manifest_bundle_path = bundle_dir / "deploy_manifest.json"
    manifest_bundle_path.write_text(manifest_text, encoding="utf-8")

    print(f"PASS: {len(staged_cpks)} CPKs staged -> {cpks_dir} (total synced files={len(synced_files)})")
    print(f"PASS: CRI Sorted=1 & TOC/ITOC bijection=True for all {len(staged_cpks)} CPKs")
    print(f"PASS: CCTextureCache global collisions = {tex_audit['global_collision_count']} ({tex_audit['pngs_scanned_770']} PNGs, 0 cross-area overlaps vs 796/775/878/750)")
    print(f"PASS: Ver766_B7LnP2TH.dat ({res_dat_rep['rows']} rows, {res_dat_rep['updated_count']} updated, md5={res_dat_rep['md5']}, size={res_dat_rep['size']})")
    print(f"PASS: F_RESOURCE_MAP_MST.ndjson ({res_ndjson_rep['rows']} rows, {res_ndjson_rep['updated_count']} updated, md5={res_ndjson_rep['md5']})")
    print(f"PASS: Ver2029_24Eka6wL.dat ({mis_dat_rep['rows']} rows, {mis_dat_rep['updated_count']} updated, md5={mis_dat_rep['md5']}, size={mis_dat_rep['size']})")
    print(f"PASS: F_MISSION_MST.ndjson ({mis_ndjson_rep['rows']} rows, {mis_ndjson_rep['updated_count']} updated, md5={mis_ndjson_rep['md5']})")
    print(f"PASS: jp_rm_restored_manual.txt ({len(existing_ids)} prior + {len(story_mids)} 770 = {len(merged_ids)} mission IDs, md5={manual_md5})")
    print(f"PASS: Cumulative preservation verified: {json.dumps(cum_verify, ensure_ascii=False)}")
    print(f"PASS: deploy_manifest.json -> {manifest_bundle_path}")

    if args.qa_patched:
        run_patched_qa_suite(reconstruct_dir, bundle_dir, args.jp_pack, scene_reports, story_mids, args.events_json)


if __name__ == "__main__":
    main()
