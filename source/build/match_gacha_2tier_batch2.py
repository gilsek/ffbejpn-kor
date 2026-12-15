# -*- coding: utf-8 -*-
"""Batch2: FFBE 12부모 57자식 640x320 순수 픽업 배너 매칭.

입력: build/gacha_2tier_splits.json, build/out/big_banners_640x320_index.json,
      build/engine_overlay/jp_unit_names_ko.json,
      build/out/jp_offline/gacha_jp/unit_first_seen_twitter.json (+ banner_plan_draft family 폴백),
      GL 로컬 배너 폴더 3종(w>=550,h>=200)
출력: build/gacha_2tier_art_batch2.json
규칙: 스텝업 0 · 640x170 0 · 교환소/박스/조각 토큰 0. 640x320 최우선(286은 부득이한 경우만).
      JP 자식: NV 출시일(median first_seen) 근접 + pickup번호 클러스터 순서 + 테마 토큰으로 점수화, 전역 1:1.
      GL 전용 자식(부모 99100017/18, 대표명에 (GL)): JP 배너 억지 배정 금지, 로컬 GL 후보만 대안 제시.
gacha_authored.json은 수정하지 않는다.
실행: python -I -X utf8 build/match_gacha_2tier_batch2.py
"""
import json
import re
from collections import Counter, defaultdict
from datetime import date, timedelta
from pathlib import Path
from PIL import Image

ROOT = Path(__file__).resolve().parent.parent
BUILD = ROOT / "build"
PARTS = {
    "A": ["99100003", "99100004", "99100005", "99100006", "99100007"],
    "B": ["99100008", "99100009", "99100010", "99100011", "99100016"],
    "C": ["99100017", "99100018"],
}
PARENT_PART = {pid: part for part, pids in PARTS.items() for pid in pids}
GL_DIRS = [
    ROOT / "translations/banners-ko/gl_events_ko",
    BUILD / "out/banners_ko/gacha_diversity_all",
    ROOT / "translations/banners-ko/gacha_ko",
]
STEP_TOKENS = ["stepup", "step_up", "step_", "_step", "9step", "7step", "5step",
               "3step", "4step", "6step", "lap", "step"]
NOISE_TOKENS = ["exchange", "crown", "box", "ticket", "kakera", "piece", "trial",
                "rankup", "arena", "monday", "comeback", "beginner", "quartz",
                "medal", "shop", "free_daily", "daily_free", "confirm",
                "30percent", "coin", "allnv", "11ren", "premium", "_top_last", "_ex_top"]
# 테마 토큰: (파일명 토큰, 자식명 키워드, 가점)
THEME = [
    ("newyear", ["설날", "춘절", "신년"], 150),
    ("fes3rd", ["3rd"], 150),
    ("xmas", ["크리스마스"], 150),
    ("halloween", ["할로윈"], 150),
    ("summer", ["여름", "수영복"], 120),
    ("valentine", ["발렌타인"], 120),
    ("ffbe8half", ["5th"], 60),
    ("9thspecial", ["주년"], 40),
    ("special", ["스페셜"], 40),
]
OTHER_THEMES = ["xmas", "halloween", "summer", "valentine", "newyear", "special"]


def is_step(fn):
    low = fn.lower()
    return any(t in low for t in STEP_TOKENS)


def is_noise(fn):
    low = fn.lower()
    return any(t in low for t in NOISE_TOKENS)


def parse_date(s):
    try:
        return date(int(s[:4]), int(s[4:6]), int(s[6:8]))
    except Exception:
        return None


def dedup_key(e):
    low = e["filename"].lower()
    m = re.search(r"pickup0?(\d)", low)
    return (e.get("date") or "nodate", m.group(1) if m else "x", e["source"])


def load_json(p, default):
    try:
        return json.loads(Path(p).read_text(encoding="utf-8"))
    except Exception:
        return default


def family_anchor(uid, fam):
    for cand in (uid, uid[:-1], uid[:7] + "02", uid[:6] + "02", uid[:7]):
        r = fam.get(cand)
        if r and r.get("first_seen"):
            try:
                return date.fromisoformat(r["first_seen"][:10])
            except Exception:
                pass
    return None


