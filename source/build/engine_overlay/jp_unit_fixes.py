
import copy
SACRIFICE_REQUEST = '7tWdn9zH'
NV_SACRIFICE_REQUEST = 'x94MnujU'
SWITCH_REQUEST = 'mRPo5n2j'
EQUIP_REQUEST = 'pB3st6Tg'
PARTY_EDIT_REQUEST = 'TS5Dx9aZ'

DECK_TAGS = ('5Eb0Rig6', 'fqTUI1z6', 'GV7Ej6n0', 'zeucwm6H', 'm9n5WfZC', 'UC91b2Vj')
EQUIP_TAGS = ('TJ9eL80N', 'DW7uH6Mn', 'VE7KZ8CY', 'wc8vSHPS', '2Vpt4r6j', 'IqkX0gV1')
FAVORITE_EQUIP_FULL_TAG = '6Zt0dqzu'
FAVORITE_EQUIP_UPDATE_TAG = '6tF80IJz'
FAVORITE_EQUIPS_KEY = 'favorite_equips'
BEAST_DECK_TAGS = ('49rQB3fP', 'REbh19u0', 'qVX5Lab8', 'g8ZuTVvQ', 'XHDGT97W', 'Bin1S0Wc')
SAC_TAG = '6kvFj2Kw'
NV_SAC_TAG = '4Ncra9DF'

SAC_UNIT = 'og2GHy49'
SAC_EXE = 'ijEey5f7'
SAC_SHINE_ITEM = 'tL6G9egd'
SAC_ITEMS = '1swM3H4T'
SAC_MOOGLE = 'T85HmdKB'

SM_KEY = 'woghJa61'
SM_MIN_RARITY = 'jBVop84T'
SM_SHINE = 'tL6G9egd'
SM_PIECES = '1swM3H4T'
SM_PIECES_OTHER = 'q1PJQ3eE'

UM_ID = '3HriTp6B'
UM_SERIES = 'woghJa61'
UM_RARITY = '9fW0TePj'
UM_NV_TYPE = '5Mgpv8hJ'
UM_NV_SUBLIMATION = 'k9GFaWm1'
UM_NV_LIMIT_BREAK_FLAG = 'AfzP5D0K'
UM_NV_EX_LV = 'f8vk4JrD'
UM_TMR = '9mu4boy7'
UM_SELL = 'u18nfD7p'
UM_NV_SERIES = 'JPW8Vs40'
NV_TYPES = ('1', '2')
SPECIAL_PARTY_KINDS = ('7', '8', '11')
PEARL_PURE = 293000100
PEARL_NVA = 293000200
FAV_INFO_TAG = 'F2pYJGt5'
FAV_UNIT_KEY = 'og2GHy49'
UNIT_COMMIT_KEY = '9Tbns0eI'

UNIQUE_CROWN_KEY = 'Ew8e6BAc'
UNIVERSAL_CROWN_ID = 235037700

EXE_SHINE = 0
EXE_PIECE = 1
SHINE_RARITIES = ('5', '6')

EX_TAG = '14vWb7kX'
EX_UNIT = 'og2GHy49'
EX_ELEMS = 'KCk8u0am'
EX_DISCOUNT = 'Knra4I19'
EX_LV_INFO = 'Qic38SuC'

STORAGE_REQUEST = '5ik69cuw'
STORAGE_TAG = 'JMxPV87y'
STORAGE_NUMBER = 'km9gKXJ5'
STORAGE_IDS = 'ng9xPNt8'

NAME_REQUEST = '1ghJ8WpG'
NAME_TAG = 'n0uA2hzR'
NAME_USER = '9Tbns0eI'
NAME_FIELD = 'G4L0YIB2'
NAME_NUMBER = 'QHFU1k43'
NAME_MAX = 40
STORAGE_NAMES_KEY = 'unit_storage_names'
UNIT_ADD_TAG = '8gSkPD6b'

EXBONUS_NOTICE_TAG = 'Sbwxyu75'
EXBONUS_UPDATE_REQ = 'HaJp14F6'
EXBONUS_UPDATE_NODE = 'N7LA1tUj'

TRUST_COIN_REQUEST = 'Vgi7j68T'
SUBLIMATION_SKILL_REQUEST = 's48Qzvhd'
UNIT_SUBLIMATION_REQUEST = 'a54L9CKY'
IMPORTANT_TAG = 'Md0N5abE'
IMPORTANT_ADD_TAG = 'y2BFGc4i'
TRUST_COIN_ITEM_ID = '300'
IMPORTANT_ID_KEY = '2dfixko3'

CLASS_UP_REQUEST = 'zf49XKg8'

ADD_LV_TAG = '4ixEZ1Pt'
ADD_LV_UPDATE_TAG = 'IJwN0yW3'
OVER_LV_ROLE_RAISE = 14
OVER_LV_ROLE_RESET = 15
EMPEROR_UNIT_ID = '902000405'
UNIQUE_EX_MATERIALS = frozenset({'902000605'})
OVER_LV_DEFAULT_MAX = 10
_OVER_LV_MAX = None
CLASS_UP_TAG = 'sWc7EH69'
CLASS_UP_ALL_KIGEN = 'p9Xj4Anc'
DEFAULT_ALL_KIGEN_ITEM_ID = '900000001'
SUPER_AFFINITY_REWARD_UNIT_ID = 904000105
SUPER_AFFINITY_REWARD_POINTS = 500
SUPER_AFFINITY_REWARD_KEY = 'sp:904000105'
_SHINE_IDS_CACHE = None
_ALL_KIGEN_ID_CACHE = None


def _all_kigen_item_id():
    global _ALL_KIGEN_ID_CACHE
    if _ALL_KIGEN_ID_CACHE is None:
        from player_state import _load_ndjson
        row = _load_ndjson('F_DEFINE_MST.ndjson', 'AK8Nn7ta').get('CLASS_UP_PRISM_ALL_ITEM_ID') or {}
        val = str(row.get('YjIUDJ97') or '').strip()
        _ALL_KIGEN_ID_CACHE = val if val.isdigit() else DEFAULT_ALL_KIGEN_ITEM_ID
    return _ALL_KIGEN_ID_CACHE


def _shine_item_ids():
    global _SHINE_IDS_CACHE
    if _SHINE_IDS_CACHE is None:
        from player_state import _load_ndjson
        all_kigen = _all_kigen_item_id()
        sac_rows = _load_ndjson('F_SACRIFICE_MST.ndjson', SM_KEY)
        shines = {
            str(r.get(SM_SHINE)).strip()
            for r in sac_rows.values()
            if str(r.get(SM_SHINE) or '').strip().isdigit() and str(r.get(SM_SHINE)).strip() != '0'
        }
        item_rows = _load_ndjson('F_ITEM_MST.ndjson', 'tL6G9egd')
        for iid, row in item_rows.items():
            sid = str(iid or '').strip()
            name = str(row.get('G4L0YIB2') or '')
            if sid.isdigit() and sid != all_kigen and (name.endswith('輝源') or name.endswith(' Prism')):
                shines.add(sid)
        shines.discard(all_kigen)
        _SHINE_IDS_CACHE = frozenset(shines)
    return _SHINE_IDS_CACHE


def _exbonus_series_of(master_id):
    import player_state as ps
    master = ps.unit_mst(master_id) or {}
    base_id = master.get(UM_NV_SERIES)
    base = ps.unit_mst(base_id) if base_id and str(base_id) != '0' else None
    series = str((base or master).get(UM_SERIES) or master.get(UM_SERIES) or '')
    return series if series.isdigit() and int(series) >= 1 else ''


def _num(value, default=None):
    text = str(value if value is not None else '')
    return int(text) if text.isascii() and text.isdigit() else default


def _pay_with_master_crowns(materials, gil, unit, units_table):
    import exvius_actions_shops as sh
    from ffbe_state import State

    master = units_table.get(str(unit['master_id'])) or {}
    unique_crown = _num(master.get(UNIQUE_CROWN_KEY))
    if not unique_crown or unique_crown == UNIVERSAL_CROWN_ID or State.player is None:
        return sh._pay(materials, gil)
    remaining_uniq = State.player.item_count(20, unique_crown)
    if remaining_uniq <= 0:
        return sh._pay(materials, gil)
    out = []
    for row in materials:
        if int(row['kind']) == 20 and str(row['id']) == str(UNIVERSAL_CROWN_ID) and remaining_uniq > 0:
            uniq_use = min(int(row['count']), remaining_uniq)
            remaining_uniq -= uniq_use
            if uniq_use > 0:
                out.append({'kind': 20, 'id': unique_crown, 'count': uniq_use})
            uni_use = int(row['count']) - uniq_use
            if uni_use > 0:
                out.append({'kind': 20, 'id': row['id'], 'count': uni_use})
        else:
            out.append(row)
    return sh._pay(out, gil)


def _csv_ids(raw):
    if not isinstance(raw, str):
        return []
    return [part.strip() for part in raw.split(',') if part.strip().isdigit()]


def _reward_rows(items_text):
    rows = []
    for entry in str(items_text or '').split(','):
        parts = [p.strip() for p in entry.split(':')]
        if len(parts) == 3 and all(p.isdigit() for p in parts) and int(parts[2]) > 0:
            rows.append({'kind': int(parts[0]), 'id': int(parts[1]), 'count': int(parts[2])})
    return rows


def _items_text(rows):
    return ','.join('%d:%d:%d' % (row['kind'], row['id'], row['count']) for row in rows)


def _is_nv(master):
    return str((master or {}).get(UM_NV_TYPE, '0')) in NV_TYPES


def _pure_nv(master):
    return _is_nv(master) and str((master or {}).get(UM_NV_SUBLIMATION, '0')) != '1'


def _request_tag(master, exe):
    return SAC_TAG if exe == EXE_SHINE or _pure_nv(master) else NV_SAC_TAG


def _plan(master, exe, rows):
    if not master:
        return None
    rarity = _num(master.get(UM_RARITY), 0)
    if exe == EXE_SHINE:
        row = rows.get(str(master.get(UM_SERIES)))
        if (row is None or _is_nv(master) or str(rarity) not in SHINE_RARITIES
                or rarity < _num(row.get(SM_MIN_RARITY), 0) or not _num(row.get(SM_SHINE), 0)):
            return None
        return [{'kind': 20, 'id': int(row[SM_SHINE]), 'count': 1}]
    if exe != EXE_PIECE:
        return None
    pure = _pure_nv(master)
    row = rows.get(str(master.get(UM_SERIES) if pure else master.get(UM_ID)))
    if row is None or rarity < _num(row.get(SM_MIN_RARITY), 0):
        return None
    return _reward_rows(row.get(SM_PIECES if pure else SM_PIECES_OTHER))


