# -*- coding: utf-8 -*-
"""GL 공식 배너(로컬 아카이브)로 미매칭 가챠 자식을 1:1 자동 매칭한다.

규칙:
- confirmed == True 항목과 이미 매칭된 항목의 selected는 절대 덮어쓰지 않는다.
- needs_manual 이거나 selected 가 비어있는 자식만 primary 배너로 채운다.
- 이미 selected 가 있는 자식은 후보(alternatives)만 추가한다 (99500902 등).
- 후보 스트립에 같은 자식의 다른 GL 공식 배너를 alternatives 로 함께 넣는다.
- 매칭에 쓴 배너들의 한국어 라벨을 banner_labels_ko.json 에 추가한다 (기존 라벨 유지).

실행: python -I -X utf8 build/apply_gl_official_banners.py
"""
import json
import os
import threading
from pathlib import Path

try:
    from PIL import Image
except Exception:
    Image = None

BUILD = Path(__file__).resolve().parent
ART = BUILD / "out" / "jp_offline" / "engine" / "static" / "gacha_community" / "art"
FINAL = BUILD / "gacha_2tier_art_final.json"
LABELS_PATH = BUILD / "out" / "banner_labels_ko.json"
FUNDAMENTAL = BUILD.parent / "translations" / "banners-ko" / "gl_events_ko" / "Banner-Fundamental_Forces.png"

