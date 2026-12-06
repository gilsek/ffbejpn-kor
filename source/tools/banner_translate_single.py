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
UNIFIED_GLOSSARY_PATH = ROOT / "translations/banners-ko/v021_unified_banner_glossary.json"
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

EN_GLOSSARY_TEXT = """FFBE GL -> Korean Fixed Banner Glossary (MUST follow):
- Event (small ribbon/badge) -> 이벤트
- Elemental Battle -> 속성 배틀
- Story Event / Story Battle Event -> 스토리 이벤트
- Raid Event -> 레이드 이벤트
- Wave Battle Event -> 웨이브 배틀
- Trial Marathon -> 강적 연전
- Equipment Enhancement Event -> 장비 강화 이벤트
- Unit Intro Quest -> 유닛 체험 퀘스트
- Chronicle Battle -> 크로니클 배틀
- Clash of Wills -> 이계의 결전
- Chamber of the Vengeful -> 복수의 방
- Fundamental Forces -> 펀더멘털 포스
- Bonus Stage: Companion Battle -> 보너스 스테이지: 동행 배틀
- Turn Challenge -> 턴 챌린지
- Get awesome rewards! -> 호화 보상 획득!
- Challenge the almighty <X>! -> 강적 <X>에 도전하라!
- Play the event and get event-limited equipment! -> 이벤트를 플레이하고 한정 장비를 획득하자!
- Challenge familiar foes once again! -> 익숙한 강적들에게 다시 한번 도전하라!
- Clear missions and obtain fabulous rewards! -> 미션을 클리어하고 호화 보상을 획득하자!
- Clear daily for event equipment crafting materials and more! -> 매일 클리어하여 이벤트 장비 제작 소재를 획득하자!
- Defeat the boss for awesome rewards! -> 보스를 쓰러뜨리고 호화 보상을 획득하자!
- Take on the ultimate challenge! -> 최강의 시련에 도전하라!
- Charlotte -> 샤를로트 / Kyros -> 카이로스 / Crown Prince Noctis -> 창궁의 검 녹티스
- PRESERVE UNTOUCHED official franchise/IP logos & acronyms (do NOT list them in `texts` to translate):
  FINAL FANTASY, FFBE, NieR:Automata, Xenogears, TOMB RAIDER, DEUS EX, JUST CAUSE 3, KINGDOM HEARTS, DRAGON QUEST, VALKYRIE PROFILE, STAR OCEAN: ANAMNESIS, BRAVE FRONTIER, EX, NV, CG, © SQUARE ENIX / © SQEX."""

EN_TONE_GUIDE = """Korean Localization Tone Guide for GL Banners (STRICT):
- Use concise, punchy official Korean mobile RPG banner phrasing (natural game Korean, NO awkward literal translationese).
- Whenever `area_ko` or `override_hint` is provided AND matches the visual title on the banner, use that exact Korean title verbatim.
- If a banner has a visual title that differs from `area_ko` (for example a dungeon sub-banner or Unit Intro Quest banner), ALWAYS translate the ACTUAL English text visible on the image (honoring `override_hint` whenever given).
- Do NOT translate official franchise/IP logos (FINAL FANTASY, FFBE, NieR:Automata, Xenogears, TOMB RAIDER, DEUS EX, JUST CAUSE 3, KINGDOM HEARTS, DRAGON QUEST, VALKYRIE PROFILE, STAR OCEAN: ANAMNESIS, BRAVE FRONTIER, EX, NV)."""


def _src_text(t: dict, src_lang: str = "ja") -> str:
    if src_lang == "en":
        return str(t.get("en") or t.get("ja") or t.get("src") or "").strip()
    return str(t.get("ja") or t.get("en") or t.get("src") or "").strip()


def _resolve_src_path(src_path: str) -> Path:
    p = Path(src_path)
    return p if p.is_absolute() else (ROOT / p)


def _sanitize_layout_maps(layout_maps: list[dict], model: str = "gemini-flash", src_lang: str = "ja") -> None:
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

    gloss_ja: dict[str, str] = json.loads(GLOSSARY_JSON_PATH.read_text(encoding="utf-8")) if GLOSSARY_JSON_PATH.is_file() else {}
    gloss_en: dict[str, str] = {}
    if UNIFIED_GLOSSARY_PATH.is_file():
        ug = json.loads(UNIFIED_GLOSSARY_PATH.read_text(encoding="utf-8"))
        gloss_ja.update(ug.get("jp_banner_fixed", {}))
        gloss_en = {k.lower(): v for k, v in ug.get("en_banner_fixed", {}).items()}

    for lm in layout_maps:
        for t in lm.get("texts", []):
            if src_lang == "en":
                en_s = _src_text(t, "en")
                if en_s.lower() in gloss_en:
                    t["ko"] = gloss_en[en_s.lower()]
            else:
                ja = _src_text(t, "ja")
                if ja in gloss_ja:
                    t["ko"] = gloss_ja[ja]
            assert not JP_RE.search(t["ko"]), f"Japanese leak remained in ko: {t['ko']}"


def analyze_banners_batch(infos: list[dict], model: str = "gemini-flash", src_lang: str = "ja") -> dict[str, dict]:
    parts: list[dict] = []
    meta_lines = []
    for idx, info in enumerate(infos, 1):
        ow, oh = info["size"]
        parts.append(bap._b64_part(_resolve_src_path(info["src_path"])))
        hint = info.get("override_hint", "")
        hint_part = f' | override_hint="{hint}"' if hint else ""
        if src_lang == "en":
            meta_lines.append(
                f'{idx}. file="{info["name"]}" | size={ow}x{oh} | area_en="{info.get("area_en", "")}" | area_ko="{info.get("area_ko", "")}"{hint_part}'
            )
        else:
            meta_lines.append(
                f'{idx}. file="{info["name"]}" | size={ow}x{oh} | area_ja="{info.get("area_ja", "")}" | area_ko="{info.get("area_ko", "")}"{hint_part}'
            )

    if src_lang == "en":
        prompt = f"""Analyze these {len(infos)} FFBE Global (English) game banners (images 1..{len(infos)}) according to the banner-translate skill.
Metadata:
{chr(10).join(meta_lines)}

{EN_GLOSSARY_TEXT}

{EN_TONE_GUIDE}

For EACH banner 1..{len(infos)}, return `name`, `style`, and `layout_map`:
1. `style` (7 EXM layers; exclude character subjects and copy text itself; no vague words like "modern/clean/aesthetic"; use null if absent):
   `01_medium`, `02_palette`, `03_lighting`, `04_composition`, `05_materials`, `06_typography`, `07_reproduction_guardrails` (`must_keep` 5 items, `must_not` 5 items, `style_seed_40w`).
2. `layout_map` (percentage bbox relative to that single banner, origin top-left, left-to-right top-to-bottom):
   `canvas: {{"width": 640, "height": 240}}`, `texts`: [{{id, en, ko, bbox: {{x, y, w, h}}, font_size_rel, weight, color, stroke, align, z_order, bg_behind}}], `keep_logos`: [...].
   - List EVERY English text element that must be translated into Korean (red `Event` badge, category subtitle like `Elemental Battle`/`Story Event`/`Wave Battle Event`/`Raid Event`/`Trial Marathon`/`Unit Intro Quest`, main event/boss title, top/bottom reward/challenge taglines, `IT'S BACK!` / `OBTAIN! SELECT TICKET` if present).
   - `ko` must be natural Korean (keep official acronyms like EX, NV, CG, LV, VS, FFIV/FFX/FFXV intact; ZERO Japanese characters; replace ・ with ·).
   - Do NOT include preserved official franchise/IP logos (`FINAL FANTASY`, `FFBE`, `NieR:Automata`, `Xenogears`, `TOMB RAIDER`, `DEUS EX`, `JUST CAUSE 3`, `KINGDOM HEARTS`, `DRAGON QUEST`, `VALKYRIE PROFILE`, `STAR OCEAN: ANAMNESIS`, `BRAVE FRONTIER`, `EX`, `NV`, `© SQUARE ENIX`, `© SQEX`) in `texts`; list them in `keep_logos` instead.

Return JSON: {{"banners": [{{"name": "<file>", "style": {{...}}, "layout_map": {{...}}}}]}}"""
    else:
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
    _sanitize_layout_maps([b["layout_map"] for b in by_name.values() if "layout_map" in b], model=model, src_lang=src_lang)
    return by_name


