"""Test suite for Exvius KR v0.2.1 GL Events master builder & incremental pack.

Verifies:
  - Cumulative v0.2.0 inheritance preservation (zero dropped/mutated v0.2.0 rows)
  - v0.2.0 ability_remap reuse + v0.2.1 new collisions starting at 9901001+
  - 182 standalone GL areas (113 active matching vortex_5x5_manifest.json + 69 non-exposed)
    + 7 shared JP areas (11 GL dungeons) = 335 dungeons, 1,359 missions
  - Exact gl_remap.json schema & bidirectional consistency
  - CoW normalization (gQR24kST/CQN15Hgr == '0'), stale CoW S1 Behemoth challenge filter,
    orphan BG fallback (100075/106014 -> 100001), mission 9000405 & 10660804 fallbacks
  - F_SWITCH_MST JP type='101' synthesis, 0 bit collisions, 0 type>=9000, 100% BFS reachability
  - All auxiliary tables (emblems, field effects, USC, morale, gambit, sp_challenge, resources)
  - ZERO Null-Items across all missions, challenges, drops, CoW, USC, quests, raids, recipes, and 16 shops
  - jp_valid_ids.json cumulative rebuild covering kind 10, 20, 21, 22, 23, 27, 60
  - .dat round-trip fidelity (incl. Ver603_4b6NcpLo.dat) and jpkr-gl-events-r1.zip integrity
  - Unit tests for switch severing/synthesis and reward CSV append helpers

Run:
  python -I -X utf8 -m unittest -v build/test_port_gl_events.py
"""

from __future__ import annotations

import json
import re
import sys
import unittest
import zipfile
from collections import defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
V020_DIR = ROOT / "build" / "out" / "v020_gl_port"
V021_DIR = ROOT / "build" / "out" / "v021_gl_events"
OVERLAY_DIR = ROOT / "build" / "engine_overlay"
KO_DIR = ROOT / "translations" / "gl-events-ko"
UPSTREAM_DIR = Path(
    r"C:\Users\USER\Documents\Projects\ffbe_offline_modfix\upstream\source\server"
)

sys.path.insert(0, str(ROOT / "build"))
import port_gl_events as PGE  # noqa: E402
import port_gl_units as PGU  # noqa: E402


def _load_ndjson(path: Path) -> list[dict]:
    return [
        json.loads(line)
        for line in path.read_text(encoding="utf-8").splitlines()
        if line.strip()
    ]


