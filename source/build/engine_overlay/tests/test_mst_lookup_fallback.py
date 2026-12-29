"""Multi-root MST lookup fallback: version/priority/root-order selection."""
import os
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT / 'build/engine_overlay'))
import jp_korean as ko


def _touch(path):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(b'x')
    return str(path)


@pytest.fixture(autouse=True)
def _clear_log():
    ko._MST_FB_LOGGED.clear()
    yield
    ko._MST_FB_LOGGED.clear()


def test_newer_native_res_beats_older_primary(tmp_path):
    primary = tmp_path / 'cdn'
    native = tmp_path / 'native'
    _touch(primary / 'mst' / 'Ver100_UNIT.dat')
    expected = _touch(native / 'res' / 'mst' / 'Ver200_UNIT.dat')
    hit = ko._mst_lookup_fallback_inner((str(primary), [str(native)]),
                                        'mst/Ver999_UNIT.dat')
    assert hit == expected


def test_newer_mst_ko_in_later_root_wins(tmp_path):
    root0 = tmp_path / 'r0'
    root1 = tmp_path / 'r1'
    _touch(root0 / 'ffbe' / 'mst_ko' / 'Ver100_UNIT.dat')
    expected = _touch(root1 / 'ffbe' / 'mst_ko' / 'Ver200_UNIT.dat')
    hit = ko._mst_lookup_fallback_inner([str(root0), str(root1)],
                                        'mst/Ver999_UNIT.dat')
    assert hit == expected


def test_same_version_priority_order(tmp_path):
    # All dirs same version 100: mst_ko > res/mst > ffbe/mst > root/mst > root
    order = ['ffbe/mst_ko', 'res/mst', 'ffbe/mst', 'mst', '']
    created = []
    for i, sub in enumerate(order):
        root = tmp_path / f'r{i}'
        d = root / sub if sub else root
        created.append(_touch(d / 'Ver100_UNIT.dat'))
    # Request each suffix set: winner must be first created present.
    for j in range(len(created)):
        roots = [str(tmp_path / f'r{k}') for k in range(j, len(created))]
        hit = ko._mst_lookup_fallback_inner(roots, 'mst/Ver999_UNIT.dat')
        assert hit == created[j], (j, hit)


def test_same_version_mst_ko_beats_primary(tmp_path):
    primary = tmp_path / 'cdn'
    native = tmp_path / 'native'
    _touch(primary / 'mst' / 'Ver100_UNIT.dat')
    expected = _touch(native / 'ffbe' / 'mst_ko' / 'Ver100_UNIT.dat')
    hit = ko._mst_lookup_fallback_inner((str(primary), [str(native)]),
                                        'mst/Ver999_UNIT.dat')
    assert hit == expected


def test_same_version_same_priority_keeps_root_order(tmp_path):
    root0 = tmp_path / 'r0'
    root1 = tmp_path / 'r1'
    expected = _touch(root0 / 'ffbe' / 'mst_ko' / 'Ver100_UNIT.dat')
    _touch(root1 / 'ffbe' / 'mst_ko' / 'Ver100_UNIT.dat')
    hit = ko._mst_lookup_fallback_inner([str(root0), str(root1)],
                                        'mst/Ver999_UNIT.dat')
    assert hit == expected


def test_primary_exact_delegates_none(tmp_path):
    primary = tmp_path / 'cdn'
    native = tmp_path / 'native'
    _touch(primary / 'mst' / 'Ver100_UNIT.dat')
    _touch(native / 'ffbe' / 'mst_ko' / 'Ver200_UNIT.dat')
    _touch(native / 'res' / 'mst' / 'Ver300_UNIT.dat')
    hit = ko._mst_lookup_fallback_inner((str(primary), [str(native)]),
                                        'mst/Ver100_UNIT.dat')
    assert hit is None


def test_non_versioned_priority(tmp_path):
    root = tmp_path / 'r0'
    root_only = _touch(root / 'CUSTOM.dat')
    mst_ko = _touch(root / 'ffbe' / 'mst_ko' / 'CUSTOM.dat')
    hit = ko._mst_lookup_fallback_inner([str(root)], 'mst/CUSTOM.dat')
    assert hit == mst_ko
    # remove mst_ko winner candidate by using a fresh root with only root file
    root2 = tmp_path / 'r1'
    only = _touch(root2 / 'CUSTOM.dat')
    assert ko._mst_lookup_fallback_inner([str(root2)], 'mst/CUSTOM.dat') == only
    assert root_only != hit


@pytest.mark.parametrize('rel', [
    'mst/../EVIL.dat',
    '../mst/EVIL.dat',
    'mst/EVIL\x00.dat',
    'mst/..\\EVIL.dat',
])
def test_unsafe_paths_return_none(tmp_path, rel):
    root = tmp_path / 'r0'
    _touch(root / 'mst_ko' / 'EVIL.dat')
    _touch(root / 'EVIL.dat')
    assert ko._mst_lookup_fallback_inner([str(root)], rel) is None


def test_primary_duplicated_in_fallback_roots_deduped(tmp_path):
    primary = tmp_path / 'cdn'
    native = tmp_path / 'native'
    _touch(primary / 'mst' / 'Ver100_UNIT.dat')
    expected = _touch(native / 'ffbe' / 'mst_ko' / 'Ver100_UNIT.dat')
    other = _touch(native / 'res' / 'mst' / 'Ver100_UNIT.dat')
    hit = ko._mst_lookup_fallback_inner((str(primary), [str(primary), str(native)]),
                                        'mst/Ver999_UNIT.dat')
    assert hit == expected
    assert hit != other


def test_higher_version_in_nonprimary_dir_beats_exact(tmp_path):
    primary = tmp_path / 'cdn'
    native = tmp_path / 'native'
    primary.mkdir(parents=True, exist_ok=True)
    _touch(native / 'ffbe' / 'mst_ko' / 'Ver100_UNIT.dat')
    expected = _touch(native / 'ffbe' / 'mst_ko' / 'Ver200_UNIT.dat')
    hit = ko._mst_lookup_fallback_inner((str(primary), [str(native)]),
                                        'mst/Ver100_UNIT.dat')
    assert hit == expected
