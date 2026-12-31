"""CoW mission banner dynamic level format regressions.

Screen 1 (940000), screen 4 (940004 RFM / 940006 DVR) must render the
player's actually selected level as "<base> (<tier>단계 · Lv.<level>)"
instead of the old fixed mission-master labels "(1단계 · Lv.15)" etc.
"""
from __future__ import annotations

from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
SRC = ROOT / 'build' / 'static_patch' / 'src'
COW = SRC / 'jp_cow.c'
RFM = SRC / 'jp_cow_rfm.inc'
PORT = ROOT / 'build' / 'port_gl_events.py'


def _read(path: Path) -> str:
    return path.read_text(encoding='utf-8')


def _fn(text: str, sig: str) -> str:
    start = text.index(sig)
    body = text[start:]
    depth = 0
    for idx, ch in enumerate(body):
        if ch == '{':
            depth += 1
        elif ch == '}':
            depth -= 1
            if depth == 0:
                return body[:idx + 1]
    raise AssertionError(f'unclosed function: {sig}')


def test_screen1_uses_dynamic_level_banner_and_refreshes():
    cow = _read(COW)
    assert 'static int cow_tier_for_level(int level)' in cow
    tier_fn = _fn(cow, 'static int cow_tier_for_level(int level)')
    for boundary in ('19', '39', '59', '79'):
        assert f'level <= {boundary}' in tier_fn, tier_fn
    display = _fn(cow, 'static void cow_mission_display_label(char *out, size_t cap)')
    assert 'cow_top_int("level", 1)' in display
    assert 'int tier = cow_tier_for_level(level);' in display
    assert 'cow_top_int("tier"' not in display
    assert '"%s (%d단계 · Lv.%d)"' in display
    label = _fn(cow, 'static void cow_mission_name_label(void)')
    assert 'cow_mission_display_label' in label
    assert 'cow_label_key("label_missionname"' in label
    assert 'p_mission_name(m)' not in label.split('cow_mission_display_label')[1]
    master = _fn(cow, 'static void cow_mission_master_base(char *out, size_t cap)')
    assert 'tier_mid[] = "단계 · Lv."' in master
    assert '" (,)"' not in master
    assert 'cow_top_refresh' not in cow
    assert 'g_top_mission_lbl' not in cow
    assert 'g_top_visible_warm' not in cow
    assert '(1단계 · Lv.15)' not in cow
    assert '(5단계 · Lv.99)' not in cow


def test_screen4_dvr_and_rfm_paths_use_dynamic_level_banner():
    rfm = _read(RFM)
    banner = _fn(rfm, 'static void cow_rfm_banner_title(char *out, size_t cap)')
    assert 'cow_rfm_int("level", 0)' in banner
    assert 'g_cow_sel_level' in banner
    assert 'cow_tier_for_level(lv)' in banner
    assert '"%s (%d단계 · Lv.%d)"' in banner
    assert 'cow_title_base' in banner
    upd = _fn(rfm, 'static void cow_dvr_update_subheader_title(void *self)')
    assert 'cow_rfm_banner_title' in upd
    assert 'p_get_sub_label' in upd
    assert 'p_lbl_change' in upd
    assert 'if (!lbl) return;' in upd
    init_sub = _fn(rfm, 'static void cow_dvr_init_subheader(void *self)')
    sub_pos = init_sub.index('p_dvr_init_sub(self)')
    upd_pos = init_sub.index('cow_dvr_update_subheader_title(self)')
    assert sub_pos < upd_pos
    init = _fn(rfm, 'static void cow_dvr_initialize(void *self)')
    assert 'cow_dvr_update_subheader_title(self)' in init
    assert init.index('cow_dvr_refresh_rfm()') < init.index('cow_dvr_update_subheader_title(self)')
    assert init.index('cow_dvr_subheader_shift(self)') < init.rindex('cow_dvr_update_subheader_title(self)')
    mission = _fn(rfm, 'static void cow_rfm_set_mission_info(void *self)')
    assert 'cow_rfm_int("level", 0)' in mission
    assert 'g_cow_sel_level' in mission
    assert 'cow_tier_for_level(lv)' in mission
    assert '"단계 %d · Lv.%d"' in mission
    assert 'cow_rfm_banner_title(buf, sizeof buf)' not in mission
    assert 'Mission Info (E:%d - Lv.%d)' not in rfm
    assert '(1단계 · Lv.15)' not in rfm
    assert '(5단계 · Lv.99)' not in rfm


def test_port_gl_events_does_not_attach_fixed_tier_labels():
    port = _read(PORT)
    assert 'COW_TIER_LABEL_KO' not in port
    assert '(1단계 · Lv.15)' not in port
    assert '(5단계 · Lv.99)' not in port
    assert 'row["G4L0YIB2"] = lookup_ko("F_MISSION_MST", orig_mid, "G4L0YIB2", default_title)' in port
