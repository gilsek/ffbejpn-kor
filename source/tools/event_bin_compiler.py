"""FFBE *_event.bin decompiler, lossless roundtrip compiler, high-level scene author, and CPK builder.

Binary specification verified directly against JP 11.0.0 libgame.so (AArch64):
  - MapDrawManager::initAppendData    (0x157ddc0)
  - MapDrawManager::loadAppendData    (0x157f9bc)
  - MapDrawManager::loadMapData       (0x157eb34)
  - MapEventData::read                (0x1576b30 / 0x1576bd0)
  - MapEventData::doScript            (0x15775e4)
  - MapEventPage::MapEventPage        (0x157a510)
  - MapScriptData::doScript           (0x156bb5c)
  - MapScriptData::getActor           (0x15728ec)
  - MapScriptData::procIfCmd          (0x1573074)
  - MapManager::convDir               (0x1567c0c)

All integer fields in ByteArray are big-endian signed unless noted otherwise.
Script streams are self-framed: [op: i8][payload_len: i16][payload: payload_len],
with op=0x01 (sync barrier) always carrying payload_len=0.
"""

from __future__ import annotations

import struct
import sys
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
MAIN_ROOT = Path(r"C:\Users\USER\Documents\Projects\exvius-offline-ko")
DEFAULT_JP_PACK = Path(r"D:\Downloads\ffbejpdata\ffbejpdata")
DEFAULT_TEMPLATE_CPK = DEFAULT_JP_PACK / "737060701.cpk"

for _p in (
    ROOT / "tools" / "vendor",
    MAIN_ROOT / "tools" / "vendor",
    ROOT / "tools",
    ROOT / "build" / "engine_overlay",
):
    if _p.is_dir() and str(_p) not in sys.path:
        sys.path.insert(0, str(_p))

from cricodecs import cpk as _cpk  # noqa: E402
import cpk_inplace as _cpk_inplace  # noqa: E402
import jp_story_patch as _jp_story_patch  # noqa: E402
from story_backgrounds import scene_links, scene_staging  # noqa: E402

# ---------------------------------------------------------------------------
# Engine constants (verified from libgame.so)
# ---------------------------------------------------------------------------

TILE_PX = 58
DEFAULT_VERSION = 1046  # 0x416 (used by 550510600..3)
COMMA_SAFE = "\u201a"  # U+201A: FFBE splits CSV rows on every ASCII comma

# Event types (MapEventData::m_eventType)
EVENT_TYPE_OBJECT = 0
EVENT_TYPE_NPC = 1
EVENT_TYPE_BISHAMON = 31  # 0x1f

# Start trigger terms (MapEventPage::m_startTerm)
START_TERM_TOUCH = 0
START_TERM_AUTO = 4  # 0x04: auto-run on map entry

# Actor reference types (MapScriptData::getActor)
ACTOR_PARTY = 0   # MapParty::getCharacter / addCharacter(IntToString(id))
ACTOR_EVENT = 1   # MapDrawManager::getEvent(append_id + IntToString(id))
ACTOR_PLAYER = 2  # MapParty::shared()->leader (no id bytes!)

# Direction codes (MapManager::convDir -> bitmask 1=up, 2=right, 4=down, 8=left)
DIR_DOWN = 0
DIR_UP = 1
DIR_LEFT = 2
DIR_RIGHT = 3
DIR_DOWN_LEFT = 4
DIR_DOWN_RIGHT = 5
DIR_UP_LEFT = 6
DIR_UP_RIGHT = 7
DIR_FACE_PLAYER = 8

DIR_NAME_TO_ID: dict[str, int] = {
    "down": DIR_DOWN,
    "up": DIR_UP,
    "left": DIR_LEFT,
    "right": DIR_RIGHT,
    "down_left": DIR_DOWN_LEFT,
    "down_right": DIR_DOWN_RIGHT,
    "up_left": DIR_UP_LEFT,
    "up_right": DIR_UP_RIGHT,
    "face_player": DIR_FACE_PLAYER,
}
DIR_ID_TO_NAME: dict[int, str] = {v: k for k, v in DIR_NAME_TO_ID.items()}

# Emote IDs 1..13 (MapScriptData::doScript op 0x46 jump table @ 0x2580cec)
EMOTE_ID_TO_NAME: dict[int, str] = {
    1: "exclamation",   # emo_bikkuri/anime
    2: "note",          # emo_onpu/anime
    3: "gloom",         # emo_moya1/anime
    4: "anger",         # emo_ikari/anime
    5: "silence",       # emo_tinmoku/anime
    6: "question",      # emo_hatena/anime
    7: "heart",         # emo_heart/anime
    8: "sweat",         # emo_ase/anime
    9: "idea",          # emo_hirameki/anime
    10: "money",        # emo_okane/anime
    11: "thumbs",       # emo_thumbs/anime
    12: "panic_sweat",  # emo_asease/anime
    13: "smile",        # emo_smile/anime
}
EMOTE_NAME_TO_ID: dict[str, int] = {v: k for k, v in EMOTE_ID_TO_NAME.items()}

# Verified submap dimensions for 550510600.cpk (Aldore / Emperor's Throne Room map)
ALDORE_THRONE_MAP_ID = 2
ALDORE_THRONE_SUBMAPS: tuple[tuple[int, int, int], ...] = (
    (0, 44, 27),  # 120002: マデーレ大鉄橋OP
    (1, 31, 27),  # 120004: マデーレ大鉄橋ED
    (2, 13, 34),  # 120006: 皇帝の間 (Aldore Throne Room)
    (3, 32, 32),  # 120008: カーヴェル宿場町への道中
)


# ---------------------------------------------------------------------------
# Big-endian ByteArray reader / writer
# ---------------------------------------------------------------------------

class _ByteReader:
    __slots__ = ("buf", "pos")

    def __init__(self, data: bytes) -> None:
        self.buf = data
        self.pos = 0

    @property
    def remaining(self) -> int:
        return len(self.buf) - self.pos

    def i8(self) -> int:
        v = struct.unpack_from(">b", self.buf, self.pos)[0]
        self.pos += 1
        return v

    def u8(self) -> int:
        v = self.buf[self.pos]
        self.pos += 1
        return v

    def bool8(self) -> bool:
        return self.u8() != 0

    def i16(self) -> int:
        v = struct.unpack_from(">h", self.buf, self.pos)[0]
        self.pos += 2
        return v

    def u16(self) -> int:
        v = struct.unpack_from(">H", self.buf, self.pos)[0]
        self.pos += 2
        return v

    def i32(self) -> int:
        v = struct.unpack_from(">i", self.buf, self.pos)[0]
        self.pos += 4
        return v

    def string(self) -> str:
        n = self.u16()
        if n > self.remaining:
            raise ValueError(f"Truncated string: len={n}, remaining={self.remaining}")
        raw = self.buf[self.pos : self.pos + n]
        self.pos += n
        return raw.decode("utf-8")

    def raw_bytes(self, n: int) -> bytes:
        if n < 0 or n > self.remaining:
            raise ValueError(f"Invalid byte slice len={n}, remaining={self.remaining}")
        out = self.buf[self.pos : self.pos + n]
        self.pos += n
        return out

    def byte_array(self) -> bytes:
        n = self.i32()
        return self.raw_bytes(n)


class _ByteWriter:
    __slots__ = ("buf",)

    def __init__(self) -> None:
        self.buf = bytearray()

    def i8(self, v: int) -> None:
        self.buf += struct.pack(">b", int(v))

    def u8(self, v: int) -> None:
        self.buf += struct.pack(">B", int(v))

    def bool8(self, v: bool) -> None:
        self.buf.append(1 if v else 0)

    def i16(self, v: int) -> None:
        self.buf += struct.pack(">h", int(v))

    def u16(self, v: int) -> None:
        self.buf += struct.pack(">H", int(v))

    def i32(self, v: int) -> None:
        self.buf += struct.pack(">i", int(v))

    def string(self, s: str) -> None:
        raw = s.encode("utf-8")
        if len(raw) > 0x7FFF:
            raise ValueError(f"String too long for FFBE ByteArray: {len(raw)}")
        self.u16(len(raw))
        self.buf += raw

    def raw_bytes(self, data: bytes) -> None:
        self.buf += data

    def byte_array(self, data: bytes) -> None:
        self.i32(len(data))
        self.buf += data

    def to_bytes(self) -> bytes:
        return bytes(self.buf)


# ---------------------------------------------------------------------------
# Actor specifier helpers (MapScriptData::getActor @ 0x15728ec)
# ---------------------------------------------------------------------------

def _read_actor(r: _ByteReader, version: int) -> dict[str, Any]:
    atype = r.i8()
    if atype == ACTOR_PLAYER:
        return {"type": ACTOR_PLAYER}
    aid = r.i32() if version >= 0x401 else r.i16()
    return {"type": atype, "id": aid}


def _write_actor(w: _ByteWriter, actor: dict[str, Any], version: int) -> None:
    atype = int(actor["type"])
    w.i8(atype)
    if atype != ACTOR_PLAYER:
        aid = int(actor["id"])
        if version >= 0x401:
            w.i32(aid)
        else:
            w.i16(aid)


# ---------------------------------------------------------------------------
# Script opcode decompiler / compiler (MapScriptData::doScript @ 0x156bb5c)
# ---------------------------------------------------------------------------

