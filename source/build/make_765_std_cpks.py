#!/usr/bin/env python3
"""Compile all 8 surviving-standard-map scenes of Story Event 765 (グンガンの至宝 / 군간의 지보 · Kunshira/Wadow/Erwin).

Reads:
  - translations/story-reconstruct/765_s1_s2_dialogues.json
  - translations/story-reconstruct/765_s3_s4_dialogues.json
  - translations/story-reconstruct/765_s7_s8_dialogues.json
  - Genuine JP surviving standard map CPKs in D:/Downloads/ffbejpdata/ffbejpdata/:
      - 550320200.cpk (Map 503202):
          * sm6 (24x26): 397650101, 397650804
          * sm0 (26x35): 397650301
          * sm5 (21x28): 397650401
      - 550310300.cpk (Map 503103):
          * sm1  (13x45): 397650201
          * sm11 (44x24): 397650202
          * sm12 (17x32): 397650203
      - 550310200.cpk (Map 503102):
          * sm0 (13x32): 397650302
  - 100% genuine archival JP sprite sheets (zero video-diff artifacts; all prefixed c765p1_, <= 15 chars):
      - c765p1_fina.png (232x232): map_common.cpk/map_character13.png (Season 2 Fina 4x4 walk sheet)
      - c765p1_fnkn.png (58x58):   map_common.cpk/pc100000311.png cell (3,2) Fina crouching/petting Wadow
      - c765p1_wdgr.png (58x58):   550310406.cpk/npc100010801.png cell (0,0) Wadow crouched growl stance
      - c765p1_wdbk.png (58x58):   550310406.cpk/npc100010801.png cell (0,1) Wadow back-shuriken stance
      - c765p1_ewsw.png (116x58):  3071010702.cpk/npc100010901.png cells (1,0)+(2,0) Erwin ice-sword stance
      - c765p1_ewbw.png (58x58):   3071010702.cpk/npc100010901.png cell (0,0) Erwin polite eyes-closed bow
      - c765p1_ksd1.png (58x58):   550310301.cpk/npc100010601.png cell (0,0) Kunshira downcast pose 1
      - c765p1_ksd2.png (58x58):   550310301.cpk/npc100010601.png cell (1,0) Kunshira downcast pose 2
      - c765p1_yshk.png (58x58):   550320201.cpk/npc100010701.png cell (1,0) King Yashka seated on throne
  - Clean CriWare CPK templates (Sorted=1, CpkMode=2, Align=8):
      - 737060701.cpk (3-file), 111010101.cpk (4-file), 122010204.cpk (5-file)

Outputs (under build/out/story_reconstruct/765/cpks/):
  - 397650101.cpk (Stage 1 / 7650101: 옛 이야기 — 550320200.cpk sm6)
  - 397650201.cpk (Stage 2 / 7650201: 길 잃은 나그네 — 550310300.cpk sm1)
  - 397650202.cpk (Stage 2 / 7650205: 어윈의 호기심 — 550310300.cpk sm11)
  - 397650203.cpk (Stage 2 / 7650208: 이방인 찾는 물건 — 550310300.cpk sm12)
  - 397650301.cpk (Stage 3 / 7650301: 와도우의 짜증 — 550320200.cpk sm0)
  - 397650302.cpk (Stage 3 / 7650307: 귀인의 심부름꾼 — 550310200.cpk sm0)
  - 397650401.cpk (Stage 4 / 7650401: 왕의 마음 — 550320200.cpk sm5)
  - 397650804.cpk (Stage 8 / 7650808: 신기한 친구 — 550320200.cpk sm6)

Usage:
  PYTHONIOENCODING=utf-8 python -I -X utf8 build/make_765_std_cpks.py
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
import cpk_inplace  # noqa: E402
import event_bin_compiler as ebc  # noqa: E402
import qa_story_gate1 as gate1  # noqa: E402
from story_backgrounds import scene_links  # noqa: E402
from export_missing_unit_motions import extract_cpk_files  # noqa: E402

DIALOGUES_DIR = ROOT / "translations" / "story-reconstruct"
AREA_DIR = ROOT / "build" / "out" / "story_reconstruct" / "765"
OUT_DIR = AREA_DIR / "cpks"

# Clean CriWare templates (Sorted=1, CpkMode=2, Align=8)
TEMPLATE_3FILE = JP_PACK / "737060701.cpk"  # 0 PNG slots
TEMPLATE_4FILE = JP_PACK / "111010101.cpk"  # 1 PNG slot
TEMPLATE_5FILE = JP_PACK / "122010204.cpk"  # 2 PNG slots

# Surviving standard JP base map CPKs
MAP_503202_CPK = JP_PACK / "550320200.cpk"  # sm0, sm5, sm6
MAP_503103_CPK = JP_PACK / "550310300.cpk"  # sm1, sm11, sm12
MAP_503102_CPK = JP_PACK / "550310200.cpk"  # sm0

# Unique CCTextureCache-safe custom PNG filenames (<= 15 chars, prefix c765p1_)
FN_FINA = "c765p1_fina.png"  # 232x232 Season 2 Fina 4x4 walk sheet
FN_FNKN = "c765p1_fnkn.png"  # 58x58   Season 2 Fina crouching/petting Wadow
FN_WDGR = "c765p1_wdgr.png"  # 58x58   Wadow crouched growling stance
FN_WDBK = "c765p1_wdbk.png"  # 58x58   Wadow back-turned shuriken stance
FN_EWSW = "c765p1_ewsw.png"  # 116x58  Erwin ice-sword drawn stance
FN_EWBW = "c765p1_ewbw.png"  # 58x58   Erwin polite bow/arms-crossed stance
FN_KSD1 = "c765p1_ksd1.png"  # 58x58   Kunshira downcast pose 1 (revers=1 for left)
FN_KSD2 = "c765p1_ksd2.png"  # 58x58   Kunshira downcast pose 2 (revers=1 for left)
FN_YSHK = "c765p1_yshk.png"  # 58x58   King Yashka seated on throne (scale=200)

# Verified native NPC IDs (from F_NPC_MST + npc1.cpk visual verification)
NPC_KUNSHIRA = 100010600  # 58x58 (232x232)
NPC_WADOW = 100010800     # 58x58 (232x232)
NPC_ERWIN = 100010900     # 58x58 (232x232)
NPC_VILLAGER = 200105900  # 58x58 (232x232) Natura male villager
NPC_SAKURA = 100000610    # 64x64 (448x576) 2nd Sakura

JP_CHAR_RE = re.compile(r"[\u3040-\u309f\u30a0-\u30ff\u4e00-\u9fff]")


# ---------------------------------------------------------------------------
# Archival sprite extractors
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


def _crop_rect(png_bytes: bytes, x0: int, y0: int, x1: int, y1: int) -> bytes:
    im = Image.open(io.BytesIO(png_bytes)).convert("RGBA")
    buf = io.BytesIO()
    im.crop((x0, y0, x1, y1)).save(buf, format="PNG")
    return buf.getvalue()


def _build_4x4_walk_sheet_from_56x64(
    src_png_bytes: bytes,
    cols: tuple[int, ...] = (0, 1, 3, 5),
    row_offset: int = 16,
) -> bytes:
    """Repack a 56x64-cell FFBE party character sheet (down/up/left/right) into a 232x232 (58x58) 4x4 walk sheet."""
    src = np.array(Image.open(io.BytesIO(src_png_bytes)).convert("RGBA"))
    out = np.zeros((232, 232, 4), dtype=np.uint8)
    for r in range(4):
        sy0 = (row_offset + r) * 64
        for ci, c in enumerate(cols):
            sx0 = c * 56
            cell = src[sy0 : sy0 + 64, sx0 : sx0 + 56]
            ys = np.where(cell[:, :, 3] > 20)[0]
            if len(ys) == 0:
                continue
            y0, y1 = int(ys.min()), int(ys.max()) + 1
            ch = y1 - y0
            if ch <= 58:
                dy = max(0, 57 - ch)
                out[r * 58 + dy : r * 58 + dy + ch, ci * 58 + 1 : ci * 58 + 57] = cell[y0:y1, :]
            else:
                rs = cv2.resize(cell[y0:y1, :], (56, 58), interpolation=cv2.INTER_AREA)
                out[r * 58 : r * 58 + 58, ci * 58 + 1 : ci * 58 + 57] = rs
    return _png_bytes(out)


def build_all_custom_assets() -> dict[str, bytes]:
    mc13 = _extract_png_from_cpk(JP_PACK / "map_common.cpk", "map_character13.png")
    pc311 = _extract_png_from_cpk(JP_PACK / "map_common.cpk", "pc100000311.png")
    w801 = _extract_png_from_cpk(JP_PACK / "550310406.cpk", "npc100010801.png")
    e901 = _extract_png_from_cpk(JP_PACK / "3071010702.cpk", "npc100010901.png")
    k601 = _extract_png_from_cpk(JP_PACK / "550310301.cpk", "npc100010601.png")
    y701 = _extract_png_from_cpk(JP_PACK / "550320201.cpk", "npc100010701.png")

    return {
        FN_FINA: _build_4x4_walk_sheet_from_56x64(mc13, cols=(0, 1, 3, 5), row_offset=16),
        FN_FNKN: _crop_rect(pc311, 174, 116, 232, 174),  # cell (3,2)
        FN_WDGR: _crop_rect(w801, 0, 0, 58, 58),         # cell (0,0)
        FN_WDBK: _crop_rect(w801, 0, 58, 58, 116),       # cell (0,1)
        FN_EWSW: _crop_rect(e901, 58, 0, 174, 58),       # cells (1,0)+(2,0)
        FN_EWBW: _crop_rect(e901, 0, 0, 58, 58),         # cell (0,0)
        FN_KSD1: _crop_rect(k601, 0, 0, 58, 58),         # cell (0,0)
        FN_KSD2: _crop_rect(k601, 58, 0, 116, 58),       # cell (1,0)
        FN_YSHK: _crop_rect(y701, 58, 0, 116, 58),       # cell (1,0)
    }


# ---------------------------------------------------------------------------
# Dialogue & actor builders
# ---------------------------------------------------------------------------

def load_all_765_dialogues() -> dict[str, dict[str, Any]]:
    out: dict[str, dict[str, Any]] = {}
    for p in sorted(DIALOGUES_DIR.glob("765_s*_dialogues.json")):
        d = json.loads(p.read_text(encoding="utf-8"))
        for sc in d["scenes"]:
            out[str(sc["scene_id"])] = sc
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
    scale: int = 186,
) -> dict[str, Any]:
    if size is None:
        size = (64, 64) if npc_id == NPC_SAKURA else (58, 58)
    return {
        "name": name,
        "event_id": event_id,
        "npc_id": npc_id,
        "pos": pos,
        "size": size,
        "dir": facing,
        "visible": visible,
        "scale": scale,
        "layer": layer,
        "anime_setting": 0,
        "anime_pattern": 4,
        "anime_frame": 20,
    }


def _obj_walk(
    name: str,
    event_id: int,
    image_id: int,
    pos: tuple[int, int],
    size: tuple[int, int] = (58, 58),
    visible: bool = True,
    layer: int = 2,
) -> dict[str, Any]:
    """4x4 walk-sheet custom sprite (pg.dir stays 0 for Gate 1; set facing in steps via dir)."""
    return {
        "name": name,
        "event_id": event_id,
        "image_id": image_id,
        "image_x": 0,
        "image_y": 0,
        "size": size,
        "pos": pos,
        "dir": "down",
        "visible": visible,
        "scale": 186,
        "layer": layer,
        "allow_dir_row": True,
        "anime_setting": 0,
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
    scale: int = 186,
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
        "scale": scale,
        "layer": layer,
        "revers": int(revers),
    }


def _swap(hide_name: str, show_name: str) -> dict[str, Any]:
    return {"swap_pose": (hide_name, show_name)}


# ---------------------------------------------------------------------------
# 1. Scene 397650101 — 옛 이야기 [550320200.cpk sm6, 24x26]
# ---------------------------------------------------------------------------

def build_397650101(scene_json: dict[str, Any], assets: dict[str, bytes]) -> dict[str, Any]:
    dmap = _dmap(scene_json)
    return {
        "version": ebc.DEFAULT_VERSION,
        "map_id": 6,
        "base_map_cpk": MAP_503202_CPK,
        "start_tile": (12, 12),
        "start_dir": "down",
        "camera": {"pos": (724, 718)},
        "bgm": "la205_town_desertedmetropolis1.acb",  # 400205 (corr 0.931)
        "bgm_fade": 60,
        "fade_in": {"rgb": (255, 255, 255), "speed": 2, "layer": 3, "hold": 20},  # JP 10.14: white into the cave
        "fade_out": {"rgb": (255, 255, 255), "speed": 2, "layer": 3, "hold": 40},  # white transition into flashback 102
        "letterbox": True,
        "tellers": {**_tellers(scene_json), 100002: "피나"},
        "extra_resources": [
            {"id": 30001, "name": FN_FINA},
            {"id": 30002, "name": FN_WDGR},
        ],
        "extra_files": {
            FN_FINA: assets[FN_FINA],
            FN_WDGR: assets[FN_WDGR],
        },
        "actors": [
            _npc("sakura", 200001, NPC_SAKURA, (612, 522), "down", visible=True),
            _obj_walk("fina", 200002, 30001, (619, 625), visible=True),
            _npc("kunshira", 200003, NPC_KUNSHIRA, (711, 550), "down", visible=True),
            _npc("wadow", 200004, NPC_WADOW, (724, 628), "left", visible=False),
            _pose("wadow_gr", 200005, 30002, (58, 58), (724, 628), visible=True),
        ],
        "steps": [
            {"dir": "fina", "facing": "right", "sync": True},
            {"wait": 24},
            _say(dmap, "210001"),  # ??? (Wadow): 으르렁……!
            {"wait": 12},
            # d2 (11.5..14.7s): Fina steps back-left half a tile while facing right
            {
                "parallel": [
                    {"move": "fina", "to_pos": (590, 625), "speed": 14, "face_dir": False},
                    _say(dmap, "210002"),
                ]
            },
            {"wait": 14},
            _say(dmap, "210003"),
            {"wait": 14},
            _say(dmap, "210004"),
            {"wait": 14},
            _say(dmap, "210005"),
            {"wait": 14},
            _say(dmap, "210006"),  # Kunshira: 와도우 그쯤 하세요.
            {"wait": 18},
            # g6->7 (32..35s): Sakura turns right, Wadow stops growling & turns up, Kunshira turns left
            {"wait": 8},
            {"dir": "sakura", "facing": "right", "sync": True},
            {"wait": 6},
            _swap("wadow_gr", "wadow"),
            {"wait": 8},
            {"dir": "wadow", "facing": "up", "sync": True},
            {"wait": 20},
            {"dir": "kunshira", "facing": "left", "sync": True},
            {"wait": 10},
            _say(dmap, "210007"),
            {"wait": 14},
            _say(dmap, "210008"),
            {"wait": 18},
            # g8->9 (43.3..45.1s): Sakura turns down, Wadow turns left and growls
            {
                "parallel": [
                    {"dir": "sakura", "facing": "down"},
                    {"dir": "wadow", "facing": "left"},
                ]
            },
            {"wait": 14},
            _say(dmap, "210009"),
            {"wait": 14},
            _say(dmap, "210010"),
            {"wait": 20},
            # g10->11 (52.5..54.1s): Sakura turns right, Wadow turns back up
            {"wait": 8},
            {
                "parallel": [
                    {"dir": "sakura", "facing": "right"},
                    {"dir": "wadow", "facing": "up"},
                ]
            },
            {"wait": 10},
            _say(dmap, "210011"),
            {"wait": 24},
            {"letterbox": False},
            {"system_se": 105},  # JP 58.65: short whiteout into the flashback
            {"bgm_fadeout": 60},
        ],
    }


# ---------------------------------------------------------------------------
# 2. Scene 397650201 — 길 잃은 나그네 [550310300.cpk sm1, 13x45]
# ---------------------------------------------------------------------------

def build_397650201(scene_json: dict[str, Any], assets: dict[str, bytes]) -> dict[str, Any]:
    dmap = _dmap(scene_json)
    return {
        "version": ebc.DEFAULT_VERSION,
        "map_id": 1,
        "base_map_cpk": MAP_503103_CPK,
        "start_tile": (5, 37),
        "start_dir": "down",
        "camera": {"pos": (320, 2159)},
        "bgm": "la310_dungeon_bog1.acb",  # 400310 (corr 0.944)
        "bgm_fade": 60,
        "fade_in": {"rgb": (0, 0, 0), "speed": 2, "layer": 3, "hold": 20},
        "fade_out": {"rgb": (0, 0, 0), "speed": 2, "layer": 3, "hold": 40},
        "letterbox": False,
        "tellers": _tellers(scene_json),
        "extra_resources": [{"id": 30001, "name": FN_EWBW}],
        "extra_files": {FN_EWBW: assets[FN_EWBW]},
        "actors": [
            _npc("kunshira", 200001, NPC_KUNSHIRA, (290, 1468), "down", visible=True),
            _npc("erwin", 200002, NPC_ERWIN, (290, 1118), "down", visible=True),
            _pose("erwin_bw", 200003, 30001, (58, 58), (290, 1771), visible=False),
        ],
        "steps": [
            # Pre-d1 (146..153.5s): Kunshira walks south down the nocturnal forest path to (290, 2003)
            {"wait": 110},
            {"move": "kunshira", "to_pos": (290, 2003), "speed": 20},
            {"wait": 10},
            {"letterbox": True},
            {"wait": 8},
            _say(dmap, "210001"),
            {"wait": 14},
            _say(dmap, "210002"),
            {"wait": 14},
            _say(dmap, "210003"),
            {"wait": 14},
            # d4 (167.5s): Kunshira senses someone behind her and turns up!
            {"dir": "kunshira", "facing": "up", "sync": True},
            {"wait": 6},
            _say(dmap, "210004"),
            # g4->5 (170.5..172.7s): Camera pans north immediately to reveal Erwin standing on the upper path
            {"camera": {"to_pos": (320, 1507), "speed": 50}},
            {"wait": 45},
            _say(dmap, "210005"),  # ??? (Erwin): 으악! 고양이가 말을 했어!
            # g5->6 (176.9..185.1s): Camera pans south back to Kunshira while Erwin walks continuously from (290,1118) to (290,1771)
            {
                "parallel": [
                    {"camera": {"to_pos": (320, 2159), "speed": 25}},
                    {"wait": 65},
                    {"move": "erwin", "to_pos": (290, 1771), "speed": 20},
                ]
            },
            {"wait": 12},
            _say(dmap, "210006"),
            {"wait": 14},
            _say(dmap, "210007"),
            {"wait": 12},
            # d8 (196.7s): Erwin bows politely while introducing himself
            _swap("erwin", "erwin_bw"),
            _say(dmap, "210008"),
            {"wait": 12},
            # d9 (201.2s): Kunshira steps forward half a tile (2003 -> 1974)
            {"move": "kunshira", "to_pos": (290, 1974), "speed": 14},
            _say(dmap, "210009"),
            {"wait": 12},
            # d10 (206.3s): Erwin returns to normal standing pose
            _swap("erwin_bw", "erwin"),
            _say(dmap, "210010"),
            {"wait": 14},
            _say(dmap, "210011"),
            {"wait": 14},
            # d12..d13: Kunshira turns down in inner thought
            {"dir": "kunshira", "facing": "down", "sync": True},
            {"wait": 8},
            _say(dmap, "210012"),
            {"wait": 14},
            _say(dmap, "210013"),
            {"wait": 14},
            # d14: Kunshira turns back up toward Erwin
            {"dir": "kunshira", "facing": "up", "sync": True},
            {"wait": 8},
            _say(dmap, "210014"),
            {"wait": 24},
            {"letterbox": False},
            {"bgm_fadeout": 60},
        ],
    }


# ---------------------------------------------------------------------------
# 3. Scene 397650202 — 어윈의 호기심 [550310300.cpk sm11, 44x24]
# ---------------------------------------------------------------------------

def build_397650202(scene_json: dict[str, Any], assets: dict[str, bytes]) -> dict[str, Any]:
    dmap = _dmap(scene_json)
    return {
        "version": ebc.DEFAULT_VERSION,
        "map_id": 11,
        "base_map_cpk": MAP_503103_CPK,
        "start_tile": (6, 11),
        "start_dir": "right",
        "camera": {"pos": (348, 678)},
        "bgm": "la206_town_bord1.acb",  # 400206 (corr 0.917)
        "bgm_fade": 60,
        "fade_in": {"rgb": (0, 0, 0), "speed": 2, "layer": 3, "hold": 20},
        "fade_out": {"rgb": (0, 0, 0), "speed": 2, "layer": 3, "hold": 40},
        "letterbox": False,
        "tellers": _tellers(scene_json),
        "extra_resources": [{"id": 30001, "name": FN_KSD1}],
        "extra_files": {FN_KSD1: assets[FN_KSD1]},
        "actors": [
            _npc("kunshira", 200001, NPC_KUNSHIRA, (215, 581), "right", visible=True),
            _npc("erwin", 200002, NPC_ERWIN, (76, 551), "right", visible=True),
            _pose("kunshira_sd1", 200003, 30001, (58, 58), (1420, 581), visible=False, revers=1),
        ],
        "steps": [
            # Opening walk+pan right (236.3..245.6s): walk past the giant tree, then d1 speaks during the second half
            {
                "parallel": [
                    {"move": "kunshira", "to_pos": (350, 581), "speed": 22},
                    {"move": "erwin", "to_pos": (212, 551), "speed": 22},
                ]
            },
            {
                "parallel": [
                    {"camera": {"to_pos": (995, 678), "speed": 22}},
                    {"move": "kunshira", "to_pos": (985, 581), "speed": 22},
                    {"move": "erwin", "to_pos": (845, 551), "speed": 22},
                ]
            },
            {"letterbox": True},
            {
                "parallel": [
                    {"camera": {"to_pos": (1392, 678), "speed": 21}},
                    {"move": "kunshira", "to_pos": (1420, 581), "speed": 21},
                    {"move": "erwin", "to_pos": (1247, 551), "speed": 21},
                    _say(dmap, "210001"),
                ]
            },
            {"wait": 12},
            {"dir": "kunshira", "facing": "left", "sync": True},
            {"wait": 10},
            _say(dmap, "210002"),
            {"wait": 14},
            _say(dmap, "210003"),
            {"wait": 14},
            _say(dmap, "210004"),
            {"wait": 14},
            _say(dmap, "210005"),
            {"wait": 12},
            # g5->6 (265.6..267.5s): Erwin '...' silence emote bubble
            {"emote": "erwin", "kind": "silence", "frames": 90, "offset_x": 0, "offset_y": -10},
            {"wait": 12},
            _say(dmap, "210006"),
            {"wait": 14},
            _say(dmap, "210007"),
            {"wait": 14},
            _say(dmap, "210008"),
            {"wait": 12},
            # d9..d10: Kunshira downcast pose 1
            _swap("kunshira", "kunshira_sd1"),
            _say(dmap, "210009"),
            {"wait": 14},
            _say(dmap, "210010"),
            {"wait": 12},
            # d11: Kunshira recovers to standard left-facing pose
            _swap("kunshira_sd1", "kunshira"),
            _say(dmap, "210011"),
            {"wait": 14},
            _say(dmap, "210012"),
            {"wait": 4},
            # Post-d12 (305.7..312.3s): Both resume walking right with camera panning to (2142, 678)
            {"letterbox": False},
            {"dir": "kunshira", "facing": "right", "sync": True},
            {
                "parallel": [
                    {"camera": {"to_pos": (2142, 678), "speed": 20}},
                    {"move": "kunshira", "to_pos": (2171, 581), "speed": 20},
                    {"move": "erwin", "to_pos": (2000, 551), "speed": 20},
                ]
            },
            {"bgm_fadeout": 60},
        ],
    }


# ---------------------------------------------------------------------------
# 4. Scene 397650203 — 이방인 찾는 물건 [550310300.cpk sm12, 17x32]
# ---------------------------------------------------------------------------

def build_397650203(scene_json: dict[str, Any], assets: dict[str, bytes]) -> dict[str, Any]:
    dmap = _dmap(scene_json)
    return {
        "version": ebc.DEFAULT_VERSION,
        "map_id": 12,
        "base_map_cpk": MAP_503103_CPK,
        "start_tile": (8, 10),
        "start_dir": "down",
        "camera": {"pos": (493, 620)},
        "bgm": "la303_dungeon_cave1.acb",  # 400303 (corr 0.943)
        "bgm_fade": 60,
        "fade_in": {"rgb": (0, 0, 0), "speed": 2, "layer": 3, "hold": 20},
        "fade_out": {"rgb": (0, 0, 0), "speed": 2, "layer": 3, "hold": 40},
        "letterbox": True,
        "tellers": _tellers(scene_json),
        "extra_resources": [
            {"id": 30001, "name": FN_KSD1},
            {"id": 30002, "name": FN_KSD2},
        ],
        "extra_files": {
            FN_KSD1: assets[FN_KSD1],
            FN_KSD2: assets[FN_KSD2],
        },
        "actors": [
            _npc("kunshira", 200001, NPC_KUNSHIRA, (522, 465), "left", visible=True),
            _npc("erwin", 200002, NPC_ERWIN, (407, 465), "right", visible=True),
            _pose("kunshira_sd1", 200003, 30001, (58, 58), (522, 465), visible=False, revers=1),
            _pose("kunshira_sd2", 200004, 30002, (58, 58), (522, 465), visible=False, revers=1),
        ],
        "steps": [
            {"wait": 24},
            _say(dmap, "210001"),
            {"wait": 14},
            _say(dmap, "210002"),
            {"wait": 12},
            # d3..d6: Kunshira deeply downcast (pose 2)
            _swap("kunshira", "kunshira_sd2"),
            _say(dmap, "210003"),
            {"wait": 14},
            _say(dmap, "210004"),
            {"wait": 14},
            _say(dmap, "210005"),
            {"wait": 14},
            _say(dmap, "210006"),
            {"wait": 12},
            # d7..d8: Kunshira lifts head slightly (pose 1), Erwin '...' silence emote at g7->8
            _swap("kunshira_sd2", "kunshira_sd1"),
            _say(dmap, "210007"),
            {"wait": 12},
            {"emote": "erwin", "kind": "silence", "frames": 90, "offset_x": 0, "offset_y": -10},
            {"wait": 12},
            _say(dmap, "210008"),
            {"wait": 12},
            # d9: Kunshira returns to standard left-facing pose
            _swap("kunshira_sd1", "kunshira"),
            _say(dmap, "210009"),
            {"wait": 14},
            _say(dmap, "210010"),
            {"wait": 4},
            # g10->11 (368.3..371.6s): Erwin walks south as camera pans down (620->851); Kunshira turns down; Erwin turns up
            {
                "parallel": [
                    {"camera": {"to_pos": (493, 851), "speed": 20}},
                    {"move": "erwin", "to_pos": (407, 812), "speed": 20},
                    {"wait": 90},
                    {"dir": "kunshira", "facing": "down"},
                ]
            },
            {"dir": "erwin", "facing": "up", "sync": True},
            {"wait": 10},
            _say(dmap, "210011"),
            {"wait": 14},
            _say(dmap, "210012"),
            {"wait": 14},
            _say(dmap, "210013"),
            {"wait": 4},
            # g13->14 (383.6..388.1s): Erwin walks south offscreen, then Kunshira steps forward (465->580)
            {"move": "erwin", "to_pos": (407, 1300), "speed": 20},
            {"wait": 16},
            {"move": "kunshira", "to_pos": (522, 580), "speed": 20},
            {"wait": 12},
            _say(dmap, "210014"),
            {"wait": 24},
            {"letterbox": False},
            {"bgm_fadeout": 60},
        ],
    }


# ---------------------------------------------------------------------------
# 5. Scene 397650301 — 와도우의 짜증 [550320200.cpk sm0, 26x35]
# ---------------------------------------------------------------------------

def build_397650301(scene_json: dict[str, Any]) -> dict[str, Any]:
    dmap = _dmap(scene_json)
    return {
        "version": ebc.DEFAULT_VERSION,
        "map_id": 0,
        "base_map_cpk": MAP_503202_CPK,
        "start_tile": (13, 12),
        "start_dir": "down",
        "camera": {"pos": (754, 736)},
        "bgm": "la205_town_desertedmetropolis1.acb",  # 400205 (corr 0.964)
        "bgm_fade": 60,
        "fade_in": {"rgb": (0, 0, 0), "speed": 2, "layer": 3, "hold": 20},
        "fade_out": {"rgb": (0, 0, 0), "speed": 2, "layer": 3, "hold": 40},
        "letterbox": False,
        "tellers": _tellers(scene_json),
        "actors": [
            _npc("wadow", 200001, NPC_WADOW, (696, 80), "down", visible=True),
            _npc("villager1", 200002, NPC_VILLAGER, (696, 639), "right", visible=True),
            _npc("villager2", 200003, NPC_VILLAGER, (812, 610), "left", visible=True),
        ],
        "steps": [
            # Pre-d1 (395.9..400.5s): Two villagers converse, then Wadow descends the tree walkway to (696, 407)
            {"wait": 155},
            {
                "parallel": [
                    {"move": "wadow", "to_pos": (696, 407), "speed": 20},
                    {"wait": 45},
                    {"dir": "villager2", "facing": "up"},
                    {"move": "villager1", "to_pos": (696, 523), "speed": 20},
                ]
            },
            {"dir": "villager1", "facing": "up", "sync": True},
            {"letterbox": True},
            {"wait": 10},
            _say(dmap, "210001"),
            {"wait": 14},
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
            {"wait": 6},
            # g8->9 (437.5s): Wadow turns right in irritation for his inner monologue
            {"dir": "wadow", "facing": "right", "sync": True},
            {"wait": 12},
            _say(dmap, "210009"),
            {"wait": 24},
            {"letterbox": False},
            {"bgm_fadeout": 60},
        ],
    }


# ---------------------------------------------------------------------------
# 6. Scene 397650302 — 귀인의 심부름꾼 [550310200.cpk sm0, 13x32]
# ---------------------------------------------------------------------------

def build_397650302(scene_json: dict[str, Any], assets: dict[str, bytes]) -> dict[str, Any]:
    dmap = _dmap(scene_json)
    return {
        "version": ebc.DEFAULT_VERSION,
        "map_id": 0,
        "base_map_cpk": MAP_503102_CPK,
        "start_tile": (7, 18),
        "start_dir": "up",
        "camera": {"pos": (406, 1067)},
        "bgm": "la309_dungeon_volcano1.acb",  # 400309 (corr 0.958)
        "bgm_fade": 60,
        "fade_in": {"rgb": (0, 0, 0), "speed": 2, "layer": 3, "hold": 20},
        "fade_out": {"rgb": (0, 0, 0), "speed": 2, "layer": 3, "hold": 40},
        "letterbox": False,
        "tellers": _tellers(scene_json),
        "extra_resources": [
            {"id": 30001, "name": FN_WDBK},
            {"id": 30002, "name": FN_EWSW},
        ],
        "extra_files": {
            FN_WDBK: assets[FN_WDBK],
            FN_EWSW: assets[FN_EWSW],
        },
        "actors": [
            _pose("wadow_bk", 200001, 30001, (58, 58), (319, 812), visible=True),
            _pose("erwin_sw", 200002, 30002, (116, 58), (380, 870), visible=True),
            _npc("wadow", 200003, NPC_WADOW, (319, 812), "up", visible=False),
            _npc("erwin", 200004, NPC_ERWIN, (435, 870), "up", visible=False),
        ],
        "steps": [
            # Pre-d1 (448..452.8s): Post-battle stances -> Wadow & Erwin sheath weapons -> Erwin turns left
            {"wait": 75},
            _swap("wadow_bk", "wadow"),
            {"wait": 45},
            _swap("erwin_sw", "erwin"),
            {"wait": 30},
            {"dir": "erwin", "facing": "left", "sync": True},
            {"letterbox": True},
            {"wait": 10},
            _say(dmap, "210001"),
            {"wait": 6},
            # g1->2 (457.0s): Wadow turns right sharply toward Erwin
            {"dir": "wadow", "facing": "right", "sync": True},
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
            {"wait": 16},
            # g6->7 (478.5s): Erwin turns up thoughtfully
            {"dir": "erwin", "facing": "up", "sync": True},
            {"wait": 12},
            _say(dmap, "210007"),
            {"wait": 14},
            _say(dmap, "210008"),
            {"wait": 16},
            # g8->9 (488.8s): Erwin turns back left
            {"dir": "erwin", "facing": "left", "sync": True},
            {"wait": 10},
            _say(dmap, "210009"),
            {"wait": 14},
            _say(dmap, "210010"),
            {"wait": 14},
            _say(dmap, "210011"),
            {"wait": 14},
            _say(dmap, "210012"),
            {"wait": 14},
            _say(dmap, "210013"),
            {"wait": 14},
            _say(dmap, "210014"),
            {"wait": 22},
            # g14->15 (515.0..517.8s): Wadow walks south to (319, 986), Erwin turns down, Wadow turns up to warn him
            {
                "parallel": [
                    {"move": "wadow", "to_pos": (319, 986), "speed": 20},
                    {"wait": 60},
                    {"dir": "erwin", "facing": "down"},
                ]
            },
            {"dir": "wadow", "facing": "up", "sync": True},
            {"wait": 10},
            _say(dmap, "210015"),
            {"wait": 14},
            _say(dmap, "210016"),
            {"wait": 14},
            # Post-d16 (527..529.6s): Wadow leads south offscreen, Erwin follows
            {"letterbox": False},
            {
                "parallel": [
                    {"move": "wadow", "to_pos": (319, 1320), "speed": 20},
                    {"wait": 20},
                    {"move": "erwin", "to_pos": (435, 1320), "speed": 20},
                ]
            },
            {"bgm_fadeout": 60},
        ],
    }


# ---------------------------------------------------------------------------
# 7. Scene 397650401 — 왕의 마음 [550320200.cpk sm5, 21x28]
# ---------------------------------------------------------------------------

def build_397650401(scene_json: dict[str, Any], assets: dict[str, bytes]) -> dict[str, Any]:
    dmap = _dmap(scene_json)
    return {
        "version": ebc.DEFAULT_VERSION,
        "map_id": 5,
        "base_map_cpk": MAP_503202_CPK,
        "start_tile": (10, 13),
        "start_dir": "up",
        "camera": {"pos": (603, 765)},
        "bgm": "la205_town_desertedmetropolis1.acb",  # 400205 (corr 0.903)
        "bgm_fade": 60,
        "fade_in": {"rgb": (0, 0, 0), "speed": 2, "layer": 3, "hold": 20},
        "fade_out": {"rgb": (0, 0, 0), "speed": 2, "layer": 3, "hold": 40},
        "letterbox": False,
        "tellers": _tellers(scene_json),
        "extra_resources": [{"id": 30001, "name": FN_YSHK}],
        "extra_files": {FN_YSHK: assets[FN_YSHK]},
        "actors": [
            _pose("yashka", 200001, 30001, (58, 58), (550, 464), visible=True, layer=3, scale=200),
            _npc("kunshira", 200002, NPC_KUNSHIRA, (406, 638), "down", visible=True),
            _npc("wadow", 200003, NPC_WADOW, (609, 920), "up", visible=True),
            _npc("erwin", 200004, NPC_ERWIN, (551, 980), "up", visible=True),
        ],
        "steps": [
            # Pre-d1 (533.2..538.3s): Wadow enters & moves to right post (696,638); Erwin enters; Kunshira '!' emote!
            {"wait": 48},
            {"move": "wadow", "to_pos": (609, 638), "speed": 22},
            {
                "parallel": [
                    {"move": "wadow", "to_pos": (696, 638), "speed": 22},
                    {"move": "erwin", "to_pos": (551, 754), "speed": 22},
                    {"emote": "kunshira", "kind": "exclamation", "frames": 60, "offset_x": 0, "offset_y": -10},
                ]
            },
            {"dir": "wadow", "facing": "down", "sync": True},
            {"letterbox": True},
            # d1 (538.3..540.9s): Kunshira rushes down (48f) then right (12f) to greet Erwin at (435, 754) while d1 displays
            {
                "parallel": [
                    _say(dmap, "210001"),
                    {"move": "kunshira", "to_pos": (406, 754), "speed": 24},
                    {"wait": 50},
                    {"move": "kunshira", "to_pos": (435, 754), "speed": 24},
                    {"dir": "erwin", "facing": "left"},
                ]
            },
            {"dir": "kunshira", "facing": "right", "sync": True},
            {"wait": 8},
            _say(dmap, "210002"),
            # d3 (547.8s): Wadow glares left at Kunshira immediately
            {"dir": "wadow", "facing": "left", "sync": True},
            _say(dmap, "210003"),
            {"wait": 6},
            # d4 (552.2s): Erwin turns up to King Yashka; Kunshira returns to left post (406, 638) during d4
            {
                "parallel": [
                    _say(dmap, "210004"),
                    {"dir": "erwin", "facing": "up"},
                    {"move": "kunshira", "to_pos": (406, 754), "speed": 24},
                    {"wait": 14},
                    {"move": "kunshira", "to_pos": (406, 638), "speed": 24},
                    {"wait": 50},
                    {"dir": "kunshira", "facing": "down"},
                    {"dir": "wadow", "facing": "down"},
                ]
            },
            {"wait": 10},
            _say(dmap, "210005"),
            {"wait": 14},
            _say(dmap, "210006"),
            {"wait": 14},
            _say(dmap, "210007"),
            {"wait": 14},
            _say(dmap, "210008"),
            {"wait": 4},
            # g8->9 (577.4s): Camera pans left onto Kunshira for inner monologue d9
            {"camera": {"to_pos": (515, 765), "speed": 16}},
            {"wait": 6},
            _say(dmap, "210009"),
            {"wait": 4},
            # g9->10 (582.3s): Camera pans right onto Wadow for inner monologue d10
            {"camera": {"to_pos": (688, 765), "speed": 16}},
            {"wait": 6},
            _say(dmap, "210010"),
            {"wait": 4},
            # g10->11 (587.5s): Camera pans back center
            {"camera": {"to_pos": (603, 765), "speed": 16}},
            {"wait": 8},
            _say(dmap, "210011"),
            {"wait": 14},
            _say(dmap, "210012"),
            {"wait": 14},
            _say(dmap, "210013"),
            {"wait": 12},
            # g13->14 (602.7..603.9s): Dual simultaneous '!' exclamation emotes on Kunshira & Wadow!
            {
                "parallel": [
                    {"emote": "kunshira", "kind": "exclamation", "frames": 65, "offset_x": 0, "offset_y": -10},
                    {"emote": "wadow", "kind": "exclamation", "frames": 65, "offset_x": 0, "offset_y": -10},
                ]
            },
            {"wait": 12},
            _say(dmap, "210014"),
            {"wait": 14},
            # g14->15 (610.5..612.4s): King Yashka '...' silence emote bubble
            {"emote": "yashka", "kind": "silence", "frames": 90, "offset_x": 0, "offset_y": -10},
            {"wait": 14},
            _say(dmap, "210015"),
            {"wait": 12},
            # g15->16 (617.8..619.7s): Kunshira steps right to (464, 638) and faces Yashka (up); Wadow faces left
            {
                "parallel": [
                    {"dir": "wadow", "facing": "left"},
                    {"move": "kunshira", "to_pos": (464, 638), "speed": 18},
                ]
            },
            {"dir": "kunshira", "facing": "up", "sync": True},
            {"wait": 8},
            _say(dmap, "210016"),
            {"wait": 12},
            # g16->17 (622.8..624.2s): Wadow stalks down & left to confront Erwin at (638, 754)
            {"move": "wadow", "to_pos": (696, 754), "speed": 24},
            {"move": "wadow", "to_pos": (638, 754), "speed": 24},
            {"wait": 8},
            _say(dmap, "210017"),
            {"wait": 12},
            # d18 (629.5s): Erwin turns right toward Wadow
            {"dir": "erwin", "facing": "right", "sync": True},
            _say(dmap, "210018"),
            {"wait": 14},
            _say(dmap, "210019"),
            {"wait": 12},
            # g19->20 (638.7s): Wadow steps up to (638, 638) facing Yashka; Erwin turns up
            {
                "parallel": [
                    {"move": "wadow", "to_pos": (638, 638), "speed": 24},
                    {"dir": "erwin", "facing": "up"},
                ]
            },
            {"wait": 10},
            _say(dmap, "210020"),
            {"wait": 12},
            # g20->21 (644.5..645.5s): Wadow backs up south (638 -> 697) still facing up
            {"move": "wadow", "to_pos": (638, 697), "speed": 14, "face_dir": False},
            {"wait": 8},
            _say(dmap, "210021"),
            {"wait": 12},
            # d22 (649.4s): Kunshira turns down; Erwin says farewell
            {"dir": "kunshira", "facing": "down", "sync": True},
            _say(dmap, "210022"),
            {"wait": 12},
            # g22->23 (653.3..665.3s): Erwin leaves -> Kunshira leaves -> Wadow gloom emote & leaves -> camera pans up onto Yashka
            {
                "parallel": [
                    {"dir": "wadow", "facing": "left"},
                    {"move": "erwin", "to_pos": (551, 1180), "speed": 20},
                ]
            },
            {"dir": "wadow", "facing": "down", "sync": True},
            {"move": "kunshira", "to_pos": (522, 638), "speed": 20},
            {"move": "kunshira", "to_pos": (522, 1180), "speed": 20},
            {"emote": "wadow", "kind": "gloom", "frames": 60, "offset_x": 0, "offset_y": -10},
            {"wait": 12},
            {"move": "wadow", "to_pos": (580, 697), "speed": 18},
            {"move": "wadow", "to_pos": (580, 1180), "speed": 18},
            {"camera": {"to_pos": (603, 706), "speed": 10}},
            {"wait": 12},
            _say(dmap, "210023"),  # King Yashka: 좋은 기회로군.
            {"wait": 24},
            {"letterbox": False},
            {"bgm_fadeout": 60},
        ],
    }


# ---------------------------------------------------------------------------
# 8. Scene 397650804 — 신기한 친구 [550320200.cpk sm6, 24x26]
# ---------------------------------------------------------------------------

def build_397650804(scene_json: dict[str, Any], assets: dict[str, bytes]) -> dict[str, Any]:
    dmap = _dmap(scene_json)
    return {
        "version": ebc.DEFAULT_VERSION,
        "map_id": 6,
        "base_map_cpk": MAP_503202_CPK,
        "start_tile": (12, 12),
        "start_dir": "down",
        "camera": {"pos": (724, 718)},
        "bgm": "la205_town_desertedmetropolis1.acb",  # 400205 (corr 0.922)
        "bgm_fade": 60,
        "fade_in": {"rgb": (255, 255, 255), "speed": 2, "layer": 3, "hold": 20},  # white fade-in from flashback 803
        "fade_out": {"rgb": (0, 0, 0), "speed": 2, "layer": 3, "hold": 40},
        "letterbox": True,
        "tellers": {**_tellers(scene_json), 100002: "피나", 100005: "사쿠라"},
        "extra_resources": [
            {"id": 30001, "name": FN_FINA},
            {"id": 30002, "name": FN_FNKN},
        ],
        "extra_files": {
            FN_FINA: assets[FN_FINA],
            FN_FNKN: assets[FN_FNKN],
        },
        "actors": [
            _npc("sakura", 200001, NPC_SAKURA, (612, 522), "right", visible=True),
            _obj_walk("fina", 200002, 30001, (590, 625), visible=True),
            _npc("kunshira", 200003, NPC_KUNSHIRA, (711, 550), "left", visible=True),
            _npc("wadow", 200004, NPC_WADOW, (724, 628), "up", visible=True),
            _pose("fina_kn", 200005, 30002, (58, 58), (654, 624), visible=False),
        ],
        "steps": [
            {"dir": "fina", "facing": "right", "sync": True},
            {"wait": 24},
            _say(dmap, "210001"),  # Fina: 뭐야…
            {"wait": 16},
            # g1->2 (1482.3s): Sakura turns down, Wadow turns left
            {
                "parallel": [
                    {"dir": "sakura", "facing": "down"},
                    {"dir": "wadow", "facing": "left"},
                ]
            },
            {"wait": 10},
            _say(dmap, "210002"),
            {"wait": 14},
            # g2->3 (1488.0s): Kunshira turns down
            {"dir": "kunshira", "facing": "down", "sync": True},
            {"wait": 8},
            _say(dmap, "210003"),
            {"wait": 14},
            _say(dmap, "210004"),
            {"wait": 14},
            # d5 (1494.5..1497.2s): Fina rushes right to Wadow and kneels to pet him during d5!
            {
                "parallel": [
                    _say(dmap, "210005"),
                    {"wait": 60},
                    {"move": "fina", "to_pos": (648, 625), "speed": 24},
                    {"wait": 18},
                    _swap("fina", "fina_kn"),
                ]
            },
            {"wait": 6},
            _say(dmap, "210006"),  # Wadow: 그만해!
            {"wait": 30},
            # g6->7 (1503.0..1507.5s): Fina stands up, Wadow flinches right and bolts south offscreen, Fina chases!
            _swap("fina_kn", "fina"),
            {"dir": "fina", "facing": "right", "sync": True},
            {"move": "wadow", "to_pos": (739, 628), "speed": 18, "face_dir": False},
            {
                "parallel": [
                    {"move": "wadow", "to_pos": (739, 1280), "speed": 28},
                    {"wait": 24},
                    {"dir": "fina", "facing": "down"},
                    {"wait": 30},
                    {"move": "fina", "to_pos": (648, 1280), "speed": 24},
                ]
            },
            {"wait": 18},
            _say(dmap, "210007"),  # Sakura: …….
            {"wait": 14},
            _say(dmap, "210008"),  # Sakura: 그 '헤스의 파괴자' 전설…
            {"wait": 16},
            # g8->9 (1515.6s): Kunshira turns left toward Sakura
            {"dir": "kunshira", "facing": "left", "sync": True},
            {"wait": 10},
            _say(dmap, "210009"),  # Kunshira: ?
            {"wait": 16},
            # g9->10 (1520.3s): Sakura turns right toward Kunshira
            {"dir": "sakura", "facing": "right", "sync": True},
            {"wait": 10},
            _say(dmap, "210010"),  # Sakura: 아니……
            {"wait": 32},
            # Post-d10 (1525..1528.8s): Both Sakura & Kunshira walk south offscreen
            {"letterbox": False},
            {"dir": "sakura", "facing": "down", "sync": True},
            {"wait": 18},
            {
                "parallel": [
                    {"move": "kunshira", "to_pos": (711, 1020), "speed": 20},
                    {"wait": 24},
                    {"move": "sakura", "to_pos": (612, 1020), "speed": 20},
                ]
            },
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
        if not pfn.startswith("c765p1_") or len(pfn) > 15:
            raise RuntimeError(f"{cpk_path.name}: custom PNG {pfn!r} violates c765p1_ prefix or <=15 char rule")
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

    teller_lines = [ln for ln in raw_teller.split("\r\n") if ln]
    for line in teller_lines:
        if line.count(",") != 1:
            raise RuntimeError(f"{cpk_path.name}: unsafe ASCII comma in teller line: {line!r}")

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
    ap.add_argument("--only", nargs="*", default=None, help="Optional scene stem(s) to rebuild")
    args = ap.parse_args()

    scenes_by_id = load_all_765_dialogues()
    assets = build_all_custom_assets()

    sub_503202 = ebc.load_submaps_from_map_cpk(MAP_503202_CPK)
    sub_503103 = ebc.load_submaps_from_map_cpk(MAP_503103_CPK)
    sub_503102 = ebc.load_submaps_from_map_cpk(MAP_503102_CPK)

    out_dir: Path = args.out_dir
    out_dir.mkdir(parents=True, exist_ok=True)

    jobs: list[tuple[str, dict[str, Any], Path, list[str], list[tuple[int, int, int]], list[int]]] = [
        ("397650101", build_397650101(scenes_by_id["397650101"], assets), TEMPLATE_5FILE, [FN_FINA, FN_WDGR], sub_503202, [6]),
        ("397650201", build_397650201(scenes_by_id["397650201"], assets), TEMPLATE_4FILE, [FN_EWBW], sub_503103, [1]),
        ("397650202", build_397650202(scenes_by_id["397650202"], assets), TEMPLATE_4FILE, [FN_KSD1], sub_503103, [11]),
        ("397650203", build_397650203(scenes_by_id["397650203"], assets), TEMPLATE_5FILE, [FN_KSD1, FN_KSD2], sub_503103, [12]),
        ("397650301", build_397650301(scenes_by_id["397650301"]), TEMPLATE_3FILE, [], sub_503202, [0]),
        ("397650302", build_397650302(scenes_by_id["397650302"], assets), TEMPLATE_5FILE, [FN_WDBK, FN_EWSW], sub_503102, [0]),
        ("397650401", build_397650401(scenes_by_id["397650401"], assets), TEMPLATE_4FILE, [FN_YSHK], sub_503202, [5]),
        ("397650804", build_397650804(scenes_by_id["397650804"], assets), TEMPLATE_5FILE, [FN_FINA, FN_FNKN], sub_503202, [6]),
    ]

    only_set = set(args.only) if args.only else None
    total_rows = 0
    expected_total = 0
    for stem, spec, tpl, pngs, exp_submaps, active_mids in jobs:
        if only_set is not None and stem not in only_set:
            continue
        cpk_out = ebc.build_scene_cpk(stem, spec, out_dir / f"{stem}.cpk", template_cpk=tpl)
        rep = verify_cpk_roundtrip(cpk_out, stem, pngs, exp_submaps, active_mids)
        total_rows += rep["text_rows"]
        expected_total += len(scenes_by_id[stem]["dialogue"])
        print(f"PASS {stem}.cpk:", json.dumps(rep, ensure_ascii=False))

    if total_rows != expected_total:
        raise RuntimeError(f"Dialogue count mismatch: compiled {total_rows} != JSON {expected_total}")
    print(f"ALL 8 AREA-765 STDMAP CPKs VERIFIED ({total_rows}/{expected_total} dialogues, 0 JP chars, 0 transition flags).")


if __name__ == "__main__":
    main()
