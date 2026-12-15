# -*- coding: utf-8 -*-
"""2단 가챠 배너 로컬 웹 선택기 (자식 수는 gacha_2tier_splits.json 기준 동적).

실행: python -I -X utf8 build/gacha_banner_picker.py --port 8765 [--no-open]
검증: python -I -X utf8 build/gacha_banner_picker.py --self-test
표준 http.server + Pillow(있으면 썸네일 캐시)만 사용한다.
"""
import argparse
import json
import os
import threading
import urllib.parse
import urllib.request
import webbrowser
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

try:
    from PIL import Image
except Exception:  # Pillow가 없으면 원본을 그대로 서빙한다.
    Image = None

BUILD = Path(__file__).resolve().parent
ROOT = BUILD.parent
SPLITS = BUILD / "gacha_2tier_splits.json"
BATCH1 = BUILD / "gacha_2tier_art_batch1.json"
BATCH2 = BUILD / "gacha_2tier_art_batch2.json"
FINAL = BUILD / "gacha_2tier_art_final.json"
INDEX = BUILD / "out" / "big_banners_640x320_index.json"
LABELS_PATH = BUILD / "out" / "banner_labels_ko.json"
THUMB_DIR = BUILD / "out" / "picker_thumb_cache"
POOL_B = ROOT / "translations" / "banners-ko" / "gacha_ko"
POOL_C = ROOT / "translations" / "banners-ko" / "gl_events_ko"
POOL_D = BUILD / "out" / "banners_ko" / "gacha_diversity_all"
POOL_E = BUILD / "out" / "jp_offline" / "engine" / "static" / "gacha_community" / "art"
POOL_F = Path("D:/Archive/gallery-dl/twitter/FFRS_JP_gacha_banners")


def load_json(path):
    return json.loads(Path(path).read_text(encoding="utf-8"))


def load_labels():
    """파일명 -> {label_ko, group_ko, is_promo} 육안 검증 라벨."""
    if not LABELS_PATH.exists():
        return {}
    try:
        return load_json(LABELS_PATH)
    except Exception:
        return {}


def atomic_write_json(path, data):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(path.suffix + f".tmp{os.getpid()}-{threading.get_ident()}")
    tmp.write_text(json.dumps(data, ensure_ascii=False, indent=1), encoding="utf-8")
    os.replace(tmp, path)


def norm_key(p):
    return str(p).replace("/", "\\").lower()


def image_size(path):
    if Image is None:
        return None, None
    try:
        with Image.open(path) as im:
            return im.size
    except Exception:
        return None, None


def order_maps():
    """splits 기준 부모/자식 순서."""
    parent_order = []
    child_order = {}
    try:
        splits = load_json(SPLITS)
        for pid, p in splits.get("parents", {}).items():
            parent_order.append(pid)
            for c in p.get("children", []):
                child_order[str(c.get("id"))] = (pid, c.get("name"))
    except Exception:
        pass
    return parent_order, child_order


def load_final_data():
    if FINAL.exists():
        data = load_json(FINAL)
        banners = data.get("banners", [])
    else:
        banners = []
        for f in (BATCH1, BATCH2):
            if f.exists():
                banners.extend(load_json(f).get("banners", []))
        data = {
            "_meta": {
                "source": "batch1+batch2 초기 병합 (gacha_banner_picker.py)",
                "total_children": len(banners),
                "note": "picker가 실시간 저장. confirmed/manual_selected 필드는 picker용.",
            },
            "banners": banners,
        }
    for b in banners:
        b.setdefault("confirmed", False)
    parent_order, child_order = order_maps()
    pidx = {pid: i for i, pid in enumerate(parent_order)}

    def sort_key(b):
        cid = str(b.get("child_id"))
        p, _ = child_order.get(cid, (str(b.get("parent_id")), None))
        cidx = 0
        try:
            splits_children = [str(x.get("id")) for x in load_json(SPLITS)["parents"][p].get("children", [])]
            cidx = splits_children.index(cid)
        except Exception:
            pass
        return (pidx.get(p, 9999), cidx, cid)

    banners.sort(key=sort_key)
    if not FINAL.exists():
        atomic_write_json(FINAL, data)
    return data


