"""3탭(FFBE·FF시리즈·콜라보) 소환 배너의 풀과 확률을 정책에 맞춰 재구성한다(2026-11-19).

정책:
  1. 자체 저레어 보유 본편/오리지널 배너 (공용 풀 없음, 자체 유닛 100%):
     - FFBE 초기/오리지널 4개(99100001, 99100002, 99100012, 99100013)
     - 자체 low(★1~★4) 유닛을 보유한 FF 시리즈 17개
     - 등급 비율: low(★1-4) 55% / mid(★5-6) 30% / high(NV ★7) 15% (보유 등급만 재정규화)
  2. FF 외전 저레어 공유 배너 (같은 작품군 저레어만 베이스로 사용):
     - CCFF7(99211012) <- FFVII(99210007) low 풀(3종)
     - FFX-2(99211004) <- FFX(99210010) low 풀(6종)
  3. 콜라보 전체(44개) · FFBE 중후기/테마(9개) · 기타 저레어 미보유 FF시리즈(FF16, FFBE 환영전쟁):
     - 공용 저레어 풀: 오리지널 I(99100012) + II(99100013)의 기본 ★3·★4 49종만 사용
     - 배너 보유 등급 조합(FILLER_BANNER_TIERS)별 배너 몫을 배정하고 나머지를 베이스 풀에 균등 분배

배너 원래 유닛은 'banner_pool'에 보관하고 다시 실행하면 그것에서 새로 계산한다(재실행 가능).
순서: make_jp_season_banners.py -> (make_jp_stepup_banners.py) -> 이 스크립트.
"""
import collections
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
PATH = ROOT / 'build/engine_overlay/gacha_authored.json'

COMMON_RARITIES = (3, 4)
ORIG_LOW_BANNER_IDS = ('99100012', '99100013')
EXPECTED_ORIG_LOW_COUNT = 49
PURE_SELF_FFBE_IDS = frozenset({'99100001', '99100002', '99100015', '99100012', '99100013'})
PARENT_LOW_BANNER_MAP = {
    '99211012': '99210007',  # CCFF7 <- FFVII
    '99211004': '99210010',  # FFX-2 <- FFX
}

SELF_TIERS = {'low': 0.55, 'mid': 0.30, 'high': 0.15}
FRIEND_RARITY_WEIGHTS = {1: 0.50, 2: 0.50}
FILLER_BANNER_TIERS = {
    ('high', 'low', 'mid'): {'low': 0.25, 'mid': 0.30, 'high': 0.15},
    ('high', 'mid'): {'mid': 0.30, 'high': 0.15},
    ('low', 'mid'): {'low': 0.30, 'mid': 0.35},
    ('high', 'low'): {'low': 0.25, 'high': 0.25},
    ('high',): {'high': 0.30},
    ('mid',): {'mid': 0.35},
    ('low',): {'low': 0.40},
}


def tier(r):
    """Map base rarity to 'low' (<=4), 'mid' (5-6), or 'high' (NV >=7)."""
    return 'low' if r <= 4 else 'mid' if r <= 6 else 'high'


def extract_orig_low_pool(by_id):
    """Collect the 49 base ★3-★4 FFBE original units from 99100012 and 99100013."""
    pool = {}
    for bid in ORIG_LOW_BANNER_IDS:
        assert bid in by_id, f'missing original low source banner {bid}'
        for p in by_id[bid]['banner_pool']:
            r = int(p['rarity'])
            if r in COMMON_RARITIES:
                pool[str(p['unit_id'])] = r
    assert len(pool) == EXPECTED_ORIG_LOW_COUNT, (
        f'expected {EXPECTED_ORIG_LOW_COUNT} ffbe_orig_low units, got {len(pool)}'
    )
    return pool


def extract_parent_low_pools(by_id):
    """Collect 'low' tier units from parent FF series banners for spin-offs lacking low units."""
    pools = {}
    for child_id, parent_id in PARENT_LOW_BANNER_MAP.items():
        assert parent_id in by_id, f'missing parent banner {parent_id} for {child_id}'
        low_pool = {
            str(p['unit_id']): int(p['rarity'])
            for p in by_id[parent_id]['banner_pool']
            if tier(int(p['rarity'])) == 'low'
        }
        assert low_pool, f'empty parent low pool on {parent_id}'
        pools[child_id] = low_pool
    return pools