def _decode_payload(op: int, payload: bytes, version: int) -> dict[str, Any] | None:
    """Decode one command payload into a structured dict, or None to fall back to raw_hex."""
    r = _ByteReader(payload)
    try:
        if op == 0x01:
            if payload:
                return None
            return {"op": "sync"}

        if op == 0x02:
            cmd = {"op": "wait", "frames": r.i16()}
        elif op == 0x04:
            cmd = {"op": "jump_label", "label_index": r.i16()}
        elif op == 0x05:
            cmd = {
                "op": "move_map",
                "map_id": r.i32(),
                "x": r.i32(),
                "y": r.i32(),
                "dir": r.i8(),
                "fade": r.i8(),
                "unk": r.i8(),
            }
        elif op == 0x06:
            cmd = {
                "op": "camera",
                "mode": r.i8(),
                "x": r.i16(),
                "y": r.i16(),
                "param": r.i8(),
                "speed": r.u8(),
            }
        elif op == 0x07:
            actor = _read_actor(r, version)
            cmd = {
                "op": "actor_move",
                "actor": actor,
                "axis_order": r.i8(),
                "relative": r.i8(),
                "x": r.i16(),
                "y": r.i16(),
                "speed": r.u8(),
                "animate": r.i8(),
                "face_dir": r.i8(),
            }
            if version >= 0x3FC:
                cmd["reverse_anim"] = r.i8()
        elif op == 0x08:
            cmd = {"op": "dialogue", "text_id": r.i32()}
        elif op == 0x09:
            release = r.i8()
            if release != 0:
                cmd = {"op": "camera_follow", "release": release}
            else:
                cmd = {
                    "op": "camera_follow",
                    "release": 0,
                    "actor": _read_actor(r, version),
                    "speed": r.u8(),
                    "unk": r.i8(),
                }
        elif op == 0x0A:
            cmd = {"op": "set_switch", "switch_id": r.i32(), "enable": r.i8()}
        elif op == 0x0B:
            cmd = {"op": "actor_dir", "actor": _read_actor(r, version), "dir": r.i8()}
        elif op == 0x0C:
            cmd = {"op": "actor_visible", "actor": _read_actor(r, version), "visible": r.u8()}
        elif op == 0x0E:
            cmd = {
                "op": "fade",
                "mode": r.u8(),
                "r": r.u8(),
                "g": r.u8(),
                "b": r.u8(),
                "speed": r.u8(),
                "layer": r.u8(),
            }
            if version >= 0x40F:
                cmd["hold"] = r.i32()
        elif op == 0x0F:
            cmd = {"op": "bgm", "name": r.string()}
            if version >= 0x40C:
                cmd["fade_frames"] = r.i32()
        elif op == 0x10:
            cmd = {"op": "se", "se_id": r.i32()}
        elif op == 0x11:
            stop = r.i8()
            if stop != 0:
                cmd = {"op": "shake", "stop": stop}
            else:
                cmd = {"op": "shake", "stop": 0, "power": r.i8(), "speed": r.i8()}
                if version >= 0x3FF:
                    cmd["duration"] = r.i32()
        elif op == 0x12:
            cmd = {
                "op": "flash",
                "r": r.u8(),
                "g": r.u8(),
                "b": r.u8(),
                "speed": r.u8(),
                "count": r.u8(),
            }
        elif op == 0x16:
            cmd = {"op": "set_var", "var_id": r.i16(), "mode": r.i8(), "value": r.i32()}
        elif op == 0x18:
            logic = r.i8()
            cnt = r.i8()
            conds = [{"switch_id": r.i32(), "enable": r.i8()} for _ in range(cnt)]
            cmd = {
                "op": "if_switch",
                "logic": logic,
                "conditions": conds,
                "label_index": r.i8(),
            }
        elif op == 0x2E:
            cmd = {"op": "clear_cinema"}
        elif op == 0x43:
            cmd = {"op": "set_scene_result", "value": r.i8()}
        elif op == 0x46:
            cmd = {
                "op": "emote",
                "actor": _read_actor(r, version),
                "emote_id": r.i32(),
                "frames": r.i32(),
                "offset_x": r.i32(),
                "offset_y": r.i32(),
            }
        elif op == 0x52:
            cmd = {
                "op": "fill_rect",
                "remove": r.i8(),
                "r": r.u8(),
                "g": r.u8(),
                "b": r.u8(),
            }
        elif op == 0x55:
            cmd = {
                "op": "play_ssbp",
                "effect_id": r.i32(),
                "ssbp_file": r.string(),
                "project": r.string(),
                "anim": r.string(),
                "x": r.i32(),
                "y": r.i32(),
                "layer": r.i32(),
                "loop": r.u8(),
            }
            if version >= 0x411:
                cmd["flag"] = r.i8()
        elif op == 0x56:
            cmd = {"op": "reset_bgm"}
            if version >= 0x40C:
                cmd["fade_frames"] = r.i32()
        elif op == 0x57:
            cmd = {"op": "bgm_fadeout"}
            if version >= 0x40D:
                cmd["fade_frames"] = r.i32()
        elif op == 0x5A:
            cmd = {"op": "menu_btn_visible", "visible": r.u8()}
        elif op == 0x5B:
            cmd = {"op": "map_btn_visible", "visible": r.u8()}
        elif op == 0x5C:
            cmd = {"op": "end_scene"}
        elif op == 0x5F:
            cmd = {"op": "play_bishamon"}
            if version >= 0x40E:
                cmd["group"] = r.string()
            cmd["effect_id"] = r.i32()
            cmd["name"] = r.string()
            cmd["x"] = r.i32()
            cmd["y"] = r.i32()
            cmd["layer"] = r.i32()
            cmd["loop"] = r.u8()
            if version >= 0x3FD:
                cmd["scale"] = r.i32()
                cmd["flag"] = r.i8()
        elif op == 0x66:
            cmd = {"op": "stop_bishamon", "effect_id": r.i32()}
        elif op == 0x67:
            cmd = {"op": "letterbox", "visible": r.i8()}
        elif op == 0x69:
            cmd = {"op": "system_se", "se_id": r.i32()}
        elif op == 0x6A:
            cmd = {"op": "se_fadeout", "frames": r.i32()}
        elif op == 0x6F:
            cmd = {"op": "stop_ssbp", "effect_id": r.i32()}
        elif op == 0x77:
            # Progress group in the mission resource list, then the new map's start tile.
            cmd = {"op": "change_scene", "progress": r.i32(), "map_id": r.i32(),
                   "x": r.i32(), "y": r.i32()}
        elif op == 0x79:
            cmd = {"op": "event_title", "filename": r.string(), "frames": r.i32()}
        else:
            return None
    except (struct.error, ValueError, UnicodeDecodeError):
        return None

    if r.remaining != 0:
        return None
    cmd["code"] = op
    return cmd


OP_NAME_TO_CODE: dict[str, int] = {
    "sync": 0x01,
    "wait": 0x02,
    "jump_label": 0x04,
    "move_map": 0x05,
    "camera": 0x06,
    "actor_move": 0x07,
    "dialogue": 0x08,
    "camera_follow": 0x09,
    "set_switch": 0x0A,
    "actor_dir": 0x0B,
    "actor_visible": 0x0C,
    "fade": 0x0E,
    "bgm": 0x0F,
    "se": 0x10,
    "shake": 0x11,
    "flash": 0x12,
    "set_var": 0x16,
    "if_switch": 0x18,
    "clear_cinema": 0x2E,
    "set_scene_result": 0x43,
    "emote": 0x46,
    "fill_rect": 0x52,
    "play_ssbp": 0x55,
    "reset_bgm": 0x56,
    "bgm_fadeout": 0x57,
    "menu_btn_visible": 0x5A,
    "map_btn_visible": 0x5B,
    "end_scene": 0x5C,
    "play_bishamon": 0x5F,
    "stop_bishamon": 0x66,
    "letterbox": 0x67,
    "system_se": 0x69,
    "se_fadeout": 0x6A,
    "stop_ssbp": 0x6F,
    "change_scene": 0x77,
    "event_title": 0x79,
}


