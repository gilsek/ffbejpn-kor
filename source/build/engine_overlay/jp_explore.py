"""JP 11.0.0 Chocobo Exploration (探検チョコボ / 원정) server overlay.

Implements the 5 JP-only Explore endpoints, UserExploreInfo (`2J1wCyhQ`),
ExploreScheduleMst (`w46Zt1MT`), MissionResultResponse (`09HRWXDf`),
ShopUseRequest shop 70 slot expansion (`L5Nj3cKE` / `73SD2aMR`), and
deployed-unit protection.
"""
from __future__ import annotations

from copy import deepcopy
from fractions import Fraction
import random
import time

# --- JP 11.0.0 Explore endpoints (re/protocol.json) -----------------------------------------------
ENTRY_REQUEST = 'Tnkz60cb'      # ExploreEntryRequest      (/actionSymbol/mr6DnTQV.php)
SETTING_REQUEST = 'f8Q0BJVX'    # ExploreSettingRequest    (/actionSymbol/O4JRsPZU.php)
START_REQUEST = 'FR4ISN7P'      # ExploreStartRequest      (/actionSymbol/0PIk8qdm.php)
RETIRE_REQUEST = 't8Yd2Pcy'     # ExploreRetireRequest     (/actionSymbol/Gv0BZr4X.php)
REWARD_REQUEST = 'XG3CwM1N'     # ExploreRewardGetRequest  (/actionSymbol/RhznNjzo.php)
EXPLORE_REQUESTS = frozenset({
    ENTRY_REQUEST, SETTING_REQUEST, START_REQUEST, RETIRE_REQUEST, REWARD_REQUEST,
})

EXPLORE_ENDPOINTS = (
    ('ExploreEntryRequest', 'mr6DnTQV', 'a4X1Q2Hm', ENTRY_REQUEST),
    ('ExploreSettingRequest', 'O4JRsPZU', 'i6M7o0cg', SETTING_REQUEST),
    ('ExploreStartRequest', '0PIk8qdm', '0Xpfxg7U', START_REQUEST),
    ('ExploreRetireRequest', 'Gv0BZr4X', '3jTz0GIE', RETIRE_REQUEST),
    ('ExploreRewardGetRequest', 'RhznNjzo', 'LaFmew85', REWARD_REQUEST),
)

# --- Wire tags & fields (Explore keys) -------------------------------------------------------------
REQ_TAG = 'oeKTZh78'
AREA_KEY = 'x5huPsU6'
TIME_KEY = '9sE0nJPi'
DECK_KEY = 'r21y0YzS'
UNITS_KEY = '2A6fYiEC'

INFO_TAG = '2J1wCyhQ'           # UserExploreInfo
INFO_RELEASE_END = 'zI5a9LPo'
INFO_STATE = 'RBcpE27S'
INFO_START = 'VjJQ51uG'
INFO_END = 'Hy9ZqV5r'
INFO_RESULT = 'TIpgd4Q0'
INFO_FRAME = 'cn8p2vCb'

IDLE, EXPLORING, RETURNED = 1, 2, 3
DECKS = (1, 2, 3, 4, 5)
FREE_DECK = 1
BUYABLE_DECKS = (2, 3, 4)
LAST_DECK = 5
DECK5_SECONDS = 10 * 365 * 86400
MAX_UNITS = 5
RETURN_GRACE = 10
FIXED_TRUST_BONUS_DAYS = 6
FIXED_TRUST_BONUS_MAG = Fraction(2)

SCHEDULE_TAG = 'w46Zt1MT'       # ExploreScheduleMst
SC_ID, SC_NAME, SC_AREA = 'fK3W9qYA', 'G4L0YIB2', 'x5huPsU6'
SC_FRAME, SC_TERM = 'FHk74LUd', '3HbFrqo5'
SC_START, SC_END = 'VjJQ51uG', 'm8ivD4NX'
SC_REWARDS, SC_NEW = 'dX6cor8j', 'uX54AqwV'

RESULT_TAG = '09HRWXDf'         # MissionResultResponse
RESULT_EXT = 'gdUu61HX'
RESULT_LV_INFO = 'Qic38SuC'
UNIT_ADD_TAG = '8gSkPD6b'

SHOP_USE_REQUEST = '73SD2aMR'
EXPAND_SHOP_ID = '70'           # F_SHOP_MST 70: 300 Lapis, 2,592,000 s (30 days)
DEFAULT_EXPAND_PRICE = 300
DEFAULT_EXPAND_SECONDS = 2592000

NORMAL, GREAT, SUPER = 1, 2, 3
DAY_MINUTES = 1440

# --- JP Areas & Durations (F_EXPLORE_AREA_MST Ver19 & F_EXPLORE_TIME_MST Ver21) -------------------
TIMES_MINUTES = {10: 60, 20: 180, 30: 360, 40: 720, 50: 1440}
ROLLS_BY_TIME = {10: 2, 20: 3, 30: 4, 40: 6, 50: 8}
GIL_BY_TIME = {10: 500, 20: 1500, 30: 3000, 40: 6000, 50: 12000}