# 파일명 -> (label_ko, group_ko)
LABELS = {
    "Gacha-NV AkstarCleome.png": ("마인 피나&솔 / 엑스타&클레오메", "주년 스토리 I - 재림의 제전 II"),
    "Gacha-Akstar.png": ("아크스타", "주년 스토리 I - 재림의 제전 II"),
    "Gacha-Thunder Sakura.png": ("작은 번개 사쿠라", "환수 공명 II"),
    "Gacha-Sea Nichol.png": ("해왕 니콜", "환수 공명 II"),
    "Gacha-Delta Sakura.png": ("사쿠라", "환수 공명 II"),
    "Gacha-FFBE-Blossom Sage Sakura.png": ("사쿠라", "환수 공명 II"),
    "Gacha-BB Olive.png": ("해변의 발파공 올리브", "수영복·여름 스페셜 II"),
    "Gacha-Summer Fina & Lid.png": ("여름의 피나&리드", "수영복·여름 스페셜 II"),
    "Gacha-Final Fantasy Brave Exvius-Summer.png": ("여름 시즌 배너", "수영복·여름 스페셜 II"),
    "Gacha-Agent Olive.png": ("첩보 요원 올리브", "수영복·여름 스페셜 II"),
    "Gacha-FM Karten.png": ("만월의 카튼", "할로윈 스페셜 II"),
    "Gacha-ET Lilith.png": ("우아한 유혹자 릴리스", "할로윈 스페셜 II"),
    "Gacha-Halloween21.png": ("할로윈 2021", "할로윈 스페셜"),
    "Gacha-Halloween-Grim Lord Sakura.png": ("그림로드 사쿠라", "할로윈 스페셜 II"),
    "Gacha-Ibara.png": ("이바라", "할로윈 스페셜 I"),
    "Gacha-BoV Ibara.png": ("이바라", "할로윈 스페셜 I"),
    "Gacha-DB Chow.png": ("신수 챠우", "설날·춘절 스페셜 I"),
    "Gacha-GU Chow.png": ("명계의 수호자 챠우", "설날·춘절 스페셜 I"),
    "Gacha-LNY Cleome.png": ("설날 축제 클레오메", "설날·춘절 스페셜 I"),
    "Gacha-Celebrating Lunar New Year.png": ("설날·춘절 축하 배너", "설날·춘절 스페셜 I"),
    "Gacha-Noppy.png": ("노피", "GL 오리지널 I - 프리커서 & 팬페스타 I"),
    "Gacha-Reberta & Ignitos.png": ("리베르타&이그니토", "GL 오리지널 I - 프리커서 & 팬페스타 III"),
    "Gacha-Frostblade Fryevia.png": ("서리검 프레이비아", "GL 오리지널 I - 프리커서 & 팬페스타 III"),
    "Gacha-Wylk.png": ("빌크", "GL 오리지널 I - 프리커서 & 팬페스타 III"),
    "Gacha-PSylvie.png": ("팔라딘 실비", "GL 오리지널 I - 프리커서 & 팬페스타 IV"),
    "Gacha-SamChizuru.png": ("사무라이 치즈루", "GL 오리지널 I - 프리커서 & 팬페스타 IV"),
    "Gacha-SM Tsukiko.png": ("무녀 츠키코", "GL 오리지널 I - 프리커서 & 팬페스타 IV"),
    "Gacha-WoM Malphasie.png": ("한밤의 날개 멜파지", "GL 오리지널 I - 프리커서 & 팬페스타 V"),
    "Gacha-Beryl.png": ("지난 겨울의 유령 베릴", "GL 오리지널 I - 프리커서 & 팬페스타 V"),
    "Gacha-FFBE-Malphasie.png": ("멜파지", "GL 오리지널 I - 프리커서 & 팬페스타 V"),
    "Gacha-Esther.png": ("블레이드 브레이커 에스더", "GL 오리지널 I - 프리커서 & 팬페스타 VI"),
    "Gacha-SS Esther.png": ("폭풍 추적자 에스더", "GL 오리지널 I - 프리커서 & 팬페스타 VI"),
    "Gacha-NV Kaktiria.png": ("칵티리아", "GL 오리지널 I - 프리커서 & 팬페스타 II"),
    "Gacha-NV King Behemy.png": ("킹 베헤미", "GL 오리지널 I - 프리커서 & 팬페스타 II"),
    "Gacha-ER Elena.png": ("성광의 엘레나", "GL 오리지널 II - 이계의 결전 II"),
    "Gacha-NV Melia.png": ("멜리아", "GL 오리지널 II - 이계의 결전 II"),
    "Gacha-Yoshikiri.png": ("요시키리", "GL 오리지널 II - 이계의 결전 II"),
    "Gacha-Maeve.png": ("마에브", "GL 오리지널 II - 이계의 결전 IV"),
    "Gacha-Skye.png": ("스카이", "GL 오리지널 II - 이계의 결전 IV"),
    "Gacha-TB Kaito.png": ("해류를 일으키는 자 카이토", "GL 오리지널 II - 이계의 결전 IV"),
    "Banner-Fundamental_Forces.png": ("펀더멘털 포스 / 셀레스트 / 에이스네", "GL 오리지널 II - 이계의 결전 VII"),
    "Gacha-AS Kir.png": ("에이스네 후보 (AS Kir)", "GL 오리지널 II - 이계의 결전 VII"),
    "Gacha-MM Abigail.png": ("천재 기공사 애비게일", "GL 오리지널 II - 이계의 결전 VIII"),
    "Gacha-CI Melissa.png": ("면역의 저주 멜리사", "GL 오리지널 II - 이계의 결전 VIII"),
    "Gacha-RE Nora.png": ("유적 탐험가 노라", "GL 오리지널 II - 이계의 결전 VIII"),
    "Gacha-Louise.png": ("루이즈", "GL 오리지널 II - 이계의 결전 III"),
    "Gacha-Olivera.png": ("올리베라", "GL 오리지널 II - 이계의 결전 III"),
}

