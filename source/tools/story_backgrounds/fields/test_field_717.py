"""Regression checks for the five 717 scenes without the JP archive or a device."""
from pathlib import Path
import sys
import unittest
from unittest.mock import Mock, patch

ROOT = Path(__file__).resolve().parents[3]
sys.path[:0] = [str(ROOT / "tools"), str(ROOT / "build")]
import make_717_cpks as episode
from story_backgrounds import scene_staging
from story_backgrounds.fields import field_717


def script(stage):
    sid = episode.SCENE_IDS[stage - 1]
    count = (29, 37, 14, 14, 29)[stage - 1]
    rows = [{"row_id": 210001 + i, "ko_event_text": "대사"} for i in range(count)]
    assets = {name: b"" for name in (episode.FN_FINA, episode.FN_POSE, episode.FN_JAKE)}
    slots = [(i, 50, 55) for i in range((6, 2, 2, 3, 2)[stage - 1])]
    if stage == 3:
        slots = [(0, 33, 43), (1, 49, 45)]
    with patch.object(episode.ebc, "load_submaps_from_map_cpk", return_value=slots):
        doc = getattr(episode, "build_" + sid)({"dialogue": rows}, assets)
    # Each 717 map has one director and transfers to the next slot in order.
    directors = scene_staging.directors(scene_staging.apply(sid, doc))
    return [cmd for _, _, steps in directors for cmd in steps]


class Episode717(unittest.TestCase):
    def test_music_and_system_cues_follow_their_dialogues(self):
        for stage, tracks, sounds in [
            (1, [(0, "la309"), (3, "la206"), (12, "la000"), (14, "la309"),
                 (22, "la000"), (22, "la309")],
             [(3, 105), (14, 12), (29, 105)]),
            (2, [(0, "la321"), (31, "la309")], [(37, 105)]),
            (3, [(0, "la202"), (10, "la108")], [(14, 105)]),
            (4, [(0, "la104"), (11, "la301")], [(14, 105)]),
            (5, [(0, "la319"), (23, "la001")], []),
        ]:
            with self.subTest(stage=stage):
                after = 0
                music, cues = [], []
                for cmd in script(stage):
                    if cmd["op"] == "dialogue":
                        after += 1
                    elif cmd["op"] == "bgm":
                        music.append((after, cmd["name"].split("_")[0]))
                    elif cmd["op"] == "system_se":
                        cues.append((after, cmd["se_id"]))
                    elif cmd["op"] == "bgm_fadeout":
                        self.assertGreaterEqual(cmd["fade_frames"], 60)
                self.assertEqual(music, tracks)
                self.assertEqual(cues, sounds)

    def test_trail_shows_two_separate_white_peaks_before_the_next_line(self):
        steps = script(1)
        lines = [i for i, cmd in enumerate(steps) if cmd["op"] == "dialogue"]
        beat = steps[lines[11]+1:lines[12]]
        edges = [i for i, cmd in enumerate(beat) if cmd["op"] == "fade"]
        self.assertEqual([beat[i]["mode"] for i in edges], [1, 0, 1, 0])
        for i in edges:
            self.assertEqual(tuple(beat[i][c] for c in "rgb"), (255, 255, 255))
            self.assertEqual(beat[i+1]["op"], "sync")
        for a, b in zip(edges, edges[1:]):
            self.assertTrue(any(c["op"] == "wait" and c["frames"] > 0 for c in beat[a+1:b]))
        self.assertEqual([c["visible"] for c in beat if c["op"] == "letterbox"], [0, 1])
        wake = steps[lines[13]+1:lines[14]]
        cue = next(i for i, c in enumerate(wake) if c["op"] == "system_se" and c["se_id"] == 12)
        self.assertEqual(wake[cue+1]["op"], "fade")
        self.assertEqual(wake[cue+1]["mode"], 1)
        self.assertGreaterEqual(wake[cue+1]["speed"], 16)

    def test_lab_fades_to_white_after_the_pair_walks_south(self):
        steps = script(2)
        start = next(i for i, c in enumerate(steps) if c.get("text_id") == 210031)
        end = next(i for i, c in enumerate(steps) if c["op"] == "move_map")
        exit_steps = steps[start+1:end]
        self.assertEqual(sum(c["op"] == "actor_move" for c in exit_steps), 2)
        fade, = [c for c in exit_steps if c["op"] == "fade"]
        self.assertEqual((fade["mode"], fade["r"], fade["g"], fade["b"]), (1, 255, 255, 255))
        self.assertEqual(exit_steps[exit_steps.index(fade)+1]["op"], "sync")

    def test_final_crystal_remains_visible_during_the_music_fade(self):
        steps = script(5)
        last = next(i for i, c in enumerate(steps) if c.get("text_id") == 210029)
        tail = steps[last+1:]
        self.assertFalse(any(c["op"] == "fade" for c in tail))
        self.assertEqual([c["op"] for c in tail[-3:]], ["bgm_fadeout", "wait", "end_scene"])
        self.assertGreaterEqual(tail[-2]["frames"], tail[-3]["fade_frames"])

    def test_volcano_effects_end_before_each_map_change(self):
        for stage, expected in [(1, [0, 2, 3, 4, 5]), (4, [1, 2])]:
            slot = 0
            sparks, fine, active = [], [], set()
            for cmd in script(stage):
                if cmd["op"] == "play_ssbp":
                    self.assertNotIn(cmd["effect_id"], active)
                    active.add(cmd["effect_id"])
                    if cmd["anim"] == "sparks/anime":
                        sparks.append(slot)
                    if cmd["anim"] == "sparks_dwarf/anime":
                        fine.append(slot)
                elif cmd["op"] == "stop_ssbp":
                    active.remove(cmd["effect_id"])
                elif cmd["op"] in ("move_map", "end_scene"):
                    self.assertFalse(active)
                    slot = cmd.get("map_id")
            self.assertEqual(sparks, expected)
            self.assertEqual(fine, [4] if stage == 1 else [])

    def test_throne_room_clear_during_both_carpet_crossings(self):
        panel = False
        after = 0
        shots, crossings = [], []
        for cmd in script(3):
            if cmd["op"] == "move_map":
                break
            if cmd["op"] == "letterbox":
                panel = bool(cmd["visible"])
            elif cmd["op"] == "dialogue":
                self.assertTrue(panel)
                after += 1
            elif after in (5, 9) and cmd["op"] == "camera":
                shots.append((after, cmd["x"], cmd["y"]))
            elif after in (5, 9) and cmd["op"] == "actor_move":
                self.assertFalse(panel)
                crossings.append((after, cmd["actor"]["id"]))
        self.assertEqual(shots, [(5, 956, 967), (9, 956, 1187)])
        self.assertEqual(crossings, [(5, 200002), (9, 200003)])

    def test_lamp_between_store_paintings_uses_native_frames_and_padding(self):
        slot = "29717500.cpk:0"
        self.assertIn(slot, field_717.TARGETS)
        put = Mock()
        with patch.object(field_717, "native_frames") as frames:
            field_717.build(slot, None, put)
        self.assertEqual(frames.call_args.args[:2], ("141020100.cpk", "mapchip_0004_601.png"))
        self.assertEqual(frames.call_args.args[-1], [0, 0, 174, 174, 1, 4, 15])
        put.assert_called_once_with(2204, 2726, frames.return_value, 1, 15)
