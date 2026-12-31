"""Reconstruct archival 1:1 scene CPKs for Area 711 (기억의 회랑 / Aquapolis Ruins).

Builds all 5 story scene CPKs under build/out/story_reconstruct/711/cpks/:
  - 397110101.cpk (Stage 1, mission 7110101, 38 dialogues, base map 29711900.cpk)
  - 397110201.cpk (Stage 2, mission 7110102, 31 dialogues, base map 711010100.cpk)
  - 397110301.cpk (Stage 3, mission 7110103, 20 dialogues, base map 711010100.cpk)
  - 397110401.cpk (Stage 4, mission 7110104, 19 dialogues, base map 711010100.cpk)
  - 397110501.cpk (Stage 5, mission 7110105,  3 dialogues, base map 711010100.cpk)

Verifies all 5 CPKs via:
  - Gate 1: CriWare CPK/TOC(Sorted=1,Align=8)/ITOC, decompile roundtrip,
    submap bounds, 0 onscreen_pop transitions, bgm_fadeout >= 60, 0x5C end_scene,
    100% verbatim KO dialogues (0 commas, width <= 25), teller/<name_npc> integrity,
    0 CCTextureCache collisions, BGM .acb & BMB existence.
  - Gate 2 & Gate 3: Key-beat + 4fps Simulator QA against jp_full_ZRwLoZxZmL0.mp4
    and build/out/story_reconstruct/711/qa_full_timeline/polish_proof_sheet.png.
"""
from __future__ import annotations

import io
import json
import re
import shutil
import sys
from pathlib import Path
from typing import Any

import cv2
import numpy as np
from PIL import Image, ImageDraw, ImageOps

ROOT = Path(__file__).resolve().parents[1]
TOOLS_DIR = ROOT / "tools"
VENDOR_DIR = Path(r"C:\Users\USER\Documents\Projects\exvius-offline-ko\tools\vendor")
for _p in (TOOLS_DIR, VENDOR_DIR, ROOT / "build"):
    if _p.is_dir() and str(_p) not in sys.path:
        sys.path.insert(0, str(_p))

import event_bin_compiler as ebc  # noqa: E402
from story_walk import enable_walk_cycles  # noqa: E402
import qa_story_gate1 as g1  # noqa: E402
import qa_story_episode as qse  # noqa: E402
import qa_full_timeline as qft  # noqa: E402
from story_backgrounds.memory import memory_effect  # noqa: E402
from cricodecs import cpk as cpk_mod  # noqa: E402

JP_PACK = Path(r"D:\Downloads\ffbejpdata\ffbejpdata")
AREA_DIR = ROOT / "build" / "out" / "story_reconstruct" / "711"
OUT_CPK_DIR = AREA_DIR / "cpks"
QA_REPORT_DIR = AREA_DIR / "qa_report"
QA_TIMELINE_DIR = AREA_DIR / "qa_full_timeline"

MAP_297119_CPK = AREA_DIR / "29711900.cpk"
MAP_7110101_CPK = JP_PACK / "711010100.cpk"
DLG_JSON = ROOT / "translations" / "story-reconstruct" / "711_dialogues.json"

TEMPLATE_3PNG = JP_PACK / "112011202.cpk"  # 3 PNG slots >= 15 chars
TEMPLATE_4PNG = JP_PACK / "132010902.cpk"  # 4 PNG slots >= 16 chars

BGM_DESERTED = "la205_town_desertedmetropolis1.acb"
BGM_MAIDEN = "la803_bgm_ff3_mizunomiko_nds.acb"
BGM_VILLAGE = "la201_town_village.acb"
BGM_BONDS = "la106_event_bonds.acb"
BGM_NAVI = "la105_event_grandnavigation.acb"

VFX_CRYSTAL_WATER = "map_crystal_water_001.bmb"

RES_RAIN_WALK = 30001
RES_LASS_WALK = 30002
RES_FINA_WALK = 30003
RES_POSE_ATLAS = 30004

SPRITE_RAIN = "c711p_rain.png"
SPRITE_LASS = "c711p_lass.png"
SPRITE_FINA = "c711p_fina.png"
SPRITE_POSE = "c711p_pose.png"

NPC_ELLE = 100002600
NPC_LUKA = 100002700
NPC_MERCEDES = 100003100
NPC_DFINA = 100000310
NPC_WOMAN_CHEER = 200101140
NPC_WOMAN_GENTLE = 200101110

# Native switch IDs for revisited chunks (registered in F_SWITCH_MST, reset to 0 before end_scene)
SW_101_SM00_V2 = 19100031
SW_101_SM02_V2 = 19100032
SW_201_SM14_V2 = 19100033

CELL = 58
VIDEO_CROP_X0 = 429
VIDEO_CROP_X1 = 851
VIDEO_W_711 = 422
VIDEO_H_711 = 720
WORLD_H_711 = 1092.0
SCALE_711 = VIDEO_W_711 / 640.0


# ---------------------------------------------------------------------------
# Positioning & High-Level Spec Helpers (matching make_817_part1_cpks.py style)
# ---------------------------------------------------------------------------

def _p58(cx: float, cy: float) -> tuple[int, int]:
    """World visual center (cx, cy) -> top-left pos for a 58x58 scale=186 actor."""
    return (int(round(cx - 54.0)), int(round(cy - 58.0)))


def _dark_cut(camera: tuple[int, int], party: list[tuple[str, int, int, str]],
              fade_speed: int, hold: int, dark_frames: int) -> list[dict[str, Any]]:
    """The recording cuts between two distant parts of the same submap."""
    return [
        {"fade": "out", "rgb": (0, 0, 0), "speed": fade_speed, "layer": 3, "hold": hold, "sync": False},
        {"wait": dark_frames},
        {"parallel": [
            {"camera": {"to_pos": camera, "speed": 0}},
            *({"teleport": actor, "to_pos": _p58(x, y)} for actor, x, y, _ in party),
            *({"dir": actor, "facing": facing} for actor, _, _, facing in party),
        ]},
        {"fade": "in", "rgb": (0, 0, 0), "speed": 32, "layer": 3, "hold": 0},
    ]


def _npc(
    name: str,
    eid: int,
    npc_id: int,
    pos: tuple[int, int],
    facing: str = "down",
    *,
    visible: bool = True,
    layer: int = 2,
    scale: int = 186,
) -> dict[str, Any]:
    return {
        "name": name,
        "event_id": int(eid),
        "npc_id": int(npc_id),
        "pos": pos,
        "size": (CELL, CELL),
        "dir": facing,
        "visible": visible,
        "scale": scale,
        "layer": layer,
    }


def _walk(
    name: str,
    eid: int,
    image_id: int,
    pos: tuple[int, int],
    facing: str = "down",
    *,
    visible: bool = True,
    layer: int = 2,
    scale: int = 186,
) -> dict[str, Any]:
    return {
        "name": name,
        "event_id": int(eid),
        "image_id": int(image_id),
        "image_x": 0,
        "image_y": 0,
        "size": (CELL, CELL),
        "pos": pos,
        "dir": facing,
        "visible": visible,
        "scale": scale,
        "layer": layer,
        "allow_dir_row": True,
    }


def _obj(
    name: str,
    eid: int,
    image_id: int,
    pos: tuple[int, int],
    row_col: tuple[int, int],
    *,
    visible: bool = True,
    layer: int = 2,
    scale: int = 186,
) -> dict[str, Any]:
    row, col = row_col
    return {
        "name": name,
        "event_id": int(eid),
        "image_id": int(image_id),
        "image_x": int(col * CELL),
        "image_y": int(row * CELL),
        "size": (CELL, CELL),
        "pos": pos,
        "dir": "down",  # Gate 1 invariant: EVENT_TYPE_OBJECT dir MUST be 0 ("down")
        "visible": visible,
        "scale": scale,
        "layer": layer,
        "allow_dir_row": False,
    }


def _move_map(map_id: int, tx: int, ty: int, facing: int = ebc.DIR_DOWN) -> dict[str, Any]:
    return {"raw_cmd": {"op": "move_map", "map_id": int(map_id), "x": int(tx), "y": int(ty), "dir": int(facing)}}


def _set_switch(switch_id: int, enable: int) -> dict[str, Any]:
    return {"raw_cmd": {"op": "set_switch", "switch_id": int(switch_id), "enable": int(enable)}}


