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

UNIT_A = '1796000000101'
UNIT_B = '1796000000102'
UNIT_C = '1796000000103'
UNIT_DELETED = '1796000000999'

EQUIP_A = '403044000'
EQUIP_B = '404002700'
MAT_A = '504200100'
MAT_B = '504200200'
VC_A = '1110001'
VC_B = '1110002'
VC_MASTER_A = '900020101'
VC_MASTER_B = '900020102'


def _run(case: str) -> None:
    env = dict(os.environ)
    env['MST_DIR'] = str(STATIC / 'mst_decoded')
    env['TEXT_DIR'] = str(STATIC / 'text_decoded')
    env.pop('PYTHONPATH', None)
    res = subprocess.run([sys.executable, '-I', '-X', 'utf8', str(FILE), '--case', case],
                         capture_output=True, text=True, encoding='utf-8', errors='replace',
                         env=env, cwd=str(ROOT))
    if res.returncode != 0:
        raise AssertionError((res.stdout or '') + (res.stderr or ''))


def test_register_favorite_full_loadout_and_bs_form():
    _run('register_full')


def test_login_groups_restore_favorite_equips():
    _run('login_restore')


def test_shared_single_equip_across_favorites_no_over_equip():
    _run('shared_single')


def test_mixed_batch_party_0_1_8():
    _run('mixed_batch')


def test_clear_favorite_removes_entry_and_emits_empty_update():
    _run('clear_favorite')


def test_legacy_save_and_deleted_roster_unit_filtering():
    _run('legacy_and_deleted')


def test_two_units_single_row_wire_format():
    _run('two_units_one_row')


def test_single_form_overwrite_clears_previous_bs_form():
    _run('single_form_overwrite')


def test_dangling_filter_and_coherence_pipes():
    _run('dangling_and_coherence')


def _boot():
    import site
    sys.path.append(site.getusersitepackages())
    sys.path[:0] = [str(ROOT / 'build/engine_overlay'), str(ENGINE)]
    import capture_server as cs
    import exvius_actions as ea
    import ffbe_player as fp
    import jp_compat
    import jp_equip_grow
    import player_state as ps

    ps.MST_DIR = str(STATIC / 'mst_decoded')
    fp.MST_DIR = str(STATIC / 'mst_decoded')
    fp.DATA_ROOT = str(ROOT / 'build/out/jp_offline/engine')
    jp_compat.install(cs)
    jp_equip_grow.install()
    return ea, fp, ps


def _make_player(ps, *, equip_count_a=1, equip_count_b=1):
    state = ps.default_state()
    state['roster'] = [
        {'instance_id': uid, 'master_id': 100000001, 'level': 120, 'exp': 0,
         'total_exp': 0, 'lb_level': 1, 'lb_exp': 0, 'rarity': 7,
         'granted_rarity': 7, 'nv_ex_level': 0, 'name': 'u' + uid[-1]}
        for uid in (UNIT_A, UNIT_B, UNIT_C)
    ]
    party = state.setdefault('party', {})
    party['decks'] = [{'id': 0, 'name': 'NORMAL', 'members': [
        {'member_type': 0, 'disp_order': 0, 'instance_id': UNIT_A},
        {'member_type': 1, 'disp_order': 1, 'instance_id': UNIT_B},
    ]}]
    party['active_deck'] = 0
    inv = state.setdefault('inventory', {})
    inv['equipment'] = [
        {'item_id': EQUIP_A, 'count': equip_count_a},
        {'item_id': EQUIP_B, 'count': equip_count_b},
    ]
    inv['items'] = [
        {'item_type': 22, 'item_id': MAT_A, 'count': 1},
        {'item_type': 22, 'item_id': MAT_B, 'count': 1},
    ]
    state['vision_cards'] = [
        {'user_vc_id': VC_A, 'vc_id': VC_MASTER_A, 'level': 1},
        {'user_vc_id': VC_B, 'vc_id': VC_MASTER_B, 'level': 1},
    ]
    player = ps.PlayerState(state, mode='live')
    player.special_party('8')['decks'][0]['members'] = [
        {'member_type': 0, 'disp_order': 0, 'instance_id': UNIT_C},
    ]
    return player


