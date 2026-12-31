"""Regression checks for the factory, decisive effects and exits in episode 775."""
from pathlib import Path
import sys
import unittest
from unittest.mock import patch

import numpy as np

ROOT = Path(__file__).resolve().parents[3]
sys.path[:0] = [str(ROOT / "tools"), str(ROOT / "build")]

import event_bin_compiler as eb
import make_775_custom_b_cpks as custom
import make_775_stdmap_cpks as standard
from story_backgrounds.fields import field_775


def _between(doc, tid):
    decoded = eb.decompile_event_bin(eb.compile_event_bin(doc))
    for slot in decoded["maps"]:
        for event in slot["events"]:
            for page in event["pages"]:
                script = page["script"]
                lines = {c["text_id"]: i for i, c in enumerate(script) if c["op"] == "dialogue"}
                if tid in lines:
                    return script[lines[tid]+1:lines[tid+1]]
    raise AssertionError(f"Missing 775 dialogue {tid}")


class TestField775(unittest.TestCase):
    def test_final_black_covers_the_cell_and_cliff_exits(self):
        scenes = standard.load_all_775_dialogues()
        slots = [(2, 20, 28), (3, 36, 28), (5, 31, 28)]
        with patch.object(eb, "load_submaps_from_map_cpk", return_value=slots), \
             patch.object(custom.cell_775, "sheets", return_value={}):
            cell = custom.build_scene_397750601_doc(scenes["397750601"])
            cliff = custom.build_scene_397750801_spec(scenes["397750801"], *([b""] * 5))
            _, _, _, battle = eb.compile_scene_spec(cliff)
        for source, slot in [(cell, 3), (battle, 5)]:
            with self.subTest(slot=slot):
                doc = eb.decompile_event_bin(eb.compile_event_bin(source))
                part = next(m for m in doc["maps"] if m["map_id"] == slot)
                commands = part["events"][0]["pages"][0]["script"]
                last = max(i for i, cmd in enumerate(commands) if cmd["op"] == "dialogue")
                fade, = [i for i in range(last, len(commands)) if commands[i]["op"] == "fade"]
                self.assertEqual([commands[fade][key] for key in
                                  ("mode", "r", "g", "b", "speed", "layer", "hold")],
                                 [1, 0, 0, 0, 2, 3, 40])
                after = [cmd["op"] for cmd in commands[fade+1:]]
                self.assertEqual(after[0], "sync")
                self.assertNotIn("wait", after)
                self.assertEqual(after[-1], "end_scene")

    def test_factory_grate_changes_light_only_in_the_machinery(self):
        self.assertEqual(field_775.TARGETS, {"29775100.cpk:2"})
        ground = np.full((1624, 1160, 4), [84, 83, 86, 255], dtype=np.uint8)
        ground.setflags(write=False)
        light = np.full((4, 226, 112), 90, np.float32)
        light[:, 32:140, 16:94] += np.array([30, -10, -20, 0])[:, None, None]
        light[1, 150:, :] += 5  # codec noise on the bars
        puts = []
        with patch.object(field_775, "_grate_light", return_value=light):
            field_775.build("29775100.cpk:2", ground, lambda *args: puts.append(args))
        (x, y, frames, layer, delay), = puts
        self.assertEqual((x, y, layer, delay, len(frames)), (290, 700, 1, 10, 4))
        self.assertEqual([int(f[60, 43, 0]) for f in frames], [114, 74, 64, 84])
        for frame in frames:
            self.assertEqual(frame.shape, (226, 112, 4))
            self.assertEqual(frame[60, 43, 3], 255)
            self.assertFalse(frame[140:, :, 3].any())
            self.assertFalse(frame[:, :16, 3].any())

    def test_strike_covers_pose_swap_once(self):
        scene = standard.load_all_775_dialogues()["397750502"]
        with patch.object(eb, "load_submaps_from_map_cpk", return_value=[(7, 93, 55)]):
            spec = standard.build_scene_397750502_spec(scene, b"")
            _, _, _, doc = eb.compile_scene_spec(spec)
        steps = _between(doc, 210005)
        strike, = [i for i, c in enumerate(steps) if c["op"] == "se" and c["se_id"] == 101]
        out, reveal = [i for i, c in enumerate(steps) if c["op"] == "fade"]
        self.assertLess(strike, out)
        self.assertEqual([(steps[i]["mode"], steps[i]["speed"]) for i in (out, reveal)], [(1, 12), (0, 12)])
        for i in (out, reveal):
            self.assertEqual([steps[i][k] for k in ("r", "g", "b", "layer")], [255, 255, 255, 3])
            self.assertEqual(steps[i+1]["op"], "sync")
        self.assertEqual([(c["actor"]["id"], c["visible"]) for c in steps[out:reveal]
                          if c["op"] == "actor_visible"], [(200001, 0), (200002, 1)])
        self.assertNotIn("flash", [c["op"] for c in steps])

    def test_two_hits_and_device_pop_include_fade_time(self):
        scene = standard.load_all_775_dialogues()["397750802"]
        with patch.object(eb, "load_submaps_from_map_cpk", return_value=[(1, 21, 43), (5, 31, 28)]):
            doc = custom.build_scene_397750802_doc(scene, *([b""] * 6))
        steps = _between(doc, 210003)
        cues, hidden, cuts = [], [], []
        ticks = 0
        for i, cmd in enumerate(steps):
            if cmd["op"] == "se":
                cues.append((cmd["se_id"], ticks))
            if not cues:
                continue
            if cmd["op"] == "fade":
                self.assertEqual([cmd[k] for k in ("r", "g", "b")], [255] * 3)
                self.assertEqual(steps[i+1]["op"], "sync")
                cuts.append(cmd["mode"])
                ticks += (254 + cmd["speed"]) // cmd["speed"]
            elif cmd["op"] == "wait":
                ticks += cmd["frames"]
            elif cmd["op"] == "actor_visible" and not cmd["visible"]:
                self.assertEqual(cuts, [1, 0, 1])
                hidden.append(cmd["actor"]["id"])
        self.assertEqual(cuts, [1, 0, 1, 0])
        self.assertEqual(hidden, [200013, 200014, 200015, 200016, 200017])
        self.assertEqual([k for k, _ in cues], [101, 101, 3])
        self.assertLessEqual(abs(cues[1][1] - 30), 3)
        self.assertLessEqual(abs(cues[2][1] - 296), 8)
        self.assertEqual(sum(c["op"] == "play_bishamon" for c in steps), 1)


if __name__ == "__main__":
    unittest.main()
