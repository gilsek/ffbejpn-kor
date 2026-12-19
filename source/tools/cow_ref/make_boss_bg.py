#!/usr/bin/env python3

from __future__ import annotations

import argparse
import io
import json
import re
import sys
from pathlib import Path

from PIL import Image, ImageChops

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / 'build'))
import port_gl_units as pgu  

COW_DOC = ROOT / 'build/engine_overlay/gl_cow_rewards.json'
PACK_CANDIDATES = (
    ROOT / 'build/out/v021_gl_events/assets_pack/flat',
    ROOT.parent / 'feat-v0.2.0-gl-port-57052c4c5975744a/build/out/v021_gl_events/assets_pack/flat',
)
BG_MST_CANDIDATES = (
    ROOT / 'build/out/jp_offline/engine/static/mst_decoded/F_BATTLE_BG_MST.ndjson.global',
    Path.home() / 'Documents/Projects/exvius-offline-ko/build/out/jp_offline/engine/static/mst_decoded/'
                  'F_BATTLE_BG_MST.ndjson.global',
)
OUT_DIR = ROOT / 'build/out/cow_ref/res/image/ui/tfa_boss'

W, H = 640, 258
BG_ZOOM = 1.3        
CROP_TOP = 0.40      
FEET = (390, 285)    
TARGET_H = 250
SCALE_RANGE = (1.0, 2.0)


def first(paths):
    for p in paths:
        if p.exists():
            return p
    raise SystemExit('none of these exist: ' + ', '.join(str(p) for p in paths))


def cpk_files(path, pattern):
    rx = re.compile(pattern)
    _, members, _ = pgu.read_cpk(path.read_bytes(), want=lambda name, _d: bool(rx.search(name)))
    out = {}
    for m in members:
        body = m['body']
        if m['extract_size'] != m['file_size']:
            body = pgu.crilayla_decompress(body)
        out[m['name']] = body
    return out


def render_frame(sheet: Image.Image, cgg_line: str) -> tuple[Image.Image, Image.Image, tuple[int, int]]:
    
    v = [int(t) for t in cgg_line.strip().rstrip(',').split(',') if t.strip() != '']
    n = v[1]
    parts = [v[2 + i * 11: 2 + (i + 1) * 11] for i in range(n)]
    minx = min(p[0] for p in parts)
    miny = min(p[1] for p in parts)
    maxx = max(p[0] + p[8] for p in parts)
    maxy = max(p[1] + p[9] for p in parts)
    size = (maxx - minx, maxy - miny)
    normal = Image.new('RGBA', size, (0, 0, 0, 0))
    add = Image.new('RGBA', size, (0, 0, 0, 0))
    for x, y, flip, blend, opacity, rotate, sx, sy, w, h, _page in reversed(parts):
        piece = sheet.crop((sx, sy, sx + w, sy + h))
        if flip in (1, 3):
            piece = piece.transpose(Image.FLIP_LEFT_RIGHT)
        if flip in (2, 3):
            piece = piece.transpose(Image.FLIP_TOP_BOTTOM)
        if rotate:
            piece = piece.rotate(-rotate, expand=False)
        if opacity < 100:
            a = piece.getchannel('A').point(lambda px, o=opacity: px * o // 100)
            piece.putalpha(a)
        (add if blend == 1 else normal).alpha_composite(piece, (x - minx, y - miny))
    return normal, add, (-minx, -miny)


def add_layer(base: Image.Image, layer: Image.Image, at: tuple[int, int]) -> None:
    full = Image.new('RGBA', base.size, (0, 0, 0, 0))
    full.paste(layer, at)
    r, g, b, a = full.split()
    lit = Image.merge('RGB', [ImageChops.multiply(c, a) for c in (r, g, b)])
    rgb = ImageChops.add(base.convert('RGB'), lit)
    base.paste(Image.merge('RGBA', (*rgb.split(), base.getchannel('A'))))


def make(season: dict, bg_files: dict, mon_files: dict, bg_names: dict) -> Image.Image:
    bg_id = str(season['tiers'][0]['battle_bg_id'])
    bg = Image.open(io.BytesIO(bg_files[bg_names[bg_id]])).convert('RGB')
    s = W * BG_ZOOM / bg.width
    bg = bg.resize((round(bg.width * s), round(bg.height * s)), Image.LANCZOS)
    top = round(bg.height * CROP_TOP)
    left = (bg.width - W) // 2
    out = bg.crop((left, top, left + W, top + H)).convert('RGBA')

    sp = str(season['form1_sprite'])
    sheet = Image.open(io.BytesIO(mon_files[f'monster_anime_{sp}.png'])).convert('RGBA')
    from fix_cow_cgg_anchors import normalize_cgg_bytes
    cgg_raw, _ = normalize_cgg_bytes(sp, mon_files[f'monster_cgg_{sp}.csv'])
    cgg = cgg_raw.decode('ascii').splitlines()
    idle = mon_files.get(f'monster_idle_cgs_{sp}.csv', b'0,0,0,1,').decode('ascii').splitlines()
    f, ox, oy = (int(t) for t in idle[0].split(',')[:3])
    frame, glow, (fx, fy) = render_frame(sheet, cgg[f])
    box = frame.getchannel('A').getbbox() or (0, 0, frame.width, frame.height)
    scale = min(max(TARGET_H / (box[3] - box[1]), SCALE_RANGE[0]), SCALE_RANGE[1])
    size = (round(frame.width * scale), round(frame.height * scale))
    frame, glow = frame.resize(size, Image.NEAREST), glow.resize(size, Image.NEAREST)
    at = (FEET[0] - round(fx * scale) + ox, FEET[1] - round(fy * scale) + oy)
    out.alpha_composite(frame, at)
    add_layer(out, glow, at)
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--seasons', default='', help='comma-separated served area ids (default: all with a sprite)')
    ap.add_argument('--out', type=Path, default=OUT_DIR)
    a = ap.parse_args()
    doc = json.loads(COW_DOC.read_text(encoding='utf-8'))
    seasons = doc['seasons']
    want = [s for s in a.seasons.split(',') if s] or [k for k, v in seasons.items() if v.get('form1_sprite')]
    pack = first(PACK_CANDIDATES)
    bg_names = {}
    for line in first(BG_MST_CANDIDATES).read_text(encoding='utf-8').splitlines():
        if line.strip():
            r = json.loads(line)
            bg_names[str(r['DYTx1Is3'])] = str(r['IS4s7uYk'])
    need_bg = {bg_names[str(seasons[k]['tiers'][0]['battle_bg_id'])] for k in want}
    need_sp = {str(seasons[k]['form1_sprite']) for k in want}
    bg_files = cpk_files(pack / 'battleBg_gl.cpk', '^(' + '|'.join(map(re.escape, need_bg)) + ')$')
    mon_files = cpk_files(pack / 'monster_gl.cpk', '_(' + '|'.join(need_sp) + r')\.(png|csv)$')
    a.out.mkdir(parents=True, exist_ok=True)
    for k in want:
        img = make(seasons[k], bg_files, mon_files, bg_names)
        p = a.out / f'tfa_boss_bg_{k}.png'
        img.convert('RGB').save(p, optimize=True)
        print(p.relative_to(ROOT) if p.is_relative_to(ROOT) else p)


if __name__ == '__main__':
    main()
