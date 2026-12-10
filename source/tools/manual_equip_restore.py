#!/usr/bin/env python3
"""v0.2.3 장비 슬롯 수동 복구 CLI.

앱 `관리 → 내보내기`가 만든 계정 번들(`format: exvius-kr-account-v1`,
`{format,label,campaign,sidecars}`)을 읽어, 사고로 `'0'`이 된 장비 슬롯을
운영자가 직접 채우고 다시 `가져오기`할 수 있는 번들을 만든다.

    inspect  번들 내용(유닛별 슬롯 표, 가방 밴드 보유, 복구 플래그)을 보여 준다
    restore  `--set UNIT:SLOT=EQUIPID`로 빈 슬롯을 채우고 3면(roster/파티 레지스터/
             덱)을 동기화한 뒤 가방 floor를 보정한다. `--grant`는 가방 수량 추가
    auto     번들 안의 격리 기록/복구 기록/파티 레지스터에서 사고 전 값을 찾아
             자동으로 채운다. 근거가 없으면 '0' 슬롯 목록만 알려 준다

정상 마스터(기본: 메인 저장소 `scratch/fix43/mst_normal`)에 없는 장비 id는
거부한다(앱이 서빙하지 못하는 id를 넣으면 로드가 거부된다). 이 도구는 번들
파일만 고치며 앱 상태·계정 슬롯·백업은 건드리지 않는다.
"""
from __future__ import annotations

import argparse
import json
import sys
from collections import Counter
from pathlib import Path

BUNDLE_FORMAT = 'exvius-kr-account-v1'
SLOTS = ('1', '2', '3', '4', '5', '6')
UNIT_KEY = '3HriTp6B'          # F_UNIT_MST id column
EQUIP_KEY = 'J1YX9kmM'         # F_EQUIP_ITEM_MST id column
NAME_KEY = 'G4L0YIB2'          # 두 마스터 공통 이름 열
MASTER_CANDIDATES = (
    'scratch/fix43/mst_normal',
    r'C:\Users\USER\Documents\Projects\exvius-offline-ko\scratch\fix43\mst_normal',
)

try:  # 같은 저장소의 복구 모듈: 슬롯 구조·밴드 범위·wire 파서를 그대로 쓴다
    sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'build' / 'engine_overlay'))
    import jp_equip_recover as recover  # noqa: E402
except Exception:  # noqa: BLE001 - 도구는 복구 모듈 없이도 돌아야 한다
    recover = None

FIELDS = tuple(getattr(recover, 'FIELDS', ('equipment', 'shift_equipment')))
BAND_MIN = int(getattr(recover, 'EQUIP_ID_MIN', 1_100_000_021))
BAND_MAX = int(getattr(recover, 'EQUIP_ID_MAX', 1_100_000_841))


def _prepare_stdout() -> None:
    for stream in (sys.stdout, sys.stderr):
        try:
            stream.reconfigure(encoding='utf-8', errors='replace')
        except (AttributeError, ValueError):
            pass


def _load_ndjson(path: Path, key: str) -> dict:
    rows = {}
    with path.open(encoding='utf-8') as fh:
        for line in fh:
            line = line.strip()
            if not line:
                continue
            try:
                row = json.loads(line)
            except ValueError:
                continue
            if isinstance(row, dict) and row.get(key) is not None:
                rows[str(row[key])] = row
    return rows


class Master:
    """현재 정상 데이터팩의 장비/유닛 마스터."""

    def __init__(self, root: Path):
        self.root = root
        equip_path = root / 'F_EQUIP_ITEM_MST.ndjson'
        unit_path = root / 'F_UNIT_MST.ndjson'
        if not equip_path.is_file():
            raise SystemExit(f'장비 마스터가 없습니다: {equip_path}')
        equip_rows = _load_ndjson(equip_path, EQUIP_KEY)
        unit_rows = _load_ndjson(unit_path, UNIT_KEY) if unit_path.is_file() else {}
        self.equips = {iid: str(row.get(NAME_KEY) or '') for iid, row in equip_rows.items()}
        self.units = {uid: str(row.get(NAME_KEY) or '') for uid, row in unit_rows.items()}
        self.band = [iid for iid in self.equips
                     if iid.isdigit() and BAND_MIN <= int(iid) <= BAND_MAX]

    def has_equip(self, iid: str) -> bool:
        return str(iid) in self.equips

    def equip_name(self, iid: str) -> str:
        return self.equips.get(str(iid)) or ''

    def unit_name(self, master_id: str) -> str:
        return self.units.get(str(master_id)) or ''


