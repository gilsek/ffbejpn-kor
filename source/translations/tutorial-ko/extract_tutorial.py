#!/usr/bin/env python3
# -*- coding: utf-8 -*-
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
    r"^(?:MENUTUTO.*"
    r"|MENU_TUTO_NOTHING"
    r"|DOWNLOAD_CONF_MSG_TUTO"
    r"|MENUTOP_SYSTEM_HELP"
    r"|MENUHELP)$"
)


def main():
    rows = []
    with SRC.open(encoding="utf-8-sig", newline="") as f:
        r = csv.reader(f)
        next(r)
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
