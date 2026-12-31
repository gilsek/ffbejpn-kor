"""Release gate for the data packs a `latest.json` ships.

The rev17 incident happened in three steps and nothing on the way out would have stopped it:
a text fix rebuilt the early `gl-units` pack (433 MB) from a stale v0.2.0 work folder, that pack
still carried 28 masters the later `gl-events` pack also carries, and both updaters only extract the
packs whose id+sha256 changed. Updated users therefore ended with the older copy of those masters on
top; clean installs were fine. This gate closes that hole before a release goes out.

  (a) overlap map: which paths two or more packs carry, who wins (the later pack), and whether
      latest.json declares that intent in the per-pack "overlaps" hints the updaters use to re-apply
      the later pack after a changed one
  (b) install simulation: the clean-install state, the update state produced by the *legacy* updater
      (changed packs only) and by the *fixed* updater (changed packs + the later packs they overlap)
      must end with the same content for every file this release ships. Any difference is a failure,
      and the legacy result must also match whenever apps in the field still run the old algorithm
      (minAppVersionCode < the release that carries the fix)
  (c) core masters (F_EQUIP_ITEM_MST, F_MATERIA_MST, F_ITEM_MST, F_UNIT_MST) must not lose rows
      against the previous revision
  (d) a changed pack larger than 100 MB is reported as the download it costs the user

Packs are read through the zip central directory and decompressed one entry at a time, so a 400 MB
pack is never held in memory. A pack whose zip is not on this machine is skipped and named in the
report; the verdict only covers the packs it could read.

Usage:
  python build/verify_data_packs.py                        # rev18 draft vs the published rev17
  python build/verify_data_packs.py --latest draft.json --previous old.json --pack id=path.zip
  python build/verify_data_packs.py --latest ... --previous ... --json out.json --emit-overlaps h.json
"""
from __future__ import annotations

import argparse
import json
import os
import re
import sys
import zipfile
from pathlib import Path
from urllib.parse import urlparse

ROOT = Path(__file__).resolve().parents[1]
DEFAULT_LATEST = ROOT / "scratch" / "hotfix1_dirty_snapshot" / "latest_rev18_draft.json"
DEFAULT_PREVIOUS = Path("D:/Release/ffbejpn-kor/data/latest.json")
PUBLIC_LATEST = Path("D:/Release/ffbejpn-kor/data/latest.json")
MASTER_TABLES = ("F_EQUIP_ITEM_MST", "F_MATERIA_MST", "F_ITEM_MST", "F_UNIT_MST")
BIG_PACK = 100 << 20
# First app build whose updater re-applies the later overlapping packs (PackOrder.java,
# exv_pack_extract_plan()). Apps below it only extract the changed packs.
FIXED_APP_VERSION = 242
ZIP_DEPTH = 5  # build/out/release_apk/<tag>/data/<pack>.zip
MAX_FILE_LINES = 200

problems: list[str] = []
warnings: list[str] = []


def problem(msg: str) -> None:
    print("  FAIL " + msg, flush=True)
    problems.append(msg)


def warn(msg: str) -> None:
    print("  WARN " + msg, flush=True)
    warnings.append(msg)


def ok(msg: str) -> None:
    print("  OK   " + msg, flush=True)


def mb(value: float) -> str:
    return f"{value / 1048576:.1f} MB"


