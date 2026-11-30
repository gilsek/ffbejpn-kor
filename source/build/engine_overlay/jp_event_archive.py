"""JP 次元の狭間 (Vortex / GateScene) event seasons: the JP counterpart of the Global `event_archive`.

The Global engine serves one archive module (`event_archive.py` in app.imy) whose `menu()` lists campaigns by
season. JP 11.0.0 ships the same module and `LocalGameBridge.eventArchive` -> `android_game.event_archive` ->
`from event_archive import menu`, so this file is NOT a replacement pyc: `jp_compat.install()` monkey-patches the
already imported `event_archive` module's attributes (see build/out/vortex_season/jp_compat_patch.md). That keeps
the `.py`/`.pyc` precedence question out of the build.

Data: `jp_event_groups.json` beside this file (build/make_jp_event_groups.py). It maps every served area to one
of the groups below and records the rule that assigned it.

Interface kept identical to the Global module that android_game and the Frida menu already parse:
  menu(player, selection='') -> {'groups':[{'id','label','ids','count','tab'}], 'selected', 'area_ids',
                                 'native_modes', 'native_dungeons', 'dungeon_names', 'mode_dungeon_ids',
                                 'area_aliases'}
  selected_area_ids(player)  -> the area ids of the player's chosen group (jp_compat's gate policy reads this)
"""
import json
from pathlib import Path

GROUP_ORDER = ('season1', 'season2', 'season3', 'season4', 'season5', 'collaborations')
DEFAULT_GROUP = 'season1'
DEFAULT_LABELS = {'season1': '시즌 1', 'season2': '시즌 2', 'season3': '시즌 3',
                  'season4': '시즌 4', 'season5': '시즌 5', 'collaborations': '콜라보'}
# GateScene 4 main tab ids (`qnUhs32P`) -> label. Display order is (1, 5, 3, 4) via GATE_TAB_INFO
# (이벤트, 육성, 강적, 스페셜); tab 2 (복각) was retired.
DEFAULT_TAB_LABELS = {'1': '이벤트', '3': '강적', '4': '스페셜', '5': '육성'}
_DOCUMENT = None
_EVENTS_CACHE = None
_ALWAYS_OPEN_CACHE = None
_MENU_GROUPS_CACHE = None


def document():
    global _DOCUMENT, _EVENTS_CACHE, _ALWAYS_OPEN_CACHE, _MENU_GROUPS_CACHE
    if _DOCUMENT is None:
        path = Path(__file__).with_name('jp_event_groups.json')
        _DOCUMENT = json.loads(path.read_text(encoding='utf-8'))
        _EVENTS_CACHE = None
        _ALWAYS_OPEN_CACHE = None
        _MENU_GROUPS_CACHE = None
    return _DOCUMENT


def GROUPS():
    """(id, label) in menu order; labels live in the JSON so one generator owns them."""
    labels = document().get('groups') or DEFAULT_LABELS
    return tuple((key, str(labels.get(key) or DEFAULT_LABELS[key])) for key in GROUP_ORDER)


def events():
    global _EVENTS_CACHE
    doc = document()
    if _EVENTS_CACHE is None:
        rows = doc.get('areas') or {}
        _EVENTS_CACHE = [
            {'area': area, 'group': row['group'], 'rule': row.get('rule', ''),
             'tab': row.get('tab', ''), 'name': row.get('name', '')}
            for area, row in sorted(rows.items(), key=lambda kv: int(kv[0]))
        ]
    return _EVENTS_CACHE


def tab_labels():
    """{tab id: label} for the 4 main GateScene tabs (이벤트, 강적, 스페셜, 육성)."""
    labels = document().get('tabs') or DEFAULT_TAB_LABELS
    return {key: str(labels.get(key) or DEFAULT_TAB_LABELS[key]) for key in DEFAULT_TAB_LABELS}


def tab_for(area, default=None):
    """GateScene tab id assigned to `area` in jp_event_groups.json, or `default` when the area is unknown.

    jp_compat's gate wrapper reads this per row; an unknown area (a seal-room chamber, the shipped 226/899
    template rows when their master row is missing) keeps whatever the engine served.
    """
    row = (document().get('areas') or {}).get(str(area))
    if not row:
        return default
    return str(row.get('tab') or default or '1')


_ORDER = None


