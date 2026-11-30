"""Arena 5-unit opponent generator (local dummy tiers 0.80..1.50 + remote player 2.00x hook).

Produces standardized 5-unit Arena opponents for offline play and provides a
RemotePlayerProvider + HybridOpponentMixer extension point so future server
snapshots can mix real players (2.00x lucky bonus) into the dummy pool.
"""
from __future__ import annotations

import json
import os
import random
import secrets

PLAYER_BONUS_RATE = 200  # 2.00x lucky bonus for real player snapshots (hundredths)
DEFAULT_CANDIDATE_COUNT = 12
DEFAULT_PLAYER_RATIO = 0.25

FFBE_THEME_NAMES = (
    '그랑셰르트 기사단',
    '라피스 수호대',
    '알드르 친위대',
    '여섯 맹걸',
    '헤스의 현자',
    '크리스탈의 의지',
    '팔라디아 원정대',
    '초코보 목장주',
    '모그리 왕국',
    '비공정 선장',
    '차원의 틈새지기',
    '별의 사자',
    '환수 소환사',
    '어둠의 베리어스',
    '빛의 전사들',
    '로열 가드',
    '미실디아 마도사',
    '조르다드 반란군',
    '그로노아 대장장이',
    '베히모스 토벌대',
    '오메가 연구소',
    '바하무트 수호자',
    '아크마도사 길드',
    '창성의 영웅',
    '라피스 방랑자',
    '에스퍼 계약자',
    '성검의 계승자',
    '환영의 기사',
    '리바이어선 해적단',
    '시바의 빙결단',
    '이프리트의 불꽃',
    '라무의 뇌명',
)

KR_USER_NAMES = (
    '라피스거지',
    '무지개기원',
    '일일5승만',
    '초코보타고퇴근',
    '아레나출근러',
    '가챠폭사',
    '트마작중',
    '오늘도화이팅',
    '복귀유저입니다',
    '즐겜러',
    '올클기원',
    '체인이안돼요',
    '자동전투중',
    '랭크업가즈아',
    '뉴비살려줘',
    '모그리귀여워',
)

# 5 rating brackets keyed by minimum Arena points (UbQ26oH4):
# Each sub-tier: (rate_min, rate_max, rarities, lv_min, lv_max, rank_min, rank_max, eq_cap, ab_cap, comment)
_BRACKETS = (
    (30_000, 'master', (
        (80, 95, ('7',), 90, 110, 110, 150, 1, 1, '가볍게 몸풀기 중'),
        (100, 120, ('7',), 105, 120, 140, 180, 3, 2, '마스터 리그 도전'),
        (125, 150, ('7',), 120, 130, 170, 220, 6, 4, '전력 5인 파티 출격'),
    )),
    (15_000, 'crystal', (
        (80, 95, ('6',), 80, 100, 85, 120, 0, 0, '크리스탈 리그 진입'),
        (100, 120, ('7',), 85, 105, 100, 145, 1, 1, '아레나 랭킹 도전 중'),
        (125, 150, ('7',), 100, 115, 120, 165, 2, 2, '상위권 도약 준비'),
    )),
    (6_000, 'gold', (
        (80, 95, ('5',), 50, 70, 50, 80, 0, 0, '가볍게 한 판!'),
        (100, 120, ('6',), 65, 85, 65, 100, 0, 0, '골드 리그 순항 중'),
        (125, 150, ('6', '7'), 75, 95, 80, 120, 0, 0, '상위 리그 도전'),
    )),
    (2_000, 'silver', (
        (80, 95, ('4',), 25, 40, 25, 45, 0, 0, '가볍게 한 판!'),
        (100, 120, ('4', '5'), 35, 55, 35, 60, 0, 0, '실버 리그 도전 중'),
        (125, 150, ('5', '6'), 45, 65, 45, 75, 0, 0, '승급전 준비 중'),
    )),
    (0, 'bronze', (
        (80, 95, ('3',), 5, 15, 5, 15, 0, 0, '아레나 첫 걸음!'),
        (100, 120, ('3', '4'), 12, 25, 12, 25, 0, 0, '가볍게 한 판!'),
        (125, 150, ('4', '5'), 20, 35, 20, 38, 0, 0, '초반 랭킹 도전'),
    )),
)