def analyze_banner(info: dict, model: str = "gemini-flash", src_lang: str = "ja") -> tuple[dict, dict]:
    b = analyze_banners_batch([info], model=model, src_lang=src_lang)[info["name"]]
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


EN2KO_TYPO_CLAUSE = (
    "Preserve 100% of the original English game-logo display typography art on Hero Titles "
    "(all 3D bevels, metallic/fire/crystal gradients, heavy fantasy serif/brush/display strokes, "
    "drop shadows, outer glows, and 3D specular lighting—NEVER flatten Hero Titles into plain UI gothic); "
    "render Hero Titles at full original centerpiece cap-height inside ko_bbox while keeping "
    "category ribbons and CTA subtitles strictly compact (<40% of Hero Title height)"
)
_EN2KO_TYPO_CLAUSE_V1_MARKER = "Korean Hangul sized strictly to optical cap-height"


def resolve_translate_mode(mode: str | None = None, src_lang: str = "ja") -> str:
    if mode in ("jp2ko", "en2ko"):
        return mode
    return "en2ko" if src_lang == "en" else "jp2ko"


def _ko_line_em_width(line: str) -> float:
    w = 0.0
    for ch in line:
        if "\uac00" <= ch <= "\ud7a3" or "\u3040" <= ch <= "\u9fff":
            w += 1.0
        elif ch == " ":
            w += 0.42
        elif ch in ".,!?:;·'\"()[]~-–—★☆":
            w += 0.42
        else:
            w += 0.56
    return w


def _ko_display_em_width(line: str, tracking: float = 0.06, stroke_margin: float = 0.35) -> float:
    """Display game-logo Hangul em width including display tracking and heavy stroke/glow margin."""
    s = line.strip()
    base = max(1.5, _ko_line_em_width(s))
    n_gaps = max(0, len(s) - 1)
    return base + tracking * n_gaps + stroke_margin


def _split_balanced_two_lines(text: str) -> list[str]:
    if "\n" in text:
        return [ln.strip() for ln in text.splitlines() if ln.strip()] or [text]
    for sep in (": ", " - "):
        if sep in text:
            left, right = text.split(sep, 1)
            return [(left + sep.rstrip()).strip(), right.strip()]
    words = text.split()
    if len(words) < 2:
        return [text]
    best_pair = [text]
    best_score = float("inf")
    for i in range(1, len(words)):
        l1 = " ".join(words[:i])
        l2 = " ".join(words[i:])
        w1, w2 = _ko_line_em_width(l1), _ko_line_em_width(l2)
        score = max(w1, w2) + 0.15 * abs(w1 - w2)
        if score < best_score:
            best_score = score
            best_pair = [l1, l2]
    return best_pair


def _is_all_caps_en(en: str) -> bool:
    letters = [c for c in en if c.isalpha()]
    if not letters:
        return False
    return sum(1 for c in letters if c.isupper()) / len(letters) >= 0.85


def _clamp(val: float, lo: float, hi: float) -> float:
    return max(lo, min(hi, val))


