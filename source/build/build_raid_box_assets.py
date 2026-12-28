"""Build 121 Raid Box Summon banners, 5-stage box pools, and manifest."""
import json
import os
import re
import sys
from pathlib import Path
from PIL import Image, ImageDraw, ImageFont

RC4_SRC = Path(__file__).resolve().parents[1]
OVERLAY = RC4_SRC / 'build' / 'engine_overlay'
ENGINE_APP = RC4_SRC / 'build' / 'out' / 'ios_engine_runtime' / 'app'
BANNER_KO_DIR = OVERLAY / 'banner_ko'

MANIFEST_PATH = OVERLAY / 'raid_box_manifest.json'
OVERRIDES_PATH = OVERLAY / 'raid_box_overrides.json'
BANNER_ART_PATH = OVERLAY / 'jp_banner_art.json'
ART_DIMS_PATH = OVERLAY / 'jp_art_dims.json'
VALID_IDS_PATH = OVERLAY / 'jp_valid_ids.json'
GACHA_ART_PATH = RC4_SRC / 'build' / 'jp_gacha_art.json'
GACHA_AUTHORED_PATH = OVERLAY / 'gacha_authored.json'
RAID_ARCHIVE_PATH = ENGINE_APP / 'raid_archive.json'
DISCORD_GACHA_DIR = Path(
    r'C:\Users\USER\Documents\Projects\exvius-offline-ko\inputs\discord'
    r'\_r_FFBraveExvius - FFBE-Japan - data_assets_dump [705109657517031591].json_Files\gacha'
)

COMMON_RAID_COIN_ID = 106301500
BASE_BANNER_ID = 98100001
BASE_FOLDER_ID = 98000001
BASE_BOX_ID = 970100

FOLDERS_SHEET_PATH = Path(
    r'C:\Users\USER\.t3\userdata\providers\antigravity'
    r'\ac0a3dfd6dddb20962cecff6ee5fe65e19d3923be20e52c5ab52ff877f7e4c32'
    r'\antigravity-acp\brain\14d4c458-e6cd-4893-b411-763d8b484055'
    r'\scratch\raid_folders_sheet.png'
)

RAID_FOLDERS = [
    # Tab 0: FFBE (4 folders = 33 events)
    (98000001, 'raid_box_cat_01.png', 0, 'FFBE 오리지널 레이드 I', '2017–2021',
     ['222', '730', '738', '742', '829', '879', '3111', '3202', '6080']),
    (98000002, 'raid_box_cat_02.png', 0, 'FFBE 오리지널 레이드 II', '2021–2025',
     ['6100', '6120', '6200', '6370', '6450', '6490', '6510', '6580', '6590']),
    (98000003, 'raid_box_cat_03.png', 0, 'FFBE 주년·콘테스트 레이드', '기념 이벤트',
     ['734', '747', '776', '787', '797', '850', '3043', '3231', '6130']),
    (98000004, 'raid_box_cat_04.png', 0, 'FFBE 스페셜·글로벌 레이드', '특별 이벤트',
     ['851', '948', '972', '988', '1004', '9920']),
    # Tab 1: FF SERIES (15 folders = 60 events)
    (98000005, 'raid_box_cat_05.png', 1, 'FF III 레이드', 'FF SERIES',
     ['884', '3210', '6170']),
    (98000006, 'raid_box_cat_06.png', 1, 'FF IV 시리즈 레이드', 'FF SERIES',
     ['3002', '6070', '6310', '6550']),
    (98000007, 'raid_box_cat_07.png', 1, 'FF V 레이드', 'FF SERIES',
     ['857', '6060', '6190']),
    (98000008, 'raid_box_cat_08.png', 1, 'FF VI 레이드', 'FF SERIES',
     ['868', '3222', '6460']),
    (98000009, 'raid_box_cat_09.png', 1, 'FF VII 시리즈 레이드', 'FF SERIES',
     ['839', '3171', '6020', '6180', '6220', '6230', '6430', '6540']),
    (98000010, 'raid_box_cat_10.png', 1, 'FF VIII 레이드', 'FF SERIES',
     ['3095', '6090', '6520', '6610']),
    (98000011, 'raid_box_cat_11.png', 1, 'FF IX 레이드', 'FF SERIES',
     ['3159', '6160', '6260', '6560']),
    (98000012, 'raid_box_cat_12.png', 1, 'FF X 레이드', 'FF SERIES',
     ['6050', '6150', '6400', '6470']),
    (98000013, 'raid_box_cat_13.png', 1, 'FF XI 레이드', 'FF SERIES',
     ['3034', '6010']),
    (98000014, 'raid_box_cat_14.png', 1, 'FF XII 레이드', 'FF SERIES',
     ['3128', '3187', '6140', '6420', '6500', '6600']),
    (98000015, 'raid_box_cat_15.png', 1, 'FF XIII 시리즈 레이드', 'FF SERIES',
     ['3078', '3242', '6270']),
    (98000016, 'raid_box_cat_16.png', 1, 'FF XIV 레이드', 'FF SERIES',
     ['722', '751', '761', '3011', '3012', '3013']),
    (98000017, 'raid_box_cat_17.png', 1, 'FF XV 레이드', 'FF SERIES',
     ['766', '889', '6000', '6340', '6480']),
    (98000018, 'raid_box_cat_18.png', 1, 'FF XVI 레이드', 'FF SERIES',
     ['6440', '6570']),
    (98000019, 'raid_box_cat_19.png', 1, 'FF 택틱스 · FF 영식 레이드', 'FF SERIES',
     ['6320', '6030', '6240']),
    # Tab 2: COLLAB (8 folders = 29 events)
    (98000020, 'raid_box_cat_20.png', 2, '니어 오토마타 레이드', 'COLLAB',
     ['757', '843', '9913']),
    (98000021, 'raid_box_cat_21.png', 2, '제노기어스 레이드', 'COLLAB',
     ['819', '824', '874', '6390']),
    (98000022, 'raid_box_cat_22.png', 2, '강철의 연금술사 레이드', 'COLLAB',
     ['3067', '3249', '6360']),
    (98000023, 'raid_box_cat_23.png', 2, '드래곤 퀘스트 시리즈 레이드', 'COLLAB',
     ['792', '3045', '6040', '6110', '6210', '6290']),
    (98000024, 'raid_box_cat_24.png', 2, '발키리 프로파일 레이드', 'COLLAB',
     ['802', '3014']),
    (98000025, 'raid_box_cat_25.png', 2, '킹덤 하츠 레이드', 'COLLAB',
     ['862', '3022']),
    (98000026, 'raid_box_cat_26.png', 2, '툼 레이더 레이드', 'COLLAB',
     ['813', '1083']),
    (98000027, 'raid_box_cat_27.png', 2, '스퀘어에닉스 · 기타 콜라보', 'COLLAB',
     ['771', '781', '807', '834', '6380', '6410', '6530']),
]

FONT_BOLD_CANDIDATES = [
    r'C:\Windows\Fonts\malgunbd.ttf',
    os.path.expandvars(r'%LOCALAPPDATA%\Microsoft\Windows\Fonts\GmarketSansBold.otf'),
]
FONT_REG_CANDIDATES = [
    r'C:\Windows\Fonts\malgun.ttf',
    r'C:\Windows\Fonts\malgunbd.ttf',
]
FONT_CANDIDATES = FONT_BOLD_CANDIDATES

VORTEX_BANNER_KO_DIR = RC4_SRC / 'translations' / 'banners-ko' / 'vortex_banner_ko'
NATIVE_CPK_KO_DIR = RC4_SRC / 'translations' / 'banners-ko' / 'native_cpk_ko'
GL_EVENTS_KO_DIR = RC4_SRC / 'translations' / 'banners-ko' / 'gl_events_ko'
RAID_1TIER_KO_DIR = RC4_SRC / 'translations' / 'banners-ko' / 'raid_1tier_ko'
BANNER_RESTORE_DIR = OVERLAY / 'banner_restore'
EVENT_ART_PATH = OVERLAY / 'jp_event_art.json'
RAID_COIN_PATCH_PATH = OVERLAY / 'raid_coin_mst_patch.json'

RERUN_MAP = {
    '843': '757',
    '874': '824',
    '6600': '6420',
    '6610': '6520',
}

MISMATCH_STANDIN_IDS = {'948', '972', '988'}

GL_RAID_TITLE_OVERRIDES = {
    '948': '팬 페스타 2018 레이드',
    '972': '투기장의 사투',
    '988': 'FFBE NYC 라이브스트림 레이드',
}

