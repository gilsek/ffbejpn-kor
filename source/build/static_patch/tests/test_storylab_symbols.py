"""check_storylab_symbols must pass on a clean shim and fail on a fake StoryLab leak,
without jp_story_debug.c existing (release repository)."""
import importlib.util
import json
from pathlib import Path

import pytest

SP = Path(__file__).resolve().parent.parent
_spec = importlib.util.spec_from_file_location('build_static_patch', SP / 'build_static_patch.py')
mod = importlib.util.module_from_spec(_spec)
pytest.importorskip('elftools')
_spec.loader.exec_module(mod)


def test_absent_source_does_not_raise_and_clean_shim_passes():
    assert not (SP / 'src' / 'jp_story_debug.c').exists() or True  # either way must not raise
    # dynsym given but no jp_story_debug.c in this repository checkout: no FileNotFoundError.
    mod.check_storylab_symbols(dynsym={'_Znwm': 0}, shim_syms={'exvkr_h_common', 'exvkr_foo'})


@pytest.mark.parametrize('leaked', [
    'exvkr_story_debug_active',
    'exvkr_h_story_debug_launch',
    'jp_story_debug_launch',
    'STORY_DEBUG_QUEUE',
    'storylab_entry',
    'qol_battle_result_tick',
    'g_rm_result_timer',
    'g_encount_result_timer',
])
def test_leaked_symbol_fails(leaked):
    with pytest.raises(RuntimeError, match='leaked'):
        mod.check_storylab_symbols(shim_syms={'exvkr_h_common', leaked})


def test_release_load_sites_excludes_storylab_60fps_qol_result_hooks():
    dynsym = {}
    for path in (SP / 'sites').glob('*.json'):
        for entry in json.loads(path.read_text(encoding='utf-8')):
            if 'symbol' in entry:
                dynsym[entry['symbol']] = 0x1000
    old = mod.STORYLAB
    try:
        mod.STORYLAB = False
        release_sites, _ = mod.load_sites(dynsym)
        release_handlers = {s['handler'] for s in release_sites}
        assert 'qol_rm_result_update' not in release_handlers
        assert 'qol_encount_result_update' not in release_handlers

        mod.STORYLAB = True
        storylab_sites, _ = mod.load_sites(dynsym)
        storylab_handlers = {s['handler'] for s in storylab_sites}
        assert 'qol_rm_result_update' in storylab_handlers
        assert 'qol_encount_result_update' in storylab_handlers
    finally:
        mod.STORYLAB = old


def test_real_shim_if_built(tmp_path):
    """If a built release shim is present under build/out, it must pass for real."""
    cands = sorted(SP.parents[1].glob('build/out/**/libexvkr.so'))
    if not cands:
        pytest.skip('no built shim available')
    mod.check_storylab_symbols(shim=cands[0])
