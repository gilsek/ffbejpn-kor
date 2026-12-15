# -*- coding: utf-8 -*-
"""build/gacha_2tier_art_plan.json으로 시각 검수 HTML 2종을 생성한다.
A: build/out/gacha_2tier_preview.html - 전체 143개, 다크 UI, 탭 필터
B: build/out/gacha_2tier_preview_sample.html - 대표 6그룹, 테마 변수, 500KB 이하 목표
썸네일은 Pillow로 width 320 JPEG q75 축소 후 base64 임베드(캐시 재사용).
"""
import json, os, io, base64, html as H
from collections import Counter, defaultdict

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
def P(*a): return os.path.join(ROOT, *a)

_cache = {}
def thumb(path, width=320, quality=75):
    key = (path, width, quality)
    if key in _cache: return _cache[key]
    uri = ""
    try:
        from PIL import Image
        im = Image.open(path).convert("RGB")
        if im.width > width:
            im = im.resize((width, max(1, int(im.height * width / im.width))), Image.LANCZOS)
        buf = io.BytesIO(); im.save(buf, "JPEG", quality=quality, optimize=True)
        uri = "data:image/jpeg;base64," + base64.b64encode(buf.getvalue()).decode()
    except Exception:
        uri = ""
    _cache[key] = uri
    return uri

def unit_names(plan):
    names = {}
    fp = P("build/engine_overlay/jp_unit_names_ko.json")
    if os.path.exists(fp):
        try: names = json.load(open(fp, encoding="utf-8"))
        except Exception: names = {}
    return names

SAMPLE_PARENTS = ["99100001", "99100004", "99210007", "99210010", "99920012", "99920037"]

def card(r, names, width=320, quality=75):
    uri = thumb(r["selected_image"], width, quality)
    img = f'<img alt="" loading="lazy" src="{uri}">' if uri else '<div class="noimg">이미지 없음</div>'
    badges = f'<span class="bd nv">NV {r["nv_count"]}</span> <span class="bd s5">★5 {r["star5_count"]}</span>'
    units = ", ".join(names.get(str(u), str(u)) for u in r.get("units", []))
    return (f'<article class="card" data-fallback="{"1" if r["match_type"]=="parent_fallback" else "0"}">{img}'
            f'<h4>{H.escape(r["name"])}</h4><div class="meta">ID {H.escape(r["child_id"])} {badges}</div>'
            f'<div class="rep">대표: {H.escape(r["rep_unit_name"])}</div>'
            f'<div class="units">{H.escape(units)}</div>'
            f'<div><span class="src">{H.escape(r["match_type"])}</span> <span class="score">{r["score"]}점</span></div></article>')

def group_sections(rows, names, width=320, quality=75, only_parents=None):
    byp = defaultdict(list)
    for r in rows: byp[r["parent_id"]].append(r)
    out = []
    for pid, rs in byp.items():
        if only_parents and pid not in only_parents: continue
        p = rs[0]
        puri = thumb(p["parent_image"], width, quality) if p.get("parent_image") else ""
        pimg = f'<img alt="" loading="lazy" src="{puri}">' if puri else ""
        cards = "".join(card(r, names, width, quality) for r in rs)
        out.append(f'<section class="grp" data-tab="{H.escape(p["tab_group"])}" data-hasfb="{"1" if any(r["match_type"]=="parent_fallback" for r in rs) else "0"}">'
                   f'<header><div class="pimg">{pimg}</div><div><h3>{H.escape(p["parent_name"])}</h3>'
                   f'<div class="meta">부모 {H.escape(pid)} · {H.escape(p["tab_group"])} · 자식 {len(rs)}개</div></div></header>'
                   f'<div class="grid">{cards}</div></section>')
    return "".join(out)

