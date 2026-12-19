#!/usr/bin/env python3
"""Normalize misaligned Form-1 monster CGG anchors for CoW outlier bosses.

Full opaque-pixel audit across all 35 Clash of Wills bosses in monster_gl.cpk
found 3 Form-1 sprites whose CGG origin (0, 0) was off-center compared to their
own Form-2 sprite and the other 32 CoW bosses (vis_cx in [-7.5, +5.0]):

  - 900000058 (S09 / 9503 Aldhibah Form 1): vis_cx=+54.0, vis_feet=-12
      (Form 2 900000059 is centered: cx=+5, feet=+19) -> shift dx=-54, dy=+18
  - 900000094 (S19 / 9513 Hei'er Form 1):   vis_cx=-22.0, vis_feet=+12
      (Form 2 900000095 is centered: cx=-1)           -> shift dx=+22, dy=0
  - 900000129 (S33 / 9527 Thalassa Form 1): vis_cx=+26.5, vis_feet=+18
      (measured opaque vis_cx=+26.5 vs Form 2 centered) -> shift dx=-27, dy=0

Fixing the CGG origin fixes Battle body/debuff-icon alignment, Form-1 -> Form-2
evolution continuity, and Screen-1 banners (via make_boss_bg.py) at the root.
"""
from __future__ import annotations

import argparse
import io
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
if str(ROOT / "build") not in sys.path:
    sys.path.insert(0, str(ROOT / "build"))
if str(ROOT / "tools" / "cow_ref") not in sys.path:
    sys.path.insert(0, str(ROOT / "tools" / "cow_ref"))

import port_gl_units as pgu

# gid -> (orig_f0_dx, orig_f0_dy, shift_dx, shift_dy, served_area_id)
# Guarded by exact original frame-0 (dx, dy) so normalization is strictly idempotent.
CGG_ANCHOR_FIXES: dict[str, tuple[int, int, int, int, str]] = {
    "900000058": (-41, -195, -54, +18, "9503"),
    "900000094": (-118, -232, +22, 0, "9513"),
    "900000129": (-64, -130, -27, 0, "9527"),
}


def normalize_cgg_text(gid: str, text: str) -> tuple[str, bool]:
    """Shift all part (dx, dy) pairs in a monster_cgg CSV if still at original anchor."""
    spec = CGG_ANCHOR_FIXES.get(str(gid))
    if not spec:
        return text, False
    orig_dx, orig_dy, shift_dx, shift_dy, _area = spec
    lines = text.splitlines(keepends=True)
    first_nonempty = next((ln for ln in lines if ln.strip()), "")
    if not first_nonempty:
        return text, False
    toks0 = first_nonempty.strip().rstrip(",").split(",")
    if len(toks0) < 4:
        return text, False
    cur_dx, cur_dy = int(toks0[2]), int(toks0[3])
    if (cur_dx, cur_dy) == (orig_dx + shift_dx, orig_dy + shift_dy):
        return text, False  # already normalized
    if (cur_dx, cur_dy) != (orig_dx, orig_dy):
        raise ValueError(
            f"monster_cgg_{gid}.csv unexpected f0 anchor ({cur_dx},{cur_dy}); "
            f"expected ({orig_dx},{orig_dy}) or ({orig_dx+shift_dx},{orig_dy+shift_dy})"
        )

    out_lines: list[str] = []
    for ln in lines:
        if not ln.strip():
            out_lines.append(ln)
            continue
        eol = "\r\n" if ln.endswith("\r\n") else ("\n" if ln.endswith("\n") else "")
        body = ln[:-len(eol)] if eol else ln
        trailing_comma = body.endswith(",")
        parts = body[:-1].split(",") if trailing_comma else body.split(",")
        n_parts = int(parts[1])
        for pi in range(n_parts):
            k = 2 + pi * 11
            if k + 1 < len(parts):
                parts[k] = str(int(parts[k]) + shift_dx)
                parts[k + 1] = str(int(parts[k + 1]) + shift_dy)
        rebuilt = ",".join(parts) + ("," if trailing_comma else "") + eol
        out_lines.append(rebuilt)
    return "".join(out_lines), True


def normalize_cgg_bytes(gid: str, raw: bytes) -> tuple[bytes, bool]:
    """Decompress CRILAYLA if needed and normalize monster_cgg_<gid>.csv bytes."""
    body = pgu.crilayla_decompress(raw) if raw[:8] == b"CRILAYLA" else raw
    text = body.decode("ascii")
    new_text, changed = normalize_cgg_text(gid, text)
    if not changed:
        return raw, False
    return new_text.encode("ascii"), True


