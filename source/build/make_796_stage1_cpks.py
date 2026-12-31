#!/usr/bin/env python3
"""Compile Stage 1 of Story Event 796/866 (비정은 칠색 / The Color of Heartlessness) into live CPKs + master.

Reads:
  - translations/story-reconstruct/796_stage1_scenes.json
  - D:/Downloads/ffbejpdata/ffbejpdata/550510600.cpk (base map.bin submap catalog)
  - D:/Downloads/ffbejpdata/ffbejpdata/550110202.cpk (npc100006801.png - Hyoh crimson saber pose)
  - D:/Downloads/ffbejpdata/ffbejpdata/550310701.cpk (npc100007401.png - Nazuu defeated kneeling pose)
  - D:/Downloads/ffbejpdata/ffbejpdata/111010101.cpk (4-file scene CPK template -> 397960101.cpk)
  - D:/Downloads/ffbejpdata/ffbejpdata/122010204.cpk (5-file scene CPK template -> 397960102.cpk)
  - Base Ver766_B7LnP2TH.dat (from --base-mst or build/out/story_reconstruct/796/_base_Ver766_B7LnP2TH.dat)

Outputs (under build/out/story_reconstruct/796/):
  - 397960101.cpk (mission 7960101 / 8660101: 4투성의 효)
  - 397960102.cpk (mission 7960105 / 8660105: 시험받는 충성심)
  - Ver766_B7LnP2TH.dat (397960101 -> 397960101.cpk, 397960102 -> 397960102.cpk)

Usage:
  PYTHONIOENCODING=utf-8 python -I -X utf8 build/make_796_stage1_cpks.py
"""
from __future__ import annotations

import argparse
import io
import json
import sys
from pathlib import Path
from typing import Any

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
import cpk_inplace  # noqa: E402
import event_bin_compiler as ebc  # noqa: E402

SCENES_JSON = ROOT / "translations" / "story-reconstruct" / "796_stage1_scenes.json"
OUT_DIR = ROOT / "build" / "out" / "story_reconstruct" / "796"

TEMPLATE_4FILE = JP_PACK / "111010101.cpk"  # 3 event files + 1 PNG slot (16-char filename)
TEMPLATE_5FILE = JP_PACK / "122010204.cpk"  # 3 event files + 2 PNG slots (16-char filenames)
TEMPLATE_6FILE = JP_PACK / "131020101.cpk"  # 3 event files + 3 PNG slots (16-char filenames)
BASE_MAP_CPK = JP_PACK / "550510600.cpk"    # Aldore Throne Room map (submap 2 = 13x34)

HYOH_SABER_SRC_CPK = JP_PACK / "550110202.cpk"
NAZUU_KNEEL_SRC_CPK = JP_PACK / "550310701.cpk"
NAZUU_KNEEL_BACK_PNG = ROOT / "translations" / "story-reconstruct" / "nazuu_kneel_back.png"
NAZUU_KNEEL_FILENAME = "npc100007402.png"  # 16 chars; back-view kneeling pose (avoids TextureCache collision with npc100007401.png)
NAZUU_BLADES_UP_PNG = ROOT / "translations" / "story-reconstruct" / "nazuu_dual_blades_up.png"
NAZUU_BLADES_FILENAME = "npc100007403.png"  # 16 chars; 116x116 twin curved blades battle stance facing up

