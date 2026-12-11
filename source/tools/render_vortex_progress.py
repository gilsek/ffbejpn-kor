#!/usr/bin/env python3
"""Render completed vortex_cp205 banners into cumulative 10-banner comparison pages."""

from __future__ import annotations

import argparse
import json
import sys
from datetime import datetime
from pathlib import Path

from PIL import Image, ImageDraw

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "tools"))
import banner_auto_pipeline as bap  # noqa: E402
import banner_translate_single as bts  # noqa: E402

MANIFEST_PATH = ROOT / "build/out/banners_ko/waves_single/vortex_cp205/manifest.json"
ARTIFACT_DIR = Path(
    r"C:\Users\USER\.gemini\antigravity\brain\4a2391b3-41dd-4218-842e-18ee621bfb02"
)
MD_PATH = ARTIFACT_DIR / "vortex_cp205_progress.md"


def main(wave: str | None = None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--per-page", type=int, default=10)
    ap.add_argument("--wave", choices=["vortex_cp205", "vortex_rest79", "native520"], default="vortex_cp205")
    args = ap.parse_args([] if wave is not None else None)
    target_wave = wave or args.wave

    if target_wave == "vortex_rest79":
        files, infos = bts._load_vortex_rest79_items()
        out_dir = bts.VORTEX_KO_DIR
        manifest_path = ROOT / "build/out/banners_ko/waves_single/vortex_rest79/manifest.json"
        md_path = ARTIFACT_DIR / "vortex_rest79_progress.md"
        title = "# 나머지 배너 79장 (복원 5장 + 클린 74장) 누적 현황"
        page_prefix = "vortex_rest79_page_"
    elif target_wave == "native520":
        files, infos = bts._load_native520_items()
        out_dir = bts.NATIVE_KO_DIR
        manifest_path = ROOT / "build/out/banners_ko/waves_single/native520/manifest.json"
        md_path = ARTIFACT_DIR / "native520_progress.md"
        title = "# 1순위 네이티브 CPK 배너 520장 누적 현황"
        page_prefix = "native520_page_"
    else:
        files, infos, _ = bts._load_vortex_cp205_items()
        out_dir = bts.VORTEX_KO_DIR
        manifest_path = MANIFEST_PATH
        md_path = MD_PATH
        title = "# 워터마크 배너 205장 1패스 작업 누적 현황"
        page_prefix = "vortex_cp205_page_"

    manifest = json.loads(manifest_path.read_text(encoding="utf-8")) if manifest_path.is_file() else {"generated": {}}
    gen = manifest.get("generated", {})

    done_items: list[tuple[int, str]] = []
    errors: list[dict] = []
    for idx, f in enumerate(files, 1):
        st = gen.get(f, {})
        out_p = out_dir / f
        if st.get("status") == "done" and out_p.is_file():
            done_items.append((idx, f))
        elif st.get("status") == "error":
            errors.append({"idx": idx, "name": f, "error": st.get("error", "")})

    cache_path = ARTIFACT_DIR / f".{page_prefix}cache.json"
    page_cache: dict[str, list[str]] = (
        json.loads(cache_path.read_text(encoding="utf-8")) if cache_path.is_file() else {}
    )

    pages = []
    per_page = args.per_page
    for p_idx in range(0, len(done_items), per_page):
        chunk = done_items[p_idx : p_idx + per_page]
        chunk_names = [f for _, f in chunk]
        page_num = p_idx // per_page + 1
        page_name = f"{page_prefix}{page_num:02d}.png"
        out_png = ARTIFACT_DIR / page_name
        exp_h = 28 + 275 * len(chunk)

        need_render = True
        if len(chunk) == per_page and out_png.is_file():
            cached_names = page_cache.get(page_name)
            if cached_names is None or cached_names == chunk_names:
                try:
                    with Image.open(out_png) as im:
                        if im.size == (1340, exp_h):
                            need_render = False
                except Exception:
                    need_render = True

        if need_render:
            sheet = Image.new("RGBA", (1340, exp_h), (32, 34, 42, 255))
            sd = ImageDraw.Draw(sheet)
            for row_i, (global_idx, f) in enumerate(chunk):
                y0 = 10 + row_i * 275
                orig_rgba = Image.open(ROOT / infos[f]["src_path"]).convert("RGBA")
                ko_rgba = Image.open(out_dir / f).convert("RGBA")
                sd.text((20, y0), f"#{global_idx:03d} JP_ORIG ({f})", fill=(255, 240, 160, 255))
                sd.text((680, y0), f"#{global_idx:03d} KO_1PASS ({f})", fill=(160, 255, 190, 255))
                sheet.alpha_composite(orig_rgba, (20, y0 + 22))
                sheet.alpha_composite(ko_rgba, (680, y0 + 22))
            bap._atomic_save_png(sheet.convert("RGB"), out_png)
        page_cache[page_name] = chunk_names

        rows_meta = []
        for global_idx, f in chunk:
            st = gen.get(f, {})
            rows_meta.append(
                {
                    "idx": global_idx,
                    "name": f,
                    "area_ko": infos[f].get("area_ko", ""),
                    "untrans": st.get("untranslated_band", False),
                }
            )
        pages.append(
            {
                "page": page_num,
                "png": str(out_png).replace("\\", "/"),
                "range": f"#{chunk[0][0]:03d}~#{chunk[-1][0]:03d}",
                "rows": rows_meta,
            }
        )

    now_str = datetime.now().strftime("%Y-%m-%d %H:%M KST")
    pct = (len(done_items) / len(files) * 100.0) if files else 0.0
    lines = [
        title,
        "",
        f"- **마지막 갱신**: {now_str}",
        f"- **진행률**: **{len(done_items)} / {len(files)}** (`{pct:.1f}%`)",
        f"- **에러 건수**: `{len(errors)}`건",
        f"- **누적 페이지 수**: `{len(pages)}`페이지 (페이지당 최대 {per_page}장, 1번부터 누적 보관)",
        "",
    ]
    if errors:
        lines.append("## 에러 목록")
        lines.append("")
        for er in errors:
            lines.append(f"- `#{er['idx']:03d}` `{er['name']}`: {er['error']}")
        lines.append("")

    for pg in pages:
        lines.append(f"## Page {pg['page']:02d} ({pg['range']})")
        lines.append("")
        lines.append(f"![Page {pg['page']:02d} ({pg['range']})]({pg['png']})")
        lines.append("")
        lines.append("| # | 파일명 | 던전/이벤트명 | 미번역 의심 (`untrans`) |")
        lines.append("|---|---|---|---|")
        for r in pg["rows"]:
            lines.append(f"| #{r['idx']:03d} | `{r['name']}` | {r['area_ko']} | `{r['untrans']}` |")
        lines.append("")

    md_path.write_text("\n".join(lines), encoding="utf-8")
    bap._atomic_write_json(cache_path, page_cache)

    summary = {
        "done": len(done_items),
        "total": len(files),
        "pct": round(pct, 1),
        "errors": len(errors),
        "pages": len(pages),
    }
    print(json.dumps(summary, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