def _encode_cmd(cmd: dict[str, Any], version: int) -> tuple[int, bytes]:
    op_name = cmd.get("op")
    if "raw_hex" in cmd:
        code = int(cmd["code"])
        return code, bytes.fromhex(cmd["raw_hex"])

    code = int(cmd["code"]) if "code" in cmd else OP_NAME_TO_CODE[str(op_name)]
    w = _ByteWriter()

    if code == 0x01:
        return 0x01, b""
    elif code == 0x02:
        w.i16(cmd["frames"])
    elif code == 0x04:
        w.i16(cmd["label_index"])
    elif code == 0x05:
        w.i32(cmd["map_id"])
        w.i32(cmd["x"])
        w.i32(cmd["y"])
        w.i8(cmd.get("dir", 0))
        w.i8(cmd.get("fade", 0))
        w.i8(cmd.get("unk", 0))
    elif code == 0x06:
        w.i8(cmd.get("mode", 0))
        w.i16(cmd["x"])
        w.i16(cmd["y"])
        w.i8(cmd.get("param", 0))
        w.u8(cmd.get("speed", 0))
    elif code == 0x07:
        _write_actor(w, cmd["actor"], version)
        w.i8(cmd.get("axis_order", 0))
        w.i8(int(bool(cmd.get("relative", 0))) if isinstance(cmd.get("relative"), bool) else cmd.get("relative", 0))
        w.i16(cmd["x"])
        w.i16(cmd["y"])
        w.u8(cmd.get("speed", 0))
        w.i8(int(bool(cmd.get("animate", 0))) if isinstance(cmd.get("animate"), bool) else cmd.get("animate", 0))
        w.i8(int(bool(cmd.get("face_dir", 0))) if isinstance(cmd.get("face_dir"), bool) else cmd.get("face_dir", 0))
        if version >= 0x3FC:
            rev = cmd.get("reverse_anim", 0)
            w.i8(int(bool(rev)) if isinstance(rev, bool) else rev)
    elif code == 0x08:
        w.i32(cmd["text_id"])
    elif code == 0x09:
        rel = cmd.get("release", 0)
        rel_i = int(bool(rel)) if isinstance(rel, bool) else int(rel)
        w.i8(rel_i)
        if rel_i == 0:
            _write_actor(w, cmd["actor"], version)
            w.u8(cmd.get("speed", 0))
            w.i8(cmd.get("unk", 0))
    elif code == 0x0A:
        w.i32(cmd["switch_id"])
        en = cmd["enable"]
        w.i8(int(bool(en)) if isinstance(en, bool) else int(en))
    elif code == 0x0B:
        _write_actor(w, cmd["actor"], version)
        d = cmd["dir"]
        w.i8(DIR_NAME_TO_ID[d] if isinstance(d, str) else int(d))
    elif code == 0x0C:
        _write_actor(w, cmd["actor"], version)
        vis = cmd["visible"]
        w.u8(int(bool(vis)) if isinstance(vis, bool) else int(vis))
    elif code == 0x0E:
        w.u8(cmd["mode"])
        w.u8(cmd.get("r", 0))
        w.u8(cmd.get("g", 0))
        w.u8(cmd.get("b", 0))
        w.u8(cmd.get("speed", 2))
        w.u8(cmd.get("layer", 3))
        if version >= 0x40F:
            w.i32(cmd.get("hold", 40))
    elif code == 0x0F:
        w.string(cmd["name"])
        if version >= 0x40C:
            w.i32(cmd.get("fade_frames", 0))
    elif code == 0x10:
        w.i32(cmd["se_id"])
    elif code == 0x11:
        st = cmd.get("stop", 0)
        st_i = int(bool(st)) if isinstance(st, bool) else int(st)
        w.i8(st_i)
        if st_i == 0:
            w.i8(cmd.get("power", 3))
            w.i8(cmd.get("speed", 3))
            if version >= 0x3FF:
                w.i32(cmd.get("duration", 1))
    elif code == 0x12:
        w.u8(cmd.get("r", 255))
        w.u8(cmd.get("g", 255))
        w.u8(cmd.get("b", 255))
        w.u8(cmd.get("speed", 10))
        w.u8(cmd.get("count", 1))
    elif code == 0x16:
        w.i16(cmd["var_id"])
        w.i8(cmd["mode"])
        w.i32(cmd["value"])
    elif code == 0x18:
        conds = cmd["conditions"]
        w.i8(cmd.get("logic", 0))
        w.i8(len(conds))
        for c in conds:
            w.i32(c["switch_id"])
            en = c["enable"]
            w.i8(int(bool(en)) if isinstance(en, bool) else int(en))
        w.i8(cmd["label_index"])
    elif code == 0x2E:
        pass
    elif code == 0x43:
        w.i8(cmd["value"])
    elif code == 0x46:
        _write_actor(w, cmd["actor"], version)
        eid = cmd["emote_id"]
        w.i32(EMOTE_NAME_TO_ID[eid] if isinstance(eid, str) else int(eid))
        w.i32(cmd.get("frames", 80))
        w.i32(cmd.get("offset_x", 0))
        w.i32(cmd.get("offset_y", 0))
    elif code == 0x52:
        rem = cmd.get("remove", 0)
        w.i8(int(bool(rem)) if isinstance(rem, bool) else int(rem))
        w.u8(cmd.get("r", 0))
        w.u8(cmd.get("g", 0))
        w.u8(cmd.get("b", 0))
    elif code == 0x55:
        w.i32(cmd["effect_id"])
        w.string(cmd["ssbp_file"])
        w.string(cmd["project"])
        w.string(cmd["anim"])
        w.i32(cmd.get("x", 0))
        w.i32(cmd.get("y", 0))
        w.i32(cmd.get("layer", 7))
        lp = cmd.get("loop", 0)
        w.u8(int(bool(lp)) if isinstance(lp, bool) else int(lp))
        if version >= 0x411:
            w.i8(cmd.get("flag", 0))
    elif code == 0x56:
        if version >= 0x40C:
            w.i32(cmd.get("fade_frames", 0))
    elif code == 0x57:
        if version >= 0x40D:
            w.i32(cmd.get("fade_frames", 0))
    elif code == 0x5A:
        vis = cmd["visible"]
        w.u8(int(bool(vis)) if isinstance(vis, bool) else int(vis))
    elif code == 0x5B:
        vis = cmd["visible"]
        w.u8(int(bool(vis)) if isinstance(vis, bool) else int(vis))
    elif code == 0x5C:
        pass
    elif code == 0x5F:
        if version >= 0x40E:
            w.string(cmd.get("group", ""))
        w.i32(cmd["effect_id"])
        w.string(cmd["name"])
        w.i32(cmd.get("x", 0))
        w.i32(cmd.get("y", 0))
        w.i32(cmd.get("layer", 7))
        lp = cmd.get("loop", 0)
        w.u8(int(bool(lp)) if isinstance(lp, bool) else int(lp))
        if version >= 0x3FD:
            w.i32(cmd.get("scale", 100))
            w.i8(cmd.get("flag", 0))
    elif code == 0x66:
        w.i32(cmd["effect_id"])
    elif code == 0x67:
        vis = cmd["visible"]
        w.i8(int(bool(vis)) if isinstance(vis, bool) else int(vis))
    elif code == 0x69:
        w.i32(cmd["se_id"])
    elif code == 0x6A:
        w.i32(cmd["frames"])
    elif code == 0x6F:
        w.i32(cmd["effect_id"])
    elif code == 0x77:
        w.i32(cmd["progress"])
        w.i32(cmd["map_id"])
        w.i32(cmd["x"])
        w.i32(cmd["y"])
    elif code == 0x79:
        w.string(cmd["filename"])
        w.i32(int(cmd.get("frames", 60)))
    else:
        raise ValueError(f"Unsupported opcode without raw_hex: op={op_name!r}, code={code:#x}")

    return code, w.to_bytes()


def decompile_script(raw: bytes, version: int = DEFAULT_VERSION) -> list[dict[str, Any]]:
    """Decode a MapEventPage script ByteArray into a lossless list of command dicts."""
    r = _ByteReader(raw)
    cmds: list[dict[str, Any]] = []
    while r.remaining > 0:
        op = r.i8()
        ln = r.i16()
        if op == 0x01:
            if ln != 0:
                cmds.append({"op": "raw", "code": op, "len": ln, "raw_hex": ""})
            else:
                cmds.append({"op": "sync", "code": 0x01})
            continue
        payload = r.raw_bytes(ln)
        decoded = _decode_payload(op, payload, version)
        if decoded is None:
            cmds.append({"op": "raw", "code": op, "raw_hex": payload.hex()})
        else:
            cmds.append(decoded)
    return cmds


def compile_script(cmds: list[dict[str, Any]], version: int = DEFAULT_VERSION) -> bytes:
    """Encode a list of script command dicts back into FFBE's framed script ByteArray."""
    w = _ByteWriter()
    for cmd in cmds:
        code, payload = _encode_cmd(cmd, version)
        w.i8(code)
        if code == 0x01:
            w.i16(int(cmd.get("len", 0)))
        else:
            w.i16(len(payload))
            w.raw_bytes(payload)
    return w.to_bytes()


# ---------------------------------------------------------------------------
# Full *_event.bin decompiler & compiler (100% byte-identical roundtrip)
# ---------------------------------------------------------------------------

