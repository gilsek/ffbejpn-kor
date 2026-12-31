"""Area 755 scene regressions with synthetic dialogue and no live packs or devices."""
import io
from pathlib import Path
import sys
import unittest
from unittest.mock import patch

import numpy as np
from PIL import Image

ROOT = Path(__file__).resolve().parents[3]
sys.path[:0] = [str(ROOT / "tools"), str(ROOT / "build")]
import make_755_part1_cpks as first
import make_755_part2_cpks as second
from story_backgrounds import acceptance, scene_staging


def build_scene(sid, count):
    module = first if sid < "397550600" else second
    dialogue = [{"row_id": 210001+i, "ko_event_text": "대사"} for i in range(count)]
    stand_in = module._png_bytes(np.zeros((232, 580, 4), np.uint8))
    images = {v: stand_in for k, v in vars(module).items() if k.startswith("FN_")}
    submaps = [(i, 38, 43) for i in range(13)]
    with patch.object(module.ebc, "load_submaps_from_map_cpk", return_value=submaps):
        doc = getattr(module, "build_" + sid)({"dialogue": dialogue}, images)
    return scene_staging.apply(sid, doc)


def commands(sid, count):
    return list(acceptance.scene_script(build_scene(sid, count)))


class Episode755(unittest.TestCase):
    def test_vigil_slash_stops_before_all_three_monologues(self):
        doc = build_scene("397550604", 27)
        room = next(m for m in doc["maps"] if m["map_id"] == 7)
        panels = {ev["event_id"]: ev for ev in room["events"] if 200006 <= ev["event_id"] <= 200016}
        visible = set()
        shown = []
        during = []
        for cmd in acceptance.scene_script(doc):
            self.assertNotEqual(cmd["op"], "fill_rect")
            if cmd["op"] == "move_map":
                self.assertEqual(cmd["map_id"], 8)
                break
            if cmd["op"] == "actor_visible" and cmd["actor"].get("id") in panels:
                actor = cmd["actor"]["id"]
                if cmd["visible"]:
                    shown.append(actor)
                    visible.add(actor)
                else:
                    visible.discard(actor)
            if cmd["op"] == "dialogue" and cmd["text_id"] >= 210019:
                during.append((cmd["text_id"], sorted(visible)))
        self.assertEqual(shown, [200006, *range(200007, 200017), 200006])
        self.assertEqual(during, [(i, [200006]) for i in (210019, 210020, 210021)])
        for actor, ev in panels.items():
            page = ev["pages"][0]
            self.assertEqual((page["layer"], page["image_x"]), (3, (actor-200006) * ev["width"]))
            self.assertFalse(page["default_visible"])

    def test_visions_use_the_same_pose_through_both_opacity_banks(self):
        pixels = np.zeros((232, 232, 4), np.uint8)
        pixels[116:174, :58] = [60, 80, 140, 255]
        pose = second._png_bytes(pixels)
        files = {f"npc{npc}.png": pose for _, npc, _, _ in second.VISIONS.values()}
        image = np.asarray(Image.open(io.BytesIO(second._vision_sheet(files))))
        for i in range(len(second.VISIONS)):
            points = [image[(3-level%4)*58, 116*i + 58*(level//4)] for level in range(8)]
            self.assertEqual([int(x[3]) for x in points], [0, 36, 73, 109, 146, 182, 219, 255])
            self.assertTrue(all(tuple(x[:3]) == (60, 80, 140) for x in points))

    def test_sunbeam_does_not_leak_to_the_next_map_or_scene(self):
        for sid, lines in (("397550902", 15), ("397551001", 18), ("397551002", 27)):
            with self.subTest(sid=sid):
                seq = commands(sid, lines)
                fx = [c for c in seq if c["op"] in ("play_ssbp", "stop_ssbp")]
                self.assertEqual([c["op"] for c in fx], ["play_ssbp", "stop_ssbp"])
                self.assertEqual((fx[0]["anim"], fx[0]["loop"]), ("sunbeam/anime", 1))
                self.assertEqual(fx[0]["effect_id"], fx[1]["effect_id"])
                self.assertLess(seq.index(fx[1]), next(i for i,c in enumerate(seq)
                                                     if c["op"] in ("move_map", "end_scene")))

    def test_audio_uses_cue_ids_and_keeps_the_last_words_quiet(self):
        for sid, count, event, expected in (
            ("397550101", 20, "se", [(2, 101), (19, 101), (20, 101)]),
            ("397550102", 10, "se", [(3, 24)]),
            ("397550102", 10, "system_se", [(10, 105)]),
            ("397550502", 14, "bgm", [(0, first.BGM_TOWER1), (13, first.BGM_DESERTED_CST)]),
            ("397550602", 12, "bgm", [(0, second.BGM_BONDS)]),
            ("397550603", 11, "bgm", [(0, second.BGM_BONDS), (1, second.BGM_ASHES1)]),
            ("397550604", 27, "bgm", [(2, second.BGM_BONDS), (23, second.BGM_GRASS1)]),
            ("397550801", 6, "bgm_fadeout", [(3, None), (6, None)]),
            ("397551001", 18, "se", [(3, 24)]),
            ("397551001", 18, "system_se", [(17, 4), (18, 4)]),
        ):
            with self.subTest(sid=sid, event=event):
                after = 0
                cues = []
                for cmd in commands(sid, count):
                    if cmd["op"] == "dialogue":
                        after += 1
                    if cmd["op"] == event:
                        cues.append((after, cmd.get("name", cmd.get("se_id"))))
                self.assertEqual(cues, expected)

    def test_reaction_moves_and_camera_stay_in_the_clearing(self):
        grove = commands("397550203", 21)
        self.assertEqual([(c["x"], c["y"]) for c in grove if c["op"] == "camera"], [(742, 829)]*2)
        pond = commands("397550902", 15)
        steps = [(c["x"], c["y"]) for c in pond if c["op"] == "actor_move" and c["actor"]["id"] == 200001]
        self.assertEqual(steps[1:4], [(671, 839), (906, 708), (884, 709)])

    def test_shakes_use_a_mode_and_an_explicit_stop(self):
        for sid, lines in (("397550102", 10), ("397550302", 18), ("397550502", 14), ("397550603", 11)):
            with self.subTest(sid=sid):
                seq = commands(sid, lines)
                start, end = [i for i,c in enumerate(seq) if c["op"] == "shake"]
                self.assertIn(seq[start]["duration"], (1, 2, 3))
                self.assertEqual(end, start+2)
                self.assertEqual(seq[start+1]["op"], "wait")
                self.assertGreater(seq[start+1]["frames"], 0)
                self.assertTrue(seq[end]["stop"])


if __name__ == "__main__":
    unittest.main()
