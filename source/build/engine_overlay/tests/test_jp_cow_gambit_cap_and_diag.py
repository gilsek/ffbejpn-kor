"""Regressions for CoW gambit preservation, S01-S09 300% cap, S09 8004 recovery, and diagnostic logging."""
from __future__ import annotations

import json
import os
import sys
import tempfile
import types
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT / 'build'))
from common_inputs import upstream_server  # noqa: E402

OVERLAY = ROOT / 'build/engine_overlay'
ENGINE = upstream_server()
JP_STATIC = ROOT / 'build/out/jp_offline/engine/static'
JP_MST = JP_STATIC / 'mst_decoded'
JP_TXT = JP_STATIC / 'text_decoded'
os.environ.setdefault('EXVIUS_MST_DIR', str(JP_MST))
os.environ.setdefault('MST_DIR', str(JP_MST))
os.environ.setdefault('TEXT_DIR', str(JP_TXT))
if str(ENGINE) not in sys.path:
    sys.path.insert(0, str(ENGINE))
if str(OVERLAY) not in sys.path:
    sys.path.insert(0, str(OVERLAY))

import data_paths as dp  # noqa: E402
import jp_battle_source as jbs  # noqa: E402
import jp_cow_ui as cu  # noqa: E402
import player_state as ps  # noqa: E402

dp.MST_DIR = str(JP_MST)
dp.TEXT_DIR = str(JP_TXT)
ps.MST_DIR = str(JP_MST)
cu._GAMBIT_CACHE = None

MAIN_ENCOUNTERS = Path(
    r'C:\Users\USER\Documents\Projects\exvius-offline-ko\inputs\upstream\source\server\event_encounters.json'
)


class _Player:
    def __init__(self, data=None):
        self.data = data if data is not None else {}
        self.mode = 'live'
        self.dirty = False


def _with_state_player(player, fn):
    mod = types.ModuleType('ffbe_state')
    mod.State = types.SimpleNamespace(player=player)
    prev = sys.modules.get('ffbe_state')
    sys.modules['ffbe_state'] = mod
    try:
        return fn()
    finally:
        if prev is None:
            sys.modules.pop('ffbe_state', None)
        else:
            sys.modules['ffbe_state'] = prev


def test_rfm_and_depart_none_preserves_vs_explicit_empty_clears():
    """(a) Missing 5th field (None) preserves same-season/area ids; explicit '' clears."""
    with tempfile.TemporaryDirectory() as td:
        exvius_dir = Path(td) / 'exvius'
        saves_dir = exvius_dir / 'saves'
        saves_dir.mkdir(parents=True)
        state_file = saves_dir / 'campaign.json'
        sync_file = exvius_dir / cu._COW_GAMBIT_SYNC_NAME
        cu.set_state_file(str(state_file))

        # S02 (area 9531) Lv99 with 1000,1007 armed
        p = _Player({
            'cow_tfa_gambit_ids': [1000, 1007],
            'cow_tfa_gambit_season': 2,
            'cow_tfa_gambit_area': '9531',
        })
        # ready_for_mission without 5th field (None) preserves valid ids + sync file
        cu.ready_for_mission(p, '9531:99:0:0')
        assert p.data['cow_tfa_gambit_ids'] == [1000, 1007]
        assert 'ids=1000,1007' in sync_file.read_text(encoding='ascii')

        # depart without 5th field (None) also preserves valid ids + sync file
        cu.depart(p, '9531:99:0:0')
        assert p.data['cow_tfa_gambit_ids'] == [1000, 1007]
        assert 'ids=1000,1007' in sync_file.read_text(encoding='ascii')

        # Cross-season ready_for_mission without 5th field clears stale ids
        cu.ready_for_mission(p, '9530:99:0:0')
        assert p.data['cow_tfa_gambit_ids'] == []
        assert p.data['cow_tfa_gambit_season'] == 1
        assert p.data['cow_tfa_gambit_area'] == '9530'
        assert 'ids=\n' in sync_file.read_text(encoding='ascii')

        # Explicit 5th field "" (all deselected) clears stored ids + sync file
        p2 = _Player({
            'cow_tfa_gambit_ids': [1000, 1007],
            'cow_tfa_gambit_season': 2,
            'cow_tfa_gambit_area': '9531',
        })
        cu.ready_for_mission(p2, '9531:99:0:0:')
        assert p2.data['cow_tfa_gambit_ids'] == []
        assert 'ids=\n' in sync_file.read_text(encoding='ascii')

        p3 = _Player({
            'cow_tfa_gambit_ids': [1000, 1007],
            'cow_tfa_gambit_season': 2,
            'cow_tfa_gambit_area': '9531',
        })
        cu.depart(p3, '9531:99:0:0:')
        assert p3.data['cow_tfa_gambit_ids'] == []
        assert 'ids=\n' in sync_file.read_text(encoding='ascii')


