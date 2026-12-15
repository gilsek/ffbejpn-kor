"""Build the v0.2.6 clean dataset (revision 21 preview): re-merged masters, 13 clean packs, migration delta.

Stages (all outputs stay under build/out/v026_dataset_reset/, nothing is uploaded or committed):
  1. verify the 17 rev20 packs against D:/Release/ffbejpn-kor/data/latest.json (read only)
  2. re-merge 30 masters (14 held against gl-fix-r1, 16 from v026-ko-r1) into .dat + .ndjson pairs
  3. virtual merge of rev20 + masters + GL7 LB movies - vortex_banner_*_bak, split into clean packs
  4. delta pack = every file whose normalized key is new or changed against rev20
  5. integrity checks 1-7 and latest_v026_clean_preview.json

Usage:
  python -I -X utf8 build/build_v026_clean_dataset.py [--stage masters|all] [--tag TAG]
"""
from __future__ import annotations

import argparse
import collections
import copy
import hashlib
import json
import re
import shutil
import sys
import time
import zipfile
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "build"))
import make_gl_fix_pack as M  # noqa: E402
import port_gl_events as E  # noqa: E402
import port_gl_units as P  # noqa: E402

PUBLIC_LATEST = Path(r"D:\Release\ffbejpn-kor\data\latest.json")
OUT = ROOT / "build/out/v026_dataset_reset"
PACKS_DIR = OUT / "packs"
WORK = OUT / "work"
MASTERS_DIR = WORK / "masters"
TOKENS = ROOT / "build/out/v024_glfix/tokens.json"
HOLD_DIR = ROOT / "build/out/v026_incremental/mst_hold_glfix_r1_remerge_needed"
GL7_FLAT = ROOT / "build/out/v020_gl_port/flat"
GLOSSARY = ROOT / "translations/canonical_glossary.json"
DOWNLOADED = OUT / "downloaded_packs"

SOURCE_PATHS = {
    **{f"data-{i:03d}": ROOT / f"build/out/release/v0.1.0/jpkr-data-{i:03d}.zip" for i in range(1, 12)},
    "gl-units-r1": DOWNLOADED / "jpkr-gl-units-r2.zip",
    "ui-ko-r2": DOWNLOADED / "jpkr-ui-ko-r2.zip",
    "gl-events-r2": ROOT / "build/out/v021_hotfix_packs/jpkr-gl-events-r2.zip",
    "gl-fix-r1": ROOT / "build/out/release_apk/v0.2.3-hotfix1/data/jpkr-gl-fix-r1.zip",
    "gl-fix-r2": ROOT / "build/out/release_apk/v0.2.4/data/jpkr-gl-fix-r2.zip",
    "v026-ko-r1": ROOT / "build/out/v026_incremental/pack/jpkr-v026-ko-r1.zip",
}
KO_R1_ID = "v026-ko-r1"
GL7_MOVIES = (
    "Ver2_LBMovie401020807_common.cpk",
    "Ver1_LBMovie401021007_common.cpk",
    "Ver1_LBMovie401021107_common.cpk",
    "Ver1_LBMovie401021207_common.cpk",
    "Ver1_LBMovie401021407_common.cpk",
)
GL7_FLAT_OVERRIDES = (
    "unit32.cpk",
    "item_gl.cpk",
    "visioncard_gl.cpk",
)
GL7_MOVIE_FIRST_ID = 101041
BAK_DIRS = tuple(
    f"static/client/files/ko/vortex_banner_{n}_bak/"
    for n in ("640", "v2", "v3", "v4", "excluded")
)
BAK_EXPECTED = 1288

HOLD_TABLES = (
    "F_ITEM_EXPLAIN_MST", "F_CHALLENGE_MST", "F_EQUIP_ITEM_MST", "F_ICON_MST",
    "F_VISION_CARD_ABILITY_ACT_COND_MST", "F_RULE_MST", "F_ABILITY_EXPLAIN_MST",
    "F_FIELD_EFFECT_MST", "F_NV_EX_CLASS_UP_MST", "F_ABILITY_MST", "F_RESOURCE_MST",
    "F_EQUIP_ITEM_EXPLAIN_MST", "F_MATERIA_MST", "F_ITEM_MST",
)
KEY_COLS = {
    "F_VISION_CARD_ABILITY_ACT_COND_MST": ["5giCMUd2", "9qQg2zjH"],
    "F_NV_EX_CLASS_UP_MST": ["JPW8Vs40", "f8vk4JrD"],
    "F_CHALLENGE_MST": ["V36ygRYs"],
}
TEXT_COLS = set(M.LOCALISED_COLS) | {"cnLF6Cz1", "ShTbN3q9"}
ABILITY_ID_COL = "Ga5V42LZ"
EXC_ABILITIES = ("917375", "918589", "918748", "918749", "918750", "918751", "918752")
ABILITY_EXC_COLS = {"Ha9G5sCS", "t5Q4wZ7v"}
KEEP_BASE_NONTEXT = {
    ("F_NV_EX_CLASS_UP_MST", "dX6cor8j"),
    ("F_ITEM_MST", "9J6uRe8f"),
    ("F_CHALLENGE_MST", "Pzn5h0Ga"),
    ("F_RESOURCE_MST", "pJ56sAEo"),
}
VC_OLD_TO_NEW = {"401011601": "401020801", "401011701": "401020901"}
LOCKED_REPLACE = (("아크스타", "엑스타"), ("복수의 불꽃", "복수의 불길"), ("타이의 대모험", "다이의 대모험"))
RECIPE_KEY = ("400120001", "1", "0")
R99 = re.compile(r"(?<!\d)99\d{5}(?!\d)")
VC_RE = re.compile(r"(?<!\d)(?:" + "|".join(VC_OLD_TO_NEW) + r")(?!\d)")
MIN_ROWS = {"F_UNIT_MST": 3953, "F_AREA_MST": 1514, "F_DUNGEON_MST": 3817, "F_MISSION_MST": 19277}
TEXT_EXT = M.TEXT_EXT
PACK_LIMIT = 1400 * 1048576
ZIP_LIMIT = 2147483648
CHUNK = 1 << 22


def log(msg):
    print(msg, flush=True)


def fail(msg):
    raise SystemExit("FAIL: " + msg)


def check(cond, msg):
    if not cond:
        fail(msg)


def sha_file(path):
    h = hashlib.sha256()
    with open(path, "rb") as fh:
        while True:
            block = fh.read(CHUNK)
            if not block:
                return h.hexdigest()
            h.update(block)


def norm_key(name):
    if name.startswith("res/mst/") or name.startswith("res/flat/"):
        return "FILES/" + name.rsplit("/", 1)[1]
    if name == "metadata/registry.json":
        return "DATA/registry.json"
    if name.startswith("static/"):
        return "DATA/" + name
    if name.startswith("ui_ko/") or name.startswith("ffbe/mst_ko/") or name.startswith("ffbe/flat_ko/"):
        return name
    fail(f"unsupported entry path {name}")


def dump_rows(rows):
    return ("\n".join(json.dumps(r, ensure_ascii=False, separators=(",", ":")) for r in rows)
            + "\n").encode("utf-8")


def rows_of(buf):
    return [json.loads(line) for line in buf.decode("utf-8").splitlines() if line.strip()]


def load_json(path):
    return json.loads(Path(path).read_text(encoding="utf-8"))


def save_json(path, obj, indent=1):
    Path(path).parent.mkdir(parents=True, exist_ok=True)
    Path(path).write_text(json.dumps(obj, ensure_ascii=False, indent=indent) + "\n",
                          encoding="utf-8", newline="\n")


def stream_hash(zf, info):
    h = hashlib.sha256()
    with zf.open(info) as fh:
        while True:
            block = fh.read(CHUNK)
            if not block:
                return h.hexdigest()
            h.update(block)


def index_zip(path):
    out = {}
    with zipfile.ZipFile(path) as zf:
        for info in zf.infolist():
            if info.is_dir():
                continue
            out[info.filename] = [info.file_size, stream_hash(zf, info)]
    return out


def cached(cache, key, fn):
    stat = Path(key[1]).stat()
    tag = f"{stat.st_size}:{stat.st_mtime_ns}"
    hit = cache.get(key[0])
    if hit and hit["tag"] == tag:
        return hit["value"]
    value = fn(key[1])
    cache[key[0]] = {"tag": tag, "value": value}
    return value