# Center X matches native 550510602_event.bin map_id=2 (actors x=319, camera x=377 = 13*58/2)
ACTOR_X = 319
CAM_X = 377
# 30fps CV-calibrated world Y positions against JP Ricqrut_FJ8 (5,042 frames, ±1 world px):
HYOH_101_START_Y = 1450  # tile 25.0, just offscreen south below V0 bottom (863+568=1431); walks -870px (15 tiles) @ speed=15 -> 580f
HYOH_Y = 580             # tile 10.0, directly below the throne dais stairs (matches 397960101 & 397960102: 580.2px)
NAZUU_101_START_Y = 878  # hidden behind dialogue box at V1; walks -240px @ speed=20 (120f) in sync with V1->V2 pan
NAZUU_101_Y = 638        # tile 11.0, confrontation standoff in 397960101 (measured 637.7px)
NAZUU_102_Y = 725        # tile 12.5, defeated kneeling/standing spot in 397960102 (measured 725.2px)
CAM_V0_Y = 863           # V0: opening corridor & title banner & Hyoh walk-in (measured 862.97px)
CAM_V1_Y = 572           # V1: throne curtain + Hyoh (measured 572.47px in 101 & 572.46px in 102)
CAM_V2_Y = 689           # V2: 397960101 Nazuu confrontation (measured 688.59px; V1 + 117px)
CAM_V3_Y = 863           # V3: 397960101 climax & 397960102 duel framing (measured 862.61px; V2 + 174px = V0)
# 116x116 Hyoh saber pose alignment vs 58x58 Hyoh NPC (verified in JP 550110203.cpk & 550110204.cpk: dx=-58, dy=-58)
HYOH_SABER_DX = -58
HYOH_SABER_DY = -58
# 116x116 Nazuu dual-blades sprite has the 58x116 body centered at +29 src px -> -29 * 1.86 = -53.94 ≈ -54 world px
NAZUU_BLADES_DX = -54
NAZUU_BLADES_DY = 0


EVENT_TITLE_FILENAME = "evname_796ko.png"  # 16 chars (fits 5-file template slot; avoids collision with town1.cpk)
EVENT_TITLE_FONT = Path(r"C:\Windows\Fonts\NotoSerifKR-VF.ttf")


