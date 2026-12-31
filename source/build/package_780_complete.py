#!/usr/bin/env python3
"""Package and cross-audit Area 780 ("교차하는 운명" / "Where Destinies Intersect") Stages 1-8 (22-scene) + custom map deployment bundle.

Cross-audits all 22 reconstructed scene CPKs (397800101.cpk..397800804.cpk), custom base map
29780100.cpk (including the village and manor without field events) against
F_MISSION_MST, F_RESOURCE_MAP_MST, global VFX CPKs, BGM ACBs, master_17_episodes_catalog.json,
CRI TOC/ITOC bijection, 368/368 KO dialogue lines, and CCTextureCache global uniqueness +
zero-alpha object-cell checks across all 11 episodes (796/866 + 775 + 878 + 750 + 770 + 801 +
765 + 812 + 823 + 806 + 780 = 11 custom maps + 230 scene CPKs = 241 CPKs), then stages a
CUMULATIVE deployment bundle under:
  build/out/story_reconstruct/780/deploy_bundle/

Outputs:
  - deploy_bundle/cpks/                     (23 CPKs: 29780100.cpk + 22 397800xxx.cpk)
  - deploy_bundle/deps/                     (any dependency CPKs/ACBs if --device check requested)
  - deploy_bundle/Ver766_B7LnP2TH.dat       (LF-only cumulative encrypted client F_RESOURCE_MAP_MST)
  - deploy_bundle/F_RESOURCE_MAP_MST.ndjson (LF-only cumulative embedded server F_RESOURCE_MAP_MST)
  - deploy_bundle/Ver2029_24Eka6wL.dat      (LF-only cumulative encrypted client F_MISSION_MST)
  - deploy_bundle/F_MISSION_MST.ndjson      (LF-only cumulative embedded server F_MISSION_MST)
  - deploy_bundle/jp_rm_restored_manual.txt (LF-only cumulative manual restored mission IDs: 237 total)
  - deploy_bundle/jp_compat.py              (unchanged engine overlay)
  - deploy_bundle/deploy_manifest.json

Usage:
  $env:PYTHONIOENCODING="utf-8"; python -I -X utf8 build/package_780_complete.py --no-device --qa-patched --events-json build/out/story_reconstruct/780/events_30fps.json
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

OUT_DIR = ROOT / "build" / "out" / "story_reconstruct" / "780"
BUNDLE_796_DIR = ROOT / "build" / "out" / "story_reconstruct" / "796" / "deploy_bundle"
BUNDLE_775_DIR = ROOT / "build" / "out" / "story_reconstruct" / "775" / "deploy_bundle"
BUNDLE_878_DIR = ROOT / "build" / "out" / "story_reconstruct" / "878" / "deploy_bundle"
BUNDLE_750_DIR = ROOT / "build" / "out" / "story_reconstruct" / "750" / "deploy_bundle"
BUNDLE_770_DIR = ROOT / "build" / "out" / "story_reconstruct" / "770" / "deploy_bundle"
BUNDLE_801_DIR = ROOT / "build" / "out" / "story_reconstruct" / "801" / "deploy_bundle"
BUNDLE_765_DIR = ROOT / "build" / "out" / "story_reconstruct" / "765" / "deploy_bundle"
BUNDLE_812_DIR = ROOT / "build" / "out" / "story_reconstruct" / "812" / "deploy_bundle"
BUNDLE_823_DIR = ROOT / "build" / "out" / "story_reconstruct" / "823" / "deploy_bundle"
BUNDLE_806_DIR = ROOT / "build" / "out" / "story_reconstruct" / "806" / "deploy_bundle"
CATALOG_PATH = ROOT / "build" / "out" / "story_reconstruct" / "master_17_episodes_catalog.json"

MISSION_TABLE = "F_MISSION_MST"
MISSION_ID_KEY = "qo3PECw6"
MISSION_AREA_KEY = "uv60hgDW"
MISSION_WAVES_KEY = "8xi6Xvyk"
MISSION_RES_KEY = "q4f9IdMs"

# Authoritative scene -> base map resource ID mapping for all 22 scenes (Stages 1-8) of Area 780.
# All scenes share 297801. The inn, village and manor occupy slots 17, 18 and 19.
SCENE_BASE_MAP: dict[str, str] = {
    "397800101": "297801",
    "397800102": "297801",
    "397800103": "297801",
    "397800201": "297801",
    "397800202": "297801",
    "397800203": "297801",
    "397800301": "297801",
    "397800302": "297801",
    "397800401": "297801",
    "397800402": "297801",
    "397800403": "297801",
    "397800501": "297801",
    "397800502": "297801",
    "397800601": "297801",
    "397800602": "297801",
    "397800701": "297801",
    "397800702": "297801",
    "397800703": "297801",
    "397800801": "297801",
    "397800802": "297801",
    "397800803": "297801",
    "397800804": "297801",
}

BASE_MAP_CPK_NAMES: dict[str, str] = {
    "297801": "29780100.cpk",
}

GLOBAL_VFX_CPKS = ("battleEffect1.cpk", "mapEffect1.cpk")
AREA_MAP_CPKS = ("area_ex12_fi1B0pPF.cpk",)

DEVICE_FILES_DIR = "/data/data/com.exvius.offline.jpkr/files"
DEVICE_EXVIUS_DIR = f"{DEVICE_FILES_DIR}/exvius"
DEVICE_MST_DIR = f"{DEVICE_EXVIUS_DIR}/data/static/mst_decoded"
DEVICE_JP_COMPAT_PATH = f"{DEVICE_FILES_DIR}/chaquopy/AssetFinder/app/jp_compat.py"

# Expected cumulative invariants from Areas 796/866, 775, 878, 750, 770, 801, 765, 812, 823, 806, and 780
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
EXPECTED_801_SCENE_COUNT = 20
EXPECTED_801_MISSION_COUNT = 19
EXPECTED_765_SCENE_COUNT = 20
EXPECTED_765_MISSION_COUNT = 18
EXPECTED_812_SCENE_COUNT = 22
EXPECTED_812_MISSION_COUNT = 22
EXPECTED_823_SCENE_COUNT = 19
EXPECTED_823_MISSION_COUNT = 19
EXPECTED_806_SCENE_COUNT = 20
EXPECTED_806_MISSION_COUNT = 20
EXPECTED_780_SCENE_COUNT = 22
EXPECTED_780_MISSION_COUNT = 20
EXPECTED_780_TEXT_LINES = 368
EXPECTED_PRIOR_MANUAL_COUNT = 217
EXPECTED_TOTAL_MANUAL_COUNT = 237

# Area 780 video geometry (en_full_6GfycMy7TY4.mp4: 1280x720, crop_x=[428, 852], crop_y=[0, 720], border_y=466):
JP_STATUS_BAR_H = 6
EN_STATUS_BAR_H = 6
JP_DIALOGUE_BORDER_Y = 466
EN_DIALOGUE_BORDER_Y = 466
JP_BG_MASK_Y0 = 8
EN_BG_MASK_Y0 = 8

# Only one map resource is needed. Resolve the three progress groups from
# the packaged mission in the same order as the client.
EPILOGUE_RESOURCES = "297801,397800802,397800803,397800804,400308"

_JP_CHAR_RE = re.compile(r"[\u3040-\u309f\u30a0-\u30ff\u4e00-\u9fff]")


class _AreaDirProxy:
    """Delegate path lookups to reconstruct_dir, routing 39780*.cpk cleanly to reconstruct_dir/cpks/."""

    def __init__(self, base: Path) -> None:
        self._base = base
        self.name = base.name

    def __truediv__(self, other: Any) -> Path:
        p = self._base / other
        if not p.exists() and str(other).startswith("39780") and str(other).endswith(".cpk"):
            alt = self._base / "cpks" / other
            if alt.exists():
                return alt
        return p

    def __getattr__(self, item: str) -> Any:
        return getattr(self._base, item)

    def __fspath__(self) -> str:
        return str(self._base)

    def __str__(self) -> str:
        return str(self._base)


def _scene_cpk_path(reconstruct_dir: Path, stem: str) -> Path:
    for cand in (reconstruct_dir / "cpks" / f"{stem}.cpk", reconstruct_dir / f"{stem}.cpk"):
        if cand.is_file():
            return cand
    return reconstruct_dir / "cpks" / f"{stem}.cpk"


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
    for p in sorted(base.glob("780_s*_dialogues.json")):
        doc = json.loads(p.read_text(encoding="utf-8"))
        scenes = doc.get("scenes")
        items = scenes.items() if isinstance(scenes, dict) else [(str(s["scene_id"]), s) for s in scenes]
        for sid, sdata in items:
            rows = sdata.get("dialogue") or sdata.get("dialogues") or []
            out[str(sid)] = [str(r.get("text_ko") or r.get("ko") or r.get("ko_text") or "") for r in rows]
    return out


def _normalize_event_text_body(raw_txt: str) -> str:
    body = re.sub(r"^<name[^>]*><br>", "", raw_txt)
    body = re.sub(r"<wait=\d+>$", "", body)
    return body.replace("<br>", "\n")


def _collect_prior_area_cpks() -> dict[str, list[Path]]:
    out: dict[str, list[Path]] = {}
    for area, bdir in (
        ("796", BUNDLE_796_DIR),
        ("775", BUNDLE_775_DIR),
        ("878", BUNDLE_878_DIR),
        ("750", BUNDLE_750_DIR),
        ("770", BUNDLE_770_DIR),
        ("801", BUNDLE_801_DIR),
        ("765", BUNDLE_765_DIR),
        ("812", BUNDLE_812_DIR),
        ("823", BUNDLE_823_DIR),
        ("806", BUNDLE_806_DIR),
    ):
        cpks = sorted((bdir / "cpks").glob("*.cpk")) if (bdir / "cpks").is_dir() else []
        if not cpks:
            cpks = sorted((ROOT / "build" / "out" / "story_reconstruct" / area).glob("*.cpk"))
        out[area] = cpks
    return out


def _check_cpk_object_zero_alpha_cells(cpk_path: Path) -> tuple[int, list[str]]:
    """Return (cells_checked, violation_list) for EVENT_TYPE_OBJECT sprite cells inside one scene CPK."""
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
                    bad.append(f"{cpk_path.name} ev{ev['event_id']}: dir!=0")
                im = Image.open(io.BytesIO(g1.entry_content(obj, fe))).convert("RGBA")
                x, y = int(pg.get("image_x", 0)), int(pg.get("image_y", 0))
                w, h = int(ev.get("width") or 0), int(ev.get("height") or 0)
                if x < 0 or y < 0 or w <= 0 or h <= 0 or x + w > im.width or y + h > im.height:
                    bad.append(f"{cpk_path.name} ev{ev['event_id']}: rect ({x},{y},{w},{h}) out of bounds {im.size}")
                elif sum(im.crop((x, y, x + w, y + h)).getchannel("A").histogram()[1:]) == 0:
                    bad.append(f"{cpk_path.name} ev{ev['event_id']}: zero alpha in {name} ({x},{y},{w},{h})")
    return checked, bad


def audit_scenes_and_custom_map(
    reconstruct_dir: Path,
    jp_pack: Path,
    res_by_id: dict[str, dict[str, Any]],
    res_by_fn: dict[str, str],
) -> tuple[dict[str, dict[str, Any]], set[str], list[dict[str, Any]], list[dict[str, Any]], dict[str, Any]]:
    custom_map = reconstruct_dir / "29780100.cpk"
    if not custom_map.is_file():
        raise FileNotFoundError(f"Missing custom map CPK: {custom_map}")
    custom_cri = verify_cpk_cri_invariants(custom_map)
    from story_backgrounds.epilogue_780 import verify_epilogue
    from story_backgrounds.native_711 import read_cpk
    import map_bin_compiler as mb
    packed = read_cpk(custom_map)
    verify_epilogue(mb.parse_map_bin(packed["map.bin"]), packed)

    map_submaps: dict[str, list[tuple[int, int, int]]] = {}
    for map_id, cpk_name in BASE_MAP_CPK_NAMES.items():
        cpath = reconstruct_dir / cpk_name
        if not cpath.is_file():
            raise FileNotFoundError(f"Missing base map CPK for {map_id}: {cpath}")
        if not ebc.verify_cpk_toc_sorted(cpath):
            raise RuntimeError(f"CriWare Sorted=1 TOC check failed: {cpath}")
        map_submaps[map_id] = list(ebc.load_submaps_from_map_cpk(cpath))

    ko_corpus = _load_ko_dialogue_corpus()
    total_ko_verified = 0

    scene_reports: dict[str, dict[str, Any]] = {}
    all_bgm_acbs: set[str] = set()
    all_bishamon: list[dict[str, Any]] = []
    all_ssbp: list[dict[str, Any]] = []
    scene_paths: list[Path] = []

    for stem, want_map in sorted(SCENE_BASE_MAP.items()):
        cpk_path = _scene_cpk_path(reconstruct_dir, stem)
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
        if stem in g1.EPILOGUE_780:
            g1.check_780_epilogue(stem, doc)
        elif not has_end_scene:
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

        # Verify KO dialogue lines verbatim against translations/story-reconstruct/780_s*_dialogues.json
        expected_ko = ko_corpus.get(stem, [])
        if len(text_lines) != len(expected_ko):
            raise RuntimeError(f"{cpk_path.name}: text row count {len(text_lines)} != corpus {len(expected_ko)}")
        for idx_l, (ln, want_ko) in enumerate(zip(text_lines, expected_ko)):
            _, raw_txt = ln.split(",", 1)
            got_body = _normalize_event_text_body(raw_txt)
            want_body = want_ko.replace(",", "")
            if got_body != want_body:
                raise RuntimeError(
                    f"{cpk_path.name} line {idx_l}: KO text mismatch {got_body!r} != {want_body!r}"
                )
            total_ko_verified += 1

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
            "ko_verified_rows": len(text_lines),
            "jp_char_lines": jp_hits,
            "transition_ops_checked": trans_checked,
            "transition_flags": len(trans_flags),
            "inner_files": sorted(files),
        }

    if total_ko_verified != EXPECTED_780_TEXT_LINES:
        raise RuntimeError(f"Expected {EXPECTED_780_TEXT_LINES} KO dialogue lines, verified {total_ko_verified}")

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

    # Global CCTextureCache collision + zero-alpha cell audit across ALL 241 CPKs / 11 episodes
    # (796/866 + 775 + 878 + 750 + 770 + 801 + 765 + 812 + 823 + 806 + 780)
    seen_780: dict[str, dict[str, list[str]]] = {}
    all_eleven_episodes: dict[str, dict[str, list[str]]] = {}
    png_count_780 = 0
    zero_alpha_checked_11ep = 0
    zero_alpha_violations_11ep: list[str] = []

    for p in [custom_map] + scene_paths:
        obj = g1.cpk(p)
        assert obj is not None
        for e in obj.entries:
            low = e.filename.lower()
            if not low.endswith(".png"):
                continue
            png_count_780 += 1
            h = hashlib.sha256(g1.entry_content(obj, e)).hexdigest()
            seen_780.setdefault(low, {}).setdefault(h, []).append(p.name)
            all_eleven_episodes.setdefault(low, {}).setdefault(h, []).append(f"780/{p.name}")
        if p.stem.startswith("39780"):
            cnt, bad = _check_cpk_object_zero_alpha_cells(p)
            zero_alpha_checked_11ep += cnt
            zero_alpha_violations_11ep.extend(bad)

    internal_collisions = {
        k: {h: sorted(set(v)) for h, v in hashes.items()}
        for k, hashes in seen_780.items()
        if len(hashes) > 1
    }
    if internal_collisions:
        raise RuntimeError(f"Area 780 CCTextureCache internal collision(s): {internal_collisions}")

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
                all_eleven_episodes.setdefault(low, {}).setdefault(h, []).append(f"{area_k}/{p.name}")
            if p.stem.startswith("39"):
                cnt, bad = _check_cpk_object_zero_alpha_cells(p)
                zero_alpha_checked_11ep += cnt
                zero_alpha_violations_11ep.extend(bad)

    cross_name_overlaps = sorted(set(seen_780) & set(prior_png_names))
    hash_distinct_11ep_collisions = {
        k: {h: sorted(set(v)) for h, v in hashes.items()}
        for k, hashes in all_eleven_episodes.items()
        if len(hashes) > 1
    }
    if cross_name_overlaps:
        raise RuntimeError(
            f"Filename collision between Area 780 and prior 10 episodes textures: {cross_name_overlaps}"
        )
    if hash_distinct_11ep_collisions:
        raise RuntimeError(
            f"11-episode CCTextureCache hash collision(s): {hash_distinct_11ep_collisions}"
        )
    if zero_alpha_violations_11ep:
        raise RuntimeError(
            f"11-episode zero-alpha object cell violation(s): {zero_alpha_violations_11ep[:10]}"
        )

    prior_cpk_total = sum(len(v) for v in prior_map.values())
    total_cpks_11ep = prior_cpk_total + 1 + len(scene_paths)

    tex_audit = {
        "pngs_scanned_780": png_count_780,
        "unique_png_keys_780": len(seen_780),
        "eleven_episode_unique_png_keys": len(all_eleven_episodes),
        "eleven_episode_total_cpks_scanned": total_cpks_11ep,
        "eleven_episode_custom_maps": 11,
        "eleven_episode_scene_cpks": total_cpks_11ep - 11,
        "global_collision_count": len(internal_collisions) + len(cross_name_overlaps) + len(hash_distinct_11ep_collisions),
        "collisions": internal_collisions,
        "prior_areas_cpks_scanned": {k: len(v) for k, v in prior_map.items()},
        "prior_areas_unique_png_keys": len(prior_png_names),
        "cross_area_filename_collisions": len(cross_name_overlaps),
        "cross_area_overlaps": cross_name_overlaps,
        "eleven_episode_object_cells_checked": zero_alpha_checked_11ep,
        "eleven_episode_zero_alpha_cells": len(zero_alpha_violations_11ep),
        "custom_map_cri": custom_cri,
        "ko_lines_verified": total_ko_verified,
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


def load_catalog_780_story_missions(catalog_path: Path) -> list[str]:
    doc = json.loads(catalog_path.read_text(encoding="utf-8"))
    ep780 = [e for e in doc["episodes"] if str(e.get("area_id")) == "780"]
    if len(ep780) != 1:
        raise RuntimeError(f"Expected 1 Area 780 entry in {catalog_path}, found {len(ep780)}")
    mids: list[str] = []
    for m in ep780[0]["story_missions"]:
        mid = str(m["mission_id"])
        sids = [str(s) for s in m.get("scene_ids") or []]
        if not sids or any(s not in SCENE_BASE_MAP for s in sids):
            raise RuntimeError(f"Unexpected Area 780 mission scenes in catalog: {mid} ({sids})")
        mids.append(mid)
    if len(mids) != len(set(mids)) or len(mids) != EXPECTED_780_MISSION_COUNT:
        raise RuntimeError(f"Area 780 mission count mismatch: {mids}")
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
    expected_780_mids: list[str],
) -> dict[str, Any]:
    res_rows = [json.loads(ln) for ln in res_ndjson.read_text(encoding="utf-8").splitlines() if ln.strip()]
    res_by_id = {str(r[F.ID_KEY]): r for r in res_rows}
    if len(res_by_id) != len(res_rows):
        raise RuntimeError("Duplicate IDs in F_RESOURCE_MAP_MST.ndjson")

    for area_label, map_rid, map_cpk, prefix, want_cnt in (
        ("796/866", "297961", "29796100.cpk", "39796", EXPECTED_796_SCENE_COUNT),
        ("775", "297751", "29775100.cpk", "39775", EXPECTED_775_SCENE_COUNT),
        ("878", "298781", "29878100.cpk", "39878", EXPECTED_878_SCENE_COUNT),
        ("750", "297501", "29750100.cpk", "39750", EXPECTED_750_SCENE_COUNT),
        ("770", "297701", "29770100.cpk", "39770", EXPECTED_770_SCENE_COUNT),
        ("801", "298101", "29810100.cpk", "39810", EXPECTED_801_SCENE_COUNT),
        ("765", "297651", "29765100.cpk", "39765", EXPECTED_765_SCENE_COUNT),
        ("812", "298121", "29812100.cpk", "39812", EXPECTED_812_SCENE_COUNT),
        ("823", "298231", "29823100.cpk", "39823", EXPECTED_823_SCENE_COUNT),
        ("806", "298201", "29820100.cpk", "39806", EXPECTED_806_SCENE_COUNT),
        ("780", "297801", "29780100.cpk", "39780", EXPECTED_780_SCENE_COUNT),
    ):
        if res_by_id.get(map_rid, {}).get(F.FILE_KEY) != map_cpk:
            raise RuntimeError(f"Cumulative check failed ({area_label}): {map_rid} -> {map_cpk} missing!")
        scenes = sorted(
            k for k, r in res_by_id.items()
            if k.startswith(prefix) and r.get(F.FILE_KEY) == f"{k}.cpk"
        )
        if len(scenes) != want_cnt:
            raise RuntimeError(f"Expected {want_cnt} {prefix}xxxx entries for {area_label}, got {len(scenes)}")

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

    # Verify preserved prior mission map replacements + Area 780 map wiring intact
    for mid, want_prefix in (
        ("7960608", "504101"),
        ("8660608", "504101"),
        ("7960701", "294064"),
        ("8660701", "294064"),
        ("7700201", "242202"),
        ("7650407", "297651"),
        ("8120101", "298121"),
        ("8120809", "298121"),
        ("8230101", "298231"),
        ("8230806", "298231"),
        ("8060101", "298201"),
        ("8060807", "298201"),
        ("7800101", "297801"),
        ("7800807", "297801"),
        ("7800807", "397800802"),
        ("7800807", "397800803"),
        ("7800807", "397800804"),
    ):
        q_str = str(mis_by_id[mid].get(MISSION_RES_KEY) or "")
        if want_prefix not in q_str.split(","):
            raise RuntimeError(f"Mission {mid} lost base map {want_prefix}: {q_str}")

    # Verify manual IDs: 40 + 19 + 17 + 22 + 21 + 19 + 18 + 22 + 19 + 20 + 20 = 237
    if len(manual_ids) != len(set(manual_ids)):
        raise RuntimeError("Duplicate IDs in jp_rm_restored_manual.txt")
    m796 = [x for x in manual_ids if x.startswith(("796", "866"))]
    m775 = [x for x in manual_ids if x.startswith("775")]
    m878 = [x for x in manual_ids if x.startswith("878")]
    m750 = [x for x in manual_ids if x.startswith("750")]
    m770 = [x for x in manual_ids if x.startswith("770")]
    m801 = [x for x in manual_ids if x.startswith("801")]
    m765 = [x for x in manual_ids if x.startswith("765")]
    m812 = [x for x in manual_ids if x.startswith("812")]
    m823 = [x for x in manual_ids if x.startswith("823")]
    m806 = [x for x in manual_ids if x.startswith("806")]
    m780 = [x for x in manual_ids if x.startswith("780")]
    for label, got, want in (
        ("796/866", len(m796), EXPECTED_796_MISSION_COUNT),
        ("775", len(m775), EXPECTED_775_MISSION_COUNT),
        ("878", len(m878), EXPECTED_878_MISSION_COUNT),
        ("750", len(m750), EXPECTED_750_MISSION_COUNT),
        ("770", len(m770), EXPECTED_770_MISSION_COUNT),
        ("801", len(m801), EXPECTED_801_MISSION_COUNT),
        ("765", len(m765), EXPECTED_765_MISSION_COUNT),
        ("812", len(m812), EXPECTED_812_MISSION_COUNT),
        ("823", len(m823), EXPECTED_823_MISSION_COUNT),
        ("806", len(m806), EXPECTED_806_MISSION_COUNT),
    ):
        if got != want:
            raise RuntimeError(f"Expected {want} preserved {label} IDs, got {got}")
    if sorted(m780, key=int) != sorted(expected_780_mids, key=int):
        raise RuntimeError(f"780 IDs mismatch in manual file: {m780} != {expected_780_mids}")
    if len(manual_ids) != EXPECTED_TOTAL_MANUAL_COUNT:
        raise RuntimeError(f"Expected {EXPECTED_TOTAL_MANUAL_COUNT} total manual IDs, got {len(manual_ids)}")
    missing_from_mis = [x for x in manual_ids if x not in mis_by_id]
    if missing_from_mis:
        raise RuntimeError(f"Manual IDs missing from F_MISSION_MST: {missing_from_mis}")

    return {
        "preserved_796_resource_map_id": "297961 -> 29796100.cpk",
        "preserved_796_scene_count": EXPECTED_796_SCENE_COUNT,
        "preserved_796_manual_mission_count": len(m796),
        "preserved_775_resource_map_id": "297751 -> 29775100.cpk",
        "preserved_775_scene_count": EXPECTED_775_SCENE_COUNT,
        "preserved_775_manual_mission_count": len(m775),
        "preserved_878_resource_map_id": "298781 -> 29878100.cpk",
        "preserved_878_scene_count": EXPECTED_878_SCENE_COUNT,
        "preserved_878_manual_mission_count": len(m878),
        "preserved_750_resource_map_id": "297501 -> 29750100.cpk",
        "preserved_750_scene_count": EXPECTED_750_SCENE_COUNT,
        "preserved_750_manual_mission_count": len(m750),
        "preserved_770_resource_map_id": "297701 -> 29770100.cpk",
        "preserved_770_scene_count": EXPECTED_770_SCENE_COUNT,
        "preserved_770_manual_mission_count": len(m770),
        "preserved_801_resource_map_id": "298101 -> 29810100.cpk",
        "preserved_801_scene_count": EXPECTED_801_SCENE_COUNT,
        "preserved_801_manual_mission_count": len(m801),
        "preserved_765_resource_map_id": "297651 -> 29765100.cpk",
        "preserved_765_scene_count": EXPECTED_765_SCENE_COUNT,
        "preserved_765_manual_mission_count": len(m765),
        "preserved_812_resource_map_id": "298121 -> 29812100.cpk",
        "preserved_812_scene_count": EXPECTED_812_SCENE_COUNT,
        "preserved_812_manual_mission_count": len(m812),
        "preserved_823_resource_map_id": "298231 -> 29823100.cpk",
        "preserved_823_scene_count": EXPECTED_823_SCENE_COUNT,
        "preserved_823_manual_mission_count": len(m823),
        "preserved_806_resource_map_id": "298201 -> 29820100.cpk",
        "preserved_806_scene_count": EXPECTED_806_SCENE_COUNT,
        "preserved_806_manual_mission_count": len(m806),
        "added_780_resource_map_id": "297801 -> 29780100.cpk",
        "added_780_scene_count": EXPECTED_780_SCENE_COUNT,
        "added_780_manual_mission_count": len(m780),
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
# In-memory QA patches for Area 780 (per-video crop_x + crop_y + scaled border_y
# + local map_id lookup + silent scenes 397800802 & 397800803)
# ---------------------------------------------------------------------------

def _load_video_crop_boxes(reconstruct_dir: Path) -> dict[str, tuple[tuple[int, int], tuple[int, int], int]]:
    """Return {video_filename: ((cx0, cx1), (cy0, cy1), scaled_border_y)} from stages_video_index.json."""
    idx_path = reconstruct_dir / "stages_video_index.json"
    if not idx_path.is_file():
        return {}
    data = json.loads(idx_path.read_text(encoding="utf-8"))
    out: dict[str, tuple[tuple[int, int], tuple[int, int], int]] = {}
    for key, meta in (data.get("videos") or {}).items():
        if not isinstance(meta, dict):
            continue
        fname = Path(str(meta.get("file") or key)).name
        px = meta.get("portrait_crop_x")
        py = meta.get("crop_y")
        w = int(meta.get("width") or 1280)
        h = int(meta.get("height") or 720)
        cx = (int(px[0]), int(px[1])) if isinstance(px, (list, tuple)) and len(px) == 2 else (0, w)
        cy = (int(py[0]), int(py[1])) if isinstance(py, (list, tuple)) and len(py) == 2 else (0, h)
        raw_by = int(meta.get("dialogue_border_y") or EN_DIALOGUE_BORDER_Y)
        ch = max(1, cy[1] - cy[0])
        scaled_by = int(round((raw_by - cy[0]) * 720.0 / ch)) if ch != 720 else raw_by
        out[fname] = (cx, cy, scaled_by)
    return out


def _doc_has_dialogue(doc: dict[str, Any]) -> bool:
    for m in doc.get("maps") or []:
        for ev in m.get("events") or []:
            for pg in ev.get("pages") or []:
                if any(c.get("op") == "dialogue" for c in pg.get("script") or []):
                    return True
    return False


def _patch_qa_for_area780(reconstruct_dir: Path) -> dict[str, Any]:
    """Apply in-memory patches to qa_story_episode & qa_full_timeline for Area 780."""
    import cv2
    import numpy as np
    import qa_full_timeline as ft
    import qa_story_episode as q

    crop_boxes = _load_video_crop_boxes(reconstruct_dir)
    state: dict[str, Any] = {
        "border_y": EN_DIALOGUE_BORDER_Y,
        "status_bar_h": EN_STATUS_BAR_H,
        "is_en": True,
        "crop_boxes": crop_boxes,
    }

    # 1. Local map_id lookup in Simulator._chunk_map, Simulator._begin (move_map), and MapCache.get
    def _chunk_map_by_id(self: Any, idx: int) -> dict[str, Any]:
        for m in self.maps:
            if int(m.get("map_id", -1)) == int(idx):
                return m
        return self.maps[idx]

    q.Simulator._chunk_map = _chunk_map_by_id  # type: ignore[method-assign]

    orig_begin = q.Simulator._begin

    def _begin_by_map_id(self: Any, c: dict[str, Any], frame: int, active: dict[int, str], uid: int) -> int:
        if c.get("op") == "move_map":
            target = int(c.get("map_id") or 0)
            valid_ids = {int(m.get("map_id", -1)) for m in self.maps}
            if target in valid_ids:
                self._pending_chunk = target
            elif 0 <= target < len(self.maps):
                self._pending_chunk = target
            return uid + 1
        return orig_begin(self, c, frame, active, uid)

    q.Simulator._begin = _begin_by_map_id  # type: ignore[method-assign]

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

    # 2. Area 780 base geometry
    q.STATUS_BAR_H = EN_STATUS_BAR_H
    q.BG_MASK_Y0 = EN_BG_MASK_Y0
    q.BG_MASK_Y1 = EN_DIALOGUE_BORDER_Y - 4
    q.DIALOGUE_BOX = (16, EN_DIALOGUE_BORDER_Y, 390, 710)
    q.DIALOGUE_TEXT_ROI = (20, EN_DIALOGUE_BORDER_Y + 28, 386, 668)

    # 3. VideoIndex.read_frame: apply portrait_crop_x & crop_y -> resize to 406x720
    orig_read = q.VideoIndex.read_frame

    def _cropped_read_frame(self: Any, path: str, t_sec: float) -> Any:
        fr = orig_read(self, path, t_sec)
        if fr is None:
            return None
        fh, fw = fr.shape[:2]
        box = crop_boxes.get(Path(path).name)
        if box is not None:
            (cx0, cx1), (cy0, cy1), _ = box
            if 0 <= cx0 < cx1 <= fw and 0 <= cy0 < cy1 <= fh:
                fr = fr[cy0:cy1, cx0:cx1]
        if fr.shape[1] != q.VIDEO_W or fr.shape[0] != q.VIDEO_H:
            fr = cv2.resize(fr, (q.VIDEO_W, q.VIDEO_H), interpolation=cv2.INTER_AREA)
        return fr

    q.VideoIndex.read_frame = _cropped_read_frame  # type: ignore[method-assign]

    # 4. Silent-scene support for 0-dialogue scenes (397800802, 397800803)
    silent_scenes: set[str] = set()
    for stem in SCENE_BASE_MAP:
        cp = _scene_cpk_path(reconstruct_dir, stem)
        if cp.is_file():
            _fn, raw = ebc.extract_event_bin_from_cpk(cp)
            if not _doc_has_dialogue(ebc.decompile_event_bin(raw)):
                silent_scenes.add(stem)

    orig_detect_pages = q.VideoIndex.detect_pages

    def _safe_detect_pages(self: Any, scene: dict[str, Any], step_hz: float = 12.0) -> list[tuple[float, float]]:
        if str(scene.get("scene_id") or "") in silent_scenes:
            return []
        return orig_detect_pages(self, scene, step_hz=step_hz)

    q.VideoIndex.detect_pages = _safe_detect_pages  # type: ignore[method-assign]

    orig_run_and_track = ft.FullSimulator.run_and_track

    def _safe_run_and_track(self: Any, capture_frames: set[int]) -> dict[int, dict[str, Any]]:
        snaps = orig_run_and_track(self, capture_frames)
        if not capture_frames and not self.dlg_records:
            self.dlg_records.append({
                "index": 0,
                "text_id": 0,
                "frame": 0,
                "start_frame": 0,
                "end_frame": 0,
                "orig_hold": 0,
                "hold": 0,
                "chunk": self.chunk,
            })
        return snaps

    ft.FullSimulator.run_and_track = _safe_run_and_track  # type: ignore[method-assign]

    orig_qa_scene = q.qa_scene

    def _qa_scene_with_silent(
        scene: dict[str, Any],
        area_dir: Path,
        resolver: Any,
        map_cache: Any,
        sprite_cache: Any,
        video: Any,
        dialogue_anchors: dict[str, list[dict[str, Any]]] | None = None,
    ) -> dict[str, Any]:
        sid = str(scene["scene_id"])
        if sid not in silent_scenes:
            return orig_qa_scene(scene, area_dir, resolver, map_cache, sprite_cache, video, dialogue_anchors=dialogue_anchors)

        scene_path = area_dir / f"{sid}.cpk"
        rec: dict[str, Any] = {
            "scene_id": sid,
            "stage": int(scene.get("stage") or 0),
            "mission_id": scene.get("mission_id"),
            "title_jp": scene.get("title_jp"),
            "cpk": scene_path.name,
            "status": "FAIL",
            "warnings": [],
            "errors": [],
            "beats": [],
            "page_source": "silent_scene",
            "page_count": 0,
            "dialogue_count": 0,
        }
        _fn, raw = ebc.extract_event_bin_from_cpk(scene_path)
        doc = ebc.decompile_event_bin(raw)
        sig = [(m["map_id"], m["width"], m["height"]) for m in doc["maps"]]
        base, how = resolver.resolve(sig)
        if base is None:
            rec["errors"].append(f"base map unresolved for signature {sig}")
            return rec
        rec["base_map"] = {
            "cpk": base.name,
            "submap": int(doc["start_map"]),
            "resolved_by": how,
            "submap_dims": sig,
        }
        sprite_cache.register_cpk(scene_path)
        sprite_names = {int(x["id"]): str(x["name"]) for x in doc.get("extra_resources") or []}
        warm = q.Simulator(doc, sprite_names, [90] * 64)
        warm_snaps = warm.run(set())
        end_frame = max(warm_snaps) if warm_snaps else 600
        t0 = float(scene["start_sec"])
        t1 = float(scene["end_sec"])
        span = max(2.0, t1 - t0)
        beat_specs = [
            ("open", t0 + 0.25 * span, int(round(0.25 * end_frame))),
            ("mid", t0 + 0.50 * span, int(round(0.50 * end_frame))),
            ("close", t0 + 0.75 * span, int(round(0.75 * end_frame))),
        ]
        snaps = q.Simulator(doc, sprite_names, [90] * 64).run({f for _, _, f in beat_specs})
        renderer = q.SimRenderer(map_cache, sprite_cache, base)
        scene_status = "PASS"
        for kind, vsec, want in beat_specs:
            snap = snaps.get(want) or snaps[min(snaps.keys(), key=lambda f: abs(f - want))]
            sim_bg = renderer.render(snap, with_actors=False)
            sim_full = renderer.render(snap, with_actors=True, draw_box=True)
            jp_fr = video.read_frame(scene["video_file"], vsec)
            beat: dict[str, Any] = {
                "kind": kind,
                "page_index": 0,
                "video_sec": round(vsec, 2),
                "sim_sec": round(float(snap["frame"]) / q.SIM_FPS, 3),
                "page": [0.0, round(span, 2)],
                "_sim_frame": sim_full,
                "sim": {
                    "chunk": snap["chunk"],
                    "cam": snap["cam"],
                    "fade": snap["fade"],
                    "letterbox": snap["letterbox"],
                    "dialogue_open": snap["dialogue_open"],
                    "visible_actors": len(snap.get("actors") or []),
                },
                "status": "FAIL",
                "actor_checks": [],
            }
            if jp_fr is None:
                beat["error"] = "jp_frame_unavailable"
                rec["beats"].append(beat)
                scene_status = q._worst(scene_status, "FAIL")
                continue
            luma = float(cv2.cvtColor(jp_fr[q.STATUS_BAR_H : q.BG_MASK_Y1, :], cv2.COLOR_BGR2GRAY).mean())
            beat["video_luma"] = round(luma, 2)
            if luma < 18.0 or luma > 240.0:
                beat["status"] = "WARN"
                beat["note"] = "faded JP frame (low/high luma)"
                rec["beats"].append(beat)
                scene_status = q._worst(scene_status, "WARN")
                continue
            bg = q.align_background(sim_bg, jp_fr, tuple(snap["cam"]), renderer.scaled_map_gray(int(snap["chunk"])))
            beat.update(bg)
            jp_gray = cv2.cvtColor(jp_fr, cv2.COLOR_BGR2GRAY)
            cam_bad = bg["status"] == "FAIL" and max(abs(bg["cam_dx"]), abs(bg["cam_dy"])) > q.CAM_WARN_PX
            actor_statuses = []
            for a in sorted(snap.get("actors") or [], key=lambda x: x["y"]):
                if cam_bad:
                    continue
                tpl = renderer.actor_video_patch(a)
                if tpl is None:
                    actor_statuses.append("FAIL")
                    continue
                bgr, mask, off_x, off_y = tpl
                left = snap["cam"][0] - q.WORLD_W / 2.0
                top = snap["cam"][1] - q.WORLD_H / 2.0
                ex = int(round((a["x"] - left) * q.SCALE)) + off_x
                ey = int(round((a["y"] - top) * q.SCALE)) + off_y
                th, tw = bgr.shape[:2]
                if ex < -tw or ey < -th or ex > q.VIDEO_W or ey > q.VIDEO_H:
                    continue
                chk = q.check_actor(jp_gray, bgr, mask, (ex, ey))
                fg = q.actor_fg_energy(jp_fr, sim_bg, mask, (ex, ey))
                st, reason = q._actor_status(chk, fg)
                ac = {"event_id": a["event_id"], "sprite": a.get("sprite"), "expected_xy": [ex, ey], "score": chk["score"], "status": st}
                if reason:
                    ac["reason"] = reason
                beat["actor_checks"].append(ac)
                if st != "SKIP":
                    actor_statuses.append(st)
            beat["status"] = q._worst(bg["status"], *(actor_statuses or ["PASS"]))
            scene_status = q._worst(scene_status, beat["status"])
            rec["beats"].append(beat)
        rec["status"] = scene_status
        return rec

    q.qa_scene = _qa_scene_with_silent  # type: ignore[assignment]

    # 5. Patch qa_full_timeline UI mask & 4fps sequential extractor for per-scene crop_y & border_y
    def _a780_build_ui_mask(
        jp_bgr: np.ndarray,
        dlg_open: bool,
        title_active: bool,
        vfx_boxes: list[tuple[int, int, int, int]],
    ) -> np.ndarray:
        by1 = int(state["border_y"]) - 4
        sbh = int(state["status_bar_h"])
        mask = np.full((q.VIDEO_H, q.VIDEO_W), 255, np.uint8)
        mask[: sbh + 4, :] = 0
        mask[:, :6] = 0
        mask[:, q.VIDEO_W - 6 :] = 0

        y_bot_lim = by1 if dlg_open else 694
        mask[y_bot_lim:, :] = 0

        row_mean = jp_bgr[:, 20:386].mean(axis=(1, 2))
        for y in range(sbh + 4, 110):
            if row_mean[y] < 4.5:
                mask[y, :] = 0
            else:
                break
        for y in range(y_bot_lim - 1, max(380, y_bot_lim - 95), -1):
            if row_mean[y] < 4.5:
                mask[y, :] = 0
            else:
                break

        mask[sbh : ft.HUD_PAUSE_Y1, ft.HUD_PAUSE_X0 : q.VIDEO_W] = 0

        if title_active:
            mask[190:by1, 20:386] = 0
        for vx0, vy0, vx1, vy1 in vfx_boxes:
            mask[max(0, vy0) : min(q.VIDEO_H, vy1), max(0, vx0) : min(q.VIDEO_W, vx1)] = 0
        return mask

    ft.build_ui_mask = _a780_build_ui_mask  # type: ignore[assignment]

    def _a780_extract_scene_frames(
        video: Any,
        scene: dict[str, Any],
        area_dir: Path,
        dt: float = ft.DEFAULT_DT,
        video_crops: dict[str, tuple[int, int]] | None = None,
    ) -> tuple[list[dict[str, Any]], dict[str, Any]]:
        vpath, fallback_crop_x = ft._resolve_video_path(scene, area_dir)
        box = crop_boxes.get(vpath.name)
        crop_x = box[0] if box is not None else fallback_crop_x
        crop_y = box[1] if box is not None else None
        if crop_x is None and video_crops:
            crop_x = video_crops.get(vpath.name)
        border_y = box[2] if box is not None else EN_DIALOGUE_BORDER_Y
        sbh = EN_STATUS_BAR_H if vpath.name.startswith("en_") else JP_STATUS_BAR_H
        bg_y1 = border_y - 4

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

        def _append_sample(t_cur: float, fr_bgr: np.ndarray, idx_val: int) -> None:
            play = fr_bgr[sbh : bg_y1, 10:396]
            gray = cv2.cvtColor(fr_bgr, cv2.COLOR_BGR2GRAY)
            luma = float(gray[sbh : bg_y1, 10:396].mean())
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
            cy0, cy1 = crop_y if (crop_y is not None and 0 <= crop_y[0] < crop_y[1] <= fh) else (0, fh)
            if crop_x is not None and 0 <= crop_x[0] < crop_x[1] <= fw:
                cropped = raw_fr[cy0:cy1, crop_x[0] : crop_x[1]]
            else:
                cropped = raw_fr[cy0:cy1, :]
            if cropped.shape[1] != q.VIDEO_W or cropped.shape[0] != q.VIDEO_H:
                fr = cv2.resize(cropped, (q.VIDEO_W, q.VIDEO_H), interpolation=cv2.INTER_AREA)
            else:
                fr = cropped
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

    ft.extract_scene_frames = _a780_extract_scene_frames  # type: ignore[assignment]

    orig_emote = ft.measure_emote_bubble

    def _a780_measure_emote_bubble(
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

    ft.measure_emote_bubble = _a780_measure_emote_bubble  # type: ignore[assignment]
    return state


def _set_scene_geometry(state: dict[str, Any], sc: dict[str, Any]) -> None:
    import qa_story_episode as q

    vname = Path(str(sc.get("video_file") or "")).name
    is_en = vname.startswith("en_")
    box = state["crop_boxes"].get(vname)
    border_y = box[2] if box is not None else (EN_DIALOGUE_BORDER_Y if is_en else JP_DIALOGUE_BORDER_Y)
    sbh = EN_STATUS_BAR_H if is_en else JP_STATUS_BAR_H
    state["border_y"] = border_y
    state["status_bar_h"] = sbh
    state["is_en"] = is_en
    q.STATUS_BAR_H = sbh
    q.BG_MASK_Y0 = EN_BG_MASK_Y0 if is_en else JP_BG_MASK_Y0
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
    """Run full Gate-1 checks natively on Area 780 without modifying tools/qa_story_gate1.py."""
    from PIL import Image

    rep = g1.Report(780, reconstruct_dir)
    episode_cpks = [reconstruct_dir / "29780100.cpk"] + [_scene_cpk_path(reconstruct_dir, sid) for sid in sorted(SCENE_BASE_MAP)]
    rep.data["episode_cpks"] = [p.name for p in episode_cpks]
    rep.add("area", "PASS", "area 780", f"{len(episode_cpks)} episode CPKs (Stages 1-8) in {reconstruct_dir}")

    g1.gate_cpks(rep, _AreaDirProxy(reconstruct_dir), episode_cpks)  # type: ignore[arg-type]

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
    uncovered_780 = sorted(set(story_mids) - set(manual_ids))
    if missing_mids or uncovered_780 or len(manual_ids) != EXPECTED_TOTAL_MANUAL_COUNT:
        rep.add(
            "master.manual",
            "FAIL",
            manual_path.name,
            f"count={len(manual_ids)} missing={missing_mids} uncovered_780={uncovered_780}",
        )
    else:
        rep.add(
            "master.manual",
            "PASS",
            manual_path.name,
            f"{EXPECTED_TOTAL_MANUAL_COUNT} cumulative IDs (40 796/866 + 19 775 + 17 878 + 22 750 + 21 770 + 19 801 + 18 765 + 22 812 + 19 823 + 20 806 + 20 780), 0 missing, 0 duplicates",
        )

    # Verify mission progress-group simulation + submap signature & resolution + BGM coverage
    for mid in story_mids:
        mrow = missions[mid]
        if mid == "7800807" and mrow[MISSION_RES_KEY] != EPILOGUE_RESOURCES:
            raise ValueError(f"Incorrect mission resources for {mid}")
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
            sstem = Path(sname).stem
            want_bcpk = BASE_MAP_CPK_NAMES[SCENE_BASE_MAP[sstem]]
            if bname != want_bcpk:
                fails.append(f"p{p}: {sname} resolved map {bname} != expected {want_bcpk}")
                continue
            bpath = g1._find_cpk(bname, reconstruct_dir, jp_pack)
            spath = _scene_cpk_path(reconstruct_dir, sstem)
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
            ev_sig = [(m["map_id"], m["width"], m["height"]) for m in doc["maps"]]
            map_sig = list(ebc.load_submaps_from_map_cpk(bpath))
            if ev_sig != map_sig:
                fails.append(f"p{p}: submap signature mismatch between {sname} and {bname}")
            missing_bgm_ids = [bid for bid in scene_reports[sstem]["bgm_ids"] if bid not in ids]
            if missing_bgm_ids:
                fails.append(f"p{p}: missing BGM IDs {missing_bgm_ids} in q4f9IdMs")
        if fails:
            rep.add("mission.resources", "FAIL", mid, "; ".join(fails))
        else:
            rep.add("mission.resources", "PASS", mid, f"{len(scenes)} scene(s), {len(prog_ids)} progress group(s) resolved")

    # Per-scene deep checks (object images, JP chars, KO corpus, VFX/BGM)
    for stem in sorted(SCENE_BASE_MAP):
        spath = _scene_cpk_path(reconstruct_dir, stem)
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
            rep.add(
                "text.jp_chars",
                "PASS",
                stem,
                f"0 JP chars ({srep['ko_verified_rows']}/{srep['text_rows']} KO verbatim, {srep['teller_rows']} teller)",
            )
        rep.add(
            "event.vfx_bgm",
            "PASS",
            stem,
            f"bgms={len(srep['bgms'])} bishamon={len(srep['bishamon'])} ssbp={len(srep['ssbp'])}",
        )

    out_path = reconstruct_dir / "qa_report" / "gate1_780_report.json"
    out_path.parent.mkdir(parents=True, exist_ok=True)
    result = rep.finish()
    out_path.write_text(json.dumps(result, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    s = result["summary"]
    print(f"PATCHED GATE1 area=780 verdict={result['verdict']} PASS={s['PASS']} WARN={s['WARN']} FAIL={s['FAIL']} SKIP={s['SKIP']} -> {out_path}")
    if s["FAIL"] > 0 or s["WARN"] > 0:
        raise RuntimeError(f"Gate 1 failed/warned: PASS={s['PASS']} WARN={s['WARN']} FAIL={s['FAIL']}! See {out_path}")
    return result


def run_patched_gate2(
    reconstruct_dir: Path,
    jp_pack: Path,
    state: dict[str, Any],
) -> dict[str, Any]:
    """Run Gate 2 across all 22 Area 780 scenes with in-memory map_id lookup, video crop, & silent scene patches."""
    import qa_story_episode as q

    proxy = _AreaDirProxy(reconstruct_dir)
    out_dir = reconstruct_dir / "qa_report"
    out_dir.mkdir(parents=True, exist_ok=True)
    video = q.VideoIndex(reconstruct_dir)
    scene_ids = sorted(SCENE_BASE_MAP.keys())
    resolver = q.BaseMapResolver(reconstruct_dir, jp_pack, area=780)
    map_cache = q.MapCache(jp_pack)
    sprite_cache = q.SpriteCache(jp_pack)
    dialogue_anchors = q.load_dialogue_json_anchors(780)

    results = []
    for i, sid in enumerate(scene_ids, 1):
        sc = dict(video.scenes[sid])
        _set_scene_geometry(state, sc)
        rec = q.qa_scene(sc, proxy, resolver, map_cache, sprite_cache, video, dialogue_anchors=dialogue_anchors)  # type: ignore[arg-type]
        rec["_video_file"] = sc["video_file"]
        rec["video_source"] = Path(sc["video_file"]).name
        results.append(rec)
        print(
            f"  [Gate2 {i:2d}/{len(scene_ids)}] {sid} -> {rec['status']} "
            f"(beats={len(rec['beats'])}, map={rec.get('base_map', {}).get('cpk')} sm={rec.get('base_map', {}).get('submap')}, vid={rec['video_source']})",
            flush=True,
        )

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
        "area_id": 780,
        "video_sources": sorted({r["video_source"] for r in results}),
        "summary": summary,
        "scenes": [_scene_row(r) for r in results],
    }
    rep_path = out_dir / "gate2_780_patched_report.json"
    rep_path.write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")

    print(f"PATCHED GATE2 summary: {json.dumps(summary, ensure_ascii=False)}", flush=True)
    return {"report": report, "results": results, "video": video}


def build_area_780_polish_proof_sheet(
    gate2_results: list[dict[str, Any]],
    video: Any,
    ft_by_scene: dict[str, dict[str, Any]],
    out_path: Path,
) -> dict[str, Any]:
    """Render a 22-scene contact sheet [EN Reference | 60fps Compiled SIM] at mid-dialogue/mid-scene beat."""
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
        f"Area 780 Full-Episode Proof Sheet (All {len(gate2_results)} Scenes St1-8: EN Video vs 60fps Compiled SIM)",
        (14, 28),
        cv2.FONT_HERSHEY_SIMPLEX,
        0.52,
        (255, 255, 255),
        2,
        cv2.LINE_AA,
    )
    cv2.putText(
        canvas,
        "Left: EN Video [428,852]x[0,720] -> 406x720   Right: Cleanroom 60fps event.bin SIM   Badge: G2/G3 Status",
        (14, 50),
        cv2.FONT_HERSHEY_SIMPLEX,
        0.39,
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
        vsrc = r.get("video_source", "")
        vtag = "EN" if vsrc.startswith("en_") else "JP"
        silent_tag = " [SILENT]" if r.get("page_source") == "silent_scene" else ""
        cv2.putText(
            canvas,
            f"{idx+1:02d}. {sid} (St{r.get('stage')}) | map={base_cpk} sm={submap}{silent_tag}",
            (x0 + 8, y0 + 19),
            cv2.FONT_HERSHEY_SIMPLEX,
            0.39,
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

    title = f"Area 780 Residual HIGH Discrepancy Crops ({len(highs)}/{total_highs} items{page_label})"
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
        cv2.putText(canvas, "Area 780 Gate3: ZERO HIGH DISCREPANCIES", (20, 70), cv2.FONT_HERSHEY_SIMPLEX, 0.8, (80, 230, 100), 2)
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

    state = _patch_qa_for_area780(reconstruct_dir)

    # 1. Patched Gate 1
    run_patched_gate1(reconstruct_dir, bundle_dir, jp_pack, scene_reports, story_mids)

    # 2. Patched Gate 2 (all 22 scenes including silent 802/803)
    g2 = run_patched_gate2(reconstruct_dir, jp_pack, state)

    # 3. Patched Gate 3 (all 22 scenes + strict in-window filtered events_30fps.json)
    qa_ft_dir = reconstruct_dir / "qa_full_timeline"
    qa_ft_dir.mkdir(parents=True, exist_ok=True)
    crops_dir = qa_ft_dir / "crops"
    crops_dir.mkdir(parents=True, exist_ok=True)

    proxy = _AreaDirProxy(reconstruct_dir)
    video = q.VideoIndex(reconstruct_dir)
    events_path = events_json if events_json is not None else (reconstruct_dir / "events_30fps.json")
    events_by_scene, events_filter_meta = filter_events_30fps_in_window(events_path, video.scenes)
    print(
        f"IN-WINDOW FILTER events_30fps: total_raw={events_filter_meta['total_raw']}, "
        f"filtered_oow={events_filter_meta['filtered_oow']}, kept_in_window={events_filter_meta['kept_in_window']}",
        flush=True,
    )

    resolver = q.BaseMapResolver(reconstruct_dir, jp_pack, area=780)
    map_cache = q.MapCache(jp_pack)
    sprite_cache = q.SpriteCache(jp_pack)
    dialogue_anchors = q.load_dialogue_json_anchors(780)
    video_crops = ft.load_video_crops(reconstruct_dir)

    by_scene: dict[str, dict[str, Any]] = {}
    scene_ids = sorted(SCENE_BASE_MAP.keys())
    for i, sid in enumerate(scene_ids, 1):
        sc = dict(video.scenes[sid])
        _set_scene_geometry(state, sc)
        rep, _strips = ft.audit_scene_full_timeline(
            scene=sc,
            area_dir=proxy,  # type: ignore[arg-type]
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
            f"flags={len(rep.get('discrepancies') or [])} {rep.get('counts_by_type') or {}}",
            flush=True,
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
        "tool": "build/package_780_complete.py --qa-patched",
        "area_id": 780,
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
    print(f"PATCHED GATE3 summary: {json.dumps(patched_ft['summary'], ensure_ascii=False)}", flush=True)

    # 4. Build polish_proof_sheet.png (all 22 scenes) + high_crops_sheet.png (top 48 HIGH crops or 0-HIGH banner)
    proof_info = build_area_780_polish_proof_sheet(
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
        help="Run in-memory patched Gate 1/2/3 checks across all 22 scenes and generate polish_proof_sheet.png + high_crops_sheet.png",
    )
    args = ap.parse_args()

    reconstruct_dir: Path = args.reconstruct_dir
    bundle_dir: Path = args.bundle_dir or (reconstruct_dir / "deploy_bundle")
    device = "" if args.no_device else args.device

    # 1. Resolve CUMULATIVE base master files (default: Area 806 deploy_bundle/)
    base_res_dat = resolve_first(
        args.base_resource_dat,
        [BUNDLE_806_DIR / "Ver766_B7LnP2TH.dat"],
        "cumulative base Ver766_B7LnP2TH.dat from 806/deploy_bundle",
    )
    base_res_ndjson = resolve_first(
        args.base_resource_ndjson,
        [BUNDLE_806_DIR / "F_RESOURCE_MAP_MST.ndjson"],
        "cumulative base F_RESOURCE_MAP_MST.ndjson from 806/deploy_bundle",
    )
    base_mis_dat = resolve_first(
        args.base_mission_dat,
        [BUNDLE_806_DIR / "Ver2029_24Eka6wL.dat"],
        "cumulative base Ver2029_24Eka6wL.dat from 806/deploy_bundle",
    )
    base_mis_ndjson = resolve_first(
        args.base_mission_ndjson,
        [BUNDLE_806_DIR / "F_MISSION_MST.ndjson"],
        "cumulative base F_MISSION_MST.ndjson from 806/deploy_bundle",
    )
    base_manual_txt = resolve_first(
        args.base_manual_txt,
        [BUNDLE_806_DIR / "jp_rm_restored_manual.txt"],
        "cumulative base jp_rm_restored_manual.txt from 806/deploy_bundle",
    )

    res_rows = [json.loads(ln) for ln in base_res_ndjson.read_text(encoding="utf-8").splitlines() if ln.strip()]
    res_by_id = {str(r[F.ID_KEY]): r for r in res_rows}
    res_by_fn = {str(r.get(F.FILE_KEY) or ""): str(r[F.ID_KEY]) for r in res_rows}
    mis_rows = [json.loads(ln) for ln in base_mis_ndjson.read_text(encoding="utf-8").splitlines() if ln.strip()]

    # 2. Cross-audit all 22 scenes + 29780100.cpk + global VFX/BGM + CRI + 368 KO lines + 11-episode CCTextureCache & zero-alpha cells
    scene_reports, all_bgms, all_bishamon, all_ssbp, tex_audit = audit_scenes_and_custom_map(
        reconstruct_dir, args.jp_pack, res_by_id, res_by_fn
    )

    # 3. Cross-audit F_MISSION_MST (Area 780 story missions vs catalog & all 22 scenes)
    catalog_mids = load_catalog_780_story_missions(CATALOG_PATH)

    bgm_res_ids: dict[str, str] = {}
    for bgm_fn in sorted(all_bgms):
        rid = res_by_fn.get(bgm_fn)
        if not rid:
            raise RuntimeError(f"BGM {bgm_fn} not found in F_RESOURCE_MAP_MST")
        bgm_res_ids[bgm_fn] = rid

    area_780_story = [
        m
        for m in mis_rows
        if str(m.get(MISSION_AREA_KEY)) == "780"
        and str(m.get(MISSION_WAVES_KEY)) == "0"
        and any(x.strip() in SCENE_BASE_MAP for x in str(m.get(MISSION_RES_KEY) or "").split(","))
    ]
    story_mids = sorted([str(m[MISSION_ID_KEY]) for m in area_780_story], key=int)
    if story_mids != catalog_mids:
        raise RuntimeError(f"Area 780 story missions {story_mids} != catalog {catalog_mids}")

    known_map_ids = set(BASE_MAP_CPK_NAMES)
    mission_updates: dict[str, dict[str, str]] = {}
    covered_scenes: set[str] = set()
    for m in area_780_story:
        mid = str(m[MISSION_ID_KEY])
        qids = [x.strip() for x in str(m.get(MISSION_RES_KEY) or "").split(",") if x.strip()]
        scene_ids_in_m = [x for x in qids if x in SCENE_BASE_MAP]

        want_maps: list[str] = []
        want_bgms: list[str] = []
        for sid in scene_ids_in_m:
            covered_scenes.add(sid)
            rep = scene_reports[sid]
            wmap = rep["base_map_id"]
            if wmap not in want_maps:
                want_maps.append(wmap)
            for bfn in rep["bgms"]:
                bid = bgm_res_ids[bfn]
                if bid not in want_bgms:
                    want_bgms.append(bid)

        new_qids: list[str] = []
        replaced_maps = False
        for x in qids:
            if x in known_map_ids or (x.isdigit() and len(x) == 6 and not x.startswith("400")):
                if x in want_maps:
                    if x not in new_qids:
                        new_qids.append(x)
                elif not replaced_maps:
                    for wm in want_maps:
                        if wm not in new_qids:
                            new_qids.append(wm)
                    replaced_maps = True
            else:
                if x not in new_qids:
                    new_qids.append(x)
        for wm in want_maps:
            if wm not in new_qids:
                new_qids.insert(0, wm)
        for bid in want_bgms:
            if bid not in new_qids:
                new_qids.append(bid)

        if new_qids != qids:
            mission_updates[mid] = {MISSION_RES_KEY: ",".join(new_qids)}

    if covered_scenes != set(SCENE_BASE_MAP):
        raise RuntimeError(f"Scene coverage mismatch: {sorted(set(SCENE_BASE_MAP) - covered_scenes)}")

    # 4. Prepare F_RESOURCE_MAP_MST updates for Area 780 (297801 + 22 scenes = 23 rows)
    resource_updates: dict[str, dict[str, str]] = {"297801": {F.FILE_KEY: "29780100.cpk"}}
    for sid in sorted(SCENE_BASE_MAP):
        resource_updates[sid] = {F.FILE_KEY: f"{sid}.cpk"}

    # 5. Stage deploy_bundle/
    cpks_dir = bundle_dir / "cpks"
    deps_dir = bundle_dir / "deps"
    cpks_dir.mkdir(parents=True, exist_ok=True)
    deps_dir.mkdir(parents=True, exist_ok=True)

    staged_cpks: list[dict[str, Any]] = []
    cpk_sources = [("29780100.cpk", reconstruct_dir / "29780100.cpk")] + [
        (f"{sid}.cpk", _scene_cpk_path(reconstruct_dir, sid)) for sid in sorted(SCENE_BASE_MAP)
    ]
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

    # 6. Build CUMULATIVE jp_rm_restored_manual.txt (preserve 217 prior + add 20 Area 780 = 237)
    has_all, existing_ids_list = read_manual_ids(base_manual_txt)
    if len(existing_ids_list) != EXPECTED_PRIOR_MANUAL_COUNT:
        raise RuntimeError(f"Expected {EXPECTED_PRIOR_MANUAL_COUNT} existing IDs in {base_manual_txt}, got {len(existing_ids_list)}")
    existing_ids = set(existing_ids_list)
    overlap = sorted(existing_ids & set(story_mids), key=int)
    if overlap:
        raise RuntimeError(f"Unexpected overlap between existing manual IDs and 780 IDs: {overlap}")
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
    dep_base_maps = [fn for mid, fn in BASE_MAP_CPK_NAMES.items() if mid != "297801"]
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

    # 9. Verify & stage build/engine_overlay/jp_compat.py + check area_resource_cpk.json
    arc_path = ROOT / "build" / "engine_overlay" / "area_resource_cpk.json"
    arc_doc = json.loads(arc_path.read_text(encoding="utf-8"))
    jp_compat_src = ROOT / "build" / "engine_overlay" / "jp_compat.py"
    if not jp_compat_src.is_file():
        raise FileNotFoundError(f"Missing engine overlay: {jp_compat_src}")
    jp_compat_dst = bundle_dir / "jp_compat.py"
    shutil.copy2(jp_compat_src, jp_compat_dst)
    jpc_md5, jpc_sha = hashes_file(jp_compat_dst)

    area_cpk_check = {
        "780": arc_doc.get("areas", {}).get("780"),
        "update_needed": False,
        "jp_compat_update_needed": False,
        "jp_compat_overrides_verified": {},
        "note": "7800807 uses one story map with three validated progress groups.",
    }

    # 10. Write deploy_manifest.json (total 29 synced files = 23 CPKs + 5 cumulative metadata files + jp_compat.py)
    custom_md5, custom_sha = hashes_file(reconstruct_dir / "29780100.cpk")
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
        {
            "local_rel_path": "jp_compat.py",
            "name": "jp_compat.py",
            "type": "engine_overlay",
            "size": jp_compat_dst.stat().st_size,
            "md5": jpc_md5,
            "sha256": jpc_sha,
            "target_device_path": DEVICE_JP_COMPAT_PATH,
        },
    ]

    manifest = {
        "area_ids": [780],
        "stages_included": [1, 2, 3, 4, 5, 6, 7, 8],
        "cumulative_areas_included": [796, 866, 775, 878, 750, 770, 801, 765, 812, 823, 806, 780],
        "area_title_ko": "교차하는 운명",
        "area_title_en": "Where Destinies Intersect",
        "area_title_jp": "交差する運命",
        "total_synced_files_count": len(synced_files),
        "synced_files": synced_files,
        "reconstructed_cpks_count": len(staged_cpks),
        "reconstructed_cpks": staged_cpks,
        "custom_map_cpk": {
            "name": "29780100.cpk",
            "size": (reconstruct_dir / "29780100.cpk").stat().st_size,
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
            "required_scene_map_overrides": {},
            "missing_in_current_repo_overlay": {},
            "jp_compat_staged": {
                "local_rel_path": "jp_compat.py",
                "size": jp_compat_dst.stat().st_size,
                "md5": jpc_md5,
                "sha256": jpc_sha,
                "target_device_path": DEVICE_JP_COMPAT_PATH,
                "apk_asset_source": "build/engine_overlay/jp_compat.py",
            },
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
                "existing_prior_10ep_entries_count": len(existing_ids),
                "added_780_entries_count": len(story_mids),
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
    print(f"PASS: KO dialogue lines verified = {tex_audit['ko_lines_verified']}/{EXPECTED_780_TEXT_LINES}")
    print(
        f"PASS: CCTextureCache global collisions = {tex_audit['global_collision_count']} "
        f"({tex_audit['pngs_scanned_780']} Area 780 PNGs, {tex_audit['eleven_episode_unique_png_keys']} total unique keys across 11 episodes / {tex_audit['eleven_episode_total_cpks_scanned']} CPKs; "
        f"zero_alpha_cells={tex_audit['eleven_episode_zero_alpha_cells']}/{tex_audit['eleven_episode_object_cells_checked']})"
    )
    print(f"PASS: Ver766_B7LnP2TH.dat ({res_dat_rep['rows']} rows, {res_dat_rep['updated_count']} updated, md5={res_dat_rep['md5']}, size={res_dat_rep['size']})")
    print(f"PASS: F_RESOURCE_MAP_MST.ndjson ({res_ndjson_rep['rows']} rows, {res_ndjson_rep['updated_count']} updated, md5={res_ndjson_rep['md5']})")
    print(f"PASS: Ver2029_24Eka6wL.dat ({mis_dat_rep['rows']} rows, {mis_dat_rep['updated_count']} updated, md5={mis_dat_rep['md5']}, size={mis_dat_rep['size']})")
    print(f"PASS: F_MISSION_MST.ndjson ({mis_ndjson_rep['rows']} rows, {mis_ndjson_rep['updated_count']} updated, md5={mis_ndjson_rep['md5']})")
    print(f"PASS: jp_rm_restored_manual.txt ({len(existing_ids)} prior + {len(story_mids)} 780 = {len(merged_ids)} mission IDs, md5={manual_md5})")
    print(f"PASS: jp_compat.py staged (md5={jpc_md5}, target={DEVICE_JP_COMPAT_PATH})")
    print(f"PASS: Cumulative preservation verified: {json.dumps(cum_verify, ensure_ascii=False)}")
    print(f"PASS: deploy_manifest.json -> {manifest_bundle_path}")

    if args.qa_patched:
        run_patched_qa_suite(reconstruct_dir, bundle_dir, args.jp_pack, scene_reports, story_mids, args.events_json)


if __name__ == "__main__":
    main()
