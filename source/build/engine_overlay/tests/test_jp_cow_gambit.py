from __future__ import annotations

import copy
import json
import os
import re
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT / 'build'))
from common_inputs import upstream_server  # noqa: E402

ENGINE = upstream_server()
JP_STATIC = ROOT / 'build/out/jp_offline/engine/static'
JP_MST = JP_STATIC / 'mst_decoded'
JP_TXT = JP_STATIC / 'text_decoded'

if not (ENGINE / 'battle_content.py').is_file():
    raise SystemExit('engine server source not found: ' + str(ENGINE))
if not (JP_MST / 'F_TFA_GAMBIT_MST.ndjson').is_file():
    raise SystemExit('JP mst_decoded not found: ' + str(JP_MST))

os.environ.setdefault('EXVIUS_MST_DIR', str(JP_MST))
os.environ.setdefault('MST_DIR', str(JP_MST))
os.environ.setdefault('TEXT_DIR', str(JP_TXT))
sys.path.insert(0, str(ENGINE))
sys.path.insert(0, str(ROOT / 'build/engine_overlay'))

import battle_content as bc  # noqa: E402
import data_paths as dp  # noqa: E402
import ffbe_state  # noqa: E402
import jp_battle_source as jbs  # noqa: E402
import jp_cow_ui as cu  # noqa: E402
import player_state as ps  # noqa: E402

dp.MST_DIR = str(JP_MST)
dp.TEXT_DIR = str(JP_TXT)
ps.MST_DIR = str(JP_MST)
cu._GAMBIT_CACHE = None

jbs.install()


class _Player:
    def __init__(self, data=None):
        self.data = data if data is not None else {}
        self.dirty = False
        self.mode = 'live'


def test_gambit_master_param_format_measured():
    rows = cu._gambit_tables()['mst']
    # Type 1 xHZj7Va5 order is ATK,DEF,MAG,SPR,HP,?,? (verified against F_TEXT_GAMBIT_NAME/EXPLAIN).
    assert rows['1001']['xHZj7Va5'] == '0,0,0,0,150,0,0'      # Enemy HP +150%
    assert rows['1003']['xHZj7Va5'] == '50,0,50,0,0,0,0'       # Enemy ATK/MAG +50%
    assert rows['1005']['xHZj7Va5'] == '0,75,0,75,0,0,0'       # Enemy DEF/SPR +75%
    assert rows['2000']['xHZj7Va5'] == '30,30,30,30,30,30,30,30'  # Enemy Elemental Res +30%
    assert rows['2000']['a4hXTIm0'] == '1'                      # enemy target
    assert rows['2002']['a4hXTIm0'] == '0'                      # party target (ignored on boss)


def test_depart_and_cow_rfm4_gambit_ids_backcompat_and_parse():
    with tempfile.TemporaryDirectory() as td:
        cu.set_state_file(os.path.join(td, 'campaign.json'))
        p = ps.PlayerState(ps.default_state(), mode='live')

        # Legacy 4-field cow_depart with no prior season ownership clears stale ids.
        p.data['cow_tfa_gambit_ids'] = [999]
        r = cu.depart(p, '9530:60:60:2')
        assert r['ok'] == 1, r
        assert p.data['cow_tfa_gambit_ids'] == []

        # 5th field: dedupe, keep valid master ids, drop junk/nonexistent ids.
        r = cu.depart(p, '9530:99:60:2:1001,1003,1005,2000,1001,abc,99999,-5')
        assert r['ok'] == 1, r
        assert p.data['cow_tfa_gambit_ids'] == [1001, 1003, 1005, 2000]

        # E2E r7u93: screen-4 cow_rfm4 arms ids, then 4-field cow_depart (C
        # request without ids) must NOT wipe them.
        r = cu.handle(p, 'cow_rfm4:9530:99:60:2:1001,1003')
        assert r['ok'] == 1, r
        assert p.data['cow_tfa_gambit_ids'] == [1001, 1003]
        r = cu.handle(p, 'cow_depart:9530:99:60:2')
        assert r['ok'] == 1, r
        assert p.data['cow_tfa_gambit_ids'] == [1001, 1003]
        assert p.data['cow_tfa_gambit_season'] == 1
        assert p.data['cow_tfa_gambit_area'] == '9530'

        # 2-field manage-difficulty depart keeps the same-season ids too.
        r = cu.handle(p, 'cow_depart:9530:99')
        assert r['ok'] == 1, r
        assert p.data['cow_tfa_gambit_ids'] == [1001, 1003]

        # 4-field cow_rfm4 (missing 5th field) preserves same-season/area ids.
        r = cu.handle(p, 'cow_rfm4:9530:99:60:2')
        assert r['ok'] == 1, r
        assert p.data['cow_tfa_gambit_ids'] == [1001, 1003]

        # Re-entering screen 4 with explicit empty 5th field clears ids.
        r = cu.handle(p, 'cow_rfm4:9530:99:60:2:')
        assert r['ok'] == 1, r
        assert p.data['cow_tfa_gambit_ids'] == []

        # Different area/season never inherits previous season gambit ids.
        r = cu.handle(p, 'cow_rfm4:9530:99:60:2:1001,1003')
        assert r['ok'] == 1, r
        assert p.data['cow_tfa_gambit_ids'] == [1001, 1003]
        r = cu.handle(p, 'cow_depart:9531:15:60:2')
        assert r['ok'] == 1, r
        assert p.data['cow_tfa_gambit_ids'] == []
        assert p.data['cow_tfa_gambit_area'] == '9531'
        # Explicit 5th field wins even on departure.
        r = cu.handle(p, 'cow_depart:9530:99:60:2:1005')
        assert r['ok'] == 1, r
        assert p.data['cow_tfa_gambit_ids'] == [1005]

        # Explicit empty 5th field clears armed ids (C always sends trailing ':').
        assert cu.handle(p, 'cow_rfm4:9530:99:60:2:1001,1003')['ok'] == 1
        assert p.data['cow_tfa_gambit_ids'] == [1001, 1003]
        r = cu.handle(p, 'cow_depart:9530:99:0:0:')
        assert r['ok'] == 1, r
        assert p.data['cow_tfa_gambit_ids'] == []
        r = cu.handle(p, 'cow_rfm4:9530:99:0:0:')
        assert r['ok'] == 1, r
        assert p.data['cow_tfa_gambit_ids'] == []

        # Unicode superscript digit must be skipped without ValueError crashing the request.
        assert cu._valid_cow_gambit_ids(1, '1001,\u00b2,1003') == [1001, 1003]
        r = cu.handle(p, 'cow_depart:9530:99:60:2:\u00b2,1001,1003')
        assert r['ok'] == 1, r
        assert p.data['cow_tfa_gambit_ids'] == [1001, 1003]


