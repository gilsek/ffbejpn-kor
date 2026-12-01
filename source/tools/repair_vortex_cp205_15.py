#!/usr/bin/env python3
"""Patch spec-level issues and repair the 15 failed vortex_cp205 banners."""

from __future__ import annotations

import json
import sys
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "tools"))
import banner_auto_pipeline as bap  # noqa: E402
import banner_translate_batch as btb  # noqa: E402
import banner_translate_single as bts  # noqa: E402
import render_vortex_progress as rvp  # noqa: E402

SPECS_PATH = ROOT / "translations/banners-ko/waves/vortex_cp205_single_specs.json"
QA_REPORT_PATH = ROOT / "build/out/banners_ko/waves_single/vortex_cp205/qa_antigravity_report.json"
WORK_DIR = ROOT / "build/out/banners_ko/waves_single/vortex_cp205/work"

EXTRA_RULES: dict[str, str] = {
    "16a53079c7c6ac0b.png": "CRITICAL: Top subtitle MUST be '전능한 사신 니즈젤파에 도전하라!' (NOT 칼라스모스), and main title MUST be 'VS 사신 니즈젤파'.",
    "17278f37af70c112.png": "CRITICAL: Replace the Japanese kanji logo '聖剣伝説3' cleanly with Korean '성검전설 3' (keep 'TRIALS of MANA' underneath intact).",
    "1d781795c8a4f96f.png": "CRITICAL: Render '군간의 지보' tightly centered with normal compact Korean letter spacing—do NOT put a wide gap between '군' and '간'.",
    "4c657b3fdf580fc5.png": "CRITICAL: Completely erase the small white text in the bottom-right corner and cleanly inpaint the border.",
    "510206a4eea6e382.png": "CRITICAL: Render '엑스데스 성' cleanly with crisp, complete Hangul strokes for '스' (do not drop horizontal strokes).",
    "61d26bb119188543.png": "CRITICAL: Translate or replace the Japanese subtitle under the DQ XI S logo into Korean ('드래곤 퀘스트 XI S') cleanly.",
    "643d05d91c741c6d.png": "CRITICAL: Render '니블 산·탐색' in 100% pure Hangul—zero katakana characters allowed.",
    "adf9d886c8a05938.png": "CRITICAL: Completely erase the small white text in the bottom-right corner and cleanly inpaint the border.",
    "b26dfbf2245cb17e.png": "CRITICAL: Shrink '다크 캐슬' font size by ~25% so the entire title fits cleanly inside the banner well above the bottom border without clipping.",
    "b6240a629a6c69cd.png": "CRITICAL: Render '피가로 성·탐색' in 100% pure Hangul—zero katakana characters allowed.",
    "b8e84358ecc5db61.png": "CRITICAL: Render '마칼라냐의 숲' accurately with normal spacing—no duplicated syllable '라' and no wide gap.",
    "cc54de00f1787b30.png": "CRITICAL: Render '루나틱 판도라·탐색' in 100% pure Hangul—zero katakana characters allowed.",
    "dc5e05b8bf397ac5.png": "CRITICAL: Completely erase the small white text in the top-right corner and cleanly inpaint the border.",
    "e4c7307612492f55.png": "CRITICAL: Main title MUST be '폭풍신 가루다 토벌전' in bold crimson-gold style.",
    "e8c14bfe91593174.png": "CRITICAL: Both top subtitle and main title MUST use '제노기어스' consistently ('진홍의 제노기어스', NOT '제노기아스').",
}


def patch_specs(specs: dict[str, dict]) -> None:
    # #015: Calasmos -> 사신 니즈젤파
    for t in specs["16a53079c7c6ac0b.png"]["layout_map"]["texts"]:
        if "칼라스모스" in t.get("ko", ""):
            t["ko"] = "전능한 사신 니즈젤파에 도전하라!"
        if "니즈젤파" in t.get("ko", ""):
            t["ko"] = "VS 사신 니즈젤파"

    # #016: 聖剣伝説3 -> 성검전설 3
    t16 = specs["17278f37af70c112.png"]["layout_map"]["texts"]
    if not any("聖剣伝説" in t.get("ja", "") for t in t16):
        t16.append(
            {
                "id": "t_logo",
                "ja": "聖剣伝説3",
                "ko": "성검전설 3",
                "bbox": {"x": 28.0, "y": 19.0, "w": 44.0, "h": 14.0},
                "font_size_rel": 0.08,
                "weight": "bold",
                "color": "#FFFFFF",
                "stroke": "#000000",
                "align": "center",
                "z_order": 3,
                "bg_behind": False,
            }
        )

    # #078: DQ XI S logo Japanese text
    t78 = specs["61d26bb119188543.png"]["layout_map"]["texts"]
    if not any("ドラゴンクエスト" in t.get("ja", "") for t in t78):
        t78.append(
            {
                "id": "t_logo",
                "ja": "ドラゴンクエストXI 過ぎ去りし時を求めて",
                "ko": "드래곤 퀘스트 XI S",
                "bbox": {"x": 5.0, "y": 18.0, "w": 33.0, "h": 34.0},
                "font_size_rel": 0.06,
                "weight": "bold",
                "color": "#FFFFFF",
                "stroke": "#000000",
                "align": "center",
                "z_order": 3,
                "bg_behind": False,
            }
        )

    # #141: 마칼라냐의 숲
    for t in specs["b8e84358ecc5db61.png"]["layout_map"]["texts"]:
        if "マカラーニャ" in t.get("ja", ""):
            t["ko"] = "마칼라냐의 숲"

    # #175: 폭풍신 가루다 토벌전
    for t in specs["e4c7307612492f55.png"]["layout_map"]["texts"]:
        if "ガルーダ" in t.get("ja", "") or "야만신" in t.get("ko", ""):
            t["ko"] = "폭풍신 가루다 토벌전"

    # #179: 제노기아스 -> 제노기어스
    for t in specs["e8c14bfe91593174.png"]["layout_map"]["texts"]:
        t["ko"] = t.get("ko", "").replace("제노기아스", "제노기어스")


