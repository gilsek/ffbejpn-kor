#!/usr/bin/env python3
"""Automated 3-stage dungeon banner translation & QA pipeline (Spec -> gflow 1x3 -> QA/Repair)."""

from __future__ import annotations

import argparse
import base64
import json
import os
import re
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
import banner_translate_batch as btb  # noqa: E402

EO_DIR = ROOT / "build/engine_overlay"
INV_PATH = ROOT / "translations/banners-ko/dungeon_inventory.json"
ALL_SLICED_DIR = ROOT / "build/out/banners_ko/all_sliced"
WAVES_SPEC_DIR = ROOT / "translations/banners-ko/waves"
WAVES_OUT_DIR = ROOT / "build/out/banners_ko/waves"

KEYROUTER_LOCAL_URL = "http://127.0.0.1:4010/v1/chat/completions"
DEFAULT_ROUTER_MODEL = "gemini-flash"
ACTIVE_MODEL = DEFAULT_ROUTER_MODEL
DEFAULT_IMG_MODEL = "nano2.1"
ACTIVE_IMG_MODEL = DEFAULT_IMG_MODEL

WAVE_ORDER = (
    "wave1_always_s1",
    "wave2_s2",
    "wave3_s3",
    "wave4_s4",
    "wave5_s5_collab",
)
WAVE_PREFIX = {
    "wave1_always_s1": "w1",
    "wave2_s2": "w2",
    "wave3_s3": "w3",
    "wave4_s4": "w4",
    "wave5_s5_collab": "w5",
}

GLOSSARY_TEXT = """FFBE Korean Fixed Glossary (MUST follow):
- 降臨 -> 강림 / 真降臨 -> 진 강림 / 十二武具の間 -> 12무구의 방 / 強敵 -> 강적
- ショートストーリー -> 쇼트 스토리 / ビジョンズワールド -> 비전즈 월드 / ダークビジョンズ -> 다크 비전즈
- シリーズボスバトル -> 시리즈 보스 배틀 / ウェポンクエスト -> 웨폰 퀘스트 / クロニクルバトル -> 크로니클 배틀
- 探索クエスト -> 탐색 퀘스트 / 高難易度クエスト -> 고난이도 퀘스트 / チャレンジクエスト -> 챌린지 퀘스트
- 召喚フェス / レイドイベント -> 레이드 이벤트 / ストーリーイベント -> 스토리 이벤트 / コラボイベント -> 콜라보 이벤트
- 豪華報酬GET! / 豪華報酬をGET! -> 호화 보상 GET! / 期間限定 -> 기간 한정 / 1回限定 -> 1회 한정
- 難易度 -> 난이도 / ラピス -> 라피스 / 輝源 -> 휘원 / 欠片 -> 조각 / アビリティ -> 어빌리티 / トラストモーグリ -> 트러스트 모그리
- Use area_ko from inventory as the main title anchor unless area_ko is clearly mismatched with the boss/event shown on the banner."""