def test_cow_gambit_type1_type2_scaling_math_and_isolation():
    entry = jbs._raw_event_encounter_entry(bc, '95290105')
    assert entry and isinstance(entry.get('bundle'), dict)
    raw = copy.deepcopy(entry['bundle'])
    clash = entry.get('clash_scale') or {'minimum': 80}

    old_state = getattr(ffbe_state.State, 'player', None)
    try:
        # gambit_ids=[] must match the legacy (no state) output exactly.
        ffbe_state.State.player = None
        baseline_no_state = jbs.apply_cow_tier_scaling(
            copy.deepcopy(raw), clash, orig_mid='95290105', new_mid='95290105')
        ffbe_state.State.player = _Player({
            'cow_tfa_gambit_ids': [],
            'cow_tfa_gambit_season': 35,
            'cow_tfa_gambit_area': '9529',
        })
        baseline = jbs.apply_cow_tier_scaling(
            copy.deepcopy(raw), clash, orig_mid='95290105', new_mid='95290105')
        assert baseline == baseline_no_state

        # Type 1: HP +150 (1001), ATK/MAG +50 (1003), DEF/SPR +75 (1005).
        # Type 2: enemy elemental res +30 (2000).
        ffbe_state.State.player = _Player({
            'cow_tfa_gambit_ids': [1001, 1003, 1005, 2000],
            'cow_tfa_gambit_season': 35,
            'cow_tfa_gambit_area': '9529',
        })
        boosted = jbs.apply_cow_tier_scaling(
            copy.deepcopy(raw), clash, orig_mid='95290105', new_mid='95290105')
        assert len(boosted['bV34YIJQ']) == len(baseline['bV34YIJQ']) == 3
        for base_p, boost_p in zip(baseline['bV34YIJQ'], boosted['bV34YIJQ']):
            base_hp = int(base_p['fh31sk7B'])
            base_atk = int(base_p['9NBV1XCS'])
            base_def = int(base_p['Pn5w9dfh'])
            base_mag = int(base_p['84FJM3PD'])
            base_spr = int(base_p['T8xMDAZ4'])
            assert int(boost_p['fh31sk7B']) == base_hp * 250 // 100
            assert int(boost_p['9NBV1XCS']) == base_atk * 150 // 100
            assert int(boost_p['84FJM3PD']) == base_mag * 150 // 100
            assert int(boost_p['Pn5w9dfh']) == base_def * 175 // 100
            assert int(boost_p['T8xMDAZ4']) == base_spr * 175 // 100
            assert boost_p['PC97pWQj'] == base_p['PC97pWQj']  # MP untouched
            base_res = [int(x) for x in str(base_p['hn42BL3Q']).split(',')]
            boost_res = [int(x) for x in str(boost_p['hn42BL3Q']).split(',')]
            assert len(base_res) == len(boost_res) == 9
            assert boost_res[:8] == [v + 30 for v in base_res[:8]]
            assert boost_res[8] == base_res[8]
            assert boost_p['cNzS27x6'] == base_p['cNzS27x6']
            assert boost_p['xqartN26'] == base_p['xqartN26']

        # Type 2 only + party-target row (2002) must not buff the enemy.
        ffbe_state.State.player = _Player({
            'cow_tfa_gambit_ids': [2000, 2002],
            'cow_tfa_gambit_season': 35,
            'cow_tfa_gambit_area': '9529',
        })
        t2 = jbs.apply_cow_tier_scaling(
            copy.deepcopy(raw), clash, orig_mid='95290105', new_mid='95290105')
        for base_p, t2_p in zip(baseline['bV34YIJQ'], t2['bV34YIJQ']):
            assert t2_p['fh31sk7B'] == base_p['fh31sk7B']
            assert t2_p['9NBV1XCS'] == base_p['9NBV1XCS']
            base_res = [int(x) for x in str(base_p['hn42BL3Q']).split(',')]
            t2_res = [int(x) for x in str(t2_p['hn42BL3Q']).split(',')]
            assert t2_res[:8] == [v + 30 for v in base_res[:8]]  # 2002 (target 0) skipped
            assert t2_res[8] == base_res[8]

        # Non-CoW mission stays byte-for-byte unchanged even with stale gambit ids.
        ffbe_state.State.player = _Player({'cow_tfa_gambit_ids': [1001, 2000]})
        non_cow = {
            '1IfDqR4n': [{'uv60hgDW': '9000'}],
            'bV34YIJQ': [{'fh31sk7B': '50000', '9NBV1XCS': '100', 'Pn5w9dfh': '100',
                          '84FJM3PD': '100', 'T8xMDAZ4': '100',
                          'hn42BL3Q': '0,0,0,0,0,0,0,0,0'}],
        }
        untouched = jbs.apply_cow_tier_scaling(
            copy.deepcopy(non_cow), None, orig_mid='90000101', new_mid='90000101')
        assert untouched == non_cow
    finally:
        ffbe_state.State.player = old_state


