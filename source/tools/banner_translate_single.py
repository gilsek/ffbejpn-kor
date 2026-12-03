#!/usr/bin/env python3
"""Single-banner translation following the banner-translate skill (style.json + layout_map + Nano Banana 2.1)."""

from __future__ import annotations

import argparse
import json
import os
import re
import shutil
import subprocess
import sys
from pathlib import Path

from PIL import Image, ImageDraw

for _stream in (sys.stdout, sys.stderr):
    if _stream is not None and hasattr(_stream, "reconfigure"):
        try:
            _stream.reconfigure(encoding="utf-8", errors="replace")
        except Exception:
            pass

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "tools"))
import banner_auto_pipeline as bap  # noqa: E402
import banner_translate_batch as btb  # noqa: E402

INV_PATH = ROOT / "translations/banners-ko/dungeon_inventory.json"
GLOSSARY_JSON_PATH = ROOT / "translations/banners-ko/banner_glossary.json"
SINGLE_ALL_DIR = ROOT / "build/out/banners_ko/single_all"
WAVES_SINGLE_DIR = ROOT / "build/out/banners_ko/waves_single"
VORTEX_KO_DIR = ROOT / "translations/banners-ko/vortex_banner_ko"
NATIVE_KO_DIR = ROOT / "translations/banners-ko/native_cpk_ko"
ARTIFACT_DIR = Path(r"C:\Users\USER\.gemini\antigravity\brain\4a2391b3-41dd-4218-842e-18ee621bfb02")
JP_RE = re.compile(r"[\u3040-\u30ff\u4e00-\u9fff]")

CANVAS_W, CANVAS_H = 1280, 720  # 16:9
PASTE_W, PASTE_H = 1152, 432    # 1.80x oversampling of 640x240
PASTE_X, PASTE_Y = (CANVAS_W - PASTE_W) // 2, (CANVAS_H - PASTE_H) // 2  # 64, 144

JRPG_TONE_GUIDE = """Korean Localization Tone Guide (STRICT):
- Use official Japanese mobile RPG (FFBE) Korean localization style: preserve Sino-Korean game terms instead of paraphrasing into casual everyday Korean (e.g., 最終日 -> 최종일, NOT 마지막 날; 高難易度 -> 고난이도; 降臨 -> 강림; 探索 -> 탐색; 期間限定 -> 기간 한정; 限定 -> 한정).
- Whenever `area_ko` is provided, use it verbatim for the main dungeon/character title without altering a single syllable."""


def _sanitize_layout_maps(layout_maps: list[dict], model: str = "gemini-flash") -> None:
    dirty = set()
    for lm in layout_maps:
        cw = float(lm.get("canvas", {}).get("width", 640) or 640)
        ch = float(lm.get("canvas", {}).get("height", 240) or 240)
        texts = lm.get("texts", [])
        is_pixel = any(
            float(t.get("bbox", {}).get("x", 0)) + float(t.get("bbox", {}).get("w", 0)) > 105.0
            or float(t.get("bbox", {}).get("y", 0)) + float(t.get("bbox", {}).get("h", 0)) > 105.0
            for t in texts
            if isinstance(t.get("bbox"), dict)
        )
        for t in texts:
            if is_pixel and isinstance(t.get("bbox"), dict):
                b = t["bbox"]
                t["bbox"] = {
                    "x": round(max(0.0, min(100.0, float(b["x"]) / cw * 100.0)), 2),
                    "y": round(max(0.0, min(100.0, float(b["y"]) / ch * 100.0)), 2),
                    "w": round(max(0.0, min(100.0, float(b["w"]) / cw * 100.0)), 2),
                    "h": round(max(0.0, min(100.0, float(b["h"]) / ch * 100.0)), 2),
                }
            ko = str(t.get("ko", "")).replace("・", "·").strip()
            t["ko"] = ko
            if JP_RE.search(ko):
                dirty.add(ko)
    if dirty:
        dirty_list = sorted(dirty)
        fix_prompt = (
            "Rewrite EVERY string below into 100% pure Korean (keep English words/acronyms intact). "
            "Zero Japanese hiragana/katakana/kanji allowed.\n"
            + json.dumps({str(i): s for i, s in enumerate(dirty_list)}, ensure_ascii=False)
            + '\nReturn JSON: {"fixed": {"0": "...", ...}}'
        )
        fres = bap._keyrouter_call([{"type": "text", "text": fix_prompt}], model=model)
        fmap = fres.get("fixed", fres)
        rep = {orig: str(fmap.get(str(i), orig)).replace("・", "·").strip() for i, orig in enumerate(dirty_list)}
        for lm in layout_maps:
            for t in lm.get("texts", []):
                if t["ko"] in rep:
                    t["ko"] = rep[t["ko"]]

    gloss = json.loads(GLOSSARY_JSON_PATH.read_text(encoding="utf-8")) if GLOSSARY_JSON_PATH.is_file() else {}
    for lm in layout_maps:
        for t in lm.get("texts", []):
            ja = str(t.get("ja", "")).strip()
            if ja in gloss:
                t["ko"] = gloss[ja]
            assert not JP_RE.search(t["ko"]), f"Japanese leak remained in ko: {t['ko']}"


def analyze_banners_batch(infos: list[dict], model: str = "gemini-flash") -> dict[str, dict]:
    parts: list[dict] = []
    meta_lines = []
    for idx, info in enumerate(infos, 1):
        ow, oh = info["size"]
        parts.append(bap._b64_part(ROOT / info["src_path"]))
        meta_lines.append(
            f'{idx}. file="{info["name"]}" | size={ow}x{oh} | area_ja="{info.get("area_ja", "")}" | area_ko="{info.get("area_ko", "")}"'
        )

    prompt = f"""Analyze these {len(infos)} FFBE JP game banners (images 1..{len(infos)}) according to the banner-translate skill.
Metadata:
{chr(10).join(meta_lines)}

{bap.GLOSSARY_TEXT}

{JRPG_TONE_GUIDE}

For EACH banner 1..{len(infos)}, return `name`, `style`, and `layout_map`:
1. `style` (7 EXM layers; exclude character subjects and copy text itself; no vague words like "modern/clean/aesthetic"; use null if absent):
   `01_medium`, `02_palette`, `03_lighting`, `04_composition`, `05_materials`, `06_typography`, `07_reproduction_guardrails` (`must_keep` 5 items, `must_not` 5 items, `style_seed_40w`).
2. `layout_map` (percentage bbox relative to that single banner, origin top-left, left-to-right top-to-bottom):
   `canvas: {{"width": 640, "height": 240}}`, `texts`: [{{id, ja, ko, bbox: {{x, y, w, h}}, font_size_rel, weight, color, stroke, align, z_order, bg_behind}}].
   - `ko` must be 100% pure Korean (keep English words like GET, EX, FFXIII, Neo Vision intact; ZERO Japanese characters; replace ・ with ·).
   - Do NOT include English-only game logos (e.g., FINAL FANTASY XV) in `texts`—only Japanese text elements that must be translated.
   - Also exclude tiny furigana/katakana sub-text embedded directly under English game logos (e.g., tiny 'ファイナルファンタジーXV' under 'FINAL FANTASY XV').

Return JSON: {{"banners": [{{"name": "<file>", "style": {{...}}, "layout_map": {{...}}}}]}}"""

    parts.append({"type": "text", "text": prompt})
    res = bap._keyrouter_call(parts, model=model)
    by_name = {b["name"]: b for b in res.get("banners", [])}
    _sanitize_layout_maps([b["layout_map"] for b in by_name.values() if "layout_map" in b], model=model)
    return by_name


def analyze_banner(info: dict, model: str = "gemini-flash") -> tuple[dict, dict]:
    b = analyze_banners_batch([info], model=model)[info["name"]]
    return b["style"], b["layout_map"]


def _to_canvas_pct_bbox(bbox: dict, ow: int = 640, oh: int = 240) -> dict[str, float]:
    paste_h = int(round(PASTE_W * oh / ow))
    paste_y = (CANVAS_H - paste_h) // 2
    bx = float(bbox["x"]) / 100.0
    by = float(bbox["y"]) / 100.0
    bw = float(bbox["w"]) / 100.0
    bh = float(bbox["h"]) / 100.0
    cx = (PASTE_X + bx * PASTE_W) / CANVAS_W * 100.0
    cy = (paste_y + by * paste_h) / CANVAS_H * 100.0
    cw = (bw * PASTE_W) / CANVAS_W * 100.0
    ch = (bh * paste_h) / CANVAS_H * 100.0
    return {"x": round(cx, 1), "y": round(cy, 1), "w": round(cw, 1), "h": round(ch, 1)}


