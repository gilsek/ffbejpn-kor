#!/usr/bin/env python3
"""Compile Area 717 (제국의 그늘 / 帝国の翳り / Shadow of the Empire · Early Exploration) all 5 scenes.

Outputs to `build/out/story_reconstruct/717/cpks/397170x01.cpk`:
  1. 397170101.cpk (St1 제국의 그늘·초급: 297171 sm00..05, 29 dlgs, BGM la309->la206->la309)
  2. 397170201.cpk (St2 제국의 그늘·중급: 297172 sm00..01, 37 dlgs, BGM la321->la309)
  3. 397170301.cpk (St3 제국의 그늘·상급: 297173 sm00..01, 14 dlgs, BGM la202->la108)
  4. 397170401.cpk (St4 제국의 그늘·특급: 297174 sm00..02, 14 dlgs, BGM la104->la301)
  5. 397170501.cpk (St5 제국의 그늘·각성급: 297175 sm00..01, 29 dlgs, BGM la319->la001)

Total: 123/123 verbatim KO dialogue lines from `translations/story-reconstruct/717_dialogues.json`.

Unique CCTextureCache-safe asset prefix: `c717p_` (<= 14 chars, zero collisions,
zero 0-alpha used cells).

Usage:
  PYTHONIOENCODING=utf-8 python -I -X utf8 build/make_717_cpks.py
  PYTHONIOENCODING=utf-8 python -I -X utf8 build/make_717_cpks.py --qa
"""
from __future__ import annotations

import argparse
import hashlib
import io
import json
import re
import shutil
import sys
from pathlib import Path
from typing import Any

import cv2
import numpy as np
from PIL import Image, ImageOps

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
import video_scene_tracker as vst  # noqa: E402
from story_backgrounds.memory import memory_effect  # noqa: E402
from story_backgrounds.native_castle import project_scene  # noqa: E402
from story_walk import enable_walk_cycles  # noqa: E402

DIALOGUES_JSON = ROOT / "translations" / "story-reconstruct" / "717_dialogues.json"
OUT_717_DIR = ROOT / "build" / "out" / "story_reconstruct" / "717"
OUT_CPKS_DIR = OUT_717_DIR / "cpks"
QA_REPORT_DIR = OUT_717_DIR / "qa_report"
QA_FT_DIR = OUT_717_DIR / "qa_full_timeline"
VIDEO_JP_PATH = OUT_717_DIR / "videos" / "jp_full_3k8lOK2mzro.mp4"

MAP_CPKS = {
    1: OUT_717_DIR / "29717100.cpk",
    2: OUT_717_DIR / "29717200.cpk",
    3: OUT_717_DIR / "29717300.cpk",
    4: OUT_717_DIR / "29717400.cpk",
    5: OUT_717_DIR / "29717500.cpk",
}

# Clean CriWare templates (Sorted=1, CpkMode=2, Align=8, ITOC SINT32)
TEMPLATE_3FILE = JP_PACK / "737060701.cpk"  # 0 PNG slots
TEMPLATE_4FILE = JP_PACK / "111010101.cpk"  # 1 PNG slot (>= 15 chars)
TEMPLATE_5FILE = JP_PACK / "122010204.cpk"  # 2 PNG slots (>= 15 chars)

# Unique CCTextureCache-safe custom PNG filenames (prefix c717p_, <= 14 chars)
FN_FINA = "c717p_fina.png"  # 348x232 6x4 run sheet shared with 711
FN_JAKE = "c717p_jake.png"  # 232x232 4x4 walk sheet from map_common/map_character7.png (rows 8..11)
FN_POSE = "c717p_pose.png"  # 58x58 sm02 undead villager sprite (clean median-diff)

# Verified .acb BGM filenames in D:\Downloads\ffbejpdata\ffbejpdata
BGM_SILENCE = "la000_bgm_silence.acb"                    # 400000
BGM_PRELUDE = "la001_prelude.acb"                        # 400001
BGM_WRONGNESS = "la104_event_wrongness.acb"              # 400104
BGM_ARMY = "la108_event_army.acb"                        # 400108
BGM_IMPERIAL = "la202_town_imperialcapital.acb"          # 400202
BGM_BORD1 = "la206_town_bord1.acb"                       # 400206
BGM_TEMPLE1 = "la301_dungeon_temple1.acb"                # 400301
BGM_VOLCANO1 = "la309_dungeon_volcano1.acb"              # 400309
BGM_THUNDER_MT = "la319_dungeon_thunder_mountains1.acb"  # 400319
BGM_MACHINE1 = "la321_dungeon_machine1.acb"              # 400321

# Verified native NPC IDs (matched 1:1 against npc1.cpk)
NPC_RAIN = 100000100      # 64x64 Rain (NPCレイン)
NPC_LASSWELL = 100000200  # 64x64 Lasswell (NPCラスウェル)
NPC_LAZAROV = 100002200   # 58x58 Dr. Lazarov
NPC_SOZHE = 100003400     # 58x58 Emperor Sozhe
NPC_ULRICA = 100003900    # 58x58 Ulrica
NPC_HERETIC = 100004000   # 58x116 Heretic
NPC_AILEEN = 100004100    # 58x58 Aileen

# Verified 397170101 sm01 tavern NPCs (matched 0.86..0.89 NCC against npc1.cpk)
NPC_TAV_BARKEEP = 200102000  # Tavern bartender behind counter (man, <name=300000>)
NPC_TAV_PATRON1 = 200101030  # Top-mid man facing right
NPC_TAV_PATRON2 = 200101200  # Top-right man facing up
NPC_TAV_PATRON3 = 200101020  # Mid-right man facing left
NPC_TAV_PATRON4 = 200101010  # Bottom-left blond man facing up
NPC_TAV_PAIR_L = 200101000   # Bottom-right left man facing right
NPC_TAV_PAIR_R = 200101100   # Bottom-right woman facing left

SCENE_IDS = (
    "397170101",
    "397170201",
    "397170301",
    "397170401",
    "397170501",
)

_JP_CHAR_RE = re.compile(r"[\u3040-\u309f\u30a0-\u30ff\u4e00-\u9fff]")
_NAME_TAG_RE = re.compile(r"<name=(\d+)>", re.IGNORECASE)
_NAME_NPC_RE = re.compile(r"<name_npc=(\d+)>", re.IGNORECASE)
_TAG_STRIP_RE = re.compile(r"<[^>]+>")


# ---------------------------------------------------------------------------
# Coordinate, Actor, and Dialogue Helpers
# ---------------------------------------------------------------------------

def _p58(cx: float, cy: float) -> tuple[int, int]:
    """World center (wx, wy) -> top-left pos for a 58x58 scale=186 actor."""
    return (int(round(cx - 54.0)), int(round(cy - 54.0)))


def _p64(cx: float, cy: float) -> tuple[int, int]:
    """World center (wx, wy) -> top-left pos for a 64x64 scale=186 actor."""
    return (int(round(cx - 60.0)), int(round(cy - 60.0)))


def _p58_116(cx: float, cy: float) -> tuple[int, int]:
    """World center (wx, wy) -> top-left pos for a 58x116 scale=186 actor (Heretic)."""
    return (int(round(cx - 54.0)), int(round(cy - 108.0)))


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
    anime_pattern: int = 0,
    anime_frame: int = 0,
) -> dict[str, Any]:
    d: dict[str, Any] = {
        "name": name,
        "event_id": eid,
        "image_id": image_id,
        "image_x": int(image_xy[0]),
        "image_y": int(image_xy[1]),
        "size": size,
        "pos": pos,
        "dir": "down",  # Gate 1 invariant: EVENT_TYPE_OBJECT pages[0].dir MUST be 0 ("down")
        "visible": visible,
        "scale": scale,
        "layer": layer,
        "anime_pattern": anime_pattern,
        "anime_frame": anime_frame,
    }
    if revers:
        d["revers"] = revers
    return d


def _move_map_cmd(map_id: int, tx: int, ty: int, facing: int = ebc.DIR_DOWN) -> dict[str, Any]:
    return {"raw_cmd": {"op": "move_map", "map_id": int(map_id), "x": int(tx), "y": int(ty), "dir": int(facing)}}


def load_dialogues() -> dict[str, dict[str, Any]]:
    raw = json.loads(DIALOGUES_JSON.read_text(encoding="utf-8"))
    out = {str(s["scene_id"]): s for s in raw["scenes"]}
    missing = [sid for sid in SCENE_IDS if sid not in out]
    if missing:
        raise RuntimeError(f"Missing dialogue scenes in {DIALOGUES_JSON}: {missing}")
    return out


def _dmap(scene_json: dict[str, Any]) -> dict[str, dict[str, Any]]:
    return {str(r["row_id"]): r for r in scene_json["dialogue"]}


def _tellers(scene_json: dict[str, Any]) -> dict[int, str]:
    used_ids: set[int] = set()
    for row in scene_json["dialogue"]:
        for m in _NAME_TAG_RE.finditer(str(row["ko_event_text"])):
            used_ids.add(int(m.group(1)))

    used: dict[int, str] = {}
    ev_t = scene_json.get("event_teller") or {}
    for k, v in ev_t.items():
        ik = int(k)
        if ik not in used_ids:
            continue
        lbl = v["ko"] if isinstance(v, dict) else str(v)
        if _JP_CHAR_RE.search(lbl) or "," in lbl:
            raise ValueError(f"Unsafe teller {k}: {lbl!r}")
        used[ik] = lbl
    for row in scene_json["dialogue"]:
        for m in _NAME_TAG_RE.finditer(str(row["ko_event_text"])):
            tid = int(m.group(1))
            if tid not in used:
                lbl = str(row["teller_ko"])
                if _JP_CHAR_RE.search(lbl) or "," in lbl:
                    raise ValueError(f"Unsafe teller {tid}: {lbl!r}")
                used[tid] = lbl
    return used


def _say(dmap: dict[str, dict[str, Any]], row_id: str) -> dict[str, Any]:
    """Emit verified ko_event_text verbatim 1:1 (zero modification)."""
    row = dmap[row_id]
    txt = ebc.sanitize_ko_text(str(row["ko_event_text"]))
    if _JP_CHAR_RE.search(txt):
        raise ValueError(f"Japanese character found in {row_id}: {txt!r}")
    if "," in txt:
        raise ValueError(f"Unsafe ASCII comma found in {row_id}: {txt!r}")
    for seg in txt.split("<br>")[1:]:
        vis = _TAG_STRIP_RE.sub("", seg)
        if len(vis) > 25:
            raise ValueError(f"Line width > 25 ({len(vis)}) in {row_id}: {vis!r}")
    return {"say": txt, "text_id": int(row_id)}


# ---------------------------------------------------------------------------
# Deterministic Custom Asset Builders (map_common + JP video sm02 undead)
# ---------------------------------------------------------------------------

