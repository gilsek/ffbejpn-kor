#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""JP CPK UI 텍스트에서 튜토리얼 메뉴 관련 키만 뽑아 tutorial_ja.csv를 만든다.

주의: 2026-11-17 방향 변경으로 '튜토리얼 안내 본문'은 이미지(웹 헬프/전투 연출)로
확인되어 이 스크립트는 메뉴 제목만 다룬다. 본문 추출은 extract_tutorial_images.py.

입력: build/out/cpk_text_text_ja.csv (key,ja,)
출력: translations/tutorial-ko/tutorial_ja.csv (source,key,speaker,ja, UTF-8 BOM 없음)
"""
import csv
import re
import sys
from pathlib import Path

try:
    sys.stdout.reconfigure(encoding="utf-8")
except Exception:
    pass

ROOT = Path(__file__).resolve().parents[2]
SRC = ROOT / "build" / "out" / "cpk_text_text_ja.csv"
OUT = ROOT / "translations" / "tutorial-ko" / "tutorial_ja.csv"

PATTERN = re.compile(
    r"^(?:MENUTUTO.*"      # MENUTUTO, MENUTUTO_* 13+1개
    r"|MENU_TUTO_NOTHING"
    r"|DOWNLOAD_CONF_MSG_TUTO"
    r"|MENUTOP_SYSTEM_HELP"
    r"|MENUHELP)$"
)


def main():
    rows = []
    with SRC.open(encoding="utf-8-sig", newline="") as f:
        r = csv.reader(f)
        next(r)  # header: key,ja,
        for row in r:
            if row and PATTERN.match(row[0]):
                ja = row[1] if len(row) > 1 else ""
                rows.append((row[0], ja))
    rows.sort(key=lambda kv: kv[0])
    OUT.parent.mkdir(parents=True, exist_ok=True)
    with OUT.open("w", encoding="utf-8", newline="") as f:
        w = csv.writer(f)
        w.writerow(["source", "key", "speaker", "ja"])
        for key, ja in rows:
            w.writerow(["cpk_text_ja", key, "", ja])
    print(f"wrote {OUT} ({len(rows)} rows)")


if __name__ == "__main__":
    main()
