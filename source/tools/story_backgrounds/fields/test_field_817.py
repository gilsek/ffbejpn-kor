"""Compile the full 817 director path without an APK, recording or Android connection."""
from pathlib import Path
import sys
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[3]
sys.path[:0] = [str(ROOT / "tools"), str(ROOT / "build")]

import event_bin_compiler as eb
import make_817_part1_cpks as part1
import make_817_part2_cpks as part2
import qa_story_gate1 as gate
from story_backgrounds import field_layers, scene_checks, scene_staging
from story_backgrounds.acceptance import scene_script
from story_backgrounds.fields import field_817

# Dimensions of the original (unextended) 29817100 map used by both builders.
SOURCE = [(i, w, h) for i, (w, h) in enumerate([
    (26, 35), (19, 27), (22, 27), (19, 27), (24, 27), (25, 32), (19, 23),
    (19, 32), (19, 27), (19, 27), (20, 28), (19, 27), (19, 27), (19, 27),
    (19, 27), (24, 30), (19, 27), (20, 24), (19, 23),
])]


class TestField817(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.docs, cls.playback, cls.rows, cls.specs = {}, {}, {}, {}
        assets = {name: b"" for name in (part1.FN_TITLE, part1.FN_RITE, part1.FN_POSE, part2.FN_POSE)}
        with patch.object(eb, "load_submaps_from_map_cpk", return_value=SOURCE):
            for mod, scenes in [(part1, part1.load_part1_dialogues()), (part2, part2.load_part2_dialogues())]:
                for sid, scene in scenes.items():
                    raw = getattr(mod, "build_" + sid)(scene, assets)
                    staged = scene_staging.apply(sid, eb.decompile_event_bin(eb.compile_event_bin(raw)))
                    doc = eb.decompile_event_bin(eb.compile_event_bin(staged))
                    cls.docs[sid], cls.specs[sid] = doc, raw
                    cls.playback[sid] = list(scene_script(doc))
                    cls.rows[sid] = scene_checks.scan_scene(sid, doc, {})

    def line(self, sid, n):
        return self.rows[sid]["lines"][n - 1]

    def visible(self, sid, n):
        return {actor: (x, y) for actor, _, x, y in self.line(sid, n)["visible"]}

    def test_all_dialogues_and_director_exits(self):
        self.assertEqual(len(self.docs), 19)
        self.assertEqual(sum(len(s["lines"]) for s in self.rows.values()), 352)
        for sid, doc in self.docs.items():
            with self.subTest(scene=sid):
                packed = eb.compile_event_bin(doc)
                self.assertEqual(eb.compile_event_bin(eb.decompile_event_bin(packed)), packed)
                self.assertEqual(self.rows[sid]["issues"], [])
                self.assertEqual(self.rows[sid]["end"]["op"], "end_scene")
                ids = [int(s.split(b",", 1)[0]) for s in self.specs[sid]["event_text"].splitlines()]
                self.assertEqual([row["tid"] for row in self.rows[sid]["lines"]], ids)
                self.assertEqual(gate._check_scene_transitions(doc)[0], [])

    def test_camera_heights_cover_every_event_header(self):
        targets = field_layers.recipes(["817"])[field_817.MAP]
        self.assertEqual(set(targets), set(range(19)) - {1})
        raised = {6: 26, 13: 30, 15: 33, 17: 27, 18: 26}
        for sid, doc in self.docs.items():
            self.assertEqual([(m["map_id"], m["width"], m["height"]) for m in doc["maps"]],
                             [(i, w, raised.get(i, h)) for i, w, h in SOURCE], sid)
        for i, height in raised.items():
            self.assertEqual(targets[i].rows, 3)
            with self.assertRaises(ValueError):
                field_817.event_height(i, height)

    def test_flood_is_the_only_shake_and_both_intervals_are_bounded(self):
        found = []
        for sid, script in self.playback.items():
            lines = 0
            for n, cmd in enumerate(script):
                if cmd["op"] == "dialogue":
                    lines += 1
                if cmd["op"] != "shake" or cmd["stop"]:
                    continue
                wait, end = script[n+1:n+3]
                self.assertEqual((cmd["duration"], cmd["code"], cmd["speed"]), (1, 0x11, 3))
                self.assertEqual((wait["op"], end["op"], end["stop"]), ("wait", "shake", 1))
                found.append((sid, lines, cmd["power"], wait["frames"]))
        self.assertEqual(found, [("398170301", 3, 4, 58), ("398170301", 4, 5, 116)])
        self.assertEqual(sum(c["op"] == "shake" for s in self.playback.values() for c in s), 4)

    def test_local_teller_for_lulunas_father(self):
        for sid, expected in [("398170801", [4, 6, 7, 9]), ("398170802", [15, 17, 19, 21, 25, 27, 28, 30, 31])]:
            data = self.specs[sid]
            self.assertIn("300002,루루나의 아버지", data["event_teller"].decode().splitlines())
            texts = data["event_text"].decode().splitlines()
            self.assertEqual([i for i, line in enumerate(texts, 1) if "<name=300002>" in line], expected)
            self.assertNotIn("<name_npc=100016900>", "".join(texts))

    def test_memory_and_purse(self):
        sid = "398170201"
        self.assertEqual([i for i, _ in self.rows[sid]["visits"]], [2, 1, 2])
        self.assertEqual(len(self.docs[sid]["maps"][1]["events"]), 9)
        sid = "398170202"
        self.assertEqual([n for n in range(1, 9) if 200004 in self.visible(sid, n)], [1, 2])
        self.assertEqual([n for n in range(1, 9) if 200002 in self.visible(sid, n)], [3, 4])

    def test_prayer_flame_stays_above_kihana_until_camera_leaves(self):
        sid = "398170101"
        flame = next(e for e in self.docs[sid]["maps"][0]["events"] if e["event_id"] == 200007)
        self.assertEqual([flame["pages"][0][k] for k in ("anime_setting", "anime_pattern", "anime_frame")],
                         [1, 8, 9])
        self.assertEqual([e["name"] for e in self.docs[sid]["extra_resources"]], [part1.FN_TITLE, part1.FN_RITE])
        script = self.playback[sid]
        changes = [(i, c["visible"]) for i, c in enumerate(script) if c["op"] == "actor_visible"
                   and c["actor"].get("id") == 200007]
        start, stop = [i for i, _ in changes[-2:]]
        self.assertEqual([v for _, v in changes[-2:]], [1, 0])
        pan = next(i for i, c in enumerate(script) if c["op"] == "camera" and c["y"] == 1250)
        self.assertLess(start, pan)
        self.assertLess(pan, stop)
        self.assertGreaterEqual(sum(c["frames"] for c in script[start:pan] if c["op"] == "wait"), 120)

    def test_original_story_sounds_are_bound_to_the_correct_lines_and_banks(self):
        found = {}
        for sid, script in self.playback.items():
            line = 0
            for c in script:
                if c["op"] == "dialogue":
                    line += 1
                elif c["op"] in ("se", "system_se"):
                    found.setdefault(sid, []).append((line, c["op"], c["se_id"]))
        self.assertEqual(found, {
            "398170101": [(3, "system_se", 40), (3, "system_se", 40)],
            "398170102": [(0, "system_se", 105), (3, "se", 725), (4, "se", 726),
                          (12, "se", 379), (21, "se", 726)],
            "398170201": [(0, "se", 343), (10, "se", 343)],
            "398170202": [(5, "system_se", 14)],
            "398170203": [(7, "system_se", 14)],
            "398170501": [(10, "se", 43), (11, "system_se", 4), (12, "se", 1), (12, "se", 181),
                          (14, "se", 470), (17, "system_se", 4)],
            "398170502": [(0, "se", 181)],
            "398170702": [(4, "system_se", 4), (10, "system_se", 40), (10, "se", 43), (10, "se", 44)],
            "398170703": [(7, "system_se", 14)],
        })

    def test_music_breaks_and_restarts_follow_the_original_scene_changes(self):
        # None is an explicit fade. Quiet openings also clear music carried from the field.
        expected = {
            "398170102": [(0, 211), (3, None), (4, 203), (25, None)],
            "398170201": [(0, 302), (12, None), (17, 305), (18, None)],
            "398170202": [(0, 305), (2, None), (4, 302), (6, None)],
            "398170203": [(0, 302), (3, None), (5, 201), (21, None)],
            "398170301": [(0, None), (4, 317), (22, None)],
            "398170302": [(0, 206), (2, None)],
            "398170501": [(0, 104), (4, None), (5, 301), (10, None), (11, 304), (19, None)],
            "398170502": [(0, None), (3, 303), (18, None), (18, 203), (23, None)],
            "398170602": [(0, 317), (8, None)],
            "398170702": [(0, 316), (2, None), (4, 106), (10, None)],
            "398170703": [(0, 307), (3, None), (4, 323), (24, None), (27, 305), (30, None)],
        }
        for sid, cues in expected.items():
            line, found = 0, []
            for cmd in self.playback[sid]:
                if cmd["op"] == "dialogue":
                    line += 1
                elif cmd["op"] == "bgm_fadeout":
                    self.assertGreaterEqual(cmd["fade_frames"], 60)
                    found.append((line, None))
                elif cmd["op"] == "bgm":
                    found.append((line, int(cmd["name"][2:5])))
            self.assertEqual(found, cues, sid)
        final = self.playback["398170102"]
        fade = max(i for i, c in enumerate(final) if c["op"] == "bgm_fadeout")
        self.assertEqual([(c["x"], c["y"]) for c in final[fade:] if c["op"] == "camera"],
                         [(552, 1225), (722, 1225)])

    def test_flood_reaction_is_on_the_woman_before_the_second_line(self):
        script = self.playback["398170301"]
        first, second = [i for i, c in enumerate(script) if c["op"] == "dialogue"][:2]
        self.assertEqual([(c["actor"]["id"], c["emote_id"]) for c in script[first:second]
                          if c["op"] == "emote"], [(200002, 1)])
        deck = next(i for i, c in enumerate(script) if c["op"] == "move_map")
        score = next(i for i, c in enumerate(script) if c["op"] == "bgm")
        self.assertLess(deck, score)

    def test_ritual_whiteout_recovers_before_first_dialogue(self):
        steps = self.playback["398170102"]
        start = next(i for i, c in enumerate(steps) if c["op"] == "play_bishamon")
        end = next(i for i, c in enumerate(steps) if c["op"] == "dialogue")
        opening = steps[start:end]
        self.assertEqual([c["x"] for c in opening if c["op"] == "play_bishamon"], [486, 602])
        self.assertNotIn("flash", [c["op"] for c in opening])
        fades = [i for i, c in enumerate(opening) if c["op"] == "fade"]
        self.assertEqual([opening[i]["mode"] for i in fades], [1, 0])
        for i in fades:
            self.assertEqual([opening[i][k] for k in ("r", "g", "b", "layer")], [255, 255, 255, 3])
            self.assertEqual(opening[i+1]["op"], "sync")
        self.assertEqual([c["frames"] for c in opening[fades[0]:fades[1]] if c["op"] == "wait"], [8])

    def test_shadow_crosses_both_visible_waterlines(self):
        camera = pos = None
        lines, passes = 0, []
        steps = self.playback["398170302"]
        for i, c in enumerate(steps):
            if c["op"] == "camera":
                camera = (c["x"], c["y"])
            if c["op"] == "dialogue":
                lines += 1
            if c["op"] != "actor_move" or c["actor"].get("id") != 200005:
                continue
            if c["speed"]:
                cx, cy = camera
                self.assertGreater(pos[0], cx + 320)
                self.assertLess(c["x"], cx)
                self.assertEqual((c["axis_order"], c["animate"], c["face_dir"]), (1, 0, 0))
                # The centre of the horizontal leg must cross the river and stay above the bank.
                self.assertLess(cy - 520, pos[1] + 64)
                self.assertLess(pos[1] + 128, 780)
                passes.append((lines, cy, steps[i + 1]["op"]))
            pos = c["x"], c["y"]
        self.assertEqual(passes, [(3, 830, "sync"), (3, 1080, "dialogue")])

    def test_wreck_drifts_at_native_size_during_the_upper_pan(self):
        sid = "398170302"
        boat = next(e for e in self.docs[sid]["maps"][7]["events"] if e["event_id"] == 200004)
        self.assertEqual((boat["width"], boat["height"], boat["disp_scale"]), (190, 108, 100))
        moves = []
        camera = None
        for cmd in self.playback[sid]:
            if cmd["op"] == "camera":
                camera = cmd["y"]
            if cmd["op"] == "actor_move" and cmd["actor"].get("id") == 200004:
                moves.append((cmd["x"], cmd["y"], cmd["speed"], camera))
        self.assertEqual(moves[-1], (292, 355, 1, 830))
        self.assertEqual([(x, y) for x, y, _, _ in moves], [(288, 350), (292, 355)])

    def test_hero_keeps_clear_of_the_bridge_and_leaves_by_the_ladder(self):
        before = self.visible("398170402", 14)
        together = self.visible("398170402", 15)
        self.assertGreater(before[200001][1] - before[200003][1], 90)
        self.assertLess(abs(together[200001][1] - together[200003][1]), 25)
        cmd = self.playback["398170401"]
        exits = [c for c in cmd if c["op"] == "actor_move" and c["speed"] and c["y"] > 1200]
        self.assertEqual([(c["axis_order"], c["x"]) for c in exits], [(1, 318), (1, 318)])
        self.assertEqual([c["x"] for c in cmd if c["op"] == "camera"][-1], 320)

    def test_village_arrival_pans_up_before_the_residents_speak(self):
        sid = "398170502"
        script = self.playback[sid]
        start = next(i for i, c in enumerate(script) if c["op"] == "move_map" and c["map_id"] == 17)
        end = next(i for i, c in enumerate(script) if c["op"] == "dialogue" and c["text_id"] == 210019)
        shots = [(c["x"], c["y"], c["speed"]) for c in script[start:end] if c["op"] == "camera"]
        self.assertEqual(shots[-2:], [(602, 916, 0), (602, 800, 20)])
        self.assertEqual([self.line(sid, n)["camera"][1] for n in range(19, 24)], [800, 800, 980, 980, 980])

    def test_villagers_clear_the_roof_by_turning_west_first(self):
        rect = scene_checks.SURFACES[("817", 17)][1]
        for actor in (200017, 200018):
            moves = [c for c in self.playback["398170502"] if c["op"] == "actor_move" and
                     c["actor"].get("id") == actor]
            start, turn = moves[:2]
            self.assertEqual(turn["axis_order"], 1)
            a, b = (start["x"], start["y"]), (turn["x"], turn["y"])
            self.assertTrue(scene_checks.segment_hits(a, b, 108, 108, rect, False))
            self.assertFalse(scene_checks.segment_hits(a, b, 108, 108, rect, True))

    def test_low_camera_shots_clear_the_dialogue_box(self):
        for sid, n, cy, actor in [("398170301", 5, 912, 200014), ("398170502", 21, 980, 200013),
                                  ("398170601", 27, 912, 200024), ("398170703", 13, 1170, 200040),
                                  ("398170802", 2, 1314, 200001), ("398170802", 17, 1286, 200003),
                                  ("398170802", 23, 1170, 200001), ("398170802", 24, 1026, 200003)]:
            with self.subTest(scene=sid, line=n):
                self.assertEqual(self.line(sid, n)["camera"][1], cy)
                self.assertLess(self.visible(sid, n)[actor][1] + 75, 706)
        # The return shot also lasts through lines 18 and 28 of the prior report.
        for n in range(14, 31):
            self.assertEqual(self.line("398170703", n)["camera"][1], 986)
            self.assertLess(self.visible("398170703", n)[200040][1] + 75, 706)

    def test_folka_stays_on_the_bank_until_the_pan(self):
        sid = "398170703"
        self.assertEqual(self.visible(sid, 11)[200002], (311, 304))
        self.assertEqual(self.visible(sid, 12)[200002], self.visible(sid, 11)[200002])
        self.assertNotIn(200002, self.visible(sid, 13))
        steps = self.playback[sid]
        pan = next(i for i, c in enumerate(steps) if c["op"] == "camera" and c["y"] == 1170)
        retreats = [c for c in steps[:pan] if c["op"] == "actor_move" and c["speed"]
                    and c["actor"].get("id") == 200002][-2:]
        self.assertEqual([(c["y"], c["face_dir"]) for c in retreats], [(538, 0), (482, 0)])
        self.assertEqual([c["visible"] for c in steps[pan:] if c["op"] == "actor_visible"
                          and c["actor"].get("id") == 200002], [0])

    def test_kihana_stays_down_for_the_whole_line(self):
        sid = "398170601"
        for n, actor in [(25, 200020), (26, 200021), (27, 200022)]:
            self.assertEqual(set(self.visible(sid, n)) & {200020, 200021, 200022}, {actor})
        self.assertEqual(self.visible(sid, 25)[200020], self.visible(sid, 26)[200021])

    def test_lake_shadow_and_retreat_during_the_scream(self):
        steps = self.playback["398170501"]
        start, sweep = [c for c in steps if c["op"] == "actor_move" and c["actor"].get("id") == 200001]
        self.assertGreater(start["x"], 552 + 320)
        self.assertEqual((sweep["x"], sweep["axis_order"], sweep["animate"], sweep["face_dir"]), (0, 1, 0, 0))
        self.assertLess(steps.index(sweep), next(i for i, c in enumerate(steps)
                                               if c["op"] == "camera" and c["y"] == 940))
        lines = [i for i, c in enumerate(steps) if c["op"] == "dialogue"]
        exits = [i for i, c in enumerate(steps) if c["op"] == "actor_move" and c["speed"] and c["y"] > 1200]
        self.assertEqual([steps[i]["actor"]["id"] for i in exits], [200007, 200006])
        self.assertTrue(lines[13] < exits[0] < exits[1] < lines[14])
        self.assertNotIn("sync", [c["op"] for c in steps[exits[0]:lines[14]]])
        self.assertEqual([c["actor"]["id"] for c in steps[lines[14]:lines[15]]
                          if c["op"] == "actor_visible" and not c["visible"]], [200007, 200006])

    def test_water_effects_and_living_leviathan(self):
        for sid, ids in [("398170501", [200002]), ("398170502", [200001, 200002])]:
            events = self.docs[sid]["maps"][10]["events"]
            for eid in ids:
                page = next(e["pages"][0] for e in events if e["event_id"] == eid)
                self.assertEqual((page["anime_setting"], page["anime_pattern"]), (1, 4))
        steps = self.playback["398170702"]
        effects = [c for c in steps if c["op"] == "play_bishamon"]
        self.assertEqual([(c["name"], c["y"]) for c in effects], [
            ("eff_lighteff01_white.bmb", 605), ("atk_water3_light_blue.bmb", 392)])
        sphere = next(i for i, c in enumerate(steps) if c["op"] == "actor_visible" and
                      c["actor"].get("id") == 200004 and c["visible"])
        self.assertLess(steps.index(effects[1]), sphere)
        self.assertEqual([c["frames"] for c in steps[steps.index(effects[1]):sphere] if c["op"] == "wait"],
                         [61, 15])
        reveal = self.playback["398170501"]
        bursts = [c for c in reveal if c["op"] == "play_bishamon"]
        self.assertEqual([c["name"] for c in bursts], [
            "atk_water3_light_blue.bmb", "map_story_19_yubel_blade_01.bmb", "atk_water2_light_blue.bmb"])
        throw = reveal.index(bursts[1])
        cue = next(i for i, c in enumerate(reveal) if c.get("text_id") == 210012)
        self.assertLess(throw, cue)
        self.assertEqual([c["op"] for c in reveal[cue:cue+6]], ["dialogue", "wait", "se", "wait", "se", "sync"])
        self.assertEqual([reveal[cue+i]["frames"] for i in (1, 3)], [48, 21])
        white = next(i for i, c in enumerate(reveal) if c["op"] == "fade" and c["r"] == 255)
        self.assertLess(reveal.index(bursts[0]), white)
        self.assertEqual((reveal[white - 1]["op"], reveal[white - 1]["frames"]), ("wait", 54))
        self.assertFalse(any(c["op"] == "flash" for c in steps))
        self.assertTrue(any(c["op"] == "actor_visible" and c["actor"].get("id") == 200004
                            and c["visible"] for c in steps))


if __name__ == "__main__":
    unittest.main()
