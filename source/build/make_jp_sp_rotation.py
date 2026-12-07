"""Build build/engine_overlay/jp_sp_rotation.json: the JP home-quest groups that may rotate.

The JP home quest (SP challenge) screen can only make progress on a challenge row whose condition code the
engine actually scores. Of the 768 groups in F_SP_CHALLENGE_MST this project serves 12 permanently (jp_compat
GROUPS), and this generator reproduces the 2026-11-20 classification of the remaining 756:

  * every row's condition code comes from `Pzn5h0Ga` (`code:param`), and only SUPPORTED codes can progress;
  * a mission/area target (codes 15/42/69/70/76/77/79/83-87) must name a mission that exists in
    F_MISSION_MST and whose area is either already served by jp_event_groups.json's `areas` (Vortex/event
    gates) or is a world-map/story area (F_AREA_MST world != 21). World 21 is 次元の狭間 (the event instance
    space); an area there that the gate menu does not serve cannot be entered offline;
  * a row is PLAYABLE when its code is supported, its mission targets exist, and every target area is served;
  * the band rules below then sort a group into permanent / rotation / exclude.

Only the ROTATION set is written here. jp_compat reads `rotation_groups`, `window_days` and `window_groups`
and opens `window_groups` of them per local `window_days`-day window (deterministic, adjacent windows
disjoint). Permanent groups are decided in jp_compat.GROUPS (by hand, with their Korean tab names), and
3011-3031 are deliberately left out (the other daily-task set of 3001-3007's family, so serving both would
duplicate a daily quest).

Evidence: docs/STATUS.md task 2026-11-20 and the classification write-up (sp_groups.md in that session's
scratchpad). `--check` regenerates the classification in memory and fails when the JSON on disk differs, so
a master refresh or a code-table change cannot silently leave the rotation list stale.

Usage: python -I -X utf8 build/make_jp_sp_rotation.py [--check] [--out PATH] [--masters DIR]
"""
import argparse
import collections
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DEFAULT_MASTERS = ROOT / 'build/out/jp_offline/engine/static/mst_decoded'
DEFAULT_EVENT_GROUPS = ROOT / 'build/engine_overlay/jp_event_groups.json'
DEFAULT_OUT = ROOT / 'build/engine_overlay/jp_sp_rotation.json'

WINDOW_DAYS = 3
WINDOW_GROUPS = 5
# Stable seed for the deterministic order. Changing it re-deals every window, so treat it as fixed.
SEED = 20261120

# Groups jp_compat serves permanently (GROUPS before the 2026-11-20 additions). They are never rotation
# candidates: 5572 is the 5xxx exception (the 레인&라스웰 蒼珠 mission), the rest are 1xxx/3xxx.
SERVED_GROUPS = frozenset(
    ['1001', '1101', '1201', '4001',
     '1502', '5247', '5269', '5289', '5382', '5412', '5479',
     '6001', '6007', '6008', '6009', '6010']
    + [str(3000 + i) for i in range(1, 8)] + ['5572'])

