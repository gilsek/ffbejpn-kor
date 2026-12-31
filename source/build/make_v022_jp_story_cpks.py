#!/usr/bin/env python3
"""v0.2.2 JP story restore builder for Areas 3008, 3020, and 700.

Extracts 47 missing CPKs from the Global offline release (release-2026.11.04.9):
  - Area 3008 (Rm): 17 scene CPKs (3008010101.cpk..3008010802.cpk, ids 430080101..430080802)
  - Area 3020 (Rm): 18 scene CPKs (3020010101.cpk..3020010802.cpk, ids 430200101..430200802)
  - Area 700:       12 CPKs (700010304.cpk..700010405.cpk) whose rows exist in JP
                    F_RESOURCE_MAP_MST but whose files are absent from ffbejpdata.

Replaces base `.txt` files inside each CPK using:
  1) Explicit Korean overrides in translations/v022-story-ko/jp_3008_3020_700_ko.json
  2) Official Korean column (col 3) from `*_sg.txt` wherever it is valid Korean/punctuation
  3) Original row for non-linguistic rows (e.g. date codes in 700010400/map_text.txt)

Patches every CPK in-place via tools/cpk_inplace.patch (preserving original CP932 TOC bytes
such as the Dropbox conflict copy in 3008010502.cpk), normalizes Sorted=1 TOCs with
build/engine_overlay/jp_story_patch.fix_cpk_toc_sort, emits exact F_RESOURCE_MAP_MST rows
for the 35 Rm scene IDs, and runs a full roundtrip verification on all 47 output CPKs.

Usage:
    PYTHONIOENCODING=utf-8 python -I -X utf8 build/make_v022_jp_story_cpks.py
"""
from __future__ import annotations

import argparse
import collections
import io
import json
import re
import subprocess
import sys
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DEFAULT_JP_PACK = Path(r'D:\Downloads\ffbejpdata\ffbejpdata')
DEFAULT_OVERRIDES = ROOT / 'translations/v022-story-ko/jp_3008_3020_700_ko.json'
DEFAULT_OUT = ROOT / 'build/out/v022_story_restore'


def _resolve_read_input(rel: str) -> Path:
    cand = ROOT / rel
    if cand.exists():
        return cand
    try:
        common = subprocess.check_output(
            ['git', 'rev-parse', '--git-common-dir'], cwd=ROOT, text=True, stderr=subprocess.DEVNULL
        ).strip()
        alt = (ROOT / common).resolve().parent / rel
        if alt.exists():
            return alt
    except Exception:
        pass
    return cand


for _p in (
    _resolve_read_input('tools/vendor'),
    ROOT / 'tools',
    ROOT / 'build',
    ROOT / 'build/engine_overlay',
):
    if _p.exists() and str(_p) not in sys.path:
        sys.path.insert(0, str(_p))

from common_inputs import archive_root  # noqa: E402
from cricodecs import cpk  # noqa: E402

DEFAULT_RELEASE = archive_root('release-2026.11.04.9')
import apply_ko_story as AKS  # noqa: E402
import cpk_inplace  # noqa: E402
import jp_story_patch as JSP  # noqa: E402

RM_AREAS = ('3008', '3020')
ID_KEY = 'Nnb20keZ'
KIND_KEY = 'dX0SkK3j'
FILE_KEY = 'pJ56sAEo'
AREA_KEY = 'uv60hgDW'
IDS_KEY = 'q4f9IdMs'
VER_RE = re.compile(r'^Ver\d+_')
TAG_RE = re.compile(r'<[^>]+>')
HANGUL_RE = re.compile(r'[\uac00-\ud7a3]')
LATIN_RE = re.compile(r'[A-Za-z]')
JP_RE = re.compile(r'[\u3040-\u30ff\u4e00-\u9fff]')
KO_COLUMN = 3


def ndjson(path: Path) -> list[dict]:
    return [json.loads(line) for line in path.read_text(encoding='utf-8').splitlines() if line.strip()]


def raw_ndjson(path: Path) -> list[str]:
    return [line for line in path.read_text(encoding='utf-8').splitlines() if line.strip()]