def _png_bytes(rgba: np.ndarray) -> bytes:
    buf = io.BytesIO()
    Image.fromarray(rgba, mode="RGBA").save(buf, format="PNG")
    return buf.getvalue()


def _load_cpk_png(cpk_name: str, filename: str) -> Image.Image:
    p = JP_PACK / cpk_name
    pack = cpk.Cpk.load_bytes(p.read_bytes(), encoding="cp932")
    for e in pack.file_infos():
        if e.filename.lower() == filename.lower():
            raw = pack.file_bytes(e.toc_index)
            try:
                return Image.open(io.BytesIO(raw)).convert("RGBA")
            except Exception:
                got = qse.extract_cpk_files(p, {e.filename})
                return Image.open(io.BytesIO(got[e.filename])).convert("RGBA")
    raise FileNotFoundError(f"{filename} not found in {p}")


def _build_4x4_from_64x64_sheet(
    src_img: Image.Image,
    row_start: int = 0,
    cols: tuple[int, int, int, int] = (0, 1, 2, 3),
) -> bytes:
    """Slice a 448x1600 (64x64 grid) map_character sheet into a 232x232 4x4 (58x58) walk sheet."""
    src = np.array(src_img.convert("RGBA"))
    out = np.zeros((232, 232, 4), dtype=np.uint8)
    for r in range(4):
        sy0 = (row_start + r) * 64
        for ci, src_col in enumerate(cols):
            sx0 = src_col * 64
            cell = src[sy0 : sy0 + 64, sx0 : sx0 + 64]
            ys, xs = np.where(cell[:, :, 3] > 20)
            if len(ys) == 0:
                continue
            x0, x1 = int(xs.min()), int(xs.max()) + 1
            y0, y1 = int(ys.min()), int(ys.max()) + 1
            tight = cell[y0:y1, x0:x1]
            th, tw = tight.shape[:2]
            if tw > 58 or th > 58:
                sc = min(58.0 / tw, 58.0 / th)
                nw, nh = max(1, int(round(tw * sc))), max(1, int(round(th * sc)))
                tight = cv2.resize(tight, (nw, nh), interpolation=cv2.INTER_AREA)
                th, tw = nh, nw
            dx = (58 - tw) // 2
            dy = max(0, 57 - th)
            out[r * 58 + dy : r * 58 + dy + th, ci * 58 + dx : ci * 58 + dx + tw] = tight
    return _png_bytes(out)


def _extract_sm02_undead_58() -> bytes:
    """Extract clean 58x58 undead villager (up pose) in 397170101 sm02 via lighting-normalized bg diff."""
    m2, _ = vst.render_submap_reference(MAP_CPKS[1], JP_PACK / "map_common.cpk", target_map_id=2)
    bg_w = m2[172 : 172 + 1097, 172 : 172 + 640]

    cap = cv2.VideoCapture(str(VIDEO_JP_PATH))
    if not cap.isOpened():
        raise FileNotFoundError(f"JP reference video not found: {VIDEO_JP_PATH}")
    fps = float(cap.get(cv2.CAP_PROP_FPS) or 59.94)
    frs = []
    try:
        for t in (51.5, 52.5, 53.5, 54.5, 55.5):
            cap.set(cv2.CAP_PROP_POS_FRAMES, int(round(t * fps)))
            ok, raw = cap.read()
            if ok:
                crop = raw[0:1080, 645:1275]
                frs.append(cv2.resize(crop, (640, 1097), interpolation=cv2.INTER_AREA))
    finally:
        cap.release()
    if not frs:
        raise RuntimeError("Failed to read sm02 frames from JP video")
    fg_w = np.median(np.stack(frs, axis=0), axis=0).astype(np.uint8)

    fg_c = fg_w[675:795, 265:375].astype(np.float32)
    bg_c = bg_w[675:795, 265:375].astype(np.float32)

    border = np.zeros((fg_c.shape[0], fg_c.shape[1]), dtype=bool)
    border[:14, :] = True
    border[-10:, :] = True
    border[:, :14] = True
    border[:, -14:] = True
    bg_norm = bg_c.copy()
    for ch in range(3):
        b = bg_c[:, :, ch][border]
        f = fg_c[:, :, ch][border]
        a = float(np.std(f)) / max(1.0, float(np.std(b)))
        c_off = float(np.mean(f)) - a * float(np.mean(b))
        bg_norm[:, :, ch] = np.clip(a * bg_c[:, :, ch] + c_off, 0, 255)

    diff = np.max(np.abs(fg_c - bg_norm), axis=2)
    mask = (diff > 18).astype(np.uint8) * 255
    mask = cv2.morphologyEx(mask, cv2.MORPH_CLOSE, np.ones((5, 5), np.uint8))
    mask = cv2.morphologyEx(mask, cv2.MORPH_OPEN, np.ones((2, 2), np.uint8))
    # Fill any interior holes inside silhouette
    flood = mask.copy()
    h_m, w_m = flood.shape
    ff_mask = np.zeros((h_m + 2, w_m + 2), np.uint8)
    cv2.floodFill(flood, ff_mask, (0, 0), 255)
    mask = mask | cv2.bitwise_not(flood)

    n, lbl, st, _ = cv2.connectedComponentsWithStats(mask)
    if n > 1:
        lg = 1 + int(np.argmax(st[1:, cv2.CC_STAT_AREA]))
        mask = np.where(lbl == lg, 255, 0).astype(np.uint8)
    ys, xs = np.where(mask > 0)
    if len(ys) == 0:
        raise RuntimeError("Undead extraction yielded 0 pixels")

    rgba_v = np.dstack([cv2.cvtColor(fg_c.astype(np.uint8), cv2.COLOR_BGR2RGB), mask])
    crop = rgba_v[ys.min() : ys.max() + 1, xs.min() : xs.max() + 1]
    nw = max(4, min(56, int(round(crop.shape[1] / 1.86))))
    nh = max(4, min(56, int(round(crop.shape[0] / 1.86))))
    rs = cv2.resize(crop, (nw, nh), interpolation=cv2.INTER_AREA)
    rs[:, :, 3] = np.where(rs[:, :, 3] > 80, 255, 0).astype(np.uint8)

    cell = np.zeros((58, 58, 4), dtype=np.uint8)
    px = (58 - nw) // 2
    py = max(0, 56 - nh)
    cell[py : py + nh, px : px + nw] = rs
    return _png_bytes(cell)


def _fina_run_sheet() -> bytes:
    """Keep the idle pose in column zero and use the five matching run cells."""
    idle = _load_cpk_png("map_common.cpk", "pc100000301.png")
    run = _load_cpk_png("map_common.cpk", "map_character3.png")
    sheet = Image.new("RGBA", (348, 232))
    for row, source in enumerate((4, 5, 6, 6)):
        pose = idle.crop((0, source * 58, 58, source * 58 + 58))
        sheet.paste(ImageOps.mirror(pose) if row == 2 else pose, (0, row * 58))
        for col in range(1, 6):
            x, y = col * 64 + 3, (8 + row) * 64 + 3
            cell = run.crop((x, y, x + 58, y + 58))
            if not cell.getbbox():
                raise ValueError(f"Missing Fina run pose {row}/{col}")
            sheet.paste(cell, (col * 58, row * 58))
    return _png_bytes(np.asarray(sheet))


def build_custom_assets() -> dict[str, bytes]:
    mc7 = _load_cpk_png("map_common.cpk", "map_character7.png")  # Season 1 Jake
    return {
        FN_FINA: _fina_run_sheet(),
        FN_JAKE: _build_4x4_from_64x64_sheet(mc7, row_start=8, cols=(0, 1, 2, 3)),
        FN_POSE: _extract_sm02_undead_58(),
    }


# ---------------------------------------------------------------------------
# Multi-Chunk Scene Compiler Wrapper
# ---------------------------------------------------------------------------

def _volcano_effect(script: list[dict[str, Any]], *, far_view: bool) -> None:
    """Scope the native volcano particles to the visible part of this map."""
    # 111030100 sm53 uses sparks. The skyline in 141010600 sm01 also
    # carries finer sparks. Its distant backdrop is already in the map.
    effects = {1900: "sparks/anime"}
    if far_view:
        effects[1901] = "sparks_dwarf/anime"
    fades = [i for i, cmd in enumerate(script) if cmd["op"] == "fade"]
    if len(fades) < 2 or script[fades[0]]["mode"] != 0 or script[fades[-1]]["mode"] != 1:
        raise ValueError("Expected a pair of fades around the volcano shot")
    end, = (i for i, cmd in enumerate(script) if cmd["op"] in ("move_map", "end_scene"))
    if end <= fades[-1]:
        raise ValueError("Volcano shot ends before its closing fade")
    script[end:end] = [{"op": "stop_ssbp", "effect_id": eid} for eid in effects]
    script[fades[0]:fades[0]] = [
        {"op": "play_ssbp", "effect_id": eid, "ssbp_file": "map_effect.ssbp",
         "project": "map_effect", "anim": anim, "x": 0, "y": 0, "layer": 7, "loop": 1, "flag": 1}
        for eid, anim in effects.items()
    ]


def merge_chunk_specs(
    chunks: list[dict[str, Any]],
    extra_resources: list[dict[str, Any]],
    extra_files: dict[str, bytes],
    tellers: dict[int, str],
) -> dict[str, Any]:
    compiled = []
    for ch in chunks:
        spec = dict(ch["spec"])
        # The JP recording uses a top window. The offline client draws the
        # same lines at the bottom, and needs its native panel behind them.
        # Keep the introductory pans, exits and silent arch unobstructed.
        steps = list(spec["steps"])
        lines = [i for i, step in enumerate(steps) if "say" in step]
        if lines:
            end = lines[-1] + 1
            steps[end:end] = [{"letterbox": False}, {"wait": 12}]
            steps[lines[0]:lines[0]] = [{"letterbox": True}, {"wait": 12}]
            spec["steps"] = steps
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
        if ch.get("sparks"):
            _volcano_effect(director["pages"][0]["script"], far_view=ch.get("far_view", False))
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

    enable_walk_cycles(merged_maps, extra_resources, {FN_FINA}, ticks=5)
    ev_text = ("\r\n".join(all_lines) + "\r\n").encode("utf-8") if all_lines else b"\r\n"
    ev_teller = tel_bytes if tellers else b"\r\n"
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
# Scene 1: 397170101 — 제국의 그늘·초급 (297171 sm00..05, 29 dlgs, BGM la309->la206->la309)
# ---------------------------------------------------------------------------

def _trail_pulse() -> list[dict[str, Any]]:
    # The device merged flash(count=2) into one white hold. The JP peaks
    # at 56.82 and 56.94 have a view of the trail between them.
    white = {"rgb": (255, 255, 255), "speed": 96, "layer": 3, "hold": 0}
    return [{"fade": "out", **white}, {"wait": 2}, {"fade": "in", **white}]