def slate_key_corner(out_p: Path, remove_boxes: list[dict]) -> None:
    if not remove_boxes:
        return
    bg = np.array(btb.BG_RGB, dtype=np.float32)
    arr = np.array(Image.open(out_p).convert("RGBA"))
    alpha = arr[..., 3]
    dist = np.sqrt(np.sum((arr[..., :3].astype(np.float32) - bg) ** 2, axis=-1))
    changed = False
    for bb in remove_boxes:
        x0 = max(0, int((float(bb["x"]) - 1.5) / 100.0 * 640))
        y0 = max(0, int((float(bb["y"]) - 1.5) / 100.0 * 240))
        x1 = min(640, int((float(bb["x"]) + float(bb["w"]) + 1.5) / 100.0 * 640))
        y1 = min(240, int((float(bb["y"]) + float(bb["h"]) + 1.5) / 100.0 * 240))
        sub = (alpha[y0:y1, x0:x1] > 0) & (dist[y0:y1, x0:x1] < 24.0)
        if np.any(sub):
            alpha[y0:y1, x0:x1][sub] = 0
            changed = True
    if changed:
        arr[..., 3] = alpha
        arr[alpha == 0, :3] = 0
        bap._atomic_save_png(Image.fromarray(arr, "RGBA"), out_p)


def main() -> int:
    files, infos, remove_map = bts._load_vortex_cp205_items()
    specs = json.loads(SPECS_PATH.read_text(encoding="utf-8"))
    patch_specs(specs)
    bap._atomic_write_json(SPECS_PATH, specs)

    report = json.loads(QA_REPORT_PATH.read_text(encoding="utf-8"))
    fails = report["fails"]
    manifest = bts._load_single_manifest("vortex_cp205")

    for i, item in enumerate(fails, 1):
        name = item["name"]
        out_p = bts.VORTEX_KO_DIR / name
        extra = EXTRA_RULES.get(name, f"Fix issue: {item['detail']}")
        print(f"[REPAIR {i}/{len(fails)}] #{item['idx']:03d} {name}...", flush=True)
        metrics = bts._generate_one_single(
            name,
            infos[name],
            specs[name],
            WORK_DIR,
            out_p,
            extra_rule=extra,
            remove_bboxes=remove_map[name],
        )
        slate_key_corner(out_p, remove_map[name])
        manifest["generated"][name] = {
            "status": "done",
            "attempts": manifest["generated"].get(name, {}).get("attempts", 0) + 1,
            "repaired": True,
            **metrics,
        }
        bts._save_single_manifest("vortex_cp205", manifest)
        print(f"  -> done: mad={metrics['band_mads']} untrans={metrics['untranslated_band']}", flush=True)

    # Build 15-row comparison sheet
    sheet = Image.new("RGBA", (1340, 28 + 275 * len(fails)), (32, 34, 42, 255))
    sd = ImageDraw.Draw(sheet)
    for row_i, item in enumerate(fails):
        name = item["name"]
        y0 = 10 + row_i * 275
        orig_rgba = Image.open(ROOT / infos[name]["src_path"]).convert("RGBA")
        ko_rgba = Image.open(bts.VORTEX_KO_DIR / name).convert("RGBA")
        sd.text((20, y0), f"#{item['idx']:03d} JP_ORIG ({name})", fill=(255, 240, 160, 255))
        sd.text((680, y0), f"#{item['idx']:03d} KO_REPAIRED ({item['issue_type']})", fill=(160, 255, 190, 255))
        sheet.alpha_composite(orig_rgba, (20, y0 + 22))
        sheet.alpha_composite(ko_rgba, (680, y0 + 22))

    cmp_path = bts.ARTIFACT_DIR / "vortex_cp205_repair15_compare.png"
    bap._atomic_save_png(sheet.convert("RGB"), cmp_path)
    print(f"[REPAIR] Saved comparison sheet -> {cmp_path}", flush=True)

    # Refresh cumulative progress pages
    for old_pg in bts.ARTIFACT_DIR.glob("vortex_cp205_page_*.png"):
        old_pg.unlink(missing_ok=True)
    rvp.main()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
