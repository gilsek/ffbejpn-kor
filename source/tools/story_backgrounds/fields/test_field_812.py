"""Exercise 812's staged event data and field recipes without the game or recordings."""
from pathlib import Path
import inspect
import sys
import unittest
from unittest.mock import Mock, patch

import numpy as np

ROOT = Path(__file__).resolve().parents[3]
sys.path[:0] = [str(ROOT / "tools"), str(ROOT / "tools/vendor"), str(ROOT / "build")]

import event_bin_compiler as events
import make_812_part1_cpks as first
import make_812_part2_cpks as second
from story_backgrounds import scene_staging
from story_backgrounds.fields import field_812 as field


def page(doc, slot, actor):
    room = next(m for m in doc["maps"] if m["map_id"] == slot)
    return next(e for e in room["events"] if e["event_id"] == actor)["pages"][0]


def playback(doc):
    # The campsite is slot zero, even when it is the last room visited.
    directors = scene_staging.directors(doc)
    scripts = {slot: script for slot, _, script in directors}
    assert len(directors) == len(scripts)
    slot = doc["start_map"]
    while scripts:
        script = scripts.pop(slot)
        yield from script
        if scripts:
            slot, = [c["map_id"] for c in script if c["op"] == "move_map"]


class Episode812(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.docs = {}
        cls.ids = {}
        sizes = [(20, 28), (20, 32), (20, 28), (22, 29), (24, 28), (20, 33),
                 (20, 30), (20, 29), (20, 28), (20, 27), (20, 27), (20, 35),
                 (20, 29), (22, 27), (20, 28), (20, 27)]
        submaps = [(i, w, h) for i, (w, h) in enumerate(sizes)]
        with patch.object(events, "load_submaps_from_map_cpk", return_value=submaps):
            for module, scenes in ((first, first.load_part1_dialogues()), (second, second.load_part2_dialogues())):
                images = {v: b"" for k, v in vars(module).items() if k.startswith("FN_")}
                for sid, source in scenes.items():
                    builder = getattr(module, "build_" + sid)
                    raw = builder(source, images) if "assets" in inspect.signature(builder).parameters else builder(source)
                    doc = events.decompile_event_bin(events.compile_event_bin(raw))
                    cls.docs[sid] = scene_staging.apply(sid, doc)
                    cls.ids[sid] = [int(row["row_id"]) for row in source["dialogue"]]

    def test_every_dialogue_referenced_once_and_events_roundtrip(self):
        self.assertEqual(len(self.docs), 22)
        self.assertEqual(sum(map(len, self.ids.values())), 391)
        for sid, doc in self.docs.items():
            with self.subTest(scene=sid):
                data = events.compile_event_bin(doc)
                self.assertEqual(events.compile_event_bin(events.decompile_event_bin(data)), data)
                commands = list(playback(doc))
                self.assertEqual([c["text_id"] for c in commands if c["op"] == "dialogue"], self.ids[sid])
                self.assertEqual(commands[-1]["op"], "end_scene")

    def after(self, scene, line):
        """Commands following a line up to the next dialogue, including syncs."""
        script = list(playback(self.docs["39812" + scene]))
        start = next(i for i, c in enumerate(script) if c.get("text_id") == 210000 + line)
        end = next((i for i, c in enumerate(script) if i > start and c["op"] == "dialogue"), len(script))
        return script[start + 1:end]

    def test_camera_shake_ends_before_first_line(self):
        script = page(self.docs["398120302"], 6, 200000)["script"]
        ops = [c["op"] for c in script]
        start = ops.index("shake")
        self.assertEqual(ops.count("shake"), 2)
        self.assertEqual(ops[start:start + 3], ["shake", "wait", "shake"])
        self.assertLess(start + 2, ops.index("dialogue"))
        shake, delay, stop = script[start:start + 3]
        self.assertEqual((shake["stop"], shake["power"], shake["duration"]), (0, 3, 1))
        self.assertEqual((delay["frames"], stop["stop"]), (8, 1))

    def test_two_distinct_lightning_strikes(self):
        script = page(self.docs["398120604"], 1, 200000)["script"]
        self.assertNotIn("map_mysidia_fina_crystal003.bmb", [c.get("name") for c in script])
        for line, pos in ((7, (548, 670)), (17, (550, 960))):
            cue, hit = [c for c in self.after("0604", line) if c["op"] in ("se", "play_bishamon")]
            self.assertEqual((cue["se_id"], hit["name"]), (40, "bm_2031_thunder4.bmb"))
            self.assertEqual((hit["x"], hit["y"]), pos)

    def test_entrances_and_tree_occlusion(self):
        runner, = [c for c in self.after("0301", 18) if c["op"] == "actor_move"]
        self.assertEqual((runner["axis_order"], runner["x"], runner["y"]), (1, 207, 157))
        script = page(self.docs["398120302"], 6, 200000)["script"]
        path = [(c["x"], c["y"]) for c in script if c["op"] == "actor_move" and c["actor"]["id"] == 200003]
        self.assertEqual(path, [(781, 428), (858, 428)])
        ground = np.full((1740, 1160, 4), 255, dtype=np.uint8)
        put = Mock()
        with patch.object(field, "_still", return_value=np.zeros((166, 640, 4), dtype=np.uint8)):
            field.build("29812100.cpk:6", ground, put)
        x, y, (leaves,), layer = put.call_args.args
        self.assertEqual((x, y, layer), (828, 415, 3))
        self.assertEqual(leaves[493-y, 845-x, 3], 255)
        self.assertEqual(leaves[417-y, 830-x, 3], 0)
        self.assertTrue(np.all(ground == 255))

    def test_walkers_turn_before_passing_the_stationary_cast(self):
        forest = list(playback(self.docs["398120303"]))
        intro = forest[:next(i for i, step in enumerate(forest) if step["op"] == "dialogue")]
        sieg, = [c for c in intro if c["op"] == "actor_move" and c["speed"]]
        self.assertEqual((sieg["actor"]["id"], sieg["axis_order"], sieg["x"], sieg["y"]),
                         (200002, 1, 554, 462))
        diet, = [c for c in intro if c["op"] == "actor_move" and c["actor"]["id"] == 200001]
        self.assertEqual(sieg["x"] - diet["x"], 54)

        # The child steps aside first. Fina takes that gap before heading south.
        child, = [c for c in self.after("0402", 20) if c["op"] == "actor_move"]
        fina, = [c for c in self.after("0402", 21)
                 if c["op"] == "actor_move" and c["actor"]["id"] == 200009]
        guard, = [c for c in self.after("0402", 12)
                  if c["op"] == "actor_move" and c["actor"]["id"] == 200007]
        self.assertEqual((child["actor"]["id"], child["x"], child["y"]), (200005, 591, 670))
        self.assertEqual((fina["axis_order"], fina["x"], fina["y"]), (1, 548, 1502))
        self.assertEqual((fina["x"] - guard["x"], child["x"] - fina["x"]), (54, 43))

    def test_music_changes_follow_the_dialogue(self):
        for scene, line, track in (("0101", 16, first.BGM_WAY1), ("0202", 6, first.BGM_RUINS1),
                                   ("0202", 18, first.BGM_TOWN_O), ("0801", 9, second.BGM_MIDBOSS)):
            with self.subTest(scene=scene, line=line):
                section = self.after(scene, line)
                self.assertEqual([c["name"] for c in section if c["op"] == "bgm"], [track])
                if scene == "0202":
                    self.assertLess(next(i for i, c in enumerate(section) if c["op"] == "bgm"),
                                    next(i for i, c in enumerate(section) if c["op"] == "sync"))
        self.assertIn("bgm_fadeout", [c["op"] for c in self.after("0303", 28)])

    def test_white_fades_and_impact_sounds(self):
        for scene, line, pairs in (("0102", 8, 1), ("0402", 12, 2)):
            section = self.after(scene, line)
            self.assertNotIn("flash", [c["op"] for c in section])
            self.assertEqual([c["mode"] for c in section if c["op"] == "fade"
                              and (c["r"], c["g"], c["b"]) == (255, 255, 255)], [1, 0] * pairs)
        self.assertEqual([c["se_id"] for c in self.after("0402", 12) if c["op"] == "se"], [343, 62, 63])

    def test_equipment_and_hand_light(self):
        for scene, line in (("0601", 4), ("0602", 7), ("0702", 15), ("0802", 14)):
            self.assertEqual([c["se_id"] for c in self.after(scene, line) if c["op"] == "system_se"], [4])
        glow, = [c for c in self.after("0603", 5) if c["op"] == "play_bishamon"]
        self.assertEqual((glow["x"], glow["y"], glow["scale"], glow["loop"]), (302, 282, 13, 1))
        self.assertEqual([c["effect_id"] for c in self.after("0603", 6) if c["op"] == "stop_bishamon"],
                         [glow["effect_id"]])

    def test_siblings_gesture_before_equipping_props(self):
        doc = self.docs["398120702"]
        self.assertEqual(doc["extra_resources"], [{"id": 1, "name": second.FN_DUO}])
        pan, = [c for c in self.after("0702", 1) if c["op"] == "camera"]
        self.assertEqual((pan["y"], pan["speed"]), (800, 18))
        shown = [(line, c["actor"]["id"]) for line in range(11, 16) for c in self.after("0702", line)
                 if c["op"] == "actor_visible" and c["visible"]]
        self.assertEqual(shown, [(11, 200005), (12, 200008), (15, 200004), (15, 200006)])

    def test_armor_swap_under_white_and_return_pan(self):
        section = self.after("0801", 3)
        start = next(i for i, c in enumerate(section) if c.get("name") == "map_veritas_armor.bmb")
        delay, hide, show = section[start + 1:start + 4]
        self.assertTrue(185 <= delay["frames"] <= 217)
        self.assertEqual([(c["actor"]["id"], c["visible"]) for c in (hide, show)], [(200008, 0), (200009, 1)])
        self.assertEqual([c["dir"] for c in self.after("0801", 4)
                          if c["op"] == "actor_dir" and c["actor"]["id"] == 200009], [2, 1, 0, 1])
        first = self.after("0801", 5)[0]
        self.assertEqual((first["op"], first["y"]), ("camera", 802))

    def test_auras_persist_through_fade_and_stop_before_camp(self):
        section = self.after("0802", 21)
        effects = [c for c in section if c["op"] == "play_bishamon"]
        self.assertEqual([(c["x"], c["y"], c["loop"]) for c in effects], [(197, 522, 1), (427, 503, 1)])
        transitions = [c for c in section if c["op"] in ("fade", "stop_bishamon", "move_map")]
        self.assertEqual([c["op"] for c in transitions], ["fade", "stop_bishamon", "stop_bishamon", "move_map", "fade"])
        self.assertEqual([c["effect_id"] for c in transitions[1:3]], [c["effect_id"] for c in effects])

    def test_broom_cycle_and_seated_cid(self):
        broom = page(self.docs["398120501"], 8, 200003)
        self.assertEqual((broom["anime_setting"], broom["anime_pattern"], broom["anime_frame"]), (1, 7, 8))
        cid = page(self.docs["398120802"], 0, 200013)
        self.assertEqual((cid["image_id"], cid["image_x"], cid["image_y"]), (2, 116, 348))

    def test_flame_and_water_keep_their_recorded_periods(self):
        for slot, height, period, bottom in ((0, 1624, 180, 362), (5, 1914, 720, 394)):
            ground = np.zeros((height, 1160, 4), dtype=np.uint8)
            with self.subTest(slot=slot), patch.object(field, "_frames") as frames:
                put = Mock()
                field.build(f"29812100.cpk:{slot}", ground, put)
                put.assert_called_once()
                _, count, stride, (_, y, _, h), _ = frames.call_args.args
                self.assertEqual(y + h, bottom)
                self.assertEqual(count * stride * 2, period)
                self.assertEqual(count * put.call_args.args[-1], period)


if __name__ == "__main__":
    unittest.main()
