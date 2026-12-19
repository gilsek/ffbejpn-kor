from __future__ import annotations

import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
ENGINE = Path(os.environ.get('EXVIUS_ENGINE_SERVER')
              or (ROOT.parent / 'ffbe_offline_modfix/upstream/source/server'))
JP_STATIC = ROOT / 'build/out/jp_offline/engine/static'
JP_MST = JP_STATIC / 'mst_decoded'
JP_TXT = JP_STATIC / 'text_decoded'

if not (ENGINE / 'ffbe_battle.py').is_file():
    raise SystemExit('engine server source not found: ' + str(ENGINE))
if not (JP_MST / 'F_MISSION_MST.ndjson').is_file():
    raise SystemExit('JP mst_decoded not found: ' + str(JP_MST))

os.environ.setdefault('EXVIUS_MST_DIR', str(JP_MST))
os.environ.setdefault('MST_DIR', str(JP_MST))
os.environ.setdefault('TEXT_DIR', str(JP_TXT))
sys.path.insert(0, str(ENGINE))
sys.path.insert(0, str(ROOT / 'build/engine_overlay'))

import data_paths as dp  # noqa: E402
import ffbe_battle as fb  # noqa: E402
import jp_compat  # noqa: E402
import player_state as ps  # noqa: E402

dp.MST_DIR = str(JP_MST)
dp.TEXT_DIR = str(JP_TXT)
ps.MST_DIR = str(JP_MST)

jp_compat.install_gl_challenge_evaluator()


def _ctx(kill_csv: str) -> dict:
    return {
        'group_present': True,
        'native_log': {'73CfbLEx': kill_csv},
    }


def test_jp1100_action_enum_override_idempotent_and_keeps_21_36_38():
    assert fb.CONDITION_CHECKS['32'](
        _ctx('898010201@411021001:1@3:0'), '898010201:411021001:1') is True
    first32 = fb.CONDITION_CHECKS['32']
    first21 = fb.CONDITION_CHECKS['21']
    first36 = fb.CONDITION_CHECKS['36']
    first38 = fb.CONDITION_CHECKS['38']
    jp_compat.install_gl_challenge_evaluator()
    assert fb.CONDITION_CHECKS['32'] is first32
    assert fb.CONDITION_CHECKS['21'] is first21
    assert fb.CONDITION_CHECKS['36'] is first36
    assert fb.CONDITION_CHECKS['38'] is first38
    assert getattr(first32, '_jp_finish_jp1100', False)


def test_code32_beast_finish_8980102():
    check = fb.CONDITION_CHECKS['32']
    param = '898010201:411021001:1'  # 十二武具 89801022: finish with esper 411021001
    assert check(_ctx('898010201@411021001:1@3:0'), param) is True
    assert check(_ctx('898010201@411021001:1@4:0'), param) is False
    assert check(_ctx('898010201@411021001:1@2:0'), param) is False
    assert check(_ctx('malformed'), param) is None
    assert check({'group_present': False, 'native_log': {}}, param) is None


def test_code65_specific_bahamut_finish_8980200():
    check = fb.CONDITION_CHECKS['65']
    param = '898010200:405101000:1:15'  # 監視する者 89802003: finish with bahamut action 15
    assert check(_ctx('898010200@405101000:1@3:15'), param) is True
    assert check(_ctx('898010200@405101000:1@4:15'), param) is False
    assert check(_ctx('898010200@405101000:1@3:16'), param) is False


def test_code4_item_finish():
    check = fb.CONDITION_CHECKS['4']
    param = '898010201:411021001:1:1001'
    assert check(_ctx('898010201@411021001:1@4:1001'), param) is True
    assert check(_ctx('898010201@411021001:1@3:1001'), param) is False
    assert check(_ctx('898010201@411021001:1@4:1002'), param) is False
    # 3-field form ignores the action id, but still requires the JP item action type 4.
    assert check(_ctx('898010201@411021001:1@3:999'), param.split(':')[0] + ':' + param.split(':')[1] + ':1') is False


def test_code18_lb_finish_8980108_and_9091111():
    check = fb.CONDITION_CHECKS['18']
    assert check(_ctx('898010801@410011001:1@5:0'), '898010801:410011001:1') is True
    assert check(_ctx('898010801@410011001:1@4:0'), '898010801:410011001:1') is False
    assert check(_ctx('909111100@508011000:1@5:77'), '909111100:508011000:1') is True
    assert check(_ctx('909111100@508011000:1@3:77'), '909111100:508011000:1') is False