def test_c_depart_request_appends_selected_gambit_ids():
    rfm = (ROOT / 'build/static_patch/src/jp_cow_rfm.inc').read_text(encoding='utf-8')
    depart = rfm.split('if (p_is_touch_btn && p_is_touch_btn(gs, COW_RFM_TAG_DEPART, touch)) {', 1)[1]
    depart = depart.split('return;\n  }', 1)[0]
    assert 'char req[320];' in depart
    assert 'cow_rfm_append_sel_gambit_ids(req, sizeof req);' in depart


def test_e2e_rfm4_depart_battle_scaling_keeps_gambit_ids():
    """Screen4 cow_rfm4 -> 4-field cow_depart -> jnw49dUq scaler chain."""
    with tempfile.TemporaryDirectory() as td:
        cu.set_state_file(os.path.join(td, 'campaign.json'))
        p = ps.PlayerState(ps.default_state(), mode='live')
        assert cu.handle(p, 'cow_rfm4:9529:99:60:2:1001,1010')['ok'] == 1
        assert cu.handle(p, 'cow_depart:9529:99:60:2')['ok'] == 1
        assert p.data['cow_tfa_gambit_ids'] == [1001, 1010]

        entry = jbs._raw_event_encounter_entry(bc, '95290105')
        raw = copy.deepcopy(entry['bundle'])
        clash = entry.get('clash_scale') or {'minimum': 80}
        old_state = getattr(ffbe_state.State, 'player', None)
        try:
            base_data = copy.deepcopy(p.data)
            base_data['cow_tfa_gambit_ids'] = []
            ffbe_state.State.player = _Player(base_data)
            base = jbs.apply_cow_tier_scaling(
                copy.deepcopy(raw), clash, orig_mid='95290105', new_mid='95290105')
            ffbe_state.State.player = p
            got = jbs.apply_cow_tier_scaling(
                copy.deepcopy(raw), clash, orig_mid='95290105', new_mid='95290105')
            for b, g in zip(base['bV34YIJQ'], got['bV34YIJQ']):
                assert int(g['fh31sk7B']) == int(b['fh31sk7B']) * 250 // 100
                assert int(g['9NBV1XCS']) == int(b['9NBV1XCS']) * 180 // 100
                assert int(g['84FJM3PD']) == int(b['84FJM3PD']) * 180 // 100
        finally:
            ffbe_state.State.player = old_state


def _run_type7_bundle(mid, gambit_ids):
    entry = jbs._raw_event_encounter_entry(bc, mid)
    assert entry and isinstance(entry.get('bundle'), dict)
    raw = copy.deepcopy(entry['bundle'])
    season_area = {'95060105': (12, '9506'), '95180105': (24, '9518')}
    season, area = season_area.get(mid, (None, None))
    old_state = getattr(ffbe_state.State, 'player', None)
    try:
        player_data = {'cow_tfa_gambit_ids': list(gambit_ids)}
        if season is not None:
            player_data['cow_tfa_gambit_season'] = season
            player_data['cow_tfa_gambit_area'] = area
        ffbe_state.State.player = _Player(player_data)
        scaled = jbs.apply_cow_tier_scaling(
            copy.deepcopy(raw), entry.get('clash_scale'), orig_mid=mid, new_mid=mid)
        rewritten = jbs.rewrite_gl_bundle(scaled, mid)
    finally:
        ffbe_state.State.player = old_state
    return raw, rewritten


def test_cow_gambit_type7_s12_thranothor_ai_and_skills_injected():
    raw, out = _run_type7_bundle('95060105', [9000])
    part = out['bV34YIJQ'][0]
    assert part['8a6gAwN9'] == '900011203'
    assert part['A5x02C6a'] == '900011203'
    # Bundled AI master rows and skill set row are loaded from cow_gambit_ai.json.
    ai_doc = jbs._load_cow_gambit_ai()
    assert len(ai_doc['ai_rows']['900011203']) == 136
    assert all(str(r['8a6gAwN9']) == '900011203' for r in ai_doc['ai_rows']['900011203'])
    assert ai_doc['skill_set_rows']['900011203']['G4L0YIB2'] == 'TFA 12: ProtoDragon Gambit'
    base_ids = {str(sk['6E5u1xrs']) for sk in raw['Wp39QX52']}
    out_skills = {str(sk['6E5u1xrs']): sk for sk in out['Wp39QX52']}
    assert base_ids.issubset(set(out_skills))
    # All gambit skill rows available in the offline bundle catalog are injected (e.g. 900975/901026),
    # each unique and normalized through rewrite_gl_bundle.
    for sid in ('900975', '901026', '901112', '901113', '901115', '901116', '901092', '901097'):
        assert sid in out_skills, sid
    # Restored 20 S12 gambit skills are injected too; 901502 is listed twice in the 53-slot set.
    for sid in ('901482', '901483', '901484', '901485', '901501'):
        assert sid in out_skills, sid
    assert len([t for t in ai_doc['skill_set_rows']['900011203']['7qxLC5hP'].split(',') if t.strip()]) == 53
    assert len(out_skills) == len(out['Wp39QX52'])
    assert len(out['Wp39QX52']) == len(raw['Wp39QX52']) + 28
    # Ha9G5sCS list/delimiter normalization must have been applied consistently.
    for sk in out['Wp39QX52']:
        assert '[' not in str(sk.get('Ha9G5sCS') or '')


def test_cow_gambit_type7_s24_eithne_ai_and_skillset_replaced():
    _raw, out = _run_type7_bundle('95180105', [9001])
    part = out['bV34YIJQ'][0]
    assert part['8a6gAwN9'] == '900011317'
    assert part['A5x02C6a'] == '900011317'
    ai_doc = jbs._load_cow_gambit_ai()
    assert len(ai_doc['ai_rows']['900011317']) == 61
    assert all(str(r['8a6gAwN9']) == '900011317' for r in ai_doc['ai_rows']['900011317'])
    assert ai_doc['skill_set_rows']['900011317']['G4L0YIB2'] == 'TFA 24 Eithne Gambit'
    # Existing Wp39QX52 rows stay unique/valid after the skill-set swap.
    assert len([t for t in ai_doc['skill_set_rows']['900011317']['7qxLC5hP'].split(',') if t.strip()]) == 34
    sids = [str(sk['6E5u1xrs']) for sk in out['Wp39QX52']]
    assert len(sids) == len(set(sids))
    assert '901872' in sids and '901866' in sids
    # Restored 13 S24 gambit skills are injected too.
    for sid in ('901859', '901860', '901874', '901884'):
        assert sid in sids, sid


