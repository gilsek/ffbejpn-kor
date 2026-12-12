import hashlib, io, json, os, plistlib, re, sys
from pathlib import Path
from PIL import Image

ROOT = Path(__file__).resolve().parents[1]
_vendor = ROOT / 'tools/vendor'
if not _vendor.is_dir() and (ROOT / '.git').is_file():
    _gd = (ROOT / '.git').read_text(encoding='utf-8').strip()
    if _gd.startswith('gitdir:'):
        _gpath = Path(_gd.split(':', 1)[1].strip())
        if not _gpath.is_absolute():
            _gpath = (ROOT / _gpath).resolve()
        if _gpath.parent.name == 'worktrees' and _gpath.parent.parent.name == '.git':
            _alt = _gpath.parents[2] / 'tools/vendor'
            if _alt.is_dir():
                _vendor = _alt
sys.path.insert(0, str(_vendor))
from cricodecs import cpk  # noqa: E402
sys.path.insert(0, str(ROOT / 'tools'))
import cpk_inplace  # noqa: E402

SRC = ROOT / 'build/out/jp_offline/dec/assets/cpk'
KO = ROOT / 'translations/ui-ko'
OUT = Path(os.environ['KO_UI_OUT']) if os.environ.get('KO_UI_OUT') else ROOT / 'build/out/ko_ui'
SPEED_BTN_ASSETS = ROOT / 'build/speed_btn_assets'
BATTLE_PLIST = 'image/battle/battle.plist'
BATTLE_PNG = 'image/battle/battle.png'
RELOAD_ICON_FRAMES = {
    'battle_com_reload_btn1.png': 'reload_icon_btn1_s1.png',
    'battle_com_reload_btn2.png': 'reload_icon_btn2_s1.png',
}
SPEED_FRAME_SOURCES = {
    'battle_com_speed_x1_btn1.png': 'speed_x1_btn1_s1.png',
    'battle_com_speed_x1_btn2.png': 'speed_x1_btn2_s1.png',
    'battle_com_speed_x2_btn1.png': 'speed_x2_btn1_s1.png',
    'battle_com_speed_x2_btn2.png': 'speed_x2_btn2_s1.png',
    'battle_com_speed_x4_btn1.png': 'speed_x4_btn1_s1.png',
    'battle_com_speed_x4_btn2.png': 'speed_x4_btn2_s1.png',
}
SPEED_FRAME_W = 82
SPEED_FRAME_H = 80
BATTLE_COMMON_LAYOUT = 'layout/battle/layout_battle_common.csv'
COMMA = '‚'
KEEP_JP = {
    'window_caption.png', 'window_section.png', 'window_line_under.png', 'element_bg.png', 'title_bg.png',
    'menu_option_border.png', 'bottomline.png', 'menu_line.png', 'line_silver.png', 'positionmark_bg.png',
    'gradation.png', 'common_rb_frame_eff.png', 'windowR_headlineBg.png',
    'commonR_btnH90_bg-navy-off.png', 'commonR_btnM_bg-navy-off.png', 'commonR_btnS_bg-navy-off.png',
    'commonR_btnSquare-on.png', 'commonR_btnSquare-M.png', 'commonR_btnSquare-L.png',
    'commonR_btnDiamondM-on.png', 'commonR_btnDiamondL-on.png',
}
BAD_STATES_KO = ['독', '암흑', '수면', '침묵', '마비', '혼란', '질병', '석화', '전투 불능']
PROTECTED_LABELS = KO / 'sprites/protected_labels.json'


def load_protected(pins_path=None):
    pins_path = PROTECTED_LABELS if pins_path is None else pins_path
    if not pins_path.exists():
        return {}
    return json.loads(pins_path.read_text(encoding='utf-8'))


def protected_keep_names(pins_path=None):
    return {name for name, spec in load_protected(pins_path).items()
            if isinstance(spec, dict) and spec.get('policy') == 'keep_original_frame'}


def check_protected_labels(label_dir, pins_path=None):
    for name, spec in load_protected(pins_path).items():
        expected = spec if isinstance(spec, str) else (spec or {}).get('label_sha256')
        if expected is None:
            continue
        path = label_dir / name
        actual = hashlib.sha256(path.read_bytes()).hexdigest()
        assert actual == expected, (
            f'보호 그림 sha256 불일치: {name}\n  기대 {expected}\n  실제 {actual}\n  파일 {path}')