_POOLS_BY_RARITY_CACHE: dict[str, list[dict]] | None = None


def _rand_range(lo: int, hi: int) -> int:
    return lo if hi <= lo else lo + secrets.randbelow(hi - lo + 1)


def _clean_name(name: str) -> str:
    cleaned = str(name or '').replace(':', ' ').replace(',', ' ').strip()
    return cleaned or '라피스 수호대'


def _load_pools_by_rarity() -> dict[str, list[dict]]:
    """Load and cache playable JP units grouped by rarity ('3'..'6' from F_UNIT_MST, '7' from catalog)."""
    global _POOLS_BY_RARITY_CACHE
    if _POOLS_BY_RARITY_CACHE is not None:
        return _POOLS_BY_RARITY_CACHE

    from player_state import UNIT_KEY, _load_ndjson, limit_burst, unit_mst, unit_stats

    pools: dict[str, list[dict]] = {'3': [], '4': [], '5': [], '6': [], '7': []}

    # '7' (NV/NV+): catalog units with BiS gear/abilities
    here = os.path.dirname(os.path.abspath(__file__))
    path = os.path.join(here, 'jp_friend_catalog.json')
    try:
        with open(path, encoding='utf-8') as fh:
            raw = json.load(fh)
    except Exception:  # noqa: BLE001
        raw = {}
    if not isinstance(raw, dict):
        raw = {}

    for entry in raw.get('units') or ():
        if not isinstance(entry, dict):
            continue
        try:
            mid = str(entry.get('master_id') or '')
            if not mid or unit_mst(mid) is None:
                continue
            lv = max(1, int(entry.get('level') or 120))
            if not any(unit_stats(mid, lv)):
                continue
            lb = max(int(entry.get('lb_level') or 0), 1 if limit_burst(mid) else 0)
            pools['7'].append({
                'master_id': mid,
                'level': lv,
                'lb_level': lb,
                'equipment': [str(x) for x in (entry.get('equipment') or ())[:6]],
                'abilities': [str(x) for x in (entry.get('abilities') or ())[:4]],
            })
        except (TypeError, ValueError):
            continue

    # '3'..'6': playable non-enhancer JP units (< 900_000_000)
    units_mst = _load_ndjson('F_UNIT_MST.ndjson', UNIT_KEY)
    for mid, row in units_mst.items():
        if not str(mid).isdigit() or int(mid) >= 900_000_000:
            continue
        rar = str(row.get('9fW0TePj') or '')
        if rar not in ('3', '4', '5', '6'):
            continue
        if not any(unit_stats(mid, 10)):
            continue
        pools[rar].append({
            'master_id': str(mid),
            'level': 100,
            'lb_level': 1 if limit_burst(mid) else 0,
            'equipment': [],
            'abilities': [],
        })

    if not pools['7']:
        pools['7'] = list(pools['6'] or pools['5'])

    _POOLS_BY_RARITY_CACHE = pools
    return pools


def _select_bracket(player_points: int):
    pts = max(0, int(player_points or 0))
    for min_pts, name, tiers in _BRACKETS:
        if pts >= min_pts:
            return name, tiers
    return _BRACKETS[-1][1], _BRACKETS[-1][2]


def _sample_distinct(items: list, k: int) -> list:
    if not items:
        return []
    if len(items) >= k:
        indices = list(range(len(items)))
        for i in range(k):
            j = i + secrets.randbelow(len(indices) - i)
            indices[i], indices[j] = indices[j], indices[i]
        return [items[idx] for idx in indices[:k]]
    return [items[secrets.randbelow(len(items))] for _ in range(k)]


def _pick_names(count: int) -> list[str]:
    """Pick unique display names: ~78% FFBE theme, ~22% Korean user nicknames."""
    ffbe = list(FFBE_THEME_NAMES)
    kr = list(KR_USER_NAMES)
    for pool in (ffbe, kr):
        for i in range(len(pool) - 1, 0, -1):
            j = secrets.randbelow(i + 1)
            pool[i], pool[j] = pool[j], pool[i]

    names: list[str] = []
    for i in range(count):
        use_kr = (secrets.randbelow(100) < 22 and kr) or not ffbe
        if use_kr and kr:
            names.append(kr.pop())
        elif ffbe:
            names.append(ffbe.pop())
        else:
            names.append(f'라피스 도전자 {i + 1}')
    return names