def build_397170101(scene_json: dict[str, Any], assets: dict[str, bytes]) -> dict[str, Any]:
    dm = _dmap(scene_json)
    tellers = _tellers(scene_json)
    extra_res = [
        {"id": 1, "name": FN_FINA},
        {"id": 2, "name": FN_POSE},
    ]
    map_cpk = MAP_CPKS[1]

    # Chunk 1: sm00 volcano_entry_ridge (8.8..23.5s, dlgs 210001..210003)
    spec_0 = {
        "version": ebc.DEFAULT_VERSION,
        "map_id": 0,
        "base_map_cpk": map_cpk,
        "start_tile": (9, 14),
        "camera": {"pos": (552, 778)},
        "bgm": BGM_VOLCANO1,
        "bgm_fade": 20,
        "fade_in": {"rgb": (0, 0, 0), "speed": 2, "layer": 3, "hold": 14},
        "fade_out": False,
        "letterbox": False,
        "actors": [
            _npc("rain", 200001, NPC_RAIN, _p64(549, 824), "right", size=(64, 64), visible=True),
        ],
        "steps": [
            {"wait": 32},
            _say(dm, "210001"),
            {"wait": 24},
            {"dir": "rain", "facing": "left", "sync": True},
            {"wait": 24},
            {"dir": "rain", "facing": "right", "sync": True},
            {"wait": 24},
            {"dir": "rain", "facing": "up", "sync": True},
            {"emote": "rain", "kind": "exclamation", "frames": 36, "offset_x": 0, "offset_y": -10},
            {"wait": 50},
            _say(dm, "210002"),
            _say(dm, "210003"),
            {"wait": 12},
            {"system_se": 105},
            {"parallel": [
                {"bgm_fadeout": 60},
                {"fade": "out", "rgb": (255, 255, 255), "speed": 3, "layer": 3, "hold": 12},
            ]},
            _move_map_cmd(1, 8, 9, ebc.DIR_DOWN),
        ],
    }

    # Chunk 2: sm01 tavern_inn_bar (23.5..49.5s, dlgs 210004..210010)
    spec_1 = {
        "version": ebc.DEFAULT_VERSION,
        "map_id": 1,
        "base_map_cpk": map_cpk,
        "start_tile": (8, 9),
        "camera": {"pos": (492, 648)},
        "bgm": BGM_BORD1,
        "bgm_fade": 20,
        "fade_in": {"rgb": (255, 255, 255), "speed": 3, "layer": 3, "hold": 10},
        "fade_out": False,
        "letterbox": False,
        "actors": [
            _npc("bark", 200010, NPC_TAV_BARKEEP, _p58(378, 510), "right", visible=True),
            _npc("ulrica", 200011, NPC_ULRICA, _p58(494, 511), "left", visible=True),
            _npc("pat1", 200012, NPC_TAV_PATRON1, _p58(610, 278), "right", visible=True),
            _npc("pat2", 200013, NPC_TAV_PATRON2, _p58(726, 336), "up", visible=True),
            _npc("pat3", 200014, NPC_TAV_PATRON3, _p58(726, 568), "left", visible=True),
            _npc("pat4", 200015, NPC_TAV_PATRON4, _p58(275, 626), "up", visible=True),
            _npc("pair_l", 200016, NPC_TAV_PAIR_L, _p58(575, 678), "right", visible=True),
            _npc("pair_r", 200017, NPC_TAV_PAIR_R, _p58(639, 678), "left", visible=True),
        ],
        "steps": [
            {"wait": 12},
            _say(dm, "210004"),
            _say(dm, "210005"),
            _say(dm, "210006"),
            _say(dm, "210007"),
            # Man turns left behind bar counter before 210008, then walks out left
            {"dir": "bark", "facing": "left", "sync": True},
            _say(dm, "210008"),
            # JP 39.55..43s: stop at the seat, look down, then leave the counter.
            {"move": "bark", "to_pos": _p58(260, 510), "speed": 14},
            {"dir": "bark", "facing": "down", "sync": True},
            {"wait": 26},
            {"move": "bark", "to_pos": _p58(120, 510), "speed": 16},
            {"hide": "bark", "sync": True},
            {"wait": 12},
            _say(dm, "210009"),
            {"dir": "ulrica", "facing": "right", "sync": True},
            {"wait": 8},
            _say(dm, "210010"),
            {"wait": 8},
            {"fade": "out", "rgb": (0, 0, 0), "speed": 3, "layer": 3, "hold": 10},
            _move_map_cmd(2, 8, 12, ebc.DIR_DOWN),
        ],
    }

    # Chunk 3: sm02 volcano_undead_trail (49.6..61.6s, dlgs 210011..210014)
    spec_2 = {
        "version": ebc.DEFAULT_VERSION,
        "map_id": 2,
        "base_map_cpk": map_cpk,
        "start_tile": (8, 12),
        "camera": {"pos": (492, 874)},
        "bgm": None,
        "fade_in": {"rgb": (0, 0, 0), "speed": 3, "layer": 3, "hold": 8},
        "fade_out": False,
        "letterbox": False,
        "actors": [
            _npc("ulrica2", 200020, NPC_ULRICA, _p58(495, 621), "down", visible=True),
            _obj("undead", 200021, 2, _p58(495, 912), (58, 58), (0, 0), visible=True),
        ],
        "steps": [
            {"wait": 10},
            _say(dm, "210011"),
            _say(dm, "210012"),
            # JP 56.92..61.58: no music between the double flash and
            # the encounter cue, including Ulrica's step towards the undead.
            {"letterbox": False},
            {"bgm": BGM_SILENCE, "fade": 0},
            *_trail_pulse(),
            {"wait": 4},
            *_trail_pulse(),
            {"letterbox": True},
            {"wait": 10},
            _say(dm, "210013"),
            {"move": "ulrica2", "to_pos": _p58(495, 680), "speed": 18},
            _say(dm, "210014"),
            {"system_se": 12},
            {"fade": "out", "rgb": (255, 255, 255), "speed": 20, "layer": 3, "hold": 10},
            _move_map_cmd(3, 9, 13, ebc.DIR_UP),
        ],
    }

    # Chunk 4: sm03 volcano_island_ledge (61.6..65.5s, dlg 210015)
    spec_3 = {
        "version": ebc.DEFAULT_VERSION,
        "map_id": 3,
        "base_map_cpk": map_cpk,
        "start_tile": (9, 13),
        "camera": {"pos": (552, 777)},
        "bgm": BGM_VOLCANO1,
        "bgm_fade": 15,
        "fade_in": {"rgb": (255, 255, 255), "speed": 3, "layer": 3, "hold": 8},
        "fade_out": False,
        "letterbox": False,
        "actors": [
            _npc("rain3", 200030, NPC_RAIN, _p64(555, 707), "up", size=(64, 64), visible=True),
        ],
        "steps": [
            {"wait": 8},
            _say(dm, "210015"),
            {"fade": "out", "rgb": (0, 0, 0), "speed": 4, "layer": 3, "hold": 6},
            _move_map_cmd(4, 9, 13, ebc.DIR_LEFT),
        ],
    }

    # Chunk 5: sm04 volcano_lava_shore (65.8..80.4s, dlgs 210016..210022)
    spec_4 = {
        "version": ebc.DEFAULT_VERSION,
        "map_id": 4,
        "base_map_cpk": map_cpk,
        "start_tile": (9, 13),
        "camera": {"pos": (552, 777)},
        "bgm": None,
        "fade_in": {"rgb": (0, 0, 0), "speed": 4, "layer": 3, "hold": 6},
        "fade_out": False,
        "letterbox": False,
        "actors": [
            _npc("rain4", 200040, NPC_RAIN, _p64(558, 707), "left", size=(64, 64), visible=True),
            _npc("lass4", 200041, NPC_LASSWELL, _p64(437, 648), "right", size=(64, 64), visible=True),
            _obj("fina4", 200042, 1, _p58(379, 707), (58, 58), (0, 0), visible=True, anime_pattern=4, anime_frame=20),
        ],
        "steps": [
            {"dir": "fina4", "facing": "right", "sync": True},
            {"wait": 8},
            _say(dm, "210016"),
            {"wait": 6},
            {"dir": "lass4", "facing": "down", "sync": True},
            _say(dm, "210017"),
            _say(dm, "210018"),
            _say(dm, "210019"),
            {"dir": "lass4", "facing": "right", "sync": True},
            _say(dm, "210020"),
            _say(dm, "210021"),
            {"dir": "rain4", "facing": "right", "sync": True},
            _say(dm, "210022"),
            {"bgm_fadeout": 60},
            {"fade": "out", "rgb": (0, 0, 0), "speed": 3, "layer": 3, "hold": 10},
            # The client resumes the old playhead if la309 is still selected.
            # The caldera starts at the head of the track (JP 80.88).
            {"bgm": BGM_SILENCE, "fade": 0},
            _move_map_cmd(5, 9, 18, ebc.DIR_UP),
        ],
    }

    # Chunk 6: sm05 volcano_caldera_falls (80.8..105.9s, dlgs 210023..210029)
    spec_5 = {
        "version": ebc.DEFAULT_VERSION,
        "map_id": 5,
        "base_map_cpk": map_cpk,
        "start_tile": (9, 18),
        "camera": {"pos": (552, 1067)},
        "bgm": BGM_VOLCANO1,
        "bgm_fade": 15,
        "fade_in": {"rgb": (0, 0, 0), "speed": 3, "layer": 3, "hold": 8},
        "fade_out": {"rgb": (255, 255, 255), "speed": 3, "layer": 3, "hold": 14},
        "letterbox": False,
        "actors": [
            _npc("rain5", 200050, NPC_RAIN, _p64(584, 1052), "up", size=(64, 64), visible=True),
            _npc("lass5", 200051, NPC_LASSWELL, _p64(465, 1112), "up", size=(64, 64), visible=True),
            _obj("fina5", 200052, 1, _p58(524, 1198), (58, 58), (0, 0), visible=True, anime_pattern=4, anime_frame=20),
        ],
        "steps": [
            {"dir": "fina5", "facing": "up", "sync": True},
            # Stop the pan with Fina's feet above the dialogue frame.
            {"parallel": [
                {"move": "rain5", "to_pos": _p64(584, 794), "speed": 28},
                {"move": "lass5", "to_pos": _p64(466, 793), "speed": 28},
                {"move": "fina5", "to_pos": _p58(524, 881), "speed": 28},
            ]},
            # JP 83.5..84.3s: Rain reacts at the ledge before the camera rises.
            {"emote": "rain5", "kind": "exclamation", "frames": 44, "offset_x": 0, "offset_y": -10, "sync": False},
            {"wait": 50},
            {"camera": {"to_pos": (552, 846), "speed": 24}},
            {"parallel": [
                {"dir": "rain5", "facing": "up"},
                {"dir": "lass5", "facing": "right"},
            ]},
            {"wait": 20},
            {"dir": "rain5", "facing": "left", "sync": True},
            _say(dm, "210023"),
            _say(dm, "210024"),
            {"parallel": [
                {"dir": "rain5", "facing": "down"},
                {"dir": "lass5", "facing": "down"},
            ]},
            _say(dm, "210025"),
            _say(dm, "210026"),
            {"move": "rain5", "to_pos": _p64(695, 794), "speed": 22},
            {"wait": 30},
            {"parallel": [
                {"dir": "lass5", "facing": "right"},
                {"dir": "fina5", "facing": "right"},
            ]},
            _say(dm, "210027"),
            {"dir": "rain5", "facing": "left", "sync": True},
            _say(dm, "210028"),
            _say(dm, "210029"),
            {"wait": 16},
            {"system_se": 105},
            {"bgm_fadeout": 60},
        ],
    }

    return merge_chunk_specs(
        [
            {"spec": spec_0, "director_eid": 200000, "strip_end_scene": True, "sparks": True},
            {"spec": spec_1, "director_eid": 200000, "strip_end_scene": True, "memory": True},
            {"spec": spec_2, "director_eid": 200000, "strip_end_scene": True, "memory": True, "sparks": True},
            {"spec": spec_3, "director_eid": 200000, "strip_end_scene": True, "sparks": True},
            {"spec": spec_4, "director_eid": 200000, "strip_end_scene": True, "sparks": True, "far_view": True},
            {"spec": spec_5, "director_eid": 200000, "strip_end_scene": False, "sparks": True},
        ],
        extra_res,
        {FN_FINA: assets[FN_FINA], FN_POSE: assets[FN_POSE]},
        tellers,
    )


