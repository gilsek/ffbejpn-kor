#!/usr/bin/env python3
"""Compile Area 806 (신비한 숲의 사자 / 不思議の森の獅子 · Elephim) Part 2 scenes (Stages 5-8).

All 11 scenes run on approved custom map CPK `build/out/story_reconstruct/806/29820100.cpk`
and output to `build/out/story_reconstruct/806/cpks/398060xxx.cpk`:
  1.  398060501.cpk (St5 무리에서 떨어진 엘프:  sm11,                        25 dlgs, BGM 400302->400305)
  2.  398060502.cpk (St5 도주:                 sm12 [EN ref],               14 dlgs, BGM 400104)
  3.  398060503.cpk (St5 떠나가는 사자:         sm12->sm11->sm13,            21 dlgs, BGM 400107->400104->400311)
  4.  398060601.cpk (St6 견습 마도사의 결의:     sm13,                         7 dlgs, BGM 400317)
  5.  398060602.cpk (St6 신기한 요리:           sm14->sm15->sm16->sm15,      26 dlgs, BGM 400304->400212)
  6.  398060701.cpk (St7 누군가에게 기대는 날:   sm14->sm10[fb]->sm14->sm16,  11 dlgs, BGM 400206)
  7.  398060702.cpk (St7 끝없는 호인:           sm17,                        18 dlgs, BGM 400302->400310->400305)
  8.  398060801.cpk (St8 깨어진 약속:           sm17,                        12 dlgs, BGM 400305->400320)
  9.  398060802.cpk (St8 강한 사자:             sm17,                        12 dlgs, BGM 400320->400315)
  10. 398060803.cpk (St8 열세:                 sm17,                        12 dlgs, BGM 400320->400319)
  11. 398060804.cpk (St8 그리고 태어난 요정담:   sm18->sm21->sm20->sm19->sm20->sm00, 48 dlgs, BGM 400319->400302->400201)

Total: 206/206 verbatim KO dialogue lines from 806_s5_s6_dialogues.json (93) + 806_s7_s8_dialogues.json (113).
Unique CCTextureCache-safe asset prefix: `c806p2_` (<= 15 chars, zero collisions).

Usage:
  PYTHONIOENCODING=utf-8 python -I -X utf8 build/make_806_part2_cpks.py
"""
from __future__ import annotations

import argparse
import io
import json
import re
import sys
from pathlib import Path
from typing import Any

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
import qa_story_episode as qse  # noqa: E402
import qa_story_gate1 as gate1  # noqa: E402
from make_806_effects import (  # noqa: E402
    add_ambience, black_magic, fairy_aura, project_aura, transform_smoke, verify_transitions,
)
from story_backgrounds.fields.field_806 import (  # noqa: E402
    DOOR_POS, DOOR_SIZE, PARTITION_POS, PARTITION_SIZE, RUG_INSET, STUDY_HZ, STUDY_PHASES, STUDY_SIZE,
    dining_partition, event_height, narration_backdrop, study_cushion, study_door, study_lamp,
    study_lighting, study_seats, sword_pose,
)

DIALOGUES_DIR = ROOT / "translations" / "story-reconstruct"
OUT_806_DIR = ROOT / "build" / "out" / "story_reconstruct" / "806"
OUT_CPKS_DIR = OUT_806_DIR / "cpks"
MAP_298201_CPK = OUT_806_DIR / "29820100.cpk"

# Clean CriWare templates (Sorted=1, CpkMode=2, Align=8)
TEMPLATE_3FILE = JP_PACK / "737060701.cpk"  # 0 PNG slots
TEMPLATE_4FILE = JP_PACK / "111010101.cpk"  # 1 PNG slot (16 chars)
TEMPLATE_5FILE = JP_PACK / "122010204.cpk"  # 2 PNG slots (16 chars)

# Unique CCTextureCache-safe PNG filenames (prefix c806p2_, <= 15 chars!)
FN_POSE = "c806p2_pose.png"   # 464x406 JP poses, including the 0508 knife walk and raised sword
FN_PROP = "c806p2_prop.png"   # map and NPC props, narration, study light

# Verified .acb BGM filenames in D:\Downloads\ffbejpdata\ffbejpdata
BGM_WRONGNESS = "la104_event_wrongness.acb"             # 400104
BGM_EMERGENCY = "la107_event_emergency.acb"             # 400107
BGM_VILLAGE = "la201_town_village.acb"                  # 400201
BGM_BORD1 = "la206_town_bord1.acb"                      # 400206
BGM_TOWN_O = "la212_la2_a004_town_O.acb"                # 400212
BGM_FOREST1 = "la302_dungeon_forest1.acb"               # 400302
BGM_TOWER1 = "la304_dungeon_tower1.acb"                 # 400304
BGM_GRASS1 = "la305_dungeon_grass1.acb"                 # 400305
BGM_BOG1 = "la310_dungeon_bog1.acb"                     # 400310
BGM_ASHES1 = "la311_dungeon_ashes1.acb"                 # 400311
BGM_MOUNTAINS1 = "la315_dungeon_mountains1.acb"         # 400315
BGM_RUINS1 = "la317_dungeon_ruins1.acb"                 # 400317
BGM_THUNDER_MT = "la319_dungeon_thunder_mountains1.acb" # 400319
BGM_FORTRESS1 = "la320_dungeon_fortress1.acb"           # 400320

# Verified native NPC IDs (100% matched against npc1.cpk & native JP 3219010702.cpk!)
NPC_ELEPHIM = 100015700       # 58x116 (232x464) Elephim
NPC_LEOPOLD = 100015800       # 58x116 (232x464) Leopold (Lion)
NPC_LEOPOLD_TOAD = 100015850  # 58x58  (232x232) Leopold (Toad)
NPC_MAGNA = 100015900         # 58x58  (232x232) Magna
NPC_FORELSKET = 100016000     # 58x116 (232x464) Forelsket
NPC_MEDIENA = 100012700       # 58x58  (232x232) Mediena
NPC_BOMB = 900103700          # 58x58, EN 2038.8..2040.13

# Verified native 804 epilogue NPCs (100% matched against npc1.cpk)
NPC_MOTHER = 200101110        # 58x58 Long brown hair, blue dress (Mother in sm00)
NPC_DAUGHTER = 200101500      # 58x58 Brown-pink pigtails, pink skirt (Daughter in sm00 & story kid)
NPC_FATHER = 200101200        # 58x58 Bearded man, red vest (Leopold's father at palace gate)
NPC_ELDER = 200101600         # 58x58 Old man with cane (sm20 town elder)
NPC_BUTLER = 200102600        # 58x58 Gray-haired butler in black suit (sm19 palace)
NPC_TWN_MAN = 200102000       # 58x58 Dark-haired man in white apron
NPC_TWN_BLNDM = 200101010     # 58x58 Blond man in green shirt
NPC_TWN_GRNW = 200101100      # 58x58 Blonde ponytail woman in green skirt
NPC_TWN_BLNDW = 200101130     # 58x58 Blonde woman in pink top
NPC_KID_GIRL2 = 200101510     # 58x58 Blonde pigtails teal-dress girl
NPC_KID_BOY2 = 200101410      # 58x58 Red-hair boy in blue

# Pose atlas cell coordinates in FN_POSE
POSE_FOREL_CLEAV = (0, 0)     # Forelsket holding giant cleaver (3219010301/npc100016001 116,116 58x116)
POSE_FOREL_PAN = (116, 0)     # Forelsket holding ladle/pan (3219010301/npc100016001 58,116 58x116)
POSE_MAGNA_CAST = (232, 0)    # Magna crescent staff cast stance (3219010301/npc100015901 0,0 116x58)
POSE_MAGNA_DOWN = (348, 0)    # Magna downed lying pose (3219010301/npc100015901 0,58 58x58)
POSE_MEDIE_CAST1 = (0, 116)   # Mediena elemental casting pose 1 (3219010301/npc100012701 0,58 116x116)
POSE_MEDIE_CAST2 = (116, 116) # Mediena elemental casting pose 2 (3219010301/npc100012701 116,58 116x116)
POSE_LEO_SWORD = (232, 116)   # JP 2417.3 and 2459.6, one 116x216 frame at native scale
POSE_FOREL_APPROACH = (0, 290)  # 4 down-facing frames with the knife on his shoulder
POSE_MAGNA_SIT = (0, 232)     # 3219010301/npc100015901 116,0 58x58
POSE_MAGNA_BRACE = (58, 232)  # 3219010301/npc100015901 174,0 58x58

# Original prop rects in the top-left 512x256 of FN_PROP:
PROP_TABLE_XY = (0, 0)        # 286x130 sm15 dining table tablecloth mask (scale=100, layer=3)
PROP_TABLE_SZ = (286, 130)
PROP_RUG_XY = (296, 0)        # First opaque row starts below the cushions.
PROP_RUG_SZ = (76, 64)
PROP_CUSH_XY = (296, 72)      # 64x44 white floor cushion (scale=100, layer=1)
PROP_CUSH_SZ = (64, 44)
PROP_MOTHER_SIT_XY = (0, 136) # 58x58 Mother seated facing left on cushion (scale=186, layer=2)
PROP_DAUGHT_SIT_XY = (64, 136)# 58x58 Daughter seated facing right on cushion (scale=186, layer=2)
PROP_DARK_XY = (384, 0)       # 128x224 JP backdrop for the flash and narration
PROP_DARK_SZ = (128, 224)
PROP_LAMP_XY = (128, 136)     # 160x60 floor, lamp on/off at the same world position
PROP_UNLIT_XY = (128, 196)
PROP_DOOR_XY = (520, 0)
PROP_GLOW_XY = (728, 0)
PROP_PARTITION_XY = (896, 0)
STUDY_COLUMNS = 9


def _light_xy(phase: int) -> tuple[int, int]:
    row, col = divmod(phase, STUDY_COLUMNS)
    return col * STUDY_SIZE[0], 256 + row * STUDY_SIZE[1]

# Unique revisit switch IDs registered in F_SWITCH_MST (always reset to 0 before end_scene!)
SWITCH_602 = 19100043
SWITCH_701 = 19100044
SWITCH_804 = 19100045

# The two battles use the same camera. Elephim is one half-tile farther
# up the path after the second thunder strike (JP 2477.4..2479.2).
ELEPHIM_PATH = (492, 450)
ELEPHIM_RECOIL = (492, 421)
ELEPHIM_DUEL = (494, 392)

_JP_CHAR_RE = re.compile(r"[\u3040-\u309f\u30a0-\u30ff\u4e00-\u9fff]")
_NAME_TAG_RE = re.compile(r"<name=(\d+)>", re.IGNORECASE)


# ---------------------------------------------------------------------------
# Coordinate, Actor, and VFX Helpers
# ---------------------------------------------------------------------------

def _p58(cx: float, cy: float) -> tuple[int, int]:
    """Convert world visual center (wx, wy) -> top-left pos for a 58x58 scale=186 NPC."""
    return (int(round(cx - 54.0)), int(round(cy - 58.0)))


def _p58x116(cx: float, cy: float) -> tuple[int, int]:
    """Convert world visual center (wx, wy) -> top-left pos for Area 806 58x116 scale=186 NPCs
    (Elephim/Leopold/Forelsket occupy rows 52..114 inside each 116px cell -> body center at y≈84*1.86=156)."""
    return (int(round(cx - 54.0)), int(round(cy - 156.0)))


def _p116(cx: float, cy: float) -> tuple[int, int]:
    """Convert world visual center (wx, wy) -> top-left pos for a 116x116 scale=186 actor."""
    return (int(round(cx - 108.0)), int(round(cy - 108.0)))


def _p116_tall(cx: float, cy: float) -> tuple[int, int]:
    """Convert world visual center (wx, wy) -> top-left pos for a 58x116-in-116x116 tall pose (Forelsket/Leopold)."""
    return (int(round(cx - 108.0)), int(round(cy - 156.0)))


def _npc(
    name: str,
    eid: int,
    npc_id: int,
    pos: tuple[int, int],
    facing: str = "down",
    size: tuple[int, int] = (58, 58),
    visible: bool = True,
    layer: int = 2,
    scale: int = 186,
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
        "scale": scale,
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
    size: tuple[int, int] = (116, 116),
    image_xy: tuple[int, int] = (0, 0),
    visible: bool = True,
    layer: int = 2,
    scale: int = 186,
    revers: int = 0,
) -> dict[str, Any]:
    d: dict[str, Any] = {
        "name": name,
        "event_id": eid,
        "image_id": image_id,
        "image_x": int(image_xy[0]),
        "image_y": int(image_xy[1]),
        "size": size,
        "pos": pos,
        "dir": "down",  # Gate 1 invariant: EVENT_TYPE_OBJECT dir MUST be 0 ("down")
        "visible": visible,
        "scale": scale,
        "layer": layer,
    }
    if revers:
        d["revers"] = revers
    return d


def _bmb(
    group: str,
    effect_id: int,
    name: str,
    x: int,
    y: int,
    scale: int = 100,
    layer: int = 7,
    loop: int = 0,
) -> dict[str, Any]:
    return {
        "raw_cmd": {
            "op": "play_bishamon",
            "group": str(group),
            "effect_id": int(effect_id),
            "name": str(name),
            "x": int(x),
            "y": int(y),
            "layer": int(layer),
            "loop": int(loop),
            "scale": int(scale),
            "flag": 0,
        }
    }


def _stop_bmb(effect_id: int) -> dict[str, Any]:
    return {"raw_cmd": {"op": "stop_bishamon", "effect_id": int(effect_id)}}


def _move_map_cmd(map_id: int, tx: int, ty: int, facing: int = ebc.DIR_DOWN) -> dict[str, Any]:
    return {"raw_cmd": {"op": "move_map", "map_id": int(map_id), "x": int(tx), "y": int(ty), "dir": int(facing)}}


def _set_switch(switch_id: int, enable: int) -> dict[str, Any]:
    return {"raw_cmd": {"op": "set_switch", "switch_id": int(switch_id), "enable": int(enable)}}


def load_part2_dialogues() -> dict[str, dict[str, Any]]:
    out: dict[str, dict[str, Any]] = {}
    for fn in ("806_s5_s6_dialogues.json", "806_s7_s8_dialogues.json"):
        raw = json.loads((DIALOGUES_DIR / fn).read_text(encoding="utf-8"))
        for s in raw["scenes"]:
            out[str(s["scene_id"])] = s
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
        if "," in lbl:
            raise ValueError(f"ASCII comma in teller {k}: {lbl!r}")
        used[int(k)] = lbl
    for row in scene_json["dialogue"]:
        ev_txt = str(row["ko_event_text"])
        for m in _NAME_TAG_RE.finditer(ev_txt):
            tid = int(m.group(1))
            if tid not in used:
                lbl = str(row["teller_ko"])
                if _JP_CHAR_RE.search(lbl) or "," in lbl:
                    raise ValueError(f"Unsafe teller {tid}: {lbl!r}")
                used[tid] = lbl
    return used