class Pack:
    """One manifest row plus, when the zip is on disk, its central directory."""

    def __init__(self, idx: int, row: dict, path: Path | None) -> None:
        self.idx = idx
        self.id = row["id"]
        self.sha = row["sha256"]
        self.size = int(row["size"])
        self.unpacked = int(row.get("unpackedSize") or 0)
        self.overlaps = row.get("overlaps") if isinstance(row.get("overlaps"), list) else None
        self.path = path
        self._entries: dict[str, tuple[int, int]] | None = None

    @property
    def available(self) -> bool:
        return self.path is not None

    def entries(self) -> dict[str, tuple[int, int]]:
        """name -> (crc32, uncompressed size). Central directory only, nothing decompressed."""
        if self._entries is None:
            table: dict[str, tuple[int, int]] = {}
            with zipfile.ZipFile(self.path) as archive:
                for info in archive.infolist():
                    if info.is_dir():
                        continue
                    table[info.filename] = (info.CRC, info.file_size)
            self._entries = table
        return self._entries

    def read(self, name: str) -> bytes:
        with zipfile.ZipFile(self.path) as archive:
            with archive.open(name) as handle:
                return handle.read()

    def line_count(self, name: str) -> int:
        count = 0
        with zipfile.ZipFile(self.path) as archive:
            with archive.open(name) as handle:
                for block in iter(lambda: handle.read(1 << 20), b""):
                    count += block.count(b"\n")
        return count

    def __repr__(self) -> str:
        return f"{self.id}@{self.idx}"


def load_manifest(path: Path) -> dict:
    raw = path.read_bytes()
    for encoding in ("utf-8-sig", "utf-16"):
        try:
            return json.loads(raw.decode(encoding))
        except (UnicodeDecodeError, ValueError):
            continue
    raise SystemExit(f"cannot read {path} as JSON (UTF-8 or UTF-16)")


def zip_index(roots: list[Path]) -> dict[str, list[Path]]:
    """basename -> candidate paths, walking build/out shallowly (it holds tens of GB)."""
    found: dict[str, list[Path]] = {}
    for root in roots:
        if not root.is_dir():
            continue
        base_depth = len(root.parts)
        for folder, dirs, files in os.walk(root):
            if len(Path(folder).parts) - base_depth >= ZIP_DEPTH:
                dirs[:] = []
            for name in files:
                if name.endswith(".zip"):
                    found.setdefault(name, []).append(Path(folder) / name)
    return found


def resolve(manifest: dict, index: dict[str, list[Path]], overrides: dict[str, Path]) -> list[Pack]:
    packs = []
    for idx, row in enumerate(manifest["packs"]):
        path = overrides.get(row["id"])
        if path is None:
            name = Path(urlparse(row["url"]).path).name
            for cand in index.get(name, []):
                if cand.is_file() and cand.stat().st_size == int(row["size"]):
                    path = cand
                    break
        if path is not None and not path.is_file():
            path = None
        packs.append(Pack(idx, row, path))
    return packs


def pairs(manifest: dict) -> set[tuple[str, str]]:
    return {(row["id"], row["sha256"]) for row in manifest["packs"]}


def signature_state(packs: list[Pack], order: list[int], base: dict | None = None) -> dict:
    """name -> (pack sha256, crc32, size) after extracting `order` in ascending order."""
    state = dict(base or {})
    for i in order:
        pack = packs[i]
        if not pack.available:
            continue
        for name, sig in pack.entries().items():
            state[name] = (pack.sha, sig[0], sig[1])
    return state


def plan_legacy(packs: list[Pack], installed: set[tuple[str, str]]) -> list[int]:
    """What the shipped updaters do: only the packs whose id+sha256 changed."""
    return [p.idx for p in packs if (p.id, p.sha) not in installed]


def hints_declared(packs: list[Pack]) -> bool:
    return any(p.overlaps is not None for p in packs)


def plan_fixed(packs: list[Pack], installed: set[tuple[str, str]]) -> list[int]:
    """The fixed updaters: changed packs plus the later packs they overlap, ascending."""
    chosen = set(plan_legacy(packs, installed))
    if not chosen:
        return []
    by_id = {p.id: p.idx for p in packs}
    if hints_declared(packs):
        for i in range(len(packs)):
            if i not in chosen:
                continue
            for other in packs[i].overlaps or ():
                j = by_id.get(other)
                if j is not None and j > i:
                    chosen.add(j)
    else:
        chosen |= set(range(min(chosen), len(packs)))
    return sorted(chosen)