def decompile_event_bin(data: bytes) -> dict[str, Any]:
    """Decompile raw *_event.bin bytes into a lossless structured dict."""
    r = _ByteReader(data)
    total_size = r.i32()
    version = r.i32()

    start_map = start_x = start_y = start_dir = None
    if version >= 0x3F1:
        start_map = r.i32()
        start_x = r.i32()
        start_y = r.i32()
        if version >= 0x3FE:
            start_dir = r.i32()

    extra_res_cnt = r.i32()
    extra_resources = [
        {"id": r.i16(), "name": r.string()}
        for _ in range(extra_res_cnt)
    ]

    map_cnt = r.i16()
    maps: list[dict[str, Any]] = []
    for _ in range(map_cnt):
        m_start = r.pos
        msize = r.i32()
        map_id = r.i16()
        width = height = None
        tile_grid_hex: str | None = None
        if version >= 0x3F7:
            width = r.i32()
            height = r.i32()
            grid = r.raw_bytes(width * height)
            if any(grid):
                tile_grid_hex = grid.hex()

        ev_cnt = r.i16()
        events: list[dict[str, Any]] = []
        for _ in range(ev_cnt):
            event_id = r.i32() if version >= 0x400 else r.i16()
            event_type = r.i8()
            disp_x = r.i32()
            disp_y = r.i32()
            ev_w = r.i16()
            ev_h = r.i16()
            col_offx = r.i16()
            col_offy = r.i16()
            col_w = r.i16()
            col_h = r.i16()
            disp_scale = r.i16()
            suspend_start = suspend_end = None
            if version >= 0x416:
                suspend_start = r.i8()
                suspend_end = r.i8()

            page_cnt = r.i8()
            pages: list[dict[str, Any]] = []
            for _ in range(page_cnt):
                disp = r.i8()
                page: dict[str, Any] = {"disp": disp}
                if disp >= 1:
                    if event_type == EVENT_TYPE_NPC:
                        page["npc_id"] = r.i32()
                    elif event_type == EVENT_TYPE_BISHAMON:
                        page["bishamon_effect_id"] = r.i32()
                        page["bishamon_effect_name"] = r.string()
                        page["bishamon_effect_layer"] = r.i8()
                    else:
                        page["image_id"] = r.i16()
                    page["image_x"] = r.i16()
                    page["image_y"] = r.i16()
                    page["anime_setting"] = r.i8()
                    page["anime_pattern"] = r.i8()
                    page["anime_frame"] = r.i8()
                    page["dir"] = r.i8()
                    page["layer"] = r.i8()
                    page["default_visible"] = r.u8()
                    page["revers"] = r.u8()
                    if version >= 0x40A:
                        page["dir_change_enable"] = r.u8()
                    if version >= 0x415:
                        page["minimap_icon_disp"] = r.u8()
                page["hit"] = r.i8()
                page["start_term"] = r.i8()
                page["start_dir"] = r.i8()
                page["start_key"] = r.i8()
                sw_cnt = r.i8()
                page["switches"] = [
                    {"switch_id": r.i32(), "enable": r.u8()}
                    for _ in range(sw_cnt)
                ]
                lbl_cnt = r.i8()
                page["labels"] = [r.i16() for _ in range(lbl_cnt)]
                scr_raw = r.byte_array()
                page["script"] = decompile_script(scr_raw, version) if scr_raw else []
                pages.append(page)

            ev_dict: dict[str, Any] = {
                "event_id": event_id,
                "event_type": event_type,
                "disp_x": disp_x,
                "disp_y": disp_y,
                "width": ev_w,
                "height": ev_h,
                "colision_offx": col_offx,
                "colision_offy": col_offy,
                "colision_width": col_w,
                "colision_height": col_h,
                "disp_scale": disp_scale,
                "pages": pages,
            }
            if version >= 0x416:
                ev_dict["suspend_start"] = suspend_start
                ev_dict["suspend_end"] = suspend_end
            events.append(ev_dict)

        actual_msize = r.pos - m_start
        if actual_msize != msize:
            raise ValueError(
                f"Map chunk {map_id} size mismatch: header msize={msize}, parsed={actual_msize}"
            )
        m_entry: dict[str, Any] = {
            "map_id": map_id,
            "width": width,
            "height": height,
            "events": events,
        }
        if tile_grid_hex is not None:
            m_entry["tile_grid_hex"] = tile_grid_hex
        maps.append(m_entry)

    if r.remaining != 0:
        raise ValueError(f"Unparsed trailing bytes in *_event.bin: {r.remaining}")

    doc: dict[str, Any] = {
        "total_size": total_size,
        "version": version,
        "start_map": start_map,
        "start_x": start_x,
        "start_y": start_y,
        "start_dir": start_dir,
        "extra_resources": extra_resources,
        "maps": maps,
    }
    return doc


def compile_event_bin(doc: dict[str, Any]) -> bytes:
    """Compile a structured event_bin dict back into exact *_event.bin bytes."""
    version = int(doc.get("version", DEFAULT_VERSION))
    body = _ByteWriter()
    body.i32(version)

    if version >= 0x3F1:
        body.i32(int(doc.get("start_map", 0)))
        body.i32(int(doc.get("start_x", 0)))
        body.i32(int(doc.get("start_y", 0)))
        if version >= 0x3FE:
            body.i32(int(doc.get("start_dir", 0)))

    extras = doc.get("extra_resources") or []
    body.i32(len(extras))
    for item in extras:
        if isinstance(item, (tuple, list)):
            rid, rname = item[0], item[1]
        else:
            rid, rname = item["id"], item["name"]
        body.i16(int(rid))
        body.string(str(rname))

    maps = doc.get("maps") or []
    body.i16(len(maps))
    for m in maps:
        mw = _ByteWriter()
        mw.i16(int(m["map_id"]))
        if version >= 0x3F7:
            w = int(m["width"])
            h = int(m["height"])
            mw.i32(w)
            mw.i32(h)
            if "tile_grid_hex" in m and m["tile_grid_hex"] is not None:
                grid = bytes.fromhex(m["tile_grid_hex"])
                if len(grid) != w * h:
                    raise ValueError(f"tile_grid len {len(grid)} != {w}*{h}")
                mw.raw_bytes(grid)
            elif "tile_grid" in m and m["tile_grid"] is not None:
                grid = bytes(m["tile_grid"])
                if len(grid) != w * h:
                    raise ValueError(f"tile_grid len {len(grid)} != {w}*{h}")
                mw.raw_bytes(grid)
            else:
                mw.raw_bytes(b"\x00" * (w * h))

        events = m.get("events") or []
        mw.i16(len(events))
        for ev in events:
            if version >= 0x400:
                mw.i32(int(ev["event_id"]))
            else:
                mw.i16(int(ev["event_id"]))
            etype = int(ev.get("event_type", EVENT_TYPE_OBJECT))
            mw.i8(etype)
            mw.i32(int(ev.get("disp_x", 0)))
            mw.i32(int(ev.get("disp_y", 0)))
            mw.i16(int(ev.get("width", TILE_PX)))
            mw.i16(int(ev.get("height", TILE_PX)))
            mw.i16(int(ev.get("colision_offx", 0)))
            mw.i16(int(ev.get("colision_offy", 0)))
            mw.i16(int(ev.get("colision_width", 0)))
            mw.i16(int(ev.get("colision_height", 0)))
            mw.i16(int(ev.get("disp_scale", 100)))
            if version >= 0x416:
                mw.i8(int(ev.get("suspend_start", 0)))
                mw.i8(int(ev.get("suspend_end", 0)))

            pages = ev.get("pages") or []
            mw.i8(len(pages))
            for pg in pages:
                disp = int(pg.get("disp", 0))
                mw.i8(disp)
                if disp >= 1:
                    if etype == EVENT_TYPE_NPC:
                        mw.i32(int(pg["npc_id"]))
                    elif etype == EVENT_TYPE_BISHAMON:
                        mw.i32(int(pg["bishamon_effect_id"]))
                        mw.string(str(pg["bishamon_effect_name"]))
                        mw.i8(int(pg["bishamon_effect_layer"]))
                    else:
                        mw.i16(int(pg["image_id"]))
                    mw.i16(int(pg.get("image_x", 0)))
                    mw.i16(int(pg.get("image_y", 0)))
                    mw.i8(int(pg.get("anime_setting", 0)))
                    mw.i8(int(pg.get("anime_pattern", 4 if etype == EVENT_TYPE_NPC else 0)))
                    mw.i8(int(pg.get("anime_frame", 20 if etype == EVENT_TYPE_NPC else 0)))
                    d = pg.get("dir", 0)
                    mw.i8(DIR_NAME_TO_ID[d] if isinstance(d, str) else int(d))
                    mw.i8(int(pg.get("layer", 2)))
                    mw.u8(int(pg.get("default_visible", 0)))
                    mw.u8(int(pg.get("revers", 0)))
                    if version >= 0x40A:
                        mw.u8(int(pg.get("dir_change_enable", 0)))
                    if version >= 0x415:
                        mw.u8(int(pg.get("minimap_icon_disp", 1)))
                mw.i8(int(pg.get("hit", 0)))
                mw.i8(int(pg.get("start_term", START_TERM_TOUCH)))
                mw.i8(int(pg.get("start_dir", 0)))
                mw.i8(int(pg.get("start_key", 0)))
                sws = pg.get("switches") or []
                mw.i8(len(sws))
                for sw in sws:
                    mw.i32(int(sw["switch_id"]))
                    mw.u8(int(sw["enable"]))
                lbls = pg.get("labels") or []
                mw.i8(len(lbls))
                for lb in lbls:
                    mw.i16(int(lb))
                scr_val = pg.get("script") or []
                if isinstance(scr_val, (bytes, bytearray)):
                    scr_bytes = bytes(scr_val)
                else:
                    scr_bytes = compile_script(scr_val, version)
                mw.byte_array(scr_bytes)

        chunk_payload = mw.to_bytes()
        body.i32(len(chunk_payload) + 4)  # msize includes the 4-byte msize field itself
        body.raw_bytes(chunk_payload)

    body_bytes = body.to_bytes()
    total_size = len(body_bytes) + 4
    return struct.pack(">i", total_size) + body_bytes


def inspect_map_bin(data: bytes) -> dict[str, Any]:
    """Read header and submap catalog from a base map CPK's map.bin."""
    r = _ByteReader(data)
    total_size = r.i32()
    version = r.i32()
    start_map = r.i32()
    start_x = r.i32()
    start_y = r.i32()
    start_dir = r.i32() if version >= 0x3FE else None
    unk_header = r.i32()
    chip_cnt = r.i32()
    chips = [{"id": r.i16(), "name": r.string()} for _ in range(chip_cnt)]
    bgms: list[int] = []
    if version > 0x3F6:
        bgm_cnt = r.i16()
        bgms = [r.i32() for _ in range(bgm_cnt)]
    map_cnt = r.i16()
    submaps = []
    for _ in range(map_cnt):
        m_start = r.pos
        msize = r.i32()
        mid = r.i16()
        name_id = r.i32()
        w = r.i16()
        h = r.i16()
        mtype = r.i8()
        submaps.append({
            "map_id": mid,
            "msize": msize,
            "name_id": name_id,
            "width": w,
            "height": h,
            "map_type": mtype,
        })
        r.pos = m_start + msize
    return {
        "total_size": total_size,
        "version": version,
        "start_map": start_map,
        "start_x": start_x,
        "start_y": start_y,
        "start_dir": start_dir,
        "unk_header": unk_header,
        "chips": chips,
        "bgms": bgms,
        "submaps": submaps,
    }