def _protected_frame(cpk_path, plist_path, frame_name):
    c = cpk.Cpk.load_bytes(Path(cpk_path).read_bytes(), encoding='cp932')
    by = {i.full_path: i for i in c.file_infos()}
    pl = plistlib.loads(c.file_bytes(by[plist_path].toc_index))
    meta = pl['frames'][frame_name]
    tex = (pl.get('metadata') or {}).get('textureFileName') or Path(plist_path).with_suffix('.png').name
    png_path = (Path(plist_path).parent / tex).as_posix()
    atlas = Image.open(io.BytesIO(c.file_bytes(by[png_path].toc_index))).convert('RGBA')
    (x, y, w, h), rotated = frame_info(meta)
    im = atlas.crop((x, y, x + w, y + h))
    if rotated:
        im = im.rotate(90, expand=True)
    return im


def verify_protected_cpk_frames(src_dir, out_dir, pins_path=None):
    for name, spec in load_protected(pins_path).items():
        if not isinstance(spec, dict) or spec.get('policy') != 'keep_original_frame':
            continue
        cname = spec.get('cpk', 'resources')
        src = _protected_frame(Path(src_dir) / f'{cname}.cpk', spec['plist'], name)
        out = _protected_frame(Path(out_dir) / f'{cname}.cpk', spec['plist'], name)
        assert src.size == out.size, f'보호 프레임 크기 불일치: {name} {src.size} != {out.size}'
        assert src.tobytes() == out.tobytes(), f'보호 프레임이 원본과 다릅니다: {name} ({cname}.cpk)'
        if spec.get('pixels_sha256'):
            actual = hashlib.sha256(out.tobytes()).hexdigest()
            assert actual == spec['pixels_sha256'], (
                f'보호 프레임 픽셀 해시 불일치: {name}\n  기대 {spec["pixels_sha256"]}\n  실제 {actual}')


def keyed(path):
    rows = {}
    for line in path.read_text(encoding='utf-8-sig').splitlines():
        key, sep, value = line.partition(',')
        if sep and key:
            rows[key] = value
    return rows


def _ko_csv_row(key: str, val: str) -> str:
    body = val.rstrip(',')
    return key + ',' + body.replace(',', COMMA) + val[len(body):]


def korean_text(original: bytes, ko: dict, report, extra: dict = None):
    bom = original.startswith(b'\xef\xbb\xbf')
    text = original.decode('utf-8-sig')
    newline = '\r\n' if '\r\n' in text else '\n'
    out, replaced, kept, seen = [], 0, [], set()
    for line in text.split(newline):
        key, sep, _ = line.partition(',')
        if sep and key:
            seen.add(key)
        if sep and key in ko:
            out.append(_ko_csv_row(key, ko[key])); replaced += 1
        else:
            out.append(line)
            if sep and key:
                kept.append(key)
    appended = 0
    if extra:
        trailing_empty = bool(out and out[-1] == '')
        if trailing_empty:
            out.pop()
        for key, val in extra.items():
            if key not in seen:
                out.append(_ko_csv_row(key, val))
                seen.add(key)
                appended += 1
        if trailing_empty:
            out.append('')
    report['text_rows_replaced'] = replaced
    report['text_rows_appended'] = appended
    report['text_rows_kept_japanese'] = kept
    data = newline.join(out).encode('utf-8')
    return (b'\xef\xbb\xbf' + data) if bom else data


def parse_rect(text):
    n = [int(float(x)) for x in re.findall(r'-?\d+(?:\.\d+)?', text)]
    return n[0], n[1], n[2], n[3]


def frame_info(meta):
    if 'textureRect' in meta:
        return parse_rect(meta['textureRect']), bool(meta.get('textureRotated', False))
    if 'frame' in meta:
        return parse_rect(meta['frame']), bool(meta.get('rotated', False))
    return tuple(int(meta.get(k, 0)) for k in ('x', 'y', 'width', 'height')), False