def build_single_prompt(
    style: dict, layout_map: dict, remove_bboxes: list[dict] | None = None, ow: int = 640, oh: int = 240
) -> str:
    lock_lines = []
    for t in layout_map.get("texts", []):
        cb = _to_canvas_pct_bbox(t["bbox"], ow=ow, oh=oh)
        lock_lines.append(
            f'- "{t["id"]}" at bbox x={cb["x"]}% y={cb["y"]}% w={cb["w"]}% h={cb["h"]}% '
            f'(color {t.get("color", "#FFFFFF")}, stroke {t.get("stroke", "none")}): '
            f'replace "{t["ja"]}" with "{t["ko"]}"'
        )
    cleanup_section = ""
    if remove_bboxes:
        cleanup_lines = []
        for bb in remove_bboxes:
            cb = _to_canvas_pct_bbox(bb, ow=ow, oh=oh)
            v_pos = "top" if float(bb["y"]) < 50.0 else "bottom"
            if float(bb["w"]) >= 30.0:
                cleanup_lines.append(
                    f'- Erase the small white footnote/notice line at the {v_pos} edge '
                    f'(bbox x={cb["x"]}% y={cb["y"]}% w={cb["w"]}% h={cb["h"]}%) '
                    "and cleanly inpaint the underlying banner background and horizontal border frame."
                )
            else:
                h_pos = "left" if float(bb["x"]) < 50.0 else "right"
                cleanup_lines.append(
                    f'- Erase the small white text at the {v_pos}-{h_pos} corner '
                    f'(bbox x={cb["x"]}% y={cb["y"]}% w={cb["w"]}% h={cb["h"]}%) '
                    "and cleanly inpaint the underlying banner background and border frame."
                )
        cleanup_section = "\n\nAdditional cleanup:\n" + "\n".join(cleanup_lines)
        intro_line = (
            "Replace ONLY the Japanese text inside the banner with the Korean text below, "
            "and erase ONLY the small text listed in Additional cleanup.\n"
        )
        final_rule = "- Do not add, move, or remove any other text not listed above. Do not translate anything not listed above."
    else:
        intro_line = "Replace ONLY the Japanese text inside the banner with the Korean text below.\n"
        final_rule = "- Do not add, remove, or move any text. Do not translate anything not listed above."

    prompt_style = style
    if remove_bboxes and isinstance(style, dict):
        prompt_style = dict(style)
        gr = prompt_style.get("07_reproduction_guardrails")
        if isinstance(gr, dict):
            gr_copy = dict(gr)
            for k in ("must_keep", "must_not"):
                if isinstance(gr_copy.get(k), list):
                    gr_copy[k] = [
                        s
                        for s in gr_copy[k]
                        if not any(tok in str(s).lower() for tok in ("copyright", "square enix", "watermark"))
                    ]
            prompt_style["07_reproduction_guardrails"] = gr_copy

    style_json = json.dumps(prompt_style, ensure_ascii=False)
    return (
        "Edit this 16:9 image containing a single centered game banner on a solid #22262E slate background. "
        + intro_line
        + "Keep everything else pixel-identical: do not move, resize, recolor, or redraw any element, character, badge, ribbon, logo, or the solid #22262E outer padding.\n\n"
        f"Style lock: {style_json}\n"
        "Layout lock:\n"
        + "\n".join(lock_lines)
        + cleanup_section
        + "\n\nRules:\n"
        "- Korean text must fit inside its original bbox. Keep the original font weight, color, stroke, and glow from style.json 06_typography.\n"
        "- Keep natural Korean character proportions (do not horizontally squish or condense Hangul).\n"
        "- Do not change line breaks unless the Korean text overflows; if it overflows, shrink the font slightly instead of widening or moving the box.\n"
        "- Completely erase all original Japanese characters before rendering Korean so zero katakana/kanji strokes bleed through.\n"
        + final_rule
    )


def run_single(banner_name: str, out_dir: Path) -> Path:
    inv = json.loads(INV_PATH.read_text(encoding="utf-8"))["items"]
    info = inv[banner_name]
    stem = Path(banner_name).stem
    out_dir.mkdir(parents=True, exist_ok=True)

    print(f"[1/3] Analyzing {banner_name} via keyrouter...")
    style, layout_map = analyze_banner(info)
    bap._atomic_write_json(out_dir / f"{stem}_style.json", style)
    bap._atomic_write_json(out_dir / f"{stem}_layout_map.json", layout_map)

    # Prepare 16:9 padded input
    orig_rgba = Image.open(ROOT / info["src_path"]).convert("RGBA")
    ow, oh = orig_rgba.size
    canvas = Image.new("RGBA", (CANVAS_W, CANVAS_H), (*btb.BG_RGB, 255))
    up_im = orig_rgba.resize((PASTE_W, PASTE_H), Image.Resampling.LANCZOS)
    canvas.alpha_composite(up_im, (PASTE_X, PASTE_Y))
    jp_16x9 = out_dir / f"{stem}_16x9_jp.png"
    canvas.convert("RGB").save(jp_16x9)

    prompt = build_single_prompt(style, layout_map)
    (out_dir / f"{stem}_prompt.txt").write_text(prompt, encoding="utf-8")

    print(f"[2/3] Generating with gflow nano2.1 (16:9 single banner)...")
    r_dir = "/tmp/banner_single"
    r_in = f"{r_dir}/{stem}_16x9_jp.png"
    r_out = f"{r_dir}/{stem}_16x9_out.png"
    subprocess.run(["ssh", "macmini", f"mkdir -p {r_dir}"], check=True)
    subprocess.run(["scp", str(jp_16x9), f"macmini:{r_in}"], check=True)

    py_remote = (
        "import subprocess, sys\n"
        f"cmd = ['gflow', 'image', 'generate', {prompt!r}, '--ref', {r_in!r}, "
        "'--model', 'nano2.1', '--aspect', '16:9', '--out-file', "
        f"{r_out!r}, '--json']\n"
        "res = subprocess.run(cmd, capture_output=True, text=True)\n"
        "if res.returncode != 0:\n"
        "    print(res.stdout, file=sys.stderr)\n"
        "    print(res.stderr, file=sys.stderr)\n"
        "    sys.exit(res.returncode)\n"
        "print(res.stdout)\n"
    )
    zsh_script = (
        'export PATH="$HOME/.local/bin:/opt/homebrew/bin:/usr/local/bin:$PATH"\n'
        'export GFLOW_CLI_LEASE_WAIT_SECONDS=60\n'
        "python3 - << 'PYEOF'\n" + py_remote + "PYEOF\n"
    )
    proc = subprocess.run(["ssh", "macmini", "zsh", "-s"], input=zsh_script.encode("utf-8"), capture_output=True)
    stdout_txt = proc.stdout.decode("utf-8", errors="replace").strip()
    stderr_txt = proc.stderr.decode("utf-8", errors="replace").strip()
    if proc.returncode != 0:
        raise RuntimeError(f"gflow failed rc={proc.returncode}:\n{stdout_txt}\n{stderr_txt}")

    payload = json.loads(stdout_txt[stdout_txt.find("{") : stdout_txt.rfind("}") + 1])
    remote_path = payload["images"][0]["local_path"]
    ext = Path(remote_path).suffix or ".jpg"
    local_ai = out_dir / f"{stem}_16x9_out{ext}"
    subprocess.run(["scp", f"macmini:{remote_path}", str(local_ai)], check=True)

    ai_im = Image.open(local_ai).convert("RGB")
    aw, ah = ai_im.size
    print(f"gflow 16:9 output size: {aw}x{ah}")

    crop_box = (
        int(round(PASTE_X / CANVAS_W * aw)),
        int(round(PASTE_Y / CANVAS_H * ah)),
        int(round((PASTE_X + PASTE_W) / CANVAS_W * aw)),
        int(round((PASTE_Y + PASTE_H) / CANVAS_H * ah)),
    )
    jp_rgb = Image.open(jp_16x9).convert("RGB")
    crop_box = btb._find_best_crop_shift(jp_rgb, ai_im, crop_box, max_shift=16)
    ko_raw = ai_im.crop(crop_box).resize((ow, oh), Image.Resampling.LANCZOS).convert("RGBA")
    ko_im = btb._preserve_outer_border(orig_rgba, ko_raw)

    ko_out = out_dir / banner_name
    bap._atomic_save_png(ko_im, ko_out)

    print(f"[3/3] Building 3-row comparison sheet...")
    old_p = ROOT / "build/out/banners_ko/all_sliced" / banner_name
    rows = [
        ("JP_ORIG", orig_rgba),
        ("OLD_1x3_NANO2.1", Image.open(old_p).convert("RGBA") if old_p.is_file() else orig_rgba),
        ("NEW_SINGLE_SKILL_NANO2.1", ko_im),
    ]
    sheet = Image.new("RGBA", (680, 28 + 275 * len(rows)), (32, 34, 42, 255))
    sd = ImageDraw.Draw(sheet)
    for idx, (label, rim) in enumerate(rows):
        y0 = 10 + idx * 275
        sd.text((20, y0), f"{idx + 1}. {label} ({banner_name})", fill=(255, 240, 160, 255))
        sheet.alpha_composite(rim, (20, y0 + 22))

    cmp_out = out_dir / f"{stem}_single_compare.png"
    bap._atomic_save_png(sheet.convert("RGB"), cmp_out)
    art_cmp = ARTIFACT_DIR / "single_pilot_compare.png"
    shutil.copy2(cmp_out, art_cmp)
    print(f"Saved:\n  {ko_out}\n  {cmp_out}\n  {art_cmp}")
    return cmp_out


