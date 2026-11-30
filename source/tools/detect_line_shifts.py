"""스토리 대사 행 밀림(Alignment Shift) 정밀 탐지 스크립트.

사용법:
  python -I -X utf8 tools/detect_line_shifts.py

산출물:
  build/out/dialogue_audit/line_shift_suspects.md
"""
from __future__ import annotations

import re
import sys
from collections import defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'tools/vendor'))
sys.path.insert(0, str(ROOT / 'tools'))
sys.path.insert(0, str(ROOT / 'build'))

import apply_ko_story as S  # noqa: E402
import audit_dialogue_ko as A  # noqa: E402

ARCH = Path('D:/Downloads/ffbejpdata/ffbejpdata')
OUT_DIR = ROOT / 'build/out/dialogue_audit'
TAG_RE = re.compile(r'<[^>]+>')
SPACE_RE = re.compile(r'\s+')


def clean_jp(text: str) -> str:
    s = S.NAME_TAG.sub('', text)
    s = TAG_RE.sub('', s)
    return SPACE_RE.sub('', s)


def clean_ko(text: str) -> str:
    s = text.replace('[PAGE]', '')
    s = TAG_RE.sub('', s)
    return SPACE_RE.sub('', s)


def main():
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    tr = A.load_story_translations_all()

    total_checked = 0
    scene_anomalies = defaultdict(list)

    for path in sorted(ARCH.glob('*.cpk')):
        stem = path.stem.lower()
        if stem not in tr:
            continue
        rows = tr[stem]
        try:
            pkg, infos, _ = A.load_cpk_safe(path)
        except Exception:
            continue

        for info in infos:
            if not info.filename.endswith('_event_text.txt'):
                continue
            lines, _, _ = S.split_rows(pkg.file_bytes(info.toc_index))
            for line in lines:
                rid, sep, body = line.partition(',')
                if not sep:
                    continue
                rid_s = rid.strip()
                r = rows.get(rid_s)
                if not r:
                    continue
                total_checked += 1
                jp_raw = TAG_RE.sub('', S.NAME_TAG.sub('', body)).strip()
                ko_raw = r.get('message', '').strip()
                jp_c = clean_jp(body)
                ko_c = clean_ko(ko_raw)
                jl, kl = len(jp_c), len(ko_c)
                if jl == 0 or kl == 0:
                    continue
                ratio = kl / jl
                if (ratio >= 2.8 and (kl - jl) >= 25) or (ratio <= 0.35 and jl >= 25):
                    scene_anomalies[stem].append({
                        'ffbe_id': rid_s,
                        'source': r['source'],
                        'jl': jl,
                        'kl': kl,
                        'ratio': ratio,
                        'jp': jp_raw,
                        'ko': ko_raw,
                    })

    # 장면별 2건 이상 이상 행이 있는 장면 우선 정렬
    multi_scenes = [(sc, items) for sc, items in scene_anomalies.items() if len(items) >= 2]
    multi_scenes.sort(key=lambda x: (-len(x[1]), x[0]))
    single_count = sum(1 for items in scene_anomalies.values() if len(items) == 1)

    lines = ['# 스토리 대사 행 밀림(Alignment Shift) 의심 장면 리포트\n']
    lines.append(f'- 검사 행 수: {total_checked:,}')
    lines.append(f'- 이상 행 기준: `(ko_len / jp_len >= 2.8 and diff >= 25)` 또는 `(ko_len / jp_len <= 0.35 and jp_len >= 25)` (태그·공백 제외)')
    lines.append(f'- 이상 행 2건 이상 장면: **{len(multi_scenes)}개** (이상 행 {sum(len(v) for _, v in multi_scenes)}건)')
    lines.append(f'- 이상 행 1건 장면: {single_count}개\n')

    lines.append('## 이상 행 2건 이상 장면 목록 (상위 40개)\n')
    lines.append('| 장면 ID | 출처 | 이상 행 수 | 대표 사례 (JP → KO) |')
    lines.append('|---|---|---:|---|')
    for sc, items in multi_scenes[:40]:
        it = items[0]
        jp_s = it['jp'].replace('\n', ' ')[:35]
        ko_s = it['ko'].replace('\n', ' ')[:35]
        lines.append(f"| `{sc}` | {it['source']} | {len(items)} | `{jp_s}` → `{ko_s}` |")

    lines.append('\n## 상위 15개 장면 상세 샘플 (장면당 최대 5건)\n')
    for sc, items in multi_scenes[:15]:
        lines.append(f'### `{sc}` ({items[0]["source"]}, 이상 {len(items)}건)')
        for it in items[:5]:
            jp_s = it['jp'].replace('\n', ' ')
            ko_s = it['ko'].replace('\n', ' ')
            lines.append(f"- `[{it['ffbe_id']}]` (JP {it['jl']}자 / KO {it['kl']}자, x{it['ratio']:.2f}) JP: `{jp_s}` → KO: `{ko_s}`")
        lines.append('')

    (OUT_DIR / 'line_shift_suspects.md').write_text('\n'.join(lines) + '\n', encoding='utf-8')
    print(f'checked={total_checked}, multi_scenes={len(multi_scenes)}, single_scenes={single_count}')


if __name__ == '__main__':
    main()
