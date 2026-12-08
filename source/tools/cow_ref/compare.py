"""CoW 화면 비교 이미지: [영문판 실제 스샷 | 영문판 레이아웃 렌더 | 우리 실기기 캡처].
사용: python -I tools/cow_ref/compare.py [우리_캡처_폴더]   (캡처 파일명은 01_event_top.png 처럼 화면 번호와 같게)
출력: build/out/cow_ref/compare/<화면>.png"""
import sys
from pathlib import Path
from PIL import Image, ImageDraw, ImageFont

ROOT = Path(__file__).resolve().parents[2]
REF = ROOT / 'build/out/cow_ref'
SHOTS = Path('C:/Users/USER/.t3/userdata/attachments')
P = 'c8384569-cd69-45f4-8847-d1ba2c751091-'
# 사용자가 준 영문판 실제 스샷(2026-12-08) ↔ 화면 번호. 판독: haiku-worker
ORIG = {
    '01_event_top': '27ce089b-e023-4a2a-84cc-a31ec046be8b', '02_difficulty': '253e2fe4-9a41-4f2f-8ffb-8d17e21f7310',
    '03_level_drum': '207ec9b3-4ae5-46da-9c7d-a5d5a78523a1', '04_party': '4d8b79d5-3469-43d1-80ac-51f8687177d6',
    '05_morale_page': '6e97559a-5cff-4e82-b6df-f87c1cddea3a', '06_battle_moralebar': 'b8f3700b-548b-4872-afa3-d6763cdecbd0',
    '07_ngauge_sprites': 'c4ecae33-2534-4b2a-821f-41ab9c8effc2',
}
TITLES = {'01_event_top': '이벤트 탑', '02_difficulty': '난이도·Challenge Options', '03_level_drum': '레벨 드럼',
          '04_party': '파티 관리', '05_morale_page': '사기 게이지 페이지', '06_battle_moralebar': '전투 사기 바',
          '07_ngauge_sprites': '적 N게이지', '08_result_sprites': '전투 결과', '09_reward_pick': '보상 고르기',
          '10_ranking': '랭킹', '11_bonus_rewards': '보상표·보너스', '12_orb_sprites': '오브 회복'}
H = 1100

def font(n):
    for f in ('malgun.ttf', 'C:/Windows/Fonts/malgun.ttf'):
        try:
            return ImageFont.truetype(f, n)
        except OSError:
            pass
    return ImageFont.load_default()

def fit(im):
    s = min(H / im.height, 600 / im.width)
    return im.convert('RGB').resize((int(im.width * s), int(im.height * s)))

def main():
    ours = Path(sys.argv[1]) if len(sys.argv) > 1 else None
    out = REF / 'compare'; out.mkdir(exist_ok=True)
    f1, f2 = font(30), font(22)
    for render in sorted((REF / 'screens').glob('[0-9]*.png')):
        key = render.stem
        cols = []
        if key in ORIG:
            hit = next(SHOTS.glob(P + ORIG[key] + '.*'), None)
            cols.append(('영문판 실제 화면', Image.open(hit) if hit else None))
        else:
            cols.append(('영문판 실제 화면 (스샷 없음)', None))
        cols.append(('영문판 레이아웃 데이터 렌더', Image.open(render)))
        if ours:
            hit = next(iter(sorted(ours.glob(key + '.*'))), None)
            cols.append(('우리 구현', Image.open(hit) if hit else None))
        tiles = [(t, fit(im) if im else None) for t, im in cols]
        W = sum((im.width if im else 400) for _, im in tiles) + 20 * (len(tiles) + 1)
        c = Image.new('RGB', (W, H + 110), (28, 30, 36)); d = ImageDraw.Draw(c)
        d.text((20, 12), f'{key[:2]}  {TITLES.get(key, key)}', fill='white', font=f1)
        x = 20
        for t, im in tiles:
            d.text((x, 62), t, fill=(180, 200, 255), font=f2)
            if im:
                c.paste(im, (x, 100)); x += im.width + 20
            else:
                d.rectangle([x, 100, x + 400, 100 + H], outline=(90, 90, 90)); x += 420
        c.save(out / f'{key}.jpg', quality=85)
    print('->', out)

if __name__ == '__main__':
    main()
