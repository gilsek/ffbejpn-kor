"""r7u58: 940005 row background / body dark background / sub-header bar.

Measured causes of the r7u57 screenshot defects:
- eg_rareability_bg.png is in NO sprite sheet (checked JP common,
  common2, quest2, equipgrow, item, item_frame, unit plists and the
  GL tfa/tfa_ext2 plists in tfa_cow.cpk). JP resources.cpk carries it
  loose at image/ui/equipgrow/ as an 8x8 black tile (alpha 166), so the
  old cow_rfm_spr_at frame lookup could only return NULL. It must load
  via createGameSpriteByImage (p_spr_img) at the official layout rect
  tfa_available_bonus_bg_dark 0,333 640x760.
- item_list_long_bg1.png IS a common2 frame (textureRect {2,768}
  480x32; crop is a semi-transparent blue bar, alpha<=76) and the
  common2 sheet is loaded by cow_rfm_rwd_load, yet it never drew on
  device while quest2/item_frame/equipgrow/tfa frames on the same API
  did. It now loads loose via p_spr_img (the proven r7u57 icon path);
  the exact crop is packed at the tfa_cow.cpk root by
  tools/cow_ref/patch_rewards_cpk.py.
- The sub-header title bar was never drawn: 940005 drew a manual title
  label + back button, but no scene code called JP setSubHeader. Like
  cow_top, the scene now overrides the initSubHeader vtable slot
  (0x780) with a call to p_subheader(self, title, 0, 151, 0x65,
  COW_RFM_TAG_BACK, 1, 0).
- Official layout element tfa_abr_highlight.png (0,536 640x36, frame
  in tfa.plist) was omitted; it is drawn under the echelon label.
"""
import io
import plistlib
import re
import subprocess
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
RFM = ROOT / 'build/static_patch/src/jp_cow_rfm.inc'
COW = ROOT / 'build/static_patch/src/jp_cow.c'
COW_CPK = ROOT / 'build/out/cow_ref/tfa_cow.cpk'

import sys
sys.path.insert(0, str(ROOT / 'build'))
sys.path.insert(0, str(ROOT / 'tools'))


def _main_repo():
    common = subprocess.run(['git', '-C', str(ROOT), 'rev-parse', '--git-common-dir'],
                            capture_output=True, text=True, check=True).stdout.strip()
    import os
    return Path(common if os.path.isabs(common) else ROOT / common).resolve().parent


JP_BASE_APK = _main_repo() / 'build/out/jp_offline/orig/base.apk'


def _rfm():
    return RFM.read_text(encoding='utf-8')


def _fn(name=r''):
    rfm = _rfm()
    return rfm.split(f'static void {name}(void *self)', 1)[1].split('\n}\n', 1)[0] if name else rfm


def _members(raw, pgu):
    _h, members, _b = pgu.read_cpk(raw)
    out = {}
    for m in members:
        body = m['body']
        try:
            body = pgu.crilayla_decompress(body)
        except Exception:
            pass
        out[f"{m['dir']}/{m['name']}"] = body
    return out


def _frames(body):
    return plistlib.loads(body if isinstance(body, bytes) else body.encode()).get('frames', {})


def test_eg_rareability_bg_is_loose_not_a_frame_and_drawn_by_image():
    import port_gl_units as pgu
    with zipfile.ZipFile(JP_BASE_APK) as z:
        res = _members(z.read('assets/cpk/resources.cpk'), pgu)
        common = _members(z.read('assets/cpk/common.cpk'), pgu)
    loose = 'image/ui/equipgrow/eg_rareability_bg.png'
    assert loose in res, 'loose 8x8 tile must exist in JP resources.cpk'
    for mp, plist in ((res, 'image/ui/equipgrow/equipgrow.plist'),
                      (res, 'image/ui/quest/quest2.plist'),
                      (res, 'image/ui/item/item.plist'),
                      (common, 'image/ui/common/common.plist'),
                      (common, 'image/ui/common/common2.plist')):
        assert 'eg_rareability_bg.png' not in _frames(mp[plist]), plist
    init = _fn('cow_rfm_rwd_init')
    assert 'p_spr_img("image/ui/equipgrow/eg_rareability_bg.png"' in init, init[:2000]
    assert '0.0f, 333.0f, 640.0f, 760.0f, 0' in init  # bg_dark official rect
    assert 'cow_rfm_spr_at("eg_rareability_bg.png"' not in _rfm()


def test_row_bg_drawn_by_image_with_packed_crop():
    rows = _rfm().split('static void cow_rfm_rwd_draw_rows(void *self)', 1)[1].split('\n}\n', 1)[0]
    assert 'p_spr_img("item_list_long_bg1.png", l_rows, COW_RWD_ROW_X, ry, COW_RWD_ROW_W,' in rows, rows
    assert 'COW_RWD_ROW_H, 1, a_top_left' in rows
    assert 'cow_rfm_spr_at("item_list_long_bg1.png"' not in _rfm()