# ---------------------------------------------------------------------------
# Scene 2: 397170201 — 제국의 그늘·중급 (297172 sm00..01, 37 dlgs, BGM la321->la309)
# ---------------------------------------------------------------------------

def build_397170201(scene_json: dict[str, Any], assets: dict[str, bytes]) -> dict[str, Any]:
    dm = _dmap(scene_json)
    tellers = _tellers(scene_json)
    extra_res = [{"id": 1, "name": FN_FINA}]
    map_cpk = MAP_CPKS[2]

    # Chunk 1: sm00 magitek_green_tube_hall (109.5..206.6s, dlgs 210001..210031)
    spec_0 = {
        "version": ebc.DEFAULT_VERSION,
        "map_id": 0,
        "base_map_cpk": map_cpk,
        "start_tile": (8, 9),
        # The recovered video stays centered on the machine throughout the
        # fade. A fabricated east-to-west pan exposed the edge of the room.
        "camera": {"pos": (465, 568)},
        "bgm": BGM_MACHINE1,
        "bgm_fade": 20,
        "fade_in": {"rgb": (255, 255, 255), "speed": 3, "layer": 3, "hold": 8},
        "fade_out": False,
        "letterbox": False,
        "actors": [
            _npc("heretic", 200001, NPC_HERETIC, _p58_116(467, 550), "up", size=(58, 116), visible=True),
            _npc("ulrica", 200002, NPC_ULRICA, _p58(467, 1180), "up", visible=False),
        ],
        "steps": [
            _say(dm, "210001"),
            _say(dm, "210002"),
            _say(dm, "210003"),
            # Ulrica enters from offscreen south in berserker state; Heretic turns down
            {"letterbox": False},
            {"wait": 12},
            {"parallel": [
                {"show": "ulrica"},
                {"dir": "heretic", "facing": "down"},
            ]},
            {"move": "ulrica", "to_pos": _p58(467, 842), "speed": 45},
            # Show the pipe crossing before reframing both speakers. The
            # short lab map alone cannot scroll far enough to clear the panel.
            {"parallel": [
                {"camera": {"to_pos": (465, 708), "speed": 24}},
                {"move": "ulrica", "to_pos": _p58(467, 754), "speed": 16},
            ]},
            {"letterbox": True},
            {"wait": 12},
            _say(dm, "210004"),
            _say(dm, "210005"),
            _say(dm, "210006"),
            {"emote": "heretic", "kind": "silence", "frames": 54, "offset_x": 0, "offset_y": -10},
            {"wait": 50},
            {"dir": "heretic", "facing": "right", "sync": True},
            _say(dm, "210007"),
            # Heretic steps right, Ulrica steps up to face him
            {"parallel": [
                {"move": "heretic", "to_pos": _p58_116(641, 550), "speed": 24},
                {"move": "ulrica", "to_pos": _p58(467, 610), "speed": 24},
            ]},
            {"parallel": [
                {"dir": "heretic", "facing": "left"},
                {"dir": "ulrica", "facing": "right"},
            ]},
            _say(dm, "210008"),
            _say(dm, "210009"),
            _say(dm, "210010"),
            _say(dm, "210011"),
            _say(dm, "210012"),
            # Ulrica realizes she may have attacked him -> '!' + steps back
            {"emote": "ulrica", "kind": "exclamation", "frames": 38, "offset_x": 0, "offset_y": -10},
            {"move": "ulrica", "to_pos": _p58(438, 610), "speed": 16, "face_dir": False},
            {"dir": "ulrica", "facing": "right", "sync": True},
            {"wait": 16},
            _say(dm, "210013"),
            _say(dm, "210014"),
            _say(dm, "210015"),
            _say(dm, "210016"),
            # Ulrica steps forward before 210017; Heretic moves up during/after 210018
            {"move": "ulrica", "to_pos": _p58(525, 610), "speed": 22},
            _say(dm, "210017"),
            {"dir": "ulrica", "facing": "up", "sync": True},
            {"move": "heretic", "to_pos": _p58_116(641, 405), "speed": 18, "sync": False},
            _say(dm, "210018"),
            _say(dm, "210019"),
            {"dir": "ulrica", "facing": "left", "sync": True},
            {"move": "ulrica", "to_pos": _p58(409, 610), "speed": 14, "sync": False},
            _say(dm, "210020"),
            {"dir": "heretic", "facing": "left", "sync": True},
            _say(dm, "210021"),
            _say(dm, "210022"),
            # Heretic steps down-left toward Ulrica
            {"move": "heretic", "to_pos": _p58_116(525, 550), "speed": 20},
            _say(dm, "210023"),
            _say(dm, "210024"),
            {"emote": "ulrica", "kind": "exclamation", "frames": 38, "offset_x": 0, "offset_y": -10},
            {"wait": 38},
            {"dir": "ulrica", "facing": "right", "sync": True},
            _say(dm, "210025"),
            _say(dm, "210026"),
            _say(dm, "210027"),
            # Heretic walks down toward exit; Ulrica steps right
            {"parallel": [
                {"move": "heretic", "to_pos": _p58_116(525, 700), "speed": 22},
                {"move": "ulrica", "to_pos": _p58(467, 610), "speed": 18},
            ]},
            {"dir": "heretic", "facing": "up", "sync": True},
            _say(dm, "210028"),
            {"wait": 24},
            {"dir": "ulrica", "facing": "down", "sync": True},
            {"wait": 12},
            _say(dm, "210029"),
            _say(dm, "210030"),
            {"move": "ulrica", "to_pos": _p58(467, 667), "speed": 16},
            _say(dm, "210031"),
            # JP 205.7–206.6: wash out the lab before entering the dark cave.
            # A black fade on the same tick erased the old flash on device.
            {"parallel": [
                {"move": "heretic", "to_pos": _p58_116(467, 832), "speed": 22},
                {"move": "ulrica", "to_pos": _p58(467, 790), "speed": 22},
                {"bgm_fadeout": 60},
            ]},
            {"fade": "out", "rgb": (255, 255, 255), "speed": 5, "layer": 3, "hold": 6},
            _move_map_cmd(1, 9, 9, ebc.DIR_UP),
        ],
    }

    # Chunk 2: sm01 dark_cave_pillar_entrance (208.9..223.9s, dlgs 210032..210037)
    spec_1 = {
        "version": ebc.DEFAULT_VERSION,
        "map_id": 1,
        "base_map_cpk": map_cpk,
        "start_tile": (9, 9),
        "camera": {"pos": (552, 616)},
        "bgm": BGM_VOLCANO1,
        "bgm_fade": 20,
        "fade_in": {"rgb": (0, 0, 0), "speed": 3, "layer": 3, "hold": 8},
        "fade_out": {"rgb": (255, 255, 255), "speed": 3, "layer": 3, "hold": 14},
        "letterbox": False,
        "actors": [
            _obj("fina2", 200010, 1, _p58(552, 494), (58, 58), (0, 0), visible=True, anime_pattern=4, anime_frame=20),
            _npc("lass2", 200011, NPC_LASSWELL, _p64(494, 637), "up", size=(64, 64), visible=True),
            _npc("rain2", 200012, NPC_RAIN, _p64(612, 639), "up", size=(64, 64), visible=True),
        ],
        "steps": [
            {"wait": 8},
            _say(dm, "210032"),
            _say(dm, "210033"),
            {"parallel": [
                {"dir": "rain2", "facing": "left"},
                {"dir": "lass2", "facing": "right"},
            ]},
            _say(dm, "210034"),
            _say(dm, "210035"),
            _say(dm, "210036"),
            {"dir": "rain2", "facing": "up", "sync": True},
            _say(dm, "210037"),
            {"wait": 14},
            {"system_se": 105},
            {"bgm_fadeout": 60},
        ],
    }

    return merge_chunk_specs(
        [
            {"spec": spec_0, "director_eid": 200000, "strip_end_scene": True, "memory": True},
            {"spec": spec_1, "director_eid": 200000, "strip_end_scene": False},
        ],
        extra_res,
        {FN_FINA: assets[FN_FINA]},
        tellers,
    )


# ---------------------------------------------------------------------------
# Scene 3: 397170301 — 제국의 그늘·상급 (297173 sm00..01, 14 dlgs, BGM la202->la108)
# ---------------------------------------------------------------------------

