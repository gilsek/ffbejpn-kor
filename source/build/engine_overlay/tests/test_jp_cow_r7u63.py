"""r7u63: 940007 official GL two-column cards + despair texts/icons + pill.

Measured ground truth:
- layout_moralepageabilities.csv (in tfa_cow.cpk): monster card
  19,59,290,103 monster_ability_btn1.png; player card 328,58,290,103
  button_item1.png; icon slots 91x91; name/desc labels right of icon.
- layout_moralepagetriggers.csv: 조건 (24,75,350) / 사기 변화 (430,75,180).
- layout_moralebar.csv: frame 0,-7,640,70; fills x=32 w=575 h=70;
  centre marker; % labels at x=44 (monster) and x=569 (player).
- layout_tfa_dungeon_640x1136.csv: point plate 22,543,468,48 with title
  slot 50,554,125,21; rank plate 22,601,468,48 title 50,612,125,21 (same
  plate-relative y offset 11 -> vertical centres aligned).
- quest_plate_raid_ranking.png (JP quest2.plist, 468x48 @2,501): the left
  silver hexagon pill spans sprite x=0..176 (flat inner ~10..166).
- F_ABILITY_MST.ndjson.global 0HUPxDf1 -> F_ICON_MST.ndjson.global
  qtkvrS60 gives the 54 Morale Action icon files (13 unique non-empty).
- tfa.plist frames: morale_bg.png 640x419, monster_ability_btn1.png
  306x108, moralebar_frame.png 640x70, moralebar_red/blue.png 575x70.
"""
import io
import plistlib
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
RFM = ROOT / 'build/static_patch/src/jp_cow_rfm.inc'
COW_C = ROOT / 'build/static_patch/src/jp_cow.c'
MORALE = ROOT / 'build/static_patch/src/jp_morale.c'
MST = ROOT / 'build/static_patch/src/morale_mst_data.h'
EXVKR = ROOT / 'build/static_patch/src/exvkr.h'
COW_CPK = ROOT / 'build/out/cow_ref/tfa_cow.cpk'

sys.path.insert(0, str(ROOT / 'build'))
sys.path.insert(0, str(ROOT / 'tools'))

DESPAIR14 = (915769, 915770, 915924, 915926, 915927, 915968, 915969, 916049,
             916116, 916124, 916530, 916593, 916594, 916595)
DESPAIR13 = tuple(d for d in DESPAIR14 if d != 915924)


def _dec(s):
    b = bytearray()
    i = 0
    while i < len(s):
        if s[i] == '\\' and i + 3 < len(s) + 0 and i + 4 <= len(s) and s[i + 1] == 'x':
            b.append(int(s[i + 2:i + 4], 16))
            i += 4
        else:
            b.extend(s[i].encode('utf-8'))
            i += 1
    return b.decode('utf-8', errors='replace')


def _cpk_members():
    import port_gl_units as pgu
    _h, members, _b = pgu.read_cpk(COW_CPK.read_bytes())
    bodies = {}
    for m in members:
        body = m['body']
        try:
            body = pgu.crilayla_decompress(body)
        except Exception:
            pass
        bodies[f"{m['dir']}/{m['name']}" if m['dir'] else m['name']] = body
    return bodies


def _define(src, name):
    m = re.search(rf'#define {name}\s+(-?\d+(?:\.\d+)?)f', src)
    assert m, name
    return float(m.group(1))


def _fn(src, name):
    for m in re.finditer(rf'static[^\n]*\b{name}\(', src):
        tail = src[m.start():m.start() + 400]
        brace, semi = tail.find('{'), tail.find(';')
        if brace >= 0 and (semi < 0 or brace < semi):
            return src[m.start():].split('\n}\n', 1)[0]
    raise AssertionError(f'definition not found: {name}')


# ------------------------------------------------------------ despair texts

