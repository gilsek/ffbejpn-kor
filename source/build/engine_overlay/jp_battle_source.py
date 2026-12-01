"""JP-first battle bundle selection and derivation guards (2026-11-20, updated 2026-11-21).

Installed by jp_compat.install(server). The upstream engine (ffbe_offline_modfix) is NOT edited; this
module wraps `battle_content.assemble` and `battle_content.field_mission_bundle` in place.

WHY (battle audits 2026-11-20 & 2026-11-21):

  * GLOBAL/WIKI RECONSTRUCTION INTERCEPTION. `assemble` consulted `event_encounters.json` (a Global/wiki
    reconstruction) BEFORE the JP index. Out of 429 JP missions in `event_encounters.json`, 426 passed
    the wave judge and were served Global wiki reconstructions instead of the JP original (320 with a
    different `AiID` and 345 with different monster parts), even though all 429 derive cleanly from the
    JP index.
  * GLOBAL BINDING TRUNCATION / SKILLSET OVERRIDES. `event_battles.json` (`EventSource`) truncated or
    duplicated waves on 159 JP missions (150 slipped past the wave judge, including Chamber of Arms
    真/裏 2-5 phase fights truncated to 1 wave) and `native_battle_support` overwrote 14 JP monster
    skill sets (19 missions, e.g. `11000101` missing skill `222995`).
  * MISSING MONSTER ROW = DEAD THREAD. An exploration bundle (`field_mission_bundle`) raises
    SystemExit when a group references a part with no F_MONSTER_MST row (7640101/7640102,
    part 104061000/104061001). The regular refusal path (-3997 -> title) is the desired outcome.

RULES (mission-id independent):

  1. Authored `responses.json` (`jnw49dUq@<mission>`) wins first, preserving Area 899 trials and
     hand-authored replies.
  2. When `mode != 'off'` and no explicit `source` override is passed, derive from the JP battle index
     FIRST (`_jp_derived`) and serve it whenever it passes `_passes()` (with per-process caching when
     `mode != 'on'`).
  3. Only if JP-index derivation fails or does not pass `_passes()`, fall back to upstream
     `battle_content.assemble` (Global `event_encounters.json` / `event_battles.json` / cache).
  4. Any exception (SystemExit included) while deriving a bundle becomes "nothing derivable": return
     the caller's normal no-bundle path so capture_server sends its ordinary refusal reply.
"""
from __future__ import annotations

import copy
import json
import os
import sys

_installed = False
_warned: set[str] = set()
_jp_cache: dict[str, dict] = {}
_authored_cache: dict | None = None
_jp_break_cache: dict[str, dict] | None = None
_jp_ai_fixes_cache: dict[str, dict] | None = None

_RAID_INCREASE_NORMALIZE_AREAS = frozenset({'6380', '6390', '6410', '6530'})
_RAID_INCREASE_IDS = frozenset({'36', '37', '38'})
_RAID_BASE_HP_THRESHOLD = 100_000_000
_RAID_NORMALIZED_BASE = {
    'fh31sk7B': '100',
    '9NBV1XCS': '100',
    'Pn5w9dfh': '5',
    '84FJM3PD': '100',
    'T8xMDAZ4': '5',
}


def _jp_break_parts() -> dict[str, dict]:
    global _jp_break_cache
    if _jp_break_cache is None:
        path = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'jp_break_status.json')
        try:
            if os.path.isfile(path):
                with open(path, encoding='utf-8') as fh:
                    raw = json.load(fh)
                parts = raw.get('parts') if isinstance(raw, dict) else {}
                _jp_break_cache = parts if isinstance(parts, dict) else {}
            else:
                _jp_break_cache = {}
        except (OSError, ValueError, TypeError, AttributeError):
            _jp_break_cache = {}
    return _jp_break_cache


