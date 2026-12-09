from __future__ import annotations

import json
import os
from pathlib import Path

STUB_SCENE = '999000101.cpk'
_SCENE_PREFIXES = ('3', '4')
_LIST_PATH = Path(__file__).resolve().parent / 'jp_rm_noscene.json'
_missing_cache: dict[tuple[str, int, tuple[str, ...]], bool] = {}
_noscene_cache: set[str] | None = None


def _noscene() -> set[str]:
    global _noscene_cache
    if _noscene_cache is None:
        try:
            doc = json.loads(_LIST_PATH.read_text(encoding='utf-8'))
            _noscene_cache = {str(key) for key in (doc.get('missions') or {})}
        except Exception:
            _noscene_cache = set()
    return _noscene_cache


def _without_stub(rows: list[dict]) -> list[dict]:
    return [row for row in rows
            if not (isinstance(row, dict) and str(row.get('dX0SkK3j')) == '300'
                    and str(row.get('pJ56sAEo')) == STUB_SCENE)]


def _scene_ids(row: dict) -> list[str]:
    return [rid.strip() for rid in str(row.get('q4f9IdMs') or '').split(',')
            if len(rid.strip()) == 9 and rid.strip()[0] in _SCENE_PREFIXES]


def _scene_dirs(server) -> tuple[str, ...]:
    try:
        import jp_story_patch as jsp
        _root, native = jsp._resolve_paths(server)
    except Exception:
        return ()
    if native is None:
        return ()
    return tuple(str(path) for path in
                 (native / 'ffbe' / 'flat_ko', native / 'ffbe' / 'flat', native) if path.is_dir())


def _scene_present(row, dirs: tuple[str, ...]) -> bool:
    name = str((row or {}).get('pJ56sAEo') or '').strip()
    if not name:
        return False
    if not dirs:
        return True
    return any(os.path.isfile(os.path.join(folder, name)) for folder in dirs)


def _missing_scene(mission: str, dirs: tuple[str, ...] = ()) -> bool:
    from player_state import mission_row, mission_wave_count
    import jp_compat
    _events, resources = jp_compat._load_resource_lookup()
    key = (mission, id(resources), dirs)
    hit = _missing_cache.get(key)
    if hit is not None:
        return hit
    try:
        row = mission_row(mission)
        result = False
        if isinstance(row, dict) and str(row.get('gQR24kST')) in ('3', '5'):
            scene_ids = _scene_ids(row)
            if scene_ids and mission_wave_count(mission) in (0, None):
                result = not any(
                    str((resources.get(rid) or {}).get('dX0SkK3j')) == '300'
                    and _scene_present(resources.get(rid), dirs)
                    for rid in scene_ids)
    except Exception:
        return False
    _missing_cache[key] = result
    return result


def _with_stub(mission: str, rows: list[dict]) -> list[dict]:
    progress = str(rows[0].get('0G7J2vfD') or '0') if isinstance(rows[0], dict) else '0'
    stub = {'6uIYE15X': str(mission), '0G7J2vfD': progress,
            'dX0SkK3j': '300', 'pJ56sAEo': STUB_SCENE}
    out: list[dict] = []
    placed = False
    for row in rows:
        out.append(row)
        if not placed and isinstance(row, dict) and str(row.get('dX0SkK3j')) == '200':
            out.append(stub)
            placed = True
    if not placed:
        out.insert(0, stub)
    return out


def install(server=None):
    import battle_content as bc
    original = bc.story_mission_resources
    if getattr(original, '_jp_story_scene_stub', False):
        return

    def story_mission_resources(mission, *args, **kwargs):
        rows = original(mission, *args, **kwargs)
        if not isinstance(rows, list) or not rows:
            return rows
        mid = str((mission or {}).get('qo3PECw6') or '') if isinstance(mission, dict) else str(mission)
        if mid and mid in _noscene():
            return _without_stub(rows)
        if any(isinstance(row, dict) and str(row.get('dX0SkK3j')) == '300' for row in rows):
            return rows
        if not mid or not _missing_scene(mid, _scene_dirs(server)):
            return rows
        return _with_stub(mid, rows)

    story_mission_resources._jp_story_scene_stub = True
    bc.story_mission_resources = story_mission_resources
    print('JP story scene: story missions without a resolvable scene serve the shared '
          '%s placeholder' % STUB_SCENE, flush=True)