TIERS = {
    'common': (65, 1, 2),
    'uncommon': (25, 1, 2),
    'rare': (10, 1, 1),
}
TIER_ORDER = ('common', 'uncommon', 'rare')

ORE_CHANCE = 0.15
ESPER_ORE_CHANCE = 0.25
GREAT_CHANCE = 0.20
SUPER_CHANCE = 0.05
GREAT_MULTIPLIER = 2
SUPER_MULTIPLIER = 3
EXP_PER_HOUR = 500
TRUST_LOW = 10      # 1.0% / 24h (★1-3)
TRUST_HIGH = 15     # 1.5% / 24h (★4+, NV)
TRUST_MULTIPLIER = 1

# Verified JP F_ITEM_MST IDs:
# Magicite shards/stones/megacites (107000100..107003400), Crysts/Megacrysts (201000100..201001600),
# Ores (209000100, 215000300, 235027200), Star Quartz (106200100).
AREAS = (
    {
        'id': 100, 'order': 1, 'name': '라티우스의 숲', 'switch': '10003300',
        'times': (10, 20, 30, 40, 50),
        'common': ('107000100', '107000200', '107001300', '201000600'),
        'uncommon': ('107001800', '201001400', '107001100', '201000900'),
        'rare': ('107002900', '107002700', '106200100'),
        'ore': '209000100',
        'esper_ore': '106210200',  # 幻鉱
    },
    {
        'id': 110, 'order': 2, 'name': '세이렌의 탑', 'switch': '10007400',
        'times': (10, 20, 30, 40, 50),
        'common': ('107000100', '107000200', '107001200', '201000400'),
        'uncommon': ('107001700', '201001200', '107001400', '201001500'),
        'rare': ('107002800', '107003000', '106200100'),
        'ore': '209000100',
        'esper_ore': '106210400',  # 青幻鉱
    },
    {
        'id': 120, 'order': 3, 'name': '염풍의 동굴', 'switch': '10015500',
        'times': (10, 20, 30, 40, 50),
        'common': ('107000100', '107001100', '107001300', '201000100', '201000600'),
        'uncommon': ('107001600', '107001800', '201000900', '201001400'),
        'rare': ('107002700', '107002900', '106200100'),
        'ore': '209000100',
        'esper_ore': '106210300',  # 赤幻鉱
    },
    {
        'id': 130, 'order': 4, 'name': '자데르 사막', 'switch': '10032500',
        'times': (10, 20, 30, 40, 50),
        'common': ('107000100', '107002200', '201000500', '201000100'),
        'uncommon': ('107002500', '201001300', '107001600', '201000900'),
        'rare': ('107003300', '107002700', '106200100'),
        'ore': '209000100',
        'esper_ore': '106210900',  # 橙幻鉱
    },
    {
        'id': 140, 'order': 5, 'name': '란젤트 설산', 'switch': '10033400',
        'times': (10, 20, 30, 40, 50),
        'common': ('107000100', '107001200', '107001400', '201000200'),
        'uncommon': ('107001700', '107001900', '201001000', '201001200'),
        'rare': ('107002800', '107003000', '106200100'),
        'ore': '215000300',
        'esper_ore': '106211000',  # 紫幻鉱
    },
    {
        'id': 150, 'order': 6, 'name': '뇌명 울리는 정상', 'switch': '10043500',
        'times': (10, 20, 30, 40, 50),
        'common': ('107000100', '107002100', '201000300', '201000600'),
        'uncommon': ('107002400', '107001800', '201001100', '201001400'),
        'rare': ('107003200', '107002900', '106200100'),
        'ore': '215000300',
        'esper_ore': '106210800',  # 黄幻鉱
    },
    {
        'id': 160, 'order': 7, 'name': '마의 산', 'switch': '10059500',
        'times': (10, 20, 30, 40, 50),
        'common': ('107000100', '107001500', '107002300', '201000800'),
        'uncommon': ('107002000', '107002600', '201001600', '201000900'),
        'rare': ('107003100', '107003400', '106200100'),
        'ore': '215000300',
        'esper_ore': '106210700',  # 黒幻鉱
    },
    {
        'id': 170, 'order': 8, 'name': '카벙클의 숲', 'switch': '10078500',
        'times': (10, 20, 30, 40, 50),
        'common': ('107000100', '107001400', '107001300', '201000700'),
        'uncommon': ('107001900', '107001800', '201001500', '201001400'),
        'rare': ('107003000', '107002900', '106200100'),
        'ore': '235027200',
        'esper_ore': '106210600',  # 白幻鉱
    },
    {
        'id': 180, 'order': 9, 'name': '실프의 동굴', 'switch': '10153500',
        'times': (10, 20, 30, 40, 50),
        'common': ('107000100', '107001300', '107002100', '201000600'),
        'uncommon': ('107001800', '107002400', '201001400', '201001100'),
        'rare': ('107002900', '107003200', '106200100'),
        'ore': '235027200',
        'esper_ore': '106210500',  # 緑幻鉱
    },
    {
        'id': 190, 'order': 10, 'name': '초코보의 숲', 'switch': '20004072',
        'times': (10, 20, 30, 40, 50),
        'common': ('107000200', '107001100', '107001200', '107001300'),
        'uncommon': ('107001600', '107001700', '107001800', '107001900', '107002000'),
        'rare': ('107002700', '107002800', '107002900', '107003000', '107003100', '107005000', '106200100'),
        'ore': '235027200',
        'esper_ore': '106210200',  # 幻鉱
    },
)
AREA_BY_ID = {a['id']: a for a in AREAS}


