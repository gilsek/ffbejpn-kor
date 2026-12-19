#!/usr/bin/env python3
"""r7u56: pack the 13 measured Fortuna reward icon PNGs loose at the
tfa_cow.cpk root (surgical repack — the full build_cow_cpk.py res tree is
not regenerated here; existing members are carried over byte-identical).
r7u58: also pack item_list_long_bg1.png — the exact 480x32 crop of the
JP common2 frame (textureRect parsed from common2.plist) — loose at the
root, because the 940005 scene draws it via createGameSpriteByImage
(the common2 sprite-frame lookup returned nothing on device).
r7u63: also pack the 13 unique Morale Action skill icons (ability_*.png,
GL Ver0_item1.cpk; the 54 kMoraleActionSkills icon files measured via
F_ABILITY_MST 0HUPxDf1 -> F_ICON_MST qtkvrS60) and button_item1.png — the
exact 306x108 crop of the JP common.plist frame — loose at the root for
the 940007 two-column cards, drawn via p_spr_img.

Icon file names come from the JP native chain (BaseItem::getIconId ->
IconMstList::getFileName -> F_ICON_MST.qtkvrS60) plus F_ICON_MST.global
for the GL-only EX/VIP coins. Sources (measured on disk):
  - icon_lapis.png: JP base.apk assets/cpk/common.cpk (loose)
  - item_9102/9112/9131/9132/9133/9181/9227: GL sd/item Ver0_item1.cpk
  - item_1050179: GL sd/item Ver26_item2_common.cpk
  - item_1040113/item_1040127: GL event SP5 cpk (also JP-common asset)
  - global_item_10452 (EX Coin) / global_item_10408 (VIP Coin):
    GL sd/item Ver141_item1_sg_common.cpk

Usage: python -I -X utf8 tools/cow_ref/patch_rewards_cpk.py [--dry-run]
"""
import hashlib
import io
import plistlib
import re
import sys
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "build"))
sys.path.insert(0, str(ROOT / "tools"))
import port_gl_units as pgu

GL_RELEASE = pgu._GL_RELEASE
JP_BASE_APK = ROOT.parent.parent / "exvius-offline-ko/build/out/jp_offline/orig/base.apk"
if not JP_BASE_APK.is_file():
    JP_BASE_APK = Path(r"C:\Users\USER\Documents\Projects\exvius-offline-ko\build\out\jp_offline\orig\base.apk")
OUT_CPK = ROOT / "build/out/cow_ref/tfa_cow.cpk"

# name -> (zip rel under GL_RELEASE, inner cpk) or ("JP", base.apk cpk)
GL_SOURCES = {
    "item_9102.png": ("exvius-data-003.zip", "native/common_lang/sd/item/Ver0_item1.cpk"),
    "item_9112.png": ("exvius-data-003.zip", "native/common_lang/sd/item/Ver0_item1.cpk"),
    "item_9131.png": ("exvius-data-003.zip", "native/common_lang/sd/item/Ver0_item1.cpk"),
    "item_9132.png": ("exvius-data-003.zip", "native/common_lang/sd/item/Ver0_item1.cpk"),
    "item_9133.png": ("exvius-data-003.zip", "native/common_lang/sd/item/Ver0_item1.cpk"),
    "item_9227.png": ("exvius-data-003.zip", "native/common_lang/sd/item/Ver0_item1.cpk"),
    "item_1050179.png": ("exvius-data-003.zip", "native/common_lang/sd/item/Ver26_item2_common.cpk"),
    "item_1040113.png": ("exvius-data-002.zip", "native/common_lang/sd/event/SP5/Ver1_700020101.cpk"),
    "item_1040127.png": ("exvius-data-002.zip", "native/common_lang/sd/event/SP5/Ver1_700020101.cpk"),
    "global_item_10452.png": ("exvius-data-003.zip", "native/common_lang/sd/item/Ver141_item1_sg_common.cpk"),
    "global_item_10408.png": ("exvius-data-003.zip", "native/common_lang/sd/item/Ver141_item1_sg_common.cpk"),
}
JP_SOURCE = ("icon_lapis.png", "assets/cpk/common.cpk")

# r7u63: unique icon files of the 54 Morale Action skills (915924 Empty
# Skill excluded — its global_ability_10139.png is a dummy).
ABILITY_ICON_NAMES = tuple(
    "ability_%d.png" % n for n in (3, 4, 9, 14, 19, 24, 27, 38, 39, 41, 43, 63, 71))