def main():
    plan = json.load(open(P("build/gacha_2tier_art_plan.json"), encoding="utf-8"))
    rows = plan["banners"]; meta = plan["_meta"]
    names = unit_names(plan)
    by_type = Counter(r["match_type"] for r in rows)
    unique = len(set(r["selected_image"] for r in rows if r["match_type"] != "parent_fallback"))
    stats = (f'직행 {meta["direct_count"]} · 분할 부모 {meta["split_parent_count"]} · 2단 자식 {len(rows)} · '
             f'고유 매칭 {unique} ({unique/len(rows)*100:.1f}%) · Fallback {by_type.get("parent_fallback",0)} · '
             + " · ".join(f"{k} {v}" for k, v in sorted(by_type.items())))

    # A 전체
    body = group_sections(rows, names)
    page_a = f"""<!doctype html><html lang="ko"><head><meta charset="utf-8"><title>2단 가챠 배너 매칭 검수</title>
<style>
body{{margin:0;font-family:sans-serif;background:#111827;color:#e5e7eb}}
header.top{{padding:16px 20px;position:sticky;top:0;background:#111827;z-index:2;border-bottom:1px solid #374151}}
h1{{font-size:18px;margin:0 0 6px}} .stats{{color:#9ca3af;font-size:13px}}
.tabs button{{margin:6px 6px 0 0;padding:6px 12px;border-radius:999px;border:1px solid #4b5563;background:#1f2937;color:#e5e7eb;cursor:pointer}}
.tabs button.on{{background:#2563eb}}
.grp{{padding:16px 20px;border-bottom:1px solid #1f2937}} .grp header{{display:flex;gap:14px;align-items:center}}
.pimg img{{width:280px;border-radius:8px}} h3{{margin:0}} .meta,.rep,.units{{color:#9ca3af;font-size:12px;margin-top:3px}}
.grid{{display:grid;grid-template-columns:repeat(auto-fill,minmax(240px,1fr));gap:12px;margin-top:12px}}
.card{{background:#1f2937;border-radius:10px;padding:10px}} .card img{{width:100%;border-radius:6px}}
.card h4{{font-size:13px;margin:8px 0 2px}} .bd{{background:#374151;border-radius:4px;padding:1px 6px;color:#e5e7eb}}
.nv{{background:#7c2d12}} .s5{{background:#713f12}} .src{{color:#93c5fd;font-size:12px}} .score{{color:#9ca3af;font-size:12px}}
.noimg{{color:#9ca3af;padding:20px;text-align:center}} .hide{{display:none}}
</style></head><body>
<header class="top"><h1>2단 가챠 공식 배너 매칭 검수 (143개)</h1><div class="stats">{H.escape(stats)}</div>
<div class="tabs" id="tabs">
<button data-f="all" class="on">전체</button><button data-f="ffbe">FFBE</button><button data-f="ff_series">FF SERIES</button><button data-f="collaborations">COLLAB</button><button data-f="fallback">Fallback만</button>
</div></header>
<main id="main">{body}</main>
<script>
document.getElementById('tabs').addEventListener('click',e=>{{const b=e.target.closest('button');if(!b)return;
document.querySelectorAll('#tabs button').forEach(x=>x.classList.toggle('on',x===b));const f=b.dataset.f;
document.querySelectorAll('.grp').forEach(g=>{{let show=true;
if(f==='fallback'){{show=g.dataset.hasfb==='1';g.querySelectorAll('.card').forEach(c=>c.classList.toggle('hide',c.dataset.fallback!=='1'));}}
else{{g.querySelectorAll('.card').forEach(c=>c.classList.remove('hide'));show=(f==='all'||g.dataset.tab===f);}}
g.classList.toggle('hide',!show);}});}});
</script></body></html>"""
    out_a = P("build/out/gacha_2tier_preview.html")
    os.makedirs(os.path.dirname(out_a), exist_ok=True)
    with open(out_a, "w", encoding="utf-8") as f: f.write(page_a)

    # B 샘플 (테마 변수, 고정 배경 금지)
    _cache.clear()
    body_b = group_sections(rows, names, width=240, quality=65, only_parents=set(SAMPLE_PARENTS))
    page_b = f"""<!doctype html><html lang="ko"><head><meta charset="utf-8"><title>2단 가챠 배너 샘플</title>
<style>
.wrap{{font-family:var(--font-sans);color:var(--foreground)}}
.stats{{color:var(--muted-foreground);font-size:13px;margin:4px 0 12px}}
.grp{{margin:0 0 18px}} .grp header{{display:flex;gap:12px;align-items:center}}
.pimg img{{width:220px;border-radius:var(--radius)}} h3{{margin:0}}
.grid{{display:grid;grid-template-columns:repeat(auto-fill,minmax(180px,1fr));gap:10px;margin-top:10px}}
.card{{background:var(--card);color:var(--card-foreground);border:1px solid var(--border);border-radius:var(--radius);padding:8px}}
.card img{{width:100%;border-radius:6px}} .card h4{{font-size:12px;margin:6px 0 2px}}
.meta,.rep,.units{{color:var(--muted-foreground);font-size:11px;margin-top:2px}}
.bd{{background:var(--secondary);color:var(--secondary-foreground);border-radius:4px;padding:1px 5px}}
.src{{color:var(--primary);font-size:11px}}
</style></head><body><div class="wrap"><h3>2단 가챠 배너 매칭 샘플</h3>
<div class="stats">{H.escape(stats)}</div>{body_b}</div></body></html>"""
    out_b = P("build/out/gacha_2tier_preview_sample.html")
    with open(out_b, "w", encoding="utf-8") as f: f.write(page_b)
    print(f"A {out_a} {os.path.getsize(out_a)/1024/1024:.2f} MB")
    print(f"B {out_b} {os.path.getsize(out_b)/1024:.0f} KB")
    print(stats)

if __name__ == "__main__":
    main()
