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

COW_MID = '98000018'
JP_MID = '71000101'
XENOSTONE = 1209001426


def _run(case: str) -> None:
    env = dict(os.environ)
    env['MST_DIR'] = str(STATIC / 'mst_decoded')
    env['TEXT_DIR'] = str(STATIC / 'text_decoded')
    env.pop('PYTHONPATH', None)
    res = subprocess.run([sys.executable, '-I', '-X', 'utf8', str(FILE), '--case', case],
                         capture_output=True, text=True, env=env, cwd=str(ROOT))
    if res.returncode != 0:
        raise AssertionError((res.stdout or '') + (res.stderr or ''))


def test_cow_mission_end_settles_cow_rewards_once():
    _run('settle')


def test_non_cow_mission_end_is_unchanged():
    _run('non_cow')


def _boot():
    import site
    sys.path.append(site.getusersitepackages())
    sys.path[:0] = [str(ROOT / 'build/engine_overlay'), str(ENGINE)]
    import capture_server as cs
    import ffbe_player as fp
    import jp_compat
    import player_state as ps

    ps.MST_DIR = str(STATIC / 'mst_decoded')
    fp.MST_DIR = str(STATIC / 'mst_decoded')
    fp.DATA_ROOT = str(ROOT / 'build/out/jp_offline/engine')
    jp_compat.install(cs)
    return fp, ps, jp_compat


def _player(ps, mid):
    p = ps.PlayerState(ps.default_state(), mode='live')
    p.data['exvius_repeat'] = {'attempt': {'mid': mid, 'status': 'pending'}}
    return p


def _spies(jp_compat):
    calls = []
    grants = []
    real_process = jp_compat.process_v021_mission_clear
    real_grant = jp_compat._grant_v021_reward_list

    def process_spy(player, mid, spec, *args, **kwargs):
        calls.append(str(mid))
        return real_process(player, mid, spec, *args, **kwargs)

    def grant_spy(player, rows, *args, **kwargs):
        grants.extend(dict(r) for r in (rows or ()) if isinstance(r, dict))
        return real_grant(player, rows, *args, **kwargs)

    jp_compat.process_v021_mission_clear = process_spy
    jp_compat._grant_v021_reward_list = grant_spy
    return calls, grants


def _case_settle():
    fp, ps, jp_compat = _boot()
    import jp_equip_grow

    calls, grants = _spies(jp_compat)
    p = _player(ps, COW_MID)
    fp.State.player = p
    attempt = p.data['exvius_repeat']['attempt']
    before = dict(attempt)
    attempt.update(status='completed', cleared=True, normal_rewards_recorded=True)

    out = {'09HRWXDf': [{}], 'TQ5AJd2K': [{'qo3PECw6': COW_MID}]}
    res = jp_equip_grow.cow_mission_end_credit(p, out, before)

    assert calls == [COW_MID], calls
    assert attempt.get('v021_gl_paid') is True, attempt
    cow = (p.data.get('v021_cow') or {}).get('9530') or {}
    # No active/cow_levels selection: direct-level contract defaults to Lv.1
    # (never the retired fixed target_level=15).
    assert int(cow.get('rewarded_level') or 0) == 1, cow
    assert 1 in [int(x) for x in cow.get('first_clear_tiers') or ()], cow
    assert any(int(r.get('kind', 0)) == 20 and int(r.get('id', 0)) == XENOSTONE
               and int(r.get('count', 0)) > 0 for r in grants), grants
    assert isinstance(res, dict) and res['09HRWXDf'][0].get('REB5tAL9'), res

    level_after = cow.get('rewarded_level')
    tiers_after = list(cow.get('first_clear_tiers') or ())
    used = dict(attempt)
    grants_before = len(grants)
    out2 = {'09HRWXDf': [{}], 'TQ5AJd2K': [{'qo3PECw6': COW_MID}]}
    res2 = jp_equip_grow.cow_mission_end_credit(p, out2, used)

    assert res2 is out2 and res2['09HRWXDf'] == [{}], res2
    assert calls == [COW_MID], calls
    assert len(grants) == grants_before, grants[grants_before:]
    assert cow.get('rewarded_level') == level_after
    assert list(cow.get('first_clear_tiers') or ()) == tiers_after


def _case_non_cow():
    fp, ps, jp_compat = _boot()
    import jp_equip_grow

    calls, grants = _spies(jp_compat)
    p = _player(ps, JP_MID)
    fp.State.player = p
    attempt = p.data['exvius_repeat']['attempt']
    before = dict(attempt)
    attempt.update(status='completed', cleared=True, normal_rewards_recorded=True)

    out = {'09HRWXDf': [{}]}
    res = jp_equip_grow.cow_mission_end_credit(p, out, before)

    assert res is out and res['09HRWXDf'] == [{}]
    assert not calls and not grants, (calls, grants)
    assert 'v021_cow' not in p.data, p.data.get('v021_cow')
    assert not attempt.get('v021_gl_paid'), attempt


if __name__ == '__main__':
    case = sys.argv[sys.argv.index('--case') + 1] if '--case' in sys.argv else ''
    {'settle': _case_settle, 'non_cow': _case_non_cow}[case]()
