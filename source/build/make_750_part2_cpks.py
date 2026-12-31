#!/usr/bin/env python3
"""Compile Area 750 (용기사의 숙명 / 竜騎士の宿命) Part 2 (Stages 5–8) scene CPKs.

Reads (read-only):
  - translations/story-reconstruct/750_s5_s6_dialogues.json
  - translations/story-reconstruct/750_s7_s8_dialogues.json
  - build/out/story_reconstruct/750/29750100.cpk (custom base map, submaps 6..12)
  - JP cast and monster pose sheets in D:/Downloads/ffbejpdata/ffbejpdata/
    (402110301.cpk, 3212010302.cpk, 3050010301.cpk, clean templates)

Outputs (under build/out/story_reconstruct/750/):
  - 397500501.cpk (sm6,  BGM 400303, 13 dialogues)
  - 397500502.cpk (sm7,  BGM 400316, 23 dialogues)
  - 397500601.cpk (sm8,  BGM 400106, 12 dialogues)
  - 397500602.cpk (sm9,  BGM 400303 -> 400107, 8 dialogues)
  - 397500603.cpk (sm9,  BGM 400303, 11 dialogues)
  - 397500701.cpk (sm9,  BGM 400310, 25 dialogues)
  - 397500702.cpk (sm10, BGM 400305, 12 dialogues)
  - 397500801.cpk (sm11, BGM 400307, 8 dialogues)
  - 397500802.cpk (sm12, BGM 400107 -> 400310, 13 dialogues)

Usage:
  PYTHONIOENCODING=utf-8 python -I -X utf8 build/make_750_part2_cpks.py
"""
from __future__ import annotations

import argparse
import io
import json
import re
import sys
from pathlib import Path
from typing import Any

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
try:
    import qa_story_episode as qse  # noqa: E402
except ImportError:  # (C-2) QA-only module excluded from release
    class _MissingQse:
        def __getattr__(self, name: str):
            raise ImportError("(C-2) tools/qa_story_episode.py required")

    qse = _MissingQse()  # type: ignore[assignment]

DIALOGUES_DIR = ROOT / "translations" / "story-reconstruct"
OUT_DIR = ROOT / "build" / "out" / "story_reconstruct" / "750"
MAP_297501_CPK = OUT_DIR / "29750100.cpk"

# Clean CriWare templates (Sorted=1, CpkMode=2, Align=8, all PNG slots 16 chars)
TEMPLATE_3FILE = JP_PACK / "737060701.cpk"  # 3 event files + 0 PNG slots
TEMPLATE_7FILE = JP_PACK / "132010902.cpk"  # 3 event files + 4 PNG slots
TEMPLATE_8FILE = JP_PACK / "171010803.cpk"  # 3 event files + 5 PNG slots

# Unique CCTextureCache-safe PNG filenames (prefix c750p2_, <= 16 chars, 0 collision with Part 1 or JP pack)
DUKE_POSE_PNG = "c750p2_duke.png"   # 232x232 copy of 402110301/npc100008401.png (spear-up + Ryunan's spear)
MYST_POSE_PNG = "c750p2_myst.png"   # 58x58   copy of 402110301/npc100008501.png (Mystea cast-up)
OLIF_POSE_PNG = "c750p2_olif.png"   # 58x58   copy of 402110301/npc100008601.png (Olif staff-up)
CHAR_POSE_PNG = "c750p2_char.png"   # 232x174 copy of 402110301/npc100008702.png (Charie dance-up row y=58)
WYV_SPRITE_PNG = "c750p2_wyv.png"   # 3212010302/npc900103540.png, flying row
DRG_SPRITE_PNG = "c750p2_drg.png"   # 802 only: grounded dragon and Ryunan's departure

# Cast NPC IDs (verified in npc1.cpk, all 232x232 = 58x58 cells)
NPC_DUKE = 100008400
NPC_MYSTEA = 100008500
NPC_OLIF = 100008600
NPC_CHARIE = 100008700
NPC_RYUNAN = 100008800

JP_CHAR_RE = re.compile(r"[\u3040-\u30ff\u3400-\u4dbf\u4e00-\u9fff\uff01-\uff5e]")


# ---------------------------------------------------------------------------
# JP sheets and the non-looping poses for the final cavern.
# ---------------------------------------------------------------------------

def _cavern_sheet(dragon: bytes, ryunan: bytes) -> bytes:
    """Keep the dragon intact and add four alpha levels of the original front pose."""
    body = Image.open(io.BytesIO(dragon)).convert("RGBA")
    npc = Image.open(io.BytesIO(ryunan)).convert("RGBA")
    if body.size != (464, 464) or npc.size != (232, 232):
        raise ValueError("Unexpected 750 cavern sprites")
    out = Image.new("RGBA", (464, 464 + 4*58))
    out.paste(body, (0, 0))
    pose = npc.crop((0, 0, 58, 58))
    alpha = pose.getchannel("A")
    for row, strength in enumerate((3, 2, 1, 0)):
        pose.putalpha(alpha.point(lambda a: round(a * strength / 3)))
        out.paste(pose, (0, 464 + row*58))
    raw = io.BytesIO()
    out.save(raw, "PNG")
    return raw.getvalue()


def load_part2_sprites() -> dict[str, bytes]:
    """Load the same poses seen in jp_full_LTU_4hCw9tE at 2301.8s and 2967s."""
    m402 = qse._load_plain_cpk_bytes(JP_PACK / "402110301.cpk")
    spear = Image.open(io.BytesIO(m402["npc100008401.png"])).convert("RGBA")
    if (spear.size != (232, 232) or not spear.crop((116, 0, 174, 116)).getbbox()
            or spear.crop((116, 116, 174, 232)).getbbox()):
        raise ValueError("Unexpected planted/collected spear cells")
    npc = f"npc{NPC_RYUNAN}.png"
    return {
        DUKE_POSE_PNG: m402["npc100008401.png"],
        MYST_POSE_PNG: m402["npc100008501.png"],
        OLIF_POSE_PNG: m402["npc100008601.png"],
        CHAR_POSE_PNG: m402["npc100008702.png"],
        WYV_SPRITE_PNG: qse._load_plain_cpk_bytes(JP_PACK / "3212010302.cpk")["npc900103540.png"],
        DRG_SPRITE_PNG: _cavern_sheet(
            qse._load_plain_cpk_bytes(JP_PACK / "3050010301.cpk")["npc900104910.png"],
            qse.extract_cpk_files(JP_PACK / "npc1.cpk", {npc})[npc],
        ),
    }


# ---------------------------------------------------------------------------
# Dialogue & Actor Builders
# ---------------------------------------------------------------------------

def load_part2_dialogues() -> dict[str, dict[str, Any]]:
    out: dict[str, dict[str, Any]] = {}
    for fn in ("750_s5_s6_dialogues.json", "750_s7_s8_dialogues.json"):
        d = json.loads((DIALOGUES_DIR / fn).read_text(encoding="utf-8"))
        for s in d["scenes"]:
            out[str(s["scene_id"])] = s
    return out


def _dmap(scene_json: dict[str, Any]) -> dict[str, dict[str, Any]]:
    return {str(row["row_id"]): row for row in scene_json["dialogue"]}


def _say(dmap: dict[str, dict[str, Any]], row_id: str) -> dict[str, Any]:
    """Embed verified Korean ko_event_text verbatim (already includes <name_npc=...><br>...<wait=...>)."""
    row = dmap[row_id]
    ko_ev = str(row["ko_event_text"])
    if JP_CHAR_RE.search(ko_ev):
        raise ValueError(f"Japanese char detected in ko_event_text {row_id}: {ko_ev!r}")
    if "," in ko_ev:
        raise ValueError(f"Unsafe ASCII comma in ko_event_text {row_id}: {ko_ev!r}")
    return {"say": ko_ev, "text_id": int(row_id)}


def _npc(
    name: str,
    eid: int,
    npc_id: int,
    pos: tuple[int, int],
    facing: str,
    size: tuple[int, int] = (58, 58),
    visible: bool = True,
    anime_setting: int = 0,
    layer: int = 2,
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
    image_x: int = 0,
    image_y: int = 0,
    visible: bool = True,
    layer: int = 2,
    revers: int = 0,
    anime_setting: int = 0,
    anime_pattern: int = 0,
    anime_frame: int = 0,
) -> dict[str, Any]:
    d: dict[str, Any] = {
        "name": name,
        "event_id": eid,
        "image_id": image_id,
        "image_x": image_x,
        "image_y": image_y,
        "size": size,
        "pos": pos,
        "dir": "down",  # Gate 1 invariant: EVENT_TYPE_OBJECT pg.dir MUST be 0
        "visible": visible,
        "scale": 186,
        "layer": layer,
    }
    if revers:
        d["revers"] = revers
    if anime_setting:
        d["anime_setting"] = anime_setting
    if anime_pattern:
        d["anime_pattern"] = anime_pattern
    if anime_frame:
        d["anime_frame"] = anime_frame
    return d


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


# ---------------------------------------------------------------------------
# 1. Scene 397500501 — 류난의 인도 [29750100 sm6, BGM 400303, 13 dialogues]
# ---------------------------------------------------------------------------

