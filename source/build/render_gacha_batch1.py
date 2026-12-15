# -*- coding: utf-8 -*-
"""Batch1 검수 HTML 3종 생성.

- build/out/gacha_2tier_batch1_all.html : 15부모 40자식 전체 (선택+대안3)
- build/out/gacha_2tier_batch1_revised.html : FFVII(4)+FFX(3)+성검전설(3) 10자식 집중 비교 (선택+대안3, 400KB 이하)
- build/out/gacha_2tier_batch1_ff_rest.html : FFIV/FFV/FFVIII/FFXII/FF13/환영전쟁 14자식 (선택+대안3, 400KB 이하)
썸네일은 Pillow JPEG base64 임베드. 작은 시트는 너비/품질을 낮춰 400KB를 맞춘다.
실행: python -I -X utf8 build/render_gacha_batch1.py
"""
import base64
import html as H
import io
import json
import os
from collections import defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
BUILD = ROOT / "build"
OUT = BUILD / "out"
REVISED_PARENTS = {"99210007", "99210010", "99920012"}  # FFVII FFX 성검전설
FF_REST_PARENTS = {"99210004", "99210005", "99210008", "99210012", "99210013", "99211010"}  # FFIV FFV FFVIII FFXII FF13 환영전쟁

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
    cells = [fig(r.get("selected"), "1순위 선택", width, quality)]
    for i, a in enumerate(alts, 1):
        cells.append(fig(a, f"대안 {i}", width, quality))
    nv = ", ".join(r.get("nv_unit_names", []))
    five = ", ".join(r.get("five_unit_names", []))
    info = (f'<div class="info"><h4>{H.escape(r["name"])}</h4>'
            f'<div class="meta">자식 {H.escape(r["child_id"])} · 부모 {H.escape(r["parent_id"])} · {H.escape(r["work_tag"])}</div>'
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
            f'<div class="meta">부모 {H.escape(pid)} · {H.escape(p["tab_group"])} · {H.escape(p["work_tag"])} · 자식 {len(rs)}개</div>'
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
    # 400KB 이하가 될 때까지 너비/품질 축소
    for width, quality in [(220, 62), (200, 58), (180, 55), (160, 50), (140, 45), (120, 40), (110, 38), (100, 35), (90, 32)]:
        _cache.clear()
        html_text = page(rows, title, subtitle, width, quality, n_alt, theme_vars=True)
        if len(html_text.encode("utf-8")) <= 400_000:
            break
    path.write_text(html_text, encoding="utf-8")
    return path, len(html_text.encode("utf-8")), width, quality


def main():
    plan = json.loads((BUILD / "gacha_2tier_art_batch1.json").read_text(encoding="utf-8"))
    rows = plan["banners"]
    meta = plan["_meta"]
    OUT.mkdir(parents=True, exist_ok=True)
    stats = (f"부모 {meta['total_parents']} · 자식 {meta['total_children']} · "
             f"매칭 {meta['matched']} · 부모내중복 {meta['dup_in_parent']} · "
             f"640x170 {0 if meta['no_640x170'] else '있음'} · "
             f"스텝업 선택 {meta.get('stepup_in_selected', '?')}건 · 대안 {meta.get('stepup_in_alternatives', '?')}건")

    _cache.clear()
    all_html = page(rows, "2단 가챠 Batch1 전체 검수 (COLLAB+FF SERIES 40자식)",
                    stats, width=300, quality=72, n_alt=3, theme_vars=False)
    all_path = OUT / "gacha_2tier_batch1_all.html"
    all_path.write_text(all_html, encoding="utf-8")

    revised = [r for r in rows if r["parent_id"] in REVISED_PARENTS]
    revised_path, revised_size, rw, rq = write_under(
        OUT / "gacha_2tier_batch1_revised.html", revised,
        "Batch1 개정 집중 검수 (FFVII·FFX·성검전설 10자식)", stats, n_alt=3)

    ff_rest = [r for r in rows if r["parent_id"] in FF_REST_PARENTS]
    ff_rest_path, ff_rest_size, fw, fq = write_under(
        OUT / "gacha_2tier_batch1_ff_rest.html", ff_rest,
        "Batch1 나머지 FF 검수 (FFIV·FFV·FFVIII·FFXII·FF13·환영전쟁 14자식)", stats, n_alt=3)

    for name, path, size in [("all", all_path, all_path.stat().st_size),
                             ("revised", revised_path, revised_size),
                             ("ff_rest", ff_rest_path, ff_rest_size)]:
        print(f"{name}: {path} {size} bytes ({size/1024:.0f} KB)")
    print(f"revised thumb w{rw} q{rq} rows={len(revised)} / ff_rest rows={len(ff_rest)} thumb w{fw} q{fq}")
    print(stats)


if __name__ == "__main__":
    main()
