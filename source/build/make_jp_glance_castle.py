"""Reconstruct the 15 missing Glaive Castle (グランス城・探索) monster rows from the JP master.

Mission 7640101 (HARD) / 7640102 (EASY) reference fifteen F_MONSTER_MST /
F_MONSTER_PARTS_MST ids that are absent from the JP 11.0.0 battle index. This script
rebuilds those rows from same-race originals in the same JP master and writes
`build/engine_overlay/jp_glance_castle_monsters.json`, which `jp_glance_castle.py`
appends to the engine's index source (missing ids only).

Every value is documented per actor in the JSON (`actors`): the race, the target
level, the calibration cohort (member ids + scaled medians), the template row the
presentation fields and AI/skill set were borrowed from, and any published override.

Sources
  * JP battle index tables (same oracle as the running engine):
    F_MONSTER_MST / F_MONSTER_PARTS_MST / F_BATTLE_GROUP_MST / F_MONSTER_SKILL_SET_MST /
    F_MONSTER_SKILL_MST  (build/out/ios_engine_runtime/app/content/battle/*.tsv)
  * JP monster dictionary for the display name, race and graphic id:
    build/out/jp_offline/engine/static/mst_decoded/F_MONSTER_DICTIONARY_MST.ndjson
  * JP mission rows for the difficulty -> level mapping:
    build/out/jp_offline/engine/static/mst_decoded/F_MISSION_MST.ndjson
  * Published HARD boss HP only (Japanese wiki front page values, 2017 collaboration):
    Chimera 3,600,000 / Dark Lord 4,000,000  (same numbers the upstream repair records)
    No ENGLISH/Global monster stat is used anywhere.

Run:  python -I -X utf8 build/make_jp_glance_castle.py [--check]
      --check   recompute and compare with the committed JSON, change nothing.
"""
from __future__ import annotations

import argparse
import json
import math
import os
import statistics
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
INDEX = os.path.join(ROOT, 'build', 'out', 'ios_engine_runtime', 'app', 'content', 'battle')
DECODED = os.path.join(ROOT, 'build', 'out', 'jp_offline', 'engine', 'static', 'mst_decoded')
OUT = os.path.join(ROOT, 'build', 'engine_overlay', 'jp_glance_castle_monsters.json')

MISSIONS = ('7640101', '7640102')
DIFFICULTY_LEVEL = {95: 99, 15: 16}       # round(99 * difficulty / 95), hard-capped at 99
# Published HARD HP (Japanese wiki). Only these two values come from outside the JP master.
BOSS_HP = {'301141000': 3600000, '301141001': 3600000,
           '305241000': 4000000, '305241001': 4000000}
BOSSES = set(BOSS_HP)
# The five-body Imp formation's aggregate HP is constrained to its tier's Chimera budget
# (the guide calls the Imps unusually durable; a per-body median cannot be recovered).
IMP_BUDGET_SOURCE = {'7640101': '301141001', '7640102': '301141000'}
STAT_TOKENS = ('fh31sk7B', 'PC97pWQj', '9NBV1XCS', 'Pn5w9dfh', '84FJM3PD', 'T8xMDAZ4')
# Regular calibration excludes non-combat gimmick rows: HP 1,000..500,000, each main stat 1..2,000,
# single body, no MonsterBreak. Boss calibration uses the reference script's 1M..8M HP band.
REGULAR_HP = (1000, 500000)
BOSS_HP_RANGE = (1000000, 8000000)
REGULAR_STAT_CAP = 2000
BOSS_STAT_CAP = 10000
COHORT_RADIUS = 5


def read_tsv(table: str) -> tuple[list[str], list[dict]]:
    with open(os.path.join(INDEX, table + '.tsv'), encoding='utf8') as fh:
        meta = json.loads(fh.readline()[1:])
        fields = meta['fields']
        rows = [dict(zip(fields, line.rstrip('\n').split('\t'))) for line in fh if line.strip()]
    return fields, rows


def read_ndjson(name: str) -> list[dict]:
    with open(os.path.join(DECODED, name), encoding='utf8') as fh:
        return [json.loads(line) for line in fh if line.strip()]


def num(value) -> int:
    try:
        return int(value or 0)
    except (TypeError, ValueError):
        return 0


def mission_rows() -> dict[str, dict]:
    return {row['qo3PECw6']: row for row in read_ndjson('F_MISSION_MST.ndjson')}


