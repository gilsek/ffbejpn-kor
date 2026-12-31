"""Local scene and map checks for 791. No device or packaged QA data needed."""

from io import BytesIO
import inspect
from pathlib import Path
import sys
import unittest
from unittest.mock import patch

import cv2 as cv
import numpy as np
from PIL import Image

ROOT = Path(__file__).resolve().parents[3]
sys.path[:0] = [str(ROOT / "tools"), str(ROOT / "build")]

import event_bin_compiler as eb
import make_791_part1_cpks as first
import make_791_part2_cpks as second
import qa_story_gate1 as gate
from story_backgrounds import scene_checks, scene_links, scene_staging
from story_backgrounds.fields import field_791


def event(doc, slot, eid):
    sm = next(m for m in doc["maps"] if m["map_id"] == slot)
    return next(e for e in sm["events"] if e["event_id"] == eid)


def script(doc, slot):
    return next(s for m, _, s in scene_staging.directors(doc) if m == slot)


def visible_at_lines(commands):
    visible, snapshots = set(), {}
    for c in commands:
        if c["op"] == "actor_visible" and c["actor"].get("id", 0) >= 200000:
            (visible.add if c["visible"] else visible.discard)(c["actor"]["id"])
        if c["op"] == "dialogue":
            snapshots[c["text_id"] - 210000] = visible.copy()
    return snapshots