# Condition codes with a live progress path in the engine. Each entry is (meaning, evidence). The set is the
# 2026-11-20 classification's table; the evidence column names where the score/read path lives in
# ffbe_offline_modfix/upstream/source/server (the same tree the app ships).
SUPPORTED = {
    '1':  ('각성(섬광)', 'exvius_actions_shops.py:1069'),
    '2':  ('아레나 전투 횟수', 'ffbe_player.py:3160 ARENA_BATTLE_CNT; exvius_arena.py:289'),
    '3':  ('아레나 승리 수', 'ffbe_player.py:3161 ARENA_WIN_CNT; exvius_arena.py:289'),
    '5':  ('소환(가챠)', 'ffbe_gacha.py:794'),
    '6':  ('프렌드 선물', 'ffbe_config.py:1306; exvius_actions_shops.py:1363'),
    '7':  ('크래프트', 'ffbe_player.py:3165-3166; exvius_actions_shops.py:1178'),
    '8':  ('콜로세움 전투', 'ffbe_player.py:3160 CLSM_BATTLE_CNT; exvius_colosseum.py:192'),
    '11': ('무기 장착', 'ffbe_config.py:1286; ffbe_player.py:1497-1503'),
    '12': ('방어구 장착', 'ffbe_config.py:1286; ffbe_player.py:1497-1503'),
    '13': ('어빌리티(마테리아) 장착', 'exvius_actions.py:174'),
    '14': ('프렌드 신청', 'exvius_actions_arena.py:374'),
    '15': ('미션 클리어(인자=미션id/*/@목록)', 'ffbe_player.py:1409,1301'),
    '17': ('프렌드 동행', 'ffbe_player.py:1426'),
    '20': ('속성 사용 횟수', 'ffbe_player.py:1436'),
    '23': ('LB 사용', 'ffbe_player.py:1434'),
    '24': ('체인', 'ffbe_player.py:1441-1452'),
    '25': ('엘리멘트 체인', 'ffbe_player.py:1441-1452'),
    '26': ('마법 사용', 'ffbe_player.py:1434'),
    '27': ('환수 소환', 'ffbe_player.py:1434'),
    '28': ('유닛 각성', 'ffbe_player.py:3161 TOTAL_UNIT_CLASS_UP; exvius_actions.py:115'),
    '29': ('유닛 강화(합성)', 'ffbe_player.py:3161 TOTAL_UNIT_MIX; ffbe_player.py:714'),
    '31': ('유닛 합성 어피니티', 'ffbe_player.py:717'),
    '36': ('액세서리 장착', 'ffbe_config.py:1286; ffbe_player.py:1497-1503'),
    '38': ('★7 각성', 'ffbe_player.py:3161 TOTAL_UNIT_RARE7_CLASS_UP; exvius_actions.py:115'),
    '39': ('1턴 데미지', 'ffbe_player.py:1438'),
    '40': ('누적 데미지', 'ffbe_player.py:1438'),
    '41': ('누적 길', 'ffbe_player.py:3161 TOTAL_GIL_GET; player_state.py:2806'),
    '42': ('미션/에리어 클리어(인자=미션id)', 'ffbe_player.py:1410; 3169-3170'),
    '43': ('최대 파라미터', 'ffbe_player.py:1424'),
    '44': ('탐험 출발', 'exvius_actions_expedition.py:283'),
    '45': ('환수 강화', 'ffbe_player.py:609'),
    '46': ('환수 각성', 'ffbe_battle.py:1209'),
    '47': ('추억의 방', 'ffbe_player.py:1414'),
    '48': ('탐색', 'ffbe_player.py:1412'),
    '49': ('환수 장착', 'ffbe_player.py:407'),
    '50': ('누적 데미지(방식 50)', 'ffbe_player.py:1438'),
    '54': ('EX 각성', 'jp_compat.py:player_progress'),
    '55': ('NV 유닛 획득', 'ffbe_player.py:3161 TOTAL_NV_UNIT_GET_CNT; ffbe_gacha.py:795'),
    '60': ('NV 각성', 'jp_compat.py:player_progress'),
    '62': ('어빌리티 Lv(브레이브 어빌리티)', 'jp_compat.py:player_progress'),
    '63': ('유닛 Lv', 'jp_compat.py:player_progress'),
    '70': ('미션 클리어(편성)', 'ffbe_player.py:1453-1470'),
    '76': ('미션 클리어(턴)', 'ffbe_player.py:1453-1470'),
    '77': ('미션 클리어(지정 유닛)', 'ffbe_player.py:1453-1470'),
    '79': ('특정 미션 클리어', 'jp_compat.py:player_progress'),
}
# Codes deliberately NOT in SUPPORTED, because no progress path exists (13 kinds):
#   4 아레나 랭킹pt, 34 암흑 투기장 보스, 64 동행자 설정, 65 미션 그룹 N개 클리어 (measured: 557201-203 refuse quietly),
#   66 장비 +1, 69 미션 BATTLE 스테이지, 80 NV+ 각성, 81 누적 데미지, 83-87 ROAD TO GLORY 기믹.
# 900 (NV ex level) IS read by ffbe_player.player_progress (3167-3168) but no F_SP_CHALLENGE row used it in
# the 2026-11-20 classification, so it is left out here to reproduce the measured set exactly.

PERM_BANDS = {'1000s', '3000s', '6000s', '7000s', '9000s', '20000s'}
EVENT_WORDS = ('イベント', '降臨', 'レイド', 'コラボ', '討伐', '記念', 'キャンペーン', '期間限定')


def _load(name, masters):
    with open(masters / name, encoding='utf-8') as fh:
        return [json.loads(line) for line in fh if line.strip()]


