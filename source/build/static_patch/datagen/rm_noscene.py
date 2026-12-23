import ast
import json
import sys
from pathlib import Path

CPKS_N = 6
root, gen = Path(sys.argv[1]), Path(sys.argv[2])
missions = json.loads((root / 'build/engine_overlay/jp_rm_noscene.json').read_text(encoding='utf-8'))['missions']
ids = sorted(map(int, missions))
# Restored areas = every jp_rm_noscene area except gate-locked areas (3008/3020 stay locked).
# Fail-fast: a missing/unparseable jp_event_groups.json must abort, never silently
# fall back to a hardcoded locked set.
locked_doc = json.loads((root / 'build/engine_overlay/jp_event_groups.json').read_text(encoding='utf-8'))
locked = {str(r['area']) for r in locked_doc.get('locked') or ()
          if isinstance(r, dict) and r.get('area') is not None}
shared_maps = {
    7500301: '550220100', 7500307: '111010200',
    7500901: '550210100', 7500907: '550210100', 7501001: '550210100', 7501007: '550210100',
    7750208: '121010300', 7750301: '121010200', 7750507: '122010200',
}
# Area map-cpk exceptions (801 scenes are 39810xxxx on map 29810100; 806 map is 29820100).
default_maps = {801: '29810100', 806: '29820100'}

# Scene->map overrides from jp_compat._SCENE_MAP_OVERRIDES (parsed, not imported):
# multi-scene missions must restore every override map, not just the first map.
_compat_src = (root / 'build/engine_overlay/jp_compat.py').read_text(encoding='utf-8')
scene_map_overrides = {}
hidden_dungeons = None
for _node in ast.parse(_compat_src).body:
    if isinstance(_node, ast.Assign) and any(getattr(t, 'id', '') == '_SCENE_MAP_OVERRIDES' for t in _node.targets):
        scene_map_overrides = {str(k): str(v) for k, v in ast.literal_eval(_node.value).items()}
    elif isinstance(_node, ast.Assign) and any(getattr(t, 'id', '') == '_JP_HIDDEN_DUNGEON_IDS' for t in _node.targets):
        _val = _node.value
        if isinstance(_val, ast.Call) and _val.args:
            _val = _val.args[0]
        hidden_dungeons = {str(x) for x in ast.literal_eval(_val)}
if not scene_map_overrides:
    raise ValueError('_SCENE_MAP_OVERRIDES not found in jp_compat.py')
if hidden_dungeons is None:
    raise ValueError('_JP_HIDDEN_DUNGEON_IDS not found in jp_compat.py')

# Deterministic bundle location only (no ancestor/random search). The consolidated
# bundle is junctioned/symlinked to this path in the build tree.
def _bundle_dir():
    cand = root / 'build/out/story_reconstruct/_consolidated_bundle'
    for name in ('F_MISSION_MST.ndjson', 'F_RESOURCE_MAP_MST.ndjson'):
        if not (cand / name).is_file():
            raise FileNotFoundError(f'missing consolidated bundle file: {cand / name}')
    return cand

bdir = _bundle_dir()
# Map resources only: F_RESOURCE_MAP_MST rows whose type field dX0SkK3j == '200'
# (vs 300 scenes / 400 sounds / 100 areas). Collect ALL unique map cpks per
# mission (no first-match break); '1'-prefixed maps (e.g. 121020100) are allowed.
res = {}
with (bdir / 'F_RESOURCE_MAP_MST.ndjson').open(encoding='utf-8', errors='ignore') as fh:
    for line in fh:
        line = line.strip()
        if not line:
            continue
        r = json.loads(line)
        if str(r.get('dX0SkK3j')) == '200' and r.get('Nnb20keZ') is not None:
            res[str(r['Nnb20keZ'])] = str(r.get('pJ56sAEo') or '')
bundle_maps = {}
with (bdir / 'F_MISSION_MST.ndjson').open(encoding='utf-8', errors='ignore') as fh:
    for line in fh:
        line = line.strip()
        if not line:
            continue
        r = json.loads(line)
        mid = str(r.get('qo3PECw6') or '')
        if not mid.isdigit():
            continue
        stems = []
        for tok in str(r.get('q4f9IdMs') or '').split(','):
            cpk = res.get(tok.strip()) or ''
            stem = cpk[:-4] if cpk.endswith('.cpk') else cpk
            if stem.isdigit() and len(stem) in (8, 9) and stem not in stems:
                stems.append(stem)
        if stems:
            bundle_maps[int(mid)] = stems
if not bundle_maps:
    raise ValueError('bundle_maps is empty: consolidated masters yielded no map cpks')

restored = []
locked_restored = 0
for mission in ids:
    area = mission // 10000
    row = missions[str(mission)]
    if str(mission // 100) in hidden_dungeons:
        continue
    if str(area) in locked or str(row.get('area')) in locked:
        locked_restored += 1
        continue
    scenes = []
    for s in row['scenes']:
        s = str(s)
        if s not in scenes:
            scenes.append(s)
    if (row['area'] != str(area) or not 1 <= len(scenes) <= 5 or
            any(len(s) != 9 or not s.isdigit() or s[0] not in '34' for s in scenes)):
        raise ValueError(f'Invalid restored mission {mission}')
    maps = []
    _single_ov = scene_map_overrides.get(scenes[0] + '.cpk') if len(scenes) == 1 else None
    if _single_ov:
        _stem = _single_ov[:-4] if _single_ov.endswith('.cpk') else _single_ov
        if _stem.isdigit():
            maps.append(_stem)
    else:
        if mission in shared_maps:
            maps.append(shared_maps[mission])
        for m in bundle_maps.get(mission, ()):
            if m not in maps:
                maps.append(m)
        for s in scenes:
            ov = scene_map_overrides.get(s + '.cpk') or ''
            stem = ov[:-4] if ov.endswith('.cpk') else ov
            if stem.isdigit() and stem not in maps:
                maps.append(stem)
    if not maps:
        maps.append(default_maps.get(area) or f'29{area}100')
    files = [*maps, *scenes]
    deduped = []
    for f in files:
        if f not in deduped:
            deduped.append(f)
    if len(deduped) > CPKS_N:
        raise ValueError(f'Restored mission {mission} exceeds cpks[{CPKS_N}]: {deduped}')
    for f in deduped:
        if f.startswith('0') or not (0 < int(f) <= 0x7FFFFFFF):
            raise ValueError(f'Invalid cpk id {f!r} for restored mission {mission}')
    restored.append('  {' + str(mission) + ', {' + ', '.join(str(int(f)) for f in deduped) + '}},')
# Invariants: exactly the 319 restored missions, and gate-locked areas contribute none.
if len(restored) != 319:
    raise ValueError(f'restored count invariant violated: {len(restored)} != 319')
if locked_restored == 0:
    raise ValueError('locked-area invariant violated: no locked missions were excluded')
lines = ['// generated by datagen/rm_noscene.py -- do not edit', '#pragma once',
         'static const int EXVKR_RM_NOSCENE[] = {' + ', '.join(map(str, ids)) + '};',
         f'#define EXVKR_RM_NOSCENE_N {len(ids)}',
         f'static const struct {{ int mission; int cpks[{CPKS_N}]; }} EXVKR_RM_RESTORED[] = {{',
         *restored, '};', f'#define EXVKR_RM_RESTORED_N {len(restored)}']
(gen / 'exvkr_rm_noscene.h').write_text('\n'.join(lines) + '\n', encoding='utf-8')
print(f'rm_noscene: restored {len(restored)} missions (bundle_maps={len(bundle_maps)}, locked_excluded={locked_restored})')
