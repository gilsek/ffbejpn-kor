#!/usr/bin/env python3
"""Compile all 8 surviving-standard-map scenes of Story Event 775 (幻の設計書 / 환영의 설계서).

Reads:
  - translations/story-reconstruct/775_s1_s2_dialogues.json
  - translations/story-reconstruct/775_s3_s4_dialogues.json
  - translations/story-reconstruct/775_s5_s6_dialogues.json
  - translations/story-reconstruct/775_s7_s8_dialogues.json
  - build/out/story_reconstruct/775/videos/jp_full_kwwSIxxOpVY.mp4 (for 4 clean median-diff poses)
  - Genuine JP surviving standard map CPKs in D:/Downloads/ffbejpdata/ffbejpdata/:
      - 550210100.cpk (Map 502101, submap 1: 397750101, 397750804)
      - 121010200.cpk (Map 221102, submap 39: 397750102; submap 46: 397750301)
      - 121010400.cpk (Map 221104, submap 0: 397750202)
      - 121010300.cpk (Map 221103, submap 6: 397750203)
      - 122010200.cpk (Map 222103, submap 7: 397750502)
      - 121020100.cpk (Map 222101, submaps 19 & 5: 397750803)
  - Genuine JP sprite sources:
      - 550512103.cpk -> pc100000510.png (Season 2 Lid -> 348x232 6x4 walk sheet lid_s2_775.png)
      - npc1.cpk      -> npc100000710.png (Season 2 Jake -> 348x232 6x4 walk sheet jake_s2_775.png)
      - 121020103.cpk -> npc100002501.png (Evan special pose sheet: collapsed cell)
  - Clean CPK templates:
      - 737060701.cpk (3-file), 111010101.cpk (4-file),
        122010204.cpk (5-file), 131020101.cpk (6-file)

Outputs (under build/out/story_reconstruct/775/):
  - 397750101.cpk (mission 7750101 1/2: 리드의 추억 1/2)
  - 397750102.cpk (mission 7750101 2/2: 리드의 추억 2/2)
  - 397750202.cpk (mission 7750206: 장치의 가능성)
  - 397750203.cpk (mission 7750208: 헬틱의 연구)
  - 397750301.cpk (mission 7750301: 무기 개발 부대)
  - 397750502.cpk (mission 7750507: 의혹의 핵심)
  - 397750803.cpk (mission 7750808 1/2: 나아가야 할 길 1/2 — submap 19 -> move_map -> submap 5)
  - 397750804.cpk (mission 7750808 2/2: 나아가야 할 길 2/2)

Usage:
  PYTHONIOENCODING=utf-8 python -I -X utf8 build/make_775_stdmap_cpks.py
"""
from __future__ import annotations

import argparse
import io
import json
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
import cpk_inplace  # noqa: E402
import event_bin_compiler as ebc  # noqa: E402
import qa_story_gate1 as gate1  # noqa: E402
import video_scene_tracker as vst  # noqa: E402
from story_backgrounds import linked_775  # noqa: E402
from export_missing_unit_motions import extract_cpk_files  # noqa: E402

DIALOGUES_DIR = ROOT / "translations" / "story-reconstruct"
OUT_DIR = ROOT / "build" / "out" / "story_reconstruct" / "775"
JP_VIDEO = OUT_DIR / "videos" / "jp_full_kwwSIxxOpVY.mp4"

# Clean CriWare templates (Sorted=1, CpkMode=2, Align=8)
TEMPLATE_3FILE = JP_PACK / "737060701.cpk"  # 3 event files + 0 PNG slots
TEMPLATE_4FILE = JP_PACK / "111010101.cpk"  # 3 event files + 1 PNG slot
TEMPLATE_5FILE = JP_PACK / "122010204.cpk"  # 3 event files + 2 PNG slots
TEMPLATE_6FILE = JP_PACK / "131020101.cpk"  # 3 event files + 3 PNG slots

# Surviving standard JP base map CPKs
MAP_502101_CPK = JP_PACK / "550210100.cpk"  # submap 1 (21x50): 397750101, 397750804
MAP_221102_CPK = JP_PACK / "121010200.cpk"  # submap 39 (22x50): 397750102; submap 46 (64x22): 397750301
MAP_221104_CPK = JP_PACK / "121010400.cpk"  # submap 0 (30x32): 397750202
MAP_221103_CPK = JP_PACK / "121010300.cpk"  # submap 6 (43x60): 397750203
MAP_222103_CPK = JP_PACK / "122010200.cpk"  # submap 7 (93x55): 397750502
MAP_222101_CPK = JP_PACK / "121020100.cpk"  # submap 19 (33x32) & submap 5 (34x54): 397750803

# Genuine sprite source CPKs
S2_PC_SOURCE_CPK = JP_PACK / "550512103.cpk"    # pc100000510.png (Season 2 Lid)
EVAN_POSE_CPK = JP_PACK / "121020103.cpk"       # npc100002501.png (Evan collapsed)

# Unique CCTextureCache-safe PNG filenames (<= 16 chars to fit template TOC slots in-place)
LID_WALK_FILENAME = "lid_s2_775.png"
JAKE_WALK_FILENAME = "jake_s2_775.png"
EVENT_TITLE_FILENAME = "evname_775ko.png"
ULRICA_DEAD_FILENAME = "ulr_dead_775.png"
HELTICH_KNEEL_FILENAME = "hel_k775.png"
KILLIAN_AXE_FILENAME = "kil_axe_775.png"
ULRICA_BED_FILENAME = "ulr_bed_775.png"
EVAN_POSE_FILENAME = "npc100002501.png"  # genuine 232x232 everywhere -> zero dimension collision

EVENT_TITLE_FONT = Path(r"C:\Windows\Fonts\NotoSerifKR-VF.ttf")

# Portrait crop geometry of jp_full_kwwSIxxOpVY.mp4 (1280x720 @ 30fps)
CROP_X0, CROP_X1 = 431, 847
VID_SCALE = 0.65
WORLD_W, WORLD_H = 640.0, 1136.0
ACTOR_SCALE = 1.86

# Consistent Korean teller table across all 8 scenes
TELLERS_KO: dict[str, tuple[int, str]] = {
    "리드": (300000, "리드"),
    "제이크": (300001, "제이크"),
    "울리카": (300002, "울리카"),
    "헬틱": (300003, "헬틱"),
    "에반": (300004, "에반"),
    "킬리언": (300005, "킬리언"),
    "느긋한 병사": (300006, "느긋한 병사"),
    "온화한 말투의 병사": (300007, "온화한 말투의 병사"),
    "라자로프 박사": (300008, "라자로프 박사"),
}


# ---------------------------------------------------------------------------
# Asset extractors & sprite builders
# ---------------------------------------------------------------------------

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


def _png_bytes(rgba: np.ndarray) -> bytes:
    buf = io.BytesIO()
    Image.fromarray(rgba, mode="RGBA").save(buf, format="PNG")
    return buf.getvalue()


def build_775_walk_sheet(src_png_bytes: bytes, *, first_row: int) -> bytes:
    """Pack Lid or Jake's 64px cells into the event player's six-phase walk cycle."""
    src = np.asarray(Image.open(io.BytesIO(src_png_bytes)).convert("RGBA"))
    # The full player sheets start with four standing rows. Their walk rows
    # follow the running block. Jake's short NPC sheet starts at the walk.
    if (src.shape[:2], first_row) not in {((1600, 448), 16), ((576, 448), 0)}:
        raise ValueError("Unexpected 775 walk sheet layout")
    out = np.zeros((4 * 58, 6 * 58, 4), dtype=np.uint8)
    for row in range(4):
        sy = (first_row + row) * 64
        for col in range(6):
            sx = col * 64
            cell = src[sy:sy + 64, sx:sx + 64]
            y, x = np.where(cell[:, :, 3] > 128)
            if not len(y) or x.min() < 3 or x.max() >= 61:
                raise ValueError("Clipped 775 walk cell")
            # Crop transparent padding and the faint ends of the shadow only.
            # Keep the feet level without resampling any opaque pixels.
            top = min(int(y.min()), max(0, int(y.max()) - 55))
            if top > 6 or y.max() >= top + 58:
                raise ValueError("Clipped 775 walk pose")
            out[row * 58:(row + 1) * 58, col * 58:(col + 1) * 58] = cell[top:top + 58, 3:61]
    return _png_bytes(out)