def test_despair_korean_table_covers_13_excluding_empty_skill():
    text = MST.read_text(encoding='utf-8')
    block = text.split('kMoraleDespairTexts[13]', 1)[1].split('\n};', 1)[0]
    rows = re.findall(r'\{(\d+), "((?:[^"\\]|\\.)*)", "((?:[^"\\]|\\.)*)"\}', block)
    by_id = {int(sid): (_dec(name), _dec(desc)) for sid, name, desc in rows}
    assert sorted(by_id) == sorted(DESPAIR13)
    assert 915924 not in by_id
    for sid, (name, desc) in by_id.items():
        assert name.endswith('절망'), (sid, name)
        assert desc and ('아군 전체' in desc or '적 전체' in desc or desc.startswith('아군 ')), (sid, desc)
    # spot-check the measured effects (process steps in kMoraleSkillSteps)
    assert '즉사' in by_id[915770][1]        # op35 100%
    assert '독 부여' in by_id[915926][1]     # op6 badstate 1 (poison)
    assert '아군 1명 스톱 부여' in by_id[915927][1]  # op88 badstate 9 (stop), ST oPD4yL58=1
    assert '속성 내성 -150%' in by_id[915969][1]  # op33 -150, 1T
    assert '회복 효과 90% 감소' in by_id[916116][1]  # op1019
    assert '전속성 내성 -200%' in by_id[916124][1]  # op33 -200, 2T
    assert 'MP 5000 회복' in by_id[916530][1]  # op17 on enemy party
    assert by_id[916049][1].endswith('-90% (1턴)')  # op24 cneg(-abs) @ procCommand 0x1331328
    assert by_id[916593][1].endswith('-90% (1턴)')  # op24 -90,-90,-90,-90,1,1 (same runtime effect)
    # lookup + fill wiring: despair table first, 915924 skipped, icon filled
    assert 'morale_despair_text_lookup' in text
    morale = MORALE.read_text(encoding='utf-8')
    assert 'defs[i].skill_id == 915924' in morale
    assert 'morale_despair_text_lookup(defs[i].skill_id)' in morale
    assert 'out[stored].icon_file = morale_action_icon_file(defs[i].skill_id);' in morale
    assert 'const char *icon_file;' in EXVKR.read_text(encoding='utf-8')
    # battle popup (layer 34) untouched by the new table
    detail = morale.split('int exvkr_cow_morale_detail(', 1)[1].split('\n}\n', 1)[0]
    assert 'MORALE_POPUP_LAYER' not in detail and 'morale_popup' not in detail


# ------------------------------------------------------------------- icons

def test_all_54_skill_icons_mapped_and_packed_losslessly():
    from PIL import Image
    text = MST.read_text(encoding='utf-8')
    skills = [int(v) for v in re.findall(
        r'\{(\d+), \d+, \d+, [01]\},', text.split('kMoraleActionSkills[54]', 1)[1].split('\n};', 1)[0])]
    assert len(skills) == 54
    icon_block = text.split('kMoraleActionIconFiles[54]', 1)[1].split('\n};', 1)[0]
    icons = re.findall(r'"([^"]*)"', icon_block)
    assert len(icons) == 54, icons
    by_id = dict(zip(skills, icons))
    assert by_id[915924] == ''  # Empty Skill: no icon, excluded
    assert by_id[915926] == 'ability_24.png'
    assert by_id[915769] == 'ability_14.png'
    assert by_id[915770] == 'ability_38.png'
    unique = {v for v in icons if v}
    assert len(unique) == 13, sorted(unique)
    bodies = _cpk_members()
    assert len(bodies) == 384
    for name in sorted(unique):
        assert name in bodies, name
        im = Image.open(io.BytesIO(bodies[name]))
        im.load()
        assert im.size == (112, 112), (name, im.size)
    # button_item1.png: exact JP common.plist crop, decoded by PIL
    assert 'button_item1.png' in bodies
    im = Image.open(io.BytesIO(bodies['button_item1.png']))
    im.load()
    assert im.size == (306, 108)


