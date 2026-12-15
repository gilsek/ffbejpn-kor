# -*- coding: utf-8 -*-
"""143개 2단 가챠 자식에 대표 캐릭터 기반 1:1 고유 공식 배너를 매칭한다.

입력: build/gacha_2tier_splits.json, Discord JP 덤프 gacha 폴더, 한국어 배너,
      GL 이벤트 배너, CPK 배너, 유닛 최초 등장일(unit_first_seen_twitter.json),
      기존 build/gacha_2tier_art_plan.json의 rep_romaji(보조).
출력: build/gacha_2tier_art_plan.json (이 스크립트가 덮어쓴다)

매칭: 자식×후보 점수(작품 토큰 40 + 대표 로마자 80 + pickup 가중치 + 출시일 근접)를
전역 내림차순 정렬해 탐욕 할당한다. 후보는 한 번만 쓰므로 동일 부모 내 중복이
원천 차단된다(1:1). 후보가 없으면 parent_fallback.
gacha_authored.json은 수정하지 않는다.
"""
import json, os, re, glob
from datetime import date
from collections import Counter, defaultdict

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
def P(*a): return os.path.join(ROOT, *a)

DISCORD_DIR = P("inputs/discord/_r_FFBraveExvius - FFBE-Japan - data_assets_dump [705109657517031591].json_Files/gacha")
KO_DIR = P("translations/banners-ko/gacha_ko")
GL_DIR = P("translations/banners-ko/gl_events_ko")
DIVERSITY_DIR = P("build/out/banners_ko/gacha_diversity_all")
CPK_DIR = P("inputs/jp_cpk_banners")

# 부모 ID -> 파일명 작품 토큰 (소문자 부분일치)
WORK_TOKENS = {
    "99100001": ["ffbe"], "99100002": ["ffbe"], "99100003": ["ffbe"], "99100004": ["ffbe"],
    "99100005": ["ffbe"], "99100006": ["ffbe"], "99100007": ["ffbe"], "99100008": ["ffbe"],
    "99100009": ["ffbe"], "99100010": ["ffbe", "summerswim", "swimsuit"], "99100011": ["ffbe", "halloween", "christmas", "xmas"],
    "99100012": ["ffbe"], "99100013": ["ffbe"], "99100015": ["ffbe"], "99100016": ["ffbe"],
    "99100017": ["ffbe", "gl", "esther", "freyvia", "elena"], "99100018": ["ffbe", "gl", "esther", "freyvia", "elena", "ibara"],
    "99210002": ["ff2", "ffii"], "99210003": ["ff3", "ffiii"], "99210004": ["ff4", "ffiv"],
    "99210005": ["ff5", "ffv"], "99210006": ["ff6", "ffvi"], "99210007": ["ff7", "ffvii", "ff7r"],
    "99210008": ["ff8", "ffviii"], "99210009": ["ff9", "ffix"], "99210010": ["ffx", "ff10"],
    "99210011": ["ff11", "ffxi"], "99210012": ["ff12", "ffxii"], "99210013": ["ff13", "ffxiii"],
    "99210015": ["ff15", "ffxv"], "99211002": ["fft", "tactics"], "99211003": ["ff0", "zero", "type0", "ffrei"],
    "99211010": ["wotv", "ffbe幻影", "mont"],
    "99920008": ["saga", "romancing", "rs"], "99920009": ["ariana", "addison"],
    "99920012": ["mana", "seiken", "sd3", "trialsof mana", "sd2"],
    "99920024": ["xenogears", "xeno"], "99920032": ["fma", "fullmetal", "hagane"],
    "99920033": ["kh", "kingdomhearts", "kh3", "khdr"],
    "99920037": ["dq", "dai", "daimaou", "dragonquest"],
    "99920038": ["livealiv", "secret", "mana", "chrono", "frontier", "saga"],
    "99920039": ["dq", "dragonquest", "rot"], "99920048": ["starsocean", "so", "star_ocean"],
}