def _note(message):
    from ffbe_state import _note
    _note(message)


def vc_ids(text):
    ids = []
    for part in str(text or '').split('@'):
        if not part:
            continue
        segs = part.split('-')
        if len(segs) == 1:
            if segs[0] and segs[0] != '0':
                ids.append(segs[0])
        elif len(segs) == 2:
            if segs[1] and segs[1] != '0':
                ids.append(segs[1])
        else:
            for tok in segs[1:]:
                if tok and tok != '0':
                    ids.append(tok)
                    break
    return ids


def collapse_single_vc(card, *, empty_as_zero=False):
    if isinstance(card, str) and '|' in card:
        parts = [p.strip() for p in card.split('|') if p.strip()]
        return next((p for p in parts if vc_ids(p)), '0-0')
    if empty_as_zero and not card:
        return '0-0'
    return card


def format_equip_row(uid, loadout, did):
    equip = loadout.get('equipment') or {}
    has_shift = bool(
        loadout.get('shift_equipment')
        or loadout.get('shift_materia')
        or loadout.get('shift_vision_card')
    )
    slots = '@'.join(f"{slot}-{equip.get(str(slot), equip.get(slot, '0'))}" for slot in range(1, 7))
    if has_shift:
        shift = loadout.get('shift_equipment') or {}
        slots += '|' + '@'.join(f"{n}-{shift.get(str(n), shift.get(n, '0'))}" for n in range(1, 7))
    materia = loadout.get('materia') or []
    mat = '@'.join(f"{i + 1}-{m}" for i, m in enumerate(materia))
    if has_shift:
        mat += '|' + '@'.join(
            f"{n + 1}-{m}" for n, m in enumerate(loadout.get('shift_materia') or ['0'] * 4)
        )
    card = loadout.get('vision_card', '')
    if has_shift:
        card = (card or '0-0') + '|' + (loadout.get('shift_vision_card') or '0-0')
    row = {
        'og2GHy49': str(uid),
        'r21y0YzS': str(did),
        '93Y6evuT': slots,
        '80NUYFMJ': mat,
        'nQ1iAGf3': card,
    }
    if 'skin_id' in loadout:
        row['2c8nqLrM'] = str(loadout['skin_id'])
    return row


def format_favorite_equip_row(uid, loadout, did):
    row = format_equip_row(uid, loadout, did)
    row['nQ1iAGf3'] = collapse_single_vc(row.get('nQ1iAGf3'), empty_as_zero=True)
    return row


def _filter_vc_field(val, owned_vcs):
    text = str(val or '').strip()
    if not text:
        return ''
    kept = []
    for form in text.split('|'):
        form_s = form.strip()
        if not form_s:
            continue
        kept_parts = []
        for part in form_s.split('@'):
            part_s = part.strip()
            if not part_s:
                continue
            ids = vc_ids(part_s)
            if not ids or any(tok in owned_vcs for tok in ids):
                kept_parts.append(part_s)
        kept.append('@'.join(kept_parts) if kept_parts else '0-0')
    return '|'.join(kept) if any(vc_ids(p) for p in kept) else ''


def _filter_favorite_loadout(loadout, owned_equips, owned_materia, owned_vcs):
    out = dict(loadout)
    for field in ('equipment', 'shift_equipment'):
        eq = loadout.get(field)
        if isinstance(eq, dict):
            out[field] = {
                k: (v if str(v) in ('', '0') or str(v) in owned_equips else '0')
                for k, v in eq.items()
            }
    for field in ('materia', 'shift_materia'):
        mats = loadout.get(field)
        if isinstance(mats, list):
            out[field] = [
                (m if str(m) in ('', '0') or str(m) in owned_materia else '0')
                for m in mats
            ]
    for field in ('vision_card', 'shift_vision_card'):
        if field in loadout:
            out[field] = _filter_vc_field(loadout.get(field), owned_vcs)
    return out


def favorite_equip_rows(player):
    favs = player.data.get(FAVORITE_EQUIPS_KEY)
    if not isinstance(favs, dict) or not favs:
        return []
    roster_ids = {
        str(u['instance_id'])
        for u in (player.data.get('roster') or [])
        if isinstance(u, dict) and u.get('instance_id') is not None
    }
    owned_equips = {
        str(row['J1YX9kmM'])
        for row in (player.equip_item_rows() or [])
        if isinstance(row, dict) and row.get('J1YX9kmM') and int(row.get('Qy5EvcK1') or 0) > 0
    }
    owned_materia = {
        str(row['H5jBL0Vf'])
        for row in (player.materia_rows() or [])
        if isinstance(row, dict) and row.get('H5jBL0Vf') and int(row.get('Qy5EvcK1') or 0) > 0
    }
    owned_vcs = {
        uid
        for card in (player.data.get('vision_cards') or [])
        if isinstance(card, dict)
        for uid in (str(card.get('user_vc_id') or '').strip(), str(card.get('vc_id') or '').strip())
        if uid and uid != '0'
    }
    rows = []
    for uid, loadout in favs.items():
        uid_s = str(uid)
        if uid_s not in roster_ids or not isinstance(loadout, dict):
            continue
        filtered = _filter_favorite_loadout(loadout, owned_equips, owned_materia, owned_vcs)
        rows.append(format_favorite_equip_row(uid_s, filtered, uid_s))
    return rows


def _over_level_max():
    global _OVER_LV_MAX
    if _OVER_LV_MAX is not None:
        return _OVER_LV_MAX
    val = OVER_LV_DEFAULT_MAX
    try:
        from player_state import _load_ndjson
        rows = (_load_ndjson('F_DEFINE_MST.ndjson', None).get('__rows__') or [])
        found = []
        for r in rows:
            if not isinstance(r, dict):
                continue
            k = str(r.get('AK8Nn7ta') or r.get('key') or '')
            if k in ('LV_OVERLIMIT', 'LV_OVER_LIMIT_NV_PLUS'):
                v = str(r.get('YjIUDJ97') or r.get('value') or '').strip()
                if v.isdigit() and int(v) > 0:
                    found.append(int(v))
        if found:
            val = max(found)
    except Exception:
        pass
    _OVER_LV_MAX = val
    return val


def _unit_roles(master):
    roles = set()
    for part in str((master or {}).get('27GkYdEu') or '').split(','):
        part = part.strip()
        if part.isdigit():
            roles.add(int(part))
    return roles


def _over_level_kind(mat_master_ids, mst_fn):
    if not mat_master_ids:
        return None
    role_sets = [_unit_roles(mst_fn(mid)) for mid in mat_master_ids]
    if all(OVER_LV_ROLE_RAISE in rs for rs in role_sets):
        return 'raise'
    if all(OVER_LV_ROLE_RESET in rs for rs in role_sets):
        return 'reset'
    return None


def _add_lv_rows(player, extra_ids=()):
    if player is None:
        return []
    uid = str(((player.data.get('identity') or {}).get('user_id')) or '0')
    extras = {str(x) for x in extra_ids}
    rows = []
    for u in (player.data.get('roster') or ()):
        if not isinstance(u, dict):
            continue
        iid = str(u.get('instance_id') or '')
        ex_lv = int(u.get('limit_ex_lv') or 0)
        u_ex = int(u.get('unique_ex_lv') or 0)
        if ex_lv > 0 or u_ex > 0 or iid in extras:
            rows.append({
                'og2GHy49': iid,
                '9Tbns0eI': uid,
                'P8S2IV7C': str(ex_lv),
                '5jt38QPq': str(u_ex),
            })
    return rows


def _unit_lv_half(unit):
    from ffbe_battle import _lv_half
    from player_state import owned_unit_stats
    if unit is None:
        return _lv_half(1, 0, [0] * 6, 1, 0)
    half = _lv_half(int(unit.get('level') or 1), int(unit.get('exp') or 0),
                    owned_unit_stats(unit), int(unit.get('lb_level') or 1),
                    int(unit.get('lb_exp') or 0))
    ex_lv = int(unit.get('limit_ex_lv') or 0)
    if ex_lv:
        parts = half.split(':')
        if len(parts) > 1:
            parts[1] = str(ex_lv)
            half = ':'.join(parts)
    return half


_ENRICHED_SACRIFICE_TABLES = set()


def _enrich_sacrifice_rows(rows):
    if not isinstance(rows, dict) or id(rows) in _ENRICHED_SACRIFICE_TABLES:
        return rows
    from player_state import _load_ndjson

    ex_frag = {}
    for row in (_load_ndjson('F_NV_EX_CLASS_UP_MST.ndjson', None).get('__rows__') or []):
        nv_ser = str(row.get(UM_NV_SERIES) or '')
        if not nv_ser or nv_ser in ex_frag:
            continue
        for elem in str(row.get(EX_ELEMS) or '').split(','):
            parts = elem.split(':')
            if len(parts) >= 3 and parts[0] == '20' and parts[1].startswith('25'):
                ex_frag[nv_ser] = parts[1]
                break

    by_fam = {}
    for u in _load_ndjson('F_UNIT_MST.ndjson', UM_ID).values():
        by_fam.setdefault(str(u.get(UM_SERIES) or ''), []).append(u)

    patches = {}
    for fam_units in by_fam.values():
        if any(str(u.get(UM_TMR) or '') == '' and str(u.get(UM_SELL) or '0') == '0' for u in fam_units):
            continue
        nva_nv = [u for u in fam_units if _is_nv(u) and str(u.get(UM_NV_SUBLIMATION, '0')) == '1']
        pure_nv = [u for u in fam_units if _is_nv(u) and str(u.get(UM_NV_SUBLIMATION, '0')) != '1']
        if nva_nv:
            frag = next(
                (ex_frag[str(u.get(UM_NV_SERIES) or u[UM_ID])] for u in nva_nv
                 if str(u.get(UM_NV_SERIES) or u[UM_ID]) in ex_frag),
                None,
            )
            if frag:
                for u in fam_units:
                    uid = str(u[UM_ID])
                    rar = str(u.get(UM_RARITY) or '')
                    if rar in SHINE_RARITIES:
                        patches[uid] = (SM_PIECES_OTHER, '20:%s:25,20:%d:1' % (frag, PEARL_NVA))
                    elif rar == '7' and not _is_nv(u):
                        patches[uid] = (SM_PIECES_OTHER, '20:%s:50,20:%d:2' % (frag, PEARL_NVA))
                    elif rar == '7' and _is_nv(u):
                        patches[uid] = (SM_PIECES_OTHER, '20:%s:50,20:%d:4' % (frag, PEARL_NVA))
        for u in pure_nv:
            if str(u.get(UM_TMR) or '') == '':
                continue
            uid = str(u[UM_ID])
            frag = ex_frag.get(str(u.get(UM_NV_SERIES) or uid))
            if not frag:
                continue
            val = '20:%s:50,20:%d:1' % (frag, PEARL_PURE)
            for key in (str(u.get(UM_SERIES) or ''), uid):
                if key:
                    patches.setdefault(key, (SM_PIECES, val))

    for key, (col, val) in patches.items():
        row = rows.get(key)
        if row is not None and not row.get(SM_PIECES) and not row.get(SM_PIECES_OTHER):
            row[col] = val

    _ENRICHED_SACRIFICE_TABLES.add(id(rows))
    return rows