def _slots_str(gear: dict[int, str]) -> str:
    return '@'.join('%d-%s' % (i, gear.get(i, '0')) for i in range(1, 7))


def _mat_str(mats: list[str]) -> str:
    return '@'.join('%d-%s' % (i + 1, m) for i, m in enumerate(mats))


def _equip_req_row(uid, ptype, *, deck=None, gear=None, shift_gear=None,
                   mats=None, shift_mats=None, vc='0-0', shift_vc=None, skin=None):
    eq = _slots_str(gear or {})
    mt = _mat_str(mats if mats is not None else ['0', '0', '0', '0'])
    card = vc
    if shift_gear is not None or shift_mats is not None or shift_vc is not None:
        eq += '|' + _slots_str(shift_gear or {})
        mt += '|' + _mat_str(shift_mats if shift_mats is not None else ['0', '0', '0', '0'])
        card = (vc or '0-0') + '|' + (shift_vc or '0-0')
    row = {
        'xBi3L6yR': str(ptype),
        'r21y0YzS': str(('0' if str(ptype) == '0' else uid) if deck is None else deck),
        '93Y6evuT': f'{uid}:{eq}',
        '80NUYFMJ': f'{uid}:{mt}',
        'nQ1iAGf3': f'{uid}:{card}',
    }
    if skin is not None:
        row['2c8nqLrM'] = f'{uid}:{skin}'
    return row


def _case_register_full():
    ea, fp, ps = _boot()
    p = _make_player(ps)
    fp.State.player = p

    row = _equip_req_row(
        UNIT_A, '0',
        gear={1: EQUIP_A},
        shift_gear={2: EQUIP_B},
        mats=[MAT_A, '0', '0', '0'],
        shift_mats=['0', MAT_B, '0', '0'],
        vc=f'1-{VC_A}',
        shift_vc=f'1-{VC_B}',
        skin='101|102',
    )
    out = ea.HANDLERS['pB3st6Tg']({}, {'Er92Kdhm': [row]})
    assert p.dirty is True
    stored = (p.data.get('favorite_equips') or {}).get(UNIT_A)
    assert isinstance(stored, dict), p.data.get('favorite_equips')
    assert stored['equipment']['1'] == EQUIP_A
    assert stored['shift_equipment']['2'] == EQUIP_B
    assert stored['materia'][0] == MAT_A
    assert stored['shift_materia'][1] == MAT_B
    assert stored['vision_card'] == f'1-{VC_A}'
    assert stored['shift_vision_card'] == f'1-{VC_B}'
    assert stored['skin_id'] == '101|102'

    updates = out.get('6tF80IJz')
    assert isinstance(updates, list) and len(updates) == 1, out.keys()
    u = updates[0]
    assert u['og2GHy49'] == UNIT_A
    assert u['r21y0YzS'] == UNIT_A
    assert f'1-{EQUIP_A}' in u['93Y6evuT'] and f'|1-0@2-{EQUIP_B}' in u['93Y6evuT'], u['93Y6evuT']
    assert f'1-{MAT_A}' in u['80NUYFMJ'] and f'|1-0@2-{MAT_B}' in u['80NUYFMJ'], u['80NUYFMJ']
    assert u['nQ1iAGf3'] == f'1-{VC_A}', u['nQ1iAGf3']
    assert '|' not in u['nQ1iAGf3'], u['nQ1iAGf3']
    assert u['2c8nqLrM'] == '101|102', u['2c8nqLrM']

    # BS-only VC collapses to the shift card instead of emitting '0-0|1-VC_B'
    bs_only_out = ea.HANDLERS['pB3st6Tg']({}, {'Er92Kdhm': [
        _equip_req_row(
            UNIT_B, '0',
            gear={},
            shift_gear={1: EQUIP_B},
            vc='0-0',
            shift_vc=f'1-{VC_B}',
        ),
    ]})
    bs_updates = bs_only_out.get('6tF80IJz')
    assert isinstance(bs_updates, list) and len(bs_updates) == 1
    assert bs_updates[0]['nQ1iAGf3'] == f'1-{VC_B}', bs_updates[0]['nQ1iAGf3']
    assert '|' not in bs_updates[0]['nQ1iAGf3']

    # Normal party / roster must remain untouched
    assert 'deck_equips' not in p.data['party']
    roster_a = next(u for u in p.data['roster'] if u['instance_id'] == UNIT_A)
    assert not roster_a.get('equipment')

    # apply_to_reply for pB3st6Tg keeps 6tF80IJz and drops mode=0 full tag 6Zt0dqzu
    replied = p.apply_to_reply(out, reply_id='pB3st6Tg')
    assert '6tF80IJz' in replied and len(replied['6tF80IJz']) == 1
    assert '6Zt0dqzu' not in replied