# 대표 캐릭터 한국어 기본명 -> 파일명 로마자 토큰 (보조 사전, 기존 plan의 rep_romaji가 우선)
ROMAJI = {
    "피나": ["fina"], "레인": ["rain"], "라스웰": ["lasswell"], "레겐": ["regen", "legen"],
    "클라우드": ["cloud"], "잭스": ["zack"], "티파": ["tifa"], "유우나": ["yuna"],
    "티다": ["tidus"], "아론": ["auron"], "세실": ["cecil"], "카인": ["kain"], "리디아": ["rydia"],
    "티나": ["terra", "tina"], "로크": ["locke"], "에드가": ["edgar"], "스퀄": ["squall"],
    "리노아": ["inoa", "rinoa"], "지탄": ["zidane"], "비비": ["vivi"], "다거": ["garnet", "dagger"],
    "반": ["vaan"], "아셰": ["ashe"], "라이트닝": ["lightning"], "스노우": ["snow"], "바닐라": ["vanille"],
    "녹티스": ["noctis"], "아덴": ["ardyn"], "루나프레나": ["lunafreya"], "루나": ["luna"],
    "람자": ["ramza"], "에이스": ["ace"], "듀스": ["deuce"], "쿠라사메": ["kurasame"],
    "프리오닐": ["firion"], "포네": ["firion"], "마리아": ["maria"], "황제": ["emperor"],
    "어니언 나이트": ["onionknight", "onion"], "루네스": ["lune"], "버츠": ["bartz"],
    "도르간": ["dorgann", "galuf"], "갈루프": ["galu"], "샨토토": ["shantotto"],
    "란디": ["randi"], "호크아이": ["hawkeye"], "리스": ["reisz"], "다이": ["dai"],
    "크로코다인": ["crocodine"], "라하르트": ["hadlar"], "페이": ["fei"], "시탄": ["citan"],
    "이드": ["id"], "소라": ["sora"], "엘릭": ["elric"], "브래들리": ["bradley"], "스카": ["scar"],
    "몬트": ["mont"], "비네라": ["vinera"], "제이단": ["jayden"], "에스더": ["esther"],
    "프레이비아": ["freyvia"], "엘레나": ["elena"], "이바라": ["ibara", "yibara"], "스카이": ["skye"],
    "아루스": ["arus", "arous"], "아란": ["aran"], "클로드": ["claude"], "레나": ["rena"],
    "칼": ["carl", "karl"], "타이바스": ["taivas"], "툴리엔": ["tullien"], "스네프링가": ["snef"], "디오세스": ["dios"],
    "엑스타": ["exdeath", "exta"], "카오스": ["chaos"], "효우": ["hyoh"], "올리브": ["olive"],
    "아야카": ["ayaka"], "샤를로트": ["charlotte"], "레지나": ["regina"], "챠우": ["chow", "chao"],
    "데이지": ["daisy"], "류스": ["ryus"], "이셰": ["ishe"], "블라드": ["vlad"],
}

def parse_date(s):
    try:
        return date(int(s[:4]), int(s[4:6]), int(s[6:8]))
    except Exception:
        return None

def kind_weight(low):
    if any(k in low for k in ["exchange", "crown", "box", "ticket", "select"]): return -40
    if "pickup" in low: return 30
    if "premium" in low or "fes" in low or "summonfes" in low: return 20
    if "stepup" in low or "step_up" in low: return 15
    if "reprint" in low or "rerun" in low or "revival" in low: return 10
    if "free" in low: return -10
    return 0

def has_token(low, toks):
    parts = set(re.split(r"[^a-z0-9]+", low))
    for t in toks:
        t = t.lower()
        if len(t) < 3: continue
        for p in parts:
            if p == t or p.startswith(t): return True
    return False

