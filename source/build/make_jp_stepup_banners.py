import copy
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
PATH = ROOT / 'build/engine_overlay/gacha_authored.json'
SOURCES = ['99920024', '99920037', '99111001']
ENABLED = False
ID_PREFIX = '9993'
TEST_COST = {'kind': 'lapis', 'amount': 500}
STEPUP_LAYOUT = 0
MOG_MESSAGE = '스텝마다 보너스를 받을 수 있어쿠포!'
STEPS = [
    {'draws': 11},
    {'draws': 11},
    {'draws': 11, 'guarantee': {'rarity': 5, 'count': 1}},
    {'draws': 11},
    {'draws': 11, 'guarantee': {'rarity': 7, 'count': 1}},
]

FREE = {'kind': 'free', 'amount': 0}
STEP_OVERRIDES = {
    '99920037': {
        'lap_limit': 3,
        'steps': [
            {'draws': 11, 'guarantee': {'rarity': 5, 'count': 1}, 'orig_cost': 2500},
            {'draws': 11, 'guarantee': {'rarity': 5, 'count': 3}, 'orig_cost': 3000},
            {'draws': 11, 'guarantee': {'rarity': 7, 'count': 1}},
            {'draws': 11, 'cost': FREE, 'orig_cost': 0},
            {'draws': 11},
            {'draws': 11, 'guarantee': {'rarity': 7, 'count': 1}},
        ],
    },
}


def make(src):
    b = copy.deepcopy(src)
    for k in ('secondary_offer', 'detail_id', 'draws', 'cost', 'gacha_layout', 'preview_units'):
        b.pop(k, None)
    b['id'] = ID_PREFIX + str(src['id'])[4:]
    b['type'] = 'step'
    b['name'] = str(src['name']) + ' 스텝업'
    over = STEP_OVERRIDES.get(str(src['id']), {})
    b['steps'] = [dict(s, cost=dict(s.get('cost') or TEST_COST)) for s in over.get('steps', STEPS)]
    b['lap_limit'] = over.get('lap_limit', 0)
    b['stepup_source'] = str(src['id'])
    b['stepup_layout'] = STEPUP_LAYOUT
    b['mog_message'] = MOG_MESSAGE
    if src.get('preview_units'):
        b['preview_units'] = list(src['preview_units'])
    return b


def main():
    doc = json.loads(PATH.read_text(encoding='utf-8'))
    banners = [b for b in doc['banners'] if 'stepup_source' not in b]
    by_id = {str(b['id']): b for b in banners}
    added = []
    for sid in (SOURCES if ENABLED else []):
        src = by_id.get(sid)
        if not src:
            print('missing source', sid)
            continue
        if not any(int(p.get('rarity') or 0) >= 7 for p in src.get('pool', [])):
            print('skip (no NV in pool)', sid)
            continue
        added.append(make(src))
    doc['banners'] = banners + added
    PATH.write_text(json.dumps(doc, ensure_ascii=False, separators=(',', ':')), encoding='utf-8')
    for b in added:
        print(b['id'], b['name'], b['season'], len(b['steps']), 'steps')


if __name__ == '__main__':
    main()
