#!/usr/bin/env python3
"""Compile all 10 surviving-standard-map scenes of Story Event 801 (軋んだ光 / 삐걱거리는 빛 · Citra).

Reads:
  - translations/story-reconstruct/801_s1_s2_dialogues.json
  - translations/story-reconstruct/801_s3_s4_dialogues.json
  - translations/story-reconstruct/801_s5_s6_dialogues.json
  - translations/story-reconstruct/801_s7_s8_dialogues.json
  - Genuine JP surviving standard map CPKs in D:/Downloads/ffbejpdata/ffbejpdata/:
      - 151010500.cpk (Map 251105):
          * sm11 (25x40): 398100101, 398100802, 398100803
          * sm19 (15x45): 398100301, 398100302 (Part 1 & 3), 398100402, 398100701
          * sm14 (32x32): 398100302 (Part 2 via move_map)
          * sm9  (25x40): 398100702
      - 121020100.cpk (Map 222101):
          * sm28 (50x36): 398100102, 398100501
  - Genuine JP special pose sheets & video median-diff poses (all prefixed c801p1_, <=15 chars):
      - c801p1_titl.png (640x96):  Korean emerald-jade serif banner '삐걱거리는 빛'
      - c801p1_flax.png (116x116): 111010200.cpk/npc100001802.png (116,116) Flamelord axe stance
      - c801p1_elsw.png (116x116): npc1.cpk/npc100001900.png (0,464) Earthlord sword stance
      - c801p1_llam.png (58x116):  151010504.cpk/npc100002001.png (0,0) Lightlord aim/salute
      - c801p1_dlat.png (116x116): 398100301 Darklord combat stance
      - c801p1_ctkn.png (58x58):   398100402 Citra kneeling beside Darklord
      - c801p1_lorb.png (116x116): 398100802 Lightlord glowing light sphere
      - c801p1_lldn.png (116x116): 398100803 Lightlord collapsed on floor
      - c801p1_llkn.png (58x116):  398100803 Lightlord kneeling/recovering
      - c801p1_dlkn.png (116x116): 398100803 Darklord kneeling with dark purple aura
  - Clean CriWare CPK templates (Sorted=1, CpkMode=2, Align=8):
      - 737060701.cpk (3-file), 111010101.cpk (4-file), 122010204.cpk (5-file),
        111020220.cpk (6-file), 132010902.cpk (7-file)

Outputs (under build/out/story_reconstruct/801/cpks/):
  - 398100101.cpk (Stage 1 / 8010101: 무너지는 단결)
  - 398100102.cpk (Stage 1 / 8010107: 시트라의 번뇌)
  - 398100301.cpk (Stage 3 / 8010305: 불러낸 마음)
  - 398100302.cpk (Stage 3 / 8010307: 대역 — sm19 -> sm14 -> sm19)
  - 398100402.cpk (Stage 4 / 8010407: 답 없는 물음)
  - 398100501.cpk (Stage 5 / 8010501 1/2: 납치된 두 사람)
  - 398100701.cpk (Stage 7 / 8010701: 동료들의 의심)
  - 398100702.cpk (Stage 7 / 8010707: 알도르 귀환 계획)
  - 398100802.cpk (Stage 8 / 8010806: 배신에 대한 공포)
  - 398100803.cpk (Stage 8 / 8010808: 복수의 맹세)

Usage:
  PYTHONIOENCODING=utf-8 python -I -X utf8 build/make_801_std_cpks.py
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
import cpk_inplace  # noqa: E402
import event_bin_compiler as ebc  # noqa: E402
import qa_story_gate1 as gate1  # noqa: E402
from story_backgrounds import scene_links  # noqa: E402
import video_scene_tracker as vst  # noqa: E402
from export_missing_unit_motions import extract_cpk_files  # noqa: E402

DIALOGUES_DIR = ROOT / "translations" / "story-reconstruct"
AREA_DIR = ROOT / "build" / "out" / "story_reconstruct" / "801"
OUT_DIR = AREA_DIR / "cpks"

# Clean CriWare templates (Sorted=1, CpkMode=2, Align=8)
TEMPLATE_3FILE = JP_PACK / "737060701.cpk"  # 0 PNG slots
TEMPLATE_4FILE = JP_PACK / "111010101.cpk"  # 1 PNG slot
TEMPLATE_5FILE = JP_PACK / "122010204.cpk"  # 2 PNG slots
TEMPLATE_6FILE = JP_PACK / "111020220.cpk"  # 3 PNG slots
TEMPLATE_7FILE = JP_PACK / "132010902.cpk"  # 4 PNG slots
TEMPLATE_8FILE = JP_PACK / "171010803.cpk"  # 5 PNG slots

# Surviving standard JP base map CPKs
MAP_251105_CPK = JP_PACK / "151010500.cpk"  # sm9, sm11, sm14, sm19
MAP_222101_CPK = JP_PACK / "121020100.cpk"  # sm28

# Native FFBE switch for revisiting sm19 inside 398100302 (reset to 0 before end_scene)
SWITCH_302 = 19100041

# Unique CCTextureCache-safe custom PNG filenames (<= 15 chars, prefix c801p1_)
FN_TITLE = "c801p1_titl.png"  # 640x96 Korean title banner '삐걱거리는 빛'
FN_FLAX = "c801p1_flax.png"   # 116x116 Flamelord flaming axe stance
FN_ELSW = "c801p1_elsw.png"   # 116x116 Earthlord sword stance
FN_DLAT = "c801p1_dlat.png"   # 116x116 Darklord combat stance
FN_CTKN = "c801p1_ctkn.png"   # 58x58   Citra kneeling beside Darklord
FN_LLAM = "c801p1_llam.png"   # 58x116  Lightlord aiming / salute
FN_LORB = "c801p1_lorb.png"   # 116x116 Lightlord glowing light sphere
FN_LLDN = "c801p1_lldn.png"   # 116x116 Lightlord collapsed on floor
FN_LLKN = "c801p1_llkn.png"   # 58x116  Lightlord kneeling/recovering
FN_DLSW = "c801p1_dlsw.png"   # 116x116 Darklord greatsword-on-shoulder stance
FN_DLKN = "c801p1_dlkn.png"   # 116x116 Darklord kneeling with dark purple aura

# Verified native NPC IDs & cell dimensions (from F_NPC_MST + npc1.cpk visual inspection)
NPC_DARKLORD = 100000800    # 58x116
NPC_HEAVENLORD = 100001600  # 58x116
NPC_WATERLORD = 100001700   # 58x116
NPC_FLAMELORD = 100001800   # 116x116
NPC_EARTHLORD = 100001900   # 58x116
NPC_LIGHTLORD = 100002000   # 58x116
NPC_CITRA = 100005500       # 58x58

EVENT_TITLE_FONT = Path(r"C:\Windows\Fonts\NotoSerifKR-VF.ttf")
ACTOR_SCALE = 1.86
JP_CHAR_RE = re.compile(r"[\u3040-\u309f\u30a0-\u30ff\u4e00-\u9fff]")


# ---------------------------------------------------------------------------
# Asset extractors & sprite builders
# ---------------------------------------------------------------------------

def _extract_png_from_cpk(cpk_path: Path, filename: str) -> bytes:
    pack = cpk.Cpk.load_bytes(cpk_path.read_bytes(), encoding="cp932")
    for e in pack.file_infos():
        if e.filename.lower() == filename.lower():
            data = pack.file_bytes(e.toc_index)
            try:
                Image.open(io.BytesIO(data)).verify()
                return data
            except Exception:
                return extract_cpk_files(cpk_path, {e.filename})[e.filename]
    raise FileNotFoundError(f"{filename} not found in {cpk_path}")


def _png_bytes(rgba: np.ndarray) -> bytes:
    buf = io.BytesIO()
    Image.fromarray(rgba, mode="RGBA").save(buf, format="PNG")
    return buf.getvalue()


def _keep_cc(mask: np.ndarray, min_area: int = 15, largest_only: bool = True) -> np.ndarray:
    n, lbl, st, _ = cv2.connectedComponentsWithStats((mask > 0).astype(np.uint8))
    if n <= 1:
        return mask
    out = np.zeros_like(mask)
    if largest_only:
        lg = 1 + int(np.argmax(st[1:, cv2.CC_STAT_AREA]))
        out[lbl == lg] = 255
    else:
        for ci in range(1, n):
            if st[ci, cv2.CC_STAT_AREA] >= min_area:
                out[lbl == ci] = 255
    return out


def render_eventname_801_ko_bytes(title: str = "삐걱거리는 빛") -> bytes:
    """Render 640x96 emerald-jade glowing serif Korean title PNG matching JP town1.cpk/eventname_801.png."""
    w, h, s = 640, 96, 2
    sw, sh = w * s, h * s
    font = ImageFont.truetype(str(EVENT_TITLE_FONT), 60 * s)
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

    outer_dil = mask_bold.filter(ImageFilter.MaxFilter(19))
    shadow_a = np.array(outer_dil.filter(ImageFilter.GaussianBlur(9)), dtype=np.float32) / 255.0
    shadow_layer = np.zeros((sh, sw, 4), dtype=np.float32)
    shadow_layer[:, :, :3] = [6.0, 24.0, 12.0]
    shadow_layer[:, :, 3] = np.clip(shadow_a * 0.94, 0.0, 1.0) * 255.0
    shadow_shifted = np.zeros_like(shadow_layer)
    shadow_shifted[3:, :, :] = shadow_layer[:-3, :, :]

    rim_outer = np.array(mask_bold.filter(ImageFilter.MaxFilter(15)).filter(ImageFilter.GaussianBlur(0.8)), dtype=np.float32) / 255.0
    rim_dark = np.array(mask_bold.filter(ImageFilter.MaxFilter(11)).filter(ImageFilter.GaussianBlur(0.6)), dtype=np.float32) / 255.0

    ys = np.where(m > 0.1)[0]
    y0, y1 = int(ys.min()), int(ys.max())
    t = np.clip((np.arange(sh, dtype=np.float32)[:, None] - y0) / max(1, y1 - y0), 0.0, 1.0)
    stops = np.array([0.0, 0.22, 0.50, 0.78, 1.0], dtype=np.float32)
    cols = np.array([
        [242, 255, 198],
        [152, 252, 160],
        [ 76, 224, 146],
        [ 32, 172, 118],
        [ 14, 108,  72],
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
    fill_rgb = np.clip(grad + top_bevel[:, :, None] * 60.0 - bot_bevel[:, :, None] * 45.0, 0, 255)

    def _over(bg: np.ndarray, fg: np.ndarray) -> np.ndarray:
        fa = fg[:, :, 3:4] / 255.0
        ba = bg[:, :, 3:4] / 255.0
        oa = fa + ba * (1.0 - fa)
        safe_oa = np.where(oa > 1e-6, oa, 1.0)
        orgb = (fg[:, :, :3] * fa + bg[:, :, :3] * ba * (1.0 - fa)) / safe_oa
        return np.concatenate([orgb, oa * 255.0], axis=2)

    rim_outer_layer = np.zeros((sh, sw, 4), dtype=np.float32)
    rim_outer_layer[:, :, :3] = [145.0, 235.0, 165.0]
    rim_outer_layer[:, :, 3] = rim_outer * 220.0

    rim_dark_layer = np.zeros((sh, sw, 4), dtype=np.float32)
    rim_dark_layer[:, :, :3] = [8.0, 44.0, 18.0]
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


def build_all_custom_assets() -> dict[str, bytes]:
    assets: dict[str, bytes] = {
        FN_TITLE: render_eventname_801_ko_bytes("삐걱거리는 빛"),
    }

    # 3 genuine JP archival sprite crops
    fl_im = Image.open(io.BytesIO(_extract_png_from_cpk(JP_PACK / "111010200.cpk", "npc100001802.png"))).convert("RGBA")
    assets[FN_FLAX] = _png_bytes(np.array(fl_im.crop((116, 116, 232, 232))))

    el_im = Image.open(io.BytesIO(_extract_png_from_cpk(JP_PACK / "npc1.cpk", "npc100001900.png"))).convert("RGBA")
    assets[FN_ELSW] = _png_bytes(np.array(el_im.crop((0, 464, 116, 580))))

    ll_im = Image.open(io.BytesIO(_extract_png_from_cpk(JP_PACK / "151010504.cpk", "npc100002001.png"))).convert("RGBA")
    assets[FN_LLAM] = _png_bytes(np.array(ll_im.crop((0, 0, 58, 116))))

    # 6 clean multi-frame median-diff video pose extractions against genuine base submaps
    sm19_bgr, _ = vst.render_submap_reference(MAP_251105_CPK, JP_PACK / "map_common.cpk", target_map_id=19)
    sm11_bgr, _ = vst.render_submap_reference(MAP_251105_CPK, JP_PACK / "map_common.cpk", target_map_id=11)

    en_vid = AREA_DIR / "videos" / "en_AuxHetDHqRw.mp4"
    jp1_vid = AREA_DIR / "videos" / "jp_part1_wyhItYRpHrw.mp4"
    jp2_vid = AREA_DIR / "videos" / "jp_part2_vXw8BxYW4SU.mp4"

    def _med_crop(vpath: Path, cx: tuple[int, int], cy: tuple[int, int], ts: np.ndarray) -> np.ndarray:
        cap = cv2.VideoCapture(str(vpath))
        fps = float(cap.get(cv2.CAP_PROP_FPS) or 30.0)
        frs = []
        for t in ts:
            cap.set(cv2.CAP_PROP_POS_FRAMES, int(round(float(t) * fps)))
            ok, raw = cap.read()
            if ok:
                frs.append(raw[cy[0] : cy[1], cx[0] : cx[1]])
        cap.release()
        return np.median(np.stack(frs, axis=0), axis=0).astype(np.uint8)

    def _bg_warp(map_bgr: np.ndarray, cam_x: float, cam_y: float, vw: int, vh: int, sc: float) -> np.ndarray:
        lw = cam_x - (vw / 2.0) / sc
        tw = cam_y - (vh / 2.0) / sc
        M = np.float32([[sc, 0, -lw * sc], [0, sc, -tw * sc]])
        return cv2.warpAffine(map_bgr, M, (vw, vh), flags=cv2.INTER_AREA)

    def _cut_pose(
        med: np.ndarray,
        bg: np.ndarray,
        roi: tuple[int, int, int, int],
        sc: float,
        out_w: int,
        out_h: int,
        diff_thr: int = 22,
        largest_only: bool = True,
        min_area: int = 18,
        soft_alpha: bool = False,
        center_y: bool = False,
    ) -> bytes:
        vx0, vy0, vx1, vy1 = roi
        fc = med[vy0:vy1, vx0:vx1]
        bc = bg[vy0:vy1, vx0:vx1]
        diff = np.max(np.abs(fc.astype(np.int16) - bc.astype(np.int16)), axis=2)
        if soft_alpha:
            a = np.clip((diff.astype(np.float32) - diff_thr) / 60.0, 0.0, 1.0)
            a = cv2.GaussianBlur(a, (5, 5), 0)
            mask = (a * 255.0).astype(np.uint8)
        else:
            mask = (diff > diff_thr).astype(np.uint8) * 255
            k = cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (3, 3))
            mask = cv2.morphologyEx(mask, cv2.MORPH_CLOSE, k)
            mask = cv2.morphologyEx(mask, cv2.MORPH_OPEN, k)
            mask = _keep_cc(mask, min_area=min_area, largest_only=largest_only)
        rgba_v = np.dstack([cv2.cvtColor(fc, cv2.COLOR_BGR2RGB), mask])
        inv_sc = 1.0 / (ACTOR_SCALE * sc)
        sw = max(4, int(round(rgba_v.shape[1] * inv_sc)))
        sh = max(4, int(round(rgba_v.shape[0] * inv_sc)))
        src = cv2.resize(rgba_v, (sw, sh), interpolation=cv2.INTER_AREA)
        cell = np.zeros((out_h, out_w, 4), dtype=np.uint8)
        cw, ch = min(sw, out_w), min(sh, out_h)
        ox = (out_w - cw) // 2
        oy = (out_h - ch) // 2 if center_y else (out_h - ch - 2 if out_h > ch + 2 else (out_h - ch) // 2)
        cell[oy : oy + ch, ox : ox + cw] = src[:ch, :cw]
        return _png_bytes(cell)

    # 398100301 Darklord combat stance
    med_301 = _med_crop(en_vid, (428, 852), (0, 720), np.linspace(821.5, 828.0, 10))
    bg_301 = _bg_warp(sm19_bgr, 430.2, 735.1, 424, 720, 0.6625)
    assets[FN_DLAT] = _cut_pose(med_301, bg_301, (190, 195, 314, 285), 0.6625, 116, 116, diff_thr=22, largest_only=True)

    # 398100402 Citra kneeling beside Darklord
    med_402 = _med_crop(jp1_vid, (870, 1270), (8, 718), np.linspace(882.0, 887.0, 10))
    bg_402_dl = _med_crop(jp1_vid, (870, 1270), (8, 718), np.linspace(790.2, 791.4, 6))
    assets[FN_CTKN] = _cut_pose(med_402, bg_402_dl, (124, 274, 174, 336), 0.625, 58, 58, diff_thr=22, largest_only=True)

    # 398100802 Lightlord glowing light sphere (centered + circular radial alpha)
    med_802 = _med_crop(jp2_vid, (870, 1270), (8, 718), np.linspace(725.1, 725.5, 5))
    bg_802 = _bg_warp(sm11_bgr, 724.8, 806.4, 400, 710, 0.625)
    orb_raw = _cut_pose(med_802, bg_802, (158, 244, 230, 316), 0.625, 116, 116, diff_thr=24, soft_alpha=True, center_y=True)
    orb_im = np.array(Image.open(io.BytesIO(orb_raw)).convert("RGBA"))
    yy, xx = np.mgrid[0:116, 0:116]
    rr = np.sqrt((xx - 58.0) ** 2 + (yy - 58.0) ** 2)
    rad = np.clip((48.0 - rr) / 14.0, 0.0, 1.0)
    orb_im[:, :, 3] = np.clip(orb_im[:, :, 3].astype(np.float32) * rad, 0, 255).astype(np.uint8)
    assets[FN_LORB] = _png_bytes(orb_im)

    # 398100803 Lightlord down, kneeling, Darklord purple aura kneel
    bg_803 = _bg_warp(sm11_bgr, 724.8, 784.0, 400, 710, 0.625)
    med_803_dn = _med_crop(jp2_vid, (870, 1270), (8, 718), np.linspace(935.0, 950.0, 10))
    assets[FN_LLDN] = _cut_pose(med_803_dn, bg_803, (55, 290, 170, 360), 0.625, 116, 116, diff_thr=22, largest_only=True)

    med_803_kn = _med_crop(jp2_vid, (870, 1270), (8, 718), np.linspace(954.0, 967.0, 10))
    assets[FN_LLKN] = _cut_pose(med_803_kn, bg_803, (80, 275, 145, 355), 0.625, 58, 116, diff_thr=22, largest_only=True)

    med_803_dlsw = _med_crop(jp2_vid, (870, 1270), (8, 718), np.linspace(1016.0, 1046.0, 10))
    assets[FN_DLSW] = _cut_pose(med_803_dlsw, bg_803, (218, 260, 306, 362), 0.625, 116, 116, diff_thr=20, largest_only=True)

    med_803_dl = _med_crop(jp2_vid, (870, 1270), (8, 718), np.linspace(1052.0, 1067.0, 10))
    assets[FN_DLKN] = _cut_pose(med_803_dl, bg_803, (218, 260, 306, 362), 0.625, 116, 116, diff_thr=20, largest_only=True)

    return assets


# ---------------------------------------------------------------------------
# Dialogue & actor builders
# ---------------------------------------------------------------------------

def load_all_801_dialogues() -> dict[str, dict[str, Any]]:
    out: dict[str, dict[str, Any]] = {}
    for p in sorted(DIALOGUES_DIR.glob("801_s*_dialogues.json")):
        d = json.loads(p.read_text(encoding="utf-8"))
        scenes = d.get("scenes", {})
        it = scenes.items() if isinstance(scenes, dict) else [(str(s["scene_id"]), s) for s in scenes]
        for sid, s in it:
            out[str(sid)] = s
    return out


def _dmap(scene_json: dict[str, Any]) -> dict[str, dict[str, Any]]:
    return {str(row["row_id"]): row for row in scene_json["dialogue"]}


def _tellers(scene_json: dict[str, Any]) -> dict[int, str]:
    out: dict[int, str] = {}
    for tid_str, info in (scene_json.get("event_teller") or {}).items():
        ko = str(info["ko"]) if isinstance(info, dict) else str(info)
        out[int(tid_str)] = ko
    return out


def _say(dmap: dict[str, dict[str, Any]], row_id: str) -> dict[str, Any]:
    """Embed verified 3rd-party-reviewed Korean ko_event_text 1:1 verbatim."""
    row = dmap[row_id]
    return {
        "say": str(row["ko_event_text"]),
        "text_id": int(row_id),
    }


def _npc(
    name: str,
    event_id: int,
    npc_id: int,
    pos: tuple[int, int],
    facing: str = "down",
    visible: bool = True,
    layer: int = 2,
    size: tuple[int, int] | None = None,
    anime_setting: int = 0,
) -> dict[str, Any]:
    if size is None:
        if npc_id == NPC_CITRA:
            size = (58, 58)
        elif npc_id == NPC_FLAMELORD:
            size = (116, 116)
        else:
            size = (58, 116)
    return {
        "name": name,
        "event_id": event_id,
        "npc_id": npc_id,
        "pos": pos,
        "size": size,
        "dir": facing,
        "visible": visible,
        "scale": 186,
        "layer": layer,
        "anime_setting": anime_setting,
        "anime_pattern": 4,
        "anime_frame": 20,
    }


def _pose(
    name: str,
    event_id: int,
    image_id: int,
    size: tuple[int, int],
    pos: tuple[int, int],
    visible: bool = False,
    layer: int = 2,
    revers: int = 0,
) -> dict[str, Any]:
    return {
        "name": name,
        "event_id": event_id,
        "image_id": image_id,
        "image_x": 0,
        "image_y": 0,
        "size": size,
        "pos": pos,
        "dir": "down",  # EVENT_TYPE_OBJECT MUST keep dir=0 (Gate 1)
        "visible": visible,
        "scale": 186,
        "layer": layer,
        "revers": int(revers),
    }


def _move_map_cmd(map_id: int, tx: int, ty: int, facing: int = ebc.DIR_DOWN) -> dict[str, Any]:
    return {"raw_cmd": {"op": "move_map", "map_id": int(map_id), "x": int(tx), "y": int(ty), "dir": int(facing), "fade": 0, "unk": 0}}


def _merge_multi_chunk_scene(
    chunks: list[dict[str, Any]],
    tellers: dict[int, str],
    extra_resources: list[dict[str, Any]] | None = None,
    extra_files: dict[str, bytes] | None = None,
) -> dict[str, Any]:
    extra_resources = extra_resources or []
    extra_files = extra_files or {}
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
        dirs = sorted(directors_by_mid.get(mid, []), key=lambda d: int(d["event_id"]))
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
        "start_map": int(base_doc["start_map"]),
        "start_x": int(base_doc["start_x"]),
        "start_y": int(base_doc["start_y"]),
        "start_dir": int(base_doc["start_dir"]),
        "extra_resources": extra_resources,
        "maps": merged_maps,
        "event_text": ("\r\n".join(all_lines) + "\r\n").encode("utf-8"),
        "event_teller": tel_bytes,
        "extra_files": extra_files,
    }


# ---------------------------------------------------------------------------
# 1. Scene 398100101 — 무너지는 단결 [151010500.cpk sm11, 25x40]
# ---------------------------------------------------------------------------

def build_398100101(scene_json: dict[str, Any], assets: dict[str, bytes]) -> dict[str, Any]:
    dmap = _dmap(scene_json)
    return {
        "version": ebc.DEFAULT_VERSION,
        "map_id": 11,
        "base_map_cpk": MAP_251105_CPK,
        "start_tile": (12, 13),
        "start_dir": "down",
        "camera": {"pos": (723, 794)},
        "bgm": "la303_dungeon_cave1.acb",  # 400303 (corr 0.956)
        "bgm_fade": 60,
        "fade_in": {"rgb": (0, 0, 0), "speed": 2, "layer": 3, "hold": 20},
        "fade_out": {"rgb": (0, 0, 0), "speed": 2, "layer": 3, "hold": 40},
        "letterbox": False,
        "tellers": _tellers(scene_json),
        "extra_resources": [{"id": 30001, "name": FN_TITLE}],
        "extra_files": {FN_TITLE: assets[FN_TITLE]},
        "actors": [
            # Lightlord examines left bookshelf at (460, 408), walks right to center (638, 408)
            _npc("lightlord", 200001, NPC_LIGHTLORD, (460, 408), "up", visible=True),
            # 4 Veritas enter from south (dy >= +500 offscreen -> cam_y=794 + 506 = 1300)
            _npc("flamelord", 200002, NPC_FLAMELORD, (610, 1300), "up", visible=True),
            _npc("heavenlord", 200003, NPC_HEAVENLORD, (610, 1360), "up", visible=True),
            _npc("waterlord", 200004, NPC_WATERLORD, (717, 1360), "up", visible=True),
            _npc("earthlord", 200005, NPC_EARTHLORD, (669, 1420), "up", visible=True),
        ],
        "steps": [
            # t=0.5..6.0s: Lightlord examines bookshelf, title banner '삐걱거리는 빛' plays as she walks right to (638, 408)
            {"wait": 120},
            {
                "parallel": [
                    {"event_title": FN_TITLE, "frames": 150},
                    {"wait": 45},
                    {"move": "lightlord", "to_pos": (638, 408), "speed": 11},
                ]
            },
            {"dir": "lightlord", "facing": "up", "sync": True},
            {"wait": 45},
            # t=7.5..9.2s: Flamelord, Heavenlord, Waterlord, Earthlord walk in from south
            {
                "parallel": [
                    {"move": "flamelord", "to_pos": (610, 584), "speed": 32},
                    {"wait": 14},
                    {"move": "heavenlord", "to_pos": (610, 644), "speed": 32},
                    {"move": "waterlord", "to_pos": (717, 644), "speed": 32},
                    {"wait": 14},
                    {"move": "earthlord", "to_pos": (669, 703), "speed": 32},
                ]
            },
            {"letterbox": True},
            {"wait": 10},
            _say(dmap, "210001"),  # Flamelord
            {"wait": 16},
            # d2 (16.2s): Lightlord turns down toward the others
            {"dir": "lightlord", "facing": "down", "sync": True},
            {"wait": 10},
            _say(dmap, "210002"),
            {"wait": 16},
            _say(dmap, "210003"),
            {"wait": 16},
            _say(dmap, "210004"),
            {"wait": 16},
            _say(dmap, "210005"),
            {"wait": 16},
            # d6 (41.8s): Earthlord turns down casually
            {"dir": "earthlord", "facing": "down", "sync": True},
            _say(dmap, "210006"),
            {"wait": 12},
            # g6->7 (46.0..46.3s): Earthlord lightbulb 'idea' emote!
            {"emote": "earthlord", "kind": "idea", "frames": 60, "offset_x": 0, "offset_y": -10},
            {"wait": 12},
            # d7 (47.3s): Earthlord turns up, others turn down toward Earthlord
            {"dir": "earthlord", "facing": "up", "sync": True},
            {
                "parallel": [
                    {"dir": "flamelord", "facing": "down"},
                    {"dir": "heavenlord", "facing": "down"},
                    {"dir": "waterlord", "facing": "down"},
                    _say(dmap, "210007"),
                ]
            },
            {"wait": 16},
            _say(dmap, "210008"),
            {"wait": 16},
            _say(dmap, "210009"),
            {"wait": 16},
            _say(dmap, "210010"),
            {"wait": 16},
            _say(dmap, "210011"),
            {"wait": 16},
            _say(dmap, "210012"),
            {"wait": 16},
            _say(dmap, "210013"),
            {"wait": 16},
            _say(dmap, "210014"),
            {"wait": 16},
            # d15 (103.4s): Earthlord turns down smugly
            {"dir": "earthlord", "facing": "down", "sync": True},
            _say(dmap, "210015"),
            {"wait": 16},
            _say(dmap, "210016"),
            {"wait": 14},
            # g16->17 (116.5s): Lightlord steps half-tile forward (408->436), others turn up toward Lightlord
            {"move": "lightlord", "to_pos": (638, 436), "speed": 12},
            {
                "parallel": [
                    {"dir": "flamelord", "facing": "up"},
                    {"dir": "heavenlord", "facing": "up"},
                    {"dir": "earthlord", "facing": "up"},
                    {"dir": "waterlord", "facing": "up"},
                ]
            },
            {"wait": 8},
            _say(dmap, "210017"),
            {"wait": 16},
            _say(dmap, "210018"),
            {"wait": 16},
            _say(dmap, "210019"),
            {"wait": 16},
            # d20 (140.5s): Lightlord turns away (up)
            {"dir": "lightlord", "facing": "up", "sync": True},
            _say(dmap, "210020"),
            {"wait": 16},
            # d21 (145.1s): Lightlord turns back down
            {"dir": "lightlord", "facing": "down", "sync": True},
            _say(dmap, "210021"),
            {"wait": 16},
            # d22 (151.5s): Waterlord & Flamelord glance down
            {
                "parallel": [
                    {"dir": "flamelord", "facing": "down"},
                    {"dir": "waterlord", "facing": "down"},
                    _say(dmap, "210022"),
                ]
            },
            {"wait": 16},
            # d23 (159.3s): Heavenlord turns right toward Waterlord
            {"dir": "heavenlord", "facing": "right", "sync": True},
            _say(dmap, "210023"),
            {"wait": 16},
            # d24 (165.9s): Lightlord turns back up silently
            {"dir": "lightlord", "facing": "up", "sync": True},
            _say(dmap, "210024"),
            {"wait": 16},
            {"letterbox": False},
            {"bgm_fadeout": 60},
        ],
    }


# ---------------------------------------------------------------------------
# 2. Scene 398100102 — 시트라의 번뇌 [121020100.cpk sm28, 50x36]
# ---------------------------------------------------------------------------

def build_398100102(scene_json: dict[str, Any]) -> dict[str, Any]:
    dmap = _dmap(scene_json)
    return {
        "version": ebc.DEFAULT_VERSION,
        "map_id": 28,
        "base_map_cpk": MAP_222101_CPK,
        "start_tile": (21, 25),
        "start_dir": "left",
        "camera": {"pos": (1241, 1487)},  # pans north to (1241, 1339) with Citra at g7->8
        "bgm": "la106_event_bonds.acb",  # 400106 (corr 0.928)
        "bgm_fade": 60,
        "fade_in": {"rgb": (0, 0, 0), "speed": 2, "layer": 3, "hold": 20},
        "fade_out": {"rgb": (0, 0, 0), "speed": 2, "layer": 3, "hold": 40},
        "letterbox": True,
        "tellers": _tellers(scene_json),
        "actors": [
            _npc("citra", 200001, NPC_CITRA, (1224, 1393), "left", visible=True),
        ],
        "steps": [
            {"wait": 30},
            _say(dmap, "210001"),
            {"wait": 16},
            _say(dmap, "210002"),
            {"wait": 16},
            # g2->3 (184.1s): Citra turns up
            {"dir": "citra", "facing": "up", "sync": True},
            {"wait": 12},
            _say(dmap, "210003"),
            {"wait": 16},
            _say(dmap, "210004"),
            {"wait": 16},
            # g4->5 (201.3s): Citra turns left
            {"dir": "citra", "facing": "left", "sync": True},
            {"wait": 12},
            _say(dmap, "210005"),
            {"wait": 16},
            _say(dmap, "210006"),
            {"wait": 16},
            _say(dmap, "210007"),
            {"wait": 24},
            # g7->8 (218.6..221.1s): Citra walks north (1393->1247) as camera pans (1487->1339)
            {"dir": "citra", "facing": "up", "sync": True},
            {"wait": 12},
            {
                "parallel": [
                    {"move": "citra", "to_pos": (1226, 1247), "speed": 12},
                    {"camera": {"to_pos": (1241, 1339), "speed": 12}},
                ]
            },
            {"wait": 16},
            _say(dmap, "210008"),
            {"wait": 16},
            # g8->9 (227.7s): Citra turns left
            {"dir": "citra", "facing": "left", "sync": True},
            {"wait": 12},
            _say(dmap, "210009"),
            {"wait": 16},
            _say(dmap, "210010"),
            {"wait": 24},
            {"bgm_fadeout": 60},
        ],
    }


# ---------------------------------------------------------------------------
# 3. Scene 398100301 — 불러낸 마음 [151010500.cpk sm19, 15x45]
# ---------------------------------------------------------------------------

def build_398100301(scene_json: dict[str, Any], assets: dict[str, bytes]) -> dict[str, Any]:
    dmap = _dmap(scene_json)
    return {
        "version": ebc.DEFAULT_VERSION,
        "map_id": 19,
        "base_map_cpk": MAP_251105_CPK,
        "start_tile": (7, 10),
        "start_dir": "up",
        "camera": {"pos": (430, 619)},  # pans south to (430, 735) at g18->19
        "bgm": "la310_dungeon_bog1.acb",  # 400310 (corr 0.928)
        "bgm_fade": 60,
        "fade_in": {"rgb": (0, 0, 0), "speed": 2, "layer": 3, "hold": 20},
        "fade_out": {"rgb": (0, 0, 0), "speed": 2, "layer": 3, "hold": 40},
        "letterbox": False,
        "tellers": _tellers(scene_json),
        "extra_resources": [
            {"id": 30001, "name": FN_ELSW},
            {"id": 30002, "name": FN_FLAX},
            {"id": 30003, "name": FN_DLAT},
        ],
        "extra_files": {
            FN_ELSW: assets[FN_ELSW],
            FN_FLAX: assets[FN_FLAX],
            FN_DLAT: assets[FN_DLAT],
        },
        "actors": [
            _npc("citra", 200001, NPC_CITRA, (199, 408), "up", visible=True),
            # Darklord Vision appears during white flash at g10->11 (711.2s)
            _npc("darklord", 200002, NPC_DARKLORD, (389, 418), "down", visible=False),
            # Earthlord & Flamelord enter from south offscreen (cam_y=735 + 505 = 1240)
            _npc("earthlord", 200003, NPC_EARTHLORD, (346, 1240), "up", visible=True),
            _npc("flamelord", 200004, NPC_FLAMELORD, (406, 1240), "up", visible=True),
            # Combat weapon poses (d24..d29)
            _pose("earthlord_swd", 200005, 30001, (116, 116), (113, 346), visible=False),
            _pose("flamelord_axe", 200006, 30002, (116, 116), (110, 405), visible=False),
            _pose("darklord_atk", 200007, 30003, (116, 116), (383, 409), visible=False),
        ],
        "steps": [
            # Pre-dialogue (634.4..638.8s): Citra examines left shelf, steps down & walks right to center
            {"wait": 110},
            {"move": "citra", "to_pos": (199, 438), "speed": 12},
            {"move": "citra", "to_pos": (392, 438), "speed": 20},
            {"dir": "citra", "facing": "up", "sync": True},
            {"letterbox": True},
            {"wait": 10},
            _say(dmap, "210001"),
            {"wait": 10},
            # g1->2 (642..645.5s): Citra walks up to north shelf (263), pauses, walks back down to (380)
            {"move": "citra", "to_pos": (392, 263), "speed": 26},
            {"wait": 110},
            {"move": "citra", "to_pos": (392, 380), "speed": 26},
            {"dir": "citra", "facing": "down", "sync": True},
            {"wait": 10},
            _say(dmap, "210002"),
            {"wait": 14},
            _say(dmap, "210003"),
            {"wait": 14},
            _say(dmap, "210004"),
            {"wait": 14},
            _say(dmap, "210005"),
            {"wait": 14},
            _say(dmap, "210006"),
            {"wait": 14},
            _say(dmap, "210007"),
            {"wait": 14},
            _say(dmap, "210008"),
            # g8->9 (689.2..691.5s): Citra walks down to (392, 616) and turns up to summon
            {"move": "citra", "to_pos": (392, 616), "speed": 24},
            {"dir": "citra", "facing": "up", "sync": True},
            {"wait": 10},
            _say(dmap, "210009"),
            {"wait": 14},
            _say(dmap, "210010"),
            {"wait": 24},
            # g10->11 (711.0..711.6s): WHITE FLASH summoning Darklord Vision!
            {"se": 101},
            {"flash": (255, 255, 255), "speed": 10, "count": 1, "sync": False},
            {"fade": "out", "rgb": (255, 255, 255), "speed": 6, "layer": 3, "hold": 8},
            {"show": "darklord", "sync": True},
            {"fade": "in", "rgb": (255, 255, 255), "speed": 6, "layer": 3, "hold": 0},
            {"wait": 30},
            # 714.5..715.8s: Citra exclamation '!' emote
            {"emote": "citra", "kind": "exclamation", "frames": 60, "offset_x": 0, "offset_y": -10},
            {"wait": 8},
            _say(dmap, "210011"),
            {"wait": 10},
            # g11->12 (719.0s): Citra steps closer up to (392, 589)
            {"move": "citra", "to_pos": (392, 589), "speed": 12},
            {"wait": 8},
            _say(dmap, "210012"),
            {"wait": 14},
            _say(dmap, "210013"),
            {"wait": 12},
            # g13->14 (728.3..729.7s): Citra question '?' emote
            {"emote": "citra", "kind": "question", "frames": 60, "offset_x": 0, "offset_y": -10},
            {"wait": 8},
            _say(dmap, "210014"),
            {"wait": 14},
            _say(dmap, "210015"),
            {"wait": 12},
            # g15->16 (737.0s): Citra backs down a half-tile to (392, 616)
            {"move": "citra", "to_pos": (392, 616), "speed": 12, "face_dir": False},
            {"wait": 8},
            _say(dmap, "210016"),
            {"wait": 14},
            _say(dmap, "210017"),
            {"wait": 14},
            # d18 (748.3s): Flamelord calls out from offscreen south; Citra turns down
            {"dir": "citra", "facing": "down", "sync": True},
            _say(dmap, "210018"),
            {"wait": 8},
            # g18->19 (751.9..757.5s): Citra '!' emote -> camera pans south (619->735) -> Earthlord & Flamelord walk up!
            {"emote": "citra", "kind": "exclamation", "frames": 48, "offset_x": 0, "offset_y": -10},
            {"camera": {"to_pos": (430, 735), "speed": 24}},
            {
                "parallel": [
                    {"move": "earthlord", "to_pos": (346, 644), "speed": 30},
                    {"move": "flamelord", "to_pos": (406, 643), "speed": 30},
                ]
            },
            {"wait": 10},
            _say(dmap, "210019"),
            {"wait": 14},
            _say(dmap, "210020"),
            {"wait": 12},
            # d21 (768.6s): Flamelord steps slightly forward (643->614)
            {"move": "flamelord", "to_pos": (406, 614), "speed": 14},
            _say(dmap, "210021"),
            {"wait": 10},
            # g21->22 (774.1..775.1s): Citra 'sweat' drop emote
            {"emote": "citra", "kind": "sweat", "frames": 60, "offset_x": 0, "offset_y": -10},
            {"wait": 8},
            _say(dmap, "210022"),
            {"wait": 12},
            # g22->23: Earthlord steps slightly forward (644->619)
            {"move": "earthlord", "to_pos": (347, 619), "speed": 12},
            _say(dmap, "210023"),
            {"wait": 12},
            # g23->24 (786..788s): Earthlord moves up-left to (155, 390) & draws sword stance! Citra turns left
            {
                "parallel": [
                    {"move": "earthlord", "to_pos": (155, 420), "speed": 28},
                    {"wait": 24},
                    {"dir": "citra", "facing": "left"},
                ]
            },
            {"swap_pose": ("earthlord", "earthlord_swd")},
            {"wait": 12},
            _say(dmap, "210024"),
            {"wait": 14},
            # d25 (797.5s): Citra glances down at Flamelord
            {"dir": "citra", "facing": "down", "sync": True},
            _say(dmap, "210025"),
            {"wait": 12},
            # g25->26 (803..806s): Flamelord moves up-left & draws huge flaming axe! Darklord turns left, Citra steps left to (362, 611)
            {
                "parallel": [
                    {"move": "flamelord", "to_pos": (142, 420), "speed": 28},
                    {"wait": 18},
                    {"dir": "citra", "facing": "left"},
                    {"dir": "darklord", "facing": "left"},
                ]
            },
            {"swap_pose": ("flamelord", "flamelord_axe")},
            {"move": "citra", "to_pos": (362, 611), "speed": 12},
            {"wait": 10},
            _say(dmap, "210026"),
            {"wait": 14},
            _say(dmap, "210027"),
            {"wait": 12},
            # g27->28 (819.7s): Darklord snaps into combat greatsword stance! Citra turns up in shock
            {"swap_pose": ("darklord", "darklord_atk")},
            {"dir": "citra", "facing": "up", "sync": True},
            {"wait": 10},
            _say(dmap, "210028"),
            {"wait": 14},
            _say(dmap, "210029"),
            {"wait": 18},
            {"letterbox": False},
            {"bgm_fadeout": 60},
        ],
    }


# ---------------------------------------------------------------------------
# 4. Scene 398100302 — 대역 [151010500.cpk sm19 -> sm14 -> sm19]
# ---------------------------------------------------------------------------

def build_398100302(scene_json: dict[str, Any]) -> dict[str, Any]:
    dmap = _dmap(scene_json)
    tellers = _tellers(scene_json)

    # Part 1: sm19 (d1..d11, 831.1..897.8s)
    part1_spec = {
        "version": ebc.DEFAULT_VERSION,
        "map_id": 19,
        "base_map_cpk": MAP_251105_CPK,
        "start_tile": (7, 10),
        "start_dir": "down",
        "camera": {"pos": (430, 619)},
        "bgm": "la301_dungeon_temple1.acb",  # 400301 (corr 0.922)
        "bgm_fade": 60,
        "fade_in": {"rgb": (0, 0, 0), "speed": 2, "layer": 3, "hold": 20},
        "fade_out": False,  # manual fade-out before move_map -> sm14
        "letterbox": True,
        "actors": [
            _npc("citra", 200002, NPC_CITRA, (415, 448), "down", visible=True),
            _npc("darklord", 200003, NPC_DARKLORD, (352, 358), "down", visible=True),
            _npc("flamelord", 200004, NPC_FLAMELORD, (267, 527), "up", visible=True),
            _npc("earthlord", 200005, NPC_EARTHLORD, (409, 516), "up", visible=True),
        ],
        "steps": [
            {"wait": 12},
            _say(dmap, "210001"),
            {"wait": 10},
            # g1->2 (839.2..840.6s): Flamelord 'smile' laugh emote!
            {"emote": "flamelord", "kind": "smile", "frames": 60, "offset_x": 0, "offset_y": -10},
            {"wait": 8},
            _say(dmap, "210002"),
            {"wait": 14},
            _say(dmap, "210003"),
            {"wait": 14},
            # d4 (852.0s): Citra turns left toward Darklord
            {"dir": "citra", "facing": "left", "sync": True},
            _say(dmap, "210004"),
            {"wait": 12},
            # g4->5: Earthlord steps slightly closer (516->486)
            {"move": "earthlord", "to_pos": (409, 486), "speed": 12},
            _say(dmap, "210005"),
            {"wait": 14},
            _say(dmap, "210006"),
            {"wait": 12},
            # g6->7: Flamelord steps slightly closer (527->497)
            {"move": "flamelord", "to_pos": (267, 497), "speed": 12},
            _say(dmap, "210007"),
            {"wait": 10},
            # g7->8 (874.1..875.8s): Citra '!' emote, steps down-left to (385, 477)
            {"emote": "citra", "kind": "exclamation", "frames": 60, "offset_x": 0, "offset_y": -10},
            {"move": "citra", "to_pos": (385, 477), "speed": 18},
            {"dir": "citra", "facing": "down", "sync": True},
            _say(dmap, "210008"),
            {"wait": 10},
            # g8->9 (878.9..879.9s): Citra rushes down pushing Flamelord & Earthlord south!
            {
                "parallel": [
                    {"move": "citra", "to_pos": (385, 566), "speed": 20},
                    {"move": "flamelord", "to_pos": (267, 557), "speed": 18},
                    {"move": "earthlord", "to_pos": (409, 545), "speed": 18},
                ]
            },
            {"dir": "citra", "facing": "down", "sync": True},
            _say(dmap, "210009"),
            {"wait": 14},
            _say(dmap, "210010"),
            {"wait": 10},
            # g10->11 (891..894.5s): Citra pushes both offscreen south!
            {
                "parallel": [
                    {"move": "flamelord", "to_pos": (267, 1140), "speed": 30},
                    {"move": "earthlord", "to_pos": (409, 1140), "speed": 30},
                    {"move": "citra", "to_pos": (385, 650), "speed": 20},
                ]
            },
            {"hide": "flamelord"},
            {"hide": "earthlord", "sync": True},
            # d11 (894.8s): Door slam '쾅!' (SE + brief shake!)
            # JP d11 uses the System-bank door slam, not SE 211 (Ramuh summon).
            {"system_se": 15},
            {"shake": {"power": 4, "speed": 4, "duration": 1}},
            {"wait": 12},
            {"shake": "stop"},
            _say(dmap, "210011"),
            {"wait": 4},
            {"letterbox": False},
            {"fade": "out", "rgb": (0, 0, 0), "speed": 4, "layer": 3, "hold": 10},
            _move_map_cmd(14, 8, 15, ebc.DIR_UP),
        ],
    }

    # Part 2: sm14 hallway outside study door (d12..d14, 899.0..916.5s)
    part2_spec = {
        "version": ebc.DEFAULT_VERSION,
        "map_id": 14,
        "base_map_cpk": MAP_251105_CPK,
        "start_tile": (8, 15),
        "start_dir": "up",
        "camera": {"pos": (488, 909)},
        "fade_in": {"rgb": (0, 0, 0), "speed": 4, "layer": 3, "hold": 8},
        "fade_out": False,  # manual fade-out + set_switch -> move_map(19)
        "letterbox": True,
        "actors": [
            _npc("flamelord_h", 200001, NPC_FLAMELORD, (346, 758), "up", visible=True),
            _npc("earthlord_h", 200002, NPC_EARTHLORD, (492, 759), "up", visible=True),
        ],
        "steps": [
            {"wait": 8},
            _say(dmap, "210012"),
            {"wait": 14},
            # d13 (904.6s): Earthlord turns left toward Flamelord
            {"dir": "earthlord_h", "facing": "left", "sync": True},
            _say(dmap, "210013"),
            {"wait": 14},
            _say(dmap, "210014"),
            {"wait": 6},
            {"letterbox": False},
            {"fade": "out", "rgb": (0, 0, 0), "speed": 4, "layer": 3, "hold": 10},
            {"raw_cmd": {"op": "set_switch", "switch_id": SWITCH_302, "enable": 1}},
            _move_map_cmd(19, 7, 10, ebc.DIR_DOWN),
        ],
    }

    # Part 3: sm19 return (d15..d23, 917.5..979.4s)
    part3_spec = {
        "version": ebc.DEFAULT_VERSION,
        "map_id": 19,
        "base_map_cpk": MAP_251105_CPK,
        "start_tile": (7, 10),
        "start_dir": "down",
        "camera": {"pos": (430, 619)},  # pans to (376, 562) at g22->23
        "fade_in": {"rgb": (0, 0, 0), "speed": 4, "layer": 3, "hold": 8},
        "fade_out": {"rgb": (0, 0, 0), "speed": 2, "layer": 3, "hold": 40},
        "letterbox": True,
        "actors": [
            _npc("citra", 200002, NPC_CITRA, (406, 527), "down", visible=True),
            _npc("darklord", 200003, NPC_DARKLORD, (352, 358), "down", visible=True),
            _npc("flamelord", 200004, NPC_FLAMELORD, (267, 1140), "up", visible=False),
            _npc("earthlord", 200005, NPC_EARTHLORD, (409, 1140), "up", visible=False),
        ],
        "steps": [
            {"wait": 8},
            _say(dmap, "210015"),
            {"wait": 12},
            # g15->16 (922.8..923.5s): Citra walks left to (346, 527) and turns up toward Darklord
            {"move": "citra", "to_pos": (346, 527), "speed": 16},
            {"dir": "citra", "facing": "up", "sync": True},
            {"wait": 10},
            _say(dmap, "210016"),
            {"wait": 14},
            _say(dmap, "210017"),
            {"wait": 14},
            # d18 (939.0s): Citra turns down thoughtfully
            {"dir": "citra", "facing": "down", "sync": True},
            _say(dmap, "210018"),
            {"wait": 14},
            _say(dmap, "210019"),
            {"wait": 14},
            _say(dmap, "210020"),
            {"wait": 14},
            # d21 (961.2s): Citra turns back up toward Darklord
            {"dir": "citra", "facing": "up", "sync": True},
            _say(dmap, "210021"),
            {"wait": 14},
            _say(dmap, "210022"),
            # g22->23 (973.0..975.0s): Camera pans smoothly up-left (430,619)->(376,562) onto Darklord & Citra
            {"camera": {"to_pos": (376, 562), "speed": 24}},
            {"wait": 14},
            _say(dmap, "210023"),
            {"wait": 16},
            {"bgm_fadeout": 60},
            {"raw_cmd": {"op": "set_switch", "switch_id": SWITCH_302, "enable": 0}},
        ],
    }

    return _merge_multi_chunk_scene(
        [
            {"spec": part1_spec, "director_eid": 200001, "switch": (SWITCH_302, 0), "strip_end_scene": True},
            {"spec": part2_spec, "director_eid": 200000, "switch": (SWITCH_302, 0), "strip_end_scene": True},
            {"spec": part3_spec, "director_eid": 200000, "switch": (SWITCH_302, 1), "strip_end_scene": False},
        ],
        tellers=tellers,
    )


# ---------------------------------------------------------------------------
# 5. Scene 398100402 — 답 없는 물음 [151010500.cpk sm19, 15x45]
# ---------------------------------------------------------------------------

def build_398100402(scene_json: dict[str, Any], assets: dict[str, bytes]) -> dict[str, Any]:
    dmap = _dmap(scene_json)
    return {
        "version": ebc.DEFAULT_VERSION,
        "map_id": 19,
        "base_map_cpk": MAP_251105_CPK,
        "start_tile": (7, 10),
        "start_dir": "down",
        "camera": {"pos": (435, 606)},
        "bgm": "la303_dungeon_cave1.acb",  # 400303 (corr 0.965)
        "bgm_fade": 60,
        "fade_in": {"rgb": (0, 0, 0), "speed": 2, "layer": 3, "hold": 20},
        "fade_out": {"rgb": (0, 0, 0), "speed": 2, "layer": 3, "hold": 40},
        "letterbox": False,
        "tellers": _tellers(scene_json),
        "extra_resources": [{"id": 30001, "name": FN_CTKN}],
        "extra_files": {FN_CTKN: assets[FN_CTKN]},
        "actors": [
            _npc("darklord", 200001, NPC_DARKLORD, (234, 349), "down", visible=True),
            # Citra enters from south offscreen (cam_y=606 + 504 = 1110)
            _npc("citra", 200002, NPC_CITRA, (378, 1110), "up", visible=True),
            # Citra kneeling beside Darklord at d17..d18
            _pose("citra_kneel", 200003, 30001, (58, 58), (301, 472), visible=False),
        ],
        "steps": [
            # Pre-dialogue (788..793s): pause, then Citra walks in from south to (378, 581)
            {"wait": 65},
            {"move": "citra", "to_pos": (378, 581), "speed": 22},
            {"letterbox": True},
            {"wait": 10},
            _say(dmap, "210001"),
            {"wait": 10},
            # g1->2 (799..800.3s): Citra walks up to (378, 464) and turns left toward Darklord
            {"move": "citra", "to_pos": (378, 464), "speed": 20},
            {"dir": "citra", "facing": "left", "sync": True},
            {"wait": 10},
            _say(dmap, "210002"),
            {"wait": 14},
            # g2->3 (807.3s): Citra glances down briefly then back left at d3
            {"dir": "citra", "facing": "down", "sync": True},
            {"wait": 24},
            {"dir": "citra", "facing": "left", "sync": True},
            {"wait": 8},
            _say(dmap, "210003"),
            {"wait": 14},
            _say(dmap, "210004"),
            {"wait": 12},
            # g4->5 (820.5..822.5s): Citra 'silence' (...) emote!
            {"emote": "citra", "kind": "silence", "frames": 80, "offset_x": 0, "offset_y": -10},
            {"wait": 10},
            _say(dmap, "210005"),
            {"wait": 14},
            # d6 (827.0s): Citra turns down
            {"dir": "citra", "facing": "down", "sync": True},
            _say(dmap, "210006"),
            {"wait": 14},
            _say(dmap, "210007"),
            {"wait": 14},
            _say(dmap, "210008"),
            {"wait": 14},
            _say(dmap, "210009"),
            {"wait": 14},
            # d10 (849.3s): Citra turns right
            {"dir": "citra", "facing": "right", "sync": True},
            _say(dmap, "210010"),
            {"wait": 14},
            _say(dmap, "210011"),
            {"wait": 14},
            _say(dmap, "210012"),
            {"wait": 14},
            _say(dmap, "210013"),
            {"wait": 14},
            _say(dmap, "210014"),
            {"wait": 14},
            # g14->15 (869.6s): Citra turns back left
            {"dir": "citra", "facing": "left", "sync": True},
            {"wait": 10},
            _say(dmap, "210015"),
            {"wait": 14},
            _say(dmap, "210016"),
            {"wait": 12},
            # g16->17 (879..881s): Citra walks left to (296, 464) beside Darklord & drops to her knees!
            {"move": "citra", "to_pos": (296, 464), "speed": 12},
            {"wait": 10},
            {"swap_pose": ("citra", "citra_kneel")},
            {"wait": 12},
            _say(dmap, "210017"),
            {"wait": 14},
            _say(dmap, "210018"),
            {"wait": 18},
            {"letterbox": False},
            {"bgm_fadeout": 60},
        ],
    }


# ---------------------------------------------------------------------------
# 6. Scene 398100501 — 납치된 두 사람 (1/2) [121020100.cpk sm28, 50x36]
# ---------------------------------------------------------------------------

def build_398100501(scene_json: dict[str, Any]) -> dict[str, Any]:
    dmap = _dmap(scene_json)
    return {
        "version": ebc.DEFAULT_VERSION,
        "map_id": 28,
        "base_map_cpk": MAP_222101_CPK,
        "start_tile": (25, 16),
        "start_dir": "left",
        "camera": {"pos": (1507, 949)},  # cam_world top-left [1187.2, 380.8] + [320, 568]
        "bgm": "la206_town_bord1.acb",  # 400206 (corr 0.942)
        "bgm_fade": 60,
        "fade_in": {"rgb": (0, 0, 0), "speed": 2, "layer": 3, "hold": 20},
        "fade_out": False,  # manual fade-out while Citra walks south offscreen
        "letterbox": False,
        "tellers": _tellers(scene_json),
        "actors": [
            _npc("citra", 200001, NPC_CITRA, (1450, 813), "left", visible=True),
        ],
        "steps": [
            # Pre-dialogue (1075.6..1084s): Citra stands 2s, then paces right -> left -> back to center (1450, 813)
            {"wait": 110},
            {"move": "citra", "to_pos": (1566, 813), "speed": 20},
            {"wait": 36},
            {"move": "citra", "to_pos": (1334, 813), "speed": 20},
            {"wait": 36},
            {"move": "citra", "to_pos": (1450, 813), "speed": 20},
            {"wait": 24},
            {"letterbox": True},
            {"wait": 10},
            _say(dmap, "210001"),
            {"wait": 12},
            # g1->2 (1090.4..1091.6s): Citra flustered 'panic_sweat' emote!
            {"emote": "citra", "kind": "panic_sweat", "frames": 60, "offset_x": 0, "offset_y": -10},
            {"wait": 10},
            _say(dmap, "210002"),
            {"wait": 14},
            # d3 (1097.9s): Citra turns down
            {"dir": "citra", "facing": "down", "sync": True},
            _say(dmap, "210003"),
            {"wait": 10},
            # d4 (1102.5..1106.5s): Citra steps half-tile down (813->842) mid-dialogue
            {
                "parallel": [
                    _say(dmap, "210004"),
                    {"wait": 50},
                    {"move": "citra", "to_pos": (1450, 842), "speed": 12},
                ]
            },
            {"wait": 10},
            _say(dmap, "210005"),
            {"letterbox": False},
            # Post-dialogue (1111.5..1116.2s): Citra walks left to (1277, 842) then south offscreen as fade-out runs
            {"move": "citra", "to_pos": (1277, 842), "speed": 24},
            {
                "parallel": [
                    {"move": "citra", "to_pos": (1277, 1450), "speed": 22},
                    {"wait": 60},
                    {"bgm_fadeout": 60},
                    # Keep the deck covered until the parallel walk finishes and change_scene runs.
                    # JP 1116.4..1118.9 stays black. A 40-frame hold exposes the old map again.
                    {"fade": "out", "rgb": (0, 0, 0), "speed": 2, "layer": 3, "hold": 150},
                ]
            },
            {"hide": "citra", "sync": True},
        ],
    }


# ---------------------------------------------------------------------------
# 7. Scene 398100701 — 동료들의 의심 [151010500.cpk sm19, 15x45]
# ---------------------------------------------------------------------------

def build_398100701(scene_json: dict[str, Any]) -> dict[str, Any]:
    dmap = _dmap(scene_json)
    return {
        "version": ebc.DEFAULT_VERSION,
        "map_id": 19,
        "base_map_cpk": MAP_251105_CPK,
        "start_tile": (7, 10),
        "start_dir": "down",
        "camera": {"pos": (435, 605)},  # pans south to (435, 722) at g3->4
        "bgm": "la205_town_desertedmetropolis1.acb",  # 400205 -> silence at d12 -> 400306 at d16
        "bgm_fade": 60,
        "fade_in": {"rgb": (0, 0, 0), "speed": 2, "layer": 3, "hold": 20},
        "fade_out": {"rgb": (0, 0, 0), "speed": 2, "layer": 3, "hold": 40},
        "letterbox": False,
        "tellers": _tellers(scene_json),
        "actors": [
            _npc("darklord", 200001, NPC_DARKLORD, (234, 349), "down", visible=True),
            # Citra enters from south offscreen (cam_y=605 + 505 = 1110)
            _npc("citra", 200002, NPC_CITRA, (378, 1110), "up", visible=True),
            # 4 Veritas enter from south after camera pans to cam_y=722 (spawn at y=1240 >= 722+470)
            _npc("flamelord", 200003, NPC_FLAMELORD, (318, 1240), "up", visible=True),
            _npc("heavenlord", 200004, NPC_HEAVENLORD, (290, 1298), "up", visible=True),
            _npc("waterlord", 200005, NPC_WATERLORD, (378, 1298), "up", visible=True),
            _npc("earthlord", 200006, NPC_EARTHLORD, (464, 1298), "up", visible=True),
        ],
        "steps": [
            # Pre-dialogue (3033..3043.8s): quiet pause, then Citra walks in slowly from south to (378, 579)
            {"wait": 120},
            {"move": "citra", "to_pos": (378, 579), "speed": 14},
            {"letterbox": True},
            {"wait": 10},
            _say(dmap, "210001"),
            {"wait": 10},
            # g1->2 (3049.8..3051.8s): Citra walks up to (378, 464) and turns left toward Darklord
            {"move": "citra", "to_pos": (378, 464), "speed": 14},
            {"dir": "citra", "facing": "left", "sync": True},
            {"wait": 10},
            _say(dmap, "210002"),
            {"wait": 14},
            # d3 (3057.5s): Flamelord calls out; Citra turns down
            {"dir": "citra", "facing": "down", "sync": True},
            _say(dmap, "210003"),
            # g3->4 (3062.5..3066.5s): Camera pans south (605->722) & 4 Veritas walk up into formation!
            {"camera": {"to_pos": (435, 722), "speed": 24}},
            {
                "parallel": [
                    {"move": "flamelord", "to_pos": (318, 522), "speed": 32},
                    {"wait": 10},
                    {"move": "heavenlord", "to_pos": (290, 578), "speed": 32},
                    {"move": "waterlord", "to_pos": (378, 581), "speed": 32},
                    {"move": "earthlord", "to_pos": (464, 581), "speed": 32},
                ]
            },
            {"wait": 10},
            _say(dmap, "210004"),
            {"wait": 14},
            _say(dmap, "210005"),
            {"wait": 14},
            # d6 (3077.6s): Earthlord glances down skeptically
            {"dir": "earthlord", "facing": "down", "sync": True},
            _say(dmap, "210006"),
            {"wait": 14},
            _say(dmap, "210007"),
            {"wait": 14},
            _say(dmap, "210008"),
            {"wait": 14},
            # d9 (3091.5s): Earthlord turns back up
            {"dir": "earthlord", "facing": "up", "sync": True},
            _say(dmap, "210009"),
            {"wait": 12},
            # g9->10 (3097.0s): Citra steps slightly back/up (464->435)
            {"move": "citra", "to_pos": (378, 435), "speed": 12, "face_dir": False},
            _say(dmap, "210010"),
            {"wait": 14},
            _say(dmap, "210011"),
            {"wait": 10},
            # d12 (3107.9s): BGM 400205 fades out -> total silence! Darklord suddenly speaks! Citra turns left!
            {"bgm_fadeout": 60},
            {
                "parallel": [
                    {"dir": "citra", "facing": "left"},
                    _say(dmap, "210012"),
                ]
            },
            {"wait": 8},
            # g12->13 (3111.7..3113.0s): Citra '!' exclamation emote!
            {"emote": "citra", "kind": "exclamation", "frames": 60, "offset_x": 0, "offset_y": -10},
            {"wait": 8},
            _say(dmap, "210013"),
            {"wait": 14},
            _say(dmap, "210014"),
            {"wait": 14},
            _say(dmap, "210015"),
            # g15->16 (3126.0s): Darklord steps right to (318, 346) facing down, BGM 400306 (la306_dungeon_sewer1) begins!
            {"move": "darklord", "to_pos": (318, 346), "speed": 18},
            {"dir": "darklord", "facing": "down", "sync": True},
            {"bgm": "la306_dungeon_sewer1.acb", "fade": 0},
            {"wait": 10},
            _say(dmap, "210016"),
            {"wait": 18},
            {"letterbox": False},
            {"bgm_fadeout": 60},
        ],
    }


# ---------------------------------------------------------------------------
# 8. Scene 398100702 — 알도르 귀환 계획 [151010500.cpk sm9, 25x40]
# ---------------------------------------------------------------------------

def build_398100702(scene_json: dict[str, Any]) -> dict[str, Any]:
    dmap = _dmap(scene_json)
    return {
        "version": ebc.DEFAULT_VERSION,
        "map_id": 9,
        "base_map_cpk": MAP_251105_CPK,
        "start_tile": (12, 11),
        "start_dir": "up",
        "camera": {"pos": (725, 666)},
        "bgm": "la310_dungeon_bog1.acb",  # 400310 (corr 0.912)
        "bgm_fade": 60,
        "fade_in": {"rgb": (0, 0, 0), "speed": 2, "layer": 3, "hold": 20},
        "fade_out": {"rgb": (0, 0, 0), "speed": 2, "layer": 3, "hold": 40},
        "letterbox": False,
        "tellers": _tellers(scene_json),
        "actors": [
            # All 6 enter from south offscreen (cam_y=666 + 504 = 1170)
            _npc("darklord", 200001, NPC_DARKLORD, (666, 1170), "up", visible=True),
            _npc("flamelord", 200002, NPC_FLAMELORD, (637, 1280), "up", visible=True),
            _npc("citra", 200003, NPC_CITRA, (610, 1340), "up", visible=True),
            _npc("heavenlord", 200004, NPC_HEAVENLORD, (579, 1340), "up", visible=True),
            _npc("waterlord", 200005, NPC_WATERLORD, (667, 1340), "up", visible=True),
            _npc("earthlord", 200006, NPC_EARTHLORD, (754, 1340), "up", visible=True),
        ],
        "steps": [
            # Pre-dialogue (3837..3841.2s): Darklord leads everyone north into library bookshelf section
            {"wait": 5},
            {
                "parallel": [
                    {"move": "darklord", "to_pos": (666, 315), "speed": 34},
                    {"wait": 16},
                    {"move": "flamelord", "to_pos": (637, 462), "speed": 34},
                    {"wait": 8},
                    {"move": "citra", "to_pos": (610, 522), "speed": 34},
                    {"move": "heavenlord", "to_pos": (579, 518), "speed": 34},
                    {"move": "waterlord", "to_pos": (667, 522), "speed": 34},
                    {"move": "earthlord", "to_pos": (754, 522), "speed": 34},
                ]
            },
            {"letterbox": True},
            {"wait": 10},
            _say(dmap, "210001"),
            {"wait": 12},
            # g1->2 (3844.7..3846.5s): Waterlord looks around left -> right -> up
            {"dir": "waterlord", "facing": "left", "sync": True},
            {"wait": 24},
            {"dir": "waterlord", "facing": "right", "sync": True},
            {"wait": 24},
            {"dir": "waterlord", "facing": "up", "sync": True},
            {"wait": 10},
            _say(dmap, "210002"),
            {"wait": 14},
            _say(dmap, "210003"),
            {"wait": 12},
            # g3->4 (3855.7s): Darklord turns down to face the group
            {"dir": "darklord", "facing": "down", "sync": True},
            {"wait": 10},
            _say(dmap, "210004"),
            {"wait": 14},
            _say(dmap, "210005"),
            {"wait": 14},
            # d6 (3866.0s): Darklord turns back up briefly while hesitating
            {"dir": "darklord", "facing": "up", "sync": True},
            _say(dmap, "210006"),
            {"wait": 14},
            _say(dmap, "210007"),
            {"wait": 14},
            # d8 (3876.2s): Darklord turns down to apologize
            {"dir": "darklord", "facing": "down", "sync": True},
            _say(dmap, "210008"),
            {"wait": 12},
            # g8->9 (3880.3s): Flamelord steps slightly forward (462->434)
            {"move": "flamelord", "to_pos": (637, 434), "speed": 12},
            _say(dmap, "210009"),
            {"wait": 12},
            # g9->10 (3886.4s): Heavenlord steps slightly forward (518->490)
            {"move": "heavenlord", "to_pos": (579, 490), "speed": 12},
            _say(dmap, "210010"),
            {"wait": 14},
            _say(dmap, "210011"),
            {"wait": 14},
            _say(dmap, "210012"),
            {"wait": 14},
            _say(dmap, "210013"),
            {"wait": 14},
            _say(dmap, "210014"),
            {"wait": 14},
            _say(dmap, "210015"),
            {"wait": 18},
            {"letterbox": False},
            {"bgm_fadeout": 60},
        ],
    }


# ---------------------------------------------------------------------------
# 9. Scene 398100802 — 배신에 대한 공포 [151010500.cpk sm11, 25x40]
# ---------------------------------------------------------------------------

def build_398100802(scene_json: dict[str, Any], assets: dict[str, bytes]) -> dict[str, Any]:
    dmap = _dmap(scene_json)
    return {
        "version": ebc.DEFAULT_VERSION,
        "map_id": 11,
        "base_map_cpk": MAP_251105_CPK,
        "start_tile": (12, 12),
        "start_dir": "up",
        "camera": {"pos": (725, 720)},  # pans south to (725, 806) at g1->2
        "bgm": "la324_dungeon_temple2.acb",  # 400324 -> switches to 400320 at d11
        "bgm_fade": 60,
        "fade_in": {"rgb": (0, 0, 0), "speed": 2, "layer": 3, "hold": 20},
        "fade_out": {"rgb": (0, 0, 0), "speed": 2, "layer": 3, "hold": 40},
        "letterbox": False,
        "tellers": _tellers(scene_json),
        "extra_resources": [
            {"id": 30001, "name": FN_LLAM},
            {"id": 30002, "name": FN_LORB},
        ],
        "extra_files": {
            FN_LLAM: assets[FN_LLAM],
            FN_LORB: assets[FN_LORB],
        },
        "actors": [
            # Lightlord enters from south (cam_y=720 + 500 = 1220)
            _npc("lightlord", 200001, NPC_LIGHTLORD, (667, 1220), "up", visible=True),
            # Darklord enters from south after camera pans to cam_y=806 (spawn at y=1320 >= 806+470)
            _npc("darklord", 200002, NPC_DARKLORD, (667, 1320), "up", visible=True),
            # Lightlord aiming arm right (revers=1) & glowing energy sphere
            _pose("lightlord_aim", 200003, 30001, (58, 116), (552, 581), visible=False, revers=1),
            _pose("light_orb", 200004, 30002, (116, 116), (608, 531), visible=False, layer=3),
        ],
        "steps": [
            # Pre-dialogue (637.3..641.2s): Lightlord staggers north into library to (667, 602)
            {"wait": 15},
            {"move": "lightlord", "to_pos": (667, 602), "speed": 24},
            {"letterbox": True},
            {"wait": 10},
            _say(dmap, "210001"),
            # g1->2 (646.2..648.2s): Camera pans south (720->806) & Darklord enters behind Lightlord to (667, 725)
            {
                "parallel": [
                    {"camera": {"to_pos": (725, 806), "speed": 18}},
                    {"wait": 12},
                    {"move": "darklord", "to_pos": (667, 725), "speed": 30},
                ]
            },
            {"wait": 10},
            _say(dmap, "210002"),
            {"wait": 14},
            _say(dmap, "210003"),
            {"wait": 14},
            _say(dmap, "210004"),
            {"wait": 14},
            _say(dmap, "210005"),
            {"wait": 12},
            # d6 (667.3..671.5s): Darklord walks right (667->755) then north (725->579) continuously via axis_order=0!
            {
                "parallel": [
                    _say(dmap, "210006"),
                    {"move": "darklord", "to_pos": (755, 579), "speed": 13},
                ]
            },
            {"dir": "darklord", "facing": "up", "sync": True},
            {"wait": 10},
            _say(dmap, "210007"),
            {"wait": 14},
            # d8 (678.5s): Darklord turns left toward Lightlord
            {"dir": "darklord", "facing": "left", "sync": True},
            _say(dmap, "210008"),
            {"wait": 14},
            _say(dmap, "210009"),
            {"wait": 14},
            _say(dmap, "210010"),
            {"wait": 10},
            # g10->11 (694..695.8s): BGM 400324 fades out -> switches to tense 400320 (la320_dungeon_fortress1)!
            {"bgm_fadeout": 60},
            {"wait": 18},
            {"bgm": "la320_dungeon_fortress1.acb", "fade": 0},
            {"move": "lightlord", "to_pos": (667, 579), "speed": 12},
            _say(dmap, "210011"),
            {"wait": 12},
            # d12 (699.6s): Lightlord whips around right to face Darklord!
            {"dir": "lightlord", "facing": "right", "sync": True},
            _say(dmap, "210012"),
            {"wait": 14},
            _say(dmap, "210013"),
            {"wait": 14},
            _say(dmap, "210014"),
            {"wait": 10},
            # g14->15 (719..720.5s): Lightlord leaps back left (667->552) facing right and raises arm to blast!
            {"move": "lightlord", "to_pos": (552, 579), "speed": 24, "face_dir": False},
            {"swap_pose": ("lightlord", "lightlord_aim")},
            {"wait": 10},
            _say(dmap, "210015"),
            {"wait": 8},
            # Post-dialogue (724.5..726.0s): Glowing light orb manifests with bright charge flare before fade-out!
            {"letterbox": False},
            {"se": 101},
            {"fade": "out", "rgb": (220, 245, 255), "speed": 10, "layer": 3, "hold": 2},
            {"show": "light_orb", "sync": True},
            {"fade": "in", "rgb": (220, 245, 255), "speed": 10, "layer": 3, "hold": 0},
            {"wait": 30},
            {"bgm_fadeout": 60},
        ],
    }


# ---------------------------------------------------------------------------
# 10. Scene 398100803 — 복수의 맹세 [151010500.cpk sm11, 25x40]
# ---------------------------------------------------------------------------

def build_398100803(scene_json: dict[str, Any], assets: dict[str, bytes]) -> dict[str, Any]:
    dmap = _dmap(scene_json)
    return {
        "version": ebc.DEFAULT_VERSION,
        "map_id": 11,
        "base_map_cpk": MAP_251105_CPK,
        "start_tile": (12, 13),
        "start_dir": "down",
        "camera": {"pos": (725, 784)},
        "bgm": "la311_dungeon_ashes1.acb",  # 400311 -> silence at d17 -> 400103 at d18
        "bgm_fade": 60,
        "fade_in": {"rgb": (0, 0, 0), "speed": 2, "layer": 3, "hold": 20},
        "fade_out": {"rgb": (0, 0, 0), "speed": 2, "layer": 3, "hold": 40},
        "letterbox": True,
        "tellers": _tellers(scene_json),
        "extra_resources": [
            {"id": 30001, "name": FN_LLDN},
            {"id": 30002, "name": FN_LLKN},
            {"id": 30003, "name": FN_DLKN},
            {"id": 30004, "name": FN_LLAM},
            {"id": 30005, "name": FN_DLSW},
        ],
        "extra_files": {
            FN_LLDN: assets[FN_LLDN],
            FN_LLKN: assets[FN_LLKN],
            FN_DLKN: assets[FN_DLKN],
            FN_LLAM: assets[FN_LLAM],
            FN_DLSW: assets[FN_DLSW],
        },
        "actors": [
            # Lightlord starts collapsed on floor (d1..d4), kneels (d5..d7), stands (d8..d25), salutes (d26)
            _pose("lightlord_dn", 200001, 30001, (116, 116), (478, 579), visible=True),
            _pose("lightlord_kn", 200002, 30002, (58, 116), (531, 571), visible=False),
            _npc("lightlord", 200003, NPC_LIGHTLORD, (523, 581), "down", visible=False),
            _pose("lightlord_sw", 200004, 30004, (58, 116), (638, 578), visible=False, revers=1),
            # Darklord stands facing left, draws greatsword onto shoulder (d17..d23), then kneels with purple aura (d24..d26)
            _npc("darklord", 200005, NPC_DARKLORD, (771, 578), "left", visible=True),
            _pose("darklord_sw", 200006, 30005, (116, 116), (717, 584), visible=False),
            _pose("darklord_kn", 200007, 30003, (116, 116), (717, 584), visible=False),
        ],
        "steps": [
            {"wait": 12},
            _say(dmap, "210001"),
            {"wait": 14},
            _say(dmap, "210002"),
            {"wait": 14},
            _say(dmap, "210003"),
            {"wait": 14},
            _say(dmap, "210004"),
            # g4->5 (951.5s): Lightlord pushes herself up onto one knee!
            {"swap_pose": ("lightlord_dn", "lightlord_kn")},
            {"wait": 10},
            _say(dmap, "210005"),
            {"wait": 14},
            # g5->6 (958.7s): Darklord turns away (right) briefly
            {"dir": "darklord", "facing": "right", "sync": True},
            {"wait": 10},
            _say(dmap, "210006"),
            {"wait": 14},
            _say(dmap, "210007"),
            {"wait": 12},
            # g7->8 (968.7..969.3s): Lightlord stands up (down -> right)
            {"swap_pose": ("lightlord_kn", "lightlord")},
            {"wait": 16},
            {"dir": "lightlord", "facing": "right", "sync": True},
            {"wait": 10},
            _say(dmap, "210008"),
            {"wait": 12},
            # d9 (973.7s): Darklord turns back left toward Lightlord
            {"dir": "darklord", "facing": "left", "sync": True},
            _say(dmap, "210009"),
            {"wait": 14},
            _say(dmap, "210010"),
            {"wait": 14},
            # d11 (984.7s): Darklord glances down
            {"dir": "darklord", "facing": "down", "sync": True},
            _say(dmap, "210011"),
            {"wait": 14},
            _say(dmap, "210012"),
            {"wait": 14},
            # d13 (996.9s): Darklord turns back left firmly
            {"dir": "darklord", "facing": "left", "sync": True},
            _say(dmap, "210013"),
            {"wait": 14},
            _say(dmap, "210014"),
            {"wait": 14},
            # d15 (1006.9s): Lightlord looks down hesitatingly
            {"dir": "lightlord", "facing": "down", "sync": True},
            _say(dmap, "210015"),
            {"wait": 14},
            # d16 (1010.2s): Lightlord looks right again
            {"dir": "lightlord", "facing": "right", "sync": True},
            _say(dmap, "210016"),
            {"wait": 10},
            # g16->17 (1014.5s): BGM 400311 fades out -> Darklord draws greatsword onto shoulder!
            {"bgm_fadeout": 60},
            {"swap_pose": ("darklord", "darklord_sw")},
            {"wait": 10},
            _say(dmap, "210017"),
            {"wait": 10},
            # g17->18 (1019.0s): Heroic confrontation BGM 400103 (la103_event_confront) begins!
            {"bgm": "la103_event_confront.acb", "fade": 0},
            {"wait": 8},
            _say(dmap, "210018"),
            {"wait": 14},
            _say(dmap, "210019"),
            {"wait": 14},
            _say(dmap, "210020"),
            {"wait": 14},
            _say(dmap, "210021"),
            {"wait": 14},
            _say(dmap, "210022"),
            {"wait": 14},
            _say(dmap, "210023"),
            # g23->24 (1048.5..1051.5s): Darklord drops to one knee with dark purple aura vow! Lightlord '...' silence emote
            {"swap_pose": ("darklord_sw", "darklord_kn")},
            {"wait": 10},
            {"emote": "lightlord", "kind": "silence", "frames": 80, "offset_x": 0, "offset_y": -10},
            {"wait": 10},
            _say(dmap, "210024"),
            {"wait": 12},
            # g24->25 (1056s): Lightlord steps slightly closer (523->552)
            {"move": "lightlord", "to_pos": (552, 581), "speed": 12},
            _say(dmap, "210025"),
            {"wait": 12},
            # g25->26 (1063.9..1065s): Lightlord walks right to (638, 581) and extends her arm in vow!
            {"move": "lightlord", "to_pos": (638, 581), "speed": 18},
            {"swap_pose": ("lightlord", "lightlord_sw")},
            {"wait": 10},
            _say(dmap, "210026"),
            {"wait": 24},
            {"bgm_fadeout": 60},
        ],
    }


# ---------------------------------------------------------------------------
# Gate 1 Structural & Roundtrip Verifier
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
    raw = cpk_path.read_bytes()
    hdr, _, _ = cpk_inplace._table(raw, 0)
    toc, _, _ = cpk_inplace._table(raw, hdr.value(0, "TocOffset"))
    itoc, _, _ = cpk_inplace._table(raw, hdr.value(0, "ItocOffset"))
    toc_ids = sorted(toc.value(r, "ID") for r in range(toc.row_count))
    itoc_ids = sorted(itoc.value(r, "ID") for r in range(itoc.row_count))
    bijection = (toc_ids == itoc_ids) and (len(toc_ids) == toc.row_count)
    if not bijection:
        raise RuntimeError(f"{cpk_path.name}: TOC/ITOC bijection failed ({toc_ids} vs {itoc_ids})")

    pack = cpk.Cpk.load_bytes(raw, encoding="utf-8")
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

    if not (scene_links.check(stem, doc) or has_end_scene):
        raise RuntimeError(f"{cpk_path.name}: no director script ends with end_scene")

    raw_text = files[f"{stem}_event_text.txt"].decode("utf-8")
    raw_teller = files[f"{stem}_event_teller.txt"].decode("utf-8")
    jp_text_cnt = len(JP_CHAR_RE.findall(raw_text))
    jp_teller_cnt = len(JP_CHAR_RE.findall(raw_teller))
    if jp_text_cnt or jp_teller_cnt:
        raise RuntimeError(f"{cpk_path.name}: JP char leaked (text={jp_text_cnt}, teller={jp_teller_cnt})")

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
        "sorted": True,
        "bijection": bijection,
        "files": sorted(files),
        "active_maps": active_map_ids,
        "events": total_events,
        "script_cmds": total_cmds,
        "text_rows": len(text_lines),
        "jp_chars": jp_text_cnt + jp_teller_cnt,
        "transition_flags": len(trans_flags),
        "transition_ops_checked": trans_checked,
    }


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--out-dir", type=Path, default=OUT_DIR, help=f"Output directory (default: {OUT_DIR})")
    args = ap.parse_args()

    scenes_by_id = load_all_801_dialogues()
    assets = build_all_custom_assets()

    sub_251105 = ebc.load_submaps_from_map_cpk(MAP_251105_CPK)
    sub_222101 = ebc.load_submaps_from_map_cpk(MAP_222101_CPK)

    out_dir: Path = args.out_dir
    out_dir.mkdir(parents=True, exist_ok=True)

    jobs: list[tuple[str, dict[str, Any], Path, list[str], list[tuple[int, int, int]], list[int]]] = [
        ("398100101", build_398100101(scenes_by_id["398100101"], assets), TEMPLATE_4FILE, [FN_TITLE], sub_251105, [11]),
        ("398100102", build_398100102(scenes_by_id["398100102"]), TEMPLATE_3FILE, [], sub_222101, [28]),
        ("398100301", build_398100301(scenes_by_id["398100301"], assets), TEMPLATE_6FILE, [FN_ELSW, FN_FLAX, FN_DLAT], sub_251105, [19]),
        ("398100302", build_398100302(scenes_by_id["398100302"]), TEMPLATE_3FILE, [], sub_251105, [19, 14]),
        ("398100402", build_398100402(scenes_by_id["398100402"], assets), TEMPLATE_4FILE, [FN_CTKN], sub_251105, [19]),
        ("398100501", build_398100501(scenes_by_id["398100501"]), TEMPLATE_3FILE, [], sub_222101, [28]),
        ("398100701", build_398100701(scenes_by_id["398100701"]), TEMPLATE_3FILE, [], sub_251105, [19]),
        ("398100702", build_398100702(scenes_by_id["398100702"]), TEMPLATE_3FILE, [], sub_251105, [9]),
        ("398100802", build_398100802(scenes_by_id["398100802"], assets), TEMPLATE_5FILE, [FN_LLAM, FN_LORB], sub_251105, [11]),
        ("398100803", build_398100803(scenes_by_id["398100803"], assets), TEMPLATE_8FILE, [FN_LLDN, FN_LLKN, FN_DLKN, FN_LLAM, FN_DLSW], sub_251105, [11]),
    ]

    total_rows = 0
    expected_total = 0
    reports = []
    for stem, spec, tpl, pngs, exp_submaps, active_mids in jobs:
        cpk_out = ebc.build_scene_cpk(stem, spec, out_dir / f"{stem}.cpk", template_cpk=tpl)
        rep = verify_cpk_roundtrip(cpk_out, stem, pngs, exp_submaps, active_mids)
        reports.append(rep)
        total_rows += rep["text_rows"]
        expected_total += len(scenes_by_id[stem]["dialogue"])
        print(f"PASS {stem}.cpk:", json.dumps(rep, ensure_ascii=False))

    if total_rows != expected_total:
        raise RuntimeError(f"Dialogue count mismatch: compiled {total_rows} != JSON {expected_total}")
    print(f"ALL 10 AREA-801 STDMAP CPKs VERIFIED ({total_rows}/{expected_total} dialogues, 0 JP chars, 0 transition flags).")


if __name__ == "__main__":
    main()
