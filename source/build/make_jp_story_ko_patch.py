"""Generate ``build/engine_overlay/jp_story_ko_patch.json.gz`` delta patch.

Compares baseline v0.1.0 ``res/flat/*.cpk`` scenes against the current Korean
story translations and records only the ``(stem, ffbe_id) -> message`` rows
whose formatted ``*_event_text.txt`` line differs from the v0.1.0 baseline.
"""

from __future__ import annotations

import gzip
import hashlib
import json
import sys
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'build'))
sys.path.insert(0, str(ROOT / 'build/engine_overlay'))
sys.path.insert(0, str(ROOT / 'tools/vendor'))

import apply_ko_story as aks  # noqa: E402
import jp_story_patch as jsp  # noqa: E402
from cricodecs import cpk  # noqa: E402

BASELINE_DIR = ROOT / 'build/out/release/v0.1.0'
OUT_PATH = ROOT / 'build/engine_overlay/jp_story_ko_patch.json.gz'


def _load_cpk_event_text(data: bytes) -> bytes | None:
    try:
        pkg = cpk.Cpk.load_bytes(data, encoding='cp932')
        infos = list(pkg.file_infos())
        _ = [i.full_path for i in infos]
    except RuntimeError:
        sanitized, _ = aks.sanitize_names(data)
        pkg = cpk.Cpk.load_bytes(sanitized, encoding='cp932')
        infos = list(pkg.file_infos())
    for info in infos:
        if info.filename.endswith('_event_text.txt'):
            return pkg.file_bytes(info.toc_index)
    return None


def main() -> int:
    tr = aks.load_translations()
    zips = sorted(BASELINE_DIR.glob('jpkr-data-*.zip'))
    if not zips:
        raise FileNotFoundError(f'No baseline zips in {BASELINE_DIR}')

    scenes: dict[str, dict[str, str]] = {}
    scanned = 0
    total_rows = 0

    for zpath in zips:
        with zipfile.ZipFile(zpath, 'r') as zf:
            for name in sorted(zf.namelist()):
                if not (name.startswith('res/flat/') and name.endswith('.cpk')):
                    continue
                stem = Path(name).stem
                tr_rows = tr.get(stem.lower())
                if not tr_rows:
                    continue
                scanned += 1
                raw_text = _load_cpk_event_text(zf.read(name))
                if raw_text is None:
                    continue
                lines, _nl, _bom = aks.split_rows(raw_text)
                changed: dict[str, str] = {}
                for line in lines:
                    rid, sep, body = line.partition(',')
                    if not sep:
                        continue
                    key = rid.strip()
                    r = tr_rows.get(key)
                    if r is None:
                        continue
                    m = aks.NAME_TAG.match(body)
                    prefix = m.group(1) if m else ''
                    page_matches = list(aks.PAGE_TAG_RE.finditer(body))
                    last_page_end = page_matches[-1].end() if page_matches else 0
                    t = aks.TAIL.search(body, last_page_end)
                    page_tags = [
                        (pm.group(1) or '') + '<page><br>'
                        for pm in page_matches
                    ] or ('<keywait><page><br>' if '<keywait><page>' in body.lower() else '<page><br>')
                    expected = (
                        rid + ',' + prefix
                        + jsp._ko_body(r['message'], page_tags)
                        + (t.group(1) if t else '')
                    )
                    if expected != line:
                        changed[key] = r['message']
                if changed:
                    scenes[stem] = changed
                    total_rows += len(changed)

    canonical = json.dumps(scenes, ensure_ascii=False, sort_keys=True).encode('utf-8')
    version = hashlib.sha256(canonical).hexdigest()[:12]
    payload = {'version': version, 'scenes': scenes}

    with gzip.open(OUT_PATH, 'wt', encoding='utf-8', compresslevel=9) as f:
        json.dump(payload, f, ensure_ascii=False, separators=(',', ':'))

    size_bytes = OUT_PATH.stat().st_size
    print(
        f'STORY_DELTA scanned={scanned} scenes={len(scenes)} rows={total_rows} '
        f'size={size_bytes}B ({size_bytes / 1024:.1f}KB) version={version}'
    )
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