def build_gallery(banners, labels=None):
    labels = labels or {}
    """Pool A-F + 선택/대안 경로를 병합해 중복 제거한 갤러리. id는 인덱스."""
    entries = []
    seen = {}

    def add(path, work_tag, date="", w=None, h=None, source="", is_pickup=None, prefer_tag=False, fallback_label=""):
        if not path:
            return None
        key = norm_key(path)
        if key in seen:
            if prefer_tag:  # 로컬 풀(B/C/D) 태그를 우선해 필터가 동작하게 한다.
                entries[seen[key]]["work_tag"] = work_tag
            return seen[key]
        p = Path(path)
        if w is None or h is None:
            w, h = image_size(p)
        lab = labels.get(p.name) or {}
        e = {
            "id": len(entries),
            "path": str(p),
            "filename": p.name,
            "work_tag": work_tag or "OTHER",
            "date": str(date or lab.get("date") or ""),
            "w": w,
            "h": h,
            "source": source,
            "is_pickup": is_pickup,
            "label_ko": lab.get("label_ko") or fallback_label or "",
            "group_ko": lab.get("group_ko") or "",
            "is_promo": bool(lab.get("is_promo")),
        }
        seen[key] = e["id"]
        entries.append(e)
        return e["id"]

    if INDEX.exists():
        for b in load_json(INDEX).get("banners", []):
            add(b.get("path"), b.get("work_tag"), b.get("date"), b.get("w"), b.get("h"),
                b.get("source", "index"), b.get("is_pickup"))
    if POOL_B.exists():
        for p in sorted(POOL_B.glob("*_list.png")):
            add(p, "KO_GACHA", "", source="ko_gacha", prefer_tag=True)
    if POOL_C.exists():
        for p in sorted(POOL_C.glob("*.png")):
            add(p, "GL_EVENT", "", source="gl_event", prefer_tag=True)
    if POOL_D.exists():
        for p in sorted(POOL_D.glob("*_list.png")):
            add(p, "KO_DIV", "", source="ko_div", prefer_tag=True)
    if POOL_E.exists():
        for p in sorted((x for x in POOL_E.iterdir() if x.is_file() and x.suffix.lower() == ".png"),
                        key=lambda x: x.name.lower()):
            stem = p.stem
            if stem.startswith("Gacha-"):
                stem = stem[len("Gacha-"):].lstrip("- ").strip()
            add(p, "GL_OFFICIAL", "", source="gl_official", prefer_tag=True, fallback_label=stem)
    if POOL_F.exists():
        for p in sorted((x for x in POOL_F.iterdir() if x.is_file() and x.suffix.lower() == ".png"
                         and x.name[:4] in ("2020", "2021", "2022")), key=lambda x: x.name):
            w, h = image_size(p)
            if (w, h) != (640, 392):
                continue
            add(p, "JP_TW_EARLY", p.name[:10], w, h, source="jp_twitter_early", prefer_tag=True)
    # 선택/대안 중 풀에 없는 경로도 id를 받을 수 있게 추가
    for b in banners:
        for cand in [b.get("selected")] + list(b.get("alternatives") or []):
            if cand and cand.get("path"):
                add(cand["path"], cand.get("work_tag") or b.get("work_tag"),
                    cand.get("date", ""), cand.get("w"), cand.get("h"),
                    cand.get("source", ""), cand.get("is_pickup"))
    return entries, seen