def compute_banner_pool(banner, orig_low, parent_low_pools):
    """Build weighted gacha pool entries and category label for one banner."""
    by_tier = collections.defaultdict(list)
    for p in banner['banner_pool']:
        by_tier[tier(int(p['rarity']))].append(p)

    bid = str(banner['id'])
    src_id = str(banner.get('stepup_source') or bid)
    tg = banner.get('tab_group') or banner.get('season')
    is_friend = (src_id == '99100014' or str(banner.get('type')) == 'friend')
    is_pure_self = (
        (tg == 'ffbe' and src_id in PURE_SELF_FFBE_IDS)
        or (tg == 'ff_series' and 'low' in by_tier)
    )

    rates = collections.defaultdict(float)
    rarity = {}

    if is_friend:
        by_rar = collections.defaultdict(list)
        for p in banner['banner_pool']:
            by_rar[int(p['rarity'])].append(p)
        total_w = sum(FRIEND_RARITY_WEIGHTS[r] for r in by_rar)
        assert total_w > 0, (bid, 'empty friend rarities')
        for r, items in by_rar.items():
            share = FRIEND_RARITY_WEIGHTS[r] / total_w
            for p in items:
                uid = str(p['unit_id'])
                rates[uid] += share / len(items)
                rarity[uid] = int(p['rarity'])
        mode = 'friend'
    elif is_pure_self:
        total_w = sum(SELF_TIERS[t] for t in by_tier)
        assert total_w > 0, (bid, 'empty pure self tiers')
        for t, items in by_tier.items():
            share = SELF_TIERS[t] / total_w
            for p in items:
                uid = str(p['unit_id'])
                rates[uid] += share / len(items)
                rarity[uid] = int(p['rarity'])
        mode = 'self'
    else:
        tkey = tuple(sorted(by_tier))
        assert tkey in FILLER_BANNER_TIERS, (bid, banner.get('name'), f'unexpected tier set {tkey}')
        tier_w = FILLER_BANNER_TIERS[tkey]
        for t, items in by_tier.items():
            share = tier_w[t] / len(items)
            for p in items:
                uid = str(p['unit_id'])
                rates[uid] += share
                rarity[uid] = int(p['rarity'])
        filler = parent_low_pools.get(src_id, orig_low)
        filler_share = 1.0 - sum(tier_w.values())
        assert filler_share > 0 and filler, (bid, filler_share, len(filler))
        for uid, r in filler.items():
            rates[uid] += filler_share / len(filler)
            rarity[uid] = r
        mode = 'parent' if src_id in parent_low_pools else 'orig_low'

    pool = sorted(
        ({'unit_id': u, 'rarity': rarity[u], 'rate': rates[u]} for u in rates),
        key=lambda e: (-e['rarity'], e['unit_id']),
    )
    total_rate = sum(e['rate'] for e in pool)
    assert abs(total_rate - 1.0) < 1e-9, (bid, total_rate)
    return pool, mode, tuple(sorted(by_tier))


def main():
    """Load gacha_authored.json, recompute all banner pools, and write back."""
    doc = json.loads(PATH.read_text(encoding='utf-8'))
    banners = doc['banners']
    for b in banners:
        if 'banner_pool' not in b:
            b['banner_pool'] = b['pool']

    by_id = {str(b['id']): b for b in banners if 'stepup_source' not in b}
    orig_low = extract_orig_low_pool(by_id)
    parent_low_pools = extract_parent_low_pools(by_id)

    tier_report = collections.Counter()
    mode_report = collections.Counter()
    for b in banners:
        pool, mode, tkey = compute_banner_pool(b, orig_low, parent_low_pools)
        b['pool'] = pool
        mode_report[mode] += 1
        tier_report[tkey] += 1

    PATH.write_text(json.dumps(doc, ensure_ascii=False, separators=(',', ':')), encoding='utf-8')
    print(
        'banners', len(banners),
        'orig_low', len(orig_low), dict(collections.Counter(orig_low.values())),
        'modes', dict(mode_report),
        'tier sets', dict(tier_report),
    )


if __name__ == '__main__':
    main()
