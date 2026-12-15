# -*- coding: utf-8 -*-
"""Batch1: COLLAB 4부모(10자식) + FF SERIES 11부모(30자식) = 40자식 배너 배치.

입력: build/gacha_2tier_splits.json, build/out/big_banners_640x320_index.json,
      build/engine_overlay/jp_unit_names_ko.json,
      build/out/jp_offline/gacha_jp/unit_first_seen_twitter.json
출력: build/gacha_2tier_art_batch1.json
규칙: 640x320급(index)만 사용, 작품태그 일치, 전역 1:1(부모 내 중복 0),
      스텝업(step/stepup/lap) 배너는 선택·대안 모두 0건으로 후보에서 제외한다.
      주제·출시시기 MANUAL_PREF 우선 + 점수화(메인_top/픽업/640x320/출시일근접/하위작품토큰).
      대안은 MANUAL_ALT 지정(캐릭터 확인본) 우선, 나머지는 차순위 후보 3장(날짜+픽업번호 중복 제거).
gacha_authored.json은 수정하지 않는다.
실행: python -I -X utf8 build/match_gacha_2tier_batch1.py
"""
import json
import re
from collections import Counter, defaultdict
from datetime import date
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
BUILD = ROOT / "build"
WORK = {
    "99210004": "FF4", "99210005": "FF5", "99210006": "FF6", "99210007": "FF7",
    "99210008": "FF8", "99210009": "FF9", "99210010": "FF10",
    "99210012": "FF12", "99210013": "FF13", "99210015": "FF15",
    "99211010": "WOTV", "99920037": "DAI", "99920012": "SEIKEN",
    "99920024": "XENO", "99920039": "ROTO",
}

# 자식별 1순위 파일명 부분일치(날짜+픽업토큰). 주제·출시시기 검수 결과.
MANUAL_PREF = {
    "99501301": ["20210831_FF4_pickup01_top"],
    "99501302": ["20250131_FF4_pickup1_top"],
    "99501401": ["20210810_FF5_pickup01_top"],
    "99501402": ["20220831_FF5_pickup2_top"],
    "99501501": ["20220630_FF6_pickup1_top"],
    "99501502": ["20240531_FF6_pickup1_top"],
    "99501503": ["20240531_FF6_pickup2_top"],
    "99501601": ["20220729_FF7_pickup1_top"],  # 사용자 확정: 대안1(클라우드) 1순위
    "99501602": ["20220810_FF7_pickup_top"],
    "99501603": ["20240318_FF7_pickup1_top"],
    "99501604": ["20241227_FF7_pickup1_top"],
    "99501701": ["20211029_FF8_pickup_top"],
    "99501702": ["20221228_FF8_pickup1_top"],
    "99501703": ["20241130_FF8_pickup1_top"],
    "99501801": ["20220511_FF9_pickup1_top"],
    "99501802": ["20220511_FF9_pickup2_top"],
    "99501803": ["20250228_FF9_pickup1_top"],
    "99501901": ["20210630_FF10_pickup01_top"],
    "99501902": ["20231220_FF10_pickup1_top"],
    "99501903": ["20240630_FF10_pickup1_top"],
    "99502001": ["20240131_FF12_pickup1_top"],
    "99502002": ["20240209_FF12_pickup1_top"],
    "99502101": ["20230329_FF13_pickup1_top"],
    "99502102": ["20240930_FF13_pickup_top"],
    "99502103": ["20241011_FF13_pickup2_top"],
    "99502201": ["20230731_FF15_pickup1_top"],
    "99502202": ["20230731_FF15_pickup2_top"],
    "99502203": ["20240731_FF15_pickup1_top"],
    "99502301": ["20211119_WOTV_pickup1_top"],
    "99502302": ["20240131_WOTV_pickup1_top_reprint"],
    "99502401": ["20220120_dai_pickup1_top"],
    "99502402": ["20220120_dai_pickup2_top"],
    "99502403": ["20230519_dai_pickup1_top"],
    "99502501": ["20230720_seiken_pickup1_top"],
    "99502502": ["20221220_LoM_pickup1_top"],
    "99502503": ["20220411_seiken_pickup_top"],
    "99502601": ["20210820_xeno_pickup01_top"],
    "99502602": ["20231120_xeno_pickup2_top"],
    "99502701": ["20221120_ROTO_pickup1_top"],
    "99502702": ["20240219_roto_pickup1_top"],
}