def patch_battle_reload(atlas_bytes: bytes, plist_bytes: bytes):
    pl = plistlib.loads(plist_bytes)
    atlas = Image.open(io.BytesIO(atlas_bytes)).convert('RGBA')
    for frame, src_name in RELOAD_ICON_FRAMES.items():
        meta = pl['frames'][frame]
        (x, y, w, h), rotated = frame_info(meta)
        assert not rotated, frame
        icon = Image.open(SPEED_BTN_ASSETS / src_name).convert('RGBA')
        assert icon.size == (81, 80), f'{src_name}: {icon.size}'
        atlas.paste(Image.new('RGBA', (w, h), (0, 0, 0, 0)), (x, y))
        atlas.paste(icon, (x, y))
        meta['spriteSize'] = '{81,80}'
        meta['spriteSourceSize'] = '{81,80}'
        meta['textureRect'] = '{{%d,%d},{81,80}}' % (x, y)
    buf = io.BytesIO()
    atlas.save(buf, format='PNG')
    return buf.getvalue(), plistlib.dumps(pl, fmt=plistlib.FMT_XML, sort_keys=False)


def patch_battle_speed_frames(atlas_bytes: bytes, plist_bytes: bytes):
    pl = plistlib.loads(plist_bytes)
    atlas = Image.open(io.BytesIO(atlas_bytes)).convert('RGBA')
    frames = pl['frames']
    present = [name for name in SPEED_FRAME_SOURCES if name in frames]
    assert not present or len(present) == len(SPEED_FRAME_SOURCES), f'partial speed frames: {present}'
    if present:
        for name, src_name in SPEED_FRAME_SOURCES.items():
            meta = frames[name]
            (x, y, w, h), rotated = frame_info(meta)
            assert not rotated, name
            assert (w, h) == (SPEED_FRAME_W, SPEED_FRAME_H), f'{name}: {(w, h)}'
            icon = Image.open(SPEED_BTN_ASSETS / src_name).convert('RGBA')
            assert icon.size == (SPEED_FRAME_W, SPEED_FRAME_H), f'{src_name}: {icon.size}'
            atlas.paste(Image.new('RGBA', (w, h), (0, 0, 0, 0)), (x, y))
            atlas.paste(icon, (x, y))
    else:
        w, h = atlas.size
        grown = Image.new('RGBA', (w, h + SPEED_FRAME_H), (0, 0, 0, 0))
        grown.paste(atlas, (0, 0))
        template = dict(frames['battle_com_reload_btn1.png'])
        for index, (name, src_name) in enumerate(SPEED_FRAME_SOURCES.items()):
            icon = Image.open(SPEED_BTN_ASSETS / src_name).convert('RGBA')
            assert icon.size == (SPEED_FRAME_W, SPEED_FRAME_H), f'{src_name}: {icon.size}'
            x = index * SPEED_FRAME_W
            assert x + SPEED_FRAME_W <= w, name
            grown.paste(icon, (x, h))
            meta = dict(template)
            meta['aliases'] = []
            meta['spriteOffset'] = '{0,0}'
            meta['spriteSize'] = '{%d,%d}' % (SPEED_FRAME_W, SPEED_FRAME_H)
            meta['spriteSourceSize'] = '{%d,%d}' % (SPEED_FRAME_W, SPEED_FRAME_H)
            meta['textureRect'] = '{{%d,%d},{%d,%d}}' % (x, h, SPEED_FRAME_W, SPEED_FRAME_H)
            meta['textureRotated'] = False
            frames[name] = meta
        atlas = grown
        pl['metadata']['size'] = '{%d,%d}' % (w, h + SPEED_FRAME_H)
    buf = io.BytesIO()
    atlas.save(buf, format='PNG')
    return buf.getvalue(), plistlib.dumps(pl, fmt=plistlib.FMT_XML, sort_keys=False)


def check_battle_common_layout_cpk(path):
    c = cpk.Cpk.load_bytes(Path(path).read_bytes(), encoding='cp932')
    by = {i.full_path: i for i in c.file_infos()}
    assert BATTLE_COMMON_LAYOUT in by, f'missing {BATTLE_COMMON_LAYOUT} in {path}'
    text = c.file_bytes(by[BATTLE_COMMON_LAYOUT].toc_index).decode('utf-8-sig')
    assert '316,880,81,80,0,reset_btn,battle_com_reset_btn1.png,' in text, \
        f'stale reset_btn row in {path}; rerun apply_ko_ui.py'