def order_for(area):
    """1-based release order of `area` over the whole archive (date, then area id), 0 when unknown.

    Served as SpDungeonCondMst.3sv5cRfH (BannerDispOrder, +0x98): GateUtil::getInSessionAreaList sorts the tiles
    with SortUtil::compAreaMst (libgame 0x14cac14), which compares that value ascending when it is > 0 and falls
    back to AreaMst.DispOrder (+0xa8) otherwise -- the engine never sent it, so every season drew in master
    order with the events mixed (tablet, 2026-11-15). Oldest event first; the tabs filter the same sequence.
    """
    global _ORDER
    if _ORDER is None:
        rows = document().get('areas') or {}
        ranked = sorted(rows, key=lambda a: (str(rows[a].get('date') or '9999-99-99'), int(a)))
        _ORDER = {a: n + 1 for n, a in enumerate(ranked)}
    return _ORDER.get(str(area), 0)


def sub_for(area):
    """Sub-tab index (0-based) inside a main tab that has a sub-tab bar (육성: 0..1, 강적: 0..2, 스페셜: 0..2)."""
    row = (document().get('areas') or {}).get(str(area)) or {}
    try:
        return max(0, int(row.get('sub') or 0))
    except (TypeError, ValueError):
        return 0


def area_ids():
    return [row['area'] for row in events()]


def listings():
    """One tile per archive row (the Global module groups repeated campaigns; JP has one row per area)."""
    return [(row, []) for row in events()]


def _members():
    members = {key: [] for key in GROUP_ORDER}
    for row in events():
        members.setdefault(row['group'], []).append(row['area'])
    return members


def _ordered(ids):
    return sorted(ids, key=int)


def group_area_ids(group):
    return _ordered(_members().get(str(group), []))


def always_open_area_ids():
    """All non-event-tab areas (육성/강적/스페셜); stay open across every season selection."""
    global _ALWAYS_OPEN_CACHE
    document()
    if _ALWAYS_OPEN_CACHE is None:
        _ALWAYS_OPEN_CACHE = _ordered(row['area'] for row in events() if str(row.get('tab') or '1') != '1')
    return _ALWAYS_OPEN_CACHE


def season_event_area_ids(group):
    """Only 이벤트 (tab 1) areas belonging to `group`."""
    target = str(group)
    return _ordered(row['area'] for row in events()
                    if row['group'] == target and str(row.get('tab') or '1') == '1')


def _menu_groups():
    global _MENU_GROUPS_CACHE
    document()
    if _MENU_GROUPS_CACHE is None:
        always_open = always_open_area_ids()
        groups = []
        for key, label in GROUPS():
            ev_ids = season_event_area_ids(key)
            ids = _ordered(list(dict.fromkeys(always_open + ev_ids)))
            groups.append({'id': key, 'label': label, 'ids': ids,
                           'count': len(ev_ids), 'tab': 0})
        _MENU_GROUPS_CACHE = groups
    return _MENU_GROUPS_CACHE


def _selected_group(player, groups=None):
    groups = _menu_groups() if groups is None else groups
    known = {group['id'] for group in groups}
    chosen = ''
    if player is not None:
        data = getattr(player, 'data', None) or {}
        chosen = str(data.get('event_archive') or '')
    if chosen not in known:
        chosen = DEFAULT_GROUP
    return next(group for group in groups if group['id'] == chosen)


def menu(player, selection=''):
    if ':' in str(selection):
        # The Global module uses 'mode:dungeon' for TFA/Parade; JP ships no native-mode archive.
        raise ValueError('Unknown event season')
    groups = _menu_groups()
    known = {group['id'] for group in groups}
    selected = None
    if selection:
        if str(selection) not in known:
            raise ValueError('Unknown event season')
        pdata = getattr(player, 'data', None) if player is not None else None
        if isinstance(pdata, dict):
            if pdata.get('event_archive') != str(selection):
                pdata['event_archive'] = str(selection)
                player.dirty = True
        else:
            selected = next(group for group in groups if group['id'] == str(selection))
    if selected is None:
        selected = _selected_group(player, groups)
    return {'groups': list(groups), 'selected': dict(selected), 'area_ids': area_ids(),
            'native_modes': {}, 'native_dungeons': {}, 'dungeon_names': {},
            'mode_dungeon_ids': [], 'area_aliases': {}}


def selected_area_ids(player=None):
    """Area ids for the player's chosen season (always-open 육성/강적/스페셜 tabs included)."""
    return list(_selected_group(player)['ids'])


def activate_mode(player, selection):
    """The Global archive opens TFA/Parade with 'mode:dungeon'; JP has no such archive entry."""
    raise ValueError('Unknown event season')
