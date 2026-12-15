"""Fault isolation, automatic reference selection and fresh history on receipt clocks."""

import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

import cv2
import numpy as np

from medical_layer import config
from medical_layer.dataset.auto_view import AutoView
from medical_layer.dataset.fault_replay import audit, perturb, replay
from medical_layer.dataset.scene_layers import INTERVAL


class Automatic(unittest.TestCase):
    def setUp(self):
        self.v = AutoView("east", "room")
        self.n = -1
        self.rng = np.random.default_rng(672)
        self.base = self.rng.integers(35, 206, (180, 320, 3), np.uint8)
        self.base[115:] = 118

    def image(self):
        return (self.base+self.rng.integers(-3, 4, self.base.shape, np.int16)).astype(np.uint8)

    def look(self, image=None, step=1):
        self.n += step
        image = self.image() if image is None else image
        return self.v.update("east", self.n, self.n*INTERVAL, image)

    def ready(self):
        for _ in range(20):
            row, layer, events = self.look()
            if row["ground_cells"]:
                self.assertIsNotNone(events)
                return row, layer
        self.fail("no initial ground proposal")

    def test_automatic_setup_requires_quiet_and_spread(self):
        for _ in range(22):
            row, layer, _ = self.look(self.rng.integers(0, 255, self.base.shape, np.uint8))
            self.assertIsNone(row["reference_ns"])
            self.assertIsNone(layer)
        for _ in range(config.ROOM_HZ):
            self.assertIsNone(self.look()[0]["reference_ns"])
        row, _ = self.ready()
        self.assertGreater(row["reference_ns"], 0)

    def test_blank_and_unsupported_start(self):
        for _ in range(18):
            row, layer, _ = self.look(np.zeros_like(self.base))
            self.assertEqual(row["state"], "flat")
            self.assertIsNone(layer)
        self.base[:] = 78
        for _ in range(20):
            self.assertIsNone(self.look()[0]["reference_ns"])

    def test_loss_and_fresh_recovery(self):
        ready, mask = self.ready()
        snapshot = mask.copy()
        self.n += 1
        row, a, b = self.v.update("east", self.n, None, None)
        self.assertEqual(row["state"], "missing")
        self.assertIsNone(a)
        self.assertIsNone(b)
        for _ in range(config.ROOM_HZ-1):
            row, a, b = self.look()
            self.assertIsNone(a)
            self.assertIsNone(b)
            self.assertTrue(all(t > ready["time_ns"] for t in row["evidence_ns"]))
        fresh, _ = self.ready()
        self.assertGreater(fresh["generation"], ready["generation"])
        self.assertEqual(fresh["reference_ns"], ready["reference_ns"])
        np.testing.assert_array_equal(mask, snapshot)

    def test_skipped_tick_and_changed_resolution(self):
        self.ready()
        self.assertIsNone(self.look(step=2)[1])
        row, layer, _ = self.look(self.image()[:, :200])
        self.assertEqual(row["state"], "resolution_changed")
        self.assertIsNone(layer)

    def test_no_automatic_adoption_of_moved_view(self):
        old, _ = self.ready()
        for _ in range(30):
            row, layer, _ = self.look(np.roll(self.image(), 12, axis=1))
            self.assertFalse(row["evidence_ns"])
            self.assertIsNone(layer)
            self.assertEqual(row["reference_ns"], old["reference_ns"])
        self.ready()

    def test_incorrect_metadata_and_stale_input(self):
        self.ready()
        n = self.n+1
        for args in (("wrong", n, n*INTERVAL, self.base), ("east", n, None, self.base),
                     ("east", n, (n+1)*INTERVAL, self.base), ("east", n, 0, self.base),
                     ("east", n-1, None, None)):
            with self.assertRaises(ValueError):
                self.v.update(*args)
        row, layer, _ = self.v.update("east", n+4, n*INTERVAL, self.base)
        self.assertEqual(row["state"], "stale")
        self.assertIsNone(layer)

    def test_duplicate_and_new_timestamps(self):
        self.ready()
        picture = self.image()
        self.look(picture)
        for _ in range(5):
            row, layer, _ = self.look(picture.copy())
            self.assertEqual(row["state"], "possible_repeat")
            self.assertIsNone(layer)
        self.assertIsNone(self.look()[1])

    def test_audit_checks_mask_and_metadata(self):
        clean = [dict(process_ns=123, mask_sha256="a", state="observed")]
        audit(clean, [dict(clean[0], process_ns=50)], [])
        for bad in (dict(mask_sha256="b"), dict(state="settling")):
            with self.assertRaisesRegex(ValueError, "unaffected"):
                audit(clean, [dict(clean[0], **bad)], [])
        with self.assertRaisesRegex(ValueError, "leaked"):
            audit(clean*2, [clean[0], dict(clean[0], fault="black")], [(1, 2, "black")])

    def test_recompression_changes_bytes(self):
        original = cv2.resize(self.base, (1280, 720))
        result = perturb(original, "compressed", original, 0)
        self.assertEqual(result.shape, original.shape)
        self.assertFalse(np.array_equal(result, original))
        with self.assertRaises(ValueError):
            perturb(original, "freeze", None, 0)


