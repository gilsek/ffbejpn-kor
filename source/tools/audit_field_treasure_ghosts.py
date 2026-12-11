import argparse
import collections
import json
import os
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'tools/vendor'))
from cricodecs import cpk

ap = argparse.ArgumentParser()
ap.add_argument('--cpk-dir', default=os.environ.get('FFBE_JP_CPK_DIR', 'D:/Downloads/ffbejpdata/ffbejpdata'))
ap.add_argument('--out-dir', default=str(ROOT / 'build/out/ghost_survey'))
ap.add_argument('--write', action='store_true')
ARGS = ap.parse_args()
OUT = Path(ARGS.out_dir)
OUT.mkdir(parents=True, exist_ok=True)
MST = ROOT / 'build/out/jp_offline/engine/static/mst_decoded'
CAT = ROOT / 'build/out/ios_engine_runtime/app/content/field_treasures.json'
VALID = ROOT / 'build/engine_overlay/jp_valid_ids.json'
FIX = ROOT / 'build/engine_overlay/jp_exploration_fix.json'
CPK_DIR = Path(ARGS.cpk_dir)
TREASURE_RE = re.compile(rb'[HM]\x00\x05(.{4})[\x00\x01]', re.S)
DRAGON_KING_MIDS = None


def nd(name):
    return [json.loads(l) for l in (MST / name).read_text(encoding='utf-8').splitlines() if l.strip()]


def stem_of(n):
    n = str(n or '').strip()
    return n[:-4] if n.endswith('.cpk') else n
rows = json.loads(CAT.read_text(encoding='utf-8'))['treasures']
cat = {str(r['id']): json.loads(json.dumps(r)) for r in rows}
kinds = {str(k): set(map(str, v)) for k, v in json.loads(VALID.read_text(encoding='utf-8'))['kinds'].items()}
pruned = []
for iid, row in list(cat.items()):
    rew = str(row.get('rewards') or row.get('reward') or '')
    if not rew:
        continue
    for e in rew.split(','):
        p = e.strip().split(':')
        if len(p) >= 2 and p[0] in kinds and p[1] not in kinds[p[0]]:
            pruned.append(iid)
            break
for iid in pruned:
    cat.pop(iid)

fix = json.loads(FIX.read_text(encoding='utf-8'))
fix_missions = {str(k): [str(x) for x in v] for k, v in (fix.get('mission_treasures') or {}).items()}
fix_stems = {str(k): [str(x) for x in v] for k, v in (fix.get('stem_treasures') or {}).items()}
stem_by_tid, mid_by_tid = {}, {}
for s, ts in fix_stems.items():
    for t in ts:
        stem_by_tid.setdefault(t, set()).add(s)
for m, ts in fix_missions.items():
    for t in ts:
        mid_by_tid.setdefault(t, set()).add(m)
for iid, row in cat.items():
    se = stem_by_tid.get(iid)
    if se:
        res = [str(x) for x in (row.get('resources') or [])]
        for s in sorted(se):
            if s not in res and s + '.cpk' not in res:
                res.append(s)
        row['resources'] = res
    me = mid_by_tid.get(iid)
    if me and (row.get('mission') or row.get('missions') or row.get('town') or row.get('towns')):
        old = row.pop('mission', None)
        ms = [str(x) for x in (row.get('missions') or [])]
        if old and str(old) not in ms:
            ms.append(str(old))
        for m in sorted(me):
            if m not in ms:
                ms.append(m)
        row['missions'] = ms

src = (ROOT / 'build/engine_overlay/jp_compat.py').read_text(encoding='utf-8')
m = re.search(r'_DRAGON_KING_MIDS\s*=\s*\((.*?)\)', src, re.S)
DK = set(re.findall(r"'(\d+)'", m.group(1))) if m else set()
dk_tids = frozenset(t for mid in DK for t in fix_missions.get(mid, ()))
DK_SET = DK


def belongs(row, loc, files):
    iid = str(row.get('id'))
    towns = [str(x) for x in (row.get('towns') or ([row['town']] if row.get('town') else []))]
    missions = [str(x) for x in (row.get('missions') or ([row['mission']] if row.get('mission') else []))]
    res = set(map(str, row.get('resources') or []))
    if loc in towns or loc in missions or (files & res):
        return True
    return len(loc) == 4 and len(iid) == 7 and iid.startswith(loc) and not towns and not missions and not res


def keep_for(loc, files):
    if loc in DK_SET:
        return set(dk_tids) & set(cat)
    keep = {iid for iid, row in cat.items() if belongs(row, loc, files)}
    if len(loc) in (7, 8):
        clen = len(loc) + 2
        own = {i for i in keep if len(i) == clen and i[:len(loc)] == loc}
        if own:
            keep = own
        else:
            keep = {i for i in keep
                    if not (len(i) in (9, 10) and i[:-2] != loc and i[:-2] in
                            [str(x) for x in (cat[i].get('missions') or
                             ([cat[i]['mission']] if cat[i].get('mission') else []))])}
    if loc in fix_missions:
        keep |= set(fix_missions[loc])
    return keep