ABILITY_ICON_SRC = ("exvius-data-003.zip", "native/common_lang/sd/item/Ver0_item1.cpk")

EXTRA_LAYOUTS_DIR = ROOT / "tools/cow_ref/extra_layouts"
RESULT_LAYOUT_SRC = ("exvius-data-006.zip",
                     "native/common_lang/sd/resources/Ver172_resources_common_tutorial.cpk")
RESULT_LAYOUT_FILES = (
    ("layout/mission", "layout_mission_result_main_tfa.csv"),
    ("layout/mission", "layout_mission_result_unlock_tfa.csv"),
)


def _member_body(raw_cpk, want_name):
    _h, members, _b = pgu.read_cpk(raw_cpk, lambda n, d: n == want_name)
    for m in members:
        body = m["body"]
        try:
            body = pgu.crilayla_decompress(body)
        except Exception:
            pass
        return body
    return None


def fetch_icons():
    out = {}
    # JP lapis first (JP-native asset)
    with zipfile.ZipFile(JP_BASE_APK) as z:
        raw = z.read(JP_SOURCE[1])
    body = _member_body(raw, JP_SOURCE[0])
    if body is None:
        raise SystemExit(f"{JP_SOURCE[0]} not in JP {JP_SOURCE[1]}")
    out[JP_SOURCE[0]] = body
    by_cpk = {}
    for name, (zn, inner) in GL_SOURCES.items():
        key = (zn, inner)
        if key not in by_cpk:
            with zipfile.ZipFile(GL_RELEASE / zn) as z:
                by_cpk[key] = z.read(inner)
        body = _member_body(by_cpk[key], name)
        if body is None:
            raise SystemExit(f"{name} not in GL {zn}:{inner}")
        out[name] = body
    return out


def fetch_row_bg():
    """r7u58: exact crop of JP common2 frame item_list_long_bg1.png."""
    import port_gl_units as pgu
    from PIL import Image

    with zipfile.ZipFile(JP_BASE_APK) as z:
        raw = z.read("assets/cpk/common.cpk")
    _h, members, _b = pgu.read_cpk(raw)
    by_path = {}
    for m in members:
        body = m["body"]
        try:
            body = pgu.crilayla_decompress(body)
        except Exception:
            pass
        by_path[f"{m['dir']}/{m['name']}"] = body
    plist = plistlib.loads(by_path["image/ui/common/common2.plist"])
    frame = plist["frames"]["item_list_long_bg1.png"]
    rect = [int(v) for v in re.findall(r"-?\d+", frame["textureRect"])]
    assert len(rect) == 4 and rect[2:] == [480, 32], frame
    img = Image.open(io.BytesIO(by_path["image/ui/common/common2.png"])).convert("RGBA")
    crop = img.crop((rect[0], rect[1], rect[0] + rect[2], rect[1] + rect[3]))
    assert crop.size == (480, 32)
    out = io.BytesIO()
    crop.save(out, format="PNG")
    return out.getvalue()


def fetch_ability_icons():
    """r7u63: Morale Action skill icons from GL sd/item Ver0_item1.cpk."""
    zn, inner = ABILITY_ICON_SRC
    with zipfile.ZipFile(GL_RELEASE / zn) as z:
        raw = z.read(inner)
    out = {}
    for name in ABILITY_ICON_NAMES:
        body = _member_body(raw, name)
        if body is None:
            raise SystemExit(f"{name} not in GL {zn}:{inner}")
        out[name] = body
    return out


def fetch_button_item1():
    """r7u63: exact crop of JP common.plist frame button_item1.png (306x108)."""
    from PIL import Image

    with zipfile.ZipFile(JP_BASE_APK) as z:
        raw = z.read("assets/cpk/common.cpk")
    _h, members, _b = pgu.read_cpk(raw)
    by_path = {}
    for m in members:
        body = m["body"]
        try:
            body = pgu.crilayla_decompress(body)
        except Exception:
            pass
        by_path[f"{m['dir']}/{m['name']}"] = body
    plist = plistlib.loads(by_path["image/ui/common/common.plist"])
    frame = plist["frames"]["button_item1.png"]
    rect = [int(v) for v in re.findall(r"-?\d+", frame["textureRect"])]
    assert len(rect) == 4 and rect[2:] == [306, 108], frame
    img = Image.open(io.BytesIO(by_path["image/ui/common/common.png"])).convert("RGBA")
    crop = img.crop((rect[0], rect[1], rect[0] + rect[2], rect[1] + rect[3]))
    assert crop.size == (306, 108)
    out = io.BytesIO()
    crop.save(out, format="PNG")
    return out.getvalue()