def cmd_analyze_wave(wave: str, batch_size: int = 4, model: str = "gemini-flash") -> Path:
    from collections import Counter, defaultdict

    q_path = bap.WAVES_SPEC_DIR / f"{wave}_queue.json"
    files = json.loads(q_path.read_text(encoding="utf-8"))["files"]
    inv = json.loads(INV_PATH.read_text(encoding="utf-8"))["items"]

    specs_path = bap.WAVES_SPEC_DIR / f"{wave}_single_specs.json"
    specs: dict[str, dict] = json.loads(specs_path.read_text(encoding="utf-8")) if specs_path.is_file() else {}

    pending = [n for n in files if n not in specs or "style" not in specs[n] or "layout_map" not in specs[n]]
    print(f"[ANALYZE] {wave}: total={len(files)}, cached={len(files) - len(pending)}, pending={len(pending)} (batch_size={batch_size}, model={model})")

    for i in range(0, len(pending), batch_size):
        chunk = pending[i : i + batch_size]
        infos = [inv[n] for n in chunk]
        try:
            res = analyze_banners_batch(infos, model=model)
        except Exception as exc:
            print(f"[ANALYZE fallback 2x] {chunk}: {type(exc).__name__}: {str(exc)[:160]}")
            res = {}
            for sub_i in range(0, len(infos), 2):
                res.update(analyze_banners_batch(infos[sub_i : sub_i + 2], model=model))

        # Retry any single missing file individually
        for n in chunk:
            if n not in res or "style" not in res[n] or "layout_map" not in res[n]:
                res.update(analyze_banners_batch([inv[n]], model=model))
            specs[n] = res[n]
        bap._atomic_write_json(specs_path, specs)
        print(f"[ANALYZE] {min(i + batch_size, len(pending))}/{len(pending)} done (total cached={len(specs)}/{len(files)})")

    # Build glossary candidates from all analyzed texts
    ja_counts: Counter[str] = Counter()
    ja_to_ko: dict[str, Counter[str]] = defaultdict(Counter)
    for n in files:
        for t in specs[n]["layout_map"].get("texts", []):
            ja = str(t.get("ja", "")).strip()
            ko = str(t.get("ko", "")).strip()
            if ja:
                ja_counts[ja] += 1
                ja_to_ko[ja][ko] += 1

    candidates = []
    for ja, cnt in ja_counts.most_common():
        if cnt < 2:
            continue
        variants = dict(ja_to_ko[ja].most_common())
        candidates.append({
            "ja": ja,
            "count": cnt,
            "has_variants": len(variants) > 1,
            "variants": variants,
        })

    gloss_path = bap.WAVES_SPEC_DIR / f"{wave}_glossary_candidates.json"
    bap._atomic_write_json(gloss_path, {"wave": wave, "total_banners": len(files), "candidates": candidates})
    var_cnt = sum(1 for c in candidates if c["has_variants"])
    print(f"[GLOSSARY] {len(candidates)} repeated phrases (count>=2), {var_cnt} with multiple KO variants -> {gloss_path}")
    return gloss_path


class ProfileBlockedError(RuntimeError):
    def __init__(self, profile: str | None, detail: str, permanent: bool = False) -> None:
        self.profile = profile
        self.permanent = permanent
        kind = "PERMANENT" if permanent else "TRAFFIC/RATE"
        super().__init__(f"[{kind} profile={profile or 'default'}] {detail}")


def _classify_gflow_error(text: str) -> str | None:
    low = text.lower()
    if any(
        tok in low
        for tok in ("auth", "credit", "configurationerror", "insufficient", "login", "session expired", "not logged in")
    ):
        return "permanent"
    if any(
        tok in low
        for tok in (
            "too_much_traffic",
            "unusual_activity",
            "rate_limit",
            "rate limit",
            "quota",
            "resource_exhausted",
            "daily limit",
            "429",
        )
    ):
        return "traffic"
    return None


