import collections
import json
import re
import shutil
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'build'))
from common_inputs import archive_root, upstream_server  # noqa: E402

sys.path.insert(0, str(upstream_server()))
sys.path.insert(0, str(ROOT / 'tools/upstream_ref'))
sys.path.insert(0, str(ROOT / 'tools'))
sys.path.insert(0, str(ROOT / 'build'))
import decode_client_data as D  # noqa: E402
from ffbe_crypto import cbc_decrypt, cbc_encrypt, key16  # noqa: E402
from apply_ko_names import safe  # noqa: E402

OUT = ROOT / 'build/out/ko_names/mst_ko'
BAK = ROOT / 'build/out/ko_names/mst_ko.bak_unit_a'
TR = ROOT / 'translations/unit-ko/masters_a.json'
REPORT = ROOT / 'build/out/ko_names/report_unit_masters.json'
JP = re.compile(r'[぀-ヺヽ-ヿ一-鿿]')
TOKEN = re.compile(r'<[^>]*>|\{[0-9]+\}')
COMMA_DELIM = re.compile(r',(?! )')

TABLES = {
    'F_UNIT_SUB_CATEGORY_GROUP_MST': ('35SAR4Ui', 'Zkw9dR0q'),
    'F_PARTY_SKILL_MST': ('WbK40XqE', 'xMV0p4Ij'),
    'F_CHAIN_GROUP_MST': ('Y3H1q2XS', 'sJ57WxDK'),
    'F_STATIC_PARTY_DECK_MST': ('DQ71KBSd', 'uJTgZ67c'),
    'F_EXPLORE_AREA_MST': ('b2VdS9Pv', '6wm49Yur'),
    'F_EXPLORE_TIME_MST': ('1jVfJ6CB', '0WaTe2ZH'),
    'F_CLSM_CAPTURE_MST': ('6ucn8IZ4', 'Nwj61fSm'),
    'F_CLSM_ROUND_MST': ('7zEc85n1', 'V4wZA7Hn'),
    'F_SEASON_EVENT_GROUP_FRIEND_LV_MST': ('v5aCt9ne', 'g7VmK5a9'),
    'F_BATTLE_SCRIPT_MST': ('i7STtbw8', 'o28ckLUb'),
}


def tokens(value):
    return collections.Counter(TOKEN.findall(value))


def base_file(token):
    found = sorted(OUT.glob(f'Ver*_{token}.dat'))
    if found:
        bak = BAK / found[0].name
        if bak.exists():
            return found[0]
    return sorted(archive_root('ffbejpdata-archive-org').glob(f'Ver*_{token}.dat'))[0]


def load_rows(src, k16):
    lines = [line for line in src.read_text(encoding='ascii').splitlines() if line.strip()]
    rows = [D.json_record(cbc_decrypt(k16, line)) for line in lines]
    return lines, rows


def main():
    tr = json.loads(TR.read_text(encoding='utf-8'))
    report = {}
    for table, (token, key) in TABLES.items():
        entries = tr.get(table)
        if not entries:
            continue
        src = base_file(token)
        k16 = key16(key)
        lines, rows = load_rows(src, k16)
        first = cbc_decrypt(k16, lines[0])
        pad = first[-1]
        double_pad = 1 <= pad <= 16 and first[-pad:] == bytes([pad]) * pad
        target_fields = sorted({fld for entry in entries.values() for fld in entry})
        jp_before = sum(1 for row in rows for fld in target_fields
                        if isinstance(row.get(fld), str) and JP.search(row[fld]))
        out, changed, skipped = [], 0, []
        for i, line in enumerate(lines):
            entry = entries.get(str(i))
            if not entry:
                out.append(line)
                continue
            row = rows[i]
            new = dict(row)
            hit = False
            for fld, pair in entry.items():
                if row.get(fld) == safe(pair['ko']):
                    continue
                if row.get(fld) != pair['jp']:
                    skipped.append({'row': i, 'field': fld, 'reason': 'jp mismatch'})
                    continue
                ko = safe(pair['ko'])
                if pair['jp'] != ko:
                    new[fld] = ko
                    hit = True
            if hit:
                changed += 1
                out.append(cbc_encrypt(k16, json.dumps(new, ensure_ascii=False, separators=(',', ':')).encode('utf-8'),
                                       double_pad=double_pad))
            else:
                out.append(line)
        dest = OUT / src.name
        OUT.mkdir(parents=True, exist_ok=True)
        if src == dest:
            BAK.mkdir(parents=True, exist_ok=True)
            backup = BAK / dest.name
            if not backup.exists():
                shutil.copy2(dest, backup)
        dest.write_text('\n'.join(out) + '\n', encoding='ascii')

        check_lines, check_rows = load_rows(dest, k16)
        jp_after = sum(1 for row in check_rows for fld in target_fields
                       if isinstance(row.get(fld), str) and JP.search(row[fld]))
        tag_bad = sep_bad = quote_bad = 0
        for i, entry in entries.items():
            row = check_rows[int(i)]
            for fld, pair in entry.items():
                if row.get(fld) == pair['jp']:
                    continue
                ko = row.get(fld, '')
                if tokens(pair['jp']) != tokens(ko):
                    tag_bad += 1
                if (pair['jp'].count(':'), len(COMMA_DELIM.findall(pair['jp']))) != \
                        (ko.count(':'), len(COMMA_DELIM.findall(ko))):
                    sep_bad += 1
                if '"' in ko or '\\' in ko:
                    quote_bad += 1
        unchanged_intact = all(out[i] == lines[i] for i in range(len(lines))
                               if str(i) not in entries)
        report[table] = {
            'file': dest.name,
            'base': str(src),
            'rows': len(lines),
            'rows_changed': changed,
            'rows_decoded': len(check_rows),
            'jp_before': jp_before,
            'jp_after': jp_after,
            'skipped': skipped,
            'tag_mismatch': tag_bad,
            'separator_mismatch': sep_bad,
            'quote_or_backslash': quote_bad,
            'unchanged_rows_byte_identical': unchanged_intact,
        }
        print(f'{table} ({dest.name}): {changed}/{len(lines)} rows, JP {jp_before}->{jp_after}, '
              f'skipped {len(skipped)}, tag {tag_bad}, sep {sep_bad}, quote {quote_bad}')
    REPORT.parent.mkdir(parents=True, exist_ok=True)
    REPORT.write_text(json.dumps(report, ensure_ascii=False, indent=1) + '\n', encoding='utf-8')
    print('REPORT', REPORT)


if __name__ == '__main__':
    main()
