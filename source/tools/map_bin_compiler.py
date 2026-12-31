#!/usr/bin/env python3
"""FFBE map.bin parser, lossless roundtrip compiler, tile-sheet packer, and *00.cpk builder.

Binary specification verified directly against JP 11.0.0 libgame.so (AArch64):
  - MapDrawManager::initMapData   (0x157d8f0)
  - MapDrawManager::loadMapData   (0x157eb34)

Each mapchip_*.png sheet in FFBE *00.cpk is an UNENCRYPTED 986x986 PNG
consisting of a 17x17 grid of 58x58 tiles (TILE_PX = 58, 17 * 58 = 986).
All integer fields in map.bin are big-endian signed unless noted otherwise.
"""
from __future__ import annotations

import io
import struct
import sys
from pathlib import Path
from typing import Any

import numpy as np
from PIL import Image

ROOT = Path(__file__).resolve().parents[1]
MAIN_ROOT = Path(r"C:\Users\USER\Documents\Projects\exvius-offline-ko")

for _p in (
    ROOT / "tools" / "vendor",
    MAIN_ROOT / "tools" / "vendor",
    ROOT / "tools",
    ROOT / "build" / "engine_overlay",
):
    if _p.is_dir() and str(_p) not in sys.path:
        sys.path.insert(0, str(_p))

from cricodecs import cpk as _cpk  # noqa: E402
import event_bin_compiler as ebc  # noqa: E402
import jp_story_patch as _jp_story_patch  # noqa: E402

TILE_PX = 58
SHEET_COLS = 17
SHEET_ROWS = 17
SHEET_MAX_TILES = SHEET_COLS * SHEET_ROWS  # 289
SHEET_PX = SHEET_COLS * TILE_PX  # 986
DEFAULT_VERSION = 1046  # 0x416
DEFAULT_BGMS = [0, 10, 11, 12, 13, 14, 20, 21, 22, 30, 31, 32, 40, 50]

DEFAULT_MAP_TEXT = "120002,구역 0\r\n".encode("utf-8")
DEFAULT_MAP_TELLER = (
    "200001,레인\r\n"
    "200002,라스웰\r\n"
    "200003,피나\r\n"
).encode("utf-8")


# ---------------------------------------------------------------------------
# 1. Lossless map.bin parser & compiler
# ---------------------------------------------------------------------------

