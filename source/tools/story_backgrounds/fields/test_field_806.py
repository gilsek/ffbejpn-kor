"""Synthetic regression cases for the forest, the two rooms and the light clips."""
import json
from pathlib import Path
import sys
import unittest
from unittest.mock import patch

import numpy as np

ROOT = Path(__file__).resolve().parents[3]
sys.path[:0] = [str(ROOT / "tools"), str(ROOT / "tools" / "vendor"), str(ROOT / "build")]

from make_806_effects import AMBIENCE, FAIRY_AURA, add_ambience, fairy_aura, project_aura
import make_806_part1_cpks as part1
import make_806_part2_cpks as part2
from story_backgrounds.fields import field_806 as field


class ForestMessenger(unittest.TestCase):
    def test_rug_covers_the_book_without_hiding_the_family(self):
        scene = {"dialogue": [{"row_id": i, "ko_event_text": str(i)} for i in range(210001, 210049)]}
        for module, builder, names in [
            (part1, part1.build_398060101, [part1.FN_TITLE, part1.FN_POSE, part1.FN_RUG]),
            (part2, part2.build_398060804, [part2.FN_POSE, part2.FN_PROP]),
        ]:
            with patch.object(module, "merge_chunk_specs", side_effect=lambda chunks, *args: chunks):
                chunks = builder(scene, dict.fromkeys(names, b""))
            room, = (chunk["spec"] for chunk in chunks if chunk["spec"]["map_id"] == 0)
            actors = {o["name"]: o for o in room["actors"]}
            cover = actors["rug_cover"]
            self.assertGreater(cover["layer"], 1)
            x, y = cover["pos"]
            w, h = cover["size"]
            self.assertTrue(x <= 522 and x+w >= 578 and 670 <= y+field.RUG_INSET <= 671 and y+h >= 711)
            self.assertEqual(y, 658)
            door = actors["door"]
            self.assertEqual((door["pos"], door["size"], door["scale"]), (field.DOOR_POS, field.DOOR_SIZE, 100))
            self.assertTrue(door["visible"])
            crossing = actors["daughter_in" if module is part1 else "mother_door"]
            self.assertLess(crossing["layer"], door["layer"])
            for person in ("mother", "daughter"):
                self.assertGreater(actors[person]["layer"], cover["layer"])
            steps = room["steps"]
            if module is part1:
                self.assertFalse(room["letterbox"])
                swap = next(s for s in steps if s.get("swap_pose") == ("daughter_in", "daughter"))
                self.assertLess(steps.index(swap), steps.index({"letterbox": True}))
                self.assertEqual(steps[steps.index(swap)-1]["parallel"][1]["to_pos"], actors["daughter"]["pos"])
            else:
                for name in ("cush_l", "cush_r"):
                    self.assertLessEqual(actors[name]["pos"][1] + actors[name]["size"][1], y+field.RUG_INSET)
                swap = steps.index({"swap_pose": ("mother", "mother_door")})
                self.assertEqual(steps[swap-1]["to_pos"], actors["mother_door"]["pos"])
                self.assertEqual([s["to_pos"] for s in steps if s.get("move") == "mother_door"],
                                 [part2._p58(*p) for p in [(459, 1013), (459, 1004), (459, 766), (170, 766)]])
                self.assertEqual(actors["lamp"]["pos"], actors["unlit"]["pos"])
                self.assertEqual(actors["lamp"]["size"], actors["unlit"]["size"])
                self.assertEqual(actors["lamp"]["pos"], actors["glow"]["pos"])
                self.assertGreater(actors["glow"]["layer"], crossing["layer"])
                switch = steps.index({"parallel": [{"swap_pose": ("lamp", "unlit")},
                                                   {"hide": "glow"}, {"show": "light_0"}]})
                self.assertFalse(steps[switch+2]["face_dir"])
                exit_room = steps.index({"hide": "mother_door"})
                self.assertLess(swap, switch)
                self.assertLess(switch, exit_room)
                phases = [s["swap_pose"] for s in steps[exit_room:] if "swap_pose" in s]
                names = [f"light_{i}" for i in range(field.STUDY_PHASES)]
                self.assertEqual(phases, list(zip(names, names[1:] + names[:1])))
                waits = [steps[k+1]["wait"] for k in range(exit_room, len(steps))
                         if steps[k].get("swap_pose") in phases[:-1]]
                self.assertEqual(waits, [5] * 35)
                for name in names:
                    self.assertFalse(actors[name]["visible"])
                    self.assertEqual(actors[name]["layer"], 3)
                    self.assertGreater(actors[name]["layer"], door["layer"])

    def test_chef_walks_behind_the_dining_partition(self):
        ground = np.zeros((880, 920, 4), dtype=np.uint8)
        ground[:, :, 0] = np.arange(880, dtype=np.uint8)[:, None]
        ground[:, :, 1] = np.arange(920, dtype=np.uint8)
        ground[:, :, 3] = 255
        ground.setflags(write=False)
        np.testing.assert_array_equal(field.dining_partition(ground), ground[580:796, 753:811])
        scene = {"dialogue": [{"row_id": i, "ko_event_text": str(i)} for i in range(210001, 210027)]}
        with patch.object(part2, "merge_chunk_specs", side_effect=lambda chunks, *args: chunks):
            chunks = part2.build_398060602(scene, {part2.FN_PROP: b""})
        room = chunks[1]["spec"]
        self.assertEqual(room["map_id"], 15)
        actors = {a["name"]: a for a in room["actors"]}
        wall, chef = actors["partition"], actors["forel"]
        self.assertEqual((wall["pos"], wall["size"], wall["scale"]), ((753, 580), (58, 216), 100))
        self.assertEqual((wall["image_x"], wall["image_y"]), part2.PROP_PARTITION_XY)
        self.assertTrue(wall["visible"])
        self.assertGreater(wall["layer"], chef["layer"])
        self.assertEqual(chef["pos"][1], wall["pos"][1])
        self.assertEqual(round(chef["size"][1] * chef["scale"] / 100), wall["size"][1])

    def test_study_wall_and_lintel_match_the_camera_and_the_open_passage(self):
        ground = np.full((1350, 1050, 4), (67, 24, 51, 255), dtype=np.uint8)
        ground[:232, :, :3] = 0
        ground[:, :, 0] = np.arange(len(ground), dtype=np.uint8)[:, None]
        ground[:, :, 1] = np.arange(ground.shape[1], dtype=np.uint8)
        ground.setflags(write=False)
        wall = np.full((1102, 640, 4), (82, 64, 47, 255), dtype=np.uint8)
        with patch.object(field, "_frame", return_value=wall):
            layers = self.layers(0, ground)
        ceiling, = (a for x, y, (a,), layer, _ in layers if (x, y, layer) == (230, 26, 1))
        np.testing.assert_array_equal(ceiling[:206], wall[:206])
        np.testing.assert_array_equal(ceiling[-1], ground[255, 230:870])
        self.assertFalse(any(layer == 3 for _, _, _, layer, _ in layers))
        trim = field.study_door(ground)
        np.testing.assert_array_equal(trim[:44], ground[901:945, 404:603])
        np.testing.assert_array_equal(trim[101:], ground[1002:1099, 404:603])
        self.assertFalse(trim[44:101].any())

    def test_lamp_recomposes_the_floor_without_lighting_the_walls(self):
        floor = np.full((60, 160, 4), (68, 37, 42, 255), dtype=np.uint8)
        lit = floor[:, :, :3].copy()
        lit[22:, 50:110] += np.array((114, 96, 68), dtype=np.uint8)
        lit[:, ::2] += 4
        base, glow = field.study_lamp(lit, floor)
        self.assertFalse(glow[:1].any() or glow[58:].any() or glow[:, :10].any())
        self.assertGreater(glow[50, 80, 3], 100)
        self.assertLess(glow[:, :, 3].max(), 255)
        a = glow[:, :, 3:].astype(np.float32) / 255
        np.testing.assert_array_equal(np.rint((1-a)*base + a*glow[:, :, :3]), lit)

    def test_study_trail_does_not_copy_the_room_or_idle_pixels(self):
        still = np.full((1102, 640, 4), (18, 6, 12, 255), dtype=np.uint8)
        still[390:570, 100:500, :3] = (27, 5, 14)
        bright = still.copy()
        bright[535:565, 167:197, :3] = 255
        bright[420:430, 210:220, :3] += 8
        with patch.object(field, "STUDY_PHASES", 2), patch.object(field, "_frames", return_value=iter([still, bright])):
            floor, (shade, lit) = field.study_lighting((1, 0, 2))
        self.assertEqual(floor.shape, (60, 160, 4))
        self.assertTrue((shade == (1, 0, 2, 194)).all())
        self.assertTrue((lit[180:190, 57:67] == 255).all())
        self.assertEqual(np.count_nonzero(lit[:, :, 3] != shade[:, :, 3]), 100)

    def test_both_study_visits_use_the_same_seats_and_cushions(self):
        opening = self.visit(part1, part1.build_398060101, 0)
        ending = self.visit(part2, part2.build_398060804, 0)
        first = {o["name"]: o for o in opening["actors"]}
        last = {o["name"]: o for o in ending["actors"]}
        for name, pos in (("cush_l", (466, 620)), ("cush_r", (559, 617))):
            for actor in (first[name], last[name]):
                self.assertEqual((actor["pos"], actor["size"], actor["scale"]), (pos, (64, 44), 100))
        for a, b, pos in (("mother_sit", "mother_sit", (522, 566)), ("daughter_sit", "daught_sit", (464, 566))):
            for actor in (first[a], last[b]):
                self.assertEqual((actor["pos"], actor["size"], actor["scale"]), (pos, (58, 58), 186))
            self.assertLess(pos[1] + 56 * 1.86, 671)  # first row of the open book

    def test_narration_covers_the_camp_but_never_fills_over_the_text(self):
        scene = {"dialogue": [{"row_id": i, "ko_event_text": str(i)} for i in range(210001, 210049)]}
        assets = {part2.FN_POSE: b"", part2.FN_PROP: b""}
        with patch.object(part2, "merge_chunk_specs", side_effect=lambda chunks, *args: chunks):
            chunks = part2.build_398060804(scene, assets)
        camp, = (chunk["spec"] for chunk in chunks if chunk["spec"]["map_id"] == 21)
        panel, = (o for o in camp["actors"] if o["name"] == "narration")
        self.assertEqual((panel["visible"], panel["layer"]), (False, 3))
        for pos, size, center, half in zip(panel["pos"], panel["size"], (550, 580), (320, 568)):
            self.assertLessEqual(pos, center - half)
            self.assertGreaterEqual(pos + size * panel["scale"] / 100, center + half)
        steps = camp["steps"]
        self.assertFalse(any(s.get("raw_cmd", {}).get("op") == "fill_rect" for s in steps))
        start = steps.index({"show": "narration"})
        self.assertEqual(steps[start - 1]["fade"], "out")
        self.assertEqual([s["text_id"] for s in steps[start:] if "say" in s], list(range(210021, 210026)))
        self.assertFalse(any(s.get("hide") == "narration" for s in steps[start:]))
        self.assertEqual(steps[-1]["raw_cmd"]["map_id"], 20)

    def test_magna_stays_seated_behind_leopold_in_the_clearing(self):
        scene = {"dialogue": [{"row_id": i, "ko_event_text": str(i)} for i in range(210001, 210022)]}
        with patch.object(part2, "merge_chunk_specs", side_effect=lambda chunks, *args: chunks):
            chunks = part2.build_398060503(scene, {part2.FN_POSE: b""})
        clearing, = (chunk["spec"] for chunk in chunks if chunk["spec"]["map_id"] == 13)
        actors = {actor["name"]: actor for actor in clearing["actors"]}
        for pose, expected in (("magna_brace", (58, 232)), ("magna_sit", (0, 232))):
            obj = actors[pose]
            self.assertEqual((obj["image_x"], obj["image_y"]), expected)
            self.assertEqual((obj["size"], obj["visible"]), ((58, 58), False))
        current = "magna"
        chef = actors["forel"]
        self.assertEqual((chef["size"], chef["anime_pattern"]), ((58, 116), 4))
        self.assertEqual(chef["image_y"], part2.POSE_FOREL_APPROACH[1])
        approach = True
        for s in clearing["steps"]:
            if "swap_pose" in s:
                old, new = s["swap_pose"]
                if old == "forel":
                    self.assertEqual(new, "forel_exit")
                    approach = False
                    continue
                self.assertEqual(old, current)
                current = new
            if "say" in s:
                self.assertEqual(current, "magna_brace" if s["text_id"] < 210006 else "magna_sit")
                self.assertEqual(approach, s["text_id"] < 210017)

    @staticmethod
    def visit(module, builder, slot):
        scene = {"dialogue": [{"row_id": i, "ko_event_text": str(i)} for i in range(210001, 210055)]}
        assets = {value: b"" for name, value in vars(module).items() if name.startswith("FN_")}
        with patch.object(module, "merge_chunk_specs", side_effect=lambda chunks, *args: chunks):
            standalone = (part1.build_398060201, part2.build_398060501, part2.build_398060702, part2.build_398060801)
            chunks = builder(scene) if builder in standalone else builder(scene, assets)
        return next(chunk["spec"] for chunk in chunks if chunk["spec"]["map_id"] == slot)

    def test_bomb_blinks_before_the_chef_raises_the_cleaver(self):
        path = self.visit(part2, part2.build_398060502, 12)
        actors = {actor["name"]: actor for actor in path["actors"]}
        bomb = actors["bomb"]
        self.assertEqual((bomb["npc_id"], bomb["pos"], bomb["visible"]), (900103700, (492, 511), True))
        knife = actors["forel_clv"]
        self.assertEqual((knife["anime_setting"], knife["anime_pattern"]), (1, 2))
        self.assertEqual(knife["image_x"] + knife["size"][0], part2.POSE_FOREL_PAN[0])
        steps = path["steps"]
        intro = steps[:next(i for i, step in enumerate(steps) if "move" in step)]
        blinks = [s for s in intro if "bomb" in s.values()]
        self.assertEqual(blinks, [{"hide": "bomb"}, {"show": "bomb"}] * 5 + [{"hide": "bomb"}])
        self.assertEqual([s["wait"] for s in intro if "wait" in s], [4, 6] * 3 + [10] * 4 + [54])
        self.assertFalse(any("bomb" in s.values() for s in steps[len(intro):]))
        self.assertEqual(steps[len(intro)]["move"], "forel")
        self.assertLess(steps.index({"swap_pose": ("forel", "forel_clv")}),
                        next(i for i, s in enumerate(steps) if s.get("text_id") == 210001))
        self.assertEqual(steps[-3]["move"], "forel_chase")

    def test_effect_cues_keep_their_bank_and_dialogue_position(self):
        # A regular SE and a System cue with the same ID are different sounds.
        cues = {
            "102": [(18, "system_se", 40), (18, "se", 108)],
            "202": [(13, "se", 41)],
            "203": [(0, "se", 83), (0, "se", 41), (3, "se", 83), (3, "se", 41)],
            "302": [(11, "system_se", 40), (11, "se", 83), (21, "se", 87), (30, "se", 87), (38, "se", 27)],
            "501": [(5, "se", 379)],
            "502": [(0, "se", 101)],
            "701": [(6, "system_se", 105), (8, "system_se", 104)],
            "702": [(5, "se", 24), (5, "se", 108)],
            "801": [(11, "system_se", 17), (11, "se", 24), (11, "se", 379)],
            "802": [(0, "se", 45), (5, "system_se", 40), (6, "se", 46), (9, "se", 46)],
            "803": [(2, "se", 24), (3, "se", 40)],
            "804": [(6, "se", 72), (30, "se", 24), (30, "se", 108),
                    (31, "system_se", 40), (31, "se", 108), (48, "se", 406)],
        }
        scene = {"dialogue": [{"row_id": i, "ko_event_text": str(i)} for i in range(210001, 210055)]}
        for sid, expected in cues.items():
            module = part1 if sid[0] in "123" else part2
            builder = getattr(module, "build_398060" + sid)
            assets = {value: b"" for name, value in vars(module).items() if name.startswith("FN_")}
            with self.subTest(scene=sid), patch.object(module, "merge_chunk_specs", side_effect=lambda chunks, *a: chunks):
                chunks = builder(scene) if sid in ("501", "702", "801") else builder(scene, assets)
                found = []
                line = 0
                for chunk in chunks:
                    for step in chunk["spec"]["steps"]:
                        for cmd in step.get("parallel", [step]):
                            if "say" in cmd:
                                line = cmd["text_id"] - 210000
                            for bank in ("se", "system_se"):
                                if bank in cmd:
                                    found.append((line, bank, cmd[bank]))
                self.assertEqual(found, expected)

    def test_gust_interrupts_the_fifth_line_and_music_returns_at_line_twelve(self):
        path = self.visit(part2, part2.build_398060501, 11)
        steps = path["steps"]
        gust, = (s["parallel"] for s in steps if {"se": 379} in s.get("parallel", ()))
        self.assertEqual(gust[0]["text_id"], 210005)
        self.assertEqual(gust[1:], [{"wait": 75}, {"se": 379}, {"bgm_fadeout": 60}])
        song, = (i for i, s in enumerate(steps) if "bgm" in s)
        self.assertEqual(steps[song]["bgm"], part2.BGM_GRASS1)
        self.assertEqual(steps[song + 1]["text_id"], 210012)

    def test_chef_confrontation_stays_quiet_until_he_leaves(self):
        steps = self.visit(part2, part2.build_398060503, 13)["steps"]
        start, stop = (i for i, s in enumerate(steps) if s.get("text_id") in (210011, 210019))
        middle = steps[start:stop]
        fade, = (i for i, s in enumerate(middle) if "bgm_fadeout" in s)
        self.assertEqual(middle[fade - 1]["kind"], "exclamation")
        self.assertEqual(middle[fade + 2]["move"], "leopold")
        song, = (i for i, s in enumerate(middle) if "bgm" in s)
        self.assertGreater(song, middle.index({"hide": "forel_exit"}))
        self.assertEqual(middle[song]["bgm"], part2.BGM_ASHES1)

    def test_two_ground_waves_precede_the_projected_aura(self):
        steps = self.visit(part2, part2.build_398060801, 17)["steps"]
        gust = steps.index({"se": 379})
        first, pause, second, loop = steps[gust + 1:gust + 5]
        self.assertEqual(pause, {"wait": 9})
        self.assertEqual(loop, fairy_aura((491, 452)))
        for wave, eid in [(first, 2656), (second, 2657)]:
            self.assertEqual(wave, part2._bmb(str(eid), eid, "eff_shockwave1_purple_S.bmb", 545, 659))
        self.assertEqual(steps[gust + 5]["shake"]["duration"], 20)

    def test_chef_intercepts_the_runners_and_returns_for_leopold(self):
        first, bend, clearing = (self.visit(part2, part2.build_398060503, slot) for slot in (12, 11, 13))
        for lane in (first, bend):
            chef, = (actor for actor in lane["actors"] if actor["name"] == "forel")
            self.assertEqual((chef["image_x"], chef["image_y"]), part2.POSE_FOREL_APPROACH)
            self.assertEqual(chef["anime_pattern"], 4)
        actors = {a["name"]: a for a in bend["actors"]}
        steps = [s for step in bend["steps"] for s in step.get("parallel", [step])]
        for name, stop in (("leopold", (434, 683)), ("magna", (579, 741))):
            entry, exit_ = [s["to_pos"] for s in steps if s.get("move") == name]
            self.assertEqual(entry, stop)
            self.assertLess(entry[1], min(actors[name]["pos"][1], exit_[1]))
        self.assertEqual([s["to_pos"] for s in steps if s.get("move") == "forel"][:1], [(492, 219)])
        steps = clearing["steps"]
        last = next(i for i, s in enumerate(steps) if s.get("text_id") == 210021)
        self.assertIn({"hide": "forel_exit"}, steps[:last])
        tail = steps[last+1:]
        self.assertLess(tail.index({"show": "forel_exit"}), tail.index({"hide": "forel_exit"}))
        moves = [s for step in tail for s in step.get("parallel", [step]) if "move" in s]
        self.assertEqual([(s["move"], s["to_pos"]) for s in moves],
                         [("forel_exit", (521, 161)), ("forel_exit", (521, 4)), ("leopold", (521, 4))])
        self.assertIn({"hide": "leopold"}, tail)

    def test_only_the_measured_bomb_blink_is_expected_on_screen(self):
        path = self.visit(part2, part2.build_398060502, 12)
        bomb = next(a for a in path["actors"] if a["name"] == "bomb")
        actor = {"type": 1, "id": bomb["event_id"]}
        script = [dict(op="camera", x=552, y=800), dict(op="actor_visible", actor=actor, visible=1),
                  dict(op="fade", mode=0), dict(op="wait", frames=10)]
        for step in path["steps"]:
            if "move" in step:
                break
            if "wait" in step:
                script.append(dict(op="wait", frames=step["wait"]))
            else:
                script.append(dict(op="actor_visible", actor=actor, visible=int("show" in step)))
        director = dict(event_id=200000, pages=[dict(script=script)])
        npc = dict(event_id=actor["id"], disp_x=bomb["pos"][0], disp_y=bomb["pos"][1],
                   pages=[dict(npc_id=bomb["npc_id"])])
        doc = dict(maps=[dict(map_id=12, events=[director, npc])])
        flags, _ = part2.gate1._check_scene_transitions(doc)
        part2.verify_transitions("398060502", doc, flags)
        self.assertEqual(len(flags), 11)
        for changed in [flags[1:], flags + [flags[0]], [dict(flags[0], frame=9), *flags[1:]],
                        [dict(flags[0], actor_id=200003), *flags[1:]]]:
            with self.assertRaises(RuntimeError):
                part2.verify_transitions("398060502", doc, changed)
        with self.assertRaises(RuntimeError):
            part2.verify_transitions("398060503", doc, flags)
        npc["pages"][0]["npc_id"] = part2.NPC_MAGNA
        with self.assertRaises(ValueError):
            part2.verify_transitions("398060502", doc, flags)

    def test_mim_turns_at_a_fixed_shadow_and_magna_stays_standing(self):
        grove = self.visit(part1, part1.build_398060201, 7)
        direct = [s for s in grove["steps"] if s.get("move") == "mim"]
        self.assertEqual([s["to_pos"] for s in direct], [(605, 1532), (576, 1532)])
        turns = [s["facing"] for s in grove["steps"] if s.get("dir") == "mim"]
        self.assertEqual(turns[-4:], ["down", "left", "right", "left"])
        cave = self.visit(part1, part1.build_398060302, 6)
        self.assertFalse(any("magna_sit" in s.get("swap_pose", ()) for s in cave["steps"]))

    def test_road_and_memory_share_staff_position_and_forward_step(self):
        road = self.visit(part1, part1.build_398060402, 10)
        memory = self.visit(part2, part2.build_398060701, 10)
        for spec, tid, key, y in [(road, 210012, "leo_l", 452), (memory, 210008, "leopold_fb", 450)]:
            steps = spec["steps"]
            index = next(i for i, s in enumerate(steps) if s.get("text_id") == tid)
            self.assertEqual((steps[index-1]["move"], steps[index-1]["to_pos"][1]), (key, y))
        stage = json.loads(Path(__file__).with_name("stage_806.json").read_text(encoding="utf-8"))
        staff, = (row for row in stage["398060701"] if row[1] == 10)
        self.assertEqual(staff[-1], [492, 576])
        retreats = [s["to_pos"][1] for s in road["steps"]
                    if s.get("move") == "leo_l" and s.get("face_dir") is False]
        self.assertEqual(retreats, [423, 394])

    def test_failed_spell_keeps_the_lion_visible_for_all_six_turns(self):
        spell = self.visit(part2, part2.build_398060702, 17)
        steps = spell["steps"]
        start, end = (i for i, s in enumerate(steps) if s.get("text_id") in (210005, 210007))
        steps = steps[start+1:end]
        self.assertFalse(any("swap_pose" in s or "hide" in s for s in steps))
        self.assertEqual([s["facing"] for s in steps if s.get("dir") == "leopold"],
                         ["left", "right", "left", "right", "up", "down"])
        effects = [s["raw_cmd"] for s in steps if "raw_cmd" in s]
        self.assertEqual([e["name"] for e in effects], [
            "bm_2000_activation_back.bmb", "bm_2000_activation_front.bmb", "map_story17_smoke_pink.bmb"])
        self.assertTrue(all(e["loop"] == 0 for e in effects))
        self.assertEqual([(e["x"], e["y"]) for e in effects], [(546, 872), (546, 872), (544, 696)])

    def test_sword_and_downed_pose_are_distinct_in_both_battles(self):
        for builder, reverse, drop in [(part2.build_398060802, 1, 210010),
                                       (part2.build_398060803, 0, 210001)]:
            fight = self.visit(part2, builder, 17)
            actors = {s["name"]: s for s in fight["actors"]}
            sword = actors["leo_sword"]
            self.assertEqual((sword["size"], sword["scale"]), ((116, 216), 100))
            self.assertEqual(actors["magna_down"].get("revers", 0), reverse)
            action, = (s["parallel"] for s in fight["steps"]
                       if any(cmd.get("text_id") == drop for cmd in s.get("parallel", ())))
            self.assertEqual(action[0]["text_id"], drop)
            self.assertGreater(action[1]["wait"], 0)
            self.assertEqual(action[2]["swap_pose"], ("leo_sword", "leopold"))
        steps = fight["steps"]
        cast = steps.index({"swap_pose": ("mediena", "medie_c1")})
        self.assertEqual(steps[cast+1]["text_id"], 210009)
        blast, = (s["raw_cmd"] for s in steps if s.get("raw_cmd", {}).get("effect_id") == 2058)
        self.assertEqual((blast["x"], blast["y"]), (546, 612))

    def test_aura_tracks_the_fairy_without_projecting_one_shot_effects_twice(self):
        for cy, pos, expected in [(826, (491, 452), (315, 360)),
                                  (884, part2.ELEPHIM_PATH, (316, 300)),
                                  (884, part2.ELEPHIM_RECOIL, (316, 271)),
                                  (798, part2.ELEPHIM_DUEL, (318, 328))]:
            camera = dict(op="camera", x=550, y=cy, mode=0)
            aura = fairy_aura(pos)["raw_cmd"]
            self.assertEqual((aura["name"], aura["loop"], aura["layer"]), (FAIRY_AURA, 1, 7))
            single = [dict(op="play_bishamon", name=name, layer=7, loop=0, x=x, y=y)
                      for name, x, y in [("map_story17_smoke_pink.bmb", 544, 696),
                                         ("bm_2022_thunder3.bmb", 546, 612),
                                         ("atk_blow5_yellow.bmb", 557, 720)]]
            before = [c.copy() for c in single]
            with self.assertRaises(ValueError):
                project_aura([aura])
            project_aura([camera, aura, *single])
            self.assertEqual((aura["x"], aura["y"]), expected)
            self.assertEqual(before, single)

    def test_entry_and_exit_fades_cover_the_aura_but_not_its_first_appearance(self):
        for opening in (False, True):
            camera = dict(op="camera", x=550, y=884, mode=0)
            aura = fairy_aura(part2.ELEPHIM_PATH)["raw_cmd"]
            stop = part2._stop_bmb(2655)["raw_cmd"]
            line = dict(op="dialogue")
            fade_in = dict(op="fade", mode=0)
            fade_out = dict(op="fade", mode=1)
            middle = [aura, line] if opening else [line, aura]
            script = [camera, fade_in, dict(op="sync"), *middle, stop, fade_out,
                      dict(op="sync"), dict(op="end_scene")]
            project_aura(script)
            add_ambience(17, script)
            if opening:
                self.assertLess(script.index(aura), script.index(fade_in))
            else:
                self.assertLess(script.index(line), script.index(aura))
            self.assertLess(script.index(fade_out) + 1, script.index(stop))
            self.assertEqual(script[-1]["op"], "end_scene")

    def test_thunder_precedes_both_counterattacks_and_the_sword_deflection(self):
        fight = self.visit(part2, part2.build_398060802, 17)
        steps = [cmd for s in fight["steps"] for cmd in s.get("parallel", [s])]
        line = 0
        hits = []
        for s in steps:
            line = s.get("text_id", line)
            fx = s.get("raw_cmd", {})
            if fx.get("op") == "play_bishamon" and not fx["loop"]:
                hits.append((line, fx["x"], fx["y"]))
        self.assertEqual(hits, [(0, 546, 612), (0, 546, 828), (210005, 546, 624),
                                (210006, 546, 892), (210009, 557, 720)])
        self.assertLess(steps.index({"move": "magna", "to_pos": (492, 847), "speed": 36, "face_dir": False}),
                        steps.index({"swap_pose": ("magna", "magna_down")}))

    def test_elephim_casts_inside_the_live_aura_before_leopold_steps_forward(self):
        steps = self.visit(part2, part2.build_398060802, 17)["steps"]
        start, stop = (i for i, s in enumerate(steps) if s.get("text_id") in (210005, 210006))
        delay, cue, ring, pause, walk, turn = steps[start + 1:stop]
        self.assertEqual((delay, cue, pause), ({"wait": 24}, {"system_se": 40}, {"wait": 75}))
        self.assertEqual(ring, part2._bmb("2658", 2658, "gm_3000_activation_back.bmb", 546, 624, layer=1))
        self.assertEqual((walk["move"], turn["dir"], turn["facing"]), ("leopold", "leopold", "up"))
        self.assertIn(fairy_aura(part2.ELEPHIM_PATH), steps[:start])
        self.assertNotIn(part2._stop_bmb(2655), steps[:stop])

    def test_leopold_finishes_each_walk_before_turning_during_dialogue(self):
        fight = self.visit(part2, part2.build_398060802, 17)
        stage = json.loads(Path(__file__).with_name("stage_806.json").read_text(encoding="utf-8"))
        start, stop = [row[-1] for row in stage["398060802"]
                       if row[0] == "place" and row[3] == 200002 and row[4] in (0, 1)]
        retreat, = (s for s in fight["steps"] if s.get("move") == "leopold" and not s.get("face_dir", True))
        for tid, facing, origin, target in [(210001, "right", start, stop),
                                            (210009, "up", retreat["to_pos"], None)]:
            action, = (s["parallel"] for s in fight["steps"]
                       if any(c.get("text_id") == tid for c in s.get("parallel", ())))
            i, = (i for i, c in enumerate(action) if c.get("move") == "leopold")
            move, pause, turn = action[i:i+3]
            distance = sum(abs(x-y) for x, y in zip(origin, target or move["to_pos"]))
            ticks = (10 * distance + move["speed"] - 1) // move["speed"]
            self.assertIn(pause["wait"] - ticks, range(1, 5))
            self.assertEqual(turn, {"dir": "leopold", "facing": facing})

    def test_fog_clears_for_the_second_fight_but_the_aura_stays(self):
        scene = {"dialogue": [{"row_id": i, "ko_event_text": str(i)} for i in range(210001, 210013)]}
        for builder, fog in [(part2.build_398060802, True), (part2.build_398060803, False)]:
            with self.subTest(scene=builder.__name__), patch.object(
                    part2.ebc, "load_submaps_from_map_cpk", return_value=[(17, 19, 31)]):
                doc = builder(scene, {part2.FN_POSE: b""})
                script = doc["maps"][0]["events"][0]["pages"][0]["script"]
                weather = [c for c in script if c["op"] in ("play_ssbp", "stop_ssbp")]
                self.assertEqual([c["op"] for c in weather], ["play_ssbp", "stop_ssbp"] if fog else [])
                if fog:
                    self.assertEqual(weather[0]["anim"], "fog_sunset/anime")
                effects = [c["name"] for c in script if c["op"] == "play_bishamon"]
                self.assertEqual(effects.count(FAIRY_AURA), 1 if fog else 2)
                self.assertIn("bm_2022_thunder3.bmb" if fog else "bm_2031_thunder4.bmb", effects)

    def test_the_old_loop_stops_before_the_fairy_recoils(self):
        fight = self.visit(part2, part2.build_398060803, 17)
        steps = fight["steps"]
        i, = (i for i, s in enumerate(steps) if s.get("move") == "elephim")
        self.assertEqual(steps[i - 1], part2._stop_bmb(2655))
        self.assertEqual(steps[i - 3]["raw_cmd"]["effect_id"], 2058)
        # The 0805 flash is first visible about 0.8 s into the clip.
        self.assertIn(steps[i - 2]["wait"], range(46, 51))
        self.assertEqual(steps[i - 2]["wait"] + steps[i + 3]["wait"], 160)
        self.assertFalse(steps[i]["face_dir"])
        self.assertEqual(steps[i + 1], fairy_aura(steps[i]["to_pos"]))
        self.assertEqual(steps.count(part2._stop_bmb(2655)), 2)
        start, = (a["pos"] for a in fight["actors"] if a["name"] == "elephim")
        self.assertEqual(steps[i]["to_pos"], (start[0], start[1] - 29))

    def test_light_on_magna_brackets_the_conversation_in_the_glade(self):
        steps = self.visit(part1, part1.build_398060302, 6)["steps"]
        for tid in (210022, 210031):
            start, stop = (i for i, s in enumerate(steps) if s.get("text_id") in (tid - 1, tid))
            i, = (i for i in range(start, stop) if "raw_cmd" in steps[i])
            fx = steps[i]["raw_cmd"]
            self.assertEqual((fx["name"], fx["x"], fx["loop"]), ("battle_generic_ball1_white.bmb", 580, 0))
            self.assertEqual(steps[i + 1], {"se": 87})

        restore = next(i for i, s in enumerate(steps) if s.get("text_id") == 210039)
        restore_start = next(i for i, s in enumerate(steps) if s.get("text_id") == 210038)
        restore_fx = next(s["raw_cmd"] for s in steps[restore_start:restore] if "raw_cmd" in s)
        self.assertEqual((restore_fx["name"], restore_fx["x"], restore_fx["loop"]),
                         ("wm_1012_regen.bmb", 580, 0))

    def test_duel_fades_at_the_burst_and_stops_all_three_effects_before_camp(self):
        duel = self.visit(part2, part2.build_398060804, 18)
        steps = duel["steps"]
        burst, = (i for i, s in enumerate(steps) if s.get("raw_cmd", {}).get("effect_id") == 2802
                  and s["raw_cmd"]["op"] == "play_bishamon")
        fade, dim, end = [i for i, s in enumerate(steps) if "fade" in s]
        white, black = (255, 255, 255), (0, 0, 0)
        self.assertEqual([(s["fade"], s["rgb"]) for s in steps if "fade" in s],
                         [("out", white), ("in", white), ("out", black)])
        self.assertLess(steps.index(part2._stop_bmb(2655)), fade)
        self.assertLess(steps[burst+1]["wait"] + 255 / steps[fade]["speed"], 95)
        switch, = (i for i, s in enumerate(steps) if s.get("raw_cmd", {}).get("op") == "move_map")
        cover = steps.index({"show": "blackout"})
        self.assertTrue(fade < cover < dim < end < switch)
        white_ticks = sum(s.get("wait", 0) for s in steps[fade+1:dim])
        self.assertIn(white_ticks, range(132, 151))
        self.assertIn(steps[fade]["hold"] - white_ticks, range(1, 5))
        panel, = (a for a in duel["actors"] if a["name"] == "blackout")
        self.assertFalse(panel["visible"])
        for pos, size, center, half in zip(panel["pos"], panel["size"], duel["camera"]["pos"], (320, 568)):
            self.assertLessEqual(pos, center - half)
            self.assertGreaterEqual(pos + size * panel["scale"] / 100, center + half)
        camp = self.visit(part2, part2.build_398060804, 21)
        self.assertEqual(camp["fade_in"]["rgb"], black)
        for eid in (2655, 2802, 2803):
            self.assertEqual(steps[:dim].count(part2._stop_bmb(eid)), 1)

    def test_forest_fog_ends_under_the_white_flash(self):
        steps = [cmd for mode in (0, 1, 0, 1) for cmd in (dict(op="fade", mode=mode), dict(op="sync"))]
        add_ambience(18, steps)
        stop, = (i for i, s in enumerate(steps) if s["op"] == "stop_ssbp")
        self.assertEqual([s["mode"] for s in steps[:stop] if s["op"] == "fade"], [0, 1])
        self.assertEqual(steps[stop - 1]["op"], "sync")

    def test_extended_fields_keep_their_distinct_camera_ranges(self):
        for slot, height, extended in [(7, 43, 49), (15, 20, 31), (16, 18, 23)]:
            self.assertEqual(field.event_height(slot, height), extended)
            self.assertEqual(extended - height, field.EXTRA_ROWS[f"29820100.cpk:{slot}"])
            with self.assertRaises(ValueError):
                field.event_height(slot, extended)
        self.assertEqual(field.event_height(14, 24), 24)

    def test_clearing_never_overwrites_the_spring_entrance(self):
        stage = json.loads(Path(__file__).with_name("stage_806.json").read_text(encoding="utf-8"))
        clearing = stage["398060201"]
        spring = stage["398060202"]
        for row in clearing:
            self.assertEqual(row[-1], [row[-2][0], row[-2][1] + 580])
        cy = clearing[0][-1][1]
        self.assertGreaterEqual(cy - 568, spring[0][-1][1] + 568)
        self.assertLessEqual(cy + 568, field.event_height(7, 43) * 58)

    def test_spring_light_correction_meets_both_original_banks_without_a_step(self):
        ground = np.full((1110, 980, 4), (70, 105, 80, 255), dtype=np.uint8)
        ground.setflags(write=False)
        lake = ground[229:1009, 232:979].copy()
        lake[:, :, :3] -= 32
        spirit = np.zeros((132, 156, 4), dtype=np.uint8)
        with patch.object(field, "_clearing", return_value=ground[:1]), \
             patch.object(field, "_remove_fixed_light", return_value=lake), \
             patch.object(field, "_water_spirit", return_value=[spirit]*4):
            _, (_, _, (plate,), _, _), (_, _, idle, _, _), *banks = self.layers(7, ground)
        self.assertEqual(len(banks), 2)
        for x, y, (art,), layer, _ in banks:
            self.assertEqual(layer, 3)
            view = plate[y-229:y-229+len(art), x-232:x-232+art.shape[1]]
            visible = art[:len(view), :, 3] > 0
            np.testing.assert_array_equal(view[visible, :3], art[:len(view)][visible, :3])
        # A flat source should show a gradual return to the unlit plateau.
        edge = plate[350-229, 410-232:473-232, 1].astype(int)
        self.assertEqual((edge[0], edge[-1]), (73, 105))
        self.assertTrue((np.abs(np.diff(edge)) <= 2).all())
        self.assertEqual(len(idle), 4)
        for pose in idle:
            np.testing.assert_array_equal(pose[:2], plate[451-229:453-229, 472-232:628-232])

    def test_effects_are_scoped_to_the_visit_including_blackout(self):
        for slot in range(22):
            with self.subTest(slot=slot):
                steps = [dict(op="fade", mode=0), dict(op="sync"), dict(op="text"),
                         dict(op="fade", mode=1), dict(op="sync"), dict(op="move_map")]
                original = steps.copy()
                add_ambience(slot, steps)
                if slot not in AMBIENCE:
                    self.assertEqual(original, steps)
                    continue
                self.assertEqual(steps[2:7], original[:-1])
                start, stop = steps[0], steps[7]
                self.assertEqual((start["op"], start["anim"]), ("play_ssbp", AMBIENCE[slot] + "/anime"))
                self.assertEqual(stop, dict(op="stop_ssbp", effect_id=start["effect_id"]))
                self.assertEqual([steps[i]["op"] for i in (1, 8, 9)], ["sync", "sync", "move_map"])
                self.assertEqual((start["x"], start["y"]), (0, 0))
        self.assertEqual(AMBIENCE[2], "cloud_mt")
        self.assertNotIn(3, AMBIENCE)

    def test_unsafe_fade_boundaries_do_not_leave_a_partial_effect(self):
        fades = [dict(op="fade", mode=0), dict(op="fade", mode=1)]
        for original in ([], fades[:1], fades, fades + [dict(op="move_map")]):
            steps = original.copy()
            with self.assertRaises(ValueError):
                add_ambience(9, steps)
            self.assertEqual(original, steps)

    @staticmethod
    def layers(slot, ground):
        out = []

        def put(x, y, frames, layer, delay=0):
            out.append((x, y, frames, layer, delay))

        field.build(f"29820100.cpk:{slot}", ground, put)
        return out

    def test_canopies_and_table_leave_the_lanes_open(self):
        ground = np.full((1350, 1050, 4), 255, dtype=np.uint8)
        for slot, hidden, visible in [
            (4, [(490, 470), (550, 267)], [(555, 470), (550, 312)]),
            (5, [(557, 950), (611, 884)], [(520, 877), (610, 810)]),
            (11, [(412, 322), (487, 365), (480, 424)], [(501, 322), (530, 365), (492, 424)]),
            (15, [(380, 591), (601, 559)], [(326, 573), (510, 490)]),
        ]:
            mask = np.zeros(ground.shape[:2], dtype=bool)
            for x, y, (frame,), layer, _ in self.layers(slot, ground):
                if layer == 1:
                    if slot == 5:
                        self.assertEqual((x, y, frame.shape[1]), (230, 232, 640))
                    else:
                        self.assertLessEqual(frame.shape[1], 3)
                    continue
                self.assertEqual(layer, 3)
                h, w = frame.shape[:2]
                mask[y:y+h, x:x+w] |= frame[:, :, 3] > 0
            for x, y in hidden + visible:
                self.assertEqual(bool(mask[y, x]), (x, y) in hidden, (slot, x, y))

    def test_right_pan_fills_ten_missing_pixels_without_the_dialogue_border(self):
        first = np.full((1102, 640, 4), 101, dtype=np.uint8)
        last = np.full_like(first, 147)
        first[706:] = last[706:] = 0
        ground = np.full((1386, 900, 4), 255, dtype=np.uint8)
        with patch.object(field, "_frame", side_effect=[first, last]):
            left, (x, y, (strip,), layer, _) = self.layers(6, ground)
        self.assertEqual((left[0], left[2][0].shape[1]), (230, 3))
        self.assertEqual((x, x+strip.shape[1], layer), (890, 900, 1))
        self.assertTrue(np.all(strip[:933-y] == 101))
        self.assertTrue(np.all(strip[933-y:] == 147))

    def test_viewport_edges_preserve_the_source_and_follow_the_laundry(self):
        ground = np.zeros((1740, 1102, 4), dtype=np.uint8)
        ground[232:, 232:] = np.arange(870, dtype=np.uint8)[None, :, None]
        ground.setflags(write=False)
        left, right = self.layers(1, ground)
        for (x, y, (edge,), layer, delay), start, end, column in [
            (left, 230, 233, 232), (right, 868, 870, 868),
            *zip(self.layers(12, ground), (230, 230, 925), (242, 237, 928), (241, 236, 925)),
        ]:
            self.assertEqual((x, x+edge.shape[1], layer, delay), (start, end, 1, 0))
            src = ground[y:y+len(edge), column:column+1]
            np.testing.assert_array_equal(edge, src.repeat(end-start, axis=1))
        poses = [np.full((116, 58, 4), n, dtype=np.uint8) for n in range(4)]
        with patch.object(field, "_laundry", return_value=poses):
            _, (x, y, cloth, layer, delay) = self.layers(10, ground)
        self.assertEqual((x, y, layer, delay), (870, 451, 1, 20))
        for i, pose in enumerate(cloth):
            self.assertEqual(x + pose.shape[1], 610 + 320)
            self.assertTrue(np.all(pose == i))

    def test_detail_is_bounded_and_keeps_the_foreground_seam_invisible(self):
        ground = np.full((1566, 1102, 4), (44, 52, 69, 255), dtype=np.uint8)
        ground[770:1100:2, :, :3] += 130
        ground[801, 572] = 0
        ground.setflags(write=False)
        (_, _, (night,), _, _), (x, y, (edge,), _, _) = self.layers(5, ground)
        src = ground[232:1329, 232:869]
        diff = night[:, 2:-1].astype(np.int16) - src
        self.assertEqual(np.abs(diff).max(), 12)
        self.assertFalse(diff[:, :, 3].any())
        self.assertFalse(diff[:200].any())
        self.assertFalse(night[801-232, 572-230].any())
        h, w = edge.shape[:2]
        under = night[y-232:y-232+h, x-230:x-230+w]
        mask = edge[:, :, 3] == 255
        np.testing.assert_array_equal(edge[mask], under[mask])

    def test_kitchen_moves_once_and_does_not_cover_the_steam(self):
        ground = np.zeros((18 * 58, 940, 4), dtype=np.uint8)
        ground[214:895, 190:830] = (60, 40, 15, 255)
        ground.setflags(write=False)
        with patch.object(field, "_kitchen_steam", side_effect=lambda p: [p.copy() for _ in range(4)]):
            cloud, room = self.layers(16, ground)
        x, y, frames, layer, delay = cloud
        self.assertEqual((x, y, len(frames), layer, delay), (569, 341, 4, 1, 20))
        left, top, (plate,), _, _ = room
        window = plate[y:y+154, x-left:x-left+77]
        self.assertFalse(window[2:-2, 2:-2].any())
        for rim in (np.s_[:2], np.s_[-2:], np.s_[:, :2], np.s_[:, -2:]):
            np.testing.assert_array_equal(window[rim], frames[0][rim])
        window[:] = frames[0]
        self.assertEqual(top, 0)
        np.testing.assert_array_equal(plate, np.roll(ground[:, 190:830], 116, axis=0)[:1011])


if __name__ == "__main__":
    unittest.main()