def load_submaps_from_map_cpk(map_cpk: str | Path) -> list[tuple[int, int, int]]:
    """Load all (map_id, width, height) submap entries from a base map CPK's map.bin."""
    p = Path(map_cpk)
    if not p.is_file():
        alt = DEFAULT_JP_PACK / p.name
        if alt.is_file():
            p = alt
        else:
            raise FileNotFoundError(f"Base map CPK not found: {map_cpk}")
    raw = p.read_bytes()
    pack = _cpk.Cpk.load_bytes(raw, encoding="cp932")
    hdr, _, _ = _cpk_inplace._table(raw, 0)
    toc, _, _ = _cpk_inplace._table(raw, hdr.value(0, "TocOffset"))
    for r in range(toc.row_count):
        if toc.string_raw(r, "FileName") == b"map.bin":
            info = inspect_map_bin(pack.file_bytes(r))
            return [(int(s["map_id"]), int(s["width"]), int(s["height"])) for s in info["submaps"]]
    raise FileNotFoundError(f"map.bin not found in {p}")


# ---------------------------------------------------------------------------
# Text / Teller formatting (Korean U+201A comma safety)
# ---------------------------------------------------------------------------

def sanitize_ko_text(text: str) -> str:
    """Replace ASCII commas with U+201A and normalize newlines so FFBE CSV never splits."""
    return text.replace("\r\n", "\n").replace("\r", "").replace(",", COMMA_SAFE)


def format_event_text(rows: list[tuple[int, str]] | dict[int, str]) -> bytes:
    """Format *_event_text.txt (UTF-8, CRLF, ASCII comma ONLY after text_id)."""
    items = sorted(rows.items()) if isinstance(rows, dict) else list(rows)
    lines: list[str] = []
    for tid, body in items:
        safe = sanitize_ko_text(str(body)).replace("\n", "<br>")
        if "," in safe:
            raise ValueError(f"Unsafe ASCII comma survived sanitization in text row {tid}: {safe!r}")
        lines.append(f"{int(tid)},{safe}")
    return ("\r\n".join(lines) + "\r\n").encode("utf-8")


def format_event_teller(rows: list[tuple[int, str]] | dict[int, str] | None) -> bytes:
    """Format *_event_teller.txt (UTF-8, CRLF, ASCII comma ONLY after teller_id)."""
    if not rows:
        items = [(300000, "시스템")]
    elif isinstance(rows, dict):
        items = sorted(rows.items())
    else:
        items = list(rows)
    lines: list[str] = []
    for tid, name in items:
        safe = sanitize_ko_text(str(name)).replace("\n", "")
        if "," in safe:
            raise ValueError(f"Unsafe ASCII comma survived sanitization in teller row {tid}: {safe!r}")
        lines.append(f"{int(tid)},{safe}")
    return ("\r\n".join(lines) + "\r\n").encode("utf-8")


# ---------------------------------------------------------------------------
# High-level cutscene authoring compiler
# ---------------------------------------------------------------------------

def tile_to_px(tx: float, ty: float) -> tuple[int, int]:
    """Convert FFBE map tile coordinates to pixel coordinates (1 tile = 58px)."""
    return int(round(tx * TILE_PX)), int(round(ty * TILE_PX))


def _resolve_dir(d: int | str) -> int:
    if isinstance(d, str):
        key = d.strip().lower()
        if key not in DIR_NAME_TO_ID:
            raise ValueError(f"Unknown direction {d!r}; expected one of {sorted(DIR_NAME_TO_ID)}")
        return DIR_NAME_TO_ID[key]
    return int(d)


def _resolve_pos(spec: dict[str, Any], tile_key: str = "tile", pos_key: str = "pos") -> tuple[int, int]:
    if pos_key in spec and spec[pos_key] is not None:
        x, y = spec[pos_key]
        return int(x), int(y)
    if tile_key in spec and spec[tile_key] is not None:
        tx, ty = spec[tile_key]
        return tile_to_px(float(tx), float(ty))
    return 0, 0


