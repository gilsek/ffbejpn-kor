from __future__ import annotations

import hashlib
import json
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent))
import make_jp_gacha_page as m  # noqa: E402


def test_load_jp_valid_unit_ids(tmp_path):
    p = tmp_path / 'F_UNIT_MST.ndjson'
    p.write_text(
        json.dumps({'3HriTp6B': '1001', 'G4L0YIB2': 'A'}) + '\n\n' +
        json.dumps({'3HriTp6B': '1002', 'G4L0YIB2': 'B'}) + '\n',
        encoding='utf-8',
    )
    assert m._load_jp_valid_unit_ids(p) == {'1001', '1002'}

    with pytest.raises(RuntimeError):
        m._load_jp_valid_unit_ids(tmp_path / 'missing.ndjson')

    empty = tmp_path / 'empty.ndjson'
    empty.write_text('\n', encoding='utf-8')
    with pytest.raises(RuntimeError):
        m._load_jp_valid_unit_ids(empty)


def test_cost_label_friend_point():
    b = {'cost': {'kind': 'friend_point', 'amount': 500}, 'draws': 1}
    assert m._cost_label(b) == '우정 포인트 500 (1회)'
    b2 = {'cost': {'kind': 'friend_pt', 'amount': 1000}, 'draws': 10}
    assert m._cost_label(b2) == '우정 포인트 1,000 (10회)'


def test_tier_pcts_normalized():
    pool = [
        {'rarity': 7, 'rate': 0.1},
        {'rarity': 5, 'rate': 0.2},
        {'rarity': 3, 'rate': 0.2},
    ]
    tiers = m._tier_pcts(pool)
    assert tiers == {'nv': 20.0, 'r5': 40.0, 'r34': 40.0}
    assert abs(sum(tiers.values()) - 100.0) < 1e-9


def _fake_unit_meta(uid, rarity):
    return {
        'ko_mst': '', 'jp': f'JP{uid}', 'rarity': rarity, 'nv': 0, 'shift_id': '0',
        'max_lv': 120, 'stats': [0, 0, 0, 0, 0, 0], 'pots': [[0, 0]] * 6,
        'tmr': '', 'stmr': '', 'series': '', 'roles': [], 'lb_id': '', 'ls_id': '',
        'equips': [], 'elem_res': [], 'ailm_res': [], 'magic_lv': [], 'cats': [],
        'gender': 0, 'tribe': 0,
    }


