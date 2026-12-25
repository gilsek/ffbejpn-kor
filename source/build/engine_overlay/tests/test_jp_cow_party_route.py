
import json
import os
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
ENGINE = Path(os.environ.get('EXVIUS_ENGINE_SERVER')
              or (ROOT.parent / 'ffbe_offline_modfix/upstream/source/server'))


def _static_candidates():
    if os.environ.get('EXVIUS_ENGINE_STATIC'):
        yield Path(os.environ['EXVIUS_ENGINE_STATIC'])
    yield ROOT / 'build/out/jp_offline/engine/static'
    try:
        common = subprocess.run(['git', '-C', str(ROOT), 'rev-parse', '--git-common-dir'],
                                capture_output=True, text=True, check=True).stdout.strip()
        main = Path(common if os.path.isabs(common) else ROOT / common).resolve().parent
        yield main / 'build/out/jp_offline/engine/static'
    except (OSError, subprocess.CalledProcessError):
        pass


STATIC = next((p for p in _static_candidates() if (p / 'mst_decoded/F_UNIT_MST.ndjson').is_file()), None)
if not (ENGINE / 'player_state.py').is_file():
    raise SystemExit('engine server source not found: ' + str(ENGINE))
if STATIC is None:
    raise SystemExit('JP master data not found (set EXVIUS_ENGINE_STATIC)')

os.environ['MST_DIR'] = str(STATIC / 'mst_decoded')
os.environ['TEXT_DIR'] = str(STATIC / 'text_decoded')
sys.path.insert(0, str(ENGINE))
sys.path.insert(0, str(ROOT / 'build/engine_overlay'))

import player_state as ps
import jp_cow_ui as cu

UNIT_A = '1796121200001'
UNIT_B = '1796409179082'
UNIT_C = '1796555012345'


def _player(*, cow_members=None, deck16_members=None):
    state = ps.default_state()
    roster = state.setdefault('roster', [])
    roster.clear()
    for iid, ex in ((UNIT_A, 2), (UNIT_B, 3), (UNIT_C, 1)):
        roster.append({'instance_id': iid, 'master_id': 100000001, 'level': 120, 'rarity': 7,
                       'granted_rarity': 7, 'nv_ex_level': ex, 'name': 'u' + iid[-2:]})
    party = state.setdefault('party', {})
    normal = party.setdefault('decks', [{'id': 0, 'name': 'Party 1', 'members': []}])
    normal[0]['members'] = [{'member_type': 0, 'disp_order': 0, 'instance_id': UNIT_C}]
    party['active_deck'] = 0
    special = party.setdefault('special', {})
    members = cow_members if cow_members is not None else [
        {'member_type': 0, 'disp_order': 0, 'instance_id': UNIT_A},
        {'member_type': 1, 'disp_order': 1, 'instance_id': UNIT_B},
    ]
    special['11'] = {
        'decks': [{'id': 0, 'name': '', 'members': [dict(m) for m in members]},
                  {'id': 1, 'name': '', 'members': []}],
        'active_deck': 0,
        'beast_decks': {},
        'user_edited': bool(cow_members),
    }
    decks8 = [{'id': i, 'name': '', 'members': []} for i in range(17)]
    decks8[0]['members'] = [{'member_type': 0, 'disp_order': 0, 'instance_id': UNIT_C}]
    if deck16_members:
        decks8[16]['members'] = [dict(m) for m in deck16_members]
    special['8'] = {'decks': decks8, 'active_deck': 0, 'beast_decks': {}}
    return ps.PlayerState(state, mode='live')


def test_cow_state_memory_is_gone():
    for name in ('cow_ctx_enter', 'cow_ctx_leave', 'cow_ctx_on', 'cow_party_node',
                 '_rewrite_cow_deck16_edit'):
        assert not hasattr(cu, name), name
    assert cu.handle(None, 'cow_ctx:on')['ok'] == 0
    assert cu.handle(None, 'cow_ctx:off')['ok'] == 0


