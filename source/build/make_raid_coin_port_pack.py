"""Build GL missing raid coin 5-item port patch and delta pack.

Outputs:
  1. build/engine_overlay/raid_coin_mst_patch.json
  2. build/out/raid_coin_pack/jpkr-raid-coins-r1.zip

Read-only inputs:
  - D:/Downloads/ffbejpdata/ffbejpdata/Ver982_1CUX0Qwr.dat
  - <worktree>/build/out/jp_offline/engine/static/mst_decoded/F_ITEM_MST.ndjson
  - <worktree>/build/out/jp_offline/engine/static/mst_decoded/F_ITEM_MST.ndjson.global
"""
from __future__ import annotations

import hashlib
import json
import sys
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
WORKTREE = ROOT.parents[4]  # .../<worktree>/build/out/v028/rc4/src -> <worktree>
JP_OFFLINE_MST = WORKTREE / "build/out/jp_offline/engine/static/mst_decoded"
BASE_NDJSON = JP_OFFLINE_MST / "F_ITEM_MST.ndjson"
GLOBAL_NDJSON = JP_OFFLINE_MST / "F_ITEM_MST.ndjson.global"
BASE_DAT = Path(r"D:\Downloads\ffbejpdata\ffbejpdata\Ver982_1CUX0Qwr.dat")

PATCH_OUT = ROOT / "build/engine_overlay/raid_coin_mst_patch.json"
PACK_DIR = ROOT / "build/out/raid_coin_pack"
PACK_OUT = PACK_DIR / "jpkr-raid-coins-r1.zip"
VALID_IDS_PATH = ROOT / "build/engine_overlay/jp_valid_ids.json"

MST_FILE = "Ver982_1CUX0Qwr.dat"
NDJSON_FILE = "F_ITEM_MST.ndjson"
DAT_ARCNAME = f"res/mst/{MST_FILE}"
NDJSON_ARCNAME = f"static/mst_decoded/{NDJSON_FILE}"

COINS = [
    ("1209000825", "바하무트 레이드 코인", "106301500"),
    ("1209000865", "황금 디스크 레이드 코인", "106305300"),
    ("1209001140", "초콜릿 레이드 코인", "106301500"),
    ("1209001472", "고대의 금화", "106301500"),
    ("1209001748", "크럼블 레이드 코인", "106301500"),
]

COMMON_FIELDS = {
    "9J6uRe8f": "99999",
    "2odVXyT8": "0",
    "H27Vr9UD": "1",
    "A86KwrGh": "1",
    "E61qF5Lp": "500",
    "bz6RS3pI": "10",
}

sys.path.insert(0, str(ROOT / "build"))
import port_gl_units as P  # noqa: E402


def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as fh:
        for chunk in iter(lambda: fh.read(4 * 1024 * 1024), b""):
            h.update(chunk)
    return h.hexdigest()


def load_ndjson(path: Path) -> list[dict]:
    return [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines() if line.strip()]