def parse_map_bin(data: bytes) -> dict[str, Any]:
    """Parse an FFBE map.bin into a lossless Python dictionary."""
    r = ebc._ByteReader(data)
    total_size = r.i32()
    version = r.i32()
    start_map = r.i32()
    start_x = r.i32()
    start_y = r.i32()
    start_dir = r.i32() if version >= 0x3FE else None
    unk_h = r.i32()

    chip_cnt = r.i32()
    chips: list[tuple[int, str]] = [(r.i16(), r.string()) for _ in range(chip_cnt)]

    bgms: list[int] = []
    if version > 0x3F6:
        bgm_cnt = r.i16()
        bgms = [r.i32() for _ in range(bgm_cnt)]

    map_cnt = r.i16()
    submaps: list[dict[str, Any]] = []
    for _ in range(map_cnt):
        m_start = r.pos
        msize = r.i32()
        mid = r.i16()
        name_id = r.i32()
        w = r.i16()
        h = r.i16()
        mtype = r.i8()
        cells = w * h

        layers: list[list[tuple[int, int]] | None] = []
        for _L in range(4):
            flag = r.u8()
            if flag:
                vals = struct.unpack_from(f">{cells * 2}h", r.buf, r.pos)
                r.pos += cells * 4
                layers.append([(vals[2 * k], vals[2 * k + 1]) for k in range(cells)])
            else:
                layers.append(None)

        vals4 = struct.unpack_from(f">{cells * 2}h", r.buf, r.pos)
        r.pos += cells * 4
        base_layer = [(vals4[2 * k], vals4[2 * k + 1]) for k in range(cells)]

        hit_grid = r.raw_bytes(cells)
        attr_grid = r.raw_bytes(cells) if version >= 0x3F7 else b""

        attr1: list[tuple[int, int, int]] = []
        if version >= 0x3FB:
            n1 = r.i32()
            for _ in range(n1):
                attr1.append((r.i32(), r.i32(), r.u8()))

        attr2: list[tuple[int, int, int]] = []
        if version >= 0x410:
            n2 = r.i32()
            for _ in range(n2):
                attr2.append((r.i32(), r.i32(), r.u8()))

        obj_cnt = r.i16()
        objs: list[dict[str, Any]] = []
        for _ in range(obj_cnt):
            px, py, pw, ph = r.i32(), r.i32(), r.i16(), r.i16()
            hit = r.u8()
            has_img = r.u8()
            obj: dict[str, Any] = {
                "px": px,
                "py": py,
                "pw": pw,
                "ph": ph,
                "hit": hit,
                "has_img": has_img,
            }
            if has_img:
                obj["chip_id"] = r.i16()
                obj["sx"] = r.i16()
                obj["sy"] = r.i16()
                obj["b1"] = r.u8()
                obj["b2"] = r.u8()
                obj["b3"] = r.u8()
                obj["z_layer"] = r.u8()
                obj["b5"] = r.u8()
                obj["alpha_pct"] = r.i16()
                if hit:
                    obj["hit_rect"] = (r.i16(), r.i16(), r.i16(), r.i16())
            objs.append(obj)

        ev_cnt = r.i16()
        ev_raw = data[r.pos : m_start + msize]
        r.pos = m_start + msize

        submaps.append({
            "map_id": mid,
            "name_id": name_id,
            "w": w,
            "h": h,
            "mtype": mtype,
            "layers": layers,
            "base_layer": base_layer,
            "hit_grid": hit_grid,
            "attr_grid": attr_grid,
            "attr1": attr1,
            "attr2": attr2,
            "objs": objs,
            "ev_cnt": ev_cnt,
            "ev_raw": ev_raw,
        })

    if r.remaining != 0:
        raise ValueError(f"Trailing bytes after map.bin parse: {r.remaining}")
    if total_size != len(data):
        raise ValueError(f"Header total_size={total_size} != len(data)={len(data)}")

    return {
        "version": version,
        "start_map": start_map,
        "start_x": start_x,
        "start_y": start_y,
        "start_dir": start_dir,
        "unk_h": unk_h,
        "chips": chips,
        "bgms": bgms,
        "submaps": submaps,
    }


