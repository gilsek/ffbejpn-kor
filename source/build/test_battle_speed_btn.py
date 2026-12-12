import io
import os
import plistlib
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'build'))

os.environ.setdefault('KO_UI_OUT', str(ROOT / 'build/out/ko_ui'))

import apply_ko_ui as A  # noqa: E402
from PIL import Image  # noqa: E402


class BattleCommonLayoutTests(unittest.TestCase):
    def test_reset_btn_row_shrinks_to_icon_width(self):
        raw = ('-3,880,164,80,0,auto_btn,battle_com_auto_btn1.png,\n'
               '313,880,164,80,0,reset_btn,battle_com_reset_btn1.png,\n'
               '473,876,168,88,0,menu_btn,battle_com_menu_btn1.png,\n').encode('utf-8')
        out = A.patch_battle_common_layout(raw).decode('utf-8')
        self.assertIn('316,880,81,80,0,reset_btn,battle_com_reset_btn1.png,', out)
        self.assertNotIn('313,880,164,80,0,reset_btn', out)
        self.assertIn('-3,880,164,80,0,auto_btn,battle_com_auto_btn1.png,', out)
        self.assertIn('473,876,168,88,0,menu_btn,battle_com_menu_btn1.png,', out)

    def test_missing_row_asserts(self):
        with self.assertRaises(AssertionError):
            A.patch_battle_common_layout(b'0,0,1,1,0,x,y,\n')


class BattleReloadAtlasTests(unittest.TestCase):
    def _synthetic(self, size=(400, 200)):
        atlas = Image.new('RGBA', size, (10, 20, 30, 255))
        pl = {'frames': {
            'battle_com_reload_btn1.png': {
                'aliases': [], 'spriteOffset': '{0,0}', 'spriteSize': '{164,80}',
                'spriteSourceSize': '{164,80}', 'textureRect': '{{10,10},{164,80}}',
                'textureRotated': False},
            'battle_com_reload_btn2.png': {
                'aliases': [], 'spriteOffset': '{0,0}', 'spriteSize': '{164,80}',
                'spriteSourceSize': '{164,80}', 'textureRect': '{{10,100},{164,80}}',
                'textureRotated': False},
            'battle_com_auto_btn1.png': {
                'aliases': [], 'spriteOffset': '{0,0}', 'spriteSize': '{164,80}',
                'spriteSourceSize': '{164,80}', 'textureRect': '{{200,10},{164,80}}',
                'textureRotated': False},
        }, 'metadata': {'format': 3, 'textureFileName': 'battle.png', 'size': '{%d,%d}' % size}}
        buf = io.BytesIO()
        atlas.save(buf, format='PNG')
        return buf.getvalue(), plistlib.dumps(pl, fmt=plistlib.FMT_XML, sort_keys=False)

    def test_reload_frames_become_81_wide_and_other_frame_kept(self):
        png_bytes, plist_bytes = self._synthetic()
        new_png, new_plist = A.patch_battle_reload(png_bytes, plist_bytes)
        pl = plistlib.loads(new_plist)
        for name in ('battle_com_reload_btn1.png', 'battle_com_reload_btn2.png'):
            self.assertEqual(pl['frames'][name]['spriteSize'], '{81,80}')
            self.assertEqual(pl['frames'][name]['spriteSourceSize'], '{81,80}')
        self.assertIn('{81,80}', pl['frames']['battle_com_reload_btn1.png']['textureRect'])
        self.assertEqual(pl['frames']['battle_com_auto_btn1.png']['spriteSize'], '{164,80}')
        atlas = Image.open(io.BytesIO(new_png)).convert('RGBA')
        icon = Image.open(A.SPEED_BTN_ASSETS / 'reload_icon_btn1_s1.png').convert('RGBA')
        self.assertEqual(atlas.crop((10, 10, 91, 90)).tobytes(), icon.tobytes())
        self.assertEqual(atlas.getpixel((100, 20)), (0, 0, 0, 0))
        self.assertEqual(atlas.getpixel((250, 20)), (10, 20, 30, 255))

    def test_speed_frames_appended_as_bottom_row(self):
        png_bytes, plist_bytes = self._synthetic(size=(512, 200))
        png_bytes, plist_bytes = A.patch_battle_reload(png_bytes, plist_bytes)
        new_png, new_plist = A.patch_battle_speed_frames(png_bytes, plist_bytes)
        pl = plistlib.loads(new_plist)
        atlas = Image.open(io.BytesIO(new_png)).convert('RGBA')
        self.assertEqual(atlas.size, (512, 280))
        self.assertEqual(pl['metadata']['size'], '{512,280}')
        self.assertEqual(pl['frames']['battle_com_auto_btn1.png']['spriteSize'], '{164,80}')
        self.assertEqual(pl['frames']['battle_com_reload_btn1.png']['spriteSize'], '{81,80}')
        self.assertEqual(atlas.getpixel((250, 20)), (10, 20, 30, 255))
        for index, (frame, src_name) in enumerate(A.SPEED_FRAME_SOURCES.items()):
            meta = pl['frames'][frame]
            self.assertEqual(meta['spriteSize'], '{82,80}')
            self.assertEqual(meta['spriteSourceSize'], '{82,80}')
            self.assertEqual(meta['textureRect'], '{{%d,200},{82,80}}' % (index * 82))
            self.assertFalse(meta['textureRotated'])
            icon = Image.open(A.SPEED_BTN_ASSETS / src_name).convert('RGBA')
            x = index * 82
            self.assertEqual(atlas.crop((x, 200, x + 82, 280)).tobytes(), icon.tobytes())

    def test_speed_frames_patch_is_idempotent(self):
        png_bytes, plist_bytes = self._synthetic(size=(512, 200))
        once_png, once_plist = A.patch_battle_speed_frames(png_bytes, plist_bytes)
        twice_png, twice_plist = A.patch_battle_speed_frames(once_png, once_plist)
        self.assertEqual(Image.open(io.BytesIO(twice_png)).size, (512, 280))
        self.assertEqual(plistlib.loads(twice_plist)['metadata']['size'], '{512,280}')


