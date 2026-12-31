"""Camera bounds and isolated battle effects for episode 823."""
from copy import deepcopy
from pathlib import Path
import sys
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[3]
sys.path[:0] = [str(ROOT / "tools"), str(ROOT / "build")]
import make_823_part1_cpks as forge
import make_823_part2_cpks as duel
from story_backgrounds import field_layers as layers
from story_backgrounds import scene_staging
from story_backgrounds.fields import field_823 as field


class SceneTiming(unittest.TestCase):
    def scene(self, sid, slot, count, builder, poses, shape):
        import numpy as np
        rows = [{"row_id": 210001+i, "ko_event_text": "대사"} for i in range(count)]
        height = {0: 25, 9: 23, 10: 40}.get(slot, 30)
        with patch.object(forge.ebc, "load_submaps_from_map_cpk", return_value=[(slot, 22, height)]):
            doc = builder({"dialogue": rows}, {poses: forge._png_bytes(np.zeros(shape, np.uint8))})
        events = scene_staging.apply(sid, doc)["maps"][0]["events"]
        return {ev["event_id"]: ev["pages"][0] for ev in events}

    def test_ignacio_clears_the_anvil_before_turning_and_leaving(self):
        pages = self.scene("398230101", 0, 18, forge.build_398230101, forge.FN_TITLE, (96, 640, 4))
        cmds = pages[200000]["script"]
        i = next(i for i, c in enumerate(cmds) if c.get("text_id") == 210010)
        start = next(c for c in reversed(cmds[:i]) if c["op"] == "actor_move"
                     and c["actor"]["id"] == 200002)
        left, wait, north, _, hide, reset = cmds[i+1:i+7]
        self.assertEqual([c["op"] for c in cmds[i+1:i+7]],
                         ["actor_move", "wait", "actor_move", "sync", "actor_visible", "actor_move"])
        self.assertTrue(all(c["actor"]["id"] == 200002 for c in (left, north, hide, reset)))
        self.assertEqual((left["x"], left["y"]), (358, start["y"]))
        self.assertGreaterEqual(wait["frames"] * left["speed"], (start["x"] - left["x"]) * 10)
        self.assertEqual((north["x"], north["y"]), (left["x"], 226))
        self.assertEqual((hide["visible"], reset["speed"]), (0, 0))

    def test_first_hammer_strike_and_sheathing_happen_during_the_lines(self):
        pages = self.scene("398230102", 0, 6, forge.build_398230102, forge.FN_POSE, (348, 580, 4))
        cmds = pages[200000]["script"]
        for tid, delay, changes in ((210001, 12, [(200002, 0), (200003, 1)]),
                                    (210003, 18, [(200006, 0), (200004, 0), (200001, 1)])):
            start = next(i for i, c in enumerate(cmds) if c.get("text_id") == tid)
            stop = next(i for i, c in enumerate(cmds) if i > start and c["op"] == "sync")
            shot = cmds[start+1:stop]
            self.assertEqual(shot[0]["frames"], delay)
            self.assertEqual([(c["actor"]["id"], c["visible"]) for c in shot
                              if c["op"] == "actor_visible"], changes)
        self.assertEqual([c["dir"] for c in shot if c["op"] == "actor_dir"], [0, 2])

    def test_guards_are_in_the_aisle_and_arena_returns_to_the_same_framing(self):
        rows = [{"row_id": 210001+i, "ko_event_text": "대사"} for i in range(14)]
        with patch.object(duel.ebc, "load_submaps_from_map_cpk", return_value=[(9, 29, 23)]):
            doc = duel.build_398230601({"dialogue": rows}, {duel.FN_GUARD: b"", duel.FN_STND: b""})
        staged = scene_staging.apply("398230601", doc)
        cmds = scene_staging.directors(staged)[0][2]
        poses = {ev["event_id"]: ev["pages"][0] for ev in staged["maps"][0]["events"]}
        for eid, coord in ((200013, duel.POSE_GUARD_LEFT), (200014, duel.POSE_GUARD_FRONT)):
            self.assertEqual((poses[eid]["image_x"], poses[eid]["image_y"]), coord)
        self.assertEqual([c["y"] for c in cmds if c["op"] == "camera"], [928, 928, 500, 928])
        moves = [c for c in cmds if c["op"] == "actor_move"]
        for eid in (200002, 200003):
            y = next(c["y"] for c in moves if c["actor"]["id"] == eid)
            self.assertGreater(y, 320)
            self.assertLess(y + 108, 580)
        self.assertEqual([c["y"] - 928 for c in moves if c["actor"]["id"] == 200009],
                         [583 - 812, 524 - 812, 542 - 812])
        last = {c["actor"]["id"]: (c["x"], c["y"]) for c in moves}
        self.assertEqual([last[i] for i in (200009, 200010, 200015)],
                         [(611, 658), (676, 730), (585, 620)])

    def test_suzume_sheathes_during_line_six_before_the_return_pan(self):
        pages = self.scene("398230602", 9, 14, duel.build_398230602, duel.FN_GUARD, (822, 696, 4))
        pose = pages[200007]
        self.assertEqual((pose["image_x"], pose["image_y"]), duel.POSE_GUARD_LEFT)
        cmds = pages[200000]["script"]
        i = next(i for i, c in enumerate(cmds) if c.get("text_id") == 210006)
        self.assertEqual([c["op"] for c in cmds[i+1:i+7]],
                         ["wait", "actor_visible", "actor_visible", "actor_dir", "sync", "camera"])
        self.assertEqual(cmds[i+1]["frames"], 38)
        self.assertEqual([(c["actor"]["id"], c["visible"]) for c in cmds[i+2:i+4]],
                         [(200007, 0), (200006, 1)])

    def test_suzume_sheathes_before_ignacio_approaches(self):
        import numpy as np
        with patch.object(field, "axe_arc", return_value=[np.zeros((144, 100, 4), np.uint8)]*4):
            pages = self.scene("398230702", 9, 32, duel.build_398230702, duel.FN_AXE, (508, 696, 4))
        cmds = pages[200000]["script"]
        i = next(i for i, c in enumerate(cmds) if c.get("text_id") == 210001)
        self.assertEqual([c["op"] for c in cmds[i+1:i+7]],
                         ["wait", "actor_visible", "actor_visible", "actor_dir", "sync", "actor_move"])
        self.assertEqual([cmds[i+n]["actor"]["id"] for n in (2, 3, 6)], [200007, 200006, 200008])
        i = next(i for i, c in enumerate(cmds) if c.get("text_id") == 210027)
        j = next(i for i, c in enumerate(cmds) if c.get("text_id") == 210028)
        shot = cmds[i:j]
        dodge, approach = [n for n, c in enumerate(shot) if c["op"] == "actor_move"
                           and c["actor"]["id"] in (200006, 200008)]
        hit, recover = [n for n, c in enumerate(shot) if c["op"] == "actor_visible"
                        and c["actor"]["id"] == 200011]
        self.assertTrue(dodge < hit < recover < approach)
        self.assertNotIn("sync", [c["op"] for c in shot[dodge:hit]])
        self.assertGreaterEqual(shot[recover-1]["frames"], 50)
        self.assertEqual((shot[approach]["axis_order"], shot[approach]["speed"]), (1, 36))

    def test_arena_has_two_distinct_attacks_and_a_late_collapse(self):
        rows = [{"row_id": 210001+i, "ko_event_text": "대사"} for i in range(42)]
        with patch.object(duel.ebc, "load_submaps_from_map_cpk", return_value=[(9, 29, 23), (11, 22, 20)]):
            doc = duel.build_398230703({"dialogue": rows}, {duel.FN_GUARD: b"", duel.FN_CRK: b""})
        staged = scene_staging.apply("398230703", doc)
        flags, _ = duel.gate1._check_scene_transitions(staged)
        self.assertEqual(flags, [])
        for sm in staged["maps"]:
            self.assertEqual(len(sm["events"]), len({ev["event_id"] for ev in sm["events"]}))
        runners = {(slot, eid): cmds for slot, eid, cmds in scene_staging.directors(staged)}
        opening, corridor = runners[9, 200001], runners[9, 200000]
        visible = [c["actor"]["id"] for c in opening if c["op"] == "actor_visible" and c["visible"]]
        keys = {200070, 200013, 200075, 200042, 200069, 200079, 200020, 200068,
                200072, 200035, 200073, 200038, 200015, 200074}
        self.assertEqual([eid for eid in visible if eid in keys],
                         [200070, 200013, 200075, 200042, 200069, 200079, 200020, 200068,
                          200072, 200035, 200073, 200038, 200015, 200074, 200072])
        for eid in (200020, 200068):
            path = [c["x"] for c in opening if c["op"] == "actor_move" and c["actor"]["id"] == eid]
            self.assertTrue(path[0] > path[1] < path[2])
        upper, right = [[c["y"] for c in opening if c["op"] == "actor_move" and c["actor"]["id"] == eid]
                        for eid in (200071, 200072)]
        self.assertEqual(upper[-1], right[0])
        self.assertLess(upper[-1], min(upper[0], right[-1]))
        line = {c["text_id"]: i for i, c in enumerate(corridor) if c["op"] == "dialogue"}
        seat = next(i for i, c in enumerate(corridor) if c["op"] == "actor_visible"
                    and c["actor"].get("id") == 200026 and c["visible"])
        self.assertTrue(line[210005] < seat < line[210006])
        entry = corridor[seat:line[210006]]
        self.assertEqual([c["actor"]["id"] for c in entry if c["op"] == "actor_move"], [200030, 200032])
        self.assertEqual([c["axis_order"] for c in corridor[line[210007]:line[210008]]
                          if c["op"] == "actor_move" and c["actor"]["id"] == 200025], [1])

    def test_forge_reveals_blade_before_music_and_lights_the_tilted_pose(self):
        pages = self.scene("398230303", 2, 10, forge.build_398230303, forge.FN_POSE, (348, 580, 4))
        cmds = pages[200000]["script"]
        fade = next(i for i, c in enumerate(cmds) if c["op"] == "fade")
        self.assertEqual([c["op"] for c in cmds[fade-1:fade+2]], ["bgm_fadeout", "fade", "sync"])
        self.assertEqual((cmds[fade]["mode"], cmds[fade]["r"]), (0, 0))
        walk = next(i for i, c in enumerate(cmds) if i > fade and c["op"] == "actor_move")
        self.assertGreaterEqual(sum(c["frames"] for c in cmds[fade:walk] if c["op"] == "wait"),
                                cmds[fade-1]["fade_frames"] + 40)
        first = next(i for i, c in enumerate(cmds) if c.get("text_id") == 210001)
        battle = next(i for i, c in enumerate(cmds) if c.get("name") == forge.BGM_BATTLE_LA07)
        self.assertLess(battle, first)
        self.assertEqual([c["op"] for c in cmds[battle+1:first]], ["actor_dir", "sync"])
        start = next(i for i, c in enumerate(cmds) if c.get("text_id") == 210002)
        stop = next(i for i, c in enumerate(cmds) if c.get("text_id") == 210003)
        reveal = cmds[start:stop]
        white = [c for c in reveal if c["op"] == "fade" and c["r"] == c["g"] == c["b"] == 255]
        self.assertEqual([c["mode"] for c in white], [1, 0])
        self.assertLess(white[1]["speed"], white[0]["speed"])
        i = reveal.index(white[1])
        self.assertEqual(reveal[i+1]["op"], "sync")
        self.assertEqual(reveal[-1]["name"], forge.BGM_GATHERING)
        self.assertEqual([c["name"] for c in cmds if c["op"] == "bgm"],
                         [forge.BGM_BATTLE_LA07, forge.BGM_GATHERING, forge.BGM_GATHERING])
        lights = [c for c in reveal[i+2:] if c["op"] == "actor_visible"]
        for visible in (True, False):
            self.assertEqual([c["actor"]["id"] for c in lights if c["visible"] == visible],
                             list(range(200017, 200035)))
        self.assertEqual([c["frames"] for c in reveal[i+2:] if c["op"] == "wait"], [10]*18)
        self.assertTrue(all(pages[e]["layer"] < pages[200006]["layer"] for e in range(200017, 200035)))
        blade = pages[200010]
        self.assertEqual((blade["image_x"], blade["image_y"]), forge.PROP_KAT_TILT)
        self.assertTrue(all(pages[e]["layer"] < blade["layer"] for e in range(200011, 200017)))

    def test_anvil_light_moves_and_fades_without_changing_other_forge_scenes(self):
        import io
        import numpy as np
        from PIL import Image
        poses = forge._png_bytes(np.zeros((348, 580, 4), np.uint8))
        plain = Image.open(io.BytesIO(forge._smith_glints(poses)))
        self.assertEqual(plain.size, (580, 708))
        atlas = np.asarray(Image.open(io.BytesIO(forge._smith_glints(poses, tilted=True))))
        frames = [atlas[y:y+58, x:x+58, 3] for x, y in forge._ANVIL_LIGHT]
        self.assertEqual(len({f.tobytes() for f in frames}), 18)
        self.assertGreater(frames[8].max(), 220)
        self.assertLess(max(frames[0].max(), frames[-1].max()), 55)
        self.assertTrue(all(f.shape == (58, 58) for f in frames))

    def test_four_fallen_thugs_and_suzume_following_the_last_one(self):
        from PIL import Image
        with patch.object(forge, "_extract_png_from_cpk", return_value=Image.new("RGBA", (58, 58))):
            pages = self.scene("398230402", 6, 23, forge.build_398230402, forge.FN_POSE, (348, 580, 4))
        cmds = pages[200000]["script"]
        first = next(i for i, c in enumerate(cmds) if c.get("text_id") == 210001)
        fade = next(i for i, c in enumerate(cmds) if c["op"] == "fade")
        start = [c for c in cmds[:fade] if c["op"] == "actor_move" and c["actor"]["id"] == 200001]
        self.assertEqual((start[-1]["x"], start[-1]["y"]), forge._p58(548, 585))
        opening = cmds[fade:first]
        moves = [(i, c) for i, c in enumerate(opening) if c["op"] == "actor_move"]
        self.assertEqual([c["actor"]["id"] for _, c in moves], [200005, 200001])
        lead, follow = moves
        self.assertEqual([c["op"] for c in opening[lead[0]+1:follow[0]]], ["wait"])
        self.assertEqual((follow[1]["x"], follow[1]["y"]), (497, 704))
        self.assertEqual(opening[follow[0]+1]["op"], "camera")
        self.assertEqual(opening[follow[0]+1]["y"], 973)
        for eid, cell, flip in ((200003, forge.POSE_THUG_DN, 1), (200004, forge.POSE_THUG_DN, 0),
                                (200006, forge.POSE_RED_DN, 0), (200007, forge.POSE_TUNIC_DN, 1),
                                (200002, forge.POSE_SUZ_READY, 0)):
            page = pages[eid]
            self.assertEqual((page["image_x"], page["image_y"]), cell)
            self.assertEqual(page["revers"], flip)
        self.assertFalse(any(c["op"] in ("actor_visible", "actor_move") and
                             c["actor"]["id"] in (200003, 200004, 200006, 200007) for c in cmds[fade:]))

    def test_pnk_reacts_twice_before_objecting(self):
        pages = self.scene("398230701", 9, 9, duel.build_398230701, duel.FN_POSE, (508, 696, 4))
        cmds = pages[200000]["script"]
        start = next(i for i, c in enumerate(cmds) if c.get("text_id") == 210002)
        stop = next(i for i, c in enumerate(cmds) if c.get("text_id") == 210003)
        gap = cmds[start+1:stop]
        moves = [c for c in gap if c["op"] == "actor_move"]
        self.assertEqual([(c["actor"]["id"], c["x"], c["y"]) for c in moves],
                         [(200002, 835, y) for y in (595, 612, 603, 612)])
        self.assertFalse(any(c["animate"] or c["face_dir"] for c in moves))
        self.assertEqual([c["speed"] for c in moves], [45, 45, 24, 24])
        self.assertEqual([c["frames"] for c in gap if c["op"] == "wait"], [18, 10])

    def test_music_returns_after_the_challenge(self):
        for sid, slot, count, module, build, size, end, start in (
            ("398230401", 6, 14, forge, forge.build_398230401, (348, 580, 4), 8, 13),
            ("398230801", 10, 9, duel, duel.build_398230801, (508, 696, 4), 3, 7),
        ):
            with self.subTest(sid=sid):
                pages = self.scene(sid, slot, count, build, module.FN_POSE, size)
                if sid == "398230801":
                    cmds = pages[200000]["script"]
                    first = next(i for i, c in enumerate(cmds) if c.get("text_id") == 210001)
                    self.assertEqual([c["op"] for c in cmds[first+1:first+3]], ["actor_move", "sync"])
                    self.assertEqual(cmds[first+1]["actor"]["id"], 200003)
                lines, cues = 0, []
                for cmd in pages[200000]["script"]:
                    lines += cmd["op"] == "dialogue"
                    if cmd["op"] in ("bgm", "bgm_fadeout"):
                        cues.append((lines, cmd["op"]))
                self.assertEqual(cues, [(0, "bgm"), (end, "bgm_fadeout"),
                                        (start, "bgm"), (count, "bgm_fadeout")])

    def test_suzume_enters_from_below_before_the_ambush(self):
        pages = self.scene("398230401", 6, 14, forge.build_398230401, forge.FN_POSE, (348, 580, 4))
        cmds = pages[200000]["script"]
        start = next(i for i, c in enumerate(cmds) if c.get("text_id") == 210008)
        stop = next(i for i, c in enumerate(cmds) if c.get("text_id") == 210009)
        shot = cmds[start:stop]
        moves = [(i, c) for i, c in enumerate(shot) if c["op"] == "actor_move"]
        self.assertEqual([c["actor"]["id"] for _, c in moves],
                         [200001, 200001, 200004, 200005, 200006, 200007, 200008])
        self.assertGreater(moves[0][1]["y"], 682 - 544 + 679)
        self.assertEqual(moves[1][1]["y"], 585 - 56)
        self.assertEqual(shot[moves[1][0]+1]["op"], "sync")
        self.assertEqual(shot[moves[-1][0]+1]["frames"], 150)
        self.assertEqual([c["y"] for c in shot if c["op"] == "camera"], [682, 799])

    def test_ridge_cut_and_sparks_precede_the_full_moon(self):
        rows = [{"row_id": 210001+i, "ko_event_text": "대사"} for i in range(9)]
        with patch.object(duel.ebc, "load_submaps_from_map_cpk", return_value=[(10, 22, 40)]):
            doc = duel.build_398230802({"dialogue": rows}, {duel.FN_GUARD: b"", duel.FN_WHT: b""})
        events = scene_staging.apply("398230802", doc)["maps"][0]["events"]
        script = next(ev for ev in events if ev["event_id"] == 200000)["pages"][0]["script"]
        self.assertEqual([(c["y"], c["speed"]) for c in script if c["op"] == "actor_move"
                          and c["actor"]["id"] == 200009], [(1118, 0), (1188, 0), (1118, 0)])
        memory = next(ev for ev in events if ev["event_id"] == 200010)["pages"][0]
        self.assertEqual((memory["image_x"], memory["image_y"]), duel.POSE_GUARD_MEMORY)
        cue = next(i for i, c in enumerate(script) if c.get("name") == duel.BGM_GRANDNAV)
        self.assertEqual((script[cue-1]["op"], script[cue-1]["frames"]), ("wait", 64))
        tail = script[next(i for i, c in enumerate(script) if c.get("text_id") == 210009):]
        self.assertEqual([(c["y"], c["speed"]) for c in tail if c["op"] == "camera"],
                         [(1034, 0), (996, 3), (850, 20)])
        sparks = sorted((ev["event_id"], ev["disp_y"]) for ev in events if ev["event_id"] >= 200052)
        self.assertEqual(len(sparks), 5)
        # Project the measured moving panel edge onto the new camera path.
        for (_, y), panel in zip(sparks, [1156, 1153, 1152, 1149, 1146], strict=True):
            self.assertIn(panel - (y + 96), range(5))
        cut = tail[:next(i for i, c in enumerate(tail) if c["op"] == "sync")]
        self.assertEqual([c["op"] for c in cut],
                         ["dialogue", "wait", "camera", "actor_visible", "actor_visible"])
        self.assertEqual([(c["actor"]["id"], c["visible"]) for c in cut[-2:]],
                         [(200012, 0), (200009, 0)])
        pan = [i for i, c in enumerate(tail) if c["op"] == "camera"]
        hits = [c for c in tail[pan[1]:pan[2]] if c["op"] == "actor_visible"]
        self.assertEqual([(c["actor"]["id"], c["visible"]) for c in hits],
                         [(i, visible) for i in range(200052, 200057) for visible in (1, 0)])

    def test_duel_contacts_before_recoil_and_restores_staged_positions(self):
        import numpy as np
        with patch.object(field, "blade_contact", return_value=[np.zeros((112, 112, 4), np.uint8)]*3):
            pages = self.scene("398230502", 8, 20, duel.build_398230502, duel.FN_AXE, (508, 696, 4))
        cmds = pages[200000]["script"]
        def after(tid):
            start = next(i for i, c in enumerate(cmds) if c.get("text_id") == tid)
            stop = next(i for i, c in enumerate(cmds) if c.get("text_id") == tid+1)
            return cmds[start:stop]

        impact = after(210004)
        for clash in (after(210002), impact):
            self.assertEqual([c["mode"] for c in clash if c["op"] == "fade"
                              and c["r"] == c["g"] == c["b"] == 255 and c["layer"] == 3], [1, 0])
        moves = [(i, c) for i, c in enumerate(impact) if c["op"] == "actor_move" and c["speed"]]
        sparks = [i for i, c in enumerate(impact) if c["op"] == "actor_visible"
                  and 200009 <= c["actor"]["id"] <= 200011]
        self.assertEqual(len(sparks), 6)
        self.assertEqual([c["actor"]["id"] for _, c in moves], [200006, 200005, 200008, 200007])
        self.assertTrue(moves[1][0] < min(sparks) < max(sparks) < moves[2][0])
        self.assertFalse(any(c["animate"] or c["face_dir"] for _, c in moves))
        self.assertEqual([(c["x"], c["y"]) for _, c in moves[2:]], [(426, 224), (435, 397)])