def test_cow_gambit_type7_unselected_keeps_original_ai():
    for mid, orig_ai in (('95060105', '900011202'), ('95180105', '900011316')):
        _raw, out = _run_type7_bundle(mid, [1001])
        part = out['bV34YIJQ'][0]
        assert part['8a6gAwN9'] == orig_ai
        assert part['A5x02C6a'] == orig_ai


def test_cow_gambit_type7_season_and_area_isolation():
    entry = jbs._raw_event_encounter_entry(bc, '71010101')
    assert entry and isinstance(entry.get('bundle'), dict)
    raw = copy.deepcopy(entry['bundle'])
    old_state = getattr(ffbe_state.State, 'player', None)
    try:
        # Stored S12 selection must not leak into S2 (71010101) scaling.
        ffbe_state.State.player = _Player({
            'cow_tfa_gambit_ids': [9000],
            'cow_tfa_gambit_season': 12,
            'cow_tfa_gambit_area': '9506',
        })
        assert jbs._active_cow_gambit_ids(season=2, area_id={'9531', '7101'}) == []
        assert jbs._active_cow_gambit_ids(season=12, area_id='9506') == [9000]
        ffbe_state.State.player = _Player({
            'cow_tfa_gambit_ids': [9000],
            'cow_tfa_gambit_area': '9506',
        })
        assert jbs._active_cow_gambit_ids(season=2, area_id='9531') == []
        ffbe_state.State.player = _Player({'cow_tfa_gambit_ids': [9000]})
        unscaled = jbs.apply_cow_tier_scaling(
            copy.deepcopy(raw), None, orig_mid='71010101', new_mid='71010101')
        ffbe_state.State.player = _Player({
            'cow_tfa_gambit_ids': [9000],
            'cow_tfa_gambit_season': 12,
            'cow_tfa_gambit_area': '9506',
        })
        got = jbs.apply_cow_tier_scaling(
            copy.deepcopy(raw), None, orig_mid='71010101', new_mid='71010101')
        assert all(str(p.get('8a6gAwN9')) != '900011203' for p in got['bV34YIJQ'])
        assert [p.get('8a6gAwN9') for p in got['bV34YIJQ']] == [
            p.get('8a6gAwN9') for p in unscaled['bV34YIJQ']]
        # Direct Type 7 AI season guard: S12 AI is blocked for S2, allowed for S12.
        guard = {'bV34YIJQ': [{'8a6gAwN9': '5', 'A5x02C6a': '5'}], 'Wp39QX52': []}
        jbs._apply_cow_gambit_ai(guard, ['900011203'], season=2)
        assert guard['bV34YIJQ'][0]['8a6gAwN9'] == '5'
        jbs._apply_cow_gambit_ai(guard, ['900011203'], season=12)
        assert guard['bV34YIJQ'][0]['8a6gAwN9'] == '900011203'
    finally:
        ffbe_state.State.player = old_state


def test_cow_gambit_ai_json_has_no_undefined_skill_ids():
    ai_doc = jbs._load_cow_gambit_ai()
    assert len(ai_doc['skill_rows']) == 86
    assert len(set(ai_doc['skill_rows'])) == 86
    assert ai_doc['_provenance']['restored_from_aenigmatic_ffbe_count'] == 33
    assert ai_doc['_provenance']['removed_undefined_skill_ids'] == []
    defined = set(ai_doc['skill_rows'])
    # Also honour any local base F_MONSTER_SKILL_MST master when present.
    base_tsv = ENGINE / 'content' / 'battle' / 'F_MONSTER_SKILL_MST.tsv'
    if base_tsv.is_file():
        with open(base_tsv, encoding='utf-8') as fh:
            for line in fh:
                if line.startswith('#') or not line.strip():
                    continue
                defined.add(line.split('\t', 1)[0].strip())
    for name in ('F_MONSTER_SKILL_MST.ndjson', 'F_MONSTER_SKILL_MST.ndjson.global'):
        p = JP_MST / name
        if p.is_file():
            with open(p, encoding='utf-8') as fh:
                for line in fh:
                    if line.strip():
                        rid = str(json.loads(line).get('6E5u1xrs') or '')
                        if rid:
                            defined.add(rid)
    for gid, ss in ai_doc['skill_set_rows'].items():
        toks = [t.strip() for t in str(ss.get('7qxLC5hP') or '').split(',')]
        for sid in toks:
            if sid:
                assert sid in defined, f'skill_set_rows[{gid}] undefined skill {sid}'
        for row in ai_doc['ai_rows'][gid]:
            for m in re.finditer(r'(?<![A-Za-z0-9_])skill:(\d+)', str(row.get('B2FW5Qjq') or '')):
                idx = int(m.group(1)) - 1
                assert 0 <= idx < len(toks) and toks[idx] in defined, (
                    f'ai_rows[{gid}].w7VR6ypY={row.get("w7VR6ypY")} undefined skill {m.group(1)}')


def test_cow_gambit_ai_master_runtime_injection():
    import jp_compat

    with tempfile.TemporaryDirectory() as td:
        root = Path(td)
        mst = root / 'res' / 'mst'
        mst.mkdir(parents=True)
        dat = mst / 'Ver807_PCm9K3no.dat'
        dat.write_text(jp_compat._cow_dat_encrypt_row(
            {'8a6gAwN9': '1', 'w7VR6ypY': '1'}, 'yFr6Kj3P', True) + '\n', encoding='ascii')
        state_file = root / 'a' / 'b' / 'state.json'
        state_file.parent.mkdir(parents=True)
        state_file.write_text('{}', encoding='utf-8')

        class _St:
            STATE_FILE = str(state_file)

        class _Srv:
            st = _St()

        assert jp_compat.install_cow_gambit_ai_master(_Srv()) == 197
        lines = dat.read_text(encoding='ascii').splitlines()
        assert len(lines) == 198
        ids = {str(jp_compat._cow_dat_decode_row(ln, 'yFr6Kj3P').get('8a6gAwN9')) for ln in lines}
        assert '900011203' in ids and '900011317' in ids and '1' in ids
        # Idempotent: rows already present are not appended again.
        assert jp_compat.install_cow_gambit_ai_master(_Srv()) == 0


