"""Build the `gl-fix-r1` correction pack (data rev18) and its latest.json draft.

Background: `gl-units` r2 (pack index 11) and `gl-events` r2 (index 13) share 28 master
files.  `DataUpdates.installPending` only re-unpacks packs whose id+sha256 changed, so an
updated install re-extracted the JP-only units copies *after* the GL merged events copies
and lost every GL-only row (CoW equipment / materia / items).  See
scratch/hotfix1_dirty_snapshot/FIX33B_COW_ITEMS.md.

Fix: do not rebuild the two big packs (400 MB+ re-download).  Append one small pack
`gl-fix-r1` at the very end of the packs list that carries only the 28 shared masters in
their *final* form.  Both updaters unpack packs in list order and overwrite, so the last
pack wins for new installs and for updated installs alike (they only fetch this one).

Final version of each shared master:
    base   = gl-events r2 rows (the GL merged superset: units r2 ids are a subset)
    patch  = field-level diff gl-units r1 -> r2 (the v0.2.3 intent: GL awakening lines,
             skill-enhance descriptions, Xenostone naming, F_ITEM_MST +3 rows, ...)
    result = base with the patched columns overwritten (rows only in r2 appended)

`.dat` masters are the AES-CBC line records of the same rows, so a table that received a
patch is re-encoded from the merged rows with the key the game binary declares and is
proved by decode(encode(rows)) == rows.  A table without a patch reuses the events r2
bytes verbatim.

Compression matches the existing packs exactly: `res/mst/*.dat` stored (method 0), text
(`static/mst_decoded/*.ndjson`) deflated (method 8), no data descriptor (bit 3), fixed
2000-01-01 timestamps.  The iOS extractor rejects bit 3 and any method other than 0/8.

Usage:
    python build/make_gl_fix_pack.py                # build the pack + rev18 draft
    python build/make_gl_fix_pack.py --refresh-r1   # re-fetch gl-units r1 from GitHub
    python build/make_gl_fix_pack.py --deflate-dat  # experiment: deflate the .dat entries
"""
from __future__ import annotations

import argparse
import hashlib
import json
import struct
import sys
import urllib.request
import zipfile
import zlib
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
UNITS_R2 = ROOT / "build/out/v020_gl_port/jpkr-gl-units-r2.zip"
EVENTS_R2 = ROOT / "build/out/v021_hotfix_packs/jpkr-gl-events-r2.zip"
UNITS_R1_URL = ("https://github.com/gilsek/ffbejpn-kor/releases/download/v0.2.0/"
                "jpkr-gl-units-r1.zip")
PUBLIC_LATEST = Path(r"D:\Release\ffbejpn-kor\data\latest.json")
SCRATCH = ROOT / "scratch/hotfix1_dirty_snapshot"
STAGE = ROOT / "build/out/v024_glfix"
PACK_OUT = ROOT / "build/out/release_apk/v0.2.3-hotfix1/data"
PACK_NAME = "jpkr-gl-fix-r1.zip"
PACK_ID = "gl-fix-r1"
RELEASE_TAG = "v0.2.3-hotfix1"
REV18_DRAFT = SCRATCH / "latest_rev18_draft.json"
MST_NORMAL_DEFAULT = ROOT / "scratch/fix43/mst_normal"
KO_MST_DIR = ROOT / "build/out/ko_names/mst_ko"
TRANSLATED_KO = ROOT / "translations/gl-events-ko/translated_ko.json"
PACK_OUT_R2 = ROOT / "build/out/release_apk/v0.2.4/data"
PACK_NAME_R2 = "jpkr-gl-fix-r2.zip"
PACK_ID_R2 = "gl-fix-r2"
RELEASE_TAG_R2 = "v0.2.4"
REV19_DRAFT = SCRATCH / "latest_rev19_draft.json"
R2_TABLES = ("F_RECIPE_MST", "F_RECIPE_BOOK_MST")
R2_KEY_COLS = {"F_RECIPE_MST": "MpNE6gB5", "F_RECIPE_BOOK_MST": "staFu8U1"}
R2_TEXT_COLS = {"F_RECIPE_MST": "VC9F3eJn", "F_RECIPE_BOOK_MST": "G4L0YIB2"}
R2_DAT_FALLBACK = {
    "F_RECIPE_MST": "res/mst/Ver577_27pGMZDm.dat",
    "F_RECIPE_BOOK_MST": "res/mst/Ver453_yu5rvEI3.dat",
}