def _case_login_restore():
    ea, fp, ps = _boot()
    p = _make_player(ps)
    fp.State.player = p

    row = _equip_req_row(
        UNIT_A, '0',
        gear={1: EQUIP_A},
        shift_gear={1: EQUIP_B},
        mats=[MAT_A, '0', '0', '0'],
        vc=f'1-{VC_A}',
        shift_vc=f'1-{VC_B}',
        skin='205',
    )
    ea.HANDLERS['pB3st6Tg']({}, {'Er92Kdhm': [row]})

    # Simulate restart by reloading PlayerState from saved dict
    reloaded = ps.PlayerState(dict(p.data), mode='live')
    groups = reloaded.groups()
    fav_rows = groups.get('6Zt0dqzu')
    assert isinstance(fav_rows, list) and len(fav_rows) == 1, groups.keys()
    r = fav_rows[0]
    assert r['og2GHy49'] == UNIT_A
    assert r['r21y0YzS'] == UNIT_A
    assert f'1-{EQUIP_A}' in r['93Y6evuT'] and f'|1-{EQUIP_B}' in r['93Y6evuT']
    assert f'1-{MAT_A}' in r['80NUYFMJ']
    assert r['nQ1iAGf3'] == f'1-{VC_A}', r['nQ1iAGf3']
    assert '|' not in r['nQ1iAGf3'], r['nQ1iAGf3']
    assert r['2c8nqLrM'] == '205'

    # Login/user-info reply carries 6Zt0dqzu
    login_reply = reloaded.apply_to_reply({'LhVz6aD2': [{}]}, reply_id='login')
    assert login_reply.get('6Zt0dqzu') == fav_rows


def _case_shared_single():
    ea, fp, ps = _boot()
    p = _make_player(ps, equip_count_a=1, equip_count_b=1)
    fp.State.player = p

    # Same single copy of EQUIP_A, MAT_A, VC_A registered on both UNIT_A and UNIT_B favorites
    rows = [
        _equip_req_row(UNIT_A, '0', gear={1: EQUIP_A}, mats=[MAT_A, '0', '0', '0'], vc=f'1-{VC_A}'),
        _equip_req_row(UNIT_B, '0', gear={1: EQUIP_A}, mats=[MAT_A, '0', '0', '0'], vc=f'1-{VC_A}'),
    ]
    out = ea.HANDLERS['pB3st6Tg']({}, {'Er92Kdhm': rows})
    favs = p.data.get('favorite_equips') or {}
    assert favs[UNIT_A]['equipment']['1'] == EQUIP_A
    assert favs[UNIT_B]['equipment']['1'] == EQUIP_A
    assert len(out.get('6tF80IJz') or []) == 2

    # Normal party (1) and DV party (8) can still equip EQUIP_A once each without interference
    out2 = ea.HANDLERS['pB3st6Tg']({}, {'Er92Kdhm': [
        _equip_req_row(UNIT_A, '1', deck='0', gear={1: EQUIP_A}),
        _equip_req_row(UNIT_C, '8', deck='0', gear={1: EQUIP_A}),
    ]})
    assert '6tF80IJz' not in out2
    normal_a = p.data['party']['deck_equips']['0'][UNIT_A]
    dv_c = p.special_party('8')['deck_equips']['0'][UNIT_C]
    assert normal_a['equipment']['1'] == EQUIP_A
    assert dv_c['equipment']['1'] == EQUIP_A
    assert favs[UNIT_A]['equipment']['1'] == EQUIP_A
    assert favs[UNIT_B]['equipment']['1'] == EQUIP_A

    # Normal party still enforces over_equip (two units cannot share 1 copy in party 1)
    before_fav = dict(favs[UNIT_C]) if UNIT_C in favs else None
    ea.HANDLERS['pB3st6Tg']({}, {'Er92Kdhm': [
        _equip_req_row(UNIT_B, '1', deck='0', gear={1: EQUIP_A}),
        _equip_req_row(UNIT_C, '0', gear={1: EQUIP_B}),
    ]})
    # Atomic refusal: party 1 over_equip rejects whole batch including UNIT_C favorite update
    assert (p.data['party']['deck_equips']['0'].get(UNIT_B, {}).get('equipment') or {}).get('1') != EQUIP_A
    assert (favs.get(UNIT_C) or None) == before_fav


