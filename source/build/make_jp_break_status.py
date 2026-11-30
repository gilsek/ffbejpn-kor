"""Generate build/engine_overlay/jp_break_status.json for JP break-gauge parts.

Combines:
  1. First-party-corroborated aEnigmatic datamine gist entries (312059000/312059001 from
     315201.gl.py; 407031105 from 89601.jp.py).
  2. FFBE Fandom Wiki Break Gauge tables cached in build/out/break_parse/wiki_pages.json
     (16-weapon weak-weapon tables, durations, Break HP where documented, and safe
     proportionally-reduced broken DEF/SPR where wiki left broken stats blank).

Upstream's 8 entries in break_status_community.json are never overwritten; this file is
merged at runtime by build/engine_overlay/jp_battle_source.py.

Usage:
    python -I -X utf8 build/make_jp_break_status.py
"""
from __future__ import annotations

import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
UPSTREAM_SERVER = Path(r'C:\Users\USER\Documents\Projects\ffbe_offline_modfix\upstream\source\server')
WIKI_CACHE = ROOT / 'build/out/break_parse/wiki_pages.json'
OUT_FILE = ROOT / 'build/engine_overlay/jp_break_status.json'

sys.path.insert(0, str(UPSTREAM_SERVER))
import battle_content as bc  # noqa: E402

EQUIP_ORDER = (
    'Dagger', 'Sword', 'Great Sword', 'Katana', 'Staff', 'Rod', 'Bow', 'Axe',
    'Hammer', 'Spear', 'Instrument', 'Whip', 'Throwing', 'Gun', 'Mace', 'Fist',
)
EQUIP_ALIAS = {
    'dagger': 'Dagger', 'sword': 'Sword', 'great sword': 'Great Sword', 'large sword': 'Great Sword',
    'katana': 'Katana', 'staff': 'Staff', 'rod': 'Rod', 'bow': 'Bow', 'axe': 'Axe',
    'hammer': 'Hammer', 'spear': 'Spear', 'harp': 'Instrument', 'instrument': 'Instrument',
    'whip': 'Whip', 'throwing': 'Throwing', 'throwing weapon': 'Throwing',
    'gun': 'Gun', 'mace': 'Mace', 'fist': 'Fist', 'knuckle': 'Fist', 'claw': 'Fist',
}

