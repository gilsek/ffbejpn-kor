"""Register the CoW How-to-Play Korean PNGs (18 produced) on the ui_ko path.

Sources: translations/ui-ko/sprites/cow_howtoplay/global_tfa_tuto*.png
(committed inputs from make_cow_howtoplay_ko.py) and the EN originals in
build/out/cow_ref/res/root/ (for source_sha256; if absent, reuse the
source_sha256/source_size already in the committed manifest.json).

Full EN set is 18 pages (rows 90015-90018; see NEEDED_NAMES in
make_cow_howtoplay_ko.py), all authored. Deployment (pushing ui_ko to a
device) is a separate step, not done by this script.

Outputs:
  build/out/cow_howtoplay/ui_ko/<name>.png   copies to push to the device
  build/out/cow_howtoplay/ui_ko/index.txt    the 18 names (append to device index)
  build/out/cow_howtoplay/ui_ko/manifest_add.json
  translations/tutorial-ko/release/ui_ko/manifest.json  (18 entries merged, idempotent)

The swap itself is the existing jp_ui_override.c mechanism: criFsBinder_Find
on the EN name remembers its extract size, and the following decode of that
size is fed ui_ko/<name> instead (the Korean file's own byte length).
"""
import hashlib
import json
import struct
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
KO_DIR = ROOT / 'translations' / 'ui-ko' / 'sprites' / 'cow_howtoplay'
EN_DIR = ROOT / 'build' / 'out' / 'cow_ref' / 'res' / 'root'
OUT = ROOT / 'build' / 'out' / 'cow_howtoplay' / 'ui_ko'
MANIFEST = ROOT / 'translations' / 'tutorial-ko' / 'release' / 'ui_ko' / 'manifest.json'
# All 18 produced Korean mocks, in EN row order (90015-90018).
NAMES = tuple(
    ['global_tfa_tuto1000_%d.png' % n for n in range(1, 5)]
    + ['global_tfa_tuto2000_%d.png' % n for n in range(1, 3)]
    + ['global_tfa_tuto3000_%d.png' % n for n in range(1, 3)]
    + ['global_tfa_tuto4000_%d.png' % n for n in range(1, 7)]
    + ['global_tfa_tuto5000_%d.png' % n for n in range(1, 5)])


def sha(b):
    return hashlib.sha256(b).hexdigest()


def png_format(b):
    # IHDR color type: 3 = palette, 6 = RGBA, 2 = RGB, 0 = gray, 4 = gray+alpha
    ct = b[25]
    return {3: 'P256', 6: 'RGBA', 2: 'RGB', 0: 'GRAY', 4: 'GRAYA'}.get(ct, str(ct))


def main():
    OUT.mkdir(parents=True, exist_ok=True)
    manifest = json.loads(MANIFEST.read_text(encoding='utf-8'))
    added = {}
    for name in NAMES:
        ko_path = KO_DIR / name
        if not ko_path.is_file():
            raise SystemExit('How to Play 한국어 그림 입력 PNG 없음: %s (커밋되는 입력 경로 %s 확인. 재생성하려면 build/make_cow_howtoplay_ko.py 실행 - EN 원본 %s 전제)' % (ko_path, KO_DIR, EN_DIR))
        ko = ko_path.read_bytes()
        en_path = EN_DIR / name
        if en_path.is_file():
            en = en_path.read_bytes()
            source_sha256, source_size = sha(en), len(en)
        elif name in manifest and 'source_sha256' in manifest[name]:
            source_sha256, source_size = manifest[name]['source_sha256'], manifest[name]['source_size']
        else:
            raise SystemExit('EN 원본도 커밋 매니페스트 기록도 없음: %s' % en_path)
        assert struct.unpack('>II', ko[16:24]) == (640, 755), name
        (OUT / name).write_bytes(ko)
        entry = {
            'sha256': sha(ko),
            'size': len(ko),
            'format': png_format(ko),
            'psnr': None,
            'snap': False,
            'cpk': 'tfa_cow.cpk',
            'source_sha256': source_sha256,
            'source_size': source_size,
        }
        added[name] = entry
        manifest[name] = entry
        print('%s ko=%dB sha=%s en=%dB sha=%s' % (name, len(ko), entry['sha256'][:12], len(en), entry['source_sha256'][:12]))
    (OUT / 'index.txt').write_text(''.join(n + '\n' for n in NAMES), encoding='utf-8')
    (OUT / 'manifest_add.json').write_text(json.dumps(added, ensure_ascii=False, indent=1), encoding='utf-8')
    MANIFEST.write_text(json.dumps(manifest, ensure_ascii=False, indent=1), encoding='utf-8')
    print('wrote', OUT)
    print('manifest entries now', len(manifest))


if __name__ == '__main__':
    main()