def release_index(release_dir: Path) -> dict[str, list[tuple[str, str, int]]]:
    index: dict[str, list[tuple[str, str, int]]] = collections.defaultdict(list)
    for z in sorted(release_dir.glob('exvius-data-*.zip')):
        with zipfile.ZipFile(z) as zf:
            for info in zf.infolist():
                if info.filename.lower().endswith('.cpk'):
                    stem_name = VER_RE.sub('', Path(info.filename).name)
                    index[stem_name].append((z.name, info.filename, info.file_size))
    return index


def read_release_cpk(release_dir: Path, index: dict[str, list[tuple[str, str, int]]], name: str) -> tuple[bytes, str]:
    cands = index.get(name)
    if not cands:
        raise FileNotFoundError(f'{name} not found in {release_dir}')
    cands = sorted(cands, key=lambda c: (0 if '/common_lang/' in c[1] else 1, -c[2]))
    zname, member, _ = cands[0]
    with zipfile.ZipFile(release_dir / zname) as zf:
        return zf.read(member), f'{zname}:{member}'


def load_cpk_safe(data: bytes):
    """Load a CPK with cricodecs, falling back to sanitized CP932 names for reading only."""
    for enc in ('utf-8', 'cp932'):
        try:
            pkg = cpk.Cpk.load_bytes(data, encoding=enc)
            infos = list(pkg.file_infos())
            _ = [i.full_path for i in infos]
            return pkg, infos, enc
        except Exception:
            pass
    san, _renamed = AKS.sanitize_names(data)
    pkg = cpk.Cpk.load_bytes(san, encoding='cp932')
    infos = list(pkg.file_infos())
    _ = [i.full_path for i in infos]
    return pkg, infos, 'cp932-sanitized'


def raw_toc_entries(data: bytes) -> tuple[int | None, int | None, list[tuple[bytes, bytes]]]:
    """Read raw (DirName, FileName) bytes directly from the CPK @UTF TOC table."""
    d = bytearray(data)
    hdr, _hs, _he = cpk_inplace._table(d, 0)
    toc_off = hdr.value(0, 'TocOffset')
    sorted_flag = hdr.value(0, 'Sorted') if hdr.find_column('Sorted') >= 0 else None
    gtoc_off = hdr.value(0, 'GtocOffset') if hdr.find_column('GtocOffset') >= 0 else None
    toc, _ts, _te = cpk_inplace._table(d, toc_off)
    has_dir = toc.find_column('DirName') >= 0
    rows = []
    for r in range(toc.row_count):
        dn = toc.string_raw(r, 'DirName') if has_dir else b''
        fn = toc.string_raw(r, 'FileName')
        rows.append((dn, fn))
    return sorted_flag, gtoc_off, rows


def patch_cpk_safe(orig: bytes, replace: dict[str, bytes]) -> tuple[bytes, str]:
    """Patch a CPK in-place via cpk_inplace, preserving exact raw TOC bytes (incl. CP932 names)."""
    for enc in ('utf-8', 'cp932'):
        try:
            return cpk_inplace.patch(orig, replace, encoding=enc), enc
        except UnicodeDecodeError:
            continue
    raise UnicodeDecodeError('cp932', b'', 0, 1, 'Failed to decode CPK TOC paths with utf-8 or cp932')


def parse_sg(data: bytes) -> dict[str, str]:
    out = {}
    for line in data.decode('utf-8-sig').splitlines():
        if not line:
            continue
        parts = line.split('^')
        if len(parts) > KO_COLUMN and parts[KO_COLUMN].strip():
            out[parts[0]] = parts[KO_COLUMN]
    return out


def is_valid_official_ko(text: str) -> bool:
    plain = TAG_RE.sub('', text).strip()
    if not plain:
        return False
    if JP_RE.search(plain):
        return False
    if HANGUL_RE.search(plain):
        return True
    # Pure punctuation / ellipsis / ??? (no Latin or Japanese)
    return not LATIN_RE.search(plain)


def text_kind(filename: str) -> str:
    return 'teller' if ('teller' in filename) else 'dialogue'


