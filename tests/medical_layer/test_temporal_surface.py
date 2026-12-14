"""Per-camera ground evidence expires on visibility, clock or viewpoint changes."""

import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

import cv2
import numpy as np

from medical_layer import config
from medical_layer.dataset.site_replay import replay, summary
from medical_layer.dataset.temporal_surface import GroundWatch


class GroundTests(unittest.TestCase):
    step = 100_000_000

    def setUp(self):
        self.a = np.full((180, 320, 3), 120, np.uint8)
        self.a[:100] = np.random.default_rng(13).integers(30, 200, (100, 320, 3), dtype=np.uint8)
        self.watch = GroundWatch("A")
        self.region = np.s_[127:147, 146:174]
        self.t = 0

    def sample(self, image, **kwargs):
        row, mask = self.watch.update("A", "north", self.t, image, **kwargs)
        self.t += self.step
        return row, mask

    def ready(self):
        for _ in range(2*config.MATCH_FRAMES-1):
            row, mask = self.sample(self.a)
            self.assertIsNone(mask)
            self.assertIsNone(row["pixels"])
        row, mask = self.sample(self.a)
        self.assertEqual(row["state"], "draft")
        self.assertTrue(mask[self.region].all())
        self.assertEqual(row["evidence_ns"], list(range(self.t-config.MATCH_FRAMES*self.step,
                                                       self.t, self.step)))
        return mask

    def test_current_veto_and_fresh_return(self):
        mask = self.ready()
        mask[:] = 0
        veto = np.zeros_like(mask)
        veto[self.region] = 1
        _, masked = self.sample(self.a, exclude=veto)
        self.assertTrue(masked.any())
        self.assertFalse(masked[self.region].any())
        for _ in range(config.MATCH_FRAMES-1):
            self.assertFalse(self.sample(self.a)[1][self.region].any())
        self.assertTrue(self.sample(self.a)[1][self.region].all())

    def test_stationary_new_patch_does_not_become_floor(self):
        self.ready()
        for step in (7, 14, 60):
            b = self.a.copy()
            b[self.region] += step
            for _ in range(config.MATCH_FRAMES+1):
                _, mask = self.sample(b)
                self.assertTrue(mask.any())
                self.assertFalse(mask[self.region].any())

    def test_empty_is_different_from_unavailable(self):
        self.ready()
        row, mask = self.sample(self.a, exclude=np.ones(self.a.shape[:2], np.uint8))
        self.assertEqual((row["state"], row["pixels"]), ("empty", 0))
        self.assertFalse(mask.any())
        row, mask = self.sample(None)
        self.assertIsNone(mask)
        self.assertEqual((row["reason"], row["pixels"]), ("feed_gap", None))
        self.ready()

    def test_timeout_and_resolution(self):
        self.ready()
        self.t += config.MAX_GAP_US*1000
        row, mask = self.sample(self.a)
        self.assertIsNone(mask)
        self.assertEqual(row["reason"], "reconnect")
        row, mask = self.sample(self.a[::2, ::2])
        self.assertEqual(row["reason"], "resolution")
        self.assertIsNone(mask)

    def test_view_change(self):
        self.ready()
        row, mask = self.watch.update("A", "south", self.t, self.a)
        self.assertIsNone(mask)
        self.assertEqual((row["view"], row["evidence_ns"]), ("south", []))

    def test_translation_and_reference_expiry(self):
        self.ready()
        row, mask = self.sample(np.roll(self.a, 2, axis=1))
        self.assertIsNone(mask)
        self.assertFalse(row["evidence_ns"])
        self.assertIsNone(self.sample(self.a)[1])
        while self.t < config.MAX_REFERENCE_US*1000:
            self.sample(self.a)
        row, mask = self.sample(self.a)
        self.assertEqual(row["reason"], "reference_expired")
        self.assertIsNone(mask)

    def test_wrong_camera_bad_times_and_bad_masks_do_not_advance(self):
        self.ready()
        for cam, view, ts in (("B", "north", self.t), ("A", "south", 0), ("A", "", self.t)):
            with self.assertRaises(ValueError):
                self.watch.update(cam, view, ts, self.a)
        with self.assertRaises(ValueError):
            self.sample(self.a, exclude=self.a)
        self.assertEqual(self.sample(self.a)[0]["state"], "draft")

    def test_one_pixel_exclusion_survives_downsampling(self):
        self.a = cv2.resize(self.a, (801, 451), interpolation=cv2.INTER_NEAREST)
        for _ in range(2*config.MATCH_FRAMES):
            _, mask = self.sample(self.a)
        self.assertTrue(mask[360, 401])
        veto = np.zeros_like(mask)
        veto[360, 401] = 1
        self.assertFalse(self.sample(self.a, exclude=veto)[1][360, 401])
        self.assertFalse(self.sample(self.a)[1][360, 401])

    def test_failed_view_does_not_change_other_camera(self):
        peer = GroundWatch("B")
        for i in range(2*config.MATCH_FRAMES):
            peer.update("B", "north", self.t, self.a)
            self.sample(self.a)
        row, mask = peer.update("B", "north", self.t, None)
        self.assertIsNone(mask)
        self.assertEqual(row["reason"], "feed_gap")
        self.assertEqual(self.sample(self.a)[0]["state"], "draft")

    def test_replay_separates_feeds_and_retains_only_counts(self):
        with TemporaryDirectory() as temp:
            folder = Path(temp)
            n = 10
            cameras = [dict(label=label, video=label+".mov", frames=n, frame_times="times",
                            size=[320, 180]) for label in ("left", "right")]
            (folder/"manifest.json").write_text(json.dumps(dict(cameras=cameras)))
            (folder/"times").write_text("".join(json.dumps(dict(frame=i,timestamp_ns=self.step*i))
                                                +"\n" for i in range(n)))
            with patch("medical_layer.dataset.site_replay.cv2.VideoCapture") as capture:
                video = capture.return_value
                video.get.return_value = n
                video.retrieve.return_value = True, self.a
                result = replay(folder, hz=10, ground=True)
            json.dumps(result, allow_nan=False)
            self.assertFalse(result["errors"])
            for key in ("left", "right"):
                latest = result["final"]["cameras"][key]["ground"]
                self.assertEqual(latest["camera"], key)
                self.assertGreater(latest["pixels"], 0)
                self.assertEqual(summary(result)["cameras"][key]["ground_checked"], 5)