def main():
    splits = json.load(open(P("build/gacha_2tier_splits.json"), encoding="utf-8"))
    first_seen = {}
    fp = P("build/out/jp_offline/gacha_jp/unit_first_seen_twitter.json")
    if os.path.exists(fp):
        first_seen = json.load(open(fp, encoding="utf-8"))
    authored = json.load(open(P("build/engine_overlay/gacha_authored.json"), encoding="utf-8"))
    parent_art = {}
    for b in authored.get("banners", []):
        art = (b.get("art") or {}).get("banner", "")
        if art: parent_art[str(b["id"])] = art

    # 기존 plan에서 rep_romaji 보조 수집 (덮어쓰기 전)
    old_romaji = {}
    op = P("build/gacha_2tier_art_plan.json")
    if os.path.exists(op):
        try:
            old = json.load(open(op, encoding="utf-8"))
            for row in old.get("banners", []):
                if row.get("rep_romaji"): old_romaji[row["child_id"]] = row["rep_romaji"]
        except Exception:
            pass

    # 후보 풀
    discord_files = []
    if os.path.isdir(DISCORD_DIR):
        for f in os.listdir(DISCORD_DIR):
            low = f.lower()
            if "_top-" in low and "_top_last" not in low and low.endswith(".png"):
                discord_files.append(os.path.join(DISCORD_DIR, f))
    cpk_files = glob.glob(os.path.join(CPK_DIR, "*.png")) if os.path.isdir(CPK_DIR) else []
    ko_by_parent = {}
    for f in glob.glob(os.path.join(KO_DIR, "*_list.png")):
        ko_by_parent[os.path.basename(f).split("_")[0]] = f
    div_by_parent = {}
    if os.path.isdir(DIVERSITY_DIR):
        for f in glob.glob(os.path.join(DIVERSITY_DIR, "*_list.png")):
            if f.endswith("_raw.png"): continue
            div_by_parent[os.path.basename(f).split("_")[0]] = f
    gl_files = glob.glob(os.path.join(GL_DIR, "*.png")) if os.path.isdir(GL_DIR) else []

    # 부모 배너 fallback 경로 해석
    def parent_path(pid):
        if pid in ko_by_parent: return ko_by_parent[pid]
        if pid in div_by_parent: return div_by_parent[pid]
        art = parent_art.get(pid, "")
        if art:
            for d in [DISCORD_DIR, KO_DIR, CPK_DIR]:
                c = os.path.join(d, art)
                if os.path.exists(c): return c
            hits = glob.glob(os.path.join(DISCORD_DIR, art))
            if hits: return hits[0]
        return ""

    def rep_tokens(child):
        toks = list(old_romaji.get(child["id"], []))
        name = child.get("rep_unit_name", "")
        for ko, ro in ROMAJI.items():
            if ko in name: toks.extend(ro)
        return sorted(set(t.lower() for t in toks))

    children = []
    for pid, parent in splits["parents"].items():
        for ch in parent["children"]:
            children.append((pid, parent, ch))

    pairs = []  # (score, child_id, path, match_type)
    cand_by_child = defaultdict(list)
    for pid, parent, ch in children:
        work = WORK_TOKENS.get(pid, ["ffbe"] if pid.startswith("991") else [])
        reps = rep_tokens(ch)
        rel_raw = first_seen.get(str(ch.get("rep_unit_id", "")), "")
        rel = None
        if rel_raw:
            try: rel = date.fromisoformat(rel_raw[:10])
            except Exception: rel = None
        scored = []
        for path in discord_files:
            low = os.path.basename(path).lower()
            w = 40 if has_token(low, work) else 0
            r = 80 if reps and has_token(low, reps) else 0
            if not w and not r: continue
            s = w + r + kind_weight(low)
            m = re.search(r"(20\d{6})", low)
            if m and rel:
                d = parse_date(m.group(1))
                if d:
                    dd = abs((d - rel).days)
                    s += 30 if dd <= 90 else 20 if dd <= 365 else 10 if dd <= 730 else -15 if dd > 1825 else 0
            scored.append((s, path, "discord_pickup" if ("pickup" in low or r or s >= 40) else "discord_work"))
        for path in cpk_files:
            low = os.path.basename(path).lower()
            w = 40 if has_token(low, work) else 0
            r = 80 if reps and has_token(low, reps) else 0
            if not w and not r: continue
            s = w + r + kind_weight(low) - 5
            m = re.search(r"(20\d{6})", low)
            if m and rel:
                d = parse_date(m.group(1))
                if d:
                    dd = abs((d - rel).days)
                    s += 30 if dd <= 90 else 20 if dd <= 365 else 10 if dd <= 730 else -15 if dd > 1825 else 0
            scored.append((s, path, "discord_work"))
        # 부모 ID 기반 한국어/GL/다양성 후보
        if pid in ko_by_parent:
            scored.append((55, ko_by_parent[pid], "ko_existing"))
        if pid in div_by_parent:
            scored.append((70 if pid.startswith("99100017") or pid.startswith("99100018") else 52, div_by_parent[pid], "gl_event"))
        for path in gl_files:
            low = os.path.basename(path).lower()
            if reps and has_token(low, reps):
                scored.append((85, path, "gl_event"))
        scored.sort(key=lambda x: -x[0])
        for s, path, mt in scored:
            if s >= 45:
                pairs.append((s, ch["id"], path, mt))
                cand_by_child[ch["id"]].append((s, path, mt))

    pairs.sort(key=lambda x: -x[0])
    used, assigned = set(), {}
    for s, cid, path, mt in pairs:
        if cid in assigned or path in used: continue
        assigned[cid] = (path, mt, s); used.add(path)

    rows = []
    for pid, parent, ch in children:
        cid = ch["id"]
        if cid in assigned:
            path, mt, s = assigned[cid]
        else:
            path, mt, s = parent_path(pid), "parent_fallback", 0
        top3 = sorted(cand_by_child.get(cid, []), key=lambda x: -x[0])[:3]
        nv = sum(1 for u in ch.get("units", []) if str(u).endswith("07"))
        star5 = sum(1 for u in ch.get("units", []) if str(u).endswith("05"))
        rows.append({
            "parent_id": pid, "tab_group": parent.get("tab_group", ""),
            "parent_name": parent.get("parent_name", ""), "child_id": cid,
            "name": ch.get("name", ""), "rep_unit_id": ch.get("rep_unit_id", ""),
            "rep_unit_name": ch.get("rep_unit_name", ""), "rep_romaji": rep_tokens(ch),
            "units": ch.get("units", []), "nv_count": nv, "star5_count": star5,
            "selected_image": os.path.abspath(path) if path else "",
            "match_type": mt, "score": s,
            "candidates": [{"file": os.path.abspath(p), "score": sc, "match_type": m} for sc, p, m in top3],
            "parent_image": os.path.abspath(parent_path(pid)) if parent_path(pid) else "",
        })

    # 통계
    by_type = Counter(r["match_type"] for r in rows)
    dup_in_parent = 0
    by_parent = defaultdict(list)
    for r in rows: by_parent[r["parent_id"]].append(r)
    for pid, rs in by_parent.items():
        seen = Counter(r["selected_image"] for r in rs if r["selected_image"] and r["match_type"] != "parent_fallback")
        dup_in_parent += sum(c - 1 for c in seen.values() if c > 1)
    unique = len(set(r["selected_image"] for r in rows if r["match_type"] != "parent_fallback" and r["selected_image"]))
    meta = {
        "total_children": len(rows), "direct_count": len(splits.get("direct_ids", [])),
        "split_parent_count": len(splits["parents"]),
        "unique_matched": unique, "dup_in_parent": dup_in_parent,
        "by_match_type": dict(by_type),
        "fallback": by_type.get("parent_fallback", 0),
        "exists_verified": sum(1 for r in rows if r["selected_image"] and os.path.exists(r["selected_image"])),
        "note": "1:1 탐욕 할당(후보 재사용 금지). 점수=작품40+대표80+pickup30/stepup15/reprint10/exchange-crown-box-ticket -40+출시일근접(90일30/365일20/730일10). 임계 45 미만은 parent_fallback.",
        "sources": {"discord_top": len(discord_files), "cpk": len(cpk_files), "ko_parents": len(ko_by_parent), "gl_files": len(gl_files), "diversity_parents": len(div_by_parent)},
    }
    out = {"_meta": meta, "banners": rows}
    with open(op, "w", encoding="utf-8") as f:
        json.dump(out, f, ensure_ascii=False, indent=1)
    print(json.dumps(meta, ensure_ascii=False, indent=1))

if __name__ == "__main__":
    main()
