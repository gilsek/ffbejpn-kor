import io, json, os, re, sys, types, zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'build'))
from common_inputs import archive_root, upstream_server  # noqa: E402

STATIC = ROOT / 'build/out/jp_offline/engine/static'
TABLES = ('F_TOWN_STORE_MST', 'F_STORE_ITEM_MST', 'F_MEDAL_EXCHANGE_MST', 'F_SHOP_MST',
          'F_EXCHANGE_SHOP_ITEM_MST', 'F_GACHA_SELECT_UNIT_MST', 'F_TEAM_LV_MST')
KO_TABLES = ('F_TOWN_STORE_MST', 'F_MEDAL_EXCHANGE_MST', 'F_TOWN_STORE_COMMENT_MST')
KANA = re.compile('[\u3040-\u30ff]')

sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding='utf-8')
sys.modules.setdefault('yaml', types.ModuleType('yaml'))
os.environ['FFBE_DATA'] = str(STATIC)
sys.path.insert(0, str(ROOT / 'build/engine_overlay'))
sys.path.insert(1, str(ROOT / 'tools/upstream_ref'))
sys.path.insert(2, str(upstream_server()))
import decode_client_data as D  # noqa: E402

fails = []


def check(ok, what):
    print('PASS' if ok else 'FAIL', what)
    if not ok:
        fails.append(what)