# 자식별 대안 우선순위(캐릭터를 그림으로 확인한 순수 픽업 배너, 순서대로 채운다)
MANUAL_ALT = {
    # FFVII REMAKE 아발란치: 1순위는 확정본(20220729 pickup1 클라우드), 대안은 아발란치 리더 바레트 / 클라우드(2024 재등장)
    "99501601": ["20220729_FF7_pickup2_top", "20240520_FF7_pickup1_top"],
    # 인터미션·Rebirth 유피와 동료들: 밀명의 시노비 유피 / 마지막 세트라 에어리스 / 여정을 도는 티파
    "99501602": ["20240329_FF7_pickup2_top", "20241227_FF7_pickup2_top", "20240520_FF7_pickup2_top"],
    # 별을 순회하는 여정: 레드 XIII / 티파 / 클라우드(2024 재등장)
    "99501603": ["20240318_FF7_pickup2_top", "20240329_FF7_pickup1_top", "20240520_FF7_pickup1_top"],
    # 오리지널·AC 전설의 영웅들: 칠흑의 날개 세피로스 / 속죄의 총사 빈센트 / 세피로스(2025 재등장)
    "99501604": ["20250110_FF7_pickup1_top", "20250110_FF7_pickup2_top", "20250319_FF7_pickup1_top"],
    # FFX I 유우나: 알베드족 소녀 류크 / 전설의 가드 아론 / 유우나(2022 재등장)
    "99501901": ["20210706_FF10_pickup02_top", "20210712_FF10_pickup_top", "20220331_FF10_pickup03_top"],
    # FFX II: 블리츠의 패자 젝트 / 신념의 소환사 유우나 / 론조의 전사 키마리
    "99501902": ["20231211_FF10_pickup1_top", "20231211_FF10_pickup2_top", "20220420_FF10_pickup_top"],
    # FFX III: 신참 가드 티다 / 이야기를 이끄는 자 아론 / 뜨거운 블리츠혼 와카
    "99501903": ["20220331_FF10_pickup01_top", "20240710_FF10_pickup_top", "20231220_FF10_pickup2_top"],
    # 성검전설 2: 프림·포포이 / VoM 포함 시리즈 / 한국어 부모 배너
    "99502501": ["20230720_seiken_pickup2_top", "20241120_allNV_seiken_11ren_top", "99920012_list"],
    # 레전드 오브 마나: 세라피나 / LoM 30% 티켓 / 한국어 부모 배너
    "99502502": ["20221220_LoM_pickup2_top", "20221220_30percent_seiken_top", "99920012_list"],
    # 성검전설 3·VoM: 성검3 듀란·케빈·샤를로트 축복석 / VoM 발·카리나 포함 시리즈 / 프림·포포이 30%
    "99502503": ["20230720_seiken_shukusaiseki_top", "20241120_allNV_seiken_11ren_top", "20230720_30percent_seiken_top"],
}

# 스텝업 배너 판정 토큰 (인덱스와 동일 기준)
STEP_TOKENS = ["stepup", "step_up", "step_", "_step",
               "step1", "step2", "step3", "step4", "step5",
               "step6", "step7", "step8", "step9",
               "9step", "7step", "5step", "3step", "4step", "6step", "lap", "step"]


def is_step_banner(filename):
    low = filename.lower()
    return any(tok in low for tok in STEP_TOKENS)


# 하위 작품 토큰: (자식 텍스트 키워드, 파일명 포함시 +, 포함시 -)
SUBWORK = [
    ("REMAKE", ["ff7r", "remake"], ["_FF7_"]),
    ("오리지널", ["_FF7_"], ["ff7r"]),
    ("레전드 오브 마나", ["lom"], ["seiken3"]),
    ("성검전설 2", ["seiken"], ["lom", "seiken3"]),
    ("성검전설 3", ["seiken3", "seiken"], ["lom"]),
]


def parse_date(s):
    try:
        return date(int(s[:4]), int(s[4:6]), int(s[6:8]))
    except Exception:
        return None


def dedup_key(entry):
    low = entry["filename"].lower()
    d = entry.get("date") or "nodate"
    m = re.search(r"pickup0?(\d)", low)
    num = m.group(1) if m else "x"
    return (d, num, entry["source"])