class Field791(unittest.TestCase):
    def test_rim_only_fills_the_viewport_seam(self):
        ground = np.zeros((1160, 660, 4), np.uint8)
        ground[..., 3] = 255
        source = ground[10:1124, 14:646]
        source[..., :3] = [44, 73, 92]
        source[:, :5, 0] = np.arange(5) + 10
        source[100:150, :20, :3] = 0
        ground.setflags(write=False)
        result = ground.copy()

        def put(x, y, frames, layer, delay=0):
            self.assertEqual((layer, len(frames), delay), (1, 1, 0))
            h, w = frames[0].shape[:2]
            self.assertFalse(ground[y:y+h, x:x+w, :3].any())
            result[y:y+h, x:x+w] = frames[0]

        field_791._rim(ground, 0, put)
        expected = np.pad(source, ((4, 18), (4, 4), (0, 0)), mode="symmetric")
        np.testing.assert_array_equal(result[6:1142, 10:650], expected)
        self.assertFalse(result[110:160, 10:34, :3].any())
        self.assertFalse(result[:, :10, :3].any())

    def test_sand_rim_stops_at_northern_cliff(self):
        ground = np.zeros((40, 900, 4), np.uint8)
        ground[:20, 232:850] = 255
        patches = []
        field_791._rim(ground, 21, lambda x, y, frames, z: patches.append((x, y, frames[0].shape)))
        self.assertEqual([p for p in patches if p[1] == 20], [(698, 20, (20, 158, 4))])

    def test_slash_panels(self):
        ground = np.zeros((1624, 1102, 4), np.uint8)
        ground[232:1346, 232:864] = 255
        panels = {}
        def put(x, y, frames, layer):
            if y >= 1624:
                self.assertEqual(layer, 1)
                self.assertEqual(frames[0].shape, (1136, 640, 4))
                self.assertLessEqual(y + 1136, field_791.event_height(0, 28) * 58)
                panels[x+320, y+568] = frames[0]
        with patch.object(field_791, "_waterfall"):
            field_791.build("29791100.cpk:0", ground, put)
        for center, red in [((548, 2192), 0), ((548, 3352), 255)]:
            self.assertTrue(np.all(panels[center] == (red, 0, 0, 255)))

    def test_variable_width_edges(self):
        for slot, top, end, west, east in [(12, 232, 332, 239, 860), (15, 31, 332, 239, 860),
                                           (20, 115, 858, 241, 858), (8, 338, 442, 232, 879)]:
            ground = np.zeros((1160, 1102, 4), np.uint8)
            ground[..., 3] = 255
            ground[top:1000, 232:864, :3] = [40, 60, 80]
            ground[top:end, 232:west, :3] = 0
            ground[top:end, east:864, :3] = 0
            ground[top:end, west:east, 0] = np.arange(east-west) % 100
            if slot == 20:
                # The dark opening reaches the screen edge at the same
                # height as the middle of the wall, even after padding.
                ground[560:615, west:350, :3] = ground[560:615, 750:east, :3] = 0
                ground[560:615, east:864, :3] = 220
            ground.setflags(write=False)
            result = ground.copy()
            written = np.zeros(ground.shape[:2], bool)

            def put(x, y, frames, layer):
                h, w = frames[0].shape[:2]
                self.assertEqual(layer, 1)
                self.assertFalse(written[y:y+h, x:x+w].any())
                written[y:y+h, x:x+w] = True
                result[y:y+h, x:x+w] = frames[0]

            field_791.build(f"29791100.cpk:{slot}", ground, put)
            with self.subTest(slot=slot):
                if slot == 8:
                    np.testing.assert_array_equal(result[top:end, 879:882], ground[top:end, 876:879][:, ::-1])
                    self.assertFalse(written[end:, 879:882].any())
                    continue
                expected = np.pad(ground[top:end, west:east],
                                  ((4 if slot == 12 else 0, 0), (west-230, 870-east), (0, 0)), mode="symmetric")
                np.testing.assert_array_equal(result[end-len(expected):end, 230:870], expected)
                np.testing.assert_array_equal(result[end:1000, 232:864], ground[end:1000, 232:864])
                self.assertFalse(written[:, :230].any() or written[:, 870:].any())

    @unittest.skipUnless(second.MAP_297911_CPK.is_file(), "Requires local 791 map")
    def test_west_pan(self):
        sid = "397910803"
        scene = second.build_397910803(second.load_part2_dialogues()[sid])
        raw = eb.decompile_event_bin(eb.compile_event_bin(scene))
        doc = scene_links.link(sid, scene_staging.apply(sid, raw))
        lines = scene_checks.scan_scene(sid, doc, scene["extra_files"])["lines"]
        for line in lines[20:24]:
            self.assertEqual(line["camera"], (552, 1030))
            self.assertEqual(line["visible"], [[200001, 100014500, 319, 446]])
        cmds = script(doc, 21)
        start = next(i for i, c in enumerate(cmds) if c.get("text_id") == 210024)
        walk = next(i for i, c in enumerate(cmds) if i > start and c["op"] == "actor_move")
        self.assertEqual(cmds[walk]["actor"]["id"], 200001)
        self.assertEqual((cmds[walk]["x"], cmds[walk]["y"]), (232, 854))
        self.assertEqual((cmds[walk+1]["op"], cmds[walk+1]["x"]), ("camera", 1134))
        self.assertEqual(cmds[walk+2]["op"], "sync")
        self.assertNotIn(200001, visible_at_lines(cmds)[25])

    def test_0808_question_order_and_ride(self):
        sid = "397910803"
        scene = second.build_397910803(second.load_part2_dialogues()[sid])
        raw = eb.decompile_event_bin(eb.compile_event_bin(scene))
        doc = scene_links.link(sid, scene_staging.apply(sid, raw))
        cmds = script(doc, 21)
        line_at = {c["text_id"]: i for i, c in enumerate(cmds) if c["op"] == "dialogue"}
        self.assertLess(line_at[210028], line_at[210029])
        emotes = [(i, c["actor"]["id"], c["emote_id"], c["frames"])
                  for i, c in enumerate(cmds) if c["op"] == "emote"]
        self.assertEqual([(eid, em, frames) for _, eid, em, frames in emotes
                          if eid in (200004, 200005) and em == 6],
                         [(200004, 6, 72), (200005, 6, 72)])
        south = [(c["actor"]["id"], c["x"], c["y"], c["speed"])
                 for c in cmds if c["op"] == "actor_move" and
                 c["actor"]["id"] in (200004, 200005) and c["y"] >= 1200]
        self.assertIn((200004, 1046, 1857, 28), south)
        self.assertIn((200005, 1139, 1827, 27), south)
        after = cmds[line_at[210042] + 1:]
        camera = [c for c in after if c["op"] == "camera"]
        self.assertEqual([(c["x"], c["y"], c["speed"]) for c in camera],
                         [(378, 3059, 0), (378, 2172, 26)])
        swaps = [c for c in after if c["op"] == "actor_visible"]
        self.assertEqual([(c["actor"]["id"], c["visible"]) for c in swaps],
                         [(200004, 0), (200005, 0), (200002, 0), (200003, 0),
                          (200006, 1)])
        ride = [c for c in after if c["op"] == "actor_move" and c["actor"]["id"] == 200006]
        self.assertEqual([(c["x"], c["y"], c["speed"]) for c in ride],
                         [(261, 2830, 12), (261, 2528, 21), (261, 1890, 58)])
        self.assertFalse(any(c["op"] == "actor_visible" and c["actor"]["id"] == 200006
                             and not c["visible"] for c in after))

    def test_foreground(self):
        ground = np.full((1500, 1280, 4), [40, 80, 100, 255], np.uint8)
        ground.setflags(write=False)
        for slot, inside, outside in [
            (2, [(550, 535), (550, 445)], [(550, 420), (550, 560), (450, 490)]),
            (9, [(549, 280), (577, 510)], [(549, 525), (577, 550), (468, 400)]),
            (4, [(607, 582), (578, 1160)], [(579, 590), (578, 1174), (551, 650)]),
            (6, [(550, 471), (609, 465), (634, 388), (665, 425), (711, 475)],
             [(550, 435), (632, 410), (681, 433), (742, 474), (625, 563)]),
            (7, [(710, 685), (365, 1150), (842, 1250), (896, 1260), (1040, 1410)],
             [(710, 641), (365, 1125), (765, 1240), (1010, 1350)]),
            (10, [(573, 1056), (570, 1147)], [(573, 1034), (575, 794)]),
        ]:
            alpha = np.zeros(ground.shape[:2], np.uint8)

            def put(x, y, frames, layer, delay=0):
                self.assertEqual((layer, len(frames), delay), (3, 1, 0))
                art = frames[0]
                h, w = art.shape[:2]
                mask = art[..., 3] != 0
                np.testing.assert_array_equal(art[mask, :3], ground[y:y+h, x:x+w][mask, :3])
                alpha[y:y+h, x:x+w] |= art[..., 3]

            field_791.build(f"29791100.cpk:{slot}", ground, put)
            for x, y in inside:
                self.assertEqual(alpha[y, x], 255)
            for x, y in outside:
                self.assertEqual(alpha[y, x], 0)

    def test_summit_margin(self):
        ground = np.full((1624, 1392, 4), [0, 0, 0, 255], np.uint8)
        ground[:1346, 232:, :3] = [36, 29, 16]
        ground[380:440, 543:630, :3] = [84, 67, 50]
        ground.setflags(write=False)
        result = ground.copy()

        def put(x, y, frames, layer):
            self.assertEqual((x, y, layer, len(frames)), (166, 0, 1, 1))
            result[:1387, 166:] = frames[0]

        # Bright stand-ins for the recording controls and the two viewers.
        # Neither is part of the missing terrain along the viewport edges.
        shot = np.full((448, 402, 3), [23, 36, 41], np.uint8)
        shot[9:56, 10:91] = shot[9:56, 352:397] = 255
        shot[66:80, -1] = 0
        shot[139:218, 114:250] = 255
        with patch.object(field_791, "_field_frames", return_value=[shot]):
            field_791.build("29791100.cpk:14", ground, put)
        opening = np.pad(ground[228:1346, 232:870], ((0, 18), (0, 0), (0, 0)), mode="symmetric")
        np.testing.assert_array_equal(result[251:1387, 168:806], opening)
        np.testing.assert_array_equal(result[115:360, 908:1140], ground[92:337, 972:1204])
        self.assertLess(result[..., :3].max(), 100)
        self.assertTrue(result[:260, 1328:, :3].any())
        self.assertTrue((result[106:125, 1390, :3] > 10).all())
        self.assertFalse(result[310:, 1328:, :3].any())

    @unittest.skipUnless((first.JP_PACK / "112011200.cpk").is_file(), "Requires JP field chips")
    def test_opening_waterfall_before_slash(self):
        ground = np.full((1624, 1102, 4), [60, 65, 80, 255], np.uint8)
        ground.setflags(write=False)
        calls = []
        field_791.build("29791100.cpk:0", ground, lambda *a, delay=0: calls.append((*a, delay)))
        (x, y, frames, layer, delay), = [r for r in calls if len(r[2]) > 1]
        self.assertEqual((x, y, layer, delay), (496, 262, 1, 12))
        self.assertEqual(np.shape(frames), (4, 232, 58, 4))
        self.assertEqual(len({f.tobytes() for f in frames}), 4)
        np.testing.assert_allclose(np.mean(frames, axis=0), ground[y:y+232, x:x+58], atol=0.5)
        np.testing.assert_array_equal(np.ptp(frames, axis=0)[-8:], 0)

    @unittest.skipUnless((first.JP_PACK / "112011200.cpk").is_file(), "Requires JP field chips")
    def test_waterfall(self):
        ground = np.full((600, 500, 4), [85, 95, 105, 255], np.uint8)
        ground.setflags(write=False)
        calls = []
        field_791.build("29791100.cpk:1", ground, lambda *a, delay=0: calls.append((*a, delay)))
        (x, y, frames, layer, delay), = calls
        self.assertEqual((x, y, layer, delay), (406, 232, 1, 12))
        self.assertEqual(np.shape(frames), (4, 348, 58, 4))
        self.assertEqual(len({f.tobytes() for f in frames}), 4)
        np.testing.assert_allclose(np.mean(frames, axis=0), ground[y:y+348, x:x+58], atol=0.5)


