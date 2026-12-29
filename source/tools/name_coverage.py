import ast, csv, json, re, sys, zipfile, collections
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'build'))
from common_inputs import archive_root, modfix_imported, upstream_server  # noqa: E402

SERVER = upstream_server()
JP_ARCHIVE = archive_root('ffbejpdata-archive-org')
A = archive_root('artifacts_remainder/artifacts')
sys.path.insert(0, str(SERVER))
sys.path.insert(0, str(ROOT / 'tools/upstream_ref'))
import decode_client_data as D  # noqa: E402

JP = re.compile(r'[぀-ヿ一-鿿]')
HANGUL = re.compile(r'[가-힣]')
LEFT_JP = re.compile(r'[぀-ヺヽ-ヿ一-鿿]')
TABLES = {
    'F_NPC_MST': ('Qvb5N1WT', ['G4L0YIB2']),
    'F_CHARACTER_MST': ('GBjEs49R', ['G4L0YIB2']),
    'F_UNIT_MST': ('3HriTp6B', ['G4L0YIB2', 'cnLF6Cz1']),
    'F_GUEST_UNIT_MST': (None, ['9qh17ZUf']),
    'F_EQUIP_ITEM_MST': ('J1YX9kmM', ['G4L0YIB2']),
    'F_MATERIA_MST': ('H5jBL0Vf', ['G4L0YIB2']),
    'F_MONSTER_DICTIONARY_MST': (None, ['G4L0YIB2']),
    'F_MONSTER_SKILL_SET_MST': (None, ['G4L0YIB2']),
    'F_WORLD_MST': (None, ['G4L0YIB2']), 'F_LAND_MST': (None, ['G4L0YIB2']), 'F_AREA_MST': (None, ['G4L0YIB2']),
    'F_TOWN_MST': (None, ['G4L0YIB2']), 'F_DUNGEON_MST': (None, ['G4L0YIB2']), 'F_TELEPO_MST': (None, ['G4L0YIB2']),
    'F_MISSION_MST': (None, ['G4L0YIB2']), 'F_STORY_SUB_MST': (None, ['G4L0YIB2']),
    'F_STORY_EVENT_MST': (None, ['G4L0YIB2']), 'F_QUEST_MST': (None, ['G4L0YIB2']), 'F_QUEST_SUB_MST': (None, ['G4L0YIB2']),
    'F_PLAYBACK_EVENT_MST': (None, ['G4L0YIB2']), 'F_PLAYBACK_MAP_MST': (None, ['G4L0YIB2']),
    'F_PLAYBACK_CHAPTER_MST': (None, ['G4L0YIB2']), 'F_PLAYBACK_SEASON_MST': (None, ['G4L0YIB2']),
}


def equipment_names():
    rows = json.loads((modfix_imported('ffbeequip/ffbeequip-data_ko.json')).read_text(encoding='utf-8'))
    candidates = collections.defaultdict(set)
    for row in rows:
        name = row.get('name', '').strip()
        if HANGUL.search(name) and not LEFT_JP.search(name):
            candidates[str(row['id'])].add(name)
    return {rid: next(iter(values)) for rid, values in candidates.items() if len(values) == 1}


def curated_map():
    src = (A / 'deployment/build_master_name_patches.py').read_text(encoding='utf-8')
    tree = ast.parse(src)
    for node in tree.body:
        if isinstance(node, ast.Assign) and any(getattr(t, 'id', '') == 'CURATED_NAME_MAP' for t in node.targets):
            out = {}
            for k, v in zip(node.value.keys, node.value.values):
                try:
                    out[ast.literal_eval(k)] = ast.literal_eval(v)
                except (ValueError, TypeError):
                    pass
            return out
    return {}


