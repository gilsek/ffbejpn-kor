"""Verify the v0.2.3-hotfix1 data rev18 packs (no device, no full data-pack download).

Checks
  1. pack structure: no shared entry between the two r3 packs, nothing dropped vs r2,
     CRC/compression/zip64 sanity, sizes under the updater's 2 GiB limit
  2. new-install simulation: every rev17 pack in index order, then units r3, events r3;
     other packs are only inspected through their remote zip directory (Range reads)
  3. update simulation: the broken rev17 state (units r2 -> events r2 -> units r2 again,
     the bug), then units r3 -> events r3
  4. (a) == (b) for all 28 shared masters, and the CoW ids resolve in the extracted tree
     (both .ndjson and the decoded .dat)
  5. DataUpdates.java decision logic (id + sha256 per pack) re-evaluated on installed.json
     from rev17: both packs must be re-unpacked, units first
"""
from __future__ import annotations

import argparse
import hashlib
import json
import shutil
import sys
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
STAGE = ROOT / "build/out/v023_hotfix1"
PACK_OUT = ROOT / "build/out/release_apk/v0.2.3-hotfix1/data"
UNITS_R2 = ROOT / "build/out/v020_gl_port/jpkr-gl-units-r2.zip"
EVENTS_R2 = ROOT / "build/out/v021_hotfix_packs/jpkr-gl-events-r2.zip"
PUBLIC_LATEST = Path(r"D:\Release\ffbejpn-kor\data\latest.json")
DRAFT = STAGE / "latest.rev18.draft.json"
CD_CACHE = STAGE / "cd_cache.json"
WORK = STAGE / "verify"

sys.path.insert(0, str(ROOT / "build"))
import port_gl_units as P  # noqa: E402
from make_fix37_rev18_packs import RemoteZip  # noqa: E402

SHARED = [
    "res/mst/Ver1009_E7YMdK3P.dat", "res/mst/Ver1093_GL9t6cMF.dat",
    "res/mst/Ver1096_S67QEJsz.dat", "res/mst/Ver1215_LM1APs6u.dat",
    "res/mst/Ver199_jTGeKc87.dat", "res/mst/Ver269_7s4egUBN.dat",
    "res/mst/Ver3276_7FGj2bCh.dat", "res/mst/Ver363_sd1a2bPL.dat",
    "res/mst/Ver431_0vf1STU2.dat", "res/mst/Ver4493_TK61DudV.dat",
    "res/mst/Ver610_ZQqB38Ns.dat", "res/mst/Ver764_psuJ5VE2.dat",
    "res/mst/Ver808_Af46DrVW.dat", "res/mst/Ver982_1CUX0Qwr.dat",
    "static/mst_decoded/F_ABILITY_EXPLAIN_MST.ndjson",
    "static/mst_decoded/F_ABILITY_MST.ndjson",
    "static/mst_decoded/F_CHALLENGE_MST.ndjson",
    "static/mst_decoded/F_EQUIP_ITEM_EXPLAIN_MST.ndjson",
    "static/mst_decoded/F_EQUIP_ITEM_MST.ndjson",
    "static/mst_decoded/F_FIELD_EFFECT_MST.ndjson",
    "static/mst_decoded/F_ICON_MST.ndjson",
    "static/mst_decoded/F_ITEM_EXPLAIN_MST.ndjson",
    "static/mst_decoded/F_ITEM_MST.ndjson",
    "static/mst_decoded/F_MATERIA_MST.ndjson",
    "static/mst_decoded/F_NV_EX_CLASS_UP_MST.ndjson",
    "static/mst_decoded/F_RESOURCE_MST.ndjson",
    "static/mst_decoded/F_RULE_MST.ndjson",
    "static/mst_decoded/F_VISION_CARD_ABILITY_ACT_COND_MST.ndjson",
]
COW = [("F_EQUIP_ITEM_MST", "J1YX9kmM", "1100000500"),
       ("F_MATERIA_MST", "H5jBL0Vf", "1500000139"),
       ("F_ITEM_MST", "tL6G9egd", "240000100")]


def sha(path):
    h = hashlib.sha256()
    with open(path, "rb") as fh:
        for block in iter(lambda: fh.read(1 << 20), b""):
            h.update(block)
    return h.hexdigest()


def namelist_cached(url, cache):
    if url in cache:
        return cache[url]
    names = RemoteZip(url).namelist()
    cache[url] = names
    return names