def test_cow_gambit_ai_master_preserves_crlf_eol():
    import jp_compat

    with tempfile.TemporaryDirectory() as td:
        root = Path(td)
        mst = root / 'res' / 'mst'
        mst.mkdir(parents=True)
        dat = mst / 'Ver807_PCm9K3no.dat'
        line = jp_compat._cow_dat_encrypt_row(
            {'8a6gAwN9': '1', 'w7VR6ypY': '1'}, 'yFr6Kj3P', True)
        dat.write_bytes((line + '\r\n').encode('ascii'))
        state_file = root / 'a' / 'b' / 'state.json'
        state_file.parent.mkdir(parents=True)
        state_file.write_text('{}', encoding='utf-8')

        class _St:
            STATE_FILE = str(state_file)

        class _Srv:
            st = _St()

        assert jp_compat.install_cow_gambit_ai_master(_Srv()) == 197
        raw = dat.read_bytes()
        assert raw.endswith(b'\r\n')
        assert b'\n' not in raw.replace(b'\r\n', b'')
        assert len(raw.splitlines()) == 198


def test_cow_gambit_ai_master_stamp_fast_path_and_repatch():
    import jp_compat

    with tempfile.TemporaryDirectory() as td:
        root = Path(td)
        mst = root / 'res' / 'mst'
        mst.mkdir(parents=True)
        dat = mst / 'Ver807_PCm9K3no.dat'
        original = (jp_compat._cow_dat_encrypt_row(
            {'8a6gAwN9': '1', 'w7VR6ypY': '1'}, 'yFr6Kj3P', True) + '\n').encode('ascii')
        dat.write_bytes(original)
        state_file = root / 'a' / 'b' / 'state.json'
        state_file.parent.mkdir(parents=True)
        state_file.write_text('{}', encoding='utf-8')

        class _St:
            STATE_FILE = str(state_file)

        class _Srv:
            st = _St()

        assert jp_compat.install_cow_gambit_ai_master(_Srv()) == 197
        stamp = mst / '.cow_gambit_ai_stamp.json'
        assert stamp.is_file()

        calls = []
        orig_decrypt = jp_compat._cow_dat_decrypt_layer

        def _counting(line, key):
            calls.append(1)
            return orig_decrypt(line, key)

        jp_compat._cow_dat_decrypt_layer = _counting
        try:
            assert jp_compat.install_cow_gambit_ai_master(_Srv()) == 0
            assert calls == [], 'stamp fast-path must skip decryption/scan'
        finally:
            jp_compat._cow_dat_decrypt_layer = orig_decrypt

        # Replacing the .dat invalidates the stamp and triggers a full re-patch.
        dat.write_bytes(original[:-1] + b'\r\n')
        assert jp_compat.install_cow_gambit_ai_master(_Srv()) == 197
        assert len(dat.read_bytes().splitlines()) == 198
        # Stamp is refreshed: next call is fast again.
        calls.clear()
        jp_compat._cow_dat_decrypt_layer = _counting
        try:
            assert jp_compat.install_cow_gambit_ai_master(_Srv()) == 0
            assert calls == []
        finally:
            jp_compat._cow_dat_decrypt_layer = orig_decrypt


def test_cow_gambit_fail_closed_missing_or_invalid_season_area():
    entry = jbs._raw_event_encounter_entry(bc, '95290105')
    raw = copy.deepcopy(entry['bundle'])
    clash = entry.get('clash_scale') or {'minimum': 80}
    old_state = getattr(ffbe_state.State, 'player', None)
    try:
        ffbe_state.State.player = None
        baseline = jbs.apply_cow_tier_scaling(
            copy.deepcopy(raw), clash, orig_mid='95290105', new_mid='95290105')
        bad_states = [
            {'cow_tfa_gambit_ids': [1001, 1003, 2000, 9000]},
            {'cow_tfa_gambit_ids': [1001, 1003, 2000, 9000],
             'cow_tfa_gambit_season': 0, 'cow_tfa_gambit_area': '9529'},
            {'cow_tfa_gambit_ids': [1001, 1003, 2000, 9000],
             'cow_tfa_gambit_season': 35, 'cow_tfa_gambit_area': ''},
            {'cow_tfa_gambit_ids': [1001, 1003, 2000, 9000],
             'cow_tfa_gambit_season': 35, 'cow_tfa_gambit_area': 0},
            {'cow_tfa_gambit_ids': [1001, 1003, 2000, 9000],
             'cow_tfa_gambit_season': 'x', 'cow_tfa_gambit_area': 'abc'},
        ]
        for bad in bad_states:
            ffbe_state.State.player = _Player(copy.deepcopy(bad))
            assert jbs._active_cow_gambit_ids(season=35, area_id='9529') == []
            got = jbs.apply_cow_tier_scaling(
                copy.deepcopy(raw), clash, orig_mid='95290105', new_mid='95290105')
            assert [int(p['fh31sk7B']) for p in got['bV34YIJQ']] == [
                int(p['fh31sk7B']) for p in baseline['bV34YIJQ']]
    finally:
        ffbe_state.State.player = old_state


def test_cow_gambit_season_mismatch_none_season_is_fail_closed():
    assert jbs._cow_gambit_season_mismatch(9000, None) is True
    assert jbs._cow_gambit_season_mismatch('900011203', None) is True
    assert jbs._cow_gambit_season_mismatch(1001, None) is False


