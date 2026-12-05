"""Korean UI: rebuild the JP APK's assets/cpk/common.cpk and resources.cpk with Korean text and sprites.

Port of the Memorial Edition script (ffbe_offline_modfix/scratch/deploy_full_korean_ui.py), which patched the
same JP client CPKs. Inputs (translations/ui-ko/):
  text_ko_memorial.csv  Memorial Korean text_ja.csv (keyed rows; 2,358 of the 2,372 JP 11.0.0 keys)
  text_ko_extra.csv     JP 11.0.0 keys the Memorial file lacks (translated here)
  buff_desc_ko.json     BUFF_DESC_<line> -> Korean (buff_desc.txt lines)
  sprites/official/     official Korean UI sprites + official_index.json (sprite, plist path)
  sprites/custom/       Memorial hand-made Korean sprites (placed wherever a plist has a frame of that name)
Output: build/out/ko_ui/{common,resources}.cpk (+ report.json); jp_offline_build.py copies them into the APK.
libgame.so is not touched (the Memorial script's libgame string patches are not ported).

usage: python -I build/apply_ko_ui.py
"""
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
OUT = ROOT / 'build/out/ko_ui'
COMMA = '‚'
# Official Korean art for these has no text but is much fainter than the JP 11.0.0 art (alpha 0.8 -> 0.4, or ~0),
# which made the dialog/window panels (560px wide caption/section/line_under) and list bars disappear. Keep the JP originals.
KEEP_JP = {
    'window_caption.png', 'window_section.png', 'window_line_under.png', 'element_bg.png', 'title_bg.png',
    'menu_option_border.png', 'bottomline.png', 'menu_line.png', 'line_silver.png', 'positionmark_bg.png',
    'gradation.png', 'common_rb_frame_eff.png', 'windowR_headlineBg.png',
    'commonR_btnH90_bg-navy-off.png', 'commonR_btnM_bg-navy-off.png', 'commonR_btnS_bg-navy-off.png',
    'commonR_btnSquare-on.png', 'commonR_btnSquare-M.png', 'commonR_btnSquare-L.png',
    'commonR_btnDiamondM-on.png', 'commonR_btnDiamondL-on.png',
}
BAD_STATES_KO = ['독', '암흑', '수면', '침묵', '마비', '혼란', '질병', '석화', '전투 불능']
# 그림 자체가 핵심인 라벨(예: 소환진 무늬가 있는 runningevent_magiccircle)은 배치 스크립트가 덮으면 안 된다.
# protected_labels.json의 sha256과 실제 파일이 다르면 빌드를 중단한다.
PROTECTED_LABELS = KO / 'sprites/protected_labels.json'


def load_protected(pins_path=None):
    pins_path = PROTECTED_LABELS if pins_path is None else pins_path
    if not pins_path.exists():
        return {}
    return json.loads(pins_path.read_text(encoding='utf-8'))


def protected_keep_names(pins_path=None):
    """한국어 교체 대상에서 제외해 JP 원본 프레임을 그대로 두는 이름.

    라벨 매니페스트에 다시 항목이 생겨도 적용 단계에서 걸러내므로 '까지' 텍스트가 다시 렌더되지 않는다.
    """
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
    """keep_original_frame 항목: 최종 CPK의 프레임이 원본 CPK의 같은 프레임과 픽셀 단위로 같아야 한다."""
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
    # the client splits rows on every ASCII comma: keep only the row-terminating ones, use U+201A inside the text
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


def patch_atlas(atlas: Image.Image, frames: dict, sprites: dict, report_list):
    atlas = atlas.convert('RGBA')
    for name, path in sprites.items():
        (x, y, w, h), rotated = frame_info(frames[name])
        im = Image.open(path).convert('RGBA')
        if im.size != (w, h):
            report_list.append(f'{name}: resized {im.size} -> {(w, h)}')
            im = im.resize((w, h), Image.Resampling.LANCZOS)
        if rotated:  # cocos2d-x/TexturePacker store rotated frames turned 90 degrees clockwise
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
    keep_frames = protected_keep_names()  # 원본을 그대로 두는 프레임은 어떤 목록에 있어도 붙이지 않는다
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

    # Sprite plan: (cpk, plist full path) -> {frame name: image path}
    plists = {}  # (cpk, plist path) -> frames dict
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
        # debug bisect: KO_UI_ONLY=repack (no changes) | text (text files only) | sprites (atlases only)
        only = os.environ.get('KO_UI_ONLY')
        if only == 'repack':
            replace = {}
        elif only == 'text':
            replace = {k: v for k, v in replace.items() if not k.endswith('.png')}
        elif only == 'sprites':
            replace = {k: v for k, v in replace.items() if k.endswith('.png')}
        # patch in place: a cpk.create() rebuild renumbers file IDs and drops the GTOC group list, which made
        # every dialog/window panel disappear in game (2026-11-09). tools/cpk_inplace.py keeps the original layout.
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
        new_layout = cpk_inplace.patch(layout_raw, layout_replace)
        layout_out = OUT / 'layout.cpk'
        layout_out.write_bytes(new_layout)
        report['download_layout'] = 'patched'
        report['store_item_layout'] = 'patched'
        report['gacha_pay_role_layout'] = 'patched'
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
    """Widen download_label_01/02 in layout_download_common.csv so 28-char Korean lines fit on one line each."""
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


def patch_store_item_layout(raw: bytes) -> bytes:
    """Widen town_store_item_list_name in layout_town_store_item_list.csv (162 -> 236px)."""
    bom = b'\xef\xbb\xbf' if raw.startswith(b'\xef\xbb\xbf') else b''
    text = raw[len(bom):].decode('utf-8')
    old = '128,99,162,20,18,town_store_item_list_name,,'
    new = '128,99,236,20,18,town_store_item_list_name,,'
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
    """Shift gacha_pay_unit_role_1..3 X by -5pt (265/305/345 -> 260/300/340) to center on x=320.0pt."""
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


if __name__ == '__main__':
    main()