def _generate_one_single(
    banner_name: str,
    info: dict,
    spec: dict,
    work_dir: Path,
    out_png_path: Path,
    extra_rule: str = "",
    remove_bboxes: list[dict] | None = None,
    profile: str | None = None,
) -> dict:
    import numpy as np
    import time

    stem = Path(banner_name).stem
    work_dir.mkdir(parents=True, exist_ok=True)
    orig_rgba = Image.open(ROOT / info["src_path"]).convert("RGBA")
    ow, oh = orig_rgba.size
    paste_h = int(round(PASTE_W * oh / ow))
    paste_y = (CANVAS_H - paste_h) // 2

    canvas = Image.new("RGBA", (CANVAS_W, CANVAS_H), (*btb.BG_RGB, 255))
    up_im = orig_rgba.resize((PASTE_W, paste_h), Image.Resampling.LANCZOS)
    canvas.alpha_composite(up_im, (PASTE_X, paste_y))
    jp_16x9 = work_dir / f"{stem}_16x9_jp.png"
    canvas.convert("RGB").save(jp_16x9)

    prompt = build_single_prompt(spec["style"], spec["layout_map"], remove_bboxes=remove_bboxes, ow=ow, oh=oh)
    if extra_rule:
        prompt += "\n- " + extra_rule

    r_dir = "/tmp/banner_single"
    r_in = f"{r_dir}/{stem}_16x9_jp.png"
    r_out = f"{r_dir}/{stem}_16x9_out.png"
    local_ai: Path | None = None
    profile_args = f", '--profile', {profile!r}" if profile else ""

    for attempt in range(3):
        try:
            subprocess.run(["ssh", "macmini", f"mkdir -p {r_dir}"], check=True)
            subprocess.run(["scp", str(jp_16x9), f"macmini:{r_in}"], check=True)
            py_remote = (
                "import subprocess, sys\n"
                f"cmd = ['gflow', 'image', 'generate', {prompt!r}, '--ref', {r_in!r}, "
                "'--model', 'nano2.1', '--aspect', '16:9', '--out-file', "
                f"{r_out!r}{profile_args}, '--json']\n"
                "res = subprocess.run(cmd, capture_output=True, text=True)\n"
                "if res.returncode != 0:\n"
                "    print(res.stdout, file=sys.stderr)\n"
                "    print(res.stderr, file=sys.stderr)\n"
                "    sys.exit(res.returncode)\n"
                "print(res.stdout)\n"
            )
            zsh_script = (
                'export PATH="$HOME/.local/bin:/opt/homebrew/bin:/usr/local/bin:$PATH"\n'
                'export GFLOW_CLI_UPDATE_CHECK=0\n'
                'export GFLOW_CLI_LEASE_WAIT_SECONDS=60\n'
                "python3 - << 'PYEOF'\n" + py_remote + "PYEOF\n"
            )
            proc = subprocess.run(["ssh", "macmini", "zsh", "-s"], input=zsh_script.encode("utf-8"), capture_output=True)
            stdout_txt = proc.stdout.decode("utf-8", errors="replace").strip()
            stderr_txt = proc.stderr.decode("utf-8", errors="replace").strip()
            if proc.returncode != 0:
                combined = f"{stdout_txt}\n{stderr_txt}".strip()
                err_kind = _classify_gflow_error(combined)
                if err_kind == "permanent":
                    raise ProfileBlockedError(profile, f"FATAL gflow error for {banner_name}: {stderr_txt or stdout_txt}", permanent=True)
                if err_kind == "traffic":
                    raise ProfileBlockedError(profile, f"gflow rc={proc.returncode} for {banner_name}: {(stderr_txt or stdout_txt)[:300]}", permanent=False)
                raise OSError(f"Transient gflow rc={proc.returncode}: {stderr_txt[:260]}")

            payload = json.loads(stdout_txt[stdout_txt.find("{") : stdout_txt.rfind("}") + 1])
            remote_path = payload["images"][0]["local_path"]
            ext = Path(remote_path).suffix or ".jpg"
            local_ai = work_dir / f"{stem}_16x9_out{ext}"
            tmp_dl = local_ai.with_suffix(".tmp" + ext)
            subprocess.run(["scp", f"macmini:{remote_path}", str(tmp_dl)], check=True)
            os.replace(tmp_dl, local_ai)
            break
        except (subprocess.CalledProcessError, OSError, json.JSONDecodeError) as exc:
            print(f"[SINGLE GEN retry {attempt + 1}/3] ({profile or 'default'}) {banner_name}: {exc}", flush=True)
            if attempt == 2:
                raise
            time.sleep(5 * (attempt + 1))

    assert local_ai is not None
    ai_im = Image.open(local_ai).convert("RGB")
    aw, ah = ai_im.size
    crop_box = (
        int(round(PASTE_X / CANVAS_W * aw)),
        int(round(paste_y / CANVAS_H * ah)),
        int(round((PASTE_X + PASTE_W) / CANVAS_W * aw)),
        int(round((paste_y + paste_h) / CANVAS_H * ah)),
    )
    jp_rgb = Image.open(jp_16x9).convert("RGB")
    crop_box = btb._find_best_crop_shift(jp_rgb, ai_im, crop_box, max_shift=16)
    ko_raw = ai_im.crop(crop_box).resize((ow, oh), Image.Resampling.LANCZOS).convert("RGBA")
    ko_im = btb._preserve_outer_border(orig_rgba, ko_raw)
    bap._atomic_save_png(ko_im, out_png_path)

    # Deterministic untranslated check on layout_map bboxes
    jp_arr = np.array(orig_rgba.convert("RGB"), dtype=np.float32)
    ko_arr = np.array(ko_im.convert("RGB"), dtype=np.float32)
    mads = []
    untranslated = False
    for t in spec["layout_map"].get("texts", []):
        bb = t["bbox"]
        x0 = max(0, int(round(float(bb["x"]) / 100.0 * ow)))
        y0 = max(0, int(round(float(bb["y"]) / 100.0 * oh)))
        x1 = min(ow, int(round((float(bb["x"]) + float(bb["w"])) / 100.0 * ow)))
        y1 = min(oh, int(round((float(bb["y"]) + float(bb["h"])) / 100.0 * oh)))
        if x1 > x0 + 4 and y1 > y0 + 4:
            mad = float(np.mean(np.abs(jp_arr[y0:y1, x0:x1] - ko_arr[y0:y1, x0:x1])))
            mads.append(round(mad, 2))
            if mad < 8.0:
                untranslated = True
    res_meta = {"band_mads": mads, "untranslated_band": untranslated}
    if profile:
        res_meta["profile"] = profile
    return res_meta


def _load_single_manifest(wave: str) -> dict:
    p = WAVES_SINGLE_DIR / wave / "manifest.json"
    if p.is_file():
        return json.loads(p.read_text(encoding="utf-8"))
    return {"wave": wave, "generated": {}, "qa": {}}


def _save_single_manifest(wave: str, manifest: dict) -> None:
    bap._atomic_write_json(WAVES_SINGLE_DIR / wave / "manifest.json", manifest)


def cmd_generate_wave(wave: str, force: bool = False) -> None:
    q_path = bap.WAVES_SPEC_DIR / f"{wave}_queue.json"
    specs_path = bap.WAVES_SPEC_DIR / f"{wave}_single_specs.json"
    files = json.loads(q_path.read_text(encoding="utf-8"))["files"]
    specs = json.loads(specs_path.read_text(encoding="utf-8"))
    inv = json.loads(INV_PATH.read_text(encoding="utf-8"))["items"]

    work_dir = WAVES_SINGLE_DIR / wave / "work"
    manifest = _load_single_manifest(wave)
    SINGLE_ALL_DIR.mkdir(parents=True, exist_ok=True)

    for idx, name in enumerate(files, 1):
        out_p = SINGLE_ALL_DIR / name
        if not force and manifest["generated"].get(name, {}).get("status") == "done" and out_p.is_file():
            continue
        metrics = _generate_one_single(name, inv[name], specs[name], work_dir, out_p)
        manifest["generated"][name] = {"status": "done", "attempts": manifest["generated"].get(name, {}).get("attempts", 0) + 1, **metrics}
        _save_single_manifest(wave, manifest)
        print(f"[SINGLE GEN] {idx}/{len(files)} {name}: mad={metrics['band_mads']} untrans={metrics['untranslated_band']}")


def _qa_ko_sheet_group(
    chunk: list[tuple[str, dict, Path]], model: str = "gemini-flash", check_corner_clean: bool = False
) -> dict[str, dict]:
    import io, base64

    sheet = Image.new("RGBA", (680, 28 + 266 * len(chunk)), (32, 34, 42, 255))
    sd = ImageDraw.Draw(sheet)
    expected_lines = []
    for i, (name, spec, ko_p) in enumerate(chunk):
        y0 = 24 + i * 266
        sd.text((20, y0 - 16), f"{i + 1}. {name}", fill=(255, 240, 160, 255))
        sheet.alpha_composite(Image.open(ko_p).convert("RGBA"), (20, y0))
        ko_txt = " | ".join(t["ko"] for t in spec["layout_map"].get("texts", []))
        expected_lines.append(f"{i + 1}. {name} | expected_ko=[{ko_txt}]")

    buf = io.BytesIO()
    sheet.convert("RGB").save(buf, format="PNG")
    b64 = base64.b64encode(buf.getvalue()).decode("ascii")
    extra_fail = (
        "\n   - Small corner credit text (e.g., white text at any corner) still remains unremoved."
        if check_corner_clean
        else ""
    )
    prompt = f"""Inspect these {len(chunk)} KO-translated game banners stacked top-to-bottom.
Expected Korean:
{chr(10).join(expected_lines)}

For EVERY banner 1..{len(chunk)}:
1. First transcribe the Korean text you ACTUALLY SEE into `observed_ko`.
2. Mark `verdict: "fail"` ONLY if:
   - Untranslated Japanese characters (hiragana/katakana/kanji) remain in translated text areas.
   - Korean text has broken/garbled jamo, severe clipping, or missing lines vs expected_ko.
   - Text shifted badly out of its banner/badge/ribbon or characters/icons are badly corrupted.{extra_fail}
Minor spacing or slight wording nuances are PASS.

Return JSON: {{"results": [{{"name": "<file>", "observed_ko": "...", "verdict": "pass|fail", "reason": "short reason if fail else ok"}}]}}"""

    res = bap._keyrouter_call([{"type": "image_url", "image_url": {"url": f"data:image/png;base64,{b64}"}}, {"type": "text", "text": prompt}], model=model)
    return {r["name"]: r for r in res.get("results", [])}