def build_scene_397500501_spec(scene_json: dict[str, Any]) -> dict[str, Any]:
    dmap = _dmap(scene_json)
    return {
        "version": ebc.DEFAULT_VERSION,
        "map_id": 6,
        "base_map_cpk": MAP_297501_CPK,
        "start_tile": (10, 14),
        "start_dir": "down",
        # JP frame origins (165,239) -> (165,297) -> (397,297).
        "camera": {"pos": (485, 809)},
        "bgm": "la303_dungeon_cave1.acb",  # 400303
        "bgm_fade": 60,
        "fade_in": {"rgb": (0, 0, 0), "speed": 3, "layer": 3, "hold": 18},
        "fade_out": {"rgb": (0, 0, 0), "speed": 3, "layer": 3, "hold": 24},
        "letterbox": False,
        "tellers": {},
        "actors": [
            _npc("charie", 200001, NPC_CHARIE, (426, 654), "up"),
            _npc("ryunan", 200002, NPC_RYUNAN, (598, 160), "down"),  # offscreen north cavern path
        ],
        "steps": [
            # Pre-d1 (1641.6..1643.35s): Charie looks around (up -> right -> left)
            {"wait": 48},
            {"dir": "charie", "facing": "right", "sync": True},
            {"wait": 42},
            {"dir": "charie", "facing": "left", "sync": True},
            {"wait": 24},
            {"letterbox": True},
            {"wait": 10},
            _say(dmap, "210001"),
            # Gap d1->d2 (1647.7..1652.95s): quiet pause (3.5s), Ryunan drops down (1651.2..1651.85s), holds down until 1652.4s then turns left
            {"wait": 210},
            {"move": "ryunan", "to_pos": (598, 654), "speed": 120},
            {"wait": 40},
            {"dir": "ryunan", "facing": "left", "sync": True},
            {"wait": 26},
            # d2 (1652.95..1655.20s): Charie turns right mid-d2 (~1653.6s)
            {
                "parallel": [
                    _say(dmap, "210002"),
                    {"wait": 36},
                    {"dir": "charie", "facing": "right"},
                ]
            },
            {"wait": 18},
            _say(dmap, "210003"),
            {"wait": 18},
            # d4 (1658.95..1662.25s): Charie steps right one tile mid-line.
            {
                "parallel": [
                    _say(dmap, "210004"),
                    {"wait": 54},
                    {"move": "charie", "to_pos": (484, 654), "speed": 20},
                ]
            },
            {"wait": 18},
            # Gap d4->d5 (1662.25..1663.95s): Charie looks up -> left during gap, then down as d5 starts
            {"dir": "charie", "facing": "up", "sync": True},
            {"wait": 20},
            {"dir": "charie", "facing": "left", "sync": True},
            {"wait": 30},
            {"dir": "charie", "facing": "down", "sync": True},
            _say(dmap, "210005"),
            {"wait": 18},
            # d6 (1668.10..1672.00s): Charie turns right toward Ryunan (~1668.8s)
            {
                "parallel": [
                    _say(dmap, "210006"),
                    {"wait": 42},
                    {"dir": "charie", "facing": "right"},
                ]
            },
            {"wait": 18},
            _say(dmap, "210007"),
            {"wait": 14},
            # Gap d7->d8 (1677.55..1679.65s): note (♫) emote over Charie (30fps: 1678.02..1679.27s)
            {"emote": "charie", "kind": "note", "frames": 75, "offset_x": 0, "offset_y": -10},
            {"wait": 16},
            _say(dmap, "210008"),
            {"wait": 16},
            # Gap d8->d9 (1683.35s): Ryunan turns down looking toward water flow
            {"dir": "ryunan", "facing": "down", "sync": True},
            {"wait": 10},
            _say(dmap, "210009"),
            {"wait": 16},
            # d10 (1687.45..1690.15s): Charie turns down ("물이 떨어지는...")
            {"dir": "charie", "facing": "down", "sync": True},
            _say(dmap, "210010"),
            {"wait": 12},
            # JP 1690.65..1693.55. The camera follows four of Charie's five
            # eastward tiles. Ryunan stays on the same rock and turns in place.
            {
                "parallel": [
                    {"camera": {"to_pos": (485, 867), "speed": 20}},
                    {"move": "charie", "to_pos": (484, 712), "speed": 20},
                ]
            },
            {
                "parallel": [
                    {"camera": {"to_pos": (717, 867), "speed": 20}},
                    {"move": "charie", "to_pos": (774, 712), "speed": 20},
                    {"wait": 100},
                    {"dir": "ryunan", "facing": "right"},
                    # d11 opens as the camera stops. Charie finishes the last
                    # tile before turning to face Ryunan, still mid-line.
                    {"wait": 21},
                    _say(dmap, "210011"),
                    {"wait": 34},
                    {"dir": "charie", "facing": "left"},
                ]
            },
            {"wait": 16},
            # Gap d11->d12 (1696.60..1698.40s): anger (💢) emote + SE over Charie (30fps: 1697.28..1698.00s)
            {"se": 101},
            {"emote": "charie", "kind": "anger", "frames": 60, "offset_x": 0, "offset_y": -10},
            {"wait": 14},
            _say(dmap, "210012"),
            {"wait": 18},
            # d13 (1702.60..1704.70s): Ryunan turns down ("……흐응. 뭐 됐어.")
            {"dir": "ryunan", "facing": "down", "sync": True},
            _say(dmap, "210013"),
            {"wait": 10},
            {"letterbox": False},
            # JP 1704.7..1710.3. Ryunan walks four tiles south, then behind
            # the near fall. Charie watches from the ledge through the fade.
            {"wait": 16},
            {
                "parallel": [
                    {"move": "ryunan", "to_pos": (598, 886), "speed": 20},
                    {"wait": 60},
                    {"dir": "charie", "facing": "down"},
                ]
            },
            {"move": "ryunan", "to_pos": (1040, 886), "speed": 20, "sync": False},
            {"wait": 160},
            {"bgm_fadeout": 60},
        ],
    }


# ---------------------------------------------------------------------------
# 2. Scene 397500502 — 동료와의 유대 [29750100 sm7, BGM 400316, 23 dialogues]
# ---------------------------------------------------------------------------

