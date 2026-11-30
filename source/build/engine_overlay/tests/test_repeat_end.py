"""Repeat-MissionEnd idempotency test (build/engine_overlay/jp_repeat_end.py).

Runs on a PC against the ENGINE SOURCE modules (read-only) plus the overlay module, with a stand-in player.
The engine's own claim functions are exercised for real; the credit transform is replaced by a stub that
writes the same kind of result rows and "pays" gil, so the test checks OUR wrapper's decision (replay vs
refuse) without needing master data, a save file or a device.

Checks:
  (a) a SECOND End for the same completed mission keeps the clear in the reply and does not re-score the
      mission-clear / daily-quest counters (the original `apply_progress` is driven with `reply_id=None`);
  (b) rewards (gil here; exp/items/rank in the real transform) are not paid a second time and the reply
      carries the FIRST End's result rows verbatim;
  (c) another mission's End with no pending attempt is NOT treated as a repeat (the engine's refusal path).

Usage: python -I -X utf8 build/engine_overlay/tests/test_repeat_end.py
Engine server path defaults to <repo>/../ffbe_offline_modfix/upstream/source/server; override with
EXVIUS_ENGINE_SERVER.
"""
import copy
import json
import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
ENGINE = Path(os.environ.get('EXVIUS_ENGINE_SERVER')
              or (ROOT.parent / 'ffbe_offline_modfix/upstream/source/server'))
if not (ENGINE / 'ffbe_battle.py').is_file():
    raise SystemExit('engine server source not found: ' + str(ENGINE))
sys.path.insert(0, str(ENGINE))
sys.path.insert(0, str(ROOT / 'build/engine_overlay'))

import exvius_repeat as er          # noqa: E402
import ffbe_battle as fb            # noqa: E402
import ffbe_player as fp            # noqa: E402
import ffbe_state                   # noqa: E402
import jp_repeat_end as jre         # noqa: E402

MISSION, OTHER = '1110303', '1110302'
FAILS = []


def check(name, ok, detail=''):
    print(('PASS  ' if ok else 'FAIL  ') + name + (('  -> ' + detail) if detail and not ok else ''))
    if not ok:
        FAILS.append(name)


def body(mid):
    return json.dumps({'jQsE54Iz': [{'qo3PECw6': mid}],
                       '09HRWXDf': [{'S4U09svH': '648', 'Wdi3MAs2': '58'}]})


def spec():
    return {'09HRWXDf': [{'S4U09svH': '648', 'Wdi3MAs2': '58'}],
            'TQ5AJd2K': [{'qo3PECw6': '1110303', 'qdhWF7z9': '', 'wf5Toh4k': ''}]}


class Player:
    def __init__(self):
        self.mode = 'normal'
        self.dirty = False
        self.data = {}
        self.gil = 0
        self.bumps = []

    def progress_value(self, key):
        return 0

    def bump_progress(self, key, amount=1, *args, **kwargs):
        self.bumps.append(key)
        return amount


# ---- (a)+(b): credits -------------------------------------------------------
credit_calls = []


def fake_credit(plaintext, spec=None):
    """Stands in for ffbe_battle.credit_mission_rewards: pay gil once, write the result rows."""
    credit_calls.append(plaintext)
    if not isinstance(spec, dict) or '09HRWXDf' not in spec:
        return spec
    req = json.JSONDecoder().raw_decode(plaintext)[0]
    player = ffbe_state.State.player
    attempt = player.data.setdefault('exvius_repeat', {}).setdefault('attempt', {})
    attempt['normal_rewards_recorded'] = True           # what the engine's claim does on a real credit
    player.gil += int(req['09HRWXDf'][0].get('Wdi3MAs2') or 0)
    out = copy.deepcopy(spec)
    for row in out['09HRWXDf']:
        row['Qic38SuC'] = 'party:rows:from-first-end'
        row['GfQmi4h5'] = '0'
    out['B71MekS8'] = []
    return out


fb.credit_mission_rewards = fake_credit
jre.install()
wrapped_credit, wrapped_progress = fb.credit_mission_rewards, fp.apply_progress
jre.install()
check('second install is a no-op (no double wrap)',
      fb.credit_mission_rewards is wrapped_credit and fp.apply_progress is wrapped_progress)