def cmd_qa_wave(wave: str, max_repairs: int = 2, model: str = "gemini-flash") -> dict:
    q_path = bap.WAVES_SPEC_DIR / f"{wave}_queue.json"
    specs_path = bap.WAVES_SPEC_DIR / f"{wave}_single_specs.json"
    files = json.loads(q_path.read_text(encoding="utf-8"))["files"]
    specs = json.loads(specs_path.read_text(encoding="utf-8"))
    inv = json.loads(INV_PATH.read_text(encoding="utf-8"))["items"]
    work_dir = WAVES_SINGLE_DIR / wave / "work"
    manifest = _load_single_manifest(wave)

    def _run_qa_pass(target_names: list[str]) -> list[tuple[str, str]]:
        fails_local: list[tuple[str, str]] = []
        for i in range(0, len(target_names), 6):
            sub = target_names[i : i + 6]
            chunk = [(n, specs[n], SINGLE_ALL_DIR / n) for n in sub if (SINGLE_ALL_DIR / n).is_file()]
            if not chunk:
                continue
            qa_map = _qa_ko_sheet_group(chunk, model=model)
            for n, _, _ in chunk:
                g = manifest["generated"].get(n, {})
                vlm = qa_map.get(n, {"verdict": "fail", "reason": "missing_qa_row"})
                reasons = []
                if g.get("untranslated_band"):
                    reasons.append("deterministic_untranslated_band")
                if vlm.get("verdict") != "pass":
                    reasons.append(vlm.get("reason", "vlm_fail"))
                verdict = "fail" if reasons else "pass"
                manifest["qa"][n] = {"verdict": verdict, "reason": "; ".join(reasons) if reasons else "ok"}
                if verdict == "fail":
                    fails_local.append((n, manifest["qa"][n]["reason"]))
            _save_single_manifest(wave, manifest)
            print(f"[SINGLE QA] checked {min(i + 6, len(target_names))}/{len(target_names)}, fails={len(fails_local)}")
        return fails_local

    fails = _run_qa_pass(files)
    repaired_ok = 0
    for r_round in range(1, max_repairs + 1):
        if not fails:
            break
        print(f"[SINGLE REPAIR round {r_round}/{max_repairs}] {len(fails)} banners...")
        round_targets = []
        for n, reason in fails:
            extra = f"CRITICAL: bbox coordinates are exact, do not shift by even 1%. Previous issue: {reason}"
            metrics = _generate_one_single(n, inv[n], specs[n], work_dir, SINGLE_ALL_DIR / n, extra_rule=extra)
            manifest["generated"][n] = {"status": "done", "attempts": manifest["generated"].get(n, {}).get("attempts", 0) + 1, **metrics}
            round_targets.append(n)
        _save_single_manifest(wave, manifest)
        prev_fail_set = {n for n, _ in fails}
        fails = _run_qa_pass(round_targets)
        repaired_ok += len(prev_fail_set - {n for n, _ in fails})

    rem_fails = {k: v["reason"] for k, v in manifest["qa"].items() if v.get("verdict") != "pass"}
    report = {
        "wave": wave,
        "checked": len(manifest["qa"]),
        "passed": len(manifest["qa"]) - len(rem_fails),
        "repaired_ok": repaired_ok,
        "remaining_fails": rem_fails,
    }
    bap._atomic_write_json(WAVES_SINGLE_DIR / wave / f"{wave}_qa_report.json", report)
    print(f"[SINGLE REPORT] {wave}: {report['passed']}/{report['checked']} passed, {len(rem_fails)} remaining fails")
    return report


def cmd_test_vortex_1pass(model: str = "gemini-flash") -> Path:
    targets = [
        "00cb38793917963f.png",
        "07c4b7891a31206d.png",
        "15c06b63fe3ffe3f.png",
        "0126f5028638e1dc.png",
    ]
    audit = json.loads((ROOT / "translations/banners-ko/vortex_284_audit.json").read_text(encoding="utf-8"))
    inv = json.loads(INV_PATH.read_text(encoding="utf-8"))["items"]

    out_dir = ROOT / "build/out/banners_ko/vortex_1pass_pilot"
    work_dir = out_dir / "work"
    out_dir.mkdir(parents=True, exist_ok=True)
    work_dir.mkdir(parents=True, exist_ok=True)

    infos: list[dict] = []
    for f in targets:
        a = audit[f]
        sname = a.get("standin_name", "")
        inv_entry = inv.get(sname, {})
        infos.append(
            {
                "name": f,
                "src_path": f"build/out/jp_offline/engine/static/client/files/ko/vortex_banner/{f}",
                "size": a["size"],
                "area_ja": inv_entry.get("area_ja", ""),
                "area_ko": inv_entry.get("area_ko", ""),
            }
        )

    print(f"[1PASS PILOT] Analyzing {len(infos)} banners via keyrouter ({model})...")
    specs = analyze_banners_batch(infos, model=model)
    bap._atomic_write_json(out_dir / "specs.json", specs)

    for idx, (f, info) in enumerate(zip(targets, infos), 1):
        remove_bboxes = [c["bbox"] for c in audit[f].get("clutter", [])]
        print(f"[1PASS PILOT {idx}/{len(targets)}] Generating {f} (cleanup boxes={len(remove_bboxes)})...")
        metrics = _generate_one_single(
            f,
            info,
            specs[f],
            work_dir,
            out_dir / f,
            remove_bboxes=remove_bboxes,
        )
        print(f"  -> {f}: mad={metrics['band_mads']} untrans={metrics['untranslated_band']}")

    sheet = Image.new("RGBA", (1340, 28 + 275 * len(targets)), (32, 34, 42, 255))
    sd = ImageDraw.Draw(sheet)
    for idx, (f, info) in enumerate(zip(targets, infos)):
        y0 = 10 + idx * 275
        orig_rgba = Image.open(ROOT / info["src_path"]).convert("RGBA")
        ko_rgba = Image.open(out_dir / f).convert("RGBA")
        sd.text((20, y0), f"{idx + 1}. JP_ORIG ({f})", fill=(255, 240, 160, 255))
        sd.text((680, y0), f"{idx + 1}. KO_1PASS (TRANSLATE + CORNER CLEANUP)", fill=(160, 255, 190, 255))
        sheet.alpha_composite(orig_rgba, (20, y0 + 22))
        sheet.alpha_composite(ko_rgba, (680, y0 + 22))

    cmp_out = out_dir / "vortex_1pass_pilot_compare.png"
    bap._atomic_save_png(sheet.convert("RGB"), cmp_out)
    art_cmp = ARTIFACT_DIR / "vortex_1pass_pilot_compare.png"
    shutil.copy2(cmp_out, art_cmp)
    print(f"[1PASS PILOT] Saved:\n  {cmp_out}\n  {art_cmp}")
    return cmp_out


def _load_vortex_cp205_items() -> tuple[list[str], dict[str, dict], dict[str, list[dict]]]:
    clean5 = {
        "08e99d6dbb0091b7.png",
        "34bdb26ccf796b0b.png",
        "7116aa1d5284d743.png",
        "c11e15424b9116a9.png",
        "d936376c923e42fc.png",
    }
    audit = json.loads((ROOT / "translations/banners-ko/vortex_284_audit.json").read_text(encoding="utf-8"))
    inv = json.loads(INV_PATH.read_text(encoding="utf-8"))["items"]
    files = sorted(
        k
        for k, v in audit.items()
        if k not in clean5 and v.get("clutter") and all(c.get("kind") == "copyright" for c in v["clutter"])
    )
    assert len(files) == 205, f"Expected 205 copyright-only vortex banners, got {len(files)}"
    infos: dict[str, dict] = {}
    remove_map: dict[str, list[dict]] = {}
    for k in files:
        a = audit[k]
        sname = a.get("standin_name", "")
        inv_entry = inv.get(sname, {})
        infos[k] = {
            "name": k,
            "src_path": f"build/out/jp_offline/engine/static/client/files/ko/vortex_banner/{k}",
            "size": a["size"],
            "area_ja": inv_entry.get("area_ja", ""),
            "area_ko": inv_entry.get("area_ko", ""),
        }
        remove_map[k] = [c["bbox"] for c in a["clutter"]]
    return files, infos, remove_map


