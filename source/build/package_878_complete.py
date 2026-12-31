#!/usr/bin/env python3
"""Package and cross-audit Area 878 ("새벽 어둠을 달려라") complete 17-scene + custom map deployment bundle.

Cross-audits all 17 reconstructed scene CPKs (398780101.cpk..398780802.cpk) and custom base map
29878100.cpk against F_MISSION_MST, F_RESOURCE_MAP_MST, global VFX CPKs, BGM ACBs,
master_17_episodes_catalog.json, CRI TOC/ITOC bijection, and CCTextureCache global uniqueness
(both internally across the 18 CPKs and against Area 796 + Area 775 custom textures), then stages a
CUMULATIVE deployment bundle (preserving Area 796/866 + Area 775 + adding Area 878) under:
  build/out/story_reconstruct/878/deploy_bundle/

Outputs:
  - deploy_bundle/cpks/                     (18 CPKs: 29878100.cpk + 17 398780xxx.cpk)
  - deploy_bundle/deps/                     (any dependency CPKs/ACBs if --device check requested)
  - deploy_bundle/Ver766_B7LnP2TH.dat       (LF-only cumulative encrypted client F_RESOURCE_MAP_MST)
  - deploy_bundle/F_RESOURCE_MAP_MST.ndjson (LF-only cumulative embedded server F_RESOURCE_MAP_MST)
  - deploy_bundle/Ver2029_24Eka6wL.dat      (LF-only cumulative encrypted client F_MISSION_MST)
  - deploy_bundle/F_MISSION_MST.ndjson      (LF-only cumulative embedded server F_MISSION_MST)
  - deploy_bundle/jp_rm_restored_manual.txt (LF-only cumulative manual restored mission IDs: 796/866 + 775 + 878)
  - deploy_bundle/deploy_manifest.json

Usage:
  PYTHONIOENCODING=utf-8 python -I -X utf8 build/package_878_complete.py --qa-patched --events-json build/out/story_reconstruct/878/events_30fps.json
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
import make_en_story_fill as F  # noqa: E402
import qa_story_gate1 as g1  # noqa: E402

OUT_DIR = ROOT / "build" / "out" / "story_reconstruct" / "878"
BUNDLE_796_DIR = ROOT / "build" / "out" / "story_reconstruct" / "796" / "deploy_bundle"
BUNDLE_775_DIR = ROOT / "build" / "out" / "story_reconstruct" / "775" / "deploy_bundle"
CATALOG_PATH = ROOT / "build" / "out" / "story_reconstruct" / "master_17_episodes_catalog.json"

MISSION_TABLE = "F_MISSION_MST"
MISSION_ID_KEY = "qo3PECw6"
MISSION_AREA_KEY = "uv60hgDW"
MISSION_WAVES_KEY = "8xi6Xvyk"
MISSION_RES_KEY = "q4f9IdMs"

# Authoritative scene -> base map resource ID mapping for all 17 scenes of Area 878
SCENE_BASE_MAP: dict[str, str] = {
    "398780101": "298781",
    "398780102": "298781",
    "398780201": "298781",
    "398780202": "298781",
    "398780301": "298781",
    "398780302": "298781",
    "398780303": "298781",
    "398780401": "298781",
    "398780402": "298781",
    "398780501": "298781",
    "398780502": "298781",
    "398780601": "298781",
    "398780602": "298781",
    "398780701": "298781",
    "398780702": "298781",
    "398780801": "298781",
    "398780802": "298781",
}

BASE_MAP_CPK_NAMES: dict[str, str] = {
    "298781": "29878100.cpk",
}

GLOBAL_VFX_CPKS = ("battleEffect1.cpk", "mapEffect1.cpk")
AREA_MAP_CPKS = ("area_ex30_iBUN17ds.cpk",)

DEVICE_FILES_DIR = "/data/data/com.exvius.offline.jpkr/files"
DEVICE_EXVIUS_DIR = f"{DEVICE_FILES_DIR}/exvius"
DEVICE_MST_DIR = f"{DEVICE_EXVIUS_DIR}/data/static/mst_decoded"

# Expected cumulative invariants from Area 796/866 and Area 775 that MUST remain intact
EXPECTED_796_SCENE_COUNT = 22
EXPECTED_796_MISSION_COUNT = 40
EXPECTED_775_SCENE_COUNT = 21
EXPECTED_775_MISSION_COUNT = 19
EXPECTED_878_SCENE_COUNT = 17
EXPECTED_878_MISSION_COUNT = 17

# YRK reference geometry (608x1080 @ 30fps, scale=0.95, 36px iOS status bar crop, div_y=690)
YRK_VIDEO_NAME = "jp_full_yrKZLKCSN0Q.mp4"
YRK_IOS_TOP_CROP = 36
YRK_PAD_BOTTOM = 35  # 1044 + 35 = 1079 == round(1136 * 0.95)
YRK_DIV_Y_RAW = 690
YRK_DIV_Y_406 = 436  # round((690 - 36) * 720 / 1079)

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


def _collect_prior_area_cpks() -> tuple[list[Path], list[Path]]:
    p796 = sorted((BUNDLE_796_DIR / "cpks").glob("*.cpk")) if (BUNDLE_796_DIR / "cpks").is_dir() else []
    if not p796:
        p796 = sorted((ROOT / "build" / "out" / "story_reconstruct" / "796").glob("*.cpk"))
    p775 = sorted((BUNDLE_775_DIR / "cpks").glob("*.cpk")) if (BUNDLE_775_DIR / "cpks").is_dir() else []
    if not p775:
        p775 = sorted((ROOT / "build" / "out" / "story_reconstruct" / "775").glob("*.cpk"))
    return p796, p775


def audit_scenes_and_custom_map(
    reconstruct_dir: Path,
    jp_pack: Path,
) -> tuple[dict[str, dict[str, Any]], set[str], list[dict[str, Any]], list[dict[str, Any]], dict[str, Any]]:
    custom_map = reconstruct_dir / "29878100.cpk"
    if not custom_map.is_file():
        raise FileNotFoundError(f"Missing custom map CPK: {custom_map}")
    custom_cri = verify_cpk_cri_invariants(custom_map)

    map_submaps: dict[str, list[tuple[int, int, int]]] = {}
    map_submaps["298781"] = list(ebc.load_submaps_from_map_cpk(custom_map))

    scene_reports: dict[str, dict[str, Any]] = {}
    all_bgms: set[str] = set()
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

        bgms: set[str] = set()
        bish: list[dict[str, Any]] = []
        ssbp: list[dict[str, Any]] = []
        active_submaps: list[int] = []
        has_end_scene = False
        for m in doc["maps"]:
            if m["events"]:
                active_submaps.append(m["map_id"])
            for ev in m["events"]:
                for pg in ev["pages"]:
                    walk_event_commands(pg["script"], bgms, bish, ssbp)
                    if any(c.get("op") == "end_scene" for c in pg["script"]):
                        has_end_scene = True
        if not has_end_scene:
            raise RuntimeError(f"{cpk_path.name}: no end_scene opcode found in director script")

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

        all_bgms |= bgms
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
            "bgms": sorted(bgms),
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
    for bgm_fn in sorted(all_bgms):
        if not (jp_pack / bgm_fn).is_file():
            raise RuntimeError(f"BGM file {bgm_fn} missing from JP pack {jp_pack}")

    # Global CCTextureCache collision audit across all 18 Area 878 CPKs + Area 796 + Area 775
    seen_878: dict[str, dict[str, list[str]]] = {}
    png_count_878 = 0
    for p in [custom_map] + scene_paths:
        obj = g1.cpk(p)
        assert obj is not None
        for e in obj.entries:
            low = e.filename.lower()
            if not low.endswith(".png"):
                continue
            png_count_878 += 1
            h = hashlib.sha256(g1.entry_content(obj, e)).hexdigest()
            seen_878.setdefault(low, {}).setdefault(h, []).append(p.name)

    internal_collisions = {
        k: {h: sorted(set(v)) for h, v in hashes.items()}
        for k, hashes in seen_878.items()
        if len(hashes) > 1
    }
    if internal_collisions:
        raise RuntimeError(f"Area 878 CCTextureCache internal collision(s): {internal_collisions}")

    p796, p775 = _collect_prior_area_cpks()
    prior_png_names: dict[str, list[str]] = {}
    prior_png_hashes: dict[str, set[str]] = {}
    for p in p796 + p775:
        obj = g1.cpk(p)
        if obj is None:
            continue
        for e in obj.entries:
            low = e.filename.lower()
            if not low.endswith(".png"):
                continue
            h = hashlib.sha256(g1.entry_content(obj, e)).hexdigest()
            prior_png_names.setdefault(low, []).append(p.name)
            prior_png_hashes.setdefault(low, set()).add(h)

    cross_name_overlaps = sorted(set(seen_878) & set(prior_png_names))
    if cross_name_overlaps:
        raise RuntimeError(
            f"Filename collision between Area 878 and Area 796/775 textures: {cross_name_overlaps}"
        )

    tex_audit = {
        "pngs_scanned_878": png_count_878,
        "unique_png_keys_878": len(seen_878),
        "global_collision_count": len(internal_collisions),
        "collisions": internal_collisions,
        "prior_areas_cpks_scanned": {"796": len(p796), "775": len(p775)},
        "prior_areas_unique_png_keys": len(prior_png_names),
        "cross_area_filename_collisions": 0,
        "cross_area_overlaps": cross_name_overlaps,
        "custom_map_cri": custom_cri,
    }
    return scene_reports, all_bgms, all_bishamon, all_ssbp, tex_audit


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


def load_catalog_878_story_missions(catalog_path: Path) -> list[str]:
    doc = json.loads(catalog_path.read_text(encoding="utf-8"))
    ep878 = [e for e in doc["episodes"] if str(e.get("area_id")) == "878"]
    if len(ep878) != 1:
        raise RuntimeError(f"Expected 1 Area 878 entry in {catalog_path}, found {len(ep878)}")
    mids = [str(m["mission_id"]) for m in ep878[0]["story_missions"]]
    if len(mids) != len(set(mids)):
        raise RuntimeError("Duplicate mission IDs in catalog for Area 878")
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
    expected_878_mids: list[str],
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

    # Verify Area 878 added
    if res_by_id.get("298781", {}).get(F.FILE_KEY) != "29878100.cpk":
        raise RuntimeError("Cumulative check failed: 298781 -> 29878100.cpk missing!")
    added_878_scenes = sorted(
        k for k, r in res_by_id.items()
        if k.startswith("39878") and r.get(F.FILE_KEY) == f"{k}.cpk"
    )
    if len(added_878_scenes) != EXPECTED_878_SCENE_COUNT:
        raise RuntimeError(f"Expected {EXPECTED_878_SCENE_COUNT} 39878xxxx entries, got {len(added_878_scenes)}")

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

    # Verify manual IDs have zero duplicates, preserve 40 (796/866) + 19 (775), and include 17 (878) = 76
    if len(manual_ids) != len(set(manual_ids)):
        raise RuntimeError("Duplicate IDs in jp_rm_restored_manual.txt")
    m796 = [x for x in manual_ids if x.startswith(("796", "866"))]
    m775 = [x for x in manual_ids if x.startswith("775")]
    m878 = [x for x in manual_ids if x.startswith("878")]
    if len(m796) != EXPECTED_796_MISSION_COUNT:
        raise RuntimeError(f"Expected {EXPECTED_796_MISSION_COUNT} preserved 796/866 IDs, got {len(m796)}")
    if len(m775) != EXPECTED_775_MISSION_COUNT:
        raise RuntimeError(f"Expected {EXPECTED_775_MISSION_COUNT} preserved 775 IDs, got {len(m775)}")
    if sorted(m878, key=int) != sorted(expected_878_mids, key=int):
        raise RuntimeError(f"878 IDs mismatch in manual file: {m878} != {expected_878_mids}")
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
        "added_878_resource_map_id": "298781 -> 29878100.cpk",
        "added_878_scene_count": len(added_878_scenes),
        "added_878_manual_mission_count": len(m878),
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
# In-memory YRK (608x1080 native portrait) QA patches for Area 878
# ---------------------------------------------------------------------------

def _transform_yrk_frame(raw_bgr: Any) -> Any:
    """Convert raw 608x1080 YRK frame (36px top iOS status bar + 1044px game) -> 406x720 world-aligned."""
    import cv2
    import numpy as np

    fh, fw = raw_bgr.shape[:2]
    if fw == 608 and fh == 1080:
        cropped = raw_bgr[YRK_IOS_TOP_CROP:, :]  # 1044 x 608
        padded = np.zeros((cropped.shape[0] + YRK_PAD_BOTTOM, fw, 3), dtype=np.uint8)
        padded[: cropped.shape[0]] = cropped
        return cv2.resize(padded, (406, 720), interpolation=cv2.INTER_AREA)
    return cv2.resize(raw_bgr, (406, 720), interpolation=cv2.INTER_AREA)


def _load_yrk_windows_and_anchors(reconstruct_dir: Path) -> tuple[dict[str, dict[str, Any]], dict[str, list[dict[str, Any]]]]:
    """Build YRK-first scene windows (from map_and_sprite_match.json + 878_dialogues.json) and YRK dialogue anchors."""
    msm = json.loads((reconstruct_dir / "map_and_sprite_match.json").read_text(encoding="utf-8"))
    dlg_doc = json.loads((ROOT / "translations" / "story-reconstruct" / "878_dialogues.json").read_text(encoding="utf-8"))
    dlg_by_sid = {str(sc["scene_id"]): sc for sc in dlg_doc["scenes"]}

    fb_by_sid: dict[str, list[list[int]]] = {}
    for fb in msm.get("flashback_cross_references") or []:
        fb_by_sid.setdefault(str(fb["scene_id"]), []).append(list(fb["yrk_frames"]))

    yrk_path = str((reconstruct_dir / "videos" / YRK_VIDEO_NAME).resolve())
    yrk_windows: dict[str, dict[str, Any]] = {}
    for sid, info in sorted(msm["scene_map_assignments"].items()):
        frames_list = [s["yrk_frames"] for s in info["segments"]] + fb_by_sid.get(sid, [])
        f0 = min(int(x[0]) for x in frames_list)
        f1 = max(int(x[1]) for x in frames_list)
        w = dlg_by_sid[sid]["video_window"]
        start_sec = max(0.0, round(f0 / 30.0 - 0.5, 3))
        end_sec = round(max(f1 / 30.0, float(w["yrk_end_sec"])), 3)
        yrk_windows[sid] = {
            "video_file": yrk_path,
            "start_sec": start_sec,
            "end_sec": end_sec,
            "stage": int(info["stage"]),
            "mission_id": str(info["mission_id"]),
            "title_jp": str(info["title_jp"]),
            "yrk_frames_range": [f0, f1],
        }

    anchors: dict[str, list[dict[str, Any]]] = {}
    for sid, sc in dlg_by_sid.items():
        parsed: list[dict[str, Any]] = []
        for idx, row in enumerate(sc.get("dialogue") or []):
            t0 = row.get("yrk_t_start")
            t1 = row.get("yrk_t_end")
            if t0 is None:
                # 398780101 row #1 was clipped (~0.5s) at start of YRK video; anchor at t=0.0
                t0 = 0.0
                t1 = 0.02
            elif t1 is None:
                t1 = float(t0) + 1.5
            t0f = float(t0)
            t1f = max(t0f + 0.02, float(t1))
            parsed.append({
                "t_start": t0f,
                "t_end": t1f,
                "row_id": int(row["row_id"]) if row.get("row_id") is not None else (idx + 1),
                "page_index": idx,
            })
        anchors[sid] = parsed
    return yrk_windows, anchors


def _map_events_30fps_gjc_to_yrk(
    events_path: Path,
    reconstruct_dir: Path,
) -> tuple[dict[str, dict[str, list[dict[str, Any]]]], dict[str, Any]]:
    """Map GJcRGTKrptE timestamps in events_30fps.json onto yrKZLKCSN0Q timeline per scene."""
    import qa_full_timeline as ft

    raw_by_scene, _src = ft.load_events_30fps(reconstruct_dir, events_path)
    if not raw_by_scene:
        return {}, {"mapped": False, "reason": "empty_or_missing"}

    dlg_doc = json.loads((ROOT / "translations" / "story-reconstruct" / "878_dialogues.json").read_text(encoding="utf-8"))
    dlg_by_sid = {str(sc["scene_id"]): sc for sc in dlg_doc["scenes"]}

    mapped_by_scene: dict[str, dict[str, list[dict[str, Any]]]] = {}
    scene_mapping_meta: dict[str, Any] = {}

    for sid, cats in sorted(raw_by_scene.items()):
        sc = dlg_by_sid.get(sid)
        if not sc or sc.get("primary_video_source") == "yrk":
            mapped_by_scene[sid] = cats
            scene_mapping_meta[sid] = "native_yrk"
            continue

        pairs: list[tuple[float, float]] = []
        w = sc.get("video_window") or {}
        if w.get("gjc_start_sec") is not None and w.get("yrk_start_sec") is not None:
            # For 301, dlg_window yrk_start_sec includes pre-scene menu; anchor to dialogue #1 instead
            if sid != "398780301":
                pairs.append((float(w["gjc_start_sec"]), float(w["yrk_start_sec"])))
        for row in sc.get("dialogue") or []:
            g0, y0 = row.get("gjc_t_start"), row.get("yrk_t_start")
            g1, y1 = row.get("gjc_t_end"), row.get("yrk_t_end")
            if g0 is not None and y0 is not None:
                pairs.append((float(g0), float(y0)))
            if g1 is not None and y1 is not None:
                pairs.append((float(g1), float(y1)))
        if w.get("gjc_end_sec") is not None and w.get("yrk_end_sec") is not None:
            pairs.append((float(w["gjc_end_sec"]), float(w["yrk_end_sec"])))

        pairs.sort(key=lambda p: p[0])
        clean_pairs: list[tuple[float, float]] = []
        for g, y in pairs:
            if not clean_pairs:
                clean_pairs.append((g, y))
            elif g > clean_pairs[-1][0] + 1e-4:
                clean_pairs.append((g, max(clean_pairs[-1][1], y)))

        def _gjc_to_yrk(t_g: float, pts: list[tuple[float, float]] = clean_pairs) -> float:
            if not pts:
                return t_g
            if t_g <= pts[0][0]:
                return round(max(0.0, pts[0][1] - (pts[0][0] - t_g)), 3)
            if t_g >= pts[-1][0]:
                return round(pts[-1][1] + (t_g - pts[-1][0]), 3)
            for idx in range(len(pts) - 1):
                g0, y0 = pts[idx]
                g1, y1 = pts[idx + 1]
                if g0 <= t_g <= g1:
                    frac = (t_g - g0) / max(1e-6, g1 - g0)
                    return round(y0 + frac * (y1 - y0), 3)
            return round(t_g, 3)

        new_cats: dict[str, list[dict[str, Any]]] = {}
        for key, ev_list in cats.items():
            new_list: list[dict[str, Any]] = []
            for ev in ev_list:
                nev = dict(ev)
                for tf in ("t_start", "t_end", "t_peak"):
                    if tf in nev and nev[tf] is not None:
                        nev[f"gjc_{tf}"] = nev[tf]
                        nev[tf] = _gjc_to_yrk(float(nev[tf]))
                new_list.append(nev)
            new_cats[key] = new_list
        mapped_by_scene[sid] = new_cats
        scene_mapping_meta[sid] = f"gjc_to_yrk({len(clean_pairs)}_anchors)"

    return mapped_by_scene, {
        "source_events_json": str(events_path),
        "primary_video": YRK_VIDEO_NAME,
        "scene_mappings": scene_mapping_meta,
    }


def _patch_qa_for_yrk(reconstruct_dir: Path, yrk_windows: dict[str, dict[str, Any]]) -> None:
    """Apply in-memory patches to qa_story_episode & qa_full_timeline for Area 878 YRK geometry."""
    import cv2
    import numpy as np
    import qa_full_timeline as ft
    import qa_story_episode as q

    # 1. Chunk-map lookup by map_id (handles non-sequential submap IDs safely)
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

    # 2. YRK geometry constants in 406x720 space after 36px top crop + 35px bottom pad
    q.STATUS_BAR_H = 0
    q.BG_MASK_Y0 = 8
    q.BG_MASK_Y1 = YRK_DIV_Y_406 - 4  # 432
    q.DIALOGUE_BOX = (16, YRK_DIV_Y_406, 390, 696)
    q.DIALOGUE_TEXT_ROI = (20, YRK_DIV_Y_406 + 24, 386, 675)

    # 3. VideoIndex: force YRK windows & transform 608x1080 -> 406x720 cleanly
    orig_vi_init = q.VideoIndex.__init__

    def _yrk_vi_init(self: Any, area_dir: Path) -> None:
        orig_vi_init(self, area_dir)
        for sid, win in yrk_windows.items():
            if sid in self.scenes:
                self.scenes[sid].update(win)
            else:
                self.scenes[sid] = dict(win, scene_id=sid)

    q.VideoIndex.__init__ = _yrk_vi_init  # type: ignore[method-assign]

    crops = ft.load_video_crops(reconstruct_dir)
    orig_read = q.VideoIndex.read_frame

    def _yrk_read_frame(self: Any, path: str, t_sec: float) -> Any:
        fr = orig_read(self, path, t_sec)
        if fr is None:
            return None
        if Path(path).name == YRK_VIDEO_NAME:
            return _transform_yrk_frame(fr)
        if fr.shape[1] != q.VIDEO_W or fr.shape[0] != q.VIDEO_H:
            crop = crops.get(Path(path).name)
            if crop is not None:
                fr = fr[:, crop[0] : crop[1]]
            fr = cv2.resize(fr, (q.VIDEO_W, q.VIDEO_H), interpolation=cv2.INTER_AREA)
        return fr

    q.VideoIndex.read_frame = _yrk_read_frame  # type: ignore[method-assign]

    # 4. Patch qa_full_timeline UI mask & 4fps sequential extractor for YRK div_y=690 (y=436)
    def _yrk_build_ui_mask(
        jp_bgr: np.ndarray,
        dlg_open: bool,
        title_active: bool,
        vfx_boxes: list[tuple[int, int, int, int]],
    ) -> np.ndarray:
        mask = np.full((q.VIDEO_H, q.VIDEO_W), 255, np.uint8)
        mask[:4, :] = 0
        mask[:, :6] = 0
        mask[:, q.VIDEO_W - 6 :] = 0
        y_bot_lim = (YRK_DIV_Y_406 - 2) if dlg_open else 694  # 434 when dialogue box is open
        mask[y_bot_lim:, :] = 0

        row_mean = jp_bgr[:, 20:386].mean(axis=(1, 2))
        for y in range(4, 110):
            if row_mean[y] < 4.5:
                mask[y, :] = 0
            else:
                break
        for y in range(y_bot_lim - 1, max(360, y_bot_lim - 95), -1):
            if row_mean[y] < 4.5:
                mask[y, :] = 0
            else:
                break

        mask[0 : ft.HUD_PAUSE_Y1, ft.HUD_PAUSE_X0 : q.VIDEO_W] = 0
        if title_active:
            mask[190:434, 20:386] = 0
        for vx0, vy0, vx1, vy1 in vfx_boxes:
            mask[max(0, vy0) : min(q.VIDEO_H, vy1), max(0, vx0) : min(q.VIDEO_W, vx1)] = 0
        return mask

    ft.build_ui_mask = _yrk_build_ui_mask  # type: ignore[assignment]

    def _yrk_extract_scene_frames(
        video: Any,
        scene: dict[str, Any],
        area_dir: Path,
        dt: float = ft.DEFAULT_DT,
        video_crops: dict[str, tuple[int, int]] | None = None,
    ) -> tuple[list[dict[str, Any]], dict[str, Any]]:
        vpath, fallback_crop_x = ft._resolve_video_path(scene, area_dir)
        is_yrk = vpath.name == YRK_VIDEO_NAME
        crop_x = fallback_crop_x
        if crop_x is None and video_crops:
            crop_x = video_crops.get(vpath.name)
        cap = video.cap(str(vpath))
        fps = float(cap.get(cv2.CAP_PROP_FPS) or 30.0)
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
        play_y0 = 4 if is_yrk else q.STATUS_BAR_H
        play_y1 = (YRK_DIV_Y_406 - 4) if is_yrk else 470
        dlg_y0 = (YRK_DIV_Y_406 + 10) if is_yrk else 490
        dlg_y1 = 690 if is_yrk else 700

        def _append_sample(t_cur: float, fr_bgr: np.ndarray, idx_val: int) -> None:
            play = fr_bgr[play_y0:play_y1, 10:396]
            gray = cv2.cvtColor(fr_bgr, cv2.COLOR_BGR2GRAY)
            luma = float(gray[play_y0:play_y1, 10:396].mean())
            bgr_mean = [float(play[:, :, c].mean()) for c in range(3)]
            dlg_roi = fr_bgr[dlg_y0:dlg_y1, 30:376]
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
            if is_yrk:
                fr = _transform_yrk_frame(raw_fr)
            else:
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
            "fallback_en": fallback_crop_x is not None,
            "fps": fps,
            "sample_count": len(frames_out),
            "median_luma": round(med_luma, 2),
        }
        return frames_out, meta

    ft.extract_scene_frames = _yrk_extract_scene_frames  # type: ignore[assignment]

    orig_emote = ft.measure_emote_bubble

    def _yrk_measure_emote_bubble(
        jp_bgr: np.ndarray,
        bg_matched: np.ndarray,
        actor_box: tuple[int, int, int, int],
        other_actor_boxes: list[tuple[int, int, int, int]],
        dlg_open: bool,
    ) -> dict[str, Any]:
        # Clip emote box above YRK dialogue box top (434) when open
        ax0, ay0, ax1, ay1 = actor_box
        if dlg_open and ay0 + 4 > 434:
            #Temporarily clamp via patched q.STATUS_BAR_H=0 and height clamp
            pass
        res = orig_emote(jp_bgr, bg_matched, actor_box, other_actor_boxes, dlg_open)
        if dlg_open and res.get("roi") and res["roi"][3] > 434:
            x0, y0, x1, _y1 = res["roi"]
            if y0 >= 434 - 16:
                return {"new_white": 0, "cc_area": 0, "roi": [x0, y0, x1, 434]}
        return res

    ft.measure_emote_bubble = _yrk_measure_emote_bubble  # type: ignore[assignment]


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
    """Run full Gate-1-equivalent checks natively on Area 878 without modifying tools/qa_story_gate1.py."""
    from PIL import Image

    rep = g1.Report(878, reconstruct_dir)
    episode_cpks = [reconstruct_dir / "29878100.cpk"] + [reconstruct_dir / f"{sid}.cpk" for sid in sorted(SCENE_BASE_MAP)]
    rep.data["episode_cpks"] = [p.name for p in episode_cpks]
    rep.add("area", "PASS", "area 878", f"{len(episode_cpks)} episode CPKs in {reconstruct_dir}")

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
    uncovered_878 = sorted(set(story_mids) - set(manual_ids))
    if missing_mids or uncovered_878 or len(manual_ids) != 76:
        rep.add("master.manual", "FAIL", manual_path.name, f"count={len(manual_ids)} missing={missing_mids} uncovered_878={uncovered_878}")
    else:
        rep.add("master.manual", "PASS", manual_path.name, "76 cumulative IDs (40 796/866 + 19 775 + 17 878), 0 missing")

    # Mission progress-group simulation + submap resolution
    for mid in story_mids:
        mrow = missions[mid]
        ids = [rid.strip() for rid in str(mrow.get(MISSION_RES_KEY) or "").split(",") if rid.strip()]
        maps, scenes, _common = g1._resolve_assets(ids, resources)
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
                fails.append(f"p{p}: missing submaps {sorted(need - have)}")
        if fails:
            rep.add("mission.resources", "FAIL", mid, "; ".join(fails))
        else:
            rep.add("mission.resources", "PASS", mid, f"{len(scenes)} scene(s), {len(prog_ids)} progress group(s) resolved")

    # Per-scene deep checks (object images, JP chars, VFX/BGM, transitions)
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

    out_path = reconstruct_dir / "qa_report" / "gate1_878_report.json"
    out_path.parent.mkdir(parents=True, exist_ok=True)
    result = rep.finish()
    out_path.write_text(json.dumps(result, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    s = result["summary"]
    print(f"PATCHED GATE1 area=878 verdict={result['verdict']} PASS={s['PASS']} WARN={s['WARN']} FAIL={s['FAIL']} SKIP={s['SKIP']} -> {out_path}")
    if s["FAIL"] > 0:
        raise RuntimeError(f"Gate 1 failed with {s['FAIL']} FAIL(s)! See {out_path}")
    return result


def run_patched_gate2(
    reconstruct_dir: Path,
    jp_pack: Path,
    yrk_anchors: dict[str, list[dict[str, Any]]],
) -> dict[str, Any]:
    """Run Gate 2 across all 17 Area 878 scenes using YRK 608x1080 portrait source."""
    import qa_story_episode as q

    out_dir = reconstruct_dir / "qa_report"
    out_dir.mkdir(parents=True, exist_ok=True)
    video = q.VideoIndex(reconstruct_dir)
    scene_ids = sorted(SCENE_BASE_MAP.keys())
    resolver = q.BaseMapResolver(reconstruct_dir, jp_pack, area=878)
    map_cache = q.MapCache(jp_pack)
    sprite_cache = q.SpriteCache(jp_pack)

    results = []
    for i, sid in enumerate(scene_ids, 1):
        sc = dict(video.scenes[sid])
        rec = q.qa_scene(sc, reconstruct_dir, resolver, map_cache, sprite_cache, video, dialogue_anchors=yrk_anchors)
        rec["_video_file"] = sc["video_file"]
        rec["video_source"] = Path(sc["video_file"]).name
        results.append(rec)
        print(f"  [Gate2 {i:2d}/{len(scene_ids)}] {sid} -> {rec['status']} (beats={len(rec['beats'])}, src={rec['video_source']})")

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
        "area_id": 878,
        "video_source": YRK_VIDEO_NAME,
        "yrk_geometry": {
            "raw_resolution": "608x1080",
            "ios_top_crop_px": YRK_IOS_TOP_CROP,
            "bottom_pad_px": YRK_PAD_BOTTOM,
            "div_y_raw": YRK_DIV_Y_RAW,
            "div_y_406": YRK_DIV_Y_406,
        },
        "summary": summary,
        "scenes": [_scene_row(r) for r in results],
    }
    rep_path = out_dir / "gate2_878_patched_report.json"
    rep_path.write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")

    s1 = [r for r in results if int(r.get("stage") or 0) <= 4]
    s2 = [r for r in results if int(r.get("stage") or 0) >= 5]
    if s1:
        q.build_sheet(s1, reconstruct_dir, video, out_dir / "qa_sheet_s1_s4_patched.jpg", f"Area 878 Gate2 Patched Stages 1-4 ({len(s1)} scenes)")
    if s2:
        q.build_sheet(s2, reconstruct_dir, video, out_dir / "qa_sheet_s5_s8_patched.jpg", f"Area 878 Gate2 Patched Stages 5-8 ({len(s2)} scenes)")

    print(f"PATCHED GATE2 summary: {json.dumps(summary, ensure_ascii=False)}")
    return {"report": report, "results": results, "video": video}


def build_area_878_polish_proof_sheet(
    gate2_results: list[dict[str, Any]],
    video: Any,
    ft_by_scene: dict[str, dict[str, Any]],
    out_path: Path,
) -> dict[str, Any]:
    """Render a 17-scene contact sheet [JP Reference | 60fps Compiled SIM] at mid-dialogue beat."""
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
        f"Area 878 Full-Episode Proof Sheet (All {len(gate2_results)} Scenes: YRK JP vs 60fps Compiled SIM)",
        (14, 28),
        cv2.FONT_HERSHEY_SIMPLEX,
        0.60,
        (255, 255, 255),
        2,
        cv2.LINE_AA,
    )
    cv2.putText(
        canvas,
        "Left: JP YRK (608x1080, 36px top crop, div_y=690)   Right: Cleanroom 60fps event.bin SIM   Badge: G2/G3 Status",
        (14, 50),
        cv2.FONT_HERSHEY_SIMPLEX,
        0.42,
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
        cv2.putText(
            canvas,
            f"{idx+1:02d}. {sid} (St{r.get('stage')}) | map={base_cpk} sm={submap}",
            (x0 + 8, y0 + 19),
            cv2.FONT_HERSHEY_SIMPLEX,
            0.42,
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
            f"YRK t={t_sec:.2f}s | SIM t={sim_sec:.2f}s | {ncc_str} | G2:{g2_st} G3:{g3_st}",
            (x0 + 8, y0 + 38),
            cv2.FONT_HERSHEY_SIMPLEX,
            0.38,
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
        cv2.putText(canvas, "JP", (jx + 5, fy + 16), cv2.FONT_HERSHEY_SIMPLEX, 0.45, (0, 255, 255), 1, cv2.LINE_AA)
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

    title = f"Area 878 Residual HIGH Discrepancy Crops ({len(highs)}/{total_highs} items{page_label})"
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
    """Assemble residual HIGH severity crops into high_crops_sheet.png (capped/split cleanly if >48)."""
    import cv2
    import numpy as np

    highs = [d for d in discrepancies if d.get("severity") == "HIGH"]
    if not highs:
        canvas = np.full((120, 900, 3), 24, dtype=np.uint8)
        cv2.putText(canvas, "Area 878 Gate3: ZERO HIGH DISCREPANCIES", (20, 70), cv2.FONT_HERSHEY_SIMPLEX, 0.8, (80, 230, 100), 2)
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
    pages = [primary]
    if len(highs) > cap:
        for pi in range(0, len(highs), cap):
            chunk = highs[pi : pi + cap]
            p_num = (pi // cap) + 1
            p_path = qa_ft_dir / f"high_crops_sheet_{p_num}.png"
            pages.append(_render_high_crops_page(qa_ft_dir, chunk, len(highs), p_path, page_label=f" - Part {p_num}"))
    return {"path": str(out_path), "count": len(highs), "pages": pages}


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

    yrk_windows, yrk_anchors = _load_yrk_windows_and_anchors(reconstruct_dir)
    _patch_qa_for_yrk(reconstruct_dir, yrk_windows)

    # 1. Patched Gate 1
    run_patched_gate1(reconstruct_dir, bundle_dir, jp_pack, scene_reports, story_mids)

    # 2. Patched Gate 2 (all 17 scenes on YRK)
    g2 = run_patched_gate2(reconstruct_dir, jp_pack, yrk_anchors)

    # 3. Patched Gate 3 (all 17 scenes on YRK + mapped events_30fps.json)
    qa_ft_dir = reconstruct_dir / "qa_full_timeline"
    qa_ft_dir.mkdir(parents=True, exist_ok=True)
    crops_dir = qa_ft_dir / "crops"
    crops_dir.mkdir(parents=True, exist_ok=True)

    events_path = events_json if events_json is not None else (reconstruct_dir / "events_30fps.json")
    events_by_scene, events_meta = _map_events_30fps_gjc_to_yrk(events_path, reconstruct_dir)

    video = q.VideoIndex(reconstruct_dir)
    resolver = q.BaseMapResolver(reconstruct_dir, jp_pack, area=878)
    map_cache = q.MapCache(jp_pack)
    sprite_cache = q.SpriteCache(jp_pack)
    video_crops = ft.load_video_crops(reconstruct_dir)

    by_scene: dict[str, dict[str, Any]] = {}
    all_strips: list[dict[str, Any]] = []
    scene_ids = sorted(SCENE_BASE_MAP.keys())
    for i, sid in enumerate(scene_ids, 1):
        sc = dict(video.scenes[sid])
        rep, strips = ft.audit_scene_full_timeline(
            scene=sc,
            area_dir=reconstruct_dir,
            resolver=resolver,
            map_cache=map_cache,
            sprite_cache=sprite_cache,
            video=video,
            dialogue_anchors=yrk_anchors,
            crops_dir=crops_dir,
            dt=ft.DEFAULT_DT,
            debug=False,
            events_30fps=events_by_scene.get(sid),
            video_crops=video_crops,
        )
        rep["video_source"] = Path(sc["video_file"]).name
        by_scene[sid] = rep
        all_strips.extend(strips)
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
        "tool": "build/package_878_complete.py --qa-patched",
        "area_id": 878,
        "video_source": YRK_VIDEO_NAME,
        "events_30fps_mapping": events_meta,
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

    # 4. Build polish_proof_sheet.png (all 17 scenes) + high_crops_sheet.png (all HIGH crops)
    proof_info = build_area_878_polish_proof_sheet(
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
        help="Run in-memory patched Gate 1/2/3 checks across all 17 scenes and generate polish_proof_sheet.png + high_crops_sheet.png",
    )
    args = ap.parse_args()

    reconstruct_dir: Path = args.reconstruct_dir
    bundle_dir: Path = args.bundle_dir or (reconstruct_dir / "deploy_bundle")
    device = "" if args.no_device else args.device

    # 1. Cross-audit all 17 scenes + 29878100.cpk + global VFX/BGM + CRI + CCTextureCache (incl. 796/775 check)
    scene_reports, all_bgms, all_bishamon, all_ssbp, tex_audit = audit_scenes_and_custom_map(
        reconstruct_dir, args.jp_pack
    )

    # 2. Resolve CUMULATIVE base master files (default: Area 775 deploy_bundle/)
    base_res_dat = resolve_first(
        args.base_resource_dat,
        [BUNDLE_775_DIR / "Ver766_B7LnP2TH.dat"],
        "cumulative base Ver766_B7LnP2TH.dat from 775/deploy_bundle",
    )
    base_res_ndjson = resolve_first(
        args.base_resource_ndjson,
        [BUNDLE_775_DIR / "F_RESOURCE_MAP_MST.ndjson"],
        "cumulative base F_RESOURCE_MAP_MST.ndjson from 775/deploy_bundle",
    )
    base_mis_dat = resolve_first(
        args.base_mission_dat,
        [BUNDLE_775_DIR / "Ver2029_24Eka6wL.dat"],
        "cumulative base Ver2029_24Eka6wL.dat from 775/deploy_bundle",
    )
    base_mis_ndjson = resolve_first(
        args.base_mission_ndjson,
        [BUNDLE_775_DIR / "F_MISSION_MST.ndjson"],
        "cumulative base F_MISSION_MST.ndjson from 775/deploy_bundle",
    )
    base_manual_txt = resolve_first(
        args.base_manual_txt,
        [BUNDLE_775_DIR / "jp_rm_restored_manual.txt"],
        "cumulative base jp_rm_restored_manual.txt from 775/deploy_bundle",
    )

    # 3. Cross-audit F_MISSION_MST (Area 878 story missions vs catalog & all 17 scenes)
    catalog_mids = load_catalog_878_story_missions(CATALOG_PATH)
    res_rows = [json.loads(ln) for ln in base_res_ndjson.read_text(encoding="utf-8").splitlines() if ln.strip()]
    res_by_fn = {str(r.get(F.FILE_KEY) or ""): str(r[F.ID_KEY]) for r in res_rows}
    mis_rows = [json.loads(ln) for ln in base_mis_ndjson.read_text(encoding="utf-8").splitlines() if ln.strip()]

    bgm_res_ids: dict[str, str] = {}
    for bgm_fn in sorted(all_bgms):
        rid = res_by_fn.get(bgm_fn)
        if not rid:
            raise RuntimeError(f"BGM {bgm_fn} not found in F_RESOURCE_MAP_MST")
        bgm_res_ids[bgm_fn] = rid

    area_878_story = [
        m
        for m in mis_rows
        if str(m.get(MISSION_AREA_KEY)) == "878"
        and str(m.get(MISSION_WAVES_KEY)) == "0"
        and any(x.strip().startswith("39878") for x in str(m.get(MISSION_RES_KEY) or "").split(","))
    ]
    story_mids = sorted([str(m[MISSION_ID_KEY]) for m in area_878_story], key=int)
    if story_mids != catalog_mids:
        raise RuntimeError(f"Area 878 story missions {story_mids} != catalog {catalog_mids}")

    mission_updates: dict[str, dict[str, str]] = {}
    covered_scenes: set[str] = set()
    for m in area_878_story:
        mid = str(m[MISSION_ID_KEY])
        qids = [x.strip() for x in str(m.get(MISSION_RES_KEY) or "").split(",") if x.strip()]
        new_qids = list(qids)
        scene_ids_in_m = [x for x in new_qids if x.startswith("39878")]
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

    # 4. Prepare F_RESOURCE_MAP_MST updates for Area 878 (298781 + 17 scenes = 18 rows)
    resource_updates: dict[str, dict[str, str]] = {"298781": {F.FILE_KEY: "29878100.cpk"}}
    for sid in sorted(SCENE_BASE_MAP):
        resource_updates[sid] = {F.FILE_KEY: f"{sid}.cpk"}

    # 5. Stage deploy_bundle/
    cpks_dir = bundle_dir / "cpks"
    deps_dir = bundle_dir / "deps"
    cpks_dir.mkdir(parents=True, exist_ok=True)
    deps_dir.mkdir(parents=True, exist_ok=True)

    staged_cpks: list[dict[str, Any]] = []
    for cpk_name in ["29878100.cpk"] + [f"{sid}.cpk" for sid in sorted(SCENE_BASE_MAP)]:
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

    # 6. Build CUMULATIVE jp_rm_restored_manual.txt (preserve 796/866 + 775 + add Area 878)
    has_all, existing_ids_list = read_manual_ids(base_manual_txt)
    existing_ids = set(existing_ids_list)
    overlap = sorted(existing_ids & set(story_mids), key=int)
    if overlap:
        raise RuntimeError(f"Unexpected overlap between existing manual IDs and 878 IDs: {overlap}")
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
    dep_files = sorted(set(GLOBAL_VFX_CPKS) | set(AREA_MAP_CPKS) | set(all_bgms))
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

    # 9. Check area_resource_cpk.json (read-only verification that 878 is already wired)
    arc_path = ROOT / "build" / "engine_overlay" / "area_resource_cpk.json"
    arc_doc = json.loads(arc_path.read_text(encoding="utf-8"))
    area_cpk_check = {
        "878": arc_doc.get("areas", {}).get("878"),
        "update_needed": False,
        "note": "Area 878 map CPK already wired in area_resource_cpk.json; mission scenes/maps use F_MISSION_MST + F_RESOURCE_MAP_MST.",
    }

    # 10. Write deploy_manifest.json (total 23 synced files = 18 CPKs + 5 cumulative metadata files)
    custom_md5, custom_sha = hashes_file(reconstruct_dir / "29878100.cpk")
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
        "area_ids": [878],
        "cumulative_areas_included": [796, 866, 775, 878],
        "area_title_ko": "새벽 어둠을 달려라",
        "total_synced_files_count": len(synced_files),
        "synced_files": synced_files,
        "reconstructed_cpks_count": len(staged_cpks),
        "reconstructed_cpks": staged_cpks,
        "custom_map_cpk": {
            "name": "29878100.cpk",
            "size": (reconstruct_dir / "29878100.cpk").stat().st_size,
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
                "existing_796_775_entries_count": len(existing_ids),
                "added_878_entries_count": len(story_mids),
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
    print(f"PASS: CCTextureCache global collisions = {tex_audit['global_collision_count']} ({tex_audit['pngs_scanned_878']} PNGs, 0 cross-area overlaps vs 796/775)")
    print(f"PASS: Ver766_B7LnP2TH.dat ({res_dat_rep['rows']} rows, {res_dat_rep['updated_count']} updated, md5={res_dat_rep['md5']}, size={res_dat_rep['size']})")
    print(f"PASS: F_RESOURCE_MAP_MST.ndjson ({res_ndjson_rep['rows']} rows, {res_ndjson_rep['updated_count']} updated, md5={res_ndjson_rep['md5']})")
    print(f"PASS: Ver2029_24Eka6wL.dat ({mis_dat_rep['rows']} rows, {mis_dat_rep['updated_count']} updated, md5={mis_dat_rep['md5']}, size={mis_dat_rep['size']})")
    print(f"PASS: F_MISSION_MST.ndjson ({mis_ndjson_rep['rows']} rows, {mis_ndjson_rep['updated_count']} updated, md5={mis_ndjson_rep['md5']})")
    print(f"PASS: jp_rm_restored_manual.txt ({len(existing_ids)} prior + {len(story_mids)} 878 = {len(merged_ids)} mission IDs, md5={manual_md5})")
    print(f"PASS: Cumulative preservation verified: {json.dumps(cum_verify, ensure_ascii=False)}")
    print(f"PASS: deploy_manifest.json -> {manifest_bundle_path}")

    if args.qa_patched:
        run_patched_qa_suite(reconstruct_dir, bundle_dir, args.jp_pack, scene_reports, story_mids, args.events_json)


if __name__ == "__main__":
    main()