def test_row_bg_crop_packed_in_tfa_cow_cpk_matches_jp_common2():
    import port_gl_units as pgu
    from PIL import Image
    assert COW_CPK.is_file(), 'run tools/cow_ref/patch_rewards_cpk.py first'
    tc = _members(COW_CPK.read_bytes(), pgu)
    assert '/item_list_long_bg1.png' in tc, 'loose row bg at CPK root (empty dir)'
    packed = Image.open(io.BytesIO(tc['/item_list_long_bg1.png'])).convert('RGBA')
    packed.load()
    assert packed.size == (480, 32), packed.size
    with zipfile.ZipFile(JP_BASE_APK) as z:
        common = _members(z.read('assets/cpk/common.cpk'), pgu)
    frames = _frames(common['image/ui/common/common2.plist'])
    rect = [int(v) for v in re.findall(r'-?\d+', frames['item_list_long_bg1.png']['textureRect'])]
    assert rect == [2, 768, 480, 32], rect
    src = Image.open(io.BytesIO(common['image/ui/common/common2.png'])).convert('RGBA')
    crop = src.crop((rect[0], rect[1], rect[0] + rect[2], rect[1] + rect[3]))
    assert packed.tobytes() == crop.tobytes(), 'packed crop must equal JP common2 frame pixels'


def test_official_layout_elements_all_drawn():
    # Parse the official CSV shipped in tfa_cow.cpk and require every
    # image-bearing element (except per-row generated frames) to appear
    # in the patch at the CSV rect.
    import port_gl_units as pgu
    tc = _members(COW_CPK.read_bytes(), pgu)
    csv = tc['layout/tfa/layout_tfa_availablebonusreward_640x1136.csv']
    text = csv.decode('utf-8') if isinstance(csv, bytes) else str(csv)
    rfm = _rfm()
    wanted = {
        'eg_web_frame_top.png': ('0.0f, 323.0f, 640.0f, 12.0f',),
        'tfa_available_bonus_text.png': ('124.0f, 365.0f, 386.0f, 31.0f',),
        'eg_mission_line.png': ('111.0f, 574.0f, 418.0f, 4.0f',),
        'tfa_abr_highlight.png': ('0.0f, 536.0f, 640.0f, 36.0f',),
        'unit_badge_rb_unitbonus2.png': ('415.0f, 534.0f, 128.0f, 36.0f',),
        'tfa_gambit_bonus_badge.png': ('410.0f, 498.0f, 137.0f, 38.0f',),
        'eg_rareability_bg.png': ('0.0f, 333.0f, 640.0f, 760.0f',),
        'item_list_long_bg1.png': ('COW_RWD_ROW_X', 'COW_RWD_ROW_W', 'COW_RWD_ROW_H'),
        'result_raredrop.png': ('391.0f',),
    }
    for img, tokens in wanted.items():
        assert img in text, f'CSV element missing (fixture drift?): {img}'
        for tok in tokens:
            assert tok in rfm, (img, tok)
    # highlight frame really exists in the GL tfa sheet the scene loads
    tfa_frames = _frames(tc['image/ui/tfa/tfa.plist'])
    assert 'tfa_abr_highlight.png' in tfa_frames


def test_subheader_bar_via_init_subheader_slot_like_cow_top():
    rfm = _rfm()
    sub = _fn('cow_rfm_rwd_init_subheader')
    assert 'p_subheader(self, name.raw, 0.0f, 151.0f, 0x65, COW_RFM_TAG_BACK, 1, 0)' in sub, sub
    assert '획득 가능 보상' in sub
    create = rfm.split('static void *cow_rfm_rwd_create(void)', 1)[1].split('\n}\n', 1)[0]
    assert 'vt[COW_SLOT(0x780)] = (void *)cow_rfm_rwd_init_subheader;' in create, create
    # cow_top contract this mirrors: same slot + same call shape in jp_cow.c
    cow = COW.read_text(encoding='utf-8')
    assert 'g_cow_vtable[2 + 0x780 / 8] = (void *)cow_top_init_sub_header;' in cow
    assert 'p_subheader(self, name.raw, 0.0f, 151.0f, 0x65, COW_BACK_TAG, 1, 0)' in cow
    # manual floating title/back button must be gone from 940005 init
    init = _fn('cow_rfm_rwd_init')
    assert 'cow_rfm_rwd_btn(self' not in init, 'manual back button must not double-draw with subheader'
    assert '"뒤로"' not in init
    assert '141.0f, 179.0f' not in init


def test_single_diagnostic_log_line_with_pointers():
    rfm = _rfm()
    assert rfm.count('rwd58 bg rowbg=%p darkbg=%p subhdr=%p highlight=%p') == 1, \
        'exactly one r7u58 diagnostic line'
    init = _fn('cow_rfm_rwd_init')
    for tok in ('g_rwd58_rowbg', 'g_rwd58_darkbg', 'g_rwd58_highlight', '(void *)p_subheader'):
        assert tok in init, tok
    rows = rfm.split('static void cow_rfm_rwd_draw_rows(void *self)', 1)[1].split('\n}\n', 1)[0]
    assert 'g_rwd58_rowbg = rbg' in rows, 'first row bg pointer must be captured for the log'