def build_397170301(scene_json: dict[str, Any], _assets: dict[str, bytes]) -> dict[str, Any]:
    dm = _dmap(scene_json)
    tellers = _tellers(scene_json)
    map_cpk = MAP_CPKS[3]

    # Chunk 1: sm00 zoldaad_throne_room (224.5..262.0s, dlgs 210001..210010)
    spec_0 = {
        "version": ebc.DEFAULT_VERSION,
        "map_id": 0,
        "base_map_cpk": map_cpk,
        "start_tile": (8, 9),
        "camera": {"pos": (492, 910)},
        "bgm": BGM_IMPERIAL,
        "bgm_fade": 20,
        "fade_in": {"rgb": (255, 255, 255), "speed": 3, "layer": 3, "hold": 8},
        "fade_out": False,
        "letterbox": False,
        "actors": [
            _npc("sozhe", 200001, NPC_SOZHE, _p58(494, 465), "down", visible=True),
            _npc("aileen", 200002, NPC_AILEEN, _p58(494, 813), "up", visible=True),
            _npc("lazarov", 200003, NPC_LAZAROV, _p58(494, 1432), "up", visible=False),
        ],
        "steps": [
            {"parallel": [
                {"camera": {"to_pos": (492, 780), "speed": 15}},
                {"move": "sozhe", "to_pos": _p58(494, 494), "speed": 12},
            ]},
            _say(dm, "210001"),
            _say(dm, "210002"),
            _say(dm, "210003"),
            {"dir": "aileen", "facing": "down", "sync": True},
            _say(dm, "210004"),
            _say(dm, "210005"),
            # JP 238..243: the carpet is clear during Aileen's departure.
            # Reframe the emperor with the two lit sconces above the thrones.
            {"letterbox": False},
            {"wait": 12},
            {"move": "aileen", "to_pos": _p58(494, 1432), "speed": 36},
            {"hide": "aileen", "sync": True},
            {"camera": {"to_pos": (492, 560), "speed": 24}},
            {"emote": "sozhe", "kind": "silence", "frames": 56, "offset_x": 0, "offset_y": -10},
            {"wait": 30},
            {"letterbox": True},
            {"wait": 12},
            _say(dm, "210006"),
            {"move": "sozhe", "to_pos": _p58(494, 523), "speed": 12},
            {"dir": "sozhe", "facing": "right", "sync": True},
            _say(dm, "210007"),
            {"dir": "sozhe", "facing": "up", "sync": True},
            {"move": "sozhe", "to_pos": _p58(494, 465), "speed": 14},
            _say(dm, "210008"),
            _say(dm, "210009"),
            # Dr. Lazarov walks up from offscreen south; Sozhe turns down
            {"letterbox": False},
            {"wait": 12},
            {"show": "lazarov", "sync": True},
            {"parallel": [
                {"camera": {"to_pos": (492, 780), "speed": 24}},
                {"move": "lazarov", "to_pos": _p58(494, 707), "speed": 26},
            ]},
            {"dir": "sozhe", "facing": "down", "sync": True},
            {"letterbox": True},
            {"wait": 12},
            _say(dm, "210010"),
            {"wait": 12},
            {"bgm_fadeout": 60},
            {"fade": "out", "rgb": (0, 0, 0), "speed": 3, "layer": 3, "hold": 10},
            _move_map_cmd(1, 9, 13, ebc.DIR_UP),
        ],
    }

    # Chunk 2: sm01 castle_guarded_staircase (263.0..271.4s, dlgs 210011..210014)
    spec_1 = {
        "version": ebc.DEFAULT_VERSION,
        "map_id": 1,
        "base_map_cpk": map_cpk,
        "start_tile": (9, 13),
        "camera": {"pos": (552, 777)},
        "bgm": BGM_ARMY,
        "bgm_fade": 15,
        "fade_in": {"rgb": (0, 0, 0), "speed": 3, "layer": 3, "hold": 8},
        "fade_out": {"rgb": (255, 255, 255), "speed": 3, "layer": 3, "hold": 14},
        "letterbox": False,
        "actors": [
            _npc("rain3", 200010, NPC_RAIN, _p64(554, 591), "up", size=(64, 64), visible=True),
            _npc("lass3", 200011, NPC_LASSWELL, _p64(552, 705), "up", size=(64, 64), visible=True),
        ],
        "steps": [
            {"wait": 8},
            _say(dm, "210011"),
            _say(dm, "210012"),
            {"dir": "rain3", "facing": "down", "sync": True},
            _say(dm, "210013"),
            _say(dm, "210014"),
            {"wait": 14},
            {"system_se": 105},
            {"bgm_fadeout": 60},
        ],
    }

    project_scene(map_cpk.name, ebc.load_submaps_from_map_cpk(map_cpk), [spec_0, spec_1])
    return merge_chunk_specs(
        [
            {"spec": spec_0, "director_eid": 200000, "strip_end_scene": True, "memory": True},
            {"spec": spec_1, "director_eid": 200000, "strip_end_scene": False},
        ],
        [],
        {},
        tellers,
    )


# ---------------------------------------------------------------------------
# Scene 4: 397170401 — 제국의 그늘·특급 (297174 sm00..02, 14 dlgs, BGM la104->la301)
# ---------------------------------------------------------------------------

def build_397170401(scene_json: dict[str, Any], _assets: dict[str, bytes]) -> dict[str, Any]:
    dm = _dmap(scene_json)
    tellers = _tellers(scene_json)
    map_cpk = MAP_CPKS[4]

    # Chunk 1: sm00 red_crystal_magitek_chamber (273.0..304.5s, dlgs 210001..210011)
    spec_0 = {
        "version": ebc.DEFAULT_VERSION,
        "map_id": 0,
        "base_map_cpk": map_cpk,
        "start_tile": (9, 16),
        "camera": {"pos": (552, 684)},
        "bgm": BGM_WRONGNESS,
        "bgm_fade": 20,
        "fade_in": {"rgb": (255, 255, 255), "speed": 3, "layer": 3, "hold": 8},
        "fade_out": False,
        "letterbox": False,
        "actors": [
            _npc("sozhe4", 200001, NPC_SOZHE, _p58(555, 958), "up", visible=True),
            _npc("laz4", 200002, NPC_LAZAROV, _p58(578, 1125), "up", visible=True),
        ],
        "steps": [
            {"camera": {"to_pos": (552, 1080), "speed": 26}},
            _say(dm, "210001"),
            {"dir": "sozhe4", "facing": "down", "sync": True},
            _say(dm, "210002"),
            _say(dm, "210003"),
            _say(dm, "210004"),
            _say(dm, "210005"),
            # JP 285.3..287.2s: Lazarov starts north after the emperor steps aside.
            {"move": "sozhe4", "to_pos": _p58(410, 958), "speed": 20, "sync": False},
            {"wait": 34},
            {"move": "laz4", "to_pos": _p58(578, 958), "speed": 22},
            {"parallel": [
                {"dir": "sozhe4", "facing": "left"},
                {"dir": "laz4", "facing": "left"},
            ]},
            _say(dm, "210006"),
            _say(dm, "210007"),
            _say(dm, "210008"),
            _say(dm, "210009"),
            _say(dm, "210010"),
            {"dir": "sozhe4", "facing": "right", "sync": True},
            _say(dm, "210011"),
            {"wait": 12},
            {"bgm_fadeout": 60},
            {"fade": "out", "rgb": (255, 255, 255), "speed": 3, "layer": 3, "hold": 10},
            _move_map_cmd(1, 9, 13, ebc.DIR_RIGHT),
        ],
    }

    # Chunk 2: sm01 lava_castle_corridor (305.0..312.2s, dlgs 210012..210014)
    spec_1 = {
        "version": ebc.DEFAULT_VERSION,
        "map_id": 1,
        "base_map_cpk": map_cpk,
        "start_tile": (9, 13),
        "camera": {"pos": (552, 906)},
        "bgm": BGM_TEMPLE1,
        "bgm_fade": 15,
        "fade_in": {"rgb": (255, 255, 255), "speed": 3, "layer": 3, "hold": 8},
        "fade_out": False,
        "letterbox": False,
        "actors": [
            _npc("rain4", 200010, NPC_RAIN, _p64(491, 927), "right", size=(64, 64), visible=True),
            _npc("lass4", 200011, NPC_LASSWELL, _p64(611, 925), "left", size=(64, 64), visible=True),
        ],
        "steps": [
            {"wait": 8},
            _say(dm, "210012"),
            _say(dm, "210013"),
            {"dir": "lass4", "facing": "up", "sync": True},
            _say(dm, "210014"),
            {"wait": 4},
            {"fade": "out", "rgb": (255, 255, 255), "speed": 6, "layer": 3, "hold": 4},
            _move_map_cmd(2, 9, 13, ebc.DIR_LEFT),
        ],
    }

    # Chunk 3: sm02 lava_arch_corridor (312.2..312.7s brief exploration tail)
    spec_2 = {
        "version": ebc.DEFAULT_VERSION,
        "map_id": 2,
        "base_map_cpk": map_cpk,
        "start_tile": (9, 13),
        "camera": {"pos": (552, 777)},
        "bgm": None,
        "fade_in": {"rgb": (255, 255, 255), "speed": 6, "layer": 3, "hold": 4},
        "fade_out": {"rgb": (255, 255, 255), "speed": 4, "layer": 3, "hold": 10},
        "letterbox": False,
        "actors": [
            _npc("rain4c", 200020, NPC_RAIN, _p64(555, 707), "left", size=(64, 64), visible=True),
        ],
        "steps": [
            # Keep the arch visible through a full 24-tick lava phase.
            {"wait": 32},
            {"system_se": 105},
            {"bgm_fadeout": 60},
        ],
    }

    return merge_chunk_specs(
        [
            {"spec": spec_0, "director_eid": 200000, "strip_end_scene": True},
            {"spec": spec_1, "director_eid": 200000, "strip_end_scene": True, "sparks": True},
            {"spec": spec_2, "director_eid": 200000, "strip_end_scene": False, "sparks": True},
        ],
        [],
        {},
        tellers,
    )


# ---------------------------------------------------------------------------
# Scene 5: 397170501 — 제국의 그늘·각성급 (297175 sm00..01, 29 dlgs, BGM la319->la001)
# ---------------------------------------------------------------------------