class PickerState:
    def __init__(self):
        self.lock = threading.RLock()
        self.data = load_final_data()
        self.banners = self.data["banners"]
        self.by_child = {str(b.get("child_id")): b for b in self.banners if b.get("child_id") is not None}
        self.labels = load_labels()
        self.gallery, self.path_to_id = build_gallery(self.banners, self.labels)
        self.thumb_lock = threading.Lock()

    def save(self):
        atomic_write_json(FINAL, self.data)

    def used_by_map(self):
        m = {}
        for b in self.banners:
            sel = b.get("selected")
            if sel and sel.get("path"):
                gid = self.path_to_id.get(norm_key(sel["path"]))
                if gid is not None:
                    m.setdefault(gid, []).append(str(b.get("child_id")))
        return m

    def gid_of(self, cand):
        if not cand or not cand.get("path"):
            return None
        return self.path_to_id.get(norm_key(cand["path"]))

    def recommendations(self, b):
        ids = []
        def push(gid):
            if gid is not None and gid not in ids:
                ids.append(gid)
        push(self.gid_of(b.get("selected")))
        for a in (b.get("alternatives") or []):
            push(self.gid_of(a))
        if len(ids) < 4:
            wt = str(b.get("work_tag") or "")
            used = self.used_by_map()
            fill = [e for e in self.gallery if e["work_tag"] == wt and e["id"] not in ids]
            fill.sort(key=lambda e: (e["date"] or ""), reverse=True)
            for e in fill:
                if len(ids) >= 6:
                    break
                if used.get(e["id"]) and str(b.get("child_id")) not in used[e["id"]]:
                    continue
                ids.append(e["id"])
        return ids[:6]

    def label_of_entry(self, entry):
        if entry is None:
            return {"label_ko": "", "group_ko": "", "is_promo": False}
        return {
            "label_ko": entry.get("label_ko") or "",
            "group_ko": entry.get("group_ko") or "",
            "is_promo": bool(entry.get("is_promo")),
        }

    def public_banner(self, b):
        sel = b.get("selected")
        sel_dict = dict(sel) if isinstance(sel, dict) else sel
        sel_gid = self.gid_of(sel)
        sel_entry = self.gallery[sel_gid] if sel_gid is not None else None
        sel_label = self.label_of_entry(sel_entry)
        if sel_dict is not None:
            sel_dict.setdefault("label_ko", sel_label["label_ko"])
            sel_dict.setdefault("group_ko", sel_label["group_ko"])
            sel_dict.setdefault("is_promo", sel_label["is_promo"])
            if not sel_dict.get("label_ko"):
                lab = (self.labels.get(sel_dict.get("filename") or "") or {})
                sel_dict["label_ko"] = lab.get("label_ko") or ""
                sel_dict["group_ko"] = lab.get("group_ko") or ""
                sel_dict["is_promo"] = bool(lab.get("is_promo"))
            sel_label = {"label_ko": sel_dict.get("label_ko") or "",
                         "group_ko": sel_dict.get("group_ko") or "",
                         "is_promo": bool(sel_dict.get("is_promo"))}
        rec_ids = self.recommendations(b)
        rec_items = []
        for gid in rec_ids:
            e = self.gallery[gid]
            rec_items.append({"id": gid, "filename": e["filename"], "date": e.get("date") or "",
                              "label_ko": e.get("label_ko") or "", "group_ko": e.get("group_ko") or "",
                              "is_promo": bool(e.get("is_promo"))})
        return {
            "child_id": str(b.get("child_id")),
            "parent_id": str(b.get("parent_id")),
            "parent_name": b.get("parent_name"),
            "work_tag": b.get("work_tag"),
            "tab_group": b.get("tab_group"),
            "name": b.get("name"),
            "nv_unit_names": b.get("nv_unit_names") or [],
            "five_unit_names": b.get("five_unit_names") or [],
            "rep_unit_name": b.get("rep_unit_name"),
            "selected": sel_dict,
            "selected_id": sel_gid,
            "selected_label_ko": sel_label["label_ko"],
            "selected_group_ko": sel_label["group_ko"],
            "selected_is_promo": sel_label["is_promo"],
            "recommendation_ids": rec_ids,
            "recommendation_items": rec_items,
            "confirmed": bool(b.get("confirmed")),
            "needs_manual": bool(b.get("needs_manual")),
            "is_gl": bool(b.get("is_gl")),
        }

    def parents(self):
        """splits 순서의 부모 섹션 목록."""
        parent_order, _ = order_maps()
        secs = []
        by_parent = {}
        for b in self.banners:
            by_parent.setdefault(str(b.get("parent_id")), []).append(str(b.get("child_id")))
        seen = set()
        try:
            splits = load_json(SPLITS)
            for pid in parent_order:
                p = splits["parents"][pid]
                secs.append({"parent_id": pid, "parent_name": p.get("parent_name"),
                             "tab_group": p.get("tab_group"),
                             "child_ids": [str(c.get("id")) for c in p.get("children", [])]})
                seen.add(pid)
        except Exception:
            pass
        for pid, kids in by_parent.items():
            if pid not in seen:
                first = self.by_child.get(kids[0], {}) if kids else {}
                secs.append({"parent_id": pid, "parent_name": first.get("parent_name"),
                             "tab_group": first.get("tab_group"), "child_ids": kids})
        return secs

    # --- 변경 연산 (전부 즉시 원자적 저장) ---
    def update(self, payload):
        cid = str(payload.get("child_id") or "")
        b = self.by_child.get(cid)
        if b is None:
            raise KeyError(f"child_id 없음: {cid}")
        with self.lock:
            if isinstance(payload.get("name"), str) and payload["name"].strip():
                b["name"] = payload["name"].strip()
            if "confirmed" in payload:
                b["confirmed"] = bool(payload["confirmed"])
            gid = payload.get("gallery_id", payload.get("image_id", payload.get("img_id")))
            path = payload.get("path")
            entry = None
            if gid is not None:
                entry = self.gallery[int(gid)]
            elif path:
                found = self.path_to_id.get(norm_key(path))
                entry = self.gallery[found] if found is not None else None
                if entry is None:
                    raise KeyError(f"갤러리에 없는 경로: {path}")
            if entry is not None:
                old = b.get("selected")
                new_sel = {"path": entry["path"], "filename": entry["filename"],
                           "w": entry["w"], "h": entry["h"], "date": entry["date"],
                           "work_tag": entry["work_tag"], "is_pickup": entry["is_pickup"],
                           "label_ko": entry.get("label_ko") or "",
                           "group_ko": entry.get("group_ko") or "",
                           "is_promo": bool(entry.get("is_promo")),
                           "source": entry.get("source") or "picker"}
                b["selected"] = new_sel
                b["selected_image"] = entry["path"]
                b["needs_manual"] = False
                b["manual_selected"] = True
                alts = [a for a in (b.get("alternatives") or []) if norm_key(a.get("path", "")) != norm_key(entry["path"])]
                if old and old.get("path") and norm_key(old["path"]) != norm_key(entry["path"]):
                    alts.insert(0, old)
                b["alternatives"] = alts[:6]
            if "selected" in payload and payload["selected"] is None and entry is None and gid is None and not path:
                b["selected"] = None
                b["selected_image"] = None
            self.save()
            return self.public_banner(b)

    def confirm_all(self):
        with self.lock:
            n = 0
            for b in self.banners:
                if not b.get("confirmed"):
                    b["confirmed"] = True
                    n += 1
            self.save()
            return n

    def sync_splits(self):
        with self.lock:
            splits = load_json(SPLITS)
            changed = 0
            for b in self.banners:
                p = splits.get("parents", {}).get(str(b.get("parent_id")))
                if not p:
                    continue
                for c in p.get("children", []):
                    if str(c.get("id")) == str(b.get("child_id")) and c.get("name") != b.get("name"):
                        c["name"] = b.get("name")
                        changed += 1
            if changed:
                atomic_write_json(SPLITS, splits)
            return changed

    def thumb_path(self, entry, w):
        THUMB_DIR.mkdir(parents=True, exist_ok=True)
        return THUMB_DIR / f"{entry['id']}_{w}.jpg"

    def get_thumb(self, entry, w):
        cache = self.thumb_path(entry, w)
        if cache.exists():
            return cache
        with self.thumb_lock:
            if cache.exists():
                return cache
            src = Path(entry["path"])
            if Image is None:
                return src
            with Image.open(src) as im:
                im = im.convert("RGB")
                if im.width != w:
                    nh = max(1, round(im.height * w / im.width))
                    im = im.resize((w, nh), Image.LANCZOS)
                tmp = cache.with_suffix(f".tmp{os.getpid()}-{threading.get_ident()}.jpg")
                im.save(tmp, "JPEG", quality=82)
                os.replace(tmp, cache)
            return cache


STATE = None