class SpeedBtnAssetTests(unittest.TestCase):
    def test_assets_exist_with_expected_sizes(self):
        for name, size in (
                ('reload_icon_btn1_s1.png', (81, 80)), ('reload_icon_btn2_s1.png', (81, 80)),
                ('speed_x1_btn1_s1.png', (82, 80)), ('speed_x1_btn2_s1.png', (82, 80)),
                ('speed_x2_btn1_s1.png', (82, 80)), ('speed_x2_btn2_s1.png', (82, 80)),
                ('speed_x4_btn1_s1.png', (82, 80)), ('speed_x4_btn2_s1.png', (82, 80))):
            path = A.SPEED_BTN_ASSETS / name
            self.assertTrue(path.is_file(), name)
            with Image.open(path) as im:
                self.assertEqual(im.size, size, name)

    def test_ios_embedded_header_matches_assets(self):
        import make_speed_btn_assets as G
        parts = ['#pragma once']
        for mult, btn in G.NAMES:
            key = f'speed_x{mult}_{btn}'
            parts.append(G.fmt(f'exv_{key}_png', (G.SRC / f'{key}_s1.png').read_bytes()))
        expected = '\n'.join(parts) + '\n'
        actual = (ROOT / 'build/ios/dylib/speed_btn_assets.h').read_text(encoding='utf-8')
        self.assertEqual(actual, expected)


