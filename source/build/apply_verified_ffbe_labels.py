# -*- coding: utf-8 -*-
"""banner_labels_ko.json(육안 검증 라벨) 기반 FFBE 57자식 정밀 재매칭.

실행: python -I -X utf8 build/apply_verified_ffbe_labels.py [--dry-run]

규칙:
- splits의 FFBE 자식 NV 한글명과 label_ko를 문자열 매칭한다.
- is_promo=True 배너는 자동 1순위에서 제외한다.
- 대표(rep) NV 매칭을 전역 우선으로 먼저 배정해 전역 중복 0건을 유지한다.
- confirmed=True 항목과 Batch 1(FFBE 아님) 항목은 건드리지 않는다.
- Batch 1 선택 배너 라벨을 banner_labels_ko.json에 보강 저장한다.
"""
import argparse
import json
import os
import re
import threading
from pathlib import Path

BUILD = Path(__file__).resolve().parent
SPLITS = BUILD / "gacha_2tier_splits.json"
FINAL = BUILD / "gacha_2tier_art_final.json"
BATCH1 = BUILD / "gacha_2tier_art_batch1.json"
LABELS = BUILD / "out" / "banner_labels_ko.json"


def load_json(path):
    return json.loads(Path(path).read_text(encoding="utf-8"))


def atomic_write_json(path, data):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(path.suffix + f".tmp{os.getpid()}-{threading.get_ident()}")
    tmp.write_text(json.dumps(data, ensure_ascii=False, indent=1), encoding="utf-8")
    os.replace(tmp, path)


def core_name(s):
    """비교용 핵심명: 괄호 주석·지역 태그 제거, 공백 정규화."""
    s = str(s or "").strip()
    s = re.sub(r"\([^)]*\)", " ", s)  # (2021 여름), (GL), (복각), (900) 등
    s = re.sub(r"\s+", " ", s).strip(" -")
    return s.strip()


def label_tokens(label):
    parts = re.split(r"[/&·,]", str(label or ""))
    return [core_name(p) for p in parts if core_name(p)]


def match_score(label, nv_name):
    """label_ko와 NV 한글명의 일치 점수(0=무관)."""
    lab = core_name(label)
    nv = core_name(nv_name)
    if not lab or not nv:
        return 0
    if lab == nv:
        return 100
    toks = label_tokens(label)
    if nv in toks:
        return 95
    if nv in lab:
        return 90
    if lab in nv:
        return 85
    for t in toks:
        if not t:
            continue
        if t == nv:
            return 95
        if nv in t:
            return 90
        if t in nv:
            return 85
        # 짧은 인물명(예: 타이바스)이 긴 NV명 끝에 오는 경우
        if nv.endswith(" " + t) or t == nv.split()[-1]:
            return 80
    return 0


def nv_names_for(child, final_by_child):
    """자식 NV 한글명 목록. splits units가 이름이면 우선, 아니면 final 메타 사용."""
    names = []
    for u in child.get("units", []) or []:
        if isinstance(u, str) and u and not u.isdigit():
            names.append(u)
    fb = final_by_child.get(str(child.get("id"))) or {}
    for n in fb.get("nv_unit_names", []) or []:
        if n and n not in names:
            names.append(n)
    rep = child.get("rep_unit_name") or fb.get("rep_unit_name")
    if rep and rep not in names:
        names.insert(0, rep)
    return names


def make_sel_dict(filename, info):
    lab = info.get("label_ko") or ""
    return {
        "path": info.get("path") or "",
        "filename": filename,
        "w": 640,
        "h": 320,
        "date": str(info.get("date") or ""),
        "work_tag": "FFBE",
        "is_pickup": True,
        "source": "discord",
        "label_ko": lab,
        "group_ko": info.get("group_ko") or "",
        "is_promo": bool(info.get("is_promo")),
    }


