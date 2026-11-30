#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""JP FFBE 11.0.0 계열 패키지에서 튜토리얼 관련 이미지를 찾아 images_ja/ 로 복사한다.

읽기 전용. 원본 패키지/폴더는 수정하지 않고, 새 파일은 translations/tutorial-ko/ 아래에만 쓴다.

사용:
    python -I translations/tutorial-ko/extract_tutorial_images.py
    python -I translations/tutorial-ko/extract_tutorial_images.py --no-assetpack

결과:
    translations/tutorial-ko/images_ja/...            복사본
    translations/tutorial-ko/images_manifest.csv      src_path,dst_name,width,height,md5,guess_menu_item
"""
import argparse
import csv
import hashlib
import io
import plistlib
import re
import sys
import tarfile
import tempfile
from pathlib import Path

try:
    sys.stdout.reconfigure(encoding="utf-8")
except Exception:
    pass

ROOT = Path(__file__).resolve().parents[2]
OUT = ROOT / "translations" / "tutorial-ko"
IMGDIR = OUT / "images_ja"
MANIFEST = OUT / "images_manifest.csv"

APK_CPK = ROOT / "inputs" / "jp1100" / "base" / "assets" / "cpk"
APK_RESOURCES = APK_CPK / "resources.cpk"
APK_COMMON = APK_CPK / "common.cpk"
CPK_EXTRACT = ROOT / "build" / "out" / "jp_offline" / "engine" / "static" / "cpk_extract"

MODFIX_DL = Path(r"C:\Users\USER\Documents\Projects\ffbe_offline_modfix\downloads")
ASSET_TAR = MODFIX_DL / "ffbe-jp-ldplayer-assetpacks-11.1.2-verified.tar"
JP_ARCHIVE = MODFIX_DL / "ffbejpdata-archive-org"

sys.path.insert(0, str(ROOT / "tools" / "vendor"))
from cricodecs import cpk  # noqa: E402

try:
    from PIL import Image
except Exception:  # pragma: no cover
    Image = None

ROWS = []

# ---------------------------------------------------------------- helpers


def md5(data: bytes) -> str:
    return hashlib.md5(data).hexdigest()


def image_size(data: bytes):
    """PNG/JPEG 바이트에서 (w,h). 그 외/실패는 (0,0)."""
    if Image is not None:
        try:
            with Image.open(io.BytesIO(data)) as im:
                return im.size
        except Exception:
            pass
    if data[:8] == b"\x89PNG\r\n\x1a\n":
        import struct

        w, h = struct.unpack(">II", data[16:24])
        return w, h
    if data[:2] == b"\xff\xd8":
        import struct

        i = 2
        while i < len(data) - 9:
            if data[i] != 0xFF:
                i += 1
                continue
            m = data[i + 1]
            if m in (0xC0, 0xC1, 0xC2):
                h, w = struct.unpack(">HH", data[i + 5:i + 9])
                return w, h
            if m in (0xD8, 0xD9) or 0xD0 <= m <= 0xD7:
                i += 2
                continue
            length = struct.unpack(">H", data[i + 2:i + 4])[0]
            i += 2 + length
    return 0, 0


def add_file(src_label: str, dst_rel: str, data: bytes, guess: str):
    dst = IMGDIR / dst_rel
    dst.parent.mkdir(parents=True, exist_ok=True)
    dst.write_bytes(data)
    w, h = image_size(data)
    ROWS.append(
        {
            "src_path": src_label,
            "dst_name": dst_rel.replace("\\", "/"),
            "width": w,
            "height": h,
            "md5": md5(data),
            "guess_menu_item": guess,
        }
    )


def guess_for(name: str) -> str:
    n = name.lower()
    if "tuto_close" in n:
        return "튜토리얼 닫기 버튼"
    if "tutorial_animation" in n:
        return "오프닝/첫 미션 조작 안내(포인터 애니메이션, 추정)"
    if n.startswith("battle_flickarrow"):
        return "전투 화면(플릭 방향 화살표)"
    if "battle_flick_bg" in n:
        return "전투 화면(플릭 배경)"
    if "battle_flick_defense" in n:
        return "전투 화면(방어 버튼)"
    if "battle_flick_ability" in n:
        return "전투 화면(어빌리티 버튼)"
    if "battle_flick_item" in n:
        return "아이템(전투 아이템 버튼)"
    if "battle_flick_limit" in n:
        return "전투 화면(리미트 버스트 버튼)"
    if "battle_flick_attack" in n:
        return "전투 화면(공격 버튼)"
    if "label_tutorial" in n or n.startswith("tuto_") or "menu_icon_help" in n:
        return "튜토리얼 메뉴(공통 프레임/라벨)"
    if n.startswith("help_"):
        return "튜토리얼/헬프 메뉴(공통 프레임/아이콘)"
    if "virtualpad" in n:
        return "걷는 법(가상 패드, 추정)"
    if n.startswith("map1") or n.startswith("map_icon"):
        return "걷는 법/던전(튜토리얼 맵, 추정)"
    if "gachaeffect" in n or n.startswith("gacha_") or "tutorial" in n and "gacha" in n:
        return "가챠(튜토리얼 연출)"
    if n.startswith("1_01a_01test"):
        return "오프닝/첫 미션(전체 화면 이미지, 추정)"
    return "미분류"


def cpk_load(path_or_bytes):
    if isinstance(path_or_bytes, (bytes, bytearray)):
        return cpk.Cpk.load_bytes(bytes(path_or_bytes), encoding="cp932")
    return cpk.Cpk.load_bytes(Path(path_or_bytes).read_bytes(), encoding="cp932")


def cpk_copy(c: cpk.Cpk, member: str, src_label: str, dst_rel: str, guess=None):
    for info in c.file_infos():
        if info.full_path == member:
            data = c.file_bytes(info.toc_index)
            add_file(src_label, dst_rel, data, guess or guess_for(Path(member).name))
            return True
    print(f"  [missing] {member}")
    return False


# ---------------------------------------------------------------- atlas slicing

ATLAS_TARGETS = [
    (
        APK_RESOURCES,
        "image/ui/menu/menu.plist",
        "image/ui/menu/menu.png",
        lambda n: bool(
            re.search(r"(tuto|help|label_tutorial|icon_help)", n, re.I)
        ),
        "sliced/menu",
        "튜토리얼 메뉴(공통 프레임/라벨)",
    ),
    (
        APK_RESOURCES,
        "image/battle/battle.plist",
        "image/battle/battle.png",
        lambda n: n.lower().startswith("battle_flick"),
        "sliced/battle",
        None,
    ),
]


def slice_atlases():
    if Image is None:
        print("Pillow 없음: 아틀라스 슬라이스 생략")
        return
    for cpkpath, plist_member, png_member, pred, dst_dir, forced_guess in ATLAS_TARGETS:
        c = cpk_load(cpkpath)
        plist_data = png_data = None
        for info in c.file_infos():
            if info.full_path == plist_member:
                plist_data = c.file_bytes(info.toc_index)
            elif info.full_path == png_member:
                png_data = c.file_bytes(info.toc_index)
        if plist_data is None or png_data is None:
            print(f"  [missing atlas] {plist_member} / {png_member}")
            continue
        atlas = Image.open(io.BytesIO(png_data)).convert("RGBA")
        d = plistlib.loads(plist_data)
        for name, f in d["frames"].items():
            if not pred(name):
                continue
            m = re.match(r"\{\{(-?\d+),(-?\d+)\},\{(\d+),(\d+)\}\}", f["textureRect"])
            if not m:
                print(f"  [bad rect] {name}")
                continue
            x, y, w, h = (int(v) for v in m.groups())
            crop = atlas.crop((x, y, x + w, y + h))
            if f.get("textureRotated"):
                crop = crop.transpose(Image.ROTATE_90)
            buf = io.BytesIO()
            crop.save(buf, format="PNG")
            src_label = f"{cpkpath}::{png_member}#{name}"
            add_file(
                src_label,
                f"{dst_dir}/{name}",
                buf.getvalue(),
                forced_guess or guess_for(name),
            )
        print(f"  sliced {plist_member}")


# ---------------------------------------------------------------- sources


def do_apk_resources():
    print("[A] inputs/jp1100/base/assets/cpk/resources.cpk")
    c = cpk_load(APK_RESOURCES)
    src = str(APK_RESOURCES)
    entries = [
        ("image/ui/menu/menu.png", "아틀라스(튜토리얼 목록 프레임/라벨 포함)"),
        ("image/ui/menu/menu.plist", "아틀라스 위치표(menu.png)"),
        ("image/battle/battle.png", "아틀라스(플릭 조작 버튼/화살표 포함)"),
        ("image/battle/battle.plist", "아틀라스 위치표(battle.png)"),
        ("image/ui/virtualpad/virtualpad.png", "걷는 법(가상 패드 아틀라스, 추정)"),
        ("image/ui/virtualpad/virtualpad.plist", "걷는 법(가상 패드 위치표)"),
    ]
    for member, g in entries:
        cpk_copy(
            c,
            member,
            f"{src}::{member}",
            f"apk_resources/{member}",
            g,
        )
    slice_atlases()


def do_assetcpack():
    print(f"[B] assetpack tar: {ASSET_TAR}")
    if not ASSET_TAR.exists():
        print("  없음: 생략")
        return
    with tarfile.open(ASSET_TAR, "r") as tf:
        names = tf.getnames()

        def find(suffix):
            for n in names:
                if n.endswith(suffix):
                    return n
            return None

        targets = [
            ("/assets/uieffect1.cpk", ["tutorial_animation.png", "tutorial_animation.ssbp"], "assetpack_11_1_2/uieffect1"),
            # tuto.cpk 는 user_string=CRI_CFATTR 로 암호화되어 있어(cricodecs가 복호화 못 함)
            # tuto_close_btn.png 한 장뿐이므로 제외한다. SOURCES.md 참고.
        ]
        tmpdir = Path(tempfile.mkdtemp(prefix="tuto_cpk_"))
        try:
            for suffix, members, dst_dir in targets:
                member = find(suffix)
                if not member:
                    print(f"  [missing tar member] {suffix}")
                    continue
                fobj = tf.extractfile(member)
                if fobj is None:
                    continue
                cbytes = fobj.read()
                c = cpk_load(cbytes)
                for name in members:
                    cpk_copy(
                        c,
                        name,
                        f"{ASSET_TAR}::{member}::{name}",
                        f"{dst_dir}/{name}",
                    )
        finally:
            try:
                for p in tmpdir.iterdir():
                    p.unlink()
                tmpdir.rmdir()
            except Exception:
                pass


def do_archive_mission():
    print("[C] ffbejpdata-archive-org 1110101xx.cpk (오프닝/첫 미션)")
    if not JP_ARCHIVE.exists():
        print("  없음: 생략")
        return
    picks = {
        "111010100.cpk": ["1_01a_01test.PNG", "map_icon_1110101.png"],
    }
    for cpkname, members in picks.items():
        p = JP_ARCHIVE / cpkname
        if not p.exists():
            continue
        c = cpk_load(p)
        for name in members:
            cpk_copy(
                c,
                name,
                f"{p}::{name}",
                f"mission_{cpkname[:-4]}/{name}",
            )


def do_cpk_extract():
    print("[D] build/out/jp_offline/engine/static/cpk_extract")
    if not CPK_EXTRACT.exists():
        print("  없음: 생략")
        return
    for rel in [
        "common_lang/area/Ver5_area1_common_tutorial",
        "common_lang/gacha/Ver12_gachaeffect1_common_tutorial",
    ]:
        d = CPK_EXTRACT / rel
        if not d.exists():
            print(f"  [missing] {rel}")
            continue
        for p in sorted(d.iterdir()):
            if not p.is_file():
                continue
            add_file(
                str(p),
                f"cpk_extract/{rel}/{p.name}",
                p.read_bytes(),
                guess_for(p.name),
            )


def write_manifest():
    IMGDIR.mkdir(parents=True, exist_ok=True)
    ROWS.sort(key=lambda r: r["dst_name"])
    with MANIFEST.open("w", encoding="utf-8", newline="") as f:
        w = csv.DictWriter(
            f, fieldnames=["src_path", "dst_name", "width", "height", "md5", "guess_menu_item"]
        )
        w.writeheader()
        w.writerows(ROWS)
    print(f"manifest: {MANIFEST} ({len(ROWS)} rows)")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--no-assetpack", action="store_true", help="6.6GB tar 스캔 건너뛰기")
    ap.add_argument("--no-archive", action="store_true", help="ffbejpdata 아카이브 건너뛰기")
    args = ap.parse_args()

    IMGDIR.mkdir(parents=True, exist_ok=True)
    do_apk_resources()
    if not args.no_assetpack:
        do_assetcpack()
    if not args.no_archive:
        do_archive_mission()
    do_cpk_extract()
    write_manifest()
    by_guess = {}
    for r in ROWS:
        by_guess[r["guess_menu_item"]] = by_guess.get(r["guess_menu_item"], 0) + 1
    print("guess_menu_item 별 건수:")
    for k, v in sorted(by_guess.items(), key=lambda kv: -kv[1]):
        print(f"  {v:3d}  {k}")


if __name__ == "__main__":
    main()