JP_RAID_COIN_NAMES_KO = {
    106301000: '염신 이프리트 레이드 코인',
    106301300: '어둠의 왕 레이드 코인',
    106301500: '모그리 왕 레이드 코인',
    106301700: '네프 가름드 레이드 코인',
    106302500: '사마귀족 레이드 코인',
    106302800: '콘테스트 레이드 코인',
    106303000: '암신 타이탄 레이드 코인',
    106303200: '엔겔스 레이드 코인',
    106303400: '난신 가루다 레이드 코인',
    106303500: '마니풀루스 레이드 코인',
    106303700: '카리브디스 레이드 코인',
    106303900: '연수 레이드 코인',
    106304100: '지에 리보스 레이드 코인',
    106304300: '2주년 기념 레이드 코인',
    106304500: '에스타크 레이드 코인',
    106304700: '그라프로이버 레이드 코인',
    106304900: '바르바로사 레이드 코인',
    106305100: '모셔진 신수 레이드 코인',
    106305300: '은세공사의 유적 레이드 코인',
    106305500: 'G엘리먼츠 레이드 코인',
    106305700: '데우스 레이드 코인',
    106305900: '방어 시스템 레이드 코인',
    106306100: '개스톤 레이드 코인',
    106306300: '다차오 상 레이드 코인',
    106306600: '3주년 기념 레이드 코인',
    106306700: '킹 골든 봄 레이드 코인',
    106306900: '아토모스 레이드 코인',
    106307100: '가드 아머 레이드 코인',
    106307300: '에어 포스 레이드 코인',
    106307600: '웨폰 레이드 코인',
    106307800: '마왕 잔데 레이드 코인',
    106308000: '킹 베히모스 레이드 코인',
    106308300: '수수께끼의 소녀 레이드 코인',
    106308500: '야만신 레이드 코인',
    106308600: '로키 레이드 코인',
    106308800: '라지 바디 레이드 코인',
    106309000: '레이디 리리스 레이드 코인',
    106309300: '4주년 기념 레이드 코인',
    106309500: '유그노아 금화',
    106309700: '강철의 연금술사 레이드 코인',
    106309900: '헤카톤케이르 레이드 코인',
    106310200: '마녀의 기사 레이드 코인',
    106310500: '암룡의 환영 레이드 코인',
    106310700: '만드라즈 레이드 코인',
    106311100: '우이유베르 레이드 코인',
    106311300: '신라 레이드 코인',
    106311500: '성천사 알테마 레이드 코인',
    106311700: '가가도도 레이드 코인',
    106311900: '진 레이드 코인',
    106312100: '레드 드래곤 레이드 코인',
    106312400: '바하무트&아수라 레이드 코인',
    106312600: '윌더니즈 레이드 코인',
    106312800: '호문클루스 레이드 코인',
    106313000: '울프라마이터 레이드 코인',
    106313300: '황국의 수호신 레이드 코인',
    106313500: '필러 레이드 코인',
    106313700: '엔드 오브 워 레이드 코인',
    106313900: '메탈 킹 레이드 코인',
    106314100: '미헨 세션 레이드 코인',
    106314500: '비블로스 레이드 코인',
    106314700: '루비칸테 레이드 코인',
    106314900: '6주년 레이드 코인',
    106315200: '역습의 삼황성 레이드 코인',
    106315400: '루브룸 드래곤 레이드 코인',
    106315600: '비플가 오메가 레이드 코인',
    106315800: '귀암성 레이드 코인',
    106316000: '프루히트로제 오메가 레이드 코인',
    106316200: '판데모니움 레이드 코인',
    106316400: '데빌 모노리스 레이드 코인',
    106316600: '다하카 레이드 코인',
    106316900: '오케아노스 레이드 코인',
    106317400: '기간피드 레이드 코인',
    106317700: '네오 가루라 레이드 코인',
    106317900: '인빈시블 레이드 코인',
    106318300: '수왕 그논 레이드 코인',
    106318700: '홀랜더 레이드 코인',
    106319100: '톤베리 레이드 코인',
    106319400: '발뭉 레이드 코인',
    106319800: '적룡 레이드 코인',
    106320200: '돌격포 레베 레이드 코인',
    106320600: '드라문의 고로아 레이드 코인',
    106321000: '앤트라이언 레이드 코인',
    106321400: '아르가스 레이드 코인',
    106321800: '켈베로스 레이드 코인',
    106322100: '슬로스 레이드 코인',
    106322400: '비스마르크의 환영 레이드 코인',
    106322600: '미토콘드리아 이브 레이드 코인',
    106322900: '아하첸 레이드 코인',
    106323200: '킹 베히모스 레이드 코인(FFX)',
    106323600: '데빌 텐타클러 레이드 코인',
    106323800: '저지 베르가 레이드 코인',
    106324100: '헌드레드 거너 레이드 코인',
    106324400: '철거인 레이드 코인',
    106324600: '백은의 갑옷 레이드 코인',
    106324900: '가디언 레이드 코인',
    106325200: '유우나레스카 레이드 코인',
    106325500: '철거인 레이드 코인',
    106326000: '엘=마그나 마법검사 레이드 코인',
    106326100: '오딘 레이드 코인(FFXIII)',
    106326300: '부유도시 엘=마그나 레이드 코인',
    106326600: '오딘 레이드 코인',
    106326700: '기온가면 아라시야마 레이드 코인',
    106326900: '압스 레이드 코인(FFVII REBIRTH)',
    106327200: '바하무트 레이드 코인(FFIV)',
    106327500: '은룡 레이드 코인(FFIX)',
    106327800: '대지의 게미토스 레이드 코인',
    106328200: '그라샤라볼라스 레이드 코인',
    106328400: '반헬머 레이드 코인',
}

TAB_META = {
    0: {
        'label': 'FFBE',
        'top': (56, 16, 22),
        'bot': (18, 6, 10),
        'accent': (232, 188, 92),
        'badge_bg': (120, 28, 36),
    },
    1: {
        'label': 'FF SERIES',
        'top': (16, 36, 78),
        'bot': (6, 14, 34),
        'accent': (196, 214, 240),
        'badge_bg': (28, 64, 130),
    },
    2: {
        'label': 'COLLAB',
        'top': (46, 20, 74),
        'bot': (14, 8, 28),
        'accent': (92, 224, 242),
        'badge_bg': (76, 32, 120),
    },
}

COLLAB_KEYWORDS = (
    'nier', '기계생명체', 'dragon quest', '드래곤 퀘스트', '에스타크', '아리아한', '우르노가', '골든 봄',
    'kingdom hearts', '킹덤 하츠', '하트리스', '가드 아머', '라지 바디',
    'mana', '성검전설', 'seiken',
    'xenogears', '제노기어스', '셰바토', '엘=마그나',
    'star ocean', '스타오션', '지에 리보스',
    'valkyrie', '발키리', '아스가르드',
    'tomb raider', '툼 레이더',
    'fullmetal', '강철의 연금술사', '호문클루스',
    'just cause', '저스트 코즈',
    'deus ex', '데우스 엑스',
    'monster hunter', '몬스터 헌터',
    'octopath', '옥토패스',
    'bravely', '브레이블리', '룩센다르크',
    'persona', '페르소나',
    'ariana', '아리아나', 'katy', '케이티',
    'parasite', '미토콘드리아',
    'chronicle', '크로노',
    'romancing', 'saga',
    'secret of mana',
    'adventure of mana',
)

FF_SERIES_KEYWORDS = (
    'ff1', 'ff2', 'ff3', 'ff4', 'ff5', 'ff6', 'ff7', 'ff8', 'ff9',
    'ff10', 'ff11', 'ff12', 'ff13', 'ff14', 'ff15', 'ff16',
    'ffi', 'ffii', 'ffiii', 'ffiv', 'ffv', 'ffvi', 'ffvii', 'ffviii', 'ffix',
    'ffx', 'ffxi', 'ffxii', 'ffxiii', 'ffxiv', 'ffxv', 'ffxvi',
    'fft', 'tactics', 'type-0', '영식', 'wotv', 'dissidia', '디시디아',
    '배리어 탑', '마대륙', '실크스 탑', '델링 시티', '소헨', '우이유베르',
    '헬리거너', '크리스탈・그란데', '유구의 바람', '8룡', '미헨', '고대 도서관',
    '빅 브릿지', '인빈시블', 's세포', '안갯속', '봉인된 화산', '마궁의 심장',
    '마열차', '달의 환수신', '헤카톤케이르', '잔해의 탑', '웨폰', '삼황성',
    '오메가종', '디팡', '다차오', '귀암성', 'g.f.', '가루다', '타이탄',
    '네프 가름드', '이프리트', '바하무트', '아수라', '신수', '환수',
)

# Visually verified explicit tab classification for all 122 raid box events.
FF_SERIES_EVENT_IDS = frozenset({
    '722', '751', '761', '766', '839', '857', '868', '884', '889',
    '3002', '3011', '3012', '3013', '3034', '3078', '3095', '3128', '3159',
    '3171', '3187', '3210', '3222', '3242',
    '6000', '6010', '6020', '6030', '6050', '6060', '6070', '6090', '6140',
    '6150', '6160', '6170', '6180', '6190', '6220', '6230', '6240', '6260',
    '6270', '6310', '6320', '6340', '6400', '6420', '6430', '6440', '6460',
    '6470', '6480', '6500', '6520', '6540', '6550', '6560', '6570',
    '6600', '6610',
})

COLLAB_EVENT_IDS = frozenset({
    '757', '771', '781', '792', '802', '807', '813', '819', '824', '834',
    '843', '862', '874', '1083',
    '3014', '3022', '3045', '3067', '3249',
    '6040', '6110', '6210', '6290', '6360', '6380', '6390', '6410', '6530',
    '9913',
})

FFBE_EVENT_IDS = frozenset({
    '222', '730', '734', '738', '742', '747', '776', '787', '797', '829',
    '850', '851', '879', '948', '972', '988', '1004',
    '3043', '3111', '3202', '3231',
    '6080', '6100', '6120', '6130', '6200', '6370', '6450', '6490', '6510',
    '6580', '6590', '9920',
})


def classify_tab(event_id, ko_name, en_name):
    eid = str(event_id)
    if eid in FF_SERIES_EVENT_IDS:
        return 1
    if eid in COLLAB_EVENT_IDS:
        return 2
    if eid in FFBE_EVENT_IDS:
        return 0
    blob = f'{ko_name} {en_name}'.lower()
    if any(k in blob for k in COLLAB_KEYWORDS):
        return 2
    if any(k in blob for k in FF_SERIES_KEYWORDS):
        return 1
    return 0


