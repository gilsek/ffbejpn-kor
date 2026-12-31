#!/usr/bin/env python3
"""Compile Area 750 (용기사의 숙명 / 竜騎士の宿命) Part 1 scenes (Stages 1-4).

Scenes compiled (under build/out/story_reconstruct/750/):
  - 397500101.cpk (St1 흔들리는 봉인: 29750100 sm00, BGM 400302, 18 dlgs, + c750p1_title.png)
  - 397500102.cpk (St1 듀크의 각오: 29750100 sm01, BGM 400302 -> 400107, 10 dlgs, EN continuation)
  - 397500103.cpk (St1 용의 마을로: 29750100 sm01, BGM 400302, 7 dlgs, + c750p1_dshd.png)
  - 397500201.cpk (St2 신기한 소년: 29750100 sm02, BGM 400318, 19 dlgs, + c750p1_chlie.png)
  - 397500202.cpk (St2 소년의 인도: 29750100 sm03, BGM 400318, 19 dlgs)
  - 397500301.cpk (St3 용기사의 중책: 550220100 sm01, BGM 400209, 20 dlgs)
  - 397500302.cpk (St3 듀크의 초조: 111010200 sm66, BGM 400302, 14 dlgs)
  - 397500401.cpk (St4 류난의 경고: 29750100 sm04, BGM 400303, 11 dlgs)
  - 397500402.cpk (St4 미스테아의 훈계: 29750100 sm05, BGM 400316, 24 dlgs)

Usage:
  PYTHONIOENCODING=utf-8 python -I -X utf8 build/make_750_part1_cpks.py
"""
from __future__ import annotations

import argparse
import io
import json
import re
import sys
from pathlib import Path
from typing import Any

import cv2
import numpy as np
from PIL import Image, ImageDraw, ImageFilter, ImageFont

ROOT = Path(__file__).resolve().parents[1]
MAIN_ROOT = Path(r"C:\Users\USER\Documents\Projects\exvius-offline-ko")
JP_PACK = Path(r"D:\Downloads\ffbejpdata\ffbejpdata")

for _p in (
    ROOT / "tools",
    ROOT / "tools" / "vendor",
    MAIN_ROOT / "tools" / "vendor",
    ROOT / "build",
    ROOT / "build" / "engine_overlay",
):
    if _p.is_dir() and str(_p) not in sys.path:
        sys.path.insert(0, str(_p))

from cricodecs import cpk  # noqa: E402
import event_bin_compiler as ebc  # noqa: E402
try:
    import video_scene_tracker as vst  # noqa: E402
except ImportError:  # (C-2) QA-only module excluded from release
    class _MissingVst:
        def __getattr__(self, name: str):
            raise ImportError("(C-2) tools/video_scene_tracker.py required")

    vst = _MissingVst()  # type: ignore[assignment]

DIALOGUES_DIR = ROOT / "translations" / "story-reconstruct"
OUT_DIR = ROOT / "build" / "out" / "story_reconstruct" / "750"
MAP_297501_CPK = OUT_DIR / "29750100.cpk"
MAP_502201_CPK = JP_PACK / "550220100.cpk"
MAP_211102_CPK = JP_PACK / "111010200.cpk"
JP_VIDEO = OUT_DIR / "videos" / "jp_full_LTU_4hCw9tE.mp4"

# Clean CriWare templates (Sorted=1, CpkMode=2, Align=8)
TEMPLATE_3FILE = JP_PACK / "737060701.cpk"  # 0 PNG slots
TEMPLATE_4FILE = JP_PACK / "111010101.cpk"  # 1 PNG slot (16-char filename)

# Unique CCTextureCache-safe PNG filenames (<= 16 chars, prefix c750p1_)
FN_TITLE = "c750p1_title.png"  # 640x96 Korean title banner '용기사의 숙명' (397500101)
FN_DSHD = "c750p1_dshd.png"    # 232x232 swooping dragon shadow overlay (397500103)
FN_CHLIE = "c750p1_chlie.png"  # Native unit sheet, Charie unconscious in 397500201
FN_DRAGON = "c750p1_drgn.png"  # Flying row plus the two battle poses for 397500102

# Native NPC IDs (verified against npc1.cpk)
NPC_DUKE = 100008400
NPC_MYSTEA = 100008500
NPC_OLIF = 100008600
NPC_CHARIE = 100008700
NPC_RYUNAN = 100008800

# Dragon's Village native villagers (verified visually against npc1.cpk & 5502201*)
NPC_VM_GREY = 200105000     # Blonde man in silver/grey outfit
NPC_VM_GREEN = 200105020    # Teal-haired man in green tunic
NPC_VW_BLONDE = 200105110   # Blonde ponytail woman in blue top + white skirt
NPC_VW_BLUE = 200105120     # Blue-haired woman in teal top + green skirt

# JP reference video geometry (jp_full_LTU_4hCw9tE.mp4, 1280x720 @ 60fps)
CROP_X0, CROP_X1 = 438, 842
VID_SCALE = 0.63125
WORLD_W, WORLD_H = 640.0, 1136.0
ACTOR_SCALE = 1.86

TITLE_FONT_CANDIDATES = (
    Path(r"C:\Windows\Fonts\NotoSerifKR-VF.ttf"),
    Path(r"C:\Windows\Fonts\batang.ttc"),
    Path(r"C:\Windows\Fonts\malgunbd.ttf"),
)

_JP_CHAR_RE = re.compile(r"[\u3040-\u309f\u30a0-\u30ff\u4e00-\u9fff]")
_NAME_TAG_RE = re.compile(r"<name=(\d+)>", re.IGNORECASE)


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def _png_bytes(rgba: np.ndarray) -> bytes:
    buf = io.BytesIO()
    Image.fromarray(rgba, mode="RGBA").save(buf, format="PNG")
    return buf.getvalue()


def _npc(
    name: str,
    eid: int,
    npc_id: int,
    pos: tuple[int, int],
    facing: str = "down",
    size: tuple[int, int] = (58, 58),
    visible: bool = True,
    layer: int = 2,
    anime_setting: int = 0,
) -> dict[str, Any]:
    d: dict[str, Any] = {
        "name": name,
        "event_id": eid,
        "npc_id": npc_id,
        "pos": pos,
        "size": size,
        "dir": facing,
        "visible": visible,
        "scale": 186,
        "layer": layer,
    }
    if anime_setting:
        d["anime_setting"] = anime_setting
    return d


def _obj(
    name: str,
    eid: int,
    image_id: int,
    pos: tuple[int, int],
    size: tuple[int, int] = (58, 58),
    visible: bool = True,
    layer: int = 2,
    scale: int = 186,
    revers: int = 0,
) -> dict[str, Any]:
    d: dict[str, Any] = {
        "name": name,
        "event_id": eid,
        "image_id": image_id,
        "image_x": 0,
        "image_y": 0,
        "size": size,
        "pos": pos,
        "dir": "down",
        "visible": visible,
        "scale": scale,
        "layer": layer,
    }
    if revers:
        d["revers"] = revers
    return d


def load_en_supplement() -> dict[str, dict[str, Any]]:
    """Compile native speaker tags, keeping the EN sample times separate from the JP index."""
    ids = {"duke": NPC_DUKE, "mystea": NPC_MYSTEA, "olif": NPC_OLIF, "charie": NPC_CHARIE}
    source = json.loads((DIALOGUES_DIR / "750_en_supplement.json").read_text(encoding="utf-8"))
    out = {}
    for scene in source["scenes"]:
        key = str(scene["scene_id"])
        if key in out:
            raise ValueError(f"Repeated EN scene {key}")
        cursor, end = scene["video_window"]
        for i, row in enumerate(scene["dialogue"], 210001):
            if row["row_id"] != str(i) or not cursor <= row["t_start"] <= row["reference_sec"] <= row["t_end"] <= end:
                raise ValueError(f"Invalid row order or video timestamp in {key} at {i}")
            cursor = row["t_end"]
            npc = ids[row["speaker_actor"]]
            text = row["ko"].replace("\n", "<br>")
            row["ko_event_text"] = f"<name_npc={npc}><br>{text}<wait={row['wait']}>"
        out[key] = scene
    return out


