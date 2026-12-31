"""The train window overlays must not animate the interior or other slots."""
import sys
import unittest
from pathlib import Path
from unittest.mock import patch

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from story_backgrounds.fields import field_719


class TrainWindowsTest(unittest.TestCase):
    CABIN = "29719200.cpk:2"
    DINING = "29719300.cpk:0"

    def render(self, key):
        ground = np.zeros((560, 1250, 4), np.uint8)
        ground[530:533, 232:275, :3] = (39, 150, 239)
        ground[530:533, 992:1012, :3] = (39, 150, 239)
        ground.setflags(write=False)
        # Simulate the source band without requiring a local video in CI.
        frames = (np.full((308, 640, 3), 40 + 6*i, np.uint8) for i in range(30))
        alpha = np.zeros(ground.shape[:2], np.uint8)
        positions = []

        def put(x, y, run, layer, delay):
            self.assertEqual((len(run), layer, delay), (30, 1, 20))
            self.assertEqual(len({f.tobytes() for f in run}), len(run))
            mask = run[0][:, :, 3]
            for f in run:
                np.testing.assert_array_equal(f[:, :, 3], mask)
                self.assertFalse(f[mask == 0].any())
            h, w = mask.shape
            target = alpha[y:y+h, x:x+w]
            self.assertFalse(target.any())
            target[:] = mask
            positions.append((x, y))

        with patch.object(field_719, "_frames", return_value=frames):
            field_719.build(key, ground, put)
        self.assertEqual(len(positions), 4)
        return alpha

    def test_only_train_slots(self):
        self.assertEqual(field_719.TARGETS, {self.CABIN, self.DINING})
        for key in ("29719200.cpk:0", "29719300.cpk:1", "29719400.cpk:0"):
            with self.subTest(key=key), self.assertRaises(ValueError):
                field_719.build(key, None, None)

    def test_cabin_entry_and_main_window(self):
        a = self.render(self.CABIN)
        # Projected window and independent room control for dialogue 32.
        self.assertTrue((a[474:502, 948:1026] == 255).all())
        self.assertFalse(a[474:502, 770:806].any())
        self.assertTrue((a[530:533, 232:275] == 255).all())
        self.assertTrue((a[530:533, 992:1012] == 255).all())
        for x in (267, 1012):
            self.assertGreater(a[430, x], 0)
            self.assertGreater(a[490, x], 0)
        self.assertFalse(a[453:462].any())
        for x, y in ((282, 530), (312, 528), (978, 526), (1052, 512)):
            self.assertEqual(a[y, x], 0)  # Glass, bottles and flowers.

    def test_dining_room_keeps_frames_and_vase(self):
        a = self.render(self.DINING)
        # Projected window and independent room control for dialogue 7.
        self.assertTrue((a[467:488, 448:521] == 255).all())
        self.assertFalse(a[467:488, 330:367].any())
        for x in (501, 818):
            self.assertGreater(a[430, x], 0)
            self.assertGreater(a[490, x], 0)
        self.assertFalse(a[454:463].any())
        self.assertFalse(a[:, 630:769].any())
        self.assertEqual(a[519, 848], 0)
        self.assertFalse(a[534:].any())


if __name__ == "__main__":
    unittest.main()