def verify_sources(latest):
    cache_path = WORK / "source_cache.json"
    cache = load_json(cache_path) if cache_path.is_file() else {"zip_sha": {}, "index": {}}
    packs = latest["packs"]
    check([p["id"] for p in packs] == list(SOURCE_PATHS), "latest.json pack order differs from SOURCE_PATHS")
    for p in packs:
        check(SOURCE_PATHS[p["id"]].is_file(), f"missing source pack {SOURCE_PATHS[p['id']]}")
        check(SOURCE_PATHS[p["id"]].stat().st_size == p["size"], f"{p['id']} size != latest.json")

    def one(p):
        path = str(SOURCE_PATHS[p["id"]])
        zsha = cached(cache["zip_sha"], (p["id"], path), sha_file)
        check(zsha == p["sha256"], f"{p['id']} sha256 != latest.json")
        idx = cached(cache["index"], (p["id"], path), index_zip)
        unpacked = sum(v[0] for v in idx.values())
        check(unpacked == p["unpackedSize"], f"{p['id']} unpackedSize {unpacked} != {p['unpackedSize']}")
        return p["id"], idx

    with ThreadPoolExecutor(6) as ex:
        index = dict(ex.map(one, packs))
    save_json(cache_path, cache, indent=None)
    log(f"[1] 17 rev20 packs match latest.json size/sha256/unpackedSize "
        f"({sum(len(v) for v in index.values())} entries)")
    return index


def state_of(index, ids):
    state = {}
    for pid in ids:
        for name, (size, sha) in index[pid].items():
            state[norm_key(name)] = (pid, name, size, sha)
    return state


def make_has_locked():
    pats = [a for a, _ in LOCKED_REPLACE]
    return lambda s: isinstance(s, str) and any(p in s for p in pats)


def apply_locked(value, counter, table):
    if not isinstance(value, str):
        return value
    for old, new in LOCKED_REPLACE:
        if old in value:
            counter[(table, old)] += value.count(old)
            value = value.replace(old, new)
    return value


def row_key(table, row):
    cols = KEY_COLS.get(table) or [P.PORT_TABLES[table]]
    return tuple(str(row[c]) for c in cols)


def derive_hold_to_fixed(hold_ab, glfix_ab):
    id_re = re.compile(r"99\d{5}")
    loc = M.LOCALISED_COLS

    def sig(r):
        return tuple((c, R99.sub("#", str(v))) for c, v in r.items() if c != ABILITY_ID_COL and c not in loc)

    hrows = sorted((r for r in hold_ab if id_re.fullmatch(r[ABILITY_ID_COL])), key=lambda r: int(r[ABILITY_ID_COL]))
    grows = sorted((r for r in glfix_ab if id_re.fullmatch(r[ABILITY_ID_COL]) and int(r[ABILITY_ID_COL]) < 9901000),
                   key=lambda r: int(r[ABILITY_ID_COL]))
    check(len(hrows) == 296 and len(grows) == 281, f"99xxxxx ability counts {len(hrows)}/{len(grows)}")
    sh, sg = [sig(r) for r in hrows], [sig(r) for r in grows]
    n, m = len(hrows), len(grows)
    dp = [[0] * (m + 1) for _ in range(n + 1)]
    for i in range(n - 1, -1, -1):
        for j in range(m - 1, -1, -1):
            dp[i][j] = dp[i + 1][j + 1] + 1 if sh[i] == sg[j] else max(dp[i + 1][j], dp[i][j + 1])
    check(dp[0][0] == 281, f"monotone ability match {dp[0][0]} != 281")
    i = j = 0
    mapping = {}
    while i < n and j < m:
        if sh[i] == sg[j]:
            mapping[hrows[i][ABILITY_ID_COL]] = grows[j][ABILITY_ID_COL]
            i += 1
            j += 1
        elif dp[i + 1][j] >= dp[i][j + 1]:
            i += 1
        else:
            j += 1
    new_ids = [r[ABILITY_ID_COL] for r in hrows if r[ABILITY_ID_COL] not in mapping]
    check(len(new_ids) == 15, f"new GL7 abilities {len(new_ids)} != 15")
    taken = {r[ABILITY_ID_COL] for r in glfix_ab}
    for k, hid in enumerate(new_ids):
        fixed = str(9900282 + k)
        check(fixed not in taken, f"{fixed} already used by gl-fix-r1")
        mapping[hid] = fixed
    check(len(mapping) == 296 and len(set(mapping.values())) == 296, "hold_to_fixed is not one-to-one")

    def sub(v):
        return R99.sub(lambda mt: mapping.get(mt.group(0), mt.group(0)), v) if isinstance(v, str) else v

    gmap = {r[ABILITY_ID_COL]: r for r in glfix_ab}
    for r in hrows:
        fixed = mapping[r[ABILITY_ID_COL]]
        if fixed in gmap and int(fixed) < 9900282:
            a = {c: sub(v) for c, v in r.items() if c != ABILITY_ID_COL and c not in loc}
            b = {c: v for c, v in gmap[fixed].items() if c != ABILITY_ID_COL and c not in loc}
            check(a == b, f"ability {r[ABILITY_ID_COL]}->{fixed} non-text columns differ")
    return mapping, new_ids


def make_text_choice():
    has_locked = make_has_locked()

    def choose(base, hold):
        if has_locked(base) and not has_locked(hold):
            return hold, True
        return base, False

    return choose


def merge_hold_table(table, base_rows, hold_rows, sub_hold, report):
    choose = make_text_choice()
    base = [{c: (VC_RE.sub(lambda m: VC_OLD_TO_NEW[m.group(0)], v) if isinstance(v, str) else v)
             for c, v in r.items()} for r in base_rows]
    vc_changed = sum(1 for a, b in zip(base_rows, base) if a != b)
    hold = [{c: sub_hold(v) for c, v in r.items()} for r in hold_rows]
    bidx = {}
    for r in base:
        k = row_key(table, r)
        check(k not in bidx, f"{table}: duplicate base key {k}")
        bidx[k] = r
    seen = set()
    added = []
    stat = collections.Counter()
    stat["vc_old_id_rows_rewritten"] = vc_changed
    kept_nontext = collections.Counter()
    for h in hold:
        k = row_key(table, h)
        check(k not in seen, f"{table}: duplicate hold key {k}")
        seen.add(k)
        b = bidx.get(k)
        if b is None:
            added.append(h)
            continue
        check(list(b) == list(h), f"{table}: column order differs for {k}")
        stat["common"] += 1
        exc = table == "F_ABILITY_MST" and k[0] in EXC_ABILITIES
        for c in h:
            if b[c] == h[c]:
                continue
            if c in TEXT_COLS:
                pick, took = choose(b[c], h[c])
                if took:
                    b[c] = pick
                    stat["text_cell_from_hold"] += 1
                else:
                    stat["text_cell_kept_glfix"] += 1
            elif exc and c in ABILITY_EXC_COLS:
                b[c] = h[c]
                stat["exception_ability_cell_from_hold"] += 1
            elif (table, c) in KEEP_BASE_NONTEXT:
                kept_nontext[(c, k)] += 1
            else:
                fail(f"{table}: unexpected non-text difference {c} for {k}: {b[c]!r} vs {h[c]!r}")
    stat["only_glfix"] = sum(1 for k in bidx if k not in seen)
    stat["only_hold"] = len(added)
    report["kept_base_nontext"] = {f"{c}:{'/'.join(k)}": n for (c, k), n in sorted(kept_nontext.items())}
    return base, added, stat


def finish_nv_ex(base, added, report):
    merged = base + added
    out, st = E.normalize_nv_ex_class_up_rewards(merged)
    check(out[:len(base)] == base, "F_NV_EX_CLASS_UP_MST: normalization changed gl-fix-r1 rows")
    report["normalize_nv_ex"] = st
    check(not any("1209001443" in str(r.get("dX6cor8j")) for r in out[len(base):]),
          "dead item 1209001443 still present in new NV EX rows")
    return out


def finish_resource(base, hold_rows, report):
    by_file = {r["pJ56sAEo"]: r for r in hold_rows}
    ids = {r["9ZCEWn0z"] for r in base}
    new_rows = []
    for k, fname in enumerate(GL7_MOVIES):
        check(fname in by_file, f"F_RESOURCE_MST hold has no row for {fname}")
        rid = str(GL7_MOVIE_FIRST_ID + k)
        check(rid not in ids, f"F_RESOURCE_MST id {rid} already used")
        row = dict(by_file[fname])
        row["9ZCEWn0z"] = rid
        new_rows.append(row)
    kept = {r["9ZCEWn0z"]: r["pJ56sAEo"] for r in base if "101037" <= r["9ZCEWn0z"] <= "101040"}
    check(len(kept) == 4, "gl-fix-r1 lost 101037-101040")
    report["resource_new_ids"] = {r["9ZCEWn0z"]: r["pJ56sAEo"] for r in new_rows}
    return base + new_rows


