import copy
import json

MISSION_END_REPLIES = ('x5Unqg2d', 'JiglLZx6')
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
    attempt = completed_attempt(plaintext, player)
    if attempt is None or not attempt.get('normal_rewards_recorded'):
        return None
    return attempt


def repeat_progress(plaintext, player=None):
    attempt = completed_attempt(plaintext, player)
    if attempt is None or not attempt.get('quest_progress_recorded'):
        return None
    return attempt


def _remember(out, spec, plaintext):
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


ZERO_TOKENS = ('kcb0tsM6', '16LQuC5r', 'wuUakq71', 'kWb1Q7NT')
STEAL_ITEM_TOKENS = ('Iyx9Bos7', 'E6kmo39Q', '3ueDCf8Y')
BONUS_TOKENS = ('GfQmi4h5', 'REB5tAL9')
ZERO_KEY = 'repeat_end_zero_served'


def _zero_reply(spec, attempt):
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
            lv_info = mission_lv_info(State.player, 0)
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


RANK_EXP_TOKEN = 'wuUakq71'
MISSION_RANK_EXP = 'B6H34Mea'


def _with_mission_rank_exp(plaintext, spec):
    from ffbe_config import RESULT_TAG
    rows = spec.get(RESULT_TAG)
    if not isinstance(rows, list) or not rows or not isinstance(rows[0], dict):
        return spec
    try:
        import player_state
        from ffbe_battle import mission_result_from
        mid = _request_mid(plaintext)
        attempt = _attempt() or {}
        if (not mid or attempt.get('mid') != str(mid) or attempt.get('status') != 'pending'
                or attempt.get('normal_rewards_recorded')
                or mission_result_from(plaintext)['cleared'] is not True):
            return spec
        row = player_state.mission_row(mid)
        exp = str((row or {}).get(MISSION_RANK_EXP, ''))
        if not (exp.isascii() and exp.isdigit()) or int(exp) <= 0:
            return spec
    except Exception:
        return spec
    out = copy.deepcopy(spec)
    out[RESULT_TAG][0][RANK_EXP_TOKEN] = exp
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
            return _zero_reply(spec, attempt)
        paid_before = bool((_attempt() or {}).get('normal_rewards_recorded'))
        out = original_credit(plaintext, _with_mission_rank_exp(plaintext, spec))
        if not paid_before:
            try:
                _remember(out, spec, plaintext)
            except Exception as exc:  # noqa: BLE001 - a save that cannot hold the snapshot must still reply
                print('JP repeat-end: snapshot NOT stored (%r); the reply is served without it' % (exc,),
                      flush=True)
        return out

    def apply_progress(spec, reply_id, plaintext=None):
        if reply_id in MISSION_END_REPLIES and repeat_progress(plaintext) is not None:
            return original_progress(spec, None, plaintext)
        return original_progress(spec, reply_id, plaintext)

    fb.credit_mission_rewards = credit_mission_rewards
    fp.apply_progress = apply_progress
    import sys as _sys
    pl = _sys.modules.get('ffbe_pipeline')
    if pl is not None:
        pl.credit_mission_rewards = credit_mission_rewards
        pl.apply_progress = apply_progress
    _INSTALLED = True
    print('JP repeat-end: repeated MissionEnd for a completed attempt is scored + served idempotently',
          flush=True)