def main() -> None:
    if not BASE_DAT.is_file():
        raise SystemExit(f"missing base dat: {BASE_DAT}")
    if not BASE_NDJSON.is_file():
        raise SystemExit(f"missing base ndjson: {BASE_NDJSON}")
    if not GLOBAL_NDJSON.is_file():
        raise SystemExit(f"missing global ndjson: {GLOBAL_NDJSON}")

    man = P.token_manifest()
    tok, key = man["F_ITEM_MST"]
    assert tok == "1CUX0Qwr", f"unexpected token: {tok}"

    base_dat_raw = BASE_DAT.read_bytes()
    base_dat_rows, double = P.decode_dat(base_dat_raw, key)
    base_nd_raw = BASE_NDJSON.read_bytes()
    base_nd_rows = load_ndjson(BASE_NDJSON)
    assert len(base_dat_rows) == len(base_nd_rows), (
        f"row count mismatch: dat={len(base_dat_rows)} vs ndjson={len(base_nd_rows)}"
    )
    jp_cols = list(base_nd_rows[0].keys())
    assert len(jp_cols) == 25, f"expected 25 columns, got {len(jp_cols)}"
    jp_ids = {str(r["tL6G9egd"]) for r in base_nd_rows}

    global_by_id = {str(r["tL6G9egd"]): r for r in load_ndjson(GLOBAL_NDJSON)}

    # Ensure jp_valid_ids.json kinds['20'] contains all 5 IDs
    valid_ids = json.loads(VALID_IDS_PATH.read_text(encoding="utf-8"))
    k20 = {str(x) for x in valid_ids.get("kinds", {}).get("20", [])}
    for rid, _, _ in COINS:
        assert rid in k20, f"{rid} missing from jp_valid_ids.json kinds['20']"

    # Check icon IDs exist in JP F_ITEM_MST
    for _, _, icon_id in COINS:
        assert icon_id in jp_ids, f"icon_id {icon_id} not found in JP F_ITEM_MST"

    patch_rows = []
    new_nd_lines = []
    new_dat_lines = []
    for rid, ko_name, icon_id in COINS:
        if rid in jp_ids:
            raise SystemExit(f"{rid} already exists in JP F_ITEM_MST")
        src = global_by_id.get(rid)
        if src is None:
            raise SystemExit(f"{rid} missing from {GLOBAL_NDJSON}")

        row = {col: src.get(col, "") for col in jp_cols}
        row["tL6G9egd"] = rid
        row["G4L0YIB2"] = ko_name
        row["0HUPxDf1"] = icon_id
        for k, v in COMMON_FIELDS.items():
            row[k] = v

        nd_line = json.dumps(row, ensure_ascii=False, separators=(",", ":"))
        dat_bytes = P.encode_dat([row], key, double)
        back_rows, back_double = P.decode_dat(dat_bytes, key)
        assert back_rows == [row], f"{rid}: decode_dat round-trip mismatch"
        assert back_double == double, f"{rid}: double_pad mismatch"
        dat_line = dat_bytes.decode("ascii").strip()

        patch_rows.append({
            "id": rid,
            "name": ko_name,
            "ndjson_line": nd_line,
            "dat_line": dat_line,
        })
        new_nd_lines.append(nd_line)
        new_dat_lines.append(dat_line)

    # Output 1: raid_coin_mst_patch.json
    patch_obj = {
        "version": 1,
        "mst_file": MST_FILE,
        "ndjson_file": NDJSON_FILE,
        "rows": patch_rows,
    }
    PATCH_OUT.parent.mkdir(parents=True, exist_ok=True)
    PATCH_OUT.write_text(
        json.dumps(patch_obj, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
        newline="\n",
    )

    # Output 2: jpkr-raid-coins-r1.zip
    sep_nd = b"" if base_nd_raw.endswith(b"\n") else b"\n"
    merged_nd_raw = base_nd_raw + sep_nd + ("\n".join(new_nd_lines) + "\n").encode("utf-8")

    sep_dat = b"" if base_dat_raw.endswith(b"\n") else b"\n"
    merged_dat_raw = base_dat_raw + sep_dat + ("\n".join(new_dat_lines) + "\n").encode("ascii")

    # Verify full merged .dat decode
    merged_dat_rows, _ = P.decode_dat(merged_dat_raw, key)
    assert len(merged_dat_rows) == len(base_dat_rows) + len(COINS), (
        f"merged dat row count mismatch: {len(merged_dat_rows)}"
    )
    assert merged_dat_rows[:len(base_dat_rows)] == base_dat_rows, "existing dat rows changed"

    merged_nd_rows = [json.loads(l) for l in merged_nd_raw.decode("utf-8").splitlines() if l.strip()]
    assert len(merged_nd_rows) == len(base_nd_rows) + len(COINS)

    PACK_DIR.mkdir(parents=True, exist_ok=True)
    entries = {
        DAT_ARCNAME: (merged_dat_raw, zipfile.ZIP_STORED),
        NDJSON_ARCNAME: (merged_nd_raw, zipfile.ZIP_DEFLATED),
    }
    with zipfile.ZipFile(PACK_OUT, "w", allowZip64=False) as zout:
        for arcname in sorted(entries):
            data, ctype = entries[arcname]
            zi = zipfile.ZipInfo(arcname, date_time=(2000, 1, 1, 0, 0, 0))
            zi.compress_type = ctype
            zi.external_attr = 0o100644 << 16
            zout.writestr(
                zi,
                data,
                compress_type=ctype,
                compresslevel=6 if ctype == zipfile.ZIP_DEFLATED else None,
            )

    # Verify pack
    with zipfile.ZipFile(PACK_OUT) as z:
        assert z.testzip() is None, "ZIP CRC failure"
        for info in z.infolist():
            assert (info.flag_bits & 0x08) == 0, f"data descriptor bit 3 set on {info.filename}"
            if info.filename.endswith(".dat"):
                assert info.compress_type == zipfile.ZIP_STORED
            else:
                assert info.compress_type == zipfile.ZIP_DEFLATED
        z_dat_rows, _ = P.decode_dat(z.read(DAT_ARCNAME), key)
        assert len(z_dat_rows) == len(base_dat_rows) + len(COINS)

    print(f"OK token={tok} key={key} double={double}")
    print(f"OK base_rows={len(base_dat_rows)} added={len(COINS)} total={len(merged_dat_rows)}")
    print(f"OK patch: {PATCH_OUT} ({PATCH_OUT.stat().st_size:,} B, sha256={sha256_file(PATCH_OUT)})")
    print(f"OK pack:  {PACK_OUT} ({PACK_OUT.stat().st_size:,} B, sha256={sha256_file(PACK_OUT)})")


if __name__ == "__main__":
    main()