def overlap_map(packs: list[Pack]) -> tuple[dict[str, list[int]], list[tuple[str, list[int]]]]:
    """path -> pack indices carrying it, and the paths more than one available pack carries."""
    owners: dict[str, list[int]] = {}
    for pack in packs:
        if not pack.available:
            continue
        for name in pack.entries():
            owners.setdefault(name, []).append(pack.idx)
    shared = [(name, idxs) for name, idxs in owners.items() if len(idxs) > 1]
    shared.sort(key=lambda item: (-len(item[1]), item[0]))
    return owners, shared


def expected_hints(packs: list[Pack], shared: list[tuple[str, list[int]]]) -> dict[str, list[str]]:
    """Per pack, only the final writer of each shared path: the minimum set to re-apply."""
    hints: dict[str, set[str]] = {}
    for _name, idxs in shared:
        last = max(idxs)
        for i in idxs:
            if i == last:
                continue
            hints.setdefault(packs[i].id, set()).add(packs[last].id)
    return {pid: sorted(targets) for pid, targets in hints.items()}


def diff_states(fresh: dict, update: dict, scope: set[str]) -> list[tuple[str, object, object]]:
    diffs = []
    for name in sorted(scope):
        if fresh.get(name) != update.get(name):
            diffs.append((name, fresh.get(name), update.get(name)))
    return diffs


def check_overlaps(packs: list[Pack], previous: list[Pack], all_available: bool) -> None:
    print("[a] pack overlap map")
    _owners, shared = overlap_map(packs)
    if not shared:
        ok("no path is carried by two packs")
    else:
        grouped: dict[tuple[int, int], int] = {}
        for _name, idxs in shared:
            for a_pos, a in enumerate(idxs):
                for b in idxs[a_pos + 1:]:
                    grouped[(a, b)] = grouped.get((a, b), 0) + 1
        for (a, b), count in sorted(grouped.items()):
            winner = packs[b]
            print(f"    {packs[a].id}({a}) <-> {packs[b].id}({b}): {count} files, "
                  f"winner {winner.id}({b})")
        if len(shared) <= MAX_FILE_LINES:
            for name, idxs in shared:
                ok(f"{name}: {', '.join(f'{packs[i].id}({i})' for i in idxs)} "
                   f"-> {packs[max(idxs)].id}")
        else:
            print(f"    ({len(shared)} shared paths; first {MAX_FILE_LINES} listed below)")
            for name, idxs in shared[:MAX_FILE_LINES]:
                print(f"    {name}: {', '.join(f'{packs[i].id}({i})' for i in idxs)}")

    prev_by_id = {p.id: p for p in previous}
    for pack in packs:
        old = prev_by_id.get(pack.id)
        if old is not None and old.sha != pack.sha:
            warn(f"{pack.id} was rebuilt ({mb(old.size)} -> {mb(pack.size)}); every path it shares "
                 f"with a later pack is written by this older copy first")

    if not all_available:
        warn("overlap hints not checked: some pack zips are missing on this machine")
        return
    want = expected_hints(packs, shared)
    declared = {p.id: sorted(p.overlaps or []) for p in packs if p.overlaps is not None}
    if not hints_declared(packs):
        if want:
            warn("latest.json has no \"overlaps\" hints; the fixed updaters fall back to re-applying "
                 "every later pack (correct, but the user re-downloads them all)")
            for pid, targets in sorted(want.items()):
                print(f"    add to {pid}: \"overlaps\": {json.dumps(targets)}")
        else:
            ok("no hints needed: no pack shares a path with a later pack")
        return
    missing = {k: v for k, v in want.items() if declared.get(k) != v}
    extra = {k: v for k, v in declared.items() if k not in want and v}
    if missing or extra:
        for pid, targets in sorted(missing.items()):
            problem(f"{pid} overlaps hint {json.dumps(declared.get(pid, []))} != "
                    f"actual {json.dumps(targets)}")
        for pid, targets in sorted(extra.items()):
            problem(f"{pid} declares overlaps {json.dumps(targets)} but no shared path needs it")
    else:
        ok(f"overlaps hints match the zips ({len(declared)} pack(s) with shared paths)")