def build_masters(index):
    log("[2] re-merging 30 masters")
    tokens = load_json(TOKENS)
    tok2t = {v["token"]: k for k, v in tokens.items()}

    def tab(fn):
        return tok2t[re.match(r"Ver\d+_(.+)\.dat$", fn).group(1)]

    hold = {}
    for p in sorted(HOLD_DIR.glob("*.dat")):
        t = tab(p.name)
        rows, dbl = P.decode_dat(p.read_bytes(), tokens[t]["key"])
        hold[t] = (rows, dbl, p.name)
    check(sorted(hold) == sorted(HOLD_TABLES), "held table set differs from the 14 expected")
    glfix, units_nd, v026 = {}, {}, {}
    with zipfile.ZipFile(SOURCE_PATHS["gl-fix-r1"]) as z:
        for info in z.infolist():
            if info.filename.endswith(".dat"):
                fn = info.filename.rsplit("/", 1)[1]
                t = tab(fn)
                rows, dbl = P.decode_dat(z.read(info), tokens[t]["key"])
                nd = rows_of(z.read(f"static/mst_decoded/{t}.ndjson"))
                check(nd == rows, f"gl-fix-r1 {t}: .dat != .ndjson")
                glfix[t] = (rows, dbl, info.filename)
    check(sorted(glfix) == sorted(HOLD_TABLES), "gl-fix-r1 does not carry the 14 held tables")
    with zipfile.ZipFile(SOURCE_PATHS[KO_R1_ID]) as z:
        for info in z.infolist():
            if info.filename.startswith("res/mst/"):
                fn = info.filename.rsplit("/", 1)[1]
                t = tab(fn)
                rows, dbl = P.decode_dat(z.read(info), tokens[t]["key"])
                v026[t] = (rows, dbl, info.filename)
    check(len(v026) == 16, f"v026-ko-r1 carries {len(v026)} tables, expected 16")
    with zipfile.ZipFile(SOURCE_PATHS["gl-units-r1"]) as z:
        for t in v026:
            units_nd[t] = rows_of(z.read(f"static/mst_decoded/{t}.ndjson"))
    for t in HOLD_TABLES:
        check(hold[t][2] == glfix[t][2].rsplit("/", 1)[1], f"{t}: held Ver file name differs from gl-fix-r1")

    mapping, new_ids = derive_hold_to_fixed(hold["F_ABILITY_MST"][0], glfix["F_ABILITY_MST"][0])
    sub_count = collections.Counter()

    def sub(v, tag=None):
        if not isinstance(v, str):
            return v

        def rep(m):
            new = mapping.get(m.group(0), m.group(0))
            if new != m.group(0):
                sub_count[tag] += 1
            return new

        return R99.sub(rep, v)

    results = {}
    report = {"hold_to_fixed": {k: v for k, v in mapping.items() if k != v},
              "new_gl7_abilities": {k: mapping[k] for k in new_ids}, "tables": {}}
    for t in HOLD_TABLES:
        trep = {}
        base, added, stat = merge_hold_table(
            t, glfix[t][0], hold[t][0], lambda v, t=t: sub(v, t), trep)
        if t == "F_NV_EX_CLASS_UP_MST":
            rows = finish_nv_ex(base, added, trep)
        elif t == "F_RESOURCE_MST":
            rows = finish_resource(base, hold[t][0], trep)
            stat["only_hold_dropped_for_gl7_movies"] = len(added)
        else:
            rows = base + added
        trep["stat"] = dict(stat)
        report["tables"][t] = trep
        results[t] = (rows, glfix[t][1], glfix[t][2])
    only_hold = {t: report["tables"][t]["stat"]["only_hold"] for t in HOLD_TABLES}
    log(f"    only_hold rows {sum(only_hold.values())}: {only_hold}")
    check(sum(only_hold.values()) == 862,
          "only_hold rows over the 14 tables != 862 (864 minus the 2 VC ACT_COND rows that become common after the id rewrite)")

    unit_text = {}
    for t, (vrows, dbl, name) in v026.items():
        rows = [{c: sub(v, t) for c, v in r.items()} for r in vrows]
        if t == "F_SUBLIMATION_RECIPE_MST":
            ur = {tuple(str(r[c]) for c in P.TABLE_KEYS[t]): r for r in units_nd[t]}
            for r in rows:
                if tuple(r[c] for c in P.TABLE_KEYS[t]) == RECIPE_KEY:
                    r["oV3yjI6u"] = ur[RECIPE_KEY]["oV3yjI6u"]
                    unit_text["F_SUBLIMATION_RECIPE_MST/400120001/oV3yjI6u"] = r["oV3yjI6u"]
                    check(r["hxu12ZFS"] == "9900197", f"recipe 400120001 hxu12ZFS={r['hxu12ZFS']}")
                    check(r["oV3yjI6u"] == "【공격】공격 횟수:1회 추가", "recipe 400120001 text not preserved")
        results[t] = (rows, dbl, name)

    locked = collections.Counter()
    for t, (rows, dbl, name) in results.items():
        results[t] = ([{c: apply_locked(v, locked, t) for c, v in r.items()} for r in rows], dbl, name)
    report["locked_term_replacements"] = {f"{t}:{old}": n for (t, old), n in sorted(locked.items())}
    report["hold_to_fixed_substitutions"] = {str(k): n for k, n in sorted(sub_count.items(), key=lambda x: str(x[0]))}
    report["v026_text_preserved"] = unit_text

    out = {}
    summary = {}
    for t, (rows, dbl, name) in results.items():
        key = tokens[t]["key"]
        dat = P.encode_dat(rows, key, dbl)
        back, back_dbl = P.decode_dat(dat, key)
        check(back == rows and back_dbl == dbl, f"{t}: .dat round-trip mismatch")
        nd = dump_rows(rows)
        check(rows_of(nd) == rows, f"{t}: .ndjson round-trip mismatch")
        out[f"res/mst/{name.rsplit('/', 1)[1]}"] = dat
        out[f"static/mst_decoded/{t}.ndjson"] = nd
        summary[t] = {"rows": len(rows), "dat": f"res/mst/{name.rsplit('/', 1)[1]}", "dat_bytes": len(dat),
                      "ndjson_bytes": len(nd), "double_pad": dbl, "source": "gl-fix-r1+hold" if t in HOLD_TABLES else KO_R1_ID}
    check(len(out) == 60, "expected 60 master files")
    report["summary"] = summary
    MASTERS_DIR.mkdir(parents=True, exist_ok=True)
    for arc, data in out.items():
        dest = MASTERS_DIR / arc
        dest.parent.mkdir(parents=True, exist_ok=True)
        dest.write_bytes(data)
    save_json(OUT / "v026_clean_masters_report.json", report)
    log(f"    30 tables -> 30 .dat + 30 .ndjson, hold_to_fixed {len(mapping)} ids "
        f"({len(report['hold_to_fixed'])} renumbered), report v026_clean_masters_report.json")
    return out, report


def entry_sha(entry):
    if "sha" not in entry:
        entry["sha"] = sha_file(entry["file"])
    return entry["sha"]


def build_tree(index, masters, extra_flat_dir=None, extra_season_art_dir=None):
    entries = {}
    for pid in SOURCE_PATHS:
        for name, (size, sha) in index[pid].items():
            entries[norm_key(name)] = {"arc": name, "pack": pid, "size": size, "sha": sha}
    rev20 = {k: (e["pack"], e["arc"], e["size"], e["sha"]) for k, e in entries.items()}
    removed = [k for k, e in entries.items() if e["arc"].startswith(BAK_DIRS)]
    check(len(removed) == BAK_EXPECTED, f"vortex_banner *_bak files {len(removed)} != {BAK_EXPECTED}")
    for k in removed:
        del entries[k]
    for arc, data in masters.items():
        k = norm_key(arc)
        check(k in entries and entries[k]["arc"] == arc, f"{arc}: not a rev20 path")
        entries[k] = {"arc": arc, "pack": "new-master", "file": MASTERS_DIR / arc, "size": len(data),
                      "sha": hashlib.sha256(data).hexdigest()}
    for fname in GL7_MOVIES:
        path = GL7_FLAT / fname
        check(path.is_file(), f"missing GL7 LB movie {path}")
        k = norm_key(f"res/flat/{fname}")
        check(k not in entries, f"{fname} already in rev20")
        entries[k] = {"arc": f"res/flat/{fname}", "pack": "new-gl7", "file": path, "size": path.stat().st_size}
    for fname in GL7_FLAT_OVERRIDES:
        path = GL7_FLAT / fname
        check(path.is_file(), f"missing GL7 flat override {path}")
        arc = f"res/flat/{fname}"
        k = norm_key(arc)
        check(k in entries, f"{fname} not in rev20")
        entries[k] = {"arc": arc, "pack": "new-gl7", "file": path, "size": path.stat().st_size}
    extra_added = 0
    if extra_flat_dir:
        pdir = Path(extra_flat_dir)
        check(pdir.is_dir(), f"missing --extra-flat-dir {pdir}")
        for path in sorted(p for p in pdir.iterdir() if p.is_file()):
            arc = f"res/flat/{path.name}"
            k = norm_key(arc)
            if k not in entries:
                extra_added += 1
            entries[k] = {"arc": arc, "pack": "extra-flat", "file": path, "size": path.stat().st_size}
    if extra_season_art_dir:
        pdir = Path(extra_season_art_dir)
        check(pdir.is_dir(), f"missing --extra-season-art-dir {pdir}")
        for path in sorted(p for p in pdir.iterdir() if p.is_file()):
            arc = f"static/client/files/ko/season_art/{path.name}"
            k = norm_key(arc)
            if k not in entries:
                extra_added += 1
            entries[k] = {"arc": arc, "pack": "extra-season-art", "file": path, "size": path.stat().st_size}
    return entries, rev20, set(removed), extra_added