def build_397170501(scene_json: dict[str, Any], assets: dict[str, bytes]) -> dict[str, Any]:
    dm = _dmap(scene_json)
    tellers = _tellers(scene_json)
    extra_res = [
        {"id": 1, "name": FN_JAKE},
        {"id": 2, "name": FN_FINA},
    ]
    map_cpk = MAP_CPKS[5]

    # Chunk 1: sm00 zoldaad_crate_storage_std (314.6..389.0s, dlgs 210001..210023)
    spec_0 = {
        "version": ebc.DEFAULT_VERSION,
        "map_id": 0,
        "base_map_cpk": map_cpk,
        "start_tile": (40, 42),
        "camera": {"pos": (2347, 2421)},
        "bgm": BGM_THUNDER_MT,
        "bgm_fade": 20,
        "fade_in": {"rgb": (255, 255, 255), "speed": 3, "layer": 3, "hold": 8},
        "fade_out": False,
        "letterbox": False,
        "actors": [
            _npc("aileen5", 200001, NPC_AILEEN, _p58(2407, 2380), "down", visible=True),
            _obj("jake5", 200002, 1, _p58(2145, 2292), (58, 58), (0, 0), visible=True, anime_pattern=4, anime_frame=20),
        ],
        "steps": [
            {"dir": "jake5", "facing": "right", "sync": True},
            {"parallel": [
                {"move": "jake5", "to_pos": _p58(2289, 2291), "speed": 36},
                {"move": "aileen5", "to_pos": _p58(2407, 2293), "speed": 32},
            ]},
            {"dir": "aileen5", "facing": "left", "sync": True},
            {"wait": 30},
            _say(dm, "210001"),
            _say(dm, "210002"),
            _say(dm, "210003"),
            _say(dm, "210004"),
            {"dir": "jake5", "facing": "down", "sync": True},
            _say(dm, "210005"),
            {"dir": "jake5", "facing": "right", "sync": True},
            _say(dm, "210006"),
            _say(dm, "210007"),
            _say(dm, "210008"),
            _say(dm, "210009"),
            _say(dm, "210010"),
            _say(dm, "210011"),
            # Jake steps back-left right into 210012
            {"move": "jake5", "to_pos": _p58(2289, 2204), "speed": 26},
            {"dir": "jake5", "facing": "left", "sync": True},
            _say(dm, "210012"),
            _say(dm, "210013"),
            _say(dm, "210014"),
            _say(dm, "210015"),
            # Jake steps back toward Aileen
            {"move": "jake5", "to_pos": _p58(2318, 2291), "speed": 20},
            {"dir": "jake5", "facing": "right", "sync": True},
            _say(dm, "210016"),
            _say(dm, "210017"),
            _say(dm, "210018"),
            _say(dm, "210019"),
            _say(dm, "210020"),
            {"dir": "jake5", "facing": "up", "sync": True},
            {"wait": 12},
            _say(dm, "210021"),
            _say(dm, "210022"),
            {"dir": "jake5", "facing": "right", "sync": True},
            {"move": "aileen5", "to_pos": _p58(2378, 2293), "speed": 16},
            _say(dm, "210023"),
            {"wait": 12},
            {"bgm": BGM_PRELUDE, "fade": 30},
            {"fade": "out", "rgb": (255, 255, 255), "speed": 3, "layer": 3, "hold": 10},
            _move_map_cmd(1, 9, 18, ebc.DIR_DOWN),
        ],
    }

    # Chunk 2: sm01 red_crystal_magitek_chamber (389.8..405.4s, dlgs 210024..210029)
    spec_1 = {
        "version": ebc.DEFAULT_VERSION,
        "map_id": 1,
        "base_map_cpk": map_cpk,
        "start_tile": (9, 18),
        "camera": {"pos": (552, 1080)},
        "bgm": None,
        "fade_in": {"rgb": (255, 255, 255), "speed": 3, "layer": 3, "hold": 8},
        # The JP final shot stays on the crystal into the results transition.
        # A separate fade left over a second of black before the client exit.
        "fade_out": False,
        "letterbox": False,
        "actors": [
            _npc("rain5", 200010, NPC_RAIN, _p64(555, 1015), "down", size=(64, 64), visible=True),
            _npc("lass5", 200011, NPC_LASSWELL, _p64(496, 1071), "right", size=(64, 64), visible=True),
            _obj("fina5", 200012, 2, _p58(611, 1073), (58, 58), (0, 0), visible=True, anime_pattern=4, anime_frame=20),
        ],
        "steps": [
            {"dir": "fina5", "facing": "left", "sync": True},
            {"wait": 8},
            _say(dm, "210024"),
            _say(dm, "210025"),
            _say(dm, "210026"),
            _say(dm, "210027"),
            _say(dm, "210028"),
            _say(dm, "210029"),
            {"wait": 18},
            {"bgm_fadeout": 60},
            {"wait": 60},
        ],
    }

    return merge_chunk_specs(
        [
            {"spec": spec_0, "director_eid": 200000, "strip_end_scene": True, "memory": True},
            {"spec": spec_1, "director_eid": 200000, "strip_end_scene": False},
        ],
        extra_res,
        {FN_JAKE: assets[FN_JAKE], FN_FINA: assets[FN_FINA]},
        tellers,
    )


# ---------------------------------------------------------------------------
# Gate 1 Binary / Event / Coords / Teller / Resource Verifier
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
    hdr_g1 = cf.header
    cpk_mode = hdr_g1.get_int(0, "CpkMode")
    cpk_align = hdr_g1.get_int(0, "Align")
    cpk_sorted = hdr_g1.get_int(0, "Sorted")
    if (cpk_mode, cpk_align, cpk_sorted) != (2, 8, 1):
        raise RuntimeError(
            f"{cpk_path.name}: CriWare header mismatch CpkMode={cpk_mode}, Align={cpk_align}, Sorted={cpk_sorted}"
        )
    if cf.itoc is None:
        raise RuntimeError(f"{cpk_path.name}: missing ITOC")
    itoc_cols = cf.itoc.column_types()
    if itoc_cols != [("ID", 5), ("TocIndex", 5)]:
        raise RuntimeError(f"{cpk_path.name}: ITOC columns {itoc_cols} != [('ID', 5), ('TocIndex', 5)]")

    toc_ids = [e.id for e in cf.entries]
    if len(toc_ids) != len(set(toc_ids)):
        raise RuntimeError(f"{cpk_path.name}: duplicate TOC IDs {toc_ids}")

    # Explicit TOC/ITOC bijection verification
    raw_cpk = cpk_path.read_bytes()
    hdr, _, _ = ebc._cpk_inplace._table(raw_cpk, 0)
    toc, _, _ = ebc._cpk_inplace._table(raw_cpk, hdr.value(0, "TocOffset"))
    itoc, _, _ = ebc._cpk_inplace._table(raw_cpk, hdr.value(0, "ItocOffset"))
    t_ids = [toc.value(r, "ID") for r in range(toc.row_count)]
    pairs = [(itoc.value(r, "ID"), itoc.value(r, "TocIndex")) for r in range(itoc.row_count)]
    bijection_ok = (
        len(pairs) == toc.row_count
        and all(0 <= ti < toc.row_count and t_ids[ti] == fid for fid, ti in pairs)
        and len({ti for _, ti in pairs}) == toc.row_count
        and len({fid for fid, _ in pairs}) == toc.row_count
    )
    if not bijection_ok:
        raise RuntimeError(f"{cpk_path.name}: TOC/ITOC bijection check failed")

    pack = cpk.Cpk.load_bytes(raw_cpk, encoding="utf-8")
    files = {e.filename: pack.file_bytes(e.toc_index) for e in pack.file_infos()}
    need = {f"{stem}_event.bin", f"{stem}_event_text.txt", f"{stem}_event_teller.txt", *expected_pngs}
    if set(files) != need:
        raise RuntimeError(f"{cpk_path.name}: file set mismatch: got {sorted(files)}, expected {sorted(need)}")

    for pfn in expected_pngs:
        if not pfn.startswith("c717p_") or len(pfn) > 15:
            raise RuntimeError(f"{cpk_path.name}: custom asset violates prefix/length rule: {pfn!r}")

    raw_bin = files[f"{stem}_event.bin"]
    doc = ebc.decompile_event_bin(raw_bin)
    if ebc.compile_event_bin(doc) != raw_bin:
        raise RuntimeError(f"{cpk_path.name}: decompile/compile roundtrip mismatch")

    submaps = [(m["map_id"], m["width"], m["height"]) for m in doc["maps"]]
    if submaps != expected_submaps:
        raise RuntimeError(f"{cpk_path.name}: submaps {submaps} != {expected_submaps}")

    sm_bounds = {m["map_id"]: (m["width"] * 58, m["height"] * 58) for m in doc["maps"]}
    res_by_id = {r["id"]: r["name"] for r in doc["extra_resources"]}
    png_imgs = {pfn: Image.open(io.BytesIO(files[pfn])).convert("RGBA") for pfn in expected_pngs}

    total_events = 0
    total_cmds = 0
    has_end_scene = False
    bgms_used: list[str] = []
    defined_npc_ids: set[int] = set()
    oob_coords: list[str] = []

    for m in doc["maps"]:
        for ev in m["events"]:
            pg = ev["pages"][0]
            if ev["event_type"] == ebc.EVENT_TYPE_NPC and pg.get("npc_id") is not None:
                defined_npc_ids.add(int(pg["npc_id"]))

    for mid in active_map_ids:
        tm = next(m for m in doc["maps"] if m["map_id"] == mid)
        mw, mh = sm_bounds[mid]
        total_events += len(tm["events"])
        for ev in tm["events"]:
            pg = ev["pages"][0]
            # Check initial actor position strictly inside [0, w*58] x [0, h*58]
            dx, dy = int(ev["disp_x"]), int(ev["disp_y"])
            if not (0 <= dx <= mw and 0 <= dy <= mh):
                oob_coords.append(f"sm{mid} ev{ev['event_id']} init=({dx},{dy}) outside {mw}x{mh}")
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
                panel_visible = False
                if script[-1]["op"] == "end_scene":
                    has_end_scene = True
                for c in script:
                    op = c["op"]
                    if op == "letterbox":
                        panel_visible = bool(c["visible"])
                    if op == "dialogue" and not panel_visible:
                        raise RuntimeError(f"{cpk_path.name}: unframed dialogue {c['text_id']}")
                    if op in ("move_map", "end_scene") and panel_visible:
                        raise RuntimeError(f"{cpk_path.name}: panel still open at {op}")
                    if op == "bgm_fadeout" and c.get("fade_frames", 0) < 60:
                        raise RuntimeError(f"{cpk_path.name}: bgm_fadeout < 60f: {c}")
                    if op == "bgm":
                        acb = str(c["name"])
                        if acb.isdigit() or not acb.endswith(".acb"):
                            raise RuntimeError(f"{cpk_path.name}: non-.acb BGM in 0x0F: {acb!r}")
                        if not (JP_PACK / acb).is_file():
                            raise RuntimeError(f"{cpk_path.name}: missing BGM .acb in JP_PACK: {acb}")
                        bgms_used.append(acb)
                    if op in ("camera", "actor_move") and int(c.get("mode", 0)) == 0 and int(c.get("relative", 0)) == 0:
                        cx, cy = int(c["x"]), int(c["y"])
                        if not (0 <= cx <= mw and 0 <= cy <= mh):
                            oob_coords.append(f"sm{mid} {op}=({cx},{cy}) outside {mw}x{mh}")

    if oob_coords:
        raise RuntimeError(f"{cpk_path.name}: out-of-bounds coords: {oob_coords}")
    if not has_end_scene:
        raise RuntimeError(f"{cpk_path.name}: no director script ends with end_scene")

    raw_text = files[f"{stem}_event_text.txt"].decode("utf-8")
    if _JP_CHAR_RE.search(raw_text):
        raise RuntimeError(f"{cpk_path.name}: Japanese char found in event_text.txt")
    text_lines = [ln for ln in raw_text.split("\r\n") if ln]
    if len(text_lines) != len(expected_rows):
        raise RuntimeError(f"{cpk_path.name}: dialogue row count {len(text_lines)} != expected {len(expected_rows)}")

    raw_teller = files[f"{stem}_event_teller.txt"].decode("utf-8")
    if _JP_CHAR_RE.search(raw_teller):
        raise RuntimeError(f"{cpk_path.name}: Japanese char found in event_teller.txt")
    teller_map: dict[str, str] = {}
    for ln in [x for x in raw_teller.split("\r\n") if x]:
        if ln.count(",") != 1:
            raise RuntimeError(f"{cpk_path.name}: unsafe ASCII comma in event_teller line: {ln!r}")
        tk, tv = ln.split(",", 1)
        teller_map[tk] = tv

    used_tellers: set[str] = set()
    for ln, exp_row in zip(text_lines, expected_rows):
        if ln.count(",") != 1:
            raise RuntimeError(f"{cpk_path.name}: unsafe ASCII comma in event_text line: {ln!r}")
        exp_line = f"{exp_row['row_id']},{ebc.sanitize_ko_text(str(exp_row['ko_event_text']))}"
        if ln != exp_line:
            raise RuntimeError(f"{cpk_path.name}: verbatim mismatch on {exp_row['row_id']}:\n  got: {ln!r}\n  exp: {exp_line!r}")
        for m in _NAME_TAG_RE.finditer(ln):
            nid = m.group(1)
            used_tellers.add(nid)
            if nid not in teller_map:
                raise RuntimeError(f"{cpk_path.name}: <name={nid}> missing from event_teller.txt")
        for m in _NAME_NPC_RE.finditer(ln):
            npcid = int(m.group(1))
            if npcid not in defined_npc_ids and str(npcid) not in teller_map:
                raise RuntimeError(f"{cpk_path.name}: <name_npc={npcid}> not defined in scene NPCs")

    unused_tellers = set(teller_map.keys()) - used_tellers
    if unused_tellers:
        raise RuntimeError(f"{cpk_path.name}: unused teller(s) in event_teller.txt: {sorted(unused_tellers)}")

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
        "teller_rows": len(teller_map),
        "bgms": list(dict.fromkeys(bgms_used)),
        "pngs": expected_pngs,
        "cpk_mode": cpk_mode,
        "align": cpk_align,
        "toc_sorted": True,
        "itoc_columns": itoc_cols,
        "itoc_bijection": True,
        "transition_flags": 0,
        "transition_ops_checked": trans_checked,
        "warn": 0,
        "fail": 0,
    }