def _now() -> float:
    return time.time()


def _int(val, default=0) -> int:
    try:
        return int(str(val))
    except (TypeError, ValueError):
        return default


def _default_deck(deck_no: int, now: float) -> dict:
    return {
        'deck': deck_no,
        'state': IDLE,
        'area': AREAS[0]['id'],
        'time_id': 10,
        'units': [],
        'started_at': 0.0,
        'ends_at': 0.0,
        'release_until': float(now + DECK5_SECONDS) if deck_no == LAST_DECK else 0.0,
        'mag': '1',
        'variant': NORMAL,
    }


def _explore_state(player, now: float | None = None) -> dict:
    if now is None:
        now = _now()
    is_frozen = getattr(player, 'mode', None) == 'frozen'
    block = deepcopy(player.data.get('jp_explore') or {}) if is_frozen else player.data.setdefault('jp_explore', {})
    decks = block.setdefault('decks', {})
    roster_ids = {str(u['instance_id']) for u in (player.data.get('roster') or []) if isinstance(u, dict) and 'instance_id' in u}
    dirty = False
    for n in DECKS:
        key = str(n)
        d = decks.get(key)
        if not isinstance(d, dict):
            d = _default_deck(n, now)
            decks[key] = d
            dirty = True
        if n == LAST_DECK and float(d.get('release_until') or 0.0) < now + DECK5_SECONDS // 2:
            d['release_until'] = float(now + DECK5_SECONDS)
            dirty = True
        # Release expired bought slots that are idle.
        rel = float(d.get('release_until') or 0.0)
        if n in BUYABLE_DECKS and rel > 0.0 and rel <= now and int(d.get('state') or IDLE) == IDLE:
            if d.get('units'):
                d['units'] = []
                dirty = True
            d['release_until'] = 0.0
            dirty = True
        # Prune missing roster IDs.
        kept = [str(u) for u in (d.get('units') or []) if str(u) in roster_ids]
        if kept != list(d.get('units') or []):
            d['units'] = kept
            dirty = True
    if dirty and not is_frozen:
        player.dirty = True
    return decks


def _deck_released(deck: dict, now: float) -> bool:
    n = int(deck['deck'])
    if n == FREE_DECK:
        return True
    return float(deck.get('release_until') or 0.0) > now


def _shown_state(deck: dict, now: float) -> int:
    st = int(deck.get('state') or IDLE)
    if st == EXPLORING and now + RETURN_GRACE >= float(deck.get('ends_at') or 0.0):
        return RETURNED
    return st


def _open_areas(player) -> list[dict]:
    import player_state as ps
    unlocked = [AREAS[0]]
    sw_map = player.switches or {}
    for area in AREAS[1:]:
        sid = area['switch']
        pos = ps.switch_position(sid) if sid else None
        if not sid or (pos is not None and int(pos[1]) in (sw_map.get(str(pos[0])) or ())):
            unlocked.append(area)
    return unlocked


def _reward_list_text(area: dict) -> str:
    seen = []
    for iid in (
        *area['common'],
        *area['uncommon'],
        *area['rare'],
        *((area['ore'],) if area.get('ore') else ()),
        *((area['esper_ore'],) if area.get('esper_ore') else ()),
    ):
        if iid not in seen:
            seen.append(iid)
    return ','.join(f'20:{iid}:1' for iid in seen)


