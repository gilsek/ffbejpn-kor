#!/usr/bin/env python3

from __future__ import annotations

import plistlib
import sys
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
BUILD_DIR = ROOT / "build"
if str(BUILD_DIR) not in sys.path:
    sys.path.insert(0, str(BUILD_DIR))

import port_gl_units as pgu  

RES_ROOT = ROOT / "build" / "out" / "cow_ref" / "res"
OUT_CPK = ROOT / "build" / "out" / "cow_ref" / "tfa_cow.cpk"

PACK_DIRS = (
    "layout/tfa",
    "image/ui/tfa",
    "image/ui/tfa_boss",  
    "image/ui/quest",     
    "image/ui/common",    
    "font",
    "spritestudio/tfa_animation",
)

FRAME_RENAMES = {
    "campaign_frame_center.png": ("tfa_campaign_frame_center.png",
                                  ("tfa_ext2.plist", "layout_moralepagemission_space.csv",
                                   "layout_expert_gambit.csv", "layout_tfa_self_ranking.csv")),
    "button_item1.png": ("tfa_item1.png", ("tfa_ext2.plist", "layout_expert_gambit.csv")),
    "button_item2.png": ("tfa_item2.png", ("tfa_ext2.plist", "layout_expert_gambit.csv")),
    "button_item_off.png": ("tfa_item_off.png", ("tfa_ext2.plist", "layout_expert_gambit.csv")),
    "middlebutton_label_check.png": ("tfa_mb_label_check.png", ("common_ext2.plist",)),
    "middlebutton_label_cancellation.png": ("tfa_mb_label_cancel.png", ("common_ext2.plist",)),
    "quest_raid_goldhorizontalframe_under.png": ("tfa_score_bonus_frame.png",
                                                 ("quest_ext3.plist", "layout_score_bonus.csv")),
    "quest_nocontinue.png": ("tfa_nocontinue.png", ("quest_ext3.plist",)),
    "quest_cost_bg.png": ("tfa_cost_bg.png", ("quest_ext3.plist",)),
}

SCORE_BG_RENAMES = {
    "campaign_frame_center.png": ("tfa_score_bonus_bg.png",
                                  ("quest_ext3.plist", "layout_score_bonus.csv")),
}

# All 18 EN How-to-Play pages (Ver92_tuto.cpk, res/root): row 90015 =
# tuto1000_1-4 (screen1), 90016 = tuto2000_1-2 (screen4), 90017 =
# tuto3000_1-2 (screen2), 90018 = tuto4000_1-6 + tuto5000_1-4 (morale).
TUTO_NAMES = tuple(
    ["global_tfa_tuto1000_%d.png" % n for n in range(1, 5)]
    + ["global_tfa_tuto2000_%d.png" % n for n in range(1, 3)]
    + ["global_tfa_tuto3000_%d.png" % n for n in range(1, 3)]
    + ["global_tfa_tuto4000_%d.png" % n for n in range(1, 7)]
    + ["global_tfa_tuto5000_%d.png" % n for n in range(1, 5)])
TUTO_SRC_DIR = RES_ROOT / "root"

ICON_NAMES = tuple("ex_gambit_icon_%d.png" % n for n in (1000, 1001, 1002, 1003, 1004, 1005,
                                                        2000, 2001, 2002, 5000,
                                                        93000, 93001, 94000, 97000, 99000))
ICON_SRC = ("exvius-data-003.zip", "native/common_lang/sd/item/Ver141_item1_sg_common.cpk")
ICON_DIR = RES_ROOT / "loose"

# r7u63: 940007 morale cards — 13 unique Morale Action skill icons (GL
# Ver0_item1.cpk) + button_item1.png (JP common.plist 306x108 crop, via
# patch_rewards_cpk.fetch_button_item1). Packed loose at the CPK root.
ABILITY_ICON_NAMES = tuple("ability_%d.png" % n for n in (3, 4, 9, 14, 19, 24, 27, 38, 39, 41, 43, 63, 71))
ABILITY_ICON_SRC = ("exvius-data-003.zip", "native/common_lang/sd/item/Ver0_item1.cpk")

