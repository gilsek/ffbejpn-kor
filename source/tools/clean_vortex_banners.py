#!/usr/bin/env python3
"""Remove scraping clutter/watermarks/badges from vortex_banner PNGs using Nano Banana 2.1 without translating."""

from __future__ import annotations

import argparse
import json
import os
import shutil
import subprocess
import sys
import time
from pathlib import Path

import numpy as np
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

VB_DIR = ROOT / "build/out/jp_offline/engine/static/client/files/ko/vortex_banner"
CLEAN_DIR = ROOT / "build/out/banners_ko/vortex_clean"
AUDIT_PATH = ROOT / "translations/banners-ko/vortex_284_audit.json"
ARTIFACT_DIR = Path(r"C:\Users\USER\.gemini\antigravity\brain\4a2391b3-41dd-4218-842e-18ee621bfb02")

CANVAS_W, CANVAS_H = 1280, 720
PASTE_W, PASTE_H = 1152, 432
PASTE_X, PASTE_Y = (CANVAS_W - PASTE_W) // 2, (CANVAS_H - PASTE_H) // 2  # 64, 144

PILOT5_SPECS: list[dict] = [
    {
        "file": "08e99d6dbb0091b7.png",
        "remove": ["diagonal red ribbon 'REAPPEARED!' at top-left corner (bbox x=1..22%, y=4..42%)"],
    },
    {
        "file": "34bdb26ccf796b0b.png",
        "remove": ["diagonal red ribbon 'IT'S BACK!' at top-left corner (bbox x=1..22%, y=4..42%)"],
    },
    {
        "file": "7116aa1d5284d743.png",
        "remove": [
            "'©SQUARE ENIX' watermark at top-left (bbox x=2..16%, y=8..18%)",
            "small yellow UI notification dot at top-right corner (bbox x=92..98%, y=12..24%)",
        ],
    },
    {
        "file": "c11e15424b9116a9.png",
        "remove": [
            "'©SQUARE ENIX' watermark at top-left (bbox x=2..16%, y=8..18%)",
            "spiky red star badge '毎日1回挑戦！！' at top-right corner (bbox x=82..100%, y=6..40%)",
        ],
    },
    {
        "file": "d936376c923e42fc.png",
        "remove": [
            "small white text inside bottom-left corner (bbox x=3..17%, y=80..91%)",
            "small blue text below bottom-left outer border (bbox x=0..25%, y=89..100%)",
        ],
    },
]


def _restore_alpha_with_slate_key(orig_rgba: Image.Image, clean_raw_rgba: Image.Image, remove_boxes: list[tuple[float, float, float, float]] | None = None) -> Image.Image:
    ow, oh = orig_rgba.size
    o_arr = np.array(orig_rgba)
    k_arr = np.array(clean_raw_rgba)
    alpha = o_arr[..., 3].copy()

    # If clutter protruded outside the normal banner frame (opaque in orig where clean_raw reverted to #22262E slate), key it transparent
    bg = np.array(btb.BG_RGB, dtype=np.float32)
    dist = np.sqrt(np.sum((k_arr[..., :3].astype(np.float32) - bg) ** 2, axis=-1))
    if remove_boxes:
        for bx0, by0, bx1, by1 in remove_boxes:
            x0, x1 = max(0, int(bx0 * ow)), min(ow, int(bx1 * ow))
            y0, y1 = max(0, int(by0 * oh)), min(oh, int(by1 * oh))
            sub_dist = dist[y0:y1, x0:x1]
            alpha[y0:y1, x0:x1][sub_dist < 22.0] = 0

    k_arr[..., 3] = alpha
    k_arr[alpha == 0, :3] = 0
    return Image.fromarray(k_arr, "RGBA")