def build_scene_397500502_spec(scene_json: dict[str, Any]) -> dict[str, Any]:
    dmap = _dmap(scene_json)
    return {
        "version": ebc.DEFAULT_VERSION,
        "map_id": 7,
        "base_map_cpk": MAP_297501_CPK,
        "start_tile": (10, 14),
        "start_dir": "down",
        "camera": {"pos": (551, 799)},
        "bgm": "la316_dungeon_snowfield1.acb",  # 400316
        "bgm_fade": 60,
        "fade_in": {"rgb": (0, 0, 0), "speed": 3, "layer": 3, "hold": 18},
        "fade_out": {"rgb": (0, 0, 0), "speed": 3, "layer": 3, "hold": 24},
        "letterbox": False,
        "tellers": {},
        "actors": [
            _npc("ryunan", 200001, NPC_RYUNAN, (330, 380), "down"),
            _npc("charie", 200002, NPC_CHARIE, (330, 290), "down"),
        ],
        "steps": [
            # Pre-d1 (1875.5..1878.6s): Ryunan leads down-right to upper pool (557, 535); Charie follows to (440, 538)
            {
                "parallel": [
                    {"move": "ryunan", "to_pos": (557, 535), "speed": 22},
                    {"wait": 24},
                    {"move": "charie", "to_pos": (440, 538), "speed": 22},
                ]
            },
            {"dir": "ryunan", "facing": "left", "sync": False},
            {"dir": "charie", "facing": "down", "sync": True},
            {"letterbox": True},
            {"wait": 10},
            # d1 (1878.6..1881.5s): Charie starts facing down briefly, then turns right toward Ryunan (~1879.2s)
            {
                "parallel": [
                    _say(dmap, "210001"),
                    {"wait": 36},
                    {"dir": "charie", "facing": "right"},
                ]
            },
            {"wait": 18},
            _say(dmap, "210002"),
            {"wait": 18},
            _say(dmap, "210003"),
            {"wait": 18},
            _say(dmap, "210004"),
            {"wait": 18},
            # d5 (1892.7..1896.75s): Charie turns down thoughtfully
            {"dir": "charie", "facing": "down", "sync": True},
            _say(dmap, "210005"),
            {"wait": 14},
            # Gap d5->d6 (1896.75..1899.90s): Charie walks right around below Ryunan to (654, 596)
            {
                "parallel": [
                    {"move": "charie", "to_pos": (654, 596), "speed": 18},
                    {"wait": 45},
                    {"dir": "ryunan", "facing": "down"},
                    {"wait": 45},
                    {"dir": "ryunan", "facing": "right"},
                ]
            },
            {"dir": "charie", "facing": "right", "sync": True},
            {"wait": 14},
            _say(dmap, "210006"),
            {"wait": 18},
            _say(dmap, "210007"),
            {"wait": 16},
            # d8 (1908.75..1913.10s): Charie turns left toward Ryunan
            {"dir": "charie", "facing": "left", "sync": True},
            _say(dmap, "210008"),
            {"wait": 18},
            _say(dmap, "210009"),
            {"wait": 18},
            _say(dmap, "210010"),
            {"wait": 18},
            _say(dmap, "210011"),
            {"wait": 18},
            _say(dmap, "210012"),
            {"wait": 42},
            # Gap d12->d13 (1930.0..1931.5s): Charie walks down to (654, 773) while camera pans down to (551, 917)
            {
                "parallel": [
                    {"move": "charie", "to_pos": (654, 773), "speed": 18},
                    {"camera": {"to_pos": (551, 917), "speed": 20}},
                    {"wait": 24},
                    {"dir": "ryunan", "facing": "down"},
                ]
            },
            {"wait": 12},
            # d13 (1931.4..1934.85s): Charie turns up toward Ryunan ("누나 연인이야?")
            {
                "parallel": [
                    _say(dmap, "210013"),
                    {"wait": 30},
                    {"dir": "charie", "facing": "up"},
                ]
            },
            {"wait": 14},
            # Gap d13->d14 (1934.85..1938.0s): (!) emote + SE, then Charie rushes up to (653, 539) facing left BEFORE d14!
            {"se": 101},
            {"emote": "charie", "kind": "exclamation", "frames": 72, "offset_x": 0, "offset_y": -10},
            {
                "parallel": [
                    {"move": "charie", "to_pos": (653, 539), "speed": 35},
                    {"wait": 54},
                    {"dir": "ryunan", "facing": "right"},
                ]
            },
            {"dir": "charie", "facing": "left", "sync": True},
            {"wait": 10},
            # d14 (1938.0..1941.4s): Charie briefly glances down mid-d14 (~1938.75..1939.1s) then back left
            {
                "parallel": [
                    _say(dmap, "210014"),
                    {"wait": 45},
                    {"dir": "charie", "facing": "down"},
                    {"wait": 30},
                    {"dir": "charie", "facing": "left"},
                ]
            },
            {"wait": 18},
            _say(dmap, "210015"),
            {"wait": 14},
            # Gap d15->d16 (1945.5..1947.5s): Charie walks down to (653, 682) facing down, Ryunan turns down
            {
                "parallel": [
                    {"move": "charie", "to_pos": (653, 682), "speed": 18},
                    {"wait": 30},
                    {"dir": "ryunan", "facing": "down"},
                ]
            },
            {"wait": 12},
            _say(dmap, "210016"),
            {"wait": 18},
            _say(dmap, "210017"),
            {"wait": 18},
            _say(dmap, "210018"),
            {"wait": 18},
            _say(dmap, "210019"),
            {"wait": 30},
            # Gap d19->d20 (1966.0..1968.2s): Charie walks south offscreen leaving Ryunan behind
            {"move": "charie", "to_pos": (653, 1280), "speed": 20},
            {"wait": 10},
            _say(dmap, "210020"),
            {"wait": 16},
            _say(dmap, "210021"),
            {"wait": 12},
            # Gap d21->d22 (1972.2..1977.2s): Ryunan steps left, fast pan right (551->862) then fast pan down (917->1652)!
            {"letterbox": False},
            {
                "parallel": [
                    {"move": "ryunan", "to_pos": (450, 535), "speed": 22},
                    {"wait": 36},
                    {"camera": {"to_pos": (862, 917), "speed": 58}},
                    {"move": "charie", "to_pos": (809, 1310), "speed": 40},
                ]
            },
            {
                "parallel": [
                    {"camera": {"to_pos": (862, 1652), "speed": 66}},
                    {"move": "charie", "to_pos": (809, 1419), "speed": 15},
                ]
            },
            # Offscreen cleanup: hide Ryunan (far north dy=-1117 >= 568)
            {"hide": "ryunan", "sync": True},
            # Charie looks around (down -> left -> up -> down) realizing Ryunan is gone
            {"wait": 24},
            {"dir": "charie", "facing": "left", "sync": True},
            {"wait": 30},
            {"dir": "charie", "facing": "up", "sync": True},
            {"wait": 42},
            {"dir": "charie", "facing": "down", "sync": True},
            {"letterbox": True},
            {"wait": 10},
            # d22 (1977.2..1980.5s): starts down, turns up mid-d22 (~1977.75s)
            {
                "parallel": [
                    _say(dmap, "210022"),
                    {"wait": 30},
                    {"dir": "charie", "facing": "up"},
                ]
            },
            {"wait": 18},
            # d23 (1981.0..1984.5s): starts up, turns down mid-d23 (~1982.0s)
            {
                "parallel": [
                    _say(dmap, "210023"),
                    {"wait": 54},
                    {"dir": "charie", "facing": "down"},
                ]
            },
            {"wait": 12},
            {"letterbox": False},
            # Post d23 (1985..1986.5s): Charie walks south down tunnel
            {"move": "charie", "to_pos": (809, 1620), "speed": 20},
            {"bgm_fadeout": 60},
        ],
    }


# ---------------------------------------------------------------------------
# 3. Scene 397500601 — 무거운 책임을 나누는 자 [29750100 sm8, BGM 400106, 12 dialogues]
# ---------------------------------------------------------------------------

def build_scene_397500601_spec(scene_json: dict[str, Any]) -> dict[str, Any]:
    dmap = _dmap(scene_json)
    return {
        "version": ebc.DEFAULT_VERSION,
        "map_id": 8,
        "base_map_cpk": MAP_297501_CPK,
        "start_tile": (10, 14),
        "start_dir": "down",
        "camera": {"pos": (551, 803)},
        "bgm": "la106_event_bonds.acb",  # 400106
        "bgm_fade": 60,
        "fade_in": {"rgb": (0, 0, 0), "speed": 3, "layer": 3, "hold": 18},
        "fade_out": {"rgb": (0, 0, 0), "speed": 3, "layer": 3, "hold": 24},
        "letterbox": False,
        "tellers": {},
        "actors": [
            _npc("mystea", 200001, NPC_MYSTEA, (870, 651), "left"),  # offscreen east
            _npc("duke", 200002, NPC_DUKE, (900, 766), "left"),      # offscreen east
            _npc("olif", 200003, NPC_OLIF, (930, 710), "left"),      # offscreen east
        ],
        "steps": [
            # Pre-d1 (2024.6..2031.8s): Exact orthogonal X-first then Y-up walk-in at speed=21
            {"wait": 42},
            {
                "parallel": [
                    {"move": "mystea", "to_pos": (405, 651), "speed": 21},
                    {"move": "duke", "to_pos": (435, 766), "speed": 21},
                    {"wait": 18},
                    {"move": "olif", "to_pos": (583, 710), "speed": 21},
                ]
            },
            {
                "parallel": [
                    {"move": "mystea", "to_pos": (346, 651), "speed": 21},
                    {"move": "duke", "to_pos": (435, 706), "speed": 21},
                ]
            },
            {
                "parallel": [
                    {"move": "mystea", "to_pos": (346, 475), "speed": 21},
                    {"move": "duke", "to_pos": (435, 650), "speed": 21},
                ]
            },
            {"wait": 30},
            {"letterbox": True},
            {"wait": 10},
            # d1 (2032.3..2035.8s): Mystea stays facing up at opening, turns down mid-d1
            {
                "parallel": [
                    _say(dmap, "210001"),
                    {"wait": 30},
                    {"dir": "mystea", "facing": "down"},
                ]
            },
            {"wait": 18},
            # d2 (2036.5..2039.5s): Olif starts facing left, turns up mid-d2 (~2037.2s)
            {
                "parallel": [
                    _say(dmap, "210002"),
                    {"wait": 36},
                    {"dir": "olif", "facing": "up"},
                ]
            },
            # Gap d2->d3 (2039.5..2047s): Mystea holds down briefly, then turns up & walks north offscreen; camera pans down
            {"wait": 36},
            {"dir": "mystea", "facing": "up", "sync": True},
            {"wait": 24},
            {
                "parallel": [
                    {"move": "mystea", "to_pos": (346, 120), "speed": 18},
                    {"camera": {"to_pos": (551, 920), "speed": 12}},
                    {"wait": 60},
                    {"emote": "duke", "kind": "gloom", "frames": 80, "offset_x": 0, "offset_y": -10},
                ]
            },
            {"hide": "mystea", "sync": True},
            {"move": "duke", "to_pos": (435, 708), "speed": 12, "face_dir": False},
            {"wait": 24},
            # d3 (2047.2..2050.8s): Duke turns right mid-d3 (~2047.8s)
            {
                "parallel": [
                    _say(dmap, "210003"),
                    {"wait": 36},
                    {"dir": "duke", "facing": "right"},
                ]
            },
            {"wait": 18},
            {"dir": "olif", "facing": "left", "sync": True},
            _say(dmap, "210004"),
            {"wait": 18},
            # d5 (2057.4..2060s): Olif turns down mid-d5 (~2058.8s)
            {
                "parallel": [
                    _say(dmap, "210005"),
                    {"wait": 84},
                    {"dir": "olif", "facing": "down"},
                ]
            },
            {"wait": 18},
            _say(dmap, "210006"),
            {"wait": 18},
            _say(dmap, "210007"),
            {"wait": 18},
            # d8 (2069.8..2073s): Olif turns left back toward Duke (~2070.1s)
            {
                "parallel": [
                    _say(dmap, "210008"),
                    {"wait": 24},
                    {"dir": "olif", "facing": "left"},
                ]
            },
            {"wait": 18},
            _say(dmap, "210009"),
            {"wait": 18},
            _say(dmap, "210010"),
            {"wait": 18},
            _say(dmap, "210011"),
            {"wait": 18},
            # d12 (2088.1..2091s): Duke turns left thoughtfully
            {"dir": "duke", "facing": "left", "sync": True},
            _say(dmap, "210012"),
            {"wait": 18},
            {"letterbox": False},
            {"wait": 30},
            {"bgm_fadeout": 60},
        ],
    }