def compile_scene_spec(spec: dict[str, Any]) -> tuple[bytes, bytes, bytes, dict[str, Any]]:
    """Compile a high-level scene spec dict into (event_bin, event_text, event_teller, doc).

    High-level spec keys:
      - version: int (default 1046)
      - map_id: int (submap ID inside base map.bin, e.g. 2 for Aldore Throne Room)
      - submaps: [(map_id, w, h), ...] OR base_map_cpk: str | Path OR map_size: (width, height)
        (auto-expands to all 4 ALDORE_THRONE_SUBMAPS for map_id=2 13x34 so map chunks match native 550510602_event.bin)
      - start_tile: (tx, ty) (default center of target map; both >= 0 overrides map.bin start_map!)
      - start_dir: int | str (default 0)
      - extra_resources: list[{"id": int, "name": str}] | list[tuple[int, str]]
      - camera: {"tile": (tx, ty)} | {"pos": (px, py)} | (tx, ty)
      - actors: list[{name, event_id?, npc_id? | image_id?, tile? | pos?, dir?, visible?, scale?, layer?, size?, hit?}]
      - bgm: str (e.g. "la103_event_confront.acb"), bgm_fade: int (default 0)
      - fade_in: bool | dict (default True -> black fade-in speed=2, hold=40)
      - fade_out: bool | dict (default True -> black fade-out speed=2, hold=40)
      - letterbox: bool (default True)
      - tellers: dict[int, str] (for <name=id> tags)
      - text_id_start: int (default 210001)
      - steps: list of high-level step dicts (say, wait, move, teleport, dir, show, hide,
               swap_pose, emote, camera, bgm, bgm_fadeout, se, system_se, fade, flash,
               shake, letterbox, sync, parallel, raw_cmd)
    """
    version = int(spec.get("version", DEFAULT_VERSION))
    target_map_id = int(spec.get("map_id", 0))

    if "submaps" in spec and spec["submaps"]:
        submaps = [(int(m[0]), int(m[1]), int(m[2])) for m in spec["submaps"]]
    elif "base_map_cpk" in spec and spec["base_map_cpk"]:
        submaps = load_submaps_from_map_cpk(spec["base_map_cpk"])
    elif "map_size" in spec and spec["map_size"]:
        w, h = int(spec["map_size"][0]), int(spec["map_size"][1])
        if (target_map_id, w, h) == (ALDORE_THRONE_MAP_ID, 13, 34):
            submaps = list(ALDORE_THRONE_SUBMAPS)
        else:
            submaps = [(target_map_id, w, h)]
    elif target_map_id == ALDORE_THRONE_MAP_ID:
        submaps = list(ALDORE_THRONE_SUBMAPS)
    else:
        raise ValueError("High-level scene spec requires 'submaps', 'base_map_cpk', or 'map_size'")

    submap_dims = {mid: (w, h) for mid, w, h in submaps}
    if target_map_id not in submap_dims:
        raise ValueError(f"map_id={target_map_id} missing from submaps {list(submap_dims)}")
    tw, th = submap_dims[target_map_id]

    if "start_tile" in spec and spec["start_tile"] is not None:
        start_x, start_y = int(spec["start_tile"][0]), int(spec["start_tile"][1])
    else:
        start_x, start_y = tw // 2, th // 2
    start_dir = _resolve_dir(spec.get("start_dir", DIR_DOWN))

    # Build actor registry and MapEventData objects
    actors_by_name: dict[str, dict[str, Any]] = {}
    actor_events: list[dict[str, Any]] = []
    next_ev_id = 200001

    for raw_actor in spec.get("actors") or []:
        eid = int(raw_actor.get("event_id", next_ev_id))
        next_ev_id = max(next_ev_id, eid + 1)
        name = str(raw_actor.get("name", f"actor_{eid}"))
        px, py = _resolve_pos(raw_actor)
        is_npc = "npc_id" in raw_actor and raw_actor["npc_id"] is not None
        etype = EVENT_TYPE_NPC if is_npc else int(raw_actor.get("event_type", EVENT_TYPE_OBJECT))
        # MapObject::update computes src_y = image_y + height * dir_row (0=down, 1=up, 2=left, 3=right).
        # Static image_id sprites (EVENT_TYPE_OBJECT) in genuine FFBE CPKs always keep dir=0 unless
        # multi-direction rows are explicitly authored (allow_dir_row=True).
        if not is_npc and "image_id" in raw_actor and not raw_actor.get("allow_dir_row", False):
            facing = DIR_DOWN
        else:
            facing = _resolve_dir(raw_actor.get("dir", DIR_DOWN))
        visible = bool(raw_actor.get("visible", True))
        ev_w, ev_h = raw_actor.get("size", (TILE_PX, TILE_PX * 2))
        scale = int(raw_actor.get("scale", 186))
        layer = int(raw_actor.get("layer", 2))
        hit = int(raw_actor.get("hit", 1 if is_npc else 0))

        page: dict[str, Any] = {
            "disp": 1 if (is_npc or "image_id" in raw_actor) else 0,
            "hit": hit,
            "start_term": START_TERM_TOUCH,
            "start_dir": 0,
            "start_key": 0,
            "switches": [],
            "labels": [],
            "script": [],
        }
        if page["disp"] >= 1:
            if etype == EVENT_TYPE_NPC:
                page["npc_id"] = int(raw_actor["npc_id"])
            else:
                page["image_id"] = int(raw_actor["image_id"])
            page["image_x"] = int(raw_actor.get("image_x", 0))
            page["image_y"] = int(raw_actor.get("image_y", 0))
            page["anime_setting"] = int(raw_actor.get("anime_setting", 0))
            page["anime_pattern"] = int(raw_actor.get("anime_pattern", 4 if is_npc else 0))
            page["anime_frame"] = int(raw_actor.get("anime_frame", 20 if is_npc else 0))
            page["dir"] = facing
            page["layer"] = layer
            page["default_visible"] = 0  # controlled explicitly in script init for clean fade-in
            page["revers"] = int(raw_actor.get("revers", 0))
            if version >= 0x40A:
                page["dir_change_enable"] = int(raw_actor.get("dir_change_enable", 0))
            if version >= 0x415:
                page["minimap_icon_disp"] = int(raw_actor.get("minimap_icon_disp", 1))

        ev_obj: dict[str, Any] = {
            "event_id": eid,
            "event_type": etype,
            "disp_x": px,
            "disp_y": py,
            "width": int(ev_w),
            "height": int(ev_h),
            "colision_offx": 23 if is_npc else 0,
            "colision_offy": 52 if is_npc else 0,
            "colision_width": TILE_PX if is_npc else 0,
            "colision_height": TILE_PX if is_npc else 0,
            "disp_scale": scale,
            "pages": [page],
        }
        if version >= 0x416:
            ev_obj["suspend_start"] = 0
            ev_obj["suspend_end"] = 0

        actor_events.append(ev_obj)
        actors_by_name[name] = {
            "event_id": eid,
            "npc_id": raw_actor.get("npc_id"),
            "is_npc": is_npc,
            "allow_dir_row": bool(raw_actor.get("allow_dir_row", False)),
            "px": px,
            "py": py,
            "dir": facing,
            "visible": visible,
            "teller_id": raw_actor.get("teller_id"),
        }

    def _actor_ref(ref: Any) -> dict[str, Any]:
        if isinstance(ref, dict):
            return ref
        if ref == "player":
            return {"type": ACTOR_PLAYER}
        if isinstance(ref, str) and ref in actors_by_name:
            return {"type": ACTOR_EVENT, "id": actors_by_name[ref]["event_id"]}
        if isinstance(ref, int):
            return {"type": ACTOR_EVENT, "id": ref}
        raise KeyError(f"Unknown actor reference: {ref!r}")

    # Build auto-run director event (event_id = 200000, start_term = 4)
    cmds: list[dict[str, Any]] = []
    text_rows: list[tuple[int, str]] = []
    next_text_id = int(spec.get("text_id_start", 210001))

    # 1. Standard FFBE cutscene initialization boilerplate (verified in 550510602 & 737060701)
    cmds.append({"op": "clear_cinema"})
    cmds.append({"op": "menu_btn_visible", "visible": 0})
    cmds.append({"op": "map_btn_visible", "visible": 0})
    cmds.append({"op": "letterbox", "visible": 0})
    # Hide party characters & player leader
    for pid in (1, 11, 12, 13, 14, 15, 16, 17, 18):
        cmds.append({"op": "actor_visible", "actor": {"type": ACTOR_PARTY, "id": pid}, "visible": 0})
    cmds.append({"op": "actor_visible", "actor": {"type": ACTOR_PLAYER}, "visible": 0})
    cmds.append({"op": "sync"})

    # 2. Initial camera snap (real FFBE scenes emit twice with sync to settle scroll bounds)
    cam_spec = spec.get("camera")
    if cam_spec is not None:
        if isinstance(cam_spec, (tuple, list)):
            cx, cy = tile_to_px(float(cam_spec[0]), float(cam_spec[1]))
        else:
            cx, cy = _resolve_pos(cam_spec)
    else:
        cx, cy = tile_to_px(start_x + 0.5, start_y + 0.5)
    cmds.append({"op": "camera", "mode": 0, "x": cx, "y": cy, "param": 0, "speed": 0})
    cmds.append({"op": "sync"})
    cmds.append({"op": "camera", "mode": 0, "x": cx, "y": cy, "param": 0, "speed": 0})
    cmds.append({"op": "sync"})

    # 3. Initial actor placement, visibility, and facing
    if actors_by_name:
        for info in actors_by_name.values():
            cmds.append({
                "op": "actor_move",
                "actor": {"type": ACTOR_EVENT, "id": info["event_id"]},
                "axis_order": 0,
                "relative": 0,
                "x": info["px"],
                "y": info["py"],
                "speed": 0,
                "animate": 0,
                "face_dir": 0,
                "reverse_anim": 0,
            })
        cmds.append({"op": "sync"})
        for info in actors_by_name.values():
            cmds.append({
                "op": "actor_visible",
                "actor": {"type": ACTOR_EVENT, "id": info["event_id"]},
                "visible": 1 if info["visible"] else 0,
            })
            if info.get("is_npc") or info.get("allow_dir_row"):
                cmds.append({
                    "op": "actor_dir",
                    "actor": {"type": ACTOR_EVENT, "id": info["event_id"]},
                    "dir": info["dir"],
                })
        cmds.append({"op": "sync"})

    # 4. Initial BGM & Fade-in
    if spec.get("bgm"):
        cmds.append({"op": "bgm", "name": str(spec["bgm"]), "fade_frames": int(spec.get("bgm_fade", 0))})
    fade_in = spec.get("fade_in", True)
    if fade_in:
        fi = fade_in if isinstance(fade_in, dict) else {}
        r_, g_, b_ = fi.get("rgb", (0, 0, 0))
        cmds.append({
            "op": "fade",
            "mode": 0,
            "r": int(r_),
            "g": int(g_),
            "b": int(b_),
            "speed": int(fi.get("speed", 2)),
            "layer": int(fi.get("layer", 3)),
            "hold": int(fi.get("hold", 40)),
        })
        cmds.append({"op": "sync"})

    use_letterbox = bool(spec.get("letterbox", True))
    if use_letterbox:
        cmds.append({"op": "letterbox", "visible": 1})
        cmds.append({"op": "wait", "frames": 10})

    # 5. Compile high-level steps
    def _emit_step(step: dict[str, Any], allow_auto_sync: bool = True) -> None:
        nonlocal next_text_id
        if "parallel" in step:
            for sub in step["parallel"]:
                _emit_step(sub, allow_auto_sync=False)
            cmds.append({"op": "sync"})
            return

        if "raw_cmd" in step:
            cmds.append(dict(step["raw_cmd"]))
            return

        if set(step.keys()) == {"sync"}:
            if step["sync"]:
                cmds.append({"op": "sync"})
            return

        if "wait" in step:
            cmds.append({"op": "wait", "frames": int(step["wait"])})
            return

        if "say" in step:
            tid = int(step.get("text_id", next_text_id))
            next_text_id = max(next_text_id, tid + 1)
            body = sanitize_ko_text(str(step["say"])).replace("\n", "<br>")
            prefix = ""
            if "speaker_npc" in step and step["speaker_npc"] is not None:
                prefix = f"<name_npc={int(step['speaker_npc'])}><br>"
            elif "speaker_id" in step and step["speaker_id"] is not None:
                prefix = f"<name={int(step['speaker_id'])}><br>"
            elif "actor" in step and step["actor"] in actors_by_name:
                ainfo = actors_by_name[step["actor"]]
                if ainfo.get("teller_id") is not None:
                    prefix = f"<name={int(ainfo['teller_id'])}><br>"
                elif ainfo.get("npc_id") is not None:
                    prefix = f"<name_npc={int(ainfo['npc_id'])}><br>"
            if "<name" in body.lower():
                prefix = ""
            if "tail" in step:
                tail = str(step["tail"])
            elif body.endswith(">"):
                tail = ""
            else:
                tail = f"<wait={int(step.get('wait_tail', 160))}>"
            text_rows.append((tid, prefix + body + tail))
            cmds.append({"op": "dialogue", "text_id": tid})
            if step.get("sync", allow_auto_sync):
                cmds.append({"op": "sync"})
            return

        if "move" in step:
            aref = _actor_ref(step["move"])
            if "delta_tile" in step or "delta_pos" in step:
                rel = 1
                mx, my = _resolve_pos(step, "delta_tile", "delta_pos")
            else:
                rel = 0
                mx, my = _resolve_pos(step, "to_tile", "to_pos")
            cmds.append({
                "op": "actor_move",
                "actor": aref,
                "axis_order": int(step.get("axis_order", 0)),
                "relative": rel,
                "x": mx,
                "y": my,
                "speed": int(step.get("speed", 15)),
                "animate": 1 if step.get("animate", True) else 0,
                "face_dir": 1 if step.get("face_dir", True) else 0,
                "reverse_anim": 1 if step.get("reverse_anim", False) else 0,
            })
            if step.get("sync", allow_auto_sync):
                cmds.append({"op": "sync"})
            return

        if "teleport" in step:
            aref = _actor_ref(step["teleport"])
            mx, my = _resolve_pos(step, "to_tile", "to_pos")
            cmds.append({
                "op": "actor_move",
                "actor": aref,
                "axis_order": 0,
                "relative": 0,
                "x": mx,
                "y": my,
                "speed": 0,
                "animate": 0,
                "face_dir": 0,
                "reverse_anim": 0,
            })
            if step.get("sync", allow_auto_sync):
                cmds.append({"op": "sync"})
            return

        if "dir" in step:
            cmds.append({
                "op": "actor_dir",
                "actor": _actor_ref(step["dir"]),
                "dir": _resolve_dir(step["facing"]),
            })
            if step.get("sync", False):
                cmds.append({"op": "sync"})
            return

        if "show" in step:
            cmds.append({"op": "actor_visible", "actor": _actor_ref(step["show"]), "visible": 1})
            if step.get("sync", False):
                cmds.append({"op": "sync"})
            return

        if "hide" in step:
            cmds.append({"op": "actor_visible", "actor": _actor_ref(step["hide"]), "visible": 0})
            if step.get("sync", False):
                cmds.append({"op": "sync"})
            return

        if "swap_pose" in step:
            old_ref, new_ref = step["swap_pose"]
            cmds.append({"op": "actor_visible", "actor": _actor_ref(old_ref), "visible": 0})
            cmds.append({"op": "actor_visible", "actor": _actor_ref(new_ref), "visible": 1})
            if step.get("sync", allow_auto_sync):
                cmds.append({"op": "sync"})
            return

        if "emote" in step:
            kind = step.get("kind", "exclamation")
            eid = EMOTE_NAME_TO_ID[kind] if isinstance(kind, str) else int(kind)
            cmds.append({
                "op": "emote",
                "actor": _actor_ref(step["emote"]),
                "emote_id": eid,
                "frames": int(step.get("frames", 80)),
                "offset_x": int(step.get("offset_x", 0)),
                "offset_y": int(step.get("offset_y", 0)),
            })
            if step.get("sync", allow_auto_sync):
                cmds.append({"op": "sync"})
            return

        if "camera" in step:
            cs = step["camera"]
            if "follow" in cs:
                if cs["follow"] is None:
                    cmds.append({"op": "camera_follow", "release": 1})
                else:
                    cmds.append({
                        "op": "camera_follow",
                        "release": 0,
                        "actor": _actor_ref(cs["follow"]),
                        "speed": int(cs.get("speed", 16)),
                        "unk": int(cs.get("unk", 0)),
                    })
            else:
                if "delta_tile" in cs or "delta_pos" in cs:
                    mode = 1
                    cx_, cy_ = _resolve_pos(cs, "delta_tile", "delta_pos")
                else:
                    mode = 0
                    cx_, cy_ = _resolve_pos(cs, "to_tile", "to_pos")
                cmds.append({
                    "op": "camera",
                    "mode": mode,
                    "x": cx_,
                    "y": cy_,
                    "param": int(cs.get("param", 0)),
                    "speed": int(cs.get("speed", 14)),
                })
            if step.get("sync", allow_auto_sync):
                cmds.append({"op": "sync"})
            return

        if "bgm" in step:
            cmds.append({"op": "bgm", "name": str(step["bgm"]), "fade_frames": int(step.get("fade", 0))})
            return

        if "bgm_fadeout" in step:
            cmds.append({"op": "bgm_fadeout", "fade_frames": int(step["bgm_fadeout"])})
            return

        if "se" in step:
            cmds.append({"op": "se", "se_id": int(step["se"])})
            return

        if "system_se" in step:
            cmds.append({"op": "system_se", "se_id": int(step["system_se"])})
            return

        if "fade" in step:
            mode_val = step["fade"]
            mode_i = 0 if mode_val in ("in", 0) else 1
            r_, g_, b_ = step.get("rgb", (0, 0, 0))
            cmds.append({
                "op": "fade",
                "mode": mode_i,
                "r": int(r_),
                "g": int(g_),
                "b": int(b_),
                "speed": int(step.get("speed", 2)),
                "layer": int(step.get("layer", 3)),
                "hold": int(step.get("hold", 40)),
            })
            if step.get("sync", allow_auto_sync):
                cmds.append({"op": "sync"})
            return

        if "flash" in step:
            r_, g_, b_ = step["flash"]
            cmds.append({
                "op": "flash",
                "r": int(r_),
                "g": int(g_),
                "b": int(b_),
                "speed": int(step.get("speed", 10)),
                "count": int(step.get("count", 1)),
            })
            if step.get("sync", allow_auto_sync):
                cmds.append({"op": "sync"})
            return

        if "shake" in step:
            sh = step["shake"]
            if sh == "stop" or sh is False:
                cmds.append({"op": "shake", "stop": 1})
            else:
                sd = sh if isinstance(sh, dict) else {}
                cmds.append({
                    "op": "shake",
                    "stop": 0,
                    "power": int(sd.get("power", 3)),
                    "speed": int(sd.get("speed", 3)),
                    "duration": int(sd.get("duration", 1)),
                })
            return

        if "letterbox" in step:
            cmds.append({"op": "letterbox", "visible": 1 if step["letterbox"] else 0})
            return

        if "event_title" in step:
            cmds.append({
                "op": "event_title",
                "filename": str(step["event_title"]),
                "frames": int(step.get("frames", 60)),
            })
            if step.get("sync", allow_auto_sync):
                cmds.append({"op": "sync"})
            return

        raise ValueError(f"Unknown high-level scene step: {step!r}")

    for step in spec.get("steps") or []:
        _emit_step(step)

    # 6. Standard FFBE cutscene ending boilerplate
    last_lb = next((c["visible"] for c in reversed(cmds) if c["op"] == "letterbox"), 0)
    if use_letterbox and last_lb != 0:
        cmds.append({"op": "letterbox", "visible": 0})
    fade_out = spec.get("fade_out", True)
    if fade_out:
        fo = fade_out if isinstance(fade_out, dict) else {}
        r_, g_, b_ = fo.get("rgb", (0, 0, 0))
        cmds.append({
            "op": "fade",
            "mode": 1,
            "r": int(r_),
            "g": int(g_),
            "b": int(b_),
            "speed": int(fo.get("speed", 2)),
            "layer": int(fo.get("layer", 3)),
            "hold": int(fo.get("hold", 40)),
        })
        cmds.append({"op": "sync"})
    cmds.append({"op": "end_scene"})

    # Director MapEventData (event_id = 200000, start_term = 4 auto-run)
    dir_px, dir_py = tile_to_px(start_x, start_y)
    director_ev: dict[str, Any] = {
        "event_id": 200000,
        "event_type": EVENT_TYPE_OBJECT,
        "disp_x": dir_px,
        "disp_y": dir_py,
        "width": TILE_PX,
        "height": TILE_PX,
        "colision_offx": 0,
        "colision_offy": 0,
        "colision_width": 0,
        "colision_height": 0,
        "disp_scale": 100,
        "pages": [
            {
                "disp": 0,
                "hit": 0,
                "start_term": START_TERM_AUTO,
                "start_dir": 0,
                "start_key": 0,
                "switches": [],
                "labels": [],
                "script": cmds,
            }
        ],
    }
    if version >= 0x416:
        director_ev["suspend_start"] = 0
        director_ev["suspend_end"] = 0

    maps_doc: list[dict[str, Any]] = []
    for mid, mw, mh in submaps:
        maps_doc.append({
            "map_id": mid,
            "width": mw,
            "height": mh,
            "events": ([director_ev] + actor_events) if mid == target_map_id else [],
        })

    doc: dict[str, Any] = {
        "version": version,
        "start_map": target_map_id,
        "start_x": start_x,
        "start_y": start_y,
        "start_dir": start_dir,
        "extra_resources": list(spec.get("extra_resources") or []),
        "maps": maps_doc,
    }

    bin_bytes = compile_event_bin(doc)
    text_bytes = format_event_text(text_rows)
    teller_bytes = format_event_teller(spec.get("tellers"))
    return bin_bytes, text_bytes, teller_bytes, doc