def clean_one(file_name: str, remove_items: list[str], work_dir: Path, out_path: Path, remove_boxes: list[tuple[float, float, float, float]] | None = None) -> None:
    stem = Path(file_name).stem
    work_dir.mkdir(parents=True, exist_ok=True)
    orig_rgba = Image.open(VB_DIR / file_name).convert("RGBA")
    ow, oh = orig_rgba.size

    canvas = Image.new("RGBA", (CANVAS_W, CANVAS_H), (*btb.BG_RGB, 255))
    canvas.alpha_composite(orig_rgba.resize((PASTE_W, PASTE_H), Image.Resampling.LANCZOS), (PASTE_X, PASTE_Y))
    jp_16x9 = work_dir / f"{stem}_16x9_in.png"
    canvas.convert("RGB").save(jp_16x9)

    items_txt = "\n".join(f"- {it}" for it in remove_items)
    prompt = (
        "Edit this 16:9 image containing a single centered game banner on a solid #22262E slate background.\n"
        "DO NOT translate or alter ANY existing Japanese or English banner title, subtitle, character sprite, icon, or artwork.\n"
        "ONLY erase and cleanly inpaint the following small overlay items, restoring the original silver/gold corner frame and background underneath (and solid #22262E outside the banner frame):\n"
        f"{items_txt}\n\n"
        "Keep every other pixel, Japanese character, English text, and #22262E outer margin 100% identical."
    )

    r_dir = "/tmp/banner_clean"
    r_in = f"{r_dir}/{stem}_16x9_in.png"
    r_out = f"{r_dir}/{stem}_16x9_out.png"
    local_ai: Path | None = None

    for attempt in range(3):
        try:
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
                low = (stdout_txt + stderr_txt).lower()
                if any(tok in low for tok in ("auth", "credit", "configurationerror", "insufficient", "login")):
                    raise RuntimeError(f"FATAL gflow error for {file_name}: {stderr_txt or stdout_txt}")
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
            print(f"[CLEAN retry {attempt + 1}/3] {file_name}: {exc}")
            if attempt == 2:
                raise
            time.sleep(5 * (attempt + 1))

    assert local_ai is not None
    ai_im = Image.open(local_ai).convert("RGB")
    aw, ah = ai_im.size
    crop_box = (
        int(round(PASTE_X / CANVAS_W * aw)),
        int(round(PASTE_Y / CANVAS_H * ah)),
        int(round((PASTE_X + PASTE_W) / CANVAS_W * aw)),
        int(round((PASTE_Y + PASTE_H) / CANVAS_H * ah)),
    )
    jp_rgb = Image.open(jp_16x9).convert("RGB")
    crop_box = btb._find_best_crop_shift(jp_rgb, ai_im, crop_box, max_shift=16)
    clean_raw = ai_im.crop(crop_box).resize((ow, oh), Image.Resampling.LANCZOS).convert("RGBA")
    clean_im = _restore_alpha_with_slate_key(orig_rgba, clean_raw, remove_boxes=remove_boxes)
    bap._atomic_save_png(clean_im, out_path)
    print(f"[CLEAN] {file_name} -> {out_path} ({clean_im.mode} {clean_im.size})")


def run_pilot5() -> None:
    CLEAN_DIR.mkdir(parents=True, exist_ok=True)
    work_dir = CLEAN_DIR / "work"
    boxes_map = {
        "08e99d6dbb0091b7.png": [(0.0, 0.0, 0.25, 0.45)],
        "34bdb26ccf796b0b.png": [(0.0, 0.0, 0.25, 0.45)],
        "7116aa1d5284d743.png": [(0.0, 0.0, 0.20, 0.22), (0.90, 0.08, 1.0, 0.26)],
        "c11e15424b9116a9.png": [(0.0, 0.0, 0.20, 0.22), (0.80, 0.0, 1.0, 0.42)],
        "d936376c923e42fc.png": [(0.0, 0.78, 0.28, 1.0)],
    }

    sheet = Image.new("RGBA", (1340, 28 + 270 * len(PILOT5_SPECS)), (32, 34, 42, 255))
    sd = ImageDraw.Draw(sheet)
    sd.text((20, 6), "BEFORE (RAW)", fill=(255, 190, 160, 255))
    sd.text((680, 6), "AFTER (CLEANED, NO TRANSLATION)", fill=(160, 255, 180, 255))

    for i, spec in enumerate(PILOT5_SPECS):
        fn = spec["file"]
        out_p = CLEAN_DIR / fn
        if not out_p.is_file():
            clean_one(fn, spec["remove"], work_dir, out_p, remove_boxes=boxes_map[fn])
        before_im = Image.open(VB_DIR / fn).convert("RGBA")
        after_im = Image.open(out_p).convert("RGBA")
        y0 = 28 + i * 270
        sd.text((20, y0 + 2), f"{i + 1}. {fn}", fill=(255, 240, 160, 255))
        sheet.alpha_composite(before_im, (20, y0 + 22))
        sheet.alpha_composite(after_im, (680, y0 + 22))

    cmp_out = CLEAN_DIR / "vortex_clean_5_compare.png"
    bap._atomic_save_png(sheet.convert("RGB"), cmp_out)
    art_cmp = ARTIFACT_DIR / "vortex_clean_5_compare.png"
    shutil.copy2(cmp_out, art_cmp)
    print(f"Saved compare: {cmp_out} and {art_cmp}")


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--pilot5", action="store_true")
    args = ap.parse_args()
    if args.pilot5:
        run_pilot5()
    else:
        ap.print_help()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