def _bmb(
    group: str,
    effect_id: int,
    name: str,
    x: int,
    y: int,
    *,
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


def _load_711_dialogues() -> tuple[dict[str, list[dict[str, Any]]], dict[str, dict[int, str]]]:
    data = json.loads(DLG_JSON.read_text(encoding="utf-8"))
    by_scene: dict[str, list[dict[str, Any]]] = {}
    tellers_by_scene: dict[str, dict[int, str]] = {}
    for sc in data["scenes"]:
        sid = str(sc["scene_id"])
        raw_dls = sc.get("dialogue") or sc.get("dialogues") or []
        by_scene[sid] = raw_dls
        raw_t = sc.get("event_teller") or {}
        tellers_by_scene[sid] = {
            int(k): str(v.get("ko") or v.get("jp") or "???")
            for k, v in raw_t.items()
        }
    return by_scene, tellers_by_scene


def _say(dls: list[dict[str, Any]], idx: int, gap_after: int | None = None) -> list[dict[str, Any]]:
    d = dls[idx]
    row_id = int(d["row_id"])
    txt = str(d["ko_event_text"])
    if gap_after is None:
        if idx + 1 < len(dls):
            dt = float(dls[idx + 1]["t_start"]) - float(d["t_end"])
            gap = max(2, min(20, int(round(dt * 18.0)))) if dt > 0.08 else 2
        else:
            gap = 4
    else:
        gap = int(gap_after)
    steps: list[dict[str, Any]] = [{"say": txt, "text_id": row_id}]
    if gap > 0:
        steps.append({"wait": gap})
    return steps


def _say_range(dls: list[dict[str, Any]], start_idx: int, end_idx_excl: int, last_gap: int = 4) -> list[dict[str, Any]]:
    out: list[dict[str, Any]] = []
    for i in range(start_idx, end_idx_excl):
        out.extend(_say(dls, i, gap_after=(last_gap if i == end_idx_excl - 1 else None)))
    return out


# ---------------------------------------------------------------------------
# Custom Lossless 58x58 Sprite Atlases (prefix c711p_, 0 zero-alpha cells)
# ---------------------------------------------------------------------------

def _png_bytes(im: Image.Image) -> bytes:
    buf = io.BytesIO()
    im.save(buf, format="PNG", optimize=True)
    return buf.getvalue()


def _extract_mc_image(mc_cpk: Any, idx_map: dict[str, int], fname: str) -> Image.Image:
    return Image.open(io.BytesIO(mc_cpk.file_bytes(idx_map[fname]))).convert("RGBA")


def _crop_cell(im: Image.Image, row: int, col: int, cell: int = CELL) -> Image.Image:
    return im.crop((col * cell, row * cell, (col + 1) * cell, (row + 1) * cell))


def _build_run_sheet(
    src: Image.Image,
    running: Image.Image,
    down_row: int,
    up_row: int,
    horiz_row: int,
    *,
    horiz_faces_right: bool = False,
) -> bytes:
    # Keep the established idle poses, including their horizontal orientation.
    # pc*.png animates gestures, not feet. The matching run occupies rows 8..11.
    out = Image.new("RGBA", (CELL * 6, CELL * 4))
    side = _crop_cell(src, horiz_row, 0)
    left, right = (ImageOps.mirror(side), side) if horiz_faces_right else (side, ImageOps.mirror(side))
    idle = (_crop_cell(src, down_row, 0), _crop_cell(src, up_row, 0), left, right)
    for row, pose in enumerate(idle):
        out.paste(pose, (0, row * CELL))
        for col in range(1, 6):
            cell = _crop_cell(running, 8 + row, col, 64).crop((3, 3, 61, 61))
            if not cell.getbbox():
                raise ValueError(f"Empty run cell row={row} col={col}")
            out.paste(cell, (col * CELL, row * CELL))
    return _png_bytes(out)


def _build_pose_atlas(
    rain_src: Image.Image,
    fina_src: Image.Image,
    dfina_src: Image.Image,
    obj_src: Image.Image,
) -> bytes:
    """4x4 (232x232) pose & prop atlas, every single 58x58 cell non-empty."""
    out = Image.new("RGBA", (CELL * 4, CELL * 4), (0, 0, 0, 0))
    layout = [
        [(rain_src, 3, 0), (rain_src, 3, 1), (rain_src, 4, 0), (rain_src, 4, 1)],      # row 0: Rain sword drawn
        [(rain_src, 25, 0), (rain_src, 25, 1), (rain_src, 25, 2), (rain_src, 25, 3)], # row 1: Rain nod/thinking
        [(fina_src, 14, 0), (fina_src, 14, 1), (fina_src, 14, 2), (fina_src, 14, 3)], # row 2: Fina kneeling/react
        [(obj_src, 1, 1), (obj_src, 1, 7), (dfina_src, 6, 1), (dfina_src, 7, 0)],     # row 3: Chest + DFina poses
    ]
    for ry, row_specs in enumerate(layout):
        for cx, (src, sr, sc) in enumerate(row_specs):
            cell_img = _crop_cell(src, sr, sc)
            if np.array(cell_img)[:, :, 3].max() == 0:
                raise ValueError(f"Empty cell in c711p_pose at ({ry},{cx}) from sr={sr} sc={sc}")
            out.paste(cell_img, (cx * CELL, ry * CELL))
    return _png_bytes(out)


def build_custom_sprites() -> dict[str, bytes]:
    mc = cpk_mod.load(str(JP_PACK / "map_common.cpk"))
    idx_map = {fi.filename: i for i, fi in enumerate(mc.file_infos())}
    rain_src = _extract_mc_image(mc, idx_map, "pc100000101.png")
    lass_src = _extract_mc_image(mc, idx_map, "pc100000201.png")
    fina_src = _extract_mc_image(mc, idx_map, "pc100000301.png")
    dfina_src = _extract_mc_image(mc, idx_map, "npc100000311.png")
    obj_src = _extract_mc_image(mc, idx_map, "map_obj_basic.png")

    assets = {
        SPRITE_RAIN: _build_run_sheet(rain_src, _extract_mc_image(mc, idx_map, "map_character1.png"), down_row=2, up_row=3, horiz_row=12, horiz_faces_right=False),
        SPRITE_LASS: _build_run_sheet(lass_src, _extract_mc_image(mc, idx_map, "map_character2.png"), down_row=4, up_row=6, horiz_row=10, horiz_faces_right=True),
        SPRITE_FINA: _build_run_sheet(fina_src, _extract_mc_image(mc, idx_map, "map_character3.png"), down_row=4, up_row=5, horiz_row=6, horiz_faces_right=True),
        SPRITE_POSE: _build_pose_atlas(rain_src, fina_src, dfina_src, obj_src),
    }
    for name in assets:
        assert name.startswith("c711p_") and len(name) <= 15, f"bad sprite name {name}"
    return assets


# ---------------------------------------------------------------------------
# Multi-chunk Merger (switch-gated revisits + deduplicated actors per submap)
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
        if ch.get("switches") is not None:
            director["pages"][0]["switches"] = [
                {"switch_id": int(sw_id), "enable": int(sw_en)}
                for sw_id, sw_en in ch["switches"]
            ]
        elif ch.get("switch") is not None:
            sw_id, sw_en = ch["switch"]
            director["pages"][0]["switches"] = [{"switch_id": int(sw_id), "enable": int(sw_en)}]
        if ch.get("strip_end_scene", False):
            director["pages"][0]["script"] = [c for c in director["pages"][0]["script"] if c["op"] != "end_scene"]
        if ch.get("memory"):
            memory_effect(director["pages"][0]["script"])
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
            "height": m["height"],
            "events": dirs + acts,
        })

    all_lines: list[str] = []
    for _, txt_b, _, _ in compiled:
        all_lines.extend(ln for ln in txt_b.decode("utf-8").split("\r\n") if ln)

    # Gate 1 invariant: EVENT_TYPE_OBJECT pages[0].dir MUST be 0 (initial facing is set via actor_dir before fade-in)
    for m in merged_maps:
        for ev in m["events"]:
            if int(ev.get("event_type", -1)) == ebc.EVENT_TYPE_OBJECT:
                for pg in ev.get("pages") or []:
                    if "image_id" in pg:
                        pg["dir"] = ebc.DIR_DOWN

    _PARTY_TELLERS = {
        100000: "레인",
        100001: "라스웰",
        100002: "피나",
        100003: "니콜",
        100004: "리드",
        100005: "사쿠라",
        100006: "제이크",
    }
    used_names = {int(m) for ln in all_lines for m in re.findall(r"<name=(\d+)>", ln)}
    merged_tellers = dict(tellers)
    for tid in sorted(used_names):
        if tid in _PARTY_TELLERS and tid not in merged_tellers:
            merged_tellers[tid] = _PARTY_TELLERS[tid]
    ev_text = ("\r\n".join(all_lines) + "\r\n").encode("utf-8") if all_lines else b"\r\n"
    ev_teller = ebc.format_event_teller(merged_tellers) if merged_tellers else b"\r\n"
    enable_walk_cycles(merged_maps, extra_resources, {SPRITE_RAIN, SPRITE_LASS, SPRITE_FINA}, ticks=5)
    return {
        "version": ebc.DEFAULT_VERSION,
        "start_map": start_map,
        "start_x": start_x,
        "start_y": start_y,
        "start_dir": start_dir,
        "extra_resources": extra_resources,
        "maps": merged_maps,
        "event_text": ev_text,
        "event_teller": ev_teller,
        "extra_files": extra_files,
    }


# ---------------------------------------------------------------------------
# Scene 1: 397110101 (Stage 1, base map 29711900.cpk, 38 dialogues)
# ---------------------------------------------------------------------------