def test_migrate_party11_deck0_into_deck16_once():
    old = [{'member_type': 0, 'disp_order': 0, 'instance_id': UNIT_B},
           {'member_type': 1, 'disp_order': 1, 'instance_id': UNIT_A}]
    player = _player(cow_members=old)
    special8 = player.data['party']['special']['8']
    assert cu._migrate_cow_party(player) is True
    assert [m['instance_id'] for m in special8['decks'][16]['members']] == [UNIT_B, UNIT_A]
    assert all(not d['members'] for d in special8['decks'][1:16])
    assert [m['instance_id'] for m in player.data['party']['special']['11']['decks'][0]['members']] == [UNIT_B, UNIT_A]
    assert cu._migrate_cow_party(player) is False
    assert [int(d['id']) for d in special8['decks']] == list(range(17))


def test_migrate_skips_when_deck16_is_filled():
    old16 = [{'member_type': 0, 'disp_order': 0, 'instance_id': UNIT_C}]
    cur = [{'member_type': 0, 'disp_order': 0, 'instance_id': UNIT_A},
           {'member_type': 1, 'disp_order': 1, 'instance_id': UNIT_B}]
    player = _player(cow_members=cur, deck16_members=old16)
    before = json.dumps(player.data['party']['special']['11'], sort_keys=True)
    assert cu._migrate_cow_party(player) is False
    assert json.dumps(player.data['party']['special']['11'], sort_keys=True) == before
    assert player.data['party']['special']['8']['decks'][16]['members'] == old16


def test_migrate_never_touches_dark_visions_decks():
    old = [{'member_type': 0, 'disp_order': 0, 'instance_id': UNIT_C}]
    player = _player(cow_members=old)
    special8 = player.data['party']['special']['8']
    dv0 = [dict(m) for m in special8['decks'][0]['members']]
    assert cu._migrate_cow_party(player) is True
    assert special8['decks'][0]['members'] == dv0
    assert all(not d['members'] for d in special8['decks'][1:16])
    assert [m['instance_id'] for m in special8['decks'][16]['members']] == [UNIT_C]


def test_ensure_cow_party_reads_special8_deck16():
    player = _player(deck16_members=[{'member_type': 0, 'disp_order': 0, 'instance_id': UNIT_B}])
    party = cu._ensure_cow_party(player)
    assert [m['instance_id'] for m in cu._cow_deck(party)['members']] == [UNIT_B]
    assert '8' in player.data['party']['special']


def test_ensure_cow_party_keeps_dark_visions_decks_untouched():
    player = _player(deck16_members=[{'member_type': 0, 'disp_order': 0, 'instance_id': UNIT_B}])
    special8 = player.data['party']['special']['8']
    before = [list(d['members']) for d in special8['decks'][:16]]
    party = cu._ensure_cow_party(player)
    assert [int(d['id']) for d in party['decks']] == list(range(17))
    assert [list(d['members']) for d in special8['decks'][:16]] == before
    assert all(not d['members'] for d in special8['decks'][1:16])
    cu._ensure_cow_party(player)
    assert [int(d['id']) for d in party['decks']] == list(range(17))


def test_party_slots_read_special8_deck16():
    player = _player(deck16_members=[
        {'member_type': 0, 'disp_order': 0, 'instance_id': UNIT_A},
        {'member_type': 1, 'disp_order': 1, 'instance_id': UNIT_B},
    ])
    player.data['party']['special']['8']['decks'][0]['members'] = [
        {'member_type': 0, 'disp_order': 0, 'instance_id': UNIT_C},
    ]
    name, max_ex, _power, slots = cu._party_slots(player)
    assert name == '파티 1'
    assert max_ex == 5
    assert slots[0]['name'] == 'u01'
    assert slots[1]['name'] == 'u82'
    assert slots[0]['instance_id'] == UNIT_A
    assert slots[1]['instance_id'] == UNIT_B
    assert slots[0]['member_type'] == 0
    assert slots[1]['member_type'] == 1


def test_party_slots_beast_id_from_beast_decks16_not_member():
    player = _player(deck16_members=[
        {'member_type': 0, 'disp_order': 0, 'instance_id': UNIT_A, 'beast_id': 999},
        {'member_type': 1, 'disp_order': 1, 'instance_id': UNIT_B, 'beast_id': 888},
    ])
    player.data['party']['special']['8']['beast_decks'] = {'16': [111, 222], '0': [333, 444]}
    _name, _ex, _power, slots = cu._party_slots(player)
    assert slots[0]['beast_id'] == 111
    assert slots[1]['beast_id'] == 222
    assert slots[2]['beast_id'] == 0


