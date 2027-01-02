from __future__ import annotations

import hashlib
import json
from pathlib import Path
import subprocess
import sys

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'scripts'))
import release_provenance_check as mod  # noqa: E402


def _fixture_banner(bid: str) -> dict:
    return {'id': bid, 'name': f'배너 {bid}'}


def _sha(path: Path) -> str:
    return hashlib.sha256(path.read_bytes().replace(b'\r\n', b'\n')).hexdigest()


def _write_gacha(root: Path, ids: list[str] | None = None, *, attrs: str | None = None,
                 banner_count: object = None) -> tuple[Path, Path, Path]:
    ids = list(ids if ids is not None else ['99100001', '99100002'])
    authored = root / 'source' / 'build' / 'engine_overlay' / 'gacha_authored.json'
    authored.parent.mkdir(parents=True, exist_ok=True)
    authored.write_text(
        json.dumps({'banners': [_fixture_banner(bid) for bid in ids]}, ensure_ascii=False), encoding='utf-8',
    )
    docs = root / 'docs'
    html = docs / 'gacha-table.html'
    banners = docs / 'banners'
    banners.mkdir(parents=True, exist_ok=True)
    payload = {
        'banner_count': len(ids) if banner_count is None else banner_count,
        'banners': [_fixture_banner(bid) for bid in ids],
        'authored_sha256': _sha(authored),
    }
    script_attrs = attrs or 'id="gacha-data" type="application/json"'
    html.write_text(
        '<html><body>'
        f'<script {script_attrs}>{json.dumps(payload, ensure_ascii=False)}</script>'
        '</body></html>\n',
        encoding='utf-8',
    )
    (docs / 'gacha-skills.js').write_text('window.GACHA_SKILLS={};\n', encoding='utf-8')
    for bid in ids:
        (banners / f'{bid}.webp').write_bytes(b'RIFF-fixture-webp')
    return authored, html, banners


def _check(root: Path) -> list[str]:
    authored, html, banners = _write_gacha(root)
    return mod.check_gacha_page(
        root / 'source' / 'build' / 'engine_overlay' / 'gacha_authored.json', html, banners,
    )


def _rewrite_html(html: Path, ids: list[str] | None = None, *, count: object = None,
                  attrs: str = 'id="gacha-data" type="application/json"',
                  banners: list | None = None,
                  authored_sha256: object = 'auto',
                  authored_path: Path | None = None) -> None:
    if ids is None:
        ids = ['99100001', '99100002']
    if authored_sha256 == 'auto':
        if authored_path is None:
            authored_path = html.parent.parent / 'source' / 'build' / 'engine_overlay' / 'gacha_authored.json'
        authored_sha256 = _sha(authored_path) if authored_path.is_file() else None
    payload = {
        'banner_count': len(ids) if count is None else count,
        'banners': banners if banners is not None else [_fixture_banner(b) for b in ids],
    }
    if authored_sha256 is not None:
        payload['authored_sha256'] = authored_sha256
    html.write_text(
        f'<html><body><script {attrs}>{json.dumps(payload, ensure_ascii=False)}</script></body></html>',
        encoding='utf-8',
    )


def test_gacha_normal_match(tmp_path: Path):
    assert _check(tmp_path) == []


def test_gacha_script_attribute_order(tmp_path: Path):
    authored, html, banners = _write_gacha(tmp_path)
    _rewrite_html(html, ['99100001', '99100002'], attrs='type="application/json" data-x="1" id="gacha-data"')
    assert mod.check_gacha_page(authored, html, banners) == []


def test_gacha_html_missing_banner(tmp_path: Path):
    authored, html, banners = _write_gacha(tmp_path)
    _rewrite_html(html, ['99100001'])
    errs = mod.check_gacha_page(authored, html, banners)
    assert any('missing' in e and '99100002' in e for e in errs)


def test_gacha_html_stale_banner(tmp_path: Path):
    authored, html, banners = _write_gacha(tmp_path)
    _rewrite_html(html, ['99100001', '99100002', '99210014'])
    errs = mod.check_gacha_page(authored, html, banners)
    assert any('stale' in e and '99210014' in e for e in errs)