res_map, res_mst = collections.defaultdict(set), collections.defaultdict(set)
for r in nd('F_RESOURCE_MAP_MST.ndjson'):
    if str(r.get('pJ56sAEo')).endswith('.cpk'):
        res_map[str(r['Nnb20keZ'])].add(stem_of(r['pJ56sAEo']))
for r in nd('F_RESOURCE_MST.ndjson'):
    if str(r.get('pJ56sAEo')).endswith('.cpk'):
        res_mst[str(r['9ZCEWn0z'])].add(stem_of(r['pJ56sAEo']))
map_evt = collections.defaultdict(list)
for r in nd('F_MAP_EVENT_MST.ndjson'):
    map_evt[str(r['6uIYE15X'])].append(r)
towns = {str(r['Gh92V3Tx']): r for r in nd('F_TOWN_MST.ndjson')}
missions = {str(r['qo3PECw6']): r for r in nd('F_MISSION_MST.ndjson')}


def loc_files(loc):
    out = set()
    if len(loc) == 4:
        for rid in str((towns.get(loc) or {}).get('q4f9IdMs') or '').split(','):
            out |= res_map.get(rid.strip(), set())
    else:
        mr = missions.get(loc) or {}
        for rid in str(mr.get('q4f9IdMs') or '').split(','):
            rid = rid.strip()
            out |= res_map.get(rid, set()) | res_mst.get(rid, set())
        keys = {k for k in (loc, str(mr.get('U9iHsau3') or '')) if k}
        for k in keys:
            for r in map_evt.get(k, []):
                for rid in str(r.get('q4f9IdMs') or '').split(','):
                    rid = rid.strip()
                    out |= res_map.get(rid, set()) | res_mst.get(rid, set())
    return out
_scan = {}


def scan(stem):
    if stem in _scan:
        return _scan[stem]
    p = CPK_DIR / f'{stem}.cpk'
    if not p.is_file():
        _scan[stem] = (set(), 'missing')
        return _scan[stem]
    try:
        c = cpk.Cpk.load_bytes(p.read_bytes(), encoding='cp932')
        bins = [i for i in c.file_infos() if i.filename == 'map.bin' or i.filename.endswith('_event.bin')]
        exact = f'{stem}_event.bin'
        has_exact = any(i.filename == exact for i in bins)
        ids = set()
        for i in bins:
            if has_exact and i.filename not in ('map.bin', exact):
                continue
            for mm in TREASURE_RE.finditer(c.file_bytes(i.toc_index)):
                ids.add(str(int.from_bytes(mm.group(1), 'big')))
        _scan[stem] = (ids, 'ok' if bins else 'nobin')
    except Exception as e:
        _scan[stem] = (set(), 'error:' + type(e).__name__)
    return _scan[stem]


_global = None


def global_ids():
    global _global
    if _global is None:
        _global = collections.defaultdict(set)
        names = sorted(p.stem for p in CPK_DIR.glob('*.cpk') if p.stem.isdigit() and len(p.stem) >= 9)
        for s in names:
            ids, _ = scan(s)
            for i in ids:
                if i in cat:
                    _global[i].add(s)
    return _global


def swinfo():
    d = {}
    for r in nd('F_SWITCH_MST.ndjson'):
        d[str(r['8vAYn3IX'])] = str(r['5opcUT9t'])
    return d


SW = swinfo()
locs = set(towns) | set(missions) | set(fix_missions)
for row in cat.values():
    for x in (row.get('towns') or ([row['town']] if row.get('town') else [])):
        locs.add(str(x))
    for x in (row.get('missions') or ([row['mission']] if row.get('mission') else [])):
        locs.add(str(x))
res_index = collections.defaultdict(set)
loc_report = {}
for loc in sorted(locs):
    files = loc_files(loc)
    keep = keep_for(loc, files) & set(cat)
    if not keep:
        continue
    stems = set(files)
    for i in keep:
        stems |= {stem_of(x) for x in (cat[i].get('resources') or [])}
    stems = {s for s in stems if s}
    found, bad = set(), []
    for s in sorted(stems):
        ids, st = scan(s)
        found |= ids
        if st != 'ok':
            bad.append(f'{s}:{st}')
    byk = collections.defaultdict(lambda: {'current': 0, 'real': 0, 'ghost': 0, 'unjudged': 0})
    ghosts, unj = [], []
    for iid in sorted(keep, key=int):
        row = cat[iid]
        sw = str(row.get('switch') or '')
        kind = SW.get(sw, '?')
        k = byk[kind]
        k['current'] += 1
        if iid in found:
            k['real'] += 1
            continue
        info = {'id': iid, 'switch': sw, 'kind': kind, 'rewards': row.get('rewards'),
                'database': row.get('database'), 'description': row.get('description')}
        if not stems or bad:
            info['reason'] = 'no_cpk_for_loc' if not stems else 'cpk_issue:' + ';'.join(bad)
            unj.append(info); k['unjudged'] += 1
            continue
        elsewhere = None
        g = global_ids().get(iid)
        if g:
            elsewhere = sorted(g)
        if elsewhere:
            info['reason'] = 'ref_in_other_cpk:' + ','.join(elsewhere[:5])
            unj.append(info); k['unjudged'] += 1
        else:
            ghosts.append(info); k['ghost'] += 1
    name = (towns.get(loc) or missions.get(loc) or {}).get('G4L0YIB2', '')
    loc_report[loc] = {'name': name, 'type': 'town' if len(loc) == 4 else 'mission',
                       'stems': sorted(stems), 'current_total': len(keep),
                       'by_kind': {k: dict(v) for k, v in sorted(byk.items())},
                       'ghosts': ghosts, 'unjudged': unj}