def score_child(child, parent_id, work, names, first_seen):
    child_text = child["name"] + " " + " ".join(
        names.get(str(u), "") for u in child.get("units", []))
    nv_ids = [str(u) for u in child.get("units", []) if str(u).endswith("07")]
    known = []
    for u in nv_ids:
        raw = first_seen.get(u, "")
        if raw:
            try:
                known.append(date.fromisoformat(raw[:10]))
            except Exception:
                pass
    known.sort()
    median = known[len(known) // 2] if known else None
    prefs = [p.lower() for p in MANUAL_PREF.get(child["id"], [])]
    scored = []
    return child_text, median, prefs, scored


def main():
    splits = json.loads((BUILD / "gacha_2tier_splits.json").read_text(encoding="utf-8"))
    index = json.loads((BUILD / "out/big_banners_640x320_index.json").read_text(encoding="utf-8"))
    names = {}
    p = BUILD / "engine_overlay/jp_unit_names_ko.json"
    if p.exists():
        names = json.loads(p.read_text(encoding="utf-8"))
    first_seen = {}
    p2 = BUILD / "out/jp_offline/gacha_jp/unit_first_seen_twitter.json"
    if p2.exists():
        first_seen = json.loads(p2.read_text(encoding="utf-8"))

    pool_by_work = defaultdict(list)
    for e in index["banners"]:
        pool_by_work[e["work_tag"]].append(e)

    targets = []  # (parent_id, parent, child)
    for pid, parent in splits["parents"].items():
        if parent["tab_group"] in ("collaborations", "ff_series"):
            for ch in parent["children"]:
                targets.append((pid, parent, ch))

    pairs = []  # (score, child_id, path)
    cand_by_child = {}
    meta_by_child = {}
    for pid, parent, ch in targets:
        work = WORK[pid]
        child_text, median, prefs, _ = score_child(ch, pid, work, names, first_seen)
        meta_by_child[ch["id"]] = {"median_first_seen": median.isoformat() if median else ""}
        scored = []
        for e in pool_by_work.get(work, []):
            if is_step_banner(e["filename"]):
                continue
            low = e["filename"].lower()
            reasons = []
            s = 100
            reasons.append("work_tag일치100")
            if e["w"] == 640 and e["h"] == 320:
                s += 30; reasons.append("640x320정규30")
            elif e["h"] == 286:
                s += 10; reasons.append("640x286급10")
            if e["h"] > 500:
                s -= 20; reasons.append("세로긴배너-20")
            if "_top" in low and "_top_last" not in low:
                s += 25; reasons.append("메인_top25")
            if "pickup" in low:
                s += 15; reasons.append("pickup15")
            if "30percent" in low:
                s -= 8; reasons.append("30%할인배너-8")
            if "allnv" in low or "coin" in low or "shukusai" in low:
                s -= 10; reasons.append("비메인성-10")
            if e["source"] == "ko" and e["filename"].startswith(pid):
                s += 20; reasons.append("한국어부모배너20")
            for kw, good, bad in SUBWORK:
                if kw.lower() in child_text.lower() or kw in child_text:
                    if any(g in low for g in good):
                        s += 40; reasons.append(f"하위작품{kw}+40")
                    if any(b.lower() in low for b in bad):
                        s -= 30; reasons.append(f"하위작품불일치{kw}-30")
            if median and e.get("date"):
                d = parse_date(e["date"])
                if d:
                    dd = abs((d - median).days)
                    if dd <= 45: s += 50; reasons.append("출시일45일내50")
                    elif dd <= 120: s += 35; reasons.append("출시일120일내35")
                    elif dd <= 300: s += 20; reasons.append("출시일300일내20")
                    elif dd <= 550: s += 8; reasons.append("출시일550일내8")
                    elif dd > 1460: s -= 20; reasons.append("출시일원거리-20")
            if prefs and any(pref in low for pref in prefs):
                s += 300; reasons.append("수동1순위300")
            scored.append((s, e, reasons))
        scored.sort(key=lambda x: -x[0])
        cand_by_child[ch["id"]] = scored
        for s, e, reasons in scored:
            pairs.append((s, ch["id"], e["path"]))

    pairs.sort(key=lambda x: -x[0])
    used, assigned = set(), {}
    for s, cid, path in pairs:
        if cid in assigned or path in used:
            continue
        assigned[cid] = path; used.add(path)

    score_of = {}
    for cid, lst in cand_by_child.items():
        for s, e, reasons in lst:
            score_of[e["path"]] = (s, reasons)

    rows = []
    for pid, parent, ch in targets:
        work = WORK[pid]
        sel_path = assigned.get(ch["id"], "")
        sel = next((e for e in index["banners"] if e["path"] == sel_path), None)
        # 대안: MANUAL_ALT 지정본 우선, 이후 전역 사용분 제외·(날짜+픽업번호) 중복 제거로 상위 3장까지
        alts, seen_keys = [], set()
        if sel:
            seen_keys.add(dedup_key(sel))
        scored_by_name = {}
        for s, e, reasons in cand_by_child[ch["id"]]:
            scored_by_name.setdefault(e["filename"].lower(), []).append((s, e, reasons))
        for pref in MANUAL_ALT.get(ch["id"], []):
            pref_low = pref.lower()
            hit = None
            for fname_low, lst in scored_by_name.items():
                if pref_low in fname_low:
                    hit = lst[0]
                    break
            if not hit:
                continue
            s, e, reasons = hit
            if e["path"] == sel_path or e["path"] in used or is_step_banner(e["filename"]):
                continue
            # 수동 지정 대안은 (날짜+픽업) 중복 키보다 지정 목록을 우선한다
            seen_keys.add(dedup_key(e))
            alts.append(fmt(e, s, reasons + ["수동대안"]))
            if len(alts) >= 3:
                break
        for s, e, reasons in cand_by_child[ch["id"]]:
            if len(alts) >= 3:
                break
            if e["path"] == sel_path or e["path"] in used:
                continue
            k = dedup_key(e)
            if k in seen_keys:
                continue
            seen_keys.add(k)
            alts.append(fmt(e, s, reasons))
            if len(alts) >= 3:
                break
        nv_ids = [str(u) for u in ch.get("units", []) if str(u).endswith("07")]
        five_ids = [str(u) for u in ch.get("units", []) if str(u).endswith("05")]
        rows.append({
            "parent_id": pid,
            "tab_group": parent["tab_group"],
            "parent_name": parent.get("parent_name", ""),
            "work_tag": work,
            "child_id": ch["id"],
            "name": ch.get("name", ""),
            "rep_unit_id": ch.get("rep_unit_id", ""),
            "rep_unit_name": ch.get("rep_unit_name", ""),
            "units": ch.get("units", []),
            "nv_units": nv_ids,
            "nv_unit_names": [names.get(u, u) for u in nv_ids],
            "five_units": five_ids,
            "five_unit_names": [names.get(u, u) for u in five_ids],
            "median_first_seen": meta_by_child[ch["id"]]["median_first_seen"],
            "selected": fmt(sel, *score_of.get(sel_path, (0, []))) if sel else None,
            "selected_image": sel_path,
            "alternatives": alts,
            "match_type": "batch1_manual_scored" if sel else "unmatched",
        })

    by_parent = defaultdict(list)
    for r in rows:
        by_parent[r["parent_id"]].append(r)
    dup_in_parent = 0
    for pid, rs in by_parent.items():
        c = Counter(r["selected_image"] for r in rs if r["selected_image"])
        dup_in_parent += sum(v - 1 for v in c.values() if v > 1)
    shortage = sorted({r["parent_name"] for r in rows if len(r["alternatives"]) < 2})
    meta = {
        "batch": 1,
        "scope": "COLLAB 4부모 10자식 + FF SERIES 11부모 30자식",
        "total_parents": len(by_parent),
        "total_children": len(rows),
        "matched": sum(1 for r in rows if r["selected"]),
        "all_640class": all(r["selected"] and r["selected"]["w"] >= 600 and r["selected"]["h"] >= 280 for r in rows),
        "no_640x170": not any(r["selected"] and r["selected"]["h"] == 170 for r in rows),
        "dup_in_parent": dup_in_parent,
        "global_unique_selected": len(set(r["selected_image"] for r in rows if r["selected_image"])),
        "shortage_alternatives_lt2": shortage,
        "stepup_in_selected": sum(1 for r in rows if r["selected"] and is_step_banner(r["selected"]["filename"])),
        "stepup_in_alternatives": sum(1 for r in rows for a in r["alternatives"] if is_step_banner(a["filename"])),
        "revised_all_exact_640x320": all(
            r["selected"] and r["selected"]["w"] == 640 and r["selected"]["h"] == 320
            and all(a["w"] == 640 and a["h"] == 320 for a in r["alternatives"])
            for r in rows if r["parent_id"] in ("99210007", "99210010", "99920012")),
        "index_total": index["_meta"]["total"],
        "index_by_work": index["_meta"]["by_work"],
        "note": "점수=작품100+640x320정규30/286급10+메인_top25+pickup15+하위작품토큰40+출시일근접(45일50/120일35/300일20)+수동1순위300. 전역탐욕1:1. 스텝업(step/stepup/lap) 후보 제외로 선택·대안 0건.",
    }
    assert meta["stepup_in_selected"] == 0 and meta["stepup_in_alternatives"] == 0, "스텝업 배너 혼입"
    assert meta["revised_all_exact_640x320"], "개정 시트 640x320 정확 일치 위반"
    out = {"_meta": meta, "banners": rows}
    (BUILD / "gacha_2tier_art_batch1.json").write_text(
        json.dumps(out, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    print(json.dumps(meta, ensure_ascii=False, indent=1))
    for r in rows:
        sel = r["selected"]
        print(r["child_id"], r["name"], "=>", sel["filename"] if sel else "NONE",
              "alts", len(r["alternatives"]))


def fmt(e, s, reasons):
    if e is None:
        return None
    return {
        "path": e["path"], "filename": e["filename"], "w": e["w"], "h": e["h"],
        "date": e.get("date", ""), "work_tag": e["work_tag"],
        "is_pickup": e["is_pickup"], "source": e["source"],
        "score": s, "reasons": reasons,
    }


if __name__ == "__main__":
    main()