def test_gacha_html_banner_count_mismatch(tmp_path: Path):
    authored, html, banners = _write_gacha(tmp_path)
    _rewrite_html(html, ['99100001', '99100002'], count=1)
    errs = mod.check_gacha_page(authored, html, banners)
    assert any('banner_count' in e for e in errs)


def test_gacha_html_missing_script_block(tmp_path: Path):
    authored, html, banners = _write_gacha(tmp_path)
    html.write_text('<html><body>no data</body></html>', encoding='utf-8')
    errs = mod.check_gacha_page(authored, html, banners)
    assert any('gacha-data' in e for e in errs)


def test_gacha_html_file_missing(tmp_path: Path):
    authored, html, banners = _write_gacha(tmp_path)
    html.unlink()
    errs = mod.check_gacha_page(authored, html, banners)
    assert any('gacha-table.html not found' in e for e in errs)


def test_gacha_webp_missing(tmp_path: Path):
    authored, html, banners = _write_gacha(tmp_path)
    (banners / '99100002.webp').unlink()
    errs = mod.check_gacha_page(authored, html, banners)
    assert any('missing' in e and '99100002' in e for e in errs)


def test_gacha_webp_stale(tmp_path: Path):
    authored, html, banners = _write_gacha(tmp_path)
    (banners / '99210014.webp').write_bytes(b'RIFF-stale')
    errs = mod.check_gacha_page(authored, html, banners)
    assert any('stale' in e and '99210014' in e for e in errs)


def test_gacha_webp_zero_bytes(tmp_path: Path):
    authored, html, banners = _write_gacha(tmp_path)
    (banners / '99100001.webp').write_bytes(b'')
    errs = mod.check_gacha_page(authored, html, banners)
    assert any('0 bytes' in e and '99100001.webp' in e for e in errs)


def test_gacha_skills_js_missing(tmp_path: Path):
    authored, html, banners = _write_gacha(tmp_path)
    (html.parent / 'gacha-skills.js').unlink()
    errs = mod.check_gacha_page(authored, html, banners)
    assert any('gacha-skills.js not found' in e for e in errs)


def test_gacha_skills_js_empty(tmp_path: Path):
    authored, html, banners = _write_gacha(tmp_path)
    (html.parent / 'gacha-skills.js').write_bytes(b'')
    errs = mod.check_gacha_page(authored, html, banners)
    assert any('gacha-skills.js is empty' in e for e in errs)


def test_gacha_authored_empty_banners(tmp_path: Path):
    authored, html, banners = _write_gacha(tmp_path)
    authored.write_text(json.dumps({'banners': []}), encoding='utf-8')
    errs = mod.check_gacha_page(authored, html, banners)
    assert any('non-empty list' in e for e in errs)


def test_gacha_authored_duplicate_ids(tmp_path: Path):
    authored, html, banners = _write_gacha(tmp_path)
    authored.write_text(
        json.dumps({'banners': [{'id': '99100001'}, {'id': '99100001'}]}), encoding='utf-8',
    )
    errs = mod.check_gacha_page(authored, html, banners)
    assert any('duplicate banner ids' in e for e in errs)


def test_gacha_authored_sha256_crlf_lf_equivalent(tmp_path: Path):
    authored, html, banners = _write_gacha(tmp_path)
    raw = json.dumps(json.loads(authored.read_text(encoding='utf-8')), ensure_ascii=False, indent=2) + '\n'
    lf_sha = hashlib.sha256(raw.encode('utf-8')).hexdigest()
    authored.write_bytes(raw.replace('\n', '\r\n').encode('utf-8'))
    assert '\r\n' in authored.read_bytes().decode('utf-8')
    assert mod._sha256_file(authored) == lf_sha
    _rewrite_html(html, authored_sha256=lf_sha)
    assert mod.check_gacha_page(authored, html, banners) == []


