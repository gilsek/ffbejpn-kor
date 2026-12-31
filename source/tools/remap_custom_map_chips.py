#!/usr/bin/env python3
"""Remap custom map chip_ids from 1..N to 20001..20000+N inside *00.cpk map.bin.

Only chip_ids in [1, 10000) are shifted by +20000 across:
  - chips[]
  - each submap's base_layer
  - each submap's non-None layers[0..3]
  - each submap's objs[] where has_img != 0

Guarded ranges (0, -1, 10000..11403, >= 20000) are strictly preserved.
Uses cpk_inplace.patch() to preserve all other CPK entries byte-for-byte,
verifies SHA-256 of every non-map.bin entry and exhaustive map.bin field
equivalence, checks CriWare Sorted=1 TOC integrity, and replaces atomically.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import sys
import tempfile
from dataclasses import dataclass
from pathlib import Path
from typing import Any

TOOLS_DIR = Path(__file__).resolve().parent
if str(TOOLS_DIR) not in sys.path:
    sys.path.insert(0, str(TOOLS_DIR))

import map_bin_compiler as mbc  # noqa: E402  (also configures vendor sys.path)
import cpk_inplace  # noqa: E402
import event_bin_compiler as ebc  # noqa: E402
from cricodecs import cpk as _cpk  # noqa: E402

CHIP_OFFSET = 20000
CUSTOM_MIN = 1
CUSTOM_MAX_EXCL = 10000
OK_MIN = 20000
OK_MAX_EXCL = 30000


@dataclass(frozen=True)
class RemapResult:
    path: Path
    status: str  # REMAPPED | SKIP_ALREADY_OK | DRY_RUN_OK
    before_range: str
    after_range: str
    chip_count: int
    cells_remapped: int
    objs_remapped: int


def remap_chip_id(cid: int) -> int:
    """Shift only custom chip_ids [1, 10000) by +20000; preserve guarded ranges."""
    if cid in (0, -1) or (10000 <= cid <= 11403) or cid >= 20000:
        return cid
    if CUSTOM_MIN <= cid < CUSTOM_MAX_EXCL:
        return cid + CHIP_OFFSET
    raise ValueError(f"Unexpected chip_id outside guarded/custom ranges: {cid}")


def _format_range(cids: list[int]) -> str:
    if not cids:
        return "empty"
    return f"{min(cids)}..{max(cids)}"


def _iter_all_used_chip_ids(doc: dict[str, Any]) -> list[int]:
    cids: list[int] = [int(cid) for cid, _ in doc.get("chips", [])]
    for sm in doc.get("submaps", []):
        for cid, _ in sm["base_layer"]:
            cids.append(int(cid))
        for layer in sm.get("layers", []):
            if layer is not None:
                for cid, _ in layer:
                    cids.append(int(cid))
        for obj in sm.get("objs", []):
            if obj.get("has_img"):
                cids.append(int(obj["chip_id"]))
    return cids


def is_already_remapped(doc: dict[str, Any]) -> bool:
    """Return True if chips are in [20000, 30000) and no chip_id needs +20000."""
    all_cids = _iter_all_used_chip_ids(doc)
    for cid in all_cids:
        # Validate every id against guardrails even when skipping
        if remap_chip_id(cid) != cid:
            return False
    chip_ids = [int(cid) for cid, _ in doc.get("chips", [])]
    if not chip_ids:
        return True
    return all(OK_MIN <= cid < OK_MAX_EXCL for cid in chip_ids)


def remap_map_bin_doc(doc: dict[str, Any]) -> tuple[dict[str, Any], int, int]:
    """Return a deep-copied remapped map.bin dict plus (cells_remapped, objs_remapped)."""
    cells_remapped = 0
    objs_remapped = 0

    new_chips = [(remap_chip_id(int(cid)), fname) for cid, fname in doc.get("chips", [])]

    new_submaps: list[dict[str, Any]] = []
    for sm in doc.get("submaps", []):
        new_layers: list[list[tuple[int, int]] | None] = []
        for layer in sm.get("layers", []):
            if layer is None:
                new_layers.append(None)
            else:
                remapped_layer: list[tuple[int, int]] = []
                for cid, tid in layer:
                    ncid = remap_chip_id(int(cid))
                    if ncid != cid:
                        cells_remapped += 1
                    remapped_layer.append((ncid, int(tid)))
                new_layers.append(remapped_layer)

        new_base: list[tuple[int, int]] = []
        for cid, tid in sm["base_layer"]:
            ncid = remap_chip_id(int(cid))
            if ncid != cid:
                cells_remapped += 1
            new_base.append((ncid, int(tid)))

        new_objs: list[dict[str, Any]] = []
        for obj in sm.get("objs", []):
            o_copy = dict(obj)
            if o_copy.get("has_img"):
                ocid = int(o_copy["chip_id"])
                ncid = remap_chip_id(ocid)
                if ncid != ocid:
                    objs_remapped += 1
                o_copy["chip_id"] = ncid
            new_objs.append(o_copy)

        sm_copy = dict(sm)
        sm_copy["layers"] = new_layers
        sm_copy["base_layer"] = new_base
        sm_copy["objs"] = new_objs
        new_submaps.append(sm_copy)

    new_doc = dict(doc)
    new_doc["chips"] = new_chips
    new_doc["submaps"] = new_submaps
    return new_doc, cells_remapped, objs_remapped


def _require(cond: bool, msg: str) -> None:
    if not cond:
        raise RuntimeError(msg)


def verify_remapped_map_bin(orig_doc: dict[str, Any], new_doc: dict[str, Any]) -> None:
    """Verify only custom chip_ids [1, 10000) increased by +20000 and nothing else changed."""
    for key in ("version", "start_map", "start_x", "start_y", "start_dir", "unk_h", "bgms"):
        if orig_doc.get(key) != new_doc.get(key):
            raise RuntimeError(f"Header mismatch on {key}")

    orig_chips = orig_doc.get("chips", [])
    new_chips = new_doc.get("chips", [])
    if len(orig_chips) != len(new_chips):
        raise RuntimeError("chips count changed")
    for (ocid, ofn), (ncid, nfn) in zip(orig_chips, new_chips):
        if ofn != nfn:
            raise RuntimeError(f"chip filename changed: {ofn!r} != {nfn!r}")
        if ncid != remap_chip_id(ocid):
            raise RuntimeError(f"chip_id mismatch: {ocid} -> {ncid}")

    orig_subs = orig_doc.get("submaps", [])
    new_subs = new_doc.get("submaps", [])
    if len(orig_subs) != len(new_subs):
        raise RuntimeError("submap count changed")
    for idx, (s1, s2) in enumerate(zip(orig_subs, new_subs)):
        for key in ("map_id", "name_id", "w", "h", "mtype", "hit_grid", "attr_grid", "attr1", "attr2", "ev_cnt", "ev_raw"):
            if s1.get(key) != s2.get(key):
                raise RuntimeError(f"submap[{idx}] {key} changed")

        if len(s1["base_layer"]) != len(s2["base_layer"]):
            raise RuntimeError(f"submap[{idx}] base_layer len changed")
        for (c1, t1), (c2, t2) in zip(s1["base_layer"], s2["base_layer"]):
            if t1 != t2:
                raise RuntimeError(f"submap[{idx}] base_layer tile_index changed: {t1} != {t2}")
            if c2 != remap_chip_id(c1):
                raise RuntimeError(f"submap[{idx}] base_layer chip_id mismatch: {c1} -> {c2}")

        if not (len(s1["layers"]) == len(s2["layers"]) == 4):
            raise RuntimeError(f"submap[{idx}] layers count != 4")
        for li, (l1, l2) in enumerate(zip(s1["layers"], s2["layers"])):
            if l1 is None:
                if l2 is not None:
                    raise RuntimeError(f"submap[{idx}] layer[{li}] None changed")
            else:
                if l2 is None or len(l1) != len(l2):
                    raise RuntimeError(f"submap[{idx}] layer[{li}] len changed")
                for (c1, t1), (c2, t2) in zip(l1, l2):
                    if t1 != t2:
                        raise RuntimeError(f"submap[{idx}] layer[{li}] tile_index changed: {t1} != {t2}")
                    if c2 != remap_chip_id(c1):
                        raise RuntimeError(f"submap[{idx}] layer[{li}] chip_id mismatch: {c1} -> {c2}")

        if len(s1["objs"]) != len(s2["objs"]):
            raise RuntimeError(f"submap[{idx}] objs count changed")
        for oi, (o1, o2) in enumerate(zip(s1["objs"], s2["objs"])):
            if set(o1.keys()) != set(o2.keys()):
                raise RuntimeError(f"submap[{idx}] obj[{oi}] keys changed")
            for ok in o1:
                if ok == "chip_id":
                    if o2[ok] != remap_chip_id(o1[ok]):
                        raise RuntimeError(f"submap[{idx}] obj[{oi}] chip_id mismatch")
                elif o1[ok] != o2[ok]:
                    raise RuntimeError(f"submap[{idx}] obj[{oi}] {ok} changed")


def verify_remapped_cpk(
    orig_bytes: bytes,
    new_bytes: bytes,
    expected_map_bin: bytes,
    orig_doc: dict[str, Any],
) -> None:
    """Re-open patched CPK and verify lossless entry preservation + map.bin field equivalence."""
    orig_pack = _cpk.Cpk.load_bytes(orig_bytes, encoding="cp932")
    new_pack = _cpk.Cpk.load_bytes(new_bytes, encoding="cp932")

    orig_infos = list(orig_pack.file_infos())
    new_infos = list(new_pack.file_infos())
    if [(e.dirname, e.filename) for e in orig_infos] != [(e.dirname, e.filename) for e in new_infos]:
        raise RuntimeError("CPK entry list/order changed")

    new_map_bin: bytes | None = None
    for e1, e2 in zip(orig_infos, new_infos):
        b1 = orig_pack.file_bytes(e1.toc_index)
        b2 = new_pack.file_bytes(e2.toc_index)
        if e1.filename == "map.bin":
            if len(b1) != len(b2):
                raise RuntimeError(f"map.bin size changed: {len(b1)} != {len(b2)}")
            new_map_bin = b2
        else:
            h1 = hashlib.sha256(b1).digest()
            h2 = hashlib.sha256(b2).digest()
            if h1 != h2 or b1 != b2:
                raise RuntimeError(f"Non-map.bin entry modified: {e1.filename}")

    if new_map_bin is None:
        raise RuntimeError("map.bin missing in patched CPK")
    if new_map_bin != expected_map_bin:
        raise RuntimeError("Patched CPK map.bin bytes differ from compiled bytes")
    parsed_new = mbc.parse_map_bin(new_map_bin)
    verify_remapped_map_bin(orig_doc, parsed_new)


def _atomic_write_verified(cpk_path: Path, payload: bytes) -> None:
    tmp_path = cpk_path.parent / f".{cpk_path.name}.tmp.{os.getpid()}"
    try:
        tmp_path.write_bytes(payload)
        if not ebc.verify_cpk_toc_sorted(tmp_path):
            raise RuntimeError(f"Sorted=1 TOC check failed: {cpk_path}")
        os.replace(tmp_path, cpk_path)
    except Exception:
        if tmp_path.exists():
            tmp_path.unlink()
        raise


def process_cpk(cpk_path: Path, dry_run: bool = False) -> RemapResult:
    orig_bytes = cpk_path.read_bytes()
    orig_pack = _cpk.Cpk.load_bytes(orig_bytes, encoding="cp932")
    map_entries = [e for e in orig_pack.file_infos() if e.filename == "map.bin"]
    if len(map_entries) != 1:
        raise RuntimeError(f"{cpk_path}: expected exactly 1 map.bin, found {len(map_entries)}")
    map_entry = map_entries[0]
    map_toc_key = (f"{map_entry.dirname}/" if map_entry.dirname else "") + map_entry.filename

    orig_map_bin = orig_pack.file_bytes(map_entry.toc_index)
    orig_doc = mbc.parse_map_bin(orig_map_bin)
    orig_chip_ids = [int(cid) for cid, _ in orig_doc.get("chips", [])]
    before_range = _format_range(orig_chip_ids)

    if is_already_remapped(orig_doc):
        return RemapResult(
            path=cpk_path,
            status="SKIP_ALREADY_OK",
            before_range=before_range,
            after_range=before_range,
            chip_count=len(orig_chip_ids),
            cells_remapped=0,
            objs_remapped=0,
        )

    new_doc, cells_remapped, objs_remapped = remap_map_bin_doc(orig_doc)
    new_map_bin = mbc.compile_map_bin(new_doc)
    if len(new_map_bin) != len(orig_map_bin):
        raise RuntimeError(
            f"{cpk_path}: map.bin size changed {len(orig_map_bin)} -> {len(new_map_bin)}"
        )

    patched_bytes = cpk_inplace.patch(orig_bytes, {map_toc_key: new_map_bin}, encoding="cp932")
    verify_remapped_cpk(orig_bytes, patched_bytes, new_map_bin, orig_doc)

    after_chip_ids = [int(cid) for cid, _ in new_doc.get("chips", [])]
    after_range = _format_range(after_chip_ids)

    if dry_run:
        with tempfile.TemporaryDirectory() as td:
            probe = Path(td) / cpk_path.name
            probe.write_bytes(patched_bytes)
            if not ebc.verify_cpk_toc_sorted(probe):
                raise RuntimeError(f"Dry-run Sorted=1 TOC check failed: {cpk_path}")
        return RemapResult(
            path=cpk_path,
            status="DRY_RUN_OK",
            before_range=before_range,
            after_range=after_range,
            chip_count=len(after_chip_ids),
            cells_remapped=cells_remapped,
            objs_remapped=objs_remapped,
        )

    _atomic_write_verified(cpk_path, patched_bytes)
    return RemapResult(
        path=cpk_path,
        status="REMAPPED",
        before_range=before_range,
        after_range=after_range,
        chip_count=len(after_chip_ids),
        cells_remapped=cells_remapped,
        objs_remapped=objs_remapped,
    )


def _find_seed_cpk() -> Path:
    candidates = [
        Path("build/out/story_reconstruct/717/29717200.cpk"),
        *sorted(Path("build/out/story_reconstruct").rglob("29*00.cpk")),
        Path(r"D:\Downloads\ffbejpdata\ffbejpdata\550410200.cpk"),
    ]
    for p in candidates:
        if p.is_file():
            return p
    raise FileNotFoundError("No seed *00.cpk found for --self-test")


def run_self_test() -> None:
    """Synthetic roundtrip + guard boundaries + 2x idempotent CPK execution test."""
    synth_doc: dict[str, Any] = {
        "version": mbc.DEFAULT_VERSION,
        "start_map": 0,
        "start_x": 3,
        "start_y": 4,
        "start_dir": 2,
        "unk_h": 7,
        "chips": [(1, "synth_001.png"), (2, "synth_002.png")],
        "bgms": [0, 10, 20],
        "submaps": [
            {
                "map_id": 0,
                "name_id": 120002,
                "w": 4,
                "h": 2,
                "mtype": 1,
                "layers": [
                    [(1, 0), (-1, -1), (0, 5), (10000, 12), (2, 288), (11403, 7), (20005, 3), (-1, -1)],
                    None,
                    [(2, 10), (1, 11), (0, 0), (-1, -1), (10500, 4), (20001, 1), (-1, -1), (1, 288)],
                    None,
                ],
                "base_layer": [(1, 0), (2, 288), (-1, -1), (0, 5), (10000, 10), (11403, 12), (20005, 3), (1, 144)],
                "hit_grid": b"\x00\x01\x02\x03\x04\x05\x06\x07",
                "attr_grid": b"\x10\x11\x12\x13\x14\x15\x16\x17",
                "attr1": [(1, 1, 9)],
                "attr2": [(2, 0, 4)],
                "objs": [
                    {
                        "px": 100,
                        "py": 200,
                        "pw": 58,
                        "ph": 58,
                        "hit": 1,
                        "has_img": 1,
                        "chip_id": 1,
                        "sx": 0,
                        "sy": 0,
                        "b1": 1,
                        "b2": 2,
                        "b3": 3,
                        "z_layer": 4,
                        "b5": 5,
                        "alpha_pct": 85,
                        "hit_rect": (1, 2, 50, 52),
                    },
                    {
                        "px": 300,
                        "py": 400,
                        "pw": 32,
                        "ph": 32,
                        "hit": 0,
                        "has_img": 1,
                        "chip_id": 10050,
                        "sx": 4,
                        "sy": 5,
                        "b1": 0,
                        "b2": 0,
                        "b3": 0,
                        "z_layer": 2,
                        "b5": 0,
                        "alpha_pct": 100,
                    },
                    {
                        "px": 500,
                        "py": 600,
                        "pw": 16,
                        "ph": 16,
                        "hit": 0,
                        "has_img": 0,
                    },
                ],
                "ev_cnt": 1,
                "ev_raw": b"\xde\xad\xbe\xef",
            }
        ],
    }

    synth_bin = mbc.compile_map_bin(synth_doc)
    parsed_synth = mbc.parse_map_bin(synth_bin)
    _require(parsed_synth == synth_doc, "Synthetic map.bin roundtrip failed")

    remapped_doc, cells_cnt, objs_cnt = remap_map_bin_doc(parsed_synth)
    _require(remapped_doc["chips"] == [(20001, "synth_001.png"), (20002, "synth_002.png")], "chips remap mismatch")
    _require(cells_cnt == 8, f"Expected 8 cells remapped, got {cells_cnt}")
    _require(objs_cnt == 1, f"Expected 1 obj remapped, got {objs_cnt}")
    verify_remapped_map_bin(parsed_synth, remapped_doc)

    # Guard checks on non-custom IDs
    sm0 = remapped_doc["submaps"][0]
    _require(sm0["base_layer"][2] == (-1, -1), "sentinel -1 modified")
    _require(sm0["base_layer"][3] == (0, 5), "sentinel 0 modified")
    _require(sm0["base_layer"][4] == (10000, 10), "map_common 10000 modified")
    _require(sm0["base_layer"][5] == (11403, 12), "map_common 11403 modified")
    _require(sm0["base_layer"][6] == (20005, 3), "already-remapped 20005 modified")
    _require(sm0["objs"][1]["chip_id"] == 10050, "obj 10050 modified")

    # End-to-end CPK test: inject synthetic map.bin into a temporary CPK and run twice
    seed_cpk = _find_seed_cpk()
    with tempfile.TemporaryDirectory() as td:
        tmp_root = Path(td)
        tmp_cpk = tmp_root / "29999100.cpk"
        seed_bytes = seed_cpk.read_bytes()
        seed_pack = _cpk.Cpk.load_bytes(seed_bytes, encoding="cp932")
        map_entry = next(e for e in seed_pack.file_infos() if e.filename == "map.bin")
        map_key = (f"{map_entry.dirname}/" if map_entry.dirname else "") + map_entry.filename
        tmp_cpk.write_bytes(cpk_inplace.patch(seed_bytes, {map_key: synth_bin}, encoding="cp932"))

        r1 = process_cpk(tmp_cpk, dry_run=False)
        _require(r1.status == "REMAPPED", f"Expected REMAPPED, got {r1.status}")
        _require(r1.before_range == "1..2" and r1.after_range == "20001..20002", "unexpected range after remap")
        sha_after_first = hashlib.sha256(tmp_cpk.read_bytes()).hexdigest()

        r2 = process_cpk(tmp_cpk, dry_run=False)
        _require(r2.status == "SKIP_ALREADY_OK", f"Expected SKIP_ALREADY_OK, got {r2.status}")
        sha_after_second = hashlib.sha256(tmp_cpk.read_bytes()).hexdigest()
        _require(sha_after_first == sha_after_second, "Second run modified CPK bytes")

        # Synthetic deploy_manifest.json sync test (preserving optional fields)
        bundle = tmp_root / "999" / "deploy_bundle"
        bundle_cpk = bundle / "cpks" / "29999100.cpk"
        bundle_cpk.parent.mkdir(parents=True, exist_ok=True)
        bundle_cpk.write_bytes(tmp_cpk.read_bytes())
        manifest_path = bundle / "deploy_manifest.json"
        manifest_path.write_text(
            json.dumps(
                {
                    "synced_files": [
                        {
                            "local_rel_path": "cpks/29999100.cpk",
                            "name": "29999100.cpk",
                            "size": 1,
                            "md5": "0" * 32,
                            "sha256": "0" * 64,
                        }
                    ],
                    "reconstructed_cpks": [{"name": "29999100.cpk", "size": 1, "sha256": "0" * 64}],
                    "custom_map_cpk": {"name": "29999100.cpk", "size": 1, "md5": "0" * 32, "sha256": "0" * 64},
                },
                indent=2,
            )
            + "\n",
            encoding="utf-8",
        )
        sync_res = sync_deploy_manifests(tmp_root)
        _require(sync_res["manifests"] == 1 and sync_res["updated"] == 1 and sync_res["stale"] == 0, f"sync_res={sync_res}")
        synced_doc = json.loads(manifest_path.read_text(encoding="utf-8"))
        _require(synced_doc["synced_files"][0]["sha256"] == sha_after_second, "synced_files sha256 mismatch")
        _require("md5" not in synced_doc["reconstructed_cpks"][0], "unexpected md5 key added to reconstructed_cpks")
        _require(synced_doc["custom_map_cpk"]["size"] == bundle_cpk.stat().st_size, "custom_map_cpk size mismatch")

    print("[SELF-TEST PASS] synthetic roundtrip, guard ranges, CPK lossless patch, 2x idempotency, and manifest sync verified.")


def _find_deploy_manifests(root: Path) -> list[Path]:
    if root.is_file():
        if root.name == "deploy_manifest.json":
            return [root]
        if root.parent.name == "cpks" and (root.parent.parent / "deploy_manifest.json").is_file():
            return [root.parent.parent / "deploy_manifest.json"]
        return []
    if not root.is_dir():
        raise FileNotFoundError(f"Manifest sync target not found: {root}")
    if (root / "deploy_manifest.json").is_file():
        return [root / "deploy_manifest.json"]
    if (root / "deploy_bundle" / "deploy_manifest.json").is_file():
        return [root / "deploy_bundle" / "deploy_manifest.json"]
    return sorted(
        p for p in root.rglob("deploy_manifest.json") if p.parent.name == "deploy_bundle"
    )


def _file_stats(path: Path) -> dict[str, Any]:
    data = path.read_bytes()
    return {
        "size": len(data),
        "md5": hashlib.md5(data).hexdigest(),
        "sha256": hashlib.sha256(data).hexdigest(),
    }


def _sync_manifest_entry(entry: dict[str, Any], actual: dict[str, Any]) -> tuple[bool, bool]:
    """Update existing size/md5/sha256 keys on a manifest dict. Return (stale_before, changed)."""
    stale = False
    changed = False
    for field in ("size", "md5", "sha256"):
        if field in entry and entry[field] != actual[field]:
            stale = True
            entry[field] = actual[field]
            changed = True
    return stale, changed


def _atomic_write_json(path: Path, doc: dict[str, Any]) -> None:
    tmp_path = path.parent / f".{path.name}.tmp.{os.getpid()}"
    try:
        tmp_path.write_text(json.dumps(doc, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
        os.replace(tmp_path, path)
    except Exception:
        if tmp_path.exists():
            tmp_path.unlink()
        raise


def sync_deploy_manifests(root: Path | str, dry_run: bool = False) -> dict[str, int]:
    """Sync 29*00.cpk size/md5/sha256 metadata in deploy_manifest.json under root."""
    manifests = _find_deploy_manifests(Path(root))
    updated = 0
    remaining_stale = 0

    for manifest_path in manifests:
        cpks_dir = manifest_path.parent / "cpks"
        cpk_files = sorted(cpks_dir.glob("29*00.cpk")) if cpks_dir.is_dir() else []
        if not cpk_files:
            continue
        stats_by_name = {cpk.name: _file_stats(cpk) for cpk in cpk_files}
        doc = json.loads(manifest_path.read_text(encoding="utf-8"))

        manifest_changed = False
        manifest_stale = 0

        for key in ("synced_files", "reconstructed_cpks"):
            entries = doc.get(key)
            if not isinstance(entries, list):
                continue
            for item in entries:
                if not isinstance(item, dict):
                    continue
                name = str(item.get("name") or "")
                if not name:
                    rel = str(item.get("local_rel_path") or "")
                    if rel.startswith("cpks/"):
                        name = rel[5:]
                actual = stats_by_name.get(name)
                if actual is None:
                    continue
                stale_before, changed = _sync_manifest_entry(item, actual)
                if stale_before:
                    manifest_stale += 1
                if changed:
                    manifest_changed = True

        custom_map = doc.get("custom_map_cpk")
        if isinstance(custom_map, dict):
            actual = stats_by_name.get(str(custom_map.get("name") or ""))
            if actual is not None:
                stale_before, changed = _sync_manifest_entry(custom_map, actual)
                if stale_before:
                    manifest_stale += 1
                if changed:
                    manifest_changed = True

        if manifest_changed:
            if dry_run:
                remaining_stale += manifest_stale
                print(f"STALE_DRY_RUN   | {manifest_path.as_posix()} | stale_entries={manifest_stale}")
            else:
                _atomic_write_json(manifest_path, doc)
                updated += 1
                print(f"MANIFEST_SYNCED | {manifest_path.as_posix()} | updated_entries={manifest_stale}")
        else:
            print(f"MANIFEST_OK     | {manifest_path.as_posix()} | stale=0")

    print(
        f"Manifest sync summary: manifests={len(manifests)} updated={updated} stale={remaining_stale}"
    )
    return {"manifests": len(manifests), "updated": updated, "stale": remaining_stale}


def _collect_targets(inputs: list[str]) -> list[Path]:
    targets: list[Path] = []
    for raw in inputs:
        p = Path(raw)
        if p.is_file():
            targets.append(p)
        elif p.is_dir():
            targets.extend(sorted(p.rglob("29*00.cpk")))
        else:
            raise FileNotFoundError(f"Target not found: {raw}")
    # Deduplicate preserving order
    seen: set[Path] = set()
    uniq: list[Path] = []
    for p in targets:
        rp = p.resolve()
        if rp not in seen:
            seen.add(rp)
            uniq.append(p)
    return uniq


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Remap custom map.bin chip_ids (1..N -> 20001..20000+N) in 29*00.cpk")
    parser.add_argument("targets", nargs="*", help="CPK files or directories to scan for 29*00.cpk")
    parser.add_argument("--dry-run", action="store_true", help="Verify in memory without modifying target files")
    parser.add_argument("--self-test", action="store_true", help="Run synthetic roundtrip and idempotency tests")
    parser.add_argument(
        "--sync-manifests",
        action="store_true",
        help="Sync deploy_manifest.json 29*00.cpk size/md5/sha256 metadata from deploy_bundle/cpks/",
    )
    args = parser.parse_args(argv)

    if args.self_test:
        run_self_test()
        if not args.targets and not args.sync_manifests:
            return 0

    if args.sync_manifests:
        sync_targets = args.targets or ["build/out/story_reconstruct"]
        total_stale = 0
        for raw_target in sync_targets:
            res = sync_deploy_manifests(Path(raw_target), dry_run=args.dry_run)
            total_stale += res["stale"]
        return 1 if total_stale else 0

    if not args.targets:
        parser.error("Provide target CPK paths/directories, --sync-manifests, or --self-test")

    cpks = _collect_targets(args.targets)
    if not cpks:
        print("No 29*00.cpk files found.")
        return 1

    errors = 0
    for cpk in cpks:
        try:
            res = process_cpk(cpk, dry_run=args.dry_run)
            print(
                f"{res.status:15s} | {res.path.as_posix()} | "
                f"chips={res.chip_count:2d} | {res.before_range} -> {res.after_range} | "
                f"cells={res.cells_remapped} objs={res.objs_remapped}"
            )
        except Exception as exc:
            errors += 1
            print(f"ERROR           | {cpk.as_posix()} | {exc}", file=sys.stderr)

    print(f"Summary: total={len(cpks)} errors={errors}")
    if not args.dry_run and errors == 0:
        seen_manifests: set[Path] = set()
        for raw_target in args.targets:
            for mf in _find_deploy_manifests(Path(raw_target)):
                rmf = mf.resolve()
                if rmf not in seen_manifests:
                    seen_manifests.add(rmf)
                    sync_deploy_manifests(mf, dry_run=False)
    return 1 if errors else 0


if __name__ == "__main__":
    raise SystemExit(main())
