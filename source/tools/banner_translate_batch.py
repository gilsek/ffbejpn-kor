#!/usr/bin/env python3
"""2x3 2K grid preparation, slicing, and visual QA for 640x240 dungeon/event banners."""

from __future__ import annotations

import argparse
import json
import os
import subprocess
import sys
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw, ImageFont

for _stream in (sys.stdout, sys.stderr):
    if _stream is not None and hasattr(_stream, "reconfigure"):
        try:
            _stream.reconfigure(encoding="utf-8", errors="replace")
        except Exception:
            pass

ROOT = Path(__file__).resolve().parent.parent
INV_PATH = ROOT / "translations/banners-ko/dungeon_inventory.json"
BATCHES_PATH = ROOT / "translations/banners-ko/tier1_batches.json"
PILOT_DIR = ROOT / "build/out/banners_ko/pilot6"
TIER1_DIR = ROOT / "build/out/banners_ko/tier1"
TIER1_SLICED_DIR = TIER1_DIR / "sliced"

GRID_W, GRID_H = 2048, 1152
COLS, ROWS = 2, 3
CELL_W, CELL_H = GRID_W // COLS, GRID_H // ROWS  # 1024 x 384
MAX_PASTE_W, MAX_PASTE_H = 960, 360
BG_RGB = (34, 38, 46)
GRID_RGB = (72, 80, 96)

PILOT_ITEMS: list[dict] = [
    {"name": "spd_bn_list_00001.png", "bands": [{"ko": "창조의 방", "y0": 0.22, "y1": 0.56, "fill": 0.85}, {"ko": "크래프트용 소재 획득!", "y0": 0.68, "y1": 0.85, "fill": 0.78}]},
    {"name": "spd_bn_list_00002.png", "bands": [{"ko": "각성의 방", "y0": 0.22, "y1": 0.56, "fill": 0.85}, {"ko": "유닛 각성용 소재 획득!", "y0": 0.68, "y1": 0.85, "fill": 0.78}]},
    {"name": "spd_bn_list_00003.png", "bands": [{"ko": "경험의 방", "y0": 0.22, "y1": 0.56, "fill": 0.85}, {"ko": "유닛 경험치를 올려보자!", "y0": 0.68, "y1": 0.85, "fill": 0.78}]},
    {"name": "spd_bn_list_00004.png", "bands": [{"ko": "부의 방", "y0": 0.22, "y1": 0.56, "fill": 0.85}, {"ko": "대량의 길 획득!", "y0": 0.68, "y1": 0.85, "fill": 0.78}]},
    {"name": "spd_bn_list_00005.png", "bands": [{"ko": "마석의 방", "y0": 0.22, "y1": 0.56, "fill": 0.85}, {"ko": "환수 강화용 소재 획득!", "y0": 0.68, "y1": 0.85, "fill": 0.78}]},
    {"name": "spd_20161021_bn_list_ffbe.png", "bands": [{"ko": "전용 장비 퀘스트", "y0": 0.08, "y1": 0.23, "fill": 0.78}, {"ko": "강한 마음의 수련", "y0": 0.34, "y1": 0.62, "fill": 0.85}, {"ko": "지정된 유닛으로 전용 장비 획득!", "y0": 0.72, "y1": 0.88, "fill": 0.78}]},
]


def _pick_font_path() -> str | None:
    local_app = os.environ.get("LOCALAPPDATA", "")
    for p in (
        Path(local_app) / "Microsoft/Windows/Fonts/GmarketSansTTFBold.ttf" if local_app else None,
        Path(r"C:\Windows\Fonts\malgunbd.ttf"),
        Path(r"C:\Windows\Fonts\gulim.ttc"),
    ):
        if p and p.is_file():
            return str(p)
    return None


def _fit_font(draw: ImageDraw.ImageDraw, font_path: str | None, text: str, max_w: int, target_h: int) -> ImageFont.FreeTypeFont | ImageFont.ImageFont:
    if not font_path:
        return ImageFont.load_default()
    size = max(12, target_h)
    while size > 10:
        f = ImageFont.truetype(font_path, size=size)
        tb = draw.textbbox((0, 0), text, font=f)
        if (tb[2] - tb[0]) <= max_w and (tb[3] - tb[1]) <= target_h:
            return f
        size -= 2
    return ImageFont.truetype(font_path, size=10)


