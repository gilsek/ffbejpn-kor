"""JP + GL 次元の狭間 (Vortex / GateScene) 5x5 native sub-tab archive (v0.2.1).

Replaces the legacy 4-tab + custom season dropdown with the native 5 main tabs
(FFBE | FF 시리즈 | 콜라보 | 육성 | 강적) x 5 sub-tabs = 25 sub-tabs, serving all
960 active areas (847 JP + 113 GL standalone) in a single cached pass.

Wire code formula (matches Track 2 native jp_event_menu.c):
  wire = 11 + 10 * main + sub   (main in 0..4, sub in 0..4 -> wire in 11..55)

Data: `jp_event_groups.json` beside this file (generated from
`build/out/v021_gl_events/vortex_5x5_manifest.json`). Each area entry carries:
  - main (0..4), sub (0..4), wire (11..55), tab ('1'..'5')
  - order (1..N contiguous cluster sort order for SpDungeonCondMst.3sv5cRfH)
  - source ('JP' or 'GL'), raw_area_id, remapped, name (Korean title)

Public interface kept backward-compatible with `event_archive` callers:
  menu(player, selection='') -> {'groups', 'selected', 'area_ids', ...}
  selected_area_ids(player)  -> all 960 active served area IDs
  wire_for(area), order_for(area), tab_for(area), sub_for(area)
"""
import json
from pathlib import Path

GROUP_ORDER = ('all',)
LEGACY_GROUPS = frozenset(('season1', 'season2', 'season3', 'season4', 'season5', 'collaborations'))
DEFAULT_GROUP = 'all'
DEFAULT_LABELS = {
    'all': '전체',
    'season1': '시즌 1', 'season2': '시즌 2', 'season3': '시즌 3',
    'season4': '시즌 4', 'season5': '시즌 5', 'collaborations': '콜라보',
}
DEFAULT_TAB_LABELS = {
    '1': 'FFBE',
    '2': 'FF 시리즈',
    '3': '콜라보',
    '4': '육성',
    '5': '강적',
}
DEFAULT_SHARED_GL_DUNGEONS = frozenset((
    '90013', '90016', '90035',       # Area 899
    '90002', '90003', '90004', '90005',  # Areas 902..905
    '90009',                         # Area 909
    '900001', '900101', '900102',    # Area 1199
))

_DOCUMENT = None
_EVENTS_CACHE = None
_ALL_IDS_CACHE = None
_GL_IDS_CACHE = None
_EXCLUDED_IDS_CACHE = None
_ORDER_CACHE = None
_MENU_GROUPS_CACHE = None


def _reset_caches():
    global _EVENTS_CACHE, _ALL_IDS_CACHE, _GL_IDS_CACHE, _EXCLUDED_IDS_CACHE, _ORDER_CACHE, _MENU_GROUPS_CACHE
    _EVENTS_CACHE = None
    _ALL_IDS_CACHE = None
    _GL_IDS_CACHE = None
    _EXCLUDED_IDS_CACHE = None
    _ORDER_CACHE = None
    _MENU_GROUPS_CACHE = None


def document():
    global _DOCUMENT
    if _DOCUMENT is None:
        path = Path(__file__).with_name('jp_event_groups.json')
        _DOCUMENT = json.loads(path.read_text(encoding='utf-8'))
        _reset_caches()
    return _DOCUMENT


def GROUPS():
    """(id, label) in menu order; labels live in the JSON."""
    labels = document().get('groups') or DEFAULT_LABELS
    return tuple((key, str(labels.get(key) or DEFAULT_LABELS.get(key, key))) for key in GROUP_ORDER)