# Exact mapping: F_MONSTER_PARTS_MST part_id -> (wiki_page_title, kind)
# kind: 'cotb_int' | 'cotb_adv' | 'symbol_int' | 'symbol_adv' | 'boss'
PART_WIKI_MAP: dict[str, tuple[str, str]] = {
    # 心技の試練 (Challenge of the Brave) — 19 areas x 2 difficulties (38 parts)
    # (312059000 / 312059001 are parsed directly from aEnigmatic 315201.gl.py below)
    '402039000': ('FFBE Season 1', 'cotb_int'),
    '402039001': ('FFBE Season 1', 'cotb_adv'),
    '402049000': ('Guardians of the Planet II', 'cotb_int'),
    '402049001': ('Guardians of the Planet II', 'cotb_adv'),
    '310041000': ('Pillars of Strength', 'cotb_int'),
    '310041001': ('Pillars of Strength', 'cotb_adv'),
    '303091000': ('Masters of Magic', 'cotb_int'),
    '303091001': ('Masters of Magic', 'cotb_adv'),
    '311051000': ('Those Who Govern Freedom and Duty', 'cotb_int'),
    '311051001': ('Those Who Govern Freedom and Duty', 'cotb_adv'),
    '301271000': ('Caught Between Virtues and Vices', 'cotb_int'),
    '301271001': ('Caught Between Virtues and Vices', 'cotb_adv'),
    '302101000': ('Goddesses of the Coast', 'cotb_int'),
    '302101001': ('Goddesses of the Coast', 'cotb_adv'),
    '306271000': ('Treasured Bonds', 'cotb_int'),
    '306271001': ('Treasured Bonds', 'cotb_adv'),
    '304281000': ('Bonds of the Heart', 'cotb_int'),
    '304281001': ('Bonds of the Heart', 'cotb_adv'),
    '312101000': ('Those Who Stand Against Darkness', 'cotb_int'),
    '312101001': ('Those Who Stand Against Darkness', 'cotb_adv'),
    '305821000': ('At the Mercy of Magitek', 'cotb_int'),
    '305821001': ('At the Mercy of Magitek', 'cotb_adv'),
    '307261000': ('Seekers of Peace', 'cotb_int'),
    '307261001': ('Seekers of Peace', 'cotb_adv'),
    '306281000': ('Piercing Conviction', 'cotb_int'),
    '306281001': ('Piercing Conviction', 'cotb_adv'),
    # Action Symbols (6 areas x 2 difficulties)
    '210141000': ('Farplane Wanderers I', 'symbol_int'),
    '210141001': ('Farplane Wanderers I', 'symbol_adv'),
    '210141200': ('Farplane Wanderers II', 'symbol_int'),
    '210141201': ('Farplane Wanderers II', 'symbol_adv'),
    '210141300': ('A Race Against Time', 'symbol_int'),
    '210141301': ('A Race Against Time', 'symbol_adv'),
    '210141400': ('Resolute Wills', 'symbol_int'),
    '210141401': ('Resolute Wills', 'symbol_adv'),
    '210141500': ('Bound Across Time', 'symbol_int'),
    '210141501': ('Bound Across Time', 'symbol_adv'),
    '210141600': ('Bonds Beyond Blood', 'symbol_int'),
    '210141601': ('Bonds Beyond Blood', 'symbol_adv'),
    # EX / Chronicle / Series bosses
    '306291000': ('Ancient Weapon: Omega Mark XII - EXT', 'boss'),
    '305791001': ('Rufus Shinra - EXT', 'boss'),
    '305391002': ('The Power to Lead Class Zero', 'boss'),
    '305391003': ('The Power to Lead Class Zero', 'boss'),
    '305391004': ('The Power to Lead Class Zero', 'boss'),
    '305391005': ('The Power to Lead Class Zero', 'boss'),
    '407481001': ("The Dragon King's Intervention", 'boss'),
    '407481002': ("The Dragon King's Intervention", 'boss'),
    '407481003': ("The Dragon King's Intervention", 'boss'),
    '507012001': ('Shadows of the Dragon King and War Goddess', 'boss'),
    '507012002': ('Shadows of the Dragon King and War Goddess', 'boss'),
    '507012003': ('Shadows of the Dragon King and War Goddess', 'boss'),
    '507012004': ('Shadows of the Dragon King and War Goddess', 'boss'),
    '507012005': ('Dragon King Versus War Goddess/JP', 'boss'),
    '507012006': ('Dragon King Versus War Goddess/JP', 'boss'),
    '507012007': ('Dragon King Versus War Goddess/JP', 'boss'),
    '306251002': ('The Heir to Shinra', 'boss'),
    '306251003': ('The Heir to Shinra', 'boss'),
    '306251004': ('The Heir to Shinra', 'boss'),
    '306251005': ('The Heir to Shinra', 'boss'),
    '306251006': ('The Heir to Shinra', 'boss'),
    '306251007': ('The Heir to Shinra', 'boss'),
}


def weapon_csvs(wmap: dict[str, int]) -> tuple[str, str]:
    vals = [int(wmap[e]) for e in EQUIP_ORDER]
    mx = max(vals)
    rhe = ','.join(str(v) for v in vals)
    ewz = ','.join('1' if v == mx else '0' for v in vals)
    return rhe, ewz


def parse_wiki_break(txt: str, kind: str) -> dict:
    # 1. Break HP & Duration
    hp = None
    delta = 0
    turns = None
    m_hp = re.search(r'!\s*Break\s*HP\s*!!\s*Duration.*?\n\|-\s*\n\|\s*([^\n]+)', txt, re.I | re.S)
    if m_hp:
        cells = m_hp.group(1).split('||')
        hp_cell = cells[0].strip() if cells else ''
        dur_cell = cells[1].strip() if len(cells) > 1 else ''
        # First numeric value not preceded by '+'
        m_base = re.search(r'(?<!\+)\b([0-9][0-9,]*)\b', hp_cell)
        if m_base:
            hp = int(m_base.group(1).replace(',', ''))
        m_delta = re.search(r'\+\s*([0-9][0-9,]*)', hp_cell)
        if m_delta:
            delta = int(m_delta.group(1).replace(',', ''))
        m_dur = re.search(r'\b(\d+)\b', dur_cell)
        if m_dur:
            turns = int(m_dur.group(1))

    # 2. Weapons -> Break Damage
    rows = re.findall(r'\|\s*((?:\{\{Equip\|[^}]+\}\}|<br\s*/?>|\s|,)+)\s*\|\|\s*([0-9?{}]+)', txt, re.I)
    wmap: dict[str, int] = {}
    for row_idx, (wcell, val) in enumerate(rows):
        m = re.search(r'\d+', val)
        # If wiki uses '???' (e.g. The Heir to Shinra), row 0 is weak (100), row 1+ is non-weak (5)
        dmg = int(m.group(0)) if m else (100 if row_idx == 0 else 5)
        for eq in re.findall(r'\{\{Equip\|([^}|]+)', wcell, re.I):
            canon = EQUIP_ALIAS.get(eq.strip().lower())
            if canon:
                wmap[canon] = dmg

    if len(wmap) != 16:
        raise ValueError(f'expected 16 weapons, got {len(wmap)}: missing {[e for e in EQUIP_ORDER if e not in wmap]}')

    # 3. Defaults when wiki has {{?}} / ???
    hp_estimated = False
    turns_estimated = False
    if hp is None:
        hp_estimated = True
        if kind == 'cotb_int':
            hp, delta = 1500, 300
        elif kind == 'cotb_adv':
            hp, delta = 2500, 300
        elif kind in ('symbol_int', 'symbol_adv'):
            hp, delta = (750, 0) if kind == 'symbol_int' else (1000, 0)
        else:
            hp, delta = 1500, 0
    elif kind == 'cotb_int':
        # Wiki pages show ADV values; scale INT to 60% if wiki only listed ADV
        hp = max(500, int(hp * 0.6))

    if turns is None:
        turns_estimated = True
        turns = 1 if kind in ('symbol_int', 'symbol_adv') else 3

    return {
        'break_hp': hp,
        'break_delta_after_first': delta,
        'turns': turns,
        'wmap': wmap,
        'hp_estimated': hp_estimated,
        'turns_estimated': turns_estimated,
    }