def main():
    ap = argparse.ArgumentParser(description="FFBE 육안 라벨 기반 정밀 재매칭")
    ap.add_argument("--dry-run", action="store_true")
    args = ap.parse_args()

    splits = load_json(SPLITS)
    final = load_json(FINAL)
    labels = load_json(LABELS) if LABELS.exists() else {}
    banners = final.get("banners", [])
    final_by_child = {str(b.get("child_id")): b for b in banners if b.get("child_id") is not None}

    # 1) 순수 픽업 배너만 후보 풀
    pool = {fn: info for fn, info in labels.items() if not info.get("is_promo")}

    # 2) FFBE 자식 목록 (splits 순서)
    children = []  # (parent_id, child, nv_names)
    for pid, p in splits.get("parents", {}).items():
        if p.get("tab_group") != "ffbe":
            continue
        for c in p.get("children", []):
            children.append((pid, c, nv_names_for(c, final_by_child)))
    assert len(children) == 57, f"FFBE 자식 {len(children)} != 57"

    # 3) 자식별 NV 매칭 목록: [(nv_index, nv_name, score, filename)]
    matches = {}
    for pid, c, nv_names in children:
        cid = str(c.get("id"))
        lst = []
        for idx, nv in enumerate(nv_names):
            for fn, info in pool.items():
                sc = match_score(info.get("label_ko"), nv)
                if sc > 0:
                    lst.append((idx, nv, sc, fn))
        matches[cid] = lst

    def best_for(cid, nv_index_pred):
        cand = [m for m in matches.get(cid, []) if nv_index_pred(m[0])]
        if not cand:
            return None
        # 점수 desc, 복각 라벨 제외 우선, 날짜 오름차순(원본 우선)
        def key(m):
            fn = m[3]
            is_reprint = 1 if "복각" in (pool[fn].get("label_ko") or "") else 0
            return (-m[2], is_reprint, str(pool[fn].get("date") or "99999999"), fn)
        return sorted(cand, key=key)[0]

    claimed = {}  # filename -> child_id (selected 전역 중복 방지)
    selected = {}  # cid -> (nv_name, score, filename)
    order = {str(c.get("id")): i for i, (_, c, _) in enumerate(children)}
    MIN_SELECT_SCORE = 90  # 부분 포함(85)만으로는 1순위 배정하지 않음

    # Phase A: 대표 NV(rep = NV 목록 0번) 매칭을 점수 desc로 전역 우선 배정
    rep_cands = []
    for pid, c, nv_names in children:
        cid = str(c.get("id"))
        if final_by_child.get(cid, {}).get("confirmed"):
            continue
        m = best_for(cid, lambda i: i == 0)
        if m and m[2] >= MIN_SELECT_SCORE:
            rep_cands.append((-m[2], order[cid], cid, m))
    for _, _, cid, m in sorted(rep_cands):
        if cid not in selected and m[3] not in claimed:
            selected[cid] = (m[1], m[2], m[3])
            claimed[m[3]] = cid

    # Phase B: 미배정 자식은 NV 매칭을 점수 desc로 전역 우선 배정
    rest_cands = []
    for pid, c, nv_names in children:
        cid = str(c.get("id"))
        if cid in selected or final_by_child.get(cid, {}).get("confirmed"):
            continue
        for idx in range(len(nv_names)):
            m = best_for(cid, lambda i, idx=idx: i == idx)
            if m and m[2] >= MIN_SELECT_SCORE:
                rest_cands.append((-m[2], order[cid], idx, cid, m))
    for _, _, _, cid, m in sorted(rest_cands):
        if cid not in selected and m[3] not in claimed:
            selected[cid] = (m[1], m[2], m[3])
            claimed[m[3]] = cid

    # 후보 전역 중복 방지: 배너당 최고 점수 자식에게만 후보로 배정
    cand_claimed = {}
    cand_entries = []
    for pid, c, nv_names in children:
        cid = str(c.get("id"))
        if cid not in selected:
            continue
        for idx, nv, sc, cfn in matches.get(cid, []):
            if sc >= 85 and claimed.get(cfn, cid) == cid and cfn != selected[cid][2]:
                cand_entries.append((-sc, order[cid], idx, cid, cfn))
    for _, _, _, cid, cfn in sorted(cand_entries):
        cand_claimed.setdefault(cfn, cid)

    # 4) confirmed=False FFBE 항목만 업데이트
    upgraded = []
    needs = []
    for pid, c, nv_names in children:
        cid = str(c.get("id"))
        b = final_by_child.get(cid)
        if b is None:
            needs.append(cid)
            continue
        if b.get("confirmed"):
            continue
        if cid in selected:
            nv_name, score, fn = selected[cid]
            sel = make_sel_dict(fn, pool[fn])
            sel["score"] = score
            sel["reasons"] = [f"label_ko일치:{nv_name}"]
            # 후보: 같은 자식 다른 NV 매칭 배너 전부 (selected로 타 자식에 간 배너 제외)
            cand_map = {}
            for idx, nv, sc, cfn in matches.get(cid, []):
                if cfn == fn or claimed.get(cfn, cid) != cid or sc < 85:
                    continue
                if cand_claimed.get(cfn, cid) != cid:
                    continue
                prev = cand_map.get(cfn)
                entry = (idx, -sc, str(pool[cfn].get("date") or ""), cfn)
                if prev is None or entry < prev:
                    cand_map[cfn] = entry
            cand_files = [v[3] for v in sorted(cand_map.values())]
            alts = []
            for cfn in cand_files[:6]:
                d = make_sel_dict(cfn, pool[cfn])
                alts.append(d)
            b["selected"] = sel
            b["selected_image"] = sel["path"]
            b["alternatives"] = alts
            b["candidates"] = alts
            b["needs_manual"] = False
            b["match_type"] = "verified_label_match"
            b["verified_label"] = {
                "label_ko": pool[fn].get("label_ko"),
                "group_ko": pool[fn].get("group_ko"),
                "matched_nv_name": nv_name,
                "match_score": score,
                "source": "banner_labels_ko.json",
            }
            upgraded.append((cid, fn, nv_name, pool[fn].get("label_ko")))
        else:
            b["previous_selected"] = b.get("selected")
            b["selected"] = None
            b["selected_image"] = None
            b["alternatives"] = []
            b["candidates"] = []
            b["needs_manual"] = True
            b["match_type"] = "verified_label_no_match"
            needs.append(cid)

    # 5) Batch 1 선택 배너 라벨 보강 (없을 때만 추가)
    added_b1 = 0
    if BATCH1.exists():
        b1 = load_json(BATCH1)
        for cb in b1.get("banners", []):
            sel = cb.get("selected") or {}
            fn = sel.get("filename") or Path(sel.get("path") or cb.get("selected_image") or "").name
            if fn and fn not in labels:
                labels[fn] = {
                    "label_ko": cb.get("rep_unit_name") or cb.get("name") or "",
                    "group_ko": cb.get("parent_name") or cb.get("work_tag") or "",
                    "is_promo": False,
                    "path": sel.get("path") or cb.get("selected_image") or "",
                    "date": str(sel.get("date") or ""),
                }
                added_b1 += 1

    # 중복 검증
    sel_files = [info[2] for info in selected.values()]
    assert len(sel_files) == len(set(sel_files)), "전역 selected 중복 발생"

    if not args.dry_run:
        atomic_write_json(FINAL, final)
        atomic_write_json(LABELS, labels)

    print(f"FFBE 57자식 중 label_ko 정확 일치 업그레이드: {len(upgraded)}")
    for cid, fn, nv, lab in upgraded:
        print(f"  OK {cid} [{nv}] <- {lab} ({fn})")
    print(f"남은 미매칭(needs_manual): {len(needs)}")
    for cid in needs:
        b = final_by_child.get(cid, {})
        print(f"  MANUAL {cid} {b.get('name')}")
    print(f"Batch 1 라벨 보강: {added_b1}건 (라벨 총 {len(labels)}건)")
    print(f"selected 전역 중복: {len(sel_files) - len(set(sel_files))}건")


if __name__ == "__main__":
    main()