def load_font(size, bold=True):
    cands = FONT_BOLD_CANDIDATES if bold else FONT_REG_CANDIDATES
    for p in cands:
        if os.path.exists(p):
            return ImageFont.truetype(p, size)
    return ImageFont.load_default()


def clean_ko_text(s):
    return str(s or '').replace('\u30fb', '·').replace('\u3000', ' ').strip()


def resolve_raid_art(event_id, by_area, art_dict):
    eid = str(event_id)
    src_eid = RERUN_MAP.get(eid, eid)
    if eid in MISMATCH_STANDIN_IDS:
        if (GL_EVENTS_KO_DIR / f'event_{src_eid}.png').exists():
            return f'gl_events_ko/event_{src_eid}.png', GL_EVENTS_KO_DIR / f'event_{src_eid}.png'
        if (GL_EVENTS_KO_DIR / f'event_{eid}.png').exists():
            return f'gl_events_ko/event_{eid}.png', GL_EVENTS_KO_DIR / f'event_{eid}.png'
        return 'generated_gl_raid_title', None
    key = by_area.get(src_eid)
    a = art_dict.get(key) if key else None
    fname = Path(a['path']).name if (isinstance(a, dict) and a.get('path')) else None
    if fname and (VORTEX_BANNER_KO_DIR / fname).exists():
        return f'vortex_banner_ko/{fname}', VORTEX_BANNER_KO_DIR / fname
    if fname and (BANNER_RESTORE_DIR / fname).exists():
        return f'banner_restore/{fname}', BANNER_RESTORE_DIR / fname
    if (GL_EVENTS_KO_DIR / f'event_{src_eid}.png').exists():
        return f'gl_events_ko/event_{src_eid}.png', GL_EVENTS_KO_DIR / f'event_{src_eid}.png'
    if (GL_EVENTS_KO_DIR / f'event_{eid}.png').exists():
        return f'gl_events_ko/event_{eid}.png', GL_EVENTS_KO_DIR / f'event_{eid}.png'
    if key and (NATIVE_CPK_KO_DIR / key).exists():
        return f'native_cpk_ko/{key}', NATIVE_CPK_KO_DIR / key
    return None, None


def draw_gradient(img, top_rgb, bot_rgb):
    w, h = img.size
    draw = ImageDraw.Draw(img)
    for y in range(h):
        t = y / max(1, h - 1)
        r = int(top_rgb[0] + (bot_rgb[0] - top_rgb[0]) * t)
        g = int(top_rgb[1] + (bot_rgb[1] - top_rgb[1]) * t)
        b = int(top_rgb[2] + (bot_rgb[2] - top_rgb[2]) * t)
        draw.line([(0, y), (w, y)], fill=(r, g, b))


def wrap_text(draw, text, font, max_w):
    if draw.textlength(text, font=font) <= max_w:
        return [text]
    words = text.split(' ')
    lines = []
    cur = ''
    for wd in words:
        cand = (cur + ' ' + wd).strip()
        if draw.textlength(cand, font=font) <= max_w:
            cur = cand
        else:
            if cur:
                lines.append(cur)
            cur = wd
    if cur:
        lines.append(cur)
    if len(lines) > 2:
        # Force two-line split near middle
        mid = len(text) // 2
        lines = [text[:mid].strip(), text[mid:].strip()]
    return lines