def events():
    global _EVENTS_CACHE
    doc = document()
    if _EVENTS_CACHE is None:
        rows = doc.get('areas') or {}
        _EVENTS_CACHE = [
            {
                'area': area,
                'group': str(row.get('group') or 'all'),
                'rule': row.get('rule', ''),
                'tab': str(row.get('tab') or (int(row.get('main', 0)) + 1)),
                'main': int(row.get('main', 0)),
                'sub': int(row.get('sub', 0)),
                'wire': int(row.get('wire') or (11 + 10 * int(row.get('main', 0)) + int(row.get('sub', 0)))),
                'order': int(row.get('order') or 0),
                'source': str(row.get('source') or 'JP'),
                'raw_area_id': str(row.get('raw_area_id') or area),
                'remapped': bool(row.get('remapped')),
                'name': str(row.get('name') or ''),
            }
            for area, row in sorted(rows.items(), key=lambda kv: int(kv[0]))
        ]
    return _EVENTS_CACHE


def tab_labels():
    """{tab id ('1'..'5'): label} for the 5 native GateScene main tabs."""
    labels = document().get('tabs') or DEFAULT_TAB_LABELS
    return {key: str(labels.get(key) or DEFAULT_TAB_LABELS[key]) for key in DEFAULT_TAB_LABELS}


def main_for(area, default=None):
    """0-based main tab index (0..4) for `area`, or `default` when unknown."""
    row = (document().get('areas') or {}).get(str(area))
    if not row:
        return default
    try:
        return max(0, min(4, int(row.get('main', 0))))
    except (TypeError, ValueError):
        return default


def tab_for(area, default=None):
    """1-based semantic GateScene main tab id ('1'..'5') for `area`, or `default` when unknown."""
    row = (document().get('areas') or {}).get(str(area))
    if not row:
        return default
    if row.get('tab') is not None:
        return str(row['tab'])
    m = main_for(area)
    return str(m + 1) if m is not None else (default or '1')


def sub_for(area):
    """0-based sub-tab index (0..4) inside a main tab."""
    row = (document().get('areas') or {}).get(str(area)) or {}
    try:
        return max(0, min(4, int(row.get('sub') or 0)))
    except (TypeError, ValueError):
        return 0


def wire_for(area, default=None):
    """Native 5x5 wire tab code (`11 + 10*main + sub`, in '11'..'55') for `area`, or `default`."""
    row = (document().get('areas') or {}).get(str(area))
    if not row:
        return default
    if row.get('wire') is not None:
        try:
            w = int(row['wire'])
            if 11 <= w <= 55:
                return str(w)
        except (TypeError, ValueError):
            pass
    m = main_for(area, 0)
    s = sub_for(area)
    return str(11 + 10 * m + s)


def order_for(area):
    """1-based contiguous cluster sort order (SpDungeonCondMst.3sv5cRfH = 1..N) inside its sub-tab."""
    global _ORDER_CACHE
    doc = document()
    if _ORDER_CACHE is None:
        rows = doc.get('areas') or {}
        if any(isinstance(r, dict) and r.get('order') for r in rows.values()):
            _ORDER_CACHE = {str(a): int(r.get('order') or 0) for a, r in rows.items()}
        else:
            ranked = sorted(rows, key=lambda a: (str(rows[a].get('date') or '9999-99-99'), int(a)))
            _ORDER_CACHE = {a: n + 1 for n, a in enumerate(ranked)}
    return _ORDER_CACHE.get(str(area), 0)


def gl_area_ids():
    """Frozenset of all 113 GL standalone served area IDs."""
    global _GL_IDS_CACHE
    doc = document()
    if _GL_IDS_CACHE is None:
        rows = doc.get('areas') or {}
        _GL_IDS_CACHE = frozenset(str(a) for a, r in rows.items() if str(r.get('source') or '') == 'GL')
    return _GL_IDS_CACHE


def is_gl_area(area):
    return str(area) in gl_area_ids()


def gl_area_remap():
    """Return (raw_to_served, served_to_raw) dicts for the 14 colliding GL areas."""
    rm = (document().get('gl_area_remap') or {})
    return dict(rm.get('raw_to_served') or {}), dict(rm.get('served_to_raw') or {})


def raw_area_id(area):
    """Original raw area ID (e.g. '9530' -> '7100'), or `str(area)` if not remapped."""
    row = (document().get('areas') or {}).get(str(area))
    if row and row.get('raw_area_id'):
        return str(row['raw_area_id'])
    _, served_to_raw = gl_area_remap()
    return served_to_raw.get(str(area), str(area))