COMMON_EXT2 = ("common_ext2.plist", "common_ext2.png")
COMMON_EXT2_SRC = ("exvius-data-010.zip", "native/en/sd/resources/Ver112_resources_pretutorial.cpk")

BOSS_ANIME_DIR = RES_ROOT / "monster"
BOSS_ANIME_SRC = ("exvius-data-006.zip", "native/common_lang/sd/monster/Ver87_monster_sg_common.cpk")


QUEST_ATLAS = ("quest_ext3.plist", "quest_ext3.png")
EN_ATLAS_DIR = ROOT / "build" / "out" / "cow_ref" / "ui" / "atlas"
EN_LOOSE_DIR = ROOT / "build" / "out" / "cow_ref" / "ui" / "loose"

EXTRA_LAYOUTS_DIR = ROOT / "tools" / "cow_ref" / "extra_layouts"
RESULT_LAYOUT_SRC = ("exvius-data-006.zip",
                     "native/common_lang/sd/resources/Ver172_resources_common_tutorial.cpk")
RESULT_LAYOUT_FILES = (
    ("layout/mission", "layout_mission_result_main_tfa.csv"),
    ("layout/mission", "layout_mission_result_unlock_tfa.csv"),
)

SAMPLE_PATHS = (
    "layout/tfa/layout_tfa_dungeon_640x1136.csv",
    "layout/mission/layout_mission_result_main_tfa.csv",
    "layout/mission/layout_mission_result_unlock_tfa.csv",
    "image/ui/tfa/tfa.plist",
    "image/ui/quest/quest_ext3.plist",
    "image/ui/common/common_ext2.plist",
    "image/ui/common/common_ext2.png",
    "ex_gambit_icon_1000.png",
    "font/morale_gain.fnt",
    "spritestudio/tfa_animation/tfa_animation.ssbp",
)


EN_FRAMES = ("tuto_help_icon1.png", "tuto_help_icon2.png", "tfa_countdownbg.png", "tfa_rule_icon1.png", "tfa_rule_icon2.png")

TFA_PLIST = RES_ROOT / "image" / "ui" / "tfa" / "tfa.plist"


def ensure_en_frames():
    
    sys.path.insert(0, str(ROOT / "tools" / "cow_ref"))
    import add_en_frames  

    add_en_frames.main()
    frames = plistlib.loads(TFA_PLIST.read_bytes())["frames"]
    missing = [n for n in EN_FRAMES if n not in frames]
    if missing:
        raise SystemExit(f"EN frames missing after add_en_frames: {missing}")


IMAGE_KO_DIR = ROOT / "translations" / "ui-ko" / "sprites" / "cow_screen4"
IMAGE_KO_NAMES = (
    "morale_bar_info_text.png", "tfa_best_reward_btn1.png", "tfa_best_reward_btn2.png",
    "tfa_best_reward_btn3.png", "tfa_raid_orb_prple_small.png", "tfa_to_battle_btn1.png",
    "tfa_to_battle_btn2.png", "tfa_to_battle_btn3.png", "tfa_nocontinue.png",
)


def ensure_image_ko():
    missing = [n for n in IMAGE_KO_NAMES if not (IMAGE_KO_DIR / n).is_file()]
    if missing:
        raise SystemExit(
            f"화면4 한글 그림 입력 PNG 없음: {missing}. "
            f"커밋되는 입력 경로 {IMAGE_KO_DIR} 에 넣거나 "
            f"tools/cow_ref/make_cow_image_ko.py 로 재생성하라 "
            f"(build/out/cow_ref/image_ko/orig/ 크롭 전제, build/out 드래프트에는 의존하지 않음).")
    sys.path.insert(0, str(ROOT / "tools" / "cow_ref"))
    import apply_cow_image_ko

    apply_cow_image_ko.main()