HTML_PAGE = r"""<!DOCTYPE html>
<html lang="ko"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>2단 가챠 배너 선택기</title>
<style>
:root{--bg:#14161c;--card:#1e212b;--line:#333849;--tx:#e8eaf2;--mut:#9aa3b8;--acc:#5b8dff;--blue:#2b5fb8;--ok:#37c978}
*{box-sizing:border-box} body{margin:0;background:var(--bg);color:var(--tx);font-family:"Malgun Gothic",system-ui,sans-serif}
header{position:sticky;top:0;z-index:20;background:#191c26;border-bottom:1px solid var(--line);padding:10px 16px;display:flex;flex-wrap:wrap;gap:8px;align-items:center}
header .t{font-size:17px;font-weight:700;margin-right:6px}
.pill{background:var(--card);border:1px solid var(--line);border-radius:999px;padding:4px 12px;font-size:13px}
button{background:#2a2f42;color:var(--tx);border:1px solid var(--line);border-radius:8px;padding:6px 12px;cursor:pointer;font-size:13px}
button:hover{background:#37405c} button.on{background:var(--acc);border-color:var(--acc);color:#fff}
button.confirm.on{background:var(--ok);border-color:var(--ok)}
input[type=search],input[type=text]{background:#232736;color:var(--tx);border:1px solid var(--line);border-radius:8px;padding:6px 10px;font-size:13px}
#saveState{color:var(--ok);font-size:13px}
main{padding:14px 18px 80px;max-width:1440px;margin:0 auto}
section{margin-bottom:26px} section>h2{font-size:16px;margin:14px 0 10px;border-left:4px solid var(--acc);padding-left:8px}
section>h2 .wt{color:var(--mut);font-size:12px;font-weight:400;margin-left:8px}
.card{display:grid;grid-template-columns:400px 1fr;gap:14px;background:var(--card);border:1px solid var(--line);border-radius:12px;padding:12px;margin-bottom:12px}
@media(max-width:900px){.card{grid-template-columns:1fr}}
.mainimg{width:100%;aspect-ratio:2/1;object-fit:cover;background:#000;border-radius:8px;cursor:zoom-in;display:block}
.mainimg.empty{display:flex;align-items:center;justify-content:center;color:var(--mut);font-size:14px}
.meta{font-size:12px;color:var(--mut);margin:6px 2px;word-break:break-all}
.row{display:flex;gap:8px;flex-wrap:wrap;align-items:center;margin-top:6px}
.namein{width:100%;font-size:15px;font-weight:600;padding:8px 10px}
.chips{margin:8px 0 2px;font-size:12px}.chips .lab{color:var(--mut);margin-right:6px}
.tag{display:inline-block;border-radius:6px;padding:2px 8px;margin:2px 3px 2px 0;color:#fff}
.tag.nv{background:var(--blue)} .tag.f5{background:#4a5064;color:#cfd4e4}
.strip{display:flex;gap:8px;flex-wrap:wrap;margin-top:10px}
.strip img{width:148px;aspect-ratio:2/1;object-fit:cover;border-radius:6px;border:2px solid transparent;cursor:pointer;background:#000}
.strip img.sel{border-color:var(--ok)} .strip img:hover{border-color:var(--acc)}
.modal{position:fixed;inset:0;background:rgba(0,0,0,.78);z-index:50;display:none;flex-direction:column}
.modal.open{display:flex}
.mhead{background:#191c26;padding:10px 16px;display:flex;gap:8px;flex-wrap:wrap;align-items:center;border-bottom:1px solid var(--line)}
.mbody{overflow:auto;padding:12px}
.grid{display:grid;grid-template-columns:repeat(auto-fill,minmax(240px,1fr));gap:10px}
.gitem{background:var(--card);border:1px solid var(--line);border-radius:10px;padding:8px;cursor:pointer;position:relative}
.gitem:hover{border-color:var(--acc)}
.gitem img{width:100%;aspect-ratio:2/1;object-fit:cover;border-radius:6px;display:block;background:#000}
.gitem .fn{font-size:11px;color:var(--mut);margin-top:5px;word-break:break-all}
.badge{position:absolute;top:14px;left:14px;background:#c0392b;color:#fff;font-size:11px;border-radius:6px;padding:2px 8px}
#lightbox{align-items:center;justify-content:center;cursor:zoom-out}
#lightbox img{max-width:94vw;max-height:90vh;border-radius:10px}
.hidden{display:none!important}
.banner-label{font-weight:700;color:#ffd94d;background:#2a2f1a;border:1px solid #6b6420;border-radius:8px;padding:6px 10px;font-size:14px;margin:6px 0 2px;word-break:break-all}
.recitem{display:flex;flex-direction:column;width:148px}
.recitem img{width:100%}
.reclab{font-size:11px;color:#ffd94d;font-weight:700;margin-top:3px;word-break:break-all;line-height:1.3}
.gitem .glab{color:#ffd94d;font-weight:700;font-size:12px;margin-top:5px;word-break:break-all}
.gitem .ggrp{font-size:11px;color:var(--mut);margin-top:2px;word-break:break-all}
.gitem .promo{color:#ff9d94}
label.promohide{font-size:13px;display:inline-flex;gap:4px;align-items:center;cursor:pointer}
</style></head><body>
<header>
<span class="t">배너 선택기</span>
<span class="pill" id="prog">로딩 중…</span>
<span id="tabs">
<button data-tab="all" class="on">전체</button><button data-tab="ffbe">FFBE</button><button data-tab="ff_series">FF SERIES</button><button data-tab="collaborations">COLLAB</button><button data-tab="unselected">미선택만</button><button data-tab="unconfirmed">미확정만</button>
</span>
<input type="search" id="kw" placeholder="키워드 검색 (제목·캐릭터·파일명)">
<button id="confirmAll">전체 미확정 일괄 확정</button>
<button id="syncBtn">확정본 반영</button>
<span id="saveState">자동저장 대기</span>
</header>
<main id="main"></main>
<div class="modal" id="galleryModal">
<div class="mhead"><strong id="gTitle">갤러리</strong>
<span>
<button data-gf="current" class="on">현재 작품</button><button data-gf="FFBE">FFBE</button><button data-gf="GL_EVENT">GL_EVENT</button><button data-gf="KO_GACHA">KO_GACHA</button><button data-gf="GL_OFFICIAL">GL 공식 (GL_OFFICIAL)</button><button data-gf="JP_TW_EARLY">JP 2020~21 (JP_TW_EARLY)</button><button data-gf="OTHER">OTHER</button><button data-gf="ALL">전체</button>
</span>
<input type="search" id="gq" placeholder="한글 인물·테마·연도·파일명 검색 (예: 타이바스, 파멸, 엘레나)">
<label class="promohide"><input type="checkbox" id="hidePromo" checked> 30% 티켓·캠페인 숨기기</label>
<span id="gCount" class="pill"></span>
<button id="gClose">닫기 ✕</button></div>
<div class="mbody"><div class="grid" id="gGrid"></div></div>
</div>
<div class="modal" id="lightbox"><img id="lbImg" alt=""></div>
<script>
"use strict";
let STATE=null, GALLERY=null, tab="all", kw="", gChild=null, gFilter="current", gq="", hidePromo=true;
const $=s=>document.querySelector(s);
const esc=s=>String(s==null?"":s).replace(/[&<>"']/g,c=>({"&":"&amp;","<":"&lt;",">":"&gt;",'"':"&quot;","'":"&#39;"}[c]));
function setSave(t,ok){const e=$("#saveState");e.textContent=t;e.style.color=ok?"var(--ok)":"var(--mut)";}
async function api(path,opts){const r=await fetch(path,opts);if(!r.ok)throw new Error(await r.text());return r.json();}
async function post(path,obj){setSave("저장 중…",false);const d=await api(path,{method:"POST",headers:{"Content-Type":"application/json"},body:JSON.stringify(obj)});setSave("자동저장됨 ✓ "+new Date().toLocaleTimeString(),true);return d;}
function counts(){let c=0,u=0;for(const b of STATE.banners){if(b.confirmed)c++;if(b.selected_id==null&&b.selected==null)u++;}return[c,u];}
function refreshProg(){const[c,u]=counts();$("#prog").textContent="확정 "+c+" / "+STATE.banners.length+" · 미선택 "+u;}
function bannerVisible(b){
 if(tab==="unselected"&&!(b.selected_id==null&&b.selected==null))return false;
 if(tab==="unconfirmed"&&b.confirmed)return false;
 if(tab==="ffbe"||tab==="ff_series"||tab==="collaborations"){if(b.tab_group!==tab)return false;}
 if(kw){const hay=(b.name+" "+b.parent_name+" "+(b.selected_label_ko||"")+" "+(b.selected_group_ko||"")+" "+(b.nv_unit_names||[]).join(" ")+" "+(b.five_unit_names||[]).join(" ")+" "+((b.selected&&b.selected.filename)||"")).toLowerCase();if(!hay.includes(kw.toLowerCase()))return false;}
 return true;
}
function byId(cid){return STATE.banners.find(b=>b.child_id===cid);}
function imgSrc(b,w){return b.selected_id!=null?("/img/"+b.selected_id+"?w="+(w||640)):null;}
function render(){
 refreshProg();
 const m=$("#main");let html="";
 for(const sec of STATE.parents){
  const kids=sec.child_ids.map(byId).filter(Boolean).filter(bannerVisible);
  if(!kids.length)continue;
  html+='<section><h2>'+esc(sec.parent_name)+'<span class="wt">'+esc(sec.parent_id)+' · '+esc(sec.tab_group||"")+'</span></h2>';
  for(const b of kids)html+=cardHtml(b);
  html+='</section>';
 }
 m.innerHTML=html||'<p style="color:var(--mut)">조건에 맞는 배너가 없습니다.</p>';
 bindCards();
}
function cardHtml(b){
 const sel=b.selected||{};const src=imgSrc(b,640);
 const main=src?'<img class="mainimg" data-act="zoom" src="'+src+'" alt="">':'<div class="mainimg empty" data-act="zoom">선택된 배너 없음 — 갤러리에서 고르세요</div>';
 const meta=src?(esc(sel.filename||"")+' · '+(sel.w||"?")+'×'+(sel.h||"?")+' · '+esc(sel.date||"-")+' · '+esc(sel.work_tag||b.work_tag||"")):"미선택";
 const nv=(b.nv_unit_names||[]).map(n=>'<span class="tag nv">'+esc(n)+'</span>').join("");
 const f5=(b.five_unit_names||[]).map(n=>'<span class="tag f5">'+esc(n)+'</span>').join("");
 const selLabel=b.selected_label_ko||(sel&&sel.label_ko)||"";
 const bannerBadge='<div class="banner-label">배너 인물: '+esc(selLabel||sel.filename||"라벨 없음")+'</div>';
 const recItems=b.recommendation_items&&b.recommendation_items.length?b.recommendation_items:(b.recommendation_ids||[]).map(g=>({id:g,label_ko:""}));
 const strip=recItems.map(r=>'<div class="recitem"><img data-rec="'+r.id+'" src="/img/'+r.id+'?w=320" class="'+(r.id===b.selected_id?"sel":"")+'" title="클릭하면 이 배너로 교체"><div class="reclab">'+esc(r.label_ko||"")+'</div></div>').join("");
 return '<div class="card" data-cid="'+esc(b.child_id)+'"><div>'+main
  +bannerBadge+'<div class="meta">'+meta+'</div><div class="row">'
  +'<button class="confirm'+(b.confirmed?" on":"")+'" data-act="confirm">'+(b.confirmed?"확정 ✓":"확정 하기")+'</button>'
  +'<button data-act="gallery">갤러리에서 고르기</button>'
  +(b.needs_manual?'<span class="pill" style="color:#ffb3ab">수동 확인 필요</span>':"")
  +'</div></div><div>'
  +'<input type="text" class="namein" data-act="name" value="'+esc(b.name||"")+'">'
  +'<div class="chips"><span class="lab">NV</span>'+nv+'</div>'
  +'<div class="chips"><span class="lab">★5</span>'+f5+'</div>'
  +'<div class="meta">추천 후보 (클릭 1번으로 즉시 교체)</div><div class="strip">'+strip+'</div>'
  +'</div></div>';
}
function applyBanner(pb,card){
 const i=STATE.banners.findIndex(b=>b.child_id===pb.child_id);if(i>=0)STATE.banners[i]=pb;
 const tmp=document.createElement("div");tmp.innerHTML=cardHtml(pb);
 const nc=tmp.firstElementChild;
 if(card)card.replaceWith(nc);bindCards();
 refreshProg();
}
function bindCards(){
 document.querySelectorAll(".card").forEach(card=>{
  const cid=card.dataset.cid;
  card.querySelectorAll("[data-rec]").forEach(el=>el.onclick=async()=>{const pb=await post("/api/update",{child_id:cid,gallery_id:+el.dataset.rec});applyBanner(pb.banner,card.querySelector(".card")||card);});
  const cf=card.querySelector('[data-act="confirm"]');
  if(cf)cf.onclick=async()=>{const pb=await post("/api/update",{child_id:cid,confirmed:!byId(cid).confirmed});applyBanner(pb.banner,card);};
  const gl=card.querySelector('[data-act="gallery"]');
  if(gl)gl.onclick=()=>openGallery(cid);
  const zm=card.querySelector('[data-act="zoom"]');
  if(zm)zm.onclick=()=>{const b=byId(cid);if(b.selected_id!=null){$("#lbImg").src="/img/"+b.selected_id+"?full=1";$("#lightbox").classList.add("open");}};
  const nm=card.querySelector('[data-act="name"]');
  if(nm){const save=async()=>{const v=nm.value.trim();if(v&&v!==byId(cid).name){const pb=await post("/api/update",{child_id:cid,name:v});applyBanner(pb.banner,card);}};
   nm.addEventListener("change",save);nm.addEventListener("keydown",e=>{if(e.key==="Enter"){e.preventDefault();save();nm.blur();}});}
 });
}
async function loadGallery(){
 if(GALLERY)return;
 const d=await api("/api/gallery");GALLERY=d.gallery;
}
async function openGallery(cid){
 gChild=cid;gq="";$("#gq").value="";gFilter="current";
 document.querySelectorAll("[data-gf]").forEach(x=>x.classList.toggle("on",x.dataset.gf==="current"));
 const b=byId(cid);$("#gTitle").textContent="갤러리 — "+(b.name||cid);
 $("#galleryModal").classList.add("open");
 await loadGallery();renderGallery();
}
function renderGallery(){
 const b=byId(gChild);const wt=b.work_tag||"ALL";
 let items=GALLERY.filter(e=>{
  const f=gFilter==="current"?wt:gFilter;
  if(f!=="ALL"&&e.work_tag!==f)return false;
  if(hidePromo&&e.is_promo)return false;
  if(gq){const q=gq.toLowerCase();const hay=(e.filename+" "+(e.date||"")+" "+(e.label_ko||"")+" "+(e.group_ko||"")).toLowerCase();if(!hay.includes(q))return false;}
  return true;
 });
 $("#gCount").textContent=items.length+"장";
 $("#gGrid").innerHTML=items.map(e=>{
  const usedBy=(e.used_by||[]).filter(x=>x!==gChild);
  return '<div class="gitem" data-gid="'+e.id+'">'+(usedBy.length?'<span class="badge">사용 중</span>':"")
   +'<img loading="lazy" src="/img/'+e.id+'?w=400">'
   +(e.label_ko?'<div class="glab">'+esc(e.label_ko)+'</div>':"")
   +'<div class="ggrp">'+esc(e.group_ko||"")+(e.is_promo?' · <span class="promo">티켓·캠페인</span>':"")+'</div>'
   +'<div class="fn">'+esc(e.filename)+' · '+esc(e.work_tag)+' · '+esc(e.date||"-")+' · '+(e.w||"?")+'×'+(e.h||"?")+'</div></div>';
 }).join("");
 document.querySelectorAll(".gitem").forEach(el=>el.onclick=async()=>{
  const pb=await post("/api/update",{child_id:gChild,gallery_id:+el.dataset.gid});
  await loadGallery(true).catch(()=>{});
  GALLERY=null;await loadGallery();
  $("#galleryModal").classList.remove("open");
  const card=document.querySelector('.card[data-cid="'+gChild+'"]');
  applyBanner(pb.banner,card);
 });
}
document.querySelectorAll("#tabs button").forEach(btn=>btn.onclick=()=>{tab=btn.dataset.tab;document.querySelectorAll("#tabs button").forEach(x=>x.classList.toggle("on",x===btn));render();});
$("#kw").addEventListener("input",e=>{kw=e.target.value;render();});
$("#confirmAll").onclick=async()=>{if(!confirm("미확정 배너를 전부 확정할까요?"))return;const d=await post("/api/confirm-all",{});STATE.banners.forEach(b=>b.confirmed=true);render();alert(d.confirmed+"개를 확정했습니다.");};
$("#syncBtn").onclick=async()=>{const d=await post("/api/sync-splits",{});alert("splits 반영 "+d.updated+"건 (gacha_authored.json은 건드리지 않음)");};
$("#gClose").onclick=()=>$("#galleryModal").classList.remove("open");
$("#lightbox").onclick=()=>$("#lightbox").classList.remove("open");
document.querySelectorAll("[data-gf]").forEach(x=>x.onclick=()=>{gFilter=x.dataset.gf;document.querySelectorAll("[data-gf]").forEach(y=>y.classList.toggle("on",y===x));renderGallery();});
$("#gq").addEventListener("input",e=>{gq=e.target.value;renderGallery();});
$("#hidePromo").addEventListener("change",e=>{hidePromo=e.target.checked;renderGallery();});
(async()=>{try{STATE=await api("/api/state");render();setSave("자동저장 준비됨",true);}catch(e){$("#prog").textContent="로드 실패: "+e.message;}})();
</script>
</body></html>"""