@unittest.skipUnless(first.EN_VIDEO.is_file() and first.MAP_297911_CPK.is_file()
                     and (first.JP_PACK / "npc1.cpk").is_file(), "Requires local 791 sources and JP packs")
class Scenes791(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.docs, cls.reports, cls.assets, cls.transitions = {}, {}, {}, {}
        for gen, scenes in [(first, first.load_part1_dialogues()), (second, second.load_part2_dialogues())]:
            assets = gen.build_custom_assets()
            cls.assets[gen.FN_POSE] = Image.open(BytesIO(assets[gen.FN_POSE])).convert("RGBA")
            if gen is second:
                for name in (gen.FN_HIT, gen.FN_HEAL, gen.FN_BOSS):
                    cls.assets[name] = Image.open(BytesIO(assets[name])).convert("RGBA")
            for sid, source in scenes.items():
                build = getattr(gen, "build_" + sid)
                spec = build(source, assets) if "assets" in inspect.signature(build).parameters else build(source)
                raw = eb.decompile_event_bin(eb.compile_event_bin(spec))
                cls.transitions[sid] = gate._check_scene_transitions(raw)[0]
                staged = scene_links.link(sid, scene_staging.apply(sid, raw))
                binary = eb.compile_event_bin(staged)
                doc = eb.decompile_event_bin(binary)
                if eb.compile_event_bin(doc) != binary:
                    raise AssertionError(f"Unstable event encoding for {sid}")
                cls.docs[sid] = doc
                cls.reports[sid] = scene_checks.scan_scene(sid, doc, spec["extra_files"])

    def test_routes_and_dialogue(self):
        self.assertEqual(len(self.reports), 22)
        self.assertEqual(sum(len(r["lines"]) for r in self.reports.values()), 343)
        self.assertEqual(sum(len(r["visits"]) for r in self.reports.values()), 30)
        slots = {m for r in self.reports.values() for m, _ in r["visits"]}
        self.assertEqual(slots, set(range(22)) - {19})
        for sid, r in self.reports.items():
            with self.subTest(scene=sid):
                self.assertEqual(self.transitions[sid], [])
                self.assertEqual(gate._check_scene_transitions(self.docs[sid])[0], [])
                self.assertEqual(r["end"]["op"], "end_scene")
                self.assertEqual(r["issues"], [])
                self.assertEqual([line["tid"] for line in r["lines"]],
                                 list(range(210001, 210001 + len(r["lines"]))))

    def test_shakes_have_an_explicit_end(self):
        starts = stops = 0
        for sid, doc in self.docs.items():
            for slot, _, cmds in scene_staging.directors(doc):
                for i, cmd in enumerate(cmds):
                    if cmd["op"] != "shake":
                        continue
                    if cmd["stop"]:
                        stops += 1
                        continue
                    starts += 1
                    with self.subTest(scene=sid, slot=slot, index=i):
                        self.assertEqual(cmd["duration"], 1)
                        if cmds[i+1]["op"] == "camera":
                            self.assertEqual(cmds[i+2]["op"], "sync")
                            end = i+3
                        else:
                            self.assertEqual(cmds[i+1]["op"], "wait")
                            self.assertGreater(cmds[i+1]["frames"], 0)
                            end = i+2
                        self.assertEqual((cmds[end]["op"], cmds[end]["stop"]), ("shake", 1))
                        if sid == "397910203":
                            self.assertEqual([cmds[i+1]["frames"], cmds[end+1]["frames"]], [14, 50])
        self.assertEqual((starts, stops), (9, 9))

    def test_joint_farewell_uses_local_teller(self):
        data = second.build_397910803(second.load_part2_dialogues()["397910803"])
        self.assertEqual(data["event_teller"].decode().splitlines(), ["300000,나루＆에스트"])
        texts = data["event_text"].decode().splitlines()
        self.assertEqual([i for i, line in enumerate(texts, 1) if "<name=300000>" in line], [35])
        self.assertIn("210035,<name=300000><br>미야옹…… 미얏.<wait=140>", texts)
        self.assertNotIn("<name_npc=100014320>", "".join(texts))

    def test_south_cameras_and_fades(self):
        for sid, slot, height, target in [
            ("397910701", 18, 29, (550, 1076)), ("397910702", 16, 31, (550, 1210)),
            ("397910802", 20, 33, (550, 1326)), ("397910803", 21, 63, (1135, 1936)),
        ]:
            doc = self.docs[sid]
            sm = next(m for m in doc["maps"] if m["map_id"] == slot)
            self.assertEqual(sm["height"], height)
            self.assertIn(target, [tuple(row["camera"]) for row in self.reports[sid]["lines"]])
            self.assertGreaterEqual(height * 58, target[1] + 568)

        for sid, slot in [("397910203", 6), ("397910701", 18), ("397910802", 20)]:
            panel = False
            fades = []
            for cmd in script(self.docs[sid], slot):
                if cmd["op"] == "letterbox":
                    panel = bool(cmd["visible"])
                if cmd["op"] == "fade":
                    self.assertTrue(panel, (sid, cmd))
                    fades.append(cmd["mode"])
            self.assertEqual(fades, [0, 1] * (2 if slot == 20 else 1))
        cmd = script(self.docs["397910203"], 6)
        self.assertEqual([c["y"] for c in cmd if c["op"] == "camera"], [855, 855, 972])

    def test_reposition_under_black(self):
        for sid, slot, after, dest, actors in [
            ("397910802", 20, 210002, (550, 1210), {200001, 200002, 200003}),
            ("397910803", 21, 210042, (378, 3059), {200002, 200003}),
        ]:
            cmds = script(self.docs[sid], slot)
            with self.subTest(sid=sid):
                start, end = [i for i, c in enumerate(cmds)
                              if c.get("text_id") in (after, after + 1)]
                dark, reveal = [i for i in range(start, end) if cmds[i]["op"] == "fade"]
                self.assertEqual([cmds[i]["mode"] for i in (dark, reveal)], [1, 0])
                self.assertEqual(cmds[dark + 1]["op"], "sync")
                self.assertEqual(cmds[reveal + 1]["op"], "sync")
                changes = cmds[dark + 2:reveal]
                self.assertFalse(any(c["op"] in ("wait", "sync") for c in changes))
                camera, = [c for c in changes if c["op"] == "camera"]
                self.assertEqual((camera["x"], camera["y"]), dest)
                self.assertEqual((camera["mode"], camera["speed"]), (0, 0))
                snap = [c for c in changes if c["op"] == "actor_move"]
                self.assertEqual({c["actor"]["id"] for c in snap}, actors)
                self.assertTrue(all(not (c["speed"] or c["animate"] or c["face_dir"]) for c in snap))

        hall = script(self.docs["397910802"], 20)
        line = next(i for i, c in enumerate(hall) if c.get("text_id") == 210003)
        sync = next(i for i in range(line, len(hall)) if hall[i]["op"] == "sync")
        arrivals = hall[line + 1:sync]
        self.assertEqual({c["actor"]["id"] for c in arrivals
                          if c["op"] == "actor_visible" and c["visible"]}, {200002, 200004})
        self.assertEqual({(c["actor"]["id"], c["x"], c["y"]) for c in arrivals
                          if c["op"] == "actor_move" and c["speed"] and c["animate"]},
                         {(200002, 524, 1118), (200004, 576, 854)})

    def test_campfire_and_meals(self):
        doc = self.docs["397910403"]
        fire = event(doc, 10, 200001)
        pg = fire["pages"][0]
        self.assertEqual((fire["width"], fire["height"], pg["layer"]), (116, 116, 3))
        self.assertEqual((fire["disp_x"], fire["disp_y"], fire["disp_scale"]), (530, 736, 91))
        self.assertEqual((pg["anime_setting"], pg["anime_pattern"], pg["anime_frame"]), (1, 4, 8))
        sheet = self.assets[first.FN_POSE]
        x, y = pg["image_x"], pg["image_y"]
        cells = [sheet.crop((x + i*116, y, x + (i+1)*116, y+116)) for i in range(4)]
        self.assertTrue(all(cell.getbbox() for cell in cells))
        self.assertEqual(len({cell.tobytes() for cell in cells}), 4)
        for cell in cells:
            l, t, r, b = cell.getbbox()
            self.assertTrue(0 < l < r < 116 and 0 < t < b < 116)
            # The EN glow spans 37-40 pixels at 402px viewport width.
            alpha = np.asarray(cell.resize((66, 66)))[..., 3]
            self.assertGreater(np.count_nonzero(alpha > 60), 700)
            self.assertFalse(alpha[:15].any())
        cmds = script(doc, 10)
        for n, seen in visible_at_lines(cmds).items():
            self.assertEqual(200001 in seen, n <= 3 or n >= 8)
            self.assertEqual(200002 in seen, n <= 3)
            self.assertEqual(200003 in seen, n in (2, 3))
        last = next(i for i, c in enumerate(cmds) if c.get("text_id") == 210010)
        end = cmds[last+1:]
        off, = [i for i, c in enumerate(end) if c["op"] == "actor_dir"
                and c["actor"].get("id") == 200001 and c["dir"] == 1]
        self.assertGreaterEqual(sheet.height, y+232)
        self.assertIsNone(sheet.crop((x, y+116, x+464, y+232)).getbbox())
        self.assertEqual([(c["x"], c["y"]) for c in end[:off] if c["op"] == "actor_move"
                          and c["actor"].get("id") == 200005], [(537, 625), (537, 711)])
        self.assertEqual([c["frames"] for c in end[:off] if c["op"] == "wait"], [29])
        fade = next(i for i, c in enumerate(end) if c["op"] == "fade")
        self.assertEqual([c["frames"] for c in end[off:fade] if c["op"] == "wait"], [40])

    def test_child_entrance(self):
        doc = self.docs["397910403"]
        cmds = script(doc, 10)
        child = event(doc, 10, 200007)
        pg = child["pages"][0]
        self.assertEqual((pg["anime_setting"], pg["anime_pattern"], pg["anime_frame"]), (0, 4, 20))
        self.assertEqual((child["disp_scale"], pg["layer"]), (159, 2))
        sheet = self.assets[first.FN_POSE]
        x, y = pg["image_x"], pg["image_y"]
        rows = [[sheet.crop((u, v, u+58, v+58)) for u in range(x, x+232, 58)] for v in (y, y+58)]
        self.assertEqual([len({cell.tobytes() for cell in row}) for row in rows], [1, 4])
        self.assertGreater(len({cell.crop((20, 40, 39, 52)).tobytes() for cell in rows[1]}), 2)
        panel, direction = False, None
        fades, walk = [], []
        for c in cmds:
            eid = c.get("actor", {}).get("id")
            if c["op"] == "letterbox":
                panel = bool(c["visible"])
            if c["op"] == "fade":
                fades.append((c["mode"], c["r"], panel))
            if c["op"] == "dialogue":
                self.assertTrue(panel)
                if 210004 <= c["text_id"] <= 210007:
                    self.assertEqual(direction, 0)
            if eid == 200040 and c["op"] == "actor_visible":
                self.assertFalse(c["visible"])
            if eid == 200007 and c["op"] == "actor_dir":
                direction = c["dir"]
            if eid == 200007 and c["op"] == "actor_move":
                walk.append((c["x"], c["y"], c["speed"]))
                if c["speed"]:
                    self.assertEqual((direction, c["animate"], c["face_dir"], panel), (1, 1, 0, False))
        self.assertEqual(walk[-2:], [(527, 1054, 0), (527, 639, 20)])
        self.assertEqual(fades, [(0, 0, False), (1, 255, True), (1, 0, True),
                                 (0, 255, False), (1, 255, True), (0, 255, False), (1, 0, True)])
        self.assertFalse(any(c["op"] in ("flash", "shake") for c in cmds))

    def test_cave_cut_masks_the_empty_room(self):
        cmds = script(self.docs["397910403"], 10)
        first, cover, reveal = [i for i, c in enumerate(cmds) if c["op"] == "fade"][1:4]
        self.assertEqual([cmds[i]["r"] for i in (first, cover, reveal)], [255, 0, 255])
        self.assertEqual((cmds[cover]["speed"], cmds[cover]["hold"]), (32, 26))
        self.assertFalse(any(c["op"] == "wait" for c in cmds[cover+1:reveal]))
        hidden = {c["actor"]["id"] for c in cmds[cover+1:reveal]
                  if c["op"] == "actor_visible" and not c["visible"]}
        self.assertTrue({200001, 200006, 200008} <= hidden)

    def test_canteen_and_escort_paths(self):
        def path(cmds, actor):
            return [(c["x"], c["y"]) for c in cmds if c["op"] == "actor_move"
                    and c["actor"].get("id") == actor]

        entry = script(self.docs["397910201"], 4)
        near, far = path(entry, 200003), path(entry, 200004)
        self.assertEqual([b[0] - a[0] for a, b in zip(near[:3], far[:3])], [156, 146, 146])
        exit_ = script(self.docs["397910501"], 4)
        self.assertEqual(len(path(exit_, 200005)), 1)
        self.assertEqual(len(path(exit_, 200011)), 1)
        self.assertEqual(len({path(exit_, a)[-1] for a in (200002, 200003, 200004)}), 3)
        meal = visible_at_lines(exit_)
        self.assertIn(200004, meal[1])
        self.assertNotIn(200004, meal[2])

        squad = script(self.docs["397910603"], 16)
        left, carried, right = (path(squad, a) for a in (200004, 200002, 200005))
        for i in (-2, -1):
            x, y = carried[i]
            self.assertEqual(left[i], (x+16, y+54))
            self.assertEqual(right[i], (x+92, y+54))
        self.assertEqual(carried[-1], (12, 726))
        after = visible_at_lines(squad)[7]
        self.assertEqual(after, {200001, 200010, 200011})

        gate = next(s for m, e, s in scene_staging.directors(self.docs["397910702"])
                    if (m, e) == (18, 200010))
        self.assertEqual(path(gate, 200005)[2:9], [
            (495, 670), (554, 670), (554, 789), (495, 789),
            (436, 789), (436, 662), (496, 662),
        ])

    def test_three_passes(self):
        doc = self.docs["397910701"]
        pg = event(doc, 18, 200010)["pages"][0]
        self.assertEqual((pg["anime_pattern"], pg["anime_frame"]), (4, 8))
        direction = pg["dir"]
        moves = []
        for c in script(doc, 18):
            if c.get("actor", {}).get("id") != 200010:
                continue
            if c["op"] == "actor_dir":
                direction = c["dir"]
            if c["op"] == "actor_move":
                if c["speed"]:
                    self.assertTrue(c["animate"])
                    self.assertFalse(c["face_dir"])
                    moves.append((start, c["x"], direction))
                start = c["x"]
        self.assertEqual(moves, [(2, 884, 0), (884, 2, 1), (2, 884, 0)])
        # The lower half of each mount must come from the corresponding JP
        # walk row, without a second pair of legs from the rider.
        est = first._extract_png_from_cpk(first.JP_PACK / "npc1.cpk", "npc100014310.png")
        rider = self.assets[second.FN_POSE]
        for row, facing in enumerate([eb.DIR_RIGHT, eb.DIR_LEFT]):
            y = pg["image_y"] + 116 * row
            feet = rider.crop((0, y + 58, 464, y + 116))
            expected = est.crop((0, facing*116+58, 464, (facing+1)*116))
            self.assertEqual(feet.tobytes(), expected.tobytes())
            self.assertGreater(len({feet.crop((x, 0, x+116, 58)).tobytes() for x in range(0, 464, 116)}), 1)

    def test_summit_pan(self):
        sid = "397910503"
        cmds = script(self.docs[sid], 14)
        start, end = [i for i, c in enumerate(cmds) if c.get("text_id") in (210016, 210017)]
        pan = cmds[start+1:end]
        moves = [i for i, c in enumerate(pan) if c["op"] == "camera"]
        self.assertEqual([(pan[i]["x"], pan[i]["y"], pan[i]["speed"]) for i in moves],
                         [(1071, 819, 20), (1071, 568, 20)])
        self.assertTrue(all(pan[i+1]["op"] == "sync" for i in moves))
        self.assertFalse(any(c["op"] == "actor_move" for c in pan))
        lines = self.reports[sid]["lines"]
        self.assertTrue(all(line["camera"] == (486, 819) for line in lines[:16]))
        self.assertEqual(lines[15]["visible"], [[200002, 100014320, 318, 568]])
        for line in lines[16:]:
            self.assertEqual(line["camera"], (1071, 568))
            self.assertEqual(line["visible"], [[200003, 100014400, 231, 289],
                                               [200004, 100014600, 349, 289]])

    def test_gate_impact_timing(self):
        doc = self.docs["397910701"]
        names = {r["id"]: r["name"] for r in doc["extra_resources"]}
        self.assertFalse(any(c["op"] == "flash" for c in script(doc, 18)))
        # EN 1441.00 -> 1444.60, 1447.33 -> 1449.07 and 1451.73 -> 1453.57.
        # Holding a line longer must not postpone a collision until dismissal.
        for h16, h17 in [(318, 266), (540, 480)]:
            holds = [1] * 15 + [h16, h17]
            sim = second.qse.Simulator(doc, names, holds)
            sim.run(set())
            self.assertTrue(sim.ended)
            self.assertEqual(sim.warnings, [])
            start = {d["text_id"]: d["frame"] for d in sim.dlg_records}
            hits = [
                (start[210016] + 216, 200004, 200007, 200014, 386.4, 0),
                (start[210017] + 104, 200011, 200009, 200015, 412.8, 1),
                (start[210017] + h17 + 110, 200005, 200008, None, 470.0, 0),
            ]
            # Snapshots are taken immediately before the commands at a tick.
            frames = {t + dt for t, *_ in hits for dt in (0, 1, 4, 5)}
            snaps = second.qse.Simulator(doc, names, holds).run(frames)
            actors = {t: {a["event_id"]: a for a in s["actors"]} for t, s in snaps.items()}
            for t, standing, fallen, light, x, row in hits:
                with self.subTest(hold=(h16, h17), impact=fallen):
                    self.assertIn(standing, actors[t])
                    self.assertNotIn(fallen, actors[t])
                    self.assertNotIn(standing, actors[t+1])
                    self.assertIn(fallen, actors[t+1])
                    self.assertEqual(snaps[t]["dialogue_open"], light is not None)
                    self.assertEqual(actors[t][200010]["dir"], row)
                    self.assertAlmostEqual(actors[t][200010]["x"], x, places=1)
                    for dt in (0, 1, 4, 5):
                        shown = {200014, 200015}.intersection(actors[t+dt])
                        self.assertEqual(shown, {light} if light and 1 <= dt <= 4 else set())

    def test_gate_lights(self):
        sheet = self.assets[second.FN_HIT]
        self.assertEqual(sheet.size, (232, 116))
        doc = self.docs["397910701"]
        self.assertIn({"id": 2, "name": second.FN_HIT}, doc["extra_resources"])
        alpha = np.asarray(sheet)[..., 3]
        cells = np.hsplit(alpha, 2)
        self.assertFalse(np.array_equal(*cells))
        for i, (x, y) in enumerate([(289, 846), (392, 960)]):
            ev = event(doc, 18, 200014 + i)
            pg = ev["pages"][0]
            self.assertEqual((ev["disp_x"], ev["disp_y"], ev["disp_scale"]), (x, y, 159))
            self.assertEqual((pg["image_id"], pg["image_x"], pg["image_y"], pg["layer"]),
                             (2, 116*i, 0, 1))
            self.assertGreater(cells[i].max(), 180)
            self.assertFalse(cells[i][[0, -1], :].any() or cells[i][:, [0, -1]].any())

    def test_single_recovery(self):
        doc = self.docs["397910702"]
        sheet = self.assets[second.FN_HEAL]
        self.assertEqual(sheet.size, (8*216+116, 4*344))
        self.assertIn({"id": 2, "name": second.FN_HEAL}, doc["extra_resources"])
        cmds = script(doc, 16)
        visible, rows, shown = set(), {}, []
        for c in cmds:
            eid = c.get("actor", {}).get("id", 0)
            if 200006 <= eid < 200014:
                if c["op"] == "actor_visible":
                    (visible.add if c["visible"] else visible.discard)(eid)
                if c["op"] == "actor_dir":
                    rows[eid] = c["dir"]
            if not visible:
                continue
            self.assertNotIn(c["op"], ["sync", "dialogue", "camera", "actor_move", "move_map"])
            if c["op"] == "wait":
                actor, = visible
                obj = event(doc, 16, actor)
                pg = obj["pages"][0]
                self.assertEqual((pg["image_id"], pg["layer"], obj["disp_scale"]), (2, 3, 159))
                x, y = pg["image_x"], pg["image_y"] + rows[actor]*obj["height"]
                a = np.asarray(sheet.crop((x, y, x+obj["width"], y+obj["height"])))[:, :, 3]
                self.assertTrue(a.any())
                self.assertFalse(a[[0, -1], :].any() or a[:, [0, -1]].any())
                shown.append((x, y, c["frames"]))
        self.assertEqual(shown, [(i//4*216, i%4*344, 4 if i == 2 else 2) for i in range(32)])
        self.assertFalse(visible)
        self.assertEqual([c["emote_id"] for c in cmds if c["op"] == "emote"
                          and c["actor"].get("id") in (200005, 200004)],
                         [eb.EMOTE_NAME_TO_ID["anger"], eb.EMOTE_NAME_TO_ID["exclamation"]])

    def test_gate_return_strike(self):
        doc = self.docs["397910702"]
        light = event(doc, 18, 200008)
        page = light["pages"][0]
        self.assertEqual((light["disp_x"], light["disp_y"], light["disp_scale"]), (461, 639, 159))
        self.assertEqual((page["image_id"], page["image_x"], page["image_y"], page["layer"]),
                         (2, 8*216, 0, 3))
        self.assertFalse(page["default_visible"])
        self.assertFalse(any(c.get("actor", {}).get("id") == 200008 for c in script(doc, 18)))
        alpha = np.asarray(self.assets[second.FN_HEAL])[:, 8*216:, 3]
        self.assertGreater(alpha[58, 58], 180)
        self.assertFalse(alpha[115:].any() or alpha[0].any() or alpha[:, [0, -1]].any())
        # The local flash fits between d21 and d22. The soldier flies
        # north while d22 is still open, then stays gone through d23.
        names = {r["id"]: r["name"] for r in doc["extra_resources"]}
        holds = [1]*20 + [146, 92, 1]
        sim = second.qse.Simulator(doc, names, holds)
        sim.run(set())
        self.assertTrue(sim.ended)
        self.assertEqual(sim.warnings, [])
        start = {d["text_id"]: d["frame"] for d in sim.dlg_records}
        hit = start[210021] + holds[20] + 34
        launch = start[210022]
        self.assertEqual(launch, hit + 8)
        ticks = set(range(hit, launch+22)) | {start[210001], start[210016], start[210021]+1, start[210023]}
        snaps = second.qse.Simulator(doc, names, holds).run(ticks)
        actors = {t: {a["event_id"]: a for a in s["actors"]} for t, s in snaps.items()}
        self.assertEqual({t-hit for t in ticks if 200008 in actors[t] and actors[t][200008]["dir"] == 0},
                         {1, 2, 3, 4})
        self.assertEqual(actors[start[210021]+1][200008]["dir"], 1)
        self.assertNotIn(200008, actors[launch+1])
        for frame in range(launch+1, launch+21):
            soldier = actors[frame][200005]
            self.assertTrue(snaps[frame]["dialogue_open"])
            self.assertEqual(soldier["x"], 496)
            self.assertLess(soldier["y"], actors[frame-1][200005]["y"])
        self.assertLess(actors[launch+20][200005]["y"] + 108, snaps[launch+20]["cam"][1]-568)
        self.assertNotIn(200005, actors[launch+21])
        self.assertNotIn(200005, actors[start[210023]])

    def test_weapon_changes(self):
        for sid in ("397910502", "397910602", "397910702", "397910802"):
            self.assertFalse(any(c["op"] == "flash" for _, _, cmds in scene_staging.directors(self.docs[sid])
                                 for c in cmds), sid)
        cave = script(self.docs["397910602"], 15)
        end = cave[next(i for i, c in enumerate(cave) if c.get("text_id") == 210008)+1:]
        self.assertEqual([(c["op"], c.get("visible")) for c in end if c["op"] in
                          ("letterbox", "actor_visible")],
                         [("letterbox", 0), ("actor_visible", 0), ("actor_visible", 1)])
        hall = script(self.docs["397910802"], 20)
        self.assertIn(200040, visible_at_lines(hall)[19])
        charge = hall[next(i for i, c in enumerate(hall) if c.get("text_id") == 210019)+1:]
        pan = [(i, c["y"], c["speed"]) for i, c in enumerate(charge) if c["op"] == "camera"]
        self.assertEqual([p[1:] for p in pan], [(884, 40), (683, 40)])
        swap = charge[pan[0][0]+1:pan[1][0]]
        self.assertEqual([(c["actor"]["id"], c["visible"]) for c in swap if c["op"] == "actor_visible"],
                         [(200040, 0), (200008, 1)])
        self.assertEqual([(c["actor"]["id"], c["x"], c["y"], c["speed"]) for c in charge
                          if c["op"] == "actor_move"], [(200040, 465, 575, 40), (200008, 465, 575, 0)])

    def test_red_cut(self):
        doc = self.docs["397910101"]
        opening = script(doc, 0)
        self.assertFalse(any(c["op"] == "flash" for c in opening))
        self.assertEqual([c["se_id"] for c in opening if c["op"] == "se"], [461, 379, 101])
        self.assertEqual([c["fade_frames"] for c in opening if c["op"] == "bgm_fadeout"], [60])
        cliff = script(doc, 1)
        title = next(i for i, c in enumerate(cliff) if c["op"] == "event_title")
        self.assertEqual([c["frames"] for c in cliff[title:] if c["op"] == "se_fadeout"], [60])
        cut = opening[next(i for i, c in enumerate(opening) if c["op"] == "fade" and c["mode"] == 1):]
        self.assertEqual([(c["x"], c["y"], c["speed"]) for c in cut if c["op"] == "camera"],
                         [(548, 2192, 0), (548, 3352, 0), (548, 2192, 0)])
        self.assertEqual([c["frames"] for c in cut if c["op"] == "wait"], [28, 54, 60, 54])
        self.assertEqual([c["op"] for c in cut if c["op"] != "sync"],
                         ["fade", "camera", "fade", "wait", "se", "wait", "se", "camera", "wait",
                          "camera", "wait", "fade", "move_map"])
        exit_group = self.line_group("397910101", 1, 3)
        self.assertEqual([c["op"] for c in exit_group], ["dialogue", "wait", "actor_move"])
        self.assertGreater(exit_group[-1]["x"], 850)

    def test_ryuka_silences(self):
        for sid, slot, expected in (
            ("397910501", 4, [(4, 240)]),
            ("397910603", 16, [(16, 180), (20, 60)]),
        ):
            with self.subTest(scene=sid):
                fades, n = [], 0
                for cmd in script(self.docs[sid], slot):
                    if cmd["op"] == "dialogue":
                        n += 1
                    elif cmd["op"] == "bgm_fadeout":
                        fades.append((n, cmd["fade_frames"]))
                self.assertEqual(fades, expected)

    def test_guard_pause_and_charge_music(self):
        for sid, director, cues, fades in (
            ("397910702", (18, 200010), [(15, "la315"), (18, "la309")], [(16, 132), (23, 60)]),
            ("397910802", (20, 200000), [(0, "la317"), (2, "la305"), (13, "la107"), (18, "la328")],
             [(12, 120), (17, 120), (19, 60)]),
        ):
            with self.subTest(scene=sid):
                starts, stops = [], []
                cmds = next(s for m, e, s in scene_staging.directors(self.docs[sid])
                            if (m, e) == director)
                n = next(c["text_id"] for c in cmds if c["op"] == "dialogue") - 210001
                for cmd in cmds:
                    if cmd["op"] == "dialogue":
                        n = cmd["text_id"] - 210000
                    elif cmd["op"] == "bgm":
                        starts.append((n, cmd["name"].split("_")[0]))
                    elif cmd["op"] == "bgm_fadeout":
                        stops.append((n, cmd["fade_frames"]))
                self.assertEqual(starts, cues)
                self.assertEqual(stops, fades)

    def test_action_sounds(self):
        expected = {
            "397910102": [101, 379, 101],
            "397910302": [181, 101, 101, 101, 343, 343, 101] + [343]*7 + [101],
            "397910701": [413]*7 + [8, 8] + [413]*6 + [8],
            "397910702": [25, 14, 101, 8, 440],
            "397910802": [98, 98, 98, 379],
            "397910803": [91, 343],
        }
        for sid, ids in expected.items():
            with self.subTest(scene=sid):
                cmds = [c for _, _, row in scene_staging.directors(self.docs[sid]) for c in row]
                self.assertEqual([c["se_id"] for c in cmds if c["op"] == "se"], ids)

    def test_volley_keeps_first_impact_in_sync(self):
        group = self.line_group("397910701", 18, 16)
        frame, cues = 0, []
        for c in group:
            if c["op"] == "wait":
                frame += c["frames"]
            elif c["op"] == "se":
                cues.append((frame, c["se_id"]))
        self.assertEqual(cues, [(i, 413) for i in range(84, 115, 5)] + [(216, 8)])

    def test_hall_weapon_turns_during_the_warning(self):
        doc = self.docs["397910802"]
        names = {r["id"]: r["name"] for r in doc["extra_resources"]}
        self.assertEqual(names[2], second.FN_BOSS)
        side = self.assets[second.FN_BOSS].crop((116, 0, 232, 116))
        self.assertIsNotNone(side.getbbox())
        for eid, mirror in [(200007, 0), (200009, 1)]:
            page = event(doc, 20, eid)["pages"][0]
            self.assertFalse(page["default_visible"])
            self.assertEqual((page["image_id"], page["image_x"], page["image_y"], page["revers"]),
                             (2, 116, 0, mirror))

        # EN 1770.57..1774.17. Two impacts 1.65 s apart, on a fixed camera.
        tick, hits = 0, []
        for c in self.line_group("397910802", 20, 15):
            if c["op"] == "wait":
                tick += c["frames"]
            elif c["op"] == "se":
                hits.append((tick, c["se_id"]))
        self.assertEqual(hits, [(71, 98), (170, 98)])
        for hold in (1, 360):
            holds = [1] * 14 + [hold]
            sim = second.qse.Simulator(doc, names, holds)
            sim.run(set())
            self.assertTrue(sim.ended)
            self.assertEqual(sim.warnings, [])
            start = {d["text_id"]: d["frame"] for d in sim.dlg_records}
            t = start[210015]
            self.assertGreater(start[210016], t + 232)
            snaps = second.qse.Simulator(doc, names, holds).run(set(range(t, t+234)))
            last_x = 442
            for dt in range(234):
                snap = snaps[t+dt]
                actor, = [a for a in snap["actors"] if a["event_id"] in (200006, 200007, 200009)]
                facing = 200006 if dt <= 16 or dt > 232 else 200009 if 62 < dt <= 162 else 200007
                self.assertEqual(actor["event_id"], facing)
                self.assertEqual(snap["cam"], snaps[t]["cam"])
                self.assertEqual(actor["y"], 335)
                self.assertLessEqual(abs(actor["x"] - last_x), 6)
                last_x = actor["x"]
                if dt in (60, 159, 214):
                    self.assertEqual(last_x, {60: 706, 159: 178, 214: 442}[dt])
                    if hold == 360:
                        self.assertTrue(snap["dialogue_open"])

    def test_tail_cue_plays_once_before_the_cut(self):
        cmds = script(self.docs["397910803"], 21)
        start = next(i for i, c in enumerate(cmds) if c.get("text_id") == 210042)
        end = next(i for i in range(start+1, len(cmds)) if cmds[i]["op"] == "fade")
        # The four audible sweeps are already present in SE 91.
        cues = [(c["op"], c.get("frames", c.get("se_id"))) for c in cmds[start+1:end]
                if c["op"] in ("wait", "se")]
        self.assertEqual(cues, [("wait", 48), ("se", 91), ("wait", 72)])

    def line_group(self, sid, slot, n):
        cmds = script(self.docs[sid], slot)
        i = next(i for i, c in enumerate(cmds) if c.get("text_id") == 210000+n)
        stop = next(j for j in range(i+1, len(cmds)) if cmds[j]["op"] == "sync")
        return cmds[i:stop]

    def assert_effect_rows(self, doc, mid, actor, line, sequence, waits):
        page = event(doc, mid, actor)["pages"][0]
        self.assertFalse(page["default_visible"])
        self.assertEqual(page["dir"], 0)
        steps = script(doc, mid)
        positions = {c["text_id"]: i for i, c in enumerate(steps) if c["op"] == "dialogue"}
        phases = [(i, c["dir"]) for i, c in enumerate(steps)
                  if c["op"] == "actor_dir" and c["actor"].get("id") == actor]
        self.assertEqual([row for i, row in phases], [3, *sequence, 3])
        self.assertLess(phases[0][0], next(i for i, c in enumerate(steps) if c["op"] == "fade"))
        self.assertEqual([c["visible"] for c in steps
                          if c["op"] == "actor_visible" and c["actor"].get("id") == actor], [1])
        start, end = phases[1][0], phases[-1][0]
        self.assertTrue(positions[line] < start < end < positions[line+1])
        self.assertEqual([c["frames"] for c in steps[start:end] if c["op"] == "wait"], waits)
        x, y = page["image_x"], page["image_y"]
        obj = event(doc, mid, actor)
        w, h = obj["width"], obj["height"]
        sheet = self.assets[first.FN_POSE]
        self.assertLessEqual(y+4*h, sheet.height)
        self.assertIsNone(sheet.crop((x, y+3*h, x+w, y+4*h)).getbbox())
        for level in range(3):
            top = y + level*h
            alpha = np.asarray(sheet.crop((x, top, x+w, top+h)))[..., 3]
            self.assertGreater(np.count_nonzero(alpha > 50), 50)

    def test_spear_arc_between_lines_three_and_four(self):
        self.assert_effect_rows(self.docs["397910302"], 8, 200007, 210003,
                                [0, 1, 2], [8, 6, 15, 39])

    def test_cave_eyes_and_arrivals(self):
        doc = self.docs["397910102"]
        steps = script(doc, 2)
        positions = {c["text_id"]: i for i, c in enumerate(steps) if c["op"] == "dialogue"}
        eye = event(doc, 2, 200005)["pages"][0]
        self.assert_effect_rows(doc, 2, 200005, 210008,
                                [0, 1, 2, 1, 0], [14, 32, 126, 13, 9])
        x, y = eye["image_x"], eye["image_y"]
        sheet = self.assets[first.FN_POSE]
        peaks = []
        for level in (0, 1, 2):
            top = y + level*58
            alpha = np.asarray(sheet.crop((x, top, x+58, top+58)))[..., 3]
            self.assertFalse(alpha[[0, -1]].any() or alpha[:, [0, -1]].any())
            peaks.append(int(alpha.max()))
            for half in (alpha[:28], alpha[28:]):
                self.assertGreater(np.count_nonzero(half > 50), 5)
        self.assertTrue(peaks[0] < peaks[1] < peaks[2])
        last = steps[positions[210010]:]
        self.assertEqual([c["actor"]["id"] for c in last if c["op"] == "actor_move"],
                         [200001, 200004])
        self.assertFalse(any(c["op"] == "letterbox" and not c["visible"] for c in last))
        self.assertEqual([(c["x"], c["y"]) for c in script(doc, 3) if c["op"] == "actor_move"],
                         [(495, 871), (495, 712)])

    def test_tunnel_and_plateau(self):
        tunnel = script(self.docs["397910303"], 9)
        end = tunnel[next(i for i, c in enumerate(tunnel) if c.get("text_id") == 210010):]
        self.assertEqual([(c["actor"]["id"], c["x"], c["y"]) for c in end if c["op"] == "actor_move"],
                         [(200001, 496, 1016), (200002, 554, 994)])
        self.assertEqual([c["frames"] for c in end if c["op"] == "wait"], [113])
        mat = script(self.docs["397910401"], 10)
        self.assertEqual([c["visible"] for c in mat if c["op"] == "letterbox"], [0, 1])
        self.assertLess(max(c["y"] for c in mat if c["op"] == "actor_move"), 900)
        plateau = script(self.docs["397910402"], 11)
        arrival = [c for c in plateau if c["op"] == "actor_visible" and c["visible"]
                   and c["actor"].get("id", 0) >= 200001]
        self.assertEqual([c["actor"]["id"] for c in arrival[:6]],
                         [200006, 200003, 200002, 200004, 200001, 200005])
        self.assertEqual({c["x"] for c in plateau if c["op"] == "actor_move"
                          and c["actor"]["id"] == 200006}, {463})

    def test_stairs_and_desert(self):
        s = script(self.docs["397910301"], 7)
        seen = visible_at_lines(s)
        self.assertIn(200006, seen[1])
        self.assertNotIn(200007, seen[1])
        for eid, stop in [(200002, (325, 770)), (200001, (329, 718))]:
            legs = [(c["x"], c["y"]) for c in s if c["op"] == "actor_move"
                    and c["actor"]["id"] == eid and c["axis_order"] == 1]
            self.assertEqual(legs[:2], [(493, 661), stop])
        for line in self.reports["397910803"]["lines"][35:42]:
            self.assertEqual({a[0] for a in line["visible"]}, {200004, 200005})
            self.assertTrue(all(55 <= x < 585 and 55 <= y < 650 for _, _, x, y in line["visible"]))


if __name__ == "__main__":
    cv.setNumThreads(1)
    unittest.main()
