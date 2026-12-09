"""차원의 틈(GateScene) area 타일 배너에 잠금 스프라이트를 미리 합성한다.

입력
  * build/engine_overlay/jp_event_groups.json   `locked` 목록(타일은 보이지만 잠긴 area)
  * build/engine_overlay/jp_event_art.json      by_area(타일 배너 이름) / art(배너 파일)
  * build/engine_overlay/jp_banner_art.json     기기 훅이 읽는 같은 표(경로 병합)
  * build/out/jp_offline/engine/static/client/files/ko/vortex_banner/
                                                art.path 가 가리키는 실제 표시 PNG
  * build/out/vortex_season/cpk_dump/raw/       path 가 없는 배너의 일판 CPK 원본
  * build/out/sprite_work/in/spd_bn_lock_mask.png, spd_bn_lock_nomask.png

출력
  * build/engine_overlay/banner_ko/<기기 파일명>.png
        타일이 실제로 읽는 파일명 그대로의 잠금 합성본. jp_offline_build.py 가
        기동 시 <root>/data/static/client/files/ko/vortex_banner/ 로 복사한다.
  * build/engine_overlay/banner_ko_ui/<배너 이름>.png
        ui_ko 이름 키 훅이 먼저 가로채는 배너(ui_ko/index.txt)는 팩 그림에 잠금을 합성해
        기동 시 <root>/ui_ko/ 로 복사한다.
  * jp_event_art.json / jp_banner_art.json 의 art 항목에 path 추가(path 가 없던 배너만)

`--check` 는 커밋된 banner_ko/banner_ko_ui 결과가 지금 입력과 같은지 비교만 한다.

usage: python -I -X utf8 build/make_locked_banners.py [--check]
"""
import argparse
import io
import json
import sys
import zipfile
from pathlib import Path

from PIL import Image

ROOT = Path(__file__).resolve().parents[1]
OVERLAY = ROOT / 'build/engine_overlay'
GROUPS = OVERLAY / 'jp_event_groups.json'
EVENT_ART = OVERLAY / 'jp_event_art.json'
BANNER_ART = OVERLAY / 'jp_banner_art.json'
OUT = OVERLAY / 'banner_ko'
UI_OUT = OVERLAY / 'banner_ko_ui'
UI_PACKS = ROOT / 'build/out/v021_hotfix_packs'
SPRITE_DIR = ROOT / 'build/out/sprite_work/in'
RAW_DIR = ROOT / 'build/out/vortex_season/cpk_dump/raw'
BANNER_DIR = ROOT / 'build/out/jp_offline/engine/static/client/files/ko/vortex_banner'
DEVICE_REL = 'exvius/data/static/client/files/ko/vortex_banner'
LOCK_SPRITES = ('spd_bn_lock_mask.png', 'spd_bn_lock_nomask.png')
BANNER_SIZE = (640, 240)


def load_json(path):
    return json.loads(path.read_text(encoding='utf-8'))


def locked_areas():
    doc = load_json(GROUPS)
    return [str(row['area']) for row in doc.get('locked') or () if isinstance(row, dict) and row.get('area')]


def served_areas():
    return {str(area) for area in (load_json(GROUPS).get('areas') or {})}


def sprite(name):
    path = SPRITE_DIR / name
    if not path.is_file():
        raise SystemExit('sprite not found: %s (extract build/out/sprite_work/in first)' % path)
    return Image.open(path).convert('RGBA')


def compose(banner_path, layers):
    base = Image.open(banner_path).convert('RGBA')
    if base.size != BANNER_SIZE:
        raise SystemExit('banner %s is %dx%d, expected %dx%d'
                         % (banner_path, base.width, base.height, BANNER_SIZE[0], BANNER_SIZE[1]))
    for layer in layers:
        base = Image.alpha_composite(base, layer if layer.size == base.size
                                    else layer.resize(base.size, Image.LANCZOS))
    return base


def ui_ko_bases():
    packs = sorted(UI_PACKS.glob('jpkr-ui-ko-*.zip'))
    if not packs:
        raise SystemExit('ui_ko pack not found: %s (build/out/v021_hotfix_packs/jpkr-ui-ko-*.zip)'
                         % UI_PACKS)
    with zipfile.ZipFile(packs[-1]) as archive:
        names = [line.strip() for line in archive.read('ui_ko/index.txt').decode('utf-8').splitlines()]
        return {name: archive.read('ui_ko/' + name) for name in names
                if name and 'ui_ko/' + name in archive.namelist()}


def compose_bytes(data, layers):
    base = Image.open(io.BytesIO(data)).convert('RGBA')
    if base.size != BANNER_SIZE:
        raise SystemExit('ui_ko banner is %dx%d, expected %dx%d'
                         % (base.width, base.height, BANNER_SIZE[0], BANNER_SIZE[1]))
    for layer in layers:
        base = Image.alpha_composite(base, layer if layer.size == base.size
                                    else layer.resize(base.size, Image.LANCZOS))
    return base