def _explore_tags(player, now: float | None = None) -> dict:
    if now is None:
        now = _now()
    decks = _explore_state(player, now)
    opened = _open_areas(player)
    open_ids = {a['id'] for a in opened}
    shown_areas = list(opened)
    shown_ids = set(open_ids)
    for n in DECKS:
        d = decks[str(n)]
        aid = int(d.get('area') or AREAS[0]['id'])
        if int(d.get('state') or IDLE) != IDLE and aid in AREA_BY_ID and aid not in shown_ids:
            shown_ids.add(aid)
            shown_areas.append(AREA_BY_ID[aid])

    roster_master = {str(u['instance_id']): str(u['master_id']) for u in (player.data.get('roster') or [])}
    default_area = opened[0]['id']
    default_time = opened[0]['times'][0]

    info_rows = []
    for n in DECKS:
        d = decks[str(n)]
        aid = int(d.get('area') or default_area)
        tid = int(d.get('time_id') or default_time)
        if aid not in shown_ids or tid not in TIMES_MINUTES:
            aid, tid = default_area, default_time
        units_csv = ','.join(f'{uid}:{roster_master[uid]}' for uid in (d.get('units') or []) if uid in roster_master)
        info_rows.append({
            DECK_KEY: str(n),
            INFO_STATE: str(_shown_state(d, now)),
            AREA_KEY: str(aid),
            TIME_KEY: str(tid),
            UNITS_KEY: units_csv,
            INFO_START: str(int(d.get('started_at') or 0)),
            INFO_END: str(int(d.get('ends_at') or 0)),
            INFO_RELEASE_END: str(int(d.get('release_until') or 0)),
            INFO_RESULT: str(int(d.get('variant') or NORMAL)),
            INFO_FRAME: '0',
        })

    sched_rows = [{
        SC_ID: str(a['id']),
        SC_NAME: a['name'],
        SC_AREA: str(a['id']),
        SC_FRAME: '1',
        SC_TERM: '0',
        SC_START: '2016-01-01 00:00:00',
        SC_END: '2099-12-31 23:59:59',
        SC_REWARDS: _reward_list_text(a),
        SC_NEW: '0',
    } for a in shown_areas]

    return {INFO_TAG: info_rows, SCHEDULE_TAG: sched_rows}


def _parse_choice(req: dict) -> tuple[int, int, int, tuple[str, ...]] | None:
    import exvius_actions as ea
    node = ea._node(req, REQ_TAG)
    if not isinstance(node, dict):
        return None
    deck = _int(node.get(DECK_KEY), -1)
    area = _int(node.get(AREA_KEY), -1)
    time_id = _int(node.get(TIME_KEY), -1)
    if deck not in DECKS or area < 0 or time_id < 0:
        return None
    raw_units = str(node.get(UNITS_KEY) or '')
    units = []
    for part in raw_units.split(','):
        part = part.strip()
        if not part:
            continue
        iid = part.split(':', 1)[0].strip()
        if not iid.isdigit():
            return None
        units.append(iid)
    return deck, area, time_id, tuple(units)


def _validate_choice(player, decks: dict, deck_no: int, area_id: int, time_id: int,
                     units: tuple[str, ...], need_units: bool) -> str | None:
    open_ids = {a['id'] for a in _open_areas(player)}
    if area_id not in open_ids:
        return 'This area is not open yet.'
    area = AREA_BY_ID[area_id]
    if time_id not in area['times'] or time_id not in TIMES_MINUTES:
        return 'This duration cannot be chosen for this area.'
    if need_units and not units:
        return 'Choose at least one unit.'
    if len(units) > MAX_UNITS or len(set(units)) != len(units):
        return 'Choose up to 5 of your own units.'
    owned = {str(u['instance_id']) for u in (player.data.get('roster') or [])}
    if any(u not in owned for u in units):
        return 'Choose up to 5 of your own units.'
    busy = {str(u) for n, d in decks.items() if int(n) != deck_no for u in (d.get('units') or [])}
    if busy & set(units):
        return 'A unit is already in another exploration party.'
    return None


def _login_trust_mag(player) -> Fraction:
    return FIXED_TRUST_BONUS_MAG


def _roll_haul(area: dict, time_id: int, rng: random.Random, trust_bonus_chance: float):
    def pick_tier() -> str:
        total_w = sum(TIERS[t][0] for t in TIER_ORDER)
        r = rng.randrange(total_w)
        for t in TIER_ORDER:
            r -= TIERS[t][0]
            if r < 0:
                return t
        return TIER_ORDER[-1]

    counts: dict[str, int] = {}
    for _ in range(ROLLS_BY_TIME.get(time_id, 2)):
        t = pick_tier()
        pool = area.get(t) or area['common']
        if pool:
            iid = rng.choice(pool)
            _, lo, hi = TIERS[t]
            counts[iid] = counts.get(iid, 0) + rng.randint(lo, hi)
        if area.get('ore') and rng.random() < ORE_CHANCE:
            ore = area['ore']
            counts[ore] = counts.get(ore, 0) + 1
        if area.get('esper_ore') and rng.random() < ESPER_ORE_CHANCE:
            eore = area['esper_ore']
            counts[eore] = counts.get(eore, 0) + 1

    if trust_bonus_chance > 0.0 and rng.random() < trust_bonus_chance:
        t = pick_tier()
        pool = area.get(t) or area['common']
        if pool:
            iid = rng.choice(pool)
            _, lo, hi = TIERS[t]
            counts[iid] = counts.get(iid, 0) + rng.randint(lo, hi)

    r = rng.random()
    variant = SUPER if r < SUPER_CHANCE else GREAT if r < SUPER_CHANCE + GREAT_CHANCE else NORMAL
    extra_mult = {NORMAL: 0, GREAT: GREAT_MULTIPLIER - 1, SUPER: SUPER_MULTIPLIER - 1}[variant]
    items = [(iid, cnt) for iid, cnt in counts.items()]
    bonus = [(iid, cnt * extra_mult) for iid, cnt in items] if extra_mult else []
    gil = GIL_BY_TIME.get(time_id, 500)
    return items, bonus, gil, gil * extra_mult, variant