def _resolve_master_dir(explicit: str | None) -> Path:
    if explicit:
        return Path(explicit)
    root = Path(__file__).resolve().parents[1]
    for rel in MASTER_CANDIDATES:
        path = Path(rel)
        if not path.is_absolute():
            path = root / rel
        if (path / 'F_EQUIP_ITEM_MST.ndjson').is_file():
            return path
    raise SystemExit('정상 마스터를 찾지 못했습니다. --master-dir로 지정하세요.')


def load_bundle(path: Path):
    """(원본 루트 또는 None, campaign dict, 번들 여부)를 돌려준다."""
    raw = json.loads(path.read_text(encoding='utf-8'))
    if not isinstance(raw, dict):
        raise SystemExit('JSON 객체가 아닙니다.')
    if raw.get('format') == BUNDLE_FORMAT and isinstance(raw.get('campaign'), dict):
        campaign = raw['campaign']
        for key in ('identity', 'rank', 'currencies'):
            if key not in campaign:
                raise SystemExit(f'세이브 필수 항목이 없습니다: {key}')
        return raw, campaign, True
    if not all(key in raw for key in ('identity', 'rank', 'currencies')):
        raise SystemExit('계정 번들도 FFBE 세이브도 아닙니다(identity/rank/currencies 없음).')
    return None, raw, False


def write_output(src: Path, wrapper, campaign: dict, out: Path) -> None:
    if wrapper is not None:
        result = dict(wrapper)
        result['campaign'] = campaign
    else:
        result = campaign
    out.parent.mkdir(parents=True, exist_ok=True)
    tmp = out.with_name(out.name + '.tmp')
    tmp.write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding='utf-8')
    tmp.replace(out)


def iter_units(campaign: dict):
    for unit in campaign.get('roster') or []:
        if isinstance(unit, dict) and unit.get('instance_id') is not None:
            yield unit


def unit_master_id(unit: dict) -> str:
    return str(unit.get('master_id') or unit.get('unit_id') or '')


def slot_value(unit: dict, field: str, slot: str) -> str:
    eq = unit.get(field)
    if not isinstance(eq, dict):
        return ''
    return str(eq.get(slot) or '')


def _zero_slots(campaign: dict):
    """(unit, field, slot) where the roster value is empty/'0'."""
    for unit in iter_units(campaign):
        for field in FIELDS:
            eq = unit.get(field)
            if not isinstance(eq, dict):
                continue
            for slot in SLOTS:
                if str(eq.get(slot) or '') in ('', '0'):
                    yield unit, field, slot


def _face_entries(campaign: dict, uid: str):
    """(field, equipment dict, label) for every party face the game reads."""
    register = campaign.get('exvius_party_register')
    slots = (register or {}).get('slots') if isinstance(register, dict) else None
    for slot_key, rec in (slots or {}).items():
        loadout = (rec.get('loadouts') or {}).get(uid) if isinstance(rec, dict) else None
        if not isinstance(loadout, dict):
            continue
        for field in FIELDS:
            eq = loadout.get(field)
            if isinstance(eq, dict):
                yield field, eq, 'register:%s' % (slot_key,)
    party = campaign.get('party')
    if not isinstance(party, dict):
        return
    parties = [(party, 'party')] + [
        (sp, 'party:%s' % key) for key, sp in (party.get('special') or {}).items()
        if isinstance(sp, dict)]
    for p_obj, label in parties:
        for deck_key, deck in (p_obj.get('deck_equips') or {}).items():
            loadout = deck.get(uid) if isinstance(deck, dict) else None
            if not isinstance(loadout, dict):
                continue
            for field in FIELDS:
                eq = loadout.get(field)
                if isinstance(eq, dict):
                    yield field, eq, '%s:%s' % (label, deck_key)


