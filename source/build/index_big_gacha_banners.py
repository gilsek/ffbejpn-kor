# -*- coding: utf-8 -*-
"""640x320 이상 큰 공식 메인(픽업) 배너 전용 인덱스를 만든다.

스캔:
  - inputs/discord/...json_Files/gacha/ (JP 덤프)
  - translations/banners-ko/gacha_ko/*_list.png (기존 한국어 배너)
필터:
  - PIL 실측 w>=600 and h>=280 만 포함 (640x170 띠 배너 원천 제외)
  - 비픽업 노이즈 파일명 토큰(교환소·왕관·박스·티켓·조각·시련·아레나 등) 100% 제외
  - 스텝업 단계 표가 그려진 배너 파일명 토큰(step/stepup/lap 등) 전면 제외
  - 픽업/복각/페스/메인 _top 성격만 남긴다 (is_pickup)
출력: build/out/big_banners_640x320_index.json
실행: python -I -X utf8 build/index_big_gacha_banners.py
gacha_authored.json은 수정하지 않는다.
"""
import json
import os
import re
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
DISCORD_DIR = ROOT / "inputs/discord/_r_FFBraveExvius - FFBE-Japan - data_assets_dump [705109657517031591].json_Files/gacha"
KO_DIR = ROOT / "translations/banners-ko/gacha_ko"
OUT = ROOT / "build/out/big_banners_640x320_index.json"

NOISE_TOKENS = [
    "_top_last", "exchange", "crown", "box", "ticket", "kakera", "piece",
    "trial", "rankup", "arena", "monday", "comeback", "beginner", "quartz",
    "item_top", "medal", "select_top", "shop",
    # 비픽업 덤프류 보강 (등 항목): 무료 일일·확인창·일일 무료
    "free_daily", "daily_free", "confirm",
    # 스텝업 단계 표 배너 전면 제외 (step 변형 전부 + lap)
    "stepup", "step_up", "step_", "_step",
    "step1", "step2", "step3", "step4", "step5",
    "step6", "step7", "step8", "step9",
    "9step", "7step", "5step", "3step", "4step", "6step", "lap",
    "step",
]

PICKUP_HINTS = ["pickup", "premium", "fes", "summonfes",
                "reprint", "revival", "rerun", "reissue", "_top", "top-"]

# 한국어 부모 배너 파일명(숫자ID_list.png)의 작품 태그
KO_WORK = {
    "99210004": "FF4", "99210005": "FF5", "99210006": "FF6", "99210007": "FF7",
    "99210008": "FF8", "99210009": "FF9", "99210010": "FF10",
    "99210012": "FF12", "99210013": "FF13", "99210015": "FF15",
    "99211010": "WOTV", "99920037": "DAI", "99920039": "ROTO",
    "99920012": "SEIKEN", "99920024": "XENO",
}