# ---------------------------------------------------------------------------
# 4. Scene 397500602 — 미스테아의 책략 [29750100 sm9, BGM 400303->400107, 8 dlgs]
# ---------------------------------------------------------------------------

def build_scene_397500602_spec(
    scene_json: dict[str, Any],
    sprites: dict[str, bytes],
) -> dict[str, Any]:
    dmap = _dmap(scene_json)
    return {
        "version": ebc.DEFAULT_VERSION,
        "map_id": 9,
        "base_map_cpk": MAP_297501_CPK,
        "start_tile": (10, 14),
        "start_dir": "down",
        "camera": {"pos": (551, 799)},
        "bgm": "la303_dungeon_cave1.acb",  # 400303 -> switches to 400107 when Wyvern attacks
        "bgm_fade": 60,
        "fade_in": {"rgb": (0, 0, 0), "speed": 3, "layer": 3, "hold": 18},
        "fade_out": {"rgb": (0, 0, 0), "speed": 3, "layer": 3, "hold": 24},
        "letterbox": False,
        "tellers": {},
        "extra_resources": [
            {"id": 30001, "name": DUKE_POSE_PNG},
            {"id": 30002, "name": MYST_POSE_PNG},
            {"id": 30003, "name": OLIF_POSE_PNG},
            {"id": 30004, "name": CHAR_POSE_PNG},
            {"id": 30005, "name": WYV_SPRITE_PNG},
        ],
        "extra_files": {
            DUKE_POSE_PNG: sprites[DUKE_POSE_PNG],
            MYST_POSE_PNG: sprites[MYST_POSE_PNG],
            OLIF_POSE_PNG: sprites[OLIF_POSE_PNG],
            CHAR_POSE_PNG: sprites[CHAR_POSE_PNG],
            WYV_SPRITE_PNG: sprites[WYV_SPRITE_PNG],
        },
        "actors": [
            _npc("charie", 200001, NPC_CHARIE, (494, 545), "up"),
            _npc("duke", 200002, NPC_DUKE, (494, 1420), "up"),  # runs in from south offscreen
            _npc("olif", 200003, NPC_OLIF, (375, 1071), "up"),
            _npc("mystea", 200004, NPC_MYSTEA, (494, 1071), "up"),
            # Four 20-frame wing poses. Keep the entire 116px cell above the camera before the dive.
            _obj("wyvern", 200005, 30005, (436, 0), size=(116, 116), layer=3,
                 anime_setting=1, anime_pattern=4, anime_frame=20),
            # Battle stances revealed at post-d8 (2299.4..2302.7s)
            _obj("duke_bat", 200006, 30001, (494, 611), size=(58, 116), image_x=58, image_y=0, visible=False),
            _obj("myst_bat", 200007, 30002, (494, 897), size=(58, 58), visible=False),
            _obj("olif_bat", 200008, 30003, (375, 928), size=(58, 58), visible=False),
            _obj("char_bat", 200009, 30004, (558, 725), size=(58, 58), image_x=0, image_y=58, visible=False),
        ],
        "steps": [
            # Pre-d1 (2252..2255.4s): Duke runs north into chamber stopping at (494, 836)
            {"wait": 30},
            {"move": "duke", "to_pos": (494, 836), "speed": 30},
            {"letterbox": True},
            {"wait": 10},
            # d1 (2255.4..2259s): Charie turns down toward Duke (~2255.8s)
            {
                "parallel": [
                    _say(dmap, "210001"),
                    {"wait": 24},
                    {"dir": "charie", "facing": "down"},
                ]
            },
            {"wait": 12},
            # d2 (2259.5..2262.5s): Charie runs down toward Duke (545 -> 692)
            {
                "parallel": [
                    _say(dmap, "210002"),
                    {"wait": 18},
                    {"move": "charie", "to_pos": (494, 692), "speed": 20},
                ]
            },
            {"wait": 18},
            # Gap d2->d3: the wyvern hovers at y=459 by 2264.3s (camera y=799).
            {"bgm_fadeout": 60},
            {
                "parallel": [
                    {"move": "wyvern", "to_pos": (436, 459), "speed": 60, "face_dir": False},
                    {"se": 101},
                    {"emote": "duke", "kind": "exclamation", "frames": 78, "offset_x": 0, "offset_y": -10},
                ]
            },
            {"bgm": "la107_event_emergency.acb", "fade": 0},
            {"wait": 10},
            _say(dmap, "210003"),
            {"wait": 10},
            # Gap d3->d4 (2268.8..2271.2s): Duke shields Charie; Fire breath + Mystea's Pink Magic Barrier; Wyvern flies offscreen north!
            {
                "parallel": [
                    {"move": "duke", "to_pos": (494, 719), "speed": 30},
                    {"move": "charie", "to_pos": (558, 719), "speed": 24},
                ]
            },
            {"dir": "charie", "facing": "left", "sync": True},
            {"se": 3},
            _bmb("2008", 2008, "bm_2008_fire2_void.bmb", 548, 773, scale=110),
            {"wait": 18},
            _bmb("2239", 2239, "map_storyevent05_magicbarrier.bmb", 548, 773, scale=100),
            # The retreat overlaps the first part of d4, while the barrier is still up.
            {"move": "wyvern", "to_pos": (436, 0), "speed": 66, "face_dir": False, "sync": False},
            {"wait": 28},
            _say(dmap, "210004"),
            {"wait": 16},
            # d5 (2275.2..2278s): Duke & Charie turn down hearing Olif & Mystea (~2275.8s)
            {
                "parallel": [
                    _say(dmap, "210005"),
                    {"wait": 30},
                    {"dir": "duke", "facing": "down"},
                    {"dir": "charie", "facing": "down"},
                ]
            },
            {"wait": 45},
            # Gap d5->d6 (2278.0..2286.0s = 480f exact): wait 45f, pan down 146f, Mystea left 48f -> up 45f, pan up 97f, hold 36f -> Olif right + 48f beat!
            {"camera": {"to_pos": (551, 1091), "speed": 20}},
            {"dir": "mystea", "facing": "left", "sync": True},
            {"wait": 48},
            {"dir": "mystea", "facing": "up", "sync": True},
            {"wait": 45},
            {
                "parallel": [
                    {"camera": {"to_pos": (551, 917), "speed": 18}},
                    {"move": "olif", "to_pos": (375, 928), "speed": 15},
                    {"move": "mystea", "to_pos": (494, 897), "speed": 18},
                ]
            },
            {"wait": 36},
            {"dir": "olif", "facing": "right", "sync": True},
            {"wait": 48},
            _say(dmap, "210006"),
            {"wait": 18},
            _say(dmap, "210007"),
            {"wait": 18},
            # d8 (2294.3..2298s): Duke & Olif hold down/right at opening, turn up mid-d8 (~2295.2s)
            {"dir": "charie", "facing": "up", "sync": True},
            {
                "parallel": [
                    _say(dmap, "210008"),
                    {"wait": 54},
                    {"dir": "duke", "facing": "up"},
                    {"dir": "olif", "facing": "up"},
                ]
            },
            {"wait": 12},
            {"letterbox": False},
            {"wait": 48},
            # Post d8 (2299.5..2302.7s): All 4 assume battle stances & Wyvern swoops down!
            {"se": 3},
            {"swap_pose": ("duke", "duke_bat")},
            {"swap_pose": ("charie", "char_bat")},
            {"swap_pose": ("mystea", "myst_bat")},
            {"swap_pose": ("olif", "olif_bat")},
            {"move": "wyvern", "to_pos": (436, 490), "speed": 60, "face_dir": False},
            {"wait": 30},
            {"bgm_fadeout": 60},
        ],
    }


# ---------------------------------------------------------------------------
# 5. Scene 397500603 — 해후와 화해 [29750100 sm9, BGM 400303, 11 dialogues]
# ---------------------------------------------------------------------------

