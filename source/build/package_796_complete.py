#!/usr/bin/env python3
"""Package and cross-audit Area 796/866 ("비정은 칠색") complete 22-scene + custom map deployment bundle.

Cross-audits all 22 reconstructed scene CPKs (397960101.cpk..397960805.cpk) and custom base map
29796100.cpk against F_MISSION_MST, F_RESOURCE_MAP_MST, base map CPKs, global VFX CPKs, and
live device state (read-only), then stages an atomic deployment bundle under:
  build/out/story_reconstruct/796/deploy_bundle/

Outputs:
  - deploy_bundle/cpks/                  (23 CPKs: 29796100.cpk + 397960101..397960805.cpk)
  - deploy_bundle/deps/                  (any dependency CPKs/ACBs missing from target device)
  - deploy_bundle/Ver766_B7LnP2TH.dat    (LF-only encrypted client F_RESOURCE_MAP_MST)
  - deploy_bundle/F_RESOURCE_MAP_MST.ndjson (LF-only embedded server F_RESOURCE_MAP_MST)
  - deploy_bundle/Ver2029_24Eka6wL.dat   (LF-only encrypted client F_MISSION_MST)
  - deploy_bundle/F_MISSION_MST.ndjson   (LF-only embedded server F_MISSION_MST)
  - deploy_bundle/jp_rm_restored_manual.txt (LF-only merged manual restored mission IDs)
  - deploy_bundle/deploy_manifest.json   (full audit & diff summary)

Usage:
  PYTHONIOENCODING=utf-8 python -I -X utf8 build/package_796_complete.py
"""
from __future__ import annotations

import argparse
import hashlib
import json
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

OUT_DIR = ROOT / "build" / "out" / "story_reconstruct" / "796"
MISSION_TABLE = "F_MISSION_MST"
MISSION_ID_KEY = "qo3PECw6"
MISSION_AREA_KEY = "uv60hgDW"
MISSION_WAVES_KEY = "8xi6Xvyk"
MISSION_RES_KEY = "q4f9IdMs"

# Authoritative scene -> base map resource ID mapping for all 22 scenes of Area 796/866
SCENE_BASE_MAP: dict[str, str] = {
    "397960101": "505106",
    "397960102": "505106",
    "397960201": "297961",
    "397960202": "297961",
    "397960203": "297961",
    "397960301": "501101",
    "397960302": "297961",
    "397960303": "297961",
    "397960401": "297961",
    "397960402": "297961",
    "397960501": "297961",
    "397960502": "297961",
    "397960601": "297961",
    "397960602": "297961",
    "397960603": "504101",
    "397960701": "294064",
    "397960702": "504102",
    "397960801": "504102",
    "397960802": "504102",
    "397960803": "504103",
    "397960804": "505106",
    "397960805": "504103",
}

BASE_MAP_CPK_NAMES: dict[str, str] = {
    "505106": "550510600.cpk",
    "297961": "29796100.cpk",
    "501101": "550110100.cpk",
    "504101": "550410100.cpk",
    "294064": "429406400.cpk",
    "504102": "550410200.cpk",
    "504103": "550410300.cpk",
}

# Explicit base map replacements required in F_MISSION_MST.q4f9IdMs
MISSION_MAP_REPLACEMENTS: dict[str, tuple[str, str]] = {
    "7960608": ("297961", "504101"),
    "8660608": ("297961", "504101"),
    "7960701": ("297961", "294064"),
    "8660701": ("297961", "294064"),
}

GLOBAL_VFX_CPKS = ("battleEffect1.cpk", "mapEffect1.cpk")
AREA_MAP_CPKS = ("area_ex15_Kgd7Ni5y.cpk", "area_ex29_12srI5HT.cpk")

DEVICE_FILES_DIR = "/data/data/com.exvius.offline.jpkr/files"
DEVICE_EXVIUS_DIR = f"{DEVICE_FILES_DIR}/exvius"
DEVICE_MST_DIR = f"{DEVICE_EXVIUS_DIR}/data/static/mst_decoded"