TEXT_EXT = (".json", ".ndjson", ".xml", ".csv", ".txt", ".py", ".fnt")
# Localised display columns: a row the units pack only *gained* in r2 carries English
# there while events r2 already has the Korean line, so those columns stay from events.
LOCALISED_COLS = {
    "G4L0YIB2", "T7aEx3Mj", "VC9F3eJn", "fYhnz5N9", "J5QKLzW7", "SAh4cnW2", "BGWpF0i2",
    "q4mpoKz2", "MkrpdP61", "6p90IFnC", "c8UAx3HX", "2QoE3PtB", "DQ87jGPz", "LNjKzg51",
    "oL6zdpD0", "6uvHX2JG",
}

sys.path.insert(0, str(ROOT / "build"))
import port_gl_units as P  # noqa: E402


def log(msg):
    print(msg, flush=True)


def sha256_bytes(data):
    return hashlib.sha256(data).hexdigest()


def sha_file(path):
    h = hashlib.sha256()
    with open(path, "rb") as fh:
        for block in iter(lambda: fh.read(4 * 1024 * 1024), b""):
            h.update(block)
    return h.hexdigest()


def rows_of(buf):
    return [json.loads(line) for line in buf.decode("utf-8").splitlines() if line.strip()]


def dump_rows(rows):
    return ("\n".join(json.dumps(r, ensure_ascii=False, separators=(",", ":")) for r in rows)
            + "\n").encode("utf-8")


# ------------------------------------------------------------------ remote r1 (Range only)
def http_range(url, start, end):
    req = urllib.request.Request(url, headers={"Range": f"bytes={start}-{end}"})
    with urllib.request.urlopen(req, timeout=180) as resp:
        return resp.read()


class RemoteZip:
    """Minimal ZIP reader over HTTP Range: one small request per member, no full download."""

    def __init__(self, url):
        self.url = url
        with urllib.request.urlopen(
                urllib.request.Request(url, method="HEAD"), timeout=60) as resp:
            resp.read()
            self.size = int(resp.headers["Content-Length"])
        tail_start = max(0, self.size - 131072)
        tail = http_range(url, tail_start, self.size - 1)
        pos = tail.rfind(b"PK\x05\x06")
        assert pos >= 0, "EOCD not found"
        _sig, _d1, _d2, _n1, _n2, cdsize, cdoff, _cl = struct.unpack_from(
            "<IHHHHIIH", tail, pos)
        if cdoff == 0xFFFFFFFF or cdsize == 0xFFFFFFFF:
            lp = tail.rfind(b"PK\x06\x07", 0, pos)
            z64off = struct.unpack_from("<Q", tail, lp + 8)[0]
            z64 = http_range(url, z64off, z64off + 55)
            cdsize, cdoff = struct.unpack_from("<QQ", z64, 40)
        cd = http_range(url, cdoff, cdoff + cdsize - 1)
        self.entries = {}
        p = 0
        while p < len(cd) and cd[p:p + 4] == b"PK\x01\x02":
            (_s, _vm, _vn, _f, method, _t, _d, _crc, csz, usz, nlen, elen, clen,
             _dsk, _ia, _ea, off) = struct.unpack_from("<IHHHHHHIIIHHHHHII", cd, p)
            name = cd[p + 46:p + 46 + nlen].decode("utf-8")
            extra = cd[p + 46 + nlen:p + 46 + nlen + elen]
            if csz == 0xFFFFFFFF or usz == 0xFFFFFFFF or off == 0xFFFFFFFF:
                q = 0
                while q + 4 <= len(extra):
                    hid, hlen = struct.unpack_from("<HH", extra, q)
                    if hid == 1:
                        vals = extra[q + 4:q + 4 + hlen]
                        k = 0
                        if usz == 0xFFFFFFFF:
                            usz = struct.unpack_from("<Q", vals, k)[0]
                            k += 8
                        if csz == 0xFFFFFFFF:
                            csz = struct.unpack_from("<Q", vals, k)[0]
                            k += 8
                        if off == 0xFFFFFFFF:
                            off = struct.unpack_from("<Q", vals, k)[0]
                            k += 8
                    q += 4 + hlen
            self.entries[name] = dict(method=method, csz=csz, usz=usz, off=off)
            p += 46 + nlen + elen + clen

    def read(self, name):
        e = self.entries[name]
        lh = http_range(self.url, e["off"], e["off"] + 29)
        nlen, elen = struct.unpack_from("<HH", lh, 26)
        start = e["off"] + 30 + nlen + elen
        data = http_range(self.url, start, start + e["csz"] - 1)
        return data if e["method"] == 0 else zlib.decompress(data, -15)

    def namelist(self):
        return list(self.entries)