def build_scene_397500603_spec(scene_json: dict[str, Any]) -> dict[str, Any]:
    dmap = _dmap(scene_json)
    return {
        "version": ebc.DEFAULT_VERSION,
        "map_id": 9,
        "base_map_cpk": MAP_297501_CPK,
        "start_tile": (10, 14),
        "start_dir": "down",
        "camera": {"pos": (551, 799)},
        "bgm": "la303_dungeon_cave1.acb",  # 400303
        "bgm_fade": 60,
        "fade_in": {"rgb": (0, 0, 0), "speed": 3, "layer": 3, "hold": 18},
        "fade_out": {"rgb": (0, 0, 0), "speed": 3, "layer": 3, "hold": 24},
        "letterbox": False,
        "tellers": {},
        "actors": [
            _npc("duke", 200001, NPC_DUKE, (494, 662), "right"),
            _npc("charie", 200002, NPC_CHARIE, (608, 663), "left"),
            _npc("olif", 200003, NPC_OLIF, (436, 811), "up"),
            _npc("mystea", 200004, NPC_MYSTEA, (551, 779), "up"),
            _npc("ryunan", 200005, NPC_RYUNAN, (491, 140), "down"),  # walks in from north after d8
        ],
        "steps": [
            {"wait": 16},
            {"letterbox": True},
            {"wait": 10},
            _say(dmap, "210001"),
            {"wait": 18},
            # d2 (2345.7..2349s): Duke turns down after apologizing (~2346.3s)
            {
                "parallel": [
                    _say(dmap, "210002"),
                    {"wait": 36},
                    {"dir": "duke", "facing": "down"},
                ]
            },
            {"wait": 18},
            _say(dmap, "210003"),
            {"wait": 18},
            _say(dmap, "210004"),
            {"wait": 18},
            _say(dmap, "210005"),
            {"wait": 18},
            _say(dmap, "210006"),
            {"wait": 18},
            _say(dmap, "210007"),
            {"wait": 18},
            # d8 (2373.3..2376s): Duke turns right toward Charie (~2373.8s)
            {
                "parallel": [
                    _say(dmap, "210008"),
                    {"wait": 28},
                    {"dir": "duke", "facing": "right"},
                ]
            },
            {"wait": 58},
            # Gap d8->d9 (2377.5..2381.6s): Ryunan walks down from north to (491, 488)
            {"move": "ryunan", "to_pos": (491, 488), "speed": 20},
            {"wait": 18},
            # d9 (2381.6..2384.5s): Duke & Charie turn up toward Ryunan (~2382.1s)
            {
                "parallel": [
                    _say(dmap, "210009"),
                    {"wait": 24},
                    {"dir": "duke", "facing": "up"},
                    {"dir": "charie", "facing": "up"},
                ]
            },
            {"wait": 14},
            # d10 (2386.0..2389s): exclamation (!) emote over Duke mid-d10 (30fps: 2386.78..2388.17s)
            {
                "parallel": [
                    _say(dmap, "210010"),
                    {"wait": 45},
                    {"se": 101},
                    {"emote": "duke", "kind": "exclamation", "frames": 80, "offset_x": 0, "offset_y": -10},
                ]
            },
            {"wait": 18},
            _say(dmap, "210011"),
            {"wait": 18},
            {"letterbox": False},
            {"wait": 30},
            {"bgm_fadeout": 60},
        ],
    }


# ---------------------------------------------------------------------------
# 6. Scene 397500701 — 영웅의 진실 [29750100 sm9, BGM 400310, 25 dialogues]
# ---------------------------------------------------------------------------

def build_scene_397500701_spec(scene_json: dict[str, Any]) -> dict[str, Any]:
    dmap = _dmap(scene_json)
    return {
        "version": ebc.DEFAULT_VERSION,
        "map_id": 9,
        "base_map_cpk": MAP_297501_CPK,
        "start_tile": (10, 14),
        "start_dir": "down",
        "camera": {"pos": (551, 799)},
        "bgm": "la310_dungeon_bog1.acb",  # 400310
        "bgm_fade": 60,
        "fade_in": {"rgb": (0, 0, 0), "speed": 3, "layer": 3, "hold": 18},
        "fade_out": {"rgb": (0, 0, 0), "speed": 3, "layer": 3, "hold": 24},
        "letterbox": False,
        "tellers": {},
        "actors": [
            _npc("ryunan", 200001, NPC_RYUNAN, (491, 488), "down"),
            _npc("duke", 200002, NPC_DUKE, (494, 662), "up"),
            _npc("charie", 200003, NPC_CHARIE, (608, 662), "up"),
            _npc("olif", 200004, NPC_OLIF, (436, 811), "up"),
            _npc("mystea", 200005, NPC_MYSTEA, (551, 779), "up"),
        ],
        "steps": [
            {"wait": 54},
            {"dir": "charie", "facing": "left", "sync": True},
            {"letterbox": True},
            {"wait": 10},
            # d1 (2424.0..2427.5s): Duke turns right toward Charie (~2424.8s)
            {
                "parallel": [
                    _say(dmap, "210001"),
                    {"wait": 42},
                    {"dir": "duke", "facing": "right"},
                ]
            },
            {"wait": 14},
            # d2 (2428.2..2431.7s): Olif steps up (811->780), Duke turns down (~2429.0s)
            {
                "parallel": [
                    {"move": "olif", "to_pos": (436, 780), "speed": 14},
                    _say(dmap, "210002"),
                    {"wait": 45},
                    {"dir": "duke", "facing": "down"},
                ]
            },
            {"wait": 18},
            _say(dmap, "210003"),
            {"wait": 18},
            _say(dmap, "210004"),
            {"wait": 16},
            # Gap d4->d5 (2440.4..2442.2s): Duke & Charie turn up toward Ryunan
            {"dir": "duke", "facing": "up", "sync": False},
            {"dir": "charie", "facing": "up", "sync": True},
            {"wait": 14},
            _say(dmap, "210005"),
            {"wait": 18},
            # Gap d5->d6 (2444.3..2449.8s): Vision shimmer VFX over Ryunan + 4x simultaneous (!) emotes (30fps: 2448.15..2449.40s)
            {"se": 101},
            _bmb("1065", 1065, "map_crystal_fina_002_appear.bmb", 545, 542, scale=90),
            {"wait": 90},
            {
                "parallel": [
                    {"emote": "duke", "kind": "exclamation", "frames": 75, "offset_x": 0, "offset_y": -10},
                    {"emote": "charie", "kind": "exclamation", "frames": 75, "offset_x": 0, "offset_y": -10},
                    {"emote": "olif", "kind": "exclamation", "frames": 75, "offset_x": 0, "offset_y": -10},
                    {"emote": "mystea", "kind": "exclamation", "frames": 75, "offset_x": 0, "offset_y": -10},
                ]
            },
            {"wait": 16},
            _say(dmap, "210006"),
            {"wait": 18},
            _say(dmap, "210007"),
            {"wait": 18},
            _say(dmap, "210008"),
            {"wait": 18},
            _say(dmap, "210009"),
            {"wait": 36},
            # Gap d9->d10 (2464.8..2467.8s): Ryunan walks DOWN first (488->548) then RIGHT (491->752); party turns right sequentially
            {"move": "ryunan", "to_pos": (491, 548), "speed": 20},
            {
                "parallel": [
                    {"move": "ryunan", "to_pos": (752, 548), "speed": 20},
                    {"wait": 28},
                    {"dir": "duke", "facing": "right"},
                    {"dir": "olif", "facing": "right"},
                    {"wait": 54},
                    {"dir": "charie", "facing": "right"},
                    {"dir": "mystea", "facing": "right"},
                ]
            },
            {"wait": 14},
            _say(dmap, "210010"),
            {"wait": 18},
            _say(dmap, "210011"),
            {"wait": 18},
            _say(dmap, "210012"),
            {"wait": 14},
            # d13 (2480.3..2484.0s): Ryunan turns left toward the party
            {"dir": "ryunan", "facing": "left", "sync": True},
            _say(dmap, "210013"),
            {"wait": 18},
            _say(dmap, "210014"),
            {"wait": 18},
            _say(dmap, "210015"),
            {"wait": 18},
            _say(dmap, "210016"),
            {"wait": 18},
            # d17 (2499.0..2502.3s): Ryunan walks left to (491, 548) MID-d17 (~2500.2s) while party turns up sequentially!
            {
                "parallel": [
                    _say(dmap, "210017"),
                    {"wait": 66},
                    {"move": "ryunan", "to_pos": (491, 548), "speed": 20},
                    {"wait": 78},
                    {"dir": "charie", "facing": "up"},
                    {"dir": "mystea", "facing": "up"},
                    {"wait": 30},
                    {"dir": "duke", "facing": "up"},
                    {"dir": "olif", "facing": "up"},
                ]
            },
            # JP 2502..2519: he closes the remaining half tile to speak to Duke.
            {"move": "ryunan", "to_pos": (491, 577), "speed": 16},
            {"dir": "ryunan", "facing": "down", "sync": True},
            {"wait": 12},
            _say(dmap, "210018"),
            {"wait": 18},
            _say(dmap, "210019"),
            {"wait": 14},
            # Gap d19->d20 (2509.7..2511.0s): Olif steps up (780->751)
            {"move": "olif", "to_pos": (436, 751), "speed": 14},
            {"wait": 10},
            _say(dmap, "210020"),
            {"wait": 18},
            _say(dmap, "210021"),
            # Gap d21->d22 (2516.7..2521.7s): pause until 2518.6s, then Ryunan walks right (491->722) -> left; party turns right
            {"wait": 81},
            {"move": "ryunan", "to_pos": (491, 548), "speed": 16},
            {
                "parallel": [
                    {"move": "ryunan", "to_pos": (722, 548), "speed": 20},
                    {"wait": 54},
                    {"dir": "duke", "facing": "right"},
                    {"dir": "olif", "facing": "right"},
                    {"wait": 36},
                    {"dir": "charie", "facing": "right"},
                    {"dir": "mystea", "facing": "right"},
                ]
            },
            {"dir": "ryunan", "facing": "left", "sync": True},
            {"wait": 14},
            _say(dmap, "210022"),
            {"wait": 18},
            _say(dmap, "210023"),
            {"wait": 18},
            _say(dmap, "210024"),
            {"wait": 18},
            # d25 (2534.0..2537.4s): Ryunan turns right mid-d25 (~2535.0s)
            {
                "parallel": [
                    _say(dmap, "210025"),
                    {"wait": 54},
                    {"dir": "ryunan", "facing": "right"},
                ]
            },
            {"wait": 14},
            {"letterbox": False},
            # JP 2539.2: Ryunan rises through the top edge, back turned, without a flash.
            {"wait": 60},
            {"dir": "ryunan", "facing": "up", "sync": True},
            {"wait": 36},
            {"se": 101},
            {"move": "ryunan", "to_pos": (722, 100), "speed": 220, "animate": False, "face_dir": False},
            {"hide": "ryunan", "sync": True},
            {"dir": "charie", "facing": "up", "sync": False},
            {"dir": "mystea", "facing": "up", "sync": True},
            {"wait": 114},
            {"dir": "charie", "facing": "left", "sync": False},
            {"dir": "olif", "facing": "up", "sync": True},
            {"wait": 48},
            {"dir": "duke", "facing": "down", "sync": True},
            {"wait": 114},
            {"dir": "duke", "facing": "right", "sync": True},
            {"wait": 30},
            {"dir": "charie", "facing": "right", "sync": False},
            {"dir": "olif", "facing": "right", "sync": True},
            {"wait": 18},
            {
                "parallel": [
                    {"move": "charie", "to_pos": (818, 662), "speed": 20},
                    {"move": "mystea", "to_pos": (760, 765), "speed": 20},
                    {"move": "duke", "to_pos": (704, 662), "speed": 20},
                    {"move": "olif", "to_pos": (647, 751), "speed": 20},
                ]
            },
            {"bgm_fadeout": 60},
        ],
    }


