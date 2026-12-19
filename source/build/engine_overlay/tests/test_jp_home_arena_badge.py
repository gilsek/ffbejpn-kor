"""Home arena quick-card badge record stripping (sync home.plist atlas fallback)."""
from __future__ import annotations

import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
ENGINE = Path(os.environ.get('EXVIUS_ENGINE_SERVER')
              or (ROOT.parent / 'ffbe_offline_modfix/upstream/source/server'))
sys.path.insert(0, str(ENGINE))
sys.path.insert(0, str(ROOT / 'build/engine_overlay'))

import jp_compat  # noqa: E402

ARENA = 'HOME_MAINMENU_ARENA_ICON:0:homeBanner_01_blank.png:1:1:0'
WORLD = 'HOME_MAINMENU_WORLD_ICON:0:homeBanner_02.png:1:1:0'


def test_strip_removes_arena_badge_and_preserves_other_badges():
    out = {'QB47tpMF': [{'merqbE18': WORLD + ',' + ARENA}]}
    rows = jp_compat._strip_home_arena_badge(out['QB47tpMF'])
    badges = rows[0]['merqbE18'].split(',')
    assert badges == [WORLD]
    assert not any(b.startswith('HOME_MAINMENU_ARENA_ICON:') for b in badges)


def test_strip_removes_arena_badge_when_only_or_custom_record():
    for raw in (ARENA,
                'HOME_MAINMENU_ARENA_ICON:0::1:1:0',
                'HOME_MAINMENU_ARENA_ICON:0:homeBanner_01_01.png:1:1:0',
                ARENA + ',' + ARENA):
        rows = jp_compat._strip_home_arena_badge([{'merqbE18': raw}])
        assert rows[0].get('merqbE18', '') == ''


def test_strip_is_noop_without_arena_record():
    for row in ({}, {'merqbE18': ''}, {'merqbE18': WORLD}):
        rows = jp_compat._strip_home_arena_badge([row])
        assert rows[0] == row


def test_sync_home_badges_uses_strip_contract():
    src = (ROOT / 'build/engine_overlay/jp_compat.py').read_text(encoding='utf-8')
    assert not hasattr(jp_compat, '_ensure_home_arena_badge')
    block = src.split('def _sync_home_badges(', 1)[1].split('cs.reply_pipeline = _sync_home_badges', 1)[0]
    assert "out['QB47tpMF'] = _strip_home_arena_badge(rows)" in block
    assert '_ensure_home_arena_badge' not in block


def test_build_no_longer_bundles_home_arena_ui_ko_badge():
    build_src = (ROOT / 'build/jp_offline_build.py').read_text(encoding='utf-8')
    assert 'homeBanner_01_blank.png' not in build_src
    assert "_home_arena_dst = WORK / 'assets/ui_ko/homeBanner_01_blank.png'" not in build_src


def test_android_no_longer_seeds_home_arena_ui_ko():
    du = (ROOT / 'build/android_runtime/src/com/exvius/local/DataUpdates.java').read_text(encoding='utf-8')
    assert 'seedHomeArenaUiKo' not in du
    assert 'HOME_ARENA_UIKO_ASSET' not in du
    assert 'HOME_ARENA_UIKO_NAME' not in du
    assert 'ui_ko/homeBanner_01_blank.png' not in du