def _case_mixed_batch():
    ea, fp, ps = _boot()
    p = _make_player(ps, equip_count_a=1, equip_count_b=1)
    fp.State.player = p

    out = ea.HANDLERS['pB3st6Tg']({}, {'Er92Kdhm': [
        _equip_req_row(UNIT_A, '0', gear={1: EQUIP_A}, skin='77'),
        _equip_req_row(UNIT_B, '1', deck='0', gear={2: EQUIP_B}),
        _equip_req_row(UNIT_C, '8', deck='0', gear={3: EQUIP_A}),
    ]})
    assert p.data['favorite_equips'][UNIT_A]['equipment']['1'] == EQUIP_A
    assert p.data['favorite_equips'][UNIT_A]['skin_id'] == 77
    assert p.data['party']['deck_equips']['0'][UNIT_B]['equipment']['2'] == EQUIP_B
    assert p.special_party('8')['deck_equips']['0'][UNIT_C]['equipment']['3'] == EQUIP_A
    assert len(out.get('6tF80IJz') or []) == 1
    assert out['6tF80IJz'][0]['og2GHy49'] == UNIT_A
    assert out['6tF80IJz'][0]['r21y0YzS'] == UNIT_A

    replied = p.apply_to_reply(out, reply_id='pB3st6Tg')
    assert '6tF80IJz' in replied and '6Zt0dqzu' not in replied
    assert 'TJ9eL80N' in replied and 'VE7KZ8CY' in replied


def _case_clear_favorite():
    ea, fp, ps = _boot()
    p = _make_player(ps)
    fp.State.player = p

    ea.HANDLERS['pB3st6Tg']({}, {'Er92Kdhm': [
        _equip_req_row(
            UNIT_A, '0',
            gear={1: EQUIP_A},
            shift_gear={1: EQUIP_B},
            mats=[MAT_A, '0', '0', '0'],
            shift_mats=['0', MAT_B, '0', '0'],
            vc=f'1-{VC_A}',
            shift_vc=f'1-{VC_B}',
            skin='101|102',
        ),
    ]})
    assert UNIT_A in p.data['favorite_equips']

    p.dirty = False
    clear_out = ea.HANDLERS['pB3st6Tg']({}, {'Er92Kdhm': [
        _equip_req_row(
            UNIT_A, '0',
            gear={},
            shift_gear={},
            mats=['0', '0', '0', '0'],
            shift_mats=['0', '0', '0', '0'],
            vc='0-0',
            shift_vc='0-0',
            skin='0|0',
        ),
    ]})
    assert p.dirty is True
    assert UNIT_A not in p.data['favorite_equips']
    updates = clear_out.get('6tF80IJz')
    assert isinstance(updates, list) and len(updates) == 1
    assert updates[0]['og2GHy49'] == UNIT_A
    assert updates[0]['r21y0YzS'] == UNIT_A
    assert updates[0]['93Y6evuT'] == '1-0@2-0@3-0@4-0@5-0@6-0|1-0@2-0@3-0@4-0@5-0@6-0'
    assert updates[0]['nQ1iAGf3'] == '0-0', updates[0]['nQ1iAGf3']
    assert '|' not in updates[0]['nQ1iAGf3']
    assert updates[0]['2c8nqLrM'] == '0|0'
    assert '6Zt0dqzu' not in p.groups()

    # Clearing a unit that has no favorite entry emits nothing and stays clean
    p.dirty = False
    noop_out = ea.HANDLERS['pB3st6Tg']({}, {'Er92Kdhm': [
        _equip_req_row(UNIT_B, '0', gear={}, mats=['0', '0', '0', '0'], vc='0-0', skin='0'),
    ]})
    assert p.dirty is False
    assert '6tF80IJz' not in noop_out