player = Player()
player.data = {'exvius_repeat': {'attempt': {'mid': MISSION, 'sequence': 1, 'status': 'pending'}}}
ffbe_state.State.player = player

first_in = spec()
first_out = fb.credit_mission_rewards(body(MISSION), first_in)
attempt = player.data['exvius_repeat']['attempt']
check('first End credits and stores the reply snapshot',
      player.gil == 58 and isinstance(attempt.get(jre.SNAPSHOT_KEY), dict), 'gil=%r' % player.gil)

# What the engine does later in the same first End: complete_attempt + claim_quest_progress.
attempt['status'], attempt['cleared'] = 'completed', True
attempt['quest_progress_recorded'] = True

second_out = fb.credit_mission_rewards(body(MISSION), spec())
check('second End: credit transform NOT called again', len(credit_calls) == 1, str(len(credit_calls)))
check('second End: gil not paid twice', player.gil == 58, str(player.gil))
check('second End: reply carries the first End result rows verbatim',
      second_out['09HRWXDf'] == first_out['09HRWXDf']
      and second_out.get('B71MekS8') == first_out.get('B71MekS8'))
check('second End: caller spec untouched', 'Qic38SuC' not in spec()['09HRWXDf'][0])
check('engine still refuses a second normal-reward claim',
      er.claim_mission_rewards(player, MISSION) is False)
check('engine still refuses a second quest-progress claim',
      er.claim_quest_progress(player, MISSION) is False)

# (c) another mission, and a completed attempt with no snapshot: the engine's own refusal path runs.
before = len(credit_calls)
fb.credit_mission_rewards(body(OTHER), spec())
check('other mission is not replayed (original path runs)', len(credit_calls) == before + 1)

nostore = Player()
nostore.data = {'exvius_repeat': {'attempt': {
    'mid': MISSION, 'sequence': 2, 'status': 'completed', 'cleared': True,
    'normal_rewards_recorded': True, 'quest_progress_recorded': True}}}
ffbe_state.State.player = nostore
before = len(credit_calls)
nostore_out = fb.credit_mission_rewards(body(MISSION), spec())
check('completed attempt without snapshot serves zeros, not the original path',
      len(credit_calls) == before and 'B71MekS8' not in nostore_out)

# ---- (a): progress ----------------------------------------------------------
score_calls = []


def fake_score(plaintext):
    score_calls.append(plaintext)
    return True


fp.score_completed_quest_mission = fake_score
fp._daily_quests_for_action = lambda action, p: [('daily/key', 'daily-quest', 3)] if action else []

player = Player()
player.data = {'exvius_repeat': {'attempt': {'mid': MISSION, 'sequence': 3, 'status': 'pending'}}}
ffbe_state.State.player = player
first_spec = fp.apply_progress(spec(), 'x5Unqg2d', body(MISSION))
first_marks = (len(score_calls), len(player.bumps))
check('first End scores the clear and the daily quest', first_marks == (1, 1), str(first_marks))

attempt = player.data['exvius_repeat']['attempt']
attempt['status'], attempt['cleared'], attempt['quest_progress_recorded'] = 'completed', True, True
attempt['normal_rewards_recorded'] = True
second_spec = fp.apply_progress(spec(), 'x5Unqg2d', body(MISSION))
check('second End does not re-score the mission clear', len(score_calls) == 1, str(len(score_calls)))
check('second End does not bump the daily quest again', len(player.bumps) == 1, str(len(player.bumps)))
check('second End still serves the reply groups unchanged',
      second_spec.get('TQ5AJd2K') == first_spec.get('TQ5AJd2K'))

fp.apply_progress(spec(), 'x5Unqg2d', body(OTHER))
check('another mission still reaches the scoring path', len(score_calls) == 2, str(len(score_calls)))
check('repeat_end() is None for another mission', jre.repeat_end(body(OTHER)) is None)

# (d) a save that repeated its End BEFORE this fix has a completed attempt but no snapshot: the reply must
# still carry the clear, pay nothing, and zero the acquisition numbers / omit the item lists.
stuck = Player()
stuck.data = {'exvius_repeat': {'attempt': {
    'mid': MISSION, 'sequence': 4, 'status': 'completed', 'cleared': True,
    'normal_rewards_recorded': True, 'quest_progress_recorded': True}}}
