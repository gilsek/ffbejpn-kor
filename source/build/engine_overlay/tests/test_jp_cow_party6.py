from __future__ import annotations

import os
import pathlib
import subprocess
import sys

ROOT = pathlib.Path(__file__).resolve().parents[3]
ENGINE = pathlib.Path(os.environ.get('EXVIUS_ENGINE_SERVER')
                      or (ROOT.parent / 'ffbe_offline_modfix/upstream/source/server'))
STATIC = ROOT / 'build/out/jp_offline/engine/static'
FILE = pathlib.Path(__file__).resolve()

UNITS = ['1796000000001', '1796000000002', '1796000000003',
         '1796000000004', '1796000000005', '1796000000006']


def _run(case: str) -> None:
    env = dict(os.environ)
    env['MST_DIR'] = str(STATIC / 'mst_decoded')
    env['TEXT_DIR'] = str(STATIC / 'text_decoded')
    env.pop('PYTHONPATH', None)
    res = subprocess.run([sys.executable, '-I', '-X', 'utf8', str(FILE), '--case', case],
                         capture_output=True, text=True, env=env, cwd=str(ROOT))
    if res.returncode != 0:
        raise AssertionError((res.stdout or '') + (res.stderr or ''))


def test_cow_party_decks_padded_to_16_at_login():
    _run('padding')


def test_cow_party_accepts_sixth_member_on_save_and_load():
    _run('save_load')


def test_dark_visions_six_member_template_loads_into_cow_with_six():
    _run('template')


def test_cow_party_equipment_saves_and_is_served_back():
    _run('equip')


def test_equipment_of_party_8_and_normal_party_is_unchanged():
    _run('equip_regression')


def _boot():
    import site
    sys.path.append(site.getusersitepackages())
    sys.path[:0] = [str(ROOT / 'build/engine_overlay'), str(ENGINE)]
    import capture_server as cs
    import exvius_actions as ea
    import ffbe_player as fp
    import jp_compat
    import player_state as ps

    ps.MST_DIR = str(STATIC / 'mst_decoded')
    fp.MST_DIR = str(STATIC / 'mst_decoded')
    fp.DATA_ROOT = str(ROOT / 'build/out/jp_offline/engine')
    jp_compat.install(cs)
    return ea, ps


EQUIP_A = '403044000'
EQUIP_B = '404002700'


def _equip_player(ps):
    p = _player(ps)
    p.data.setdefault('inventory', {})['equipment'] = [
        {'item_id': EQUIP_A, 'count': 2}, {'item_id': EQUIP_B, 'count': 2}]
    p.data.setdefault('party', {}).setdefault('deck_equips', {})['0'] = {}
    p.special_party('11')['decks'][0]['members'] = _members(6)
    p.special_party('8')['decks'][0]['members'] = _members(6)
    return p


def _unit_row(uid, deck, gear, kind):
    slots = '@'.join('%d-%s' % (i + 1, gear.get(i + 1, '0')) for i in range(6))
    return {'xBi3L6yR': kind, 'r21y0YzS': deck,
            '93Y6evuT': uid + ':' + slots,
            '80NUYFMJ': uid + ':1-0@2-0@3-0@4-0',
            'nQ1iAGf3': uid + ':0-0', '2c8nqLrM': uid + ':0'}


def _case_equip():
    _, ps = _boot()
    import ffbe_player as fp
    import jp_equip_grow
    import exvius_actions as ea
    jp_equip_grow.install()
    p = _equip_player(ps)
    fp.State.player = p
    ea.HANDLERS['pB3st6Tg']({}, {'Er92Kdhm': [_unit_row(UNITS[0], '0', {1: EQUIP_A, 3: EQUIP_B}, '11')]})
    stored = (p.special_party('11').get('deck_equips') or {}).get('0') or {}
    got = stored.get(UNITS[0], {}).get('equipment')
    assert got and got.get('1') == EQUIP_A and got.get('3') == EQUIP_B, got
    served = {r['og2GHy49']: r for r in p.special_party_groups('11')['wc8vSHPS']}
    assert UNITS[0] in served, list(served)[:5]
    assert '1-%s' % EQUIP_A in served[UNITS[0]]['93Y6evuT'], served[UNITS[0]]['93Y6evuT']
    assert served[UNITS[0]]['r21y0YzS'] == '0'
    normal = (p.data['party'].get('deck_equips') or {}).get('0') or {}
    assert (normal.get(UNITS[0], {}).get('equipment') or {}).get('3') != EQUIP_B


