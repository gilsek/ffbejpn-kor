#!/usr/bin/env python3
"""Compile Area 817 (수경의 무녀 / 水鏡の巫女 / Priestess of the Crystalline Waters · Folka) Part 2 scenes (Stages 5-8).

All 9 scenes run on visually-approved custom map CPK `build/out/story_reconstruct/817/29817100.cpk`
and output to `build/out/story_reconstruct/817/cpks/398170xxx.cpk`:
   1. 398170501.cpk (St5 용과의 대화:        sm10,                19 dlgs, BGM 400104->400301->400304, Leviathan emergence + splash + Folka staff)
   2. 398170502.cpk (St5 진정된 물의 신:     sm10->sm17,          23 dlgs, BGM quiet->400303->400203, Leviathan pact + Orde celebration)
   3. 398170601.cpk (St6 평온한 나날:        sm05->sm11->sm18,    41 dlgs, BGM 400201->400205->400206->400317, family life + starry confession + Kihana jealousy)
   4. 398170602.cpk (St6 의심:               sm12,                12 dlgs, BGM 400317, 7-villager encirclement + Folka departure)
   5. 398170701.cpk (St7 저마다의 마음:      sm05,                14 dlgs, BGM 400304->400310, Ichor dash + Kihana tearful confession)
   6. 398170702.cpk (St7 차가운 거절:        sm13,                10 dlgs, BGM 400316->400106, Folka water staff + water pillar VFX)
   7. 398170703.cpk (St7 정해진 이별:        sm13,                30 dlgs, BGM 400307->400323->400305, Water God amulet + farewell + promise)
   8. 398170801.cpk (St8 시간은 흘러:        sm14,                 9 dlgs, BGM 400201, Luluna & Father plaza banter)
   9. 398170802.cpk (St8 수도를 지켜보는 자: sm15,                31 dlgs, BGM 400302->400106->400305, wide epilogue pan + Folka & Luluna meeting)

Total: 189/189 verbatim KO dialogue lines from:
  - translations/story-reconstruct/817_s5_s6_dialogues.json (95 lines)
  - translations/story-reconstruct/817_s7_s8_dialogues.json (94 lines)
Combined with Part 1 (163 lines) = 352/352 Area 817 lines.

Unique CCTextureCache-safe asset prefix: `c817p2_` (<= 15 chars, zero collisions,
zero 0-alpha used cells, never opaque alpha > 40 over actors).
All Leviathan & character pose sprites are extracted 100% deterministically from genuine JP CPKs
(`131010903.cpk`, `3219010701.cpk`, `3219010302.cpk`).

Usage:
  PYTHONIOENCODING=utf-8 python -I -X utf8 build/make_817_part2_cpks.py --no-device
"""
from __future__ import annotations

import argparse
import hashlib
import io
import json
import re
import sys
from pathlib import Path
from typing import Any

import numpy as np
from PIL import Image, ImageDraw, ImageFilter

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
import qa_story_gate1 as gate1  # noqa: E402
from export_missing_unit_motions import extract_cpk_files  # noqa: E402
from story_backgrounds.fields import field_817  # noqa: E402

DIALOGUES_DIR = ROOT / "translations" / "story-reconstruct"
OUT_817_DIR = ROOT / "build" / "out" / "story_reconstruct" / "817"
OUT_CPKS_DIR = OUT_817_DIR / "cpks"
MAP_298171_CPK = OUT_817_DIR / "29817100.cpk"
QA_REPORT_DIR = OUT_817_DIR / "qa_report"

# Clean CriWare templates (Sorted=1, CpkMode=2, Align=8)
TEMPLATE_3FILE = JP_PACK / "737060701.cpk"  # 0 PNG slots
TEMPLATE_4FILE = JP_PACK / "111010101.cpk"  # 1 PNG slot (>= 15 chars)

# Unique CCTextureCache-safe custom PNG filename (prefix c817p2_, 15 chars)
FN_POSE = "c817p2_pose.png"  # 1024x360 genuine JP CPK Leviathan + Folka/Kihana pose atlas

# Verified .acb BGM filenames in D:\Downloads\ffbejpdata\ffbejpdata
BGM_WRONGNESS = "la104_event_wrongness.acb"            # 400104
BGM_BONDS = "la106_event_bonds.acb"                    # 400106
BGM_VILLAGE = "la201_town_village.acb"                 # 400201
BGM_PORTTOWN = "la203_town_porttown.acb"               # 400203
BGM_DESERT_METRO = "la205_town_desertedmetropolis1.acb"  # 400205
BGM_BORD1 = "la206_town_bord1.acb"                     # 400206
BGM_TEMPLE1 = "la301_dungeon_temple1.acb"              # 400301
BGM_FOREST1 = "la302_dungeon_forest1.acb"              # 400302
BGM_CAVE1 = "la303_dungeon_cave1.acb"                  # 400303
BGM_TOWER1 = "la304_dungeon_tower1.acb"                # 400304
BGM_GRASS1 = "la305_dungeon_grass1.acb"                # 400305
BGM_CASTLE1 = "la307_dungeon_castle1.acb"              # 400307
BGM_BOG1 = "la310_dungeon_bog1.acb"                    # 400310
BGM_SNOWFIELD1 = "la316_dungeon_snowfield1.acb"        # 400316
BGM_RUINS1 = "la317_dungeon_ruins1.acb"                # 400317
BGM_DESERT_CASTLE = "la323_dungeon_desertedcastle1.acb"  # 400323

# Verified native NPC IDs (100% matched against npc1.cpk & F_NPC_MST.ndjson)
NPC_FOLKA = 100009900         # 58x58 (232x232) Folka
NPC_ICHOR = 100016600         # 58x58 (232x232) Ichor
NPC_YUBEL = 100016700         # 58x58 (232x232) Yubel (on foot)
NPC_YUBEL_MOUNT = 100016710   # 80x80 (400x320) Yubel riding Black Chocobo
NPC_KIHANA = 100016800        # 58x58 (232x232) Kihana
NPC_LULUNA_FATHER = 100016900 # 58x58 (232x232) Luluna's Father (Olderion)
NPC_LULUNA = 100017000        # 58x58 (232x232) Luluna

# Verified Orde villager NPC IDs (matched 1:1 against 720p video frames & npc1.cpk)
NPC_V_MAN_WHITE = 200101000   # White-shirt brown-pants man (502_p1, 602)
NPC_V_MAN_BLUE = 200101030    # Dark-blue-hair blue-overalls man (502_p1)
NPC_V_WOM_GREEN = 200101100   # Blonde green-skirt woman (502_p1)
NPC_V_WOM_BLUE = 200101110    # Brown-hair blue-dress woman (602)
NPC_V_GIRL_BLONDE = 200101130 # Blonde pink-top brown-skirt girl (602)
NPC_V_MAN_RED = 200101200     # Dark-hair red-vest blue-pants bearded man (502_p1, 601_p0, 602, 701)
NPC_V_WOM_PINK = 200101300    # Dark-hair dark-top pink-skirt woman (502_p1, 602)
NPC_V_OLD_GREEN = 200101600   # Bald green-robe old man with cane (602)
NPC_V_GRANNY_PINK = 200101700 # Grey-hair pink-dress old woman with cane (602)

# Pose & Leviathan atlas coordinates in c817p2_pose.png (1024x360)
# Row 0 (y=0..116, four 116x116 genuine JP CPK cells)
POSE_FLK_STAFF_UP = (0, 0)     # 116x116 Folka facing up holding water staff (npc100009901.png (0,0))
POSE_FLK_STAFF_DN = (116, 0)   # 116x116 Folka facing down holding water staff (npc100009901.png (116,0))
POSE_LEV_HEAD = (232, 0)       # 116x116 Official overworld Leviathan frame 0 (131010903.cpk/npc900101700.png)
POSE_SPHERE = (0, 232)         # 8 x 128x128 after the shrine water column
# Row 1 (y=116..174, eight 58x58 genuine JP CPK cells)
POSE_FLK_AMULET = (0, 116)     # 58x58 Folka holding blue Water God amulet (npc100009901.png (174,116))
POSE_FLK_CLASP = (58, 116)     # 58x58 Folka clasping hands eyes closed (npc100009901.png (116,116))
POSE_FLK_BOW = (116, 116)      # 58x58 Folka bowing politely (npc100009901.png (0,232))
POSE_FLK_LEFT_SHUT = (174, 116)# 58x58 Folka facing left eyes closed (npc100009901.png (0,116))
POSE_KIH_STAFF_OPEN = (232, 116)# 58x58 Kihana holding shaman staff eyes open (npc100016801.png (58,0))
POSE_KIH_KNEEL = (290, 116)    # 58x58 Kihana flopped/kneeling (npc100016801.png (58,58))
POSE_KIH_PANIC = (348, 116)    # 58x58 Kihana covering face crying/panicking (npc100016801.png (116,58))
POSE_FLK_HAND_R = (406, 116)   # 58x58 Folka reaching hand right (npc100009901.png (58,174))
# Row 2 (y=174..232)
POSE_LEV_SHADOW = (0, 174)     # 232x58 Giant translucent dark underwater Leviathan shadow (water-zone only)
POSE_KIH_STAFF_SHUT = (232, 174)# 58x58 Kihana holding shaman staff eyes closed (npc100016801.png (116,0))
POSE_FLK_SHY_L = (290, 174)    # 58x58 Folka facing left shyly (npc100009901.png (174,174))

_JP_CHAR_RE = re.compile(r"[\u3040-\u309f\u30a0-\u30ff\u4e00-\u9fff]")
_NAME_TAG_RE = re.compile(r"<name=(\d+)>", re.IGNORECASE)


# ---------------------------------------------------------------------------
# Coordinate, actor & command helpers
# ---------------------------------------------------------------------------

def _p58(cx: float, cy: float) -> tuple[int, int]:
    """World visual center (wx, wy) -> top-left pos for a 58x58 scale=186 actor."""
    return (int(round(cx - 54.0)), int(round(cy - 58.0)))


def _p80(cx: float, cy: float) -> tuple[int, int]:
    """World visual center (wx, wy) -> top-left pos for an 80x80 scale=186 actor (Yubel mounted)."""
    return (int(round(cx - 74.0)), int(round(cy - 78.0)))


def _p_flk_staff_up(cx: float, cy: float) -> tuple[int, int]:
    """Foot- and center-aligned top-left pos for 116x116 POSE_FLK_STAFF_UP matching _p58(cx, cy)."""
    return (int(round(cx - 120.0)), int(round(cy - 166.0)))


def _p_flk_staff_dn(cx: float, cy: float) -> tuple[int, int]:
    """Foot- and center-aligned top-left pos for 116x116 POSE_FLK_STAFF_DN matching _p58(cx, cy)."""
    return (int(round(cx - 106.0)), int(round(cy - 166.0)))


