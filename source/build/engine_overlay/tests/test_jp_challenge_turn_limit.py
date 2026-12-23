from __future__ import annotations

import os
import sys
from pathlib import Path
import pytest

ROOT = Path(__file__).resolve().parents[3]
ENGINE = Path(os.environ.get('EXVIUS_ENGINE_SERVER')
              or (ROOT.parent / 'ffbe_offline_modfix/upstream/source/server'))
JP_STATIC = ROOT / 'build/out/jp_offline/engine/static'
JP_MST = JP_STATIC / 'mst_decoded'
JP_TXT = JP_STATIC / 'text_decoded'

if not (ENGINE / 'ffbe_battle.py').is_file():
    pytest.skip('engine server source not found: ' + str(ENGINE), allow_module_level=True)

if (JP_MST / 'F_MISSION_MST.ndjson').is_file():
    os.environ.setdefault('EXVIUS_MST_DIR', str(JP_MST))
    os.environ.setdefault('MST_DIR', str(JP_MST))
    os.environ.setdefault('TEXT_DIR', str(JP_TXT))
sys.path.insert(0, str(ENGINE))
sys.path.insert(0, str(ROOT / 'build/engine_overlay'))

import battle_content as bc  # noqa: E402
import data_paths as dp  # noqa: E402
import ffbe_battle as fb  # noqa: E402
import jp_compat  # noqa: E402
import jp_battle_source as jbs  # noqa: E402
import player_state as ps  # noqa: E402

if (JP_MST / 'F_MISSION_MST.ndjson').is_file():
    dp.MST_DIR = str(JP_MST)
    dp.TEXT_DIR = str(JP_TXT)
    ps.MST_DIR = str(JP_MST)

jp_compat.install_gl_challenge_evaluator()

_BUNDLES = {}


def _fake_assemble(mission, *args, **kwargs):
    return _BUNDLES.get(str(mission))


@pytest.fixture(autouse=True)
def _isolate_bundles(monkeypatch):
    _BUNDLES.clear()
    monkeypatch.setattr(bc, 'assemble', _fake_assemble)
    monkeypatch.setattr(jbs, 'served_groups_by_mission', {})


def _bundle(*groups):
    return {
        'an6TB4WS': [{'gou39JeI': '2', '2fY1IomW': g, '6uIYE15X': g, 'YS9kfCX7': '400335'}
                     for g in groups],
        'Bi6hVv34': [{'2fY1IomW': g} for g in groups],
    }


def _ctx(mid, turns):
    return {
        'group_present': True,
        'mission_id': mid,
        'battle_turns': {str(k): v for k, v in turns.items()},
        'wave_turns': dict(enumerate(turns.values(), 1)),
        'turns': sum(turns.values()),
    }


def test_code77_single_wave_within_and_over_limit():
    _BUNDLES['9630603'] = _bundle('1700000129')
    check = fb.CONDITION_CHECKS['77']
    assert check(_ctx('9630603', {'1700000129': 3}), '900011406:10') is True
    assert check(_ctx('9630603', {'1700000129': 10}), '900011406:10') is True
    assert check(_ctx('9630603', {'1700000129': 11}), '900011406:10') is False


def test_code76_single_wave_within_and_over_limit():
    _BUNDLES['9630604'] = _bundle('1700000129')
    check = fb.CONDITION_CHECKS['76']
    assert check(_ctx('9630604', {'1700000129': 10}), '900011406:10') is False
    assert check(_ctx('9630604', {'1700000129': 11}), '900011406:10') is True


def test_turn_limit_keeps_original_when_condition_id_in_bundle():
    _BUNDLES['9630703'] = _bundle('900011406')
    assert fb.CONDITION_CHECKS['77'](_ctx('9630703', {'900011406': 11}), '900011406:10') is False
    assert fb.CONDITION_CHECKS['77'](_ctx('9630703', {'900011406': 3}), '900011406:10') is True
    assert fb.CONDITION_CHECKS['77'](_ctx('9630703', {'1700000129': 3}), '900011406:10') is False
    assert fb.CONDITION_CHECKS['76'](_ctx('9630703', {'900011406': 11}), '900011406:10') is True


def test_turn_limit_multi_wave_keeps_original():
    _BUNDLES['9630803'] = _bundle('1700000129', '1700000130')
    assert fb.CONDITION_CHECKS['77'](_ctx('9630803', {'1700000129': 3, '1700000130': 3}), '900011406:10') is False
    assert fb.CONDITION_CHECKS['76'](_ctx('9630803', {'1700000129': 30, '1700000130': 30}), '900011406:10') is False
    _BUNDLES['9630804'] = _bundle('1700000129', '1700000129')
    assert fb.CONDITION_CHECKS['77'](_ctx('9630804', {'1700000129': 3}), '900011406:10') is False


def test_turn_limit_no_turn_record_keeps_original():
    _BUNDLES['9630903'] = _bundle('1700000129')
    assert fb.CONDITION_CHECKS['77'](_ctx('9630903', {}), '900011406:10') is False
    assert fb.CONDITION_CHECKS['76'](_ctx('9630903', {}), '900011406:10') is False
    assert fb.CONDITION_CHECKS['77'](_ctx('9630903', {'499999': 3}), '900011406:10') is False
    assert fb.CONDITION_CHECKS['77']({'group_present': False, 'mission_id': '9630903', 'battle_turns': {'1700000129': 3}}, '900011406:10') is None