def load_part1_dialogues() -> dict[str, dict[str, Any]]:
    out: dict[str, dict[str, Any]] = {}
    for fn in ("750_s1_s2_dialogues.json", "750_s3_s4_dialogues.json"):
        raw = json.loads((DIALOGUES_DIR / fn).read_text(encoding="utf-8"))
        for s in raw["scenes"]:
            out[str(s["scene_id"])] = s
    continuation = load_en_supplement()["397500102"]
    if continuation["dialogue"][0]["ko_event_text"] != out["397500102"]["dialogue"][0]["ko_event_text"]:
        raise ValueError("The shared opening line of Duke's Resolution must match the JP translation")
    out["397500102"] = continuation
    return out


def _dmap(scene_json: dict[str, Any]) -> dict[str, dict[str, Any]]:
    return {str(r["row_id"]): r for r in scene_json["dialogue"]}


def _tellers(scene_json: dict[str, Any]) -> dict[int, str]:
    used: dict[int, str] = {}
    ev_t = scene_json.get("event_teller") or {}
    for k, v in ev_t.items():
        lbl = v["ko"] if isinstance(v, dict) else str(v)
        if _JP_CHAR_RE.search(lbl):
            raise ValueError(f"Japanese char in teller {k}: {lbl!r}")
        used[int(k)] = lbl
    for row in scene_json["dialogue"]:
        ev_txt = str(row["ko_event_text"])
        for m in _NAME_TAG_RE.finditer(ev_txt):
            tid = int(m.group(1))
            if tid not in used:
                used[tid] = str(row["teller_ko"])
    return used


def _say(dmap: dict[str, dict[str, Any]], row_id: str) -> dict[str, Any]:
    row = dmap[row_id]
    txt = ebc.sanitize_ko_text(str(row["ko_event_text"]))
    if _JP_CHAR_RE.search(txt):
        raise ValueError(f"Japanese character found in {row_id}: {txt!r}")
    return {"say": txt, "text_id": int(row_id)}


# ---------------------------------------------------------------------------
# Custom PNG builders (deterministic from JP video & 29750100.cpk)
# ---------------------------------------------------------------------------

def render_title_750_ko_bytes(title: str = "용기사의 숙명") -> bytes:
    """Render 640x96 white-to-lavender-indigo serif Korean banner matching JP town1.cpk/eventname_750.png."""
    w, h, s = 640, 96, 2
    sw, sh = w * s, h * s
    font_path = next((p for p in TITLE_FONT_CANDIDATES if p.is_file()), None)
    if font_path is None:
        raise FileNotFoundError("No Korean TTF font found for title rendering")
    font = ImageFont.truetype(str(font_path), 62 * s)
    try:
        font.set_variation_by_name("Black")
    except Exception:
        try:
            font.set_variation_by_axes([900])
        except Exception:
            pass

    mask_img = Image.new("L", (sw, sh), 0)
    draw = ImageDraw.Draw(mask_img)
    advances = []
    for ch in title:
        bb = draw.textbbox((0, 0), ch, font=font)
        w_ch = int(14 * s) if ch == " " else (bb[2] - bb[0])
        advances.append((ch, w_ch, bb))
    tracking = int(3 * s)
    total_w = sum(a[1] for a in advances) + tracking * (len(advances) - 1)
    full_bb = draw.textbbox((0, 0), title, font=font)
    text_h = full_bb[3] - full_bb[1]
    cx = (sw - total_w) // 2
    base_y = (sh - text_h) // 2 - full_bb[1] - int(2 * s)
    for ch, w_ch, bb in advances:
        if ch != " ":
            draw.text((cx - bb[0], base_y), ch, font=font, fill=255)
        cx += w_ch + tracking

    mask_bold = mask_img.filter(ImageFilter.MaxFilter(3))
    m = np.array(mask_bold, dtype=np.float32) / 255.0

    # Soft dark outer glow/shadow
    outer_dil = mask_bold.filter(ImageFilter.MaxFilter(19))
    shadow_a = np.array(outer_dil.filter(ImageFilter.GaussianBlur(9)), dtype=np.float32) / 255.0
    shadow_layer = np.zeros((sh, sw, 4), dtype=np.float32)
    shadow_layer[:, :, :3] = [14.0, 10.0, 22.0]
    shadow_layer[:, :, 3] = np.clip(shadow_a * 0.92, 0.0, 1.0) * 255.0

    # Rich espresso/bronze double outline matching eventname_750.png
    rim_outer = np.array(mask_bold.filter(ImageFilter.MaxFilter(15)).filter(ImageFilter.GaussianBlur(0.8)), dtype=np.float32) / 255.0
    rim_warm = np.array(mask_bold.filter(ImageFilter.MaxFilter(11)).filter(ImageFilter.GaussianBlur(0.6)), dtype=np.float32) / 255.0
    rim_inner = np.array(mask_bold.filter(ImageFilter.MaxFilter(7)).filter(ImageFilter.GaussianBlur(0.5)), dtype=np.float32) / 255.0

    ys = np.where(m > 0.1)[0]
    y0, y1 = int(ys.min()), int(ys.max())
    t = np.clip((np.arange(sh, dtype=np.float32)[:, None] - y0) / max(1, y1 - y0), 0.0, 1.0)
    stops = np.array([0.0, 0.24, 0.52, 0.78, 1.0], dtype=np.float32)
    cols = np.array([
        [255, 255, 255],
        [232, 224, 255],
        [168, 156, 232],
        [118, 106, 206],
        [92,  82,  182],
    ], dtype=np.float32)
    grad = np.zeros((sh, sw, 3), dtype=np.float32)
    for c in range(3):
        grad[:, :, c] = np.interp(t[:, 0], stops, cols[:, c])[:, None]

    eroded_up = np.zeros_like(m)
    eroded_up[4:, :] = m[:-4, :]
    top_bevel = np.clip(m - eroded_up, 0.0, 1.0)
    eroded_dn = np.zeros_like(m)
    eroded_dn[:-4, :] = m[4:, :]
    bot_bevel = np.clip(m - eroded_dn, 0.0, 1.0)
    fill_rgb = np.clip(grad + top_bevel[:, :, None] * 48.0 - bot_bevel[:, :, None] * 36.0, 0, 255)

    def _over(bg: np.ndarray, fg: np.ndarray) -> np.ndarray:
        fa = fg[:, :, 3:4] / 255.0
        ba = bg[:, :, 3:4] / 255.0
        oa = fa + ba * (1.0 - fa)
        safe_oa = np.where(oa > 1e-6, oa, 1.0)
        orgb = (fg[:, :, :3] * fa + bg[:, :, :3] * ba * (1.0 - fa)) / safe_oa
        return np.concatenate([orgb, oa * 255.0], axis=2)

    layer_outer = np.zeros((sh, sw, 4), dtype=np.float32)
    layer_outer[:, :, :3] = [44.0, 18.0, 10.0]
    layer_outer[:, :, 3] = rim_outer * 255.0

    layer_warm = np.zeros((sh, sw, 4), dtype=np.float32)
    layer_warm[:, :, :3] = [148.0, 82.0, 44.0]
    layer_warm[:, :, 3] = rim_warm * 230.0

    layer_inner = np.zeros((sh, sw, 4), dtype=np.float32)
    layer_inner[:, :, :3] = [52.0, 24.0, 14.0]
    layer_inner[:, :, 3] = rim_inner * 255.0

    fill_layer = np.zeros((sh, sw, 4), dtype=np.float32)
    fill_layer[:, :, :3] = fill_rgb
    fill_layer[:, :, 3] = m * 255.0

    comp = _over(shadow_layer, layer_outer)
    comp = _over(comp, layer_warm)
    comp = _over(comp, layer_inner)
    comp = _over(comp, fill_layer)
    out_img = Image.fromarray(np.clip(comp, 0, 255).astype(np.uint8), mode="RGBA").resize((w, h), Image.LANCZOS)
    buf = io.BytesIO()
    out_img.save(buf, format="PNG")
    return buf.getvalue()