def test_cow_gambit_ai_master_partial_write_skips_stamp_and_repairs():
    import jp_compat

    with tempfile.TemporaryDirectory() as td:
        root = Path(td)
        mst = root / 'res' / 'mst'
        mst_ko = root / 'ffbe' / 'mst_ko'
        mst.mkdir(parents=True)
        mst_ko.mkdir(parents=True)
        original = jp_compat._cow_dat_encrypt_row(
            {'8a6gAwN9': '1', 'w7VR6ypY': '1'}, 'yFr6Kj3P', True) + '\n'
        dat = mst / 'Ver807_PCm9K3no.dat'
        dat2 = mst_ko / 'Ver807_PCm9K3no.dat'
        dat.write_text(original, encoding='ascii')
        dat2.write_text(original, encoding='ascii')
        state_file = root / 'a' / 'b' / 'state.json'
        state_file.parent.mkdir(parents=True)
        state_file.write_text('{}', encoding='utf-8')

        class _St:
            STATE_FILE = str(state_file)

        class _Srv:
            st = _St()

        import jp_korean as jk

        stamp = mst / '.cow_gambit_ai_stamp.json'
        orig_write = jk._write_dat_atomic
        failed_path = dat2.resolve()

        def _flaky_write(target, data):
            if Path(target).resolve() == failed_path:
                raise OSError('injected write failure')
            return orig_write(target, data)

        jk._write_dat_atomic = _flaky_write
        try:
            assert jp_compat.install_cow_gambit_ai_master(_Srv()) == 197
        finally:
            jk._write_dat_atomic = orig_write
        assert not stamp.exists()
        assert len(dat2.read_text(encoding='ascii').splitlines()) == 1

        assert jp_compat.install_cow_gambit_ai_master(_Srv()) == 197
        assert stamp.is_file()
        assert len(dat.read_text(encoding='ascii').splitlines()) == 198
        assert len(dat2.read_text(encoding='ascii').splitlines()) == 198

def test_cow_gambit_ai_master_per_target_patch_preserves_larger_copy():
    import jp_compat

    with tempfile.TemporaryDirectory() as td:
        root = Path(td)
        mst = root / 'res' / 'mst'
        mst_ko = root / 'ffbe' / 'mst_ko'
        mst.mkdir(parents=True)
        mst_ko.mkdir(parents=True)
        base = jp_compat._cow_dat_encrypt_row(
            {'8a6gAwN9': '1', 'w7VR6ypY': '1'}, 'yFr6Kj3P', True)
        dat_a = mst / 'Ver807_PCm9K3no.dat'
        dat_b = mst_ko / 'Ver807_PCm9K3no.dat'
        dat_a.write_text(base + '\n', encoding='ascii')
        b_lines = [base]
        for i in range(500):
            b_lines.append(jp_compat._cow_dat_encrypt_row(
                {'8a6gAwN9': '8%05d' % i, 'w7VR6ypY': '1'}, 'yFr6Kj3P', True))
        dat_b.write_text('\n'.join(b_lines) + '\n', encoding='ascii')
        state_file = root / 'a' / 'b' / 'state.json'
        state_file.parent.mkdir(parents=True)
        state_file.write_text('{}', encoding='utf-8')

        class _St:
            STATE_FILE = str(state_file)

        class _Srv:
            st = _St()

        assert jp_compat.install_cow_gambit_ai_master(_Srv()) == 197
        a_lines = dat_a.read_text(encoding='ascii').splitlines()
        b_lines_after = dat_b.read_text(encoding='ascii').splitlines()
        assert len(a_lines) == 198
        assert len(b_lines_after) == 698
        b_ids = {str(jp_compat._cow_dat_decode_row(ln, 'yFr6Kj3P').get('8a6gAwN9'))
                 for ln in b_lines_after}
        for i in range(500):
            assert ('8%05d' % i) in b_ids
        assert '900011203' in b_ids and '900011317' in b_ids


def test_cow_gambit_ai_master_per_target_partial_failure_repairs():
    import jp_compat

    with tempfile.TemporaryDirectory() as td:
        root = Path(td)
        mst = root / 'res' / 'mst'
        mst_ko = root / 'ffbe' / 'mst_ko'
        mst.mkdir(parents=True)
        mst_ko.mkdir(parents=True)
        base = jp_compat._cow_dat_encrypt_row(
            {'8a6gAwN9': '1', 'w7VR6ypY': '1'}, 'yFr6Kj3P', True)
        dat_a = mst / 'Ver807_PCm9K3no.dat'
        dat_b = mst_ko / 'Ver807_PCm9K3no.dat'
        dat_a.write_text(base + '\n', encoding='ascii')
        b_lines = [base]
        for i in range(500):
            b_lines.append(jp_compat._cow_dat_encrypt_row(
                {'8a6gAwN9': '8%05d' % i, 'w7VR6ypY': '1'}, 'yFr6Kj3P', True))
        dat_b.write_text('\n'.join(b_lines) + '\n', encoding='ascii')
        state_file = root / 'a' / 'b' / 'state.json'
        state_file.parent.mkdir(parents=True)
        state_file.write_text('{}', encoding='utf-8')

        class _St:
            STATE_FILE = str(state_file)

        class _Srv:
            st = _St()

        import jp_korean as jk

        stamp = mst / '.cow_gambit_ai_stamp.json'
        orig_write = jk._write_dat_atomic
        failed_path = dat_b.resolve()

        def _flaky_write(target, data):
            if Path(target).resolve() == failed_path:
                raise OSError('injected write failure')
            return orig_write(target, data)

        jk._write_dat_atomic = _flaky_write
        try:
            assert jp_compat.install_cow_gambit_ai_master(_Srv()) == 197
        finally:
            jk._write_dat_atomic = orig_write
        assert not stamp.exists()
        assert len(dat_a.read_text(encoding='ascii').splitlines()) == 198
        assert len(dat_b.read_text(encoding='ascii').splitlines()) == 501

        assert jp_compat.install_cow_gambit_ai_master(_Srv()) == 197
        assert stamp.is_file()
        assert len(dat_a.read_text(encoding='ascii').splitlines()) == 198
        assert len(dat_b.read_text(encoding='ascii').splitlines()) == 698