def render_eventname_775_ko_bytes(title: str = "환영의 설계서") -> bytes:
    """Render 640x96 warm amber/gold serif Korean title PNG matching JP town1.cpk/eventname_775.png."""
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

    # Soft dark drop shadow
    outer_dil = mask_bold.filter(ImageFilter.MaxFilter(17))
    shadow_a = np.array(outer_dil.filter(ImageFilter.GaussianBlur(8)), dtype=np.float32) / 255.0
    shadow_layer = np.zeros((sh, sw, 4), dtype=np.float32)
    shadow_layer[:, :, 0] = 18.0
    shadow_layer[:, :, 1] = 8.0
    shadow_layer[:, :, 3] = np.clip(shadow_a * 0.94, 0.0, 1.0) * 255.0
    shadow_shifted = np.zeros_like(shadow_layer)
    shadow_shifted[3:, :, :] = shadow_layer[:-3, :, :]

    rim_outer = np.array(mask_bold.filter(ImageFilter.MaxFilter(15)).filter(ImageFilter.GaussianBlur(0.8)), dtype=np.float32) / 255.0
    rim_dark = np.array(mask_bold.filter(ImageFilter.MaxFilter(11)).filter(ImageFilter.GaussianBlur(0.6)), dtype=np.float32) / 255.0

    ys = np.where(m > 0.1)[0]
    y0, y1 = int(ys.min()), int(ys.max())
    t = np.clip((np.arange(sh, dtype=np.float32)[:, None] - y0) / max(1, y1 - y0), 0.0, 1.0)
    # Warm gold/amber gradient matching 幻の設計書 title banner in 397750101
    stops = np.array([0.0, 0.22, 0.50, 0.78, 1.0], dtype=np.float32)
    cols = np.array([
        [255, 246, 205],
        [252, 212, 112],
        [236, 152,  58],
        [192,  92,  28],
        [136,  48,  14],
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
    fill_rgb = np.clip(grad + top_bevel[:, :, None] * 65.0 - bot_bevel[:, :, None] * 45.0, 0, 255)

    def _over(bg: np.ndarray, fg: np.ndarray) -> np.ndarray:
        fa = fg[:, :, 3:4] / 255.0
        ba = bg[:, :, 3:4] / 255.0
        oa = fa + ba * (1.0 - fa)
        safe_oa = np.where(oa > 1e-6, oa, 1.0)
        orgb = (fg[:, :, :3] * fa + bg[:, :, :3] * ba * (1.0 - fa)) / safe_oa
        return np.concatenate([orgb, oa * 255.0], axis=2)

    rim_outer_layer = np.zeros((sh, sw, 4), dtype=np.float32)
    rim_outer_layer[:, :, :3] = [245.0, 195.0, 95.0]
    rim_outer_layer[:, :, 3] = rim_outer * 235.0

    rim_dark_layer = np.zeros((sh, sw, 4), dtype=np.float32)
    rim_dark_layer[:, :, :3] = [52.0, 20.0, 8.0]
    rim_dark_layer[:, :, 3] = rim_dark * 255.0

    fill_layer = np.zeros((sh, sw, 4), dtype=np.float32)
    fill_layer[:, :, :3] = fill_rgb
    fill_layer[:, :, 3] = m * 255.0

    comp = _over(shadow_shifted, rim_outer_layer)
    comp = _over(comp, rim_dark_layer)
    comp = _over(comp, fill_layer)
    out_img = Image.fromarray(np.clip(comp, 0, 255).astype(np.uint8), mode="RGBA").resize((w, h), Image.LANCZOS)
    buf = io.BytesIO()
    out_img.save(buf, format="PNG")
    return buf.getvalue()


def _keep_largest_cc(mask: np.ndarray) -> np.ndarray:
    n, lbl, st, _ = cv2.connectedComponentsWithStats((mask > 0).astype(np.uint8))
    if n <= 1:
        return mask
    lg = 1 + int(np.argmax(st[1:, cv2.CC_STAT_AREA]))
    out = np.zeros_like(mask)
    out[lbl == lg] = 255
    return out


# Native battle sheets keep the actor silhouette separate from the floor. Atlas
# rectangles for the two downed poses come from the unit's dead/dying CGG rows.
NATIVE_POSES = {
    "killian_axe": ("unit6.cpk", "unit_ills_100013404.png", (0, 0, 109, 77), 162),
    "heltich_bat": ("unit3.cpk", "unit_ills_100005703.png", (0, 0, 85, 86), 160),
    "ulrica_brk": ("unit3.cpk", "unit_ills_100006003.png", (0, 0, 78, 67), 186),
    "heltich_kneel": ("unit3.cpk", "unit_anime_100005703.png", (896, 0, 112, 72), 166),
    "ulrica_dead": ("unit3.cpk", "unit_anime_100006003.png", (80, 80, 80, 80), 186),
}


def native_pose_bytes(pose: str) -> bytes:
    package, filename, (x, y, w, h), _ = NATIVE_POSES[pose]
    raw = extract_cpk_files(JP_PACK / package, {filename})[filename]
    with Image.open(io.BytesIO(raw)) as sheet:
        if x + w > sheet.width or y + h > sheet.height:
            raise ValueError(f"{pose}: source rectangle outside {filename}")
    return raw


def native_pose(name: str, event_id: int, image_id: int, pos: tuple[int, int], *,
                visible: bool = True, layer: int = 2, revers: int = 0) -> dict[str, Any]:
    pose = "heltich_bat" if name in ("heltich_bat_r", "heltich_bat_end") else name
    _, _, (x, y, w, h), scale = NATIVE_POSES[pose]
    return dict(name=name, event_id=event_id, image_id=image_id, pos=pos, size=(w, h),
                image_x=x, image_y=y, dir="down", visible=visible, scale=scale, layer=layer, revers=revers)


def extract_video_special_poses() -> dict[str, bytes]:
    """Use the game sheets for combat poses. Only the head under the blanket is sampled."""
    cap = cv2.VideoCapture(str(JP_VIDEO))
    if not cap.isOpened():
        raise FileNotFoundError(f"JP reference video not found: {JP_VIDEO}")
    fps = float(cap.get(cv2.CAP_PROP_FPS) or 30.0)

    def _med_frame(t_list: np.ndarray) -> np.ndarray:
        frs = []
        for t in t_list:
            cap.set(cv2.CAP_PROP_POS_FRAMES, int(round(float(t) * fps)))
            ok, raw = cap.read()
            if ok:
                frs.append(raw[:, CROP_X0:CROP_X1])
        return np.median(np.stack(frs, axis=0), axis=0).astype(np.uint8)

    def _bg_warp(cpk_path: Path, submap_id: int, cam_x: float, cam_y: float) -> np.ndarray:
        bgr, _ = vst.render_submap_reference(cpk_path, JP_PACK / "map_common.cpk", target_map_id=submap_id)
        lw, tw = cam_x - WORLD_W / 2.0, cam_y - WORLD_H / 2.0
        M = np.float32([[VID_SCALE, 0, -lw * VID_SCALE], [0, VID_SCALE, -tw * VID_SCALE]])
        return cv2.warpAffine(bgr, M, (CROP_X1 - CROP_X0, 720), flags=cv2.INTER_AREA)

    def _extract_cell(
        med: np.ndarray,
        bg: np.ndarray,
        roi_v: tuple[int, int, int, int],
        out_w: int,
        out_h: int,
        diff_thr: int,
        largest_only: bool = True,
        align_bottom: bool = False,
    ) -> np.ndarray:
        vx0, vy0, vx1, vy1 = roi_v
        fc = med[vy0:vy1, vx0:vx1]
        bc = bg[vy0:vy1, vx0:vx1]
        diff = np.max(np.abs(fc.astype(np.int16) - bc.astype(np.int16)), axis=2)
        mask = (diff > diff_thr).astype(np.uint8) * 255
        k = cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (3, 3))
        mask = cv2.morphologyEx(mask, cv2.MORPH_CLOSE, k)
        mask = cv2.morphologyEx(mask, cv2.MORPH_OPEN, k)
        if largest_only:
            mask = _keep_largest_cc(mask)
        rgba_v = np.dstack([cv2.cvtColor(fc, cv2.COLOR_BGR2RGB), mask])
        inv_sc = 1.0 / (ACTOR_SCALE * VID_SCALE)
        sw = max(4, int(round(rgba_v.shape[1] * inv_sc)))
        sh = max(4, int(round(rgba_v.shape[0] * inv_sc)))
        src = cv2.resize(rgba_v, (sw, sh), interpolation=cv2.INTER_AREA)
        cell = np.zeros((out_h, out_w, 4), dtype=np.uint8)
        cw, ch = min(sw, out_w), min(sh, out_h)
        ox = (out_w - cw) // 2
        oy = (out_h - ch - 2) if align_bottom else ((out_h - ch) // 2)
        cell[oy : oy + ch, ox : ox + cw] = src[:ch, :cw]
        return cell

    # Ulrica sleeping in bed (397750803 Part 1)
    bg19 = _bg_warp(MAP_222101_CPK, 19, 926.8, 1248.4)
    med803 = _med_frame(np.linspace(1615.0, 1660.0, 12))
    ulr_bed = _extract_cell(med803, bg19, (112, 212, 160, 240), 58, 58, diff_thr=26, largest_only=True)

    cap.release()
    return {
        ULRICA_DEAD_FILENAME: native_pose_bytes("ulrica_dead"),
        HELTICH_KNEEL_FILENAME: native_pose_bytes("heltich_kneel"),
        KILLIAN_AXE_FILENAME: native_pose_bytes("killian_axe"),
        ULRICA_BED_FILENAME: _png_bytes(ulr_bed),
    }


def load_all_775_dialogues() -> dict[str, dict[str, Any]]:
    out: dict[str, dict[str, Any]] = {}
    for p in sorted(DIALOGUES_DIR.glob("775_s*_dialogues.json")):
        d = json.loads(p.read_text(encoding="utf-8"))
        scenes = d.get("scenes", {})
        it = scenes.items() if isinstance(scenes, dict) else [(str(s["scene_id"]), s) for s in scenes]
        for sid, s in it:
            out[str(sid)] = s
    return out


def _dialogue_map(scene_json: dict[str, Any]) -> dict[str, dict[str, Any]]:
    return {str(row["row_id"]): row for row in scene_json["dialogue"]}


def _scene_tellers(scene_json: dict[str, Any]) -> dict[int, str]:
    used: dict[int, str] = {}
    for row in scene_json["dialogue"]:
        spk = str(row["ko_speaker"])
        tid, label = TELLERS_KO[spk]
        used[tid] = label
    return used


def _say(dmap: dict[str, dict[str, Any]], row_id: str, wait_tail: int = 160) -> dict[str, Any]:
    row = dmap[row_id]
    spk = str(row["ko_speaker"])
    tid, _ = TELLERS_KO[spk]
    ko = ebc.sanitize_ko_text(str(row["ko_text"])).replace("\n", "<br>")
    return {
        "say": f"<name={tid}><br>{ko}<wait={wait_tail}>",
        "text_id": int(row_id),
    }


# ---------------------------------------------------------------------------
# 1. Scene 397750101 — 리드의 추억 (1/2) [550210100.cpk submap 1, 21x50]
# ---------------------------------------------------------------------------

def build_scene_397750101_spec(
    scene_json: dict[str, Any],
    lid_png: bytes,
    jake_png: bytes,
    title_png: bytes,
) -> dict[str, Any]:
    dmap = _dialogue_map(scene_json)
    return {
        "version": ebc.DEFAULT_VERSION,
        "map_id": 1,
        "base_map_cpk": MAP_502101_CPK,
        "start_tile": (10, 36),
        "start_dir": "down",
        "camera": {"pos": (610, 2141)},  # CV: (610.0, 2141.0) -> pans to (610, 2310) at t=32.8..34.8s
        "bgm": "la301_dungeon_temple1.acb",  # 400301 (JP corr 0.97)
        "bgm_fade": 60,
        "fade_in": {"rgb": (0, 0, 0), "speed": 2, "layer": 3, "hold": 40},
        "fade_out": {"rgb": (0, 0, 0), "speed": 2, "layer": 3, "hold": 40},
        "letterbox": False,  # opens at 12.23s; closes at 57.60s before golden title banner
        "tellers": _scene_tellers(scene_json),
        "extra_resources": [
            {"id": 30001, "name": LID_WALK_FILENAME},
            {"id": 30002, "name": JAKE_WALK_FILENAME},
            {"id": 30003, "name": EVENT_TITLE_FILENAME},
        ],
        "extra_files": {
            LID_WALK_FILENAME: lid_png,
            JAKE_WALK_FILENAME: jake_png,
            EVENT_TITLE_FILENAME: title_png,
        },
        "actors": [
            # Season 2 Jake: spawns offscreen north (dy=-628 <= -470), walks south to (548, 1975)
            {
                "name": "jake",
                "event_id": 200001,
                "image_id": 30002,
                "image_x": 0,
                "image_y": 0,
                "size": (58, 58),
                "pos": (548, 1520),
                "dir": "down",
                "allow_dir_row": True,
                "anime_setting": 0,
                "anime_pattern": 6,
                "anime_frame": 8,
                "visible": True,
                "scale": 186,
                "layer": 2,
            },
            # Season 2 Lid: spawns offscreen north (dy=-628 <= -470), walks south to (577, 1864)
            {
                "name": "lid",
                "event_id": 200002,
                "image_id": 30001,
                "image_x": 0,
                "image_y": 0,
                "size": (58, 58),
                "pos": (577, 1520),
                "dir": "down",
                "allow_dir_row": True,
                "anime_setting": 0,
                "anime_pattern": 6,
                "anime_frame": 8,
                "visible": True,
                "scale": 186,
                "layer": 2,
            },
        ],
        "steps": [
            # Pre-dialogue establishing beat (~2.1s), then Jake walks down from north (turns right immediately on arrival),
            # Lid follows 1.5s later
            {"wait": 125},
            {
                "parallel": [
                    {"move": "jake", "to_pos": (548, 1975), "speed": 20},
                    {"wait": 90},
                    {"move": "lid", "to_pos": (577, 1864), "speed": 20},
                    {"wait": 140},
                    {"dir": "jake", "facing": "right"},
                ]
            },
            {"dir": "lid", "facing": "left", "sync": True},
            {"wait": 24},
            {"letterbox": True},
            {"wait": 8},
            # d1 (12.60..15.07s): Lid turns down mid-dialogue (~14.0s)
            {
                "parallel": [
                    _say(dmap, "210001"),
                    {"wait": 84},
                    {"dir": "lid", "facing": "down"},
                ]
            },
            {"wait": 18},
            # d2 (16.07..20.40s): Jake turns up toward Lid (~16.7s)
            {
                "parallel": [
                    _say(dmap, "210002"),
                    {"wait": 36},
                    {"dir": "jake", "facing": "up"},
                ]
            },
            {"wait": 18},
            # d3 (21.33..24.73s): Lid turns right gesturing ahead (~22.0s)
            {
                "parallel": [
                    _say(dmap, "210003"),
                    {"wait": 42},
                    {"dir": "lid", "facing": "right"},
                ]
            },
            {"wait": 18},
            # d4 (25.73..31.40s): Jake turns right & runs offscreen east (dx=+332 >= 300)
            {
                "parallel": [
                    _say(dmap, "210004"),
                    {"wait": 38},
                    {"dir": "jake", "facing": "right"},
                    {"wait": 18},
                    {"move": "jake", "to_pos": (940, 1975), "speed": 20},
                ]
            },
            {"hide": "jake", "sync": True},
            # Gap d4->d5 (31.4..38.0s): Lid holds right until ~32.0s, turns down, camera pans south (2141->2310, speed=15)
            # as Lid walks to (577, 2040), holds down briefly, looks right (35.8..36.6s), then turns down
            {"wait": 35},
            {"dir": "lid", "facing": "down", "sync": True},
            {"wait": 8},
            {
                "parallel": [
                    {"camera": {"to_pos": (610, 2310), "speed": 15}},
                    {"move": "lid", "to_pos": (577, 2040), "speed": 15},
                ]
            },
            {"wait": 36},
            {"dir": "lid", "facing": "right", "sync": True},
            {"wait": 45},
            {"dir": "lid", "facing": "down", "sync": True},
            {"wait": 55},
            _say(dmap, "210005"),
            {"wait": 18},
            # Gap d5->d6 (43.8..45.6s): silence (...) emote over Lid (visually verified in emotes_verify.png)
            {"emote": "lid", "kind": "silence", "frames": 80, "offset_x": 0, "offset_y": -10},
            {"wait": 16},
            _say(dmap, "210006"),
            {"wait": 20},
            # Gap d6->d7 (52.4s): Lid turns left wistfully
            {"dir": "lid", "facing": "left", "sync": True},
            {"wait": 24},
            _say(dmap, "210007"),
            {"wait": 20},
            {"letterbox": False},
            {"wait": 45},
            # Golden event title banner "환영의 설계서" (t=60.5..64.0s)
            {"event_title": EVENT_TITLE_FILENAME, "frames": 120},
            {"wait": 60},
            {"bgm_fadeout": 60},
        ],
    }


# ---------------------------------------------------------------------------
# 2. Scene 397750102 — 리드의 추억 (2/2) [121010200.cpk submap 39, 22x50]
# ---------------------------------------------------------------------------

def build_scene_397750102_spec(scene_json: dict[str, Any]) -> dict[str, Any]:
    dmap = _dialogue_map(scene_json)
    return {
        "version": ebc.DEFAULT_VERSION,
        "map_id": 39,
        "base_map_cpk": MAP_221102_CPK,
        "start_tile": (8, 28),
        "start_dir": "up",
        "camera": {"pos": (465, 841)},  # CV: sky overlook (465, 841) -> pans south to (465, 1644) at speed=30
        "bgm": "la310_dungeon_bog1.acb",  # 400310 (JP corr 0.97)
        "bgm_fade": 60,
        "fade_in": {"rgb": (0, 0, 0), "speed": 2, "layer": 3, "hold": 40},
        "fade_out": False,  # manual fade-out runs in parallel with Ulrica's post-dialogue walk-out
        "letterbox": False,
        "tellers": _scene_tellers(scene_json),
        "actors": [
            # Heltich (58x116): spawns offscreen south (dy=+476 >= 470 relative to final cam_y=1644)
            {
                "name": "heltich",
                "event_id": 200001,
                "npc_id": 100004000,
                "pos": (377, 2120),
                "size": (58, 116),
                "dir": "up",
                "visible": True,
                "scale": 186,
            },
            # Ulrica (58x58): spawns offscreen south (dy=+556 >= 470 relative to final cam_y=1644)
            {
                "name": "ulrica",
                "event_id": 200002,
                "npc_id": 100003900,
                "pos": (464, 2200),
                "size": (58, 58),
                "dir": "up",
                "visible": True,
                "scale": 186,
            },
        ],
        "steps": [
            # Hold sky overlook (73.3..79.4s) then pan smoothly south at exact speed=30 (180 px/s) to (465, 1644)
            {"wait": 395},
            {"camera": {"to_pos": (465, 1644), "speed": 30}},
            {"wait": 24},
            # Heltich & Ulrica walk up onto the mountain ledge facing north (84.2..88.5s)
            {
                "parallel": [
                    {"move": "heltich", "to_pos": (377, 1479), "speed": 26},
                    {"wait": 50},
                    {"move": "ulrica", "to_pos": (464, 1653), "speed": 26},
                ]
            },
            {"wait": 50},
            {"letterbox": True},
            {"wait": 10},
            _say(dmap, "210001"),
            {"wait": 18},
            _say(dmap, "210002"),
            {"wait": 18},
            _say(dmap, "210003"),
            {"wait": 24},
            # Before d4 (104.5s): Heltich turns down toward Ulrica
            {"dir": "heltich", "facing": "down", "sync": True},
            {"wait": 16},
            _say(dmap, "210004"),
            {"wait": 18},
            _say(dmap, "210005"),
            {"wait": 20},
            # Gap d5->d6 (113.8..118.0s): Heltich walks offscreen left (dx=-413 <= -300), Ulrica turns left & silence emote
            {
                "parallel": [
                    {"move": "heltich", "to_pos": (50, 1479), "speed": 20},
                    {"wait": 60},
                    {"dir": "ulrica", "facing": "left"},
                ]
            },
            {"hide": "heltich", "sync": True},
            {"wait": 16},
            {"emote": "ulrica", "kind": "silence", "frames": 80, "offset_x": 0, "offset_y": -10},
            {"wait": 16},
            _say(dmap, "210006"),
            {"letterbox": False},
            {"wait": 45},
            # Post-dialogue (122.6..125.2s): Ulrica walks left offscreen (dx=-365 <= -300) as screen & BGM fade out
            {
                "parallel": [
                    {"move": "ulrica", "to_pos": (100, 1653), "speed": 18},
                    {"wait": 115},
                    {"bgm_fadeout": 60},
                    {"fade": "out", "rgb": (0, 0, 0), "speed": 2, "layer": 3, "hold": 40},
                ]
            },
            {"hide": "ulrica", "sync": True},
        ],
    }


# ---------------------------------------------------------------------------
# 3. Scene 397750202 — 장치의 가능성 [121010400.cpk submap 0, 30x32]
# ---------------------------------------------------------------------------

def build_scene_397750202_spec(scene_json: dict[str, Any]) -> dict[str, Any]:
    dmap = _dialogue_map(scene_json)
    return {
        "version": ebc.DEFAULT_VERSION,
        "map_id": 0,
        "base_map_cpk": MAP_221104_CPK,
        "start_tile": (12, 14),
        "start_dir": "down",
        "camera": {"pos": (723, 843)},  # CV: fixed (723.4, 842.7)
        "bgm": "la206_town_bord1.acb",  # 400206 (JP corr 0.98)
        "bgm_fade": 60,
        "fade_in": {"rgb": (0, 0, 0), "speed": 2, "layer": 3, "hold": 40},
        "fade_out": {"rgb": (0, 0, 0), "speed": 2, "layer": 3, "hold": 40},
        "letterbox": False,
        "tellers": _scene_tellers(scene_json),
        "actors": [
            {
                "name": "evan",
                "event_id": 200001,
                "npc_id": 100002500,
                "pos": (560, 564),
                "size": (58, 58),
                "dir": "down",
                "visible": True,
                "scale": 186,
            },
            {
                "name": "heltich",
                "event_id": 200002,
                "npc_id": 100004000,
                "pos": (696, 448),
                "size": (58, 116),
                "dir": "down",
                "visible": True,
                "scale": 186,
            },
            {
                "name": "ulrica",
                "event_id": 200003,
                "npc_id": 100003900,
                "pos": (637, 726),
                "size": (58, 58),
                "dir": "up",
                "visible": True,
                "scale": 186,
            },
        ],
        "steps": [
            {"wait": 30},
            {"letterbox": True},
            {"wait": 10},
            _say(dmap, "210001"),
            {"wait": 18},
            _say(dmap, "210002"),
            {"wait": 18},
            _say(dmap, "210003"),
            {"wait": 18},
            _say(dmap, "210004"),
            {"wait": 18},
            # Start of d5 (363.8s): Ulrica steps forward half-tile (637, 726) -> (637, 696)
            {
                "parallel": [
                    {"move": "ulrica", "to_pos": (637, 696), "speed": 15},
                    _say(dmap, "210005"),
                ]
            },
            {"wait": 18},
            # Start of d6 (369.8..370.2s): Heltich turns left toward Evan, Evan turns right toward Heltich
            {
                "parallel": [
                    {"dir": "heltich", "facing": "left"},
                    _say(dmap, "210006"),
                    {"wait": 24},
                    {"dir": "evan", "facing": "right"},
                ]
            },
            {"wait": 18},
            _say(dmap, "210007"),
            {"wait": 18},
            _say(dmap, "210008"),
            {"wait": 18},
            _say(dmap, "210009"),
            {"wait": 18},
            # Start of d10 (388.8s): both Evan & Heltich turn down toward Ulrica
            {
                "parallel": [
                    _say(dmap, "210010"),
                    {"wait": 24},
                    {"dir": "evan", "facing": "down"},
                    {"dir": "heltich", "facing": "down"},
                ]
            },
            {"wait": 18},
            _say(dmap, "210011"),
            {"wait": 18},
            {"letterbox": False},
            {"wait": 15},
            {"bgm_fadeout": 60},
        ],
    }


# ---------------------------------------------------------------------------
# 4. Scene 397750203 — 헬틱의 연구 [121010300.cpk submap 6, 43x60]
# ---------------------------------------------------------------------------

def build_scene_397750203_spec(
    scene_json: dict[str, Any],
    ulrica_dead_png: bytes,
    heltich_kneel_png: bytes,
) -> dict[str, Any]:
    dmap = _dialogue_map(scene_json)
    return {
        "version": ebc.DEFAULT_VERSION,
        "map_id": 6,
        "base_map_cpk": MAP_221103_CPK,
        "start_tile": (21, 10),
        "start_dir": "down",
        "camera": {"pos": (1246, 611)},  # CV: fixed (1245.5, 610.9)
        "bgm": "la310_dungeon_bog1.acb",  # 400310 (JP corr 0.97)
        "bgm_fade": 60,
        "fade_in": False,
        "fade_out": False,
        "letterbox": False,
        "tellers": _scene_tellers(scene_json),
        "extra_resources": [
            {"id": 30001, "name": ULRICA_DEAD_FILENAME},
            {"id": 30002, "name": HELTICH_KNEEL_FILENAME},
        ],
        "extra_files": {
            ULRICA_DEAD_FILENAME: ulrica_dead_png,
            HELTICH_KNEEL_FILENAME: heltich_kneel_png,
        },
        "actors": [
            {
                "name": "evan",
                "event_id": 200001,
                "npc_id": 100002500,
                "pos": (1130, 494),
                "size": (58, 58),
                "dir": "right",
                "visible": True,
                "scale": 186,
            },
            native_pose("ulrica_dead", 200002, 30001, (1235, 522)),
            native_pose("heltich_kneel", 200003, 30002, (1239, 493)),
            # Heltich standing base NPC (CV: 1248, 389) — stands up between d3 and d4
            {
                "name": "heltich",
                "event_id": 200004,
                "npc_id": 100004000,
                "pos": (1248, 389),
                "size": (58, 116),
                "dir": "down",
                "visible": False,
                "scale": 186,
            },
        ],
        "steps": [
            {"letterbox": True},
            {"wait": 10},
            {"fade": "in", "rgb": (0, 0, 0), "speed": 2, "layer": 3, "hold": 40},
            {"wait": 12},
            _say(dmap, "210001"),
            {"wait": 18},
            _say(dmap, "210002"),
            {"wait": 18},
            _say(dmap, "210003"),
            {"wait": 24},
            # Gap d3->d4 (414.5s): Heltich stands up facing down
            {"swap_pose": ("heltich_kneel", "heltich")},
            {"wait": 24},
            _say(dmap, "210004"),
            {"wait": 18},
            _say(dmap, "210005"),
            {"wait": 18},
            # Start of d6 (424.5s): Heltich turns left toward Evan
            {"dir": "heltich", "facing": "left", "sync": True},
            _say(dmap, "210006"),
            {"wait": 18},
            _say(dmap, "210007"),
            {"wait": 18},
            _say(dmap, "210008"),
            {"wait": 18},
            # Start of d9 (440.2s): Heltich turns down looking back at collapsed Ulrica
            {"dir": "heltich", "facing": "down", "sync": True},
            _say(dmap, "210009"),
            {"wait": 18},
            _say(dmap, "210010"),
            {"wait": 24},
            # Gap d10->d11 (450.2s): Evan turns down thoughtfully
            {"dir": "evan", "facing": "down", "sync": True},
            {"wait": 18},
            _say(dmap, "210011"),
            {"wait": 18},
            # Start of d12 (456.2s): Heltich turns left toward Evan
            {"dir": "heltich", "facing": "left", "sync": True},
            _say(dmap, "210012"),
            {"wait": 24},
            # Gap d12->d13 (462.6..465.2s): silence (...) emote over Evan, then Evan turns right toward Heltich
            {"emote": "evan", "kind": "silence", "frames": 80, "offset_x": 0, "offset_y": -10},
            {"wait": 20},
            {"dir": "evan", "facing": "right", "sync": True},
            {"wait": 14},
            _say(dmap, "210013"),
            {"wait": 18},
            {"wait": 15},
            {"bgm_fadeout": 60},
            {"fade": "out", "rgb": (0, 0, 0), "speed": 2, "layer": 3, "hold": 40},
            {"letterbox": False},
        ],
    }


# ---------------------------------------------------------------------------
# 5. Scene 397750301 — 무기 개발 부대 [121010200.cpk submap 46, 64x22]
# ---------------------------------------------------------------------------

def build_scene_397750301_spec(
    scene_json: dict[str, Any],
    killian_axe_png: bytes,
) -> dict[str, Any]:
    dmap = _dialogue_map(scene_json)
    return {
        "version": ebc.DEFAULT_VERSION,
        "map_id": 46,
        "base_map_cpk": MAP_221102_CPK,
        "start_tile": (19, 12),
        "start_dir": "down",
        "camera": {"pos": (1100, 692)},  # CV: fixed (1100.2, 691.6)
        "bgm": "la315_dungeon_mountains1.acb",  # 400315 (JP corr 0.96)
        "bgm_fade": 60,
        "fade_in": False,
        "fade_out": False,
        "letterbox": False,
        "tellers": _scene_tellers(scene_json),
        "extra_resources": [
            {"id": 30001, "name": KILLIAN_AXE_FILENAME},
        ],
        "extra_files": {
            KILLIAN_AXE_FILENAME: killian_axe_png,
        },
        "actors": [
            # Anchor the boots to the standing sprite when he puts away the axe.
            native_pose("killian_axe", 200001, 30001, (982, 543)),
            # Killian unarmed base NPC (CV: 1043, 551) — swaps in at d5
            {
                "name": "killian",
                "event_id": 200002,
                "npc_id": 100012200,
                "pos": (1043, 551),
                "size": (58, 58),
                "dir": "down",
                "visible": False,
                "scale": 186,
            },
            # Dirnado Gold Soldier (upper): starts (1160, 434) down -> walks to (1160, 493) left during d1
            {
                "name": "soldier_top",
                "event_id": 200003,
                "npc_id": 200100160,
                "pos": (1160, 434),
                "size": (58, 58),
                "dir": "down",
                "visible": True,
                "scale": 186,
            },
            # Dirnado Gold Soldier (lower): (1219, 637) left
            {
                "name": "soldier_bot",
                "event_id": 200004,
                "npc_id": 200100160,
                "pos": (1219, 637),
                "size": (58, 58),
                "dir": "left",
                "visible": True,
                "scale": 186,
            },
        ],
        "steps": [
            {"letterbox": True},
            {"wait": 10},
            {"fade": "in", "rgb": (0, 0, 0), "speed": 2, "layer": 3, "hold": 40},
            {"wait": 12},
            # d1 (478.5..483.9s): soldier_top walks south (1160, 434) -> (1160, 493), holds down, then turns left
            {
                "parallel": [
                    _say(dmap, "210001"),
                    {"wait": 18},
                    {"move": "soldier_top", "to_pos": (1160, 493), "speed": 12},
                    {"wait": 85},
                    {"dir": "soldier_top", "facing": "left"},
                ]
            },
            {"wait": 18},
            _say(dmap, "210002"),
            {"wait": 18},
            _say(dmap, "210003"),
            {"wait": 18},
            _say(dmap, "210004"),
            {"wait": 18},
            # d5 (502.0..507.5s): Killian stows double-blade axe (down), holds down, then turns right toward soldiers
            {
                "parallel": [
                    {"swap_pose": ("killian_axe", "killian")},
                    _say(dmap, "210005"),
                    {"wait": 75},
                    {"dir": "killian", "facing": "right"},
                ]
            },
            {"wait": 18},
            _say(dmap, "210006"),
            {"wait": 18},
            _say(dmap, "210007"),
            {"wait": 18},
            _say(dmap, "210008"),
            {"wait": 18},
            _say(dmap, "210009"),
            {"wait": 18},
            _say(dmap, "210010"),
            {"wait": 18},
            # d11 (535.9..540.0s): soldier_top glances down first (wait 24), then soldier_bot glances up (wait 65)
            {
                "parallel": [
                    _say(dmap, "210011"),
                    {"wait": 24},
                    {"dir": "soldier_top", "facing": "down"},
                    {"wait": 41},
                    {"dir": "soldier_bot", "facing": "up"},
                ]
            },
            {"wait": 18},
            # d12 (541.0..545.3s): both soldiers turn back left toward Killian
            {
                "parallel": [
                    _say(dmap, "210012"),
                    {"wait": 24},
                    {"dir": "soldier_top", "facing": "left"},
                    {"dir": "soldier_bot", "facing": "left"},
                ]
            },
            {"wait": 10},
            # Post-dialogue (545.8..547.6s): Killian marches left, then soldier_bot & soldier_top follow
            {
                "parallel": [
                    {"move": "killian", "to_pos": (860, 551), "speed": 20},
                    {"wait": 45},
                    {"move": "soldier_bot", "to_pos": (1060, 637), "speed": 20},
                    {"wait": 15},
                    {"move": "soldier_top", "to_pos": (1050, 560), "speed": 20},
                    {"bgm_fadeout": 60},
                ]
            },
            {"fade": "out", "rgb": (0, 0, 0), "speed": 2, "layer": 3, "hold": 40},
            {"letterbox": False},
        ],
    }


# ---------------------------------------------------------------------------
# 6. Scene 397750502 — 의혹의 핵심 [122010200.cpk submap 7, 93x55]
# ---------------------------------------------------------------------------

def build_scene_397750502_spec(
    scene_json: dict[str, Any],
    evan_sp_png: bytes,
) -> dict[str, Any]:
    dmap = _dialogue_map(scene_json)
    return {
        "version": ebc.DEFAULT_VERSION,
        "map_id": 7,
        "base_map_cpk": MAP_222103_CPK,
        "start_tile": (16, 11),
        "start_dir": "right",
        "camera": {"pos": (1115, 630)},  # CV: (1115, 630) -> pans left at speed=10 to (928, 630) across pre-dlg + d1 start
        "bgm": "la104_event_wrongness.acb",  # 400104 -> switches to 400317 at d4
        "bgm_fade": 60,
        "fade_in": {"rgb": (0, 0, 0), "speed": 2, "layer": 3, "hold": 40},
        "fade_out": {"rgb": (0, 0, 0), "speed": 2, "layer": 3, "hold": 40},
        "letterbox": False,
        "tellers": _scene_tellers(scene_json),
        "extra_resources": [
            {"id": 30001, "name": EVAN_POSE_FILENAME},
        ],
        "extra_files": {
            EVAN_POSE_FILENAME: evan_sp_png,
        },
        "actors": [
            # Evan base NPC: (782, 522) right -> steps to (870, 522) right during d4
            {
                "name": "evan",
                "event_id": 200001,
                "npc_id": 100002500,
                "pos": (782, 522),
                "size": (58, 58),
                "dir": "right",
                "visible": True,
                "scale": 186,
            },
            # Evan collapsed pose (npc100002501.png, cell 0,174,116x58, revers=1 verified NCC 0.83) at (836, 532)
            {
                "name": "evan_collapsed",
                "event_id": 200002,
                "image_id": 30001,
                "image_x": 0,
                "image_y": 174,
                "size": (116, 58),
                "pos": (836, 532),
                "dir": "down",
                "revers": 1,
                "visible": False,
                "scale": 186,
                "layer": 2,
            },
            # Dr. Lazarov: starts (929, 494) facing right overlooking skybridge
            {
                "name": "lazarov",
                "event_id": 200003,
                "npc_id": 100002200,
                "pos": (929, 494),
                "size": (58, 58),
                "dir": "right",
                "visible": True,
                "scale": 186,
            },
        ],
        "steps": [
            # Pre-dialogue smooth camera pan left across steel skybridge (962.5..966.5s); d1 opens as pan finishes
            {"camera": {"to_pos": (985, 630), "speed": 11}},
            {"letterbox": True},
            {
                "parallel": [
                    {"camera": {"to_pos": (928, 630), "speed": 11}},
                    _say(dmap, "210001"),
                ]
            },
            {"wait": 18},
            _say(dmap, "210002"),
            {"wait": 18},
            _say(dmap, "210003"),
            {"wait": 16},
            # BGM switches 400104 -> 400317 at ~981s (right as Evan confronts Lazarov in d4)
            {"bgm": "la317_dungeon_ruins1.acb", "fade": 0},
            # d4 (980.7..985.5s): Evan steps right from (782, 522) to (870, 522)
            {
                "parallel": [
                    _say(dmap, "210004"),
                    {"wait": 45},
                    {"move": "evan", "to_pos": (870, 522), "speed": 20},
                ]
            },
            {"wait": 18},
            # d5 (986.5..993.1s): Lazarov turns down (988.3s), steps down to (929, 528), walks left to (890, 528)
            {
                "parallel": [
                    _say(dmap, "210005"),
                    {"wait": 90},
                    {"dir": "lazarov", "facing": "down"},
                    {"wait": 18},
                    {"move": "lazarov", "to_pos": (929, 528), "speed": 15},
                    {"wait": 30},
                    {"move": "lazarov", "to_pos": (890, 528), "speed": 15},
                ]
            },
            # JP 993.37..994.07: peak white at 993.73, then reveal Evan on the ground.
            # The standalone flash left the field unchanged on the device.
            {"se": 101},
            {"fade": "out", "rgb": (255, 255, 255), "speed": 12, "layer": 3, "hold": 3},
            {"swap_pose": ("evan", "evan_collapsed")},
            {"fade": "in", "rgb": (255, 255, 255), "speed": 12, "layer": 3, "hold": 0},
            {"move": "lazarov", "to_pos": (929, 528), "speed": 24, "face_dir": False},
            {"dir": "lazarov", "facing": "left", "sync": True},
            {"wait": 16},
            _say(dmap, "210006"),
            {"wait": 18},
            # JP 998..1001: step north before line 7, then turn toward Evan only
            # after the westward walk ends. A turn during the walk is lost.
            {"move": "lazarov", "to_pos": (929, 469), "speed": 16},
            {
                "parallel": [
                    _say(dmap, "210007"),
                    {"wait": 12},
                    {"move": "lazarov", "to_pos": (870, 469), "speed": 16},
                    {"wait": 44},
                    {"dir": "lazarov", "facing": "down", "sync": True},
                ]
            },
            {"wait": 18},
            _say(dmap, "210008"),
            {"letterbox": False},
            {"wait": 110},
            {"bgm_fadeout": 60},
        ],
    }


# ---------------------------------------------------------------------------
# 7. Scene 397750803 — 나아가야 할 길 (1/2) [121020100.cpk submap 19 -> submap 5]
# ---------------------------------------------------------------------------

def build_scene_397750803_doc(
    scene_json: dict[str, Any],
    ulrica_bed_png: bytes,
) -> dict[str, Any]:
    dmap = _dialogue_map(scene_json)
    tellers = _scene_tellers(scene_json)
    extra_res = [{"id": 30001, "name": ULRICA_BED_FILENAME}]

    # --- Part 1: Submap 19 (Dilmagia Inn Room, 33x32, dlgs 210001..210010) ---
    part1_spec: dict[str, Any] = {
        "version": ebc.DEFAULT_VERSION,
        "map_id": 19,
        "base_map_cpk": MAP_222101_CPK,
        "start_tile": (16, 21),
        "start_dir": "left",
        "camera": {"pos": (927, 1248)},  # CV: fixed (926.8, 1248.4)
        "bgm": "la106_event_bonds.acb",  # 400106 (JP corr 0.97)
        "bgm_fade": 60,
        "fade_in": {"rgb": (0, 0, 0), "speed": 2, "layer": 3, "hold": 40},
        "fade_out": False,  # manual fade-out before move_map -> submap 5
        "letterbox": False,
        "tellers": tellers,
        "extra_resources": extra_res,
        "actors": [
            # Ulrica sleeping in inn bed (CV: 762, 976, NCC 0.964)
            {
                "name": "ulrica_bed",
                "event_id": 200001,
                "image_id": 30001,
                "image_x": 0,
                "image_y": 0,
                "size": (58, 58),
                "pos": (762, 976),
                "dir": "down",
                "visible": True,
                "scale": 186,
                "layer": 2,
            },
            # Heltich standing beside bed facing left (CV: 899, 928)
            {
                "name": "heltich",
                "event_id": 200002,
                "npc_id": 100004000,
                "pos": (899, 928),
                "size": (58, 116),
                "dir": "left",
                "visible": True,
                "scale": 186,
            },
        ],
        "steps": [
            {"wait": 30},
            {"letterbox": True},
            {"wait": 10},
            _say(dmap, "210001"),
            {"wait": 18},
            _say(dmap, "210002"),
            {"wait": 18},
            _say(dmap, "210003"),
            {"wait": 18},
            _say(dmap, "210004"),
            {"wait": 24},
            _say(dmap, "210005"),
            {"wait": 18},
            _say(dmap, "210006"),
            {"wait": 18},
            _say(dmap, "210007"),
            {"wait": 18},
            _say(dmap, "210008"),
            {"wait": 20},
            _say(dmap, "210009"),
            {"wait": 24},
            _say(dmap, "210010"),
            {"letterbox": False},
            # Leave the inn, then hold black until the street takes over (JP 1679.52..1685.49s).
            {"wait": 104},
            {"dir": "heltich", "facing": "up", "sync": True},
            {"wait": 36},
            {"move": "heltich", "to_pos": (899, 842), "speed": 10},
            {"wait": 46},
            {"dir": "heltich", "facing": "left", "sync": True},
            {"wait": 48},
            {"emote": "heltich", "kind": "silence", "frames": 90, "offset_x": 0, "offset_y": -10},
            {"wait": 192},
            {"dir": "heltich", "facing": "up", "sync": True},
            {"wait": 66},
            {
                "parallel": [
                    {"move": "heltich", "to_pos": (899, 647), "speed": 15},
                    {"wait": 45},
                    {"bgm_fadeout": 60},
                    {"wait": 30},
                    {"fade": "out", "rgb": (0, 0, 0), "speed": 2, "layer": 3, "hold": 40},
                ]
            },
            # Follow the native 729080101 transition. move_map clears the fill.
            {"raw_cmd": {"op": "fill_rect", "remove": 0, "r": 0, "g": 0, "b": 0}},
            {"wait": 355},
            {"raw_cmd": {"op": "move_map", "map_id": 5, "x": 24, "y": 35, "dir": 0, "fade": 0, "unk": 0}},
        ],
    }

    # --- Part 2: Submap 5 (Dilmagia Town Street, 34x54, dlgs 210011..210023) ---
    part2_spec: dict[str, Any] = {
        "version": ebc.DEFAULT_VERSION,
        "map_id": 5,
        "base_map_cpk": MAP_222101_CPK,
        "start_tile": (24, 35),
        "start_dir": "down",
        "camera": {"pos": (1422, 568)},  # Keep the top of the 640x1136 viewport inside the city.
        "bgm": "la318_dungeon_barren1.acb",  # 400318 (JP corr 0.97)
        "bgm_fade": 60,
        "fade_in": {"rgb": (0, 0, 0), "speed": 2, "layer": 3, "hold": 0},
        "fade_out": False,  # manual fade-out runs in parallel with Killian's post-dialogue walk-out
        "letterbox": False,
        "tellers": tellers,
        "extra_resources": extra_res,
        "actors": [
            # Heltich emerges from upper alley (1363, 1740) -> walks south to (1363, 1886) facing right
            {
                "name": "heltich_s5",
                "event_id": 200001,
                "npc_id": 100004000,
                "pos": (1363, 1740),
                "size": (58, 116),
                "dir": "down",
                "visible": True,
                "scale": 186,
            },
            # Killian waiting on right side of street (1479, 2001) down -> turns left
            {
                "name": "killian_s5",
                "event_id": 200002,
                "npc_id": 100012200,
                "pos": (1479, 2001),
                "size": (58, 58),
                "dir": "down",
                "visible": True,
                "scale": 186,
            },
        ],
        "steps": [
            # Pan down from the top of the city to the street before the two meet.
            {"camera": {"to_pos": (1422, 2073), "speed": 30}},
            {"wait": 20},
            {"move": "heltich_s5", "to_pos": (1363, 1886), "speed": 9},
            {"wait": 10},
            {"dir": "heltich_s5", "facing": "right", "sync": True},
            {"wait": 48},
            {"dir": "killian_s5", "facing": "left", "sync": True},
            {"wait": 106},
            {"letterbox": True},
            {"wait": 10},
            _say(dmap, "210011"),
            {"wait": 18},
            _say(dmap, "210012"),
            # d13..d14: Killian turns down at mid-gap#12->13 (bisected wait=10+10)
            {"wait": 10},
            {"dir": "killian_s5", "facing": "down", "sync": True},
            {"wait": 10},
            _say(dmap, "210013"),
            {"wait": 14},
            _say(dmap, "210014"),
            # d15: Killian turns left back toward Heltich at mid-gap#14->15 (bisected wait=10+10)
            {"wait": 10},
            {"dir": "killian_s5", "facing": "left", "sync": True},
            {"wait": 10},
            _say(dmap, "210015"),
            # d16..d17: Heltich turns down at mid-gap#15->16 (bisected wait=10+10)
            {"wait": 10},
            {"dir": "heltich_s5", "facing": "down", "sync": True},
            {"wait": 10},
            _say(dmap, "210016"),
            {"wait": 12},
            # Gap d16->d17 (1726.7..1727.7s): red exclamation (!) emote over Killian (verified in 803_emote_1726.jpg)
            {"emote": "killian_s5", "kind": "exclamation", "frames": 80, "offset_x": 0, "offset_y": -10},
            {"wait": 14},
            _say(dmap, "210017"),
            # d18: Heltich turns right back toward Killian at mid-gap#17->18 (bisected wait=10+10)
            {"wait": 10},
            {"dir": "heltich_s5", "facing": "right", "sync": True},
            {"wait": 10},
            _say(dmap, "210018"),
            {"wait": 20},
            # Gap d18->d19 (1741.7..1745.4s): Killian steps south 29px to (1479, 2030), then turns left mid-d19
            {"move": "killian_s5", "to_pos": (1479, 2030), "speed": 15},
            {"wait": 12},
            {
                "parallel": [
                    _say(dmap, "210019"),
                    {"wait": 80},
                    {"dir": "killian_s5", "facing": "left"},
                ]
            },
            {"wait": 18},
            _say(dmap, "210020"),
            {"wait": 18},
            _say(dmap, "210021"),
            # Gap d21->d22 (1760.73..1771.73s = 660f): Heltich holds right until 1762.25s, turns left, walks offscreen west (speed=15),
            # then Killian pauses & shows silence (...) emote
            {"wait": 91},
            {"dir": "heltich_s5", "facing": "left", "sync": True},
            {"wait": 51},
            {"move": "heltich_s5", "to_pos": (1050, 1886), "speed": 15},
            {"hide": "heltich_s5", "sync": True},
            {"wait": 160},
            {"emote": "killian_s5", "kind": "silence", "frames": 80, "offset_x": 0, "offset_y": -10},
            {"wait": 149},
            _say(dmap, "210022"),
            {"wait": 20},
            # d23: Killian turns down
            {"dir": "killian_s5", "facing": "down", "sync": True},
            {"wait": 14},
            _say(dmap, "210023"),
            {"letterbox": False},
            {"wait": 60},
            # Post-Part-2 (1785.2..1790s): Killian turns right, holds briefly, then walks offscreen east as fade-out runs
            {"dir": "killian_s5", "facing": "right", "sync": True},
            {"wait": 24},
            {
                "parallel": [
                    {"move": "killian_s5", "to_pos": (1790, 2030), "speed": 18},
                    {"wait": 100},
                    {"bgm_fadeout": 60},
                    {"fade": "out", "rgb": (0, 0, 0), "speed": 2, "layer": 3, "hold": 40},
                ]
            },
            {"hide": "killian_s5", "sync": True},
        ],
    }

    _, txt1, tel_bytes, doc1 = ebc.compile_scene_spec(part1_spec)
    _, txt2, _, doc2 = ebc.compile_scene_spec(part2_spec)

    # Strip end_scene from Part 1 (transitions to submap 5 via move_map)
    m19 = next(m for m in doc1["maps"] if m["map_id"] == 19)
    m19["events"][0]["pages"][0]["script"] = [
        c for c in m19["events"][0]["pages"][0]["script"] if c["op"] != "end_scene"
    ]
    m5 = next(m for m in doc2["maps"] if m["map_id"] == 5)

    merged_maps = []
    for m in doc1["maps"]:
        if m["map_id"] == 19:
            merged_maps.append(m19)
        elif m["map_id"] == 5:
            merged_maps.append(m5)
        else:
            merged_maps.append(m)

    all_text_lines = (
        [ln for ln in txt1.decode("utf-8").split("\r\n") if ln]
        + [ln for ln in txt2.decode("utf-8").split("\r\n") if ln]
    )
    merged_text_bytes = ("\r\n".join(all_text_lines) + "\r\n").encode("utf-8")

    return {
        "version": ebc.DEFAULT_VERSION,
        "start_map": 19,
        "start_x": 16,
        "start_y": 21,
        "start_dir": ebc.DIR_LEFT,
        "extra_resources": extra_res,
        "maps": merged_maps,
        "event_text": merged_text_bytes,
        "event_teller": tel_bytes,
        "extra_files": {ULRICA_BED_FILENAME: ulrica_bed_png},
    }


# ---------------------------------------------------------------------------
# 8. Scene 397750804 — 나아가야 할 길 (2/2) [550210100.cpk submap 1, 21x50]
# ---------------------------------------------------------------------------

def build_scene_397750804_spec(
    scene_json: dict[str, Any],
    lid_png: bytes,
) -> dict[str, Any]:
    dmap = _dialogue_map(scene_json)
    return {
        "version": ebc.DEFAULT_VERSION,
        "map_id": 1,
        "base_map_cpk": MAP_502101_CPK,
        "start_tile": (10, 36),
        "start_dir": "down",
        "camera": {"pos": (608, 2148)},  # CV: fixed (608.2, 2148.0)
        "bgm": "la201_town_village.acb",  # 400201 (JP corr 0.98)
        "bgm_fade": 60,
        "fade_in": False,  # set Lid facing left before fade-in so pg.dir stays 0 (Gate 1 compliant)
        "fade_out": False,  # manual fade-out runs in parallel with Lid's post-dialogue walk-out
        "letterbox": False,
        "tellers": _scene_tellers(scene_json),
        "extra_resources": [
            {"id": 30001, "name": LID_WALK_FILENAME},
        ],
        "extra_files": {
            LID_WALK_FILENAME: lid_png,
        },
        "actors": [
            {
                "name": "lid",
                "event_id": 200001,
                "image_id": 30001,
                "image_x": 0,
                "image_y": 0,
                "size": (58, 58),
                "pos": (576, 2037),
                "dir": "down",
                "allow_dir_row": True,
                "anime_setting": 0,
                "anime_pattern": 6,
                "anime_frame": 8,
                "visible": True,
                "scale": 186,
                "layer": 2,
            },
        ],
        "steps": [
            {"dir": "lid", "facing": "left", "sync": True},
            {"fade": "in", "rgb": (0, 0, 0), "speed": 2, "layer": 3, "hold": 40},
            {"wait": 30},
            {"letterbox": True},
            {"wait": 10},
            _say(dmap, "210001"),
            {"wait": 20},
            # Gap d1->d2 (1806.5..1808.0s): Lid walks left to streetlamp (460, 2037)
            {"move": "lid", "to_pos": (460, 2037), "speed": 15},
            {"wait": 20},
            _say(dmap, "210002"),
            # Gap d2->d3 (1814.3..1818.0s): Lid holds left briefly, turns down, then silence (...) emote
            {"wait": 10},
            {"dir": "lid", "facing": "down", "sync": True},
            {"wait": 10},
            {"emote": "lid", "kind": "silence", "frames": 80, "offset_x": 0, "offset_y": -10},
            {"wait": 20},
            _say(dmap, "210003"),
            {"wait": 20},
            _say(dmap, "210004"),
            {"wait": 20},
            # Gap d4->d5 (1831.5..1834.0s): Lid walks right to (576, 2037) then up to (576, 1952) facing up
            {"move": "lid", "to_pos": (576, 2037), "speed": 15},
            {"move": "lid", "to_pos": (576, 1952), "speed": 15},
            {"dir": "lid", "facing": "up", "sync": True},
            {"wait": 20},
            _say(dmap, "210005"),
            {"letterbox": False},
            {"wait": 115},
            # Post-dialogue (1842.0..1844.5s): Lid turns right and runs offscreen east (dx=+322 >= 300) as screen & BGM fade out
            {
                "parallel": [
                    {"move": "lid", "to_pos": (930, 1952), "speed": 16},
                    {"wait": 100},
                    {"bgm_fadeout": 60},
                    {"fade": "out", "rgb": (0, 0, 0), "speed": 2, "layer": 3, "hold": 40},
                ]
            },
            {"hide": "lid", "sync": True},
        ],
    }


# ---------------------------------------------------------------------------
# Roundtrip + Gate 1 transition verifier
# ---------------------------------------------------------------------------

def verify_cpk_roundtrip(
    cpk_path: Path,
    stem: str,
    expected_pngs: list[str],
    expected_submaps: list[tuple[int, int, int]],
    active_map_ids: list[int],
) -> dict[str, Any]:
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
    if submaps != expected_submaps:
        raise RuntimeError(f"{cpk_path.name}: submaps {submaps} != {expected_submaps}")

    res_by_id = {r["id"]: r["name"] for r in doc["extra_resources"]}
    png_dims: dict[str, tuple[int, int]] = {}
    for pfn in expected_pngs:
        im = Image.open(io.BytesIO(files[pfn]))
        png_dims[pfn] = im.size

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

    if stem in linked_775.ROUTES:
        linked_775.check_route(stem, doc)
    elif not has_end_scene:
        raise RuntimeError(f"{cpk_path.name}: no director script ends with end_scene")

    raw_text = files[f"{stem}_event_text.txt"].decode("utf-8")
    text_lines = [ln for ln in raw_text.split("\r\n") if ln]
    for line in text_lines:
        if line.count(",") != 1:
            raise RuntimeError(f"{cpk_path.name}: unsafe ASCII comma in text line: {line!r}")

    trans_flags, trans_checked = gate1._check_scene_transitions(doc)
    if trans_flags:
        raise RuntimeError(f"{cpk_path.name}: {len(trans_flags)} transition flag(s): {trans_flags}")

    return {
        "cpk": str(cpk_path),
        "size": cpk_path.stat().st_size,
        "files": sorted(files),
        "active_maps": active_map_ids,
        "events": total_events,
        "script_cmds": total_cmds,
        "text_rows": len(text_lines),
        "transition_flags": len(trans_flags),
        "transition_ops_checked": trans_checked,
    }


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--out-dir", type=Path, default=OUT_DIR, help=f"Output directory (default: {OUT_DIR})")
    args = ap.parse_args()

    scenes_by_id = load_all_775_dialogues()

    # Build/extract sprite assets
    lid_s2_raw = extract_file_from_cpk(S2_PC_SOURCE_CPK, "pc100000510.png")
    lid_walk_png = build_775_walk_sheet(lid_s2_raw, first_row=16)
    jake_s2_raw = extract_cpk_files(JP_PACK / "npc1.cpk", {"npc100000710.png"})["npc100000710.png"]
    jake_walk_png = build_775_walk_sheet(jake_s2_raw, first_row=0)
    title_png = render_eventname_775_ko_bytes("환영의 설계서")
    evan_sp_png = extract_file_from_cpk(EVAN_POSE_CPK, EVAN_POSE_FILENAME)
    video_poses = extract_video_special_poses()

    sub_502101 = ebc.load_submaps_from_map_cpk(MAP_502101_CPK)
    sub_221102 = ebc.load_submaps_from_map_cpk(MAP_221102_CPK)
    sub_221104 = ebc.load_submaps_from_map_cpk(MAP_221104_CPK)
    sub_221103 = ebc.load_submaps_from_map_cpk(MAP_221103_CPK)
    sub_222103 = ebc.load_submaps_from_map_cpk(MAP_222103_CPK)
    sub_222101 = ebc.load_submaps_from_map_cpk(MAP_222101_CPK)

    out_dir: Path = args.out_dir
    out_dir.mkdir(parents=True, exist_ok=True)
    linked_775.ensure_map(out_dir / linked_775.MAP)
    story_submaps = ebc.load_submaps_from_map_cpk(out_dir / linked_775.MAP)

    jobs: list[tuple[str, dict[str, Any], Path, list[str], list[tuple[int, int, int]], list[int]]] = [
        (
            "397750101",
            build_scene_397750101_spec(scenes_by_id["397750101"], lid_walk_png, jake_walk_png, title_png),
            TEMPLATE_6FILE,
            [LID_WALK_FILENAME, JAKE_WALK_FILENAME, EVENT_TITLE_FILENAME],
            sub_502101,
            [1],
        ),
        (
            "397750102",
            build_scene_397750102_spec(scenes_by_id["397750102"]),
            TEMPLATE_3FILE,
            [],
            sub_221102,
            [39],
        ),
        (
            "397750202",
            build_scene_397750202_spec(scenes_by_id["397750202"]),
            TEMPLATE_3FILE,
            [],
            sub_221104,
            [0],
        ),
        (
            "397750203",
            build_scene_397750203_spec(
                scenes_by_id["397750203"],
                video_poses[ULRICA_DEAD_FILENAME],
                video_poses[HELTICH_KNEEL_FILENAME],
            ),
            TEMPLATE_5FILE,
            [ULRICA_DEAD_FILENAME, HELTICH_KNEEL_FILENAME],
            sub_221103,
            [6],
        ),
        (
            "397750301",
            build_scene_397750301_spec(scenes_by_id["397750301"], video_poses[KILLIAN_AXE_FILENAME]),
            TEMPLATE_4FILE,
            [KILLIAN_AXE_FILENAME],
            sub_221102,
            [46],
        ),
        (
            "397750502",
            build_scene_397750502_spec(scenes_by_id["397750502"], evan_sp_png),
            TEMPLATE_4FILE,
            [EVAN_POSE_FILENAME],
            sub_222103,
            [7],
        ),
        (
            "397750803",
            build_scene_397750803_doc(scenes_by_id["397750803"], video_poses[ULRICA_BED_FILENAME]),
            TEMPLATE_4FILE,
            [ULRICA_BED_FILENAME],
            sub_222101,
            [19, 5],
        ),
        (
            "397750804",
            build_scene_397750804_spec(scenes_by_id["397750804"], lid_walk_png),
            TEMPLATE_4FILE,
            [LID_WALK_FILENAME],
            sub_502101,
            [1],
        ),
    ]

    total_rows = 0
    expected_total = 0
    for stem, spec, tpl, pngs, exp_submaps, active_mids in jobs:
        if stem in linked_775.REMAP:
            spec = linked_775.link(stem, spec, story_submaps)
            exp_submaps = story_submaps
            active_mids = list(linked_775.REMAP[stem].values())
        cpk_out = ebc.build_scene_cpk(stem, spec, out_dir / f"{stem}.cpk", template_cpk=tpl)
        rep = verify_cpk_roundtrip(cpk_out, stem, pngs, exp_submaps, active_mids)
        total_rows += rep["text_rows"]
        expected_total += len(scenes_by_id[stem]["dialogue"])
        print(f"PASS {stem}.cpk:", json.dumps(rep, ensure_ascii=False))

    if total_rows != expected_total:
        raise RuntimeError(f"Dialogue count mismatch: compiled {total_rows} != JSON {expected_total}")
    print(f"ALL 8 AREA-775 STDMAP CPKs VERIFIED ({total_rows}/{expected_total} dialogues, 0 transition flags).")


if __name__ == "__main__":
    main()