# ---------------------------------------------------------------------------
# 7. Scene 397500702 — 듀크의 성장 [29750100 sm10, BGM 400305, 12 dialogues]
# ---------------------------------------------------------------------------

def build_scene_397500702_spec(scene_json: dict[str, Any]) -> dict[str, Any]:
    dmap = _dmap(scene_json)
    return {
        "version": ebc.DEFAULT_VERSION,
        "map_id": 10,
        "base_map_cpk": MAP_297501_CPK,
        "start_tile": (10, 14),
        "start_dir": "down",
        "camera": {"pos": (551, 799)},
        "bgm": "la305_dungeon_grass1.acb",  # 400305
        "bgm_fade": 60,
        "fade_in": {"rgb": (0, 0, 0), "speed": 3, "layer": 3, "hold": 18},
        "fade_out": {"rgb": (0, 0, 0), "speed": 3, "layer": 3, "hold": 24},
        "letterbox": False,
        "tellers": {},
        "actors": [
            _npc("olif", 200001, NPC_OLIF, (695, 693), "left"),      # enters east at speed=20
            _npc("charie", 200002, NPC_CHARIE, (880, 634), "left"),  # enters east at speed=20
            _npc("mystea", 200003, NPC_MYSTEA, (820, 751), "left"),  # enters east at speed=20
            _npc("duke", 200004, NPC_DUKE, (910, 739), "left"),      # enters east at speed=20
        ],
        "steps": [
            # Pre-d1 (2652.8..2655.7s): All 4 walk in from east offscreen at exact speed=20 (~2.85s)
            {
                "parallel": [
                    {"move": "olif", "to_pos": (406, 693), "speed": 20},
                    {"wait": 12},
                    {"move": "charie", "to_pos": (573, 634), "speed": 20},
                    {"move": "mystea", "to_pos": (513, 751), "speed": 20},
                    {"wait": 12},
                    {"move": "duke", "to_pos": (639, 739), "speed": 20},
                ]
            },
            {"dir": "olif", "facing": "right", "sync": True},
            {"letterbox": True},
            {"wait": 10},
            _say(dmap, "210001"),
            {"wait": 18},
            # d2 (2659.6..2662.0s): Mystea turns right toward Duke, Charie turns down (~2660.3s)
            {
                "parallel": [
                    _say(dmap, "210002"),
                    {"wait": 36},
                    {"dir": "mystea", "facing": "right"},
                    {"dir": "charie", "facing": "down"},
                ]
            },
            {"wait": 14},
            # Gap d2->d3 (2662.0..2664.1s): note (♫) emote over Mystea (30fps: 2662.48..2663.73s)
            {"emote": "mystea", "kind": "note", "frames": 75, "offset_x": 0, "offset_y": -10},
            {"wait": 12},
            _say(dmap, "210003"),
            {"wait": 14},
            # Gap d3->d4 (2667..2668.3s): Mystea steps closer to Duke (513 -> 540)
            {"move": "mystea", "to_pos": (540, 749), "speed": 14},
            {"wait": 10},
            _say(dmap, "210004"),
            {"wait": 14},
            # JP 2671.8: the same dark spiral as the one in 397500601.
            {"emote": "duke", "kind": "gloom", "frames": 75, "offset_x": 0, "offset_y": -10},
            {"wait": 14},
            _say(dmap, "210005"),
            {"wait": 18},
            # d6 (2676.1..2679.2s): Duke turns up toward Charie (~2677.3s)
            {
                "parallel": [
                    _say(dmap, "210006"),
                    {"wait": 60},
                    {"dir": "duke", "facing": "up"},
                ]
            },
            {"wait": 18},
            _say(dmap, "210007"),
            {"wait": 16},
            # d8 (2682.4..2685.8s): Duke, Mystea, Charie all turn left toward Olif (~2683.0s)
            {
                "parallel": [
                    _say(dmap, "210008"),
                    {"wait": 30},
                    {"dir": "duke", "facing": "left"},
                    {"dir": "mystea", "facing": "left"},
                    {"dir": "charie", "facing": "left"},
                ]
            },
            {"wait": 18},
            _say(dmap, "210009"),
            {"wait": 14},
            # JP 2690..2691: Duke goes north, then left to just below Charie.
            {"move": "duke", "to_pos": (639, 684), "speed": 16},
            {"move": "duke", "to_pos": (590, 684), "speed": 16},
            {"wait": 10},
            _say(dmap, "210010"),
            {"wait": 18},
            # d11 (2695.0..2697.8s): Olif turns left mid-d11 preparing to lead them out (~2695.5s)
            {
                "parallel": [
                    _say(dmap, "210011"),
                    {"wait": 30},
                    {"dir": "olif", "facing": "left"},
                ]
            },
            {"wait": 10},
            # d12 (2698.1..2701.1s): Olif, Mystea, Charie walk west offscreen; Duke follows west mid-d12!
            {
                "parallel": [
                    {"move": "olif", "to_pos": (110, 693), "speed": 20},
                    {"move": "mystea", "to_pos": (110, 751), "speed": 20},
                    {"move": "charie", "to_pos": (110, 634), "speed": 20},
                    {"wait": 12},
                    _say(dmap, "210012"),
                    {"wait": 122},
                    {"move": "duke", "to_pos": (350, 684), "speed": 20},
                ]
            },
            {"letterbox": False},
            {"wait": 30},
            {"bgm_fadeout": 60},
        ],
    }


# ---------------------------------------------------------------------------
# 8. Scene 397500801 — 살기 위한 싸움 [29750100 sm11, BGM 400307, 8 dialogues]
# ---------------------------------------------------------------------------