def sync_faces(campaign: dict, uid: str, field: str, slot: str, iid: str,
               overwrite: bool = False) -> list[str]:
    touched = []
    for face_field, eq, label in _face_entries(campaign, uid):
        if face_field != field:
            continue
        if overwrite or str(eq.get(slot) or '') in ('', '0'):
            eq[slot] = iid
            touched.append(label)
    return touched


def _parse_wire(text) -> dict:
    if recover is not None:
        return recover._parse_wire(text)
    out: dict = {}
    for seg in str(text or '').split(';'):
        for entry in filter(None, seg.split(',')):
            uid, sep, raw = entry.partition(':')
            if not sep or not uid.isdigit() or not raw:
                continue
            for field, form in zip(FIELDS, raw.split('|')):
                for pair in filter(None, form.split('@')):
                    pos, sep2, item = pair.partition('-')
                    if not sep2 or not pos.isdigit() or not item.isdigit():
                        continue
                    out.setdefault(uid, {}).setdefault(field, {})[str(int(pos))] = item
    return out


def _bag_rows(campaign: dict) -> list:
    bag = (campaign.get('inventory') or {}).get('equipment')
    return bag if isinstance(bag, list) else []


def _bag_count(campaign: dict, iid: str) -> int:
    total = 0
    for row in _bag_rows(campaign):
        if isinstance(row, dict) and str(row.get('item_id')) == str(iid):
            total += int(row.get('count') or 0)
    return total


def _ensure_floor(campaign: dict, counts: dict) -> None:
    try:
        import jp_equip_grow  # noqa: PLC0415 - 공용 floor 규칙
        jp_equip_grow.ensure_equipment_floor(campaign, counts)
        return
    except Exception:  # noqa: BLE001 - 같은 규칙의 최소 구현으로 대체
        pass
    bag = campaign.setdefault('inventory', {}).setdefault('equipment', [])
    if not isinstance(bag, list):
        return
    for iid, n in counts.items():
        if int(n) <= 0:
            continue
        row = next((r for r in bag if isinstance(r, dict) and str(r.get('item_id')) == str(iid)), None)
        if row is not None:
            if int(row.get('count') or 0) < int(n):
                row['count'] = int(n)
        else:
            bag.append({'item_id': int(iid) if str(iid).isdigit() else iid, 'count': int(n)})


def _grant(campaign: dict, iid: str, count: int) -> None:
    bag = campaign.setdefault('inventory', {}).setdefault('equipment', [])
    row = next((r for r in bag if isinstance(r, dict) and str(r.get('item_id')) == str(iid)), None)
    if row is not None:
        row['count'] = int(row.get('count') or 0) + count
    else:
        bag.append({'item_id': int(iid), 'count': count})


def resolve_unit(campaign: dict, key: str, master: Master) -> dict:
    key = str(key).strip()
    for unit in iter_units(campaign):
        if str(unit.get('instance_id')) == key:
            return unit
    lowered = key.casefold()
    if lowered:
        exact = [u for u in iter_units(campaign)
                 if master.unit_name(unit_master_id(u)).casefold() == lowered]
        if len(exact) == 1:
            return exact[0]
        matched = exact or [u for u in iter_units(campaign)
                            if lowered in master.unit_name(unit_master_id(u)).casefold()]
    else:
        matched = []
    if len(matched) == 1:
        return matched[0]
    if not matched:
        raise SystemExit(f'유닛을 찾지 못했습니다: {key}')
    names = ', '.join('%s(%s)' % (master.unit_name(unit_master_id(u)) or '?', u.get('instance_id'))
                      for u in matched[:8])
    raise SystemExit(f'이름이 여러 유닛과 일치합니다: {key} -> {names}')


def fmt_unit(unit: dict, master: Master) -> str:
    name = master.unit_name(unit_master_id(unit)) or '?'
    return '%s  %s' % (unit.get('instance_id'), name)


def print_slots(unit: dict, master: Master, indent: str = '  ') -> None:
    for field in FIELDS:
        eq = unit.get(field)
        if not isinstance(eq, dict):
            if field == 'equipment':
                print(indent + '(장비 슬롯 없음)')
            continue
        parts = []
        zeros = 0
        for slot in SLOTS:
            raw = str(eq.get(slot) or '')
            if raw in ('', '0'):
                parts.append('%s=[0]' % slot)
                zeros += 1
            else:
                name = master.equip_name(raw)
                parts.append('%s=%s%s' % (slot, raw, '(%s)' % name if name else ''))
        tag = 'shift ' if field == 'shift_equipment' else ''
        print(indent + tag + ' '.join(parts) + ('   <- 빈 슬롯 %d' % zeros if zeros else ''))