def _jp_part_ai_fixes() -> dict[str, dict]:
    global _jp_ai_fixes_cache
    if _jp_ai_fixes_cache is None:
        path = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'jp_part_ai_fixes.json')
        try:
            if os.path.isfile(path):
                with open(path, encoding='utf-8') as fh:
                    raw = json.load(fh)
                parts = raw.get('parts') if isinstance(raw, dict) else {}
                _jp_ai_fixes_cache = parts if isinstance(parts, dict) else {}
            else:
                _jp_ai_fixes_cache = {}
        except (OSError, ValueError, TypeError, AttributeError):
            _jp_ai_fixes_cache = {}
    return _jp_ai_fixes_cache


def _apply_part_ai_fixes(bundle):
    if not isinstance(bundle, dict) or not isinstance(bundle.get('bV34YIJQ'), list):
        return bundle
    fixes = _jp_part_ai_fixes()
    if not fixes:
        return bundle
    new_parts = []
    changed = False
    for row in bundle['bV34YIJQ']:
        if isinstance(row, dict):
            fix = fixes.get(str(row.get('xqartN26') or ''))
            if fix is not None:
                updated = dict(row)
                updated['8a6gAwN9'] = fix['8a6gAwN9']
                updated['4Y2DGP7m'] = fix['4Y2DGP7m']
                new_parts.append(updated)
                changed = True
                continue
        new_parts.append(row)
    if changed:
        bundle['bV34YIJQ'] = new_parts
    return bundle


def _normalize_raid_increase_stats(bundle, mission):
    """Normalize inflated raid boss base stats when MissionIncreaseMst (36/37/38) scales Lv1-3."""
    if not isinstance(bundle, dict) or not isinstance(bundle.get('bV34YIJQ'), list):
        return bundle
    from player_state import mission_row
    row = mission_row(str(mission))
    if not isinstance(row, dict):
        return bundle
    area = str(row.get('uv60hgDW') or '')
    inc = str(row.get('9Ahc8Vqn') or '')
    if (
        area not in _RAID_INCREASE_NORMALIZE_AREAS
        or str(row.get('Esxe71j3') or '') != '21'
        or inc not in _RAID_INCREASE_IDS
    ):
        return bundle
    new_parts = []
    changed = False
    for part in bundle['bV34YIJQ']:
        if isinstance(part, dict):
            try:
                hp = int(part.get('fh31sk7B') or 0)
            except (TypeError, ValueError):
                hp = 0
            if hp >= _RAID_BASE_HP_THRESHOLD:
                updated = dict(part)
                updated.update(_RAID_NORMALIZED_BASE)
                new_parts.append(updated)
                changed = True
                continue
        new_parts.append(part)
    if changed:
        bundle['bV34YIJQ'] = new_parts
        _note(f'battle: normalized raid base stats for {mission} (area={area}, inc={inc})')
    return bundle


def _load_authored(authored, default_path):
    global _authored_cache
    if authored is not None:
        return authored
    if _authored_cache is None:
        with open(default_path, encoding='utf-8') as fh:
            _authored_cache = {k: v for k, v in json.load(fh).items() if not k.startswith('_')}
    return _authored_cache


def _wave_count(mission):
    """The exact value capture_server's judge compares against (type 3/5 -> 0 via jp_compat)."""
    cs = sys.modules.get('capture_server')
    fn = getattr(cs, 'mission_wave_count', None) if cs is not None else None
    if fn is not None:
        return fn(mission)
    import player_state as ps
    row = ps.mission_row(mission)
    if row is not None and str(row.get('gQR24kST')) in ('3', '5'):
        return 0
    return ps.mission_wave_count(mission)