def extract_custom_sprites() -> dict[str, bytes]:
    """Use the original Charie frame and extract the moving shadow from the JP recording."""
    cap = cv2.VideoCapture(str(JP_VIDEO))
    if not cap.isOpened():
        raise FileNotFoundError(f"JP reference video not found: {JP_VIDEO}")
    fps = float(cap.get(cv2.CAP_PROP_FPS) or 60.0)

    def _frame(t_sec: float) -> np.ndarray:
        cap.set(cv2.CAP_PROP_POS_FRAMES, int(round(float(t_sec) * fps)))
        ok, raw = cap.read()
        if not ok:
            raise RuntimeError(f"Failed to read video frame at t={t_sec}s")
        return raw[:, CROP_X0:CROP_X1]

    # Unit CGG frame 20, first cell. Keep the original pixels and let the event select the frame.
    sheet = "unit_anime_100011103.png"
    pose = vst.extract_cpk_files(JP_PACK / "unit5.cpk", {sheet})[sheet]

    # 2. c750p1_dshd.png (232x232): Giant swooping dragon shadow from 397500103 @ 406.50s minus 405.00s
    fr_clean = _frame(405.0).astype(np.float32)
    fr_shd = _frame(406.50).astype(np.float32)
    # Compute darkening ratio (1 - luma_shd / luma_clean) -> clean shadow opacity
    lum_c = 0.114 * fr_clean[:, :, 0] + 0.587 * fr_clean[:, :, 1] + 0.299 * fr_clean[:, :, 2]
    lum_s = 0.114 * fr_shd[:, :, 0] + 0.587 * fr_shd[:, :, 1] + 0.299 * fr_shd[:, :, 2]
    ratio = np.clip((lum_c - lum_s) / np.maximum(lum_c, 28.0), 0.0, 1.0)
    # Mask out pause button
    ratio[:82, 336:] = 0.0
    shd_roi = ratio[170:710, 0:404]
    shd_rs = cv2.resize(shd_roi, (232, 232), interpolation=cv2.INTER_AREA)
    # Fill interior hole where Duke's bright red armor overlapped the right shoulder of the shadow
    bin_shd = (shd_rs > 0.18).astype(np.uint8) * 255
    k15 = cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (15, 15))
    bin_closed = cv2.morphologyEx(bin_shd, cv2.MORPH_CLOSE, k15)
    shd_contours, _ = cv2.findContours(bin_closed, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
    bin_filled = np.zeros_like(bin_closed)
    cv2.drawContours(bin_filled, shd_contours, -1, 255, thickness=cv2.FILLED)
    hole_mask = (bin_filled > 0) & (shd_rs < 0.42)
    shd_rs = np.where(hole_mask, np.maximum(shd_rs, 0.50), shd_rs)
    # Suppress tiny noise (<0.12) and feather softly
    shd_alpha = np.clip((shd_rs - 0.10) / 0.55, 0.0, 0.68)
    shd_alpha = cv2.GaussianBlur(shd_alpha, (7, 7), 1.8)
    # Taper bottom/top edges gently so there is no hard clipping line
    shd_alpha[:6, :] *= np.linspace(0, 1, 6)[:, None]
    shd_alpha[-6:, :] *= np.linspace(1, 0, 6)[:, None]
    dshd_rgba = np.zeros((232, 232, 4), dtype=np.uint8)
    dshd_rgba[:, :, :3] = 8  # Deep shadow tint
    dshd_rgba[:, :, 3] = np.clip(shd_alpha * 255.0, 0, 185).astype(np.uint8)

    cap.release()
    return {
        FN_TITLE: render_title_750_ko_bytes("용기사의 숙명"),
        FN_CHLIE: pose,
        FN_DSHD: _png_bytes(dshd_rgba),
    }


# ---------------------------------------------------------------------------
# Scene 397500101 — 흔들리는 봉인 (29750100 sm00, BGM 400302, 18 dlgs)
# ---------------------------------------------------------------------------

def build_397500101(scene_json: dict[str, Any], sprites: dict[str, bytes], submaps: list[tuple[int, int, int]]) -> dict[str, Any]:
    dm = _dmap(scene_json)
    return {
        "submaps": submaps,
        "map_id": 0,
        "start_tile": (25, 14),
        "camera": {"pos": (1416, 800)},
        "bgm": "la302_dungeon_forest1.acb",  # 400302
        "fade_in": False,
        "fade_out": {"rgb": (0, 0, 0), "speed": 2, "layer": 3, "hold": 40},
        "letterbox": False,
        "tellers": _tellers(scene_json),
        "extra_resources": [{"id": 1, "name": FN_TITLE}],
        "extra_files": {FN_TITLE: sprites[FN_TITLE]},
        "actors": [
            _npc("duke", 200001, NPC_DUKE, (1278, 502), "left", visible=True),
            _npc("charie", 200002, NPC_CHARIE, (1505, 619), "left", visible=True),
        ],
        "steps": [
            # Keep both pans inside the restored forest (x=277..1738).
            {"fade": "in", "rgb": (0, 0, 0), "speed": 2, "layer": 3, "hold": 40, "sync": False},
            {"camera": {"to_pos": (1191, 800), "speed": 8}, "sync": False},
            {"move": "duke", "to_pos": (1138, 502), "speed": 20, "sync": False},
            {"move": "charie", "to_pos": (1226, 619), "speed": 20, "sync": False},
            {"wait": 180},
            {"dir": "charie", "facing": "up"},
            {"sync": True},
            {"wait": 30},
            {"letterbox": True},
            {"wait": 10},
            # 210001-210002: ??? (Duke left, Charie up)
            _say(dm, "210001"),
            _say(dm, "210002"),
            # 210003: Duke stays left during gap, then turns down right before 210003
            {"wait": 20},
            {"dir": "duke", "facing": "down"},
            {"wait": 5},
            _say(dm, "210003"),
            # 210004: Charie steps left 1 tile (1226->1168) facing left
            {"move": "charie", "to_pos": (1168, 619), "speed": 10},
            {"wait": 10},
            _say(dm, "210004"),
            # 210005-210006: Duke
            _say(dm, "210005"),
            _say(dm, "210006"),
            # 210007: Charie turns up at mid-gap before 210007
            {"wait": 12},
            {"dir": "charie", "facing": "up"},
            {"wait": 12},
            _say(dm, "210007"),
            # 210008-210009
            _say(dm, "210008"),
            _say(dm, "210009"),
            # 210010: Charie turns left angrily
            {"dir": "charie", "facing": "left"},
            {"wait": 10},
            _say(dm, "210010"),
            # 210011: Duke
            _say(dm, "210011"),
            # 210012: Charie turns back up
            {"dir": "charie", "facing": "up"},
            _say(dm, "210012"),
            # 210013-210015
            _say(dm, "210013"),
            _say(dm, "210014"),
            _say(dm, "210015"),
            # 210016-210017: Duke turns left at mid-gap toward deeper forest
            {"wait": 12},
            {"dir": "duke", "facing": "left"},
            {"wait": 12},
            _say(dm, "210016"),
            _say(dm, "210017"),
            # 210018: Duke turns back down right as 210018 starts
            {"wait": 15},
            {"dir": "duke", "facing": "down"},
            {"wait": 5},
            _say(dm, "210018"),
            # JP 232.73..243.60. The title includes its own gold line and fades.
            # Start it during Duke's exit so Charie can keep walking through it.
            {"letterbox": False},
            {"wait": 15},
            {"camera": {"to_pos": (601, 800), "speed": 10}, "sync": False},
            {"wait": 70},
            {"move": "duke", "to_pos": (144, 502), "speed": 20, "sync": False},
            {"wait": 34},
            {"event_title": FN_TITLE, "frames": 60, "sync": False},
            {"wait": 26},
            {"move": "charie", "to_pos": (144, 619), "speed": 20, "sync": False},
            {"wait": 399},
        ],
    }


# ---------------------------------------------------------------------------
# Scene 397500102 — 듀크의 각오 (29750100 sm01, EN recording 559.8..610.8s)
# ---------------------------------------------------------------------------

def _encounter_sheet() -> bytes:
    """Keep the four wing cells contiguous in the template's single PNG slot."""
    dragon = vst._load_plain_cpk_files(JP_PACK / "3050010301.cpk")
    party = vst._load_plain_cpk_files(JP_PACK / "402110301.cpk")
    sheet = Image.new("RGBA", (464, 232))
    for data, box, dest in (
        (dragon["npc900104910.png"], (0, 0, 464, 116), (0, 0)),
        (party["npc100008401.png"], (58, 0, 116, 116), (0, 116)),
        (party["npc100008702.png"], (0, 58, 58, 116), (58, 116)),
    ):
        with Image.open(io.BytesIO(data)) as image:
            if image.width < box[2] or image.height < box[3]:
                raise ValueError("397500102 encounter cell outside native sheet")
            sheet.paste(image.crop(box).convert("RGBA"), dest)
    out = io.BytesIO()
    sheet.save(out, format="PNG")
    return out.getvalue()


def build_397500102(scene_json: dict[str, Any], submaps: list[tuple[int, int, int]]) -> dict[str, Any]:
    dm = _dmap(scene_json)
    dragon = _obj("dragon", 200003, 30001, (466, 525), size=(116, 116), visible=False, layer=3)
    dragon.update(anime_setting=1, anime_pattern=4, anime_frame=20)
    spear = _obj("duke_ready", 200004, 30001, (524, 1081), size=(58, 116), visible=False)
    spear.update(image_y=116)
    dance = _obj("charie_ready", 200005, 30001, (465, 1253), visible=False)
    dance.update(image_x=58, image_y=116)
    return {
        "submaps": submaps,
        "map_id": 1,
        "start_tile": (9, 37),
        "camera": {"pos": (552, 2159)},
        "extra_resources": [{"id": 30001, "name": FN_DRAGON}],
        "extra_files": {FN_DRAGON: _encounter_sheet()},
        "bgm": "la302_dungeon_forest1.acb",  # 400302
        "fade_in": False,
        "fade_out": {"rgb": (0, 0, 0), "speed": 2, "layer": 3, "hold": 40},
        "letterbox": False,
        "tellers": _tellers(scene_json),
        "actors": [
            _npc("duke", 200001, NPC_DUKE, (350, 1775), "right", visible=True),
            _npc("charie", 200002, NPC_CHARIE, (176, 1833), "right", visible=True),
            dragon, spear, dance,
        ],
        "steps": [
            # EN 559.8..566.5: the camera is already panning when they turn north.
            {"fade": "in", "rgb": (0, 0, 0), "speed": 4, "layer": 3, "hold": 0, "sync": False},
            {"camera": {"to_pos": (552, 1301), "speed": 22}, "sync": False},
            {"move": "duke", "to_pos": (524, 1775), "speed": 20, "sync": False},
            {"move": "charie", "to_pos": (465, 1833), "speed": 20, "sync": False},
            {"wait": 88},
            {"move": "duke", "to_pos": (524, 1189), "speed": 20, "sync": False},
            {"wait": 58},
            {"move": "charie", "to_pos": (465, 1311), "speed": 20, "sync": False},
            {"wait": 68},
            {"letterbox": True},
            _say(dm, "210001"),
            {"sync": True},
            _say(dm, "210002"),
            {"dir": "duke", "facing": "left"},
            _say(dm, "210003"),
            _say(dm, "210004"),
            _say(dm, "210005"),
            _say(dm, "210006"),
            {"dir": "duke", "facing": "down"},
            {"wait": 48},
            _say(dm, "210007"),
            {"bgm_fadeout": 70},
            {"show": "dragon"},
            {"move": "dragon", "to_pos": (466, 872), "speed": 30, "face_dir": False},
            {"wait": 34},
            _say(dm, "210008"),
            {"bgm": "la107_event_emergency.acb", "fade": 0},
            {"dir": "duke", "facing": "up"},
            {"wait": 18},
            _say(dm, "210009"),
            {"move": "dragon", "to_pos": (466, 930), "speed": 10, "face_dir": False},
            {"wait": 32},
            _say(dm, "210010"),
            {"letterbox": False},
            {"wait": 28},
            {"swap_pose": ("duke", "duke_ready")},
            {"wait": 16},
            {"move": "charie", "to_pos": (465, 1253), "speed": 15},
            {"swap_pose": ("charie", "charie_ready")},
            {"wait": 90},
        ],
    }


# ---------------------------------------------------------------------------
# Scene 397500103 — 용의 마을로 (29750100 sm01, BGM 400302, 7 dlgs, + dragon shadow)
# ---------------------------------------------------------------------------

def build_397500103(scene_json: dict[str, Any], sprites: dict[str, bytes], submaps: list[tuple[int, int, int]]) -> dict[str, Any]:
    dm = _dmap(scene_json)
    return {
        "submaps": submaps,
        "map_id": 1,
        "start_tile": (9, 20),
        "camera": {"pos": (552, 1198)},
        "bgm": "la302_dungeon_forest1.acb",  # 400302
        "fade_in": {"rgb": (0, 0, 0), "speed": 2, "layer": 3, "hold": 40},
        "fade_out": {"rgb": (0, 0, 0), "speed": 2, "layer": 3, "hold": 40},
        "letterbox": False,
        "tellers": _tellers(scene_json),
        "extra_resources": [{"id": 1, "name": FN_DSHD}],
        "extra_files": {FN_DSHD: sprites[FN_DSHD]},
        "actors": [
            _npc("duke", 200001, NPC_DUKE, (524, 1074), "up", visible=True),
            # Giant swooping dragon shadow (232x232 @ scale=275 -> ~638 world px wide, layer=3 overhead)
            _obj("dshd", 200002, 1, (232, 1820), size=(232, 232), visible=False, layer=3, scale=275),
        ],
        "steps": [
            # Duke holds up until ~405.5s, glances down right as giant dragon shadow swoops UP (406.15..406.85s), then looks up
            {"wait": 140},
            {"dir": "duke", "facing": "down"},
            {"wait": 15},
            {"show": "dshd"},
            {"move": "dshd", "to_pos": (232, 160), "speed": 250, "animate": False, "face_dir": False, "sync": False},
            {"wait": 45},
            {"dir": "duke", "facing": "up"},
            {"sync": True},
            {"hide": "dshd"},
            {"wait": 140},
            {"letterbox": True},
            {"wait": 15},
            # 210001-210002: Duke looking up after dragon
            _say(dm, "210001"),
            _say(dm, "210002"),
            # 210003: Duke notices Charie is gone -> '!' emote (415.5..416.6s)
            {"emote": "duke", "kind": "exclamation", "frames": 68, "sync": False},
            _say(dm, "210003"),
            # Gap 3->4 (418.1..419.5s): Duke looks around in all directions searching for Charie (up -> down -> right -> left)
            {"wait": 20},
            {"dir": "duke", "facing": "down"},
            {"wait": 25},
            {"dir": "duke", "facing": "right"},
            {"wait": 20},
            {"dir": "duke", "facing": "left"},
            {"wait": 25},
            _say(dm, "210004"),
            # Gap 4->5 (424.0..428.5s): Duke runs UP trail (speed=28); camera starts panning UP after 40f (speed=35)
            {"wait": 15},
            {"move": "duke", "to_pos": (524, 616), "speed": 28, "sync": False},
            {"wait": 40},
            {"camera": {"to_pos": (552, 799), "speed": 35}, "sync": False},
            {"sync": True},
            {"dir": "duke", "facing": "left"},
            {"wait": 20},
            # 210005-210007
            _say(dm, "210005"),
            _say(dm, "210006"),
            _say(dm, "210007"),
            # Duke pauses briefly after letterbox closes, then turns down and walks down as scene fades out
            {"letterbox": False},
            {"wait": 55},
            {"move": "duke", "to_pos": (524, 920), "speed": 18, "sync": False},
            {"wait": 45},
        ],
    }


# ---------------------------------------------------------------------------
# Scene 397500201 — 신기한 소년 (29750100 sm02, BGM 400318, 19 dlgs, + Charie lying)
# ---------------------------------------------------------------------------

def build_397500201(scene_json: dict[str, Any], sprites: dict[str, bytes], submaps: list[tuple[int, int, int]]) -> dict[str, Any]:
    dm = _dmap(scene_json)
    return {
        "submaps": submaps,
        "map_id": 2,
        "start_tile": (9, 14),
        "camera": {"pos": (552, 800)},
        "bgm": "la318_dungeon_barren1.acb",  # 400318
        "fade_in": {"rgb": (0, 0, 0), "speed": 2, "layer": 3, "hold": 40},
        "fade_out": {"rgb": (0, 0, 0), "speed": 2, "layer": 3, "hold": 40},
        "letterbox": False,
        "tellers": _tellers(scene_json),
        "extra_resources": [{"id": 1, "name": FN_CHLIE}],
        "extra_files": {FN_CHLIE: sprites[FN_CHLIE]},
        "actors": [
            dict(_obj("chlie", 200001, 1, (411, 497), size=(72, 72), scale=146), image_x=72),
            _npc("charie", 200002, NPC_CHARIE, (407, 502), "right", visible=False),
            _npc("ryunan", 200003, NPC_RYUNAN, (581, 386), "right", visible=True),
        ],
        "steps": [
            # Opening hold on unconscious Charie + Ryunan standing upper-right facing right (464..467.5s)
            {"wait": 180},
            {"letterbox": True},
            {"wait": 15},
            # 210001: Charie wakes up -> stands up + '!' emote (468.5..470.0s); Ryunan still facing right until after 210001
            {"swap_pose": ("chlie", "charie")},
            {"wait": 15},
            {"emote": "charie", "kind": "exclamation", "frames": 75, "sync": False},
            _say(dm, "210001"),
            # Ryunan turns left (471.5s), walks down then left to stand beside Charie (581,386 -> 581,502 -> 524,502)
            {"wait": 10},
            {"dir": "ryunan", "facing": "left"},
            {"wait": 20},
            {"move": "ryunan", "to_pos": (581, 502), "speed": 15},
            {"move": "ryunan", "to_pos": (524, 502), "speed": 15},
            {"wait": 10},
            # 210002-210014: Charie (right) & Ryunan (left) converse
            _say(dm, "210002"),
            _say(dm, "210003"),
            _say(dm, "210004"),
            _say(dm, "210005"),
            _say(dm, "210006"),
            _say(dm, "210007"),
            _say(dm, "210008"),
            _say(dm, "210009"),
            _say(dm, "210010"),
            _say(dm, "210011"),
            _say(dm, "210012"),
            _say(dm, "210013"),
            _say(dm, "210014"),
            # Before 210015: Charie steps down 1 tile (407,502 -> 407,560) facing down
            {"move": "charie", "to_pos": (407, 560), "speed": 12},
            {"wait": 15},
            _say(dm, "210015"),
            _say(dm, "210016"),
            # 210017: Charie turns right at mid-gap toward Ryunan
            {"wait": 10},
            {"dir": "charie", "facing": "right"},
            {"wait": 10},
            _say(dm, "210017"),
            # Ryunan walks down & right to the path exit (524,502 -> 524,619 -> 639,619), turns left
            {"move": "ryunan", "to_pos": (524, 619), "speed": 18},
            {"move": "ryunan", "to_pos": (639, 619), "speed": 18},
            {"dir": "ryunan", "facing": "left"},
            {"wait": 15},
            _say(dm, "210018"),
            # Charie steps down & right (407,560 -> 407,619 -> 465,619) facing right
            {"move": "charie", "to_pos": (407, 619), "speed": 18},
            {"move": "charie", "to_pos": (465, 619), "speed": 18},
            {"wait": 10},
            _say(dm, "210019"),
            # Both exit right off-screen (557.25s Ryunan starts, 557.9s Charie follows)
            {"letterbox": False},
            {"wait": 10},
            {"move": "ryunan", "to_pos": (960, 619), "speed": 18, "sync": False},
            {"wait": 25},
            {"move": "charie", "to_pos": (960, 619), "speed": 18, "sync": False},
            {"wait": 45},
        ],
    }


# ---------------------------------------------------------------------------
# Scene 397500202 — 소년의 인도 (29750100 sm03, BGM 400318, 19 dlgs)
# ---------------------------------------------------------------------------

def build_397500202(scene_json: dict[str, Any], submaps: list[tuple[int, int, int]]) -> dict[str, Any]:
    dm = _dmap(scene_json)
    return {
        "submaps": submaps,
        "map_id": 3,
        "start_tile": (9, 14),
        "camera": {"pos": (552, 807)},
        "bgm": "la318_dungeon_barren1.acb",  # 400318
        "fade_in": False,
        "fade_out": {"rgb": (0, 0, 0), "speed": 2, "layer": 3, "hold": 40},
        "letterbox": False,
        "tellers": _tellers(scene_json),
        "actors": [
            _npc("ryunan", 200001, NPC_RYUNAN, (465, 515), "down", visible=True),
            _npc("charie", 200002, NPC_CHARIE, (538, 425), "down", visible=True),
        ],
        "steps": [
            # Simultaneous fade-in + camera pan DOWN (807 -> 1340, 4.7s @ speed=19) + Ryunan & Charie walk DOWN;
            # 210001 starts at t=667.88s (+3.66s) while camera & actors finish their last ~1.0s of downward walk
            {"fade": "in", "rgb": (0, 0, 0), "speed": 2, "layer": 3, "hold": 40, "sync": False},
            {"camera": {"to_pos": (552, 1340), "speed": 20}, "sync": False},
            {"move": "ryunan", "to_pos": (465, 1100), "speed": 20, "sync": False},
            {"move": "charie", "to_pos": (538, 985), "speed": 20, "sync": False},
            {"wait": 245},
            {"letterbox": True},
            _say(dm, "210001"),
            # Ryunan finishes walking down and turns UP toward Charie before 210002
            {"sync": True},
            {"dir": "ryunan", "facing": "up"},
            _say(dm, "210002"),
            # Charie walks down alongside Ryunan (538,985 -> 538,1100), Ryunan turns right as she arrives
            {"move": "charie", "to_pos": (538, 1100), "speed": 20},
            {"dir": "charie", "facing": "left"},
            {"dir": "ryunan", "facing": "right"},
            {"wait": 30},
            # 210003-210012
            _say(dm, "210003"),
            _say(dm, "210004"),
            _say(dm, "210005"),
            _say(dm, "210006"),
            _say(dm, "210007"),
            _say(dm, "210008"),
            _say(dm, "210009"),
            _say(dm, "210010"),
            _say(dm, "210011"),
            _say(dm, "210012"),
            # Before 210013: Ryunan turns up immediately and walks up 2 tiles (465,1100 -> 465,985); Charie turns up
            {"dir": "ryunan", "facing": "up"},
            {"dir": "charie", "facing": "up"},
            {"move": "ryunan", "to_pos": (465, 985), "speed": 20, "sync": False},
            _say(dm, "210013"),
            {"sync": True},
            # 210014: Ryunan turns down right after 210013 to give Charie parting instructions
            {"dir": "ryunan", "facing": "down"},
            {"wait": 20},
            _say(dm, "210014"),
            # Ryunan pauses ~0.6s then walks UP off-screen (465,985 -> 465,580 @ speed=22)
            {"wait": 35},
            {"move": "ryunan", "to_pos": (465, 580), "speed": 22},
            {"hide": "ryunan"},
            {"wait": 20},
            _say(dm, "210015"),
            # Gap 15->16: Charie walks down (538,1100 -> 538,1275), holds down briefly, turns LEFT; camera pans DOWN during 210016
            {"move": "charie", "to_pos": (538, 1275), "speed": 18},
            {"wait": 25},
            {"dir": "charie", "facing": "left"},
            {"camera": {"to_pos": (552, 1628), "speed": 27}, "sync": False},
            _say(dm, "210016"),
            {"sync": True},
            _say(dm, "210017"),
            # Sweat drop emote on Charie while STILL facing LEFT (740.6..741.7s, blue drop = emote_id 8), then turns down
            {"emote": "charie", "kind": "sweat", "frames": 68},
            {"wait": 18},
            {"dir": "charie", "facing": "down"},
            {"wait": 5},
            _say(dm, "210018"),
            # Charie walks down (538,1275 -> 538,1389) and faces right
            {"move": "charie", "to_pos": (538, 1389), "speed": 20},
            {"dir": "charie", "facing": "right"},
            {"wait": 10},
            _say(dm, "210019"),
            # Ending: pause ~0.55s after letterbox closes, then walk RIGHT (538->654) and DOWN off-screen
            {"letterbox": False},
            {"wait": 35},
            {"move": "charie", "to_pos": (654, 1389), "speed": 20},
            {"move": "charie", "to_pos": (654, 1780), "speed": 22, "sync": False},
            {"wait": 45},
        ],
    }


# ---------------------------------------------------------------------------
# Scene 397500301 — 용기사의 중책 (550220100 sm01, BGM 400209, 20 dlgs)
# ---------------------------------------------------------------------------

def build_397500301(scene_json: dict[str, Any], submaps: list[tuple[int, int, int]]) -> dict[str, Any]:
    dm = _dmap(scene_json)
    return {
        "submaps": submaps,
        "map_id": 1,
        "start_tile": (13, 14),
        "camera": {"pos": (784, 821)},
        "bgm": "la209_la2_a001_town_D.acb",  # 400209
        "fade_in": {"rgb": (0, 0, 0), "speed": 2, "layer": 3, "hold": 40},
        "fade_out": {"rgb": (0, 0, 0), "speed": 2, "layer": 3, "hold": 40},
        "letterbox": False,
        "tellers": _tellers(scene_json),
        "actors": [
            _npc("duke", 200001, NPC_DUKE, (638, 668), "right", visible=True),
            _npc("vw_blonde", 200002, NPC_VW_BLONDE, (754, 697), "left", visible=True),
            _npc("vm_green", 200003, NPC_VM_GREEN, (783, 638), "left", visible=True),
            _npc("vw_blue", 200004, NPC_VW_BLUE, (812, 726), "left", visible=True),
            _npc("vm_grey", 200005, NPC_VM_GREY, (871, 668), "left", visible=True),
            _npc("olif", 200006, NPC_OLIF, (609, 260), "down", visible=False),
            _npc("mystea", 200007, NPC_MYSTEA, (667, 202), "down", visible=False),
        ],
        "steps": [
            {"wait": 115},
            {"letterbox": True},
            {"wait": 10},
            # 210001-210002: Villagers confront Duke
            _say(dm, "210001"),
            _say(dm, "210002"),
            # JP 798..803: the villagers turn to each other as the woman speaks.
            {"wait": 25},
            {"dir": "vm_green", "facing": "down"},
            {"dir": "vw_blue", "facing": "up"},
            {"dir": "vw_blonde", "facing": "down"},
            {"dir": "vm_grey", "facing": "down"},
            _say(dm, "210003"),
            # 210004: vm_grey holds down briefly then turns left (802.4s), then vw_blonde & vm_green turn right at 803.8s
            {"wait": 15},
            {"dir": "vm_grey", "facing": "left"},
            {"wait": 25},
            {"dir": "vw_blonde", "facing": "right"},
            {"dir": "vm_green", "facing": "right"},
            _say(dm, "210004"),
            # 210005: Offscreen ??? (Olif) calls from top of staircase
            _say(dm, "210005"),
            # Everyone turns UP as Olif & Mystea descend stone stairs
            {"dir": "duke", "facing": "up"},
            {"dir": "vw_blonde", "facing": "up"},
            {"dir": "vm_green", "facing": "up"},
            {"dir": "vw_blue", "facing": "up"},
            {"dir": "vm_grey", "facing": "up"},
            {"show": "olif"},
            {"show": "mystea"},
            {"parallel": [
                {"move": "olif", "to_pos": (609, 469), "speed": 18},
                {"move": "mystea", "to_pos": (667, 411), "speed": 18},
            ]},
            {"wait": 15},
            # 210006-210008
            _say(dm, "210006"),
            _say(dm, "210007"),
            _say(dm, "210008"),
            # 210009: Duke turns right first (827.4s) while villagers stay facing UP until 828.8s, then turn left!
            {"dir": "duke", "facing": "right"},
            {"wait": 35},
            {"dir": "vw_blonde", "facing": "left"},
            {"dir": "vm_green", "facing": "left"},
            {"dir": "vw_blue", "facing": "left"},
            {"dir": "vm_grey", "facing": "left"},
            _say(dm, "210009"),
            # 210010-210012
            _say(dm, "210010"),
            _say(dm, "210011"),
            _say(dm, "210012"),
            # Villagers disperse RIGHT off-screen (846.4..849s)
            {"wait": 25},
            {"parallel": [
                {"move": "vm_grey", "to_pos": (1180, 668), "speed": 19},
                {"move": "vw_blue", "to_pos": (1180, 726), "speed": 19},
                {"move": "vm_green", "to_pos": (1180, 638), "speed": 19},
                {"move": "vw_blonde", "to_pos": (1180, 697), "speed": 19},
            ]},
            {"hide": "vm_grey"},
            {"hide": "vw_blue"},
            {"hide": "vm_green"},
            {"hide": "vw_blonde"},
            # Olif & Mystea step down closer to Duke (849.5..851.5s), then Duke turns UP right before 210013
            {"parallel": [
                {"move": "olif", "to_pos": (609, 552), "speed": 16},
                {"move": "mystea", "to_pos": (667, 522), "speed": 16},
            ]},
            {"wait": 20},
            {"dir": "duke", "facing": "up"},
            # 210013-210018
            _say(dm, "210013"),
            _say(dm, "210014"),
            _say(dm, "210015"),
            _say(dm, "210016"),
            _say(dm, "210017"),
            _say(dm, "210018"),
            # 210019-210020: Duke turns right at mid-gap before 210019
            {"wait": 10},
            {"dir": "duke", "facing": "right"},
            {"wait": 10},
            _say(dm, "210019"),
            _say(dm, "210020"),
            # Ending: pause ~1.0s, then Duke exits RIGHT, Olif & Mystea step down then follow RIGHT
            {"letterbox": False},
            {"wait": 60},
            {"move": "duke", "to_pos": (1160, 668), "speed": 16, "sync": False},
            {"wait": 30},
            {"move": "olif", "to_pos": (609, 697), "speed": 18, "sync": False},
            {"wait": 25},
            {"move": "mystea", "to_pos": (667, 668), "speed": 18, "sync": False},
            {"wait": 57},
            {"move": "olif", "to_pos": (1160, 697), "speed": 18, "sync": False},
            {"wait": 26},
            {"move": "mystea", "to_pos": (1160, 668), "speed": 18, "sync": False},
            {"wait": 15},
        ],
    }


# ---------------------------------------------------------------------------
# Scene 397500302 — 듀크의 초조 (111010200 sm66, BGM 400302, 14 dlgs)
# ---------------------------------------------------------------------------

def build_397500302(scene_json: dict[str, Any], submaps: list[tuple[int, int, int]]) -> dict[str, Any]:
    dm = _dmap(scene_json)
    return {
        "submaps": submaps,
        "map_id": 66,
        "start_tile": (52, 10),
        "camera": {"pos": (3046, 588)},
        "bgm": "la302_dungeon_forest1.acb",  # 400302
        "fade_in": False,
        "fade_out": {"rgb": (0, 0, 0), "speed": 2, "layer": 3, "hold": 40},
        "letterbox": False,
        "tellers": _tellers(scene_json),
        "actors": [
            _npc("duke", 200001, NPC_DUKE, (3017, 290), "down", visible=True),
            _npc("olif", 200002, NPC_OLIF, (2959, 145), "down", visible=True),
            _npc("mystea", 200003, NPC_MYSTEA, (3075, 116), "down", visible=True),
        ],
        "steps": [
            # JP 1069..1129: only the two fixed shafts of light hit the clearing.
            # Stop sm66's exploration overlays after the map script starts.
            {"wait": 2},
            {"raw_cmd": {"op": "stop_ssbp", "effect_id": 1102}},
            {"raw_cmd": {"op": "stop_ssbp", "effect_id": 1400}},
            {"fade": "in", "rgb": (0, 0, 0), "speed": 2, "layer": 3, "hold": 30, "sync": False},
            {"move": "duke", "to_pos": (3017, 522), "speed": 18, "sync": False},
            {"move": "olif", "to_pos": (2959, 348), "speed": 18, "sync": False},
            {"move": "mystea", "to_pos": (3075, 348), "speed": 18, "sync": False},
            {"wait": 120},
            {"letterbox": True},
            {"sync": True},
            {"dir": "duke", "facing": "up"},
            {"dir": "mystea", "facing": "left"},
            {"wait": 10},
            # 210001-210002: Olif (down), Mystea already facing left toward Olif
            _say(dm, "210001"),
            _say(dm, "210002"),
            # 210003-210004: Duke (up), Mystea turns down
            {"dir": "mystea", "facing": "down"},
            _say(dm, "210003"),
            _say(dm, "210004"),
            # Duke turns down and walks off-screen SOUTH (1082.8..1084.5s, clears full viewport cleanly)
            {"move": "duke", "to_pos": (3017, 1240), "speed": 20, "sync": False},
            {"wait": 95},
            # 210005: Olif (down)
            _say(dm, "210005"),
            {"sync": True},
            {"hide": "duke"},
            # JP 1090..1093: Mystea faces Olif, then looks after Duke on 210007.
            {"dir": "mystea", "facing": "left"},
            _say(dm, "210006"),
            {"dir": "mystea", "facing": "down"},
            _say(dm, "210007"),
            _say(dm, "210008"),
            _say(dm, "210009"),
            _say(dm, "210010"),
            # JP 1110..1116: Olif turns first, then Mystea turns to answer.
            {"dir": "olif", "facing": "right"},
            _say(dm, "210011"),
            {"dir": "mystea", "facing": "left"},
            _say(dm, "210012"),
            _say(dm, "210013"),
            _say(dm, "210014"),
            {"dir": "olif", "facing": "down"},
            # Both walk SOUTH following Duke as scene fades out
            {"letterbox": False},
            {"wait": 10},
            {"move": "olif", "to_pos": (2959, 760), "speed": 20, "sync": False},
            {"wait": 15},
            {"move": "mystea", "to_pos": (3075, 760), "speed": 20, "sync": False},
            {"wait": 75},
        ],
    }


# ---------------------------------------------------------------------------
# Scene 397500401 — 류난의 경고 (29750100 sm04, BGM 400303, 11 dlgs)
# ---------------------------------------------------------------------------

def build_397500401(scene_json: dict[str, Any], submaps: list[tuple[int, int, int]]) -> dict[str, Any]:
    dm = _dmap(scene_json)
    return {
        "submaps": submaps,
        "map_id": 4,
        "start_tile": (9, 14),
        "camera": {"pos": (552, 800)},
        "bgm": "la303_dungeon_cave1.acb",  # 400303
        "fade_in": {"rgb": (0, 0, 0), "speed": 2, "layer": 3, "hold": 40},
        "fade_out": {"rgb": (0, 0, 0), "speed": 2, "layer": 3, "hold": 40},
        "letterbox": False,
        "tellers": _tellers(scene_json),
        "actors": [
            _npc("duke", 200001, NPC_DUKE, (494, 1020), "up", visible=True),
            _npc("ryunan", 200002, NPC_RYUNAN, (494, 0), "down", visible=False),
            _npc("olif", 200003, NPC_OLIF, (437, 1420), "up", visible=True),
            _npc("mystea", 200004, NPC_MYSTEA, (524, 1420), "up", visible=True),
        ],
        "steps": [
            # Duke walks UP promptly from south (1164.5..1166.8s), then pauses facing down before 210001
            {"wait": 50},
            {"letterbox": True},
            {"move": "duke", "to_pos": (494, 647), "speed": 18},
            {"dir": "duke", "facing": "down"},
            {"wait": 45},
            # 210001-210002: Duke calls back to Olif & Mystea
            _say(dm, "210001"),
            _say(dm, "210002"),
            # 210003: Duke turns right; Ryunan starts high off-screen (y=0, speed=15) entering viewport top at ~1180.5s
            {"dir": "duke", "facing": "right"},
            {"show": "ryunan"},
            {"move": "ryunan", "to_pos": (494, 415), "speed": 15, "sync": False},
            _say(dm, "210003"),
            {"sync": True},
            # 210004: ??? (Ryunan) speaks; Duke gets '!' emote (1183.9..1185.3s) and turns UP
            {"emote": "duke", "kind": "exclamation", "frames": 75, "sync": False},
            {"dir": "duke", "facing": "up"},
            _say(dm, "210004"),
            # 210005: Duke
            _say(dm, "210005"),
            # 210006: Ryunan steps DOWN 1 tile closer (494,415 -> 494,473)
            {"move": "ryunan", "to_pos": (494, 473), "speed": 14, "sync": False},
            _say(dm, "210006"),
            {"sync": True},
            # 210007
            _say(dm, "210007"),
            # 210008: Ryunan holds down briefly in gap, then turns UP right before 210008
            {"wait": 25},
            {"dir": "ryunan", "facing": "up"},
            _say(dm, "210008"),
            # 210009: Ryunan starts running UP 0.75s BEFORE Duke shouts 210009 (matches 1205.82s position!)
            {"move": "ryunan", "to_pos": (494, 80), "speed": 26, "sync": False},
            {"wait": 45},
            _say(dm, "210009"),
            {"sync": True},
            {"hide": "ryunan"},
            # Duke pauses briefly then dashes UP after Ryunan (494,647 -> 494,80 @ speed=38)
            {"wait": 25},
            {"move": "duke", "to_pos": (494, 80), "speed": 38},
            {"hide": "duke"},
            # Olif (left) & Mystea (right) walk UP into chasm clearing from south
            {"parallel": [
                {"move": "olif", "to_pos": (437, 706), "speed": 20},
                {"move": "mystea", "to_pos": (524, 647), "speed": 20},
            ]},
            {"wait": 15},
            # 210010-210011
            _say(dm, "210010"),
            _say(dm, "210011"),
            # Both walk UP after Duke as scene fades out
            {"wait": 45},
            {"move": "mystea", "to_pos": (524, 240), "speed": 20, "sync": False},
            {"wait": 20},
            {"move": "olif", "to_pos": (437, 300), "speed": 20, "sync": False},
            {"wait": 90},
            {"letterbox": False},
        ],
    }


# ---------------------------------------------------------------------------
# Scene 397500402 — 미스테아의 훈계 (29750100 sm05, BGM 400316, 24 dlgs)
# ---------------------------------------------------------------------------

def build_397500402(scene_json: dict[str, Any], submaps: list[tuple[int, int, int]]) -> dict[str, Any]:
    dm = _dmap(scene_json)
    return {
        "submaps": submaps,
        "map_id": 5,
        "start_tile": (9, 14),
        "camera": {"pos": (552, 800)},
        "bgm": "la316_dungeon_snowfield1.acb",  # 400316
        "fade_in": False,
        "fade_out": {"rgb": (0, 0, 0), "speed": 2, "layer": 3, "hold": 40},
        "letterbox": False,
        "tellers": _tellers(scene_json),
        "actors": [
            _npc("duke", 200001, NPC_DUKE, (378, 706), "left", visible=True),
            _npc("olif", 200002, NPC_OLIF, (875, 589), "left", visible=True),
            _npc("mystea", 200003, NPC_MYSTEA, (875, 764), "left", visible=True),
        ],
        "steps": [
            # Simultaneous fade-in + Olif & Mystea walk LEFT in from right edge
            {"fade": "in", "rgb": (0, 0, 0), "speed": 2, "layer": 3, "hold": 30, "sync": False},
            {"wait": 15},
            {"parallel": [
                {"move": "olif", "to_pos": (727, 589), "speed": 20},
                {"move": "mystea", "to_pos": (700, 764), "speed": 20},
            ]},
            {"letterbox": True},
            {"wait": 30},
            # 210001: Olif calls out; Duke still facing left
            _say(dm, "210001"),
            # 210002: Duke turns right at mid-gap
            {"wait": 15},
            {"dir": "duke", "facing": "right"},
            {"wait": 15},
            _say(dm, "210002"),
            # 210003: Mystea steps slightly left (700 -> 672)
            {"move": "mystea", "to_pos": (672, 764), "speed": 15, "sync": False},
            _say(dm, "210003"),
            {"sync": True},
            # 210004-210006
            _say(dm, "210004"),
            _say(dm, "210005"),
            _say(dm, "210006"),
            # 210007: Mystea walks closer to Duke (672 -> 498 @ speed=11) during 210007
            {"move": "mystea", "to_pos": (498, 764), "speed": 11, "sync": False},
            _say(dm, "210007"),
            {"sync": True},
            _say(dm, "210008"),
            # 210009: Duke turns left stubbornly
            {"dir": "duke", "facing": "left"},
            _say(dm, "210009"),
            # 210010..gap10->11: Olif walks DOWN (727,589 -> 727,706) during 210010, then immediately walks LEFT (727 -> 609) in gap
            {"move": "olif", "to_pos": (727, 706), "speed": 18, "sync": False},
            _say(dm, "210010"),
            {"sync": True},
            {"move": "olif", "to_pos": (609, 706), "speed": 15},
            {"wait": 10},
            _say(dm, "210011"),
            # 210012: Duke pauses facing left in gap, then turns right sharply right at 210012
            {"wait": 25},
            {"dir": "duke", "facing": "right"},
            _say(dm, "210012"),
            # 210013: Mystea steps UP 1 tile (498,764 -> 498,706), holds UP briefly, then turns left right at 210013
            {"move": "mystea", "to_pos": (498, 706), "speed": 14},
            {"wait": 25},
            {"dir": "mystea", "facing": "left"},
            _say(dm, "210013"),
            # 210014-210018: Mystea lectures Duke
            _say(dm, "210014"),
            _say(dm, "210015"),
            _say(dm, "210016"),
            _say(dm, "210017"),
            _say(dm, "210018"),
            # Gap 18->19 (1570.0..1574.5s): Mystea immediately walks DOWN (498,706 -> 498,790) then exits LEFT (498 -> 100)
            {"move": "mystea", "to_pos": (498, 790), "speed": 18},
            {"move": "mystea", "to_pos": (100, 790), "speed": 22},
            {"hide": "mystea"},
            {"wait": 20},
            # 210019: Duke turns down dejectedly
            {"dir": "duke", "facing": "down"},
            _say(dm, "210019"),
            # 210020: Olif steps closer left (609,706 -> 494,706)
            {"move": "olif", "to_pos": (494, 706), "speed": 16, "sync": False},
            _say(dm, "210020"),
            {"sync": True},
            # 210021-210023
            _say(dm, "210021"),
            _say(dm, "210022"),
            _say(dm, "210023"),
            # The player uses axis 0 for Y first. Clear Duke's row before
            # turning west, while 210024 is visible (JP 1602-1605).
            {"move": "olif", "to_pos": (100, 790), "axis_order": 0, "speed": 12, "sync": False},
            _say(dm, "210024"),
            {"sync": True},
            {"hide": "olif"},
            # Post-dlg: Duke stands facing down ~1.3s, then turns left and walks LEFT off-screen
            {"letterbox": False},
            {"wait": 80},
            {"dir": "duke", "facing": "left"},
            {"wait": 30},
            {"move": "duke", "to_pos": (180, 706), "speed": 20, "sync": False},
            {"wait": 150},
        ],
    }


# ---------------------------------------------------------------------------
# Roundtrip + TOC Sort + Gate 1 Transition Verifier
# ---------------------------------------------------------------------------

def verify_cpk_roundtrip(
    cpk_path: Path,
    stem: str,
    expected_pngs: list[str],
    expected_submaps: list[tuple[int, int, int]],
    active_map_ids: list[int],
) -> dict[str, Any]:
    ebc.fix_cpk_toc_sort(cpk_path)
    if not ebc.verify_cpk_toc_sorted(cpk_path):
        raise RuntimeError(f"CriWare Sorted=1 TOC check failed: {cpk_path}")
    pack = cpk.Cpk.load_bytes(cpk_path.read_bytes(), encoding="utf-8")
    files = {e.filename: pack.file_bytes(e.toc_index) for e in pack.file_infos()}
    need = {f"{stem}_event.bin", f"{stem}_event_text.txt", f"{stem}_event_teller.txt", *expected_pngs}
    if set(files) != need:
        raise RuntimeError(f"{cpk_path.name}: file set mismatch: got {sorted(files)}, expected {sorted(need)}")

    raw_bin = files[f"{stem}_event.bin"]
    doc = ebc.decompile_event_bin(raw_bin)
    if ebc.compile_event_bin(doc) != raw_bin:
        raise RuntimeError(f"{cpk_path.name}: decompile/compile roundtrip mismatch")

    submaps = [(m["map_id"], m["width"], m["height"]) for m in doc["maps"]]
    if submaps != expected_submaps:
        raise RuntimeError(f"{cpk_path.name}: submaps {submaps} != {expected_submaps}")

    res_by_id = {r["id"]: r["name"] for r in doc["extra_resources"]}
    png_dims = {pfn: Image.open(io.BytesIO(files[pfn])).size for pfn in expected_pngs}

    total_events = 0
    total_cmds = 0
    has_end_scene = False
    for mid in active_map_ids:
        tm = next(m for m in doc["maps"] if m["map_id"] == mid)
        total_events += len(tm["events"])
        for ev in tm["events"]:
            pg = ev["pages"][0]
            if ev["event_type"] == ebc.EVENT_TYPE_OBJECT and "image_id" in pg:
                if pg["dir"] != 0:
                    raise RuntimeError(f"{cpk_path.name}: ev {ev['event_id']} EVENT_TYPE_OBJECT dir={pg['dir']} != 0")
                fn = res_by_id[pg["image_id"]]
                pw, ph = png_dims[fn]
                ix, iy, w, h = pg["image_x"], pg["image_y"], ev["width"], ev["height"]
                if ix < 0 or iy < 0 or ix + w > pw or iy + h > ph:
                    raise RuntimeError(f"{cpk_path.name}: ev {ev['event_id']} rect ({ix},{iy},{w},{h}) exceeds {fn} ({pw},{ph})")
            script = pg["script"]
            if script:
                total_cmds += len(script)
                if script[-1]["op"] == "end_scene":
                    has_end_scene = True
                for c in script:
                    if c["op"] == "bgm_fadeout" and c.get("fade_frames", 0) < 60:
                        raise RuntimeError(f"{cpk_path.name}: bgm_fadeout < 60f: {c}")

    if not has_end_scene:
        raise RuntimeError(f"{cpk_path.name}: no director script ends with end_scene")

    raw_text = files[f"{stem}_event_text.txt"].decode("utf-8")
    if _JP_CHAR_RE.search(raw_text):
        raise RuntimeError(f"{cpk_path.name}: Japanese character found in event_text.txt")
    text_lines = [ln for ln in raw_text.split("\r\n") if ln]
    for line in text_lines:
        if line.count(",") != 1:
            raise RuntimeError(f"{cpk_path.name}: unsafe ASCII comma in text line: {line!r}")

    raw_teller = files[f"{stem}_event_teller.txt"].decode("utf-8")
    if _JP_CHAR_RE.search(raw_teller):
        raise RuntimeError(f"{cpk_path.name}: Japanese character found in event_teller.txt")

    try:
        import qa_story_gate1 as gate1
    except ImportError as exc:
        raise ImportError("(C-2) tools/qa_story_gate1.py required") from exc
    trans_flags, trans_checked = gate1._check_scene_transitions(doc)
    if trans_flags:
        raise RuntimeError(f"{cpk_path.name}: {len(trans_flags)} transition flag(s): {trans_flags}")

    return {
        "cpk": cpk_path.name,
        "size": cpk_path.stat().st_size,
        "files": sorted(files),
        "active_maps": active_map_ids,
        "events": total_events,
        "script_cmds": total_cmds,
        "text_rows": len(text_lines),
        "transition_flags": len(trans_flags),
        "transition_ops_checked": trans_checked,
        "toc_sorted": True,
    }


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--out-dir", type=Path, default=OUT_DIR, help=f"Output directory (default: {OUT_DIR})")
    args = ap.parse_args()

    scenes_by_id = load_part1_dialogues()
    sprites = extract_custom_sprites()

    sub_297501 = ebc.load_submaps_from_map_cpk(MAP_297501_CPK)
    sub_502201 = ebc.load_submaps_from_map_cpk(MAP_502201_CPK)
    sub_211102 = ebc.load_submaps_from_map_cpk(MAP_211102_CPK)

    out_dir: Path = args.out_dir
    out_dir.mkdir(parents=True, exist_ok=True)

    jobs: list[tuple[str, dict[str, Any], Path, list[str], list[tuple[int, int, int]], list[int]]] = [
        ("397500101", build_397500101(scenes_by_id["397500101"], sprites, sub_297501), TEMPLATE_4FILE, [FN_TITLE], sub_297501, [0]),
        ("397500102", build_397500102(scenes_by_id["397500102"], sub_297501), TEMPLATE_4FILE, [FN_DRAGON], sub_297501, [1]),
        ("397500103", build_397500103(scenes_by_id["397500103"], sprites, sub_297501), TEMPLATE_4FILE, [FN_DSHD], sub_297501, [1]),
        ("397500201", build_397500201(scenes_by_id["397500201"], sprites, sub_297501), TEMPLATE_4FILE, [FN_CHLIE], sub_297501, [2]),
        ("397500202", build_397500202(scenes_by_id["397500202"], sub_297501), TEMPLATE_3FILE, [], sub_297501, [3]),
        ("397500301", build_397500301(scenes_by_id["397500301"], sub_502201), TEMPLATE_3FILE, [], sub_502201, [1]),
        ("397500302", build_397500302(scenes_by_id["397500302"], sub_211102), TEMPLATE_3FILE, [], sub_211102, [66]),
        ("397500401", build_397500401(scenes_by_id["397500401"], sub_297501), TEMPLATE_3FILE, [], sub_297501, [4]),
        ("397500402", build_397500402(scenes_by_id["397500402"], sub_297501), TEMPLATE_3FILE, [], sub_297501, [5]),
    ]

    total_rows = 0
    expected_total = 0
    for stem, spec, tpl, pngs, expected_subs, active_mids in jobs:
        cpk_out = ebc.build_scene_cpk(stem, spec, out_dir / f"{stem}.cpk", template_cpk=tpl)
        rep = verify_cpk_roundtrip(cpk_out, stem, pngs, expected_subs, active_mids)
        total_rows += rep["text_rows"]
        expected_total += len(scenes_by_id[stem]["dialogue"])
        print(f"PASS {stem}.cpk:", json.dumps(rep, ensure_ascii=False))

    if total_rows != expected_total:
        raise RuntimeError(f"Dialogue count mismatch: compiled {total_rows} != JSON {expected_total}")
    print(f"ALL 9 AREA-750 PART 1 CPKs VERIFIED ({total_rows}/{expected_total} dialogues, 0 transition flags).")


if __name__ == "__main__":
    main()
