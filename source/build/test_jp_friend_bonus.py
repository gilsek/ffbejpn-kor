"""Tests for the Friend Lv quest GIL / unit EXP bonus (jp_friends.friend_bonus_pct +
jp_battle_growth's MissionEnd credit/reply patch).

Runs the engine modules in-process against the JP decoded masters and a fake live player.
Run:  PYTHONIOENCODING=utf-8 python -I build/test_jp_friend_bonus.py
"""
import copy
import json
import os
import site
import sys

sys.path.append(site.getusersitepackages())

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
ENGINE = r'C:\Users\USER\Documents\Projects\ffbe_offline_modfix\upstream\source\server'
MST = os.path.join(ROOT, 'build', 'out', 'jp_offline', 'engine', 'static', 'mst_decoded')
OVERLAY = os.path.join(ROOT, 'build', 'engine_overlay')

os.environ['MST_DIR'] = MST
sys.path.insert(0, ENGINE)
sys.path.insert(0, OVERLAY)

if not os.path.isdir(MST):
    print('SKIP: JP masters not found at ' + MST)
    raise SystemExit(2)

import ffbe_state                      # noqa: E402
import player_state                    # noqa: E402
import ffbe_battle as fb               # noqa: E402
import exvius_repeat                   # noqa: E402
import jp_friends as jf                # noqa: E402
import jp_battle_growth as bg          # noqa: E402

MID = '1110405'                        # cost 15, waves 1
RESULTS = []
ORIG_CREDIT = fb._credit_mission_rewards


class FakeRng:
    """Deterministic: never triggers TMR (0.99 >= 0.30) and never a bonus drop."""

    def random(self):
        return 0.99

    def randrange(self, stop):
        return 0


def check(name, ok, detail=''):
    RESULTS.append((name, bool(ok), detail))
    print(('PASS ' if ok else 'FAIL ') + name + ((' -- ' + detail) if detail and not ok else ''))


def fresh_player():
    ffbe_state.State.player = player_state.PlayerState(player_state.default_state(), mode='live')
    ffbe_state.State.player.data['roster'] = []
    ffbe_state.State.player.data['party']['decks'][0]['members'] = []
    return ffbe_state.State.player


def player():
    return ffbe_state.State.player


def add_unit(master_id, iid, level=1):
    u = player().grant_unit(master_id, instance_id=iid)
    assert u is not None, master_id
    if level > 1:
        player().set_unit_level(iid, level)
    return u


def set_party(*units):
    members = []
    for idx, u in enumerate(units):
        members.append({'slot': idx, 'instance_id': str(u['instance_id']),
                        'role': 'leader' if idx == 0 else 'member'})
    player().data['party']['decks'][0]['members'] = members


def set_friends(count):
    ids = [str(u['friend_id']) for u in jf._load_catalog()['units'][:count]]
    rels = {fid: {'type': 1, 'favorite': 0} for fid in ids}
    player().data['exvius_friends'] = {'relations': rels}
    return ids