# ---------------------------------------------------------------------------
# CPK builder (clean template CPK + cpk_inplace + TOC rename + fix_cpk_toc_sort)
# ---------------------------------------------------------------------------

def _rename_toc_stem_inplace(
    cpk_bytes: bytes,
    old_stem: str,
    new_stem: str,
    extra_renames: dict[str, str] | None = None,
) -> bytes:
    """Rename template stem (and optional extra file names) inside the CPK TOC @UTF table."""
    renames = dict(extra_renames or {})
    if old_stem == new_stem and not renames:
        return cpk_bytes
    d = bytearray(cpk_bytes)
    hdr, hsize, henc = _cpk_inplace._table(d, 0)
    toc_off = hdr.value(0, "TocOffset")
    toc, tsize, tenc = _cpk_inplace._table(d, toc_off)

    # Compute available space before the next chunk (e.g. ItocOffset / ContentOffset)
    candidates = []
    for col in ("ItocOffset", "EtocOffset", "GtocOffset", "ContentOffset"):
        if hdr.find_column(col) >= 0:
            v = hdr.value(0, col)
            if v is not None and v > toc_off:
                candidates.append(v)
    next_off = min(candidates) if candidates else (toc_off + 16 + tsize)
    max_slot = next_off - toc_off - 16

    old_prefix = old_stem + "_"
    new_prefix = new_stem + "_"
    renamed = 0
    for r in range(toc.row_count):
        fn = toc.string_raw(r, "FileName").decode("ascii")
        if fn.startswith(old_prefix):
            toc.set(r, "FileName", new_prefix + fn[len(old_prefix):])
            renamed += 1
        elif fn in renames:
            toc.set(r, "FileName", renames[fn])
    if renamed < 3:
        raise ValueError(
            f"Template CPK expected >= 3 files starting with {old_prefix!r}, found {renamed}"
        )

    new_toc_raw = toc.build()
    if len(new_toc_raw) > max_slot:
        raise ValueError(
            f"Renamed TOC ({len(new_toc_raw)}B) exceeds available template slot ({max_slot}B) "
            f"for stem {new_stem!r}"
        )
    masked = _cpk_inplace._crypt(new_toc_raw) if tenc else new_toc_raw
    d[toc_off + 8 : toc_off + 16] = struct.pack("<Q", len(new_toc_raw))
    d[toc_off + 16 : toc_off + 16 + max_slot] = masked + b"\x00" * (max_slot - len(new_toc_raw))
    if hdr.find_column("TocSize") >= 0:
        hdr.set(0, "TocSize", len(new_toc_raw) + 16)
        _cpk_inplace._put(d, 0, hsize, hdr, henc)
    return bytes(d)