def cmd_inspect(args) -> int:
    master = Master(_resolve_master_dir(args.master_dir))
    bundle_path = Path(args.bundle)
    wrapper, campaign, is_bundle = load_bundle(bundle_path)
    identity = campaign.get('identity') if isinstance(campaign.get('identity'), dict) else {}
    print(f'번들: {bundle_path}')
    print('  형식: %s   라벨: %s' % (
        wrapper.get('format') if is_bundle else 'raw campaign',
        (wrapper or {}).get('label') or ''))
    print('  계정: user_id=%s  handle_name=%s  유닛 %d' % (
        identity.get('user_id') or '?', identity.get('handle_name') or '?',
        sum(1 for _ in iter_units(campaign))))
    print('  마스터: %s (장비 %d행, 밴드 %d행, 유닛 %d행)' % (
        master.root, len(master.equips), len(master.band), len(master.units)))
    print()

    units = list(iter_units(campaign))
    zero_total = 0
    slot_total = 0
    for unit in units:
        for field in FIELDS:
            eq = unit.get(field)
            if not isinstance(eq, dict):
                continue
            for slot in SLOTS:
                slot_total += 1
                if str(eq.get(slot) or '') in ('', '0'):
                    zero_total += 1
    print(f'[슬롯] 유닛 {len(units)}  슬롯 {slot_total}  빈 슬롯 {zero_total}  ([0] = 사고로 빈 슬롯)')

    needle = (args.find or '').casefold()
    shown = 0
    for unit in units:
        line_head = fmt_unit(unit, master)
        if needle and needle not in line_head.casefold():
            continue
        if args.limit and shown >= args.limit:
            print('  ... (--limit %d, 나머지 생략)' % args.limit)
            break
        print('  ' + line_head)
        print_slots(unit, master, indent='    ')
        shown += 1
    if needle and not shown:
        print(f'  (이름/instance_id에 "{args.find}" 포함된 유닛 없음)')
    print()

    band_rows = []
    for row in _bag_rows(campaign):
        if not isinstance(row, dict):
            continue
        iid = str(row.get('item_id') or '')
        if iid.isdigit() and BAND_MIN <= int(iid) <= BAND_MAX:
            band_rows.append((iid, int(row.get('count') or 0)))
    band_rows.sort()
    print('[가방] 장비 %d행, 밴드(%d-%d) %d종 %d개' % (
        sum(1 for r in _bag_rows(campaign) if isinstance(r, dict)),
        BAND_MIN, BAND_MAX, len(band_rows), sum(n for _, n in band_rows)))
    for iid, count in band_rows:
        print('  %s x%d  %s' % (iid, count, master.equip_name(iid)))

    orphan = campaign.get('jp_orphan_equipment')
    recovery = campaign.get('jp_equip_recovery')
    print()
    print('[복구 기록] jp_orphan_equipment: %s' % (
        ('%d건' % len(orphan)) if isinstance(orphan, list) else '없음'))
    for rec in (orphan if isinstance(orphan, list) else [])[:20]:
        if isinstance(rec, dict):
            print('  격리 %s %s[%s] = %s (%s)' % (
                rec.get('unit'), rec.get('field'), rec.get('slot'), rec.get('id'),
                '/'.join(str(x) for x in (rec.get('path') or []))))
    if isinstance(orphan, list) and len(orphan) > 20:
        print('  ... %d건 더' % (len(orphan) - 20))
    if isinstance(recovery, dict):
        print('  jp_equip_recovery: ran_at=%s attempts=%s restored=%d' % (
            recovery.get('ran_at') or '-', recovery.get('attempts') or 0,
            len(recovery.get('restored') or [])))
        for rec in (recovery.get('restored') or [])[:20]:
            if isinstance(rec, dict):
                print('  복구 %s %s[%s] = %s' % (
                    rec.get('unit'), rec.get('field'), rec.get('slot'), rec.get('id')))
    else:
        print('  jp_equip_recovery: 없음')
    return 0


