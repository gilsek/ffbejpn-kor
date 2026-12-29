import argparse, collections, json, re, shutil, sys, zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'build'))
from common_inputs import archive_root, upstream_server  # noqa: E402

sys.path.insert(0, str(upstream_server()))
sys.path.insert(0, str(ROOT / 'tools/upstream_ref'))
from ffbe_crypto import cbc_decrypt, cbc_encrypt, key16  # noqa: E402
from decode_client_data import TRIPLET, getter_manifest, json_record  # noqa: E402

MST_KO = ROOT / 'build/out/ko_names/mst_ko'
BAK = ROOT / 'build/out/ko_names/mst_ko.bak_unit_b'
ARCHIVE = archive_root('ffbejpdata-archive-org')
FIXES = ROOT / 'translations/unit-ko/fixes_b.json'
REPORT = ROOT / 'build/out/ko_names/report_unit_fix_b.json'
APK = ROOT / 'build/out/jp_offline/orig/split_config.arm64_v8a.apk'

TABLES = ['F_UNIT_MST', 'F_UNIT_EXPLAIN_MST', 'F_UNIT_SUB_CATEGORY_MST', 'F_JOB_MST',
          'F_ABILITY_MST', 'F_ABILITY_EXPLAIN_MST', 'F_LIMITBURST_MST']
ID_FIELD = {'F_UNIT_MST': '3HriTp6B', 'F_UNIT_EXPLAIN_MST': '3HriTp6B',
            'F_UNIT_SUB_CATEGORY_MST': 'SVT5aU9n', 'F_JOB_MST': 'IWv3u1xX',
            'F_ABILITY_MST': 'Ga5V42LZ', 'F_ABILITY_EXPLAIN_MST': 'Ga5V42LZ',
            'F_LIMITBURST_MST': 'PR2HIc71'}
KANA = re.compile('[ぁ-ゖゝ-ゟァ-ヺヽ-ヿ]')
HAN = re.compile('[一-鿿]')
TAG = re.compile(r'<[^<>]*>|\{[^}]*\}')


def manifest():
    with zipfile.ZipFile(APK) as z:
        native = z.read('lib/arm64-v8a/libgame.so')
    man = {}
    for m in TRIPLET.finditer(native):
        name, tok, k = (v.decode() for v in m.groups())
        man[name] = (tok, k)
    for tok, e in getter_manifest(native).items():
        man[e['table']] = (tok, e['key'])
    return man


def read_lines(path):
    return [ln for ln in path.read_text(encoding='ascii').splitlines() if ln.strip()]


def decrypt_file(path, k16):
    lines = read_lines(path)
    first = cbc_decrypt(k16, lines[0]); pad = first[-1]
    double_pad = 1 <= pad <= 16 and first[-pad:] == bytes([pad]) * pad
    rows = [json_record(cbc_decrypt(k16, ln)) for ln in lines]
    return lines, rows, double_pad