def _passes(spec, mission):
    """Mirror of capture_server.py's missing_battle judge; True when the bundle would be accepted."""
    if not isinstance(spec, dict):
        return False
    mid = str(mission)
    rows = spec.get('an6TB4WS') or spec.get('1IfDqR4n')
    if not isinstance(rows, list) or not rows:
        return False
    if any(not isinstance(row, dict) or str(row.get('qo3PECw6')) != mid for row in rows):
        return False
    expected = _wave_count(mid)
    combat = sum(str(row.get('gou39JeI')) == '2' for row in rows)
    if expected == 0 and combat > 0:
        return False
    if spec.get('an6TB4WS') and expected is not None and combat < expected:
        return False
    return True


def _jp_derived(mission, authored):
    """Derive from the JP battle index only: no event_encounters, no event_battles binding."""
    import battle_content as bc
    from player_state import mission_row
    mid = str(mission)
    bundle = bc.derive_mission(int(mid), bc._default_index_source())
    bundle = bc.wire_bundle(bundle, authored)
    if bc.event_binding(mid):     # same row override assemble() applies to binding missions
        row = mission_row(mid)
        if row:
            bundle['1IfDqR4n'] = [copy.deepcopy(row)]
    return _normalize_raid_increase_stats(_apply_part_ai_fixes(bundle), mid)


def install(server=None):
    """Wrap battle_content.assemble / field_mission_bundle (idempotent)."""
    global _installed
    if _installed:
        return
    import battle_content as bc

    inner_assemble = bc.assemble
    inner_field = bc.field_mission_bundle

    def assemble(mission, *args, **kwargs):
        mid = str(mission)
        origin = kwargs.get('origin')
        authored = _load_authored(kwargs.get('authored'), bc.DEFAULT_RESPONSES)
        key = f'{bc.BATTLE_BUNDLE_REPLY_ID}@{mid}'
        if key in authored and not mid.startswith('970') and _passes(authored[key], mid):
            if origin is not None:
                origin['where'] = 'authored'
            return copy.deepcopy(authored[key])

        mode = kwargs.get('mode') or bc.derive_mode()
        if mode == 'off':
            return inner_assemble(mission, *args, **kwargs)

        if kwargs.get('source') is None:
            if mode != 'on' and mid in _jp_cache:
                if origin is not None:
                    origin['where'] = 'index-jp'
                    origin.pop('path', None)
                return copy.deepcopy(_jp_cache[mid])
            try:
                derived = _jp_derived(mid, authored)
            except (SystemExit, Exception) as exc:
                _note('battle: JP derivation unavailable for %s (%r); falling back to upstream'
                      % (mid, exc))
            else:
                if _passes(derived, mid):
                    if mode != 'on':
                        _jp_cache[mid] = copy.deepcopy(derived)
                    if origin is not None:
                        origin['where'] = 'index-jp'
                        origin.pop('path', None)
                    return derived
                _note('battle: JP derivation failed the wave judge for %s; falling back to upstream'
                      % mid)

        try:
            return _normalize_raid_increase_stats(_apply_part_ai_fixes(inner_assemble(mission, *args, **kwargs)), mid)
        except (SystemExit, Exception) as exc:  # defensively: the upstream call already catches these
            _note('battle: derived bundle unavailable for %s (%r)' % (mid, exc))
            return None

    def field_mission_bundle(carrier, mission):
        try:
            return inner_field(carrier, mission)
        except (SystemExit, Exception) as exc:
            mid = str((mission or {}).get('qo3PECw6') or '?')
            _note('battle: field bundle unavailable for %s (%r); refusing normally' % (mid, exc))
            return {}

    inner_load_break = bc.load_break_status

    def load_break_status(path):
        merged = dict(inner_load_break(path) or {})
        for k, v in _jp_break_parts().items():
            if k not in merged:
                merged[k] = copy.deepcopy(v)
        return merged

    bc.load_break_status = load_break_status
    bc.assemble = assemble
    bc.field_mission_bundle = field_mission_bundle
    _installed = True
    print('JP battle source: JP-index priority and derivation guard installed', flush=True)


def _note(message):
    if message in _warned:
        return
    _warned.add(message)
    print(message, flush=True)