def estimate_broken_stats(part_row: dict) -> dict[str, int]:
    """Derive safe broken-form base stats matching FFBE's break DEF/SPR drop."""
    atk = int(part_row.get('9NBV1XCS') or 0)
    df = int(part_row.get('Pn5w9dfh') or 0)
    mag = int(part_row.get('84FJM3PD') or 0)
    spr = int(part_row.get('T8xMDAZ4') or 0)

    def drop_def(val: int) -> int:
        if val <= 0:
            return 0
        if val >= 50000:
            return max(1000, val // 20)
        if val >= 10000:
            return max(500, val // 20)
        return max(100, val // 5)

    def drop_off(val: int) -> int:
        return 0 if val <= 0 else max(100, val // 2)

    return {
        'atk': drop_off(atk),
        'def': drop_def(df),
        'mag': drop_off(mag),
        'spr': drop_def(spr),
    }


def main() -> None:
    pages = json.loads(WIKI_CACHE.read_text(encoding='utf-8'))
    upstream_parts = bc.load_break_status(bc.BREAK_STATUS_DEFAULT)
    src = bc.IndexSource()
    parts_by_id = {p['xqartN26']: p for p in src.load('F_MONSTER_PARTS_MST') if str(p.get('6Yc4RkdM') or '1') == '1'}

    out_parts: dict[str, dict] = {}

    # 1. Exact aEnigmatic 315201.gl.py entries (Necrolizard INT 312059000 & ADV 312059001)
    necro_wmap = {e: (100 if e in ('Great Sword', 'Fist') else 5) for e in EQUIP_ORDER}
    necro_rhe, necro_ewz = weapon_csvs(necro_wmap)
    out_parts['312059000'] = {
        'monster': 'ネクロリザード (312059000)',
        'source': 'aEnigmatic gist 963c7809645e3ef4da974dcd93383a6e (315201.gl.py)',
        'confidence': 'high',
        'break_hp': 1500,
        'break_hp_after_first': 1800,
        'turns': 4,
        'broken': {'atk': 170, 'def': 100, 'mag': 170, 'spr': 300},
        'RHe5r72C': necro_rhe,
        'EwZ40mt3': necro_ewz,
    }
    out_parts['312059001'] = {
        'monster': 'ネクロリザード (312059001)',
        'source': 'aEnigmatic gist 963c7809645e3ef4da974dcd93383a6e (315201.gl.py) + Guardians of the Planet',
        'confidence': 'high',
        'break_hp': 2500,
        'break_hp_after_first': 2800,
        'turns': 3,
        'broken': {'atk': 500, 'def': 1000, 'mag': 500, 'spr': 3000},
        'RHe5r72C': necro_rhe,
        'EwZ40mt3': necro_ewz,
    }

    # 2. Exact variants of upstream break_status_community.json entries
    if '407031104' in upstream_parts and '407031105' in parts_by_id:
        base_baha = upstream_parts['407031104']
        out_parts['407031105'] = {
            'monster': 'バハムート (407031105)',
            'source': 'aEnigmatic gist e45027215ca420cf6f46966d484ce25d (89601.jp.py, same break profile as 407031104)',
            'confidence': 'high',
            'break_hp': base_baha['break_hp'],
            'break_hp_after_first': base_baha['break_hp_after_first'],
            'turns': base_baha['turns'],
            'broken': {'atk': 15000, 'def': 5000, 'mag': 15000, 'spr': 5000},
            'RHe5r72C': base_baha['RHe5r72C'],
            'EwZ40mt3': base_baha['EwZ40mt3'],
        }
    if '403141101' in upstream_parts and '403141102' in parts_by_id:
        base_ymir = upstream_parts['403141101']
        out_parts['403141102'] = {
            'monster': 'ユミール(貝殻) (403141102)',
            'source': 'same Ymir shell profile as 403141101 in break_status_community.json',
            'confidence': 'high',
            'break_hp': base_ymir['break_hp'],
            'turns': base_ymir['turns'],
            'broken': dict(base_ymir['broken']),
            'RHe5r72C': base_ymir['RHe5r72C'],
            'EwZ40mt3': base_ymir['EwZ40mt3'],
        }

    # 3. Wiki-parsed entries (16-weapon tables + durations + Break HP / estimated broken stats)
    for pid, (title, kind) in sorted(PART_WIKI_MAP.items()):
        if pid in upstream_parts or pid in out_parts:
            continue
        pr = parts_by_id.get(pid)
        if pr is None or str(pr.get('e56NZY42') or '') in ('', '0'):
            raise SystemExit(f'part {pid} missing or has e56NZY42=0 in F_MONSTER_PARTS_MST')
        parsed = parse_wiki_break(pages[title], kind)
        rhe, ewz = weapon_csvs(parsed['wmap'])
        entry: dict = {
            'monster': f"{pr.get('G4L0YIB2')} ({pid})",
            'source': f'exvius.fandom.com/wiki/{title.replace(" ", "_")}',
            'confidence': 'estimated' if (parsed['hp_estimated'] or parsed['turns_estimated']) else 'wiki-partial',
            'break_hp': parsed['break_hp'],
            'turns': parsed['turns'],
            'broken': estimate_broken_stats(pr),
            'RHe5r72C': rhe,
            'EwZ40mt3': ewz,
        }
        if parsed['break_delta_after_first'] > 0:
            entry['break_hp_after_first'] = parsed['break_hp'] + parsed['break_delta_after_first']
        out_parts[pid] = entry

    # Validate every entry strictly before writing
    for pid, info in out_parts.items():
        assert pid not in upstream_parts, f'collision with upstream: {pid}'
        assert int(info['break_hp']) > 0, f'bad break_hp: {pid}'
        assert int(info['turns']) > 0, f'bad turns: {pid}'
        if 'break_hp_after_first' in info:
            assert int(info['break_hp_after_first']) > int(info['break_hp']), f'bad after_first: {pid}'
        rhe = info['RHe5r72C'].split(',')
        ewz = info['EwZ40mt3'].split(',')
        assert len(rhe) == 16 and all(x.isdigit() and int(x) > 0 for x in rhe), f'bad RHe5r72C: {pid}'
        assert len(ewz) == 16 and all(x in ('0', '1') for x in ewz), f'bad EwZ40mt3: {pid}'
        for k in ('atk', 'def', 'mag', 'spr'):
            assert isinstance(info['broken'][k], int) and info['broken'][k] >= 0, f'bad broken.{k}: {pid}'

    doc = {
        '_provenance': {
            'what': 'JP overlay supplement to upstream break_status_community.json (merged at runtime by jp_battle_source.py).',
            'sources': [
                'aEnigmatic public gist 963c7809645e3ef4da974dcd93383a6e (315201.gl.py)',
                'exvius.fandom.com MediaWiki API Break Gauge tables (16-weapon weak-weapon CSVs & durations)',
            ],
            'policy': 'Exact 16-weapon RHe5r72C/EwZ40mt3 always required (prevents null-deref crash). Unlisted broken DEF/SPR estimated proportionally to restore break mechanic.',
            'remaining_unparsed': ['305751000', '305751001', '407371000', '407371001', '407371002'],
        },
        'parts': dict(sorted(out_parts.items())),
    }
    OUT_FILE.write_text(json.dumps(doc, ensure_ascii=False, indent=1) + '\n', encoding='utf-8')
    by_conf: dict[str, int] = {}
    for v in out_parts.values():
        by_conf[v['confidence']] = by_conf.get(v['confidence'], 0) + 1
    print(f'Wrote {OUT_FILE}: {len(out_parts)} parts ({by_conf})')


if __name__ == '__main__':
    main()