def _compute_opponent_points(player_points: int, rate: int) -> int:
    base_pts = max(250, int(player_points or 0))
    scaled = int(round(base_pts * ((max(50, int(rate or 100)) / 100.0) ** 1.35)))
    return max(10, scaled + _rand_range(0, 4))


class LocalDummyProvider:
    """Generates 5-unit dummy Arena opponents scaled by the player's Arena points."""

    def generate(
        self,
        count: int = DEFAULT_CANDIDATE_COUNT,
        player_points: int = 0,
    ) -> list[dict]:
        pools = _load_pools_by_rarity()
        _, tiers = _select_bracket(player_points)
        names = _pick_names(count)
        base_id = 910_000_000 + secrets.randbelow(80_000_000)
        out: list[dict] = []

        for idx in range(count):
            rate_lo, rate_hi, rarities, lv_lo, lv_hi, rank_lo, rank_hi, eq_cap, ab_cap, comment = tiers[idx % len(tiers)]
            tier_pool: list[dict] = []
            for r in rarities:
                tier_pool.extend(pools.get(r) or ())
            if not tier_pool:
                tier_pool = pools.get('7') or []
            if not tier_pool:
                continue

            opp_id = str(base_id + idx)
            opp_id_int = int(opp_id)
            chosen = _sample_distinct(tier_pool, 5)
            party: list[dict] = []
            for slot, src in enumerate(chosen):
                lv = min(src['level'], _rand_range(lv_lo, lv_hi)) if eq_cap >= 6 else _rand_range(lv_lo, lv_hi)
                lb = 1 if (lv_hi < 120 and src['lb_level'] > 0) else src['lb_level']
                party.append({
                    'instance_id': str(opp_id_int * 10 + slot + 1),
                    'master_id': src['master_id'],
                    'level': lv,
                    'lb_level': lb,
                    'equipment': list(src['equipment'][:eq_cap]),
                    'abilities': list(src['abilities'][:ab_cap]),
                })

            rate = _rand_range(rate_lo, rate_hi)
            opp_points = _compute_opponent_points(player_points, rate)
            opp_rank_order = compute_player_rank(opp_points)

            out.append({
                'opponent_id': opp_id,
                'source': 'dummy',
                'display_name': _clean_name(names[idx]),
                'rank': _rand_range(rank_lo, rank_hi),
                'points': opp_points,
                'rank_order': opp_rank_order,
                'emblem_id': 0,
                'rate': rate,
                'comment': comment,
                'party': party,
            })

        # Shuffle display order so tiers and rates are naturally mixed.
        for i in range(len(out) - 1, 0, -1):
            j = secrets.randbelow(i + 1)
            out[i], out[j] = out[j], out[i]
        return out


class RemotePlayerProvider:
    """Extension hook for future server-backed real player Arena defense squads."""

    def fetch(self, count: int = 4) -> list[dict]:
        return []


def normalize_remote_player(raw: dict) -> dict | None:
    """Normalize a future server player defense snapshot into the standard 5-unit schema."""
    if not isinstance(raw, dict):
        return None
    opp_id = str(raw.get('opponent_id') or raw.get('friend_id') or '')
    if not opp_id.isdigit():
        return None
    party_in = [u for u in (raw.get('party') or ()) if isinstance(u, dict) and str(u.get('master_id') or '').isdigit()]
    if not party_in:
        return None
    while len(party_in) < 5:
        party_in.append(dict(party_in[len(party_in) % len(party_in)]))

    opp_id_int = int(opp_id)
    party = []
    for slot, u in enumerate(party_in[:5]):
        party.append({
            'instance_id': str(u.get('instance_id') or (opp_id_int * 10 + slot + 1)),
            'master_id': str(u['master_id']),
            'level': max(1, int(u.get('level') or 120)),
            'lb_level': max(0, int(u.get('lb_level') or 0)),
            'equipment': [str(x) for x in (u.get('equipment') or ())[:6]],
            'abilities': [str(x) for x in (u.get('abilities') or ())[:4]],
        })

    opp_points = max(10, int(raw.get('points') or _compute_opponent_points(0, PLAYER_BONUS_RATE)))
    opp_rank_order = int(raw.get('rank_order') or compute_player_rank(opp_points))
    return {
        'opponent_id': opp_id,
        'source': 'player',
        'display_name': _clean_name(raw.get('display_name') or '플레이어'),
        'rank': max(1, int(raw.get('rank') or 100)),
        'points': opp_points,
        'rank_order': opp_rank_order,
        'emblem_id': int(raw.get('emblem_id') or 0),
        'rate': PLAYER_BONUS_RATE,
        'comment': str(raw.get('comment') or '실제 플레이어 방어덱 (2.00배 보너스)'),
        'party': party,
    }