def compile_map_bin(doc: dict[str, Any]) -> bytes:
    """Compile a map.bin dict back into big-endian FFBE map.bin bytes."""
    ver = int(doc.get("version", DEFAULT_VERSION))
    body = ebc._ByteWriter()
    body.i32(ver)
    body.i32(int(doc.get("start_map", 0)))
    body.i32(int(doc.get("start_x", 0)))
    body.i32(int(doc.get("start_y", 0)))
    if ver >= 0x3FE:
        sd = doc.get("start_dir")
        body.i32(0 if sd is None else int(sd))
    body.i32(int(doc.get("unk_h", 0)))

    chips: list[tuple[int, str]] = doc.get("chips", [])
    body.i32(len(chips))
    for cid, fname in chips:
        body.i16(int(cid))
        body.string(str(fname))

    if ver > 0x3F6:
        bgms: list[int] = doc.get("bgms", DEFAULT_BGMS)
        body.i16(len(bgms))
        for b in bgms:
            body.i32(int(b))

    submaps: list[dict[str, Any]] = doc.get("submaps", [])
    body.i16(len(submaps))

    for sm in submaps:
        sb = ebc._ByteWriter()
        w = int(sm["w"])
        h = int(sm["h"])
        cells = w * h

        sb.i16(int(sm["map_id"]))
        sb.i32(int(sm.get("name_id", 120002 + 2 * int(sm["map_id"]))))
        sb.i16(w)
        sb.i16(h)
        sb.i8(int(sm.get("mtype", 0)))

        layers = sm.get("layers", [None, None, None, None])
        if len(layers) != 4:
            raise ValueError(f"Submap {sm['map_id']} must have 4 layers, got {len(layers)}")
        for layer in layers:
            if layer is None:
                sb.u8(0)
            else:
                if len(layer) != cells:
                    raise ValueError(f"Layer cell count {len(layer)} != {cells}")
                sb.u8(1)
                flat = [v for pair in layer for v in pair]
                sb.raw_bytes(struct.pack(f">{cells * 2}h", *flat))

        base_layer = sm["base_layer"]
        if len(base_layer) != cells:
            raise ValueError(f"Base layer cell count {len(base_layer)} != {cells}")
        flat_base = [v for pair in base_layer for v in pair]
        sb.raw_bytes(struct.pack(f">{cells * 2}h", *flat_base))

        hit_grid = sm.get("hit_grid")
        if hit_grid is None:
            hit_grid = bytes(cells)
        if len(hit_grid) != cells:
            raise ValueError(f"hit_grid len {len(hit_grid)} != {cells}")
        sb.raw_bytes(hit_grid)

        if ver >= 0x3F7:
            attr_grid = sm.get("attr_grid")
            if attr_grid is None or len(attr_grid) == 0:
                attr_grid = bytes(cells)
            if len(attr_grid) != cells:
                raise ValueError(f"attr_grid len {len(attr_grid)} != {cells}")
            sb.raw_bytes(attr_grid)

        if ver >= 0x3FB:
            attr1 = sm.get("attr1", [])
            sb.i32(len(attr1))
            for x, y, v in attr1:
                sb.i32(int(x))
                sb.i32(int(y))
                sb.u8(int(v))

        if ver >= 0x410:
            attr2 = sm.get("attr2", [])
            sb.i32(len(attr2))
            for x, y, v in attr2:
                sb.i32(int(x))
                sb.i32(int(y))
                sb.u8(int(v))

        objs = sm.get("objs", [])
        sb.i16(len(objs))
        for obj in objs:
            sb.i32(int(obj["px"]))
            sb.i32(int(obj["py"]))
            sb.i16(int(obj["pw"]))
            sb.i16(int(obj["ph"]))
            hit = int(obj.get("hit", 0))
            has_img = int(obj.get("has_img", 0))
            sb.u8(hit)
            sb.u8(has_img)
            if has_img:
                sb.i16(int(obj["chip_id"]))
                sb.i16(int(obj["sx"]))
                sb.i16(int(obj["sy"]))
                sb.u8(int(obj.get("b1", 0)))
                sb.u8(int(obj.get("b2", 0)))
                sb.u8(int(obj.get("b3", 0)))
                sb.u8(int(obj.get("z_layer", 0)))
                sb.u8(int(obj.get("b5", 0)))
                sb.i16(int(obj.get("alpha_pct", 100)))
                if hit:
                    hx, hy, hw, hh = obj["hit_rect"]
                    sb.i16(int(hx))
                    sb.i16(int(hy))
                    sb.i16(int(hw))
                    sb.i16(int(hh))

        sb.i16(int(sm.get("ev_cnt", 0)))
        ev_raw = sm.get("ev_raw", b"")
        if ev_raw:
            sb.raw_bytes(ev_raw)

        sub_bytes = sb.to_bytes()
        body.i32(len(sub_bytes) + 4)
        body.raw_bytes(sub_bytes)

    body_bytes = body.to_bytes()
    return struct.pack(">i", len(body_bytes) + 4) + body_bytes


# ---------------------------------------------------------------------------
# 2. Canvas -> 58x58 tile atlas packer (986x986 sheets)
# ---------------------------------------------------------------------------

