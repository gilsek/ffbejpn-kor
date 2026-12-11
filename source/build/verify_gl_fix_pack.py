"""Verify the `gl-fix-r1` correction pack (data rev18) without a device.

Only the 28 shared masters, the two source packs and the new pack are touched; the large
`data-*` packs are never opened.

  [1] pack structure: exactly the 28 shared masters, per-entry compression identical to the
      existing packs (.dat stored, .ndjson deflated), no data descriptor (iOS bit 3),
      CRC clean, under the updater's 2 GiB limit
  [2] (a) new install simulation: gl-units r2 -> gl-events r2 -> gl-fix-r1
  [3] (b) update simulation: gl-units r2 -> gl-events r2 -> gl-units r2 again (the shipped
      bug) -> gl-fix-r1; hashes of the 28 files must equal (a)
  [4] CoW ids resolve in both trees (F_EQUIP_ITEM_MST 1100000500, F_MATERIA_MST 1500000139,
      F_ITEM_MST 240000100), in the .ndjson and in the decoded .dat
  [5] the v0.2.3 intent survived: every r1 -> r2 field edit is present in the final rows,
      both id sets are preserved, untouched masters stay byte-identical to gl-events r2
  [6] both updaters' decision logic on a rev17 install: only gl-fix-r1 is pending, and it is
      the last pack (so it wins the overlay) for Android and iOS
  [7] latest.json draft: revision 18, minAppVersionCode 241, pack appended last, size,
      unpackedSize, sha256, downloadBytes/installedBytes

Usage: python build/verify_gl_fix_pack.py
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
sys.path.insert(0, str(ROOT / "build"))
import port_gl_units as P
import port_gl_events as E
from make_gl_fix_pack import (
    EVENTS_R2, MST_NORMAL_DEFAULT, PACK_ID, PACK_ID_R2, PACK_NAME, PACK_NAME_R2,
    PACK_OUT, PACK_OUT_R2, PUBLIC_LATEST, R2_KEY_COLS, R2_TABLES, R2_TEXT_COLS,
    RELEASE_TAG, RELEASE_TAG_R2, REV18_DRAFT, REV19_DRAFT, STAGE, TRANSLATED_KO,
    UNITS_R2, resolve_r2_dat_arcname, token_keys,
)

WORK = STAGE / "verify"
FIX = PACK_OUT / PACK_NAME
COW = [("F_EQUIP_ITEM_MST", "J1YX9kmM", "1100000500"),
       ("F_MATERIA_MST", "H5jBL0Vf", "1500000139"),
       ("F_ITEM_MST", "tL6G9egd", "240000100")]
ASSUMED_LIMIT = 2147483648

problems = []


def check(cond, msg):
    print(("  OK   " if cond else "  FAIL ") + msg, flush=True)
    if not cond:
        problems.append(msg)


def sha(path):
    h = hashlib.sha256()
    with open(path, "rb") as fh:
        for block in iter(lambda: fh.read(1 << 20), b""):
            h.update(block)
    return h.hexdigest()


def extract(src, names, dest):
    with zipfile.ZipFile(src) as z:
        have = set(z.namelist())
        for name in names:
            if name not in have:
                continue
            target = dest / name
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_bytes(z.read(name))


def rows(path):
    return [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines()
            if line.strip()]


def main():
    man = token_keys()
    tok2table = {v["token"]: t for t, v in man.items()}
    patch = json.loads((STAGE / "patch.json").read_text(encoding="utf-8"))
    build = json.loads((STAGE / "build_report.json").read_text(encoding="utf-8"))
    latest = json.loads(PUBLIC_LATEST.read_text(encoding="utf-8"))
    draft = json.loads(REV18_DRAFT.read_text(encoding="utf-8"))

    with zipfile.ZipFile(UNITS_R2) as zu, zipfile.ZipFile(EVENTS_R2) as ze, \
            zipfile.ZipFile(FIX) as zf:
        u2, ev, fx = zu.namelist(), ze.namelist(), zf.namelist()
        shared = sorted(set(u2) & set(ev))
        dat_of = {tok2table[n.split("_", 1)[1].rsplit(".", 1)[0]]:
                  n for n in shared if n.endswith(".dat")}
        nd_of = {Path(n).stem: n for n in shared if n.endswith(".ndjson")}

        print("[1] pack structure")
        check(sorted(fx) == shared, f"gl-fix-r1 carries exactly the {len(shared)} shared "
                                    f"masters ({len(fx)} entries)")
        check(zf.testzip() is None, "CRC clean")
        check(not [i.filename for i in zf.infolist() if i.flag_bits & 0x08],
              "no data descriptor (bit 3) - iOS rejects it")
        bad = [i.filename for i in zf.infolist()
               if i.filename.endswith(".dat") and i.compress_type != zipfile.ZIP_STORED]
        check(not bad, f"every .dat is stored, like the existing packs ({bad[:2]})")
        bad = [i.filename for i in zf.infolist()
               if i.filename.endswith(".ndjson") and i.compress_type != zipfile.ZIP_DEFLATED]
        check(not bad, f"every .ndjson is deflated, like the existing packs ({bad[:2]})")
        check(FIX.stat().st_size < ASSUMED_LIMIT,
              f"pack is {FIX.stat().st_size:,} B < 2 GiB (DataUpdates.java:475)")
        for t in sorted(set(dat_of) | set(nd_of)):
            if P.decode_dat(zf.read(dat_of[t]), man[t]["key"])[0] != \
                    [json.loads(l) for l in zf.read(nd_of[t]).decode("utf-8").splitlines()
                     if l.strip()]:
                check(False, f"{t}: .dat and .ndjson inside the pack disagree")
                break
        else:
            check(True, "inside the pack every .dat decodes to exactly its .ndjson rows")

    # ---- (a) new install ------------------------------------------------------------
    print("[2] (a) new install: gl-units r2 -> gl-events r2 -> gl-fix-r1")
    a = WORK / "new_install"
    shutil.rmtree(a, ignore_errors=True)
    a.mkdir(parents=True)
    for label, src in (("gl-units r2", UNITS_R2), ("gl-events r2", EVENTS_R2),
                       ("gl-fix-r1", FIX)):
        extract(src, shared, a)
        print(f"    unpacked {label}")
    snap_a = {n: sha(a / n) for n in shared}

    # ---- (b) update user ------------------------------------------------------------
    print("[3] (b) update user: gl-units r2 -> gl-events r2 -> gl-units r2 again -> gl-fix-r1")
    b = WORK / "update"
    shutil.rmtree(b, ignore_errors=True)
    b.mkdir(parents=True)
    for label, src in (("gl-units r2", UNITS_R2), ("gl-events r2", EVENTS_R2),
                       ("gl-units r2 re-extract (the rev17 bug)", UNITS_R2)):
        extract(src, shared, b)
        print(f"    unpacked {label}")
    snap_bug = {n: sha(b / n) for n in shared}
    bug_missing = sum(1 for table, col, want in COW
                      if not any(str(r.get(col)) == want for r in rows(b / nd_of[table])))
    extract(FIX, shared, b)
    print("    unpacked gl-fix-r1")
    snap_b = {n: sha(b / n) for n in shared}

    with zipfile.ZipFile(UNITS_R2) as zu:
        units_hashes = {n: hashlib.sha256(zu.read(n)).hexdigest() for n in shared}
    check(snap_bug == units_hashes,
          "the rev17 bug state really is the gl-units r2 copies (bug reproduced)")
    check(bug_missing >= 2,
          f"the bug state loses {bug_missing}/{len(COW)} CoW ids (this is what users saw)")
    check(snap_bug != snap_a,
          f"(a) differs from the bug state for "
          f"{sum(1 for n in shared if snap_bug[n] != snap_a[n])} of 28 files")
    check(snap_a == snap_b, "(a) and (b) end with identical hashes for all 28 masters")
    if snap_a != snap_b:
        for n in shared:
            if snap_a[n] != snap_b[n]:
                print(f"      differs: {n}")

    # ---- CoW ids -------------------------------------------------------------------
    print("[4] CoW ids in the extracted trees")

    def ids_ok(dest, tag):
        ok = True
        for table, col, want in COW:
            rs = rows(dest / nd_of[table])
            found = any(str(r.get(col)) == want for r in rs)
            dr, _ = P.decode_dat((dest / dat_of[table]).read_bytes(), man[table]["key"])
            found_dat = any(str(r.get(col)) == want for r in dr)
            print(f"    [{tag}] {table}: {len(rs)} rows, id {want} "
                  f"ndjson={'OK' if found else 'MISSING'} dat={'OK' if found_dat else 'MISSING'}")
            ok &= found and found_dat
        return ok

    check(ids_ok(a, "a"), "(a) CoW equipment / materia / item ids resolve")
    check(ids_ok(b, "b"), "(b) CoW equipment / materia / item ids resolve")

    # ---- intent --------------------------------------------------------------------
    print("[5] v0.2.3 intent (gl-units r1 -> r2 edits) and GL superset")
    final_rows = {t: rows(a / nd_of[t]) for t in nd_of}
    ev_rows = {}
    with zipfile.ZipFile(EVENTS_R2) as ze, zipfile.ZipFile(UNITS_R2) as zu:
        for t in nd_of:
            ev_rows[t] = [json.loads(l) for l in ze.read(nd_of[t]).decode("utf-8").splitlines()
                          if l.strip()]
        u2_rows = {t: [json.loads(l) for l in zu.read(nd_of[t]).decode("utf-8").splitlines()
                       if l.strip()] for t in nd_of}
    lost_events = lost_units = 0
    for t in sorted(nd_of):
        keys_final = {P.row_key(t, r) for r in final_rows[t]}
        for r in ev_rows[t]:
            if P.row_key(t, r) not in keys_final:
                lost_events += 1
        for r in u2_rows[t]:
            if P.row_key(t, r) not in keys_final:
                lost_units += 1
    check(lost_events == 0, f"every gl-events r2 row survives (lost {lost_events})")
    check(lost_units == 0, f"every gl-units r2 row survives (lost {lost_units})")

    applied = missing = 0
    samples = []
    for t, items in patch.items():
        if not items:
            continue
        index = {}
        for r in final_rows[t]:
            index.setdefault(P.row_key(t, r), []).append(r)
        for item in items:
            k = tuple(item["key"])
            group = index.get(k, [])
            hit = any(all(str(r.get(c)) == str(v) if v is not None else c not in r
                          for c, v in item["cols"].items()) for r in group)
            applied += hit
            missing += (not hit)
            if hit and len(samples) < 3:
                col = next((c for c in item["cols"]
                            if isinstance(item["cols"][c], str)
                            and len(item["cols"][c]) > 12), None)
                if col:
                    samples.append((t, k, col, item["r1"].get(col), item["cols"][col]))
    total_patch = sum(len(v) for v in patch.values())
    check(missing == 0, f"all {total_patch} r1 -> r2 field edits are present in the final rows "
                        f"({applied} matched, {missing} missing)")
    for t, k, col, before, after in samples:
        print(f"    sample {t} key={k[0]} col={col}")
        print(f"      r1: {str(before)[:60]}")
        print(f"      r2: {str(after)[:60]}")

    untouched = [t for t, v in patch.items() if not v]
    with zipfile.ZipFile(EVENTS_R2) as ze:
        same_dat = all(
            snap_a[dat_of[t]] == hashlib.sha256(ze.read(dat_of[t])).hexdigest()
            for t in untouched)
    check(same_dat, f"the {len(untouched)} masters without a v0.2.3 edit stay byte-identical "
                    f"to gl-events r2")

    # ---- updater decision ----------------------------------------------------------
    print("[6] updater decision on a rev17 install")
    installed = {"revision": latest["revision"], "packs": latest["packs"],
                 "minAppVersionCode": latest["minAppVersionCode"]}
    pending = []
    for idx, pack in enumerate(draft["packs"]):
        same = any(p["id"] == pack["id"] and p["sha256"] == pack["sha256"]
                   for p in installed["packs"])
        if not same:
            pending.append((idx, pack["id"], pack["size"]))
    check([p[1] for p in pending] == [PACK_ID],
          f"Android + iOS see exactly one pending pack: {[p[1] for p in pending]}")
    check(pending and pending[0][0] == len(draft["packs"]) - 1,
          f"gl-fix-r1 is the last pack (index {pending[0][0]}) so it wins the overlay")
    check(sum(p[2] for p in pending) == FIX.stat().st_size,
          "the user downloads only the fix pack: "
          f"{sum(p[2] for p in pending):,} B")
    check(draft["minAppVersionCode"] == 241,
          "minAppVersionCode 241 = running v0.2.3 -> update is offered, not blocked")

    # ---- draft ---------------------------------------------------------------------
    print("[7] latest.json draft")
    check(draft["revision"] == latest["revision"] + 1,
          f"revision {draft['revision']} (= {latest['revision']} + 1)")
    check(draft["packs"][:-1] == latest["packs"], "every existing pack row is unchanged")
    last = draft["packs"][-1]
    check(last["id"] == PACK_ID and last["size"] == FIX.stat().st_size
          and last["sha256"] == sha(FIX) and last["unpackedSize"] == build["pack"]["unpackedSize"],
          "appended pack: size / unpackedSize / sha256 match the built file")
    check(last["url"] == f"https://github.com/gilsek/ffbejpn-kor/releases/download/"
                         f"{RELEASE_TAG}/{PACK_NAME}",
          f"url points at the {RELEASE_TAG} release asset")
    check(draft["downloadBytes"] == sum(p["size"] for p in draft["packs"])
          and draft["installedBytes"] == sum(p["unpackedSize"] for p in draft["packs"]),
          "downloadBytes / installedBytes recomputed")
    check(all(p["id"] != PACK_ID for p in latest["packs"]), "rev17 does not already contain it")

    out = WORK / "verify_report.json"
    out.write_text(json.dumps({
        "problems": problems,
        "sha256_new_install": snap_a,
        "sha256_bug_state": snap_bug,
        "files_changed_by_fix": [n for n in shared if snap_bug[n] != snap_a[n]],
        "patch_rows_total": total_patch,
        "pending_on_rev17": pending,
    }, ensure_ascii=False, indent=1), encoding="utf-8")
    print(f"\nreport: {out}")
    print("RESULT:", "PASS" if not problems else f"FAIL ({len(problems)})")
    return 0 if not problems else 1


def verify_r2(mst_dir):
    man = token_keys()
    fix_r2 = PACK_OUT_R2 / PACK_NAME_R2
    latest = json.loads(PUBLIC_LATEST.read_text(encoding="utf-8"))
    draft = json.loads(REV19_DRAFT.read_text(encoding="utf-8"))
    tr_tables = json.loads(TRANSLATED_KO.read_text(encoding="utf-8")).get("tables") or {}

    expected_entries = []
    dat_of = {}
    nd_of = {}
    for t in R2_TABLES:
        dat_name, _ = resolve_r2_dat_arcname(t, man[t]["token"])
        nd_name = f"static/mst_decoded/{t}.ndjson"
        dat_of[t] = dat_name
        nd_of[t] = nd_name
        expected_entries.extend([dat_name, nd_name])
    expected_entries.sort()

    check(fix_r2.is_file(), f"pack exists: {fix_r2}")
    if not fix_r2.is_file():
        return 1

    with zipfile.ZipFile(fix_r2) as zf:
        fx = zf.namelist()
        print("[1] gl-fix-r2 pack structure")
        check(sorted(fx) == expected_entries,
              f"gl-fix-r2 carries exactly 4 entries ({len(fx)} found)")
        check(zf.testzip() is None, "CRC clean")
        infos = zf.infolist()
        check(not [i.filename for i in infos if i.flag_bits & 0x08],
              "no data descriptor (bit 3) - iOS rejects it")
        check(not [i.filename for i in infos if i.date_time != (2000, 1, 1, 0, 0, 0)],
              "all entries have fixed timestamp 2000-01-01 00:00:00")
        bad_dat = [i.filename for i in infos
                   if i.filename.endswith(".dat") and i.compress_type != zipfile.ZIP_STORED]
        check(not bad_dat, f"every .dat is ZIP_STORED (method 0) ({bad_dat})")
        bad_nd = [i.filename for i in infos
                  if i.filename.endswith(".ndjson") and i.compress_type != zipfile.ZIP_DEFLATED]
        check(not bad_nd, f"every .ndjson is ZIP_DEFLATED (method 8) ({bad_nd})")
        check(fix_r2.stat().st_size < ASSUMED_LIMIT,
              f"pack is {fix_r2.stat().st_size:,} B < 2 GiB")

        print("[2] master contents, round-trip and row counts vs scratch/fix43/mst_normal")
        for t in R2_TABLES:
            key_col = R2_KEY_COLS[t]
            text_col = R2_TEXT_COLS[t]
            nd_rows = [json.loads(l) for l in zf.read(nd_of[t]).decode("utf-8").splitlines()
                       if l.strip()]
            base_rows = rows(mst_dir / f"{t}.ndjson")
            global_by_id = {str(r[key_col]): r for r in rows(mst_dir / f"{t}.ndjson.global")}
            check(len(base_rows) == 2334, f"{t}: mst_normal base has 2,334 rows ({len(base_rows)})")
            check(len(nd_rows) == 2405, f"{t}: pack .ndjson has 2,405 rows ({len(nd_rows)})")
            check(nd_rows[:len(base_rows)] == base_rows,
                  f"{t}: all {len(base_rows)} base rows preserved losslessly")

            added = nd_rows[len(base_rows):]
            check(len(added) == 71, f"{t}: exactly 71 new rows added ({len(added)})")
            bad_added = []
            for row in added:
                rid = str(row.get(key_col, ""))
                src = global_by_id.get(rid)
                if not src:
                    bad_added.append((rid, "missing_global"))
                    continue
                if rid in E.EXTRA_RECIPE_KO:
                    want_ko = P.safe_master_text(
                        E.EXTRA_RECIPE_KO[rid]["desc" if t == "F_RECIPE_MST" else "book"]
                    )
                else:
                    want_ko = P.safe_master_text((tr_tables.get(t, {}).get(rid) or {}).get(text_col, ""))
                expected_row = dict(src)
                expected_row[text_col] = want_ko
                if row != expected_row:
                    bad_added.append((rid, "row_mismatch"))
            check(not bad_added, f"{t}: 71 added rows match .global + Korean seed ({bad_added[:3]})")

            dat_raw = zf.read(dat_of[t])
            decoded, double = P.decode_dat(dat_raw, man[t]["key"])
            check(double is True and decoded == nd_rows,
                  f"{t}: .dat decodes (double=True) to exact .ndjson rows")
            reencoded = P.encode_dat(nd_rows, man[t]["key"], True)
            redecoded, _ = P.decode_dat(reencoded, man[t]["key"])
            check(redecoded == nd_rows, f"{t}: encode_dat/decode_dat round-trip matches")

            if t == "F_RECIPE_BOOK_MST":
                gj = [str(r.get("gJf3zp8a", "")) for r in nd_rows]
                check(len(set(gj)) == len(gj),
                      f"F_RECIPE_BOOK_MST: gJf3zp8a has 0 duplicates ({len(gj)} unique)")

        unpacked_size = sum(i.file_size for i in infos)

    print("[3] latest_rev19_draft.json checks")
    check(draft["revision"] == latest["revision"] + 1,
          f"revision {draft['revision']} == {latest['revision']} + 1")
    check(draft["packs"][:-1] == latest["packs"], "existing packs unchanged")
    last = draft["packs"][-1]
    check(last["id"] == PACK_ID_R2 and last["size"] == fix_r2.stat().st_size
          and last["unpackedSize"] == unpacked_size and last["sha256"] == sha(fix_r2),
          "gl-fix-r2 pack metadata matches file size/unpackedSize/sha256")
    check(last["url"] == f"https://github.com/gilsek/ffbejpn-kor/releases/download/"
                         f"{RELEASE_TAG_R2}/{PACK_NAME_R2}",
          f"url points to {RELEASE_TAG_R2}/{PACK_NAME_R2}")
    check(draft["downloadBytes"] == sum(p["size"] for p in draft["packs"])
          and draft["installedBytes"] == sum(p["unpackedSize"] for p in draft["packs"]),
          "downloadBytes / installedBytes match sum of packs")

    installed = {(p["id"], p["sha256"]) for p in latest["packs"]}
    pending = [p["id"] for p in draft["packs"] if (p["id"], p["sha256"]) not in installed]
    check(pending == [PACK_ID_R2], f"rev18 -> rev19 pending pack is only {[PACK_ID_R2]} ({pending})")

    WORK.mkdir(parents=True, exist_ok=True)
    out = WORK / "verify_r2_report.json"
    out.write_text(json.dumps({
        "problems": problems,
        "pack": str(fix_r2),
        "sha256": sha(fix_r2),
        "size": fix_r2.stat().st_size,
        "unpackedSize": unpacked_size,
        "pending_on_rev18": pending,
    }, ensure_ascii=False, indent=1), encoding="utf-8", newline="\n")
    print(f"\nreport: {out}")
    print("RESULT:", "PASS" if not problems else f"FAIL ({len(problems)})")
    return 0 if not problems else 1


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--r2", action="store_true",
                    help="verify gl-fix-r2 against scratch/fix43/mst_normal")
    ap.add_argument("--mst-dir", type=Path, default=MST_NORMAL_DEFAULT,
                    help="source mst_normal directory for --r2")
    args = ap.parse_args()
    sys.exit(verify_r2(args.mst_dir) if args.r2 else main())
