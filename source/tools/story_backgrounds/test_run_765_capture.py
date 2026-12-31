"""Offline 765 writer tests. All deliveries are synthetic, with no SDK or ADB calls."""
import json
from pathlib import Path
import tempfile
import threading
import unittest
from unittest.mock import patch

import cv2
import numpy as np

from tools.story_backgrounds import run_765_capture as runner


class Recording765(unittest.TestCase):
    def test_retest_rejects_unaffected_missions(self):
        mids = [f"7650{area}0{scene}" for area in range(1, 9) for scene in (1, 7)]
        mids.remove("7650807")
        mids.extend(("7650205", "7650806", "7650808"))
        known = {m: dict(scenes=[[]] * (2 if n < 2 else 1), dialogue_count=13 if n < 6 else 14)
                 for n, m in enumerate(mids)}
        form = dict(missions={m: {"cue": {"fast": not m.endswith("01")}} for m in mids})
        coverage = {m: dict(scenes=v["scenes"], dialogues=v["dialogue_count"]) for m, v in known.items()}
        docs = {"inventory.json": dict(area="765", missions=known), "plan.json": form,
                "coverage.json": dict(missions=coverage), "frozen.json": dict(plan=runner.acceptance.digest(form))}
        out = runner.OUTPUT_ROOT / "offline"
        with patch.object(runner.acceptance, "read", side_effect=lambda p: docs[p.name]), \
                patch.object(runner.acceptance, "check_plan"):
            plan = runner.command_plan(None, out, label="a765r5")
            self.assertEqual(plan["missions"], ["7650507", "7650607", "7650801", "7650806", "7650808"])
            self.assertEqual(plan["rapid"], ["7650507", "7650607", "7650806", "7650808"])
            self.assertEqual(runner.command_plan("7650607", out, label="a765r5")["missions"], ["7650607"])
            with self.assertRaises(RuntimeError):
                runner.command_plan("7650607.7650701", out, label="a765r5")
            followup = runner.command_plan(None, out, label="a765r6")
            self.assertEqual(followup["missions"], ["7650607", "7650801"])
            self.assertEqual(followup["rapid"], ["7650607"])
            with self.assertRaises(RuntimeError):
                runner.command_plan("7650507.7650607", out, label="a765r6")
            for label in ("a765r7", "a765r8"):
                gate = runner.command_plan(None, out, label=label)
                self.assertEqual(gate["missions"], ["7650607"])
                self.assertEqual(gate["rapid"], ["7650607"])
                with self.assertRaises(RuntimeError):
                    runner.command_plan("7650607.7650801", out, label=label)

    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.folder = Path(temp.name)
        driver = runner.recording_driver()
        engine = driver.backend(dict(rapid=["7650101"]))
        self.display = engine.Display(None, 2, self.folder, 0)
        self.assertIs(engine.gate, runner.gate)
        self.assertEqual(engine.SLOTS, {"127.0.0.1:16448": (2, "tcp:15448")})
        self.raw = np.zeros((1920, 1080, 4), np.uint8)
        self.raw[:960, :, 0] = 255

    def feed(self, count):
        raw = self.raw.tobytes()
        for n in range(count):
            mid = "7650101" if n < count // 2 else "7650107"
            self.display.frames.put((mid, 3.125 + n * .025, raw), timeout=3)

    def test_stalled_disk_does_not_block_encoder_or_change_times(self):
        # 34 seconds of deliveries at 40 Hz while the first write is still blocked.
        ready = threading.Event()
        saved = []

        def slow(_ledger, mid, stamp, _data):
            if not ready.wait(8):
                raise TimeoutError("encoder blocked on disk")
            saved.append((mid, stamp))

        d = self.display
        d.reader = threading.Thread(target=self.feed, args=(1360,))
        with patch.object(d, "persist", slow), patch.object(cv2, "cvtColor", return_value=None), \
                patch.object(cv2, "flip", return_value=None), \
                patch.object(cv2, "imencode", return_value=(True, np.zeros(800000, np.uint8))):
            d.start()
            try:
                d.reader.join(timeout=5)
                self.assertFalse(d.reader.is_alive())
            finally:
                ready.set()
                d.finish()
        self.assertIsNone(d.fault)
        self.assertEqual(saved, [("7650101" if n < 680 else "7650107", 3.125 + n * .025)
                                 for n in range(1360)])

    def test_frame_bytes_and_ledger(self):
        d = self.display
        d.reader = threading.Thread(target=self.feed, args=(2,))
        d.start()
        d.finish()
        self.assertIsNone(d.fault)
        ledger = (self.folder / "video-sampling.ndjson").read_text("utf8").splitlines()
        expected = cv2.flip(cv2.cvtColor(self.raw, cv2.COLOR_RGBA2BGR), 0)
        ok, jpeg = cv2.imencode(".jpg", expected, [cv2.IMWRITE_JPEG_QUALITY, 93])
        self.assertTrue(ok)
        self.assertEqual(len(ledger), 2)
        for n, mid in enumerate(("7650101", "7650107")):
            key = f"{n+1:06d}-{mid}"
            self.assertEqual(json.loads(ledger[n]), dict(key=key, frame=n+1, t=3.125 + .025*n))
            self.assertEqual((self.folder / (key + ".jpg")).read_bytes(), jpeg.tobytes())
        meta = json.loads((self.folder / "display-capture.json").read_text("utf8"))
        self.assertEqual(meta["sampled"], 2)
        self.assertIsNone(meta["error"])

    def test_exclusive_write_failure_reaches_display(self):
        file = self.folder / "000001-7650107.jpg"
        file.write_bytes(b"existing")
        d = self.display
        d.reader = threading.Thread(target=self.feed, args=(1,))
        d.start()
        d.finish()
        self.assertIsInstance(d.fault, FileExistsError)
        self.assertEqual(file.read_bytes(), b"existing")
        self.assertEqual((self.folder / "video-sampling.ndjson").read_bytes(), b"")
        self.assertEqual(d.count, 0)


if __name__ == "__main__":
    unittest.main()