def cmd_vortex_cp205(
    stage: str, batch_size: int = 4, model: str = "gemini-flash", force: bool = False
) -> None:
    from collections import Counter, defaultdict

    wave = "vortex_cp205"
    files, infos, remove_map = _load_vortex_cp205_items()
    specs_path = bap.WAVES_SPEC_DIR / f"{wave}_single_specs.json"
    work_dir = WAVES_SINGLE_DIR / wave / "work"

    if stage in ("analyze", "all"):
        specs: dict[str, dict] = json.loads(specs_path.read_text(encoding="utf-8")) if specs_path.is_file() else {}
        pending = [n for n in files if n not in specs or "style" not in specs[n] or "layout_map" not in specs[n]]
        print(
            f"[VORTEX CP205 ANALYZE] total={len(files)}, cached={len(files) - len(pending)}, pending={len(pending)} (batch_size={batch_size}, model={model})",
            flush=True,
        )
        for i in range(0, len(pending), batch_size):
            chunk = pending[i : i + batch_size]
            batch_infos = [infos[n] for n in chunk]
            try:
                res = analyze_banners_batch(batch_infos, model=model)
            except Exception as exc:
                print(f"[ANALYZE fallback 2x] {chunk}: {type(exc).__name__}: {str(exc)[:160]}", flush=True)
                res = {}
                for sub_i in range(0, len(batch_infos), 2):
                    res.update(analyze_banners_batch(batch_infos[sub_i : sub_i + 2], model=model))
            for n in chunk:
                if n not in res or "style" not in res[n] or "layout_map" not in res[n]:
                    res.update(analyze_banners_batch([infos[n]], model=model))
                specs[n] = res[n]
            bap._atomic_write_json(specs_path, specs)
            print(
                f"[VORTEX CP205 ANALYZE] {min(i + batch_size, len(pending))}/{len(pending)} done (total cached={len(specs)}/{len(files)})",
                flush=True,
            )

        ja_counts: Counter[str] = Counter()
        ja_to_ko: dict[str, Counter[str]] = defaultdict(Counter)
        for n in files:
            for t in specs[n]["layout_map"].get("texts", []):
                ja = str(t.get("ja", "")).strip()
                ko = str(t.get("ko", "")).strip()
                if ja:
                    ja_counts[ja] += 1
                    ja_to_ko[ja][ko] += 1
        candidates = [
            {"ja": ja, "count": cnt, "has_variants": len(ja_to_ko[ja]) > 1, "variants": dict(ja_to_ko[ja].most_common())}
            for ja, cnt in ja_counts.most_common()
            if cnt >= 2
        ]
        gloss_path = bap.WAVES_SPEC_DIR / f"{wave}_glossary_candidates.json"
        bap._atomic_write_json(gloss_path, {"wave": wave, "total_banners": len(files), "candidates": candidates})
        var_cnt = sum(1 for c in candidates if c["has_variants"])
        print(f"[VORTEX CP205 GLOSSARY] {len(candidates)} repeated phrases, {var_cnt} with variants -> {gloss_path}", flush=True)

    if stage in ("generate", "all"):
        specs = json.loads(specs_path.read_text(encoding="utf-8"))
        manifest = _load_single_manifest(wave)
        VORTEX_KO_DIR.mkdir(parents=True, exist_ok=True)
        pilot_dir = ROOT / "build/out/banners_ko/vortex_1pass_pilot"
        for seed_name in ("00cb38793917963f.png", "07c4b7891a31206d.png", "15c06b63fe3ffe3f.png"):
            src_seed = pilot_dir / seed_name
            dst_seed = VORTEX_KO_DIR / seed_name
            if not force and src_seed.is_file():
                if not dst_seed.is_file():
                    shutil.copy2(src_seed, dst_seed)
                if manifest["generated"].get(seed_name, {}).get("status") != "done":
                    manifest["generated"][seed_name] = {"status": "done", "attempts": 1, "seeded_from_pilot": True}
        _save_single_manifest(wave, manifest)

        for idx, name in enumerate(files, 1):
            out_p = VORTEX_KO_DIR / name
            if not force and manifest["generated"].get(name, {}).get("status") == "done" and out_p.is_file():
                continue
            try:
                metrics = _generate_one_single(
                    name, infos[name], specs[name], work_dir, out_p, remove_bboxes=remove_map[name]
                )
                manifest["generated"][name] = {
                    "status": "done",
                    "attempts": manifest["generated"].get(name, {}).get("attempts", 0) + 1,
                    **metrics,
                }
                _save_single_manifest(wave, manifest)
                print(
                    f"[VORTEX CP205 GEN] {idx}/{len(files)} {name}: mad={metrics['band_mads']} untrans={metrics['untranslated_band']}",
                    flush=True,
                )
            except Exception as exc:
                msg = str(exc)
                if "FATAL gflow error" in msg or any(tok in msg.lower() for tok in ("auth", "credit", "insufficient", "login")):
                    _save_single_manifest(wave, manifest)
                    raise
                manifest["generated"][name] = {
                    "status": "error",
                    "attempts": manifest["generated"].get(name, {}).get("attempts", 0) + 1,
                    "error": msg[:260],
                }
                _save_single_manifest(wave, manifest)
                print(f"[VORTEX CP205 GEN ERROR] {idx}/{len(files)} {name}: {msg[:200]}", flush=True)

    if stage in ("qa", "all"):
        specs = json.loads(specs_path.read_text(encoding="utf-8"))
        manifest = _load_single_manifest(wave)
        max_repairs = 2

        def _run_cp205_qa(target_names: list[str]) -> list[tuple[str, str]]:
            fails_local: list[tuple[str, str]] = []
            for i in range(0, len(target_names), 6):
                sub = target_names[i : i + 6]
                chunk = [(n, specs[n], VORTEX_KO_DIR / n) for n in sub if (VORTEX_KO_DIR / n).is_file()]
                qa_map = _qa_ko_sheet_group(chunk, model=model, check_corner_clean=True) if chunk else {}
                for n in sub:
                    g = manifest["generated"].get(n, {})
                    out_p = VORTEX_KO_DIR / n
                    reasons = []
                    if not out_p.is_file() or g.get("status") == "error":
                        reasons.append(f"missing_or_error: {g.get('error', 'no_file')[:120]}")
                    else:
                        vlm = qa_map.get(n, {"verdict": "fail", "reason": "missing_qa_row"})
                        if g.get("untranslated_band"):
                            reasons.append("deterministic_untranslated_band")
                        if vlm.get("verdict") != "pass":
                            reasons.append(vlm.get("reason", "vlm_fail"))
                    verdict = "fail" if reasons else "pass"
                    manifest["qa"][n] = {"verdict": verdict, "reason": "; ".join(reasons) if reasons else "ok"}
                    if verdict == "fail":
                        fails_local.append((n, manifest["qa"][n]["reason"]))
                _save_single_manifest(wave, manifest)
                print(
                    f"[VORTEX CP205 QA] checked {min(i + 6, len(target_names))}/{len(target_names)}, fails={len(fails_local)}",
                    flush=True,
                )
            return fails_local

        fails = _run_cp205_qa(files)
        repaired_ok = 0
        for r_round in range(1, max_repairs + 1):
            if not fails:
                break
            print(f"[VORTEX CP205 REPAIR round {r_round}/{max_repairs}] {len(fails)} banners...", flush=True)
            round_targets = []
            for n, reason in fails:
                extra = f"CRITICAL: bbox coordinates are exact, do not shift by even 1%. Previous issue: {reason}"
                try:
                    metrics = _generate_one_single(
                        n, infos[n], specs[n], work_dir, VORTEX_KO_DIR / n, extra_rule=extra, remove_bboxes=remove_map[n]
                    )
                    manifest["generated"][n] = {
                        "status": "done",
                        "attempts": manifest["generated"].get(n, {}).get("attempts", 0) + 1,
                        **metrics,
                    }
                except Exception as exc:
                    msg = str(exc)
                    if "FATAL gflow error" in msg or any(tok in msg.lower() for tok in ("auth", "credit", "insufficient", "login")):
                        _save_single_manifest(wave, manifest)
                        raise
                    manifest["generated"][n] = {
                        "status": "error",
                        "attempts": manifest["generated"].get(n, {}).get("attempts", 0) + 1,
                        "error": msg[:260],
                    }
                round_targets.append(n)
            _save_single_manifest(wave, manifest)
            prev_fail_set = {n for n, _ in fails}
            fails = _run_cp205_qa(round_targets)
            repaired_ok += len(prev_fail_set - {n for n, _ in fails})

        rem_fails = {k: v["reason"] for k, v in manifest["qa"].items() if v.get("verdict") != "pass"}
        report = {
            "wave": wave,
            "checked": len(manifest["qa"]),
            "passed": len(manifest["qa"]) - len(rem_fails),
            "repaired_ok": repaired_ok,
            "remaining_fails": rem_fails,
        }
        bap._atomic_write_json(WAVES_SINGLE_DIR / wave / f"{wave}_qa_report.json", report)
        print(
            f"[VORTEX CP205 REPORT] {report['passed']}/{report['checked']} passed, repaired_ok={repaired_ok}, {len(rem_fails)} remaining fails",
            flush=True,
        )