def _lv_half(unit: dict) -> str:
    from ffbe_battle import _lv_half as battle_lv_half
    from player_state import owned_unit_stats
    return battle_lv_half(
        int(unit.get('level') or 1),
        int(unit.get('exp') or 0),
        owned_unit_stats(unit),
        int(unit.get('lb_level') or 1),
        int(unit.get('lb_exp') or 0),
    )


def _apply_unit_growth(player, unit_ids: list[str], minutes: int, mag: Fraction) -> tuple[list[str], list[dict]]:
    from player_state import unit_mst
    exp_gain = EXP_PER_HOUR * minutes // 60
    lv_entries = []
    tmr_rewards = []
    for iid in unit_ids:
        u = player.roster_row(iid)
        if u is None:
            continue
        before = _lv_half(u)
        if exp_gain > 0:
            player.add_unit_exp(iid, exp_gain)
        # Trust gain
        mst = unit_mst(u.get('master_id')) or {}
        trust, _ = player._unit_trust_info(u, 0)
        if trust and trust[3] > 0:
            pts = list(u.get('affinity_points') or ['', ''])
            pts += [''] * max(0, 2 - len(pts))
            have = int(pts[0]) if str(pts[0]).isdigit() else 0
            if have < trust[3]:
                is_nv = str(mst.get('5Mgpv8hJ') or '0') in ('1', '2')
                rarity = _int(mst.get('9fW0TePj'), 1)
                base_rate = TRUST_HIGH if is_nv or rarity >= 4 else TRUST_LOW
                add = int(Fraction(base_rate) * trust[3] * minutes * TRUST_MULTIPLIER * mag / (1000 * DAY_MINUTES))
                if add > 0:
                    new_tmr = min(trust[3], have + add)
                    pts[0] = str(new_tmr)
                    u['affinity_points'] = pts
                    if new_tmr >= trust[3] and trust[0] not in (70, 71):
                        key = '0:' + ':'.join(map(str, trust[:3]))
                        claimed = list(u.get('affinity_reward_claimed') or [])
                        if key not in claimed:
                            claimed.append(key)
                            u['affinity_reward_claimed'] = claimed
                            tmr_rewards.append({'kind': trust[0], 'id': trust[1], 'count': trust[2]})
        after = _lv_half(u)
        lv_entries.append(f'{iid}@{before}_{after}')
    if tmr_rewards:
        player._grant_items(tmr_rewards)
    return lv_entries, tmr_rewards


def _trust_bonus_chance(player, unit_ids: list[str]) -> float:
    no_bonus = 1.0
    for iid in unit_ids:
        u = player.roster_row(iid)
        if u is None:
            continue
        trust, _ = player._unit_trust_info(u, 0)
        if not trust or trust[3] <= 0:
            continue
        raw = (list(u.get('affinity_points') or []) + [''])[0]
        pts = int(raw) if str(raw).isdigit() else 0
        p = min(1.0, max(0.0, pts / trust[3])) * 0.10
        no_bonus *= (1.0 - p)
    return 1.0 - no_bonus


def _ext_text(items, bonus, total_gil: int, variant: int, mag: Fraction) -> str:
    parts = []
    main = [f'20:{iid}:{cnt}' for iid, cnt in items]
    if total_gil > 0:
        main.append(f'30:{total_gil}')
    if main:
        parts.append('1@' + '-'.join(main))
    if bonus:
        kind_code = '3' if variant == SUPER else '2'
        parts.append(kind_code + '@' + '-'.join(f'20:{iid}:{cnt}' for iid, cnt in bonus))
    if mag > 1:
        parts.append('4@%.1f' % float(mag))
    return ','.join(parts)


def _register_endpoints(fs) -> None:
    for cls, token, enc, reqid in EXPLORE_ENDPOINTS:
        entry = {'url_token': token, 'encode_key': enc, 'request_id': reqid, 'class': cls}
        if isinstance(getattr(fs.State, 'by_reqid', None), dict):
            fs.State.by_reqid[reqid] = dict(entry)
        if isinstance(getattr(fs.State, 'by_token', None), dict):
            hits = fs.State.by_token.setdefault(token, [])
            if not any(h.get('request_id') == reqid for h in hits):
                hits.append(dict(entry))


_installed = False