ROOT = Path(__file__).resolve().parents[2]
TAKE = "room-20261214-170417-524865"
SOURCE = ROOT/"datasets"/"medical_layer"/"surroundings"/"inbox"/TAKE
MAP = ROOT/"runs"/"medical_layer"/"phase0"/TAKE/"confirmed"/"camera-map.json"


@unittest.skipUnless(SOURCE.is_dir() and MAP.is_file(), "private development recording absent")
class Paired(unittest.TestCase):
    def test_confirmed_recording_with_either_camera_interrupted(self):
        with TemporaryDirectory() as tmp:
            out = Path(tmp)/"replay"
            replay(SOURCE, MAP, out, seconds=8)
            cases = json.loads((out/"report.json").read_text())["cases"]
            self.assertEqual(set(cases), {"clean", "left", "right", "both"})
            for checks in cases["both"]["checks"].values():
                self.assertGreater(checks[0]["prior_cells"], 0)
                self.assertEqual(checks[0]["first_state"], "missing")
                self.assertIsNotNone(checks[0]["observed_tick"])


class RecoveryReview(unittest.TestCase):
    def test_ordered_segments_hold_the_original_fault(self):
        from medical_layer.dataset.fault_replay import TRIALS
        from medical_layer.dataset.fault_review import clips
        report = dict(hz=config.ROOM_HZ, cameras=["one", "two"], trials=TRIALS,
                      cases={"clean": {"streams": {"one": [None]*766}}})
        previous = 0
        for (_, start, stop, injected, label), fault in zip(clips(report), TRIALS):
            self.assertGreaterEqual(start, previous)
            self.assertLess(start, injected)
            self.assertGreaterEqual(stop, fault[1])
            self.assertEqual(label, fault[2])
            previous = stop

    def test_late_ground_evidence_must_come_from_new_frames(self):
        blank = dict(state="missing", tick=1, generation=2, time_ns=None, mask_sha256=None,
                     ground_cells=None, evidence_ns=[], fault="drop")
        new = dict(blank, tick=2, time_ns=2*INTERVAL, evidence_ns=[0], fault=None)
        rows = [dict(blank, tick=0, generation=1, fault=None), blank, new]
        with self.assertRaisesRegex(ValueError, "history crossed"):
            audit(rows, rows, [(1, 2, "drop")])

    def test_frozen_and_shifted_recording(self):
        if not (SOURCE.is_dir() and MAP.is_file()):
            self.skipTest("private development recording absent")
        from medical_layer.dataset.room_scan import confirmed
        from medical_layer.dataset.site_replay import schedule, local_file
        cameras, times = confirmed(SOURCE, MAP)
        origin = min(ts[0] for ts in times)
        for c, ts in zip(cameras, times):
            name = c["label"]
            views = {k: AutoView(name, TAKE) for k in ("compressed", "small_shift")}
            cap = cv2.VideoCapture(str(local_file(SOURCE, c["video"])))
            last = -1
            counts = {k: 0 for k in views}
            frozen = None
            try:
                for idx, at in schedule(ts, origin, config.ROOM_HZ, origin+110*INTERVAL):
                    for _ in range(idx-last):
                        self.assertTrue(cap.grab())
                    last = idx
                    ok, image = cap.retrieve()
                    self.assertTrue(ok)
                    tick = (at-origin)//INTERVAL
                    if tick == 46:
                        frozen = image
                    for kind, view in views.items():
                        current = image if tick < 47 else perturb(image, kind, frozen, tick)
                        row, mask, _ = view.update(name, tick, ts[idx]-origin, current)
                        if tick == 46:
                            self.assertGreater(row["ground_cells"], 0)
                        if tick >= 47:
                            counts[kind] += 1
                            self.assertIsNone(mask, (name, kind, tick))
            finally:
                cap.release()
            self.assertEqual(counts, {"compressed": 64, "small_shift": 64})