def test_build_payload_filters_and_tier_fields(tmp_path, monkeypatch):
    doc = {
        'banners': [
            {
                'id': 'P1', 'name': '부모 배너', 'tab_group': 'ffbe',
                'cost': {'kind': 'friend_point', 'amount': 500}, 'draws': 1,
                'tier': 1, 'has_children': True, 'special_slot': True,
                'description': '테스트 설명', 'ticket_group_id': 10020,
                'pool': [
                    {'unit_id': '1001', 'rarity': 7, 'rate': 0.3},
                    {'unit_id': '1002', 'rarity': 5, 'rate': 0.2},
                    {'unit_id': '9999', 'rarity': 7, 'rate': 5.0},
                ],
                'banner_pool': [{'unit_id': '1001'}, {'unit_id': '9999'}],
            },
            {
                'id': 'C1', 'name': '자식 배너', 'tab_group': 'ffbe',
                'cost': {'kind': 'lapis', 'amount': 50}, 'draws': 1,
                'parent_id': 'P1',
                'pool': [{'unit_id': '1001', 'rarity': 7, 'rate': 1.0}],
                'banner_pool': [{'unit_id': '1001'}],
            },
        ]
    }
    gacha = tmp_path / 'gacha.json'
    gacha.write_text(json.dumps(doc, ensure_ascii=False), encoding='utf-8')
    names = tmp_path / 'names.json'
    names.write_text(json.dumps({'1001': '유닛1', '1002': '유닛2', '9999': '불량'}, ensure_ascii=False), encoding='utf-8')

    meta = {'1001': _fake_unit_meta('1001', 7), '1002': _fake_unit_meta('1002', 5)}
    monkeypatch.setattr(m, 'GACHA_PATH', gacha)
    monkeypatch.setattr(m, 'KO_NAMES_PATH', names)
    monkeypatch.setattr(m, '_load_jp_valid_unit_ids', lambda path=None: {'1001', '1002'})
    monkeypatch.setattr(m, '_load_unit_meta', lambda: (meta, {}, {}))
    monkeypatch.setattr(m, '_load_nv_shifts', lambda: {})
    monkeypatch.setattr(m, '_load_unit_class_up', lambda: {})
    monkeypatch.setattr(m, '_load_ko_table_map', lambda tables: {})
    monkeypatch.setattr(m, '_season_art_dirs', lambda: [])
    monkeypatch.setattr(m, '_build_rewards', lambda keys, ko: {})
    monkeypatch.setattr(m, '_load_limit_bursts', lambda ids, ko: {})
    monkeypatch.setattr(m, '_load_leader_skills', lambda ids, ko: {})
    monkeypatch.setattr(m, '_load_vision_cards', lambda uids, ko: ({}, {}))
    monkeypatch.setattr(m, 'build_skills_payload', lambda series, ko: {'ab': {}, 'mg': {}, 'us': {}})
    monkeypatch.setattr(m, '_load_subcats', lambda: {})
    monkeypatch.setattr(m, '_scan_local_motions', lambda uids, d: ([], []))

    payload, _skills = m.build_payload(motions_dir=None)
    assert payload['banner_count'] == 2
    assert set(payload['units'].keys()) == {'1001', '1002'}
    assert '9999' not in payload['units']

    parent, child = payload['banners']
    assert parent['id'] == 'P1'
    assert parent['tier'] == 1
    assert parent['parent_id'] is None
    assert parent['has_children'] is True
    assert parent['special_slot'] is True
    assert parent['description'] == '테스트 설명'
    assert parent['ticket_group_id'] == 10020
    assert parent['cost'] == '우정 포인트 500 (1회)'
    assert [e[0] for e in parent['native']] == ['1001']
    assert [e[0] for e in parent['filler']] == ['1002']
    total_pct = sum(e[2] for e in parent['native'] + parent['filler'])
    assert abs(total_pct - 100.0) < 1e-6
    assert parent['native'][0][2] == 60.0
    assert parent['filler'][0][2] == 40.0
    assert parent['tiers'] == {'nv': 60.0, 'r5': 40.0}

    assert child['id'] == 'C1'
    assert child['tier'] == 2
    assert child['parent_id'] == 'P1'
    assert child['has_children'] is False
    assert child['special_slot'] is False
    assert child['description'] == ''
    assert child['ticket_group_id'] is None


def _patch_payload_deps(monkeypatch, tmp_path, doc, valid_ids):
    valid_ids = set(valid_ids)
    gacha = tmp_path / 'gacha.json'
    gacha.write_text(json.dumps(doc, ensure_ascii=False), encoding='utf-8')
    names = tmp_path / 'names.json'
    names.write_text('{}', encoding='utf-8')
    meta = {uid: _fake_unit_meta(uid, 5) for uid in valid_ids}
    monkeypatch.setattr(m, 'GACHA_PATH', gacha)
    monkeypatch.setattr(m, 'KO_NAMES_PATH', names)
    monkeypatch.setattr(m, '_load_jp_valid_unit_ids', lambda path=None: set(valid_ids))
    monkeypatch.setattr(m, '_load_unit_meta', lambda: (meta, {}, {}))
    monkeypatch.setattr(m, '_load_nv_shifts', lambda: {})
    monkeypatch.setattr(m, '_load_unit_class_up', lambda: {})
    monkeypatch.setattr(m, '_load_ko_table_map', lambda tables: {})
    monkeypatch.setattr(m, '_season_art_dirs', lambda: [])
    monkeypatch.setattr(m, '_build_rewards', lambda keys, ko: {})
    monkeypatch.setattr(m, '_load_limit_bursts', lambda ids, ko: {})
    monkeypatch.setattr(m, '_load_leader_skills', lambda ids, ko: {})
    monkeypatch.setattr(m, '_load_vision_cards', lambda uids, ko: ({}, {}))
    monkeypatch.setattr(m, 'build_skills_payload', lambda series, ko: {'ab': {}, 'mg': {}, 'us': {}})
    monkeypatch.setattr(m, '_load_subcats', lambda: {})
    monkeypatch.setattr(m, '_scan_local_motions', lambda uids, d: ([], []))
    return gacha


