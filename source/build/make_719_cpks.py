#!/usr/bin/env python3
"""
Area 719 (빛과 그림자의 제국, Early Exploration) 1:1 Archival Scene CPK Builder.

Constructs all 5 scene CPKs (397190101.cpk .. 397190501.cpk) wired 1:1 to custom maps
29719100.cpk .. 29719500.cpk in build/out/story_reconstruct/719/.

Usage:
  PYTHONIOENCODING=utf-8 python -I -X utf8 build/make_719_cpks.py
  PYTHONIOENCODING=utf-8 python -I -X utf8 build/make_719_cpks.py --qa
"""

from __future__ import annotations

import argparse
import io
import json
import re
import struct
import sys
import unicodedata
from pathlib import Path
from typing import Any

import cv2
import numpy as np
from PIL import Image, ImageDraw

ROOT = Path(__file__).resolve().parents[1]
TOOLS_DIR = ROOT / "tools"
if str(TOOLS_DIR) not in sys.path:
    sys.path.insert(0, str(TOOLS_DIR))
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

import event_bin_compiler as ebc
from story_backgrounds.native_castle import project_scene

try:
    import qa_story_episode as qse
except ImportError:  # (C-2) QA-only module excluded from release
    class _MissingQse:
        def __getattr__(self, name: str):
            raise ImportError("(C-2) tools/qa_story_episode.py required")

    qse = _MissingQse()  # type: ignore[assignment]


def _lazy_import(name: str):
    try:
        return __import__(name)
    except ImportError as exc:
        raise ImportError(f"(C-2) tools/{name}.py required") from exc

JP_PACK = Path(r"D:\Downloads\ffbejpdata\ffbejpdata")
OUT_DIR = ROOT / "build" / "out" / "story_reconstruct" / "719"
R18_MAPS = ROOT / "build/out/v028/story-r18/src/build/out/story_reconstruct/_consolidated_bundle/cpks"
MAP_DIR: Path | None = None  # The integrated scene builder supplies its map directory via OUT_DIR.
WIRING_JSON = ROOT / "build" / "out" / "story_reconstruct" / "711" / "early_exploration_wiring.json"
DLG_JSON = ROOT / "translations" / "story-reconstruct" / "719_dialogues.json"
VINDEX_JSON = OUT_DIR / "stages_video_index.json"
MAP_SUMMARY_JSON = OUT_DIR / "map_build_summary.json"
QA_OUT_DIR = OUT_DIR / "qa_full_timeline"

# Clean CriWare templates matched to exact custom PNG count
TEMPLATE_3PNG = JP_PACK / "111020220.cpk"     # 3 PNGs -> 397190401
TEMPLATE_4PNG = JP_PACK / "11201060611.cpk"   # 4 PNGs -> 397190101
TEMPLATE_5PNG = JP_PACK / "171010803.cpk"     # 5 PNGs -> 397190201, 397190301
TEMPLATE_6PNG = JP_PACK / "1630101001.cpk"    # 6 PNGs -> 397190501

# Custom c719p_ sprite sheets (all <= 14 chars, 0 collision with base/map_common)
FN_FINA = "c719p_fina.png"
FN_NICH = "c719p_nich.png"
FN_LID = "c719p_lid.png"
FN_JAKE = "c719p_jake.png"
FN_POSE = "c719p_pose.png"
FN_RAIN = "c719p_rain.png"
FN_LASS = "c719p_lass.png"

IMG_FINA = 30001
IMG_NICH = 30002
IMG_LID = 30003
IMG_JAKE = 30004
IMG_POSE = 30005
IMG_RAIN = 30006
IMG_LASS = 30007

RES_MAP = {
    FN_FINA: IMG_FINA,
    FN_NICH: IMG_NICH,
    FN_LID: IMG_LID,
    FN_JAKE: IMG_JAKE,
    FN_POSE: IMG_POSE,
    FN_RAIN: IMG_RAIN,
    FN_LASS: IMG_LASS,
}

# Verified native npc1.cpk NPC IDs
NPC_SHERA = 100003200     # 58x58
NPC_AMELIA = 100003300    # 58x58
NPC_WILHELM = 100003500   # 58x58
NPC_ABEL = 100003600      # 58x58
NPC_GRACE = 100003700     # 58x58
NPC_JEAN = 100003800      # 58x58
NPC_SOLDIER = 200100140   # 58x58 copper Zoldaad soldier

# Verified JP .acb BGM filenames (no numeric IDs in 0x0F bgm)
BGM_MACHINE = "la321_dungeon_machine1.acb"           # 400321
BGM_RUINS = "la317_dungeon_ruins1.acb"               # 400317
BGM_THUNDER = "la319_dungeon_thunder_mountains1.acb" # 400319
BGM_GRANDNAV = "la105_event_grandnavigation.acb"     # 400105
BGM_ARMY = "la108_event_army.acb"                    # 400108
BGM_GRASS = "la305_dungeon_grass1.acb"               # 400305
BGM_SIREN = "la325_dungeon_sirentower1.acb"          # 400325
BGM_BARREN = "la318_dungeon_barren1.acb"             # 400318

SWITCH_501 = 19100031

DIR_CODES = {"down": 0, "up": 1, "left": 2, "right": 3}

EXPECTED_DLG_COUNTS = {
    "397190101": 15,
    "397190201": 37,
    "397190301": 50,
    "397190401": 41,
    "397190501": 37,
}

EXPECTED_BGMS = {
    "397190101": [BGM_MACHINE, BGM_RUINS],
    "397190201": [BGM_THUNDER, BGM_RUINS, BGM_GRANDNAV],
    "397190301": [BGM_GRASS, BGM_GRANDNAV, BGM_ARMY, BGM_RUINS],
    "397190401": [BGM_RUINS, BGM_SIREN, BGM_ARMY, BGM_MACHINE, BGM_BARREN],
    "397190501": [BGM_BARREN, BGM_ARMY],
}


# ---------------------------------------------------------------------------
# Coordinate & actor specification helpers
# ---------------------------------------------------------------------------

def _p58(cx: int, cy: int) -> tuple[int, int]:
    """Convert visual center (cx, cy) to top-left disp_x/disp_y for 58x58 (1.86x ~ 108px) sprite."""
    return int(round(cx - 54)), int(round(cy - 54))


def _p64(cx: int, cy: int) -> tuple[int, int]:
    """Convert visual center (cx, cy) to top-left disp_x/disp_y for 64x64 (1.86x ~ 119px) sprite."""
    return int(round(cx - 60)), int(round(cy - 64))


def _npc(
    name: str,
    npc_id: int,
    pos: tuple[int, int],
    *,
    facing: str = "down",
    visible: bool = True,
    layer: int = 2,
    big64: bool = False,
    teller_id: int | None = None,
) -> dict[str, Any]:
    px, py = _p64(*pos) if big64 else _p58(*pos)
    d: dict[str, Any] = {
        "name": name,
        "kind": "npc",
        "npc_id": int(npc_id),
        "pos": (px, py),
        "dir": facing,
        "size": (64, 64) if big64 else (58, 58),
        "visible": visible,
        "layer": int(layer),
    }
    if teller_id is not None:
        d["teller_id"] = int(teller_id)
    return d


def _obj(
    name: str,
    image_id: int,
    pos: tuple[int, int],
    *,
    facing: str = "down",
    visible: bool = True,
    layer: int = 2,
    image_x: int = 0,
    image_y: int | None = None,
    allow_dir_row: bool = True,
    width: int = 58,
    height: int = 58,
    teller_id: int | None = None,
) -> dict[str, Any]:
    px, py = _p58(*pos)
    iy = 0 if allow_dir_row else int(image_y or 0)
    d: dict[str, Any] = {
        "name": name,
        "kind": "object",
        "image_id": int(image_id),
        "pos": (px, py),
        "dir": facing if allow_dir_row else "down",
        "visible": visible,
        "layer": int(layer),
        "size": (int(width), int(height)),
        "image_x": int(image_x),
        "image_y": iy,
        "anime_setting": 0,
        "allow_dir_row": allow_dir_row,
    }
    if teller_id is not None:
        d["teller_id"] = int(teller_id)
    return d


def _cam(cx: int, cy: int, speed: int = 0) -> dict[str, Any]:
    return {"camera": {"to_pos": (int(cx), int(cy)), "speed": int(speed)}}


def _move_to(actor: str, cx: int, cy: int, *, speed: int = 12, big64: bool = False,
             axis_order: int = 0, face_dir: bool = True, sync: bool = False) -> dict[str, Any]:
    px, py = _p64(cx, cy) if big64 else _p58(cx, cy)
    return {
        "move": actor,
        "to_pos": (px, py),
        "speed": int(speed),
        "axis_order": int(axis_order),
        "face_dir": face_dir,
        "sync": sync,
    }


def _tp(actor: str, cx: int, cy: int, *, big64: bool = False) -> dict[str, Any]:
    px, py = _p64(cx, cy) if big64 else _p58(cx, cy)
    return {"teleport": actor, "to_pos": (px, py), "sync": False}


def _ssbp_on() -> dict[str, Any]:
    return {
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
    }


def _ssbp_off() -> dict[str, Any]:
    return {"raw_cmd": {"op": "stop_ssbp", "effect_id": 1222}}


def _move_map_cmd(target_map: int, cx: int, cy: int, facing: str = "down") -> dict[str, Any]:
    tx = int(cx) // 58 if cx >= 40 else int(cx)
    ty = int(cy) // 58 if cy >= 40 else int(cy)
    return {
        "raw_cmd": {
            "op": "move_map",
            "map_id": int(target_map),
            "x": tx,
            "y": ty,
            "dir": DIR_CODES[facing],
        }
    }


def _switch_cmd(switch_id: int, enable: int) -> dict[str, Any]:
    return {"raw_cmd": {"op": "set_switch", "switch_id": int(switch_id), "enable": int(enable)}}


# ---------------------------------------------------------------------------
# Custom sprite & pose sheet builders (0 zero-alpha cells)
# ---------------------------------------------------------------------------

