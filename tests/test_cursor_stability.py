"""V3 damps fast reversals without changing the raw pointer or straight motion."""

import unittest

import numpy as np

from gesture_control.tracking import PointerTracker
from test_modules import points
from v0_harness import OPEN


class CursorStability(unittest.TestCase):
    def compare(self, positions):
        baseline = PointerTracker()
        steady = PointerTracker(steady=True)
        for i, x in enumerate(positions):
            landmarks = points(at=(x, 0.50), **OPEN)
            default_pos = baseline.update(landmarks, True, 10 + i / 30)
            np.testing.assert_allclose(steady.update(landmarks, True, 10 + i / 30), default_pos)
            np.testing.assert_allclose(steady.raw, baseline.raw)
        return default_pos, steady.pointing

    def test_straight_travel_is_unmodified(self):
        a, b = self.compare((0.40, 0.43, 0.46, 0.52, 0.60))
        np.testing.assert_allclose(a, b)

    def test_a_fast_reversal_is_damped(self):
        baseline, steadier = self.compare((0.50, 0.55, 0.50))
        self.assertGreater(steadier[0], baseline[0])

    def test_fine_reversal_is_not_flattened(self):
        a, b = self.compare((0.50, 0.502, 0.501))
        np.testing.assert_allclose(a, b)