def test_build_payload_rate_none_ticket_bool_and_authored_sha256(tmp_path, monkeypatch):
    doc = {
        'banners': [{
            'id': 'B1', 'name': '경계 배너', 'tab_group': 'ffbe',
            'cost': {'kind': 'lapis', 'amount': 50}, 'draws': 1,
            'ticket_group_id': True,
            'pool': [
                {'unit_id': '1001', 'rarity': 7, 'rate': None},
                {'unit_id': '1002', 'rarity': 5, 'rate': 0.5},
            ],
            'banner_pool': [{'unit_id': '1001'}, {'unit_id': '1002'}],
        }]
    }
    gacha = _patch_payload_deps(monkeypatch, tmp_path, doc, {'1001', '1002'})
    payload, _skills = m.build_payload(motions_dir=None)
    b = payload['banners'][0]
    assert b['ticket_group_id'] is None
    assert b['tiers'] == {'r5': 100.0}
    assert payload['authored_sha256'] == hashlib.sha256(
        gacha.read_bytes().replace(b'\r\n', b'\n')
    ).hexdigest()


def test_build_payload_authored_sha256_lf_crlf_equivalent(tmp_path, monkeypatch):
    doc = {
        'banners': [{
            'id': 'B1', 'name': 'CRLF 배너', 'tab_group': 'ffbe',
            'cost': {'kind': 'lapis', 'amount': 50}, 'draws': 1,
            'pool': [{'unit_id': '1001', 'rarity': 7, 'rate': 1.0}],
        }]
    }
    gacha = _patch_payload_deps(monkeypatch, tmp_path, doc, {'1001'})
    crlf_doc = json.dumps(doc, ensure_ascii=False, indent=2).replace('\n', '\r\n')
    gacha.write_bytes(crlf_doc.encode('utf-8'))
    payload_crlf, _skills = m.build_payload(motions_dir=None)
    gacha.write_bytes(crlf_doc.replace('\r\n', '\n').encode('utf-8'))
    payload_lf, _skills = m.build_payload(motions_dir=None)
    expected = hashlib.sha256(crlf_doc.replace('\r\n', '\n').encode('utf-8')).hexdigest()
    assert payload_crlf['authored_sha256'] == expected
    assert payload_lf['authored_sha256'] == expected
    assert payload_crlf['authored_sha256'] == payload_lf['authored_sha256']


def test_build_payload_empty_after_jp_filter_raises(tmp_path, monkeypatch):
    doc = {
        'banners': [{
            'id': 'B1', 'name': '전멸 배너', 'tab_group': 'ffbe',
            'cost': {'kind': 'lapis', 'amount': 50}, 'draws': 1,
            'pool': [{'unit_id': '9999', 'rarity': 7, 'rate': 1.0}],
        }]
    }
    _patch_payload_deps(monkeypatch, tmp_path, doc, {'1001'})
    with pytest.raises(RuntimeError):
        m.build_payload(motions_dir=None)


def test_build_payload_nonpositive_rate_sum_raises(tmp_path, monkeypatch):
    doc = {
        'banners': [{
            'id': 'B1', 'name': '0 rate 배너', 'tab_group': 'ffbe',
            'cost': {'kind': 'lapis', 'amount': 50}, 'draws': 1,
            'pool': [{'unit_id': '1001', 'rarity': 7, 'rate': None}],
        }]
    }
    _patch_payload_deps(monkeypatch, tmp_path, doc, {'1001'})
    with pytest.raises(RuntimeError):
        m.build_payload(motions_dir=None)


def test_tier_pcts_zero_or_negative_total_and_none_rate():
    pool = [{'rarity': 7, 'rate': None}, {'rarity': 5, 'rate': 0.25}]
    assert m._tier_pcts(pool) == {'r5': 100.0}
    assert m._tier_pcts([{'rarity': 7, 'rate': 0.5}], total=0) == {'nv': 100.0}
    assert m._tier_pcts([{'rarity': 7, 'rate': 0.5}], total=-1) == {'nv': 100.0}
    assert m._tier_pcts([{'rarity': 3, 'rate': None}], total=1.0) == {}


def _write_test_png(path):
    from PIL import Image
    path.parent.mkdir(parents=True, exist_ok=True)
    Image.new('RGB', (8, 8), (10, 20, 30)).save(path, format='PNG')


def test_export_banner_webps_no_art_dirs_raises_keeps_stale(tmp_path, monkeypatch):
    banners_dir = tmp_path / 'banners'
    banners_dir.mkdir()
    (banners_dir / 'KEEP.webp').write_bytes(b'keep')
    (banners_dir / '99210014.webp').write_bytes(b'stale')
    monkeypatch.setattr(m, '_season_art_dirs', lambda: [])
    with pytest.raises(RuntimeError, match='no season art directories'):
        m._export_banner_webps([{'id': 'KEEP', 'img': 'banners/KEEP.webp'}], tmp_path)
    assert (banners_dir / 'KEEP.webp').read_bytes() == b'keep'
    assert (banners_dir / '99210014.webp').read_bytes() == b'stale'