def _case_legacy_and_deleted():
    ea, fp, ps = _boot()
    p = _make_player(ps)
    fp.State.player = p

    # Legacy save without favorite_equips key
    assert 'favorite_equips' not in p.data
    groups_legacy = p.groups()
    assert '6Zt0dqzu' not in groups_legacy

    # Deleted roster unit left in favorite_equips must be filtered out
    p.data['favorite_equips'] = {
        UNIT_A: {'equipment': {'1': EQUIP_A}, 'materia': ['0', '0', '0', '0'], 'vision_card': ''},
        UNIT_DELETED: {'equipment': {'1': EQUIP_B}, 'materia': ['0', '0', '0', '0'], 'vision_card': ''},
    }
    groups_filtered = p.groups()
    fav_rows = groups_filtered.get('6Zt0dqzu')
    assert isinstance(fav_rows, list) and [r['og2GHy49'] for r in fav_rows] == [UNIT_A]
    assert fav_rows[0]['r21y0YzS'] == UNIT_A

    # drop_units also cleans up favorite_equips
    p.drop_units([UNIT_A])
    assert UNIT_A not in p.data['favorite_equips']
    assert '6Zt0dqzu' not in p.groups()


def _case_two_units_one_row():
    ea, fp, ps = _boot()
    p = _make_player(ps, equip_count_a=1, equip_count_b=1)
    fp.State.player = p

    row = {
        'xBi3L6yR': '0',
        'r21y0YzS': '0;0',
        '93Y6evuT': f'{UNIT_A}:{_slots_str({1: EQUIP_A})};{UNIT_B}:{_slots_str({2: EQUIP_B})}|{_slots_str({1: EQUIP_A})}',
        '80NUYFMJ': f'{UNIT_A}:{_mat_str([MAT_A, "0", "0", "0"])};{UNIT_B}:{_mat_str(["0", MAT_B, "0", "0"])}|{_mat_str(["0", "0", "0", "0"])}',
        'nQ1iAGf3': f'{UNIT_A}:1-{VC_A};{UNIT_B}:1-{VC_A}|1-{VC_B}',
        '2c8nqLrM': f'{UNIT_A}:11;{UNIT_B}:22|23',
    }
    out = ea.HANDLERS['pB3st6Tg']({}, {'Er92Kdhm': [row]})
    favs = p.data.get('favorite_equips') or {}
    assert favs[UNIT_A]['equipment']['1'] == EQUIP_A
    assert favs[UNIT_A]['vision_card'] == f'1-{VC_A}'
    assert favs[UNIT_B]['equipment']['2'] == EQUIP_B
    assert favs[UNIT_B]['shift_equipment']['1'] == EQUIP_A
    assert favs[UNIT_B]['shift_vision_card'] == f'1-{VC_B}'

    updates = {r['og2GHy49']: r for r in (out.get('6tF80IJz') or [])}
    assert set(updates) == {UNIT_A, UNIT_B}
    assert updates[UNIT_A]['r21y0YzS'] == UNIT_A
    assert updates[UNIT_A]['nQ1iAGf3'] == f'1-{VC_A}'
    assert updates[UNIT_B]['r21y0YzS'] == UNIT_B
    assert updates[UNIT_B]['nQ1iAGf3'] == f'1-{VC_A}'
    assert '|' not in updates[UNIT_A]['nQ1iAGf3']
    assert '|' not in updates[UNIT_B]['nQ1iAGf3']


