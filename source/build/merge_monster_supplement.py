"""Merge missing JP monster & part rows into the battle index TSV tables.

Reads the baseline `F_MONSTER_MST.tsv` and `F_MONSTER_PARTS_MST.tsv` from
`build/out/gl_offline/dec/assets/chaquopy/app.imy`, appends the supplementary
rows from `build/out/ldplayer_logs/F_MONSTER*_supplement.tsv`, validates headers,
column counts, primary keys, and row counts, and writes the merged TSVs (LF) to:
  - build/engine_overlay/content/battle/
  - build/out/seal_story/battle_idx/
  - ffbe_offline_modfix/upstream/source/server/content/battle/

Usage:
    python -I -X utf8 build/merge_monster_supplement.py
"""
from __future__ import annotations

import json
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
APP_IMY = ROOT / 'build/out/gl_offline/dec/assets/chaquopy/app.imy'
SUPP_DIR = ROOT / 'build/out/ldplayer_logs'

OUTPUT_DIRS = (
    ROOT / 'build/engine_overlay/content/battle',
    ROOT / 'build/out/seal_story/battle_idx',
    Path('C:/Users/USER/Documents/Projects/ffbe_offline_modfix/upstream/source/server/content/battle'),
)


def parse_index_tsv(raw: str, expected_table: str, expected_cols: int) -> tuple[dict, list[list[str]]]:
    """Parse an index TSV string into (metadata_dict, row_cells_list)."""
    lines = [line for line in raw.splitlines() if line]
    if not lines or not lines[0].startswith('#'):
        raise ValueError(f'{expected_table}: missing provenance header line')
    meta = json.loads(lines[0][1:].strip())
    if meta.get('table') != expected_table:
        raise ValueError(f'{expected_table}: header table mismatch: {meta.get("table")!r}')
    fields = meta.get('fields') or []
    if len(fields) != expected_cols:
        raise ValueError(f'{expected_table}: expected {expected_cols} fields, got {len(fields)}')

    rows: list[list[str]] = []
    for idx, line in enumerate(lines[1:], start=2):
        cells = line.split('\t')
        if len(cells) != expected_cols:
            raise ValueError(f'{expected_table}: line {idx} has {len(cells)} cols, expected {expected_cols}')
        rows.append(cells)
    if len(rows) != int(meta.get('rows', -1)):
        raise ValueError(f'{expected_table}: row count mismatch: {len(rows)} != {meta.get("rows")}')
    return meta, rows


def merge_table(
    table: str,
    filename: str,
    supp_filename: str,
    key_indices: tuple[int, ...],
    expected_cols: int,
) -> dict[str, int]:
    """Merge baseline and supplement rows for one battle index table and write all targets."""
    with zipfile.ZipFile(APP_IMY) as zf:
        base_raw = zf.read(f'content/battle/{filename}').decode('utf-8')
    supp_raw = (SUPP_DIR / supp_filename).read_text(encoding='utf-8')

    base_meta, base_rows = parse_index_tsv(base_raw, table, expected_cols)
    supp_meta, supp_rows = parse_index_tsv(supp_raw, table, expected_cols)

    if base_meta['fields'] != supp_meta['fields']:
        raise ValueError(f'{table}: baseline and supplement field headers differ')

    merged: dict[tuple[str, ...], list[str]] = {}
    for row in base_rows:
        key = tuple(row[i] for i in key_indices)
        merged[key] = row

    added = 0
    overlaps = 0
    for row in supp_rows:
        key = tuple(row[i] for i in key_indices)
        if key in merged:
            overlaps += 1
            continue
        merged[key] = row
        added += 1

    sorted_rows = sorted(merged.values(), key=lambda r: tuple(int(r[i]) for i in key_indices))
    out_meta = dict(base_meta)
    out_meta['rows'] = len(sorted_rows)

    header_line = '# ' + json.dumps(out_meta, ensure_ascii=False)
    output_text = '\n'.join([header_line, *('\t'.join(r) for r in sorted_rows)]) + '\n'
    output_bytes = output_text.encode('utf-8')

    for out_dir in OUTPUT_DIRS:
        out_dir.mkdir(parents=True, exist_ok=True)
        (out_dir / filename).write_bytes(output_bytes)

    return {
        'baseline': len(base_rows),
        'supplement': len(supp_rows),
        'added': added,
        'overlaps': overlaps,
        'merged': len(sorted_rows),
    }


def main() -> None:
    specs = (
        ('F_MONSTER_MST', 'F_MONSTER_MST.tsv', 'F_MONSTER_MST_supplement.tsv', (0,), 3),
        ('F_MONSTER_PARTS_MST', 'F_MONSTER_PARTS_MST.tsv', 'F_MONSTER_PARTS_MST_supplement.tsv', (0, 1), 51),
    )
    for table, filename, supp_filename, key_indices, expected_cols in specs:
        stats = merge_table(table, filename, supp_filename, key_indices, expected_cols)
        print(f'{table}: {stats}', flush=True)


if __name__ == '__main__':
    main()