def _parse_sets(specs) -> list[tuple[str, str, str]]:
    parsed = []
    for spec in specs or []:
        left, sep, iid = str(spec).partition('=')
        unit, sep2, slot = left.rpartition(':')
        if not sep or not sep2 or not unit.strip() or slot.strip() not in SLOTS or not iid.strip().isdigit():
            raise SystemExit('--set 형식은 UNIT:SLOT=EQUIPID 입니다: %s' % spec)
        parsed.append((unit.strip(), slot.strip(), iid.strip()))
    return parsed


def _parse_grants(specs) -> list[tuple[str, int]]:
    parsed = []
    for spec in specs or []:
        iid, sep, count = str(spec).partition(':')
        if not iid.strip().isdigit():
            raise SystemExit('--grant 형식은 EQUIPID[:N] 입니다: %s' % spec)
        try:
            n = int(count) if sep else 1
        except ValueError:
            raise SystemExit('--grant 수량이 숫자가 아닙니다: %s' % spec) from None
        if n <= 0:
            raise SystemExit('--grant 수량은 1 이상이어야 합니다: %s' % spec)
        parsed.append((iid.strip(), n))
    return parsed


def _validate_id(iid: str, master: Master, label: str) -> None:
    if not master.has_equip(iid):
        raise SystemExit('%s %s: 정상 마스터에 없는 장비 id입니다(거부).' % (label, iid))


def cmd_restore(args) -> int:
    master = Master(_resolve_master_dir(args.master_dir))
    src = Path(args.bundle)
    wrapper, campaign, _ = load_bundle(src)
    try:
        sets = _parse_sets(args.set)
        grants = _parse_grants(args.grant)
    except SystemExit as err:
        print(str(err), file=sys.stderr)
        return 2
    if not sets and not grants:
        print('--set 또는 --grant 중 하나는 필요합니다.', file=sys.stderr)
        return 2
    for _unit, _slot, iid in sets:
        if not master.has_equip(iid):
            print('거부: 정상 마스터에 없는 장비 id %s' % iid, file=sys.stderr)
            return 2
    for iid, _n in grants:
        if not master.has_equip(iid):
            print('거부: 정상 마스터에 없는 장비 id %s' % iid, file=sys.stderr)
            return 2

    changes, skipped = [], []
    for key, slot, iid in sets:
        unit = resolve_unit(campaign, key, master)
        uid = str(unit.get('instance_id'))
        eq = unit.get('equipment')
        if not isinstance(eq, dict):
            skipped.append('%s(%s) equipment 슬롯이 없습니다' % (uid, master.unit_name(unit_master_id(unit))))
            continue
        current = str(eq.get(slot) or '')
        if current not in ('', '0') and not args.force:
            skipped.append('%s %s slot %s 는 이미 %s 입니다 (--force로 덮기)' % (
                uid, master.unit_name(unit_master_id(unit)), slot, current))
            continue
        eq[slot] = iid
        faces = sync_faces(campaign, uid, 'equipment', slot, iid, overwrite=args.force)
        changes.append({'unit': uid, 'name': master.unit_name(unit_master_id(unit)),
                        'field': 'equipment', 'slot': slot, 'id': iid, 'faces': faces,
                        'old': current})

    if changes:
        _ensure_floor(campaign, dict(Counter(rec['id'] for rec in changes)))
    for iid, n in grants:
        _grant(campaign, iid, n)

    problems = []
    for rec in changes:
        unit = next((u for u in iter_units(campaign) if str(u.get('instance_id')) == rec['unit']), None)
        if unit is None or str((unit.get('equipment') or {}).get(rec['slot']) or '') != rec['id']:
            problems.append('슬롯 미기록 %s[%s]' % (rec['unit'], rec['slot']))
    for iid, n in grants:
        if _bag_count(campaign, iid) < n:
            problems.append('가방 수량 부족 %s' % iid)
    if problems:
        print('검증 실패, 파일을 쓰지 않았습니다: ' + ', '.join(problems), file=sys.stderr)
        return 1

    out = Path(args.out) if args.out else src.with_name(src.stem + '.restored.json')
    write_output(src, wrapper, campaign, out)

    print('[restore] %s -> %s' % (src, out))
    for rec in changes:
        print('  OK %s %s slot %s <- %s %s%s' % (
            rec['unit'], rec['name'] or '?', rec['slot'], rec['id'],
            master.equip_name(rec['id']),
            '  (3면: %s)' % ', '.join(rec['faces']) if rec['faces'] else '  (동기화할 파티 면 없음)'))
    for iid, n in grants:
        print('  OK 가방 %s +%d -> x%d  %s' % (iid, n, _bag_count(campaign, iid), master.equip_name(iid)))
    for line in skipped:
        print('  건너뜀: ' + line)
    print('  변경 %d슬롯, 가방 추가 %d종' % (len(changes), len(grants)))
    if not changes and not grants:
        print('  실제 변경 없음(파일은 동일 내용으로 저장).')
    return 0