def group_of(e):
    arc = e["arc"]
    if arc.startswith(("res/mst/", "static/mst_decoded/", "ffbe/mst_ko/")) or arc == "metadata/registry.json":
        return "master"
    if arc.startswith(("ui_ko/", "static/client/", "ffbe/flat_ko/")):
        return "ui"
    if arc.startswith("res/flat/") and not e["pack"].startswith("data-"):
        return "flat"
    return "base"


def entry_cost(e):
    return e["size"] + 100 + 2 * len(e["arc"])


def split_chunks(items, limit):
    chunks, cur, used = [], [], 0
    for e in items:
        cost = entry_cost(e)
        check(cost < limit, f"{e['arc']} alone exceeds the pack limit")
        if cur and used + cost > limit:
            chunks.append(cur)
            cur, used = [], 0
        cur.append(e)
        used += cost
    if cur:
        chunks.append(cur)
    return chunks


def plan_packs(entries):
    groups = collections.defaultdict(list)
    for e in entries.values():
        groups[group_of(e)].append(e)
    for g in groups.values():
        g.sort(key=lambda e: e["arc"])
    limit = PACK_LIMIT - 4 * 1048576
    plan = []
    for gid, name, grp in (("master", "ko-master-r1", groups["master"]), ("ui", "ko-ui-r1", groups["ui"])):
        check(sum(entry_cost(e) for e in grp) < limit, f"{name} exceeds the pack limit")
        plan.append((name, grp))
    flat = split_chunks(groups["flat"], limit)
    if len(flat) == 1:
        plan.append(("ko-flat-r1", flat[0]))
    else:
        for i, chunk in enumerate(flat):
            plan.append((f"ko-flat-r1-{chr(97 + i)}", chunk))
    for i, chunk in enumerate(split_chunks(groups["base"], limit), 1):
        plan.append((f"base-{i:03d}", chunk))
    return plan


def pack_file_name(pid):
    return f"jpkr-{pid}.zip"


def write_zip(path, items, zips):
    path.parent.mkdir(parents=True, exist_ok=True)
    shas = {}
    with zipfile.ZipFile(path, "w", allowZip64=False) as zout:
        for e in items:
            arc = e["arc"]
            zi = zipfile.ZipInfo(arc, date_time=(2000, 1, 1, 0, 0, 0))
            deflate = arc.lower().endswith(TEXT_EXT)
            zi.compress_type = zipfile.ZIP_DEFLATED if deflate else zipfile.ZIP_STORED
            zi._compresslevel = 6 if deflate else None
            zi.external_attr = 0o100644 << 16
            zi.file_size = e["size"]
            h = hashlib.sha256()
            if "file" in e:
                src = open(e["file"], "rb")
            else:
                zf = zips.get(e["pack"]) or zips.setdefault(e["pack"], zipfile.ZipFile(SOURCE_PATHS[e["pack"]]))
                src = zf.open(arc)
            written = 0
            with src, zout.open(zi, "w") as dst:
                while True:
                    block = src.read(CHUNK)
                    if not block:
                        break
                    h.update(block)
                    dst.write(block)
                    written += len(block)
            check(written == e["size"], f"{arc}: wrote {written} != {e['size']}")
            shas[arc] = h.hexdigest()
            if "sha" in e:
                check(shas[arc] == e["sha"], f"{arc}: sha256 differs from the planned value")
    with zipfile.ZipFile(path) as z:
        infos = z.infolist()
        check(z.namelist() == [e["arc"] for e in items], f"{path.name}: entry order mismatch")
        unpacked = sum(i.file_size for i in infos)
    return {"file": path.name, "size": path.stat().st_size, "unpackedSize": unpacked, "entries": len(infos),
            "sha256": sha_file(path)}, shas


def write_all(plan, delta_items, entries, zips):
    metas = {}
    for pid, items in plan:
        t0 = time.time()
        for e in items:
            entry_sha(e)
        meta, _ = write_zip(PACKS_DIR / pack_file_name(pid), items, zips)
        meta["id"] = pid
        metas[pid] = meta
        log(f"    {pid}: {meta['size'] / 1048576:.1f} MiB, {meta['entries']} entries, {time.time() - t0:.0f}s")
        check(meta["size"] <= PACK_LIMIT, f"{pid} is larger than 1400 MiB")
    for e in delta_items:
        entry_sha(e)
    meta, _ = write_zip(PACKS_DIR / pack_file_name(DELTA_ID), delta_items, zips)
    meta["id"] = DELTA_ID
    metas[DELTA_ID] = meta
    log(f"    {DELTA_ID}: {meta['size'] / 1048576:.1f} MiB, {meta['entries']} entries")
    return metas


def read_zip_state(path):
    state = {}
    names = []
    with zipfile.ZipFile(path) as z:
        for info in z.infolist():
            names.append(info.filename)
            state[info.filename] = stream_hash(z, info)
    return state, names


def apply_state(base, pack_state):
    out = dict(base)
    out.update(pack_state)
    return out


def verify_all(plan, metas, latest, index, rev20, removed, masters, tag):
    log("[5] verification")
    ids = [pid for pid, _ in plan]
    clean_files = {pid: PACKS_DIR / pack_file_name(pid) for pid in ids}
    delta_file = PACKS_DIR / pack_file_name(DELTA_ID)
    results = {}

    def one(pid):
        path = clean_files.get(pid) or delta_file
        return pid, read_zip_state(path)

    with ThreadPoolExecutor(6) as ex:
        states = dict(ex.map(one, ids + [DELTA_ID]))

    clean = {}
    owner = collections.defaultdict(list)
    for pid in ids:
        st, names = states[pid]
        keys = [norm_key(n) for n in names]
        check(len(set(keys)) == len(keys), f"{pid}: normalized key collision inside the pack")
        for n, k in zip(names, keys):
            owner[k].append(pid)
            clean[k] = st[n]
    overlaps = {k: v for k, v in owner.items() if len(v) > 1}
    check(not overlaps, f"[3] overlapping normalized keys: {len(overlaps)}")
    results["overlaps"] = 0
    log(f"    [3] overlaps between clean packs: 0 ({len(clean)} files)")

    delta = {norm_key(n): sha for n, sha in states[DELTA_ID][0].items()}
    rev20_sha = {k: v[3] for k, v in rev20.items()}
    idx19 = state_of(index, [p["id"] for p in latest["packs"] if p["id"] != KO_R1_ID])
    rev19_sha = {k: v[3] for k, v in idx19.items()}
    ko_sha = {norm_key(n): v[1] for n, v in index[KO_R1_ID].items()}
    check(apply_state(rev19_sha, ko_sha) == rev20_sha, "rev19 + v026-ko-r1 != rev20")

    def compare(label, start):
        result = apply_state(start, delta)
        missing = [k for k in clean if k not in result]
        mismatch = [k for k in clean if k in result and result[k] != clean[k]]
        extra = sorted(k for k in result if k not in clean)
        check(not missing and not mismatch, f"{label}: missing {len(missing)} mismatch {len(mismatch)}")
        check(set(extra) == removed, f"{label}: extra files {len(extra)} != the {len(removed)} removed _bak files")
        return {"clean_files": len(clean), "missing": 0, "mismatch": 0, "extra_bak_only": len(extra)}

    results["v1"] = compare("[1] rev20+delta", rev20_sha)
    log(f"    [1] rev20 (17 packs) + delta == clean: {results['v1']}")
    results["v2"] = compare("[2] rev19+ko-r1+delta", apply_state(rev19_sha, ko_sha))
    log(f"    [2] rev19 (16 packs) + v026-ko-r1 + delta == clean: {results['v2']}")
    changed = {k for k in clean if k not in rev20_sha or rev20_sha[k] != clean[k]}
    check(changed == set(delta), f"delta carries {len(delta)} files but {len(changed)} differ from rev20")
    results["delta_files"] = len(delta)

    results["v4"] = verify_content(clean_files, states, masters)
    results["v6"] = verify_zips(list(clean_files.values()) + [delta_file])
    return results, clean, delta