def shared_gl_dungeons():
    """Frozenset of the 11 GL dungeon IDs hosted inside the 7 shared JP areas."""
    entries = document().get('shared_jp_areas_with_gl_dungeons') or ()
    out = set()
    for item in entries:
        if not isinstance(item, dict):
            continue
        for key in ('gl_dungeons', 'dungeons'):
            for d in item.get(key) or ():
                if isinstance(d, dict) and d.get('dungeon_id'):
                    out.add(str(d['dungeon_id']))
                elif isinstance(d, (str, int)):
                    out.add(str(d))
    return frozenset(out) if out else DEFAULT_SHARED_GL_DUNGEONS


def excluded_area_ids():
    """Frozenset of excluded area IDs (58 JP generic DV + non-colliding GL noise/unbundled),
    guaranteed disjoint from the 960 active served areas."""
    global _EXCLUDED_IDS_CACHE
    doc = document()
    if _EXCLUDED_IDS_CACHE is None:
        active = set((doc.get('areas') or {}).keys())
        excl = doc.get('excluded') or {}
        ids = set()
        for key in ('jp_generic_dv', 'gl_noise_noncolliding', 'gl_unbundled'):
            for x in excl.get(key) or ():
                sid = str(x)
                if sid and sid not in active:
                    ids.add(sid)
        _EXCLUDED_IDS_CACHE = frozenset(ids)
    return _EXCLUDED_IDS_CACHE


def area_ids():
    global _ALL_IDS_CACHE
    doc = document()
    if _ALL_IDS_CACHE is None:
        _ALL_IDS_CACHE = sorted((doc.get('areas') or {}).keys(), key=int)
    return list(_ALL_IDS_CACHE)


def listings():
    """One tile per archive row."""
    return [(row, []) for row in events()]


def _ordered(ids):
    return sorted(ids, key=int)


def group_area_ids(group):
    if str(group) == 'all' or str(group) in LEGACY_GROUPS:
        return area_ids()
    return []


def always_open_area_ids():
    """In v0.2.1 5x5 Vortex, all 960 active areas are always open (no season dropdown)."""
    return area_ids()


def season_event_area_ids(group):
    return group_area_ids(group)


def _menu_groups():
    global _MENU_GROUPS_CACHE
    document()
    if _MENU_GROUPS_CACHE is None:
        ids = area_ids()
        _MENU_GROUPS_CACHE = [
            {'id': 'all', 'label': str((document().get('groups') or {}).get('all') or '전체'),
             'ids': ids, 'count': len(ids), 'tab': 0}
        ]
    return _MENU_GROUPS_CACHE


def menu(player, selection=''):
    if ':' in str(selection):
        raise ValueError('Unknown event season')
    groups = [dict(g, ids=list(g['ids'])) for g in _menu_groups()]
    sel_str = str(selection or '')
    selected = None
    if sel_str:
        if sel_str != 'all' and sel_str not in LEGACY_GROUPS:
            raise ValueError('Unknown event season')
        pdata = getattr(player, 'data', None) if player is not None else None
        if isinstance(pdata, dict):
            if pdata.get('event_archive') != sel_str:
                pdata['event_archive'] = sel_str
                player.dirty = True
        if sel_str in LEGACY_GROUPS:
            selected = {
                'id': sel_str,
                'label': DEFAULT_LABELS.get(sel_str, sel_str),
                'ids': area_ids(),
                'count': len(area_ids()),
                'tab': 0,
            }
    if selected is None:
        selected = dict(groups[0])
    return {
        'groups': groups,
        'selected': selected,
        'area_ids': area_ids(),
        'native_modes': {},
        'native_dungeons': {},
        'dungeon_names': {},
        'mode_dungeon_ids': [],
        'area_aliases': {},
    }


def selected_area_ids(player=None):
    """All 960 active served area IDs (5x5 native sub-tabs, no season gating)."""
    return area_ids()


def activate_mode(player, selection):
    raise ValueError('Unknown event season')
