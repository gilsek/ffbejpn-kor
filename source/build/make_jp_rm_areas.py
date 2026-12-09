#!/usr/bin/env python3
import csv
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
TSV = ROOT / 'build/out/vortex_season/rm_mode/rm_areas.tsv'
OUT = ROOT / 'build/engine_overlay/jp_rm_areas.json'
FIRST_SUBTYPE = '3'
EXTRA_CPK_AREAS = {'725', '729'}


def main():
    rows = list(csv.DictReader(TSV.open(encoding='utf-8'), delimiter='\t'))
    areas, excluded = [], []
    for row in rows:
        if row.get('first_subtype') != FIRST_SUBTYPE:
            continue
        has_cpk = bool(row.get('cpk', '').strip()) or row.get('area') in EXTRA_CPK_AREAS
        if not row.get('map_files', '').strip() or not has_cpk:
            excluded.append(row)
            continue
        areas.append(row['area'])
    areas.sort(key=int)
    OUT.write_text(json.dumps(areas, indent=2) + '\n', encoding='utf-8')
    maps = {}
    for row in rows:
        if row['area'] in areas:
            maps.setdefault(row['map_files'], []).append(row['area'])
    shared = {k: v for k, v in maps.items() if len(v) > 1}
    print('rm areas: %d -> %s' % (len(areas), OUT))
    for row in excluded:
        print('  excluded %s (%s): missing %s' % (row['area'], row['name'],
              'cpk' if not row['cpk'].strip() else 'map_files'))
    for files, ids in shared.items():
        print('  shared map %s: %s' % (files, ','.join(ids)))


if __name__ == '__main__':
    main()