# ------------------------------------------------------------------ token/key table
def token_keys(refresh=False):
    cache = STAGE / "tokens.json"
    if cache.is_file() and not refresh:
        return json.loads(cache.read_text(encoding="utf-8"))
    man = {table: {"token": token, "key": key}
           for table, (token, key) in P.token_manifest().items()}
    cache.parent.mkdir(parents=True, exist_ok=True)
    cache.write_text(json.dumps(man, ensure_ascii=False, indent=1), encoding="utf-8")
    return man


# ------------------------------------------------------------------ build
def write_pack(dst, final, pack_id, deflate_dat=False):
    dst.parent.mkdir(parents=True, exist_ok=True)
    with zipfile.ZipFile(dst, "w", allowZip64=False) as zout:
        for name in sorted(final):
            data = final[name]
            zi = zipfile.ZipInfo(name, date_time=(2000, 1, 1, 0, 0, 0))
            if name.lower().endswith(TEXT_EXT):
                zi.compress_type = zipfile.ZIP_DEFLATED
            else:
                zi.compress_type = (zipfile.ZIP_DEFLATED if deflate_dat and
                                    name.lower().endswith(".dat") else zipfile.ZIP_STORED)
            zi.external_attr = 0o100644 << 16
            zout.writestr(zi, data, compress_type=zi.compress_type,
                          compresslevel=6 if zi.compress_type == zipfile.ZIP_DEFLATED else None)

    with zipfile.ZipFile(dst) as z:
        if z.testzip() is not None:
            raise SystemExit("CRC failure in the built pack")
        infos = z.infolist()
        for i in infos:
            if i.flag_bits & 0x08:
                raise SystemExit(f"data descriptor (bit 3) on {i.filename}")
            if i.compress_type not in (zipfile.ZIP_STORED, zipfile.ZIP_DEFLATED):
                raise SystemExit(f"bad compression on {i.filename}")
            if i.filename.endswith(".dat"):
                want = zipfile.ZIP_DEFLATED if deflate_dat else zipfile.ZIP_STORED
                if i.compress_type != want:
                    raise SystemExit(f"{i.filename}: compression {i.compress_type} != {want}")
            elif i.compress_type != zipfile.ZIP_DEFLATED:
                raise SystemExit(f"{i.filename}: text entry is not deflated")
        unpacked = sum(i.file_size for i in infos)
        if z.namelist() != sorted(final):
            raise SystemExit("entry order/name mismatch in the written pack")
    meta = {
        "id": pack_id, "file": dst.name, "bytes": dst.stat().st_size,
        "unpackedSize": unpacked, "entries": len(infos), "sha256": sha_file(dst),
    }
    log(f"  {dst}")
    log(f"  {meta['bytes']:,} B download ({meta['bytes'] / 1048576:.1f} MB), "
        f"{meta['unpackedSize']:,} B unpacked, {meta['entries']} entries")
    log(f"  sha256 {meta['sha256']}")
    return meta


def resolve_r2_dat_arcname(table, token):
    if KO_MST_DIR.is_dir():
        matches = sorted(KO_MST_DIR.glob(f"Ver*_{token}.dat"))
        if matches:
            return f"res/mst/{matches[0].name}", matches[0]
    return R2_DAT_FALLBACK[table], None