def scan_gl():
    out = []
    for d in GL_DIRS:
        if not d.exists():
            continue
        for f in sorted(d.iterdir()):
            if f.suffix.lower() not in (".png", ".jpg", ".jpeg", ".webp"):
                continue
            if "_raw" in f.name.lower():
                continue
            try:
                with Image.open(f) as im:
                    w, h = im.size
            except Exception:
                continue
            if w >= 550 and h >= 200:
                out.append({"path": str(f), "filename": f.name, "w": w, "h": h,
                            "date": "", "work_tag": "FFBE_GL", "is_pickup": True,
                            "source": "ko_local"})
    return out


def gl_token_match(gl_pool, child):
    rep = re.sub(r"\(GL\)", "", child.get("rep_unit_name", "")).strip()
    toks = [t for t in re.split(r"[\s·&＆\-]+", rep) if len(t) >= 2]
    hits = []
    for e in gl_pool:
        low = e["filename"].lower()
        if any(t.lower() in low for t in toks):
            hits.append(e)
    return hits[:3]


def parent_banner(gl_pool, pid):
    hits = [e for e in gl_pool if e["filename"].lower().startswith(pid + "_")]
    hits.sort(key=lambda e: (0 if "_list" in e["filename"] else 1, e["filename"]))
    return hits[:1]


def fmt(e, s, reasons):
    if e is None:
        return None
    return {"path": e["path"], "filename": e["filename"], "w": e["w"], "h": e["h"],
            "date": e.get("date", ""), "work_tag": e["work_tag"],
            "is_pickup": e["is_pickup"], "source": e["source"],
            "score": s, "reasons": reasons}