summary = {'locations': len(loc_report), 'ghost_total': 0, 'unjudged_total': 0, 'real_total': 0, 'current_total': 0,
           'ghost_by_kind': collections.Counter(), 'unjudged_by_kind': collections.Counter()}
for r in loc_report.values():
    for k, v in r['by_kind'].items():
        summary['ghost_total'] += v['ghost']; summary['unjudged_total'] += v['unjudged']
        summary['real_total'] += v['real']; summary['current_total'] += v['current']
        summary['ghost_by_kind'][k] += v['ghost']; summary['unjudged_by_kind'][k] += v['unjudged']
summary['ghost_by_kind'] = dict(summary['ghost_by_kind'])
summary['unjudged_by_kind'] = dict(summary['unjudged_by_kind'])
summary['pruned_catalogue_rows'] = len(pruned)
(OUT / 'ghost_survey.json').write_text(json.dumps({'summary': summary, 'locations': loc_report}, ensure_ascii=False, indent=1), encoding='utf-8')

L = ['# 유령 보물상자 전수 조사 (일판 map.bin 기준)', '', f"- 장소 {summary['locations']}곳, 현재 분모 {summary['current_total']}, 실물 {summary['real_total']}, 유령 {summary['ghost_total']}, 미판정 {summary['unjudged_total']}",
     f"- 유령 종류별: {summary['ghost_by_kind']}, 미판정 종류별: {summary['unjudged_by_kind']}", '',
     '## 유령이 있는 장소', '', '| loc | 이름 | 종류별 current/real/ghost/unj | 유령 (switch id:row:reward) |', '|---|---|---|---|']
for loc, r in sorted(loc_report.items(), key=lambda kv: -len(kv[1]['ghosts'])):
    if not r['ghosts']:
        continue
    bk = ' '.join(f"{k}:{v['current']}/{v['real']}/{v['ghost']}/{v['unjudged']}" for k, v in r['by_kind'].items())
    gs = '; '.join(f"{g['switch']}:{g['id']}:{g['rewards']}" for g in r['ghosts'])
    L.append(f"| {loc} | {r['name']} | {bk} | {gs} |")
L += ['', '## 미판정이 있는 장소', '', '| loc | 이름 | 수 | 사유(대표) |', '|---|---|---|---|']
for loc, r in sorted(loc_report.items(), key=lambda kv: -len(kv[1]['unjudged'])):
    if r['unjudged']:
        L.append(f"| {loc} | {r['name']} | {len(r['unjudged'])} | {r['unjudged'][0]['reason'][:90]} |")
(OUT / 'ghost_survey.md').write_text('\n'.join(L) + '\n', encoding='utf-8')
print(json.dumps(summary, ensure_ascii=False))

uniq = {}
for loc, r in loc_report.items():
    for g in r['ghosts']:
        uniq.setdefault(g['id'], dict(g, locs=[]))['locs'].append(loc)
(OUT / 'ghost_ids.json').write_text(json.dumps({'ghost_row_ids': sorted(uniq, key=int), 'rows': [uniq[k] for k in sorted(uniq, key=int)]}, ensure_ascii=False, indent=1), encoding='utf-8')
with open(OUT / 'ghost_survey.md', 'a', encoding='utf-8') as fh:
    fh.write('\n## 고유 유령 행 (%d개, 오버레이 제외 목록 후보)\n\n| 카탈로그 행 | 스위치 | 종류 | 보상 | 장소 |\n|---|---|---|---|---|\n' % len(uniq))
    for k in sorted(uniq, key=int):
        g = uniq[k]
        fh.write(f"| {k} | {g['switch']} | {g['kind']} | {g['rewards']} | {','.join(g['locs'])} |\n")

if ARGS.write:
    ids = sorted(uniq, key=int)
    (ROOT / 'build/engine_overlay/jp_field_treasure_ghosts.json').write_text(
        json.dumps({'ghost_row_ids': ids}, indent=1) + '\n', encoding='utf-8')
    print('wrote', len(ids), 'ghost rows')