def test_partial_wave_list_cannot_reuse_a_previous_single_wave():
    mid = '9630903'
    ctx = _ctx(mid, {'1700000129': 3})
    check = fb.CONDITION_CHECKS['77']
    for bad in (None, {}, 'bad', {'YS9kfCX7': None}):
        jbs._record_served(mid, _bundle('1700000129'))
        assert check(ctx, '900011406:10') is True
        broken = _bundle('1700000129')
        broken['an6TB4WS'].append(bad)
        jbs._record_served(mid, broken)
        assert check(ctx, '900011406:10') is False


def test_turn_limit_install_idempotent():
    first76 = fb.CONDITION_CHECKS['76']
    first77 = fb.CONDITION_CHECKS['77']
    jp_compat.install_gl_challenge_evaluator()
    assert fb.CONDITION_CHECKS['76'] is first76
    assert fb.CONDITION_CHECKS['77'] is first77
    assert getattr(first76, '_jp_turn_limit_wrapped', False)
    assert getattr(first77, '_jp_turn_limit_wrapped', False)


def test_served_record_takes_priority_over_fallback_assemble():
    jbs.served_groups_by_mission['9631003'] = ['1700000129']
    _BUNDLES['9631003'] = _bundle('499999')
    assert fb.CONDITION_CHECKS['77'](_ctx('9631003', {'1700000129': 3}), '900011406:10') is True
    assert fb.CONDITION_CHECKS['77'](_ctx('9631003', {'499999': 3}), '900011406:10') is False


def test_reserve_overwrites_previous_record():
    jbs._record_served('9631103', _bundle('1700000129'))
    assert fb.CONDITION_CHECKS['77'](_ctx('9631103', {'1700000129': 3}), '900011406:10') is True
    jbs._record_served('9631103', _bundle('1700000130', '1700000131'))
    assert fb.CONDITION_CHECKS['77'](_ctx('9631103', {'1700000129': 3}), '900011406:10') is False
    jbs._record_served('9631103', _bundle('1700000132'))
    assert fb.CONDITION_CHECKS['77'](_ctx('9631103', {'1700000132': 3}), '900011406:10') is True


def test_fallback_failure_not_cached_then_success():
    calls = []
    original = bc.assemble

    def flaky(mission, *args, **kwargs):
        calls.append(str(mission))
        if len(calls) == 1:
            raise RuntimeError('boom')
        return _bundle('1700000129')

    bc.assemble = flaky
    try:
        assert fb.CONDITION_CHECKS['77'](_ctx('9631203', {'1700000129': 3}), '900011406:10') is False
        assert fb.CONDITION_CHECKS['77'](_ctx('9631203', {'1700000129': 3}), '900011406:10') is True
        assert len(calls) == 2
    finally:
        bc.assemble = original


def test_invalid_turn_value_falls_back_without_exception():
    _BUNDLES.setdefault('9631303', _bundle('1700000129'))
    for bad in ('3', 3.5, True, None, [3]):
        ctx = _ctx('9631303', {'1700000129': 3})
        ctx['battle_turns'] = {'1700000129': bad}
        assert fb.CONDITION_CHECKS['77'](ctx, '900011406:10') is False


def test_actual_result_joins_enemies_not_music_or_lottery():
    import json
    mid = '9630603'
    combat = _bundle('1700000129')
    combat['an6TB4WS'][0]['6uIYE15X'] = '1234567'
    combat['an6TB4WS'].insert(0, {'gou39JeI': '1'})
    jbs._record_served(mid, combat)
    check = fb.CONDITION_CHECKS['77']
    for group, expected in [('1700000129', True), ('400335', False), ('1234567', False)]:
        result = {'3uy7DzGB': [{'qo3PECw6': mid}], fb.CHALLENGE_GROUP: [{fb.BATTLE_CLEAR_TOKEN: f'1:{group}:3'}]}
        ctx = fb.mission_result_from(json.dumps(result))
        assert check(ctx, '900011406:10') is expected
    combat['Bi6hVv34'] = [{'2fY1IomW': '999999'}]
    jbs._record_served(mid, combat)
    assert check(_ctx(mid, {'1700000129': 3}), '900011406:10') is False


def test_unrecognized_compound_cannot_become_a_turn_limit():
    mid = '9630603'
    jbs._record_served(mid, _bundle('1700000129'))
    check = fb.CONDITION_CHECKS['77']
    ctx = _ctx(mid, {'1700000129': 3})
    assert check(ctx, '900011406:10,99999:5') is None
    assert check(ctx, '1700000129:10,77:1700000129:5') is True
    assert check(ctx, '1700000129:10,77:1700000129:1') is False


def test_repeated_wave_and_partial_turn_logs_cannot_trigger_remap():
    mid = '9630603'
    jbs._record_served(mid, _bundle('1700000129'))
    for waves, total in [({}, 3), ({1: 1, 2: 3}, 4), ({1: 3}, None), ({1: 3}, 4)]:
        ctx = _ctx(mid, {'1700000129': 3})
        ctx.update(wave_turns=waves, turns=total)
        assert fb.CONDITION_CHECKS['77'](ctx, '900011406:10') is False
