
import json
import os
import subprocess
import sys
import tempfile
import time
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

AREA = '9530'
SEASON = 1


def _pending(state_file: str) -> str:
    return os.path.join(os.path.dirname(state_file), cu._PENDING_NAME)


def _read_pending(state_file: str) -> dict:
    with open(_pending(state_file), encoding='utf-8') as fh:
        return json.load(fh)


def _write_pending(state_file: str, data) -> None:
    with open(_pending(state_file), 'w', encoding='utf-8') as fh:
        json.dump(data, fh)


def _engine_save(player, state_file: str) -> None:
    assert player.save(state_file) is True
    p = _pending(state_file)
    if os.path.isfile(p):
        older = time.time() - 5
        os.utime(p, (older, older))


def _two_seasons():
    seasons = cu._doc().get('seasons') or {}
    rows = sorted(seasons.items(), key=lambda kv: int(kv[1].get('cow_season') or 0))
    return [(str(area), int(s.get('cow_season') or 0)) for area, s in rows[:2]]


def test_confirm_writes_sidecar_not_campaign() -> None:
    with tempfile.TemporaryDirectory() as td:
        state_file = os.path.join(td, 'campaign.json')
        cu.set_state_file(state_file)
        player = ps.PlayerState(ps.default_state(), mode='live')

        reply = cu.depart(player, AREA + ':25')
        assert reply['ok'] == 1 and reply['level'] == 25, reply
        assert player.data.get('cow_levels') == {str(SEASON): 25}, player.data.get('cow_levels')
        assert not getattr(player, 'cow_levels', None), 'level must not live on the attribute only'
        assert player.dirty is True, 'the level must be queued for the engine save'
        assert not os.path.isfile(state_file), 'Confirm must not write campaign.json itself'
        assert _read_pending(state_file) == {str(SEASON): 25}, _read_pending(state_file)

        assert cu.ready_for_mission(player, AREA + ':25:0:3')['level'] == 25
        assert not os.path.isfile(state_file), 'Screen 4 must not write campaign.json itself'


def test_sidecar_only_survives_load() -> None:
    with tempfile.TemporaryDirectory() as td:
        state_file = os.path.join(td, 'campaign.json')
        cu.set_state_file(state_file)
        _write_pending(state_file, {str(SEASON): 42})

        player = ps.PlayerState.load(state_file, mode='live')
        assert cu._player_level(player, SEASON) == 42
        assert player.data['cow_levels'][str(SEASON)] == 42
        assert player.dirty is True, 'a merged sidecar value must be queued for the engine save'
        md = cu.manage_difficulty(player, AREA)
        assert md['ok'] == 1 and md['level'] == 42, md
        assert os.path.isfile(_pending(state_file)), 'sidecar must stay until campaign.json holds the value'


def test_two_seasons_both_kept() -> None:
    (area1, season1), (area2, season2) = _two_seasons()
    assert season1 and season2 and season1 != season2, (area1, season1, area2, season2)
    with tempfile.TemporaryDirectory() as td:
        state_file = os.path.join(td, 'campaign.json')
        cu.set_state_file(state_file)
        player = ps.PlayerState(ps.default_state(), mode='live')

        assert cu.depart(player, area1 + ':11')['ok'] == 1
        assert cu.depart(player, area2 + ':47')['ok'] == 1
        assert _read_pending(state_file) == {str(season1): 11, str(season2): 47}, _read_pending(state_file)

        reloaded = ps.PlayerState.load(state_file, mode='live')
        assert cu._player_level(reloaded, season1) == 11
        assert cu._player_level(reloaded, season2) == 47


def test_out_of_range_sidecar_values_dropped() -> None:
    with tempfile.TemporaryDirectory() as td:
        state_file = os.path.join(td, 'campaign.json')
        cu.set_state_file(state_file)
        _write_pending(state_file, {'1': 150, '2': 0, '3': 'abc', '4': 77, 'x': 5, '-1': 9, '5': None})

        player = ps.PlayerState.load(state_file, mode='live')
        assert cu._player_level(player, 4) == 77, 'the one valid sidecar entry must be kept'
        for season in (1, 2, 3, 5):
            assert cu._player_level(player, season) == 1, season

        with open(_pending(state_file), 'w', encoding='utf-8') as fh:
            fh.write('{not json')
        player2 = ps.PlayerState.load(state_file, mode='live')
        assert cu._player_level(player2, 4) == 1


def test_sidecar_removed_after_engine_save() -> None:
    with tempfile.TemporaryDirectory() as td:
        state_file = os.path.join(td, 'campaign.json')
        cu.set_state_file(state_file)
        player = ps.PlayerState(ps.default_state(), mode='live')
        cu.depart(player, AREA + ':25')
        p = _pending(state_file)
        assert os.path.isfile(p)

        _engine_save(player, state_file)
        assert os.path.isfile(p), 'sidecar must survive until a CoW read confirms campaign.json has the value'
        assert cu._player_level(player, SEASON) == 25
        assert not os.path.isfile(p), 'sidecar must be removed once campaign.json holds the value'
        assert ps.PlayerState.load(state_file, mode='live').data['cow_levels'][str(SEASON)] == 25


def test_same_level_does_not_rewrite_anything() -> None:
    with tempfile.TemporaryDirectory() as td:
        state_file = os.path.join(td, 'campaign.json')
        cu.set_state_file(state_file)
        player = ps.PlayerState(ps.default_state(), mode='live')
        assert cu.depart(player, AREA + ':25')['ok'] == 1
        p = _pending(state_file)
        before = Path(p).read_bytes()
        mtime = os.stat(p).st_mtime_ns
        assert cu.depart(player, AREA + ':25')['ok'] == 1
        assert Path(p).read_bytes() == before, 'unchanged level must not rewrite the sidecar'
        assert os.stat(p).st_mtime_ns == mtime
        assert not os.path.isfile(state_file), 'unchanged level must not write campaign.json'
        assert cu.depart(player, AREA + ':26')['ok'] == 1
        assert _read_pending(state_file)[str(SEASON)] == 26