def _complete_story_decks(player):
    # The save checker projects a frozen copy and compares its deck IDs
    # with the original. Only pad pages for a playable party.
    if getattr(player, 'mode', None) == 'frozen':
        return
    # ReadyForMission builds ten pages for party type 1. A short imported
    # list leaves UnitPartyScrlObj without its five UI slots on missing pages.
    party = player.data.get('party')
    decks = party.get('decks') if isinstance(party, dict) else None
    if not isinstance(decks, list) or not 0 < len(decks) < 10:
        return
    have = {str(d.get('id')) for d in decks if isinstance(d, dict)}
    if (len(have) != len(decks) or str(party.get('active_deck')) not in have or
            not have.issubset({str(i) for i in range(10)})):
        return
    for i in range(10):
        if str(i) not in have:
            decks.append({'id': i, 'name': f'Party {i + 1}', 'members': []})
    decks.sort(key=lambda deck: int(deck['id']))
    player.dirty = True
    print('JP party: added %d empty story decks' % (10 - len(have)), flush=True)


def _scrub_special_parties(player):
    party = player.data.get('party') or {}
    special = party.get('special')
    if not isinstance(special, dict) or not special:
        return
    story_decks = party.get('decks') or []
    known = {str(u.get('instance_id')) for u in (player.data.get('roster') or [])}
    changed = False
    for kind in SPECIAL_PARTY_KINDS:
        entry = special.get(kind)
        if not isinstance(entry, dict):
            continue
        decks = entry.get('decks') or []
        if kind == '7' and not entry.get('user_edited'):
            for deck in decks:
                if deck.get('members'):
                    deck['members'] = []
                    changed = True
            if entry.get('beast_decks'):
                entry['beast_decks'] = {}
                changed = True
            continue
        if not entry.get('user_edited') and decks == story_decks:
            for deck in decks:
                if deck.get('members'):
                    deck['members'] = []
                    changed = True
            continue
        for deck in decks:
            members = deck.get('members') or []
            kept = [m for m in members if str(m.get('instance_id')) in known]
            if len(kept) != len(members):
                deck['members'] = kept
                changed = True
    if changed:
        player.dirty = True


_SUBLIMATION_JPW_CACHE: tuple[int, dict[str, list[tuple[str, str]]]] | None = None


def _unit_sublimation_family(master_id: str, units_table: dict) -> set[str]:
    global _SUBLIMATION_JPW_CACHE
    tid = id(units_table)
    if _SUBLIMATION_JPW_CACHE is None or _SUBLIMATION_JPW_CACHE[0] != tid:
        by_jpw: dict[str, list[tuple[str, str]]] = {}
        for uid, u in units_table.items():
            if not isinstance(u, dict):
                continue
            jpw = str(u.get(UM_NV_SERIES) or '')
            if jpw and jpw != '0':
                by_jpw.setdefault(jpw, []).append((str(uid), str(u.get(UM_SERIES) or '')))
        _SUBLIMATION_JPW_CACHE = (tid, by_jpw)
    by_jpw = _SUBLIMATION_JPW_CACHE[1]

    mid = str(master_id)
    seeds = {mid}
    master = units_table.get(mid)
    if isinstance(master, dict):
        w = str(master.get(UM_SERIES) or '')
        if w and w != '0':
            seeds.add(w)
    out = set(seeds)
    for s in seeds:
        for rel_id, rel_w in by_jpw.get(s, ()):
            out.add(rel_id)
            if rel_w and rel_w != '0':
                out.add(rel_w)
    return out