# child_id -> (primary 파일명, [후보 파일명...])
# primary=None 이면 selected 를 건드리지 않고 후보만 추가한다.
MATCHES = {
    "99500402": (None, ["Gacha-NV AkstarCleome.png", "Gacha-Akstar.png"]),
    "99500708": ("Gacha-Thunder Sakura.png",
                 ["Gacha-Sea Nichol.png", "Gacha-Delta Sakura.png", "Gacha-FFBE-Blossom Sage Sakura.png"]),
    "99500802": ("Gacha-BB Olive.png",
                 ["Gacha-Summer Fina & Lid.png", "Gacha-Final Fantasy Brave Exvius-Summer.png"]),
    "99500902": (None, ["Gacha-Ibara.png", "Gacha-BoV Ibara.png", "Gacha-Halloween21.png"]),
    "99500903": ("Gacha-FM Karten.png",
                 ["Gacha-ET Lilith.png", "Gacha-Halloween21.png", "Gacha-Halloween-Grim Lord Sakura.png"]),
    "99501002": ("Gacha-DB Chow.png",
                 ["Gacha-GU Chow.png", "Gacha-LNY Cleome.png", "Gacha-Celebrating Lunar New Year.png"]),
    "99501101": ("Gacha-Noppy.png",
                 ["Gacha-Reberta & Ignitos.png", "Gacha-PSylvie.png"]),
    "99501102": (None, ["Gacha-NV Kaktiria.png", "Gacha-NV King Behemy.png", "Gacha-SS Esther.png"]),
    "99501103": ("Gacha-Reberta & Ignitos.png",
                 ["Gacha-Frostblade Fryevia.png", "Gacha-Wylk.png"]),
    "99501104": ("Gacha-PSylvie.png",
                 ["Gacha-SamChizuru.png", "Gacha-SM Tsukiko.png"]),
    "99501105": ("Gacha-WoM Malphasie.png",
                 ["Gacha-Beryl.png", "Gacha-FFBE-Malphasie.png"]),
    "99501106": ("Gacha-Esther.png",
                 ["Gacha-SS Esther.png", "Gacha-Agent Olive.png"]),
    "99501202": ("Gacha-ER Elena.png",
                 ["Gacha-NV Melia.png", "Gacha-Yoshikiri.png"]),
    "99501203": (None, ["Gacha-Louise.png", "Gacha-Skye.png", "Gacha-Olivera.png"]),
    "99501204": ("Gacha-Maeve.png",
                 ["Gacha-Skye.png", "Gacha-TB Kaito.png"]),
    "99501207": ("Banner-Fundamental_Forces.png",
                 ["Gacha-AS Kir.png", "Gacha-Yoshikiri.png"]),
    "99501208": ("Gacha-MM Abigail.png",
                 ["Gacha-CI Melissa.png", "Gacha-RE Nora.png"]),
}


def load_json(path):
    return json.loads(Path(path).read_text(encoding="utf-8"))


def atomic_write_json(path, data):
    path = Path(path)
    tmp = path.with_suffix(path.suffix + f".tmp{os.getpid()}-{threading.get_ident()}")
    tmp.write_text(json.dumps(data, ensure_ascii=False, indent=1), encoding="utf-8")
    os.replace(tmp, path)


def norm_key(p):
    return str(p or "").replace("/", "\\").lower()


def image_size(path):
    if Image is None:
        return None, None
    try:
        with Image.open(path) as im:
            return im.size
    except Exception:
        return None, None


def resolve(filename):
    """파일명 -> 실제 경로. Fundamental Forces는 gl_events_ko 우선, 나머지는 art/ (대소문자 무시)."""
    if filename == "Banner-Fundamental_Forces.png" and FUNDAMENTAL.exists():
        return FUNDAMENTAL
    for p in ART.iterdir():
        if p.is_file() and p.name.lower() == filename.lower():
            return p
    return None


def cand_dict(filename):
    p = resolve(filename)
    if p is None:
        return None
    w, h = image_size(p)
    label_ko, group_ko = LABELS.get(p.name, ("", ""))
    return {
        "path": str(p),
        "filename": p.name,
        "w": w,
        "h": h,
        "date": "",
        "work_tag": "GL_EVENT" if p.name == "Banner-Fundamental_Forces.png" else "GL_OFFICIAL",
        "is_pickup": None,
        "label_ko": label_ko,
        "group_ko": group_ko,
        "is_promo": False,
        "source": "gl_official",
    }


