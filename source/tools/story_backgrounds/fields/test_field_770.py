"""Local regression checks for the coronation field layers, without the JP pack."""
from pathlib import Path
import sys
import unittest
from unittest.mock import patch

import numpy as np

ROOT = Path(__file__).resolve().parents[3]
sys.path[:0] = [str(ROOT / "tools"), str(ROOT / "tools" / "vendor"), str(ROOT / "build")]

from story_backgrounds.fields import field_770 as field


class CoronationFields(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.ground = np.empty((2030, 1440, 4), dtype=np.uint8)
        cls.ground[:] = (120, 102, 95, 255)
        cls.ground.setflags(write=False)

    def build(self, slot):
        objects = []

        def put(x, y, frames, layer, delay=0):
            objects.append((x, y, frames, layer, delay))

        field.build(f"29770100.cpk:{slot}", self.ground, put)
        return objects

    def test_foreground_covers_routes_but_leaves_heads_and_open_lanes_clear(self):
        cases = {
            0: ([(532, 561), (771, 512), (694, 862), (753, 862)],
                [(505, 550), (683, 603), (694, 831), (753, 831), (644, 851)]),
            4: ([(584, 627), (780, 596)], [(565, 615), (548, 669)]),
            7: ([(480, 608), (426, 712), (553, 799)], [(415, 582), (652, 695)]),
            8: ([(936, 681), (999, 621)], [(884, 681), (940, 653)]),
            10: ([(527, 677), (501, 733), (1150, 677), (1225, 603), (1315, 714)],
                 [(526, 654), (595, 695), (960, 718), (1200, 559), (1250, 744)]),
            11: ([(817, 675), (788, 753), (755, 782)], [(844, 622), (701, 790)]),
            12: ([(511, 312), (552, 335), (470, 353)], [(515, 360), (550, 478)]),
        }
        with patch.object(field, "native_frames", side_effect=self.statue_piece):
            for slot, (covered, clear) in cases.items():
                with self.subTest(slot=slot):
                    mask = np.zeros(self.ground.shape[:2], dtype=bool)
                    for x, y, frames, layer, delay in self.build(slot):
                        if layer != 3 or (slot == 12 and y == 1645):
                            continue
                        self.assertEqual((len(frames), delay), (1, 0))
                        art = frames[0]
                        h, w = art.shape[:2]
                        active = art[:, :, 3] > 0
                        np.testing.assert_array_equal(art[active], self.ground[y:y+h, x:x+w][active])
                        mask[y:y+h, x:x+w] |= active
                    for x, y in covered:
                        self.assertTrue(mask[y, x], (x, y))
                    for x, y in clear:
                        self.assertFalse(mask[y, x], (x, y))

    def test_night_tavern_clears_only_the_middle_stool(self):
        floor = [obj for obj in self.build(0) if obj[3] == 1]
        self.assertEqual(len(floor), 1)
        x, y, frames, _, delay = floor[0]
        self.assertEqual((x, y, len(frames), delay), (587, 664, 1, 0))
        self.assertEqual(frames[0].shape, (42, 46, 4))
        self.assertFalse(any(layer == 1 for _, _, _, layer, _ in self.build(4)))

    @staticmethod
    def statue_piece(source, chip, digest, layout):
        x, y, w, h, *_ = layout
        return [np.full((h, w, 4), (x % 256, y % 256, 0, 255), np.uint8)]

    def test_statues_mirror_without_the_adjacent_roof_tile(self):
        with patch.object(field, "native_frames", side_effect=self.statue_piece):
            left, right = [frames[0] for _, y, frames, layer, _ in self.build(12) if layer == 1 and y == 921]
        self.assertFalse(left[58:, 58:].any())
        self.assertTrue(left[:58, 58:, 3].all())
        np.testing.assert_array_equal(left[:, ::-1], right)

    def test_plaza_tree_depth_and_crop(self):
        def atlas(source, chip, digest, layout):
            w, h = layout[2:4]
            art = np.full((h, w, 4), (15, 42, 38, 255), np.uint8)
            art[0, 0, 3] = 100
            return [art]

        with patch.object(field, "native_frames", side_effect=atlas):
            beds = {(x, y): (images[0], layer) for x, y, images, layer, _ in self.build(12) if y >= 1268}
        for (x, y), (art, _) in beds.items():
            self.assertGreaterEqual(x, 232)
            self.assertLessEqual(x + art.shape[1], 872)
            self.assertLessEqual(y + art.shape[0], 1882)
        self.assertEqual({xy for xy, (_, z) in beds.items() if z == 3}, {(282, 1645), (704, 1645)})
        self.assertEqual(beds[232, 1268][1], 1)
        self.assertEqual(beds[823, 1268][1], 1)
        tree = beds[704, 1645][0]
        self.assertEqual(tuple(tree[0, 0]), (15, 42, 38, 100))
        self.assertEqual(tuple(tree[15, 15]), (49, 92, 28, 255))

    def test_plaza_uses_native_road_order_and_clips_water_to_its_banks(self):
        def atlas(source, chip, digest, layout):
            _, _, w, h, mode, n, _ = layout
            iy, ix = np.indices((h, w))
            if mode:
                return [np.stack((ix, iy, ix*0+i, ix*0+102), axis=2).astype(np.uint8) for i in range(n)]
            values = (iy//58*17 + ix//58) % 100
            return [np.stack((values, values, values, ix*0+255), axis=2).astype(np.uint8)]

        with patch.object(field, "native_frames", side_effect=atlas):
            floor, west, east = self.build(12)[:3]
        self.assertEqual(floor[:2], (232, 978))
        self.assertEqual(floor[2][0].shape, (904, 640, 4))
        for row, col, tile in ((14, 4, 151), (17, 4, 261), (19, 5, 134), (25, 4, 100), (29, 5, 100)):
            x = round((col + 0.5) * 664 / 11) - 12
            self.assertEqual(floor[2][0][(row-14)*58+29, x, 0], tile % 100 + 9)
        for (x, y, frames, layer, delay), first in ((west, 185), (east, 0)):
            self.assertIn(x, (232, 824))
            self.assertEqual((y, layer, delay, len(frames)), (1094, 1, 12, 4))
            for i, frame in enumerate(frames):
                self.assertEqual(frame.shape, (116, 48, 4))
                self.assertEqual(tuple(frame[0, 0]), (first, 0, i, 102))

    def test_lava_uses_continuous_native_phases_within_the_bank(self):
        iy, ix = np.indices((232, 232))
        tiles = [np.stack((ix, iy, ix*0+i, ix*0+255), axis=2).astype(np.uint8) for i in range(4)]
        with patch.object(field, "native_frames", return_value=tiles):
            (x, y, frames, layer, delay), = self.build(6)
        self.assertEqual((layer, delay, len(frames)), (1, 15, 4))
        for i, art in enumerate(frames):
            for u, v in ((246, 715), (296, 960), (296, 1192), (357, 1302)):
                self.assertEqual(tuple(art[v-y, u-x]), ((u-174) % 232, (v-118) % 232, i, 255))
            self.assertFalse(art[812-y, 344-x].any())

    def test_lanterns_keep_pillars_dark_and_do_not_double_the_glow(self):
        tiles = [np.full((174, 174, 4), (165, 126, 72, a), np.uint8) for a in (40, 60, 90, 55)]
        with patch.object(field, "native_frames", return_value=tiles):
            objects = self.build(13)
        self.assertEqual(len(objects), 6)
        for x, y, frames, layer, delay in objects:
            self.assertEqual((layer, delay, len(frames)), (1, 12, 4))
            arts = np.stack(frames)
            self.assertGreater(np.ptp(arts[:, 50, 37, 0]), 0)
            np.testing.assert_allclose(arts[:, 50, 37].mean(axis=0), self.ground[y+50, x+37], atol=1)
            if y > 400:
                self.assertFalse(arts[:, :, 57:117].any())
            if y > 1100:
                self.assertEqual(y + arts.shape[1], 1269)


if __name__ == "__main__":
    unittest.main()