def test_active_gambit_ids_and_sync_write_warn_on_errors(capsys, monkeypatch):
    """(b) _active_cow_gambit_ids warns and keeps valid ids; sync write warns on error."""
    p = _Player({
        'cow_tfa_gambit_season': 2,
        'cow_tfa_gambit_area': '9531',
        'cow_tfa_gambit_ids': ['1000', 'bad', -5, '1007', None],
    })
    got = _with_state_player(p, lambda: jbs._active_cow_gambit_ids(season=2, area_id='9531'))
    assert got == [1000, 1007]
    out = capsys.readouterr().out
    assert '[COW_GAMBIT] skipped bad gambit id' in out

    # Season mismatch logs diagnostic
    got2 = _with_state_player(p, lambda: jbs._active_cow_gambit_ids(season=1, area_id='9530'))
    assert got2 == []
    assert '[COW_GAMBIT] season mismatch' in capsys.readouterr().out

    # Area mismatch logs diagnostic
    got3 = _with_state_player(p, lambda: jbs._active_cow_gambit_ids(season=2, area_id='9530'))
    assert got3 == []
    assert '[COW_GAMBIT] area mismatch' in capsys.readouterr().out

    # Sync write failure logs warning instead of swallowing silently
    with tempfile.TemporaryDirectory() as td:
        exvius_dir = Path(td) / 'exvius'
        saves_dir = exvius_dir / 'saves'
        saves_dir.mkdir(parents=True)
        cu.set_state_file(str(saves_dir / 'campaign.json'))

        def _boom(*_a, **_kw):
            raise OSError('disk full')

        monkeypatch.setattr(os, 'replace', _boom)
        cu._write_cow_gambit_sync(2, '9531', [1000])
        assert '[COW_GAMBIT] sync write failed' in capsys.readouterr().out


def test_resolve_cow_target_level_diagnostic_logs(capsys):
    """(c) resolve_cow_target_level logs mismatch, out-of-tier, cow_levels, and tier_start."""
    # Ownership mismatch -> falls back to tier_start=80
    p = _Player({'exvius_tfa': {'active': {
        'boss_level': 99, 'mission_id': '98000018', 'season': 1}}})
    assert _with_state_player(p, lambda: jbs.resolve_cow_target_level(
        {'minimum': 80}, orig_mid='71000105', new_mid='98000022')) == 80
    out = capsys.readouterr().out
    assert '[COW_LV] ownership mismatch' in out
    assert '[COW_LV] fallback tier_start=80' in out

    # Owned but out-of-tier -> falls back to valid cow_levels
    p2 = _Player({
        'exvius_tfa': {'active': {'boss_level': 99, 'mission_id': '98000020', 'season': 1}},
        'cow_levels': {'1': 51},
    })
    assert _with_state_player(p2, lambda: jbs.resolve_cow_target_level(
        {'minimum': 40}, orig_mid='71000103', new_mid='98000020')) == 51
    out2 = capsys.readouterr().out
    assert '[COW_LV] armed boss_level=99 out of tier=3' in out2
    assert "[COW_LV] fallback cow_levels['1']=51" in out2