def test_export_banner_webps_no_banners_returns_zero(tmp_path, monkeypatch):
    monkeypatch.setattr(m, '_season_art_dirs', lambda: [])
    assert m._export_banner_webps([], tmp_path) == 0
    assert not (tmp_path / 'banners').exists()


def test_export_banner_webps_later_missing_art_atomic_unchanged(tmp_path, monkeypatch):
    art_dir = tmp_path / 'art'
    _write_test_png(art_dir / 'OK_detail.png')
    banners_dir = tmp_path / 'banners'
    banners_dir.mkdir()
    (banners_dir / 'OK.webp').write_bytes(b'keep-ok')
    (banners_dir / '99210014.webp').write_bytes(b'stale')
    monkeypatch.setattr(m, '_season_art_dirs', lambda: [art_dir])
    with pytest.raises(RuntimeError, match='missing season art'):
        m._export_banner_webps(
            [
                {'id': 'OK', 'img': 'banners/OK.webp'},
                {'id': 'LATE_MISSING', 'img': 'banners/LATE_MISSING.webp'},
            ],
            tmp_path,
        )
    assert (banners_dir / 'OK.webp').read_bytes() == b'keep-ok'
    assert (banners_dir / '99210014.webp').read_bytes() == b'stale'
    assert not (banners_dir / 'LATE_MISSING.webp').exists()


def test_export_banner_webps_with_art_dirs_removes_stale(tmp_path, monkeypatch):
    art_dir = tmp_path / 'art'
    _write_test_png(art_dir / 'KEEP_detail.png')
    banners_dir = tmp_path / 'banners'
    banners_dir.mkdir()
    (banners_dir / 'KEEP.webp').write_bytes(b'keep')
    (banners_dir / '99210014.webp').write_bytes(b'stale')
    monkeypatch.setattr(m, '_season_art_dirs', lambda: [art_dir])
    assert m._export_banner_webps([{'id': 'KEEP', 'img': 'banners/KEEP.webp'}], tmp_path) == 1
    assert (banners_dir / 'KEEP.webp').is_file()
    assert not (banners_dir / '99210014.webp').exists()


def test_export_banner_webps_zero_byte_cache_not_skipped(tmp_path, monkeypatch):
    import os
    from PIL import Image
    art_dir = tmp_path / 'art'
    _write_test_png(art_dir / 'KEEP_detail.png')
    banners_dir = tmp_path / 'banners'
    banners_dir.mkdir()
    dst = banners_dir / 'KEEP.webp'
    dst.write_bytes(b'')
    src_mtime = (art_dir / 'KEEP_detail.png').stat().st_mtime
    os.utime(dst, (src_mtime + 100, src_mtime + 100))
    monkeypatch.setattr(m, '_season_art_dirs', lambda: [art_dir])
    assert m._export_banner_webps([{'id': 'KEEP', 'img': 'banners/KEEP.webp'}], tmp_path) == 1
    assert dst.stat().st_size > 0
    with Image.open(dst) as im:
        assert im.format == 'WEBP'


def test_export_banner_webps_missing_art_raises(tmp_path, monkeypatch):
    art_dir = tmp_path / 'art'
    art_dir.mkdir()
    monkeypatch.setattr(m, '_season_art_dirs', lambda: [art_dir])
    with pytest.raises(RuntimeError):
        m._export_banner_webps([{'id': 'MISSING', 'img': ''}], tmp_path)
    with pytest.raises(RuntimeError):
        m._export_banner_webps([{'id': 'MISSING', 'img': 'banners/MISSING.webp'}], tmp_path)


def test_serialize_skills_js_deterministic():
    a = {'us': {'s2': [[0, 'b']], 's1': [[0, 'a']]}, 'ab': {'2': ['x'], '1': ['y']}, 'mg': {}}
    b = {'mg': {}, 'ab': {'1': ['y'], '2': ['x']}, 'us': {'s1': [[0, 'a']], 's2': [[0, 'b']]}}
    ja = m._serialize_skills_js(a)
    jb = m._serialize_skills_js(b)
    assert ja == jb
    assert ja.startswith('window.GACHA_SKILLS={')
    # keys sorted inside serialized JSON
    inner = ja[len('window.GACHA_SKILLS='):ja.index(';window.__onSkillsLoaded')]
    parsed = json.loads(inner)
    assert list(parsed.keys()) == ['ab', 'mg', 'us']
    assert list(parsed['ab'].keys()) == ['1', '2']
