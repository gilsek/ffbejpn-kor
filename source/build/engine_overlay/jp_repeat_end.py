"""A SECOND MissionEnd for the SAME loaded attempt: score and serve it idempotently, without paying twice.

JP 11.0.0 story endings send `MissionEndRequest` twice for one mission: the first End settles the attempt
(rewards, `clear_mission` switch, quest counters), the second arrives after the ending scene
(`F_STORY_EVENT_MST` 1004002 "main1-4_ED" for mission 1110303, required switch 10006300 / forbidden 10006002
in `F_MAP_EVENT_MST`). The engine's duplicate guard (`exvius_repeat.claim_mission_rewards` /
`claim_quest_progress`) correctly refuses to pay a second time, but it also drops the CLEAR from the reply:
the result rows (`09HRWXDf`: `Qic38SuC`, `GfQmi4h5`, the drop channel) are not written and the mission-clear
quest scoring is skipped, so the client never sees the clear it just made and replays the ending.

This module makes the retry idempotent instead of merely refused (installed from `jp_compat.install`, which
`android_game.start` calls; the file is packed because every `build/engine_overlay/` file replaces/joins the
engine archive -- see `build/jp_offline_build.py` `patch_engine`):

  * `credit_mission_rewards` -- on a repeat End, serve the FIRST End's result rows from a snapshot stored in
    the attempt record (`repeat_end_reply`). Nothing is granted again: the original transform (and its item,
    gil, exp, rank and lapis credits) is not called. A save that repeated its End before this fix has no
    snapshot; for it the same rule applies, but the rows are served with the acquisition numbers zeroed and
    the item/reward lists omitted (the engine's own "no loot" shape), never by running the transform.
  * `apply_progress` -- on a repeat End, run the original with `reply_id=None`, which skips both the
    mission-clear scoring and the daily-quest bump (the first End already did them, `quest_progress_recorded`
    is set) while still PROJECTING the counters into the reply, exactly as on the first End.

A different mission, a pending attempt, or a cleared-but-never-scored attempt is untouched: the engine's own
"no unpaid loaded attempt" refusal still applies to those, so repeat farming is unchanged.
"""
import copy
import json

MISSION_END_REPLIES = ('x5Unqg2d', 'JiglLZx6')   # ffbe_config.PROGRESS_REQUESTS['mission_clear']
SNAPSHOT_KEY = 'repeat_end_reply'
SERVED_KEY = 'repeat_end_served'
_INSTALLED = False


def _player():
    from ffbe_state import State
    return State.player


def _attempt(player=None):
    player = player if player is not None else _player()
    if player is None or getattr(player, 'mode', '') == 'frozen':
        return None
    return (player.data.get('exvius_repeat') or {}).get('attempt') or None


def _request_mid(plaintext):
    from ffbe_battle import mission_id_from
    try:
        return mission_id_from(plaintext)
    except Exception:  # noqa: BLE001 - an unparseable body is simply not a repeat
        return None


def _has_request_result(plaintext):
    if not plaintext:
        return False
    try:
        req = json.JSONDecoder().raw_decode(plaintext)[0]
    except Exception:  # noqa: BLE001 - unparseable body has no result group
        return False
    rows = req.get('09HRWXDf') if isinstance(req, dict) else None
    return isinstance(rows, list) and bool(rows) and isinstance(rows[0], dict)


def completed_attempt(plaintext, player=None):
    """The attempt record when this request repeats a mission whose attempt already COMPLETED on a clear."""
    if not _has_request_result(plaintext):
        return None
    mid = _request_mid(plaintext)
    attempt = _attempt(player)
    if not mid or not attempt:
        return None
    if (attempt.get('mid') != str(mid) or attempt.get('status') != 'completed'
            or attempt.get('cleared') is not True):
        return None
    return attempt


def repeat_end(plaintext, player=None):
    """The attempt record when this End repeats a clear the engine has already PAID for.

    Keyed on the attempt record, not on a new one: a real re-clear (a new mission load) replaces it via
    `exvius_repeat.begin_attempt`, so it can never be mistaken for a repeat.
    """
    attempt = completed_attempt(plaintext, player)
    if attempt is None or not attempt.get('normal_rewards_recorded'):
        return None
    return attempt


def repeat_progress(plaintext, player=None):
    """The attempt record when this End repeats a clear whose quest counters were already scored.

    `quest_progress_recorded` is set by `exvius_repeat.claim_quest_progress` inside
    `score_completed_quest_mission`, i.e. only after the FIRST End's scoring ran, and it lives on the same
    attempt record, so a new attempt (a real re-clear) never looks like a repeat.
    """
    attempt = completed_attempt(plaintext, player)
    if attempt is None or not attempt.get('quest_progress_recorded'):
        return None
    return attempt


def _remember(out, spec, plaintext):
    """Store the credit transform's reply rows on the attempt so a repeat can serve them verbatim."""
    from ffbe_config import RESULT_TAG
    mid = _request_mid(plaintext)
    attempt = _attempt()
    if not mid or not attempt or attempt.get('mid') != str(mid):
        return
    if not attempt.get('normal_rewards_recorded'):
        return
    if not isinstance(out, dict) or not isinstance(out.get(RESULT_TAG), list):
        return
    stored = {'rows': copy.deepcopy(out[RESULT_TAG])}
    if isinstance(spec, dict):
        extras = {key: copy.deepcopy(value) for key, value in out.items()
                  if key != RESULT_TAG and key not in spec}
        if extras:
            stored['extra'] = extras
    attempt[SNAPSHOT_KEY] = stored
    player = _player()
    if player is not None:
        player.dirty = True