def test_all_35_seasons_gambit_integrity_and_300pct_cap():
    """(d) All 35 seasons: 0 missing IDs, KO strings present, S09 8004 recovered, S01-S13/S15 == 300%."""
    cu._GAMBIT_CACHE = None
    tbl = cu._gambit_tables()
    ko = json.loads((OVERLAY / 'gl_cow_gambit_ko.json').read_text(encoding='utf-8-sig'))
    ko_names = ko.get('names') or {}
    ko_explains = ko.get('explains') or {}

    # S09 8004 schema check
    g8004 = tbl['mst'].get('8004')
    assert g8004 is not None
    assert g8004['sx4kyW0i'] == '8'
    assert g8004['Yc8Mm6y7'] == '3'
    assert g8004['b9ee82af'] == '65'
    assert 'MST_GAMBIT_NAME_8004' in ko_names
    assert 'MST_GAMBIT_EXPLAIN_8004' in ko_explains

    exact_300 = set(range(1, 14)) | {15}
    for season_no in range(1, 36):
        eid = str(7100000 + season_no - 1)
        evt_rows = tbl['evt'].get(eid) or []
        assert evt_rows, f'missing event rows for S{season_no:02d} ({eid})'
        ids: list[str] = []
        for er in evt_rows:
            for gid in (x.strip() for x in str(er.get('i1kVPwjL') or '').split(',') if x.strip()):
                if gid not in ids:
                    ids.append(gid)
                assert gid in tbl['mst'], f'S{season_no:02d} missing gambit MST {gid}'
                assert f'MST_GAMBIT_NAME_{gid}' in ko_names, f'S{season_no:02d} missing KO name {gid}'
                assert f'MST_GAMBIT_EXPLAIN_{gid}' in ko_explains, f'S{season_no:02d} missing KO explain {gid}'
        total_pct = sum(
            cu._cow_gambit_score_bonus(eid, gid, tbl['mst'][gid].get('b9ee82af'))
            for gid in ids
        )
        if season_no in exact_300:
            assert total_pct == 300, f'S{season_no:02d} ({eid}) expected 300%, got {total_pct}%'
        else:
            assert total_pct >= 300, f'S{season_no:02d} ({eid}) expected >=300%, got {total_pct}%'


def test_all_35_seasons_tier5_bundle_scaling_smoke():
    """(e) Smoke-test tier-5 scaling across all 35 seasons using main repo event_encounters.json."""
    if not MAIN_ENCOUNTERS.is_file():
        pytest.skip('main repo event_encounters.json not available')
    enc = json.loads(MAIN_ENCOUNTERS.read_text(encoding='utf-8')).get('missions') or {}
    seasons = (cu._doc().get('seasons') or {})
    assert len(seasons) == 35
    for area_id, s in sorted(seasons.items(), key=lambda kv: int(kv[1].get('cow_season') or 0)):
        season_no = int(s.get('cow_season') or 0)
        t5 = next(t for t in (s.get('tiers') or []) if int(t.get('tier') or 0) == 5)
        raw_mid = str(t5.get('raw_mission_id') or '')
        served_mid = str(t5.get('served_mission_id') or '')
        entry = enc.get(raw_mid)
        if not isinstance(entry, dict):
            continue
        bundle = entry.get('bundle') or entry
        if not isinstance(bundle, dict) or not isinstance(bundle.get('bV34YIJQ'), list):
            continue
        p = _Player({
            'exvius_tfa': {'active': {'boss_level': 99, 'mission_id': served_mid, 'season': season_no}},
            'cow_levels': {str(season_no): 99},
        })
        out = _with_state_player(
            p,
            lambda b=bundle, rm=raw_mid, sm=served_mid: jbs.apply_cow_tier_scaling(
                b, {'minimum': 80}, orig_mid=rm, new_mid=sm
            ),
        )
        assert isinstance(out, dict) and out.get('bV34YIJQ'), f'S{season_no:02d} ({raw_mid}) empty parts'
        for row in out['bV34YIJQ']:
            if isinstance(row, dict):
                assert row.get('7wV3QZ80') == '99', f'S{season_no:02d} level not 99'


def test_cow_gambit_scope_norm_and_invalid_ids_guard(capsys):
    """Boundary: str/int season & area mix preserves gambits; corrupted ids fallback to []."""
    # Mixed str/int season & area preserves valid gambit ids
    p = _Player({
        'cow_tfa_gambit_ids': [1000],
        'cow_tfa_gambit_season': '1',
        'cow_tfa_gambit_area': 7100,
    })
    assert cu._stored_cow_gambit_ids_for_scope(p.data, 1, '7100', level=99) == [1000]

    # Corrupted str/int cow_tfa_gambit_ids in 4-field ready_for_mission -> warning + []
    for bad in ('8004', 12345):
        p_bad = _Player({
            'cow_tfa_gambit_ids': bad,
            'cow_tfa_gambit_season': 1,
            'cow_tfa_gambit_area': '7100',
        })
        cu.ready_for_mission(p_bad, '7100:99:0:98000022')
        out = capsys.readouterr().out
        assert '[COW_GAMBIT] ignored invalid stored cow_tfa_gambit_ids' in out
        assert p_bad.data['cow_tfa_gambit_ids'] == []


def test_resolve_cow_target_level_none_str_key_fallback():
    """Boundary: cow_levels={'1': None, 1: 95} selects int key 95 instead of skipping."""
    p = _Player({'cow_levels': {'1': None, 1: 95}})
    assert _with_state_player(p, lambda: jbs.resolve_cow_target_level(
        {'minimum': 80}, orig_mid='71000105', new_mid='98000022')) == 95