def _case_equip_regression():
    _, ps = _boot()
    import ffbe_player as fp
    import jp_equip_grow
    import exvius_actions as ea
    jp_equip_grow.install()
    p = _equip_player(ps)
    fp.State.player = p
    ea.HANDLERS['pB3st6Tg']({}, {'Er92Kdhm': [
        _unit_row(UNITS[1], '0', {2: EQUIP_A}, '8'),
        _unit_row(UNITS[2], '0', {2: EQUIP_B}, '1')]})
    eight = (p.special_party('8').get('deck_equips') or {}).get('0') or {}
    assert (eight.get(UNITS[1], {}).get('equipment') or {}).get('2') == EQUIP_A, eight
    eleven = (p.special_party('11').get('deck_equips') or {}).get('0') or {}
    assert UNITS[1] not in eleven, eleven
    one = (p.data['party'].get('deck_equips') or {}).get('0') or {}
    assert (one.get(UNITS[2], {}).get('equipment') or {}).get('2') == EQUIP_B, one
    roster = {u['instance_id']: u for u in p.data['roster']}
    assert (roster[UNITS[2]].get('equipment') or {}).get('2') == EQUIP_B


def _player(ps):
    state = ps.default_state()
    roster = state.setdefault('roster', [])
    roster.clear()
    for iid in UNITS:
        roster.append({'instance_id': iid, 'master_id': 100000001, 'level': 120, 'rarity': 7,
                       'granted_rarity': 7, 'nv_ex_level': 0, 'name': 'u' + iid[-1]})
    party = state.setdefault('party', {})
    party['decks'] = [{'id': 0, 'name': 'NORMAL', 'members': [
        {'member_type': 0, 'disp_order': 0, 'instance_id': UNITS[0]}]}]
    party['active_deck'] = 0
    return ps.PlayerState(state, mode='live')


def _members(count):
    return [{'member_type': 0 if i == 0 else 1, 'disp_order': i, 'instance_id': UNITS[i]}
            for i in range(count)]


def _triples(members):
    return ','.join('%d:%d:%s' % (m['member_type'], m['disp_order'], m['instance_id']) for m in members)


def _slot(members, *, kind='11', slot_type='8', slot='0', deck='0'):
    return {
        'o0T4S52k': slot_type,
        'YLi31qam': slot,
        'xBi3L6yR': kind,
        'r21y0YzS': deck,
        'G4L0YIB2': 'SIX',
        '2A6fYiEC': _triples(members),
        'w1JG7i9j': '',
        'XZ4Kh7Ic': '',
    }


def _case_padding():
    _, ps = _boot()
    p = _player(ps)
    ids = [int(d['id']) for d in p.special_party('11')['decks']]
    assert ids == list(range(16)), ids
    assert [int(d['id']) for d in p.special_party('8')['decks']] == list(range(16))


def _case_save_load():
    ea, ps = _boot()
    p = _player(ps)
    import ffbe_player as fp
    fp.State.player = p
    slot = _slot(_members(6))
    out = ea.HANDLERS['CE98eghN']({}, {'b7Ay4Ju8': [slot]})
    assert len(out['0wV1vDmK'][0]['52W9gGbR'].split(',')) == 6, out['0wV1vDmK'][0]
    p.special_party('11')['decks'][0]['members'] = _members(1)
    out = ea.HANDLERS['Q7jV6pno']({}, {'b7Ay4Ju8': [{
        'o0T4S52k': slot['o0T4S52k'], 'YLi31qam': slot['YLi31qam'],
        'xBi3L6yR': slot['xBi3L6yR'], 'r21y0YzS': slot['r21y0YzS']}]})
    members = p.special_party('11')['decks'][0]['members']
    assert len(members) == 6, members
    assert {m['disp_order'] for m in members} == set(range(6))
    assert len(out['0wV1vDmK'][0]['52W9gGbR'].split(',')) == 6


def _case_template():
    ea, ps = _boot()
    p = _player(ps)
    import ffbe_player as fp
    fp.State.player = p
    template = _slot(_members(6), kind='8', slot='3')
    ea.HANDLERS['CE98eghN']({}, {'b7Ay4Ju8': [template]})
    p.special_party('11')['decks'][0]['members'] = _members(1)
    ea.HANDLERS['Q7jV6pno']({}, {'b7Ay4Ju8': [{
        'o0T4S52k': template['o0T4S52k'], 'YLi31qam': template['YLi31qam'],
        'xBi3L6yR': '11', 'r21y0YzS': '0'}]})
    members = p.special_party('11')['decks'][0]['members']
    assert len(members) == 6, members
    assert {m['instance_id'] for m in members} == set(UNITS)


if __name__ == '__main__':
    case = sys.argv[sys.argv.index('--case') + 1] if '--case' in sys.argv else ''
    {'padding': _case_padding, 'save_load': _case_save_load, 'template': _case_template,
     'equip': _case_equip, 'equip_regression': _case_equip_regression}[case]()