def render_gl_raid_title_art(w, h, title_ko):
    """Render an FFBE official raid banner style title card for GL events lacking art."""
    canvas = Image.new('RGB', (w, h), (22, 8, 14))
    draw_gradient(canvas, (76, 16, 26), (16, 6, 12))
    rgba = canvas.convert('RGBA')

    # Subtle radial crimson glow in the center
    glow = Image.new('RGBA', (w, h), (0, 0, 0, 0))
    gd = ImageDraw.Draw(glow)
    cx, cy = w // 2, h // 2 - 4
    for rx, ry, alpha in ((290, 105, 36), (220, 82, 48), (150, 56, 56)):
        gd.ellipse([cx - rx, cy - ry, cx + rx, cy + ry], fill=(168, 32, 42, alpha))
    rgba = Image.alpha_composite(rgba, glow)

    d = ImageDraw.Draw(rgba)
    crimson = (176, 40, 52, 255)
    gold = (232, 192, 92, 255)
    gold_dim = (150, 118, 48, 255)

    # Diagonal subtle accent lines on sides
    for offset in (-260, -230, 230, 260):
        d.line([(cx + offset - 35, 16), (cx + offset + 35, h - 16)], fill=(232, 192, 92, 28), width=2)

    # Double border: outer crimson + inner gold
    d.rectangle([4, 4, w - 5, h - 5], outline=crimson, width=4)
    d.rectangle([10, 10, w - 11, h - 11], outline=gold, width=2)
    d.rectangle([15, 15, w - 16, h - 16], outline=gold_dim, width=1)

    # Corner diamond ornaments
    for ox, oy in ((15, 15), (w - 16, 15), (15, h - 16), (w - 16, h - 16)):
        d.polygon([(ox, oy - 6), (ox + 6, oy), (ox, oy + 6), (ox - 6, oy)], fill=gold)

    # Top ribbon: [레이드 이벤트]
    ribbon_txt = '레이드 이벤트'
    f_rib = load_font(16, bold=True)
    rw = int(d.textlength(ribbon_txt, font=f_rib)) + 34
    rh = 28
    rx0 = (w - rw) // 2
    ry0 = 28
    d.rounded_rectangle([rx0, ry0, rx0 + rw, ry0 + rh], radius=14,
                        fill=(136, 24, 34, 255), outline=gold, width=2)
    rb = d.textbbox((0, 0), ribbon_txt, font=f_rib)
    d.text(((w - (rb[2] - rb[0])) / 2 - rb[0], ry0 + (rh - (rb[3] - rb[1])) / 2 - rb[1]),
           ribbon_txt, font=f_rib, fill=(255, 242, 200, 255))

    # Decorative horizontal rules flanking ribbon
    d.line([(56, ry0 + rh // 2), (rx0 - 12, ry0 + rh // 2)], fill=gold_dim, width=1)
    d.line([(rx0 + rw + 12, ry0 + rh // 2), (w - 56, ry0 + rh // 2)], fill=gold_dim, width=1)

    # Center bold gold-gradient Korean event title
    max_tw = w - 64
    f_title = load_font(40, bold=True)
    for fs in range(44, 24, -2):
        cand = load_font(fs, bold=True)
        if d.textlength(title_ko, font=cand) <= max_tw:
            f_title = cand
            break
    tb = d.textbbox((0, 0), title_ko, font=f_title)
    tw = tb[2] - tb[0]
    th = tb[3] - tb[1]
    tx = (w - tw) / 2 - tb[0]
    ty = 96 + (64 - th) / 2 - tb[1]

    # Drop shadow / dark stroke
    d.text((tx, ty + 3), title_ko, font=f_title, fill=(10, 4, 8, 220),
           stroke_width=4, stroke_fill=(10, 4, 8, 220))
    d.text((tx, ty), title_ko, font=f_title, fill=(255, 255, 255, 255),
           stroke_width=3, stroke_fill=(42, 12, 16, 255))

    # Gold vertical gradient mask over the title glyphs
    mask = Image.new('L', (w, h), 0)
    md = ImageDraw.Draw(mask)
    md.text((tx, ty), title_ko, font=f_title, fill=255)
    grad = Image.new('RGBA', (w, h), (0, 0, 0, 0))
    grad_d = ImageDraw.Draw(grad)
    y_top = max(0, int(ty + tb[1]))
    y_bot = min(h - 1, int(ty + tb[3]))
    for y in range(y_top, y_bot + 1):
        t = (y - y_top) / max(1, y_bot - y_top)
        r = int(255 - 32 * t)
        g = int(244 - 72 * t)
        b = int(172 - 118 * t)
        grad_d.line([(0, y), (w, y)], fill=(r, g, b, 255))
    rgba.paste(grad, (0, 0), mask)

    # Sub-copy: 이벤트 레이드 박스 소환
    d = ImageDraw.Draw(rgba)
    sub_txt = '이벤트 레이드 박스 소환'
    f_sub = load_font(18, bold=True)
    sb = d.textbbox((0, 0), sub_txt, font=f_sub)
    sw = sb[2] - sb[0]
    sx = (w - sw) / 2 - sb[0]
    sy = 186 - sb[1]
    d.line([(w // 2 - 120, 178), (w // 2 + 120, 178)], fill=gold_dim, width=1)
    d.text((sx, sy), sub_txt, font=f_sub, fill=(242, 224, 176, 255),
           stroke_width=1, stroke_fill=(14, 6, 10, 220))
    return rgba


def render_list_banner(out_path, title_ko, tab, src_art_path=None, coin_id=COMMON_RAID_COIN_ID,
                       coin_name_ko='모그리 왕 레이드 코인', is_rerun=False, size=(640, 320),
                       generated_title_ko=None):
    title_ko = clean_ko_text(title_ko)
    coin_name_ko = clean_ko_text(coin_name_ko)
    meta = TAB_META[tab]
    w, h = size
    # Top 240px: official decoded banner placed with 1:1 aspect ratio on dark background
    top_h = 240
    img = Image.new('RGBA', (w, h), (10, 14, 26, 255))

    if src_art_path is not None and Path(src_art_path).exists():
        with Image.open(src_art_path) as raw:
            src = raw.convert('RGBA')
            sw, sh = src.size
            # Contain (letterbox) inside (w, top_h) to guarantee 0% distortion and no cropping
            scale = min(w / max(1, sw), top_h / max(1, sh))
            nw = max(1, int(round(sw * scale)))
            nh = max(1, int(round(sh * scale)))
            resized = src.resize((nw, nh), Image.Resampling.LANCZOS)
            ox = (w - nw) // 2
            oy = (top_h - nh) // 2
            img.alpha_composite(resized, dest=(ox, oy))
    elif generated_title_ko:
        img.alpha_composite(render_gl_raid_title_art(w, top_h, clean_ko_text(generated_title_ko)), dest=(0, 0))
    else:
        fallback_top = Image.new('RGB', (w, top_h), meta['top'])
        draw_gradient(fallback_top, meta['top'], meta['bot'])
        img.paste(fallback_top.convert('RGBA'), (0, 0))

    # Bottom 80px: FFBE deep navy gradient footer bar
    foot_h = h - top_h
    foot = Image.new('RGB', (w, foot_h), (13, 21, 40))
    draw_gradient(foot, (13, 21, 40), (23, 37, 68))
    img.paste(foot.convert('RGBA'), (0, top_h))

    draw = ImageDraw.Draw(img)
    gold = (212, 175, 55, 255)
    # Top 2px gold divider
    draw.rectangle([0, top_h, w - 1, top_h + 1], fill=gold)
    # Subtle outer frame
    draw.rectangle([0, 0, w - 1, h - 1], outline=(180, 150, 60, 255), width=2)

    # Line 1: [5단계 BOX] + tab badge + (optional 복각) + 레이드 박스 소환
    x = 12
    y1 = top_h + 10
    f_badge = load_font(15, bold=True)
    f_l1 = load_font(18, bold=True)

    # [5단계 BOX] chip
    stage_txt = '5단계 BOX'
    sbw = int(draw.textlength(stage_txt, font=f_badge)) + 14
    bh = 26
    draw.rounded_rectangle([x, y1, x + sbw, y1 + bh], radius=4, fill=(32, 24, 10, 255), outline=gold, width=1)
    draw.text((x + 7, y1 + 3), stage_txt, font=f_badge, fill=(245, 215, 110, 255))
    x += sbw + 7

    # Tab badge
    tab_lbl = meta['label']
    tbw = int(draw.textlength(tab_lbl, font=f_badge)) + 14
    draw.rounded_rectangle([x, y1, x + tbw, y1 + bh], radius=4,
                           fill=meta['badge_bg'] + (255,), outline=meta['accent'] + (255,), width=1)
    draw.text((x + 7, y1 + 3), tab_lbl, font=f_badge, fill=(255, 255, 255, 255))
    x += tbw + 7

    if is_rerun:
        rr_txt = '복각'
        rbw = int(draw.textlength(rr_txt, font=f_badge)) + 12
        draw.rounded_rectangle([x, y1, x + rbw, y1 + bh], radius=4,
                               fill=(140, 48, 28, 255), outline=(255, 180, 120, 255), width=1)
        draw.text((x + 6, y1 + 3), rr_txt, font=f_badge, fill=(255, 240, 210, 255))
        x += rbw + 7

    draw.text((x + 2, y1 + 1), '레이드 박스 소환', font=f_l1, fill=(255, 255, 255, 255))

    # Line 2: coin usage line (auto-shrink so zero clipping)
    if int(coin_id) != COMMON_RAID_COIN_ID:
        line2 = f'사용 코인: {coin_name_ko} / 모그리 왕 코인 (1회 400개)'
    else:
        line2 = '사용 코인: 모그리 왕 레이드 코인 (1회 400개)'

    max_l2_w = w - 24
    f_l2 = load_font(15, bold=False)
    for fs in range(15, 10, -1):
        cand = load_font(fs, bold=False)
        if draw.textlength(line2, font=cand) <= max_l2_w:
            f_l2 = cand
            break
    y2 = top_h + 46
    draw.text((12, y2), line2, font=f_l2, fill=(215, 232, 255, 255))

    q = img.quantize(colors=256, method=Image.Quantize.FASTOCTREE)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    q.save(out_path, optimize=True)


def render_folder_banner(out_path, title_ko, tab, count, preview_names,
                         subtitle='', src_art_path=None, size=(640, 320)):
    title_ko = clean_ko_text(title_ko)
    subtitle = clean_ko_text(subtitle)
    meta = TAB_META[tab]
    w, h = size
    top_h = 240
    img = Image.new('RGBA', (w, h), (10, 14, 26, 255))

    if src_art_path is not None and Path(src_art_path).exists():
        with Image.open(src_art_path) as raw:
            src = raw.convert('RGBA')
            sw, sh = src.size
            scale = max(w / max(1, sw), top_h / max(1, sh))
            nw = max(1, int(round(sw * scale)))
            nh = max(1, int(round(sh * scale)))
            resized = src.resize((nw, nh), Image.Resampling.LANCZOS)
            ox = (nw - w) // 2
            oy = (nh - top_h) // 2
            cropped = resized.crop((ox, oy, ox + w, oy + top_h))
            img.paste(cropped, (0, 0))
    else:
        fallback_top = Image.new('RGB', (w, top_h), meta['top'])
        draw_gradient(fallback_top, meta['top'], meta['bot'])
        img.paste(fallback_top.convert('RGBA'), (0, 0))

    # Dark vignette + semi-transparent overlay so folder title reads cleanly
    ov = Image.new('RGBA', (w, top_h), (8, 12, 26, 175))
    od = ImageDraw.Draw(ov)
    for i in range(60):
        t = 1.0 - (i / 60.0)
        a = int(175 + 60 * t)
        od.line([(0, i), (w, i)], fill=(8, 12, 26, min(235, a)))
        od.line([(0, top_h - 1 - i), (w, top_h - 1 - i)], fill=(8, 12, 26, min(240, a)))
    img.alpha_composite(ov, dest=(0, 0))

    # Subtle tab-colored top glow strip
    glow = Image.new('RGBA', (w, top_h), (0, 0, 0, 0))
    gd = ImageDraw.Draw(glow)
    for i in range(36):
        a = int(75 * (1.0 - i / 36.0))
        gd.line([(0, i), (w, i)], fill=meta['badge_bg'] + (a,))
    img.alpha_composite(glow, dest=(0, 0))

    draw = ImageDraw.Draw(img)
    gold = (232, 192, 92, 255)
    gold_dim = (150, 118, 48, 255)

    # Double gold border inside top area
    draw.rectangle([4, 4, w - 5, top_h - 5], outline=gold, width=2)
    draw.rectangle([9, 9, w - 10, top_h - 10], outline=gold_dim, width=1)
    for ox, oy in ((9, 9), (w - 10, 9), (9, top_h - 10), (w - 10, top_h - 10)):
        draw.polygon([(ox, oy - 5), (ox + 5, oy), (ox, oy + 5), (ox - 5, oy)], fill=gold)

    # Top-left tab ribbon
    f_rib = load_font(15, bold=True)
    rib_txt = f'{meta["label"]}' + (f'  |  {subtitle}' if subtitle and subtitle != meta['label'] else '')
    rw = int(draw.textlength(rib_txt, font=f_rib)) + 26
    rh = 26
    draw.rounded_rectangle([18, 18, 18 + rw, 18 + rh], radius=13,
                           fill=meta['badge_bg'] + (245,), outline=meta['accent'] + (255,), width=1)
    draw.text((31, 21), rib_txt, font=f_rib, fill=(255, 255, 255, 255))

    # Top-right [총 N종] gold badge
    cnt_txt = f'총 {count}종'
    cw = int(draw.textlength(cnt_txt, font=f_rib)) + 24
    cx0 = w - 18 - cw
    draw.rounded_rectangle([cx0, 18, w - 18, 18 + rh], radius=13,
                           fill=(42, 30, 8, 245), outline=gold, width=2)
    draw.text((cx0 + 12, 21), cnt_txt, font=f_rib, fill=(255, 232, 140, 255))

    # Center large bold title with dark stroke
    max_tw = w - 56
    f_title = load_font(36, bold=True)
    for fs in range(38, 20, -2):
        cand = load_font(fs, bold=True)
        if draw.textlength(title_ko, font=cand) <= max_tw:
            f_title = cand
            break
    tb = draw.textbbox((0, 0), title_ko, font=f_title)
    tw = tb[2] - tb[0]
    th = tb[3] - tb[1]
    tx = (w - tw) / 2 - tb[0]
    ty = 112 + (50 - th) / 2 - tb[1]
    draw.text((tx, ty + 3), title_ko, font=f_title, fill=(0, 0, 0, 220),
              stroke_width=5, stroke_fill=(0, 0, 0, 220))
    draw.text((tx, ty), title_ko, font=f_title, fill=(255, 248, 216, 255),
              stroke_width=3, stroke_fill=(24, 16, 8, 255))

    # Bottom 80px: deep navy gradient footer bar
    foot_h = h - top_h
    foot = Image.new('RGB', (w, foot_h), (13, 21, 40))
    draw_gradient(foot, (13, 21, 40), (23, 37, 68))
    img.paste(foot.convert('RGBA'), (0, top_h))

    draw = ImageDraw.Draw(img)
    draw.rectangle([0, top_h, w - 1, top_h + 1], fill=gold)
    draw.rectangle([0, 0, w - 1, h - 1], outline=(180, 150, 60, 255), width=2)

    # Line 1: [카테고리] + tab badge + 총 N종 레이드 박스 · 탭하여 보기 ▶
    x = 12
    y1 = top_h + 10
    f_badge = load_font(15, bold=True)
    f_l1 = load_font(16, bold=True)

    cat_txt = '카테고리'
    cbw = int(draw.textlength(cat_txt, font=f_badge)) + 14
    bh = 26
    draw.rounded_rectangle([x, y1, x + cbw, y1 + bh], radius=4, fill=(32, 24, 10, 255), outline=gold, width=1)
    draw.text((x + 7, y1 + 3), cat_txt, font=f_badge, fill=(245, 215, 110, 255))
    x += cbw + 7

    tab_lbl = meta['label']
    tbw = int(draw.textlength(tab_lbl, font=f_badge)) + 14
    draw.rounded_rectangle([x, y1, x + tbw, y1 + bh], radius=4,
                           fill=meta['badge_bg'] + (255,), outline=meta['accent'] + (255,), width=1)
    draw.text((x + 7, y1 + 3), tab_lbl, font=f_badge, fill=(255, 255, 255, 255))
    x += tbw + 8

    l1_txt = f'총 {count}종 레이드 박스 · 탭하여 보기 ▶'
    draw.text((x, y1 + 2), l1_txt, font=f_l1, fill=(255, 255, 255, 255))

    # Line 2: preview of included raid names
    clean_prev = [clean_ko_text(n) for n in preview_names if clean_ko_text(n)]
    shown = clean_prev[:3]
    extra = len(clean_prev) - len(shown)
    line2 = ' · '.join(shown) + (f' 외 {extra}종' if extra > 0 else '')
    max_l2_w = w - 24
    f_l2 = load_font(15, bold=False)
    while draw.textlength(line2, font=f_l2) > max_l2_w and len(line2) > 6:
        line2 = line2[:-2].rstrip(' ·') + '…'
    y2 = top_h + 46
    draw.text((12, y2), line2, font=f_l2, fill=(215, 232, 255, 255))

    q = img.quantize(colors=256, method=Image.Quantize.FASTOCTREE)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    q.save(out_path, optimize=True)
    return ' · '.join(shown) + (f' 외 {extra}종' if extra > 0 else '')


def render_folders_sheet(png_paths, out_path, cols=3, cell_w=640, cell_h=320, pad=10):
    rows = (len(png_paths) + cols - 1) // cols
    sheet = Image.new('RGB', (cols * cell_w + (cols + 1) * pad, rows * cell_h + (rows + 1) * pad), (12, 16, 28))
    for i, p in enumerate(png_paths):
        r, c = divmod(i, cols)
        with Image.open(p) as im:
            sheet.paste(im.convert('RGB'), (pad + c * (cell_w + pad), pad + r * (cell_h + pad)))
    out_path.parent.mkdir(parents=True, exist_ok=True)
    sheet.save(out_path, optimize=True)


def render_detail_banner(out_path, size=(626, 184)):
    size = (626, 184)
    w, h = size
    img = Image.new('RGB', size, (26, 20, 42))
    draw_gradient(img, (42, 22, 34), (14, 14, 28))
    draw = ImageDraw.Draw(img)
    accent = (232, 188, 92)
    draw.rectangle([2, 2, w - 3, h - 3], outline=accent, width=3)
    draw.rectangle([7, 7, w - 8, h - 8], outline=(116, 94, 46), width=1)
    f_title = load_font(34)
    f_sub = load_font(20)
    t1 = '레이드 박스 소환'
    t2 = '5단계 확정 보상 + 무한 반복 풀 · 코인 400개/1회'
    tw1 = draw.textlength(t1, font=f_title)
    tw2 = draw.textlength(t2, font=f_sub)
    gap = 16
    bb1 = draw.textbbox((0, 0), t1, font=f_title)
    bb2 = draw.textbbox((0, 0), t2, font=f_sub)
    h1 = bb1[3] - bb1[1]
    h2 = bb2[3] - bb2[1]
    y1 = (h - (h1 + gap + h2)) // 2 - bb1[1]
    y2 = y1 + bb1[3] + gap - bb2[1]
    draw.text(((w - tw1) / 2, y1), t1, font=f_title, fill=(255, 255, 255),
              stroke_width=2, stroke_fill=(12, 12, 16))
    draw.text(((w - tw2) / 2, y2), t2, font=f_sub, fill=accent)
    q = img.quantize(colors=128)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    q.save(out_path, optimize=True)


REWARD_LABELS = {
    (10, 905000104): '킹 버스트 포트',
    (10, 900000301): '킹 터프 포트',
    (10, 900001301): '킹 매지 포트',
    (10, 900002301): '킹 파워 포트',
    (10, 900003301): '킹 디펜스 포트',
    (10, 900004301): '킹 인텔리 포트',
    (10, 900005301): '킹 스피릿 포트',
    (10, 900010401): '길거북 패밀리',
    (10, 900010501): '길거북 타워',
    (10, 900020401): '메탈 미니텐 킹',
    (10, 904000101): '트러스트 모그리 (1%)',
    (10, 904000104): '트러스트 모그리 (5%)',
    (10, 904000105): '트러스트 모그리 (10%)',
    (20, 106200100): '스타쿼츠',
    (20, 106211240): '레드 스타쿼츠',
    (20, 106211340): '슈퍼 트러스트 모그리 교환 티켓',
    (20, 271000100): '진홍의 소휘석',
    (20, 271000200): '진홍의 휘석',
    (20, 271000300): '진홍의 대휘석',
    (20, 271000400): '황등의 소휘석',
    (20, 271000500): '황등의 휘석',
    (20, 271000600): '황등의 대휘석',
    (20, 271000700): '청람의 소휘석',
    (20, 271000800): '청람의 휘석',
    (20, 271000900): '청람의 대휘석',
    (20, 271001000): '벽록의 소휘석',
    (20, 271001100): '벽록의 휘석',
    (20, 271001200): '벽록의 대휘석',
    (20, 271001300): '설백의 소휘석',
    (20, 271001400): '설백의 휘석',
    (20, 271001500): '설백의 대휘석',
    (20, 271001600): '자곤의 소휘석',
    (20, 271001700): '자곤의 휘석',
    (20, 271001800): '자곤의 대휘석',
    (20, 290050400): '신마 결정',
    (20, 290050500): '신마왕 결정',
    (20, 290060000): '요정왕의 밀서',
    (20, 290060100): '낙원의 환홍화',
    (20, 290060200): '재화의 봉신주',
    (20, 290060300): '신수의 극채각',
    (20, 290060400): '종언의 예언서',
    (20, 293000100): '천상의 구슬',
    (20, 900000001): 'ALL 휘원',
    (20, 1209002045): '라피스 레플리카 (파멸의 환수)',
    (21, 409048000): '환영의 영혼',
    (21, 409062400): '정옥의 반지',
    (23, 50): '레어 소환 티켓',
    (23, 70): '★4+ 확정 소환 티켓',
    (23, 100): '행동력 회복약 10',
    (23, 160): 'EX 소환 티켓',
    (23, 170): '★4+ EX 소환 티켓',
    (23, 180): '★5 확정 EX 소환 티켓',
    (23, 260): '셀렉트 소환 티켓',
}


def build_standard_boxes(valid_set):
    def make_entry(kind, iid, copies, count=1, featured=False, affinity=None, label=''):
        assert f'{kind}:{iid}' in valid_set, f'Invalid reward id {kind}:{iid}'
        row = {'kind': kind, 'id': iid, 'count': count}
        if affinity:
            row['affinity_points'] = affinity
        return {'reward': row, 'copies': copies, 'featured': featured,
                'label': REWARD_LABELS.get((kind, iid), label or f'{kind}:{iid}')}

    # Guaranteed valid JP rewards matching destruction_boxes() 5-stage structure
    pots = [905000104, 900000301, 900001301, 900002301, 900003301, 900004301, 900005301]
    materials = [290050500, 290060100, 290060300, 290060000, 290060200, 290060400]
    forticite = [[271000100 + (colour * 3 + tier) * 100 for colour in range(6)] for tier in range(3)]
    # Pick a valid rare reward for box 1/2 featured slot (JP EX ticket IDs: 160, 170, 180)
    # 160 = EX ticket, 170 = 4*+ EX ticket, 180 = 5*+ EX ticket, 106211340 = Super Trust Moogle ticket
    feat_ticket_1 = 160 if f'23:160' in valid_set else 50
    feat_ticket_2 = 180 if f'23:180' in valid_set else 70
    stmr_ticket = 106211340 if f'20:106211340' in valid_set else 106200100

    counts = [
        (3, 3, 7, 3, 0, 21, 6, 0, 14, 14),
        (10, 5, 4, 3, 0, 20, 5, 0, 13, 13),
        (10, 10, 7, 6, 0, 37, 15, 1, 13, 13),
        (10, 10, 5, 11, 10, 30, 15, 2, 16, 16),
        (10, 10, 4, 8, 10, 30, 15, 4, 14, 14),
    ]
    boxes = []
    for idx, values in enumerate(counts):
        burst, other, snaps, towers, cactuars, t1, t2, t3, material, crystal = values
        box = []
        if idx == 0:
            box += [
                make_entry(23, feat_ticket_1, 3, featured=True, label='레어 소환 티켓'),
                make_entry(20, stmr_ticket, 2, featured=True, label='STMR 교환 티켓'),
            ]
        elif idx == 1:
            box += [
                make_entry(23, feat_ticket_1, 5, featured=True, label='레어 소환 티켓'),
                make_entry(20, stmr_ticket, 2, featured=True, label='STMR 교환 티켓'),
            ]
        else:
            box += [
                make_entry(23, feat_ticket_2, 4 if idx == 4 else 1, featured=True, label='확정 소환 티켓'),
                make_entry(20, stmr_ticket, 2, featured=True, label='STMR 교환 티켓'),
            ]
        if idx < 2:
            box.append(make_entry(23, 180, 1, label='★5 확정 EX 소환 티켓'))
        if idx:
            moogle_id = 904000105 if idx == 4 else 904000104
            aff = ['100' if idx == 4 else '50', '']
            box.append(make_entry(10, moogle_id, [0, 1, 3, 5, 5][idx], affinity=aff, label='트러스트 모그리'))
        if idx == 4:
            box.append(make_entry(23, 170, 3, label='4★+ EX 소환 티켓'))
        for n, uid in enumerate(pots):
            if f'10:{uid}' in valid_set:
                box.append(make_entry(10, uid, burst if n == 0 else other, label='스탯 포트'))
        box.append(make_entry(10, 900010401, snaps, label='길 스내퍼'))
        box.append(make_entry(10, 900010501, towers, label='길 스내퍼 타워'))
        if cactuars:
            box.append(make_entry(10, 900020401, cactuars, label='맥스 킹 메탈 미니투아'))
        for tier, qty in enumerate((t1, t2, t3)):
            if qty:
                for iid in forticite[tier]:
                    if f'20:{iid}' in valid_set:
                        box.append(make_entry(20, iid, qty, label='강화 소재'))
        for iid in materials:
            if f'20:{iid}' in valid_set:
                box.append(make_entry(20, iid, material, label='각성 소재'))
        if f'20:290050400' in valid_set:
            box.append(make_entry(20, 290050400, crystal, label='신수정'))
        boxes.append(box)

    # Infinite repeat reward pool after box 5
    pool_labels = dict(REWARD_LABELS)
    common = [
        (10, 900010501, 1),
        (20, 106200100, 1),
        (20, 106211240, 1),
        (23, 100, 1),
    ] + [(20, iid, 1) for tier in forticite for iid in tier if f'20:{iid}' in valid_set]
    common = [c for c in common if f'{c[0]}:{c[1]}' in valid_set]
    units = [
        (10, 900020401, 1, None),
        (10, 904000101, 1, ['10', '']),
        (10, 904000104, 1, ['50', '']),
        (10, 904000105, 1, ['100', '']),
    ]
    units = [u for u in units if f'{u[0]}:{u[1]}' in valid_set]
    rare = [(23, 50, 1), (23, 70, 1), (20, stmr_ticket, 1), (20, 900000001, 1), (20, 293000100, 1)]
    rare = [r for r in rare if f'{r[0]}:{r[1]}' in valid_set]
    standard = []
    for k, iid, cnt in common:
        standard.append({'kind': k, 'id': iid, 'count': cnt, 'rate': round(0.8 / len(common), 6),
                         'label': pool_labels.get((k, iid), f'{k}:{iid}')})
    for k, iid, cnt, aff in units:
        row = {'kind': k, 'id': iid, 'count': cnt, 'rate': round(0.19 / len(units), 6),
               'label': pool_labels.get((k, iid), f'{k}:{iid}')}
        if aff:
            row['affinity_points'] = aff
        standard.append(row)
    for k, iid, cnt in rare:
        standard.append({'kind': k, 'id': iid, 'count': cnt, 'rate': round(0.01 / len(rare), 6),
                         'label': pool_labels.get((k, iid), f'{k}:{iid}')})
    return boxes, standard


def build_destruction_boxes_override(valid_set):
    """6370 (The Power of Destruction) 5-stage wiki pool filtered/mapped to valid JP IDs."""
    def pick(kind, iid, fallbacks=()):
        if f'{kind}:{iid}' in valid_set:
            return kind, iid
        for fk, fi in fallbacks:
            if f'{fk}:{fi}' in valid_set:
                return fk, fi
        return None

    def make_entry(kind, iid, copies, count=1, featured=False, affinity=None, label='', fallbacks=()):
        picked = pick(kind, iid, fallbacks)
        if picked is None:
            return None
        pk, pi = picked
        row = {'kind': pk, 'id': pi, 'count': count}
        if affinity:
            row['affinity_points'] = affinity
        return {'reward': row, 'copies': copies, 'featured': featured,
                'label': REWARD_LABELS.get((pk, pi), label or f'{pk}:{pi}')}

    pots = [905000104, 900000301, 900001301, 900002301, 900003301, 900004301, 900005301]
    materials = [290050500, 290060100, 290060300, 290060000, 290060200, 290060400]
    forticite = [[271000100 + (colour * 3 + tier) * 100 for colour in range(6)] for tier in range(3)]
    counts = [
        (3, 3, 7, 3, 0, 21, 6, 0, 14, 14),
        (10, 5, 4, 3, 0, 20, 5, 0, 13, 13),
        (10, 10, 7, 6, 0, 37, 15, 1, 13, 13),
        (10, 10, 5, 11, 10, 30, 15, 2, 16, 16),
        (10, 10, 4, 8, 10, 30, 15, 4, 14, 14),
    ]
    boxes = []
    for index, values in enumerate(counts):
        burst, other, snaps, towers, cactuars, t1, t2, t3, material, crystal = values
        raw = [make_entry(20, 1209002045, 1, count=400, featured=True,
                          label='파멸의 힘 기념 코인', fallbacks=((20, 106200100),))]
        if index == 0:
            raw += [
                make_entry(21, 409048000, 1, featured=True, label='파멸의 힘 장비 I',
                           fallbacks=((23, 160), (23, 50))),
                make_entry(23, 160, 3, featured=True, label='EX 소환 티켓',
                           fallbacks=((23, 50),)),
            ]
        elif index == 1:
            raw += [
                make_entry(21, 409062400, 1, featured=True, label='파멸의 힘 장비 II',
                           fallbacks=((23, 160), (23, 50))),
                make_entry(23, 160, 5, featured=True, label='EX 소환 티켓',
                           fallbacks=((23, 50),)),
            ]
        else:
            raw += [
                make_entry(23, 180, 4 if index == 4 else 1, featured=True,
                           label='★5 EX 소환 티켓', fallbacks=((23, 70),)),
            ]
        raw += [
            make_entry(20, 106211340, 2, label='STMR 교환 티켓', fallbacks=((20, 106200100),)),
            make_entry(23, 160, 1, label='EX 소환 티켓', fallbacks=((23, 50),)),
        ]
        if index < 2:
            raw.append(make_entry(23, 180, 1, label='★5 확정 EX 소환 티켓'))
        if index:
            raw.append(make_entry(10, 904000105 if index == 4 else 904000104,
                                  [0, 1, 3, 5, 5][index],
                                  affinity=['100' if index == 4 else '50', ''],
                                  label='트러스트 모그리'))
        if index == 4:
            raw.append(make_entry(23, 170, 3, label='4★+ EX 소환 티켓'))
        for n, uid in enumerate(pots):
            raw.append(make_entry(10, uid, burst if n == 0 else other, label='스탯 포트'))
        raw.append(make_entry(10, 900010401, snaps, label='길 스내퍼'))
        raw.append(make_entry(10, 900010501, towers, label='길 스내퍼 타워'))
        if cactuars:
            raw.append(make_entry(10, 900020401, cactuars, label='맥스 킹 메탈 미니투아'))
        for tier, qty in enumerate((t1, t2, t3)):
            if qty:
                for iid in forticite[tier]:
                    raw.append(make_entry(20, iid, qty, label='강화 소재'))
        for iid in materials:
            raw.append(make_entry(20, iid, material, label='각성 소재'))
        raw.append(make_entry(20, 290050400, crystal, label='신수정'))
        boxes.append([e for e in raw if e is not None])
    return boxes


def main():
    sys.path.insert(0, str(ENGINE_APP))
    sys.path.insert(0, str(OVERLAY))

    mst_dir = RC4_SRC / 'build' / 'out' / 'jp_offline' / 'engine' / 'static' / 'mst_decoded'
    if mst_dir.exists():
        import player_state as ps
        ps.MST_DIR = str(mst_dir)

    valid_raw = json.loads(VALID_IDS_PATH.read_text(encoding='utf-8'))
    valid_map = valid_raw.get('kinds', valid_raw) if isinstance(valid_raw, dict) else {}
    valid_set = set()
    if isinstance(valid_map, dict):
        for k, vals in valid_map.items():
            if k in ('10', '20', '21', '22', '23', '24', '25', '26', '27', '50'):
                for v in vals:
                    valid_set.add(f'{k}:{v}')
            elif k == 'item':
                for v in vals:
                    valid_set.add(f'20:{v}')
            elif k == 'unit':
                for v in vals:
                    valid_set.add(f'10:{v}')
            elif k == 'equip':
                for v in vals:
                    valid_set.add(f'21:{v}')
            elif k == 'materia':
                for v in vals:
                    valid_set.add(f'22:{v}')
            elif k == 'important':
                for v in vals:
                    valid_set.add(f'23:{v}')
            elif k == 'items':
                for v in vals:
                    valid_set.add(f'20:{v}')
            elif k == 'units':
                for v in vals:
                    valid_set.add(f'10:{v}')
            elif k == 'equips':
                for v in vals:
                    valid_set.add(f'21:{v}')
            elif k == 'materias':
                for v in vals:
                    valid_set.add(f'22:{v}')
            elif k == 'importants':
                for v in vals:
                    valid_set.add(f'23:{v}')
    if not valid_set:
        raise RuntimeError(f'Could not parse valid_ids keys: {list(valid_raw.keys())[:10]}')

    # Load jp_compat without triggering full engine patches
    import jp_compat
    raid_names = dict(jp_compat.JP_RAID_NAMES)

    # Load raid coin patch names & jp_event_art.json
    coin_patch_names = {}
    if RAID_COIN_PATCH_PATH.exists():
        patch_doc = json.loads(RAID_COIN_PATCH_PATH.read_text(encoding='utf-8'))
        for prow in patch_doc.get('rows', []):
            coin_patch_names[int(prow['id'])] = clean_ko_text(prow['name'])

    event_art_doc = json.loads(EVENT_ART_PATH.read_text(encoding='utf-8'))
    ev_by_area = event_art_doc.get('by_area') or {}
    ev_art_dict = event_art_doc.get('art') or {}

    jp_kana_re = re.compile(r'[\u3040-\u30ff]')

    # Collect GL 74 + JP extra 48 (with raw raid_coin)
    gl_doc = json.loads(RAID_ARCHIVE_PATH.read_text(encoding='utf-8'))
    gl_events = gl_doc if isinstance(gl_doc, list) else gl_doc.get('events', gl_doc.get('raids', []))
    by_eid = {}
    for ev in gl_events:
        eid = str(ev['event_id'])
        by_eid[eid] = {
            'event_id': eid,
            'en_name': str(ev.get('name') or ''),
            'ko_name': raid_names.get(eid) or str(ev.get('name') or f'레이드 {eid}'),
            'raw_coin': ev.get('raid_coin'),
            'source': 'gl',
        }
    jp_extra = jp_compat._jp_extra_raid_index()
    if isinstance(jp_extra, tuple) and len(jp_extra) >= 2:
        jp_iter = jp_extra[1].values()
    elif isinstance(jp_extra, dict):
        jp_iter = jp_extra.values()
    else:
        jp_iter = ()
    for ev in jp_iter:
        if not isinstance(ev, dict):
            continue
        eid_s = str(ev.get('event_id') or '')
        if eid_s and eid_s not in by_eid:
            by_eid[eid_s] = {
                'event_id': eid_s,
                'en_name': str(ev.get('name') or ''),
                'ko_name': raid_names.get(eid_s) or str(ev.get('name') or f'레이드 {eid_s}'),
                'raw_coin': ev.get('raid_coin'),
                'source': 'jp',
            }

    raids = [by_eid[k] for k in sorted(by_eid.keys(), key=lambda x: int(x) if x.isdigit() else 999999)]
    print(f'Collected {len(raids)} raids (GL={sum(1 for r in raids if r["source"]=="gl")}, JP={sum(1 for r in raids if r["source"]=="jp")})')

    # Disambiguate duplicate Korean raid titles
    name_counts = {}
    for r in raids:
        base_name = r['ko_name']
        cnt = name_counts.get(base_name, 0) + 1
        name_counts[base_name] = cnt
        if cnt == 2:
            r['ko_name'] = f'{base_name} (복각)'
        elif cnt > 2:
            r['ko_name'] = f'{base_name} (복각 {cnt - 1})'

    # Load optional overrides
    overrides = {}
    if OVERRIDES_PATH.exists():
        overrides = json.loads(OVERRIDES_PATH.read_text(encoding='utf-8'))

    # Load art registries and ensure idempotency by removing existing raid_box_ entries
    banner_art = json.loads(BANNER_ART_PATH.read_text(encoding='utf-8'))
    art_map = banner_art.setdefault('art', {})
    prev_raid_box_keys = {
        k for k, v in art_map.items()
        if isinstance(v, dict) and 'raid_box_' in str(v.get('path', ''))
    }
    for k in prev_raid_box_keys:
        del art_map[k]
    art_dims = json.loads(ART_DIMS_PATH.read_text(encoding='utf-8'))
    dims_map = dict(art_dims.get('dims') or {})
    by_size = dict(art_dims.get('by_size') or {})
    for k in prev_raid_box_keys:
        dims_map.pop(k, None)
    for sk in [sk for sk, sv in by_size.items() if isinstance(sv, dict) and sv.get('name') in prev_raid_box_keys]:
        del by_size[sk]
    gacha_art = json.loads(GACHA_ART_PATH.read_text(encoding='utf-8'))
    authored_keys = set()
    if GACHA_AUTHORED_PATH.exists():
        auth_doc = json.loads(GACHA_AUTHORED_PATH.read_text(encoding='utf-8'))
        for b in (auth_doc.get('banners') if isinstance(auth_doc, dict) else auth_doc) or []:
            if isinstance(b, dict):
                a = b.get('art') or {}
                if a.get('banner'):
                    authored_keys.add(str(a['banner']))
                if a.get('detail_banner'):
                    authored_keys.add(str(a['detail_banner']))

    # Existing used keys & sizes excluding our own raid_box_* entries (already stripped above)
    used_keys = set(art_map.keys()) | authored_keys | set(dims_map.keys())
    used_sizes = {
        int(v['size']) for k, v in art_map.items()
        if isinstance(v, dict) and v.get('size')
    } | {int(sk) for sk in by_size.keys() if str(sk).isdigit()}

    # Index Discord JP gacha dump using make_jp_art_dims exact/exif + IHDR helpers
    sys.path.insert(0, str(RC4_SRC / 'build'))
    import make_jp_art_dims as mjd
    assert DISCORD_GACHA_DIR.is_dir(), f'Missing Discord JP gacha dump: {DISCORD_GACHA_DIR}'
    discord_idx = {}
    for p in DISCORD_GACHA_DIR.rglob('*.png'):
        try:
            fsz = p.stat().st_size
        except OSError:
            continue
        norm = mjd.DISCORD_HASH_RE.sub('', p.name)
        discord_idx.setdefault(norm, []).append(('jp_discord_exact', fsz, p))

    # Collect unused, collision-free jp_discord_exact / jp_discord_exif measured candidates
    list_dim_rank = {
        (640, 320): 0,
        (640, 392): 1,
        (640, 286): 2,
        (640, 460): 3,
        (640, 170): 4,
    }
    list_candidates = []
    detail_candidates = []
    for k, meta in sorted(gacha_art.items()):
        if not (k.startswith('gacha_') and k.endswith('.png')):
            continue
        if k in used_keys:
            continue
        sz = int(meta.get('size') or 0)
        if sz <= 0 or sz in used_sizes:
            continue
        d = mjd.resolve_jp_exact(k, sz, discord_idx)
        if d is None:
            continue
        pw, ph, src = d
        cpk = str(meta.get('cpk') or 'gacha1')
        src_rank = 0 if src == 'jp_discord_exact' else 1
        if pw == 640:
            list_candidates.append((list_dim_rank.get((pw, ph), 99), src_rank, k, sz, pw, ph, cpk, src))
        elif (pw, ph) == (626, 186):
            detail_candidates.append((src_rank, k, sz, pw, ph, cpk, src))

    list_candidates.sort()
    detail_candidates.sort()
    seen_sz = set()
    chosen_list = []
    need_list = len(raids) + len(RAID_FOLDERS)
    for _dr, _sr, k, sz, pw, ph, cpk, src in list_candidates:
        if sz in seen_sz:
            continue
        seen_sz.add(sz)
        chosen_list.append((k, sz, pw, ph, cpk, src))
        if len(chosen_list) >= need_list:
            break
    assert len(chosen_list) == need_list, f'Need {need_list} w==640 Discord JP keys, got {len(chosen_list)}'

    # Verify 1:1 partition of all raid events into RAID_FOLDERS
    parent_by_eid = {}
    folder_tab_by_eid = {}
    for fid, _fname, ftab, _ftitle, _fsub, feids in RAID_FOLDERS:
        for feid in feids:
            assert feid not in parent_by_eid, f'Duplicate event_id {feid} in RAID_FOLDERS'
            parent_by_eid[feid] = fid
            folder_tab_by_eid[feid] = ftab
    raid_eid_set = {r['event_id'] for r in raids}
    assert set(parent_by_eid.keys()) == raid_eid_set, (
        f'RAID_FOLDERS mismatch: missing={sorted(raid_eid_set - set(parent_by_eid.keys()))}, '
        f'extra={sorted(set(parent_by_eid.keys()) - raid_eid_set)}'
    )

    detail_picked = None
    for _sr, k, sz, pw, ph, cpk, src in detail_candidates:
        if sz in seen_sz:
            continue
        detail_picked = (k, sz, pw, ph, cpk, src)
        break
    assert detail_picked is not None, 'No unused (626, 186) Discord JP key available for detail banner'

    detail_key, detail_sz, detail_w, detail_h, detail_cpk, detail_src = detail_picked
    detail_png = BANNER_KO_DIR / 'raid_box_detail.png'
    render_detail_banner(detail_png, size=(626, 184))

    # Update art_map and jp_art_dims for detail banner
    art_map[detail_key] = {
        'path': 'exvius/data/static/client/files/ko/vortex_banner/raid_box_detail.png',
        'size': detail_sz,
        'cpk': detail_cpk,
    }
    dims_map[detail_key] = {'w': detail_w, 'h': detail_h, 'src': detail_src}
    by_size[str(detail_sz)] = {'w': detail_w, 'h': detail_h, 'name': detail_key}

    std_boxes, std_pool = build_standard_boxes(valid_set)
    # Attach 6370 wiki pool override if not already provided
    overrides.setdefault('6370', {})
    if 'boxes' not in overrides['6370']:
        overrides['6370']['boxes'] = build_destruction_boxes_override(valid_set)

    manifest_entries = []
    tab_counts = {0: 0, 1: 0, 2: 0}
    total_png_bytes = detail_png.stat().st_size
    max_png_bytes = detail_png.stat().st_size
    max_png_name = detail_png.name
    art_src_counts = {}
    art_by_file = {}
    src_art_by_eid = {}
    name_by_eid = {}

    for i, r in enumerate(raids):
        eid = r['event_id']
        ko_name = r['ko_name']
        en_name = r['en_name']
        tab = classify_tab(eid, ko_name, en_name)
        tab_counts[tab] += 1
        banner_id = BASE_BANNER_ID + i
        box_base_id = BASE_BOX_ID + i * 10
        assert banner_id * 10 + 1 < 2**31
        assert (box_base_id + 4) * 1000 + 999 < 2**31

        # Determine coin_id & coin_name_ko (identical to jp_compat.raid_coin_id_for_event)
        coin_id = int(jp_compat.raid_coin_id_for_event(eid, r.get('raw_coin')))
        if coin_id in coin_patch_names:
            coin_name_ko = coin_patch_names[coin_id]
        elif coin_id == COMMON_RAID_COIN_ID:
            coin_name_ko = '모그리 왕 레이드 코인'
        elif coin_id in JP_RAID_COIN_NAMES_KO:
            coin_name_ko = JP_RAID_COIN_NAMES_KO[coin_id]
        else:
            raise RuntimeError(f'Missing Korean coin name for event={eid}, coin_id={coin_id}')
        assert coin_name_ko and not jp_kana_re.search(coin_name_ko), f'Invalid coin_name_ko: {eid} {coin_id} {coin_name_ko}'
        assert '\u30fb' not in coin_name_ko and '\u3000' not in coin_name_ko, f'Dirty char in coin_name_ko: {coin_name_ko}'

        # Resolve official decoded banner
        art_source, src_art_path = resolve_raid_art(eid, ev_by_area, ev_art_dict)
        src_art_by_eid[eid] = src_art_path
        name_by_eid[eid] = ko_name
        assert folder_tab_by_eid[eid] == tab, f'Tab mismatch for {eid}: folder={folder_tab_by_eid[eid]} vs raid={tab}'
        if art_source:
            bucket = art_source.split('/', 1)[0]
            art_src_counts[bucket] = art_src_counts.get(bucket, 0) + 1
            art_by_file.setdefault(art_source, []).append(eid)
        else:
            art_src_counts['fallback'] = art_src_counts.get('fallback', 0) + 1

        list_key, list_sz, list_w, list_h, list_cpk, list_src = chosen_list[i]
        png_path = BANNER_KO_DIR / f'raid_box_{eid}.png'
        gen_title = GL_RAID_TITLE_OVERRIDES.get(eid) if art_source == 'generated_gl_raid_title' else None
        render_list_banner(
            png_path, ko_name, tab,
            src_art_path=src_art_path,
            coin_id=coin_id,
            coin_name_ko=coin_name_ko,
            is_rerun=(eid in RERUN_MAP),
            size=(640, 320),
            generated_title_ko=gen_title,
        )
        fsize = png_path.stat().st_size
        total_png_bytes += fsize
        if fsize > max_png_bytes:
            max_png_bytes = fsize
            max_png_name = png_path.name

        art_map[list_key] = {
            'path': f'exvius/data/static/client/files/ko/vortex_banner/raid_box_{eid}.png',
            'size': list_sz,
            'cpk': list_cpk,
        }
        dims_map[list_key] = {'w': list_w, 'h': list_h, 'src': list_src}
        by_size[str(list_sz)] = {'w': list_w, 'h': list_h, 'name': list_key}

        ov = overrides.get(eid) or {}
        ov_boxes = ov.get('boxes')
        ov_pool = ov.get('reward_pool')
        boxes = ov_boxes if ov_boxes is not None else std_boxes
        reward_pool = ov_pool if ov_pool is not None else std_pool

        # Validate every reward id in boxes & reward_pool
        for box in boxes:
            for ent in box:
                rw = ent['reward']
                assert f'{rw["kind"]}:{rw["id"]}' in valid_set, f'Invalid box reward {rw} in {eid}'
        for rw in reward_pool:
            assert f'{rw["kind"]}:{rw["id"]}' in valid_set, f'Invalid pool reward {rw} in {eid}'

        entry = {
            'event_id': eid,
            'banner_id': banner_id,
            'parent_id': parent_by_eid[eid],
            'detail_id': banner_id * 10 + 1,
            'box_base_id': box_base_id,
            'name': ko_name,
            'en_name': en_name,
            'tab': tab,
            'coin_id': coin_id,
            'coin_name_ko': coin_name_ko,
            'art_source': art_source or 'fallback',
            'standin_banner': list_key,
            'detail_banner': detail_key,
            'size': list_sz,
            'detail_size': detail_sz,
            'png': f'banner_ko/raid_box_{eid}.png',
        }
        if ov_boxes is not None:
            entry['boxes'] = ov_boxes
        if ov_pool is not None:
            entry['reward_pool'] = ov_pool
        manifest_entries.append(entry)

    # Build 27 2-tier folder banners
    manifest_folders = []
    folder_png_paths = []
    for f_idx, (fid, fname, ftab, ftitle, fsub, feids) in enumerate(RAID_FOLDERS):
        rep_art = None
        for feid in feids:
            if src_art_by_eid.get(feid) is not None:
                rep_art = src_art_by_eid[feid]
                break
        preview_names = [name_by_eid[feid] for feid in feids]
        fpng = BANNER_KO_DIR / fname
        tier1_src = RAID_1TIER_KO_DIR / fname
        if tier1_src.exists():
            with Image.open(tier1_src) as raw:
                src = raw.convert('RGB').resize((640, 320), Image.Resampling.LANCZOS)
            q = src.quantize(colors=256, method=Image.Quantize.FASTOCTREE,
                             dither=Image.Dither.FLOYDSTEINBERG)
            fpng.parent.mkdir(parents=True, exist_ok=True)
            q.save(fpng, optimize=True)
            clean_prev = [clean_ko_text(n) for n in preview_names if clean_ko_text(n)]
            shown = clean_prev[:3]
            extra = len(clean_prev) - len(shown)
            preview_str = ' · '.join(shown) + (f' 외 {extra}종' if extra > 0 else '')
        else:
            preview_str = render_folder_banner(
                fpng, ftitle, ftab, len(feids), preview_names,
                subtitle=fsub, src_art_path=rep_art, size=(640, 320),
            )
        folder_png_paths.append(fpng)
        ffsize = fpng.stat().st_size
        total_png_bytes += ffsize
        if ffsize > max_png_bytes:
            max_png_bytes = ffsize
            max_png_name = fpng.name

        fkey, fsz, fw, fh, fcpk, fsrc = chosen_list[len(raids) + f_idx]
        art_map[fkey] = {
            'path': f'exvius/data/static/client/files/ko/vortex_banner/{fname}',
            'size': fsz,
            'cpk': fcpk,
        }
        dims_map[fkey] = {'w': fw, 'h': fh, 'src': fsrc}
        by_size[str(fsz)] = {'w': fw, 'h': fh, 'name': fkey}

        manifest_folders.append({
            'banner_id': fid,
            'detail_id': 980500000 + f_idx,
            'title': ftitle,
            'subtitle': fsub,
            'tab': ftab,
            'event_ids': list(feids),
            'count': len(feids),
            'standin_banner': fkey,
            'detail_banner': detail_key,
            'size': fsz,
            'detail_size': detail_sz,
            'png': f'banner_ko/{fname}',
            'preview': preview_str,
        })

    render_folders_sheet(folder_png_paths, FOLDERS_SHEET_PATH)
    print(f'Wrote visual QA sheet: {FOLDERS_SHEET_PATH} ({len(folder_png_paths)} folders)')

    dup_art = {k: v for k, v in sorted(art_by_file.items()) if len(v) > 1}
    print(f'Art source counts: {art_src_counts}')
    print(f'Duplicate art files ({len(dup_art)}): {dup_art}')
    print(f'Max PNG: {max_png_name} ({max_png_bytes:,} bytes)')

    art_dims['dims'] = dims_map
    art_dims['by_size'] = by_size
    ART_DIMS_PATH.write_text(json.dumps(art_dims, ensure_ascii=False, indent=0, sort_keys=True) + '\n', encoding='utf-8')
    BANNER_ART_PATH.write_text(json.dumps(banner_art, ensure_ascii=False, indent=1) + '\n', encoding='utf-8')
    manifest = {
        'version': 3,
        'count': len(manifest_entries),
        'folder_count': len(manifest_folders),
        'tab_counts': {str(k): v for k, v in tab_counts.items()},
        'common_coin_id': COMMON_RAID_COIN_ID,
        'coin_cost': 400,
        'detail_banner': detail_key,
        'detail_png': 'banner_ko/raid_box_detail.png',
        'default_boxes': std_boxes,
        'default_reward_pool': std_pool,
        'folders': manifest_folders,
        'entries': manifest_entries,
    }
    MANIFEST_PATH.write_text(json.dumps(manifest, ensure_ascii=False), encoding='utf-8')
    print(f'Wrote {MANIFEST_PATH} ({len(manifest_folders)} folders, {len(manifest_entries)} entries, tabs={tab_counts})')
    print(f'Total PNG bytes: {total_png_bytes:,} ({total_png_bytes / 1024:.1f} KB)')


if __name__ == '__main__':
    main()