def _case_single_form_overwrite():
    ea, fp, ps = _boot()
    p = _make_player(ps)
    fp.State.player = p

    ea.HANDLERS['pB3st6Tg']({}, {'Er92Kdhm': [
        _equip_req_row(
            UNIT_A, '0',
            gear={1: EQUIP_A},
            shift_gear={2: EQUIP_B},
            mats=[MAT_A, '0', '0', '0'],
            shift_mats=['0', MAT_B, '0', '0'],
            vc=f'1-{VC_A}',
            shift_vc=f'1-{VC_B}',
            skin='101|102',
        ),
    ]})
    assert 'shift_equipment' in p.data['favorite_equips'][UNIT_A]

    # Single-form overwrite replaces the whole entry instead of keeping old shift_* fields
    ow_out = ea.HANDLERS['pB3st6Tg']({}, {'Er92Kdhm': [
        _equip_req_row(
            UNIT_A, '0',
            gear={1: EQUIP_A},
            mats=['0', '0', '0', '0'],
            vc='0-0',
            skin='55',
        ),
    ]})
    stored = p.data['favorite_equips'][UNIT_A]
    assert 'shift_equipment' not in stored
    assert 'shift_materia' not in stored
    assert not stored.get('shift_vision_card')
    assert stored['equipment']['1'] == EQUIP_A
    assert stored['skin_id'] == 55
    ow_row = ow_out['6tF80IJz'][0]
    assert '|' not in ow_row['93Y6evuT']
    assert ow_row['nQ1iAGf3'] == '0-0'

    # Single-form all-zero request removes the BS favorite entry cleanly
    ea.HANDLERS['pB3st6Tg']({}, {'Er92Kdhm': [
        _equip_req_row(
            UNIT_A, '0',
            gear={1: EQUIP_A},
            shift_gear={2: EQUIP_B},
            vc=f'1-{VC_A}',
            shift_vc=f'1-{VC_B}',
        ),
    ]})
    p.dirty = False
    clear_out = ea.HANDLERS['pB3st6Tg']({}, {'Er92Kdhm': [
        _equip_req_row(UNIT_A, '0', gear={}, mats=['0', '0', '0', '0'], vc='0-0', skin='0'),
    ]})
    assert p.dirty is True
    assert UNIT_A not in p.data['favorite_equips']
    u = clear_out['6tF80IJz'][0]
    assert u['93Y6evuT'] == '1-0@2-0@3-0@4-0@5-0@6-0'
    assert u['nQ1iAGf3'] == '0-0'
    assert '|' not in u['nQ1iAGf3']
    assert '6Zt0dqzu' not in p.groups()