class HybridOpponentMixer:
    """Combines mostly local dummy opponents with occasional 2.00x remote players."""

    def __init__(
        self,
        dummy_provider: LocalDummyProvider | None = None,
        remote_provider: RemotePlayerProvider | None = None,
    ) -> None:
        self.dummy_provider = dummy_provider or LocalDummyProvider()
        self.remote_provider = remote_provider or RemotePlayerProvider()

    def pick_candidates(
        self,
        count: int = DEFAULT_CANDIDATE_COUNT,
        player_ratio: float = DEFAULT_PLAYER_RATIO,
        player_points: int = 0,
    ) -> list[dict]:
        players: list[dict] = []
        try:
            raw_players = self.remote_provider.fetch(count) or ()
        except Exception:  # noqa: BLE001 - network/server failure safely falls back to 100% dummy
            raw_players = ()

        max_players = max(1, int(count * player_ratio)) if raw_players else 0
        for raw in raw_players:
            norm = normalize_remote_player(raw)
            if norm is not None:
                players.append(norm)
                if len(players) >= max_players:
                    break

        dummies = self.dummy_provider.generate(
            max(0, count - len(players)),
            player_points=player_points,
        )
        combined = players + dummies
        for i in range(len(combined) - 1, 0, -1):
            j = secrets.randbelow(i + 1)
            combined[i], combined[j] = combined[j], combined[i]
        return combined


_DEFAULT_MIXER = HybridOpponentMixer()


def pick_candidates(
    count: int = DEFAULT_CANDIDATE_COUNT,
    player_points: int = 0,
) -> list[dict]:
    return _DEFAULT_MIXER.pick_candidates(count=count, player_points=player_points)


def candidate_row_string(opp: dict) -> str:
    """Serialize one opponent into Tr9m32i1 (TI6deE8P) 11-column candidate string."""
    leader = opp['party'][0]
    name = _clean_name(opp.get('display_name') or '')
    opp_points = int(opp.get('points') or 0)
    opp_rank = int(opp.get('rank_order') or 0)
    return ':'.join(map(str, (
        opp['opponent_id'],
        name,
        leader['master_id'],
        leader['level'],
        opp_points,
        opp_rank,
        opp['rank'],
        opp['rate'],
        opp['emblem_id'],
        0,
        0,
    )))


_LADDER_CACHE: dict[str, list[dict]] = {}