def check_simulation(packs: list[Pack], previous: list[Pack], previous_manifest: dict,
                     latest: dict, fixed_app_version: int) -> dict:
    print("[b] install simulation (clean install vs update)")
    installed = pairs(previous_manifest)
    legacy = plan_legacy(packs, installed)
    fixed = plan_fixed(packs, installed)
    scope = {name for pack in packs if pack.available for name in pack.entries()}
    prev_state = signature_state(previous, [p.idx for p in previous])
    fresh = signature_state(packs, [p.idx for p in packs])
    update_legacy = signature_state(packs, legacy, base=prev_state)
    update_fixed = signature_state(packs, fixed, base=prev_state)

    if not legacy:
        ok("nothing changed between the two revisions")
    diff_legacy = diff_states(fresh, update_legacy, scope)
    diff_fixed = diff_states(fresh, update_fixed, scope)

    print(f"    update downloads (legacy): "
          f"{mb(sum(packs[i].size for i in legacy))} from {[packs[i].id for i in legacy]}")
    print(f"    update downloads (fixed):  "
          f"{mb(sum(packs[i].size for i in fixed))} from {[packs[i].id for i in fixed]}")

    if diff_fixed:
        problem(f"the fixed updater still ends with {len(diff_fixed)} file(s) different from a "
                f"clean install")
        for name, want, got in diff_fixed[:10]:
            print(f"      {name}\n        clean: {want}\n        update: {got}")
    else:
        ok("fixed updater: update result == clean install for every shipped file")

    min_code = parse_min_app_version_code(latest, report=False)
    fixed_release = min_code is not None and min_code >= fixed_app_version
    if diff_legacy:
        detail = (f"{len(diff_legacy)} file(s) differ from a clean install")
        if fixed_release:
            warn(f"legacy updater (apps below {fixed_app_version}) would break the update: {detail}; "
                 f"minAppVersionCode {latest.get('minAppVersionCode')} blocks those apps")
        else:
            problem(f"apps in the field still run the legacy updater and it leaves {detail}"
                    f" (minAppVersionCode {latest.get('minAppVersionCode')} < {fixed_app_version})")
            for name, want, got in diff_legacy[:10]:
                print(f"      {name}\n        clean: {want}\n        update: {got}")
    else:
        ok("legacy updater: update result == clean install (safe for apps already installed)")

    stale = sorted(set(update_fixed) - scope - set(prev_state))
    if stale:
        warn(f"{len(stale)} file(s) the updater keeps but no shipped pack carries")
    return {"legacy": legacy, "fixed": fixed, "fresh": fresh,
            "diff_legacy": len(diff_legacy), "diff_fixed": len(diff_fixed)}


def check_masters(packs: list[Pack], previous: list[Pack], fresh: dict, prev_state: dict) -> None:
    print("[c] core master row counts")
    by_sha = {p.sha: p for p in previous + packs if p.available}
    for table in MASTER_TABLES:
        name = f"static/mst_decoded/{table}.ndjson"
        new_sig = fresh.get(name)
        old_sig = prev_state.get(name)
        if new_sig is None or old_sig is None:
            warn(f"{table}: skipped (the master is not in the packs available here)")
            continue
        new_pack, old_pack = by_sha.get(new_sig[0]), by_sha.get(old_sig[0])
        if new_pack is None or old_pack is None:
            warn(f"{table}: skipped (owner pack zip missing)")
            continue
        new_rows = new_pack.line_count(name)
        old_rows = old_pack.line_count(name)
        print(f"    {table}: {old_rows} -> {new_rows} (owner {old_pack.id} -> {new_pack.id})")
        if new_rows < old_rows:
            problem(f"{table} loses {old_rows - new_rows} row(s) against the previous revision")
    ok("core masters checked")


HEX64_RE = re.compile(r"^[0-9a-f]{64}$")