def _auto_candidates(campaign: dict):
    """(source, unit_dict, field, slot, iid) from evidence the bundle still carries."""
    out = []
    orphan = campaign.get('jp_orphan_equipment')
    for rec in orphan if isinstance(orphan, list) else []:
        if not isinstance(rec, dict):
            continue
        iid = str(rec.get('id') or '')
        if iid and iid != '0' and rec.get('unit') and rec.get('field') in FIELDS:
            out.append(('orphan', str(rec['unit']), str(rec['field']), str(rec.get('slot') or ''), iid))
    recovery = campaign.get('jp_equip_recovery')
    restored = (recovery.get('restored') or []) if isinstance(recovery, dict) else []
    for rec in restored:
        if not isinstance(rec, dict):
            continue
        iid = str(rec.get('id') or '')
        if iid and iid != '0' and rec.get('unit') and rec.get('field') in FIELDS:
            out.append(('recovery', str(rec['unit']), str(rec['field']), str(rec.get('slot') or ''), iid))
    register = campaign.get('exvius_party_register')
    wire_key = getattr(recover, 'UNIT_EQUIP_WIRE', '93Y6evuT')
    for slot_rec in ((register or {}).get('slots') or {}).values() if isinstance(register, dict) else []:
        wire = slot_rec.get(wire_key) if isinstance(slot_rec, dict) else None
        for uid, fields in _parse_wire(wire).items():
            for field, values in fields.items():
                if field in FIELDS:
                    for slot, iid in values.items():
                        if iid and iid != '0':
                            out.append(('register_wire', uid, field, slot, str(iid)))
    return out