def patch_one_cpk(
    name: str,
    orig: bytes,
    file_overrides: dict[str, dict[str, str]],
) -> tuple[bytes, dict[str, int], str]:
    pkg, infos, read_enc = load_cpk_safe(orig)
    by_fn = {info.filename: info for info in infos}
    replace: dict[str, bytes] = {}
    stats: dict[str, int] = collections.defaultdict(int)

    for info in infos:
        fn = info.filename
        if not fn.endswith('.txt') or fn.endswith('_sg.txt'):
            continue
        raw_bytes = pkg.file_bytes(info.toc_index)
        sg_info = by_fn.get(fn[:-4] + '_sg.txt')
        sg_ko = parse_sg(pkg.file_bytes(sg_info.toc_index)) if sg_info is not None else {}
        ovr = file_overrides.get(fn, {})

        lines, newline, bom = AKS.split_rows(raw_bytes)
        kind = text_kind(fn)
        out_lines = []
        changed = False
        for line in lines:
            if not line:
                out_lines.append(line)
                continue
            row_id, sep, body = line.partition(',')
            if not sep:
                out_lines.append(line)
                continue
            stats[f'{kind}_total'] += 1
            if row_id in ovr:
                new_body = ovr[row_id].replace(',', AKS.COMMA)
                stats[f'{kind}_override'] += 1
            elif row_id in sg_ko and is_valid_official_ko(sg_ko[row_id]):
                new_body = sg_ko[row_id].replace(',', AKS.COMMA)
                stats[f'{kind}_official_sg'] += 1
            else:
                new_body = body.replace(',', AKS.COMMA)
                stats[f'{kind}_kept'] += 1
            new_line = f'{row_id},{new_body}'
            if new_line != line:
                changed = True
            out_lines.append(new_line)
        if changed or bom or raw_bytes != AKS.join_rows(out_lines, newline, bom):
            replace[info.full_path] = AKS.join_rows(out_lines, newline, bom)
            stats['txt_files_patched'] += 1

    if not replace:
        return orig, stats, read_enc
    patched, write_enc = patch_cpk_safe(orig, replace)
    return patched, stats, f'{read_enc}/{write_enc}'


def verify_cpk_roundtrip(
    name: str,
    orig: bytes,
    out_path: Path,
    file_overrides: dict[str, dict[str, str]],
) -> list[str]:
    problems: list[str] = []
    out = out_path.read_bytes()

    # 1. Raw TOC integrity & CriWare Sorted=1 invariant
    s1, g1, r1 = raw_toc_entries(orig)
    s2, g2, r2 = raw_toc_entries(out)
    if s1 != s2 or g1 != g2:
        problems.append(f'{name}: CPK header Sorted/Gtoc changed ({s1},{g1}) -> ({s2},{g2})')
    if sorted(r1) != sorted(r2):
        problems.append(f'{name}: raw TOC DirName/FileName bytes changed')
    if s2 == 1:
        keys = [JSP._cri_upper_key((dn + b'/' + fn) if dn else fn) for dn, fn in r2]
        if not all(keys[i] <= keys[i + 1] for i in range(len(keys) - 1)):
            problems.append(f'{name}: Sorted=1 TOC is not in CriWare uppercase binary-search order')

    # 1b. ITOC TocIndex -> TOC.ID bijection check
    with io.BytesIO(out) as fp:
        hdr = JSP._read_chunk_table(fp, 0, b'CPK ')
        toc_off = hdr.get_int(0, b'TocOffset') if hdr.has_col(b'TocOffset') else 0
        itoc_off = hdr.get_int(0, b'ItocOffset') if hdr.has_col(b'ItocOffset') else 0
        if toc_off > 0 and itoc_off > 0:
            toc = JSP._read_chunk_table(fp, toc_off, b'TOC ')
            itoc = JSP._read_chunk_table(fp, itoc_off, b'ITOC')
            if toc.has_col(b'ID') and itoc.has_col(b'ID') and itoc.has_col(b'TocIndex'):
                toc_ids = [toc.get_int(r, b'ID') for r in range(toc.num_rows)]
                for k in range(itoc.num_rows):
                    iid = itoc.get_int(k, b'ID')
                    tidx = itoc.get_int(k, b'TocIndex')
                    if not (0 <= tidx < len(toc_ids)) or toc_ids[tidx] != iid:
                        problems.append(
                            f'{name}: ITOC row {k} ID={iid} TocIndex={tidx} != TOC.ID'
                        )
                        break

    # 2. Reload via cricodecs and verify every inner file
    p1, i1, _ = load_cpk_safe(orig)
    p2, i2, _ = load_cpk_safe(out)
    if sorted(e.full_path for e in i1) != sorted(e.full_path for e in i2):
        problems.append(f'{name}: cricodecs file list mismatch')
        return problems
    by1 = {e.full_path: e for e in i1}
    by2 = {e.full_path: e for e in i2}

    for full_path, e1 in by1.items():
        e2 = by2[full_path]
        d1 = p1.file_bytes(e1.toc_index)
        d2 = p2.file_bytes(e2.toc_index)
        fn = e1.filename
        if not fn.endswith('.txt') or fn.endswith('_sg.txt'):
            if d1 != d2:
                problems.append(f'{name}/{fn}: non-base-txt binary changed')
            continue

        # Must decode cleanly as UTF-8
        try:
            t2 = d2.decode('utf-8-sig')
        except UnicodeDecodeError as ex:
            problems.append(f'{name}/{fn}: UTF-8 decode failed: {ex}')
            continue

        lines1, _, _ = AKS.split_rows(d1)
        lines2 = t2.splitlines()
        rows1 = [l.partition(',') for l in lines1 if l.strip()]
        rows2 = [l.partition(',') for l in lines2 if l.strip()]
        if [r[0] for r in rows1] != [r[0] for r in rows2]:
            problems.append(f'{name}/{fn}: row IDs or order changed ({len(rows1)} vs {len(rows2)})')
            continue

        ovr = file_overrides.get(fn, {})
        for (rid, _s1, b1), (_rid2, s2_sep, b2) in zip(rows1, rows2):
            if not s2_sep:
                problems.append(f'{name}/{fn}:{rid}: missing CSV separator')
                continue
            if ',' in b2:
                problems.append(f'{name}/{fn}:{rid}: raw ASCII comma in row body: {b2!r}')
            if JP_RE.search(b2):
                problems.append(f'{name}/{fn}:{rid}: Japanese character remains: {b2!r}')
            if rid in ovr:
                expected = ovr[rid].replace(',', AKS.COMMA)
                if b2 != expected:
                    problems.append(f'{name}/{fn}:{rid}: override mismatch')
                if 'teller' not in fn:
                    tb = collections.Counter(TAG_RE.findall(b1))
                    tk = collections.Counter(TAG_RE.findall(b2))
                    if tb != tk:
                        problems.append(f'{name}/{fn}:{rid}: tag count mismatch {dict(tb)} != {dict(tk)}')
    return problems