def install(server):
    import exvius_actions as ea
    import exvius_actions_shops as sh
    import ffbe_player as fp
    import ffbe_pipeline as pl
    from ffbe_state import State
    from player_state import unit_mst

    def sacrifice(spec, req, tag=SAC_TAG):
        player = State.player
        nodes = req.get(tag) if isinstance(req, dict) else None
        if player is None or player.mode == 'frozen' or not isinstance(nodes, list) or not nodes:
            return spec
        rows = _enrich_sacrifice_rows(ea._mst('F_SACRIFICE_MST.ndjson', SM_KEY))
        _scrub_special_parties(player)
        deployed = sh.deployed_unit_ids(player)
        ids, rewards, result = set(), [], []
        for node in nodes:
            iid = str(node.get(SAC_UNIT, '')) if isinstance(node, dict) else ''
            unit = player.roster_row(iid)
            exe = _num(node.get(SAC_EXE)) if isinstance(node, dict) else None
            master = unit_mst(unit['master_id']) if unit else None
            if (unit is None or iid in ids or iid in deployed or unit.get('favourite')
                    or exe not in (EXE_SHINE, EXE_PIECE)):
                return ea._refresh(spec)
            plan = _plan(master, exe, rows)
            if not plan or _request_tag(master, exe) != tag:
                return ea._refresh(spec)
            if any(not player._can_credit(reward) for reward in plan):
                return ea._refresh(spec)
            ids.add(iid)
            rewards.extend(plan)
            result.append({SAC_UNIT: iid, SAC_EXE: str(exe),
                           SAC_SHINE_ITEM: str(plan[0]['id']) if exe == EXE_SHINE else '0',
                           SAC_ITEMS: _items_text(plan),
                           SAC_MOOGLE: ''})
        if len(ids) >= len(player.data['roster']):
            return ea._refresh(spec)
        agg = {}
        for r in rewards:
            k = (r['kind'], r['id'])
            if k not in agg:
                agg[k] = dict(r)
            else:
                agg[k]['count'] += r['count']
        if any(not player._can_credit(r) for r in agg.values()):
            return ea._refresh(spec)
        before_data, before_dirty = copy.deepcopy(player.data), player.dirty
        try:
            _before_ids = {str(u.get('instance_id')) for u in player.data.get('roster') or []
                           if isinstance(u, dict)}
            player.drop_units(ids)
            granted = player._grant_items(rewards)
            if granted != rewards:
                raise RuntimeError('partial reward grant in unit-convert')
        except Exception as exc:  # noqa: BLE001
            player.data, player.dirty = before_data, before_dirty
            _note('unit-convert: rolled back after error (%s)' % exc)
            return ea._refresh(spec)
        out = ea._refresh(spec)
        out[tag] = result
        _note('unit-convert: granted rewards for %d unit(s) (exeType per unit)' % len(ids))
        try:
            _after_ids = {str(u.get('instance_id')) for u in player.data.get('roster') or []
                          if isinstance(u, dict)}
            if _before_ids - _after_ids:
                import jp_compat as _jc
                _rid = NV_SACRIFICE_REQUEST if tag == NV_SAC_TAG else SACRIFICE_REQUEST
                _res = _jc._auto_compact_vision_cards(player)
                if _res.get('consumed') or _res.get('metal_cards') or _res.get('synthesized'):
                    player.dirty = True
                    out = dict(out)
                    out['2Xi0wuGA'] = player.vision_card_rows()
                _jc._log_vc_compact(_rid, _res)
        except Exception:  # noqa: BLE001 - VC compaction never breaks unit-convert
            pass
        return out

    def nv_sacrifice(spec, req):
        return sacrifice(spec, req, NV_SAC_TAG)

    ea.HANDLERS[SACRIFICE_REQUEST] = sacrifice
    ea.HANDLERS[NV_SACRIFICE_REQUEST] = nv_sacrifice

    orig_shop_exchange = sh.HANDLERS.get(TRUST_COIN_REQUEST)
    if orig_shop_exchange is not None and not getattr(orig_shop_exchange, '_jp_unit_fixes_wrapped', False):
        def shop_exchange_unit_wrapped(spec, req):
            player = State.player
            if player is not None and player.mode != 'frozen':
                _scrub_special_parties(player)
            return orig_shop_exchange(spec, req)

        shop_exchange_unit_wrapped._jp_unit_fixes_wrapped = True
        sh.HANDLERS[TRUST_COIN_REQUEST] = shop_exchange_unit_wrapped
        if TRUST_COIN_REQUEST in ea.HANDLERS:
            ea.HANDLERS[TRUST_COIN_REQUEST] = shop_exchange_unit_wrapped
        sh.shop_exchange_unit = shop_exchange_unit_wrapped

    import player_state as ps

    if not getattr(ps.PlayerState._unit_rows, '_jp_unit_fixes_wrapped', False):
        orig_unit_rows = ps.PlayerState._unit_rows

        def _unit_rows(self):
            rows = orig_unit_rows(self)
            for row in rows:
                master = unit_mst(row.get(UM_ID))
                if _is_nv(master):
                    commit_uid = row.pop(UNIT_COMMIT_KEY, None)
                    row.setdefault(UM_NV_EX_LV, '0')
                    row[UM_NV_SUBLIMATION] = '1' if str(master.get(UM_NV_SUBLIMATION, '0')) == '1' else '0'
                    row[UM_NV_LIMIT_BREAK_FLAG] = '0'
                    if commit_uid is not None:
                        row[UNIT_COMMIT_KEY] = commit_uid
            return rows

        _unit_rows._jp_unit_fixes_wrapped = True
        ps.PlayerState._unit_rows = _unit_rows

    PARADE_DECK_COUNT = 16

    def _ensure_parade_16_decks(party):
        if not isinstance(party, dict):
            return False
        decks = party.setdefault('decks', [])
        have = {str(d.get('id')) for d in decks if isinstance(d, dict)}
        added = False
        for i in range(PARADE_DECK_COUNT):
            if str(i) not in have:
                decks.append({'id': i, 'name': f'Party {i + 1}', 'members': []})
                added = True
        if added:
            decks.sort(key=lambda d: int(d.get('id', 0)))
        return added

    if not getattr(ps.PlayerState.special_party, '_jp_unit_fixes_wrapped', False):
        def special_party(self, kind):
            kind = str(kind)
            if kind not in SPECIAL_PARTY_KINDS:
                return self.data['party']
            special = self.data['party'].setdefault('special', {})
            if kind not in special:
                special[kind] = {
                    'decks': [{'id': d['id'], 'name': d.get('name', ''), 'members': []}
                              for d in self.data['party']['decks']],
                    'active_deck': 0,
                    'beast_decks': {},
                }
                self.dirty = True
            if kind == '8' and _ensure_parade_16_decks(special[kind]):
                self.dirty = True
            if kind == '11' and _ensure_parade_16_decks(special[kind]):
                self.dirty = True
            return special[kind]

        special_party._jp_unit_fixes_wrapped = True
        ps.PlayerState.special_party = special_party

    if not getattr(ps.PlayerState.groups, '_jp_unit_fixes_wrapped', False):
        orig_groups = ps.PlayerState.groups

        def groups(self):
            _scrub_special_parties(self)
            _complete_story_decks(self)
            special8 = ((self.data.get('party') or {}).get('special') or {}).get('8')
            if special8 is not None and _ensure_parade_16_decks(special8):
                self.dirty = True
            special11 = ((self.data.get('party') or {}).get('special') or {}).get('11')
            if special11 is not None and _ensure_parade_16_decks(special11):
                self.dirty = True
            out = orig_groups(self)
            fav_equips = favorite_equip_rows(self)
            if fav_equips:
                out[FAVORITE_EQUIP_FULL_TAG] = fav_equips
            add_lv = _add_lv_rows(self)
            if add_lv:
                out[ADD_LV_TAG] = add_lv
            return out

        groups._jp_unit_fixes_wrapped = True
        ps.PlayerState.groups = groups

    if not getattr(ps.PlayerState.drop_units, '_jp_unit_fixes_wrapped', False):
        orig_drop_units = ps.PlayerState.drop_units

        def drop_units(self, ids):
            removed = orig_drop_units(self, ids)
            if not removed:
                return removed
            wanted = {str(i) for i in ids}
            special = (self.data.get('party') or {}).get('special') or {}
            for entry in special.values():
                if not isinstance(entry, dict):
                    continue
                for deck in entry.get('decks') or []:
                    members = deck.get('members') or []
                    kept = [m for m in members if str(m.get('instance_id')) not in wanted]
                    if len(kept) != len(members):
                        deck['members'] = kept
                        self.dirty = True
            favs = self.data.get(FAVORITE_EQUIPS_KEY)
            if isinstance(favs, dict):
                for uid in wanted:
                    if favs.pop(uid, None) is not None:
                        self.dirty = True
            return removed

        drop_units._jp_unit_fixes_wrapped = True
        ps.PlayerState.drop_units = drop_units

    if not getattr(ps.PlayerState._beast_deck_rows, '_jp_unit_fixes_wrapped', False):
        orig_beast_deck_rows = ps.PlayerState._beast_deck_rows

        def _beast_deck_rows(self, party=None):
            special7 = ((self.data.get('party') or {}).get('special') or {}).get('7')
            if party is not None and party is special7:
                decks = party.get('beast_decks') or {}
                count = ps.BEAST_DECK_SLOTS
                rows = []
                for deck in party.get('decks') or []:
                    did = str(deck['id'])
                    slots = list(decks.get(did) or [0] * count)
                    slots = [int(x or 0) for x in (slots + [0] * count)[:count]]
                    rows.append({
                        'r21y0YzS': did,
                        'XZ4Kh7Ic': ','.join(f'{i}:{slots[i]}' for i in range(count)),
                    })
                return rows
            return orig_beast_deck_rows(self, party)

        _beast_deck_rows._jp_unit_fixes_wrapped = True
        ps.PlayerState._beast_deck_rows = _beast_deck_rows

    if not getattr(fp.apply_party_edit, '_jp_unit_fixes_wrapped', False):
        orig_apply_party_edit = fp.apply_party_edit

        def apply_party_edit(plaintext=None):
            req = ea._request(plaintext)
            settings = req.get('CN92arJK') if isinstance(req, dict) else None
            setting = settings[0] if isinstance(settings, list) and settings and isinstance(settings[0], dict) else {}
            special = {'7': '7', '8': '8', '11': '11', '50': '11'}.get(str(setting.get('xBi3L6yR', '1')))
            orig_apply_party_edit(plaintext)
            if special and State.player is not None and State.player.mode != 'frozen':
                entry = State.player.special_party(special) if special == '7' else (
                    (State.player.data.get('party') or {}).get('special', {}).get(special)
                )
                if isinstance(entry, dict):
                    if special == '7' and isinstance(req, dict):
                        deck_rows = req.get('5Eb0Rig6')
                        if isinstance(deck_rows, list):
                            for row in deck_rows:
                                if (isinstance(row, dict) and str(row.get('r21y0YzS')) == '0'
                                        and str(row.get('2A6fYiEC') or '').strip() == ''):
                                    deck0 = next(
                                        (d for d in (entry.get('decks') or [])
                                         if isinstance(d, dict) and str(d.get('id')) == '0'),
                                        None,
                                    )
                                    if deck0 is not None:
                                        deck0['members'] = []
                                        deck0.pop('brave_shift', None)
                                        State.player.dirty = True
                        beast_rows = req.get('49rQB3fP')
                        if isinstance(beast_rows, list):
                            owned_beasts = {str(b.get('esper_id')) for b in (State.player.data.get('beasts') or [])}
                            special_decks = {str(d.get('id')) for d in (entry.get('decks') or []) if isinstance(d, dict)}
                            for brow in beast_rows:
                                if not isinstance(brow, dict):
                                    continue
                                did = str(brow.get('r21y0YzS') or '')
                                if did not in special_decks:
                                    continue
                                parsed = {}
                                bad = False
                                for pair in filter(None, str(brow.get('XZ4Kh7Ic') or '').split(',')):
                                    bits = pair.split(':')
                                    if len(bits) != 2 or not bits[0].isdigit() or not bits[1].isdigit():
                                        bad = True
                                        break
                                    slot_i, esper = int(bits[0]), bits[1]
                                    if slot_i < 0 or slot_i >= 5 or slot_i in parsed or (
                                            esper != '0' and esper not in owned_beasts):
                                        bad = True
                                        break
                                    parsed[slot_i] = esper
                                if not bad and set(parsed) == set(range(5)):
                                    entry.setdefault('beast_decks', {})[did] = [int(parsed[i]) for i in range(5)]
                                    State.player.dirty = True
                    entry['user_edited'] = True
                    State.player.dirty = True

        apply_party_edit._jp_unit_fixes_wrapped = True
        fp.apply_party_edit = apply_party_edit
        pl.apply_party_edit = apply_party_edit

    if not getattr(ps.PlayerState.apply_to_reply, '_jp_unit_fixes_wrapped', False):
        original_apply = ps.PlayerState.apply_to_reply
        _PLAYER_GROUP_TAGS = frozenset((
            'LhVz6aD2',
            'B71MekS8', 'TJ9eL80N', '5Eb0Rig6', 'gP9TW2Bf', '1S8P2u9f', '49rQB3fP',
            '8PEB5o7G', '3oU9Ktb7', 'J3pAG0I5', 'Md0N5abE', '0dNXQa3R', 'MBPCGT84',
            '4hPYneL3', 'rL81fVUI', 'ZrDPm3j5', 'R5kozET8', 'hQKAwj18', 'dEA91X0o',
            '5moIRSz6', 'Za8XDQi7', 'j0e1xIv9',
            'UC91b2Vj', 'IqkX0gV1', 'Bin1S0Wc',
            'm9n5WfZC', '2Vpt4r6j', 'XHDGT97W',
            'fqTUI1z6', 'DW7uH6Mn', 'REbh19u0',
            'GV7Ej6n0', 'VE7KZ8CY', 'qVX5Lab8',
            'zeucwm6H', 'wc8vSHPS', 'g8ZuTVvQ',
            'nE7pV2wr', 'uRZxw78i', '81kzGcgF', '2J1wCyhQ', 'w46Zt1MT', '4ixEZ1Pt',
            FAVORITE_EQUIP_FULL_TAG, FAVORITE_EQUIP_UPDATE_TAG,
        ))
        _SPECIAL_APPLY_REPLY_IDS = frozenset((
            '68RQ9GwN', 'HaJp14F6', 'Q7jV6pno', 'Daud71Hn', '4kA1Ne05',
        ))

        def apply_to_reply(self, spec, reply_id=None):
            if not isinstance(spec, dict):
                return spec
            rid_s = str(reply_id) if reply_id is not None else ''
            if rid_s in (SACRIFICE_REQUEST, NV_SACRIFICE_REQUEST):
                groups = self.groups()
                out = {tag: rows for tag, rows in spec.items() if tag not in groups}
                out.pop(ea.UNIT_GROUP, None)
                out['0dNXQa3R'] = groups['0dNXQa3R']
                if '2Xi0wuGA' in spec and '3oU9Ktb7' in groups:
                    out['3oU9Ktb7'] = groups['3oU9Ktb7']
                granted = set()
                for node in (spec.get(SAC_TAG) or []) + (spec.get(NV_SAC_TAG) or []):
                    granted.update(str(r['id']) for r in _reward_rows(node.get(SAC_ITEMS)))
                counts = {str(r.get('tL6G9egd')): r.get('Qy5EvcK1') for r in groups['0dNXQa3R'] if isinstance(r, dict)}
                if granted:
                    out['4pYnBMw7'] = [{'tL6G9egd': iid, 'Qy5EvcK1': str(counts.get(iid, '0'))} for iid in sorted(granted)]
                return out
            if rid_s == TRUST_COIN_REQUEST:
                groups = self.groups()
                out = {tag: rows for tag, rows in spec.items() if tag not in groups}
                out.pop(ea.UNIT_GROUP, None)
                out.pop(UNIT_ADD_TAG, None)
                out[IMPORTANT_TAG] = groups[IMPORTANT_TAG]
                tc_row = next(
                    (r for r in groups[IMPORTANT_TAG]
                     if isinstance(r, dict) and str(r.get(IMPORTANT_ID_KEY)) == TRUST_COIN_ITEM_ID),
                    None,
                )
                if tc_row is not None:
                    out[IMPORTANT_ADD_TAG] = [dict(tc_row)]
                return out
            if rid_s in (SUBLIMATION_SKILL_REQUEST, UNIT_SUBLIMATION_REQUEST):
                groups = self.groups()
                out = {tag: rows for tag, rows in spec.items() if tag not in groups}
                out.pop(ea.UNIT_GROUP, None)
                out['0dNXQa3R'] = groups['0dNXQa3R']
                out['3oU9Ktb7'] = groups['3oU9Ktb7']
                if 'nSG9Jb1s' in groups:
                    out['nSG9Jb1s'] = groups['nSG9Jb1s']
                if rid_s == SUBLIMATION_SKILL_REQUEST:
                    out.pop(UNIT_ADD_TAG, None)
                    if 'j0e1xIv9' in groups:
                        out['j0e1xIv9'] = groups['j0e1xIv9']
                    elif 'j0e1xIv9' in spec:
                        out['j0e1xIv9'] = spec['j0e1xIv9']
                return out
            if rid_s not in _SPECIAL_APPLY_REPLY_IDS and not any(tag in spec for tag in _PLAYER_GROUP_TAGS):
                return spec
            out = original_apply(self, spec, reply_id)
            if isinstance(out, dict) and ea.UNIT_GROUP in out and FAV_INFO_TAG not in out:
                favs = self.favourite_ids()
                if favs:
                    if out is spec:
                        out = dict(spec)
                    out[FAV_INFO_TAG] = [{FAV_UNIT_KEY: ','.join(favs)}]
            if isinstance(out, dict) and out is not spec:
                rid = str(reply_id)
                if rid == SWITCH_REQUEST:
                    for tag in DECK_TAGS + EQUIP_TAGS + BEAST_DECK_TAGS:
                        out.pop(tag, None)
                elif rid == EQUIP_REQUEST:
                    for tag in DECK_TAGS + BEAST_DECK_TAGS:
                        out.pop(tag, None)
                    out.pop(FAVORITE_EQUIP_FULL_TAG, None)
                elif rid == PARTY_EDIT_REQUEST:
                    for tag in EQUIP_TAGS:
                        out.pop(tag, None)
            return out

        apply_to_reply._jp_unit_fixes_wrapped = True
        ps.PlayerState.apply_to_reply = apply_to_reply

    if not getattr(ps.PlayerState._equip_rows, '_jp_all_deck_equip_wrapped', False):
        orig_equip_rows = ps.PlayerState._equip_rows
        _format_equip_row = format_equip_row

        def _equip_rows_per_deck(self, party=None):
            p = self.data['party'] if party is None else party
            decks = [d for d in (p.get('decks') or []) if isinstance(d, dict) and d.get('id') is not None]
            if not decks:
                return orig_equip_rows(self, party)
            active = str(p.get('active_deck', decks[0]['id']))
            deck_equips = p.get('deck_equips')
            if not isinstance(deck_equips, dict):
                deck_equips = {}
            roster_list = [u for u in (self.data.get('roster') or []) if isinstance(u, dict) and u.get('instance_id') is not None]
            roster_by_id = {str(u['instance_id']): u for u in roster_list}
            out = []
            for d in decks:
                did = str(d['id'])
                saved_map = deck_equips.get(did)
                member_ids = []
                seen_m = set()
                for m in d.get('members') or []:
                    if isinstance(m, dict) and m.get('instance_id') is not None:
                        uid = str(m['instance_id'])
                        if uid not in seen_m:
                            seen_m.add(uid)
                            member_ids.append(uid)
                if isinstance(saved_map, dict):
                    for uid, loadout in saved_map.items():
                        uid_s = str(uid)
                        if uid_s in roster_by_id and isinstance(loadout, dict):
                            out.append(_format_equip_row(uid_s, loadout, did))
                    if did == active:
                        member_set = set(member_ids)
                        for u in roster_list:
                            uid_s = str(u['instance_id'])
                            if uid_s not in saved_map:
                                out.append(_format_equip_row(uid_s, u if uid_s in member_set else {}, did))
                    else:
                        for uid_s in member_ids:
                            if uid_s in roster_by_id and uid_s not in saved_map:
                                out.append(_format_equip_row(uid_s, roster_by_id[uid_s], did))
                elif did == active:
                    for u in roster_list:
                        out.append(_format_equip_row(str(u['instance_id']), u, did))
                else:
                    for uid_s in member_ids:
                        if uid_s in roster_by_id:
                            out.append(_format_equip_row(uid_s, roster_by_id[uid_s], did))
            return out

        _equip_rows_per_deck._jp_all_deck_equip_wrapped = True
        ps.PlayerState._equip_rows = _equip_rows_per_deck

    if not getattr(ps.PlayerState._plan_trust_fusion, '_jp_unit_fixes_wrapped', False):
        def _plan_trust_fusion(self, base, materials):
            points = [int(p) if str(p).isdigit() else 0 for p in (base.get('affinity_points') or ['', ''])]
            points += [0] * max(0, 2 - len(points))
            rewards = []
            claimed = list(base.get('affinity_reward_claimed', []))
            for channel in (0, 1):
                if (channel and not str(base['master_id']).startswith('906') and
                        _num((unit_mst(base['master_id']) or {}).get(UM_RARITY, 0), 0) < 7):
                    continue
                target, _ = self._unit_trust_info(base, channel)
                if not target or target[0] == 71 or target[3] <= 0 or points[channel] >= target[3]:
                    continue
                gain = 0
                for material in materials:
                    source, override = self._unit_trust_info(material, channel)
                    if not source or source[0] == 71:
                        continue
                    if source[0] != 70 and source[:3] != target[:3]:
                        continue
                    values = material.get('affinity_points') or []
                    value = values[channel] if len(values) > channel else ''
                    owned = int(value) if str(value).isdigit() else 0
                    if override:
                        gain += owned
                    elif not source[3] or owned < source[3]:
                        gain += owned + source[6]
                points[channel] = min(target[3], points[channel] + gain)
                key = str(channel) + ':' + ':'.join(map(str, target[:3]))
                if points[channel] == target[3] and target[0] not in (70, 71) and key not in claimed:
                    rewards.append(dict(zip(('kind', 'id', 'count'), target[:3])))
                    claimed.append(key)
                if (channel == 1 and gain > 0 and target[3] >= 2 and
                        points[1] >= target[3] // 2 and SUPER_AFFINITY_REWARD_KEY not in claimed and
                        not str(base['master_id']).startswith('906') and
                        _num((unit_mst(base['master_id']) or {}).get(UM_RARITY, 0), 0) >= 7):
                    rewards.append({'kind': 10, 'id': SUPER_AFFINITY_REWARD_UNIT_ID, 'count': 1,
                                    'affinity_points': [str(SUPER_AFFINITY_REWARD_POINTS), '']})
                    claimed.append(SUPER_AFFINITY_REWARD_KEY)
            return list(map(str, points)), claimed, rewards

        _plan_trust_fusion._jp_unit_fixes_wrapped = True
        ps.PlayerState._plan_trust_fusion = _plan_trust_fusion

    if not getattr(sh.HANDLERS.get('k6NI9Tm1'), '_jp_unit_fixes_wrapped', False):
        @sh._action
        def jp_ex_class_up(spec, req):
            from player_state import unit_mst, owned_unit_stats
            from ffbe_battle import _lv_half
            node = sh._node(req, EX_TAG) or {}
            unit = sh._unit(str(node.get(EX_UNIT, '')))
            master = unit_mst(unit['master_id']) or {}
            group = str(master.get('JPW8Vs40') or '0')
            level = int(unit.get('nv_ex_level') or 0) + 1
            sh._require(group != '0' and level <= 3, 'unit is not eligible for another EX awakening')
            step = next((r for r in sh._rows('F_NV_EX_CLASS_UP_MST')
                         if r['JPW8Vs40'] == group and int(r['f8vk4JrD']) == level), None)
            sh._require(step is not None, 'EX awakening master is missing')
            costs, gil = sh._awakening_cost(node, step)
            rewards = []
            for entry in str(step.get('dX6cor8j') or '').split(','):
                if not entry:
                    continue
                fields = [field.strip() for field in entry.split(':')]
                sh._require(len(fields) in (3, 4, 5, 9) and (len(fields) < 4 or fields[3] == '100'),
                            'invalid EX awakening reward')
                reward = sh._triples(':'.join(fields[:3]))[0]
                if len(fields) >= 5:
                    reward['level'] = sh._int(fields[4], 1)
                if len(fields) == 9:
                    sh._require(fields[5:8] == ['0', '0', '0'] and reward['kind'] == 10,
                                'invalid EX trust reward metadata')
                    target = sh._int(fields[8], 1)
                    channel = 1 if target >= 1000000000 else 0
                    target_master = unit_mst(target - channel * 1000000000)
                    descriptor = (target_master or master).get(('9mu4boy7', 'C74EmZ1I')[channel])
                    sh._require(descriptor and str(reward['id']).startswith(('904', '906')),
                                'missing EX trust reward target')
                    reward['affinity_info'] = ['', '']
                    reward['affinity_points'] = ['', '']
                    reward['affinity_info'][channel] = descriptor
                    reward['affinity_points'][channel] = descriptor.split(':')[3]
                rewards.append(reward)
            recipe_books = sh._table('F_RECIPE_BOOK_MST', 'staFu8U1')
            filtered = []
            for row in rewards:
                if (group == '401021107' and level == 1
                        and row.get('kind') == 60
                        and str(row.get('id')) in ('1000000326', '1000000327')
                        and str(row.get('id')) not in recipe_books):
                    _note(f"unit_ex_class_up: skipped missing recipe_book {row['id']}")
                    continue
                filtered.append(row)
            sh._rewards(filtered)
            before = _lv_half(unit['level'], unit['exp'], owned_unit_stats(unit),
                              unit.get('lb_level', 1), unit.get('lb_exp', 0))
            sh._pay(costs, gil)
            unit['nv_ex_level'] = level
            State.player.dirty = True
            sh._grant(filtered)
            after = _lv_half(unit['level'], unit['exp'], owned_unit_stats(unit),
                             unit.get('lb_level', 1), unit.get('lb_exp', 0))
            out = sh._reply(spec)
            out['14vWb7kX'] = [{'og2GHy49': str(unit['instance_id']),
                                'KCk8u0am': step.get('KCk8u0am', ''), 'Knra4I19': '0',
                                'Qic38SuC': str(unit['instance_id']) + '@' + before + '_' + after}]
            return out

        def unit_ex_class_up(spec, req):
            out = jp_ex_class_up(spec, req)
            node = ea._node(req, EX_TAG) or {}
            sent_id = str(node.get(EX_UNIT, ''))
            if not isinstance(out, dict):
                return out
            if out.get(EX_TAG):
                return out
            out = dict(out)
            half = _unit_lv_half(State.player.roster_row(sent_id) if State.player else None)
            out[EX_TAG] = [{EX_UNIT: sent_id, EX_ELEMS: str(node.get(EX_ELEMS, '')),
                            EX_DISCOUNT: '0',
                            EX_LV_INFO: str(sent_id) + '@' + half + '_' + half}]
            _note('unit-ex-class-up: refusal/no-change answered with the unchanged unit node')
            return out

        unit_ex_class_up._jp_unit_fixes_wrapped = True
        sh.HANDLERS['k6NI9Tm1'] = unit_ex_class_up
        ea.HANDLERS['k6NI9Tm1'] = unit_ex_class_up
        sh.unit_ex_class_up = unit_ex_class_up

    orig_sublimation_skill = sh.HANDLERS.get(SUBLIMATION_SKILL_REQUEST)
    if orig_sublimation_skill is not None and not getattr(orig_sublimation_skill, '_jp_unit_fixes_wrapped', False):
        @sh._action
        def jp_sublimation_skill(spec, req):
            from ffbe_player import score_quest_action
            n = sh._node(req, 'NcI0GgU9') or {}
            iid = str(n.get('6uIYE15X', ''))
            unit = sh._unit(iid)
            recipes = sh._table('F_SUBLIMATION_RECIPE_MST', 'SJ56uhz2')
            row = recipes.get(str(n.get('SJ56uhz2')))
            sh._require(row is not None, 'unknown sublimation recipe')
            skill_type = sh._int(n.get('yjY4GK3X'), 1)
            if skill_type == 1:
                base_skill = str(row.get('hxu12ZFS') or '')
                sh._require(
                    bool(base_skill) and base_skill in sh._table('F_MAGIC_MST', 'QV1HE7Wq'),
                    'skill type mismatch',
                )
            else:
                sh._require(skill_type == 2, 'skill type mismatch')
            if str(row['59kRbpKz']) != '0':
                acquired = State.player.data.get('exvius_exbonus', {}).get('units', {}).get(iid, {}).get('details', {})
                bonuses = sh._rows('F_UNIT_EX_BONUS_MST')
                sh._require(
                    any(
                        str(b['xm7c08IS']) == '8'
                        and str(b['xHZj7Va5']) == str(row['SJ56uhz2'])
                        and int(acquired.get(str(b['L3Nx1Jpb']), 0)) > 0
                        for b in bonuses
                    ),
                    'the EX-bonus enhancement limit has not been unlocked',
                )
            units_table = sh._table('F_UNIT_MST', UM_ID)
            _ = units_table[str(unit['master_id'])]
            allowed = {x for x in str(row['25oxcKwN']).split(',') if x}
            family = _unit_sublimation_family(str(unit['master_id']), units_table)
            sh._require(bool(family & allowed), 'unit is not allowed for this recipe')
            state = _copy.deepcopy(sh._feature('sublimation'))
            skills = state.setdefault('skills', {}).setdefault(iid, {})
            before, after = str(row['hxu12ZFS']), str(row['Q1n9iYgz'])
            root = next((r for r, current in skills.items() if str(current) == before), before)
            if str(skills.get(root, '')) == after:
                return sh._reply(spec)
            predecessors = {str(r['Q1n9iYgz']): str(r['hxu12ZFS']) for r in recipes.values()}
            sh._require(root in skills or before not in predecessors, 'previous skill tier has not been learned')
            sh._require(root not in skills or str(skills[root]) == before, 'skill recipe is stale')
            tier, previous = 1, before
            while previous != root and tier < 5 and previous in predecessors:
                previous = predecessors[previous]
                tier += 1
            _pay_with_master_crowns(sh._triples(row['HS7V6Ww1']), sh._int(row['7UR4J2SE']), unit, units_table)
            skills[root] = after
            sh._store('sublimation', state)
            if previous == root:
                score_quest_action('1', param=str(tier))
            out = sh._reply(spec)
            out['j0e1xIv9'] = [{'og2GHy49': iid, '1MH7Na23': root, '6bHxDEL0': after}]
            return out

        jp_sublimation_skill._jp_unit_fixes_wrapped = True
        sh.HANDLERS[SUBLIMATION_SKILL_REQUEST] = jp_sublimation_skill
        ea.HANDLERS[SUBLIMATION_SKILL_REQUEST] = jp_sublimation_skill
        sh.sublimation_skill = jp_sublimation_skill

    if not getattr(sh.HANDLERS.get('Pf5C8xjJ'), '_jp_unit_fixes_wrapped', False):
        @sh._action
        def jp_unit_nv_class_up(spec, req):
            from player_state import unit_mst, limit_burst
            node = sh._node(req, '6U5w20zk') or {}
            unit = sh._unit(str(node.get('og2GHy49', '')))
            old = unit_mst(unit['master_id']) or {}
            step = sh._table('F_UNIT_CLASS_UP_MST', '3HriTp6B').get(str(unit['master_id']))
            sh._require(step is not None, 'unit has no further awakening')
            target = unit_mst(step['t74crqAL'])
            sh._require(target and int(target.get('JPW8Vs40') or 0) > 0, 'destination is not Neo Vision')
            sh._require(not int(old.get('JPW8Vs40') or 0), 'wrong awakening type')
            sh._require(int(old.get('9fW0TePj') or 0) == 7, 'NV awakening requires a 7-star unit')
            costs, gil = sh._awakening_cost(node, step)
            sh._pay(costs, gil)
            level = int(unit['level'])
            unit['master_id'] = str(step['t74crqAL'])
            State.player.set_unit_level(unit['instance_id'], level)
            unit['nv_ex_level'] = 0
            lb = limit_burst(unit['master_id'])
            if lb:
                unit['lb_level'] = min(
                    int(unit.get('lb_level') or 1),
                    int((unit_mst(unit['master_id']) or {}).get('ENwn42DV') or 1),
                )
            source_id = str(unit['instance_id'])
            unit = State.player.renew_unit_instance(source_id)
            State.player.record_archive({'TOTAL_UNIT_CLASS_UP': 1})
            State.player.dirty = True
            out = sh._reply(spec)
            out['6U5w20zk'] = [{
                'og2GHy49': source_id,
                '5u7VYNEX': str(unit['instance_id']),
                'KCk8u0am': step.get('KCk8u0am', ''),
                'WbGYcN17': '',
                '02CI3bpE': '',
                'p9Xj4Anc': '0',
            }]
            return out

        jp_unit_nv_class_up._jp_unit_fixes_wrapped = True
        sh.HANDLERS['Pf5C8xjJ'] = jp_unit_nv_class_up
        ea.HANDLERS['Pf5C8xjJ'] = jp_unit_nv_class_up
        sh.unit_nv_class_up = jp_unit_nv_class_up

    original_storage = fp.serve_unit_storage

    def unit_storage_update(spec, plaintext):
        out = original_storage(spec, plaintext)
        req = ea._request(plaintext)
        node = (req.get(STORAGE_TAG) or [None])[0] if isinstance(req, dict) else None
        ids = _csv_ids(node.get(STORAGE_IDS)) if isinstance(node, dict) else []
        if not ids or State.player is None or not isinstance(out, dict):
            return out
        records = [row for row in State.player._unit_rows() if str(row.get('og2GHy49')) in ids]
        if not records:
            return out
        out = dict(out)
        out[UNIT_ADD_TAG] = records
        _note('unit-storage: response carries %d moved unit record(s)' % len(records))
        return out

    fp.serve_unit_storage = unit_storage_update
    pl.serve_unit_storage = unit_storage_update

    def unit_storage_rename(spec, req):
        player = State.player
        node = ea._node(req, NAME_TAG) or {}
        number = _num(node.get(NAME_NUMBER))
        name = node.get(NAME_FIELD)
        if (player is None or player.mode == 'frozen' or number is None or number < 1
                or not isinstance(name, str)):
            return ea._refresh(spec)
        name = name.strip()[:NAME_MAX]
        names = dict(player.data.get(STORAGE_NAMES_KEY) or {})
        names[str(number)] = name
        if names != player.data.get(STORAGE_NAMES_KEY, {}):
            player.data[STORAGE_NAMES_KEY] = names
            player.dirty = True
        out = ea._refresh(spec)
        out[NAME_TAG] = [{NAME_USER: str(player.data['identity']['user_id']),
                          NAME_NUMBER: str(number), NAME_FIELD: name}]
        _note('unit-storage: warehouse %d renamed' % number)
        return out

    ea.HANDLERS[NAME_REQUEST] = unit_storage_rename

    import copy as _copy
    import exvius_actions_expedition as eae

    orig_exbonus_groups = ps.PlayerState.exbonus_groups

    def exbonus_groups_with_notice(self):
        out = orig_exbonus_groups(self)
        block = self.data.get('exvius_exbonus') or {}
        notices = {}
        for s, st in (block.get('notices') or {}).items():
            if str(s).isdigit() and int(s) >= 1:
                notices[str(s)] = max(notices.get(str(s), 0), max(1, int(st or 1)))
        owned_by_iid = {str(u['instance_id']): u for u in (self.data.get('roster') or [])}
        for iid, user in (block.get('units') or {}).items():
            u = owned_by_iid.get(str(iid))
            if u is None:
                continue
            series = _exbonus_series_of(u.get('master_id'))
            if series:
                step = max(1, int((user or {}).get('step') or 1))
                notices[series] = max(notices.get(series, 0), step)
        out[EXBONUS_NOTICE_TAG] = [
            {UM_SERIES: s, 'upv38FtD': str(step)} for s, step in sorted(notices.items())
        ]
        return out

    ps.PlayerState.exbonus_groups = exbonus_groups_with_notice

    def exbonus_update_persist(spec, req):
        player = State.player
        if player is None:
            return spec
        node = ea._node(req, EXBONUS_UPDATE_NODE) or {}
        iid = str(node.get(EX_UNIT) or '')
        unit = next((u for u in player.data['roster'] if str(u['instance_id']) == iid), None)
        if not unit:
            return eae._refuse(spec, 'EX-bonus target is not owned')
        if player.mode != 'frozen':
            block = _copy.deepcopy(player.data.get('exvius_exbonus') or {})
            users = block.setdefault('units', {})
            user = users.setdefault(iid, {'step': 1, 'details': {}})
            changed = iid not in (player.data.get('exvius_exbonus') or {}).get('units', {})
            series = _exbonus_series_of(unit.get('master_id'))
            if series:
                notices = block.setdefault('notices', {})
                step = max(1, int(user.get('step') or 1))
                if int(notices.get(series) or 0) < step:
                    notices[series] = step
                    changed = True
            if changed:
                player.data['exvius_exbonus'] = block
                player.dirty = True
        return eae._out(spec, **player.exbonus_groups())

    eae.exbonus_update = exbonus_update_persist
    eae.HANDLERS[EXBONUS_UPDATE_REQ] = exbonus_update_persist
    ea.HANDLERS[EXBONUS_UPDATE_REQ] = exbonus_update_persist

    JP_MOOGLE_PATTERN_POINTS = {
        100000000: 0,
        100000001: 50,
        100000002: 100,
        100000004: 300,
        100000005: 10,
        100000006: 1000,
        100000007: 400,
        100000008: 500,
        100000011: 50,
    }
    BROKEN_GENERIC_MOOGLE_POINTS = {
        '904000104': {'10': '50'},
        '904000105': {'20': '100', '40': '300', '60': '1000', '70': '400', '80': '500'},
    }

    def _repair_broken_moogles(player) -> int:
        if player is None or getattr(player, 'mode', None) == 'frozen':
            return 0
        roster = (getattr(player, 'data', None) or {}).get('roster') or []
        fixed = 0
        for u in roster:
            mid = str(u.get('master_id') or '')
            mapping = BROKEN_GENERIC_MOOGLE_POINTS.get(mid)
            if not mapping:
                continue
            info = u.get('affinity_info') or []
            if not info or not str(info[0]).startswith('70:'):
                continue
            pts = list(u.get('affinity_points') or ['', ''])
            if len(pts) < 2:
                pts += [''] * (2 - len(pts))
            new_pt = mapping.get(str(pts[0]))
            if new_pt is not None:
                pts[0] = new_pt
                u['affinity_points'] = pts
                fixed += 1
        if fixed:
            player.dirty = True
        return fixed

    import exvius_rewards as er
    if not getattr(er.parse, '_jp_moogle_wrapped', False):
        orig_er_parse = er.parse

        def jp_moogle_parse(raw):
            rewards = []
            for entry in str(raw or '').split(','):
                entry = entry.strip()
                if not entry:
                    continue
                fields = [f.strip() for f in entry.split(':')]
                if len(fields) == 2:
                    if not (
                        fields[0].isascii() and fields[0].isdigit()
                        and fields[1].isascii() and fields[1].isdigit()
                    ):
                        continue
                    kind_i, cnt_i = int(fields[0]), int(fields[1])
                    if cnt_i <= 0 or kind_i not in (0, 30, 50, 51):
                        continue
                    entry = f'{kind_i}:0:{cnt_i}'
                    fields = [str(kind_i), '0', str(cnt_i)]
                elif len(fields) >= 3:
                    try:
                        if int(fields[2]) <= 0:
                            continue
                    except ValueError:
                        continue
                    if len(fields) > 3 and fields[3] != '100':
                        fields[3] = '100'
                    entry = ':'.join(fields)
                try:
                    parsed = orig_er_parse(entry)
                except ValueError:
                    continue
                for reward in parsed:
                    if len(fields) in (7, 9, 10) and int(reward.get('kind', 0)) == 10:
                        iid = str(reward.get('id', ''))
                        if iid.startswith(('904', '906')) and int(fields[5]) == 0:
                            target = int(fields[-1])
                            if target < 1000000000 and target in JP_MOOGLE_PATTERN_POINTS:
                                pts = JP_MOOGLE_PATTERN_POINTS[target]
                                if pts == 0:
                                    reward['affinity_points'] = ['', '']
                                    reward['affinity_info'] = ['', '']
                                else:
                                    reward['affinity_points'] = [str(pts), '']
                    rewards.append(reward)
            return rewards

        jp_moogle_parse._jp_moogle_wrapped = True
        er.parse = jp_moogle_parse
        import sys as _sys
        for mod in list(_sys.modules.values()):
            if mod is not None and getattr(mod, 'parse', None) is orig_er_parse:
                mod.parse = jp_moogle_parse

    if not getattr(ps.PlayerState.__init__, '_jp_moogle_repair_wrapped', False):
        orig_ps_init = ps.PlayerState.__init__

        def _ps_init_with_moogle_repair(self, *args, **kwargs):
            orig_ps_init(self, *args, **kwargs)
            _repair_broken_moogles(self)

        _ps_init_with_moogle_repair._jp_moogle_repair_wrapped = True
        ps.PlayerState.__init__ = _ps_init_with_moogle_repair

    _repair_broken_moogles(getattr(State, 'player', None))

    orig_class_up = ea.HANDLERS.get(CLASS_UP_REQUEST) or ea.unit_class_up
    if not getattr(orig_class_up, '_jp_all_kigen_wrapped', False):
        def unit_class_up_with_omniprism(spec, req):
            node = ea._node(req, CLASS_UP_TAG)
            if not isinstance(node, dict) or str(node.get(CLASS_UP_ALL_KIGEN) or '') != '1':
                return orig_class_up(spec, req)
            player = State.player
            iid = str(node.get(SAC_UNIT) or '')
            unit = next((u for u in player.data['roster'] if str(u['instance_id']) == iid), None) if player is not None else None
            if unit is None or player.mode == 'frozen':
                return orig_class_up(spec, req)
            step = ps._load_ndjson('F_UNIT_CLASS_UP_MST.ndjson', UM_ID).get(str(unit['master_id']))
            if not step:
                return orig_class_up(spec, req)
            raw_mats = str(step.get('KCk8u0am') or '')
            rows = [m.split(':') for m in raw_mats.split(',') if m.count(':') == 2]
            if not rows:
                return orig_class_up(spec, req)
            shines = _shine_item_ids()
            all_kigen = _all_kigen_item_id()
            swapped = False
            new_rows = []
            for k, i, c in rows:
                if i in shines:
                    new_rows.append((k, all_kigen, c))
                    swapped = True
                else:
                    new_rows.append((k, i, c))
            if not swapped:
                return orig_class_up(spec, req)
            gil = int(step.get('7UR4J2SE') or 0)
            need = {}
            for k, i, c in new_rows:
                need[(int(k), i)] = need.get((int(k), i), 0) + int(c)
            if any(player.item_count(k, i) < c for (k, i), c in need.items()) or int(player.currencies.get('gil', 0)) < gil:
                _note('unit-class-up (all-kigen): %s lacks materials or gil; not awakened' % unit['master_id'])
                return spec
            for (k, i), c in need.items():
                player.spend_item(k, i, c)
            player.spend_currency('gil', gil)
            before = unit['master_id']
            unit['master_id'] = str(step['t74crqAL'])
            unit = player.renew_unit_instance(iid)
            destination = ps.unit_mst(unit['master_id']) or {}
            player.record_archive({
                'TOTAL_UNIT_CLASS_UP': 1,
                'TOTAL_UNIT_RARE7_CLASS_UP': int(destination.get('9fW0TePj') == '7' and destination.get('JPW8Vs40') == '0'),
            })
            player.dirty = True
            swapped_materials = ','.join('%s:%s:%s' % (k, i, c) for k, i, c in new_rows)
            print('unit: awakened %s %s -> %s (all-kigen) for %d gil + %s'
                  % (iid, before, unit['master_id'], gil, swapped_materials), flush=True)
            out = ea._refresh(spec)
            out[CLASS_UP_TAG] = [{
                'og2GHy49': iid, '5u7VYNEX': unit['instance_id'], 'KCk8u0am': swapped_materials,
                'WbGYcN17': '', '02CI3bpE': '', CLASS_UP_ALL_KIGEN: '1',
            }]
            return out

        unit_class_up_with_omniprism._jp_all_kigen_wrapped = True
        ea.HANDLERS[CLASS_UP_REQUEST] = unit_class_up_with_omniprism
        ea.unit_class_up = unit_class_up_with_omniprism

    import ffbe_player as fp
    import ffbe_pipeline as pl
    mix_tag = getattr(fp, 'MIX_GROUP', 'f08du6EW')
    orig_mix = fp.serve_unit_mix
    if not getattr(orig_mix, '_jp_over_level_wrapped', False):
        def serve_unit_mix_with_over_level(spec, plaintext=None):
            try:
                req = fp._request_json(plaintext)
            except Exception:
                req = None
            rows = req.get(mix_tag) if isinstance(req, dict) else None
            if not isinstance(rows, list) or len(rows) != 1 or not isinstance(rows[0], dict):
                return orig_mix(spec, plaintext)
            node = rows[0]
            base_id = str(node.get('og2GHy49') or '')
            raw_mats = str(node.get('WbGYcN17') or '')
            mat_ids = [m.strip() for m in raw_mats.split(',') if m.strip()]
            player = State.player
            if player is None or not base_id or not mat_ids:
                return orig_mix(spec, plaintext)
            if base_id in mat_ids or len(set(mat_ids)) != len(mat_ids):
                _note('over-level: refused (duplicate or self-referencing material in %r)' % (mat_ids,))
                return spec
            base = player.roster_row(base_id)
            mats = [player.roster_row(mid) for mid in mat_ids]
            if base is None or any(m is None for m in mats):
                return orig_mix(spec, plaintext)
            kind = _over_level_kind([str(m.get('master_id') or '') for m in mats], ps.unit_mst)
            if kind is None:
                return orig_mix(spec, plaintext)
            if player.mode == 'frozen':
                _note('over-level: refused (frozen player)')
                return spec
            base_mst = ps.unit_mst(base.get('master_id')) or {}
            if str(base_mst.get('5Mgpv8hJ') or '') not in ('1', '2'):
                _note('over-level: refused (base %s is not NV/NV+)' % base.get('master_id'))
                return spec
            cap = _over_level_max()
            before_lv = int(base.get('limit_ex_lv') or 0)
            before_unique = int(base.get('unique_ex_lv') or 0)
            before_half = _unit_lv_half(base)
            if kind == 'raise':
                base_series = str(base_mst.get('woghJa61') or '')
                own = 0
                plain = 0
                for m in mats:
                    mid = str(m.get('master_id') or '')
                    ti = str(m.get('trust_info') or '')
                    if mid in UNIQUE_EX_MATERIALS and ti.startswith('bind:'):
                        if ti[5:] != base_series:
                            _note('over-level: refused (unique material bound to %s != %s)' % (ti[5:], base_series))
                            return spec
                        own += 1
                    else:
                        plain += 1
                if before_unique + own > cap or before_lv + plain > cap:
                    _note('over-level: refused (exceeds cap %d: lv=%d+%d unique=%d+%d)'
                          % (cap, before_lv, plain, before_unique, own))
                    return spec
            else:
                if before_lv <= 0:
                    _note('over-level: refused (nothing to reset on %s)' % base_id)
                    return spec

            before_data, before_dirty = copy.deepcopy(player.data), player.dirty
            try:
                if kind == 'raise':
                    base['limit_ex_lv'] = before_lv + plain
                    base['unique_ex_lv'] = before_unique + own
                    player.drop_units(mat_ids)
                    player.dirty = True
                else:
                    base['limit_ex_lv'] = 0
                    player.drop_units(mat_ids)
                    for _ in range(before_lv):
                        if player.grant_unit(EMPEROR_UNIT_ID) is None:
                            raise RuntimeError('grant_unit failed during over-level reset')
                    player.dirty = True
                after_half = _unit_lv_half(base)
                out = dict(spec) if isinstance(spec, dict) else {}
                out.update(player.groups())
                out[mix_tag] = [{
                    'og2GHy49': base_id,
                    'WbGYcN17': ','.join(mat_ids),
                    'B6H34Mea': '0',
                    'UDMIFB72': '0',
                    '1dT7ha9H': '1',
                    '7UR4J2SE': '0',
                    'Qic38SuC': '%s@%s_%s' % (base_id, before_half, after_half),
                    'E90oBqct': '0',
                }]
                out[ADD_LV_UPDATE_TAG] = _add_lv_rows(player, extra_ids={base_id})
                return out
            except Exception as exc:  # noqa: BLE001
                player.data, player.dirty = before_data, before_dirty
                _note('over-level: rolled back after error (%s)' % exc)
                return spec

        serve_unit_mix_with_over_level._jp_over_level_wrapped = True
        fp.serve_unit_mix = serve_unit_mix_with_over_level
        pl.serve_unit_mix = serve_unit_mix_with_over_level

    if not getattr(ps.PlayerState.mix_units, '_jp_sp_reward_wrapped', False):
        orig_mix_units_sp = ps.PlayerState.mix_units

        def mix_units_with_sp_reward(self, base_id, material_ids):
            self._jp_sp_reward = False
            res = orig_mix_units_sp(self, base_id, material_ids)
            if isinstance(res, dict):
                for reward in res.get('trust_rewards') or []:
                    if (isinstance(reward, dict) and int(reward.get('kind', 0) or 0) == 10
                            and int(reward.get('id', 0) or 0) == SUPER_AFFINITY_REWARD_UNIT_ID):
                        self._jp_sp_reward = True
                        break
            return res

        mix_units_with_sp_reward._jp_sp_reward_wrapped = True
        ps.PlayerState.mix_units = mix_units_with_sp_reward

    if not getattr(fp.serve_unit_mix, '_jp_sp_reward_wrapped', False):
        orig_serve_mix_sp = fp.serve_unit_mix

        def serve_unit_mix_with_sp_reward(spec, plaintext=None):
            player = State.player
            if player is not None:
                player._jp_sp_reward = False
            out = orig_serve_mix_sp(spec, plaintext)
            if (player is not None and getattr(player, '_jp_sp_reward', False) and isinstance(out, dict)):
                rows = out.get(mix_tag)
                if isinstance(rows, list) and rows and isinstance(rows[0], dict):
                    rows[0]['E90oBqct'] = '1'
            if player is not None:
                player._jp_sp_reward = False
            return out

        serve_unit_mix_with_sp_reward._jp_sp_reward_wrapped = True
        fp.serve_unit_mix = serve_unit_mix_with_sp_reward
        pl.serve_unit_mix = serve_unit_mix_with_sp_reward

    print('JP unit fixes: conversion (exeType rules, five-key node), EX unchanged answer, '
          'warehouse records + rename, EX-bonus notice persistence, trust-coin Vgi7j68T reply, '
          'moogle pattern IDs + save repair, all-kigen ★ awakening, over-level EX Lv', flush=True)