def cmd_auto(args) -> int:
    master = Master(_resolve_master_dir(args.master_dir))
    src = Path(args.bundle)
    wrapper, campaign, _ = load_bundle(src)
    units = {str(u.get('instance_id')): u for u in iter_units(campaign)}

    candidates = _auto_candidates(campaign)
    # 파티 면(레지스터/덱)에 남은 값도 근거로 쓴다: 로스터만 '0'인 경우가 흔하다.
    for uid in units:
        for field, eq, _label in _face_entries(campaign, uid):
            for slot, iid in eq.items():
                if str(iid) not in ('', '0') and str(slot) in SLOTS:
                    candidates.append(('party_face', uid, field, str(slot), str(iid)))

    empty = {(str(u.get('instance_id')), field, slot) for u, field, slot in _zero_slots(campaign)}
    applied, rejected = [], []
    seen = set()
    for source, uid, field, slot, iid in candidates:
        key = (uid, field, slot)
        if key in seen or key not in empty or uid not in units:
            continue
        if not master.has_equip(iid):
            rejected.append((source, uid, field, slot, iid))
            continue
        unit = units[uid]
        eq = unit.get(field)
        if not isinstance(eq, dict):
            continue
        seen.add(key)
        eq[slot] = iid
        faces = sync_faces(campaign, uid, field, slot, iid)
        applied.append({'unit': uid, 'name': master.unit_name(unit_master_id(unit)),
                        'field': field, 'slot': slot, 'id': iid, 'source': source, 'faces': faces})

    if applied:
        _ensure_floor(campaign, dict(Counter(rec['id'] for rec in applied)))
        problems = []
        for rec in applied:
            unit = units[rec['unit']]
            if str((unit.get(rec['field']) or {}).get(rec['slot']) or '') != rec['id']:
                problems.append('%s[%s]' % (rec['unit'], rec['slot']))
        if problems:
            print('검증 실패, 파일을 쓰지 않았습니다: ' + ', '.join(problems), file=sys.stderr)
            return 1
        out = Path(args.out) if args.out else src.with_name(src.stem + '.restored.json')
        write_output(src, wrapper, campaign, out)
        print('[auto] %s -> %s' % (src, out))
        for rec in applied:
            print('  OK %s %s %s[%s] <- %s %s  (%s)' % (
                rec['unit'], rec['name'] or '?', rec['field'], rec['slot'], rec['id'],
                master.equip_name(rec['id']), rec['source']))
        print('  자동 복구 %d슬롯, 남은 빈 슬롯 %d' % (
            len(applied), sum(1 for _ in _zero_slots(campaign))))
        return 0

    remaining = list(_zero_slots(campaign))
    needle = (args.find or '').casefold()
    print('[auto] 자동으로 채울 사고 전 사본/격리 기록을 찾지 못했습니다. 수동 지정 필요.')
    if rejected:
        print('  마스터에 없어 거부한 근거 %d건(예: %s)' % (len(rejected), rejected[0][4]))
    print('  빈 슬롯 %d개%s:' % (len(remaining), f' 중 "{args.find}" 일치' if needle else ''))
    shown = 0
    for unit, field, slot in remaining:
        head = fmt_unit(unit, master)
        if needle and needle not in head.casefold():
            continue
        if args.limit and shown >= args.limit:
            print('  ... (--limit %d)' % args.limit)
            break
        print('  %s %s[%s]=0' % (head, field, slot))
        shown += 1
    if shown:
        unit, field, slot = next((u, f, s) for u, f, s in remaining
                                 if not needle or needle in fmt_unit(u, master).casefold())
        print('  예) --set %s:%s=EQUIPID' % (unit.get('instance_id'), slot))
    return 2


def main(argv=None) -> int:
    _prepare_stdout()
    parser = argparse.ArgumentParser(
        prog='manual_equip_restore.py',
        description='v0.2.3으로 0이 된 장비 슬롯을 계정 번들에서 수동 복구한다.')
    sub = parser.add_subparsers(dest='cmd', required=True)

    def common(p):
        p.add_argument('--master-dir', help='정상 마스터 폴더(F_EQUIP_ITEM_MST.ndjson)')

    p_inspect = sub.add_parser('inspect', help='번들 내용과 빈 슬롯을 표로 본다')
    p_inspect.add_argument('bundle')
    p_inspect.add_argument('--find', help='유닛 이름/instance_id 부분 일치 검색')
    p_inspect.add_argument('--limit', type=int, default=0, help='표시할 유닛 수 제한(0=전부)')
    common(p_inspect)
    p_inspect.set_defaults(func=cmd_inspect)

    p_restore = sub.add_parser('restore', help='지정한 빈 슬롯을 채워 새 번들을 만든다')
    p_restore.add_argument('bundle')
    p_restore.add_argument('--set', action='append', default=[],
                           metavar='UNIT:SLOT=EQUIPID',
                           help='채울 슬롯(UNIT은 instance_id 또는 유닛 이름), 반복 가능')
    p_restore.add_argument('--grant', action='append', default=[], metavar='EQUIPID[:N]',
                           help='가방에 장비 수량 추가, 반복 가능')
    p_restore.add_argument('--force', action='store_true', help='이미 값이 있는 슬롯도 덮어쓴다')
    p_restore.add_argument('-o', '--out', help='출력 번들 경로')
    common(p_restore)
    p_restore.set_defaults(func=cmd_restore)

    p_auto = sub.add_parser('auto', help='번들 안 근거로 자동 복구를 시도한다')
    p_auto.add_argument('bundle')
    p_auto.add_argument('-o', '--out', help='출력 번들 경로')
    p_auto.add_argument('--find', help='남은 빈 슬롯 목록을 이름으로 좁힌다')
    p_auto.add_argument('--limit', type=int, default=40, help='빈 슬롯 목록 표시 수(0=전부)')
    common(p_auto)
    p_auto.set_defaults(func=cmd_auto)

    args = parser.parse_args(argv)
    return args.func(args)


if __name__ == '__main__':
    raise SystemExit(main())
