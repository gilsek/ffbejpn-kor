"""r7u62: 940007 body below the sub-header bar + no tab double-print.

Measured on device (r7u61 screenshot + logcat, read-only):
- morale59 open mid=98000018/98000022 wills=4 despairs=0 trig=7, while
  the 940007 divider/labels/mini bar drew at y=151-272, behind the
  engine sub-header bar. On the working 940005 screen that bar ends
  and the divider starts at y=323 (dark bg y=333).
- tfa.plist/common_ext2.plist in tfa_cow.cpk contain exactly the four
  mba_tab_* frames (English titles baked in) and no blank tab frame,
  so the Korean label overlay double-printed. It is removed.
- 98000018..22 carry despair_cnt=0 in morale_mst_data.h (JP
  71000101..05 also 0): the empty-boss-skills line is data-true.
"""
import plistlib
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
RFM = ROOT / 'build/static_patch/src/jp_cow_rfm.inc'
MORALE = ROOT / 'build/static_patch/src/jp_morale.c'
MST = ROOT / 'build/static_patch/src/morale_mst_data.h'
COW_CPK = ROOT / 'build/out/cow_ref/tfa_cow.cpk'

sys.path.insert(0, str(ROOT / 'build'))
sys.path.insert(0, str(ROOT / 'tools'))


def _rfm():
    return RFM.read_text(encoding='utf-8')


def _fn(src, name):
    for m in re.finditer(rf'static void {name}\(', src):
        tail = src[m.start():m.start() + 400]
        brace, semi = tail.find('{'), tail.find(';')
        if brace >= 0 and (semi < 0 or brace < semi):
            return src[m.start():].split('\n}\n', 1)[0]
    raise AssertionError(f'definition not found: {name}')


def _define(src, name):
    m = re.search(rf'#define {name}\s+(-?\d+(?:\.\d+)?)f', src)
    assert m, name
    return float(m.group(1))


def _layout():
    rfm = _rfm()
    names = ('COW_MOR_SUBHDR_BOT', 'COW_MOR_DIV_Y', 'COW_MOR_BG_Y',
             'COW_MOR_BG_H', 'COW_MOR_MISSION_Y', 'COW_MOR_PCT_Y', 'COW_MOR_BAR_Y',
             'COW_MOR_CORR_Y', 'COW_MOR_TAB_Y', 'COW_MOR_HEAD_Y',
             'COW_MOR_ROW_Y0', 'COW_MOR_ROW_H', 'COW_MOR_CARD_H',
             'COW_MOR_DISCLAIM_Y', 'COW_MOR_CONTENT_BOT')
    return {n: _define(rfm, n) for n in names}


# ------------------------------------------------------------- sub-header

def test_body_starts_below_subheader_bottom_measured_on_940005():
    rfm = _rfm()
    lay = _layout()
    # r7u63 re-measure: the 940005 divider at y=323 is that screen's content
    # top, not the sub-header bottom. The initSubHeader back button bottom
    # is measured at y=235 on device (empty blue 235-323 on 940005), so the
    # 940007 body safely starts at y=248. The 940005 divider literal itself
    # is unchanged.
    assert 'cow_rfm_spr_at("eg_web_frame_top.png", l_hdr, 0.0f, 323.0f' in rfm
    assert lay['COW_MOR_SUBHDR_BOT'] == 235.0
    assert lay['COW_MOR_DIV_Y'] >= lay['COW_MOR_SUBHDR_BOT']
    assert lay['COW_MOR_BG_Y'] > lay['COW_MOR_SUBHDR_BOT']
    # strictly descending, non-overlapping bands
    bands = [(lay['COW_MOR_DIV_Y'], 12.0), (lay['COW_MOR_MISSION_Y'], 26.0),
             (lay['COW_MOR_PCT_Y'], 30.0), (lay['COW_MOR_BAR_Y'], 70.0),
             (lay['COW_MOR_CORR_Y'], 24.0), (lay['COW_MOR_TAB_Y'], 64.0),
             (lay['COW_MOR_HEAD_Y'], 26.0)]
    for (y0, h0), (y1, _) in zip(bands, bands[1:]):
        assert y1 >= y0 + h0, (y0, h0, y1)
    assert lay['COW_MOR_ROW_Y0'] >= lay['COW_MOR_HEAD_Y'] + 26.0
    # no pre-r7u62 body-top literals left in the 940007 functions
    init = _fn(rfm, 'cow_rfm_morale_init')
    body = _fn(rfm, 'cow_rfm_morale_draw_body')
    tabs = _fn(rfm, 'cow_rfm_morale_draw_tabs')
    for stale in ('151.0f', '178.0f', '215.0f', '216.0f', '272.0f'):
        assert stale not in init, stale
    assert '40.0f, 400.0f' not in body and 'y = 436.0f' not in body
    assert '2.0f, 320.0f' not in tabs and '320.0f, 320.0f' not in tabs
    for tok in ('COW_MOR_BG_Y', 'COW_MOR_DIV_Y', 'COW_MOR_PCT_Y',
                'COW_MOR_BAR_Y', 'COW_MOR_CORR_Y'):
        assert tok in init, tok
    assert 'COW_MOR_TAB_Y' in tabs and 'COW_MOR_HEAD_Y' in body