def test_gacha_authored_sha256_mismatch(tmp_path: Path):
    authored, html, banners = _write_gacha(tmp_path)
    authored.write_text(
        json.dumps({'banners': [{'id': '99100001', 'name': '변경된 풀'},
                                {'id': '99100002', 'name': '배너 99100002'}]}, ensure_ascii=False),
        encoding='utf-8',
    )
    errs = mod.check_gacha_page(authored, html, banners)
    assert any('authored_sha256' in e for e in errs)


def test_gacha_authored_sha256_missing(tmp_path: Path):
    authored, html, banners = _write_gacha(tmp_path)
    _rewrite_html(html, authored_sha256=None)
    errs = mod.check_gacha_page(authored, html, banners)
    assert any('missing authored_sha256' in e for e in errs)


def test_gacha_skills_js_whitespace_only(tmp_path: Path):
    authored, html, banners = _write_gacha(tmp_path)
    (html.parent / 'gacha-skills.js').write_text('  \n\t\n', encoding='utf-8')
    errs = mod.check_gacha_page(authored, html, banners)
    assert any('gacha-skills.js is empty' in e for e in errs)


def test_gacha_skills_js_missing_prefix(tmp_path: Path):
    authored, html, banners = _write_gacha(tmp_path)
    (html.parent / 'gacha-skills.js').write_text('const x = 1;\n', encoding='utf-8')
    errs = mod.check_gacha_page(authored, html, banners)
    assert any('window.GACHA_SKILLS=' in e for e in errs)


def test_gacha_banner_count_bool_true(tmp_path: Path):
    authored, html, banners = _write_gacha(tmp_path)
    _rewrite_html(html, ['99100001'], count=True)
    errs = mod.check_gacha_page(authored, html, banners)
    assert any('banner_count' in e for e in errs)


def test_gacha_parent_id_unknown(tmp_path: Path):
    authored, html, banners = _write_gacha(tmp_path)
    _rewrite_html(html, banners=[
        {'id': '99100001', 'name': '배너 99100001', 'parent_id': '99999999'},
        {'id': '99100002', 'name': '배너 99100002'},
    ])
    errs = mod.check_gacha_page(authored, html, banners)
    assert any('parent_id' in e and '99999999' in e for e in errs)


def test_gacha_parent_id_self_reference(tmp_path: Path):
    authored, html, banners = _write_gacha(tmp_path)
    _rewrite_html(html, banners=[
        {'id': '99100001', 'name': '배너 99100001', 'parent_id': '99100001'},
        {'id': '99100002', 'name': '배너 99100002'},
    ])
    errs = mod.check_gacha_page(authored, html, banners)
    assert any('99100001' in e and 'self-reference' in e for e in errs)


def test_gacha_parent_id_non_tier1(tmp_path: Path):
    authored, html, banners = _write_gacha(tmp_path)
    _rewrite_html(html, banners=[
        {'id': '99100001', 'name': '배너 99100001', 'tier': 2},
        {'id': '99100002', 'name': '배너 99100002', 'parent_id': '99100001'},
    ])
    errs = mod.check_gacha_page(authored, html, banners)
    assert any('99100002' in e and 'non-tier1' in e for e in errs)


def test_gacha_html_name_mismatch(tmp_path: Path):
    authored, html, banners = _write_gacha(tmp_path)
    _rewrite_html(html, banners=[
        {'id': '99100001', 'name': '다른 이름'},
        {'id': '99100002', 'name': '배너 99100002'},
    ])
    errs = mod.check_gacha_page(authored, html, banners)
    assert any('name' in e and '99100001' in e for e in errs)


def test_gacha_banner_id_whitespace(tmp_path: Path):
    authored, html, banners = _write_gacha(tmp_path)
    _rewrite_html(html, ids=[' 99100001', '99100002'], banners=[
        {'id': ' 99100001', 'name': '배너 99100001'},
        {'id': '99100002', 'name': '배너 99100002'},
    ])
    errs = mod.check_gacha_page(authored, html, banners)
    assert any('whitespace' in e and '99100001' in e for e in errs)