def build_397110101(dlgs: list[dict[str, Any]], tellers: dict[int, str], assets: dict[str, bytes]) -> dict[str, Any]:
    extra_res = [
        {"id": RES_RAIN_WALK, "name": SPRITE_RAIN},
        {"id": RES_LASS_WALK, "name": SPRITE_LASS},
        {"id": RES_FINA_WALK, "name": SPRITE_FINA},
        {"id": RES_POSE_ATLAS, "name": SPRITE_POSE},
    ]
    extra_files = {k: assets[k] for k in (SPRITE_RAIN, SPRITE_LASS, SPRITE_FINA, SPRITE_POSE)}

    # All camera and sprite anchors below are native world coordinates.
    # sm00/01/02/03 use stock 711010100 maps 8/7/7/38, without atlas padding.
    if dict((i, (w, h)) for i, w, h in ebc.load_submaps_from_map_cpk(MAP_297119_CPK)) != {
        0: (53, 53), 1: (56, 56), 2: (56, 56), 3: (60, 50)
    }:
        raise ValueError("Rebuild the 711 native map before compiling 397110101")

    # --- Chunk 0: sm00, dial 0..9 (210001..210010) ---
    # Also spawns revisit actor rain_re/lass_re/fina_re with default_visible=False so revisit sw0=1 works cleanly
    spec0 = {
        "version": ebc.DEFAULT_VERSION,
        "map_id": 0,
        "base_map_cpk": MAP_297119_CPK,
        "start_tile": (37, 25),
        "start_dir": "down",
        "camera": {"pos": (2175, 1484)},
        "bgm": BGM_DESERTED,
        "bgm_fade": 15,
        "fade_in": {"rgb": (0, 0, 0), "speed": 3, "layer": 3, "hold": 14},
        "fade_out": False,
        "letterbox": True,
        "actors": [
            _walk("rain", 200001, RES_RAIN_WALK, _p58(2233, 1276), "down", visible=True),
            _walk("lass", 200002, RES_LASS_WALK, _p58(2233, 1160), "down", visible=True),
            _walk("fina", 200003, RES_FINA_WALK, _p58(2291, 1218), "down", visible=True),
            _obj("rain_sword", 200004, RES_POSE_ATLAS, _p58(2175, 1392), (0, 0), visible=False),
            # Hidden revisit actors (activated by Chunk 2 when SW_101_SM00_V2 == 1)
            _walk("rain2", 200011, RES_RAIN_WALK, _p58(2175, 1392), "left", visible=False),
            _walk("lass2", 200012, RES_LASS_WALK, _p58(2233, 1276), "down", visible=False),
            _walk("fina2", 200013, RES_FINA_WALK, _p58(2291, 1392), "down", visible=False),
        ],
        "steps": [
            # JP 1.9–3.4 s: all three walk south. Rain steps left as Fina catches up.
            {"move": "lass", "to_pos": _p58(2233, 1276), "speed": 20, "sync": False},
            {"move": "fina", "to_pos": _p58(2291, 1392), "speed": 20, "sync": False},
            {"move": "rain", "to_pos": _p58(2233, 1392), "speed": 20, "sync": False},
            {"wait": 58},
            {"move": "rain", "to_pos": _p58(2175, 1392), "speed": 20},
            {"dir": "fina", "facing": "left"},
            {"wait": 3},
            *_say(dlgs, 0),
            # JP 7.17–11.11 s: Rain looks ahead, left, then ahead again.
            *_say(dlgs, 1, gap_after=9),
            {"emote": "rain", "kind": "exclamation", "frames": 74, "offset_x": 0, "offset_y": -10, "sync": False},
            {"wait": 114},
            {"dir": "rain", "facing": "down"},
            {"wait": 40},
            {"dir": "rain", "facing": "left"},
            {"wait": 42},
            {"dir": "rain", "facing": "down"},
            {"wait": 38},
            *_say(dlgs, 2, gap_after=30),
            {"dir": "lass", "facing": "left"},
            {"wait": 34},
            *_say(dlgs, 3, gap_after=40),
            {"swap_pose": ("rain", "rain_sword")},
            {"wait": 42},
            {"dir": "lass", "facing": "down"},
            *_say_range(dlgs, 4, 8, last_gap=40),
            {"swap_pose": ("rain_sword", "rain")},
            {"dir": "rain", "facing": "left"},
            {"wait": 42},
            *_say_range(dlgs, 8, 10, last_gap=8),
            {"dir": "fina", "facing": "down"},
            {"letterbox": False},
            {"fade": "out", "rgb": (0, 0, 0), "speed": 1, "layer": 3, "hold": 6, "sync": False},
            {"wait": 91},
            _move_map(2, 50, 34),
        ],
    }

    # --- Chunk 1: sm02 (56x56), Dark Fina silhouette in portal ---
    spec1 = {
        "version": ebc.DEFAULT_VERSION,
        "map_id": 2,
        "base_map_cpk": MAP_297119_CPK,
        "start_tile": (50, 34),
        "camera": {"pos": (2900, 2035)},
        "fade_in": {"rgb": (0, 0, 0), "speed": 1, "layer": 3, "hold": 0},
        "fade_out": False,
        "letterbox": False,
        "actors": [
            _npc("dfina", 200001, NPC_DFINA, _p58(2958, 1770), "up", visible=True),
            _walk("rain_return", 200011, RES_RAIN_WALK, _p58(2940, 2020), "up", visible=False),
        ],
        "steps": [
            {"wait": 10},
            # JP 32.8–34.7 s: she walks away into the light.
            {"move": "dfina", "to_pos": _p58(2958, 1654), "speed": 11, "face_dir": False},
            {"wait": 4},
            {"fade": "out", "rgb": (0, 0, 0), "speed": 1, "layer": 3, "hold": 0, "sync": False},
            {"wait": 68},
            _set_switch(SW_101_SM00_V2, 1),
            _move_map(0, 37, 25),
        ],
    }

    # --- Chunk 2: sm00 revisit (dial 10..12: 210011..210013) ---
    spec2 = {
        "version": ebc.DEFAULT_VERSION,
        "map_id": 0,
        "base_map_cpk": MAP_297119_CPK,
        "start_tile": (37, 25),
        "camera": {"pos": (2175, 1484)},
        "fade_in": False,
        "fade_out": False,
        "letterbox": True,
        "actors": [
            _walk("rain", 200001, RES_RAIN_WALK, _p58(2175, 1392), "left", visible=True),
            _walk("lass", 200002, RES_LASS_WALK, _p58(2233, 1276), "down", visible=True),
            _walk("fina", 200003, RES_FINA_WALK, _p58(2291, 1392), "left", visible=True),
            _obj("rain_sword", 200004, RES_POSE_ATLAS, _p58(2175, 1392), (0, 0), visible=False),
            _walk("rain2", 200011, RES_RAIN_WALK, _p58(2175, 1392), "left", visible=False),
            _walk("lass2", 200012, RES_LASS_WALK, _p58(2233, 1276), "down", visible=False),
            _walk("fina2", 200013, RES_FINA_WALK, _p58(2291, 1392), "down", visible=False),
        ],
        "steps": [
            {"parallel": [
                {"hide": "rain"},
                {"hide": "lass"},
                {"hide": "fina"},
                {"hide": "rain_sword"},
                {"show": "rain2"},
                {"show": "lass2"},
                {"show": "fina2"},
            ]},
            {"fade": "in", "rgb": (0, 0, 0), "speed": 1, "layer": 3, "hold": 0, "sync": False},
            {"wait": 88},
            *_say(dlgs, 10, gap_after=39),
            {"move": "fina2", "to_pos": _p58(2291, 1450), "speed": 38, "face_dir": False},
            {"dir": "rain2", "facing": "right"},
            {"wait": 37},
            {"dir": "lass2", "facing": "left"},
            {"wait": 42},
            *_say_range(dlgs, 11, 13, last_gap=44),
            {"bgm": BGM_MAIDEN, "fade": 15},
            {"letterbox": False},
            {"flash": (255, 255, 255), "speed": 10, "count": 1},
            {"fade": "out", "rgb": (255, 255, 255), "speed": 4, "layer": 3, "hold": 10},
            _move_map(3, 27, 24),
        ],
    }

    # The three four-tile pans end at 46.35, 56.26 and 76.24 s.
    # The source video puts text at the top. The local client uses a tall
    # bottom panel, so keep the lower actor's feet above it throughout.
    spec3 = {
        "version": ebc.DEFAULT_VERSION,
        "map_id": 3,
        "base_map_cpk": MAP_297119_CPK,
        "start_tile": (27, 24),
        "camera": {"pos": (1566, 1440)},
        "fade_in": {"rgb": (255, 255, 255), "speed": 4, "layer": 3, "hold": 10},
        "fade_out": False,
        "letterbox": True,
        "actors": [
            _npc("woman_cheer", 200001, NPC_WOMAN_CHEER, _p58(1334, 1189), "down"),
            _npc("woman_gentle", 200002, NPC_WOMAN_GENTLE, _p58(1334, 1276), "up"),
            _npc("elle", 200003, NPC_ELLE, _p58(870, 2088), "up"),
            _npc("luka", 200004, NPC_LUKA, _p58(870, 1510), "up"),
        ],
        "steps": [
            {"camera": {"to_pos": (1334, 1440), "speed": 22}},
            *_say_range(dlgs, 13, 15, last_gap=82),
            *_say(dlgs, 15, gap_after=4),
            {"dir": "woman_cheer", "facing": "right"},
            {"camera": {"to_pos": (1102, 1440), "speed": 20}},
            *_say(dlgs, 16, gap_after=2),
            {"emote": "luka", "kind": "exclamation", "frames": 62, "offset_x": 0, "offset_y": -10, "sync": False},
            {"wait": 80},
            {"dir": "luka", "facing": "right"},
            {"wait": 36},
            {"dir": "luka", "facing": "left", "sync": True},
            {"wait": 30},
            *_say(dlgs, 17, gap_after=82),
            *_say_range(dlgs, 18, 20, last_gap=46),
            *_say(dlgs, 20, gap_after=166),
            {"parallel": [
                {"camera": {"to_pos": (870, 1440), "speed": 20}},
                {"move": "luka", "to_pos": _p58(870, 1278), "speed": 20},
            ]},
            {"wait": 32},
            {"dir": "luka", "facing": "right"},
            {"wait": 62},
            {"emote": "luka", "kind": "silence", "frames": 112, "offset_x": 0, "offset_y": -10, "sync": False},
            {"wait": 132},
            # Luka looks down while Elle is still crossing the bridge (82.4 s).
            {"move": "elle", "to_pos": _p58(870, 1510), "speed": 25, "sync": False},
            {"wait": 143},
            {"dir": "luka", "facing": "down", "sync": True},
            {"wait": 46},
            *_say(dlgs, 21, gap_after=32),
            {"move": "luka", "to_pos": _p58(870, 1220), "speed": 32},
            {"wait": 36},
            # JP 91.6 s: Luka turns in the existing memory border, without a flash.
            *_say(dlgs, 22, gap_after=42),
            {"dir": "luka", "facing": "down", "sync": True},
            {"wait": 40},
            *_say_range(dlgs, 23, 28, last_gap=44),
            {"dir": "luka", "facing": "left"},
            {"wait": 44},
            *_say(dlgs, 28, gap_after=60),
            {"dir": "luka", "facing": "down"},
            {"wait": 60},
            {"parallel": [
                {"camera": {"to_pos": (870, 1556), "speed": 20}},
                {"move": "luka", "to_pos": _p58(870, 1336), "speed": 20},
            ]},
            {"wait": 64},
            *_say(dlgs, 29, gap_after=64),
            *_say(dlgs, 30, gap_after=14),
            {"bgm": BGM_DESERTED, "fade": 15},
            {"letterbox": False},
            {"fade": "out", "rgb": (255, 255, 255), "speed": 1, "layer": 3, "hold": 16, "sync": False},
            {"wait": 102},
            _move_map(1, 18, 14),
        ],
    }

    # --- Chunk 4: sm01 (56x56), dial 31..33 (210032..210034) ---
    spec4 = {
        "version": ebc.DEFAULT_VERSION,
        "map_id": 1,
        "base_map_cpk": MAP_297119_CPK,
        "start_tile": (18, 14),
        "camera": {"pos": (1073, 845)},
        "fade_in": {"rgb": (255, 255, 255), "speed": 1, "layer": 3, "hold": 0},
        "fade_out": False,
        "letterbox": True,
        "actors": [
            _walk("rain", 200001, RES_RAIN_WALK, _p58(1073, 754), "left", visible=True),
            _walk("lass", 200002, RES_LASS_WALK, _p58(957, 754), "right", visible=True),
            _walk("fina", 200003, RES_FINA_WALK, _p58(1015, 638), "down", visible=True),
        ],
        "steps": [
            {"wait": 72},
            *_say_range(dlgs, 31, 34, last_gap=14),
            {"letterbox": False},
            {"fade": "out", "rgb": (0, 0, 0), "speed": 2, "layer": 3, "hold": 10, "sync": False},
            {"wait": 65},
            _set_switch(SW_101_SM02_V2, 1),
            _move_map(2, 50, 36),
        ],
    }

    # --- Chunk 5: sm02 revisit (dial 34..37: 210035..210038) ---
    spec5 = {
        "version": ebc.DEFAULT_VERSION,
        "map_id": 2,
        "base_map_cpk": MAP_297119_CPK,
        "start_tile": (50, 36),
        "camera": {"pos": (2928, 2123)},
        "fade_in": False,
        "fade_out": {"rgb": (0, 0, 0), "speed": 2, "layer": 3, "hold": 30},
        "letterbox": True,
        "actors": [
            _npc("dfina", 200001, NPC_DFINA, _p58(2958, 1770), "up", visible=True),
            _walk("rain_return", 200011, RES_RAIN_WALK, _p58(2940, 2020), "up", visible=False),
        ],
        "steps": [
            {"teleport": "rain_return", "to_pos": _p58(2931, 2125)},
            {"parallel": [
                {"hide": "dfina"},
                {"show": "rain_return"},
            ]},
            {"fade": "in", "rgb": (0, 0, 0), "speed": 3, "layer": 3, "hold": 4, "sync": False},
            {"move": "rain_return", "to_pos": _p58(2931, 2038), "speed": 20},
            {"wait": 2},
            # JP 125.9–128.6 s: he checks both sides of the entrance.
            *_say(dlgs, 34, gap_after=18),
            {"dir": "rain_return", "facing": "left"},
            {"wait": 56},
            {"dir": "rain_return", "facing": "right"},
            {"wait": 36},
            {"dir": "rain_return", "facing": "left"},
            {"wait": 39},
            {"dir": "rain_return", "facing": "up"},
            {"wait": 18},
            *_say_range(dlgs, 35, 38, last_gap=18),
            {"letterbox": False},
            {"bgm_fadeout": 60},
            _set_switch(SW_101_SM00_V2, 0),
            _set_switch(SW_101_SM02_V2, 0),
        ],
    }

    return merge_chunk_specs(
        [
            {"spec": spec0, "director_eid": 200000, "switches": [(SW_101_SM00_V2, 0)], "strip_end_scene": True},
            {"spec": spec1, "director_eid": 200100, "switches": [(SW_101_SM02_V2, 0)], "strip_end_scene": True},
            {"spec": spec2, "director_eid": 200200, "switches": [(SW_101_SM00_V2, 1)], "strip_end_scene": True},
            {"spec": spec3, "director_eid": 200300, "strip_end_scene": True, "memory": True},
            {"spec": spec4, "director_eid": 200400, "strip_end_scene": True},
            {"spec": spec5, "director_eid": 200500, "switches": [(SW_101_SM02_V2, 1)], "strip_end_scene": False},
        ],
        extra_res,
        extra_files,
        tellers,
    )