def apply_deck_brave_shift(plaintext=None):
    import exvius_actions as ea
    from ffbe_state import State

    if not plaintext or State.player is None or State.player.mode == 'frozen':
        return
    req = ea._request(plaintext)
    if not isinstance(req, dict):
        return
    rows = req.get('5Eb0Rig6')
    if not isinstance(rows, list):
        return
    player = State.player
    settings = req.get('CN92arJK')
    setting = settings[0] if isinstance(settings, list) and settings and isinstance(settings[0], dict) else {}
    kind = str(setting.get('xBi3L6yR', '1'))
    if kind in ('2', '4'):
        party = player.special_party(kind)
    else:
        special = {'7': '7', '8': '8', '11': '11', '50': '11'}.get(kind)
        party = player.special_party(special) if special else player.data['party']
    decks = {str(d.get('id')): d for d in party.get('decks') or [] if isinstance(d, dict)}
    roster = {str(u.get('instance_id')): u for u in player.data.get('roster') or [] if isinstance(u, dict)}
    active_did = str(party.get('active_deck', ''))
    for row in rows:
        if not isinstance(row, dict):
            continue
        raw_shift = row.get('w1JG7i9j')
        if not isinstance(raw_shift, str):
            continue
        did = str(row.get('r21y0YzS'))
        deck = decks.get(did)
        if deck is None:
            continue
        member_ids = {str(m.get('instance_id')) for m in (deck.get('members') or [])
                      if isinstance(m, dict) and m.get('instance_id') is not None}
        parsed = {}
        for entry in raw_shift.split(','):
            entry = entry.strip()
            if not entry or ':' not in entry:
                continue
            iid, flag = entry.split(':', 1)
            iid, flag = iid.strip(), flag.strip()
            if iid in member_ids and flag in ('0', '1'):
                parsed[iid] = int(flag)
        if not parsed:
            continue
        deck_shift = deck.get('brave_shift')
        if not isinstance(deck_shift, dict):
            deck_shift = {}
            deck['brave_shift'] = deck_shift
        for stale_iid in [k for k in list(deck_shift) if k not in member_ids]:
            deck_shift.pop(stale_iid, None)
            player.dirty = True
        for iid, val in parsed.items():
            if deck_shift.get(iid) != val:
                deck_shift[iid] = val
                player.dirty = True
        if did == active_did:
            for iid, val in parsed.items():
                if iid in roster and int(roster[iid].get('brave_shift', 0)) != val:
                    roster[iid]['brave_shift'] = val
                    player.dirty = True


