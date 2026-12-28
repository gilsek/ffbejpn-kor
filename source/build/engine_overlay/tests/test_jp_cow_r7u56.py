"""r7u56/r7u57: 940005 reward icons/frames must exist in the real JP/GL CPKs.

Measured chain (JP libgame.so disasm): GameUtils::getItemIconImageName
-> ItemMstList/ImportantItemMstList row -> BaseItem::getIconId
(field +0x48 = the 0HUPxDf1 column) -> IconMstList::getFileName ->
F_ICON_MST.qtkvrS60. GL-only EX/VIP coins resolve through
F_ICON_MST.ndjson.global. Every icon_file returned by fortuna_preview
must exist loose in the patched tfa_cow.cpk, and the frame names the
native patch draws must belong to the JP sheets it loads.
"""
import io
import json
import plistlib
import re
import subprocess
import sys
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
OVERLAY = ROOT / 'build/engine_overlay'
RFM = ROOT / 'build/static_patch/src/jp_cow_rfm.inc'
COW_CPK = ROOT / 'build/out/cow_ref/tfa_cow.cpk'

sys.path.insert(0, str(ROOT / 'build'))
sys.path.insert(0, str(ROOT / 'tools'))


def _main_repo():
    common = subprocess.run(['git', '-C', str(ROOT), 'rev-parse', '--git-common-dir'],
                            capture_output=True, text=True, check=True).stdout.strip()
    import os
    return Path(common if os.path.isabs(common) else ROOT / common).resolve().parent


MAIN = ROOT if (ROOT / 'build/out/jp_offline/engine/static/mst_decoded/F_ICON_MST.ndjson').is_file() else _main_repo()
JP_BASE_APK = MAIN / 'build/out/jp_offline/orig/base.apk'
MST_DIR = MAIN / 'build/out/jp_offline/engine/static/mst_decoded'


def _frames_of(body, pgu):
    try:
        body = pgu.crilayla_decompress(body)
    except Exception:
        pass
    return set(plistlib.loads(body).get('frames', {}).keys())


def test_every_fortuna_row_has_measured_icon_file():
    import jp_cow_ui as cu
    seen = {}
    for tier in range(1, 6):
        for row in cu.fortuna_preview(tier):
            seen[(row['kind'], row['id'])] = row['icon_file']
            assert row['icon_file'], row
    assert len(seen) == 12, seen
    expected = {
        (50, 1): 'icon_lapis.png',
        (23, 50): 'item_9102.png',
        (23, 70): 'item_9112.png',
        (23, 110160): 'item_9131.png',
        (23, 110170): 'item_9132.png',
        (23, 110180): 'item_9133.png',
        (23, 260): 'item_1050179.png',
        (20, 1209001380): 'global_item_10452.png',
        (23, 110003): 'global_item_10408.png',
        (20, 106211340): 'item_9227.png',
        (20, 293000100): 'item_1040113.png',
        (20, 293000200): 'item_1040127.png',
    }
    for key, fname in expected.items():
        assert seen[key] == fname, (key, seen[key], fname)


def test_icon_files_match_jp_mst_chain():
    def load(fn):
        return [json.loads(l) for l in (MST_DIR / fn).read_text(encoding='utf-8').splitlines() if l.strip()]

    icons = {str(r['0HUPxDf1']): str(r['qtkvrS60']) for r in load('F_ICON_MST.ndjson')}
    icons_gl = {str(r['0HUPxDf1']): str(r['qtkvrS60']) for r in load('F_ICON_MST.ndjson.global')}
    imp = {str(r['2dfixko3']): r for r in load('F_IMPORTANT_ITEM_MST.ndjson')}
    itm = {str(r['tL6G9egd']): r for r in load('F_ITEM_MST.ndjson')}
    cases = [
        ('IMP', imp['50']), ('IMP', imp['70']), ('IMP', imp['260']),
        ('IMP', imp['160']), ('IMP', imp['170']), ('IMP', imp['180']),
        ('ITEM', itm['106211340']), ('ITEM', itm['293000100']), ('ITEM', itm['293000200']),
    ]
    for _tag, row in cases:
        assert icons[row['0HUPxDf1']].startswith('item_'), row
    assert icons_gl['1209001380'] == 'global_item_10452.png'  # EX Coin (GL name in row)
    assert icons_gl['600110003'] == 'global_item_10408.png'   # VIP Coin
    # VIP Coin item 110003 has no JP IMP row (GL-only item); its icon is
    # reached through the GL icon id 600110003 above, and fortuna_preview
    # maps (23, 110003) to that same file (test_every_fortuna_row_*).
    assert '110003' not in imp


def test_icons_packed_in_tfa_cow_cpk():
    import port_gl_units as pgu
    assert COW_CPK.is_file(), 'run tools/cow_ref/patch_rewards_cpk.py first'
    _h, members, _b = pgu.read_cpk(COW_CPK.read_bytes())
    root_names = {m['name'] for m in members if not m['dir']}
    for fname in ('icon_lapis.png', 'item_9102.png', 'item_9112.png', 'item_9131.png',
                  'item_9132.png', 'item_9133.png', 'item_1050179.png', 'item_9227.png',
                  'item_1040113.png', 'item_1040127.png', 'global_item_10452.png',
                  'global_item_10408.png'):
        assert fname in root_names, fname
    # frame needed by the static patch
    tfa = next(m for m in members if m['name'] == 'tfa.plist')
    assert 'tfa_available_bonus_text.png' in _frames_of(tfa['body'], pgu)


