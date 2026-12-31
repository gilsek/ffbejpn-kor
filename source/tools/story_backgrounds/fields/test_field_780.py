"""Focused offline checks for the Area 780 field and director edits."""
from pathlib import Path
import sys
import unittest
from unittest.mock import patch

import cv2 as cv
import numpy as np

ROOT = Path(__file__).resolve().parents[3]
sys.path[:0] = [str(ROOT / "tools"), str(ROOT / "build")]

import event_bin_compiler as eb
from story_backgrounds import field_layers, scene_staging
from story_backgrounds.fields import field_780
from story_backgrounds.native_711 import read_cpk

BASE = ROOT / "build/out/v028/story-r18/src/build/out/story_reconstruct/_consolidated_bundle/cpks"
MAP = BASE / "29780100.cpk"
JP = eb.DEFAULT_JP_PACK


def overlays(slot, ground):
    ground.setflags(write=False)
    items = []

    def put(x, y, frames, layer, delay=0):
        items.append((x, y, frames, layer, delay))

    field_780.build(f"{MAP.name}:{slot}", ground, put)
    return items


def director(doc, slot, eid=200000):
    return next(script for m, e, script in scene_staging.directors(doc) if (m, e) == (slot, eid))


def walks(commands):
    """Return starts relative to the current parallel group, in engine ticks."""
    ticks, result = 0, []
    for c in commands:
        if c["op"] == "wait":
            ticks += c["frames"]
        if c["op"] == "actor_move" and c["speed"]:
            result.append((ticks, c["actor"]["id"], c["x"], c["y"], c["speed"]))
    return result


class SilhouetteTests(unittest.TestCase):
    def test_river_and_north_edges(self):
        ground = np.full((1601, 900, 4), 255, np.uint8)
        for slot, inside, outside in (
            (8, [(520, 970), (548, 1450)], [(520, 921), (548, 864)]),
            (15, [(360, 606), (780, 720), (330, 240), (764, 240)],
             [(420, 606), (718, 720), (396, 240), (687, 240)]),
        ):
            mask = np.zeros(ground.shape[:2], bool)
            for x, y, (art,), layer, delay in overlays(slot, ground):
                if layer != 3:
                    continue
                self.assertEqual((layer, delay), (3, 0))
                h, w = art.shape[:2]
                mask[y:y+h, x:x+w] |= art[:, :, 3] > 0
            self.assertTrue(all(mask[y, x] for x, y in inside))
            self.assertFalse(any(mask[y, x] for x, y in outside))


@unittest.skipUnless(MAP.is_file() and all((JP / p).is_file() for p in (
    "550220100.cpk", "550450100.cpk", "845010100.cpk")), "Requires R18 and the original JP field chips")
class NativeFieldTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        doc, _, cls.sheets = field_layers.read_map(MAP)
        cls.maps = {m["map_id"]: m for m in doc["submaps"]}

    def ground(self, slot):
        return field_layers.base_pixels(self.maps[slot], self.sheets)

    def test_lantern_keeps_the_shelf_and_replaces_the_flame(self):
        ground = self.ground(7)
        (x, y, light, layer, delay), = overlays(7, ground)
        self.assertEqual((x, y, layer, delay, len(light)), (638, 870, 1, 10, 4))
        mask = light[0][:, :, 3] > 0
        np.testing.assert_array_equal(light[0][mask], ground[y:y+174, x:x+174][mask])
        self.assertTrue(all(not im[145:, :58].any() for im in light))
        self.assertEqual(len({im.tobytes() for im in light}), 4)

    def test_prisms_and_lintel(self):
        for slot, delays in ((11, [10, 11, 12]), (12, [11, 11, 11])):
            ground = self.ground(slot)
            items = overlays(slot, ground)
            self.assertEqual([r[4] for r in items if len(r[2]) > 1], delays)
            for _, _, phases, layer, _ in items[:3]:
                self.assertEqual((layer, len(phases), len({p.tobytes() for p in phases})), (1, 4, 3))
                np.testing.assert_array_equal(phases[1], phases[3])
            if slot == 11:
                x, y, (art,), layer, _ = items[3]
                self.assertEqual((x, y, layer), (372, 157, 3))
                np.testing.assert_array_equal(art, ground[157:255, 372:720])

    def test_west_path_reaches_the_centre_and_canopy(self):
        ground = self.ground(14)
        (x, y, (patch,), layer, _), (u, v, (tree,), front, _) = overlays(14, ground)[:2]
        self.assertEqual((x, y, layer, front), (232, 232, 1, 3))
        mask = patch[:, :, 3] != 0
        self.assertGreater(mask.sum(), 450000)
        self.assertFalse(mask[:75, :175].any() or mask[:75, -125:].any())
        self.assertGreater(mask[365:475, 220:285].mean(), .95)
        restored = ground[y:y+1065, x:x+680].copy()
        restored[mask] = patch[mask]
        gate = restored[v-y:v-y+tree.shape[0], u-x:u-x+tree.shape[1]]
        visible = tree[:, :, 3] > 0
        np.testing.assert_array_equal(tree[visible], gate[visible])
        self.assertTrue(visible[600-v, 301-u])
        self.assertFalse(visible[600-v, 400-u])

    def test_pan_edges_and_exposed_floor_preserve_the_intact_art(self):
        # Positions measured before the first dialogue, in motion and after
        # the last line closes. The west path pan exposes opposite edges.
        for slot, points in {
            1: [(1099, 675), (683, 1444), (1099, 1444)],
            5: [(980, 1839)],
            11: [(223, 493), (865, 337)],
            12: [(224, 770), (863, 770), (545, 1363)],
            14: [(222, 616), (918, 616), (511, 1319), (918, 1319), (911, 307)],
            15: [(224, 690), (863, 690), (610, 1315), (232, 270), (853, 270)],
            17: [(224, 226), (863, 226), (224, 1060), (863, 1060), (224, 1788), (863, 1788)],
        }.items():
            with self.subTest(slot=slot):
                ground = self.ground(slot)
                cover = np.zeros(ground.shape[:2], bool)
                intact = ground[:, :, :3].any(axis=2)
                if slot == 14:
                    intact[307:1297, 911] = False
                if slot in (15, 17):
                    intact[232:305, 232:235] = False
                    intact[232:305, 851:854] = False
                for x, y, frames, layer, delay in overlays(slot, ground):
                    if layer != 1 or delay or (slot == 14 and (x, y) == (232, 232)):
                        continue
                    art, = frames
                    h, w = art.shape[:2]
                    opaque = art[:, :, 3] > 0
                    self.assertFalse(intact[y:y+h, x:x+w][opaque].any())
                    cover[y:y+h, x:x+w] |= opaque & art[:, :, :3].any(axis=2)
                for x, y in points:
                    self.assertTrue(cover[y, x], (x, y))
                if slot == 11:
                    self.assertFalse(cover[:195].any())
                if slot == 12:
                    self.assertFalse(cover[335, 224] or cover[1150, 863])

    def test_forest_edges_match_the_restored_path(self):
        ground = self.ground(14)
        visible = ground.copy()
        for x, y, (art,), layer, _ in overlays(14, ground):
            if layer != 1:
                continue
            h, w = art.shape[:2]
            mask = art[:, :, 3] != 0
            visible[y:y+h, x:x+w][mask] = art[mask]
        # The last usable column includes restored foliage. Copying the
        # original blurred column would leave a seam after the pan.
        self.assertFalse(np.array_equal(visible[307:1297, 910], ground[307:1297, 910]))
        np.testing.assert_array_equal(visible[307:1297, 911:920], visible[307:1297, 902:911][:, ::-1])
        np.testing.assert_array_equal(visible[232:1297, 221:232], visible[232:1297, 232:243][:, ::-1])
        np.testing.assert_array_equal(visible[1297:1344, 221:920], visible[1250:1297, 221:920][::-1])