class RealCpkIntegrationTests(unittest.TestCase):
    @unittest.skipUnless((A.SRC / 'layout.cpk').is_file(), 'dec cpks missing')
    def test_real_layout_and_battle_atlas(self):
        import cpk_inplace  # noqa: F401  (sets vendor path via apply_ko_ui import)
        from cricodecs import cpk
        layout_raw = (A.SRC / 'layout.cpk').read_bytes()
        layout_cpk = cpk.Cpk.load_bytes(layout_raw, encoding='cp932')
        by = {i.full_path: i for i in layout_cpk.file_infos()}
        patched = A.patch_battle_common_layout(
            layout_cpk.file_bytes(by[A.BATTLE_COMMON_LAYOUT].toc_index))
        new_raw = cpk_inplace.patch(layout_raw, {A.BATTLE_COMMON_LAYOUT: patched})
        again = cpk.Cpk.load_bytes(new_raw, encoding='cp932')
        by2 = {i.full_path: i for i in again.file_infos()}
        text = again.file_bytes(by2[A.BATTLE_COMMON_LAYOUT].toc_index).decode('utf-8-sig')
        self.assertIn('316,880,81,80,0,reset_btn,battle_com_reset_btn1.png,', text)

        res_raw = (A.SRC / 'resources.cpk').read_bytes()
        res = cpk.Cpk.load_bytes(res_raw, encoding='cp932')
        rby = {i.full_path: i for i in res.file_infos()}
        orig_pl = plistlib.loads(res.file_bytes(rby[A.BATTLE_PLIST].toc_index))
        orig_w, orig_h = (int(v) for v in orig_pl['metadata']['size'].strip('{}').split(','))
        orig_rects = {name: meta.get('textureRect') for name, meta in orig_pl['frames'].items()}
        new_png, new_plist = A.patch_battle_reload(
            res.file_bytes(rby[A.BATTLE_PNG].toc_index),
            res.file_bytes(rby[A.BATTLE_PLIST].toc_index))
        new_png, new_plist = A.patch_battle_speed_frames(new_png, new_plist)
        new_res = cpk_inplace.patch(res_raw, {A.BATTLE_PNG: new_png, A.BATTLE_PLIST: new_plist})
        again = cpk.Cpk.load_bytes(new_res, encoding='cp932')
        aby = {i.full_path: i for i in again.file_infos()}
        pl = plistlib.loads(again.file_bytes(aby[A.BATTLE_PLIST].toc_index))
        self.assertEqual(pl['frames']['battle_com_reload_btn1.png']['spriteSize'], '{81,80}')
        self.assertEqual(pl['frames']['battle_com_reload_btn2.png']['spriteSize'], '{81,80}')
        self.assertEqual(pl['frames']['battle_com_auto_btn1.png']['spriteSize'], '{164,80}')
        self.assertEqual(pl['frames']['battle_com_menu_btn1.png']['spriteSize'], '{168,88}')
        self.assertEqual(pl['metadata']['size'], '{%d,%d}' % (orig_w, orig_h + 80))
        atlas = Image.open(io.BytesIO(again.file_bytes(aby[A.BATTLE_PNG].toc_index))).convert('RGBA')
        self.assertEqual(atlas.size, (orig_w, orig_h + 80))
        for name, rect in orig_rects.items():
            if name in A.RELOAD_ICON_FRAMES:
                continue
            self.assertEqual(pl['frames'][name].get('textureRect'), rect, name)
        for index, (frame, src_name) in enumerate(A.SPEED_FRAME_SOURCES.items()):
            meta = pl['frames'][frame]
            self.assertEqual(meta['spriteSize'], '{82,80}')
            self.assertEqual(meta['textureRect'], '{{%d,%d},{82,80}}' % (index * 82, orig_h))
            icon = Image.open(A.SPEED_BTN_ASSETS / src_name).convert('RGBA')
            x = index * 82
            self.assertEqual(atlas.crop((x, orig_h, x + 82, orig_h + 80)).tobytes(), icon.tobytes())

    @unittest.skipUnless((A.SRC / 'layout.cpk').is_file(), 'dec cpks missing')
    def test_layout_gate_accepts_patched_and_rejects_original(self):
        import tempfile
        import cpk_inplace
        from cricodecs import cpk
        layout_raw = (A.SRC / 'layout.cpk').read_bytes()
        layout_cpk = cpk.Cpk.load_bytes(layout_raw, encoding='cp932')
        by = {i.full_path: i for i in layout_cpk.file_infos()}
        patched = A.patch_battle_common_layout(
            layout_cpk.file_bytes(by[A.BATTLE_COMMON_LAYOUT].toc_index))
        patched_raw = cpk_inplace.patch(layout_raw, {A.BATTLE_COMMON_LAYOUT: patched})
        with tempfile.TemporaryDirectory() as td:
            good = Path(td) / 'layout.cpk'
            good.write_bytes(patched_raw)
            A.check_battle_common_layout_cpk(good)
            bad = Path(td) / 'layout_orig.cpk'
            bad.write_bytes(layout_raw)
            with self.assertRaises(AssertionError):
                A.check_battle_common_layout_cpk(bad)


if __name__ == '__main__':
    unittest.main()
