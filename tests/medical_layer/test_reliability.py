"""Regression tests for offline view stability and candidate overlap."""

import unittest

import cv2
import numpy as np

from medical_layer import config
from medical_layer.dataset.site import CameraMap
from medical_layer.dataset.view_check import assess_plane, corresponding_points, fit_plane


class Reliability(unittest.TestCase):
    def setUp(self):
        self.frame = np.random.default_rng(9).integers(32, 200, (180, 320, 3), dtype=np.uint8)
        self.probe = CameraMap("desk")
        self.changed = self.frame.copy()
        self.changed[34:57, 42:75] = 0
        self.time = 0
        for _ in range(config.MATCH_FRAMES + 1):
            self.observe(self.frame)

    def observe(self, image):
        self.time += 50_000_000
        return self.probe.update(self.time, image)

    def test_brief_change_and_return(self):
        first = self.observe(self.changed)["tiles"]
        self.assertEqual(first["recheck"], [9])
        self.assertEqual(first["repeated"], [])
        for _ in range(config.MATCH_FRAMES - 1):
            tiles = self.observe(self.frame)["tiles"]
            self.assertEqual(tiles["returning"], [9])
            self.assertEqual(tiles["returned"], [])
        self.assertEqual(self.observe(self.frame)["tiles"]["returned"], [9])
        self.assertEqual(self.observe(self.frame)["tiles"]["returned"], [])

    def test_repetition_requires_consecutive_checks(self):
        for _ in range(config.MATCH_FRAMES):
            row = self.observe(self.changed)
        self.assertEqual(row["tiles"]["repeated"], [9])
        self.observe(self.frame)
        self.assertEqual(self.observe(self.changed)["tiles"]["repeated"], [])
        self.observe(None)
        for _ in range(config.MATCH_FRAMES + 1):
            row = self.observe(self.frame)
        self.assertEqual(row["tiles"]["returned"], [])

    def test_uncovered_border_expires_history(self):
        changed = self.frame.copy()
        changed[32:56, 285:311] = 0
        self.assertIn(15, self.observe(changed)["tiles"]["recheck"])
        tiles = self.observe(np.roll(self.frame, 2, axis=1))["tiles"]
        self.assertIn(15, tiles["uncovered"])
        self.assertNotIn(15, tiles["returning"])
        for _ in range(config.MATCH_FRAMES):
            self.assertNotIn(15, self.observe(self.frame)["tiles"]["returned"])

    def test_small_rotation_and_zoom_do_not_reuse_the_view(self):
        for angle, scale in [(1.5, 1), (0, 1.02)]:
            probe = CameraMap("test")
            for t in range(config.MATCH_FRAMES + 1):
                probe.update(t, self.frame)
            transform = cv2.getRotationMatrix2D((160, 90), angle, scale)
            moved = cv2.warpAffine(self.frame, transform, (320, 180))
            self.assertIsNone(probe.update(t+1, moved)["tiles"])


class Overlap(unittest.TestCase):
    def setUp(self):
        xy = np.float32([(x, y) for x in (100, 300, 500, 700) for y in (100, 300, 500)])
        self.points = np.stack([xy, xy + (30, -20)], axis=1).astype(np.float32)

    def test_frozen_fit_must_hold_on_new_samples(self):
        matrix = fit_plane(self.points)
        later = self.points + 50
        self.assertEqual(assess_plane(matrix, later)["state"], "candidate")
        later[:, 1] += 20
        self.assertEqual(assess_plane(matrix, later)["supporting"], 0)
        self.assertEqual(assess_plane(matrix, later)["state"], "unverified")

    def test_cluster_and_degenerate_fit(self):
        points = self.points / 20
        self.assertEqual(assess_plane(fit_plane(points), points)["state"], "unverified")
        self.assertIsNone(fit_plane(self.points[:3]))
        self.assertIsNone(fit_plane(np.zeros_like(self.points)))

    def test_flat_views_and_bad_resolution(self):
        flat = np.zeros((720, 1280, 3), np.uint8)
        points = corresponding_points(flat, flat)
        self.assertEqual(assess_plane(fit_plane(points), points)["state"], "unverified")
        with self.assertRaises(ValueError):
            corresponding_points(flat[::2], flat)