def _replay(spec, attempt):
    """Answer a repeat End with the first End's credit result; no state transaction is run."""
    from ffbe_config import RESULT_TAG
    stored = attempt.get(SNAPSHOT_KEY) or {}
    rows = stored.get('rows')
    if not isinstance(spec, dict) or not isinstance(rows, list):
        return spec
    out = copy.deepcopy(spec)
    out[RESULT_TAG] = copy.deepcopy(rows)
    for key, value in (stored.get('extra') or {}).items():
        out[key] = copy.deepcopy(value)
    if not attempt.get(SERVED_KEY):
        attempt[SERVED_KEY] = True
        player = _player()
        if player is not None:
            player.dirty = True
        print('JP repeat-end: mission %s End repeated -> first-clear result served, no rewards paid'
              % attempt.get('mid'), flush=True)
    return out


ZERO_TOKENS = ('kcb0tsM6', '16LQuC5r', 'wuUakq71', 'kWb1Q7NT')   # unit exp, bonus gil, rank points, stolen gil
STEAL_ITEM_TOKENS = ('Iyx9Bos7', 'E6kmo39Q', '3ueDCf8Y')         # steal equip/materia/important (Sp7fF6I9 is in RESULT_ITEM_TOKENS)
BONUS_TOKENS = ('GfQmi4h5', 'REB5tAL9')                          # rank-up lapis, challenge rewards
ZERO_KEY = 'repeat_end_zero_served'


def _zero_reply(spec, attempt):
    """A repeat End with NO first-clear snapshot (the save predates the snapshot): serve the result rows
    with every ACQUISITION number zeroed / item lists omitted, so the screen reports the clear and pays
    nothing. Clear flags, the mission id and the switch group ride other groups and are untouched.

    Field basis: the reply template's rows (`responses.json` x5Unqg2d: kcb0tsM6/16LQuC5r/wuUakq71 and the
    six `RESULT_ITEM_TOKENS`) plus the engine's own "no loot" rule in `mission_end_echo` (an EMPTY item CSV
    is unsafe, so the item keys are OMITTED). No first-clear reply body is recorded for this save, so the
    coordinator's fallback applies: the structure stays, the acquisition values go to zero/absent.
    """
    from ffbe_config import RESULT_TAG, RESULT_ITEM_TOKENS
    from ffbe_battle import RESULT_CAPTURE_TOKEN
    if not isinstance(spec, dict) or not isinstance(spec.get(RESULT_TAG), list):
        return spec
    out = copy.deepcopy(spec)
    lv_info = None
    try:
        from ffbe_battle import mission_lv_info
        from ffbe_state import State
        if State.player is not None:
            lv_info = mission_lv_info(State.player, 0)   # real party ids, BEFORE == AFTER (no gain)
    except Exception:  # noqa: BLE001 - an unavailable party leaves the row's own value alone
        lv_info = None
    for row in out[RESULT_TAG]:
        if not isinstance(row, dict):
            continue
        for token in ZERO_TOKENS:
            if token in row:
                row[token] = '0'
        for token in tuple(RESULT_ITEM_TOKENS) + STEAL_ITEM_TOKENS + (RESULT_CAPTURE_TOKEN,) + BONUS_TOKENS:
            row.pop(token, None)
        if lv_info:
            row['Qic38SuC'] = lv_info
    if not attempt.get(ZERO_KEY):
        attempt[ZERO_KEY] = True
        player = _player()
        if player is not None:
            player.dirty = True
        print('JP repeat-end: mission %s End repeated without a stored first-clear reply -> zeros served'
              % attempt.get('mid'), flush=True)
    return out


def install(server=None):
    global _INSTALLED
    if _INSTALLED:
        print('JP repeat-end: already installed (skip)', flush=True)
        return
    import ffbe_battle as fb
    import ffbe_player as fp

    original_credit = fb.credit_mission_rewards
    original_progress = fp.apply_progress

    def credit_mission_rewards(plaintext, spec=None):
        from ffbe_config import RESULT_TAG
        if not isinstance(spec, dict) or RESULT_TAG not in spec:
            return original_credit(plaintext, spec)
        attempt = repeat_end(plaintext)
        if attempt is not None:
            if isinstance(attempt.get(SNAPSHOT_KEY), dict):
                return _replay(spec, attempt)
            # A save that repeated its End before this fix has no snapshot: still answer with the clear,
            # but with the result rows zeroed -- the original transform (and its grants) is NOT run.
            return _zero_reply(spec, attempt)
        paid_before = bool((_attempt() or {}).get('normal_rewards_recorded'))
        out = original_credit(plaintext, spec)
        if not paid_before:      # this call is what recorded the normal rewards -> snapshot its rows
            try:
                _remember(out, spec, plaintext)
            except Exception as exc:  # noqa: BLE001 - a save that cannot hold the snapshot must still reply
                print('JP repeat-end: snapshot NOT stored (%r); the reply is served without it' % (exc,),
                      flush=True)
        return out

    def apply_progress(spec, reply_id, plaintext=None):
        if reply_id in MISSION_END_REPLIES and repeat_progress(plaintext) is not None:
            # Counters and daily quests were scored on the first End; `reply_id=None` skips both arms and
            # leaves the projection below, so the reply carries the same (already cleared) state.
            return original_progress(spec, None, plaintext)
        return original_progress(spec, reply_id, plaintext)

    fb.credit_mission_rewards = credit_mission_rewards
    fp.apply_progress = apply_progress
    import sys as _sys
    pl = _sys.modules.get('ffbe_pipeline')   # jp_compat imported it before calling us
    if pl is not None:                        # the pipeline holds both names in its own namespace
        pl.credit_mission_rewards = credit_mission_rewards
        pl.apply_progress = apply_progress
    _INSTALLED = True
    print('JP repeat-end: repeated MissionEnd for a completed attempt is scored + served idempotently',
          flush=True)