# ---------------------------------------------------------------------------
# 4fps / Key-Beat Visual QA + Polish Proof Sheet (Area 717 Top-Mounted 630x1080)
# ---------------------------------------------------------------------------

class _AreaDirProxy:
    """Expose OUT_CPKS_DIR/*.cpk + OUT_717_DIR/* cleanly to qa_story_episode & qa_full_timeline."""

    def __init__(self, base_dir: Path, cpks_dir: Path) -> None:
        self._base = base_dir
        self._cpks = cpks_dir

    def __truediv__(self, name: str) -> Path:
        cand = self._cpks / name
        if cand.is_file():
            return cand
        return self._base / name

    def glob(self, pattern: str):
        seen: dict[str, Path] = {}
        for p in self._base.glob(pattern):
            seen[p.name] = p
        for p in self._cpks.glob(pattern):
            seen[p.name] = p
        return [seen[k] for k in sorted(seen)]

    def is_dir(self) -> bool:
        return self._base.is_dir()

    @property
    def name(self) -> str:
        return self._base.name


def _configure_qa_for_717() -> None:
    """Configure qa_story_episode & qa_full_timeline in memory for 717 (630x1080 -> 406x696, top dlg y<=129)."""
    import qa_full_timeline as ft
    import qa_story_episode as q

    # Isotropic 630x1080 -> 406x696 geometry (world 640x1097.14)
    q.VIDEO_W = 406
    q.VIDEO_H = 696
    q.WORLD_W = 640.0
    q.WORLD_H = 640.0 * 1080.0 / 630.0
    q.SCALE = q.VIDEO_W / q.WORLD_W  # 0.634375

    # Early exploration top-mounted dialogue panel (y <= 200 in 1080p -> y <= 129 in 696p)
    top_border_y = int(round(200.0 * 696.0 / 1080.0))  # 129
    q.STATUS_BAR_H = top_border_y + 4
    q.DIALOGUE_BOX = (10, 0, 396, top_border_y)
    q.DIALOGUE_TEXT_ROI = (16, 22, 390, top_border_y - 6)
    q.BG_MASK_X0, q.BG_MASK_X1 = 46, 360  # exclude soft white flashback vignette border
    q.BG_MASK_Y0, q.BG_MASK_Y1 = top_border_y + 13, 575  # exclude top dlg box & bottom HUD/vignette

    # Fix Chunk 0 white flashback fade-in clamping all Chunk 1 anchors in TimelineAligner
    orig_aligner_init = ft.TimelineAligner.__init__

    def _aligner_init_717(self, t_in, sim_in_f, t_out, sim_out_f, pages, page_row_ids, dlg_records, sim_end_f):
        if dlg_records and sim_in_f > dlg_records[0]["start_frame"]:
            sim_in_f = max(0, min(20, int(dlg_records[0]["start_frame"]) // 2))
        orig_aligner_init(self, t_in, sim_in_f, t_out, sim_out_f, pages, page_row_ids, dlg_records, sim_end_f)

    ft.TimelineAligner.__init__ = _aligner_init_717  # type: ignore[method-assign]

    orig_read_frame = q.VideoIndex.read_frame

    def _read_frame_717(self, video_file: str, sec: float) -> np.ndarray | None:
        raw = orig_read_frame(self, video_file, sec)
        if raw is None:
            return None
        crop = raw[0:1080, 645:1275]
        return cv2.resize(crop, (q.VIDEO_W, q.VIDEO_H), interpolation=cv2.INTER_AREA)

    q.VideoIndex.read_frame = _read_frame_717  # type: ignore[method-assign]

    def _extract_717_frames(
        video: Any,
        scene: dict[str, Any],
        area_dir: Path,
        dt: float = ft.DEFAULT_DT,
        video_crops: dict[str, tuple[int, int]] | None = None,
    ) -> tuple[list[dict[str, Any]], dict[str, Any]]:
        vpath = VIDEO_JP_PATH
        cap = video.cap(str(vpath))
        fps = float(cap.get(cv2.CAP_PROP_FPS) or 59.94)
        total = int(cap.get(cv2.CAP_PROP_FRAME_COUNT) or 0)
        t0 = float(scene["start_sec"])
        t1 = float(scene["end_sec"])
        ts = np.arange(t0, t1 + 1e-6, dt)
        if len(ts) == 0:
            return [], {"video_file": str(vpath), "fps": fps}
        target_indices = [max(0, min(total - 1, int(round(float(t) * fps)))) for t in ts]
        f_start = target_indices[0]
        f_end = target_indices[-1]
        cap.set(cv2.CAP_PROP_POS_FRAMES, f_start)
        frames_out: list[dict[str, Any]] = []
        ptr = 0
        cur_f = f_start
        last_fr: np.ndarray | None = None

        def _append(t_cur: float, fr: np.ndarray, idx_val: int) -> None:
            play = fr[q.BG_MASK_Y0 : q.BG_MASK_Y1, q.BG_MASK_X0 : q.BG_MASK_X1]
            gray = cv2.cvtColor(fr, cv2.COLOR_BGR2GRAY)
            luma = float(gray[q.BG_MASK_Y0 : q.BG_MASK_Y1, q.BG_MASK_X0 : q.BG_MASK_X1].mean())
            bgr_mean = [float(play[:, :, c].mean()) for c in range(3)]
            dlg_roi = fr[8 : top_border_y - 4, 24:382]
            dlg_blue = float(((dlg_roi[:, :, 0].astype(np.int16) - dlg_roi[:, :, 2].astype(np.int16)) > 24).mean())
            frames_out.append({
                "idx": idx_val,
                "t": round(t_cur, 3),
                "frame": fr.copy(),
                "gray": gray,
                "luma": luma,
                "bgr_mean": bgr_mean,
                "dlg_box_open": dlg_blue > 0.40,
                "dlg_blue_frac": dlg_blue,
            })

        while cur_f <= f_end and ptr < len(target_indices):
            ok, raw_fr = cap.read()
            if not ok:
                break
            crop = raw_fr[0:1080, 645:1275]
            fr = cv2.resize(crop, (q.VIDEO_W, q.VIDEO_H), interpolation=cv2.INTER_AREA)
            last_fr = fr
            while ptr < len(target_indices) and target_indices[ptr] <= cur_f:
                _append(float(ts[ptr]), fr, ptr)
                ptr += 1
            cur_f += 1
        while ptr < len(target_indices) and last_fr is not None:
            _append(float(ts[ptr]), last_fr, ptr)
            ptr += 1
        vis_lumas = [s["luma"] for s in frames_out if 18.0 <= s["luma"] <= 220.0]
        med_luma = float(np.median(vis_lumas)) if vis_lumas else 60.0
        return frames_out, {
            "video_file": str(vpath),
            "fallback_en": False,
            "fps": fps,
            "sample_count": len(frames_out),
            "median_luma": round(med_luma, 2),
        }

    ft.extract_scene_frames = _extract_717_frames  # type: ignore[assignment]

    ft.extract_scene_frames = _extract_717_frames  # type: ignore[assignment]


def run_visual_qa() -> dict[str, Any]:
    import qa_full_timeline as ft
    import qa_story_episode as q

    _configure_qa_for_717()
    proxy = _AreaDirProxy(OUT_717_DIR, OUT_CPKS_DIR)
    video = q.VideoIndex(OUT_717_DIR)
    resolver = q.BaseMapResolver(OUT_717_DIR, JP_PACK, area=717)
    map_cache = q.MapCache(JP_PACK)
    sprite_cache = q.SpriteCache(JP_PACK)
    dialogue_anchors = q.load_dialogue_json_anchors(717)
    events_by_scene, _ = ft.load_events_30fps(OUT_717_DIR, OUT_717_DIR / "events_30fps.json")
    video_crops = ft.load_video_crops(OUT_717_DIR)

    QA_REPORT_DIR.mkdir(parents=True, exist_ok=True)
    QA_FT_DIR.mkdir(parents=True, exist_ok=True)
    tmp_crops = QA_FT_DIR / "_tmp_crops"
    tmp_crops.mkdir(parents=True, exist_ok=True)

    g2_results = []
    g3_results = []
    for i, sid in enumerate(SCENE_IDS, 1):
        sc = dict(video.scenes[sid])
        rec = q.qa_scene(sc, proxy, resolver, map_cache, sprite_cache, video, dialogue_anchors=dialogue_anchors)  # type: ignore[arg-type]
        rec["_video_file"] = sc["video_file"]
        g2_results.append(rec)

        rep, _strips = ft.audit_scene_full_timeline(
            scene=sc,
            area_dir=proxy,  # type: ignore[arg-type]
            resolver=resolver,
            map_cache=map_cache,
            sprite_cache=sprite_cache,
            video=video,
            dialogue_anchors=dialogue_anchors,
            crops_dir=tmp_crops,
            dt=ft.DEFAULT_DT,
            debug=False,
            events_30fps=events_by_scene.get(sid),
            video_crops=video_crops,
        )
        g3_results.append(rep)
        tl = rep.get("timeline") or {}
        print(
            f"[QA {i}/5] {sid}: G2={rec['status']} (beats={len(rec['beats'])}) | "
            f"G3={rep['status']} samples={tl.get('samples_checked', 0)}/{tl.get('samples_total', 0)} "
            f"flags={len(rep.get('discrepancies') or [])} {rep.get('counts_by_type') or {}}",
            flush=True,
        )

    # Generate polish_proof_sheet.png (5 scenes x 3 key beats: early / mid / late -> [JP | SIM] pairs)
    tw, th = 220, 377
    pad = 10
    hdr_h = 46
    pair_w = pad * 3 + tw * 2
    card_h = hdr_h + pad * 2 + th
    cols = 3
    card_w = pair_w
    title_h = 64
    canvas_w = pad + cols * (card_w + pad)
    canvas_h = title_h + pad + len(g2_results) * (card_h + pad)
    canvas = np.full((canvas_h, canvas_w, 3), 24, dtype=np.uint8)

    cv2.putText(
        canvas,
        "Area 717 (Shadow of the Empire) Full-Episode Polish Proof Sheet (5 Scenes: JP Video vs 60fps Compiled SIM)",
        (14, 28),
        cv2.FONT_HERSHEY_SIMPLEX,
        0.58,
        (255, 255, 255),
        2,
        cv2.LINE_AA,
    )
    cv2.putText(
        canvas,
        "Columns: Start / Mid / End Key Beats   Each Pair: Left = JP 1080p Viewport (630x1080) | Right = 60fps Compiled SIM",
        (14, 50),
        cv2.FONT_HERSHEY_SIMPLEX,
        0.42,
        (180, 210, 240),
        1,
        cv2.LINE_AA,
    )

    status_col = {"PASS": (70, 210, 90), "WARN": (30, 185, 245), "FAIL": (60, 60, 245)}
    g3_by_sid = {r["scene_id"]: r for r in g3_results}

    for r_idx, r in enumerate(g2_results):
        sid = r["scene_id"]
        beats = r.get("beats") or []
        picked = []
        if beats:
            idxs = [0, len(beats) // 2, len(beats) - 1]
            for bi in idxs:
                picked.append(beats[bi])
        g2_st = r.get("status", "FAIL")
        g3_st = g3_by_sid[sid].get("status", "?")
        bcol = status_col.get(g2_st, (160, 160, 160))

        for c_idx in range(cols):
            x0 = pad + c_idx * (card_w + pad)
            y0 = title_h + pad + r_idx * (card_h + pad)
            cv2.rectangle(canvas, (x0, y0), (x0 + card_w, y0 + card_h), (38, 38, 42), -1)
            cv2.rectangle(canvas, (x0, y0), (x0 + card_w, y0 + card_h), bcol, 2)
            cv2.rectangle(canvas, (x0 + 2, y0 + 2), (x0 + card_w - 2, y0 + hdr_h), (52, 52, 58), -1)

            b = picked[c_idx] if c_idx < len(picked) else None
            bkind = b.get("kind", "?") if b else "?"
            t_v = b.get("video_sec", 0.0) if b else 0.0
            t_s = b.get("sim_sec", 0.0) if b else 0.0
            ncc = b.get("bg_ncc") if b else None
            ncc_str = f"ncc={ncc:.2f}" if isinstance(ncc, (int, float)) else "ncc=?"
            cv2.putText(
                canvas,
                f"{sid} St{r.get('stage')} [{bkind}] | G2:{g2_st} G3:{g3_st}",
                (x0 + 8, y0 + 19),
                cv2.FONT_HERSHEY_SIMPLEX,
                0.40,
                (255, 255, 255),
                1,
                cv2.LINE_AA,
            )
            cv2.putText(
                canvas,
                f"JP t={t_v:.2f}s | SIM t={t_s:.2f}s | {ncc_str}",
                (x0 + 8, y0 + 38),
                cv2.FONT_HERSHEY_SIMPLEX,
                0.38,
                (205, 225, 255),
                1,
                cv2.LINE_AA,
            )

            fy = y0 + hdr_h + pad
            jx = x0 + pad
            sx = x0 + pad * 2 + tw
            if b is not None and "_sim_frame" in b:
                jp_fr = video.read_frame(r["_video_file"], float(b["video_sec"]))
                sim_fr = b["_sim_frame"]
                jp_th = cv2.resize(jp_fr, (tw, th), interpolation=cv2.INTER_AREA) if jp_fr is not None else np.zeros((th, tw, 3), np.uint8)
                sim_th = cv2.resize(sim_fr, (tw, th), interpolation=cv2.INTER_AREA)
            else:
                jp_th = np.zeros((th, tw, 3), np.uint8)
                sim_th = np.zeros((th, tw, 3), np.uint8)
            canvas[fy : fy + th, jx : jx + tw] = jp_th
            canvas[fy : fy + th, sx : sx + tw] = sim_th
            cv2.rectangle(canvas, (jx, fy), (jx + tw, fy + th), (95, 95, 95), 1)
            cv2.rectangle(canvas, (sx, fy), (sx + tw, fy + th), (95, 95, 95), 1)
            cv2.putText(canvas, "JP", (jx + 5, fy + 16), cv2.FONT_HERSHEY_SIMPLEX, 0.45, (0, 255, 255), 1, cv2.LINE_AA)
            cv2.putText(canvas, "SIM", (sx + 5, fy + 16), cv2.FONT_HERSHEY_SIMPLEX, 0.45, (0, 255, 255), 1, cv2.LINE_AA)

    proof_path = QA_FT_DIR / "polish_proof_sheet.png"
    cv2.imwrite(str(proof_path), canvas)

    # Clean temporary frame dumps
    shutil.rmtree(tmp_crops, ignore_errors=True)

    g2_clean = []
    for r in g2_results:
        row = {k: v for k, v in r.items() if not k.startswith("_")}
        row["beats"] = [{k: v for k, v in b.items() if not k.startswith("_")} for b in r.get("beats", [])]
        g2_clean.append(row)
    (QA_REPORT_DIR / "gate2_717_report.json").write_text(
        json.dumps({"area_id": 717, "scenes": g2_clean}, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )
    (QA_FT_DIR / "full_timeline_report.json").write_text(
        json.dumps({"area_id": 717, "scenes": g3_results}, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )
    return {
        "proof_sheet": str(proof_path),
        "g2_statuses": {r["scene_id"]: r["status"] for r in g2_clean},
        "g3_statuses": {r["scene_id"]: r["status"] for r in g3_results},
    }


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--out-dir", type=Path, default=OUT_CPKS_DIR, help=f"Output directory (default: {OUT_CPKS_DIR})")
    ap.add_argument("--maps", type=Path, help="Read the 717 map CPKs from this directory")
    ap.add_argument("--qa", action="store_true", help="Run 4fps/key-beat visual QA and generate polish_proof_sheet.png")
    ap.add_argument("--no-device", action="store_true", help="Gate 1 offline verification mode (no ADB)")
    args = ap.parse_args()

    if args.maps:
        MAP_CPKS.update({f: args.maps / p.name for f, p in MAP_CPKS.items()})
        if ebc.load_submaps_from_map_cpk(MAP_CPKS[3]) != [(0, 33, 43), (1, 49, 45)]:
            raise ValueError("--maps requires the integrated 717 castle, not the padded capture")
    scenes_by_id = load_dialogues()
    assets = build_custom_assets()
    out_dir: Path = args.out_dir
    out_dir.mkdir(parents=True, exist_ok=True)

    submaps = {f: ebc.load_submaps_from_map_cpk(MAP_CPKS[f]) for f in range(1, 6)}

    jobs: list[tuple[str, dict[str, Any], Path, list[str], int, list[int]]] = [
        ("397170101", build_397170101(scenes_by_id["397170101"], assets), TEMPLATE_5FILE, [FN_FINA, FN_POSE], 1, [0, 1, 2, 3, 4, 5]),
        ("397170201", build_397170201(scenes_by_id["397170201"], assets), TEMPLATE_4FILE, [FN_FINA], 2, [0, 1]),
        ("397170301", build_397170301(scenes_by_id["397170301"], assets), TEMPLATE_3FILE, [], 3, [0, 1]),
        ("397170401", build_397170401(scenes_by_id["397170401"], assets), TEMPLATE_3FILE, [], 4, [0, 1, 2]),
        ("397170501", build_397170501(scenes_by_id["397170501"], assets), TEMPLATE_5FILE, [FN_JAKE, FN_FINA], 5, [0, 1]),
    ]

    total_rows = 0
    expected_total = 0
    scene_reports: list[dict[str, Any]] = []
    for stem, doc, tpl, pngs, floor, active_mids in jobs:
        cpk_out = ebc.build_scene_cpk(stem, doc, out_dir / f"{stem}.cpk", template_cpk=tpl)
        rep = verify_cpk_gate1(cpk_out, stem, pngs, submaps[floor], active_mids, scenes_by_id[stem]["dialogue"])
        scene_reports.append(rep)
        total_rows += rep["text_rows"]
        expected_total += len(scenes_by_id[stem]["dialogue"])
        print(f"PASS {stem}.cpk:", json.dumps(rep, ensure_ascii=False))

    # Global CCTextureCache collision check across all 5 scene CPKs + 5 map CPKs + JP base CPKs
    tex_seen: dict[str, tuple[str, str]] = {}
    for cp in list(MAP_CPKS.values()) + [out_dir / f"{stem}.cpk" for stem, *_ in jobs]:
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

    if total_rows != 123 or total_rows != expected_total:
        raise RuntimeError(f"Dialogue count mismatch: compiled {total_rows} != expected {expected_total} (target 123)")

    QA_REPORT_DIR.mkdir(parents=True, exist_ok=True)
    gate1_summary = {
        "area_id": 717,
        "mode": "no_device",
        "verdict": "PASS",
        "scenes_passed": len(scene_reports),
        "scenes_total": len(jobs),
        "WARN": 0,
        "FAIL": 0,
        "dialogue_lines_verified": total_rows,
        "unique_custom_pngs": sorted(k for k in tex_seen if k.startswith("c717p_")),
        "cctexturecache_collisions": 0,
        "scenes": scene_reports,
    }
    report_path = QA_REPORT_DIR / "gate1_717_report.json"
    report_path.write_text(json.dumps(gate1_summary, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")

    print(
        f"\nALL 5 AREA-717 CPKs VERIFIED "
        f"({total_rows}/123 verbatim KO dialogues, WARN=0, FAIL=0, 0 JP chars, 0 ASCII commas, "
        f"0 transition flags, 0 CCTextureCache collisions) -> {report_path}"
    )

    if args.qa:
        qa_res = run_visual_qa()
        print("VISUAL QA RESULT:", json.dumps(qa_res, ensure_ascii=False))


if __name__ == "__main__":
    main()