def _say(dmap: dict[str, dict[str, Any]], row_id: str) -> dict[str, Any]:
    """Use verified ko_event_text verbatim 1:1 (zero modification)."""
    row = dmap[row_id]
    txt = ebc.sanitize_ko_text(str(row["ko_event_text"]))
    if _JP_CHAR_RE.search(txt):
        raise ValueError(f"Japanese character found in {row_id}: {txt!r}")
    if "," in txt:
        raise ValueError(f"Unsafe ASCII comma in {row_id}: {txt!r}")
    return {"say": txt, "text_id": int(row_id)}


# ---------------------------------------------------------------------------
# Deterministic Custom Asset Builders (100% genuine JP CPK art + 29820100.cpk)
# ---------------------------------------------------------------------------

def _png_bytes(rgba: np.ndarray) -> bytes:
    buf = io.BytesIO()
    Image.fromarray(rgba, mode="RGBA").save(buf, format="PNG")
    return buf.getvalue()


def _load_cpk_png(cpk_name: str, filename: str) -> Image.Image:
    cpk_path = JP_PACK / cpk_name
    try:
        got = qse.extract_cpk_files(cpk_path, {filename})
        data = got[filename]
        Image.open(io.BytesIO(data)).verify()
        return Image.open(io.BytesIO(data)).convert("RGBA")
    except Exception:
        pack = cpk.Cpk.load_bytes(cpk_path.read_bytes(), encoding="cp932")
        for e in pack.file_infos():
            if e.filename.lower() == filename.lower():
                return Image.open(io.BytesIO(pack.file_bytes(e.toc_index))).convert("RGBA")
        raise FileNotFoundError(f"{filename} not found in {cpk_path}")


def _place_in_116(sheet: Image.Image, x0: int, y0: int, w: int, h: int, dst_x: int | None = None, dst_y: int | None = None) -> np.ndarray:
    crop = sheet.crop((x0, y0, x0 + w, y0 + h))
    cell = Image.new("RGBA", (116, 116), (0, 0, 0, 0))
    dx = (116 - w) // 2 if dst_x is None else dst_x
    dy = (116 - h) // 2 if dst_y is None else dst_y
    cell.alpha_composite(crop, (dx, dy))
    return np.array(cell, dtype=np.uint8)


def build_custom_assets() -> dict[str, bytes]:
    """Build the two atlases from JP sprites, map cells and the dark narration field."""
    forel_p = _load_cpk_png("3219010301.cpk", "npc100016001.png")
    magna_p = _load_cpk_png("3219010301.cpk", "npc100015901.png")
    medie_p = _load_cpk_png("3219010301.cpk", "npc100012701.png")
    mom_sit, dau_sit = study_seats(_load_cpk_png)

    atlas = np.zeros((406, 464, 4), dtype=np.uint8)
    # Row 0: Forelsket cleaver, Forelsket pan, Magna casting staff, Magna downed
    atlas[0:116, 0:116] = _place_in_116(forel_p, 116, 116, 58, 116, dst_x=29, dst_y=0)
    atlas[0:116, 116:232] = _place_in_116(forel_p, 58, 116, 58, 116, dst_x=29, dst_y=0)
    atlas[0:116, 232:348] = _place_in_116(magna_p, 0, 0, 116, 58, dst_x=0, dst_y=29)
    atlas[0:116, 348:464] = _place_in_116(magna_p, 0, 58, 58, 58, dst_x=29, dst_y=29)
    # Row 1: Mediena cast 1, Mediena cast 2, Leopold sword-up, Forelsket shocked hat
    atlas[116:232, 0:116] = _place_in_116(medie_p, 0, 58, 116, 116, dst_x=0, dst_y=0)
    atlas[116:232, 116:232] = _place_in_116(medie_p, 116, 58, 116, 116, dst_x=0, dst_y=0)
    atlas[116:332, 232:348] = sword_pose()
    atlas[116:232, 348:464] = _place_in_116(forel_p, 0, 0, 58, 116, dst_x=29, dst_y=0)
    # JP 1644..1744: Magna crouches, then sits back with his hands on the ground.
    atlas[232:290, :116] = np.asarray(magna_p.crop((116, 0, 232, 58)))
    # JP 1655..1715: raising the blade changes all four walking frames.
    atlas[290:406, :232] = np.asarray(forel_p.crop((0, 0, 232, 116)))

    # Keep one identical prop texture in the two CPKs sharing its cache key.
    mcache = qse.MapCache(JP_PACK)
    sm15_bgr, _ = mcache.get(MAP_298201_CPK, 15)
    sm00_bgr, _ = mcache.get(MAP_298201_CPK, 0)

    w, h = STUDY_SIZE
    prop = np.zeros((_light_xy(STUDY_PHASES - 1)[1] + h, STUDY_COLUMNS * w, 4), dtype=np.uint8)
    # Dining tablecloth strip from sm15 (x=352..638, y=517..647 -> 286x130)
    tbl_rgb = sm15_bgr[517 : 517 + 130, 352 : 352 + 286, ::-1]
    prop[0:130, 0:286, :3] = tbl_rgb
    prop[0:130, 0:286, 3] = 255
    # Clean red rug cover patch from sm00 below the book (x=512..588, y=724..788 -> 76x64)
    rug_rgb = sm00_bgr[724 : 724 + 64, 512 : 512 + 76, ::-1]
    prop[0:64, 296 : 296 + 76, :3] = rug_rgb
    prop[RUG_INSET:64, 296 : 296 + 76, 3] = 255
    prop[72:116, 296:360] = study_cushion()
    prop[136:194, :58] = np.asarray(mom_sit)
    prop[136:194, 64:122] = np.asarray(dau_sit)
    prop[:224, 384:512] = narration_backdrop()
    floor, lighting = study_lighting(prop[0, 384, :3])
    lamp, glow = study_lamp(sm00_bgr[944:1004, 382:542, ::-1], floor)
    prop[136:196, 128:288, :3] = lamp
    prop[136:196, 128:288, 3] = 255
    prop[196:256, 128:288] = floor
    x, y = PROP_DOOR_XY
    prop[y:y+DOOR_SIZE[1], x:x+DOOR_SIZE[0]] = study_door()
    x, y = PROP_GLOW_XY
    prop[y:y+60, x:x+160] = glow
    x, y = PROP_PARTITION_XY
    prop[y:y+PARTITION_SIZE[1], x:x+PARTITION_SIZE[0]] = dining_partition()
    for i, cell in enumerate(lighting):
        x, y = _light_xy(i)
        prop[y:y+h, x:x+w] = cell

    return {
        FN_POSE: _png_bytes(atlas),
        FN_PROP: _png_bytes(prop),
    }


# ---------------------------------------------------------------------------
# Multi-chunk document merger
# ---------------------------------------------------------------------------

