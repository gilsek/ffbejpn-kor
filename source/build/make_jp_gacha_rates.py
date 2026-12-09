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
    '99211012': '99210007',
    '99211004': '99210010',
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
    return 'low' if r <= 4 else 'mid' if r <= 6 else 'high'


def extract_orig_low_pool(by_id):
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