def render_eventname_796_ko_bytes(title: str = "비정은 칠색") -> bytes:
    """Render 640x96 crystal-blue serif Korean title PNG matching JP town1.cpk/eventname_796.png."""
    w, h, s = 640, 96, 2
    sw, sh = w * s, h * s
    font = ImageFont.truetype(str(EVENT_TITLE_FONT), 64 * s)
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
    base_y = (sh - text_h) // 2 - full_bb[1] - int(3 * s)
    for ch, w_ch, bb in advances:
        if ch != " ":
            draw.text((cx - bb[0], base_y), ch, font=font, fill=255)
        cx += w_ch + tracking

    mask_bold = mask_img.filter(ImageFilter.MaxFilter(3))
    m = np.array(mask_bold, dtype=np.float32) / 255.0

    # Soft dark drop shadow / glow
    outer_dil = mask_bold.filter(ImageFilter.MaxFilter(17))
    shadow_a = np.array(outer_dil.filter(ImageFilter.GaussianBlur(8)), dtype=np.float32) / 255.0
    shadow_layer = np.zeros((sh, sw, 4), dtype=np.float32)
    shadow_layer[:, :, 1] = 6.0
    shadow_layer[:, :, 2] = 16.0
    shadow_layer[:, :, 3] = np.clip(shadow_a * 0.94, 0.0, 1.0) * 255.0
    shadow_shifted = np.zeros_like(shadow_layer)
    shadow_shifted[3:, :, :] = shadow_layer[:-3, :, :]

    # Outer steel-cyan rim + deep navy bevel border (matching eventname_796.png)
    rim_outer = np.array(mask_bold.filter(ImageFilter.MaxFilter(15)).filter(ImageFilter.GaussianBlur(0.8)), dtype=np.float32) / 255.0
    rim_dark = np.array(mask_bold.filter(ImageFilter.MaxFilter(11)).filter(ImageFilter.GaussianBlur(0.6)), dtype=np.float32) / 255.0

    ys = np.where(m > 0.1)[0]
    y0, y1 = int(ys.min()), int(ys.max())
    t = np.clip((np.arange(sh, dtype=np.float32)[:, None] - y0) / max(1, y1 - y0), 0.0, 1.0)
    stops = np.array([0.0, 0.18, 0.45, 0.76, 1.0], dtype=np.float32)
    cols = np.array([
        [248, 254, 255],
        [152, 242, 252],
        [64,  214, 248],
        [40,  136, 228],
        [24,   82, 172],
    ], dtype=np.float32)
    grad = np.zeros((sh, sw, 3), dtype=np.float32)
    for c in range(3):
        grad[:, :, c] = np.interp(t[:, 0], stops, cols[:, c])[:, None]

    rng = np.random.default_rng(796)
    n1 = Image.fromarray((rng.random((sh // 14, sw // 14)) * 255).astype(np.uint8)).resize((sw, sh), Image.BICUBIC)
    n2 = Image.fromarray((rng.random((sh // 6, sw // 6)) * 255).astype(np.uint8)).resize((sw, sh), Image.BICUBIC)
    tex = (np.array(n1, dtype=np.float32) * 0.65 + np.array(n2, dtype=np.float32) * 0.35) / 255.0 - 0.5
    vein = np.clip(1.0 - np.abs(tex * 3.8), 0.0, 1.0) ** 2.2
    fill_rgb = np.clip(grad + tex[:, :, None] * 65.0 + vein[:, :, None] * 50.0, 0, 255)

    eroded_up = np.zeros_like(m)
    eroded_up[4:, :] = m[:-4, :]
    top_bevel = np.clip(m - eroded_up, 0.0, 1.0)
    eroded_dn = np.zeros_like(m)
    eroded_dn[:-4, :] = m[4:, :]
    bot_bevel = np.clip(m - eroded_dn, 0.0, 1.0)
    fill_rgb = np.clip(fill_rgb + top_bevel[:, :, None] * 85.0 - bot_bevel[:, :, None] * 55.0, 0, 255)

    def _over(bg: np.ndarray, fg: np.ndarray) -> np.ndarray:
        fa = fg[:, :, 3:4] / 255.0
        ba = bg[:, :, 3:4] / 255.0
        oa = fa + ba * (1.0 - fa)
        safe_oa = np.where(oa > 1e-6, oa, 1.0)
        orgb = (fg[:, :, :3] * fa + bg[:, :, :3] * ba * (1.0 - fa)) / safe_oa
        return np.concatenate([orgb, oa * 255.0], axis=2)

    canvas = shadow_shifted
    l_outer = np.zeros((sh, sw, 4), dtype=np.float32)
    l_outer[:, :, 0], l_outer[:, :, 1], l_outer[:, :, 2] = 34.0, 92.0, 128.0
    l_outer[:, :, 3] = rim_outer * 238.0
    canvas = _over(canvas, l_outer)

    l_dark = np.zeros((sh, sw, 4), dtype=np.float32)
    l_dark[:, :, 0], l_dark[:, :, 1], l_dark[:, :, 2] = 4.0, 20.0, 42.0
    l_dark[:, :, 3] = rim_dark * 255.0
    canvas = _over(canvas, l_dark)

    l_fill = np.zeros((sh, sw, 4), dtype=np.float32)
    l_fill[:, :, :3] = fill_rgb
    l_fill[:, :, 3] = m * 255.0
    canvas = _over(canvas, l_fill)

    out_im = Image.fromarray(np.clip(canvas, 0, 255).astype(np.uint8), "RGBA").resize((w, h), Image.LANCZOS)
    buf = io.BytesIO()
    out_im.save(buf, format="PNG", optimize=True)
    return buf.getvalue()


def extract_file_from_cpk(cpk_path: Path, filename: str) -> bytes:
    raw = cpk_path.read_bytes()
    pack = cpk.Cpk.load_bytes(raw, encoding="cp932")
    hdr, _, _ = cpk_inplace._table(raw, 0)
    toc, _, _ = cpk_inplace._table(raw, hdr.value(0, "TocOffset"))
    target = filename.lower()
    for r in range(toc.row_count):
        fn = toc.string_raw(r, "FileName").decode("cp932", "replace")
        if fn.lower() == target:
            return pack.file_bytes(r)
    raise FileNotFoundError(f"{filename} not found in {cpk_path}")


def _dialogue_map(scene_json: dict[str, Any]) -> dict[str, dict[str, Any]]:
    return {str(row["row_id"]): row for row in scene_json["dialogue"]}


def _tellers_map(scene_json: dict[str, Any]) -> dict[int, str]:
    return {int(k): str(v["ko"]) for k, v in scene_json["event_teller"].items()}


def _say(dmap: dict[str, dict[str, Any]], row_id: str) -> dict[str, Any]:
    row = dmap[row_id]
    return {"say": row["ko_event_text"], "text_id": int(row_id)}


def build_scene_397960101_spec(
    scene_json: dict[str, Any],
    hyoh_saber_png: bytes,
    nazuu_blades_png: bytes,
    event_title_png: bytes,
) -> dict[str, Any]:
    dmap = _dialogue_map(scene_json)
    return {
        "version": ebc.DEFAULT_VERSION,
        "map_id": ebc.ALDORE_THRONE_MAP_ID,
        "base_map_cpk": BASE_MAP_CPK,
        "start_tile": (6, 10),
        "start_dir": "up",
        "camera": {"pos": (CAM_X, CAM_V0_Y)},  # V0 (377, 863): holds stationary through title banner & Hyoh walk-in
        "bgm": "la307_dungeon_castle1.acb",
        "bgm_fade": 60,
        "fade_in": {"rgb": (0, 0, 0), "speed": 2, "layer": 3, "hold": 40},
        "fade_out": {"rgb": (0, 0, 0), "speed": 2, "layer": 3, "hold": 40},
        # op 0x67 controls MapEffectCinema (cinema_window.png bottom blue dialogue frame);
        # stays False through fade-in, title banner, and Hyoh's walk-in, then opens at 30.30s
        # and remains open through the climax confrontation & fade-out (matching JP Ricqrut_FJ8).
        "letterbox": False,
        "tellers": _tellers_map(scene_json),
        "extra_resources": [
            {"id": 30001, "name": "npc100006801.png"},
            {"id": 30002, "name": NAZUU_BLADES_FILENAME},
        ],
        "extra_files": {
            "npc100006801.png": hyoh_saber_png,
            NAZUU_BLADES_FILENAME: nazuu_blades_png,
            EVENT_TITLE_FILENAME: event_title_png,
        },
        "actors": [
            {
                "name": "emperor",
                "event_id": 200001,
                "npc_id": 100013000,
                "pos": (ACTOR_X, 203),
                "size": (58, 58),
                "dir": "down",
                "visible": True,  # matches 550510602_event.bin map 2 (visible behind translucent red curtain)
                "scale": 186,
            },
            {
                "name": "hyoh",
                "event_id": 200002,
                "npc_id": 100006800,
                "pos": (ACTOR_X, HYOH_101_START_Y),  # offscreen south below V0 (1450 > 863+568=1431)
                "size": (58, 58),  # verified in F_NPC_MST (58:58) & 550611704.cpk
                "dir": "up",
                "visible": True,
                "scale": 186,
            },
            {
                "name": "nazuu",
                "event_id": 200003,
                "npc_id": 100007400,
                "pos": (ACTOR_X, NAZUU_101_START_Y),  # hidden behind dialogue box at V1
                "size": (58, 116),
                "dir": "up",
                "visible": False,
                "scale": 186,
            },
            {
                "name": "hyoh_saber",
                "event_id": 200004,
                "image_id": 30001,
                "image_x": 116,
                "image_y": 0,
                "size": (116, 116),
                "pos": (ACTOR_X + HYOH_SABER_DX, HYOH_Y + HYOH_SABER_DY),
                "dir": "down",
                "visible": False,
                "scale": 186,
                "layer": 2,
            },
            {
                "name": "nazuu_blades",
                "event_id": 200005,
                "image_id": 30002,
                "image_x": 0,
                "image_y": 0,
                "size": (116, 116),
                "pos": (ACTOR_X + NAZUU_BLADES_DX, NAZUU_101_Y + NAZUU_BLADES_DY),
                "dir": "down",  # static image_id sprites always use dir=0
                "visible": False,
                "scale": 186,
                "layer": 2,
            },
        ],
        "steps": [
            {"wait": 40},
            # Opening Story Event golden-ribbon title banner ("비정은 칠색") while camera holds still at V0 (377, 863)
            # op 0x79 sets m_isEnd=1 on frame 0; MapEffectMapName runs async for 338f (150 delay + 64 in + 60 hold + 64 out).
            # 338f + 44f beat = 382f post-title wait (40 + 382 = 422f ≈ 7.03s from fade-in end 15.47s to Hyoh entry 22.50s).
            {"event_title": EVENT_TITLE_FILENAME, "frames": 60},
            {"wait": 382},
            # Native Alim opening sync group (cf. 3040010101.cpk):
            # - Camera HOLDS V0 (863) while Hyoh walks north 1450 -> 580 (-870px @ speed=15 = 580f)
            # - At +560f (hyoh_y=610): dialogue box opens (letterbox=True)
            # - At +570f (hyoh_y=595): 210001 starts right as Hyoh takes his final step to 580
            # - At +586f (hyoh_y=580): camera pans UP V0 (863) -> V1 (572) @ speed=20 (146f)
            {
                "parallel": [
                    {"move": "hyoh", "delta_pos": (0, HYOH_Y - HYOH_101_START_Y), "speed": 15},
                    {"wait": 560},
                    {"letterbox": True},
                    {"wait": 10},
                    _say(dmap, "210001"),
                    {"wait": 16},
                    {"camera": {"to_pos": (CAM_X, CAM_V1_Y), "speed": 20}},
                ]
            },
            {"wait": 30},
            _say(dmap, "210002"),
            {"wait": 30},
            _say(dmap, "210003"),
            # Dramatic silence before Nazuu's offscreen interruption (60f = 1000ms integer division in libgame.so)
            {"bgm_fadeout": 60},
            {"wait": 65},
            _say(dmap, "210004"),
            {"wait": 14},
            # BGM shifts to 400108; camera pans V1 (572) -> V2 (689) @ speed=10 (117f) in parallel with
            # Nazuu walking north 878 -> 638 (-240px @ speed=20 = 120f) and 210005 starting at +64f (t=54.90s)
            {"bgm": "la108_event_army.acb", "fade": 0},
            {"show": "nazuu", "sync": True},
            {
                "parallel": [
                    {"camera": {"to_pos": (CAM_X, CAM_V2_Y), "speed": 10}},
                    {"move": "nazuu", "delta_pos": (0, NAZUU_101_Y - NAZUU_101_START_Y), "speed": 20},
                    {"wait": 64},
                    _say(dmap, "210005"),
                ]
            },
            {"wait": 20},
            _say(dmap, "210006"),
            {"wait": 20},
            _say(dmap, "210007"),
            {"wait": 20},
            _say(dmap, "210008"),
            {"wait": 20},
            _say(dmap, "210009"),
            {"wait": 20},
            _say(dmap, "210010"),
            {"wait": 20},
            _say(dmap, "210011"),
            {"wait": 20},
            # At 99.20s (+100f into 210012, right after "효우! 자세를 잡아라!"), Nazuu draws twin curved blades (no fake emote)
            {
                "parallel": [
                    _say(dmap, "210012"),
                    {"wait": 100},
                    {"se": 101},
                    {"swap_pose": ("nazuu", "nazuu_blades")},
                ]
            },
            {"wait": 20},
            _say(dmap, "210013"),
            {"wait": 18},
            # Ending confrontation (105.77s - 111.47s):
            # Camera pans V2 (689) -> V3 (863) (+174px @ speed=15 = 116f); Hyoh turns down, waits 38f,
            # ignites crimson saber (NO fake red flash), holds 120f, then fades out (74f) with BGM fadeout (60f = 1000ms)
            {"camera": {"to_pos": (CAM_X, CAM_V3_Y), "speed": 15}},
            {"dir": "hyoh", "facing": "down", "sync": True},
            {"wait": 38},
            {"se": 101},
            {"swap_pose": ("hyoh", "hyoh_saber")},
            {"wait": 120},
            {"bgm_fadeout": 60},
        ],
    }


def build_scene_397960102_spec(
    scene_json: dict[str, Any], hyoh_saber_png: bytes, nazuu_kneel_png: bytes
) -> dict[str, Any]:
    dmap = _dialogue_map(scene_json)
    return {
        "version": ebc.DEFAULT_VERSION,
        "map_id": ebc.ALDORE_THRONE_MAP_ID,
        "base_map_cpk": BASE_MAP_CPK,
        "start_tile": (6, 10),
        "start_dir": "up",
        "camera": {"pos": (CAM_X, CAM_V3_Y)},  # V3 (377, 863): duel framing (measured 862.61px)
        "bgm": "la307_dungeon_castle1.acb",
        "bgm_fade": 60,
        "fade_in": {"rgb": (0, 0, 0), "speed": 2, "layer": 3, "hold": 40},
        "fade_out": {"rgb": (0, 0, 0), "speed": 2, "layer": 3, "hold": 40},
        "letterbox": True,
        "tellers": _tellers_map(scene_json),
        "extra_resources": [
            {"id": 30001, "name": "npc100006801.png"},
            {"id": 30002, "name": NAZUU_KNEEL_FILENAME},
        ],
        "extra_files": {
            "npc100006801.png": hyoh_saber_png,
            NAZUU_KNEEL_FILENAME: nazuu_kneel_png,
        },
        "actors": [
            {
                "name": "emperor",
                "event_id": 200001,
                "npc_id": 100013000,
                "pos": (ACTOR_X, 203),
                "size": (58, 58),
                "dir": "down",
                "visible": True,
                "scale": 186,
            },
            {
                "name": "hyoh",
                "event_id": 200002,
                "npc_id": 100006800,
                "pos": (ACTOR_X, HYOH_Y),
                "size": (58, 58),  # verified in F_NPC_MST (58:58) & 550611704.cpk
                "dir": "down",
                "visible": False,
                "scale": 186,
            },
            {
                "name": "hyoh_saber",
                "event_id": 200003,
                "image_id": 30001,
                "image_x": 116,
                "image_y": 0,
                "size": (116, 116),
                "pos": (ACTOR_X + HYOH_SABER_DX, HYOH_Y + HYOH_SABER_DY),
                "dir": "down",
                "visible": True,
                "scale": 186,
                "layer": 2,
            },
            {
                "name": "nazuu",
                "event_id": 200004,
                "npc_id": 100007400,
                "pos": (ACTOR_X, NAZUU_102_Y),  # tile 12.5 (725px), measured 725.17px in Ricqrut_FJ8
                "size": (58, 116),
                "dir": "up",
                "visible": False,
                "scale": 186,
            },
            {
                "name": "nazuu_kneel",
                "event_id": 200005,
                "image_id": 30002,
                "image_x": 0,
                "image_y": 0,
                "size": (58, 116),
                "pos": (ACTOR_X, NAZUU_102_Y),
                "dir": "down",  # image_id static sprites always use dir=0 (MapObject::update shifts src_y by dir*h)
                "visible": True,
                "scale": 186,
                "layer": 2,
            },
        ],
        "steps": [
            {"wait": 30},
            # Nazuu kneeling in defeat while Hyoh holds crimson saber raised
            _say(dmap, "210001"),
            {"wait": 22},
            # During 210002 (t=248.73s -> 249.73s, +60f right after "승부는 났다."), Hyoh sheathes saber facing down
            {
                "parallel": [
                    _say(dmap, "210002"),
                    {"wait": 60},
                    {"se": 101},
                    {"swap_pose": ("hyoh_saber", "hyoh")},
                ]
            },
            {"wait": 20},
            _say(dmap, "210003"),
            {"wait": 22},
            # Nazuu stands back up facing north at (319, 725) (260.27s -> 260.63s = 22f)
            {"swap_pose": ("nazuu_kneel", "nazuu")},
            {"wait": 20},
            _say(dmap, "210004"),
            {"wait": 22},
            # Nazuu turns south, pauses 16f, walks down +232px @ speed=15 (155f) cleanly behind dialogue box;
            # at +100f (t=269.23s) camera pans V3 (863) -> V1 (572) (-291px @ speed=15 = 194f),
            # with mid-pan Hyoh turn up at +84f into pan (t=270.63s)
            {"dir": "nazuu", "facing": "down", "sync": True},
            {"wait": 16},
            {
                "parallel": [
                    {"move": "nazuu", "delta_pos": (0, 232), "speed": 15},
                    {"wait": 100},
                    {"camera": {"to_pos": (CAM_X, CAM_V1_Y), "speed": 15}},
                    {"wait": 84},
                    {"dir": "hyoh", "facing": "up"},
                ]
            },
            {"hide": "nazuu", "sync": True},
            {"wait": 10},
            _say(dmap, "210005"),
            {"wait": 20},
            _say(dmap, "210006"),
            {"wait": 20},
            _say(dmap, "210007"),
            {"wait": 20},
            _say(dmap, "210008"),
            {"wait": 20},
            _say(dmap, "210009"),
            {"wait": 20},
            _say(dmap, "210010"),
            # Dialogue box closes (letterbox=False), 1.63s (98f) full-screen hold on Emperor & Hyoh before 74f fadeout
            {"wait": 30},
            {"letterbox": False},
            {"wait": 98},
            {"bgm_fadeout": 60},
        ],
    }


def verify_cpk_roundtrip(cpk_path: Path, stem: str, expected_pngs: list[str]) -> dict[str, Any]:
    if not ebc.verify_cpk_toc_sorted(cpk_path):
        raise RuntimeError(f"CriWare Sorted=1 TOC check failed: {cpk_path}")
    pack = cpk.Cpk.load_bytes(cpk_path.read_bytes(), encoding="utf-8")
    files = {e.filename: pack.file_bytes(e.toc_index) for e in pack.file_infos()}
    need = {f"{stem}_event.bin", f"{stem}_event_text.txt", f"{stem}_event_teller.txt", *expected_pngs}
    if set(files) != need:
        raise RuntimeError(f"{cpk_path.name}: file set mismatch: got {sorted(files)}, expected {sorted(need)}")

    raw_bin = files[f"{stem}_event.bin"]
    doc = ebc.decompile_event_bin(raw_bin)
    rebuilt = ebc.compile_event_bin(doc)
    if rebuilt != raw_bin:
        raise RuntimeError(f"{cpk_path.name}: decompile/compile roundtrip mismatch")
    submaps = [(m["map_id"], m["width"], m["height"]) for m in doc["maps"]]
    if submaps != list(ebc.ALDORE_THRONE_SUBMAPS):
        raise RuntimeError(f"{cpk_path.name}: submaps {submaps} != {list(ebc.ALDORE_THRONE_SUBMAPS)}")
    m2 = next(m for m in doc["maps"] if m["map_id"] == ebc.ALDORE_THRONE_MAP_ID)
    ops = [c["op"] for c in m2["events"][0]["pages"][0]["script"]]
    if ops[-1] != "end_scene":
        raise RuntimeError(f"{cpk_path.name}: director script does not end with end_scene")
    raw_text = files[f"{stem}_event_text.txt"].decode("utf-8")
    for line in [ln for ln in raw_text.split("\r\n") if ln]:
        if line.count(",") != 1:
            raise RuntimeError(f"{cpk_path.name}: unsafe ASCII comma in text line: {line!r}")
    return {
        "cpk": str(cpk_path),
        "size": cpk_path.stat().st_size,
        "files": sorted(files),
        "submaps": submaps,
        "events_on_m2": len(m2["events"]),
        "script_cmds": len(ops),
        "text_rows": len([ln for ln in raw_text.split("\r\n") if ln]),
    }


def update_ver766_master(base_dat: Path, out_dat: Path, replacements: dict[str, str]) -> dict[str, Any]:
    """Update existing resource rows (by Nnb20keZ) in Ver766_B7LnP2TH.dat in-place, preserving double_pad."""
    import make_en_story_fill as F

    _token, key = F.NC.masters()[F.RESOURCE_TABLE]
    k16 = F.key16(key)
    original = [ln for ln in base_dat.read_bytes().decode("ascii").splitlines() if ln.strip()]
    first = F.cbc_decrypt(k16, original[0])
    pad = first[-1]
    double_pad = 1 <= pad <= 16 and first[-pad:] == bytes([pad]) * pad

    updated_lines: list[str] = []
    replaced: dict[str, tuple[str, str]] = {}
    for line in original:
        rec = F.json_record(F.cbc_decrypt(k16, line))
        rid = str(rec.get(F.ID_KEY, ""))
        if rid in replacements:
            old_fn = str(rec.get(F.FILE_KEY, ""))
            rec[F.FILE_KEY] = replacements[rid]
            new_json = json.dumps(rec, ensure_ascii=False, separators=(",", ":")).encode("utf-8")
            updated_lines.append(F.cbc_encrypt(k16, new_json, double_pad=double_pad))
            replaced[rid] = (old_fn, replacements[rid])
        else:
            updated_lines.append(line)

    missing = sorted(set(replacements) - set(replaced))
    if missing:
        raise RuntimeError(f"Resource IDs not found in {base_dat}: {missing}")

    out_dat.parent.mkdir(parents=True, exist_ok=True)
    out_dat.write_bytes(("\n".join(updated_lines) + "\n").encode("ascii"))

    # Roundtrip verify
    _mode, decoded = F.decode_master(out_dat.read_bytes(), key)
    if len(decoded) != len(original):
        raise RuntimeError(f"Row count mismatch after update: {len(decoded)} != {len(original)}")
    by_id = {str(r[F.ID_KEY]): r for r in decoded}
    for rid, want_fn in replacements.items():
        if by_id[rid][F.FILE_KEY] != want_fn:
            raise RuntimeError(f"Master verify failed for {rid}: got {by_id[rid][F.FILE_KEY]!r}")
    return {
        "base": str(base_dat),
        "out": str(out_dat),
        "rows": len(decoded),
        "double_pad": double_pad,
        "replaced": replaced,
    }


def resolve_base_mst(cli_path: Path | None) -> Path:
    candidates = [
        cli_path,
        OUT_DIR / "_base_Ver766_B7LnP2TH.dat",
        ROOT / "build" / "out" / "jp_noscene_stub" / "mst" / "Ver766_B7LnP2TH.dat",
        MAIN_ROOT / "build" / "out" / "jp_noscene_stub" / "mst" / "Ver766_B7LnP2TH.dat",
    ]
    for c in candidates:
        if c is not None and c.is_file():
            return c
    raise FileNotFoundError(
        "Base Ver766_B7LnP2TH.dat not found; pass --base-mst or pull from emulator-5556 to "
        f"{OUT_DIR / '_base_Ver766_B7LnP2TH.dat'}"
    )


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--base-mst", type=Path, default=None, help="Base Ver766_B7LnP2TH.dat path")
    ap.add_argument("--cpks-only", action="store_true", help="Build and verify scene CPKs without updating the master")
    ap.add_argument("--out-dir", type=Path, default=OUT_DIR, help=f"Output directory (default: {OUT_DIR})")
    args = ap.parse_args()

    data = json.loads(SCENES_JSON.read_text(encoding="utf-8"))
    scenes_by_id = {int(s["scene_id"]): s for s in data["scenes"]}

    hyoh_saber_png = extract_file_from_cpk(HYOH_SABER_SRC_CPK, "npc100006801.png")
    if NAZUU_KNEEL_BACK_PNG.is_file():
        nazuu_kneel_png = NAZUU_KNEEL_BACK_PNG.read_bytes()
    else:
        nazuu_kneel_png = extract_file_from_cpk(NAZUU_KNEEL_SRC_CPK, "npc100007401.png")
    if not NAZUU_BLADES_UP_PNG.is_file():
        raise FileNotFoundError(f"Missing Nazuu dual-blades sprite: {NAZUU_BLADES_UP_PNG}")
    nazuu_blades_png = NAZUU_BLADES_UP_PNG.read_bytes()
    event_title_png = render_eventname_796_ko_bytes(data["area_title"]["ko"])

    out_dir: Path = args.out_dir
    out_dir.mkdir(parents=True, exist_ok=True)
    (out_dir / EVENT_TITLE_FILENAME).write_bytes(event_title_png)

    # 1. Build 397960101.cpk (6-file CPK with npc100006801.png + npc100007403.png + evname_796ko.png)
    spec_101 = build_scene_397960101_spec(
        scenes_by_id[397960101], hyoh_saber_png, nazuu_blades_png, event_title_png
    )
    cpk_101 = ebc.build_scene_cpk("397960101", spec_101, out_dir / "397960101.cpk", template_cpk=TEMPLATE_6FILE)
    rep_101 = verify_cpk_roundtrip(
        cpk_101, "397960101", ["npc100006801.png", NAZUU_BLADES_FILENAME, EVENT_TITLE_FILENAME]
    )

    # 2. Build 397960102.cpk (5-file CPK with npc100006801.png + npc100007402.png back-view kneel)
    spec_102 = build_scene_397960102_spec(scenes_by_id[397960102], hyoh_saber_png, nazuu_kneel_png)
    cpk_102 = ebc.build_scene_cpk("397960102", spec_102, out_dir / "397960102.cpk", template_cpk=TEMPLATE_5FILE)
    rep_102 = verify_cpk_roundtrip(cpk_102, "397960102", ["npc100006801.png", NAZUU_KNEEL_FILENAME])

    print("PASS 397960101.cpk:", json.dumps(rep_101, ensure_ascii=False))
    print("PASS 397960102.cpk:", json.dumps(rep_102, ensure_ascii=False))
    if args.cpks_only:
        return

    # 3. Update Ver766_B7LnP2TH.dat
    base_mst = resolve_base_mst(args.base_mst)
    mst_rep = update_ver766_master(
        base_mst,
        out_dir / "Ver766_B7LnP2TH.dat",
        {"397960101": "397960101.cpk", "397960102": "397960102.cpk"},
    )

    print("PASS Ver766_B7LnP2TH.dat:", json.dumps(mst_rep, ensure_ascii=False))


if __name__ == "__main__":
    main()
