"""Check generated JP banner prices, currency preservation, preview membership and runtime policy."""
import argparse
import importlib.util
import json
import os
from pathlib import Path
from types import SimpleNamespace

ROOT = Path(__file__).resolve().parents[1]
os.environ.setdefault('MST_DIR', str(ROOT / 'build/out/jp_offline/engine/static/mst_decoded'))


def costs(value):
    if isinstance(value, dict):
        if 'kind' in value and 'amount' in value:
            yield value
        for item in value.values():
            yield from costs(item)
    elif isinstance(value, list):
        for item in value:
            yield from costs(item)


def jp_units():
    merged_mst = ROOT / 'build/out/v020_gl_port/static/mst_decoded/F_UNIT_MST.ndjson'
    if merged_mst.is_file():
        rows = []
        with merged_mst.open(encoding='utf-8') as fh:
            for ln in fh:
                ln = ln.strip()
                if ln:
                    rows.append(json.loads(ln))
        return rows
    import sys
    sys.path.insert(0, str(ROOT / 'build'))
    import make_jp_banners as M
    return M.jp_masters()[0]


TICKET_BOUND_BANNERS = frozenset({
    '99210005', '99210007', '99210008', '99210009', '99210010',
    '99210012', '99210013', '99211003', '99211010',
    '99920006', '99920024', '99920030', '99920037',
})


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--before', type=Path)
    parser.add_argument('--overlay', type=Path, default=ROOT / 'build/engine_overlay')
    args = parser.parse_args()
    overlay = args.overlay
    banners = json.loads((overlay / 'gacha_authored.json').read_text(encoding='utf-8'))['banners']
    by_id = {str(b['id']): b for b in banners}
    lapis = [c for c in costs(banners) if c['kind'] == 'lapis']
    assert lapis and any(c['amount'] == 500 for c in lapis) and all(c['amount'] > 1 for c in lapis), 'expected real lapis costs'
    assert len(banners) == 61, f'expected 61 seasonal banners, got {len(banners)}'
    by_tab = {}
    for b in banners:
        by_tab.setdefault(b.get('tab_group'), []).append(str(b['id']))
    assert len(by_tab.get('ffbe', [])) == 18, by_tab.get('ffbe')
    assert len(by_tab.get('ff_series', [])) == 22, len(by_tab.get('ff_series', []))
    assert len(by_tab.get('collaborations', [])) == 21, len(by_tab.get('collaborations', []))
    assert TICKET_BOUND_BANNERS <= set(by_id), f'missing ticket-bound banners: {sorted(TICKET_BOUND_BANNERS - set(by_id))}'
    assert '99920026' not in by_id, 'legacy standalone Rico banner 99920026 should be merged into 99100014'
    assert by_tab['ffbe'][-1] == '99100014', f'expected 99100014 last in ffbe tab, got {by_tab["ffbe"][-1]}'
    checked = 0
    if args.before:
        before = json.loads(args.before.read_text(encoding='utf-8'))['banners']
        for b in before:
            if str(b['id']) not in by_id:
                continue
            other = lambda value: [c for c in costs(value) if c['kind'] != 'lapis']
            assert other(b) == other(by_id[str(b['id'])]), ('other currency changed', b['id'])
            checked += 1
    for b in banners:
        if isinstance(b.get('pool'), list) and 'preview_units' in b:
            pool = {str(u['unit_id']) for u in b['pool']}
            assert set(b['preview_units']) <= pool, ('preview outside pool', b['id'])
            assert len(b['preview_units']) <= 12, ('preview exceeds 12', b['id'], len(b['preview_units']))
        bp = b.get('banner_pool') if isinstance(b.get('banner_pool'), list) else []
        if str(b['id']) != '99100014' and bp:
            assert len(bp) >= 4, ('micro banner < 4 units', b['id'], len(bp))
            assert max(int(u['rarity']) for u in bp) >= 5, ('rare banner max_rarity < 5', b['id'])
    units = {r['3HriTp6B']: r for r in jp_units()}
    story_protags = {
        uid for uid, u in units.items()
        if str(u.get('9mu4boy7') or '') == '' and str(u.get('u18nfD7p') or '0') == '0'
    }
    import sys
    sys.path.insert(0, str(ROOT / 'build'))
    import make_jp_banners as M
    for b in banners:
        pool_entries = b.get('pool') if isinstance(b.get('pool'), list) else []
        rate_sum = sum(float(u['rate']) for u in pool_entries)
        assert abs(rate_sum - 1.0) <= 1e-6, ('rate sum != 1.0', b['id'], rate_sum)
        kind = (b.get('cost') or {}).get('kind')
        for u in pool_entries:
            uid = str(u['unit_id'])
            assert uid in units, ('unit missing from F_UNIT_MST', b['id'], uid)
            assert uid not in M.ID_CONFLICT, ('JP/GL id conflict in pool', b['id'], uid)
            assert uid not in story_protags, ('story protagonist in pool', b['id'], uid)
            assert str(units.get(uid, {}).get('A86KwrGh', '1')) != '0', ('non-collectible unit in pool', b['id'], uid)
            if kind == 'lapis':
                assert int(units[uid]['9fW0TePj']) >= 3, ('1★/2★ unit in paid lapis pool', b['id'], uid)

    fp = by_id['99100014']
    assert fp.get('type') == 'friend' and fp.get('tab_group') == 'ffbe', fp
    assert fp.get('cost') == {'kind': 'friend_point', 'amount': 200}, fp.get('cost')
    sec = fp.get('secondary_offer') or {}
    assert sec.get('cost') == {'kind': 'friend_point', 'amount': 2000} and sec.get('draws') == 10, sec
    assert fp.get('ticket_group_id') is None and fp.get('preview_units') == [], fp
    fp_ids = [str(u['unit_id']) for u in fp['pool']]
    fp_rar = {}
    for uid in fp_ids:
        r = int(units[uid]['9fW0TePj'])
        assert r in (1, 2), ('unexpected rarity in friend point banner', uid, r)
        fp_rar[r] = fp_rar.get(r, 0) + 1
    assert len(fp_ids) == 26 and fp_rar == {1: 10, 2: 16}, (len(fp_ids), fp_rar)
    assert '256000101' in fp_ids, 'expected Rico (256000101) in 99100014 friend point pool'

    # No Global-only id anywhere a banner can name one (field units, bonus / box / reward-pool rewards).
    universe = M.jp_universe() | set(units)
    def reward_ids(value):
        if isinstance(value, dict):
            r = value.get('reward') if isinstance(value.get('reward'), dict) else value
            if 'kind' in r and 'id' in r and 'amount' not in r:
                yield str(r['id'])
            for v in value.values():
                yield from reward_ids(v)
        elif isinstance(value, list):
            for v in value:
                yield from reward_ids(v)
    for b in banners:
        for u in (b.get('community') or {}).get('unit_ids') or []:
            assert str(u) in universe and str(u) not in M.ID_CONFLICT, ('Global-only field unit', b['id'], u)
        for rid in reward_ids(b):
            assert rid in universe, ('Global-only reward', b['id'], rid)
    spec = importlib.util.spec_from_file_location('jp_gacha_policy', overlay / 'jp_gacha.py')
    policy = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(policy)
    assert policy.wire_type({'boxes': [{}]}, 7, lambda b, c: c) == 7, 'JP box moved off free tab'
    assert policy.wire_type({'cost': {'kind': 'lapis'}}, 50, lambda b, c: c) == 1, 'GL event type not filed on JP pay tab'
    assert policy.wire_type({}, 5, lambda b, c: c) == 5, 'step-up type changed'
    assert policy.wire_type({'cost': {'kind': 'item'}, 'tab': 'limited'}, 50, lambda b, c: c) == 0, 'ticket retained GL limited/pay tab'
    assert policy.wire_type(fp, 0, lambda b, c: c) == 1, '99100014 ffbe friend banner tab mismatch'
    assert policy.wire_type({'cost': {'kind': 'friend_point', 'amount': 200}}, 50, lambda b, c: c) == 0
    assert policy.normalize_ticket_rarity('4:95000000,5:5000000@2020-01-01 00:00:00#4:90000000,5:7000000,7:3000000') == '4'
    assert policy.normalize_ticket_rarity('5') == '5'
    assert policy.normalize_ticket_rarity('') == ''
    original = [
        {'id': '1', 'cost': {'kind': 'lapis', 'amount': 500}, 'draws': 1, 'preview_units': ['100000105'],
         'secondary_offer': {'cost': {'kind': 'lapis', 'amount': 5000}, 'draws': 11}},
        {'id': '2', 'cost': {'kind': 'lapis', 'amount': 500}, 'draws': 1, 'preview_units': [],
         'secondary_offer': {'cost': {'kind': 'lapis', 'amount': 5000}, 'draws': 11}},
        {'id': '60001', 'cost': None, 'ticket_group_id': 10010, 'preview_units': ['100000105']},
        {'id': '3', 'cost': {'kind': 'lapis', 'amount': 500}, 'steps': [{'cost': {'kind': 'lapis', 'amount': 2500}}]},
        fp,
    ]
    fake = SimpleNamespace(
        all_banners=lambda: original,
        gacha_field_units=lambda b: ['wrong fallback'],
        _gacha_detail_row=lambda b, art, detail_id, *a, **kw: {},
        gacha_secondary_detail_id=lambda b: str(int(b['id']) * 10 + 9),
        _gacha_cost_string=lambda c, d=1, i=0: '' if not c or c.get('kind') == 'free' else 'original',
    )
    policy.install(fake)
    norm = fake.all_banners()
    assert [c['amount'] for c in costs(norm[:-1])] == [500, 5000, 500, 5000, 500, 2500], 'lapis costs altered'
    assert norm[0]['gacha_layout'] == 1 and norm[0]['img_btn_primary'] == 'gacha_btns_gold_1'
    assert norm[0]['secondary_offer']['img_btn'] == 'gacha_btns_gold_11'
    assert norm[1]['gacha_layout'] == 0 and norm[1]['img_btn_primary'] == 'gacha_btn_r'
    assert norm[1]['secondary_offer']['img_btn'] == 'gacha_btn_r_multi'
    assert norm[2]['gacha_layout'] == 0 and norm[2]['img_btn_primary'] == 'gacha_btn_r'
    assert norm[3]['gacha_layout'] == 2
    assert norm[4]['gacha_layout'] == 0 and norm[4]['img_btn_primary'] == 'gacha_btn_n'
    assert norm[4]['secondary_offer']['img_btn'] == 'gacha_btn_n2'
    assert 'gacha_layout' not in original[0], 'runtime policy mutated cached original'
    assert fake.gacha_field_units({'preview_units': []}) == [], 'empty preview fell back'
    assert fake.gacha_field_units({}) == ['wrong fallback'], 'legacy behavior changed'
    assert fake._gacha_cost_string({'kind': 'free'}) == '50:1:0:1', 'free JP cost map empty'
    assert fake._gacha_cost_string(None) == '', 'ticket-only empty cost rewritten'
    assert fake._gacha_cost_string({'kind': 'item', 'amount': 1}) == 'original', 'item protocol changed'
    print(f'PASS: {len(banners)} seasonal banners ({len(by_tab["ffbe"])} ffbe / '
          f'{len(by_tab["ff_series"])} ff_series / {len(by_tab["collaborations"])} collabs), '
          f'{len(lapis)} lapis costs, 99100014 friend banner (26 units), {checked} comparisons; policy OK')


if __name__ == '__main__':
    main()