def reorganize_en2ko_layout(spec: dict, ow: int | None = None, oh: int | None = None) -> dict:
    """Reorganize an EN->KO banner spec from raw Latin bboxes to optical Hangul CJK layout.

    Idempotent: preserves original English erase spans in `t["src_bbox"]` and recalculates
    compact optical Korean `t["bbox"]` from `src_bbox` on every call.
    """
    import copy

    out = copy.deepcopy(spec)
    lm = out.setdefault("layout_map", {})
    canvas = lm.get("canvas") or {}
    bw = float(ow or canvas.get("width") or 640)
    bh = float(oh or canvas.get("height") or 240)
    aspect = bh / bw  # 0.375 for 640x240

    texts = lm.get("texts") or []
    if not texts:
        lm["layout_mode"] = "en2ko"
        return out

    # Step 1: Normalize src_bbox & src_align for every item (idempotent anchor)
    src_boxes: list[dict[str, float]] = []
    src_aligns: list[str] = []
    for t in texts:
        sb_raw = t.get("src_bbox") or t["bbox"]
        sb = {k: round(float(sb_raw[k]), 2) for k in ("x", "y", "w", "h")}
        t["src_bbox"] = sb
        sa = str(t.get("src_align") or t.get("align") or "center").lower()
        t["src_align"] = sa
        src_boxes.append(sb)
        src_aligns.append(sa)

    # Identify pills & logos for horizontal adjacency detection
    pill_boxes: list[dict[str, float]] = []
    for t, sb in zip(texts, src_boxes):
        en_l = _src_text(t, "en").lower()
        if en_l == "event" and sb["w"] <= 26.0 and sb["y"] < 40.0:
            pill_boxes.append(sb)

    logo_boxes: list[dict[str, float]] = []
    for kl in lm.get("keep_logos") or []:
        if isinstance(kl, dict) and isinstance(kl.get("bbox"), dict):
            lb = kl["bbox"]
            lx, ly, lw, lh = float(lb["x"]), float(lb["y"]), float(lb["w"]), float(lb["h"])
            if lx + lw > 105.0 or ly + lh > 105.0:
                lx, ly, lw, lh = lx / bw * 100.0, ly / bh * 100.0, lw / bw * 100.0, lh / bh * 100.0
            logo_boxes.append({"x": lx, "y": ly, "w": lw, "h": lh})

    has_bottom_cta = any(sb["y"] >= 64.0 and sb["h"] <= 18.0 for sb in src_boxes)

    # Check if main title stack is explicitly left-aligned next to a left character (e.g. A Frosty / Offensive!)
    left_aligned_stack = sum(
        1 for sa, sb in zip(src_aligns, src_boxes)
        if sa == "left" and sb["x"] >= 30.0 and sb["y"] >= 28.0 and sb["y"] < 68.0
    ) >= 2

    # Step 2: Classify role and compute optical (h_ko, w_ko, x_ko, y_ko)
    roles: list[str] = []
    for idx, (t, sb, orig_align) in enumerate(zip(texts, src_boxes, src_aligns)):
        en = _src_text(t, "en")
        en_l = en.lower()
        ko = str(t.get("ko", "")).strip()
        tid_l = str(t.get("id", "")).lower()
        k_opt = 0.87 if _is_all_caps_en(en) else 0.78

        # Role classification
        is_event_pill = en_l == "event" and sb["w"] <= 26.0 and sb["y"] < 40.0
        is_corner = (
            (
                ("obtain!" in en_l or "select ticket" in en_l or "it's back" in en_l or en_l == "limited")
                and sb["y"] <= 25.0
                and sb["w"] <= 32.0
            )
            or (sb["x"] >= 74.0 and sb["y"] <= 20.0 and sb["w"] <= 26.0)
            or (sb["x"] <= 10.0 and sb["y"] <= 15.0 and sb["w"] <= 30.0 and ("ribbon" in tid_l or "back" in en_l))
        )
        is_bottom_cta = sb["y"] >= 64.0 and sb["h"] <= 18.0 and not is_corner
        is_top_cat = sb["y"] < 32.0 and sb["h"] <= 22.0 and not is_event_pill and not is_corner and len(texts) > 1
        # Keep prominent 2-line hero titles starting at y=15..25 (like Dangerous Woman Tour, Craft Material Quest,
        # Tomb Raider: The Great Pyramid, The Formidable Engels 2022, Halloween) as main_title, not category_ribbon.
        if is_top_cat and sb["h"] >= 19.5 and ("chamber" not in en_l and "event" not in en_l and "battle" not in en_l):
            is_top_cat = False
        is_mid_sub = (
            not is_event_pill
            and not is_corner
            and not is_bottom_cta
            and not is_top_cat
            and 48.0 <= sb["y"] < 64.0
            and sb["h"] <= 20.5
            and any(
                j != idx and src_boxes[j]["y"] < sb["y"] - 8.0 and src_boxes[j]["h"] >= 14.0
                for j in range(len(texts))
            )
            and "chamber of supercite" not in en_l
        )

        if is_event_pill:
            role = "event_pill"
        elif is_corner:
            role = "corner_badge"
        elif is_top_cat:
            role = "category_ribbon"
        elif is_bottom_cta or is_mid_sub:
            role = "subtitle_or_cta"
        else:
            # Main title: decide solo_title vs 1-line vs 2-line
            ko_lines = [ln.strip() for ln in ko.splitlines() if ln.strip()] or [ko]
            if len(ko_lines) >= 2:
                role = "main_title_2line"
            else:
                em_1 = _ko_line_em_width(ko)
                fits_1line_at_15 = (em_1 * 15.0 * aspect * 1.10) <= (sb["w"] * 1.02)
                if sb["h"] >= 44.0 or (sb["h"] >= 31.0 and not fits_1line_at_15):
                    role = "main_title_2line"
                elif len(texts) == 1:
                    role = "solo_title"
                else:
                    role = "main_title_1line"

        roles.append(role)
        t["role"] = role

        # Check horizontal adjacency to event_pill or left-side keep_logo
        adj_left_anchor = False
        if role == "category_ribbon":
            for pb in pill_boxes:
                if abs(pb["y"] - sb["y"]) <= 12.0 and pb["x"] + pb["w"] <= sb["x"] + 8.0:
                    adj_left_anchor = True
                    break
            if not adj_left_anchor:
                for lb in logo_boxes:
                    if abs(lb["y"] - sb["y"]) <= 14.0 and lb["x"] + lb["w"] <= sb["x"] + 8.0:
                        adj_left_anchor = True
                        break

        sx, sy, sw, sh = sb["x"], sb["y"], sb["w"], sb["h"]
        cx = sx + sw / 2.0
        cy = sy + sh / 2.0

        if role == "corner_badge":
            t["bbox"] = dict(sb)
            continue

        if role == "event_pill":
            em = max(1.5, _ko_line_em_width(ko))
            h_ko = _clamp(sh * 0.84, 7.5, 9.0)
            w_ko = _clamp(em * h_ko * aspect * 1.15, sw * 0.72, sw)
            x_ko = cx - w_ko / 2.0
            y_ko = cy - h_ko / 2.0
            res_align = "center"
            frel = round(h_ko / 100.0, 3)

        elif role == "category_ribbon":
            em = max(1.5, _ko_line_em_width(ko))
            ko_lines = [ln.strip() for ln in ko.splitlines() if ln.strip()] or [ko]
            n_lines = len(ko_lines)
            if n_lines >= 2:
                em_max = max(_ko_line_em_width(ln) for ln in ko_lines)
                h_line = _clamp((sh / (n_lines * 1.06)) * k_opt, 7.0, 8.2)
                w_nat = em_max * h_line * aspect * 1.08
                w_max = max(sw, min(sw * 1.18, 94.0 - sx))
                if w_nat > w_max:
                    h_line = max(6.4, h_line * (w_max / w_nat))
                    w_nat = em_max * h_line * aspect * 1.08
                h_ko = h_line * (n_lines + 0.14 * (n_lines - 1))
                w_ko = min(w_nat, w_max)
                frel = round(h_line / 100.0, 3)
            else:
                h_ko = _clamp(sh * k_opt, 7.5, 9.0)
                w_nat = em * h_ko * aspect * 1.08
                w_max = max(sw, min(sw * 1.22, 94.0 - sx if adj_left_anchor else 88.0))
                if w_nat > w_max:
                    h_ko = max(7.0, h_ko * (w_max / w_nat))
                    w_nat = em * h_ko * aspect * 1.08
                w_ko = min(w_nat, w_max)
                frel = round(h_ko / 100.0, 3)

            if adj_left_anchor:
                x_ko = sx
                res_align = "left"
            elif orig_align == "right":
                x_ko = sx + sw - w_ko
                res_align = "right"
            elif orig_align == "left" and sx >= 30.0 and sw <= 36.0:
                x_ko = sx
                res_align = "left"
            else:
                x_ko = cx - w_ko / 2.0
                res_align = "center"
            y_ko = cy - h_ko / 2.0

        elif role == "subtitle_or_cta":
            ko_lines = [ln.strip() for ln in ko.splitlines() if ln.strip()] or [ko]
            n_lines = len(ko_lines)
            em_max = max(_ko_line_em_width(ln) for ln in ko_lines)
            if is_bottom_cta:
                h_line = _clamp((sh / max(1, n_lines)) * k_opt, 7.5, 9.0)
                pad = 1.06
                w_nat = em_max * h_line * aspect * pad
                # Never overwrite right-side boss/reward icons if original box ended before 76%
                right_limit = min(94.0, sx + sw + 4.0) if (sx + sw < 76.0) else 94.0
                left_limit = max(4.0, sx - 4.0) if (sx > 18.0) else 4.0
                w_max = max(sw, min(right_limit - left_limit, max(sw * 1.25, 64.0)))
                if w_nat > w_max:
                    h_line = max(7.0, h_line * (w_max / w_nat))
                    w_nat = em_max * h_line * aspect * pad
                w_ko = min(w_nat, w_max)
                h_ko = h_line * (n_lines + 0.14 * (n_lines - 1))
                x_ko = _clamp(cx - w_ko / 2.0, left_limit, right_limit - w_ko)
                y_ko = cy - h_ko / 2.0
                res_align = "center"
                frel = round(h_line / 100.0, 3)
            else:
                # Mid-banner secondary subtitle: strictly compact 7.5-9.0% for 2.5-2.7:1 Hero:Sub hierarchy
                h_ko = _clamp(sh * k_opt, 7.5, 9.0)
                w_nat = em_max * h_ko * aspect * 1.08
                w_max = max(sw, min(86.0, sw * 1.15))
                if w_nat > w_max:
                    h_ko = max(7.0, h_ko * (w_max / w_nat))
                    w_nat = em_max * h_ko * aspect * 1.08
                w_ko = min(w_nat, w_max)
                if left_aligned_stack and orig_align == "left" and sx >= 30.0:
                    x_ko = sx
                    res_align = "left"
                else:
                    x_ko = cx - w_ko / 2.0
                    res_align = "center"
                y_ko = cy - h_ko / 2.0
                frel = round(h_ko / 100.0, 3)

        elif role == "solo_title":
            # v2 Solo Title Banner (1 text block, e.g. Clash of Wills): preserve centerpiece grandeur
            h_ko = _clamp(sh * 1.14, 28.5, 31.0)
            em_disp = _ko_display_em_width(ko, tracking=0.06, stroke_margin=0.25)
            w_nat = em_disp * h_ko * aspect * 1.00
            w_hi = min(62.0, max(54.0, sw)) if _ko_line_em_width(ko) <= 6.5 else min(78.0, max(62.0, sw))
            w_ko = _clamp(w_nat, 54.0, w_hi)
            x_ko = cx - w_ko / 2.0
            y_ko = cy - h_ko / 2.0
            res_align = "center"
            frel = round(h_ko / 100.0, 3)

        elif role == "main_title_2line":
            # v2 Stacked Hero 2-Line: ~19.0-21.0% per line (~42-45% total), min width 40%
            lines = _split_balanced_two_lines(ko)
            if "\n" not in ko and len(lines) >= 2:
                t["ko"] = "\n".join(lines)
            n_lines = len(lines)
            em_max_disp = max(_ko_display_em_width(ln, tracking=0.06, stroke_margin=0.35) for ln in lines)
            h_line_raw = sh / (n_lines * 1.06)
            h_line = _clamp(h_line_raw * 1.04, 19.0, 21.0)
            w_nat = em_max_disp * h_line * aspect * 1.18
            if left_aligned_stack and orig_align == "left" and sx >= 30.0:
                w_max = min(94.0 - sx, max(sw * 1.15, 56.0))
            else:
                w_max = min(84.0, max(sw * 1.15, 68.0))
            if w_nat > w_max:
                em_max_tight = max(_ko_display_em_width(ln, tracking=0.02, stroke_margin=0.20) for ln in lines)
                w_tight = em_max_tight * h_line * aspect * 1.00
                if w_tight <= w_max:
                    w_ko = w_max
                else:
                    h_line = max(17.5, h_line * (w_max / w_tight))
                    w_ko = w_max
            else:
                w_ko = max(40.0, w_nat)
            h_ko = h_line * (n_lines + 0.14 * (n_lines - 1))
            if left_aligned_stack and orig_align == "left" and sx >= 30.0:
                x_ko = sx
                res_align = "left"
            else:
                x_ko = cx - w_ko / 2.0
                res_align = "center"
            y_ko = cy - h_ko / 2.0
            frel = round(h_line / 100.0, 3)

        else:  # main_title_1line
            # v2 Stacked Hero 1-Line: 20.5-23.0% height (matching JP seal_room_ko 20-23.5%),
            # display logo width factor 1.20x + 0.06em tracking + stroke margin -> 54-78% width
            h_ko = _clamp(sh * (0.98 if _is_all_caps_en(en) else 0.94), 20.5, 23.0)
            em_disp = _ko_display_em_width(ko, tracking=0.06, stroke_margin=0.35)
            w_nat = em_disp * h_ko * aspect * 1.20
            if left_aligned_stack and orig_align == "left" and sx >= 30.0:
                w_max = min(94.0 - sx, max(sw * 1.08, 56.0))
            else:
                w_max = min(84.0, max(sw * 1.06, 78.0))
            if w_nat > w_max:
                em_tight = _ko_display_em_width(ko, tracking=0.02, stroke_margin=0.20)
                w_tight = em_tight * h_ko * aspect * 1.00
                if w_tight <= w_max:
                    w_ko = w_max
                else:
                    h_ko = max(19.0, h_ko * (w_max / w_tight))
                    w_ko = w_max
            else:
                w_ko = w_nat
            if left_aligned_stack and orig_align == "left" and sx >= 30.0:
                x_ko = sx
                res_align = "left"
            else:
                x_ko = cx - w_ko / 2.0
                res_align = "center"
            y_ko = cy - h_ko / 2.0
            frel = round(h_ko / 100.0, 3)

        x_ko = _clamp(x_ko, 3.0, 97.0 - w_ko)
        y_ko = _clamp(y_ko, 4.0, 94.0 - h_ko)
        t["bbox"] = {
            "x": round(x_ko, 2),
            "y": round(y_ko, 2),
            "w": round(w_ko, 2),
            "h": round(h_ko, 2),
        }
        t["align"] = res_align
        t["font_size_rel"] = frel

    # Step 3: Vertical breathing room enforcement between top_band, main_title, and bot_band
    top_idxs = [i for i, r in enumerate(roles) if r in ("event_pill", "category_ribbon")]
    mid_idxs = [i for i, r in enumerate(roles) if r in ("solo_title", "main_title_1line", "main_title_2line")]
    bot_idxs = [
        i for i, r in enumerate(roles)
        if r == "subtitle_or_cta" and texts[i]["bbox"]["y"] >= 62.0
    ]

    if len(mid_idxs) == 1:
        mi = mid_idxs[0]
        mt = texts[mi]
        mb = mt["bbox"]
        mrole = roles[mi]
        top_lim = max((texts[i]["bbox"]["y"] + texts[i]["bbox"]["h"] for i in top_idxs), default=8.0)
        bot_lim = min((texts[i]["bbox"]["y"] for i in bot_idxs), default=92.0)
        # Only adjust if there isn't a mid-banner secondary subtitle sitting directly below main_title
        mid_subs = [
            i for i, r in enumerate(roles)
            if r == "subtitle_or_cta" and texts[i]["bbox"]["y"] < 62.0 and texts[i]["bbox"]["y"] > mb["y"]
        ]
        if mid_subs:
            bot_lim = min(bot_lim, min(texts[i]["bbox"]["y"] for i in mid_subs))

        if mrole == "main_title_2line":
            min_gap_top = 4.0 if top_idxs else 4.0
            min_gap_bot = 4.0 if (bot_idxs or mid_subs) else 4.0
        else:
            min_gap_top = 6.0 if top_idxs else 5.0
            min_gap_bot = 6.0 if (bot_idxs or mid_subs) else 5.0
        avail = bot_lim - top_lim
        if avail > 16.0:
            max_h = max(16.0, avail - (min_gap_top + min_gap_bot))
            if mb["h"] > max_h and max_h >= 16.0:
                scale = max_h / mb["h"]
                new_h = mb["h"] * scale
                new_w = max(40.0, mb["w"] * scale) if mrole == "main_title_2line" else mb["w"] * scale
                cx_m = mb["x"] + mb["w"] / 2.0
                mb["h"] = round(new_h, 2)
                mb["w"] = round(new_w, 2)
                if mt.get("align") != "left":
                    mb["x"] = round(_clamp(cx_m - new_w / 2.0, 3.0, 97.0 - new_w), 2)
                mt["font_size_rel"] = round(float(mt.get("font_size_rel", new_h / 100.0)) * scale, 3)

            gap_above = mb["y"] - top_lim
            gap_below = bot_lim - (mb["y"] + mb["h"])
            if gap_above < min_gap_top or gap_below < min_gap_bot:
                ideal_y = top_lim + (avail - mb["h"]) / 2.0
                pad_v = 3.5 if mrole == "main_title_2line" else 4.0
                mb["y"] = round(_clamp(ideal_y, top_lim + pad_v, max(top_lim + pad_v, bot_lim - mb["h"] - pad_v)), 2)

    # Step 4: Annotate style.06_typography with v2 display-art preservation guardrail (idempotent)
    style = out.get("style")
    if isinstance(style, dict):
        typo = str(style.get("06_typography") or "").strip()
        if _EN2KO_TYPO_CLAUSE_V1_MARKER in typo:
            typo = typo.split(f"; {_EN2KO_TYPO_CLAUSE_V1_MARKER}", 1)[0].split(_EN2KO_TYPO_CLAUSE_V1_MARKER, 1)[0].strip(" ;")
        if "preserve 100% of the original english game-logo display typography" not in typo.lower():
            style["06_typography"] = f"{typo}; {EN2KO_TYPO_CLAUSE}" if typo else EN2KO_TYPO_CLAUSE

    lm["layout_mode"] = "en2ko"
    return out