def verify_content(clean_files, states, masters):
    master_zip = zipfile.ZipFile(clean_files["ko-master-r1"])
    names = set(master_zip.namelist())
    tokens = load_json(TOKENS)
    nd = {}
    for n in names:
        if n.startswith("static/mst_decoded/") and n.endswith(".ndjson"):
            nd[n.rsplit("/", 1)[1][:-7]] = None

    def rows(t):
        if nd.get(t) is None:
            nd[t] = rows_of(master_zip.read(f"static/mst_decoded/{t}.ndjson"))
        return nd[t]

    out = {}
    for arc, data in masters.items():
        check(master_zip.read(arc) == data, f"{arc}: pack bytes differ from generated master")
    for t in sorted({Path(a).stem for a in masters if a.endswith(".ndjson")}):
        dat_name = next(a for a in masters if a.startswith("res/mst/") and
                        tokens[t]["token"] in a)
        dec, _ = P.decode_dat(master_zip.read(dat_name), tokens[t]["key"])
        check(dec == rows(t), f"{t}: pack .dat != pack .ndjson")
    out["pairs_dat_ndjson"] = 30
    ids = {r[ABILITY_ID_COL] for r in rows("F_ABILITY_MST")}
    check({r[ABILITY_ID_COL] for r in rows("F_ABILITY_EXPLAIN_MST")} == ids, "ability / explain id sets differ")
    rg = re.compile(r"(?<!\d)990[01]\d{3}(?!\d)")
    scan = sorted({Path(a).stem for a in masters if a.endswith(".ndjson")} | set(P.ABILITY_REF_TABLES))
    refs = broken = 0
    for t in scan:
        for r in rows(t):
            for v in r.values():
                if isinstance(v, str):
                    for m in rg.findall(v):
                        refs += 1
                        if m not in ids:
                            broken += 1
    check(broken == 0, f"[4] {broken} broken 99xxxxx ability refs")
    out["ability_refs"] = {"tables": len(scan), "refs": refs, "broken": 0}
    vc = rows("F_VISION_CARD_MST")
    check(len(vc) == 360, f"F_VISION_CARD_MST rows {len(vc)} != 360")
    old, new = set(VC_OLD_TO_NEW), set(VC_OLD_TO_NEW.values())
    for t in ("F_VISION_CARD_MST", "F_VISION_CARD_EXPLAIN_MST", "F_VISION_CARD_ABILITY_ACT_COND_MST",
              "F_VISION_CARD_LV_ACQUIRE_MST"):
        vids = {r["5giCMUd2"] for r in rows(t)}
        check(new <= vids and not (old & vids), f"{t}: vision card ids not unified")
    stale = 0
    for t in sorted(nd):
        for r in rows(t):
            for v in r.values():
                if isinstance(v, str) and VC_RE.search(v):
                    stale += 1
    check(stale == 0, f"{stale} cells still reference 401011601/401011701")
    out["vision_card"] = {"rows": 360, "old_id_cells_all_tables": 0}
    counts = {t: len(rows(t)) for t in MIN_ROWS}
    for t, floor in MIN_ROWS.items():
        check(counts[t] >= floor, f"{t} rows {counts[t]} < {floor}")
    out["row_counts"] = counts
    flat_names = set()
    for pid, path in clean_files.items():
        if pid.startswith("ko-flat"):
            with zipfile.ZipFile(path) as z:
                flat_names |= set(z.namelist())
    check("res/flat/Ver2_LBMovie401020807_common.cpk" in flat_names, "Ver2_LBMovie401020807 missing from ko-flat")
    out["gl7_movies_in_ko_flat"] = [m for m in GL7_MOVIES if f"res/flat/{m}" in flat_names]
    check(len(out["gl7_movies_in_ko_flat"]) == 5, "not all 5 GL7 LB movies are in ko-flat")
    in_scope = {Path(a).stem for a in masters if a.endswith(".ndjson")}
    forbidden = {old_t: 0 for old_t, _ in LOCKED_REPLACE}
    residual = collections.Counter()
    for t in sorted(nd):
        for r in rows(t):
            for v in r.values():
                if isinstance(v, str):
                    for old_t in forbidden:
                        if old_t in v:
                            if t in in_scope:
                                forbidden[old_t] += 1
                            else:
                                residual[f"{t}:{old_t}"] += 1
    check(not any(forbidden.values()), f"[5] forbidden terms remain in the 30 merged tables: {forbidden}")
    out["forbidden_terms_30_tables"] = forbidden
    out["forbidden_terms_other_tables_untouched"] = dict(residual)
    out["tables_scanned_for_terms"] = len(nd)
    log(f"    [4] refs {refs} broken 0 | VC 360 | counts {counts} | LB movies 5/5")
    log(f"    [5] forbidden terms in the 30 merged tables: {forbidden}; other {len(nd) - len(in_scope)} tables "
        f"(not part of this merge, left as is): {dict(residual)}")
    master_zip.close()
    return out


def verify_zips(paths):
    out = {}
    for path in paths:
        with zipfile.ZipFile(path) as z:
            check(z.testzip() is None, f"{path.name}: testzip failed")
            for i in z.infolist():
                check(not i.flag_bits & 0x8, f"{path.name}: data descriptor bit on {i.filename}")
                check(i.compress_type in (zipfile.ZIP_STORED, zipfile.ZIP_DEFLATED), f"{path.name}: bad compression")
        check(path.stat().st_size < ZIP_LIMIT, f"{path.name} >= 2 GiB")
        out[path.name] = path.stat().st_size
    log(f"    [6] {len(paths)} zips: testzip None, < 2 GiB, no bit 3")
    return out


def make_preview(latest, plan, metas, tag):
    def url(f):
        return f"https://github.com/gilsek/ffbejpn-kor/releases/download/{tag}/{f}"

    def row(pid):
        m = metas[pid]
        return {"id": pid, "url": url(m["file"]), "size": m["size"], "unpackedSize": m["unpackedSize"],
                "sha256": m["sha256"]}

    packs = [dict(row(pid), overlaps=[]) for pid, _ in plan]
    delta = row(DELTA_ID)
    by_id = {p["id"]: p for p in latest["packs"]}
    rev20_from = {p["id"]: p["sha256"] for p in latest["packs"]}
    rev19_from = {k: v for k, v in rev20_from.items() if k != KO_R1_ID}
    ko = {k: by_id[KO_R1_ID][k] for k in ("id", "url", "size", "unpackedSize", "sha256")}
    preview = {
        "schema": 1,
        "revision": latest["revision"] + 1,
        "version": f"2026.12.15.{latest['revision'] + 1}",
        "minAppVersionCode": 253,
        "packs": packs,
        "migrations": [
            {"from": rev20_from, "deltaPacks": [delta]},
            {"from": rev19_from, "deltaPacks": [ko, delta]},
        ],
    }
    preview["downloadBytes"] = sum(p["size"] for p in packs)
    preview["installedBytes"] = sum(p["unpackedSize"] for p in packs)
    return preview


def validate_preview(preview, latest):
    check(preview["revision"] == 21 and preview["minAppVersionCode"] == 253, "preview revision/minAppVersionCode")
    prefix = "https://github.com/gilsek/ffbejpn-kor/releases/download/"

    def valid(packs, min_count, min_unpacked):
        check(min_count <= len(packs) <= 1000, "pack count")
        seen = set()
        for p in packs:
            check(re.fullmatch(r"[a-zA-Z0-9_-]{1,80}", p["id"]) and p["id"] not in seen, f"bad id {p['id']}")
            seen.add(p["id"])
            check(p["url"].startswith(prefix) and re.fullmatch(r"[a-f0-9]{64}", p["sha256"]), f"bad pack {p['id']}")
            check(1 <= p["size"] < ZIP_LIMIT and p["unpackedSize"] >= min_unpacked, f"bad sizes {p['id']}")

    valid(preview["packs"], 1, 1)
    check(len(preview["migrations"]) == 2, "migrations != 2")
    for mg in preview["migrations"]:
        check(mg["from"] and all(re.fullmatch(r"[a-f0-9]{64}", v) for v in mg["from"].values()), "bad migration from")
        valid(mg["deltaPacks"], 0, 0)
    check(preview["migrations"][0]["from"] == {p["id"]: p["sha256"] for p in latest["packs"]}, "rev20 from map")
    check(len(preview["migrations"][0]["deltaPacks"]) == 1 and len(preview["migrations"][1]["deltaPacks"]) == 2,
          "delta pack counts per migration")
    check(all(p["overlaps"] == [] for p in preview["packs"]), "preview overlaps not empty")