def structure(s):
    return collections.Counter(TAG.findall(s)), s.count('＠')


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--dry-run', action='store_true')
    args = ap.parse_args()
    fixes = json.loads(FIXES.read_text(encoding='utf-8'))
    man = manifest()
    report = {'dry_run': args.dry_run, 'applied': {}, 'skipped': [], 'validation': {}}

    for table in TABLES:
        if table not in man:
            print('NO KEY', table); continue
        tok, key = man[table]
        dst = next(MST_KO.glob(f'Ver*_{tok}.dat'), None)
        if dst is None:
            print('NO FILE', table, tok); continue
        src = next(ARCHIVE.glob(f'Ver*_{tok}.dat'), None)
        k16 = key16(key)
        base_path = BAK / dst.name
        if not base_path.exists():
            base_path = dst
        lines, rows, double_pad = decrypt_file(dst, k16)
        if base_path == dst:
            base_lines, base_rows = lines, rows
        else:
            base_lines, base_rows, _ = decrypt_file(base_path, k16)
        _, jp_rows, _ = decrypt_file(src, k16)
        idf = ID_FIELD[table]
        by_id = {str(r.get(idf)): i for i, r in enumerate(base_rows)}

        changed = 0
        applied = collections.Counter()
        for rid, fields in fixes.get(table, {}).items():
            idx = by_id.get(str(rid))
            if idx is None:
                report['skipped'].append({'table': table, 'row_id': rid, 'reason': 'row id not found'})
                continue
            row, base_row = rows[idx], base_rows[idx]
            modified = False
            for fld, d in fields.items():
                if row.get(fld) == d['ko']:
                    continue
                if base_row.get(fld) != d['ko_now']:
                    report['skipped'].append({'table': table, 'row_id': rid, 'field': fld,
                                              'reason': 'ko_now mismatch', 'base': base_row.get(fld),
                                              'current': row.get(fld)})
                    continue
                if str(jp_rows[idx].get(fld)) != str(d['jp']):
                    report['skipped'].append({'table': table, 'row_id': rid, 'field': fld,
                                              'reason': 'jp mismatch', 'jp_current': jp_rows[idx].get(fld)})
                    continue
                row[fld] = d['ko']
                modified = True
                applied[fld] += 1
            if modified:
                newline = cbc_encrypt(k16, json.dumps(row, ensure_ascii=False, separators=(',', ':')).encode('utf-8'),
                                      double_pad=double_pad)
                if newline != lines[idx]:
                    lines[idx] = newline
                    changed += 1

        if changed and not args.dry_run:
            BAK.mkdir(parents=True, exist_ok=True)
            bak = BAK / dst.name
            if not bak.exists():
                shutil.copy2(dst, bak)
            dst.write_text('\n'.join(lines) + '\n', encoding='ascii')
        diff_vs_base = (sum(1 for a, b in zip(lines, base_lines) if a != b)
                        if len(lines) == len(base_lines) else None)
        report['applied'][table] = {'file': dst.name, 'base': base_path.name, 'rows_changed': changed,
                                    'rows_changed_vs_base': diff_vs_base,
                                    'fields_changed': dict(applied), 'total_rows': len(lines)}
        print(f'{table} ({dst.name}): {changed} rows changed {dict(applied)}')

    for table in TABLES:
        if table not in man:
            continue
        tok, key = man[table]
        dst = next(MST_KO.glob(f'Ver*_{tok}.dat'), None)
        src = next(ARCHIVE.glob(f'Ver*_{tok}.dat'), None)
        if dst is None or src is None:
            continue
        k16 = key16(key)
        lines = read_lines(dst)
        jp_lines = read_lines(src)
        first = cbc_decrypt(k16, lines[0]); pad = first[-1]
        double_pad = 1 <= pad <= 16 and first[-pad:] == bytes([pad]) * pad
        parse_errors = 0
        ja_rows = 0
        tag_mismatch = 0
        quote_rows = 0
        if len(lines) != len(jp_lines):
            parse_errors += abs(len(lines) - len(jp_lines))
        jp_rows = [json_record(cbc_decrypt(k16, ln)) for ln in jp_lines]
        for ln, jp in zip(lines, jp_rows):
            try:
                row = json_record(cbc_decrypt(k16, ln))
            except Exception:
                parse_errors += 1
                continue
            hit = False
            for fld, v in row.items():
                if not isinstance(v, str):
                    continue
                if KANA.search(v) or HAN.search(v):
                    hit = True
                jv = jp.get(fld)
                if isinstance(jv, str) and structure(jv) != structure(v):
                    tag_mismatch += 1
                if '"' in v or '\\' in v:
                    quote_rows += 1
            if hit:
                ja_rows += 1
        report['validation'][table] = {'rows': len(lines), 'parse_errors': parse_errors,
                                       'rows_with_japanese': ja_rows,
                                       'tag_mismatch_fields': tag_mismatch,
                                       'rows_with_ascii_quote_or_backslash': quote_rows,
                                       'double_pad': double_pad}
        print(f'  validate {table}: parse_errors={parse_errors} ja_rows={ja_rows} '
              f'tag_mismatch={tag_mismatch} quote_rows={quote_rows}')

    REPORT.parent.mkdir(parents=True, exist_ok=True)
    REPORT.write_text(json.dumps(report, ensure_ascii=False, indent=1) + '\n', encoding='utf-8')
    print('report:', REPORT)


if __name__ == '__main__':
    main()
