"""Pin the Manage Difficulty (md_c) lock overlay to the packed JP atlas.

The EN original creates button_item_off.png, but build_cow_cpk.py renames
frames bound for tfa_ext2.plist (button_item_off.png -> tfa_item_off.png),
so the C code must use the packed JP name or the overlay never spawns.
"""

import plistlib
import re
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[3]
INC = ROOT / 'build/static_patch/src/jp_cow_md_c.inc'
CPK = ROOT / 'build/out/cow_ref/tfa_cow.cpk'
LAYOUT_CSV = ROOT / ('build/out/cow_ref/provenance/vanilla/'
                     'layout_tfa_layout_expert_gambit.csv')


def _inc():
    return INC.read_text(encoding='utf-8')


def _func(src, name):
    pos = 0
    while True:
        start = src.index('static void %s' % name, pos)
        end = src.index('\nstatic void ', start + 1)
        body = src[start:end]
        if '{' in body:  # skip forward declarations ending in ';'
            return body
        pos = end


def _packed_frames():
    if not CPK.exists():
        pytest.skip('packed tfa_cow.cpk not present: %s' % CPK)
    sys.path.insert(0, str(ROOT / 'build'))
    import port_gl_units as pgu

    _, members, _ = pgu.read_cpk(CPK.read_bytes(),
                                 lambda n, d: n == 'tfa_ext2.plist')
    assert len(members) == 1, members
    return plistlib.loads(members[0]['body'])['frames']


def test_lock_frame_uses_packed_jp_name():
    src = _inc()
    assert '"button_item_off.png"' not in src
    lock_build = _func(src, 'cow_mdc_cell_lock_build')
    assert '"tfa_item_off.png"' in lock_build


def test_packed_cpk_has_lock_and_condition_frames():
    frames = _packed_frames()
    assert 'button_item_off.png' not in frames
    assert frames['tfa_item_off.png']['sourceSize'] == '{306,108}'
    for name in ('tfa_item1.png', 'tfa_item2.png', 'gambit_selected_btn1.png',
                 'gambit_selected_btn2.png', 'tfa_gb_points_text.png'):
        assert name in frames, name
    for n in range(1, 10):
        assert 'tfa_gb_tier%d_text.png' % n in frames, n
        assert 'tfa_gb_req_tier%d.png' % n in frames, n


def test_lock_sprite_size_follows_layout_rect():
    src = _inc()
    lock_build = _func(src, 'cow_mdc_cell_lock_build')
    assert re.search(r'cow_mdc_spr_size\(g_mdc\.b_tfa_ext2_lock,\s*'
                     r'"tfa_item_off\.png",\s*0\.0f,\s*0\.0f,\s*'
                     r'p_lc_w\(lc\),\s*p_lc_h\(lc\),\s*5\)', lock_build)
    if not LAYOUT_CSV.exists():
        pytest.skip('layout csv not present: %s' % LAYOUT_CSV)
    for line in LAYOUT_CSV.read_text(encoding='utf-8').splitlines():
        if ',gambit_lock_overlay,' in line:
            x, y, w, h = (int(v) for v in line.split(',')[:4])
            assert (x, y, w, h) == (13, 72, 291, 93)
            break
    else:
        raise AssertionError('gambit_lock_overlay row missing')


def test_lock_creation_failure_is_logged():
    lock_build = _func(_inc(), 'cow_mdc_cell_lock_build')
    assert 'COW_LOG("mdc: lock sprite NULL' in lock_build
    assert 'COW_LOG("mdc: cond_tier sprite NULL' in lock_build


def test_lock_batch_sits_above_cell_labels():
    src = _inc()
    m = re.search(r'#define COW_MDC_LOCK_Z (\d+)', src)
    assert m and int(m.group(1)) > 1  # cell labels are created with z=1
    assert 'p_batch(s.raw, COW_MDC_CARD_LAYER, COW_MDC_LOCK_Z, 0)' in src
    lock_build = _func(src, 'cow_mdc_cell_lock_build')
    assert 'g_mdc.b_tfa_ext2_lock' in lock_build
    assert 'g_mdc.b_tfa_ext2,' not in lock_build
    layout = _func(src, 'cow_mdc_layout_gambit')
    assert (layout.index('cow_mdc_cell_text(self, &g_mdc.g[i])')
            < layout.index('cow_mdc_cell_lock_build(self, &g_mdc.g[i])'))


def test_state4_type9_tier_req_path():
    src = _inc()
    assert 'exvkr_json_get(e, "tier_req"), -1' in src
    update = _func(src, 'cow_mdc_cell_update')
    assert 'c->type == 9' in update and 'c->tier_req' in update
    assert update.index('c->state = 4') < update.index('c->state = 3')
    lock_build = _func(src, 'cow_mdc_cell_lock_build')
    assert 'tfa_gb_req_tier%d.png' in lock_build


def test_lock_visibility_gate_matches_original():
    refresh = _func(_inc(), 'cow_mdc_cell_refresh')
    assert 'cow_mdc_vis(c->lock, c->state >= 2 && c->state <= 4)' in refresh
    assert 'cow_mdc_vis(c->cond_req, c->state == 4)' in refresh