def merge_chunk_specs(
    chunks: list[dict[str, Any]],
    extra_resources: list[dict[str, Any]],
    extra_files: dict[str, bytes],
    tellers: dict[int, str],
) -> dict[str, Any]:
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
        project_aura(director["pages"][0]["script"])
        if ch.get("ambience", True):
            add_ambience(mid, director["pages"][0]["script"])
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
        dirs.sort(key=lambda d: int(d["event_id"]))
        acts = [actors_by_mid[mid][k] for k in sorted(actors_by_mid.get(mid, {}))]
        merged_maps.append({
            "map_id": mid,
            "width": m["width"],
            "height": event_height(mid, m["height"]),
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
# Scene 1: 398060501 — 무리에서 떨어진 엘프 (sm11, 25 dlgs, BGM 400302->400305)
# ---------------------------------------------------------------------------

def build_398060501(scene_json: dict[str, Any]) -> dict[str, Any]:
    dm = _dmap(scene_json)
    tellers = _tellers(scene_json)

    spec = {
        "version": ebc.DEFAULT_VERSION,
        "map_id": 11,
        "base_map_cpk": MAP_298201_CPK,
        "start_tile": (9, 14),
        "start_dir": "up",
        "camera": {"pos": (550, 856)},
        "bgm": BGM_FOREST1,
        "bgm_fade": 30,
        "fade_in": {"rgb": (0, 0, 0), "speed": 2, "layer": 3, "hold": 24},
        "fade_out": {"rgb": (0, 0, 0), "speed": 2, "layer": 3, "hold": 40},
        "letterbox": True,
        "actors": [
            _npc("leopold", 200001, NPC_LEOPOLD, _p58x116(487, 940), "up", size=(58, 116), visible=True),
            _npc("magna", 200002, NPC_MAGNA, _p58(603, 940), "up", size=(58, 58), visible=True),
            _npc("forel", 200003, NPC_FORELSKET, _p58x116(610, 440), "down", size=(58, 116), visible=False),
        ],
        "steps": [
            # Intro: Leopold & Magna walk up into lost_woods_west clearing
            {"parallel": [
                {"move": "leopold", "to_pos": _p58x116(487, 777), "speed": 14},
                {"move": "magna", "to_pos": _p58(603, 745), "speed": 14},
            ]},
            {"dir": "leopold", "facing": "up"},
            {"dir": "magna", "facing": "up", "sync": True},
            {"wait": 14},
            _say(dm, "210001"),
            {"dir": "leopold", "facing": "right", "sync": True},
            {"wait": 16},
            {"dir": "leopold", "facing": "up", "sync": True},
            _say(dm, "210002"),
            {"wait": 14},
            _say(dm, "210003"),
            # d04..d05: Leopold steps left to (455, 776) facing right, Magna turns left
            {"parallel": [
                {"move": "leopold", "to_pos": _p58x116(455, 776), "speed": 12},
                {"dir": "magna", "facing": "left"},
            ]},
            {"dir": "leopold", "facing": "right", "sync": True},
            {"wait": 10},
            _say(dm, "210004"),
            {"wait": 10},
            # JP 1438.35: the gust interrupts Leopold. The music stays out
            # through Forelsket's arrival and the approach on line 11.
            {"parallel": [
                _say(dm, "210005"),
                {"wait": 75},
                {"se": 379},
                {"bgm_fadeout": 60},
            ]},
            {"dir": "leopold", "facing": "down"},
            {"dir": "magna", "facing": "down", "sync": True},
            {"emote": "leopold", "kind": "question", "frames": 50, "offset_x": 0, "offset_y": -10},
            {"camera": {"to_pos": (550, 1042), "speed": 18}},
            {"wait": 10},
            _say(dm, "210006"),
            # Forelsket peeks out behind them from north-right bushes (600, 495)
            {"show": "forel"},
            {"move": "forel", "to_pos": _p58x116(600, 495), "speed": 14},
            {"wait": 10},
            _say(dm, "210007"),
            # Gap d07->d08 (4.2s): Camera pans back up to (550, 810), Forelsket approaches to (545, 582), duo turns up & jumps back!
            {"parallel": [
                {"camera": {"to_pos": (550, 810), "speed": 18}},
                {"move": "forel", "to_pos": _p58x116(545, 582), "speed": 14},
            ]},
            {"dir": "forel", "facing": "down", "sync": True},
            {"parallel": [
                {"move": "leopold", "to_pos": _p58x116(459, 835), "speed": 26, "face_dir": False},
                {"move": "magna", "to_pos": _p58(603, 807), "speed": 26, "face_dir": False},
            ]},
            {"dir": "leopold", "facing": "up"},
            {"dir": "magna", "facing": "up", "sync": True},
            {"wait": 8},
            _say(dm, "210008"),
            {"wait": 10},
            _say(dm, "210009"),
            {"wait": 10},
            _say(dm, "210010"),
            {"wait": 10},
            # JP 1468.65..1470.4: cross to the right, then approach during d11.
            {"parallel": [
                _say(dm, "210011"),
                {"move": "leopold", "to_pos": _p58x116(516, 749), "speed": 16, "axis_order": 1},
            ]},
            {"dir": "leopold", "facing": "up", "sync": True},
            {"bgm": BGM_GRASS1, "fade": 20},
            _say(dm, "210012"),
            {"wait": 10},
            _say(dm, "210013"),
            # d14..d15: Magna steps up slightly to (603, 777)
            {"move": "magna", "to_pos": _p58(603, 777), "speed": 14},
            {"dir": "magna", "facing": "up", "sync": True},
            _say(dm, "210014"),
            {"wait": 10},
            _say(dm, "210015"),
            {"dir": "leopold", "facing": "right", "sync": True},
            _say(dm, "210016"),
            {"dir": "magna", "facing": "left", "sync": True},
            _say(dm, "210017"),
            {"dir": "leopold", "facing": "up"},
            {"dir": "magna", "facing": "up", "sync": True},
            _say(dm, "210018"),
            {"wait": 10},
            _say(dm, "210019"),
            # Gap d19->d20 (4.5s): Forelsket walks closer to (545, 641), silence (...) emote
            {"move": "forel", "to_pos": _p58x116(545, 641), "speed": 12},
            {"dir": "forel", "facing": "down", "sync": True},
            {"emote": "forel", "kind": "silence", "frames": 60, "offset_x": 0, "offset_y": -10},
            {"wait": 45},
            _say(dm, "210020"),
            # d21: Leopold backs off slightly to (514, 780)
            {"move": "leopold", "to_pos": _p58x116(514, 780), "speed": 14, "face_dir": False},
            {"dir": "leopold", "facing": "up", "sync": True},
            _say(dm, "210021"),
            {"wait": 10},
            _say(dm, "210022"),
            {"wait": 10},
            _say(dm, "210023"),
            {"wait": 10},
            _say(dm, "210024"),
            # Gap d24->d25 (3.5s): Magna sweat emote (1533.8s)
            {"wait": 14},
            {"emote": "magna", "kind": "sweat", "frames": 55, "offset_x": 0, "offset_y": -10},
            {"wait": 45},
            _say(dm, "210025"),
            {"wait": 45},
            {"letterbox": False},
            {"bgm_fadeout": 60},
        ],
    }
    return merge_chunk_specs(
        [{"spec": spec, "director_eid": 200000, "strip_end_scene": False}],
        [],
        {},
        tellers,
    )


# ---------------------------------------------------------------------------
# Scene 2: 398060502 — 도주 (sm12 [EN ref], 14 dlgs, BGM 400104)
# ---------------------------------------------------------------------------

def _knife_walk(name, eid, pos, visible=True):
    return dict(_obj(name, eid, 1, pos, (58, 116), POSE_FOREL_APPROACH, visible=visible),
                anime_pattern=4, anime_frame=20)


def build_398060502(scene_json: dict[str, Any], assets: dict[str, bytes]) -> dict[str, Any]:
    dm = _dmap(scene_json)
    tellers = _tellers(scene_json)
    extra_res = [{"id": 1, "name": FN_POSE}]

    spec = {
        "version": ebc.DEFAULT_VERSION,
        "map_id": 12,
        "base_map_cpk": MAP_298201_CPK,
        "start_tile": (10, 14),
        "start_dir": "up",
        "camera": {"pos": (552, 800)},
        "bgm": BGM_WRONGNESS,
        "bgm_fade": 30,
        "fade_in": {"rgb": (0, 0, 0), "speed": 2, "layer": 3, "hold": 24},
        "fade_out": {"rgb": (0, 0, 0), "speed": 2, "layer": 3, "hold": 40},
        "letterbox": True,
        "actors": [
            _npc("leopold", 200001, NPC_LEOPOLD, _p58x116(488, 834), "up", size=(58, 116), visible=True),
            _npc("magna", 200002, NPC_MAGNA, _p58(604, 810), "up", size=(58, 58), visible=True),
            _npc("forel", 200003, NPC_FORELSKET, (492, 569), "up", size=(58, 116)),
            # Adjacent cells of the existing pose atlas are the upstroke and downstroke.
            dict(_obj("forel_clv", 200004, 1, (438, 490), (116, 116), POSE_FOREL_CLEAV, visible=False),
                 anime_setting=1, anime_pattern=2, anime_frame=20),
            _npc("bomb", 200005, NPC_BOMB, (492, 511), "down", anime_setting=1),
            _knife_walk("forel_chase", 200006, (492, 490), visible=False),
        ],
        "steps": [
            # EN 2038.8..2041.1: six flashes, then a clear lane before the chef advances.
            *[step for off, on in ((4, 6), (4, 6), (4, 6), (10, 10), (10, 10))
              for step in ({"hide": "bomb"}, {"wait": off}, {"show": "bomb"}, {"wait": on})],
            {"hide": "bomb"},
            {"wait": 54},
            {"move": "forel", "to_pos": (492, 490), "speed": 10},
            {"wait": 36},
            {"se": 101},
            {"swap_pose": ("forel", "forel_clv")},
            {"wait": 16},
            _say(dm, "210001"),
            {"wait": 12},
            _say(dm, "210002"),
            {"wait": 12},
            _say(dm, "210003"),
            # Keep chopping through the pause (EN 2059.4..2067.4).
            {"wait": 40},
            _say(dm, "210004"),
            {"wait": 12},
            _say(dm, "210005"),
            # Gap d05->d06 (4.2s): silence (...) emote on Forelsket (2082.1s)
            {"wait": 18},
            {"emote": "forel_clv", "kind": "silence", "frames": 60, "offset_x": 0, "offset_y": -10},
            {"wait": 50},
            _say(dm, "210006"),
            {"wait": 12},
            _say(dm, "210007"),
            # Gap d07->d08: Camera pans down to (550, 976) focusing on terrified Leopold & Magna
            {"camera": {"to_pos": (550, 976), "speed": 14}},
            {"wait": 12},
            _say(dm, "210008"),
            {"wait": 10},
            _say(dm, "210009"),
            # Gap d09->d10: Duo tiptoes backward to (486, 898) & (602, 871)
            {"parallel": [
                {"move": "leopold", "to_pos": _p58x116(486, 898), "speed": 10, "face_dir": False},
                {"move": "magna", "to_pos": _p58(602, 871), "speed": 10, "face_dir": False},
            ]},
            {"dir": "leopold", "facing": "up"},
            {"dir": "magna", "facing": "up", "sync": True},
            {"wait": 10},
            _say(dm, "210010"),
            {"wait": 10},
            _say(dm, "210011"),
            {"wait": 10},
            _say(dm, "210012"),
            {"wait": 10},
            _say(dm, "210013"),
            {"wait": 10},
            _say(dm, "210014"),
            # Outro (18.7s): Duo sprints down off-screen; camera follows to (550, 1208), then returns to (550, 976) as Forelsket chases!
            {"letterbox": False},
            {"parallel": [
                {"camera": {"to_pos": (550, 1208), "speed": 16}},
                {"move": "leopold", "to_pos": _p58x116(486, 1850), "speed": 34},
                {"move": "magna", "to_pos": _p58(602, 1850), "speed": 34},
            ]},
            {"hide": "leopold"},
            {"hide": "magna"},
            {"wait": 24},
            {"camera": {"to_pos": (550, 976), "speed": 18}},
            {"wait": 30},
            {"swap_pose": ("forel_clv", "forel")},
            {"dir": "forel", "facing": "right", "sync": True},
            {"wait": 38},
            {"dir": "forel", "facing": "down", "sync": True},
            {"wait": 60},
            {"swap_pose": ("forel", "forel_chase")},
            {"wait": 42},
            {"move": "forel_chase", "to_pos": (492, 850), "speed": 20},
            {"wait": 24},
            {"bgm_fadeout": 60},
        ],
    }
    return merge_chunk_specs(
        [{"spec": spec, "director_eid": 200000, "strip_end_scene": False}],
        extra_res,
        {FN_POSE: assets[FN_POSE]},
        tellers,
    )


# ---------------------------------------------------------------------------
# Scene 3: 398060503 — 떠나가는 사자 (sm12->sm11->sm13, 21 dlgs, BGM 400107->400104->400311)
# ---------------------------------------------------------------------------

def build_398060503(scene_json: dict[str, Any], assets: dict[str, bytes]) -> dict[str, Any]:
    dm = _dmap(scene_json)
    tellers = _tellers(scene_json)
    extra_res = [{"id": 1, "name": FN_POSE}]

    # Chunk 1: sm12 chase path (cam=(608, 1208))
    p1 = {
        "version": ebc.DEFAULT_VERSION,
        "map_id": 12,
        "base_map_cpk": MAP_298201_CPK,
        "start_tile": (10, 21),
        "start_dir": "down",
        "camera": {"pos": (608, 1208)},
        "bgm": BGM_EMERGENCY,
        "bgm_fade": 20,
        "fade_in": {"rgb": (0, 0, 0), "speed": 4, "layer": 3, "hold": 12},
        "fade_out": False,
        "letterbox": True,
        "actors": [
            _npc("leopold", 200001, NPC_LEOPOLD, (492, 568), "down", size=(58, 116)),
            _npc("magna", 200002, NPC_MAGNA, (608, 624), "down"),
            _knife_walk("forel", 200003, (550, 420)),
        ],
        "steps": [
            {"parallel": [
                {"move": "leopold", "to_pos": (492, 1750), "speed": 60},
                {"move": "magna", "to_pos": (608, 1806), "speed": 60},
                {"wait": 60},
                {"move": "forel", "to_pos": (550, 1750), "speed": 40},
                {"wait": 42},
                _say(dm, "210001"),
            ]},
            {"hide": "leopold"},
            {"hide": "magna"},
            {"hide": "forel"},
            {"wait": 16},
            {"letterbox": False},
            {"fade": "out", "rgb": (0, 0, 0), "speed": 6, "layer": 3, "hold": 10},
            _move_map_cmd(11, 9, 14, ebc.DIR_DOWN),
        ],
    }

    # Chunk 2: sm11 chase path (cam=(550, 798))
    p2 = {
        "version": ebc.DEFAULT_VERSION,
        "map_id": 11,
        "base_map_cpk": MAP_298201_CPK,
        "start_tile": (9, 14),
        "start_dir": "down",
        "camera": {"pos": (550, 798)},
        "bgm": None,
        "fade_in": {"rgb": (0, 0, 0), "speed": 6, "layer": 3, "hold": 10},
        "fade_out": False,
        "letterbox": True,
        "actors": [
            _npc("leopold", 200001, NPC_LEOPOLD, (434, 1151), "up", size=(58, 116)),
            _npc("magna", 200002, NPC_MAGNA, (579, 1265), "up"),
            _knife_walk("forel", 200003, (348, 219)),
        ],
        "steps": [
            {"parallel": [
                # JP 1626.6..1629.6: run north, then see the chef step out from the left canopy.
                {"move": "leopold", "to_pos": (434, 683), "speed": 60},
                {"move": "magna", "to_pos": (579, 741), "speed": 60},
                {"wait": 74},
                {"move": "forel", "to_pos": (492, 219), "speed": 20, "face_dir": False},
            ]},
            {"wait": 36},
            {"parallel": [
                {"move": "leopold", "to_pos": (434, 1294), "speed": 80},
                {"move": "magna", "to_pos": (579, 1392), "speed": 80},
                {"wait": 38},
                {"move": "forel", "to_pos": (492, 1294), "speed": 40},
                _say(dm, "210002"),
            ]},
            {"hide": "leopold"},
            {"hide": "magna"},
            {"hide": "forel"},
            {"wait": 24},
            {"letterbox": False},
            {"fade": "out", "rgb": (0, 0, 0), "speed": 6, "layer": 3, "hold": 12},
            _move_map_cmd(13, 9, 14, ebc.DIR_DOWN),
        ],
    }

    # Chunk 3: sm13 lost_woods_north_clearing (cam=(550, 798))
    p3 = {
        "version": ebc.DEFAULT_VERSION,
        "map_id": 13,
        "base_map_cpk": MAP_298201_CPK,
        "start_tile": (9, 14),
        "start_dir": "down",
        "camera": {"pos": (550, 798)},
        "bgm": None,
        "fade_in": {"rgb": (0, 0, 0), "speed": 4, "layer": 3, "hold": 12},
        "fade_out": {"rgb": (0, 0, 0), "speed": 2, "layer": 3, "hold": 40},
        "letterbox": True,
        "actors": [
            _npc("leopold", 200001, NPC_LEOPOLD, _p58x116(515, 350), "down", size=(58, 116), visible=True),
            _npc("magna", 200002, NPC_MAGNA, _p58(577, 360), "down", size=(58, 58), visible=True),
            _knife_walk("forel", 200003, (521, 4), visible=False),
            _npc("forel_exit", 200004, NPC_FORELSKET, (521, 335), "down", size=(58, 116), visible=False),
            _obj("magna_brace", 200005, 1, (521, 596), (58, 58), POSE_MAGNA_BRACE, visible=False),
            _obj("magna_sit", 200006, 1, (521, 611), (58, 58), POSE_MAGNA_SIT, visible=False),
        ],
        "steps": [
            # Duo runs into clearing and stops exhausted
            {"parallel": [
                {"move": "leopold", "to_pos": _p58x116(515, 604), "speed": 26},
                {"move": "magna", "to_pos": _p58(577, 683), "speed": 26},
            ]},
            {"dir": "leopold", "facing": "right"},
            {"dir": "magna", "facing": "up", "sync": True},
            {"swap_pose": ("magna", "magna_brace")},
            _say(dm, "210003"),
            {"wait": 16},
            _say(dm, "210004"),
            # BGM switches 400107 -> 400104; Forelsket enters from north
            {"bgm_fadeout": 60},
            {"show": "forel"},
            {"dir": "leopold", "facing": "up"},
            {"bgm": BGM_WRONGNESS, "fade": 20},
            {"parallel": [
                _say(dm, "210005"),
                {"move": "forel", "to_pos": (521, 219), "speed": 14},
            ]},
            {"wait": 10},
            {"swap_pose": ("magna_brace", "magna_sit")},
            _say(dm, "210006"),
            {"wait": 10},
            _say(dm, "210007"),
            # Forelsket steps closer while Magna backs away on the ground.
            {"move": "forel", "to_pos": _p58x116(572, 402), "speed": 10},
            _say(dm, "210008"),
            {"parallel": [
                {"move": "forel", "to_pos": _p58x116(572, 431), "speed": 10},
                {"move": "magna_sit", "to_pos": (521, 626), "speed": 10, "face_dir": False},
            ]},
            _say(dm, "210009"),
            _say(dm, "210010"),
            {"wait": 10},
            _say(dm, "210011"),
            # Gap d11->d12 (5.5s): Leopold '!' emote (1688.9s) and steps in front of Magna!
            {"wait": 18},
            {"emote": "leopold", "kind": "exclamation", "frames": 50, "offset_x": 0, "offset_y": -10},
            {"bgm_fadeout": 60},
            {"wait": 42},
            {"move": "leopold", "to_pos": _p58x116(573, 595), "speed": 18},
            {"dir": "leopold", "facing": "up", "sync": True},
            {"wait": 12},
            _say(dm, "210012"),
            {"wait": 10},
            _say(dm, "210013"),
            {"wait": 10},
            _say(dm, "210014"),
            {"wait": 10},
            _say(dm, "210015"),
            {"wait": 10},
            _say(dm, "210016"),
            # Gap d16->d17 (4.2s): Forelsket silence (...) emote (1715.8s)
            {"wait": 16},
            {"swap_pose": ("forel", "forel_exit")},
            {"emote": "forel_exit", "kind": "silence", "frames": 60, "offset_x": 0, "offset_y": -10},
            {"wait": 50},
            _say(dm, "210017"),
            {"wait": 10},
            _say(dm, "210018"),
            # JP 1732.78: the piano enters only after the chef walks away.
            {"parallel": [
                {"move": "forel_exit", "to_pos": (521, 4), "speed": 18},
                {"move": "leopold", "to_pos": (521, 350), "speed": 12},
            ]},
            {"hide": "forel_exit"},
            {"dir": "leopold", "facing": "down", "sync": True},
            {"bgm": BGM_ASHES1, "fade": 20},
            {"wait": 16},
            _say(dm, "210019"),
            {"wait": 10},
            _say(dm, "210020"),
            {"wait": 10},
            _say(dm, "210021"),
            # JP 1744.5..1750 and EN 2372.2..2377.6: the chef comes back for Leopold.
            {"letterbox": False},
            {"show": "forel_exit"},
            {"move": "forel_exit", "to_pos": (521, 161), "speed": 26},
            {"wait": 54},
            {"dir": "leopold", "facing": "up", "sync": True},
            {"wait": 54},
            {"parallel": [
                {"move": "forel_exit", "to_pos": (521, 4), "speed": 20},
                {"move": "leopold", "to_pos": (521, 4), "speed": 20},
            ]},
            {"hide": "forel_exit"},
            {"hide": "leopold"},
            {"wait": 60},
            {"bgm_fadeout": 60},
        ],
    }

    return merge_chunk_specs(
        [
            {"spec": p1, "director_eid": 200000, "strip_end_scene": True},
            {"spec": p2, "director_eid": 200010, "strip_end_scene": True},
            {"spec": p3, "director_eid": 200020, "strip_end_scene": False},
        ],
        extra_res,
        {FN_POSE: assets[FN_POSE]},
        tellers,
    )


# ---------------------------------------------------------------------------
# Scene 4: 398060601 — 견습 마도사의 결의 (sm13, 7 dlgs, BGM 400317)
# ---------------------------------------------------------------------------

def build_398060601(scene_json: dict[str, Any]) -> dict[str, Any]:
    dm = _dmap(scene_json)
    tellers = _tellers(scene_json)

    spec = {
        "version": ebc.DEFAULT_VERSION,
        "map_id": 13,
        "base_map_cpk": MAP_298201_CPK,
        "start_tile": (9, 14),
        "start_dir": "up",
        "camera": {"pos": (550, 798)},
        "bgm": BGM_RUINS1,
        "bgm_fade": 30,
        "fade_in": {"rgb": (0, 0, 0), "speed": 2, "layer": 3, "hold": 24},
        "fade_out": {"rgb": (0, 0, 0), "speed": 2, "layer": 3, "hold": 40},
        "letterbox": True,
        "actors": [
            _npc("magna", 200001, NPC_MAGNA, _p58(575, 660), "up", size=(58, 58), visible=True),
        ],
        "steps": [
            {"wait": 24},
            _say(dm, "210001"),
            {"wait": 12},
            _say(dm, "210002"),
            {"wait": 12},
            _say(dm, "210003"),
            # Gap d03->d04 (6.8s): Magna turns right -> silence (...) (1774.5s) -> anger (1777.2s) -> turns up!
            {"wait": 18},
            {"dir": "magna", "facing": "right", "sync": True},
            {"emote": "magna", "kind": "silence", "frames": 60, "offset_x": 0, "offset_y": -10},
            {"wait": 60},
            {"emote": "magna", "kind": "anger", "frames": 50, "offset_x": 0, "offset_y": -10},
            {"wait": 45},
            _say(dm, "210004"),
            {"dir": "magna", "facing": "up", "sync": True},
            {"wait": 12},
            _say(dm, "210005"),
            # Gap d05->d06 (6.5s): Magna pauses briefly then runs north off-screen to rescue Leopold!
            {"wait": 45},
            {"move": "magna", "to_pos": _p58(575, 140), "speed": 22},
            {"hide": "magna"},
            {"wait": 30},
            _say(dm, "210006"),
            {"wait": 12},
            _say(dm, "210007"),
            {"wait": 45},
            {"letterbox": False},
            {"bgm_fadeout": 60},
        ],
    }
    return merge_chunk_specs(
        [{"spec": spec, "director_eid": 200000, "strip_end_scene": False}],
        [],
        {},
        tellers,
    )


# ---------------------------------------------------------------------------
# Scene 5: 398060602 — 신기한 요리 (sm14->sm15->sm16->sm15, 26 dlgs, BGM 400304->400212)
# ---------------------------------------------------------------------------

def build_398060602(scene_json: dict[str, Any], assets: dict[str, bytes]) -> dict[str, Any]:
    dm = _dmap(scene_json)
    tellers = _tellers(scene_json)
    extra_res = [{"id": 1, "name": FN_PROP}]

    # Chunk 1: sm14 cottage exterior (cam=(550, 798))
    p1 = {
        "version": ebc.DEFAULT_VERSION,
        "map_id": 14,
        "base_map_cpk": MAP_298201_CPK,
        "start_tile": (9, 14),
        "start_dir": "up",
        "camera": {"pos": (550, 798)},
        "bgm": BGM_TOWER1,
        "bgm_fade": 30,
        "fade_in": {"rgb": (0, 0, 0), "speed": 2, "layer": 3, "hold": 20},
        "fade_out": False,
        "letterbox": True,
        "actors": [
            _npc("magna", 200001, NPC_MAGNA, _p58(544, 685), "up", size=(58, 58), visible=True),
        ],
        "steps": [
            {"wait": 18},
            _say(dm, "210001"),
            {"wait": 12},
            _say(dm, "210002"),
            # Gap d02->d03: Magna looks right, left, up
            {"dir": "magna", "facing": "right", "sync": True},
            {"wait": 24},
            {"dir": "magna", "facing": "left", "sync": True},
            {"wait": 24},
            {"dir": "magna", "facing": "up", "sync": True},
            _say(dm, "210003"),
            {"dir": "magna", "facing": "down", "sync": True},
            {"wait": 12},
            _say(dm, "210004"),
            {"dir": "magna", "facing": "up", "sync": True},
            # Gap d04->d05: silence (...) emote (1861.6s)
            {"wait": 14},
            {"emote": "magna", "kind": "silence", "frames": 60, "offset_x": 0, "offset_y": -10},
            {"wait": 50},
            _say(dm, "210005"),
            {"letterbox": False},
            {"move": "magna", "to_pos": _p58(544, 590), "speed": 22},
            {"fade": "out", "rgb": (0, 0, 0), "speed": 4, "layer": 3, "hold": 16},
            _move_map_cmd(15, 9, 14, ebc.DIR_UP),
        ],
    }

    # Chunk 2: sm15 dining room visit 1. JP 1871.9 starts at the entrance.
    p2 = {
        "version": ebc.DEFAULT_VERSION,
        "map_id": 15,
        "base_map_cpk": MAP_298201_CPK,
        "start_tile": (9, 14),
        "start_dir": "up",
        "camera": {"pos": (550, 1174)},
        "bgm": None,
        "fade_in": {"rgb": (0, 0, 0), "speed": 4, "layer": 3, "hold": 14},
        "fade_out": False,
        "letterbox": True,
        "actors": [
            _npc("leopold", 200001, NPC_LEOPOLD, _p58x116(545, 505), "down", size=(58, 116), visible=True),
            _npc("magna", 200002, NPC_MAGNA, _p58(544, 835), "up", size=(58, 58), visible=True),
            _npc("forel", 200003, NPC_FORELSKET, _p58x116(930, 736), "left", size=(58, 116), visible=False),
            _obj("partition", 200004, 1, PARTITION_POS, PARTITION_SIZE, PROP_PARTITION_XY, layer=3, scale=100),
        ],
        "steps": [
            {"wait": 16},
            _say(dm, "210006"),
            # BGM switches 400304 -> 400212 at d07 (1875.8s)
            {"bgm_fadeout": 60},
            {"bgm": BGM_TOWN_O, "fade": 20},
            {"wait": 12},
            # The view crosses the carpet while d07 is open, reaching the table before d08.
            {"parallel": [{"camera": {"to_pos": (550, 798), "speed": 20}}, _say(dm, "210007")]},
            # Gap d07->d08: Forelsket steps out from kitchen corridor to (717, 736)
            {"show": "forel"},
            {"move": "forel", "to_pos": _p58x116(717, 736), "speed": 14},
            {"dir": "forel", "facing": "left", "sync": True},
            {"wait": 10},
            _say(dm, "210008"),
            {"move": "forel", "to_pos": _p58x116(930, 736), "speed": 18},
            {"hide": "forel"},
            # Gap d08->d09: Leopold note (♪) emote (1891.7s)
            {"emote": "leopold", "kind": "note", "frames": 50, "offset_x": 0, "offset_y": -10},
            {"wait": 45},
            _say(dm, "210009"),
            {"wait": 10},
            _say(dm, "210010"),
            # Gap d10->d11: Magna anger emote (1898.8s)
            {"emote": "magna", "kind": "anger", "frames": 45, "offset_x": 0, "offset_y": -10},
            {"wait": 36},
            _say(dm, "210011"),
            # Gap d11->d12: Leopold sweat emote (1904.5s)
            {"emote": "leopold", "kind": "sweat", "frames": 45, "offset_x": 0, "offset_y": -10},
            {"wait": 36},
            _say(dm, "210012"),
            {"wait": 10},
            _say(dm, "210013"),
            # Gap d13->d14: Forelsket steps back out to (717, 736)
            {"show": "forel"},
            {"move": "forel", "to_pos": _p58x116(717, 736), "speed": 14},
            {"dir": "forel", "facing": "left", "sync": True},
            {"wait": 10},
            _say(dm, "210014"),
            {"wait": 10},
            _say(dm, "210015"),
            {"wait": 10},
            _say(dm, "210016"),
            # Gap d16->d17: Magna sweat emote (1938.0s)
            {"emote": "magna", "kind": "sweat", "frames": 45, "offset_x": 0, "offset_y": -10},
            {"wait": 36},
            _say(dm, "210017"),
            {"wait": 10},
            _say(dm, "210018"),
            # Gap d18->d19 (15.8s): Magna silence (...) (1948.1s) -> walks around left side of table to left chair (433, 505)!
            {"emote": "magna", "kind": "silence", "frames": 55, "offset_x": 0, "offset_y": -10},
            {"wait": 50},
            {"move": "magna", "to_pos": _p58(420, 735), "speed": 14},
            {"move": "magna", "to_pos": _p58(313, 553), "speed": 14},
            {"parallel": [
                {"move": "magna", "to_pos": _p58(433, 505), "speed": 14},
                {"move": "forel", "to_pos": _p58x116(930, 736), "speed": 18},
            ]},
            {"hide": "forel"},
            {"dir": "magna", "facing": "down", "sync": True},
            {"wait": 24},
            # Magna tastes food: silence (...) (1960.2s) -> exclamation (!) (1961.7s)!
            {"emote": "magna", "kind": "silence", "frames": 50, "offset_x": 0, "offset_y": -10},
            {"wait": 45},
            {"emote": "magna", "kind": "exclamation", "frames": 45, "offset_x": 0, "offset_y": -10},
            {"wait": 36},
            _say(dm, "210019"),
            {"wait": 10},
            _say(dm, "210020"),
            {"wait": 10},
            _say(dm, "210021"),
            # Gap d21->d22: pan right toward kitchen & switch to sm16 kitchen!
            {"letterbox": False},
            {"camera": {"to_pos": (740, 798), "speed": 20}},
            {"fade": "out", "rgb": (0, 0, 0), "speed": 6, "layer": 3, "hold": 8},
            _move_map_cmd(16, 9, 10, ebc.DIR_UP),
        ],
    }

    # Chunk 3: sm16 kitchen (cam=(464, 480))
    p3 = {
        "version": ebc.DEFAULT_VERSION,
        "map_id": 16,
        "base_map_cpk": MAP_298201_CPK,
        "start_tile": (9, 10),
        "start_dir": "up",
        "camera": {"pos": (464, 480)},
        "bgm": None,
        "fade_in": {"rgb": (0, 0, 0), "speed": 6, "layer": 3, "hold": 8},
        "fade_out": False,
        "letterbox": True,
        "actors": [
            _npc("forel_k", 200001, NPC_FORELSKET, _p58x116(545, 446), "up", size=(58, 116), visible=True),
        ],
        "steps": [
            {"wait": 14},
            _say(dm, "210022"),
            {"dir": "forel_k", "facing": "down", "sync": True},
            {"wait": 18},
            _say(dm, "210023"),
            {"wait": 18},
            {"letterbox": False},
            {"fade": "out", "rgb": (0, 0, 0), "speed": 6, "layer": 3, "hold": 8},
            _set_switch(SWITCH_602, 1),
            {"sync": True},
            _move_map_cmd(15, 9, 14, ebc.DIR_DOWN),
        ],
    }

    # Chunk 4: sm15 dining room revisit (SWITCH_602 == 1, cam=(550, 798))
    p4 = {
        "version": ebc.DEFAULT_VERSION,
        "map_id": 15,
        "base_map_cpk": MAP_298201_CPK,
        "start_tile": (9, 14),
        "start_dir": "down",
        "camera": {"pos": (550, 798)},
        "bgm": None,
        "fade_in": {"rgb": (0, 0, 0), "speed": 6, "layer": 3, "hold": 8},
        "fade_out": {"rgb": (0, 0, 0), "speed": 2, "layer": 3, "hold": 40},
        "letterbox": True,
        "actors": [
            _npc("leopold", 200001, NPC_LEOPOLD, _p58x116(545, 505), "down", size=(58, 116), visible=True),
            _npc("magna", 200002, NPC_MAGNA, _p58(433, 505), "down", size=(58, 58), visible=True),
            _npc("forel", 200003, NPC_FORELSKET, _p58x116(930, 736), "left", size=(58, 116), visible=False),
        ],
        "steps": [
            {"wait": 14},
            # Leopold sweat emote (1996.0s) after hearing Purple Bavarois!
            {"emote": "leopold", "kind": "sweat", "frames": 50, "offset_x": 0, "offset_y": -10},
            {"wait": 40},
            _say(dm, "210024"),
            {"wait": 10},
            _say(dm, "210025"),
            {"wait": 10},
            _say(dm, "210026"),
            {"wait": 36},
            {"letterbox": False},
            {"bgm_fadeout": 60},
            _set_switch(SWITCH_602, 0),
        ],
    }

    return merge_chunk_specs(
        [
            {"spec": p1, "director_eid": 200000, "strip_end_scene": True},
            {"spec": p2, "director_eid": 200010, "switch": (SWITCH_602, 0), "strip_end_scene": True},
            {"spec": p3, "director_eid": 200020, "strip_end_scene": True},
            {"spec": p4, "director_eid": 200030, "switch": (SWITCH_602, 1), "strip_end_scene": False},
        ],
        extra_res,
        {FN_PROP: assets[FN_PROP]},
        tellers,
    )


# ---------------------------------------------------------------------------
# Scene 6: 398060701 — 누군가에게 기대는 날 (sm14->sm10[fb]->sm14->sm16, 11 dlgs, BGM 400206)
# ---------------------------------------------------------------------------

def build_398060701(scene_json: dict[str, Any], assets: dict[str, bytes]) -> dict[str, Any]:
    dm = _dmap(scene_json)
    tellers = _tellers(scene_json)
    extra_res = [{"id": 1, "name": FN_POSE}]

    # Chunk 1: sm14 cottage exterior (SWITCH_701 == 0, cam=(666, 878))
    p1 = {
        "version": ebc.DEFAULT_VERSION,
        "map_id": 14,
        "base_map_cpk": MAP_298201_CPK,
        "start_tile": (11, 15),
        "start_dir": "down",
        "camera": {"pos": (666, 878)},
        "bgm": BGM_BORD1,
        "bgm_fade": 30,
        "fade_in": {"rgb": (0, 0, 0), "speed": 2, "layer": 3, "hold": 20},
        "fade_out": False,
        "letterbox": True,
        "actors": [
            _npc("magna", 200001, NPC_MAGNA, _p58(550, 720), "down", size=(58, 58), visible=True),
        ],
        "steps": [
            {"move": "magna", "to_pos": _p58(551, 864), "speed": 14},
            {"dir": "magna", "facing": "down", "sync": True},
            {"wait": 12},
            _say(dm, "210001"),
            {"wait": 10},
            _say(dm, "210002"),
            {"move": "magna", "to_pos": _p58(602, 866), "speed": 12},
            {"dir": "magna", "facing": "down", "sync": True},
            _say(dm, "210003"),
            {"move": "magna", "to_pos": _p58(661, 860), "speed": 12},
            {"dir": "magna", "facing": "left", "sync": True},
            _say(dm, "210004"),
            {"wait": 10},
            _say(dm, "210005"),
            {"wait": 16},
            _say(dm, "210006"),
            # White flash into sm10 flashback (2041.2s)
            {"letterbox": False},
            {"wait": 16},
            {"fade": "out", "rgb": (255, 255, 255), "speed": 4, "layer": 3, "hold": 24},
            {"system_se": 105},
            {"wait": 12},
            _move_map_cmd(10, 10, 21, ebc.DIR_DOWN),
        ],
    }

    # Chunk 2: sm10 village_edge_road flashback (cam=(609, 797), native memories_shadow/anime SSBP!)
    p2 = {
        "version": ebc.DEFAULT_VERSION,
        "map_id": 10,
        "base_map_cpk": MAP_298201_CPK,
        "start_tile": (10, 14),
        "start_dir": "down",
        "camera": {"pos": (609, 797)},
        "bgm": None,
        "fade_in": False,
        "fade_out": False,
        "letterbox": False,
        "actors": [
            _npc("leopold_fb", 200001, NPC_LEOPOLD, _p58x116(575, 595), "down", size=(58, 116), visible=True),
            _obj("magna_fb", 200002, 1, _p116(575, 705), (116, 116), POSE_MAGNA_CAST, visible=True),
        ],
        "steps": [
            {
                "raw_cmd": {
                    "op": "play_ssbp",
                    "effect_id": 1222,
                    "ssbp_file": "map_effect.ssbp",
                    "project": "map_effect",
                    "anim": "memories_shadow/anime",
                    "x": 320,
                    "y": 568,
                    "layer": 7,
                    "loop": 1,
                    "flag": 2,
                }
            },
            {"sync": True},
            {"fade": "in", "rgb": (255, 255, 255), "speed": 4, "layer": 3, "hold": 24},
            {"letterbox": True},
            {"wait": 14},
            _say(dm, "210007"),
            {"wait": 12},
            {"move": "leopold_fb", "to_pos": (551, 450), "speed": 12},
            _say(dm, "210008"),
            # White flash back out of flashback (2054.6s)
            {"wait": 18},
            {"letterbox": False},
            {"fade": "out", "rgb": (255, 255, 255), "speed": 4, "layer": 3, "hold": 28},
            {"system_se": 104},
            {"wait": 16},
            _set_switch(SWITCH_701, 1),
            {"sync": True},
            {"raw_cmd": {"op": "stop_ssbp", "effect_id": 1222}},
            _move_map_cmd(14, 11, 15, ebc.DIR_DOWN),
        ],
    }

    # Chunk 3: sm14 cottage exterior revisit (SWITCH_701 == 1, cam=(666, 878))
    p3 = {
        "version": ebc.DEFAULT_VERSION,
        "map_id": 14,
        "base_map_cpk": MAP_298201_CPK,
        "start_tile": (11, 15),
        "start_dir": "down",
        "camera": {"pos": (666, 878)},
        "bgm": None,
        "fade_in": {"rgb": (255, 255, 255), "speed": 4, "layer": 3, "hold": 20},
        "fade_out": False,
        "letterbox": True,
        "actors": [
            _npc("magna", 200001, NPC_MAGNA, _p58(661, 860), "left", size=(58, 58), visible=True),
        ],
        "steps": [
            {"wait": 16},
            _say(dm, "210009"),
            {"dir": "magna", "facing": "up", "sync": True},
            {"wait": 14},
            _say(dm, "210010"),
            # Magna walks back left and into cottage
            {"move": "magna", "to_pos": _p58(555, 860), "speed": 16},
            {"move": "magna", "to_pos": _p58(555, 680), "speed": 18},
            {"letterbox": False},
            {"fade": "out", "rgb": (0, 0, 0), "speed": 4, "layer": 3, "hold": 16},
            _move_map_cmd(16, 9, 11, ebc.DIR_RIGHT),
        ],
    }

    # Chunk 4: sm16 cottage kitchen (cam=(550, 648))
    p4 = {
        "version": ebc.DEFAULT_VERSION,
        "map_id": 16,
        "base_map_cpk": MAP_298201_CPK,
        "start_tile": (9, 11),
        "start_dir": "right",
        "camera": {"pos": (550, 648)},
        "bgm": None,
        "fade_in": {"rgb": (0, 0, 0), "speed": 4, "layer": 3, "hold": 16},
        "fade_out": {"rgb": (0, 0, 0), "speed": 2, "layer": 3, "hold": 40},
        "letterbox": True,
        "actors": [
            _npc("forel_k", 200001, NPC_FORELSKET, _p58x116(545, 446), "up", size=(58, 116), visible=True),
            _npc("magna_k", 200002, NPC_MAGNA, _p58(160, 468), "right", size=(58, 58), visible=False),
        ],
        "steps": [
            {"wait": 45},
            {"show": "magna_k"},
            {"move": "magna_k", "to_pos": _p58(315, 468), "speed": 12},
            {"dir": "magna_k", "facing": "right", "sync": True},
            {"wait": 16},
            {"dir": "forel_k", "facing": "left", "sync": True},
            {"wait": 14},
            _say(dm, "210011"),
            {"wait": 40},
            {"letterbox": False},
            {"bgm_fadeout": 60},
            _set_switch(SWITCH_701, 0),
        ],
    }

    return merge_chunk_specs(
        [
            {"spec": p1, "director_eid": 200000, "switch": (SWITCH_701, 0), "strip_end_scene": True},
            {"spec": p2, "director_eid": 200010, "strip_end_scene": True},
            {"spec": p3, "director_eid": 200020, "switch": (SWITCH_701, 1), "strip_end_scene": True},
            {"spec": p4, "director_eid": 200030, "strip_end_scene": False},
        ],
        extra_res,
        {FN_POSE: assets[FN_POSE]},
        tellers,
    )


# ---------------------------------------------------------------------------
# Scene 7: 398060702 — 끝없는 호인 (sm17, 18 dlgs, BGM 400302->400310->400305)
# ---------------------------------------------------------------------------

def build_398060702(scene_json: dict[str, Any]) -> dict[str, Any]:
    dm = _dmap(scene_json)
    tellers = _tellers(scene_json)

    spec = {
        "version": ebc.DEFAULT_VERSION,
        "map_id": 17,
        "base_map_cpk": MAP_298201_CPK,
        "start_tile": (9, 14),
        "start_dir": "down",
        "camera": {"pos": (550, 796)},
        "bgm": BGM_FOREST1,
        "bgm_fade": 30,
        "fade_in": {"rgb": (0, 0, 0), "speed": 2, "layer": 3, "hold": 24},
        "fade_out": {"rgb": (0, 0, 0), "speed": 2, "layer": 3, "hold": 40},
        "letterbox": True,
        "actors": [
            _npc("leopold", 200001, NPC_LEOPOLD, _p58x116(544, 659), "down", size=(58, 116), visible=True),
            _npc("magna", 200003, NPC_MAGNA, _p58(544, 580), "down", size=(58, 58), visible=True),
        ],
        "steps": [
            # JP 2151..2159.8: hold on Leopold's right through d01, then
            # round the corner and face him for d02. Both turns are staged.
            {"move": "magna", "to_pos": _p58(635, 690), "speed": 12},
            _say(dm, "210001"),
            {"move": "magna", "to_pos": _p58(544, 745), "speed": 15},
            _say(dm, "210002"),
            {"wait": 10},
            _say(dm, "210003"),
            {"wait": 10},
            _say(dm, "210004"),
            # Magna steps back to (544, 810) to cast
            {"move": "magna", "to_pos": _p58(544, 810), "speed": 12, "face_dir": False},
            {"dir": "magna", "facing": "up", "sync": True},
            _say(dm, "210005"),
            # JP 2178.5..2183.9: the spell fails. He remains a lion.
            {"se": 24},
            *black_magic(546, 872),
            {"wait": 104},
            {"se": 108},
            transform_smoke(544, 696),
            {"wait": 200},
            _say(dm, "210006"),
            # JP 2187.5..2190.5: look both ways twice, turn and face Magna.
            {"bgm_fadeout": 60},
            {"dir": "leopold", "facing": "left"},
            {"wait": 30},
            {"dir": "leopold", "facing": "right"},
            {"wait": 30},
            {"dir": "leopold", "facing": "left"},
            {"wait": 30},
            {"dir": "leopold", "facing": "right"},
            {"wait": 30},
            {"dir": "leopold", "facing": "up"},
            {"wait": 60},
            {"dir": "leopold", "facing": "down", "sync": True},
            {"bgm": BGM_BOG1, "fade": 20},
            {"wait": 16},
            _say(dm, "210007"),
            {"wait": 10},
            _say(dm, "210008"),
            {"wait": 10},
            _say(dm, "210009"),
            {"wait": 10},
            _say(dm, "210010"),
            {"wait": 10},
            _say(dm, "210011"),
            # Gap d11->d12: Magna silence (...) emote (2221.4s)
            {"wait": 14},
            {"emote": "magna", "kind": "silence", "frames": 55, "offset_x": 0, "offset_y": -10},
            {"wait": 48},
            _say(dm, "210012"),
            # Gap d12->d13 (6.2s): Leopold '!' (2228.0s), Magna '...' (2229.9s), BGM switches 400310->400305, camera pans to (550, 914)!
            {"bgm_fadeout": 60},
            {"emote": "leopold", "kind": "exclamation", "frames": 45, "offset_x": 0, "offset_y": -10},
            {"wait": 36},
            {"emote": "magna", "kind": "silence", "frames": 50, "offset_x": 0, "offset_y": -10},
            {"wait": 42},
            {"parallel": [
                {"camera": {"to_pos": (550, 914), "speed": 14}},
                {"move": "leopold", "to_pos": _p58x116(544, 705), "speed": 12},
            ]},
            {"dir": "leopold", "facing": "down"},
            {"dir": "magna", "facing": "up", "sync": True},
            {"bgm": BGM_GRASS1, "fade": 20},
            {"wait": 10},
            _say(dm, "210013"),
            {"wait": 10},
            _say(dm, "210014"),
            {"wait": 10},
            _say(dm, "210015"),
            {"wait": 10},
            _say(dm, "210016"),
            {"wait": 10},
            _say(dm, "210017"),
            {"wait": 10},
            _say(dm, "210018"),
            {"wait": 45},
            {"letterbox": False},
            {"bgm_fadeout": 60},
        ],
    }
    return merge_chunk_specs(
        [{"spec": spec, "director_eid": 200000, "strip_end_scene": False}],
        [],
        {},
        tellers,
    )


# ---------------------------------------------------------------------------
# Scene 8: 398060801 — 깨어진 약속 (sm17, 12 dlgs, BGM 400305->400320)
# ---------------------------------------------------------------------------

def build_398060801(scene_json: dict[str, Any]) -> dict[str, Any]:
    dm = _dmap(scene_json)
    tellers = _tellers(scene_json)

    spec = {
        "version": ebc.DEFAULT_VERSION,
        "map_id": 17,
        "base_map_cpk": MAP_298201_CPK,
        "start_tile": (9, 16),
        "start_dir": "down",
        "camera": {"pos": (550, 914)},
        "bgm": BGM_GRASS1,
        "bgm_fade": 30,
        "fade_in": {"rgb": (0, 0, 0), "speed": 2, "layer": 3, "hold": 20},
        "fade_out": {"rgb": (0, 0, 0), "speed": 2, "layer": 3, "hold": 40},
        "letterbox": True,
        "actors": [
            _npc("leopold", 200001, NPC_LEOPOLD, _p58x116(544, 755), "down", size=(58, 116), visible=True),
            _npc("magna", 200002, NPC_MAGNA, _p58(544, 860), "up", size=(58, 58), visible=True),
            _npc("elephim", 200003, NPC_ELEPHIM, _p58x116(545, 210), "down", size=(58, 116), visible=False),
        ],
        "steps": [
            {"wait": 14},
            # d01: Twin smile emotes on Leopold & Magna (2273.4s)!
            {"parallel": [
                {"emote": "leopold", "kind": "smile", "frames": 55, "offset_x": 0, "offset_y": -10},
                {"emote": "magna", "kind": "smile", "frames": 55, "offset_x": 0, "offset_y": -10},
                _say(dm, "210001"),
            ]},
            {"wait": 10},
            _say(dm, "210002"),
            {"wait": 10},
            _say(dm, "210003"),
            # Gap d03->d04: Camera pans up to (550, 826), Elephim flies down to (545, 531), duo turns up!
            {"show": "elephim"},
            # JP 2290..2293: Magna goes around Leopold on his right, then
            # stays behind him until both step back from the aura at line 12.
            {"dir": "leopold", "facing": "up", "sync": True},
            {"parallel": [
                {"camera": {"to_pos": (550, 826), "speed": 14}},
                {"move": "elephim", "to_pos": _p58x116(545, 531), "speed": 18},
                {"move": "leopold", "to_pos": _p58x116(544, 795), "speed": 14, "face_dir": False},
                {"move": "magna", "to_pos": _p58(585, 810), "speed": 14},
            ]},
            {"dir": "leopold", "facing": "up"},
            {"dir": "magna", "facing": "up"},
            {"dir": "elephim", "facing": "down", "sync": True},
            {"wait": 10},
            _say(dm, "210004"),
            {"wait": 10},
            _say(dm, "210005"),
            {"wait": 10},
            _say(dm, "210006"),
            # Gap d06->d07: Elephim note (♪) (2307.4s)
            {"emote": "elephim", "kind": "note", "frames": 50, "offset_x": 0, "offset_y": -10},
            {"wait": 40},
            _say(dm, "210007"),
            # Gap d07->d08: Elephim floats slightly closer, question (?) (2314.9s)
            {"move": "elephim", "to_pos": _p58x116(545, 565), "speed": 10},
            {"dir": "elephim", "facing": "down", "sync": True},
            {"emote": "elephim", "kind": "question", "frames": 50, "offset_x": 0, "offset_y": -10},
            {"wait": 40},
            _say(dm, "210008"),
            # Gap d08->d09: Elephim silence (...) (2324.2s) -> Leopold & Magna twin sweat (2325.9s)!
            {"emote": "elephim", "kind": "silence", "frames": 55, "offset_x": 0, "offset_y": -10},
            {"wait": 50},
            {"parallel": [
                {"emote": "leopold", "kind": "sweat", "frames": 50, "offset_x": 0, "offset_y": -10},
                {"emote": "magna", "kind": "sweat", "frames": 50, "offset_x": 0, "offset_y": -10},
            ]},
            {"wait": 16},
            _say(dm, "210009"),
            # d10: Magna sweat emote (2333.7s)
            {"parallel": [
                {"emote": "magna", "kind": "sweat", "frames": 50, "offset_x": 0, "offset_y": -10},
                _say(dm, "210010"),
            ]},
            {"wait": 10},
            _say(dm, "210011"),
            # Gap d11->d12: BGM switches 400305->400320; Elephim erupts in looping blue aura!
            {"system_se": 17},
            {"bgm_fadeout": 60},
            {"wait": 16},
            # JP 2344.04: the chime and gust begin together.
            {"se": 24},
            {"se": 379},
            # JP 2344.04: two short waves spread from the hem, nine ticks apart.
            # Only the persistent blue aura is projected into screen coordinates.
            _bmb("2656", 2656, "eff_shockwave1_purple_S.bmb", 545, 659),
            {"wait": 9},
            _bmb("2657", 2657, "eff_shockwave1_purple_S.bmb", 545, 659),
            fairy_aura((491, 452)),
            {"shake": {"power": 2, "speed": 3, "duration": 20}},
            {"parallel": [
                {"move": "leopold", "to_pos": _p58x116(544, 855), "speed": 16, "face_dir": False},
                {"move": "magna", "to_pos": _p58(585, 845), "speed": 16, "face_dir": False},
            ]},
            {"dir": "leopold", "facing": "up"},
            {"dir": "magna", "facing": "up", "sync": True},
            {"bgm": BGM_FORTRESS1, "fade": 20},
            {"wait": 30},
            _say(dm, "210012"),
            {"wait": 40},
            {"letterbox": False},
            {"bgm_fadeout": 60},
            _stop_bmb(2655),
        ],
    }
    return merge_chunk_specs(
        [{"spec": spec, "director_eid": 200000, "strip_end_scene": False}],
        [],
        {},
        tellers,
    )


# ---------------------------------------------------------------------------
# Scene 9: 398060802 — 강한 사자 (sm17, 12 dlgs, BGM 400320->400315)
# ---------------------------------------------------------------------------

def build_398060802(scene_json: dict[str, Any], assets: dict[str, bytes]) -> dict[str, Any]:
    dm = _dmap(scene_json)
    tellers = _tellers(scene_json)
    extra_res = [{"id": 1, "name": FN_POSE}]

    spec = {
        "version": ebc.DEFAULT_VERSION,
        "map_id": 17,
        "base_map_cpk": MAP_298201_CPK,
        "start_tile": (9, 15),
        "start_dir": "up",
        "camera": {"pos": (550, 884)},
        "bgm": BGM_FORTRESS1,
        "bgm_fade": 20,
        "fade_in": {"rgb": (0, 0, 0), "speed": 3, "layer": 3, "hold": 16},
        "fade_out": {"rgb": (0, 0, 0), "speed": 2, "layer": 3, "hold": 40},
        "letterbox": True,
        "actors": [
            _npc("elephim", 200001, NPC_ELEPHIM, ELEPHIM_PATH, "down", size=(58, 116), visible=True),
            _npc("leopold", 200002, NPC_LEOPOLD, _p58x116(459, 931), "up", size=(58, 116), visible=True),
            _npc("magna", 200003, NPC_MAGNA, (492, 770), "up", size=(58, 58), visible=True),
            _obj("magna_down", 200004, 1, (440, 774), (116, 116), POSE_MAGNA_DOWN, visible=False, revers=1),
            _obj("leo_sword", 200005, 1, (489, 707), (116, 216), POSE_LEO_SWORD, visible=False, scale=100),
            _obj("magna_cast", 200006, 1, _p116(602, 892), (116, 116), POSE_MAGNA_CAST, visible=False),
        ],
        "steps": [
            # JP 2368.3 and 2370.9 are two different hits. The first is
            # thunder on Elephim. Only the returning light knocks Magna down.
            fairy_aura(ELEPHIM_PATH),
            {"wait": 48},
            _bmb("2058", 2058, "bm_2022_thunder3.bmb", 546, 612),
            {"wait": 150},
            {"se": 45},
            _bmb("2800", 2800, "atk_blow5_yellow.bmb", 546, 828),
            {"wait": 22},
            {"move": "magna", "to_pos": (492, 847), "speed": 36, "face_dir": False},
            {"parallel": [
                _say(dm, "210001"),
                {"wait": 17},
                {"swap_pose": ("magna", "magna_down")},
                {"move": "leopold", "to_pos": _p58x116(459, 859), "speed": 22},
                # The staged 87 px walk owns his facing for 40 ticks.
                # Turn to the fallen Magna during line 1 (JP 2372.3).
                {"wait": 42},
                {"dir": "leopold", "facing": "right"},
            ]},
            _say(dm, "210002"),
            # d03: Elephim note (♪) emote (2380.5s)!
            {"parallel": [
                {"emote": "elephim", "kind": "note", "frames": 50, "offset_x": 0, "offset_y": -10},
                _say(dm, "210003"),
            ]},
            {"wait": 10},
            _say(dm, "210004"),
            # d05: Magna gets up to (546, 901)
            {"teleport": "magna", "to_pos": _p58(546, 901)},
            {"swap_pose": ("magna_down", "magna")},
            {"dir": "magna", "facing": "up", "sync": True},
            _say(dm, "210005"),
            # JP 2394.0..2394.7: a green ring under Elephim's blue aura.
            # The casting clip draws below its origin. No foreground crystals.
            {"wait": 24},
            {"system_se": 40},
            _bmb("2658", 2658, "gm_3000_activation_back.bmb", 546, 624, layer=1),
            {"wait": 75},
            # d06: Leopold steps forward to (460, 814)
            {"move": "leopold", "to_pos": _p58x116(460, 814), "speed": 14},
            {"dir": "leopold", "facing": "up", "sync": True},
            _say(dm, "210006"),
            # JP 2401.25..2404: a second hit on Magna makes Leopold turn,
            # then he moves half a tile back to face the fairy again.
            {"wait": 14},
            {"se": 46},
            _bmb("2801", 2801, "atk_blow5_yellow.bmb", 546, 892),
            {"wait": 24},
            {"dir": "leopold", "facing": "right"},
            {"emote": "leopold", "kind": "exclamation", "frames": 50, "offset_x": 0, "offset_y": -10},
            {"move": "leopold", "to_pos": (405, 683), "speed": 14, "face_dir": False},
            {"dir": "leopold", "facing": "up", "sync": True},
            _say(dm, "210007"),
            {"wait": 10},
            _say(dm, "210008"),
            {"wait": 10},
            # JP 2414: the flash is on the raised tip as d09 begins.
            {"parallel": [
                _say(dm, "210009"),
                {"wait": 24},
                {"move": "leopold", "to_pos": (492, 683), "speed": 64},
                # Finish the 14-tick sidestep before setting the facing
                # restored when he lowers the sword (JP 2420.6).
                {"wait": 16},
                {"dir": "leopold", "facing": "up"},
                {"swap_pose": ("leopold", "leo_sword")},
                {"se": 46},
                _bmb("2800", 2800, "atk_blow5_yellow.bmb", 557, 720),
            ]},
            {"bgm_fadeout": 60},
            {"bgm": BGM_MOUNTAINS1, "fade": 20},
            {"parallel": [
                _say(dm, "210010"),
                {"wait": 54},
                {"swap_pose": ("leo_sword", "leopold")},
            ]},
            {"dir": "leopold", "facing": "right", "sync": True},
            # JP 2427: make room for Magna as he steps past Leopold.
            {"parallel": [
                _say(dm, "210011"),
                {"wait": 30},
                {"move": "leopold", "to_pos": (463, 683), "speed": 16, "face_dir": False},
                {"move": "magna", "to_pos": (531, 801), "speed": 30, "face_dir": False},
            ]},
            {"swap_pose": ("magna", "magna_cast")},
            {"dir": "leopold", "facing": "up", "sync": True},
            {"wait": 10},
            _say(dm, "210012"),
            {"wait": 40},
            {"letterbox": False},
            {"bgm_fadeout": 60},
            _stop_bmb(2655),
        ],
    }
    return merge_chunk_specs(
        [{"spec": spec, "director_eid": 200000, "strip_end_scene": False}],
        extra_res,
        {FN_POSE: assets[FN_POSE]},
        tellers,
    )


# ---------------------------------------------------------------------------
# Scene 10: 398060803 — 열세 (sm17, 12 dlgs, BGM 400320->400319)
# ---------------------------------------------------------------------------

def build_398060803(scene_json: dict[str, Any], assets: dict[str, bytes]) -> dict[str, Any]:
    dm = _dmap(scene_json)
    tellers = _tellers(scene_json)
    extra_res = [{"id": 1, "name": FN_POSE}]

    spec = {
        "version": ebc.DEFAULT_VERSION,
        "map_id": 17,
        "base_map_cpk": MAP_298201_CPK,
        "start_tile": (9, 15),
        "start_dir": "up",
        "camera": {"pos": (550, 884)},
        "bgm": BGM_FORTRESS1,
        "bgm_fade": 20,
        "fade_in": {"rgb": (0, 0, 0), "speed": 3, "layer": 3, "hold": 16},
        "fade_out": {"rgb": (0, 0, 0), "speed": 2, "layer": 3, "hold": 40},
        "letterbox": True,
        "actors": [
            _npc("elephim", 200001, NPC_ELEPHIM, ELEPHIM_PATH, "down", size=(58, 116), visible=True),
            _obj("leo_sword", 200002, 1, _p116_tall(489, 855), (116, 216), POSE_LEO_SWORD, visible=True, scale=100),
            _npc("leopold", 200003, NPC_LEOPOLD, _p58x116(489, 882), "up", size=(58, 116), visible=False),
            _obj("magna_down", 200004, 1, _p116(601, 908), (116, 116), POSE_MAGNA_DOWN, visible=True),
            _obj("magna_cast", 200005, 1, (492, 774), (116, 116), POSE_MAGNA_CAST, visible=False),
            _npc("magna", 200006, NPC_MAGNA, (550, 844), "up", size=(58, 58), visible=False),
            _npc("mediena", 200007, NPC_MEDIENA, _p58(535, 1500), "up", size=(58, 58), visible=False),
            _obj("medie_c1", 200008, 1, _p116(538, 793), (116, 116), POSE_MEDIE_CAST1, visible=False),
            _obj("medie_c2", 200009, 1, _p116(538, 793), (116, 116), POSE_MEDIE_CAST2, visible=False),
        ],
        "steps": [
            fairy_aura(ELEPHIM_PATH),
            {"wait": 16},
            # JP 2461..2467: lower the sword, retreat, look right. Magna
            # stands up during d02 before taking a step and raising his staff.
            {"parallel": [
                _say(dm, "210001"),
                {"wait": 60},
                {"swap_pose": ("leo_sword", "leopold")},
                {"move": "leopold", "to_pos": (434, 741), "speed": 12, "face_dir": False},
                {"wait": 66},
                {"dir": "leopold", "facing": "right"},
            ]},
            {"parallel": [
                _say(dm, "210002"),
                {"wait": 50},
                {"swap_pose": ("magna_down", "magna")},
            ]},
            {"move": "magna", "to_pos": (550, 828), "speed": 12},
            {"swap_pose": ("magna", "magna_cast")},
            {"wait": 14},
            {"se": 24},
            *black_magic(604, 928),
            _say(dm, "210003"),
            # Gap d03->d04 (4.5s): BGM switches 400320->400319; huge yellow blast intercepts Elephim!
            {"bgm_fadeout": 60},
            {"dir": "leopold", "facing": "up", "sync": True},
            {"se": 40},
            _bmb("2058", 2058, "bm_2031_thunder4.bmb", 546, 612),
            # The strike lands about 0.8 s into the clip. Keep the aura on
            # the starting cell until the flash covers the retreat (JP 2477.5).
            {"wait": 48},
            _stop_bmb(2655),
            {"move": "elephim", "to_pos": ELEPHIM_RECOIL, "speed": 21, "face_dir": False},
            fairy_aura(ELEPHIM_RECOIL),
            {"bgm": BGM_THUNDER_MT, "fade": 20},
            {"wait": 112},
            _say(dm, "210004"),
            {"swap_pose": ("magna_cast", "magna")},
            {"dir": "magna", "facing": "down", "sync": True},
            # Mediena is already walking between them during d05.
            {"parallel": [
                _say(dm, "210005"),
                {"wait": 30},
                {"show": "mediena"},
                {"move": "mediena", "to_pos": _p58(535, 903), "speed": 42},
                {"dir": "magna", "facing": "left"},
            ]},
            {"dir": "leopold", "facing": "right"},
            {"dir": "magna", "facing": "left"},
            {"dir": "mediena", "facing": "right", "sync": True},
            _say(dm, "210006"),
            {"dir": "mediena", "facing": "left", "sync": True},
            _say(dm, "210007"),
            # Gap d07->d08: Mediena silence (...) emote (2500.5s) trying to remember Leopold's name!
            {"emote": "mediena", "kind": "silence", "frames": 60, "offset_x": 0, "offset_y": -10},
            {"wait": 50},
            _say(dm, "210008"),
            # Gap d08->d09: Mediena steps up to (538, 793) facing Elephim
            {"move": "mediena", "to_pos": _p58(538, 793), "speed": 14},
            {"dir": "mediena", "facing": "up"},
            {"dir": "leopold", "facing": "up"},
            {"dir": "magna", "facing": "up", "sync": True},
            # Stars are already circling Mediena on d09.
            {"swap_pose": ("mediena", "medie_c1")},
            _say(dm, "210009"),
            {"wait": 10},
            _say(dm, "210010"),
            {"move": "magna", "to_pos": _p58(601, 940), "speed": 14, "face_dir": False},
            {"dir": "magna", "facing": "up", "sync": True},
            _say(dm, "210011"),
            # Gap d11->d12: Mediena note (♪) emote (2524.3s)!
            {"emote": "medie_c1", "kind": "note", "frames": 50, "offset_x": 0, "offset_y": -10},
            {"wait": 42},
            {"swap_pose": ("medie_c1", "medie_c2")},
            _say(dm, "210012"),
            {"wait": 40},
            {"letterbox": False},
            {"bgm_fadeout": 60},
            _stop_bmb(2655),
        ],
    }
    # JP 2460–2530 and EN 3232–3316: the sunset fog has cleared on this
    # visit to map 17. Elephim's aura and the lightning remain active.
    return merge_chunk_specs(
        [{"spec": spec, "director_eid": 200000, "strip_end_scene": False, "ambience": False}],
        extra_res,
        {FN_POSE: assets[FN_POSE]},
        tellers,
    )


# ---------------------------------------------------------------------------
# Scene 11: 398060804 — 그리고 태어난 요정담 (5-submap storybook epilogue, 48 dlgs)
#   sm18 -> sm21 -> [black] -> sm20 -> sm19 -> sm20 -> sm00
#   BGMs: 400319 -> 400302 -> 400201
# ---------------------------------------------------------------------------

def build_398060804(scene_json: dict[str, Any], assets: dict[str, bytes]) -> dict[str, Any]:
    dm = _dmap(scene_json)
    tellers = _tellers(scene_json)
    extra_res = [
        {"id": 1, "name": FN_POSE},
        {"id": 2, "name": FN_PROP},
    ]

    # Chunk 1: sm18 restored_green_woods_a (cam=(550, 798)) — Elephim vs Mediena clash + white flash
    flash_wait = 140
    p1 = {
        "version": ebc.DEFAULT_VERSION,
        "map_id": 18,
        "base_map_cpk": MAP_298201_CPK,
        "start_tile": (9, 14),
        "start_dir": "up",
        "camera": {"pos": (550, 798)},
        "bgm": BGM_THUNDER_MT,
        "bgm_fade": 20,
        "fade_in": {"rgb": (0, 0, 0), "speed": 2, "layer": 3, "hold": 20},
        "fade_out": False,
        "letterbox": True,
        "actors": [
            _npc("elephim", 200001, NPC_ELEPHIM, ELEPHIM_DUEL, "down", size=(58, 116), visible=True),
            _obj("medie_c1", 200002, 1, _p116(548, 830), (116, 116), POSE_MEDIE_CAST1, visible=True),
            _obj("medie_c2", 200003, 1, _p116(548, 830), (116, 116), POSE_MEDIE_CAST2, visible=False),
            _obj("blackout", 200004, 2, (198, 182), PROP_DARK_SZ, PROP_DARK_XY,
                 visible=False, layer=3, scale=550),
        ],
        "steps": [
            fairy_aura(ELEPHIM_DUEL),
            {"wait": 30},
            _say(dm, "210001"),
            {"wait": 12},
            _say(dm, "210002"),
            {"wait": 16},
            _say(dm, "210003"),
            {"swap_pose": ("medie_c1", "medie_c2")},
            {"wait": 10},
            _say(dm, "210004"),
            {"wait": 10},
            _say(dm, "210005"),
            {"swap_pose": ("medie_c2", "medie_c1")},
            {"wait": 10},
            _say(dm, "210006"),
            # JP 2588.87..2593.5: glints between the casters, converging
            # rays and a white cut. Cover the lower edge of the hemisphere
            # before the field would show through again behind it.
            {"letterbox": False},
            _bmb("2803", 2803, "eff_twincle_single_white.bmb", 550, 670),
            {"wait": 34},
            {"se": 72},
            _bmb("2802", 2802, "bm_2054_artema.bmb", 550, 670),
            {"wait": 56},
            _stop_bmb(2655),
            {"bgm_fadeout": 60},
            # The hold runs alongside the wait. Bridge the backdrop swap by
            # two ticks: a shorter hold exposes black, a long one masks the dimming.
            {"fade": "out", "rgb": (255, 255, 255), "speed": 7, "layer": 3, "hold": flash_wait + 2},
            _stop_bmb(2803),
            _stop_bmb(2802),
            # JP 2590.8..2594.7: white recedes to black before the camp.
            {"show": "blackout"},
            {"wait": flash_wait},
            {"fade": "in", "rgb": (255, 255, 255), "speed": 3, "layer": 3, "hold": 20},
            {"fade": "out", "rgb": (0, 0, 0), "speed": 32, "layer": 3, "hold": 8},
            _move_map_cmd(21, 9, 14, ebc.DIR_UP),
        ],
    }

    # Chunk 2: sm21 restored_green_woods_b (cam=(550, 798)) + black interlude narration d21..d25
    p2 = {
        "version": ebc.DEFAULT_VERSION,
        "map_id": 21,
        "base_map_cpk": MAP_298201_CPK,
        "start_tile": (9, 14),
        "start_dir": "up",
        "camera": {"pos": (550, 798)},
        "bgm": BGM_FOREST1,
        "bgm_fade": 30,
        "fade_in": {"rgb": (0, 0, 0), "speed": 3, "layer": 3, "hold": 20},
        "fade_out": False,
        "letterbox": True,
        "actors": [
            _npc("leopold", 200001, NPC_LEOPOLD, _p58x116(500, 680), "up", size=(58, 116), visible=True),
            _npc("magna", 200002, NPC_MAGNA, _p58(550, 580), "up", size=(58, 58), visible=True),
            # The final camera is (550,580). Cover its field below the dialogue
            # UI until move_map disposes this map, regardless of reading speed.
            _obj("narration", 200003, 2, (198, 0), PROP_DARK_SZ, PROP_DARK_XY,
                 visible=False, layer=3, scale=550),
        ],
        "steps": [
            {"wait": 18},
            _say(dm, "210007"),
            {"wait": 10},
            _say(dm, "210008"),
            {"wait": 10},
            _say(dm, "210009"),
            {"wait": 10},
            _say(dm, "210010"),
            # Leopold walks up beside Magna (495, 575), facing each other
            {"move": "leopold", "to_pos": _p58x116(495, 575), "speed": 14},
            {"dir": "leopold", "facing": "right"},
            {"dir": "magna", "facing": "left", "sync": True},
            _say(dm, "210011"),
            {"wait": 10},
            _say(dm, "210012"),
            {"wait": 10},
            _say(dm, "210013"),
            {"wait": 10},
            _say(dm, "210014"),
            # d15: Leopold turns down with sweat emote (2645.0s)
            {"dir": "leopold", "facing": "down", "sync": True},
            {"parallel": [
                {"emote": "leopold", "kind": "sweat", "frames": 50, "offset_x": 0, "offset_y": -10},
                _say(dm, "210015"),
            ]},
            {"dir": "leopold", "facing": "right", "sync": True},
            _say(dm, "210016"),
            {"wait": 10},
            _say(dm, "210017"),
            {"wait": 10},
            _say(dm, "210018"),
            # Gap d18->d19: Magna steps up to (555, 505) facing up, Leopold turns up
            {"move": "magna", "to_pos": _p58(555, 505), "speed": 14},
            {"dir": "magna", "facing": "up"},
            {"dir": "leopold", "facing": "up", "sync": True},
            _say(dm, "210019"),
            {"wait": 10},
            _say(dm, "210020"),
            # Fade to black for storybook interlude narration d21..d25 (2675.9..2706.5s)
            {"wait": 24},
            {"fade": "out", "rgb": (0, 0, 0), "speed": 2, "layer": 3, "hold": 40},
            {"show": "narration"},
            {"wait": 20},
            _say(dm, "210021"),
            {"wait": 12},
            _say(dm, "210022"),
            {"wait": 12},
            _say(dm, "210023"),
            {"wait": 24},
            _say(dm, "210024"),
            {"wait": 10},
            _say(dm, "210025"),
            {"wait": 20},
            {"letterbox": False},
            {"bgm_fadeout": 60},
            _move_map_cmd(20, 23, 14, ebc.DIR_LEFT),
        ],
    }

    # Chunk 3: sm20 royal_town_street part 1 (SWITCH_804 == 0, cam=(1336, 798))
    p3 = {
        "version": ebc.DEFAULT_VERSION,
        "map_id": 20,
        "base_map_cpk": MAP_298201_CPK,
        "start_tile": (23, 14),
        "start_dir": "left",
        "camera": {"pos": (1336, 798)},
        "bgm": BGM_VILLAGE,
        "bgm_fade": 30,
        "fade_in": {"rgb": (0, 0, 0), "speed": 3, "layer": 3, "hold": 16},
        "fade_out": False,
        "letterbox": True,
        "actors": [
            _npc("leo_t1", 200001, NPC_LEOPOLD, _p58x116(1590, 624), "left", size=(58, 116), visible=True),
            _npc("twn_top", 200002, NPC_TWN_MAN, _p58(1218, 490), "down", size=(58, 58), visible=True),
            _npc("twn_blnd", 200003, NPC_TWN_BLNDM, _p58(1275, 699), "up", size=(58, 58), visible=True),
            _npc("twn_grn", 200004, NPC_TWN_GRNW, _p58(1504, 738), "up", size=(58, 58), visible=True),
        ],
        "steps": [
            {"parallel": [
                _say(dm, "210026"),
                {"move": "leo_t1", "to_pos": _p58x116(1050, 624), "speed": 20},
            ]},
            {"dir": "twn_blnd", "facing": "left"},
            {"dir": "twn_grn", "facing": "left", "sync": True},
            {"wait": 16},
            {"letterbox": False},
            {"fade": "out", "rgb": (0, 0, 0), "speed": 4, "layer": 3, "hold": 14},
            _move_map_cmd(19, 9, 14, ebc.DIR_UP),
        ],
    }

    # Chunk 4: sm19 royal_palace_courtyard (cam=(550, 798))
    p4 = {
        "version": ebc.DEFAULT_VERSION,
        "map_id": 19,
        "base_map_cpk": MAP_298201_CPK,
        "start_tile": (9, 14),
        "start_dir": "up",
        "camera": {"pos": (550, 798)},
        "bgm": None,
        "fade_in": {"rgb": (0, 0, 0), "speed": 4, "layer": 3, "hold": 14},
        "fade_out": False,
        "letterbox": True,
        "actors": [
            _npc("leo_p", 200001, NPC_LEOPOLD, _p58x116(545, 830), "up", size=(58, 116), visible=True),
            _npc("father", 200002, NPC_FATHER, _p58(545, 674), "down", size=(58, 58), visible=False),
            _npc("p_onl1", 200003, NPC_TWN_BLNDM, _p58(375, 795), "up", size=(58, 58), visible=False),
            _npc("p_onl2", 200004, NPC_TWN_BLNDW, _p58(430, 795), "up", size=(58, 58), visible=False),
            _npc("p_onl3", 200005, NPC_BUTLER, _p58(665, 785), "up", size=(58, 58), visible=False),
            _npc("p_onl4", 200006, NPC_TWN_GRNW, _p58(715, 820), "up", size=(58, 58), visible=False),
        ],
        "steps": [
            # Part A: Leopold walks up to palace door, knocks & waits, then turns away rejected
            {"move": "leo_p", "to_pos": _p58x116(545, 682), "speed": 14},
            {"dir": "leo_p", "facing": "up", "sync": True},
            {"wait": 60},
            {"dir": "leo_p", "facing": "down", "sync": True},
            {"wait": 16},
            _say(dm, "210027"),
            {"move": "leo_p", "to_pos": _p58x116(418, 760), "speed": 14},
            # Quick fade cut to Part B: Father at door + crowd + Leopold sweat emote (2742.8s)!
            {"fade": "out", "rgb": (0, 0, 0), "speed": 6, "layer": 3, "hold": 10},
            {"teleport": "leo_p", "to_pos": _p58x116(545, 795)},
            {"dir": "leo_p", "facing": "up"},
            {"show": "father"},
            {"show": "p_onl1"},
            {"show": "p_onl2"},
            {"show": "p_onl3"},
            {"show": "p_onl4"},
            {"sync": True},
            {"fade": "in", "rgb": (0, 0, 0), "speed": 6, "layer": 3, "hold": 10},
            {"emote": "leo_p", "kind": "sweat", "frames": 50, "offset_x": 0, "offset_y": -10},
            {"wait": 55},
            {"letterbox": False},
            {"fade": "out", "rgb": (0, 0, 0), "speed": 4, "layer": 3, "hold": 14},
            _set_switch(SWITCH_804, 1),
            {"sync": True},
            _move_map_cmd(20, 9, 14, ebc.DIR_DOWN),
        ],
    }

    # Chunk 5: sm20 royal_town_street part 2 (SWITCH_804 == 1, cam=(552,798)->(844,798)->(728,798))
    p5 = {
        "version": ebc.DEFAULT_VERSION,
        "map_id": 20,
        "base_map_cpk": MAP_298201_CPK,
        "start_tile": (9, 14),
        "start_dir": "down",
        "camera": {"pos": (552, 798)},
        "bgm": None,
        "fade_in": {"rgb": (0, 0, 0), "speed": 4, "layer": 3, "hold": 14},
        "fade_out": False,
        "letterbox": True,
        "actors": [
            # Hide Chunk 3's actors explicitly (same event_ids 200001..200004 reused cleanly!)
            _npc("leo_t1", 200001, NPC_LEOPOLD, _p58x116(548, 650), "down", size=(58, 116), visible=True),
            _npc("twn_top", 200002, NPC_TWN_MAN, _p58(1218, 490), "down", size=(58, 58), visible=False),
            _npc("twn_blnd", 200003, NPC_TWN_BLNDM, _p58(944, 557), "left", size=(58, 58), visible=False),
            _npc("twn_grn", 200004, NPC_TWN_GRNW, _p58(1504, 738), "up", size=(58, 58), visible=False),
            # New Chunk 5 actors
            _npc("elder", 200005, NPC_ELDER, _p58(548, 730), "up", size=(58, 58), visible=True),
            _npc("leo_toad", 200006, NPC_LEOPOLD_TOAD, _p58(840, 691), "down", size=(58, 58), visible=False),
            _npc("magna_t", 200007, NPC_MAGNA, _p58(838, 1420), "up", size=(58, 58), visible=False),
            _npc("medie_t", 200008, NPC_MEDIENA, _p58(844, 150), "down", size=(58, 58), visible=False),
            _npc("ele_t", 200009, NPC_ELEPHIM, _p58x116(440, 663), "right", size=(58, 116), visible=False),
            _npc("kid1", 200010, NPC_DAUGHTER, _p58(330, 640), "right", size=(58, 58), visible=False),
            _npc("kid2", 200011, NPC_KID_GIRL2, _p58(330, 695), "right", size=(58, 58), visible=False),
            # All three children come from the left along the road (JP 2821..2822).
            _npc("kid4", 200013, NPC_KID_BOY2, _p58(330, 572), "right", size=(58, 58), visible=False),
        ],
        "steps": [
            {"wait": 12},
            _say(dm, "210028"),
            # The elder exits left and the blond passer-by approaches behind Leopold.
            {"show": "twn_blnd"},
            {"parallel": [
                {"move": "elder", "to_pos": _p58(154, 751), "speed": 24},
                {"move": "twn_blnd", "to_pos": _p58(754, 557), "speed": 18},
            ]},
            {"hide": "elder"},
            # JP 2756.7: line 29 is already in the rightward tracking shot.
            {"parallel": [
                {"camera": {"to_pos": (844, 798), "speed": 20}},
                {"move": "leo_t1", "to_pos": _p58x116(840, 654), "speed": 20},
                {"move": "twn_blnd", "to_pos": _p58(404, 557), "speed": 20},
                _say(dm, "210029"),
            ]},
            {"hide": "twn_blnd"},
            {"emote": "leo_t1", "kind": "exclamation", "frames": 45, "offset_x": 0, "offset_y": -10},
            {"wait": 30},
            {"dir": "leo_t1", "facing": "down", "sync": True},
            # d30: Magna walks up to (838, 807)
            {"show": "magna_t"},
            {"parallel": [
                _say(dm, "210030"),
                {"move": "magna_t", "to_pos": _p58(838, 807), "speed": 34},
            ]},
            {"dir": "magna_t", "facing": "up", "sync": True},
            # Gap d30->d31: Purple smoke transforms Leopold Lion -> Toad (100015850)! Magna sweat (2774.2s)!
            {"se": 24},
            *black_magic(840, 881),
            {"wait": 104},
            {"se": 108},
            transform_smoke(840, 705),
            {"wait": 66},
            {"swap_pose": ("leo_t1", "leo_toad")},
            {"wait": 140},
            {"emote": "magna_t", "kind": "sweat", "frames": 50, "offset_x": 0, "offset_y": -10},
            {"wait": 36},
            _say(dm, "210031"),
            # Gap d31->d32: Purple smoke reverts Toad -> Lion; Mediena walks down to (844, 538); Magna '!' (2787.4s)!
            # JP 2779.22 / 2780.21: a second caster reverses the transformation.
            {"system_se": 40},
            {"wait": 60},
            {"se": 108},
            transform_smoke(840, 705, 2337),
            {"wait": 66},
            {"swap_pose": ("leo_toad", "leo_t1")},
            {"wait": 42},
            {"show": "medie_t"},
            {"parallel": [
                {"move": "medie_t", "to_pos": _p58(844, 538), "speed": 28},
                {"move": "magna_t", "to_pos": _p58(780, 749), "speed": 16, "face_dir": False},
            ]},
            {"dir": "magna_t", "facing": "up"},
            {"dir": "medie_t", "facing": "down", "sync": True},
            {"parallel": [
                {"emote": "magna_t", "kind": "exclamation", "frames": 45, "offset_x": 0, "offset_y": -10},
                _say(dm, "210032"),
            ]},
            # Gap d32->d33: Magna flees right off-screen
            {"move": "magna_t", "to_pos": _p58(1240, 780), "speed": 34},
            {"hide": "magna_t"},
            _say(dm, "210033"),
            # d34: Elephim enters from left to (629, 663) with note (♪) (2798.9s)!
            {"show": "ele_t"},
            {"move": "ele_t", "to_pos": _p58x116(629, 663), "speed": 16},
            {"dir": "ele_t", "facing": "right", "sync": True},
            {"parallel": [
                {"emote": "ele_t", "kind": "note", "frames": 50, "offset_x": 0, "offset_y": -10},
                _say(dm, "210034"),
            ]},
            # JP 2805..2810: Mediena stops just past Elephim before exiting.
            # Both the pause and Leopold's approach happen during narration.
            {"parallel": [
                {"move": "ele_t", "to_pos": _p58x116(735, 605), "speed": 14},
                {"move": "medie_t", "to_pos": _p58(902, 596), "speed": 14},
            ]},
            {"dir": "medie_t", "facing": "left", "sync": True},
            {"parallel": [
                _say(dm, "210035"),
                {"wait": 55},
                {"move": "medie_t", "to_pos": _p58(1240, 596), "speed": 26},
                {"wait": 18},
                {"emote": "ele_t", "kind": "silence", "frames": 75, "offset_x": 0, "offset_y": -10},
                {"wait": 86},
                {"move": "leo_t1", "to_pos": _p58x116(775, 620), "speed": 14},
            ]},
            {"hide": "medie_t"},
            {"dir": "leo_t1", "facing": "up", "sync": True},
            {"emote": "leo_t1", "kind": "sweat", "frames": 50, "offset_x": 0, "offset_y": -10},
            {"wait": 30},
            _say(dm, "210036"),
            # d37..d39: Camera pans left to (728, 798), kids gather around Elephim & Leopold for stories!
            {"camera": {"to_pos": (728, 798), "speed": 18}},
            {"dir": "ele_t", "facing": "left"},
            {"dir": "leo_t1", "facing": "left"},
            {"show": "kid1"},
            {"show": "kid2"},
            {"show": "kid4"},
            {"parallel": [
                {"move": "kid1", "to_pos": _p58(607, 627), "speed": 24},
                {"move": "kid2", "to_pos": _p58(665, 696), "speed": 24},
                {"move": "kid4", "to_pos": _p58(715, 690), "speed": 24},
                _say(dm, "210037"),
            ]},
            {"dir": "kid1", "facing": "right"},
            {"dir": "kid2", "facing": "up"},
            {"dir": "kid4", "facing": "up", "sync": True},
            _say(dm, "210038"),
            {"wait": 10},
            _say(dm, "210039"),
            {"wait": 24},
            {"letterbox": False},
            {"fade": "out", "rgb": (0, 0, 0), "speed": 3, "layer": 3, "hold": 16},
            _move_map_cmd(0, 9, 14, ebc.DIR_DOWN),
        ],
    }

    # Chunk 6: sm00 mansion_study_room (cam=(550, 798)) — Mother & Daughter bedroom epilogue + fairy sparkles
    # One layer darkens both the room and Mother. Swap it atomically so that
    # neither an unshaded frame nor two overlapping shades can flash through.
    trail = []
    for phase in range(1, STUDY_PHASES):
        trail.append({"swap_pose": (f"light_{phase - 1}", f"light_{phase}"), "sync": False})
        # The runtime consumed 88 wait ticks in 1.5 s on SubTester.
        trail.append({"wait": 60 // STUDY_HZ})
    trail.append({"swap_pose": (f"light_{STUDY_PHASES - 1}", "light_0")})
    p6 = {
        "version": ebc.DEFAULT_VERSION,
        "map_id": 0,
        "base_map_cpk": MAP_298201_CPK,
        "start_tile": (9, 14),
        "start_dir": "down",
        "camera": {"pos": (550, 798)},
        "bgm": None,
        "fade_in": {"rgb": (0, 0, 0), "speed": 3, "layer": 3, "hold": 16},
        "fade_out": {"rgb": (0, 0, 0), "speed": 1, "layer": 3, "hold": 45},
        "letterbox": True,
        "actors": [
            # The rug hides the open book (layer 1). Cushions stay below the family.
            _obj("rug_cover", 200001, 2, (512, 658), PROP_RUG_SZ, PROP_RUG_XY, visible=False, layer=2, scale=100),
            _obj("cush_l", 200002, 2, (466, 620), PROP_CUSH_SZ, PROP_CUSH_XY, visible=True, layer=1, scale=100),
            _obj("cush_r", 200003, 2, (559, 617), PROP_CUSH_SZ, PROP_CUSH_XY, visible=True, layer=1, scale=100),
            # The two 58 px cells start at the same book-relative anchors as in 0101.
            _obj("daught_sit", 200004, 2, (464, 566), (58, 58), PROP_DAUGHT_SIT_XY, visible=True, layer=2, scale=186),
            _obj("mother_sit", 200005, 2, (522, 566), (58, 58), PROP_MOTHER_SIT_XY, visible=True, layer=2, scale=186),
            # Keep the moving family above the closed book on the way out.
            _npc("daughter", 200006, NPC_DAUGHTER, _p58(505, 635), "right", size=(58, 58), visible=False, layer=3),
            _npc("mother", 200007, NPC_MOTHER, _p58(583, 632), "down", size=(58, 58), visible=False, layer=3),
            _obj("lamp", 200009, 2, (382, 944), (160, 60), PROP_LAMP_XY, layer=1, scale=100),
            _obj("unlit", 200010, 2, (382, 944), (160, 60), PROP_UNLIT_XY, visible=False, layer=1, scale=100),
            _npc("mother_door", 200008, NPC_MOTHER, _p58(459, 690), "down", visible=False, layer=1),
            # The lamp switch dims the near wall as well as the walking sprite.
            _obj("door", 200011, 2, DOOR_POS, DOOR_SIZE, PROP_DOOR_XY, layer=2, scale=100),
            _obj("glow", 200012, 2, (382, 944), (160, 60), PROP_GLOW_XY, layer=2, scale=100),
            *[_obj(f"light_{i}", 200101 + i, 2, (226, 225), STUDY_SIZE, _light_xy(i),
                   visible=False, layer=3, scale=300) for i in range(STUDY_PHASES)],
        ],
        "steps": [
            {"wait": 16},
            _say(dm, "210040"),
            {"wait": 10},
            _say(dm, "210041"),
            {"wait": 10},
            _say(dm, "210042"),
            {"wait": 10},
            _say(dm, "210043"),
            {"wait": 10},
            _say(dm, "210044"),
            {"wait": 10},
            _say(dm, "210045"),
            # d46: Mother closes book (rug_cover shown) and stands up!
            {"show": "rug_cover"},
            {"swap_pose": ("mother_sit", "mother")},
            {"dir": "mother", "facing": "down", "sync": True},
            {"wait": 10},
            _say(dm, "210046"),
            # d47: Daughter stands up facing Mother
            {"swap_pose": ("daught_sit", "daughter")},
            {"dir": "daughter", "facing": "right"},
            {"dir": "mother", "facing": "left", "sync": True},
            {"wait": 10},
            _say(dm, "210047"),
            {"wait": 10},
            _say(dm, "210048"),
            # Daughter leaves, Mother switches off the lamp, then the fairy crosses the room.
            {"letterbox": False},
            {"wait": 14},
            {"move": "daughter", "to_pos": _p58(160, 715), "speed": 24},
            {"hide": "daughter"},
            {"wait": 12},
            # JP 2890..2894.7: pass under the lintel, then turn off the lamp
            # at the near wall. Switch depth only after clearing the rug cover.
            {"move": "mother", "to_pos": _p58(459, 690), "speed": 16},
            {"swap_pose": ("mother", "mother_door")},
            {"move": "mother_door", "to_pos": _p58(459, 1013), "speed": 16},
            {"wait": 12},
            {"se": 406},
            {"parallel": [{"swap_pose": ("lamp", "unlit")}, {"hide": "glow"}, {"show": "light_0"}]},
            # JP 2894.7..2895.9: step back from the switch before turning.
            {"wait": 10},
            {"move": "mother_door", "to_pos": _p58(459, 1004), "speed": 7, "face_dir": False, "animate": False},
            {"wait": 48},
            {"dir": "mother_door", "facing": "up"},
            {"wait": 21},
            # JP 2896..2900.1: return to the rug, leave to the left.
            {"move": "mother_door", "to_pos": _p58(459, 766), "speed": 16},
            {"move": "mother_door", "to_pos": _p58(170, 766), "speed": 16},
            {"hide": "mother_door"},
            {"wait": 24},
            *trail,
            {"wait": 21},
            {"bgm_fadeout": 60},
            _set_switch(SWITCH_804, 0),
        ],
    }

    return merge_chunk_specs(
        [
            {"spec": p1, "director_eid": 200000, "strip_end_scene": True},
            {"spec": p2, "director_eid": 200010, "strip_end_scene": True},
            {"spec": p3, "director_eid": 200020, "switch": (SWITCH_804, 0), "strip_end_scene": True},
            {"spec": p4, "director_eid": 200030, "strip_end_scene": True},
            {"spec": p5, "director_eid": 200040, "switch": (SWITCH_804, 1), "strip_end_scene": True},
            {"spec": p6, "director_eid": 200050, "strip_end_scene": False},
        ],
        extra_res,
        {FN_POSE: assets[FN_POSE], FN_PROP: assets[FN_PROP]},
        tellers,
    )


# ---------------------------------------------------------------------------
# Gate 1 Structural + Roundtrip + TOC/ITOC Verifier
# ---------------------------------------------------------------------------

def verify_cpk_gate1(
    cpk_path: Path,
    stem: str,
    expected_pngs: list[str],
    expected_submaps: list[tuple[int, int, int]],
    active_map_ids: list[int],
    expected_rows: list[dict[str, Any]],
) -> dict[str, Any]:
    ebc.fix_cpk_toc_sort(cpk_path)
    if not ebc.verify_cpk_toc_sorted(cpk_path):
        raise RuntimeError(f"CriWare Sorted=1 / ITOC check failed: {cpk_path}")

    cf = gate1.CpkFile(cpk_path)
    toc_ids = [e.id for e in cf.entries]
    if len(toc_ids) != len(set(toc_ids)):
        raise RuntimeError(f"{cpk_path.name}: duplicate TOC IDs {toc_ids}")

    pack = cpk.Cpk.load_bytes(cpk_path.read_bytes(), encoding="utf-8")
    files = {e.filename: pack.file_bytes(e.toc_index) for e in pack.file_infos()}
    need = {f"{stem}_event.bin", f"{stem}_event_text.txt", f"{stem}_event_teller.txt", *expected_pngs}
    if set(files) != need:
        raise RuntimeError(f"{cpk_path.name}: file set mismatch: got {sorted(files)}, expected {sorted(need)}")

    for pfn in expected_pngs:
        if not pfn.startswith("c806p2_") or len(pfn) > 15:
            raise RuntimeError(f"{cpk_path.name}: custom asset violates prefix/length rule: {pfn!r}")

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
    bgms_used: list[str] = []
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
                    if c["op"] == "bgm":
                        acb = str(c["name"])
                        if not (JP_PACK / acb).is_file():
                            raise RuntimeError(f"{cpk_path.name}: missing BGM .acb in JP_PACK: {acb}")
                        bgms_used.append(acb)

    if not has_end_scene:
        raise RuntimeError(f"{cpk_path.name}: no director script ends with end_scene")

    raw_text = files[f"{stem}_event_text.txt"].decode("utf-8")
    if _JP_CHAR_RE.search(raw_text):
        raise RuntimeError(f"{cpk_path.name}: Japanese char found in event_text.txt")
    text_lines = [ln for ln in raw_text.split("\r\n") if ln]
    if len(text_lines) != len(expected_rows):
        raise RuntimeError(f"{cpk_path.name}: dialogue row count {len(text_lines)} != expected {len(expected_rows)}")
    for ln, exp_row in zip(text_lines, expected_rows):
        if ln.count(",") != 1:
            raise RuntimeError(f"{cpk_path.name}: unsafe ASCII comma in event_text line: {ln!r}")
        exp_line = f"{exp_row['row_id']},{ebc.sanitize_ko_text(str(exp_row['ko_event_text']))}"
        if ln != exp_line:
            raise RuntimeError(f"{cpk_path.name}: verbatim mismatch on {exp_row['row_id']}:\n  got: {ln!r}\n  exp: {exp_line!r}")

    raw_teller = files[f"{stem}_event_teller.txt"].decode("utf-8")
    if _JP_CHAR_RE.search(raw_teller):
        raise RuntimeError(f"{cpk_path.name}: Japanese char found in event_teller.txt")
    for ln in [x for x in raw_teller.split("\r\n") if x]:
        if ln.count(",") != 1:
            raise RuntimeError(f"{cpk_path.name}: unsafe ASCII comma in event_teller line: {ln!r}")

    trans_flags, trans_checked = gate1._check_scene_transitions(doc)
    verify_transitions(stem, doc, trans_flags)

    return {
        "cpk": cpk_path.name,
        "size": cpk_path.stat().st_size,
        "active_maps": active_map_ids,
        "events": total_events,
        "script_cmds": total_cmds,
        "text_rows": len(text_lines),
        "bgms": bgms_used,
        "pngs": expected_pngs,
        "toc_sorted": True,
        "itoc_bijection": True,
        "transition_flags": len(trans_flags),
        "transition_ops_checked": trans_checked,
    }


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--out-dir", type=Path, default=OUT_CPKS_DIR, help=f"Output directory (default: {OUT_CPKS_DIR})")
    args = ap.parse_args()

    scenes_by_id = load_part2_dialogues()
    assets = build_custom_assets()
    sub_298201 = [(i, w, event_height(i, h)) for i, w, h in ebc.load_submaps_from_map_cpk(MAP_298201_CPK)]

    out_dir: Path = args.out_dir
    out_dir.mkdir(parents=True, exist_ok=True)

    jobs: list[tuple[str, dict[str, Any], Path, list[str], list[int]]] = [
        ("398060501", build_398060501(scenes_by_id["398060501"]), TEMPLATE_3FILE, [], [11]),
        ("398060502", build_398060502(scenes_by_id["398060502"], assets), TEMPLATE_4FILE, [FN_POSE], [12]),
        ("398060503", build_398060503(scenes_by_id["398060503"], assets), TEMPLATE_4FILE, [FN_POSE], [12, 11, 13]),
        ("398060601", build_398060601(scenes_by_id["398060601"]), TEMPLATE_3FILE, [], [13]),
        ("398060602", build_398060602(scenes_by_id["398060602"], assets), TEMPLATE_4FILE, [FN_PROP], [14, 15, 16]),
        ("398060701", build_398060701(scenes_by_id["398060701"], assets), TEMPLATE_4FILE, [FN_POSE], [14, 10, 16]),
        ("398060702", build_398060702(scenes_by_id["398060702"]), TEMPLATE_3FILE, [], [17]),
        ("398060801", build_398060801(scenes_by_id["398060801"]), TEMPLATE_3FILE, [], [17]),
        ("398060802", build_398060802(scenes_by_id["398060802"], assets), TEMPLATE_4FILE, [FN_POSE], [17]),
        ("398060803", build_398060803(scenes_by_id["398060803"], assets), TEMPLATE_4FILE, [FN_POSE], [17]),
        ("398060804", build_398060804(scenes_by_id["398060804"], assets), TEMPLATE_5FILE, [FN_POSE, FN_PROP], [18, 21, 20, 19, 0]),
    ]

    total_rows = 0
    expected_total = 0
    reports = []
    for stem, doc, tpl, pngs, active_mids in jobs:
        cpk_out = ebc.build_scene_cpk(stem, doc, out_dir / f"{stem}.cpk", template_cpk=tpl)
        rep = verify_cpk_gate1(cpk_out, stem, pngs, sub_298201, active_mids, scenes_by_id[stem]["dialogue"])
        reports.append(rep)
        total_rows += rep["text_rows"]
        expected_total += len(scenes_by_id[stem]["dialogue"])
        print(f"PASS {stem}.cpk:", json.dumps(rep, ensure_ascii=False))

    if total_rows != 206 or total_rows != expected_total:
        raise RuntimeError(f"Dialogue count mismatch: compiled {total_rows} != expected {expected_total} (target 206)")
    print(
        f"\nALL 11 AREA-806 PART 2 CPKs VERIFIED "
        f"({total_rows}/206 verbatim KO dialogues, 0 JP chars, 0 ASCII commas, "
        f"{sum(r['transition_flags'] for r in reports)} verified Bomb visibility changes)."
    )


if __name__ == "__main__":
    main()