def patch_atlas(atlas: Image.Image, frames: dict, sprites: dict, report_list):
    atlas = atlas.convert('RGBA')
    for name, path in sprites.items():
        (x, y, w, h), rotated = frame_info(frames[name])
        im = Image.open(path).convert('RGBA')
        if im.size != (w, h):
            report_list.append(f'{name}: resized {im.size} -> {(w, h)}')
            im = im.resize((w, h), Image.Resampling.LANCZOS)
        if rotated:
            im = im.rotate(-90, expand=True)
        atlas.paste(Image.new('RGBA', im.size, (0, 0, 0, 0)), (x, y))
        if path.parent.name == 'labels':
            atlas.paste(im, (x, y))
        else:
            atlas.paste(im, (x, y), im)
    return atlas


def main():
    ko = keyed(KO / 'text_ko_memorial.csv')
    extra_ko = keyed(KO / 'text_ko_extra.csv')
    ko.update(extra_ko)
    buff_ko = json.loads((KO / 'buff_desc_ko.json').read_text(encoding='utf-8'))
    extra = KO / 'buff_desc_extra_ko.json'
    if extra.exists():
        buff_ko.update({key: row['translation'] for key, row in json.loads(extra.read_text(encoding='utf-8')).items()})
    official = json.loads((KO / 'sprites/official_index.json').read_text(encoding='utf-8'))
    check_protected_labels(KO / 'sprites/labels')
    keep_frames = protected_keep_names()
    custom = sorted(p for p in (KO / 'sprites/custom').glob('*.png') if p.name not in keep_frames)
    labels = KO / 'sprites/labels_manifest.json'
    if labels.exists():
        for name, entry in json.loads(labels.read_text(encoding='utf-8')).items():
            if name in keep_frames:
                continue
            path = KO / 'sprites/labels' / name
            assert hashlib.sha256(path.read_bytes()).hexdigest() == entry['sha256'], name
            custom.append(path)
    OUT.mkdir(parents=True, exist_ok=True)
    report = {'sprites_patched': {}, 'sprites_missing': [], 'resized': []}

    cpks = {}
    for name in ('common', 'resources'):
        c = cpk.Cpk.load_bytes((SRC / f'{name}.cpk').read_bytes(), encoding='cp932')
        infos = list(c.file_infos())
        cpks[name] = (c, infos, {i.full_path: i for i in infos})

    plists = {}
    for cname, (c, infos, by_path) in cpks.items():
        for info in infos:
            if info.full_path.endswith('.plist'):
                try:
                    pl = plistlib.loads(c.file_bytes(info.toc_index))
                except Exception:
                    continue
                if isinstance(pl, dict) and isinstance(pl.get('frames'), dict):
                    plists[(cname, info.full_path)] = pl
    plan = {}
    for row in official:
        if row['sprite'] in KEEP_JP or row['sprite'] in keep_frames:
            continue
        hits = [k for k in plists if k[1] == row['plist'] and row['sprite'] in plists[k]['frames']]
        if not hits:
            report['sprites_missing'].append(row['plist'] + ':' + row['sprite']); continue
        for k in hits:
            plan.setdefault(k, {})[row['sprite']] = KO / row['file']
    for path in custom:
        hits = [k for k, pl in plists.items() if path.name in pl['frames']]
        if not hits:
            report['sprites_missing'].append('custom:' + path.name)
        for k in hits:
            plan.setdefault(k, {})[path.name] = path

    for cname, (c, infos, by_path) in cpks.items():
        replace = {}
        for (pc, plist_path), sprites in plan.items():
            if pc != cname:
                continue
            pl = plists[(pc, plist_path)]
            tex = (pl.get('metadata') or {}).get('textureFileName') or Path(plist_path).with_suffix('.png').name
            png_path = str(Path(plist_path).parent / tex).replace('\\', '/')
            if png_path not in by_path:
                report['sprites_missing'].append(f'{plist_path}: atlas {png_path} not found'); continue
            atlas = Image.open(io.BytesIO(c.file_bytes(by_path[png_path].toc_index)))
            new = patch_atlas(atlas, pl['frames'], sprites, report['resized'])
            buf = io.BytesIO(); new.save(buf, format='PNG')
            replace[png_path] = buf.getvalue()
            report['sprites_patched'][png_path] = len(sprites)
        if cname == 'resources' and os.environ.get('KO_UI_ONLY') not in ('text', 'sprites'):
            png_bytes = replace.get(BATTLE_PNG) or c.file_bytes(by_path[BATTLE_PNG].toc_index)
            new_png, new_plist = patch_battle_reload(
                png_bytes, c.file_bytes(by_path[BATTLE_PLIST].toc_index))
            new_png, new_plist = patch_battle_speed_frames(new_png, new_plist)
            replace[BATTLE_PNG] = new_png
            replace[BATTLE_PLIST] = new_plist
            report['battle_reload_icon'] = 'patched'
            report['battle_speed_frames'] = 'patched'
        if cname == 'common':
            for info in infos:
                if info.filename in ('text_ja.csv', 'text_en.csv'):
                    replace[info.full_path] = korean_text(c.file_bytes(info.toc_index), ko, report, extra_ko)
                elif info.filename == 'buff_desc.txt':
                    lines = c.file_bytes(info.toc_index).decode('utf-8-sig').splitlines()
                    ko_lines = [buff_ko.get(f'BUFF_DESC_{i}') or line for i, line in enumerate(lines)]
                    replace[info.full_path] = ('\r\n'.join(ko_lines) + '\r\n').encode('utf-8-sig')
                    report['buff_desc'] = f'{sum(1 for i in range(len(lines)) if f"BUFF_DESC_{i}" in buff_ko)}/{len(lines)}'
                elif info.filename == 'bad_state_desc.txt':
                    lines = c.file_bytes(info.toc_index).decode('utf-8-sig').splitlines()
                    if len(lines) == len(BAD_STATES_KO):
                        replace[info.full_path] = ('\r\n'.join(BAD_STATES_KO) + '\r\n').encode('utf-8-sig')
                        report['bad_state_desc'] = 'replaced'
                    else:
                        report['bad_state_desc'] = f'kept ({len(lines)} lines, expected {len(BAD_STATES_KO)})'
        only = os.environ.get('KO_UI_ONLY')
        if only == 'repack':
            replace = {}
        elif only == 'text':
            replace = {k: v for k, v in replace.items() if not k.endswith('.png')}
        elif only == 'sprites':
            replace = {k: v for k, v in replace.items() if k.endswith('.png')}
        new_bytes = cpk_inplace.patch((SRC / f'{cname}.cpk').read_bytes(),
                                      {k.replace(chr(92), '/'): v for k, v in replace.items()})
        out = OUT / f'{cname}.cpk'
        out.write_bytes(new_bytes)
        print(cname, '->', out, out.stat().st_size, 'bytes;', len(replace), 'files replaced')

    layout_src = SRC / 'layout.cpk'
    if layout_src.is_file():
        layout_raw = layout_src.read_bytes()
        layout_cpk = cpk.Cpk.load_bytes(layout_raw, encoding='cp932')
        layout_by = {i.full_path: i for i in layout_cpk.file_infos()}
        dl_rel = 'layout/download/layout_download_common.csv'
        store_rel = 'layout/town/layout_town_store_item_list.csv'
        assert dl_rel in layout_by, f'missing {dl_rel} in {layout_src}'
        assert store_rel in layout_by, f'missing {store_rel} in {layout_src}'
        layout_replace = {
            dl_rel: patch_download_layout(layout_cpk.file_bytes(layout_by[dl_rel].toc_index)),
            store_rel: patch_store_item_layout(layout_cpk.file_bytes(layout_by[store_rel].toc_index)),
        }
        for rel in GACHA_PAY_ROLE_LAYOUTS:
            assert rel in layout_by, f'missing {rel} in {layout_src}'
            layout_replace[rel] = patch_gacha_pay_role_layout(
                layout_cpk.file_bytes(layout_by[rel].toc_index), rel)
        for rel in SHOP_TOP_BTN_LAYOUTS:
            assert rel in layout_by, f'missing {rel} in {layout_src}'
            layout_replace[rel] = patch_shop_top_btn_layout(
                layout_cpk.file_bytes(layout_by[rel].toc_index), rel)
        assert BATTLE_COMMON_LAYOUT in layout_by, f'missing {BATTLE_COMMON_LAYOUT} in {layout_src}'
        layout_replace[BATTLE_COMMON_LAYOUT] = patch_battle_common_layout(
            layout_cpk.file_bytes(layout_by[BATTLE_COMMON_LAYOUT].toc_index))
        new_layout = cpk_inplace.patch(layout_raw, layout_replace)
        layout_out = OUT / 'layout.cpk'
        layout_out.write_bytes(new_layout)
        report['download_layout'] = 'patched'
        report['store_item_layout'] = 'patched'
        report['gacha_pay_role_layout'] = 'patched'
        report['shop_top_btn_layout'] = 'patched'
        report['battle_common_layout'] = 'patched'
        print('layout ->', layout_out, layout_out.stat().st_size,
              f'bytes; {len(layout_replace)} files replaced')

    ss_src = SRC / 'spritestudio.cpk'
    ss_patches = {
        'spritestudio/explore_bonus_animation/explore_bonus_animation.png': 'explore_bonus_animation.png',
        'spritestudio/explore_result_animation/explore_result_animation2.png': 'explore_result_animation2.png',
        'spritestudio/home_animation/home_animation.png': 'home_animation.png',
        'spritestudio/map_townname/map_townname.png': 'map_townname.png',
        'spritestudio/partystrage_animation/partystrage_animation.png': 'partystrage_animation.png',
        'spritestudio/unit_animation/unit_animation.png': 'unit_animation.png',
    }
    ss_replace = {
        rel: (KO / 'sprites/spritestudio' / local_name).read_bytes()
        for rel, local_name in ss_patches.items()
        if (KO / 'sprites/spritestudio' / local_name).is_file()
    }
    if ss_src.is_file() and ss_replace:
        ss_raw = ss_src.read_bytes()
        new_ss = cpk_inplace.patch(ss_raw, ss_replace)
        ss_out = OUT / 'spritestudio.cpk'
        ss_out.write_bytes(new_ss)
        report['spritestudio_patched'] = len(ss_replace)
        print('spritestudio ->', ss_out, ss_out.stat().st_size, 'bytes;', len(ss_replace), 'files replaced')

    (OUT / 'report.json').write_text(json.dumps(report, ensure_ascii=False, indent=1), encoding='utf-8')
    verify_protected_cpk_frames(SRC, OUT)
    print('text rows replaced', report.get('text_rows_replaced'), '(kept JP:', len(report.get('text_rows_kept_japanese', [])), ')',
          'buff', report.get('buff_desc'), 'bad_state', report.get('bad_state_desc'),
          'sprites', sum(report['sprites_patched'].values()), 'in', len(report['sprites_patched']), 'atlases;',
          'missing', len(report['sprites_missing']), 'resized', len(report['resized']))