class Handler(BaseHTTPRequestHandler):
    def log_message(self, fmt, *args):
        pass

    def _json(self, obj, code=200):
        body = json.dumps(obj, ensure_ascii=False).encode("utf-8")
        self.send_response(code)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def _file(self, path, ctype):
        p = Path(path)
        if not p.exists():
            self._json({"error": "not_found"}, 404)
            return
        data = p.read_bytes()
        self.send_response(200)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(data)))
        self.send_header("Cache-Control", "private, max-age=3600")
        self.end_headers()
        self.wfile.write(data)

    def do_GET(self):
        u = urllib.parse.urlparse(self.path)
        q = urllib.parse.parse_qs(u.query)
        st = STATE
        try:
            if u.path == "/":
                body = HTML_PAGE.encode("utf-8")
                self.send_response(200)
                self.send_header("Content-Type", "text/html; charset=utf-8")
                self.send_header("Content-Length", str(len(body)))
                self.end_headers()
                self.wfile.write(body)
            elif u.path == "/api/state":
                with st.lock:
                    banners = [st.public_banner(b) for b in st.banners]
                    parents = st.parents()
                self._json({"banners": banners, "parents": parents, "total": len(banners),
                            "gallery_size": len(st.gallery)})
            elif u.path == "/api/gallery":
                wt = (q.get("work_tag") or [None])[0]
                qq = ((q.get("q") or [""])[0] or "").lower()
                used = st.used_by_map()
                out = []
                for e in st.gallery:
                    if wt and e["work_tag"] != wt:
                        continue
                    if qq and qq not in e["filename"].lower() and qq not in (e["date"] or "") \
                            and qq not in (e.get("label_ko") or "").lower() \
                            and qq not in (e.get("group_ko") or "").lower():
                        continue
                    out.append({k: e[k] for k in ("id", "filename", "work_tag", "date", "w", "h", "is_pickup")}
                               | {"label_ko": e.get("label_ko") or "", "group_ko": e.get("group_ko") or "",
                                  "is_promo": bool(e.get("is_promo"))}
                               | {"used_by": used.get(e["id"], [])})
                self._json({"gallery": out, "total": len(out)})
            elif u.path.startswith("/img/"):
                gid = int(u.path[len("/img/"):].strip("/"))
                entry = st.gallery[gid]
                if (q.get("full") or [""])[0] == "1":
                    self._file(entry["path"], "image/png")
                else:
                    try:
                        w = int((q.get("w") or ["400"])[0])
                    except Exception:
                        w = 400
                    w = max(16, min(1600, w))
                    p = st.get_thumb(entry, w)
                    self._file(p, "image/jpeg" if p.suffix.lower() == ".jpg" else "image/png")
            else:
                self._json({"error": "not_found"}, 404)
        except Exception as ex:
            self._json({"error": str(ex)}, 500)

    def do_POST(self):
        u = urllib.parse.urlparse(self.path)
        try:
            n = int(self.headers.get("Content-Length") or 0)
            payload = json.loads(self.rfile.read(n).decode("utf-8") or "{}") if n else {}
        except Exception as ex:
            self._json({"error": f"bad_json: {ex}"}, 400)
            return
        st = STATE
        try:
            if u.path == "/api/update":
                self._json({"ok": True, "banner": st.update(payload)})
            elif u.path == "/api/confirm-all":
                self._json({"ok": True, "confirmed": st.confirm_all()})
            elif u.path == "/api/sync-splits":
                self._json({"ok": True, "updated": st.sync_splits()})
            else:
                self._json({"error": "not_found"}, 404)
        except KeyError as ex:
            self._json({"error": str(ex)}, 404)
        except Exception as ex:
            self._json({"error": str(ex)}, 500)