def test_active_cow_gambit_ids_rejects_bool_float_and_none_season():
    old_state = getattr(ffbe_state.State, 'player', None)
    try:
        ffbe_state.State.player = _Player({
            'cow_tfa_gambit_ids': [9000],
            'cow_tfa_gambit_season': 12,
            'cow_tfa_gambit_area': '9506',
        })
        assert jbs._active_cow_gambit_ids(season=True, area_id='9506') == []
        assert jbs._active_cow_gambit_ids(season=12.9, area_id='9506') == []
        assert jbs._active_cow_gambit_ids(season=None, area_id='9506') == []
    finally:
        ffbe_state.State.player = old_state


def test_active_cow_gambit_ids_rejects_bool_float_whitespace_underscore():
    old_state = getattr(ffbe_state.State, 'player', None)
    try:
        ffbe_state.State.player = _Player({
            'cow_tfa_gambit_ids': [True, 9000.0, 1.9, ' 9000 ', '9_000', 1001],
            'cow_tfa_gambit_season': 12,
            'cow_tfa_gambit_area': '9506',
        })
        assert jbs._active_cow_gambit_ids(season=12, area_id='9506') == [1001]
    finally:
        ffbe_state.State.player = old_state


def test_cow_gambit_season_mismatch_rejects_float_bool_and_whitespace():
    assert jbs._cow_gambit_season_mismatch(9000, 12.9) is True
    assert jbs._cow_gambit_season_mismatch(9000, 12.0) is True
    assert jbs._cow_gambit_season_mismatch(9000, True) is True
    assert jbs._cow_gambit_season_mismatch(9000, ' 12 ') is True
    assert jbs._cow_gambit_season_mismatch(9000, 12) is False


def test_valid_cow_gambit_ids_strict_season_level_dedupe_cap_and_points():
    # Other-season id rejected; same-family multiple picks allowed (no fake exclusivity).
    assert cu._valid_cow_gambit_ids(1, '9000') == []
    assert cu._valid_cow_gambit_ids(12, '1012,1013', level=99) == [1012, 1013]
    # High-tier-only gambits rejected at Lv.10 (tier 1); unlocked by tier.
    assert cu._valid_cow_gambit_ids(1, '1001', level=10) == []
    assert cu._valid_cow_gambit_ids(1, '1001,2000', level=10) == []
    assert cu._valid_cow_gambit_ids(1, '1001,2000', level=50) == [2000]
    assert cu._valid_cow_gambit_ids(1, '1001,2000', level=80) == [1001, 2000]
    # Order-preserving dedupe and point budget filtering.
    assert cu._valid_cow_gambit_ids(1, '1001,1001,1003', level=99) == [1001, 1003]
    assert cu._valid_cow_gambit_ids(1, '1001,1003,2000', level=99, max_points=2) == [1001]
    # 16-selection cap under a synthetic oversized event table.
    old_cache = cu._GAMBIT_CACHE
    try:
        mst = {str(2000 + i): {'Yc8Mm6y7': '1'} for i in range(20)}
        evt = {'7100000': [{'d4d924eb': '1', 'i1kVPwjL': ','.join(str(2000 + i) for i in range(20))}]}
        cu._GAMBIT_CACHE = {'mst': mst, 'evt': evt, 'names': {}, 'explains': {}}
        got = cu._valid_cow_gambit_ids(1, ','.join(str(2000 + i) for i in range(20)))
        assert got == [2000 + i for i in range(16)]
    finally:
        cu._GAMBIT_CACHE = old_cache


def test_tfa_gambit_permyriads_fallback_drop_fixed_and_explicit_dedupe():
    p = _Player({'cow_tfa_gambit_bonus': {'1': 50}})
    # Fallback applies pct only to score; drop stays 1000 (all eda4d200 are 0).
    assert cu._tfa_gambit_permyriads(p, 1, []) == (1500, 1000)
    # Duplicate explicit ids are counted once.
    once = cu._tfa_gambit_permyriads(p, 1, ['1001'])
    dup = cu._tfa_gambit_permyriads(p, 1, ['1001', '1001'])
    assert once == dup == (1400, 1000)


def test_write_cow_gambit_sync_format_atomic_and_missing_dir_safe():
    old_state = cu._STATE_FILE
    old_replace = cu.os.replace
    try:
        with tempfile.TemporaryDirectory() as td:
            # Test environment without files/exvius/state: safely ignored.
            cu.set_state_file(os.path.join(td, 'campaign.json'))
            cu._write_cow_gambit_sync(12, 9506, [1001])
            assert not os.path.exists(os.path.join(td, 'cow_gambit_sync.txt'))

            state_dir = Path(td) / 'files' / 'exvius' / 'state'
            state_dir.mkdir(parents=True)
            cu.set_state_file(str(state_dir / 'campaign.json'))
            sync_path = Path(td) / 'files' / 'exvius' / 'cow_gambit_sync.txt'
            cu._write_cow_gambit_sync(12, 9506, [1001, 1003])
            assert sync_path.read_text(encoding='ascii') == 'season=12;area=9506;ids=1001,1003\n'
            assert not list(sync_path.parent.glob('cow_gambit_sync.txt.*.tmp'))

            # Empty selection writes ids= explicitly.
            cu._write_cow_gambit_sync(12, 9506, [])
            assert sync_path.read_text(encoding='ascii') == 'season=12;area=9506;ids=\n'

            # Failed replace keeps the previous file and leaves no .tmp behind.
            def _boom(src, dst):
                raise OSError('injected replace failure')
            cu.os.replace = _boom
            cu._write_cow_gambit_sync(12, 9506, [1001])
            assert sync_path.read_text(encoding='ascii') == 'season=12;area=9506;ids=\n'
            assert not list(sync_path.parent.glob('cow_gambit_sync.txt.*.tmp'))
    finally:
        cu.os.replace = old_replace
        cu._STATE_FILE = old_state