def _p116_lev(cx: float, cy: float) -> tuple[int, int]:
    """World visual center (wx, wy) -> top-left pos for 116x116 scale=186 Leviathan head."""
    return (int(round(cx - 108.0)), int(round(cy - 117.0)))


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
) -> dict[str, Any]:
    return {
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


def _obj(
    name: str,
    eid: int,
    image_id: int,
    pos: tuple[int, int],
    size: tuple[int, int] = (58, 58),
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


def _move_map_cmd(map_id: int, tx: int, ty: int, facing: int = ebc.DIR_DOWN) -> dict[str, Any]:
    return {"raw_cmd": {"op": "move_map", "map_id": int(map_id), "x": int(tx), "y": int(ty), "dir": int(facing)}}


def _bmb(group: str, effect_id: int, name: str, x: int, y: int, scale: int = 100, layer: int = 7) -> dict[str, Any]:
    return {
        "raw_cmd": {
            "op": "play_bishamon",
            "group": group,
            "effect_id": effect_id,
            "name": name,
            "x": x,
            "y": y,
            "layer": layer,
            "loop": 0,
            "scale": scale,
            "flag": 0,
        }
    }


def load_part2_dialogues() -> dict[str, dict[str, Any]]:
    out: dict[str, dict[str, Any]] = {}
    for fn in ("817_s5_s6_dialogues.json", "817_s7_s8_dialogues.json"):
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
        if _JP_CHAR_RE.search(lbl) or "," in lbl:
            raise ValueError(f"Unsafe teller {k}: {lbl!r}")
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
        raise ValueError(f"Unsafe ASCII comma found in {row_id}: {txt!r}")
    return {"say": txt, "text_id": int(row_id)}


# ---------------------------------------------------------------------------
# Deterministic Custom Asset Builder (100% genuine JP CPK art)
# ---------------------------------------------------------------------------

def _png_bytes(rgba: np.ndarray) -> bytes:
    buf = io.BytesIO()
    Image.fromarray(rgba, mode="RGBA").save(buf, format="PNG")
    return buf.getvalue()


def _extract_png_from_cpk(cpk_path: Path, filename: str) -> Image.Image:
    cf = gate1.CpkFile(cpk_path)
    for e in cf.entries:
        if e.filename.lower() == filename.lower():
            raw = cf.read_entry(e)
            try:
                return Image.open(io.BytesIO(raw)).convert("RGBA")
            except Exception:
                dec = extract_cpk_files(cpk_path, {e.filename})[e.filename]
                return Image.open(io.BytesIO(dec)).convert("RGBA")
    raise FileNotFoundError(f"{filename} not found in {cpk_path}")


def _build_leviathan_arc_shadow() -> Image.Image:
    """Build 232x58 curved dark underwater Leviathan shadow matching 398170501 intro sweep (water-zone only)."""
    w, h = 232, 58
    mask = Image.new("L", (w, h), 0)
    dr = ImageDraw.Draw(mask)
    pts = [
        (6, 52), (32, 30), (68, 15), (116, 10), (164, 15), (200, 30), (226, 52),
        (210, 54), (186, 36), (154, 24), (116, 20), (78, 24), (46, 36), (22, 54),
    ]
    dr.polygon(pts, fill=215)
    soft = mask.filter(ImageFilter.GaussianBlur(5.0))
    a = np.array(soft, dtype=np.float32) / 255.0
    rgba = np.zeros((h, w, 4), dtype=np.uint8)
    rgba[:, :, 0] = 18
    rgba[:, :, 1] = 28
    rgba[:, :, 2] = 44
    # Water-zone only (never overlaps actors), natural dark underwater shadow
    rgba[:, :, 3] = np.clip(a * 155.0, 0, 155).astype(np.uint8)
    return Image.fromarray(rgba, mode="RGBA")


def build_pose_atlas_bytes() -> bytes:
    """Build 1024x360 genuine JP CPK Leviathan + Folka/Kihana pose atlas (zero 0-alpha used cells)."""
    flk_sp = _extract_png_from_cpk(JP_PACK / "3219010701.cpk", "npc100009901.png")
    kih_sp = _extract_png_from_cpk(JP_PACK / "3219010302.cpk", "npc100016801.png")
    lev_sp = _extract_png_from_cpk(JP_PACK / "131010903.cpk", "npc900101700.png")

    atlas = Image.new("RGBA", (1024, 360), (0, 0, 0, 0))
    # Row 0 (116x116): Folka staff up/down + Official Leviathan frames
    atlas.paste(flk_sp.crop((0, 0, 116, 116)), POSE_FLK_STAFF_UP)
    atlas.paste(flk_sp.crop((116, 0, 232, 116)), POSE_FLK_STAFF_DN)
    atlas.paste(lev_sp.crop((0, 0, 464, 116)), POSE_LEV_HEAD)
    atlas.paste(Image.fromarray(field_817.lake_sphere()), POSE_SPHERE)

    # Row 1 (58x58): Folka amulet/clasp/bow/left-shut/hand-right + Kihana staff/kneel/panic
    atlas.paste(flk_sp.crop((174, 116, 232, 174)), POSE_FLK_AMULET)
    atlas.paste(flk_sp.crop((116, 116, 174, 174)), POSE_FLK_CLASP)
    atlas.paste(flk_sp.crop((0, 232, 58, 290)), POSE_FLK_BOW)
    atlas.paste(flk_sp.crop((0, 116, 58, 174)), POSE_FLK_LEFT_SHUT)
    atlas.paste(kih_sp.crop((58, 0, 116, 58)), POSE_KIH_STAFF_OPEN)
    atlas.paste(kih_sp.crop((58, 58, 116, 116)), POSE_KIH_KNEEL)
    atlas.paste(kih_sp.crop((116, 58, 174, 116)), POSE_KIH_PANIC)
    atlas.paste(flk_sp.crop((58, 174, 116, 232)), POSE_FLK_HAND_R)

    # Row 2: Leviathan curved underwater shadow + Kihana staff-shut + Folka shy-left
    atlas.paste(_build_leviathan_arc_shadow(), POSE_LEV_SHADOW)
    atlas.paste(kih_sp.crop((116, 0, 174, 58)), POSE_KIH_STAFF_SHUT)
    atlas.paste(flk_sp.crop((174, 174, 232, 232)), POSE_FLK_SHY_L)
    return _png_bytes(np.array(atlas))


def build_custom_assets() -> dict[str, bytes]:
    return {FN_POSE: build_pose_atlas_bytes()}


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
            "height": field_817.event_height(mid, m["height"]),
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
# 1. Scene 398170501 — 용과의 대화 (sm10, 19 dlgs, BGM 400104->400301->400304)
# ---------------------------------------------------------------------------

def build_398170501(scene_json: dict[str, Any], assets: dict[str, bytes]) -> dict[str, Any]:
    dm = _dmap(scene_json)
    tellers = _tellers(scene_json)
    extra_res = [{"id": 1, "name": FN_POSE}]

    # sm10 nonblack: x=[232..887], y=[232..1389] -> safe cam_x=552, cam_y=[800..940]
    actors = [
        _obj("lev_shadow", 200001, 1, (880, 380), (232, 58), POSE_LEV_SHADOW, visible=True, layer=1, scale=220),
        dict(_obj("leviathan", 200002, 1, _p116_lev(544, 588), (116, 116), POSE_LEV_HEAD, visible=False),
             anime_setting=1, anime_pattern=4, anime_frame=10),
        _npc("folka", 200003, NPC_FOLKA, _p58(544, 960), "up", visible=True),
        _obj("flk_staff_up", 200004, 1, _p_flk_staff_up(544, 848), (116, 116), POSE_FLK_STAFF_UP, visible=False),
        _npc("ichor", 200005, NPC_ICHOR, _p58(602, 990), "up", visible=True),
        _npc("yubel", 200006, NPC_YUBEL_MOUNT, _p80(484, 1540), "up", size=(80, 80), visible=False),
        _npc("kihana", 200007, NPC_KIHANA, _p58(596, 1520), "up", visible=False),
    ]

    spec = {
        "version": ebc.DEFAULT_VERSION,
        "map_id": 10,
        "base_map_cpk": MAP_298171_CPK,
        "start_tile": (9, 16),
        "start_dir": "up",
        "camera": {"pos": (552, 800)},
        "bgm": BGM_WRONGNESS,
        "bgm_fade": 20,
        "fade_in": {"rgb": (0, 0, 0), "speed": 2, "layer": 3, "hold": 10},
        "fade_out": {"rgb": (0, 0, 0), "speed": 2, "layer": 3, "hold": 24},
        "letterbox": False,
        "actors": actors,
        "steps": [
            # JP s5 606.6..607.8. Keep the single shadow cell during the sweep.
            # NPC turning/walk frames select transparent neighbours in the atlas.
            {"move": "lev_shadow", "to_pos": (0, 80), "axis_order": 1, "speed": 80,
             "animate": False, "face_dir": False},
            {"hide": "lev_shadow", "sync": True},
            {"camera": {"to_pos": (552, 940), "speed": 14}},
            {"emote": "ichor", "kind": "exclamation", "frames": 36, "offset_x": 0, "offset_y": -10},
            {"letterbox": True},
            _say(dm, "210001"),
            {"parallel": [
                {"dir": "folka", "facing": "right"},
                {"dir": "ichor", "facing": "left"},
            ]},
            {"wait": 8},
            _say(dm, "210002"),
            {"wait": 8},
            _say(dm, "210003"),
            {"wait": 8},
            _say(dm, "210004"),
            {"bgm_fadeout": 60},
            {"wait": 8},
            _say(dm, "210005"),
            # Folka walks up toward the shoreline; BGM 400104 -> 400301
            {"bgm": BGM_TEMPLE1, "fade": 20},
            {"dir": "ichor", "facing": "up", "sync": True},
            {"move": "folka", "to_pos": _p58(544, 848), "speed": 14},
            {"dir": "folka", "facing": "up", "sync": True},
            _say(dm, "210006"),
            {"wait": 8},
            _say(dm, "210007"),
            {"wait": 8},
            _say(dm, "210008"),
            {"wait": 8},
            _say(dm, "210009"),
            {"wait": 8},
            _say(dm, "210010"),
            # Huge water burst + white flash (events_30fps 684.57s) -> Leviathan surfaces!
            {"bgm_fadeout": 60},
            # The flood overlay arrived after the reveal. Use a local plume
            # that rises from the lake before the whiteout (JP s5 683.8..685.3).
            {"se": 43},  # S5 684.059, the same plume as S7 483.667.
            _bmb("2800", 2800, "atk_water3_light_blue.bmb", 544, 588, scale=76),
            {"wait": 54},
            {"fade": "out", "rgb": (255, 255, 255), "speed": 16, "layer": 3, "hold": 2},
            {"show": "leviathan", "sync": True},
            {"fade": "in", "rgb": (255, 255, 255), "speed": 10, "layer": 3, "hold": 0},
            {"wait": 16},
            # The charge starts on Kihana's signal, not on the white flash (JP 692.48).
            {"dir": "folka", "facing": "down", "sync": True},
            _say(dm, "210011"),
            {"bgm": BGM_TOWER1, "fade": 18},
            {"show": "yubel", "sync": True},
            {"move": "yubel", "to_pos": _p80(484, 962), "speed": 32},
            {"dir": "yubel", "facing": "up", "sync": True},
            # JP 693.19..694.34: Yubel throws the blade and catches it during
            # his shout. Keep the return and sheathing sounds inside line 12.
            {"system_se": 4},
            _bmb("2800", 2800, "map_story_19_yubel_blade_01.bmb", 484, 930, scale=84),
            dict(_say(dm, "210012"), sync=False),
            {"wait": 48},
            {"se": 1},
            {"wait": 21},
            {"se": 181},
            {"sync": True},
            # Kihana runs in while Ichor steps aside to the right looking left at Kihana
            {"show": "kihana", "sync": True},
            {"parallel": [
                {"move": "kihana", "to_pos": _p58(596, 986), "speed": 26},
                {"move": "ichor", "to_pos": _p58(656, 988), "speed": 20},
            ]},
            {"dir": "kihana", "facing": "up", "sync": True},
            {"dir": "ichor", "facing": "left", "sync": True},
            _say(dm, "210013"),
            # Kihana emote (events_30fps 704.27s, 38f)
            {"emote": "kihana", "kind": "note", "frames": 38, "offset_x": 0, "offset_y": -10},
            _say(dm, "210014"),
            # Leviathan roars with water shockwave; Folka turns up in alarm, Kihana screams & flees south!
            {"dir": "folka", "facing": "up", "sync": True},
            {"dir": "ichor", "facing": "up", "sync": True},
            {"se": 470},  # JP 711.191, se_ev_lastboss_roar over the expanding wave.
            _bmb("2800", 2800, "atk_water2_light_blue.bmb", 544, 600, scale=110),
            # JP 711.9..714.8. Kihana runs first and Yubel follows during
            # her scream. Both have left by Folka's next line.
            {"wait": 56},
            {"dir": "kihana", "facing": "down", "sync": True},
            {"move": "kihana", "to_pos": _p58(596, 1520), "speed": 42, "sync": False},
            {"wait": 18},
            {"dir": "yubel", "facing": "down", "sync": False},
            {"move": "yubel", "to_pos": _p80(484, 1540), "speed": 44, "sync": False},
            _say(dm, "210015"),
            {"hide": "kihana", "sync": True},
            {"hide": "yubel", "sync": True},
            _say(dm, "210016"),
            {"move": "ichor", "to_pos": _p58(602, 990), "speed": 20},
            {"dir": "ichor", "facing": "up", "sync": True},
            _say(dm, "210017"),
            # Folka raises her curved water staff facing Leviathan
            {"system_se": 4},
            {"swap_pose": ("folka", "flk_staff_up")},
            {"wait": 10},
            _say(dm, "210018"),
            {"wait": 8},
            _say(dm, "210019"),
            {"wait": 18},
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
# 2. Scene 398170502 — 진정된 물의 신 (sm10 -> sm17, 23 dlgs, BGM quiet->400303->400203)
# ---------------------------------------------------------------------------

def build_398170502(scene_json: dict[str, Any], assets: dict[str, bytes]) -> dict[str, Any]:
    dm = _dmap(scene_json)
    tellers = _tellers(scene_json)
    extra_res = [{"id": 1, "name": FN_POSE}]

    # Chunk 0: sm10 (Leviathan island, d01..d18)
    actors_0 = [
        dict(_obj("leviathan", 200001, 1, _p116_lev(544, 588), (116, 116), POSE_LEV_HEAD),
             anime_setting=1, anime_pattern=4, anime_frame=10),
        dict(_obj("leviathan_calm", 200002, 1, _p116_lev(544, 588), (116, 116), POSE_LEV_HEAD, visible=False),
             anime_setting=1, anime_pattern=4, anime_frame=16),
        _obj("flk_staff_up", 200003, 1, _p_flk_staff_up(544, 848), (116, 116), POSE_FLK_STAFF_UP, visible=True),
        _npc("folka", 200004, NPC_FOLKA, _p58(544, 848), "up", visible=False),
        _npc("ichor", 200005, NPC_ICHOR, _p58(602, 956), "up", visible=True),
        _npc("yubel", 200006, NPC_YUBEL_MOUNT, _p80(484, 1120), "up", size=(80, 80), visible=True),
        _npc("kihana", 200007, NPC_KIHANA, _p58(596, 1140), "up", visible=True),
    ]
    spec_0 = {
        "version": ebc.DEFAULT_VERSION,
        "map_id": 10,
        "base_map_cpk": MAP_298171_CPK,
        "start_tile": (9, 16),
        "start_dir": "up",
        "camera": {"pos": (552, 940)},
        "bgm": None,
        "fade_in": False,
        "fade_out": False,
        "letterbox": False,
        "actors": actors_0,
        "steps": [
            # The port theme belongs to the village after line 18. Clear field music here.
            {"bgm_fadeout": 60},
            {"fade": "in", "rgb": (0, 0, 0), "speed": 2, "layer": 3, "hold": 14},
            {"letterbox": True},
            {"wait": 14},
            # Folka lowers the staff with a metallic click (JP 850.70).
            {"se": 181},
            {"swap_pose": ("flk_staff_up", "folka")},
            {"parallel": [
                {"move": "yubel", "to_pos": _p80(484, 962), "speed": 18},
                {"move": "kihana", "to_pos": _p58(596, 1020), "speed": 18},
            ]},
            _say(dm, "210001"),
            {"wait": 8},
            _say(dm, "210002"),
            {"swap_pose": ("leviathan", "leviathan_calm")},
            {"wait": 8},
            _say(dm, "210003"),
            # The cave theme enters after Leviathan's first answer (JP 864.40).
            {"bgm": BGM_CAVE1, "fade": 20},
            {"emote": "kihana", "kind": "exclamation", "frames": 30, "offset_x": 0, "offset_y": -10},
            _say(dm, "210004"),
            {"wait": 8},
            _say(dm, "210005"),
            {"wait": 8},
            _say(dm, "210006"),
            {"wait": 8},
            _say(dm, "210007"),
            {"wait": 8},
            _say(dm, "210008"),
            {"wait": 8},
            _say(dm, "210009"),
            {"wait": 8},
            _say(dm, "210010"),
            {"wait": 8},
            _say(dm, "210011"),
            {"wait": 8},
            _say(dm, "210012"),
            # Folka exclamation emote (events_30fps 935.6s, 36f)
            {"emote": "folka", "kind": "exclamation", "frames": 36, "offset_x": 0, "offset_y": -10},
            _say(dm, "210013"),
            {"wait": 8},
            _say(dm, "210014"),
            {"wait": 8},
            _say(dm, "210015"),
            # Ichor steps up slightly to plead with Folka; Folka turns toward him
            {"move": "ichor", "to_pos": _p58(596, 916), "speed": 14},
            {"dir": "ichor", "facing": "up", "sync": True},
            _say(dm, "210016"),
            {"dir": "folka", "facing": "down", "sync": True},
            {"wait": 8},
            _say(dm, "210017"),
            {"wait": 8},
            _say(dm, "210018"),
            # Fade to black -> Orde Village drained west cottages (sm17)
            {"letterbox": False},
            {"parallel": [
                {"bgm_fadeout": 60},
                {"fade": "out", "rgb": (0, 0, 0), "speed": 2, "layer": 3, "hold": 18},
            ]},
            _move_map_cmd(17, 10, 14, ebc.DIR_DOWN),
        ],
    }

    # Chunk 1: sm17 (orde_west_cottages, d19..d23)
    # sm17 nonblack: x=[232..922], y=[232..1115] -> safe cam_x=[552..602], cam_y=[800..980]
    actors_1 = [
        _npc("folka", 200010, NPC_FOLKA, _p58(598, 846), "down", visible=True),
        _npc("ichor", 200011, NPC_ICHOR, _p58(656, 906), "up", visible=True),
        _npc("kihana", 200012, NPC_KIHANA, _p58(540, 938), "right", visible=True),
        _npc("yubel", 200013, NPC_YUBEL_MOUNT, _p80(598, 1006), "up", size=(80, 80), visible=True),
        _npc("v_white", 200014, NPC_V_MAN_WHITE, _p58(486, 788), "down", visible=True),
        _npc("v_blue", 200015, NPC_V_MAN_BLUE, _p58(570, 668), "up", visible=True),
        _npc("v_red", 200016, NPC_V_MAN_RED, _p58(654, 444), "up", visible=True),
        _npc("v_pink", 200017, NPC_V_WOM_PINK, _p58(766, 498), "up", visible=True),
        _npc("v_green", 200018, NPC_V_WOM_GREEN, _p58(826, 668), "up", visible=True),
    ]
    spec_1 = {
        "version": ebc.DEFAULT_VERSION,
        "map_id": 17,
        "base_map_cpk": MAP_298171_CPK,
        "start_tile": (10, 14),
        "start_dir": "down",
        "camera": {"pos": (602, 916)},
        "bgm": BGM_PORTTOWN,
        "bgm_fade": 20,
        "fade_in": {"rgb": (0, 0, 0), "speed": 2, "layer": 3, "hold": 16},
        "fade_out": {"rgb": (0, 0, 0), "speed": 2, "layer": 3, "hold": 24},
        "letterbox": True,
        "actors": actors_1,
        "steps": [
            # JP 979.17–980.17: reveal the party first, then pan up to the residents.
            # The roof moves down 51 px in the 280 px reference view (two map tiles).
            {"wait": 12},
            {"camera": {"to_pos": (602, 800), "speed": 20}},
            {"wait": 10},
            _say(dm, "210019"),
            {"dir": "v_pink", "facing": "left", "sync": True},
            {"wait": 8},
            _say(dm, "210020"),
            # Camera pans down while villagers gather around Folka to celebrate!
            {"parallel": [
                {"camera": {"to_pos": (602, 980), "speed": 24}},
                {"move": "v_white", "to_pos": _p58(514, 816), "speed": 20},
                {"move": "v_blue", "to_pos": _p58(570, 780), "speed": 20},
                {"move": "v_red", "to_pos": _p58(628, 750), "speed": 28},
                {"move": "v_pink", "to_pos": _p58(716, 780), "speed": 28},
                {"move": "v_green", "to_pos": _p58(746, 842), "speed": 24},
            ]},
            {"parallel": [
                {"dir": "v_white", "facing": "right"},
                {"dir": "v_blue", "facing": "down"},
                {"dir": "v_red", "facing": "down"},
                {"dir": "v_pink", "facing": "down"},
                {"dir": "v_green", "facing": "down"},
                {"dir": "folka", "facing": "down"},
            ]},
            # Villagers jump cheering right at d21 ("물의 무녀님 만세!")
            {"parallel": [
                {"move": "v_pink", "to_pos": _p58(716, 742), "speed": 28},
                {"move": "v_green", "to_pos": _p58(746, 800), "speed": 28},
            ]},
            {"parallel": [
                {"move": "v_pink", "to_pos": _p58(716, 780), "speed": 28},
                {"move": "v_green", "to_pos": _p58(746, 842), "speed": 28},
            ]},
            _say(dm, "210021"),
            # Villagers cheer hopping twice; Folka glances right smiling
            {"dir": "folka", "facing": "right", "sync": True},
            {"parallel": [
                {"move": "v_blue", "to_pos": _p58(570, 764), "speed": 26},
                {"move": "v_red", "to_pos": _p58(628, 734), "speed": 26},
                {"move": "v_pink", "to_pos": _p58(716, 764), "speed": 26},
                {"move": "v_green", "to_pos": _p58(746, 826), "speed": 26},
            ]},
            {"parallel": [
                {"move": "v_blue", "to_pos": _p58(570, 780), "speed": 26},
                {"move": "v_red", "to_pos": _p58(628, 750), "speed": 26},
                {"move": "v_pink", "to_pos": _p58(716, 780), "speed": 26},
                {"move": "v_green", "to_pos": _p58(746, 842), "speed": 26},
            ]},
            _say(dm, "210022"),
            # Camera pans left focusing on sulking Kihana; Folka turns left
            {"dir": "folka", "facing": "left", "sync": True},
            {"camera": {"to_pos": (552, 980), "speed": 20}},
            {"dir": "kihana", "facing": "up", "sync": True},
            {"move": "kihana", "to_pos": _p58(540, 924), "speed": 26},
            {"move": "kihana", "to_pos": _p58(540, 938), "speed": 26},
            _say(dm, "210023"),
            {"wait": 18},
            {"bgm_fadeout": 60},
        ],
    }

    return merge_chunk_specs(
        [
            {"spec": spec_0, "director_eid": 200000, "strip_end_scene": True},
            {"spec": spec_1, "director_eid": 200000, "strip_end_scene": False},
        ],
        extra_res,
        {FN_POSE: assets[FN_POSE]},
        tellers,
    )


# ---------------------------------------------------------------------------
# 3. Scene 398170601 — 평온한 나날 (sm05 -> sm11 -> sm18, 41 dlgs)
# ---------------------------------------------------------------------------

def build_398170601(scene_json: dict[str, Any], assets: dict[str, bytes]) -> dict[str, Any]:
    dm = _dmap(scene_json)
    tellers = _tellers(scene_json)
    extra_res = [{"id": 1, "name": FN_POSE}]

    # Chunk 0: sm05 (orde_village_square, d01..d10, BGM 400201)
    # sm05 nonblack: x=[232..1212], y=[232..1580] -> safe cam_x=[552..892], cam_y=1048
    actors_0 = [
        _npc("folka", 200001, NPC_FOLKA, _p58(666, 730), "down", visible=True),
        _npc("ichor", 200002, NPC_ICHOR, _p58(912, 956), "left", visible=True),
        _npc("v_red", 200003, NPC_V_MAN_RED, _p58(976, 1600), "up", visible=False),
    ]
    spec_0 = {
        "version": ebc.DEFAULT_VERSION,
        "map_id": 5,
        "base_map_cpk": MAP_298171_CPK,
        "start_tile": (15, 16),
        "start_dir": "left",
        "camera": {"pos": (838, 1048)},
        "bgm": BGM_VILLAGE,
        "bgm_fade": 20,
        "fade_in": {"rgb": (0, 0, 0), "speed": 2, "layer": 3, "hold": 16},
        "fade_out": False,
        "letterbox": False,
        "actors": actors_0,
        "steps": [
            # Folka walks out of the house doorway down-right to Ichor
            {"move": "folka", "to_pos": _p58(666, 956), "speed": 18},
            {"move": "folka", "to_pos": _p58(776, 956), "speed": 18},
            {"dir": "folka", "facing": "right", "sync": True},
            {"letterbox": True},
            _say(dm, "210001"),
            {"wait": 8},
            _say(dm, "210002"),
            # Folka departs south-left for her Water Priestess duties
            {"dir": "folka", "facing": "down", "sync": True},
            {"move": "folka", "to_pos": _p58(710, 1600), "speed": 22},
            {"hide": "folka", "sync": True},
            {"dir": "ichor", "facing": "down", "sync": True},
            {"wait": 10},
            # Camera pans right while Orde neighbor walks up to chat with Ichor
            {"show": "v_red", "sync": True},
            {"parallel": [
                {"camera": {"to_pos": (892, 1048), "speed": 24}},
                {"move": "v_red", "to_pos": _p58(976, 1012), "speed": 24},
            ]},
            {"dir": "v_red", "facing": "left", "sync": True},
            {"dir": "ichor", "facing": "down", "sync": True},
            _say(dm, "210003"),
            {"dir": "ichor", "facing": "right", "sync": True},
            {"wait": 8},
            _say(dm, "210004"),
            {"dir": "v_red", "facing": "down", "sync": True},
            {"wait": 8},
            _say(dm, "210005"),
            # Ichor '...' emote (events_30fps 101.37s, 46f)
            {"emote": "ichor", "kind": "silence", "frames": 46, "offset_x": 0, "offset_y": -10},
            {"dir": "ichor", "facing": "down", "sync": True},
            _say(dm, "210006"),
            {"dir": "v_red", "facing": "left", "sync": True},
            {"wait": 8},
            _say(dm, "210007"),
            {"wait": 8},
            _say(dm, "210008"),
            {"wait": 8},
            _say(dm, "210009"),
            {"dir": "ichor", "facing": "right", "sync": True},
            {"wait": 8},
            _say(dm, "210010"),
            {"letterbox": False},
            {"parallel": [
                {"bgm_fadeout": 60},
                {"fade": "out", "rgb": (0, 0, 0), "speed": 2, "layer": 3, "hold": 18},
            ]},
            _move_map_cmd(11, 9, 12, ebc.DIR_UP),
        ],
    }

    # Chunk 1: sm11 (dusk_village_outskirts, d11..d22, BGM 400205)
    # sm11 nonblack: x=[232..864], y=[232..1326] -> safe cam=(552, 800)
    actors_1 = [
        _npc("folka", 200010, NPC_FOLKA, _p58(602, 700), "down", visible=True),
        _obj("flk_shut_l", 200011, 1, _p58(602, 700), (58, 58), POSE_FLK_LEFT_SHUT, visible=False),
        _npc("ichor", 200012, NPC_ICHOR, _p58(486, 360), "down", visible=True),
    ]
    spec_1 = {
        "version": ebc.DEFAULT_VERSION,
        "map_id": 11,
        "base_map_cpk": MAP_298171_CPK,
        "start_tile": (9, 12),
        "start_dir": "down",
        "camera": {"pos": (552, 800)},
        "bgm": BGM_DESERT_METRO,
        "bgm_fade": 20,
        "fade_in": {"rgb": (0, 0, 0), "speed": 2, "layer": 3, "hold": 14},
        "fade_out": False,
        "letterbox": False,
        "actors": actors_1,
        "steps": [
            # Ichor walks down from top path to stand beside Folka
            {"move": "ichor", "to_pos": _p58(486, 672), "speed": 26},
            {"parallel": [
                {"dir": "ichor", "facing": "right"},
                {"dir": "folka", "facing": "left"},
            ]},
            {"letterbox": True},
            _say(dm, "210011"),
            {"dir": "folka", "facing": "down", "sync": True},
            {"wait": 8},
            _say(dm, "210012"),
            {"parallel": [
                {"dir": "ichor", "facing": "down"},
                {"dir": "folka", "facing": "down"},
            ]},
            {"wait": 8},
            _say(dm, "210013"),
            {"wait": 8},
            _say(dm, "210014"),
            # Quiet shared '...' emotes under the night sky (EN 1814.7s)
            {"parallel": [
                {"emote": "ichor", "kind": "silence", "frames": 40, "offset_x": 0, "offset_y": -10},
                {"emote": "folka", "kind": "silence", "frames": 40, "offset_x": 0, "offset_y": -10},
            ]},
            {"parallel": [
                {"dir": "folka", "facing": "left"},
                {"dir": "ichor", "facing": "right"},
            ]},
            _say(dm, "210015"),
            {"dir": "ichor", "facing": "right", "sync": True},
            {"wait": 8},
            _say(dm, "210016"),
            {"swap_pose": ("folka", "flk_shut_l")},
            {"wait": 8},
            _say(dm, "210017"),
            {"wait": 8},
            _say(dm, "210018"),
            {"wait": 8},
            _say(dm, "210019"),
            {"wait": 8},
            _say(dm, "210020"),
            {"swap_pose": ("flk_shut_l", "folka")},
            {"dir": "folka", "facing": "left", "sync": True},
            {"wait": 8},
            _say(dm, "210021"),
            {"wait": 8},
            _say(dm, "210022"),
            {"letterbox": False},
            {"parallel": [
                {"bgm_fadeout": 60},
                {"fade": "out", "rgb": (0, 0, 0), "speed": 2, "layer": 3, "hold": 18},
            ]},
            _move_map_cmd(18, 9, 12, ebc.DIR_DOWN),
        ],
    }

    # Chunk 2: sm18 (orde_canal_deck_cloud, d23..d41, BGM 400206 -> 400317)
    # sm18 nonblack: x=[232..864], y=[232..1046] -> safe cam=(552, 800) -> (552, 910)
    actors_2 = [
        _npc("kihana", 200020, NPC_KIHANA, _p58(544, 672), "down", visible=True),
        _obj("kih_kneel", 200021, 1, _p58(544, 685), (58, 58), POSE_KIH_KNEEL, visible=False),
        _obj("kih_staff", 200022, 1, _p58(544, 685), (58, 58), POSE_KIH_STAFF_OPEN, visible=False),
        _obj("kih_panic", 200023, 1, _p58(544, 704), (58, 58), POSE_KIH_PANIC, visible=False),
        _npc("yubel", 200024, NPC_YUBEL, _p58(540, 1490), "up", visible=False),
    ]
    spec_2 = {
        "version": ebc.DEFAULT_VERSION,
        "map_id": 18,
        "base_map_cpk": MAP_298171_CPK,
        "start_tile": (9, 12),
        "start_dir": "down",
        "camera": {"pos": (552, 800)},
        "bgm": BGM_BORD1,
        "bgm_fade": 20,
        "fade_in": {"rgb": (0, 0, 0), "speed": 2, "layer": 3, "hold": 14},
        "fade_out": {"rgb": (0, 0, 0), "speed": 2, "layer": 3, "hold": 24},
        "letterbox": True,
        "actors": actors_2,
        "steps": [
            {"wait": 12},
            _say(dm, "210023"),
            # Kihana paces restlessly across the wooden deck
            {"move": "kihana", "to_pos": _p58(480, 672), "speed": 18},
            {"move": "kihana", "to_pos": _p58(604, 672), "speed": 18},
            {"move": "kihana", "to_pos": _p58(544, 672), "speed": 18},
            {"dir": "kihana", "facing": "down", "sync": True},
            _say(dm, "210024"),
            {"wait": 8},
            _say(dm, "210025"),
            # Kihana is already down throughout d26 and gets up as Yubel arrives.
            {"swap_pose": ("kihana", "kih_kneel")},
            {"wait": 8},
            _say(dm, "210026"),
            {"swap_pose": ("kih_kneel", "kih_staff")},
            # Camera pans DOWN to canal ladder as Yubel approaches on foot
            {"show": "yubel", "sync": True},
            {"parallel": [
                {"camera": {"to_pos": (552, 912), "speed": 24}},
                {"move": "yubel", "to_pos": _p58(540, 948), "speed": 24},
            ]},
            {"dir": "yubel", "facing": "up", "sync": True},
            _say(dm, "210027"),
            {"wait": 8},
            _say(dm, "210028"),
            {"wait": 8},
            _say(dm, "210029"),
            {"wait": 8},
            _say(dm, "210030"),
            {"wait": 8},
            _say(dm, "210031"),
            {"wait": 8},
            _say(dm, "210032"),
            {"wait": 8},
            _say(dm, "210033"),
            {"wait": 8},
            _say(dm, "210034"),
            {"wait": 8},
            _say(dm, "210035"),
            # Kihana sweat emote (events_30fps 314.5s, 35f) as Yubel takes her literally!
            {"emote": "kih_staff", "kind": "sweat", "frames": 35, "offset_x": 0, "offset_y": -10},
            _say(dm, "210036"),
            # Tense BGM shift 400206 -> 400317 (la317_dungeon_ruins1.acb)
            {"bgm_fadeout": 60},
            {"bgm": BGM_RUINS1, "fade": 18},
            _say(dm, "210037"),
            {"swap_pose": ("kih_staff", "kihana")},
            {"move": "kihana", "to_pos": _p58(544, 704), "speed": 16},
            {"dir": "kihana", "facing": "down", "sync": True},
            _say(dm, "210038"),
            {"wait": 8},
            _say(dm, "210039"),
            # Yubel turns & marches south offscreen to rally the villagers
            {"dir": "yubel", "facing": "down", "sync": True},
            {"move": "yubel", "to_pos": _p58(540, 1490), "speed": 28},
            {"hide": "yubel", "sync": True},
            _say(dm, "210040"),
            {"swap_pose": ("kihana", "kih_staff")},
            {"wait": 8},
            _say(dm, "210041"),
            {"wait": 18},
            {"bgm_fadeout": 60},
        ],
    }

    return merge_chunk_specs(
        [
            {"spec": spec_0, "director_eid": 200000, "strip_end_scene": True},
            {"spec": spec_1, "director_eid": 200000, "strip_end_scene": True},
            {"spec": spec_2, "director_eid": 200000, "strip_end_scene": False},
        ],
        extra_res,
        {FN_POSE: assets[FN_POSE]},
        tellers,
    )


# ---------------------------------------------------------------------------
# 4. Scene 398170602 — 의심 (sm12, 12 dlgs, BGM 400317)
# ---------------------------------------------------------------------------

def build_398170602(scene_json: dict[str, Any], assets: dict[str, bytes]) -> dict[str, Any]:
    dm = _dmap(scene_json)
    tellers = _tellers(scene_json)
    extra_res = [{"id": 1, "name": FN_POSE}]

    # sm12 nonblack: x=[232..864], y=[232..1326] -> safe cam=(552, 800)
    actors = [
        _npc("folka", 200001, NPC_FOLKA, _p58(544, 668), "up", visible=True),
        _obj("flk_shut_r", 200002, 1, _p58(544, 668), (58, 58), POSE_FLK_LEFT_SHUT, visible=False, revers=1),
        _npc("yubel", 200004, NPC_YUBEL, _p58(600, 760), "up", visible=True),
        # 7 exact Orde villagers encircling Folka (verified against 602_crowd.jpg & npc1.cpk)
        _npc("v_granny", 200010, NPC_V_GRANNY_PINK, _p58(424, 594), "down", visible=True),
        _npc("v_oldman", 200011, NPC_V_OLD_GREEN, _p58(482, 560), "down", visible=True),
        _npc("v_blonde", 200012, NPC_V_GIRL_BLONDE, _p58(570, 586), "down", visible=True),
        _npc("v_white", 200013, NPC_V_MAN_WHITE, _p58(658, 616), "left", visible=True),
        _npc("v_red", 200014, NPC_V_MAN_RED, _p58(686, 672), "left", visible=True),
        _npc("v_blue", 200015, NPC_V_WOM_BLUE, _p58(424, 704), "right", visible=True),
        _npc("v_pink", 200016, NPC_V_WOM_PINK, _p58(512, 790), "up", visible=True),
    ]

    spec = {
        "version": ebc.DEFAULT_VERSION,
        "map_id": 12,
        "base_map_cpk": MAP_298171_CPK,
        "start_tile": (9, 11),
        "start_dir": "down",
        "camera": {"pos": (552, 800)},
        "bgm": BGM_RUINS1,
        "bgm_fade": 20,
        "fade_in": {"rgb": (0, 0, 0), "speed": 2, "layer": 3, "hold": 16},
        "fade_out": {"rgb": (0, 0, 0), "speed": 2, "layer": 3, "hold": 24},
        "letterbox": True,
        "actors": actors,
        "steps": [
            {"wait": 14},
            _say(dm, "210001"),
            {"dir": "folka", "facing": "left", "sync": True},
            {"wait": 8},
            _say(dm, "210002"),
            {"wait": 8},
            _say(dm, "210003"),
            {"dir": "folka", "facing": "down", "sync": True},
            {"wait": 8},
            _say(dm, "210004"),
            {"dir": "folka", "facing": "right", "sync": True},
            {"wait": 8},
            _say(dm, "210005"),
            {"wait": 8},
            _say(dm, "210006"),
            {"wait": 8},
            _say(dm, "210007"),
            # Yubel steps forward demanding an answer
            {"move": "yubel", "to_pos": _p58(600, 738), "speed": 14},
            {"dir": "yubel", "facing": "up", "sync": True},
            _say(dm, "210008"),
            # Folka's entire farewell (lines 9..12) follows the end of the score.
            {"bgm_fadeout": 60},
            # Folka '...' emote (events_30fps 848.8s, 57f) & eyes-closed pose facing right
            {"emote": "folka", "kind": "silence", "frames": 57, "offset_x": 0, "offset_y": -10},
            {"swap_pose": ("folka", "flk_shut_r")},
            _say(dm, "210009"),
            {"wait": 8},
            _say(dm, "210010"),
            {"swap_pose": ("flk_shut_r", "folka")},
            {"dir": "folka", "facing": "down", "sync": True},
            {"wait": 8},
            _say(dm, "210011"),
            {"wait": 8},
            _say(dm, "210012"),
            {"wait": 18},
        ],
    }
    return merge_chunk_specs(
        [{"spec": spec, "director_eid": 200000, "strip_end_scene": False}],
        extra_res,
        {FN_POSE: assets[FN_POSE]},
        tellers,
    )


# ---------------------------------------------------------------------------
# 5. Scene 398170701 — 저마다의 마음 (sm05, 14 dlgs, BGM 400304->400310)
# ---------------------------------------------------------------------------

def build_398170701(scene_json: dict[str, Any], assets: dict[str, bytes]) -> dict[str, Any]:
    dm = _dmap(scene_json)
    tellers = _tellers(scene_json)
    extra_res = [{"id": 1, "name": FN_POSE}]

    # sm05 nonblack: x=[232..1212], y=[232..1580] -> safe cam=(838, 800) -> (552, 800)
    actors = [
        _npc("ichor", 200001, NPC_ICHOR, _p58(858, 782), "right", visible=True),
        _npc("v_red", 200002, NPC_V_MAN_RED, _p58(916, 782), "left", visible=True),
        _npc("yubel", 200003, NPC_YUBEL, _p58(574, 782), "right", visible=True),
        _npc("kihana", 200004, NPC_KIHANA, _p58(456, 782), "right", visible=True),
        _obj("kih_panic", 200005, 1, _p58(456, 782), (58, 58), POSE_KIH_PANIC, visible=False),
    ]

    spec = {
        "version": ebc.DEFAULT_VERSION,
        "map_id": 5,
        "base_map_cpk": MAP_298171_CPK,
        "start_tile": (14, 13),
        "start_dir": "right",
        "camera": {"pos": (838, 800)},
        "bgm": BGM_TOWER1,
        "bgm_fade": 20,
        "fade_in": {"rgb": (0, 0, 0), "speed": 2, "layer": 3, "hold": 16},
        "fade_out": {"rgb": (0, 0, 0), "speed": 2, "layer": 3, "hold": 24},
        "letterbox": True,
        "actors": actors,
        "steps": [
            {"wait": 10},
            # Pre-dialogue '!' emote on Ichor hearing Folka was driven away (JP 52.0-53.0s)
            {"emote": "ichor", "kind": "exclamation", "frames": 36, "offset_x": 0, "offset_y": -10},
            _say(dm, "210001"),
            # Ichor dashes south offscreen to chase after Folka; camera pans LEFT to Yubel & Kihana
            {"dir": "ichor", "facing": "down", "sync": True},
            {"dir": "v_red", "facing": "down", "sync": True},
            {"parallel": [
                {"move": "ichor", "to_pos": _p58(858, 1360), "speed": 34},
                {"camera": {"to_pos": (552, 800), "speed": 26}},
                {"dir": "yubel", "facing": "down"},
                {"dir": "kihana", "facing": "left"},
            ]},
            {"hide": "ichor", "sync": True},
            _say(dm, "210002"),
            {"dir": "kihana", "facing": "right", "sync": True},
            {"wait": 8},
            _say(dm, "210003"),
            {"wait": 8},
            _say(dm, "210004"),
            {"dir": "yubel", "facing": "left", "sync": True},
            {"wait": 8},
            _say(dm, "210005"),
            # Emotional confession BGM 400304 -> 400310 (la310_dungeon_bog1.acb)
            {"bgm_fadeout": 60},
            {"bgm": BGM_BOG1, "fade": 20},
            _say(dm, "210006"),
            {"wait": 8},
            _say(dm, "210007"),
            {"wait": 8},
            _say(dm, "210008"),
            {"wait": 8},
            _say(dm, "210009"),
            {"wait": 8},
            _say(dm, "210010"),
            # Kihana drops to her knees covering her face sobbing
            {"swap_pose": ("kihana", "kih_panic")},
            {"wait": 8},
            _say(dm, "210011"),
            # Yubel '...' emote (events_30fps 110.4s, 57f) then steps close to comfort Kihana
            {"emote": "yubel", "kind": "silence", "frames": 57, "offset_x": 0, "offset_y": -10},
            _say(dm, "210012"),
            {"move": "yubel", "to_pos": _p58(514, 782), "speed": 14},
            {"dir": "yubel", "facing": "left", "sync": True},
            _say(dm, "210013"),
            {"wait": 8},
            _say(dm, "210014"),
            {"wait": 18},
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
# 6. Scene 398170702 — 차가운 거절 (sm13, 10 dlgs, BGM 400316->400106)
# ---------------------------------------------------------------------------

def build_398170702(scene_json: dict[str, Any], assets: dict[str, bytes]) -> dict[str, Any]:
    dm = _dmap(scene_json)
    tellers = _tellers(scene_json)
    extra_res = [{"id": 1, "name": FN_POSE}]

    # sm13 nonblack: x=[232..864], y=[232..1326] -> safe cam=(552, 800)
    actors = [
        _npc("folka", 200001, NPC_FOLKA, _p58(543, 566), "up", visible=True),
        _obj("flk_staff_dn", 200002, 1, _p_flk_staff_dn(543, 566), (116, 116), POSE_FLK_STAFF_DN, visible=False),
        _npc("ichor", 200003, NPC_ICHOR, _p58(543, 910), "up", visible=True),
        dict(_obj("sphere", 200004, 1, (402, 254), (128, 128), POSE_SPHERE, visible=False, layer=1, scale=228),
             anime_setting=1, anime_pattern=8, anime_frame=10),
    ]

    spec = {
        "version": ebc.DEFAULT_VERSION,
        "map_id": 13,
        "base_map_cpk": MAP_298171_CPK,
        "start_tile": (9, 13),
        "start_dir": "up",
        "camera": {"pos": (552, 800)},
        "bgm": BGM_SNOWFIELD1,
        "bgm_fade": 20,
        "fade_in": {"rgb": (0, 0, 0), "speed": 2, "layer": 3, "hold": 10},
        "fade_out": {"rgb": (0, 0, 0), "speed": 2, "layer": 3, "hold": 24},
        "letterbox": False,
        "actors": actors,
        "steps": [
            # Ichor runs up to the misty shrine clearing where Folka faces Lake Dorr
            {"move": "ichor", "to_pos": _p58(543, 798), "speed": 32},
            {"dir": "ichor", "facing": "up", "sync": True},
            {"letterbox": True},
            _say(dm, "210001"),
            {"move": "ichor", "to_pos": _p58(543, 768), "speed": 14},
            {"dir": "ichor", "facing": "up", "sync": True},
            _say(dm, "210002"),
            {"bgm_fadeout": 60},
            {"wait": 10},
            _say(dm, "210003"),
            {"wait": 8},
            _say(dm, "210004"),
            # Folka turns coldly and raises her curved water staff; BGM 400316 -> 400106
            {"bgm": BGM_BONDS, "fade": 18},
            {"dir": "folka", "facing": "down", "sync": True},
            {"system_se": 4},
            {"swap_pose": ("folka", "flk_staff_dn")},
            {"wait": 10},
            _say(dm, "210005"),
            {"wait": 8},
            _say(dm, "210006"),
            {"wait": 8},
            _say(dm, "210007"),
            {"wait": 8},
            _say(dm, "210008"),
            {"move": "ichor", "to_pos": _p58(543, 740), "speed": 14},
            {"dir": "ichor", "facing": "up", "sync": True},
            _say(dm, "210009"),
            {"wait": 8},
            _say(dm, "210010"),
            # Folka unleashes water pillar & sphere VFX before transitioning to battle!
            {"letterbox": False},
            # JP s7 482..488s: light at her feet, plume across the lake, then the orb.
            # JP magic, water and sphere onsets at 482.367, 483.667, 484.685.
            {"system_se": 40},
            _bmb("2800", 2800, "eff_lighteff01_white.bmb", 543, 605, scale=60),
            {"wait": 78},
            # Keep the spray on the lake. The full-screen flood obscured the
            # sphere and threw foreground rocks across both characters.
            {"se": 43},
            _bmb("2800", 2800, "atk_water3_light_blue.bmb", 543, 392, scale=66),
            {"wait": 61},
            {"se": 44},
            {"wait": 15},
            {"show": "sphere", "sync": True},
            {"wait": 156},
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
# 7. Scene 398170703 — 정해진 이별 (sm13, 30 dlgs, BGM 400307->400323->400305)
# ---------------------------------------------------------------------------

def build_398170703(scene_json: dict[str, Any], assets: dict[str, bytes]) -> dict[str, Any]:
    dm = _dmap(scene_json)
    tellers = _tellers(scene_json)
    extra_res = [{"id": 1, "name": FN_POSE}]

    # Extended sm13. Follow the party south, then retain the chocobo's feet at the panel edge.
    actors = [
        _obj("flk_staff_dn", 200001, 1, _p_flk_staff_dn(543, 566), (116, 116), POSE_FLK_STAFF_DN, visible=True),
        _npc("folka", 200002, NPC_FOLKA, _p58(543, 566), "down", visible=False),
        _obj("flk_clasp", 200003, 1, _p58(543, 566), (58, 58), POSE_FLK_CLASP, visible=False),
        _obj("flk_amulet", 200004, 1, _p58(543, 648), (58, 58), POSE_FLK_AMULET, visible=False),
        _npc("ichor", 200005, NPC_ICHOR, _p58(543, 740), "up", visible=True),
        _npc("yubel", 200006, NPC_YUBEL, _p58(484, 1380), "up", visible=False),
        _npc("kihana", 200007, NPC_KIHANA, _p58(601, 1380), "up", visible=False),
    ]

    spec = {
        "version": ebc.DEFAULT_VERSION,
        "map_id": 13,
        "base_map_cpk": MAP_298171_CPK,
        "start_tile": (9, 13),
        "start_dir": "up",
        "camera": {"pos": (552, 800)},
        "bgm": BGM_CASTLE1,
        "bgm_fade": 20,
        "fade_in": {"rgb": (0, 0, 0), "speed": 2, "layer": 3, "hold": 14},
        "fade_out": {"rgb": (0, 0, 0), "speed": 2, "layer": 3, "hold": 24},
        "letterbox": True,
        "actors": actors,
        "steps": [
            {"wait": 12},
            {"move": "ichor", "to_pos": _p58(543, 712), "speed": 14},
            {"dir": "ichor", "facing": "up", "sync": True},
            _say(dm, "210001"),
            # Folka lowers her staff and turns away toward Lake Dorr
            {"swap_pose": ("flk_staff_dn", "folka")},
            {"dir": "folka", "facing": "up", "sync": True},
            {"wait": 10},
            _say(dm, "210002"),
            {"wait": 8},
            _say(dm, "210003"),
            {"swap_pose": ("folka", "flk_clasp")},
            {"bgm_fadeout": 60},
            {"wait": 8},
            _say(dm, "210004"),
            # Ichor exclamation emote (events_30fps 700.37s, 37f); BGM 400307 -> 400323
            {"emote": "ichor", "kind": "exclamation", "frames": 37, "offset_x": 0, "offset_y": -10},
            {"bgm": BGM_DESERT_CASTLE, "fade": 20},
            _say(dm, "210005"),
            {"wait": 8},
            _say(dm, "210006"),
            {"swap_pose": ("flk_clasp", "folka")},
            {"dir": "folka", "facing": "up", "sync": True},
            {"wait": 8},
            _say(dm, "210007"),
            {"dir": "folka", "facing": "down", "sync": True},
            # Folka walks down right in front of Ichor and presents the purified Water God Amulet
            {"move": "folka", "to_pos": _p58(543, 648), "speed": 12},
            {"swap_pose": ("folka", "flk_amulet")},
            {"system_se": 14},  # Amulet handoff, JP 727.33.
            {"wait": 10},
            _say(dm, "210008"),
            {"wait": 8},
            _say(dm, "210009"),
            {"wait": 8},
            _say(dm, "210010"),
            # JP 747.8..758.5. Folka steps back while facing Ichor and
            # stays on the bank through Yubel's call. No walk over the lake.
            {"swap_pose": ("flk_amulet", "folka")},
            {"dir": "folka", "facing": "down", "sync": True},
            {"move": "folka", "to_pos": _p58(543, 596), "speed": 12, "face_dir": False},
            {"move": "folka", "to_pos": _p58(543, 540), "speed": 8, "face_dir": False, "sync": False},
            _say(dm, "210011"),
            # Pick up the arriving party on the south path, then return to Ichor.
            _say(dm, "210012"),
            {"show": "yubel", "sync": True},
            {"show": "kihana", "sync": True},
            {"parallel": [
                {"camera": {"to_pos": (552, 1170), "speed": 26}},
                {"move": "yubel", "to_pos": _p58(484, 910), "speed": 28},
                {"move": "kihana", "to_pos": _p58(601, 938), "speed": 28},
            ]},
            {"hide": "folka", "sync": True},
            {"dir": "yubel", "facing": "up", "sync": True},
            {"dir": "kihana", "facing": "up", "sync": True},
            _say(dm, "210013"),
            {"camera": {"to_pos": (552, 986), "speed": 26}},
            _say(dm, "210014"),
            # Ichor walks up toward the lake shore gazing into the distance
            {"move": "ichor", "to_pos": _p58(543, 592), "speed": 14},
            {"dir": "ichor", "facing": "up", "sync": True},
            _say(dm, "210015"),
            {"wait": 8},
            _say(dm, "210016"),
            {"parallel": [
                {"move": "yubel", "to_pos": _p58(484, 880), "speed": 14},
                {"move": "kihana", "to_pos": _p58(601, 908), "speed": 14},
            ]},
            _say(dm, "210017"),
            {"wait": 8},
            _say(dm, "210018"),
            {"wait": 8},
            _say(dm, "210019"),
            {"wait": 8},
            _say(dm, "210020"),
            {"wait": 8},
            _say(dm, "210021"),
            {"dir": "ichor", "facing": "down", "sync": True},
            {"wait": 8},
            _say(dm, "210022"),
            {"wait": 8},
            _say(dm, "210023"),
            {"wait": 8},
            _say(dm, "210024"),
            # Ichor talks about the next priestess in the pause before Yubel's reply.
            {"bgm_fadeout": 60},
            {"move": "yubel", "to_pos": _p58(484, 822), "speed": 14},
            {"dir": "yubel", "facing": "up", "sync": True},
            _say(dm, "210025"),
            {"wait": 8},
            _say(dm, "210026"),
            {"wait": 8},
            _say(dm, "210027"),
            # Hopeful BGM 400323 -> 400305 (la305_dungeon_grass1.acb)
            {"bgm": BGM_GRASS1, "fade": 20},
            _say(dm, "210028"),
            {"move": "kihana", "to_pos": _p58(601, 879), "speed": 14},
            {"dir": "kihana", "facing": "up", "sync": True},
            _say(dm, "210029"),
            {"wait": 8},
            _say(dm, "210030"),
            # Ichor turns back north to Lake Dorr as the camera pans up.
            {"dir": "ichor", "facing": "up", "sync": True},
            {"camera": {"to_pos": (552, 800), "speed": 16}},
            {"wait": 18},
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
# 8. Scene 398170801 — 시간은 흘러 (sm14, 9 dlgs, BGM 400201)
# ---------------------------------------------------------------------------

def build_398170801(scene_json: dict[str, Any], assets: dict[str, bytes]) -> dict[str, Any]:
    dm = _dmap(scene_json)
    tellers = _tellers(scene_json)

    # sm14 nonblack: x=[232..864], y=[232..1324] -> safe cam=(552, 800) -> (552, 936) -> (552, 800)
    actors = [
        _npc("luluna", 200001, NPC_LULUNA, _p58(340, 620), "right", visible=True),
        _npc("father", 200002, NPC_LULUNA_FATHER, _p58(544, 240), "down", visible=False),
    ]

    spec = {
        "version": ebc.DEFAULT_VERSION,
        "map_id": 14,
        "base_map_cpk": MAP_298171_CPK,
        "start_tile": (9, 12),
        "start_dir": "down",
        "camera": {"pos": (552, 800)},
        "bgm": BGM_VILLAGE,
        "bgm_fade": 20,
        "fade_in": {"rgb": (0, 0, 0), "speed": 2, "layer": 3, "hold": 16},
        "fade_out": {"rgb": (0, 0, 0), "speed": 2, "layer": 3, "hold": 24},
        "letterbox": False,
        "actors": actors,
        "steps": [
            # Luluna wanders across the Olderion stone plaza searching for her lost amulet
            {"move": "luluna", "to_pos": _p58(747, 603), "speed": 30},
            {"wait": 8},
            {"move": "luluna", "to_pos": _p58(544, 749), "speed": 30},
            {"dir": "luluna", "facing": "down", "sync": True},
            {"letterbox": True},
            {"move": "luluna", "to_pos": _p58(544, 733), "speed": 26},
            {"move": "luluna", "to_pos": _p58(544, 749), "speed": 26},
            _say(dm, "210001"),
            # Luluna's Father enters from the north colonnade; Luluna turns up immediately
            {"show": "father", "sync": True},
            {"move": "father", "to_pos": _p58(544, 465), "speed": 24},
            {"dir": "father", "facing": "down", "sync": True},
            {"dir": "luluna", "facing": "up", "sync": True},
            _say(dm, "210002"),
            # Luluna startled '!'; Father walks down to meet her
            {"emote": "luluna", "kind": "exclamation", "frames": 30, "offset_x": 0, "offset_y": -10},
            {"move": "father", "to_pos": _p58(544, 627), "speed": 24},
            {"dir": "father", "facing": "down", "sync": True},
            _say(dm, "210003"),
            {"wait": 8},
            _say(dm, "210004"),
            {"wait": 8},
            _say(dm, "210005"),
            {"wait": 8},
            _say(dm, "210006"),
            # Luluna slips south while Father lectures; camera pans down (800 -> 936)
            {"dir": "luluna", "facing": "down", "sync": True},
            {"parallel": [
                {"move": "luluna", "to_pos": _p58(544, 908), "speed": 28},
                {"camera": {"to_pos": (552, 936), "speed": 28}},
            ]},
            {"dir": "luluna", "facing": "up", "sync": True},
            _say(dm, "210007"),
            {"wait": 8},
            _say(dm, "210008"),
            # Luluna bolts offscreen south; Father steps down sighing as camera returns (936 -> 800)
            {"dir": "luluna", "facing": "down", "sync": True},
            {"move": "luluna", "to_pos": _p58(544, 1480), "speed": 36},
            {"hide": "luluna", "sync": True},
            {"parallel": [
                {"move": "father", "to_pos": _p58(544, 688), "speed": 18},
                {"camera": {"to_pos": (552, 800), "speed": 26}},
            ]},
            {"dir": "father", "facing": "down", "sync": True},
            _say(dm, "210009"),
            {"wait": 18},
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
# 9. Scene 398170802 — 수도를 지켜보는 자 (sm15, 31 dlgs, BGM 400302->400106->400305)
# ---------------------------------------------------------------------------

def build_398170802(scene_json: dict[str, Any], assets: dict[str, bytes]) -> dict[str, Any]:
    dm = _dmap(scene_json)
    tellers = _tellers(scene_json)

    # sm15 nonblack: x=[232..1124], y=[232..1451] -> safe cam_x=[552..804], cam_y=[800..1286]
    actors = [
        _npc("luluna", 200001, NPC_LULUNA, _p58(804, 745), "up", visible=True),
        _npc("folka", 200002, NPC_FOLKA, _p58(542, 658), "up", visible=True),
        _npc("father", 200003, NPC_LULUNA_FATHER, _p58(486, 1380), "up", visible=False),
    ]

    spec = {
        "version": ebc.DEFAULT_VERSION,
        "map_id": 15,
        "base_map_cpk": MAP_298171_CPK,
        "start_tile": (14, 13),
        "start_dir": "down",
        "camera": {"pos": (804, 823)},
        "bgm": BGM_FOREST1,
        "bgm_fade": 20,
        "fade_in": {"rgb": (0, 0, 0), "speed": 2, "layer": 3, "hold": 14},
        "fade_out": {"rgb": (0, 0, 0), "speed": 2, "layer": 3, "hold": 24},
        "letterbox": True,
        "actors": actors,
        "steps": [
            # Emote #1 (events_30fps 683.87s, 35f): Luluna '...' searching in the forest
            {"emote": "luluna", "kind": "silence", "frames": 35, "offset_x": 0, "offset_y": -10},
            _say(dm, "210001"),
            # Luluna walks south along the east path; camera follows down (804,823)->(804,1314)
            {"parallel": [
                {"move": "luluna", "to_pos": _p58(804, 1209), "speed": 28},
                {"camera": {"to_pos": (804, 1314), "speed": 28}},
            ]},
            _say(dm, "210002"),
            # Luluna walks west across the trail then north into the sunlit shrine clearing
            {"parallel": [
                {"move": "luluna", "to_pos": _p58(572, 1209), "speed": 30},
                {"camera": {"to_pos": (552, 1286), "speed": 30}},
            ]},
            {"parallel": [
                {"move": "luluna", "to_pos": _p58(572, 862), "speed": 30},
                {"camera": {"to_pos": (552, 823), "speed": 30}},
            ]},
            {"dir": "luluna", "facing": "up", "sync": True},
            _say(dm, "210003"),
            # Luluna runs right up to Folka; Folka turns down warmly; BGM 400302 -> 400106
            {"bgm_fadeout": 60},
            {"bgm": BGM_BONDS, "fade": 20},
            {"dir": "folka", "facing": "down", "sync": True},
            {"move": "luluna", "to_pos": _p58(543, 804), "speed": 24},
            {"dir": "luluna", "facing": "up", "sync": True},
            _say(dm, "210004"),
            {"wait": 8},
            _say(dm, "210005"),
            {"wait": 8},
            _say(dm, "210006"),
            {"wait": 8},
            _say(dm, "210007"),
            {"wait": 8},
            _say(dm, "210008"),
            {"wait": 8},
            _say(dm, "210009"),
            {"wait": 8},
            _say(dm, "210010"),
            {"wait": 8},
            _say(dm, "210011"),
            {"wait": 8},
            _say(dm, "210012"),
            {"wait": 8},
            _say(dm, "210013"),
            {"wait": 8},
            _say(dm, "210014"),
            # Father calls out from south! BGM 400106 -> 400305 (la305_dungeon_grass1.acb)
            # Emote #2 (events_30fps 768.90s, 37f): Folka '!' hearing the familiar voice/name
            {"bgm_fadeout": 60},
            {"bgm": BGM_GRASS1, "fade": 20},
            {"emote": "folka", "kind": "exclamation", "frames": 37, "offset_x": 0, "offset_y": -10},
            {"dir": "luluna", "facing": "down", "sync": True},
            _say(dm, "210015"),
            _say(dm, "210016"),
            # Emote #3 (events_30fps 774.23s, 38f): Folka '...' watching warmly
            {"emote": "folka", "kind": "silence", "frames": 38, "offset_x": 0, "offset_y": -10},
            # Luluna runs south to Father; camera pans down (552,823)->(552,1286), Folka quietly vanishes
            {"show": "father", "sync": True},
            {"parallel": [
                {"move": "luluna", "to_pos": _p58(544, 1062), "speed": 30},
                {"move": "father", "to_pos": _p58(486, 1062), "speed": 24},
                {"camera": {"to_pos": (552, 1286), "speed": 30}},
            ]},
            {"hide": "folka", "sync": True},
            {"parallel": [
                {"dir": "father", "facing": "right"},
                {"dir": "luluna", "facing": "down"},
            ]},
            _say(dm, "210017"),
            {"dir": "luluna", "facing": "left", "sync": True},
            {"wait": 8},
            _say(dm, "210018"),
            {"wait": 8},
            _say(dm, "210019"),
            {"wait": 8},
            _say(dm, "210020"),
            {"wait": 8},
            _say(dm, "210021"),
            {"wait": 8},
            _say(dm, "210022"),
            # Follow Luluna up in two stages. The fork is still visible throughout d23.
            {"parallel": [
                {"move": "luluna", "to_pos": _p58(544, 949), "speed": 28},
                {"camera": {"to_pos": (552, 1170), "speed": 28}},
                {"dir": "father", "facing": "up"},
            ]},
            {"dir": "luluna", "facing": "up", "sync": True},
            _say(dm, "210023"),
            {"camera": {"to_pos": (552, 1026), "speed": 28}},
            # Emote #4 (events_30fps 821.10s, 39f): Luluna '?' finding Folka gone
            {"emote": "luluna", "kind": "question", "frames": 39, "offset_x": 0, "offset_y": -10},
            {"dir": "luluna", "facing": "left", "sync": True},
            _say(dm, "210024"),
            {"move": "father", "to_pos": _p58(486, 948), "speed": 22},
            {"dir": "father", "facing": "right", "sync": True},
            _say(dm, "210025"),
            {"wait": 8},
            _say(dm, "210026"),
            {"dir": "father", "facing": "up", "sync": True},
            {"wait": 8},
            _say(dm, "210027"),
            {"dir": "father", "facing": "right", "sync": True},
            {"wait": 8},
            _say(dm, "210028"),
            {"wait": 8},
            _say(dm, "210029"),
            # Luluna skips ahead south while Father watches down then walks north to gaze over Lake Dorr!
            {"dir": "father", "facing": "down", "sync": True},
            {"dir": "luluna", "facing": "down", "sync": True},
            {"move": "luluna", "to_pos": _p58(544, 1580), "speed": 32},
            {"hide": "luluna", "sync": True},
            {"parallel": [
                {"move": "father", "to_pos": _p58(542, 770), "speed": 22},
                {"camera": {"to_pos": (552, 800), "speed": 24}},
            ]},
            {"dir": "father", "facing": "up", "sync": True},
            _say(dm, "210030"),
            {"wait": 10},
            _say(dm, "210031"),
            {"wait": 24},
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
# Gate 1 Structural + Roundtrip + TOC/ITOC + VFX + Non-Zero-Alpha Verifier
# ---------------------------------------------------------------------------

def _index_jp_bmb_effects() -> set[str]:
    names: set[str] = set()
    for cp_name in ("battleEffect1.cpk", "battleEffect2.cpk", "battleEffect_map1.cpk", "battleEffect_map2.cpk"):
        p = JP_PACK / cp_name
        if not p.is_file():
            continue
        cf = gate1.CpkFile(p)
        for e in cf.entries:
            names.add(e.filename.lower())
    return names


def verify_cpk_gate1(
    cpk_path: Path,
    stem: str,
    expected_pngs: list[str],
    expected_submaps: list[tuple[int, int, int]],
    active_map_ids: list[int],
    expected_rows: list[dict[str, Any]],
    jp_bmb_set: set[str],
) -> dict[str, Any]:
    ebc.fix_cpk_toc_sort(cpk_path)
    if not ebc.verify_cpk_toc_sorted(cpk_path):
        raise RuntimeError(f"CriWare Sorted=1 / ITOC check failed: {cpk_path}")

    cf = gate1.CpkFile(cpk_path)
    hdr_g1 = cf.header
    cpk_mode = hdr_g1.get_int(0, "CpkMode")
    cpk_align = hdr_g1.get_int(0, "Align")
    cpk_sorted = hdr_g1.get_int(0, "Sorted")
    if (cpk_mode, cpk_align, cpk_sorted) != (2, 8, 1):
        raise RuntimeError(
            f"{cpk_path.name}: CriWare header mismatch CpkMode={cpk_mode}, Align={cpk_align}, Sorted={cpk_sorted}"
        )
    toc_ids = [e.id for e in cf.entries]
    if len(toc_ids) != len(set(toc_ids)):
        raise RuntimeError(f"{cpk_path.name}: duplicate TOC IDs {toc_ids}")

    # Explicit TOC/ITOC bijection verification
    raw_cpk = cpk_path.read_bytes()
    hdr, _, _ = ebc._cpk_inplace._table(raw_cpk, 0)
    toc, _, _ = ebc._cpk_inplace._table(raw_cpk, hdr.value(0, "TocOffset"))
    itoc, _, _ = ebc._cpk_inplace._table(raw_cpk, hdr.value(0, "ItocOffset"))
    t_ids = [toc.value(r, "ID") for r in range(toc.row_count)]
    if itoc.find_column("ID") >= 0 and itoc.find_column("TocIndex") >= 0:
        pairs = [(itoc.value(r, "ID"), itoc.value(r, "TocIndex")) for r in range(itoc.row_count)]
        bijection_ok = (
            len(pairs) == toc.row_count
            and all(0 <= ti < toc.row_count and t_ids[ti] == fid for fid, ti in pairs)
            and len({ti for _, ti in pairs}) == toc.row_count
            and len({fid for fid, _ in pairs}) == toc.row_count
        )
    else:
        i_ids: list[int] = []
        for col in ("DataL", "DataH"):
            if itoc.find_column(col) >= 0:
                blob = itoc.value(0, col)
                if blob:
                    stbl = ebc._cpk_inplace.UtfTable.parse(blob)
                    for rr in range(stbl.row_count):
                        i_ids.append(stbl.value(rr, "ID"))
        bijection_ok = (len(t_ids) == len(i_ids)) and (set(t_ids) == set(i_ids))
    if not bijection_ok:
        raise RuntimeError(f"{cpk_path.name}: TOC/ITOC bijection check failed")

    pack = cpk.Cpk.load_bytes(raw_cpk, encoding="utf-8")
    files = {e.filename: pack.file_bytes(e.toc_index) for e in pack.file_infos()}
    need = {f"{stem}_event.bin", f"{stem}_event_text.txt", f"{stem}_event_teller.txt", *expected_pngs}
    if set(files) != need:
        raise RuntimeError(f"{cpk_path.name}: file set mismatch: got {sorted(files)}, expected {sorted(need)}")

    for pfn in expected_pngs:
        if not pfn.startswith("c817p2_") or len(pfn) > 15:
            raise RuntimeError(f"{cpk_path.name}: custom asset violates prefix/length rule: {pfn!r}")

    raw_bin = files[f"{stem}_event.bin"]
    doc = ebc.decompile_event_bin(raw_bin)
    if ebc.compile_event_bin(doc) != raw_bin:
        raise RuntimeError(f"{cpk_path.name}: decompile/compile roundtrip mismatch")

    submaps = [(m["map_id"], m["width"], m["height"]) for m in doc["maps"]]
    if submaps != expected_submaps:
        raise RuntimeError(f"{cpk_path.name}: submaps {submaps} != {expected_submaps}")

    res_by_id = {r["id"]: r["name"] for r in doc["extra_resources"]}
    png_imgs = {pfn: Image.open(io.BytesIO(files[pfn])).convert("RGBA") for pfn in expected_pngs}

    total_events = 0
    total_cmds = 0
    has_end_scene = False
    bgms_used: list[str] = []
    vfx_used: list[str] = []
    for mid in active_map_ids:
        tm = next(m for m in doc["maps"] if m["map_id"] == mid)
        total_events += len(tm["events"])
        for ev in tm["events"]:
            pg = ev["pages"][0]
            if ev["event_type"] == ebc.EVENT_TYPE_OBJECT and "image_id" in pg:
                if pg["dir"] != 0:
                    raise RuntimeError(f"{cpk_path.name}: ev {ev['event_id']} EVENT_TYPE_OBJECT dir={pg['dir']} != 0")
                fn = res_by_id[pg["image_id"]]
                im = png_imgs[fn]
                pw, ph = im.size
                ix, iy, w, h = pg["image_x"], pg["image_y"], ev["width"], ev["height"]
                if ix < 0 or iy < 0 or ix + w > pw or iy + h > ph:
                    raise RuntimeError(f"{cpk_path.name}: ev {ev['event_id']} rect ({ix},{iy},{w},{h}) exceeds {fn} ({pw},{ph})")
                cell_a = np.array(im.crop((ix, iy, ix + w, iy + h)))[:, :, 3]
                if int(cell_a.max()) == 0:
                    raise RuntimeError(f"{cpk_path.name}: ev {ev['event_id']} cell ({ix},{iy},{w},{h}) in {fn} has 0 alpha!")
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
                    if c["op"] == "play_bishamon":
                        bmb = str(c["name"])
                        if bmb.lower() not in jp_bmb_set:
                            raise RuntimeError(f"{cpk_path.name}: missing VFX .bmb in JP_PACK: {bmb}")
                        vfx_used.append(bmb)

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
    if trans_flags:
        raise RuntimeError(f"{cpk_path.name}: {len(trans_flags)} transition flag(s): {trans_flags}")

    return {
        "cpk": cpk_path.name,
        "size": cpk_path.stat().st_size,
        "active_maps": active_map_ids,
        "events": total_events,
        "script_cmds": total_cmds,
        "text_rows": len(text_lines),
        "bgms": bgms_used,
        "vfx": vfx_used,
        "pngs": expected_pngs,
        "cpk_mode": cpk_mode,
        "align": cpk_align,
        "toc_sorted": True,
        "itoc_bijection": True,
        "transition_flags": 0,
        "transition_ops_checked": trans_checked,
        "warn": 0,
        "fail": 0,
    }


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--out-dir", type=Path, default=OUT_CPKS_DIR, help=f"Output directory (default: {OUT_CPKS_DIR})")
    ap.add_argument("--dump-assets", type=Path, default=None, help="Optional directory to save generated c817p2_*.png for visual inspection")
    ap.add_argument("--no-device", action="store_true", help="Gate 1 offline verification mode (no ADB/device touch)")
    args = ap.parse_args()

    scenes_by_id = load_part2_dialogues()
    assets = build_custom_assets()
    if args.dump_assets is not None:
        args.dump_assets.mkdir(parents=True, exist_ok=True)
        for fn, data in assets.items():
            (args.dump_assets / fn).write_bytes(data)

    sub_298171 = [(i, w, field_817.event_height(i, h))
                  for i, w, h in ebc.load_submaps_from_map_cpk(MAP_298171_CPK)]
    jp_bmb_set = _index_jp_bmb_effects()
    out_dir: Path = args.out_dir
    out_dir.mkdir(parents=True, exist_ok=True)

    jobs: list[tuple[str, dict[str, Any], Path, list[str], list[int]]] = [
        ("398170501", build_398170501(scenes_by_id["398170501"], assets), TEMPLATE_4FILE, [FN_POSE], [10]),
        ("398170502", build_398170502(scenes_by_id["398170502"], assets), TEMPLATE_4FILE, [FN_POSE], [10, 17]),
        ("398170601", build_398170601(scenes_by_id["398170601"], assets), TEMPLATE_4FILE, [FN_POSE], [5, 11, 18]),
        ("398170602", build_398170602(scenes_by_id["398170602"], assets), TEMPLATE_4FILE, [FN_POSE], [12]),
        ("398170701", build_398170701(scenes_by_id["398170701"], assets), TEMPLATE_4FILE, [FN_POSE], [5]),
        ("398170702", build_398170702(scenes_by_id["398170702"], assets), TEMPLATE_4FILE, [FN_POSE], [13]),
        ("398170703", build_398170703(scenes_by_id["398170703"], assets), TEMPLATE_4FILE, [FN_POSE], [13]),
        ("398170801", build_398170801(scenes_by_id["398170801"], assets), TEMPLATE_3FILE, [], [14]),
        ("398170802", build_398170802(scenes_by_id["398170802"], assets), TEMPLATE_3FILE, [], [15]),
    ]

    total_rows = 0
    expected_total = 0
    scene_reports: list[dict[str, Any]] = []
    for stem, doc, tpl, pngs, active_mids in jobs:
        cpk_out = ebc.build_scene_cpk(stem, doc, out_dir / f"{stem}.cpk", template_cpk=tpl)
        rep = verify_cpk_gate1(cpk_out, stem, pngs, sub_298171, active_mids, scenes_by_id[stem]["dialogue"], jp_bmb_set)
        scene_reports.append(rep)
        total_rows += rep["text_rows"]
        expected_total += len(scenes_by_id[stem]["dialogue"])
        print(f"PASS {stem}.cpk:", json.dumps(rep, ensure_ascii=False))

    # Global CCTextureCache collision check across ALL Area 817 CPKs (map + Part 1 + Part 2) + JP base CPKs
    tex_seen: dict[str, tuple[str, str]] = {}
    all_817_cpks = [MAP_298171_CPK] + sorted(out_dir.glob("398170*.cpk"))
    for cp in all_817_cpks:
        cf_t = gate1.CpkFile(cp)
        for e in cf_t.entries:
            low = e.filename.lower()
            if not low.endswith(".png"):
                continue
            h = hashlib.sha256(cf_t.read_entry(e)).hexdigest()
            if low in tex_seen and tex_seen[low][1] != h:
                raise RuntimeError(f"CCTextureCache collision on {low}: {tex_seen[low][0]} vs {cp.name}")
            tex_seen[low] = (cp.name, h)

    for jp_base in ("town1.cpk", "map_common.cpk", "npc1.cpk"):
        jp_p = JP_PACK / jp_base
        if not jp_p.is_file():
            continue
        cf_j = gate1.CpkFile(jp_p)
        for e in cf_j.entries:
            low = e.filename.lower()
            if low in tex_seen:
                raise RuntimeError(f"CCTextureCache collision against {jp_base}: {low}")

    if total_rows != 189 or total_rows != expected_total:
        raise RuntimeError(f"Dialogue count mismatch: compiled {total_rows} != expected {expected_total} (target 189)")

    QA_REPORT_DIR.mkdir(parents=True, exist_ok=True)
    gate1_summary = {
        "area_id": 817,
        "part": "part2_stages_5_8",
        "mode": "no_device",
        "verdict": "PASS",
        "scenes_passed": len(scene_reports),
        "scenes_total": len(jobs),
        "WARN": 0,
        "FAIL": 0,
        "dialogue_lines_verified": total_rows,
        "unique_custom_pngs": sorted(tex_seen.keys()),
        "cctexturecache_collisions": 0,
        "scenes": scene_reports,
    }
    report_path = QA_REPORT_DIR / "gate1_part2_report.json"
    report_path.write_text(json.dumps(gate1_summary, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")

    print(
        f"\nALL 9 AREA-817 PART 2 CPKs VERIFIED "
        f"({total_rows}/189 verbatim KO dialogues, WARN=0, FAIL=0, 0 JP chars, 0 ASCII commas, "
        f"0 transition flags, {len(tex_seen)} unique Area-817 PNGs / 0 CCTextureCache collisions) -> {report_path}"
    )


if __name__ == "__main__":
    main()
