import collections, io, json, re, sys
from pathlib import Path

sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding='utf-8')
ROOT = Path(__file__).resolve().parents[1]
MST = ROOT / 'build/out/jp_offline/engine/static/mst_decoded'
OUT = ROOT / 'build/out/jp_offline/gacha_jp'
ART = json.loads((ROOT / 'build/jp_gacha_art.json').read_text(encoding='utf-8'))
TYPE4_END = '20220318'


def load(name):
    return [json.loads(l) for l in (MST / name).read_text(encoding='utf-8').splitlines() if l.strip()]


FAMILY = {11: 'friend', 41: 'free', 42: 'free', 43: 'free', 44: 'free', 50: 'lapis', 51: 'lapis',
          60: 'box', 61: 'step', 71: 'raid', 72: 'special', 77: 'gift', 78: 'box'}
RERUN = re.compile(r'復刻')
NOT_FREE = re.compile(r'半額|ラピス')


def kind_of(gid, name):
    k = FAMILY.get(gid // 1000)
    if k == 'free' and '無料' not in name and NOT_FREE.search(name):
        k = 'lapis'
    if k == 'lapis' and 'ステップアップ' in name:
        k = 'step'
    if k == 'lapis' and 'ボックス' in name:
        k = 'box'
    return k


def date_of(*texts):
    for t in texts:
        m = re.search(r'(20\d{6})', t or '')
        if m:
            return m.group(1)
    for t in texts:
        m = re.search(r'(?<!\d)2021(2\d\d)(?!\d)', t or '')
        if m:
            return '20211' + m.group(1)
    for t in texts:
        m = re.search(r'(20\d{2})/(\d{1,2})(?!\d)', t or '')
        if m:
            return f'{m.group(1)}{int(m.group(2)):02d}'
    return ''


def main():
    OUT.mkdir(parents=True, exist_ok=True)
    banners = load('F_BANNER_MST.ndjson')
    tickets = load('F_TICKET_MST.ndjson')
    effect_ids = {int(r['X1IuZnj2']) for r in load('F_GACHA_EFFECT_PATTERN_MST.ndjson')}
    imp = {r['2dfixko3']: r.get('G4L0YIB2', '') for r in load('F_IMPORTANT_ITEM_MST.ndjson')}
    items = {r['tL6G9egd']: r.get('G4L0YIB2', '') for r in load('F_ITEM_MST.ndjson')}
    units = load('F_UNIT_MST.ndjson')

    groups = collections.defaultdict(list)
    for t in tickets:
        groups[int(t['zF6QIY2r'])].append(t)

    def ticket_name(t):
        return (imp if t['89EvGKHx'] == '23' else items).get(t['tL6G9egd'], '')

    fam_min = {}
    for u in units:
        if str(u.get('A86KwrGh', '1')) == '0' or not str(u.get('9fW0TePj', '')).isdigit():
            continue
        fam_min[u['3HriTp6B'][:-1]] = min(int(u['9fW0TePj']), fam_min.get(u['3HriTp6B'][:-1], 99))
    name_units = collections.defaultdict(set)
    for u in units:
        uid, nm = u['3HriTp6B'], (u.get('G4L0YIB2') or '').strip()
        if len(nm) >= 2 and fam_min.get(uid[:-1], 0) >= 5:
            name_units[nm].add(uid[:-1])
    names_sorted = sorted(name_units, key=len, reverse=True)

    KANA = 'ァ-ヶー'
    def featured(text):
        hits, rest = [], text
        for nm in names_sorted:
            pat = re.escape(nm)
            if len(nm) <= 3:
                pat = f'(?<![{KANA}]){pat}(?![{KANA}])'
            rx = re.compile(pat)
            if rx.search(rest):
                hits.append(nm)
                rest = rx.sub('\0', rest)
        return hits

    jp_list_art = collections.defaultdict(list)
    for f in ART:
        d = date_of(f) if f.startswith('gacha_') else ''
        if d:
            jp_list_art[d].append(f)

    cat, skipped = [], collections.Counter()
    seen = set()
    for r in banners:
        if r['w2A76noc'] != '4' or not r['1X65WPLU'].isdigit():
            continue
        gid = int(r['1X65WPLU'])
        name = r.get('G4L0YIB2') or ''
        k = kind_of(gid, name)
        if not k:
            skipped[gid // 1000 if gid < 1000000 else gid // 100000 * 100] += 1
            continue
        if gid in seen:
            continue
        seen.add(gid)
        d = date_of(r.get('6Dgaqir0'), name)
        cat.append({'gacha_id': gid, 'source': 'banner_mst', 'name_ja': name, 'kind': k, 'date': d,
                    'rerun': bool(RERUN.search(name)),
                    'home_art': r.get('6Dgaqir0') or '', 'home_art_in_client': (r.get('6Dgaqir0') or '') in ART,
                    'list_art_same_day': sorted(jp_list_art.get(d, [])),
                    'ticket_group': gid if gid in groups else None,
                    'effect_rows': gid in effect_ids,
                    'featured_names': featured(name)})

    for gid, rows in sorted(groups.items()):
        if gid in seen or gid < 50000:
            continue
        own = [ticket_name(t) for t in rows]
        own = [n for n in own if n and not re.match(r'^(レア|★)', n)] or own
        name = own[-1] if own else ''
        only20 = all(t['89EvGKHx'] == '20' for t in rows)
        tk_kind = 'lapis'
        if only20 and gid // 1000 == 71:
            tk_kind = 'raid'
        elif only20 and gid // 1000 in (72, 77):
            tk_kind = 'special'
        cat.append({'gacha_id': gid, 'source': 'ticket_group', 'name_ja': name,
                    'kind': tk_kind,
                    'date': date_of(name), 'rerun': bool(RERUN.search(name)), 'home_art': '', 'home_art_in_client': False,
                    'list_art_same_day': [], 'ticket_group': gid, 'effect_rows': gid in effect_ids,
                    'ticket_items': [(t['89EvGKHx'], t['tL6G9egd'], ticket_name(t)) for t in rows],
                    'featured_names': featured(name)})
        seen.add(gid)

    raw = []
    for f in sorted(ART):
        m = re.match(r'gacha_(20\d{6})_(.+?)_top\.png$', f)
        if m and m.group(1) > TYPE4_END:
            raw.append((m.group(1), m.group(2), f))
    day_themes = collections.defaultdict(set)
    for d, t, _ in raw:
        day_themes[d].add(t)
    themes = collections.OrderedDict()
    for d, t, f in raw:
        base = re.sub(r'_(single|1500)$', '', t)
        if base != t and base in day_themes[d]:
            t = base
        themes.setdefault((d, t), []).append(f)
    for (d, theme), files in themes.items():
        sib_rx = re.compile(rf'gacha_{d}_{re.escape(theme)}(_single|_1500)?_top(_last)?\.png$')
        sib = sorted(x for x in jp_list_art[d] if sib_rx.match(x))
        cat.append({'gacha_id': None, 'source': 'jp_art', 'name_ja': theme, 'kind': 'step' if 'stepup' in theme.lower()
                    else ('free' if 'free' in theme.lower() else 'lapis'), 'date': d,
                    'rerun': bool(re.search(r'fukkoku|rerun', theme, re.I)), 'home_art': '', 'home_art_in_client': False,
                    'list_art': files[0], 'list_art_same_day': sib, 'ticket_group': None, 'effect_rows': False,
                    'featured_names': []})

    (OUT / 'catalog.json').write_text(json.dumps(cat, ensure_ascii=False, indent=1), encoding='utf-8')

    by_src = collections.Counter(c['source'] for c in cat)
    by_kind = collections.Counter((c['source'], c['kind']) for c in cat)
    by_year = collections.Counter((c['date'][:4] or '????', c['source']) for c in cat)
    a = [c for c in cat if c['source'] == 'banner_mst']
    lines = ['# JP gacha catalogue (phase 1, read-only)', '',
             f'entries: {len(cat)}  ' + ', '.join(f'{k}={v}' for k, v in by_src.items()), '',
             '## by source/kind', *[f'- {s} / {k}: {n}' for (s, k), n in sorted(by_kind.items())], '',
             '## by year', *[f'- {y} {s}: {n}' for (y, s), n in sorted(by_year.items())], '',
             '## banner_mst entries (2017-03 .. 2022-03)',
             f'- with own ticket group: {sum(1 for c in a if c["ticket_group"])}',
             f'- with own effect rows: {sum(1 for c in a if c["effect_rows"])}',
             f'- home rotation art shipped in JP client: {sum(1 for c in a if c["home_art_in_client"])}',
             f'- JP gacha_* art on the same date: {sum(1 for c in a if c["list_art_same_day"])}',
             f'- featured unit name found in banner name: {sum(1 for c in a if c["featured_names"])}',
             f'- reruns (復刻): {sum(1 for c in a if c["rerun"])}', '',
             f'skipped type-4 targets (events/shops) by family: {dict(sorted(skipped.items()))}', '']
    (OUT / 'report.md').write_text('\n'.join(lines) + '\n', encoding='utf-8')
    print('\n'.join(lines))


if __name__ == '__main__':
    main()