def run_case(label, n_friends, exp_pct, gil_pct, gil, per_unit, iid1, iid2):
    iid1, iid2 = str(iid1), str(iid2)
    fresh_player()
    set_friends(n_friends)
    u1 = add_unit('100000115', iid1)
    u2 = add_unit('100000115', iid2)
    set_party(u1, u2)
    bg._RNG = FakeRng()

    check(f'{label}: friend_bonus_pct == ({gil_pct}, {exp_pct})',
          jf.friend_bonus_pct() == (gil_pct, exp_pct), repr(jf.friend_bonus_pct()))

    exvius_repeat.begin_attempt(player(), MID)
    req_json = json.dumps({
        'jQsE54Iz': [{'qo3PECw6': MID}],
        '09HRWXDf': [{'S4U09svH': '200', 'Wdi3MAs2': '50'}],
    })
    echoed = fb.mission_end_echo(copy.deepcopy({'09HRWXDf': [{}]}), req_json)
    gil_before = int(player().currencies.get('gil', 0))
    total_before = {iid: int(player().roster_row(iid).get('total_exp', 0)) for iid in (iid1, iid2)}

    reply = fb.credit_mission_rewards(req_json, echoed)
    row = reply['09HRWXDf'][0]

    check(f'{label}: 87eBbJsL == {gil_pct}', row.get('87eBbJsL') == str(gil_pct), repr(row.get('87eBbJsL')))
    check(f'{label}: PmI3Ta5U == {exp_pct}', row.get('PmI3Ta5U') == str(exp_pct), repr(row.get('PmI3Ta5U')))
    check(f'{label}: 16LQuC5r == {gil}', row.get('16LQuC5r') == str(gil), repr(row.get('16LQuC5r')))
    check(f'{label}: kcb0tsM6 == {per_unit}', row.get('kcb0tsM6') == str(per_unit), repr(row.get('kcb0tsM6')))

    gil_delta = int(player().currencies.get('gil', 0)) - gil_before
    check(f'{label}: save gil +{gil} == reply', gil_delta == gil and gil_delta == int(row['16LQuC5r']),
          repr((gil_before, gil_delta, row.get('16LQuC5r'))))

    for iid in (iid1, iid2):
        gained = int(player().roster_row(iid).get('total_exp', 0)) - total_before[iid]
        check(f'{label}: save unit {iid} +{per_unit} == reply kcb0tsM6',
              gained == per_unit and str(gained) == row.get('kcb0tsM6'),
              repr((gained, row.get('kcb0tsM6'))))

    qic = row.get('Qic38SuC', '').split(',')
    check(f'{label}: Qic38SuC has 2 rows', len(qic) == 2, repr(row.get('Qic38SuC')))
    for part, iid in zip(qic, (iid1, iid2)):
        key, ba = part.split('@', 1)
        before, after = [s.split(':') for s in ba.split('_', 1)]
        u = player().roster_row(iid)
        check(f'{label}: Qic {iid} gained exp f12 == {per_unit} == save level/exp',
              key == iid and after[12] == str(per_unit)
              and after[0] == str(u['level']) and after[2] == str(u['exp']),
              repr((key, after[12], after[0:3], u['level'], u['exp'])))

    return row


def main():
    bg.install(None)
    check('install: wrapped credit', fb._credit_mission_rewards is not ORIG_CREDIT)

    # 0 friends -> Friend Lv 1: gil +10%, unit EXP +5%.
    run_case('lv1/0friends', 0, exp_pct=5, gil_pct=10,
             gil=55, per_unit=105, iid1=920000001, iid2=920000002)

    # 30 friends -> Friend Lv 10: gil +60%, unit EXP +50% (cap).
    run_case('lv10/30friends', 30, exp_pct=50, gil_pct=60,
             gil=80, per_unit=150, iid1=920000011, iid2=920000012)

    # Sanity: applied only once (no double multiplication) and only via MissionEnd.
    fresh_player()
    set_friends(30)
    u1 = add_unit('100000115', 920000021)
    set_party(u1)
    bg._RNG = FakeRng()
    exvius_repeat.begin_attempt(player(), MID)
    req = json.dumps({'jQsE54Iz': [{'qo3PECw6': MID}],
                      '09HRWXDf': [{'S4U09svH': '200', 'Wdi3MAs2': '50'}]})
    echoed = fb.mission_end_echo(copy.deepcopy({'09HRWXDf': [{}]}), req)
    gil_before = int(player().currencies.get('gil', 0))
    row = fb.credit_mission_rewards(req, echoed)['09HRWXDf'][0]
    check('single unit: gil +80 (not 50*1.6*1.6)',
          int(player().currencies.get('gil', 0)) - gil_before == 80 == int(row['16LQuC5r']),
          repr(int(player().currencies.get('gil', 0)) - gil_before))
    check('single unit: kcb0tsM6=300 (all of boosted total)',
          row.get('kcb0tsM6') == '300' and player().roster_row(920000021).get('total_exp') == 300,
          repr((row.get('kcb0tsM6'), player().roster_row(920000021).get('total_exp'))))

    failed = [name for name, ok, _ in RESULTS if not ok]
    print('\n%d/%d passed' % (len(RESULTS) - len(failed), len(RESULTS)))
    if failed:
        print('FAILED: ' + ', '.join(failed))
    return 1 if failed else 0


if __name__ == '__main__':
    raise SystemExit(main())
