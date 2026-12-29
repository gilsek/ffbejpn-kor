import json
import os
import site
import sys

sys.path.append(site.getusersitepackages())

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from common_inputs import upstream_server  # noqa: E402

ENGINE = str(upstream_server())
MST = os.path.join(ROOT, 'build', 'out', 'jp_offline', 'engine', 'static', 'mst_decoded')
OVERLAY = os.path.join(ROOT, 'build', 'engine_overlay')

os.environ['MST_DIR'] = MST
sys.path.insert(0, ENGINE)
sys.path.insert(0, OVERLAY)

import ffbe_state                      # noqa: E402
import player_state                    # noqa: E402
import exvius_actions as ea            # noqa: E402
import exvius_actions_shops as sh      # noqa: E402
import jp_unit_fixes                   # noqa: E402

RESULTS = []


def check(name, ok, detail=''):
    RESULTS.append((name, bool(ok), detail))
    print(('PASS ' if ok else 'FAIL ') + name + ((' -- ' + detail) if detail and not ok else ''))


def player():
    return ffbe_state.State.player


def fresh_player():
    ffbe_state.State.player = player_state.PlayerState(player_state.default_state(), mode='live')
    jp_unit_fixes.install(None)
    return ffbe_state.State.player


def add_unit(master_id, iid):
    unit = player().grant_unit(master_id, instance_id=iid)
    assert unit is not None, master_id
    return unit


FIVE_KEYS = {'og2GHy49', 'ijEey5f7', 'tL6G9egd', '1swM3H4T', 'T85HmdKB'}

