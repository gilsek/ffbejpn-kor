"""Generate build/engine_overlay/jp_collapsed_missions.json for Vortex events.

Identifies daily/repeated duplicate missions inside Vortex event archive dungeons
(`jp_event_groups.json['areas']`, excluding Story Digest 650 and separate-reward
FFVII AC prism quests 3056) and collapses missions that share an identical enemy
composition down to the first representative mission in file order.

Usage:
    python -I -X utf8 build/make_jp_collapsed_missions.py
"""
from __future__ import annotations

import json
import re
from collections import defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
MST_DIR = ROOT / 'build/out/jp_offline/engine/static/mst_decoded'
IDX_DIR = ROOT / 'build/out/seal_story/battle_idx'
EVENT_GROUPS_PATH = ROOT / 'build/engine_overlay/jp_event_groups.json'
OUT_PATH = ROOT / 'build/engine_overlay/jp_collapsed_missions.json'

EXCLUDED_AREAS = {'650', '3056'}
NAME_SIG_DUNGEONS = {'30101', '30201', '31101'}
DATE_SUFFIX_RE = re.compile(
    r'([\s\u3000]*[\(（]?\d{1,2}/\d{1,2}[\)）]?|[\s\u3000]*\d+日目|[\s\u3000]*あと\d+日)$'
)
# 挑戦の間 (902..905, 237 missions each -> 17/17/11/11): keep unique Door Pot tiers (HP/SPR in 902, MP/MAG
# in 903, ATK in 904, DEF in 905; drop 9040107..112 HP and 9050107..112 MAG duplicates) plus the best
# 2x Red Star Quartz rotation (378..382). Map the 892 dropped rotations to the matching difficulty tier.
CHALLENGE_HALL_KEEP = {
    '90201': {f'9020{i}' for i in range(101, 113)} | {f'9020{i}' for i in range(378, 383)},
    '90301': {f'9030{i}' for i in range(101, 113)} | {f'9030{i}' for i in range(378, 383)},
    '90401': {f'9040{i}' for i in range(101, 107)} | {f'9040{i}' for i in range(378, 383)},
    '90501': {f'9050{i}' for i in range(101, 107)} | {f'9050{i}' for i in range(378, 383)},
}
CHALLENGE_TIER_SUFFIX = (
    ('初級', '0101'),
    ('中級', '0378'),
    ('上級', '0379'),
    ('超級', '0380'),
    ('覚醒級', '0381'),
    ('魔人級', '0382'),
)


def load_ndjson(path: Path) -> list[dict]:
    with path.open(encoding='utf-8') as fh:
        return [json.loads(line) for line in fh if line.strip()]


def load_tsv_rows(path: Path) -> list[dict[str, str]]:
    with path.open(encoding='utf-8') as fh:
        first = fh.readline()
        meta = json.loads(first[1:].strip())
        fields = meta['fields']
        return [
            dict(zip(fields, line.rstrip('\n').split('\t')))
            for line in fh
            if line.strip()
        ]


def build_mission_enemies() -> tuple[dict[str, set[str]], dict[str, str]]:
    lot_by_id: dict[str, set[str]] = defaultdict(set)
    for row in load_tsv_rows(IDX_DIR / 'F_BATTLE_LOTTERY_MST.tsv'):
        if int(row.get('ixDq7yJ8') or 0) > 0:
            lot_by_id[row['c2gnh6Jd']].add(row['2fY1IomW'])

    grp_parts: dict[str, set[str]] = defaultdict(set)
    for row in load_tsv_rows(IDX_DIR / 'F_BATTLE_GROUP_MST.tsv'):
        grp_parts[row['2fY1IomW']].add(row['xqartN26'])

    mission_enemies: dict[str, set[str]] = defaultdict(set)
    for row in load_tsv_rows(IDX_DIR / 'F_MISSION_PHASE_MST.tsv'):
        mid = row.get('qo3PECw6') or ''
        lid = row.get('6uIYE15X') or ''
        for gid in lot_by_id.get(lid, ()):
            mission_enemies[mid].update(grp_parts.get(gid, ()))

    monster_names = {
        row['xqartN26']: row['G4L0YIB2']
        for row in load_tsv_rows(IDX_DIR / 'F_MONSTER_MST.tsv')
    }
    return mission_enemies, monster_names