# ---------------------------------------------------------------------------
# Scene 2: 397110201 (Stage 2, base map 711010100.cpk, 31 dialogues)
# ---------------------------------------------------------------------------

def build_397110201(dlgs: list[dict[str, Any]], tellers: dict[int, str], assets: dict[str, bytes]) -> dict[str, Any]:
    extra_res = [
        {"id": RES_RAIN_WALK, "name": SPRITE_RAIN},
        {"id": RES_LASS_WALK, "name": SPRITE_LASS},
        {"id": RES_FINA_WALK, "name": SPRITE_FINA},
    ]
    extra_files = {k: assets[k] for k in (SPRITE_RAIN, SPRITE_LASS, SPRITE_FINA)}

    # The camera is already at the south edge. Place the group one tile
    # north and clear of the right-hand root to keep Fina above the text.
    forest_party = [
        _walk("rain", 200001, RES_RAIN_WALK, _p58(470, 3012), "up", visible=True),
        _walk("lass", 200002, RES_LASS_WALK, _p58(588, 3012), "up", visible=True),
        _walk("fina", 200003, RES_FINA_WALK, _p58(531, 3079), "up", visible=True),
    ]
    # --- Chunk 0: sm14 (50x60 = 2900x3480), dial 0..2 (210001..210003) ---
    spec0 = {
        "version": ebc.DEFAULT_VERSION,
        "map_id": 14,
        "base_map_cpk": MAP_7110101_CPK,
        "start_tile": (9, 50),
        "camera": {"pos": (531, 2899)},
        "bgm": BGM_VILLAGE,
        "bgm_fade": 15,
        "fade_in": {"rgb": (255, 255, 255), "speed": 1, "layer": 3, "hold": 0},
        "fade_out": False,
        "letterbox": True,
        "actors": [
            *forest_party,
            # Hidden revisit actors on sm14
            _walk("rain2", 200011, RES_RAIN_WALK, _p58(319, 1160), "down", visible=False),
            _walk("lass2", 200012, RES_LASS_WALK, _p58(377, 1218), "left", visible=False),
            _walk("fina2", 200013, RES_FINA_WALK, _p58(261, 1218), "right", visible=False),
        ],
        "steps": [
            # JP 134.7–135.6 s: approach together before turning to speak.
            {"parallel": [
                {"move": "rain", "to_pos": _p58(470, 2896), "speed": 20},
                {"move": "lass", "to_pos": _p58(588, 2896), "speed": 20},
                {"move": "fina", "to_pos": _p58(531, 2963), "speed": 20},
            ]},
            {"parallel": [
                {"dir": "rain", "facing": "right"},
                {"dir": "lass", "facing": "left"},
                {"dir": "fina", "facing": "left"},
            ]},
            {"wait": 39},
            {"dir": "fina", "facing": "right"},
            *_say(dlgs, 0, gap_after=2),
            {"dir": "fina", "facing": "up"},
            *_say_range(dlgs, 1, 3, last_gap=8),
            {"camera": {"to_pos": (380, 2900), "speed": 48}},
            {"letterbox": False},
            {"fade": "out", "rgb": (255, 255, 255), "speed": 4, "layer": 3, "hold": 10},
            _move_map(39, 7, 20),
        ],
    }

    # --- Chunk 1: sm39 (15x38 = 870x2204), dial 3..21 (210004..210022) ---
    spec1 = {
        "version": ebc.DEFAULT_VERSION,
        "map_id": 39,
        "base_map_cpk": MAP_7110101_CPK,
        "start_tile": (7, 20),
        "camera": {"pos": (433, 1212)},
        "fade_in": {"rgb": (255, 255, 255), "speed": 4, "layer": 3, "hold": 12},
        "fade_out": False,
        "letterbox": True,
        "actors": [
            _npc("elle", 200001, NPC_ELLE, _p58(485, 1085), "left", visible=True),
            _npc("luka", 200002, NPC_LUKA, _p58(365, 1025), "down", visible=True),
        ],
        "steps": [
            {"wait": 25},
            *_say_range(dlgs, 3, 6, last_gap=6),
            {"emote": "elle", "kind": "silence", "frames": 112, "offset_x": 0, "offset_y": -10, "sync": False},
            {"wait": 116},
            {"dir": "elle", "facing": "left"},
            {"wait": 44},
            *_say_range(dlgs, 6, 10, last_gap=6),
            {"parallel": [
                {"camera": {"to_pos": (404, 1328), "speed": 14}},
                {"move": "elle", "to_pos": _p58(377, 1344), "speed": 35},
                {"dir": "luka", "facing": "down"},
            ]},
            {"dir": "elle", "facing": "down", "sync": True},
            *_say(dlgs, 10),
            *_say(dlgs, 11, gap_after=6),
            # JP 172.34s: Luka is still moving when line 13 opens. Keep facing down.
            {"move": "luka", "to_pos": _p58(378, 1166), "speed": 12, "face_dir": False, "sync": False},
            *_say_range(dlgs, 12, 14, last_gap=44),
            {"dir": "elle", "facing": "up"},
            {"bgm": BGM_BONDS, "fade": 15},
            {"wait": 62},
            *_say_range(dlgs, 14, 19, last_gap=42),
            *_say(dlgs, 19, gap_after=6),
            {"move": "elle", "to_pos": _p58(434, 1344), "speed": 20},
            # Luka turns as Elle passes her at 197.1 s, before he goes offscreen.
            {"move": "elle", "to_pos": _p58(434, 700), "speed": 30, "sync": False},
            {"wait": 75},
            {"dir": "luka", "facing": "up", "sync": True},
            {"hide": "elle", "sync": True},
            {"wait": 60},
            *_say_range(dlgs, 20, 22, last_gap=12),
            {"bgm": BGM_DESERTED, "fade": 12},
            {"letterbox": False},
            # A continuous white dissolve at 205.6–208.7 s, with no double flash.
            {"fade": "out", "rgb": (255, 255, 255), "speed": 1, "layer": 3, "hold": 6, "sync": False},
            {"wait": 90},
            _set_switch(SW_201_SM14_V2, 1),
            _move_map(14, 6, 23),
        ],
    }

    # --- Chunk 2: sm14 revisit (50x60), dial 22..27 (210023..210028) ---
    spec2 = {
        "version": ebc.DEFAULT_VERSION,
        "map_id": 14,
        "base_map_cpk": MAP_7110101_CPK,
        "start_tile": (6, 23),
        "camera": {"pos": (319, 1350)},
        "fade_in": False,
        "fade_out": False,
        "letterbox": True,
        "actors": [
            *forest_party,
            _walk("rain2", 200011, RES_RAIN_WALK, _p58(319, 1160), "down", visible=False),
            _walk("lass2", 200012, RES_LASS_WALK, _p58(377, 1218), "left", visible=False),
            _walk("fina2", 200013, RES_FINA_WALK, _p58(261, 1218), "right", visible=False),
        ],
        "steps": [
            {"parallel": [
                {"hide": "rain"},
                {"hide": "lass"},
                {"hide": "fina"},
                {"show": "rain2"},
                {"show": "lass2"},
                {"show": "fina2"},
            ]},
            {"fade": "in", "rgb": (255, 255, 255), "speed": 1, "layer": 3, "hold": 0},
            {"wait": 72},
            *_say_range(dlgs, 22, 24, last_gap=37),
            # JP 214.15–215.93 s. The party reappears east of the marsh.
            *_dark_cut((2290, 553), [
                ("rain2", 2465, 319, "left"),
                ("lass2", 2378, 290, "right"),
                ("fina2", 2349, 348, "right"),
            ], fade_speed=1, hold=14, dark_frames=90),
            {"wait": 8},
            *_say_range(dlgs, 24, 28, last_gap=3),
            {"letterbox": False},
            {"fade": "out", "rgb": (0, 0, 0), "speed": 4, "layer": 3, "hold": 0, "sync": False},
            {"wait": 28},
            _move_map(9, 13, 15),
        ],
    }

    # --- Chunk 3: sm09 (32x32 = 1856x1856), dial 28..30 (210029..210031) ---
    spec3 = {
        "version": ebc.DEFAULT_VERSION,
        "map_id": 9,
        "base_map_cpk": MAP_7110101_CPK,
        "start_tile": (13, 15),
        "camera": {"pos": (783, 881)},
        "fade_in": {"rgb": (255, 255, 255), "speed": 1, "layer": 3, "hold": 0},
        "fade_out": {"rgb": (0, 0, 0), "speed": 2, "layer": 3, "hold": 30},
        "letterbox": True,
        "actors": [
            _walk("rain", 200001, RES_RAIN_WALK, _p58(772, 810), "up", visible=True),
            _walk("lass", 200002, RES_LASS_WALK, _p58(890, 870), "up", visible=True),
            _walk("fina", 200003, RES_FINA_WALK, _p58(890, 745), "down", visible=True),
        ],
        "steps": [
            {"dir": "rain", "facing": "left"},
            {"dir": "lass", "facing": "left"},
            {"wait": 59},
            {"dir": "rain", "facing": "right"},
            {"wait": 19},
            *_say(dlgs, 28, gap_after=46),
            {"dir": "fina", "facing": "left"},
            {"wait": 42},
            *_say_range(dlgs, 29, 31, last_gap=41),
            # JP 233.1–234.2 s: Rain turns as the others regroup and move left.
            {"dir": "rain", "facing": "left"},
            {"parallel": [
                {"move": "lass", "to_pos": _p58(890, 821), "speed": 21},
                {"move": "fina", "to_pos": _p58(898, 821), "speed": 28},
            ]},
            {"parallel": [
                {"move": "lass", "to_pos": _p58(822, 821), "speed": 21},
                {"move": "fina", "to_pos": _p58(830, 821), "speed": 21},
            ]},
            {"letterbox": False},
            {"bgm_fadeout": 60},
            _set_switch(SW_201_SM14_V2, 0),
        ],
    }

    return merge_chunk_specs(
        [
            {"spec": spec0, "director_eid": 200000, "switches": [(SW_201_SM14_V2, 0)], "strip_end_scene": True},
            {"spec": spec1, "director_eid": 200100, "strip_end_scene": True},
            {"spec": spec2, "director_eid": 200200, "switches": [(SW_201_SM14_V2, 1)], "strip_end_scene": True},
            {"spec": spec3, "director_eid": 200300, "strip_end_scene": False},
        ],
        extra_res,
        extra_files,
        tellers,
    )