def name_sources():
    by_name, unit_ko, npc_ko, p7 = {}, {}, {}, {}
    def add(jp, ko):
        jp, ko = (jp or '').strip(), (ko or '').strip()
        if jp and ko and HANGUL.search(ko) and not LEFT_JP.search(ko) and jp not in by_name:
            by_name[jp] = ko
    for k, v in curated_map().items():
        add(k, v)
    t = json.loads((A / 'deployment/unified_teller_ko_map.json').read_text(encoding='utf-8'))
    for k, v in t['name_map'].items():
        add(k, v)
    npc_ko.update(t['npc_id_to_ko']); p7.update(t['unit_prefix7_to_ko'])
    for uid, info in json.loads((modfix_imported('ffbeequip/ffbeequip-units_ko.json')).read_text(encoding='utf-8')).items():
        if isinstance(info, dict) and info.get('name') and HANGUL.search(info['name']):
            unit_ko[str(uid)] = info['name'].strip()
    for row in csv.reader((A / 'title-localization-audit/playback-title-ko.csv').open(encoding='utf-8-sig')):
        if len(row) >= 2 and row[0] != 'jp':
            add(row[0], row[1])
    for f in (A / 'chapter1-ko/csv_exports').glob('*.csv'):
        for r in csv.DictReader(f.open(encoding='utf-8-sig')):
            add(r.get('japanese'), r.get('korean'))
    for line in (A / 'chapter1-ko/Dict/gpt_dict.txt').read_text(encoding='utf-8').splitlines():
        parts = line.split('\t')
        if len(parts) >= 2:
            add(parts[0], parts[1])
    for f in [A / 'chapter1-ko/name替换表.csv', A / 'chapter1-ko/name替換表.csv', ROOT / 'translations/story-gap-ko/name替换表.csv']:
        if f.exists():
            for row in csv.reader(f.open(encoding='utf-8-sig')):
                if len(row) >= 2 and row[0] not in ('SRC_Name', 'jp'):
                    add(row[0], row[1])
    extra = ROOT / 'translations/names-ko/speaker_extra.csv'
    if extra.exists():
        for row in csv.reader(extra.open(encoding='utf-8')):
            if len(row) >= 2 and row[0] != 'jp':
                add(row[0], row[1])
    return by_name, unit_ko, npc_ko, p7


def masters():
    with zipfile.ZipFile(archive_root('apks/FINAL+FANTASY++BRAVE+EXVIUS_9.0.0_APKPure.apk')) as z:
        native = z.read('lib/arm64-v8a/libgame.so')
    man = {}
    for m in D.TRIPLET.finditer(native):
        n, tok, k = (v.decode() for v in m.groups()); man[n] = (tok, k)
    for tok, e in D.getter_manifest(native).items():
        man[e['table']] = (tok, e['key'])
    return man


def main():
    by_name, unit_ko, npc_ko, p7 = name_sources()
    equipment_ko = equipment_names()
    man = masters()
    src_dir = JP_ARCHIVE
    report, missing = {}, {}
    for table, (idf, fields) in TABLES.items():
        if table not in man:
            report[table] = 'no key'; continue
        tok, key = man[table]
        f = next(src_dir.glob(f'Ver*_{tok}.dat'), None)
        if not f:
            report[table] = 'no file'; continue
        _, recs = D.decode(f.read_bytes(), key)
        names = collections.OrderedDict()
        for r in recs:
            rid = str(r.get(idf, '')) if idf else ''
            for fld in fields:
                v = str(r.get(fld) or '').strip()
                if v and JP.search(v):
                    names.setdefault(v, rid)
        have = {}
        for jp, rid in names.items():
            base = re.sub(r'＠.*$', '', jp)
            ko = by_name.get(jp) or by_name.get(base)
            if table in ('F_EQUIP_ITEM_MST', 'F_MATERIA_MST'):
                ko = equipment_ko.get(rid) or ko
            if not ko and table == 'F_UNIT_MST':
                ko = unit_ko.get(rid) or (p7.get(rid[:7]) if len(rid) == 9 else None)
            if not ko and table == 'F_NPC_MST':
                ko = npc_ko.get(rid) or (p7.get(rid[:7]) if len(rid) == 9 and rid.startswith('1000') else None)
            if ko:
                have[jp] = ko
        miss = [n for n in names if n not in have]
        report[table] = {'rows': len(recs), 'unique_jp_names': len(names), 'with_korean': len(have), 'missing': len(miss),
                         'missing_sample': miss[:8]}
        missing[table] = miss
    out = ROOT / 'build/out/inventory'; out.mkdir(parents=True, exist_ok=True)
    (out / 'name_coverage.json').write_text(json.dumps(report, ensure_ascii=False, indent=1), encoding='utf-8')
    (out / 'missing_names.json').write_text(json.dumps(missing, ensure_ascii=False, indent=1), encoding='utf-8')
    print('name sources:', len(by_name), 'names,', len(unit_ko), 'unit ids,', len(npc_ko), 'npc ids')
    for t, r in report.items():
        if isinstance(r, dict):
            print(f"  {t}: unique {r['unique_jp_names']}, Korean {r['with_korean']}, missing {r['missing']}  e.g. {r['missing_sample'][:4]}")
        else:
            print(f'  {t}: {r}')


if __name__ == '__main__':
    main()