class CameraSpace(unittest.TestCase):
    def test_road_and_sky_cover_the_exposed_seams(self):
        import numpy as np
        shot = np.full((310, 280, 3), 80, np.uint8)
        shot[298:] = 255
        ground = np.full((800, 1102, 4), 80, np.uint8)
        def place(x, y, frames, z):
            self.assertEqual(z, 1)
            block, = frames
            h, w = block.shape[:2]
            self.assertEqual(block[:, :, :3].max(), 80)
            alpha[y:y+h, x:x+w] = block[:, :, 3]
        alpha = np.zeros((900, 1102), np.uint8)
        with patch.object(field, "_frames", side_effect=[iter([shot]), iter([shot])]):
            field._upper_road(place)
            self.assertTrue((alpha[138:750, 228:868] == 255).all())
            self.assertFalse(alpha[817:].any())
            alpha.fill(0)
            field._sky(ground, place)
            self.assertTrue((alpha[250:360, 230:870] == 255).all())
            self.assertFalse(alpha[395:].any())

    def test_forge_adds_height_only(self):
        import numpy as np
        slot = dict(map_id=3, w=2, h=4, hit_grid=bytes(8), base_layer=[(20200, 0)] * 8, objs=[])
        source = dict(chips=[(20200, "ground.png")], submaps=[slot])
        original = layers.mb.parse_map_bin(layers.mb.compile_map_bin(source))
        before = {20200: np.full((58, 58, 4), 255, np.uint8)}
        spec = layers.recipes(["823"])[field.MAP][0]
        targets = {3: spec}
        result, sheets, details = layers.extend(original, before, field.MAP, targets)
        self.assertEqual(result["submaps"][0]["h"], 4 + spec.rows)
        self.assertEqual(details[field.MAP + ":3"], [])
        self.assertFalse(sheets.tiles)
        layers.check_extension(original, result, before, before, set(), targets)
        altered = deepcopy(result)
        altered["submaps"][0]["objs"].append({})
        with self.assertRaisesRegex(ValueError, "Unexpected layer"):
            layers.check_extension(original, altered, before, before, set(), targets)
        with self.assertRaisesRegex(ValueError, "No visual objects"):
            layers.extend(original, before, field.MAP, {3: layers.TallerField(lambda *args: None, 2)})

    def test_headers_match_every_slot_and_reject_double_extension(self):
        recipes = layers.recipes(["823"])[field.MAP]
        for i, height in enumerate((25, 20, 26, 20, 20, 20, 35, 27, 27, 23, 40, 20)):
            actual = field.event_height(i, height)
            self.assertEqual(actual, height + field.EXTRA_ROWS.get(f"{field.MAP}:{i}", 0))
            if actual != height:
                self.assertEqual(recipes[i].rows, actual-height)
                with self.assertRaisesRegex(ValueError, "Unexpected 823 source height"):
                    field.event_height(i, actual)
            elif i in recipes:
                self.assertIs(recipes[i], field.build)

    def test_landing_dust_keeps_lower_edge(self):
        import numpy as np
        clear = np.zeros((308, 280, 3), np.uint8)
        last = clear.copy()
        last[190:207, 100:145] = 100
        with patch.object(field, "_frames", side_effect=[iter([clear]), iter([last])]):
            frame, = field.landing_frames()
        self.assertLessEqual(frame.shape[0], 666 - 578)
        self.assertTrue(frame[197 - 130, 120 - 78, 3])
        self.assertFalse(frame[-1, :, 3].any())

    def test_corridor_wave_crosses_robot_without_a_cutout(self):
        import numpy as np
        shot = np.zeros((310, 280, 3), np.uint8)
        shot[122:138, 130:144] = 240  # Spectator
        shot[239:251, 130:144] = (224, 148, 76)  # Robot
        wave = shot.copy()
        wave[233:262, 105:279] = (255, 200, 135)
        with patch.object(field, "_frames", return_value=iter([shot, wave])):
            clear, impact = field.corridor_impact()
        self.assertFalse(clear[:, :, 3].any())
        self.assertFalse(impact[:70, :, 3].any())
        self.assertTrue(impact[155, 105:279, 3].all())

    def test_axe_light_excludes_separately_moved_robot(self):
        import numpy as np
        shot = np.full((310, 280, 3), 55, np.uint8)
        shot[190:205, 30:80] = (255, 40, 20)
        shot[242:252, 76:86] = 250
        with patch.object(field, "_frames", return_value=iter([shot])):
            arc, = field.axe_arc()
        self.assertEqual(arc.shape, (144, 100, 4))
        self.assertTrue(arc[54, 54, 3])
        self.assertFalse(arc[103, 81, 3])

    def test_arena_dust_and_upper_flash_reject_coloured_actors(self):
        import numpy as np
        floor = np.full((308, 280, 3), 40, np.uint8)
        floor[150:240, ::12] = 195
        shot = floor.copy()
        for y in (20, 184):
            shot[y-4:y+5, 138:147] = (255, 60, 20)
            shot[y-4:y+5, 156:165] = (233, 233, 225)
        shot[224:229, 83:89] = 225
        shot[54:58, 160:165] = 225
        jolts = [np.roll(shot, (y, x), axis=(0, 1)) for x, y in [(-1, 1), (-1, 1), (0, 0), (0, 2)]]
        with patch.object(field, "_frames", side_effect=[iter([floor, *jolts]), iter([shot])]):
            dust = list(field.arena_dust())
            flash, = field.upper_flash()
        self.assertEqual(len(dust), 4)
        for frame in dust:
            self.assertFalse(frame[30, 74, 3])
            self.assertTrue(frame[30, 92, 3])
            self.assertFalse(frame[71, 18, 3])
            self.assertFalse(frame[:, :55, 3].any())
            self.assertFalse(frame[[0, -1], :, 3].any())
        self.assertFalse(flash[20, 42, 3])
        self.assertTrue(flash[20, 60, 3])
        self.assertFalse(flash[55, 62, 3])

    def test_arena_fills_missing_tiles_only(self):
        import numpy as np
        ground = np.full((1334, 1682, 4), 128, np.uint8)
        ground[975:, 1325:, :3] = 0
        ground[1048:, 232:1325, :3] = 0
        parts = []
        field.build(field.MAP + ":9", ground, lambda x, y, frames, z: parts.append((x, y, frames[0], z)))
        covered = np.zeros(ground.shape[:2], dtype=bool)
        for x, y, patch, layer in parts:
            self.assertEqual(layer, 1)
            h, w = patch.shape[:2]
            covered[y:y+h, x:x+w] |= patch[:, :, 3] > 0
        expected = np.zeros_like(covered)
        expected[975:1071, 1325:1458] = True
        expected[1048:1071, 232:1325] = True
        np.testing.assert_array_equal(covered, expected)
