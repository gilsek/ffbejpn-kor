"""Append the EN CoW How-to-Play rows (90015-90018) to the JP F_PICTURE_STORY_MST.

Prep only (2026-12-12, plan A step 1-2 of docs/plans/2026-12-12-cow-how-to-play.md;
r7u26 follow-up adds the remaining EN groups):
rows are copied VERBATIM from the EN global master
(build/out/jp_offline/engine/static/mst_decoded/F_PICTURE_STORY_MST.ndjson.global),
which was cross-checked against the JP 11.0.0 client master
(Ver167_PSDIR8b1.dat, token PSDIR8b1): ids 90015-90018 and disp names
tfa_party/tfa_difficulty are absent there (90015/90018 have empty disp
names), and the JP table's max id is 70010 (only 9000 uses the 900x
range), so there is no id/name collision.
EN group map (pictureInfo comma lists):
  90015 (main page, TfaTopScene)       global_tfa_tuto1000_1-4   (4 pages)
  90016 (tfa_party, screen4 button)    global_tfa_tuto2000_1-2   (2 pages)
  90017 (tfa_difficulty, screen2)      global_tfa_tuto3000_1-2   (2 pages)
  90018 (MoraleBarPopup, id lookup)    global_tfa_tuto4000_1-6 + global_tfa_tuto5000_1-4 (10 pages)

Outputs:
  build/out/cow_howtoplay/Ver167_PSDIR8b1.dat  JP client master + 4 encrypted rows
  build/out/cow_howtoplay/F_PICTURE_STORY_MST.ndjson / rows_add.ndjson / report.json
  plus formal deploy copies (ko_names .dat, engine ndjson; see main()).
  Nothing is pushed to a device by this script.

Idempotent: a rerun first drops any existing 90015-90018 rows, then appends.

usage: python -I build/add_cow_howtoplay_rows.py [--src DIR] [--out DIR]
"""
import argparse
import hashlib
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'build'))
from common_inputs import archive_root, upstream_server  # noqa: E402

sys.path.insert(0, str(ROOT / 'tools' / 'upstream_ref'))
sys.path.insert(0, str(upstream_server()))
import decode_client_data as D  # noqa: E402
from ffbe_crypto import cbc_decrypt, cbc_encrypt, key16  # noqa: E402