def test_packing_scripts_carry_the_new_assets():
    build = (ROOT / 'tools/cow_ref/build_cow_cpk.py').read_text(encoding='utf-8')
    patch = (ROOT / 'tools/cow_ref/patch_rewards_cpk.py').read_text(encoding='utf-8')
    for src in (build, patch):
        assert 'ability_%d.png' in src and 'Ver0_item1.cpk' in src
    assert 'fetch_button_item1' in patch and 'fetch_ability_icons' in patch
    assert 'ensure_morale_icons' in build


# ------------------------------------------------------------------ frames

def test_official_frames_exist_in_tfa_plist():
    bodies = _cpk_members()
    frames = plistlib.loads(bodies['image/ui/tfa/tfa.plist'])['frames']

    def wh(name):
        inner = frames[name]['frame'].strip('{}')
        _o, size = inner.split('},{')
        return tuple(int(v) for v in size.strip('{}').split(','))

    assert wh('morale_bg.png') == (640, 419)
    assert wh('monster_ability_btn1.png') == (306, 108)
    assert wh('moralebar_frame.png') == (640, 70)
    assert wh('moralebar_red.png') == (575, 70)
    assert wh('moralebar_blue.png') == (575, 70)
    assert 'mb_icon_red_pentagon.png' in frames and 'mb_icon_blue_pentagon.png' in frames


# -------------------------------------------------------------- 940007 body

def test_two_column_card_layout_geometry():
    rfm = RFM.read_text(encoding='utf-8')
    xl = _define(rfm, 'COW_MOR_CARD_XL')
    xr = _define(rfm, 'COW_MOR_CARD_XR')
    w = _define(rfm, 'COW_MOR_CARD_W')
    h = _define(rfm, 'COW_MOR_CARD_H')
    pitch = _define(rfm, 'COW_MOR_ROW_H')
    y0 = _define(rfm, 'COW_MOR_ROW_Y0')
    disc = _define(rfm, 'COW_MOR_DISCLAIM_Y')
    bot = _define(rfm, 'COW_MOR_CONTENT_BOT')
    # official columns (layout_moralepageabilities): 19 / 328, w290
    assert (xl, xr, w) == (19.0, 328.0, 290.0)
    assert xl + w < xr  # columns never overlap (309 < 328)
    assert xr + w <= 640.0
    # 5 rows fit above the disclaimer, disclaimer above the content bottom
    last_bottom = y0 + 4 * pitch + h
    assert last_bottom <= disc <= bot <= 1110.0, last_bottom
    assert disc + 42.0 <= 1136.0  # two disclaimer lines inside the screen
    body = _fn(rfm, 'cow_rfm_morale_draw_body')
    assert 'morale_bg.png' in body
    assert '"적 행동%s"' in body and '"아군 행동%s"' in body
    assert 'COW_MOR_CARD_XL' in body and 'COW_MOR_CARD_XR' in body
    assert 'g_mor_despair_cnt < 5' in body and 'g_mor_will_cnt < 5' in body


def test_card_resource_paths_follow_the_safety_rules():
    rfm = RFM.read_text(encoding='utf-8')
    row = _fn(rfm, 'cow_rfm_morale_skill_row')
    # tfa.plist frame via the sprite-frame path
    assert 'cow_rfm_spr_at("monster_ability_btn1.png"' in row
    # loose CPK-root PNGs via the image path only
    assert 'p_spr_img("button_item1.png"' in row
    assert 'p_spr_img(sk->icon_file' in row
    assert 'cow_rfm_spr_at("button_item1.png"' not in row
    assert 'cow_rfm_spr_at(sk->icon_file' not in row
    assert 'cow_rfm_spr_at("ability_' not in row
    # tabs keep the single non-NULL button guard per scene
    tabs = _fn(rfm, 'cow_rfm_morale_draw_tabs')
    assert 'g_mor_tab_btn_scene != self' in tabs
    assert 'if (g_mor59_tab_a && g_mor59_tab_b) g_mor_tab_btn_scene = self;' in tabs
    assert 'cow_label_fix' not in tabs  # no double-print over baked English
    # sub-header: slot 0x780, back to 940004 unchanged
    assert 'vt[COW_SLOT(0x780)] = (void *)cow_rfm_morale_init_subheader;' in rfm
    assert 'p_subheader(self, name.raw, 0.0f, 151.0f, 0x65, COW_RFM_TAG_BACK, 1, 0)' in rfm
    assert 'p_change_scene_id(self, COW_PARTY_SCENE_ID)' in rfm


