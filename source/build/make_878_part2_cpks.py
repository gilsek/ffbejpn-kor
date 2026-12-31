#!/usr/bin/env python3
"""Compile Area 878 (새벽 어둠을 달려라 · 알도르의 왕 레인) Part 2 CPKs (Stages 5-8: 398780501..398780802).

Reads (read-only):
  - translations/story-reconstruct/878_dialogues.json
  - build/out/story_reconstruct/878/29878100.cpk (27 submaps sm00..sm26)
  - build/out/story_reconstruct/878/videos/jp_full_yrKZLKCSN0Q.mp4 (608x1080 native portrait primary source)
  - Genuine JP assets in D:/Downloads/ffbejpdata/ffbejpdata/ (npc1.cpk, map_common.cpk, clean CPK templates)

Outputs (under build/out/story_reconstruct/878/):
  - 398780501.cpk (sm14, 25 dialogues)
  - 398780502.cpk (sm15 -> sm26 -> sm16, 11 dialogues)
  - 398780601.cpk (sm18 -> sm19 -> sm20, 14 dialogues — yrKZLKCSN0Q exclusive)
  - 398780602.cpk (sm21 -> sm22, 32 dialogues)
  - 398780701.cpk (sm24 -> sm16 -> sm22 -> sm23 -> sm17, 29 dialogues)
  - 398780702.cpk (sm17, 11 dialogues)
  - 398780801.cpk (sm15 flashback -> sm17, 26 dialogues)
  - 398780802.cpk (sm16 -> sm17 -> sm00, 58 dialogues)

Usage:
  PYTHONIOENCODING=utf-8 python -I -X utf8 build/make_878_part2_cpks.py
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
from PIL import Image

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
from story_walk import enable_walk_cycles  # noqa: E402
import qa_story_gate1 as gate1  # noqa: E402
import video_scene_tracker as vst  # noqa: E402
from export_missing_unit_motions import extract_cpk_files  # noqa: E402

DIALOGUES_JSON = ROOT / "translations" / "story-reconstruct" / "878_dialogues.json"
OUT_DIR = ROOT / "build" / "out" / "story_reconstruct" / "878"
MAP_298781_CPK = OUT_DIR / "29878100.cpk"
YRK_VIDEO = OUT_DIR / "videos" / "jp_full_yrKZLKCSN0Q.mp4"

# Clean CriWare templates (Sorted=1, CpkMode=2, Align=8, all PNG slots >= 16 chars)
TEMPLATE_0PNG = JP_PACK / "737060701.cpk"
TEMPLATE_1PNG = JP_PACK / "111010101.cpk"
TEMPLATE_2PNG = JP_PACK / "122010204.cpk"
TEMPLATE_3PNG = JP_PACK / "111020220.cpk"
TEMPLATE_4PNG = JP_PACK / "132010902.cpk"

# Unique CCTextureCache-safe PNG filenames (<= 16 chars, prefix c878p2_)
RAIN_KING_PNG = "c878p2_raink.png"  # 348x232 6x4 walk sheet from npc100000130.png (64x64 cells)
NICHOL_PNG = "c878p2_nichl.png"     # 348x232 6x4 walk sheet from npc100000410.png (64x64 cells)
SAKURA_PNG = "c878p2_sakra.png"     # 348x232 6x4 walk sheet from npc100000610.png (64x64 cells)
RAIN_GUARD_PNG = "c878p2_raing.png" # 58x58 Rain unmasked in Aldore soldier armor (602 d32)
THRONE_SEAT_PNG = "c878p2_thron.png"  # 116x116 clean empty red throne seat overlay on sm00 (802 S41)
DZ_BATTLE_PNG = "c878p2_dzbtl.png"  # 116x116 Diezell greatsword battle stance (801)
MS_BATTLE_PNG = "c878p2_msbtl.png"  # 116x116 Maisie staff battle stance (801)
DZ_RESCUE_PNG = "c878p2_dz702.png"
MS_RESCUE_PNG = "c878p2_ms702.png"
RAIN_RESCUE_PNG = "c878p2_rk702.png"
RN_BATTLE_PNG = "c878p2_rnbtl.png"  # 116x116 Aldore King Rain sword battle stance (801)
FALLEN_LINE_PNG = "c878p2_down.png"  # Five defeated guards in sm17 (702)
PBALD_OCC_PNG = "c878p2_pbald.png"  # 232x232 bald prisoner clipped behind sm20 sandbag (601)

# Native YRK video geometry (608x1080 with 36px iOS red status bar cropped -> 608x1044)
YRK_TOP_CROP = 36
SCALE_V = 608.0 / 640.0  # 0.95
ACTOR_SCALE = 1.86

# Fixed world anchor for 116x116 empty red throne seat overlay on sm00
THRONE_WORLD_X0, THRONE_WORLD_Y0 = 648, 420

# Native 232x232 (58x58 4x4) NPC IDs in npc1.cpk
NPC_DIEZELL = 100022000
NPC_DIEZELL_RUN = 100022050
NPC_MAISIE = 100022100
NPC_MAISIE_RUN = 100022150
NPC_RAIN_CLOAK = 100000140
NPC_HOOD = 100013200
NPC_ALDORE_SOLDIER = 200100400
NPC_PRISON_GUARD = 200100410  # green-visor Aldore prison guard (간수 in 502)
NPC_ROYAL_GUARD = 200100420
NPC_GUARD = 200100500
NPC_GUARD_FALLEN = 200100510
NPC_PRISONER_A = 200104800  # straight black hair
NPC_PRISONER_B = 200104810  # gaunt / dark messy hair
NPC_PRISONER_C = 200104820  # troubled brows / tan hair
NPC_PRISONER_D = 200104830  # curly dark hair
NPC_PRISONER_E = 200104840  # bald muscular

_NAME_TAG_RE = re.compile(r"<name=(\d+)>", re.IGNORECASE)
_JP_CHAR_RE = re.compile(r"[\u3040-\u30ff\u31f0-\u31ff\u4e00-\u9fff]")


# ---------------------------------------------------------------------------
# Sprite / Overlay Asset Builders (deterministic from npc1.cpk + YRK video)
# ---------------------------------------------------------------------------

def _png_bytes(rgba: np.ndarray) -> bytes:
    buf = io.BytesIO()
    Image.fromarray(rgba, mode="RGBA").save(buf, format="PNG")
    return buf.getvalue()


def build_walk_sheet_from_64x64(
    src_png_bytes: bytes,
    cols: tuple[int, ...] = (0, 1, 2, 3, 4, 5),
    row_offset: int = 0,
) -> bytes:
    """Repack a 64x64-cell (448x576, 7x9) FFBE character sheet into a six-phase, four-direction walk sheet."""
    src = np.array(Image.open(io.BytesIO(src_png_bytes)).convert("RGBA"))
    out = np.zeros((232, len(cols) * 58, 4), dtype=np.uint8)
    for r in range(4):
        sy0 = (row_offset + r) * 64
        for ci, c in enumerate(cols):
            sx0 = c * 64
            cell = src[sy0 : sy0 + 64, sx0 : sx0 + 64]
            ys, xs = np.where(cell[:, :, 3] > 20)
            if len(ys) == 0:
                continue
            y0, y1 = int(ys.min()), int(ys.max()) + 1
            x0, x1 = int(xs.min()), int(xs.max()) + 1
            crop = cell[y0:y1, x0:x1]
            ch, cw = crop.shape[:2]
            scale = min(1.0, 56.0 / max(1, cw), 56.0 / max(1, ch))
            if scale < 1.0:
                nw = max(2, int(round(cw * scale)))
                nh = max(2, int(round(ch * scale)))
                crop = cv2.resize(crop, (nw, nh), interpolation=cv2.INTER_AREA)
                ch, cw = crop.shape[:2]
            dx = (58 - cw) // 2
            dy = max(0, 57 - ch)
            out[r * 58 + dy : r * 58 + dy + ch, ci * 58 + dx : ci * 58 + dx + cw] = crop
    return _png_bytes(out)


def _extract_world_patch(
    cap: cv2.VideoCapture,
    frames: list[int],
    sm_id: int,
    world_x0: float,
    world_y0: float,
    out_px: int,
    interior_world: tuple[float, float, float, float] | None = None,
    diff_thr: int = 32,
    min_cc_area: int = 35,
    solid_rect: tuple[float, float, float, float] | None = None,
) -> bytes:
    """Extract an out_px x out_px RGBA sprite aligned to (world_x0, world_y0) at scale=1.86 from YRK video."""
    sm_bgr, _ = vst.render_submap_reference(MAP_298781_CPK, JP_PACK / "map_common.cpk", target_map_id=sm_id)
    rw = int(round(sm_bgr.shape[1] * SCALE_V))
    rh = int(round(sm_bgr.shape[0] * SCALE_V))
    ren_v = cv2.resize(sm_bgr, (rw, rh), interpolation=cv2.INTER_AREA)

    crops = []
    for f in frames:
        cap.set(cv2.CAP_PROP_POS_FRAMES, int(f))
        ok, raw = cap.read()
        if ok:
            crops.append(raw[YRK_TOP_CROP:, :])
    med = np.median(np.stack(crops, axis=0), axis=0).astype(np.uint8)

    # Match exact viewport origin (rx0, ry0) on ren_v
    bx0, by0, bx1, by1 = 16, 16, 512, 620
    res = cv2.matchTemplate(ren_v, med[by0:by1, bx0:bx1], cv2.TM_CCOEFF_NORMED)
    _, _, _, loc = cv2.minMaxLoc(res)
    rx0, ry0 = loc[0] - bx0, loc[1] - by0

    # Sample out_px x out_px grid in world space
    xs_w = world_x0 + (np.arange(out_px, dtype=np.float32) + 0.5) * ACTOR_SCALE
    ys_w = world_y0 + (np.arange(out_px, dtype=np.float32) + 0.5) * ACTOR_SCALE
    vx = xs_w * SCALE_V - rx0
    vy = ys_w * SCALE_V - ry0
    mx, my = np.meshgrid(vx, vy)
    fc = cv2.remap(med, mx, my, interpolation=cv2.INTER_LINEAR, borderMode=cv2.BORDER_CONSTANT)

    # Background sample at same world coords
    bvx = xs_w * SCALE_V
    bvy = ys_w * SCALE_V
    bmx, bmy = np.meshgrid(bvx, bvy)
    bc = cv2.remap(ren_v, bmx, bmy, interpolation=cv2.INTER_LINEAR, borderMode=cv2.BORDER_CONSTANT)

    wx_grid, wy_grid = np.meshgrid(xs_w, ys_w)
    if solid_rect is not None:
        sx0, sy0, sx1, sy1 = solid_rect
        in_r = (wx_grid >= sx0) & (wx_grid <= sx1) & (wy_grid >= sy0) & (wy_grid <= sy1)
        # Soft feather 2px edge for seamless throne blend
        mask = np.where(in_r, 255, 0).astype(np.uint8)
        mask = cv2.GaussianBlur(mask, (5, 5), 1.0)
        rgb = cv2.cvtColor(fc, cv2.COLOR_BGR2RGB)
        return _png_bytes(np.dstack([rgb, mask]))

    diff = np.max(np.abs(fc.astype(np.int16) - bc.astype(np.int16)), axis=2)
    mask = (diff > diff_thr).astype(np.uint8) * 255
    if interior_world is not None:
        ix0, iy0, ix1, iy1 = interior_world
        in_b = (wx_grid >= ix0) & (wx_grid <= ix1) & (wy_grid >= iy0) & (wy_grid <= iy1)
        mask = np.where(in_b, mask, 0).astype(np.uint8)

    k3 = cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (3, 3))
    mask = cv2.morphologyEx(mask, cv2.MORPH_CLOSE, k3)
    mask = cv2.morphologyEx(mask, cv2.MORPH_OPEN, k3)
    n, lbl, st, _ = cv2.connectedComponentsWithStats((mask > 0).astype(np.uint8))
    clean = np.zeros_like(mask)
    for ci in range(1, n):
        if st[ci, cv2.CC_STAT_AREA] >= min_cc_area:
            clean[lbl == ci] = 255
    contours, _ = cv2.findContours(clean, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
    cv2.drawContours(clean, contours, -1, 255, thickness=cv2.FILLED)
    rgb = cv2.cvtColor(fc, cv2.COLOR_BGR2RGB)
    return _png_bytes(np.dstack([rgb, clean]))


def build_occluded_walk_sheet(src_png_bytes: bytes, clip_bottom_px: int = 20) -> bytes:
    """Zero alpha on the bottom clip_bottom_px of every 58x58 cell in a 232x232 sheet (for sandbag occlusion)."""
    arr = np.array(Image.open(io.BytesIO(src_png_bytes)).convert("RGBA"))
    for r in range(4):
        y1 = (r + 1) * 58
        arr[y1 - clip_bottom_px : y1, :, 3] = 0
    return _png_bytes(arr)


# YRK, 30 fps. Keep the short sword sweep at full rate, then sample each
# change of stance, casting, impact and settling dust in the fixed shot.
HIT_FRAMES = (
    60227, 60228, 60229, 60230, 60231, 60232, 60233, 60235,
    60254, 60257, 60260, 60264, 60268, 60275, 60285,
    60290, 60295, 60300, 60306, 60311, 60316, 60320, 60323,
    60326, 60330, 60334, 60338, 60342, 60346, 60354,
)
HIT_SIZE = (326, 388)
HIT_POS = (451, 233)


def _battle_sheet(cap: cv2.VideoCapture, fallen: np.ndarray) -> bytes:
    """Keep the existing pose strip and isolate the attack against the clean sm17 floor."""
    world, _ = vst.render_submap_reference(MAP_298781_CPK, JP_PACK / "map_common.cpk", target_map_id=17)
    w, h = HIT_SIZE
    rows = (len(HIT_FRAMES) + 5) // 6
    sheet = np.zeros((32 + rows*h, 6*w + 64, 4), np.uint8)
    sheet[:32, :fallen.shape[1]] = fallen
    # Translucent white for the single exposure at YRK 60226.
    sheet[:114, 6*w:] = (255, 255, 255, 100)
    wx, wy = np.meshgrid(*(origin + (np.arange(length, dtype=np.float32) + .5) * ACTOR_SCALE
                            for origin, length in zip(HIT_POS, HIT_SIZE)))
    floor = cv2.remap(world, wx, wy, cv2.INTER_LINEAR)
    # Matched viewport origin for this fixed shot, below the recorder bar.
    vx, vy = wx * SCALE_V - 414, wy * SCALE_V - 221 + YRK_TOP_CROP
    cap.set(cv2.CAP_PROP_POS_FRAMES, HIT_FRAMES[0])
    kernel = np.ones((3, 3), np.uint8)
    previous = HIT_FRAMES[0] - 1
    for i, frame in enumerate(HIT_FRAMES):
        for _ in range(frame - previous):
            if not cap.grab():
                raise ValueError(f"Missing 702 source frame {frame}")
        previous = frame
        ok, raw = cap.retrieve()
        if not ok or raw.shape[:2] != (1080, 608):
            raise ValueError(f"Invalid 702 source frame {frame}")
        patch = cv2.remap(raw, vx, vy, cv2.INTER_LINEAR)
        diff = cv2.absdiff(patch, floor).max(axis=2)
        mask = cv2.morphologyEx((diff > 36).astype(np.uint8), cv2.MORPH_OPEN, kernel)
        mask = cv2.morphologyEx(mask, cv2.MORPH_CLOSE, kernel, iterations=2)
        contours, _ = cv2.findContours(mask, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
        alpha = np.zeros_like(mask)
        cv2.drawContours(alpha, [c for c in contours if cv2.contourArea(c) >= 12], -1, 255, -1)
        # Armour, sword tips and airborne dust can have the same colour as the
        # courtyard. Keep the interiors in these source-space actor envelopes.
        # The top of the map retains faint traces of the fallen formation.
        # Cover that same area before and after the strike.
        for x0, y0, x1, y1 in [(68, 55, 536, 358), (180, 534, 352, 675), (303, 470, 474, 609)]:
            distance = np.minimum(np.minimum(vx-x0, x1-vx), np.minimum(vy-y0, y1-vy))
            alpha = np.maximum(alpha, np.clip(distance*12, 0, 255).astype(np.uint8))
        row, col = divmod(i, 6)
        cell = sheet[32+row*h:32+(row+1)*h, col*w:(col+1)*w]
        cell[:, :, :3] = cv2.cvtColor(patch, cv2.COLOR_BGR2RGB)
        cell[:, :, 3] = cv2.GaussianBlur(alpha, (3, 3), 0)
        cell[cell[:, :, 3] == 0] = 0
    return _png_bytes(sheet)


def _rescue_poses(cap: cv2.VideoCapture) -> tuple[bytes, bytes]:
    """Isolate the idle poses in the same fixed YRK viewport as the hit."""
    cap.set(cv2.CAP_PROP_POS_FRAMES, 60218)
    ok, frame = cap.read()
    if not ok or frame.shape[:2] != (1080, 608):
        raise ValueError("Missing 702 battle stances")

    def pose(x, y, outlines, size=(116, 116)):
        # Pixel outlines in frame 60218 keep the blade and staff separate.
        mask = np.zeros(frame.shape[:2], np.uint8)
        cv2.fillPoly(mask, [np.array(outline, np.int32) for outline in outlines], 255)
        mask = cv2.GaussianBlur(mask, (5, 5), 1)
        ax, ay = [(np.arange(n, dtype=np.float32) + .5) * ACTOR_SCALE for n in size]
        vx, vy = np.meshgrid((x + ax) * SCALE_V - 414,
                             (y + ay) * SCALE_V - 221 + YRK_TOP_CROP)
        pixels = cv2.cvtColor(cv2.remap(frame, vx, vy, cv2.INTER_LINEAR), cv2.COLOR_BGR2RGBA)
        pixels[:, :, 3] = cv2.remap(mask, vx, vy, cv2.INTER_LINEAR)
        pixels[pixels[:, :, 3] == 0] = 0
        return pixels

    diezell = pose(634, 665, [[
        (209, 479), (227, 478), (276, 491), (278, 477), (290, 467), (304, 469),
        (310, 478), (308, 491), (333, 485), (333, 490), (309, 500), (301, 513),
        (317, 545), (319, 555), (308, 558), (280, 560), (265, 554), (279, 513),
        (231, 495), (216, 489),
    ]])
    maisie = pose(750, 690, [[
        (363, 514), (374, 499), (392, 499), (397, 525), (390, 536), (398, 564),
        (430, 581), (428, 585), (398, 571), (411, 585), (407, 593), (359, 594),
        (354, 586), (374, 578), (364, 551), (343, 560), (341, 549), (331, 547),
        (331, 534), (338, 527), (349, 530), (360, 531), (370, 546), (376, 535),
    ]])
    # Four spears and the captain stand still until the strike. The walking
    # sprites have no weapons and would jump to a different line on impact.
    soldier = [
        (-13, 264), (-8, 255), (6, 254), (13, 263), (11, 279), (27, 280),
        (48, 269), (39, 282), (18, 295), (20, 313), (15, 322), (17, 332),
        (26, 335), (26, 344), (0, 348), (-26, 344), (-26, 335), (-15, 331),
        (-11, 313), (-17, 307), (-28, 312), (-28, 305), (-19, 300),
        (-14, 281), (-9, 280),
    ]
    line = [[(x + dx, y) for dx, y in soldier] for x in (134, 217, 382, 465)]
    line.append([
        (282, 286), (285, 274), (294, 270), (308, 270), (317, 280), (316, 293),
        (321, 302), (331, 302), (331, 313), (317, 314), (320, 332), (331, 336),
        (329, 345), (300, 348), (269, 344), (269, 334), (280, 331), (282, 313),
        (269, 313), (269, 302), (278, 302), (284, 294),
    ])
    sheet = np.zeros((116, 116 + 264, 4), np.uint8)
    sheet[:, :116] = diezell
    sheet[:75, 116:] = pose(515, 445, line, (264, 75))
    return _png_bytes(sheet), _png_bytes(maisie)


def _rescue_run(cap: cv2.VideoCapture, walk: bytes) -> bytes:
    """Only the westbound exit uses Rain's running cycle, local to 702."""
    sheet = np.array(Image.open(io.BytesIO(walk)).convert("RGBA"))
    # YRK screen coordinates follow the camera from frame 60118 onwards.
    positions = {60108: (156, 224), 60111: (133, 224), 60115: (103, 224),
                 60119: (73, 235), 60123: (43, 266), 60127: (13, 296)}
    cap.set(cv2.CAP_PROP_POS_FRAMES, min(positions))
    previous = min(positions) - 1
    for col, (frame, (x, y)) in enumerate(positions.items()):
        for _ in range(frame - previous):
            if not cap.grab():
                raise ValueError(f"Missing 702 running frame {frame}")
        previous = frame
        ok, raw = cap.retrieve()
        if not ok or raw.shape[:2] != (1080, 608):
            raise ValueError(f"Invalid 702 running frame {frame}")
        cell = raw[y:y+103, x:x+103]
        _, green, red = cv2.split(cell.astype(np.int16))
        mask = ((green < 119) | (red - green > 40)).astype(np.uint8)
        # Preserve the face under the crown. Exclude the ground and the edges
        # of the two prisoners who start walking as the cape swings past.
        mask[:16 if frame == 60111 else 11] = 0
        mask[:, 94:] = 0
        mask[100:] = 0
        mask[22:41, 20:43] = 1
        mask[91:, :13] = 0
        mask[93:, 73:] = 0
        mask = cv2.morphologyEx(mask, cv2.MORPH_CLOSE, np.ones((3, 3), np.uint8), iterations=2)
        contours, _ = cv2.findContours(mask, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
        alpha = np.zeros_like(mask)
        cv2.drawContours(alpha, [max(contours, key=cv2.contourArea)], -1, 255, -1)
        rgba = cv2.cvtColor(cell, cv2.COLOR_BGR2RGBA)
        rgba[:, :, 3] = cv2.GaussianBlur(alpha, (3, 3), .65)
        rgba[rgba[:, :, 3] == 0] = 0
        sheet[116:174, col*58:(col+1)*58] = cv2.resize(rgba, (58, 58), interpolation=cv2.INTER_AREA)
    return _png_bytes(sheet)


# YRK's first fixed view of sm17. The MS texture is unique to 702. Its first
# cell still holds Maisie, the spare cells hold just the poses and short FX.
# Each entry is (frames, world origin, cell size, optional clean reference).
HEAL_FRAMES = tuple(range(59937, 59964, 2))
DUST_FRAMES = tuple(range(59890, 59923, 4))
COURTYARD = {
    "prone": ((59870,), (572, 1230), (114, 65), None),
    "kneel": ((59916,), (565, 1151), (121, 110), None),
    "heal": (HEAL_FRAMES, (470, 1026), (218, 186), 59931),
    "rise": ((60012, 60017, 60022), (565, 1151), (121, 110), None),
    "east_hit": (tuple(range(59860, 59864)), (725, 1505), (143, 140), 59859),
    "west_hit": (tuple(range(59875, 59879)), (436, 1439), (125, 132), 59874),
    "east_down": ((59932,), (722, 1615), (38, 50), None),
    "west_down": ((59932,), (516, 1698), (38, 50), None),
    "dust": (DUST_FRAMES, (468, 1652), (205, 96), 59928),
}


def _courtyard_cells():
    slot = 0
    for kind, (frames, pos, size, base) in COURTYARD.items():
        for index, frame in enumerate(frames):
            slot += 1
            row, col = divmod(slot, 8)
            yield f"{kind}{index}", slot, frame, pos, size, base, col * 218, row * 186


def _courtyard_sheet(cap: cv2.VideoCapture, maisie: bytes) -> bytes:
    """Keep the native NPCs moving under the sparks, without baking in a second patrol."""
    world, _ = vst.render_submap_reference(MAP_298781_CPK, JP_PACK / "map_common.cpk", target_map_id=17)
    cells = list(_courtyard_cells())
    sheet = np.zeros((cells[-1][-1] + 186, 8 * 218, 4), np.uint8)
    sheet[:116, :116] = np.asarray(Image.open(io.BytesIO(maisie)).convert("RGBA"))
    needed = {f for _, _, frame, _, _, base, _, _ in cells for f in (frame, base) if f is not None}
    raw = {}
    cap.set(cv2.CAP_PROP_POS_FRAMES, min(needed))
    for frame in range(min(needed), max(needed) + 1):
        if not cap.grab():
            raise ValueError(f"Missing 702 courtyard frame {frame}")
        if frame in needed:
            ok, image = cap.retrieve()
            if not ok or image.shape[:2] != (1080, 608):
                raise ValueError(f"Invalid 702 courtyard frame {frame}")
            raw[frame] = image

    for name, _, frame, pos, size, base, x, y in cells:
        w, h = size
        wx, wy = np.meshgrid(*(start + (np.arange(n, dtype=np.float32) + .5) * ACTOR_SCALE
                               for start, n in zip(pos, size)))
        vx, vy = wx * SCALE_V - 414, wy * SCALE_V - 884 + YRK_TOP_CROP
        patch = cv2.remap(raw[frame], vx, vy, cv2.INTER_LINEAR)
        if name.endswith("_down0"):
            # The ground under the western guard changes from cliff to sand.
            # Clip both guards to the same kneeling outline, including the shadow.
            outline = np.array([(6, 17), (7, 11), (11, 7), (21, 6), (25, 11), (26, 18),
                                (30, 24), (28, 32), (32, 40), (26, 43), (10, 43),
                                (3, 41), (7, 32), (5, 25)], np.int32)
            alpha = cv2.fillPoly(np.zeros((h, w), np.uint8), [outline], 255)
        elif base is None:
            # Isolate the prone, kneeling and rising sprites against the map.
            floor = cv2.remap(world, wx, wy, cv2.INTER_LINEAR)
            mask = (cv2.absdiff(patch, floor).max(axis=2) > 36).astype(np.uint8)
            mask[vx < 141] = 0  # edge of the west crate shadow
            mask = cv2.morphologyEx(mask, cv2.MORPH_CLOSE, np.ones((3, 3), np.uint8))
            contours, _ = cv2.findContours(mask, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
            alpha = np.zeros_like(mask)
            cv2.drawContours(alpha, [c for c in contours if cv2.contourArea(c) >= 150], -1, 255, -1)
        else:
            before = cv2.remap(raw[base], vx, vy, cv2.INTER_LINEAR)
            if name.startswith(("heal", "dust")):
                # The actors are motionless in both the FX and reference frames.
                delta = cv2.absdiff(patch, before).max(axis=2).astype(np.float32)
                alpha = np.clip((delta - 10) * 9, 0, 255).astype(np.uint8)
                if name.startswith("dust"):
                    if frame < 59902:
                        alpha[vx < 200] = 0
                    if frame > 59914:
                        alpha[vx > 200] = 0
            else:
                # Only the two bright contact bursts, never the soldiers beneath.
                light = patch.min(axis=2).astype(np.float32)
                old = before.min(axis=2).astype(np.float32)
                strength = (light - old) / np.maximum(255 - old, 1)
                alpha = np.where(light > 165, np.clip((strength - .09) * 285, 0, 255), 0).astype(np.uint8)
                patch[:] = (236, 250, 255)
        cell = sheet[y:y+h, x:x+w]
        cell[:, :, :3] = cv2.cvtColor(patch, cv2.COLOR_BGR2RGB)
        cell[:, :, 3] = cv2.GaussianBlur(alpha, (3, 3), .55)
        cell[cell[:, :, 3] == 0] = 0
    return _png_bytes(sheet)


def build_part2_assets() -> dict[str, bytes]:
    """Build all unique c878p2_*.png sprites deterministically from npc1.cpk and YRK video."""
    npc_raw = extract_cpk_files(
        JP_PACK / "npc1.cpk",
        {"npc100000130.png", "npc100000410.png", "npc100000610.png", "npc200104840.png"},
    )
    assets: dict[str, bytes] = {
        RAIN_KING_PNG: build_walk_sheet_from_64x64(npc_raw["npc100000130.png"]),
        NICHOL_PNG: build_walk_sheet_from_64x64(npc_raw["npc100000410.png"]),
        SAKURA_PNG: build_walk_sheet_from_64x64(npc_raw["npc100000610.png"]),
        PBALD_OCC_PNG: build_occluded_walk_sheet(npc_raw["npc200104840.png"], clip_bottom_px=20),
    }

    cap = cv2.VideoCapture(str(YRK_VIDEO))
    if not cap.isOpened():
        raise FileNotFoundError(f"Primary YRK video not found: {YRK_VIDEO}")

    # 1. Rain unmasked in Aldore soldier armor (398780602 S31, f=53936..53955, sm22, pos=(1162, 649))
    assets[RAIN_GUARD_PNG] = _extract_world_patch(
        cap, [53936, 53945, 53955], sm_id=22,
        world_x0=1162.0, world_y0=649.0, out_px=58,
        interior_world=(1170, 650, 1265, 760), diff_thr=28, min_cc_area=30,
    )

    # 2. Clean empty red throne seat overlay on sm00 (398780802 S41, f=69240..69500)
    #    Covers S01's sitting ghost cleanly in y=[432..574], above standing King Rain's crown (y~580)
    assets[THRONE_SEAT_PNG] = _extract_world_patch(
        cap, [69240, 69320, 69420, 69500], sm_id=0,
        world_x0=float(THRONE_WORLD_X0), world_y0=float(THRONE_WORLD_Y0), out_px=116,
        solid_rect=(684.0, 434.0, 830.0, 576.0),
    )

    # 3. Battle stances from 398780801 end (f=65675..65685, sm17)
    #    Tight diff_thr=42 to eliminate bright sandy ground halo under feet
    assets[DZ_BATTLE_PNG] = _extract_world_patch(
        cap, [65675, 65680, 65685], sm_id=17,
        world_x0=624.0, world_y0=650.0, out_px=116,
        interior_world=(635, 670, 815, 810), diff_thr=42, min_cc_area=40,
    )
    assets[MS_BATTLE_PNG] = _extract_world_patch(
        cap, [65675, 65680, 65685], sm_id=17,
        world_x0=730.0, world_y0=700.0, out_px=116,
        interior_world=(775, 725, 895, 860), diff_thr=42, min_cc_area=40,
    )
    assets[RN_BATTLE_PNG] = _extract_world_patch(
        cap, [65675, 65680, 65685], sm_id=17,
        world_x0=592.0, world_y0=745.0, out_px=116,
        interior_world=(620, 775, 765, 905), diff_thr=42, min_cc_area=40,
    )

    # The 801 stance includes parts of Rain's head and Maisie's staff.
    # Use the two separate silhouettes from the rescue before the strike.
    assets[DZ_RESCUE_PNG], maisie = _rescue_poses(cap)
    assets[MS_RESCUE_PNG] = _courtyard_sheet(cap, maisie)
    assets[RAIN_RESCUE_PNG] = _rescue_run(cap, assets[RAIN_KING_PNG])
    # The entire line remains on the ground as the camera moves south.
    fallen = _extract_world_patch(
        cap, [60360, 60375, 60390], sm_id=17,
        world_x0=522.0, world_y0=290.0, out_px=250,
        interior_world=(530, 300, 985, 450), diff_thr=32,
    )
    # Keep separate poses even where neighbouring bounding boxes overlap.
    rgba = np.array(Image.open(io.BytesIO(fallen)))
    count, labels, boxes, _ = cv2.connectedComponentsWithStats(rgba[:, :, 3])
    if count != 6:
        raise ValueError(f"702: expected five fallen guards, found {count - 1}")
    strip = np.zeros((32, 5 * 58, 4), dtype=np.uint8)
    for i, label in enumerate(sorted(range(1, count), key=lambda j: boxes[j, 0])):
        x, y, w, h, _ = boxes[label]
        pose = rgba[y:y+h, x:x+w].copy()
        pose[labels[y:y+h, x:x+w] != label] = 0
        strip[:h, i*58:i*58+w] = pose
    assets[FALLEN_LINE_PNG] = _battle_sheet(cap, strip)
    cap.release()
    return assets


# ---------------------------------------------------------------------------
# Dialogue & Event Spec Helpers
# ---------------------------------------------------------------------------

def load_878_dialogues() -> dict[str, dict[str, Any]]:
    raw = json.loads(DIALOGUES_JSON.read_text(encoding="utf-8"))
    return {str(s["scene_id"]): s for s in raw["scenes"]}


def _dmap(scene_json: dict[str, Any]) -> dict[str, dict[str, Any]]:
    return {str(r["row_id"]): r for r in scene_json["dialogue"]}


def _tellers_for_scene(scene_json: dict[str, Any]) -> dict[int, str]:
    """Build exact per-scene event_teller map for every <name=ID> actually used in ko_event_text."""
    used: dict[int, str] = {}
    for row in scene_json["dialogue"]:
        ket = str(row["ko_event_text"])
        for m in _NAME_TAG_RE.finditer(ket):
            tid = int(m.group(1))
            used[tid] = ebc.sanitize_ko_text(str(row["teller_ko"]))
    return used


def _say(dmap: dict[str, dict[str, Any]], row_id: str) -> dict[str, Any]:
    """Emit exact verified ko_event_text verbatim from 878_dialogues.json."""
    row = dmap[row_id]
    ket = str(row["ko_event_text"])
    if "," in ket:
        raise ValueError(f"Unsafe ASCII comma in ko_event_text row {row_id}: {ket!r}")
    return {"say": ket, "text_id": int(row_id)}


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
    allow_dir_row: bool = False,
) -> dict[str, Any]:
    d: dict[str, Any] = {
        "name": name,
        "event_id": eid,
        "image_id": image_id,
        "image_x": 0,
        "image_y": 0,
        "size": size,
        "pos": pos,
        "dir": "down",  # Gate 1: EVENT_TYPE_OBJECT page.dir MUST be 0
        "visible": visible,
        "scale": 186,
        "layer": layer,
        "revers": revers,
    }
    if allow_dir_row:
        d["allow_dir_row"] = True
    return d


def _shift_spec_cam_y(spec: dict[str, Any], dy: int) -> dict[str, Any]:
    """Shift all camera Y targets in a scene/part spec by +dy (aligns YRK 36px top-bar offset to GJC/native 1136h)."""
    if "camera" in spec and "pos" in spec["camera"]:
        cx, cy = spec["camera"]["pos"]
        spec["camera"] = {"pos": (cx, cy + dy)}

    def _walk(steps: list[dict[str, Any]]) -> None:
        for st in steps:
            if "camera" in st and "to_pos" in st["camera"]:
                cx, cy = st["camera"]["to_pos"]
                st["camera"]["to_pos"] = (cx, cy + dy)
            if "parallel" in st:
                _walk(st["parallel"])

    _walk(spec.get("steps", []))
    return spec


def compile_multi_part_scene(
    part_specs: list[dict[str, Any]],
    extra_resources: list[dict[str, Any]],
    extra_files: dict[str, bytes],
    cam_y_shift: int = 0,
) -> dict[str, Any]:
    """Compile N sequential submap parts into a single multi-chunk scene document."""
    if cam_y_shift:
        for ps in part_specs:
            _shift_spec_cam_y(ps, cam_y_shift)
    compiled = [ebc.compile_scene_spec(ps) for ps in part_specs]
    doc0 = compiled[0][3]
    tel_bytes = compiled[0][2]
    all_lines: list[str] = []
    active_by_mid: dict[int, dict[str, Any]] = {}

    for idx, (ps, (_, txt_b, _, d)) in enumerate(zip(part_specs, compiled)):
        mid = int(ps["map_id"])
        m_obj = next(m for m in d["maps"] if m["map_id"] == mid)
        if idx < len(part_specs) - 1:
            # Strip trailing end_scene on non-final parts (they end with move_map)
            m_obj["events"][0]["pages"][0]["script"] = [
                c for c in m_obj["events"][0]["pages"][0]["script"] if c["op"] != "end_scene"
            ]
        active_by_mid[mid] = m_obj
        all_lines.extend(ln for ln in txt_b.decode("utf-8").split("\r\n") if ln)

    merged_maps = [active_by_mid.get(m["map_id"], m) for m in doc0["maps"]]
    first = part_specs[0]
    sx, sy = first["start_tile"]
    enable_walk_cycles(merged_maps, extra_resources, {RAIN_KING_PNG, NICHOL_PNG, SAKURA_PNG})
    return {
        "version": ebc.DEFAULT_VERSION,
        "start_map": int(first["map_id"]),
        "start_x": int(sx),
        "start_y": int(sy),
        "start_dir": ebc.DIR_NAME_TO_ID[str(first.get("start_dir", "down"))],
        "extra_resources": extra_resources,
        "maps": merged_maps,
        "event_text": ("\r\n".join(all_lines) + "\r\n").encode("utf-8"),
        "event_teller": tel_bytes,
        "extra_files": extra_files,
    }


# ---------------------------------------------------------------------------
# Scene 398780501 — 후드 쓴 남자 (sm14, 2 parts S22+S23, 25 dialogues)
# ---------------------------------------------------------------------------

def build_scene_398780501_spec(scene_json: dict[str, Any]) -> dict[str, Any]:
    dmap = _dmap(scene_json)
    tellers = _tellers_for_scene(scene_json)

    spec = {
        "version": ebc.DEFAULT_VERSION,
        "map_id": 14,
        "base_map_cpk": MAP_298781_CPK,
        "start_tile": (9, 16),
        "start_dir": "down",
        "camera": {"pos": (547, 948)},
        "bgm": "la307_dungeon_castle1.acb",  # 400307
        "bgm_fade": 60,
        "fade_in": True,
        "fade_out": False,
        "letterbox": False,
        "tellers": tellers,
        "actors": [
            _npc("diezell", 200001, NPC_DIEZELL, (234, 875), "up", visible=True),
            _npc("maisie", 200002, NPC_MAISIE, (200, 1881), "right", visible=False),
            _npc("hood", 200003, NPC_HOOD, (641, 1923), "down", visible=True),
            _npc("rain_cloak", 200004, NPC_RAIN_CLOAK, (641, 1923), "left", visible=False),
            # Part 2 Aldore soldiers (3 soldiers entering from upper-left fence gate, strictly offscreen at spawn)
            _npc("s1", 200005, NPC_ALDORE_SOLDIER, (240, 2172), "right", visible=False),
            _npc("s2", 200006, NPC_ALDORE_SOLDIER, (200, 2160), "right", visible=False),
            _npc("s3", 200007, NPC_ALDORE_SOLDIER, (260, 2110), "down", visible=False),
        ],
        "steps": [
            # --- S22: Upper walkway search (JP pre-dlg ~3.7s) ---
            {"wait": 30},
            {"move": "diezell", "to_pos": (234, 755), "speed": 22},
            {"move": "diezell", "to_pos": (454, 755), "speed": 22},
            {"dir": "diezell", "facing": "up", "sync": True},
            {"letterbox": True},
            {"wait": 12},
            _say(dmap, "210001"),
            {"move": "diezell", "to_pos": (492, 738), "speed": 22},
            {"dir": "diezell", "facing": "up", "sync": True},
            # d2: camera pans up to y=800 in 1.47s (speed=18) during d2, pauses briefly, then pans back down in gap#2->3
            {
                "parallel": [
                    _say(dmap, "210002"),
                    {"camera": {"to_pos": (547, 800), "speed": 18}},
                ]
            },
            {"wait": 24},
            {"camera": {"to_pos": (547, 948), "speed": 16}},
            # Emote ! (30fps yrk=1353.4s, 38f)
            {"emote": "diezell", "kind": "exclamation", "frames": 55, "offset_x": 0, "offset_y": -10},
            _say(dmap, "210003"),
            # Pan down to lower rebel hideout (1167px in 3.27s -> speed=60)
            {"letterbox": False},
            {"wait": 15},
            {
                "parallel": [
                    {"camera": {"to_pos": (615, 2115), "speed": 60}},
                    {"move": "diezell", "to_pos": (492, 820), "speed": 24},
                ]
            },
            {"teleport": "diezell", "to_pos": (260, 1909)},
            {"dir": "diezell", "facing": "right", "sync": True},
            {"letterbox": True},
            {
                "parallel": [
                    {"move": "diezell", "to_pos": (493, 1906), "speed": 42},
                    _say(dmap, "210004"),
                ]
            },
            {"move": "diezell", "to_pos": (565, 1924), "speed": 28},
            {"dir": "diezell", "facing": "right", "sync": True},
            _say(dmap, "210005"),
            # Diezell pulls off hood (d6: "으악!" -> swap hood to blonde cloaked Rain)
            {"move": "diezell", "to_pos": (585, 1924), "speed": 30},
            _say(dmap, "210006"),
            {"swap_pose": ("hood", "rain_cloak")},
            {"dir": "rain_cloak", "facing": "left", "sync": True},
            {"move": "diezell", "to_pos": (570, 1928), "speed": 24, "face_dir": False},
            {"bgm": "la209_la2_a001_town_D.acb", "fade": 30},  # 400209
            _say(dmap, "210007"),
            # Emote sweat on Diezell (30fps yrk=1370.7s, 36f)
            {"emote": "diezell", "kind": "sweat", "frames": 55, "offset_x": 0, "offset_y": -10},
            _say(dmap, "210008"),
            # Maisie walks in from left (d9); Diezell starts d9 facing right then turns left mid-d9!
            {"show": "maisie", "sync": True},
            {
                "parallel": [
                    {"move": "maisie", "to_pos": (465, 1877), "speed": 48},
                    _say(dmap, "210009"),
                    {"wait": 45},
                    {"dir": "diezell", "facing": "left"},
                ]
            },
            {"dir": "maisie", "facing": "right", "sync": True},
            _say(dmap, "210010"),
            _say(dmap, "210011"),
            # Emote ... on Maisie (30fps yrk=1383.0s, 58f)
            {"move": "maisie", "to_pos": (552, 1877), "speed": 42},
            {"dir": "maisie", "facing": "right", "sync": True},
            {"emote": "maisie", "kind": "silence", "frames": 70, "offset_x": 0, "offset_y": -10},
            {"dir": "diezell", "facing": "up", "sync": True},
            _say(dmap, "210012"),
            {"dir": "maisie", "facing": "down", "sync": True},
            _say(dmap, "210013"),
            # Diezell starts d14 facing UP (0.3s), then turns RIGHT mid-d14!
            {"dir": "maisie", "facing": "right", "sync": True},
            {
                "parallel": [
                    _say(dmap, "210014"),
                    {"wait": 18},
                    {"dir": "diezell", "facing": "right"},
                ]
            },
            _say(dmap, "210015"),
            {"dir": "rain_cloak", "facing": "left", "sync": True},
            _say(dmap, "210016"),
            # Emote !/sweat on Diezell (30fps yrk=1398.5s, 37f)
            {"dir": "diezell", "facing": "right", "sync": True},
            {"emote": "diezell", "kind": "panic_sweat", "frames": 55, "offset_x": 0, "offset_y": -10},
            _say(dmap, "210017"),
            # Diezell & Maisie run off left swiftly as camera pans right to (703, 2115)
            {
                "parallel": [
                    {"move": "diezell", "to_pos": (220, 1928), "speed": 58},
                    {"move": "maisie", "to_pos": (220, 1877), "speed": 58},
                    {"camera": {"to_pos": (703, 2115), "speed": 18}},
                ]
            },
            {"hide": "diezell"},
            {"hide": "maisie", "sync": True},
            # Emote ... on Rain (30fps yrk=1403.6s, 58f)
            {"emote": "rain_cloak", "kind": "silence", "frames": 70, "offset_x": 0, "offset_y": -10},
            _say(dmap, "210018"),
            {"wait": 12},
            {"letterbox": False},
            {"fade": "out", "rgb": (0, 0, 0), "speed": 2, "layer": 3, "hold": 24},
            # --- S23: Lower basement room (same sm14) ---
            {"hide": "rain_cloak"},
            {"teleport": "diezell", "to_pos": (520, 2352)},
            {"teleport": "maisie", "to_pos": (520, 2440)},
            {"dir": "diezell", "facing": "down"},
            {"dir": "maisie", "facing": "up"},
            {"show": "diezell"},
            {"show": "maisie"},
            {"camera": {"to_pos": (615, 2588), "speed": 0}},
            {"fade": "in", "rgb": (0, 0, 0), "speed": 2, "layer": 3, "hold": 24},
            {"letterbox": True},
            _say(dmap, "210019"),
            {
                "parallel": [
                    {"camera": {"to_pos": (615, 2635), "speed": 14}},
                    _say(dmap, "210020"),
                ]
            },
            # Emote ... on Maisie (30fps yrk=1418.4s, 59f)
            {"emote": "maisie", "kind": "silence", "frames": 70, "offset_x": 0, "offset_y": -10},
            _say(dmap, "210021"),
            # 3 Aldore soldiers spot them from above left fence (BGM -> 400304)
            {"bgm": "la304_dungeon_tower1.acb", "fade": 20},
            {"show": "s1"},
            {"show": "s2"},
            {"show": "s3", "sync": True},
            {
                "parallel": [
                    {"move": "s1", "to_pos": (350, 2195), "speed": 38},
                    {"move": "s2", "to_pos": (290, 2170), "speed": 38},
                    {"move": "s3", "to_pos": (290, 2245), "speed": 38},
                ]
            },
            {"dir": "s1", "facing": "down"},
            {"dir": "s2", "facing": "down"},
            {"dir": "s3", "facing": "down", "sync": True},
            {"dir": "maisie", "facing": "left", "sync": True},
            _say(dmap, "210022"),
            {"dir": "diezell", "facing": "up", "sync": True},
            _say(dmap, "210023"),
            {"dir": "diezell", "facing": "down", "sync": True},
            _say(dmap, "210024"),
            _say(dmap, "210025"),
            # Diezell & Maisie flee LEFT along dock while 3 soldiers advance down-right (JP post-dlg ~4.15s)
            {"letterbox": False},
            {
                "parallel": [
                    {"move": "diezell", "to_pos": (180, 2352), "speed": 36},
                    {"move": "maisie", "to_pos": (180, 2440), "speed": 36},
                    {"move": "s1", "to_pos": (430, 2295), "speed": 26},
                    {"move": "s2", "to_pos": (360, 2285), "speed": 26},
                    {"move": "s3", "to_pos": (395, 2345), "speed": 26},
                ]
            },
            {"wait": 30},
            {"bgm_fadeout": 60},
            {"fade": "out", "rgb": (0, 0, 0), "speed": 2, "layer": 3, "hold": 40},
        ],
    }
    return _shift_spec_cam_y(spec, 38)


# ---------------------------------------------------------------------------
# Scene 398780502 — 다시 거짓말 (sm15 -> sm26 -> sm16, 11 dialogues)
# ---------------------------------------------------------------------------

def build_scene_398780502_doc(scene_json: dict[str, Any]) -> dict[str, Any]:
    dmap = _dmap(scene_json)
    tellers = _tellers_for_scene(scene_json)

    # Part 1: sm15 (S24: Diezell surrounded in alley; Rain watches from above)
    p1: dict[str, Any] = {
        "version": ebc.DEFAULT_VERSION,
        "map_id": 15,
        "base_map_cpk": MAP_298781_CPK,
        "start_tile": (9, 13),
        "start_dir": "down",
        "camera": {"pos": (554, 763)},
        "bgm": "la206_town_bord1.acb",  # 400206
        "bgm_fade": 60,
        "fade_in": True,
        "fade_out": False,
        "letterbox": False,
        "tellers": tellers,
        "actors": [
            _npc("rain_cloak", 200001, NPC_RAIN_CLOAK, (640, 655), "left", visible=True),
            _npc("diezell", 200002, NPC_DIEZELL, (492, 740), "down", visible=True),
            _npc("s1", 200003, NPC_ALDORE_SOLDIER, (405, 950), "down", visible=False),
            _npc("s2", 200004, NPC_ALDORE_SOLDIER, (492, 920), "down", visible=False),
            _npc("s3", 200005, NPC_ALDORE_SOLDIER, (579, 950), "down", visible=False),
            _npc("s4", 200006, NPC_ALDORE_SOLDIER, (405, 2060), "up", visible=False),
            _npc("s5", 200007, NPC_ALDORE_SOLDIER, (494, 2090), "up", visible=False),
            _npc("s6", 200008, NPC_ALDORE_SOLDIER, (580, 2060), "up", visible=False),
        ],
        "steps": [
            # Hold top ~1.5s then pan DOWN 585px in 2.0s (speed=49)
            {"wait": 60},
            {
                "parallel": [
                    {"move": "diezell", "to_pos": (493, 1337), "speed": 50},
                    {"camera": {"to_pos": (554, 1348), "speed": 49}},
                ]
            },
            {"dir": "diezell", "facing": "up", "sync": True},
            {"wait": 18},
            {"letterbox": True},
            _say(dmap, "210001"),
            # Camera pans down 174px to y=1522 in 1.8s (speed=16); Diezell stays facing up during d2..d4
            {"camera": {"to_pos": (554, 1522), "speed": 16}},
            _say(dmap, "210002"),
            _say(dmap, "210003"),
            _say(dmap, "210004"),
            _say(dmap, "210005"),
            # Soldiers close in during gap#5->6 (NOT during d5!), then camera pans UP 86px (0.87s) -> 526px (2.47s)
            {"letterbox": False},
            {"show": "s1"}, {"show": "s2"}, {"show": "s3"},
            {"show": "s4"}, {"show": "s5"}, {"show": "s6", "sync": True},
            {
                "parallel": [
                    {"move": "s1", "to_pos": (405, 1144), "speed": 40},
                    {"move": "s2", "to_pos": (492, 1116), "speed": 40},
                    {"move": "s3", "to_pos": (579, 1144), "speed": 40},
                    {"move": "s4", "to_pos": (405, 1497), "speed": 46},
                    {"move": "s5", "to_pos": (494, 1519), "speed": 46},
                    {"move": "s6", "to_pos": (580, 1491), "speed": 46},
                    {"camera": {"to_pos": (554, 1436), "speed": 16}},
                ]
            },
            {"wait": 24},
            {"camera": {"to_pos": (554, 910), "speed": 36}},
            {"letterbox": True},
            _say(dmap, "210006"),
            {"wait": 30},
            {"letterbox": False},
            {"fade": "out", "rgb": (0, 0, 0), "speed": 2, "layer": 3, "hold": 18},
            {"raw_cmd": {"op": "move_map", "map_id": 26, "x": 9, "y": 24, "dir": 1, "fade": 0, "unk": 0}},
        ],
    }

    # Part 2: sm26 (S25: Maisie runs north up back alley south)
    p2: dict[str, Any] = {
        "version": ebc.DEFAULT_VERSION,
        "map_id": 26,
        "base_map_cpk": MAP_298781_CPK,
        "start_tile": (9, 24),
        "start_dir": "up",
        "camera": {"pos": (554, 1433)},
        "fade_in": True,
        "fade_out": False,
        "letterbox": False,
        "tellers": tellers,
        "actors": [
            _npc("maisie", 200001, NPC_MAISIE, (492, 1499), "up", visible=True),
        ],
        "steps": [
            # Brief hold at bottom of sm26 then pan up 683px in 2.8s (speed=41) to (554, 750)
            {"wait": 25},
            {
                "parallel": [
                    {"move": "maisie", "to_pos": (492, 570), "speed": 44},
                    {"camera": {"to_pos": (554, 750), "speed": 41}},
                ]
            },
            # Emote ... on Maisie (30fps yrk=1486.8s, 58f) -> turns down speaking d7
            {"dir": "maisie", "facing": "down", "sync": True},
            {"emote": "maisie", "kind": "silence", "frames": 70, "offset_x": 0, "offset_y": -10},
            {"letterbox": True},
            _say(dmap, "210007"),
            {"letterbox": False},
            {"dir": "maisie", "facing": "up", "sync": True},
            {"move": "maisie", "to_pos": (492, 402), "speed": 40},
            {"move": "maisie", "to_pos": (380, 402), "speed": 40},
            {"move": "maisie", "to_pos": (380, 140), "speed": 40},
            {"bgm_fadeout": 60},
            {"fade": "out", "rgb": (0, 0, 0), "speed": 2, "layer": 3, "hold": 12},
            {"raw_cmd": {"op": "move_map", "map_id": 16, "x": 9, "y": 20, "dir": 0, "fade": 0, "unk": 0}},
        ],
    }

    # Part 3: sm16 (S26: Diezell escorted into prison camp north gate)
    p3: dict[str, Any] = {
        "version": ebc.DEFAULT_VERSION,
        "map_id": 16,
        "base_map_cpk": MAP_298781_CPK,
        "start_tile": (9, 20),
        "start_dir": "down",
        "camera": {"pos": (550, 1162)},
        "bgm": "la317_dungeon_ruins1.acb",  # 400317
        "bgm_fade": 60,
        "fade_in": True,
        "fade_out": False,
        "letterbox": False,
        "tellers": tellers,
        "actors": [
            _npc("guard", 200001, NPC_PRISON_GUARD, (492, 980), "down", visible=True),
            _npc("diezell", 200002, NPC_DIEZELL, (493, 1115), "up", visible=True),
            _npc("esc1", 200003, NPC_ALDORE_SOLDIER, (434, 1115), "up", visible=True),
            _npc("esc2", 200004, NPC_ALDORE_SOLDIER, (550, 1115), "up", visible=True),
            _npc("esc3", 200005, NPC_ALDORE_SOLDIER, (464, 1238), "up", visible=True),
            _npc("esc4", 200006, NPC_ALDORE_SOLDIER, (522, 1238), "up", visible=True),
            # 2 patrolling background Aldore soldiers
            _npc("bg_g1", 200007, NPC_ALDORE_SOLDIER, (291, 774), "right", visible=True),
            _npc("bg_g2", 200008, NPC_ALDORE_SOLDIER, (697, 807), "left", visible=True),
        ],
        "steps": [
            {"wait": 24},
            {"letterbox": True},
            _say(dmap, "210008"),
            _say(dmap, "210009"),
            _say(dmap, "210010"),
            {"camera": {"to_pos": (550, 1250), "speed": 18}},
            _say(dmap, "210011"),
            {"letterbox": False},
            # Post-dlg (~2.5s): Diezell & escort soldiers march north into prison camp
            {
                "parallel": [
                    {"move": "diezell", "to_pos": (493, 980), "speed": 16},
                    {"move": "esc1", "to_pos": (434, 980), "speed": 16},
                    {"move": "esc2", "to_pos": (550, 980), "speed": 16},
                    {"move": "esc3", "to_pos": (464, 1100), "speed": 16},
                    {"move": "esc4", "to_pos": (522, 1100), "speed": 16},
                ]
            },
            {"wait": 24},
            {"bgm_fadeout": 60},
            {"fade": "out", "rgb": (0, 0, 0), "speed": 2, "layer": 3, "hold": 40},
        ],
    }

    return compile_multi_part_scene([p1, p2, p3], [], {}, cam_y_shift=38)


# ---------------------------------------------------------------------------
# Scene 398780601 — 포로들의 소문 (sm18 -> sm19 -> sm20, 14 dialogues, YRK-only)
# ---------------------------------------------------------------------------

def build_scene_398780601_doc(
    scene_json: dict[str, Any],
    pbald_occ_png: bytes,
) -> dict[str, Any]:
    dmap = _dmap(scene_json)
    tellers = _tellers_for_scene(scene_json)
    extra_res = [{"id": 30001, "name": PBALD_OCC_PNG}]

    # Part 1: sm18 (S27: gatehouse depot rumors, d1..d3)
    p1: dict[str, Any] = {
        "version": ebc.DEFAULT_VERSION,
        "map_id": 18,
        "base_map_cpk": MAP_298781_CPK,
        "start_tile": (9, 13),
        "start_dir": "down",
        "camera": {"pos": (551, 762)},
        "bgm": "la307_dungeon_castle1.acb",  # 400307
        "bgm_fade": 60,
        "fade_in": True,
        "fade_out": False,
        "letterbox": False,
        "tellers": tellers,
        "extra_resources": extra_res,
        "actors": [
            _npc("p_rumor", 200001, NPC_PRISONER_A, (400, 670), "down", visible=True),
            _npc("p_cons", 200002, NPC_PRISONER_B, (401, 880), "up", visible=True),
            _npc("p_work", 200003, NPC_PRISONER_D, (668, 636), "left", visible=True),
            _npc("p_bot", 200004, NPC_PRISONER_E, (260, 1140), "down", visible=True),
        ],
        "steps": [
            {"wait": 24},
            {"letterbox": True},
            _say(dmap, "210001"),
            _say(dmap, "210002"),
            _say(dmap, "210003"),
            {"wait": 40},
            {"letterbox": False},
            {"fade": "out", "rgb": (0, 0, 0), "speed": 2, "layer": 3, "hold": 16},
            {"raw_cmd": {"op": "move_map", "map_id": 19, "x": 9, "y": 13, "dir": 0, "fade": 0, "unk": 0}},
        ],
    }

    # Part 2: sm19 (S28: west path Gudon talk, d4..d7)
    p2: dict[str, Any] = {
        "version": ebc.DEFAULT_VERSION,
        "map_id": 19,
        "base_map_cpk": MAP_298781_CPK,
        "start_tile": (9, 13),
        "start_dir": "down",
        "camera": {"pos": (551, 762)},
        "fade_in": True,
        "fade_out": False,
        "letterbox": False,
        "tellers": tellers,
        "extra_resources": extra_res,
        "actors": [
            _npc("p_grumble", 200001, NPC_PRISONER_C, (379, 611), "right", visible=True),
            _npc("p_pess", 200002, NPC_PRISONER_A, (491, 502), "down", visible=True),
            _npc("p_bg", 200003, NPC_PRISONER_D, (491, 484), "left", visible=True),
        ],
        "steps": [
            {"wait": 55},
            {"letterbox": True},
            _say(dmap, "210004"),
            _say(dmap, "210005"),
            {"move": "p_pess", "to_pos": (475, 596), "speed": 18},
            {"dir": "p_pess", "facing": "left", "sync": True},
            _say(dmap, "210006"),
            # Emote sweat (30fps yrk=1596.2s, 38f) + exact midpoint fade so sm19->sm20 lands at 50% of gap#7->8
            {
                "parallel": [
                    _say(dmap, "210007"),
                    {"wait": 24},
                    {"emote": "p_pess", "kind": "sweat", "frames": 45, "offset_x": 0, "offset_y": -10},
                ]
            },
            {"wait": 65},
            {"letterbox": False},
            {"fade": "out", "rgb": (0, 0, 0), "speed": 2, "layer": 3, "hold": 16},
            {"raw_cmd": {"op": "move_map", "map_id": 20, "x": 9, "y": 13, "dir": 0, "fade": 0, "unk": 0}},
        ],
    }

    # Part 3: sm20 (S29: east wall, Diezell approaches 4 prisoners, d8..d14)
    p3: dict[str, Any] = {
        "version": ebc.DEFAULT_VERSION,
        "map_id": 20,
        "base_map_cpk": MAP_298781_CPK,
        "start_tile": (9, 13),
        "start_dir": "down",
        "camera": {"pos": (551, 762)},
        "fade_in": False,
        "fade_out": False,
        "letterbox": False,
        "tellers": tellers,
        "extra_resources": extra_res,
        "actors": [
            _npc("p1", 200001, NPC_PRISONER_A, (313, 575), "right", visible=True),
            _npc("p_brow", 200002, NPC_PRISONER_C, (413, 629), "left", visible=True),
            _obj("p_bald", 200003, 30001, (497, 655), size=(58, 58), visible=True, allow_dir_row=True),
            _npc("p_gaunt", 200004, NPC_PRISONER_B, (637, 568), "left", visible=True),
            _npc("diezell", 200005, NPC_DIEZELL, (210, 440), "right", visible=False),
        ],
        "steps": [
            # p_bald starts facing DOWN on d8, turns LEFT at end of d8 so gap#8->9 & d9 are LEFT!
            {"dir": "p_bald", "facing": "down", "sync": True},
            {"fade": "in", "rgb": (0, 0, 0), "speed": 2, "layer": 3, "hold": 16},
            {"wait": 55},
            {"letterbox": True},
            _say(dmap, "210008"),
            {"dir": "p_bald", "facing": "left", "sync": True},
            {"wait": 24},
            _say(dmap, "210009"),
            # d10 ("???") -> ALL 4 prisoners ! emotes (30fps yrk=1617.3s); p_brow stays left 1.5s then turns up as Diezell enters
            {"show": "diezell"},
            {
                "parallel": [
                    _say(dmap, "210010"),
                    {"emote": "p1", "kind": "exclamation", "frames": 55, "offset_x": 0, "offset_y": -10},
                    {"emote": "p_brow", "kind": "exclamation", "frames": 55, "offset_x": 0, "offset_y": -10},
                    {"emote": "p_bald", "kind": "exclamation", "frames": 55, "offset_x": 0, "offset_y": -10},
                    {"emote": "p_gaunt", "kind": "exclamation", "frames": 55, "offset_x": 0, "offset_y": -10},
                    {"wait": 85},
                    {"dir": "p_brow", "facing": "up"},
                    {"dir": "p_bald", "facing": "up"},
                    {"move": "diezell", "to_pos": (497, 440), "speed": 36},
                ]
            },
            {"dir": "diezell", "facing": "down", "sync": True},
            _say(dmap, "210011"),
            _say(dmap, "210012"),
            {"emote": "diezell", "kind": "sweat", "frames": 55, "offset_x": 0, "offset_y": -10},
            _say(dmap, "210013"),
            # ALL 4 prisoners ? emotes simultaneously (30fps yrk=1633.6s, 38f)
            {
                "parallel": [
                    {"emote": "p1", "kind": "question", "frames": 55, "offset_x": 0, "offset_y": -10},
                    {"emote": "p_brow", "kind": "question", "frames": 55, "offset_x": 0, "offset_y": -10},
                    {"emote": "p_bald", "kind": "question", "frames": 55, "offset_x": 0, "offset_y": -10},
                    {"emote": "p_gaunt", "kind": "question", "frames": 55, "offset_x": 0, "offset_y": -10},
                ]
            },
            _say(dmap, "210014"),
            {"wait": 24},
            {"letterbox": False},
            {"bgm_fadeout": 60},
            {"fade": "out", "rgb": (0, 0, 0), "speed": 2, "layer": 3, "hold": 40},
        ],
    }

    return compile_multi_part_scene([p1, p2, p3], extra_res, {PBALD_OCC_PNG: pbald_occ_png}, cam_y_shift=38)


# ---------------------------------------------------------------------------
# Scene 398780602 — 밝혀진 계획 (sm21 -> sm22, 1 custom PNG, 32 dialogues)
# ---------------------------------------------------------------------------

def build_scene_398780602_doc(
    scene_json: dict[str, Any],
    rain_guard_png: bytes,
) -> dict[str, Any]:
    dmap = _dmap(scene_json)
    tellers = _tellers_for_scene(scene_json)
    extra_res = [{"id": 30001, "name": RAIN_GUARD_PNG}]

    # Part 1: sm21 (S30: Diezell pitches coup to 7 prisoners; new guard disperses them; d1..d19)
    p1: dict[str, Any] = {
        "version": ebc.DEFAULT_VERSION,
        "map_id": 21,
        "base_map_cpk": MAP_298781_CPK,
        "start_tile": (9, 13),
        "start_dir": "down",
        "camera": {"pos": (551, 762)},
        "bgm": "la209_la2_a001_town_D.acb",  # 400209
        "bgm_fade": 60,
        "fade_in": True,
        "fade_out": False,
        "letterbox": False,
        "tellers": tellers,
        "extra_resources": extra_res,
        "actors": [
            _npc("diezell", 200001, NPC_DIEZELL, (524, 491), "down", visible=True),
            _npc("p1", 200002, NPC_PRISONER_D, (407, 664), "up", visible=True),
            _npc("p2", 200003, NPC_PRISONER_C, (465, 607), "up", visible=True),
            _npc("p3", 200004, NPC_PRISONER_A, (426, 781), "up", visible=True),
            _npc("p4", 200005, NPC_PRISONER_E, (524, 722), "up", visible=True),
            _npc("p5", 200006, NPC_PRISONER_B, (582, 645), "up", visible=True),
            _npc("p6", 200007, NPC_PRISONER_D, (640, 694), "up", visible=True),
            _npc("p7", 200008, NPC_PRISONER_E, (755, 636), "left", visible=True),
            _npc("new_gd", 200009, NPC_ALDORE_SOLDIER, (160, 670), "right", visible=False),
            _npc("p8", 200010, NPC_PRISONER_D, (694, 549), "left", visible=True),
        ],
        "steps": [
            {"wait": 18},
            {"letterbox": True},
            # d1: "쿠데타다." -> ALL 7 prisoners ! emotes (30fps yrk=1666.9s)
            {
                "parallel": [
                    _say(dmap, "210001"),
                    {"wait": 15},
                    {"emote": "p1", "kind": "exclamation", "frames": 50, "offset_x": 0, "offset_y": -10},
                    {"emote": "p2", "kind": "exclamation", "frames": 50, "offset_x": 0, "offset_y": -10},
                    {"emote": "p3", "kind": "exclamation", "frames": 50, "offset_x": 0, "offset_y": -10},
                    {"emote": "p4", "kind": "exclamation", "frames": 50, "offset_x": 0, "offset_y": -10},
                    {"emote": "p5", "kind": "exclamation", "frames": 50, "offset_x": 0, "offset_y": -10},
                    {"emote": "p6", "kind": "exclamation", "frames": 50, "offset_x": 0, "offset_y": -10},
                    {"emote": "p7", "kind": "exclamation", "frames": 50, "offset_x": 0, "offset_y": -10},
                ]
            },
            _say(dmap, "210002"),
            _say(dmap, "210003"),
            _say(dmap, "210004"),
            _say(dmap, "210005"),
            # All 7 prisoners ... emotes (30fps yrk=1681.3s, 59f)
            {
                "parallel": [
                    {"emote": "p1", "kind": "silence", "frames": 75, "offset_x": 0, "offset_y": -10},
                    {"emote": "p2", "kind": "silence", "frames": 75, "offset_x": 0, "offset_y": -10},
                    {"emote": "p3", "kind": "silence", "frames": 75, "offset_x": 0, "offset_y": -10},
                    {"emote": "p4", "kind": "silence", "frames": 75, "offset_x": 0, "offset_y": -10},
                    {"emote": "p5", "kind": "silence", "frames": 75, "offset_x": 0, "offset_y": -10},
                    {"emote": "p6", "kind": "silence", "frames": 75, "offset_x": 0, "offset_y": -10},
                    {"emote": "p7", "kind": "silence", "frames": 75, "offset_x": 0, "offset_y": -10},
                ]
            },
            _say(dmap, "210006"),
            _say(dmap, "210007"),
            _say(dmap, "210008"),
            # All 7 prisoners ... emotes (30fps yrk=1691.9s, 58f)
            {
                "parallel": [
                    {"emote": "p1", "kind": "silence", "frames": 75, "offset_x": 0, "offset_y": -10},
                    {"emote": "p2", "kind": "silence", "frames": 75, "offset_x": 0, "offset_y": -10},
                    {"emote": "p3", "kind": "silence", "frames": 75, "offset_x": 0, "offset_y": -10},
                    {"emote": "p4", "kind": "silence", "frames": 75, "offset_x": 0, "offset_y": -10},
                    {"emote": "p5", "kind": "silence", "frames": 75, "offset_x": 0, "offset_y": -10},
                    {"emote": "p6", "kind": "silence", "frames": 75, "offset_x": 0, "offset_y": -10},
                    {"emote": "p7", "kind": "silence", "frames": 75, "offset_x": 0, "offset_y": -10},
                ]
            },
            _say(dmap, "210009"),
            _say(dmap, "210010"),
            _say(dmap, "210011"),
            _say(dmap, "210012"),
            # New guard enters from left (d13) -> ALL prisoners + Diezell ! emotes & turn left mid-d13 (30fps yrk=1706.2s)
            {"show": "new_gd"},
            {
                "parallel": [
                    {"move": "new_gd", "to_pos": (231, 670), "speed": 18},
                    _say(dmap, "210013"),
                    {"wait": 18},
                    {"dir": "diezell", "facing": "left"},
                    {"dir": "p1", "facing": "left"},
                    {"dir": "p2", "facing": "left"},
                    {"dir": "p3", "facing": "left"},
                    {"dir": "p4", "facing": "left"},
                    {"dir": "p5", "facing": "left"},
                    {"dir": "p6", "facing": "left"},
                    {"dir": "p7", "facing": "left"},
                    {"dir": "p8", "facing": "left"},
                    {"emote": "diezell", "kind": "exclamation", "frames": 50, "offset_x": 0, "offset_y": -10},
                    {"emote": "p1", "kind": "exclamation", "frames": 50, "offset_x": 0, "offset_y": -10},
                    {"emote": "p2", "kind": "exclamation", "frames": 50, "offset_x": 0, "offset_y": -10},
                    {"emote": "p3", "kind": "exclamation", "frames": 50, "offset_x": 0, "offset_y": -10},
                    {"emote": "p4", "kind": "exclamation", "frames": 50, "offset_x": 0, "offset_y": -10},
                    {"emote": "p5", "kind": "exclamation", "frames": 50, "offset_x": 0, "offset_y": -10},
                    {"emote": "p6", "kind": "exclamation", "frames": 50, "offset_x": 0, "offset_y": -10},
                    {"emote": "p7", "kind": "exclamation", "frames": 50, "offset_x": 0, "offset_y": -10},
                ]
            },
            _say(dmap, "210014"),
            # Prisoners disperse right as camera pans right (551, 762) -> (813, 762) (t=1712..1716)
            {"wait": 30},
            {
                "parallel": [
                    {"move": "p1", "to_pos": (1180, 664), "speed": 26},
                    {"move": "p2", "to_pos": (1180, 607), "speed": 26},
                    {"move": "p3", "to_pos": (1180, 781), "speed": 26},
                    {"move": "p4", "to_pos": (1180, 722), "speed": 26},
                    {"move": "p5", "to_pos": (1180, 645), "speed": 26},
                    {"move": "p6", "to_pos": (1180, 694), "speed": 26},
                    {"move": "p7", "to_pos": (1180, 636), "speed": 26},
                    {"move": "p8", "to_pos": (1180, 549), "speed": 26},
                    {"move": "diezell", "to_pos": (775, 661), "speed": 14},
                    {"camera": {"to_pos": (813, 762), "speed": 14}},
                ]
            },
            {"hide": "p1"}, {"hide": "p2"}, {"hide": "p3"}, {"hide": "p4"},
            {"hide": "p5"}, {"hide": "p6"}, {"hide": "p7"}, {"hide": "p8"}, {"hide": "new_gd", "sync": True},
            {"dir": "diezell", "facing": "down", "sync": True},
            _say(dmap, "210015"),
            _say(dmap, "210016"),
            _say(dmap, "210017"),
            {"move": "diezell", "to_pos": (900, 631), "speed": 16},
            {"dir": "diezell", "facing": "down", "sync": True},
            {"emote": "diezell", "kind": "silence", "frames": 70, "offset_x": 0, "offset_y": -10},
            _say(dmap, "210018"),
            _say(dmap, "210019"),
            # Pan left back toward (512, 762) before fade out (t=1733..1736, speed=20)
            {"letterbox": False},
            {"wait": 30},
            {"camera": {"to_pos": (512, 762), "speed": 20}},
            {"fade": "out", "rgb": (0, 0, 0), "speed": 2, "layer": 3, "hold": 40},
            {"raw_cmd": {"op": "move_map", "map_id": 22, "x": 9, "y": 14, "dir": 0, "fade": 0, "unk": 0}},
        ],
    }

    # Part 2: sm22 (S31: long pan across terrace to arrogant guard & disguised Rain; d20..d32)
    p2: dict[str, Any] = {
        "version": ebc.DEFAULT_VERSION,
        "map_id": 22,
        "base_map_cpk": MAP_298781_CPK,
        "start_tile": (9, 14),
        "start_dir": "down",
        "camera": {"pos": (486, 804)},
        "fade_in": True,
        "fade_out": False,
        "letterbox": False,
        "tellers": tellers,
        "extra_resources": extra_res,
        "actors": [
            _npc("arrogant_gd", 200001, NPC_GUARD, (1074, 671), "right", visible=True),
            _npc("new_gd", 200002, NPC_ALDORE_SOLDIER, (1161, 650), "left", visible=True),
            _obj("rain_gd", 200003, 30001, (1162, 649), size=(58, 58), visible=False, layer=2),
        ],
        "steps": [
            # Long pan right from (486, 804) -> (1192, 804) (706px in 5.8s -> speed=20)
            {"camera": {"to_pos": (1192, 804), "speed": 20}},
            {"wait": 12},
            {"letterbox": True},
            _say(dmap, "210020"),
            _say(dmap, "210021"),
            _say(dmap, "210022"),
            _say(dmap, "210023"),
            {"move": "arrogant_gd", "to_pos": (987, 680), "speed": 12},
            {"dir": "arrogant_gd", "facing": "left", "sync": True},
            _say(dmap, "210024"),
            # Emote gloom/sweat on new_gd/arrogant_gd (30fps yrk=1774.3s, 39f)
            {"emote": "new_gd", "kind": "question", "frames": 60, "offset_x": 0, "offset_y": -10},
            _say(dmap, "210025"),
            {"dir": "arrogant_gd", "facing": "right", "sync": True},
            _say(dmap, "210026"),
            {"move": "arrogant_gd", "to_pos": (930, 681), "speed": 10},
            {"dir": "arrogant_gd", "facing": "right", "sync": True},
            _say(dmap, "210027"),
            _say(dmap, "210028"),
            _say(dmap, "210029"),
            # Arrogant guard walks off left
            {"move": "arrogant_gd", "to_pos": (760, 681), "speed": 14},
            {"hide": "arrogant_gd", "sync": True},
            {"dir": "new_gd", "facing": "down", "sync": True},
            _say(dmap, "210030"),
            _say(dmap, "210031"),
            # Rain takes off soldier helmet -> swap to unmasked Rain guard sprite!
            {"swap_pose": ("new_gd", "rain_gd")},
            _say(dmap, "210032"),
            {"wait": 20},
            {"letterbox": False},
            {"bgm_fadeout": 60},
            {"fade": "out", "rgb": (0, 0, 0), "speed": 2, "layer": 3, "hold": 40},
        ],
    }

    return compile_multi_part_scene([p1, p2], extra_res, {RAIN_GUARD_PNG: rain_guard_png}, cam_y_shift=38)


# ---------------------------------------------------------------------------
# Scene 398780701 — 쿠데타 발발 (sm24->sm16->sm22->sm23->sm17, 1 PNG, 29 dlgs)
# ---------------------------------------------------------------------------

def build_scene_398780701_doc(
    scene_json: dict[str, Any],
    rain_king_png: bytes,
) -> dict[str, Any]:
    dmap = _dmap(scene_json)
    tellers = _tellers_for_scene(scene_json)
    extra_res = [{"id": 30001, "name": RAIN_KING_PNG}]

    # Part 1: sm24 (S32: Lone guard ambushed by prisoners; d1..d2)
    p1: dict[str, Any] = {
        "version": ebc.DEFAULT_VERSION,
        "map_id": 24,
        "base_map_cpk": MAP_298781_CPK,
        "start_tile": (9, 13),
        "start_dir": "down",
        "camera": {"pos": (551, 762)},
        "bgm": "la101_event_initiate.acb",  # 400101
        "bgm_fade": 60,
        "fade_in": True,
        "fade_out": False,
        "letterbox": False,
        "tellers": tellers,
        "extra_resources": extra_res,
        "actors": [
            _npc("guard", 200001, NPC_ALDORE_SOLDIER, (437, 456), "down", visible=True),
            _npc("p1", 200002, NPC_PRISONER_A, (880, 640), "left", visible=False),
            _npc("p2", 200003, NPC_PRISONER_E, (160, 644), "right", visible=False),
            _npc("p3", 200004, NPC_PRISONER_E, (185, 673), "right", visible=False),
            _npc("p4", 200005, NPC_PRISONER_C, (210, 638), "right", visible=False),
            _npc("p5", 200006, NPC_PRISONER_B, (235, 670), "right", visible=False),
        ],
        "steps": [
            {"wait": 120},
            {"show": "p1"},
            {"move": "p1", "to_pos": (608, 640), "speed": 18},
            # Emote ! on guard (30fps yrk=1837.7s, 38f)
            {"emote": "guard", "kind": "exclamation", "frames": 60, "offset_x": 0, "offset_y": -10},
            {"letterbox": True},
            _say(dmap, "210001"),
            # Guard walks down to confront p1 while prisoners rush in from left
            {"show": "p2"}, {"show": "p3"}, {"show": "p4"}, {"show": "p5", "sync": True},
            {
                "parallel": [
                    {"move": "guard", "to_pos": (493, 610), "speed": 22},
                    {"move": "p2", "to_pos": (375, 642), "speed": 28},
                    {"move": "p3", "to_pos": (433, 670), "speed": 28},
                    {"move": "p4", "to_pos": (493, 605), "speed": 28},
                    {"move": "p5", "to_pos": (579, 640), "speed": 28},
                    _say(dmap, "210002"),
                ]
            },
            # Prisoners swarm guard swiftly so sm24->sm16 switch aligns with JP fade (rel=19.7s)
            {"letterbox": False},
            {
                "parallel": [
                    {"move": "p1", "to_pos": (520, 610), "speed": 48},
                    {"move": "p2", "to_pos": (450, 610), "speed": 48},
                    {"move": "p3", "to_pos": (470, 620), "speed": 48},
                    {"move": "p4", "to_pos": (490, 595), "speed": 48},
                ]
            },
            {"fade": "out", "rgb": (0, 0, 0), "speed": 3, "layer": 3, "hold": 6},
            {"raw_cmd": {"op": "move_map", "map_id": 16, "x": 10, "y": 13, "dir": 1, "fade": 0, "unk": 0}},
        ],
    }

    # Part 2: sm16 (S33: Diezell leads prisoner charge north; d3)
    p2: dict[str, Any] = {
        "version": ebc.DEFAULT_VERSION,
        "map_id": 16,
        "base_map_cpk": MAP_298781_CPK,
        "start_tile": (10, 13),
        "start_dir": "up",
        "camera": {"pos": (581, 762)},
        "bgm": "la107_event_emergency.acb",  # 400107
        "bgm_fade": 30,
        "fade_in": True,
        "fade_out": False,
        "letterbox": False,
        "tellers": tellers,
        "extra_resources": extra_res,
        "actors": [
            _npc("diezell", 200001, NPC_DIEZELL, (520, 431), "down", visible=True),
            _npc("p1", 200002, NPC_PRISONER_A, (391, 610), "up", visible=True),
            _npc("p2", 200003, NPC_PRISONER_B, (460, 610), "up", visible=True),
            _npc("p3", 200004, NPC_PRISONER_C, (530, 610), "up", visible=True),
            _npc("p4", 200005, NPC_PRISONER_D, (600, 610), "up", visible=True),
            _npc("p5", 200006, NPC_PRISONER_E, (660, 610), "up", visible=True),
            _npc("p6", 200007, NPC_PRISONER_A, (425, 700), "up", visible=True),
            _npc("p7", 200008, NPC_PRISONER_C, (505, 700), "up", visible=True),
            _npc("p8", 200009, NPC_PRISONER_E, (585, 700), "up", visible=True),
            _npc("p9", 200010, NPC_PRISONER_B, (645, 700), "up", visible=True),
            _npc("p10", 200011, NPC_PRISONER_E, (395, 790), "up", visible=True),
            _npc("p11", 200012, NPC_PRISONER_A, (480, 790), "up", visible=True),
            _npc("p12", 200013, NPC_PRISONER_C, (565, 790), "up", visible=True),
            _npc("p13", 200014, NPC_PRISONER_E, (645, 790), "up", visible=True),
        ],
        "steps": [
            {"wait": 16},
            {"letterbox": True},
            _say(dmap, "210003"),
            {"letterbox": False},
            {
                "parallel": [
                    {"move": "diezell", "to_pos": (520, 180), "speed": 30},
                    {"move": "p1", "to_pos": (391, 220), "speed": 28},
                    {"move": "p2", "to_pos": (460, 220), "speed": 28},
                    {"move": "p3", "to_pos": (530, 220), "speed": 28},
                    {"move": "p4", "to_pos": (600, 220), "speed": 28},
                    {"move": "p5", "to_pos": (660, 220), "speed": 28},
                    {"move": "p6", "to_pos": (425, 290), "speed": 28},
                    {"move": "p7", "to_pos": (505, 290), "speed": 28},
                    {"move": "p8", "to_pos": (585, 290), "speed": 28},
                    {"move": "p9", "to_pos": (645, 290), "speed": 28},
                    {"move": "p10", "to_pos": (395, 360), "speed": 28},
                    {"move": "p11", "to_pos": (480, 360), "speed": 28},
                    {"move": "p12", "to_pos": (565, 360), "speed": 28},
                    {"move": "p13", "to_pos": (645, 360), "speed": 28},
                ]
            },
            {"wait": 95},
            {"fade": "out", "rgb": (0, 0, 0), "speed": 2, "layer": 3, "hold": 20},
            {"raw_cmd": {"op": "move_map", "map_id": 22, "x": 8, "y": 13, "dir": 0, "fade": 0, "unk": 0}},
        ],
    }

    # Part 3: sm22 (S34: Panoramic pan across revolt montage, cam_x 490 -> 1529, ~11.5s)
    p3: dict[str, Any] = {
        "version": ebc.DEFAULT_VERSION,
        "map_id": 22,
        "base_map_cpk": MAP_298781_CPK,
        "start_tile": (8, 13),
        "start_dir": "down",
        "camera": {"pos": (490, 762)},
        "fade_in": True,
        "fade_out": False,
        "letterbox": False,
        "tellers": tellers,
        "extra_resources": extra_res,
        "actors": [
            _npc("fg1", 200001, NPC_GUARD_FALLEN, (496, 680), "down", visible=True),
            _npc("p1", 200002, NPC_PRISONER_E, (562, 691), "left", visible=True),
            _npc("p2", 200003, NPC_PRISONER_C, (803, 714), "right", visible=True),
            _npc("g1", 200004, NPC_GUARD, (866, 521), "down", visible=True),
            _npc("p3", 200005, NPC_PRISONER_A, (959, 605), "left", visible=True),
            _npc("p4", 200006, NPC_PRISONER_D, (957, 419), "down", visible=True),
            _npc("fg2", 200007, NPC_GUARD_FALLEN, (1161, 654), "down", visible=True),
            _npc("p5", 200008, NPC_PRISONER_B, (1301, 450), "right", visible=True),
            _npc("g2", 200009, NPC_ALDORE_SOLDIER, (1363, 450), "left", visible=True),
            _npc("p6", 200010, NPC_PRISONER_E, (1541, 567), "right", visible=True),
            _npc("g3", 200011, NPC_GUARD, (1657, 567), "left", visible=True),
        ],
        "steps": [
            # Continuous horizontal pan right (1039px in 11.5s -> speed=15)
            {"camera": {"to_pos": (1529, 762), "speed": 15}},
            {"fade": "out", "rgb": (0, 0, 0), "speed": 2, "layer": 3, "hold": 40},
            {"raw_cmd": {"op": "move_map", "map_id": 23, "x": 9, "y": 13, "dir": 0, "fade": 0, "unk": 0}},
        ],
    }

    # Part 4: sm23 (S35: Guard reports coup to Warden; d4..d7)
    p4: dict[str, Any] = {
        "version": ebc.DEFAULT_VERSION,
        "map_id": 23,
        "base_map_cpk": MAP_298781_CPK,
        "start_tile": (9, 13),
        "start_dir": "down",
        "camera": {"pos": (551, 762)},
        "fade_in": True,
        "fade_out": False,
        "letterbox": False,
        "tellers": tellers,
        "extra_resources": extra_res,
        "actors": [
            _npc("warden", 200001, NPC_GUARD, (492, 486), "down", visible=True),
            _npc("guard", 200002, NPC_ALDORE_SOLDIER, (501, 780), "up", visible=True),
            _npc("right_guard", 200003, NPC_ALDORE_SOLDIER, (556, 780), "up", visible=True),
        ],
        "steps": [
            # Match JP sm23 pre-d4 ~3.5s so gap#3->4 proportions align
            {"wait": 85},
            {"parallel": [
                {"move": "guard", "to_pos": (501, 615), "speed": 18},
                {"move": "right_guard", "to_pos": (555, 591), "speed": 18},
            ]},
            {"letterbox": True},
            {"parallel": [
                {"emote": "guard", "kind": "exclamation", "frames": 60, "offset_x": 0, "offset_y": -10},
                {"emote": "right_guard", "kind": "exclamation", "frames": 60, "offset_x": 0, "offset_y": -10},
                _say(dmap, "210004"),
            ]},
            _say(dmap, "210005"),
            # Emote ! on Warden (30fps yrk=1890.8s, 38f)
            {"emote": "warden", "kind": "exclamation", "frames": 60, "offset_x": 0, "offset_y": -10},
            _say(dmap, "210006"),
            _say(dmap, "210007"),
            {"letterbox": False},
            {
                "parallel": [
                    {"move": "guard", "to_pos": (435, 860), "speed": 70},
                    {"move": "right_guard", "to_pos": (555, 860), "speed": 70},
                    {"move": "warden", "to_pos": (492, 860), "speed": 68},
                ]
            },
            {"fade": "out", "rgb": (0, 0, 0), "speed": 4, "layer": 3, "hold": 2},
            {"raw_cmd": {"op": "move_map", "map_id": 17, "x": 13, "y": 21, "dir": 1, "fade": 0, "unk": 0}},
        ],
    }

    # Part 5: sm17 (S36: Plaza standoff, Aldore Soldiers + Maisie + King Rain arrive; d8..d29)
    p5: dict[str, Any] = {
        "version": ebc.DEFAULT_VERSION,
        "map_id": 17,
        "base_map_cpk": MAP_298781_CPK,
        "start_tile": (13, 21),
        "start_dir": "up",
        "camera": {"pos": (757, 1112)},
        "fade_in": False,  # set rain_k dir before fade-in
        "fade_out": False,
        "letterbox": False,
        "tellers": tellers,
        "extra_resources": extra_res,
        "actors": [
            # Warden + 4 soldiers facing down
            _npc("warden", 200001, NPC_GUARD, (700, 714), "down", visible=True),
            _npc("es1", 200002, NPC_ALDORE_SOLDIER, (525, 748), "down", visible=True),
            _npc("es2", 200003, NPC_ALDORE_SOLDIER, (612, 748), "down", visible=True),
            _npc("es3", 200004, NPC_ALDORE_SOLDIER, (787, 748), "down", visible=True),
            _npc("es4", 200005, NPC_ALDORE_SOLDIER, (874, 748), "down", visible=True),
            # Diezell + 8 prisoners (front row + rear row) facing up
            _npc("diezell", 200006, NPC_DIEZELL, (700, 979), "up", visible=True),
            _npc("pr1", 200007, NPC_PRISONER_E, (525, 1009), "up", visible=True),
            _npc("pr2", 200008, NPC_PRISONER_D, (612, 1038), "up", visible=True),
            _npc("pr3", 200009, NPC_PRISONER_A, (787, 1066), "up", visible=True),
            _npc("pr4", 200010, NPC_PRISONER_C, (845, 1009), "up", visible=True),
            _npc("pr5", 200019, NPC_PRISONER_C, (555, 1165), "up", visible=True),
            _npc("pr6", 200020, NPC_PRISONER_D, (655, 1185), "up", visible=True),
            _npc("pr7", 200021, NPC_PRISONER_E, (760, 1175), "up", visible=True),
            _npc("pr8", 200022, NPC_PRISONER_A, (865, 1150), "up", visible=True),
            # 6 Aldore Soldiers along north line (JP uses npc200100400, not golden royal guards)
            _npc("rg1", 200011, NPC_ALDORE_SOLDIER, (495, 456), "down", visible=True),
            _npc("rg2", 200012, NPC_ALDORE_SOLDIER, (553, 486), "down", visible=True),
            _npc("rg3", 200013, NPC_ALDORE_SOLDIER, (640, 486), "down", visible=True),
            _npc("rg4", 200014, NPC_ALDORE_SOLDIER, (757, 486), "down", visible=True),
            _npc("rg5", 200015, NPC_ALDORE_SOLDIER, (843, 486), "down", visible=True),
            _npc("rg6", 200016, NPC_ALDORE_SOLDIER, (902, 456), "down", visible=True),
            # Maisie & Aldore King Rain (enter from north)
            _npc("maisie", 200017, NPC_MAISIE, (699, 340), "down", visible=False),
            _obj("rain_k", 200018, 30001, (704, 320), size=(58, 58), visible=False, allow_dir_row=True),
        ],
        "steps": [
            {"dir": "rain_k", "facing": "down", "sync": True},
            {"fade": "in", "rgb": (0, 0, 0), "speed": 2, "layer": 3, "hold": 12},
            {"letterbox": True},
            _say(dmap, "210008"),
            _say(dmap, "210009"),
            # ALL 10 standoff actors ! emotes simultaneously (30fps yrk=1911.9s, 38f)
            {
                "parallel": [
                    {"emote": "warden", "kind": "exclamation", "frames": 55, "offset_x": 0, "offset_y": -10},
                    {"emote": "es1", "kind": "exclamation", "frames": 55, "offset_x": 0, "offset_y": -10},
                    {"emote": "es2", "kind": "exclamation", "frames": 55, "offset_x": 0, "offset_y": -10},
                    {"emote": "es3", "kind": "exclamation", "frames": 55, "offset_x": 0, "offset_y": -10},
                    {"emote": "es4", "kind": "exclamation", "frames": 55, "offset_x": 0, "offset_y": -10},
                    {"emote": "diezell", "kind": "exclamation", "frames": 55, "offset_x": 0, "offset_y": -10},
                    {"emote": "pr1", "kind": "exclamation", "frames": 55, "offset_x": 0, "offset_y": -10},
                    {"emote": "pr2", "kind": "exclamation", "frames": 55, "offset_x": 0, "offset_y": -10},
                    {"emote": "pr3", "kind": "exclamation", "frames": 55, "offset_x": 0, "offset_y": -10},
                    {"emote": "pr4", "kind": "exclamation", "frames": 55, "offset_x": 0, "offset_y": -10},
                ]
            },
            # Warden & soldiers turn up; camera pans up to (755, 937) (t=1911..1915, 175px -> speed=16)
            {"dir": "warden", "facing": "up"},
            {"dir": "es1", "facing": "up"}, {"dir": "es2", "facing": "up"},
            {"dir": "es3", "facing": "up"}, {"dir": "es4", "facing": "up", "sync": True},
            {"camera": {"to_pos": (755, 937), "speed": 16}},
            _say(dmap, "210010"),
            _say(dmap, "210011"),
            _say(dmap, "210012"),
            # Maisie walks down between Royal Guards to (699, 522) (d13) -> Diezell ? emote (30fps yrk=1923.6s)
            {"show": "maisie", "sync": True},
            {
                "parallel": [
                    {"move": "maisie", "to_pos": (699, 522), "speed": 14},
                    _say(dmap, "210013"),
                    {"wait": 24},
                    {"emote": "diezell", "kind": "question", "frames": 60, "offset_x": 0, "offset_y": -10},
                ]
            },
            _say(dmap, "210014"),
            _say(dmap, "210015"),
            _say(dmap, "210016"),
            _say(dmap, "210017"),
            # Aldore King Rain walks down from north (BGM -> 400101)
            {"bgm": "la101_event_initiate.acb", "fade": 30},
            {"show": "rain_k", "sync": True},
            {"move": "rain_k", "to_pos": (700, 484), "speed": 14},
            {"move": "maisie", "to_pos": (756, 484), "speed": 16},
            {"dir": "maisie", "facing": "down", "sync": True},
            _say(dmap, "210018"),
            # ALL 10 actors ! emotes simultaneously (30fps yrk=1946.2s, 38f)
            {
                "parallel": [
                    {"emote": "warden", "kind": "exclamation", "frames": 55, "offset_x": 0, "offset_y": -10},
                    {"emote": "es1", "kind": "exclamation", "frames": 55, "offset_x": 0, "offset_y": -10},
                    {"emote": "es2", "kind": "exclamation", "frames": 55, "offset_x": 0, "offset_y": -10},
                    {"emote": "es3", "kind": "exclamation", "frames": 55, "offset_x": 0, "offset_y": -10},
                    {"emote": "es4", "kind": "exclamation", "frames": 55, "offset_x": 0, "offset_y": -10},
                    {"emote": "diezell", "kind": "exclamation", "frames": 55, "offset_x": 0, "offset_y": -10},
                    {"emote": "pr1", "kind": "exclamation", "frames": 55, "offset_x": 0, "offset_y": -10},
                    {"emote": "pr2", "kind": "exclamation", "frames": 55, "offset_x": 0, "offset_y": -10},
                    {"emote": "pr3", "kind": "exclamation", "frames": 55, "offset_x": 0, "offset_y": -10},
                    {"emote": "pr4", "kind": "exclamation", "frames": 55, "offset_x": 0, "offset_y": -10},
                ]
            },
            _say(dmap, "210019"),
            _say(dmap, "210020"),
            _say(dmap, "210021"),
            _say(dmap, "210022"),
            _say(dmap, "210023"),
            _say(dmap, "210024"),
            _say(dmap, "210025"),
            # Battle begins (BGM -> 400005), Royal Guards step forward
            {"bgm": "la005_battle1.acb", "fade": 20},
            {
                "parallel": [
                    {"move": "rg1", "to_pos": (508, 504), "speed": 18},
                    {"move": "rg2", "to_pos": (595, 504), "speed": 18},
                    {"move": "rg5", "to_pos": (828, 504), "speed": 18},
                    {"move": "rg6", "to_pos": (886, 504), "speed": 18},
                    _say(dmap, "210026"),
                ]
            },
            # Camera pans down to (757, 1198) (261px in 1.6s -> speed=27) while guards engage north
            {
                "parallel": [
                    {"camera": {"to_pos": (757, 1198), "speed": 27}},
                    {"move": "es1", "to_pos": (524, 580), "speed": 32},
                    {"move": "es2", "to_pos": (605, 580), "speed": 32},
                    {"move": "es3", "to_pos": (781, 580), "speed": 32},
                    {"move": "es4", "to_pos": (865, 580), "speed": 32},
                ]
            },
            {"emote": "diezell", "kind": "silence", "frames": 70, "offset_x": 0, "offset_y": -10},
            # Maisie runs down to (784, 838)
            {"move": "maisie", "to_pos": (784, 838), "speed": 36},
            {"dir": "maisie", "facing": "down", "sync": True},
            _say(dmap, "210027"),
            _say(dmap, "210028"),
            _say(dmap, "210029"),
            {"letterbox": False},
            {
                "parallel": [
                    {"move": "diezell", "to_pos": (681, 736), "speed": 36},
                    {"move": "maisie", "to_pos": (784, 736), "speed": 36},
                ]
            },
            {"bgm_fadeout": 60},
            {"fade": "out", "rgb": (0, 0, 0), "speed": 2, "layer": 3, "hold": 40},
        ],
    }

    return compile_multi_part_scene([p1, p2, p3, p4, p5], extra_res, {RAIN_KING_PNG: rain_king_png}, cam_y_shift=38)


# ---------------------------------------------------------------------------
# Scene 398780702 — 돌아온 파트너 (sm17, 4 custom PNGs, 11 dialogues)
# ---------------------------------------------------------------------------

def _courtyard_fx(kind: str, hold: int, *, first: int = 0, stop: int | None = None) -> list[dict[str, Any]]:
    steps = []
    for index in range(first, len(COURTYARD[kind][0]) if stop is None else stop):
        name = f"{kind}{index}"
        steps.extend([{"show": name}, {"wait": hold}, {"hide": name}])
    return steps


def build_scene_398780702_spec(
    scene_json: dict[str, Any],
    rain_rescue_png: bytes,
    dz_btl_png: bytes,
    ms_btl_png: bytes,
    fallen_line_png: bytes,
) -> dict[str, Any]:
    dmap = _dmap(scene_json)
    tellers = _tellers_for_scene(scene_json)
    w, h = HIT_SIZE
    # The hidden light can appear for a frame as the camera pans north.
    # Keep it east of the fixed viewport (x=435..1075) until the strike.
    light_park = (1210, 225)
    attack = []
    for i, frame in enumerate(HIT_FRAMES):
        following = HIT_FRAMES[i+1] if i+1 < len(HIT_FRAMES) else 60364
        attack.extend([{"show": f"hit{i}"}, {"wait": 2*(following-frame)}, {"hide": f"hit{i}"}])
    extra_res = [
        {"id": 30001, "name": RAIN_RESCUE_PNG},
        {"id": 30002, "name": DZ_RESCUE_PNG},
        {"id": 30003, "name": MS_RESCUE_PNG},
        {"id": 30004, "name": FALLEN_LINE_PNG},
    ]

    spec = {
        "version": ebc.DEFAULT_VERSION,
        "map_id": 17,
        "base_map_cpk": MAP_298781_CPK,
        "start_tile": (13, 24),
        "start_dir": "up",
        "camera": {"pos": (755, 1450)},
        "fade_in": False,
        "fade_out": False,
        "letterbox": False,
        "tellers": tellers,
        "extra_resources": extra_res,
        "extra_files": {
            RAIN_RESCUE_PNG: rain_rescue_png,
            DZ_RESCUE_PNG: dz_btl_png,
            MS_RESCUE_PNG: ms_btl_png,
            FALLEN_LINE_PNG: fallen_line_png,
        },
        "actors": [
            # Diezell lands south of Maisie, then steps up after her first line.
            _obj("dz_btl", 200001, 30002, (634, 665), size=(116, 116), visible=True, layer=2),
            _obj("dz_landed", 200054, 30002, (634, 759), size=(116, 116), visible=False, layer=2),
            _obj("ms_btl", 200002, 30003, (750, 690), size=(116, 116), visible=True, layer=2),
            _npc("diezell", 200003, NPC_DIEZELL, (695, 775), "up", visible=False),
            _npc("maisie", 200004, NPC_MAISIE, (784, 707), "down", visible=False),
            # This scene is compiled directly, outside the multi-part merger.
            dict(_obj("rain_k", 200005, 30001, (616, 892), visible=False, allow_dir_row=True),
                 anime_pattern=6, anime_frame=8),
            # Keep both pairs of spears and the captain aligned with their
            # respective fallen poses. Split in the gaps on either side of him.
            *[dict(_obj(name, eid, 30002, (515 + round(x * ACTOR_SCALE), 445),
                        size=(width, 75)), image_x=116 + x)
              for name, eid, x, width in (("spears_w", 200010, 0, 108),
                                          ("captain", 200097, 108, 42),
                                          ("spears_e", 200098, 150, 114))],
            *[
                dict(_obj(f"fallen{i+1}", 200018+i, 30004, pos, size=(58, 32),
                          visible=False, layer=1), image_x=i*58)
                for i, pos in enumerate([(537, 366), (615, 394), (702, 309), (788, 366), (875, 340)])
            ],
            # A second group backs away from the spears as the camera moves north.
            _npc("flee_e", 200006, NPC_PRISONER_E, (491, 666), "up"),
            _npc("flee_d", 200007, NPC_PRISONER_D, (549, 740), "up"),
            _npc("flee_b", 200008, NPC_PRISONER_B, (868, 762), "up"),
            _npc("flee_c", 200009, NPC_PRISONER_C, (926, 696), "up"),
            # The standing prisoners replace their prone poses only after the heal.
            _npc("bp1", 200011, NPC_PRISONER_A, (665, 1173), "down", visible=False),
            _npc("bp2", 200012, NPC_PRISONER_B, (578, 1228), "down", visible=False),
            _npc("west_guard", 200013, NPC_PRISON_GUARD, (495, 1583), "up"),
            _npc("bp4", 200014, NPC_PRISONER_C, (846, 1470), "down"),
            _npc("bg1", 200015, NPC_ALDORE_SOLDIER, (495, 1530), "down"),
            _npc("bg2", 200016, NPC_ALDORE_SOLDIER, (867, 1590), "left"),
            _npc("east_guard", 200017, NPC_PRISON_GUARD, (785, 1590), "right"),
            _npc("north1", 200055, NPC_ALDORE_SOLDIER, (725, 977), "left"),
            _npc("north2", 200056, NPC_ALDORE_SOLDIER, (812, 977), "left"),
            _npc("north3", 200057, NPC_ALDORE_SOLDIER, (588, 1097), "right"),
            _npc("north4", 200058, NPC_ALDORE_SOLDIER, (675, 1097), "right"),
            *[dict(_obj(name, 200058 + slot, 30003, pos, size=size,
                        visible=name == "prone0", layer=3 if base is not None else 2),
                   image_x=x, image_y=y)
              for name, slot, _, pos, size, base, x, y in _courtyard_cells()],
            dict(_obj("hit_light", 200023, 30004, light_park, size=(64, 114),
                      visible=False, layer=3), image_x=6*w, scale=1010),
            *[dict(_obj(f"hit{i}", 200024+i, 30004, HIT_POS, size=HIT_SIZE,
                        visible=False, layer=2), image_x=(i % 6)*w, image_y=32+(i // 6)*h)
              for i in range(len(HIT_FRAMES))],
        ],
        "steps": [
            # Start the fade before the six-frame cue reset so the courtyard
            # cannot appear at full brightness while 400005 is restarting.
            {"parallel": [
                {"fade": "in", "rgb": (0, 0, 0), "speed": 2, "layer": 3, "hold": 12},
                {"bgm": "la000_bgm_silence.acb", "fade": 0},
                {"wait": 6},
                {"bgm": "la005_battle1.acb", "fade": 60},
                # Two ranks clear the northern road during the fade. On the
                # lower road the east guard is hit first (YRK 59860, 59875).
                {"move": "north1", "to_pos": (258, 977), "speed": 46},
                {"move": "north2", "to_pos": (345, 977), "speed": 46},
                {"move": "north3", "to_pos": (1090, 1097), "speed": 49},
                {"move": "north4", "to_pos": (1177, 1097), "speed": 49},
                {"wait": 60},
                {"move": "bg2", "to_pos": (817, 1590), "speed": 38},
                {"wait": 17},
                *_courtyard_fx("east_hit", 2),
                {"move": "east_guard", "to_pos": (696, 1590), "speed": 54, "face_dir": False},
                {"move": "bg1", "to_pos": (495, 1562), "speed": 20},
                # Rain approaches between the two blows (YRK 59864).
                {"show": "rain_k"},
                {"dir": "rain_k", "facing": "down"},
                {"move": "rain_k", "to_pos": (616, 1128), "speed": 31},
                {"wait": 22},
                {"swap_pose": ("east_guard", "east_down0")},
                *_courtyard_fx("west_hit", 2),
                {"move": "west_guard", "to_pos": (495, 1670), "speed": 60, "face_dir": False},
                {"wait": 22},
                {"swap_pose": ("west_guard", "west_down0"), "sync": False},
                *_courtyard_fx("dust", 8, stop=4),
            ]},
            *[{"hide": f"north{i}"} for i in range(1, 5)],
            # Rain kneels while the last dust clears (YRK 59906..59922).
            {"hide": "rain_k"}, {"swap_pose": ("prone0", "kneel0"), "sync": False},
            {"parallel": [
                *_courtyard_fx("dust", 8, first=4),
                {"wait": 8},
                {"move": "bg2", "to_pos": (1110, 1646), "speed": 45},
                {"wait": 14},
                {"move": "bp4", "to_pos": (1105, 1646), "speed": 48},
                {"move": "bg1", "to_pos": (1090, 1628), "speed": 65},
                *_courtyard_fx("heal", 4),
                {"wait": 94},
                {"hide": "kneel0"},
                *_courtyard_fx("rise", 8),
                {"show": "rain_k"}, {"show": "bp1"}, {"show": "bp2"},
            ]},
            # The standing sprites start just above their resting footprints.
            {"parallel": [
                {"move": "bp1", "to_pos": (665, 1181), "speed": 10},
                {"move": "bp2", "to_pos": (578, 1236), "speed": 10},
            ]},
            # The pair turn inwards before facing Rain (YRK 60041..60046).
            {"wait": 26}, {"dir": "bp1", "facing": "left"},
            {"wait": 6}, {"dir": "bp1", "facing": "up"},
            {"dir": "bp2", "facing": "right"},
            {"wait": 4}, {"dir": "bp2", "facing": "up"}, {"wait": 120},
            # The pair run due west in their own lanes above the crates.
            # The four further up the road turn and scatter (YRK 60117..60204).
            {"parallel": [
                {"move": "rain_k", "to_pos": (340, 1128), "speed": 38},
                {"wait": 18},
                {"move": "bp1", "to_pos": (340, 1181), "speed": 40},
                {"wait": 4},
                {"camera": {"to_pos": (755, 762), "speed": 39}},
                *[{"move": name, "to_pos": pos, "speed": 20, "face_dir": False, "reverse_anim": True}
                  for name, pos in (("flee_e", (491, 802)), ("flee_d", (549, 860)),
                                    ("flee_b", (868, 890)), ("flee_c", (926, 832)))],
                {"wait": 2},
                {"move": "bp2", "to_pos": (340, 1236), "speed": 40},
                {"wait": 76},
                {"move": "flee_d", "to_pos": (340, 1121), "speed": 50},
                {"wait": 4},
                {"move": "flee_b", "to_pos": (1140, 1151), "speed": 50},
                {"wait": 2},
                {"move": "flee_e", "to_pos": (340, 1063), "speed": 50},
                {"wait": 4},
                {"move": "flee_c", "to_pos": (1140, 1093), "speed": 50},
            ]},
            *[{"hide": name} for name in ("flee_e", "flee_d", "flee_b", "flee_c")],
            {"hide": "rain_k"}, {"hide": "bp1"}, {"hide": "bp2"}, {"hide": "bp4"},
            {"hide": "bg1"}, {"hide": "bg2"}, {"hide": "east_down0"}, {"hide": "west_down0"},
            {"teleport": "rain_k", "to_pos": (430, 963)},
            {"dir": "rain_k", "facing": "right", "sync": True},
            # The native flash alone produced no visible hit in the three recordings.
            {"wait": 30},
            {"teleport": "hit_light", "to_pos": (432, 225), "sync": False},
            {"show": "hit_light"}, {"wait": 2}, {"hide": "hit_light"},
            {"teleport": "hit_light", "to_pos": light_park, "sync": False},
            {"hide": "dz_btl"}, {"hide": "ms_btl"},
            {"hide": "spears_w"}, {"hide": "captain"}, {"hide": "spears_e"},
            *attack,
            {"show": "dz_landed"}, {"show": "ms_btl"},
            *[{"show": f"fallen{i}"} for i in range(1, 6)],
            {"wait": 114},
            {"camera": {"to_pos": (755, 980), "speed": 15}},
            {"parallel": [{"hide": f"fallen{i}"} for i in range(1, 6)]},
            {"swap_pose": ("dz_landed", "diezell")},
            {"swap_pose": ("ms_btl", "maisie")},
            {"wait": 120},
            # JP 1963.24s: the new cue starts with the first dialogue panel.
            {"bgm": "la102_event_gathering.acb", "fade": 30},
            {"letterbox": True},
            _say(dmap, "210001"),
            {"move": "diezell", "to_pos": (695, 707), "speed": 32},
            {"dir": "diezell", "facing": "right"},
            {"dir": "maisie", "facing": "left", "sync": True},
            _say(dmap, "210002"),
            _say(dmap, "210003"),
            # Emote ... (gap#3->4) then Emote anger IN PARALLEL with d4 ("じゃねえよ！")
            {"emote": "diezell", "kind": "silence", "frames": 70, "offset_x": 0, "offset_y": -10},
            {
                "parallel": [
                    _say(dmap, "210004"),
                    {"emote": "diezell", "kind": "anger", "frames": 55, "offset_x": 0, "offset_y": -10},
                ]
            },
            _say(dmap, "210005"),
            _say(dmap, "210006"),
            _say(dmap, "210007"),
            # gap#7->8: BGM -> 400310, brief pause, then pan down to (755, 1104) (124px in 1.0s -> speed=21) as King Rain walks in and turns UP BEFORE d8!
            {"bgm": "la310_dungeon_bog1.acb", "fade": 30},
            {"wait": 30},
            {"show": "rain_k", "sync": True},
            {
                "parallel": [
                    {"camera": {"to_pos": (755, 1104), "speed": 21}},
                    {"move": "rain_k", "to_pos": (684, 963), "speed": 42},
                ]
            },
            {"dir": "rain_k", "facing": "up"},
            {"dir": "diezell", "facing": "down"},
            {"dir": "maisie", "facing": "down", "sync": True},
            _say(dmap, "210008"),
            # Emote ! on Diezell (30fps yrk=2042.9s, 38f)
            {"emote": "diezell", "kind": "exclamation", "frames": 60, "offset_x": 0, "offset_y": -10},
            _say(dmap, "210009"),
            _say(dmap, "210010"),
            {"dir": "rain_k", "facing": "down", "sync": True},
            _say(dmap, "210011"),
            {"wait": 45},
            {"letterbox": False},
            {"bgm_fadeout": 60},
            {"fade": "out", "rgb": (0, 0, 0), "speed": 2, "layer": 3, "hold": 40},
        ],
    }
    return _shift_spec_cam_y(spec, 38)


# ---------------------------------------------------------------------------
# Scene 398780801 — 메이지의 진실 (sm15 flashback -> sm17, 4 PNGs, 26 dlgs)
# ---------------------------------------------------------------------------

def build_scene_398780801_doc(
    scene_json: dict[str, Any],
    rain_king_png: bytes,
    dz_btl_png: bytes,
    ms_btl_png: bytes,
    rn_btl_png: bytes,
) -> dict[str, Any]:
    dmap = _dmap(scene_json)
    tellers = _tellers_for_scene(scene_json)
    extra_res = [
        {"id": 30001, "name": RAIN_KING_PNG},
        {"id": 30002, "name": DZ_BATTLE_PNG},
        {"id": 30003, "name": MS_BATTLE_PNG},
        {"id": 30004, "name": RN_BATTLE_PNG},
    ]
    # The four image slots are occupied. Put the local light cycle below
    # the battle pose and select the second row only during the transformation.
    pose = np.asarray(Image.open(io.BytesIO(rn_btl_png)).convert("RGBA"))
    light = aura(63329, (594, 21, 88, 90), (72, 74))
    sheet = np.zeros((pose.shape[0] + 74, light.shape[1], 4), np.uint8)
    sheet[:pose.shape[0], :pose.shape[1]] = pose
    sheet[pose.shape[0]:] = light
    extra_files = {
        RAIN_KING_PNG: rain_king_png,
        DZ_BATTLE_PNG: dz_btl_png,
        MS_BATTLE_PNG: ms_btl_png,
        RN_BATTLE_PNG: _png_bytes(sheet),
    }

    # Part 1: sm15 white flashback (Maisie begs cloaked Rain to save Diezell; d1..d8)
    p1: dict[str, Any] = {
        "version": ebc.DEFAULT_VERSION,
        "map_id": 15,
        "base_map_cpk": MAP_298781_CPK,
        "start_tile": (9, 20),
        "start_dir": "down",
        "camera": {"pos": (552, 1176)},
        "bgm": "la206_town_bord1.acb",  # 400206
        "bgm_fade": 60,
        "fade_in": False,  # white flashback fade-in
        "fade_out": False,
        "letterbox": False,
        "tellers": tellers,
        "extra_resources": extra_res,
        "actors": [
            _npc("rain_cloak", 200001, NPC_RAIN_CLOAK, (406, 1062), "right", visible=True),
            _npc("maisie", 200002, NPC_MAISIE, (548, 950), "down", visible=True),
        ],
        "steps": [
            {"fade": "in", "rgb": (255, 255, 255), "speed": 2, "layer": 3, "hold": 20},
            {"wait": 60},
            {"letterbox": True},
            # Maisie walks down from y=950 -> y=1067 in parallel with d1 so position matches JP at d1 start
            {
                "parallel": [
                    {"move": "maisie", "to_pos": (548, 1067), "speed": 22},
                    _say(dmap, "210001"),
                ]
            },
            {"dir": "maisie", "facing": "left", "sync": True},
            _say(dmap, "210002"),
            # Emote ... on Rain (30fps yrk=2114.4s, 58f)
            {"emote": "rain_cloak", "kind": "silence", "frames": 70, "offset_x": 0, "offset_y": -10},
            _say(dmap, "210003"),
            # Emote ! on Rain right at d4 start (30fps 2020.30..2021.57s)
            {
                "parallel": [
                    _say(dmap, "210004"),
                    {"wait": 10},
                    {"emote": "rain_cloak", "kind": "exclamation", "frames": 60, "offset_x": 0, "offset_y": -10},
                ]
            },
            _say(dmap, "210005"),
            _say(dmap, "210006"),
            {"move": "maisie", "to_pos": (495, 1067), "speed": 18},
            {"dir": "maisie", "facing": "left", "sync": True},
            _say(dmap, "210007"),
            _say(dmap, "210008"),
            {"wait": 16},
            {"letterbox": False},
            {"bgm_fadeout": 60},
            {"fade": "out", "rgb": (255, 255, 255), "speed": 2, "layer": 3, "hold": 30},
            {"raw_cmd": {"op": "move_map", "map_id": 17, "x": 13, "y": 19, "dir": 0, "fade": 0, "unk": 0}},
        ],
    }

    # Part 2: sm17 (S38: Return to present; Warden returns for boss battle; d9..d26)
    p2: dict[str, Any] = {
        "version": ebc.DEFAULT_VERSION,
        "map_id": 17,
        "base_map_cpk": MAP_298781_CPK,
        "start_tile": (13, 19),
        "start_dir": "down",
        "camera": {"pos": (755, 1111)},
        "bgm": "la310_dungeon_bog1.acb",  # 400310
        "bgm_fade": 60,
        "fade_in": False,  # white fade-in after setting rain_k dir
        "fade_out": False,
        "letterbox": False,
        "tellers": tellers,
        "extra_resources": extra_res,
        "actors": [
            _npc("diezell", 200001, NPC_DIEZELL, (696, 707), "down", visible=True),
            _npc("maisie", 200002, NPC_MAISIE, (784, 707), "down", visible=True),
            _obj("rain_k", 200003, 30001, (684, 963), size=(58, 58), visible=True, allow_dir_row=True),
            _npc("warden", 200004, NPC_GUARD_FALLEN, (697, 407), "down", visible=True),
            # Battle stances at end of scene (d26)
            _obj("dz_btl", 200005, 30002, (624, 650), size=(116, 116), visible=False, layer=2),
            _obj("ms_btl", 200006, 30003, (730, 700), size=(116, 116), visible=False, layer=2),
            _obj("rn_btl", 200007, 30004, (592, 745), size=(116, 116), visible=False, layer=2),
            dict(_obj("light", 200008, 30004, (684, 393), size=(72, 74), visible=False, layer=3),
                 image_y=pose.shape[0], anime_setting=1, anime_pattern=8, anime_frame=6),
        ],
        "steps": [
            {"dir": "rain_k", "facing": "up", "sync": True},
            {"fade": "in", "rgb": (255, 255, 255), "speed": 2, "layer": 3, "hold": 24},
            {"letterbox": True},
            _say(dmap, "210009"),
            {"dir": "maisie", "facing": "left", "sync": True},
            _say(dmap, "210010"),
            {"dir": "diezell", "facing": "right", "sync": True},
            _say(dmap, "210011"),
            # Emote ... on Maisie (30fps yrk=2147.5s, 58f)
            {"emote": "maisie", "kind": "silence", "frames": 75, "offset_x": 0, "offset_y": -10},
            _say(dmap, "210012"),
            _say(dmap, "210013"),
            # Emote sweat on Diezell (30fps yrk=2153.5s, 33f)
            {"emote": "diezell", "kind": "sweat", "frames": 60, "offset_x": 0, "offset_y": -10},
            _say(dmap, "210014"),
            {"dir": "diezell", "facing": "down", "sync": True},
            _say(dmap, "210015"),
            {"dir": "maisie", "facing": "down", "sync": True},
            _say(dmap, "210016"),
            _say(dmap, "210017"),
            _say(dmap, "210018"),
            _say(dmap, "210019"),
            _say(dmap, "210020"),
            _say(dmap, "210021"),
            # Emote ? on BOTH Diezell & Maisie (30fps yrk=2174.4s, 38f)
            {
                "parallel": [
                    {"emote": "diezell", "kind": "question", "frames": 60, "offset_x": 0, "offset_y": -10},
                    {"emote": "maisie", "kind": "question", "frames": 60, "offset_x": 0, "offset_y": -10},
                ]
            },
            _say(dmap, "210022"),
            # Warden shouts -> BGM boss theme (400006), brief pause then camera pans UP 225px in 1.0s (speed=38!)
            {"bgm": "la006_battle_normalboss.acb", "fade": 20},
            {"wait": 40},
            {"camera": {"to_pos": (755, 885), "speed": 38}},
            {
                "parallel": [
                    _say(dmap, "210023"),
                    {"wait": 12},
                    {"emote": "diezell", "kind": "exclamation", "frames": 55, "offset_x": 0, "offset_y": -10},
                    {"emote": "maisie", "kind": "exclamation", "frames": 55, "offset_x": 0, "offset_y": -10},
                ]
            },
            {"dir": "diezell", "facing": "up"},
            {"dir": "maisie", "facing": "up"},
            {"dir": "rain_k", "facing": "up", "sync": True},
            {"swap_pose": ("warden", "light")},
            {"wait": 18},
            _say(dmap, "210024"),
            _say(dmap, "210025"),
            # Warden aura burst flash + Rain steps forward + heroes enter battle stances (d26)
            {"flash": (255, 255, 255), "speed": 10, "count": 1},
            _say(dmap, "210026"),
            {"letterbox": False},
            {"move": "rain_k", "to_pos": (640, 800), "speed": 22},
            {"dir": "rain_k", "facing": "up", "sync": True},
            {"swap_pose": ("diezell", "dz_btl")},
            {"swap_pose": ("maisie", "ms_btl")},
            {"swap_pose": ("rain_k", "rn_btl")},
            {"wait": 36},
            {"swap_pose": ("light", "warden")},
            {"bgm_fadeout": 60},
            {"fade": "out", "rgb": (0, 0, 0), "speed": 2, "layer": 3, "hold": 40},
        ],
    }

    return compile_multi_part_scene([p1, p2], extra_res, extra_files, cam_y_shift=38)


# ---------------------------------------------------------------------------
# Scene 398780802 — 나라의 새로운 힘 (sm16 -> sm17 -> sm00, 4 PNGs, 58 dlgs)
# ---------------------------------------------------------------------------

def build_scene_398780802_doc(
    scene_json: dict[str, Any],
    rain_king_png: bytes,
    nichol_png: bytes,
    sakura_png: bytes,
    throne_seat_png: bytes,
) -> dict[str, Any]:
    dmap = _dmap(scene_json)
    tellers = _tellers_for_scene(scene_json)
    extra_res = [
        {"id": 30001, "name": RAIN_KING_PNG},
        {"id": 30002, "name": NICHOL_PNG},
        {"id": 30003, "name": SAKURA_PNG},
        {"id": 30004, "name": THRONE_SEAT_PNG},
    ]
    extra_files = {
        RAIN_KING_PNG: rain_king_png,
        NICHOL_PNG: nichol_png,
        SAKURA_PNG: sakura_png,
        THRONE_SEAT_PNG: throne_seat_png,
    }

    # Part 1: sm16 (S39: Brief silent liberation shot at north gate)
    p1: dict[str, Any] = {
        "version": ebc.DEFAULT_VERSION,
        "map_id": 16,
        "base_map_cpk": MAP_298781_CPK,
        "start_tile": (9, 18),
        "start_dir": "down",
        "camera": {"pos": (551, 1080)},
        "bgm": "la105_event_grandnavigation.acb",  # 400105
        "bgm_fade": 60,
        "fade_in": True,
        "fade_out": False,
        "letterbox": False,
        "tellers": tellers,
        "extra_resources": extra_res,
        "actors": [
            _npc("p1", 200001, NPC_PRISONER_A, (395, 783), "down", visible=True),
            _npc("p2", 200002, NPC_PRISONER_C, (612, 748), "down", visible=True),
            _npc("p3", 200003, NPC_PRISONER_B, (489, 534), "down", visible=True),
        ],
        "steps": [
            {
                "parallel": [
                    {"move": "p1", "to_pos": (395, 860), "speed": 22},
                    {"move": "p2", "to_pos": (612, 820), "speed": 22},
                    {"move": "p3", "to_pos": (489, 640), "speed": 22},
                ]
            },
            {"fade": "out", "rgb": (0, 0, 0), "speed": 2, "layer": 3, "hold": 12},
            {"raw_cmd": {"op": "move_map", "map_id": 17, "x": 13, "y": 23, "dir": 1, "fade": 0, "unk": 0}},
        ],
    }

    # Part 2: sm17 (S40: King Rain proclaims liberation of work camp; d1..d7)
    p2: dict[str, Any] = {
        "version": ebc.DEFAULT_VERSION,
        "map_id": 17,
        "base_map_cpk": MAP_298781_CPK,
        "start_tile": (13, 23),
        "start_dir": "up",
        "camera": {"pos": (757, 1315)},
        "fade_in": False,  # set rain_k dir before fade-in
        "fade_out": False,
        "letterbox": False,
        "tellers": tellers,
        "extra_resources": extra_res,
        "actors": [
            _obj("rain_k", 200001, 30001, (679, 700), size=(58, 58), visible=True, allow_dir_row=True),
            # 6 Royal Guards flanking Rain
            _npc("rg1", 200002, NPC_ROYAL_GUARD, (494, 616), "down", visible=True),
            _npc("rg2", 200003, NPC_ROYAL_GUARD, (579, 637), "down", visible=True),
            _npc("rg3", 200004, NPC_ROYAL_GUARD, (755, 638), "down", visible=True),
            _npc("rg4", 200005, NPC_ROYAL_GUARD, (842, 636), "down", visible=True),
            _npc("rg5", 200006, NPC_ROYAL_GUARD, (928, 647), "down", visible=True),
            # Diezell & Maisie on left side
            _npc("diezell", 200007, NPC_DIEZELL, (492, 911), "up", visible=True),
            _npc("maisie", 200008, NPC_MAISIE, (493, 965), "up", visible=True),
            # Full liberated prisoner crowd cheering across plaza
            _npc("pr1", 200009, NPC_PRISONER_E, (656, 980), "up", visible=True),
            _npc("pr2", 200010, NPC_PRISONER_D, (784, 1012), "up", visible=True),
            _npc("pr3", 200011, NPC_PRISONER_B, (897, 985), "down", visible=True),
            _npc("pr4", 200012, NPC_PRISONER_C, (478, 1122), "up", visible=True),
            _npc("pr5", 200013, NPC_PRISONER_B, (711, 1119), "up", visible=True),
            _npc("pr6", 200014, NPC_PRISONER_A, (871, 1101), "up", visible=True),
            _npc("pr7", 200015, NPC_PRISONER_A, (575, 1040), "up", visible=True),
            _npc("pr8", 200016, NPC_PRISONER_C, (615, 1145), "up", visible=True),
            _npc("pr9", 200017, NPC_PRISONER_C, (790, 1165), "up", visible=True),
            _npc("pr10", 200018, NPC_PRISONER_E, (960, 1120), "up", visible=True),
            _npc("pr11", 200019, NPC_PRISONER_A, (560, 1210), "up", visible=True),
            _npc("pr12", 200020, NPC_PRISONER_B, (670, 1225), "up", visible=True),
            _npc("pr13", 200021, NPC_PRISONER_C, (810, 1240), "up", visible=True),
            _npc("pr14", 200022, NPC_PRISONER_D, (935, 1215), "up", visible=True),
            _npc("pr15", 200023, NPC_PRISONER_E, (380, 1080), "up", visible=True),
        ],
        "steps": [
            {"dir": "rain_k", "facing": "down", "sync": True},
            {"fade": "in", "rgb": (0, 0, 0), "speed": 2, "layer": 3, "hold": 16},
            {"wait": 30},
            {"camera": {"to_pos": (757, 1082), "speed": 11}},
            {"dir": "pr3", "facing": "up", "sync": True},
            {"letterbox": True},
            _say(dmap, "210001"),
            # Rain remains in the shot through the second line.
            _say(dmap, "210002"),
            {"camera": {"to_pos": (757, 1373), "speed": 16}},
            _say(dmap, "210003"),
            _say(dmap, "210004"),
            _say(dmap, "210005"),
            {
                "parallel": [
                    _say(dmap, "210006"),
                    {"wait": 15},
                    {"dir": "pr2", "facing": "right"},
                ]
            },
            _say(dmap, "210007"),
            # Pan LEFT to (553, 1373) (204px in 1.9s -> speed=18), Diezell & Maisie meet face-to-face
            {"letterbox": False},
            {
                "parallel": [
                    {"camera": {"to_pos": (553, 1373), "speed": 18}},
                    {"move": "maisie", "to_pos": (493, 1198), "speed": 22},
                    {"move": "diezell", "to_pos": (556, 1198), "speed": 22},
                ]
            },
            {"dir": "maisie", "facing": "right"},
            {"dir": "diezell", "facing": "left", "sync": True},
            {"wait": 80},
            {"bgm_fadeout": 60},
            {"fade": "out", "rgb": (0, 0, 0), "speed": 2, "layer": 3, "hold": 24},
            {"raw_cmd": {"op": "move_map", "map_id": 0, "x": 13, "y": 16, "dir": 0, "fade": 0, "unk": 0}},
        ],
    }

    # Part 3: sm00 (S41: Aldore Palace Throne Hall Epilogue; d8..d58)
    p3: dict[str, Any] = {
        "version": ebc.DEFAULT_VERSION,
        "map_id": 0,
        "base_map_cpk": MAP_298781_CPK,
        "start_tile": (13, 16),
        "start_dir": "down",
        "camera": {"pos": (756, 940)},
        "bgm": "la313_dungeon_firmground1.acb",  # 400313
        "bgm_fade": 60,
        "fade_in": False,  # set OBJECT directions before fade-in
        "fade_out": False,
        "letterbox": False,
        "tellers": tellers,
        "extra_resources": extra_res,
        "actors": [
            # Empty red throne seat overlay at layer=1 covering S01 ghost cleanly
            _obj("throne_seat", 200001, 30004, (THRONE_WORLD_X0, THRONE_WORLD_Y0), size=(116, 116), visible=True, layer=1),
            # King Rain standing in front of red throne
            _obj("rain_k", 200002, 30001, (701, 558), size=(58, 58), visible=True, allow_dir_row=True),
            # Sakura & Nichol lecturing Rain
            _obj("sakura", 200003, 30003, (704, 799), size=(58, 58), visible=True, allow_dir_row=True),
            _obj("nichol", 200004, 30002, (643, 854), size=(58, 58), visible=True, allow_dir_row=True),
            # Diezell & Maisie waiting further down the hall
            _npc("diezell", 200005, NPC_DIEZELL, (641, 1203), "up", visible=True),
            _npc("maisie", 200006, NPC_MAISIE, (755, 1221), "up", visible=True),
        ],
        "steps": [
            {"dir": "rain_k", "facing": "down"},
            {"dir": "sakura", "facing": "up"},
            {"dir": "nichol", "facing": "up", "sync": True},
            {"fade": "in", "rgb": (0, 0, 0), "speed": 2, "layer": 3, "hold": 24},
            {"letterbox": True},
            _say(dmap, "210008"),
            # d9 + anger emote on Sakura (30fps yrk=2310.4s, 28f)
            {
                "parallel": [
                    _say(dmap, "210009"),
                    {"emote": "sakura", "kind": "anger", "frames": 55, "offset_x": 0, "offset_y": -10},
                ]
            },
            _say(dmap, "210010"),
            # d11 + panic_sweat emote on Rain (30fps yrk=2319.2s, 16f)
            {
                "parallel": [
                    _say(dmap, "210011"),
                    {"emote": "rain_k", "kind": "panic_sweat", "frames": 55, "offset_x": 0, "offset_y": -10},
                ]
            },
            # Emote ... on Sakura -> Sakura turns LEFT right at d12 start, then back UP right at d13 start!
            {"emote": "sakura", "kind": "silence", "frames": 70, "offset_x": 0, "offset_y": -10},
            {
                "parallel": [
                    _say(dmap, "210012"),
                    {"wait": 4},
                    {"dir": "sakura", "facing": "left"},
                ]
            },
            {
                "parallel": [
                    _say(dmap, "210013"),
                    {"wait": 4},
                    {"dir": "sakura", "facing": "up"},
                ]
            },
            _say(dmap, "210014"),
            # Nichol steps up to (674, 769) beside Sakura, faces RIGHT on d15, then UP on d16
            {"move": "nichol", "to_pos": (674, 769), "speed": 20},
            {"dir": "nichol", "facing": "right", "sync": True},
            _say(dmap, "210015"),
            {"dir": "nichol", "facing": "up", "sync": True},
            _say(dmap, "210016"),
            # Emote sweat on Rain (30fps yrk=2341.2s, 33f) + d17
            {
                "parallel": [
                    _say(dmap, "210017"),
                    {"emote": "rain_k", "kind": "sweat", "frames": 55, "offset_x": 0, "offset_y": -10},
                ]
            },
            {"dir": "nichol", "facing": "down", "sync": True},
            _say(dmap, "210018"),
            # Pan DOWN (756, 940) -> (756, 1260) (320px in 1.7s -> speed=32)
            {"dir": "sakura", "facing": "down", "sync": True},
            {
                "parallel": [
                    {"camera": {"to_pos": (756, 1260), "speed": 32}},
                    {"move": "nichol", "to_pos": (675, 914), "speed": 26},
                    {"move": "sakura", "to_pos": (732, 796), "speed": 26, "face_dir": False},
                ]
            },
            {"dir": "nichol", "facing": "down"},
            {"dir": "sakura", "facing": "down", "sync": True},
            _say(dmap, "210019"),
            _say(dmap, "210020"),
            # Diezell turns LEFT right at d21 start, then back UP mid-d22!
            {
                "parallel": [
                    _say(dmap, "210021"),
                    {"wait": 6},
                    {"dir": "diezell", "facing": "left"},
                ]
            },
            {
                "parallel": [
                    _say(dmap, "210022"),
                    {"wait": 36},
                    {"dir": "diezell", "facing": "up"},
                ]
            },
            _say(dmap, "210023"),
            _say(dmap, "210024"),
            {"move": "sakura", "to_pos": (733, 948), "speed": 58},
            {"dir": "sakura", "facing": "down", "sync": True},
            _say(dmap, "210025"),
            _say(dmap, "210026"),
            _say(dmap, "210027"),
            _say(dmap, "210028"),
            # Emote sweat on Diezell (30fps yrk=2379.4s, 33f)
            {"emote": "diezell", "kind": "sweat", "frames": 55, "offset_x": 0, "offset_y": -10},
            _say(dmap, "210029"),
            # Pan UP (756, 1260) -> (756, 940) (320px in 1.67s -> speed=32)
            {"camera": {"to_pos": (756, 940), "speed": 32}},
            {"dir": "sakura", "facing": "up", "sync": True},
            # d30: Nichol starts facing DOWN, then turns UP mid-d30 alongside Rain's smile emote!
            {
                "parallel": [
                    _say(dmap, "210030"),
                    {"wait": 16},
                    {"emote": "rain_k", "kind": "smile", "frames": 60, "offset_x": 0, "offset_y": -10},
                    {"wait": 28},
                    {"dir": "nichol", "facing": "up"},
                ]
            },
            _say(dmap, "210031"),
            # Emote sweat on Nichol (30fps yrk=2392.6s, 33f)
            {"emote": "nichol", "kind": "sweat", "frames": 55, "offset_x": 0, "offset_y": -10},
            _say(dmap, "210032"),
            _say(dmap, "210033"),
            # BGM -> Prelude (400329) for Rain's dawn speech
            {"bgm": "la329_la2_a010_event_Prelude.acb", "fade": 30},
            _say(dmap, "210034"),
            _say(dmap, "210035"),
            _say(dmap, "210036"),
            _say(dmap, "210037"),
            _say(dmap, "210038"),
            _say(dmap, "210039"),
            # d40: Sakura turns LEFT right at d40 start; d41: Nichol turns RIGHT right before d41!
            {
                "parallel": [
                    _say(dmap, "210040"),
                    {"wait": 4},
                    {"dir": "sakura", "facing": "left"},
                ]
            },
            {"dir": "nichol", "facing": "right", "sync": True},
            _say(dmap, "210041"),
            # Pan DOWN (756, 941) -> (756, 1406) (t=2429..2433, 465px -> speed=36)
            {"bgm": "la312_dungeon_beach1.acb", "fade": 40},
            {"wait": 40},
            {
                "parallel": [
                    {"camera": {"to_pos": (756, 1406), "speed": 36}},
                    {"move": "nichol", "to_pos": (675, 760), "speed": 26},
                    {"move": "sakura", "to_pos": (733, 760), "speed": 26},
                ]
            },
            # Emote ... on BOTH Diezell & Maisie in parallel with d42!
            {
                "parallel": [
                    _say(dmap, "210042"),
                    {"emote": "diezell", "kind": "silence", "frames": 75, "offset_x": 0, "offset_y": -10},
                    {"emote": "maisie", "kind": "silence", "frames": 75, "offset_x": 0, "offset_y": -10},
                ]
            },
            _say(dmap, "210043"),
            _say(dmap, "210044"),
            # Emote ... on Diezell (30fps yrk=2446.6s, 58f)
            {"emote": "diezell", "kind": "silence", "frames": 70, "offset_x": 0, "offset_y": -10},
            _say(dmap, "210045"),
            {"wait": 12},
            {"dir": "maisie", "facing": "left", "sync": True},
            _say(dmap, "210046"),
            {"wait": 12},
            {"dir": "diezell", "facing": "right", "sync": True},
            _say(dmap, "210047"),
            _say(dmap, "210048"),
            _say(dmap, "210049"),
            {"move": "diezell", "to_pos": (670, 1205), "speed": 18},
            {"dir": "diezell", "facing": "right", "sync": True},
            _say(dmap, "210050"),
            # Emote smile on BOTH Diezell & Maisie (30fps yrk=2464.6s, 43f)
            {
                "parallel": [
                    {"emote": "diezell", "kind": "smile", "frames": 60, "offset_x": 0, "offset_y": -10},
                    {"emote": "maisie", "kind": "smile", "frames": 60, "offset_x": 0, "offset_y": -10},
                ]
            },
            _say(dmap, "210051"),
            {"move": "maisie", "to_pos": (727, 1150), "speed": 20},
            {"dir": "maisie", "facing": "up"},
            {"dir": "diezell", "facing": "right", "sync": True},
            {
                "parallel": [
                    _say(dmap, "210052"),
                    {"wait": 35},
                    {"dir": "diezell", "facing": "up"},
                ]
            },
            {"dir": "maisie", "facing": "down", "sync": True},
            _say(dmap, "210053"),
            {"move": "diezell", "to_pos": (669, 1264), "speed": 24, "face_dir": False},
            {"dir": "diezell", "facing": "up", "sync": True},
            _say(dmap, "210054"),
            # Comedy punchline (BGM -> 400337)
            {"bgm": "la337_la3_n001_event_Comedy_001.acb", "fade": 15},
            _say(dmap, "210055"),
            _say(dmap, "210056"),
            # Emote sweat on Maisie (30fps yrk=2484.1s, 33f)
            {
                "parallel": [
                    _say(dmap, "210057"),
                    {"emote": "maisie", "kind": "sweat", "frames": 55, "offset_x": 0, "offset_y": -10},
                ]
            },
            {"move": "diezell", "to_pos": (669, 1170), "speed": 34},
            {"dir": "diezell", "facing": "right"},
            {"dir": "maisie", "facing": "down", "sync": True},
            {
                "parallel": [
                    _say(dmap, "210058"),
                    {"wait": 24},
                    {"dir": "maisie", "facing": "left"},
                ]
            },
            # Final anger emote on Diezell (30fps yrk=2494.2s, 28f) + post-dlg hold (~4s)
            {"emote": "diezell", "kind": "anger", "frames": 50, "offset_x": 0, "offset_y": -10},
            {"wait": 160},
            {"letterbox": False},
            {"bgm_fadeout": 60},
            {"fade": "out", "rgb": (0, 0, 0), "speed": 2, "layer": 3, "hold": 40},
        ],
    }

    return compile_multi_part_scene([p1, p2, p3], extra_res, extra_files, cam_y_shift=38)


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
        raise RuntimeError(f"{cpk_path.name}: submaps mismatch ({len(submaps)} vs {len(expected_submaps)})")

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
    raw_teller = files[f"{stem}_event_teller.txt"].decode("utf-8")
    if _JP_CHAR_RE.search(raw_text) or _JP_CHAR_RE.search(raw_teller):
        raise RuntimeError(f"{cpk_path.name}: Japanese characters found in text/teller!")

    text_lines = [ln for ln in raw_text.split("\r\n") if ln]
    teller_lines = [ln for ln in raw_teller.split("\r\n") if ln]
    for line in text_lines + teller_lines:
        if line.count(",") != 1:
            raise RuntimeError(f"{cpk_path.name}: unsafe ASCII comma in line: {line!r}")

    # Verify teller alignment (every <name=ID> in text exists in teller, and no unused tellers)
    teller_ids = {ln.split(",", 1)[0] for ln in teller_lines}
    used_ids = set(_NAME_TAG_RE.findall(raw_text))
    if used_ids != teller_ids:
        raise RuntimeError(f"{cpk_path.name}: teller mismatch used={sorted(used_ids)} vs file={sorted(teller_ids)}")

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
        "tellers": len(teller_ids),
        "sorted": True,
        "transition_flags": len(trans_flags),
        "transition_ops_checked": trans_checked,
    }


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--out-dir", type=Path, default=OUT_DIR, help=f"Output directory (default: {OUT_DIR})")
    args = ap.parse_args()

    scenes_by_id = load_878_dialogues()
    assets = build_part2_assets()
    sub_298781 = ebc.load_submaps_from_map_cpk(MAP_298781_CPK)

    out_dir: Path = args.out_dir
    out_dir.mkdir(parents=True, exist_ok=True)

    jobs: list[tuple[str, dict[str, Any], Path, list[str], list[int]]] = [
        ("398780501", build_scene_398780501_spec(scenes_by_id["398780501"]), TEMPLATE_0PNG, [], [14]),
        ("398780502", build_scene_398780502_doc(scenes_by_id["398780502"]), TEMPLATE_0PNG, [], [15, 26, 16]),
        (
            "398780601",
            build_scene_398780601_doc(scenes_by_id["398780601"], assets[PBALD_OCC_PNG]),
            TEMPLATE_1PNG,
            [PBALD_OCC_PNG],
            [18, 19, 20],
        ),
        (
            "398780602",
            build_scene_398780602_doc(scenes_by_id["398780602"], assets[RAIN_GUARD_PNG]),
            TEMPLATE_1PNG,
            [RAIN_GUARD_PNG],
            [21, 22],
        ),
        (
            "398780701",
            build_scene_398780701_doc(scenes_by_id["398780701"], assets[RAIN_KING_PNG]),
            TEMPLATE_1PNG,
            [RAIN_KING_PNG],
            [24, 16, 22, 23, 17],
        ),
        (
            "398780702",
            build_scene_398780702_spec(
                scenes_by_id["398780702"],
                assets[RAIN_RESCUE_PNG],
                assets[DZ_RESCUE_PNG],
                assets[MS_RESCUE_PNG],
                assets[FALLEN_LINE_PNG],
            ),
            TEMPLATE_4PNG,
            [RAIN_RESCUE_PNG, DZ_RESCUE_PNG, MS_RESCUE_PNG, FALLEN_LINE_PNG],
            [17],
        ),
        (
            "398780801",
            build_scene_398780801_doc(
                scenes_by_id["398780801"],
                assets[RAIN_KING_PNG],
                assets[DZ_BATTLE_PNG],
                assets[MS_BATTLE_PNG],
                assets[RN_BATTLE_PNG],
            ),
            TEMPLATE_4PNG,
            [RAIN_KING_PNG, DZ_BATTLE_PNG, MS_BATTLE_PNG, RN_BATTLE_PNG],
            [15, 17],
        ),
        (
            "398780802",
            build_scene_398780802_doc(
                scenes_by_id["398780802"],
                assets[RAIN_KING_PNG],
                assets[NICHOL_PNG],
                assets[SAKURA_PNG],
                assets[THRONE_SEAT_PNG],
            ),
            TEMPLATE_4PNG,
            [RAIN_KING_PNG, NICHOL_PNG, SAKURA_PNG, THRONE_SEAT_PNG],
            [16, 17, 0],
        ),
    ]

    total_rows = 0
    expected_total = 0
    for stem, spec, tpl, pngs, active_mids in jobs:
        cpk_out = ebc.build_scene_cpk(stem, spec, out_dir / f"{stem}.cpk", template_cpk=tpl)
        rep = verify_cpk_roundtrip(cpk_out, stem, pngs, sub_298781, active_mids)
        total_rows += rep["text_rows"]
        expected_total += len(scenes_by_id[stem]["dialogue"])
        print(f"PASS {stem}.cpk:", json.dumps(rep, ensure_ascii=False))

    if total_rows != expected_total:
        raise RuntimeError(f"Dialogue count mismatch: compiled {total_rows} != JSON {expected_total}")
    print(f"ALL 8 AREA-878 PART-2 CPKs VERIFIED ({total_rows}/{expected_total} dialogues, 0 transition flags).")


if __name__ == "__main__":
    main()