def parse_positive_int(raw) -> int | None:
    """Strict JSON integer >= 1 (rejects bool, float, str, None, 0, negatives)."""
    if isinstance(raw, bool) or not isinstance(raw, int) or raw < 1:
        return None
    return raw


def parse_min_app_version_code(latest: dict, report: bool = True) -> int | None:
    raw = latest.get("minAppVersionCode")
    value = parse_positive_int(raw)
    if value is not None:
        return value
    if raw is None:
        msg = f"latest.json minAppVersionCode={raw!r} is missing or not an integer"
    elif isinstance(raw, int) and not isinstance(raw, bool) and raw < 1:
        msg = f"latest.json minAppVersionCode={raw!r} must be >= 1"
    else:
        msg = f"latest.json minAppVersionCode={raw!r} is not a positive integer"
    if report:
        problem(msg)
    return None


def check_app_entries(latest: dict, allow_pending_app: bool = False) -> None:
    print("[e] app / iosApp release entries")
    min_code = parse_min_app_version_code(latest)
    for label in ("app", "iosApp"):
        entry = latest.get(label)
        if not isinstance(entry, dict):
            problem(f"latest.json {label} missing or not an object")
            continue
        vc = parse_positive_int(entry.get("versionCode"))
        if vc is None:
            problem(f"latest.json {label}.versionCode={entry.get('versionCode')!r} "
                    f"is not a positive integer")
        elif min_code is not None and vc < min_code:
            problem(f"latest.json {label}.versionCode={vc!r} < "
                    f"minAppVersionCode {min_code}")
        sha = entry.get("sha256")
        try:
            size = int(entry.get("size"))
        except (TypeError, ValueError):
            size = 0
        bad = []
        if not isinstance(sha, str) or not HEX64_RE.fullmatch(sha):
            bad.append(f"sha256={sha!r} (need 64 lowercase hex chars)")
        if size <= 0:
            bad.append(f"size={entry.get('size')!r} (need > 0)")
        if bad:
            msg = f"latest.json {label} pending/invalid: " + ", ".join(bad)
            if allow_pending_app:
                warn(msg + " [--allow-pending-app]")
            else:
                problem(msg)
        if min_code is not None and vc is not None and vc >= min_code and not bad:
            ok(f"{label}: versionCode {vc} >= minAppVersionCode {min_code}, sha256/size valid")