def _load_vortex_rest79_items() -> tuple[list[str], dict[str, dict]]:
    clean5 = {
        "08e99d6dbb0091b7.png",
        "34bdb26ccf796b0b.png",
        "7116aa1d5284d743.png",
        "c11e15424b9116a9.png",
        "d936376c923e42fc.png",
    }
    audit = json.loads((ROOT / "translations/banners-ko/vortex_284_audit.json").read_text(encoding="utf-8"))
    inv = json.loads(INV_PATH.read_text(encoding="utf-8"))["items"]
    pure74 = sorted(k for k, v in audit.items() if k not in clean5 and not v.get("clutter"))
    files = sorted(list(clean5) + pure74)
    assert len(files) == 79, f"Expected 79 remaining vortex banners, got {len(files)}"
    infos: dict[str, dict] = {}
    for k in files:
        a = audit[k]
        sname = a.get("standin_name", "")
        inv_entry = inv.get(sname, {})
        src = (
            f"build/out/banners_ko/vortex_clean/{k}"
            if k in clean5
            else f"build/out/jp_offline/engine/static/client/files/ko/vortex_banner/{k}"
        )
        infos[k] = {
            "name": k,
            "src_path": src,
            "size": a["size"],
            "area_ja": inv_entry.get("area_ja", ""),
            "area_ko": inv_entry.get("area_ko", ""),
        }
    return files, infos


def cmd_vortex_rest79(force: bool = False) -> None:
    wave = "vortex_rest79"
    files, infos = _load_vortex_rest79_items()
    specs_path = bap.WAVES_SPEC_DIR / f"{wave}_single_specs.json"
    work_dir = WAVES_SINGLE_DIR / wave / "work"
    specs = json.loads(specs_path.read_text(encoding="utf-8"))
    manifest = _load_single_manifest(wave)
    VORTEX_KO_DIR.mkdir(parents=True, exist_ok=True)

    for idx, name in enumerate(files, 1):
        out_p = VORTEX_KO_DIR / name
        if not force and manifest["generated"].get(name, {}).get("status") == "done" and out_p.is_file():
            continue
        try:
            metrics = _generate_one_single(name, infos[name], specs[name], work_dir, out_p)
            manifest["generated"][name] = {
                "status": "done",
                "attempts": manifest["generated"].get(name, {}).get("attempts", 0) + 1,
                **metrics,
            }
            _save_single_manifest(wave, manifest)
            print(
                f"[VORTEX REST79 GEN] {idx}/{len(files)} {name}: mad={metrics['band_mads']} untrans={metrics['untranslated_band']}",
                flush=True,
            )
        except Exception as exc:
            msg = str(exc)
            if "FATAL gflow error" in msg or any(tok in msg.lower() for tok in ("auth", "credit", "insufficient", "login")):
                _save_single_manifest(wave, manifest)
                raise
            manifest["generated"][name] = {
                "status": "error",
                "attempts": manifest["generated"].get(name, {}).get("attempts", 0) + 1,
                "error": msg[:260],
            }
            _save_single_manifest(wave, manifest)
            print(f"[VORTEX REST79 GEN ERROR] {idx}/{len(files)} {name}: {msg[:200]}", flush=True)


def _load_native520_items() -> tuple[list[str], dict[str, dict]]:
    art = json.loads((ROOT / "build/engine_overlay/jp_event_art.json").read_text(encoding="utf-8"))
    by_area = art.get("by_area", {})
    art_meta = art.get("art", {})
    inv = json.loads(INV_PATH.read_text(encoding="utf-8"))["items"]
    files = sorted({fn for fn in by_area.values() if not fn.startswith("name_") and not art_meta.get(fn, {}).get("path")})
    assert len(files) == 520, f"Expected 520 native CPK banners, got {len(files)}"
    infos: dict[str, dict] = {}
    for fn in files:
        src_rel = f"build/out/vortex_season/cpk_dump/raw/{fn}"
        inv_entry = inv.get(fn, {})
        sz = inv_entry.get("size")
        if not sz:
            with Image.open(ROOT / src_rel) as im:
                sz = list(im.size)
        infos[fn] = {
            "name": fn,
            "src_path": src_rel,
            "size": sz,
            "area_ja": inv_entry.get("area_ja", ""),
            "area_ko": inv_entry.get("area_ko", ""),
        }
    return files, infos


class ProfilePool:
    def __init__(self, profiles: list[str], cooldown_sec: float = 3600.0, max_consecutive_errors: int = 2) -> None:
        self.profiles = list(profiles)
        self.cooldown_sec = float(cooldown_sec)
        self.max_consecutive_errors = int(max_consecutive_errors)
        self.cur_idx = 0
        self.blocked_until: dict[str, float] = {}
        self.consecutive_errors: dict[str, int] = {}

    def current(self) -> str | None:
        if not self.profiles:
            return None
        return self.profiles[self.cur_idx]

    def record_success(self, profile: str | None) -> None:
        if profile:
            self.consecutive_errors[profile] = 0

    def mark_blocked(self, profile: str | None, reason: str, permanent: bool = False) -> None:
        import time

        if not profile:
            return
        self.blocked_until[profile] = float("inf") if permanent else (time.time() + self.cooldown_sec)
        self.consecutive_errors[profile] = 0
        cd_txt = "permanent" if permanent else f"{int(self.cooldown_sec)}s cooldown"
        print(f"[PROFILE BLOCKED] {profile} ({cd_txt}): {reason}", flush=True)

    def record_transient_error(self, profile: str | None, reason: str) -> bool:
        if not profile:
            return False
        cnt = self.consecutive_errors.get(profile, 0) + 1
        self.consecutive_errors[profile] = cnt
        if cnt >= self.max_consecutive_errors:
            self.mark_blocked(profile, f"{cnt} consecutive transient errors: {reason}", permanent=False)
            return True
        return False

    def pick_next(self, exclude: set[str]) -> str | None:
        import time

        if not self.profiles:
            return None
        now = time.time()
        n = len(self.profiles)
        for step in range(1, n + 1):
            cand_idx = (self.cur_idx + step) % n
            cand = self.profiles[cand_idx]
            if cand in exclude:
                continue
            if self.blocked_until.get(cand, 0.0) <= now:
                prev = self.profiles[self.cur_idx]
                self.cur_idx = cand_idx
                print(f"[PROFILE SWAP] {prev} -> {cand}", flush=True)
                return cand
        return None


def _is_native_footnote_to_erase(text_item: dict) -> bool:
    ja = str(text_item.get("ja", ""))
    return ("※" in ja) or ("無料召喚" in ja) or ("使用することができます" in ja)


def _prepare_native_spec_and_cleanup(spec: dict) -> tuple[dict, list[dict]]:
    clean_spec = dict(spec)
    lm = dict(spec.get("layout_map", {}))
    keep_texts = []
    remove_bboxes = []
    for t in lm.get("texts", []):
        if _is_native_footnote_to_erase(t):
            if isinstance(t.get("bbox"), dict):
                remove_bboxes.append(t["bbox"])
            continue
        ja_s = str(t.get("ja", "")).strip()
        ko_s = str(t.get("ko", "")).strip()
        if ja_s and ja_s == ko_s:
            continue
        keep_texts.append(t)
    lm["texts"] = keep_texts
    clean_spec["layout_map"] = lm
    return clean_spec, remove_bboxes