def ensure_quest_atlas():
    dst = RES_ROOT / "image" / "ui" / "quest"
    dst.mkdir(parents=True, exist_ok=True)
    for name in QUEST_ATLAS:
        target = dst / name
        if target.is_file():
            continue
        src = EN_ATLAS_DIR / name
        if not src.is_file():
            raise SystemExit(f"EN quest_ext3 atlas missing: {src} (run tools/cow_ref/cowext.py)")
        target.write_bytes(src.read_bytes())


def ensure_tuto_root():
    # EN How-to-Play originals (Ver92_tuto.cpk extraction in res/root) go to
    # the CPK root under their exact pictureInfo names; collect() packs
    # ICON_DIR as root entries. Korean replacements ride the ui_ko swap.
    dst = ICON_DIR
    dst.mkdir(parents=True, exist_ok=True)
    for n in TUTO_NAMES:
        target = dst / n
        src = TUTO_SRC_DIR / n
        if not src.is_file():
            raise SystemExit(f"EN tuto original missing: {src}")
        body = src.read_bytes()
        if target.is_file() and target.read_bytes() == body:
            continue
        target.write_bytes(body)


def ensure_gambit_icons():
    dst = ICON_DIR
    dst.mkdir(parents=True, exist_ok=True)
    missing = [n for n in ICON_NAMES if not (dst / n).is_file()]
    if not missing:
        return
    bodies = {}
    zpath = pgu._GL_RELEASE / ICON_SRC[0]
    if zpath.is_file():
        with zipfile.ZipFile(zpath) as z:
            raw = z.read(ICON_SRC[1])
        _h, members, _b = pgu.read_cpk(raw, lambda n, d: n in missing)
        for m in members:
            try:
                bodies[m["name"]] = pgu.crilayla_decompress(m["body"])
            except Exception:  
                bodies[m["name"]] = m["body"]
    for n in missing:
        if n in bodies:
            (dst / n).write_bytes(bodies[n])
        elif (EN_LOOSE_DIR / n).is_file():
            (dst / n).write_bytes((EN_LOOSE_DIR / n).read_bytes())
    still = [n for n in ICON_NAMES if not (dst / n).is_file()]
    if still:
        raise SystemExit(f"gambit icons missing (GL item cpk {ICON_SRC[1]}): {still}")


def ensure_morale_icons():
    dst = ICON_DIR
    dst.mkdir(parents=True, exist_ok=True)
    missing = [n for n in ABILITY_ICON_NAMES if not (dst / n).is_file()]
    if missing:
        bodies = {}
        zpath = pgu._GL_RELEASE / ABILITY_ICON_SRC[0]
        with zipfile.ZipFile(zpath) as z:
            raw = z.read(ABILITY_ICON_SRC[1])
        _h, members, _b = pgu.read_cpk(raw, lambda n, d: n in missing)
        for m in members:
            try:
                bodies[m["name"]] = pgu.crilayla_decompress(m["body"])
            except Exception:
                bodies[m["name"]] = m["body"]
        for n in missing:
            if n in bodies:
                (dst / n).write_bytes(bodies[n])
        still = [n for n in ABILITY_ICON_NAMES if not (dst / n).is_file()]
        if still:
            raise SystemExit(f"ability icons missing (GL item cpk {ABILITY_ICON_SRC[1]}): {still}")
    if not (dst / "button_item1.png").is_file():
        sys.path.insert(0, str(ROOT / "tools" / "cow_ref"))
        import patch_rewards_cpk

        (dst / "button_item1.png").write_bytes(patch_rewards_cpk.fetch_button_item1())


