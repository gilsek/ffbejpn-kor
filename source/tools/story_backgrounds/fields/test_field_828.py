"""Regression checks for the mine, village and two painting sequences."""
from pathlib import Path
import sys
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[3]
sys.path[:0] = [str(ROOT / "tools"), str(ROOT / "build")]

import event_bin_compiler as eb
import qa_story_gate1 as gate
from story_backgrounds import field_layers, scene_staging
from story_backgrounds.fields import field_828


class TestField828(unittest.TestCase):
    def test_part1_shakes_have_a_bounded_horizontal_lifetime(self):
        import make_828_part1_cpks as part1
        from story_backgrounds.acceptance import scene_script

        maps = [(1, 23, 32), (3, 28, 46), (4, 19, 30), (5, 19, 27), (6, 23, 31), (7, 19, 34)]
        assets = {name: b"" for name in (part1.FN_POSE, part1.FN_WORK, part1.FN_P402)}
        dialogues = part1.load_part1_dialogues()
        # (preceding dialogue, horizontal amplitude, wait ticks). Check
        # the compiled playback order, including multi-map staging edits.
        expected = {
            "398280102": [(14, 4, 32), (22, 5, 92), (29, 5, 96)],
            "398280201": [(9, 5, 108)],
            "398280302": [(5, 4, 76)],
            "398280401": [],
            "398280402": [],
        }
        fixed_camera_holds = {
            "398280401": [(33, 14), (35, 10), (36, 14)],
            "398280402": [(0, 14), (3, 10), (10, 10)],
        }
        for sid, cues in expected.items():
            with self.subTest(sid=sid), patch.object(eb, "load_submaps_from_map_cpk", return_value=maps):
                doc = getattr(part1, "build_" + sid)(dialogues[sid], assets)
                staged = scene_staging.apply(sid, eb.decompile_event_bin(eb.compile_event_bin(doc)))
                script = list(scene_script(eb.decompile_event_bin(eb.compile_event_bin(staged))))
                found = []
                waits = []
                lines = 0
                for i, cmd in enumerate(script):
                    if cmd["op"] == "dialogue":
                        lines += 1
                    if cmd["op"] == "wait":
                        waits.append((lines, cmd["frames"]))
                    if cmd["op"] != "shake" or cmd["stop"]:
                        continue
                    self.assertEqual((cmd["code"], cmd["duration"], cmd["speed"]), (0x11, 1, 0))
                    wait, stop = script[i + 1:i + 3]
                    self.assertEqual((wait["op"], stop["op"], stop.get("stop")), ("wait", "shake", 1))
                    self.assertNotEqual(script[i + 3]["op"], "wait")
                    found.append((lines, cmd["power"], wait["frames"]))
                self.assertEqual(found, cues)
                self.assertEqual(sum(c["op"] == "shake" for c in script), 2 * len(cues))
                for hold in fixed_camera_holds.get(sid, []):
                    self.assertEqual(waits.count(hold), 1)

    def test_upper_forge_alert_clears_the_status_bar(self):
        import make_828_part1_cpks as part1

        sid = "398280102"
        with patch.object(eb, "load_submaps_from_map_cpk", return_value=[(1, 23, 32)]):
            doc = part1.build_398280102(part1.load_part1_dialogues()[sid],
                                        {part1.FN_POSE: b"", part1.FN_WORK: b""})
        staged = scene_staging.apply(sid, eb.decompile_event_bin(eb.compile_event_bin(doc)))
        script = scene_staging._script(staged, 1, 200000)
        start, end = [next(i for i, c in enumerate(script) if c.get("text_id") == tid)
                      for tid in (210009, 210010)]
        alerts = [c for c in script[start:end] if c["op"] == "emote" and c["frames"] == 42]
        self.assertEqual([c["actor"]["id"] for c in alerts], list(range(200003, 200012)))
        self.assertTrue(all(c["offset_x"] == 0 and c["emote_id"] == 1 for c in alerts))
        self.assertEqual([c["offset_y"] for c in alerts if c["actor"]["id"] != 200004], [-10] * 8)
        # 1080p capture: the adjacent marker peaks at y=93. The centre actor
        # stands 35 map units higher. Keep the marker between HUD and helmet.
        y = {c["actor"]["id"]: c["y"] for c in script[:start] if c["op"] == "actor_move"}
        delta = alerts[1]["offset_y"] - alerts[0]["offset_y"]
        self.assertGreaterEqual(93 + (y[200004] - y[200003] + delta) * 1080 / 640, 85)
        self.assertLessEqual(143 + delta * 1080 / 640, 205)

    def test_wind_interval_limits_error_across_both_scroll_rates(self):
        phases = field_828._VORTEX_OFFSETS
        puts = []
        with patch.object(field_828, "_vortex_frames", return_value=phases):
            field_828.build(field_828.MAP + ":18", None, lambda *args: puts.append(args))
        (x, y, frames, layer, ticks), = puts
        self.assertEqual((x, y, frames, layer), (230, 193, phases, 1))
        # Both rates share one map clock. Reference cycles take 40 or 28 frames at 30 fps.
        cycle = len(frames) * ticks
        self.assertLessEqual(max(abs(cycle - target) for target in (80, 56)), 14)

    def test_airborne_anchor_survives_the_initial_move_and_flash(self):
        import make_828_part2_cpks as part2

        sid = "398280802"
        maps = [(13, 20, 21), (14, 19, 21), (17, 19, 27), (18, 19, 27)]
        with patch.object(eb, "load_submaps_from_map_cpk", return_value=maps):
            doc = part2.build_398280802(part2.load_part2_dialogues()[sid],
                                        {part2.FN_POSE: b"", part2.FN_RAYS: b"", part2.FN_FLY: b""})
        staged = scene_staging.apply(sid, eb.decompile_event_bin(eb.compile_event_bin(doc)))
        room = next(m for m in staged["maps"] if m["map_id"] == 18)
        actor = next(e for e in room["events"] if e["event_id"] == 200003)
        script = scene_staging._script(staged, 18, 200000)
        moves = [c for c in script if c["op"] == "actor_move" and c["actor"]["id"] == 200003]
        self.assertEqual([(c["x"], c["y"]) for c in script if c["op"] == "camera"], [(550, 780)] * 2)
        self.assertEqual((actor["width"], actor["height"], actor["disp_scale"]), (58, 116, 186))
        self.assertEqual((actor["disp_x"], actor["disp_y"]), (496, 555))
        self.assertEqual([(c["relative"], c["x"], c["y"]) for c in moves], [(0, 496, 555)])
        self.assertEqual([c["text_id"] for c in script if c["op"] == "dialogue"], [210005, 210006, 210007])
        show, = [c for c in script if c["op"] == "actor_visible"
                 and c["actor"].get("id") == 200003 and c["visible"]]
        self.assertLess(script.index(moves[0]), script.index(show))
        first_line = next(i for i, c in enumerate(script) if c["op"] == "dialogue")
        white = [i for i, c in enumerate(script) if c["op"] == "fade"
                 and c["r"] == c["g"] == c["b"] == 255 and c["layer"] == 3]
        self.assertEqual([script[i]["mode"] for i in white], [1, 0])
        cover, reveal = white
        self.assertEqual(script[cover+1]["op"], "sync")
        self.assertLess(cover+1, script.index(show))
        self.assertLess(script.index(show), reveal)
        self.assertEqual([(c["actor"]["id"], c["visible"]) for c in script[cover:reveal]
                          if c["op"] == "actor_visible"], [(200001, 0), (200003, 1), (200017, 0)])
        white_ticks = sum(c["frames"] for c in script[cover:reveal] if c["op"] == "wait")
        self.assertEqual(white_ticks, 12)
        # A synced fade with zero hold exposed the changed image during the wait.
        self.assertIn(script[cover]["hold"] - white_ticks, range(1, 5))
        self.assertEqual(script[reveal+1]["op"], "sync")
        self.assertLess(reveal+1, first_line)

    def test_line_seven_does_not_wait_for_the_alerts_to_expire(self):
        import make_828_part2_cpks as part2

        sid = "398280702"
        with patch.object(eb, "load_submaps_from_map_cpk", return_value=[(3, 28, 46)]):
            doc = part2.build_398280702(part2.load_part2_dialogues()[sid], {part2.FN_WAVE: b""})
        staged = scene_staging.apply(sid, eb.decompile_event_bin(eb.compile_event_bin(doc)))
        script = scene_staging.directors(staged)[0][2]
        lines = {c["text_id"]: i for i, c in enumerate(script) if c["op"] == "dialogue"}
        self.assertEqual(list(lines), list(range(210001, 210018)))
        cue = script[lines[210006]+1:lines[210008]]
        start = cue.index(script[lines[210007]])
        end = next(i for i in range(start+1, len(cue)) if cue[i]["op"] == "sync")
        ticks, alerts = 0, {}
        for cmd in cue[start+1:end]:
            if cmd["op"] == "wait":
                ticks += cmd["frames"]
            elif cmd["op"] == "emote" and cmd["emote_id"] == 1:
                alerts[cmd["actor"]["id"]] = (ticks, cmd["frames"])
        self.assertEqual(alerts, {eid: (18, 90) for eid in range(200011, 200017)})
        self.assertGreaterEqual(ticks, 18 + 90)
        self.assertEqual(cue[end+1]["op"], "actor_visible")
        self.assertEqual(cue[end+1]["visible"], 0)

    def test_gallery_vertical_pan_stays_inside_sharp_columns(self):
        # The packed background is blurred from x=2099 to its right edge at 2142.
        # Exercise both the common and episode camera edits in playback order.
        script = [dict(op="camera", x=x, y=y) for x, y in [
            (724, 1145), (724, 1145), (724, 882), (552, 882), (724, 882),
            (1822, 882), (1822, 800)]]
        doc = dict(maps=[dict(map_id=0, events=[dict(event_id=200000, pages=[dict(script=script)])])])
        for op in scene_staging.STAGING["398280101"]:
            if op[0] == "camera" and op[1] == 0:
                scene_staging.EDITS["camera"](doc, *op[1:])
        start, end = script[-2:]
        self.assertEqual(start["x"], end["x"])
        self.assertEqual(end["x"] + 320, 2099)  # exclusive right edge
        self.assertEqual((start["y"], end["y"]), (870, 800))

    def test_village_pan_reveals_stationary_painter(self):
        moves = [op for op in scene_staging.STAGING["398280202"]
                 if op[:4] == ["place", 9, 200000, 200013]]
        self.assertEqual([op[4] for op in moves], [0, 1, 2, 3])
        self.assertEqual([op[-1] for op in moves[:2]], [[636, 298], [491, 363]])

    def test_mine_cart_does_not_replace_flame(self):
        path = ROOT / "build/out/v028/repair51/candidate-final/cpks" / field_828.MAP
        if not path.exists() or not (eb.DEFAULT_JP_PACK / "121010300.cpk").exists():
            self.skipTest("Local mine and workshop assets required")
        doc, _, sheets = field_layers.read_map(path)
        ground = field_layers.base_pixels(next(m for m in doc["submaps"] if m["map_id"] == 5), sheets)
        objects = []
        field_828.build(field_828.MAP + ":5", ground,
                        lambda x, y, frames, layer, delay=0: objects.append((x, y, frames, layer, delay)))
        cart, flame = objects
        self.assertEqual((cart[0], cart[1], cart[3]), (115, 482, 1))
        self.assertGreater((cart[2][0][:, 232 - cart[0]:, 3] > 128).sum(), 1000)
        self.assertEqual((flame[0], flame[1], len(flame[2]), flame[4]), (463, 511, 4, 15))

    def test_painting_cuts_require_exact_timing_and_position(self):
        for image, actor, camera, poses in [
            ("c828p1_p301.png", 200011, (552, 820), [
                (200011, True, 489, 1422, 0), (200011, False, 489, 783, 219.5),
                (200013, True, 345, 471, 239.5), (200013, False, 345, 471, 307.5),
                (200012, True, 648, 662, 345.5), (200012, False, 648, 662, 423.5),
                (200015, True, 232, 252, 423.5), (200014, True, 489, 1145, 423.5)]),
            ("c828p2_pnt.png", 200014, (550, 1331), [
                (200014, True, 496, 1882, 0), (200014, False, 496, 1582, 259.5),
                (200014, True, 461, 1192, 301.5), (200014, False, 461, 1192, 381.5),
                (200014, True, 583, 1127, 479.5), (200014, False, 583, 1127, 545.5),
                (200022, True, 230, 763, 545.5), (200014, True, 496, 1572, 545.5)]),
        ]:
            with self.subTest(image):
                doc = dict(extra_resources=[dict(name=image)])
                room = dict(map_id=2, events=[dict(event_id=actor, pages=[dict(npc_id=100017600)])])
                cues = [dict(idx=i, actor_id=eid, new_v=visible, x=x, y=y, frame=t,
                             cam_x=camera[0], cam_y=camera[1])
                        for i, (eid, visible, x, y, t) in enumerate(poses)]
                self.assertEqual(gate._painting_cuts(doc, room, 200000, 0, cues), {1, 2, 3, 4, 5})
                self.assertFalse(gate._painting_cuts(doc, room, 200000, 0, cues[:-1]))
                for key in ("frame", "x", "y", "cam_y", "actor_id"):
                    bad = [dict(c) for c in cues]
                    bad[2][key] += 1
                    self.assertFalse(gate._painting_cuts(doc, room, 200000, 0, bad))
