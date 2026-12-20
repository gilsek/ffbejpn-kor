"""Verify CoW 52 challenge options and C UI Korean tables."""

import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
OVERLAY = ROOT / 'build/engine_overlay'
if str(OVERLAY) not in sys.path:
    sys.path.insert(0, str(OVERLAY))

import jp_cow_ui as cu  # noqa: E402

HAS_HANGUL = re.compile(r'[가-힣]')


def test_gambit_ko_bundle_and_runtime_tables():
    ko_path = OVERLAY / 'gl_cow_gambit_ko.json'
    assert ko_path.is_file()
    ko = json.loads(ko_path.read_text(encoding='utf-8'))
    assert len(ko['names']) == 52
    assert len(ko['explains']) == 52

    cu._GAMBIT_CACHE = None
    tbl = cu._gambit_tables()
    mst_ids = sorted(tbl['mst'].keys(), key=int)
    assert len(mst_ids) == 52
    for gid in mst_ids:
        name = tbl['names'].get(f'MST_GAMBIT_NAME_{gid}', '')
        exp = tbl['explains'].get(f'MST_GAMBIT_EXPLAIN_{gid}', '')
        assert HAS_HANGUL.search(name), (gid, name)
        assert HAS_HANGUL.search(exp), (gid, exp)
        assert '의지의 격돌' not in name and '의지의 격돌' not in exp
        assert '에셜론' not in name and '에셜론' not in exp


def test_cow_text_inc_all_ko_and_printf_safe():
    text = (ROOT / 'build/static_patch/src/jp_cow_text.inc').read_text(encoding='utf-8')
    rows = re.findall(r'\{"([^"]+)",\s*"([^"]*)",\s*"([^"]*)"\}', text)
    by_key = {k: (en, ko) for k, en, ko in rows}
    assert len(by_key) == 10
    assert 'TFA_NO_EXPERT_GAMBIT' in by_key
    for k, (en, ko) in by_key.items():
        assert ko and HAS_HANGUL.search(ko), (k, ko)
        assert '<param=' not in en and '<param=' not in ko, (k, en, ko)
    assert by_key['TFA_MAX_LEVEL'][0].count('%d') == 1
    assert by_key['TFA_MAX_LEVEL'][1].count('%d') == 1


def test_gambit_tables_ignores_malformed_ko_json(tmp_path, monkeypatch):
    bad_json = tmp_path / 'gl_cow_gambit_ko.json'
    bad_json.write_text('\ufeff[]', encoding='utf-8')
    real_join = cu.os.path.join

    def fake_join(*parts):
        if parts and parts[-1] == 'gl_cow_gambit_ko.json':
            return str(bad_json)
        return real_join(*parts)

    monkeypatch.setattr(cu.os.path, 'join', fake_join)
    cu._GAMBIT_CACHE = None
    tbl = cu._gambit_tables()
    assert len(tbl['mst']) == 52
    bad_json.write_text('\ufeff{"names": [], "explains": "bad"}', encoding='utf-8')
    cu._GAMBIT_CACHE = None
    tbl2 = cu._gambit_tables()
    assert len(tbl2['mst']) == 52
    cu._GAMBIT_CACHE = None