def test_clamped_level_boundaries() -> None:
    class P:
        pass

    p = P()
    p.data = {}
    cases = [
        (float('inf'), 1), (float('-inf'), 1), (float('nan'), 1),
        (1e400, 1),
        ('inf', 1), ('nan', 1), ('1e400', 1), (None, 1), ('abc', 1), ({}, 1), ([], 1),
        (0, 1), (-7, 1), (100, 99), (1e308, 99), (True, 1),
    ]
    for raw, want in cases:
        p.data['cow_levels'] = {str(SEASON): raw}
        got = cu._player_level(p, SEASON)
        assert got == want, (raw, got, want)
    for raw, want in [(float('inf'), 0), (float('nan'), 0), ('1e400', 0), (-3, 0), (250, 99), ('7', 7)]:
        p.data['cow_best_level'] = {str(SEASON): raw}
        assert cu._player_best_level(p, SEASON) == want, (raw, want)
    p.data = {}
    assert cu._player_level(p, SEASON) == 1
    assert cu._player_best_level(p, SEASON) == 0


def test_confirm_return_time() -> None:
    with tempfile.TemporaryDirectory() as td:
        state_file = os.path.join(td, 'campaign.json')
        cu.set_state_file(state_file)
        player = ps.PlayerState(ps.default_state(), mode='live')
        cu.depart(player, AREA + ':1')
        samples = []
        for level in range(10, 30):
            t0 = time.perf_counter()
            cu.depart(player, AREA + ':%d' % level)
            samples.append((time.perf_counter() - t0) * 1000.0)
        samples.sort()
        median = samples[len(samples) // 2]
        print('confirm depart: median %.2f ms, p90 %.2f ms, max %.2f ms (n=%d)'
              % (median, samples[int(len(samples) * 0.9)], samples[-1], len(samples)))
        assert median < 100.0, 'Confirm still blocks for %.1f ms' % median


def test_sidecar_drop_is_key_selective() -> None:
    with tempfile.TemporaryDirectory() as td:
        state_file = os.path.join(td, 'campaign.json')
        cu.set_state_file(state_file)
        _write_pending(state_file, {'1': 11, '2': 47})
        older = time.time() - 5
        os.utime(_pending(state_file), (older, older))
        with open(state_file, 'w', encoding='utf-8') as fh:
            json.dump({'cow_levels': {'1': 11}}, fh)

        cu._drop_pending_if_saved()
        assert _read_pending(state_file) == {'2': 47}, 'saved-only key must be dropped, others kept'

        with open(state_file, 'w', encoding='utf-8') as fh:
            json.dump({'cow_levels': {'1': 11, '2': 47}}, fh)
        cu._drop_pending_if_saved()
        assert not os.path.isfile(_pending(state_file)), 'all keys saved -> sidecar removed'
        assert not [n for n in os.listdir(td) if n.endswith('.tmp')]


def test_corrupt_sidecar_survives_stage() -> None:
    with tempfile.TemporaryDirectory() as td:
        state_file = os.path.join(td, 'campaign.json')
        cu.set_state_file(state_file)
        p = _pending(state_file)
        with open(p, 'w', encoding='utf-8') as fh:
            fh.write('{not json')

        cu._stage_pending_levels({'1': 12})
        with open(p, encoding='utf-8') as fh:
            assert fh.read() == '{not json', 'a corrupt sidecar must never be rewritten'
        assert not [n for n in os.listdir(td) if n.endswith('.tmp')]
        assert cu._read_pending_raw() is None
        assert cu._read_pending_levels() == {}


def test_corrupt_campaign_keeps_sidecar() -> None:
    with tempfile.TemporaryDirectory() as td:
        state_file = os.path.join(td, 'campaign.json')
        cu.set_state_file(state_file)
        _write_pending(state_file, {'1': 25})
        older = time.time() - 5
        os.utime(_pending(state_file), (older, older))
        with open(state_file, 'w', encoding='utf-8') as fh:
            fh.write('{broken')

        cu._drop_pending_if_saved()
        assert _read_pending(state_file) == {'1': 25}, 'campaign.json unreadable -> keep the sidecar'


def test_cow_texts_keep_korean() -> None:
    assert cu.TEXTS['TFA_EVENT_ENDED'] == '이벤트 종료'
    assert cu.TEXTS['TFA_GET_REWARD_OBTAINED_REWARD_EMPTY'] == '미획득'
    assert cu.TEXTS['TFA_BONUS_REWARD_DISCLAIMER'].startswith('주의')
    assert cu.NO_DEADLINE_TEXT == '상시 개최'


def main() -> None:
    test_confirm_writes_sidecar_not_campaign()
    test_sidecar_only_survives_load()
    test_two_seasons_both_kept()
    test_out_of_range_sidecar_values_dropped()
    test_sidecar_removed_after_engine_save()
    test_same_level_does_not_rewrite_anything()
    test_clamped_level_boundaries()
    test_confirm_return_time()
    test_sidecar_drop_is_key_selective()
    test_corrupt_sidecar_survives_stage()
    test_corrupt_campaign_keeps_sidecar()
    test_cow_texts_keep_korean()
    print('OK: CoW level sidecar (confirm -> sidecar, restart merge, 2 seasons, range check, cleanup) + M1/M4')


if __name__ == '__main__':
    main()