def _git(cwd: Path, *args: str) -> None:
    r = subprocess.run(['git', '-C', str(cwd), *args], capture_output=True, text=True,
                       encoding='utf-8', errors='replace', timeout=60)
    if r.returncode != 0:
        raise RuntimeError(f'git {" ".join(args)} failed: {r.stderr}')


def _write_provenance_fixture(root: Path, *, name: str = '0.3.0', code: int = 300) -> None:
    latest, alt = mod._fixture_docs(code, name)
    (root / 'source' / 'build').mkdir(parents=True, exist_ok=True)
    (root / 'data').mkdir(parents=True, exist_ok=True)
    (root / 'source' / 'build' / 'jp_offline_build.py').write_text(
        f"RELEASE_VERSION_CODE, RELEASE_VERSION_NAME = {code}, '{name}'\n", encoding='utf-8',
    )
    (root / 'data' / 'latest.json').write_text(json.dumps(latest, ensure_ascii=False), encoding='utf-8')
    (root / 'data' / 'altstore-source.json').write_text(json.dumps(alt, ensure_ascii=False), encoding='utf-8')
    _write_gacha(root)
    _git(root, 'init', '-q')
    _git(root, 'config', 'user.email', 'test@example.com')
    _git(root, 'config', 'user.name', 'test')
    _git(root, 'add', '-A')
    _git(root, 'commit', '-q', '-m', 'release')
    _git(root, 'tag', f'v{name}')


def test_check_provenance_v030_integration_passes(tmp_path: Path):
    _write_provenance_fixture(tmp_path)
    assert mod.check_provenance(tmp_path, tag='v0.3.0') == []


def test_check_provenance_v030_detects_gacha_mismatch(tmp_path: Path):
    _write_provenance_fixture(tmp_path)
    (tmp_path / 'docs' / 'banners' / '99210014.webp').write_bytes(b'RIFF-stale')
    errs = mod.check_provenance(tmp_path, tag='v0.3.0')
    assert any('99210014' in e for e in errs)


def test_check_provenance_skip_gacha(tmp_path: Path):
    _write_provenance_fixture(tmp_path)
    (tmp_path / 'docs' / 'banners' / '99210014.webp').write_bytes(b'RIFF-stale')
    assert mod.check_provenance(tmp_path, tag='v0.3.0', skip_gacha=True) == []


def test_check_provenance_explicit_gacha_paths(tmp_path: Path):
    _write_provenance_fixture(tmp_path)
    authored, html, banners = _write_gacha(tmp_path / 'custom', ['99770001'])
    _rewrite_html(html, ['99100001'])
    errs = mod.check_provenance(
        tmp_path, tag='v0.3.0', gacha_authored=authored, gacha_html=html, gacha_banners_dir=banners,
    )
    assert any('99770001' in e and 'missing' in e for e in errs)
    assert any('99100001' in e and 'stale' in e for e in errs)


def test_check_provenance_missing_release_authored_no_fallback(tmp_path: Path):
    _write_provenance_fixture(tmp_path)
    (tmp_path / 'source' / 'build' / 'engine_overlay' / 'gacha_authored.json').unlink()
    errs = mod.check_provenance(tmp_path, tag='v0.3.0')
    assert any('gacha_authored.json not found' in e for e in errs)


def test_check_provenance_tag_commit_gacha_mismatch(tmp_path: Path):
    _write_provenance_fixture(tmp_path)
    authored = tmp_path / 'source' / 'build' / 'engine_overlay' / 'gacha_authored.json'
    data = json.loads(authored.read_text(encoding='utf-8'))
    data['banners'][0]['name'] = '태그 이후 변경'
    authored.write_text(json.dumps(data, ensure_ascii=False), encoding='utf-8')
    html = tmp_path / 'docs' / 'gacha-table.html'
    _rewrite_html(html, banners=data['banners'])
    errs = mod.check_provenance(tmp_path, tag='v0.3.0')
    assert any('gacha_authored.json mismatch' in e for e in errs)
