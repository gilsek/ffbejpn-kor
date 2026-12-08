"""영문판 CoW 레이아웃 CSV를 영문판 스프라이트로 그려 화면별 PNG를 만든다(동적 요소는 코드 배치라 빠짐).
출력: build/out/cow_ref/screens/<번호>_<이름>.png (640 폭 기준)."""
import csv, plistlib, re
from pathlib import Path
from PIL import Image, ImageDraw, ImageFont

ROOT = Path(__file__).resolve().parents[2]
REF = ROOT / 'build/out/cow_ref'
LAY = REF / 'res/layout/tfa'
OUT = REF / 'screens'

def nums(s):
    return [int(float(x)) for x in re.findall(r'-?\d+(?:\.\d+)?', s)]

SPR = {}
def load_atlas(plist):
    png = plist.with_suffix('.png')
    if not png.exists():
        return
    sheet = Image.open(png).convert('RGBA')
    for name, f in plistlib.load(open(plist, 'rb'))['frames'].items():
        rect = f.get('frame') or f.get('textureRect')
        rot = f.get('rotated', f.get('textureRotated', False))
        x, y, w, h = nums(rect)
        box = (x, y, x + h, y + w) if rot else (x, y, x + w, y + h)
        im = sheet.crop(box)
        SPR.setdefault(name, im.transpose(Image.ROTATE_90) if rot else im)

for pl in sorted((REF / 'res/image/ui/tfa').glob('*.plist')) + sorted((REF / 'ui/atlas').glob('*.plist')):
    load_atlas(pl)
for png in (REF / 'ui/loose').glob('*.png'):
    SPR.setdefault(png.name, Image.open(png).convert('RGBA'))

def rows(name):
    p = LAY / f'layout_{name}.csv'
    out = []
    for r in csv.reader(open(p, encoding='utf8', errors='replace')):
        if len(r) >= 6 and r[0].lstrip('-').isdigit():
            out.append((int(r[0]), int(r[1]), int(r[2]), int(r[3]), int(r[4] or 0), r[5], (r[6] if len(r) > 6 else '').strip()))
    return out

try:
    FONT = ImageFont.truetype('arial.ttf', 13)
except OSError:
    FONT = ImageFont.load_default()

def draw(canvas, name, ox=0, oy=0, subs=None, missing=None):
    d = ImageDraw.Draw(canvas)
    # 어두운 배경 판은 코드에서 맨 뒤 z로 깔린다
    for x, y, w, h, fs, key, spr in sorted(rows(name), key=lambda r: 'bg_dark' not in r[5]):
        X, Y = ox + x, oy + y
        if spr:
            im = SPR.get(spr)
            if im is None:
                missing.add(spr)
                d.rectangle([X, Y, X + max(w, 1), Y + max(h, 1)], outline=(255, 0, 255, 255))
            elif w > 0 and h > 0:
                canvas.alpha_composite(im.resize((w, h)) if im.size != (w, h) else im, (X, Y))
        elif fs:
            d.rectangle([X, Y, X + w, Y + h], outline=(90, 200, 255, 160))
            d.text((X + 2, Y), key.replace('tfa_', '')[:max(4, w // 7)], fill=(150, 220, 255, 255), font=FONT)
        if subs and key in subs:
            draw(canvas, subs[key], X, Y, subs, missing)

SCREENS = [
    ('01_event_top', 'tfa_dungeon_640x1136', {'tfa_boss_info_offset': 'tfa_dungeon_boss_info'}),
    ('02_difficulty', 'manage_difficulty_640x1136', {'header_md_offset': 'header_md', 'adjust_difficulty_offset': 'adjust_difficulty',
                                                    'md_score_bonus_offset': 'score_bonus', 'md_expert_gambit_offset': 'expert_gambit'}),
    ('03_level_drum', 'manage_difficulty_640x1136', {'header_md_offset': 'header_md', 'adjust_difficulty_offset': 'adjust_difficulty'}),
    ('04_party', 'tfaparty_start_640x1136', {'tfa_party_offset': 'tfa_party_info', 'tfa_party_morale_bar_info_offset': 'tfa_party_morale_bar_info',
                                            'tfa_mission_info_offset': 'tfa_party_mission_info'}),
    ('05_morale_page', 'moralepagebattle_640x1136', {'morale_bar_offset': 'moralebar', 'morale_page_mission_offset': 'moralepagemission_space',
                                                    'morale_page_tabs_offset': 'moralepage_tab', 'morale_battle_abilities_offset': 'moralepageabilities'}),
    ('06_battle_moralebar', 'moralebar', {}),
    ('09_reward_pick', 'tfa_obtained_reward_info', {}),
    ('10_ranking', 'tfa_ranking_640x1136', {'tfa_ranking_tabs_offset': 'tfa_ranking_tabs', 'tfa_ranking_user_info_offset': 'tfa_ranking_user_info'}),
    ('11_bonus_rewards', 'tfa_availablebonusreward_640x1136', {}),
]

def sheet(names, title):
    ims = [SPR[n] for n in names if n in SPR]
    W = 640; x = y = 8; rowh = 0; places = []
    for im in ims:
        if x + im.width > W - 8:
            x, y, rowh = 8, y + rowh + 8, 0
        places.append((im, x, y)); x += im.width + 8; rowh = max(rowh, im.height)
    c = Image.new('RGBA', (W, y + rowh + 8), (20, 22, 30, 255))
    for im, x, y in places:
        c.alpha_composite(im, (x, y))
    return c

def main():
    OUT.mkdir(parents=True, exist_ok=True)
    missing = set()
    for out, main_csv, subs in SCREENS:
        rs = rows(main_csv)
        H = max(1136 if '1136' in main_csv else 0, max((y + h for _, y, _, h, *_ in rs), default=100) + 20)
        c = Image.new('RGBA', (640, H), (14, 16, 24, 255))
        if 'common_bg.png' in SPR and H >= 900:
            c.alpha_composite(SPR['common_bg.png'].resize((640, H)))
        draw(c, main_csv, 0, 0 if H >= 900 else 10, subs, missing)
        if out == '03_level_drum':  # 팝업: 난이도 화면 위에 어둡게 깔고 드럼 레이어를 올린다
            c.alpha_composite(Image.new('RGBA', c.size, (0, 0, 0, 150)))
            draw(c, 'manage_difficulty_scroller_640x1136', 0, 0,
                 {'manage_difficulty_scroller_offset': 'manage_difficulty_scroller'}, missing)
        c.convert('RGB').save(OUT / f'{out}.png')
    # 레이아웃 CSV 없이 코드가 배치하는 화면: 원본 스프라이트 묶음으로 보여준다
    ng = [n for n in SPR if 'ngauge' in n or n.startswith('moralebar_ngauge')]
    sheet(sorted(ng), 'ngauge').convert('RGB').save(OUT / '07_ngauge_sprites.png')
    sheet(sorted(n for n in SPR if n.startswith('result_')), 'result').convert('RGB').save(OUT / '08_result_sprites.png')
    sheet(sorted(n for n in SPR if 'orb' in n and n.startswith('tfa')), 'orb').convert('RGB').save(OUT / '12_orb_sprites.png')
    print('sprites', len(SPR), 'missing', sorted(missing))

if __name__ == '__main__':
    main()
