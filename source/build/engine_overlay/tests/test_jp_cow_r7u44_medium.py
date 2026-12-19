from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
SRC = ROOT / 'build/static_patch/src/jp_cow.c'
RFM = ROOT / 'build/static_patch/src/jp_cow_rfm.inc'
MDC = ROOT / 'build/static_patch/src/jp_cow_md_c.inc'


def _rfm():
    return RFM.read_text(encoding='utf-8')


def _src():
    return SRC.read_text(encoding='utf-8')


def _mdc():
    return MDC.read_text(encoding='utf-8')


def test_medium1_pending_clear_helper_exists_and_only_clears_flag():
    rfm = _rfm()
    helper = rfm.split('static void cow_depart_type_pending_clear', 1)[1].split('\n}\n', 1)[0]
    assert 'g_cow_depart_type_pending = 0' in helper
    assert 'depart type pending cleared why=%s' in helper
    # helper must not drive the party-type restore itself; the normal
    # BattleSceneD2 attach (battle_party_restore) owns changePartyType(1)
    assert 'changePartyType' not in helper
    assert 'p_change_party_type(1)' not in helper


def test_medium1_pending_not_cleared_inside_turn_off_or_depart_cleanup():
    rfm = _rfm()
    turn_off = rfm.split('static void cow_dvr_turn_off', 1)[1].split('\n}\n', 1)[0]
    cleanup = rfm.split('static void cow_cow_depart_cleanup', 1)[1].split('\n}\n', 1)[0]
    # clearing here would break battle_party_restore, which reads the
    # flag right after calling cleanup("battle-end")
    assert 'cow_depart_type_pending_clear' not in turn_off
    assert 'cow_depart_type_pending_clear' not in cleanup
    assert 'g_cow_depart_type_pending = 0' not in turn_off
    assert 'g_cow_depart_type_pending = 0' not in cleanup


def test_medium1_fallback_clear_call_sites():
    rfm = _rfm()
    src = _src()
    mdc = _mdc()
    assert 'cow_depart_type_pending_clear("rfm-create-reentry")' in rfm
    assert 'cow_depart_type_pending_clear("rfm-back")' in rfm
    assert 'cow_depart_type_pending_clear("dv-entry")' in rfm
    assert 'cow_depart_type_pending_clear("md-init")' in mdc
    # result-exit fallback only fires for the pending-only remnant;
    # when the latch is still set the cleanup above it runs instead
    # and the flag survives for the BattleSceneD2 attach
    assert 'cow_depart_type_pending_clear("result-exit")' in src
    result_exit = src.split('static int cow_result_exit_common', 1)[1].split('\n}\n', 1)[0]
    assert 'else if (g_cow_depart_type_pending && !g_cow_dvr_active)' in result_exit


def test_medium1_normal_restore_path_unchanged():
    src = _src()
    restore = src.split('int exvkr_h_cow_battle_party_restore', 1)[1].split('\n}\n', 1)[0]
    assert 'cow_cow_depart_cleanup("battle-end")' in restore
    assert 'if (!g_cow_depart_type_pending) return 0;' in restore
    assert 'g_cow_depart_type_pending = 0;' in restore
    assert 'p_change_party_type(1)' in restore
    rfm = _rfm()
    start = rfm.split('static void cow_rfm_start_mission', 1)[1].split('\n}\n', 1)[0]
    assert 'g_cow_depart_started = 1;' in start
    assert 'g_cow_depart_type_pending = 1;' in start


def test_medium2_battle_name_log_inside_counter_guard():
    src = _src()
    body = src.split('int exvkr_h_cow_battle_name_skip', 1)[1].split('\n}\n', 1)[0]
    assert 'if (++n <= 3)' in body
    guard = body.split('if (++n <= 3)', 1)[1]
    assert 'battle_name pos=5 cow-party=1 -> use unit name' in guard
    # the ungated log line (statement of its own, after the guard block) is gone
    assert '\n  COW_LOG("battle_name pos=5 cow-party=1' not in body
    assert body.count('battle_name pos=5 cow-party=1') == 1