def test_apply_cow_gambit_ai_rejects_zero_padded_zero():
    guard = {'bV34YIJQ': [{'8a6gAwN9': '5', 'A5x02C6a': '5'}], 'Wp39QX52': []}
    jbs._apply_cow_gambit_ai(guard, ['00'], season=12)
    assert guard['bV34YIJQ'][0]['8a6gAwN9'] == '5'
    assert guard['bV34YIJQ'][0]['A5x02C6a'] == '5'


def test_cow_gambit_effect160_field_effects_all_defined():
    ai_doc = jbs._load_cow_gambit_ai()
    fe_rows = ai_doc.get('field_effect_rows') or {}
    assert set(fe_rows) == {'900000008', '900000009', '900000010'}
    active = set(fe_rows)
    for name in ('F_FIELD_EFFECT_MST.ndjson', 'F_FIELD_EFFECT_MST.ndjson.global'):
        p = JP_MST / name
        if p.is_file():
            with open(p, encoding='utf-8') as fh:
                for line in fh:
                    if line.strip():
                        rid = str(json.loads(line).get('Kj4V1iGe') or '')
                        if rid:
                            active.add(rid)
    targets = {
        str(v.get('Ha9G5sCS') or '')
        for v in ai_doc['skill_rows'].values()
        if str(v.get('2kq0BpnD')) == '160'
    }
    assert targets == {'900000008', '900000009', '900000010', '900000018'}
    missing = sorted(t for t in targets if t not in active)
    assert missing == [], f'undefined effect160 field effect ids: {missing}'


def test_cow_gambit_field_effect_master_runtime_injection_crlf_and_stamp():
    import jp_compat

    with tempfile.TemporaryDirectory() as td:
        root = Path(td)
        mst = root / 'res' / 'mst'
        mst.mkdir(parents=True)
        dat = mst / 'Ver363_sd1a2bPL.dat'
        line = jp_compat._cow_dat_encrypt_row(
            {'Kj4V1iGe': '1', '2kq0BpnD': '1'}, 'GP2Y87Xt', True)
        dat.write_bytes((line + '\r\n').encode('ascii'))
        state_file = root / 'a' / 'b' / 'state.json'
        state_file.parent.mkdir(parents=True)
        state_file.write_text('{}', encoding='utf-8')

        class _St:
            STATE_FILE = str(state_file)

        class _Srv:
            st = _St()

        assert jp_compat.install_cow_gambit_ai_master(_Srv()) == 3
        raw = dat.read_bytes()
        assert raw.endswith(b'\r\n')
        assert b'\n' not in raw.replace(b'\r\n', b'')
        assert len(raw.splitlines()) == 4
        ids = {str(jp_compat._cow_dat_decode_row(ln, 'GP2Y87Xt').get('Kj4V1iGe'))
               for ln in raw.decode('ascii').splitlines()}
        assert ids == {'1', '900000008', '900000009', '900000010'}
        assert (mst / '.cow_gambit_ai_stamp.json').is_file()

        calls = []
        orig_decrypt = jp_compat._cow_dat_decrypt_layer

        def _counting(ln, key):
            calls.append(1)
            return orig_decrypt(ln, key)

        jp_compat._cow_dat_decrypt_layer = _counting
        try:
            assert jp_compat.install_cow_gambit_ai_master(_Srv()) == 0
            assert calls == [], 'stamp fast-path must skip decryption/scan'
        finally:
            jp_compat._cow_dat_decrypt_layer = orig_decrypt


def test_cow_gambit_sync_area_matches_c_rule_for_all_175_missions():
    rewards = json.loads(
        (ROOT / 'build/engine_overlay/gl_cow_rewards.json').read_text(encoding='utf-8'))
    missions = rewards['mission_to_cow']
    seasons = rewards['seasons']
    assert len(missions) == 175

    def c_cur_area(mid: int) -> int:
        if 98000018 <= mid <= 98000022:
            return 9530
        if mid // 10000 == 7101:
            return 9531
        return mid // 10000

    old_state = cu._STATE_FILE
    try:
        with tempfile.TemporaryDirectory() as td:
            state_dir = Path(td) / 'files' / 'exvius' / 'state'
            state_dir.mkdir(parents=True)
            cu.set_state_file(str(state_dir / 'campaign.json'))
            sync_path = Path(td) / 'files' / 'exvius' / 'cow_gambit_sync.txt'
            matched = 0
            for mid, row in missions.items():
                area = str(row['served_area_id'])
                expected = c_cur_area(int(mid))
                assert int(area) == expected, (mid, area, expected)
                season = int(seasons[area]['cow_season'])
                cu._write_cow_gambit_sync(season, area, [])
                line = sync_path.read_text(encoding='ascii').strip()
                parts = dict(tok.split('=', 1) for tok in line.split(';'))
                assert int(parts['area']) == expected, (mid, line, expected)
                assert int(parts['season']) == season, (mid, line, season)
                matched += 1
            assert matched == 175
    finally:
        cu._STATE_FILE = old_state


def test_valid_cow_gambit_ids_non_numeric_level_returns_empty():
    assert cu._valid_cow_gambit_ids(1, '1001', level='abc') == []
    assert cu._valid_cow_gambit_ids(1, '1001', level=object()) == []


def test_stash_gambit_bonus_clamps_to_500_pct_cap():
    p = _Player()
    cu._stash_gambit_bonus(p, 1, 10**9)
    assert p.data['cow_tfa_gambit_bonus']['1'] == 500
    cu._stash_gambit_bonus(p, 2, -999)
    assert p.data['cow_tfa_gambit_bonus']['2'] == 0
    cu._stash_gambit_bonus(p, 3, 123)
    assert p.data['cow_tfa_gambit_bonus']['3'] == 123