ffbe_state.State.player = stuck
stuck_in = {'09HRWXDf': [{'kcb0tsM6': '129', '16LQuC5r': '58', 'wuUakq71': '10',
                          'Qic38SuC': 'template:party', 'xF9Sr1a6': '20:1:1',
                          'GfQmi4h5': '5', 'REB5tAL9': '0@50:1:20@0'}],
            'TQ5AJd2K': [{'qo3PECw6': MISSION, 'qdhWF7z9': '', 'wf5Toh4k': ''}]}
before = len(credit_calls)
stuck_out = fb.credit_mission_rewards(body(MISSION), stuck_in)
row = stuck_out['09HRWXDf'][0]
check('(d) no snapshot: credit transform NOT called, nothing paid',
      len(credit_calls) == before and stuck.gil == 0)
check('(d) no snapshot: exp/gil/rank zeroed', (row['kcb0tsM6'], row['16LQuC5r'], row['wuUakq71']) == ('0', '0', '0'),
      str(row))
check('(d) no snapshot: item and bonus lists omitted',
      not ({'xF9Sr1a6', 'GfQmi4h5', 'REB5tAL9'} & set(row)))
check('(d) no snapshot: clear/challenge groups untouched',
      stuck_out['TQ5AJd2K'] == stuck_in['TQ5AJd2K'])
check('(d) no snapshot: progress side treats it as a repeat',
      jre.repeat_progress(body(MISSION)) is not None)

# A snapshot that cannot be stored must not break the reply (the grant already happened).
saved_remember = jre._remember


def broken_remember(*args, **kwargs):
    raise OSError('disk full')


jre._remember = broken_remember
exc_player = Player()
exc_player.data = {'exvius_repeat': {'attempt': {
    'mid': MISSION, 'sequence': 5, 'status': 'pending'}}}
ffbe_state.State.player = exc_player
try:
    exc_out = fb.credit_mission_rewards(body(MISSION), spec())
    exc_ok = True
except Exception:  # noqa: BLE001
    exc_out, exc_ok = None, False
finally:
    jre._remember = saved_remember
check('snapshot write failure does not break the reply',
      exc_ok and exc_out['09HRWXDf'][0].get('Qic38SuC') == 'party:rows:from-first-end')
check('snapshot write failure leaves no snapshot',
      jre.SNAPSHOT_KEY not in exc_player.data['exvius_repeat']['attempt'])

# A non-MissionEnd request (e.g. TfaMissionStartRequest BSq28mwY carrying jQsE54Iz.qo3PECw6 but no
# 09HRWXDf) on the same completed mission must NEVER be treated as a repeat End or receive 09HRWXDf.
start_player = Player()
start_player.data = {'exvius_repeat': {'attempt': {
    'mid': MISSION, 'sequence': 6, 'status': 'completed', 'cleared': True,
    'normal_rewards_recorded': True, 'quest_progress_recorded': True,
    jre.SNAPSHOT_KEY: {'rows': [{'xF9Sr1a6': '20:101000100:1'}]},
}}}
ffbe_state.State.player = start_player
start_body = json.dumps({'jQsE54Iz': [{'qo3PECw6': MISSION}]})
start_spec = {'JR7jZci2': [], 'LhVz6aD2': [{}]}
before = len(credit_calls)
start_out = fb.credit_mission_rewards(start_body, start_spec)
check('TfaMissionStartRequest is not treated as repeat_end',
      jre.repeat_end(start_body) is None and jre.repeat_progress(start_body) is None)
check('TfaMissionStartRequest does not receive injected 09HRWXDf',
      '09HRWXDf' not in start_out and len(credit_calls) == before + 1)

# An End with NO attempt at all can never be a repeat: the original (refusal) path still runs.
none = Player()
none.data = {}
ffbe_state.State.player = none
before = len(credit_calls)
fb.credit_mission_rewards(body(MISSION), spec())
check('no attempt at all still takes the original path', len(credit_calls) == before + 1)

print('')
if FAILS:
    print('FAILED: %d check(s): %s' % (len(FAILS), ', '.join(FAILS)))
    raise SystemExit(1)
print('OK: all repeat-end checks passed')
