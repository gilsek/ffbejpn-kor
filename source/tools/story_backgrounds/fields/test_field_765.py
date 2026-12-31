"""Offline 765 regressions. Compile the real dialogue and directions without game assets."""
from pathlib import Path
import sys
import unittest
from unittest.mock import patch

import numpy as np

ROOT = Path(__file__).resolve().parents[3]
sys.path[:0] = [str(ROOT / "tools"), str(ROOT / "build")]

import event_bin_compiler as eb
import make_765_custom_cpks as custom
import make_765_std_cpks as standard
from story_backgrounds import scene_links, scene_staging
from story_backgrounds.fields import field_765


class Field765(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.scenes = standard.load_all_765_dialogues()
        cls.steps, cls.text, cls.tellers = {}, {}, {}
        for suffix, width, height in (("0101", 24, 26), ("0401", 21, 28), ("0502", 20, 34),
                                      ("0602", 43, 34), ("0801", 30, 28), ("0803", 20, 32)):
            sid = "39765" + suffix
            module = standard if suffix in ("0101", "0401") else custom
            assets = {v: b"" for k, v in vars(module).items() if k.startswith("FN_")}
            args = [cls.scenes[sid], assets]
            if suffix == "0801":
                args = [cls.scenes[sid]]
            elif module is custom:
                args.append({name: (0, 0, 58, 58) for name in assets})
            spec = getattr(module, "build_" + sid)(*args)
            spec["submaps"] = [(spec["map_id"], width, height)]
            raw, text, tellers, _ = eb.compile_scene_spec(spec)
            doc = scene_staging.apply(sid, eb.decompile_event_bin(raw))
            linked = scene_links.link(sid, doc) if sid in scene_links.LINKS else doc
            final = eb.decompile_event_bin(eb.compile_event_bin(linked))
            cls.steps[suffix] = next(cmds for _, _, cmds in scene_staging.directors(final))
            cls.text[suffix] = dict(row.split(",", 1) for row in text.decode("utf-8-sig").splitlines())
            cls.tellers[suffix] = dict(row.split(",", 1) for row in tellers.decode("utf-8-sig").splitlines())

    def test_local_king_name_and_return_to_the_left_post(self):
        self.assertEqual(self.tellers["0401"], {"300000": "야슈카"})
        self.assertEqual(self.tellers["0101"]["300000"], "???")
        king = []
        for n, row in enumerate(self.scenes["397650401"]["dialogue"], 1):
            text = self.text["0401"][row["row_id"]]
            self.assertEqual(text, row["ko_event_text"])
            self.assertNotIn("<name_npc=100010700>", text)
            if text.startswith("<name=300000>"):
                self.assertEqual((row["speaker_actor"], row["speaker_tag"]), ("yashka", "<name=300000>"))
                king.append(n)
        self.assertEqual(king, [4, 5, 7, 11, 14, 15, 20, 23])
        seq = self.steps["0401"]
        lines = [i for i, c in enumerate(seq) if c["op"] == "dialogue"]
        self.assertEqual([seq[i]["text_id"] for i in lines], list(range(210001, 210024)))
        self.assertEqual([(c["actor"]["id"], c["x"], c["y"]) for c in seq[lines[3]:lines[4]]
                          if c["op"] == "actor_move"], [(200002, 406, 754), (200002, 406, 638)])
        self.assertEqual(seq[-1]["op"], "end_scene")

    def test_white_transitions_keep_the_two_scene_links(self):
        for sid, target, count in (("0101", 0, 11), ("0803", 6, 15)):
            seq = self.steps[sid]
            fades = [c for c in seq if c["op"] == "fade"]
            self.assertEqual([(c["r"], c["g"], c["b"]) for c in fades],
                             [(255, 255, 255) if sid == "0101" else (0, 0, 0), (255, 255, 255)])
            self.assertEqual(self.cues(sid), [(count, "system_se", 105)])
            self.assertEqual((seq[-1]["op"], seq[-1]["map_id"]), ("change_scene", target))

    def cues(self, sid):
        n, result = 0, []
        for c in self.steps[sid]:
            if c["op"] == "dialogue":
                n += 1
            if c["op"] in ("se", "system_se", "se_fadeout"):
                result.append((n, c["op"], c.get("se_id", c.get("frames"))))
        return result

    def test_wadow_gloom_plays_with_his_last_line_and_step(self):
        seq = self.steps["0801"]
        self.assertEqual([c["emote_id"] for c in seq if c["op"] == "emote"], [12, 13, 3])
        last = next(n for n, c in enumerate(seq) if c.get("text_id") == 210007)
        move, emote, sync = seq[last + 1:last + 4]
        self.assertEqual((move["op"], emote["op"], sync["op"]), ("actor_move", "emote", "sync"))
        self.assertEqual(move["actor"]["id"], 200002)
        self.assertEqual(emote["actor"], move["actor"])
        self.assertEqual((emote["emote_id"], emote["frames"], emote["offset_y"]), (3, 115, 30))
        self.assertEqual(self.cues("0801"), [])  # No duplicate sound over the built-in cue.

    def test_door_switch_and_boulder_cues(self):
        self.assertEqual(self.cues("0502"), [(16, "system_se", 63), (16, "se_fadeout", 0)])
        self.assertEqual(self.cues("0602"), [
            (5, "se", 460), (5, "system_se", 63), (7, "se", 8), (7, "se_fadeout", 0),
            (16, "se", 459), (16, "system_se", 63), (16, "se_fadeout", 0)])
        for sid, bursts in (("0502", [3]), ("0602", [4, 3])):
            groups, active = [], 0
            for c in self.steps[sid]:
                if c["op"] == "shake":
                    if c["stop"]:
                        groups.append(active)
                        active = 0
                    else:
                        active += 1
            self.assertEqual((groups, active), (bursts, 0))

    def test_approach_fades_music_before_the_trap_without_delaying_the_switch(self):
        seq = self.steps["0602"]
        first, fade, second, end = [i for i, c in enumerate(seq) if c["op"] in ("bgm", "bgm_fadeout")]
        self.assertEqual((seq[first]["name"], seq[second]["name"]),
                         ("la317_dungeon_ruins1.acb", "la318_dungeon_barren1.acb"))
        self.assertEqual((seq[fade]["fade_frames"], seq[end]["fade_frames"]), (180, 60))
        pan, lead, run, delay = seq[fade - 4:fade]
        self.assertEqual((pan["op"], lead["frames"], run["op"], run["actor"]["id"]),
                         ("camera", 6, "actor_move", 200002))
        self.assertEqual((delay["op"], delay["frames"], seq[fade + 1]["op"]), ("wait", 150, "sync"))
        wrong, hit = [i for i, c in enumerate(seq) if c.get("se_id") in (460, 8)]
        self.assertTrue(fade < wrong < hit < second)
        self.assertEqual(seq[wrong - 1]["frames"], 176)
        self.assertEqual(sum(c["op"] == "dialogue" for c in seq[:second]), 10)

    def test_north_gate_opens_on_screen_at_the_end_of_the_last_shake(self):
        seq = self.steps["0602"]
        show, = [i for i, c in enumerate(seq) if c["op"] == "actor_visible"
                 and c["actor"].get("id") == 200001 and c["visible"]]
        prepare, sync, pan, arrived, shake, hold, hide = seq[show - 7:show]
        self.assertEqual((prepare["op"], prepare["actor"]["id"], prepare["visible"], sync["op"]),
                         ("actor_visible", 200010, 1, "sync"))
        self.assertEqual((pan["op"], pan["x"], pan["y"], arrived["op"]), ("camera", 1360, 627, "sync"))
        self.assertEqual((shake["op"], shake["stop"], hold["op"], hold["frames"]), ("shake", 0, "wait", 30))
        self.assertEqual((hide["op"], hide["actor"]["id"], hide["visible"]), ("actor_visible", 200010, 0))
        sync, stop = seq[show + 1:show + 3]
        self.assertEqual((sync["op"], stop["op"], stop["stop"]), ("sync", "shake", 1))

    def test_loop_stops_after_impact_and_during_each_open_door_hold(self):
        for sid, before, after in (("0502", 100, 30), ("0602", 110, 130)):
            seq = self.steps[sid]
            stops = [i for i, c in enumerate(seq) if c["op"] == "se_fadeout"]
            door = stops[-1]
            self.assertEqual([(c["op"], c["frames"]) for c in seq[door - 1:door + 2]],
                             [("wait", before), ("se_fadeout", 0), ("wait", after)])
        seq = self.steps["0602"]
        hit = next(i for i, c in enumerate(seq) if c["op"] == "se" and c["se_id"] == 8)
        self.assertEqual([(c["op"], c.get("frames")) for c in seq[hit + 1:hit + 4]],
                         [("wait", 72), ("se_fadeout", 0), ("sync", None)])

    def test_corridor_detail_preserves_source_alpha_and_stone_hue(self):
        original = np.full((1920, 2300, 4), [80, 100, 125, 255], np.uint8)
        original[530:580, 900:930, :3] = [180, 200, 225]
        original[535:550, 929, 3] = 128
        original.setflags(write=False)
        parts = []
        mask = np.zeros((174, 174), dtype=bool)
        mask[24:150, 45:130] = True
        result = field_765._corridor_detail(original, lambda x, y, frames, layer:
                                             parts.append((x, y, frames[0], layer)), mask)
        self.assertEqual([(x, y, block.shape[:2], layer) for x, y, block, layer in parts],
                         [(230, 112, (986, 2052), 1), (230, 1098, (818, 534), 1)])
        corridor = parts[0][2]
        for x, y in field_765.TORCHES[5]:
            cell = corridor[y-112:y-112+174, x-230:x-230+174]
            self.assertFalse(cell[mask].any())
            np.testing.assert_array_equal(cell[~mask], result[y:y+174, x:x+174][~mask])
        np.testing.assert_array_equal(parts[1][2], result[1098:1916, 230:764])
        self.assertFalse(np.shares_memory(original, result))
        delta = result.astype(np.int16) - original
        self.assertGreater(np.max(abs(delta)), 0)
        self.assertLessEqual(np.max(abs(delta)), 8)
        self.assertFalse(delta[..., 3].any())
        self.assertFalse(delta[original[..., 3] != 255].any())
        np.testing.assert_array_equal(delta[..., 0], delta[..., 1])
        np.testing.assert_array_equal(delta[..., 1], delta[..., 2])

    def test_corridor_never_overdraws_a_torch_phase(self):
        ground = np.full((1972, 2494, 4), (72, 64, 48, 255), np.uint8)
        flame = np.zeros((4, 174, 174, 4), np.uint8)
        for n, frame in enumerate(flame):
            frame[74:86, 80+n:88+n] = (180, 124, 36, 64)
        layers = {}
        with patch.object(field_765, "native_frames", return_value=flame):
            field_765.build("29765100.cpk:5", ground, lambda x, y, frames, layer, delay=0:
                            layers.update({(x, y): (np.asarray(frames), layer, delay)}))
        masonry = layers[230, 112][0][0]
        for x, y in field_765.TORCHES[5]:
            phases, layer, delay = layers[x, y]
            self.assertEqual((len(phases), layer, delay), (4, 1, 12))
            static = masonry[y-112:y-112+174, x-230:x-230+174]
            for phase in phases:
                np.testing.assert_array_equal(static[..., 3].astype(int) + phase[..., 3], 255)
            self.assertEqual(len({p.tobytes() for p in phases}), 4)


if __name__ == "__main__":
    unittest.main()