# ---------------------------------------------------------------------------
# Scene 3: 397110301 (Stage 3, base map 711010100.cpk, 20 dialogues)
# ---------------------------------------------------------------------------

def build_397110301(dlgs: list[dict[str, Any]], tellers: dict[int, str], assets: dict[str, bytes]) -> dict[str, Any]:
    extra_res = [
        {"id": RES_RAIN_WALK, "name": SPRITE_RAIN},
        {"id": RES_LASS_WALK, "name": SPRITE_LASS},
        {"id": RES_FINA_WALK, "name": SPRITE_FINA},
        {"id": RES_POSE_ATLAS, "name": SPRITE_POSE},
    ]
    extra_files = {k: assets[k] for k in (SPRITE_RAIN, SPRITE_LASS, SPRITE_FINA, SPRITE_POSE)}

    def deck_turn(start: int, end: int, actor: str, facing: str) -> list[dict[str, Any]]:
        # The turn falls halfway through each 1.4 s pause, ahead of the next line.
        return [
            *_say_range(dlgs, start, end, last_gap=42),
            {"dir": actor, "facing": facing},
            {"wait": 40},
        ]

    # --- Chunk 0: sm18 (32x32 = 1856x1856), dial 0..15 (210001..210016) ---
    spec0 = {
        "version": ebc.DEFAULT_VERSION,
        "map_id": 18,
        "base_map_cpk": MAP_7110101_CPK,
        "start_tile": (12, 11),
        "camera": {"pos": (695, 681)},
        "bgm": BGM_NAVI,
        "bgm_fade": 15,
        "fade_in": {"rgb": (255, 255, 255), "speed": 1, "layer": 3, "hold": 0},
        "fade_out": False,
        "letterbox": True,
        "actors": [
            _npc("elle", 200001, NPC_ELLE, _p58(735, 560), "up", visible=True),
            _npc("merc", 200002, NPC_MERCEDES, _p58(320, 808), "right", visible=True),
        ],
        "steps": [
            {"wait": 178},
            {"move": "merc", "to_pos": _p58(664, 808), "speed": 20},
            {"move": "merc", "to_pos": _p58(664, 761), "speed": 18},
            {"wait": 12},
            *deck_turn(0, 1, "elle", "down"),
            *deck_turn(1, 4, "elle", "up"),
            *_say(dlgs, 4, gap_after=34),
            {"emote": "merc", "kind": "silence", "frames": 112, "offset_x": 0, "offset_y": -10, "sync": False},
            {"wait": 134},
            *deck_turn(5, 6, "elle", "down"),
            *_say(dlgs, 6, gap_after=8),
            {"move": "merc", "to_pos": _p58(664, 600), "speed": 18},
            {"dir": "elle", "facing": "left"},
            {"wait": 29},
            {"dir": "merc", "facing": "right"},
            {"wait": 33},
            *deck_turn(7, 8, "merc", "up"),
            *deck_turn(8, 10, "merc", "right"),
            *deck_turn(10, 12, "merc", "up"),
            *deck_turn(12, 14, "merc", "right"),
            *_say_range(dlgs, 14, 16, last_gap=42),
            {"dir": "merc", "facing": "up"},
            {"wait": 46},
            {"bgm": BGM_DESERTED, "fade": 15},
            {"letterbox": False},
            {"fade": "out", "rgb": (255, 255, 255), "speed": 1, "layer": 3, "hold": 6, "sync": False},
            {"wait": 109},
            _move_map(13, 24, 9),
        ],
    }

    # --- Chunk 1: sm13 (65x50 = 3770x2900), dial 16..19 (210017..210020) ---
    spec1 = {
        "version": ebc.DEFAULT_VERSION,
        "map_id": 13,
        "base_map_cpk": MAP_7110101_CPK,
        "start_tile": (24, 9),
        "camera": {"pos": (1420, 553)},
        "fade_in": {"rgb": (255, 255, 255), "speed": 1, "layer": 3, "hold": 0},
        "fade_out": {"rgb": (0, 0, 0), "speed": 2, "layer": 3, "hold": 30},
        "letterbox": True,
        "actors": [
            # JP 303.6 s: the already opened chest occupies one tile, immediately west of Lasswell.
            _obj("chest", 200001, RES_POSE_ATLAS, (1276, 464), (3, 1), scale=100),
            _walk("rain", 200002, RES_RAIN_WALK, _p58(1479, 464), "left", visible=True),
            _walk("lass", 200003, RES_LASS_WALK, _p58(1363, 464), "right", visible=True),
            _walk("fina", 200004, RES_FINA_WALK, _p58(1421, 406), "down", visible=True),
        ],
        "steps": [
            {"wait": 83},
            *_say_range(dlgs, 16, 18, last_gap=26),
            # JP 304.13–304.80 s. Leave the chest on the first ledge.
            *_dark_cut((319, 1928), [
                ("rain", 319, 1856, "left"),
                ("lass", 319, 1740, "left"),
                ("fina", 203, 1798, "left"),
            ], fade_speed=22, hold=16, dark_frames=32),
            {"wait": 5},
            *_say_range(dlgs, 18, 20, last_gap=18),
            {"letterbox": False},
            {"bgm_fadeout": 60},
        ],
    }

    return merge_chunk_specs(
        [
            {"spec": spec0, "director_eid": 200000, "strip_end_scene": True},
            {"spec": spec1, "director_eid": 200000, "strip_end_scene": False},
        ],
        extra_res,
        extra_files,
        tellers,
    )


# ---------------------------------------------------------------------------
# Scene 4: 397110401 (Stage 4, base map 711010100.cpk, 19 dialogues)
# ---------------------------------------------------------------------------