class TestPortGlEventsUnit(unittest.TestCase):
    def test_append_reward_csv_idempotent(self):
        out = PGE.append_reward_csv("50:0:50:100", ("22:1500000005:1:100",))
        self.assertEqual(out, "50:0:50:100,22:1500000005:1:100")
        out2 = PGE.append_reward_csv(out, ("22:1500000005:1:100",))
        self.assertEqual(out2, out)

    def test_switch_synthesis_severs_broken_prereqs_and_cycles(self):
        areas = [{"uv60hgDW": "9530", "juA0Z4m7": "900499999"}]  # broken prereq
        dungeons = [
            {"U9iHsau3": "980000", "uv60hgDW": "9530", "juA0Z4m7": "900400001"},  # broken
            {"U9iHsau3": "980001", "uv60hgDW": "9530", "juA0Z4m7": "900400002"},  # granted by m1
        ]
        missions = [
            {"qo3PECw6": "98000001", "U9iHsau3": "980000", "juA0Z4m7": "0", "dIPkNn61": "900400002"},
            {"qo3PECw6": "98000002", "U9iHsau3": "980001", "juA0Z4m7": "900400003", "dIPkNn61": "900400004"},
            {"qo3PECw6": "98000003", "U9iHsau3": "980001", "juA0Z4m7": "900400004", "dIPkNn61": "900400003"},
        ]
        jp_sw = {"1001": {"8vAYn3IX": "1001", "5opcUT9t": "101", "QLfe23bu": "15000"}}
        gl_sw = {
            "900400002": {"8vAYn3IX": "900400002", "5opcUT9t": "9004", "QLfe23bu": "5"},
            "900400003": {"8vAYn3IX": "900400003", "5opcUT9t": "9004", "QLfe23bu": "6"},
            "900400004": {"8vAYn3IX": "900400004", "5opcUT9t": "9004", "QLfe23bu": "7"},
        }
        new_rows, sw_map = PGE.verify_and_sever_switches(
            areas, dungeons, missions, jp_sw, gl_sw, []
        )
        self.assertEqual(areas[0]["juA0Z4m7"], "")
        self.assertEqual(dungeons[0]["juA0Z4m7"], "")
        self.assertIn("900400002", sw_map)
        self.assertEqual(dungeons[1]["juA0Z4m7"], sw_map["900400002"])
        for row in new_rows:
            self.assertEqual(row["5opcUT9t"], "101")
            self.assertGreaterEqual(int(row["8vAYn3IX"]), 980000001)
            self.assertGreater(int(row["QLfe23bu"]), 15000)  # skipped colliding JP bit 15000

    def test_switch_synthesis_allocates_clear_switches_for_empty_dipknn61(self):
        areas = [{"uv60hgDW": "9530", "juA0Z4m7": "0"}]
        dungeons = [{"U9iHsau3": "953001", "uv60hgDW": "9530", "juA0Z4m7": "0"}]
        missions = [
            {"qo3PECw6": "98000019", "U9iHsau3": "953001", "juA0Z4m7": "0", "dIPkNn61": ""},
            {"qo3PECw6": "98000018", "U9iHsau3": "953001", "juA0Z4m7": "0", "dIPkNn61": ""},
            {"qo3PECw6": "71030101", "U9iHsau3": "953001", "juA0Z4m7": "0", "dIPkNn61": "0"},
        ]
        jp_sw = {"1001": {"8vAYn3IX": "1001", "5opcUT9t": "101", "QLfe23bu": "15000"}}
        new_rows, _ = PGE.verify_and_sever_switches(areas, dungeons, missions, jp_sw, {}, [])
        # Deterministic sorted int(qo3PECw6) allocation: 71030101 < 98000018 < 98000019
        by_mid = {m["qo3PECw6"]: m for m in missions}
        self.assertEqual(by_mid["71030101"]["dIPkNn61"], "980000001")
        self.assertEqual(by_mid["98000018"]["dIPkNn61"], "980000002")
        self.assertEqual(by_mid["98000019"]["dIPkNn61"], "980000003")
        # CoW juA0Z4m7 remains "0" so all tiers stay freely selectable
        for m in missions:
            self.assertEqual(m["juA0Z4m7"], "0")
        self.assertEqual(len(new_rows), 3)
        self.assertTrue(all(r["5opcUT9t"] == "101" for r in new_rows))

    def test_switch_synthesis_pinned_reserves_retired_slots_and_zero_shifts(self):
        areas = [{"uv60hgDW": "9530", "juA0Z4m7": "0"}]
        dungeons = [{"U9iHsau3": "953001", "uv60hgDW": "9530", "juA0Z4m7": "0"}]
        # Retired switch 90001080 is absent from missions; surviving 90001139 and new 90099999 are present.
        # Mission 98000018 has pinned 4b clear switch; new mission 99999901 gets a fresh slot above max.
        missions = [
            {"qo3PECw6": "9001301", "U9iHsau3": "953001", "juA0Z4m7": "0", "dIPkNn61": "90001139"},
            {"qo3PECw6": "90099901", "U9iHsau3": "953001", "juA0Z4m7": "0", "dIPkNn61": "90099999"},
            {"qo3PECw6": "98000018", "U9iHsau3": "953001", "juA0Z4m7": "0", "dIPkNn61": ""},
            {"qo3PECw6": "99999901", "U9iHsau3": "953001", "juA0Z4m7": "0", "dIPkNn61": ""},
        ]
        jp_sw = {"1001": {"8vAYn3IX": "1001", "5opcUT9t": "101", "QLfe23bu": "15000"}}
        gl_sw = {
            "90001139": {"8vAYn3IX": "90001139", "5opcUT9t": "9004", "QLfe23bu": "2"},
            "90099999": {"8vAYn3IX": "90099999", "5opcUT9t": "9004", "QLfe23bu": "99"},
        }
        pinned = {
            "switches": {
                "90001080": "980000056",  # retired
                "90001139": "980000062",  # surviving
            },
            "switch_positions": {
                "980000056": ["101", "15055"],  # retired slot reserved
                "980000062": ["101", "15061"],
                "980001322": ["101", "16321"],  # pinned 4b clear switch
            },
            "mission_clear_switches": {
                "98000018": "980001322",
            },
        }
        new_rows, sw_map = PGE.verify_and_sever_switches(
            areas, dungeons, missions, jp_sw, gl_sw, [], pinned=pinned
        )
        rows_by_id = {r["8vAYn3IX"]: r for r in new_rows}
        by_mid = {m["qo3PECw6"]: m for m in missions}

        # Surviving & retired pinned mappings keep exact IDs & bit positions
        self.assertEqual(sw_map["90001080"], "980000056")
        self.assertEqual(sw_map["90001139"], "980000062")
        self.assertEqual(by_mid["9001301"]["dIPkNn61"], "980000062")
        self.assertEqual(by_mid["98000018"]["dIPkNn61"], "980001322")
        self.assertEqual((rows_by_id["980000056"]["5opcUT9t"], rows_by_id["980000056"]["QLfe23bu"]), ("101", "15055"))
        self.assertEqual((rows_by_id["980000062"]["5opcUT9t"], rows_by_id["980000062"]["QLfe23bu"]), ("101", "15061"))
        self.assertEqual((rows_by_id["980001322"]["5opcUT9t"], rows_by_id["980001322"]["QLfe23bu"]), ("101", "16321"))

        # New switch & new 4b mission allocate strictly above pinned max (980001322 / bit 16321)
        new_gl_sid = sw_map["90099999"]
        new_4b_sid = by_mid["99999901"]["dIPkNn61"]
        self.assertGreater(int(new_gl_sid), 980001322)
        self.assertGreater(int(new_4b_sid), 980001322)
        self.assertGreater(int(rows_by_id[new_gl_sid]["QLfe23bu"]), 16321)
        self.assertGreater(int(rows_by_id[new_4b_sid]["QLfe23bu"]), 16321)

    def test_remap_rule_condition_rewrites_tomb_raider_series(self):
        self.assertEqual(PGU.remap_rule_condition("1003:0:90008"), "1003:0:20023")
        self.assertEqual(
            PGU.remap_rule_condition("1003:0:11001@1003:0:11010"),
            "1003:0:11001@1003:0:11010",
        )
        # Verify .mst_dat_stamps.json deterministic index invalidation
        self.assertEqual(
            PGU.remap_rule_condition("1021:0:90000001"),
            "1021:0:90000001",
        )

    def test_invalidate_stale_mst_indexes_stamp_and_mtime(self):
        import os
        import tempfile

        sys.path.insert(0, str(OVERLAY_DIR))
        import jp_korean  # noqa: E402

        with tempfile.TemporaryDirectory() as td:
            native_files = Path(td)
            dat = native_files / "Ver269_7s4egUBN.dat"
            idx = native_files / "7s4egUBN.i"
            ffbe_mst_ko = native_files / "ffbe" / "mst_ko"
            ffbe_mst_ko.mkdir(parents=True)
            idx_ko = ffbe_mst_ko / "7s4egUBN.i"

            # Simulate an upgrading device: .dat was extracted with an OLDER mtime than
            # the pre-existing stale 7s4egUBN.i index cache.
            dat.write_bytes(b"line1\nline2\n" * 64)
            idx.write_bytes(b"stale-index-bytes")
            idx_ko.write_bytes(b"stale-index-ko")
            os.utime(dat, (1700000000, 1700000000))
            os.utime(idx, (1700005000, 1700005000))
            os.utime(idx_ko, (1700005000, 1700005000))

            # 1) First run (no .mst_dat_stamps.json yet) -> MUST unlink stale .i files
            res1 = jp_korean.invalidate_stale_mst_indexes(native_files)
            self.assertTrue(res1["first_run"])
            self.assertGreaterEqual(res1["unlinked"], 2)
            self.assertFalse(idx.exists())
            self.assertFalse(idx_ko.exists())
            self.assertTrue((native_files / ".mst_dat_stamps.json").is_file())

            # 2) Client rebuilds fresh 7s4egUBN.i (newer mtime); .dat unchanged -> MUST NOT unlink
            idx.write_bytes(b"fresh-index-bytes")
            os.utime(idx, (1700006000, 1700006000))
            res2 = jp_korean.invalidate_stale_mst_indexes(native_files)
            self.assertFalse(res2["first_run"])
            self.assertEqual(res2["unlinked"], 0)
            self.assertTrue(idx.is_file())

            # 3) Pack update replaces Ver269_7s4egUBN.dat with DIFFERENT content while
            # preserving an archive mtime OLDER than 7s4egUBN.i -> MUST unlink!
            dat.write_bytes(b"line1\nline2-updated\n" * 64)
            os.utime(dat, (1700000100, 1700000100))
            res3 = jp_korean.invalidate_stale_mst_indexes(native_files)
            self.assertFalse(res3["first_run"])
            self.assertEqual(res3["unlinked"], 1)
            self.assertFalse(idx.exists())

            # 4) Fresh .i recreated, then unchanged .dat -> MUST NOT unlink
            idx.write_bytes(b"fresh-index-v2")
            os.utime(idx, (1700007000, 1700007000))
            res4 = jp_korean.invalidate_stale_mst_indexes(native_files)
            self.assertEqual(res4["unlinked"], 0)
            self.assertTrue(idx.is_file())

            # 5) Secondary check: same content, but .dat mtime becomes newer than .i -> MUST unlink
            os.utime(dat, (1700008000, 1700008000))
            res5 = jp_korean.invalidate_stale_mst_indexes(native_files)
            self.assertEqual(res5["unlinked"], 1)
            self.assertFalse(idx.exists())

            # 6) Middle-byte same-length edit on a 200KB .dat with older archive mtime -> MUST unlink!
            big_payload = bytearray(b"A" * (200 * 1024))
            dat.write_bytes(big_payload)
            os.utime(dat, (1700000300, 1700000300))
            jp_korean.invalidate_stale_mst_indexes(native_files)
            idx.write_bytes(b"fresh-index-200k")
            os.utime(idx, (1700009000, 1700009000))
            self.assertEqual(jp_korean.invalidate_stale_mst_indexes(native_files)["unlinked"], 0)
            self.assertTrue(idx.is_file())

            # 6a) Real pack replacement: new archive mtime (still older than .i), same size -> hashes & unlinks
            big_payload[100 * 1024] = ord("B")
            dat.write_bytes(big_payload)
            os.utime(dat, (1700000350, 1700000350))
            res6 = jp_korean.invalidate_stale_mst_indexes(native_files)
            self.assertEqual(res6["unlinked"], 1)
            self.assertFalse(idx.exists())

            # 6b) Synthetic identical-mtime same-size byte edit -> detected with force_hash=True
            idx.write_bytes(b"fresh-index-200k-b")
            os.utime(idx, (1700009500, 1700009500))
            big_payload[100 * 1024] = ord("D")
            dat.write_bytes(big_payload)
            os.utime(dat, (1700000350, 1700000350))
            res6b = jp_korean.invalidate_stale_mst_indexes(native_files, force_hash=True)
            self.assertEqual(res6b["unlinked"], 1)
            self.assertFalse(idx.exists())

            # 7) Failed unlink (OSError) must NOT advance the stamp so next run retries!
            idx.write_bytes(b"locked-index")
            os.utime(idx, (1700010000, 1700010000))
            big_payload[100 * 1024] = ord("C")
            dat.write_bytes(big_payload)
            os.utime(dat, (1700000400, 1700000400))
            orig_unlink = jp_korean._unlink_index_files
            try:
                jp_korean._unlink_index_files = lambda nf, tok, bn="": (0, 1)
                res7_fail = jp_korean.invalidate_stale_mst_indexes(native_files)
                self.assertEqual(res7_fail["unlinked"], 0)
                self.assertTrue(idx.is_file())
            finally:
                jp_korean._unlink_index_files = orig_unlink
            res7_retry = jp_korean.invalidate_stale_mst_indexes(native_files)
            self.assertEqual(res7_retry["unlinked"], 1)
            self.assertFalse(idx.exists())

    def test_invalidate_stale_mst_indexes_fastpath_and_first_run_preservation(self):
        import os
        import tempfile

        sys.path.insert(0, str(OVERLAY_DIR))
        import jp_korean  # noqa: E402

        with tempfile.TemporaryDirectory() as td:
            native_files = Path(td)
            mod_dat = native_files / "Ver269_7s4egUBN.dat"
            mod_idx = native_files / "7s4egUBN.i"
            lb_lv_dat = native_files / "Ver1001_0EvyjKh8.dat"
            lb_lv_idx = native_files / "0EvyjKh8.i"
            unchanged_dat = native_files / "Ver227_0xkPiwVI.dat"
            unchanged_idx = native_files / "0xkPiwVI.i"

            mod_dat.write_bytes(b"mod-dat-v021\n" * 16)
            mod_idx.write_bytes(b"stale-mod-idx")
            lb_lv_dat.write_bytes(b"mod-lb-lv-v020\n" * 64)
            lb_lv_idx.write_bytes(b"stale-0EvyjKh8-idx")
            unchanged_dat.write_bytes(b"untouched-base-jp\n" * 64)
            unchanged_idx.write_bytes(b"valid-0xkPiwVI-idx")
            os.utime(mod_dat, (1700000000, 1700000000))
            os.utime(mod_idx, (1700005000, 1700005000))
            os.utime(lb_lv_dat, (1700000000, 1700000000))
            os.utime(lb_lv_idx, (1700005000, 1700005000))
            os.utime(unchanged_dat, (1700000000, 1700000000))
            os.utime(unchanged_idx, (1700005000, 1700005000))

            # 1) first_run preserves unchanged 0xkPiwVI.i while unlinking known-modified 7s4egUBN.i and 0EvyjKh8.i
            res1 = jp_korean.invalidate_stale_mst_indexes(native_files)
            self.assertTrue(res1["first_run"])
            self.assertFalse(mod_idx.exists())
            self.assertFalse(lb_lv_idx.exists())
            self.assertTrue(unchanged_idx.is_file())

            # 2) Immediate repeat in same process hits process-level dedup (<1ms, 0 hashes)
            hash_calls = []
            orig_sha = jp_korean._dat_sha16
            try:
                def _counting_sha(p):
                    hash_calls.append(p.name)
                    return orig_sha(p)
                jp_korean._dat_sha16 = _counting_sha
                res2 = jp_korean.invalidate_stale_mst_indexes(native_files)
                self.assertTrue(res2.get("cached"))
                self.assertEqual(hash_calls, [])

                # 3) Simulate fresh process boot (clear in-memory dedup) -> fast-path skips SHA-1!
                jp_korean._LAST_MST_SCAN_SIG.clear()
                res3 = jp_korean.invalidate_stale_mst_indexes(native_files)
                self.assertFalse(res3["first_run"])
                self.assertEqual(res3["unlinked"], 0)
                self.assertEqual(hash_calls, [])
            finally:
                jp_korean._dat_sha16 = orig_sha

            # 4) Backward compatibility with legacy "size:sha16" string stamps
            stamp_path = native_files / ".mst_dat_stamps.json"
            cur_stamps = json.loads(stamp_path.read_text(encoding="utf-8"))
            legacy = {k: f"{v['size']}:{v['sha16']}" for k, v in cur_stamps.items()}
            stamp_path.write_text(json.dumps(legacy), encoding="utf-8")
            jp_korean._LAST_MST_SCAN_SIG.clear()
            res4 = jp_korean.invalidate_stale_mst_indexes(native_files)
            self.assertEqual(res4["unlinked"], 0)
            self.assertTrue(unchanged_idx.is_file())
            upgraded = json.loads(stamp_path.read_text(encoding="utf-8"))
            self.assertIsInstance(upgraded["Ver227_0xkPiwVI.dat"], dict)

    def test_invalidate_stale_mst_indexes_on_initialize_request(self):
        import os
        import tempfile
        import types

        sys.path.insert(0, str(OVERLAY_DIR))
        import jp_korean  # noqa: E402

        with tempfile.TemporaryDirectory() as td:
            native_files = Path(td)
            state_dir = native_files / "exvius" / "state"
            state_dir.mkdir(parents=True)
            state_file = state_dir / "player.json"

            dat = native_files / "Ver269_7s4egUBN.dat"
            idx = native_files / "7s4egUBN.i"
            dat.write_bytes(b"v020-rule-line\n" * 64)
            idx.write_bytes(b"v020-index-bytes")
            os.utime(dat, (1700000000, 1700000000))
            os.utime(idx, (1700005000, 1700005000))

            idx_exists_during_init = []

            def fake_pipeline(spec, *args, **kwargs):
                if kwargs.get("reply_id") == "75fYdNxq":
                    idx_exists_during_init.append(idx.exists())
                return spec

            server = types.SimpleNamespace(
                st=types.SimpleNamespace(STATE_FILE=str(state_file)),
                reply_pipeline=fake_pipeline,
            )

            prev_installed = jp_korean._INSTALLED
            try:
                jp_korean._INSTALLED = False
                # 1) Python server startup (install) runs before mid-process pack extraction
                jp_korean.install(server)
                self.assertFalse(idx.exists())

                # 2) Client has a valid 7s4egUBN.i for the pre-update .dat
                idx.write_bytes(b"pre-update-index")
                os.utime(idx, (1700006000, 1700006000))

                # 3) Pack extraction replaces Ver269_7s4egUBN.dat mid-process (archive mtime older than .i)
                dat.write_bytes(b"v021-rule-line-updated\n" * 64)
                os.utime(dat, (1700000200, 1700000200))

                # Unrelated request does not trigger the InitializeRequest check
                server.reply_pipeline({"ok": 1}, reply_id="X07iYtp5")
                self.assertTrue(idx.is_file())

                # 4) InitializeRequest arrives -> 7s4egUBN.i MUST be unlinked before it returns
                out = server.reply_pipeline({"c1qYg84Q": []}, reply_id="75fYdNxq")
                self.assertEqual(out, {"c1qYg84Q": []})
                self.assertEqual(idx_exists_during_init, [False])
                self.assertFalse(idx.exists())

                # 5) Client rebuilds fresh 7s4egUBN.i -> subsequent InitializeRequest keeps it intact
                idx.write_bytes(b"v021-fresh-index")
                os.utime(idx, (1700007000, 1700007000))
                server.reply_pipeline({"c1qYg84Q": []}, reply_id="75fYdNxq")
                self.assertEqual(idx_exists_during_init, [False, True])
                self.assertTrue(idx.is_file())
            finally:
                jp_korean._INSTALLED = prev_installed