def patch_download_layout(raw: bytes) -> bytes:
    bom = b'\xef\xbb\xbf' if raw.startswith(b'\xef\xbb\xbf') else b''
    text = raw[len(bom):].decode('utf-8')
    old1 = '67,998,530,30,20,download_label_01,,'
    new1 = '111,998,600,30,20,download_label_01,,'
    old2 = '85,1034,490,30,20,download_label_02,,'
    new2 = '111,1036,600,30,20,download_label_02,,'
    assert old1 in text, f'missing {old1!r} in layout_download_common.csv'
    assert old2 in text, f'missing {old2!r} in layout_download_common.csv'
    text = text.replace(old1, new1, 1).replace(old2, new2, 1)
    return bom + text.encode('utf-8')


def patch_battle_common_layout(raw: bytes) -> bytes:
    bom = b'\xef\xbb\xbf' if raw.startswith(b'\xef\xbb\xbf') else b''
    text = raw[len(bom):].decode('utf-8')
    old = '313,880,164,80,0,reset_btn,battle_com_reset_btn1.png,'
    new = '316,880,81,80,0,reset_btn,battle_com_reset_btn1.png,'
    assert text.count(old) == 1, f'reset_btn row count != 1 in {BATTLE_COMMON_LAYOUT}'
    text = text.replace(old, new, 1)
    return bom + text.encode('utf-8')