def _atomic_write_text(path: Path, text: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(path.suffix + ".tmp")
    tmp.write_text(text, encoding="utf-8")
    os.replace(tmp, path)


def _atomic_write_json(path: Path, obj: object) -> None:
    _atomic_write_text(path, json.dumps(obj, ensure_ascii=False, indent=2) + "\n")


def _atomic_save_png(im: Image.Image, path: Path) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(".tmp.png")
    im.save(tmp, format="PNG")
    os.replace(tmp, path)


def _load_manifest(wave: str) -> dict:
    p = WAVES_OUT_DIR / wave / "manifest.json"
    if p.is_file():
        return json.loads(p.read_text(encoding="utf-8"))
    return {"wave": wave, "batches": {}, "qa": {}}


def _save_manifest(wave: str, manifest: dict) -> None:
    _atomic_write_json(WAVES_OUT_DIR / wave / "manifest.json", manifest)


def _extract_json_obj(raw_txt: str) -> dict:
    txt = raw_txt.strip()
    if "```" in txt:
        start = txt.find("{")
        end = txt.rfind("}")
        if start >= 0 and end >= start:
            txt = txt[start : end + 1]
    else:
        start = txt.find("{")
        end = txt.rfind("}")
        if start >= 0 and end >= start:
            txt = txt[start : end + 1]
    return json.loads(txt)


def _keyrouter_call(content_parts: list[dict], model: str | None = None, temperature: float = 0.1) -> dict:
    target_model = model or ACTIVE_MODEL
    payload = {
        "model": target_model,
        "temperature": temperature,
        "response_format": {"type": "json_object"},
        "messages": [{"role": "user", "content": content_parts}],
    }
    body_bytes = json.dumps(payload, ensure_ascii=False).encode("utf-8")
    curl_cmd = (
        f"curl -s --max-time 120 -w '\\n__HTTP_CODE__:%{{http_code}}' -X POST {KEYROUTER_LOCAL_URL} "
        "-H 'Content-Type: application/json' "
        "-H 'x-router-client: exvius-banner-pipeline' "
        "--data-binary @-"
    )

    last_err: Exception | None = None
    for attempt in range(5):
        try:
            proc = subprocess.run(
                ["ssh", "macmini", curl_cmd],
                input=body_bytes,
                capture_output=True,
                timeout=180,
            )
            out = proc.stdout.decode("utf-8", errors="replace")
            if "__HTTP_CODE__:" not in out:
                raise OSError(f"curl/ssh failed rc={proc.returncode}: {proc.stderr.decode('utf-8', errors='replace')[:300]}")
            body_txt, code_str = out.rsplit("__HTTP_CODE__:", 1)
            status = int(code_str.strip())
            if status in (429, 500, 502, 503, 504):
                low = body_txt.lower()
                if status == 429 and ("all keys" in low or "rpd" in low or "exhausted" in low):
                    raise RuntimeError(f"Keyrouter daily RPD exhausted (HTTP 429): {body_txt[:400]}")
                wait_s = min(60, 2 ** (attempt + 1))
                print(f"[Keyrouter {status}] backoff {wait_s}s (attempt {attempt + 1}/5)")
                time.sleep(wait_s)
                continue
            if status >= 400:
                raise RuntimeError(f"Keyrouter HTTP {status}: {body_txt[:400]}")
            resp = json.loads(body_txt)
            if "choices" not in resp or not resp["choices"]:
                raise ValueError(f"Keyrouter response missing choices: {body_txt[:300]}")
            content = resp["choices"][0]["message"]["content"]
            return _extract_json_obj(content)
        except (subprocess.SubprocessError, OSError, KeyError, ValueError, json.JSONDecodeError) as exc:
            last_err = exc
            wait_s = min(30, 2 ** (attempt + 1))
            print(f"[Keyrouter retry] {type(exc).__name__}: {str(exc)[:180]} | wait {wait_s}s", flush=True)
            time.sleep(wait_s)
    raise RuntimeError(f"Keyrouter call failed after 5 attempts: {last_err}")


def _b64_part(path: Path, mime: str = "image/jpeg") -> dict:
    import io
    with Image.open(path) as im:
        rgb = Image.new("RGB", im.size, (34, 38, 46))
        rgba = im.convert("RGBA")
        rgb.paste(rgba, mask=rgba.getchannel("A"))
        buf = io.BytesIO()
        rgb.save(buf, format="JPEG", quality=92)
    b64 = base64.b64encode(buf.getvalue()).decode("ascii")
    return {"type": "image_url", "image_url": {"url": f"data:{mime};base64,{b64}"}}


def cmd_init_waves() -> None:
    art = json.loads((EO_DIR / "jp_event_art.json").read_text(encoding="utf-8"))["by_area"]
    grp = json.loads((EO_DIR / "jp_event_groups.json").read_text(encoding="utf-8"))["areas"]
    inv = json.loads(INV_PATH.read_text(encoding="utf-8"))["items"]
    done = {f.name for f in ALL_SLICED_DIR.glob("*.png")} if ALL_SLICED_DIR.is_dir() else set()

    png_prio: dict[str, tuple[int, str, int]] = {}
    for aid, row in grp.items():
        png = art.get(aid)
        if isinstance(png, dict):
            png = png.get("banner") or png.get("list") or png.get("name")
        if not png or png not in inv or png in done:
            continue
        tab = str(row.get("tab") or "1")
        g = row.get("group", "")
        if tab != "1" or g == "season1":
            w = (1, "wave1_always_s1")
        elif g == "season2":
            w = (2, "wave2_s2")
        elif g == "season3":
            w = (3, "wave3_s3")
        elif g == "season4":
            w = (4, "wave4_s4")
        else:
            w = (5, "wave5_s5_collab")
        aid_int = int(aid) if str(aid).isdigit() else 999999
        if png not in png_prio or (w[0], aid_int) < (png_prio[png][0], png_prio[png][2]):
            png_prio[png] = (w[0], w[1], aid_int)

    waves: dict[str, list[str]] = {w: [] for w in WAVE_ORDER}
    for png, (_, wname, _) in sorted(png_prio.items(), key=lambda kv: (kv[1][0], kv[1][2], kv[0])):
        waves[wname].append(png)

    WAVES_SPEC_DIR.mkdir(parents=True, exist_ok=True)
    total = 0
    for wname in WAVE_ORDER:
        q = waves[wname]
        total += len(q)
        _atomic_write_json(WAVES_SPEC_DIR / f"{wname}_queue.json", {"wave": wname, "count": len(q), "files": q})
        print(f"  {wname:18s}: {len(q):3d} banners ({(len(q) + 2)//3:2d} batches)")
    print(f"Total queued: {total} (already done in all_sliced: {len(done)}, grand total: {total + len(done)})")


def _clamp_band(b: dict) -> dict:
    x0 = max(0.02, min(0.92, float(b.get("x0", 0.06))))
    x1 = max(x0 + 0.05, min(0.98, float(b.get("x1", 0.94))))
    y0 = max(0.02, min(0.90, float(b.get("y0", 0.15))))
    y1 = max(y0 + 0.05, min(0.98, float(b.get("y1", 0.85))))
    fg = b.get("fg") or [255, 255, 255]
    bg = b.get("bg") or [0, 0, 0]
    return {
        "ko": str(b["ko"]).strip(),
        "ja": str(b.get("ja", "")).strip(),
        "kind": b.get("kind", "translate"),
        "x0": round(x0, 3),
        "x1": round(x1, 3),
        "y0": round(y0, 3),
        "y1": round(y1, 3),
        "fill": float(b.get("fill", 0.80)),
        "fg": [int(c) for c in fg[:3]],
        "bg": [int(c) for c in bg[:3]],
    }


def _spec_batch(items_info: list[dict]) -> list[dict]:
    meta_lines = []
    parts: list[dict] = []
    for idx, info in enumerate(items_info, 1):
        meta_lines.append(
            f"{idx}. file={info['name']} | size={info['size']} | area_ja={info.get('area_ja','')} | area_ko={info.get('area_ko','')}"
        )
        parts.append(_b64_part(ROOT / info["src_path"]))

    prompt = f"""You are preparing Korean localization specs for {len(items_info)} FFBE JP dungeon banners (each 640x240px).
Images are given in order 1..{len(items_info)}.
Metadata:
{chr(10).join(meta_lines)}

{GLOSSARY_TEXT}

Coordinate system rule (STRICT):
- All bounding box coordinates (x0, x1, y0, y1) MUST be normalized floats in [0.0, 1.0] relative to that single 640x240 banner.
- Classify every visual text/bubble element using `kind`:
  - "translate": Japanese text band that MUST be erased and replaced with Korean (`ko`).
  - "keep_logo": English title/logo (e.g. FINAL FANTASY VII, DARK VISIONS, LEGEND OF MANA) that MUST remain untouched.
  - "blank_bubble": Empty speech bubble that MUST remain completely blank.
- Build `bands` ONLY for `kind == "translate"` elements, ordered top-to-bottom, with accurate fg/bg RGB colors.
- Also write a concise `style_note` listing: (1) which exact Japanese strings to erase and replace with Korean, (2) typography style/colors/gradients, and (3) which English logos, character sprites, icons, or blank bubbles to preserve untouched. Avoid saying "erase all Japanese" if a keep_logo contains Japanese kanji—be specific.

Return JSON: {{"banners": [{{"name": "<file>", "bands": [{{"ja": "...", "ko": "...", "kind": "translate", "x0": 0.06, "x1": 0.94, "y0": 0.2, "y1": 0.6, "fill": 0.82, "fg": [255,255,255], "bg": [0,0,0]}}], "keep_logos": ["..."], "has_blank_bubble": false, "style_note": "..."}}]}}"""

    parts.append({"type": "text", "text": prompt})
    res = _keyrouter_call(parts)
    by_name = {b["name"]: b for b in res.get("banners", [])}
    out = []
    for info in items_info:
        b = by_name.get(info["name"])
        if not b or not b.get("bands"):
            fallback_ko = info.get("area_ko") or info.get("area_ja") or "이벤트"
            b = {
                "name": info["name"],
                "bands": [{"ja": info.get("area_ja", ""), "ko": fallback_ko, "kind": "translate", "x0": 0.08, "x1": 0.92, "y0": 0.25, "y1": 0.65, "fill": 0.85, "fg": [255, 255, 255], "bg": [0, 0, 0]}],
                "style_note": f"Replace Japanese title with '{fallback_ko}' matching original font style. Preserve characters and icons.",
            }
        bands = [_clamp_band(x) for x in b["bands"] if x.get("ko")]
        if not bands:
            fallback_ko = info.get("area_ko") or "이벤트"
            bands = [_clamp_band({"ko": fallback_ko, "y0": 0.25, "y1": 0.65})]
        out.append({
            "name": info["name"],
            "bands": bands,
            "keep_logos": b.get("keep_logos", []),
            "has_blank_bubble": bool(b.get("has_blank_bubble", False)),
            "style_note": str(b.get("style_note", "")).strip(),
        })
    return _sanitize_ko_bands(out)


def _sanitize_ko_bands(specs: list[dict]) -> list[dict]:
    jp_re = re.compile(r"[\u3040-\u30ff\u4e00-\u9fff]")
    dirty = set()
    for s in specs:
        for b in s.get("bands", []):
            ko = b.get("ko", "").replace("・", "·")
            b["ko"] = ko
            if jp_re.search(ko):
                dirty.add(ko)
    if dirty:
        dirty_list = sorted(dirty)
        prompt = (
            "Rewrite EVERY string below into 100% pure Korean (keep English words like FFVII, GET, EX, Neo Vision intact). "
            "Zero Japanese hiragana/katakana/kanji allowed.\n"
            + json.dumps({str(i): s for i, s in enumerate(dirty_list)}, ensure_ascii=False)
            + '\nReturn JSON: {"fixed": {"0": "...", ...}}'
        )
        res = _keyrouter_call([{"type": "text", "text": prompt}])
        fixed_map = res.get("fixed", res)
        mapping = {orig: str(fixed_map.get(str(i), orig)).replace("・", "·").strip() for i, orig in enumerate(dirty_list)}
        for s in specs:
            for b in s.get("bands", []):
                if b["ko"] in mapping:
                    b["ko"] = mapping[b["ko"]]
    return specs


def cmd_stage_spec(wave: str, limit: int | None = None) -> Path:
    q_path = WAVES_SPEC_DIR / f"{wave}_queue.json"
    if not q_path.is_file():
        raise FileNotFoundError(f"Queue not found: {q_path}. Run --init-waves first.")
    files = json.loads(q_path.read_text(encoding="utf-8"))["files"]
    inv = json.loads(INV_PATH.read_text(encoding="utf-8"))["items"]

    batches_path = WAVES_SPEC_DIR / f"{wave}_batches.json"
    batches: dict[str, list[dict]] = json.loads(batches_path.read_text(encoding="utf-8")) if batches_path.is_file() else {}
    pref = WAVE_PREFIX[wave]

    total_batches = (len(files) + 2) // 3
    run_count = min(total_batches, limit) if limit else total_batches
    pending: list[tuple[str, list[str]]] = []
    for bi in range(run_count):
        bid = f"{pref}_{bi + 1:03d}"
        chunk_names = files[bi * 3 : bi * 3 + 3]
        if bid in batches and [x["name"] for x in batches[bid]] == chunk_names:
            continue
        pending.append((bid, chunk_names))

    # Pack 2 batches (up to 6 banners) per keyrouter call to conserve RPD
    for i in range(0, len(pending), 2):
        group = pending[i : i + 2]
        merged_infos = [inv[n] for _, names in group for n in names]
        specs = _spec_batch(merged_infos)
        by_name = {s["name"]: s for s in specs}
        for bid, names in group:
            batches[bid] = [by_name[n] for n in names]
            print(f"[SPEC] {bid}: {names}")
        _atomic_write_json(batches_path, batches)
    return batches_path


def _check_banner_metrics(jp_rgba: Image.Image, ko_raw_rgba: Image.Image, spec: dict) -> dict:
    jp_rgb = np.array(jp_rgba.convert("RGB"), dtype=np.float32)
    jp_a = np.array(jp_rgba.convert("RGBA"))[..., 3] > 128
    ko_arr = np.array(ko_raw_rgba.convert("RGB"), dtype=np.float32)
    h, w, _ = jp_rgb.shape
    b = 8 if h < 200 else 10

    # Outer border drift only on opaque JP border pixels (ignore transparent outer margins)
    top_m, bot_m = jp_a[:b, :], jp_a[h - b :, :]
    top_mad = float(np.mean(np.abs(jp_rgb[:b, :][top_m] - ko_arr[:b, :][top_m]))) if np.any(top_m) else 0.0
    bot_mad = float(np.mean(np.abs(jp_rgb[h - b :, :][bot_m] - ko_arr[h - b :, :][bot_m]))) if np.any(bot_m) else 0.0
    border_mad = round(max(top_mad, bot_mad), 2)

    band_mads = []
    untranslated = False
    for band in spec.get("bands", []):
        x0 = max(b, int(round(band.get("x0", 0.06) * w)))
        x1 = min(w - b, int(round(band.get("x1", 0.94) * w)))
        y0 = max(b, int(round(band.get("y0", 0.15) * h)))
        y1 = min(h - b, int(round(band.get("y1", 0.85) * h)))
        if x1 > x0 + 4 and y1 > y0 + 4:
            mad = float(np.mean(np.abs(jp_rgb[y0:y1, x0:x1] - ko_arr[y0:y1, x0:x1])))
            band_mads.append(round(mad, 2))
            if mad < 8.0:
                untranslated = True

    return {
        "border_mad": border_mad,
        "layout_drift": border_mad > 65.0,
        "band_mads": band_mads,
        "untranslated_band": untranslated,
    }


def _slice_from_local_out(bid: str, items: list[dict], out_dir: Path, local_ai_out: Path) -> dict:
    jp_p = out_dir / f"{bid}_jp.png"
    meta_p = out_dir / f"{bid}_meta.json"
    meta = json.loads(meta_p.read_text(encoding="utf-8"))
    gw, gh = tuple(meta["grid_size"])
    ai_im = Image.open(local_ai_out).convert("RGB")
    jp_sheet_rgb = Image.open(jp_p).convert("RGB") if jp_p.is_file() else None
    aw, ah = ai_im.size

    sheet = Image.new("RGBA", (1340, 28 + 270 * len(meta["cells"])), (32, 34, 42, 255))
    cd = ImageDraw.Draw(sheet)
    cd.text((20, 6), "JP_ORIG", fill=(180, 255, 180, 255))
    cd.text((680, 6), "KO_GFLOW_1x3 (RGBA aligned)", fill=(180, 220, 255, 255))

    metrics_by_name = {}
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
            crop_box = btb._find_best_crop_shift(jp_sheet_rgb, ai_im, crop_box)
        jp_rgba = Image.open(ROOT / cell["src_path"]).convert("RGBA")
        ko_raw = ai_im.crop(crop_box).resize((ow, oh), Image.Resampling.LANCZOS).convert("RGBA")
        metrics_by_name[name] = _check_banner_metrics(jp_rgba, ko_raw, items[i])

        ko_im = btb._preserve_outer_border(jp_rgba, ko_raw)
        _atomic_save_png(ko_im, ALL_SLICED_DIR / name)

        y0 = 28 + i * 270
        cd.text((20, y0 + 2), f"{i + 1}. {name} ({ow}x{oh})", fill=(255, 240, 160, 255))
        sheet.alpha_composite(jp_rgba, (20, y0 + 22))
        sheet.alpha_composite(ko_im, (680, y0 + 22))

    _atomic_save_png(sheet.convert("RGB"), out_dir / f"{bid}_compare.png")
    return metrics_by_name


def _generate_one_batch(bid: str, items: list[dict], out_dir: Path, force: bool = False) -> dict:
    out_dir.mkdir(parents=True, exist_ok=True)
    ALL_SLICED_DIR.mkdir(parents=True, exist_ok=True)

    if not force and all((ALL_SLICED_DIR / s["name"]).is_file() for s in items) and (out_dir / f"{bid}_compare.png").is_file():
        return {"status": "skipped", "metrics": {}}

    jp_p = out_dir / f"{bid}_jp.png"
    guide_p = out_dir / f"{bid}_guide.png"
    meta_p = out_dir / f"{bid}_meta.json"
    btb._prepare_1x3_grid(items, jp_p, guide_p, meta_p)

    remote_dir = "/tmp/banner_1x3"
    r_jp = f"{remote_dir}/{bid}_jp.png"
    r_guide = f"{remote_dir}/{bid}_guide.png"
    r_out = f"{remote_dir}/{bid}_out.png"

    prompt = btb._build_1x3_prompt(items)
    local_ai_out: Path | None = None

    for attempt in range(3):
        try:
            subprocess.run(["ssh", "macmini", f"mkdir -p {remote_dir}"], check=True)
            subprocess.run(["scp", str(jp_p), f"macmini:{r_jp}"], check=True)
            subprocess.run(["scp", str(guide_p), f"macmini:{r_guide}"], check=True)

            py_remote = (
                "import subprocess, sys\n"
                f"cmd = ['gflow', 'image', 'generate', {prompt!r}, '--ref', {r_jp!r}, '--ref', {r_guide!r}, "
                f"'--model', {ACTIVE_IMG_MODEL!r}, '--aspect', '1:1', '--out-file', "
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
                    raise RuntimeError(f"FATAL gflow error for {bid}: {stderr_txt or stdout_txt}")
                raise OSError(f"Transient gflow rc={proc.returncode}: {stderr_txt[:300]}")

            s_i, e_i = stdout_txt.find("{"), stdout_txt.rfind("}")
            payload = json.loads(stdout_txt[s_i : e_i + 1])
            remote_path = payload["images"][0]["local_path"]
            ext = Path(remote_path).suffix or ".jpg"
            local_ai_out = out_dir / f"{bid}_out{ext}"
            tmp_dl = local_ai_out.with_suffix(".tmp" + ext)
            subprocess.run(["scp", f"macmini:{remote_path}", str(tmp_dl)], check=True)
            os.replace(tmp_dl, local_ai_out)
            break
        except (subprocess.CalledProcessError, OSError, json.JSONDecodeError) as exc:
            print(f"[GEN retry {attempt + 1}/3] {bid}: {exc}")
            if attempt == 2:
                raise
            time.sleep(5 * (attempt + 1))

    assert local_ai_out is not None
    metrics_by_name = _slice_from_local_out(bid, items, out_dir, local_ai_out)
    return {"status": "done", "metrics": metrics_by_name}


def cmd_stage_generate(wave: str, limit: int | None = None, force: bool = False) -> None:
    batches_path = WAVES_SPEC_DIR / f"{wave}_batches.json"
    batches: dict[str, list[dict]] = json.loads(batches_path.read_text(encoding="utf-8"))
    out_dir = WAVES_OUT_DIR / wave
    manifest = _load_manifest(wave)

    keys = sorted(batches.keys())
    if limit:
        keys = keys[:limit]
    for idx, bid in enumerate(keys, 1):
        items = batches[bid]
        if not force and manifest["batches"].get(bid, {}).get("status") == "done" and all((ALL_SLICED_DIR / s["name"]).is_file() for s in items):
            continue
        res = _generate_one_batch(bid, items, out_dir, force=force)
        if res["status"] == "done":
            manifest["batches"][bid] = {
                "status": "done",
                "attempts": manifest["batches"].get(bid, {}).get("attempts", 0) + 1,
                "metrics": res["metrics"],
            }
            _save_manifest(wave, manifest)
        print(f"[GEN] {bid} ({idx}/{len(keys)}): {res['status']}")


def _qa_compare_sheets_group(group: list[tuple[str, list[dict], Path]]) -> dict[str, dict]:
    parts: list[dict] = []
    expected_lines = []
    idx_global = 0
    for s_idx, (bid, items, cmp_p) in enumerate(group, 1):
        # Send ONLY the KO (right half) crop to prevent left-side JP text from causing false katakana hallucinations
        cmp_im = Image.open(cmp_p).convert("RGB")
        cw, ch = cmp_im.size
        ko_only = cmp_im.crop((cw // 2, 0, cw, ch))
        import io
        buf = io.BytesIO()
        ko_only.save(buf, format="PNG")
        b64 = base64.b64encode(buf.getvalue()).decode("ascii")
        parts.append({"type": "image_url", "image_url": {"url": f"data:image/png;base64,{b64}"}})
        for s in items:
            idx_global += 1
            ko_txt = " | ".join(b["ko"] for b in s["bands"])
            logos = ", ".join(s.get("keep_logos") or []) or "none"
            expected_lines.append(
                f"Sheet{s_idx} ({bid}) | {s['name']} | expected_ko=[{ko_txt}] | keep_logos=[{logos}] | blank_bubble={s.get('has_blank_bubble', False)}"
            )

    prompt = f"""Inspect these {len(group)} KO-translated banner sheets ({idx_global} game banners total, stacked top-to-bottom per sheet).
Expected Korean & rules:
{chr(10).join(expected_lines)}

For EVERY banner listed above:
1. First transcribe the Korean text you ACTUALLY SEE in the image into `observed_ko`.
2. Then mark `verdict: "fail"` ONLY if:
   - Untranslated Japanese characters (hiragana/katakana/kanji) remain outside `keep_logos`.
   - Pay extra attention to small top ribbons and bottom subtitles for partial katakana bleed-through (e.g. '비전ズ' instead of '비전즈', '퀘ス트' instead of '퀘스트'); mark any such hybrid syllable as fail.
   - Korean text has broken/garbled jamo (e.g. standalone ㅋ/ㅎ) or missing lines compared to `expected_ko`.
   - Blank speech bubbles were filled with text, or characters/icons are badly corrupted.
Minor spacing or natural phrasing differences are PASS.

Return JSON: {{"results": [{{"name": "<file>", "observed_ko": "...", "verdict": "pass|fail", "reason": "short reason if fail else ok"}}]}}"""

    parts.append({"type": "text", "text": prompt})
    res = _keyrouter_call(parts)
    return {r["name"]: r for r in res.get("results", [])}


def cmd_stage_qa_and_repair(wave: str, limit: int | None = None, do_repair: bool = True) -> dict:
    batches_path = WAVES_SPEC_DIR / f"{wave}_batches.json"
    batches: dict[str, list[dict]] = json.loads(batches_path.read_text(encoding="utf-8"))
    out_dir = WAVES_OUT_DIR / wave
    manifest = _load_manifest(wave)

    keys = sorted(batches.keys())
    if limit:
        keys = keys[:limit]

    to_check: list[tuple[str, list[dict], Path]] = []
    for bid in keys:
        cmp_p = out_dir / f"{bid}_compare.png"
        if cmp_p.is_file():
            to_check.append((bid, batches[bid], cmp_p))

    fails: list[tuple[dict, str]] = []
    for gi in range(0, len(to_check), 3):
        group = to_check[gi : gi + 3]
        qa_map = _qa_compare_sheets_group(group)
        for bid, items, _ in group:
            metrics = manifest["batches"].get(bid, {}).get("metrics", {})
            for s in items:
                name = s["name"]
                m = metrics.get(name, {})
                vlm = qa_map.get(name, {"verdict": "fail", "reason": "missing_qa_row"})
                reasons = []
                if m.get("untranslated_band"):
                    reasons.append("deterministic_untranslated_band")
                if m.get("layout_drift"):
                    reasons.append("deterministic_layout_drift")
                if vlm.get("verdict") != "pass":
                    reasons.append(vlm.get("reason", "vlm_fail"))

                verdict = "fail" if reasons else "pass"
                manifest["qa"][name] = {"verdict": verdict, "reason": "; ".join(reasons) if reasons else "ok"}
                if verdict == "fail":
                    fails.append((s, "; ".join(reasons)))
            print(f"[QA] {bid}: fail_so_far={len(fails)}")
        _save_manifest(wave, manifest)

    repaired_ok = 0
    if do_repair and fails:
        repair_batches: dict[str, list[dict]] = {}
        pref = WAVE_PREFIX[wave]
        for i in range(0, len(fails), 3):
            rbid = f"{pref}_fix_{i // 3 + 1:03d}"
            chunk = []
            for spec, reason in fails[i : i + 3]:
                s2 = json.loads(json.dumps(spec))
                s2["style_note"] = (
                    f"CRITICAL FIX ({reason}): Erase ALL Japanese text in the translate bands and render crisp, legible Korean ONLY. "
                    + s2.get("style_note", "")
                )
                chunk.append(s2)
            repair_batches[rbid] = chunk
        _atomic_write_json(WAVES_SPEC_DIR / f"{wave}_repair_batches.json", repair_batches)

        repaired_check: list[tuple[str, list[dict], Path, dict]] = []
        for rbid, items in repair_batches.items():
            res = _generate_one_batch(rbid, items, out_dir, force=True)
            repaired_check.append((rbid, items, out_dir / f"{rbid}_compare.png", res["metrics"]))

        for gi in range(0, len(repaired_check), 3):
            grp = repaired_check[gi : gi + 3]
            qa_map = _qa_compare_sheets_group([(b, it, p) for b, it, p, _ in grp])
            for rbid, items, _, rmetrics in grp:
                for s in items:
                    name = s["name"]
                    m = rmetrics.get(name, {})
                    vlm = qa_map.get(name, {"verdict": "fail", "reason": "missing_qa_row"})
                    reasons = []
                    if m.get("untranslated_band"):
                        reasons.append("deterministic_untranslated_band")
                    if m.get("layout_drift"):
                        reasons.append("deterministic_layout_drift")
                    if vlm.get("verdict") != "pass":
                        reasons.append(vlm.get("reason", "vlm_fail"))
                    verdict = "fail" if reasons else "pass"
                    if verdict == "pass":
                        repaired_ok += 1
                    manifest["qa"][name] = {"verdict": verdict, "reason": "; ".join(reasons) if reasons else "repaired_ok"}
                print(f"[REPAIR] {rbid}: done (repaired_ok={repaired_ok})")
            _save_manifest(wave, manifest)

    final_fails = {k: v["reason"] for k, v in manifest["qa"].items() if v.get("verdict") != "pass"}
    total_checked = len(manifest["qa"])
    report = {
        "wave": wave,
        "checked": total_checked,
        "passed": total_checked - len(final_fails),
        "repaired_ok": repaired_ok,
        "remaining_fails": final_fails,
    }
    _atomic_write_json(out_dir / f"{wave}_qa_report.json", report)
    print(f"[REPORT] {wave}: {report['passed']}/{report['checked']} passed, {len(final_fails)} remaining fails")
    return report


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--init-waves", action="store_true")
    ap.add_argument("--wave", choices=WAVE_ORDER, default=None)
    ap.add_argument("--stage", choices=("spec", "generate", "qa", "all"), default="all")
    ap.add_argument("--limit", type=int, default=None)
    ap.add_argument("--force", action="store_true")
    ap.add_argument("--no-repair", action="store_true")
    ap.add_argument("--model", default=DEFAULT_ROUTER_MODEL, help="Keyrouter model alias (default: gemini-flash)")
    ap.add_argument("--img-model", default=DEFAULT_IMG_MODEL, choices=("nano2.1", "nano2", "nano-pro"), help="gflow image model (default: nano2.1)")
    args = ap.parse_args()

    global ACTIVE_MODEL, ACTIVE_IMG_MODEL
    ACTIVE_MODEL = args.model
    ACTIVE_IMG_MODEL = args.img_model

    if args.init_waves:
        cmd_init_waves()
        return 0
    if not args.wave:
        ap.error("--wave is required unless --init-waves is set")

    if args.stage in ("spec", "all"):
        cmd_stage_spec(args.wave, limit=args.limit)
    if args.stage in ("generate", "all"):
        cmd_stage_generate(args.wave, limit=args.limit, force=args.force)
    if args.stage in ("qa", "all"):
        cmd_stage_qa_and_repair(args.wave, limit=args.limit, do_repair=not args.no_repair)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