def _get_season_ladder(season_id: str = '496') -> list[dict]:
    """Build and cache a deterministic 120-entry dummy Arena ranking ladder for a season."""
    sid = str(season_id or '496')
    cached = _LADDER_CACHE.get(sid)
    if cached is not None:
        return cached

    rng = random.Random(f'exvkr_arena_ladder_{sid}')
    pools = _load_pools_by_rarity()
    all_names = list(FFBE_THEME_NAMES) + list(KR_USER_NAMES)
    rng.shuffle(all_names)

    ladder: list[dict] = []
    # Smoothly distributed points from ~35,000 down to ~15 across 120 dummy rankers
    for idx in range(120):
        if idx < 10:
            pts = int(35000 - idx * 1700 + rng.randint(-150, 150))
            rar_choices = ('7',)
            lv_lo, lv_hi = 120, 130
            rank_lo, rank_hi = 170, 220
            nv_ex = 3
        elif idx < 35:
            pts = int(17500 - (idx - 10) * 400 + rng.randint(-120, 120))
            rar_choices = ('6', '7')
            lv_lo, lv_hi = 100, 120
            rank_lo, rank_hi = 120, 169
            nv_ex = 2
        elif idx < 75:
            pts = int(7300 - (idx - 35) * 140 + rng.randint(-60, 60))
            rar_choices = ('5', '6')
            lv_lo, lv_hi = 60, 99
            rank_lo, rank_hi = 60, 119
            nv_ex = 0
        elif idx < 100:
            pts = int(1650 - (idx - 75) * 58 + rng.randint(-20, 20))
            rar_choices = ('4', '5')
            lv_lo, lv_hi = 30, 65
            rank_lo, rank_hi = 30, 65
            nv_ex = 0
        else:
            pts = max(10, int(195 - (idx - 100) * 9))
            rar_choices = ('3', '4')
            lv_lo, lv_hi = 10, 35
            rank_lo, rank_hi = 10, 35
            nv_ex = 0

        cand_pool: list[dict] = []
        for r in rar_choices:
            cand_pool.extend(pools.get(r) or ())
        if not cand_pool:
            cand_pool = pools.get('7') or []
        unit = rng.choice(cand_pool) if cand_pool else {'master_id': '100000105', 'level': 80}

        base_name = all_names[idx % len(all_names)]
        suffix_num = idx // len(all_names)
        name = _clean_name(base_name if suffix_num == 0 else f'{base_name} {suffix_num + 1}')

        ladder.append({
            'friend_id': str(900_000_100 + idx),
            'name': name,
            'unit_id': str(unit['master_id']),
            'unit_lv': min(int(unit.get('level') or 100), rng.randint(lv_lo, lv_hi)) if '7' in rar_choices else rng.randint(lv_lo, lv_hi),
            'points': max(10, pts),
            'team_lv': rng.randint(rank_lo, rank_hi),
            'emblem_id': 0,
            'nv_ex_lv': nv_ex if '7' in rar_choices else 0,
            'is_player': False,
        })

    ladder.sort(key=lambda r: -r['points'])
    _LADDER_CACHE[sid] = ladder
    return ladder


def compute_player_rank(points: int, season_id: str = '496') -> int:
    """Return 1-based Arena rank (0 when points <= 0 = unranked)."""
    pts = int(points or 0)
    if pts <= 0:
        return 0
    ladder = _get_season_ladder(season_id)
    return 1 + sum(1 for r in ladder if r['points'] > pts)


RANKING_REWARD_MESSAGE_KO = (
    '【주간 랭킹 보상 안내】\n'
    '■ 1위: 자보텐 엠페러 ×25, NV 확정 소환 티켓 ×3, ★5·NV 소환 티켓 ×3, 셀렉트 소환 티켓 ×10, 환광 ×350\n'
    '■ 2위~9위: 자보텐 엠페러 ×20, NV 확정 소환 티켓 ×3, ★5·NV 소환 티켓 ×3, 셀렉트 소환 티켓 ×10, 환광 ×300\n'
    '■ 10위~50위: 자보텐 엠페러 ×15, NV 확정 소환 티켓 ×3, ★5·NV 소환 티켓 ×3, 셀렉트 소환 티켓 ×6, 환광 ×200\n'
    '■ 51위~100위: 자보텐 엠페러 ×15, NV 확정 소환 티켓 ×3, ★5·NV 소환 티켓 ×3, 셀렉트 소환 티켓 ×6, 환광 ×150\n'
    '■ 101위~300위: 자보텐 엠페러 ×10, NV 확정 소환 티켓 ×2, ★5·NV 소환 티켓 ×3, 셀렉트 소환 티켓 ×6, 환광 ×100\n'
    '※ 상위 랭킹 구간 첫 진입 시 즉시 달성 보상이 지급되며, 매주 목요일 주간 정산 보상이 추가 지급됩니다.'
)


def format_ranking_reward_message(season_id: str = '496') -> str:
    """Return localized ranking reward summary text for RbRankingScene scroll area."""
    return RANKING_REWARD_MESSAGE_KO


def _serialize_ranking_entry(entry: dict) -> str:
    return ':'.join(map(str, (
        entry['friend_id'],
        _clean_name(entry['name']),
        entry['unit_id'],
        entry['unit_lv'],
        entry['points'],
        entry['rank_order'],
        entry['team_lv'],
        100,
        entry['emblem_id'],
        0,
        entry['nv_ex_lv'],
        0,
    )))


