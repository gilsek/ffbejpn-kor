"""CoW old 5-dungeon list (GateMissionScene) -> screen 1 redirect contract.

Any path that opens the old JP mission list / legacy DungeonScene for a
served 35-season CoW area must be redirected from GameScene::changeScene
to scene 940000. Chronicle 7100/7101, DV and normal dungeons stay untouched.
"""
from __future__ import annotations

from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
SRC = ROOT / 'build' / 'static_patch' / 'src'
COW = SRC / 'jp_cow.c'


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


def test_old_list_area_contract():
    cow = _read(COW)
    fn = _fn(cow, 'static int cow_old_list_area(void *scene)')
    for token in (
        '#ifndef __APPLE__',
        '#else',
        '_ZTV16GateMissionScene',
        '_ZTV12DungeonScene',
        'cow_is_area',
        '0x550',
        '0x88',
        '0x548',
        '0x4c',
        'if (!scene) return 0;',
        '(uintptr_t)am < 0x10000u',
        '(uintptr_t)dm < 0x10000u',
        'old_list_hit GateMissionScene',
        'old_list_hit DungeonScene',
        '#else\n  return 0;\n#endif',
    ):
        assert token in fn, token
    for forbidden in (
        '_ZN9UserState6sharedEv',
        '0x120',
        '0x118',
        '98000000',
        '98009999',
    ):
        assert forbidden not in fn, forbidden


def test_gate_change_scene_calls_old_list_redirect():
    cow = _read(COW)
    fn = _fn(cow, 'int exvkr_h_cow_gate_change_scene(exvkr_ctx *c)')
    assert 'void *nscene = (void *)(uintptr_t)c->x[1];' in fn
    assert 'area = cow_old_list_area(nscene);' in fn
    assert 'if (g_cow_busy) return 0;' in fn
    assert 'if (!p_change_scene_id)' in fn
    assert 'p_change_scene_id(self, COW_SCENE_ID);' in fn
    assert 'g_cow_busy = 1;' in fn
    assert 'g_cow_busy = 0;' in fn
    assert 'return 1;' in fn
    assert 'g_cow_pending_self = NULL;' in fn
    assert 'g_cow_area = area;' in fn
    assert 'caller-allocated nscene is intentionally skipped on redirect' in fn
    # area != 0 early returns (!self and stale pending self) must both clear pending state
    assert fn.count('g_cow_pending_self = NULL;') >= 4
    stale_branch = _fn(fn, 'if (self != g_cow_pending_self)')
    assert 'g_cow_pending_area = 0;' in stale_branch
    assert 'g_cow_pending_self = NULL;' in stale_branch


def test_old_list_redirect_keeps_site_registration_unchanged():
    sites = _read(ROOT / 'build' / 'static_patch' / 'sites' / 'jp_cow.json')
    assert '"handler": "cow_gate_change_scene"' in sites
    assert '"symbol": "_ZN9GameScene11changeSceneEP9BaseSceneb"' in sites