def build_scene_397500801_spec(
    scene_json: dict[str, Any],
    sprites: dict[str, bytes],
) -> dict[str, Any]:
    dmap = _dmap(scene_json)
    return {
        "version": ebc.DEFAULT_VERSION,
        "map_id": 11,
        "base_map_cpk": MAP_297501_CPK,
        "start_tile": (10, 14),
        "start_dir": "down",
        "camera": {"pos": (551, 799)},
        "bgm": "la307_dungeon_castle1.acb",  # 400307
        "bgm_fade": 60,
        "fade_in": {"rgb": (0, 0, 0), "speed": 3, "layer": 3, "hold": 18},
        "fade_out": {"rgb": (0, 0, 0), "speed": 3, "layer": 3, "hold": 24},
        "letterbox": False,
        "tellers": {},
        "extra_resources": [
            {"id": 30001, "name": DUKE_POSE_PNG},
            {"id": 30002, "name": MYST_POSE_PNG},
            {"id": 30003, "name": OLIF_POSE_PNG},
            {"id": 30004, "name": CHAR_POSE_PNG},
        ],
        "extra_files": {
            DUKE_POSE_PNG: sprites[DUKE_POSE_PNG],
            MYST_POSE_PNG: sprites[MYST_POSE_PNG],
            OLIF_POSE_PNG: sprites[OLIF_POSE_PNG],
            CHAR_POSE_PNG: sprites[CHAR_POSE_PNG],
        },
        "actors": [
            _npc("duke", 200001, NPC_DUKE, (462, 760), "up"),
            _npc("mystea", 200002, NPC_MYSTEA, (551, 792), "up"),
            _npc("olif", 200003, NPC_OLIF, (436, 935), "up"),
            _npc("charie", 200004, NPC_CHARIE, (583, 904), "up"),
            # Genuine 402110301.cpk battle stances assumed progressively d6..post-d8
            _obj("duke_bat", 200005, 30001, (462, 459), size=(58, 116), image_x=58, image_y=0, visible=False),
            _obj("myst_bat", 200006, 30002, (551, 637), size=(58, 58), visible=False),
            _obj("olif_bat", 200007, 30003, (436, 780), size=(58, 58), visible=False),
            _obj("char_bat", 200008, 30004, (583, 749), size=(58, 58), image_x=0, image_y=58, visible=False),
        ],
        "steps": [
            # Pre-d1 (2731.3..2733.1s): All 4 walk north into clearing (~1.3s walk + 0.5s beat)
            {
                "parallel": [
                    {"move": "duke", "to_pos": (462, 605), "speed": 20},
                    {"move": "mystea", "to_pos": (551, 637), "speed": 20},
                    {"move": "olif", "to_pos": (436, 780), "speed": 20},
                    {"move": "charie", "to_pos": (583, 749), "speed": 20},
                ]
            },
            {"wait": 24},
            {"letterbox": True},
            {"wait": 8},
            # d1 (2733.1..2738.3s): Charie looks around anxiously (left -> right -> down)
            {
                "parallel": [
                    _say(dmap, "210001"),
                    {"wait": 12},
                    {"dir": "charie", "facing": "left"},
                    {"wait": 24},
                    {"dir": "charie", "facing": "right"},
                    {"wait": 40},
                    {"dir": "charie", "facing": "down"},
                ]
            },
            {"wait": 12},
            {"dir": "charie", "facing": "up", "sync": True},
            {"wait": 6},
            # d2 (2739.1..2741.8s): Duke & Mystea turn down (~2739.6s)
            {
                "parallel": [
                    _say(dmap, "210002"),
                    {"wait": 24},
                    {"dir": "duke", "facing": "down"},
                    {"dir": "mystea", "facing": "down"},
                ]
            },
            {"wait": 18},
            _say(dmap, "210003"),
            {"wait": 18},
            # d4 (2747.5..2750.5s): Charie turns left mid-d4 (~2748.5s) and stays left through d5!
            {
                "parallel": [
                    _say(dmap, "210004"),
                    {"wait": 42},
                    {"dir": "charie", "facing": "left"},
                ]
            },
            {"wait": 18},
            # Align the feet of the taller spear pose with the end of the step.
            {
                "parallel": [
                    _say(dmap, "210005"),
                    {"wait": 45},
                    {"move": "duke", "to_pos": (462, 547), "speed": 14},
                ]
            },
            {"se": 3},
            {"swap_pose": ("duke", "duke_bat")},
            {"wait": 12},
            # d6 (2756.65..2759.05s): Mystea & Charie turn up toward front
            {
                "parallel": [
                    _say(dmap, "210006"),
                    {"wait": 30},
                    {"dir": "mystea", "facing": "up"},
                    {"dir": "charie", "facing": "up"},
                ]
            },
            {"wait": 14},
            # d7 (2760.25..2762.35s): Charie enters sparkling dance-up pose
            {"swap_pose": ("charie", "char_bat")},
            {"wait": 8},
            _say(dmap, "210007"),
            {"wait": 16},
            # JP 2763.8..2764.5: both join the pose as the last line appears.
            {"parallel": [
                _say(dmap, "210008"),
                {"wait": 30},
                {"se": 3},
                {"swap_pose": ("mystea", "myst_bat")},
                {"swap_pose": ("olif", "olif_bat")},
            ]},
            {"wait": 12},
            {"letterbox": False},
            {"wait": 45},
            {"bgm_fadeout": 60},
        ],
    }


# ---------------------------------------------------------------------------
# 9. Scene 397500802 — 봉룡의 창 [29750100 sm12, BGM 400107->400310, 13 dlgs]
# ---------------------------------------------------------------------------

