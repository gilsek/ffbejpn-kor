"""Tests for build/engine_overlay/jp_explore.py.

Run: python -I -X utf8 build/test_jp_explore.py
"""
import json
import os
import site
import sys
import time

sys.path.append(site.getusersitepackages())

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
ENGINE = r'C:\Users\USER\Documents\Projects\ffbe_offline_modfix\upstream\source\server'
MST = os.path.join(ROOT, 'build', 'out', 'jp_offline', 'engine', 'static', 'mst_decoded')
OVERLAY = os.path.join(ROOT, 'build', 'engine_overlay')

os.environ['MST_DIR'] = MST
sys.path.insert(0, ENGINE)
sys.path.insert(0, OVERLAY)

import exvius_actions as ea          # noqa: E402
import exvius_actions_shops as sh    # noqa: E402
import ffbe_state                    # noqa: E402
import jp_explore                    # noqa: E402
import player_state                  # noqa: E402

RESULTS = []


def check(name, ok, detail=''):
    RESULTS.append((name, bool(ok), detail))
    print(('PASS ' if ok else 'FAIL ') + name + ((' -- ' + detail) if detail and not ok else ''))


def player():
    return ffbe_state.State.player


def fresh_player():
    ffbe_state.State.by_reqid, ffbe_state.State.by_token = {}, {}
    ffbe_state.State.player = player_state.PlayerState(player_state.default_state(), mode='live')
    jp_explore.install(None)
    return ffbe_state.State.player


def add_unit(master_id, iid):
    unit = player().grant_unit(master_id, instance_id=iid)
    assert unit is not None, master_id
    return unit


# --- 1. Endpoint registration ----------------------------------------------------------------------
fresh_player()
for cls, token, enc, reqid in jp_explore.EXPLORE_ENDPOINTS:
    ep_req = ffbe_state.State.by_reqid.get(reqid)
    ep_tok = ffbe_state.State.by_token.get(token) or []
    check(f'endpoint {cls} registered',
          isinstance(ep_req, dict) and ep_req.get('encode_key') == enc
          and any(h.get('request_id') == reqid for h in ep_tok),
          repr((ep_req, ep_tok)))

# --- 2. groups() emits 2J1wCyhQ and w46Zt1MT -------------------------------------------------------
grp = player().groups()
infos = grp.get('2J1wCyhQ') or []
sched = grp.get('w46Zt1MT') or []
check('groups: 5 explore decks in 2J1wCyhQ',
      len(infos) == 5 and [r['r21y0YzS'] for r in infos] == ['1', '2', '3', '4', '5'],
      repr(infos))
check('groups: deck 5 pre-opened (~10y)',
      int(infos[4]['zI5a9LPo']) > int(time.time()) + 5 * 365 * 86400,
      repr(infos[4]))
check('groups: w46Zt1MT has default open area 100 in Korean',
      len(sched) >= 1 and sched[0]['x5huPsU6'] == '100' and sched[0]['G4L0YIB2'] == '라티우스의 숲'
      and '20:107000100:1' in sched[0]['dX6cor8j'],
      repr(sched[:1]))

# Unlock area 110 switch (10007400) and verify schedule grows
pos110 = player_state.switch_position('10007400')
player().grant_switch(pos110[0], pos110[1])
sched2 = player().groups().get('w46Zt1MT') or []
check('groups: unlocking switch 10007400 opens area 110 (세이렌의 탑)',
      any(r['x5huPsU6'] == '110' and r['G4L0YIB2'] == '세이렌의 탑' for r in sched2),
      repr([r['x5huPsU6'] for r in sched2]))

# --- 3. ExploreEntryRequest (Tnkz60cb) -------------------------------------------------------------
entry_out = ea.HANDLERS['Tnkz60cb']({}, {})
entry_applied = player().apply_to_reply(entry_out, reply_id='Tnkz60cb')
check('ExploreEntryRequest: returns 2J1wCyhQ, w46Zt1MT, 3oU9Ktb7 without B71MekS8',
      '2J1wCyhQ' in entry_applied and 'w46Zt1MT' in entry_applied and '3oU9Ktb7' in entry_applied
      and 'B71MekS8' not in entry_applied,
      repr(list(entry_applied.keys())))