def build_single_prompt(
    style: dict,
    layout_map: dict,
    remove_bboxes: list[dict] | None = None,
    ow: int = 640,
    oh: int = 240,
    src_lang: str = "ja",
    extra_rule: str = "",
    mode: str | None = None,
) -> str:
    eff_mode = resolve_translate_mode(mode, src_lang)

    if eff_mode == "en2ko":
        lock_lines = []
        for t in layout_map.get("texts", []):
            ko_cb = _to_canvas_pct_bbox(t["bbox"], ow=ow, oh=oh)
            src_bb = t.get("src_bbox") or t["bbox"]
            src_cb = _to_canvas_pct_bbox(src_bb, ow=ow, oh=oh)
            src_val = _src_text(t, "en")
            role_tag = f' [role={t["role"]}]' if t.get("role") else ""
            align_tag = f', align {t.get("align", "center")}' if t.get("align") else ""
            ko_val = str(t["ko"])
            if "\n" in ko_val:
                ko_disp = " / ".join(ln.strip() for ln in ko_val.splitlines() if ln.strip()) + " (2 lines)"
            else:
                ko_disp = ko_val
            src_disp = " ".join(src_val.splitlines()).strip()
            if src_cb != ko_cb:
                lock_lines.append(
                    f'- "{t["id"]}"{role_tag}: erase ALL original English across src_bbox '
                    f'x={src_cb["x"]}% y={src_cb["y"]}% w={src_cb["w"]}% h={src_cb["h"]}% '
                    f'and cleanly inpaint any exposed edges; render "{ko_disp}" strictly inside ko_bbox '
                    f'x={ko_cb["x"]}% y={ko_cb["y"]}% w={ko_cb["w"]}% h={ko_cb["h"]}% '
                    f'(color {t.get("color", "#FFFFFF")}, stroke {t.get("stroke", "none")}{align_tag}) '
                    f'replacing "{src_disp}"'
                )
            else:
                lock_lines.append(
                    f'- "{t["id"]}"{role_tag} at bbox x={ko_cb["x"]}% y={ko_cb["y"]}% w={ko_cb["w"]}% h={ko_cb["h"]}% '
                    f'(color {t.get("color", "#FFFFFF")}, stroke {t.get("stroke", "none")}{align_tag}): '
                    f'replace "{src_disp}" with "{ko_disp}"'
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
                "Replace ONLY the English text listed below inside the banner with the Korean text below, "
                "and erase ONLY the small text listed in Additional cleanup.\n"
            )
            final_rule = "- Do not add, move, or remove any other text not listed above. Do not translate anything not listed above."
        else:
            intro_line = "Replace ONLY the English text listed below inside the banner with the Korean text below.\n"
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
        extra_line = f"\n- {extra_rule.strip()}" if extra_rule and extra_rule.strip() else ""
        return (
            "Edit this 16:9 image containing a single centered game banner on a solid #22262E slate background. "
            + intro_line
            + "Keep everything else pixel-identical: do not move, resize, recolor, or redraw any element, character, badge, ribbon, logo, or the solid #22262E outer padding.\n\n"
            f"Style lock: {style_json}\n"
            "Layout lock (EN->KO optical CJK layout):\n"
            + "\n".join(lock_lines)
            + cleanup_section
            + "\n\nRules (en2ko):\n"
            "- HERO TITLE DISPLAY ART LOCK (`solo_title`, `main_title_1line`, `main_title_2line`): Preserve 100% of the original English game-logo luxury display styling—keep ALL original 3D bevels, metallic/fire/crystal gradients, heavy fantasy serif/brush/display strokes, inner highlights, outer glows, and 3D lighting from style.json 06_typography. NEVER flatten Hero Titles into plain UI gothic or shrink them below their full centerpiece cap-height inside `ko_bbox`.\n"
            "- HIERARCHY LOCK (`category_ribbon`, `subtitle_or_cta`): Keep category ribbons and CTA/secondary subtitles strictly compact (<40% of Hero Title height, matching their compact `ko_bbox` height) so the Hero Title dominates with a ~2.5:1 visual hierarchy and clean vertical breathing room.\n"
            "- Fit each Korean string cleanly inside its `ko_bbox` with natural Hangul proportions (never distort or stretch characters). Wherever `src_bbox` extends left, right, above, or below `ko_bbox`, completely erase all remaining English letters and seamlessly inpaint the underlying banner background artwork.\n"
            "- Preserve alignment (left-aligned category labels stay snugly beside the red [이벤트] pill) and completely erase all original targeted English characters (including any listed corner badges/tickets) before rendering Korean so zero English strokes bleed through (keep preserved franchise logos untouched).\n"
            + final_rule
            + extra_line
        )

    # jp2ko mode — byte-for-byte identical to the proven JP->KO pipeline
    lock_lines = []
    for t in layout_map.get("texts", []):
        cb = _to_canvas_pct_bbox(t["bbox"], ow=ow, oh=oh)
        src_val = _src_text(t, src_lang)
        lock_lines.append(
            f'- "{t["id"]}" at bbox x={cb["x"]}% y={cb["y"]}% w={cb["w"]}% h={cb["h"]}% '
            f'(color {t.get("color", "#FFFFFF")}, stroke {t.get("stroke", "none")}): '
            f'replace "{src_val}" with "{t["ko"]}"'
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
        if src_lang == "en":
            intro_line = (
                "Replace ONLY the English text listed below inside the banner with the Korean text below, "
                "and erase ONLY the small text listed in Additional cleanup.\n"
            )
        else:
            intro_line = (
                "Replace ONLY the Japanese text inside the banner with the Korean text below, "
                "and erase ONLY the small text listed in Additional cleanup.\n"
            )
        final_rule = "- Do not add, move, or remove any other text not listed above. Do not translate anything not listed above."
    else:
        if src_lang == "en":
            intro_line = "Replace ONLY the English text listed below inside the banner with the Korean text below.\n"
        else:
            intro_line = "Replace ONLY the Japanese text inside the banner with the Korean text below.\n"
        final_rule = "- Do not add, remove, or move any text. Do not translate anything not listed above."

    erase_rule = (
        "- Completely erase all original targeted English characters before rendering Korean so zero English strokes bleed through (keep preserved franchise logos untouched).\n"
        if src_lang == "en"
        else "- Completely erase all original Japanese characters before rendering Korean so zero katakana/kanji strokes bleed through.\n"
    )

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
    extra_line = f"\n- {extra_rule.strip()}" if extra_rule and extra_rule.strip() else ""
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
        + erase_rule
        + final_rule
        + extra_line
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
    if "project-not-found" in low or "/404" in low:
        return None  # Flow migrated-host occasionally glitches 404 on a valid project; allow transient retry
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
    src_lang: str = "ja",
    project_id: str | None = None,
    mode: str | None = None,
) -> dict:
    import numpy as np
    import time

    t0 = time.monotonic()
    stem = Path(banner_name).stem
    work_dir.mkdir(parents=True, exist_ok=True)
    orig_rgba = Image.open(_resolve_src_path(info["src_path"])).convert("RGBA")
    ow, oh = orig_rgba.size
    paste_h = int(round(PASTE_W * oh / ow))
    paste_y = (CANVAS_H - paste_h) // 2

    canvas = Image.new("RGBA", (CANVAS_W, CANVAS_H), (*btb.BG_RGB, 255))
    up_im = orig_rgba.resize((PASTE_W, paste_h), Image.Resampling.LANCZOS)
    canvas.alpha_composite(up_im, (PASTE_X, paste_y))
    src_16x9 = work_dir / f"{stem}_16x9_{src_lang}.png"
    canvas.convert("RGB").save(src_16x9)

    prompt = build_single_prompt(
        spec["style"],
        spec["layout_map"],
        remove_bboxes=remove_bboxes,
        ow=ow,
        oh=oh,
        src_lang=src_lang,
        extra_rule=extra_rule,
        mode=mode,
    )

    prof_safe = re.sub(r"[^A-Za-z0-9_.-]+", "_", profile or "default")
    r_dir = f"/tmp/banner_single/{prof_safe}"
    r_in = f"{r_dir}/{stem}_16x9_{src_lang}.png"
    r_out = f"{r_dir}/{stem}_16x9_out.png"
    local_ai: Path | None = None
    profile_args = f", '--profile', {profile!r}" if profile else ""
    project_args = f", '--project', {project_id!r}" if project_id else ""

    for attempt in range(3):
        try:
            subprocess.run(["ssh", "macmini", f"mkdir -p {r_dir}"], check=True)
            subprocess.run(["scp", str(src_16x9), f"macmini:{r_in}"], check=True)
            py_remote = (
                "import subprocess, sys\n"
                f"cmd = ['gflow', 'image', 'generate', {prompt!r}, '--ref', {r_in!r}, "
                "'--model', 'nano2.1', '--aspect', '16:9', '--out-file', "
                f"{r_out!r}{profile_args}{project_args}, '--json']\n"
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
    src_rgb = Image.open(src_16x9).convert("RGB")
    crop_box = btb._find_best_crop_shift(src_rgb, ai_im, crop_box, max_shift=16)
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
    res_meta = {"band_mads": mads, "untranslated_band": untranslated, "elapsed_sec": round(time.monotonic() - t0, 1)}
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
    chunk: list[tuple[str, dict, Path]],
    model: str = "gemini-flash",
    check_corner_clean: bool = False,
    src_lang: str = "ja",
) -> dict[str, dict]:
    import io, base64

    sheet = Image.new("RGBA", (680, 28 + 266 * len(chunk)), (32, 34, 42, 255))
    sd = ImageDraw.Draw(sheet)
    expected_lines = []
    for i, (name, spec, ko_p) in enumerate(chunk):
        y0 = 24 + i * 266
        ko_im = Image.open(ko_p).convert("RGBA")
        if ko_im.size != (640, 240):
            ko_im = ko_im.resize((640, 240), Image.Resampling.LANCZOS)
        sd.text((20, y0 - 16), f"{i + 1}. {name}", fill=(255, 240, 160, 255))
        sheet.alpha_composite(ko_im, (20, y0))
        texts = spec["layout_map"].get("texts", [])
        ko_txt = " | ".join(t["ko"] for t in texts)
        if src_lang == "en":
            en_txt = " | ".join(_src_text(t, "en") for t in texts)
            kl = spec["layout_map"].get("keep_logos") or []
            logos = ", ".join(
                str(x.get("logo_text") or x.get("text") or x.get("name") or x) if isinstance(x, dict) else str(x)
                for x in kl
            ) or "none"
            expected_lines.append(
                f"{i + 1}. {name} | replaced_en=[{en_txt}] -> expected_ko=[{ko_txt}] | keep_logos=[{logos}]"
            )
        else:
            expected_lines.append(f"{i + 1}. {name} | expected_ko=[{ko_txt}]")

    buf = io.BytesIO()
    sheet.convert("RGB").save(buf, format="PNG")
    b64 = base64.b64encode(buf.getvalue()).decode("ascii")
    extra_fail = (
        "\n   - Small corner credit text (e.g., white text at any corner) still remains unremoved."
        if check_corner_clean
        else ""
    )
    if src_lang == "en":
        prompt = f"""Inspect these {len(chunk)} EN->KO translated game banners stacked top-to-bottom.
Expected replacements:
{chr(10).join(expected_lines)}

For EVERY banner 1..{len(chunk)}:
1. First transcribe the Korean text (and any remaining non-logo English words) you ACTUALLY SEE into `observed_ko`.
2. Mark `verdict: "fail"` ONLY if:
   - Any targeted English phrase from `replaced_en` remains untranslated or bleeds through (preserved `keep_logos` like FINAL FANTASY, FFBE, NieR:Automata, Xenogears, TOMB RAIDER, DEUS EX, JUST CAUSE 3, EX, NV, © SQUARE ENIX are ALLOWED).
   - Korean text has broken/garbled jamo, severe clipping, or missing lines vs expected_ko.
   - Text shifted badly out of its banner/badge/ribbon or characters/icons are badly corrupted.{extra_fail}
Minor spacing or slight wording nuances are PASS.

Return JSON: {{"results": [{{"name": "<file>", "observed_ko": "...", "verdict": "pass|fail", "reason": "short reason if fail else ok"}}]}}"""
    else:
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
    raw_rows = res.get("results")
    if not isinstance(raw_rows, list):
        raw_rows = [res] if isinstance(res, dict) and "verdict" in res else []
    out: dict[str, dict] = {}
    chunk_names = [n for n, _, _ in chunk]
    stem_to_name = {Path(n).stem.lower(): n for n in chunk_names}
    for idx, r in enumerate(raw_rows):
        if not isinstance(r, dict):
            continue
        rname = re.sub(r"^\s*\d+\.\s*", "", str(r.get("name", "")).strip())
        if rname in chunk_names:
            out[rname] = r
        elif Path(rname).stem.lower() in stem_to_name:
            out[stem_to_name[Path(rname).stem.lower()]] = r
        elif len(raw_rows) == len(chunk_names):
            out[chunk_names[idx]] = r
    return out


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