def test_applied_points_follow_special8_deck16():
    player = _player(deck16_members=[
        {'member_type': 0, 'disp_order': 0, 'instance_id': UNIT_A},
        {'member_type': 1, 'disp_order': 1, 'instance_id': UNIT_B},
    ])
    assert cu._party_ex_points(player) == 5
    deck = player.data['party']['special']['8']['decks'][16]
    deck['members'] = [m for m in deck['members'] if m['instance_id'] != UNIT_B]
    assert cu._party_ex_points(player) == 2
    player.data['party']['special']['8']['decks'][0]['members'] = [
        {'member_type': 0, 'disp_order': 0, 'instance_id': UNIT_B}]
    assert cu._party_ex_points(player) == 2


def test_ready_for_mission_serves_deck16_units():
    doc = cu._doc()
    area = next((k for k, s in (doc.get('seasons') or {}).items() if s.get('tiers')), None)
    if area is None:
        return
    player = _player(deck16_members=[
        {'member_type': 0, 'disp_order': 0, 'instance_id': UNIT_A},
        {'member_type': 1, 'disp_order': 1, 'instance_id': UNIT_B},
    ])
    out = cu.ready_for_mission(player, '%s:1:0:0' % area)
    assert out['ok'] == 1
    units = out['units']
    assert units[0]['instance_id'] == UNIT_A
    assert units[1]['instance_id'] == UNIT_B
    assert units[0]['member_type'] == 0
    assert units[1]['member_type'] == 1
    assert units[2]['instance_id'] == ''


SIX = ['1796121200001', '1796409179082', '1796555012345',
       '1796121200004', '1796121200005', '1796121200006']


def _player_six():
    player = _player()
    roster = player.data.setdefault('roster', [])
    for iid in SIX[3:]:
        roster.append({'instance_id': iid, 'master_id': 100000001, 'level': 120, 'rarity': 7,
                       'granted_rarity': 7, 'nv_ex_level': 1, 'name': 'u' + iid[-2:]})
    player.data['party']['special']['8']['decks'][16]['members'] = [
        {'member_type': 0 if i == 0 else 1, 'disp_order': i, 'instance_id': uid}
        for i, uid in enumerate(SIX)]
    return player


def test_sync_party_keeps_six_slots():
    player = _player_six()
    arg = ','.join('%d=%s' % (i, uid) for i, uid in enumerate(SIX))
    out = cu.sync_party(player, arg)
    assert out['ok'] == 1 and out['count'] == 6, out
    members = player.data['party']['special']['8']['decks'][16]['members']
    assert [m['disp_order'] for m in members] == list(range(6))
    assert [m['instance_id'] for m in members] == SIX
    _name, _ex, _power, slots = cu._party_slots(player)
    assert [s['instance_id'] for s in slots] == SIX


def test_sync_party_drops_unknown_instance_and_keeps_five():
    player = _player_six()
    arg = ','.join('%d=%s' % (i, uid) for i, uid in enumerate(SIX))
    out = cu.sync_party(player, arg.replace(SIX[5], '1796000000000'))
    assert out['count'] == 5, out
    members = player.data['party']['special']['8']['decks'][16]['members']
    assert [m['disp_order'] for m in members] == [0, 1, 2, 3, 4]


def test_sync_party_dedups_instance_ids():
    # New contract (Phase 3): duplicate instance_id refuses the whole sync
    # and leaves deck 16 unchanged (mirrors cow_rfm_sync_deck16 C cancel).
    player = _player_six()
    before = [dict(m) for m in player.data['party']['special']['8']['decks'][16]['members']]
    arg = '0=%s,1=%s,2=%s' % (SIX[0], SIX[0], SIX[1])
    out = cu.sync_party(player, arg)
    assert out['ok'] == 0 and 'duplicate instance_id' in out['error'], out
    members = player.data['party']['special']['8']['decks'][16]['members']
    assert members == before


def test_sync_party_sorts_slots_before_dedup():
    player = _player_six()
    before = [dict(m) for m in player.data['party']['special']['8']['decks'][16]['members']]
    arg = '3=%s,0=%s,1=%s' % (SIX[0], SIX[0], SIX[1])
    out = cu.sync_party(player, arg)
    assert out['ok'] == 0 and 'duplicate instance_id' in out['error'], out
    members = player.data['party']['special']['8']['decks'][16]['members']
    assert members == before