def test_tab0_and_tab1_fit_above_content_bottom():
    rfm = _rfm()
    lay = _layout()
    bot = lay['COW_MOR_CONTENT_BOT']
    assert bot <= 1110.0
    assert lay['COW_MOR_BG_Y'] + lay['COW_MOR_BG_H'] <= 1110.0
    row_h = lay['COW_MOR_ROW_H']
    y0 = lay['COW_MOR_ROW_Y0']
    # r7u63: code increments the arithmetic relies on
    body = _fn(rfm, 'cow_rfm_morale_draw_body')
    assert body.count('y += 30.0f;') >= 2  # r7u64: KO row, trigger rows (passive dup removed)
    assert 'y += 38.0f;' not in body       # r7u64: duplicate passive block deleted
    # tab 0: two columns of at most 5 cards (pitch row_h, card height
    # COW_MOR_CARD_H); last bottom must stay above the disclaimer.
    assert 'g_mor_will_cnt < 5' in body and 'g_mor_despair_cnt < 5' in body
    worst0 = y0 + 4 * row_h + lay['COW_MOR_CARD_H']
    assert worst0 <= lay['COW_MOR_DISCLAIM_Y'] <= bot, worst0
    # tab 1: trigger rows bounded by the mission table (max 8 rules,
    # KO row skipped in the loop, drawn explicitly instead).
    rows = re.findall(r'\{\d+, \d+, -?\d+, \d+, \d+, \d+, (\d+), \d+, \d+, \d+, \d+, 0x',
                      MST.read_text(encoding='utf-8'))
    assert rows and max(int(v) for v in rows) <= 8
    worst1 = y0 + 30.0 + 8 * 30.0  # r7u64: KO row + trigger rows, no passive block
    assert worst1 <= lay['COW_MOR_DISCLAIM_Y'], worst1


# ------------------------------------------------------------------- tabs

def test_no_korean_overlay_on_baked_english_tab_frames():
    tabs = _fn(_rfm(), 'cow_rfm_morale_draw_tabs')
    assert 'cow_label_fix' not in tabs
    assert '"사기 행동"' not in tabs and '"영향"' not in tabs
    for frame in ('mba_tab_abilities_on.png', 'mba_tab_abilities_off.png',
                  'mba_tab_triggers_on.png', 'mba_tab_triggers_off.png'):
        assert frame in tabs, frame


def test_tfa_sheets_have_no_blank_tab_frame():
    import port_gl_units as pgu
    _h, members, _b = pgu.read_cpk(COW_CPK.read_bytes())
    bodies = {}
    for m in members:
        body = m['body']
        try:
            body = pgu.crilayla_decompress(body)
        except Exception:
            pass
        bodies[f"{m['dir']}/{m['name']}"] = body
    tab_frames = set()
    for key in ('image/ui/tfa/tfa.plist', 'image/ui/common/common_ext2.plist'):
        frames = plistlib.loads(
            bodies[key] if isinstance(bodies[key], bytes)
            else bodies[key].encode()).get('frames', {})
        tab_frames.update(n for n in frames if 'tab' in n.lower())
    assert tab_frames == {
        'mba_tab_abilities_on.png', 'mba_tab_abilities_off.png',
        'mba_tab_triggers_on.png', 'mba_tab_triggers_off.png'}


# ---------------------------------------------------------------- despair

def test_cow_s1_despair_cnt_zero_is_in_the_mst_not_a_lookup_miss():
    text = MST.read_text(encoding='utf-8')

    def row(mid):
        m = re.search(rf'\{{{mid}, (\d+), (-?\d+), (\d+), (\d+), '
                      rf'(\d+), (\d+), (\d+), (\d+), (\d+), (\d+), 0x', text)
        assert m, mid
        # groups: max, init, ex, ko, in_off, in_cnt, will_off, will_cnt,
        # despair_off, despair_cnt
        return [int(v) for v in m.groups()]

    for mid in (98000018, 98000019, 98000020, 98000021, 98000022):
        r = row(mid)
        assert r[7] == 4 and r[9] == 0, (mid, r)  # will_cnt, despair_cnt
    assert row(71000101)[9] == 0  # JP original also has none
    # detail API: zero-initialised, filled only when the table has rows
    src = MORALE.read_text(encoding='utf-8')
    fn = src.split('int exvkr_cow_morale_detail(', 1)[1].split('\n}\n', 1)[0]
    assert 'if (despair_cnt) *despair_cnt = 0;' in fn
    assert 'if (m->despair_cnt > 0)' in fn
    assert 'kMoraleActions[m->despair_off]' in fn
    assert 'morale_mission_lookup(mission_id, area_id)' in fn