@unittest.skipUnless(MAP.is_file(), "Requires the local R18 story packs")
class DirectorTests(unittest.TestCase):
    @unittest.skipUnless((ROOT / "build/out/story_reconstruct/780/videos/en_full_6GfycMy7TY4.mp4").is_file(),
                         "Requires the original 780 event footage")
    def test_rafflesia_phases_and_captive(self):
        import make_780_part1_cpks as p1
        assets = read_cpk(BASE / "397800402.cpk")
        assets[p1.FN_RAFF] = p1.build_rafflesia()
        atlas = cv.imdecode(np.frombuffer(assets[p1.FN_RAFF], np.uint8), cv.IMREAD_UNCHANGED)
        self.assertEqual(atlas.shape, (348, 928, 4))
        self.assertEqual(len({a.tobytes() for a in np.hsplit(atlas[:232], 4)}), 4)
        captive = atlas[232:, :174, 3]
        self.assertGreater(np.count_nonzero(captive), 500)
        for phase in np.hsplit(atlas[:232], 4):
            self.assertFalse(np.any((phase[:108, 58:, 3] > 0) & (captive[8:] > 0)))
        with patch.object(p1, "MAP_297801_CPK", MAP):
            doc = p1.build_397800402(p1.load_part1_dialogues()["397800402"], assets)
        events = {e["event_id"]: e for m in doc["maps"] if m["map_id"] == 9 for e in m["events"]}
        for eid, xy, row, pattern in ((200002, (429, 409), 0, 4), (200003, (487, 401), 232, 0)):
            actor = events[eid]
            page = actor["pages"][0]
            self.assertEqual((actor["disp_x"], actor["disp_y"]), xy)
            self.assertEqual((page["image_id"], page["image_y"], page["anime_pattern"]), (3, row, pattern))

    def test_guardian_and_ring_phases(self):
        import make_780_part2_cpks as p2
        dialogues = p2.load_part2_dialogues()
        for sid, image in (("397800601", 2), ("397800602", 3)):
            with patch.object(p2, "MAP_297801_CPK", MAP):
                doc = getattr(p2, "build_" + sid)(dialogues[sid], read_cpk(BASE / f"{sid}.cpk"))
            pages = {e["event_id"]: e["pages"][0] for m in doc["maps"] if m["map_id"] == 12 for e in m["events"]}
            self.assertEqual(pages[200006]["npc_id"], 100033000)
            for eid, cycle in ((200006, (2, 1, 4, 20)), (200012, (1, 1, 3, 10)), (200013, (1, 1, 3, 10))):
                page = pages[eid]
                self.assertEqual(tuple(page[k] for k in ("layer", "anime_setting", "anime_pattern", "anime_frame")), cycle)
                if eid != 200006:
                    self.assertEqual((page["image_id"], page["image_x"], page["image_y"]), (image, 0, 0))
            script = director(doc, 12)
            visible, phases, line = set(), [], 0
            for c in script:
                if c["op"] == "dialogue":
                    line = c["text_id"] - 210000
                if c["op"] == "actor_visible":
                    eid = c["actor"].get("id")
                    if eid in (200006, 200012, 200013):
                        (visible.add if c["visible"] else visible.discard)(eid)
                if c["op"] in ("sync", "wait", "fade", "emote") and (not phases or phases[-1][1] != visible):
                    phases.append((line, visible.copy()))
            empty, occupied = {200013}, {200006, 200012}
            if image == 2:
                self.assertEqual(phases, [(0, set()), (18, empty), (18, occupied)])
                self.assertEqual([c["actor"]["id"] for c in script if c["op"] == "emote"],
                                 list(range(200001, 200006)))
                self.assertEqual([c["se_id"] for c in script if c["op"] == "system_se"], [40, 18, 40])
                self.assertEqual([c["name"] for c in script if c["op"] == "bgm"], [p2.BGM_CAVE1, p2.BGM_FORTRESS1])
            else:
                self.assertEqual(phases, [(0, set())] + [(0, occupied), (0, empty)] * 25 + [(1, set())])
                self.assertFalse(any(c["op"] == "fade" and c["r"] for c in script))
                self.assertEqual([c["se_id"] for c in script if c["op"] == "system_se"], [47, 14])

    def test_seals_split_outwards_in_two_pairs(self):
        import make_780_part2_cpks as p2
        sid = "397800601"
        with patch.object(p2, "MAP_297801_CPK", MAP):
            doc = p2.build_397800601(p2.load_part2_dialogues()[sid], read_cpk(BASE / f"{sid}.cpk"))
        script = director(doc, 12)
        at = [i for i, c in enumerate(script) if c["op"] == "dialogue"]
        reveal = script[at[26]+1:at[27]]
        self.assertEqual([c["actor"]["id"] for c in reveal if c["op"] == "actor_visible" and c["visible"]],
                         [200009, 200008, 200010, 200007, 200011])
        moves = [c for c in reveal if c["op"] == "actor_move"]
        self.assertEqual([(c["actor"]["id"], c["x"]) for c in moves],
                         [(200008, 350), (200010, 534), (200007, 258), (200011, 626)])
        self.assertTrue(all(c["y"] == 396 and c["speed"] > 0 and not c["animate"] and not c["face_dir"]
                            for c in moves))

    def test_canyon_arrival_and_departure(self):
        import make_780_part1_cpks as p1
        sid = "397800101"
        with patch.object(p1, "MAP_297801_CPK", MAP):
            doc = p1.build_397800101(p1.load_part1_dialogues()[sid], read_cpk(BASE / f"{sid}.cpk"))
        script = director(doc, 0)
        lines = [i for i, c in enumerate(script) if c["op"] == "dialogue"]
        starts = {c["actor"]["id"]: (c["x"], c["y"]) for c in script[:lines[0]]
                  if c["op"] == "actor_move" and not c["speed"]}
        enter = walks(script[:lines[0]])
        self.assertEqual([e for _, e, *_ in enter], [200001, 200002, 200003])
        self.assertLess(starts[200002][0], starts[200001][0])
        self.assertLess(starts[200001][0], starts[200003][0])
        for _, actor, x, y, _ in enter:
            self.assertLess(starts[actor][0], x)
            self.assertEqual(starts[actor][1], y)

        # Leave on separate tracks. Merald must move away from the fallen guard.
        after = script[lines[-1]+1:]
        title, = [i for i, c in enumerate(after) if c["op"] == "event_title"]
        restored = {c["actor"]["id"]: (c["x"], c["y"]) for c in script[lines[23]:lines[24]]
                    if c["op"] == "actor_move" and not c["speed"]}
        self.assertGreater(restored[200002][1], starts[200007][1])
        depart = walks(after[:title])
        self.assertEqual([(t, actor) for t, actor, *_ in depart], [(0, 200003), (28, 200001), (58, 200002)])
        for _, actor, x, y, _ in depart:
            self.assertEqual(x, restored[actor][0])
            self.assertGreater(y, 1300)
        self.assertFalse(any(c["op"] == "actor_visible" for c in after[:title]))
        self.assertEqual({c["actor"]["id"] for c in after[title:] if c["op"] == "actor_visible"
                          and not c["visible"]}, set(restored))

    def test_water_and_battle_sounds(self):
        import make_780_part1_cpks as p1
        dialogues = p1.load_part1_dialogues()
        with patch.object(p1, "MAP_297801_CPK", MAP):
            forest = p1.build_397800101(dialogues["397800101"], read_cpk(BASE / "397800101.cpk"))
            pond = p1.build_397800302(dialogues["397800302"], read_cpk(BASE / "397800302.cpk"))
        script = director(forest, 0)
        at = [i for i, c in enumerate(script) if c["op"] == "dialogue"]
        self.assertEqual([c["se_id"] for c in script[at[23]:at[24]] if c["op"] == "se"], [7, 1, 7, 7])
        script = director(pond, 8)
        at = [i for i, c in enumerate(script) if c["op"] == "dialogue"]
        self.assertEqual([c["se_id"] for c in script[at[2]:at[4]] if c["op"] == "se"], [440, 43, 43, 110])
        self.assertFalse(p1.gate1._check_scene_transitions(pond)[0])

    def test_quiet_corridor_and_manor(self):
        import make_780_part2_cpks as p2
        dialogues = p2.load_part2_dialogues()
        with patch.object(p2, "MAP_297801_CPK", MAP):
            altar = p2.build_397800602(dialogues["397800602"], read_cpk(BASE / "397800602.cpk"))
            manor = p2.build_397800804(dialogues["397800804"], {})
        script = director(altar, 11)
        self.assertEqual([c["se_id"] for c in script if c["op"] == "se"], [119])
        self.assertEqual([c["name"] for c in script if c["op"] == "bgm"], [p2.BGM_BONDS])
        start = next(i for i, c in enumerate(script) if c["op"] == "bgm")
        self.assertEqual([c["text_id"] for c in script[:start] if c["op"] == "dialogue"], list(range(210003, 210012)))
        self.assertEqual([(c["op"], c.get("se_id")) for c in director(manor, 19)
                          if c["op"] in ("bgm", "se", "system_se")], [("system_se", 15)])

    def test_fall_and_north_exit(self):
        for sid, slot, eid in (("397800103", 3, 200001), ("397800703", 15, 200000)):
            event = read_cpk(BASE / f"{sid}.cpk")[sid + "_event.bin"]
            doc = scene_staging.apply(sid, eb.decompile_event_bin(event))
            script = director(doc, slot, eid)
            at = [i for i, c in enumerate(script) if c["op"] == "dialogue"]
            if slot == 3:
                moves = [(i, c["x"], c["y"], c["speed"]) for i, c in enumerate(script) if c["op"] == "actor_move"]
                self.assertEqual([row[1:] for row in moves], [(490, 585, 0), (490, 1472, 72)])
                self.assertTrue(moves[0][0] < at[0] < at[-1] < moves[1][0])
            else:
                exits = [(c["actor"]["id"], c["x"], c["y"], c["axis_order"])
                         for c in script[at[-1]:] if c["op"] == "actor_move"]
                self.assertEqual(exits, [(200002, 696, 112, 1), (200003, 312, 112, 1),
                                         (200005, 666, 112, 1), (200001, 342, 112, 1), (200004, 633, 112, 1)])

    def test_guard_changes_pose_after_the_step(self):
        import make_780_part1_cpks as p1
        assets = read_cpk(BASE / "397800101.cpk")
        with patch.object(p1, "MAP_297801_CPK", MAP):
            doc = p1.build_397800202(p1.load_part1_dialogues()["397800202"], assets)
        script = director(doc, 5)
        at = next(i for i, c in enumerate(script) if c.get("text_id") == 210009)
        switch = script[at-5:at]
        self.assertEqual([c["op"] for c in switch], ["actor_move", "sync", "actor_visible", "actor_visible", "sync"])
        self.assertEqual([(c["actor"]["id"], c["visible"]) for c in switch[2:4]], [(200004, 0), (200008, 1)])
        self.assertEqual((switch[0]["x"], switch[0]["y"]), (470, 585))

    def test_corridor_and_west_entrances(self):
        import make_780_part2_cpks as p2
        dialogues = p2.load_part2_dialogues()
        with patch.object(p2, "MAP_297801_CPK", MAP):
            hall = p2.build_397800502(dialogues["397800502"], read_cpk(BASE / "397800502.cpk"))
            west = p2.build_397800701(dialogues["397800701"], read_cpk(BASE / "397800701.cpk"))
        script = director(hall, 11)
        enter = next(i for i, c in enumerate(script) if c["op"] == "fade")
        at = [i for i, c in enumerate(script) if c["op"] == "dialogue"]
        self.assertEqual([(t, e, s) for t, e, x, y, s in walks(script[enter:at[0]])],
                         [(0, 200001, 20), (0, 200002, 20), (0, 200003, 20), (102, 200004, 20), (102, 200005, 20)])
        self.assertEqual([r[0] for r in walks(script[at[-1]:])], [0, 16, 16, 73, 73])
        first = director(west, 14)
        arrival = first[:next(i for i, c in enumerate(first) if c["op"] == "dialogue")]
        self.assertEqual(walks(arrival), [(0, 200002, 659, 577, 20), (40, 200004, 558, 484, 20),
                                         (70, 200005, 547, 579, 20), (132, 200006, 529, 658, 20),
                                         (188, 200003, 428, 601, 20)])
        back = director(west, 14, 200001)
        self.assertFalse(walks(back[:next(i for i, c in enumerate(back) if c["op"] == "dialogue")]))


if __name__ == "__main__":
    cv.setNumThreads(1)
    unittest.main()