def build_r2(mst_dir=MST_NORMAL_DEFAULT, deflate_dat=False):
    import port_gl_events as E

    man = token_keys()
    tr_tables = json.loads(TRANSLATED_KO.read_text(encoding="utf-8")).get("tables") or {}
    final = {}
    files = []
    injected_ids = {}

    for t in R2_TABLES:
        key_col = R2_KEY_COLS[t]
        text_col = R2_TEXT_COLS[t]
        base_rows = rows_of((mst_dir / f"{t}.ndjson").read_bytes())
        global_rows = rows_of((mst_dir / f"{t}.ndjson.global").read_bytes())
        base_ids = {str(r[key_col]) for r in base_rows}
        global_by_id = {str(r[key_col]): r for r in global_rows}
        tr_table = tr_tables.get(t) or {}
        candidate_ids = set(tr_table.keys()) | set(E.EXTRA_RECIPE_KO.keys())
        new_ids = sorted(candidate_ids - base_ids, key=int)
        if not new_ids:
            raise SystemExit(f"{t}: no new rows found to inject")
        injected_ids[t] = new_ids
        merged = [dict(r) for r in base_rows]
        for rid in new_ids:
            src = global_by_id.get(rid)
            if src is None:
                raise SystemExit(f"{t}: {rid} missing from {mst_dir / (t + '.ndjson.global')}")
            row = dict(src)
            if rid in E.EXTRA_RECIPE_KO:
                ko_val = E.EXTRA_RECIPE_KO[rid]["desc" if t == "F_RECIPE_MST" else "book"]
            else:
                ko_val = (tr_table.get(rid) or {}).get(text_col, "")
            if not ko_val:
                raise SystemExit(f"{t}: {rid} missing Korean text")
            row[text_col] = P.safe_master_text(ko_val)
            merged.append(row)

        if t == "F_RECIPE_BOOK_MST":
            gj = [str(r.get("gJf3zp8a", "")) for r in merged]
            if len(set(gj)) != len(gj):
                raise SystemExit("F_RECIPE_BOOK_MST: duplicate gJf3zp8a detected")

        nd_name = f"static/mst_decoded/{t}.ndjson"
        final[nd_name] = dump_rows(merged)
        dat_name, ko_dat_path = resolve_r2_dat_arcname(t, man[t]["token"])
        double = True
        if ko_dat_path is not None and ko_dat_path.is_file():
            _, double = P.decode_dat(ko_dat_path.read_bytes(), man[t]["key"])
        dat_bytes = P.encode_dat(merged, man[t]["key"], double)
        back, back_double = P.decode_dat(dat_bytes, man[t]["key"])
        if back != merged or back_double != double:
            raise SystemExit(f"{t}: .dat round-trip mismatch")
        final[dat_name] = dat_bytes
        files.append({
            "file": nd_name, "table": t, "base_rows": len(base_rows),
            "added_rows": len(new_ids), "rows": len(merged), "bytes": len(final[nd_name]),
        })
        files.append({
            "file": dat_name, "table": t, "base_rows": len(base_rows),
            "added_rows": len(new_ids), "rows": len(merged), "bytes": len(final[dat_name]),
            "double": double,
        })

    if injected_ids[R2_TABLES[0]] != injected_ids[R2_TABLES[1]]:
        raise SystemExit("injected id mismatch between F_RECIPE_MST and F_RECIPE_BOOK_MST")

    dst = PACK_OUT_R2 / PACK_NAME_R2
    meta = write_pack(dst, final, PACK_ID_R2, deflate_dat=deflate_dat)

    latest = json.loads(PUBLIC_LATEST.read_text(encoding="utf-8"))
    if any(p["id"] == PACK_ID_R2 for p in latest["packs"]):
        raise SystemExit(f"{PACK_ID_R2} is already in {PUBLIC_LATEST}")
    draft = json.loads(json.dumps(latest))
    draft["revision"] = latest["revision"] + 1
    draft["version"] = f"2026.12.11.{draft['revision']}"
    draft["packs"].append({
        "id": PACK_ID_R2,
        "url": f"https://github.com/gilsek/ffbejpn-kor/releases/download/{RELEASE_TAG_R2}/{PACK_NAME_R2}",
        "size": meta["bytes"],
        "unpackedSize": meta["unpackedSize"],
        "sha256": meta["sha256"],
    })
    draft["downloadBytes"] = sum(p["size"] for p in draft["packs"])
    draft["installedBytes"] = sum(p["unpackedSize"] for p in draft["packs"])
    SCRATCH.mkdir(parents=True, exist_ok=True)
    REV19_DRAFT.write_text(json.dumps(draft, ensure_ascii=False, indent=1) + "\n",
                           encoding="utf-8", newline="\n")
    log(f"  rev19 draft: {REV19_DRAFT} (revision {draft['revision']}, "
        f"{len(draft['packs'])} packs)")

    report = {
        "pack": meta, "deflate_dat": deflate_dat, "files": files,
        "injected_ids": injected_ids[R2_TABLES[0]], "draft": str(REV19_DRAFT),
        "mst_dir": str(mst_dir),
    }
    STAGE.mkdir(parents=True, exist_ok=True)
    (STAGE / "build_r2_report.json").write_text(
        json.dumps(report, ensure_ascii=False, indent=1), encoding="utf-8", newline="\n")
    log(f"  build report: {STAGE / 'build_r2_report.json'}")
    return report