DELTA_ID = "v026-mst-delta-r1"
REV23_DELTA_ID = "v026-gl7-flat-r1"
REV23_FLAT_OLD_ID = "ko-flat-r1"
REV23_FLAT_NEW_ID = "ko-flat-r2"
REV23_DEFAULT_TAG = "v0.2.6-hotfix3"
REV23_PREVIEW_PATH = OUT / "latest_v026_rev23_preview.json"
GACHA_AUTHORED = ROOT / "build/engine_overlay/gacha_authored.json"
UNIT_CGS_RE = re.compile(r"unit_.*_cgs_(\d+)\.csv$", re.I)


def _cpk_toc_names_bytes(raw):
    data = bytearray(raw)
    P._cpk_unmask(data, 0)
    header = P.utf_table(data, 16)[0]
    toc = header["TocOffset"]
    P._cpk_unmask(data, toc)
    return {r["FileName"] for r in P.utf_table(data, toc + 16)}


def _inspect_pack_zip(path, collect_cgs=False):
    h_file = hashlib.sha256()
    with open(path, "rb") as fh:
        while True:
            block = fh.read(CHUNK)
            if not block:
                break
            h_file.update(block)
    file_sha = h_file.hexdigest()
    file_size = path.stat().st_size
    check(file_size < ZIP_LIMIT, f"{path.name} >= 2 GiB")
    unpacked = 0
    norm_keys = []
    cgs_uids = set()
    with zipfile.ZipFile(path) as z:
        for info in z.infolist():
            if info.is_dir():
                continue
            check(not (info.flag_bits & 0x8), f"{path.name}: data descriptor bit on {info.filename}")
            check(info.compress_type in (zipfile.ZIP_STORED, zipfile.ZIP_DEFLATED),
                  f"{path.name}: bad compression on {info.filename}")
            unpacked += info.file_size
            norm_keys.append(norm_key(info.filename))
            if collect_cgs and info.filename.startswith("res/flat/unit") and info.filename.endswith(".cpk"):
                for name in _cpk_toc_names_bytes(z.read(info)):
                    m = UNIT_CGS_RE.search(name)
                    if m:
                        cgs_uids.add(m.group(1))
    check(len(set(norm_keys)) == len(norm_keys), f"{path.name}: normalized key collision inside pack")
    return {
        "file": path.name,
        "size": file_size,
        "unpackedSize": unpacked,
        "entries": len(norm_keys),
        "sha256": file_sha,
        "norm_keys": norm_keys,
        "cgs_uids": cgs_uids,
    }


def _write_rev23_delta_zip(dest, override_files, reuse_existing=False):
    expected = [(f"res/flat/{fn}", GL7_FLAT / fn) for fn in sorted(override_files)]
    for _, src in expected:
        check(src.is_file(), f"missing GL7 flat override {src}")
    if reuse_existing and dest.is_file():
        with zipfile.ZipFile(dest) as z:
            names = z.namelist()
            if names == [arc for arc, _ in expected]:
                ok = all(
                    z.getinfo(arc).file_size == src.stat().st_size
                    and stream_hash(z, z.getinfo(arc)) == sha_file(src)
                    for arc, src in expected
                )
                if ok:
                    meta = _inspect_pack_zip(dest)
                    log(f"[rev23] reused {dest.name} ({meta['size'] / 1048576:.1f} MiB, sha={meta['sha256'][:12]})")
                    return meta
    dest.parent.mkdir(parents=True, exist_ok=True)
    tmp = dest.with_suffix(".zip.tmp")
    with zipfile.ZipFile(tmp, "w", allowZip64=False) as zout:
        for arc, src in expected:
            zi = zipfile.ZipInfo(arc, date_time=(2000, 1, 1, 0, 0, 0))
            zi.compress_type = zipfile.ZIP_DEFLATED
            zi._compresslevel = 6
            zi.external_attr = 0o100644 << 16
            zi.file_size = src.stat().st_size
            with open(src, "rb") as fin, zout.open(zi, "w") as fout:
                while True:
                    block = fin.read(CHUNK)
                    if not block:
                        break
                    fout.write(block)
    tmp.replace(dest)
    meta = _inspect_pack_zip(dest)
    log(f"[rev23] built {dest.name} ({meta['size'] / 1048576:.1f} MiB, sha={meta['sha256'][:12]})")
    return meta


def _write_rev23_flat_r2_zip(base_r1_path, dest, override_files, reuse_existing=False):
    check(base_r1_path.is_file(), f"missing base pack {base_r1_path}")
    overrides = {f"res/flat/{fn}": GL7_FLAT / fn for fn in override_files}
    for src in overrides.values():
        check(src.is_file(), f"missing GL7 flat override {src}")
    if reuse_existing and dest.is_file():
        with zipfile.ZipFile(base_r1_path) as z1, zipfile.ZipFile(dest) as z2:
            if z1.namelist() == z2.namelist():
                ok = all(
                    z2.getinfo(arc).file_size == src.stat().st_size
                    and stream_hash(z2, z2.getinfo(arc)) == sha_file(src)
                    for arc, src in overrides.items()
                )
                if ok:
                    meta = _inspect_pack_zip(dest)
                    log(f"[rev23] reused {dest.name} ({meta['size'] / 1048576:.1f} MiB, sha={meta['sha256'][:12]})")
                    return meta
    dest.parent.mkdir(parents=True, exist_ok=True)
    tmp = dest.with_suffix(".zip.tmp")
    replaced = set()
    with zipfile.ZipFile(base_r1_path) as zin, zipfile.ZipFile(tmp, "w", allowZip64=False) as zout:
        for info in zin.infolist():
            if info.is_dir():
                continue
            arc = info.filename
            zi = zipfile.ZipInfo(arc, date_time=(2000, 1, 1, 0, 0, 0))
            zi.compress_type = zipfile.ZIP_STORED
            zi.external_attr = 0o100644 << 16
            if arc in overrides:
                src_path = overrides[arc]
                zi.file_size = src_path.stat().st_size
                with open(src_path, "rb") as fin, zout.open(zi, "w") as fout:
                    while True:
                        block = fin.read(CHUNK)
                        if not block:
                            break
                        fout.write(block)
                replaced.add(arc)
            else:
                zi.file_size = info.file_size
                with zin.open(info) as fin, zout.open(zi, "w") as fout:
                    while True:
                        block = fin.read(CHUNK)
                        if not block:
                            break
                        fout.write(block)
    check(replaced == set(overrides), f"ko-flat-r2 did not replace all overrides: {sorted(set(overrides) - replaced)}")
    tmp.replace(dest)
    meta = _inspect_pack_zip(dest)
    log(f"[rev23] built {dest.name} ({meta['size'] / 1048576:.1f} MiB, sha={meta['sha256'][:12]})")
    return meta