def _assert_no_empty_cells(rgba_img: Image.Image, cw: int = 58, ch: int = 58, label: str = "") -> None:
    arr = np.array(rgba_img)
    h, w = arr.shape[:2]
    assert w % cw == 0 and h % ch == 0, f"{label}: size {w}x{h} not multiple of {cw}x{ch}"
    for r in range(h // ch):
        for c in range(w // cw):
            cell = arr[r * ch:(r + 1) * ch, c * cw:(c + 1) * cw]
            if int(cell[:, :, 3].max()) == 0:
                raise AssertionError(f"{label}: zero-alpha cell at row={r}, col={c}")


def _pack_walk_sheet(raw_png: bytes, label: str) -> bytes:
    src = Image.open(io.BytesIO(raw_png)).convert("RGBA")
    # Rows 0..3 contain repeated idle cells. 16..19 hold the matching walk.
    out = Image.new("RGBA", (348, 232), (0, 0, 0, 0))
    for r in range(4):
        for c in range(6):
            band = 16 if c or label == FN_JAKE else 0
            sx0, sy0 = c * 64, (band + r) * 64
            cell = src.crop((sx0, sy0, sx0 + 64, sy0 + 64)).resize((58, 58), Image.Resampling.LANCZOS)
            out.paste(cell, (c * 58, r * 58))
    _assert_no_empty_cells(out, 58, 58, label=label)
    buf = io.BytesIO()
    out.save(buf, format="PNG")
    return buf.getvalue()


def _build_grace_aim_cell(grace_png: bytes) -> Image.Image:
    """JP 36.85s: braced stance, elbow at chest height and barrel just below the visor."""
    src = Image.open(io.BytesIO(grace_png)).convert("RGBA")
    if src.size != (232, 232):
        raise ValueError("Unexpected Grace walk sheet")
    # Use the open stance from the right-facing walk. Anchor the arm at the
    # shoulder, not the rightmost opaque pixel (which belongs to the shadow).
    base = src.crop((58, 174, 116, 232))
    draw = ImageDraw.Draw(base, "RGBA")
    draw.polygon([(25, 21), (31, 21), (35, 23), (40, 21), (42, 25),
                  (35, 28), (26, 26)], fill="#25152b")
    draw.rectangle((27, 22, 31, 24), fill="#a12645")
    draw.line([(28, 22), (31, 22), (35, 24)], fill="#ffc9a6", width=2)
    draw.rectangle((35, 23, 38, 26), fill="#176359")
    draw.polygon([(36, 22), (39, 19), (44, 17), (51, 19), (51, 22),
                  (44, 22), (43, 26), (40, 26), (40, 23)], fill="#171a28")
    draw.line([(38, 22), (42, 20), (47, 20)], fill="#257b72", width=2)
    draw.line([(43, 18), (47, 18), (50, 20)], fill="#a2bebd", width=2)
    draw.rectangle((49, 19, 51, 20), fill="#eefffa")
    return base


def _build_collapsed_soldier_cell(sol_png: bytes, *, flip: bool = False) -> Image.Image:
    """Build fallen copper Zoldaad soldier cell (58x58) from native npc200100140.png."""
    src = Image.open(io.BytesIO(sol_png)).convert("RGBA")
    # Row 2 = facing left (when not flipped), Row 3 = facing right
    row = 3 if flip else 2
    cell = src.crop((0, row * 58, 58, (row + 1) * 58))
    rot = cell.transpose(Image.Transpose.ROTATE_270 if flip else Image.Transpose.ROTATE_90)

    # Crop tight bounding box and place low on ground with subtle shadow
    bbox = rot.getbbox()
    assert bbox is not None
    trimmed = rot.crop(bbox)
    tw, th = trimmed.size
    if tw > 52 or th > 40:
        scale = min(52 / tw, 40 / th)
        trimmed = trimmed.resize((max(1, int(tw * scale)), max(1, int(th * scale))), Image.Resampling.LANCZOS)
        tw, th = trimmed.size

    out = Image.new("RGBA", (58, 58), (0, 0, 0, 0))
    draw = ImageDraw.Draw(out, "RGBA")
    ox = (58 - tw) // 2
    oy = max(14, 48 - th)
    draw.ellipse((max(2, ox - 2), oy + th - 6, min(56, ox + tw + 2), min(56, oy + th + 3)), fill=(0, 0, 0, 115))
    out.paste(trimmed, (ox, oy), trimmed)
    return out


def _extract_cpk_entries(cpk_path: Path, targets: set[str]) -> dict[str, bytes]:
    g1 = _lazy_import("qa_story_gate1")
    c = g1.CpkFile(cpk_path)
    out: dict[str, bytes] = {}
    for e in c.entries:
        if e.filename in targets:
            out[e.filename] = g1.entry_content(c, e)
    missing = targets - set(out.keys())
    if missing:
        raise KeyError(f"{cpk_path.name} missing entries: {sorted(missing)}")
    return out


def build_custom_assets() -> dict[str, bytes]:
    mc_files = _extract_cpk_entries(
        JP_PACK / "map_common.cpk",
        {
            "map_character1.png",
            "map_character2.png",
            "map_character3.png",
            "map_character4.png",
            "map_character5.png",
            "map_character7.png",
        },
    )
    npc_files = qse.extract_cpk_files(
        JP_PACK / "npc1.cpk",
        {f"npc{NPC_GRACE}.png", f"npc{NPC_SOLDIER}.png"},
    )

    assets: dict[str, bytes] = {
        FN_RAIN: _pack_walk_sheet(mc_files["map_character1.png"], label=FN_RAIN),
        FN_LASS: _pack_walk_sheet(mc_files["map_character2.png"], label=FN_LASS),
        FN_FINA: _pack_walk_sheet(mc_files["map_character3.png"], label=FN_FINA),
        FN_NICH: _pack_walk_sheet(mc_files["map_character4.png"], label=FN_NICH),
        FN_LID: _pack_walk_sheet(mc_files["map_character5.png"], label=FN_LID),
        FN_JAKE: _pack_walk_sheet(mc_files["map_character7.png"], label=FN_JAKE),
    }

    pose_sheet = Image.new("RGBA", (174, 58), (0, 0, 0, 0))
    pose_sheet.paste(_build_grace_aim_cell(npc_files[f"npc{NPC_GRACE}.png"]), (0, 0))
    pose_sheet.paste(_build_collapsed_soldier_cell(npc_files[f"npc{NPC_SOLDIER}.png"], flip=False), (58, 0))
    pose_sheet.paste(_build_collapsed_soldier_cell(npc_files[f"npc{NPC_SOLDIER}.png"], flip=True), (116, 0))
    _assert_no_empty_cells(pose_sheet, 58, 58, label=FN_POSE)
    buf = io.BytesIO()
    pose_sheet.save(buf, format="PNG")
    assets[FN_POSE] = buf.getvalue()
    return assets


# ---------------------------------------------------------------------------
# Verbatim dialogue loading & width/ASCII validation
# ---------------------------------------------------------------------------

_JP_RE = re.compile(r"[\u3040-\u30ff\u4e00-\u9fff]")


def _visual_width_chars(line: str) -> int:
    clean = re.sub(r"<[^>]+>", "", line)
    return len(clean)


def load_area719_dialogues() -> dict[str, dict[str, Any]]:
    raw = json.loads(DLG_JSON.read_text(encoding="utf-8"))
    by_scene: dict[str, dict[str, Any]] = {}
    for sc in raw["scenes"]:
        sid = str(sc["scene_id"])
        dlgs: dict[int, dict[str, Any]] = {}
        for row in sc["dialogue"]:
            tid = int(row["id"])
            ko_ev = str(row["ko_event_text"])
            # Strip trailing <wait=NNN> to pass into compile_scene_spec cleanly and reconstruct identical text
            m_wait = re.search(r"<wait=(\d+)>\s*$", ko_ev)
            wait_tail = int(m_wait.group(1)) if m_wait else 140
            body_with_tag = ko_ev[: m_wait.start()] if m_wait else ko_ev
            plain = re.sub(r"<[^>]+>", "", body_with_tag.replace("<br>", "\n"))
            if "," in plain:
                raise ValueError(f"{sid} {tid}: ASCII comma found in dialogue: {plain!r}")
            if _JP_RE.search(plain):
                raise ValueError(f"{sid} {tid}: JP char leaked into KO dialogue: {plain!r}")
            for ln in plain.split("\n"):
                if _visual_width_chars(ln) > 25:
                    raise ValueError(f"{sid} {tid}: line width {_visual_width_chars(ln)} > 25: {ln!r}")
            dlgs[tid] = {
                "id": tid,
                "body": body_with_tag,
                "wait_tail": wait_tail,
                "ko_event_text": ko_ev,
                "speaker_tag": row.get("speaker_tag"),
                "speaker": row.get("speaker"),
                "t_start": float(row["t_start"]),
                "t_end": float(row["t_end"]),
            }
        tellers = {int(k): str(v["ko"]) for k, v in (sc.get("event_teller") or {}).items()}
        by_scene[sid] = {"scene": sc, "dlgs": dlgs, "tellers": tellers}
    return by_scene


def _say(dlg_map: dict[int, dict[str, Any]], tid: int, *, wait_tail: int | None = None, sync: bool = True) -> dict[str, Any]:
    row = dlg_map[tid]
    wt = int(wait_tail) if wait_tail is not None else int(row["wait_tail"])
    return {
        "text_id": tid,
        "say": row["body"],
        "wait_tail": wt,
        "sync": sync,
    }


# ---------------------------------------------------------------------------
# Multi-chunk merger (supports revisited submap pages via switch_id)
# ---------------------------------------------------------------------------

def merge_chunk_specs(
    chunks: list[dict[str, Any]],
    submaps: list[tuple[int, int, int]],
    *,
    extra_resources: list[dict[str, Any]],
    tellers: dict[int, str],
) -> tuple[bytes, bytes, bytes, dict[str, Any]]:
    """Compile ordered cutscene chunks across submaps (including revisited submaps via switch)."""
    assert chunks, "Need at least one chunk"
    start_chunk = chunks[0]
    start_map = int(start_chunk["target_map"])
    sp0 = start_chunk.get("start_pos", (0, 0))
    start_x = int(sp0[0]) // 58
    start_y = int(sp0[1]) // 58

    all_text_rows: list[tuple[int, str]] = []
    seen_tids: set[int] = set()
    map_directors: dict[int, list[dict[str, Any]]] = {}
    map_actors: dict[int, list[dict[str, Any]]] = {}
    map_actor_ids: dict[int, set[int]] = {}
    first_dir_meta: dict[int, dict[str, Any]] = {}

    for ci, ch in enumerate(chunks):
        mid = int(ch["target_map"])
        sp = ch.get("start_pos", (320, 568))
        chunk_spec = dict(ch)
        chunk_spec["map_id"] = mid
        chunk_spec["start_tile"] = (int(sp[0]) // 58, int(sp[1]) // 58)
        chunk_spec["camera"] = {"pos": (int(sp[0]), int(sp[1]))}
        chunk_spec["fade_in"] = False
        chunk_spec["letterbox"] = False
        chunk_spec["submaps"] = submaps
        chunk_spec["extra_resources"] = extra_resources
        chunk_spec["tellers"] = tellers
        if "fade_out" not in chunk_spec:
            chunk_spec["fade_out"] = (ci == len(chunks) - 1)
        _b, txt_b, _tel_b, cdoc = ebc.compile_scene_spec(chunk_spec)

        # Collect text rows from decompiled/formatted text_bytes ("tid,body")
        for line in txt_b.decode("utf-8").splitlines():
            if not line.strip() or "," not in line:
                continue
            tid_s, rest = line.split(",", 1)
            tid_i = int(tid_s)
            if tid_i not in seen_tids:
                seen_tids.add(tid_i)
                all_text_rows.append((tid_i, rest))

        m_doc = next(m for m in cdoc["maps"] if m["map_id"] == mid)
        evs = m_doc["events"]
        dir_ev = evs[0]
        page = dict(dir_ev["pages"][0])
        if ci < len(chunks) - 1:
            # Strip trailing end_scene so chunk finishes cleanly at move_map
            script = list(page["script"])
            while script and script[-1]["op"] in ("end_scene",):
                script.pop()
            page["script"] = script
        else:
            # Ensure final black fade-out holds 28 frames before end_scene so Simulator tracks fade_out_mid_frame cleanly
            script = list(page["script"])
            if len(script) >= 3 and script[-1]["op"] == "end_scene" and script[-2]["op"] == "sync" and script[-3]["op"] == "fade":
                f_cmd = dict(script[-3])
                f_cmd["speed"] = 6
                f_cmd["hold"] = 1
                script[-3:-1] = [f_cmd, {"op": "wait", "frames": 28}]
            page["script"] = script
        switches = list(ch.get("page_switches") or [])
        page["switches"] = [
            {"switch_id": int(sw[0]), "enable": int(sw[1])} if isinstance(sw, (tuple, list))
            else {"switch_id": int(sw), "enable": 1}
            for sw in switches
        ]

        d_ev = dict(dir_ev)
        d_ev["event_id"] = 200000 if mid not in map_directors else (200090 + len(map_directors[mid]))
        d_ev["pages"] = [page]
        map_directors.setdefault(mid, []).append(d_ev)

        known = map_actor_ids.setdefault(mid, set())
        alist = map_actors.setdefault(mid, [])
        for ev in evs[1:]:
            eid = int(ev["event_id"])
            if eid not in known:
                known.add(eid)
                alist.append(ev)

    maps_doc: list[dict[str, Any]] = []
    for mid, mw, mh in submaps:
        dirs = map_directors.get(mid)
        if not dirs:
            maps_doc.append({"map_id": mid, "width": mw, "height": mh, "events": []})
        else:
            maps_doc.append({"map_id": mid, "width": mw, "height": mh, "events": dirs + map_actors.get(mid, [])})

    # Gate 1 invariant: EVENT_TYPE_OBJECT pages[0].dir MUST be 0 (initial facing is set via actor_dir before fade-in)
    for m in maps_doc:
        for ev in m["events"]:
            if int(ev.get("event_type", -1)) == ebc.EVENT_TYPE_OBJECT:
                for pg in ev.get("pages") or []:
                    if "image_id" in pg:
                        pg["dir"] = ebc.DIR_DOWN

    doc: dict[str, Any] = {
        "version": ebc.DEFAULT_VERSION,
        "start_map": start_map,
        "start_x": start_x,
        "start_y": start_y,
        "start_dir": 0,
        "extra_resources": list(extra_resources),
        "maps": maps_doc,
    }
    enable_walk_cycles = _lazy_import("story_walk").enable_walk_cycles
    enable_walk_cycles(maps_doc, extra_resources, {FN_RAIN, FN_LASS, FN_FINA, FN_NICH, FN_LID, FN_JAKE})
    bin_bytes = ebc.compile_event_bin(doc)
    all_text_rows.sort(key=lambda x: x[0])
    text_bytes = ebc.format_event_text(all_text_rows)
    # Include referenced tellers (<name=ID>) from scene tellers and party IDs 100000..100006
    _PARTY_TELLERS = {
        100000: "레인",
        100001: "라스웰",
        100002: "피나",
        100003: "니콜",
        100004: "리드",
        100005: "사쿠라",
        100006: "제이크",
    }
    referenced_names = {int(m) for _, body in all_text_rows for m in re.findall(r"<name=(\d+)>", body)}
    filtered_tellers = {tid: nm for tid, nm in tellers.items() if tid in referenced_names}
    for tid in sorted(referenced_names):
        if tid in _PARTY_TELLERS and tid not in filtered_tellers:
            filtered_tellers[tid] = _PARTY_TELLERS[tid]
    teller_bytes = ebc.format_event_teller(filtered_tellers) if filtered_tellers else b"\r\n"
    return bin_bytes, text_bytes, teller_bytes, doc


# ---------------------------------------------------------------------------
# Scene 1: 397190101 (Map 29719100.cpk, 15 dlgs, BGMs: la321 -> la317)
# ---------------------------------------------------------------------------

def build_397190101(dlgs: dict[int, dict[str, Any]], tellers: dict[int, str], assets: dict[str, bytes]) -> dict[str, Any]:
    map_cpk = (MAP_DIR or OUT_DIR) / "29719100.cpk"
    submaps = ebc.load_submaps_from_map_cpk(map_cpk)

    # Chunk 1 (sm0, 16x23 = 928x1334): Flashback Grace & Abel in ruined lab
    # JP 20.0s .. 40.3s
    ch1 = {
        "target_map": 0,
        # The client places the dialogue at the bottom. Leave the actor lane above it.
        "start_pos": (460, 748),
        "use_letterbox": True,
        "fade_out": False,
        "actors": [
            # The painted floor starts at x=232. Keep both boots inside the vignette.
            _npc("sol_l", NPC_SOLDIER, (260, 648), facing="right", visible=True),
            _npc("grace", NPC_GRACE, (338, 655), facing="right", visible=True),
            _obj("grace_aim", IMG_POSE, (338, 655), facing="down", image_x=0, image_y=0, allow_dir_row=False, visible=False),
            _npc("abel", NPC_ABEL, (577, 653), facing="left", visible=True),
        ],
        "steps": [
            _ssbp_on(),
            {"letterbox": True},
            {"bgm": BGM_MACHINE, "fade": 0},
            {"fade": "in", "rgb": (0, 0, 0), "speed": 8, "hold": 1, "sync": False},
            {"wait": 85},
            _say(dlgs, 210001),
            _say(dlgs, 210002),
            {"emote": "grace", "kind": "silence", "frames": 60, "sync": True},
            _say(dlgs, 210003),
            _say(dlgs, 210004),
            _say(dlgs, 210005),
            {"swap_pose": ("grace", "grace_aim"), "sync": False},
            {"se": 32},
            _say(dlgs, 210006),
            {"wait": 20},
            {"bgm_fadeout": 60},
            {"flash": (255, 255, 255), "speed": 10, "count": 1, "sync": False},
            {"fade": "out", "rgb": (255, 255, 255), "speed": 8, "hold": 1, "sync": False},
            {"wait": 16},
            _ssbp_off(),
            _move_map_cmd(1, 558, 796),
        ],
    }

    # Chunk 2 (sm1, 20x28 = 1160x1624): Present Rain & Lasswell walk through Zoldaad ruins
    # JP 40.3s .. 57.5s
    ch2 = {
        "target_map": 1,
        "start_pos": (558, 796),
        "use_letterbox": True,
        "fade_out": False,
        "actors": [
            _obj("rain", IMG_RAIN, (485, 718), facing="right", visible=True),
            _obj("lasswell", IMG_LASS, (615, 718), facing="left", visible=True),
        ],
        "steps": [
            {"letterbox": True},
            {"bgm": BGM_RUINS, "fade": 0},
            {"fade": "in", "rgb": (255, 255, 255), "speed": 16, "hold": 1, "sync": True},
            _say(dlgs, 210007),
            _say(dlgs, 210008),
            _say(dlgs, 210009),
            _say(dlgs, 210010),
            {"emote": "rain", "kind": "silence", "frames": 60, "sync": True},
            _say(dlgs, 210011),
            _say(dlgs, 210012),
            {"fade": "out", "rgb": (0, 0, 0), "speed": 16, "hold": 1, "sync": True},
            _move_map_cmd(2, 551, 858),
        ],
    }

    # Chunk 3 (sm2, 20x28 = 1160x1624): Rain & Fina walk up hall together, then Fina turns left
    # JP 57.5s .. 65.9s
    ch3 = {
        "target_map": 2,
        "start_pos": (551, 858),
        "use_letterbox": True,
        "fade_out": {"rgb": (0, 0, 0), "speed": 16, "hold": 1},
        "actors": [
            _obj("rain", IMG_RAIN, (490, 892), facing="up", visible=True),
            _obj("fina", IMG_FINA, (605, 952), facing="up", visible=True),
        ],
        "steps": [
            {"letterbox": True},
            {"fade": "in", "rgb": (0, 0, 0), "speed": 16, "hold": 1, "sync": True},
            {"parallel": [
                {"camera": {"to_pos": (551, 788), "speed": 12}},
                _move_to("rain", 490, 712, speed=12),
                _move_to("fina", 605, 712, speed=12),
            ]},
            {"dir": "rain", "facing": "up"},
            {"dir": "fina", "facing": "left"},
            _say(dlgs, 210013),
            _say(dlgs, 210014),
            _say(dlgs, 210015),
            {"bgm_fadeout": 60},
        ],
    }

    extra_res = [
        {"id": IMG_RAIN, "name": FN_RAIN},
        {"id": IMG_LASS, "name": FN_LASS},
        {"id": IMG_FINA, "name": FN_FINA},
        {"id": IMG_POSE, "name": FN_POSE},
    ]
    bin_b, txt_b, tel_b, doc = merge_chunk_specs([ch1, ch2, ch3], submaps, extra_resources=extra_res, tellers=tellers)
    return {
        "scene_id": "397190101",
        "template": TEMPLATE_4PNG,
        "map_cpk": map_cpk,
        "bin": bin_b, "txt": txt_b, "tel": tel_b, "doc": doc,
        "pngs": {
            FN_RAIN: assets[FN_RAIN],
            FN_LASS: assets[FN_LASS],
            FN_FINA: assets[FN_FINA],
            FN_POSE: assets[FN_POSE],
        },
    }


# ---------------------------------------------------------------------------
# Scene 2: 397190201 (Map 29719200.cpk, 37 dlgs, BGMs: la319 -> la317 -> la105)
# ---------------------------------------------------------------------------

def build_397190201(dlgs: dict[int, dict[str, Any]], tellers: dict[int, str], assets: dict[str, bytes]) -> dict[str, Any]:
    map_cpk = (MAP_DIR or OUT_DIR) / "29719200.cpk"
    submaps = ebc.load_submaps_from_map_cpk(map_cpk)

    # Chunk 1 (sm0, 17x23 = 986x1334): Flashback Jake behind desk, Jean left, Abel center
    # Keep the party on the carpet and above the lower dialogue panel.
    # JP 66.0s .. 125.0s
    ch1 = {
        "target_map": 0,
        "start_pos": (480, 766),
        "use_letterbox": True,
        "fade_out": False,
        "actors": [
            _obj("jake", IMG_JAKE, (475, 480), facing="right", visible=True),
            _npc("jean", NPC_JEAN, (264, 749), facing="right", visible=True),
            _npc("abel", NPC_ABEL, (479, 830), facing="up", visible=True),
        ],
        "steps": [
            _ssbp_on(),
            {"letterbox": True},
            {"bgm": BGM_THUNDER, "fade": 0},
            {"fade": "in", "rgb": (0, 0, 0), "speed": 16, "hold": 1, "sync": True},
            {"camera": {"to_pos": (480, 760), "speed": 2}, "sync": True},
            _say(dlgs, 210001),
            {"dir": "jake", "facing": "down"},
            _say(dlgs, 210002),
            _say(dlgs, 210003),
            {"dir": "abel", "facing": "left"},
            _say(dlgs, 210004),
            _say(dlgs, 210005),
            _say(dlgs, 210006),
            _say(dlgs, 210007),
            _say(dlgs, 210008),
            # Abel walks down stairs offscreen & disappears
            _move_to("abel", 479, 1370, speed=14, sync=True),
            {"hide": "abel"},
            {"emote": "jean", "kind": "silence", "frames": 60, "sync": True},
            {"dir": "jake", "facing": "left"},
            _say(dlgs, 210009),
            _say(dlgs, 210010),
            _say(dlgs, 210011),
            _say(dlgs, 210012),
            _say(dlgs, 210013),
            _say(dlgs, 210014),
            _move_to("jean", 264, 830, speed=14, sync=True),
            # JP 108.4..110.4: Jake speaks while Jean crosses the front of the desk.
            _move_to("jean", 479, 830, speed=16, sync=False),
            {"dir": "jake", "facing": "down"},
            _say(dlgs, 210015),
            {"dir": "jean", "facing": "up"},
            _say(dlgs, 210016),
            _say(dlgs, 210017),
            _say(dlgs, 210018),
            # Jean walks in front of Jake's desk and leaves down stairs
            {"dir": "jean", "facing": "down"},
            _say(dlgs, 210019),
            _move_to("jean", 479, 1370, speed=14, sync=True),
            {"hide": "jean"},
            {"dir": "jake", "facing": "up"},
            _say(dlgs, 210020),
            {"bgm_fadeout": 60},
            {"flash": (255, 255, 255), "speed": 10, "count": 1, "sync": False},
            {"fade": "out", "rgb": (255, 255, 255), "speed": 8, "hold": 1, "sync": False},
            {"wait": 16},
            _ssbp_off(),
            _move_map_cmd(1, 560, 795),
        ],
    }

    # Chunk 2 (sm1, 20x28 = 1160x1624): Present Rain, Fina, Lasswell in ruins
    # JP 125.0s .. 150.5s
    ch2 = {
        "target_map": 1,
        "start_pos": (560, 795),
        "use_letterbox": True,
        "fade_out": False,
        "actors": [
            _obj("rain", IMG_RAIN, (485, 645), facing="right", visible=True),
            _obj("fina", IMG_FINA, (552, 560), facing="down", visible=True),
            _obj("lasswell", IMG_LASS, (635, 645), facing="left", visible=True),
        ],
        "steps": [
            {"letterbox": True},
            {"bgm": BGM_RUINS, "fade": 0},
            {"fade": "in", "rgb": (255, 255, 255), "speed": 16, "hold": 1, "sync": True},
            _say(dlgs, 210021),
            _say(dlgs, 210022),
            _say(dlgs, 210023),
            _say(dlgs, 210024),
            _say(dlgs, 210025),
            _say(dlgs, 210026),
            _say(dlgs, 210027),
            _say(dlgs, 210028),
            _say(dlgs, 210029),
            _move_to("fina", 552, 645, speed=14, sync=True),
            {"bgm_fadeout": 60},
            {"fade": "out", "rgb": (0, 0, 0), "speed": 16, "hold": 1, "sync": True},
            _move_map_cmd(2, 552, 796),
        ],
    }

    # Chunk 3 (sm2, 27x28 = 1566x1624): Rain, Lid, Lasswell move left along wide room
    # JP 150.5s .. 173.4s
    ch3 = {
        "target_map": 2,
        "start_pos": (552, 796),
        "use_letterbox": True,
        "fade_out": {"rgb": (0, 0, 0), "speed": 16, "hold": 1},
        "actors": [
            _obj("rain", IMG_RAIN, (885, 660), facing="right", visible=True),
            _obj("lid", IMG_LID, (945, 765), facing="up", visible=True),
            _obj("lasswell", IMG_LASS, (1020, 660), facing="left", visible=True),
        ],
        "steps": [
            {"letterbox": True},
            # JP 148.36s and EN 176.78s start the same train cue.
            {"bgm": BGM_GRANDNAV, "fade": 0},
            {"fade": "in", "rgb": (0, 0, 0), "speed": 16, "hold": 1, "sync": True},
            {"camera": {"to_pos": (998, 796), "speed": 12}, "sync": True},
            _say(dlgs, 210030),
            _say(dlgs, 210031),
            _say(dlgs, 210032),
            _say(dlgs, 210033),
            _say(dlgs, 210034),
            _say(dlgs, 210035),
            {"parallel": [
                _move_to("rain", 575, 714, speed=14),
                _move_to("lasswell", 994, 714, speed=14),
                {"camera": {"to_pos": (818, 796), "speed": 12}},
            ]},
            {"dir": "rain", "facing": "right"},
            {"dir": "lasswell", "facing": "down"},
            {"dir": "lid", "facing": "up"},
            _say(dlgs, 210036),
            _move_to("lasswell", 754, 714, speed=14, sync=True),
            {"dir": "lasswell", "facing": "left"},
            {"dir": "lid", "facing": "left"},
            _say(dlgs, 210037),
            {"parallel": [
                _move_to("lasswell", 650, 714, speed=14),
                _move_to("lid", 760, 714, speed=16),
                {"camera": {"to_pos": (661, 796), "speed": 12}},
            ]},
            _switch_cmd(SWITCH_501, 0),
            {"bgm_fadeout": 60},
        ],
    }

    extra_res = [
        {"id": IMG_RAIN, "name": FN_RAIN},
        {"id": IMG_LASS, "name": FN_LASS},
        {"id": IMG_FINA, "name": FN_FINA},
        {"id": IMG_LID, "name": FN_LID},
        {"id": IMG_JAKE, "name": FN_JAKE},
    ]
    bin_b, txt_b, tel_b, doc = merge_chunk_specs([ch1, ch2, ch3], submaps, extra_resources=extra_res, tellers=tellers)
    return {
        "scene_id": "397190201",
        "template": TEMPLATE_5PNG,
        "map_cpk": map_cpk,
        "bin": bin_b, "txt": txt_b, "tel": tel_b, "doc": doc,
        "pngs": {
            FN_RAIN: assets[FN_RAIN],
            FN_LASS: assets[FN_LASS],
            FN_FINA: assets[FN_FINA],
            FN_LID: assets[FN_LID],
            FN_JAKE: assets[FN_JAKE],
        },
    }


# ---------------------------------------------------------------------------
# Scene 3: 397190301 (Map 29719300.cpk, 50 dlgs, BGMs: la305 -> la105 -> la108 -> la317)
# ---------------------------------------------------------------------------

def build_397190301(dlgs: dict[int, dict[str, Any]], tellers: dict[int, str], assets: dict[str, bytes]) -> dict[str, Any]:
    map_cpk = (MAP_DIR or OUT_DIR) / "29719300.cpk"
    submaps = ebc.load_submaps_from_map_cpk(map_cpk)

    # Chunk 1 (sm0, 20x28 = 1160x1624):
    #   Part 1A (175s..253s): Flashback Shera & Wilhelm at ruined lab table/archway
    #   White flash in-place -> Part 1B (253s..271s): Present Fina, Lid, Rain, Lasswell
    ch1 = {
        "target_map": 0,
        "start_pos": (552, 764),
        "use_letterbox": True,
        "fade_out": False,
        "actors": [
            _npc("shera", NPC_SHERA, (552, 450), facing="down", visible=True),
            _npc("wilhelm", NPC_WILHELM, (552, 595), facing="up", visible=True),
            _obj("lid", IMG_LID, (552, 565), facing="down", visible=False),
            _obj("fina", IMG_FINA, (438, 690), facing="right", visible=False),
            _obj("rain", IMG_RAIN, (670, 690), facing="left", visible=False),
            _obj("lasswell", IMG_LASS, (552, 795), facing="up", visible=False),
        ],
        "steps": [
            _ssbp_on(),
            {"letterbox": True},
            {"bgm": BGM_GRASS, "fade": 0},
            {"fade": "in", "rgb": (0, 0, 0), "speed": 8, "hold": 1, "sync": False},
            {"wait": 95},
            _say(dlgs, 210001),
            _say(dlgs, 210002),
            _say(dlgs, 210003),
            _say(dlgs, 210004),
            _say(dlgs, 210005),
            {"emote": "wilhelm", "kind": "silence", "frames": 60, "sync": True},
            _say(dlgs, 210006),
            _say(dlgs, 210007),
            _say(dlgs, 210008),
            _say(dlgs, 210009),
            _say(dlgs, 210010),
            _say(dlgs, 210011),
            _say(dlgs, 210012),
            _say(dlgs, 210013),
            _say(dlgs, 210014),
            _say(dlgs, 210015),
            _say(dlgs, 210016),
            _say(dlgs, 210017),
            _say(dlgs, 210018),
            {"emote": "shera", "kind": "silence", "frames": 60, "sync": True},
            _say(dlgs, 210019),
            # Wilhelm moves beside Shera on left (JP ~223s)
            _move_to("wilhelm", 495, 450, speed=12, axis_order=1, sync=True),
            {"dir": "wilhelm", "facing": "right"},
            {"dir": "shera", "facing": "left"},
            _say(dlgs, 210020),
            _say(dlgs, 210021),
            _say(dlgs, 210022),
            _say(dlgs, 210023),
            _say(dlgs, 210024),
            _say(dlgs, 210025),
            # Wilhelm steps down before leaving
            _move_to("wilhelm", 495, 660, speed=12, sync=True),
            {"dir": "wilhelm", "facing": "up"},
            {"dir": "shera", "facing": "down"},
            _say(dlgs, 210026),
            _say(dlgs, 210027),
            _say(dlgs, 210028),
            _say(dlgs, 210029),
            {"parallel": [
                {"camera": {"to_pos": (462, 764), "speed": 14}},
                _move_to("wilhelm", 310, 827, speed=16),
            ]},
            {"dir": "shera", "facing": "left"},
            _say(dlgs, 210030),
            _move_to("wilhelm", 120, 827, speed=14, sync=True),
            {"hide": "wilhelm"},
            # White flash -> swap in-place to Present party on sm0
            {"bgm_fadeout": 60},
            {"flash": (255, 255, 255), "speed": 10, "count": 1, "sync": False},
            {"fade": "out", "rgb": (255, 255, 255), "speed": 8, "hold": 1, "sync": False},
            {"wait": 16},
            _ssbp_off(),
            {"hide": "shera"},
            {"show": "lid"},
            {"show": "fina"},
            {"show": "rain"},
            {"show": "lasswell"},
            _cam(552, 796, speed=0),
            {"bgm": BGM_GRANDNAV, "fade": 0},
            {"fade": "in", "rgb": (255, 255, 255), "speed": 16, "hold": 1, "sync": True},
            _say(dlgs, 210031),
            _say(dlgs, 210032),
            {"dir": "lid", "facing": "left"},
            _say(dlgs, 210033),
            _say(dlgs, 210034),
            {"dir": "lid", "facing": "down"},
            _say(dlgs, 210035),
            {"dir": "lid", "facing": "right"},
            _say(dlgs, 210036),
            _say(dlgs, 210037),
            {"fade": "out", "rgb": (0, 0, 0), "speed": 16, "hold": 1, "sync": True},
            {"bgm": BGM_ARMY, "fade": 0},
            _move_map_cmd(1, 552, 792),
        ],
    }

    # Chunk 2 (sm1, 20x29 = 1160x1682): Present party enters lab hall (2x2 formation)
    # JP 271.5s .. 294.7s
    ch2 = {
        "target_map": 1,
        "start_pos": (552, 792),
        "use_letterbox": True,
        "fade_out": False,
        "actors": [
            _obj("lasswell", IMG_LASS, (495, 450), facing="down", visible=True),
            _obj("rain", IMG_RAIN, (610, 450), facing="down", visible=True),
            _obj("nichol", IMG_NICH, (495, 515), facing="down", visible=True),
            _obj("lid", IMG_LID, (610, 515), facing="down", visible=True),
        ],
        "steps": [
            {"letterbox": True},
            {"fade": "in", "rgb": (0, 0, 0), "speed": 16, "hold": 1, "sync": True},
            {"parallel": [
                _move_to("lasswell", 495, 670, speed=14),
                _move_to("rain", 610, 670, speed=14),
                _move_to("nichol", 495, 770, speed=14),
                _move_to("lid", 610, 770, speed=14),
            ]},
            {"dir": "lasswell", "facing": "right"},
            {"dir": "rain", "facing": "left"},
            {"dir": "nichol", "facing": "right"},
            {"dir": "lid", "facing": "left"},
            _say(dlgs, 210038),
            _say(dlgs, 210039),
            {"dir": "lid", "facing": "left"},
            _say(dlgs, 210040),
            _say(dlgs, 210041),
            _say(dlgs, 210042),
            {"dir": "lid", "facing": "up"},
            _say(dlgs, 210043),
            _say(dlgs, 210044),
            _say(dlgs, 210045),
            {"flash": (255, 255, 255), "speed": 10, "count": 1, "sync": False},
            {"fade": "out", "rgb": (255, 255, 255), "speed": 8, "hold": 1, "sync": False},
            {"wait": 18},
            _move_map_cmd(2, 459, 708),
        ],
    }

    # Chunk 3 (sm2, 16x25 = 928x1450): Flashback Grace + 2 soldiers corner Abel
    # JP 294.7s .. 313.8s
    ch3 = {
        "target_map": 2,
        "start_pos": (459, 708),
        "use_letterbox": True,
        "fade_out": {"rgb": (0, 0, 0), "speed": 16, "hold": 1},
        "actors": [
            _npc("grace", NPC_GRACE, (462, 160), facing="down", visible=False),
            _npc("sol_l", NPC_SOLDIER, (405, 160), facing="down", visible=False),
            _npc("sol_r", NPC_SOLDIER, (520, 160), facing="down", visible=False),
            _npc("abel", NPC_ABEL, (462, 655), facing="down", visible=True),
        ],
        "steps": [
            _ssbp_on(),
            {"letterbox": True},
            {"fade": "in", "rgb": (255, 255, 255), "speed": 16, "hold": 1, "sync": True},
            _move_to("abel", 462, 780, speed=16, sync=True),
            {"dir": "abel", "facing": "up"},
            {"bgm": BGM_RUINS, "fade": 0},
            _say(dlgs, 210046),
            {"show": "grace"},
            _move_to("grace", 462, 545, speed=24, sync=True),
            _say(dlgs, 210047),
            _say(dlgs, 210048),
            _move_to("grace", 462, 603, speed=14, sync=True),
            _say(dlgs, 210049),
            _move_to("abel", 462, 825, speed=12, face_dir=False, sync=True),
            _say(dlgs, 210050),
            {"show": "sol_l"},
            {"show": "sol_r"},
            {"parallel": [
                _move_to("sol_l", 437, 395, speed=20),
                _move_to("sol_r", 558, 395, speed=20),
            ]},
            {"bgm_fadeout": 60},
            _ssbp_off(),
        ],
    }

    extra_res = [
        {"id": IMG_RAIN, "name": FN_RAIN},
        {"id": IMG_LASS, "name": FN_LASS},
        {"id": IMG_FINA, "name": FN_FINA},
        {"id": IMG_NICH, "name": FN_NICH},
        {"id": IMG_LID, "name": FN_LID},
    ]
    project_scene("29719300.cpk", submaps, [ch1, ch2, ch3])
    bin_b, txt_b, tel_b, doc = merge_chunk_specs([ch1, ch2, ch3], submaps, extra_resources=extra_res, tellers=tellers)
    return {
        "scene_id": "397190301",
        "template": TEMPLATE_5PNG,
        "map_cpk": map_cpk,
        "bin": bin_b, "txt": txt_b, "tel": tel_b, "doc": doc,
        "pngs": {
            FN_RAIN: assets[FN_RAIN],
            FN_LASS: assets[FN_LASS],
            FN_FINA: assets[FN_FINA],
            FN_NICH: assets[FN_NICH],
            FN_LID: assets[FN_LID],
        },
    }


# ---------------------------------------------------------------------------
# Scene 4: 397190401 (Map 29719400.cpk, 41 dlgs, BGMs: la317 -> la325 -> la108 -> la321 -> la318)
# ---------------------------------------------------------------------------

def build_397190401(dlgs: dict[int, dict[str, Any]], tellers: dict[int, str], assets: dict[str, bytes]) -> dict[str, Any]:
    map_cpk = (MAP_DIR or OUT_DIR) / "29719400.cpk"
    submaps = ebc.load_submaps_from_map_cpk(map_cpk)

    # Chunk 1 (sm0, 20x33 = 1160x1914, safe cy=[568..1346]):
    # Only the two soldiers are in the first shot. Reveal Jean on the
    # return pan, with her boots above the bottom panel and Abel below the rim.
    # JP 314.0s .. 353.5s
    ch1 = {
        "target_map": 0,
        "start_pos": (550, 1346),
        "use_letterbox": True,
        "fade_out": False,
        "actors": [
            _npc("grace", NPC_GRACE, (552, 524), facing="down", visible=True),
            _npc("top_sol_l", NPC_SOLDIER, (493, 480), facing="down", visible=True),
            _npc("top_sol_r", NPC_SOLDIER, (611, 480), facing="down", visible=True),
            _npc("abel", NPC_ABEL, (552, 754), facing="up", visible=True),
            _npc("bot_sol_l", NPC_SOLDIER, (490, 1410), facing="up", visible=True),
            _npc("bot_sol_r", NPC_SOLDIER, (610, 1410), facing="up", visible=True),
            _obj("down_sol_l", IMG_POSE, (487, 1433), facing="down", image_x=58, image_y=0, allow_dir_row=False, visible=False),
            _obj("down_sol_r", IMG_POSE, (606, 1433), facing="down", image_x=116, image_y=0, allow_dir_row=False, visible=False),
            _npc("jean", NPC_JEAN, (550, 1418), facing="up", visible=False),
        ],
        "steps": [
            _ssbp_on(),
            {"letterbox": True},
            {"bgm": BGM_RUINS, "fade": 0},
            {"fade": "in", "rgb": (0, 0, 0), "speed": 8, "hold": 1, "sync": False},
            {"wait": 85},
            _say(dlgs, 210001),
            _say(dlgs, 210002),
            {"camera": {"to_pos": (550, 806), "speed": 14}, "sync": True},
            {"hide": "bot_sol_l"},
            {"hide": "bot_sol_r"},
            {"show": "down_sol_l"},
            {"show": "down_sol_r"},
            {"emote": "abel", "kind": "exclamation", "frames": 60, "sync": True},
            _say(dlgs, 210003),
            {"parallel": [
                _move_to("abel", 549, 952, speed=14, face_dir=False),
                _move_to("grace", 551, 696, speed=14),
                _move_to("top_sol_l", 493, 667, speed=14),
                _move_to("top_sol_r", 611, 667, speed=14),
            ]},
            {"dir": "abel", "facing": "down"},
            {"bgm": BGM_SIREN, "fade": 0},
            {"show": "jean"},
            {"camera": {"to_pos": (550, 1346), "speed": 18}, "sync": True},
            _say(dlgs, 210004),
            _say(dlgs, 210005),
            # Pan back UP to Abel
            {"camera": {"to_pos": (550, 979), "speed": 12}, "sync": True},
            {"dir": "abel", "facing": "up"},
            _say(dlgs, 210006),
            # Pan back DOWN to Jean & collapsed soldiers
            {"camera": {"to_pos": (550, 1346), "speed": 14}, "sync": True},
            _say(dlgs, 210007),
            {"dir": "abel", "facing": "down"},
            _say(dlgs, 210008),
            _say(dlgs, 210009),
            _say(dlgs, 210010),
            _say(dlgs, 210011),
            _say(dlgs, 210012),
            _say(dlgs, 210013),
            {"dir": "abel", "facing": "up"},
            _say(dlgs, 210014),
            # Abel runs down to join Jean as camera pans UP to top ceiling & white flash
            {"parallel": [
                _move_to("abel", 549, 1310, speed=16),
                {"camera": {"to_pos": (550, 568), "speed": 12}},
            ]},
            {"flash": (255, 255, 255), "speed": 10, "count": 1, "sync": False},
            {"fade": "out", "rgb": (255, 255, 255), "speed": 8, "hold": 1, "sync": False},
            {"wait": 16},
            _ssbp_off(),
            _move_map_cmd(1, 552, 795),
        ],
    }

    # Chunk 2 (sm1, 20x31 = 1160x1798): Present Rain & Jake in corridor
    # JP 353.5s .. 374.5s (camera glides 795 -> 996)
    ch2 = {
        "target_map": 1,
        "start_pos": (552, 795),
        "use_letterbox": True,
        "fade_out": False,
        "actors": [
            _obj("rain", IMG_RAIN, (490, 920), facing="up", visible=True),
            _obj("jake", IMG_JAKE, (608, 920), facing="left", visible=True),
        ],
        "steps": [
            {"letterbox": True},
            {"bgm": BGM_ARMY, "fade": 0},
            {"fade": "in", "rgb": (255, 255, 255), "speed": 16, "hold": 1, "sync": True},
            {"camera": {"to_pos": (552, 996), "speed": 10}, "sync": True},
            _say(dlgs, 210015),
            {"dir": "rain", "facing": "right"},
            _say(dlgs, 210016),
            _say(dlgs, 210017),
            _say(dlgs, 210018),
            _say(dlgs, 210019),
            _say(dlgs, 210020),
            {"bgm_fadeout": 60},
            {"flash": (255, 255, 255), "speed": 10, "count": 1, "sync": False},
            {"fade": "out", "rgb": (255, 255, 255), "speed": 8, "hold": 1, "sync": False},
            {"wait": 16},
            _move_map_cmd(2, 440, 584),
        ],
    }

    # Chunk 3 (sm2, 18x23 = 1044x1334, safe cx=[320..724], cy=[568..766]):
    # Flashback Jake, Abel, Jean -> Pan right & Wilhelm enters from right
    # JP 374.5s .. 436.0s
    ch3 = {
        "target_map": 2,
        "start_pos": (440, 584),
        "use_letterbox": True,
        "fade_out": {"rgb": (0, 0, 0), "speed": 16, "hold": 1},
        "actors": [
            _obj("jake", IMG_JAKE, (555, 532), facing="left", visible=True),
            _npc("abel", NPC_ABEL, (497, 474), facing="left", visible=True),
            _npc("jean", NPC_JEAN, (438, 593), facing="up", visible=True),
            _npc("wilhelm", NPC_WILHELM, (920, 534), facing="left", visible=False),
            _npc("amelia", NPC_AMELIA, (920, 589), facing="left", visible=False),
        ],
        "steps": [
            _ssbp_on(),
            {"letterbox": True},
            {"bgm": BGM_MACHINE, "fade": 0},
            {"fade": "in", "rgb": (255, 255, 255), "speed": 16, "hold": 1, "sync": True},
            _say(dlgs, 210021),
            _say(dlgs, 210022),
            _say(dlgs, 210023),
            _move_to("jake", 259, 532, speed=18, sync=True),
            _move_to("jake", 259, 472, speed=18, sync=True),
            {"dir": "jake", "facing": "up"},
            {"dir": "abel", "facing": "left"},
            {"dir": "jean", "facing": "left"},
            _say(dlgs, 210024),
            _say(dlgs, 210025),
            {"dir": "jake", "facing": "right"},
            _say(dlgs, 210026),
            # Pan right as Wilhelm walks in from right corridor
            {"show": "wilhelm"},
            {"parallel": [
                {"camera": {"to_pos": (560, 584), "speed": 10}},
                _move_to("wilhelm", 737, 534, speed=12),
            ]},
            {"dir": "wilhelm", "facing": "left"},
            {"dir": "abel", "facing": "right"},
            {"dir": "jean", "facing": "right"},
            _say(dlgs, 210027),
            _say(dlgs, 210028),
            _say(dlgs, 210029),
            _say(dlgs, 210030),
            _say(dlgs, 210031),
            _move_to("jake", 313, 532, speed=14, sync=True),
            {"dir": "jake", "facing": "right"},
            _say(dlgs, 210032),
            {"parallel": [
                {"emote": "abel", "kind": "exclamation", "frames": 60},
                {"emote": "jean", "kind": "exclamation", "frames": 60},
            ]},
            _say(dlgs, 210033),
            _say(dlgs, 210034),
            {"emote": "wilhelm", "kind": "silence", "frames": 60, "sync": True},
            {"bgm": BGM_BARREN, "fade": 0},
            _say(dlgs, 210035),
            _say(dlgs, 210036),
            _say(dlgs, 210037),
            _move_to("wilhelm", 677, 534, speed=12, sync=True),
            _say(dlgs, 210038),
            _say(dlgs, 210039),
            _say(dlgs, 210040),
            _say(dlgs, 210041),
            {"show": "amelia"},
            _move_to("amelia", 710, 589, speed=24, sync=True),
            {"dir": "wilhelm", "facing": "down"},
            {"parallel": [
                {"emote": "abel", "kind": "exclamation", "frames": 60},
                {"emote": "jean", "kind": "exclamation", "frames": 60},
            ]},
            {"bgm_fadeout": 60},
            _ssbp_off(),
        ],
    }

    extra_res = [
        {"id": IMG_RAIN, "name": FN_RAIN},
        {"id": IMG_JAKE, "name": FN_JAKE},
        {"id": IMG_POSE, "name": FN_POSE},
    ]
    project_scene("29719400.cpk", submaps, [ch1, ch2, ch3])
    bin_b, txt_b, tel_b, doc = merge_chunk_specs([ch1, ch2, ch3], submaps, extra_resources=extra_res, tellers=tellers)
    return {
        "scene_id": "397190401",
        "template": TEMPLATE_3PNG,
        "map_cpk": map_cpk,
        "bin": bin_b, "txt": txt_b, "tel": tel_b, "doc": doc,
        "pngs": {FN_RAIN: assets[FN_RAIN], FN_JAKE: assets[FN_JAKE], FN_POSE: assets[FN_POSE]},
    }


# ---------------------------------------------------------------------------
# Scene 5: 397190501 (Map 29719500.cpk, 37 dlgs, BGMs: la318 -> la108)
# ---------------------------------------------------------------------------

def build_397190501(dlgs: dict[int, dict[str, Any]], tellers: dict[int, str], assets: dict[str, bytes]) -> dict[str, Any]:
    map_cpk = (MAP_DIR or OUT_DIR) / "29719500.cpk"
    submaps = ebc.load_submaps_from_map_cpk(map_cpk)

    # Chunk 1 (sm0, 18x23 = 1044x1334, safe cx=[320..724], cy=[568..766]):
    # Keep Jake on the left landing and Amelia clear of the bottom panel.
    # JP 436.2s .. 473.0s
    ch1 = {
        "target_map": 0,
        "start_pos": (460, 766),
        "use_letterbox": True,
        "fade_out": False,
        "actors": [
            _obj("jake", IMG_JAKE, (264, 590), facing="right", visible=True),
            _npc("abel", NPC_ABEL, (341, 533), facing="right", visible=True),
            _npc("jean", NPC_JEAN, (341, 652), facing="right", visible=True),
            _npc("amelia", NPC_AMELIA, (461, 779), facing="up", visible=True),
            _npc("wilhelm", NPC_WILHELM, (578, 592), facing="left", visible=True),
        ],
        "steps": [
            _ssbp_on(),
            {"letterbox": True},
            {"bgm": BGM_BARREN, "fade": 0},
            {"fade": "in", "rgb": (0, 0, 0), "speed": 8, "hold": 1, "sync": False},
            {"camera": {"to_pos": (460, 724), "speed": 14}, "sync": True},
            {"wait": 10},
            _say(dlgs, 210001),
            _say(dlgs, 210002),
            _say(dlgs, 210003),
            _move_to("jean", 400, 652, speed=12, sync=True),
            _say(dlgs, 210004),
            {"dir": "wilhelm", "facing": "up"},
            _say(dlgs, 210005),
            _move_to("wilhelm", 578, 472, speed=14, sync=True),
            _say(dlgs, 210006),
            _move_to("amelia", 700, 597, speed=22, sync=True),
            _move_to("jake", 454, 590, speed=18, sync=True),
            _say(dlgs, 210007),
            {"parallel": [
                _move_to("amelia", 960, 597, speed=20),
                _move_to("jake", 960, 590, speed=20),
                _move_to("abel", 960, 533, speed=20),
                _move_to("jean", 960, 652, speed=20),
            ]},
            {"hide": "jake"},
            {"hide": "abel"},
            {"hide": "jean"},
            {"hide": "amelia"},
            {"dir": "wilhelm", "facing": "right"},
            {"camera": {"to_pos": (580, 724), "speed": 14}, "sync": True},
            _say(dlgs, 210008),
            _move_to("wilhelm", 578, 592, speed=14, sync=True),
            {"dir": "wilhelm", "facing": "left"},
            _say(dlgs, 210009),
            {"fade": "out", "rgb": (0, 0, 0), "speed": 16, "hold": 1, "sync": True},
            _ssbp_off(),
            {"bgm": BGM_ARMY, "fade": 0},
            _move_map_cmd(1, 554, 848),
        ],
    }

    # Chunk 2 (sm1 first visit, 20x31 = 1160x1798, SWITCH_501==0):
    # Rain & Jake confront Wilhelm in fortress hall; also pre-registers Chunk 4 actors hidden!
    # JP 473.0s .. 495.5s
    ch2 = {
        "target_map": 1,
        "start_pos": (554, 848),
        "use_letterbox": True,
        "fade_out": False,
        "page_switches": [(SWITCH_501, 0)],
        "actors": [
            _npc("wilhelm", NPC_WILHELM, (558, 490), facing="down", visible=True),
            _obj("rain", IMG_RAIN, (495, 700), facing="up", visible=True),
            _obj("jake", IMG_JAKE, (610, 700), facing="up", visible=True),
            # Chunk 4 extra actors pre-registered hidden on sm1
            _obj("lasswell", IMG_LASS, (670, 790), facing="left", visible=False),
            _obj("fina", IMG_FINA, (445, 905), facing="up", visible=False),
            _obj("nichol", IMG_NICH, (558, 955), facing="up", visible=False),
            _obj("lid", IMG_LID, (670, 905), facing="up", visible=False),
        ],
        "steps": [
            {"letterbox": True},
            {"fade": "in", "rgb": (0, 0, 0), "speed": 16, "hold": 1, "sync": True},
            {"camera": {"to_pos": (554, 790), "speed": 10}, "sync": True},
            _say(dlgs, 210010),
            _say(dlgs, 210011),
            _say(dlgs, 210012),
            _say(dlgs, 210013),
            _say(dlgs, 210014),
            _say(dlgs, 210015),
            _say(dlgs, 210016),
            _say(dlgs, 210017),
            # JP 493.193..493.393: battle cut-in. 0x11 duration selects a
            # mode, not a frame count. Bound the impulse at 60 event ticks/s.
            {"shake": {"power": 5, "speed": 4, "duration": 1}},
            {"se": 32},
            {"wait": 12},
            {"shake": "stop"},
            {"fade": "out", "rgb": (0, 0, 0), "speed": 16, "hold": 1, "sync": True},
            _move_map_cmd(2, 552, 809),
        ],
    }

    # Chunk 3 (sm2, 20x33 = 1160x1914): Grace confronts Nichol, Rain, Lid -> battle cut-in -> SWITCH_501=1 -> return to sm1!
    # JP 495.5s .. 513.5s
    ch3 = {
        "target_map": 2,
        "start_pos": (552, 809),
        "use_letterbox": True,
        "fade_out": False,
        "actors": [
            _npc("grace", NPC_GRACE, (552, 495), facing="down", visible=True),
            _obj("nichol", IMG_NICH, (495, 680), facing="up", visible=True),
            _obj("rain", IMG_RAIN, (552, 680), facing="up", visible=True),
            _obj("lid", IMG_LID, (610, 680), facing="up", visible=True),
        ],
        "steps": [
            {"letterbox": True},
            {"fade": "in", "rgb": (0, 0, 0), "speed": 16, "hold": 1, "sync": True},
            {"camera": {"to_pos": (552, 753), "speed": 10}, "sync": True},
            _say(dlgs, 210018),
            _say(dlgs, 210019),
            _say(dlgs, 210020),
            _say(dlgs, 210021),
            _say(dlgs, 210022),
            _say(dlgs, 210023),
            # JP 510.710..511.177: second cut-in, then black through the map switch.
            {"shake": {"power": 6, "speed": 5, "duration": 3}},
            {"wait": 28},
            {"shake": "stop"},
            {"fade": "out", "rgb": (0, 0, 0), "speed": 16, "hold": 1, "sync": True},
            _switch_cmd(SWITCH_501, 1),
            _move_map_cmd(1, 554, 996),
        ],
    }

    # Chunk 4 (sm1 second visit, SWITCH_501 == 1): Full 6-member party in hall
    # JP 513.5s .. 548.8s
    ch4 = {
        "target_map": 1,
        "start_pos": (554, 996),
        "use_letterbox": True,
        "fade_out": {"rgb": (0, 0, 0), "speed": 16, "hold": 1},
        "page_switches": [(SWITCH_501, 1)],
        "actors": [
            # All actors already registered by Chunk 2 on sm1; Chunk 4 reuses those exact event_ids!
            _npc("wilhelm", NPC_WILHELM, (558, 490), facing="down", visible=True),
            _obj("rain", IMG_RAIN, (495, 700), facing="up", visible=True),
            _obj("jake", IMG_JAKE, (610, 700), facing="up", visible=True),
            _obj("lasswell", IMG_LASS, (643, 892), facing="left", visible=False),
            _obj("fina", IMG_FINA, (426, 1019), facing="up", visible=False),
            _obj("nichol", IMG_NICH, (550, 1081), facing="up", visible=False),
            _obj("lid", IMG_LID, (674, 1019), facing="up", visible=False),
        ],
        "steps": [
            {"letterbox": True},
            {"hide": "wilhelm"},
            _tp("rain", 458, 892),
            {"dir": "rain", "facing": "up"},
            _tp("jake", 552, 832),
            {"dir": "jake", "facing": "down"},
            {"show": "lasswell"},
            {"show": "fina"},
            {"show": "nichol"},
            {"show": "lid"},
            {"dir": "lasswell", "facing": "left"},
            {"dir": "fina", "facing": "up"},
            {"dir": "nichol", "facing": "up"},
            {"dir": "lid", "facing": "up"},
            {"fade": "in", "rgb": (0, 0, 0), "speed": 16, "hold": 1, "sync": True},
            _say(dlgs, 210024),
            _say(dlgs, 210025),
            # Rain turns right to address party
            {"dir": "rain", "facing": "right"},
            _say(dlgs, 210026),
            _say(dlgs, 210027),
            _say(dlgs, 210028),
            _say(dlgs, 210029),
            _say(dlgs, 210030),
            _say(dlgs, 210031),
            _say(dlgs, 210032),
            _say(dlgs, 210033),
            _say(dlgs, 210034),
            {"emote": "lid", "kind": "silence", "frames": 60, "sync": True},
            _say(dlgs, 210035),
            _say(dlgs, 210036),
            _say(dlgs, 210037),
            _switch_cmd(SWITCH_501, 0),
            {"bgm_fadeout": 60},
        ],
    }

    extra_res = [
        {"id": IMG_RAIN, "name": FN_RAIN},
        {"id": IMG_LASS, "name": FN_LASS},
        {"id": IMG_FINA, "name": FN_FINA},
        {"id": IMG_NICH, "name": FN_NICH},
        {"id": IMG_LID, "name": FN_LID},
        {"id": IMG_JAKE, "name": FN_JAKE},
    ]
    project_scene("29719500.cpk", submaps, [ch1, ch2, ch3, ch4])
    bin_b, txt_b, tel_b, doc = merge_chunk_specs([ch1, ch2, ch3, ch4], submaps, extra_resources=extra_res, tellers=tellers)
    return {
        "scene_id": "397190501",
        "template": TEMPLATE_6PNG,
        "map_cpk": map_cpk,
        "bin": bin_b, "txt": txt_b, "tel": tel_b, "doc": doc,
        "pngs": {
            FN_RAIN: assets[FN_RAIN],
            FN_LASS: assets[FN_LASS],
            FN_FINA: assets[FN_FINA],
            FN_NICH: assets[FN_NICH],
            FN_LID: assets[FN_LID],
            FN_JAKE: assets[FN_JAKE],
        },
    }


# ---------------------------------------------------------------------------
# CPK Writer + Gate 1 Offline Binary & Resource Verifier
# ---------------------------------------------------------------------------

def write_scene_cpk(bundle: dict[str, Any]) -> Path:
    sid = bundle["scene_id"]
    out_cpk = OUT_DIR / f"{sid}.cpk"
    tpl_cpk = Path(bundle["template"])
    spec_doc = dict(bundle["doc"])
    spec_doc["event_text"] = bundle["txt"]
    spec_doc["event_teller"] = bundle["tel"]
    spec_doc["extra_files"] = dict(bundle["pngs"])
    ebc.build_scene_cpk(sid, spec_doc, out_cpk, template_cpk=tpl_cpk)
    ebc.sync_cpk_itoc_toc_index(out_cpk)
    return out_cpk


def verify_cpk_gate1(cpk_path: Path, bundle: dict[str, Any], dlg_expected: dict[int, dict[str, Any]]) -> tuple[list[str], list[str], dict[str, Any]]:
    """Run exhaustive offline Gate 1 checks on a single scene CPK."""
    errors: list[str] = []
    warnings: list[str] = []
    sid = bundle["scene_id"]
    map_cpk = Path(bundle["map_cpk"])

    # 1. CriWare structural checks: Sorted=1, ITOC SINT32 columns, TocIndex bijection, roundtrip event.bin
    if not ebc.verify_cpk_toc_sorted(cpk_path):
        errors.append(f"{sid}: CriWare Sorted=1 / TOC sort failed")

    g1 = _lazy_import("qa_story_gate1")
    ft = _lazy_import("qa_full_timeline")
    cpk = g1.CpkFile(cpk_path)
    names = [e.filename for e in cpk.entries]
    required = {f"{sid}_event.bin", f"{sid}_event_text.txt", f"{sid}_event_teller.txt", *bundle["pngs"].keys()}
    if set(names) != required:
        errors.append(f"{sid}: TOC files mismatch got={names} expected={sorted(required)}")

    # Check ITOC SINT32 column types
    with open(cpk_path, "rb") as fp:
        hdr = ebc._jp_story_patch._read_chunk_table(fp, 0, b"CPK ")
        itoc_off = hdr.get_int(0, b"ItocOffset")
        itoc = ebc._jp_story_patch._read_chunk_table(fp, itoc_off, b"ITOC")
        toc = ebc._jp_story_patch._read_chunk_table(fp, hdr.get_int(0, b"TocOffset"), b"TOC ")
        id_to_toc = {toc.get_int(r, b"ID"): r for r in range(toc.num_rows)}
        for col_b in (b"ID", b"TocIndex"):
            if not itoc.has_col(col_b):
                errors.append(f"{sid}: ITOC missing column {col_b.decode()}")
        for k in range(itoc.num_rows):
            iid = itoc.get_int(k, b"ID")
            tidx = itoc.get_int(k, b"TocIndex")
            if id_to_toc.get(iid) != tidx:
                errors.append(f"{sid}: ITOC row {k} ID={iid} TocIndex={tidx} != TOC idx {id_to_toc.get(iid)}")

    # 2. Extract & roundtrip event.bin, inspect text/teller/bgms/coords/transitions
    e_bin = next(e for e in cpk.entries if e.filename == f"{sid}_event.bin")
    e_txt = next(e for e in cpk.entries if e.filename == f"{sid}_event_text.txt")
    e_tel = next(e for e in cpk.entries if e.filename == f"{sid}_event_teller.txt")
    raw_bin = g1.entry_content(cpk, e_bin)
    raw_txt = g1.entry_content(cpk, e_txt).decode("utf-8")
    raw_tel = g1.entry_content(cpk, e_tel).decode("utf-8")
    doc = ebc.decompile_event_bin(raw_bin)
    if ebc.compile_event_bin(doc) != raw_bin:
        errors.append(f"{sid}: event.bin byte-for-byte roundtrip failed")
    sizes = [(m["map_id"], m["width"], m["height"]) for m in doc["maps"]]
    if sizes != ebc.load_submaps_from_map_cpk(map_cpk):
        errors.append(f"{sid}: event grid does not match {map_cpk.name}")

    # Check custom texture prefix & 0 empty cells
    for fn in bundle["pngs"]:
        if not fn.startswith("c719p_"):
            errors.append(f"{sid}: custom PNG {fn} missing c719p_ prefix")
        ent = next(e for e in cpk.entries if e.filename == fn)
        img = Image.open(io.BytesIO(g1.entry_content(cpk, ent))).convert("RGBA")
        _assert_no_empty_cells(img, 58, 58, label=f"{sid}/{fn}")

    # Check CCTextureCache collisions
    tex_errs, _chips = qse.check_scene_texture_indices(doc, map_cpk)
    errors.extend(tex_errs)

    # Check dialogue verbatim parity, text lines, tellers
    txt_rows: dict[int, str] = {}
    for line in raw_txt.splitlines():
        if not line.strip():
            continue
        if "," not in line:
            errors.append(f"{sid}: malformed event_text line {line!r}")
            continue
        k_s, v_s = line.split(",", 1)
        txt_rows[int(k_s)] = v_s
    if len(txt_rows) != EXPECTED_DLG_COUNTS[sid]:
        errors.append(f"{sid}: dialogue count {len(txt_rows)} != {EXPECTED_DLG_COUNTS[sid]}")
    for tid, row in dlg_expected.items():
        if txt_rows.get(tid) != row["ko_event_text"]:
            errors.append(f"{sid} {tid}: dialogue mismatch:\n  got={txt_rows.get(tid)!r}\n  exp={row['ko_event_text']!r}")

    # Check tellers: no unused teller, and all <name=ID> resolve
    tel_defs: dict[int, str] = {}
    for line in raw_tel.splitlines():
        if not line.strip():
            continue
        k_s, v_s = line.split(",", 1)
        tel_defs[int(k_s)] = v_s
    used_tellers = {int(m) for body in txt_rows.values() for m in re.findall(r"<name=(\d+)>", body)}
    for t_id in tel_defs:
        if t_id not in used_tellers:
            errors.append(f"{sid}: unused teller {t_id} defined in event_teller.txt")
    for t_id in used_tellers:
        if t_id not in tel_defs:
            errors.append(f"{sid}: undefined <name={t_id}> in event_text.txt")

    # Check coordinates, BGM names, bgm_fadeout >= 60, reachable end_scene, zero transition pop flags
    bgms_found: list[str] = []
    has_end_scene = False
    max_bgm_fadeout = 0
    for m in doc["maps"]:
        mw, mh = int(m["width"]) * 58, int(m["height"]) * 58
        for ev in m["events"]:
            dx, dy = int(ev["disp_x"]), int(ev["disp_y"])
            if not (-120 <= dx <= mw + 120 and -120 <= dy <= mh + 200):
                errors.append(f"{sid} map{m['map_id']} eve{ev['event_id']}: spawn ({dx},{dy}) wildly out of ({mw},{mh})")
            for pi, pg in enumerate(ev.get("pages") or []):
                for cmd in pg.get("script") or []:
                    op = cmd.get("op")
                    if op == "bgm":
                        nm = str(cmd.get("name") or "")
                        if not nm.endswith(".acb"):
                            errors.append(f"{sid}: non-.acb BGM {nm!r}")
                        bgms_found.append(nm)
                    elif op == "bgm_fadeout":
                        max_bgm_fadeout = max(max_bgm_fadeout, int(cmd.get("fade_frames", 0)))
                    elif op == "end_scene":
                        has_end_scene = True
                    elif op == "camera" and cmd.get("mode") == 0:
                        cx, cy = int(cmd["x"]), int(cmd["y"])
                        if not (320 <= cx <= mw - 320 and 568 <= cy <= mh - 568):
                            errors.append(f"{sid} map{m['map_id']}: camera ({cx},{cy}) outside safe bounds [320..{mw-320}]x[568..{mh-568}]")

    if not has_end_scene:
        errors.append(f"{sid}: missing 0x5C end_scene")
    if max_bgm_fadeout < 60:
        errors.append(f"{sid}: bgm_fadeout max={max_bgm_fadeout} < 60")
    if bgms_found != EXPECTED_BGMS[sid]:
        warnings.append(f"{sid}: bgm order got={bgms_found} expected={EXPECTED_BGMS[sid]}")

    tr_issues, _tr_n = g1._check_scene_transitions(doc)
    for tr in tr_issues:
        errors.append(f"{sid}: transition issue: {tr}")

    # 3. Verify 0x5C end_scene actually reached via Simulator
    sprite_names = {int(x["id"]): str(x["name"]) for x in doc.get("extra_resources") or []}
    sim = ft.FullSimulator(doc, sprite_names, [60] * 120)
    sim.run_and_track(set())
    if not getattr(sim, "ended", True):
        errors.append(f"{sid}: Simulator did not reach 0x5C end_scene (end_frame={sim.end_frame})")

    return errors, warnings, {"bgms": bgms_found, "dlg_count": len(txt_rows), "sim_frames": int(sim.end_frame)}


# ---------------------------------------------------------------------------
# Gate 2 & 3 Visual QA (4fps top-mounted dialogue patch + proof sheet)
# ---------------------------------------------------------------------------

def _patch_qa_top_mounted() -> None:
    """Adapt qa_story_episode & qa_full_timeline in memory for Area 719 1920x1080 crop + top dialogue box."""
    # Area 719 video crop is x=[656..1270], y=[0..1080] (614x1080 -> 406x720)
    ft = _lazy_import("qa_full_timeline")
    qse.BG_MASK_Y0 = 138
    qse.BG_MASK_Y1 = 656
    qse.BG_MASK_X0 = 4
    qse.BG_MASK_X1 = 402
    qse.DIALOGUE_BOX = (12, 8, 394, 129)

    def _patched_read_frame(self: qse.VideoIndex, source: str, t_sec: float) -> np.ndarray | None:
        p = Path(source)
        if not p.is_file():
            p = OUT_DIR / "videos" / Path(source).name
        if not p.is_file():
            return None
        cap = cv2.VideoCapture(str(p))
        cap.set(cv2.CAP_PROP_POS_MSEC, t_sec * 1000.0)
        ok, bgr = cap.read()
        cap.release()
        if not ok or bgr is None:
            return None
        if bgr.shape[1] >= 1270 and bgr.shape[0] >= 1080:
            bgr = bgr[:, 656:1270]
        return cv2.resize(bgr, (qse.VIDEO_W, qse.VIDEO_H), interpolation=cv2.INTER_AREA)

    qse.VideoIndex.read_frame = _patched_read_frame

    _orig_extract = ft.extract_scene_frames

    def _patched_extract_scene_frames(
        video: qse.VideoIndex,
        scene: dict[str, Any],
        area_dir: Path,
        dt: float = ft.DEFAULT_DT,
        video_crops: dict[str, tuple[int, int]] | None = None,
    ) -> tuple[list[dict[str, Any]], dict[str, Any]]:
        samples, meta = _orig_extract(video, scene, area_dir, dt=dt, video_crops=video_crops)
        for s in samples:
            fr = s["frame"]
            dlg_roi = fr[10:124, 24:382]
            s["dlg_blue"] = float(
                ((dlg_roi[:, :, 0].astype(np.int16) - dlg_roi[:, :, 2].astype(np.int16)) > 12).mean()
            )
        return samples, meta

    ft.extract_scene_frames = _patched_extract_scene_frames


def build_polish_proof_sheet(
    reports: list[dict[str, Any]],
    vindex: qse.VideoIndex,
    resolver: qse.BaseMapResolver,
    map_cache: qse.MapCache,
    sprite_cache: qse.SpriteCache,
    dlg_by_scene: dict[str, dict[str, Any]],
    out_path: Path,
) -> Path:
    """Render side-by-side JP vs SIM visual comparison strip (3 key beats x 5 scenes)."""
    ft = _lazy_import("qa_full_timeline")
    out_path.parent.mkdir(parents=True, exist_ok=True)
    # 5 columns (scenes), 3 beat rows per scene -> compact high-res PNG
    beats_meta = {
        "397190101": [("sm0 Grace+Abel", 24.5), ("sm1 Rain+Lass", 45.0), ("sm2 Rain+Fina", 62.0)],
        "397190201": [("sm0 Jake+Abel+Jean", 76.0), ("sm1 Rain+Fina+Lass", 132.0), ("sm2 Rain+Lid+Lass", 164.0)],
        "397190301": [("sm0 Shera+Wilh", 190.0), ("sm1 Party 2x2", 282.0), ("sm2 Grace+Abel", 301.0)],
        "397190401": [("sm0 Abel+Grace", 321.0), ("sm0 Down Soldiers", 329.5), ("sm2 Wilh+Jake+Abel", 396.0)],
        "397190501": [("sm0 Flashback4", 448.0), ("sm2 Grace vs Party", 502.0), ("sm1 Finale 6-Party", 535.0)],
    }
    cols = 5
    rows_per_scene = 3
    cell_w, cell_h = 406, 360
    pair_w = cell_w * 2 + 8
    header_h = 44
    pad = 16
    sheet_w = pad + cols * (pair_w + pad)
    sheet_h = 56 + rows_per_scene * (cell_h + header_h + pad) + pad
    sheet = np.full((sheet_h, sheet_w, 3), 24, dtype=np.uint8)
    cv2.putText(sheet, "Area 719 (Empire of Light & Dark) 1:1 Archival Proof Sheet - JP (Left) vs SIM (Right)",
                (20, 36), cv2.FONT_HERSHEY_SIMPLEX, 0.9, (240, 240, 240), 2, cv2.LINE_AA)

    sc_lookup = {str(k): v for k, v in vindex.scenes.items()}
    rep_lookup = {str(r["scene_id"]): r for r in reports}

    for ci, sid in enumerate(["397190101", "397190201", "397190301", "397190401", "397190501"]):
        cpk_p = OUT_DIR / f"{sid}.cpk"
        _fn, raw = ebc.extract_event_bin_from_cpk(cpk_p)
        doc = ebc.decompile_event_bin(raw)
        sig = [(m["map_id"], m["width"], m["height"]) for m in doc["maps"]]
        base, _ = resolver.resolve(sig)
        sprite_cache.register_cpk(cpk_p)
        snames = {int(x["id"]): str(x["name"]) for x in doc.get("extra_resources") or []}
        dlgs = [dlg_by_scene[sid]["dlgs"][k] for k in sorted(dlg_by_scene[sid]["dlgs"])]
        holds = [max(10, int(round((d["t_end"] - d["t_start"]) * qse.SIM_FPS))) for d in dlgs]
        sim = ft.FullSimulator(doc, snames, holds + [60] * 32)
        sim.run_and_track(set())
        beat_frames: list[int] = []
        for _lbl, t_jp in beats_meta[sid]:
            target_dlg_idx = min(range(len(dlgs)), key=lambda i: abs(0.5 * (dlgs[i]["t_start"] + dlgs[i]["t_end"]) - t_jp))
            if sim.dlg_records:
                rec = sim.dlg_records[min(target_dlg_idx, len(sim.dlg_records) - 1)]
                f_idx = (int(rec["start_frame"]) + int(rec["end_frame"])) // 2
            else:
                f_idx = 0
            beat_frames.append(f_idx)
        sim2 = ft.FullSimulator(doc, snames, holds + [60] * 32)
        timeline = sim2.run_and_track(set(beat_frames))
        renderer = qse.SimRenderer(map_cache, sprite_cache, base)

        rep = rep_lookup.get(sid, {})
        tl = rep.get("timeline", {})
        cby = rep.get("counts_by_type", {})
        highs = sum(1 for d in rep.get("discrepancies", []) if d.get("severity") == "HIGH")
        x0 = pad + ci * (pair_w + pad)

        for ri, (label, t_jp) in enumerate(beats_meta[sid]):
            y0 = 56 + ri * (cell_h + header_h + pad)
            hdr_txt = f"{sid} | {label} | t={t_jp:.1f}s"
            if ri == 0:
                hdr_txt += f" | G3:{rep.get('status','?')} H={highs} BG={cby.get('static_bg_or_fx_diff',0)} mean={tl.get('mean_bg_diff','-')}"
            cv2.putText(sheet, hdr_txt, (x0, y0 + 28), cv2.FONT_HERSHEY_SIMPLEX, 0.55, (190, 230, 255), 1, cv2.LINE_AA)

            jp_fr = vindex.read_frame(sc_lookup[sid]["video_file"], t_jp)
            if jp_fr is None:
                jp_fr = np.zeros((qse.VIDEO_H, qse.VIDEO_W, 3), dtype=np.uint8)
            sim_snap = timeline.get(beat_frames[ri])
            sim_fr = renderer.render(sim_snap, draw_box=False) if sim_snap else np.zeros_like(jp_fr)

            jp_crop = cv2.resize(jp_fr[120:660, :], (cell_w, cell_h), interpolation=cv2.INTER_AREA)
            sim_crop = cv2.resize(sim_fr[120:660, :], (cell_w, cell_h), interpolation=cv2.INTER_AREA)
            sheet[y0 + header_h:y0 + header_h + cell_h, x0:x0 + cell_w] = jp_crop
            sheet[y0 + header_h:y0 + header_h + cell_h, x0 + cell_w + 8:x0 + cell_w + 8 + cell_w] = sim_crop

    cv2.imwrite(str(out_path), sheet)
    return out_path


def run_qa(dlg_by_scene: dict[str, dict[str, Any]]) -> dict[str, Any]:
    ft = _lazy_import("qa_full_timeline")
    _patch_qa_top_mounted()
    QA_OUT_DIR.mkdir(parents=True, exist_ok=True)
    vindex = qse.VideoIndex(OUT_DIR)
    resolver = qse.BaseMapResolver(OUT_DIR, JP_PACK, area=719)
    map_cache = qse.MapCache(JP_PACK)
    sprite_cache = qse.SpriteCache(JP_PACK)

    anchors: dict[str, list[dict[str, Any]]] = {}
    for sid, info in dlg_by_scene.items():
        anchors[sid] = [
            {"row_id": str(tid), "t_start": row["t_start"], "t_end": row["t_end"]}
            for tid, row in sorted(info["dlgs"].items())
        ]
    events_30_all, _ev_src = ft.load_events_30fps(OUT_DIR)
    crops = ft.load_video_crops(OUT_DIR)

    # Run Gate 2 (key beats + 4fps alignment) via qa_full_timeline
    reports: list[dict[str, Any]] = []
    all_strips: list[dict[str, Any]] = []
    crops_dir = QA_OUT_DIR / "crops"
    crops_dir.mkdir(parents=True, exist_ok=True)
    for sid, sc in sorted(vindex.scenes.items()):
        rep, strips = ft.audit_scene_full_timeline(
            sc,
            OUT_DIR,
            resolver,
            map_cache,
            sprite_cache,
            vindex,
            anchors,
            crops_dir,
            dt=0.25,
            events_30fps=(events_30_all or {}).get(sid),
            video_crops=crops,
        )
        reports.append(rep)
        all_strips.extend(strips)

    ft.build_discrepancy_strips(all_strips, QA_OUT_DIR / "discrepancy_strips.jpg", 719, len(vindex.scenes))
    proof_path = build_polish_proof_sheet(
        reports, vindex, resolver, map_cache, sprite_cache, dlg_by_scene,
        QA_OUT_DIR / "polish_proof_sheet.png",
    )
    summary = {
        "area": "719",
        "proof_sheet": str(proof_path),
        "scenes": [
            {
                "scene_id": r["scene_id"],
                "status": r["status"],
                "errors": r["errors"],
                "warnings": r["warnings"],
                "timeline": r["timeline"],
                "counts_by_type": r["counts_by_type"],
                "high_count": sum(1 for d in r.get("discrepancies", []) if d.get("severity") == "HIGH"),
                "med_count": sum(1 for d in r.get("discrepancies", []) if d.get("severity") == "MEDIUM"),
            }
            for r in reports
        ],
    }
    (QA_OUT_DIR / "qa_summary.json").write_text(json.dumps(summary, ensure_ascii=False, indent=2), encoding="utf-8")
    return summary


# ---------------------------------------------------------------------------
# Entrypoint
# ---------------------------------------------------------------------------

def main() -> int:
    global MAP_DIR, OUT_DIR
    ap = argparse.ArgumentParser()
    ap.add_argument("--maps", type=Path, default=R18_MAPS, help="Integrated 719 map CPKs, including native castle slots")
    ap.add_argument("--out-dir", type=Path, default=OUT_DIR, help="Event output directory, separate from the input maps")
    ap.add_argument("--qa", action="store_true", help="Run 4fps Gate 2/3 visual QA and generate polish_proof_sheet.png")
    args = ap.parse_args()
    MAP_DIR, OUT_DIR = args.maps.resolve(), args.out_dir.resolve()
    if MAP_DIR == OUT_DIR:
        ap.error("Choose a separate output directory for 719 events")
    OUT_DIR.mkdir(parents=True, exist_ok=True)

    dlg_by_scene = load_area719_dialogues()
    assets = build_custom_assets()

    builders = [
        build_397190101,
        build_397190201,
        build_397190301,
        build_397190401,
        build_397190501,
    ]
    sids = ["397190101", "397190201", "397190301", "397190401", "397190501"]

    total_fail = 0
    total_warn = 0
    total_dlgs = 0
    for sid, builder in zip(sids, builders):
        info = dlg_by_scene[sid]
        bundle = builder(info["dlgs"], info["tellers"], assets)
        cpk_path = write_scene_cpk(bundle)
        errs, warns, stats = verify_cpk_gate1(cpk_path, bundle, info["dlgs"])
        total_fail += len(errs)
        total_warn += len(warns)
        total_dlgs += stats["dlg_count"]
        print(f"[Gate1] {cpk_path.name}: dlgs={stats['dlg_count']} frames={stats['sim_frames']} bgms={stats['bgms']} FAIL={len(errs)} WARN={len(warns)}")
        for e in errs:
            print("  FAIL:", e)
        for w in warns:
            print("  WARN:", w)

    print(f"[Summary] 5 CPKs built | total_dialogues={total_dlgs} | FAIL={total_fail} | WARN={total_warn}")
    if total_fail > 0:
        return 1

    if args.qa:
        qa_sum = run_qa(dlg_by_scene)
        print(f"[QA] polish_proof_sheet -> {qa_sum['proof_sheet']}")
        for sc in qa_sum["scenes"]:
            print(
                f"  [QA] {sc['scene_id']}: status={sc['status']} "
                f"HIGH={sc['high_count']} MED={sc['med_count']} "
                f"counts={sc['counts_by_type']} tl={sc['timeline']}"
            )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