def build_397110401(dlgs: list[dict[str, Any]], tellers: dict[int, str], assets: dict[str, bytes]) -> dict[str, Any]:
    extra_res = [
        {"id": RES_RAIN_WALK, "name": SPRITE_RAIN},
        {"id": RES_LASS_WALK, "name": SPRITE_LASS},
        {"id": RES_FINA_WALK, "name": SPRITE_FINA},
        {"id": RES_POSE_ATLAS, "name": SPRITE_POSE},
    ]
    extra_files = {k: assets[k] for k in (SPRITE_RAIN, SPRITE_LASS, SPRITE_FINA, SPRITE_POSE)}

    # --- Chunk 0: sm19 (27x41 = 1566x2378), dial 0..1 ---
    spec0 = {
        "version": ebc.DEFAULT_VERSION,
        "map_id": 19,
        "base_map_cpk": MAP_7110101_CPK,
        "start_tile": (13, 18),
        "camera": {"pos": (783, 886)},
        "bgm": BGM_DESERTED,
        "bgm_fade": 15,
        "fade_in": False,
        "fade_out": False,
        "letterbox": True,
        "actors": [_walk("rain", 200001, RES_RAIN_WALK, _p58(783, 1020), "down", visible=False)],
        "steps": [
            # JP 309.3–310.8 s: Rain stays centered as the floor scrolls up.
            {"teleport": "rain", "to_pos": _p58(782, 819)},
            {"show": "rain"},
            {"fade": "in", "rgb": (0, 0, 0), "speed": 6, "layer": 3, "hold": 4, "sync": False},
            {"parallel": [
                {"camera": {"to_pos": (783, 1060), "speed": 20}},
                {"move": "rain", "to_pos": _p58(782, 993), "speed": 20},
            ]},
            {"wait": 2},
            *_say(dlgs, 0, gap_after=9),
            {"emote": "rain", "kind": "question", "frames": 76, "offset_x": 0, "offset_y": -10, "sync": False},
            {"wait": 83},
            {"dir": "rain", "facing": "left"},
            {"wait": 35},
            {"dir": "rain", "facing": "right"},
            {"wait": 35},
            {"dir": "rain", "facing": "down"},
            {"wait": 39},
            *_say(dlgs, 1, gap_after=10),
            {"letterbox": False},
            {"fade": "out", "rgb": (0, 0, 0), "speed": 4, "layer": 3, "hold": 10},
            _move_map(20, 35, 18),
        ],
    }

    # --- Chunk 1: sm20 (45x43 = 2610x2494), dial 2..7 ---
    spec1 = {
        "version": ebc.DEFAULT_VERSION,
        "map_id": 20,
        "base_map_cpk": MAP_7110101_CPK,
        "start_tile": (35, 18),
        # Keep the two lower torches and the stair landing visible above the
        # bottom dialogue panel.
        "camera": {"pos": (2058, 1300)},
        "fade_in": {"rgb": (0, 0, 0), "speed": 4, "layer": 3, "hold": 3},
        "fade_out": False,
        "letterbox": True,
        "actors": [
            _walk("rain", 200001, RES_RAIN_WALK, _p58(2059, 981), "up", visible=True),
            _walk("lass", 200002, RES_LASS_WALK, _p58(2059, 981), "up", visible=False),
            _walk("fina", 200003, RES_FINA_WALK, _p58(2059, 981), "up", visible=False),
        ],
        "steps": [
            {"wait": 10},
            *_say_range(dlgs, 2, 3, last_gap=8),
            {"show": "lass"},
            {"show": "fina", "sync": True},
            {"parallel": [
                {"move": "lass", "to_pos": _p58(2006, 929), "speed": 38},
                {"move": "fina", "to_pos": _p58(2113, 929), "speed": 38},
            ]},
            {"parallel": [
                {"dir": "lass", "facing": "up"},
                {"dir": "fina", "facing": "up"},
            ]},
            *_say_range(dlgs, 3, 4, last_gap=8),
            {"dir": "lass", "facing": "right", "sync": False},
            {"dir": "fina", "facing": "left", "sync": True},
            *_say_range(dlgs, 4, 5, last_gap=8),
            {"emote": "fina", "kind": "exclamation", "frames": 76, "offset_x": 0, "offset_y": -10, "sync": False},
            {"wait": 80},
            *_say_range(dlgs, 5, 7, last_gap=6),
            {"emote": "rain", "kind": "gloom", "frames": 78, "offset_x": 0, "offset_y": -10, "sync": False},
            {"wait": 82},
            *_say(dlgs, 7, gap_after=10),
            {"letterbox": False},
            {"fade": "out", "rgb": (0, 0, 0), "speed": 4, "layer": 3, "hold": 10},
            _move_map(29, 12, 19),
        ],
    }

    # --- Chunk 2: sm29 (25x40 = 1450x2320), dial 8..10 ---
    spec2 = {
        "version": ebc.DEFAULT_VERSION,
        "map_id": 29,
        "base_map_cpk": MAP_7110101_CPK,
        "start_tile": (12, 19),
        "camera": {"pos": (725, 1120)},
        "fade_in": {"rgb": (0, 0, 0), "speed": 4, "layer": 3, "hold": 3},
        "fade_out": False,
        "letterbox": True,
        "actors": [
            _walk("rain", 200001, RES_RAIN_WALK, _p58(725, 1055), "up", visible=True),
            _walk("fina", 200003, RES_FINA_WALK, _p58(725, 1055), "up", visible=False),
        ],
        "steps": [
            {"wait": 10},
            *_say_range(dlgs, 8, 9, last_gap=10),
            {"show": "fina", "sync": True},
            {"move": "fina", "to_pos": _p58(725, 961), "speed": 28},
            *_say(dlgs, 9, gap_after=5),
            {"dir": "fina", "facing": "down", "sync": True},
            *_say_range(dlgs, 10, 11, last_gap=10),
            {"letterbox": False},
            {"fade": "out", "rgb": (0, 0, 0), "speed": 4, "layer": 3, "hold": 0, "sync": False},
            {"wait": 20},
            _move_map(30, 15, 17),
        ],
    }

    # --- Chunk 3: sm30 (31x43 = 1798x2494), dial 11..15 + Water Crystal VFX ---
    # JP 337.4–339.5 s: follow Rain first, then pan another 232 world pixels.
    spec3 = {
        "version": ebc.DEFAULT_VERSION,
        "map_id": 30,
        "base_map_cpk": MAP_7110101_CPK,
        "start_tile": (15, 17),
        "camera": {"pos": (898, 1343)},
        # Start the crystal under the outgoing blackout, then lift it explicitly.
        "fade_in": False,
        "fade_out": False,
        "letterbox": True,
        "actors": [
            _npc("dfina", 200001, NPC_DFINA, _p58(898, 825), "up", visible=True),
            _obj("dfina_whip", 200002, RES_POSE_ATLAS, _p58(898, 825), (3, 2), visible=False),
            _walk("rain", 200003, RES_RAIN_WALK, _p58(898, 1183), "up", visible=True),
            _walk("lass", 200004, RES_LASS_WALK, _p58(898, 1048), "left", visible=False),
            _walk("fina", 200005, RES_FINA_WALK, _p58(898, 1048), "right", visible=False),
        ],
        "steps": [
            _bmb("2801", 2801, VFX_CRYSTAL_WATER, 898, 690, scale=120, loop=1),
            {"fade": "in", "rgb": (0, 0, 0), "speed": 4, "layer": 3, "hold": 0, "sync": False},
            {"camera": {"to_pos": (898, 976), "speed": 29}, "sync": False},
            {"move": "rain", "to_pos": _p58(898, 1048), "speed": 29, "sync": False},
            {"wait": 47},
            # At 338.2 s the others step out from behind Rain during the pan.
            {"show": "lass"},
            {"show": "fina"},
            {"move": "lass", "to_pos": _p58(838, 1048), "speed": 28, "sync": False},
            {"move": "fina", "to_pos": _p58(955, 1048), "speed": 28, "sync": False},
            {"wait": 22},
            {"parallel": [
                {"dir": "lass", "facing": "up"},
                {"dir": "fina", "facing": "up"},
            ]},
            {"wait": 36},
            *_say(dlgs, 11, gap_after=41),
            *_say(dlgs, 12, gap_after=43),
            {"dir": "dfina", "facing": "down", "sync": True},
            {"wait": 63},
            # JP 351.5 s zooms into the cut without a shake or whip pose.
            *_say_range(dlgs, 13, 16, last_gap=46),
            {"letterbox": False},
            {"fade": "out", "rgb": (0, 0, 0), "speed": 4, "layer": 3, "hold": 10, "sync": False},
            {"wait": 48},
            {"raw_cmd": {"op": "stop_bishamon", "group": "2801", "effect_id": 2801}},
            _move_map(37, 14, 16),
        ],
    }

    # --- Chunk 4: sm37 (29x60 = 1682x3480), dial 16..18 ---
    spec4 = {
        "version": ebc.DEFAULT_VERSION,
        "map_id": 37,
        "base_map_cpk": MAP_7110101_CPK,
        "start_tile": (14, 16),
        "camera": {"pos": (841, 1003)},
        "fade_in": {"rgb": (0, 0, 0), "speed": 4, "layer": 3, "hold": 3},
        # JP 360.8–365.7 s: the white transition continues into the next mission.
        "fade_out": {"rgb": (255, 255, 255), "speed": 1, "layer": 3, "hold": 30},
        "letterbox": True,
        "actors": [
            _npc("dfina", 200001, NPC_DFINA, _p58(841, 927), "down", visible=True),
            _walk("rain", 200002, RES_RAIN_WALK, _p58(841, 1087), "up", visible=True),
            _walk("lass", 200003, RES_LASS_WALK, _p58(893, 1087), "up", visible=True),
            _walk("fina", 200004, RES_FINA_WALK, _p58(781, 1087), "up", visible=True),
        ],
        "steps": [
            {"wait": 14},
            *_say(dlgs, 16, gap_after=49),
            *_say(dlgs, 17, gap_after=46),
            *_say(dlgs, 18, gap_after=18),
            {"letterbox": False},
            {"bgm_fadeout": 60},
        ],
    }

    return merge_chunk_specs(
        [
            {"spec": spec0, "director_eid": 200000, "strip_end_scene": True},
            {"spec": spec1, "director_eid": 200000, "strip_end_scene": True},
            {"spec": spec2, "director_eid": 200000, "strip_end_scene": True},
            {"spec": spec3, "director_eid": 200000, "strip_end_scene": True},
            {"spec": spec4, "director_eid": 200000, "strip_end_scene": False},
        ],
        extra_res,
        extra_files,
        tellers,
    )


# ---------------------------------------------------------------------------
# Scene 5: 397110501 (Stage 5, base map 711010100.cpk, 3 dialogues)
# ---------------------------------------------------------------------------

def build_397110501(dlgs: list[dict[str, Any]], tellers: dict[int, str], assets: dict[str, bytes]) -> dict[str, Any]:
    extra_res = [
        {"id": RES_RAIN_WALK, "name": SPRITE_RAIN},
        {"id": RES_LASS_WALK, "name": SPRITE_LASS},
        {"id": RES_FINA_WALK, "name": SPRITE_FINA},
    ]
    extra_files = {k: assets[k] for k in (SPRITE_RAIN, SPRITE_LASS, SPRITE_FINA)}

    spec0 = {
        "version": ebc.DEFAULT_VERSION,
        "map_id": 37,
        "base_map_cpk": MAP_7110101_CPK,
        "start_tile": (14, 19),
        "camera": {"pos": (841, 1061)},
        "bgm": BGM_DESERTED,
        "bgm_fade": 15,
        "fade_in": {"rgb": (255, 255, 255), "speed": 1, "layer": 3, "hold": 0},
        "fade_out": {"rgb": (0, 0, 0), "speed": 2, "layer": 3, "hold": 30},
        "letterbox": True,
        "actors": [
            _walk("fina", 200001, RES_FINA_WALK, _p58(781, 1112), "up", visible=True),
            _walk("rain", 200002, RES_RAIN_WALK, _p58(841, 1112), "up", visible=True),
            _walk("lass", 200003, RES_LASS_WALK, _p58(898, 1115), "up", visible=True),
        ],
        "steps": [
            # JP 367.1–370.5 s: pan to the stairs, then Fina walks and turns.
            {"wait": 68},
            {"camera": {"to_pos": (841, 1235), "speed": 30}},
            {"move": "fina", "to_pos": _p58(781, 993), "speed": 20},
            {"wait": 66},
            {"dir": "fina", "facing": "down", "sync": True},
            {"wait": 28},
            *_say_range(dlgs, 0, 3, last_gap=18),
            {"letterbox": False},
            {"bgm_fadeout": 60},
        ],
    }

    return merge_chunk_specs(
        [{"spec": spec0, "director_eid": 200000, "strip_end_scene": False}],
        extra_res,
        extra_files,
        tellers,
    )