def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as fh:
        for chunk in iter(lambda: fh.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def resolve_first(cli_val: Path | None, candidates: list[Path], label: str) -> Path:
    for c in ([cli_val] if cli_val is not None else []) + candidates:
        if c is not None and c.is_file():
            return c
    raise FileNotFoundError(f"Could not find {label}; checked: {[str(c) for c in candidates]}")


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


def audit_scenes_and_custom_map(
    reconstruct_dir: Path,
    jp_pack: Path,
) -> tuple[dict[str, dict[str, Any]], set[str], list[dict[str, Any]], list[dict[str, Any]]]:
    custom_map = reconstruct_dir / "29796100.cpk"
    if not custom_map.is_file():
        raise FileNotFoundError(f"Missing custom map CPK: {custom_map}")
    if not ebc.verify_cpk_toc_sorted(custom_map):
        raise RuntimeError(f"CriWare Sorted=1 TOC check failed: {custom_map}")

    map_submaps: dict[str, list[tuple[int, int, int]]] = {}
    for map_id, cpk_name in BASE_MAP_CPK_NAMES.items():
        cpath = (reconstruct_dir / cpk_name) if map_id == "297961" else (jp_pack / cpk_name)
        if not cpath.is_file():
            raise FileNotFoundError(f"Missing base map CPK for {map_id}: {cpath}")
        if not ebc.verify_cpk_toc_sorted(cpath):
            raise RuntimeError(f"CriWare Sorted=1 TOC check failed: {cpath}")
        map_submaps[map_id] = list(ebc.load_submaps_from_map_cpk(cpath))

    scene_reports: dict[str, dict[str, Any]] = {}
    all_bgms: set[str] = set()
    all_bishamon: list[dict[str, Any]] = []
    all_ssbp: list[dict[str, Any]] = []

    for stem, want_map in sorted(SCENE_BASE_MAP.items()):
        cpk_path = reconstruct_dir / f"{stem}.cpk"
        if not cpk_path.is_file():
            raise FileNotFoundError(f"Missing scene CPK: {cpk_path}")
        if not ebc.verify_cpk_toc_sorted(cpk_path):
            raise RuntimeError(f"CriWare Sorted=1 TOC check failed: {cpk_path}")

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
        if not (scene_links.check(stem, doc) or has_end_scene):
            raise RuntimeError(f"{cpk_path.name}: no end_scene opcode found in director script")

        text_lines = [ln for ln in files[text_name].decode("utf-8").splitlines() if ln]
        teller_lines = [ln for ln in files[teller_name].decode("utf-8").splitlines() if ln]
        for fname, lines in ((text_name, text_lines), (teller_name, teller_lines)):
            for ln in lines:
                if ln.count(",") != 1:
                    raise RuntimeError(f"{cpk_path.name}/{fname}: unsafe ASCII comma in {ln!r}")

        all_bgms |= bgms
        for item in bish:
            all_bishamon.append({"scene_id": stem, **item})
        for item in ssbp:
            all_ssbp.append({"scene_id": stem, **item})

        scene_reports[stem] = {
            "cpk": cpk_path.name,
            "size": cpk_path.stat().st_size,
            "sha256": sha256_file(cpk_path),
            "base_map_id": want_map,
            "base_map_cpk": BASE_MAP_CPK_NAMES[want_map],
            "active_submaps": active_submaps,
            "total_submaps": len(submaps),
            "bgms": sorted(bgms),
            "bishamon": bish,
            "ssbp": ssbp,
            "text_rows": len(text_lines),
            "teller_rows": len(teller_lines),
            "inner_files": sorted(files),
        }

    # Verify global VFX CPKs actually contain every referenced bishamon .bmb and .ssbp
    vfx_contents: dict[str, set[str]] = {}
    for vcpk in GLOBAL_VFX_CPKS:
        vp = jp_pack / vcpk
        if not vp.is_file():
            raise FileNotFoundError(f"Missing global VFX CPK in JP pack: {vp}")
        pk = cpk.Cpk.load_bytes(vp.read_bytes(), encoding="cp932")
        vfx_contents[vcpk] = {e.filename.lower() for e in pk.file_infos()}

    for item in all_bishamon:
        bmb = item["name"].lower()
        if bmb not in vfx_contents["battleEffect1.cpk"]:
            raise RuntimeError(f"Bishamon asset {bmb} not found in battleEffect1.cpk")
    for item in all_ssbp:
        sfile = item["ssbp_file"].lower()
        if sfile not in vfx_contents["mapEffect1.cpk"]:
            raise RuntimeError(f"SSBP asset {sfile} not found in mapEffect1.cpk")

    return scene_reports, all_bgms, all_bishamon, all_ssbp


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

    # Verify LF-only & exact row count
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

    return {
        "base": str(src_path),
        "out": str(out_path),
        "rows": len(verify_rows),
        "size": len(out_bytes),
        "sha256": sha256_file(out_path),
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
    import make_en_story_fill as F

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

    # Verify LF-only + roundtrip decrypt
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

    return {
        "base": str(src_dat),
        "out": str(out_dat),
        "rows": len(decoded),
        "double_pad": double_pad,
        "size": len(out_bytes),
        "sha256": sha256_file(out_dat),
        "updated_count": len(diffs),
        "diffs": diffs,
    }


def check_device_files_readonly(device: str, filenames: list[str]) -> dict[str, bool]:
    """Read-only check via `adb -s <device> shell su -c 'ls ...'` whether each file exists in files/."""
    if not device:
        return {}
    if device == "emulator-5554":
        raise RuntimeError("STRICT GUARD: refusing to touch emulator-5554")
    # Build a single read-only shell command printing OK/MISS per file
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


def read_device_manual_restored(device: str) -> list[str]:
    """Read-only `su -c cat` of jp_rm_restored_manual.txt on device."""
    if not device:
        return []
    if device == "emulator-5554":
        raise RuntimeError("STRICT GUARD: refusing to touch emulator-5554")
    proc = subprocess.run(
        ["adb", "-s", device, "shell", f"su -c 'cat {DEVICE_EXVIUS_DIR}/jp_rm_restored_manual.txt 2>/dev/null'"],
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        check=False,
    )
    out: list[str] = []
    for raw in proc.stdout.splitlines():
        ln = raw.split("#", 1)[0].strip()
        if ln:
            out.append(ln)
    return out


def update_matched_maps_doc(matched_path: Path) -> dict[str, Any]:
    """Update matched_maps_s2_8.json so 397960701 (and 397960603 part 2) use F_RESOURCE_MAP_MST ID 294064."""
    if not matched_path.is_file():
        return {"updated": False, "reason": "file not found"}
    doc = json.loads(matched_path.read_text(encoding="utf-8"))
    changes: list[str] = []
    for sc in doc.get("scenes", []):
        if sc.get("scene_id") == "397960701" and sc.get("map_id") != 294064:
            old = sc.get("map_id")
            sc["map_id"] = 294064
            changes.append(f"397960701.map_id: {old} -> 294064")
        if sc.get("scene_id") == "397960603":
            for seg in sc.get("internal_segments", []):
                if seg.get("cpk_name") == "429406400.cpk" and seg.get("map_id") != 294064:
                    old = seg.get("map_id")
                    seg["map_id"] = 294064
                    changes.append(f"397960603.{seg.get('segment')}.map_id: {old} -> 294064")
    if changes:
        matched_path.write_text(json.dumps(doc, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    return {"updated": bool(changes), "changes": changes, "path": str(matched_path)}


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--reconstruct-dir", type=Path, default=OUT_DIR)
    ap.add_argument("--jp-pack", type=Path, default=JP_PACK)
    ap.add_argument("--base-resource-dat", type=Path, default=None)
    ap.add_argument("--base-resource-ndjson", type=Path, default=None)
    ap.add_argument("--base-mission-dat", type=Path, default=None)
    ap.add_argument("--base-mission-ndjson", type=Path, default=None)
    ap.add_argument("--device", type=str, default="emulator-5556", help="ADB serial for read-only audit (empty to skip)")
    ap.add_argument("--no-device", action="store_true", help="Skip read-only ADB device audit")
    ap.add_argument("--bundle-dir", type=Path, default=None)
    args = ap.parse_args()

    reconstruct_dir: Path = args.reconstruct_dir
    bundle_dir: Path = args.bundle_dir or (reconstruct_dir / "deploy_bundle")
    device = "" if args.no_device else args.device

    # 1. Cross-audit all 22 scenes + 29796100.cpk + global VFX CPKs
    scene_reports, all_bgms, all_bishamon, all_ssbp = audit_scenes_and_custom_map(reconstruct_dir, args.jp_pack)

    # The standalone CPK audit has no master-table dependencies.
    import make_en_story_fill as F

    # 2. Resolve base master files
    base_res_dat = resolve_first(
        args.base_resource_dat,
        [
            reconstruct_dir / "_base_Ver766_B7LnP2TH.dat",
            ROOT / "build" / "out" / "v021_gl_events" / "res" / "mst" / "Ver766_B7LnP2TH.dat",
            MAIN_ROOT / "build" / "out" / "jp_noscene_stub" / "mst" / "Ver766_B7LnP2TH.dat",
        ],
        "base Ver766_B7LnP2TH.dat",
    )
    base_res_ndjson = resolve_first(
        args.base_resource_ndjson,
        [
            reconstruct_dir / "_base_live" / "F_RESOURCE_MAP_MST.ndjson",
            ROOT / "build" / "out" / "v021_gl_events" / "static" / "mst_decoded" / "F_RESOURCE_MAP_MST.ndjson",
        ],
        "base F_RESOURCE_MAP_MST.ndjson",
    )
    base_mis_ndjson = resolve_first(
        args.base_mission_ndjson,
        [
            reconstruct_dir / "_base_live" / "F_MISSION_MST.ndjson",
            ROOT / "build" / "out" / "v021_gl_events" / "static" / "mst_decoded" / "F_MISSION_MST.ndjson",
        ],
        "base F_MISSION_MST.ndjson",
    )
    base_mis_dat = resolve_first(
        args.base_mission_dat,
        [
            reconstruct_dir / "_base_live" / "Ver2029_24Eka6wL.dat",
            ROOT / "build" / "out" / "v021_gl_events" / "res" / "mst" / "Ver2029_24Eka6wL.dat",
        ],
        "base Ver2029_24Eka6wL.dat",
    )

    # 3. Cross-audit F_MISSION_MST (all 40 story missions in Area 796 & 866) vs all 22 scenes
    res_rows = [json.loads(ln) for ln in base_res_ndjson.read_text(encoding="utf-8").splitlines() if ln.strip()]
    res_by_fn = {str(r.get(F.FILE_KEY) or ""): str(r[F.ID_KEY]) for r in res_rows}
    mis_rows = [json.loads(ln) for ln in base_mis_ndjson.read_text(encoding="utf-8").splitlines() if ln.strip()]
    mis_by_id = {str(r[MISSION_ID_KEY]): r for r in mis_rows}

    # Resolve all 16 BGMs to their 400xxx resource IDs
    bgm_res_ids: dict[str, str] = {}
    for bgm_fn in sorted(all_bgms):
        rid = res_by_fn.get(bgm_fn)
        if not rid:
            raise RuntimeError(f"BGM {bgm_fn} not found in F_RESOURCE_MAP_MST")
        bgm_res_ids[bgm_fn] = rid

    # Collect all 40 story missions (20 in Area 796 + 20 in Area 866)
    story_mids: list[str] = []
    mission_updates: dict[str, dict[str, str]] = {}
    for area in ("796", "866"):
        area_story = [
            m
            for m in mis_rows
            if str(m.get(MISSION_AREA_KEY)) == area
            and str(m.get(MISSION_WAVES_KEY)) == "0"
            and any(x.strip().startswith("39796") for x in str(m.get(MISSION_RES_KEY) or "").split(","))
        ]
        if len(area_story) != 20:
            raise RuntimeError(f"Area {area}: expected 20 story missions with 39796xxxx, found {len(area_story)}")
        for m in area_story:
            mid = str(m[MISSION_ID_KEY])
            story_mids.append(mid)
            qids = [x.strip() for x in str(m.get(MISSION_RES_KEY) or "").split(",") if x.strip()]
            new_qids = list(qids)

            if mid in MISSION_MAP_REPLACEMENTS:
                old_map, new_map = MISSION_MAP_REPLACEMENTS[mid]
                new_qids = [new_map if x == old_map else x for x in new_qids]
                if new_map not in new_qids:
                    new_qids.insert(0, new_map)

            # Verify every scene in this mission has its base map + all BGMs in new_qids
            scene_ids_in_m = [x for x in new_qids if x.startswith("39796")]
            for sid in scene_ids_in_m:
                rep = scene_reports[sid]
                want_map = rep["base_map_id"]
                if want_map not in new_qids:
                    raise RuntimeError(f"Mission {mid} ({sid}) still missing base map {want_map}: {new_qids}")
                for bfn in rep["bgms"]:
                    bid = bgm_res_ids[bfn]
                    if bid not in new_qids:
                        new_qids.append(bid)

            if new_qids != qids:
                mission_updates[mid] = {MISSION_RES_KEY: ",".join(new_qids)}

    story_mids = sorted(story_mids, key=int)
    if len(story_mids) != 40:
        raise RuntimeError(f"Expected 40 story missions across 796+866, got {len(story_mids)}")

    # 4. Prepare F_RESOURCE_MAP_MST updates (297961 + 22 scenes = 23 rows)
    resource_updates: dict[str, dict[str, str]] = {"297961": {F.FILE_KEY: "29796100.cpk"}}
    for sid in sorted(SCENE_BASE_MAP):
        resource_updates[sid] = {F.FILE_KEY: f"{sid}.cpk"}

    # 5. Stage deploy_bundle/
    cpks_dir = bundle_dir / "cpks"
    deps_dir = bundle_dir / "deps"
    cpks_dir.mkdir(parents=True, exist_ok=True)
    deps_dir.mkdir(parents=True, exist_ok=True)

    staged_cpks: list[dict[str, Any]] = []
    for cpk_name in ["29796100.cpk"] + [f"{sid}.cpk" for sid in sorted(SCENE_BASE_MAP)]:
        src = reconstruct_dir / cpk_name
        dst = cpks_dir / cpk_name
        shutil.copy2(src, dst)
        staged_cpks.append({
            "name": cpk_name,
            "size": dst.stat().st_size,
            "sha256": sha256_file(dst),
            "target_device_path": f"{DEVICE_FILES_DIR}/{cpk_name}",
        })

    # Write updated masters (all LF-only)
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

    # 6. Build jp_rm_restored_manual.txt (merge existing device entries + all 40 story mission IDs)
    existing_manual = read_device_manual_restored(device)
    has_all = any(x.upper() == "ALL" for x in existing_manual)
    existing_ids = {str(int(x)) for x in existing_manual if x.isascii() and x.isdigit()}
    merged_ids = sorted(existing_ids | set(story_mids), key=int)
    manual_lines = (["ALL"] if has_all else []) + merged_ids
    manual_path = bundle_dir / "jp_rm_restored_manual.txt"
    manual_path.write_bytes(("\n".join(manual_lines) + "\n").encode("utf-8"))

    # 7. Read-only device dependency audit & stage any missing dependencies into deps/
    dep_base_maps = [fn for mid, fn in BASE_MAP_CPK_NAMES.items() if mid != "297961"]
    dep_files = sorted(set(dep_base_maps) | set(GLOBAL_VFX_CPKS) | set(AREA_MAP_CPKS) | set(all_bgms))
    device_presence = check_device_files_readonly(device, dep_files) if device else {}
    missing_on_device = [fn for fn in dep_files if device and not device_presence.get(fn, False)]
    staged_deps: list[dict[str, Any]] = []
    for fn in missing_on_device:
        src = args.jp_pack / fn
        if not src.is_file():
            raise FileNotFoundError(f"Missing dependency {fn} on both device and JP pack {args.jp_pack}")
        dst = deps_dir / fn
        shutil.copy2(src, dst)
        staged_deps.append({
            "name": fn,
            "size": dst.stat().st_size,
            "sha256": sha256_file(dst),
            "target_device_path": f"{DEVICE_FILES_DIR}/{fn}",
        })

    # 8. Update matched_maps_s2_8.json documentation
    matched_rep = update_matched_maps_doc(reconstruct_dir / "matched_maps_s2_8.json")

    # 9. Check area_resource_cpk.json (read-only verification that 796 & 866 are already wired)
    arc_path = ROOT / "build" / "engine_overlay" / "area_resource_cpk.json"
    arc_doc = json.loads(arc_path.read_text(encoding="utf-8"))
    area_cpk_check = {
        "796": arc_doc.get("areas", {}).get("796"),
        "866": arc_doc.get("areas", {}).get("866"),
        "update_needed": False,
        "note": "Area 796/866 map CPKs already wired in area_resource_cpk.json; mission scenes/maps use F_MISSION_MST + F_RESOURCE_MAP_MST.",
    }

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
        }

    # 10. Write deploy_manifest.json
    manifest = {
        "area_ids": [796, 866],
        "area_title_ko": "비정은 칠색",
        "reconstructed_cpks_count": len(staged_cpks),
        "reconstructed_cpks": staged_cpks,
        "scenes_audit": scene_reports,
        "bgm_resource_ids": bgm_res_ids,
        "vfx_audit": {
            "bishamon": all_bishamon,
            "ssbp": all_ssbp,
            "global_cpks_verified": list(GLOBAL_VFX_CPKS),
            "note": "play_bishamon BMBs live in globally-bound battleEffect1.cpk; play_ssbp map_effect.ssbp lives in globally-bound mapEffect1.cpk (no q4f9IdMs entries needed).",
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
                "out": str(manual_path),
                "existing_device_entries": existing_manual,
                "total_ids": len(merged_ids),
                "has_all": has_all,
                "ids": merged_ids,
                "target_device_path": f"{DEVICE_EXVIUS_DIR}/jp_rm_restored_manual.txt",
            },
        },
        "area_resource_cpk_check": area_cpk_check,
        "matched_maps_doc_update": matched_rep,
    }
    manifest_path = bundle_dir / "deploy_manifest.json"
    manifest_path.write_text(json.dumps(manifest, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")

    print(f"PASS: 23 CPKs staged -> {cpks_dir}")
    print(f"PASS: Ver766_B7LnP2TH.dat ({res_dat_rep['rows']} rows, {res_dat_rep['updated_count']} updated, LF-only)")
    print(f"PASS: F_RESOURCE_MAP_MST.ndjson ({res_ndjson_rep['rows']} rows, {res_ndjson_rep['updated_count']} updated, LF-only)")
    print(f"PASS: Ver2029_24Eka6wL.dat ({mis_dat_rep['rows']} rows, {mis_dat_rep['updated_count']} updated, LF-only)")
    print(f"PASS: F_MISSION_MST.ndjson ({mis_ndjson_rep['rows']} rows, {mis_ndjson_rep['updated_count']} updated, LF-only)")
    print(f"PASS: jp_rm_restored_manual.txt ({len(merged_ids)} mission IDs)")
    if device:
        print(
            f"PASS: Device audit ({device}): "
            f"{device_audit['present_count']}/{device_audit['checked_count']} deps present, "
            f"{len(staged_deps)} staged in deps/"
        )
    else:
        print("PASS: device audit skipped (--no-device)")
    print(f"PASS: matched_maps_s2_8.json -> {matched_rep}")
    print(f"PASS: deploy_manifest.json -> {manifest_path}")


if __name__ == "__main__":
    main()