def _prepare_grid(items: list[dict], jp_out: Path, guide_out: Path, meta_out: Path) -> None:
    jp_out.parent.mkdir(parents=True, exist_ok=True)
    inv = json.loads(INV_PATH.read_text(encoding="utf-8"))["items"]
    font_path = _pick_font_path()

    jp_canvas = Image.new("RGBA", (GRID_W, GRID_H), (*BG_RGB, 255))
    guide_canvas = Image.new("RGBA", (GRID_W, GRID_H), (*BG_RGB, 255))
    gd = ImageDraw.Draw(guide_canvas)

    cells_meta = []
    for idx, spec in enumerate(items):
        name = spec["name"]
        info = inv[name]
        orig_im = Image.open(ROOT / info["src_path"]).convert("RGBA")
        ow, oh = orig_im.size
        scale = min(MAX_PASTE_W / ow, MAX_PASTE_H / oh)
        pw, ph = max(1, int(round(ow * scale))), max(1, int(round(oh * scale)))
        up_im = orig_im.resize((pw, ph), Image.Resampling.LANCZOS)

        r, c = divmod(idx, COLS)
        cx0, cy0 = c * CELL_W, r * CELL_H
        px = cx0 + (CELL_W - pw) // 2
        py = cy0 + (CELL_H - ph) // 2

        jp_canvas.alpha_composite(up_im, (px, py))

        for b in spec["bands"]:
            ko_text = b["ko"]
            bx0 = px + int(round(pw * 0.06))
            bx1 = px + int(round(pw * 0.94))
            by0 = py + int(round(ph * b["y0"]))
            by1 = py + int(round(ph * b["y1"]))
            bw, bh = bx1 - bx0, by1 - by0
            font = _fit_font(gd, font_path, ko_text, int(bw * 0.90), max(12, int(bh * b["fill"])))
            tb = gd.textbbox((0, 0), ko_text, font=font)
            tw, th = tb[2] - tb[0], tb[3] - tb[1]
            tx = bx0 + (bw - tw) // 2 - tb[0]
            ty = by0 + (bh - th) // 2 - tb[1]
            gd.text((tx, ty), ko_text, font=font, fill=(255, 255, 255, 255), stroke_width=4, stroke_fill=(0, 0, 0, 255))

        cells_meta.append({
            "index": idx + 1,
            "name": name,
            "src_path": info["src_path"],
            "orig_size": [ow, oh],
            "cell_box": [cx0, cy0, CELL_W, CELL_H],
            "paste_box": [px, py, pw, ph],
        })

    for canvas in (jp_canvas, guide_canvas):
        d = ImageDraw.Draw(canvas)
        d.line([(CELL_W, 0), (CELL_W, GRID_H)], fill=(*GRID_RGB, 255), width=2)
        for row in (1, 2):
            d.line([(0, row * CELL_H), (GRID_W, row * CELL_H)], fill=(*GRID_RGB, 255), width=2)

    jp_canvas.convert("RGB").save(jp_out)
    guide_canvas.convert("RGB").save(guide_out)
    meta_out.write_text(json.dumps({"grid_size": [GRID_W, GRID_H], "cells": cells_meta}, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(f"Prepared:\n  {jp_out}\n  {guide_out}\n  {meta_out}")


def _preserve_outer_border(orig_rgba: Image.Image, ko_rgba: Image.Image) -> Image.Image:
    o_arr = np.array(orig_rgba)
    k_arr = np.array(ko_rgba)
    alpha = o_arr[..., 3]
    k_arr[..., 3] = alpha
    k_arr[alpha == 0, :3] = 0
    return Image.fromarray(k_arr, "RGBA")


def _find_best_crop_shift(
    jp_sheet_rgb: Image.Image, ai_im_rgb: Image.Image, crop_box: tuple[int, int, int, int], max_shift: int = 8
) -> tuple[int, int, int, int]:
    aw, ah = ai_im_rgb.size
    if jp_sheet_rgb.size != (aw, ah):
        jp_sheet_rgb = jp_sheet_rgb.resize((aw, ah), Image.Resampling.LANCZOS)
    jp_arr = np.array(jp_sheet_rgb, dtype=np.float32)
    ai_arr = np.array(ai_im_rgb, dtype=np.float32)
    x0, y0, x1, y1 = crop_box
    cw, ch = x1 - x0, y1 - y0
    ref = jp_arr[y0:y1, x0:x1]
    best = (1e9, 0, 0)
    for dy in range(-max_shift, max_shift + 1):
        for dx in range(-max_shift, max_shift + 1):
            nx0, ny0 = x0 + dx, y0 + dy
            if nx0 < 0 or ny0 < 0 or nx0 + cw > aw or ny0 + ch > ah:
                continue
            cand = ai_arr[ny0 : ny0 + ch, nx0 : nx0 + cw]
            mad = (
                float(np.mean(np.abs(ref[:20, :] - cand[:20, :])))
                + float(np.mean(np.abs(ref[-20:, :] - cand[-20:, :])))
                + float(np.mean(np.abs(ref[:, :30] - cand[:, :30])))
                + float(np.mean(np.abs(ref[:, -30:] - cand[:, -30:])))
            ) / 4.0
            if mad < best[0]:
                best = (mad, dx, dy)
    _, dx, dy = best
    return (x0 + dx, y0 + dy, x1 + dx, y1 + dy)


def _slice_grid(ai_out_path: Path, meta_path: Path, sliced_dir: Path, compare_out: Path) -> None:
    if not ai_out_path.is_file():
        raise FileNotFoundError(f"AI output not found: {ai_out_path}")
    meta = json.loads(meta_path.read_text(encoding="utf-8"))
    sliced_dir.mkdir(parents=True, exist_ok=True)

    ai_im = Image.open(ai_out_path).convert("RGB")
    if ai_im.size != (GRID_W, GRID_H):
        ai_im = ai_im.resize((GRID_W, GRID_H), Image.Resampling.LANCZOS)

    sheet = Image.new("RGBA", (1340, 28 + 270 * len(meta["cells"])), (32, 34, 42, 255))
    draw = ImageDraw.Draw(sheet)
    draw.text((20, 6), "JP_ORIG", fill=(180, 255, 180, 255))
    draw.text((680, 6), "KO_TRANSLATED (RGBA alpha preserved)", fill=(180, 220, 255, 255))

    for i, cell in enumerate(meta["cells"]):
        name = cell["name"]
        ow, oh = tuple(cell["orig_size"])
        px, py, pw, ph = cell["paste_box"]
        jp_rgba = Image.open(ROOT / cell["src_path"]).convert("RGBA")
        ko_raw = ai_im.crop((px, py, px + pw, py + ph)).resize((ow, oh), Image.Resampling.LANCZOS).convert("RGBA")
        ko_im = _preserve_outer_border(jp_rgba, ko_raw)
        ko_im.save(sliced_dir / name)

        y0 = 28 + i * 270
        draw.text((20, y0 + 2), f"{i + 1}. {name} ({ow}x{oh})", fill=(255, 240, 160, 255))
        sheet.alpha_composite(jp_rgba, (20, y0 + 22))
        sheet.alpha_composite(ko_im, (680, y0 + 22))

    sheet.convert("RGB").save(compare_out)
    print(f"Sliced {len(meta['cells'])} banners -> {sliced_dir}\nSaved compare: {compare_out}")


GFLOW_TEST3_DIR = ROOT / "build/out/banners_ko/gflow_test3"
GFLOW_TEST3_ITEMS: list[dict] = [
    {
        "name": "spd_bn_list_00006_02.png",
        "bands": [
            {"ko": "유닛 강화용 소재를 획득!", "y0": 0.08, "y1": 0.24, "fill": 0.78, "fg": [255, 255, 255], "bg": [0, 0, 0]},
            {"ko": "점보텐 사막", "y0": 0.28, "y1": 0.66, "fill": 0.85, "fg": [255, 255, 255], "bg": [0, 0, 0]},
            {"ko": "주말 한정 퀘스트", "y0": 0.72, "y1": 0.90, "fill": 0.78, "fg": [20, 20, 20], "bg": [255, 60, 30]},
        ],
    },
    {
        "name": "spd_bn_top_hero.png",
        "bands": [
            {"ko": "영웅의 탑", "y0": 0.24, "y1": 0.58, "fill": 0.85, "fg": [255, 255, 255], "bg": [0, 0, 0]},
            {"ko": "이벤트 한정 유닛과 호화 보상을 획득!", "y0": 0.76, "y1": 0.90, "fill": 0.75, "fg": [255, 225, 80], "bg": [0, 0, 0]},
        ],
    },
    {
        "name": "spd_bn_top_kadomatu.png",
        "bands": [
            {"ko": "카도마츠의 탑", "y0": 0.24, "y1": 0.58, "fill": 0.85, "fg": [255, 255, 255], "bg": [0, 0, 0]},
            {"ko": "카도마츠의 탑을 돌고 이벤트 한정 장비를 획득하자!", "y0": 0.74, "y1": 0.90, "fill": 0.75, "fg": [255, 225, 80], "bg": [0, 0, 0]},
        ],
    },
]


def _prepare_1x3_grid(items: list[dict], jp_p: Path, guide_p: Path, meta_p: Path) -> None:
    if not 1 <= len(items) <= 3:
        raise ValueError(f"1x3 grid expects 1..3 items, got {len(items)}")
    jp_p.parent.mkdir(parents=True, exist_ok=True)
    inv = json.loads(INV_PATH.read_text(encoding="utf-8"))["items"]
    font_path = _pick_font_path()

    cw, ch = 1024, 1024
    pw, ph = 896, 336
    row_hs = (341, 341, 342)
    row_ys = (0, 341, 682)

    jp_canvas = Image.new("RGBA", (cw, ch), (*BG_RGB, 255))
    guide_canvas = Image.new("RGBA", (cw, ch), (*BG_RGB, 255))
    gd = ImageDraw.Draw(guide_canvas)

    cells_meta = []
    for idx, spec in enumerate(items):
        name = spec["name"]
        info = inv[name]
        orig_im = Image.open(ROOT / info["src_path"]).convert("RGBA")
        ow, oh = orig_im.size
        up_im = orig_im.resize((pw, ph), Image.Resampling.LANCZOS)

        ry, rh = row_ys[idx], row_hs[idx]
        px = (cw - pw) // 2  # 64
        py = ry + (rh - ph) // 2
        jp_canvas.alpha_composite(up_im, (px, py))

        for b in spec["bands"]:
            ko_text = b["ko"]
            x0_f = float(b.get("x0", 0.06))
            x1_f = float(b.get("x1", 0.94))
            bx0 = px + int(round(pw * x0_f))
            bx1 = px + int(round(pw * x1_f))
            by0 = py + int(round(ph * b["y0"]))
            by1 = py + int(round(ph * b["y1"]))
            bw, bh = max(20, bx1 - bx0), max(12, by1 - by0)
            font = _fit_font(gd, font_path, ko_text, int(bw * 0.90), max(12, int(bh * b["fill"])))
            tb = gd.textbbox((0, 0), ko_text, font=font)
            tw, th = tb[2] - tb[0], tb[3] - tb[1]
            tx = bx0 + (bw - tw) // 2 - tb[0]
            ty = by0 + (bh - th) // 2 - tb[1]
            fg = tuple(b.get("fg", [255, 255, 255]))
            bg = tuple(b.get("bg", [0, 0, 0]))
            gd.text((tx, ty), ko_text, font=font, fill=(*fg, 255), stroke_width=4, stroke_fill=(*bg, 255))

        cells_meta.append({
            "index": idx + 1,
            "name": name,
            "src_path": info["src_path"],
            "orig_size": [ow, oh],
            "paste_box": [px, py, pw, ph],
        })

    for canvas in (jp_canvas, guide_canvas):
        d = ImageDraw.Draw(canvas)
        for yline in (341, 682):
            d.line([(0, yline), (cw, yline)], fill=(*GRID_RGB, 255), width=2)

    jp_canvas.convert("RGB").save(jp_p)
    guide_canvas.convert("RGB").save(guide_p)
    meta_p.write_text(json.dumps({"grid_size": [cw, ch], "cells": cells_meta}, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def _slice_1x3_grid(ai_out_path: Path, meta_p: Path, sliced_dir: Path, compare_out: Path) -> None:
    if not ai_out_path.is_file():
        raise FileNotFoundError(f"AI output not found: {ai_out_path}")
    meta = json.loads(meta_p.read_text(encoding="utf-8"))
    gw, gh = tuple(meta["grid_size"])
    sliced_dir.mkdir(parents=True, exist_ok=True)

    ai_im = Image.open(ai_out_path).convert("RGB")
    aw, ah = ai_im.size
    print(f"Actual gflow output size: {aw}x{ah} (single-pass direct crop)")

    sheet = Image.new("RGBA", (1340, 28 + 270 * len(meta["cells"])), (32, 34, 42, 255))
    cd = ImageDraw.Draw(sheet)
    cd.text((20, 6), "JP_ORIG", fill=(180, 255, 180, 255))
    cd.text((680, 6), "KO_GFLOW_1x3 (RGBA aligned)", fill=(180, 220, 255, 255))

    jp_sheet_p = meta_p.with_name(meta_p.name.replace("_meta.json", "_jp.png"))
    jp_sheet_rgb = Image.open(jp_sheet_p).convert("RGB") if jp_sheet_p.is_file() else None

    for i, cell in enumerate(meta["cells"]):
        name = cell["name"]
        ow, oh = tuple(cell["orig_size"])
        px, py, pw, ph = cell["paste_box"]
        crop_box = (
            int(round(px / gw * aw)),
            int(round(py / gh * ah)),
            int(round((px + pw) / gw * aw)),
            int(round((py + ph) / gh * ah)),
        )
        if jp_sheet_rgb is not None:
            crop_box = _find_best_crop_shift(jp_sheet_rgb, ai_im, crop_box)
        jp_rgba = Image.open(ROOT / cell["src_path"]).convert("RGBA")
        ko_raw = ai_im.crop(crop_box).resize((ow, oh), Image.Resampling.LANCZOS).convert("RGBA")
        ko_im = _preserve_outer_border(jp_rgba, ko_raw)
        ko_im.save(sliced_dir / name)

        y0 = 28 + i * 270
        cd.text((20, y0 + 2), f"{i + 1}. {name} ({ow}x{oh})", fill=(255, 240, 160, 255))
        sheet.alpha_composite(jp_rgba, (20, y0 + 22))
        sheet.alpha_composite(ko_im, (680, y0 + 22))

    sheet.convert("RGB").save(compare_out)
    print(f"Sliced {len(meta['cells'])} banners -> {sliced_dir}\nSaved compare: {compare_out}")


def _build_1x3_prompt(items: list[dict]) -> str:
    row_names = ("TOP", "MIDDLE", "BOTTOM")
    lines = [
        "Edit the first image (1x3 vertical banner sheet, 1024x1024, #22262E dark slate background with 2px divider lines) using the second image ONLY as the Korean text layout and color guide.",
        "Preserve ALL original banner frames, characters, bosses, icons, badges, English logos, lighting, and artwork 100% identically. Replace ONLY Japanese text with crisp, legible Korean typography matching each banner's exact metallic/gradient/glow/outline style.",
        "Place each Korean text at the EXACT same (x, y) position and inside the exact same badge/ribbon/sunburst as the corresponding Japanese text in the first image; use the second image ONLY for exact Korean spelling and color, NOT to shift text or badge position.",
        "Completely erase all original Japanese katakana/hiragana/kanji strokes BEFORE rendering Korean—especially in small top ribbons and subtitles—so zero katakana characters (such as ズ/ス/ト/ル) bleed into or replace Hangul syllables (e.g. always render pure Hangul '비전즈', never '비전ズ').",
        "Keep natural Korean character proportions (do not horizontally squish or condense Hangul) and size text comfortably inside each banner frame without clipping.",
    ]
    for idx, spec in enumerate(items):
        texts = " | ".join(b["ko"] for b in spec["bands"])
        note = spec.get("style_note", "")
        lines.append(f"{row_names[idx]} banner: Korean text [{texts}]. {note}")
    if len(items) < 3:
        lines.append("Leave the empty BOTTOM row as solid #22262E background.")
    return " ".join(lines)


def _run_gflow_1x3_batch(bid: str, items: list[dict], out_dir: Path, force: bool = False) -> None:
    sliced_dir = out_dir / "sliced"
    if not force and all((sliced_dir / spec["name"]).is_file() for spec in items):
        print(f"[SKIP] {bid}: all {len(items)} banners already exist in {sliced_dir}")
        return

    jp_p = out_dir / f"{bid}_jp.png"
    guide_p = out_dir / f"{bid}_guide.png"
    meta_p = out_dir / f"{bid}_meta.json"
    _prepare_1x3_grid(items, jp_p, guide_p, meta_p)

    remote_dir = "/tmp/banner_1x3"
    r_jp = f"{remote_dir}/{bid}_jp.png"
    r_guide = f"{remote_dir}/{bid}_guide.png"
    r_out = f"{remote_dir}/{bid}_out.png"

    subprocess.run(["ssh", "macmini", f"mkdir -p {remote_dir}"], check=True)
    subprocess.run(["scp", str(jp_p), f"macmini:{r_jp}"], check=True)
    subprocess.run(["scp", str(guide_p), f"macmini:{r_guide}"], check=True)

    prompt = _build_1x3_prompt(items)
    py_remote = (
        "import json, subprocess, sys\n"
        f"cmd = ['gflow', 'image', 'generate', {prompt!r}, '--ref', {r_jp!r}, '--ref', {r_guide!r}, "
        "'--model', 'nano-pro', '--aspect', '1:1', '--out-file', "
        f"{r_out!r}, '--json']\n"
        "res = subprocess.run(cmd, capture_output=True, text=True)\n"
        "if res.returncode != 0:\n"
        "    print('REMOTE_STDERR:', res.stderr, file=sys.stderr)\n"
        "    print('REMOTE_STDOUT:', res.stdout, file=sys.stderr)\n"
        "    sys.exit(res.returncode)\n"
        "print(res.stdout)\n"
    )
    zsh_script = (
        "export PATH=\"$HOME/.local/bin:/opt/homebrew/bin:/usr/local/bin:$PATH\"\n"
        "python3 - << 'PYEOF'\n"
        + py_remote
        + "PYEOF\n"
    )
    proc = subprocess.run(
        ["ssh", "macmini", "zsh", "-s"],
        input=zsh_script.encode("utf-8"),
        capture_output=True,
    )
    stdout_txt = proc.stdout.decode("utf-8", errors="replace").strip()
    stderr_txt = proc.stderr.decode("utf-8", errors="replace").strip()
    if proc.returncode != 0:
        raise RuntimeError(f"gflow failed for {bid} (rc={proc.returncode}):\nSTDOUT:\n{stdout_txt}\nSTDERR:\n{stderr_txt}")
    start_i = stdout_txt.find("{")
    end_i = stdout_txt.rfind("}")
    if start_i < 0 or end_i < start_i:
        raise RuntimeError(f"Unexpected gflow output for {bid}:\n{stdout_txt}\n{proc.stderr.decode('utf-8', errors='replace')}")
    payload = json.loads(stdout_txt[start_i : end_i + 1])
    remote_local_path = payload["images"][0]["local_path"]

    ext = Path(remote_local_path).suffix or ".jpg"
    local_ai_out = out_dir / f"{bid}_out{ext}"
    subprocess.run(["scp", f"macmini:{remote_local_path}", str(local_ai_out)], check=True)
    _slice_1x3_grid(local_ai_out, meta_p, sliced_dir, out_dir / f"{bid}_compare.png")


def cmd_prepare_1x3() -> None:
    GFLOW_TEST3_DIR.mkdir(parents=True, exist_ok=True)
    inv = json.loads(INV_PATH.read_text(encoding="utf-8"))["items"]
    font_path = _pick_font_path()

    cw, ch = 1024, 1024
    pw, ph = 896, 336
    row_hs = (341, 341, 342)
    row_ys = (0, 341, 682)

    jp_canvas = Image.new("RGBA", (cw, ch), (*BG_RGB, 255))
    guide_canvas = Image.new("RGBA", (cw, ch), (*BG_RGB, 255))
    gd = ImageDraw.Draw(guide_canvas)

    cells_meta = []
    for idx, spec in enumerate(GFLOW_TEST3_ITEMS):
        name = spec["name"]
        info = inv[name]
        orig_im = Image.open(ROOT / info["src_path"]).convert("RGBA")
        ow, oh = orig_im.size
        up_im = orig_im.resize((pw, ph), Image.Resampling.LANCZOS)

        ry, rh = row_ys[idx], row_hs[idx]
        px = (cw - pw) // 2  # 64
        py = ry + (rh - ph) // 2
        jp_canvas.alpha_composite(up_im, (px, py))

        for b in spec["bands"]:
            ko_text = b["ko"]
            bx0 = px + int(round(pw * 0.06))
            bx1 = px + int(round(pw * 0.94))
            by0 = py + int(round(ph * b["y0"]))
            by1 = py + int(round(ph * b["y1"]))
            bw, bh = bx1 - bx0, by1 - by0
            font = _fit_font(gd, font_path, ko_text, int(bw * 0.90), max(12, int(bh * b["fill"])))
            tb = gd.textbbox((0, 0), ko_text, font=font)
            tw, th = tb[2] - tb[0], tb[3] - tb[1]
            tx = bx0 + (bw - tw) // 2 - tb[0]
            ty = by0 + (bh - th) // 2 - tb[1]
            gd.text((tx, ty), ko_text, font=font, fill=(*b["fg"], 255), stroke_width=4, stroke_fill=(*b["bg"], 255))

        cells_meta.append({
            "index": idx + 1,
            "name": name,
            "src_path": info["src_path"],
            "orig_size": [ow, oh],
            "paste_box": [px, py, pw, ph],
        })

    for canvas in (jp_canvas, guide_canvas):
        d = ImageDraw.Draw(canvas)
        for yline in (341, 682):
            d.line([(0, yline), (cw, yline)], fill=(*GRID_RGB, 255), width=2)

    jp_p = GFLOW_TEST3_DIR / "gflow_test3_jp.png"
    guide_p = GFLOW_TEST3_DIR / "gflow_test3_guide.png"
    meta_p = GFLOW_TEST3_DIR / "gflow_test3_meta.json"
    jp_canvas.convert("RGB").save(jp_p)
    guide_canvas.convert("RGB").save(guide_p)
    meta_p.write_text(json.dumps({"grid_size": [cw, ch], "cells": cells_meta}, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(f"Prepared 1x3:\n  {jp_p}\n  {guide_p}\n  {meta_p}")


def cmd_slice_1x3(ai_out_path: Path) -> None:
    if not ai_out_path.is_file():
        raise FileNotFoundError(f"AI output not found: {ai_out_path}")
    meta = json.loads((GFLOW_TEST3_DIR / "gflow_test3_meta.json").read_text(encoding="utf-8"))
    gw, gh = tuple(meta["grid_size"])
    sliced_dir = GFLOW_TEST3_DIR / "sliced"
    sliced_dir.mkdir(parents=True, exist_ok=True)

    ai_im = Image.open(ai_out_path).convert("RGB")
    aw, ah = ai_im.size
    print(f"Actual gflow output size: {aw}x{ah} (single-pass direct crop, no pre-resize)")

    cmp_sheet = Image.new("RGB", (2000, 28 + 270 * len(meta["cells"])), (32, 34, 42))
    cd = ImageDraw.Draw(cmp_sheet)
    cd.text((20, 6), "JP_ORIG", fill=(180, 255, 180))
    cd.text((680, 6), "OLD_2x3_KO (1376x768)", fill=(255, 180, 180))
    cd.text((1340, 6), "NEW_GFLOW_1x3_KO (direct crop)", fill=(180, 220, 255))

    zoom_sheet = Image.new("RGB", (1980, 28 + 180 * len(meta["cells"])), (28, 30, 36))
    zd = ImageDraw.Draw(zoom_sheet)
    zd.text((10, 6), "2x SUBTITLE ZOOM: JP_ORIG | OLD_2x3_KO | NEW_GFLOW_1x3_KO", fill=(255, 240, 160))

    for i, cell in enumerate(meta["cells"]):
        name = cell["name"]
        ow, oh = tuple(cell["orig_size"])
        px, py, pw, ph = cell["paste_box"]
        # Direct normalized crop from actual (aw, ah) -> single resize to (ow, oh)
        crop_box = (
            int(round(px / gw * aw)),
            int(round(py / gh * ah)),
            int(round((px + pw) / gw * aw)),
            int(round((py + ph) / gh * ah)),
        )
        jp_rgba = Image.open(ROOT / cell["src_path"]).convert("RGBA")
        ko_raw = ai_im.crop(crop_box).resize((ow, oh), Image.Resampling.LANCZOS).convert("RGBA")
        ko_im = _preserve_outer_border(jp_rgba, ko_raw)
        ko_im.convert("RGB").save(sliced_dir / name)

        old_p = TIER1_SLICED_DIR / name
        old_im = Image.open(old_p).convert("RGB") if old_p.is_file() else None

        y0 = 28 + i * 270
        cd.text((20, y0 + 2), f"{i + 1}. {name}", fill=(255, 240, 160))
        cmp_sheet.paste(jp_rgba.convert("RGB"), (20, y0 + 22))
        if old_im:
            cmp_sheet.paste(old_im, (680, y0 + 22))
        cmp_sheet.paste(ko_im.convert("RGB"), (1340, y0 + 22))

        zy = 28 + i * 180
        zd.text((10, zy + 2), f"{i + 1}. {name}", fill=(180, 220, 255))
        for ci, sim in enumerate((jp_rgba.convert("RGB"), old_im, ko_im.convert("RGB"))):
            if sim is None:
                continue
            sub = sim.crop((80, 155, 560, 232)).resize((640, 102), Image.Resampling.NEAREST)
            zoom_sheet.paste(sub, (10 + ci * 655, zy + 22))

    cmp_p = GFLOW_TEST3_DIR / "gflow_test3_compare.png"
    zoom_p = GFLOW_TEST3_DIR / "gflow_test3_sub_zoom.png"
    cmp_sheet.save(cmp_p)
    zoom_sheet.save(zoom_p)
    print(f"Saved:\n  {cmp_p}\n  {zoom_p}")


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--prepare-pilot", action="store_true")
    ap.add_argument("--slice-pilot", type=Path, default=None)
    ap.add_argument("--prepare-batch", default=None, help="Batch ID in tier1_batches.json (e.g. tier1_g01)")
    ap.add_argument("--slice-batch", nargs=2, metavar=("BATCH_ID", "AI_OUT"), default=None)
    ap.add_argument("--prepare-1x3", action="store_true")
    ap.add_argument("--slice-1x3", type=Path, default=None)
    ap.add_argument("--run-1x3", type=Path, default=None, help="Path to 1x3 batches JSON")
    ap.add_argument("--batch", default=None, help="Single batch ID to run with --run-1x3")
    ap.add_argument("--all", action="store_true", help="Run all batches in --run-1x3 JSON")
    ap.add_argument("--out-dir", type=Path, default=TIER1_DIR, help="Output directory for --run-1x3")
    ap.add_argument("--force", action="store_true", help="Regenerate even if sliced files exist")
    args = ap.parse_args()

    if args.prepare_pilot:
        _prepare_grid(PILOT_ITEMS, PILOT_DIR / "pilot6_jp.png", PILOT_DIR / "pilot6_guide.png", PILOT_DIR / "pilot6_meta.json")
    if args.slice_pilot is not None:
        _slice_grid(args.slice_pilot, PILOT_DIR / "pilot6_meta.json", PILOT_DIR / "sliced", PILOT_DIR / "pilot6_compare.png")
    if args.prepare_batch:
        batches = json.loads(BATCHES_PATH.read_text(encoding="utf-8"))
        bid = args.prepare_batch
        _prepare_grid(batches[bid], TIER1_DIR / f"{bid}_jp.png", TIER1_DIR / f"{bid}_guide.png", TIER1_DIR / f"{bid}_meta.json")
    if args.slice_batch is not None:
        bid, ai_p = args.slice_batch
        _slice_grid(Path(ai_p), TIER1_DIR / f"{bid}_meta.json", TIER1_SLICED_DIR, TIER1_DIR / f"{bid}_compare.png")
    if args.prepare_1x3:
        cmd_prepare_1x3()
    if args.slice_1x3 is not None:
        cmd_slice_1x3(args.slice_1x3)
    if args.run_1x3 is not None:
        batches = json.loads(args.run_1x3.read_text(encoding="utf-8"))
        out_dir = args.out_dir if args.out_dir.is_absolute() else (ROOT / args.out_dir)
        out_dir.mkdir(parents=True, exist_ok=True)
        if args.batch:
            _run_gflow_1x3_batch(args.batch, batches[args.batch], out_dir, force=args.force)
        elif args.all:
            for bid, items in batches.items():
                _run_gflow_1x3_batch(bid, items, out_dir, force=args.force)
        else:
            raise SystemExit("Specify --batch <id> or --all with --run-1x3")
    if not any([args.prepare_pilot, args.slice_pilot, args.prepare_batch, args.slice_batch, args.prepare_1x3, args.slice_1x3, args.run_1x3]):
        ap.print_help()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