def test_sync_party_drops_beast_for_deduped_slot():
    player = _player_six()
    player.data['party']['special']['8']['beast_decks'] = {'16': [0] * 6}
    before = [dict(m) for m in player.data['party']['special']['8']['decks'][16]['members']]
    arg = '0=%s,1=%s,b0=5,b1=6' % (SIX[0], SIX[0])
    out = cu.sync_party(player, arg)
    assert out['ok'] == 0 and 'duplicate instance_id' in out['error'], out
    members = player.data['party']['special']['8']['decks'][16]['members']
    assert members == before
    assert player.data['party']['special']['8']['beast_decks']['16'] == [0] * 6


def test_sync_party_promotes_leader_when_slot0_empty():
    player = _player_six()
    arg = '0=1796000000000,1=%s,2=%s' % (SIX[1], SIX[2])
    out = cu.sync_party(player, arg)
    assert out['ok'] == 1 and out['count'] == 2, out
    members = player.data['party']['special']['8']['decks'][16]['members']
    assert [(m['disp_order'], m['member_type'], m['instance_id']) for m in members] == [
        (1, 0, SIX[1]),
        (2, 1, SIX[2]),
    ]


def test_ready_for_mission_serves_sixth_slot():
    doc = cu._doc()
    area = next((k for k, s in (doc.get('seasons') or {}).items() if s.get('tiers')), None)
    if area is None:
        return
    out = cu.ready_for_mission(_player_six(), '%s:1:0:0' % area)
    assert out['ok'] == 1
    units = out['units']
    assert len(units) == 6
    assert [u['instance_id'] for u in units] == SIX
    assert units[5]['member_type'] == 1


def test_special_party_groups_serves_deck16_rows():
    import player_state as ps
    cu.install_cow_party_bridge(ps)
    player = _player(deck16_members=[
        {'member_type': 0, 'disp_order': 0, 'instance_id': UNIT_A},
        {'member_type': 1, 'disp_order': 1, 'instance_id': UNIT_B},
    ])
    groups = player.special_party_groups('8')
    rows = [r for r in groups['GV7Ej6n0'] if str(r.get('r21y0YzS')) == cu.COW_PARADE_DECK_ID]
    assert len(rows) == 1, rows
    assert UNIT_A in rows[0]['2A6fYiEC'] and UNIT_B in rows[0]['2A6fYiEC']
    erows = [r for r in groups['VE7KZ8CY'] if str(r.get('r21y0YzS')) == cu.COW_PARADE_DECK_ID]
    assert len(erows) == len(player.data['roster']), erows
    brow = [r for r in groups['qVX5Lab8'] if str(r.get('r21y0YzS')) == cu.COW_PARADE_DECK_ID]
    assert len(brow) == 1, brow
    assert len(str(brow[0]['XZ4Kh7Ic']).split(',')) == 6
    assert [m['instance_id'] for m in player.data['party']['special']['8']['decks'][0]['members']] == [UNIT_C]


def test_battle_party_uses_deck16_for_cow_mission():
    import player_state as ps
    cu.install_cow_party_bridge(ps)
    mids = cu._cow_mission_ids()
    if not mids:
        return
    player = _player(deck16_members=[
        {'member_type': 0, 'disp_order': 0, 'instance_id': UNIT_A},
        {'member_type': 1, 'disp_order': 1, 'instance_id': UNIT_B},
    ])
    player.data['party']['special']['8']['active_deck'] = 0
    mid = sorted(mids)[0]
    assert player.party_instance_ids(mid) == [UNIT_A, UNIT_B]
    assert player.data['party']['special']['8']['active_deck'] == 0


def test_party_name_localizes_legacy_party1_and_preserves_custom():
    player = _player(deck16_members=[{'member_type': 0, 'disp_order': 0, 'instance_id': UNIT_A}])
    deck16 = player.data['party']['special']['8']['decks'][16]
    deck16['name'] = 'Party 1'
    name, _ex, _power, _slots = cu._party_slots(player)
    assert name == '파티 1'
    assert deck16['name'] == '파티 1'

    deck16['name'] = '  party 1  '
    cu._cow_party_name(player.data['party']['special']['8'])
    assert deck16['name'] == '파티 1'

    deck16['name'] = 'MyTeam'
    name, _ex, _power, _slots = cu._party_slots(player)
    assert name == 'MyTeam'
    assert deck16['name'] == 'MyTeam'