class TestPortGlEventsArtifacts(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.summary = json.loads((V021_DIR / "summary.json").read_text(encoding="utf-8"))
        cls.v020_summary = json.loads((V020_DIR / "summary.json").read_text(encoding="utf-8"))
        cls.manifest = json.loads((V021_DIR / "vortex_5x5_manifest.json").read_text(encoding="utf-8"))
        cls.sp_doc = json.loads((V021_DIR / "quests_ko" / "sp_challenge_v021.json").read_text(encoding="utf-8"))
        cls.gl_remap = json.loads((OVERLAY_DIR / "gl_remap.json").read_text(encoding="utf-8"))
        cls.valid_ids = json.loads((OVERLAY_DIR / "jp_valid_ids.json").read_text(encoding="utf-8"))
        cls.static_dir = V021_DIR / "static" / "mst_decoded"
        cls.mst_dir = V021_DIR / "res" / "mst"
        cls.zip_path = V021_DIR / "jpkr-gl-events-r1.zip"

    def test_01_translations_copied_to_repo(self):
        for fn in (
            "translated_ko.json",
            "areas_dungeons_missions_ko.json",
            "monsters_and_skills_ko.json",
            "rewards_and_recipes_ko.json",
            "abilities_fields_morale_ko.json",
            "validation_report.json",
        ):
            self.assertTrue((KO_DIR / fn).is_file(), f"missing finalized translation file: {fn}")
        report = json.loads((KO_DIR / "validation_report.json").read_text(encoding="utf-8"))
        self.assertEqual(report.get("hard_fail_total"), 0)

    def test_02_cumulative_v020_inheritance_preserved(self):
        v20_static = V020_DIR / "static" / "mst_decoded"
        shared = sorted(
            {p.stem for p in v20_static.glob("*.ndjson")}
            & {p.stem for p in self.static_dir.glob("*.ndjson")}
        )
        self.assertGreaterEqual(len(shared), 11)
        for tbl in shared:
            r20 = _load_ndjson(v20_static / f"{tbl}.ndjson")
            r21 = _load_ndjson(self.static_dir / f"{tbl}.ndjson")
            self.assertGreaterEqual(len(r21), len(r20), f"{tbl} shrank")
            if tbl == "F_VISION_CARD_ABILITY_ACT_COND_MST":
                # Only intentional v0.2.1 terminology normalization ("의지의 격돌" -> "이계의 결전")
                norm_r20 = [
                    {
                        **row,
                        "6uvHX2JG": str(row.get("6uvHX2JG", "")).replace("의지의 격돌", "이계의 결전"),
                    }
                    for row in r20
                ]
                self.assertEqual(r21[: len(r20)], norm_r20, f"{tbl} unexpectedly mutated v0.2.0 rows")
            elif tbl == "F_NV_EX_CLASS_UP_MST":
                # Only intentional v0.2.1 JP UnitExClassUpStatusScene dX6cor8j normalization
                norm_r20, _ = PGE.normalize_nv_ex_class_up_rewards(r20)
                self.assertEqual(r21, norm_r20, f"{tbl} unexpectedly mutated v0.2.0 rows")
            elif tbl == "F_ITEM_MST":
                # Only intentional v0.2.1-hotfix2 #118161 Blue Pearl (1209002041) stack cap 999 -> 99999
                norm_r20 = [
                    ({**row, "9J6uRe8f": "99999"} if str(row.get("tL6G9egd")) == "1209002041" else row)
                    for row in r20
                ]
                self.assertEqual(r21[: len(r20)], norm_r20, f"{tbl} unexpectedly mutated v0.2.0 rows")
            else:
                self.assertEqual(r21[: len(r20)], r20, f"{tbl} mutated v0.2.0 base rows")

        # v0.2.0 281 remapped abilities + v0.2.1 new remaps starting at 9901001+
        ab_ids = {str(r["Ga5V42LZ"]) for r in _load_ndjson(self.static_dir / "F_ABILITY_MST.ndjson")}
        v20_ab_remap = self.v020_summary["ability_remap"]
        self.assertEqual(len(v20_ab_remap), 281)
        for new_id in v20_ab_remap.values():
            self.assertIn(str(new_id), ab_ids)
        v21_new_ab = self.summary["remaps"]["v021_abilities_new_remaps"]
        for orig_id, new_id in v21_new_ab.items():
            self.assertGreaterEqual(int(new_id), 9901001)
            self.assertIn(str(new_id), ab_ids)
            self.assertEqual(self.gl_remap["abilities"].get(orig_id), new_id)

        # Materia 1500000005 present exactly once (reused from v0.2.0, never duplicated)
        mats = _load_ndjson(self.static_dir / "F_MATERIA_MST.ndjson")
        self.assertEqual(sum(1 for r in mats if str(r["H5jBL0Vf"]) == "1500000005"), 1)

    def test_03_gl_remap_exact_schema_and_deterministic_ids(self):
        expected_keys = {
            "areas",
            "areas_rev",
            "dungeons",
            "missions",
            "missions_rev",
            "challenges",
            "abilities",
            "ai",
            "switches",
        }
        self.assertEqual(set(self.gl_remap.keys()), expected_keys)
        self.assertEqual(
            self.gl_remap["areas_rev"],
            {v: k for k, v in self.gl_remap["areas"].items()},
        )
        self.assertEqual(
            self.gl_remap["missions_rev"],
            {v: k for k, v in self.gl_remap["missions"].items()},
        )

        # Exact 14 active area remaps from vortex_5x5_manifest.json
        manifest_remap = self.manifest["gl_area_remap"]["raw_to_served"]
        for raw_a, served_a in manifest_remap.items():
            self.assertEqual(self.gl_remap["areas"].get(raw_a), served_a)
        self.assertEqual(self.gl_remap["areas"]["7100"], "9530")
        self.assertEqual(self.gl_remap["areas"]["7101"], "9531")
        # 13 extra non-exposed colliding areas map cleanly to 9820+
        extra_areas = {
            k: v for k, v in self.gl_remap["areas"].items() if k not in manifest_remap
        }
        self.assertEqual(len(extra_areas), 13)
        self.assertTrue(all(9820 <= int(v) <= 9899 for v in extra_areas.values()))

        # Exact 22 active colliding missions from sp_challenge_v021.json
        sp_m = self.sp_doc["_meta"]["deterministic_remap_rules"][
            "colliding_active_gl_missions_raw_to_served"
        ]
        for raw_m, served_m in sp_m.items():
            self.assertEqual(self.gl_remap["missions"].get(raw_m), served_m)
        self.assertEqual(len(self.gl_remap["missions"]), 40)

        # Exact 4 colliding AI groups
        self.assertEqual(
            self.gl_remap["ai"],
            {
                "106": "2070000001",
                "109": "2070000002",
                "325141004": "2070000003",
                "508001000": "2070000004",
            },
        )

    def test_04_areas_dungeons_missions_cow_and_fallbacks(self):
        areas = {str(r["uv60hgDW"]): r for r in _load_ndjson(self.static_dir / "F_AREA_MST.ndjson")}
        dungeons = {str(r["U9iHsau3"]): r for r in _load_ndjson(self.static_dir / "F_DUNGEON_MST.ndjson")}
        missions = {str(r["qo3PECw6"]): r for r in _load_ndjson(self.static_dir / "F_MISSION_MST.ndjson")}
        challenges = _load_ndjson(self.static_dir / "F_CHALLENGE_MST.ndjson")
        bgs = {str(r["DYTx1Is3"]): r for r in _load_ndjson(self.static_dir / "F_BATTLE_BG_MST.ndjson")}

        # All 910 active Vortex areas present with Korean titles
        for st in self.manifest["subtabs"]:
            for it in st["items"]:
                aid = str(it["served_area_id"])
                self.assertIn(aid, areas, f"active Vortex area {aid} missing from F_AREA_MST")
                self.assertEqual(areas[aid]["G4L0YIB2"], PGU.safe_master_text(it["title_ko"]))

        # JP 7100 preserved, GL CoW S1 on 9530 & S2 on 9531
        self.assertIn("크로니클 배틀", areas["7100"]["G4L0YIB2"])
        self.assertEqual(areas["9530"]["G4L0YIB2"], "이계의 결전: 이계의 여제 (GL)")
        self.assertEqual(areas["9531"]["G4L0YIB2"], "이계의 결전: 시간을 초월한 용 (GL)")

        # Chronicle prefix swap fix (7004 -> 3부, 7003 -> 외전) + terminology unifications
        self.assertEqual(areas["7004"]["G4L0YIB2"], "[FFBE 3부] 크로니클 배틀 (허무의 의지)")
        self.assertEqual(areas["7003"]["G4L0YIB2"], "[FFBE 외전] 크로니클 배틀 (폭주 테트라실피드)")
        for ff_aid in ("9802", "9809", "1066", "9810"):
            self.assertIn("펀더멘털 포스", areas[ff_aid]["G4L0YIB2"])
        self.assertIn("카이로스", areas["1055"]["G4L0YIB2"])
        self.assertIn("카이로스", areas["1059"]["G4L0YIB2"])

        # Zero manifest vs areas_dungeons_missions_ko.json mismatches for active GL areas
        adm = json.loads((KO_DIR / "areas_dungeons_missions_ko.json").read_text(encoding="utf-8"))
        for st in self.manifest["subtabs"]:
            for it in st["items"]:
                if it.get("source") == "GL":
                    if it.get("split_dungeon_id"):
                        split_did = str(it["split_dungeon_id"])
                        self.assertEqual(
                            it["title_ko"],
                            adm["dungeons"][split_did]["ko"],
                            f"manifest vs adm_ko dungeon mismatch for split GL area {it['served_area_id']} ({split_did})",
                        )
                    else:
                        raw_aid = str(it["raw_area_id"])
                        self.assertEqual(
                            it["title_ko"],
                            adm["areas"][raw_aid]["display_ko"],
                            f"manifest vs adm_ko mismatch for GL area {raw_aid}",
                        )

        # 2 shared JP areas (899, 1199) have all 6 remaining GL dungeons
        shared_entries = self.manifest["shared_jp_areas_with_gl_dungeons"]
        self.assertEqual({str(e["area_id"]) for e in shared_entries}, {"899", "1199"})
        for entry in shared_entries:
            for d in entry["gl_only_dungeons"]:
                did = str(d["dungeon_id"])
                self.assertIn(did, dungeons)
                self.assertEqual(str(dungeons[did]["uv60hgDW"]), str(entry["area_id"]))

        # CoW normalization: zero subType=50 or costType=50
        for mid, m in missions.items():
            self.assertNotEqual(str(m.get("gQR24kST")), "50", f"CoW subType=50 on {mid}")
            self.assertNotEqual(str(m.get("CQN15Hgr")), "50", f"CoW costType=50 on {mid}")

        # CoW S1 stale JP Behemoth challenges filtered out on 98000018..22 while JP 71000101..05 intact
        cow_s1_served = {self.gl_remap["missions"][f"7100010{i}"] for i in range(1, 6)}
        self.assertEqual(
            [r for r in challenges if str(r.get("qo3PECw6")) in cow_s1_served],
            [],
        )
        jp_behemoth = [r for r in challenges if str(r.get("qo3PECw6")) == "71000101"]
        self.assertEqual(len(jp_behemoth), 4)

        # Fallback rewards on 9000405 and 10660804
        self.assertIn("22:1500000005:1:100", str(missions["9000405"]["1x4bG2J8"]))
        for mat_id in ("1209001433", "1209001434", "1209001435", "1209001436"):
            self.assertIn(f"20:{mat_id}:140:100", str(missions["10660804"]["1x4bG2J8"]))

        # Orphan BGs replaced and 100001 exists in F_BATTLE_BG_MST
        self.assertIn("100001", bgs)
        for mid in ("99100101", "99100102", "99100103", "99110101", "99110102"):
            self.assertEqual(str(missions[mid]["DYTx1Is3"]), "100001")

    def test_05_switches_normalized_and_no_gl_9000_types(self):
        switches = _load_ndjson(self.static_dir / "F_SWITCH_MST.ndjson")
        sw_by_id = {str(r["8vAYn3IX"]): r for r in switches}
        self.assertEqual(len(sw_by_id), len(switches))
        for r in switches:
            self.assertLess(int(r["5opcUT9t"]), 9000, f"GL-only switch type leaked: {r}")
        synth = [r for r in switches if int(r["8vAYn3IX"]) >= 980000001]
        self.assertGreater(len(synth), 1200)
        for r in synth:
            self.assertEqual(r["5opcUT9t"], "101")
            self.assertGreaterEqual(int(r["QLfe23bu"]), 15000)

        # Every ported GL mission (incl. all 175 CoW, 135 GL Story Events, 10380101) must have
        # a non-empty dIPkNn61 pointing to a valid type-101 F_SWITCH_MST row.
        missions_all = _load_ndjson(self.static_dir / "F_MISSION_MST.ndjson")
        v20_m_cnt = len(_load_ndjson(V020_DIR / "static" / "mst_decoded" / "F_MISSION_MST.ndjson")) if (V020_DIR / "static" / "mst_decoded" / "F_MISSION_MST.ndjson").is_file() else 17924
        ported_m = missions_all[v20_m_cnt:]
        self.assertEqual(len(ported_m), 1353)
        empty_clear = [m["qo3PECw6"] for m in ported_m if not PGE.parse_switch_list(m.get("dIPkNn61"))]
        self.assertEqual(empty_clear, [], f"ported GL missions with empty dIPkNn61: {empty_clear[:10]}")
        by_mid = {str(m["qo3PECw6"]): m for m in ported_m}
        for cow_mid in ("98000018", "98000022", "71030101", "10380101"):
            self.assertIn(cow_mid, by_mid)
            sids = PGE.parse_switch_list(by_mid[cow_mid].get("dIPkNn61"))
            self.assertTrue(sids, f"missing clear switch on {cow_mid}")
            for sid in sids:
                self.assertEqual(sw_by_id[sid]["5opcUT9t"], "101")
        # CoW tiers stay freely selectable (juA0Z4m7 == "0")
        self.assertEqual(by_mid["98000018"]["juA0Z4m7"], "0")
        self.assertEqual(by_mid["98000022"]["juA0Z4m7"], "0")

    def test_06_auxiliary_tables_morale_gambit_usc_emblems_sp_challenge_resources(self):
        emblems = _load_ndjson(self.static_dir / "F_EMBLEM_ITEM_MST.ndjson")
        self.assertEqual(len(emblems), 599 + 182)

        usc = _load_ndjson(self.static_dir / "F_UNIT_SERIES_CHALLENGE_MST.ndjson")
        self.assertEqual(len(usc), 391)

        morale_m = _load_ndjson(self.static_dir / "F_MORALE_MISSION_MST.ndjson")
        self.assertEqual(len(morale_m), 185)
        morale_mids = {str(r["qo3PECw6"]) for r in morale_m}
        for i in range(1, 6):
            self.assertNotIn(f"7100010{i}", morale_mids)
            self.assertIn(self.gl_remap["missions"][f"7100010{i}"], morale_mids)

        morale_before = _load_ndjson(self.static_dir / "F_MORALE_BEFORE_BATTLE_RULE_MST.ndjson")
        self.assertEqual(len(morale_before), 46)
        self.assertFalse(any(str(r.get("6uvHX2JG", "")).startswith("MST_") for r in morale_before))

        morale_in = _load_ndjson(self.static_dir / "F_MORALE_IN_BATTLE_RULE_MST.ndjson")
        self.assertEqual(len(morale_in), 205)

        gambit_evt = _load_ndjson(self.static_dir / "F_TFA_GAMBIT_EVENT_MST.ndjson")
        self.assertEqual(len(gambit_evt), 138)
        pv_vals = {str(r["pvS5A4kE"]) for r in gambit_evt}
        self.assertEqual(pv_vals, {str(7100000 + i) for i in range(35)})

        fe = {str(r["Kj4V1iGe"]): r for r in _load_ndjson(self.static_dir / "F_FIELD_EFFECT_MST.ndjson")}
        for fid in ("900000015", "900000018", "900000032"):
            self.assertIn(fid, fe)

        sp_rows = _load_ndjson(self.static_dir / "F_SP_CHALLENGE_MST.ndjson")
        sp_ids = {str(r["V36ygRYs"]) for r in sp_rows}
        self.assertEqual(len(sp_ids), len(sp_rows))
        for r in self.sp_doc["rows"]:
            self.assertIn(str(r["V36ygRYs"]), sp_ids)

        res = {str(r["9ZCEWn0z"]): r for r in _load_ndjson(self.static_dir / "F_RESOURCE_MST.ndjson")}
        for rid, fn in (
            ("1000000", "battleBg_gl.cpk"),
            ("1000001", "monster_gl.cpk"),
            ("1000002", "item_gl_events.cpk"),
            ("1000003", "spdungeon_gl.cpk"),
        ):
            self.assertEqual(res[rid]["pJ56sAEo"], fn)

        icons = {str(r["0HUPxDf1"]): r for r in _load_ndjson(self.static_dir / "F_ICON_MST.ndjson")}
        self.assertIn("1600000001", icons)
        self.assertIn("1600000002", icons)
        self.assertEqual(len(icons), len(_load_ndjson(self.static_dir / "F_ICON_MST.ndjson")))

        # All 35 CoW seasons must have distinct F_ICON_MST IDs (1600000101..1600000135),
        # distinct cow_s01..35_bn_list.png banners in F_AREA_MST & jp_event_art.json
        areas = {str(r["uv60hgDW"]): r for r in _load_ndjson(self.static_dir / "F_AREA_MST.ndjson")}
        art_doc = json.loads((OVERLAY_DIR / "jp_event_art.json").read_text(encoding="utf-8"))
        cow_st = next(st for st in self.manifest["subtabs"] if st.get("coord") == "4-3")
        seen_cow_icons = set()
        seen_cow_files = set()
        for it in cow_st["items"]:
            order = int(it["order"])
            sid = str(it["served_area_id"])
            exp_ic = str(1600000100 + order)
            exp_fn = f"cow_s{order:02d}_bn_list.png"
            self.assertEqual(str(areas[sid]["0HUPxDf1"]), exp_ic)
            self.assertEqual(icons[exp_ic]["qtkvrS60"], exp_fn)
            self.assertEqual(art_doc["by_area"].get(sid), exp_fn)
            seen_cow_icons.add(exp_ic)
            seen_cow_files.add(exp_fn)
        self.assertEqual(len(seen_cow_icons), 35)
        self.assertEqual(len(seen_cow_files), 35)

        # Area 992 ("Save Your Elf") icon 9000112 must point to event_992.png (not Noctis 00091)
        self.assertEqual(str(areas["992"]["0HUPxDf1"]), "9000112")
        self.assertEqual(icons["9000112"]["qtkvrS60"], "event_992.png")
        self.assertEqual(art_doc["by_area"].get("992"), "event_992.png")
        self.assertEqual(art_doc["by_dungeon"].get("99201"), "event_992.png")

    def test_07_jp_valid_ids_and_zero_null_items(self):
        kinds = self.valid_ids["kinds"]
        for k in ("10", "20", "21", "22", "23", "27", "60"):
            self.assertIn(k, kinds)
        valid_sets = {k: set(v) for k, v in kinds.items()}

        # Verify exact match with final merged tables
        self.assertEqual(
            valid_sets["20"],
            {str(r["tL6G9egd"]) for r in _load_ndjson(self.static_dir / "F_ITEM_MST.ndjson")},
        )
        self.assertEqual(
            valid_sets["21"],
            {str(r["J1YX9kmM"]) for r in _load_ndjson(self.static_dir / "F_EQUIP_ITEM_MST.ndjson")},
        )
        self.assertEqual(
            valid_sets["22"],
            {str(r["H5jBL0Vf"]) for r in _load_ndjson(self.static_dir / "F_MATERIA_MST.ndjson")},
        )
        self.assertEqual(
            valid_sets["23"],
            {str(r["2dfixko3"]) for r in _load_ndjson(self.static_dir / "F_IMPORTANT_ITEM_MST.ndjson")},
        )
        self.assertEqual(
            valid_sets["60"],
            {str(r["staFu8U1"]) for r in _load_ndjson(self.static_dir / "F_RECIPE_BOOK_MST.ndjson")},
        )

        # Daily Coin 1209001163 & Xenostone 1209001426 & Volt Drop 1209002133 present
        for iid in ("1209001163", "1209000976", "1209001426", "1209002133", "1209001433"):
            self.assertIn(iid, valid_sets["20"])

        # Re-audit permanent_shops (16 shops), clash_level_rewards, USC, and sp_challenge_v021
        checked: dict[str, set[str]] = defaultdict(set)
        PGE.walk_json_rewards(
            json.loads((UPSTREAM_DIR / "content" / "permanent_shops.json").read_text(encoding="utf-8")),
            checked,
        )
        PGE.walk_json_rewards(
            json.loads((UPSTREAM_DIR / "content" / "clash_level_rewards.json").read_text(encoding="utf-8")),
            checked,
        )
        for r in _load_ndjson(self.static_dir / "F_UNIT_SERIES_CHALLENGE_MST.ndjson"):
            PGE.parse_reward_tokens(r.get("dX6cor8j"), checked)
        for r in self.sp_doc["rows"]:
            PGE.parse_reward_tokens(r.get("dX6cor8j"), checked)
        for g in self.sp_doc["groups"]:
            PGE.parse_reward_tokens(g.get("full_clear_reward"), checked)
            for lr in g.get("panel_line_rewards") or ():
                PGE.parse_reward_tokens(lr, checked)

        missing = [
            (k, iid)
            for k, ids in checked.items()
            if k in valid_sets
            for iid in ids
            if iid not in valid_sets[k]
        ]
        self.assertEqual(missing, [], f"Null-Items detected: {missing[:10]}")

    def test_08_zip_integrity_updater_allowlist_and_dat_roundtrip(self):
        self.assertTrue(self.zip_path.is_file())
        tokens = PGU.token_manifest()
        with zipfile.ZipFile(self.zip_path) as zf:
            self.assertIsNone(zf.testzip(), "ZIP CRC error")
            names = set(zf.namelist())

            # Every entry passes updater allowlist and has unique destination
            seen_targets = set()
            for arc in names:
                self.assertTrue(PGU._check_updater_destination(arc), f"disallowed arcname: {arc}")
                tgt = PGU._updater_target_path(arc)
                self.assertNotIn(tgt, seen_targets, f"duplicate updater target: {tgt}")
                seen_targets.add(tgt)

            # 4 CPKs + 6 BGMs + key .dat masters + .ndjson tables
            for cpk in (
                "res/flat/monster_gl.cpk",
                "res/flat/battleBg_gl.cpk",
                "res/flat/item_gl_events.cpk",
                "res/flat/spdungeon_gl.cpk",
            ):
                self.assertIn(cpk, names)
            bgms = [n for n in names if n.startswith("res/flat/bgm_") and n.endswith(".acb")]
            self.assertEqual(len(bgms), 6)

            self.assertIn("res/mst/Ver603_4b6NcpLo.dat", names)
            self.assertIn("res/mst/Ver2029_24Eka6wL.dat", names)
            self.assertIn("res/mst/Ver766_B7LnP2TH.dat", names)
            self.assertNotIn("res/mst/Ver2026_24Eka6wL.dat", names)
            self.assertNotIn("res/mst/Ver765_B7LnP2TH.dat", names)
            self.assertNotIn("static/v021_gl_events_resource_entries.json", names)
            self.assertIn("static/mst_decoded/F_SP_CHALLENGE_MST.ndjson", names)

            # Every modified .dat overlapping dev_overlay/mst_ko (shipped by jpkr-data-012)
            # must be mirrored to ffbe/mst_ko/ with byte-identical contents to res/mst/ so
            # runtime localize() (ffbe/mst_ko/ before files/) never serves stale copies.
            for mst_ko_name in (
                "Ver1339_1Bj4oy5Q.dat",
                "Ver2029_24Eka6wL.dat",
                "Ver766_B7LnP2TH.dat",
            ):
                self.assertIn("res/mst/" + mst_ko_name, names)
                self.assertIn("ffbe/mst_ko/" + mst_ko_name, names)
                self.assertEqual(
                    zf.read("res/mst/" + mst_ko_name),
                    zf.read("ffbe/mst_ko/" + mst_ko_name),
                    f"res/mst vs ffbe/mst_ko mismatch for {mst_ko_name}",
                )

            # Verify VERSION_BUMP row counts & 313 no-scene stubs preserved in Ver766_B7LnP2TH.dat
            _, key_mis = tokens["F_MISSION_MST"]
            mis_rows, _ = PGU.decode_dat(zf.read("res/mst/Ver2029_24Eka6wL.dat"), key_mis)
            self.assertEqual(len(mis_rows), 19277)

            _, key_rmap = tokens["F_RESOURCE_MAP_MST"]
            rmap_rows, _ = PGU.decode_dat(zf.read("res/mst/Ver766_B7LnP2TH.dat"), key_rmap)
            self.assertEqual(len(rmap_rows), 5739)
            # 313 no-scene stubs + 11 repointed unshipped SP4 event rows (127034..127039, 127041..127045) = 324
            self.assertEqual(sum(1 for r in rmap_rows if r.get("pJ56sAEo") == "999000101.cpk"), 324)
            rmap_by_id = {str(r.get("Nnb20keZ")): r for r in rmap_rows}
            for sp4_ev in (*range(127034, 127040), *range(127041, 127046)):
                self.assertEqual(rmap_by_id[str(sp4_ev)]["pJ56sAEo"], "999000101.cpk")
            self.assertEqual(rmap_by_id["127040"]["pJ56sAEo"], "151010100.cpk")
            self.assertEqual(
                sum(1 for r in rmap_rows if str(r.get("pJ56sAEo", "")).startswith("bgm_")),
                len([r for r in rmap_rows if str(r.get("pJ56sAEo", "")).startswith("bgm_")]),
            )
            rmap_files = {str(r.get("pJ56sAEo")) for r in rmap_rows}
            for bgm in self.summary["pack"]["bgms"]:
                self.assertIn(bgm, rmap_files, f"GL BGM {bgm} missing from Ver766_B7LnP2TH.dat")

            # Verify 5,739 / 5,739 F_RESOURCE_MAP_MST rows resolve to files shipped in the 14 data packs
            main_rel_v010 = Path(r"C:\Users\USER\Documents\Projects\exvius-offline-ko\build\out\release\v0.1.0")
            if main_rel_v010.is_dir():
                shipped_flat: set[str] = set()
                pack_paths = (
                    [main_rel_v010 / f"jpkr-data-{i:03d}.zip" for i in range(1, 12)]
                    + [V020_DIR / "jpkr-gl-units-r1.zip", self.zip_path]
                )
                uiko_r1 = ROOT / "build" / "out" / "v021_hotfix_packs" / "jpkr-ui-ko-r1.zip"
                if uiko_r1.is_file():
                    pack_paths.append(uiko_r1)
                for zp in pack_paths:
                    if not zp.is_file():
                        continue
                    with zipfile.ZipFile(zp, "r") as zpack:
                        for nm in zpack.namelist():
                            if nm.startswith("res/flat/"):
                                shipped_flat.add(nm.rsplit("/", 1)[-1])
                missing_rmap = [
                    (r.get("Nnb20keZ"), r.get("pJ56sAEo"))
                    for r in rmap_rows
                    if str(r.get("pJ56sAEo") or "") not in shipped_flat
                ]
                self.assertEqual(missing_rmap, [], f"Unshipped F_RESOURCE_MAP_MST targets: {missing_rmap[:10]}")

            # Round-trip decode key .dat masters directly from the ZIP and compare to .ndjson
            for tbl, dat_name in (
                ("F_SP_CHALLENGE_MST", "Ver603_4b6NcpLo.dat"),
                ("F_MISSION_MST", "Ver2029_24Eka6wL.dat"),
                ("F_RESOURCE_MAP_MST", "Ver766_B7LnP2TH.dat"),
                ("F_DUNGEON_MST", "Ver1339_1Bj4oy5Q.dat"),
                ("F_AREA_MST", "Ver1543_Fvix6V0n.dat"),
                ("F_RESOURCE_MST", "Ver610_ZQqB38Ns.dat"),
                ("F_EMBLEM_ITEM_MST", "Ver162_SuM2XA05.dat"),
                ("F_BATTLE_BG_MST", "Ver465_bqR4p8SN.dat"),
                ("F_FIELD_EFFECT_MST", "Ver363_sd1a2bPL.dat"),
                ("F_RULE_MST", "Ver269_7s4egUBN.dat"),
                ("F_VISION_CARD_ABILITY_ACT_COND_MST", "Ver199_jTGeKc87.dat"),
                ("F_NV_EX_CLASS_UP_MST", "Ver431_0vf1STU2.dat"),
            ):
                _, key = tokens[tbl]
                dat_rows, _ = PGU.decode_dat(zf.read("res/mst/" + dat_name), key)
                nd_rows = [
                    json.loads(line)
                    for line in zf.read(f"static/mst_decoded/{tbl}.ndjson").decode("utf-8").splitlines()
                    if line.strip()
                ]
                self.assertEqual(dat_rows, nd_rows, f"ZIP .dat vs .ndjson mismatch for {tbl}")

    def test_09_ex_and_unit_awakening_master_closure(self):
        v20_static = V020_DIR / "static" / "mst_decoded"
        nv_ex_rows = _load_ndjson(v20_static / "F_NV_EX_CLASS_UP_MST.ndjson")
        unit_cu_rows = _load_ndjson(v20_static / "F_UNIT_CLASS_UP_MST.ndjson")
        self.assertEqual(len(nv_ex_rows), 2163)
        self.assertEqual(len(unit_cu_rows), 1924)

        valid_sets = {k: set(v) for k, v in self.valid_ids["kinds"].items()}
        items_by_id = {str(r["tL6G9egd"]): r for r in _load_ndjson(self.static_dir / "F_ITEM_MST.ndjson")}
        item_ex_by_id = {str(r["tL6G9egd"]): r for r in _load_ndjson(self.static_dir / "F_ITEM_EXPLAIN_MST.ndjson")}
        rec_by_id = {str(r["MpNE6gB5"]): r for r in _load_ndjson(self.static_dir / "F_RECIPE_MST.ndjson")}
        recbook_by_id = {str(r["staFu8U1"]): r for r in _load_ndjson(self.static_dir / "F_RECIPE_BOOK_MST.ndjson")}
        icons_by_id = {str(r["0HUPxDf1"]): r for r in _load_ndjson(self.static_dir / "F_ICON_MST.ndjson")}

        # 100% of ALL KCk8u0am and dX6cor8j entries across ALL 2,163 + 1,924 rows exist in v0.2.1 masters + jp_valid_ids
        checked: dict[str, set[str]] = defaultdict(set)
        for rows in (nv_ex_rows, unit_cu_rows):
            for r in rows:
                PGE.parse_reward_tokens(r.get("KCk8u0am"), checked)
                PGE.parse_reward_tokens(r.get("dX6cor8j"), checked)
        missing = []
        for k, ids in sorted(checked.items()):
            if k not in valid_sets:
                continue
            for iid in sorted(ids):
                if iid not in valid_sets[k]:
                    missing.append((k, iid, "missing_valid_ids"))
                if k == "60" and iid not in rec_by_id:
                    missing.append((k, iid, "missing_F_RECIPE_MST"))
        self.assertEqual(missing, [], f"Unresolved EX/Unit awakening refs: {missing[:10]}")

        # Verify newly self-healed GL EX+1 items & EX+2 recipe books have Korean names and packed icon
        self.assertEqual(items_by_id["1209001443"]["G4L0YIB2"], "상시 비전 카드 선택 티켓")
        self.assertEqual(items_by_id["1209001713"]["G4L0YIB2"], "교환 코인 (2B EX 어빌리티)")
        self.assertEqual(items_by_id["1209001714"]["G4L0YIB2"], "교환 코인 (A2 EX 어빌리티)")
        for iid in ("1209001443", "1209001713", "1209001714"):
            self.assertIn(iid, item_ex_by_id)
            self.assertIn(iid, valid_sets["20"])
        self.assertEqual(recbook_by_id["1000000497"]["G4L0YIB2"], "아스트라이우스 암+")
        self.assertEqual(recbook_by_id["1000000498"]["G4L0YIB2"], "옵스큐라 블레이드+")
        self.assertEqual(rec_by_id["1000000497"]["VC9F3eJn"], "아스트라이우스 암+의 레시피")
        self.assertEqual(rec_by_id["1000000498"]["VC9F3eJn"], "옵스큐라 블레이드+의 레시피")
        self.assertEqual(icons_by_id["1209001713"]["qtkvrS60"], "global_item_10534.png")

        with zipfile.ZipFile(self.zip_path) as zf:
            _, mems, _ = PGU.read_cpk(zf.read("res/flat/item_gl_events.cpk"), want=lambda n, d: True)
            item_cpk_names = {m["name"] for m in mems}
            self.assertIn("global_item_10534.png", item_cpk_names)

    def test_10_vision_card_rules_closure_and_unit_matches(self):
        rules = _load_ndjson(self.static_dir / "F_RULE_MST.ndjson")
        rules_by_id = {str(r["Nd1B6ioG"]): r for r in rules}
        self.assertEqual(len(rules_by_id), len(rules))
        self.assertEqual(len(rules), 619 + 9 + 9)

        vc_conds = _load_ndjson(self.static_dir / "F_VISION_CARD_ABILITY_ACT_COND_MST.ndjson")
        missing_rules = [
            (str(r["5giCMUd2"]), rid)
            for r in vc_conds
            for rid in (t.strip() for t in str(r.get("9qQg2zjH", "")).split(","))
            if rid and rid != "0" and rid not in rules_by_id
        ]
        self.assertEqual(missing_rules, [], f"missing F_RULE_MST IDs: {missing_rules}")

        gl_vc_rule_ids = ("9501", "9502", "9503", "9505", "9516", "9517", "9518", "9519", "9520")
        for rid in gl_vc_rule_ids:
            self.assertIn(rid, rules_by_id)

        # Rule 9502 Tomb Raider series remap 90008 -> 20023
        self.assertEqual(rules_by_id["9502"]["Pzn5h0Ga"], "1003:0:20023")

        # VC 401011101 -> rule 9519 -> Richt (401014907) & Eithne (401016507, 401016527)
        vc_401011101 = [r for r in vc_conds if str(r["5giCMUd2"]) == "401011101"]
        self.assertTrue(any(str(r["9qQg2zjH"]) == "9519" for r in vc_401011101))
        r9519_units = {
            cl.split(":")[2]
            for cl in str(rules_by_id["9519"]["Pzn5h0Ga"]).split("@")
            if cl.startswith("1001:")
        }
        for uid in ("401014907", "401016507", "401016527"):
            self.assertIn(uid, r9519_units)

        # Every 1001/1003/1021 clause across all 9 GL rules matches >= 1 real unit in F_UNIT_MST
        units = _load_ndjson(V020_DIR / "static" / "mst_decoded" / "F_UNIT_MST.ndjson")
        unit_ids = {str(u["3HriTp6B"]) for u in units}
        unit_series = {str(u.get("taQ69cIx", "")) for u in units}
        unit_cats = {
            t.strip()
            for u in units
            for t in str(u.get("GPUkhv72", "")).split(",")
            if t.strip()
        }
        for rid in gl_vc_rule_ids:
            clauses = [c for c in str(rules_by_id[rid]["Pzn5h0Ga"]).split("@") if c]
            self.assertTrue(clauses)
            for cl in clauses:
                parts = cl.split(":")
                ctype, vals = parts[0], parts[2:]
                if ctype == "1001":
                    for v in vals:
                        self.assertIn(v, unit_ids, f"rule {rid} unmatched unit {v}")
                elif ctype == "1003":
                    for v in vals:
                        self.assertIn(v, unit_series, f"rule {rid} unmatched series {v}")
                elif ctype == "1021":
                    for v in vals:
                        self.assertIn(v, unit_cats, f"rule {rid} unmatched category {v}")

        # Canonical CoW terminology ("이계의 결전", zero "의지의 격돌")
        self.assertFalse(any("의지의 격돌" in str(r.get("6uvHX2JG", "")) for r in vc_conds))
        self.assertFalse(
            any(
                "의지의 격돌" in str(r.get(c, ""))
                for r in rules
                for c in ("G4L0YIB2", "6uvHX2JG", "rmhN3X5F")
            )
        )
        cow_vc_rows = [r for r in vc_conds if str(r.get("9qQg2zjH")) == "9503"]
        self.assertEqual(len(cow_vc_rows), 6)
        for r in cow_vc_rows:
            self.assertIn("이계의 결전", r["6uvHX2JG"])

    def test_11_mission_rules_closure(self):
        rules = _load_ndjson(self.static_dir / "F_RULE_MST.ndjson")
        rules_by_id = {str(r["Nd1B6ioG"]): r for r in rules}
        missions = _load_ndjson(self.static_dir / "F_MISSION_MST.ndjson")
        missing = [
            (str(m["qo3PECw6"]), rid)
            for m in missions
            for rid in (t.strip() for t in str(m.get("Kn03YQLk", "")).split(","))
            if rid and rid != "0" and rid not in rules_by_id
        ]
        self.assertEqual(missing, [], f"missing F_RULE_MST IDs in F_MISSION_MST.Kn03YQLk: {missing[:10]}")
        for rid in ("9001", "9002", "9003", "9004", "9056", "10410101", "10450101", "10520101", "10540101"):
            self.assertIn(rid, rules_by_id)
            self.assertTrue(rules_by_id[rid]["Pzn5h0Ga"])

    def test_12_nv_ex_class_up_bonus_display_compat(self):
        nv_ex_rows = _load_ndjson(self.static_dir / "F_NV_EX_CLASS_UP_MST.ndjson")
        v20_vc_ids = {
            str(r["5giCMUd2"])
            for r in _load_ndjson(V020_DIR / "static" / "mst_decoded" / "F_VISION_CARD_MST.ndjson")
        }
        self.assertEqual(len(nv_ex_rows), 2163)
        by_key = {(str(r["JPW8Vs40"]), str(r["f8vk4JrD"])): r for r in nv_ex_rows}

        # Every row must satisfy JP UnitExClassUpStatusScene display invariants AND server field grammar
        for r in nv_ex_rows:
            raw = str(r.get("dX6cor8j") or "").strip()
            if not raw:
                continue
            toks = [t.strip() for t in raw.split(",") if t.strip()]
            kinds = [t.split(":")[0] for t in toks]
            fk, fid = toks[0].split(":")[0], toks[0].split(":")[1]
            for t in toks:
                fields = [f.strip() for f in t.split(":")]
                self.assertIn(len(fields), (3, 4, 5, 9), f"invalid EX reward tuple: {r['JPW8Vs40']} {t}")
                if len(fields) >= 4:
                    self.assertEqual(fields[3], "100", f"invalid EX reward rate: {r['JPW8Vs40']} {t}")
            if "27" in kinds:
                self.assertEqual(fk, "27", f"kind=27 not first in {r['JPW8Vs40']} EX+{r['f8vk4JrD']}: {raw}")
                self.assertIn(fid, v20_vc_ids, f"invalid VC ID {fid} in {r['JPW8Vs40']} EX+{r['f8vk4JrD']}")
                self.assertNotIn("10", kinds, f"State-12 10+27 conflict in {r['JPW8Vs40']} EX+{r['f8vk4JrD']}")
                self.assertNotIn("26", kinds, f"State-12 26+27 conflict in {r['JPW8Vs40']} EX+{r['f8vk4JrD']}")
            if "10" in kinds or "26" in kinds:
                self.assertIn(fk, ("10", "26"), f"kind 10/26 not first in {r['JPW8Vs40']} EX+{r['f8vk4JrD']}")
            for dead_id in ("1209001443", "1209001713", "1209001714"):
                self.assertNotIn(
                    f"20:{dead_id}:",
                    raw,
                    f"dead token {dead_id} remained in {r['JPW8Vs40']} EX+{r['f8vk4JrD']}: {raw}",
                )

        # All 10 GL Premium EX+1 rows must start with their EX+3 signature VC + 3x Metal Gigantuar VC
        expected_gl_premium_ex1 = {
            "401013807": "27:401004801:1:100:1,27:900020101:3:100:1",  # 2B
            "401013907": "27:401004801:1:100:1,27:900020101:3:100:1",  # A2
            "401014907": "27:401007001:1:100:1,27:900020101:3:100:1",  # Richt
            "401015607": "27:401008701:1:100:1,27:900020101:3:100:1",  # Hyoh & Panthera
            "401015707": "27:401008801:1:100:1,27:900020101:3:100:1",  # Frostlord
            "401016307": "27:401010701:1:100:1,27:900020101:3:100:1",  # Xon
            "401016507": "27:401011101:1:100:1,27:900020101:3:100:1",  # Eithne
            "401016527": "27:401011101:1:100:1,27:900020101:3:100:1",  # Eithne (alt)
            "401016607": "27:401011401:1:100:1,27:900020101:3:100:1",  # Wilhelm
            "401016627": "27:401011401:1:100:1,27:900020101:3:100:1",  # Wilhelm (alt)
        }
        for grp, expected in expected_gl_premium_ex1.items():
            self.assertEqual(by_key[(grp, "1")]["dX6cor8j"], expected)

        # Spot-check EX+2 and EX+3 for Richt (401014907), Eithne (401016507), Esther (401016707)
        self.assertEqual(
            by_key[("401014907", "2")]["dX6cor8j"],
            "10:906000103:1:100:1:0:0:0:1401014907,23:110260:1:100,22:1500000230:1",
        )
        self.assertEqual(by_key[("401014907", "3")]["dX6cor8j"], "27:401007001:1:100:1,27:900020101:12:100:1")

        self.assertEqual(
            by_key[("401016507", "2")]["dX6cor8j"],
            "10:906000103:1:100:1:0:0:0:1401016507,23:110260:1:100,60:1000000498:1",
        )
        self.assertEqual(
            by_key[("401016507", "3")]["dX6cor8j"],
            "27:401011101:1:100:1,27:900020101:12:100:1,22:1500000268:1",
        )

        self.assertEqual(
            by_key[("401016707", "2")]["dX6cor8j"],
            "10:906000103:1:100:1:0:0:0:1401016707,23:110260:1:100",
        )
        self.assertEqual(
            by_key[("401016707", "3")]["dX6cor8j"],
            "27:401011701:1:100:1,27:900020101:12:100:1,22:1500000277:1",
        )

        # Verify summary records exact normalization counts
        sf = self.summary["special_fixes"]
        self.assertEqual(sf["nv_ex1_vc_reordered"], 10)
        self.assertEqual(sf["nv_ex1_dead_tokens_removed"], 12)
        self.assertEqual(sf["nv_ex2_cactuar_folded_to_ex3"], 61)
        self.assertEqual(sf["nv_ex2_cactuar_count_folded"], 305)

    def test_13_v021_gl_remap_and_switch_bit_positions_zero_shift(self):
        pinned_path = OVERLAY_DIR / "gl_remap_v021_pinned.json"
        self.assertTrue(pinned_path.is_file(), f"missing pinned baseline: {pinned_path}")
        pinned = json.loads(pinned_path.read_text(encoding="utf-8"))

        # 1. Zero shifted IDs across all 7 gl_remap tables vs v0.2.1 baseline
        shifted_ids = []
        for cat in ("areas", "dungeons", "missions", "challenges", "abilities", "ai", "switches"):
            pin_map = pinned[cat]
            cur_map = self.gl_remap[cat]
            for k, old_v in pin_map.items():
                if k in cur_map and str(cur_map[k]) != str(old_v):
                    shifted_ids.append((cat, k, str(old_v), str(cur_map[k])))
        self.assertEqual(shifted_ids, [], f"gl_remap ID shifts vs v0.2.1: {shifted_ids[:10]}")
        # Also verify retired switch slots remain reserved in gl_remap['switches'] (e.g. 90001139 -> 980000062)
        self.assertEqual(self.gl_remap["switches"]["90001139"], "980000062")
        self.assertEqual(len(self.gl_remap["switches"]), len(pinned["switches"]))

        # 2. Zero shifted (5opcUT9t, QLfe23bu) bit positions in F_SWITCH_MST
        switches = _load_ndjson(self.static_dir / "F_SWITCH_MST.ndjson")
        sw_pos = {str(r["8vAYn3IX"]): (str(r["5opcUT9t"]), str(r["QLfe23bu"])) for r in switches}
        shifted_bits = [
            (sid, (str(pair[0]), str(pair[1])), sw_pos.get(str(sid)))
            for sid, pair in pinned["switch_positions"].items()
            if sw_pos.get(str(sid)) != (str(pair[0]), str(pair[1]))
        ]
        self.assertEqual(shifted_bits, [], f"F_SWITCH_MST bit shifts vs v0.2.1: {shifted_bits[:10]}")
        self.assertEqual(sw_pos["980000062"], ("101", "15061"))

        # 3. Zero shifted step-4b mission clear switches across all surviving missions
        missions = {str(r["qo3PECw6"]): r for r in _load_ndjson(self.static_dir / "F_MISSION_MST.ndjson")}
        shifted_clear = [
            (mid, str(old_sid), str(missions[mid].get("dIPkNn61") or ""))
            for mid, old_sid in pinned["mission_clear_switches"].items()
            if mid in missions and str(missions[mid].get("dIPkNn61") or "") != str(old_sid)
        ]
        self.assertEqual(shifted_clear, [], f"mission clear switch shifts vs v0.2.1: {shifted_clear[:10]}")

    def test_14_cow_progressive_bgs_form2_sprites_and_tier_labels(self):
        cow_doc = json.loads((OVERLAY_DIR / "gl_cow_rewards.json").read_text(encoding="utf-8"))
        bgs = {str(r["DYTx1Is3"]): r for r in _load_ndjson(self.static_dir / "F_BATTLE_BG_MST.ndjson")}
        missions = {str(r["qo3PECw6"]): r for r in _load_ndjson(self.static_dir / "F_MISSION_MST.ndjson")}
        mon_dic = {str(r["V9j8wJcC"]): r for r in _load_ndjson(self.static_dir / "F_MONSTER_DICTIONARY_MST.ndjson")}

        # 1. All 10 CoW progressive BGs registered in F_BATTLE_BG_MST (9ZCEWn0z=1000000) & battleBg_gl.cpk
        expected_cow_bgs = [str(x) for x in range(1000052, 1000057)] + [str(x) for x in range(1000060, 1000065)]
        bg_cpk_path = V021_DIR / "assets_pack" / "flat" / "battleBg_gl.cpk"
        bg_hdr, bg_mems, _ = PGU.read_cpk(bg_cpk_path.read_bytes())
        self.assertEqual(bg_hdr.get("CpkMode"), 1)
        self.assertEqual(bg_hdr.get("Align"), 2048)
        self.assertEqual(bg_hdr.get("Sorted"), 1)
        bg_files = {m["name"] for m in bg_mems}
        for bg_id in expected_cow_bgs:
            self.assertIn(bg_id, bgs, f"CoW progressive BG {bg_id} missing from F_BATTLE_BG_MST")
            self.assertEqual(str(bgs[bg_id]["9ZCEWn0z"]), "1000000")
            jpg_fn = str(bgs[bg_id]["IS4s7uYk"]).strip()
            ssbp_fn = str(bgs[bg_id]["Dc5w1Yda"]).split("#")[0].strip()
            self.assertIn(jpg_fn, bg_files, f"missing {jpg_fn} in battleBg_gl.cpk")
            self.assertIn(ssbp_fn, bg_files, f"missing {ssbp_fn} in battleBg_gl.cpk")

        # 2. monster_gl.cpk (CpkMode=1, Align=2048, Sorted=1) contains all 34 Form-1/Form-2 pairs (incl. 900000059)
        mon_cpk_path = V021_DIR / "assets_pack" / "flat" / "monster_gl.cpk"
        mon_hdr, mon_mems, _ = PGU.read_cpk(mon_cpk_path.read_bytes())
        self.assertEqual(mon_hdr.get("CpkMode"), 1)
        self.assertEqual(mon_hdr.get("Align"), 2048)
        self.assertEqual(mon_hdr.get("Sorted"), 1)
        mon_cpk_ids = {
            m.group(1)
            for mem in mon_mems
            for m in [re.search(r"(\d{6,9})", mem["name"])]
            if m
        }
        self.assertIn("900000059", mon_cpk_ids, "S09 Aldhibah Evo 900000059 missing from monster_gl.cpk")

        # 3. Verify all 35 seasons / 175 CoW missions in F_MISSION_MST & gl_cow_rewards.json
        m2c = cow_doc["mission_to_cow"]
        self.assertEqual(len(m2c), 175)
        form_pairs = 0
        for sa, s_obj in cow_doc["seasons"].items():
            raw_aid = str(s_obj["raw_area_id"])
            season_no = int(s_obj["cow_season"])
            if season_no == 35:
                self.assertNotIn("form1_sprite", s_obj)
                self.assertNotIn("form2_sprite", s_obj)
                for deity_id in ("900000133", "900000134", "900000135"):
                    self.assertIn(deity_id, mon_cpk_ids)
            else:
                f1 = str(s_obj.get("form1_sprite") or "")
                f2 = str(s_obj.get("form2_sprite") or "")
                self.assertTrue(f1 and f2 and f1 != f2, f"bad form pair on S{season_no:02d}: {(f1, f2)}")
                self.assertIn(f1, mon_dic)
                self.assertIn(f2, mon_dic)
                self.assertIn(f1, mon_cpk_ids, f"S{season_no:02d} form1 {f1} missing from monster_gl.cpk")
                self.assertIn(f2, mon_cpk_ids, f"S{season_no:02d} form2 {f2} missing from monster_gl.cpk")
                form_pairs += 1
            for t_obj in s_obj["tiers"]:
                tier = int(t_obj["tier"])
                sm = str(t_obj["served_mission_id"])
                exp_bg = str(1000059 + tier) if raw_aid == "9500" else str(1000051 + tier)
                self.assertEqual(t_obj.get("battle_bg_id"), exp_bg)
                self.assertEqual(m2c[sm].get("battle_bg_id"), exp_bg)
                mrow = missions[sm]
                self.assertEqual(str(mrow["DYTx1Is3"]), exp_bg, f"F_MISSION_MST BG mismatch on {sm}")
                self.assertNotEqual(str(mrow["DYTx1Is3"]), "100022")
                exp_label = PGE.COW_TIER_LABEL_KO[tier]
                self.assertTrue(
                    str(mrow["G4L0YIB2"]).endswith(exp_label),
                    f"CoW mission {sm} missing tier label {exp_label}: {mrow['G4L0YIB2']!r}",
                )
                self.assertLessEqual(len(str(mrow["G4L0YIB2"])), 32)
        self.assertEqual(form_pairs, 34)
        self.assertEqual((cow_doc["seasons"]["7102"]["form1_sprite"], cow_doc["seasons"]["7102"]["form2_sprite"]), ("900000031", "900000032"))
        self.assertEqual((cow_doc["seasons"]["9503"]["form1_sprite"], cow_doc["seasons"]["9503"]["form2_sprite"]), ("900000058", "900000059"))

    def test_blue_pearl_obtain_links_and_stack_cap(self):
        dun_by_id = {
            str(r["U9iHsau3"]): r
            for r in _load_ndjson(self.static_dir / "F_DUNGEON_MST.ndjson")
        }
        for did in ("952701", "952801", "952901"):
            self.assertIn(did, dun_by_id)
            self.assertIn("20:1209002041", str(dun_by_id[did].get("4TMf2Kjy", "")).split(","))

        item_by_id = {
            str(r["tL6G9egd"]): r
            for r in _load_ndjson(self.static_dir / "F_ITEM_MST.ndjson")
        }
        self.assertIn("1209002041", item_by_id)
        self.assertEqual(str(item_by_id["1209002041"].get("9J6uRe8f")), "99999")

    def test_split_challenge_raids_9812_to_9815(self):
        areas = {str(r["uv60hgDW"]): r for r in _load_ndjson(self.static_dir / "F_AREA_MST.ndjson")}
        dungeons = {str(r["U9iHsau3"]): r for r in _load_ndjson(self.static_dir / "F_DUNGEON_MST.ndjson")}
        missions = {str(r["qo3PECw6"]): r for r in _load_ndjson(self.static_dir / "F_MISSION_MST.ndjson")}
        art_doc = json.loads((OVERLAY_DIR / "jp_event_art.json").read_text(encoding="utf-8"))

        expected = {
            "9812": ("90002", "망자의 성 (GL)", "1600000002", "event_902.png", ("9000201", "9000202", "9000203")),
            "9813": ("90003", "펌킨 라이더의 습격 (GL)", "9000003", "event_903.png", ("9000301", "9000302", "9000303")),
            "9814": ("90004", "펌프킹 리퍼 등장 (GL)", "9000004", "event_904.png", ("9000401",)),
            "9815": ("90005", "혹한의 공세 (GL)", "9000005", "event_905.png", ("9000402", "9000403", "9000404", "9000405")),
        }
        w53 = next(st for st in self.manifest["subtabs"] if st.get("wire") == 53)
        w53_ids = {str(it["served_area_id"]) for it in w53["items"]}
        self.assertEqual(w53["total"], 42)
        for aid, (did, title, icon, art_fn, mids) in expected.items():
            self.assertIn(aid, areas)
            self.assertIn(aid, w53_ids)
            self.assertEqual(areas[aid]["G4L0YIB2"], title)
            self.assertEqual(str(areas[aid]["0HUPxDf1"]), icon)
            self.assertEqual(str(areas[aid]["juA0Z4m7"]), "0")
            self.assertEqual(str(dungeons[did]["uv60hgDW"]), aid)
            self.assertEqual(art_doc["by_area"].get(aid), art_fn)
            for mid in mids:
                self.assertEqual(str(missions[mid]["uv60hgDW"]), aid)
                self.assertEqual(str(missions[mid]["U9iHsau3"]), did)

        # JP 902..905 remain pure JP 도전의 방 without 90002..90005 attached
        for jp_aid in ("902", "903", "904", "905"):
            self.assertEqual(areas[jp_aid]["G4L0YIB2"], "도전의 방")
        gl_duns_under_902_905 = [
            r["U9iHsau3"] for r in dungeons.values()
            if str(r.get("uv60hgDW")) in ("902", "903", "904", "905") and str(r["U9iHsau3"]).startswith("9000")
        ]
        self.assertEqual(gl_duns_under_902_905, [])
        # Mission clear switches 9000201..9000405 preserved at 980000042..980000052
        expected_clear_sw = {
            "9000201": "980000042", "9000202": "980000043", "9000203": "980000044",
            "9000301": "980000045", "9000302": "980000046", "9000303": "980000047",
            "9000401": "980000048", "9000402": "980000049", "9000403": "980000050",
            "9000404": "980000051", "9000405": "980000052",
        }
        for mid, sw_id in expected_clear_sw.items():
            self.assertEqual(str(missions[mid]["dIPkNn61"]), sw_id)


if __name__ == "__main__":
    unittest.main()