# --- 4. ExploreSettingRequest (f8Q0BJVX) -----------------------------------------------------------
_tmr_units = player_state._load_ndjson('F_UNIT_MST.ndjson', '3HriTp6B')
_tmr_mid = next(
    r['3HriTp6B'] for r in _tmr_units.values()
    if str(r.get('9mu4boy7') or '').strip() and str(r.get('5Mgpv8hJ') or '0') == '0'
)
u1 = add_unit(_tmr_mid, 910000001)
u1['affinity_points'] = ['990', '']
u2 = add_unit('100000202', 910000002)
set_ok = ea.HANDLERS['f8Q0BJVX']({}, {
    'oeKTZh78': [{'r21y0YzS': '1', 'x5huPsU6': '100', '9sE0nJPi': '50', '2A6fYiEC': f'910000001:{_tmr_mid}'}],
})
check('ExploreSettingRequest: saves area/time/units on deck 1',
      set_ok.get('2J1wCyhQ', [{}])[0].get('2A6fYiEC') == f'910000001:{_tmr_mid}'
      and set_ok.get('2J1wCyhQ', [{}])[0].get('9sE0nJPi') == '50',
      repr(set_ok.get('2J1wCyhQ', [{}])[0]))

# Rejects locked area 190
set_bad_area = ea.HANDLERS['f8Q0BJVX']({'SENTINEL': 1}, {
    'oeKTZh78': [{'r21y0YzS': '1', 'x5huPsU6': '190', '9sE0nJPi': '10', '2A6fYiEC': f'910000001:{_tmr_mid}'}],
})
check('ExploreSettingRequest: rejects locked area 190',
      set_bad_area == {'SENTINEL': 1},
      repr(set_bad_area))

# --- 5. ExploreStartRequest (FR4ISN7P) & deployed protection ---------------------------------------
# Rejects empty units
start_empty = ea.HANDLERS['FR4ISN7P']({'SENTINEL': 1}, {
    'oeKTZh78': [{'r21y0YzS': '1', 'x5huPsU6': '100', '9sE0nJPi': '50', '2A6fYiEC': ''}],
})
check('ExploreStartRequest: rejects empty units', start_empty == {'SENTINEL': 1})

# Rejects locked deck 2 before purchase
start_locked = ea.HANDLERS['FR4ISN7P']({'SENTINEL': 1}, {
    'oeKTZh78': [{'r21y0YzS': '2', 'x5huPsU6': '100', '9sE0nJPi': '10', '2A6fYiEC': '910000002:100000202'}],
})
check('ExploreStartRequest: rejects locked deck 2', start_locked == {'SENTINEL': 1})

# Start deck 1
start_ok = ea.HANDLERS['FR4ISN7P']({}, {
    'oeKTZh78': [{'r21y0YzS': '1', 'x5huPsU6': '100', '9sE0nJPi': '50', '2A6fYiEC': f'910000001:{_tmr_mid}'}],
})
d1 = start_ok.get('2J1wCyhQ', [{}])[0]
check('ExploreStartRequest: deck 1 state=2 (EXPLORING) and unit protected in deployed_unit_ids',
      d1.get('RBcpE27S') == '2' and '910000001' in sh.deployed_unit_ids(player()),
      repr(d1))

# Rejects busy unit 910000001 on deck 5
start_busy = ea.HANDLERS['FR4ISN7P']({'SENTINEL': 1}, {
    'oeKTZh78': [{'r21y0YzS': '5', 'x5huPsU6': '100', '9sE0nJPi': '10', '2A6fYiEC': f'910000001:{_tmr_mid}'}],
})
check('ExploreStartRequest: rejects busy unit already in deck 1', start_busy == {'SENTINEL': 1})

# --- 6. ShopUseRequest (73SD2aMR, shop 70) slot expansion ------------------------------------------
player().currencies['lapis_free'] = 500
lapis_before = player().currencies['lapis_free']
shop_out = player().apply_shop_use({}, reply_id='73SD2aMR', plaintext=json.dumps({
    'L5Nj3cKE': [{'gdR2tJI9': '70', 'Vt2I4RjX': '2'}],
}))
check('ShopUseRequest shop 70: deducts 300 lapis and opens deck 2',
      player().currencies['lapis_free'] == lapis_before - 300
      and int(shop_out['2J1wCyhQ'][1]['zI5a9LPo']) > int(time.time()) + 20 * 86400,
      repr((player().currencies['lapis_free'], shop_out.get('2J1wCyhQ', [{}, {}])[1])))

# Now deck 2 can start exploring
start_d2 = ea.HANDLERS['FR4ISN7P']({}, {
    'oeKTZh78': [{'r21y0YzS': '2', 'x5huPsU6': '100', '9sE0nJPi': '10', '2A6fYiEC': '910000002:100000202'}],
})
check('ExploreStartRequest: deck 2 starts after shop 70 purchase',
      start_d2.get('2J1wCyhQ', [{}, {}])[1].get('RBcpE27S') == '2',
      repr(start_d2.get('2J1wCyhQ', [{}, {}])[1]))

