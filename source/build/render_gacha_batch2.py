# -*- coding: utf-8 -*-
"""Batch2 검수 HTML 4종 생성.

- build/out/gacha_2tier_batch2_all.html : 12부모 57자식 전체 (선택+대안3)
- 대화창 html_render용 경량 시트 3종 (각 400KB 이하, 선택+대안2):
  build/out/gacha_2tier_batch2_partA.html (23) / partB.html (20) / partC.html (14)
썸네일은 Pillow JPEG base64 임베드. 경량 시트는 너비/품질을 낮춰 400KB를 맞춘다.
실행: python -I -X utf8 build/render_gacha_batch2.py
"""
import base64
import html as H
import io
import json
from collections import defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
BUILD = ROOT / "build"
OUT = BUILD / "out"
_cache = {}


def thumb(path, width, quality):
    key = (path, width, quality)
    if key in _cache:
        return _cache[key]
    uri = ""
    try:
        from PIL import Image
        im = Image.open(path).convert("RGB")
        if im.width > width:
            im = im.resize((width, max(1, int(im.height * width / im.width))), Image.LANCZOS)
        buf = io.BytesIO()
        im.save(buf, "JPEG", quality=quality, optimize=True)
        uri = "data:image/jpeg;base64," + base64.b64encode(buf.getvalue()).decode()
    except Exception:
        uri = ""
    _cache[key] = uri
    return uri


def fig(entry, label, width, quality):
    if not entry:
        return f'<figure class="cell empty"><figcaption>{H.escape(label)} 없음</figcaption></figure>'
    uri = thumb(entry["path"], width, quality)
    img = f'<img alt="" loading="lazy" src="{uri}">' if uri else '<div class="noimg">이미지 없음</div>'
    meta = f"{entry['w']}x{entry['h']} · {H.escape(entry.get('date') or '-')} · {H.escape(entry['filename'])}"
    return (f'<figure class="cell"><div class="lab">{H.escape(label)} '
            f'<span class="sc">{entry.get("score", 0)}점</span></div>{img}'
            f'<figcaption>{meta}</figcaption></figure>')


def child_row(r, width, quality, n_alt):
    alts = r.get("alternatives", [])[:n_alt]
    sel_label = "1순위 선택" if r.get("selected") else "1순위 수동확인(GL)"
    cells = [fig(r.get("selected"), sel_label, width, quality)]
    for i, a in enumerate(alts, 1):
        cells.append(fig(a, f"대안 {i}", width, quality))
    nv = ", ".join(r.get("nv_unit_names", []))
    five = ", ".join(r.get("five_unit_names", []))
    anchor = f" · 앵커 {r.get('anchor_date') or '-'}" if r.get("anchor_date") else ""
    manual = ' <b>needs_manual</b>' if r.get("needs_manual") else ""
    info = (f'<div class="info"><h4>{H.escape(r["name"])}{manual}</h4>'
            f'<div class="meta">자식 {H.escape(r["child_id"])} · 부모 {H.escape(r["parent_id"])} · Part {H.escape(r.get("part", ""))}{H.escape(anchor)}</div>'
            f'<div class="nv"><b>NV</b> {H.escape(nv)}</div>'
            + (f'<div class="five"><b>★5</b> {H.escape(five)}</div>' if five else "")
            + f'<div class="rep">대표 {H.escape(r.get("rep_unit_name", ""))}</div></div>')
    return f'<article class="row">{info}<div class="cells">{"".join(cells)}</div></article>'