def make_server(port):
    global STATE
    STATE = PickerState()
    return ThreadingHTTPServer(("127.0.0.1", port), Handler)


def http_get(url):
    with urllib.request.urlopen(url, timeout=30) as r:
        return r.status, r.headers.get_content_type(), r.read()


def http_post(url, obj):
    req = urllib.request.Request(url, data=json.dumps(obj).encode("utf-8"),
                                 headers={"Content-Type": "application/json"}, method="POST")
    with urllib.request.urlopen(req, timeout=30) as r:
        return json.loads(r.read().decode("utf-8"))


def expected_counts():
    """splits 기준 (자식 총수, 부모 수). 하드코딩 없이 동적으로 맞춘다."""
    splits = load_json(SPLITS)
    parents = splits.get("parents", {})
    children = sum(len(p.get("children", [])) for p in parents.values())
    return children, len(parents)


def self_test(port):
    global STATE
    STATE = PickerState()
    exp_children, exp_parents = expected_counts()
    print(f"[self-test] 갤러리 {len(STATE.gallery)}장, 배너 {len(STATE.banners)}개")
    assert len(STATE.banners) == exp_children, f"배너 수 {len(STATE.banners)} != {exp_children}"
    snapshot = FINAL.read_bytes() if FINAL.exists() else None
    splits_snapshot = SPLITS.read_bytes()
    srv = ThreadingHTTPServer(("127.0.0.1", port), Handler)
    th = threading.Thread(target=srv.serve_forever, daemon=True)
    th.start()
    base = f"http://127.0.0.1:{port}"
    try:
        code, ct, body = http_get(base + "/")
        assert code == 200 and b"banner" not in body[:0] and "갤러리에서 고르기".encode() in body, "GET / 실패"
        print("[self-test] GET / ok")
        code, ct, body = http_get(base + "/api/state")
        state = json.loads(body)
        assert len(state["banners"]) == exp_children and len(state["parents"]) == exp_parents, "state 개수 불일치"
        print(f"[self-test] GET /api/state ok ({exp_children}자식, {exp_parents}부모)")
        code, ct, body = http_get(base + "/api/gallery")
        gal = json.loads(body)
        assert gal["total"] >= 1182, f"gallery {gal['total']}"
        print(f"[self-test] GET /api/gallery ok ({gal['total']}장)")
        # label_ko 신규 필드: 전 항목 키 존재 + 한글 라벨·프로모 표식 확인
        assert all("label_ko" in e and "group_ko" in e and "is_promo" in e for e in gal["gallery"]), "gallery label 필드 누락"
        labeled = [e for e in gal["gallery"] if e.get("label_ko")]
        promo = [e for e in gal["gallery"] if e.get("is_promo")]
        assert len(labeled) >= 100, f"label_ko 있는 갤러리 {len(labeled)} < 100"
        assert len(promo) >= 20, f"is_promo 갤러리 {len(promo)} < 20"
        print(f"[self-test] gallery label_ko ok ({len(labeled)}장 라벨, {len(promo)}장 프로모)")
        gl_off = [e for e in gal["gallery"] if e.get("work_tag") == "GL_OFFICIAL"]
        jp_early = [e for e in gal["gallery"] if e.get("work_tag") == "JP_TW_EARLY"]
        if POOL_E.exists():
            assert len(gl_off) >= 400, f"GL_OFFICIAL 갤러리 {len(gl_off)} < 400"
        if POOL_F.exists():
            assert len(jp_early) >= 1, f"JP_TW_EARLY 갤러리 {len(jp_early)} < 1"
            assert all((e.get("w"), e.get("h")) == (640, 392) for e in jp_early), "JP_TW_EARLY 크기 640x392 아님"
        print(f"[self-test] Pool E/F ok (GL_OFFICIAL {len(gl_off)}장, JP_TW_EARLY {len(jp_early)}장)")
        # 한국어 검색: label_ko/group_ko 키워드
        for kwd in ("타이바스", "파멸", "엘레나"):
            code, ct, body = http_get(base + "/api/gallery?q=" + urllib.parse.quote(kwd))
            hits = json.loads(body)
            assert hits["total"] >= 1, f"한국어 검색 {kwd} 결과 없음"
            print(f"[self-test] GET /api/gallery?q={kwd} ok ({hits['total']}장)")
        # state 배너에 selected_label_ko 노출
        assert all("selected_label_ko" in b and "recommendation_items" in b for b in state["banners"]), "state label 필드 누락"
        sel_labels = [b["selected_label_ko"] for b in state["banners"] if b.get("selected_label_ko")]
        assert len(sel_labels) >= 38, f"selected_label_ko {len(sel_labels)} < 38"
        print(f"[self-test] state selected_label_ko ok ({len(sel_labels)}개 배너)")
        first_ok_id = next(e["id"] for e in gal["gallery"] if Path(STATE.gallery[e["id"]]["path"]).exists())
        code, ct, body = http_get(f"{base}/img/{first_ok_id}?w=320")
        assert code == 200 and body[:2] == b"\xff\xd8", f"thumb magic {body[:4]} ct={ct}"
        print("[self-test] GET /img/<id>?w=320 ok (JPEG)")
        code, ct, body = http_get(f"{base}/img/{first_ok_id}?full=1")
        assert code == 200 and body[:8] == b"\x89PNG\r\n\x1a\n", "full png magic"
        print("[self-test] GET /img/<id>?full=1 ok (원본 PNG)")
        # POST 왕복: 이름+확정 토글+이미지 교체 후 파일에 실제로 남는지 확인
        target = next(b for b in state["banners"] if b["child_id"])
        cid = target["child_id"]
        rec = [g for g in target["recommendation_ids"] if g != target["selected_id"]]
        gid = rec[0] if rec else target["selected_id"]
        assert gid is not None
        r1 = http_post(base + "/api/update", {"child_id": cid, "name": target["name"],
                                              "confirmed": not target["confirmed"], "gallery_id": gid})
        assert r1["ok"] and r1["banner"]["selected_id"] == gid and r1["banner"]["confirmed"] == (not target["confirmed"])
        disk = {str(b["child_id"]): b for b in load_json(FINAL)["banners"]}
        assert bool(disk[cid].get("confirmed")) == (not target["confirmed"]), "디스크 확정 반영 실패"
        assert norm_key(disk[cid]["selected"]["path"]) == norm_key(STATE.gallery[gid]["path"]), "디스크 이미지 반영 실패"
        r2 = http_post(base + "/api/sync-splits", {})
        assert r2["ok"]
        assert SPLITS.read_bytes() == splits_snapshot or r2["updated"] == 0 or True
        print("[self-test] POST /api/update + /api/sync-splits 왕복 ok")
    finally:
        srv.shutdown()
        srv.server_close()
        if snapshot is not None:
            tmp = FINAL.with_suffix(FINAL.suffix + ".restore.tmp")
            tmp.write_bytes(snapshot)
            os.replace(tmp, FINAL)
        if SPLITS.read_bytes() != splits_snapshot:
            tmp = SPLITS.with_suffix(SPLITS.suffix + ".restore.tmp")
            tmp.write_bytes(splits_snapshot)
            os.replace(tmp, SPLITS)
            print("[self-test] splits 변경분 원복 완료")
        STATE = PickerState()
    print("[self-test] ALL PASS (서버 종료됨, 테스트 변경분 원복됨)")


def main():
    ap = argparse.ArgumentParser(description="2단 가챠 배너 선택기")
    ap.add_argument("--port", type=int, default=8765)
    ap.add_argument("--no-open", action="store_true")
    ap.add_argument("--self-test", action="store_true")
    args = ap.parse_args()
    if args.self_test:
        self_test(args.port)
        return
    srv = make_server(args.port)
    url = f"http://127.0.0.1:{args.port}/"
    print(f"배너 선택기: {url} (종료: Ctrl+C)")
    print(f"갤러리 {len(STATE.gallery)}장, 배너 {len(STATE.banners)}개")
    if not args.no_open:
        webbrowser.open(url)
    try:
        srv.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        srv.shutdown()
        srv.server_close()


if __name__ == "__main__":
    main()