def cmd_native520(
    force: bool = False,
    profiles: list[str] | None = None,
    cooldown_sec: float = 3600.0,
    jitter: tuple[float, float] | None = None,
) -> None:
    import random
    import time

    wave = "native520"
    files, infos = _load_native520_items()
    specs_path = bap.WAVES_SPEC_DIR / f"{wave}_single_specs.json"
    work_dir = WAVES_SINGLE_DIR / wave / "work"
    specs = json.loads(specs_path.read_text(encoding="utf-8"))
    manifest = _load_single_manifest(wave)
    NATIVE_KO_DIR.mkdir(parents=True, exist_ok=True)

    pool = ProfilePool(profiles or [], cooldown_sec=cooldown_sec, max_consecutive_errors=2)
    if profiles:
        j_txt = f", jitter={jitter[0]:.1f}-{jitter[1]:.1f}s" if jitter else ""
        print(
            f"[NATIVE520] Profile pool enabled: {profiles} (start={pool.current()}, cooldown={int(cooldown_sec)}s{j_txt})",
            flush=True,
        )
    consecutive_global_errors = 0

    for idx, name in enumerate(files, 1):
        out_p = NATIVE_KO_DIR / name
        if not force and manifest["generated"].get(name, {}).get("status") == "done" and out_p.is_file():
            continue

        clean_spec, remove_bboxes = _prepare_native_spec_and_cleanup(specs[name])
        tried_profiles: set[str] = set()
        while True:
            active_profile = pool.current()
            try:
                metrics = _generate_one_single(
                    name,
                    infos[name],
                    clean_spec,
                    work_dir,
                    out_p,
                    remove_bboxes=remove_bboxes or None,
                    profile=active_profile,
                )
                pool.record_success(active_profile)
                consecutive_global_errors = 0
                manifest["generated"][name] = {
                    "status": "done",
                    "attempts": manifest["generated"].get(name, {}).get("attempts", 0) + 1,
                    **metrics,
                }
                _save_single_manifest(wave, manifest)
                done_cnt = sum(
                    1
                    for fn in files
                    if manifest["generated"].get(fn, {}).get("status") == "done" and (NATIVE_KO_DIR / fn).is_file()
                )
                print(
                    f"[NATIVE520 GEN] {idx}/{len(files)} (done={done_cnt}/{len(files)}, profile={active_profile or 'default'}) "
                    f"{name}: mad={metrics['band_mads']} untrans={metrics['untranslated_band']}",
                    flush=True,
                )
                if jitter and done_cnt < len(files):
                    time.sleep(random.uniform(jitter[0], jitter[1]))
                break
            except ProfileBlockedError as exc:
                msg = str(exc)
                if profiles:
                    pool.mark_blocked(active_profile, msg[:220], permanent=exc.permanent)
                    if active_profile:
                        tried_profiles.add(active_profile)
                    nxt = pool.pick_next(exclude=tried_profiles)
                    if nxt is not None:
                        continue
                    manifest["generated"][name] = {
                        "status": "error",
                        "attempts": manifest["generated"].get(name, {}).get("attempts", 0) + 1,
                        "error": msg[:260],
                    }
                    _save_single_manifest(wave, manifest)
                    print(
                        f"[NATIVE520 HALT] All profiles blocked/exhausted at {idx}/{len(files)} {name}. Stopping cleanly.",
                        flush=True,
                    )
                    raise RuntimeError(f"All gflow profiles blocked/exhausted at {name}: {msg[:200]}") from exc
                manifest["generated"][name] = {
                    "status": "error",
                    "attempts": manifest["generated"].get(name, {}).get("attempts", 0) + 1,
                    "error": msg[:260],
                }
                _save_single_manifest(wave, manifest)
                raise
            except Exception as exc:
                msg = str(exc)
                if "FATAL gflow error" in msg or any(tok in msg.lower() for tok in ("auth", "credit", "insufficient", "login")):
                    _save_single_manifest(wave, manifest)
                    raise
                if profiles and pool.record_transient_error(active_profile, msg[:180]):
                    if active_profile:
                        tried_profiles.add(active_profile)
                    nxt = pool.pick_next(exclude=tried_profiles)
                    if nxt is not None:
                        continue
                    manifest["generated"][name] = {
                        "status": "error",
                        "attempts": manifest["generated"].get(name, {}).get("attempts", 0) + 1,
                        "error": msg[:260],
                    }
                    _save_single_manifest(wave, manifest)
                    print(
                        f"[NATIVE520 HALT] All profiles exhausted after consecutive errors at {idx}/{len(files)} {name}. Stopping cleanly.",
                        flush=True,
                    )
                    raise RuntimeError(f"All gflow profiles exhausted at {name}: {msg[:200]}") from exc
                manifest["generated"][name] = {
                    "status": "error",
                    "attempts": manifest["generated"].get(name, {}).get("attempts", 0) + 1,
                    "error": msg[:260],
                }
                _save_single_manifest(wave, manifest)
                print(
                    f"[NATIVE520 GEN ERROR] {idx}/{len(files)} (profile={active_profile or 'default'}) {name}: {msg[:200]}",
                    flush=True,
                )
                consecutive_global_errors += 1
                if not profiles and consecutive_global_errors >= 3:
                    raise RuntimeError(f"3 consecutive errors without profile pool at {name}: {msg[:200]}") from exc
                break


def main() -> int:
    ap = argparse.ArgumentParser()
    group = ap.add_mutually_exclusive_group(required=True)
    group.add_argument("--banner", default=None)
    group.add_argument("--analyze-wave", default=None)
    group.add_argument("--generate-wave", default=None)
    group.add_argument("--qa-wave", default=None)
    group.add_argument("--all-wave", default=None)
    group.add_argument("--test-vortex-1pass", action="store_true")
    group.add_argument("--vortex-cp205", choices=["analyze", "generate", "qa", "all"], default=None)
    group.add_argument("--vortex-rest79", choices=["generate"], default=None)
    group.add_argument("--native520", choices=["generate"], default=None)
    ap.add_argument("--batch-size", type=int, default=4)
    ap.add_argument("--model", default="gemini-flash")
    ap.add_argument("--force", action="store_true")
    ap.add_argument("--profiles", default=None, help="Comma-separated gflow profile fallback order (e.g. gilsek.alt7,gilsek.alt8,gilsek4358)")
    ap.add_argument("--profile-cooldown", type=float, default=3600.0, help="Cooldown seconds before retrying a rate-limited profile")
    ap.add_argument("--jitter", default=None, help="Random sleep seconds between banners, e.g. '4-9' or '5'")
    ap.add_argument("--out-dir", type=Path, default=ROOT / "build/out/banners_ko/single_pilot")
    args = ap.parse_args()
    profile_list = [p.strip() for p in args.profiles.split(",") if p.strip()] if args.profiles else None
    jitter_range: tuple[float, float] | None = None
    if args.jitter:
        parts = [float(x) for x in args.jitter.split("-", 1)]
        jitter_range = (parts[0], parts[1]) if len(parts) == 2 else (0.0, parts[0])
    if args.banner:
        run_single(args.banner, args.out_dir if args.out_dir.is_absolute() else (ROOT / args.out_dir))
    elif args.analyze_wave:
        cmd_analyze_wave(args.analyze_wave, batch_size=args.batch_size, model=args.model)
    elif args.generate_wave:
        cmd_generate_wave(args.generate_wave, force=args.force)
    elif args.qa_wave:
        cmd_qa_wave(args.qa_wave, model=args.model)
    elif args.all_wave:
        cmd_analyze_wave(args.all_wave, batch_size=args.batch_size, model=args.model)
        cmd_generate_wave(args.all_wave, force=args.force)
        cmd_qa_wave(args.all_wave, model=args.model)
    elif args.test_vortex_1pass:
        cmd_test_vortex_1pass(model=args.model)
    elif args.vortex_cp205:
        cmd_vortex_cp205(args.vortex_cp205, batch_size=args.batch_size, model=args.model, force=args.force)
    elif args.vortex_rest79:
        cmd_vortex_rest79(force=args.force)
    elif args.native520:
        cmd_native520(force=args.force, profiles=profile_list, cooldown_sec=args.profile_cooldown, jitter=jitter_range)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