def build(deflate_dat=False, refresh_r1=False):
    z_u2 = zipfile.ZipFile(UNITS_R2)
    z_ev = zipfile.ZipFile(EVENTS_R2)
    u2_names, ev_names = z_u2.namelist(), z_ev.namelist()
    overlap = sorted(set(u2_names) & set(ev_names))
    log(f"units r2: {len(u2_names)} entries, events r2: {len(ev_names)}, "
        f"overlap: {len(overlap)} ({sum(n.endswith('.dat') for n in overlap)} .dat, "
        f"{sum(n.endswith('.ndjson') for n in overlap)} .ndjson)")
    if len(overlap) != 28:
        raise SystemExit(f"expected 28 shared masters, found {len(overlap)}")
    for n in overlap:
        if not (n.startswith("res/mst/") or n.startswith("static/mst_decoded/")):
            raise SystemExit(f"unexpected shared path {n}")

    man = token_keys(refresh=refresh_r1)
    tok2table = {v["token"]: t for t, v in man.items()}
    ndjson_tables = {Path(n).stem: n for n in overlap if n.endswith(".ndjson")}
    dat_tables = {}
    for n in overlap:
        if not n.endswith(".dat"):
            continue
        token = Path(n).name.split("_", 1)[1].rsplit(".", 1)[0]
        table = tok2table.get(token)
        if not table:
            raise SystemExit(f"no token->table mapping for {n}")
        dat_tables[table] = n
    tables = sorted(set(ndjson_tables) | set(dat_tables))
    # every table must be representable in both forms, otherwise the pair would drift
    for t in tables:
        if t not in ndjson_tables or t not in dat_tables:
            raise SystemExit(f"{t}: present in only one master form")

    # ---- gl-units r1 (remote, cached) ------------------------------------------------
    r1 = RemoteZip(UNITS_R1_URL)
    r1_names = set(r1.namelist())
    cache_dir = STAGE / "cache_r1"

    def r1_bytes(arcname):
        cache_dir.mkdir(parents=True, exist_ok=True)
        cached = cache_dir / (arcname.replace("/", "__") + ".bin")
        if cached.is_file() and not refresh_r1:
            return cached.read_bytes()
        data = r1.read(arcname)
        cached.write_bytes(data)
        return data

    def table_rows(table, zipf, names, remote=False):
        out = {}
        nd = f"static/mst_decoded/{table}.ndjson"
        if nd in names:
            out["ndjson"] = rows_of(r1_bytes(nd) if remote else zipf.read(nd))
        dat = dat_tables[table]
        if dat in names:
            raw = r1_bytes(dat) if remote else zipf.read(dat)
            rows, double = P.decode_dat(raw, man[table]["key"])
            out["dat"] = (rows, double, raw)
        return out

    r1_rows = {t: table_rows(t, None, r1_names, remote=True) for t in tables}
    r2_rows = {t: table_rows(t, z_u2, u2_names) for t in tables}
    ev_rows = {t: table_rows(t, z_ev, ev_names) for t in tables}

    # .dat and .ndjson of the same master must describe exactly the same rows
    for t in tables:
        for label, got in (("r1", r1_rows[t]), ("r2", r2_rows[t]), ("events", ev_rows[t])):
            if "ndjson" in got and "dat" in got and got["ndjson"] != got["dat"][0]:
                raise SystemExit(f"{t}: .dat/.ndjson mismatch in {label}")
    log("verified: every shared .dat decodes to exactly its .ndjson rows (r1, r2, events)")

    def base_rows(d):
        if "ndjson" in d:
            return d["ndjson"]
        if "dat" in d:
            return d["dat"][0]
        return None

    # ---- v0.2.3 intent patch: gl-units r1 -> r2, per row ---------------------------
    kr = P.row_key
    patch = {}
    for t in tables:
        rows_r1, rows_r2 = base_rows(r1_rows[t]), base_rows(r2_rows[t])
        if rows_r1 is None:
            # Master is new in units r2 (e.g. F_RULE_MST / Ver269): events must already
            # carry every row, otherwise there is no baseline to diff against.
            ev_map = {}
            for row in base_rows(ev_rows[t]):
                ev_map.setdefault(kr(t, row), row)
            diff = [row for row in rows_r2 if ev_map.get(kr(t, row)) != row]
            if diff:
                raise SystemExit(f"{t}: new-in-r2 master differs from events on {len(diff)} rows")
            patch[t] = []
            log(f"  patch {t}: new in r2, identical to events -> nothing to patch")
            continue
        # Some masters repeat their primary key (F_CHALLENGE_MST groups): pair by
        # (key, occurrence).
        d1 = {}
        for row in rows_r1:
            d1.setdefault(kr(t, row), []).append(row)
        seen, tbl_patch, skipped_new = {}, [], []
        for row in rows_r2:
            k = kr(t, row)
            occ = seen.get(k, 0)
            seen[k] = occ + 1
            group = d1.get(k, [])
            before = group[occ] if occ < len(group) else None
            if before == row:
                continue
            if before is None:
                skipped_new.append(row)
                continue
            cols = {c: row[c] for c in row if before.get(c) != row[c]}
            cols.update({c: None for c in before if c not in row})
            tbl_patch.append({"key": list(k), "r1": before, "cols": cols})
        if skipped_new:
            ev_map = {}
            for row in base_rows(ev_rows[t]):
                ev_map.setdefault(kr(t, row), []).append(row)
            for row in skipped_new:
                k = kr(t, row)
                twins = ev_map.get(k)
                if not twins:
                    raise SystemExit(f"{t}: r2-only row {k} missing from events")
                twin = twins[0]
                structural = {c: v for c, v in row.items() if c not in LOCALISED_COLS}
                if any(twin.get(c) != v for c, v in structural.items()):
                    raise SystemExit(f"{t}: r2-only row {k} has structural fields events lacks")
                if [c for c in twin if c not in row]:
                    raise SystemExit(f"{t}: row {k} column drift")
        patch[t] = tbl_patch
        cols = sorted({c for p in tbl_patch for c in p["cols"]})
        log(f"  patch {t}: {len(tbl_patch)} rows touched, {len(skipped_new)} r2-only rows kept "
            f"from events, cols {cols[:8]}{' ...' if len(cols) > 8 else ''}")

    # ---- final rows = events base + patch ------------------------------------------
    def pick_target(candidates, r1_row):
        if r1_row is None or not candidates:
            return None
        for cand in candidates:
            if cand == r1_row:
                return cand
        return min(candidates, key=lambda c: sum(1 for k, v in r1_row.items() if c.get(k) != v))

    def apply_patch(table, rows):
        idx = {}
        for row in rows:
            idx.setdefault(kr(table, row), []).append(row)
        appended = inexact = 0
        for item in patch[table]:
            k = tuple(item["key"])
            group = idx.setdefault(k, [])
            if item["r1"] is None:
                row = group[0] if group else None
            else:
                row = pick_target(group, item["r1"])
                if row is not None and row != item["r1"]:
                    inexact += 1
            if row is None:
                row = {}
                rows.append(row)
                group.append(row)
                appended += 1
            for col, val in item["cols"].items():
                if val is None:
                    row.pop(col, None)
                else:
                    row[col] = val
        return appended, inexact

    final = {}   # arcname -> bytes
    files = []   # per-file verdict rows
    for t in tables:
        nd_name = ndjson_tables[t]
        dat_name = dat_tables[t]
        nd_rows = [dict(r) for r in base_rows(ev_rows[t])]
        appended, inexact = apply_patch(t, nd_rows)
        final[nd_name] = dump_rows(nd_rows)
        dat_rows = [dict(r) for r in ev_rows[t]["dat"][0]]
        d_appended, d_inexact = apply_patch(t, dat_rows)
        if (d_appended, d_inexact) != (appended, inexact):
            raise SystemExit(f"{t}: .ndjson and .dat patch application diverged")
        if dat_rows != nd_rows:
            raise SystemExit(f"{t}: merged .dat rows != merged .ndjson rows")
        if patch[t]:
            dat_bytes = P.encode_dat(dat_rows, man[t]["key"], ev_rows[t]["dat"][1])
            back, _double = P.decode_dat(dat_bytes, man[t]["key"])
            if back != dat_rows:
                raise SystemExit(f"{t}: .dat round-trip mismatch")
            dat_action = "events .dat + v0.2.3 edits, re-encoded"
        else:
            dat_bytes = ev_rows[t]["dat"][2]
            if P.decode_dat(dat_bytes, man[t]["key"])[0] != dat_rows:
                raise SystemExit(f"{t}: events .dat copy does not decode to its rows")
            dat_action = "events .dat kept byte-for-byte"
        final[dat_name] = dat_bytes
        if patch[t]:
            nd_action = f"events rows + {len(patch[t])} v0.2.3 row edits"
        else:
            nd_action = "events rows unchanged"
        files.append({
            "file": nd_name, "table": t, "action": nd_action,
            "patch_rows": len(patch[t]), "appended_rows": appended,
            "inexact_match": inexact, "rows": len(nd_rows), "bytes": len(final[nd_name]),
        })
        files.append({
            "file": dat_name, "table": t, "action": dat_action,
            "patch_rows": len(patch[t]), "appended_rows": d_appended,
            "inexact_match": d_inexact, "rows": len(dat_rows), "bytes": len(final[dat_name]),
        })
    if set(final) != set(overlap):
        raise SystemExit("final file set is not exactly the 28 shared masters")
    log(f"merged {len(final)} files (28 masters x .dat/.ndjson)")

    dst = PACK_OUT / PACK_NAME
    meta = write_pack(dst, final, PACK_ID, deflate_dat=deflate_dat)

    # ---- rev18 latest.json draft ---------------------------------------------------
    latest = json.loads(PUBLIC_LATEST.read_text(encoding="utf-8"))
    by_id = {p["id"]: p for p in latest["packs"]}
    for pid, want in (("gl-units-r1", "jpkr-gl-units-r2.zip"),
                      ("gl-events-r2", "jpkr-gl-events-r2.zip")):
        if not by_id[pid]["url"].endswith(want):
            raise SystemExit(f"{pid} does not point at {want} in {PUBLIC_LATEST}")
    if any(p["id"] == PACK_ID for p in latest["packs"]):
        raise SystemExit(f"{PACK_ID} is already in {PUBLIC_LATEST}")
    draft = json.loads(json.dumps(latest))
    draft["revision"] = latest["revision"] + 1
    draft["version"] = "2026.12.10.18"
    draft["packs"].append({
        "id": PACK_ID,
        "url": f"https://github.com/gilsek/ffbejpn-kor/releases/download/{RELEASE_TAG}/{PACK_NAME}",
        "size": meta["bytes"],
        "unpackedSize": meta["unpackedSize"],
        "sha256": meta["sha256"],
    })
    draft["downloadBytes"] = sum(p["size"] for p in draft["packs"])
    draft["installedBytes"] = sum(p["unpackedSize"] for p in draft["packs"])
    SCRATCH.mkdir(parents=True, exist_ok=True)
    REV18_DRAFT.write_text(json.dumps(draft, ensure_ascii=False, indent=1) + "\n",
                           encoding="utf-8")
    log(f"  rev18 draft: {REV18_DRAFT} (revision {draft['revision']}, "
        f"{len(draft['packs'])} packs)")

    report = {
        "pack": meta, "deflate_dat": deflate_dat, "files": files,
        "patch": patch, "draft": str(REV18_DRAFT),
        "overlap": overlap,
    }
    STAGE.mkdir(parents=True, exist_ok=True)
    (STAGE / "build_report.json").write_text(
        json.dumps(report, ensure_ascii=False, indent=1), encoding="utf-8")
    (STAGE / "patch.json").write_text(
        json.dumps(patch, ensure_ascii=False, indent=1), encoding="utf-8")
    log(f"  build report: {STAGE / 'build_report.json'}")
    return report


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--deflate-dat", action="store_true",
                    help="also deflate the .dat entries (smaller, still method 0/8 only)")
    ap.add_argument("--refresh-r1", action="store_true", help="re-fetch gl-units r1")
    ap.add_argument("--build-r2", action="store_true",
                    help="build the gl-fix-r2 recipe pack from local scratch/fix43/mst_normal")
    ap.add_argument("--mst-dir", type=Path, default=MST_NORMAL_DEFAULT,
                    help="source mst_normal directory for --build-r2")
    args = ap.parse_args()
    if args.build_r2:
        build_r2(mst_dir=args.mst_dir, deflate_dat=args.deflate_dat)
    else:
        build(deflate_dat=args.deflate_dat, refresh_r1=args.refresh_r1)