def check_download_cost(packs: list[Pack], previous: list[Pack], latest: dict,
                        simulation: dict) -> None:
    print("[d] download cost")
    prev_by_id = {p.id: p for p in previous}
    for pack in packs:
        old = prev_by_id.get(pack.id)
        changed = old is None or old.sha != pack.sha
        if changed and pack.size > BIG_PACK:
            reason = "new pack" if old is None else "rebuilt pack"
            warn(f"{pack.id} ({reason}) is {mb(pack.size)}: every user on the previous revision "
                 f"downloads it again")
    legacy = simulation["legacy"]
    fixed = simulation["fixed"]
    extra = sum(packs[i].size for i in fixed) - sum(packs[i].size for i in legacy)
    declared = latest.get("downloadBytes")
    total = sum(p["size"] for p in latest["packs"])
    if declared is not None and declared != total:
        problem(f"downloadBytes {declared:,} != sum of pack sizes {total:,}")
    else:
        ok(f"downloadBytes matches the pack list ({mb(total)})")
    if extra:
        print(f"    re-applying the later overlapping packs adds {mb(extra)} to the update")
    print(f"    update on a '{latest.get('revision')}' install: {mb(sum(packs[i].size for i in fixed))}")


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="Gate a data pack release against the updater rules")
    ap.add_argument("--latest", type=Path, default=DEFAULT_LATEST, help="latest.json being released")
    ap.add_argument("--previous", type=Path, default=DEFAULT_PREVIOUS,
                    help="the published latest.json the update starts from")
    ap.add_argument("--pack", action="append", default=[], metavar="ID=PATH",
                    help="explicit zip for a pack (repeatable)")
    ap.add_argument("--packs-root", action="append", default=[str(ROOT / "build" / "out")],
                    help="where to look for pack zips (repeatable)")
    ap.add_argument("--json", type=Path, default=None, help="write the report here")
    ap.add_argument("--emit-overlaps", type=Path, default=None,
                    help="write the overlaps hints latest.json should carry")
    ap.add_argument("--fixed-app-version", type=int, default=FIXED_APP_VERSION,
                    help="first app build that re-applies the later overlapping packs")
    ap.add_argument("--allow-pending-app", action="store_true",
                    help="pre-build mode: downgrade pending/invalid app sha256/size to warnings "
                         "(versionCode >= minAppVersionCode stays a hard failure)")
    args = ap.parse_args(argv)

    fixed_app_version = args.fixed_app_version
    latest = load_manifest(args.latest)
    previous_manifest = load_manifest(args.previous)
    print(f"latest:   {args.latest} (revision {latest['revision']}, "
          f"minAppVersionCode {latest.get('minAppVersionCode')}, {len(latest['packs'])} packs)")
    print(f"previous: {args.previous} (revision {previous_manifest['revision']}, "
          f"{len(previous_manifest['packs'])} packs)")

    overrides: dict[str, Path] = {}
    for item in args.pack:
        pid, _, path = item.partition("=")
        if not path:
            raise SystemExit(f"--pack wants ID=PATH, got {item!r}")
        overrides[pid] = Path(path)

    index = zip_index([Path(p) for p in args.packs_root])
    packs = resolve(latest, index, overrides)
    previous = resolve(previous_manifest, index, overrides)

    missing_new = [p.id for p in packs if not p.available]
    missing_old = [p.id for p in previous if not p.available]
    if missing_old:
        print(f"previous packs not found (skipped): {missing_old}")
    if missing_new:
        print(f"latest packs not found (skipped): {missing_new}")
    if not any(p.available for p in packs):
        raise SystemExit("no pack zip could be resolved; pass --packs-root or --pack ID=PATH")

    all_available = not missing_new
    check_overlaps(packs, previous, all_available)
    simulation = check_simulation(packs, previous, previous_manifest, latest, fixed_app_version)
    check_masters(packs, previous, simulation["fresh"],
                  signature_state(previous, [p.idx for p in previous]))
    check_download_cost(packs, previous, latest, simulation)
    check_app_entries(latest, allow_pending_app=args.allow_pending_app)

    want = expected_hints(packs, overlap_map(packs)[1])
    if args.emit_overlaps:
        args.emit_overlaps.write_text(json.dumps(want, ensure_ascii=False, indent=1) + "\n",
                                      encoding="utf-8")
        print(f"overlaps hints -> {args.emit_overlaps}")

    report = {
        "latest": str(args.latest),
        "previous": str(args.previous),
        "revision": latest.get("revision"),
        "minAppVersionCode": latest.get("minAppVersionCode"),
        "fixed_app_version": fixed_app_version,
        "packs": {p.id: str(p.path) if p.path else None for p in packs},
        "skipped": missing_new + [f"prev:{i}" for i in missing_old],
        "legacy_plan": [packs[i].id for i in simulation["legacy"]],
        "fixed_plan": [packs[i].id for i in simulation["fixed"]],
        "diff_legacy": simulation["diff_legacy"],
        "diff_fixed": simulation["diff_fixed"],
        "overlaps": want,
        "allow_pending_app": args.allow_pending_app,
        "problems": problems,
        "warnings": warnings,
    }
    if args.json:
        args.json.parent.mkdir(parents=True, exist_ok=True)
        args.json.write_text(json.dumps(report, ensure_ascii=False, indent=1) + "\n",
                             encoding="utf-8")
        print(f"report -> {args.json}")
    print("RESULT:", "PASS" if not problems else f"FAIL ({len(problems)} problem(s), "
          f"{len(warnings)} warning(s))")
    return 0 if not problems else 1


if __name__ == "__main__":
    sys.exit(main())