def test_jp_sheets_contain_drawn_frames_and_patch_loads_them():
    import port_gl_units as pgu
    want = {
        'assets/cpk/common.cpk': {'image/ui/common/common2.plist': 'item_list_long_bg1.png'},
        'assets/cpk/resources.cpk': {
            'image/ui/quest/quest2.plist': 'result_raredrop.png',
            'image/ui/equipgrow/equipgrow.plist': 'eg_mission_line.png',
            'image/ui/item/item_frame.plist': 'item_frame_6.png',
        },
    }
    with zipfile.ZipFile(JP_BASE_APK) as z:
        for cpkname, plist_want in want.items():
            _h, members, _b = pgu.read_cpk(z.read(cpkname))
            by_name = {f"{m['dir']}/{m['name']}": m for m in members}
            for plist_path, frame in plist_want.items():
                assert plist_path in by_name, plist_path
                assert frame in _frames_of(by_name[plist_path]['body'], pgu), frame
            if 'common.cpk' in cpkname:
                assert 'icon_lapis.png' in {m['name'] for m in members}
    rfm = RFM.read_text(encoding='utf-8')
    load = rfm.split('static void cow_rfm_rwd_load(void *self)', 1)[1].split('\n}\n', 1)[0]
    for sheet in ('image/ui/common/common2.plist', 'image/ui/quest/quest2.plist',
                  'image/ui/item/item_frame.plist'):
        assert sheet in load, sheet
    assert 'item_icon_%d' not in rfm and 'itm_%d' not in rfm, 'guessed icon names must not return'


def test_official_layout_coords_in_patch():
    rfm = RFM.read_text(encoding='utf-8')
    init = rfm.split('static void cow_rfm_rwd_init(void *self)', 1)[1].split('\n}\n', 1)[0]
    rows = rfm.split('static void cow_rfm_rwd_draw_rows(void *self)', 1)[1].split('\n}\n', 1)[0]
    for token in ('323.0f', '124.0f, 365.0f, 386.0f, 31.0f', '60.0f, 408.0f, 520.0f, 120.0f',
                  '270.0f, 539.0f, 100.0f, 30.0f', '111.0f, 574.0f, 418.0f, 4.0f',
                  '410.0f, 498.0f, 137.0f, 38.0f', '415.0f, 534.0f, 128.0f, 36.0f'):
        assert token in init, token
    for gone in ('232.0f', '472.0f', '532.0f, COW_RWD_ROW_W'):
        assert gone not in init, gone
    for token in ('391.0f, ry - 34.0f, 96.0f, 96.0f', 'ry + 5.0f, 275.0f, 23.0f', '20, 1'):
        assert token in rows, token
    policy = json.loads((OVERLAY / 'fortuna_rewards.json').read_text(encoding='utf-8'))
    assert policy['tiers']


def test_rwd_icon_loads_loose_png_via_image_not_frame():
    # r7u57 BLOCKER: loose CPK-root PNGs are not sprite frames; loading one
    # through createGameSpriteBySpriteFrameName (cow_rfm_spr_at) draws
    # nothing. The gambit icon path loads loose PNGs via
    # createGameSpriteByImage (p_spr_img) with explicit w/h.
    rfm = RFM.read_text(encoding='utf-8')
    body = rfm.split('static void cow_rfm_rwd_draw_icon', 1)[1].split('\n}\n', 1)[0]
    assert 'p_spr_img(icon_file' in body, body
    assert 'cow_rfm_spr_at(icon_file' not in body, body
    assert 'cow_rfm_spr_at("item_frame_6.png"' in body, body
    assert '50.0f, 50.0f, 2, a_top_left' in body, body


def test_tfa_cow_cpk_icons_are_real_decodable_pngs():
    import port_gl_units as pgu
    from PIL import Image
    assert COW_CPK.is_file(), 'run tools/cow_ref/patch_rewards_cpk.py first'
    _h, members, _b = pgu.read_cpk(COW_CPK.read_bytes())
    by_name = {m['name']: m for m in members if not m['dir']}
    for fname in ('icon_lapis.png', 'item_9102.png', 'item_9112.png', 'item_9131.png',
                  'item_9132.png', 'item_9133.png', 'item_1050179.png', 'item_9227.png',
                  'item_1040113.png', 'item_1040127.png', 'global_item_10452.png',
                  'global_item_10408.png'):
        body = by_name[fname]['body']
        assert body[:8] == b'\x89PNG\r\n\x1a\n', fname
        img = Image.open(io.BytesIO(body))
        img.load()  # full decode: magic-only/corrupt payloads fail here
        assert img.width > 0 and img.height > 0, fname


def test_fallback_row_top_clears_divider_and_fits_screen():
    # r7u57 MEDIUM-1: divider at y=574..578; the fallback block must start
    # below it and 8 rows must still end inside the 640x1136 screen.
    rfm = RFM.read_text(encoding='utf-8')

    def macro(name):
        m = re.search(r'#define %s ([\d.]+)f' % name, rfm)
        assert m, name
        return float(m.group(1))

    top0 = macro('COW_RWD_ROW_TOP0')
    pitch = macro('COW_RWD_ROW_PITCH')
    row_h = macro('COW_RWD_ROW_H')
    screen_h = macro('COW_RWD_SCREEN_H')
    assert top0 > 578.0, top0
    assert top0 + 7 * pitch + row_h <= screen_h, (top0, pitch, row_h, screen_h)
    clamp = re.search(r'if \(ry0 < ([\d.]+)f \|\| ry0 >', rfm)
    assert clamp and float(clamp.group(1)) >= 584.0, clamp.group(0) if clamp else None