def build_ranking_lists(arena: dict, player, term: int = 1, req: dict | None = None) -> list[dict]:
    """Build YQN6zx3R rows for dispType '1', '2', and '3'."""
    sid = str((arena or {}).get('season_id') or '496')
    user = (arena or {}).get('user') or {}
    pts = int(user.get('UbQ26oH4') or 0)

    ladder = [dict(r) for r in _get_season_ladder(sid)]

    if pts > 0 and player is not None:
        lh = ((req or {}).get('LhVz6aD2') or [{}])[0] if isinstance(req, dict) else {}
        pdata = getattr(player, 'data', {}) or {}
        identity = pdata.get('identity') or {}
        profile = pdata.get('profile') or {}
        rank_info = pdata.get('rank') or {}

        pfid = None
        if hasattr(player, 'friend_id'):
            try:
                pfid = str(player.friend_id() or '')
            except Exception:  # noqa: BLE001
                pfid = None
        fid = str(pfid or lh.get('m3Wghr1j') or identity.get('friend_id') or identity.get('user_id') or '100000001')
        hname = _clean_name(lh.get('9qh17ZUf') or identity.get('handle_name') or 'Rain')
        team_lv = max(1, int(rank_info.get('level') or 1))
        emblem_id = int(profile.get('player_emblem_id') or 0)

        unit_id, unit_lv = '100000105', 1
        try:
            from exvius_arena import _party
            party = _party()
            if party:
                unit_id = str(party[0].get('master_id') or unit_id)
                unit_lv = max(1, int(party[0].get('level') or 1))
        except Exception:  # noqa: BLE001
            pass

        ladder.append({
            'friend_id': fid,
            'name': hname,
            'unit_id': unit_id,
            'unit_lv': unit_lv,
            'points': pts,
            'team_lv': team_lv,
            'emblem_id': emblem_id,
            'nv_ex_lv': 0,
            'is_player': True,
        })

    # Sort descending by points; player wins ties
    ladder.sort(key=lambda r: (-r['points'], 0 if r['is_player'] else 1))
    my_idx = None
    for idx, entry in enumerate(ladder, 1):
        entry['rank_order'] = idx
        if entry['is_player']:
            my_idx = idx - 1

    top_entries = ladder[:30]
    if my_idx is not None:
        lo = max(0, my_idx - 10)
        hi = min(len(ladder), my_idx + 13)
        around_entries = list(ladder[lo:hi])
        trailing = len(ladder) - (my_idx + 1)
        if trailing < 12:
            need = 12 - trailing
            last_entry = around_entries[-1] if around_entries else ladder[-1]
            last_rank = int(last_entry['rank_order'])
            last_pts = int(last_entry['points'])
            for k in range(1, need + 1):
                around_entries.append({
                    'friend_id': str(900_000_900 + k),
                    'name': _clean_name(KR_USER_NAMES[(k - 1) % len(KR_USER_NAMES)]),
                    'unit_id': '100000105',
                    'unit_lv': max(1, 20 - k),
                    'points': max(1, last_pts - k),
                    'rank_order': last_rank + k,
                    'team_lv': max(1, 20 - k),
                    'emblem_id': 0,
                    'nv_ex_lv': 0,
                    'is_player': False,
                })
    else:
        around_entries = ladder[-20:]

    disp1_entries = around_entries if my_idx is not None else top_entries
    return [
        {
            '3HbFrqo5': str(term),
            '8s9wNSpd': '1',
            'CLg9j1sh': ','.join(_serialize_ranking_entry(e) for e in disp1_entries),
        },
        {
            '3HbFrqo5': str(term),
            '8s9wNSpd': '2',
            'CLg9j1sh': ','.join(_serialize_ranking_entry(e) for e in around_entries),
        },
        {
            '3HbFrqo5': str(term),
            '8s9wNSpd': '3',
            'CLg9j1sh': ','.join(_serialize_ranking_entry(e) for e in top_entries),
        },
    ]


def build_all_ranking_lists(arena: dict, player, req: dict | None = None) -> list[dict]:
    """Build YQN6zx3R rows for both weekly (term=1) and monthly (term=3) rankings."""
    rows: list[dict] = []
    for term in (1, 3):
        rows.extend(build_ranking_lists(arena, player, term=term, req=req))
    return rows