def patch_store_item_layout(raw: bytes) -> bytes:
    bom = b'\xef\xbb\xbf' if raw.startswith(b'\xef\xbb\xbf') else b''
    text = raw[len(bom):].decode('utf-8')
    old = '128,99,162,20,18,town_store_item_list_name,,'
    new = '128,99,200,20,18,town_store_item_list_name,,'
    assert old in text, f'missing {old!r} in layout_town_store_item_list.csv'
    text = text.replace(old, new, 1)
    return bom + text.encode('utf-8')


GACHA_PAY_ROLE_LAYOUTS = (
    'layout/gacha/layout_gachaPayDetail_640x960.csv',
    'layout/gacha/layout_gachaPayDetail_640x1024.csv',
    'layout/gacha/layout_gachaPayDetail_640x1136.csv',
)
_GACHA_PAY_ROLE_X = {'1': ('265', '260'), '2': ('305', '300'), '3': ('345', '340')}
_GACHA_PAY_ROLE_RE = re.compile(
    r'^(?P<x>\d+),(?P<rest>\d+,40,22,0,gacha_pay_unit_role_(?P<idx>[123]),payDetail/unit_type_patk\.png,)$'
)


def patch_gacha_pay_role_layout(raw: bytes, rel: str = '') -> bytes:
    bom = b'\xef\xbb\xbf' if raw.startswith(b'\xef\xbb\xbf') else b''
    text = raw[len(bom):].decode('utf-8')
    newline = '\r\n' if '\r\n' in text else '\n'
    seen = set()
    out_lines = []
    for line in text.split(newline):
        m = _GACHA_PAY_ROLE_RE.match(line)
        if m:
            idx, x, rest = m.group('idx'), m.group('x'), m.group('rest')
            old_x, new_x = _GACHA_PAY_ROLE_X[idx]
            assert idx not in seen, f'duplicate gacha_pay_unit_role_{idx} in {rel}'
            assert x in (old_x, new_x), f'unexpected X={x} for gacha_pay_unit_role_{idx} in {rel}'
            seen.add(idx)
            out_lines.append(f'{new_x},{rest}')
        else:
            out_lines.append(line)
    assert seen == {'1', '2', '3'}, f'missing gacha_pay_unit_role slots ({seen}) in {rel}'
    patched = bom + newline.join(out_lines).encode('utf-8')
    assert len(patched) == len(raw), f'CSV byte size changed in {rel}: {len(raw)} -> {len(patched)}'
    return patched


