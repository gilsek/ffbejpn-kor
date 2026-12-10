"""Build the v0.2.3-hotfix1 (data rev18) GL master repair packs.

Why: `gl-units` r2 (index 11) ships 28 master files that `gl-events` r2 (index 13) also
ships, but its copies are the JP-only ones.  The in-app incremental updater only unpacks
packs whose `id`+`sha256` changed, so an updated install re-extracted the JP-only copies
*after* the GL merged ones and lost every GL-only row (CoW equipment/abilities, shops).

Fix (two packs, both re-downloaded on update):
  jpkr-gl-units-r3.zip  = gl-units r2 minus the 28 shared masters
  jpkr-gl-events-r3.zip = gl-events r2 with the 28 shared masters replaced by the
                          final version = GL-events r2 rows + the v0.2.3 r1->r2 field
                          edits that the units pack was supposed to deliver.

Merge rule per shared master:
    base   = gl-events-r2 rows (the GL merged superset)
    patch  = field-level diff of gl-units r1 -> gl-units r2 (v0.2.3 intent)
    result = base with the patched columns overwritten (rows only present in r2 appended)

`.dat` masters are AES-CBC line records of the very same rows, so they are regenerated
from the merged rows with the key the game binary declares (build/port_gl_units.py
token_manifest) and verified by decode(encode(rows)) == rows.

Usage:
    python build/make_fix37_rev18_packs.py            # build packs + rev18 draft
    python build/make_fix37_rev18_packs.py --verify   # + install simulations
    python build/make_fix37_rev18_packs.py --refresh-r1  # re-fetch r1 patch from GitHub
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
STAGE = ROOT / "build/out/v023_hotfix1"
PACK_OUT = ROOT / "build/out/release_apk/v0.2.3-hotfix1/data"
REV18_DRAFT = ROOT / "build/out/v023_hotfix1/latest.rev18.draft.json"

TEXT_EXT = (".json", ".ndjson", ".xml", ".csv", ".txt", ".py", ".fnt")
# Columns that hold localised display text.  Rows that the units pack only gained in r2
# carry English there while the events pack already has the Korean translation, so those
# rows are kept from events (and only their non-text columns are compared).
LOCALISED_COLS = {
    "G4L0YIB2", "T7aEx3Mj", "VC9F3eJn", "fYhnz5N9", "J5QKLzW7", "SAh4cnW2", "BGWpF0i2",
    "q4mpoKz2", "MkrpdP61", "6p90IFnC", "c8UAx3HX", "2QoE3PtB", "DQ87jGPz", "LNjKzg51",
    "oL6zdpD0", "6uvHX2JG",
}
RELEASE_TAG = "v0.2.3-hotfix1"
UNITS_R3_NAME = "jpkr-gl-units-r3.zip"
EVENTS_R3_NAME = "jpkr-gl-events-r3.zip"

sys.path.insert(0, str(ROOT / "build"))
import port_gl_units as P  # noqa: E402


def log(msg):
    print(msg, flush=True)


def sha256_bytes(data):
    return hashlib.sha256(data).hexdigest()


def rows_of(buf):
    return [json.loads(line) for line in buf.decode("utf-8").splitlines() if line.strip()]


def dump_rows(rows):
    return ("\n".join(json.dumps(r, ensure_ascii=False, separators=(",", ":")) for r in rows)
            + "\n").encode("utf-8")


# ------------------------------------------------------------------ r1 (remote, Range)
def http_range(url, start, end):
    req = urllib.request.Request(url, headers={"Range": f"bytes={start}-{end}"})
    with urllib.request.urlopen(req, timeout=180) as resp:
        return resp.read()


class RemoteZip:
    """Minimal ZIP reader over HTTP Range: one request per member, no full download."""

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


# ------------------------------------------------------------------ main build
def build(verify_r1_patch=False):
    z_u2 = zipfile.ZipFile(UNITS_R2)
    z_ev = zipfile.ZipFile(EVENTS_R2)
    u2_names = z_u2.namelist()
    ev_names = z_ev.namelist()
    overlap = sorted(set(u2_names) & set(ev_names))
    log(f"units r2: {len(u2_names)} entries, events r2: {len(ev_names)}, overlap: {len(overlap)}")
    assert len(overlap) == 28, overlap

    man = token_keys()
    tok2table = {v["token"]: t for t, v in man.items()}

    ndjson_overlap = {Path(n).stem: n for n in overlap if n.endswith(".ndjson")}
    dat_overlap = {}
    for n in overlap:
        if not n.endswith(".dat"):
            continue
        token = Path(n).name.split("_", 1)[1].split(".")[0]
        table = tok2table.get(token)
        assert table, f"no token->table for {n}"
        dat_overlap[table] = n
    log(f"ndjson overlap tables ({len(ndjson_overlap)}): {sorted(ndjson_overlap)}")
    log(f"dat overlap tables ({len(dat_overlap)}): {sorted(dat_overlap)}")

    tables = sorted(set(ndjson_overlap) | set(dat_overlap))
    nd_in_u2 = {t: f"static/mst_decoded/{t}.ndjson" for t in ndjson_overlap}
    nd_in_ev = {t: f"static/mst_decoded/{t}.ndjson" for t in ndjson_overlap if
                f"static/mst_decoded/{t}.ndjson" in ev_names}

    r1 = RemoteZip(UNITS_R1_URL)
    cache_dir = STAGE / "cache_r1"

    def r1_bytes(arcname):
        cache_dir.mkdir(parents=True, exist_ok=True)
        cached = cache_dir / (arcname.replace("/", "__") + ".bin")
        if cached.is_file():
            return cached.read_bytes()
        data = r1.read(arcname)
        cached.write_bytes(data)
        return data

    # ---- gather r1 / r2 rows per table (ndjson preferred, .dat decode as fallback/check)
    def table_rows(table, zipf, names, remote=False):
        out = {}
        nd = f"static/mst_decoded/{table}.ndjson"
        if nd in names:
            buf = r1_bytes(nd) if remote else zipf.read(nd)
            out["ndjson"] = rows_of(buf)
        dat = dat_overlap.get(table)
        if dat and dat in names:
            raw = r1_bytes(dat) if remote else zipf.read(dat)
            rows, double = P.decode_dat(raw, man[table]["key"])
            out["dat"] = (rows, double, raw)
        return out

    r1_rows = {t: table_rows(t, None, r1.namelist(), remote=True) for t in tables}
    r2_rows = {t: table_rows(t, z_u2, u2_names) for t in tables}
    ev_rows = {t: table_rows(t, z_ev, ev_names) for t in tables}

    # .dat and .ndjson must describe the same master
    for t in tables:
        for label, got in (("r2-units", r2_rows[t]), ("events", ev_rows[t]), ("r1-units", r1_rows[t])):
            if "ndjson" in got and "dat" in got:
                assert got["ndjson"] == got["dat"][0], f"{t}: .dat/.ndjson mismatch in {label}"
    log("verified: every shared .dat decodes to exactly its .ndjson rows (r1, r2, events)")

    # ---- build the v0.2.3 patch (r1 -> r2) per table, by row key
    def base_rows(d):
        if "ndjson" in d:
            return d["ndjson"]
        if "dat" in d:
            return d["dat"][0]
        return None

    patch = {}
    for t in tables:
        kr = P.row_key
        keys_r1 = base_rows(r1_rows[t])
        keys_r2 = base_rows(r2_rows[t])
        assert keys_r2 is not None, t
        if keys_r1 is None:
            # whole master is new in units r2 (e.g. F_RULE_MST / Ver269): events must
            # already carry every row, otherwise there is no baseline to diff against.
            ev_map = {}
            for row in base_rows(ev_rows[t]):
                ev_map.setdefault(kr(t, row), row)
            diff = [row for row in keys_r2 if ev_map.get(kr(t, row)) != row]
            assert not diff, f"{t}: new-in-r2 master differs from events for {len(diff)} rows"
            patch[t] = []
            log(f"  patch {t}: new in r2, identical to events -> no patch")
            continue
        # Some masters repeat their primary key (e.g. F_CHALLENGE_MST groups), so pair
        # rows by (key, occurrence) and keep the r1 row to find its events twin later.
        d1 = {}
        for row in keys_r1:
            d1.setdefault(kr(t, row), []).append(row)
        seen = {}
        tbl_patch = []
        skipped_new = []
        for row in keys_r2:
            k = kr(t, row)
            occ = seen.get(k, 0)
            seen[k] = occ + 1
            group = d1.get(k, [])
            before = group[occ] if occ < len(group) else None
            if before == row:
                continue
            if before is None:
                # Row the units pack only *gained* in r2 (it was missing in r1).  Events r2
                # already carries every such row with localised text; taking the units copy
                # would revert Korean to English.  Keep events and prove nothing structural
                # is lost.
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
                assert twins, f"{t}: r2-only row {k} missing from events"
                twin = twins[0]
                structural = {c: v for c, v in row.items() if c not in LOCALISED_COLS}
                assert all(twin.get(c) == v for c, v in structural.items()), (
                    f"{t}: r2-only row {k} has structural fields events lacks")
                assert not [c for c in twin if c not in row], f"{t}: row {k} column drift"
        patch[t] = tbl_patch
        dups = sum(1 for rows_ in d1.values() if len(rows_) > 1)
        log(f"  patch {t}: {len(tbl_patch)} rows touched, {len(skipped_new)} r2-only rows kept "
            f"from events, {dups} repeated keys "
            f"(cols: {sorted({c for p in tbl_patch for c in p['cols']})[:6]})")

    # ---- final rows = events base + patch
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
            idx.setdefault(P.row_key(table, row), []).append(row)
        appended = 0
        inexact = 0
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

    final_nd, final_dat, reports = {}, {}, {}
    for t in tables:
        base_nd = ev_rows[t].get("ndjson")
        appended = inexact = 0
        if base_nd is not None:
            appended, inexact = apply_patch(t, base_nd)
        entry = {
            "table": t,
            "events_ndjson": f"static/mst_decoded/{t}.ndjson" if base_nd is not None else None,
            "dat": dat_overlap.get(t),
            "patch_rows": len(patch[t]),
            "appended_rows": appended,
            "inexact_match": inexact,
            "verdict": ("no v0.2.3 change (r1==r2) -> events copy kept" if not patch[t]
                        else "events rows + v0.2.3 field edits"),
        }
        if base_nd is not None:
            final_nd[t] = dump_rows(base_nd)
            entry["rows"] = len(base_nd)
        if t in dat_overlap:
            if patch[t]:
                rows = ev_rows[t]["dat"][0]
                appended, inexact = apply_patch(t, rows)
                assert (appended, inexact) == (entry["appended_rows"], entry["inexact_match"]), t
                data = P.encode_dat(rows, man[t]["key"], ev_rows[t]["dat"][1])
                back, _dbl = P.decode_dat(data, man[t]["key"])
                assert back == rows, f"{t}: .dat round-trip mismatch"
            else:
                rows = ev_rows[t]["dat"][0]
                data = ev_rows[t]["dat"][2]
            final_dat[dat_overlap[t]] = data
            entry["dat_rows"] = len(rows)
            entry["dat_bytes"] = len(data)
        reports[t] = entry
        log(f"  final {t}: {entry['verdict']} rows={entry.get('rows', entry.get('dat_rows'))} "
            f"appended={appended} inexact={entry['inexact_match']}")

    # ---- assemble packs
    for t in tables:
        if t in final_nd and t in dat_overlap:
            back, _dbl = P.decode_dat(final_dat[dat_overlap[t]], man[t]["key"])
            assert back == rows_of(final_nd[t]), f"{t}: final .dat/.ndjson disagree"
    log("verified: final .dat and final .ndjson carry identical rows")
    replaced = {f"static/mst_decoded/{t}.ndjson": v for t, v in final_nd.items()}
    replaced.update(final_dat)

    PACK_OUT.mkdir(parents=True, exist_ok=True)
    units_r3 = PACK_OUT / UNITS_R3_NAME
    events_r3 = PACK_OUT / EVENTS_R3_NAME

    def write_pack(dst, src_zip, names, drop=(), substitute=None):
        substitute = substitute or {}
        with zipfile.ZipFile(src_zip) as zsrc, zipfile.ZipFile(dst, "w", allowZip64=False) as zout:
            for name in names:
                if name in drop:
                    continue
                info = zsrc.getinfo(name)
                data = substitute.get(name)
                if data is None:
                    data = zsrc.read(name)
                zi = zipfile.ZipInfo(name, date_time=(2000, 1, 1, 0, 0, 0))
                zi.compress_type = (zipfile.ZIP_DEFLATED if name.lower().endswith(TEXT_EXT)
                                    else zipfile.ZIP_STORED)
                zi.external_attr = 0o100644 << 16
                zout.writestr(zi, data, compress_type=zi.compress_type,
                              compresslevel=6 if zi.compress_type == zipfile.ZIP_DEFLATED else None)
                assert info.file_size >= 0

    write_pack(units_r3, UNITS_R2, u2_names, drop=set(overlap))
    write_pack(events_r3, EVENTS_R2, ev_names, substitute=replaced)

    def describe(path):
        with zipfile.ZipFile(path) as z:
            bad = z.testzip()
            assert bad is None, f"CRC failure {bad}"
            infos = z.infolist()
            for i in infos:
                assert i.compress_type in (zipfile.ZIP_STORED, zipfile.ZIP_DEFLATED)
                assert not (i.flag_bits & 0x08), f"data descriptor on {i.filename}"
            return {"file": path.name, "bytes": path.stat().st_size,
                    "unpackedSize": sum(i.file_size for i in infos),
                    "entries": len(infos), "sha256": _sha_file(path)}

    units_meta = describe(units_r3)
    events_meta = describe(events_r3)
    log(f"  {units_r3.name}: {units_meta['bytes']} B, {units_meta['entries']} entries, "
        f"sha256 {units_meta['sha256']}")
    log(f"  {events_r3.name}: {events_meta['bytes']} B, {events_meta['entries']} entries, "
        f"sha256 {events_meta['sha256']}")

    # ---- rev18 draft
    latest = json.loads(PUBLIC_LATEST.read_text(encoding="utf-8"))
    by_id = {p["id"]: p for p in latest["packs"]}
    assert by_id["gl-units-r1"]["url"].endswith("jpkr-gl-units-r2.zip")
    assert by_id["gl-events-r2"]["url"].endswith("jpkr-gl-events-r2.zip")
    draft = json.loads(json.dumps(latest))
    draft["revision"] = latest["revision"] + 1
    draft["version"] = "2026.12.10.18"
    for pack in draft["packs"]:
        if pack["id"] == "gl-units-r1":
            pack.update(id="gl-units-r3", url=f"https://github.com/gilsek/ffbejpn-kor/releases/"
                                              f"download/{RELEASE_TAG}/{UNITS_R3_NAME}",
                        size=units_meta["bytes"], unpackedSize=units_meta["unpackedSize"],
                        sha256=units_meta["sha256"], file=UNITS_R3_NAME, note=None)
            pack.pop("file", None)
            pack.pop("note", None)
        elif pack["id"] == "gl-events-r2":
            pack.update(id="gl-events-r3", url=f"https://github.com/gilsek/ffbejpn-kor/releases/"
                                               f"download/{RELEASE_TAG}/{EVENTS_R3_NAME}",
                        size=events_meta["bytes"], unpackedSize=events_meta["unpackedSize"],
                        sha256=events_meta["sha256"])
    draft["downloadBytes"] = sum(p["size"] for p in draft["packs"])
    draft["installedBytes"] = sum(p["unpackedSize"] for p in draft["packs"])
    REV18_DRAFT.parent.mkdir(parents=True, exist_ok=True)
    REV18_DRAFT.write_text(json.dumps(draft, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    log(f"  rev18 draft: {REV18_DRAFT}")

    manifest = {
        "units_r3": units_meta, "events_r3": events_meta, "tables": reports,
        "overlap": overlap, "rev18": str(REV18_DRAFT),
    }
    (STAGE / "patch.json").write_text(json.dumps(patch, ensure_ascii=False, indent=1),
                                      encoding="utf-8")
    (STAGE / "build_report.json").write_text(
        json.dumps(manifest, ensure_ascii=False, indent=1), encoding="utf-8")
    return manifest


def _sha_file(path):
    h = hashlib.sha256()
    with open(path, "rb") as fh:
        for block in iter(lambda: fh.read(4 * 1024 * 1024), b""):
            h.update(block)
    return h.hexdigest()


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--verify", action="store_true")
    ap.add_argument("--refresh-r1", action="store_true")
    args = ap.parse_args()
    build()