if __name__ == '__main__':
    if not os.path.isdir(MST):
        print('SKIP: JP masters not found at ' + MST)
        raise SystemExit(2)

    fresh_player()

    add_unit('100000106', 900000001)
    out = ea.HANDLERS['7tWdn9zH']({'Z': 1}, {'6kvFj2Kw': [{'og2GHy49': '900000001', 'ijEey5f7': '0'}]})
    node = (out.get('6kvFj2Kw') or [{}])[0]
    check('sacrifice exe0: five response keys', set(node) == FIVE_KEYS, repr(sorted(node)))
    check('sacrifice exe0: shine item id', node.get('tL6G9egd') == '300005800', repr(node.get('tL6G9egd')))
    check('sacrifice exe0: only the item, no 欠片', node.get('1swM3H4T') == '20:300005800:1',
          repr(node.get('1swM3H4T')))
    check('sacrifice exe0: no moogle', node.get('T85HmdKB') == '', repr(node.get('T85HmdKB')))
    check('sacrifice exe0: unit removed', player().roster_row('900000001') is None)
    check('sacrifice exe0: item credited', player().item_count(20, 300005800) >= 1,
          repr(player().item_count(20, 300005800)))

    add_unit('100031527', 900000002)
    out = ea.HANDLERS['7tWdn9zH']({'Z': 1}, {'6kvFj2Kw': [{'og2GHy49': '900000002', 'ijEey5f7': '1'}]})
    node = (out.get('6kvFj2Kw') or [{}])[0]
    check('sacrifice exe1 pure NV: no shine id', node.get('tL6G9egd') == '0', repr(node.get('tL6G9egd')))
    check('sacrifice exe1 pure NV: series 欠片', node.get('1swM3H4T') == '20:250000080:50,20:293000100:1',
          repr(node.get('1swM3H4T')))
    check('sacrifice exe1 pure NV: five keys', set(node) == FIVE_KEYS, repr(sorted(node)))

    add_unit('100000327', 900000003)
    out = ea.HANDLERS['x94MnujU']({'Z': 1}, {'4Ncra9DF': [{'og2GHy49': '900000003', 'ijEey5f7': '1'}]})
    node = (out.get('4Ncra9DF') or [{}])[0]
    check('sacrifice exe1 NV: no shine id', node.get('tL6G9egd') == '0', repr(node.get('tL6G9egd')))
    check('sacrifice exe1 NV: unit-id 欠片', node.get('1swM3H4T') == '20:250000120:50,20:293000200:4',
          repr(node.get('1swM3H4T')))

    add_unit('100000327', 900000004)
    out = ea.HANDLERS['7tWdn9zH']({'Z': 1}, {'6kvFj2Kw': [{'og2GHy49': '900000004', 'ijEey5f7': '1'}]})
    check('sacrifice wrong group: no result list', not out.get('6kvFj2Kw'), repr(out.get('6kvFj2Kw')))
    check('sacrifice wrong group: unit kept', player().roster_row('900000004') is not None)

    unit = player().roster_row('900000004')
    unit['favourite'] = 1
    out = ea.HANDLERS['x94MnujU']({'Z': 1}, {'4Ncra9DF': [{'og2GHy49': '900000004', 'ijEey5f7': '1'}]})
    check('sacrifice favourite: refused', not out.get('4Ncra9DF') and player().roster_row('900000004') is not None)

    add_unit('100000106', 900000005)
    out = ea.HANDLERS['k6NI9Tm1']({'Z': 1}, {'14vWb7kX': [{'og2GHy49': '900000005', 'KCk8u0am': '20:1:1'}]})
    node = (out.get('14vWb7kX') or [{}])[0]
    check('EX refusal: result node present', set(node) == {'og2GHy49', 'KCk8u0am', 'Knra4I19', 'Qic38SuC'},
          repr(sorted(node)))
    check('EX refusal: unit id echoed', node.get('og2GHy49') == '900000005', repr(node.get('og2GHy49')))
    check('EX refusal: discount 0', node.get('Knra4I19') == '0', repr(node.get('Knra4I19')))
    check('EX refusal: unchanged lv info', str(node.get('Qic38SuC', '')).startswith('900000005@')
          and str(node.get('Qic38SuC', '')).split('@', 1)[1].split('_')[0] == str(node.get('Qic38SuC', '')).split('_')[-1],
          repr(node.get('Qic38SuC')))

    add_unit('100000106', 900000006)
    import ffbe_player as fp  # noqa: E402
    request = json.dumps({'JMxPV87y': [{'km9gKXJ5': '1', 'ng9xPNt8': '900000006'}]})
    out = fp.serve_unit_storage({'Z': 1}, request)
    records = out.get('8gSkPD6b') or []
    rec = next((r for r in records if r.get('og2GHy49') == '900000006'), None)
    check('storage move: unit record present', rec is not None, repr(records)[:300])
    check('storage move: QHFU1k43 set', bool(rec) and rec.get('QHFU1k43') == '1', repr(rec and rec.get('QHFU1k43')))
    check('storage move: state updated', (player().roster_row('900000006') or {}).get('storage_state') == 1)

    out = ea.HANDLERS['1ghJ8WpG']({'Z': 1}, {'n0uA2hzR': [{'QHFU1k43': '2', 'G4L0YIB2': '보관함'}]})
    node = (out.get('n0uA2hzR') or [{}])[0]
    check('rename: same node answer', node.get('G4L0YIB2') == '보관함' and node.get('QHFU1k43') == '2',
          repr(node))
    check('rename: name saved', (player().data.get('unit_storage_names') or {}).get('2') == '보관함',
          repr(player().data.get('unit_storage_names')))
    check('rename: dirty', player().dirty is True)

    fresh_player()
    add_unit('100031527', 900000010)
    add_unit('100000327', 900000011)
    unit_rows = {r['og2GHy49']: r for r in player()._unit_rows()}
    pure_row = unit_rows.get('900000010') or {}
    nva_row = unit_rows.get('900000011') or {}
    check('unit_rows pure NV: k9GFaWm1=0, AfzP5D0K=0, f8vk4JrD present',
          pure_row.get('k9GFaWm1') == '0' and pure_row.get('AfzP5D0K') == '0'
          and pure_row.get('f8vk4JrD') is not None,
          repr({k: pure_row.get(k) for k in ('k9GFaWm1', 'AfzP5D0K', 'f8vk4JrD')}))
    check('unit_rows NVA NV: k9GFaWm1=1, AfzP5D0K=0, f8vk4JrD present',
          nva_row.get('k9GFaWm1') == '1' and nva_row.get('AfzP5D0K') == '0'
          and nva_row.get('f8vk4JrD') is not None,
          repr({k: nva_row.get(k) for k in ('k9GFaWm1', 'AfzP5D0K', 'f8vk4JrD')}))
    check('unit_rows commit key: 9Tbns0eI is last',
          bool(pure_row) and list(pure_row.keys())[-1] == '9Tbns0eI'
          and bool(nva_row) and list(nva_row.keys())[-1] == '9Tbns0eI',
          repr((list(pure_row.keys())[-2:], list(nva_row.keys())[-2:])))

    add_unit('100047707', 900000012)
    add_unit('207001317', 900000013)
    sac_table = ea._mst('F_SACRIFICE_MST.ndjson', 'woghJa61')
    jp_unit_fixes._ENRICHED_SACRIFICE_TABLES.discard(id(sac_table))
    saved_100047707 = dict(sac_table['100047707'])
    saved_207001317 = dict(sac_table['207001317'])
    sac_table['100047707']['1swM3H4T'] = ''
    sac_table['207001317']['q1PJQ3eE'] = ''

    out = ea.HANDLERS['7tWdn9zH']({'Z': 1}, {'6kvFj2Kw': [{'og2GHy49': '900000012', 'ijEey5f7': '1'}]})
    node = (out.get('6kvFj2Kw') or [{}])[0]
    check('event pure NV (100047707): conversion succeeds & grants pearl',
          set(node) == FIVE_KEYS and '20:293000100:1' in str(node.get('1swM3H4T', ''))
          and player().roster_row('900000012') is None,
          repr(node))

    out = ea.HANDLERS['x94MnujU']({'Z': 1}, {'4Ncra9DF': [{'og2GHy49': '900000013', 'ijEey5f7': '1'}]})
    node = (out.get('4Ncra9DF') or [{}])[0]
    check('event NVA NV (207001317): conversion succeeds & grants 4 NVA pearls',
          set(node) == FIVE_KEYS and '20:293000200:4' in str(node.get('1swM3H4T', ''))
          and player().roster_row('900000013') is None,
          repr(node))
    check('event enrichment matches patched MST rows',
          sac_table['100047707'].get('1swM3H4T') == saved_100047707.get('1swM3H4T')
          and sac_table['207001317'].get('q1PJQ3eE') == saved_207001317.get('q1PJQ3eE'),
          repr((sac_table['100047707'], sac_table['207001317'])))

    import copy  # noqa: E402
    fresh_player()
    sp7 = player().special_party('7')
    sp8 = player().special_party('8')
    check('special_party 7/8: initialized with empty members',
          bool(player().data['party']['decks'][0].get('members'))
          and all(not d.get('members') for d in sp7['decks'])
          and all(not d.get('members') for d in sp8['decks']),
          repr((sp7['decks'], sp8['decks'])))

    add_unit('100031527', 900000020)
    story_decks = player().data['party']['decks']
    deck_id = str(story_decks[1]['id'])
    story_decks[1]['members'] = [{'member_type': 1, 'disp_order': 0, 'instance_id': '900000020'}]
    player().data['party']['special']['7'] = {
        'decks': copy.deepcopy(story_decks),
        'active_deck': 0,
        'beast_decks': {},
    }
    player().groups()
    check('special_party scrub: unedited story-deck copy cleared on groups()',
          all(not d.get('members') for d in player().data['party']['special']['7']['decks']),
          repr(player().data['party']['special']['7']['decks']))
    story_decks[1]['members'] = []
    out = ea.HANDLERS['7tWdn9zH']({'Z': 1}, {'6kvFj2Kw': [{'og2GHy49': '900000020', 'ijEey5f7': '1'}]})
    check('special_party scrub: unit convertible after unequipping story party',
          bool(out.get('6kvFj2Kw')) and player().roster_row('900000020') is None,
          repr(out.get('6kvFj2Kw')))

    add_unit('100031527', 900000021)
    fp.apply_party_edit(json.dumps({
        '5Eb0Rig6': [{'r21y0YzS': deck_id, 'G4L0YIB2': 'DV2', '2A6fYiEC': '1:0:900000021'}],
        'CN92arJK': [{'xBi3L6yR': '7', 'r21y0YzS': deck_id}],
    }))
    check('apply_party_edit: marks special deck user_edited=True',
          player().data['party']['special']['7'].get('user_edited') is True)
    check('user_edited special deck: deploys unit & blocks conversion',
          '900000021' in sh.deployed_unit_ids(player())
          and not ea.HANDLERS['7tWdn9zH']({'Z': 1}, {'6kvFj2Kw': [{'og2GHy49': '900000021', 'ijEey5f7': '1'}]}).get('6kvFj2Kw')
          and player().roster_row('900000021') is not None)
    story_decks[1]['members'] = [{'member_type': 1, 'disp_order': 0, 'instance_id': '900000021'}]
    player().groups()
    check('user_edited special deck: kept by groups() even if equal to story deck',
          any(m.get('instance_id') == '900000021'
              for d in player().data['party']['special']['7']['decks'] for m in d.get('members') or []))
    player().drop_units(['900000021'])
    check('drop_units: prunes special party decks too',
          not any(m.get('instance_id') == '900000021'
                  for d in player().data['party']['special']['7']['decks'] for m in d.get('members') or []))

    add_unit('100031527', 900000030)
    player().roster_row('900000030')['favourite'] = 1
    spec_in = {'B71MekS8': []}
    reply = player().apply_to_reply(spec_in, reply_id='testB71')
    check('apply_to_reply: F2pYJGt5 attached alongside B71MekS8',
          reply.get('F2pYJGt5') == [{'og2GHy49': '900000030'}] and 'F2pYJGt5' not in spec_in,
          repr(reply.get('F2pYJGt5')))

    fresh_player()
    add_unit('100033107', 900000040)
    player().dirty = False
    expected_series = jp_unit_fixes._exbonus_series_of('100033107')
    out_ex = ea.HANDLERS['HaJp14F6']({'LhVz6aD2': []}, {'N7LA1tUj': [{'og2GHy49': '900000040'}]})
    applied_ex = player().apply_to_reply(out_ex, reply_id='HaJp14F6')
    notices_ex = applied_ex.get('Sbwxyu75') or []
    check('exbonus_update: persists notice & units and returns Sbwxyu75',
          bool(expected_series)
          and player().dirty is True
          and '900000040' in player().data['exvius_exbonus']['units']
          and player().data['exvius_exbonus']['notices'].get(expected_series) == 1
          and {'woghJa61': expected_series, 'upv38FtD': '1'} in notices_ex,
          repr(notices_ex))

    grp_notices = player().groups().get('Sbwxyu75') or []
    check('exbonus_update: groups() includes Sbwxyu75 on refresh',
          {'woghJa61': expected_series, 'upv38FtD': '1'} in grp_notices,
          repr(grp_notices))

    player().dirty = False
    out_ex2 = ea.HANDLERS['HaJp14F6']({'LhVz6aD2': []}, {'N7LA1tUj': [{'og2GHy49': '900000040'}]})
    check('exbonus_update: repeated call is idempotent',
          player().dirty is False and len(out_ex2.get('Sbwxyu75') or []) == len(notices_ex))

    refused_ex = ea.HANDLERS['HaJp14F6']({'LhVz6aD2': []}, {'N7LA1tUj': [{'og2GHy49': '999999999'}]})
    check('exbonus_update: unowned unit refused',
          isinstance(refused_ex, dict) and 'Sbwxyu75' not in refused_ex,
          repr(refused_ex))

    fresh_player()
    _tc_units = player_state._load_ndjson('F_UNIT_MST.ndjson', '3HriTp6B')
    _tc_cand = next(
        r['3HriTp6B'] for r in _tc_units.values()
        if str(r.get('5Mgpv8hJ')) == '0' and str(r.get('Q1RJvK7r')) == '1'
        and str(r.get('9fW0TePj')) in ('3', '4', '5', '6', '7')
    )
    _tc_u1 = add_unit(_tc_cand, 900000050)
    _tc_u1['affinity_points'] = ['1000', '']
    player().data['party']['decks'][1]['members'] = [{'member_type': 1, 'disp_order': 0, 'instance_id': '900000050'}]
    player().special_party('7')
    player().data['party']['decks'][1]['members'] = []
    _tc_before = next(
        (int(r.get('Qy5EvcK1') or 0) for r in player().important_item_rows() if str(r.get('2dfixko3')) == '300'),
        0,
    )
    _tc_out = sh.HANDLERS['Vgi7j68T']({'LhVz6aD2': []}, {'gGCM0Q3h': [{'og2GHy49': '900000050'}]})
    _tc_applied = player().apply_to_reply(_tc_out, reply_id='Vgi7j68T')
    _tc_after = next(
        (int(r.get('Qy5EvcK1') or 0) for r in player().important_item_rows() if str(r.get('2dfixko3')) == '300'),
        0,
    )
    check('trust_coin Vgi7j68T: scrubs stale special party and removes converted unit',
          player().roster_row('900000050') is None and _tc_after > _tc_before,
          f'before={_tc_before} after={_tc_after} row={player().roster_row("900000050")}')
    _tc_forbidden = {'B71MekS8', '8gSkPD6b', *jp_unit_fixes.DECK_TAGS, *jp_unit_fixes.EQUIP_TAGS}
    check('trust_coin Vgi7j68T: reply omits B71MekS8/8gSkPD6b/decks/equips',
          not any(tag in _tc_applied for tag in _tc_forbidden),
          repr([tag for tag in _tc_forbidden if tag in _tc_applied]))
    check('trust_coin Vgi7j68T: reply carries Md0N5abE and y2BFGc4i for item 300',
          any(r == {'2dfixko3': '300', 'Qy5EvcK1': str(_tc_after)} for r in (_tc_applied.get('Md0N5abE') or []))
          and _tc_applied.get('y2BFGc4i') == [{'2dfixko3': '300', 'Qy5EvcK1': str(_tc_after)}],
          repr((_tc_applied.get('y2BFGc4i'), [r for r in (_tc_applied.get('Md0N5abE') or []) if r.get('2dfixko3') == '300'])))

    _tc_u2 = add_unit(_tc_cand, 900000051)
    _tc_u2['affinity_points'] = ['990', '']
    _tc_refused = sh.HANDLERS['Vgi7j68T']({'LhVz6aD2': []}, {'gGCM0Q3h': [{'og2GHy49': '900000051'}]})
    check('trust_coin Vgi7j68T: refuses <1000 TMR unit and keeps it in roster',
          player().roster_row('900000051') is not None and isinstance(_tc_refused, dict),
          repr(player().roster_row('900000051')))

    fresh_player()
    _p8_new = player().special_party('8')
    check('parade special_party(8): newly initialized has 16 decks 0..15',
          [d['id'] for d in _p8_new['decks']] == list(range(16)) and all(not d['members'] for d in _p8_new['decks']),
          repr([d['id'] for d in _p8_new['decks']]))
    _p8_new['decks'] = _p8_new['decks'][:10]
    player().groups()
    check('parade special_party(8): groups() pads legacy 10-deck save to 16 decks',
          [d['id'] for d in player().data['party']['special']['8']['decks']] == list(range(16)),
          repr([d['id'] for d in player().data['party']['special']['8']['decks']]))

    import exvius_rewards as _er
    _moogle_cases = [
        ('10:904000115:1:100:1:0:100000000', ['', '']),
        ('10:904000104:1:100:1:0:100000001', ['50', '']),
        ('10:904000105:1:100:1:0:100000002', ['100', '']),
        ('10:904000105:1:100:1:0:100000004', ['300', '']),
        ('10:904000101:1:100:1:0:100000005', ['10', '']),
        ('10:904000105:1:100:1:0:100000006', ['1000', '']),
        ('10:904000105:1:100:1:0:100000007', ['400', '']),
        ('10:904000105:1:100:1:0:100000008', ['500', '']),
        ('10:904000104:1:100:1:0:100000011', ['50', '']),
        ('10:906000104:1:100:1:0:0:0:1100000050', ['', '500']),
        ('10:906000105:1:100:1:0:0:0:1100000100', ['', '1000']),
    ]
    for _raw, _exp in _moogle_cases:
        _parsed = _er.parse(_raw)[0]
        check('moogle parse %s -> %s' % (_raw.split(':')[-1], _exp),
              _parsed.get('affinity_points') == _exp,
              repr(_parsed))

    _unit_mog = _er.parse('10:904000103:1:100:1:0:100021705')[0]
    check('moogle parse unit-specific 100021705 keeps master TMR descriptor',
          _unit_mog.get('affinity_points') == ['1000', '']
          and _unit_mog.get('affinity_info') == ['21:404003900:1:1000:10:30:50', ''],
          repr(_unit_mog))

    import player_state as _ps
    _broken_state = _ps.default_state('100000001', 'Rain', now_ms=1789000000000)
    _broken_state['roster'] = [
        {'instance_id': '910001', 'master_id': '904000104', 'level': 1, 'exp': 0, 'total_exp': 0,
         'affinity_points': ['10', ''], 'affinity_info': ['70:0:0:1000:0:0:0', '']},
        {'instance_id': '910002', 'master_id': '904000105', 'level': 1, 'exp': 0, 'total_exp': 0,
         'affinity_points': ['20', ''], 'affinity_info': ['70:0:0:1000:0:0:0', '']},
        {'instance_id': '910003', 'master_id': '904000105', 'level': 1, 'exp': 0, 'total_exp': 0,
         'affinity_points': ['60', ''], 'affinity_info': ['70:0:0:1000:0:0:0', '']},
        {'instance_id': '910004', 'master_id': '904000105', 'level': 1, 'exp': 0, 'total_exp': 0,
         'affinity_points': ['80', ''], 'affinity_info': ['70:0:0:1000:0:0:0', '']},
        {'instance_id': '910005', 'master_id': '904000105', 'level': 1, 'exp': 0, 'total_exp': 0,
         'affinity_points': ['20', ''], 'affinity_info': ['21:404003900:1:1000:10:30:50', '']},
    ]
    _repaired_ps = _ps.PlayerState(_broken_state)
    _rep_pts = {u['instance_id']: u['affinity_points'] for u in _repaired_ps.data['roster']}
    check('moogle save auto-repair: fixes generic 904000104/105, leaves unit-specific untouched, marks dirty',
          _rep_pts == {
              '910001': ['50', ''],
              '910002': ['100', ''],
              '910003': ['1000', ''],
              '910004': ['500', ''],
              '910005': ['20', ''],
          } and _repaired_ps.dirty is True,
          repr((_rep_pts, _repaired_ps.dirty)))

    from ffbe_state import State
    _nva_player = _ps.PlayerState(_ps.default_state('100000001', 'Rain', now_ms=1789000000000))
    _nva_player.data['currencies']['gil'] = 1000000
    _nva_player.grant_item(20, '250000020', 25)
    _nva_player.grant_item(20, '293000200', 1)
    _nva_player.grant_item(20, '250001000', 25)
    _u_tifa1 = _nva_player.grant_unit('207000307')
    _u_reno = _nva_player.grant_unit('207001307')
    _nva_player.set_unit_level(_u_reno['instance_id'], 42)
    _u_tifa2 = _nva_player.grant_unit('207000307')
    _nva_player.set_unit_level(_u_tifa2['instance_id'], 120)
    _u_tifa2['affinity_points'] = ['1000', '1000']
    State.player = _nva_player
    _nv_h = ea.HANDLERS['Pf5C8xjJ']
    _out_tifa = _nv_h({}, {'6U5w20zk': [{'og2GHy49': _u_tifa1['instance_id'], 'KCk8u0am': '20:250000020:25,20:293000200:1', 'Knra4I19': 0}]})
    _tifa_node = (_out_tifa.get('6U5w20zk') or [{}])[0]
    _tifa_new = _nva_player.roster_row(_tifa_node.get('5u7VYNEX', ''))
    check('★7->NV Tifa Lv1/STMR0%: awakens to 207000317 and keeps level 1',
          _tifa_new is not None and _tifa_new['master_id'] == '207000317' and int(_tifa_new['level']) == 1,
          repr((_tifa_node, _tifa_new)))

    _out_reno = _nv_h({}, {'6U5w20zk': [{'og2GHy49': _u_reno['instance_id'], 'KCk8u0am': '20:250001000:25', 'Knra4I19': 0}]})
    _reno_node = (_out_reno.get('6U5w20zk') or [{}])[0]
    _reno_new = _nva_player.roster_row(_reno_node.get('5u7VYNEX', ''))
    check('★7->NV Reno (1-mat NVA) Lv42/STMR0%: awakens to 207001317',
          _reno_new is not None and _reno_new['master_id'] == '207001317' and int(_reno_new['level']) == 42,
          repr((_reno_node, _reno_new)))

    _out_short = _nv_h({}, {'6U5w20zk': [{'og2GHy49': _u_tifa2['instance_id'], 'KCk8u0am': '20:250000020:25,20:293000200:1', 'Knra4I19': 0}]})
    check('★7->NV missing materials: stays ★7',
          (_nva_player.roster_row(_u_tifa2['instance_id']) or {}).get('master_id') == '207000307',
          repr(_out_short.get('6U5w20zk')))

    _TIFA = '207003607'
    _TIFA_CROWN = 350009800
    _UNIV_CROWN = 235037700


    def _sub_stage(iid, recipe_id):
        return ea.HANDLERS['s48Qzvhd'](
            {}, {'NcI0GgU9': [{'6uIYE15X': iid, 'SJ56uhz2': recipe_id, 'yjY4GK3X': '2'}]})


    def _skill_of(iid, root):
        return (player().data.get('exvius_sublimation', {}).get('skills', {}).get(iid) or {}).get(root)


    def _run_tifa_tiers():
        outs, ded, uni = {}, [], []
        for rid in ('300005084', '300005085', '300005086'):
            outs[rid] = _sub_stage(_tifa_iid, rid)
            ded.append(player().item_count(20, _TIFA_CROWN))
            uni.append(player().item_count(20, _UNIV_CROWN))
        return outs, ded, uni


    fresh_player()
    player().add_currency('gil', 10_000_000)
    _tifa = add_unit(_TIFA, 900000100)
    _tifa_iid = str(_tifa['instance_id'])
    player().grant_item(20, _TIFA_CROWN, 4)
    _outs, _ded, _uni = _run_tifa_tiers()
    check('crown (a): all three tiers answered',
          all(_outs[r].get('j0e1xIv9') for r in ('300005084', '300005085', '300005086')),
          repr({r: bool(_outs[r].get('j0e1xIv9')) for r in _outs}))
    check('crown (a): dedicated 4->3->2->0', _ded == [3, 2, 0], repr(_ded))
    check('crown (a): universal never used', _uni == [0, 0, 0], repr(_uni))
    check('crown (a): final skill 1454340 -> 1454620', _skill_of(_tifa_iid, '1454340') == '1454620',
          repr(player().data.get('exvius_sublimation')))
    _node_a = (_outs['300005086'].get('j0e1xIv9') or [{}])[0]
    check('crown (a): tier3 reply j0e1xIv9 1454340 -> 1454620',
          _node_a.get('1MH7Na23') == '1454340' and _node_a.get('6bHxDEL0') == '1454620',
          repr(_node_a))

    fresh_player()
    player().add_currency('gil', 10_000_000)
    _tifa = add_unit(_TIFA, 900000101)
    _tifa_iid = str(_tifa['instance_id'])
    player().grant_item(20, _TIFA_CROWN, 2)
    player().grant_item(20, _UNIV_CROWN, 2)
    _outs, _ded, _uni = _run_tifa_tiers()
    check('crown (b): dedicated 2->1->0->0', _ded == [1, 0, 0], repr(_ded))
    check('crown (b): universal 2->2->2->0 (tier-3 shortfall only)', _uni == [2, 2, 0], repr(_uni))
    check('crown (b): final skill 1454340 -> 1454620', _skill_of(_tifa_iid, '1454340') == '1454620',
          repr(player().data.get('exvius_sublimation')))

    fresh_player()
    player().add_currency('gil', 10_000_000)
    _tifa = add_unit(_TIFA, 900000102)
    _tifa_iid = str(_tifa['instance_id'])
    player().grant_item(20, _UNIV_CROWN, 4)
    _outs, _ded, _uni = _run_tifa_tiers()
    check('crown (c): dedicated untouched at 0', _ded == [0, 0, 0], repr(_ded))
    check('crown (c): universal 4->3->2->0', _uni == [3, 2, 0], repr(_uni))
    check('crown (c): final skill 1454340 -> 1454620', _skill_of(_tifa_iid, '1454340') == '1454620',
          repr(player().data.get('exvius_sublimation')))

    fresh_player()
    player().add_currency('gil', 10_000_000)
    _tifa = add_unit(_TIFA, 900000103)
    _tifa_iid = str(_tifa['instance_id'])
    player().grant_item(20, _TIFA_CROWN, 1)
    _out1 = _sub_stage(_tifa_iid, '300005084')
    check('crown (d): tier1 succeeds and spends dedicated 1->0',
          bool(_out1.get('j0e1xIv9')) and player().item_count(20, _TIFA_CROWN) == 0
          and _skill_of(_tifa_iid, '1454340') == '1454600',
          repr((bool(_out1.get('j0e1xIv9')), player().item_count(20, _TIFA_CROWN),
                player().data.get('exvius_sublimation'))))
    _out2 = _sub_stage(_tifa_iid, '300005085')
    check('crown (d): tier2 refused (no result row)',
          not _out2.get('j0e1xIv9'), repr(_out2.get('j0e1xIv9')))
    check('crown (d): rollback keeps skill at 1454600',
          _skill_of(_tifa_iid, '1454340') == '1454600',
          repr(player().data.get('exvius_sublimation')))
    check('crown (d): no negative item counts',
          player().item_count(20, _TIFA_CROWN) == 0 and player().item_count(20, _UNIV_CROWN) == 0,
          repr((player().item_count(20, _TIFA_CROWN), player().item_count(20, _UNIV_CROWN))))

    fresh_player()
    player().add_currency('gil', 10_000_000)
    _bs = add_unit('207000317', 900000104)
    _bs_iid = str(_bs['instance_id'])
    for _mid, _cnt in ((271001300, 100), (271001400, 50), (260000010, 50)):
        player().grant_item(20, _mid, _cnt)
    for _rid in ('300000057', '300000058'):
        _sub_stage(_bs_iid, _rid)
    check('crown (e): non-crown ability 236134 -> 236136', _skill_of(_bs_iid, '236134') == '236136',
          repr(player().data.get('exvius_sublimation')))
    check('crown (e): non-crown material counts debited exactly',
          player().item_count(20, 271001300) == 65
          and player().item_count(20, 271001400) == 27
          and player().item_count(20, 260000010) == 40,
          repr((player().item_count(20, 271001300), player().item_count(20, 271001400),
                player().item_count(20, 260000010))))

    import ffbe_player as _fp
    MIX_GROUP = 'f08du6EW'
    STMR_REWARD_ID = 904000105


    def _mix_request(base_iid, material_iid):
        return _fp.serve_unit_mix({}, json.dumps({MIX_GROUP: [
            {'og2GHy49': str(base_iid), 'WbGYcN17': str(material_iid)}]}))


    def _stmr_moogle(iid):
        unit = add_unit('906000105', iid)
        unit['affinity_points'] = ['', '500']
        unit['affinity_info'] = ['', '70:0:0:1000:0:0:0']
        return unit


    def _stmr_rewards():
        return [u for u in player().data['roster'] if str(u.get('master_id')) == str(STMR_REWARD_ID)]


    fresh_player()
    _stmr_base = add_unit('100000317', 900000120)
    _stmr_base['affinity_points'] = ['0', '0']
    _stmr_moogle(900000121)
    _stmr_out = _mix_request('900000120', '900000121')
    _stmr_node = (_stmr_out.get(MIX_GROUP) or [{}])[0]
    _stmr_got = _stmr_rewards()
    check('stmr 50%: first fusion grants one 904000105 with the ALL-50% pattern',
          len(_stmr_got) == 1 and _stmr_got[0].get('affinity_points') == ['500', '']
          and _stmr_got[0].get('affinity_info') == ['70:0:0:1000:0:0:0', ''],
          repr(_stmr_got))
    check('stmr 50%: claim recorded without touching sublimation slots',
          'sp:904000105' in (player().roster_row('900000120').get('affinity_reward_claimed') or [])
          and 'T9Apq5fS' not in player().roster_row('900000120'),
          repr(player().roster_row('900000120').get('affinity_reward_claimed')))
    check('stmr 50%: E90oBqct answers 1', _stmr_node.get('E90oBqct') == '1', repr(_stmr_node))

    _stmr_moogle(900000122)
    _stmr_out2 = _mix_request('900000120', '900000122')
    _stmr_node2 = (_stmr_out2.get(MIX_GROUP) or [{}])[0]
    check('stmr 50%->100%: no second 904000105 and no repeat flag',
          len(_stmr_rewards()) == 1 and _stmr_node2.get('E90oBqct') == '0', repr(_stmr_node2))

    _stmr_moogle(900000123)
    _stmr_out3 = _mix_request('900000120', '900000123')
    _stmr_node3 = (_stmr_out3.get(MIX_GROUP) or [{}])[0]
    check('stmr 100%: further fusion grants nothing more',
          len(_stmr_rewards()) == 1 and _stmr_node3.get('E90oBqct') == '0', repr(_stmr_node3))

    fresh_player()
    _stmr_six = add_unit('100000316', 900000130)
    _stmr_six['affinity_points'] = ['0', '0']
    _stmr_moogle(900000131)
    _stmr_out4 = _mix_request('900000130', '900000131')
    _stmr_node4 = (_stmr_out4.get(MIX_GROUP) or [{}])[0]
    check('stmr below 7 stars: no 904000105 and no flag',
          not _stmr_rewards() and _stmr_node4.get('E90oBqct') == '0', repr(_stmr_node4))

    fresh_player()
    _stmr_old = add_unit('100000317', 900000140)
    _stmr_old['affinity_points'] = ['0', '600']
    _stmr_moogle(900000141)
    _stmr_out5 = _mix_request('900000140', '900000141')
    _stmr_node5 = (_stmr_out5.get(MIX_GROUP) or [{}])[0]
    check('stmr legacy save above 50%: next fusion pays the reward once',
          len(_stmr_rewards()) == 1 and _stmr_node5.get('E90oBqct') == '1', repr(_stmr_node5))

    failed = [name for name, ok, _ in RESULTS if not ok]
    print('\n%d/%d passed' % (len(RESULTS) - len(failed), len(RESULTS)))
    if failed:
        print('FAILED: ' + ', '.join(failed))
    raise SystemExit(1 if failed else 0)
