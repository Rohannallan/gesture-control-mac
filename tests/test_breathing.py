"""Breathing movement from the shoulders (F4, unproven): a rate only when still and clear."""

import unittest

import numpy as np

from gesture_control.breathing import breathing, describe
from gesture_control.config import BREATHING_WINDOW_S


def _shoulders(per_minute=12.0, size=0.01, drift=0.0, wander=0.0, seconds=BREATHING_WINDOW_S, rate=15.0, seed=1):
    noise = np.random.default_rng(seed)
    times = np.arange(0, seconds, 1 / rate)
    heights = 1.5 + size * np.sin(2 * np.pi * per_minute / 60 * times) + drift * times
    heights += wander * np.cumsum(noise.normal(0, 1, len(times))) / np.sqrt(len(times))
    heights += noise.normal(0, 0.002, len(times))
    return times, heights


class Breathing(unittest.TestCase):
    def test_a_steady_rhythm_is_measured_at_its_rate_whatever_the_slow_drift(self):
        for per_minute in (8.0, 12.0, 20.0, 30.0):
            reading = breathing(*_shoulders(per_minute, drift=0.001))
            self.assertEqual(reading.state, "measured", per_minute)
            self.assertAlmostEqual(reading.per_minute, per_minute, delta=1.5)

    def test_moving_about_is_moving_not_a_rate(self):
        self.assertEqual(breathing(*_shoulders(wander=0.5)).state, "moving")

    def test_still_with_no_rhythm_is_unclear_never_not_breathing(self):
        reading = breathing(*_shoulders(size=0.0))
        self.assertEqual(reading.state, "unclear")
        self.assertIsNone(reading.per_minute)
        self.assertNotIn("not breathing", describe(reading))

    def test_too_short_a_stretch_is_unclear(self):
        self.assertEqual(breathing(*_shoulders(seconds=10)).state, "unclear")
        self.assertEqual(breathing([], []).state, "unclear")

    def test_the_lab_line_says_unproven(self):
        self.assertIn("(unproven)", describe(breathing(*_shoulders())))


if __name__ == "__main__":
    unittest.main()