def primary_area_missions(dungeons: list[dict], missions: list[dict], areas: set[str]) -> set[str]:
    """Mirror ffbe_player._event_area_facts() to verify no primary mission is dropped."""
    by_dungeon: dict[str, str] = {}
    for row in missions:
        mid = str(row.get('qo3PECw6') or '')
        if mid:
            by_dungeon.setdefault(str(row.get('U9iHsau3') or ''), mid)
    by_area: dict[str, str] = {}
    for row in dungeons:
        did = str(row.get('U9iHsau3') or '')
        if did in by_dungeon:
            by_area.setdefault(str(row.get('uv60hgDW') or ''), did)
    primaries: set[str] = set()
    for aid in areas:
        did = by_area.get(aid)
        if did and did in by_dungeon:
            primaries.add(by_dungeon[did])
    return primaries


def enemy_signature(
    mid: str,
    did: str,
    mission_enemies: dict[str, set[str]],
    monster_names: dict[str, str],
) -> tuple[str, ...]:
    parts = mission_enemies.get(mid, ())
    if did in NAME_SIG_DUNGEONS:
        return tuple(sorted({monster_names.get(pid, pid) for pid in parts}))
    return tuple(sorted(parts))


def challenge_hall_target(did: str, name: str) -> str:
    prefix = did[:4]
    for tier, suffix in CHALLENGE_TIER_SUFFIX:
        if tier in name:
            return f'{prefix}{suffix}'
    return f'{prefix}0382'


def missing_prereq_switches(missions: list[dict], dropped: set[str]) -> set[str]:
    needed: set[str] = set()
    provided: set[str] = set()
    for m in missions:
        if str(m['qo3PECw6']) in dropped:
            continue
        for tok in str(m.get('juA0Z4m7') or '').split(','):
            t = tok.strip()
            if t and t != '0':
                needed.add(t)
        for tok in str(m.get('dIPkNn61') or '').split(','):
            t = tok.strip()
            if t and t != '0':
                provided.add(t)
    return needed - provided


def identical_mission_key(
    m: dict,
    mid: str,
    did: str,
    mission_enemies: dict[str, set[str]],
    monster_names: dict[str, str],
) -> tuple:
    return (
        m.get('G4L0YIB2') or '',
        enemy_signature(mid, did, mission_enemies, monster_names),
        str(m.get('8xi6Xvyk') or ''),
        str(m.get('1x4bG2J8') or ''),
        str(m.get('52KBR9qV') or ''),
        str(m.get('q4f9IdMs') or ''),
        str(m.get('bs60p4LC') or ''),
        str(m.get('6w4xiIsS') or ''),
        str(m.get('MxLFKZ13') or ''),
    )