def _prepare_spec_for_gen(
    spec: dict, src_lang: str = "ja", mode: str | None = None
) -> tuple[dict, list[dict]]:
    eff_mode = resolve_translate_mode(mode, src_lang)
    if eff_mode == "jp2ko":
        return _prepare_native_spec_and_cleanup(spec)
    clean_spec = dict(spec)
    lm = dict(spec.get("layout_map", {}))
    keep_texts = []
    for t in lm.get("texts", []):
        en_s = _src_text(t, "en")
        ko_s = str(t.get("ko", "")).strip()
        if not ko_s or (en_s and en_s.lower() == ko_s.lower()):
            continue
        keep_texts.append(t)
    lm["texts"] = keep_texts
    clean_spec["layout_map"] = lm
    clean_spec = reorganize_en2ko_layout(clean_spec)
    return clean_spec, []


def cmd_reorganize_en2ko_specs(specs_path: Path, out_path: Path | None = None) -> Path:
    src_p = specs_path if specs_path.is_absolute() else (ROOT / specs_path)
    dst_p = (out_path if out_path.is_absolute() else (ROOT / out_path)) if out_path else src_p
    specs = json.loads(src_p.read_text(encoding="utf-8"))
    reorg = {k: reorganize_en2ko_layout(v) for k, v in specs.items()}
    bap._atomic_write_json(dst_p, reorg)
    print(f"[REORGANIZE en2ko] Processed {len(reorg)} specs -> {dst_p}", flush=True)
    return dst_p