# --- 7. ExploreRetireRequest (t8Yd2Pcy) ------------------------------------------------------------
retire_out = ea.HANDLERS['t8Yd2Pcy']({}, {
    'oeKTZh78': [{'r21y0YzS': '2', 'x5huPsU6': '100', '9sE0nJPi': '10', '2A6fYiEC': '910000002:100000202'}],
})
check('ExploreRetireRequest: deck 2 returns to state=1 (IDLE) keeping selection',
      retire_out.get('2J1wCyhQ', [{}, {}])[1].get('RBcpE27S') == '1'
      and retire_out.get('2J1wCyhQ', [{}, {}])[1].get('2A6fYiEC') == '910000002:100000202',
      repr(retire_out.get('2J1wCyhQ', [{}, {}])[1]))

# --- 8. ExploreRewardGetRequest (XG3CwM1N): timing grace + rewards + growth ------------------------
# Too early -> refused
rew_early = ea.HANDLERS['XG3CwM1N']({'SENTINEL': 1}, {
    'oeKTZh78': [{'r21y0YzS': '1', 'x5huPsU6': '100', '9sE0nJPi': '50', '2A6fYiEC': '910000001:100000102'}],
})
check('ExploreRewardGetRequest: refuses before ends_at - 10s', rew_early == {'SENTINEL': 1})

# Within 5s grace window -> succeeds, grants items/gil/exp/tmr, emits 09HRWXDf + 8gSkPD6b without B71MekS8
deck1_state = player().data['jp_explore']['decks']['1']
deck1_state['ends_at'] = time.time() + 5.0
gil_before = int(player().currencies.get('gil') or 0)
exp_before = int(player().roster_row('910000001').get('total_exp') or 0)
tmr_before = int((player().roster_row('910000001').get('affinity_points') or ['0'])[0] or 0)

rew_out = ea.HANDLERS['XG3CwM1N']({'LhVz6aD2': []}, {
    'oeKTZh78': [{'r21y0YzS': '1', 'x5huPsU6': '100', '9sE0nJPi': '50', '2A6fYiEC': '910000001:100000102'}],
})
rew_applied = player().apply_to_reply(rew_out, reply_id='XG3CwM1N')
gil_after = int(player().currencies.get('gil') or 0)
exp_after = int(player().roster_row('910000001').get('total_exp') or 0)
tmr_after = int((player().roster_row('910000001').get('affinity_points') or ['0'])[0] or 0)

check('ExploreRewardGetRequest: returns 09HRWXDf + 8gSkPD6b + 2J1wCyhQ without B71MekS8',
      '09HRWXDf' in rew_applied and '8gSkPD6b' in rew_applied and 'B71MekS8' not in rew_applied
      and rew_applied['2J1wCyhQ'][0]['RBcpE27S'] == '1'
      and 'gdUu61HX' in rew_applied['09HRWXDf'][0]
      and '910000001@' in rew_applied['09HRWXDf'][0].get('Qic38SuC', ''),
      repr((list(rew_applied.keys()), rew_applied.get('09HRWXDf'))))
check('ExploreRewardGetRequest: credits gil, unit EXP, and TMR points',
      gil_after > gil_before and exp_after > exp_before and tmr_after > tmr_before,
      f'gil {gil_before}->{gil_after}, exp {exp_before}->{exp_after}, tmr {tmr_before}->{tmr_after}')

# --- 9. Fixed 2.0x Trust Bonus ---------------------------------------------------------------------
from fractions import Fraction
check('Fixed 2.0x trust bonus: _login_trust_mag returns 2 and _team_row i6qUd7bG >= 6',
      jp_explore._login_trust_mag(player()) == Fraction(2)
      and int(player()._team_row().get('i6qUd7bG') or 0) >= 6,
      repr((jp_explore._login_trust_mag(player()), player()._team_row().get('i6qUd7bG'))))

# --- 10. Esper ore (幻鉱) rewards in schedule & haul ------------------------------------------------
import random
check('Schedule dX6cor8j includes esper_ore for all 10 areas',
      all(f"20:{a['esper_ore']}:1" in jp_explore._reward_list_text(a) for a in jp_explore.AREAS),
      repr([a.get('esper_ore') for a in jp_explore.AREAS]))
rng_ore = random.Random(42)
seen_esper_ores = set()
for _ in range(30):
    items, _, _, _, _ = jp_explore._roll_haul(jp_explore.AREA_BY_ID[120], 50, rng_ore, 0.0)
    for iid, cnt in items:
        if iid == '106210300' and cnt > 0:
            seen_esper_ores.add(iid)
check('Explore haul drops area esper_ore (赤幻鉱 106210300 in area 120)',
      '106210300' in seen_esper_ores,
      repr(seen_esper_ores))

# --- summary ---------------------------------------------------------------------------------------
failed = [name for name, ok, _ in RESULTS if not ok]
print('\n%d/%d passed' % (len(RESULTS) - len(failed), len(RESULTS)))
if failed:
    print('FAILED: ' + ', '.join(failed))
raise SystemExit(1 if failed else 0)