def _case_dangling_and_coherence():
    ea, fp, ps = _boot()
    import jp_equip_grow as jeg
    import jp_unit_fixes as juf

    p = _make_player(ps, equip_count_a=1, equip_count_b=1)
    fp.State.player = p

    # Custom equip IDs for migration / deletion tests
    valid_cid = str(jeg.CUSTOM_OFFSET + 1)
    legacy_cid = str(valid_cid and int(valid_cid) - jeg.LEGACY_CUSTOM_DELTA)
    dangling_cid = str(jeg.CUSTOM_OFFSET + 99)
    p.data['exvius_equip_grow'] = {
        'custom': {
            legacy_cid: {'base_item_id': EQUIP_A, 'ex_learn': '1001,0,0'},
        },
        'custom_seq': 1,
    }
    p.data['favorite_equips'] = {
        UNIT_A: {
            'equipment': {'1': EQUIP_A, '2': EQUIP_B, '3': dangling_cid},
            'materia': [MAT_A, MAT_B, '0', '0'],
            'vision_card': f'1-{VC_A}',
            'shift_vision_card': f'1-{VC_B}',
        },
        UNIT_B: {
            'equipment': {'1': EQUIP_A, '2': legacy_cid},
            'materia': ['0', '0', '0', '0'],
            'vision_card': f'1-{VC_A}',
        },
    }

    # Remove EQUIP_B, MAT_B, VC_A from ownership while keeping 1 copy of EQUIP_A shared on UNIT_A & UNIT_B
    p.data['inventory']['equipment'] = [
        r for r in p.data['inventory']['equipment'] if str(r.get('item_id')) != EQUIP_B
    ]
    p.data['inventory']['items'] = [
        r for r in p.data['inventory']['items'] if str(r.get('item_id')) != MAT_B
    ]
    p.data['vision_cards'] = [
        c for c in p.data['vision_cards'] if str(c.get('user_vc_id')) != VC_A
    ]

    # Even BEFORE scrubbing, favorite_equip_rows filters dangling IDs and preserves shared single EQUIP_A
    emitted = {r['og2GHy49']: r for r in juf.favorite_equip_rows(p)}
    assert f'1-{EQUIP_A}' in emitted[UNIT_A]['93Y6evuT']
    assert EQUIP_B not in emitted[UNIT_A]['93Y6evuT']
    assert dangling_cid not in emitted[UNIT_A]['93Y6evuT']
    assert f'1-{MAT_A}' in emitted[UNIT_A]['80NUYFMJ']
    assert MAT_B not in emitted[UNIT_A]['80NUYFMJ']
    assert emitted[UNIT_A]['nQ1iAGf3'] == f'1-{VC_B}', emitted[UNIT_A]['nQ1iAGf3']
    assert '|' not in emitted[UNIT_A]['nQ1iAGf3']
    assert f'1-{EQUIP_A}' in emitted[UNIT_B]['93Y6evuT']
    assert emitted[UNIT_B]['nQ1iAGf3'] == '0-0', emitted[UNIT_B]['nQ1iAGf3']

    # scrub_unowned_vision_cards cleans favorite_equips in place
    cleared = jeg.scrub_unowned_vision_cards(p.data)
    assert cleared >= 2
    assert p.data['favorite_equips'][UNIT_A]['vision_card'] == ''
    assert p.data['favorite_equips'][UNIT_A]['shift_vision_card'] == f'1-{VC_B}'
    assert p.data['favorite_equips'][UNIT_B]['vision_card'] == ''

    # migrate_legacy_custom_ids remaps legacy custom ID in favorite_equips
    migrated = jeg.migrate_legacy_custom_ids(p.data)
    assert migrated > 0
    assert p.data['favorite_equips'][UNIT_B]['equipment']['2'] == valid_cid

    # _finish_run clearing a custom ID removes it from favorite_equips
    p.data['exvius_equip_grow']['run'] = {
        'custom_id': valid_cid,
        'base_item_id': EQUIP_A,
        'ex_learn': '0,0,0',
        'before_ex_learn': '0,0,0',
    }
    deleted = jeg._finish_run(p, keep_before=False)
    assert deleted is True
    assert p.data['favorite_equips'][UNIT_B]['equipment']['2'] == '0'

    # _normalise quarantines unknown equipment in favorite_equips without inflating inventory floor
    unknown_id = '999999999'
    p.data['favorite_equips'][UNIT_A]['equipment']['4'] = unknown_id
    bag_before = {str(r['item_id']): int(r['count']) for r in p.data['inventory']['equipment']}
    normalised = ps._normalise(p.data)
    assert normalised['favorite_equips'][UNIT_A]['equipment']['4'] == '0'
    bag_after = {str(r['item_id']): int(r['count']) for r in normalised['inventory']['equipment']}
    assert bag_after == bag_before
    assert any(
        rec.get('path') == ['favorite_equips', UNIT_A] and rec.get('id') == unknown_id
        for rec in (normalised.get(jeg.ORPHAN_EQUIP_KEY) or [])
    )


if __name__ == '__main__':
    case = sys.argv[sys.argv.index('--case') + 1] if '--case' in sys.argv else ''
    {
        'register_full': _case_register_full,
        'login_restore': _case_login_restore,
        'shared_single': _case_shared_single,
        'mixed_batch': _case_mixed_batch,
        'clear_favorite': _case_clear_favorite,
        'legacy_and_deleted': _case_legacy_and_deleted,
        'two_units_one_row': _case_two_units_one_row,
        'single_form_overwrite': _case_single_form_overwrite,
        'dangling_and_coherence': _case_dangling_and_coherence,
    }[case]()