def boss_anime_ids():
    overlay = ROOT / "build" / "engine_overlay"
    if str(overlay) not in sys.path:
        sys.path.insert(0, str(overlay))
    import jp_cow_ui

    ids = set()
    for rows in jp_cow_ui.BOSS_ANIME_SEASONS.values():
        for row in rows:
            ids.add(int(row[2]))
    return sorted(ids)


def boss_anime_names():
    names = []
    for dict_id in boss_anime_ids():
        names.append(f"monster_anime_{dict_id}.png")
        names.append(f"monster_cgg_{dict_id}.csv")
        names.append(f"monster_idle_cgs_{dict_id}.csv")
    return names


def ensure_boss_anime():
    dst = BOSS_ANIME_DIR
    dst.mkdir(parents=True, exist_ok=True)
    names = boss_anime_names()
    missing = [n for n in names if not (dst / n).is_file()]
    if not missing:
        return names
    zpath = pgu._GL_RELEASE / BOSS_ANIME_SRC[0]
    if not zpath.is_file():
        raise SystemExit(f"GL monster cpk source missing: {zpath}")
    want = set(missing)
    with zipfile.ZipFile(zpath) as z:
        raw = z.read(BOSS_ANIME_SRC[1])
    _h, members, _b = pgu.read_cpk(raw, lambda n, d: n in want)
    for m in members:
        try:
            body = pgu.crilayla_decompress(m["body"])
        except Exception:  
            body = m["body"]
        (dst / m["name"]).write_bytes(body)
    still = [n for n in names if not (dst / n).is_file()]
    if still:
        raise SystemExit(f"boss anime entries missing in {BOSS_ANIME_SRC[1]}: {still[:5]}")
    return names


def ensure_common_ext2():
    dst = RES_ROOT / "image" / "ui" / "common"
    dst.mkdir(parents=True, exist_ok=True)
    missing = [n for n in COMMON_EXT2 if not (dst / n).is_file()]
    if not missing:
        return
    zpath = pgu._GL_RELEASE / COMMON_EXT2_SRC[0]
    if not zpath.is_file():
        raise SystemExit(f"EN common_ext2 source missing: {zpath}")
    with zipfile.ZipFile(zpath) as z:
        raw = z.read(COMMON_EXT2_SRC[1])
    _h, members, _b = pgu.read_cpk(raw, lambda n, d: n in missing)
    for m in members:
        try:
            body = pgu.crilayla_decompress(m["body"])
        except Exception:  
            body = m["body"]
        (dst / m["name"]).write_bytes(body)
    still = [n for n in COMMON_EXT2 if not (dst / n).is_file()]
    if still:
        raise SystemExit(f"common_ext2 missing (EN resources cpk {COMMON_EXT2_SRC[1]}): {still}")


def ensure_extra_layouts():
    missing = [(d, n) for d, n in RESULT_LAYOUT_FILES
               if not (EXTRA_LAYOUTS_DIR / d / n).is_file()]
    if not missing:
        return
    zpath = pgu._GL_RELEASE / RESULT_LAYOUT_SRC[0]
    if not zpath.is_file():
        raise SystemExit(f"GL tutorial cpk source missing: {zpath}")
    want = set(missing)
    with zipfile.ZipFile(zpath) as z:
        raw = z.read(RESULT_LAYOUT_SRC[1])
    _h, members, _b = pgu.read_cpk(raw, lambda n, d: (d, n) in want)
    for m in members:
        body = m["body"]
        try:
            body = pgu.crilayla_decompress(body)
        except Exception:
            pass
        dst = EXTRA_LAYOUTS_DIR / m["dir"] / m["name"]
        dst.parent.mkdir(parents=True, exist_ok=True)
        dst.write_bytes(body)
    still = [(d, n) for d, n in RESULT_LAYOUT_FILES
             if not (EXTRA_LAYOUTS_DIR / d / n).is_file()]
    if still:
        raise SystemExit(f"result layouts missing ({RESULT_LAYOUT_SRC[1]}): {still}")