def build_rev23_gl7_flat(args):
    base_latest = load_json(args.base_latest)
    check(base_latest.get("revision") == 22, f"base latest revision {base_latest.get('revision')} != 22")
    tag = args.rev23_tag
    url_prefix = f"https://github.com/gilsek/ffbejpn-kor/releases/download/{tag}/"

    delta_path = PACKS_DIR / pack_file_name(REV23_DELTA_ID)
    r1_path = PACKS_DIR / pack_file_name(REV23_FLAT_OLD_ID)
    r2_path = PACKS_DIR / pack_file_name(REV23_FLAT_NEW_ID)

    delta_meta = _write_rev23_delta_zip(delta_path, GL7_FLAT_OVERRIDES, reuse_existing=args.reuse_existing)
    r2_meta = _write_rev23_flat_r2_zip(r1_path, r2_path, GL7_FLAT_OVERRIDES, reuse_existing=args.reuse_existing)

    preview = copy.deepcopy(base_latest)
    preview["revision"] = 23
    preview["version"] = "2026.12.15.23"

    replaced_pack = False
    new_packs = []
    for p in preview["packs"]:
        if p["id"] == REV23_FLAT_OLD_ID:
            new_packs.append({
                "id": REV23_FLAT_NEW_ID,
                "url": url_prefix + pack_file_name(REV23_FLAT_NEW_ID),
                "size": r2_meta["size"],
                "unpackedSize": r2_meta["unpackedSize"],
                "sha256": r2_meta["sha256"],
                "overlaps": [],
            })
            replaced_pack = True
        else:
            new_packs.append(p)
    check(replaced_pack, f"{REV23_FLAT_OLD_ID} not found in {args.base_latest}")
    preview["packs"] = new_packs

    delta_entry = {
        "id": REV23_DELTA_ID,
        "url": url_prefix + pack_file_name(REV23_DELTA_ID),
        "size": delta_meta["size"],
        "unpackedSize": delta_meta["unpackedSize"],
        "sha256": delta_meta["sha256"],
    }
    m0 = {
        "from": {p["id"]: p["sha256"] for p in base_latest["packs"]},
        "deltaPacks": [copy.deepcopy(delta_entry)],
    }
    updated_migs = []
    for mg in base_latest["migrations"]:
        mg_copy = copy.deepcopy(mg)
        mg_copy["deltaPacks"].append(copy.deepcopy(delta_entry))
        updated_migs.append(mg_copy)
    preview["migrations"] = [m0] + updated_migs

    preview["downloadBytes"] = sum(p["size"] for p in preview["packs"])
    preview["installedBytes"] = sum(p["unpackedSize"] for p in preview["packs"])

    # Recompute exact unique file count across the 13 packs
    pack_files = []
    for p in preview["packs"]:
        zp = PACKS_DIR / pack_file_name(p["id"])
        check(zp.is_file(), f"missing rev23 pack {zp}")
        with zipfile.ZipFile(zp) as z:
            pack_files.extend(norm_key(i.filename) for i in z.infolist() if not i.is_dir())
    preview["files"] = len(set(pack_files))

    has_apk = args.app_apk is not None
    has_ipa = args.app_ipa is not None
    if has_apk or has_ipa:
        check(args.app_version and args.app_version_code is not None,
              "--app-version and --app-version-code are required when --app-apk or --app-ipa is specified")
        if has_apk:
            apk_path = Path(args.app_apk)
            check(apk_path.is_file(), f"missing --app-apk {apk_path}")
            preview["app"] = {
                "version": args.app_version,
                "versionCode": args.app_version_code,
                "url": url_prefix + apk_path.name,
                "size": apk_path.stat().st_size,
                "sha256": sha_file(apk_path),
                "versionName": args.app_version,
            }
        if has_ipa:
            ipa_path = Path(args.app_ipa)
            check(ipa_path.is_file(), f"missing --app-ipa {ipa_path}")
            preview["iosApp"] = {
                "version": args.app_version,
                "versionCode": args.app_version_code,
                "url": url_prefix + ipa_path.name,
                "size": ipa_path.stat().st_size,
                "sha256": sha_file(ipa_path),
                "versionName": args.app_version,
            }
    if not (has_apk and has_ipa):
        preview["_preview"] = {"app_pending_release": True}
    else:
        preview.pop("_preview", None)

    save_json(args.rev23_preview, preview, indent=2)
    log(f"[rev23] wrote {args.rev23_preview} (revision=23, packs={len(preview['packs'])}, "
        f"migrations={len(preview['migrations'])}, files={preview['files']})")
    validate_rev23_preview(args.rev23_preview, args.base_latest)


def validate_rev23_preview(preview_path, base_latest_path=PUBLIC_LATEST):
    log(f"[validate-rev23] preview={preview_path} base={base_latest_path}")
    preview = load_json(preview_path)
    base_latest = load_json(base_latest_path)
    prefix = "https://github.com/gilsek/ffbejpn-kor/releases/download/"

    check(preview.get("revision") == 23, f"revision {preview.get('revision')} != 23")
    check(preview.get("minAppVersionCode") == 253, f"minAppVersionCode {preview.get('minAppVersionCode')} != 253")
    packs = preview.get("packs", [])
    check(len(packs) == 13, f"pack count {len(packs)} != 13")
    pack_ids = [p["id"] for p in packs]
    check(REV23_FLAT_NEW_ID in pack_ids, f"{REV23_FLAT_NEW_ID} missing from packs")
    check(REV23_FLAT_OLD_ID not in pack_ids, f"{REV23_FLAT_OLD_ID} still present in packs")
    check(len(set(pack_ids)) == len(pack_ids), "duplicate pack ids in preview")

    for p in packs:
        check(re.fullmatch(r"[a-zA-Z0-9_-]{1,80}", p["id"]), f"bad pack id {p['id']}")
        check(p["url"].startswith(prefix) and re.fullmatch(r"[a-f0-9]{64}", p["sha256"]), f"bad pack meta {p['id']}")
        check(1 <= p["size"] < ZIP_LIMIT and p["unpackedSize"] >= 1, f"bad pack sizes {p['id']}")
        check(p.get("overlaps") == [], f"{p['id']}: overlaps not empty")

    def inspect_one(p):
        zp = PACKS_DIR / pack_file_name(p["id"])
        check(zp.is_file(), f"missing pack file {zp}")
        return p["id"], _inspect_pack_zip(zp, collect_cgs=True)

    with ThreadPoolExecutor(6) as ex:
        inspected = dict(ex.map(inspect_one, packs))

    owner = collections.defaultdict(list)
    cgs_uids = set()
    for p in packs:
        pid = p["id"]
        info = inspected[pid]
        check(info["size"] == p["size"], f"{pid}: size {info['size']} != {p['size']}")
        check(info["unpackedSize"] == p["unpackedSize"],
              f"{pid}: unpackedSize {info['unpackedSize']} != {p['unpackedSize']}")
        check(info["sha256"] == p["sha256"], f"{pid}: sha256 {info['sha256']} != {p['sha256']}")
        for k in info["norm_keys"]:
            owner[k].append(pid)
        cgs_uids |= info["cgs_uids"]

    overlaps = {k: v for k, v in owner.items() if len(v) > 1}
    check(not overlaps, f"overlapping normalized keys across packs: {len(overlaps)}")
    check(preview.get("downloadBytes") == sum(p["size"] for p in packs),
          f"downloadBytes {preview.get('downloadBytes')} != sum(size)")
    check(preview.get("installedBytes") == sum(p["unpackedSize"] for p in packs),
          f"installedBytes {preview.get('installedBytes')} != sum(unpackedSize)")
    check(preview.get("files") == len(owner),
          f"files {preview.get('files')} != actual unique files {len(owner)}")
    log(f"    [packs] 13 packs OK, overlaps=0, files={len(owner)}, "
        f"downloadBytes={preview['downloadBytes']}, installedBytes={preview['installedBytes']}")

    delta_path = PACKS_DIR / pack_file_name(REV23_DELTA_ID)
    check(delta_path.is_file(), f"missing delta pack {delta_path}")
    delta_info = _inspect_pack_zip(delta_path)
    expected_delta_arcs = [f"res/flat/{fn}" for fn in sorted(GL7_FLAT_OVERRIDES)]
    with zipfile.ZipFile(delta_path) as zd, zipfile.ZipFile(PACKS_DIR / pack_file_name(REV23_FLAT_NEW_ID)) as zr2:
        check(sorted(zd.namelist()) == expected_delta_arcs,
              f"{REV23_DELTA_ID}: entries {zd.namelist()} != {expected_delta_arcs}")
        for arc in expected_delta_arcs:
            check(stream_hash(zd, zd.getinfo(arc)) == stream_hash(zr2, zr2.getinfo(arc)),
                  f"{arc}: sha256 differs between {REV23_DELTA_ID} and {REV23_FLAT_NEW_ID}")
        vc_raw_delta = zd.read("res/flat/visioncard_gl.cpk")
        vc_raw_r2 = zr2.read("res/flat/visioncard_gl.cpk")
        check(vc_raw_delta == vc_raw_r2, "visioncard_gl.cpk bytes differ between delta and ko-flat-r2")

    migrations = preview.get("migrations", [])
    check(len(migrations) == 18, f"migrations count {len(migrations)} != 18")
    expected_m0_from = {p["id"]: p["sha256"] for p in base_latest["packs"]}
    check(len(expected_m0_from) == 13, f"base_latest pack count {len(expected_m0_from)} != 13")
    check(migrations[0].get("from") == expected_m0_from, "migrations[0].from != base_latest 13-pack hashmap")
    check(len(migrations[0].get("deltaPacks", [])) == 1, "migrations[0].deltaPacks length != 1")
    for idx, mg in enumerate(migrations):
        mfrom = mg.get("from", {})
        check(mfrom and all(re.fullmatch(r"[a-f0-9]{64}", v) for v in mfrom.values()),
              f"migrations[{idx}]: invalid from hashes")
        dpacks = mg.get("deltaPacks", [])
        check(len(dpacks) >= 1, f"migrations[{idx}]: empty deltaPacks")
        last = dpacks[-1]
        check(last.get("id") == REV23_DELTA_ID,
              f"migrations[{idx}]: last deltaPack {last.get('id')} != {REV23_DELTA_ID}")
        check(last.get("size") == delta_info["size"],
              f"migrations[{idx}]: delta size {last.get('size')} != {delta_info['size']}")
        check(last.get("unpackedSize") == delta_info["unpackedSize"],
              f"migrations[{idx}]: delta unpackedSize {last.get('unpackedSize')} != {delta_info['unpackedSize']}")
        check(last.get("sha256") == delta_info["sha256"],
              f"migrations[{idx}]: delta sha256 {last.get('sha256')} != {delta_info['sha256']}")
        check(last.get("url", "").startswith(prefix), f"migrations[{idx}]: bad delta url")
    log(f"    [migrations] 18 migrations OK, M0.from==base(13), tail=={REV23_DELTA_ID} "
        f"(size={delta_info['size']}, sha={delta_info['sha256'][:12]})")

    vc_names = _cpk_toc_names_bytes(vc_raw_r2)
    for new_id in ("401020801", "401020901"):
        hits = [n for n in vc_names if new_id in n]
        check(len(hits) > 0, f"visioncard_gl.cpk missing new VC id {new_id}")
    for old_id in ("401011601", "401011701"):
        hits = [n for n in vc_names if old_id in n]
        check(len(hits) == 0, f"visioncard_gl.cpk still contains old VC id {old_id}: {hits[:3]}")
    log(f"    [visioncard_gl.cpk] 401020801/401020901 present, old 401011601/401011701=0 (toc={len(vc_names)})")

    check(GACHA_AUTHORED.is_file(), f"missing {GACHA_AUTHORED}")
    gacha = load_json(GACHA_AUTHORED)
    prev_uids, pool_uids = set(), set()
    for b in gacha.get("banners", []):
        for u in (b.get("preview_units") or []):
            prev_uids.add(str(u))
        for item in (b.get("pool") or []):
            if isinstance(item, dict) and "unit_id" in item:
                pool_uids.add(str(item["unit_id"]))
            elif isinstance(item, str):
                pool_uids.add(item)
    missing_prev = sorted(prev_uids - cgs_uids)
    missing_pool = sorted(pool_uids - cgs_uids)
    check(not missing_prev, f"gacha_authored preview_units missing CGS ({len(missing_prev)}): {missing_prev[:10]}")
    check(not missing_pool, f"gacha_authored pool missing CGS ({len(missing_pool)}): {missing_pool[:10]}")
    log(f"    [gacha CGS] preview_units={len(prev_uids)} (missing 0), pool={len(pool_uids)} (missing 0), "
        f"total unit CGS={len(cgs_uids)}")
    if "_preview" in preview:
        log(f"    [_preview] {preview['_preview']}")
    log("[validate-rev23] ALL CHECKS PASSED")
    return True