def cmd_manifest_pipeline(
    manifest_path: Path,
    stage: str,
    src_lang: str | None = None,
    out_dir_override: Path | None = None,
    work_dir_override: Path | None = None,
    specs_override: Path | None = None,
    batch_size: int = 4,
    model: str = "gemini-flash",
    force: bool = False,
    profiles: list[str] | None = None,
    cooldown_sec: float = 3600.0,
    jitter: tuple[float, float] | None = None,
    only: list[str] | None = None,
    limit: int | None = None,
    max_repairs: int = 2,
    workers: int = 4,
    project_id: str | None = None,
    extra_rule: str = "",
    mode: str = "auto",
) -> dict:
    import concurrent.futures
    import random
    import threading
    import time

    mpath = manifest_path if manifest_path.is_absolute() else (ROOT / manifest_path)
    mdoc = json.loads(mpath.read_text(encoding="utf-8"))
    group = str(mdoc.get("group", mpath.stem))
    lang = src_lang or str(mdoc.get("src_lang", "ja"))
    requested_mode = mode if mode in ("jp2ko", "en2ko") else str(mdoc.get("mode", "auto"))
    eff_mode = resolve_translate_mode(requested_mode, lang)
    manifest_extra_rule = str(mdoc.get("extra_rule", "")).strip()
    base_extra_rule = extra_rule.strip() if extra_rule and extra_rule.strip() else manifest_extra_rule
    items: dict[str, dict] = mdoc["items"]
    files: list[str] = list(mdoc.get("files") or sorted(items.keys()))
    if only:
        only_set = set(only)
        missing = [f for f in only if f not in items]
        if missing:
            raise KeyError(f"Requested --only files not in manifest {mpath.name}: {missing}")
        files = [f for f in files if f in only_set]
    if limit is not None:
        files = files[:limit]

    out_dir = out_dir_override or _resolve_src_path(mdoc["out_dir"])
    work_dir = work_dir_override or _resolve_src_path(mdoc["work_dir"])
    specs_path = specs_override or _resolve_src_path(mdoc["specs_path"])
    state_path = work_dir / "run_state.json"

    out_dir.mkdir(parents=True, exist_ok=True)
    work_dir.mkdir(parents=True, exist_ok=True)
    specs_path.parent.mkdir(parents=True, exist_ok=True)

    state: dict = json.loads(state_path.read_text(encoding="utf-8")) if state_path.is_file() else {
        "group": group,
        "src_lang": lang,
        "generated": {},
        "qa": {},
    }

    if stage in ("analyze", "all"):
        specs: dict[str, dict] = json.loads(specs_path.read_text(encoding="utf-8")) if specs_path.is_file() else {}
        pending = [
            n
            for n in files
            if force or n not in specs or "style" not in specs[n] or "layout_map" not in specs[n]
        ]
        eff_workers = max(1, min(workers, (len(pending) + batch_size - 1) // batch_size if pending else 1))
        print(
            f"[{group} ANALYZE src={lang}] total={len(files)}, cached={len(files) - len(pending)}, pending={len(pending)} (batch_size={batch_size}, workers={eff_workers}, model={model})",
            flush=True,
        )
        chunks = [pending[i : i + batch_size] for i in range(0, len(pending), batch_size)]
        spec_lock = threading.Lock()
        done_pending = 0

        def _process_chunk(chunk: list[str]) -> dict[str, dict]:
            batch_infos = [items[n] for n in chunk]
            try:
                res = analyze_banners_batch(batch_infos, model=model, src_lang=lang)
            except Exception as exc:
                print(f"[{group} ANALYZE fallback 2x] {chunk}: {type(exc).__name__}: {str(exc)[:160]}", flush=True)
                res = {}
                for sub_i in range(0, len(batch_infos), 2):
                    try:
                        res.update(analyze_banners_batch(batch_infos[sub_i : sub_i + 2], model=model, src_lang=lang))
                    except Exception as exc2:
                        print(f"[{group} ANALYZE fallback 1x] {type(exc2).__name__}: {str(exc2)[:160]}", flush=True)
            for n in chunk:
                if n not in res or "style" not in res[n] or "layout_map" not in res[n]:
                    res.update(analyze_banners_batch([items[n]], model=model, src_lang=lang))
            return {n: res[n] for n in chunk}

        with concurrent.futures.ThreadPoolExecutor(max_workers=eff_workers) as ex:
            futs = [ex.submit(_process_chunk, ch) for ch in chunks]
            for fut in concurrent.futures.as_completed(futs):
                chunk_res = fut.result()
                with spec_lock:
                    specs.update(chunk_res)
                    done_pending += len(chunk_res)
                    bap._atomic_write_json(specs_path, specs)
                    print(
                        f"[{group} ANALYZE] {done_pending}/{len(pending)} done (total cached={len(specs)}/{len(items)})",
                        flush=True,
                    )

    pool = ProfilePool(profiles or [], cooldown_sec=cooldown_sec, max_consecutive_errors=2)

    def _gen_with_pool(name: str, per_call_extra_rule: str = "") -> dict:
        specs_local = json.loads(specs_path.read_text(encoding="utf-8"))
        clean_spec, remove_bboxes = _prepare_spec_for_gen(specs_local[name], src_lang=lang, mode=eff_mode)
        tried_profiles: set[str] = set()
        out_p = out_dir / name
        eff_extra = per_call_extra_rule or base_extra_rule
        while True:
            active_profile = pool.current()
            try:
                metrics = _generate_one_single(
                    name,
                    items[name],
                    clean_spec,
                    work_dir / "gen_work",
                    out_p,
                    extra_rule=eff_extra,
                    remove_bboxes=remove_bboxes or None,
                    profile=active_profile,
                    src_lang=lang,
                    project_id=project_id,
                    mode=eff_mode,
                )
                pool.record_success(active_profile)
                return metrics
            except ProfileBlockedError as exc:
                msg = str(exc)
                if profiles:
                    pool.mark_blocked(active_profile, msg[:220], permanent=exc.permanent)
                    if active_profile:
                        tried_profiles.add(active_profile)
                    nxt = pool.pick_next(exclude=tried_profiles)
                    if nxt is not None:
                        continue
                raise
            except Exception as exc:
                msg = str(exc)
                if "FATAL gflow error" in msg or any(tok in msg.lower() for tok in ("auth", "credit", "insufficient", "login")):
                    raise
                if profiles and pool.record_transient_error(active_profile, msg[:180]):
                    if active_profile:
                        tried_profiles.add(active_profile)
                    nxt = pool.pick_next(exclude=tried_profiles)
                    if nxt is not None:
                        continue
                raise

    if stage in ("generate", "all"):
        if profiles:
            j_txt = f", jitter={jitter[0]:.1f}-{jitter[1]:.1f}s" if jitter else ""
            print(
                f"[{group} GEN src={lang} mode={eff_mode}] targets={len(files)}, profiles={profiles} (start={pool.current()}{j_txt})",
                flush=True,
            )
        consecutive_errors = 0
        for idx, name in enumerate(files, 1):
            out_p = out_dir / name
            if not force and state["generated"].get(name, {}).get("status") == "done" and out_p.is_file():
                continue
            try:
                metrics = _gen_with_pool(name)
                consecutive_errors = 0
                state["generated"][name] = {
                    "status": "done",
                    "attempts": state["generated"].get(name, {}).get("attempts", 0) + 1,
                    **metrics,
                }
                bap._atomic_write_json(state_path, state)
                print(
                    f"[{group} GEN] {idx}/{len(files)} (profile={metrics.get('profile', 'default')}, {metrics['elapsed_sec']}s) "
                    f"{name}: mad={metrics['band_mads']} untrans={metrics['untranslated_band']}",
                    flush=True,
                )
                if jitter and idx < len(files):
                    time.sleep(random.uniform(jitter[0], jitter[1]))
            except Exception as exc:
                msg = str(exc)
                state["generated"][name] = {
                    "status": "error",
                    "attempts": state["generated"].get(name, {}).get("attempts", 0) + 1,
                    "error": msg[:260],
                }
                bap._atomic_write_json(state_path, state)
                print(f"[{group} GEN ERROR] {idx}/{len(files)} {name}: {msg[:200]}", flush=True)
                if isinstance(exc, ProfileBlockedError) or "FATAL gflow error" in msg:
                    raise
                consecutive_errors += 1
                if consecutive_errors >= 3:
                    raise RuntimeError(f"3 consecutive generation errors at {name}: {msg[:200]}") from exc

    report: dict = {"group": group, "src_lang": lang, "targets": len(files)}
    if stage in ("qa", "all"):
        specs = json.loads(specs_path.read_text(encoding="utf-8"))

        def _run_qa_subset(target_names: list[str]) -> list[tuple[str, str]]:
            fails_local: list[tuple[str, str]] = []
            for i in range(0, len(target_names), 6):
                sub = target_names[i : i + 6]
                chunk = [(n, specs[n], out_dir / n) for n in sub if (out_dir / n).is_file()]
                qa_map = _qa_ko_sheet_group(chunk, model=model, src_lang=lang) if chunk else {}
                for n in sub:
                    g = state["generated"].get(n, {})
                    out_p = out_dir / n
                    reasons = []
                    observed = ""
                    if not out_p.is_file() or g.get("status") == "error":
                        reasons.append(f"missing_or_error: {g.get('error', 'no_file')[:120]}")
                    else:
                        vlm = qa_map.get(n, {"verdict": "fail", "reason": "missing_qa_row"})
                        observed = str(vlm.get("observed_ko", ""))
                        if g.get("untranslated_band"):
                            reasons.append("deterministic_untranslated_band")
                        if vlm.get("verdict") != "pass":
                            reasons.append(vlm.get("reason", "vlm_fail"))
                    verdict = "fail" if reasons else "pass"
                    state["qa"][n] = {
                        "verdict": verdict,
                        "observed_ko": observed,
                        "reason": "; ".join(reasons) if reasons else "ok",
                    }
                    if verdict == "fail":
                        fails_local.append((n, state["qa"][n]["reason"]))
                bap._atomic_write_json(state_path, state)
                print(
                    f"[{group} QA] checked {min(i + 6, len(target_names))}/{len(target_names)}, fails={len(fails_local)}",
                    flush=True,
                )
            return fails_local

        fails = _run_qa_subset(files)
        repaired_ok = 0
        for r_round in range(1, max_repairs + 1):
            if not fails:
                break
            print(f"[{group} REPAIR round {r_round}/{max_repairs}] {len(fails)} banners...", flush=True)
            round_targets = []
            for n, reason in fails:
                extra = f"CRITICAL: bbox coordinates are exact, do not shift by even 1%. Previous issue: {reason}"
                if base_extra_rule:
                    extra = f"{base_extra_rule} {extra}"
                metrics = _gen_with_pool(n, per_call_extra_rule=extra)
                state["generated"][n] = {
                    "status": "done",
                    "attempts": state["generated"].get(n, {}).get("attempts", 0) + 1,
                    **metrics,
                }
                round_targets.append(n)
            bap._atomic_write_json(state_path, state)
            prev_fail_set = {n for n, _ in fails}
            fails = _run_qa_subset(round_targets)
            repaired_ok += len(prev_fail_set - {n for n, _ in fails})

        rem_fails = {n: state["qa"][n]["reason"] for n in files if state["qa"].get(n, {}).get("verdict") != "pass"}
        report = {
            "group": group,
            "src_lang": lang,
            "checked": len(files),
            "passed": len(files) - len(rem_fails),
            "repaired_ok": repaired_ok,
            "remaining_fails": rem_fails,
        }
        bap._atomic_write_json(work_dir / f"{group}_qa_report.json", report)
        print(
            f"[{group} REPORT] {report['passed']}/{report['checked']} passed, repaired_ok={repaired_ok}, {len(rem_fails)} remaining fails",
            flush=True,
        )
    return report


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
    group.add_argument("--manifest", type=Path, default=None, help="Generic manifest JSON for 1-by-1 banner pipeline")
    group.add_argument("--reorganize-en2ko", type=Path, default=None, help="Standalone EN->KO layout reorganization for a specs JSON")
    ap.add_argument("--stage", choices=["analyze", "generate", "qa", "all"], default="all")
    ap.add_argument("--src-lang", choices=["ja", "en"], default=None, help="Source language (default: ja or manifest.src_lang)")
    ap.add_argument("--mode", choices=["auto", "jp2ko", "en2ko"], default="auto", help="Translation layout/prompt mode (auto -> jp2ko for ja, en2ko for en)")
    ap.add_argument("--batch-size", type=int, default=4)
    ap.add_argument("--model", default="gemini-flash")
    ap.add_argument("--force", action="store_true")
    ap.add_argument("--profiles", default=None, help="Comma-separated gflow profile fallback order (e.g. gilsek.alt6,gilsek4358)")
    ap.add_argument("--profile-cooldown", type=float, default=3600.0, help="Cooldown seconds before retrying a rate-limited profile")
    ap.add_argument("--jitter", default=None, help="Random sleep seconds between banners, e.g. '4-9' or '5'")
    ap.add_argument("--out-dir", type=Path, default=None)
    ap.add_argument("--work-dir", type=Path, default=None)
    ap.add_argument("--specs", type=Path, default=None)
    ap.add_argument("--out-specs", type=Path, default=None, help="Optional output path for --reorganize-en2ko (defaults to in-place)")
    ap.add_argument("--only", default=None, help="Comma-separated subset of filenames from --manifest")
    ap.add_argument("--limit", type=int, default=None, help="Max banners to process from --manifest")
    ap.add_argument("--max-repairs", type=int, default=2, help="Max VLM QA repair rounds (default: 2)")
    ap.add_argument("--workers", type=int, default=4, help="Parallel Stage-1 analysis workers (default: 4)")
    ap.add_argument("--project", default=None, help="Existing gflow project ID to reuse")
    ap.add_argument("--extra-rule", default="", help="Optional concise 1-line extra rule appended to build_single_prompt()")
    args = ap.parse_args()
    profile_list = [p.strip() for p in args.profiles.split(",") if p.strip()] if args.profiles else None
    jitter_range: tuple[float, float] | None = None
    if args.jitter:
        parts = [float(x) for x in args.jitter.split("-", 1)]
        jitter_range = (parts[0], parts[1]) if len(parts) == 2 else (0.0, parts[0])
    only_list = [x.strip() for x in args.only.split(",") if x.strip()] if args.only else None

    if args.reorganize_en2ko is not None:
        cmd_reorganize_en2ko_specs(args.reorganize_en2ko, args.out_specs)
    elif args.manifest is not None:
        out_ov = (args.out_dir if args.out_dir.is_absolute() else (ROOT / args.out_dir)) if args.out_dir else None
        work_ov = (args.work_dir if args.work_dir.is_absolute() else (ROOT / args.work_dir)) if args.work_dir else None
        specs_ov = (args.specs if args.specs.is_absolute() else (ROOT / args.specs)) if args.specs else None
        cmd_manifest_pipeline(
            manifest_path=args.manifest,
            stage=args.stage,
            src_lang=args.src_lang,
            out_dir_override=out_ov,
            work_dir_override=work_ov,
            specs_override=specs_ov,
            batch_size=args.batch_size,
            model=args.model,
            force=args.force,
            profiles=profile_list,
            cooldown_sec=args.profile_cooldown,
            jitter=jitter_range,
            only=only_list,
            limit=args.limit,
            max_repairs=args.max_repairs,
            workers=args.workers,
            project_id=args.project,
            extra_rule=args.extra_rule,
            mode=args.mode,
        )
    elif args.banner:
        od = args.out_dir or (ROOT / "build/out/banners_ko/single_pilot")
        run_single(args.banner, od if od.is_absolute() else (ROOT / od))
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