def patch_cpk_cggs(cpk_path: Path, out_path: Path | None = None,
                   extra_replacements: dict[tuple[str, str], bytes] | None = None) -> list[str]:
    """Patch outlier monster_cgg CSVs (and optional extra files) in a CPK cleanly."""
    _hdr, members, _base = pgu.read_cpk(cpk_path.read_bytes())
    target_names = {f"monster_cgg_{gid}.csv": gid for gid in CGG_ANCHOR_FIXES}
    extras = dict(extra_replacements or {})
    rebuilt: list[tuple[str, str, bytes, int]] = []
    changed_names: list[str] = []
    seen_extras: set[tuple[str, str]] = set()
    for m in members:
        d, n, b, es = m["dir"], m["name"], m["body"], m["extract_size"]
        if (d, n) in extras:
            nb = extras[(d, n)]
            rebuilt.append((d, n, nb, len(nb)))
            changed_names.append(f"{d}/{n}" if d else n)
            seen_extras.add((d, n))
        elif n in target_names:
            gid = target_names[n]
            nb, ch = normalize_cgg_bytes(gid, b)
            if ch:
                rebuilt.append((d, n, nb, len(nb)))
                changed_names.append(f"{d}/{n}" if d else n)
            else:
                rebuilt.append((d, n, b, es))
        else:
            rebuilt.append((d, n, b, es))
    for (d, n), nb in extras.items():
        if (d, n) not in seen_extras:
            rebuilt.append((d, n, nb, len(nb)))
            changed_names.append(f"{d}/{n}" if d else n)
    dest = out_path or cpk_path
    dest.write_bytes(pgu.build_cpk(rebuilt))
    return changed_names


def regenerate_outlier_banners(monster_gl_cpk: Path, battle_bg_cpk: Path,
                               preview_dir: Path | None = None) -> dict[tuple[str, str], bytes]:
    """Regenerate Screen 1 tfa_boss_bg_<area>.png for the 3 normalized outlier seasons."""
    import make_boss_bg as mbb

    doc = json.loads(mbb.COW_DOC.read_text(encoding="utf-8"))
    seasons = doc["seasons"]
    areas = sorted({spec[4] for spec in CGG_ANCHOR_FIXES.values()})
    bg_names: dict[str, str] = {}
    for line in mbb.first(mbb.BG_MST_CANDIDATES).read_text(encoding="utf-8").splitlines():
        if line.strip():
            r = json.loads(line)
            bg_names[str(r["DYTx1Is3"])] = str(r["IS4s7uYk"])
    need_bg = {bg_names[str(seasons[a]["tiers"][0]["battle_bg_id"])] for a in areas}
    need_sp = {str(seasons[a]["form1_sprite"]) for a in areas}
    bg_files = mbb.cpk_files(battle_bg_cpk, "^(" + "|".join(map(__import__("re").escape, need_bg)) + ")$")
    mon_files = mbb.cpk_files(monster_gl_cpk, "_(" + "|".join(need_sp) + r")\.(png|csv)$")
    out: dict[tuple[str, str], bytes] = {}
    if preview_dir:
        preview_dir.mkdir(parents=True, exist_ok=True)
    for area in areas:
        img = mbb.make(seasons[area], bg_files, mon_files, bg_names).convert("RGB")
        buf = io.BytesIO()
        img.save(buf, format="PNG", optimize=True)
        raw = buf.getvalue()
        fname = f"tfa_boss_bg_{area}.png"
        out[("image/ui/tfa_boss", fname)] = raw
        if preview_dir:
            (preview_dir / fname).write_bytes(raw)
    return out


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--monster-gl", type=Path, required=True)
    ap.add_argument("--battle-bg", type=Path, required=True)
    ap.add_argument("--tfa-cow", type=Path, required=True)
    ap.add_argument("--out-monster-gl", type=Path, default=None)
    ap.add_argument("--out-tfa-cow", type=Path, default=None)
    ap.add_argument("--preview-dir", type=Path, default=None)
    args = ap.parse_args()

    out_mgl = args.out_monster_gl or args.monster_gl
    mgl_changed = patch_cpk_cggs(args.monster_gl, out_mgl)
    print("monster_gl.cpk patched:", mgl_changed, "->", out_mgl)

    banners = regenerate_outlier_banners(out_mgl, args.battle_bg, args.preview_dir)
    out_tfa = args.out_tfa_cow or args.tfa_cow
    tfa_changed = patch_cpk_cggs(args.tfa_cow, out_tfa, extra_replacements=banners)
    print("tfa_cow.cpk patched:", tfa_changed, "->", out_tfa)


if __name__ == "__main__":
    main()