def add_alternatives(banner, filenames, skip_keys):
    alts = list(banner.get("alternatives") or [])
    have = {norm_key(a.get("path")) for a in alts}
    added = 0
    for fn in filenames:
        d = cand_dict(fn)
        if d is None:
            print(f"  [누락] 파일 없음: {fn}")
            continue
        k = norm_key(d["path"])
        if k in have or k in skip_keys:
            continue
        alts.append(d)
        have.add(k)
        added += 1
    banner["alternatives"] = alts[:6]
    return added


def main():
    data = load_json(FINAL)
    banners = data.get("banners", [])
    by_child = {str(b.get("child_id")): b for b in banners}
    used_by = {}
    for b in banners:
        sel = b.get("selected")
        if isinstance(sel, dict) and sel.get("path"):
            used_by.setdefault(norm_key(sel["path"]), str(b.get("child_id")))

    matched, alt_only, skipped = [], [], []
    for cid, (primary, cand_fns) in MATCHES.items():
        b = by_child.get(cid)
        if b is None:
            skipped.append((cid, "자식 없음"))
            continue
        sel = b.get("selected")
        sel_key = norm_key(sel.get("path")) if isinstance(sel, dict) else ""
        can_primary = (
            primary is not None
            and not b.get("confirmed")
            and (b.get("needs_manual") or not sel)
        )
        if can_primary:
            d = cand_dict(primary)
            if d is None:
                skipped.append((cid, f"primary 파일 없음: {primary}"))
                continue
            owner = used_by.get(norm_key(d["path"]))
            if owner is not None and owner != cid:
                skipped.append((cid, f"primary 중복(1:1): {d['filename']} already selected by {owner}"))
                continue
            b["selected"] = d
            b["selected_image"] = d["path"]
            b["needs_manual"] = False
            b["manual_selected"] = False
            b["match_type"] = "gl_official_art"
            used_by[norm_key(d["path"])] = cid
            n = add_alternatives(b, cand_fns, {norm_key(d["path"])})
            matched.append((cid, d["filename"], n))
        else:
            # confirmed / 이미 매칭됨: selected 유지, 후보만 추가
            files = ([primary] if primary else []) + list(cand_fns)
            n = add_alternatives(b, files, {sel_key} if sel_key else set())
            alt_only.append((cid, n))
            if b.get("confirmed"):
                print(f"  [confirmed 유지] {cid} selected 덮어쓰지 않음, 후보 {n}개 추가")
    # 라벨 추가 (기존 라벨이 있으면 유지)
    labels = load_json(LABELS_PATH) if LABELS_PATH.exists() else {}
    label_added = 0
    for fn, (label_ko, group_ko) in LABELS.items():
        p = resolve(fn)
        if p is None:
            continue
        cur = labels.get(p.name)
        if cur and cur.get("label_ko"):
            continue
        entry = dict(cur or {})
        entry.update({"label_ko": label_ko, "group_ko": group_ko, "is_promo": False,
                      "path": str(p)})
        labels[p.name] = entry
        label_added += 1
    atomic_write_json(LABELS_PATH, labels)
    atomic_write_json(FINAL, data)

    total = len(banners)
    done = sum(1 for b in banners if b.get("selected"))
    remaining = [(str(b.get("child_id")), b.get("name")) for b in banners
                 if b.get("needs_manual") or not b.get("selected")]
    print(f"신규 매칭 {len(matched)}개:")
    for cid, fn, n in matched:
        print(f"  {cid} -> {fn} (후보 {n}개)")
    print(f"후보만 추가 {len(alt_only)}개: {alt_only}")
    for cid, why in skipped:
        print(f"  [건너뜀] {cid}: {why}")
    print(f"label_ko 추가 {label_added}개 -> {LABELS_PATH.name}")
    print(f"전체 {total}개 중 매칭 완료 {done}개, 남은 미선택 {len(remaining)}개")
    for cid, name in remaining:
        print(f"  미선택 {cid} {name}")


if __name__ == "__main__":
    main()