def collect():
    files = []
    counts = {}
    for rel_dir in PACK_DIRS:
        d = RES_ROOT / rel_dir
        if not d.is_dir():
            raise SystemExit(f"missing resource dir: {d}")
        entries = sorted(p for p in d.iterdir() if p.is_file())
        counts[rel_dir] = len(entries)
        for p in entries:
            body = p.read_bytes()
            for old, (new, owners) in FRAME_RENAMES.items():
                if p.name in owners:
                    body = body.replace(old.encode(), new.encode())
            for old, (new, owners) in SCORE_BG_RENAMES.items():
                if p.name in owners:
                    body = body.replace(old.encode(), new.encode())
            files.append((rel_dir, p.name, body, len(body)))
    if ICON_DIR.is_dir():
        icon_entries = sorted(p for p in ICON_DIR.iterdir() if p.is_file())
        counts["(cpk root)"] = len(icon_entries)
        for p in icon_entries:
            body = p.read_bytes()
            files.append(("", p.name, body, len(body)))
    if BOSS_ANIME_DIR.is_dir():
        from fix_cow_cgg_anchors import normalize_cgg_bytes
        anime_entries = sorted(p for p in BOSS_ANIME_DIR.iterdir() if p.is_file())
        counts["(cpk root monster)"] = len(anime_entries)
        for p in anime_entries:
            body = p.read_bytes()
            if p.name.startswith("monster_cgg_") and p.name.endswith(".csv"):
                gid = p.name[len("monster_cgg_"):-4]
                body, _ = normalize_cgg_bytes(gid, body)
            files.append(("", p.name, body, len(body)))
    if EXTRA_LAYOUTS_DIR.is_dir():
        extra_entries = sorted(p for p in EXTRA_LAYOUTS_DIR.rglob("*") if p.is_file())
        existing_idx = {(f[0], f[1]): i for i, f in enumerate(files)}
        for p in extra_entries:
            rel_dir = p.parent.relative_to(EXTRA_LAYOUTS_DIR).as_posix()
            if rel_dir == ".":
                rel_dir = ""
            body = p.read_bytes()
            key = (rel_dir, p.name)
            if key in existing_idx:
                files[existing_idx[key]] = (rel_dir, p.name, body, len(body))
            else:
                existing_idx[key] = len(files)
                files.append((rel_dir, p.name, body, len(body)))
            counts[f"(extra) {rel_dir}"] = counts.get(f"(extra) {rel_dir}", 0) + 1
    return files, counts


