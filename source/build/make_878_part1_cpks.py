#!/usr/bin/env python3
"""Compile Area 878 (새벽 어둠을 달려라 · 알도르의 왕 레인) Part 1 scenes (Stages 1-4).

Scenes compiled (under build/out/story_reconstruct/878/):
  - 398780101.cpk (St1 산더미 같은 부의 유산: sm00->sm01->sm02, 49 dlgs, BGM 400210->400063->400306)
  - 398780102.cpk (St1 투항: sm03, 5 dlgs, BGM 400317)
  - 398780201.cpk (St2 목격자: sm04->sm05, 25 dlgs, BGM 400104->400304)
  - 398780202.cpk (St2 악연의 재회: sm06->sm07->sm05->sm04(FB)->sm05, 29 dlgs, BGM 400306->400337->400104->400317)
  - 398780301.cpk (St3 수상한 권유: sm05->sm06->sm07->sm05, 35 dlgs, BGM 400337->400205->400402)
  - 398780302.cpk (St3 탈옥의 비결: sm08->sm09->sm25, 8 dlgs, BGM 400107->400006)
  - 398780303.cpk (St3 최선의 결과: sm10->sm11->sm12, 26 dlgs, BGM 400337->400054->400102->400204)
  - 398780401.cpk (St4 파트너: sm12, 16 dlgs, BGM 400053->400206->400072)
  - 398780402.cpk (St4 상호 이해: sm13, 31 dlgs, BGM 400054->400329)

Usage:
  PYTHONIOENCODING=utf-8 python -I -X utf8 build/make_878_part1_cpks.py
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
from PIL import Image, ImageDraw, ImageFont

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
from story_878_effects import aura  # noqa: E402
import qa_story_gate1 as gate1  # noqa: E402
import video_scene_tracker as vst  # noqa: E402

DIALOGUES_JSON = ROOT / "translations" / "story-reconstruct" / "878_dialogues.json"
OUT_DIR = ROOT / "build" / "out" / "story_reconstruct" / "878"
MAP_298781_CPK = OUT_DIR / "29878100.cpk"
YRK_VIDEO = OUT_DIR / "videos" / "jp_full_yrKZLKCSN0Q.mp4"

# Clean CriWare templates (Sorted=1, CpkMode=2, Align=8)
TEMPLATE_3FILE = JP_PACK / "737060701.cpk"  # 0 PNG slots
TEMPLATE_4FILE = JP_PACK / "111010101.cpk"  # 1 PNG slot
TEMPLATE_5FILE = JP_PACK / "122010204.cpk"  # 2 PNG slots
TEMPLATE_6FILE = JP_PACK / "111020220.cpk"  # 3 PNG slots
TEMPLATE_7FILE = JP_PACK / "132010902.cpk"  # 4 PNG slots

# Native FFBE switches for revisiting submaps within a single scene (reset to 0 before end_scene)
SWITCH_202 = 19100031
SWITCH_301 = 19100032
SWITCH_302 = 19100033

# Unique CCTextureCache-safe PNG filenames (<= 16 chars, prefix c878p1_)
FN_TITLE = "c878p1_title.png"  # 640x96 Korean title banner '새벽 어둠을 달려라'
FN_KRAIN = "c878p1_krain.png"  # 116x116 Aldore King Rain seated on throne (sm00)
FN_DEAD = "c878p1_dead.png"    # 58x58 fallen Aldore soldier on slum street (sm02)
FN_DZLIE = "c878p1_dzlie.png"  # 58x58 Diezell collapsed/lying on ground (sm03, sm05)
FN_DZBED = "c878p1_dzbed.png"  # 58x84 Diezell in left prison bed (sm05)
FN_MSBED = "c878p1_msbed.png"  # 58x84 Maisie in right prison bed (sm05)
FN_EBED = "c878p1_ebed.png"    # 58x84 empty right prison bed patch (sm05)
FN_HOLE = "c878p1_hole.png"    # 132x116 blown-open escape crater in sm05 floor
FN_MECH = "c878p1_mech.png"    # 174x174 Magitek Guard Mech boss (sm25)
FN_GATE = "c878p1_gate.png"
FN_FIRE = "c878p1_fire.png"

# Native NPC IDs (verified against npc1.cpk)
NPC_KING_RAIN = 100000130   # 64x64 cell (448x579), scale=186
NPC_NICHOL = 100000410      # 64x64 cell (448x576), scale=186
NPC_SAKURA = 100000610      # 64x64 cell (448x576), scale=186
NPC_DIEZELL = 100022000     # 58x58 cell (232x232), scale=186
NPC_DIEZELL_RUN = 100022050
NPC_MAISIE = 100022100      # 58x58 cell (232x232), scale=186
NPC_MAISIE_RUN = 100022150
NPC_HOODED = 100013200      # 58x58 brown hooded witness
NPC_SOLDIER = 200100400     # 58x58 Aldore soldier (visor)
NPC_GUARD = 200100500       # 58x58 prison guard / officer
NPC_TOWNSWOMAN = 200102900  # 58x58 townswoman (matched 0.849 NCC)
NPC_PRIS0 = 200104800
NPC_PRIS1 = 200104810
NPC_PRIS2 = 200104820
NPC_PRIS3 = 200104830
NPC_PRIS4 = 200104840

# YRK reference geometry (608x1080 @ 30fps, scale 0.95, 36px iOS status bar)
YRK_SCALE = 0.95
YRK_IOS_TOP = 36
WORLD_W, WORLD_H = 640.0, 1136.0
ACTOR_SCALE = 1.86

# Fixed world anchors for extracted custom overlays
KRAIN_ANCHOR = (650, 422)   # 116x116 -> covers [650..866] x [422..638], center (758, 530)
DEAD_ANCHOR = (504, 425)    # 58x58   -> covers [504..612] x [425..533], center (558, 479)
DZLIE_ANCHOR = (636, 751)   # 58x58   -> covers [636..744] x [751..859], center (690, 805)
DZBED_ANCHOR = (306, 548)   # 58x84   -> covers [306..414] x [548..704]
MSBED_ANCHOR = (993, 548)   # 58x84   -> covers [993..1101] x [548..704]
HOLE_ANCHOR = (582, 520)    # 132x116 -> covers [582..828] x [520..736], center (698, 635)
CELL_SHIFT_X = 58
MECH_ANCHOR = (400, 260)    # 174x174 -> covers [400..724] x [260..584], center (562, 422)

TITLE_FONT_CANDIDATES = (
    Path(r"C:\Windows\Fonts\NotoSerifKR-VF.ttf"),
    Path(r"C:\Windows\Fonts\batang.ttc"),
    Path(r"C:\Windows\Fonts\malgunbd.ttf"),
)

_JP_CHAR_RE = re.compile(r"[\u3040-\u309f\u30a0-\u30ff\u4e00-\u9fff]")
_NAME_TAG_RE = re.compile(r"<name=(\d+)>", re.IGNORECASE)


# ---------------------------------------------------------------------------
# Coordinate & actor helpers
# ---------------------------------------------------------------------------

def _p58(cx: float, cy: float) -> tuple[int, int]:
    """Convert visual center (wx, wy) -> pos for a 58x58 scale=186 NPC."""
    return (int(round(cx - 53.0)), int(round(cy - 60.0)))


def _p64(cx: float, cy: float) -> tuple[int, int]:
    """Convert visual center (wx, wy) -> pos for a 64x64 scale=186 NPC (Rain/Nichol/Sakura)."""
    return (int(round(cx - 60.0)), int(round(cy - 63.0)))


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
        "scale": 186,
        "layer": layer,
    }
    if revers:
        d["revers"] = revers
    return d


def load_dialogues() -> dict[str, dict[str, Any]]:
    raw = json.loads(DIALOGUES_JSON.read_text(encoding="utf-8"))
    scenes = raw["scenes"]
    if isinstance(scenes, dict):
        return {str(k): v for k, v in scenes.items()}
    return {str(s["scene_id"]): s for s in scenes}


def _dmap(scene_json: dict[str, Any]) -> dict[str, dict[str, Any]]:
    return {str(r["row_id"]): r for r in scene_json["dialogue"]}


def _tellers(scene_json: dict[str, Any]) -> dict[int, str]:
    used: dict[int, str] = {}
    for row in scene_json["dialogue"]:
        ev_txt = str(row["ko_event_text"])
        for m in _NAME_TAG_RE.finditer(ev_txt):
            used[int(m.group(1))] = str(row["teller_ko"])
    return used


def _say(dmap: dict[str, dict[str, Any]], row_id: str) -> dict[str, Any]:
    row = dmap[row_id]
    txt = ebc.sanitize_ko_text(str(row["ko_event_text"]))
    if _JP_CHAR_RE.search(txt):
        raise ValueError(f"Japanese character found in {row_id}: {txt!r}")
    return {"say": txt, "text_id": int(row_id)}


def _move_map_cmd(map_id: int, tx: int, ty: int, facing: int = ebc.DIR_DOWN) -> dict[str, Any]:
    return {"raw_cmd": {"op": "move_map", "map_id": int(map_id), "x": int(tx), "y": int(ty), "dir": int(facing)}}


# ---------------------------------------------------------------------------
# Custom sprite & title banner extraction (deterministic from YRK + 29878100.cpk)
# ---------------------------------------------------------------------------

def _png_bytes(rgba: np.ndarray) -> bytes:
    buf = io.BytesIO()
    Image.fromarray(rgba, mode="RGBA").save(buf, format="PNG")
    return buf.getvalue()


def render_title_ko_bytes(title: str = "새벽 어둠을 달려라") -> bytes:
    """Render 640x96 crisp gold/amber Korean title banner for 398780101 ending."""
    w, h, s = 640, 96, 2
    sw, sh = w * s, h * s
    font_path = next((p for p in TITLE_FONT_CANDIDATES if p.is_file()), None)
    if font_path is None:
        raise FileNotFoundError("No Korean TTF font found for title rendering")
    font = ImageFont.truetype(str(font_path), 46 * s)
    try:
        font.set_variation_by_name("Bold")
    except Exception:
        pass

    img = Image.new("RGBA", (sw, sh), (0, 0, 0, 0))
    draw = ImageDraw.Draw(img)
    bb = draw.textbbox((0, 0), title, font=font)
    tw, th = bb[2] - bb[0], bb[3] - bb[1]
    tx = (sw - tw) // 2 - bb[0]
    ty = (sh - th) // 2 - bb[1] - 6

    # Warm gold underline matching JP eventname_878 styling
    ly = sh - 18
    draw.rectangle((48, ly, sw - 48, ly + 4), fill=(235, 195, 105, 235))
    # Dark outer glow/shadow
    for ox in (-3, -2, 0, 2, 3):
        for oy in (-3, -2, 0, 2, 3):
            if ox or oy:
                draw.text((tx + ox, ty + oy), title, font=font, fill=(18, 12, 8, 175))
    draw.text((tx, ty), title, font=font, fill=(252, 234, 182, 255))
    out_img = img.resize((w, h), Image.LANCZOS)
    buf = io.BytesIO()
    out_img.save(buf, format="PNG")
    return buf.getvalue()


def extract_custom_sprites() -> dict[str, bytes]:
    """Deterministically extract Part 1 custom overlays from jp_full_yrKZLKCSN0Q.mp4."""
    cap = cv2.VideoCapture(str(YRK_VIDEO))
    if not cap.isOpened():
        raise FileNotFoundError(f"YRK reference video not found: {YRK_VIDEO}")
    fps = float(cap.get(cv2.CAP_PROP_FPS) or 30.0)
    sm_cache: dict[int, np.ndarray] = {}

    def _sm(sm_id: int) -> np.ndarray:
        if sm_id not in sm_cache:
            bgr, _ = vst.render_submap_reference(MAP_298781_CPK, JP_PACK / "map_common.cpk", target_map_id=sm_id)
            sm_cache[sm_id] = bgr
        return sm_cache[sm_id]

    def _med(ts: list[float]) -> np.ndarray:
        frs = []
        for t in ts:
            cap.set(cv2.CAP_PROP_POS_FRAMES, int(round(t * fps)))
            ok, fr = cap.read()
            if ok:
                frs.append(fr)
        return np.median(np.stack(frs, axis=0), axis=0).astype(np.uint8)

    def _extract_overlay(
        sm_id: int,
        ts: list[float],
        cam_cx: float,
        cam_cy: float,
        anchor: tuple[int, int],
        size_wh: tuple[int, int],
        box_world: tuple[float, float, float, float],
        mode: str = "bg_diff",
        diff_thr: int = 28,
        min_cc: int = 24,
        close_k: int = 3,
        largest_only: bool = False,
    ) -> bytes:
        med = _med(ts)
        sw, sh = size_wh
        ax0, ay0 = anchor
        lw, tw = cam_cx - WORLD_W / 2.0, cam_cy - WORLD_H / 2.0
        xs_w = ax0 + (np.arange(sw, dtype=np.float32) + 0.5) * ACTOR_SCALE
        ys_w = ay0 + (np.arange(sh, dtype=np.float32) + 0.5) * ACTOR_SCALE
        vx = (xs_w - lw) * YRK_SCALE
        vy = YRK_IOS_TOP + (ys_w - tw) * YRK_SCALE
        mx, my = np.meshgrid(vx, vy)
        fc = cv2.remap(med, mx, my, interpolation=cv2.INTER_LINEAR, borderMode=cv2.BORDER_CONSTANT)

        wx_g, wy_g = np.meshgrid(xs_w, ys_w)
        bx0, by0, bx1, by1 = box_world
        in_box = (wx_g >= bx0) & (wx_g <= bx1) & (wy_g >= by0) & (wy_g <= by1)

        if mode == "bg_diff":
            sm_bgr = _sm(sm_id)
            b_mx, b_my = np.meshgrid(xs_w, ys_w)
            bc = cv2.remap(sm_bgr, b_mx, b_my, interpolation=cv2.INTER_LINEAR, borderMode=cv2.BORDER_CONSTANT)
            diff = np.max(np.abs(fc.astype(np.int16) - bc.astype(np.int16)), axis=2)
            mask = np.where(in_box & (diff > diff_thr), 255, 0).astype(np.uint8)
        elif mode == "mech":
            sm_bgr = _sm(sm_id)
            b_mx, b_my = np.meshgrid(xs_w, ys_w)
            bc = cv2.remap(sm_bgr, b_mx, b_my, interpolation=cv2.INTER_LINEAR, borderMode=cv2.BORDER_CONSTANT)
            diff = np.max(np.abs(fc.astype(np.int16) - bc.astype(np.int16)), axis=2)
            g_ch, r_ch = fc[:, :, 1].astype(np.int16), fc[:, :, 2].astype(np.int16)
            fg = (diff > 14) | ((g_ch > r_ch + 3) & (g_ch > 24)) | (r_ch > 62)
            mask = np.where(in_box & fg, 255, 0).astype(np.uint8)
        elif mode == "dead":
            mx_c = np.max(fc, axis=2)
            mask = np.where(in_box & (mx_c > 26), 255, 0).astype(np.uint8)
        elif mode == "hole":
            sm_bgr = _sm(sm_id)
            b_mx, b_my = np.meshgrid(xs_w, ys_w)
            bc = cv2.remap(sm_bgr, b_mx, b_my, interpolation=cv2.INTER_LINEAR, borderMode=cv2.BORDER_CONSTANT)
            diff = np.max(np.abs(fc.astype(np.int16) - bc.astype(np.int16)), axis=2)
            mx_c = np.max(fc, axis=2)
            fg = (diff > 11) | (mx_c < 14)
            mask = np.where(in_box & fg, 255, 0).astype(np.uint8)
        elif mode == "box_rect":
            mask = np.where(in_box, 255, 0).astype(np.uint8)
        else:
            # Direct bright/colored foreground inside tight box (seated King Rain over baked throne ghost)
            b_ch, g_ch, r_ch = fc[:, :, 0], fc[:, :, 1], fc[:, :, 2]
            mx_c = np.maximum(np.maximum(r_ch, g_ch), b_ch)
            mn_c = np.minimum(np.minimum(r_ch, g_ch), b_ch)
            sat = mx_c.astype(np.int16) - mn_c.astype(np.int16)
            mask = np.where(in_box & ((mx_c > 56) | (sat > 22)), 255, 0).astype(np.uint8)

        if mode != "box_rect":
            kc = cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (close_k, close_k))
            mask = cv2.morphologyEx(mask, cv2.MORPH_CLOSE, kc)
            mask = cv2.morphologyEx(mask, cv2.MORPH_OPEN, cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (2, 2)))
            n, lbl, st, _ = cv2.connectedComponentsWithStats((mask > 0).astype(np.uint8))
            clean = np.zeros_like(mask)
            if largest_only and n > 1:
                best_ci = 1 + int(np.argmax(st[1:, cv2.CC_STAT_AREA]))
                clean[lbl == best_ci] = 255
            else:
                for ci in range(1, n):
                    if st[ci, cv2.CC_STAT_AREA] >= min_cc:
                        clean[lbl == ci] = 255
            contours, _ = cv2.findContours(clean, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
            cv2.drawContours(clean, contours, -1, 255, thickness=cv2.FILLED)
        else:
            clean = mask
        rgb = cv2.cvtColor(fc, cv2.COLOR_BGR2RGB)
        return _png_bytes(np.dstack([rgb, clean]))

    # 1. Seated Aldore King Rain on throne (sm00, y=144..152s, cam=(756.8, 856.4))
    krain_png = _extract_overlay(
        0, [144.0, 146.0, 148.0, 150.0, 152.0], 756.8, 856.4,
        KRAIN_ANCHOR, (116, 116), (706, 472, 810, 588),
        mode="krain", min_cc=30,
    )
    # 2. Fallen Aldore soldier on slum street (sm02, y=208..212s, cam=(551.6, 858.5))
    dead_png = _extract_overlay(
        2, [208.0, 209.5, 211.0, 212.5], 551.6, 858.5,
        DEAD_ANCHOR, (58, 58), (512, 452, 608, 508),
        mode="dead", min_cc=20,
    )
    # 3. Diezell lying on prison floor (sm05, y=405.5..408.5s, cam=(698.9, 976.4))
    dzlie_png = _extract_overlay(
        5, [405.5, 406.5, 407.5, 408.5], 698.9, 976.4,
        DZLIE_ANCHOR, (58, 58), (638, 778, 742, 834),
        mode="bg_diff", diff_thr=26, min_cc=20,
    )
    # 4. Diezell in left prison bed (sm05, y=748.5..750.0s, cam=(553.7, 860.6))
    dzbed_png = _extract_overlay(
        5, [748.5, 749.0, 749.5, 773.5], 553.7, 860.6,
        DZBED_ANCHOR, (58, 84), (316, 554, 404, 696),
        mode="box_rect",
    )
    # 5. Maisie in right prison bed (sm05, y=742.5..744.5s, cam=(813.7, 860.6))
    msbed_png = _extract_overlay(
        5, [742.5, 743.5, 744.5, 753.5], 813.7, 860.6,
        MSBED_ANCHOR, (58, 84), (1000, 554, 1094, 700),
        mode="box_rect",
    )
    # 6. Empty right prison bed (sm05, y=784..786s, cam=(843.0, 860.6)) — covers baked Maisie ghost
    ebed_png = _extract_overlay(
        5, [784.0, 785.0, 786.0], 843.0, 860.6,
        MSBED_ANCHOR, (58, 84), (1000, 554, 1094, 700),
        mode="box_rect",
    )
    # 7. Blown-open earth escape crater in sm05 floor (y=816..819s, cam=(702.1, 862.7))
    hole_png = _extract_overlay(
        5, [816.0, 817.0, 818.0, 819.0], 702.1, 862.7,
        HOLE_ANCHOR, (132, 116), (595, 562, 810, 725),
        mode="hole", min_cc=40, close_k=5, largest_only=True,
    )
    # 8. Giant green Magitek Guard Mech boss (sm25, y=903.5..906.0s, cam=(562.1, 807.0))
    mech_png = _extract_overlay(
        25, [903.5, 904.5, 905.5, 906.0], 562.1, 807.0,
        MECH_ANCHOR, (174, 174), (440, 295, 686, 540),
        mode="mech", min_cc=40, close_k=5, largest_only=True,
    )

    # The open gate is visible only during the escort. Mirror clean flooring
    # across the guard in the left half of the doorway.
    cap.set(cv2.CAP_PROP_POS_FRAMES, 15240)
    ok, raw = cap.read()
    if not ok:
        raise ValueError("Missing open cell door")
    gate = cv2.resize(raw[36:], (640, 1099))[401:571, 232:410].copy()
    gate[93:, 30:80] = gate[93:, 88:138][:, ::-1]
    cap.set(cv2.CAP_PROP_POS_FRAMES, 21510)
    ok, raw = cap.read()
    if not ok:
        raise ValueError("Missing dining room")
    bowl = cv2.resize(raw[36:], (640, 1099))[386:417, 271:314]
    bowl = cv2.cvtColor(bowl, cv2.COLOR_BGR2RGBA)
    mask = np.zeros((31, 43), np.uint8)
    cv2.ellipse(mask, (21, 15), (19, 13), 0, 0, 360, 255, -1, cv2.LINE_AA)
    bowl[:, :, 3] = mask

    def with_bowl(image):
        sheet = np.zeros((image.shape[0]+31, image.shape[1], 4), np.uint8)
        sheet[:-31] = image
        sheet[-31:, :43] = bowl
        return _png_bytes(sheet)

    cap.release()
    return {
        FN_TITLE: render_title_ko_bytes("새벽 어둠을 달려라"),
        FN_KRAIN: krain_png,
        FN_DEAD: dead_png,
        FN_DZLIE: dzlie_png,
        FN_DZBED: dzbed_png,
        FN_MSBED: msbed_png,
        FN_EBED: ebed_png,
        FN_GATE: with_bowl(cv2.cvtColor(
            np.hstack((gate, _sm(5)[1015:1185, 610:788])), cv2.COLOR_BGR2RGBA)),
        FN_HOLE: with_bowl(np.asarray(Image.open(io.BytesIO(hole_png)).convert("RGBA"))),
        FN_FIRE: _png_bytes(aura(28165, (532, 222, 216, 174), (176, 142))),
        FN_MECH: mech_png,
    }


# ---------------------------------------------------------------------------
# Multi-chunk document merger (supports unique chunks AND switch-gated revisits)
# ---------------------------------------------------------------------------

def merge_chunk_specs(
    chunks: list[dict[str, Any]],
    extra_resources: list[dict[str, Any]],
    extra_files: dict[str, bytes],
    tellers: dict[int, str],
) -> dict[str, Any]:
    """Compile N sequential chunk specs (possibly revisiting a map_id via switch) into one multi-map doc.

    Each entry in `chunks` is:
      {
        "spec": <high-level compile_scene_spec dict>,
        "switch": (switch_id, enable_val) | None,   # required if map_id is visited more than once
        "director_eid": int (default 200000),
        "strip_end_scene": bool (True for all chunks except the final one),
      }
    """
    compiled = []
    for ch in chunks:
        spec = dict(ch["spec"])
        spec["tellers"] = tellers
        if extra_resources:
            spec["extra_resources"] = extra_resources
        _, txt_b, tel_b, doc = ebc.compile_scene_spec(spec)
        compiled.append((ch, txt_b, tel_b, doc))

    base_doc = compiled[0][3]
    tel_bytes = compiled[0][2]
    start_map = int(base_doc["start_map"])
    start_x = int(base_doc["start_x"])
    start_y = int(base_doc["start_y"])
    start_dir = int(base_doc["start_dir"])

    # Group events per map_id
    maps_by_id: dict[int, dict[str, Any]] = {
        m["map_id"]: {"map_id": m["map_id"], "width": m["width"], "height": m["height"], "events": []}
        for m in base_doc["maps"]
    }
    directors_by_mid: dict[int, list[dict[str, Any]]] = {}
    actors_by_mid: dict[int, dict[int, dict[str, Any]]] = {}

    for ch, _, _, doc in compiled:
        mid = int(ch["spec"]["map_id"])
        tm = next(m for m in doc["maps"] if m["map_id"] == mid)
        director = tm["events"][0]
        director["event_id"] = int(ch.get("director_eid", 200000))
        if ch.get("switch") is not None:
            sw_id, sw_en = ch["switch"]
            director["pages"][0]["switches"] = [{"switch_id": int(sw_id), "enable": int(sw_en)}]
        if ch.get("strip_end_scene", False):
            director["pages"][0]["script"] = [c for c in director["pages"][0]["script"] if c["op"] != "end_scene"]
        directors_by_mid.setdefault(mid, []).append(director)
        amap = actors_by_mid.setdefault(mid, {})
        for ev in tm["events"][1:]:
            eid = int(ev["event_id"])
            if eid not in amap:
                amap[eid] = ev

    merged_maps = []
    for m in base_doc["maps"]:
        mid = m["map_id"]
        dirs = directors_by_mid.get(mid, [])
        # Put switch==1 director first (matching native FFBE & make_775_custom_b_cpks)
        dirs.sort(key=lambda d: int(d["event_id"]))
        acts = [actors_by_mid[mid][k] for k in sorted(actors_by_mid.get(mid, {}))]
        merged_maps.append({
            "map_id": mid,
            "width": m["width"],
            "height": m["height"],
            "events": dirs + acts,
        })

    all_lines: list[str] = []
    for _, txt_b, _, _ in compiled:
        all_lines.extend(ln for ln in txt_b.decode("utf-8").split("\r\n") if ln)

    return {
        "version": ebc.DEFAULT_VERSION,
        "start_map": start_map,
        "start_x": start_x,
        "start_y": start_y,
        "start_dir": start_dir,
        "extra_resources": extra_resources,
        "maps": merged_maps,
        "event_text": ("\r\n".join(all_lines) + "\r\n").encode("utf-8"),
        "event_teller": tel_bytes,
        "extra_files": extra_files,
    }


# ---------------------------------------------------------------------------
# Scene 1: 398780101 — 산더미 같은 부의 유산 (sm00 -> sm01 -> sm02, 49 dlgs)
# ---------------------------------------------------------------------------

def build_398780101(scene_json: dict[str, Any], sprites: dict[str, bytes]) -> dict[str, Any]:
    dmap = _dmap(scene_json)
    tellers = _tellers(scene_json)
    extra_res = [
        {"id": 1, "name": FN_KRAIN},
        {"id": 2, "name": FN_DEAD},
        {"id": 3, "name": FN_TITLE},
    ]

    # Part 1: sm00 (aldore_palace_throne_hall), d1..d40, BGM 400210
    p1 = {
        "version": ebc.DEFAULT_VERSION,
        "map_id": 0,
        "base_map_cpk": MAP_298781_CPK,
        "start_tile": (10, 24),
        "start_dir": "down",
        "camera": {"pos": (555, 1435)},
        "bgm": "la210_la2_a002_town_S.acb",
        "bgm_fade": 30,
        "fade_in": {"rgb": (0, 0, 0), "speed": 2, "layer": 3, "hold": 30},
        "fade_out": False,
        "letterbox": True,
        "actors": [
            _npc("nichol", 200001, NPC_NICHOL, _p64(552, 1290), "left", size=(64, 64)),
            _npc("sakura", 200002, NPC_SAKURA, _p64(956, 1311), "right", size=(64, 64)),
            _npc("krain_stand", 200003, NPC_KING_RAIN, _p64(759, 566), "down", size=(64, 64), visible=False),
            _obj("krain_sit", 200004, 1, KRAIN_ANCHOR, size=(116, 116), visible=True),
            # Left wing special Aldore soldiers (d1..d5)
            _npc("sp_sol1", 200005, NPC_SOLDIER, _p58(430, 1272), "right"),
            _npc("sp_sol2", 200006, NPC_SOLDIER, _p58(408, 1304), "right"),
            # Right wing messenger Aldore soldiers (d6..d11)
            _npc("ms_sol1", 200007, NPC_SOLDIER, _p58(1066, 1274), "left"),
            _npc("ms_sol2", 200008, NPC_SOLDIER, _p58(1096, 1316), "left"),
            # Two patrol soldiers arriving behind Nichol & Sakura before d39 (hidden until offscreen entry south of cam_y=850)
            _npc("rep_sol1", 200009, NPC_SOLDIER, _p58(722, 1520), "up", visible=False),
            _npc("rep_sol2", 200010, NPC_SOLDIER, _p58(791, 1520), "up", visible=False),
        ],
        "steps": [
            {"wait": 85},
            _say(dmap, "210001"),
            {"wait": 14},
            {"parallel": [
                _say(dmap, "210002"),
                {"wait": 30},
                {"dir": "nichol", "facing": "left"},
            ]},
            {"wait": 14},
            _say(dmap, "210003"),
            {"wait": 12},
            _say(dmap, "210004"),
            {"wait": 12},
            _say(dmap, "210005"),
            {"wait": 14},
            # Special soldiers depart down -> right -> south; Nichol turns down at t=30.0s before camera pans right
            {"parallel": [
                {"move": "sp_sol1", "to_pos": _p58(430, 1486), "speed": 18},
                {"move": "sp_sol2", "to_pos": _p58(408, 1495), "speed": 18},
            ]},
            {"dir": "nichol", "facing": "down", "sync": True},
            {"parallel": [
                {"move": "sp_sol1", "to_pos": _p58(752, 1486), "speed": 20},
                {"move": "sp_sol2", "to_pos": _p58(752, 1495), "speed": 20},
                {"wait": 115},
                {"camera": {"to_pos": (960, 1433), "speed": 17}},
            ]},
            {"parallel": [
                {"move": "sp_sol1", "to_pos": _p58(752, 1780), "speed": 24},
                {"move": "sp_sol2", "to_pos": _p58(752, 1780), "speed": 24},
            ]},
            {"wait": 12},
            _say(dmap, "210006"),
            {"wait": 12},
            _say(dmap, "210007"),
            {"wait": 12},
            _say(dmap, "210008"),
            {"wait": 14},
            _say(dmap, "210009"),
            {"wait": 14},
            _say(dmap, "210010"),
            {"wait": 12},
            _say(dmap, "210011"),
            {"wait": 10},
            # Messenger soldiers start leaving while Sakura stays right, then Sakura turns down before camera pans left
            {"parallel": [
                {"move": "ms_sol1", "to_pos": _p58(1066, 1490), "speed": 18},
                {"move": "ms_sol2", "to_pos": _p58(1096, 1495), "speed": 18},
            ]},
            {"dir": "sakura", "facing": "down", "sync": True},
            {"wait": 95},
            {"parallel": [
                {"move": "ms_sol1", "to_pos": _p58(752, 1490), "speed": 22},
                {"move": "ms_sol2", "to_pos": _p58(752, 1495), "speed": 22},
                {"camera": {"to_pos": (757, 1435), "speed": 15}},
                {"move": "nichol", "to_pos": _p64(729, 1286), "speed": 16},
                {"move": "sakura", "to_pos": _p64(790, 1312), "speed": 16},
            ]},
            {"parallel": [
                {"move": "ms_sol1", "to_pos": _p58(752, 1780), "speed": 24},
                {"move": "ms_sol2", "to_pos": _p58(752, 1780), "speed": 24},
                {"dir": "nichol", "facing": "right"},
                {"dir": "sakura", "facing": "left"},
            ]},
            {"wait": 12},
            _say(dmap, "210012"),
            {"wait": 12},
            _say(dmap, "210013"),
            {"wait": 10},
            {"dir": "nichol", "facing": "up", "sync": True},
            {"parallel": [
                _say(dmap, "210014"),
                {"wait": 24},
                {"dir": "sakura", "facing": "up"},
            ]},
            {"wait": 10},
            # Both walk north up main hall (1286/1312 -> 990/1020) with camera (1435 -> 1211 in 2.5s, speed=15)
            {"parallel": [
                {"camera": {"to_pos": (757, 1211), "speed": 15}},
                {"move": "nichol", "to_pos": _p64(729, 990), "speed": 18},
                {"move": "sakura", "to_pos": _p64(790, 1020), "speed": 18},
                {"wait": 18},
                _say(dmap, "210015"),
            ]},
            {"dir": "nichol", "facing": "up", "sync": False},
            {"dir": "sakura", "facing": "left", "sync": True},
            {"wait": 12},
            {"dir": "nichol", "facing": "right", "sync": True},
            _say(dmap, "210016"),
            {"wait": 12},
            _say(dmap, "210017"),
            {"wait": 12},
            _say(dmap, "210018"),
            {"wait": 12},
            {"emote": "sakura", "kind": "sweat", "frames": 45, "offset_x": 0, "offset_y": -10},
            {"wait": 24},
            _say(dmap, "210019"),
            {"wait": 12},
            _say(dmap, "210020"),
            {"wait": 12},
            _say(dmap, "210021"),
            {"wait": 12},
            _say(dmap, "210022"),
            {"wait": 12},
            _say(dmap, "210023"),
            {"wait": 12},
            _say(dmap, "210024"),
            {"wait": 12},
            _say(dmap, "210025"),
            {"wait": 12},
            _say(dmap, "210026"),
            {"wait": 12},
            _say(dmap, "210027"),
            {"wait": 12},
            _say(dmap, "210028"),
            {"wait": 12},
            _say(dmap, "210029"),
            {"wait": 4},
            # Camera pans up to King Rain on throne (1211 -> 940, speed=26); EM#1 (...) -> EM#2 (idea) -> Rain stands!
            {"camera": {"to_pos": (757, 940), "speed": 26}},
            {"wait": 10},
            {"emote": "krain_sit", "kind": "silence", "frames": 70, "offset_x": 0, "offset_y": -20},
            {"wait": 45},
            {"emote": "krain_sit", "kind": "idea", "frames": 45, "offset_x": 0, "offset_y": -20},
            {"wait": 25},
            {"swap_pose": ("krain_sit", "krain_stand")},
            {"wait": 12},
            _say(dmap, "210030"),
            {"wait": 8},
            # Nichol & Sakura rush up stairs while camera pans up (940 -> 850 in 1.5s, speed=10)
            {"parallel": [
                {"camera": {"to_pos": (757, 850), "speed": 10}},
                {"move": "nichol", "to_pos": _p64(726, 824), "speed": 24},
                {"move": "sakura", "to_pos": _p64(787, 852), "speed": 24},
                _say(dmap, "210031"),
            ]},
            {"wait": 10},
            _say(dmap, "210032"),
            {"wait": 10},
            {"parallel": [
                {"move": "nichol", "to_pos": _p64(727, 801), "speed": 14},
                _say(dmap, "210033"),
            ]},
            {"wait": 12},
            {"parallel": [
                {"move": "sakura", "to_pos": _p64(787, 823), "speed": 14},
                _say(dmap, "210034"),
            ]},
            {"wait": 12},
            # EM#3 sweat over King Rain before d35
            {"emote": "krain_stand", "kind": "sweat", "frames": 50, "offset_x": 0, "offset_y": -10},
            {"wait": 30},
            _say(dmap, "210035"),
            {"wait": 36},
            # King Rain sits back down onto throne; Nichol & Sakura glance at each other at 168s before d36
            {"swap_pose": ("krain_stand", "krain_sit")},
            {"dir": "nichol", "facing": "right", "sync": False},
            {"dir": "sakura", "facing": "left", "sync": True},
            {"wait": 75},
            {"dir": "nichol", "facing": "up", "sync": False},
            {"dir": "sakura", "facing": "up", "sync": True},
            {"wait": 10},
            _say(dmap, "210036"),
            {"wait": 14},
            _say(dmap, "210037"),
            {"wait": 14},
            _say(dmap, "210038"),
            {"wait": 10},
            # Nichol & Sakura turn down as 2 soldiers arrive behind them
            {"show": "rep_sol1", "sync": False},
            {"show": "rep_sol2", "sync": True},
            {"parallel": [
                {"camera": {"to_pos": (757, 912), "speed": 14}},
                {"move": "rep_sol1", "to_pos": _p58(722, 908), "speed": 56},
                {"move": "rep_sol2", "to_pos": _p58(791, 908), "speed": 56},
                {"wait": 24},
                {"dir": "nichol", "facing": "down"},
                {"dir": "sakura", "facing": "down"},
            ]},
            {"parallel": [
                {"emote": "rep_sol1", "kind": "silence", "frames": 50, "offset_x": 0, "offset_y": -10},
                {"emote": "rep_sol2", "kind": "silence", "frames": 50, "offset_x": 0, "offset_y": -10},
            ]},
            {"wait": 35},
            {"parallel": [
                {"emote": "nichol", "kind": "exclamation", "frames": 50, "offset_x": 0, "offset_y": -10},
                {"emote": "sakura", "kind": "exclamation", "frames": 50, "offset_x": 0, "offset_y": -10},
            ]},
            {"wait": 45},
            # Keep the reporting soldiers clear of the lower panel.
            {"camera": {"to_pos": (757, 846), "speed": 14}},
            {"wait": 12},
            _say(dmap, "210039"),
            {"wait": 14},
            _say(dmap, "210040"),
            {"wait": 65},
            {"letterbox": False},
            {"bgm_fadeout": 60},
            {"fade": "out", "rgb": (0, 0, 0), "speed": 2, "layer": 3, "hold": 40},
            _move_map_cmd(1, 10, 14, ebc.DIR_DOWN),
        ],
    }

    # Part 2: sm01 (aldore_factory_exterior), no dialogue, slow horizontal pan (534->790), BGM bg_Factory
    p2 = {
        "version": ebc.DEFAULT_VERSION,
        "map_id": 1,
        "base_map_cpk": MAP_298781_CPK,
        "start_tile": (10, 14),
        "start_dir": "down",
        "camera": {"pos": (534, 798)},
        "bgm": "bg_Factory.acb",
        "bgm_fade": 30,
        "fade_in": {"rgb": (0, 0, 0), "speed": 2, "layer": 3, "hold": 20},
        "fade_out": False,
        "letterbox": False,
        "actors": [],
        "steps": [
            {"wait": 45},
            {"camera": {"to_pos": (790, 798), "speed": 4}},
            {"wait": 15},
            {"bgm_fadeout": 60},
            {"fade": "out", "rgb": (0, 0, 0), "speed": 2, "layer": 3, "hold": 30},
            _move_map_cmd(2, 10, 21, ebc.DIR_UP),
        ],
    }

    # Part 3: sm02 (aldore_slum_street), d41..d49, BGM 400306, ends with event_title '새벽 어둠을 달려라'
    p3 = {
        "version": ebc.DEFAULT_VERSION,
        "map_id": 2,
        "base_map_cpk": MAP_298781_CPK,
        "start_tile": (10, 21),
        "start_dir": "up",
        "camera": {"pos": (553, 1236)},
        "bgm": "la306_dungeon_sewer1.acb",
        "bgm_fade": 30,
        "fade_in": {"rgb": (0, 0, 0), "speed": 2, "layer": 3, "hold": 25},
        "fade_out": {"rgb": (0, 0, 0), "speed": 2, "layer": 3, "hold": 40},
        "letterbox": False,
        "actors": [
            # Townswoman walks in from south offscreen (1520 -> 1195)
            _npc("woman", 200001, NPC_TOWNSWOMAN, _p58(546, 1520), "up"),
            # Diezell standing over fallen soldier facing up
            _npc("diezell", 200002, NPC_DIEZELL, _p58(546, 567), "up"),
            # Fallen Aldore soldier lying behind Diezell
            _obj("dead_sol", 200003, 2, DEAD_ANCHOR, size=(58, 58), visible=True, layer=1),
        ],
        "steps": [
            {"wait": 15},
            {"move": "woman", "to_pos": _p58(546, 1195), "speed": 16},
            {"wait": 10},
            # EM#8 (!) over townswoman
            {"emote": "woman", "kind": "exclamation", "frames": 50, "offset_x": 0, "offset_y": -10},
            {"wait": 24},
            {"letterbox": True},
            {"wait": 10},
            _say(dmap, "210041"),
            {"wait": 12},
            # Woman walks north (1195 -> 901) with camera (1236 -> 1087 in 2.5s, speed=10); EM#9 (...)
            {"parallel": [
                {"camera": {"to_pos": (553, 1087), "speed": 10}},
                {"move": "woman", "to_pos": _p58(546, 901), "speed": 16},
            ]},
            {"wait": 12},
            {"emote": "woman", "kind": "silence", "frames": 65, "offset_x": 0, "offset_y": -10},
            {"wait": 40},
            _say(dmap, "210042"),
            {"wait": 10},
            # Camera pans up to reveal Diezell + dead soldier (1087 -> 860 in 2.2s, speed=17); Diezell stays up until d43!
            {"parallel": [
                {"camera": {"to_pos": (552, 860), "speed": 17}},
                {"move": "woman", "to_pos": _p58(546, 779), "speed": 12},
            ]},
            {"wait": 14},
            {"dir": "diezell", "facing": "down", "sync": True},
            _say(dmap, "210043"),
            {"wait": 12},
            # Woman steps back in terror (779 -> 836) during d44
            {"parallel": [
                {"move": "woman", "to_pos": _p58(546, 836), "speed": 10, "face_dir": False},
                _say(dmap, "210044"),
            ]},
            {"wait": 12},
            _say(dmap, "210045"),
            {"wait": 10},
            # Diezell steps forward (567 -> 600); woman screams & flees south offscreen!
            {"parallel": [
                {"move": "diezell", "to_pos": _p58(546, 600), "speed": 14},
                {"move": "woman", "to_pos": _p58(546, 1520), "speed": 30},
                _say(dmap, "210046"),
            ]},
            {"wait": 10},
            _say(dmap, "210047"),
            {"wait": 10},
            {"camera": {"to_pos": (552, 800), "speed": 10}},
            _say(dmap, "210048"),
            {"wait": 12},
            _say(dmap, "210049"),
            {"wait": 14},
            {"letterbox": False},
            # Diezell turns and runs down -> east offscreen (matches 9.4s post-dlg)
            {"move": "diezell", "to_pos": _p58(546, 825), "speed": 16},
            {"move": "diezell", "to_pos": _p58(940, 825), "speed": 22},
            {"wait": 45},
            # Episode title banner '새벽 어둠을 달려라'
            {"event_title": FN_TITLE, "frames": 120},
            {"wait": 75},
            {"bgm_fadeout": 60},
        ],
    }

    return merge_chunk_specs(
        [
            {"spec": p1, "strip_end_scene": True},
            {"spec": p2, "strip_end_scene": True},
            {"spec": p3, "strip_end_scene": False},
        ],
        extra_res,
        {FN_KRAIN: sprites[FN_KRAIN], FN_DEAD: sprites[FN_DEAD], FN_TITLE: sprites[FN_TITLE]},
        tellers,
    )


# ---------------------------------------------------------------------------
# Scene 2: 398780102 — 투항 (sm03, 5 dlgs, BGM 400317)
# ---------------------------------------------------------------------------

def build_398780102(scene_json: dict[str, Any], sprites: dict[str, bytes]) -> dict[str, Any]:
    dmap = _dmap(scene_json)
    tellers = _tellers(scene_json)
    extra_res = [{"id": 1, "name": FN_DZLIE}, {"id": 2, "name": FN_DEAD}]

    spec = {
        "version": ebc.DEFAULT_VERSION,
        "map_id": 3,
        "base_map_cpk": MAP_298781_CPK,
        "start_tile": (10, 14),
        "start_dir": "down",
        "camera": {"pos": (547, 1358)},
        "bgm": "la317_dungeon_ruins1.acb",
        "bgm_fade": 30,
        "fade_in": {"rgb": (0, 0, 0), "speed": 2, "layer": 3, "hold": 25},
        "fade_out": {"rgb": (0, 0, 0), "speed": 2, "layer": 3, "hold": 40},
        "letterbox": False,
        "tellers": tellers,
        "extra_resources": extra_res,
        "actors": [
            _npc("diezell", 200001, NPC_DIEZELL, _p58(548, 1340), "up"),
            _obj("dz_down", 200002, 1, _p58(526, 780), size=(58, 58), visible=False),
            # 5 Aldore soldiers hidden until camera pans north (offscreen south at y=1520..1680)
            _npc("sol_c", 200003, NPC_SOLDIER, _p58(546, 1680), "up", visible=False),
            _npc("sol_l1", 200004, NPC_SOLDIER, _p58(488, 1520), "up", visible=False),
            _npc("sol_r1", 200005, NPC_SOLDIER, _p58(604, 1520), "up", visible=False),
            _npc("sol_l2", 200006, NPC_SOLDIER, _p58(488, 1600), "up", visible=False),
            _npc("sol_r2", 200007, NPC_SOLDIER, _p58(604, 1600), "up", visible=False),
            _obj("sol_ko", 200008, 2, _p58(546, 795), size=(58, 58), visible=False, layer=1),
        ],
        "steps": [
            {"wait": 90},
            # Opening: fast pan up (1358 -> 838 in 1.6s, speed=54) as Diezell sprints into dead-end pipe wall!
            {"parallel": [
                {"camera": {"to_pos": (547, 838), "speed": 54}},
                {"move": "diezell", "to_pos": _p58(548, 565), "speed": 76},
            ]},
            # EM#1 (!) over Diezell hitting dead end
            {"emote": "diezell", "kind": "exclamation", "frames": 45, "offset_x": 0, "offset_y": -10},
            {"wait": 30},
            {"letterbox": True},
            {"wait": 10},
            {"dir": "diezell", "facing": "down", "sync": True},
            _say(dmap, "210001"),
            {"wait": 10},
            # Reveal 5 soldiers offscreen south (y>=1520, cam_y=838 -> dy>=682 > 568) and march up in 2 columns!
            {"show": "sol_l1", "sync": False},
            {"show": "sol_r1", "sync": False},
            {"show": "sol_l2", "sync": False},
            {"show": "sol_r2", "sync": False},
            {"show": "sol_c", "sync": True},
            {"parallel": [
                {"camera": {"to_pos": (547, 916), "speed": 10}},
                {"move": "sol_l1", "to_pos": _p58(488, 818), "speed": 58},
                {"move": "sol_r1", "to_pos": _p58(604, 828), "speed": 58},
                {"move": "sol_l2", "to_pos": _p58(488, 895), "speed": 58},
                {"move": "sol_r2", "to_pos": _p58(604, 895), "speed": 58},
                {"move": "sol_c", "to_pos": _p58(546, 940), "speed": 58},
            ]},
            {"parallel": [
                {"move": "sol_l2", "to_pos": _p58(430, 773), "speed": 26},
                {"move": "sol_r2", "to_pos": _p58(662, 771), "speed": 26},
                {"move": "sol_c", "to_pos": _p58(546, 800), "speed": 26},
            ]},
            {"wait": 10},
            _say(dmap, "210002"),
            {"wait": 10},
            # Fight! Sol_c knocked down; 4 soldiers swarm tight around Diezell at y=580, then pin her down!
            {"se": 211},
            {"swap_pose": ("sol_c", "sol_ko")},
            {"parallel": [
                {"move": "sol_l1", "to_pos": _p58(518, 600), "speed": 34},
                {"move": "sol_r1", "to_pos": _p58(578, 600), "speed": 34},
                {"move": "sol_l2", "to_pos": _p58(518, 645), "speed": 34},
                {"move": "sol_r2", "to_pos": _p58(578, 645), "speed": 34},
            ]},
            {"wait": 24},
            {"se": 211},
            {"move": "diezell", "to_pos": _p58(526, 780), "speed": 36},
            {"teleport": "dz_down", "to_pos": _p58(526, 780)},
            {"swap_pose": ("diezell", "dz_down")},
            {"parallel": [
                {"move": "sol_l2", "to_pos": _p58(459, 707), "speed": 24},
                {"move": "sol_r2", "to_pos": _p58(550, 624), "speed": 24},
                {"move": "sol_l1", "to_pos": _p58(502, 785), "speed": 24},
                {"move": "sol_r1", "to_pos": _p58(596, 825), "speed": 24},
            ]},
            {"dir": "sol_r2", "facing": "down", "sync": False},
            {"dir": "sol_l2", "facing": "right", "sync": True},
            {"wait": 12},
            _say(dmap, "210003"),
            {"wait": 14},
            _say(dmap, "210004"),
            {"wait": 14},
            _say(dmap, "210005"),
            {"wait": 36},
            {"letterbox": False},
            {"bgm_fadeout": 60},
        ],
    }
    return merge_chunk_specs(
        [{"spec": spec, "strip_end_scene": False}],
        extra_res,
        {FN_DZLIE: sprites[FN_DZLIE], FN_DEAD: sprites[FN_DEAD]},
        tellers,
    )


# ---------------------------------------------------------------------------
# Scene 3: 398780201 — 목격자 (sm04 -> sm05, 25 dlgs, BGM 400104 -> 400304)
# ---------------------------------------------------------------------------

def build_398780201(scene_json: dict[str, Any], sprites: dict[str, bytes]) -> dict[str, Any]:
    dmap = _dmap(scene_json)
    tellers = _tellers(scene_json)
    extra_res = [{"id": 1, "name": FN_DZLIE}]

    # Part 1: sm04 (aldore_interrogation_room), d1..d22
    p1 = {
        "version": ebc.DEFAULT_VERSION,
        "map_id": 4,
        "base_map_cpk": MAP_298781_CPK,
        "start_tile": (11, 14),
        "start_dir": "down",
        "camera": {"pos": (569, 795)},
        "bgm": "la104_event_wrongness.acb",
        "bgm_fade": 30,
        "fade_in": {"rgb": (0, 0, 0), "speed": 2, "layer": 3, "hold": 25},
        "fade_out": False,
        "letterbox": False,
        "actors": [
            _npc("diezell", 200001, NPC_DIEZELL, _p58(668, 514), "down"),
            _npc("interrogator", 200002, NPC_SOLDIER, _p58(664, 704), "up"),
            _npc("guard_l", 200003, NPC_SOLDIER, _p58(461, 470), "down"),
            _npc("guard_r", 200004, NPC_SOLDIER, _p58(868, 470), "down"),
            # Young soldier & hooded witness enter lower hallway from west offscreen
            _npc("young_sol", 200005, NPC_SOLDIER, _p58(260, 895), "right"),
            _npc("hooded", 200006, NPC_HOODED, _p58(190, 895), "right"),
        ],
        "steps": [
            # Opening pan right (569 -> 668 in 2.8s, speed=6)
            {"camera": {"to_pos": (668, 795), "speed": 6}},
            # EM#1 (...) over Diezell before d1
            {"emote": "diezell", "kind": "silence", "frames": 55, "offset_x": 0, "offset_y": -10},
            {"wait": 30},
            {"letterbox": True},
            {"wait": 10},
            _say(dmap, "210001"),
            {"wait": 14},
            _say(dmap, "210002"),
            {"wait": 12},
            {"move": "interrogator", "to_pos": _p58(664, 662), "speed": 14},
            {"wait": 10},
            _say(dmap, "210003"),
            {"wait": 14},
            {"emote": "diezell", "kind": "silence", "frames": 65, "offset_x": 0, "offset_y": -10},
            {"wait": 40},
            _say(dmap, "210004"),
            {"wait": 10},
            _say(dmap, "210005"),
            {"wait": 12},
            {"parallel": [
                _say(dmap, "210006"),
                {"wait": 40},
                {"move": "interrogator", "to_pos": _p58(712, 662), "speed": 14},
            ]},
            {"wait": 10},
            {"parallel": [
                _say(dmap, "210007"),
                {"move": "interrogator", "to_pos": _p58(612, 662), "speed": 14},
            ]},
            {"dir": "interrogator", "facing": "left", "sync": True},
            {"wait": 10},
            _say(dmap, "210008"),
            {"wait": 12},
            _say(dmap, "210009"),
            {"wait": 12},
            {"move": "interrogator", "to_pos": _p58(664, 662), "speed": 14},
            {"dir": "interrogator", "facing": "up", "sync": True},
            _say(dmap, "210010"),
            {"wait": 12},
            _say(dmap, "210011"),
            {"wait": 14},
            # BGM switches to 400304 as camera pans down (801 -> 946) & witness arrives
            {"bgm": "la304_dungeon_tower1.acb", "fade": 20},
            {"parallel": [
                {"camera": {"to_pos": (668, 946), "speed": 12}},
                {"move": "young_sol", "to_pos": _p58(706, 895), "speed": 24},
                {"move": "hooded", "to_pos": _p58(634, 895), "speed": 24},
            ]},
            {"dir": "young_sol", "facing": "up", "sync": False},
            {"dir": "hooded", "facing": "up", "sync": False},
            {"dir": "interrogator", "facing": "down", "sync": True},
            {"parallel": [
                _say(dmap, "210012"),
                {"wait": 24},
                {"emote": "diezell", "kind": "exclamation", "frames": 50, "offset_x": 0, "offset_y": -10},
            ]},
            {"dir": "young_sol", "facing": "left", "sync": True},
            {"wait": 12},
            _say(dmap, "210013"),
            {"wait": 12},
            {"emote": "hooded", "kind": "silence", "frames": 65, "offset_x": 0, "offset_y": -10},
            {"wait": 40},
            _say(dmap, "210014"),
            {"dir": "young_sol", "facing": "up", "sync": True},
            {"wait": 10},
            _say(dmap, "210015"),
            {"wait": 10},
            _say(dmap, "210016"),
            {"wait": 10},
            # EM#5 (!) over Diezell in gap d16->d17 (367.4..368.7s)
            {"emote": "diezell", "kind": "exclamation", "frames": 50, "offset_x": 0, "offset_y": -10},
            {"wait": 24},
            {"parallel": [
                {"move": "diezell", "to_pos": _p58(519, 514), "speed": 24},
                _say(dmap, "210017"),
            ]},
            {"dir": "diezell", "facing": "down", "sync": True},
            {"wait": 10},
            _say(dmap, "210018"),
            {"wait": 10},
            # Hooded witness & young soldier exit west; Diezell rushes down to glass (515,725), guards flank her closely!
            {"dir": "interrogator", "facing": "left", "sync": True},
            {"parallel": [
                {"move": "hooded", "to_pos": _p58(200, 895), "speed": 22},
                {"move": "young_sol", "to_pos": _p58(240, 895), "speed": 22},
                {"move": "diezell", "to_pos": _p58(515, 725), "speed": 30},
                {"move": "guard_l", "to_pos": _p58(475, 710), "speed": 32},
                {"move": "guard_r", "to_pos": _p58(555, 710), "speed": 34},
                {"move": "interrogator", "to_pos": _p58(655, 735), "speed": 18, "face_dir": False},
                _say(dmap, "210019"),
            ]},
            {"dir": "interrogator", "facing": "down", "sync": True},
            {"wait": 14},
            _say(dmap, "210020"),
            {"wait": 12},
            # Camera pans left (668 -> 552) as interrogator walks in front of Diezell
            {"parallel": [
                {"camera": {"to_pos": (552, 946), "speed": 12}},
                {"move": "interrogator", "to_pos": _p58(555, 750), "speed": 16},
                _say(dmap, "210021"),
            ]},
            {"dir": "interrogator", "facing": "up", "sync": True},
            {"wait": 12},
            _say(dmap, "210022"),
            {"wait": 24},
            {"letterbox": False},
            {"bgm_fadeout": 60},
            {"fade": "out", "rgb": (0, 0, 0), "speed": 2, "layer": 3, "hold": 40},
            _move_map_cmd(5, 14, 24, ebc.DIR_LEFT),
        ],
    }

    # Part 2: sm05 (prison_cell_block), d23..d25 (escort by two grey-helmet prison guards)
    p2 = {
        "version": ebc.DEFAULT_VERSION,
        "map_id": 5,
        "base_map_cpk": MAP_298781_CPK,
        "start_tile": (14, 24),
        "start_dir": "left",
        "camera": {"pos": (832, 1385)},
        "fade_in": {"rgb": (0, 0, 0), "speed": 2, "layer": 3, "hold": 25},
        "fade_out": {"rgb": (0, 0, 0), "speed": 2, "layer": 3, "hold": 40},
        "letterbox": False,
        "actors": [
            _npc("diezell", 200001, NPC_DIEZELL, _p58(830, 1310), "left"),
            _npc("guard1", 200002, NPC_GUARD, _p58(795, 1270), "left"),
            _npc("guard2", 200003, NPC_GUARD, _p58(810, 1350), "left"),
            _obj("dz_lie", 200004, 1, (DZLIE_ANCHOR[0] + CELL_SHIFT_X, DZLIE_ANCHOR[1]), size=(58, 58), visible=False),
        ],
        "steps": [
            {"wait": 10},
            # Escort walks left along corridor with camera (832 -> 700 -> 758 -> up to 1155 -> 700 -> 976)
            {"parallel": [
                {"camera": {"to_pos": (758, 1385), "speed": 18}},
                {"move": "guard1", "to_pos": _p58(685, 1270), "speed": 18},
                {"move": "diezell", "to_pos": _p58(720, 1310), "speed": 18},
                {"move": "guard2", "to_pos": _p58(700, 1350), "speed": 18},
            ]},
            {"wait": 45},
            {"wait": 15},
            {"parallel": [
                {"camera": {"to_pos": (758, 1155), "speed": 18}},
                {"move": "guard1", "to_pos": _p58(668, 1145), "speed": 22},
                {"move": "diezell", "to_pos": _p58(700, 1145), "speed": 22},
                {"move": "guard2", "to_pos": _p58(732, 1145), "speed": 22},
            ]},
            {"se": 211},
            {"move": "diezell", "to_pos": _p58(748, 805), "speed": 30},
            {"swap_pose": ("diezell", "dz_lie")},
            {"wait": 30},
            # Guards depart east; camera pans up into cell (1155 -> 976)
            {"parallel": [
                {"camera": {"to_pos": (758, 976), "speed": 12}},
                {"move": "guard1", "to_pos": _p58(1180, 1155), "speed": 20},
                {"move": "guard2", "to_pos": _p58(1220, 1155), "speed": 20},
            ]},
            {"wait": 20},
            {"letterbox": True},
            {"wait": 10},
            _say(dmap, "210023"),
            {"wait": 20},
            {"teleport": "diezell", "to_pos": _p58(756, 771)},
            {"dir": "diezell", "facing": "left", "sync": True},
            {"swap_pose": ("dz_lie", "diezell")},
            {"wait": 14},
            _say(dmap, "210024"),
            {"wait": 16},
            {"dir": "diezell", "facing": "up", "sync": True},
            {"wait": 10},
            _say(dmap, "210025"),
            {"wait": 40},
            {"letterbox": False},
        ],
    }

    return merge_chunk_specs(
        [
            {"spec": p1, "strip_end_scene": True},
            {"spec": p2, "strip_end_scene": False},
        ],
        extra_res,
        {FN_DZLIE: sprites[FN_DZLIE]},
        tellers,
    )


# ---------------------------------------------------------------------------
# Scene 4: 398780202 — 악연의 재회 (sm06->sm07->sm05->sm04(FB)->sm05, 29 dlgs)
# ---------------------------------------------------------------------------

def _bowl(name, eid, resource, pos, offset):
    return dict(_obj(name, eid, resource, pos, (43, 31), layer=3), scale=100, image_y=offset)


def build_398780202(scene_json: dict[str, Any], sprites: dict[str, bytes]) -> dict[str, Any]:
    dmap = _dmap(scene_json)
    tellers = _tellers(scene_json)

    # Part 1: sm06 (prison_outer_yard), d1, BGM 400306
    p1 = {
        "version": ebc.DEFAULT_VERSION,
        "map_id": 6,
        "base_map_cpk": MAP_298781_CPK,
        "start_tile": (10, 14),
        "start_dir": "down",
        "camera": {"pos": (552, 659)},
        "bgm": "la306_dungeon_sewer1.acb",
        "bgm_fade": 30,
        "fade_in": {"rgb": (0, 0, 0), "speed": 2, "layer": 3, "hold": 25},
        "fade_out": False,
        "letterbox": False,
        "actors": [
            _npc("diezell", 200001, NPC_DIEZELL, _p58(680, 511), "down"),
            _npc("pris1", 200002, NPC_PRIS0, _p58(347, 570), "right"),
            _npc("pris2", 200003, NPC_PRIS0, _p58(429, 572), "left"),
            # Two prisoners walk up from south and stop to talk
            _npc("pris3", 200004, NPC_PRIS2, _p58(705, 1180), "up"),
            _npc("pris4", 200005, NPC_PRIS3, _p58(705, 1280), "up"),
        ],
        "steps": [
            # Pan down (659 -> 821 in 3.0s, speed=9) as two prisoners walk up from south
            {"parallel": [
                {"camera": {"to_pos": (552, 821), "speed": 9}},
                {"move": "pris3", "to_pos": _p58(705, 804), "speed": 16},
            ]},
            {"dir": "pris3", "facing": "down", "sync": True},
            {"move": "pris4", "to_pos": _p58(705, 880), "speed": 18},
            {"move": "pris4", "to_pos": _p58(620, 804), "speed": 18},
            {"dir": "pris4", "facing": "right", "sync": False},
            {"dir": "pris3", "facing": "left", "sync": True},
            {"wait": 10},
            {"letterbox": True},
            {"wait": 10},
            _say(dmap, "210001"),
            {"wait": 24},
            {"letterbox": False},
            {"fade": "out", "rgb": (0, 0, 0), "speed": 2, "layer": 3, "hold": 30},
            _move_map_cmd(7, 10, 14, ebc.DIR_DOWN),
        ],
    }

    # Part 2: sm07 (prison_inner_courtyard / mess hall), d2
    p2 = {
        "version": ebc.DEFAULT_VERSION,
        "map_id": 7,
        "base_map_cpk": MAP_298781_CPK,
        "start_tile": (10, 14),
        "start_dir": "down",
        "camera": {"pos": (552, 793)},
        "fade_in": {"rgb": (0, 0, 0), "speed": 2, "layer": 3, "hold": 25},
        "fade_out": False,
        "letterbox": False,
        "actors": [
            _npc("diezell", 200001, NPC_DIEZELL, _p58(550, 577), "down"),
            _npc("guard", 200002, NPC_GUARD, _p58(547, 336), "down"),
            _bowl("meal", 200006, 1, (531, 617), 170),
            _bowl("plate1", 200007, 1, (205, 435), 170),
            _bowl("plate2", 200008, 1, (145, 480), 170),
            _npc("pris1", 200003, NPC_PRIS0, _p58(200, 460), "right"),
            _npc("pris2", 200004, NPC_PRIS2, _p58(140, 505), "right"),
            _npc("pris_sit", 200005, NPC_PRIS1, _p58(615, 1020), "down"),
        ],
        "steps": [
            {"wait": 45},
            {"parallel": [
                {"move": "pris1", "to_pos": _p58(860, 460), "speed": 16},
                {"move": "pris2", "to_pos": _p58(860, 505), "speed": 16},
                {"move": "plate1", "to_pos": (758, 425), "speed": 16, "face_dir": False},
                {"move": "plate2", "to_pos": (599, 487), "speed": 16, "face_dir": False},
                {"wait": 60},
                {"letterbox": True},
                _say(dmap, "210002"),
            ]},
            {"wait": 6},
            {"letterbox": False},
            {"fade": "out", "rgb": (0, 0, 0), "speed": 3, "layer": 3, "hold": 10},
            _move_map_cmd(5, 12, 14, ebc.DIR_DOWN),
        ],
    }

    # Shared actor roster on sm05 (escort guards are BOTH Aldore silver soldiers NPC_SOLDIER!)
    sm05_actors = [
        _npc("diezell", 200002, NPC_DIEZELL, _p58(519, 537), "up", visible=True),
        _npc("maisie", 200003, NPC_MAISIE, _p58(1160, 1314), "left", visible=True),
        _npc("guard", 200004, NPC_SOLDIER, _p58(1220, 1314), "left", visible=True),
        _npc("sol_esc", 200005, NPC_SOLDIER, _p58(1100, 1314), "left", visible=True),
        dict(_obj("closed_gate", 200007, 1, (668, 1015), (178, 170), layer=1), scale=100, image_x=178),
        dict(_obj("open_gate", 200006, 1, (668, 1015), (178, 170), visible=False, layer=1), scale=100),
    ]

    # Part 3a: sm05 (switch == 0), d3..d21 -> white fade to sm04 flashback!
    p3a = {
        "version": ebc.DEFAULT_VERSION,
        "map_id": 5,
        "base_map_cpk": MAP_298781_CPK,
        "start_tile": (12, 14),
        "start_dir": "down",
        "camera": {"pos": (756, 806)},
        "fade_in": {"rgb": (0, 0, 0), "speed": 2, "layer": 3, "hold": 25},
        "fade_out": False,
        "letterbox": True,
        "actors": sm05_actors,
        "steps": [
            {"wait": 16},
            _say(dmap, "210003"),
            {"wait": 10},
            # Diezell walks right inside cell (461 -> 519), faces right
            {"parallel": [
                {"move": "diezell", "to_pos": _p58(577, 540), "speed": 10},
                _say(dmap, "210004"),
            ]},
            {"dir": "diezell", "facing": "right", "sync": True},
            {"wait": 14},
            {"dir": "diezell", "facing": "down", "sync": True},
            _say(dmap, "210005"),
            {"wait": 14},
            {"parallel": [
                _say(dmap, "210006"),
                {"wait": 14},
                {"emote": "diezell", "kind": "exclamation", "frames": 50, "offset_x": 0, "offset_y": -10},
            ]},
            {"wait": 10},
            {"bgm_fadeout": 60},
            _say(dmap, "210007"),
            {"wait": 12},
            # Pan down (806 -> 1380 swiftly, speed=28), then Maisie + 2 Aldore soldiers arrive from east
            {"parallel": [
                {"move": "diezell", "to_pos": _p58(578, 713), "speed": 18},
                {"camera": {"to_pos": (758, 1380), "speed": 28}},
            ]},
            {"dir": "diezell", "facing": "down", "sync": True},
            {"bgm": "la337_la3_n001_event_Comedy_001.acb", "fade": 20},
            {"dir": "sol_esc", "facing": "up", "sync": False},
            {"parallel": [
                {"move": "sol_esc", "to_pos": _p58(715, 1314), "speed": 30, "face_dir": False},
                {"move": "maisie", "to_pos": _p58(755, 1314), "speed": 30},
                {"move": "guard", "to_pos": _p58(755, 1145), "speed": 30},
                {"wait": 20},
            ]},
            {"dir": "sol_esc", "facing": "up", "sync": False},
            {"dir": "guard", "facing": "down", "sync": False},
            {"dir": "maisie", "facing": "up", "sync": True},
            {"wait": 20},
            _say(dmap, "210008"),
            {"wait": 12},
            {"swap_pose": ("closed_gate", "open_gate")},
            # Camera pans up to cell entrance (1380 -> 1167), Maisie & escort step up
            {"parallel": [
                {"camera": {"to_pos": (758, 1167), "speed": 14}},
                {"move": "sol_esc", "to_pos": _p58(715, 1150), "speed": 16},
                {"move": "maisie", "to_pos": _p58(756, 1150), "speed": 16},
            ]},
            {"dir": "sol_esc", "facing": "up", "sync": False},
            {"dir": "maisie", "facing": "right", "sync": True},
            {"emote": "maisie", "kind": "silence", "frames": 60, "offset_x": 0, "offset_y": -10},
            {"wait": 30},
            _say(dmap, "210009"),
            {"wait": 12},
            _say(dmap, "210010"),
            {"wait": 12},
            # Guard pushes Maisie into the cell (699, 743), camera shifts left (758 -> 700), Diezell stays facing DOWN!
            {"se": 211},
            {"parallel": [
                {"move": "maisie", "to_pos": _p58(757, 743), "speed": 22},
                {"move": "sol_esc", "to_pos": _p58(664, 1185), "speed": 14, "face_dir": False},
                {"move": "guard", "to_pos": _p58(700, 1143), "speed": 14},
            ]},
            {"dir": "sol_esc", "facing": "up", "sync": False},
            {"dir": "maisie", "facing": "down", "sync": True},
            {"wait": 12},
            _say(dmap, "210011"),
            {"wait": 45},
            {"swap_pose": ("open_gate", "closed_gate")},
            # Guards leave east; camera pans up into cell (1167 -> 875)
            {"parallel": [
                {"camera": {"to_pos": (756, 875), "speed": 12}},
                {"move": "guard", "to_pos": _p58(1220, 1143), "speed": 20},
                {"move": "sol_esc", "to_pos": _p58(1180, 1185), "speed": 20},
            ]},
            {"dir": "maisie", "facing": "left", "sync": False},
            {"dir": "diezell", "facing": "right", "sync": True},
            {"wait": 10},
            {"parallel": [
                _say(dmap, "210012"),
                {"wait": 16},
                {"emote": "maisie", "kind": "exclamation", "frames": 45, "offset_x": 0, "offset_y": -10},
            ]},
            {"wait": 10},
            _say(dmap, "210013"),
            {"wait": 12},
            _say(dmap, "210014"),
            {"wait": 10},
            # Maisie walks up to (699, 568) during d15 facing DOWN; Diezell faces UP on d16, then RIGHT on gap#17->18
            {"dir": "maisie", "facing": "down", "sync": True},
            {"parallel": [
                {"move": "maisie", "to_pos": _p58(757, 568), "speed": 16, "face_dir": False},
                _say(dmap, "210015"),
            ]},
            {"dir": "diezell", "facing": "up", "sync": True},
            {"wait": 10},
            {"parallel": [
                {"move": "diezell", "to_pos": _p58(757, 713), "speed": 16, "face_dir": False},
                _say(dmap, "210016"),
            ]},
            {"wait": 14},
            _say(dmap, "210017"),
            {"dir": "diezell", "facing": "right", "sync": True},
            {"wait": 12},
            {"bgm": "la104_event_wrongness.acb", "fade": 20},
            _say(dmap, "210018"),
            {"wait": 12},
            _say(dmap, "210019"),
            {"dir": "maisie", "facing": "up", "sync": True},
            {"wait": 10},
            _say(dmap, "210020"),
            {"wait": 10},
            {"emote": "diezell", "kind": "exclamation", "frames": 50, "offset_x": 0, "offset_y": -10},
            {"wait": 24},
            _say(dmap, "210021"),
            {"wait": 12},
            {"letterbox": False},
            {"fade": "out", "rgb": (255, 255, 255), "speed": 8, "layer": 3, "hold": 15},
            _move_map_cmd(4, 11, 14, ebc.DIR_DOWN),
        ],
    }

    # Flashback: sm04 (camera (668, 803) exact match!)
    p_fb = {
        "version": ebc.DEFAULT_VERSION,
        "map_id": 4,
        "base_map_cpk": MAP_298781_CPK,
        "start_tile": (11, 14),
        "start_dir": "down",
        "camera": {"pos": (668, 803)},
        "fade_in": {"rgb": (255, 255, 255), "speed": 8, "layer": 3, "hold": 10},
        "fade_out": False,
        "letterbox": False,
        "actors": [
            _npc("fb_dz", 200001, NPC_DIEZELL, _p58(668, 514), "down"),
            _npc("fb_int", 200002, NPC_SOLDIER, _p58(664, 662), "down"),
            _npc("fb_gl", 200003, NPC_SOLDIER, _p58(461, 470), "down"),
            _npc("fb_gr", 200004, NPC_SOLDIER, _p58(868, 470), "down"),
            _npc("fb_hood", 200005, NPC_HOODED, _p58(634, 895), "up"),
            _npc("fb_ysol", 200006, NPC_SOLDIER, _p58(706, 895), "up"),
        ],
        "steps": [
            {"wait": 90},
            {"fade": "out", "rgb": (255, 255, 255), "speed": 8, "layer": 3, "hold": 12},
            {"raw_cmd": {"op": "set_switch", "switch_id": SWITCH_202, "enable": 1}},
            _move_map_cmd(5, 12, 14, ebc.DIR_DOWN),
        ],
    }

    # Part 3b: sm05 (switch == 1), d22..d29, camera=(700, 904) exact match!
    p3b = {
        "version": ebc.DEFAULT_VERSION,
        "map_id": 5,
        "base_map_cpk": MAP_298781_CPK,
        "start_tile": (12, 14),
        "start_dir": "down",
        "camera": {"pos": (758, 904)},
        "fade_in": {"rgb": (255, 255, 255), "speed": 8, "layer": 3, "hold": 10},
        "fade_out": {"rgb": (0, 0, 0), "speed": 2, "layer": 3, "hold": 40},
        "letterbox": True,
        "actors": [
            _npc("diezell", 200002, NPC_DIEZELL, _p58(757, 713), "up", visible=True),
            _npc("maisie", 200003, NPC_MAISIE, _p58(757, 599), "down", visible=True),
            _npc("guard", 200004, NPC_SOLDIER, _p58(1220, 1143), "left", visible=False),
            _npc("sol_esc", 200005, NPC_SOLDIER, _p58(1180, 1185), "left", visible=False),
        ],
        "steps": [
            {"wait": 12},
            _say(dmap, "210022"),
            {"wait": 10},
            {"parallel": [
                {"move": "diezell", "to_pos": _p58(757, 655), "speed": 22},
                {"move": "maisie", "to_pos": _p58(757, 540), "speed": 22, "face_dir": False},
                _say(dmap, "210023"),
            ]},
            {"wait": 12},
            _say(dmap, "210024"),
            {"wait": 10},
            {"emote": "diezell", "kind": "anger", "frames": 45, "offset_x": 0, "offset_y": -10},
            {"wait": 24},
            _say(dmap, "210025"),
            {"wait": 8},
            # Diezell lunges at Maisie -> screen shake (SHK#1 & #2 @ 625.8s), Maisie dodges around to (784, 628)!
            {"se": 211},
            {"shake": {"power": 5, "speed": 5, "duration": 1}},
            {"parallel": [
                {"move": "diezell", "to_pos": _p58(752, 518), "speed": 34},
                {"move": "maisie", "to_pos": _p58(842, 628), "speed": 30},
            ]},
            {"dir": "diezell", "facing": "up", "sync": False},
            {"dir": "maisie", "facing": "up", "sync": True},
            {"wait": 16},
            {"shake": "stop"},
            {"emote": "maisie", "kind": "silence", "frames": 60, "offset_x": 0, "offset_y": -10},
            {"wait": 30},
            _say(dmap, "210026"),
            {"wait": 12},
            # Maisie steps back to center (698, 687) after d26; Diezell steps to (699, 540); EM#7 (...) -> EM#8 (?)
            {"parallel": [
                {"move": "maisie", "to_pos": _p58(756, 687), "speed": 14},
                {"move": "diezell", "to_pos": _p58(757, 540), "speed": 14},
            ]},
            {"dir": "maisie", "facing": "up", "sync": False},
            {"dir": "diezell", "facing": "down", "sync": True},
            {"bgm_fadeout": 60},
            {"emote": "diezell", "kind": "silence", "frames": 60, "offset_x": 0, "offset_y": -10},
            {"wait": 36},
            {"emote": "diezell", "kind": "question", "frames": 50, "offset_x": 0, "offset_y": -10},
            {"wait": 26},
            _say(dmap, "210027"),
            {"wait": 12},
            {"bgm": "la317_dungeon_ruins1.acb", "fade": 20},
            {"dir": "maisie", "facing": "down", "sync": True},
            _say(dmap, "210028"),
            {"wait": 14},
            {"move": "maisie", "to_pos": _p58(756, 671), "speed": 10, "face_dir": False},
            {"wait": 10},
            _say(dmap, "210029"),
            {"dir": "maisie", "facing": "up", "sync": True},
            {"wait": 45},
            {"letterbox": False},
            {"bgm_fadeout": 60},
            {"raw_cmd": {"op": "set_switch", "switch_id": SWITCH_202, "enable": 0}},
        ],
    }

    return merge_chunk_specs(
        [
            {"spec": p1, "strip_end_scene": True},
            {"spec": p2, "strip_end_scene": True},
            {"spec": p3a, "switch": (SWITCH_202, 0), "director_eid": 200001, "strip_end_scene": True},
            {"spec": p_fb, "switch": (SWITCH_202, 0), "director_eid": 200000, "strip_end_scene": True},
            {"spec": p3b, "switch": (SWITCH_202, 1), "director_eid": 200000, "strip_end_scene": False},
        ],
        [{"id": 1, "name": FN_GATE}],
        {FN_GATE: sprites[FN_GATE]},
        tellers,
    )


# ---------------------------------------------------------------------------
# Scene 5: 398780301 — 수상한 권유 (sm05->sm06->sm07->sm05, 35 dlgs)
# ---------------------------------------------------------------------------

def build_398780301(scene_json: dict[str, Any], sprites: dict[str, bytes]) -> dict[str, Any]:
    dmap = _dmap(scene_json)
    tellers = _tellers(scene_json)
    extra_res = [
        {"id": 1, "name": FN_DZBED},
        {"id": 2, "name": FN_MSBED},
        {"id": 3, "name": FN_EBED},
        {"id": 4, "name": FN_HOLE},
    ]

    # Shared sm05 actors (Part 1 & Part 4)
    sm05_actors_p1 = [
        _npc("diezell", 200002, NPC_DIEZELL, _p58(757, 540), "down", visible=True),
        _npc("maisie", 200003, NPC_MAISIE, _p58(756, 686), "up", visible=True),
        _obj("dz_bed", 200004, 1, (DZBED_ANCHOR[0] + CELL_SHIFT_X, DZBED_ANCHOR[1]), size=(58, 84), visible=False),
        _obj("ms_bed", 200005, 2, (MSBED_ANCHOR[0] + CELL_SHIFT_X, MSBED_ANCHOR[1]), size=(58, 84), visible=False),
        _obj("e_bed", 200006, 3, (MSBED_ANCHOR[0] + CELL_SHIFT_X, MSBED_ANCHOR[1]), size=(58, 84), visible=False),
        _obj("wall_hole", 200007, 4, (HOLE_ANCHOR[0] + CELL_SHIFT_X, HOLE_ANCHOR[1]), size=(132, 116), visible=False, layer=1),
    ]

    # Part 1: sm05 (switch == 0), d1..d5, camera=(698, 874) exact match!
    p1 = {
        "version": ebc.DEFAULT_VERSION,
        "map_id": 5,
        "base_map_cpk": MAP_298781_CPK,
        "start_tile": (12, 15),
        "start_dir": "down",
        "camera": {"pos": (756, 874)},
        # JP 659–672s: silent opening. The first cue follows line 3.
        # Replaying the previous scene's cue here resumes its muted timeline.
        "fade_in": {"rgb": (0, 0, 0), "speed": 2, "layer": 3, "hold": 25},
        "fade_out": False,
        "letterbox": True,
        "actors": sm05_actors_p1,
        "steps": [
            {"wait": 85},
            _say(dmap, "210001"),
            {"wait": 12},
            {"dir": "diezell", "facing": "down", "sync": True},
            {"emote": "diezell", "kind": "silence", "frames": 60, "offset_x": 0, "offset_y": -10},
            {"wait": 34},
            _say(dmap, "210002"),
            {"wait": 12},
            {"move": "maisie", "to_pos": _p58(756, 658), "speed": 14},
            {"emote": "maisie", "kind": "question", "frames": 50, "offset_x": 0, "offset_y": -10},
            {"wait": 24},
            _say(dmap, "210003"),
            {"wait": 10},
            {"bgm": "la337_la3_n001_event_Comedy_001.acb", "fade": 20},
            {"emote": "diezell", "kind": "anger", "frames": 40, "offset_x": 0, "offset_y": -10},
            {"wait": 20},
            {"move": "diezell", "to_pos": _p58(757, 600), "speed": 22},
            _say(dmap, "210004"),
            {"wait": 10},
            {"parallel": [
                {"move": "diezell", "to_pos": _p58(757, 568), "speed": 14, "face_dir": False},
                {"move": "maisie", "to_pos": _p58(756, 686), "speed": 14, "face_dir": False},
                _say(dmap, "210005"),
                {"wait": 45},
                {"dir": "diezell", "facing": "left"},
            ]},
            {"wait": 18},
            {"letterbox": False},
            {"fade": "out", "rgb": (0, 0, 0), "speed": 2, "layer": 3, "hold": 30},
            _move_map_cmd(6, 10, 14, ebc.DIR_DOWN),
        ],
    }

    # Part 2: sm06 (prison_outer_yard), d6..d9, pan (661 -> 812 in 2.5s, speed=10)
    p2 = {
        "version": ebc.DEFAULT_VERSION,
        "map_id": 6,
        "base_map_cpk": MAP_298781_CPK,
        "start_tile": (10, 14),
        "start_dir": "down",
        "camera": {"pos": (552, 661)},
        "fade_in": {"rgb": (0, 0, 0), "speed": 2, "layer": 3, "hold": 20},
        "fade_out": False,
        "letterbox": False,
        "actors": [
            _npc("diezell", 200001, NPC_DIEZELL, _p58(682, 526), "down"),
            _npc("maisie", 200002, NPC_MAISIE, _p58(606, 522), "down"),
            _npc("pris1", 200003, NPC_PRIS0, _p58(347, 566), "right"),
            _npc("pris2", 200004, NPC_PRIS0, _p58(429, 568), "left"),
            _npc("pris3", 200005, NPC_PRIS2, _p58(563, 783), "right"),
            _npc("pris4", 200006, NPC_PRIS3, _p58(674, 785), "left"),
        ],
        "steps": [
            {"camera": {"to_pos": (552, 812), "speed": 10}},
            {"letterbox": True},
            {"wait": 10},
            _say(dmap, "210006"),
            {"wait": 12},
            {"parallel": [
                _say(dmap, "210007"),
                {"wait": 6},
                {"dir": "maisie", "facing": "right"},
            ]},
            {"wait": 12},
            _say(dmap, "210008"),
            {"wait": 12},
            {"emote": "diezell", "kind": "silence", "frames": 60, "offset_x": 0, "offset_y": -10},
            {"wait": 34},
            {"parallel": [
                _say(dmap, "210009"),
                {"wait": 95},
                {"dir": "diezell", "facing": "left"},
            ]},
            {"dir": "maisie", "facing": "down", "sync": True},
            {"wait": 95},
            {"letterbox": False},
            {"fade": "out", "rgb": (0, 0, 0), "speed": 2, "layer": 3, "hold": 30},
            _move_map_cmd(7, 10, 14, ebc.DIR_DOWN),
        ],
    }

    # Part 3: sm07 (prison_inner_courtyard / mess hall), d10..d20 -> sets SWITCH_301=1 -> moves to sm05!
    p3 = {
        "version": ebc.DEFAULT_VERSION,
        "map_id": 7,
        "base_map_cpk": MAP_298781_CPK,
        "start_tile": (10, 14),
        "start_dir": "down",
        "camera": {"pos": (552, 790)},
        "fade_in": {"rgb": (0, 0, 0), "speed": 2, "layer": 3, "hold": 20},
        "fade_out": False,
        "letterbox": True,
        "actors": [
            _npc("diezell", 200001, NPC_DIEZELL, _p58(533, 581), "down"),
            _bowl("meal1", 200006, 4, (503, 618), 116),
            _bowl("meal2", 200007, 4, (590, 618), 116),
            _npc("maisie", 200002, NPC_MAISIE, _p58(619, 572), "left"),
            _npc("guard", 200003, NPC_GUARD, _p58(547, 341), "down"),
            _npc("pris_walk", 200004, NPC_PRIS0, _p58(200, 460), "right"),
            _npc("pris_walk2", 200005, NPC_PRIS2, _p58(180, 505), "right"),
        ],
        "steps": [
            {"parallel": [
                {"move": "pris_walk", "to_pos": _p58(880, 460), "speed": 18},
                _say(dmap, "210010"),
            ]},
            {"wait": 10},
            {"parallel": [
                _say(dmap, "210011"),
                {"wait": 16},
                {"emote": "diezell", "kind": "exclamation", "frames": 45, "offset_x": 0, "offset_y": -10},
            ]},
            {"dir": "diezell", "facing": "right", "sync": True},
            {"wait": 10},
            _say(dmap, "210012"),
            {"wait": 12},
            _say(dmap, "210013"),
            {"wait": 12},
            _say(dmap, "210014"),
            {"wait": 12},
            {"dir": "diezell", "facing": "down", "sync": True},
            _say(dmap, "210015"),
            {"wait": 14},
            # EM#6 & EM#7 (...) simultaneously over Diezell & Maisie right before d16 (hits 738.4..740.4s!)
            {"parallel": [
                {"emote": "diezell", "kind": "silence", "frames": 60, "offset_x": 0, "offset_y": -10},
                {"emote": "maisie", "kind": "silence", "frames": 60, "offset_x": 0, "offset_y": -10},
            ]},
            {"wait": 34},
            {"parallel": [
                {"move": "pris_walk2", "to_pos": _p58(880, 505), "speed": 22},
                _say(dmap, "210016"),
            ]},
            {"wait": 12},
            _say(dmap, "210017"),
            {"wait": 12},
            _say(dmap, "210018"),
            {"wait": 10},
            _say(dmap, "210019"),
            {"wait": 10},
            _say(dmap, "210020"),
            {"wait": 16},
            {"letterbox": False},
            {"bgm_fadeout": 60},
            {"fade": "out", "rgb": (0, 0, 0), "speed": 2, "layer": 3, "hold": 35},
            {"raw_cmd": {"op": "set_switch", "switch_id": SWITCH_301, "enable": 1}},
            _move_map_cmd(5, 14, 15, ebc.DIR_DOWN),
        ],
    }

    # Part 4: sm05 (switch == 1), d21..d35, night beds pan back & forth (speed=20, 2.4s each) -> floor crater breach!
    p4 = {
        "version": ebc.DEFAULT_VERSION,
        "map_id": 5,
        "base_map_cpk": MAP_298781_CPK,
        "start_tile": (14, 15),
        "start_dir": "down",
        "camera": {"pos": (871, 861)},
        "bgm": "la205_town_desertedmetropolis1.acb",
        "bgm_fade": 30,
        "fade_in": {"rgb": (0, 0, 0), "speed": 2, "layer": 3, "hold": 25},
        "fade_out": {"rgb": (0, 0, 0), "speed": 2, "layer": 3, "hold": 40},
        "letterbox": True,
        "actors": [
            _npc("diezell", 200002, NPC_DIEZELL, _p58(423, 602), "right", visible=False),
            _npc("maisie", 200003, NPC_MAISIE, _p58(1078, 610), "left", visible=False),
            _obj("dz_bed", 200004, 1, (DZBED_ANCHOR[0] + CELL_SHIFT_X, DZBED_ANCHOR[1]), size=(58, 84), visible=True, layer=2),
            _obj("ms_bed", 200005, 2, (MSBED_ANCHOR[0] + CELL_SHIFT_X, MSBED_ANCHOR[1]), size=(58, 84), visible=True, layer=2),
            _obj("e_bed", 200006, 3, (MSBED_ANCHOR[0] + CELL_SHIFT_X, MSBED_ANCHOR[1]), size=(58, 84), visible=True, layer=1),
            _obj("wall_hole", 200007, 4, (HOLE_ANCHOR[0] + CELL_SHIFT_X, HOLE_ANCHOR[1]), size=(132, 116), visible=False, layer=1),
        ],
        "steps": [
            {"wait": 10},
            _say(dmap, "210021"),
            # Pan 1: right -> left (813 -> 555, speed=24)
            {"camera": {"to_pos": (613, 861), "speed": 24}},
            {"wait": 12},
            _say(dmap, "210022"),
            # Pan 2: left -> right (555 -> 843, speed=24)
            {"camera": {"to_pos": (901, 861), "speed": 24}},
            {"wait": 12},
            _say(dmap, "210023"),
            # Pan 3: right -> left (843 -> 555, speed=24)
            {"camera": {"to_pos": (613, 861), "speed": 24}},
            {"wait": 12},
            _say(dmap, "210024"),
            {"wait": 10},
            _say(dmap, "210025"),
            # Pan 4: left -> right (555 -> 843, speed=24)
            {"camera": {"to_pos": (901, 861), "speed": 24}},
            {"wait": 12},
            _say(dmap, "210026"),
            # Pan 5: right -> left (843 -> 555, speed=24)
            {"camera": {"to_pos": (613, 861), "speed": 24}},
            {"wait": 12},
            _say(dmap, "210027"),
            # Pan 6: left -> right (555 -> 843, speed=24); Maisie gets out of bed facing down then left after d28
            {"camera": {"to_pos": (901, 861), "speed": 24}},
            {"wait": 10},
            {"swap_pose": ("ms_bed", "maisie")},
            {"move": "maisie", "to_pos": _p58(1026, 603), "speed": 20},
            {"dir": "maisie", "facing": "down", "sync": True},
            {"wait": 12},
            _say(dmap, "210028"),
            {"dir": "maisie", "facing": "left", "sync": True},
            # Pan 7: right -> left (843 -> 555, speed=24)
            {"camera": {"to_pos": (613, 861), "speed": 24}},
            {"wait": 10},
            _say(dmap, "210029"),
            {"wait": 10},
            _say(dmap, "210030"),
            {"wait": 10},
            # Diezell gets out of bed and steps to (495, 625) while camera centers (555 -> 700 in 2.5s, speed=10)
            {"swap_pose": ("dz_bed", "diezell")},
            {"parallel": [
                {"camera": {"to_pos": (758, 864), "speed": 10}},
                {"move": "diezell", "to_pos": _p58(553, 625), "speed": 18},
                _say(dmap, "210031"),
                {"wait": 24},
                {"emote": "maisie", "kind": "exclamation", "frames": 40, "offset_x": 0, "offset_y": -10},
            ]},
            {"wait": 10},
            {"emote": "maisie", "kind": "note", "frames": 45, "offset_x": 0, "offset_y": -10},
            {"wait": 20},
            _say(dmap, "210032"),
            {"wait": 10},
            # Maisie steps down-left to (870, 645) and faces DOWN preparing earth magic
            {"move": "maisie", "to_pos": _p58(928, 645), "speed": 20},
            {"dir": "maisie", "facing": "down", "sync": True},
            _say(dmap, "210033"),
            {"wait": 20},
            # SHK#1 (840.5..842.2s) + WHITE FLASH (842.5..845.0s) + floor crater revealed + BGM 400402!
            {"se": 211},
            {"shake": {"power": 6, "speed": 6, "duration": 1}},
            {"wait": 90},
            {"fade": "out", "rgb": (255, 255, 255), "speed": 10, "layer": 3, "hold": 45},
            {"show": "wall_hole", "sync": True},
            {"shake": "stop"},
            {"bgm": "M02_This_Binary_Universe.acb", "fade": 15},
            {"fade": "in", "rgb": (255, 255, 255), "speed": 6, "layer": 3, "hold": 15},
            {"wait": 40},
            {"dir": "maisie", "facing": "left", "sync": False},
            {"dir": "diezell", "facing": "right", "sync": True},
            {"wait": 16},
            _say(dmap, "210034"),
            {"wait": 10},
            _say(dmap, "210035"),
            {"wait": 16},
            {"letterbox": False},
            # Post-dlg (~3.0s): Diezell & Maisie approach the floor crater at (698, 635) as fade-out begins!
            {"parallel": [
                {"move": "diezell", "to_pos": _p58(726, 635), "speed": 20},
                {"wait": 18},
                {"move": "maisie", "to_pos": _p58(786, 635), "speed": 20},
            ]},
            {"wait": 40},
            {"bgm_fadeout": 60},
            {"raw_cmd": {"op": "set_switch", "switch_id": SWITCH_301, "enable": 0}},
        ],
    }

    return merge_chunk_specs(
        [
            {"spec": p1, "switch": (SWITCH_301, 0), "director_eid": 200001, "strip_end_scene": True},
            {"spec": p2, "strip_end_scene": True},
            {"spec": p3, "strip_end_scene": True},
            {"spec": p4, "switch": (SWITCH_301, 1), "director_eid": 200000, "strip_end_scene": False},
        ],
        extra_res,
        {
            FN_DZBED: sprites[FN_DZBED],
            FN_MSBED: sprites[FN_MSBED],
            FN_EBED: sprites[FN_EBED],
            FN_HOLE: sprites[FN_HOLE],
        },
        tellers,
    )


# ---------------------------------------------------------------------------
# Scene 6: 398780302 — 탈옥의 비결 (sm08 -> sm09 -> sm25, 8 dlgs)
# ---------------------------------------------------------------------------

def build_398780302(scene_json: dict[str, Any], sprites: dict[str, bytes]) -> dict[str, Any]:
    dmap = _dmap(scene_json)
    tellers = _tellers(scene_json)
    extra_res = [{"id": 1, "name": FN_MECH}, {"id": 2, "name": FN_FIRE}]

    # Shared sm25 actors (Part 1 sw=0 & Part 3 sw=1)
    # Part 1: sm25 (switch == 0), d1..d4, BGM 400107, 18.7s pre-dlg mech boss reveal!
    p1 = {
        "version": ebc.DEFAULT_VERSION,
        "map_id": 25,
        "base_map_cpk": MAP_298781_CPK,
        "start_tile": (10, 17),
        "start_dir": "up",
        "camera": {"pos": (563, 979)},
        "bgm": "la107_event_emergency.acb",
        "bgm_fade": 20,
        "fade_in": {"rgb": (0, 0, 0), "speed": 2, "layer": 3, "hold": 20},
        "fade_out": False,
        "letterbox": False,
        "actors": [
            _npc("diezell", 200002, NPC_DIEZELL, _p58(504, 1340), "up"),
            _npc("maisie", 200003, NPC_MAISIE, _p58(618, 1460), "up"),
            _obj("mech_boss", 200004, 1, (400, 40), size=(174, 174), visible=True),
        ],
        "steps": [
            {"wait": 45},
            # Diezell & Maisie walk north into tunnel (858..863s)
            {"parallel": [
                {"move": "diezell", "to_pos": _p58(504, 745), "speed": 25},
                {"wait": 24},
                {"move": "maisie", "to_pos": _p58(618, 805), "speed": 25},
            ]},
            {"emote": "diezell", "kind": "exclamation", "frames": 45, "offset_x": 0, "offset_y": -10},
            {"wait": 45},
            {"emote": "maisie", "kind": "question", "frames": 45, "offset_x": 0, "offset_y": -10},
            {"wait": 45},
            # Camera pans UP (979 -> 575 in 2.4s, speed=28) to reveal giant Magitek Guard Mech!
            {"camera": {"to_pos": (563, 575), "speed": 28}},
            {"parallel": [
                {"move": "mech_boss", "to_pos": MECH_ANCHOR, "speed": 10},
                {"wait": 30},
                {"emote": "diezell", "kind": "exclamation", "frames": 45, "offset_x": 0, "offset_y": -10},
                {"emote": "maisie", "kind": "exclamation", "frames": 45, "offset_x": 0, "offset_y": -10},
            ]},
            {"wait": 40},
            # Camera pans back DOWN (575 -> 979 in 2.1s, speed=32)
            {"camera": {"to_pos": (563, 979), "speed": 32}},
            {"wait": 30},
            {"move": "maisie", "to_pos": _p58(618, 835), "speed": 14, "face_dir": False},
            {"wait": 45},
            {"letterbox": True},
            {"wait": 10},
            _say(dmap, "210001"),
            {"dir": "maisie", "facing": "down", "sync": True},
            {"wait": 12},
            # d2: Maisie glances left then slips south offscreen!
            {"dir": "maisie", "facing": "left", "sync": True},
            {"parallel": [
                _say(dmap, "210002"),
                {"wait": 12},
                {"emote": "maisie", "kind": "exclamation", "frames": 45, "offset_x": 0, "offset_y": -10},
            ]},
            {"move": "maisie", "to_pos": _p58(618, 1520), "speed": 42},
            # EM#7 (...) over Diezell (hits 883.7..885.7s!) -> EM#8 (?) -> turns down!
            {"emote": "diezell", "kind": "silence", "frames": 60, "offset_x": 0, "offset_y": -10},
            {"wait": 40},
            {"dir": "diezell", "facing": "right", "sync": True},
            {"emote": "diezell", "kind": "question", "frames": 45, "offset_x": 0, "offset_y": -10},
            {"wait": 24},
            {"dir": "diezell", "facing": "down", "sync": True},
            {"wait": 10},
            _say(dmap, "210003"),
            {"wait": 10},
            {"emote": "diezell", "kind": "silence", "frames": 55, "offset_x": 0, "offset_y": -10},
            {"wait": 26},
            {"move": "diezell", "to_pos": _p58(562, 748), "speed": 18},
            {"dir": "diezell", "facing": "down", "sync": True},
            _say(dmap, "210004"),
            # EM#10 (!) right after d4 (hits 896.7..897.9s!)
            {"emote": "diezell", "kind": "exclamation", "frames": 45, "offset_x": 0, "offset_y": -10},
            {"wait": 30},
            {"letterbox": False},
            {"fade": "out", "rgb": (0, 0, 0), "speed": 2, "layer": 3, "hold": 30},
            _move_map_cmd(9, 10, 14, ebc.DIR_LEFT),
        ],
    }

    # Part 2: sm09 (prison_sewer_canal), d5..d6 -> set SWITCH_302=1 -> return to sm25!
    p2 = {
        "version": ebc.DEFAULT_VERSION,
        "map_id": 9,
        "base_map_cpk": MAP_298781_CPK,
        "start_tile": (10, 14),
        "start_dir": "left",
        "camera": {"pos": (553, 779)},
        "fade_in": {"rgb": (0, 0, 0), "speed": 2, "layer": 3, "hold": 20},
        "fade_out": False,
        "letterbox": False,
        "actors": [
            _npc("maisie", 200001, NPC_MAISIE, _p58(900, 652), "left"),
        ],
        "steps": [
            {"move": "maisie", "to_pos": _p58(553, 650), "speed": 28},
            {"dir": "maisie", "facing": "down", "sync": True},
            {"letterbox": True},
            {"wait": 10},
            _say(dmap, "210005"),
            {"wait": 10},
            {"emote": "maisie", "kind": "note", "frames": 45, "offset_x": 0, "offset_y": -10},
            {"wait": 24},
            _say(dmap, "210006"),
            {"wait": 12},
            {"letterbox": False},
            {"move": "maisie", "to_pos": _p58(180, 650), "speed": 36},
            {"fade": "out", "rgb": (0, 0, 0), "speed": 2, "layer": 3, "hold": 30},
            {"raw_cmd": {"op": "set_switch", "switch_id": SWITCH_302, "enable": 1}},
            _move_map_cmd(25, 10, 17, ebc.DIR_UP),
        ],
    }

    # Part 3: sm25 (switch == 1), d7..d8, Magitek Guard Mech boss stomp + shake!
    p3 = {
        "version": ebc.DEFAULT_VERSION,
        "map_id": 25,
        "base_map_cpk": MAP_298781_CPK,
        "start_tile": (10, 17),
        "start_dir": "up",
        "camera": {"pos": (563, 979)},
        "fade_in": {"rgb": (0, 0, 0), "speed": 2, "layer": 3, "hold": 20},
        "fade_out": {"rgb": (0, 0, 0), "speed": 2, "layer": 3, "hold": 40},
        "letterbox": True,
        "actors": [
            _npc("diezell", 200002, NPC_DIEZELL, _p58(562, 748), "down", visible=True),
            _npc("maisie", 200003, NPC_MAISIE, _p58(618, 1520), "down", visible=False),
            _obj("mech_boss", 200004, 1, MECH_ANCHOR, size=(174, 174), visible=True),
            dict(_obj("draw_sword", 200005, 2, (402, 601), (176, 142), visible=False),
                 anime_setting=1, anime_pattern=8, anime_frame=6),
        ],
        "steps": [
            {"wait": 14},
            _say(dmap, "210007"),
            {"wait": 12},
            # Camera pans up (979 -> 807 in 2.4s, speed=12); Diezell turns up halfway through (~930s)!
            {"parallel": [
                {"camera": {"to_pos": (563, 807), "speed": 12}},
                {"wait": 60},
                {"dir": "diezell", "facing": "up"},
            ]},
            {"wait": 10},
            # SHK#1 (934.6..938.6s): Boss heavy stomp shake + BGM switch to battle boss 400006
            {"se": 211},
            {"shake": {"power": 5, "speed": 4, "duration": 1}},
            {"wait": 90},
            {"shake": "stop"},
            {"bgm": "la006_battle_normalboss.acb", "fade": 15},
            {"wait": 14},
            {"swap_pose": ("diezell", "draw_sword")},
            {"wait": 25},
            _say(dmap, "210008"),
            {"wait": 45},
            {"letterbox": False},
            {"bgm_fadeout": 60},
            {"raw_cmd": {"op": "set_switch", "switch_id": SWITCH_302, "enable": 0}},
        ],
    }

    return merge_chunk_specs(
        [
            {"spec": p1, "switch": (SWITCH_302, 0), "director_eid": 200001, "strip_end_scene": True},
            {"spec": p2, "strip_end_scene": True},
            {"spec": p3, "switch": (SWITCH_302, 1), "director_eid": 200000, "strip_end_scene": False},
        ],
        extra_res,
        {FN_MECH: sprites[FN_MECH], FN_FIRE: sprites[FN_FIRE]},
        tellers,
    )


# ---------------------------------------------------------------------------
# Scene 7: 398780303 — 최선의 결과 (sm10 -> sm11 -> sm12, 26 dlgs)
# ---------------------------------------------------------------------------

def build_398780303(scene_json: dict[str, Any]) -> dict[str, Any]:
    dmap = _dmap(scene_json)
    tellers = _tellers(scene_json)

    # Part 1: sm10 (prison_cliff_wall), d1..d17, BGM 400337
    p1 = {
        "version": ebc.DEFAULT_VERSION,
        "map_id": 10,
        "base_map_cpk": MAP_298781_CPK,
        "start_tile": (10, 14),
        "start_dir": "down",
        "camera": {"pos": (553, 998)},
        "bgm": "la337_la3_n001_event_Comedy_001.acb",
        "bgm_fade": 25,
        "fade_in": {"rgb": (0, 0, 0), "speed": 2, "layer": 3, "hold": 20},
        "fade_out": False,
        "letterbox": False,
        "actors": [
            _npc("maisie", 200001, NPC_MAISIE, _p58(350, 604), "right"),
            _npc("diezell", 200002, NPC_DIEZELL, _p58(940, 600), "left"),
            # 3 patrolling Aldore soldiers down on the prison wall perimeter (pat_sol3 offscreen west at x=180)
            _npc("pat_sol1", 200003, NPC_SOLDIER, _p58(552, 1405), "down"),
            _npc("pat_sol2", 200004, NPC_SOLDIER, _p58(604, 1525), "up"),
            _npc("pat_sol3", 200005, NPC_SOLDIER, _p58(180, 1462), "right"),
        ],
        "steps": [
            # Pre-dlg: camera starts at (552, 801) as Maisie strolls right to center
            {"parallel": [
                {"camera": {"to_pos": (552, 801), "speed": 40}},
                {"wait": 20},
                {"move": "maisie", "to_pos": _p58(552, 604), "speed": 14},
            ]},
            {"dir": "maisie", "facing": "down", "sync": True},
            {"emote": "maisie", "kind": "note", "frames": 45, "offset_x": 0, "offset_y": -10},
            {"wait": 90},
            {"move": "maisie", "to_pos": _p58(610, 604), "speed": 14},
            {"dir": "maisie", "facing": "right", "sync": True},
            {"wait": 60},
            {"letterbox": True},
            {"wait": 10},
            {"parallel": [
                _say(dmap, "210001"),
                {"wait": 10},
                {"emote": "maisie", "kind": "question", "frames": 45, "offset_x": 0, "offset_y": -10},
            ]},
            {"wait": 12},
            _say(dmap, "210002"),
            {"wait": 10},
            # Diezell rushes in from east (940 -> 556), Maisie hops back left (610 -> 467)
            {"parallel": [
                {"move": "diezell", "to_pos": _p58(556, 600), "speed": 34},
                {"move": "maisie", "to_pos": _p58(467, 605), "speed": 26},
                _say(dmap, "210003"),
            ]},
            {"dir": "maisie", "facing": "right", "sync": False},
            {"dir": "diezell", "facing": "left", "sync": True},
            {"emote": "maisie", "kind": "panic_sweat", "frames": 40, "offset_x": 0, "offset_y": -10},
            {"wait": 20},
            _say(dmap, "210004"),
            {"wait": 10},
            # Maisie steps around behind/north of Diezell (467,605 -> 552,538); Diezell turns UP mid-d5!
            {"parallel": [
                {"move": "maisie", "to_pos": _p58(478, 540), "speed": 20},
                _say(dmap, "210005"),
                {"wait": 30},
                {"dir": "diezell", "facing": "up"},
            ]},
            {"move": "maisie", "to_pos": _p58(552, 538), "speed": 20},
            {"dir": "maisie", "facing": "down", "sync": True},
            _say(dmap, "210006"),
            {"wait": 10},
            _say(dmap, "210007"),
            {"wait": 10},
            {"move": "diezell", "to_pos": _p58(554, 650), "speed": 16, "face_dir": False},
            _say(dmap, "210008"),
            {"wait": 10},
            {"emote": "diezell", "kind": "silence", "frames": 50, "offset_x": 0, "offset_y": -10},
            {"wait": 26},
            _say(dmap, "210009"),
            {"wait": 10},
            {"emote": "maisie", "kind": "idea", "frames": 40, "offset_x": 0, "offset_y": -10},
            {"wait": 20},
            _say(dmap, "210010"),
            {"wait": 10},
            _say(dmap, "210011"),
            {"wait": 12},
            {"parallel": [
                {"move": "diezell", "to_pos": _p58(554, 595), "speed": 22},
                _say(dmap, "210012"),
            ]},
            {"wait": 12},
            # Fast camera pan DOWN to perimeter wall (801 -> 1615 in 3.2s, speed=42)!
            {"camera": {"to_pos": (552, 1615), "speed": 42}},
            {"move": "pat_sol3", "to_pos": _p58(500, 1462), "speed": 22},
            {"wait": 60},
            _say(dmap, "210013"),
            {"wait": 10},
            _say(dmap, "210014"),
            {"wait": 10},
            # Soldiers run east; fast pan UP (1615 -> 801 in 2.5s, speed=54); ! emote at 31% of gap (yrk=996.64s) + hold
            {"parallel": [
                {"move": "pat_sol1", "to_pos": _p58(940, 1405), "speed": 30},
                {"move": "pat_sol2", "to_pos": _p58(940, 1525), "speed": 30},
                {"move": "pat_sol3", "to_pos": _p58(940, 1462), "speed": 30},
                {"camera": {"to_pos": (552, 801), "speed": 54}},
                {"move": "maisie", "to_pos": _p58(553, 362), "speed": 42},
                {"move": "diezell", "to_pos": _p58(554, 633), "speed": 26},
                {"wait": 125},
                {"emote": "diezell", "kind": "exclamation", "frames": 55, "offset_x": 0, "offset_y": -10},
                {"emote": "maisie", "kind": "exclamation", "frames": 55, "offset_x": 0, "offset_y": -10},
            ]},
            {"dir": "maisie", "facing": "down", "sync": False},
            {"dir": "diezell", "facing": "up", "sync": True},
            {"wait": 220},
            _say(dmap, "210015"),
            {"wait": 10},
            {"emote": "diezell", "kind": "anger", "frames": 45, "offset_x": 0, "offset_y": -10},
            {"wait": 20},
            _say(dmap, "210016"),
            {"wait": 10},
            {"move": "maisie", "to_pos": _p58(553, 520), "speed": 22},
            {"dir": "maisie", "facing": "down", "sync": False},
            {"dir": "diezell", "facing": "up", "sync": True},
            _say(dmap, "210017"),
            {"wait": 8},
            {"letterbox": False},
            # Both sprint east off the cliff ledge!
            {"parallel": [
                {"move": "maisie", "to_pos": _p58(940, 520), "speed": 36},
                {"move": "diezell", "to_pos": _p58(940, 633), "speed": 36},
            ]},
            {"bgm_fadeout": 60},
            {"fade": "out", "rgb": (0, 0, 0), "speed": 2, "layer": 3, "hold": 35},
            _move_map_cmd(11, 10, 14, ebc.DIR_UP),
        ],
    }

    # Part 2: sm11 (misty_ravine_path), d18..d24, BGM 400054 -> 400102
    p2 = {
        "version": ebc.DEFAULT_VERSION,
        "map_id": 11,
        "base_map_cpk": MAP_298781_CPK,
        "start_tile": (10, 14),
        "start_dir": "up",
        "camera": {"pos": (553, 893)},
        "bgm": "bg_Calm_n.acb",
        "bgm_fade": 25,
        "fade_in": {"rgb": (0, 0, 0), "speed": 2, "layer": 3, "hold": 20},
        "fade_out": False,
        "letterbox": False,
        "actors": [
            _npc("diezell", 200001, NPC_DIEZELL, _p58(495, 1040), "up"),
            _npc("maisie", 200002, NPC_MAISIE, _p58(607, 1100), "up"),
        ],
        "steps": [
            # Both sprint up misty ravine trail as camera pans (877 -> 801) + panting shake!
            {"parallel": [
                {"camera": {"to_pos": (552, 801), "speed": 10}},
                {"move": "diezell", "to_pos": _p58(495, 535), "speed": 36},
                {"move": "maisie", "to_pos": _p58(606, 560), "speed": 36},
            ]},
            {"shake": {"power": 3, "speed": 5, "duration": 1}},
            {"wait": 24},
            {"shake": "stop"},
            {"letterbox": True},
            {"wait": 10},
            _say(dmap, "210018"),
            {"wait": 12},
            {"parallel": [
                {"emote": "diezell", "kind": "smile", "frames": 55, "offset_x": 0, "offset_y": -10},
                {"emote": "maisie", "kind": "smile", "frames": 55, "offset_x": 0, "offset_y": -10},
                {"wait": 18},
                {"dir": "diezell", "facing": "right"},
                {"dir": "maisie", "facing": "left"},
            ]},
            {"wait": 16},
            {"bgm": "la102_event_gathering.acb", "fade": 20},
            {"move": "maisie", "to_pos": _p58(584, 535), "speed": 16},
            {"dir": "maisie", "facing": "left", "sync": True},
            _say(dmap, "210019"),
            {"wait": 10},
            _say(dmap, "210020"),
            {"wait": 12},
            {"emote": "diezell", "kind": "silence", "frames": 60, "offset_x": 0, "offset_y": -10},
            {"wait": 34},
            {"se": 211},
            {"parallel": [
                {"move": "diezell", "to_pos": _p58(545, 535), "speed": 26},
                {"move": "maisie", "to_pos": _p58(698, 538), "speed": 30, "face_dir": False},
                _say(dmap, "210021"),
            ]},
            {"dir": "maisie", "facing": "left", "sync": True},
            {"wait": 10},
            {"parallel": [
                {"move": "diezell", "to_pos": _p58(570, 536), "speed": 14},
                _say(dmap, "210022"),
                {"wait": 20},
                {"emote": "diezell", "kind": "exclamation", "frames": 45, "offset_x": 0, "offset_y": -10},
            ]},
            {"wait": 10},
            {"parallel": [
                _say(dmap, "210023"),
                {"wait": 20},
                {"dir": "diezell", "facing": "down"},
            ]},
            {"dir": "maisie", "facing": "down", "sync": True},
            {"wait": 10},
            # At d24 both face down while Maisie steps back toward clearing mist
            {"parallel": [
                {"move": "maisie", "to_pos": _p58(642, 431), "speed": 14, "face_dir": False},
                _say(dmap, "210024"),
            ]},
            {"wait": 8},
            {"letterbox": False},
            {"fade": "out", "rgb": (255, 255, 255), "speed": 8, "layer": 3, "hold": 16},
            _move_map_cmd(12, 10, 20, ebc.DIR_UP),
        ],
    }

    # Part 3: sm12 (daybreak_canyon_cliff), d25..d26, BGM 400204, sunrise reveal!
    p3 = {
        "version": ebc.DEFAULT_VERSION,
        "map_id": 12,
        "base_map_cpk": MAP_298781_CPK,
        "start_tile": (10, 20),
        "start_dir": "up",
        "camera": {"pos": (523, 1178)},
        "bgm": "la204_town_metropolis.acb",
        "bgm_fade": 25,
        "fade_in": {"rgb": (255, 255, 255), "speed": 6, "layer": 3, "hold": 15},
        "fade_out": {"rgb": (0, 0, 0), "speed": 2, "layer": 3, "hold": 40},
        "letterbox": True,
        "actors": [
            _npc("diezell", 200001, NPC_DIEZELL, _p58(490, 915), "down"),
            _npc("maisie", 200002, NPC_MAISIE, _p58(555, 815), "down"),
        ],
        "steps": [
            {"wait": 10},
            {"emote": "maisie", "kind": "smile", "frames": 45, "offset_x": 0, "offset_y": -10},
            {"wait": 14},
            _say(dmap, "210025"),
            {"wait": 12},
            # Maisie walks north to cliff overlook (560, 625); EM#12 (...) over Diezell before d26
            {"move": "maisie", "to_pos": _p58(560, 625), "speed": 20},
            {"dir": "maisie", "facing": "up", "sync": False},
            {"dir": "diezell", "facing": "up", "sync": True},
            {"emote": "diezell", "kind": "silence", "frames": 60, "offset_x": 0, "offset_y": -10},
            {"wait": 34},
            _say(dmap, "210026"),
            {"wait": 12},
            {"letterbox": False},
            # Post-dlg (~10.98s): Diezell walks up to cliff edge (490, 625) as camera pans UP (1178 -> 923)
            {"parallel": [
                {"camera": {"to_pos": (523, 923), "speed": 14}},
                {"move": "diezell", "to_pos": _p58(490, 625), "speed": 18},
            ]},
            {"dir": "diezell", "facing": "up", "sync": True},
            {"wait": 360},
            {"bgm_fadeout": 60},
        ],
    }

    return merge_chunk_specs(
        [
            {"spec": p1, "strip_end_scene": True},
            {"spec": p2, "strip_end_scene": True},
            {"spec": p3, "strip_end_scene": False},
        ],
        [],
        {},
        tellers,
    )


# ---------------------------------------------------------------------------
# Scene 8: 398780401 — 파트너 (sm12 single submap, 16 dlgs, BGM 400053->400206->400072)
# ---------------------------------------------------------------------------

def build_398780401(scene_json: dict[str, Any]) -> dict[str, Any]:
    dmap = _dmap(scene_json)
    tellers = _tellers(scene_json)

    spec = {
        "version": ebc.DEFAULT_VERSION,
        "map_id": 12,
        "base_map_cpk": MAP_298781_CPK,
        "start_tile": (10, 14),
        "start_dir": "up",
        "camera": {"pos": (555, 816)},
        "bgm": "bg_Calm_d.acb",
        "bgm_fade": 25,
        "fade_in": {"rgb": (0, 0, 0), "speed": 2, "layer": 3, "hold": 25},
        "fade_out": {"rgb": (0, 0, 0), "speed": 2, "layer": 3, "hold": 40},
        "letterbox": False,
        "tellers": tellers,
        "actors": [
            # On sm12 cliff edge, ground level is y=625 (NOT y=535 which floats in the sky!)
            _npc("diezell", 200001, NPC_DIEZELL, _p58(490, 625), "up"),
            _npc("maisie", 200002, NPC_MAISIE, _p58(560, 685), "up"),
        ],
        "steps": [
            # Pre-dlg (~4.37s): calm sunrise overlook, Maisie walks up beside Diezell
            {"wait": 120},
            {"move": "maisie", "to_pos": _p58(560, 625), "speed": 10},
            {"wait": 30},
            {"letterbox": True},
            {"wait": 10},
            _say(dmap, "210001"),
            {"wait": 12},
            {"dir": "maisie", "facing": "left", "sync": True},
            _say(dmap, "210002"),
            {"wait": 10},
            # Gap d2->d3 (1122.3..1126.8s): pan down (816 -> 1017 in 3.7s, speed=9); Maisie moves IN FRONT of Diezell!
            {"parallel": [
                {"camera": {"to_pos": (555, 1017), "speed": 9}},
                {"move": "diezell", "to_pos": _p58(490, 815), "speed": 14},
                {"wait": 18},
                {"move": "maisie", "to_pos": _p58(490, 880), "speed": 18},
                {"wait": 90},
                _say(dmap, "210003"),
            ]},
            {"dir": "diezell", "facing": "down", "sync": False},
            {"dir": "maisie", "facing": "up", "sync": True},
            {"wait": 10},
            _say(dmap, "210004"),
            {"wait": 10},
            {"bgm": "la206_town_bord1.acb", "fade": 20},
            _say(dmap, "210005"),
            {"wait": 10},
            _say(dmap, "210006"),
            {"wait": 10},
            _say(dmap, "210007"),
            {"wait": 10},
            _say(dmap, "210008"),
            {"wait": 10},
            _say(dmap, "210009"),
            {"wait": 10},
            # Continuous slow pan south (1017 -> 1564 at speed=6 across d9->d10, d10, d11, d11->d12)
            {"parallel": [
                {"camera": {"to_pos": (555, 1135), "speed": 6}},
                {"move": "diezell", "to_pos": _p58(515, 1020), "speed": 10},
                {"wait": 18},
                {"move": "maisie", "to_pos": _p58(565, 975), "speed": 10},
            ]},
            {"parallel": [
                {"camera": {"to_pos": (555, 1252), "speed": 6}},
                _say(dmap, "210010"),
            ]},
            {"wait": 8},
            # SHK#1 (1161.9s) during d11 "따라오지 마!!" while pan continues (1252 -> 1385)
            {"dir": "diezell", "facing": "up", "sync": True},
            {"shake": {"power": 4, "speed": 5, "duration": 1}},
            {"parallel": [
                {"camera": {"to_pos": (556, 1385), "speed": 6}},
                _say(dmap, "210011"),
                {"wait": 26},
                {"shake": "stop"},
            ]},
            {"dir": "diezell", "facing": "down", "sync": True},
            {"parallel": [
                {"camera": {"to_pos": (558, 1564), "speed": 6}},
                {"move": "diezell", "to_pos": _p58(518, 1520), "speed": 12},
                {"move": "maisie", "to_pos": _p58(565, 1186), "speed": 8},
            ]},
            # Brief black cut at t=1170.33s -> cuts directly to cam=(558, 1640) for d12..d16!
            {"fade": "out", "rgb": (0, 0, 0), "speed": 16, "layer": 3, "hold": 10},
            {"camera": {"to_pos": (558, 1640), "speed": 60}},
            {"teleport": "diezell", "to_pos": _p58(518, 1639)},
            {"dir": "diezell", "facing": "down", "sync": False},
            {"dir": "maisie", "facing": "down", "sync": True},
            {"bgm": "bg_Storm.acb", "fade": 25},
            {"fade": "in", "rgb": (0, 0, 0), "speed": 16, "layer": 3, "hold": 10},
            {"wait": 10},
            _say(dmap, "210012"),
            {"wait": 14},
            _say(dmap, "210013"),
            {"wait": 12},
            _say(dmap, "210014"),
            {"wait": 12},
            _say(dmap, "210015"),
            {"wait": 12},
            {"parallel": [
                {"move": "maisie", "to_pos": _p58(563, 1146), "speed": 14},
                _say(dmap, "210016"),
            ]},
            {"wait": 10},
            {"letterbox": False},
            # Post-dlg (~7.31s): Maisie heads north offscreen, Diezell pauses then turns north to follow!
            {"move": "maisie", "to_pos": _p58(563, 940), "speed": 14},
            {"wait": 120},
            {"dir": "diezell", "facing": "up", "sync": True},
            {"move": "diezell", "to_pos": _p58(518, 1480), "speed": 12},
            {"wait": 60},
            {"bgm_fadeout": 60},
        ],
    }
    return merge_chunk_specs([{"spec": spec, "strip_end_scene": False}], [], {}, tellers)


# ---------------------------------------------------------------------------
# Scene 9: 398780402 — 상호 이해 (sm13, 31 dlgs, BGM 400054 -> 400329)
# ---------------------------------------------------------------------------

def build_398780402(scene_json: dict[str, Any]) -> dict[str, Any]:
    dmap = _dmap(scene_json)
    tellers = _tellers(scene_json)

    spec = {
        "version": ebc.DEFAULT_VERSION,
        "map_id": 13,
        "base_map_cpk": MAP_298781_CPK,
        "start_tile": (10, 14),
        "start_dir": "down",
        "camera": {"pos": (865, 787)},
        "bgm": "bg_Calm_n.acb",
        "bgm_fade": 25,
        "fade_in": {"rgb": (0, 0, 0), "speed": 2, "layer": 3, "hold": 20},
        "fade_out": {"rgb": (0, 0, 0), "speed": 2, "layer": 3, "hold": 40},
        "letterbox": False,
        "tellers": tellers,
        "actors": [
            _npc("maisie", 200001, NPC_MAISIE, _p58(467, 504), "down"),
            _npc("diezell", 200002, NPC_DIEZELL, _p58(524, 668), "down"),
        ],
        "steps": [
            # Pre-dlg (5.48s): wait 0.25s, pan left (865->552 in 3.0s, speed=17), wait 1.0s, Diezell turns up at ~1214.8s, wait 1.0s!
            {"wait": 15},
            {"camera": {"to_pos": (552, 779), "speed": 17}},
            {"wait": 60},
            {"dir": "diezell", "facing": "up", "sync": True},
            {"wait": 60},
            {"letterbox": True},
            {"wait": 10},
            _say(dmap, "210001"),
            {"wait": 12},
            _say(dmap, "210002"),
            {"wait": 10},
            _say(dmap, "210003"),
            {"wait": 10},
            _say(dmap, "210004"),
            {"wait": 10},
            _say(dmap, "210005"),
            {"wait": 14},
            {"dir": "maisie", "facing": "up", "sync": True},
            _say(dmap, "210006"),
            {"wait": 12},
            _say(dmap, "210007"),
            {"wait": 10},
            # Maisie walks left (467 -> 406) BEFORE d8 (in gap d7->d8) as Prelude BGM 400329 begins!
            {"bgm": "la329_la2_a010_event_Prelude.acb", "fade": 30},
            {"move": "maisie", "to_pos": _p58(406, 502), "speed": 14},
            {"dir": "maisie", "facing": "down", "sync": True},
            {"wait": 8},
            _say(dmap, "210008"),
            {"wait": 12},
            _say(dmap, "210009"),
            {"wait": 12},
            _say(dmap, "210010"),
            {"wait": 12},
            _say(dmap, "210011"),
            {"wait": 12},
            {"dir": "maisie", "facing": "left", "sync": True},
            _say(dmap, "210012"),
            {"wait": 14},
            _say(dmap, "210013"),
            {"wait": 12},
            _say(dmap, "210014"),
            {"wait": 10},
            {"move": "maisie", "to_pos": _p58(406, 468), "speed": 12},
            {"dir": "maisie", "facing": "down", "sync": True},
            _say(dmap, "210015"),
            {"wait": 10},
            _say(dmap, "210016"),
            {"wait": 12},
            {"emote": "diezell", "kind": "silence", "frames": 65, "offset_x": 0, "offset_y": -10},
            {"wait": 40},
            _say(dmap, "210017"),
            {"wait": 10},
            _say(dmap, "210018"),
            {"wait": 10},
            _say(dmap, "210019"),
            {"wait": 12},
            _say(dmap, "210020"),
            {"wait": 10},
            {"move": "maisie", "to_pos": _p58(406, 502), "speed": 10},
            _say(dmap, "210021"),
            {"wait": 10},
            _say(dmap, "210022"),
            {"wait": 10},
            _say(dmap, "210023"),
            {"wait": 10},
            # Maisie steps right to (468, 505) BEFORE d24, then finishes to (528, 505) in gap d24->d25!
            {"move": "maisie", "to_pos": _p58(468, 505), "speed": 14},
            {"dir": "maisie", "facing": "down", "sync": True},
            _say(dmap, "210024"),
            {"wait": 8},
            {"move": "maisie", "to_pos": _p58(528, 505), "speed": 14},
            {"dir": "maisie", "facing": "down", "sync": True},
            {"wait": 10},
            _say(dmap, "210025"),
            {"wait": 10},
            {"emote": "diezell", "kind": "anger", "frames": 40, "offset_x": 0, "offset_y": -10},
            {"wait": 20},
            _say(dmap, "210026"),
            {"wait": 10},
            _say(dmap, "210027"),
            {"wait": 10},
            _say(dmap, "210028"),
            {"wait": 30},
            {"dir": "diezell", "facing": "down", "sync": True},
            {"wait": 30},
            _say(dmap, "210029"),
            {"wait": 10},
            {"emote": "maisie", "kind": "smile", "frames": 50, "offset_x": 0, "offset_y": -10},
            {"wait": 24},
            _say(dmap, "210030"),
            {"wait": 30},
            {"dir": "diezell", "facing": "up", "sync": True},
            {"wait": 30},
            _say(dmap, "210031"),
            {"wait": 180},
            {"letterbox": False},
            {"bgm_fadeout": 60},
        ],
    }
    return merge_chunk_specs([{"spec": spec, "strip_end_scene": False}], [], {}, tellers)


# ---------------------------------------------------------------------------
# Roundtrip + TOC Sort + Gate 1 Verifier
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
                    raise RuntimeError(f"{cpk_path.name}: ev {ev['event_id']} rect exceeds {fn} ({pw},{ph})")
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
        raise RuntimeError(f"{cpk_path.name}: Japanese character leaked into event_text.txt")
    text_lines = [ln for ln in raw_text.split("\r\n") if ln]
    for line in text_lines:
        if line.count(",") != 1:
            raise RuntimeError(f"{cpk_path.name}: unsafe ASCII comma in text line: {line!r}")

    trans_flags, trans_checked = gate1._check_scene_transitions(doc)
    if trans_flags:
        raise RuntimeError(f"{cpk_path.name}: {len(trans_flags)} transition flag(s): {trans_flags}")

    return {
        "cpk": cpk_path.name,
        "size": cpk_path.stat().st_size,
        "active_maps": active_map_ids,
        "events": total_events,
        "script_cmds": total_cmds,
        "text_rows": len(text_lines),
        "transition_flags": len(trans_flags),
        "transition_ops_checked": trans_checked,
    }


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--out-dir", type=Path, default=OUT_DIR)
    args = ap.parse_args()

    scenes_by_id = load_dialogues()
    sprites = extract_custom_sprites()
    sub_298781 = ebc.load_submaps_from_map_cpk(MAP_298781_CPK)

    out_dir: Path = args.out_dir
    out_dir.mkdir(parents=True, exist_ok=True)

    jobs: list[tuple[str, dict[str, Any], Path, list[str], list[int]]] = [
        ("398780101", build_398780101(scenes_by_id["398780101"], sprites), TEMPLATE_6FILE, [FN_KRAIN, FN_DEAD, FN_TITLE], [0, 1, 2]),
        ("398780102", build_398780102(scenes_by_id["398780102"], sprites), TEMPLATE_5FILE, [FN_DZLIE, FN_DEAD], [3]),
        ("398780201", build_398780201(scenes_by_id["398780201"], sprites), TEMPLATE_4FILE, [FN_DZLIE], [4, 5]),
        ("398780202", build_398780202(scenes_by_id["398780202"], sprites), TEMPLATE_4FILE, [FN_GATE], [6, 7, 5, 4]),
        ("398780301", build_398780301(scenes_by_id["398780301"], sprites), TEMPLATE_7FILE, [FN_DZBED, FN_MSBED, FN_EBED, FN_HOLE], [5, 6, 7]),
        ("398780302", build_398780302(scenes_by_id["398780302"], sprites), TEMPLATE_5FILE, [FN_MECH, FN_FIRE], [9, 25]),
        ("398780303", build_398780303(scenes_by_id["398780303"]), TEMPLATE_3FILE, [], [10, 11, 12]),
        ("398780401", build_398780401(scenes_by_id["398780401"]), TEMPLATE_3FILE, [], [12]),
        ("398780402", build_398780402(scenes_by_id["398780402"]), TEMPLATE_3FILE, [], [13]),
    ]

    total_rows = 0
    expected_total = 0
    for stem, doc, tpl, pngs, active_mids in jobs:
        cpk_out = ebc.build_scene_cpk(stem, doc, out_dir / f"{stem}.cpk", template_cpk=tpl)
        rep = verify_cpk_roundtrip(cpk_out, stem, pngs, sub_298781, active_mids)
        total_rows += rep["text_rows"]
        expected_total += len(scenes_by_id[stem]["dialogue"])
        print(f"PASS {stem}.cpk:", json.dumps(rep, ensure_ascii=False))

    if total_rows != expected_total:
        raise RuntimeError(f"Dialogue count mismatch: compiled {total_rows} != JSON {expected_total}")
    print(f"ALL 9 AREA-878 PART 1 CPKs VERIFIED ({total_rows}/{expected_total} dialogues, 0 transition flags).")


if __name__ == "__main__":
    main()
