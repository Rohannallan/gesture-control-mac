"""Offline comparisons must preserve camera, time, review state and split."""

import hashlib
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory

import cv2
import numpy as np

from medical_layer.dataset.labels import digest
from medical_layer.dataset.score_surface import score


class SurfaceScores(unittest.TestCase):
    def setUp(self):
        folder = TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.root = Path(folder.name)
        image = np.full((180, 320, 3), 120, np.uint8)
        image[:95] = 20
        raw = cv2.imencode(".png", image)[1].tobytes()
        (self.root / "still.png").write_bytes(raw)
        self.windows = dict(format="windows-v1", clips=[])
        self.data = dict(format="categories-v1", annotation_version="one", canvas=[320, 180],
                         categories=["person", "floor"], frames=[])
        for key, split in (("a", "development"), ("b", "held_out")):
            common = dict(camera=key, split=split, sha256=key*64)
            self.windows["clips"].append(dict(common, id=key, file=key+".mov", group=key,
                source="fixture", terms="test", place="gym", lighting="day", view="high",
                kind="normal", review="confirmed", events=[], duration_ms=2000, begin_ms=0, end_ms=1500))
            regions = [dict(category="floor" if key == "a" else "person",
                            polygon=[[120, 130], [129, 130], [129, 139], [120, 139]])]
            self.data["frames"].append(dict(common, clip=key, index=1, pts=1, time_base="1/10",
                source_image="still.png", image_sha256=hashlib.sha256(raw).hexdigest(),
                regions=regions, review="draft"))
        self.data["source_labels_sha256"] = digest(self.windows)

    def test_no_pooling_or_unmarked_credit(self):
        result = score(self.windows, self.data, self.root)
        self.assertEqual(len(result["drafts"]), 2)
        dev, held = result["groups"]
        self.assertEqual((dev["split"], held["split"]), ("development", "held_out"))
        for profile in ("default", "trial"):
            self.assertEqual(dev[profile]["floor"], 100)
            self.assertEqual(dev[profile]["floor_recovery"], 1)
            self.assertGreater(dev[profile]["unknown"], 0)
            self.assertEqual(held[profile]["person"], 100)
            self.assertIsNone(held[profile]["floor_recovery"])

    def test_reject_mismatched_metadata(self):
        a, b = self.data["frames"]
        for edit in (dict(pts=15), dict(camera="b"), dict(split="held_out"), dict(regions=[]),
                     dict(source_image="../other.png"), dict(image_sha256="0"*64)):
            with self.subTest(edit=edit), self.assertRaises(ValueError):
                score(self.windows, dict(self.data, frames=[dict(a, **edit), b]), self.root)
        self.windows["clips"][0]["place"] = "office"
        with self.assertRaisesRegex(ValueError, "manifest"):
            score(self.windows, self.data, self.root)

    def test_missing_floor_and_canvas_mismatch(self):
        for edit in (dict(categories=["person"]), dict(canvas=[321, 180])):
            with self.assertRaises(ValueError):
                score(self.windows, dict(self.data, **edit), self.root)