def sync_cpk_itoc_toc_index(cpk_path: Path) -> bool:
    """Sync ITOC (ID, TocIndex) rows in place so toc.ID[itoc.TocIndex[k]] == itoc.ID[k]."""
    with open(cpk_path, "r+b") as fp:
        hdr = _jp_story_patch._read_chunk_table(fp, 0, b"CPK ")
        toc_off = hdr.get_int(0, b"TocOffset") if hdr.has_col(b"TocOffset") else 0
        itoc_off = hdr.get_int(0, b"ItocOffset") if hdr.has_col(b"ItocOffset") else 0
        if toc_off <= 0 or itoc_off <= 0:
            return False
        toc = _jp_story_patch._read_chunk_table(fp, toc_off, b"TOC ")
        itoc = _jp_story_patch._read_chunk_table(fp, itoc_off, b"ITOC")
        if not (toc.has_col(b"ID") and itoc.has_col(b"ID") and itoc.has_col(b"TocIndex")):
            return False
        id_to_toc = {toc.get_int(r, b"ID"): r for r in range(toc.num_rows)}
        for k in range(itoc.num_rows):
            iid = itoc.get_int(k, b"ID")
            new_idx = id_to_toc.get(iid)
            if new_idx is not None and itoc.get_int(k, b"TocIndex") != new_idx:
                itoc.set_int(k, b"TocIndex", new_idx)
        if itoc.dirty:
            fp.seek(itoc.chunk_off + 16)
            fp.write(itoc.to_disk_bytes())
            fp.flush()
            return True
    return False


def fix_cpk_toc_sort(cpk_path: Path) -> str:
    """Re-sort TOC rows and atomically sync GTOC/ITOC in place via jp_story_patch."""
    return _jp_story_patch.fix_cpk_toc_sort(cpk_path)


def verify_cpk_toc_sorted(cpk_path: Path) -> bool:
    """Verify CriWare Sorted=1 binary-search invariant and ITOC TocIndex -> TOC.ID parity."""
    with open(cpk_path, "rb") as fp:
        hdr = _jp_story_patch._read_chunk_table(fp, 0, b"CPK ")
        if not hdr.has_col(b"Sorted") or hdr.get_int(0, b"Sorted") != 1:
            return False
        toc_off = hdr.get_int(0, b"TocOffset")
        toc = _jp_story_patch._read_chunk_table(fp, toc_off, b"TOC ")
        has_dir = toc.has_col(b"DirName")
        keys = []
        for i in range(toc.num_rows):
            dn = toc.get_str_bytes(i, b"DirName") if has_dir else b""
            fn = toc.get_str_bytes(i, b"FileName")
            path = (dn + b"/" + fn) if dn else fn
            keys.append(_jp_story_patch._cri_upper_key(path))
        if not all(keys[i] < keys[i + 1] for i in range(len(keys) - 1)):
            return False
        itoc_off = hdr.get_int(0, b"ItocOffset") if hdr.has_col(b"ItocOffset") else 0
        if itoc_off > 0:
            itoc = _jp_story_patch._read_chunk_table(fp, itoc_off, b"ITOC")
            if toc.has_col(b"ID") and itoc.has_col(b"ID") and itoc.has_col(b"TocIndex"):
                toc_ids = [toc.get_int(r, b"ID") for r in range(toc.num_rows)]
                for k in range(itoc.num_rows):
                    tidx = itoc.get_int(k, b"TocIndex")
                    if not (0 <= tidx < len(toc_ids)) or toc_ids[tidx] != itoc.get_int(k, b"ID"):
                        return False
        return True


def build_scene_cpk(
    scene_stem: str,
    spec_dict: dict[str, Any],
    out_cpk_path: str | Path,
    template_cpk: str | Path | None = None,
) -> Path:
    """Build a valid FFBE scene CPK from a high-level spec or low-level event_bin doc.

    Uses a clean template CPK (default 737060701.cpk) + cpk_inplace.patch +
    TOC stem rename + jp_story_patch.fix_cpk_toc_sort.
    """
    tpl_path = Path(template_cpk) if template_cpk is not None else DEFAULT_TEMPLATE_CPK
    if not tpl_path.is_file():
        raise FileNotFoundError(f"Template CPK not found: {tpl_path}")

    # Compile spec_dict (high-level if 'steps'/'actors'/'map_size'/'submaps' present, else low-level doc)
    if "maps" in spec_dict and "steps" not in spec_dict:
        bin_bytes = compile_event_bin(spec_dict)
        raw_txt = spec_dict.get("event_text")
        if isinstance(raw_txt, bytes):
            text_bytes = raw_txt
        elif isinstance(raw_txt, (dict, list)):
            text_bytes = format_event_text(raw_txt)
        else:
            text_bytes = format_event_text([(210001, "……<wait=40>")])
        raw_tel = spec_dict.get("event_teller")
        if isinstance(raw_tel, bytes):
            teller_bytes = raw_tel
        else:
            teller_bytes = format_event_teller(raw_tel)
    else:
        bin_bytes, text_bytes, teller_bytes, _doc = compile_scene_spec(spec_dict)

    if scene_stem in scene_links.LINKS or scene_stem in scene_staging.STAGING:
        doc = scene_staging.apply(scene_stem, decompile_event_bin(bin_bytes))
        bin_bytes = compile_event_bin(scene_links.link(scene_stem, doc))

    orig = tpl_path.read_bytes()
    hdr, _, _ = _cpk_inplace._table(orig, 0)
    toc, _, _ = _cpk_inplace._table(orig, hdr.value(0, "TocOffset"))
    tpl_stem: str | None = None
    tpl_paths: dict[str, str] = {}
    tpl_extra_slots: list[tuple[str, str]] = []  # (full_path, filename)
    for r in range(toc.row_count):
        dn = toc.string_raw(r, "DirName").decode("cp932")
        fn = toc.string_raw(r, "FileName").decode("cp932")
        full = (dn + "/" if dn else "") + fn
        if fn.endswith("_event.bin"):
            tpl_stem = fn[: -len("_event.bin")]
            tpl_paths["bin"] = full
        elif fn.endswith("_event_text.txt"):
            tpl_paths["text"] = full
        elif fn.endswith("_event_teller.txt"):
            tpl_paths["teller"] = full
        else:
            tpl_extra_slots.append((full, fn))
    if not tpl_stem or len(tpl_paths) != 3:
        raise ValueError(f"Template CPK {tpl_path} does not contain *_event.bin/text/teller")

    replace_map: dict[str, bytes] = {
        tpl_paths["bin"]: bin_bytes,
        tpl_paths["text"]: text_bytes,
        tpl_paths["teller"]: teller_bytes,
    }
    extra_files = {str(k): bytes(v) for k, v in (spec_dict.get("extra_files") or {}).items()}
    extra_renames: dict[str, str] = {}
    if extra_files:
        used_slots: set[str] = set()
        slot_by_fn = {fn: full for full, fn in tpl_extra_slots}
        slot_by_full = {full: fn for full, fn in tpl_extra_slots}
        unmatched: list[tuple[str, bytes]] = []
        for extra_name, extra_bytes in extra_files.items():
            if extra_name in slot_by_full:
                replace_map[extra_name] = extra_bytes
                used_slots.add(extra_name)
            elif extra_name in slot_by_fn:
                full = slot_by_fn[extra_name]
                replace_map[full] = extra_bytes
                used_slots.add(full)
            else:
                unmatched.append((extra_name, extra_bytes))
        free_slots = [(full, fn) for full, fn in tpl_extra_slots if full not in used_slots]
        if len(unmatched) > len(free_slots):
            raise ValueError(
                f"Template CPK {tpl_path.name} has {len(free_slots)} free extra slot(s), "
                f"need {len(unmatched)} for {[k for k, _ in unmatched]}"
            )
        # Prefer slots with longest filenames first so renamed TOC fits in-place
        free_slots.sort(key=lambda item: -len(item[1]))
        unmatched.sort(key=lambda item: -len(item[0]))
        for (extra_name, extra_bytes), (slot_full, slot_fn) in zip(unmatched, free_slots):
            replace_map[slot_full] = extra_bytes
            extra_renames[slot_fn] = extra_name

    patched = _cpk_inplace.patch(orig, replace_map, encoding="cp932")
    renamed = _rename_toc_stem_inplace(patched, tpl_stem, scene_stem, extra_renames=extra_renames)

    out_path = Path(out_cpk_path)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_bytes(renamed)
    fix_cpk_toc_sort(out_path)

    # Sanity-check readability and TOC sort invariant
    if not verify_cpk_toc_sorted(out_path):
        raise RuntimeError(f"Output CPK failed Sorted=1 TOC check: {out_path}")
    check = _cpk.Cpk.load_bytes(out_path.read_bytes(), encoding="utf-8")
    names = {e.filename for e in check.file_infos()}
    expected = {f"{scene_stem}_event.bin", f"{scene_stem}_event_text.txt", f"{scene_stem}_event_teller.txt"}
    expected.update(Path(k).name for k in extra_files)
    if not expected.issubset(names):
        raise RuntimeError(f"Output CPK missing expected entries {expected - names}; got {names}")
    return out_path


def extract_event_bin_from_cpk(cpk_path: str | Path) -> tuple[str, bytes]:
    """Extract *_event.bin from a CPK (cp932-safe for JP CPKs)."""
    raw = Path(cpk_path).read_bytes()
    pack = _cpk.Cpk.load_bytes(raw, encoding="cp932")
    hdr, _, _ = _cpk_inplace._table(raw, 0)
    toc, _, _ = _cpk_inplace._table(raw, hdr.value(0, "TocOffset"))
    for r in range(toc.row_count):
        fn = toc.string_raw(r, "FileName")
        if fn.endswith(b"_event.bin") and b" " not in fn:
            return fn.decode("ascii"), pack.file_bytes(r)
    raise FileNotFoundError(f"No *_event.bin found in {cpk_path}")
