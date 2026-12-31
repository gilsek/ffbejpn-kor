#!/usr/bin/env python3
import json
import subprocess
import sys
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
MST = ROOT / 'build/out/jp_offline/engine/static/mst_decoded'
FILL = ROOT / 'build/out/en_story_fill'
PACKS = ROOT / 'build/out/v021_hotfix_packs'
AREAS = ROOT / 'build/engine_overlay/jp_rm_areas.json'
OUT = ROOT / 'build/engine_overlay/jp_rm_noscene.json'
STUB = '999000101.cpk'
LOCAL_FLAT = ('build/out/ko_story/flat_ko', 'build/out/ko_map/flat_ko',
              'build/out/release/dev_overlay/flat_ko', 'build/out/en_story_fill/flat_ko', 'build/out/v022_story_restore/jp_cpk')


def ndjson(path):
    with path.open(encoding='utf-8') as fh:
        return [json.loads(line) for line in fh if line.strip()]


def area_ids():
    data = json.loads(AREAS.read_text(encoding='utf-8'))
    items = data.get('areas', data) if isinstance(data, dict) else data
    out = set()
    for it in items:
        out.add(str(it.get('area', it.get('id', ''))) if isinstance(it, dict) else str(it))
    return out


def common_root():
    try:
        res = subprocess.run(['git', 'rev-parse', '--git-common-dir'], cwd=str(ROOT),
                             capture_output=True, text=True, check=True)
    except Exception:
        return None
    path = Path(res.stdout.strip())
    if not path.is_absolute():
        path = ROOT / path
    return path.resolve().parent


def resolve_bases():
    """Repo roots deduplicated by resolved path, keeping ROOT first."""
    bases = []
    seen = set()
    for base in (ROOT, common_root()):
        if base is None:
            continue
        key = base.resolve()
        if key in seen:
            continue
        seen.add(key)
        bases.append(base)
    return bases


def data_pack_dirs():
    dirs = []
    for base in (ROOT, common_root()):
        if base is None:
            continue
        path = base / 'build/out/release/v0.1.0'
        if path.is_dir() and path not in dirs:
            dirs.append(path)
    return dirs


def client_cpk_names():
    names = set()
    for rel in LOCAL_FLAT:
        for base in resolve_bases():
            folder = base / rel
            if folder.is_dir():
                names |= {p.name for p in folder.glob('*.cpk')}
    for folder in data_pack_dirs():
        for pack in sorted(folder.glob('jpkr-data-*.zip')):
            with zipfile.ZipFile(pack) as archive:
                for name in archive.namelist():
                    if name.startswith(('res/flat/', 'ffbe/flat_ko/')) and name.endswith('.cpk'):
                        names.add(name.rsplit('/', 1)[-1])
    ui = PACKS / 'jpkr-ui-ko-r1.zip'
    if ui.is_file():
        with zipfile.ZipFile(ui) as archive:
            for name in archive.namelist():
                if name.startswith('ffbe/flat_ko/') and name.endswith('.cpk'):
                    names.add(name.rsplit('/', 1)[-1])
    return names


def resource_rows():
    res = {str(r['Nnb20keZ']): r for r in ndjson(MST / 'F_RESOURCE_MAP_MST.ndjson')}
    for rel in ('build/out/en_story_fill/resource_map_add.ndjson',
                'build/out/v022_story_restore/jp_resource_map_add.ndjson'):
        for base in resolve_bases():
            add = base / rel
            if add.is_file():
                res.update({str(r['Nnb20keZ']): r for r in ndjson(add)})
                break
    events = PACKS / 'jpkr-gl-events-r2.zip'
    if events.is_file():
        with zipfile.ZipFile(events) as archive:
            name = 'static/mst_decoded/F_RESOURCE_MAP_MST.ndjson'
            if name in archive.namelist():
                res.update({str(r['Nnb20keZ']): r for r in
                            (json.loads(line) for line in
                             archive.read(name).decode('utf-8').splitlines() if line.strip())})
    return res


def collect():
    names = client_cpk_names()
    if not names:
        raise SystemExit('no client cpk set: data packs missing under %s'
                         % (', '.join(str(d) for d in data_pack_dirs()) or 'build/out/release/v0.1.0'))
    res = resource_rows()

    def has_scene(rid):
        name = str((res.get(rid) or {}).get('pJ56sAEo') or '')
        return bool(name) and name != STUB and name in names

    areas = area_ids()
    missions, by_area, story_total = {}, {}, 0
    for r in ndjson(MST / 'F_MISSION_MST.ndjson'):
        area = str(r.get('uv60hgDW'))
        if area not in areas or str(r.get('8xi6Xvyk') or '0') != '0':
            continue
        story_total += 1
        scenes = [x for x in str(r.get('q4f9IdMs') or '').split(',')
                  if len(x) == 9 and x[0] in ('3', '4')]
        if scenes and not any(has_scene(x) for x in scenes):
            mid = str(r['qo3PECw6'])
            missions[mid] = {'area': area, 'name': r.get('G4L0YIB2', ''), 'scenes': scenes}
            by_area[area] = by_area.get(area, 0) + 1
    return {'missions': missions}, story_total, by_area, len(names)


def main(argv):
    doc, story_total, by_area, cpk_count = collect()
    text = json.dumps(doc, ensure_ascii=False, indent=1, sort_keys=True) + '\n'
    if '--check' in argv:
        pos = argv.index('--check')
        target = Path(argv[pos + 1]) if len(argv) > pos + 1 else OUT
        current = target.read_text(encoding='utf-8') if target.is_file() else ''
        if current != text:
            raise SystemExit('jp_rm_noscene.json is stale: run python -I -X utf8 build/make_jp_rm_noscene.py '
                             'and commit the regenerated list')
        print('jp_rm_noscene.json up to date (%d missions, %d client cpk)' % (len(doc['missions']), cpk_count))
        return
    OUT.write_text(text, encoding='utf-8')
    print('Rm areas %d, story-only nodes %d, no scene %d, client cpk %d -> %s'
          % (len(area_ids()), story_total, len(doc['missions']), cpk_count, OUT))
    for a in sorted(by_area, key=int):
        print('  area %s: %d' % (a, by_area[a]))


if __name__ == '__main__':
    main(sys.argv[1:])