def main():
    native = zipfile.ZipFile(archive_root('apks/FINAL+FANTASY++BRAVE+EXVIUS_9.0.0_APKPure.apk')).read(
        'lib/arm64-v8a/libgame.so')
    man = {}
    for m in D.TRIPLET.finditer(native):
        n, t, k = (v.decode() for v in m.groups())
        man[n] = (t, k)
    files = {p.stem.split('_', 1)[1]: p for p in archive_root('ffbejpdata-archive-org').glob('Ver*_*.dat')}

    def jp(table, folder=None):
        tok, key = man[table]
        src = files[tok] if folder is None else next(folder.glob('Ver*_%s.dat' % tok), None)
        return None if src is None else D.decode(src.read_bytes(), key, localized=False)[1]

    for t in TABLES:
        eng = [json.loads(l) for l in (STATIC / 'mst_decoded' / (t + '.ndjson')).open(encoding='utf-8')]
        check(eng == jp(t), '엔진 %s = JP (%d행)' % (t, len(eng)))

    valid = json.loads((ROOT / 'build/engine_overlay/jp_valid_ids.json').read_text(encoding='utf-8'))
    ids = {int(k): set(v) for k, v in valid['kinds'].items()}
    conflict = set(valid['conflict_units'])

    def bad(kind, iid):
        kind, iid = int(kind), str(iid)
        return (kind == 10 and iid in conflict) or (kind in ids and iid not in ids[kind])

    import exvius_shop_catalogue as sc
    import jp_compat
    jp_compat.install_shop(None)
    jp_compat.install_stores(None)
    details, products, offers = sc.catalogue()
    wrong = [(pid, r['kind'], r['id']) for pid, o in offers.items() for r in o['rewards'] if bad(r['kind'], r['id'])]
    wrong += [(pid, 'cost', o['cost']) for pid, o in offers.items() if bad(*o['cost'])]
    check(not wrong, '교환소 상품 %d개의 보상·통화가 JP 마스터에 있음 %s' % (len(offers), wrong[:5]))
    check({str(p['jPV7Xc4N']) for p in products} == set(offers), '교환소 상품 목록과 구매 검증 목록이 같음')
    labels = sc.labels()
    check(set(labels) == set(offers) and not any(KANA.search(v['name']) for v in labels.values()),
          '교환소 상품 이름 %d개 모두 한국어' % len(labels))
    xeno_pids = [f'960015{i:03d}' for i in range(233)]
    xeno_missing = [pid for pid in xeno_pids if pid not in offers or pid not in labels]
    xeno_fallback = [
        pid for pid in xeno_pids
        if pid in offers and pid in labels and (
            labels[pid]['name'].isdigit()
            or labels[pid]['name'] == str(offers[pid]['rewards'][0]['id'])
        )
    ]
    xeno_kana = [pid for pid in xeno_pids if pid in labels and KANA.search(labels[pid]['name'])]
    check(
        not xeno_missing and not xeno_fallback and not xeno_kana,
        '제노스톤 교환소(960015000-960015232) 233행 한국어·비폴백·비가나 (누락 %d, 폴백 %d, 가나 %d)'
        % (len(xeno_missing), len(xeno_fallback), len(xeno_kana)),
    )
    gl_perm = json.loads((ROOT / 'build/engine_overlay/gl_permanent_shops.json').read_text(encoding='utf-8'))
    by_name = {d['6uvHX2JG']: d for d in details}
    xeno_names = ('제노스톤 교환소: 일반 장비', '제노스톤 교환소: 상급 장비\u00b7아이템', '제노스톤 교환소: 되돌리기')
    xeno_dids = [by_name[nm]['3X1gLufw'] for nm in xeno_names if nm in by_name]
    xeno_shop_pids = [str(p['jPV7Xc4N']) for p in products if str(p['3X1gLufw']) in set(xeno_dids)]
    xeno_expected_set = {f'960015{i:03d}' for i in range(233)}
    check(
        len(xeno_dids) == 3 and len(xeno_shop_pids) == 233 and len(set(xeno_shop_pids)) == 233 and set(xeno_shop_pids) == xeno_expected_set,
        '제노스톤 3분할 상점 pid 합집합 960015000-960015232 일치·중복 없음 (상점 %d, 행 %d, 고유 %d)'
        % (len(xeno_dids), len(xeno_shop_pids), len(set(xeno_shop_pids))),
    )
    cow_expected = [s['name'] for s in gl_perm['shops'] if str(s['detail_id']).startswith('852000')]
    cow_bad_cat = [nm for nm in cow_expected if by_name.get(nm, {}).get('JV8AIH3n') != '7']
    cow_kana = [nm for nm in cow_expected if KANA.search(nm)]
    core_cat4_bad = [s['name'] for s in gl_perm['shops'][:2] if by_name.get(s['name'], {}).get('JV8AIH3n') != '4']
    check(
        len(cow_expected) == 16 and not cow_bad_cat and not cow_kana and not core_cat4_bad,
        'CoW 상점 16종 category 7 분리 및 EX·데일리 코인 category 4 유지 (오분류 %s, 가나 %s, 코인 %s)'
        % (cow_bad_cat, cow_kana, core_cat4_bad),
    )

    import exvius_actions_shops as sh
    stores = sh._table('F_TOWN_STORE_MST', 'Z20mNDvL')
    medals = sh._table('F_MEDAL_EXCHANGE_MST', 'S21FT3L8')
    rows = sh.archived_store_schedules()
    sids = [r['za2xsDj5'] for r in rows] + [sid for _, sid in jp_compat.FIXED_STORES]
    check(len(sids) == len(set(sids)) == 136, '이벤트 상인 136곳, 중복 없음 (%d)' % len(sids))
    check(all(stores.get(s, {}).get('kaG4xf3I') == '5' for s in sids), '이벤트 상인이 모두 JP 메달 상인')
    from exvius_rewards import parse
    linked = [medals[str(r['6uIYE15X'])] for r in sh._rows('F_STORE_ITEM_MST')
              if str(r['Z20mNDvL']) in set(sids) and str(r['YWF08vZS']) == '50' and str(r['6uIYE15X']) in medals]
    wrong = [(m['S21FT3L8'], x['kind'], x['id']) for m in linked for x in parse(m['7iJpH5zZ']) if bad(x['kind'], x['id'])]
    wrong += [(m['S21FT3L8'], 'cost', m['ak2dhKm3']) for m in linked if bad(20, m['ak2dhKm3'])]
    check(not wrong, '이벤트 상인 상품 %d개의 보상·통화가 JP 마스터에 있음 %s' % (len(linked), wrong[:5]))
    check(not any(KANA.search(v) for s in jp_compat.STORE_LINES.values() for v in s), '고정 상인 대사 한국어')

    for t in KO_TABLES:
        rows = jp(t, ROOT / 'build/out/ko_names/mst_ko')
        kana = rows and sum(1 for r in rows for v in r.values() if isinstance(v, str) and KANA.search(v))
        check(rows is not None and kana == 0, '한국어 마스터 %s (%s행, 가나 %s칸)' % (t, rows and len(rows), kana))

    print('FAIL %d' % len(fails) if fails else 'ALL PASS')
    sys.exit(1 if fails else 0)


if __name__ == '__main__':
    main()