def work_tag(filename: str, low: str) -> str:
    stem = os.path.splitext(filename)[0]
    # 한국어 부모 배너: 앞 숫자 ID로 판정
    m = re.match(r"^(\d{8})_list$", stem)
    if m:
        pid = m.group(1)
        if pid in KO_WORK:
            return KO_WORK[pid]
        return "FFBE" if pid.startswith("991") else "OTHER"
    s = low
    # 콜라보/특수 작품 우선 (ffbe 부분문자열 오판 방지)
    if re.search(r"(wotv|phantomwar|gen_ei|幻影|vinera|mont|jayden)", s):
        return "WOTV"
    if re.search(r"(dai_|_dai|daimao|daimaou|dragonquest.*dai|dq_dai|dai_pickup|dai_top)", s):
        return "DAI"
    if re.search(r"(roto|rot_|_roto|lotto|dq_rot|roto_no)", s):
        return "ROTO"
    if re.search(r"(seiken|mana_|_mana|sd2|sd3|trialsof|lom_|_lom)", s):
        return "SEIKEN"
    if re.search(r"(xeno|gear_)", s) or "xenogears" in s:
        return "XENO"
    # FF 넘버링: ff7r / ffvii / ff10 등. 긴 로마숫자부터 매칭해 부분 오판 방지
    m = re.search(r"(?<![a-z0-9])ff(xiii|xii|xi|x|ix|viii|vii|vi|v|iv|iii|ii|i)?\s*(r)?(\d{1,2})?(?![a-z0-9])", s)
    # 위 정규식으로는 ff7r 의 7 을 못 잡으므로 숫자형도 함께 검사
    m_num = re.search(r"(?<![a-z0-9])ff(4|5|6|7|8|9|10|11|12|13|15)(r|remake)?(?![0-9])", s)
    roman = {"xiii": "FF13", "xii": "FF12", "xi": "OTHER", "x": "FF10", "ix": "FF9",
             "viii": "FF8", "vii": "FF7", "vi": "FF6", "v": "FF5", "iv": "FF4",
             "iii": "OTHER", "ii": "OTHER", "i": "OTHER"}
    if m_num:
        num = m_num.group(1)
        return {"4": "FF4", "5": "FF5", "6": "FF6", "7": "FF7", "8": "FF8",
                "9": "FF9", "10": "FF10", "12": "FF12", "13": "FF13",
                "15": "FF15"}.get(num, "OTHER")
    if m and m.group(1):
        return roman.get(m.group(1), "OTHER")
    if re.search(r"(?<![a-z0-9])fft(?![a-z0-9])|tactics", s) or "ff0" in s or "type0" in s:
        return "OTHER"
    if "ffbe" in s:
        return "FFBE"
    if re.search(r"dragonquest|dq_|_dq", s):
        return "OTHER"
    return "OTHER"


def extract_date(low: str):
    m = re.search(r"(20\d{2})(0[1-9]|1[0-2])(0[1-9]|[12]\d|3[01])", low)
    return m.group(0) if m else ""


def is_pickup(low: str, source: str) -> bool:
    if source == "ko":
        return True
    return any(h in low for h in PICKUP_HINTS)


def scan():
    from PIL import Image
    entries = []
    skipped = Counter()
    sources = []
    if DISCORD_DIR.is_dir():
        sources.append(("discord", DISCORD_DIR, ["*.png", "*.jpg", "*.jpeg"]))
    if KO_DIR.is_dir():
        sources.append(("ko", KO_DIR, ["*_list.png"]))

    for source, directory, patterns in sources:
        files = []
        for pat in patterns:
            files.extend(directory.glob(pat))
        for path in sorted(files, key=lambda p: p.name.lower()):
            low = path.name.lower()
            if any(tok in low for tok in NOISE_TOKENS):
                skipped["noise"] += 1
                continue
            try:
                with Image.open(path) as im:
                    w, h = im.size
            except Exception:
                skipped["unreadable"] += 1
                continue
            if not (w >= 600 and h >= 280):
                skipped["small"] += 1
                continue
            pickup = is_pickup(low, source)
            if not pickup:
                skipped["not_pickup"] += 1
                continue
            entries.append({
                "path": str(path),
                "filename": path.name,
                "w": w,
                "h": h,
                "date": extract_date(low),
                "work_tag": work_tag(path.name, low),
                "is_pickup": True,
                "source": source,
            })
    return entries, skipped


def main():
    entries, skipped = scan()
    by_work = Counter(e["work_tag"] for e in entries)
    by_size = Counter(f"{e['w']}x{e['h']}" for e in entries)
    by_source = Counter(e["source"] for e in entries)
    out = {
        "_meta": {
            "total": len(entries),
            "filter": "w>=600 and h>=280, noise+stepup tokens excluded, pickup/main only (640x320 pure pickup)",
            "noise_tokens": NOISE_TOKENS,
            "by_work": dict(sorted(by_work.items())),
            "by_size": dict(by_size.most_common()),
            "by_source": dict(by_source),
            "skipped": dict(skipped),
        },
        "banners": entries,
    }
    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_text(json.dumps(out, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    print(f"OK: {OUT} total={len(entries)}")
    print("by_work:", dict(sorted(by_work.items())))
    print("by_size:", dict(by_size.most_common()))
    print("by_source:", dict(by_source), "skipped:", dict(skipped))


if __name__ == "__main__":
    main()