TOKEN, FILE_KEY = 'PSDIR8b1', 'SDV4mZL0'  # JP client: F_PICTURE_STORY_MST (triplet in libgame.so)
ID_FIELD, NAME_FIELD, DISP_FIELD, INFO_FIELD = '2Gszu9xN', 'G4L0YIB2', 'Hb8v3xnI', 'r3s2vGfq'
ADD_IDS = ('90015', '90016', '90017', '90018')
OUT = ROOT / 'build' / 'out' / 'cow_howtoplay'
ENGINE_NDJSON = ROOT / 'build' / 'out' / 'jp_offline' / 'engine' / 'static' / 'mst_decoded' / 'F_PICTURE_STORY_MST.ndjson'
EN_GLOBAL = ENGINE_NDJSON.with_name(ENGINE_NDJSON.name + '.global')


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def load_rows(path):
    return [json.loads(l) for l in path.read_text(encoding='utf-8').splitlines() if l.strip()]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--src', default=str(archive_root('ffbejpdata-archive-org')))
    ap.add_argument('--out', default=str(OUT))
    args = ap.parse_args()
    src_dir, out = Path(args.src), Path(args.out)
    out.mkdir(parents=True, exist_ok=True)

    en_rows = {r[ID_FIELD]: r for r in load_rows(EN_GLOBAL) if r.get(ID_FIELD) in ADD_IDS}
    assert en_rows.keys() == set(ADD_IDS), 'EN global rows missing: %r' % sorted(en_rows)
    assert en_rows['90016'][DISP_FIELD] == 'tfa_party' and en_rows['90017'][DISP_FIELD] == 'tfa_difficulty'
    assert en_rows['90015'][DISP_FIELD] == '' and en_rows['90018'][DISP_FIELD] == ''
    assert en_rows['90015'][INFO_FIELD].startswith('global_tfa_tuto1000_')
    assert en_rows['90016'][INFO_FIELD].startswith('global_tfa_tuto2000_')
    assert en_rows['90017'][INFO_FIELD].startswith('global_tfa_tuto3000_')
    assert en_rows['90018'][INFO_FIELD].startswith('global_tfa_tuto4000_')
    assert 'global_tfa_tuto5000_' in en_rows['90018'][INFO_FIELD]
    add = [en_rows[i] for i in ADD_IDS]

    sources = sorted(src_dir.glob('Ver*_%s.dat' % TOKEN))
    assert len(sources) == 1, 'expected one Ver*_%s.dat in %s, found %d' % (TOKEN, src_dir, len(sources))
    source = sources[0]
    k16 = key16(FILE_KEY)
    lines = [line for line in source.read_text(encoding='ascii').splitlines() if line.strip()]
    plains = [cbc_decrypt(k16, line) for line in lines]
    rows = [D.json_record(p) for p in plains]
    ids = [str(r.get(ID_FIELD)) for r in rows]
    assert len(ids) == len(set(ids)), 'JP source ids are not unique'
    collisions = [i for i in ADD_IDS if i in ids]  # idempotent rerun on an already-patched copy

    first_plain = plains[0]
    pad = first_plain[-1]
    double_pad = 1 <= pad <= 16 and first_plain[-pad:] == bytes([pad]) * pad

    keep_lines, keep_rows = [], []
    for line, row in zip(lines, rows):
        if str(row.get(ID_FIELD)) in ADD_IDS:
            continue
        keep_lines.append(line)
        keep_rows.append(row)
    assert not ({'tfa_party', 'tfa_difficulty'} & {str(r.get(DISP_FIELD)) for r in keep_rows}), 'disp name already present in a non-added row'
    encrypted = []
    dump = lambda row: json.dumps(row, ensure_ascii=False, separators=(',', ':'))  # noqa: E731
    for row in add:  # key order preserved from the EN master row dict
        encrypted.append(cbc_encrypt(k16, dump(row).encode('utf-8'), double_pad=double_pad))

    client = out / source.name
    client.write_text('\n'.join(keep_lines + encrypted) + '\n', encoding='ascii')
    # Formal deploy path (r7u24): deploy_ko_names.py reads its .dat set from
    # build/out/ko_names/mst_ko/, and jp_offline_build / release data packs
    # read the engine ndjson from ENGINE_NDJSON. Place both copies there so
    # the normal deploy/build steps pick the rows up without manual copying.
    ko_mst_dir = ROOT / 'build' / 'out' / 'ko_names' / 'mst_ko'
    ko_mst_dir.mkdir(parents=True, exist_ok=True)
    (ko_mst_dir / source.name).write_bytes(client.read_bytes())
    (out / 'rows_add.ndjson').write_text(''.join(dump(r) + '\n' for r in add), encoding='utf-8')
    dump_rows = keep_rows + add
    (out / 'F_PICTURE_STORY_MST.ndjson').write_text(
        ''.join(dump(r) + '\n' for r in dump_rows), encoding='utf-8')
    ENGINE_NDJSON.write_text(''.join(dump(r) + '\n' for r in dump_rows), encoding='utf-8')

    result = [D.json_record(cbc_decrypt(k16, l)) for l in client.read_text(encoding='ascii').splitlines() if l.strip()]
    assert len(result) == len(dump_rows)
    for row in add:
        got = [r for r in result if str(r.get(ID_FIELD)) == row[ID_FIELD]]
        assert len(got) == 1 and got[0] == row, row[ID_FIELD]

    report = {
        'source': str(source), 'source_sha256': sha(source), 'source_rows': len(rows),
        'token': TOKEN, 'client_file': client.name, 'client_sha256': sha(client),
        'client_rows': len(result), 'double_pad': bool(double_pad),
        'en_global': str(EN_GLOBAL), 'en_global_sha256': sha(EN_GLOBAL),
        'id_collision_in_jp_source': collisions,
        'added_rows': add,
        'output_dat': str(client),
        'ko_names_copy': str(ko_mst_dir / source.name),
        'engine_ndjson_copy': str(ENGINE_NDJSON),
        'deploy_not_run': [
            'python -I build/deploy_ko_names.py --serial emulator-5558 --only %s --pkg com.exvius.offline.jpkr' % TOKEN,
            '엔진 ndjson은 %s 에 연결됨 (jp_offline_build/릴리즈 데이터 팩 정식 경로)' % ENGINE_NDJSON,
        ],
    }
    (out / 'report.json').write_text(json.dumps(report, ensure_ascii=False, indent=1), encoding='utf-8')
    print('%s: JP %d rows + %d -> %d rows (ids %s), collisions in source: %s'
          % (source.name, len(rows), len(add), len(result), ', '.join(ADD_IDS), collisions or 'none'))
    print('wrote', client.name, ', rows_add.ndjson, F_PICTURE_STORY_MST.ndjson, report.json in', out)


if __name__ == '__main__':
    main()