def plan():
    groups = load_json(GROUPS)
    event = load_json(EVENT_ART)
    banner = load_json(BANNER_ART)
    by_area = {str(k): str(v) for k, v in (event.get('by_area') or {}).items()}
    bark = banner.setdefault('art', {})
    served = {str(area) for area in (groups.get('areas') or {})}
    rows, conflicts, paths = [], [], {}
    ui_bases = ui_ko_bases()
    ui_rows = []
    for area in locked_areas():
        name = by_area.get(area)
        if not name:
            raise SystemExit('locked area %s has no banner in jp_event_art.json by_area' % area)
        entry = dict(bark.get(name) or {})
        rel = str(entry.get('path') or '')
        device = rel.rsplit('/', 1)[-1] if rel else name
        source = next((p for p in (BANNER_DIR / device, RAW_DIR / name) if p.is_file()), None)
        if source is None:
            raise SystemExit('source banner for area %s not found: %s or %s'
                             % (area, BANNER_DIR / device, RAW_DIR / name))
        users = [a for a, v in by_area.items() if v == name and a in served and a not in locked_areas()]
        if users:
            conflicts.append((area, name, users))
        rows.append({'area': area, 'name': name, 'device': device, 'source': source,
                     'path': rel or (DEVICE_REL + '/' + device)})
        if name in ui_bases:
            ui_rows.append({'area': area, 'name': name, 'data': ui_bases[name]})
        paths.setdefault(device, set()).add(source)
        if not rel:
            entry['path'] = DEVICE_REL + '/' + device
            bark[name] = {key: entry[key] for key in sorted(entry)}
    dupes = {device: len(srcs) for device, srcs in paths.items() if len(srcs) > 1}
    return event, banner, rows, ui_rows, conflicts, dupes


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--check', action='store_true',
                    help='only compare the committed banner_ko files and art tables with the inputs')
    args = ap.parse_args()

    event, banner, rows, ui_rows, conflicts, dupes = plan()
    if dupes:
        raise SystemExit('one device banner file would be built from several sources: %r' % (dupes,))
    layers = [sprite(name) for name in LOCK_SPRITES]
    OUT.mkdir(parents=True, exist_ok=True)
    UI_OUT.mkdir(parents=True, exist_ok=True)

    datas, stale = {}, []
    for row in rows:
        img = compose(row['source'], layers)
        datas[row['device']] = img
        target = OUT / row['device']
        if args.check:
            if not target.is_file() or target.read_bytes() != _png_bytes(img):
                stale.append(str(target))
        else:
            img.save(target)
    ui_datas = {}
    for row in ui_rows:
        img = compose_bytes(row['data'], layers)
        ui_datas[row['name']] = img
        target = UI_OUT / row['name']
        if args.check:
            if not target.is_file() or target.read_bytes() != _png_bytes(img):
                stale.append(str(target))
        else:
            img.save(target)
    for area, name, users in conflicts:
        print('CONFLICT area %s banner %s is also used by non-locked areas %s'
              % (area, name, ','.join(sorted(users))))

    loaded = sorted(p.name for p in OUT.glob('*.png'))
    unexpected = [n for n in loaded if n not in datas]
    if unexpected:
        stale.extend(str(OUT / n) for n in unexpected)
    loaded_ui = sorted(p.name for p in UI_OUT.glob('*.png'))
    unexpected = [n for n in loaded_ui if n not in ui_datas]
    if unexpected:
        stale.extend(str(UI_OUT / n) for n in unexpected)

    for path, doc, indent in ((BANNER_ART, banner, 1),):
        text = json.dumps(doc, ensure_ascii=False, indent=indent)
        if args.check:
            if path.read_text(encoding='utf-8') != text:
                stale.append(str(path))
        else:
            path.write_text(text, encoding='utf-8', newline='\n')

    for row in rows:
        print('LOCK %-5s %-40s -> banner_ko/%s' % (row['area'], row['name'], row['device']))
    for row in ui_rows:
        print('LOCK-UI %-5s %-40s -> banner_ko_ui/%s' % (row['area'], row['name'], row['name']))
    if args.check:
        if stale:
            print('stale: ' + ', '.join(stale), file=sys.stderr)
            raise SystemExit(1)
        print('locked banners up to date (%d + ui %d)' % (len(rows), len(ui_rows)))
        return
    print('locked banners written (%d + ui %d) -> %s' % (len(rows), len(ui_rows), OUT))


def _png_bytes(img):
    import io
    buf = io.BytesIO()
    img.save(buf, format='PNG')
    return buf.getvalue()


if __name__ == '__main__':
    main()
