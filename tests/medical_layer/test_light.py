"""Brightness patterns are additional evidence only."""

import unittest
import numpy as np

from medical_layer.dataset.site import local_changes


class LocalLight(unittest.TestCase):
    def setUp(self):
        self.im = np.random.default_rng(2).integers(40, 210, (180, 320, 3), dtype=np.uint8)
        self.edges = np.zeros((6, 8), bool)

    def test_brightness_flag_preserves_review(self):
        for step in (-30, 30):
            current = self.im.copy()
            current[:30, :40] = current[:30, :40].astype(int) + step
            result = local_changes(self.im, current, 0, self.edges)
            self.assertEqual(result["uniform_offsets"], [dict(tile=0, offset=step)])
            self.assertEqual(result["recheck"], [0])
            self.assertEqual(local_changes(self.im, self.im+30, 30, self.edges)["recheck"], [])

    def test_no_pattern_claim_on_border_flat_or_changed_structure(self):
        shifted = self.im + 30
        self.edges[0, 0] = True
        info = local_changes(self.im, shifted, 0, self.edges)
        self.assertNotIn(0, [item["tile"] for item in info["uniform_offsets"]])
        flat = np.full_like(self.im, 50)
        for a, b in [(flat, flat+30), (self.im, shifted[:, ::-1])]:
            self.assertEqual(local_changes(a, b, 0, self.edges)["uniform_offsets"], [])

    def test_faint_change_needs_both_area_and_coherence(self):
        for height, width, want in [(9, 9, []), (4, 40, []), (15, 20, [0])]:
            current = self.im.copy()
            current[:height, :width] += 14
            row = local_changes(self.im, current, 0, self.edges)
            self.assertEqual(row["faint"], want)
            self.assertEqual(row["recheck"], want)