# ---------------------------------------------------------------------------
# Strict Gate 1 Verifier
# ---------------------------------------------------------------------------

def _collect_existing_names() -> set[str]:
    names: set[str] = set()
    for pack in ("town1.cpk", "map_common.cpk", "npc1.cpk"):
        p = JP_PACK / pack
        if p.is_file():
            r = cpk_mod.load(str(p))
            names.update(fi.filename for fi in r.file_infos())
    for mp in (MAP_297119_CPK, MAP_7110101_CPK):
        if mp.is_file():
            r = cpk_mod.load(str(mp))
            names.update(fi.filename for fi in r.file_infos())
    return names


def verify_cpk_gate1(
    scene_id: str,
    cpk_path: Path,
    base_map_cpk: Path,
    expected_dlgs: list[dict[str, Any]],
    expected_tellers: dict[int, str],
    existing_pack_names: set[str],
) -> dict[str, Any]:
    issues: list[str] = []
    warns: list[str] = []

    r = cpk_mod.load(str(cpk_path))
    info = r.info()
    if not ebc.verify_cpk_toc_sorted(cpk_path):
        issues.append("TOC Sorted!=1")
    if int(info.alignment) != 8:
        issues.append(f"CPK alignment={info.alignment} != 8")
    if not bool(info.has_itoc):
        issues.append("ITOC missing")

    files = {fi.filename: i for i, fi in enumerate(r.file_infos())}
    bin_name = f"{scene_id}_event.bin"
    txt_name = f"{scene_id}_event_text.txt"
    tel_name = f"{scene_id}_event_teller.txt"
    for req in (bin_name, txt_name, tel_name):
        if req not in files:
            issues.append(f"missing {req}")

    bin_bytes = r.file_bytes(files[bin_name])
    txt_bytes = r.file_bytes(files[txt_name])
    tel_bytes = r.file_bytes(files[tel_name])
    doc = ebc.decompile_event_bin(bin_bytes)

    # 1. Custom PNG prefix, collision, zero-alpha cell check
    pngs = sorted(fn for fn in files if fn.endswith(".png"))
    for fn in pngs:
        if not fn.startswith("c711p_") or len(fn) > 15:
            issues.append(f"invalid PNG name {fn} (must start with c711p_ and len<=15)")
        if fn in existing_pack_names:
            issues.append(f"collision with game pack PNG: {fn}")
        im = Image.open(io.BytesIO(r.file_bytes(files[fn]))).convert("RGBA")
        arr = np.array(im)
        for ry in range(im.height // CELL):
            for cx in range(im.width // CELL):
                cell_a = arr[ry * CELL:(ry + 1) * CELL, cx * CELL:(cx + 1) * CELL, 3]
                if cell_a.max() == 0:
                    issues.append(f"{fn}: zero-alpha cell at ({ry},{cx})")

    # 2. Text checks: verbatim 100%, 0 ASCII commas, 0 JP glyphs, visual width <= 25
    txt_str = txt_bytes.decode("utf-8")
    parsed_rows = []
    for line in txt_str.splitlines():
        if not line.strip():
            continue
        pid_s, _, body = line.partition(",")
        parsed_rows.append((int(pid_s), body))
    if len(parsed_rows) != len(expected_dlgs):
        issues.append(f"dialogue count {len(parsed_rows)} != expected {len(expected_dlgs)}")
    else:
        for (pid, body), exp in zip(parsed_rows, expected_dlgs):
            exp_id = int(exp["row_id"])
            exp_txt = str(exp["ko_event_text"])
            if pid != exp_id or body != exp_txt:
                issues.append(f"dialogue mismatch row {pid} vs {exp_id}")
            if "," in body:
                issues.append(f"row {pid}: contains ASCII comma")
            for subline in body.split("<br>"):
                stripped = re.sub(r"<[^>]+>", "", subline)
                if len(stripped) > 25:
                    issues.append(f"row {pid}: visual line length {len(stripped)} > 25: {stripped!r}")
                if re.search(r"[\u3040-\u30ff\u4e00-\u9fff]", stripped):
                    issues.append(f"row {pid}: Japanese glyph present: {stripped!r}")

    # 3. Tellers & <name=...> / <name_npc=...> integrity
    # The party uses 100000..100002. Match all <name> tags just as the writer does.
    used_tellers = {int(m) for _, b in parsed_rows for m in re.findall(r"<name=(\d+)>", b)}
    used_npcs = {int(m) for _, b in parsed_rows for m in re.findall(r"<name_npc=(\d+)>", b)}
    tel_str = tel_bytes.decode("utf-8").strip()
    parsed_tellers: dict[int, str] = {}
    if tel_str:
        for line in tel_str.splitlines():
            tid_s, _, tname = line.partition(",")
            parsed_tellers[int(tid_s)] = tname
    for tid in parsed_tellers:
        if tid not in used_tellers:
            issues.append(f"unused teller {tid} in event_teller.txt")
    for tid in used_tellers:
        if tid not in parsed_tellers:
            issues.append(f"missing teller {tid} in event_teller.txt")
    npc_set = {fi.filename for fi in cpk_mod.load(str(JP_PACK / "npc1.cpk")).file_infos()}
    for nid in used_npcs:
        if f"npc{nid}.png" not in npc_set:
            issues.append(f"missing npc{nid}.png for <name_npc={nid}>")

    # 4. Coordinates, transition pops, bgm_fadeout >= 60, end_scene reachability, BGM .acb & BMB check
    submaps = {int(sid): (int(w) * CELL, int(h) * CELL) for sid, w, h in ebc.load_submaps_from_map_cpk(base_map_cpk)}
    bmb_names = {fi.filename for fi in cpk_mod.load(str(JP_PACK / "battleEffect_map1.cpk")).file_infos()}
    seen_end = False
    max_bgm_fade = 0
    bgms_used: list[str] = []
    for m in doc["maps"]:
        mid = int(m["map_id"])
        pw, ph = submaps.get(mid, (0, 0))
        if pw == 0:
            issues.append(f"unknown submap id {mid} for {base_map_cpk.name}")
            continue
        for ev in m["events"]:
            if ev["event_type"] in (0, 1):
                if not (0 <= ev["disp_x"] <= pw and 0 <= ev["disp_y"] <= ph):
                    issues.append(f"map{mid} eve{ev['event_id']} OOB spawn ({ev['disp_x']},{ev['disp_y']}) vs {pw}x{ph}")
            for pg in ev["pages"]:
                if pg.get("bmb_name") and pg["bmb_name"] not in bmb_names:
                    issues.append(f"missing bmb {pg['bmb_name']}")
                for cmd in pg.get("script") or []:
                    op = cmd.get("op")
                    if op in ("camera", "actor_move"):
                        cx, cy = cmd.get("x"), cmd.get("y")
                        if cx is not None and not (0 <= cx <= pw and 0 <= cy <= ph):
                            issues.append(f"map{mid} {op} OOB ({cx},{cy}) vs {pw}x{ph}")
                    elif op == "move_map":
                        tx, ty = int(cmd.get("x") or 0), int(cmd.get("y") or 0)
                        tmid = int(cmd.get("map_id") or 0)
                        tpw, tph = submaps.get(tmid, (0, 0))
                        if tpw == 0 or not (0 <= tx * CELL <= tpw and 0 <= ty * CELL <= tph):
                            issues.append(f"move_map OOB map{tmid} tile ({tx},{ty})")
                    elif op == "end_scene":
                        seen_end = True
                    elif op == "bgm_fadeout":
                        max_bgm_fade = max(max_bgm_fade, int(cmd.get("fade_frames") or cmd.get("frames") or 0))
                    elif op == "bgm":
                        bname = str(cmd.get("name") or cmd.get("bgm") or "")
                        if not bname.endswith(".acb") or bname.isdigit():
                            issues.append(f"invalid non-.acb BGM: {bname!r}")
                        elif bname not in bgms_used:
                            bgms_used.append(bname)
                    elif op == "play_bishamon":
                        bm = str(cmd.get("name") or "")
                        if bm and bm not in bmb_names:
                            issues.append(f"missing play_bishamon bmb {bm}")

    if not seen_end:
        issues.append("0x5C end_scene missing/unreachable")
    if max_bgm_fade < 60:
        issues.append(f"bgm_fadeout={max_bgm_fade} < 60")

    # 5. Official qa_story_gate1 texture index + transition check
    tex_errs, _ = qse.check_scene_texture_indices(doc, base_map_cpk)
    issues.extend(tex_errs)
    if hasattr(g1, "_check_scene_transitions"):
        pops, _checked = g1._check_scene_transitions(doc)
        for p in pops:
            issues.append(f"{p.get('kind', 'transition_pop')}: {p}")

    status = "PASS" if (not issues and not warns) else ("FAIL" if issues else "WARN")
    return {
        "scene_id": scene_id,
        "cpk": str(cpk_path),
        "status": status,
        "fail_count": len(issues),
        "warn_count": len(warns),
        "issues": issues,
        "warns": warns,
        "dialogues": len(parsed_rows),
        "tellers": sorted(parsed_tellers.keys()),
        "bgms": bgms_used,
        "pngs": pngs,
    }


# ---------------------------------------------------------------------------
# Gate 2 + Gate 3 (patched in-memory for 422x720 top-mounted layout)
# ---------------------------------------------------------------------------

def _patch_qa_for_711() -> None:
    qse.VIDEO_W = VIDEO_W_711
    qse.VIDEO_H = VIDEO_H_711
    qse.WORLD_H = WORLD_H_711
    qse.SCALE = SCALE_711
    qse.STATUS_BAR_H = 0
    qse.DIALOGUE_BOX = (4, 0, 418, 130)
    qse.DIALOGUE_TEXT_ROI = (12, 6, 410, 124)
    qse.BG_MASK_X0, qse.BG_MASK_X1 = 44, 378
    qse.BG_MASK_Y0, qse.BG_MASK_Y1 = 136, 636
    qft.HUD_PAUSE_X0 = VIDEO_W_711
    qft.HUD_PAUSE_Y1 = 0

    orig_read = qse.VideoIndex.read_frame

    def cropped_read_frame(self: Any, path: str, t_sec: float) -> np.ndarray | None:
        fr = orig_read(self, path, t_sec)
        if fr is not None and fr.shape[1] == 1280:
            return fr[:, VIDEO_CROP_X0:VIDEO_CROP_X1].copy()
        return fr

    qse.VideoIndex.read_frame = cropped_read_frame  # type: ignore[method-assign]


def _run_gate2_and_gate3(built: list[tuple[str, Path, Path]]) -> tuple[dict[str, Any], dict[str, Any]]:
    _patch_qa_for_711()
    QA_REPORT_DIR.mkdir(parents=True, exist_ok=True)
    QA_TIMELINE_DIR.mkdir(parents=True, exist_ok=True)
    crops_dir = QA_TIMELINE_DIR / "crops"
    crops_dir.mkdir(parents=True, exist_ok=True)

    resolver = qse.BaseMapResolver(area_dir=AREA_DIR, jp_pack=JP_PACK)
    map_cache = qse.MapCache(JP_PACK)
    sprite_cache = qse.SpriteCache(JP_PACK)
    video_idx = qse.VideoIndex(AREA_DIR)
    dlg_anchors = qse.load_dialogue_json_anchors(711)

    events_30fps_map: dict[str, Any] = {}
    video_crops: dict[str, tuple[int, int]] = {"jp_full_ZRwLoZxZmL0.mp4": (VIDEO_CROP_X0, VIDEO_CROP_X1)}
    for sid, _, _ in built:
        evp = AREA_DIR / "events_30fps" / f"{sid}.json"
        if evp.is_file():
            evd = json.loads(evp.read_text(encoding="utf-8"))
            events_30fps_map[sid] = evd.get("events_30fps", {})

    gate2_scenes: list[dict[str, Any]] = []
    gate3_scenes: list[dict[str, Any]] = []
    proof_cards: list[tuple[str, np.ndarray, np.ndarray, str]] = []

    for sid, cpk_path, base_map_cpk in built:
        sprite_cache.register_cpk(cpk_path)
        sc_meta = dict(video_idx.scenes.get(sid) or {})
        sc_meta.setdefault("scene_id", sid)
        sc_meta["cpk"] = f"{sid}.cpk"
        sc_meta["cpk_path"] = str(cpk_path)
        sc_meta["base_map_cpk"] = str(base_map_cpk)

        try:
            g2_res = qse.qa_scene(
                sc_meta,
                OUT_CPK_DIR,
                resolver,
                map_cache,
                sprite_cache,
                video_idx,
                dialogue_anchors=dlg_anchors,
                debug=False,
            )
            clean_g2 = {k: v for k, v in g2_res.items() if not k.startswith("_")}
            clean_g2["beats"] = [{k: v for k, v in b.items() if not k.startswith("_")} for b in g2_res.get("beats") or []]
            gate2_scenes.append(clean_g2)
        except Exception as exc:
            gate2_scenes.append({"scene_id": sid, "status": "WARN", "error": str(exc)})

        sc_report, _sc_discreps = qft.audit_scene_full_timeline(
            scene=sc_meta,
            area_dir=OUT_CPK_DIR,
            resolver=resolver,
            map_cache=map_cache,
            sprite_cache=sprite_cache,
            video=video_idx,
            dialogue_anchors=dlg_anchors,
            crops_dir=crops_dir,
            dt=0.25,
            debug=False,
            events_30fps=events_30fps_map.get(sid),
            video_crops=video_crops,
        )
        gate3_scenes.append(sc_report)

        raw_bin = cpk_mod.load(str(cpk_path))
        b_idx = {fi.filename: i for i, fi in enumerate(raw_bin.file_infos())}[f"{sid}_event.bin"]
        doc = ebc.decompile_event_bin(raw_bin.file_bytes(b_idx))
        anchors = dlg_anchors.get(sid) or []
        holds = [max(30, int(round((a["t_end"] - a["t_start"]) * 60.0))) for a in anchors]
        sname_map = {int(x["id"]): str(x["name"]) for x in doc.get("extra_resources") or []}
        sim = qse.Simulator(doc, sname_map, holds)
        renderer = qse.SimRenderer(map_cache, sprite_cache, base_map_cpk)
        snaps = sim.run(set(range(0, 60 * 160, 10)))
        t0_v = float(sc_meta.get("start_sec") or anchors[0]["t_start"])
        recs = sim.dlg_records
        pick_indices = sorted({0, len(recs) // 3, (2 * len(recs)) // 3, max(0, len(recs) - 1)}) if recs else []
        for pi in pick_indices:
            rec = recs[pi]
            sf = min(snaps.keys(), key=lambda k: abs(k - (rec["frame"] + 15)))
            sim_fr = renderer.render(snaps[sf], with_actors=True, draw_box=True)
            t_vid = float(anchors[pi]["t_start"]) + 0.25 if pi < len(anchors) else t0_v + sf / 60.0
            jp_fr = video_idx.read_frame(sc_meta["video_file"], t_vid)
            if jp_fr is not None:
                lbl = f"{sid} d{pi+1} t={t_vid:.1f}s sm{snaps[sf]['chunk']:02d}"
                proof_cards.append((lbl, jp_fr, sim_fr, sc_report.get("status", "OK")))

    _save_polish_proof_sheet(proof_cards, QA_TIMELINE_DIR / "polish_proof_sheet.png")
    shutil.rmtree(crops_dir, ignore_errors=True)
    shutil.rmtree(AREA_DIR / "_tmp_frames", ignore_errors=True)
    g2_rep = {"area_id": 711, "scenes": gate2_scenes}
    g3_rep = {"area_id": 711, "scenes": gate3_scenes}
    (QA_REPORT_DIR / "gate2_711_report.json").write_text(json.dumps(g2_rep, ensure_ascii=False, indent=2), encoding="utf-8")
    (QA_TIMELINE_DIR / "full_timeline_report.json").write_text(json.dumps(g3_rep, ensure_ascii=False, indent=2), encoding="utf-8")
    return g2_rep, g3_rep


def _save_polish_proof_sheet(cards: list[tuple[str, np.ndarray, np.ndarray, str]], out_path: Path) -> None:
    if not cards:
        return
    cw, ch = 220, 375
    cols = 4
    rows = (len(cards) + cols - 1) // cols
    pair_w = cw * 2 + 6
    cell_h = ch + 24
    canvas = Image.new("RGB", (cols * (pair_w + 10) + 10, rows * (cell_h + 8) + 10), (18, 20, 26))
    draw = ImageDraw.Draw(canvas)
    for i, (lbl, jp_bgr, sim_bgr, st) in enumerate(cards):
        col = i % cols
        row = i // cols
        x0 = 10 + col * (pair_w + 10)
        y0 = 10 + row * (cell_h + 8)
        jp_im = Image.fromarray(cv2.cvtColor(cv2.resize(jp_bgr, (cw, ch)), cv2.COLOR_BGR2RGB))
        sim_im = Image.fromarray(cv2.cvtColor(cv2.resize(sim_bgr, (cw, ch)), cv2.COLOR_BGR2RGB))
        canvas.paste(jp_im, (x0, y0 + 20))
        canvas.paste(sim_im, (x0 + cw + 4, y0 + 20))
        draw.text((x0 + 2, y0 + 3), f"{lbl} [{st}] (L=JP, R=SIM)", fill=(255, 240, 120))
    canvas.save(out_path)


# ---------------------------------------------------------------------------
# Main
# ---------------------------------------------------------------------------

def main() -> int:
    OUT_CPK_DIR.mkdir(parents=True, exist_ok=True)
    QA_REPORT_DIR.mkdir(parents=True, exist_ok=True)

    dlgs_by_scene, tellers_by_scene = _load_711_dialogues()
    assets = build_custom_sprites()
    existing_names = _collect_existing_names()

    builders = [
        ("397110101", MAP_297119_CPK, TEMPLATE_4PNG, build_397110101),
        ("397110201", MAP_7110101_CPK, TEMPLATE_3PNG, build_397110201),
        ("397110301", MAP_7110101_CPK, TEMPLATE_4PNG, build_397110301),
        ("397110401", MAP_7110101_CPK, TEMPLATE_4PNG, build_397110401),
        ("397110501", MAP_7110101_CPK, TEMPLATE_3PNG, build_397110501),
    ]

    built: list[tuple[str, Path, Path]] = []
    gate1_results: list[dict[str, Any]] = []
    for sid, base_map, tpl_cpk, fn in builders:
        out_cpk = OUT_CPK_DIR / f"{sid}.cpk"
        doc = fn(dlgs_by_scene[sid], tellers_by_scene[sid], assets)
        ebc.build_scene_cpk(sid, doc, out_cpk, template_cpk=tpl_cpk)
        res = verify_cpk_gate1(sid, out_cpk, base_map, dlgs_by_scene[sid], tellers_by_scene[sid], existing_names)
        gate1_results.append(res)
        built.append((sid, out_cpk, base_map))
        print(f"[Gate1] {sid}.cpk -> {res['status']} (fail={res['fail_count']}, warn={res['warn_count']}, dlgs={res['dialogues']}, bgms={res['bgms']})")
        for err in res["issues"]:
            print(f"   FAIL: {err}")
        for wrn in res["warns"]:
            print(f"   WARN: {wrn}")

    g1_report = {"area_id": 711, "scenes": gate1_results}
    (QA_REPORT_DIR / "gate1_711_report.json").write_text(json.dumps(g1_report, ensure_ascii=False, indent=2), encoding="utf-8")

    total_fail = sum(r["fail_count"] for r in gate1_results)
    total_warn = sum(r["warn_count"] for r in gate1_results)
    print(f"\n[Gate1 Summary] 5 scenes: fail={total_fail}, warn={total_warn}")

    g2_rep, g3_rep = _run_gate2_and_gate3(built)
    print("[Gate2 Summary]", [(s.get("scene_id"), s.get("status"), round(float(np.median([b["bg_ncc"] for b in (s.get("beats") or []) if "bg_ncc" in b])), 3) if s.get("beats") else None) for s in g2_rep["scenes"]])
    print("[Gate3 Summary]", [(s.get("scene_id"), s.get("status"), (s.get("timeline") or {}).get("median_bg_ncc"), s.get("counts_by_type")) for s in g3_rep["scenes"]])
    return 0 if (total_fail == 0 and total_warn == 0) else 1


if __name__ == "__main__":
    raise SystemExit(main())