def install_brave_shift_persistence():
    import exvius_actions as ea
    import ffbe_player as fp
    import ffbe_pipeline as pl
    import player_state as ps
    from ffbe_state import State

    if not getattr(fp.apply_party_edit, '_jp_brave_shift_wrapped', False):
        orig_apply = fp.apply_party_edit

        def apply_party_edit(plaintext=None):
            res = orig_apply(plaintext)
            apply_deck_brave_shift(plaintext)
            return res

        apply_party_edit._jp_brave_shift_wrapped = True
        fp.apply_party_edit = apply_party_edit
        pl.apply_party_edit = apply_party_edit

    if not getattr(ps.PlayerState._deck_rows, '_jp_brave_shift_wrapped', False):
        orig_deck_rows = ps.PlayerState._deck_rows

        def _deck_rows(self, party=None):
            rows = orig_deck_rows(self, party)
            p_obj = self.data['party'] if party is None else party
            decks = {str(d.get('id')): d for d in (p_obj.get('decks') or []) if isinstance(d, dict)}
            roster = {str(u['instance_id']): u for u in self.data.get('roster') or [] if isinstance(u, dict)}
            for row in rows:
                if not isinstance(row, dict):
                    continue
                deck = decks.get(str(row.get('r21y0YzS')))
                if not isinstance(deck, dict):
                    continue
                deck_shift = deck.get('brave_shift')
                if isinstance(deck_shift, dict) and deck_shift:
                    row['w1JG7i9j'] = ','.join(
                        f"{m['instance_id']}:{int(deck_shift[str(m['instance_id'])]) if str(m['instance_id']) in deck_shift else int(roster.get(str(m['instance_id']), {}).get('brave_shift', 0))}"
                        for m in (deck.get('members') or [])
                    )
            return rows

        _deck_rows._jp_brave_shift_wrapped = True
        ps.PlayerState._deck_rows = _deck_rows

    orig_load = ea.HANDLERS.get('Q7jV6pno')
    if callable(orig_load) and not getattr(orig_load, '_jp_brave_shift_wrapped', False):
        def party_load(spec, req):
            res = orig_load(spec, req)
            if (isinstance(res, dict) and '0wV1vDmK' in res
                    and not res.get('bCf65yoK') and not res.get('error')
                    and State.player is not None and State.player.mode != 'frozen' and isinstance(req, dict)):
                nodes = req.get('b7Ay4Ju8')
                node = nodes[0] if isinstance(nodes, list) and nodes and isinstance(nodes[0], dict) else {}
                raw_kind = str(node.get('xBi3L6yR', '1'))
                did = str(node.get('r21y0YzS', '0'))
                special = {'4': '4', '7': '7', '8': '8', '11': '11', '50': '11'}.get(raw_kind)
                party = State.player.special_party(special) if special else State.player.data['party']
                deck = next((d for d in party.get('decks') or [] if str(d.get('id')) == did), None)
                if isinstance(deck, dict) and 'brave_shift' in deck:
                    deck.pop('brave_shift', None)
                    State.player.dirty = True
            return res

        party_load._jp_brave_shift_wrapped = True
        ea.HANDLERS['Q7jV6pno'] = party_load