def collect() -> dict:
    part_fields, parts = read_tsv('F_MONSTER_PARTS_MST')
    monster_fields, monsters = read_tsv('F_MONSTER_MST')
    groups = read_tsv('F_BATTLE_GROUP_MST')[1]
    skill_sets = {row['A5x02C6a']: row for row in read_tsv('F_MONSTER_SKILL_SET_MST')[1]
                  if 'A5x02C6a' in row}
    skills = {row['6E5u1xrs'] for row in read_tsv('F_MONSTER_SKILL_MST')[1] if '6E5u1xrs' in row}
    dictionary = {row['V9j8wJcC']: row for row in read_ndjson('F_MONSTER_DICTIONARY_MST.ndjson')}
    missions = mission_rows()

    parts_by: dict[str, list[dict]] = {}
    for row in parts:
        parts_by.setdefault(row['xqartN26'], []).append(row)
    mon_by = {row['xqartN26']: row for row in monsters}

    # Which actors each mission's own group prefix references (len(mid)+2 = the group row ids).
    actors_by_mission: dict[str, list[dict]] = {}
    actor_tiers: dict[str, set[str]] = {}
    for mid in MISSIONS:
        rows = [row for row in groups
                if row['2fY1IomW'].startswith(mid) and len(row['2fY1IomW']) == len(mid) + 2]
        if not rows:
            raise SystemExit('mission %s: no original field group rows' % mid)
        actors_by_mission[mid] = rows
        for row in rows:
            actor_tiers.setdefault(row['xqartN26'], set()).add(mid)
    actors = sorted(actor_tiers, key=int)
    if len(actors) != 15:
        raise SystemExit('expected 15 Glaive actors, found %d' % len(actors))

    def target_level(mid: str) -> int:
        difficulty = num((missions.get(mid) or {}).get('52KBR9qV'))
        if difficulty in DIFFICULTY_LEVEL:
            return DIFFICULTY_LEVEL[difficulty]
        return max(1, min(99, round(99 * difficulty / 95)))

    def cohort(race: str, level: int, boss: bool) -> list[tuple[int, str, dict]]:
        """Nearest level band of same-race single-body original profiles."""
        cands = []
        for pid, rows in parts_by.items():
            if len(rows) != 1:
                continue
            row = rows[0]
            hp, lv = num(row.get('fh31sk7B')), num(row.get('7wV3QZ80'))
            if row.get('a9qg8vnP') != race or lv <= 0:
                continue
            if str(row.get('e56NZY42', '0')) not in ('', '0'):
                continue
            if boss:
                if not BOSS_HP_RANGE[0] <= hp <= BOSS_HP_RANGE[1]:
                    continue
                cap = BOSS_STAT_CAP
            else:
                if not REGULAR_HP[0] <= hp <= REGULAR_HP[1] or int(pid) >= 300000000:
                    continue
                cap = REGULAR_STAT_CAP
            if any(not (1 <= num(row.get(t)) <= cap) for t in ('9NBV1XCS', 'Pn5w9dfh',
                                                                '84FJM3PD', 'T8xMDAZ4')):
                continue
            cands.append((abs(lv - level), pid, row))
        if not cands:
            raise SystemExit('no same-race calibration rows for race %r level %d boss=%s'
                             % (race, level, boss))
        cands.sort(key=lambda entry: (entry[0], int(entry[1])))
        radius = max(cands[0][0], COHORT_RADIUS)
        return [entry for entry in cands if entry[0] <= radius]

    def scaled(values: list[tuple[int, str, dict]], level: int) -> dict[str, int]:
        result = {}
        for token in STAT_TOKENS:
            scaled_values = [num(row.get(token)) * level / max(1, num(row.get('7wV3QZ80')))
                             for _, _, row in values]
            result[token] = max(0, math.ceil(statistics.median(scaled_values)))
        for token in ('9NBV1XCS', 'Pn5w9dfh', '84FJM3PD', 'T8xMDAZ4'):
            result[token] = max(1, result[token])
        return result

    def skill_set_ok(set_id: str) -> bool:
        if set_id in ('', '0'):
            return True
        entry = skill_sets.get(set_id)
        if entry is None:
            return False
        return all(sid in skills
                   for sid in (entry.get('7qxLC5hP') or '').split(',') if sid.strip())

    # Per-actor calibration (nothing is written yet; EASY boss scaling needs the regular medians).
    plans: dict[str, dict] = {}
    for pid in actors:
        tiers = actor_tiers[pid]
        if len(tiers) != 1:
            raise SystemExit('actor %s is referenced by more than one tier: %s'
                             % (pid, sorted(tiers)))
        mid = next(iter(tiers))
        level = target_level(mid)
        boss = pid in BOSSES
        graphic = str(int(pid) // 100)
        entry = dictionary.get(graphic)
        if entry is None:
            raise SystemExit('actor %s: dictionary graphic %s is missing' % (pid, graphic))
        race, name = entry['a9qg8vnP'], entry['G4L0YIB2']
        calib = cohort(race, level, boss)
        values = scaled(calib, level)
        template = calib[0][2]
        plans[pid] = {
            'mission': mid, 'level': level, 'boss': boss, 'race': race, 'name': name,
            'graphic': graphic, 'values': values, 'cohort': calib, 'template': template,
        }

    def regular_median_hp(race: str, level: int) -> int:
        return scaled(cohort(race, level, False), level)['fh31sk7B']

    # Published / constrained HP overrides.
    for pid, plan in plans.items():
        if pid not in BOSSES:
            continue
        if plan['level'] == 99:
            plan['hp_override'] = BOSS_HP[pid]
            plan['hp_basis'] = 'published HARD HP (Japanese wiki collaboration guide)'
        else:
            hard_hp = BOSS_HP[pid]
            easy_hp = regular_median_hp(plan['race'], plan['level'])
            hard_regular = regular_median_hp(plan['race'], 99)
            scaled_hp = math.ceil(hard_hp * easy_hp / max(1, hard_regular))
            plan['hp_override'] = max(1, scaled_hp)
            plan['hp_basis'] = ('published HARD HP scaled by the same-race regular-monster HP '
                                'ratio between level %d and level 99 (%d/%d); no published EASY HP'
                                % (plan['level'], easy_hp, hard_regular))
    easy_chimera = plans['301141000']['hp_override']
    for pid, plan in plans.items():
        if not pid.startswith('1040610'):
            continue
        budget = plans['301141001']['hp_override'] if plan['level'] == 99 else easy_chimera
        plan['hp_override'] = max(1, math.ceil(budget / 5))
        plan['hp_basis'] = ('five-body Imp formation: aggregate HP equals the tier\'s Chimera HP '
                            'budget (%d / 5); guide calls the Imps unusually durable and no per-body '
                            'retail row survives' % budget)

    # Parts rows. Presentation/resist/AI fields are copied from the calibration template; the
    # identity, level, race and stats are overwritten.
    part_rows: dict[str, dict] = {}
    monster_rows: dict[str, dict] = {}
    provenance: dict[str, dict] = {}
    for pid, plan in plans.items():
        template = plan['template']
        row = {field: template.get(field, '') for field in part_fields}
        row.update({
            'xqartN26': pid,
            '6Yc4RkdM': '1',
            'G4L0YIB2': plan['name'],
            'a9qg8vnP': plan['race'],
            '7wV3QZ80': str(plan['level']),
            'e56NZY42': '0',
            '9BetM2Ds': '',
            '2U3Zbxpy': '0',
            '0ePkR9nZ': '0',
        })
        for token, value in plan['values'].items():
            row[token] = str(value)
        if 'hp_override' in plan:
            row['fh31sk7B'] = str(plan['hp_override'])
        # Combat behaviour: the Imps have no surviving own-species action data, so they get the
        # generic basic attack. Every other actor borrows the calibration template's AI/skill set
        # when the entire set resolves against the JP skill master; otherwise basic attack only.
        ai, skill_set = template.get('8a6gAwN9', '1'), template.get('A5x02C6a', '0')
        if pid.startswith('1040610'):
            ai, skill_set = '1', '0'
            combat_basis = ('basic attack only (generic AI1, skill set 0): the チビデビル rows and '
                            'their action data are absent, so no own-species set can be borrowed')
        elif not skill_set_ok(skill_set):
            ai, skill_set = '1', '0'
            combat_basis = ('basic attack only (generic AI1, skill set 0): template set %r does '
                            'not resolve in F_MONSTER_SKILL_SET_MST/F_MONSTER_SKILL_MST'
                            % template.get('A5x02C6a'))
        else:
            combat_basis = ('same-race template %s (%s) AI %s / skill set %s; every skill id in '
                            'the set resolves in the JP master' % (
                                template['xqartN26'],
                                (mon_by.get(template['xqartN26']) or {}).get('G4L0YIB2', ''),
                                ai, skill_set))
        row['8a6gAwN9'] = ai
        row['A5x02C6a'] = skill_set
        part_rows[pid] = row
        monster_rows[pid] = {'xqartN26': pid, 'G4L0YIB2': plan['name'], 'V9j8wJcC': plan['graphic']}
        provenance[pid] = {
            'mission': plan['mission'],
            'tier': 'HARD' if plan['level'] == 99 else 'EASY',
            'name': plan['name'],
            'graphic': plan['graphic'],
            'race': plan['race'],
            'level': plan['level'],
            'boss': plan['boss'],
            'calibration': {
                'method': ('median of original single-body same-race profiles in the nearest '
                           'level band (radius %d), each scaled linearly to level %d; boss band '
                           'HP 1M..8M / stat<=%d, regular band HP 1K..500K / stat<=%d'
                           % (max(COHORT_RADIUS, 0), plan['level'], BOSS_STAT_CAP,
                              REGULAR_STAT_CAP)),
                'source_rows': len(plan['cohort']),
                'source_ids': [entry[1] for entry in plan['cohort']],
                'scaled_medians': plan['values'],
            },
            'template': {
                'id': template['xqartN26'],
                'name': (mon_by.get(template['xqartN26']) or {}).get('G4L0YIB2', ''),
                'level': template.get('7wV3QZ80'),
                'note': ('AI/skill/resist/presentation fields copied from this row; stats and '
                         'identity are not'),
            },
            'hp_override': plan.get('hp_override'),
            'hp_basis': plan.get('hp_basis', 'same-race calibration median scaled to the level'),
            'combat_basis': combat_basis,
        }

    # Sanity: every group slot resolves, and each mission's actor set is fully covered.
    for mid, rows in actors_by_mission.items():
        missing = sorted({row['xqartN26'] for row in rows} - set(part_rows), key=int)
        if missing:
            raise SystemExit('mission %s still references unreconstructed parts %s' % (mid, missing))

    doc = {
        '_provenance': {
            'purpose': ('F_MONSTER_MST / F_MONSTER_PARTS_MST rows for the fifteen actors of '
                        'ミッション 7640101 (グランス城・探索 HARD) and 7640102 (EASY), which the '
                        'JP 11.0.0 battle index does not carry'),
            'sources': [
                'build/out/ios_engine_runtime/app/content/battle/*.tsv '
                '(F_MONSTER_MST, F_MONSTER_PARTS_MST, F_BATTLE_GROUP_MST, '
                'F_MONSTER_SKILL_SET_MST, F_MONSTER_SKILL_MST; sha256 in each header)',
                'build/out/jp_offline/engine/static/mst_decoded/F_MONSTER_DICTIONARY_MST.ndjson '
                '(display name / race / graphic id)',
                'build/out/jp_offline/engine/static/mst_decoded/F_MISSION_MST.ndjson '
                '(difficulty field 52KBR9qV -> target level)',
                'published HARD boss HP only: Chimera 3,600,000, Dark Lord 4,000,000 '
                '(Japanese wiki collaboration guide https://ffbe.gorillawiki.jp/entry/10712 , '
                'https://altema.jp/ffbe/glancecastletansaku-49915 ; the same two values the '
                'upstream repair records)',
            ],
            'method': ('original group/position/slot rows are not touched; only the missing monster '
                       'and parts ids are added. Every stat is the median of same-race original '
                       'profiles from the JP master, scaled to the mission difficulty level. '
                       'The two boss HP values and the five-body Imp budget are the only '
                       'externally constrained numbers; EASY boss HP has no published value and is '
                       'scaled from its tier. This is a documented reconstruction, NOT recovered '
                       'retail combat data.'),
            'generator': 'build/make_jp_glance_castle.py',
        },
        'missions': {
            mid: {
                'name': (missions.get(mid) or {}).get('G4L0YIB2', ''),
                'difficulty': num((missions.get(mid) or {}).get('52KBR9qV')),
                'target_level': target_level(mid),
                'group_rows': len(actors_by_mission[mid]),
                'actors': sorted({row['xqartN26'] for row in actors_by_mission[mid]}, key=int),
            }
            for mid in MISSIONS
        },
        'monsters': [monster_rows[pid] for pid in sorted(monster_rows, key=int)],
        'parts': [part_rows[pid] for pid in sorted(part_rows, key=int)],
        'actors': {pid: provenance[pid] for pid in sorted(provenance, key=int)},
    }
    return doc


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument('--check', action='store_true',
                    help='recompute and compare with the committed JSON; write nothing')
    args = ap.parse_args(argv)
    doc = collect()
    text = json.dumps(doc, ensure_ascii=False, indent=1) + '\n'
    if args.check:
        with open(OUT, encoding='utf8') as fh:
            current = fh.read()
        if current != text:
            print('MISMATCH: %s is stale; rerun without --check' % os.path.relpath(OUT, ROOT))
            return 1
        print('OK: %s matches the generator' % os.path.relpath(OUT, ROOT))
        return 0
    with open(OUT, 'w', encoding='utf8', newline='\n') as fh:
        fh.write(text)
    print('wrote %s: %d monsters, %d parts, %d actors' % (
        os.path.relpath(OUT, ROOT), len(doc['monsters']), len(doc['parts']), len(doc['actors'])))
    for pid, info in doc['actors'].items():
        print('  %s %s race=%s lv=%s %s HP=%s (%d source rows)' % (
            pid, info['name'], info['race'], info['level'], info['tier'],
            next(row['fh31sk7B'] for row in doc['parts'] if row['xqartN26'] == pid),
            info['calibration']['source_rows']))
    return 0


if __name__ == '__main__':
    sys.exit(main())