def extract(zip_path, names, dest):
    with zipfile.ZipFile(zip_path) as z:
        have = set(z.namelist())
        for name in names:
            if name not in have:
                continue
            target = dest / name
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_bytes(z.read(name))


def snap(dest):
    return {name: sha(dest / name) for name in SHARED}


def check_ids(dest, log):
    ok = True
    tokens = json.loads((STAGE / "tokens.json").read_text(encoding="utf-8"))
    for table, col, want in COW:
        rows = [json.loads(l) for l in
                (dest / f"static/mst_decoded/{table}.ndjson").read_text(encoding="utf-8").splitlines()
                if l.strip()]
        found = any(str(r.get(col)) == want for r in rows)
        log(f"    {table}.ndjson rows={len(rows)} id {want}: {'OK' if found else 'MISSING'}")
        ok &= found
    # the .dat twin must carry the same rows
    for table, col, want in COW:
        dat_name = next(n for n in SHARED if n.endswith(".dat")
                        and n.split("_", 1)[1].split(".")[0] == tokens[table]["token"])
        rows, _ = P.decode_dat((dest / dat_name).read_bytes(), tokens[table]["key"])
        found = any(str(r.get(col)) == want for r in rows)
        log(f"    {dat_name} rows={len(rows)} id {want}: {'OK' if found else 'MISSING'}")
        ok &= found
    return ok


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--skip-remote", action="store_true")
    args = ap.parse_args()
    WORK.mkdir(parents=True, exist_ok=True)
    latest = json.loads(PUBLIC_LATEST.read_text(encoding="utf-8"))
    draft = json.loads(DRAFT.read_text(encoding="utf-8"))
    packs17 = latest["packs"]
    packs18 = draft["packs"]
    u3 = PACK_OUT / "jpkr-gl-units-r3.zip"
    e3 = PACK_OUT / "jpkr-gl-events-r3.zip"
    problems = []

    def check(cond, msg):
        print(("  OK   " if cond else "  FAIL ") + msg)
        if not cond:
            problems.append(msg)

    print("[1] pack structure")
    with zipfile.ZipFile(u3) as zu, zipfile.ZipFile(e3) as ze, \
            zipfile.ZipFile(UNITS_R2) as zu2, zipfile.ZipFile(EVENTS_R2) as ze2:
        nu, ne = set(zu.namelist()), set(ze.namelist())
        check(not (nu & ne), f"units r3 / events r3 share no entry ({len(nu & ne)} shared)")
        check(nu | ne == set(zu2.namelist()) | set(ze2.namelist()),
              "units r3 + events r3 cover exactly the r2 entry union")
        check(set(zu2.namelist()) - nu == set(SHARED), "units r3 dropped exactly the 28 shared masters")
        check(set(ne) == set(ze2.namelist()), "events r3 kept every events r2 entry")
        for zf, label in ((zu, "units r3"), (ze, "events r3")):
            check(zf.testzip() is None, f"{label}: CRC ok")
            bad = [i.filename for i in zf.infolist() if i.flag_bits & 0x08]
            check(not bad, f"{label}: no data descriptors ({bad[:2]})")
    for path in (u3, e3):
        check(path.stat().st_size < 2147483648, f"{path.name}: {path.stat().st_size} B < 2 GiB")
    by_id17 = {p["id"]: p for p in packs17}
    by_id18 = {p["id"]: p for p in packs18}
    check(draft["revision"] == latest["revision"] + 1, f"rev18 revision={draft['revision']}")
    check(draft["minAppVersionCode"] == 241, "minAppVersionCode stays 241")
    for name, meta in (("gl-units-r3", (u3, "jpkr-gl-units-r3.zip")),
                       ("gl-events-r3", (e3, "jpkr-gl-events-r3.zip"))):
        pack = by_id18[name]
        check(pack["size"] == meta[0].stat().st_size and pack["sha256"] == sha(meta[0]),
              f"{name}: size/sha256 match the file")
        check(pack["url"].endswith(f"/download/v0.2.3-hotfix1/{meta[1]}"), f"{name}: url points at v0.2.3-hotfix1")
        check(pack["size"] < 2147483648 and pack["unpackedSize"] > 0, f"{name}: size fields valid")
    check(draft["downloadBytes"] == sum(p["size"] for p in packs18), "downloadBytes recomputed")
    check(draft["installedBytes"] == sum(p["unpackedSize"] for p in packs18), "installedBytes recomputed")

    print("[2] new install simulation (rev17 index order + r3s, other packs by directory only)")
    cache = json.loads(CD_CACHE.read_text(encoding="utf-8")) if CD_CACHE.is_file() else {}
    dest_new = WORK / "new_install"
    shutil.rmtree(dest_new, ignore_errors=True)
    dest_new.mkdir(parents=True)
    providers = {}
    others = []
    for idx, pack in enumerate(packs18):
        if pack["id"] in ("gl-units-r3", "gl-events-r3"):
            path = u3 if pack["id"] == "gl-units-r3" else e3
            with zipfile.ZipFile(path) as z:
                hit = sorted(set(z.namelist()) & set(SHARED))
            extract(path, SHARED, dest_new)
            print(f"    unpack {pack['id']} (local): provides {len(hit)} of the 28")
        else:
            if args.skip_remote:
                continue
            names = namelist_cached(pack["url"], cache)
            hit = sorted(set(names) & set(SHARED))
            print(f"    {pack['id']}: {len(names)} entries, provides {len(hit)} of the 28")
        others.append((idx, pack["id"], hit))
        for name in hit:
            providers.setdefault(name, []).append((idx, pack["id"]))
    CD_CACHE.write_text(json.dumps(cache), encoding="utf-8")
    if not args.skip_remote:
        last = {n: max(v)[1] for n, v in providers.items()}
        wrong = {n: last.get(n) for n in SHARED if last.get(n) != "gl-events-r3"}
        check(set(providers) == set(SHARED),
              f"every shared master has a provider: {len(providers)}/{len(SHARED)}")
        check(not wrong, f"gl-events-r3 is the last provider (wins) for all 28: {wrong}")
        early = sorted({pid for _, pid, hit in others if hit})
        print(f"    also provided earlier (overwritten, harmless): {early}")
    snap_new = snap(dest_new)

    print("[3] update simulation (rev17 broken state, then r3s)")
    dest_upd = WORK / "update"
    shutil.rmtree(dest_upd, ignore_errors=True)
    dest_upd.mkdir(parents=True)
    extract(UNITS_R2, SHARED, dest_upd)
    extract(EVENTS_R2, SHARED, dest_upd)
    snap_events = snap(dest_upd)
    extract(UNITS_R2, SHARED, dest_upd)
    snap_bug = snap(dest_upd)
    with zipfile.ZipFile(UNITS_R2) as zu2:
        units_hashes = {n: hashlib.sha256(zu2.read(n)).hexdigest() for n in SHARED}
    check(snap_bug == units_hashes, "re-extracting units r2 reproduces the shipped bug state")
    check(snap_bug != snap_events,
          f"the bug did overwrite {sum(1 for n in SHARED if snap_bug[n] != snap_events[n])} "
          "of the 28 events masters")
    extract(u3, SHARED, dest_upd)
    extract(e3, SHARED, dest_upd)
    snap_upd = snap(dest_upd)
    check(snap_upd == snap_new, "new install and update end with identical 28 master hashes")
    broken = [n for n in SHARED if snap_bug[n] != snap_upd[n]]
    print(f"    files the bug had corrupted (now repaired): {len(broken)}")
    for n in broken:
        print(f"      {n}")

    print("[4] CoW ids in the extracted tree")
    a = check_ids(dest_new, print)
    b = check_ids(dest_upd, print)
    check(a and b, "CoW equipment/ability/item ids resolve in both scenarios")

    print("[5] DataUpdates.installPending decision (id + sha256)")
    installed = {"revision": latest["revision"], "packs": packs17}
    pending = []
    for idx, pack in enumerate(packs18):
        same = any(p["id"] == pack["id"] and p["sha256"] == pack["sha256"]
                   for p in installed["packs"])
        if not same:
            pending.append((idx, pack["id"]))
    check(pending == [(11, "gl-units-r3"), (13, "gl-events-r3")],
          f"exactly the two r3 packs are re-unpacked, in index order: {pending}")
    check(next(i for i, _ in pending if _ == "gl-units-r3") <
          next(i for i, _ in pending if _ == "gl-events-r3"),
          "units r3 is unpacked before events r3 (events wins the overlay)")

    out = WORK / "verify_report.json"
    out.write_text(json.dumps({
        "problems": problems,
        "new_install": snap_new,
        "update_after_fix": snap_upd,
        "update_broken_before_fix": snap_bug,
        "repaired_files": broken,
        "other_packs": others,
    }, ensure_ascii=False, indent=1), encoding="utf-8")
    print(f"\nreport: {out}")
    print("RESULT:", "PASS" if not problems else f"FAIL ({len(problems)})")
    return 0 if not problems else 1


if __name__ == "__main__":
    sys.exit(main())