def main() -> None:
    dungeons = load_ndjson(MST_DIR / 'F_DUNGEON_MST.ndjson')
    missions = load_ndjson(MST_DIR / 'F_MISSION_MST.ndjson')
    ev_areas = set(json.loads(EVENT_GROUPS_PATH.read_text(encoding='utf-8'))['areas'])
    mission_enemies, monster_names = build_mission_enemies()

    by_dun: dict[str, list[dict]] = defaultdict(list)
    dun_area: dict[str, str] = {}
    for d in dungeons:
        dun_area[str(d['U9iHsau3'])] = str(d.get('uv60hgDW') or '')
    for m in missions:
        did = str(m.get('U9iHsau3') or '')
        by_dun[did].append(m)

    drop_to_keep: dict[str, str] = {}
    collapsed_dungeons = 0

    for did, keep_set in CHALLENGE_HALL_KEEP.items():
        aid = dun_area.get(did) or ''
        if aid not in ev_areas or aid in EXCLUDED_AREAS:
            continue
        dropped_here = 0
        for m in by_dun.get(did, ()):
            mid = str(m['qo3PECw6'])
            if mid not in keep_set:
                drop_to_keep[mid] = challenge_hall_target(did, m.get('G4L0YIB2') or '')
                dropped_here += 1
        if dropped_here:
            collapsed_dungeons += 1

    for did in sorted(by_dun, key=lambda x: (int(x) if x.isdigit() else 0, x)):
        if did in CHALLENGE_HALL_KEEP:
            continue
        ms = by_dun[did]
        aid = dun_area.get(did) or str(ms[0].get('uv60hgDW') or '')
        if aid not in ev_areas or aid in EXCLUDED_AREAS:
            continue
        real_ms = [m for m in ms if '(バナー)' not in (m.get('G4L0YIB2') or '')]
        dis = [
            m for m in real_ms
            if m.get('1C7GDEv4') and m['1C7GDEv4'] in str(m.get('dIPkNn61') or '').split(',')
        ]
        lim = [
            m for m in real_ms
            if str(m.get('1Xfx5nPZ')) == '1'
            and (DATE_SUFFIX_RE.search(m.get('G4L0YIB2') or '') or did == '329101')
        ]
        targets = dis if len(dis) >= 2 else (lim if len(lim) >= 2 else [])
        if len(targets) < 2:
            continue

        seen_sigs: dict[tuple[str, ...], str] = {}
        dropped_here = 0
        for m in targets:
            mid = str(m['qo3PECw6'])
            sig = enemy_signature(mid, did, mission_enemies, monster_names)
            if sig not in seen_sigs:
                seen_sigs[sig] = mid
            else:
                drop_to_keep[mid] = seen_sigs[sig]
                dropped_here += 1
        if dropped_here:
            collapsed_dungeons += 1

    # Additional identical-mission chains (228, 3021, 6040, 6041, 708, ...), guarded against
    # breaking any kept mission's juA0Z4m7 clear switch dependency.
    missing_before = missing_prereq_switches(missions, set(drop_to_keep))
    cand_drop: dict[str, str] = {}
    cand_dids: dict[str, str] = {}
    for did in sorted(by_dun, key=lambda x: (int(x) if x.isdigit() else 0, x)):
        if did in CHALLENGE_HALL_KEEP:
            continue
        ms = by_dun[did]
        aid = dun_area.get(did) or str(ms[0].get('uv60hgDW') or '')
        if aid not in ev_areas or aid in EXCLUDED_AREAS:
            continue
        real_ms = [m for m in ms if '(バナー)' not in (m.get('G4L0YIB2') or '')]
        seen_ident: dict[tuple, str] = {}
        for m in real_ms:
            mid = str(m['qo3PECw6'])
            if mid in drop_to_keep:
                continue
            key = identical_mission_key(m, mid, did, mission_enemies, monster_names)
            if key not in seen_ident:
                seen_ident[key] = mid
            else:
                cand_drop[mid] = seen_ident[key]
                cand_dids[mid] = did

    if cand_drop:
        while True:
            missing = missing_prereq_switches(missions, set(drop_to_keep) | set(cand_drop))
            excess = missing - missing_before
            if not excess:
                break
            restored = 0
            for m in missions:
                mid = str(m['qo3PECw6'])
                if mid not in cand_drop:
                    continue
                sws = {
                    t.strip()
                    for t in str(m.get('dIPkNn61') or '').split(',')
                    if t.strip() and t.strip() != '0'
                }
                if sws & excess:
                    del cand_drop[mid]
                    restored += 1
            if not restored:
                break
        drop_to_keep.update(cand_drop)
        collapsed_dungeons += len({cand_dids[mid] for mid in cand_drop})

    missing_after = missing_prereq_switches(missions, set(drop_to_keep))
    if not missing_after <= missing_before:
        raise RuntimeError(f'New collapsed missions broke prerequisite switches: {sorted(missing_after - missing_before)}')

    primaries = primary_area_missions(dungeons, missions, ev_areas)
    bad_primaries = sorted(primaries & set(drop_to_keep))
    if bad_primaries:
        raise RuntimeError(f'Primary area missions would be dropped: {bad_primaries}')

    OUT_PATH.write_text(
        json.dumps({'drop_to_keep': drop_to_keep}, ensure_ascii=False, indent=1) + '\n',
        encoding='utf-8',
    )
    print(
        f'Wrote {OUT_PATH}: collapsed_dungeons={collapsed_dungeons}, '
        f'dropped_missions={len(drop_to_keep)}, identical_extra={len(cand_drop)}, '
        f'verified_primaries={len(primaries)}'
    )


if __name__ == '__main__':
    main()