def fetch_extra_layouts():
    """Load extra/override layout CSVs from extra_layouts/ (falling back to GL zip for result layouts)."""
    out = {}
    if EXTRA_LAYOUTS_DIR.is_dir():
        for p in sorted(EXTRA_LAYOUTS_DIR.rglob("*")):
            if not p.is_file():
                continue
            rel_dir = p.parent.relative_to(EXTRA_LAYOUTS_DIR).as_posix()
            if rel_dir == ".":
                rel_dir = ""
            out[(rel_dir, p.name)] = p.read_bytes()
    missing = [(d, n) for d, n in RESULT_LAYOUT_FILES if (d, n) not in out]
    if missing:
        zn, inner = RESULT_LAYOUT_SRC
        with zipfile.ZipFile(GL_RELEASE / zn) as z:
            raw = z.read(inner)
        want = set(missing)
        _h, members, _b = pgu.read_cpk(raw, lambda n, d: (d, n) in want)
        for m in members:
            body = m["body"]
            try:
                body = pgu.crilayla_decompress(body)
            except Exception:
                pass
            out[(m["dir"], m["name"])] = body
        still = [k for k in missing if k not in out]
        if still:
            raise SystemExit(f"extra layouts missing in GL {zn}:{inner}: {still}")
    return out


def main():
    dry = "--dry-run" in sys.argv
    icons = fetch_icons()
    icons["item_list_long_bg1.png"] = fetch_row_bg()
    print("row bg item_list_long_bg1.png: crop of JP common2 frame")
    icons.update(fetch_ability_icons())
    icons["button_item1.png"] = fetch_button_item1()
    print("morale icons + button_item1.png: 13 ability icons + JP common crop")
    entries = {("", name): body for name, body in icons.items()}
    extra_layouts = fetch_extra_layouts()
    entries.update(extra_layouts)
    for (rel_dir, name) in sorted(entries):
        b = entries[(rel_dir, name)]
        label = f"{rel_dir}/{name}" if rel_dir else name
        kind = "layout" if rel_dir else "icon"
        print(f"{kind} {label}: {len(b)} bytes sha256={hashlib.sha256(b).hexdigest()[:16]}")
    _h, members, _b = pgu.read_cpk(OUT_CPK.read_bytes())
    files = [(m["dir"], m["name"], m["body"], m["extract_size"]) for m in members]
    have = {(d, n): b for d, n, b, _e in files}
    added = replaced = kept = 0
    for key, body in entries.items():
        if key in have:
            old = have[key]
            try:
                old = pgu.crilayla_decompress(old)
            except Exception:
                pass
            if old == body:
                kept += 1
                continue
            files = [f for f in files if (f[0], f[1]) != key]
            replaced += 1
        else:
            added += 1
        files.append((key[0], key[1], body, len(body)))
    print(f"existing members={len(members)} added={added} replaced={replaced} kept={kept}")
    cpk = pgu.build_cpk(files)
    print(f"rebuilt cpk: {len(cpk)} bytes sha256={hashlib.sha256(cpk).hexdigest()}")
    if dry:
        print("dry-run: not writing", OUT_CPK)
        return
    OUT_CPK.write_bytes(cpk)
    # verify TOC roundtrip and that every entry is present with exact bytes
    _h2, ms2, _b2 = pgu.read_cpk(OUT_CPK.read_bytes())
    by_key = {(m["dir"], m["name"]): m["body"] for m in ms2}
    missing = [k for k in entries if k not in by_key]
    if missing:
        raise SystemExit(f"entries missing after repack: {missing}")
    for key, want_body in extra_layouts.items():
        got = by_key[key]
        try:
            got = pgu.crilayla_decompress(got)
        except Exception:
            pass
        if got != want_body:
            raise SystemExit(f"layout content mismatch after repack: {key}")
    if len(ms2) != len(files):
        raise SystemExit(f"member count mismatch: toc={len(ms2)} files={len(files)}")
    print(f"wrote {OUT_CPK} members={len(ms2)} verify OK")


if __name__ == "__main__":
    main()