def build_scene_397500802_spec(
    scene_json: dict[str, Any],
    sprites: dict[str, bytes],
) -> dict[str, Any]:
    dmap = _dmap(scene_json)
    return {
        "version": ebc.DEFAULT_VERSION,
        "map_id": 12,
        "base_map_cpk": MAP_297501_CPK,
        "start_tile": (10, 23),
        "start_dir": "up",
        "camera": {"pos": (551, 1332)},
        "bgm": "la107_event_emergency.acb",  # 400107 -> transitions to 400310 during whiteout!
        "bgm_fade": 60,
        "fade_in": {"rgb": (0, 0, 0), "speed": 3, "layer": 3, "hold": 18},
        "fade_out": False,  # Manual fade covers the end of Ryunan's vision.
        "letterbox": False,
        "tellers": {},
        "extra_resources": [
            {"id": 30001, "name": DUKE_POSE_PNG},
            {"id": 30002, "name": MYST_POSE_PNG},
            {"id": 30003, "name": OLIF_POSE_PNG},
            {"id": 30004, "name": CHAR_POSE_PNG},
            {"id": 30005, "name": DRG_SPRITE_PNG},
        ],
        "extra_files": {
            DUKE_POSE_PNG: sprites[DUKE_POSE_PNG],
            MYST_POSE_PNG: sprites[MYST_POSE_PNG],
            OLIF_POSE_PNG: sprites[OLIF_POSE_PNG],
            CHAR_POSE_PNG: sprites[CHAR_POSE_PNG],
            DRG_SPRITE_PNG: sprites[DRG_SPRITE_PNG],
        },
        "actors": [
            # The dragon stands still with its feet on the ground (row 2) until the whiteout.
            _obj("dragon", 200001, 30005, (436, 905), size=(116, 116), image_y=232),
            # Charie starts a half tile behind the others, then steps in during d2.
            _obj("duke_bat", 200002, 30001, (494, 1086), size=(58, 116), image_x=58, image_y=0, visible=True),
            _obj("myst_bat", 200003, 30002, (348, 1312), size=(58, 58), visible=True),
            _obj("char_bat", 200004, 30004, (465, 1343), size=(58, 58), image_x=0, image_y=58, visible=True),
            _obj("olif_bat", 200005, 30003, (638, 1312), size=(58, 58), visible=True),
            # The party lowers its weapons during d5, after the whiteout.
            _npc("duke", 200006, NPC_DUKE, (494, 1194), "up", visible=False),
            _npc("mystea", 200007, NPC_MYSTEA, (348, 1312), "up", visible=False),
            _npc("charie", 200008, NPC_CHARIE, (465, 1343), "up", visible=False),
            _npc("olif", 200009, NPC_OLIF, (638, 1312), "up", visible=False),
            # Ryunan's Blue Spear planted in cavern north (402110301/npc100008401 cell 116,0,58,116)
            _obj("ryu_spear", 200010, 30001, (480, 622), size=(58, 116), image_x=116, image_y=0, visible=False, layer=1),
            # Same front pose as npc100008800. Direction rows now drive the fade.
            dict(_obj("ryunan", 200011, 30005, (492, 731), image_y=464, visible=False),
                 allow_dir_row=True),
        ],
        "steps": [
            {"wait": 16},
            {"letterbox": True},
            {"wait": 10},
            # d1 (2961.7..2963.8s): Dragon breathes fire onto Duke; Mystea casts Pink Magic Barrier!
            {
                "parallel": [
                    {"se": 3},
                    _bmb("2008", 2008, "bm_2008_fire2_void.bmb", 548, 1210, scale=120),
                    _say(dmap, "210001"),
                    {"wait": 22},
                    _bmb("2239", 2239, "map_storyevent05_magicbarrier.bmb", 548, 1210, scale=100),
                ]
            },
            {"wait": 54},
            # JP 2965.4..2968.1: step, two turns in place, then hold the raised arm.
            {"parallel": [
                _say(dmap, "210002"), {"wait": 24},
                {"swap_pose": ("char_bat", "charie")},
                {"move": "charie", "to_pos": (465, 1314), "speed": 16},
                {"teleport": "char_bat", "to_pos": (465, 1314)},
            ]},
            {"wait": 33},
            *[step for facing in ("left", "down", "right", "up") * 2
              for step in ({"dir": "charie", "facing": facing}, {"wait": 3})],
            {"swap_pose": ("charie", "char_bat")},
            {"wait": 106},
            {"se": 101},
            _bmb("1069", 1069, "wm_1007_cure2_front.bmb", 548, 1248, scale=110),
            {"wait": 45},
            # JP 2973.5..2975.3: light at Olif's staff tip, then at Duke's spear.
            _say(dmap, "210003"),
            {"wait": 36},
            {"se": 101},
            _bmb("2800", 2800, "eff_lighteff01_yellow.bmb", 732, 1332, scale=42),
            {"wait": 56},
            _bmb("2800", 2800, "eff_lighteff01_yellow.bmb", 548, 1210, scale=110),
            {"wait": 36},
            # d4 (2975.35..2979.10s): Duke declares sealing blow!
            _say(dmap, "210004"),
            {"wait": 70},
            # JP 2980.4..2986.9: a second spear glint coincides with the slash.
            {"se": 3},
            _bmb("2800", 2800, "eff_lighteff01_yellow.bmb", 548, 1210, scale=110),
            _bmb("2125", 2125, "atk_slash2_purple.bmb", 551, 1003, scale=160),
            {"wait": 65},
            {"bgm_fadeout": 60},
            {"fade": "out", "rgb": (255, 255, 255), "speed": 10, "layer": 3, "hold": 188},
            {"hide": "dragon", "sync": False},
            {"show": "ryu_spear", "sync": True},
            {"bgm": "la310_dungeon_bog1.acb", "fade": 60},
            {"fade": "in", "rgb": (255, 255, 255), "speed": 2, "layer": 3, "hold": 10},
            {"wait": 130},
            {"parallel": [
                _say(dmap, "210005"), {"wait": 6},
                {"swap_pose": ("duke_bat", "duke")}, {"swap_pose": ("olif_bat", "olif")},
                {"wait": 11}, {"swap_pose": ("myst_bat", "mystea")},
                {"wait": 3}, {"swap_pose": ("char_bat", "charie")},
            ]},
            # JP 2992s: Charie closes the gap before reporting the seal.
            {"move": "charie", "to_pos": (465, 1285), "speed": 12},
            _say(dmap, "210006"),
            {"wait": 18},
            # d7 (2997.1..2999.35s): Olif steps slightly up (1312->1283); Duke turns down mid-d7 (~2997.9s)
            {
                "parallel": [
                    {"move": "olif", "to_pos": (638, 1283), "speed": 12},
                    _say(dmap, "210007"),
                    {"wait": 48},
                    {"dir": "duke", "facing": "down"},
                ]
            },
            {"wait": 16},
            _say(dmap, "210008"),
            {"wait": 18},
            _say(dmap, "210009"),
            {"wait": 18},
            # d10 (3009.4..3011.6s): Duke turns up mid-d10 (~3010.1s) looking toward Ryunan's spear
            {
                "parallel": [
                    _say(dmap, "210010"),
                    {"wait": 45},
                    {"dir": "duke", "facing": "up"},
                ]
            },
            # Gap d10->d11 (3011.6..3017.0s): Pause 1s, then camera pans UP (1332->1097) revealing Ryunan's Blue Spear as party walks up!
            {"wait": 60},
            {
                "parallel": [
                    {"camera": {"to_pos": (551, 1097), "speed": 20}},
                    {"move": "duke", "to_pos": (494, 786), "speed": 20},
                    {"move": "charie", "to_pos": (421, 878), "speed": 20},
                    {"move": "mystea", "to_pos": (348, 930), "speed": 20},
                    {"move": "olif", "to_pos": (635, 874), "speed": 20},
                ]
            },
            {"parallel": [
                {"dir": "charie", "facing": "up"},
                {"dir": "olif", "facing": "up"},
                {"dir": "mystea", "facing": "up"},
            ]},
            {"wait": 14},
            _say(dmap, "210011"),
            {"wait": 16},
            # d12 (3021.55..3025.45s): Duke stands before spear while speaking
            _say(dmap, "210012"),
            {"wait": 12},
            {"letterbox": False},
            # JP 3025..3047s: collect the spear, follow the single file, then return to Ryunan.
            {"wait": 114},
            {"move": "duke", "to_pos": (494, 754), "speed": 10},
            {"wait": 24},
            {"se": 101},
            # JP 3027.93..3027.98: the spear is collected in one cut without
            # a flash. Its second 58x116 cell is the empty state of the prop.
            {"dir": "ryu_spear", "facing": "up", "sync": True},
            {"wait": 48},
            {"move": "duke", "to_pos": (494, 830), "speed": 19},
            # JP 3030..3038s. Let the front actor clear each crossing before the next
            # one steps in. The march keeps Duke, Charie, Olif and Mystea ~100 px apart.
            # The complete south view reaches y=2022. The camera follows at
            # walking speed, then returns north twice as fast (JP 3038..3043).
            {"camera": {"to_pos": (551, 2022), "speed": 20}, "sync": False},
            {"move": "duke", "to_pos": (494, 1814), "speed": 20, "sync": False},
            {"wait": 22},
            {"move": "charie", "to_pos": (523, 878), "speed": 20, "sync": False},
            {"wait": 34},
            {"move": "olif", "to_pos": (508, 874), "speed": 20, "sync": False},
            {"wait": 18},
            {"move": "charie", "to_pos": (523, 1714), "speed": 20, "sync": False},
            {"wait": 34},
            {"move": "mystea", "to_pos": (538, 930), "speed": 20, "sync": False},
            {"wait": 14},
            {"move": "olif", "to_pos": (508, 1614), "speed": 20, "sync": False},
            {"wait": 83},
            {"move": "mystea", "to_pos": (538, 1514), "speed": 20},
            # The north end is now off screen. Retire the collected prop and
            # set up the vision before the camera starts its return.
            {"hide": "ryu_spear", "sync": False},
            {"show": "ryunan", "sync": False},
            {"parallel": [
                {"camera": {"to_pos": (551, 864), "speed": 40}},
                {"move": "duke", "to_pos": (494, 2200), "speed": 20},
                {"move": "charie", "to_pos": (523, 2100), "speed": 20},
                {"move": "olif", "to_pos": (508, 2000), "speed": 20},
                {"move": "mystea", "to_pos": (538, 1900), "speed": 20},
            ]},
            # Everyone has walked below the returning camera.
            {"hide": "duke", "sync": False},
            {"hide": "charie", "sync": False},
            {"hide": "olif", "sync": False},
            {"hide": "mystea", "sync": True},
            {"wait": 206},
            {"letterbox": True},
            {"wait": 10},
            _say(dmap, "210013"),
            # JP 3053..3058s: the last sparkles linger after Ryunan is gone.
            {"wait": 94},
            {"se": 101},
            _bmb("2800", 2800, "eff_lighteff01_yellow.bmb", 546, 829, scale=86),
            # JP 3055.8..3056.5: only Ryunan fades. The light outlives him.
            {"wait": 133},
            {"dir": "ryunan", "facing": "up"},
            {"wait": 12},
            _bmb("2800", 2800, "eff_lighteff01_yellow.bmb", 546, 829, scale=65),
            {"wait": 8},
            {"dir": "ryunan", "facing": "left"},
            {"wait": 22},
            {"dir": "ryunan", "facing": "right", "sync": True},
            {"wait": 90},
            {"letterbox": False},
            {"bgm_fadeout": 60},
            {"fade": "out", "rgb": (0, 0, 0), "speed": 3, "layer": 3, "hold": 30},
            {"hide": "ryunan", "sync": True},
        ],
    }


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
    if JP_CHAR_RE.search(raw_text):
        raise RuntimeError(f"{cpk_path.name}: Japanese character found in event_text!")
    text_lines = [ln for ln in raw_text.split("\r\n") if ln]
    for line in text_lines:
        if line.count(",") != 1:
            raise RuntimeError(f"{cpk_path.name}: unsafe ASCII comma in text line: {line!r}")

    try:
        import qa_story_gate1 as gate1
    except ImportError as exc:
        raise ImportError("(C-2) tools/qa_story_gate1.py required") from exc
    trans_flags, trans_checked = gate1._check_scene_transitions(doc)
    if trans_flags:
        raise RuntimeError(f"{cpk_path.name}: {len(trans_flags)} transition flag(s): {trans_flags}")

    return {
        "cpk": cpk_path.name,
        "size": cpk_path.stat().st_size,
        "sorted": True,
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

    scenes_by_id = load_part2_dialogues()
    sprites = load_part2_sprites()
    sub_297501 = ebc.load_submaps_from_map_cpk(MAP_297501_CPK)

    out_dir: Path = args.out_dir
    out_dir.mkdir(parents=True, exist_ok=True)

    pose_4 = [DUKE_POSE_PNG, MYST_POSE_PNG, OLIF_POSE_PNG, CHAR_POSE_PNG]
    jobs: list[tuple[str, dict[str, Any], Path, list[str], list[int]]] = [
        ("397500501", build_scene_397500501_spec(scenes_by_id["397500501"]), TEMPLATE_3FILE, [], [6]),
        ("397500502", build_scene_397500502_spec(scenes_by_id["397500502"]), TEMPLATE_3FILE, [], [7]),
        ("397500601", build_scene_397500601_spec(scenes_by_id["397500601"]), TEMPLATE_3FILE, [], [8]),
        ("397500602", build_scene_397500602_spec(scenes_by_id["397500602"], sprites), TEMPLATE_8FILE, pose_4 + [WYV_SPRITE_PNG], [9]),
        ("397500603", build_scene_397500603_spec(scenes_by_id["397500603"]), TEMPLATE_3FILE, [], [9]),
        ("397500701", build_scene_397500701_spec(scenes_by_id["397500701"]), TEMPLATE_3FILE, [], [9]),
        ("397500702", build_scene_397500702_spec(scenes_by_id["397500702"]), TEMPLATE_3FILE, [], [10]),
        ("397500801", build_scene_397500801_spec(scenes_by_id["397500801"], sprites), TEMPLATE_7FILE, pose_4, [11]),
        ("397500802", build_scene_397500802_spec(scenes_by_id["397500802"], sprites), TEMPLATE_8FILE, pose_4 + [DRG_SPRITE_PNG], [12]),
    ]

    total_rows = 0
    expected_total = 0
    for stem, spec, tpl, pngs, active_mids in jobs:
        cpk_out = ebc.build_scene_cpk(stem, spec, out_dir / f"{stem}.cpk", template_cpk=tpl)
        rep = verify_cpk_roundtrip(cpk_out, stem, pngs, sub_297501, active_mids)
        total_rows += rep["text_rows"]
        expected_total += len(scenes_by_id[stem]["dialogue"])
        print(f"PASS {stem}.cpk:", json.dumps(rep, ensure_ascii=False))

    if total_rows != expected_total:
        raise RuntimeError(f"Dialogue count mismatch: compiled {total_rows} != JSON {expected_total}")
    print(f"ALL 9 AREA-750 PART 2 CPKs VERIFIED ({total_rows}/{expected_total} dialogues, 0 transition flags).")


if __name__ == "__main__":
    main()