def test_summary_block_full_bar_and_mission_banner():
    rfm = RFM.read_text(encoding='utf-8')
    init = _fn(rfm, 'cow_rfm_morale_init')
    for frame in ('moralebar_frame.png', 'moralebar_red.png', 'moralebar_blue.png'):
        assert f'cow_rfm_spr_at("{frame}"' in init, frame
    assert '575.0f' in init and '32.0f' in init  # layout_moralebar fill rect
    assert '현재 아군 사기:' in init and '적용 중인 패시브 효과:' in init
    assert '미지의 %s 단계 %d 레벨 %d' in init
    assert 'moralebar_blue_small.png' not in init  # mini bar replaced
    # body starts at/below the measured sub-header bottom (235)
    assert _define(rfm, 'COW_MOR_BG_Y') >= _define(rfm, 'COW_MOR_SUBHDR_BOT')


def test_influences_tab_two_column_table():
    rfm = RFM.read_text(encoding='utf-8')
    body = _fn(rfm, 'cow_rfm_morale_draw_body')
    assert '"조건"' in body and '"사기 변화"' in body
    assert '430.0f' in body and '180.0f' in body  # measured right column
    assert '특정 조건을 충족하면 사기 게이지가 그에 맞게 변동됩니다.' in rfm
    assert '참고: 사기 게이지 변동은 턴 종료 후 반영됩니다.' in rfm
    assert 'cow_rfm_morale_draw_disclaimer(layer);' in body


# ------------------------------------------------------------- ranking pill

def test_point_title_centered_in_silver_pill():
    cow = COW_C.read_text(encoding='utf-8')
    # fs=16 centred in the pill's flat inner area, scaled from the plate lc
    assert 'px + 10.0f * scale' in cow and '156.0f * scale' in cow
    assert 'pw / 468.0f' in cow
    assert '"개인 달성 포인트", px' in cow or '개인 달성 포인트' in cow
    row = cow.split('static void cow_ranking_row(', 1)[1].split('\n}\n', 1)[0]
    assert ', 16,' in row  # fs=16 in the point-title branch
    # measured layout (from the packed CPK): plate 22,543,468,48; title
    # slot 50,554,125,21; pill sprite x=0..176 -> screen centre 22+88=110;
    # the 156px inner rect is centred at 22+10+78=110.
    bodies = _cpk_members()
    csv = bodies['layout/tfa/layout_tfa_dungeon_640x1136.csv']
    if isinstance(csv, bytes):
        csv = csv.decode('utf-8', errors='replace')
    plate = re.search(r'22,543,468,48,0,tfa_ranking_point_plate', csv)
    ptitle = re.search(r'50,554,125,21,18,tfa_ranking_point_title', csv)
    rplate = re.search(r'22,601,468,48,0,tfa_ranking_rank_plate', csv)
    rtitle = re.search(r'50,612,125,21,18,tfa_ranking_rank_title', csv)
    assert plate and ptitle and rplate and rtitle
    # vertical centres aligned: same plate-relative y offset (11) both rows
    assert 554 - 543 == 612 - 601 == 11
    # fs16 text (~8 glyphs * 16 = 128px) fits the 156px pill inner rect
    assert 8 * 16 <= 156 < 176