class TileAtlasPacker:
    """Packs multiple RGBA submap canvases into deduplicated 986x986 (17x17 of 58x58) PNG sheets."""

    def __init__(self, prefix: str = "mapchip_7960", start_chip_id: int = 20001) -> None:
        self.prefix = prefix
        self.start_chip_id = start_chip_id
        self._tile_to_loc: dict[bytes, tuple[int, int]] = {}
        self._sheets: list[np.ndarray] = []
        self._sheet_counts: list[int] = []

    def _alloc_tile(self, tile_rgba: np.ndarray) -> tuple[int, int]:
        if tile_rgba.shape != (TILE_PX, TILE_PX, 4):
            raise ValueError(f"Expected ({TILE_PX},{TILE_PX},4), got {tile_rgba.shape}")
        # Pure-black opaque tiles are canonicalized to a single key
        key = tile_rgba.tobytes()
        loc = self._tile_to_loc.get(key)
        if loc is not None:
            return loc

        if not self._sheets or self._sheet_counts[-1] >= SHEET_MAX_TILES:
            self._sheets.append(np.zeros((SHEET_PX, SHEET_PX, 4), dtype=np.uint8))
            self._sheet_counts.append(0)

        sheet_idx = len(self._sheets) - 1
        tid = self._sheet_counts[sheet_idx]
        self._sheet_counts[sheet_idx] = tid + 1
        cx = (tid % SHEET_COLS) * TILE_PX
        cy = (tid // SHEET_COLS) * TILE_PX
        self._sheets[sheet_idx][cy : cy + TILE_PX, cx : cx + TILE_PX] = tile_rgba

        cid = self.start_chip_id + sheet_idx
        self._tile_to_loc[key] = (cid, tid)
        return (cid, tid)

    def add_canvas(self, canvas_rgba: np.ndarray) -> tuple[int, int, list[tuple[int, int]]]:
        """Slice an RGBA canvas (H, W, 4) into 58x58 tiles, padding right/bottom with black if needed.

        Returns (tiles_w, tiles_h, base_layer_cells).
        """
        h, w = canvas_rgba.shape[:2]
        tw = (w + TILE_PX - 1) // TILE_PX
        th = (h + TILE_PX - 1) // TILE_PX
        pw, ph = tw * TILE_PX, th * TILE_PX
        if pw != w or ph != h:
            padded = np.zeros((ph, pw, 4), dtype=np.uint8)
            padded[:, :, 3] = 255
            padded[:h, :w] = canvas_rgba
            canvas_rgba = padded

        cells: list[tuple[int, int]] = []
        for ty in range(th):
            y0 = ty * TILE_PX
            for tx in range(tw):
                x0 = tx * TILE_PX
                tile = canvas_rgba[y0 : y0 + TILE_PX, x0 : x0 + TILE_PX]
                # Skip completely opaque pure-black tiles by emitting (-1, -1) since renderer starts on black
                if np.all(tile[:, :, :3] == 0) and np.all(tile[:, :, 3] == 255):
                    cells.append((-1, -1))
                else:
                    cells.append(self._alloc_tile(tile))
        return tw, th, cells

    def export_sheets(self) -> tuple[list[tuple[int, str]], dict[str, bytes]]:
        """Return (chips_list_for_map_bin, {filename: png_bytes})."""
        chips: list[tuple[int, str]] = []
        pngs: dict[str, bytes] = {}
        for idx, arr in enumerate(self._sheets):
            cid = self.start_chip_id + idx
            fname = f"{self.prefix}_{idx + 1:03d}.png"
            buf = io.BytesIO()
            Image.fromarray(arr, mode="RGBA").save(buf, format="PNG", optimize=True)
            chips.append((cid, fname))
            pngs[fname] = buf.getvalue()
        return chips, pngs


# ---------------------------------------------------------------------------
# 3. *00.cpk builder (CriWare Sorted=1, encrypted UTF tables)
# ---------------------------------------------------------------------------

def _find_map_template_cpk(num_files: int, jp_pack: Path) -> Path:
    """Find a genuine JP *00.cpk template with exactly `num_files` entries including map.bin/text/teller."""
    preferred = {11: "112010300.cpk", 5: "550410200.cpk", 15: "550510600.cpk"}
    candidates: list[Path] = []
    if num_files in preferred and (jp_pack / preferred[num_files]).is_file():
        candidates.append(jp_pack / preferred[num_files])
    candidates.extend(sorted(jp_pack.glob("*00.cpk")))
    seen: set[Path] = set()
    for p in candidates:
        if p in seen or not p.is_file():
            continue
        seen.add(p)
        try:
            raw = p.read_bytes()
            hdr, _, _ = ebc._cpk_inplace._table(raw, 0)
            if hdr.value(0, "Files") != num_files:
                continue
            toc, _, _ = ebc._cpk_inplace._table(raw, hdr.value(0, "TocOffset"))
            fns = {toc.string_raw(r, "FileName").decode("cp932", "ignore") for r in range(toc.row_count)}
            if {"map.bin", "map_teller.txt", "map_text.txt"}.issubset(fns):
                return p
        except Exception:
            continue
    raise FileNotFoundError(f"No genuine {num_files}-file JP map CPK template found in {jp_pack}")


def _rename_map_toc_inplace(cpk_bytes: bytes, renames: dict[str, str]) -> bytes:
    """Rename filenames inside a genuine CPK TOC @UTF table in-place without disturbing ITOC."""
    if not renames:
        return cpk_bytes
    d = bytearray(cpk_bytes)
    hdr, hsize, henc = ebc._cpk_inplace._table(d, 0)
    toc_off = hdr.value(0, "TocOffset")
    toc, tsize, tenc = ebc._cpk_inplace._table(d, toc_off)
    candidates = [
        hdr.value(0, col)
        for col in ("ItocOffset", "EtocOffset", "GtocOffset", "ContentOffset")
        if hdr.find_column(col) >= 0 and hdr.value(0, col) is not None and hdr.value(0, col) > toc_off
    ]
    next_off = min(candidates) if candidates else (toc_off + 16 + tsize)
    max_slot = next_off - toc_off - 16

    for r in range(toc.row_count):
        fn = toc.string_raw(r, "FileName").decode("cp932")
        if fn in renames:
            toc.set(r, "FileName", renames[fn])

    new_toc_raw = toc.build()
    if len(new_toc_raw) > max_slot:
        raise ValueError(f"Renamed TOC ({len(new_toc_raw)}B) exceeds template slot ({max_slot}B)")
    masked = ebc._cpk_inplace._crypt(new_toc_raw) if tenc else new_toc_raw
    d[toc_off + 8 : toc_off + 16] = struct.pack("<Q", len(new_toc_raw))
    d[toc_off + 16 : toc_off + 16 + max_slot] = masked + b"\x00" * (max_slot - len(new_toc_raw))
    if hdr.find_column("TocSize") >= 0:
        hdr.set(0, "TocSize", len(new_toc_raw) + 16)
        ebc._cpk_inplace._put(d, 0, hsize, hdr, henc)
    return bytes(d)


def pack_map_cpk(
    out_cpk_path: str | Path,
    map_bin: bytes,
    chip_pngs: dict[str, bytes],
    map_text: bytes = DEFAULT_MAP_TEXT,
    map_teller: bytes = DEFAULT_MAP_TELLER,
    extra_files: dict[str, bytes] | None = None,
    template_cpk: str | Path | None = None,
) -> Path:
    """Pack map.bin, mapchip_*.png, map_text.txt, map_teller.txt into a genuine-template CriWare *00.cpk."""
    entries: dict[str, bytes] = {
        "map.bin": map_bin,
        "map_teller.txt": map_teller,
        "map_text.txt": map_text,
    }
    entries.update(chip_pngs)
    if extra_files:
        entries.update(extra_files)

    tpl_path = Path(template_cpk) if template_cpk is not None else _find_map_template_cpk(len(entries), ebc.DEFAULT_JP_PACK)
    orig = tpl_path.read_bytes()
    hdr, _, _ = ebc._cpk_inplace._table(orig, 0)
    toc, _, _ = ebc._cpk_inplace._table(orig, hdr.value(0, "TocOffset"))

    tpl_slots: list[tuple[str, str]] = []
    for r in range(toc.row_count):
        dn = toc.string_raw(r, "DirName").decode("cp932")
        fn = toc.string_raw(r, "FileName").decode("cp932")
        tpl_slots.append(((dn + "/" if dn else "") + fn, fn))

    replace_map: dict[str, bytes] = {}
    renames: dict[str, str] = {}
    used_slots: set[str] = set()
    slot_by_fn = {fn: full for full, fn in tpl_slots}
    unmatched: list[tuple[str, bytes]] = []
    for name, data in sorted(entries.items(), key=lambda kv: kv[0].upper()):
        if name in slot_by_fn:
            full = slot_by_fn[name]
            replace_map[full] = data
            used_slots.add(full)
        else:
            unmatched.append((name, data))

    free_slots = [(full, fn) for full, fn in tpl_slots if full not in used_slots]
    if len(unmatched) != len(free_slots):
        raise ValueError(f"Template {tpl_path.name} free slots ({len(free_slots)}) != unmatched ({len(unmatched)})")
    free_slots.sort(key=lambda item: (-len(item[1]), item[1].upper()))
    unmatched.sort(key=lambda item: (-len(item[0]), item[0].upper()))
    for (new_name, data), (slot_full, slot_fn) in zip(unmatched, free_slots):
        replace_map[slot_full] = data
        renames[slot_fn] = new_name

    patched = ebc._cpk_inplace.patch(orig, replace_map, encoding="cp932")
    renamed = _rename_map_toc_inplace(patched, renames)

    out_path = Path(out_cpk_path)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_bytes(renamed)
    ebc.fix_cpk_toc_sort(out_path)

    if not ebc.verify_cpk_toc_sorted(out_path):
        raise RuntimeError(f"Output map CPK failed Sorted=1 TOC check: {out_path}")
    check = _cpk.Cpk.load_bytes(out_path.read_bytes(), encoding="cp932")
    got = {e.filename: check.file_bytes(e.toc_index) for e in check.file_infos()}
    if set(got.keys()) != set(entries.keys()):
        raise RuntimeError(f"Output map CPK entry mismatch: got={set(got.keys())} expected={set(entries.keys())}")
    for k, v in entries.items():
        if got[k] != v:
            raise RuntimeError(f"Output map CPK payload mismatch on {k}")
    return out_path


# ---------------------------------------------------------------------------
# 4. Self-test / CLI verification
# ---------------------------------------------------------------------------

def verify_roundtrip(cpk_path: Path) -> None:
    pack = _cpk.Cpk.load_bytes(cpk_path.read_bytes(), encoding="cp932")
    orig = next(pack.file_bytes(e.toc_index) for e in pack.file_infos() if e.filename == "map.bin")
    doc = parse_map_bin(orig)
    rebuilt = compile_map_bin(doc)
    if rebuilt != orig:
        diff_pos = next((i for i, (a, b) in enumerate(zip(orig, rebuilt)) if a != b), min(len(orig), len(rebuilt)))
        raise AssertionError(
            f"Roundtrip mismatch on {cpk_path.name}: orig={len(orig)}B rebuilt={len(rebuilt)}B first_diff={diff_pos}"
        )
    print(
        f"[OK] Byte-exact roundtrip: {cpk_path.name} ({len(orig)} bytes, "
        f"ver={doc['version']}, chips={len(doc['chips'])}, submaps={len(doc['submaps'])})"
    )


if __name__ == "__main__":
    jp_pack = Path(r"D:\Downloads\ffbejpdata\ffbejpdata")
    targets = sys.argv[1:] or ["550410200.cpk", "550510600.cpk"]
    for t in targets:
        p = Path(t) if Path(t).is_file() else jp_pack / t
        verify_roundtrip(p)
