"""Generate jp_sp_detail_text.json for the home-quest (SP challenge) detail WebView.

The client opens `F_URL_MST` SP_CHALLENGE_DETAIL_URL (`<WEB>/lapis/app/php/web/statics/spChallenge.php`)
when a player asks for the home-quest detail; the offline engine has no such page, so the WebView came up
blank (device log 2026-11-20 16:33:19, `404 (not in the CDN root)`). jp_sp_detail.py answers that path with
an authored HTML page; this script pre-resolves the Korean text it renders, so the page needs no
translation lookup at request time.

Sources (all already in the repo, no network):
  * challenge title / condition / description: F_SP_CHALLENGE_MST fields G4L0YIB2 / 6uvHX2JG / LVPGo73b,
    Korean from translations/events-ko (manifest category F_SP_CHALLENGE_MST + translated.json);
  * reward names: the JP table for each reward kind (F_ITEM_MST, F_EQUIP_ITEM_MST, F_MATERIA_MST,
    F_IMPORTANT_ITEM_MST, F_EMBLEM_ITEM_MST, F_VISION_CARD_MST, F_RECIPE_BOOK_MST, F_UNIT_MST), Korean
    from translations/items-ko (same manifest/translated pair) and build/engine_overlay/jp_unit_names_ko.json;
  * anything without a translation keeps the Japanese master text.

Run: python -I build/engine_overlay/make_jp_sp_detail_text.py
"""
from __future__ import annotations

import json
import pathlib

HERE = pathlib.Path(__file__).resolve().parent / 'engine_overlay'
REPO = HERE.parent.parent
MST = REPO / 'build' / 'out' / 'jp_offline' / 'engine' / 'static' / 'mst_decoded'
TRANS = REPO / 'translations'
OUT = HERE / 'jp_sp_detail_text.json'

CHALLENGE_TABLE = 'F_SP_CHALLENGE_MST.ndjson'
CHALLENGE_FIELDS = ('G4L0YIB2', '6uvHX2JG', 'LVPGo73b')
# reward kind -> (master file, id token, manifest category, name field)
REWARD_TABLES = {
    '10': ('F_UNIT_MST.ndjson', '3HriTp6B', None, 'G4L0YIB2'),
    '20': ('F_ITEM_MST.ndjson', 'tL6G9egd', 'F_ITEM_MST', 'G4L0YIB2'),
    '21': ('F_EQUIP_ITEM_MST.ndjson', 'J1YX9kmM', 'F_EQUIP_ITEM_MST', 'G4L0YIB2'),
    '22': ('F_MATERIA_MST.ndjson', 'H5jBL0Vf', 'F_MATERIA_MST', 'G4L0YIB2'),
    '23': ('F_IMPORTANT_ITEM_MST.ndjson', '2dfixko3', 'F_IMPORTANT_ITEM_MST', 'G4L0YIB2'),
    '26': ('F_EMBLEM_ITEM_MST.ndjson', '0w6XzofV', 'F_EMBLEM_ITEM_MST', 'G4L0YIB2'),
    '27': ('F_VISION_CARD_MST.ndjson', '5giCMUd2', 'F_VISION_CARD_MST', 'G4L0YIB2'),
    '60': ('F_RECIPE_BOOK_MST.ndjson', 'staFu8U1', 'F_RECIPE_BOOK_MST', 'G4L0YIB2'),
}


def _rows(name):
    path = MST / name
    if not path.is_file():
        return
    with open(path, encoding='utf-8') as fh:
        for line in fh:
            line = line.strip()
            if not line:
                continue
            try:
                row = json.loads(line)
            except ValueError:
                continue
            if isinstance(row, dict):
                yield row


def _translations(folder: str, category: str) -> dict:
    """`{Japanese source: Korean}` for one manifest category (empty when the pair is missing)."""
    try:
        manifest = json.loads((TRANS / folder / 'manifest.json').read_text(encoding='utf-8'))
        translated = json.loads((TRANS / folder / 'translated.json').read_text(encoding='utf-8'))
    except (OSError, ValueError):
        return {}
    out = {}
    for rec in manifest.get('records') or []:
        if not isinstance(rec, dict) or rec.get('category') != category:
            continue
        source, ident = rec.get('source'), rec.get('ffbe_id')
        if isinstance(source, str) and ident in translated:
            out[source] = translated[ident]
    return out


def main() -> int:
    # 1. challenge text, and the reward ids actually referenced (keeps the JSON small)
    ko_by_source = _translations('events-ko', 'F_SP_CHALLENGE_MST')
    challenges, wanted, master_rows = {}, {}, 0
    for row in _rows(CHALLENGE_TABLE):
        master_rows += 1
        for field in CHALLENGE_FIELDS:
            text = row.get(field)
            if isinstance(text, str) and text.strip() and text in ko_by_source:
                challenges[text] = ko_by_source[text]
        for entry in str(row.get('dX6cor8j') or '').split(','):
            fields = [f.strip() for f in entry.split(':')]
            if len(fields) >= 2 and fields[0].isdigit() and fields[1].isdigit():
                wanted.setdefault(fields[0], set()).add(fields[1])

    # 2. reward names, resolved from the master row + the translation of its Japanese name
    names = {}
    unit_ko = {}
    try:
        unit_ko = json.loads((HERE / 'jp_unit_names_ko.json').read_text(encoding='utf-8'))
    except (OSError, ValueError):
        pass
    for kind, (file_name, token, category, name_field) in REWARD_TABLES.items():
        ids = wanted.get(kind, set())
        jp = {}
        for row in _rows(file_name):
            ident, name = str(row.get(token) or ''), row.get(name_field)
            if ident in ids and isinstance(name, str) and name:
                jp[ident] = name
        ko = _translations('items-ko', category) if category else {}
        table = {}
        for ident, name in jp.items():
            table[ident] = (unit_ko.get(ident) if kind == '10' else None) or ko.get(name) or name
        names[kind] = table
        print('reward kind %-3s %-26s ids=%d translated=%d'
              % (kind, file_name, len(table),
                 sum(1 for ident, name in table.items() if name != jp.get(ident))), flush=True)

    doc = {
        'version': 1,
        'source': {
            'challenges': 'translations/events-ko (F_SP_CHALLENGE_MST)',
            'names': 'translations/items-ko + jp_unit_names_ko.json',
        },
        'challenges': challenges,
        'names': names,
    }
    OUT.write_text(json.dumps(doc, ensure_ascii=False, sort_keys=True), encoding='utf-8')
    print('wrote %s: %d challenge source(s) translated of %d row(s), names %s'
          % (OUT.name, len(challenges), master_rows,
             {kind: len(table) for kind, table in names.items()}), flush=True)
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
