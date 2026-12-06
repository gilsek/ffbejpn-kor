"""Refresh build/out/v021_hotfix_packs/latest.staged.json from the freshly built artifacts.

`latest.staged.json` is the staging copy of the public `data/latest.json` manifest. The data
packs and the APK/IPA are rebuilt independently, so this script keeps the manifest in step
without hand-editing hashes: it re-reads size/sha256 of the changed packs and app artifacts,
bumps `revision` (the Android/iOS updaters only re-check when revision strictly increases) and
keeps the base 11-pack + gl-units entries as-is.

Usage:
  python -X utf8 build/make_latest_staged.py [--bump-revision] [--check]
"""

from __future__ import annotations

import argparse
import hashlib
import json
import sys
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
OUT_DIR = ROOT / "build" / "out" / "v021_hotfix_packs"
MANIFEST = OUT_DIR / "latest.staged.json"
RELEASE_APK_DIR = ROOT / "build" / "out" / "release_apk"
APP_VERSION = "0.2.1-hotfix3"
APP_CODE = 238
RELEASE_BASE_URL = f"https://github.com/gilsek/ffbejpn-kor/releases/download/v{APP_VERSION}"

# pack id -> local artifact rebuilt by this session
PACK_SOURCES = {
    "ui-ko-r1": OUT_DIR / "jpkr-ui-ko-r1.zip",
    "gl-events-r2": OUT_DIR / "jpkr-gl-events-r2.zip",
}
APP_FILES = {
    "app": RELEASE_APK_DIR / f"v{APP_VERSION}" / f"ExviusKR-v{APP_VERSION}.apk",
    "iosApp": RELEASE_APK_DIR / f"v{APP_VERSION}" / f"ExviusKR-v{APP_VERSION}.ipa",
}


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as fh:
        for chunk in iter(lambda: fh.read(1 << 20), b""):
            digest.update(chunk)
    return digest.hexdigest()


def unpacked_size(path: Path) -> int:
    with zipfile.ZipFile(path) as zf:
        return sum(info.file_size for info in zf.infolist())


def apply(doc: dict, *, bump_revision: bool) -> list[str]:
    changes: list[str] = []
    packs = {p["id"]: p for p in doc["packs"]}
    download_delta = 0
    unpacked_delta = 0

    for pack_id, path in PACK_SOURCES.items():
        if not path.is_file():
            raise SystemExit(f"missing pack artifact: {path}")
        size = path.stat().st_size
        sha = sha256_file(path)
        entry = packs.get(pack_id)
        if entry is None:
            raise SystemExit(f"pack id {pack_id} not present in {MANIFEST.name}")
        if entry.get("size") != size or entry.get("sha256") != sha:
            changes.append(f"pack {pack_id}: size {entry.get('size')} -> {size}, sha {str(entry.get('sha256'))[:12]} -> {sha[:12]}")
            download_delta += size - int(entry.get("size") or 0)
            entry["size"] = size
            entry["sha256"] = sha
        unpacked = unpacked_size(path)
        if entry.get("unpackedSize") != unpacked:
            changes.append(f"pack {pack_id}: unpackedSize {entry.get('unpackedSize')} -> {unpacked}")
            unpacked_delta += unpacked - int(entry.get("unpackedSize") or 0)
            entry["unpackedSize"] = unpacked

    for key, path in APP_FILES.items():
        if not path.is_file():
            raise SystemExit(f"missing app artifact: {path}")
        size = path.stat().st_size
        sha = sha256_file(path)
        url = f"{RELEASE_BASE_URL}/{path.name}"
        entry = doc.get(key) or {}
        if (entry.get("size") != size or entry.get("sha256") != sha
                or entry.get("version") != APP_VERSION or entry.get("versionName") != APP_VERSION
                or entry.get("versionCode") != APP_CODE or entry.get("url") != url):
            changes.append(f"{key}: version {entry.get('version')}({entry.get('versionCode')}) -> {APP_VERSION}({APP_CODE}), size {entry.get('size')} -> {size}, sha {str(entry.get('sha256'))[:12]} -> {sha[:12]}")
            entry.update({
                "version": APP_VERSION,
                "versionName": APP_VERSION,
                "versionCode": APP_CODE,
                "url": url,
                "size": size,
                "sha256": sha,
            })
            doc[key] = entry
    if int(doc.get("minAppVersionCode") or 0) != APP_CODE:
        changes.append(f"minAppVersionCode {doc.get('minAppVersionCode')} -> {APP_CODE}")
        doc["minAppVersionCode"] = APP_CODE

    if download_delta:
        doc["downloadBytes"] = int(doc.get("downloadBytes") or 0) + download_delta
    if unpacked_delta:
        doc["installedBytes"] = int(doc.get("installedBytes") or 0) + unpacked_delta

    if bump_revision and changes:
        rev = int(doc.get("revision") or 0) + 1
        changes.append(f"revision {doc.get('revision')} -> {rev}")
        doc["revision"] = rev
        old_ver = str(doc.get("version") or "")
        doc["version"] = f"2026.12.06.{rev}"
        changes.append(f"version {old_ver} -> {doc['version']}")
    return changes


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--bump-revision", action="store_true", help="increase revision when content changed")
    ap.add_argument("--check", action="store_true", help="report drift without writing")
    args = ap.parse_args(argv)

    doc = json.loads(MANIFEST.read_text(encoding="utf-8"))
    changes = apply(doc, bump_revision=args.bump_revision)
    for line in changes:
        print(line)
    if not changes:
        print("latest.staged.json already up to date")
        return 0
    if args.check:
        print(f"drift detected: {len(changes)} change(s) pending")
        return 1
    MANIFEST.write_text(json.dumps(doc, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(f"wrote {MANIFEST.relative_to(ROOT)}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