def band(gid):
    n = int(gid)
    return '<1000' if n < 1000 else str(n // 1000 * 1000) + 's'


def _seal_areas():
    overlay_dir = str(ROOT / 'build/engine_overlay')
    if overlay_dir not in sys.path:
        sys.path.insert(0, overlay_dir)
    import jp_seal_room
    return {str(a) for a in jp_seal_room.SEAL_AREAS}


def classify(masters, event_groups):
    """{group: classification}, plus the per-group facts the classification used (for --check errors)."""
    rows = _load('F_SP_CHALLENGE_MST.ndjson', masters)
    missions = {r.get('qo3PECw6'): r for r in _load('F_MISSION_MST.ndjson', masters)}
    dungeons = {r.get('U9iHsau3'): r for r in _load('F_DUNGEON_MST.ndjson', masters)}
    areamst = {r.get('uv60hgDW'): r for r in _load('F_AREA_MST.ndjson', masters)}
    areas = set(event_groups['areas']) | _seal_areas()

    groups = collections.defaultdict(list)
    for r in rows:
        groups[str(r.get('zF6QIY2r'))].append(r)

    def area_class(aid):
        a = str(aid)
        if a in areas:
            return 'served'
        r = areamst.get(a)
        if r is None:
            return 'unknown'
        world = str(r.get('Esxe71j3') or '')
        return 'story' if world and world != '21' else 'absent'

    def title_quests(title):
        return [seg.split('」')[0] for seg in title.split('「')[1:] if seg.split('」')[0]]

    dungeon_by_name = collections.defaultdict(list)
    for d in dungeons.values():
        dungeon_by_name[str(d.get('G4L0YIB2'))].append(d)
    mission_by_name = collections.defaultdict(list)
    for mid, m in missions.items():
        mission_by_name[str(m.get('G4L0YIB2'))].append(mid)

    def row_info(r):
        spec = str(r.get('Pzn5h0Ga', ''))
        code, _, param = spec.partition(':')
        code = code.strip()
        mids, ares, unknown = set(), set(), []

        def add_mid(mid):
            m = missions.get(mid)
            if m is None:
                unknown.append(mid)
            elif m.get('uv60hgDW'):
                ares.add(str(m['uv60hgDW']))

        if code in ('15', '42'):
            for p in param.split('@'):
                p = p.strip()
                if p and p != '*' and p.isdigit():
                    mids.add(p)
                    add_mid(p)
        elif code in ('70', '76', '77'):
            p = param.split(':')[0].strip()
            if p and p != '*' and p.isdigit():
                mids.add(p)
                add_mid(p)
        elif code in ('69', '79', '83', '84', '85', '86', '87'):
            p = param.split(':')[0].strip()
            if p and p.isdigit() and p in missions:
                mids.add(p)
                add_mid(p)
        matched = []
        if not mids and code in ('15', '42', '69', '79', '83', '84', '85', '86', '87'):
            for qn in title_quests(str(r.get('G4L0YIB2', '')))[:1]:
                for d in dungeon_by_name.get(qn, []):
                    if d.get('uv60hgDW'):
                        ares.add(str(d['uv60hgDW']))
                        matched.append(qn)
                if qn not in matched:
                    for mid in mission_by_name.get(qn, []):
                        add_mid(mid)
                        matched.append(qn)
        return code, sorted(mids), sorted(ares), unknown

    out = {}
    for gid, grs in groups.items():
        if gid in SERVED_GROUPS:
            continue
        codes = collections.Counter()
        playable = 0
        bad = collections.Counter()
        group_areas = set()
        for r in grs:
            code, mids, ares, unknown = row_info(r)
            codes[code] += 1
            group_areas.update(ares)
            classes = [area_class(a) for a in ares]
            if code not in SUPPORTED:
                bad['unsupported'] += 1
            elif unknown:
                bad['target_unknown'] += 1
            elif any(c == 'absent' for c in classes):
                bad['area_absent'] += 1
            elif any(c == 'unknown' for c in classes):
                bad['area_unknown'] += 1
            else:
                playable += 1
        nrows = len(grs)
        title = str(grs[0].get('G4L0YIB2', ''))
        titles_all = ' | '.join(dict.fromkeys(str(x.get('G4L0YIB2', '')) for x in grs))
        _bd = band(gid)
        event_named = any(w in titles_all for w in EVENT_WORDS)
        if title.strip().startswith('テスト') or 'テスト用' in title:
            cls = 'exclude'
        elif _bd == '1000s' and event_named:
            cls = 'rotation_ok' if playable == nrows else 'exclude'
        elif playable == nrows:
            cls = 'permanent_candidate' if _bd in PERM_BANDS else 'rotation_ok'
        elif _bd in PERM_BANDS and playable * 2 >= nrows:
            cls = 'permanent_candidate'
        else:
            cls = 'exclude'
        out[gid] = {
            'classification': cls,
            'rows': nrows,
            'playable_rows': playable,
            'band': _bd,
            'unsupported_rows': bad['unsupported'],
            'target_unknown_rows': bad['target_unknown'],
            'area_absent_rows': bad['area_absent'],
            'area_unknown_rows': bad['area_unknown'],
            'codes': dict(sorted(codes.items(), key=lambda kv: int(kv[0]) if kv[0].isdigit() else 999)),
            'areas': sorted(group_areas),
        }
    return out


def build_document(masters, event_groups_path):
    event_groups = json.loads(event_groups_path.read_text(encoding='utf-8'))
    facts = classify(masters, event_groups)
    rotation = sorted((g for g, f in facts.items() if f['classification'] == 'rotation_ok'),
                      key=lambda x: int(x))
    bands = collections.Counter(facts[g]['band'] for g in rotation)
    return {
        'version': 1,
        'generated_by': 'build/make_jp_sp_rotation.py',
        'source': {'masters': 'build/out/jp_offline/engine/static/mst_decoded',
                   'event_groups': 'build/engine_overlay/jp_event_groups.json',
                   'classification': 'F_SP_CHALLENGE_MST + F_MISSION_MST + F_AREA_MST + jp_event_groups.areas + jp_seal_room.SEAL_AREAS'},
        'window_days': WINDOW_DAYS,
        'window_groups': WINDOW_GROUPS,
        'seed': SEED,
        'counts': {k: v for k, v in sorted(collections.Counter(
            f['classification'] for f in facts.values()).items())},
        'bands': {k: bands[k] for k in sorted(bands)},
        'rotation_rows': sum(facts[g]['rows'] for g in rotation),
        'rotation_groups': rotation,
    }, facts


def _reason_summary(facts):
    return collections.Counter(
        ('unsupported' if f['unsupported_rows'] else '')
        + ('+unknown' if f['target_unknown_rows'] else '')
        + ('+area_absent' if f['area_absent_rows'] else '')
        + ('+area_unknown' if f['area_unknown_rows'] else '')
        for f in facts.values() if f['classification'] == 'exclude')


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument('--check', action='store_true',
                    help='regenerate and fail if jp_sp_rotation.json differs')
    ap.add_argument('--masters', type=Path, default=DEFAULT_MASTERS)
    ap.add_argument('--event-groups', type=Path, default=DEFAULT_EVENT_GROUPS)
    ap.add_argument('--out', type=Path, default=DEFAULT_OUT)
    args = ap.parse_args(argv)
    if not (args.masters / 'F_SP_CHALLENGE_MST.ndjson').is_file():
        print('missing master: %s' % (args.masters / 'F_SP_CHALLENGE_MST.ndjson'), file=sys.stderr)
        return 2
    if not args.event_groups.is_file():
        print('missing event groups: %s' % args.event_groups, file=sys.stderr)
        return 2

    document, facts = build_document(args.masters, args.event_groups)
    text = json.dumps(document, ensure_ascii=False, indent=1) + '\n'
    rotation = document['rotation_groups']

    if args.check:
        if not args.out.is_file():
            print('MISSING %s' % args.out, file=sys.stderr)
            return 1
        current = json.loads(args.out.read_text(encoding='utf-8'))
        if current == document:
            print('OK %s (%d rotation groups, %d rows, bands %s)' % (
                args.out, len(rotation), document['rotation_rows'], document['bands']))
            return 0
        for key in sorted(set(current) | set(document)):
            if current.get(key) != document.get(key):
                if key == 'rotation_groups':
                    old = set(current.get(key) or [])
                    new = set(rotation)
                    print('rotation_groups differ: missing %s, extra %s' % (
                        sorted(new - old, key=int)[:20], sorted(old - new, key=int)[:20]), file=sys.stderr)
                else:
                    print('%s differs: json=%r generated=%r' % (key, current.get(key), document.get(key)),
                          file=sys.stderr)
        print('STALE %s -- rerun without --check' % args.out, file=sys.stderr)
        return 1

    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text(text, encoding='utf-8')
    print('wrote %s (%d bytes)' % (args.out, args.out.stat().st_size))
    print('classification: %s' % document['counts'])
    print('rotation: %d groups, %d rows, bands %s' % (
        len(rotation), document['rotation_rows'], document['bands']))
    print('exclude reasons: %s' % dict(_reason_summary(facts)))
    return 0


if __name__ == '__main__':
    sys.exit(main())