def report_table(plan, metas):
    lines = ["id | file | size MiB | unpacked MiB | entries | sha256[:12]"]
    for pid in [p for p, _ in plan] + [DELTA_ID]:
        m = metas[pid]
        lines.append(f"{pid} | {m['file']} | {m['size'] / 1048576:.1f} | {m['unpackedSize'] / 1048576:.1f} | "
                     f"{m['entries']} | {m['sha256'][:12]}")
    return "\n".join(lines)


def main_all(args, latest, index, masters, mreport):
    log("[3] virtual merge")
    entries, rev20, removed, extra_added = build_tree(
        index, masters, args.extra_flat_dir, args.extra_season_art_dir)
    check(len(entries) == len(rev20) - len(removed) + 5 + extra_added, "unexpected merged file count")
    plan = plan_packs(entries)
    log(f"    merged tree {len(entries)} files, {len(plan)} clean packs, removed {len(removed)} _bak files")
    for pid, items in plan:
        log(f"    plan {pid}: {len(items)} entries, {sum(e['size'] for e in items) / 1048576:.1f} MiB")
    rev20_sha = {k: v[3] for k, v in rev20.items()}
    delta_items = sorted((e for k, e in entries.items() if rev20_sha.get(k) != entry_sha(e)),
                         key=lambda e: e["arc"])
    log(f"[4] delta: {len(delta_items)} files, {sum(e['size'] for e in delta_items) / 1048576:.1f} MiB unpacked")
    if PACKS_DIR.exists():
        shutil.rmtree(PACKS_DIR)
    zips = {}
    log("    writing packs")
    metas = write_all(plan, delta_items, entries, zips)
    results, clean, delta = verify_all(plan, metas, latest, index, rev20, removed, masters, args.tag)
    preview = make_preview(latest, plan, metas, args.tag)
    validate_preview(preview, latest)
    preview["files"] = len(clean)
    preview["_preview"] = "app/iosApp blocks are filled at release time; urls use the --tag release"
    save_json(OUT / "latest_v026_clean_preview.json", preview)
    staging = {
        "tag": args.tag,
        "packs": [dict(metas[pid], group=pid.split("-")[0] if pid.startswith("base") else pid,
                       files=[[e["arc"], e["size"], e["sha"]] for e in items]) for pid, items in plan],
        "delta": dict(metas[DELTA_ID], files=[[e["arc"], e["size"], e["sha"], e["pack"]] for e in delta_items]),
        "removed_bak": {"count": len(removed), "dirs": list(BAK_DIRS)},
        "verification": results,
        "masters": mreport["summary"],
    }
    save_json(OUT / "v026_clean_staging_manifest.json", staging, indent=None)
    log(report_table(plan, metas))
    log(f"done in {time.time() - started_global:.0f}s")


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--stage", choices=("masters", "all"), default="all")
    ap.add_argument("--tag", default="v0.2.6-data-r21")
    ap.add_argument("--extra-flat-dir", type=Path, default=None,
                    help="Directory of files to add/override under res/flat/")
    ap.add_argument("--extra-season-art-dir", type=Path, default=None,
                    help="Directory of files to add/override under static/client/files/ko/season_art/")
    ap.add_argument("--build-rev23-gl7-flat", action="store_true",
                    help="Build rev 23 GL7 flat delta (v026-gl7-flat-r1), ko-flat-r2, and latest_v026_rev23_preview.json")
    ap.add_argument("--validate-rev23", action="store_true",
                    help="Validate rev 23 preview manifest, packs, migrations, visioncard_gl.cpk, and gacha CGS")
    ap.add_argument("--base-latest", type=Path, default=PUBLIC_LATEST,
                    help="Base rev 22 latest.json path (read-only)")
    ap.add_argument("--rev23-preview", type=Path, default=REV23_PREVIEW_PATH,
                    help="Output/target path for latest_v026_rev23_preview.json")
    ap.add_argument("--rev23-tag", default=REV23_DEFAULT_TAG,
                    help="GitHub release tag used for rev 23 pack/app URLs")
    ap.add_argument("--reuse-existing", action="store_true",
                    help="Reuse existing rev 23 zips when entry names and SHA-256 match")
    ap.add_argument("--app-apk", type=Path, default=None, help="Optional APK path to update app block in rev 23 preview")
    ap.add_argument("--app-ipa", type=Path, default=None, help="Optional IPA path to update iosApp block in rev 23 preview")
    ap.add_argument("--app-version", default=None, help="App version string when --app-apk/--app-ipa is passed")
    ap.add_argument("--app-version-code", type=int, default=None, help="App versionCode int when --app-apk/--app-ipa is passed")
    args = ap.parse_args()
    global started_global
    started_global = started = time.time()
    OUT.mkdir(parents=True, exist_ok=True)
    WORK.mkdir(parents=True, exist_ok=True)
    if args.build_rev23_gl7_flat:
        build_rev23_gl7_flat(args)
        return
    if args.validate_rev23:
        validate_rev23_preview(args.rev23_preview, args.base_latest)
        return
    free = shutil.disk_usage(OUT).free
    check(free >= 20 * 1024 ** 3, f"free disk {free / 1024 ** 3:.1f} GiB < 20 GiB")
    log(f"disk free {free / 1024 ** 3:.1f} GiB")
    latest = load_json(PUBLIC_LATEST)
    index = verify_sources(latest)
    masters, mreport = build_masters(index)
    if args.stage == "masters":
        return
    main_all(args, latest, index, masters, mreport)


if __name__ == "__main__":
    main()