SHOP_TOP_BTN_LAYOUTS = (
    'layout/shop/layout_shopTop_btn_640x960.csv',
    'layout/shop/layout_shopTop_btn_640x1024.csv',
    'layout/shop/layout_shopTop_btn_640x1136.csv',
)
_SHOP_TOP_LBL_RE = re.compile(
    r'^(?:43|35|26),(?P<y>\d+),(?:144|170|188),(?P<h>32|20),20,btn_shop1_label,,$'
)


def patch_shop_top_btn_layout(raw: bytes, rel: str = '') -> bytes:
    bom = b'\xef\xbb\xbf' if raw.startswith(b'\xef\xbb\xbf') else b''
    text = raw[len(bom):].decode('utf-8')
    newline = '\r\n' if '\r\n' in text else '\n'
    hits = 0
    out_lines = []
    for line in text.split(newline):
        m = _SHOP_TOP_LBL_RE.match(line)
        if m:
            hits += 1
            out_lines.append(f'26,{m.group("y")},188,{m.group("h")},20,btn_shop1_label,,')
        else:
            out_lines.append(line)
    assert hits == 2, f'expected 2 btn_shop1_label rows in {rel}, got {hits}'
    patched = bom + newline.join(out_lines).encode('utf-8')
    assert len(patched) == len(raw), f'CSV byte size changed in {rel}: {len(raw)} -> {len(patched)}'
    return patched


if __name__ == '__main__':
    main()
