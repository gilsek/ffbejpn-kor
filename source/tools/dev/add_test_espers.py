#!/usr/bin/env python3
"""테스트 세이브에 환수(beasts)를 멱등하게 추가한다 (준비 도구, 기기 조작 없음).

세이브 형식 근거 (읽기 전용 사본 campaign_*_readonly.json 실측):
  최상위 키 "beasts" = 보유 환수 목록. 원소 예:
    {"esper_id": "1", "rarity": 1, "level": 1, "exp": 0,
     "reset_count": 0, "board": "0", "cp": 0}
  - esper_id: 마스터(F_BEAST_STATUS_MST) 환수 ID, 문자열
  - rarity/level/exp/reset_count/cp: 정수, board: 보드 비트마스크 문자열
엔진(player.grant_beast / jp_compat._sync_bahamut_1star)도 같은 항목을 만든다.

사용법:
  python -I tools/dev/add_test_espers.py <입력.json> <출력.json> <esper_id> [esper_id...]
      [--rarity 1] [--level 1]
원본은 수정하지 않는다(입력=출력 경로 거부). 이미 있으면 건너뛴다.
"""
import argparse
import copy
import json
import sys
from pathlib import Path


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("input", help="입력 세이브 JSON")
    ap.add_argument("output", help="출력 JSON (원본과 다른 경로)")
    ap.add_argument("esper_ids", nargs="+", help="추가할 환수 ID (예: 4 7 15)")
    ap.add_argument("--rarity", type=int, default=1)
    ap.add_argument("--level", type=int, default=1)
    args = ap.parse_args(argv)

    src, dst = Path(args.input), Path(args.output)
    if src.resolve() == dst.resolve():
        ap.error("출력 경로는 입력과 달라야 한다 (원본 불변)")
    data = json.loads(src.read_text(encoding="utf-8"))
    beasts = data.get("beasts")
    if not isinstance(beasts, list):
        ap.error("세이브에 최상위 'beasts' 목록이 없다")

    # 템플릿: 기존 첫 항목의 키 순서·형식을 그대로 따른다 (없으면 기본값)
    template = next((b for b in beasts if isinstance(b, dict)), None) or {
        "esper_id": "1", "rarity": 1, "level": 1, "exp": 0,
        "reset_count": 0, "board": "0", "cp": 0,
    }
    owned = {str(b.get("esper_id")) for b in beasts if isinstance(b, dict)}
    added, skipped = [], []
    for raw in args.esper_ids:
        eid = str(int(raw))
        if eid in owned:
            skipped.append(eid)
            continue
        entry = copy.deepcopy(template)
        entry["esper_id"] = eid
        entry["rarity"] = args.rarity
        entry["level"] = args.level
        entry["exp"] = 0
        entry["reset_count"] = 0
        entry["board"] = "0"
        entry["cp"] = 0
        beasts.append(entry)
        owned.add(eid)
        added.append(eid)

    dst.parent.mkdir(parents=True, exist_ok=True)
    dst.write_text(json.dumps(data, ensure_ascii=False, separators=(",", ":")) + "\n",
                   encoding="utf-8")
    print("added=%s skipped=%s -> %s" % (",".join(added) or "-", ",".join(skipped) or "-", dst))
    return 0


if __name__ == "__main__":
    sys.exit(main())