def page(rows, title, subtitle, width, quality, n_alt, theme_vars):
    byp = defaultdict(list)
    for r in rows:
        byp[r["parent_id"]].append(r)
    sections = []
    for pid, rs in byp.items():
        p = rs[0]
        body = "".join(child_row(r, width, quality, n_alt) for r in rs)
        sections.append(
            f'<section class="grp"><h3>{H.escape(p["parent_name"])}</h3>'
            f'<div class="meta">부모 {H.escape(pid)} · Part {H.escape(p.get("part", ""))} · 자식 {len(rs)}개</div>'
            f'{body}</section>')
    if theme_vars:
        style = """
.wrap{font-family:var(--font-sans);color:var(--foreground)}
h3{font-size:15px;margin:14px 0 2px}.stats,.meta,.rep,.five{color:var(--muted-foreground);font-size:11px}
.grp{margin:0 0 8px}.row{background:var(--card);color:var(--card-foreground);border:1px solid var(--border);border-radius:var(--radius);padding:8px;margin-top:8px}
.cells{display:flex;gap:8px;flex-wrap:wrap;margin-top:6px}.cell{margin:0}
.cell img{width:200px;max-width:100%;border-radius:6px;display:block}
.lab{font-size:11px;font-weight:700}.sc{color:var(--primary)}
figcaption{font-size:10px;color:var(--muted-foreground);max-width:200px;word-break:break-all}
h4{font-size:12px;margin:0 0 2px}.nv{font-size:11px;margin-top:2px}.noimg{color:var(--muted-foreground)}
"""
    else:
        style = """
body{margin:0;font-family:sans-serif;background:#111827;color:#e5e7eb}
header.top{padding:14px 18px;border-bottom:1px solid #374151}
h1{font-size:17px;margin:0 0 4px}.stats{color:#9ca3af;font-size:12px}
.grp{padding:10px 18px;border-bottom:1px solid #1f2937}h3{margin:6px 0 2px}
.meta,.rep,.five,figcaption{color:#9ca3af;font-size:11px}
.row{background:#1f2937;border-radius:10px;padding:10px;margin-top:10px}
.cells{display:flex;gap:10px;flex-wrap:wrap;margin-top:6px}.cell{margin:0}
.cell img{width:300px;max-width:100%;border-radius:6px;display:block}
.lab{font-size:12px;font-weight:700}.sc{color:#93c5fd}
figcaption{max-width:300px;word-break:break-all;margin-top:2px}
h4{font-size:13px;margin:0 0 2px}.nv{font-size:12px;margin-top:2px}.noimg{color:#9ca3af}
"""
    head = ("<!doctype html><html lang=\"ko\"><head><meta charset=\"utf-8\">"
            "<title>" + H.escape(title) + "</title><style>" + style + "</style></head><body>")
    top_open = "" if theme_vars else '<header class="top">'
    top_close = "" if theme_vars else "</header>"
    wrap_open = '<div class="wrap">' if theme_vars else ""
    wrap_close = "</div>" if theme_vars else ""
    return (head + top_open
            + "<h1>" + H.escape(title) + '</h1><div class="stats">' + H.escape(subtitle) + "</div>"
            + top_close + "<main>" + wrap_open + "".join(sections) + wrap_close
            + "</main></body></html>")


def write_under(path, rows, title, subtitle, n_alt):
    html_text = ""
    width = quality = 0
    for width, quality in [(220, 62), (200, 58), (180, 55), (160, 50), (140, 45), (120, 40), (110, 38), (100, 35), (90, 32)]:
        _cache.clear()
        html_text = page(rows, title, subtitle, width, quality, n_alt, theme_vars=True)
        if len(html_text.encode("utf-8")) <= 400_000:
            break
    path.write_text(html_text, encoding="utf-8")
    return path, len(html_text.encode("utf-8")), width, quality


def main():
    plan = json.loads((BUILD / "gacha_2tier_art_batch2.json").read_text(encoding="utf-8"))
    rows = plan["banners"]
    meta = plan["_meta"]
    OUT.mkdir(parents=True, exist_ok=True)
    stats = (f"부모 {meta['total_parents']} · 자식 {meta['total_children']} · 매칭 {meta['matched']} · "
             f"640x320 {meta['exact_640x320']} · needs_manual {meta['needs_manual']} · "
             f"부모내중복 {meta['dup_in_parent']} · 스텝업 선택 {meta.get('stepup_in_selected', '?')}건 · "
             f"대안 {meta.get('stepup_in_alternatives', '?')}건 · 640x170 없음")

    _cache.clear()
    all_html = page(rows, "2단 가챠 Batch2 전체 검수 (FFBE 57자식)", stats, width=300, quality=72, n_alt=3, theme_vars=False)
    all_path = OUT / "gacha_2tier_batch2_all.html"
    all_path.write_text(all_html, encoding="utf-8")

    results = [("all", all_path, all_path.stat().st_size)]
    for part, label in [("A", "스토리·주년"), ("B", "마장·환수·계절"), ("C", "GL 오리지널 I·II")]:
        part_rows = [r for r in rows if r.get("part") == part]
        path, size, w, q = write_under(
            OUT / f"gacha_2tier_batch2_part{part}.html", part_rows,
            f"Batch2 Part{part} 검수 ({label} {len(part_rows)}자식)", stats, n_alt=2)
        results.append((f"part{part}", path, size))
        print(f"part{part}: thumb w{w} q{q} rows={len(part_rows)}")
    for name, path, size in results:
        print(f"{name}: {path} {size} bytes ({size/1024:.0f} KB)")
    print(stats)


if __name__ == "__main__":
    main()