def install(server=None) -> None:  # noqa: ARG001
    global _installed
    if _installed:
        return
    import exvius_actions as ea
    import exvius_actions_expedition as eae
    import exvius_actions_shops as sh
    import ffbe_state as fs
    import player_state as ps
    from ffbe_state import State, _note

    # 1. Endpoint routing
    _register_endpoints(fs)
    if not getattr(fs.load_endpoints, '_jp_explore_wrapped', False):
        orig_load = fs.load_endpoints

        def load_endpoints(path=None):
            by_reqid, by_token = orig_load(path)
            for cls, token, enc, reqid in EXPLORE_ENDPOINTS:
                entry = {'url_token': token, 'encode_key': enc, 'request_id': reqid, 'class': cls}
                by_reqid[reqid] = dict(entry)
                hits = by_token.setdefault(token, [])
                if not any(h.get('request_id') == reqid for h in hits):
                    hits.append(dict(entry))
            return by_reqid, by_token

        load_endpoints._jp_explore_wrapped = True
        fs.load_endpoints = load_endpoints

    # 2. Request handlers
    def _explore_refuse(spec, reason: str, message: str = '탐험 요청을 처리할 수 없습니다.'):
        _note('explore: ' + str(reason))
        if isinstance(spec, dict) and spec:
            return spec
        return {
            'LhVz6aD2': [{}],
            'bCf65yoK': [{
                'D8aznm56': '1',
                '5oHZM9zK': '2',
                'Wk1v6upb': message,
                '8o6GLMTw': '',
            }],
        }

    def handle_entry(spec, req):  # noqa: ARG001
        player = State.player
        if player is None:
            return _explore_refuse(spec, 'explore entry unavailable', '탐험 정보를 불러올 수 없습니다.')
        now = _now()
        out = {**_explore_tags(player, now), '3oU9Ktb7': [player._team_row()]}
        return out

    def handle_setting(spec, req):
        player = State.player
        if player is None or player.mode == 'frozen':
            return _explore_refuse(spec, 'explore setting unavailable', '현재 계정 상태에서는 탐험을 설정할 수 없습니다.')
        choice = _parse_choice(req)
        if choice is None:
            return _explore_refuse(spec, 'invalid explore setting payload', '탐험 설정 정보가 올바르지 않습니다.')
        deck_no, area_id, time_id, units = choice
        now = _now()
        decks = _explore_state(player, now)
        d = decks[str(deck_no)]
        if int(d.get('state') or IDLE) != IDLE:
            return _explore_refuse(spec, 'deck is not idle', '이미 탐험 중인 파티입니다.')
        if not _deck_released(d, now):
            return _explore_refuse(spec, 'deck slot is not open', '아직 개방되지 않은 탐험 슬롯입니다.')
        err = _validate_choice(player, decks, deck_no, area_id, time_id, units, need_units=False)
        if err:
            return _explore_refuse(spec, err, '탐험 편성 조건이 올바르지 않습니다.')
        d['area'] = area_id
        d['time_id'] = time_id
        d['units'] = list(units)
        player.dirty = True
        return _explore_tags(player, now)

    def handle_start(spec, req):
        player = State.player
        if player is None or player.mode == 'frozen':
            return _explore_refuse(spec, 'explore start unavailable', '현재 계정 상태에서는 탐험을 시작할 수 없습니다.')
        choice = _parse_choice(req)
        if choice is None:
            return _explore_refuse(spec, 'invalid explore start payload', '탐험 시작 정보가 올바르지 않습니다.')
        deck_no, area_id, time_id, units = choice
        now = _now()
        decks = _explore_state(player, now)
        d = decks[str(deck_no)]
        if int(d.get('state') or IDLE) != IDLE:
            return _explore_refuse(spec, 'deck is already exploring', '이미 탐험 중인 파티입니다.')
        if not _deck_released(d, now):
            return _explore_refuse(spec, 'deck slot is not open', '아직 개방되지 않은 탐험 슬롯입니다.')
        err = _validate_choice(player, decks, deck_no, area_id, time_id, units, need_units=True)
        if err:
            return _explore_refuse(spec, err, '탐험을 시작할 수 없는 편성입니다.')
        seconds = TIMES_MINUTES[time_id] * 60
        mag = _login_trust_mag(player)
        d['area'] = area_id
        d['time_id'] = time_id
        d['units'] = list(units)
        d['state'] = EXPLORING
        d['started_at'] = float(now)
        d['ends_at'] = float(now + seconds)
        d['mag'] = str(mag)
        d['variant'] = NORMAL
        player.dirty = True
        _note(f'explore start: deck {deck_no} area={area_id} time={time_id} units={len(units)}')
        return _explore_tags(player, now)

    def handle_retire(spec, req):
        player = State.player
        if player is None or player.mode == 'frozen':
            return _explore_refuse(spec, 'explore retire unavailable', '현재 계정 상태에서는 탐험을 중단할 수 없습니다.')
        choice = _parse_choice(req)
        if choice is None:
            return _explore_refuse(spec, 'invalid explore retire payload', '탐험 중단 정보가 올바르지 않습니다.')
        deck_no = choice[0]
        now = _now()
        decks = _explore_state(player, now)
        d = decks[str(deck_no)]
        if int(d.get('state') or IDLE) != EXPLORING or now >= float(d.get('ends_at') or 0.0):
            return _explore_refuse(spec, 'deck is not exploring', '진행 중인 탐험이 아닙니다.')
        d['state'] = IDLE
        d['started_at'] = 0.0
        d['ends_at'] = 0.0
        player.dirty = True
        _note(f'explore retire: deck {deck_no}')
        return _explore_tags(player, now)

    def handle_reward(spec, req):
        player = State.player
        if player is None or player.mode == 'frozen':
            return _explore_refuse(spec, 'explore reward unavailable', '현재 계정 상태에서는 탐험 보상을 받을 수 없습니다.')
        choice = _parse_choice(req)
        if choice is None:
            return _explore_refuse(spec, 'invalid explore reward payload', '탐험 보상 요청 정보가 올바르지 않습니다.')
        deck_no = choice[0]
        now = _now()
        decks = _explore_state(player, now)
        d = decks[str(deck_no)]
        if int(d.get('state') or IDLE) != EXPLORING:
            return _explore_refuse(spec, 'deck is not exploring', '진행 중인 탐험이 아닙니다.')
        ends_at = float(d.get('ends_at') or 0.0)
        if now + RETURN_GRACE < ends_at:
            return _explore_refuse(spec, 'deck has not returned yet', '아직 탐험이 완료되지 않았습니다.')

        area_id = int(d.get('area') or AREAS[0]['id'])
        area = AREA_BY_ID.get(area_id) or AREAS[0]
        time_id = int(d.get('time_id') or 10)
        minutes = TIMES_MINUTES.get(time_id) or max(1, round((ends_at - float(d.get('started_at') or 0.0)) / 60))
        unit_ids = [str(u) for u in (d.get('units') or [])]
        uid = str((player.data.get('identity') or {}).get('user_id') or '0')
        rng = random.Random('%s:%d:%r' % (uid, deck_no, float(d.get('started_at') or 0.0)))
        chance = _trust_bonus_chance(player, unit_ids)
        items, bonus, gil, bonus_gil, variant = _roll_haul(area, time_id, rng, chance)
        mag = Fraction(str(d.get('mag') or '1'))

        totals: dict[str, int] = {}
        for iid, cnt in (*items, *bonus):
            totals[iid] = totals.get(iid, 0) + cnt
        grants = [{'kind': 20, 'id': int(iid), 'count': cnt} for iid, cnt in totals.items() if cnt > 0]
        total_gil = gil + bonus_gil

        before_data, before_dirty = deepcopy(player.data), player.dirty
        try:
            if grants:
                player._grant_items(grants)
            if total_gil > 0:
                player.add_currency('gil', total_gil)
            lv_entries, _ = _apply_unit_growth(player, unit_ids, minutes, mag)
            d['state'] = IDLE
            d['started_at'] = 0.0
            d['ends_at'] = 0.0
            d['variant'] = variant
            player.dirty = True
        except Exception as exc:  # noqa: BLE001
            player.data, player.dirty = before_data, before_dirty
            _note(f'explore reward rolled back after error ({exc!r})')
            return _explore_refuse(spec, 'explore reward failed', '탐험 보상 지급 처리 중 오류가 발생했습니다.')

        ext = _ext_text(items, bonus, total_gil, variant, mag)
        result_node = {RESULT_EXT: ext}
        if lv_entries:
            result_node[RESULT_LV_INFO] = ','.join(lv_entries)
        unit_set = set(unit_ids)
        unit_rows = [row for row in player._unit_rows() if str(row.get('og2GHy49')) in unit_set]
        groups = player.groups()
        out = {
            **groups,
            **_explore_tags(player, now),
            RESULT_TAG: [result_node],
        }
        out.pop(ea.UNIT_GROUP, None)
        if unit_rows:
            out[UNIT_ADD_TAG] = unit_rows
        _note(f'explore reward: deck {deck_no} area={area_id} variant={variant} gil={total_gil}')
        return out

    ea.HANDLERS[ENTRY_REQUEST] = handle_entry
    ea.HANDLERS[SETTING_REQUEST] = handle_setting
    ea.HANDLERS[START_REQUEST] = handle_start
    ea.HANDLERS[RETIRE_REQUEST] = handle_retire
    ea.HANDLERS[REWARD_REQUEST] = handle_reward

    # 3. PlayerState.groups + apply_to_reply + apply_shop_use + drop_units
    if not getattr(ps.PlayerState.groups, '_jp_explore_wrapped', False):
        orig_groups = ps.PlayerState.groups

        def groups_with_explore(self):
            out = orig_groups(self)
            out.update(_explore_tags(self))
            return out

        groups_with_explore._jp_explore_wrapped = True
        ps.PlayerState.groups = groups_with_explore

    if not getattr(ps.PlayerState.apply_to_reply, '_jp_explore_wrapped', False):
        orig_apply = ps.PlayerState.apply_to_reply

        def apply_to_reply_explore(self, spec, reply_id=None):
            if str(reply_id) in EXPLORE_REQUESTS and isinstance(spec, dict):
                out = deepcopy(spec)
                out.pop(ea.UNIT_GROUP, None)
                out.update(_explore_tags(self))
                return out
            return orig_apply(self, spec, reply_id)

        apply_to_reply_explore._jp_explore_wrapped = True
        ps.PlayerState.apply_to_reply = apply_to_reply_explore

    if not getattr(ps.PlayerState.apply_shop_use, '_jp_explore_wrapped', False):
        orig_shop_use = ps.PlayerState.apply_shop_use

        def apply_shop_use_explore(self, spec, reply_id=None, plaintext=None):
            if str(reply_id) == SHOP_USE_REQUEST:
                req = ea._request(plaintext) if isinstance(plaintext, str) else (plaintext if isinstance(plaintext, dict) else None)
                node = ea._node(req, 'L5Nj3cKE') or {}
                if str(node.get('gdR2tJI9') or '') == EXPAND_SHOP_ID:
                    deck_no = _int(node.get('Vt2I4RjX'), 0)
                    now = _now()
                    decks = _explore_state(self, now)
                    if deck_no not in BUYABLE_DECKS or self.mode == 'frozen':
                        return spec
                    shop_row = ea._mst('F_SHOP_MST.ndjson', 'gdR2tJI9').get(EXPAND_SHOP_ID) or {}
                    price = _int(shop_row.get('8f7mxN3j'), DEFAULT_EXPAND_PRICE)
                    seconds = _int(shop_row.get('xHZj7Va5'), DEFAULT_EXPAND_SECONDS)
                    if price <= 0 or seconds <= 0 or str(deck_no) not in decks:
                        return spec
                    before_data, before_dirty = deepcopy(self.data), self.dirty
                    if not self.spend_lapis(price):
                        return spec
                    try:
                        d = self.data['jp_explore']['decks'][str(deck_no)]
                        d['release_until'] = float(max(now, float(d.get('release_until') or 0.0)) + seconds)
                        self.dirty = True
                        out = dict(spec) if isinstance(spec, dict) else {}
                        out.update(_explore_tags(self, now))
                        out['3oU9Ktb7'] = [self._team_row()]
                        out['J3pAG0I5'] = [{
                            'T7sah9rc': str(self.currencies['lapis_free']),
                            'cb3WmiD0': str(self.currencies['lapis_paid']),
                        }]
                        return out
                    except Exception:  # noqa: BLE001
                        self.data, self.dirty = before_data, before_dirty
                        return spec
            return orig_shop_use(self, spec, reply_id=reply_id, plaintext=plaintext)

        apply_shop_use_explore._jp_explore_wrapped = True
        ps.PlayerState.apply_shop_use = apply_shop_use_explore

    if not getattr(ps.PlayerState.drop_units, '_jp_explore_wrapped', False):
        orig_drop_units = ps.PlayerState.drop_units

        def drop_units_explore(self, ids):
            removed = orig_drop_units(self, ids)
            if removed:
                wanted = {str(i) for i in removed}
                decks = ((self.data.get('jp_explore') or {}).get('decks') or {})
                for d in decks.values():
                    if isinstance(d, dict) and d.get('units'):
                        kept = [u for u in d['units'] if str(u) not in wanted]
                        if len(kept) != len(d['units']):
                            d['units'] = kept
                            self.dirty = True
            return removed

        drop_units_explore._jp_explore_wrapped = True
        ps.PlayerState.drop_units = drop_units_explore

    if not getattr(sh.deployed_unit_ids, '_jp_explore_wrapped', False):
        orig_deployed = sh.deployed_unit_ids

        def deployed_unit_ids_explore(player):
            ids = set(orig_deployed(player) or ())
            now = _now()
            decks = ((player.data.get('jp_explore') or {}).get('decks') or {})
            for d in decks.values():
                if not isinstance(d, dict):
                    continue
                if int(d.get('state') or IDLE) != IDLE or _deck_released(d, now):
                    for u in (d.get('units') or []):
                        ids.add(str(u))
            return ids

        deployed_unit_ids_explore._jp_explore_wrapped = True
        sh.deployed_unit_ids = deployed_unit_ids_explore
        ea.deployed_unit_ids = deployed_unit_ids_explore

    if not getattr(ps.PlayerState._team_row, '_jp_explore_wrapped', False):
        orig_team_row = ps.PlayerState._team_row

        def _team_row_with_explore_bonus(self):
            row = orig_team_row(self)
            if _int(row.get('i6qUd7bG'), 0) < FIXED_TRUST_BONUS_DAYS:
                row['i6qUd7bG'] = str(FIXED_TRUST_BONUS_DAYS)
            return row

        _team_row_with_explore_bonus._jp_explore_wrapped = True
        ps.PlayerState._team_row = _team_row_with_explore_bonus

    _installed = True
    print('JP explore: 5 endpoints, 10 areas, UserExploreInfo (2J1wCyhQ), ExploreScheduleMst (w46Zt1MT), shop 70',
          flush=True)