def main() -> None:
    ap = argparse.ArgumentParser(description='Build and verify v0.2.2 JP story restore CPKs (Areas 3008, 3020, 700).')
    ap.add_argument('--release', default=str(DEFAULT_RELEASE))
    ap.add_argument('--jp-pack', default=str(DEFAULT_JP_PACK))
    ap.add_argument('--mst-dir', default=str(_resolve_read_input('build/out/jp_offline/engine/static/mst_decoded')))
    ap.add_argument('--overrides', default=str(DEFAULT_OVERRIDES))
    ap.add_argument('--out', default=str(DEFAULT_OUT))
    args = ap.parse_args()

    sys.stdout.reconfigure(encoding='utf-8')
    release_dir = Path(args.release)
    jp_pack = Path(args.jp_pack)
    mst_dir = Path(args.mst_dir)
    out_dir = Path(args.out)
    cpk_out_dir = out_dir / 'jp_cpk'
    cpk_out_dir.mkdir(parents=True, exist_ok=True)

    overrides_doc = json.loads(Path(args.overrides).read_text(encoding='utf-8'))
    overrides: dict[str, dict[str, dict[str, str]]] = overrides_doc.get('overrides', overrides_doc)

    missions = ndjson(mst_dir / 'F_MISSION_MST.ndjson')
    jp_res = {str(r[ID_KEY]): r for r in ndjson(mst_dir / 'F_RESOURCE_MAP_MST.ndjson')}
    gl_res = {str(r[ID_KEY]): r for r in ndjson(mst_dir / 'F_RESOURCE_MAP_MST.ndjson.global')}
    gl_raw = {str(json.loads(line)[ID_KEY]): line for line in raw_ndjson(mst_dir / 'F_RESOURCE_MAP_MST.ndjson.global')}
    jp_files = {p.name for p in jp_pack.glob('*.cpk')}

    # 1. Collect all 47 targets: 17 (Area 3008) + 18 (Area 3020) + 12 (Area 700)
    targets: list[tuple[str, str, str]] = []
    rm_add_ids: list[str] = []
    for area in RM_AREAS:
        rids = sorted({
            x
            for m in missions
            if str(m.get(AREA_KEY)) == area
            for x in str(m.get(IDS_KEY) or '').split(',')
            if len(x) == 9 and x[0] in ('3', '4')
        })
        for rid in rids:
            if rid in jp_res:
                raise SystemExit(f'Unexpected: Rm scene id {rid} already in JP F_RESOURCE_MAP_MST')
            row = gl_res.get(rid)
            if row is None or row.get(KIND_KEY) != '300':
                raise SystemExit(f'Missing or non-300 GL row for Rm scene id {rid}: {row}')
            targets.append((area, rid, row[FILE_KEY]))
            rm_add_ids.append(rid)

    for rid, row in sorted(jp_res.items(), key=lambda kv: int(kv[0])):
        fn = row.get(FILE_KEY, '')
        if fn.startswith('700') and fn.endswith('.cpk') and fn not in jp_files:
            targets.append(('700', rid, fn))

    assert len(rm_add_ids) == 35, f'Expected 35 Rm scene IDs (17+18), got {len(rm_add_ids)}'
    assert len(targets) == 47, f'Expected 47 total CPKs (17+18+12), got {len(targets)}'

    # 2. Extract, patch in-place, run fix_cpk_toc_sort, and verify roundtrip
    rel_idx = release_index(release_dir)
    area_totals: dict[str, collections.Counter] = collections.defaultdict(collections.Counter)
    toc_sorted_count = 0
    all_problems: list[str] = []
    special_notes: list[str] = []

    for area, rid, name in targets:
        orig, src_where = read_release_cpk(release_dir, rel_idx, name)
        file_ovr = overrides.get(name, {})
        patched, stats, enc_info = patch_one_cpk(name, orig, file_ovr)
        out_path = cpk_out_dir / name
        out_path.write_bytes(patched)
        sort_res = JSP.fix_cpk_toc_sort(out_path)
        if sort_res == 'sorted':
            toc_sorted_count += 1
        if 'cp932' in enc_info or sort_res == 'sorted':
            special_notes.append(f'{name}: enc={enc_info}, toc_sort={sort_res}, src={src_where}')

        problems = verify_cpk_roundtrip(name, orig, out_path, file_ovr)
        all_problems.extend(problems)

        area_totals[area]['cpks'] += 1
        for k, v in stats.items():
            area_totals[area][k] += v

    # 3. Write jp_resource_map_add.ndjson for the 35 Rm scene IDs (43008xxxx & 43020xxxx)
    add_lines = [gl_raw[rid] for rid in sorted(rm_add_ids, key=int)]
    add_path = out_dir / 'jp_resource_map_add.ndjson'
    add_path.write_text('\n'.join(add_lines) + '\n', encoding='utf-8')

    # Verify ndjson schema
    parsed_add = ndjson(add_path)
    if len(parsed_add) != 35:
        all_problems.append(f'jp_resource_map_add.ndjson: expected 35 rows, got {len(parsed_add)}')
    for row in parsed_add:
        if row.get(KIND_KEY) != '300' or not (cpk_out_dir / row.get(FILE_KEY, '')).is_file():
            all_problems.append(f'jp_resource_map_add.ndjson: invalid row {row}')

    if all_problems:
        print(f'ROUNDTRIP VERIFICATION FAILED ({len(all_problems)} problems):')
        for p in all_problems[:30]:
            print('  -', p)
        raise SystemExit(1)

    print(f'Built & verified {len(targets)} CPKs -> {cpk_out_dir}')
    print(f'Wrote {len(parsed_add)} rows -> {add_path}')
    print(f'fix_cpk_toc_sort re-sorted: {toc_sorted_count} CPKs')
    for note in special_notes:
        print(f'  [special] {note}')
    for area in ('3008', '3020', '700'):
        s = area_totals[area]
        print(
            f"  Area {area}: cpks={s['cpks']}, "
            f"dialogue={s['dialogue_total']} (official_sg={s['dialogue_official_sg']}, override={s['dialogue_override']}, kept={s['dialogue_kept']}), "
            f"teller={s['teller_total']} (official_sg={s['teller_official_sg']}, override={s['teller_override']}, kept={s['teller_kept']})"
        )
    print('ROUNDTRIP VERIFICATION OK (47/47 CPKs, 35/35 resource map rows)')


if __name__ == '__main__':
    main()