def main():
    splits = load_json(BUILD / "gacha_2tier_splits.json", {})
    index = load_json(BUILD / "out/big_banners_640x320_index.json", {"banners": []})
    names = load_json(BUILD / "engine_overlay/jp_unit_names_ko.json", {})
    first_seen = load_json(BUILD / "out/jp_offline/gacha_jp/unit_first_seen_twitter.json", {})
    plan = load_json(BUILD / "out/jp_offline/gacha_jp/banner_plan_draft.json", [])
    fam = {r["family"]: r for r in plan if isinstance(r, dict) and r.get("family")}

    pool = []
    for e in index["banners"]:
        fn = e["filename"]
        if is_step(fn) or is_noise(fn) or e["h"] == 170:
            continue
        if e["source"] == "ko" and fn.lower().endswith("_list.png"):
            continue  # 한국어 부모 리스트 배너는 선택에서 제외
        if e["work_tag"] == "FFBE":
            pool.append(e)
        elif e["work_tag"] == "OTHER" and any(t in fn.lower() for t in OTHER_THEMES):
            pool.append(e)
    gl_pool = scan_gl()

    targets = []
    for part, pids in PARTS.items():
        for pid in pids:
            parent = splits["parents"][pid]
            for ch in parent["children"]:
                targets.append((pid, parent, ch, part))

    def is_gl(pid, ch):
        return pid in ("99100017", "99100018") or "(GL)" in (ch.get("rep_unit_name") or "")

    # 자식별 앵커 날짜: NV min first_seen -> family 폴백 -> 형제 자식 보간
    anchors = {}
    for pid, parent, ch, part in targets:
        ds, src = [], ""
        for u in ch.get("units", []):
            u = str(u)
            if not u.endswith("07"):
                continue
            if first_seen.get(u):
                try:
                    ds.append(date.fromisoformat(first_seen[u][:10])); src = "twitter_min"
                    continue
                except Exception:
                    pass
            fa = family_anchor(u, fam)
            if fa:
                ds.append(fa); src = "family_min"
        ds.sort()
        anchors[ch["id"]] = (ds[len(ds) // 2] if ds else None, src)  # median: 이상값(2016년 등) 회피
    by_parent_anchor = defaultdict(dict)
    for pid, parent, ch, part in targets:
        a, s = anchors[ch["id"]]
        if a:
            by_parent_anchor[pid][ch["id"]] = a
    for pid, parent, ch, part in targets:
        a, s = anchors[ch["id"]]
        if a is None and by_parent_anchor[pid]:
            idx = [c["id"] for c in parent["children"]].index(ch["id"])
            best = min(by_parent_anchor[pid].items(),
                       key=lambda kv: abs([c["id"] for c in parent["children"]].index(kv[0]) - idx))
            anchors[ch["id"]] = (best[1], "sibling_interp")

    # 부모 내 앵커 클러스터 순서(같은 시기 pickup1/2/3 대응용 순위)
    cluster_rank = {}
    for pid, parent, ch, part in targets:
        sibs = [(anchors[c["id"]][0], i) for i, c in enumerate(parent["children"])
                if anchors[c["id"]][0]]
        sibs.sort()
        a = anchors[ch["id"]][0]
        if a:
            cluster = [x for x in sibs if abs((x[0] - a).days) <= 62]
            cluster_rank[ch["id"]] = [x[1] for x in cluster].index(
                [c["id"] for c in parent["children"]].index(ch["id"])) + 1 if cluster else 1

    def score(child, anchor):
        scored = []
        for e in pool:
            low = e["filename"].lower()
            s, reasons = 100, ["FFBE풀100"]
            if e["work_tag"] == "OTHER":
                s -= 20; reasons.append("OTHER테마풀-20")
            if e["w"] == 640 and e["h"] == 320:
                s += 200; reasons.append("640x320정규200")
            elif e["h"] == 286:
                s += 20; reasons.append("640x286급20")
            if "_top" in low:
                s += 80; reasons.append("메인_top80")
            if "pickup" in low:
                s += 60; reasons.append("pickup60")
            if "_1500_" in low:
                s -= 120; reasons.append("1500변형-120")
            if "_99-" in low or low.rstrip(")").endswith("_99"):
                s -= 150; reasons.append("99변형-150")
            if "reprint" in low:
                s -= 30; reasons.append("재등장-30")
            for tok, kws, pts in THEME:
                if tok in low and any(k in child["name"] for k in kws):
                    s += pts; reasons.append(f"테마{tok}+{pts}")
            if anchor and e.get("date"):
                d = parse_date(e["date"])
                if d:
                    dd = abs((d - anchor).days)
                    if dd <= 31: s += 220; reasons.append("출시일31일내220")
                    elif dd <= 90: s += 160; reasons.append("출시일90일내160")
                    elif dd <= 180: s += 100; reasons.append("출시일180일내100")
                    elif dd <= 365: s += 45; reasons.append("출시일365일내45")
                    elif dd > 900: s -= 60; reasons.append("출시일원거리-60")
                    m = re.search(r"pickup0?(\d)", low)
                    if m and cluster_rank.get(child["id"]) == int(m.group(1)) and dd <= 180:
                        s += 60; reasons.append("pickup번호순서60")
            scored.append((s, e, reasons))
        scored.sort(key=lambda x: -x[0])
        return scored

    cand_by_child = {}
    pairs = []
    for pid, parent, ch, part in targets:
        if is_gl(pid, ch):
            continue
        anchor, _ = anchors[ch["id"]]
        lst = score(ch, anchor)
        cand_by_child[ch["id"]] = lst
        for s, e, reasons in lst:
            pairs.append((s, ch["id"], e["path"]))
    pairs.sort(key=lambda x: -x[0])
    used, assigned = set(), {}
    for s, cid, path in pairs:
        if cid in assigned or path in used:
            continue
        assigned[cid] = path; used.add(path)
    by_path = {e["path"]: e for e in pool}
    score_of = {}
    for cid, lst in cand_by_child.items():
        for s, e, reasons in lst:
            score_of[e["path"]] = (s, reasons)

    rows = []
    for pid, parent, ch, part in targets:
        anchor, asrc = anchors[ch["id"]]
        gl = is_gl(pid, ch)
        sel_path = "" if gl else assigned.get(ch["id"], "")
        sel = by_path.get(sel_path)
        alts = []
        if gl:
            for e in gl_token_match(gl_pool, ch) + parent_banner(gl_pool, pid):
                alts.append(fmt(e, 0, ["GL로컬후보", "수동확인필요"]))
        else:
            seen = {dedup_key(sel)} if sel else set()
            for s, e, reasons in cand_by_child.get(ch["id"], []):
                if len(alts) >= 3:
                    break
                if e["path"] == sel_path or e["path"] in used:
                    continue
                k = dedup_key(e)
                if k in seen:
                    continue
                seen.add(k)
                alts.append(fmt(e, s, reasons))
        nv_ids = [str(u) for u in ch.get("units", []) if str(u).endswith("07")]
        five_ids = [str(u) for u in ch.get("units", []) if str(u).endswith("05")]
        rows.append({
            "parent_id": pid, "part": part, "tab_group": parent["tab_group"],
            "parent_name": parent.get("parent_name", ""), "work_tag": "FFBE",
            "child_id": ch["id"], "name": ch.get("name", ""),
            "rep_unit_id": ch.get("rep_unit_id", ""), "rep_unit_name": ch.get("rep_unit_name", ""),
            "units": ch.get("units", []), "nv_units": nv_ids,
            "nv_unit_names": [names.get(u, u) for u in nv_ids],
            "five_units": five_ids, "five_unit_names": [names.get(u, u) for u in five_ids],
            "anchor_date": anchor.isoformat() if anchor else "", "anchor_source": asrc,
            "is_gl": gl, "needs_manual": bool(gl or not sel),
            "selected": fmt(sel, *score_of.get(sel_path, (0, []))) if sel else None,
            "selected_image": sel_path, "alternatives": alts,
            "match_type": "batch2_gl_needs_manual" if gl else ("batch2_date_scored" if sel else "unmatched"),
        })

    by_parent = defaultdict(list)
    for r in rows:
        by_parent[r["parent_id"]].append(r)
    dup = 0
    for pid, rs in by_parent.items():
        c = Counter(r["selected_image"] for r in rs if r["selected_image"])
        dup += sum(v - 1 for v in c.values() if v > 1)
    sel_rows = [r for r in rows if r["selected"]]
    meta = {
        "batch": 2, "scope": "FFBE 12부모 57자식",
        "total_parents": len(by_parent), "total_children": len(rows),
        "matched": len(sel_rows), "needs_manual": sum(1 for r in rows if r["needs_manual"]),
        "gl_children": sum(1 for r in rows if r["is_gl"]),
        "exact_640x320": sum(1 for r in sel_rows if r["selected"]["w"] == 640 and r["selected"]["h"] == 320),
        "size_640x286": sum(1 for r in sel_rows if r["selected"]["h"] == 286),
        "alt_exact_640x320": sum(1 for r in rows for a in r["alternatives"] if a["w"] == 640 and a["h"] == 320),
        "no_640x170": not any(r["selected"] and r["selected"]["h"] == 170 for r in rows),
        "dup_in_parent": dup,
        "global_unique_selected": len(set(r["selected_image"] for r in sel_rows)),
        "stepup_in_selected": sum(1 for r in rows if r["selected"] and is_step(r["selected"]["filename"])),
        "stepup_in_alternatives": sum(1 for r in rows for a in r["alternatives"] if is_step(a["filename"])),
        "noise_in_selected": sum(1 for r in rows if r["selected"] and is_noise(r["selected"]["filename"])),
        "pool_size": len(pool), "gl_local_big": len(gl_pool),
        "parts": {p: sum(1 for r in rows if r["part"] == p) for p in "ABC"},
        "note": "JP: NV출시일median근접+640x320정규+메인_top+pickup+테마토큰+pickup번호순서, 전역1:1. GL전용은 억지배정 없이 needs_manual.",
    }
    assert meta["stepup_in_selected"] == 0 and meta["stepup_in_alternatives"] == 0, "스텝업 혼입"
    assert meta["no_640x170"] and meta["dup_in_parent"] == 0
    assert meta["noise_in_selected"] == 0
    out = {"_meta": meta, "banners": rows}
    (BUILD / "gacha_2tier_art_batch2.json").write_text(
        json.dumps(out, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    print(json.dumps(meta, ensure_ascii=False, indent=1))
    for r in rows:
        sel = r["selected"]
        print(r["child_id"], r["name"], "anchor", r["anchor_date"] or "-",
              "=>", sel["filename"] if sel else ("NEEDS_MANUAL" if r["needs_manual"] else "NONE"),
              "alts", len(r["alternatives"]))


if __name__ == "__main__":
    main()