def main():
    ensure_en_frames()
    ensure_quest_atlas()
    ensure_image_ko()
    ensure_common_ext2()
    ensure_extra_layouts()
    ensure_tuto_root()
    ensure_gambit_icons()
    ensure_morale_icons()
    anime_names = ensure_boss_anime()
    files, counts = collect()

    print("source files per dir:")
    for rel_dir, n in counts.items():
        print(f"  {rel_dir}: {n}")
    print(f"total source entries: {len(files)}")

    cpk = pgu.build_cpk(files)
    OUT_CPK.parent.mkdir(parents=True, exist_ok=True)
    OUT_CPK.write_bytes(cpk)
    print(f"wrote {OUT_CPK} ({len(cpk)} bytes)")

    names = pgu.cpk_toc_names(OUT_CPK)
    print(f"cpk_toc_names entry count: {len(names)}")
    if len(names) != len(files):
        raise SystemExit(f"entry count mismatch: toc={len(names)} source={len(files)}")

    _header, members, _base = pgu.read_cpk(OUT_CPK.read_bytes())
    full = {f"{m['dir']}/{m['name']}" if m["dir"] else m["name"] for m in members}
    print(f"full-path entry count: {len(full)}")
    missing = [p for p in SAMPLE_PATHS if p not in full]
    for p in SAMPLE_PATHS:
        print(f"  sample {'OK ' if p in full else 'MISSING'} {p}")
    if missing:
        raise SystemExit(f"missing sample paths: {missing}")

    missing_names = [n for _, n, _, _ in files if n not in names]
    if missing_names:
        raise SystemExit(f"missing file names in toc: {missing_names[:5]}")

    packed = next(m["body"] for m in members if m["dir"] == "image/ui/tfa" and m["name"] == "tfa.plist")
    try:
        packed = pgu.crilayla_decompress(packed)
    except Exception:  
        pass
    packed_frames = plistlib.loads(packed)["frames"]
    for n in EN_FRAMES:
        print(f"  en frame {'OK ' if n in packed_frames else 'MISSING'} {n}")
    missing_en = [n for n in EN_FRAMES if n not in packed_frames]
    if missing_en:
        raise SystemExit(f"EN frames missing in packed tfa.plist: {missing_en}")

    print("verify: OK")

    want = [f"image/ui/quest/{n}" for n in QUEST_ATLAS] + list(ICON_NAMES) + \
        [f"image/ui/common/{n}" for n in COMMON_EXT2] + list(TUTO_NAMES) + \
        list(ABILITY_ICON_NAMES) + ["button_item1.png"]
    gone = [p for p in want if p not in full]
    for p in want:
        print(f"  cow art {'OK ' if p in full else 'MISSING'} {p}")
    if gone:
        raise SystemExit(f"missing CoW art paths: {gone}")

    anime_gone = [n for n in anime_names if n not in full]
    print(f"  boss anime entries {'OK' if not anime_gone else 'MISSING'} {len(anime_names) - len(anime_gone)}"
          f"/{len(anime_names)}")
    if anime_gone:
        raise SystemExit(f"missing boss anime paths: {anime_gone[:5]}")

    packed_plists = {}
    for m in members:
        if m["name"] in ("tfa_ext2.plist", "common_ext2.plist", "quest_ext3.plist") and m["name"] not in packed_plists:
            body = m["body"]
            try:
                body = pgu.crilayla_decompress(body)
            except Exception:  
                pass
            packed_plists[m["name"]] = plistlib.loads(body)["frames"]

    def _frame_wh(frame_entry):
        inner = frame_entry["frame"].strip("{}")
        _origin, size = inner.split("},{")
        w, h = (int(v) for v in size.strip("{}").split(","))
        return w, h

    for old, (new, owners) in FRAME_RENAMES.items():
        for owner in (o for o in owners if o.endswith(".plist")):
            src_dir = {"tfa_ext2.plist": "tfa", "quest_ext3.plist": "quest"}.get(owner, "common")
            src_frames = plistlib.loads((RES_ROOT / "image" / "ui" / src_dir / owner).read_bytes())["frames"]
            if old not in src_frames:
                continue  
            frames = packed_plists[owner]
            ok = old not in frames and new in frames
            print(f"  frame rename {'OK ' if ok else 'BAD'} {owner}: {old} -> {new}")
            if not ok:
                raise SystemExit(f"frame not renamed in packed {owner}: {old}")
            w, h = _frame_wh(frames[new])
            if "label" in new and (w < 32 or h < 16):
                raise SystemExit(f"renamed frame has no label art: {owner}:{new} = {w}x{h}")

    for old, (new, owners) in FRAME_RENAMES.items():
        for owner in (o for o in owners if o.endswith(".csv")):
            src_path = RES_ROOT / "layout" / "tfa" / owner
            if not src_path.is_file() or old.encode() not in src_path.read_bytes():
                continue
            csv_body = next(m["body"] for m in members
                            if m["dir"] == "layout/tfa" and m["name"] == owner)
            try:
                csv_body = pgu.crilayla_decompress(csv_body)
            except Exception:  
                pass
            if new.encode() not in csv_body or old.encode() in csv_body.replace(new.encode(), b""):
                raise SystemExit(f"{old} -> {new} not applied to packed {owner}")
    print("verify: CoW art OK")



if __name__ == "__main__":
    main()
